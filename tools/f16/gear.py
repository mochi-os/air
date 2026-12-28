# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16's undercarriage, drawn down and parked, in inches of FS, BL and WL (exterior.py's frame). facts.json's
# `undercarriage` says which places are solved from photos and which are guessed.
#
# A main leg is a wishbone: a tubular arm and a drag brace, pivoted on nearly one line in the well, meet at a knuckle
# that carries the axle on an upright kingpin, and a shock strut stands on the knuckle. The wheel rises and falls by
# the wishbone turning about that line. To stow, arm and strut swing forward together about the line through their two
# pivots, the brace folding, and the axle turns about the kingpin so the wheel lies under the duct. The nose leg folds
# aft, turning a quarter turn as it goes. The starboard main leg is drawn and the port one is its mirror image.
import numpy as np

import airframe
import mesh
import rig
from fittings import around, beam, between, coil, hose, jack, mirrored, pierced, pin, shackle, unit, unwrapped, web

FACTS = airframe.FACTS
GEAR = FACTS["undercarriage"]
MAIN, NOSE, STROKE, DOORS = GEAR["main"], GEAR["nose"], GEAR["stroke"], GEAR["doors"]
TYRES = {"main": (13.87, 8.75, 7.85), "nose": (9.0, 5.7, 4.8)}     # radius and width from the tyres' sizes in facts `gear`; the rim's flange, dvids908745 and dvids2837565
METRE = 0.0254
SPIN = [[-np.pi, -np.pi], [np.pi, np.pi]]
curved = airframe.curved
at = lambda v: np.array(v, float)


# --- the skin and the duct about the wells -----------------------------------------------------------------------------
STEP = airframe.BODY["step"]
fore, aft = airframe.Skin("intake"), airframe.Skin("body")
STATIONS = np.arange(176.0, 358.1, 0.5)
ACROSS = np.arange(0.0, 24.1, 0.25)


def _under():
	rows = []
	for skin, some in ((fore, STATIONS[STATIONS < STEP]), (aft, STATIONS[STATIONS >= STEP])):
		for half in skin.half(some):
			k = half[:, 0].argmax() + 1
			rows.append(np.interp(ACROSS, half[:k, 0], half[:k, 1]))
	return np.array(rows)


UNDER = _under()
PATH = np.array(FACTS["duct"]["path"], float)
_middle, _wide, _tall = (curved(PATH[:, [0, k]]) for k in (1, 2, 3))


def belly(s, b):
	"""The waterline of the skin's underside at a station and buttline."""
	s, b = np.broadcast_arrays(np.asarray(s, float), np.abs(np.asarray(b, float)))
	x, y = np.clip((s - STATIONS[0]) / 0.5, 0, len(STATIONS) - 1.001), np.clip(b / 0.25, 0, len(ACROSS) - 1.001)
	i, j = x.astype(int), y.astype(int)
	p, q = x - i, y - j
	return (UNDER[i, j] * (1 - q) + UNDER[i, j + 1] * q) * (1 - p) + (UNDER[i + 1, j] * (1 - q) + UNDER[i + 1, j + 1] * q) * p


def floor(s, b, off=0.0):
	"""The waterline of the duct's underside, `off` outside its skin."""
	s, b = np.broadcast_arrays(np.asarray(s, float), np.abs(np.asarray(b, float)))
	share = np.clip(b / (_wide(s) + off), 0, 0.999)
	return _middle(s) - (_tall(s) + off) * np.sqrt(1 - share ** 2)


# --- shared pieces -----------------------------------------------------------------------------------------------------
def opened(m, fields, pick):
	"""Takes what lies below zero in every field out of the airframe's skin."""
	some, rest = mesh.chosen(m.part("airframe"), pick)
	out = [rest]
	for field in fields:
		some, other = mesh.clip(some, field)
		out.append(other)
	m.parts["airframe"] = mesh.joining(*out)
	if not some.faces:
		raise ValueError("the opening cuts nothing")
	return some


def outlined(corners):
	"""The fields of a convex outline in plan, FS and BL."""
	p = np.asarray(corners, float)
	q = np.roll(p, -1, 0)
	turn = np.sign(np.sum(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]))
	return [lambda v, a=a, n=turn * np.array([b[1] - a[1], a[0] - b[0]]) / np.hypot(*(b - a)): (v[:, :2] - a) @ n for a, b in zip(p, q)]


