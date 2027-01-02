# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What carries the Typhoon's stores under the wings and the body, and its fuel
# tank: the outermost launchers on their pylons with the chaff dispenser on each
# (stations 1 and 2), the next pylons with a launcher of the same kind (3 and
# 4), the tanks' pylons and tanks (5 and 6), the bombs' pylons inboard of them
# (7 and 8), and the targeting pod's under the belly (13). Odd to starboard.
# Each is a node of its own that the loadout shows.
# Side views from dvids8904926, from ahead dvids5411819 and dvids5411829, from
# behind mod45155903. The bombs' pylon from dvids8904926, dvids7020217 and
# mod45153867, its thickness from the edges of its floor in the second, its place
# out along the wing and its rear end from av-2 as well (references/research/
# inner-pylon-2027-01-01/). The pod's pylon from dvids7020217, dvids7636975 and
# mod45166134 (centre-pylon-2027-01-01/). Millimetres in the working frame. The
# next pylon's rear, where its launcher sits along it, and what hangs the pod
# between the middle one's feet are guessed: no solved photo shows them.
import numpy as np

import airframe as A
import fittings

SIDES = ((1, "right"), (-1, "left"))
SHOW = [[0.0, 0.0], [1.0, 1.0]]
INNER = {"y": 1670.0, "half": 80.0, "floor": [6050.0, -1157.0, 0.0305], "top": 7056.0, "tail": [440.0, 9010.0, 9050.0], "feet": [6670.0, 7185.0], "lock": 6928.0,     # its floor at a station, and how far it drops in each millimetre aft; how long its tail draws in and where it ends, at the floor and at the wing
	"front": [[-1158, 6086, 520], [-1137, 6092, 520], [-1110, 6104, 520], [-1083, 6128, 520], [-1064, 6164, 520], [-1047, 6217, 520], [-1028, 6278, 520], [-1007, 6344, 520], [-964, 6479, 510], [-910, 6656, 490], [-851, 6847, 450], [-816, 6970, 400], [-802, 7010, 380], [-780, 7036, 360], [-762, 7044, 350], [-743, 7052, 340], [-723, 7056, 330]]}     # its front edge: height, station, how far back it takes to reach its full thickness
CENTRE = {"half": 68.0, "front": [8472.0, 8815.0], "nose": [420.0, 266.0], "taper": [10400.0, 24.0], "rear": [10866.0, 10882.0], "feet": [9330.0, 9845.0], "lugs": [9388.2, 9743.8], "crown": -1467.0,     # its front edge at the floor and at the belly, how far back from there it reaches its full thickness, where it thins behind and to what, its rear edge at the corner's top and at the belly, and the pod's lugs and crown
	"floor": [[8472, -1462], [9070, -1446], [9130, -1412], [10060, -1412], [10150, -1452], [10400, -1446], [10760, -1424], [10866, -1380]]}     # raised over the release unit between its two fairings, its lower rear corner cut off
