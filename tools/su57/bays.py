# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's weapons bays: two in the belly, one behind the other, each with a
# pair of toothed doors and two launchers, and one under each wing's root with a
# single door and a launcher that two arms carry out with its missile. The doors are cut from the
# skin parts.py builds; the insides stand behind them.
import math

import numpy as np

import airframe as shape
from mesh import cut, flat, strip, unit
from solids import box, edges, inward, lathe, plate, rim, rod, smooth, tube

SPEC = shape.FACTS["bays"]
UP = np.array([0, 0, 1.0])
SHEET = 0.024      # a door's thickness
LIP = 0.001        # the skin left inside the side bay's door, for it to close on: no more, for the missile's wing to pass
SEAMS = ((0, shape.LAND), (0, shape.END), (1, 0.0))   # where the belly's patches meet, and the doors each other


def outline(which):
	one = SPEC["main"][which]
	return [list(p) for p in one["front"]] + [list(p) for p in one["aft"]]


class Holes:
	# The main bays' doors as they are cut, piece by piece, from each patch of the belly
	def __init__(self):
		self.faces = {"forward": [], "aft": []}

	def cut(self, faces):
		side = SPEC["main"]["hinge"]
		for which, kept in self.faces.items():
			s = [p[0] for p in outline(which)]
			near, rest = [], []
			for f in faces:
				p = f[:, :3]
				((near if p[:, 0].max() > min(s) and p[:, 0].min() < max(s) and p[:, 1].min() < side and p[:, 2].max() < 0.12 and f[:, 5].mean() < -0.3 else rest)).append(f)
			inside, near = cut(near, outline(which), "plan")
			kept += inside
			faces = rest + near
		return faces


def height(faces, s, y):
	# The skin's height over a point of the plan, from the faces' nearest corners
	p = np.concatenate([f[:, :3] for f in faces])
	d = np.hypot(p[:, 0] - s, p[:, 1] - y)
	near = np.argsort(d)[:4]
	w = 1 / (d[near] + 1e-4)
	return float((p[near, 2] * w).sum() / w.sum())


def main(nodes, holes, Node, pair, share, steps):
	spec, body = SPEC["main"], nodes["body"].part
	side, half = spec["hinge"], spec["side"]
	for which, faces in holes.faces.items():
		one = spec[which]
		s0, s1 = one["front"][0][0], one["aft"][-1][0]
		a, b = (np.array([s, side, height(faces, s, side)]) for s in (s0, s1))
		node = Node(a, a - b, "body", "rotate", f"bay.main.{which}", np.stack([steps, share * math.radians(spec["open"]["value"])], 1).tolist())
		if node.moved(np.array([[a[0], 0, a[2]]]), 0.5)[0, 2] > a[2]:
			node.axis = -node.axis
		door(node, faces, one)
		pair(nodes, f"bay_main_{which}_door_right", node)
		inside(body, faces, one, half)
		launcher(nodes, Node, pair, which, one)