def wheel(m, node, name, middle, size, out, holes, hub):
	"""A wheel about a level axle: a grooved tyre, a rim dished on its outer side with a ring of oval holes, a hub cap."""
	radius, width, rim = size
	w, middle = width / 2, at(middle)
	deep = radius - rim
	tread = [(k + d, radius - g) for k in (-0.5, -0.17, 0.17, 0.5) for d, g in ((-0.035, 0), (-0.022, 0.28), (0.022, 0.28), (0.035, 0))]
	profile = [(-0.60, rim), (-0.66, rim + 0.45), (-0.84, rim + deep * 0.14), (-0.97, rim + deep * 0.36), (-1.0, rim + deep * 0.56), (-0.95, rim + deep * 0.77), (-0.84, radius - deep * 0.085), (-0.68, radius - deep * 0.02),
		*tread, (0.68, radius - deep * 0.02), (0.84, radius - deep * 0.085), (0.95, rim + deep * 0.77), (1.0, rim + deep * 0.56), (0.97, rim + deep * 0.36), (0.84, rim + deep * 0.14), (0.66, rim + 0.45), (0.60, rim)]
	a = np.linspace(0, 2 * np.pi, 56, endpoint=False)
	ring = lambda y, r: np.stack([middle[0] + r * np.sin(a), np.full(len(a), middle[1] + y), middle[2] + r * np.cos(a)], -1)
	m.loft(node, f"{name}.tyre", [ring(k * w, r) for k, r in profile], "tyre", closed=True)
	face = 0.40 * w if hub else 0.30 * w
	for side in (-1, 1):
		outer = side == out
		dish = [(0.60 * w, rim), (0.66 * w, rim * 0.985), (0.64 * w, rim * 0.93), (0.52 * w, rim * 0.89), (face, rim * 0.80), (face * 0.96, rim * 0.50), (face * 1.15, rim * 0.42), (face * 1.5, rim * 0.38), (face * 1.5, rim * 0.02)] if outer else [(0.60 * w, rim), (0.66 * w, rim * 0.985), (0.60 * w, rim * 0.93), (0.10 * w, rim * 0.90), (0.04 * w, rim * 0.30), (0.04 * w, 0.05)]
		m.loft(node, f"{name}.rim.{side}", [ring(side * k, r) for k, r in dish], "wheel" if outer else (lambda i, j: "wheel" if i < 3 else "brake"), closed=True, inside=middle - [0, side * 4 * w, 0])
	for i in range(holes):     # dark ovals through the web, a bolt between each pair
		t = 2 * np.pi * i / holes
		q = np.linspace(0, 2 * np.pi, 14, endpoint=False)
		r, along = rim * 0.645 + rim * 0.15 * np.cos(q), rim * 0.085 * np.sin(q)
		y = middle[1] + out * (face * 0.985 + 0.05)
		oval = np.stack([middle[0] + r * np.sin(t) + along * np.cos(t), np.full(14, y), middle[2] + r * np.cos(t) - along * np.sin(t)], -1)
		m.cap(node, f"{name}.hole", oval, "gap", oval.mean(0) - [0, out, 0], copy=i)
	for i in range(holes if hub else holes // 2):
		t = 2 * np.pi * (i + 0.5) / (holes if hub else holes // 2)
		p = middle + [rim * 0.86 * np.sin(t), out * (0.50 * w), rim * 0.86 * np.cos(t)]
		m.tube(node, f"{name}.bolt", [p - [0, out * 0.1, 0], p + [0, out * 0.32, 0]], rim * 0.035, "steel", columns=6, copy=i)
	m.tube(node, f"{name}.cap", [middle + [0, out * y, 0] for y in (face * 1.4, face * 1.5 + 0.35, face * 1.5 + 0.55)], [rim * 0.30, rim * 0.27, rim * 0.17], "steel" if hub else "gear", columns=20)


def shank(m, node, name, base, way, profile, finish="gear", columns=24):
	"""A turned part along a line: profile of (distance, radius)."""
	base, way = at(base), unit(way)
	m.tube(node, name, [base + way * d for d, _ in profile], [r for _, r in profile], finish, columns=columns)


def placard(m, node, name, base, way, near, far, radius, facing, half):
	"""A black data plate wrapped on a tube, the middle of it toward `facing`."""
	u, v = around(way, facing)
	t = np.linspace(-half, half, 9)
	ring = lambda d: at(base) + unit(way) * d + (radius + 0.03) * (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v)
	m.loft(node, name, np.array([ring(near), ring(far)]), "plate", inside=at(base) + unit(way) * (near + far) / 2)


def lift(joint, turn, stroke, value):
	"""Keys on an oleo's drive, metres of wheel travel from hanging: value(turn at the travel)."""
	rows = np.linspace(0, sum(stroke), 11)
	return [[round(float(d) * METRE, 6), round(float(value(turn(d))), 6)] for d in rows]


# --- nose leg ----------------------------------------------------------------------------------------------------------
def nose_door(m):
	outline = at(DOORS["nose"]["outline"])
	piece = opened(m, outlined(outline), lambda c, n: (n[:, 2] < -0.3) & (c[:, 2] < 66) & (c[:, 0] > 176) & (c[:, 0] < 250))
	door = "gear_nose_door"
	m.add(door, mesh.thick(piece, "nose.door", 0.22, "bay", "bay"))
	(a, y), (b, _) = DOORS["nose"]["hinge"]
	fore_, aft_ = at([a, y, belly(a, y)]), at([b, y, belly(b, y)])
	tip = at(DOORS["nose"]["tip"])
	closed = at([184.4, -8.0, belly(184.4, 8.0)])
	way = unit(aft_ - fore_)
	opens = abs(between(closed - fore_, tip - fore_, way))
	if (np.cross(way, closed - fore_))[2] > 0:
		way = -way
	m.joint(door, fore_, None, "rotate", way, "gear.doors", rig.eased(opens))
	# the pan inside: a rim round it, a raised panel's seams, the round pocket the wheel lies in
	lay = lambda p, h: np.column_stack([p, belly(p[:, 0], p[:, 1]) + h])
	middle = outline.mean(0)
	line = np.vstack([p + (q - p) * np.linspace(0, 1, 9)[:-1, None] for p, q in zip(outline, np.roll(outline, -1, 0))])
	draw = lambda by: line - unit_rows(line - middle) * by
	m.loft(door, "nose.door.rim", np.array([lay(draw(0.5), 0.2), lay(draw(0.55), 0.95), lay(draw(1.3), 0.95), lay(draw(1.9), 0.25)]), "bay", inside=(middle[0], middle[1], 40), closed=True, smooth=False)
	t = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	pocket = lambda r, r2: at([228.0, 0.6]) + np.column_stack([np.cos(t) * r, np.sin(t) * r2])
	m.loft(door, "nose.door.pocket", np.array([lay(pocket(9.4, 8.0), 0.24), lay(pocket(9.1, 7.7), 0.42), lay(pocket(8.6, 7.2), 0.42), lay(pocket(7.6, 6.2), 0.26)]), "bay", closed=True, inside=(228, 0.6, 40))
	boss = at([228.0, 0.6])
	m.loft(door, "nose.door.boss", np.array([lay(boss + np.column_stack([np.cos(t), np.sin(t)]) * r, h) for r, h in ((2.6, 0.24), (2.3, 0.34), (0.3, 0.34))]), "bay", closed=True, inside=(228, 0.6, 40))
	m.cap(door, "nose.door.boss.middle", lay(boss + np.column_stack([np.cos(t), np.sin(t)]) * 0.3, 0.34), "bay", (228, 0.6, 40))
	for k, (s0, s1, b0) in enumerate(((191, 217, -5.6), (191, 216, 0.4), (191, 215, 6.4))):     # pressed stiffeners along it
		s = np.linspace(s0, s1, 12)
		for_ = lambda off, h: lay(np.column_stack([s, np.full(12, b0 + off)]), h)
		bead = np.stack([for_(-0.9, 0.23), for_(-0.55, 0.7), for_(0.55, 0.7), for_(0.9, 0.23)], 1)
		m.loft(door, "nose.door.bead", bead, "bay", inside=((s0 + s1) / 2, b0, 40), copy=k)
		for end, next_ in ((0, 1), (-1, -2)):
			m.cap(door, f"nose.door.bead.end.{end}", bead[end], "bay", bead[next_].mean(0), copy=k)
	for k, s in enumerate((190.0, 213.0, 236.0)):     # hinge arms
		foot = at([s, y, belly(s, y)])
		beam(m, door, f"nose.door.hinge.{k}", foot + [0, -4.2, 1.0], foot + [0, 0.1, 0.9], 1.1, 0.9, (1, 0, 0), "gear")
	lamps(m, door)
	places = []
	pin_, foot = at([186.8, 6.2, belly(186.8, 6.2) + 1.6]), at([187.0, -4.6, 66.4])
	for value, turn in rig.eased(opens, 13):
		places.append((value, fore_ + rig.turning(way, turn) @ (pin_ - fore_)))
	jack(m, "gear_nose_door", foot, pin_, way, places, "gear.doors", 7.0, 0.8, 0.4, built=0.0)


def unit_rows(v):
	return v / np.linalg.norm(v, axis=1, keepdims=True)


def lamps(m, door):
	"""Two cases of two round lamps up the door's front edge, facing forward with the door open."""
	for k, b in enumerate((4.3, -4.1)):
		base = float(belly(185.6, b)) + 0.25
		front, back = 184.1, 187.0
		line = lambda by: np.array([(b + y * (4.1 - by), base + 2.15 + z * (2.1 - by)) for y, z in ((-1, -0.72), (-0.86, -1), (0.86, -1), (1, -0.72), (1, 0.72), (0.86, 1), (-0.86, 1), (-1, 0.72))])
		put = lambda s, by: np.column_stack([np.full(8, s), line(by)])
		m.loft(door, "nose.lamp.case", np.array([put(front + 0.45, 0.35), put(front, 0.35), put(front, 0.0), put(back - 0.8, 0.0), put(back, 0.9)]), "gear", closed=True, inside=((front + back) / 2, b, base + 2.15), smooth=False, copy=k)
		m.cap(door, "nose.lamp.back", put(back, 0.9), "gear", (front, b, base + 2.15), copy=k)
		m.cap(door, "nose.lamp.pan", put(front + 0.45, 0.35), "bay", (back, b, base + 2.15), copy=k)
		for j, y in enumerate((-1.95, 1.95)):
			t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
			ring = lambda r, s: np.column_stack([np.full(24, s), b + y + r * np.cos(t), base + 2.15 + r * np.sin(t)])
			m.loft(door, "nose.lamp.glass", np.array([ring(1.72, front + 0.42), ring(1.58, front + 0.12), ring(0.95, front - 0.02), ring(0.05, front - 0.06)]), "lamp", closed=True, inside=(back, b + y, base + 2.15), copy=2 * k + j)


def nose(m):
	pivot, axle, foot, collar = (at(NOSE[k]) for k in ("pivot", "axle", "foot", "collar"))
	drop, over = STROKE["nose"]
	along = unit(foot - collar)     # down the leg
	fore_ = unit(np.cross(along, (0, 1, 0)))
	fore_ *= -np.sign(fore_[0])
	put = lambda w, f=0.0, b=0.0: foot + along * ((w - foot[2]) / along[2]) + fore_ * f + [0, b, 0]
	hang = axle + along * drop
	reach = np.hypot(*(hang - pivot)[[0, 2]])
	home = at([pivot[0] + np.sqrt(reach ** 2 - (NOSE["stowed"] - pivot[2]) ** 2), 0, NOSE["stowed"]])
	swing = abs(between(hang - pivot, home - pivot, (0, 1, 0)))
	leg = m.joint("gear_nose_strut", pivot, None, "rotate", (0, 1, 0), "gear.nose", rig.eased(swing), built=1.0)
	frame = [fore_, (0, 1, 0), along]
	# the head: two arms from the trunnions down to the cylinder
	pin(m, leg, "nose.trunnion", pivot, (0, 1, 0), 7.2, 0.8, "steel", columns=16)
	for k, side in enumerate((-1, 1)):
		m.tube(leg, "nose.eye", [pivot + [0, side * b, 0] for b in (5.0, 5.1, 6.7, 6.8)], [1.05, 1.25, 1.25, 1.05], "gear", columns=18, copy=k)
		rows = []
		for t in np.linspace(0, 1, 7):
			p = pivot + [0, side * 5.9 * (1 - t) ** 1.3 + side * 0.7 * t, 0] + (put(55.0) - pivot) * t
			c = np.linspace(0, 2 * np.pi, 16, endpoint=False)
			rows.append(p + np.outer(np.cos(c), fore_) * (1.05 + 0.75 * t) + np.outer(np.sin(c), [0, 1, 0]) * (0.8 + 0.7 * t))
		m.loft(leg, f"nose.head.{side}", np.array(rows), "gear", closed=True)
	shank(m, leg, "nose.cylinder", put(57.0), along, [(0, 1.3), (0.6, 2.05), (2.6, 2.1), (2.8, 2.45), (3.6, 2.45), (3.8, 2.15), (6.4, 2.15), (6.5, 2.0)])
	placard(m, leg, "nose.plate", put(57.0), along, 4.1, 6.1, 2.15, (0, -1, 0.0), 0.8)
	# the collar steers and carries the torque links; below the drag brace's lug everything turns as the leg folds
	late = lambda u: float(np.clip((u - 0.5) / 0.48, 0, 1) ** 2 * (3 - 2 * np.clip((u - 0.5) / 0.48, 0, 1)))     # in the fold's second half: before that the wheel would foul its open door
	twist = m.joint("gear_nose_twist", put(50.6), leg, "rotate", along, "gear.nose", [[t, round(-np.pi / 2 * late(1 - v / swing), 6)] for t, v in rig.eased(swing, 25)], built=1.0)
	turn = m.joint("gear_nose_steering", put(50.6), twist, "rotate", -along, "steering", SPIN)
	shank(m, turn, "nose.collar", put(50.9), along, [(0, 2.0), (0.05, 2.5), (0.8, 2.5), (0.85, 2.3), (1.35, 2.3), (1.4, 2.55), (2.2, 2.55), (2.25, 2.25), (3.0, 2.25), (3.1, 1.9), (3.15, 1.6)], columns=28)
	m.box(turn, "nose.steer", put(50.0, 2.5), (1.0, 2.1, 0.85), "gear", axes=frame, bevel=0.25)
	m.tube(turn, "nose.steer.motor", [put(50.0, 2.9, b) for b in (-3.3, -3.2, -2.0, -1.9, 1.9, 2.0, 2.8, 2.9)], [0.6, 0.95, 0.95, 0.75, 0.75, 1.0, 1.0, 0.7], "gear", columns=16)
	for k, side in enumerate((-1, 1)):
		m.tube(turn, "nose.tow", [put(52.2 - 1.6, 0.3, side * b) for b in (2.2, 3.3, 3.35, 3.9, 4.0)], [0.55, 0.55, 0.85, 0.85, 0.5], "steel", columns=6, copy=k)
	slide = m.joint("gear_nose_oleo", put(48.0), turn, "slide", -along, "oleo.nose", [[0, 0], [1, round(1 / METRE, 6)]], built=drop * METRE)
	shank(m, slide, "nose.piston", put(57.5), along, [(0, 1.45), ((57.5 - 44.4) / -along[2], 1.45)], "oleo")
	# the fork: a boss at the piston's foot, one curved leg down the starboard side of the wheel to the axle
	shank(m, slide, "nose.foot", put(44.9), along, [(0, 1.5), (0.1, 1.95), (1.0, 2.05), (1.9, 1.95), (2.2, 1.4)])
	knee, low = put(42.6, 0.1, 3.0), at([axle[0] + 0.1, NOSE["fork"], axle[2]])
	line = curve([put(43.6, 0, 0.2), put(43.5, 0.1, 1.9), knee + [-0.1, 0.75, -0.8], at([186.7, NOSE["fork"] + 0.05, 38.6]), low + [0.3, 0.05, 2.6], low], 26)
	rows = []
	for i, p in enumerate(line):
		way = unit(line[min(i + 1, 25)] - line[max(i - 1, 0)])
		wide, thick = np.interp(i / 25, [0, 0.3, 0.7, 0.9, 1], [1.9, 1.75, 1.45, 1.6, 1.75]), np.interp(i / 25, [0, 0.35, 0.8, 1], [1.45, 1.1, 0.62, 0.62])
		u = unit(np.array([1.0, 0, 0]) - way * way[0])
		v = np.cross(way, u)
		c = np.linspace(0, 2 * np.pi, 20, endpoint=False)
		power = lambda q: np.sign(q) * np.abs(q) ** 0.7
		rows.append(p + np.outer(power(np.cos(c)), u) * wide + np.outer(power(np.sin(c)), v) * thick)
	m.loft(slide, "nose.fork", np.array(rows), "gear", closed=True)
	m.cap(slide, "nose.fork.end", rows[-1], "gear", rows[-2].mean(0))
	m.cap(slide, "nose.fork.root", rows[0], "gear", rows[1].mean(0))
	m.tube(slide, "nose.axle", [axle + [0, b, 0] for b in (-1.7, 3.2, NOSE["fork"] + 0.62, NOSE["fork"] + 0.7, NOSE["fork"] + 1.05, NOSE["fork"] + 1.1)], [0.8, 0.8, 0.8, 1.15, 1.15, 0.7], "steel", columns=16)
	spin = m.joint("gear_nose_wheel", axle, slide, "rotate", (0, -1, 0), "wheel.nose", SPIN)
	wheel(m, spin, "nose.wheel", axle, TYRES["nose"], -1, 12, False)
	# torque links behind the leg
	upper, knee, lower = (at([s, 0, w]) for s, w in (NOSE["links"][k] for k in ("upper", "knee", "lower")))
	first, second = np.linalg.norm(knee - upper), np.linalg.norm(lower - knee)
	bend = 1 if rig.elbow(upper, lower, first, second, (0, 1, 0), 1)[0] > upper[0] else -1
	one, two = [], []
	for up in np.linspace(0, drop + over, 13):
		there = lower + along * (drop - up)
		k = rig.elbow(upper, there, first, second, (0, 1, 0), bend)
		one.append([up * METRE, between(knee - upper, k - upper, (0, 1, 0))])
		two.append([up * METRE, between(lower - knee, there - k, (0, 1, 0))])
	high = m.joint("gear_nose_link_upper", upper, turn, "rotate", (0, 1, 0), "oleo.nose", unwrapped(one), built=drop * METRE)
	deep = m.joint("gear_nose_link_lower", lower, slide, "rotate", (0, 1, 0), "oleo.nose", unwrapped(two), built=drop * METRE)
	across = unit(np.cross((0, 1, 0), knee - upper))
	for k, side in enumerate((-1, 1)):     # each link two cheeks drawn together at the knee
		shackle(m, high, f"nose.link.upper.{k}", upper + [0, side * 1.25, 0], knee + [0, side * 0.75, 0], (1.5, 1.2), 0.32, (0, 1, 0))
		shackle(m, deep, f"nose.link.lower.{k}", lower + [0, side * 1.15, 0], knee + [0, side * 0.36, 0], (1.6, 1.1), 0.32, (0, 1, 0))
	m.box(high, "nose.link.web", (upper + knee) / 2, (2.2, 0.95, 0.16), "gear", axes=[unit(knee - upper), (0, 1, 0), across])
	m.box(deep, "nose.link.web.low", (lower + knee) / 2, (2.2, 0.75, 0.16), "gear", axes=[unit(knee - lower), (0, 1, 0), unit(np.cross((0, 1, 0), knee - lower))])
	pin(m, high, "nose.link.pin.a", upper, (0, 1, 0), 1.7, 0.36)
	pin(m, high, "nose.link.pin.b", knee, (0, 1, 0), 1.15, 0.34)
	pin(m, deep, "nose.link.pin.c", lower, (0, 1, 0), 1.6, 0.36)
	m.box(turn, "nose.link.lug", (upper + put(upper[2], -1.6)) / 2, (1.1, 0.95, 0.7), "gear", axes=[unit(upper - put(upper[2])), (0, 1, 0), along], bevel=0.15)
	m.box(slide, "nose.link.lug.low", (lower + put(lower[2], -1.2)) / 2, (0.9, 0.85, 0.7), "gear", axes=[unit(lower - put(lower[2])), (0, 1, 0), along], bevel=0.15)
	nose_brace(m, leg, pivot, swing, put, frame)
	hose(m, leg, "nose.hose.a", [pivot + [1.2, -3.0, 1.0], put(60, -1.6, -2.9), put(56, -0.8, -2.9), put(52.6, 0.6, -2.9)], 0.24)
	hose(m, leg, "nose.hose.b", [pivot + [1.8, 2.6, 1.0], put(60, -2.2, 2.4), put(56, -1.8, 2.7), put(52.4, 0.8, 2.7)], 0.24)
	hose(m, turn, "nose.hose.c", [put(50.4, 1.8, -2.4), put(49.0, -1.0, -3.6), put(47.4, -2.2, -2.9), put(48.2, -1.6, -2.2)], 0.2)


def curve(points, count):
	"""A smooth line through places, evenly spaced along them."""
	p = np.asarray(points, float)
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for s in np.linspace(0, run[-1], count):
		i = int(np.clip(np.searchsorted(run, s, side="right") - 1, 0, len(p) - 2))
		k = (s - run[i]) / (run[i + 1] - run[i])
		a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
		out.append(0.5 * (2 * b + (c - a) * k + (2 * a - 5 * b + 4 * c - d) * k * k + (3 * b - a - 3 * c + d) * k ** 3))
	return np.array(out)


def nose_brace(m, leg, pivot, swing, put, frame):
	"""The folding drag brace and the jack that draws the leg aft."""
	lug, foot = at(NOSE["brace"]["lug"]), at(NOSE["brace"]["foot"])
	axis = np.array([0, 1.0, 0])
	long = np.hypot(*(foot - lug)[[0, 2]]) * 1.0004
	first = NOSE["brace"]["first"]
	second = long - first
	off = lambda a, b, k: axis * ((b - a) @ axis) * k     # the brace leans to port: each link keeps its share
	posed = lambda e: pivot + rig.turning((0, 1, 0), -swing * (1 - e)) @ (lug - pivot)
	share = second / long
	knee = rig.elbow(foot, lug, second, first, axis, 1)
	bend = 1 if rig.elbow(foot, posed(0.5), second, first, axis, 1)[2] < rig.elbow(foot, posed(0.5), second, first, axis, -1)[2] else -1     # its knee drops: there is no room above
	knee = rig.elbow(foot, lug, second, first, axis, bend)
	one, two = [], []
	for t, v in rig.eased(swing, 25):
		there = posed(v / swing)
		k = rig.elbow(foot, there, second, first, axis, bend)
		one.append([t, between(knee - foot, k - foot, axis)])
		two.append([t, between(lug - knee, there - k, axis)])
	one, two = unwrapped(one), unwrapped(two)
	home = knee + off(foot, lug, share)
	upper = m.joint("gear_nose_brace_upper", foot, None, "rotate", axis, "gear.nose", one, built=1.0)
	lower = m.joint("gear_nose_brace_lower", home, upper, "rotate", axis, "gear.nose", [[t, round(b - a, 6)] for (t, a), (_, b) in zip(one, two)], built=1.0)
	way = unit(home - foot)
	beam(m, upper, "nose.brace.upper", foot + way * 0.8, foot + way * (second - 5.0), 1.9, 1.5, axis, taper=1.1)
	for k, side in enumerate((-1, 1)):
		shackle(m, upper, f"nose.brace.jaw.{k}", foot + way * (second - 6.4) + axis * side * 0.78, home + axis * side * 0.78, (2.0, 1.9), 0.3, axis)
	shackle(m, upper, "nose.brace.head", foot, foot + way * 1.6, 1.9, 1.3, axis)
	way = unit(lug - home)
	shackle(m, lower, "nose.brace.lower", home, lug, (1.7, 1.9), 0.95, axis)
	pin(m, upper, "nose.brace.pin", home, axis, 1.25, 0.42)
	pin(m, lower, "nose.brace.bolt", lug, axis, 1.2, 0.42)
	pin(m, "airframe", "nose.brace.foot", foot, axis, 1.7, 0.5)
	m.box("airframe", "nose.brace.bracket", foot + [0.2, 0, 1.4], (1.4, 1.5, 0.9), "bay", bevel=0.2)
	for k, side in enumerate((-1, 1)):
		web(m, leg, f"nose.brace.lug.{k}", [put(53.4, -1.6, lug[1] + side * 0.75), put(50.9, -1.6, lug[1] + side * 0.75), lug + [0.7, side * 0.75, -0.7], lug + [0.8, side * 0.75, 0.6]], axis, 0.34)
	m.box(leg, "nose.brace.root", put(52.2, -0.6, lug[1] * 0.72), (1.2, 1.5, 1.2), "gear", axes=frame, bevel=0.25)
	spring = [foot + unit(home - foot) * d + [0, 0, -1.3] for d in (second * 0.55, second - 3.4)]
	coil(m, upper, "nose.brace.spring", *spring, 0.36, 15, 0.07)
	m.tube(upper, "nose.brace.rod", [spring[0] - way * 0.4, spring[1] + way * 0.4], 0.12, "steel", columns=6)
	pin_, foot_ = at(NOSE["jack"]["pin"]), at(NOSE["jack"]["foot"])
	places = [(t, pivot + rig.turning((0, 1, 0), v - swing) @ (pin_ - pivot)) for t, v in rig.eased(swing, 17)]
	jack(m, "gear_nose", foot_, pin_, axis, places, "gear.nose", 13.4, 1.25, 0.62, built=1.0)
	m.box("airframe", "nose.jack.bracket", foot_ + [0.6, 0, 1.6], (1.2, 1.7, 0.8), "bay", bevel=0.2)
	web(m, leg, "nose.jack.lug", [put(57.6, -1.2, pin_[1]), put(54.6, -1.2, pin_[1]), pin_ + [0.5, 0, -0.7], pin_ + [0.7, 0, 0.6]], axis, 0.7)


ROOF = 0.65     # the nose well's roof under the duct: there the duct still has its mouth's squarer section, 0.5 lower than floor()


def nose_well(m):
	"""The well under the duct: walls up from the door's edges, the duct's floor its roof, frames, pipes."""
	outline = at(DOORS["nose"]["outline"])
	middle = np.array([214.0, 1.2])
	line = np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 2.5) + 1))[:-1, None] for a, b in zip(outline, np.roll(outline, -1, 0))])
	low, high = belly(*line.T), floor(*line.T, ROOF)
	rows = [np.column_stack([line, low - 0.01]), np.column_stack([line, low + (high - low) * 0.5]), np.column_stack([line, high])]
	m.loft("airframe", "nose.well.walls", np.array(rows), "bay", closed=True, inside=(*middle, 67), inward=True, smooth=False)
	rows = [middle + (line - middle) * k for k in (1, 0.75, 0.5, 0.25, 0.02)]
	m.loft("airframe", "nose.well.roof", np.array([np.column_stack([r, floor(*r.T, ROOF)]) for r in rows]), "bay", closed=True, inside=(*middle, 100))
	m.cap("airframe", "nose.well.roof.middle", np.column_stack([rows[-1], floor(*rows[-1].T, ROOF)]), "bay", (*middle, 100))
	for i, s in enumerate((189.0, 197.0, 205.0, 213.0, 221.0)):     # frames up the side walls
		for k, b in enumerate((11.75, -8.95)):
			lo, hi = float(belly(s, b)) + 0.3, float(floor(s, b, ROOF))
			m.box("airframe", "nose.well.frame", (s, b, (lo + hi) / 2), (0.35, 0.45, (hi - lo) / 2), "bay", copy=2 * i + k)
	for k, (b, up, r) in enumerate(((10.9, 0.7, 0.3), (10.2, 0.5, 0.2), (-8.2, 0.8, 0.28), (-7.6, 0.5, 0.18))):
		s = np.linspace(185, 236, 16)
		m.tube("airframe", "nose.well.pipe", np.column_stack([s, np.full(16, b), floor(s, b, ROOF) - up]), r, "pipe", columns=8, copy=k)
	for k, side in enumerate((-1, 1)):
		m.box("airframe", "nose.well.bearing", at(NOSE["pivot"]) + [0, side * 7.6, 0.3], (1.6, 0.8, 1.7), "bay", bevel=0.3, copy=k)


