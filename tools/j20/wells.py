# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The landing gear's wells: openings cut in the finished skin, the doors made of what was cut out, and the bays behind
# them. Places are in the facts' frame, starboard ones carried to port. numpy only.
import math

import numpy as np

import airframe as shape
import fairings, gear, mesh
from shapes import Maker, inset, rounded, turning

FACTS = shape.FACTS["wells"]
CRACK = 0.0025          # half the gap round a door
LIP = 0.014             # how deep the skin is where it is cut
SUNK = 0.002            # how far under the skin the rubber in a door's gap lies, and how thick it is
SKINS = ("skin", "edge", "radome", "aerial")


def basis(way):
	# Two directions square to one
	way = np.asarray(way, float) / np.linalg.norm(way)
	a = np.cross(way, [1.0, 0, 0])
	a = np.cross([1.0, 0, 0], way) if np.linalg.norm(a) > 0.1 else np.cross([0, 1.0, 0], way)
	a /= np.linalg.norm(a)
	return a, np.cross(way, a)


def bitten(part, outline, way, room=None, drawn=0.0, away=0.5):
	# A skin parted by an outline of any shape seen along `way`, looking in: (what lies inside it, the rest). room(places):
	# where the skin may be cut; drawn: how far the outline is drawn in first; away: the most a face may look the way we do
	from parts import back
	a, b = basis(way)
	flat = lambda p: np.stack([p @ a, p @ b], -1)
	line = flat(np.asarray(outline, float))
	line = inset(line, drawn) if drawn else line
	own = np.array([f in SKINS for f in part.finishes])
	low, high = line.min(0) - 0.02, line.max(0) + 0.02

	def pick(middle, normal):      # all but what faces away: a sliver's own direction means little
		q, n = back(middle), np.stack([-normal[:, 0], normal[:, 2], -normal[:, 1]], -1)
		near = flat(q)
		return own & (n @ np.asarray(way, float) < away) & (near > low - 0.25).all(1) & (near < high + 0.25).all(1) & (True if room is None else room(q))

	some, rest = mesh.chosen(part, pick)
	inside, outside = [], [rest]
	for face in mesh.ears(line):
		corners = line[list(face)]
		some, far = parted(some, lambda v: flat(back(v)), corners.min(0), corners.max(0))
		one, some = mesh.window(some, corners, lambda v: flat(back(v)), lambda middle, normal: np.ones(len(middle), bool))
		inside.append(one)
		some = mesh.joining(some, far)
	return mesh.stitched(mesh.cleaned(mesh.joining(*inside))), mesh.joining(*outside, some)


def stretch(body, low, high):
	# (the body's faces with a corner in a box of the facts' frame, the rest)
	from parts import back
	return parted(body, back, np.asarray(low, float), np.asarray(high, float))


def parted(part, flat, low, high):
	# A part's faces that reach into a box seen flat, and those that do not
	if not part.faces:
		return part, mesh.Part()
	v = flat(np.array(part.vertices))
	size = np.array([len(f) for f in part.faces])
	start = np.concatenate([[0], np.cumsum(size)[:-1]])
	run = v[np.concatenate(part.faces)]
	least, most = np.minimum.reduceat(run, start), np.maximum.reduceat(run, start)
	reach = ((most > low) & (least < high)).all(1)
	return mesh.chosen(part, lambda middle, normal: reach)


def lipped(part, panels, name, way, finish="well", deep=LIP):
	# The cut skin's own thickness round what several panels leave open together, seen from outside through it
	panel = mesh.stitched(mesh.cleaned(mesh.joining(*panels)))
	points = np.array(panel.vertices)
	rims = [(np.vstack([points[c], points[c[:1]]]) if closed else points[c]) for c, closed in mesh.rims(panel)]
	step = np.array([-way[0], -way[2], way[1]]) * deep
	brim = 0.0 if finish == "dark" else step * 0.006 / np.linalg.norm(step)       # as dark as the rubber down past it, or a shut door's gap shows a pale line
	count = 0

	def wall(ring, closed, middle):
		if np.any(brim):
			mesh.walls(part, f"{name}.brim.{count}", ring, closed, ring + brim, "dark", middle)
		mesh.walls(part, f"{name}.lip.{count}", ring + brim, closed, ring + step, finish, middle)

	for k, ring in enumerate(rims):
		middle = (ring[1:] + ring[:-1]) / 2
		others = [r for j, r in enumerate(rims) if j != k]
		shared = np.zeros(len(middle), bool)       # no lip along an edge two of the panels share: nothing stands between them
		if others:
			a, b = np.vstack([r[:-1] for r in others]), np.vstack([r[1:] for r in others])
			for i, p in enumerate(middle):
				t = np.clip(((p - a) * (b - a)).sum(1) / np.maximum(((b - a) ** 2).sum(1), 1e-18), 0, 1)
				shared[i] = np.linalg.norm(a + (b - a) * t[:, None] - p, axis=1).min() < 0.003
		if not shared.any():
			closed = np.allclose(ring[0], ring[-1])
			wall(ring[:-1] if closed else ring, closed, ring.mean(0) + step / 2)
			count += 1
			continue
		start = int(np.flatnonzero(shared)[0])       # the runs between, taken up from a shared one so that none is parted
		order = [(start + i) % len(middle) for i in range(len(middle))]
		run = []
		for i in order + [start]:
			if not shared[i]:
				run.append(i)
			elif run:
				line = np.vstack([ring[run], ring[run[-1] + 1][None]])
				wall(line, False, ring.mean(0) + step / 2)
				count, run = count + 1, []


def rubber(panel, outline, way, name, lean=0.0):
	# What all but fills the gap round a shut door, a little under the skin: nothing bright behind shows through
	ring, _ = bitten(panel, outline, way, None, 0.0005, 2)
	_, ring = bitten(ring, outline, way, None, 2 * CRACK + SUNK + lean / 2, 2)
	ring = mesh.joining(ring)
	ring.finishes = ["dark"] * len(ring.faces)
	ring.vertices = [tuple(p) for p in np.array(ring.vertices) + np.array([-way[0], -way[2], way[1]]) * SUNK / np.linalg.norm(way)]
	return mesh.thick(ring, f"{name}.rubber", SUNK, "dark", "dark")


def leaf(panel, outline, way, name, depth=0.018, straight=False, lean=0.0, rim="edge"):
	# A door: its panel drawn in by the crack all round and given its thickness; straight: along the way in, as the lip of
	# its hole runs, where the skin leans so far that a back square to it would stand in that lip; lean: how far in from
	# its face's edge its back's then stands
	door, _ = bitten(panel, outline, way, None, 2 * CRACK, 2)
	along = np.array([-way[0], -way[2], way[1]]) / np.linalg.norm(way)
	if lean:
		door = mesh.lidded(door, bitten(panel, outline, way, None, 2 * CRACK + lean, 2)[0], along * depth, name, "well", rim)
	else:
		door = mesh.thick(door, name, depth, "well", rim, along if straight else None)
	return mesh.joining(door, rubber(panel, outline, way, name, lean))


