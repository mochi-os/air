# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What carries the Typhoon's stores under the wings, and its fuel tank: the
# outermost launchers on their pylons with the chaff dispenser on each (stations
# 1 and 2), the next pylons with a launcher of the same kind (3 and 4), the
# tanks' pylons and tanks (5 and 6). Odd to starboard. Each is a node of its
# own that the loadout shows. Side views from dvids8904926, from ahead
# dvids5411819 and dvids5411829, from behind mod45155903. Millimetres in the
# working frame. The next pylon's rear and where its launcher sits along it are
# guessed: no solved photo shows them.
import numpy as np

import airframe as A
import fittings

SIDES = ((1, "right"), (-1, "left"))
SHOW = [[0.0, 0.0], [1.0, 1.0]]
RAIL = {"y": 4570.0, "wide": 65.0, "tilt": 0.031}
TANK = {"y": 2790.0, "radius": [[6615, 0], [6618, 14], [6630, 32], [6660, 58], [6700, 80], [6760, 104], [6835, 126], [6900, 155], [7000, 192], [7150, 230], [7300, 257], [7600, 281], [8000, 293], [8500, 296], [9300, 296], [9900, 288], [10400, 266], [10800, 236], [11200, 198], [11500, 165], [11690, 148]], "middle": [[6615, -1354], [7000, -1373], [7600, -1381], [11690, -1385]]}