def door(node, faces, one):
	part = node.part
	part.add("door", faces)
	part.add("door.inside", inward(faces, SHEET), "cream")
	part.add("door.edge", edges(faces, SHEET, seams=SEAMS[:2]), "cream")   # the free edge shows once it hangs
	low = lambda s, y: height(faces, s, y)
	# half of the ridge along the middle seam
	r = SPEC["main"]["ridge"]
	s = np.linspace(*one["ridge"], 24)
	w, h = r["width"] / 2, r["height"]
	z = np.array([low(v, 0.0) for v in s])
	line = lambda y, d: np.stack([s, np.full(len(s), y), z + d], -1)
	part.add("door.ridge", strip(line(0.002, -h), line(w, -h), out=-UP) + strip(line(w, -h), line(w + 0.006, 0.004), out=[0, 1, -0.2]) + strip(line(0.002, -h), line(0.002, 0.004), out=[0, -1, 0]))
	for v, way in ((0, -1), (-1, 1)):
		part.add("door.ridge.end", flat([line(0.002, -h)[v], line(w, -h)[v], line(w + 0.006, 0.004)[v], line(0.002, 0.004)[v]], [way, 0, 0]))
	# the stiffening inside: a frame round it and ribs across, set in from its toothed ends
	s0, s1 = one["front"][0][0] + 0.07, one["aft"][-1][0] - 0.07
	count = int(round((s1 - s0) / 0.36))
	for i, v in enumerate(np.linspace(s0, s1, count + 1)):
		y = np.array([0.045, 0.16, 0.30, 0.42, 0.515])
		top = np.array([low(v, q) for q in y]) + SHEET - 0.003
		tall = np.array([0.018, 0.034, 0.040, 0.034, 0.018])
		part.add("door.rib", plate(np.concatenate([np.stack([y, top], -1), np.stack([y, top + tall], -1)[::-1]]), [v, 0, 0], [0, 1, 0], UP, 0.014), "cream")
	for y in (0.05, 0.28, 0.50):
		v = np.linspace(s0, s1, 14)
		top = np.array([low(q, y) for q in v]) + SHEET - 0.003
		part.add("door.stringer", plate(np.concatenate([np.stack([v, top], -1), np.stack([v, top + 0.026], -1)[::-1]]), [0, y, 0], [1, 0, 0], UP, 0.012), "cream")
	# the goosenecks it hangs from
	for v in np.linspace(s0 + 0.12, s1 - 0.12, 6):
		z = low(v, 0.50) + SHEET
		neck = np.array([(0.36, 0.0), (0.47, 0.0), (0.535, 0.012), (0.553, 0.004), (0.563, 0.030), (0.535, 0.060), (0.46, 0.050), (0.36, 0.026)])
		for w in (-0.022, 0.022):
			part.add("door.hinge", plate(neck, [v + w, 0, z], [0, 1, 0], UP, 0.010), "metal")


