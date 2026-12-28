# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Rafale's undercarriage, drawn down with its oleos at full length and
# stowed by its joints: the nose leg folds forward under the cockpit, the main
# legs forward under the air ducts, their wheels turning as they go. Wheels,
# axles and door edges are solved or straightened from ex-FR24b, ex-FR118IS,
# ex-IN8468424 and ex-FR113IW (marks-2026-12-22/rect.py). The main legs, their
# swing, stays, jacks and doors are measured from ex-FR113IY and ex-FR113IW
# (gear-2026-12-23); the bays, the nose jack, the nose side doors' hinges and
# all timing are guessed. The nose leg's shapes come from the Typhoon's gear.py.
import numpy as np

import airframe as A
import fittings
import mesh
import rig

SIDES = ((1, "right"), (-1, "left"))
NOSE = {"wheel": (4619.0, 0.0, -1768.0), "pivot": (4660.0, 0.0, -340.0), "radius": 181.0, "width": 132.0, "out": 153.0, "height": -114.0}
# the main leg swings in one piece about one slanted axis: the wheel half stowed in ex-FR113IW fits a turn of 92 degrees about it as well as
# it fits any place at all, and 109 lays the wheel between the duct and the closed doors, its foot passing 30 clear of the big door's hinge; the axis runs behind the
# leg's own line. That line is from ex-FR113IY, ex-FR24b, ex-IN8468424 and ex-FR118IS
MAIN = {"wheel": (9431.0, 1414.0, -1712.0), "foot": (9431.0, 1139.0, -1712.0), "top": (9395.0, 1041.0, -369.0), "pivot": (9457.0, 1023.0, -369.0), "axis": (0.1693, 0.7971, 0.5797), "swing": 1.8943, "radius": 390.0, "width": 276.0}
# its pins, both sides of ex-FR113IY triangulated: the jack's on the leg and its foot in the bay, the folding stay's foot on the leg, knee and head
# (the jack's foot is drawn 47 mm and its pin 12 from there, or the jack would meet the stowed leg)
JACK = {"pin": (9294.0, 1083.0, -835.0), "foot": (9303.0, 854.0, -224.0)}
STAY = {"foot": (9420.0, 912.0, -960.0), "knee": (9098.0, 755.0, -671.0), "head": (8955.0, 580.0, -405.0)}
STROKE = {"nose": 250.0, "main": 345.0}     # from the wheels in flight to those at rest on the ground
NOSE_DOOR = [(2884, -258), (2884, 258), (4540, 214), (4540, -214)]
NOSE_SIDE = [(4540, 0), (4540, 190), (4810, 152), (5080, 92), (5080, 0)]
# the main doors' seams, from ex-FR30SJ and both sides of ex-FR113IY, which agree to 20 mm
BODY_DOOR = [(7530, 412), (7548, 922), (7705, 1004), (7805, 1056), (7922, 1103), (8050, 1123), (8234, 1131), (8480, 1131), (8778, 1122), (8833, 1118), (9110, 1060), (9000, 656), (8793, 445)]
LEG_DOOR = [(9000, 656), (9110, 1060), (9604, 1100), (9600, 640)]     # its aft outer corner 20 out from where it was read, for the leg's head
LEG_HINGE = {"at": (9659.0, 700.0, -558.0), "axis": (0.106, 0.923, 0.371), "turn": 1.544}     # behind its aft edge, on arms: the door's corners open in ex-FR24b and ex-FR113IY
SKIN = ("paint",)


def plan(v):
	return np.asarray(v)[:, :2]


def opened(m, node, outline, name):
	# Takes an outline out of the belly's skin as a door of its own
	piece = mesh.cut(m.part("airframe"), np.asarray(outline, float), plan, lambda f, n, c: f in SKIN and n[2] < 0.3 and c[2] < -200)
	mesh.plate(piece, name, 9.0, "bay", "bay")
	mesh.merge(m.part(node), piece)
	return piece


def bay(m, name, rows):
	# A bay's inside: sections along it, each from a foot just inside the skin, up, over and down to the other. Wider than its opening, so a look in at any slant meets a wall
	rows = np.asarray(rows, float)
	middle = rows.mean((0, 1))
	m.loft("airframe", f"{name}.walls", rows, "bay", along=2, round_=rows.shape[1] - 1, inside=middle, inward=True, smooth=False)
	skin = fittings.Skin(m, ["airframe"], finishes=SKIN)
	for ring, word in ((rows[0], "fore"), (rows[-1], "aft")):     # each end's foot follows the belly between the walls' feet, which bows below a straight line
		across = np.linspace(ring[-1, 1], ring[0, 1], 14)[1:-1]
		belly = skin.meet(np.column_stack([0 * across + ring[0, 0], across, 0 * across - 3000]), (0, 0, 1.0))[0]
		ring = np.vstack([ring, belly[np.isfinite(belly[:, 2])] + [0, 0, 1]])
		m.cap("airframe", f"{name}.{word}", ring, "bay", ring.mean(0) + 900 * np.sign(ring[0, 0] - middle[0]) * np.array([1.0, 0, 0]))