GAP = 24.0     # between a pylon's floor and the crown of the store under it (dvids8904926)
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
			tip = np.array([s + way * 34, y + flank * 86, floor(s, y) - 46])     # on a 274 mm bomb's skin
			m.tube(node, f"pylon.next.foot.{number}.{flank}.{s}", [top_, (top_ + tip) / 2 + [0, flank * 6, 0], tip], [17, 13, 8], "gap", columns=10)
	# the launcher a short range missile takes there
	node = m.joint(f"rail_{number}", (10000, y, -1165), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	first = 9080.0
	rail(m, node, side, 3900.0, first, 11300.0, -1165 + 0.01 * (first - 9300) - 131, 0.018)


def inner(m, side, word, wing):
	# The bombs' pylon: an upright plate, sharp before and round behind, its floor falling aft, standing ahead of the wing
	number = 7 if side > 0 else 8
	y, wide, top = side * INNER["y"], INNER["half"], INNER["top"]
	home = m.joint(f"flex_station_{number}", (8000, y, -850), None, "bend")
	node = m.joint(f"pylon_{number}", (8000, y, -850), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	first, low, drop = INNER["floor"]
	floor = lambda s: low - drop * (s - first)
	crest = lambda s: wing.under(s, y) + 16 * min(max((s - top) / 200, 0), 1)     # sunk into the wing behind its edge
	edge = fittings.smooth(INNER["front"], 30, closed=False)
	rows, last = [], edge[-1][0]
	long, *ends = INNER["tail"]
	for z, front, nose in edge:
		share = (z - edge[0][0]) / (last - edge[0][0])
		level = z - drop * (top - front) * (1 - share)     # where the row has come to below the wing's edge
		part = (level - floor(top)) / (last - floor(top))
		high = lambda s: np.array([level + drop * (top - v) * (1 - share) if v < top else floor(v) + part * (crest(v) - floor(v)) for v in s])
		rear = ends[0] + (ends[1] - ends[0]) * share
		s = np.concatenate([front + nose * np.linspace(0, 1, 15) ** 1.6, np.linspace(front + nose, rear - long, 14)[1:-1], rear - long * (1 - np.sin(np.linspace(0, np.pi / 2, 13)))])
		ahead, behind = np.clip((front + nose - s) / nose, 0, 1), np.clip((s - rear + long) / long, 0, 1)
		half = (wide * (1 - ahead ** 1.3) + 7 * ahead * np.sqrt(np.clip((s - front) / 12, 0, 1))) * np.sqrt(1 - behind ** 2)
		rows.append(np.stack([s, half, high(s)], -1))
	rows = np.array(rows)
	place = lambda r, way: np.stack([r[..., 0], y + way * r[..., 1], r[..., 2]], -1)
	m.loft(node, f"pylon.inner.{number}", np.concatenate([place(rows, 1)[:, ::-1], place(rows, -1)[:, 1:-1]], 1), "paint", closed=True)
	for end, up in (("floor", -1), ("top", 1)):
		r = rows[0 if up < 0 else -1]
		m.loft(node, f"pylon.inner.{end}.{number}", np.stack([place(r, 1), place(r, -1)], 1), "paint", facing=(0, 0, up))
	wall = lambda s, z: np.interp(z, *np.array([[np.interp(s, r[:, 0], r[:, 2]), np.interp(s, r[:, 0], r[:, 1])] for r in rows]).T)     # how far its skin stands off its middle there, its nose drawing in
	for flank in (-1, 1):
		name = f"{number}.{flank}"
		out, face = np.array([0, flank, 0.0]), lambda s, z, lift=0.0: np.array([s, y + flank * (wall(s, z) + lift), z])
		turn = lambda s: INNER["lock"] + flank * (s - INNER["lock"])     # the release unit is one part, alike in both pylons: its port side is its starboard one turned about, not mirrored
		for k, (bolts, ends_) in enumerate(((((6625, -1075), (6728, -1063)), (6552, 6774)), (((7159, -1075), (7263, -1094)), (7087, 7306)))):     # the covers over what swings its feet, two bolts in each
			a, b = np.array(bolts, float)
			along = np.array([b[0] - a[0], b[1] - a[1]]) / np.linalg.norm(b - a)
			middle, reach = np.array([(ends_[0] + ends_[1]) / 2, (a[1] + b[1]) / 2]), (ends_[1] - ends_[0]) / 2
			at = lambda p, q, lift=0.0: face(middle[0] + along[0] * p * reach - along[1] * q * 41, middle[1] + along[1] * p * reach + along[0] * q * 41, lift)
			fittings.mound(m, node, f"pylon.inner.cover.{name}.{k}", [at(p, q) for p, q in ((-1, 0), (-0.93, 0.5), (-0.66, 0.92), (-0.3, 1), (0.3, 1), (0.66, 0.92), (0.93, 0.5), (1, 0), (0.93, -0.5), (0.66, -0.92), (0.3, -1), (-0.3, -1), (-0.66, -0.92), (-0.93, -0.5))], out, 17, "paint", 32, sharp=0.38)
			for j, p in enumerate((a, b)):
				m.tube(node, f"pylon.inner.bolt.{name}.{k}.{j}", [face(*p, 9), face(*p, 20), face(*p, 22), face(*p, 22.5), face(*p, 20)], [21, 21, 18, 12, 9], "steel", columns=20)
		for k, (s, z, r) in enumerate(((6517, -1035, 15), (6717, -1019, 14), (7137, -1031, 14), (7314, -1058, 15), (turn(6886), -1118, 7), (6929, -1138, 7), (turn(7012), -1122, 7), (8567, -897, 12), (7364, -790, 7))):
			m.tube(node, f"pylon.inner.port.{name}.{k}", [face(s, z, -6), face(s, z, 1.5)], [r, r * 0.95], "dark", columns=18)
			if k in (1, 2):
				m.tube(node, f"pylon.inner.screw.{name}.{k}", [face(s, z, 0), face(s, z, 3.5), face(s, z, 3.6)], [r * 0.95, r * 0.9, r * 0.5], "steel", columns=18)
		window = [face(turn(INNER["lock"] + a), z) for a, z in ((-60, -1087), (-66, -1068), (-60, -1049), (-44, -1040), (-6, -1039), (10, -1034), (16, -1022), (26, -1014), (42, -1013), (54, -1020), (60, -1036), (64, -1068), (58, -1088), (44, -1099), (-42, -1099))]
		fittings.patch(m, node, f"pylon.inner.window.{name}", window, out, "dark", 1.0)
		for k, a in enumerate((-36, 36)):     # the two drums that lock it, in their window, each with its stem
			m.tube(node, f"pylon.inner.lock.{name}.{k}", [face(INNER["lock"] + a, -1068, v) for v in (-4, 5, 7, 6.5, 6.5, 30, 30.5)], [25, 25, 23, 22, 9, 8, 4], "steel", columns=24)
		for k, (a, b, high) in enumerate(((6497, 6531, 23), (6633, 6708, 39), (6788, 7066, 36), (7146, 7223, 39), (7327, 7362, 23))):
			m.box(node, f"pylon.inner.slot.{name}.{k}", ((a + b) / 2, y + flank * (wall((a + b) / 2, floor((a + b) / 2)) - 6), floor((a + b) / 2) + high / 2 - 1), ((b - a) / 2, 7.5, high / 2), "dark", bevel=5)
		for k, (s, r, tone) in enumerate(((6812, 10, "gap"), (6850, 13, "steel"), (6902, 9, "bronze"), (6960, 12, "gap"), (7010, 14, "steel"), (7045, 8, "gap"))):     # what shows of the release unit in its long slot
			m.tube(node, f"pylon.inner.works.{name}.{k}", [(s - 16, y + flank * (wide - 1), floor(s) + 16), (s + 16, y + flank * (wide - 1), floor(s) + 15)], [r, r * 0.9], tone, columns=12)
		for k, s in enumerate(INNER["feet"]):     # its feet swing out of their slots, down and aft onto the store
			ring = lambda s, v, z, a, b, lean: np.array([(s + p * a, y + flank * (v + q * b * lean), floor(s) + z + q * b) for p, q in ((-1, -0.7), (-0.8, -1), (0.8, -1), (1, -0.7), (1, 0.7), (0.8, 1), (-0.8, 1), (-1, 0.7))])
			rings = np.array([ring(s, 62, 14, 35, 20, 0.2), ring(s + 5, 80, 2, 34, 19, 0.3), ring(s + 18, 91, -22, 32, 15, 0.5), ring(s + 27, 93, -38, 30, 12, 0.6)])
			m.loft(node, f"pylon.inner.foot.{name}.{k}", rings, "steel", closed=True)
			m.cap(node, f"pylon.inner.foot.{name}.{k}.tip", rings[-1], "gap", rings[0].mean(0))
	z = -815.0     # the plug under the wing's edge, on its outer side
	m.box(node, f"pylon.inner.plug.{number}", (7838, y + side * (wide + 3), z), (95, 7, 15), "gap", bevel=3)


def centre(m):
	# The targeting pod's pylon: an upright plate under the belly, its front edge raked back and sharp, its rear narrow and blunt
	number, half, skin = 13, CENTRE["half"], fittings.Skin(m)
	skin = skin.around(np.array([8300.0, -300, -1400]), np.array([11100.0, 300, -900]))
	line = np.array(CENTRE["floor"], float)
	floor = lambda s: np.interp(s, *line.T)
	node = m.joint(f"pylon_{number}", (9566, 0, -1210), None, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	knots = line[1:, 0]
	along = np.concatenate([line[0, 0] + (knots[0] - line[0, 0]) * np.linspace(0, 1, 18)[:-1] ** 1.6, *(np.linspace(a, b, max(2, int((b - a) / 90)))[:-1] for a, b in zip(knots, knots[1:])), knots[-1:]])
	rows = []
	for share in np.linspace(0, 1, 7):
		front, nose = (a + (b - a) * share for a, b in (CENTRE["front"], CENTRE["nose"]))
		rear = CENTRE["rear"][0] + (CENTRE["rear"][1] - CENTRE["rear"][0]) * share
		s = np.where(along < knots[0], front + (along - along[0]) * (knots[0] - front) / (knots[0] - along[0]), along)
		s = np.where(s > knots[-2], knots[-2] + (s - knots[-2]) * (rear - knots[-2]) / (knots[-1] - knots[-2]), s)
		ahead, behind = np.clip((front + nose - s) / nose, 0, 1), np.clip((s - CENTRE["taper"][0]) / (rear - CENTRE["taper"][0]), 0, 1)
		wide = half * (1 - ahead ** 1.3) + 7 * ahead * np.sqrt(np.clip((s - front) / 12, 0, 1)) - (half - CENTRE["taper"][1]) * behind ** 1.6
		crest = skin.meet(np.stack([s, wide, np.full(len(s), -1390.0)], -1), (0, 0, 1))[0][:, 2] + 14     # sunk into the belly
		low = floor(along)
		rows.append(np.stack([s, wide, low + (crest - low) * share], -1))
	rows = np.array(rows)
	if not np.isfinite(rows).all():
		raise ValueError("pylon_13: the belly is not over all of it")
	for flank, word in SIDES:
		m.loft(node, f"pylon.centre.{word}", rows * [1, flank, 1], "paint", facing=(0, flank, 0))
	for end, r, way in (("floor", rows[0], (0, 0, -1)), ("back", rows[:, -1], (1, 0, 0))):
		m.loft(node, f"pylon.centre.{end}", np.stack([r, r * [1, -1, 1]], 1), "paint", facing=way, smooth=False)
	middle = (line[2, 1], (line[2, 0] + line[3, 0]) / 2)
	for flank, word in SIDES:
		face = lambda s, z, lift=0.0: np.array([s, flank * (half + lift), z])
		for k, (s, z, r) in enumerate(((9099, -1318, 12), (9104, -1350, 12), (9102, -1402, 12), (10089, -1427, 10), (10370, -1423, 10), (9678, -1377, 6), (9641, -1394, 6))):
			m.tube(node, f"pylon.centre.port.{word}.{k}", [face(s, z, -6), face(s, z, 1.5)], [r, r * 0.95], "dark", columns=18)
		for k, s in enumerate(CENTRE["feet"]):     # its feet swing out from over the release unit, down onto the pod
			lean = np.arcsin(97 / 203.2)
			ring = lambda s, v, z, a, b, c: np.array([(s + p * a, flank * (v + q * b * np.cos(c)), z - q * b * np.sin(c)) for p, q in ((-1, -0.7), (-0.8, -1), (0.8, -1), (1, -0.7), (1, 0.7), (0.8, 1), (-0.8, 1), (-1, 0.7))])
			tip = CENTRE["crown"] - 203.2 * (1 - np.cos(lean)) + 0.5
			rings = np.array([ring(s, 46, middle[0] + 14, 36, 19, 0.0), ring(s + 4, 66, middle[0] - 8, 35, 19, lean * 0.3), ring(s + 12, 86, middle[0] - 42, 33, 17, lean * 0.75), ring(s + 18, 97, tip, 30, 14, lean)])
			m.loft(node, f"pylon.centre.foot.{word}.{k}", rings, "steel", closed=True)
			m.cap(node, f"pylon.centre.foot.{word}.{k}.tip", rings[-1], "gap", rings[0].mean(0))
	m.box(node, "pylon.centre.unit", (middle[1], 0, middle[0] - 2), (425, 44, 12), "gap", bevel=4)     # the release unit: its hooks on the pod's lugs and the two rams that push it off
	for k, s in enumerate(CENTRE["lugs"]):
		m.box(node, f"pylon.centre.hook.{k}", (s, 0, middle[0] - 20), (30, 9, 14), "steel", bevel=3)
		for j, way in enumerate((-1, 1)):
			m.box(node, f"pylon.centre.guide.{k}.{j}", (s, way * 32, middle[0] - 17), (42, 7, 12), "steel", bevel=3)
	for k, s in enumerate((9500.0, 9632.0)):
		m.tube(node, f"pylon.centre.ram.{k}", [(s, 0, middle[0]), (s, 0, CENTRE["crown"] + 14), (s, 0, CENTRE["crown"] + 13), (s, 0, CENTRE["crown"] + 1)], [15, 15, 27, 27], "steel", columns=20)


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
		inner(m, side, word, wing)
		tank(m, side, word, wing)
	centre(m)
