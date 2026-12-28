# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The landing gear's wells: openings cut in the finished skin, the doors made of what was cut out, and the bays behind
# them. Places are in the facts' frame, starboard ones carried to port. numpy only.
import math

import numpy as np

import airframe as shape
import gear, mesh
from shapes import Maker, inset, turning

FACTS = shape.FACTS["wells"]
CRACK = 0.0025          # half the gap round a door
LIP = 0.014             # how deep the skin is where it is cut
SKINS = ("skin", "edge")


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
	for k, (chain, closed) in enumerate(mesh.rims(panel)):
		ring = points[chain]
		step = np.array([-way[0], -way[2], way[1]]) * deep
		top = step * min(1.0, 0.006 / max(np.linalg.norm(step), 1e-9))      # the skin's own edge, down past the rubber
		mesh.walls(part, f"{name}.edge.{k}", ring, closed, ring + top, "edge", ring.mean(0) + step / 2)
		mesh.walls(part, f"{name}.lip.{k}", ring + top, closed, ring + step, finish, ring.mean(0) + step / 2)


def leaf(panel, outline, way, name, depth=0.018):
	# A door: its panel drawn in by the crack all round and given its thickness
	door, _ = bitten(panel, outline, way, None, 2 * CRACK, 2)
	return mesh.joining(mesh.thick(door, name, depth, "well", "edge"), lip(panel, outline, way, name))


def lip(panel, outline, way, name, sunk=0.0005, clear=0.0002):
	# The rubber round a door's edge, which all but fills its crack: nothing bright behind shows through. It lies all but flush,
	# since the cut edge that stands clear of it catches the light as a bright line, and close against the opening's edge, which on
	# a slanting cut faces out
	from parts import metres
	ring, _ = bitten(panel, outline, way, None, clear, 2)
	_, ring = bitten(ring, outline, way, None, 2 * CRACK + 0.002, 2)
	ring = mesh.joining(ring)
	ring.finishes = ["seal"] * len(ring.faces)
	along = metres(np.asarray(way, float) / np.linalg.norm(way) * sunk) - metres(np.zeros(3))
	ring.vertices = [tuple(p) for p in np.array(ring.vertices) + along]
	return mesh.thick(ring, f"{name}.rubber", 0.002, "seal", "seal")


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


def straight(a, b, count=9):
	return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * np.linspace(0, 1, count)[:, None]


def tray(part, name, sections, finish, side, ends=True, brims=((), ())):
	# A bay's lining: a loft of open sections facing in, shut at both ends; brims: what each end's foot runs over between
	# its section's last corner and its first, where the skin below is not straight
	from parts import metres, turned
	rings = np.asarray(sections, float)
	middle = metres(rings.mean((0, 1)) * [1, 1, side])
	p = metres(rings * [1, 1, side])
	mesh.loft(part, name, p, finish, inside=middle, inward=True, smooth=False)
	for k, i in enumerate((0, -1) if ends else ()):
		foot = rings[i] if not len(brims[k]) else np.vstack([rings[i], brims[k]])
		face = metres(foot * [1, 1, side])
		q = foot[:, [2, 1]]
		own = np.flatnonzero(np.linalg.norm(q - np.roll(q, 1, 0), axis=1) > 1e-6)      # corners standing on one another would fold it
		faces = [[int(own[c]) for c in f] for f in mesh.ears(q[own])]
		n = sum(np.cross(face[b] - face[a], face[c] - face[a]) for a, b, c in faces)
		if n @ (middle - face.mean(0)) < 0:
			faces = [f[::-1] for f in faces]
		part.add(face, faces, finish, [[tuple(map(float, q[c])) for c in f] for f in faces], f"{name}.end{k}", smooth=False)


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


UP = np.array([0.0, 1.0, 0.0])


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def skinned(body, low, high, way=UP, least=-0.3):
	# The skin's own faces in a box, to cast places onto: how high it stands at (station, out)
	near, _ = stretch(body, low, high)
	own = np.array([f in SKINS for f in near.finishes])
	floor = Cast(mesh.chosen(near, lambda middle, normal: own & (normal[:, 2] < least))[0], way)
	return lambda s, z: float(floor.on([s, 0, z])[0][0, 1])