def tyre(m, node, middle, radius, width, rim, name, out, dish_="wheel"):
	# A wheel about a level axle: the tyre's round shoulders and tread, its rim's dish on either side
	w, r = width / 2, radius
	profile = [(-0.62, rim), (-0.80, rim + 10), (-0.97, rim + (r - rim) * 0.36), (-1.0, rim + (r - rim) * 0.58), (-0.93, rim + (r - rim) * 0.80), (-0.76, r - 8), (-0.55, r - 1), *[(k + d, r - deep) for k in (-0.42, -0.14, 0.14, 0.42) for d, deep in ((-0.028, 0), (-0.02, 6), (0.02, 6), (0.028, 0))], (0.55, r - 1), (0.76, r - 8), (0.93, rim + (r - rim) * 0.80), (1.0, rim + (r - rim) * 0.58), (0.97, rim + (r - rim) * 0.36), (0.80, rim + 10), (0.62, rim)]
	a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	ring = lambda y, q: np.stack([middle[0] + q * np.sin(a), np.full(48, middle[1] + y), middle[2] + q * np.cos(a)], -1)
	m.loft(node, f"{name}.tyre", [ring(k * w, q) for k, q in profile], "tyre", closed=True)
	for side in (-1, 1):
		deep = 0.30 if side == out else 0.12
		dish = [(0.62, rim), (0.66, rim - 6), (0.62, rim - 14), (deep + 0.12, rim * 0.72), (deep, rim * 0.52), (deep + 0.06, rim * 0.42), (deep + 0.16, rim * 0.38), (deep + 0.18, 1.0)]
		m.loft(node, f"{name}.rim.{side}", [ring(side * k * w, q) for k, q in dish], lambda i, j: "wheel" if i < 2 or (side == out and i == 3) else dish_, closed=True, facing=(0, side, 0))
		for i in range(9):
			t = 2 * np.pi * i / 9
			at = np.array([middle[0] + rim * 0.62 * np.sin(t), middle[1] + side * (deep + 0.07) * w, middle[2] + rim * 0.62 * np.cos(t)])
			m.tube(node, f"{name}.bolt.{side}", [at, at + [0, side * 9, 0]], 8, "steel", columns=6, copy=i)


def aim(m, name, parent, at, ways, across, drive):
	# Two turns that point a part, drawn along the last of `ways` ([drive, direction]), along each of them: about `across`, then up or down from the plane square to it
	ways = [(t, np.asarray(w, float) / np.linalg.norm(w)) for t, w in ways]
	first = ways[-1][1]
	flat = lambda w: w - across * (w @ across)
	turn = np.unwrap([np.arctan2(np.cross(first, w) @ across, flat(first) @ flat(w)) for _, w in ways])
	rise = [np.arcsin(w @ across) - np.arcsin(first @ across) for _, w in ways]
	one = m.joint(f"{name}_aim", at, parent, "rotate", across, drive, [[t, round(float(v - turn[-1]), 5)] for (t, _), v in zip(ways, turn)], built=1.0)
	return m.joint(name, at, one, "rotate", np.cross(flat(first), across), drive, [[t, round(float(v), 5)] for (t, _), v in zip(ways, rise)], built=1.0)


def carried(m, strut, p):
	# Where a point of a part drawn at 1 stands at each of its joint's keys
	joint = m.joints[strut]
	pin, down = np.asarray(joint["at"], float), joint["keys"][-1][1]
	return [(t, pin + rig.turning(joint["axis"], out - down) @ (np.asarray(p, float) - pin)) for t, out in joint["keys"]]


def jack(m, name, strut, foot, pin, axis, drive, body, thick, thin, tail=40.0, block=0.0):
	# A jack from a foot on the airframe to a pin on a part drawn at 1: its body turns about the foot, its rod slides
	path = [(t, p - foot) for t, p in carried(m, strut, pin)]
	way, length = path[-1][1] / np.linalg.norm(path[-1][1]), float(np.linalg.norm(path[-1][1]))
	stroke = length - min(float(np.linalg.norm(v)) for _, v in path)
	one = aim(m, f"gear_{name}_jack", None, foot, path, axis / np.linalg.norm(axis), drive)
	two = m.joint(f"gear_{name}_jack_rod", foot, one, "slide", way, drive, [[t, round(float(np.linalg.norm(v)) - length, 3)] for t, v in path], built=1.0)
	m.tube(one, f"{name}.jack", [foot - way * tail, foot - way * (tail - 20), foot + way * (body - 24), foot + way * (body - 20), foot + way * body], [thick * 0.8, thick, thick, thick * 1.2, thick * 1.2], "gear", columns=18)
	m.tube(one, f"{name}.jack.pin", [foot - axis * (thick + 16), foot + axis * (thick + 16)], thick * 0.5, "steel", columns=14)
	m.tube(two, f"{name}.jack.rod", [foot + way * max(80.0, stroke - tail + 24), foot + way * length], thin, "oleo", columns=16)
	m.tube(two, f"{name}.jack.eye", [pin - axis * 44, pin + axis * 44], thin * 1.5, "gear", columns=14)
	if block:
		cheeks(m, f"{name}.jack.foot", foot, axis, thick + 14, block)
	else:
		m.box("airframe", f"{name}.jack.foot", foot + [0, 0, thick * 1.1], (thick, thick * 1.3, thick * 0.9), "bay", bevel=8)


def cheeks(m, name, at, axis, spread, tall):
	# Two plates hung from a bay's roof that hold a pin between them
	axis = axis / np.linalg.norm(axis)
	up = np.array([0, 0, 1.0]) - axis * axis[2]
	up /= np.linalg.norm(up)
	fore = np.cross(axis, up)
	for k, q in enumerate((-1, 1)):
		web(m, "airframe", f"{name}.{k}", at + axis * q * spread + np.array([(-30, -10), (-18, -28), (18, -28), (30, -10), (44, tall), (-44, tall)], float) @ np.array([fore, up]), axis, 12, "bay")


def links(m, name, above, slide, a, b, first, second, axis, bend, along, stroke, drive, upper_=((74, 58), None), lower_=((58, 58), None)):
	# A pair of torque links between the fixed leg and what slides in it: metres of lift on the drive; each link's widths and its hole
	axis = np.asarray(axis, float)
	knee = rig.elbow(a, b, first, second, axis, bend)
	turn = lambda p, q: float(np.arctan2(np.cross(p, q) @ axis, p @ q))
	upper, lower = [], []
	for lift in np.linspace(0, stroke, 9):
		there = b - along * lift
		k = rig.elbow(a, there, first, second, axis, bend)
		upper.append([round(lift / 1000, 5), round(turn(knee - a, k - a), 5)])
		lower.append([round(lift / 1000, 5), round(turn(b - knee, there - k), 5)])
	one = m.joint(f"gear_{name}_link_upper", a, above, "rotate", axis, drive, upper)
	two = m.joint(f"gear_{name}_link_lower", b, slide, "rotate", axis, drive, lower)
	wishbone(m, one, f"{name}.link.upper", a, knee, upper_[0], 26, "gear", axis, upper_[1])
	wishbone(m, two, f"{name}.link.lower", knee, b, lower_[0], 24, "gear", axis, lower_[1])
	m.tube(one, f"{name}.link.pin", [knee - axis * 44, knee + axis * 44], 13, "steel", columns=10)


