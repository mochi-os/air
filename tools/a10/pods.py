# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's gear pods under the crank of the wing (exterior.py's Model): each one's body, the well its wheel lies half out of,
# its doors cut from the skin itself, and the dispenser cells in its tail. In exterior.py's order: FS, BL, WL; a pod's own
# plan is FS and how far in toward the body from its middle line. The numbers are facts.json's `pod`.
import numpy as np

import airframe
import legs
import mesh
import rig
import surfaces

FACTS = airframe.FACTS["pod"]
SIDES = ((1, "right"), (-1, "left"))
MIDDLE = FACTS["middle"]
wide, low, top = (airframe.curved(np.array(FACTS[k]["at"], float)) for k in ("wide", "low", "top"))
swell, swell_foot = (airframe.curved(np.array(FACTS["blister"][k], float)) for k in ("at", "foot"))
deep_aft, below_aft, roof_aft = (airframe.curved(np.array(FACTS["section"]["aft"], float), k) for k in (1, 2, 3))
OUTLINES = {k: np.array(v, float) for k, v in FACTS["outlines"].items()}


def section(s, count=44):
	"""Half a section from the middle of the bottom round to the middle of the top: out from the middle line, WL. A domed
	belly, upright sides and a domed roof, each a power curve that squares up from the cone to the full body."""
	f = FACTS["section"]
	a, z0, z1 = max(float(wide(s)), 1e-3), float(low(s)), float(top(s))
	tall = max(z1 - z0, 1e-3)
	full = eased((s - f["over"][0]) / (f["over"][1] - f["over"][0]))
	sink = min(f["belly"], 0.47 * a, 0.46 * tall)
	rise = min((f["roof"][0] + (f["roof"][1] - f["roof"][0]) * full) * a, tall - sink) * 0.999
	n, k = f["below"][0] + (f["below"][1] - f["below"][0]) * full, 2 / f["above"]
	if s > f["aft"][0][0]:          # rounder below behind the wheel, flat above under the flap
		sink, n = min(float(deep_aft(s)), 0.6 * tall), float(below_aft(s))
		rise = min(rise, float(roof_aft(s)), tall - sink - 1e-3)
	n = 2 / n
	t = np.linspace(0, np.pi / 2, 40)
	belly = np.column_stack([a * np.sin(t) ** n, z0 + sink * (1 - np.cos(t) ** n)])
	roof = np.column_stack([a * np.cos(t) ** k, z1 - rise + rise * np.sin(t) ** k])
	return mesh.even(np.vstack([belly, roof]), count)


def eased(v):
	v = np.clip(v, 0, 1)
	return v * v * (3 - 2 * v)


def blister(s, inward):
	"""How far the underside swells down over the axle: full from its foot line outboard to the wheel, drawn in again behind it."""
	s, inward = np.asarray(s, float), np.asarray(inward, float)
	f = FACTS["blister"]
	near = eased((swell_foot(s) - inward) / f["rise"])
	behind = eased((s - f["behind"][0]) / (f["behind"][1] - f["behind"][0]))
	far = eased((inward - f["far"][0]) / (f["far"][1] - f["far"][0]))
	return swell(s) * near * (1 - behind * (1 - far)) * eased((inward + 9) / 5)