def flank_of(m, node, names, flank):
	# Where the outermost of a node's built parts lies on one side, looked at straight across: (station, height) -> its place, and the way aft along it
	part = m.parts[node]
	kept = [f for f, i in zip(part.faces, part.islands) if any(i.startswith(n) for n in names)]
	tris = np.array([(f[0], f[k], f[k + 1]) for f in kept for k in range(1, len(f) - 1)])
	a, b, c = np.asarray(part.vertices, float)[tris].transpose(1, 0, 2)
	u, v = (b - a)[:, [0, 2]], (c - a)[:, [0, 2]]
	size = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
	ok = np.abs(size) > 1e-6
	a, b, c, u, v, size = a[ok], b[ok], c[ok], u[ok], v[ok], size[ok]

	def out(s, z):
		w = np.array([s, z]) - a[:, [0, 2]]
		j, k = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / size, (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / size
		met = (j >= -1e-6) & (k >= -1e-6) & (j + k <= 1 + 1e-6)
		if not met.any():
			raise ValueError(f"{node}: nothing at {s:.0f}, {z:.0f}")
		y = (a[:, 1] + j * (b - a)[:, 1] + k * (c - a)[:, 1])[met]
		return np.array([s, y.max() if flank > 0 else y.min(), z])

	def way(s, z):
		along = out(s + 12, z) - out(s - 12, z)
		return along / np.linalg.norm(along)
	return out, way


def plate(m, node, name, rows, finish, columns=30):
	# An upright plate's skin from its sections, low to high: (height, front, rear, half thickness, nose's length, half thickness at the rear, y)
	rings = []
	for z, front, rear, wide, nose, back, y in rows:
		k = np.concatenate([1 - np.cos(np.linspace(0, np.pi / 2, columns // 2)), [1]])
		s = np.concatenate([front + nose * k[:-1], np.linspace(front + nose, rear, 8)[1:]])
		w = np.where(s < front + nose, wide * np.sqrt(np.maximum(1 - ((front + nose - s) / nose) ** 2, 0)), np.interp(s, [front + nose, rear - (rear - front - nose) * 0.35, rear], [wide, wide, back]))
		top = lambda sign, at, half: [[a, y + sign * b, z(a, y + sign * b) if callable(z) else z] for a, b in zip(at, half)]
		rings.append(top(1, s[::-1], w[::-1]) + top(-1, s[1:], w[1:]))
	m.loft(node, name, np.array(rings), finish, closed=True)
	return np.array(rings)


def body(m, node, name, y, first, last, top, low, wide, finish="paint"):
	# A launcher's box: its top and floor lines along it, its front drawn down in a curve to a blunt lip, its corners eased
	s = np.unique(np.concatenate([first + (last - first) * 0 + np.array([0, 6, 20, 45, 80, 120, 165, 215, 270, 330, 400]), np.linspace(first + 520, last, 12)]))
	rows = []
	for v in s:
		t, b, w = float(top(v)), float(low(v)), wide * float(np.interp(v - first, [0, 60, 200], [0.86, 0.96, 1.0]))
		r = min(12.0, (t - b) * 0.35)
		rows.append([[v, y + a, z] for a, z in ((-w + r, b), (w - r, b), (w, b + r), (w, t - r), (w - r * 0.6, t - r * 0.25), (w - r * 1.6, t), (-w + r * 1.6, t), (-w + r * 0.6, t - r * 0.25), (-w, t - r), (-w, b + r))])
	m.loft(node, name, np.array(rows), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.front", rows[0], finish, rows[3][0])
	m.cap(node, f"{name}.rear", rows[-1], finish, rows[-3][0])


def rail(m, node, side, y, first, last, floor, tilt=RAIL["tilt"]):
	# A short range missile's launcher: its body, the guide its hangers run in, the umbilical and the bolts on its flank
	low = lambda s: floor + tilt * (s - first)
	front = lambda s: np.interp(s - first, [0, 38, 88, 148, 208, 268, 338], [8, 33, 59, 85, 104, 118, 125])
	top = lambda s: low(s) + (front(s) if s < first + 338 else 125 + 13 * np.clip((s - first - 990) / 900, 0, 1))
	body(m, node, f"{node}.body", side * y, first, last, top, low, RAIL["wide"])
	for k in (-1, 1):   # the guide's two lips and the dark slot between
		p = np.array([[[s, side * y + k * a, low(s) + z] for a, z in ((8, 2), (8, -20), (34, -20), (34, 2))] for s in (first + 190, last - 10)])
		m.loft(node, f"{node}.guide.{k}", p, "bronze", closed=True, smooth=False)
		for e in (0, 1):
			m.cap(node, f"{node}.guide.{k}.{e}", p[e], "bronze", p[1 - e][0])
	slot = np.array([[[s, side * y - 9, low(s) - 1], [s, side * y + 9, low(s) - 1]] for s in (first + 190, last - 40)])
	m.loft(node, f"{node}.slot", slot, "dark", facing=(0, 0, -1))
	m.box(node, f"{node}.snubber", (first + 250, side * y, low(first + 250) - 12), (52, 44, 15), "dark", bevel=5)
	m.tube(node, f"{node}.umbilical", [(first + 330, side * (y + 62), low(first + 330) + 38), (first + 300, side * (y + 74), low(first + 300) + 20), (first + 285, side * (y + 62), low(first + 285) - 14), (first + 262, side * (y + 40), low(first + 262) - 26)], 5, "cable", columns=8)
	for flank in (-1, 1):
		for k, (s, z) in enumerate(((800, 46), (866, 48), (938, 58), (990, 66), (988, 44))):
			at = np.array([first + s, side * y + flank * RAIL["wide"], low(first + s) + z])
			m.tube(node, f"{node}.bolt.{flank}.{k}", [at, at + [0, flank * 2.5, 0]], 7, "dark", columns=10, copy=0 if flank < 0 else 1)
		# the raised strip along its upper edge behind, its front rounded
		low_, high = lambda s: low(s) + 100, lambda s: top(s) - 5
		foot = [np.array([s, side * y + flank * RAIL["wide"], low_(s) if k < 3 or k == 8 else high(s) if k > 3 else (low_(s) + high(s)) / 2]) for k, s in enumerate([first + 1012, first + 998, first + 991, first + 988, first + 991, first + 998, first + 1012, last - 90, last - 90])]
		foot[2][2] += 8
		foot[1][2] += 3
		foot[4][2] -= 8
		foot[5][2] -= 3
		rows = np.array([[p + [0, flank * d, 0] for p in foot] for d in (-4, 5)])
		m.loft(node, f"{node}.strip.{flank}", rows, "paint", closed=True, smooth=False)
		m.cap(node, f"{node}.strip.{flank}.face", rows[-1], "paint", (first + 1400, side * y, float(low(first + 1400)) + 90))
	m.box(node, f"{node}.stop", (last + 26, side * y, low(last) - 2), (36, 36, 26), "dark", bevel=8)
	return low, top


def outer(m, side, word, wing):
	number = 1 if side > 0 else 2
	home = m.joint(f"flex_station_{number}", (10800, side * RAIL["y"], -900), f"wing_outer_{word}", "bend")
	node = m.joint(f"rail_{number}", (10800, side * RAIL["y"], -900), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	y, first, last = RAIL["y"], 9612.0, 11810.0
	low, top = rail(m, node, side, y, first, last, -1260.0)
	under = lambda s, v: wing.under(s, v) + 16
	foot = lambda s, v: float(top(min(s, last))) - 6 if s < last + 20 else float(low(s)) + 128
	mid = lambda t: (lambda s, v: (1 - t) * foot(s, v) + t * wing.under(s, v))
	plate(m, node, f"pylon.outer.{number}", [(foot, 10415, 12190, 47, 330, 34, side * y), (mid(0.18), 10540, 12190, 46, 320, 34, side * y), (mid(0.55), 10775, 12190, 44, 280, 34, side * y), (mid(0.7), 10818, 12190, 45, 250, 34, side * y), (mid(0.85), 10828, 12190, 48, 235, 34, side * y), (under, 10832, 12190, 50, 230, 34, side * y)], "paint")
	rear = np.array([[12190.5, side * y + a, z] for a, z in ((-33, wing.under(12190, y) + 10), (33, wing.under(12190, y) + 10), (33, foot(12190, y)), (-33, foot(12190, y)))])
	m.loft(node, f"pylon.outer.back.{number}", np.array([rear[:2], rear[[3, 2]]]), "paint", facing=(1, 0, 0), smooth=False)
	for flank in (-1, 1):   # the long plate over its fastenings to the wing, its bolts
		face = lambda s: side * y + flank * 47
		line = [(11225, -4), (11270, -44), (11350, -72), (11470, -84), (11600, -72), (11690, -40), (11730, -4)]
		foot_ = [np.array([s, face(s), wing.under(s, y) + z]) for s, z in line] + [np.array([11480.0, face(11480), wing.under(11480, y) + 3])]
		fittings.mound(m, node, f"pylon.outer.plate.{number}.{flank}", foot_, (0, flank, 0), 17, "paint", 36, sharp=0.5, sunk=8.0)
		out, _ = flank_of(m, node, (f"pylon.outer.{number}.", f"pylon.outer.plate.{number}.{flank}."), flank)
		for k, (s, z) in enumerate(((11262, -22), (11312, -22), (11372, -52), (11460, -52), (11528, -16), (11664, -14), (11710, -40))):
			at = out(s, wing.under(s, y) + z)
			m.tube(node, f"pylon.outer.bolt.{number}.{flank}.{k}", [at - [0, flank * 2, 0], at + [0, flank * 3, 0]], 8, "steel", columns=10)
	# the chaff dispenser behind the launcher, a little above it, its rear frame open on the cells
	level = lambda s: float(low(s)) + 89
	c = side * (y + 6)
	rows = []
	for s, w, h in ((last - 6, 66, 53), (12332, 67, 54), (12340, 63, 50), (12404, 63, 50)):
		k = 7
		rows.append([[s, c + a, level(s) + b] for a, b in ((-w, -h + k), (-w + k, -h), (w - k, -h), (w, -h + k), (w, h - k), (w - k, h), (-w + k, h), (-w, h - k))])
	m.loft(node, f"chaff.{number}", np.array(rows), "paint", closed=True, smooth=False)
	m.cap(node, f"chaff.{number}.front", rows[0], "paint", (12100, c, level(12100)))
	lip = lambda s, w, h: np.array([[s, c + a * w, level(12404) + b * h] for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
	frame, core = [lip(12404, 63, 50), lip(12418, 63, 50), lip(12418, 55, 42), lip(12396, 55, 42)], (12407, c, level(12404))
	for k, way in enumerate(({"inside": core}, {"facing": (1, 0, 0)}, {"inside": core, "inward": True})):     # its outer side, its rim and its inner side
		m.loft(node, f"chaff.{number}.frame.{k}", np.array(frame[k : k + 2]), "steel", closed=True, smooth=False, **way)
	m.cap(node, f"chaff.{number}.back", lip(12398, 56, 43), "gap", (12000, c, level(12000)))
	for i in range(3):
		for j in range(4):
			p = np.array([[12399.5, c - 53 + j * 26.6 + a, level(12404) - 40 + i * 27 + b] for a, b in ((2, 2), (24.6, 2), (24.6, 25), (2, 25))])
			m.cap(node, f"chaff.{number}.cell.{i}.{j}", p, "dark", (12000, c, level(12000)))
	m.box(node, f"chaff.{number}.seam", (12282, c, level(12282)), (3, 67.6, 54.6), "gap", bevel=7)
	for k, h in enumerate((27, -27)):   # the two small scoops on its outer side
		at = np.array([11905.0, side * (y + 73), level(11905) + h])
		foot_ = [at + [a, 0, b] for a, b in ((-52, 0), (-20, 10), (18, 13), (24, 0), (18, -13), (-20, -10))]
		fittings.mound(m, node, f"chaff.{number}.scoop.{k}", foot_, (0, side, 0), 15, "gap", 18, sharp=0.6, sunk=3.0)
	fittings.mound(m, node, f"chaff.{number}.cover", [np.array([12275 + a, side * (y - 8) + b, level(12275) + 52]) for a, b in ((-80, -20), (-55, -46), (60, -46), (84, -30), (84, 30), (60, 46), (-55, 46), (-80, 20))], (0, 0, 1.0), 34, "rubber", 20, sharp=0.6, sunk=4.0)


def next_(m, side, word, wing):
	number = 3 if side > 0 else 4
	home = m.joint(f"flex_station_{number}", (10000, side * 3900, -850), f"wing_outer_{word}", "bend")
	node = m.joint(f"pylon_{number}", (10000, side * 3900, -850), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	y, floor = side * 3900.0, lambda s, v: -1165 + 0.01 * (s - 9300)
	under = lambda s, v: wing.under(s, v) + 16
	at_ = lambda z: (lambda s, v: z + 0.01 * (s - 9300) * np.clip((-880 - z) / 280, 0, 1))
	line = [(-1165, 9304, 11150, 60), (-1156, 9299, 11180, 66), (-1130, 9305, 11300, 66), (-1095, 9325, 11450, 66), (-1065, 9370, 11580, 66), (-1045, 9430, 11680, 65), (-1015, 9540, 11810, 64), (-1000, 9592, 11870, 63), (-975, 9632, 11950, 62), (-955, 9660, 11985, 61), (-930, 9680, 12010, 60), (-905, 9692, 12025, 60)]
	rings = plate(m, node, f"pylon.next.{number}", [*((at_(z), a, b, w, 250, 30, y) for z, a, b, w in line), (under, 9700, 12040, 62, 250, 30, y)], "paint", 36)
	half = len(rings[-1]) // 2     # closed above, where its nose stands ahead of the wing's edge
	m.loft(node, f"pylon.next.top.{number}", np.array([[rings[-1][half - k], rings[-1][half + k]] for k in range(half + 1)]), "paint", facing=(0, 0, 1))
	m.cap(node, f"pylon.next.floor.{number}", np.array([[s, y + a, floor(s, y) + 0.5] for s, a in ((9304, 0), (9340, 30), (9420, 52), (9554, 60), (10500, 60), (11150, 30), (11150, -30), (10500, -60), (9554, -60), (9420, -52), (9340, -30))]), "paint", (10000, y, -900))
	for flank in (-1, 1):   # its fastenings and ports, then the ejector's bays and the feet that steady a store, as on ZK430
		face = lambda s, z, lift=0.0: np.array([s, y + flank * (66 + lift), z])
		for k, (s, z, r) in enumerate(((9745, -1068, 12), (9700, -1020, 5), (9815, -1033, 9), (9862, -1110, 14), (10170, -1105, 12), (9925, -1096, 5), (10050, -1093, 5), (10012, -1112, 5), (10205, -1025, 12), (10285, -1053, 17), (10335, -957, 9), (9985, -1040, 20), (10045, -1045, 18))):
			m.tube(node, f"pylon.next.port.{number}.{flank}.{k}", [face(s, z, -6), face(s, z, 3 if k < 11 else 15)], [r, r * (0.9 if k < 11 else 0.6)], "dark" if k < 11 else "steel", columns=16)
		for k, (a, b) in enumerate(((9702, 9792), (9866, 10154), (10214, 10300))):
			m.box(node, f"pylon.next.slot.{number}.{flank}.{k}", ((a + b) / 2, y + flank * 60, floor((a + b) / 2, y) + 15), ((b - a) / 2, 8.5, 16.5), "dark", bevel=4)
		for s, way in ((9752, 1), (10262, -1)):
			top_ = np.array([s, y + flank * 60, floor(s, y) + 14])
			tip = np.array([s + way * 34, y + flank * 88, floor(s, y) - 32])
			m.tube(node, f"pylon.next.foot.{number}.{flank}.{s}", [top_, (top_ + tip) / 2 + [0, flank * 6, 0], tip], [17, 13, 8], "gap", columns=10)
	# the launcher a short range missile takes there
	node = m.joint(f"rail_{number}", (10000, y, -1165), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	first = 9080.0
	rail(m, node, side, 3900.0, first, 11300.0, -1165 + 0.01 * (first - 9300) - 131, 0.018)


def tank(m, side, word, wing):
	number = 5 if side > 0 else 6
	y = side * TANK["y"]
	home = m.joint(f"flex_station_{number}", (9400, y, -850), None, "bend")
	node = m.joint(f"pylon_{number}", (9400, y, -850), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	r = lambda s: float(np.interp(s, *np.array(TANK["radius"], float).T))
	middle = lambda s: float(np.interp(s, *np.array(TANK["middle"], float).T))
	crown = lambda s, v: middle(s) + np.sqrt(max(r(s) ** 2 - (v - y) ** 2, 0))
	low = lambda s, v: crown(s, v) + 3
	under = lambda s, v: wing.under(s, v) + 16
	mid = lambda t: (lambda s, v: (1 - t) * low(s, v) + t * wing.under(s, v))
	front = A.curved([[0, 8205], [0.2, 8214], [0.4, 8246], [0.6, 8322], [0.75, 8424], [0.88, 8548], [1, 8650]])
	rear = A.curved([[0, 10660], [0.6, 10664], [0.8, 10680], [1, 10730]])
	rings = plate(m, node, f"pylon.tank.{number}", [*((mid(t) if t < 1 else under, float(front(t)), float(rear(t)), 88 + 8 * max(t - 0.8, 0) / 0.2, 330, 60, y) for t in np.linspace(0, 1, 15))], "paint")
	half = len(rings[0]) // 2
	m.loft(node, f"pylon.tank.floor.{number}", np.array([[rings[0][half - k], rings[0][half + k]] for k in range(half + 1)]), "paint", facing=(0, 0, -1))
	for flank in (-1, 1):     # laid on the pylon's side, which draws in toward its rear edge
		out, way = flank_of(m, node, (f"pylon.tank.{number}.",), flank)
		for k, (s, t, long, tall) in enumerate(((9560, 0.62, 72, 5), (10560, 0.5, 26, 5), (9180, 0.86, 6, 14))):
			z = mid(t)(s, y)
			m.box(node, f"pylon.tank.mark.{number}.{flank}.{k}", out(s, z), (long, 1.5, tall), "dark", axes=[way(s, z), np.cross([0, 0, 1], way(s, z)), (0, 0, 1)])
		z = mid(0.36)(10010, y)
		m.box(node, f"pylon.tank.pin.{number}.{flank}", out(10010, z) + [0, flank * 2, 0], (52, 5, 13), "red", axes=[way(10010, z), np.cross([0, 0, 1], way(10010, z)), (0, 0, 1)], bevel=3)
	node = m.joint(f"tank_{number}", (9150, y, -1382), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	fuel(m, node, y, r, middle, (0.0, 107.0, -107.0))


def fuel(m, node, y, r, middle, clocks):
	# The 1,000 litre tank: a long body flattened off behind, a bright metal tip, three fins
	line = np.array(TANK["radius"], float)
	s = np.unique(np.concatenate([line[:, 0], np.linspace(6700, 11690, 60)]))
	fair = fittings.smooth(line, 200, closed=False)
	radius = lambda v: float(np.interp(v, fair[:, 0], fair[:, 1]))
	a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	ring = lambda v, grow=0.0: np.column_stack([np.full(48, v), y + (radius(v) + grow) * np.sin(a), middle(v) + (radius(v) + grow) * np.cos(a)])
	nose, rest = s[(s >= 6618) & (s <= 6835)], s[s >= 6835]
	m.loft(node, f"{node}.tip", np.array([ring(v) for v in nose]), "steel", closed=True)
	m.cap(node, f"{node}.tip.end", ring(nose[0]), "steel", (7000, y, middle(7000)), smooth=True, middle=(6614, y, middle(6614)))
	m.loft(node, f"{node}.body", np.array([ring(v) for v in rest]), "paint", closed=True)
	m.cap(node, f"{node}.end", ring(11690), "paint", (11000, y, middle(11000)))
	for k, clock in enumerate(clocks):
		c = np.radians(clock)
		way, across = np.array([0, np.sin(c), np.cos(c)]), np.array([0, np.cos(c), -np.sin(c)])
		tall = 205.0 if clock == 0 else 265.0
		at = lambda v, h: np.array([v, y, middle(v)]) + way * (radius(v) + h)
		fittings.fin(m, node, f"{node}.fin.{k}", [at(11110, -12), at(11692, -12), at(11700, tall), at(11360, tall)], across, 26, "paint", 0.6)
		if clock == 0:   # the pad on the upper fin's tip, close under the wing
			m.box(node, f"{node}.fin.pad", at(11560, tall + 8), (120, 9, 12), "dark", bevel=3)


def fit(m):
	for side, word in SIDES:
		wing = fittings.Wing(side)
		outer(m, side, word, wing)
		next_(m, side, word, wing)
		tank(m, side, word, wing)