def beam(m, node, name, a, b, high, wide, axis, finish="gear"):
	# A strut with a groove down each face, from a to b: `high` across the stay's plane, `wide` along the pins' axis
	along = (b - a) / np.linalg.norm(b - a)
	up = np.cross(axis, along)
	h, w, g, d = high / 2, wide / 2, 0.36, 0.26     # half sizes, and the groove's half width and depth as shares of them
	line = np.array([(-1, -1), (-1, -g), (d - 1, -g), (d - 1, g), (-1, g), (-1, 1), (-g, 1), (-g, 1 - d), (g, 1 - d), (g, 1), (1, 1), (1, g), (1 - d, g), (1 - d, -g), (1, -g), (1, -1), (g, -1), (g, d - 1), (-g, d - 1), (-g, -1)]) * [h, w]
	ring = lambda p: p + line[:, :1] * up + line[:, 1:] * axis
	m.loft(node, name, np.array([ring(a), ring(b)]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", ring(a), finish, b)
	m.cap(node, f"{name}.b", ring(b), finish, a)


def shackle(m, node, name, a, b, wide, thick, axis, finish="gear"):
	# A flat plate round two pins, half-round at each end, `wide` across and `thick` along the pins' axis
	along = (b - a) / np.linalg.norm(b - a)
	up = np.cross(axis, along)
	t = np.linspace(-np.pi / 2, np.pi / 2, 9)
	line = np.vstack([b + wide / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up), a - wide / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up)])
	web(m, node, name, line, axis, thick, finish)


def stay(m, name, strut, head, knee, foot, axis, drive):
	# The folding stay ahead of the leg (ex-FR113IY): an upper link hinged in the bay, and a grooved lower one forked over it at the knee, down to the
	# leg's inboard arm. The leg does not swing square to it, so the lower link has a swivel at each end
	head, knee, foot = (np.asarray(p, float) for p in (head, knee, foot))
	u, v = knee - head, foot - knee
	first, second = float(np.linalg.norm(u)), float(np.linalg.norm(v))
	u, v = u / first, v / second
	hinge = axis - u * (axis @ u)
	hinge /= np.linalg.norm(hinge)
	side = np.cross(hinge, u)
	path, middle, spread = carried(m, strut, foot), [], []
	for t, p in path:
		d = p - head
		cosine = (first ** 2 + d @ d - second ** 2) / (2 * first) / np.hypot(d @ u, d @ side)
		if abs(cosine) > 1:
			raise ValueError(f"{name}: the stay does not reach with the leg at {t}")
		middle.append(np.arctan2(d @ side, d @ u))
		spread.append(np.arccos(cosine))
	middle = np.unwrap(middle)
	sign = min((1, -1), key=lambda q: abs(middle[-1] + q * spread[-1]))
	fold = middle + sign * np.array(spread)
	fold -= fold[-1]
	one = m.joint(f"gear_{name}_stay_upper", head, None, "rotate", hinge, drive, [[t, round(float(f), 5)] for (t, _), f in zip(path, fold)], built=1.0)
	ways = []
	for (t, p), f in zip(path, fold):
		back = rig.turning(hinge, -f)
		ways.append((t, back @ (p - head) - (knee - head)))
	two = aim(m, f"gear_{name}_stay_lower", one, knee, ways, hinge, drive)
	level = hinge - v * (hinge @ v)
	level /= np.linalg.norm(level)
	beam(m, one, f"{name}.stay.upper", head + u * 34, knee - u * 40, 52, 44, hinge)
	shackle(m, one, f"{name}.stay.head", head, head + u * 60, 60, 44, hinge)
	shackle(m, one, f"{name}.stay.tongue", knee - u * 60, knee, 56, 40, hinge)
	beam(m, two, f"{name}.stay.lower", knee + v * 92, foot - v * 72, 54, 74, level)
	for k, q in enumerate((-1, 1)):
		web(m, two, f"{name}.stay.fork.{k}", fork(knee + v * 118, knee, 62, level) + level * q * 32, level, 15, "gear")
	m.tube(two, f"{name}.stay.pin", [knee - level * 46, knee - level * 42, knee + level * 42, knee + level * 46], [15, 21, 21, 15], "steel", columns=16)
	shackle(m, two, f"{name}.stay.end", foot - v * 96, foot, 58, 42, level)
	m.tube("airframe", f"{name}.stay.foot", [head - hinge * 52, head + hinge * 52], 20, "gear", columns=12)
	cheeks(m, f"{name}.stay.block", head, hinge, 40, 230.0)
	return level


def fork(a, b, wide, axis):
	# The outline of a plate square at a and round about the pin b
	along = (b - a) / np.linalg.norm(b - a)
	up = np.cross(axis, along)
	t = np.linspace(-np.pi / 2, np.pi / 2, 11)
	return np.vstack([b + wide / 2 * (np.cos(t)[:, None] * along + np.sin(t)[:, None] * up), a + up * wide * 0.42, a - up * wide * 0.42])