def body(s, side):
	"""Rings of the whole pod at stations: up its inboard half from the keel, over and down its outboard one. The inboard half's
	columns keep to the blister's foot and crest, so that its slope is one clean strip."""
	inner, outer = [], []
	for v in s:
		half = section(v)
		k = int(np.argmax(section(v, 400)[:, 0]))
		fine = section(v, 400)
		belly, rest = fine[: k + 1], fine[k:]
		a = belly[-1, 0]
		foot = min(float(swell_foot(v)), 0.86 * a)
		crest = foot - FACTS["blister"]["rise"] * foot / float(swell_foot(v))
		far = np.array(FACTS["blister"]["far"]) * foot / float(swell_foot(v))
		y = np.concatenate([np.linspace(0, far[0], 4)[:-1], np.linspace(far[0], far[1], 4)[:-1], np.linspace(far[1], crest, 4)[:-1], np.linspace(crest, foot, 8)])
		low_ = np.column_stack([y, np.interp(y, belly[:, 0], belly[:, 1])])
		corner = mesh.even(np.vstack([low_[-1:], belly[belly[:, 0] > foot + 1e-6]]), 9)[1:]
		up = np.vstack([low_, corner, mesh.even(rest, 24)[1:]])
		n = len(low_) + len(corner)
		drop = np.where(np.arange(len(up)) < n, blister(v, up[:, 0]), 0)
		inner.append(np.column_stack([np.full(len(up), v), MIDDLE - up[:, 0], up[:, 1] - drop]))
		low_side = np.arange(len(half)) <= np.argmax(half[:, 0])
		outer.append(np.column_stack([np.full(len(half), v), MIDDLE + half[:, 0], half[:, 1] - low_side * blister(v, -half[:, 0])])[-2:0:-1])
	return np.concatenate([np.array(inner), np.array(outer)], 1) * [1, side, 1]


def cut(part, outline, side):
	"""What of a part's underside lies within an outline of the plan, and the rest."""
	some, rest = mesh.chosen(part, lambda c, n: n[:, 2] < -0.25)
	plan = lambda v: np.column_stack([v[:, 0], MIDDLE - v[:, 1] * side])
	some, other = mesh.clip(mesh.scored(some, plan, outline, 12), lambda v: mesh.distance(plan(v), outline))
	if not some.faces:
		raise ValueError("the opening cuts nothing")
	return some, mesh.joining(rest, other)


def under(s, inward):
	"""The waterline of a pod's underside at a station and a distance in from its middle line, the dispenser housing's included."""
	q = section(s, 60)
	k = int(np.argmax(q[:, 0])) + 1
	own = float(np.interp(abs(inward), q[:k, 0], q[:k, 1]) - blister(s, inward))
	h = FACTS["housing"]
	if h["ends"][0] < s <= h["ends"][1] and abs(inward - h["middle"]) < h["half"]:
		return min(own, float(floor(s)))
	return own


def floor(s):
	"""The waterline of the dispenser housing's underside: nearly level, then closing up to the pod's tip."""
	h = FACTS["housing"]
	(a, z0), (b, z1) = h["floor"]
	t = np.clip((np.asarray(s, float) - b) / (h["ends"][2] - b), 0, 1)
	return np.interp(s, [a, b], [z0, z1]) + (h["tip"] - z1) * t ** h["swell"]


def housing(side, word):
	"""The box the dispenser's cells stand in, hung under the pod's tail: a level floor between upright sides, its toe drawn in
	with the tail's plan and up to its tip. Its sides end inside the pod."""
	h, part = FACTS["housing"], mesh.Part()
	first, last, tip = h["ends"]
	aft = last + (tip - last) * np.linspace(0, 1, 22) ** 0.8
	def ring(s):
		half = min(h["half"], max(float(wide(s)) - h["inset"], 0.05))          # square to the floor's end, then inside the plan
		full = eased((s - last) / 3)
		z, r = float(floor(s)), min(h["corner"][0] + (h["corner"][1] - h["corner"][0]) * full, 0.9 * half)
		head = max(under(s, half + 0.02) + 0.6, z + 0.2)
		head = min(head, float(top(s)) - 0.1)
		r = min(r, 0.8 * (head - z))
		t = np.linspace(0, np.pi / 2, 7)
		y = np.concatenate([[half, half], half - r + r * np.cos(t), np.linspace(half - r, 0, 6)[1:]])
		w = np.concatenate([[head, (head + z + r) / 2], z + r - r * np.sin(t), np.full(5, z)])
		y, w = np.concatenate([y, -y[-2::-1]]), np.concatenate([w, w[-2::-1]])
		return np.column_stack([np.full(len(y), s), (MIDDLE - h["middle"] * eased((tip - s) / (tip - last)) - y) * side, w])
	for name, s in (("floor", np.linspace(first, last, 10)), ("toe", aft)):
		mesh.loft(part, f"pod.housing.{name}.{word}", np.array([ring(v) for v in s]), "paint", facing=(0, 0, -1))
	rim = ring(first)
	mesh.cap(part, f"pod.housing.front.{word}", rim, "paint", rim.mean(0) + [30, 0, 0])
	return part