def inside(body, faces, one, half):
	# A bay's walls from the opening's edge up to its roof, and what they carry
	s0, s1 = one["inside"]
	roof = one["roof"]
	middle = np.array([(s0 + s1) / 2, 0, 0.1])
	up = lambda p: np.array([np.clip(p[0], s0, s1), np.clip(p[1], 0, half), roof])
	walls = []
	for a, b in rim(faces, SEAMS):
		p, q = a[:3], b[:3]
		walls += flat([p, q, up(q)], middle - p)
		if np.linalg.norm(up(q) - up(p)) > 1e-6:
			walls += flat([p, up(q), up(p)], middle - p)
	body.add("bay.wall", walls, "cream", both=True)
	body.add("bay.roof", flat([[s0, 0, roof], [s1, 0, roof], [s1, half, roof], [s0, half, roof]], -UP), "cream", both=True)
	add = lambda name, faces_, finish="cream": body.add("bay." + name, faces_, finish, both=True)
	z = lambda s: height(faces, s, 0.5)
	# frames down the side wall and across the roof, a little unevenly spaced as in the photos
	count = int(round((s1 - s0) / 0.44))
	for i, s in enumerate(np.linspace(s0 + 0.06, s1 - 0.06, count + 1)):
		low = z(s) + 0.05
		lean = lambda h: half + (SPEC["main"]["hinge"] - half) * (roof - h) / (roof - low + 0.05)
		web = 0.050 if i % 2 else 0.036
		rib = plate([(lean(low), low), (lean(low) - web, low + 0.03), (half - web, roof - web * 1.6), (half - web * 2.2, roof - web), (0.0, roof - web), (0.0, roof), (half, roof)], [s, 0, 0], [0, 1, 0], UP, 0.016)
		add("frame", [f for f in rib if np.abs(f[:, 1]).max() > 1e-6])   # no end on the middle line, where its mirror image joins it
	for h, deep in ((0.30, 0.030), (0.62, 0.024)):
		p = [np.array([s, half + (SPEC["main"]["hinge"] - half) * h, roof - (roof - z(s)) * h]) for s in (s0 + 0.02, s1 - 0.02)]
		add("longeron", box((p[0] + p[1]) / 2 - [0, deep / 2, 0], (float(np.linalg.norm(p[1] - p[0])), deep, 0.030), p[1] - p[0], [0, 1, 0], 0.004))
	# pipes and wiring along the upper corner, over the missiles' fins, clipped at every other frame
	for k, (y, h, r, finish) in enumerate(((half - 0.075, 0.028, 0.013, "metal"), (half - 0.105, 0.028, 0.009, "metal"), (half - 0.030, 0.085, 0.011, "metal"), (half - 0.135, 0.032, 0.016, "rubber"), (0.045, 0.030, 0.012, "rubber"))):
		s = np.linspace(s0 + 0.03, s1 - 0.03, 22)
		wave = 0.006 * np.sin(s * (5.1 + k) + k * 1.7)
		add("pipe", tube(np.stack([s, y + wave, roof - h + wave * 0.6], -1), r, 8), finish)
	for s in np.linspace(s0 + 0.28, s1 - 0.28, count // 2 + 1):
		add("clip", box([s, half - 0.095, roof - 0.027], (0.022, 0.13, 0.036), bevel=0.004), "metal")
	# the front wall's gear: boxes, their plugs and the looms that hang from them
	face = s0 + 0.012
	for y, h, w, t, deep, finish in ((0.105, 0.10, 0.13, 0.12, 0.07, "cream"), (0.250, 0.09, 0.10, 0.15, 0.09, "metal"), (0.110, 0.26, 0.16, 0.10, 0.06, "metal"), (0.275, 0.27, 0.11, 0.09, 0.08, "cream"), (0.395, 0.16, 0.09, 0.20, 0.10, "cream"), (0.405, 0.36, 0.10, 0.09, 0.07, "metal")):
		p = [face + deep / 2, y, roof - h]
		add("equipment", box(p, (deep, w, t), bevel=0.008), finish)
		for q in (-0.3, 0.3):
			add("equipment.plug", rod([face + deep - 0.004, y + q * w, roof - h - t * 0.2], [face + deep + 0.022, y + q * w, roof - h - t * 0.2], 0.012, columns=10, bevel=0.003), "metal")
	for k, (y, h, to) in enumerate(((0.07, 0.12, 0.30), (0.14, 0.13, 0.36), (0.22, 0.11, 0.43), (0.28, 0.24, 0.46), (0.36, 0.20, 0.47), (0.43, 0.24, 0.47))):
		p = np.array([[face + 0.09, y, roof - h], [face + 0.13, y + 0.02, roof - h - 0.07], [face + 0.10, (y + to) / 2, roof - h - 0.10 - 0.012 * k], [face + 0.05, to, roof - h + 0.02], [face + 0.10, to, roof - 0.07]])
		add("loom", tube(smooth(p, 16), 0.008 + 0.002 * (k % 3), 7), "rubber")
	# the shaft that turns the doors' arms, across the front wall under its gear, with the motor in its middle
	s = s0 + 0.055
	axle = max(roof - 0.46, z(s) + 0.125)   # clear of the shut doors' ribs
	body.add("bay.shaft", rod([s, -half - 0.01, axle], [s, half + 0.01, axle], 0.015, columns=12), "metal")   # one across both sides
	for y in (0.12, 0.31, 0.45):
		add("shaft.bearing", lathe([s, y - 0.02, axle], [0, 1, 0], [(0, 0.0), (0, 0.030), (0.04, 0.030), (0.04, 0.0)], 14), "dark")
	body.add("bay.shaft.motor", rod([s, -0.075, axle], [s, 0.075, axle], 0.045, columns=18, bevel=0.006), "metal")


def launcher(nodes, Node, pair, which, one):
	# A launcher: its beam under the roof, and the shoe two rams push down, whose two hooks hold a Kh-58UShK or a Kh-69 by its
	# lugs. An R-77M, whose lugs lie closer, hangs from an adapter on the same hooks
	spec = SPEC["main"]["launcher"]
	middle, y, top = sum(one["inside"]) / 2, spec["offset"], one["roof"] - 0.004
	hooks, low = middle + np.array(spec["hooks"]), top - spec["deep"]     # the shoe's bottom
	ends = [hooks[0] - 0.22, hooks[1] + 0.20]
	centre, long = sum(ends) / 2, ends[1] - ends[0]
	body, rams = nodes["body"].part, hooks + [0.38, -0.38]
	body.add("launcher.beam", box([centre, y, top - 0.026], (long + 0.10, 0.12, 0.052), bevel=0.008), "metal", both=True)
	for s in rams:
		body.add("launcher.cylinder", rod([s, y, top - 0.02], [s, y, top - 0.056], 0.045, columns=18, bevel=0.003), "dark", both=True)
	for w in (-0.069, 0.069):
		body.add("launcher.pipe", tube([[rams[0], y + w, top - 0.028], [centre, y + w * 1.08, top - 0.034], [rams[1], y + w, top - 0.028]], 0.008, 8), "rubber", both=True)
	node = Node([centre, y, low], [0, 0, -1], "body", "slide", f"launcher.main.{which}.right", [[0.0, 0.0], [1.0, spec["stroke"]]])
	node.part.add("beam", box([centre, y, low + 0.026], (long, 0.085, 0.046), bevel=0.006), "metal")
	for s in rams:
		node.part.add("arm", rod([s, y, low + 0.045], [s, y, low + 0.080 + spec["stroke"]], 0.026, columns=14), "chrome")
	for s in hooks:
		node.part.add("hook", box([s, y, low + 0.022], (0.13, 0.17, 0.052), bevel=0.006), "dark")
		for v in (-0.10, 0.10):      # the feet that steady what hangs there
			node.part.add("foot", rod([s + 0.16, y + v, low + 0.040], [s + 0.16, y + v, low + 0.004], 0.014, columns=12, bevel=0.003), "chrome")
		node.part.add("brace", box([s + 0.16, y, low + 0.034], (0.035, 0.235, 0.014), bevel=0.003), "dark")
	name, foot = f"launcher_main_{which}_right", one["store"] + 0.10      # the top of an R-77M
	if which == "aft":      # nothing else is carried there: the adapter is one piece with the launcher
		adapter(node.part, middle, y, foot, low, hooks)
		pair(nodes, name, node)
		return
	pair(nodes, name, node)      # here it is fitted with an R-77M alone: a heavy missile hangs from the hooks themselves
	rail = Node([middle, y, foot], None, name, "show", "stores", [[0.0, 0.0], [1.0, 1.0]])
	adapter(rail.part, middle, y, foot, low, hooks)
	pair(nodes, "adapter_right", rail)
	pair(nodes, "hooks_right", Node([hooks[0], y, low - spec["lug"]], None, name))


def adapter(part, middle, y, foot, low, hooks):
	# What an R-77M hangs from: its shoe, with the plates that steady the missile, and over it a beam as long as the launcher's
	# two hooks stand apart, where there is room for one between them
	first, last, deep = middle - 0.893, hooks[1] + 0.07, low - 0.012 - (foot + 0.05)
	part.add("shoe", box([middle if deep > 0.02 else (first + last) / 2, y, min(foot + 0.050, low - 0.012) / 2 + (foot + 0.010) / 2], (1.786 if deep > 0.02 else last - first, 0.070, min(0.040, low - 0.022 - foot)), bevel=0.006), "metal")
	if deep > 0.02:
		part.add("beam", box([(first + 0.12 + last) / 2, y, low - 0.012 - deep / 2], (last - first - 0.12, 0.052, deep + 0.006), bevel=0.006), "metal")
	for s in hooks:
		for w in (-0.045, 0.045):
			part.add("lug", box([s, y + w * 0.5, low + 0.002], (0.06, 0.020, 0.034), bevel=0.004), "chrome")
	for v in (-0.42, 0.42):
		part.add("sway", plate([(-0.095, -0.012), (-0.080, 0.022), (-0.03, 0.045), (0.03, 0.045), (0.080, 0.022), (0.095, -0.012), (0.070, -0.012), (0.045, 0.012), (-0.045, 0.012), (-0.070, -0.012)], [middle + v * 1.368 + 0.09, y, foot], [0, 1, 0], UP, 0.030, 0.004), "dark")


# --- under the wing's root --------------------------------------------------------------
def side(nodes, faces, Node, pair, share, steps):
	# The side bay's door, cut from its fairing, the bay behind it and its rail; the fairing left
	spec, fair = SPEC["side"], shape.FACTS["body"]["side_bay"]
	ridge = lambda s: float(shape.curved(fair["ridge"])(np.array(float(s))))
	tall = lambda s: float(shape.curved(fair["ridge"], 2)(np.array(float(s))))
	outer = lambda s: float(shape.curved(fair["outer"])(np.array(float(s))))
	front, aft = spec["front"], spec["aft"]
	along = np.linspace(front[0][0], aft[2][0], 14)
	inner = [[s, ridge(s) + 0.006] for s in along]
	line = [[front[0][0], ridge(front[0][0]) + 0.006], [front[1][0], outer(front[1][0]) + 0.03]] + [[s, outer(s) + 0.03] for s in np.linspace(front[1][0] + 0.3, aft[0][0] - 0.2, 9)] + [[aft[0][0], outer(aft[0][0]) + 0.03], aft[1]] + inner[::-1][:-1]
	shut, rest = cut(faces, line, "plan")
	over, top = shape.Sheet("upper"), {}
	def upper(s, y):   # the upper skin's height
		s = round(float(s), 3)
		if s not in top:
			top[s] = over.section(np.array([s]))[0][::-1]
		return float(np.interp(y, top[s][:, 0], top[s][:, 1]))
	def under(inner_faces):   # the door's own thickness kept inside the strake
		out = []
		for f in inner_faces:
			f = f.copy()
			for p in f:
				p[2] = min(p[2], upper(p[0], p[1]) - 0.004)
			out.append(f)
		return out
	a, b = (np.array([s, ridge(s) + 0.006, tall(s)]) for s in (along[0], along[-1]))
	node = Node(a, a - b, "body", "rotate", "bay.right.door", np.stack([steps, share * math.radians(spec["open"]["value"])], 1).tolist())
	if node.moved(np.array([[a[0], a[1] + 0.2, a[2] + 0.1]]), 0.5)[0, 2] > a[2] + 0.1:
		node.axis = -node.axis
	node.part.add("door", shut)
	node.part.add("door.inside", under(inward(shut, 0.016)), "metal")
	node.part.add("door.edge", under(edges(shut, 0.016)), "metal")
	pair(nodes, "bay_right_door", node)
	# the opening through the body's own skin behind the door, and the bay above it
	body = nodes["body"].part
	inboard = lambda s: float(shape.curved(fair["inner"])(np.array(float(s)))) + 0.001   # as far as the fairing goes, whose inner half is the bay's floor
	slant = lambda s: float(np.interp(s - LIP, [p[0] for p in line[:2]], [p[1] for p in line[:2]]))   # the door's front edge
	corner = next(s for s in np.arange(line[0][0], line[1][0], 0.002) if slant(s) > outer(s) - LIP)
	hole = [[line[0][0] + LIP, inboard(line[0][0])], [line[0][0] + LIP, line[0][1]]] + [[s, outer(s) - LIP] for s in np.linspace(corner, aft[0][0] - LIP, 12)] + [[aft[1][0] - 3 * LIP, aft[1][1] - LIP], [aft[2][0] - LIP, ridge(aft[2][0])]] + [[s, inboard(s)] for s in np.linspace(aft[2][0] - LIP, line[0][0] + LIP, 14)[:-1]]
	lost = []
	for i, (label, patch, finish) in enumerate(body.patches):
		if label.split(".")[0] in ("hull", "cowl"):
			port = label.endswith(".port")
			mark = [[s, -y] for s, y in hole][::-1] if port else hole
			gone, kept = cut(patch, mark, "plan", lambda m, n: n[2] < 0 and abs(m[1]) > 2.3)
			body.patches[i] = (label, kept, finish)
			if not port:
				lost += gone
	foot = lambda s, y: float(shape.below(s, y)[0])
	def roof(s, y):   # close under the skin, for the missile's fin
		high, low = upper(s, y), foot(s, y)
		return high - float(np.clip((high - low) * 0.35, 0.003, 0.004))
	ring = np.array(hole)
	mean = ring.mean(0)
	draw = lambda p: p + np.where(p[..., 1:] > mean[1], [0, 0.010], (mean - p) * 0.002)   # undercut outboard, where the missile's wing turns out past the edge
	small = draw(ring)
	walls, ceiling = [], []
	for a, b in rim(lost, SEAMS[:1]):   # from the hole's own edge up to the roof
		p, q = a[:3], b[:3]
		u, v = ([*draw(c[:2]), roof(*draw(c[:2]))] for c in (p, q))
		way = np.cross(q - p, [0, 0, 1.0])
		if way[:2] @ (mean - p[:2]) < 0:
			way = -way
		walls += flat([p, q, v], way) + flat([p, v, u], way)
	low = np.linspace(small[:, 0].min(), small[:, 0].max(), 12)
	def span(s):   # the roof's reach across at a station
		y = []
		for p, q in zip(small, np.roll(small, -1, 0)):
			if min(p[0], q[0]) - 1e-9 <= s <= max(p[0], q[0]) + 1e-9 and abs(q[0] - p[0]) > 1e-9:
				y.append(p[1] + (q[1] - p[1]) * (s - p[0]) / (q[0] - p[0]))
		return min(y), max(y)
	marks = np.unique(np.concatenate([low, small[:, 0]]))
	for s, t in zip(marks, marks[1:]):
		if t - s < 1e-4:
			continue
		(a0, a1), (b0, b1) = span(s + 1e-6), span(t - 1e-6)
		for k in range(4):
			w0, w1 = k / 4, (k + 1) / 4
			c = [(s, a0 + (a1 - a0) * w0), (t, b0 + (b1 - b0) * w0), (t, b0 + (b1 - b0) * w1), (s, a0 + (a1 - a0) * w1)]
			c3 = [[x, y, roof(x, y)] for x, y in c]
			for tri in ((0, 1, 2), (0, 2, 3)):
				p = np.array([c3[j] for j in tri])
				if np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) > 1e-8:
					ceiling += flat(p, -UP)
	mid = lambda f: f[:, :3].mean(0)
	floor = [f for f in rest if along[0] - 0.05 < mid(f)[0] < along[-1] + 0.05 and mid(f)[1] < ridge(mid(f)[0]) + 0.01]
	body.add("side_bay.floor", inward(floor, 0.012), "metal", both=True)
	for s, way in ((along[0], 1), (along[-1], -1)):   # its ends, between the skin and the fairing
		y0, y1 = inboard(s) - 0.01, ridge(s) + 0.004
		walls += flat([[s, y0, foot(s, y0)], [s, y1, foot(s, y1) + 0.01], [s, y1, tall(s) + 0.004]], [way, 0, 0])
	body.add("side_bay.wall", walls, "metal", both=True)
	body.add("side_bay.roof", ceiling, "metal", both=True)
	for s in (9.1, 9.45, 9.8, 10.15, 10.5, 10.8, 11.85):   # none where the missile's wings lie
		y0, y1 = span(s)
		y0, y1 = y0 + 0.002, y1 - 0.012
		body.add("side_bay.frame", plate([(y0, foot(s, y0) + 0.02), (y0 + 0.010, foot(s, y0) + 0.03), (y0 + 0.010, roof(s, y0) - 0.012), (y1 - 0.02, roof(s, y1) - 0.012), (y1, roof(s, y1) + 0.004), (y0, roof(s, y0) + 0.004)], [s, 0, 0], [0, 1, 0], UP, 0.012), "metal", both=True)
	launcher_side(nodes, Node, pair, share, steps, roof, inboard)
	return rest