def wishbone(m, node, name, a, b, wide, deep, finish, axis, hole=None):
	# A flat link between two pins, `wide` along the pins' axis at each end, with a round hole through it at (share of its length, radius)
	a, b, axis = (np.asarray(v, float) for v in (a, b, axis))
	axis = axis / np.linalg.norm(axis)
	long = np.linalg.norm(b - a)
	along = (b - a) / long
	up = np.cross(axis, along)
	corners = [(-20, -wide[0] * 0.42), (0, -wide[0] / 2), (long, -wide[1] / 2), (long + 20, -wide[1] * 0.42), (long + 20, wide[1] * 0.42), (long, wide[1] / 2), (0, wide[0] / 2), (-20, wide[0] * 0.42)]
	line = np.array([np.array(corners[i]) + (np.array(corners[(i + 1) % 8]) - corners[i]) * t for i in range(8) for t in ((0, 0.25, 0.5, 0.75) if i in (1, 5) else (0,))])
	place = lambda q, h: a + q[:, :1] * along + q[:, 1:] * axis + up * h
	edge = line * [1, 1]
	if hole:
		middle = np.array([hole[0] * long, 0.0])
		way = line - middle
		inner = middle + way / np.linalg.norm(way, axis=1, keepdims=True) * hole[1]
		m.loft(node, name, np.array([place(edge, deep / 2), place(inner, deep / 2), place(inner, -deep / 2), place(edge, -deep / 2), place(edge, deep / 2)]), finish, closed=True, smooth=False)
	else:
		m.loft(node, name, np.array([place(edge, deep / 2), place(edge, -deep / 2)]), finish, closed=True, smooth=False)
		m.cap(node, f"{name}.a", place(edge, deep / 2), finish, (a + b) / 2)
		m.cap(node, f"{name}.b", place(edge, -deep / 2), finish, (a + b) / 2)
	for end, pin, w in (("a", a, wide[0]), ("b", b, wide[1])):
		m.tube(node, f"{name}.eye.{end}", [pin - axis * w * 0.5, pin + axis * w * 0.5], deep * 0.95, finish, columns=14)