def over(s, inward):
	"""The waterline of its upper side, the same way."""
	q = section(s, 60)
	k = int(np.argmax(q[:, 0]))
	return float(np.interp(-abs(inward), -q[k:, 0], q[k:, 1]))


def edge(outline, step=1.2):
	"""An outline's points no further apart than a step."""
	p = np.vstack([outline, outline[:1]])
	out = [a + (b - a) * np.linspace(0, 1, max(2, int(np.ceil(np.hypot(*(b - a)) / step)) + 1))[:-1, None] for a, b in zip(p, p[1:])]
	return np.vstack(out)


def recess(m, node, name, outline, side, skins, deep, finish, floor=None, least=1.0):
	"""Walls up from an opening to a flat back `deep` waterline, at least so far over the skin, in the finish the inside wears."""
	p = edge(outline, 0.2)
	foot = np.column_stack([p[:, 0], (MIDDLE - p[:, 1]) * side])
	found = np.array([mesh.heights(skin, foot) for skin in skins], float)          # on the lowest skin's own faces, so no crack shows: nan where one has none
	foot = np.column_stack([foot, np.nanmin(found, 0)])
	head = foot.copy()
	head[:, 2] = [max(min(deep, over(s, y) - 1.2), under(s, y) + least) for s, y in p]     # inside the skin above it
	middle = foot.mean(0)
	m.loft(node, f"{name}.wall", np.array([foot, (foot + head) / 2, head]), finish, closed=True, inside=middle, inward=True, smooth=False)
	m.cap(node, f"{name}.back", head, floor or finish, middle + [0, 0, 400])


def across(outline, s):
	"""Where an outline's near and far sides lie at a station."""
	a, b = outline, np.roll(outline, -1, 0)
	cut = (np.minimum(a[:, 0], b[:, 0]) <= s) & (s < np.maximum(a[:, 0], b[:, 0]))
	y = a[cut, 1] + (s - a[cut, 0]) / (b[cut, 0] - a[cut, 0]) * (b[cut, 1] - a[cut, 1])
	return float(y.min()), float(y.max())