def carried():
	# The starboard side bay's missile as it lies stowed: its nose, the way to its tail and the way its hangers face
	one = SPEC["side"]["rail"]
	nose, tail = np.array(one["stowed"], float)
	way, lean = unit(tail - nose), math.radians(one["lean"])
	up = np.array([0, -math.sin(lean), math.cos(lean)])
	return nose, way, unit(up - way * (up @ way))


def linkage():
	# How the side bay's launcher comes out, its arms turning in one plane, which holds the jet's length and leans as the
	# missile's hangers do: that plane's normal, positive turning the arms out; the arms' way stowed; where each ends on the
	# launcher and turns in the bay; how far the arms turn and how far the launcher does
	one, arms = SPEC["side"]["rail"], SPEC["side"]["arms"]
	nose, way, up = carried()
	lean = math.radians(one["lean"])
	normal = np.array([0, math.cos(lean), math.sin(lean)])
	along = unit(way - (way @ normal) * normal)
	turned = lambda v: math.atan2(v @ np.cross(normal, along), v @ along)
	stowed, last = np.array(one["stowed"], float), np.array(one["out"], float)
	middle, there = stowed.mean(0), last.mean(0)
	there = there - ((there - middle) @ normal) * normal
	angle = turned(last[1] - last[0])
	ends, pivots, reach = [], [], []
	for t in arms["at"]:
		end = nose + way * t + up * arms["depth"]
		d = there + spun(end - middle, normal, angle) - end
		ends.append(end)
		pivots.append(end - along * float(d @ d / (-2 * d @ along)))   # it lies straight aft from its pivot stowed
		reach.append(turned(end + d - pivots[-1]))
	return normal, along, ends, pivots, reach, angle