def opening(axis, origin, angle, free):
	# The turn that opens a door: the way its free edge goes down
	down = min((1, -1), key=lambda k: (turning(axis, angle * k, origin)[0] @ np.asarray(free, float) + turning(axis, angle * k, origin)[1])[1])
	return angle * down


def swan(make, name, cast, line, pivot, axis, thick=0.012, deep=0.036, finish="well", neck=()):
	# An arm from a door's inside round to its hinge: its foot along `line` on the door, its neck rising off the end nearest the
	# hinge and curving over to the pin; neck: the places it curves through instead, up and out from the pin
	p, out = cast.on(line)
	n, axis = out.mean(0), unit(axis)
	pivot = np.asarray(pivot, float)
	pivot = p[-1] + (pivot - p[-1]) - axis * ((pivot - p[-1]) @ axis)          # square to the hinge from its foot
	seat = lambda k: 0.004 + deep * k      # its foot stands on the door's inside, whatever its depth there
	on = lambda t: np.array([np.interp(t * (len(p) - 1), np.arange(len(p)), p[:, k]) for k in range(3)])
	foot, size = (0.0, 0.25, 0.5, 0.72), [0.35, 0.45, 0.55, 0.62]
	run = [on(t) - n * seat(k) for t, k in zip(foot, size)]      # along the panel, which bends in between its ends
	if len(neck):
		run += [on(0.90) - n * 0.052, *(pivot + [0, *q] for q in neck), pivot]
		size += [0.62] * (1 + len(neck)) + [0.60]
	else:
		rise = p[-1] - n * max((p[-1] - pivot) @ n * 0.72, 0.075)
		run += [on(0.88) - n * seat(1.05), rise + (run[0] - p[-1] + n * seat(1.0)) * 0.06, pivot]
		size += [1.05, 0.95, 0.80]
	rows = []
	for i, (q, k) in enumerate(zip(run, size)):
		d = unit(run[min(i + 1, len(run) - 1)] - run[max(i - 1, 0)])
		b = unit(np.cross(axis, d))
		rows.append([q + axis * thick * x + b * deep * k * y for x, y in ((1, 0.8), (0.7, 1), (-0.7, 1), (-1, 0.8), (-1, -0.8), (-0.7, -1), (0.7, -1), (1, -0.8))])
	make.rings(name, rows, finish, smooth=False)
	make.turned(f"{name}.eye", pivot, axis, [(-thick * 1.7, 0.026), (-thick * 1.5, 0.030), (thick * 1.5, 0.030), (thick * 1.7, 0.026)], finish, sides=18)
	make.turned(f"{name}.pin", pivot, axis, [(-thick * 2.6, 0.012), (thick * 2.6, 0.012)], "chrome", sides=12)