def web(m, node, name, line, normal, thick, finish):
	# A flat plate of any outline
	line, normal = np.asarray(line, float), np.asarray(normal, float) / np.linalg.norm(normal)
	m.loft(node, name, np.array([line - normal * thick / 2, line + normal * thick / 2]), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", line - normal * thick / 2, finish, line.mean(0))
	m.cap(node, f"{name}.b", line + normal * thick / 2, finish, line.mean(0))


def shut(turn, by=0.16, count=13):
	# Keys for a door the gear passes through: open over the drive's first share, shut again over its last, as every photo with the wheels down shows it
	t = np.linspace(0, 1, count)
	ease = t * t * (3 - 2 * t)
	return [[round(float(a * by), 5), round(float(turn * e), 6)] for a, e in zip(t, ease)] + [[round(float(1 - by + a * by), 5), round(float(turn * (1 - e)), 6)] for a, e in zip(t, ease)]


def ribs(m, node, name, outline, count, finish="bay", tall=30.0, at=None):
	# Stiffeners across a door's inside, and the raised rim round it
	q = np.asarray(outline, float)
	face = fittings.Skin(m, [node], finishes=SKIN)
	middle = q.mean(0)
	def lay(points, lift):
		at, _ = face.meet(np.column_stack([points, np.full(len(points), -3000.0)]), (0, 0, 1.0))
		at[~np.isfinite(at[:, 2]), 2] = np.nanmean(at[:, 2])
		return np.column_stack([points, at[:, 2] + lift])
	line = np.vstack([a + (b - a) * np.linspace(0, 1, 5)[:-1, None] for a, b in zip(q, np.roll(q, -1, 0))])
	draw = lambda by: middle + (line - middle) * (1 - by / np.linalg.norm(line - middle, axis=1, keepdims=True))
	rows = [lay(draw(26), 7), lay(draw(30), tall), lay(draw(58), tall), lay(draw(62), 7)]
	m.loft(node, f"{name}.rim", np.array(rows), finish, closed=True, facing=(0, 0, 1), smooth=False)
	for i, s in enumerate(at or q[:, 0].min() + (q[:, 0].max() - q[:, 0].min()) * np.arange(1, count + 1) / (count + 1)):
		hit = [a[1] + (b[1] - a[1]) * (s - a[0]) / (b[0] - a[0]) for a, b in zip(q, np.roll(q, -1, 0)) if (a[0] - s) * (b[0] - s) <= 0 and a[0] != b[0]]
		y = np.linspace(min(hit) + 46, max(hit) - 46, 9)
		rows = [lay(np.column_stack([np.full(9, s + d), y]), h) for d, h in ((-17, 7), (-14, tall), (14, tall), (17, 7))]
		m.loft(node, f"{name}.rib", np.array(rows), finish, inside=(s, middle[1], -3000.0), copy=i, smooth=False)


def lamp(m, node, name, at, half, copy):
	# A landing lamp's box: its curved bright face forward, a bevelled case behind (ex-FR24b)
	w, h = half
	rows = []
	for t in np.linspace(-1, 1, 9):
		rows.append([at + [-34 * np.sqrt(max(1 - (0.86 * t) ** 2, 0)), y, h * t] for y in (-w, w)])
	m.loft(node, f"{name}.glass", np.array(rows), "lamp", facing=(-1, 0, 0), copy=copy)
	for j, side in ((0, -1), (1, 1)):     # its curved ends
		end = np.array([[row[j], row[j] * [0, 1, 1] + [at[0] - 12, 0, 0]] for row in rows])
		m.loft(node, f"{name}.end.{j}", end, "gear", facing=(0, side, 0), copy=copy, smooth=False)
	outer = lambda s, k: [at + [s, y * k * w, z * k * h] for y, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	m.loft(node, f"{name}.case", np.array([outer(-14, 1.0), outer(-16, 1.10), outer(20, 1.10), outer(62, 0.7)]), "gear", closed=True, smooth=False, copy=copy)
	m.cap(node, f"{name}.back", np.array(outer(62, 0.7)), "gear", at, copy=copy)


def nose(m):
	pivot, wheel = np.array(NOSE["pivot"]), np.array(NOSE["wheel"])
	piece = opened(m, "gear_nose_door", NOSE_DOOR, "nose.door")
	rims = np.array(piece.vertices)
	port = rims[np.abs(rims[:, 1] - np.interp(rims[:, 0], [2884, 4540], [-258, -214])) < 2]
	level = np.polyfit(port[:, 0], port[:, 2], 1)
	a, b = (np.array([s, np.interp(s, [2884, 4540], [-258, -214]), np.polyval(level, s)]) for s in (2884.0, 4540.0))
	m.joint("gear_nose_door", a, None, "rotate", a - b, "gear.doors", shut(1.70), built=0.0)
	ribs(m, "gear_nose_door", "nose.door", [(2900, -230), (2900, 232), (4526, 190), (4526, -188)], 7, tall=14.0)
	fittings.blade(m, "gear_nose_door")
	for side, word in SIDES:
		door = np.array(NOSE_SIDE, float) * [1, side]
		piece = opened(m, f"gear_nose_side_{word}", door, f"nose.side.{word}")
		skin = fittings.Skin(m, [f"gear_nose_side_{word}"], finishes=SKIN)
		ends, _ = skin.meet(np.array([[4560.0, side * 186, -3000], [5070.0, side * 92, -3000]]), (0, 0, 1.0))
		m.joint(f"gear_nose_side_{word}", ends[0], None, "rotate", side * (ends[1] - ends[0]), "gear.nose", rig.early(1.45), built=0.0)
	roof = lambda q: np.interp(q[:, 0], [2884, 3480, 3640, 4540, 5080], [86, 82, -56, -112, -250])
	half = lambda q: np.interp(q, [2884, 4540, 4541, 4810, 5080], [258, 214, 190, 152, 92])
	along = np.concatenate([[2866.0], np.linspace(2960, 3480, 7), [3560, 3640], np.linspace(3720, 4540, 10), [4546, 4640, 4810, 4900, 4990, 5092]])
	wide, high = half(along), roof(along[:, None])
	foot = fittings.Skin(m, ["airframe"], finishes=SKIN).meet(np.column_stack([np.clip(along, 2870, 5088), wide + 3, 0 * along - 3000]), (0, 0, 1.0))[0][:, 2]
	foot = np.where(np.isfinite(foot), foot, np.nanmean(foot)) + 1     # no gap to see past at the skin's edge
	bay(m, "nose.bay", np.stack([np.column_stack([along, y, z]) for y, z in ((-wide - 2, foot), (-wide - 28, np.minimum(foot + 60, high)), (-wide - 28, high), (0 * wide, high), (wide + 28, high), (wide + 28, np.minimum(foot + 60, high)), (wide + 2, foot))], 1))
	for i, s in enumerate((3060, 3330, 3620, 3900, 4180, 4460)):     # frames across the bay's sides, pipes along them
		for side in (-1, 1):
			foot, top = np.polyval(level, s) + 26, float(roof(np.array([[s, 0.0]]))[0]) - 6
			m.box("airframe", f"nose.frame.{side}", (s, side * (half(s) + 18), (foot + top) / 2), (9, 10, (top - foot) / 2), "bay", copy=i)
	for k, (side, z, r) in enumerate(((1, -90, 9), (1, -130, 7), (-1, -110, 10), (-1, -160, 6))):     # outboard of the wheels
		m.tube("airframe", "nose.pipe", [(s, side * (half(s) + 26 - r), z + rise) for s, rise in ((2880, 40), (3500, 0), (4500, -60))], r, "pipe", columns=8, copy=k)
	strut = "gear_nose_strut"
	down = wheel - pivot
	reach = np.hypot(down[0], down[2])
	rise = NOSE["height"] - pivot[2]
	home = np.array([pivot[0] - np.sqrt(reach ** 2 - rise ** 2), 0, pivot[2] + rise])
	swing = float(np.arccos(np.clip(down @ (home - pivot) / reach ** 2, -1, 1)))
	m.joint(strut, pivot, None, "rotate", (0, -1, 0), "gear.nose", rig.eased(swing), built=1.0)
	foot = np.array([4600.0, 0, -1700.0])     # the piston's foot
	along = (foot - pivot) / np.linalg.norm(foot - pivot)
	fore = np.array([along[2], 0, -along[0]])
	fore *= -np.sign(fore[0])
	at = lambda z, f=0.0, y=0.0: pivot + along * ((z - pivot[2]) / along[2]) + fore * f + [0, y, 0]
	frame = [fore, (0, 1, 0), along]
	m.tube(strut, "nose.trunnion", [pivot - [0, 118, 0], pivot + [0, 118, 0]], 38, "gear", columns=18)
	head = []
	for t, half, deep in ((0.0, 118, 42), (0.22, 108, 50), (0.5, 86, 58), (0.8, 66, 62), (1.0, 62, 62)):
		middle = pivot + [0, 0, 14] + (at(-660) - pivot - [0, 0, 14]) * t
		k = np.linspace(0, 2 * np.pi, 28, endpoint=False)
		q = 2 / (3.6 - 1.6 * t)
		head.append([middle + [0, half * np.sign(np.sin(v)) * abs(np.sin(v)) ** q, 0] + fore * deep * np.sign(np.cos(v)) * abs(np.cos(v)) ** q for v in k])
	m.loft(strut, "nose.head", np.array(head), "gear", closed=True)
	m.cap(strut, "nose.head.top", head[0], "gear", head[-1][0])
	m.tube(strut, "nose.case", [at(z) for z in (-640, -700, -706, -730, -736, -930, -936, -962, -968, -1010)], [60, 60, 68, 68, 60, 60, 68, 68, 62, 62], "gear", columns=26)
	# the two lamps on their bracket, either side of the case
	m.box(strut, "nose.lamp.bar", at(-652, 52), (20, 176, 15), "gear", axes=frame, bevel=4)
	for k, side in enumerate((-1, 1)):
		lamp(m, strut, "nose.lamp", at(-792, 62, side * 126), (41, 128), k)
		m.box(strut, "nose.lamp.arm", at(-664, 58, side * 126), (30, 26, 22), "gear", axes=frame, bevel=5, copy=k)
		m.box(strut, "nose.lamp.stay", at(-905, 26, side * 84), (12, 40, 8), "gear", axes=frame, bevel=2, copy=k)
	# steering: its block round the case and a jack across the front with a towing lug at each end
	m.box(strut, "nose.steer.block", at(-1030, 62), (46, 74, 52), "gear", axes=frame, bevel=11)
	for k, side in enumerate((-1, 1)):
		m.tube(strut, "nose.steer", [at(-1078, 78, side * q) for q in (52, 88, 90, 150, 152, 172)], [30, 30, 22, 22, 26, 26], "gear", columns=16, copy=k)
		m.tube(strut, "nose.steer.bolt", [at(-1012, 104, side * 34), at(-1012, 116, side * 34)], 12, "steel", columns=8, copy=k)
	turn = m.joint("gear_nose_steering", at(-1130), strut, "rotate", -along, "steering", [[-np.pi, -np.pi], [np.pi, np.pi]])
	m.tube(turn, "nose.collar", [at(z) for z in (-1010, -1016, -1096, -1130, -1190, -1196, -1222)], [78, 88, 88, 74, 74, 84, 84], "gear", columns=30)
	for k, side in enumerate((-1, 1)):
		m.tube(turn, "nose.tow", [at(-1082, 30, side * q) for q in (70, 176, 178, 214, 216)], [15, 15, 24, 24, 14], "steel", columns=14, copy=k)
	slide = m.joint("gear_nose_oleo", at(-1200), turn, "slide", -along, "oleo.nose", [[0, 0], [1, 1000]])
	m.tube(slide, "nose.piston", [at(-900), at(-1660)], 40, "oleo", columns=26)
	m.tube(slide, "nose.foot", [at(z) for z in (-1622, -1632, -1700, -1770, -1800, -1812)], [48, 58, 64, 64, 54, 34], "gear", columns=22)
	m.tube(slide, "nose.axle", [wheel + [0, y, 0] for y in (-232, -226, -80, 80, 226, 232)], [18, 30, 34, 34, 30, 18], "gear", columns=20)
	for k, side in enumerate((-1, 1)):
		m.tube(slide, "nose.jacking", [at(-1690, -50, side * 24), at(-1690, -74, side * 24)], 15, "steel", columns=10, copy=k)
	spin = m.joint("gear_nose_wheel", wheel, slide, "rotate", (0, -1, 0), "wheel.nose", [[-np.pi, -np.pi], [np.pi, np.pi]])
	for side, word in SIDES:
		tyre(m, spin, wheel + [0, side * NOSE["out"], 0], NOSE["radius"], NOSE["width"], 99.0, f"nose.{word}", side, "hub")
	a, b = at(-1170, -88), at(-1690, -66)
	knee = np.array([4800.0, 0, -1452.0])
	links(m, "nose", turn, slide, a, b, float(np.linalg.norm(knee - a)), float(np.linalg.norm(b - knee)), (0, 1, 0), 1 if rig.elbow(a, b, float(np.linalg.norm(knee - a)), float(np.linalg.norm(b - knee)), np.array([0, 1.0, 0]), 1)[0] > a[0] else -1, along, STROKE["nose"], "oleo.nose", ((104, 50), (0.46, 20)), ((46, 100), (0.6, 18)))
	for d, home in ((-1170, turn), (-1690, slide)):
		for k, side in enumerate((-1, 1)):
			m.box(home, f"nose.link.lug.{d}", at(d, -70, side * 58), (26, 8, 22), "gear", axes=frame, bevel=5, copy=k)
	# the jack behind the leg that swings it forward
	for k, side in enumerate((-1, 1)):
		m.box(strut, "nose.jack.lug", at(-1000, -74, side * 38), (34, 8, 26), "gear", axes=frame, bevel=5, copy=k)
	jack(m, "nose", strut, np.array([5040.0, 0, -372.0]), at(-1000, -88), np.array([0, 1.0, 0]), "gear.nose", 430, 38, 24)
	for k, side in enumerate((-1, 1)):     # hoses down the leg
		m.tube(strut, "nose.hose", [pivot + [40, side * 58, -60], at(-700, -40, side * 70), at(-880, -30, side * 72), at(-1000, -40, side * 78)], 8, "cable", columns=6, copy=k)
		m.tube(slide, "nose.hose.low", [at(-1240, -70, side * 40), at(-1400, -84, side * 54), at(-1560, -64, side * 52), at(-1680, -40, side * 52)], 7, "cable", columns=6, copy=k)


def cavity(m, word, side):
	# The bay behind both doors, guessed but for its opening: under the air duct, and inboard over the belly's skin to where the wheel and the leg lie
	under = fittings.Skin(m, ["airframe"], finishes=SKIN)
	over = fittings.Skin(m, ["airframe"], finishes=("duct",))
	along = np.concatenate([[7505.0, 7560, 7620], np.linspace(7700, 8840, 16), [8900, 8960, 9000, 9040, 9110, 9200, 9300, 9400, 9500, 9598, 9608, 9715]])
	aft = A.ease(along, 8900, 9200)
	def base(y):
		met = under.meet(np.column_stack([along, side * y, 0 * along - 3000.0]), (0, 0, 1.0))[0][:, 2]
		return np.interp(along, along[np.isfinite(met)], met[np.isfinite(met)])
	def wall(z):
		met = under.meet(np.column_stack([along, 0 * along + side * 3000.0, 0 * along + z]), (0, -side, 0))[0][:, 1] * side     # nothing to meet where the wing's root is open
		return np.interp(along, along[np.isfinite(met)], met[np.isfinite(met)]) - 40
	def roof(y):
		duct = over.meet(np.column_stack([along, side * y, 0 * along - 400.0]), (0, 0, 1.0))[0][:, 2] - 8
		return np.fmin(duct, 150 - 160 * aft)     # clear of the jack's upper end
	inner = np.interp(along, [7530, 8793, 9000, 9600], [412, 445, 656, 640]) - 2
	outer = np.interp(along, [s for s, _ in BODY_DOOR[1:11]] + [9604], [y for _, y in BODY_DOOR[1:11]] + [LEG_DOOR[2][1]]) + 2
	deep = np.minimum(np.interp(along, [7505, 7560, 7680, 8560, 8720, 8900, 8990, 9040, 9110, 9715], [398, 300, 62, 62, 330, 400, 500, 604, 632, 626]), inner - 4)
	step = np.minimum(deep + 30, inner - 2)
	line = [(inner, base(inner) + 1), (step, base(step) + 8), (deep, base(deep) + 60), (deep, np.minimum(100, roof(deep)))]
	line += [(y, roof(y)) for y in (deep + (820 - deep) * k / 16 for k in range(1, 17))]     # close enough together that the round duct does not come through between them
	line += [(0 * along + 1100, 140 - 215 * aft), (np.minimum(wall(-60), 1190), 0 * along - 60 - 60 * aft), (wall(-220) - 60 * (1 - A.ease(along, 7760, 7900)), 0 * along - 220), (outer, base(outer) + 1)]
	rows = np.stack([np.column_stack([along, side * y, z]) for y, z in line], 1)
	bay(m, f"main.bay.{word}", rows)
	ring = lambda s: np.array([[s, np.interp(s, along, rows[:, k, 1]), np.interp(s, along, rows[:, k, 2])] for k in range(rows.shape[1])])
	for i, s in enumerate((7630, 8560, 8680, 8810, 9110, 9250, 9540)):     # frames round it, but where the wheel lies close, and pipes along its outer wall
		edge = ring(s)[3:]
		edge[-1] -= (edge[-1] - edge[-2]) * 45 / np.linalg.norm(edge[-1] - edge[-2])     # up from the doors, which lie against the skin
		middle = np.array([s, side * 800.0, -260.0])
		near, far = edge + (middle - edge) * 0.004, edge + (middle - edge) * (24 / np.linalg.norm(middle - edge, axis=1, keepdims=True))
		half = np.array([5.0, 0, 0])
		rows_ = np.stack([near - half, near + half, far + half, far - half], 1)
		m.loft("airframe", f"main.frame.{word}.{i}", rows_, "bay", closed=True, smooth=False)
		for k in (0, -1):
			m.cap("airframe", f"main.frame.{word}.{i}.{k}", rows_[k], "bay", rows_[1 if k == 0 else -2].mean(0))
	for k, (share, r) in enumerate(((0.12, 16), (0.42, 9), (0.62, 9), (0.86, 12))):
		path = []
		for s in (7520, 7960, 8400, 8840, 9200, 9590):
			q = ring(s)
			p = q[-3] + (q[-2] - q[-3]) * share
			path.append(p + (np.array([s, side * 800.0, p[2]]) - p) * ((r + 3) / abs(side * 800.0 - p[1])))
		m.tube("airframe", f"main.pipe.{word}", path, r, "pipe", columns=8, copy=k)


def main(m):
	for side, word in SIDES:
		mirror = np.array([1.0, side, 1])
		body, small = f"gear_{word}_door_body", f"gear_{word}_door_leg"
		opened(m, body, np.array(BODY_DOOR, float) * mirror[:2], f"main.body.{word}")
		opened(m, small, np.array(LEG_DOOR, float) * mirror[:2], f"main.leg.{word}")
		draw = lambda outline: np.array(outline, float) * mirror[:2]
		ribs(m, body, f"main.body.{word}", draw([(7560, 440), (7572, 912), (7925, 1075), (8060, 1095), (8770, 1095), (9072, 1042), (8985, 672), (8785, 469)]), 0, tall=14.0, at=(7640, 7700, 8520, 8640, 8760, 8880))
		ribs(m, small, f"main.leg.{word}", draw([(9026, 676), (9126, 1036), (9582, 1056), (9580, 660)]), 2, tall=16.0)
		# the body's hangs from its inner edge, 1.5 open in ex-FR113IW; the leg's swings down behind the leg, on two arms round the skin's edge
		pins, _ = fittings.Skin(m, [body], finishes=SKIN).meet(np.array([[7535.0, side * 418, -3000], [8788.0, side * 451, -3000]]), (0, 0, 1.0))
		m.joint(body, pins[0], None, "rotate", side * (pins[1] - pins[0]), "gear.doors", shut(-1.5), built=0.0)
		pin, line = np.array(LEG_HINGE["at"]), np.array(LEG_HINGE["axis"]) / np.linalg.norm(LEG_HINGE["axis"])
		m.joint(small, pin * mirror, None, "rotate", side * line * mirror, "gear.main", rig.early(-LEG_HINGE["turn"], by=0.7), built=0.0)
		fore = np.array([1.0, 0, 0]) - line * line[0]
		fore /= np.linalg.norm(fore)
		up = np.cross(fore, line)
		for k, (y, tall) in enumerate(((700.0, 0), (935.0, 14))):     # the outer one's neck taller, as the skin's edge lies further ahead of its pin
			middle = pin + line * ((y - pin[1]) / line[1])
			shape = np.array([(-178, -4), (-150, 62), (-78, 106 + tall), (4, 98 + tall), (24, 62), (17, 0), (0, -8), (-17, 0), (-17, 67 + tall), (-40, 78 + tall), (-80, 74 + tall), (-112, 42), (-122, -4)], float)
			web(m, small, f"main.arm.{k}.{word}", (middle + shape[:, :1] * fore + shape[:, 1:] * up) * mirror, line * mirror, 16, "bay")
			m.tube("airframe", f"main.arm.pin.{word}", [(middle + line * q) * mirror for q in (-22, 22)], 9, "steel", columns=10, copy=k)
			m.box("airframe", f"main.arm.lug.{word}", (middle + fore * 36) * mirror, (30, 20, 9), "bay", copy=k)
	for side, word in SIDES:
		cavity(m, word, side)
		mirror = np.array([1.0, side, 1])
		at3 = lambda v: np.asarray(v, float) * mirror
		pivot, top, wheel, foot = at3(MAIN["pivot"]), at3(MAIN["top"]), at3(MAIN["wheel"]), at3(MAIN["foot"])
		along = (foot - top) / np.linalg.norm(foot - top)
		length = float(np.linalg.norm(foot - top))
		outer = np.array(MAIN["axis"]) / np.linalg.norm(MAIN["axis"]) * mirror     # along the hinge, away from the body
		axis = outer * side     # turning about it carries the wheel forward and up
		legs = m.joint(f"gear_{word}_strut", pivot, None, "rotate", -axis, "gear.main", rig.eased(MAIN["swing"], count=33), built=1.0)
		at = lambda d: top + along * d
		slide = m.joint(f"gear_{word}_oleo", at(900), legs, "slide", -along, f"oleo.{word}", [[0, 0], [1, 1000]])
		m.tube(legs, f"main.trunnion.{word}", [pivot - outer * 172, pivot - outer * 134, pivot - outer * 126, pivot + outer * 26, pivot + outer * 32], [22, 22, 41, 41, 32], "gear", columns=20)
		m.tube(legs, f"main.case.{word}", [at(d) for d in (-34, -22, 104, 180, 246, 254, 282, 290, 640, 648, 690, 698, 880, 886, 902)], [32, 39, 39, 72, 72, 77, 77, 72, 72, 77, 77, 70, 70, 78, 78], "gear", columns=28)
		across = np.cross(along, axis)
		across /= np.linalg.norm(across)
		for d, t, r in ((6, 4, 38), (6, 108, 30)):     # what carries the leg on its hinge, behind it
			m.tube(legs, f"main.head.{word}", [at(d) - outer * t, pivot + along * d - outer * t], r, "gear", columns=18, copy=int(t))
		m_ = lambda d, t: at(d) - outer * t
		# a web from the trunnion's inboard end down to the case; its outboard end has no room under the skin
		web(m, legs, f"main.web.{word}", [m_(-34, 20), m_(-34, 128), m_(24, 128), m_(330, 66), m_(380, 44), m_(330, 20)], across, 30, "gear")
		end = pivot - outer * 165     # its inner bearing is on a beam from the bay's inner wall, past the leg's head and under the jack's end, which swings there
		m.box("airframe", f"main.trunnion.block.{word}", [end[0], (end[1] + side * 632) / 2, end[2]], (20, (abs(end[1]) - 632) / 2 + 12, 26), "bay", bevel=8)
		m.tube(slide, f"main.piston.{word}", [at(620), at(length - 100)], 56, "oleo", columns=28)
		m.tube(slide, f"main.foot.{word}", [at(length + d) for d in (-138, -126, -64, 36, 56, 64)], [59, 66, 68, 68, 56, 38], "gear", columns=24)
		m.tube(slide, f"main.axle.{word}", [foot - [0, side * 62, 0], wheel + [0, side * 44, 0]], 52, "gear", columns=20)
		spin = m.joint(f"gear_{word}_wheel", wheel, slide, "rotate", (0, -1, 0), f"wheel.{word}", [[-np.pi, -np.pi], [np.pi, np.pi]])
		tyre(m, spin, wheel, MAIN["radius"], MAIN["width"], 217.0, f"main.{word}", side, "hub")
		m.tube(slide, f"main.brake.{word}", [wheel - [0, side * d, 0] for d in (134, 128, 30)], [150, 170, 170], "metal", columns=32)
		for i in range(8):
			t = 2 * np.pi * (i + 0.5) / 8
			p = wheel + np.array([118 * np.sin(t), 0, 118 * np.cos(t)])
			m.tube(slide, f"main.brake.piston.{word}", [p - [0, side * d, 0] for d in (124, 152, 156)], [25, 25, 17], "gear", columns=12, copy=i)
		# torque links ahead of the leg (ex-FR118IS)
		square = np.array([-1.0, 0, 0]) + along * along[0]
		square /= np.linalg.norm(square)
		pins = np.cross(along, square)
		pins *= np.sign(pins[1])
		a, b = at(836) + square * 92, at(length - 40) + square * 92
		long = float(np.linalg.norm(b - a))
		bend = 1 if (rig.elbow(a, b, long * 0.62, long * 0.62, pins, 1) - a) @ square > 0 else -1
		links(m, word, legs, slide, a, b, long * 0.62, long * 0.62, pins, bend, along, STROKE["main"], f"oleo.{word}", ((106, 60), (0.42, 20)), ((52, 96), (0.62, 22)))
		for d, home, wide in ((836, legs, 72), (length - 40, slide, 57)):
			for k, q in enumerate((-1, 1)):
				m.box(home, f"main.lug.{word}.{d:.0f}", at(d) + square * 66 + pins * q * wide, (40, 8, 26), "gear", axes=[square, pins, along], bevel=5, copy=k)
		# the jack ahead of the leg that draws it forward and up
		pin = at3(JACK["pin"])
		d = float((pin - top) @ along)
		out = pin - at(d)
		out /= np.linalg.norm(out)
		web(m, legs, f"main.crank.{word}", [at(d - 48) + out * 50, at(d + 64) + out * 50, pin + along * 30 + out * 24, pin - along * 30 + out * 24], np.cross(along, out), 28, "gear")
		jack(m, word, legs, at3(JACK["foot"]), pin, axis, "gear.main", 237.0, 34, 22, tail=167.0, block=130.0)
		# the folding stay, and the leg's inboard arm that takes it
		knee = at3(STAY["foot"])
		d = float((knee - top) @ along)
		out = knee - at(d)
		off = float(np.linalg.norm(out))
		out /= off
		web(m, legs, f"main.arm.{word}", [at(d - 330) + out * 48, at(d - 40) + out * (off - 34), at(d + 40) + out * (off - 34), at(d + 76) + out * 48], np.cross(along, out), 26, "gear")
		m.tube(legs, f"main.arm.bar.{word}", [at(d + 24) + out * 40, at(d) + out * (off - 58)], [46, 31], "gear", columns=18)
		level = stay(m, word, legs, at3(STAY["head"]), at3(STAY["knee"]), knee, axis, "gear.main")
		for k, q in enumerate((-1, 1)):
			shackle(m, legs, f"main.arm.lug.{k}.{word}", at(d) + out * (off - 60) + level * q * 32, knee + level * q * 32, 58, 14, level)
		m.tube(legs, f"main.arm.pin.{word}", [knee - level * 48, knee - level * 44, knee + level * 44, knee + level * 48], [12, 17, 17, 12], "steel", columns=14)
		for k, q in enumerate((-1, 1)):
			m.tube(legs, f"main.hose.{word}", [at(200) + pins * q * 24 - square * 80, at(560) + pins * q * 24 - square * 84, at(740) + pins * q * 62 - square * 58, at(870) + pins * q * 92 + square * 40], 9, "cable", columns=6, copy=k)
			m.tube(slide, f"main.hose.low.{word}", [at(900) + pins * q * 94 + square * 44, at(980) + pins * q * 104 + square * 150, at(1130) + pins * q * 100 + square * 210, at(length - 40) + pins * q * 92 + square * 40], 9, "cable", columns=6, copy=k)


def fit(m):
	nose(m)
	main(m)