def spun(v, axis, angle):
	# A vector turned about a line through the origin
	return v * math.cos(angle) + np.cross(axis, v) * math.sin(angle) + axis * (axis @ v) * (1 - math.cos(angle))


def launcher_side(nodes, Node, pair, share, steps, roof, inboard):
	# The side bay's launcher on its two arms, which carry it out, down and ahead, the missile along its outer side all the way
	arms = SPEC["side"]["arms"]
	nose, way, up = carried()
	normal, along, ends, pivots, reach, angle = linkage()
	out = np.cross(normal, along)
	names = ("bay_right_arm_fore", "bay_right_arm_aft")
	turns = [share * reach[0]]
	aft = []
	for turn in turns[0]:   # the aft arm keeps its end on the launcher
		end = pivots[0] + spun(ends[0] - pivots[0], normal, turn) + spun(ends[1] - ends[0], normal, angle * turn / reach[0]) - pivots[1]
		aft.append(math.atan2(end @ out, end @ along))
	turns.append(np.array(aft))
	body = nodes["body"].part
	for name, end, pivot, turn in zip(names, ends, pivots, turns):
		node = Node(pivot, normal, "body", "rotate", "bay.right.rail", np.stack([steps, turn], 1).tolist())
		long = float((end - pivot) @ along)
		top = next(t for t in np.arange(0.03, 0.4, 0.005) if (pivot - out * t)[2] > roof(*(pivot - out * t)[:2]) or (pivot - out * t)[1] < inboard(pivot[0]))
		for m in (-1, 1):
			node.part.add("arm", plate([(-0.028, -0.010), (-0.010, -0.028), (long + 0.008, -0.026), (long + 0.026, -0.008), (long + 0.026, 0.008), (long + 0.008, 0.026), (-0.010, 0.028), (-0.028, 0.010)], pivot + normal * 0.045 * m, along, -out, 0.012, 0.002), "metal")
			body.add("side_bay.bracket", plate([(-0.03, -0.028), (0.03, -0.028), (0.085, top), (-0.085, top)], pivot + normal * 0.066 * m, along, -out, 0.012, 0.002), "metal", both=True)
			node.part.add("arm.pin", rod(pivot + normal * 0.034 * m, pivot + normal * 0.078 * m, 0.014, columns=12, bevel=0.003), "chrome")
		pair(nodes, name, node)
	node = Node(ends[0], normal, names[0], "rotate", "bay.right.rail", np.stack([steps, turns[0] * (angle / reach[0] - 1)], 1).tolist())
	first, last = arms["launcher"]
	at = lambda t, h: nose + way * t + up * h
	bare = arms["fairing"]
	node.part.add("rail", box(at((bare + last) / 2, 0.111), (last - bare, 0.052, 0.056), way, up, 0.007), "metal")
	node.part.add("rail.shoe", box(at((bare + 3.05) / 2, 0.089), (3.05 - bare, 0.010, 0.030), way, up, 0.002), "dark")
	node.part.add("rail.fairing", plate([(first, 0.100), (first + 0.05, 0.087), (bare, 0.087), (bare + 0.06, 0.112), (bare, 0.150), (first + 0.25, 0.158), (first + 0.05, 0.135)], nose, way, up, 0.066, 0.008), "cream")
	node.part.add("rail.end", box(at(last - 0.09, 0.105), (0.17, 0.080, 0.074), way, up, 0.010), "dark")
	for end in ends:
		node.part.add("rail.pin", rod(end - normal * 0.056, end + normal * 0.056, 0.013, columns=12, bevel=0.003), "chrome")
	pair(nodes, "bay_right_rail", node)