# --- the nose leg's -----------------------------------------------------------
def nose(body, rig):
	n, slot = FACTS["nose"], FACTS["strip"]
	low = lambda q: q[:, 1] < -0.4
	plan = lambda line, side=1: np.array([[s, 0.0, z * side] for s, z in line])
	whole_ = lambda line: np.array([[s, 0.0, z] for s, z in [*line, *[(s, -z) for s, z in line[::-1] if z > 1e-6]]])
	near, far = stretch(body, [3.6, -2, -0.7], [7.4, -0.3, 0.7])
	under = skinned(body, [3.6, -2, -0.7], [7.4, -0.3, 0.7])
	panels = {}
	for side, sign in (("left", -1), ("right", 1)):
		panels[side], near = bitten(near, plan(n["outline"], sign), UP, low, away=2)
	strip, near = bitten(near, whole_(slot["outline"]), UP, low, away=2)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, [*panels.values(), strip], "nose", UP)

	# the bay: a deep box for the wheels and leg, a shallow one behind it for the brace
	roof, half = np.array(n["roof"], float), n["half"]
	wide = np.array([[3.86, half], [6.04, half], [6.12, 0.30], [6.90, 0.30], [7.10, 0.15], [7.32, 0.13]])
	sections = []
	for s in np.unique(np.concatenate([np.arange(3.86, 7.33, 0.12), roof[:, 0], wide[:, 0], [7.32]]).round(5)):
		h, z = float(np.interp(s, roof[:, 0], roof[:, 1])), float(np.interp(s, wide[:, 0], wide[:, 1]))
		inner = 0.306 if s < 6.05 else z - 0.012      # just outside the doors' edge
		k = min(0.05, z / 4)
		half_ = [[s, under(s, inner) + LIP * 0.6, inner], [s, under(s, z) + LIP * 1.4, z], [s, h - k, z], [s, h, z - k]]
		sections.append([[s_, h_, -z_] for s_, h_, z_ in half_] + [[s_, h_, z_] for s_, h_, z_ in half_[::-1]])
	brims = [[[s, under(s, z) + LIP * 0.6, z] for z in np.linspace(across, -across, 11)[1:-1]] for s, across in ((sections[0][0][0], 0.306), (sections[-1][0][0], sections[-1][-1][2]))]
	tray(body, "nose.bay", sections, "well", 1, brims=brims)      # each end's foot follows the belly
	make = Maker(body)
	for s in np.arange(4.02, 6.0, 0.24):           # its frames, up both walls and over the roof
		h = float(np.interp(s, roof[:, 0], roof[:, 1]))
		foot = under(s, half) + 0.04
		for z in (-1, 1):
			make.block("frame", [s, (h + foot) / 2, z * (half - 0.012)], [0.007, 0, 0], [0, (h - foot) / 2, 0], [0, 0, 0.014], "well", 0.002)
		make.block("beam", [s, h - 0.004, 0], [0.007, 0, 0], [0, 0.008, 0], [0, 0, half], "well", 0.002)
	for z in (-0.16, 0.16):
		make.block("beam", [5.2, 0.068, z], [0.74, 0, 0], [0, 0.022, 0], [0, 0, 0.006], "well", 0.002)
	for h in (-0.14, -0.34):
		for z in (-1, 1):
			make.block("stringer", [4.95, h, z * (half - 0.010)], [1.05, 0, 0], [0, 0.006, 0], [0, 0, 0.012], "well", 0.002)
	for z, h, r, wear in ((0.350, -0.20, 0.011, "chrome"), (0.350, -0.235, 0.008, "chrome"), (0.350, -0.265, 0.008, "yellow"), (-0.350, -0.19, 0.013, "dark"), (-0.350, -0.23, 0.010, "dark"), (-0.350, -0.425, 0.009, "chrome")):
		make.tube("pipe", [[3.95, h, z], [4.6, h - 0.01, z], [5.3, h, z], [5.95, h, z]], r, wear, sides=8)
	for s, h, z, wear in ((4.35, -0.06, 0.33, "metal"), (4.85, -0.05, -0.33, "dark"), (5.45, -0.06, 0.33, "dark"), (5.65, -0.45, -0.33, "metal")):
		make.block("unit", [s, h, z], [0.075, 0, 0], [0, 0.045, 0], [0, 0, 0.035], wear, 0.008)
	p = np.array([*gear.FACTS["nose"]["pivot"], 0.0])
	for z in (-1, 1):                                # what the leg and its brace turn in
		make.block("bearing", p + [0, 0.02, z * 0.345], [0.085, 0, 0], [0, 0.10, 0], [0, 0, 0.040], "well", 0.014)
		make.turned("bearing.cap", p + [0, 0, z * 0.302], [0, 0, 1], [(-0.004, 0.070), (0.004, 0.070)], "metal", sides=26)
		r = np.array([*gear.FACTS["nose"]["brace"]["root"], 0.0])
		make.block("anchor", r + [0.02, 0.012, z * 0.074], [0.080, 0, 0], [0, 0.066, 0], [0, 0, 0.012], "well", 0.010)

	# the doors, hung on arms from the walls
	a, b = (np.array(p, float) for p in n["axis"])
	angle = opening(b - a, a, math.radians(n["angle"]), [5.0, -0.75, 0.0])
	for side, sign in (("left", -1), ("right", 1)):
		name, flip = f"door_nose_{side}", np.array([1, 1, sign])
		own = gear.Rig(sign)
		make = own.add(name, None, b - a, a, 0.0, "gear.doors", [[0, 0], [1, angle]])
		rig.joints[name], rig.stow[name] = own.joints[name], own.stow[name]
		part = rig.parts[name] = own.parts[name]
		part.__dict__.update(leaf(panels[side], plan(n["outline"], sign), UP, f"nose.leaf.{side}").__dict__)
		draw = Ribs(make, Cast(panels[side], UP), flip)
		at = lambda s, z: [s, 0.0, z]
		edge = inset(np.array(n["outline"], float), 0.024)
		draw.line("border", [at(*p) for p in [*edge, edge[0]]], 0.020)
		for s in (4.20, 4.52, 4.84, 5.16, 5.48, 5.80):
			draw.line("rib", [at(s, z) for z in np.linspace(0.03, 0.272, 9)], 0.026)
		draw.line("stringer", [at(s, 0.145) for s in np.linspace(4.05, 5.98, 15)], 0.022)
		for s in (4.36, 5.00, 5.64):
			swan(make, "arm", draw, [at(s, z) for z in np.linspace(0.09, 0.262, 6)], a + (b - a) * (s - a[0]) / (b[0] - a[0]), b - a)
		for s in (4.10, 5.32, 5.94):                   # the latches along the middle line
			q, o = draw.cast([at(s, 0.035)])
			make.block("latch", q[0] - o[0] * 0.040, [0.022, 0, 0], [0, 0.026, 0], [0, 0, 0.011], "metal", 0.003)
	hung(rig, strip, whole_(slot["outline"]), slot)