def inside(piece, name, word, side):
	"""What stiffens a door on its inner face: the rear one's pressed pan and beads, the rim of the plate over the axle."""
	lift = lambda p, up: np.array([[s, (MIDDLE - y) * side, under(s, y) + up] for s, y in p])
	if name == "door":
		p = edge(legs.rounded(FACTS["pan"], 1.8, 7), 1.5)
		rings = np.array([lift(p, 0.2), lift(legs.drawn(p, 0.25), 0.75), lift(legs.drawn(p, 1.1), 1.0)])
		mesh.loft(piece, f"pod.{name}.pan.{word}", rings, "bay", closed=True, facing=(0, 0, 1), smooth=False)
		# its top in rows across from one side of that outline to the other, all of it on the door's own curve
		top = legs.drawn(p, 1.1)
		run = np.unique(top[:, 0].round(4))
		run = run[np.concatenate([[True], np.diff(run) > 0.02])]
		run[[0, -1]] += 0.002, -0.002
		sides = np.array([across(top, v) for v in run])
		rows = np.array([lift(np.column_stack([np.full(10, v), np.linspace(a, b, 10)]), 1.0) for v, (a, b) in zip(run, sides)])
		mesh.loft(piece, f"pod.{name}.pan.top.{word}", rows, "bay", facing=(0, 0, 1), smooth=False)
		seat = lambda q: np.interp(-mesh.distance(q, p), [0, 0.25, 1.1], [0.2, 0.75, 1.0]) - 0.1          # a little under the pan's own face
		for i, (y, a, b) in enumerate(((-0.6, 431.0, 455.0), (2.6, 431.0, 455.5), (5.8, 431.0, 451.5), (8.4, 432.0, 446.0))):
			run = np.linspace(a, b, 17)
			t = np.linspace(0, np.pi, 7)
			size = 0.62 * np.sin(np.linspace(0.12, np.pi - 0.12, 17)) ** 0.35
			plan = [np.column_stack([np.full(7, s), y + r * np.cos(t) * 1.25]) for s, r in zip(run, size)]
			rib = np.array([np.vstack([lift([q], up)[0] for q, up in zip(row, seat(row) + r * np.sin(t))]) for row, r in zip(plan, size)])
			mesh.loft(piece, f"pod.{name}.bead.{word}", rib, "bay", facing=(0, 0, 1), copy=i)
			for k in (0, -1):
				mesh.cap(piece, f"pod.{name}.bead.end.{word}", rib[k], "bay", rib[8].mean(0), copy=2 * i - k)
	if name == "shin_door":         # a raised flange round it
		rings = np.array([lift(legs.rounded(legs.drawn(OUTLINES[name], by), 1.6, 6), up) for by, up in ((0.15, 0.2), (0.2, 0.65), (0.95, 0.65), (1.0, 0.2))])          # rounded after it is drawn in, or its sharp corners cross over
		mesh.loft(piece, f"pod.{name}.flange.{word}", rings, "bay", closed=True, facing=(0, 0, 1), smooth=False)
	if name == "foot_door":
		p = edge(OUTLINES[name], 0.4)
		deep = np.maximum(blister(p[:, 0], p[:, 1]), 0.3)
		foot = lambda by: np.array([[s, (MIDDLE - y) * side, under(s, y) + 0.06] for s, y in legs.drawn(p, by)])          # down in the plate where that slopes
		head = lambda by: np.array([[q[0], (MIDDLE - q[1]) * side, under(*o) + 0.22 + d] for q, o, d in zip(legs.drawn(p, by), p, deep)])
		mesh.loft(piece, f"pod.{name}.rim.{word}", np.array([foot(0.02), head(0.02), head(0.25), foot(0.25)]), "bay", closed=True, smooth=False)


def fit(m):
	first, last = FACTS["ends"]
	s = np.concatenate([first + 24 * np.linspace(0, 1, 22) ** 2, np.linspace(first + 24, 424, 76)[1:], np.linspace(424, last - 32, 34)[1:], last - 32 * np.linspace(1, 0, 24)[1:] ** 1.7])
	split = FACTS["cone"]
	s = np.unique(np.concatenate([s, [split]]))
	for side, word in SIDES:
		k = np.array([1, side, 1])
		node = "airframe"
		rings = body(s, side)
		black = side == 1      # the starboard pod's cone is black, the port one's in body colour
		skin = mesh.Part()
		mesh.loft(skin, f"pod.{word}", rings, lambda i, j: "black" if black and s[i] < split - 1e-6 else "paint", closed=True, along=2, round_=2)
		mesh.cap(skin, f"pod.nose.{word}", rings[0], "black" if black else "paint", rings[3].mean(0))
		mesh.cap(skin, f"pod.tail.{word}", rings[-1], "paint", rings[-4].mean(0))
		whole = skin
		_, skin = cut(skin, OUTLINES["wheel"], side)
		for name in ("foot_door", "shin_door", "door"):
			piece, skin = cut(skin, OUTLINES[name], side)
			piece = mesh.thick(piece, f"pod.{name}.{word}", 0.25, "bay", "bay")
			inside(piece, name, word, side)
			if name == "foot_door":          # drawn as it stands on the closed oleo, as its joint is (gear.py)
				leg = legs.Main(side)
				piece.vertices = [tuple(v) for v in leg.tilted(leg.lowered(np.array(piece.vertices)), leg.drop)]
			m.add(f"gear_{word}_{name}", piece)
		for outline in (mouthed(), OUTLINES["slot"]):          # the slivers left between the doors go too
			_, skin = cut(skin, outline, side)
		box = housing(side, word)
		skins = [whole, box]
		for i, cell in enumerate(cells()):
			_, skin = cut(skin, cell, side)
			_, box = cut(box, cell, side)
			recess(m, node, f"pod.cell.{word}.{i}", cell, side, skins, FACTS["cells"]["back"], "gap", "dark")
		m.add(node, skin)
		m.add(node, box)
		recess(m, node, f"pod.slot.{word}", OUTLINES["slot"], side, skins, 0, "gap", "dark", least=0.4)          # shallow: the well is behind it
		well(m, node, word, side, whole)