# --- main legs ---------------------------------------------------------------------------------------------------------
class Leg:
	"""The starboard main leg's places and turns, worked out once: parked places in `at`, and how each joint runs."""

	def __init__(self):
		pivot = MAIN["pivot"]
		self.top, self.root, self.brace = (at(pivot[k]) for k in ("strut", "arm", "brace"))
		self.bolt, self.joint, self.axle, self.lug = (at(MAIN[k]) for k in ("bolt", "joint", "axle", "lug"))
		self.lever, self.pull = (at(v) for v in MAIN["pins"])
		self.king, self.kingway = at(MAIN["kingpin"]["at"]), unit(MAIN["kingpin"]["way"])
		self.line = unit(self.top - self.root)              # the swing's
		self.wish = unit(self.brace - self.root)            # the wishbone's, that the wheel rises about
		self.swing, self.turn = np.radians(MAIN["swing"]), np.radians(MAIN["turn"])
		self.drop, self.over = STROKE["main"]
		self.hang = self.dropped(self.drop)

	def dropped(self, by):
		# The wishbone's turn that lowers the wheel by so much from parked
		low, high = -0.5, 0.6
		for _ in range(50):
			mid = (low + high) / 2
			z = (self.root + rig.turning(self.wish, mid) @ (self.axle - self.root))[2]
			low, high = (mid, high) if self.axle[2] - z < by else (low, mid)
		return mid

	def hung(self, v):
		return self.root + rig.turning(self.wish, self.hang) @ (np.asarray(v, float) - self.root)

	def turned(self, e):
		# How far the axle has turned about the kingpin with the leg `e` of the way down
		late = MAIN["turning"]
		return self.turn * max(0.0, (1 - e - late["from"]) / (1 - late["from"])) ** late["power"]

	def swung(self, v, e):
		# A place on the hanging leg with the leg `e` of the way down
		return self.root + rig.turning(self.line, self.swing * (1 - e)) @ (np.asarray(v, float) - self.root)