def hung(rig, strip, outline, slot):
	# The panel under the drag brace, riding on its barrel: two dark vents in it, and the rods that hold it
	jack, b = rig.parts["gear_nose_brace"], gear.FACTS["nose"]["brace"]
	vents = []
	rest = strip
	for z in (-1, 1):
		v, rest = bitten(rest, np.array([[s, 0.0, o * z] for s, o in slot["vent"]]), UP, None, 0.0, 2)
		vents.append(v)
	own = mesh.Part()
	own.__dict__.update(mesh.thick(bitten(rest, outline, UP, None, 2 * CRACK, 2)[0], "nose.strip", 0.012, "well", "edge").__dict__)
	own.__dict__.update(mesh.joining(own, lip(rest, outline, UP, "nose.strip")).__dict__)
	for k, v in enumerate(vents):
		floor = mesh.joining(v)
		floor.finishes = ["dark"] * len(floor.faces)
		floor.vertices = [(x, y, z + 0.008) for x, y, z in floor.vertices]
		own.__dict__.update(mesh.joining(own, mesh.thick(floor, f"nose.vent.{k}", 0.006, "well")).__dict__)
	cast, make = Cast(strip, UP), Maker(own)
	turn, shift = rig.stow["gear_nose_brace"]
	root, lug = (turn @ np.array([*p, 0.0]) + shift for p in (b["root"], gear.FACTS["nose"]["lug"]))
	at = lambda s, z: [s, 0.0, z]
	for s in (6.40, 6.85):
		c = root + (lug - root) * (s - root[0]) / (lug[0] - root[0])
		make.turned("clamp", c, lug - root, [(-0.013, b["radius"] + 0.006), (0.013, b["radius"] + 0.006)], "well", sides=24)
		for z in (-1, 1):
			q, o = cast.on([at(s + 0.035, z * 0.095), at(s - 0.035, z * 0.095)])
			for foot, way in zip(q, o):
				make.tube("hanger", [foot - way * 0.010, c + [0, -0.012, z * (b["radius"] + 0.004)]], 0.0085, "green", sides=10)
	for z in (-0.120, 0.120):
		rib(make, "side", cast, [at(s, z) for s in np.linspace(6.16, 6.90, 11)], 0.022, 0.008, 0.010)
	for s, half in ((6.20, 0.118), (6.34, 0.118), (6.49, 0.118), (6.88, 0.150)):
		rib(make, "rib", cast, [at(s, z) for z in np.linspace(-half, half, 5)], 0.020, 0.007, 0.010)
	jack.__dict__.update(mesh.joining(jack, own).__dict__)