def cells():
	"""The four dispenser cells' outlines."""
	c = FACTS["cells"]
	(s0, s1), (y0, y1), gap = c["along"], c["across"], c["gap"] / 2
	a, b = (s0 + s1) / 2, (y0 + y1) / 2
	return [np.array([[p, r], [q, r], [q, t], [p, t]]) for p, q in ((s0, a - gap), (a + gap, s1)) for r, t in ((y0, b - gap), (b + gap, y1))]


def breadth(s, w):
	"""Half the pod's width at a station and waterline."""
	q = section(float(s), 80)
	k = int(np.argmax(q[:, 0]))
	return float(np.interp(w, q[: k + 1, 1], q[: k + 1, 0]) if w < q[k, 1] else np.interp(-w, -q[k:, 1][::-1], q[k:, 0][::-1]))


def mouthed():
	"""The well's whole opening: under the wheel, the doors and the gap aft of them."""
	q = OUTLINES["well"]
	end = [k for k, (s, y) in enumerate(q) if 459.05 < s < 460 and -4.9 < y < 5.99]          # the rear door's inboard corner stays, as its cut goes round it
	aft = OUTLINES["vent"]
	aft = aft[aft[:, 0] > 460.05]
	aft = aft[np.argsort(-np.arctan2(aft[:, 1], aft[:, 0] - 464))]          # round from the inboard side to the outboard one
	return through(np.vstack([q[:end[0]], aft, q[end[-1] + 1:]]), np.vstack([OUTLINES[k] for k in ("foot_door", "shin_door", "door")]))


def through(outline, corners, near=0.02):
	"""An outline taken through each of the corners that lies by an edge of it: cut a hair to one side of a door's corner, the skin's would stand inside the door."""
	out = []
	for a, b in zip(outline, np.roll(outline, -1, 0)):
		out.append(a)
		long = np.linalg.norm(b - a)
		along, off = (corners - a) @ (b - a) / long, np.abs((corners - a) @ [a[1] - b[1], b[0] - a[0]]) / long
		on = np.flatnonzero((along > near) & (along < long - near) & (off < near) & (off > 1e-9))
		out += [corners[k] for k in on[np.argsort(along[on])]]
	return np.array(out)


def running(s):
	"""Stations that only run on, a stretch that stood still spread over its neighbours."""
	t = np.arange(len(s))
	keep = np.concatenate([[True], np.diff(s) > 1e-6])
	return np.interp(t, t[keep], s[keep])


def _underside():
	"""The wing's lower skin over the pod: FS, WL from its leading edge aft."""
	p = surfaces.Wing().point(np.linspace(0, 0.8, 400)[None] ** 2, np.array([[MIDDLE]]), -1)[0][:, :2]
	return p[np.concatenate([[True], p[1:, 0] > np.maximum.accumulate(p[:-1, 0])])]


UNDERSIDE = _underside()
ROOM = FACTS["room"]          # what the well takes out of the wing, whose skins stop there (wing.py)


def ceiling(s):
	"""How high the well goes at a station: its own roof ahead of the wing, through the wing's leading edge at that height, then a
	little way into its underside."""
	own = min(FACTS["back"], over(s, 0) - 1.5)
	if s < ROOM["nose"][0]:
		return own
	own = min(own, ROOM["top"] - 0.4)
	if s < ROOM["nose"][1]:
		return own
	return min(own, float(np.interp(s, *UNDERSIDE.T)) + ROOM["into"] * float(np.interp(s, [ROOM["aft"] - 5, ROOM["aft"] - 0.5], [1, -0.15])))