def main_joints(m, g):
	"""Every joint of the starboard leg, with the keys that hold its pins together."""
	eased = rig.eased(1.0, 33)
	travel = np.linspace(0, g.drop + g.over, 13)
	parked = g.drop * METRE
	leg = m.joint("gear_right_leg", g.root, None, "rotate", -g.line, "gear.main", [[t, round(e * g.swing, 6)] for t, e in eased], built=1.0)
	# parked, the wishbone has turned back from hanging, so the leg's own axes are given as they lie when parked
	level = rig.turning(g.wish, g.hang)
	rise = [[round(d * METRE, 6), round(g.dropped(g.drop - d) - g.hang, 6)] for d in travel]
	arm = m.joint("gear_right_arm", g.root, leg, "rotate", g.wish, "oleo.right", rise, built=parked)
	axle = m.joint("gear_right_axle", g.king, arm, "rotate", g.kingway, "gear.main", [[t, round(g.turned(e), 6)] for t, e in eased], built=1.0)
	spin = m.joint("gear_right_wheel", g.axle, axle, "rotate", (0, -1, 0), "wheel.right", SPIN)
	# the strut follows the bolt: its cylinder leans about the top pin, its lower half slides
	place = lambda d: g.root + rig.turning(g.wish, g.dropped(g.drop - d)) @ (g.bolt - g.root)
	lean = unit(np.cross(place(0) - g.top, place(travel[-1]) - g.top))
	long = np.linalg.norm(g.bolt - g.top)
	strut = m.joint("gear_right_strut", g.top, leg, "rotate", lean, "oleo.right", [[round(d * METRE, 6), round(between(g.bolt - g.top, place(d) - g.top, lean), 6)] for d in travel], built=parked)
	slide = m.joint("gear_right_oleo", g.bolt, strut, "slide", unit(g.bolt - g.top), "oleo.right", [[round(d * METRE, 6), round(float(np.linalg.norm(place(d) - g.top) - long), 5)] for d in travel], built=parked)
	# the brace: the whole of it rides the wishbone, and its two links fold about the swing's own direction
	fold = level.T @ g.line
	ride = m.joint("gear_right_brace", g.brace, None, "rotate", g.wish, "oleo.right", rise, built=parked)
	end = g.hung(g.joint)
	flat = lambda v: v - g.line * (v @ g.line)
	reach = np.linalg.norm(flat(end - g.brace)) * 1.0008
	first, second = reach * MAIN["knee"], reach * (1 - MAIN["knee"])
	knee = rig.elbow(g.brace, g.brace + flat(end - g.brace), first, second, g.line, 1)
	one, two = [], []
	for t, e in eased:
		there = g.brace + flat(g.swung(end, e) - g.brace)
		k = rig.elbow(g.brace, there, first, second, g.line, 1)
		one.append([t, between(knee - g.brace, k - g.brace, g.line)])
		two.append([t, between(g.brace + flat(end - g.brace) - knee, there - k, g.line)])
	one, two = unwrapped(one), unwrapped(two)
	home = knee + g.line * ((end - g.brace) @ g.line) * MAIN["knee"]
	bend = g.root + level.T @ (home - g.root)               # the knee as parked
	upper = m.joint("gear_right_brace_upper", g.brace, ride, "rotate", fold, "gear.main", one, built=1.0)
	lower = m.joint("gear_right_brace_lower", bend, upper, "rotate", fold, "gear.main", [[t, round(b - a, 6)] for (t, a), (_, b) in zip(one, two)], built=1.0)
	# the lever under the joint and the short link that turns the axle: the lever takes the angle that keeps the link's length
	short = np.linalg.norm(g.pull - g.lever)
	swayed, linked, last = [], [], 0.0
	for t, e in reversed(eased):
		pull = g.king + rig.turning(g.kingway, g.turned(e)) @ (g.pull - g.king)
		miss = lambda q: np.linalg.norm(g.joint + rig.turning(fold, q) @ (g.lever - g.joint) - pull) - short
		some = last + np.linspace(-0.25, 0.25, 101)
		values = np.array([miss(q) for q in some])
		cross = np.flatnonzero(values[:-1] * values[1:] <= 0)
		if len(cross):
			i = cross[np.argmin(np.abs(some[cross] - last))]
			last = some[i] - values[i] * 0.005 / (values[i + 1] - values[i] or 1)
		else:
			last = some[np.argmin(np.abs(values))]
		back = rig.turning(fold, -last)
		swayed.append([t, last])
		linked.append(back @ (pull - g.joint) + g.joint - g.lever)
	lever = m.joint("gear_right_lever", g.joint, arm, "rotate", fold, "gear.main", [[t, round(float(v), 6)] for t, v in reversed(swayed)], built=1.0)
	linked = linked[::-1]
	way = unit(np.cross(linked[-1], linked[len(linked) // 2]) + np.cross(linked[-1], linked[0]))
	link = m.joint("gear_right_link", g.lever, lever, "rotate", way, "gear.main", unwrapped([[t, between(linked[-1], v, way)] for (t, _), v in zip(eased, linked)]), built=1.0)
	return dict(leg=leg, arm=arm, axle=axle, wheel=spin, strut=strut, slide=slide, upper=upper, lower=lower, lever=lever, link=link, fold=fold, knee=bend, way=way)


def main_strut(m, g, n):
	"""The shock strut: a collared cylinder over a chromed piston, its lower half stepped and eyed round the bolt."""
	up = unit(g.top - g.bolt)
	long = np.linalg.norm(g.top - g.bolt)
	shank(m, n["strut"], "main.cylinder", g.bolt, up, [(17.7, 2.45), (17.75, 3.0), (18.0, 3.3), (19.2, 3.3), (19.5, 2.95), (22.6, 2.95), (22.9, 3.3), (24.2, 3.3), (24.5, 2.8), (long - 7.0, 2.7), (long - 4.0, 2.4), (long - 2.4, 2.1), (long - 1.6, 1.7)], columns=30)
	shackle(m, n["strut"], "main.cylinder.eye", g.top - up * 2.2, g.top, (3.4, 2.8), 1.9, g.line)
	pin(m, n["strut"], "main.cylinder.pin", g.top, g.line, 1.7, 0.7)
	shank(m, n["slide"], "main.piston", g.bolt, up, [(16.2, 2.3), (27.5, 2.3)], "oleo", 28)
	shank(m, n["slide"], "main.tube", g.bolt, up, [(1.0, 1.5), (2.0, 1.95), (2.6, 2.15), (7.2, 2.15), (7.6, 2.55), (9.0, 2.6), (9.4, 2.45), (15.0, 2.45), (15.2, 2.65), (16.3, 2.65), (16.5, 2.35)], columns=28)
	placard(m, n["slide"], "main.plate", g.bolt, up, 10.4, 14.4, 2.45, (-1, 0.3, 0), 0.62)
	m.tube(n["slide"], "main.tube.eye", [g.bolt + g.wish * d for d in (-1.25, -1.2, 1.2, 1.25)], [1.3, 1.55, 1.55, 1.3], "gear", columns=20)
	side = -unit(np.cross(up, (1, 0, 0)))     # inboard
	hose(m, n["strut"], "main.strut.hose", [g.top - up * 1.0 + side * 3.2, g.bolt + up * (long - 6) + side * 3.5, g.bolt + up * 25 + side * 3.7 + [1.6, 0, 0], g.bolt + up * 19 + side * 3.6 + [2.2, 0, 0]], 0.26)
	m.box(n["slide"], "main.tube.valve", g.bolt + up * 5.4 + [-2.3, 0.2, 0], (0.45, 0.5, 0.9), "plate", axes=[(1, 0, 0), side, up], bevel=0.12)


def main_arm(m, g, n):
	"""The arm: a banded tube from its pivot to a flange, then the cast knuckle with its fork and the kingpin's housing."""
	flange, neck = at([343.5, 29.0, 49.5]), g.king - g.kingway * 4.6
	way = unit(flange - g.root)
	long = np.linalg.norm(flange - g.root)
	shank(m, n["arm"], "main.arm", g.root, way, [(0.8, 1.3), (2.2, 1.7), (long - 5.0, 1.7), (long - 4.2, 2.1), (long - 0.7, 2.2), (long - 0.65, 2.75), (long, 2.75)], columns=26)
	m.tube(n["arm"], "main.arm.pivot", [g.root + g.wish * d for d in (-2.6, -2.5, 2.5, 2.6)], [1.4, 1.7, 1.7, 1.4], "gear", columns=20)
	pin(m, n["arm"], "main.arm.pin", g.root, g.wish, 3.5, 0.8)
	for k, d in enumerate((9.0, 15.0, 21.0)):     # clamps that hold the lines to it
		shank(m, n["arm"], f"main.arm.band.{k}", g.root + way * d, way, [(0, 1.7), (0.02, 1.84), (0.6, 1.84), (0.62, 1.7)], "steel", 26)
		m.box(n["arm"], "main.arm.band.lug", g.root + way * (d + 0.3) + [0, 0.3, 2.0], (0.35, 0.28, 0.35), "steel", bevel=0.08, copy=k)
	u, v = around(way)
	for i in range(8):
		t = 2 * np.pi * i / 8
		p = flange + (np.cos(t) * u + np.sin(t) * v) * 2.45
		m.tube(n["arm"], "main.arm.bolt", [p - way * 0.95, p + way * 0.35], 0.24, "steel", columns=6, copy=i)
	# the knuckle: the arm's end run into the housing, a fork up to the bolt
	line = curve([flange - way * 0.1, flange + way * 2.6, neck + [0, -3.2, 1.6], neck + g.kingway * 1.2 + [0, -0.8, 0]], 12)
	c = np.linspace(0, 2 * np.pi, 22, endpoint=False)
	rows = []
	for i, p in enumerate(line):
		q = unit(line[min(i + 1, 11)] - line[max(i - 1, 0)])
		a = unit(np.array([1.0, 0, 0]) - q * q[0])
		b = np.cross(q, a)
		r = np.interp(i / 11, [0, 0.12, 0.5, 1], [2.7, 2.35, 2.25, 2.1])
		rows.append(p + np.outer(np.cos(c), a) * r + np.outer(np.sin(c), b) * r * np.interp(i / 11, [0, 0.5, 1], [1, 1.12, 1.25]))
	m.loft(n["arm"], "main.knuckle", np.array(rows), "gear", closed=True)
	m.cap(n["arm"], "main.knuckle.end", rows[-1], "gear", rows[-2].mean(0))
	shank(m, n["arm"], "main.housing", g.king, g.kingway, [(-7.0, 0.8), (-6.95, 1.5), (-6.4, 1.75), (-6.3, 2.2), (-5.0, 2.2), (-4.9, 2.0), (-2.3, 2.0), (-2.2, 2.35), (-1.2, 2.35), (-1.15, 1.9)], columns=26)
	shank(m, n["arm"], "main.housing.cap", g.king, g.kingway, [(-9.0, 0.35), (-8.9, 0.6), (-8.0, 0.6), (-7.9, 0.9), (-6.9, 0.9)], "plate", 12)
	eye = np.linspace(-0.15, np.pi + 0.15, 11)
	up = unit(g.bolt - (flange + neck) / 2)
	up = unit(up - g.wish * (up @ g.wish))
	out = unit(np.cross(g.wish, up))
	out *= np.sign(out[1])
	flat = lambda v: v - g.wish * (v @ g.wish)
	for k, side in enumerate((-1, 1)):
		d = g.wish * side * 1.85
		cheek = np.vstack([1.75 * (np.cos(eye)[:, None] * out + np.sin(eye)[:, None] * up), -1.6 * out - 0.6 * up, flat(flange + way * 1.6 - g.bolt) + 1.6 * up, flat(flange + way * 2.6 - g.bolt) - 1.2 * up, flat(neck - g.bolt) - 0.6 * up, flat(neck - g.bolt) + 1.9 * out + 0.4 * up])
		web(m, n["arm"], f"main.fork.{k}", g.bolt + cheek + d, g.wish, 0.95)
		m.tube(n["arm"], "main.fork.boss", [g.bolt + g.wish * side * q for q in (2.2, 2.6, 2.65)], [1.45, 1.4, 1.0], "gear", columns=18, copy=k)
	pin(m, n["arm"], "main.bolt", g.bolt, g.wish, 3.3, 0.85, columns=14)
	# the jaw the brace hinges in, on the arm's fore side
	fold, near = n["fold"], g.root + way * ((g.joint - g.root) @ way)
	for k, side in enumerate((-1, 1)):
		shackle(m, n["arm"], f"main.jaw.{k}", near + unit(g.joint - near) * 1.4 + fold * side * 1.35, g.joint + fold * side * 1.35, (3.4, 2.3), 0.5, fold, "bronze" if k else "gear")
	m.box(n["arm"], "main.jaw.root", near + unit(g.joint - near) * 1.8, (1.1, 1.9, 1.7), "gear", axes=[unit(g.joint - near), fold, np.cross(unit(g.joint - near), fold)], bevel=0.3)
	pin(m, n["arm"], "main.jaw.pin", g.joint, fold, 2.1, 0.6)
	# the retraction jack's crank, clamped round the arm
	base = g.root + way * ((g.lug - g.root) @ way)
	shank(m, n["arm"], "main.crank.clamp", base - way * 1.4, way, [(0, 1.7), (0.02, 2.1), (2.78, 2.1), (2.8, 1.7)], "gear", 26)
	# lines: two pipes and a ribbed hose along the arm to the brakes
	back = unit(np.cross(way, (0, 1, 0)))
	back = unit(back * np.sign(back[0]) * 0.55 + unit(np.cross(way, (1, 0, 0))) * np.sign(np.cross(way, (1, 0, 0))[2]) * -0.8)     # under its aft side
	hose(m, n["arm"], "main.hose.a", [g.root + way * 3 + back * 2.3, g.root + way * 12 + back * 2.15, g.root + way * 22 + back * 2.15, flange + back * 3.1, neck + [2.6, 0.4, 1.0], g.king + [2.9, 1.6, 1.0]], 0.34, count=30)
	hose(m, n["arm"], "main.hose.b", [g.root + way * 3 - back * 2.1 + [0, 0, 0.4], g.root + way * 14 - back * 2.0 + [0, 0, 0.3], g.root + way * 25 - back * 2.1, flange - back * 3.0 + [0, 0, 0.6], neck + [-2.5, 0.2, 1.4], g.king + [-2.6, 1.9, 1.6]], 0.17, "pipe", count=30)


def main_wheel(m, g, n):
	"""What turns about the kingpin: the axle's casting, the brake and its housing, the arm the short link pulls; and the wheel."""
	shank(m, n["axle"], "main.casting", g.king, g.kingway, [(-1.1, 1.9), (-1.05, 2.3), (0.4, 2.45), (1.8, 2.3), (2.6, 1.9), (2.9, 1.1)], columns=26)
	m.tube(n["axle"], "main.axle", [g.king + [0, b, 0] for b in (0.4, 3.6, 3.7, 8.5)], [2.0, 1.9, 1.5, 1.5], "gear", columns=22)
	face = g.axle - [0, 2.6, 0]
	ring = [(0, 2.4), (0.05, 5.7), (0.9, 5.9), (2.6, 5.9), (2.7, 5.2)]
	m.tube(n["axle"], "main.brake", [face + [0, d, 0] for d, _ in ring], [r for _, r in ring], "brake", columns=30)
	for i, (t, long) in enumerate(((0.62, 1.0), (1.62, 0.86), (2.72, 1.0), (4.3, 0.9), (5.35, 0.86))):     # caliper housings round its back
		q = np.array([np.sin(t), 0, np.cos(t)])
		side = np.array([np.cos(t), 0, -np.sin(t)])
		p = face + q * 3.9
		m.box(n["axle"], "main.caliper", p + [0, -0.55, 0], (1.55, 0.75, 1.75 * long), "gear", axes=[q, (0, 1, 0), side], bevel=0.35, copy=i)
		for k, s in enumerate((-0.8, 0.8)):
			c = p + side * s * long + [0, -1.25, 0]
			m.tube(n["axle"], "main.caliper.cap", [c, c - [0, 0.3, 0], c - [0, 0.36, 0]], [0.62, 0.62, 0.45], "steel", columns=12, copy=2 * i + k)
	hose(m, n["axle"], "main.brake.pipe", [g.king + [2.9, 1.6, 1.0], face + [4.0, -1.0, 2.6], face + [4.6, -0.9, -0.6], face + [3.0, -1.1, -3.0]], 0.13, "pipe")
	# the pulled arm and the towing ring under the casting
	base = g.king + g.kingway * 1.2
	shackle(m, n["axle"], "main.steer.arm", base + unit(g.pull - base) * 1.2, g.pull, (2.8, 1.9), 1.1, unit(np.cross(unit(g.pull - base), n["way"])))
	pin(m, n["axle"], "main.steer.pin", g.pull, n["way"], 1.3, 0.55)
	t = np.linspace(0, 2 * np.pi, 18, endpoint=False)
	middle = g.king + g.kingway * 2.1 + [2.9, -0.6, 0]
	rows = [middle + np.outer(np.cos(t), [1, 0, 0]) * (1.15 + 0.42 * np.cos(k)) + np.outer(np.sin(t), [0, 0.5, 0.87]) * (1.15 + 0.42 * np.cos(k)) + np.array([0, 0.87, -0.5]) * 0.3 * np.sin(k) for k in np.linspace(0, 2 * np.pi, 9)]
	m.loft(n["axle"], "main.tow", np.array(rows), "gear", closed=True)
	wheel(m, n["wheel"], "main.wheel", g.axle, TYRES["main"], 1, 12, True)


def main_brace(m, g, n):
	"""The folding brace: a sprung frame above, a pierced bar below, the lever under its joint and the short link."""
	fold, knee = n["fold"], n["knee"]
	way = unit(knee - g.brace)
	long = np.linalg.norm(knee - g.brace)
	for k, side in enumerate((-1, 1)):
		d = fold * side * 1.45
		beam(m, n["upper"], f"main.brace.upper.{k}", g.brace + way * 1.2 + d, knee - way * 1.6 + d, 2.3, 0.5, fold)
		shackle(m, n["upper"], f"main.brace.eye.{k}", knee - way * 2.4 + d, knee + d, (2.2, 2.4), 0.5, fold)
		shackle(m, n["upper"], f"main.brace.top.{k}", g.brace + d, g.brace + way * 2.2 + d, (2.2, 2.2), 0.5, fold)
	for k, d in enumerate((3.2, 7.2, 11.4)):     # spacers and the lock's bronze rollers between its cheeks
		m.tube(n["upper"], "main.brace.spacer", [g.brace + way * d - fold * 1.4, g.brace + way * d + fold * 1.4], 0.45, "steel", columns=10, copy=k)
	for k, d in enumerate((-0.95, 0.0, 0.95)):
		m.tube(n["upper"], "main.brace.roller", [knee - way * 3.6 + fold * (d - 0.36), knee - way * 3.6 + fold * (d - 0.34), knee - way * 3.6 + fold * (d + 0.34), knee - way * 3.6 + fold * (d + 0.36)], [0.6, 0.85, 0.85, 0.6], "bronze", columns=12, copy=k)
	for k, side in enumerate((-1, 1)):
		coil(m, n["upper"], f"main.brace.spring.{k}", g.brace + way * 3.6 + fold * side * 0.6, g.brace + way * 10.8 + fold * side * 0.6, 0.42, 13, 0.08)
	pin(m, n["upper"], "main.brace.knee", knee, fold, 2.3, 0.62)
	pin(m, "airframe", "main.brace.pin", g.brace, fold, 2.6, 0.7)
	way = unit(g.joint - knee)
	long = np.linalg.norm(g.joint - knee)
	pierced(m, n["lower"], "main.brace.bar", knee + way * 1.2, g.joint - way * 1.6, (2.5, 3.3), 1.3, fold, 5)
	shackle(m, n["lower"], "main.brace.bar.eye", knee, knee + way * 2.0, 2.3, 1.9, fold)
	shackle(m, n["lower"], "main.brace.bar.end", g.joint - way * 2.4, g.joint, (3.1, 2.3), 1.9, fold)
	for k, side in enumerate((-1, 1)):     # its flanges, that the holes lie between
		beam(m, n["lower"], f"main.brace.flange.{k}", knee + way * 1.6 + fold * side * 0.78, g.joint - way * 1.8 + fold * side * 0.78, 2.5, 0.3, fold, taper=1.32)
	way = unit(g.lever - g.joint)
	axis = unit(fold - way * (fold @ way))
	pierced(m, n["lever"], "main.lever", g.joint + way * 1.0, g.lever - way * 1.0, (2.7, 2.1), 1.2, axis, 2)
	shackle(m, n["lever"], "main.lever.top", g.joint, g.joint + way * 1.8, 2.2, 1.5, axis)
	shackle(m, n["lever"], "main.lever.end", g.lever - way * 1.6, g.lever, (2.1, 1.9), 1.5, axis)
	pin(m, n["lever"], "main.lever.pin", g.lever, n["way"], 1.3, 0.6)
	shackle(m, n["link"], "main.link", g.lever, g.pull, 1.7, 0.7, n["way"], "bronze")


def main_jack(m, g, n):
	"""The jack that draws the leg up, from a crank on the arm to a foot behind the leg."""
	foot = at([MAIN["jack"]["foot"][0], 0, MAIN["jack"]["foot"][2]])
	hung = g.hung(g.lug)
	foot[1] = hung[1] - ((foot - hung)[0] * g.line[0] + (foot - hung)[2] * g.line[2]) / g.line[1]
	crank = "gear_right_crank"     # the crank swings with the leg but not with the wheel's travel, so it has the leg's own node
	arm = unit(hung - g.root - g.line * ((hung - g.root) @ g.line))
	hub = g.root + g.line * ((hung - g.root) @ g.line)
	web(m, n["leg"], crank, [hub + unit(np.cross(g.line, arm)) * 1.6, hub - unit(np.cross(g.line, arm)) * 1.6, hung - unit(np.cross(g.line, arm)) * 0.9 + arm * 0.8, hung + unit(np.cross(g.line, arm)) * 0.9 + arm * 0.8], g.line, 0.9)
	m.tube(n["leg"], "main.crank.shaft", [g.root + g.line * d for d in (0.5, 0.6, np.linalg.norm(g.top - g.root) - 1.7, np.linalg.norm(g.top - g.root) - 1.6)], [1.0, 1.2, 1.2, 1.0], "gear", columns=18)
	places = [(t, g.swung(hung, e)) for t, e in rig.eased(1.0, 25)]
	jack(m, "gear_right", foot, hung, g.line, places, "gear.main", 9.4, 1.2, 0.62, built=1.0)
	m.box("airframe", "main.jack.bracket", foot + [0.4, 0, 1.9], (1.5, 1.8, 1.0), "bay", bevel=0.25)


INNER, HINGE = np.array(DOORS["main"]["inner"], float), np.array(DOORS["main"]["hinge"], float)
inner = lambda s: np.interp(s, *INNER.T)
hinged = lambda s: HINGE[0] + (HINGE[1] - HINGE[0]) * ((np.asarray(s, float) - HINGE[0, 0]) / (HINGE[1, 0] - HINGE[0, 0]))[..., None]


class Wrap:
	"""The skin round the belly's corner under a main door: a place by station, share of the girth from the free edge to the hinge, and lift inside it."""

	def __init__(self):
		self.kept = {}

	def section(self, s):
		s = round(float(s), 3)
		if s not in self.kept:
			half = aft.half(np.array([s]))[0]
			high = float(hinged(s)[2])
			edge = float(inner(s))
			i = int(np.argmax(half[:, 0] > edge))
			j = int(np.argmax((half[:, 1] > high) & (np.arange(len(half)) > i)))
			lerp = lambda a, b, k: a + (b - a) * k
			start = lerp(half[i - 1], half[i], (edge - half[i - 1, 0]) / (half[i, 0] - half[i - 1, 0]))
			end = lerp(half[j - 1], half[j], (high - half[j - 1, 1]) / (half[j, 1] - half[j - 1, 1]))
			line = np.vstack([start, half[i:j], end])
			self.kept[s] = line, np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
		return self.kept[s]

	def __call__(self, s, share, lift=0.0):
		line, run = self.section(s)
		x = np.asarray(share, float) * run[-1]
		p = np.stack([np.interp(x, run, line[:, k]) for k in (0, 1)], -1)
		q = np.stack([np.interp(np.clip(x + 0.6, 0, run[-1]), run, line[:, k]) - np.interp(np.clip(x - 0.6, 0, run[-1]), run, line[:, k]) for k in (0, 1)], -1)
		q /= np.linalg.norm(q, axis=-1, keepdims=True)
		p = p + np.stack([-q[..., 1], q[..., 0]], -1) * np.asarray(lift, float)[..., None]
		return np.concatenate([np.broadcast_to(np.asarray(s, float), p.shape[:-1])[..., None], p], -1)


def main_door(m, side, wrap):
	"""A main door cut from the skin; the starboard one is finished and the port one is its mirror image."""
	first, last = DOORS["main"]["fore"], DOORS["main"]["aft"]
	(s0, b0), (s1, b1), (s2, b2) = INNER
	fields = [lambda v: first - v[:, 0], lambda v: v[:, 0] - last,
		lambda v: b0 + (b1 - b0) * (v[:, 0] - s0) / (s1 - s0) - v[:, 1] * side, lambda v: b1 + (b2 - b1) * (v[:, 0] - s1) / (s2 - s1) - v[:, 1] * side,
		lambda v: v[:, 2] - hinged(v[:, 0])[:, 2]]
	piece = opened(m, fields, lambda c, n: (c[:, 1] * side > 1) & (c[:, 2] < 84) & (c[:, 0] > first - 6) & (c[:, 0] < last + 6) & (n[:, 2] < 0.3) & (np.abs(c[:, 1]) < 34) & (c[:, 2] < belly(c[:, 0], np.minimum(np.abs(c[:, 1]), 24)) + 12))
	if side < 0:
		return
	door = "gear_right_door"
	m.add(door, mesh.thick(piece, "main.door", 0.2, "bay", "bay"))
	a, b = HINGE
	way = unit(b - a)
	opens = np.radians(DOORS["main"]["opens"])
	if np.cross(way, wrap(310.0, 0.0) - a)[2] > 0:
		way = -way
	m.joint(door, a, None, "rotate", way, "gear.doors", rig.eased(opens))
	t = np.linspace(0.02, 0.97, 26)
	for k, (s, half, high) in enumerate(((278.2, 0.45, 0.8), (291.5, 0.3, 0.6), (303.0, 0.3, 0.6), (309.5, 0.3, 0.8), (326.5, 0.3, 0.9), (343.2, 0.45, 1.3))):     # frames across it
		rows = np.stack([wrap(s - half, t, 0.18), wrap(s - half * 0.8, t, high), wrap(s + half * 0.8, t, high), wrap(s + half, t, 0.18)], 1)
		m.loft(door, f"main.door.frame.{k}", rows, "bay", closed=True, smooth=False)
		for end, next_ in ((0, 1), (-1, -2)):
			m.cap(door, f"main.door.frame.{k}.end.{end}", rows[end], "bay", rows[next_].mean(0))
	s = np.linspace(279, 342.6, 24)
	for k, (share, high) in enumerate(((0.02, 0.6), (0.36, 0.5), (0.68, 0.6), (0.965, 0.35))):     # and along it
		rows = np.stack([np.array([wrap(x, share + d, h) for x in s]) for d, h in ((-0.012, 0.18), (-0.010, high), (0.010, high), (0.012, 0.18))], 1)
		m.loft(door, f"main.door.stringer.{k}", rows, "bay", closed=True, smooth=False)
		for end, next_ in ((0, 1), (-1, -2)):
			m.cap(door, f"main.door.stringer.{k}.end.{end}", rows[end], "bay", rows[next_].mean(0))
	# the strong arm down its front, from the hinge to the jack's pin
	low = 0.27
	t = np.linspace(low, 1.0, 22)
	for k, s in enumerate((281.2, 340.5)):
		rows = []
		for d, h in ((-0.7, 0), (-0.7, 1), (0.7, 1), (0.7, 0)):
			high = 0.25 + h * np.interp(t, [low, low + 0.12, 0.8, 1], [1.1, 1.9, 2.4, 1.7]) * (1 if k == 0 else 0.4)     # the strut lies close over the aft one
			rows.append(wrap(s + d, t, high))
		m.loft(door, f"main.door.arm.{k}", np.stack(rows, 1), "gear", closed=True, smooth=False)
		m.cap(door, f"main.door.arm.{k}.end", np.stack(rows, 1)[0], "gear", rows[0][3])
		m.cap(door, f"main.door.arm.{k}.tip", np.stack(rows, 1)[-1], "gear", np.stack(rows, 1)[-2].mean(0))
	pin_ = a + rig.turning(way, -opens) @ (at(DOORS["main"]["jack"]["pin"]) - a)
	pin_ = wrap(281.2, low + 0.05, 2.6) if np.linalg.norm(pin_ - wrap(281.2, low + 0.05, 2.6)) < 2.5 else pin_
	foot = at(DOORS["main"]["jack"]["foot"])
	places = [(v, a + rig.turning(way, t_) @ (pin_ - a)) for v, t_ in rig.eased(opens, 17)]
	jack(m, "gear_right_door", foot, pin_, way, places, "gear.doors", min(DOORS["main"]["jack"]["gland"] + 1, np.linalg.norm(pin_ - foot) - 1.5), 1.35, 0.55, built=0.0)
	m.box("airframe", "main.door.jack.bracket", foot + [0, -0.4, 1.6], (1.5, 1.4, 0.8), "bay", bevel=0.2)
	return pin_, foot


def main_well(m, wrap):
	"""The starboard well: the keel's wall, the duct's underside, the outer wall down to the hinge; closed below aft of the door."""
	first, last, end = DOORS["main"]["fore"], DOORS["main"]["aft"], 354.5
	stations = np.unique(np.concatenate([np.linspace(first, last, 24), [last + 0.02], np.linspace(last + 0.5, end, 4)]))
	def ring(s, inset=0.0):
		edge = float(inner(min(s, last)))
		wide = float(_wide(s)) * 0.90
		hinge = hinged(min(s, last))
		foot = wrap(s, 1.0, 0.25) if s > last else wrap(s, 1.0)     # its wall comes down on the skin's cut edge, which bows out from the straight hinge
		skin = lambda b: float(belly(s, b))
		roof = np.linspace(0.7, wide, 12)
		side = min(hinge[1] - 0.45, 26.5)
		near = max(edge - 0.6, edge * 0.5 + 0.35)     # up off the skin at once, whose faces sag between their corners
		p = [(edge, skin(edge) + 0.01), (near, skin(near) + 0.4)] + [(0.7 + inset, skin(0.7) + 1.0 + inset)] + [(0.7 + inset, z) for z in np.linspace(skin(0.7) + 3, float(floor(s, 0.7, 0.4)) - 2, 4)] + [(max(b, 0.7 + inset), z - inset) for b, z in zip(roof, floor(s, roof, 0.4))] + [(side - 3 - inset, 87.5 - inset), (side - inset, 86.0 - inset), (side - inset, 82.5), (foot[1] - inset, foot[2] + 0.02)]
		return np.array([(s, *q) for q in p])
	rows = np.array([ring(s) for s in stations])
	m.loft("airframe", "main.well", rows, "bay", inside=(310, 14, 76), inward=True, smooth=False)
	for s, name, away in ((first, "fore", 400), (end, "aft", 200)):
		skin = wrap(s, np.linspace(0.97, 0.03, 14), 0.02 if name == "fore" else 0.25)     # the bulkhead reaches the skin round the belly's corner
		m.cap("airframe", f"main.well.{name}", np.vstack([ring(s), skin]), "bay", (away * -1 + 620 if name == "aft" else 200, 14, 76), middle=(s, 14.0, 77.5))
	some = [last, last + 0.05] + [s for s in stations if s > last + 0.1]     # its floor and side behind the door, inside the skin
	share = np.linspace(0, 1, 16)
	base = np.array([wrap(s, share, 0.25 if s > last else 0.0) for s in some])
	m.loft("airframe", "main.well.floor", base, "bay", inside=(350, 24, 40), smooth=False)
	for k, s in enumerate((309.5, 319.0, 329.0, 339.0)):     # hoops round it, clear of the wheel
		a, b = ring(s), ring(s, 0.85)
		rows = np.stack([a + [-0.35, 0, 0], b + [-0.35, 0, 0], b + [0.35, 0, 0], a + [0.35, 0, 0]])[:, 2:-1]
		m.loft("airframe", f"main.well.hoop.{k}", rows, "bay", inside=(s, 14, 76), inward=True, smooth=False)
		for end, next_ in ((0, 1), (-1, -2)):
			m.cap("airframe", f"main.well.hoop.{k}.end.{end}", rows[:, end], "bay", rows[:, next_].mean(0))
	for k, (b, w, r) in enumerate(((24.4, 85.2, 0.42), (23.4, 85.6, 0.28), (22.4, 85.9, 0.28), (24.9, 84.0, 0.22))):
		s = np.linspace(first + 0.5, last, 10)
		m.tube("airframe", "main.well.pipe", np.column_stack([s, np.minimum(b, hinged(s)[:, 1] - 1.6 - (24.9 - b)), np.full(10, w)]), r, "pipe", columns=8, copy=k)


def main(m):
	wrap = Wrap()
	for side in (1, -1):
		main_door(m, side, wrap)
	some = type(m)()
	some.parts["gear_right_door"], some.joints["gear_right_door"] = m.parts.pop("gear_right_door"), m.joints.pop("gear_right_door")
	for name in [k for k in m.joints if k.startswith("gear_right_door")]:
		some.joints[name], some.parts[name] = m.joints.pop(name), m.parts.pop(name)
	main_well(some, wrap)
	g = Leg()
	n = main_joints(some, g)
	for build in (main_strut, main_arm, main_wheel, main_brace, main_jack):
		build(some, g, n)
	port = lambda s: s and s.replace("right", "left")
	twin = np.array([1.0, -1, 1])
	for name, part in some.parts.items():
		m.add(name, part)
		m.add(port(name) if name != "airframe" else name, mirrored(part, lambda i: f"{i}.port"))
	for name, joint in some.joints.items():
		m.joints[name] = joint
		other = dict(joint, at=joint["at"] * twin, parent=port(joint["parent"]))
		if "axis" in joint:
			other["axis"] = joint["axis"] * twin * (-1 if joint["motion"] == "rotate" else 1)
		if joint.get("drive"):
			other["drive"] = port(joint["drive"])
		m.joints[port(name)] = other


def fit(m):
	nose_door(m)
	nose_well(m)
	nose(m)
	main(m)