# --- the main legs' -----------------------------------------------------------
SLANT = np.array([0.0, 0.74, -0.673])        # looking in square to the doors: up and inboard
INNER = np.array([[8.70, 1.12], [9.2, 1.03], [9.6, 0.945], [10.05, 0.945], [10.5, 1.02], [10.9, 1.085], [11.3, 1.15], [11.5, 1.20], [11.80, 1.22]])
MOUTH = (1.225, 1.822)
NECK = ((-0.115, -0.190), (-0.045, -0.170), (-0.002, -0.095))      # up and out from a main door's hinge: deep enough to swing out under the opening's upper edge and not through the skin above it
POCKET = np.array([[8.98, 0.0], [9.12, 0.225], [9.25, 0.275], [9.35, 0.295], [9.45, 0.297], [9.55, 0.274], [9.65, 0.255], [9.80, 0.225], [9.96, 0.10], [10.10, 0.0]])      # how far the inner wall is let in over the weapons bay's roof: the tyre's edge and the scissors lie there
TOP = 0.50                                    # its top, and its floor: lower under the tyre, over the bay's wall and not its roof
FLOOR = np.array([[9.44, -0.205], [9.52, -0.205]])
FOOT = np.array([[10.40, 1.225], [10.495, 1.219], [11.192, 1.160], [11.80, 1.160]])     # inboard, just inside the leg door's lower edge


def lining(cowl, s, brim=False, pocket=True):
	# A main bay's section at a station: from the doors' upper edge out round the inside of the skin, over the leg, down the
	# inner wall with its pocket and out to the doors' lower edge; brim: what lies between its two feet instead, just inside the skin
	i = int(np.clip(np.searchsorted(cowl[:, 0, 0], s) - 1, 0, len(cowl) - 2))
	t = (s - cowl[i, 0, 0]) / (cowl[i + 1, 0, 0] - cowl[i, 0, 0])
	ring = (cowl[i] + (cowl[i + 1] - cowl[i]) * t)[:, [2, 1]]
	inner, far = float(np.interp(s, *INNER.T)), int(ring[:, 0].argmax())
	low, high = ring[: far + 1], ring[far:]
	under = lambda z: float(np.interp(z, np.maximum.accumulate(low[:, 0]), low[:, 1]))
	over = lambda z: float(np.interp(-z, np.maximum.accumulate(-high[:, 0]), high[:, 1]))
	mouth = float(np.interp(s, *FOOT.T))
	if brim:
		return [[s, under(z) + LIP * 0.6, z] for z in np.linspace(mouth, MOUTH[1], 12)[1:-1]]
	reach, base = float(ring[far, 0]) - 0.030, min(inner, mouth - 0.004)
	outs = np.linspace(reach - 0.05, inner + 0.03, 9)
	points = [[under(MOUTH[1]) + LIP * 0.6, MOUTH[1]], [under(reach) + 0.018, min(reach, 1.90)], [ring[far, 1] + 0.02, min(reach, 1.905)]]
	points += [[over(z) - 0.022, z] for z in outs]
	low_ = under(1.0) + shape.FACTS["bay"]["room"]["rise"] + 0.022                       # its floor lies over the weapons bay's shelf
	points.append([over(inner) - 0.06, inner])
	if pocket:
		deep = inner - 0.001 - float(np.interp(s, *POCKET.T))
		floor = float(np.interp(s, *FLOOR.T))
		top = min(TOP, over(inner) - 0.024)      # under the skin, which comes down lower toward its front
		points += [[top, inner], [top - 0.002, deep], [floor + 0.002, deep], [floor, inner]]
	points += [[low_ + 0.02, base], [low_, base + 0.002], [low_, max(base + 0.003, 1.145)], [under(mouth) + LIP * 0.6, mouth]]
	return [[s, h, z] for h, z in points]


def doors():
	# The two main doors' outlines, starboard, with one shared edge between them
	fore, aft = np.array(FACTS["fore"]["outline"], float), np.array(FACTS["aft"]["outline"], float)
	return {"fore": np.vstack([fore[:7], aft[4], fore[7:], aft[2]]), "aft": aft}