def well(m, node, word, side, whole):
	"""One space over the wheel, its strut, the rear door and what moves them: no wider than its mouth at the skin, and above
	it out to the pod's sides and aft over the jack's foot."""
	lip = edge(mouthed())
	lip = np.roll(lip, -int(np.argmin(lip[:, 0])), 0)
	p = legs.drawn(lip, -0.3)
	brim = np.column_stack([lip[:, 0], (MIDDLE - lip[:, 1]) * side])
	brim = np.column_stack([brim, mesh.heights(whole, brim)])          # on the skin's own faces, so no crack shows
	foot = np.array([[s, (MIDDLE - y) * side, under(s, y) + 0.12] for s, y in p])
	foot[:, 2] = np.maximum(foot[:, 2], brim[:, 2] + 0.06)          # never below the skin's edge, or its back shows past it
	# the plan above the lip: each column on its own side of the pod, its station only ever running on
	turn, first, last = int(np.argmax(p[:, 0])), p[:, 0].min(), p[:, 0].max()
	way = np.sign(p[: turn + 1, 1].mean() - p[turn:, 1].mean())
	s = np.concatenate([np.maximum.accumulate(p[: turn + 1, 0]), np.maximum.accumulate(p[:turn:-1, 0])[::-1]])
	s = np.concatenate([running(s[: turn + 1]), running(s[turn + 1:][::-1])[::-1]])
	hand = np.where(np.arange(len(s)) <= turn, way, -way)
	near = lambda d, c: (1 - (1 - np.clip(d / c, 0, 1)) ** 3) ** (1 / 3)
	full = near(s - first, 5.0) * near(last - s, 3.0) * hand
	ease = lambda v, n=9: np.convolve(np.concatenate([v[-n:], v, v[:n]]), np.hanning(n + 2)[1:-1] / np.hanning(n + 2).sum(), "same")[n:-n]
	floor = np.maximum(ease(foot[:, 2], 19) + 1.3, foot[:, 2] + 0.35)
	s = np.clip(ease(s, 13), first, last)
	rings = [brim, foot, np.column_stack([foot[:, :2], floor])]
	deep = np.array([max(ceiling(a + d) for d in (-1.5, 0, 1.5)) + 0.2 for a in s])          # tucked over the roof
	for k in np.linspace(0.04, 1, 11):
		w = floor + (deep - floor) * k
		out = np.array([breadth(a, z) for a, z in zip(s, w)]) - 1.0
		rings.append(np.column_stack([s, (MIDDLE - full * out) * side, w]))
	middle = rings[0].mean(0)
	# the lip follows the skin's edge more closely than the wall over it: a straight inch and a fifth leaves slits
	t = np.linspace(0, len(lip), 3 * len(lip), endpoint=False)
	along = lambda q, t: np.column_stack([np.interp(t, np.arange(len(lip) + 1), np.append(c, c[0])) for c in q.T])
	level = lambda t: np.array(mesh.heights(whole, along(brim, t % len(lip))[:, :2]), float)
	for _ in range(5):          # and closer again where the skin's faces bend between two of its columns
		ends = np.append(t, len(lip))
		between, high = (ends[1:] + ends[:-1]) / 2, level(ends)
		t = np.sort(np.concatenate([t, between[np.abs(level(between) - (high[1:] + high[:-1]) / 2) > 0.01]]))
	fine, low, over = along(brim, t), along(foot, t), along(rings[2], t)
	fine[:, 2] = level(t)
	low[:, 2] = np.maximum(low[:, 2], fine[:, 2] + 0.06)
	m.loft(node, f"pod.well.lip.{word}", np.array([fine, low, over]), "bay", closed=True, inside=middle, inward=True, smooth=False)
	m.loft(node, f"pod.well.{word}", np.array(rings[2:]), "bay", closed=True, inside=middle, inward=True)
	steps = np.array(ROOM["nose"])
	roof = np.unique(np.concatenate([np.linspace(first, last, 30), steps, steps - 0.01, [ROOM["aft"] - 5, ROOM["aft"] - 0.5]]))
	lid = np.array([[[s, (MIDDLE - y * (breadth(s, w) - 0.95)) * side, w] for y in (-1, -0.5, 0, 0.5, 1)] for s, w in ((s, ceiling(s)) for s in roof)])
	m.loft(node, f"pod.well.back.{word}", lid, "bay", facing=(0, 0, -1), smooth=False)