class Cast:
	# Places on a panel's own faces, seen along a way: on(points in the plane square to it) -> (places, outward normals)
	def __init__(self, panel, way):
		from parts import back
		self.a, self.b = basis(way)
		self.way = np.asarray(way, float) / np.linalg.norm(way)
		v = back(np.array(panel.vertices))
		self.corner = v[np.array([[f[0], f[i], f[i + 1]] for f in panel.faces for i in range(1, len(f) - 1)])]
		self.flat = np.stack([self.corner @ self.a, self.corner @ self.b], -1)

	def on(self, places):
		out, normals = [], []
		for p in np.atleast_2d(np.asarray(places, float)):
			q = np.array([p @ self.a, p @ self.b])
			t = self.flat
			u, v, w = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], q - t[:, 0]
			d = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
			d = np.where(np.abs(d) < 1e-14, 1e-14, d)
			i, j = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / d, (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / d
			k = int(np.maximum(np.maximum(-i, -j), i + j - 1).argmin())
			c = self.corner[k]
			out.append(c[0] + (c[1] - c[0]) * i[k] + (c[2] - c[0]) * j[k])
			n = np.cross(c[1] - c[0], c[2] - c[0])
			n /= max(np.linalg.norm(n), 1e-15)
			normals.append(-n * np.sign(n @ self.way))
		return np.array(out), np.array(normals)


def rib(make, name, cast, line, height, width=0.012, foot=0.016, finish="well"):
	# A stiffener standing on a door's inside along a line of places cast onto it
	p, out = cast.on(line)
	run = np.gradient(p, axis=0) if len(p) > 2 else np.repeat([p[-1] - p[0]], 2, 0)
	wide = np.cross(out, run)
	wide /= np.maximum(np.linalg.norm(wide, axis=1), 1e-9)[:, None]
	h = np.broadcast_to(np.asarray(height, float), len(p))[:, None]
	low, high = p - out * foot, p - out * (foot + h)
	make.rings(name, np.stack([low - wide * width / 2, high - wide * width / 2, high + wide * width / 2, low + wide * width / 2], 1), finish, smooth=False)


def pierced(make, name, outline, holes, way, half):
	# A flat plate with holes through it: its two faces, cut from hole to edge so that one line runs round it all, and its walls
	way = unit(np.asarray(way, float))
	u = unit(np.cross(way, [0.3, 1.0, 0.2]))
	v = np.cross(way, u)
	flat = lambda p: np.stack([np.asarray(p) @ u, np.asarray(p) @ v], -1)
	signed = lambda p: (p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum()
	ring = np.asarray(outline, float)
	ring = ring if signed(flat(ring)) > 0 else ring[::-1]
	rims = [ring]
	for hole in holes:
		h = np.asarray(hole, float)
		h = h if signed(flat(h)) < 0 else h[::-1]
		rims.append(h)
		i, j = np.unravel_index(np.linalg.norm(ring[:, None] - h[None], axis=2).argmin(), (len(ring), len(h)))
		ring = np.vstack([ring[: i + 1], h[j:], h[: j + 1], ring[i:]])
	faces = [list(f) for f in mesh.ears(flat(ring))]
	name = make.name(name)
	for k in (1, -1):
		p = make.place(ring + way * half * k)
		f = faces if k * make.side > 0 else [g[::-1] for g in faces]
		n = sum(np.cross(p[b] - p[a], p[c] - p[a]) for a, b, c in f)
		if n @ (p.mean(0) - make.place(ring).mean(0)) < 0:
			f = [g[::-1] for g in f]
		make.part.add(p, f, "well", [[tuple(map(float, q)) for q in flat(ring)[g]] for g in f], f"{name}.face{k}", 0, False)
	for k, r in enumerate(rims):
		mesh.loft(make.part, f"{name}.rim{k}", make.place(np.stack([r + way * half, r - way * half])), "well", closed=True, smooth=False, inward=k > 0)


def drawn(line, outline, by):
	# Places along an outline's sides carried in by a distance, each staying its own share of the way along its side
	p, q = np.asarray(outline, float), inset(outline, by)
	n = len(line) // len(p)
	return np.vstack([u + (v - u) * np.linspace(0, 1, n + 1)[:-1, None] for u, v in zip(q, np.roll(q, -1, 0))])


def straight(a, b, count=9):
	return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * np.linspace(0, 1, count)[:, None]


def tray(part, name, sections, finish, side, shut=None):
	# A bay's lining: a loft of open sections facing in, shut at both ends. shut(section): the corners that carry an end wall
	# from the section's last one back to its first behind the skin, where a straight edge would cross a hollow in it
	from parts import metres, turned
	rings = np.asarray(sections, float)
	middle = metres(rings.mean((0, 1)) * [1, 1, side])
	p = metres(rings * [1, 1, side])
	mesh.loft(part, name, p, finish, inside=middle, inward=True, smooth=False)
	for k, i in enumerate((0, -1)):
		ring = rings[i] if shut is None else np.concatenate([rings[i], shut(rings[i])])
		q = ring[:, [2, 1]]
		end = metres(ring * [1, 1, side])
		own = np.flatnonzero(np.linalg.norm(q - np.roll(q, 1, 0), axis=1) > 1e-6)      # corners standing on one another would fold it
		faces = [[int(own[c]) for c in f] for f in mesh.ears(q[own])]
		n = sum(np.cross(end[b] - end[a], end[c] - end[a]) for a, b, c in faces)
		if n @ (middle - end.mean(0)) < 0:
			faces = [f[::-1] for f in faces]
		part.add(end, faces, finish, [[tuple(map(float, q[c])) for c in f] for f in faces], f"{name}.end{k}", smooth=False)


def ground(grid, columns):
	# How high the skin's underside stands at (station, out), and how far out its side at (station, up), off a half skin
	def at(s):
		i = int(np.clip(np.searchsorted(grid[:, 0, 0], s) - 1, 0, len(grid) - 2))
		t = (s - grid[i, 0, 0]) / (grid[i + 1, 0, 0] - grid[i, 0, 0])
		return (grid[i] + (grid[i + 1] - grid[i]) * t)[: columns]

	def under(s, z):
		r = at(s)
		return float(np.interp(abs(z), np.maximum.accumulate(r[:, 2]), r[:, 1]))

	def wall(s, h):
		r = at(s)
		k = int(r[:, 2].argmax()) if h > r[:, 1].max() else len(r)
		return float(np.interp(h, np.maximum.accumulate(r[:k, 1]), r[:k, 2]))

	return under, wall


def upper(grid):
	# How high the skin's upper side stands at (station, out), off a half skin
	def over(s, z):
		i = int(np.clip(np.searchsorted(grid[:, 0, 0], s) - 1, 0, len(grid) - 2))
		t = (s - grid[i, 0, 0]) / (grid[i + 1, 0, 0] - grid[i, 0, 0])
		r = grid[i] + (grid[i + 1] - grid[i]) * t
		r = r[int(r[:, 2].argmax()) :][::-1]
		return float(np.interp(abs(z), np.maximum.accumulate(r[:, 2]), r[:, 1]))

	return over


def behind(grid, columns, shape=lambda p: p, deep=LIP * 0.6):
	# shut() for a tray: the skin at an end's station, drawn in by `deep`, from under the section's last corner round to its first
	def shut(ring):
		s = ring[0, 0]
		i = int(np.clip(np.searchsorted(grid[:, 0, 0], s) - 1, 0, len(grid) - 2))
		t = (s - grid[i, 0, 0]) / (grid[i + 1, 0, 0] - grid[i, 0, 0])
		skin = shape((grid[i] + (grid[i + 1] - grid[i]) * t)[:columns])[:, 1:]
		run = np.gradient(skin, axis=0)
		square = np.stack([run[:, 1], -run[:, 0]], -1) / np.maximum(np.linalg.norm(run, axis=1), 1e-9)[:, None]
		skin = skin + square * deep * np.sign((square * (ring[:, 1:].mean(0) - skin)).sum(1).mean())
		first, last = (int(np.linalg.norm(skin - q[1:], axis=1).argmin()) for q in (ring[0], ring[-1]))
		way = 1 if first >= last else -1
		q = skin[last + way : first : way]
		return np.stack([np.full(len(q), s), *q.T], -1)

	return shut


# --- the nose leg's -----------------------------------------------------------
UP = np.array([0.0, 1.0, 0.0])


def nose(body, rig):
	n, slot = FACTS["nose"], FACTS["slot"]
	low = lambda q: q[:, 1] < -0.4
	plan = lambda line: np.array([[s, 0.0, z] for s, z in line])
	near, far = stretch(body, [4.2, -2, -0.7], [7.7, -0.3, 0.7])
	own = np.array([f in SKINS for f in near.finishes])
	floor = Cast(mesh.chosen(near, lambda middle, normal: own & (normal[:, 2] < -0.3))[0], UP)
	under = lambda s, z: floor.on([s, 0, z])[0][0, 1]
	panel, near = bitten(near, plan(n["outline"]), UP, low, away=2)
	strip, near = bitten(near, plan(slot["outline"]), UP, low, away=2)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, [panel, strip], "nose", UP)
	roof, port, starboard = (np.array(n[k], float) for k in ("roof", "port", "starboard"))
	rings = [np.array(k["outline"], float) for k in (n, slot)]
	def edge(s, out):       # how far to one side the openings reach at a station
		reach = [0.0]
		for ring in rings:
			for p, q in zip(ring, np.roll(ring, -1, 0)):
				if min(p[0], q[0]) <= s <= max(p[0], q[0]) and p[0] != q[0]:
					reach.append((p[1] + (q[1] - p[1]) * (s - p[0]) / (q[0] - p[0])) * out)
		return max(reach) * out
	sections = []
	for s in np.unique(np.concatenate([np.arange(4.44, 7.45, 0.12), roof[:, 0], port[:, 0], starboard[:, 0], [6.5, 6.55], *(k[:, 0] for k in rings)]).round(4)):
		h, a, b = (float(np.interp(s, k[:, 0], k[:, 1])) for k in (roof, port, starboard))
		foot = lambda z: under(s, z) + LIP * 0.6
		round_ = min(0.05, (b - a) / 4)
		near, far = max(edge(s, -1), a), min(edge(s, 1), b)              # the shelf from each wall's foot to the opening's own edge
		sections.append([[s, foot(near), near], [s, foot(a), a], [s, h - round_, a], [s, h, a + round_], [s, h, b - round_], [s, h - round_, b], [s, foot(b), b], [s, foot(far), far]])
	tray(body, "nose.bay", sections, "well", 1)
	make = body_ = Maker(body)
	for s in (4.75, 5.09, 5.29, 5.56, 5.83, 6.10, 6.37):           # frames across its walls and roof, clear of the door's knuckles
		h, a, b = (float(np.interp(s, k[:, 0], k[:, 1])) for k in (roof, port, starboard))
		for z in (a + 0.012, b - 0.012):
			foot = under(s, z) + 0.03
			make.block("frame", [s, (h + foot) / 2, z], [0.007, 0, 0], [0, (h - foot) / 2, 0], [0, 0, 0.014], "well", 0.002)
		if abs(s - 5.04) > 0.15:                       # none over the stowed tyre, which comes within a hand's breadth of the roof
			make.block("beam", [s, h - 0.012, (a + b) / 2], [0.007, 0, 0], [0, 0.014, 0], [0, 0, (b - a) / 2], "well", 0.002)
	for z, h, r, wear in ((-0.262, -0.33, 0.010, "chrome"), (-0.262, -0.365, 0.007, "chrome"), (0.352, -0.31, 0.010, "chrome"), (0.352, -0.35, 0.008, "dark")):
		make.tube("pipe", [[4.95, h, z], [5.6, h, z], [6.35, h, z]], r, wear, sides=8)

	# The door: skin outside, white inside with a raised border, worked by a braced web. Its fittings are placed as it hangs open:
	# at a station, so far inboard of its hinged edge and so far below it
	a, b = (np.array(p, float) for p in n["hinge"])
	angle = math.radians(n["angle"])
	make = rig.add("gear_nose_door", None, b - a, a, 0.0, "gear.doors", [[0, 0], [1, -angle]])
	door = rig.parts["gear_nose_door"]
	door.__dict__.update(leaf(panel, plan(n["outline"]), UP, "nose.leaf", 0.011, lean=0.021).__dict__)
	cast = Cast(panel, UP)
	at = lambda s, z: [s, 0.0, z]
	turn, shift = turning(b - a, -angle, a)
	side = max(z for _, z in n["outline"])
	shut = lambda p: (np.asarray(p, float) - shift) @ turn                 # from its open pose to its closed one
	def hung(s, inboard, below):
		return shut(turn @ np.array([s, under(s, side), side]) + shift + [0, -below, -inboard])
	inward, down, along = shut([0, 0, -1.0]) - shut([0, 0, 0]), shut([0, -1.0, 0]) - shut([0, 0, 0]), np.array([1.0, 0, 0])
	line = np.array(n["outline"], float)
	line = np.vstack([p + (q - p) * t for p, q in zip(line, np.roll(line, -1, 0)) for t in np.linspace(0, 1, 13)[:-1]])
	ring = lambda by, high: (lambda q, o: q - o * (0.018 + high))(*cast.on([at(*p) for p in drawn(line, n["outline"], by)]))
	for name, finish, steps in (("rim", "olive", ((0.0265, -0.009), (0.0275, -0.001), (0.036, -0.001))), ("border", "well", ((0.034, -0.004), (0.035, 0.004), (0.037, 0.010), (0.076, 0.043), (0.082, 0.0465), (0.090, 0.0475), (0.102, 0.038)))):
		make.rings(name, [ring(*k) for k in steps], finish, ends=(False, False), smooth=False, inward=False)
	PAN = 0.065                                                          # its inner skin, a pan standing this far behind the outer one
	inner = mesh.thick(bitten(panel, plan(n["outline"]), UP, None, 0.089, 2)[0], "nose.pan", PAN, "well", "well", [0, 0, 1])
	door.__dict__.update(mesh.joining(door, mesh.chosen(inner, lambda middle, normal: np.array([f == "well" for f in inner.finishes]))[0]).__dict__)
	def pan_at(s):                                                       # where its inner skin stands at a station: pan(so far off it, so far down)
		q, o = cast.on([at(s, z) for z in np.linspace(side - 0.012, -side + 0.06, 40)])
		stand = ((q - o * PAN) @ turn.T + shift - (turn @ np.array([s, under(s, side), side]) + shift)) * [1, -1, -1]
		return lambda off, v: [float(np.interp(v, stand[:, 1], stand[:, 2])) + off, v]
	spot = lambda s, p: hung(s, *p)
	for s in n["gussets"]["at"]:                                         # the goosenecks it hangs by, round the opening's edge to the hinge
		pan = pan_at(s)
		upper, lower = ([spot(s, pan(*p) if k == 0 else p) for k, p in enumerate(n["gussets"][name])] for name in ("upper", "lower"))
		make.slab("gusset.web", [np.array([*upper, *lower[::-1]]) + along * k * 0.003 for k in (-1, 1)], "well")
		for line_ in (upper, lower, [upper[-1], lower[-1]]):
			p = np.array(line_)
			run = np.gradient(p, axis=0) if len(p) > 2 else np.repeat([p[1] - p[0]], 2, 0)
			off = np.cross(run, along) / np.linalg.norm(run, axis=1)[:, None]
			make.rings("gusset", [[q + along * i * 0.021 + o * j * 0.003 for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for q, o in zip(p, off)], "well", smooth=False)
	w = n["web"]
	s = w["station"]
	pan = pan_at(s)
	low, top = w["foot"], w["head"]
	outline = [*w["upper"], *w["lower"], *(pan(-0.004, v) for v in np.linspace(low, top, 14))]
	holes = [[pan(*p) for p in hole] for hole in w["holes"]]
	pierced(make, "web", [spot(s, p) for p in outline], [[spot(s, p) for p in rounded(inset(h, -0.004), 2)] for h in holes], along, 0.0045)
	ribs = [w["lower"], [*w["upper"], w["lower"][0]], *([pan(*a), b] for a, b in w["ribs"]), *w["ties"]]
	for path in ribs:                                                    # the flanges it was machined with, standing either side of it
		p = np.array([spot(s, q) for q in path])
		run = np.gradient(p, axis=0) if len(p) > 2 else np.repeat([p[1] - p[0]], 2, 0)
		off = np.cross(run, along) / np.linalg.norm(run, axis=1)[:, None]
		make.rings("web.rib", [[q + along * i * 0.0165 + o * j * 0.003 for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for q, o in zip(p, off)], "well", smooth=False)
	p = np.array([spot(s, pan(0.002, v)) for v in np.linspace(low, top, 14)])
	off = np.cross(np.gradient(p, axis=0), along)
	off /= np.linalg.norm(off, axis=1)[:, None]
	make.rings("web.foot", [[q + along * i * 0.026 + o * j * 0.003 for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for q, o in zip(p, off)], "well", smooth=False)
	for k in range(1, 13, 2):
		for i in (-1, 1):
			make.turned("web.bolt", p[k] + along * i * 0.0185, -off[k] if off[k] @ inward < 0 else off[k], [(0, 0.0045), (0.006, 0.0045)], "metal", sides=6)
	lug = spot(s, w["eye"])                                              # the clevis its jack is pinned in
	for k in (-1, 1):
		make.slab("clevis", [np.array([spot(s, q) for q in w["clevis"]]) + along * (k * 0.0215 + t) for t in (-0.0035, 0.0035)], "well")
		make.turned("arm.eye", lug + along * k * 0.0215, along, [(-0.006, 0.026), (0.006, 0.026)], "well", sides=20)
	make.turned("pin", lug, along, [(-0.034, 0.012), (0.034, 0.012)], "chrome", sides=12)
	for c in (5.02, 5.64, 6.26):                                      # the hinge's knuckles
		make.turned("knuckle", a + (b - a) * (c - a[0]) / (b[0] - a[0]), b - a, [(-0.035, 0.014), (0.035, 0.014)], "well", sides=12)
	# the jack that works it: its barrel hung from the roof, its rod pinned in the clevis
	far, swing = np.array(n["jack"]["frame"], float), lambda u: turning(b - a, -angle * u, a)
	pinned = lambda u: swing(u)[0] @ lug + swing(u)[1]
	seen = lambda u: (far - swing(u)[1]) @ swing(u)[0]
	moments = np.linspace(0, 1, 25).round(5).tolist()
	reach = [float(np.linalg.norm(pinned(u) - far)) for u in moments]
	barrel = min(reach) - 0.060
	assert max(reach) < 2 * barrel - 0.01, "the nose door's jack cannot reach"
	_, own = gear.aimed(rig, "gear_nose_door_jack", None, along, far, pinned(1), pinned, "gear.doors", moments)
	d = unit(pinned(1) - far)
	own.turned("jack", far, d, [(0.018, 0.014), (0.045, 0.022), (0.055, 0.026), (barrel - 0.030, 0.026), (barrel - 0.028, 0.030), (barrel - 0.004, 0.030), (barrel, 0.024)], "well", sides=20)
	own.eye("jack.eye", far, along, 0.021, 0.010, 0.022, "well")
	_, own = gear.aimed(rig, "gear_nose_door_rod", "gear_nose_door", along, lug, seen(1), seen, "gear.doors", moments)
	d = unit(seen(1) - lug)
	own.turned("rod", lug, d, [(0.018, 0.011), (0.034, 0.014), (barrel - 0.004, 0.014)], "chrome", sides=16)
	own.eye("rod.eye", lug, along, 0.024, 0.013, 0.024, "chrome")
	fork(body_, "door.lug", far, along, [far[0], float(np.interp(far[0], roof[:, 0], roof[:, 1])) + 0.01, far[2]], 0.017, "well")
	# the black plate that stands out level from the web's foot, in a fork, with a pair of rollers at its aft end
	f = n["plate"]
	(fore, aft), (near, out), deep = f["along"], f["inboard"], f["below"]
	make.block("shelf", hung((fore + aft) / 2, (near + out) / 2, deep), along * (aft - fore) / 2, down * 0.0045, inward * (out - near) / 2, "black", 0.002)
	for k in (-1, 1):
		make.block("shelf.fork", hung(s, near - 0.004, deep + k * 0.0085), along * 0.030, down * 0.0038, inward * 0.034, "well", 0.002)
		make.turned("shelf.bolt", hung(s + k * 0.016, near + 0.012, deep), down, [(-0.018, 0.005), (0.018, 0.005)], "metal", sides=8)
		make.turned("shelf.roller", hung(aft - 0.02, near + 0.03, deep + k * 0.022), along, [(-0.014, 0.0165), (0.014, 0.0165)], "tyre", sides=16)
	make.turned("plug", hung(s + 0.004, near + 0.045, deep - 0.0045), -down, [(0, 0.009), (0.018, 0.009), (0.020, 0.0115), (0.040, 0.0115), (0.042, 0.009), (0.060, 0.008)], "metal", sides=12)
	# its latches: a plate square to it by the free edge, a fork that holds a roller, and a switch with its plug
	for c in n["latches"]:
		p = lambda i, v: hung(c, i, v)
		make.slab("latch", [np.array([p(*q) for q in ((0.008, 0.526), (-0.004, 0.500), (0.010, 0.452), (0.058, 0.458), (0.078, 0.476), (0.084, 0.500), (0.112, 0.504), (0.112, 0.518), (0.060, 0.524))]) + along * t for t in (-0.006, 0.006)], "well")
		for i, v in ((0.036, 0.504), (0.045, 0.476), (0.066, 0.478)):
			make.turned("latch.bolt", p(i, v), along, [(-0.010, 0.0065), (0.010, 0.0065)], "metal", sides=6)
		for v in (0.484, 0.518):
			make.block("latch.fork", p(0.112, v) + along * 0.016, along * 0.018, down * 0.0035, inward * 0.018, "well", 0.002)
		make.turned("roller", p(0.116, 0.501) + along * 0.018, down, [(-0.024, 0.0045), (-0.0205, 0.0045), (-0.0135, 0.0125), (0.0135, 0.0125), (0.0205, 0.0045), (0.024, 0.0045)], "bare", sides=14)
		make.turned("switch", p(0.072, 0.474) - along * 0.004, -down, [(0, 0.008), (0.012, 0.008), (0.014, 0.011), (0.026, 0.011), (0.027, 0.0105), (0.031, 0.0105), (0.032, 0.011), (0.045, 0.011), (0.047, 0.008), (0.062, 0.007)], "metal", sides=12)
		make.turned("switch.band", p(0.072, 0.4445) - along * 0.004, down, [(-0.0022, 0.0114), (0.0022, 0.0114)], "blue", sides=12)
	# their leads: one down the web to the plate, one down the skin to the aft latch, and one along the free edge to the fore one
	def lead(points, radius=0.0058, bands=()):
		q = np.array(points, float)
		t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
		q = np.stack([shape.curved(np.column_stack([t, q[:, k]]), 1)(np.linspace(0, t[-1], 4 * len(q))) for k in range(3)], -1)
		make.tube("lead", q, radius, "black", sides=8)
		for i in bands:
			i = int(i * (len(q) - 2))
			make.tube("lead.band", q[i : i + 2] + (q[i + 1] - q[i]) * np.array([[0.05], [-0.05]]), radius * 1.25, "yellow", sides=8)
	wall = lambda c, z, off=PAN + 0.012: (lambda q, o: q[0] - o[0] * off)(*cast.on([at(c, z)]))
	last = max(n["latches"])
	lead([hung(s - 0.034, i, v) for i, v in ((0.105, 0.045), (0.112, 0.130), (0.092, 0.215), (0.066, 0.285), (0.052, 0.345))] + [hung(s + 0.004, near + 0.045, deep - 0.062)], bands=(0.32, 0.62))
	lead([wall(last - 0.10, 0.235), wall(last - 0.13, 0.19), wall(last - 0.13, 0.09), wall(last - 0.10, 0.00), wall(last - 0.06, -0.09, PAN + 0.03), hung(last - 0.012, 0.080, 0.400), hung(last - 0.004, 0.072, 0.414)], bands=(0.45,))
	for z in (0.19, 0.0):
		make.block("lead.clip", wall(last - (0.13 if z else 0.10), z, PAN + 0.004), along * 0.012, [0, 0.010, 0], [0, 0, 0.008], "well", 0.002)
	first = min(n["latches"])
	run = [wall(c, -0.258, 0.052) for c in np.linspace(first + 0.12, last - 0.05, 9)]
	lead([hung(first - 0.004, 0.072, 0.414), hung(first + 0.002, 0.070, 0.405), hung(first + 0.020, 0.062, 0.410), hung(first + 0.062, 0.050, 0.468), *run])
	for i in (1, 3, 5, 7):
		make.turned("tie", run[i], along, [(-0.009, 0.010), (0.009, 0.010)], "yellow", sides=10)
		make.block("lead.clip", wall(first + 0.12 + (last - first - 0.17) * i / 8, -0.258, 0.040), along * 0.007, [0, 0.010, 0], [0, 0, 0.006], "metal", 0.001)

	# The strip under the jack, riding on its barrel
	jack, jack_ = rig.parts["gear_nose_brace"], shape.FACTS["gear"]["nose"]["jack"]
	panel_ = leaf(strip, plan(slot["outline"]), UP, "nose.strip", 0.012)
	cast = Cast(strip, UP)
	own = mesh.Part()
	own.__dict__.update(panel_.__dict__)
	make = Maker(own)
	turn, shift = rig.stow["gear_nose_brace"]
	root, lug = (turn @ np.array([*p, 0.0]) + shift for p in (jack_["root"], jack_["lug"]))
	for s in (6.84, 7.22):                                            # the frames that hold it to the barrel
		c = root + (lug - root) * (s - root[0]) / (lug[0] - root[0])
		q, o = cast.on([at(s + 0.05, -0.05), at(s + 0.05, 0.05)])
		for k, z in enumerate((-0.05, 0.05)):
			foot = q[k] - o[k] * 0.012
			make.block("hanger", (foot + c + [0, 0, z]) / 2, (c + [0, 0, z] - foot) / 2, [0.012, 0, 0], [0, 0, 0.005], "well", 0.003)
		for t in (0.35, 0.6):
			make.block("tie", (q[0] + q[1]) / 2 * (1 - t) + c * t, [0.006, 0, 0], [0, 0.005, 0], [0, 0, 0.05], "well", 0.001)
		make.turned("clamp", c, lug - root, [(-0.014, jack_["radius"] + 0.007), (0.014, jack_["radius"] + 0.007)], "well", sides=20)
	for z in (-0.095, 0.095):
		rib(make, "side", cast, [at(s, z) for s in np.linspace(6.62, 7.26, 9)], 0.030, 0.008, 0.010)
	for s in np.linspace(6.74, 7.24, 6):
		rib(make, "rib", cast, [at(s, z) for z in np.linspace(-0.095, 0.095, 5)], 0.026, 0.007, 0.010)
	jack.__dict__.update(mesh.joining(jack, own).__dict__)


# --- the main legs' -----------------------------------------------------------
SLANT = np.array([0.0, 0.6, -0.8])        # looking in at the wheel's door: up and inboard


def main(body, rig, side):
	from parts import skins
	sign = 1 if side == "right" else -1
	flip = np.array([1, 1, sign])
	leg, wheel, t = FACTS["leg"], FACTS["wheel"], FACTS["tray"]
	fore = [p for p in wheel["fore"][1:]]
	outline = np.array(wheel["top"] + fore + wheel["low"][::-1] + wheel["aft"][::-1][:-1], float)
	way = SLANT * flip
	room = lambda q: (q[:, 2] * sign > 1.0) & (q[:, 1] < 0.36) & (q[:, 0] > 10.8) & (q[:, 0] < 13.9)
	near, far = stretch(body, [10.8, -1.4, min(1.0 * sign, 2.8 * sign)], [13.9, 0.5, max(1.0 * sign, 2.8 * sign)])
	over, near = bitten(near, outline * flip, way, room)
	beside, near = bitten(near, np.array(leg["outline"], float) * flip, way, room)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, [over, beside], f"main.{side}", way)
	_, cowl = skins()
	under, wall = ground(cowl, 51)
	top = upper(cowl)
	at = lambda name, s: float(np.interp(s, *np.array(t[name], float).T))
	def lining(s):      # the inboard wall from the floor up, (height, out): drawn in over the leg's hinge, and again above to the intake's passage
		i, u, deep = at("inner", s), at("above", s), float(np.interp(s, *np.array(t["pocket"]["deep"], float).T))
		z = i + (t["pocket"]["out"] - i) * deep
		low, foot, head, top, over = t["pocket"]["heights"]
		return [(max(at("low", s), under(s, i) + LIP * 0.6), i), (low, i), (foot, z), (head, z), (top, i), (over, u), (at("roof", s), u)]
	first, last = np.array(leg["outline"][0], float), np.array(leg["outline"][-1], float)

	def brim(s):      # the height on the skin the leg door's top edge is cut at, or held level past its ends
		p = first + (last - first) * np.clip((s - first[0]) / (last[0] - first[0]), 0, 1)
		run = np.linspace(-0.15, 0.15, 61)
		off = [wall(p[0] + SLANT[0] * u, p[1] + SLANT[1] * u) - (p[2] + SLANT[2] * u) for u in run]
		return float(p[1] + SLANT[1] * run[int(np.abs(off).argmin())])
	sections = []
	for s in np.unique(np.concatenate([t["stations"], np.arange(11.2, 13.6, 0.15), np.array(t["pocket"]["deep"])[:, 0]])):
		b, i, r = (at(k, s) for k in ("low", "inner", "roof"))
		foot = under(s, i) + LIP * 0.6
		low = [[s, b, wall(s, b) - LIP * 0.6], [s, b, i]] if b > foot + 0.02 else [[s, foot, i], [s, foot + 0.03, i]]      # no floor where the belly has come up to it
		ring = [*low, *([s, h, z] for h, z in lining(s)[1:-1]), [s, r, at("above", s)]]
		if s < 12.42:
			z = at("edge", s)
			h = float(fairings.rooted(np.array([[s, under(s, z), z]]))[0, 1])
			roof = lambda up, out: [s, min(up, min(top(s + d, out) for d in (-0.08, 0, 0.08)) - 0.02), out]      # under the strake's upper skin
			ring += [roof(r - 0.11, z - 0.32), roof((r + h - 0.06) / 2, z - 0.15), [s, h + 0.05, z - 0.02], [s, h + LIP * 0.6, z]]
		else:      # straight up behind the skin, which hollows out under the wing's root
			h = max(at("top", s), brim(s) + 0.02)
			z = wall(s, h) - LIP * 0.6
			tall = [[s, h + up, min(z + out, min(wall(s + d, h + up) for d in (-0.08, 0, 0.08)) - 0.02)] for up, out in ((0.30, 0), (0.15, 0.03), (0.06, 0.01))]
			tall[0][1] = min(tall[0][1], min(top(s + d, tall[0][2]) for d in (-0.08, 0, 0.08)) - 0.02)      # and under the wing root's upper skin, which comes down here
			ring += tall + [[s, h, z]]
		sections.append(ring)
	tray(body, f"main.bay.{side}", sections, "well", sign, behind(cowl, 51, fairings.rooted))
	dress(Maker(body, sign), at, lining, side)
	fixed = Maker(body, sign)
	legs(beside, fixed, wall, rig, side, way, flip)
	wheels(over, outline, fixed, wall, rig, side, way, flip)


def dress(make, at, lining, side):
	# What stands in a main bay: frames, the seat of the jack that lifts the leg, and to starboard an equipment box with its looms, to port the pipes and hoses
	def wall(s, h):
		return float(np.interp(h, *np.array(lining(s)).T))
	for s in np.arange(11.3, 13.5, 0.27):
		line = np.array([[h, z] for h, z in lining(s)[:-1]] + [[0.28, wall(s, 0.28)]])
		line = line[np.concatenate([[True], np.linalg.norm(np.diff(line, axis=0), axis=1) > 1e-6])]
		run = np.gradient(line, axis=0)
		off = np.stack([-run[:, 1], run[:, 0]], 1) / np.linalg.norm(run, axis=1)[:, None]      # away from the wall
		low = line[:, 0].argmin()
		line[low, 0] += max(-off[low, 0] * 0.026, 0) + 0.004      # its foot clear of the opening, where the wall leans
		make.rings("frame", [[[s + x, h + a * d, z + b * d] for x, d in ((-0.007, -0.004), (-0.007, 0.026), (0.007, 0.026), (0.007, -0.004))] for (h, z), (a, b) in zip(line, off)], "well", smooth=False)
	for h in (-0.70, -0.27):
		make.tube("stringer", [[s, h, wall(s, h) + 0.014] for s in np.linspace(11.2, 13.5, 14)], 0.010, "well", sides=6)
	aft, up, out = gear.FACTS["main"]["jack"]["root"]
	foot = wall(aft, up)
	make.turned("seat", [aft, up, foot - 0.004], [0, 0, 1], [(0, 0.056), (0.014, 0.056), (0.016, 0.038), (out - foot - 0.030, 0.026), (out - foot - 0.022, 0.022)], "well", sides=20)
	for k in range(6):
		make.turned("seat.bolt", [aft + 0.046 * math.cos(k * math.pi / 3), up + 0.046 * math.sin(k * math.pi / 3), foot + 0.010], [0, 0, 1], [(0, 0.007), (0.006, 0.007)], "metal", sides=6)
	if side == "right":
		make.block("box", [12.47, -0.58, 1.33], [0.045, 0, 0.01], [0, 0.14, 0], [0, 0, 0.085], "dark", 0.006)
		make.block("face", [12.519, -0.66, 1.33], [0.004, 0, 0], [0, 0.05, 0], [0, 0, 0.078], "metal", 0.002)
		for k in range(3):
			for j in range(4):
				make.turned("socket", [12.522, -0.63 - 0.030 * k, 1.272 + 0.038 * j], [1, 0, 0], [(0, 0.011), (0.014, 0.011)], "dark", sides=8)
		for j, (h, z, wear) in enumerate(((-0.72, 1.28, "dark"), (-0.75, 1.33, "dark"), (-0.70, 1.37, "yellow"))):
			make.tube("loom", [[12.53, h + 0.04, z], [12.60, h, z - 0.01], [12.75, h - 0.02, z - 0.06], [12.92, h + 0.03, z - 0.12]], 0.010 if wear == "dark" else 0.006, wear, sides=8)
	else:
		for h, z, r, wear in ((-0.33, 1.20, 0.024, "green"), (-0.42, 1.22, 0.024, "green"), (-0.50, 1.24, 0.015, "orange"), (-0.56, 1.25, 0.009, "blue"), (-0.60, 1.26, 0.009, "blue")):
			make.tube("pipe", [[11.6, h, z + 0.02], [12.1, h, z], [12.55, h - 0.01, z - 0.02], [12.95, h - 0.06, z - 0.05]], r, wear, sides=10)
			for s in (12.15, 12.5):
				make.block("clip", [s, h, z - 0.01], [0.012, 0, 0], [0, r + 0.008, 0], [0, 0, r + 0.008], "metal", 0.002)
	for h in (0.33, 0.365):
		make.tube("line", [[s, h - 0.02 * (s > 13), wall(s, h) + 0.024] for s in (12.0, 12.4, 12.8, 13.15, 13.45)], 0.009, "chrome", sides=8)


def legs(panel, body, wall, rig, side, way, flip):
	# The door beside the leg: open before the leg moves, a little closer once it is down; its arms, its latch and its jack
	f = FACTS["leg"]
	name = f"gear_{side}_leg_door"
	angle, swing, axis, origin = math.radians(f["angle"]), math.radians(f["swing"]), unit(f["axis"]), np.array(f["origin"], float)
	first, last = gear.SPAN
	keys = [[0, 0], [first * 0.25, swing * 0.16], [first * 0.75, swing * 0.84], [first, swing], [last, swing], [1, angle]]
	make = rig.add(name, None, axis, origin, 0.0, "gear.main", keys)
	outline = np.array(f["outline"], float)
	rig.parts[name].__dict__.update(leaf(panel, outline * flip, way, f"leg.leaf.{side}").__dict__)
	middle = outline.mean(0)
	ring = outline + (middle - outline) * 0.06
	draw = Ribs(make, Cast(panel, way), flip)
	draw.line("border", [*ring, ring[0]], 0.016)
	for p, q in ((ring[0], ring[10]), (ring[17], ring[11]), (ring[4], ring[15]), (ring[8], ring[13])):
		draw.line("rib", straight(p, q, 11), 0.030)
	draw.line("rib", straight((ring[1] + ring[2]) / 2, ring[14], 11), 0.024)
	for s in f["arms"]:
		pin = origin + axis * (s - origin[0]) / axis[0]
		# round the lip of the opening, which comes into the arm's crook as the door opens
		on, out = draw.cast([[s, pin[1] - h, pin[2]] for h in (0.17, 0.25, 0.33, 0.41)])
		hook = np.array([[0.0, 0.0], [0.035, 0.045], [0.040, 0.085], [0.005, 0.112], [-0.05, 0.120], [-0.10, 0.125]])
		arm(make, "hanger", s, [*(pin + np.stack([hook[:, 0] * 0, hook[:, 0], -hook[:, 1]], 1)), on[0] - out[0] * 0.044, on[1] - out[1] * 0.040], [0.019, 0.015, 0.016, 0.017, 0.017, 0.018, 0.020, 0.022], 0.010)
		make.slab("hanger.foot", thickened([*(on - out * 0.012), *(on - out * [[0.030], [0.052], [0.045], [0.022]])[::-1]], s, 0.007), "well")
		make.turned("hanger.pin", pin, axis, [(-0.032, 0.010), (0.032, 0.010)], "chrome", sides=12)
		cheeks(body, "hinge", s, pin, axis, [[0, 0.060, -0.010], [0, 0.060, 0.018]])
	a, b = (origin + axis * (s - origin[0]) / axis[0] + [0, 0.054, 0.006] for s in f["beam"])      # what the arms hang from
	body.block("hinge.beam", (a + b) / 2, (b - a) / 2, [0, 0.014, 0], [0, 0, 0.013], "well", 0.003)
	place = np.array(f["latch"], float)      # it stands past the door's fore edge
	on, out = draw.cast([place + [0.13, -0.02, 0]])
	make.plate("latch", [on[0] - out[0] * 0.012, place + [0.02, -0.022, 0], place, place + [0.03, 0.022, 0], on[0] - out[0] * 0.075], np.cross(out[0], [1.0, 0, 0]) * 0.020, "well")
	make.turned("latch.roller", place + [0.012, 0, 0], np.cross(out[0], [1.0, 0, 0]), [(-0.018, 0.016), (0.018, 0.016)], "chrome", sides=12)
	jack(rig, body, wall, draw, name, axis, origin, keys, f)


def jack(rig, body, wall, draw, door, axis, origin, keys, f):
	# What works the leg's door: a barrel pinned to the door and its rod pinned to the frame aft of the opening
	pin, far = np.array(f["pin"], float), np.array(f["frame"], float)
	first, last = gear.SPAN
	moments = sorted({*np.linspace(0, first, 13).round(5).tolist(), *np.linspace(last, 1, 7).round(5).tolist()})
	opened = lambda u: turning(axis, float(np.interp(u, *np.array(keys, float).T)), origin)
	def seen(u):       # the frame's pin in the door's own frame
		r, o = opened(u)
		return (far - o) @ r
	def pinned(u):
		r, o = opened(u)
		return r @ pin + o
	reach = [np.linalg.norm(pinned(u) - far) for u in moments]
	barrel = min(reach) - 0.045
	assert max(reach) < 2 * barrel - 0.01, "the jack cannot reach"
	_, make = gear.aimed(rig, f"{door}_jack", door, axis, pin, seen(1), seen, "gear.main", moments)
	d = unit(seen(1) - pin)
	across = unit(np.cross(d, axis))
	make.turned("jack", pin, d, [(0.018, 0.012), (0.045, 0.019), (0.055, 0.023), (barrel - 0.030, 0.023), (barrel - 0.028, 0.027), (barrel - 0.004, 0.027), (barrel, 0.022)], "well", sides=20)
	make.eye("jack.eye", pin, across, 0.021, 0.010, 0.022, "well")
	_, make = gear.aimed(rig, f"{door}_rod", None, axis, far, pinned(1), pinned, "gear.main", moments)
	d = unit(pinned(1) - far)
	make.turned("rod", far, d, [(0.018, 0.010), (0.034, 0.013), (barrel - 0.004, 0.013)], "chrome", sides=16)
	level = unit(np.cross(d, axis))
	make.eye("rod.eye", far, level, 0.019, 0.009, 0.020, "well")
	# what holds each: a fork on the door, and one on the frame at the opening's aft edge
	make = Maker(rig.parts[door], rig.side, rig.stow[door])
	on, out = draw.cast([pin])
	fork(make, "jack.lug", pin, across, on[0] - out[0] * 0.018, 0.018, "well")
	fork(body, "rod.lug", far, level, np.array([far[0] + 0.10, far[1], wall(far[0] + 0.10, far[1]) - LIP * 3]), 0.017, "well")


def fork(make, name, pin, across, foot, half, finish, wide=0.020):
	# Two cheeks from a foot to either side of an eye, and the pin through them
	d = unit(foot - pin)
	over = unit(np.cross(d, across))
	reach = float(np.linalg.norm(foot - pin))
	for k in (-1, 1):
		c = pin + across * k * half
		make.plate(name, [c - d * wide * 0.8 + over * wide * 0.6, c - d * wide * 0.8 - over * wide * 0.6, c - over * wide, c + d * reach - over * wide * 1.4, c + d * reach + over * wide * 1.4, c + over * wide], across * 0.007, finish)
	make.turned(f"{name}.pin", pin, across, [(-half - 0.010, 0.009), (half + 0.010, 0.009)], "chrome", sides=12)


def thickened(outline, s, half):
	# A flat outline across the jet given its width along it
	p = np.array(outline, float)
	p[:, 0] = s
	return np.array([p - [half, 0, 0], p + [half, 0, 0]])


def arm(make, name, s, path, wide, half):
	# A flat bar along a bent line of places at one station, wide(st) at each
	p = np.asarray(path, float)
	run = np.gradient(p, axis=0)
	off = np.stack([run[:, 0] * 0, -run[:, 2], run[:, 1]], 1) / np.linalg.norm(run, axis=1)[:, None] * np.array(wide)[:, None]
	back = unit(p[0] - p[1]) * wide[0] * 0.9
	make.slab(name, thickened([p[0] + back, *(p + off), *(p - off)[::-1]], s, half), "well")


def cheeks(body, name, s, pin, axis, foot):
	# The fixed half of a hinge: a cheek either side of an arm. foot: its corners on what carries it, from the pin
	up = np.sign(foot[0][1])
	for k in (-1, 1):
		c = pin + axis / axis[0] * k * 0.020
		body.slab(name, thickened([*(c + foot), c + [0, up * -0.004, 0.015], c + [0, up * -0.016, 0], c + [0, 0, -0.018]], c[0], 0.005), "well")


def wheels(panel, outline, body, wall, rig, side, way, flip):
	# The door over the wheel: open only while the leg swings past it, worked by a crank and a rod which stand in line
	# at both ends of its travel and so hold it there
	f = FACTS["wheel"]
	name = f"gear_{side}_wheel_door"
	low = np.array(f["low"], float)
	axis, origin, angle = unit(low[0] - low[-1]), np.array(f["origin"], float), math.radians(f["angle"])
	works = Crank(f, axis, origin, angle)
	make = rig.add(name, None, axis, origin, 0.0, "gear.main", [[u, works.open(u)] for u in works.moments])
	rig.parts[name].__dict__.update(leaf(panel, outline * flip, way, f"wheel.leaf.{side}").__dict__)
	draw = Ribs(make, Cast(panel, way), flip)
	padded(make, draw, f["lining"])
	for s in f["arms"]:
		pin = origin + axis * (s - origin[0]) / axis[0]
		on, out = draw.cast([[s, pin[1] + h, pin[2]] for h in (0.005, 0.06, 0.13, 0.21)])
		make.slab("hanger", thickened([pin + [0, -0.017, -0.006], pin + [0, -0.012, 0.012], *(on - out * 0.012), *(on - out * [[0.040], [0.046], [0.044], [0.020]])[::-1][:-1], pin + [0, 0.014, -0.014], pin + [0, -0.004, -0.018]], s, 0.010), "well")
		make.turned("hanger.pin", pin, axis, [(-0.032, 0.010), (0.032, 0.010)], "chrome", sides=12)
		cheeks(body, "hinge", s, pin, axis, [[0, h, wall(s, pin[1] + h) - LIP * 1.2 - pin[2] + d] for h, d in ((-0.150, -0.030), (-0.150, 0), (-0.078, 0))])
	works.drawn(rig, body, draw, name)


def padded(make, draw, f):
	# The lining pressed to the wheel's shape on its door's inside, up to the seal line that runs round it
	seal, bowl = np.array(f["seal"], float), np.array(f["bowl"], float)
	at = lambda s, t: [s, 0.8 * t, 0.6 * t]
	low, high = seal[0, 1], seal[:, 1].max()
	top = int(seal[:, 1].argmax())
	aft, fore = seal[: top + 1], np.vstack([[f["fore"], low], [f["fore"], 1.30], seal[:top - 1:-1]])
	rows = np.unique(np.concatenate([np.linspace(low, high - 0.06, 90), high - 0.06 * np.linspace(1, 0.02, 12) ** 1.5]))
	columns = np.linspace(0, 1, 84)
	start, end = np.interp(rows, fore[:, 1], fore[:, 0]), np.interp(rows, aft[:, 1], aft[:, 0])
	flat = np.stack([start[:, None] + (end - start)[:, None] * columns, np.repeat(rows[:, None], len(columns), 1)], -1)
	def away(ring, closed=True):       # each place's distance from a line, and whether it lies inside
		a, b = (ring, np.roll(ring, -1, 0)) if closed else (ring[:-1], ring[1:])
		p = flat.reshape(-1, 1, 2)
		k = np.clip(((p - a) * (b - a)).sum(2) / np.maximum(((b - a) ** 2).sum(1), 1e-12), 0, 1)
		far = np.linalg.norm(a + (b - a) * k[..., None] - p, axis=2).min(1)
		x, y = p[..., 0], p[..., 1]
		over = (a[:, 1] > y) != (b[:, 1] > y)
		within = (over & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / np.where(b[:, 1] == a[:, 1], 1e-12, b[:, 1] - a[:, 1]) + a[:, 0])).sum(1) % 2 == 1
		return far.reshape(flat.shape[:2]), within.reshape(flat.shape[:2])
	ease = lambda t: (lambda t: t * t * (3 - 2 * t))(np.clip(t, 0, 1))
	far, within = away(bowl)
	thick = f["shelf"] + (f["lip"] - f["shelf"]) * ease((flat[..., 1] - 1.12) / 0.10)
	thick = f["deep"] + (thick - f["deep"]) * ease(np.where(within, -far, far) / 0.050 + 0.40)
	rim, _ = away(np.vstack([seal, fore[1::-1]]))
	thick = -0.004 + (thick + 0.004) * ease(rim / 0.050)
	p, out = draw.cast([at(*q) for q in flat.reshape(-1, 2)])
	out = out.reshape(*flat.shape[:2], 3)
	for _ in range(3):                      # the skin's facets smoothed out of the way it is laid off
		wide = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
		out = sum(wide[1 + i:wide.shape[0] - 1 + i, 1 + j:wide.shape[1] - 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1))
		out = out / np.linalg.norm(out, axis=2, keepdims=True)
	p = p.reshape(*flat.shape[:2], 3)
	mesh.loft(make.part, make.name("lining"), make.place(p - out * (0.018 + thick)[..., None]), "well", inside=make.place(p.mean((0, 1)) + out.mean((0, 1)) * 2.0))
	line = np.vstack([straight(a, b, 5)[:-1] for a, b in zip(seal, seal[1:])] + [seal[-1:]])
	q, o = draw.cast([at(*v) for v in line])
	make.tube("seal", q - o * 0.020, 0.0035, "dark", sides=6)
	q, o = draw.cast([at(*v) for v in f["rollers"]])
	for a, b in zip(q, o):
		make.turned("roller", a - b * 0.016, -b, [(0, 0.010), (0.014, 0.010), (0.016, 0.006)], "dark", sides=10)
	q, o = draw.cast([at(*v) for v in straight(*f["placard"], 2)])
	q, d = q - o * (0.018 + f["shelf"] + 0.0015), [0, 0.8 * 0.008, 0.6 * 0.008]
	make.plate("placard", [q[0] - d, q[1] - d, q[1] + d, q[0] + d], o[0] * 0.001, "dark")


class Crank:
	# A crank on the well's front wall and the rod from it to the door, drawn with the door shut: folded there, straight when open
	def __init__(self, f, axis, origin, angle):
		self.axis, self.origin, self.angle = axis, origin, angle
		self.lug, self.hub = np.array(f["lug"], float), np.array(f["crank"], float)
		r, o = turning(axis, angle, origin)
		shut, wide = self.lug - self.hub, r @ self.lug + o - self.hub
		near, far = np.linalg.norm(shut), np.linalg.norm(wide)
		self.rod, self.arm = (far + near) / 2, (far - near) / 2
		self.way = unit(np.cross(shut, wide)) * f["round"]
		self.knee = self.hub - shut / near * self.arm
		self.turn = gear.between(-shut / near, wide / far, self.way) % (2 * math.pi)
		first, last = gear.SPAN
		self.moments = sorted({*np.linspace(0, first, 21).round(5).tolist(), *np.linspace(last, 1, 21).round(5).tolist()})
		self.opened, angle = {}, 0.0
		for t in np.linspace(0, 1, 61):      # followed from shut, one step to the next
			angle = self.opened[round(float(t), 5)] = self.solved(self.carried(t), angle)
		assert abs(angle - self.angle) < 1e-3, "the crank leaves the door short"

	@staticmethod
	def share(u):
		# How far round the crank is at the drive's value
		first, last = gear.SPAN
		return min(u / first, (1 - u) / (1 - last), 1.0)

	def carried(self, t):
		r, o = turning(self.way, self.turn * t, self.hub)
		return r @ self.knee + o

	def solved(self, knee, near):
		# How far open the door stands with the knee there, the answer nearest the last: |origin + turned(lug) - knee| = rod, as a cos + b sin = c
		w, d = self.lug - self.origin, knee - self.origin
		level, square = w - self.axis * (w @ self.axis), np.cross(self.axis, w)
		a, b = level @ d, square @ d
		c = (w @ w + d @ d - self.rod**2) / 2 - (w @ self.axis) * (d @ self.axis)
		ratio = c / math.hypot(a, b)
		assert abs(ratio) < 1.0005, "the rod cannot reach"
		middle, half = math.atan2(b, a), math.acos(max(-1.0, min(1.0, ratio)))
		ways = [(middle + k * half + math.pi) % (2 * math.pi) - math.pi for k in (-1, 1)]
		return min(ways, key=lambda t: abs(t - near))

	def open(self, u):
		return float(np.interp(self.share(u), list(self.opened), list(self.opened.values())))

	def seen(self, u):
		# The knee in the door's own frame
		r, o = turning(self.axis, self.open(u), self.origin)
		return (self.carried(self.share(u)) - o) @ r

	def drawn(self, rig, body, draw, door):
		first, last = gear.SPAN
		s = unit(self.way) * np.sign(self.way[0])        # aft along the crank's shaft
		aside = -s * 0.034                               # the crank stands ahead of the rod
		make = rig.add(f"{door}_crank", None, self.way, self.hub, 0.0, "gear.main", [[u, self.turn * self.share(u)] for u in (0, first, last, 1)])
		beam(make, "crank", self.hub + aside, self.knee + aside, s, 0.030, 0.024, 0.011)
		make.turned("crank.hub", self.hub + aside, s, [(-0.022, 0.034), (0.014, 0.034)], "well", sides=20)
		make.turned("crank.knee", self.knee, s, [(-0.050, 0.013), (0.020, 0.013), (0.022, 0.009)], "chrome", sides=14)
		_, make = gear.aimed(rig, f"{door}_rod", door, self.axis, self.lug, self.seen(1), self.seen, "gear.main", self.moments)
		beam(make, "rod", self.lug, self.knee, s, 0.013, 0.027, 0.011)
		body.turned("crank.drive", self.hub + aside, s, [(-0.110, 0.052), (-0.050, 0.052), (-0.046, 0.044), (-0.040, 0.044), (-0.038, 0.020), (-0.016, 0.020)], "well", sides=24)
		body.bolts("crank.drive.bolt", self.hub + aside - s * 0.046, s, 0.048, 8, 0.005, 0.006, "metal")
		make = Maker(rig.parts[door], rig.side, rig.stow[door])
		on, out = draw.cast([self.lug + [0.015, 0, 0]])
		fork(make, "rod.lug", self.lug, s, on[0] - out[0] * 0.018, 0.018, "well")


def beam(make, name, a, b, side, near, far, half):
	# A bar with raised edges between two eyes, its half width going from near to far
	d = unit(b - a)
	over = unit(np.cross(side, d))
	length = float(np.linalg.norm(b - a))
	for end, r in ((a, near), (b, far)):
		make.turned(f"{name}.eye", end, side, [(-half, r), (half, r)], "well", sides=18)
	low, high = near * 0.8, far * 0.8
	make.plate(f"{name}.web", [a + over * low, b + over * high, b - over * high, a - over * low], side * half * 0.8, "well")
	for k in (-1, 1):
		p, q = a + over * k * low * 0.95 + d * near * 0.5, b + over * k * high * 0.95 - d * far * 0.5
		make.block(f"{name}.edge", (p + q) / 2, (q - p) / 2, over * 0.004, side * half, "well", 0.002)


class Ribs:
	# Stiffeners drawn as the starboard door's, laid on either side's own panel
	def __init__(self, make, cast, flip):
		self.make, self.own, self.flip = make, cast, flip

	def cast(self, places):
		p, out = self.own.on(np.asarray(places, float) * self.flip)
		return p * self.flip, out * self.flip

	def on(self, places):
		return self.cast(places)

	def line(self, name, places, height, width=0.012):
		places = np.asarray(places, float)
		for p, q in zip(places, places[1:]) if name == "border" else [(None, None)]:
			rib(self.make, name, self, places if p is None else straight(p, q, 5), height, width)


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)