def seam(which, step=0.03):
	# A main door's edge where the skin is cut along it, starboard, all the way round: (station, height, out)
	from parts import skins
	line = doors()[which]
	points = np.vstack([a + (b - a) * np.linspace(0, 1, max(2, math.ceil(np.linalg.norm(b - a) / step)), endpoint=False)[:, None] for a, b in zip(line, np.roll(line, -1, 0))])
	_, cowl = skins()
	near = np.flatnonzero((cowl[:, 0, 0] > 8.3) & (cowl[:, 0, 0] < 11.9))
	g = cowl[near[0] : near[-1] + 1]
	a, b, c, d = (q.reshape(-1, 3) for q in (g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]))
	p, u, v = np.vstack([a, a]), np.vstack([b - a, c - a]), np.vstack([c - a, d - a])
	way = SLANT / np.linalg.norm(SLANT)
	across_ = np.cross(way, v)
	size = (u * across_).sum(1)
	with np.errstate(divide="ignore", invalid="ignore"):
		out = []
		for q in points:
			s = ((q - p) * across_).sum(1) / size
			turned = np.cross(q - p, u)
			t, far = turned @ way / size, (turned * v).sum(1) / size
			hit = far[(s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6)]
			if not len(hit) or np.abs(hit).min() > 0.1:
				raise RuntimeError(f"the {which} door's outline misses the skin at {q}")
			out.append(q + way * hit[np.abs(hit).argmin()])
	return np.array(out)


def main(body, rig, side):
	from parts import skins
	sign = 1 if side == "right" else -1
	flip = np.array([1, 1, sign])
	fore, aft = doors().values()
	way = SLANT * flip
	room = lambda q: (q[:, 2] * sign > 1.0) & (q[:, 1] < 0.02) & (q[:, 0] > 8.5) & (q[:, 0] < 11.7)
	near, far = stretch(body, [8.5, -1.4, min(1.0 * sign, 2.2 * sign)], [11.7, 0.3, max(1.0 * sign, 2.2 * sign)])
	wheel, near = bitten(near, fore * flip, way, room)
	leg, near = bitten(near, aft * flip, way, room)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, [wheel, leg], f"main.{side}", way)
	_, cowl = skins()
	stations = np.unique(np.concatenate([[8.70, 11.80], np.arange(8.85, 11.75, 0.15)]))
	sections = [lining(cowl, s) for s in stations]
	tray(body, f"main.bay.{side}", sections, "well", sign, brims=[lining(cowl, s, True) for s in stations[[0, -1]]])
	dress(Maker(body, sign), lambda s: np.array(lining(cowl, s, pocket=False)))
	hang(rig, wheel, fore, FACTS["fore"], f"door_main_fore_{side}", way, flip, (9.06, 9.91), [((9.02, -0.10, 1.75), (9.02, -0.50, 1.31)), ((9.34, -0.08, 1.78), (9.34, -0.54, 1.27)), ((9.66, -0.08, 1.78), (9.66, -0.54, 1.27)), ((9.98, -0.10, 1.74), (9.98, -0.54, 1.27))], [((8.92, -0.21, 1.61), (10.12, -0.21, 1.61)), ((8.98, -0.40, 1.42), (10.32, -0.40, 1.41))])
	hang(rig, leg, aft, FACTS["aft"], f"door_main_aft_{side}", way, flip, (10.44, 10.90), [((10.36, -0.10, 1.74), (10.36, -0.36, 1.44)), ((10.64, -0.08, 1.77), (10.64, -0.54, 1.25)), ((10.92, -0.08, 1.75), (10.92, -0.54, 1.23)), ((11.14, -0.14, 1.67), (11.14, -0.52, 1.23))], [((10.20, -0.20, 1.61), (11.30, -0.20, 1.52)), ((10.52, -0.42, 1.36), (11.24, -0.42, 1.31))])


def hang(rig, panel, outline, f, name, way, flip, arms, ribs, stringers):
	# A main door: its panel, the frame and ribs inside it, and the arms round to its hinge
	a, b = (np.array(p, float) for p in f["axis"])
	angle = opening(b - a, a, math.radians(f["angle"]), outline[outline[:, 2].argmin()])
	make = rig.add(name, None, b - a, a, 0.0, "gear.doors", [[0, 0], [1, angle]])
	rig.parts[name].__dict__.update(leaf(panel, outline * flip, way, f"{name}.leaf").__dict__)
	draw = Ribs(make, Cast(panel, way), flip)
	ring = np.array(outline, float)
	u, v = basis(way * flip)
	flat = inset(np.stack([ring @ u, ring @ v], -1), 0.036)
	depth = (ring @ unit(way * flip)).mean()
	ring = flat[:, :1] * u + flat[:, 1:] * v + unit(way * flip) * depth
	draw.line("border", [*ring, ring[0]], 0.022)
	for p, q in ribs:
		draw.line("rib", straight(p, q, 13), 0.030)
	for p, q in stringers:
		draw.line("stringer", straight(p, q, 13), 0.024)
	for s in arms:
		pivot = a + (b - a) * (s - a[0]) / (b[0] - a[0])
		swan(make, "arm", draw, straight([s, -0.34, 1.48], [s, -0.090, 1.757], 7), pivot, b - a, 0.013, 0.040, neck=NECK)


def dress(make, section):
	# What stands in a main bay: its frames, the pipes and looms along it, its boxes, and the bearings of the leg and the jack
	for s in np.arange(8.95, 11.75, 0.23):
		line = section(s)[2:14]
		middle = line.mean(0)
		if np.interp(s, *POCKET.T) > 0:      # none down the wall the pocket opens
			line = line[:11]
		inward = middle - line
		inward *= (0.014 if 9.0 < s < 9.95 else 0.026) / np.linalg.norm(inward, axis=1)[:, None]      # shallow over the wheel
		for p, q, i, j in zip(line, line[1:], inward, inward[1:]):
			make.slab("frame", [[p + [k, 0, 0], q + [k, 0, 0], q + j + [k, 0, 0], p + i + [k, 0, 0]] for k in (-0.006, 0.006)], "well")
	wall = lambda s, h, off: [s, h, float(np.interp(s, *INNER.T)) + off]
	low = lambda s, h, off: section(s)[13] + [0, h - 0.02, off]      # over the bay's floor, under the wheel and the scissors
	for h, off, r, wear in ((0.165, 0.036, 0.016, "dark"), (0.130, 0.036, 0.011, "chrome"), (0.100, 0.034, 0.011, "chrome"), (0.066, 0.036, 0.014, "dark"), (0.038, 0.026, 0.008, "yellow")):
		make.tube("pipe", [low(s, h, off) for s in np.linspace(8.95, 11.6, 14)], r, wear, sides=8)
		for s in (9.30, 10.22, 10.68, 11.14):
			make.block("clip", low(s, h, off - 0.012), [0.010, 0, 0], [0, r + 0.006, 0], [0, 0, 0.016], "metal", 0.003)
	for s, h, off, size, wear in ((8.90, -0.02, 0.06, (0.06, 0.07, 0.05), "metal"), (11.52, -0.05, 0.055, (0.09, 0.06, 0.04), "dark"), (11.30, -0.32, 0.055, (0.07, 0.06, 0.04), "metal")):
		make.block("unit", wall(s, h, off), [size[0], 0, 0], [0, size[1], 0], [0, 0, size[2]], wear, 0.010)
	m = gear.FACTS["main"]
	hinge, axis = np.array(m["stow"]["hinge"]), unit(m["stow"]["axis"])
	up = unit(np.cross(axis, [1.0, 0, 0]))
	up *= np.sign(up[1])
	for k, half in ((-0.215, 0.052), (0.185, 0.070)):
		make.block("bearing", hinge + axis * k - up * (0.085 - half), axis * 0.018, up * 0.085, np.cross(axis, up) * 0.075, "well", 0.012)
	root = np.array(m["jack"]["root"])
	for z in (-1, 1):
		make.block("anchor", root + [0.045, 0, z * 0.050], [0.085, 0, 0], [0, 0.050, 0], [0, 0, 0.010], "well", 0.008)
	# the arm that carries the brace's top: from the roof down behind the brace to a boss between its rails, the leg passing inside it
	top, line = np.array(m["brace"]["top"]), unit(np.array(m["brace"]["foot"]) - m["brace"]["top"])
	tip = top - line * 0.058
	bend, root = tip + [0.040, 0.0, 0.0], np.array([10.479, 0.309, 1.640])      # cut off level between the bay's roof and the skin
	make.turned("anchor", tip - line * 0.020, line, [(0, 0.024), (0.004, 0.030), (0.030, 0.030), (0.034, 0.024)], "well", sides=18)
	make.tube("anchor", [tip, bend, bend + (root - bend) * 0.3, bend + (root - bend) * 0.6, root], [0.022, 0.030, 0.034, 0.041, 0.050], "well", sides=14, level=float(root[1]))
