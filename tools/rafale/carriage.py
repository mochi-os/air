# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What carries the Rafale's stores, and its fuel tanks: the inner wing pylons
# with the 2,000 litre tanks, the middle ones with a missile's launcher, the
# belly's with the slim 1,250 litre tank. Each is a node of its own that the
# loadout shows. Side views from ex-IN8468424, ex-FR118IS and ex-FR118GLc, from
# below ex-FR30SJ and ex-IN8468347, from ahead ex-INamb1 and ex-FR640, the
# attachments from rfan-img-0333, rfan-img-0334 and wm-mica-rf. Millimetres in
# the working frame. Guessed: both ends of the middle pylon's launcher behind
# 10500, where the belly pylon ends, and the fitting behind the big tank.
import numpy as np

import airframe as A
import fittings
import mesh
import stations

SIDES = ((1, "right"), (-1, "left"))
SHOW = [[0.0, 0.0], [1.0, 1.0]]
INNER, MIDDLE = 2046.0, 3150.0
LUGS = {"inner": (8811.0, 9334.0), "centre": (7790.0, 8313.0)}     # the ejector's two hooks along each

# the tanks: radius and height of the middle at stations; the ends round off
BIG = {"ends": (5857.0, 12118.0), "radius": [[5872, 42], [5932, 97], [5999, 145], [6129, 206], [6308, 267], [6500, 321], [6702, 358], [6952, 388], [7238, 400], [7489, 397], [7757, 383], [8000, 369], [8300, 355], [8600, 346], [9100, 340], [9537, 338], [10145, 338], [10503, 337], [10700, 328], [10879, 309], [11147, 279], [11505, 246], [11863, 209], [11934, 197], [12024, 160], [12095, 86]],
	"middle": [[5857, -682], [6500, -684], [7238, -685], [7757, -675], [8300, -671], [9537, -668], [10503, -667], [10700, -657], [10879, -636], [11147, -604], [11505, -571], [11863, -536], [12118, -528]]}
SLIM = {"ends": (4945.0, 10560.0), "radius": [[4952, 11], [5000, 32], [5200, 78], [5500, 158], [5800, 220], [6000, 254], [6300, 288], [6600, 314], [6900, 327], [7300, 331], [7900, 332], [8500, 331], [9000, 329], [9250, 319], [9500, 288], [9800, 246], [10000, 214], [10200, 171], [10400, 116], [10500, 70]],
	"middle": [[4945, -1030], [6000, -1028], [7300, -1026], [8800, -1026], [9250, -1018], [9500, -1006], [9800, -978], [10000, -960], [10200, -950], [10560, -944]]}

FLOORS = {
	"inner": [[7600, -276], [7897, -290], [8200, -305], [8600, -320], [9500, -322], [10200, -312], [10900, -296], [11130, -284], [11300, -244], [11480, -176], [11640, -112], [11745, -88]],
	"centre": [[6700, -688], [6800, -690], [10040, -690], [10160, -680], [10300, -652], [10330, -640]],
}


def floor(name):
	# How low a pylon's floor stands anywhere along it
	return A.curved(FLOORS[name])


def shaped(tank):
	# A tank's radius and middle anywhere along it: fair in the square root of the way from its ends, so they round off
	first, last = tank["ends"]
	table = np.array(tank["radius"], float)
	split = table[len(table) // 2, 0]
	fore, aft = table[table[:, 0] <= split], table[table[:, 0] >= split][::-1]
	near = A.curved(np.vstack([[0, 0], np.column_stack([np.sqrt(fore[:, 0] - first), fore[:, 1]])]))
	far = A.curved(np.vstack([[0, 0], np.column_stack([np.sqrt(last - aft[:, 0]), aft[:, 1]])]))
	middle = A.curved(tank["middle"])
	return (lambda s: np.where(np.asarray(s, float) <= split, near(np.sqrt(np.maximum(np.asarray(s, float) - first, 0))), far(np.sqrt(np.maximum(last - np.asarray(s, float), 0))))), middle


def drop(m, node, tank, y, home, name, copy=0):
	# A tank's skin; the second of a pair wears the first one's paint
	radius, middle = shaped(tank)
	first, last = tank["ends"]
	node = m.joint(node, ((first + last) / 2, y, float(middle((first + last) / 2))), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	ends = np.array([1.0, 4, 10, 20, 36, 60, 95, 140, 200, 280, 380, 500, 640])
	s = np.concatenate([first + ends, np.linspace(first + 800, last - 800, 44), last - ends[::-1]])
	a = np.linspace(0, 2 * np.pi, 64, endpoint=False)
	rows = np.stack([np.column_stack([np.full(64, v), y + float(radius(v)) * np.sin(a), float(middle(v)) + float(radius(v)) * np.cos(a)]) for v in s])
	m.loft(node, f"{name}.body", rows, "paint", closed=True, copy=copy)
	for k, end in ((0, first), (-1, last)):
		m.cap(node, f"{name}.end.{k}", rows[k], "paint", rows[len(rows) // 2].mean(0), smooth=True, copy=copy, middle=(end, y, float(middle(end))))
	return node, radius, middle


def blade(m, node, name, y, front, rear, floor, top, half, nose, tail, back, finish="paint", levels=9):
	# A pylon: flat sides between a floor and what it hangs from, a pointed front edge and a narrowed rear one.
	# front(t), rear(t): its ends from the floor (0) to the top (1); floor(s), top(s, y): its heights
	k = np.concatenate([1 - np.cos(np.linspace(0, np.pi / 2, 12)), [1.0]])
	rows = []
	for t in np.linspace(0, 1, levels):
		a, b = float(front(t)), float(rear(t))
		s = np.concatenate([a + nose * k[:-1], np.linspace(a + nose, b - tail, 26), np.linspace(b - tail, b, 7)[1:]])
		wide = np.where(s < a + nose, half * np.maximum(1 - (1 - np.clip((s - a) / nose, 0, 1)) ** 2, 0) ** 0.8, np.interp(s, [b - tail, b], [half, back]))
		at = lambda v, w: [v, y + w, (1 - t) * float(floor(v)) + t * float(top(v, y + w))]
		rows.append([at(v, w) for v, w in zip(s[::-1], wide[::-1])] + [at(v, -w) for v, w in zip(s[1:], wide[1:])])
	rows = np.array(rows)
	m.loft(node, name, rows, finish, closed=True, inside=rows.reshape(-1, 3).mean(0))
	n = rows.shape[1] // 2
	flat = rows[0]
	strip = np.array([[flat[i], flat[-i]] for i in range(0, n + 1) if i]).astype(float)     # the floor, across it
	m.loft(node, f"{name}.floor", strip, "primer", facing=(0, 0, -1), smooth=False)
	return rows


def hooks(m, node, y, floor, lugs, half):
	# What shows on a bare pylon's floor: the ejector's two bays with their hooks, the feet beside them, the ports behind (ex-FR30SJ)
	at = lambda s, w, up: np.array([s, y + w, float(floor(s)) + up])
	for n, lug in enumerate(lugs):
		ring = [at(lug + a, b, -1.5) for a, b in ((-92, -26), (-84, -34), (84, -34), (92, -26), (92, 26), (84, 34), (-84, 34), (-92, 26))]
		m.cap(node, f"{node}.bay.{n}", np.array(ring), "dark", at(lug, 0, 60))
		m.box(node, f"{node}.hook.{n}", at(lug, 0, -5), (22, 12, 5), "steel", bevel=3)
		m.box(node, f"{node}.beam.{n}", at(lug, 0, -3), (9, 33, 3), "steel")
		m.tube(node, f"{node}.foot.{n}", [at(lug + (58 if n else -58), 0, 6), at(lug + (58 if n else -58), 0, -9)], [17, 14], "stain", columns=16)
	for k, (s, r) in enumerate(((lugs[1] + 390, 17), (lugs[1] + 520, 13), (lugs[1] + 1330, 9))):
		ring = [at(s + r * np.cos(a), r * np.sin(a), -1.5) for a in np.linspace(0, 2 * np.pi, 16, endpoint=False)]
		m.cap(node, f"{node}.port.{k}", np.array(ring), "dark", at(s, 0, 60))


def ejector(m, node, y, floor, lugs, half):
	# The ejector's fittings on a pylon's sides: the curved arms that steady a store, their clamps, the bolts and ports over them (rfan-img-0333)
	for flank in (-1, 1):
		face = lambda s, up, out=0.0: np.array([s, y + flank * (half + out), float(floor(s)) + up])
		for n, lug in enumerate(lugs):
			rows = []
			for d in np.linspace(-1, 1, 15):
				rise = 34 * (1 - abs(d) ** 2.6) + 3
				w = 26 * (1 - abs(d) ** 3) + 3
				rows.append([face(lug + 114 * d, q, o) for q, o in ((1, -4), (1, w), (rise * 0.55, w), (rise, w * 0.45), (rise, -4))])
			rows = np.array(rows)
			m.loft(node, f"{node}.arm.{flank}.{n}", rows, "stain", closed=True, inside=rows.reshape(-1, 3).mean(0))
			for e in (0, -1):
				m.cap(node, f"{node}.arm.{flank}.{n}.{e}", rows[e], "stain", rows[7].mean(0))
			q = [(-28, 40), (28, 40), (30, 8), (20, -13), (-20, -13), (-30, 8)]
			clamp = np.array([[face(lug + a, b, o) for a, b in q] for o in (-2, 34)])
			m.loft(node, f"{node}.clamp.{flank}.{n}", clamp, "stain", closed=True, smooth=False)
			m.cap(node, f"{node}.clamp.{flank}.{n}.face", clamp[1], "stain", clamp[0].mean(0))
		a, b = lugs
		for k, (s, up, r, wear) in enumerate(((a - 55, 62, 17, "brass"), (a + 35, 62, 17, "brass"), (b - 29, 62, 17, "brass"), (b + 62, 62, 17, "brass"), (a + 103, 47, 13, "brass"), (b - 99, 47, 13, "brass"), (a + 142, 66, 8, "dark"), (a + 305, 56, 8, "dark"), (a + 382, 66, 8, "dark"), (a + 253, 90, 9, "steel"), (a + 216, 20, 7, "brass"), (a + 296, 20, 7, "brass"))):
			c = face(s, up)
			m.tube(node, f"{node}.bolt.{flank}.{k}", [c - [0, flank * 3, 0], c + [0, flank * (3.5 if wear != "dark" else 0.8), 0]], [r, r * 0.92], wear, columns=20)
			if r > 12:
				m.tube(node, f"{node}.bolt.{flank}.{k}.slot", [c, c + [0, flank * 5.5, 0]], [r * 0.42, r * 0.36], "steel", columns=6)
		t = [face(a + 263 + d, up, 1.2) for d, up in ((-24, 70), (24, 70), (3, 19), (-3, 19))]
		m.cap(node, f"{node}.lock.{flank}", np.array(t), "verdant", np.mean(t, 0) - [0, flank * 50, 0])


def shoe(m, node, y, s, low, top):
	# The fitting behind a tank's crown that its tail hangs by: a plate, an upright with a raked front, its bolts and strap (rfan-img-0334)
	base = low(s)
	m.box(node, f"{node}.shoe.base", (s, y, base + 5), (72, 34, 9), "stain", bevel=4)
	line = np.array([[s - 104, base], [s + 52, base], [s + 52, base + (top - base) * 0.62], [s + 40, top], [s - 34, top], [s - 60, base + (top - base) * 0.55]])
	rows = np.array([[[a, y + w, z] for a, z in line] for w in (-17, 17)])
	m.loft(node, f"{node}.shoe", rows, "stain", closed=True, smooth=False)
	for k in (0, 1):
		m.cap(node, f"{node}.shoe.{k}", rows[k], "stain", rows[1 - k].mean(0))
	for flank in (-1, 1):
		for k, (a, b, r) in enumerate(((s + 34, 0.34, 9), (s - 38, 0.42, 7))):
			c = np.array([a, y + flank * 17, base + (top - base) * b])
			m.tube(node, f"{node}.shoe.bolt.{flank}.{k}", [c, c + [0, flank * 4, 0]], [r, r * 0.9], "brass", columns=16)
	m.tube(node, f"{node}.strap", [np.array([s + 60, y, top - 2]), np.array([s + 66, y, (base + top) / 2]), np.array([s + 78, y, base + 12])], [7, 9, 7], "steel", columns=10)


def fit(m):
	belly = fittings.Skin(m, ["airframe"], finishes=("paint",))
	for side, word in SIDES:
		inner(m, side, word)
		middle(m, side, word)
		rear(m, belly, side, word)
	centre(m, belly)


def rear(m, belly, side, word):
	# The two arms that hold a round off the body's lower corner, each a piston and the cradle its lug sits in
	at = stations.rear(side)
	node = m.joint(f"ejector_rear_{word}", at["mount"], None, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	up, along = at["up"], -at["forward"]
	across = np.cross(up, along)
	for k, foot in enumerate(at["arms"]):
		found, _ = belly.meet([foot + up * 20], up)
		head = found[0] + up * 25
		m.tube(node, f"{node}.piston.{k}", [foot + up * 30, foot + up * 44, head], [24, 21, 21], "steel", columns=24)
		m.tube(node, f"{node}.collar.{k}", [found[0] - up * 9, found[0] - up * 2, found[0] + up * 25], [33, 36, 36], "stain", columns=24)
		m.box(node, f"{node}.cradle.{k}", foot + up * 26 + along * 20, (72, 27, 9), "stain", axes=[along, across, up], bevel=4)
		for flank in (-1, 1):     # the pads that steady the round
			m.box(node, f"{node}.pad.{k}.{flank}", foot + up * 11 + along * 20 + across * flank * 33, (40, 7, 20), "steel", axes=[along, across, up], bevel=3)


def inner(m, side, word):
	y = side * INNER
	home = m.joint(f"flex_station_inner_{word}", (9500, y, -76), None, "bend")
	node = m.joint(f"pylon_inner_{word}", (9500, y, -76), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	below = floor("inner")
	top = lambda s, v: float(A.wing_at(s, abs(v), -1)) + 14
	blade(m, node, f"pylon.inner.{word}", y, lambda t: 7897 + (7652 - 7897) * t, lambda t: 11745, below, top, 60, 270, 300, 14)
	ejector(m, node, y, below, LUGS["inner"], 60)
	hooks(m, node, y, below, LUGS["inner"], 60)
	m.box(node, f"pylon.inner.link.{word}", (11560, y, -148), (40, 16, 12), "steel", bevel=3)
	m.tube(node, f"pylon.inner.pin.{word}", [np.array([11640, y - 22, -122]), np.array([11640, y + 22, -122])], 9, "steel", columns=12)
	node, radius, height = drop(m, f"tank_inner_{word}", BIG, y, home, "tank.big", int(side < 0))
	shoe(m, node, y, 11190, lambda s: float(height(s) + radius(s)) - 3, float(below(11190)) + 6)


def middle(m, side, word):
	y = side * MIDDLE
	home = m.joint(f"flex_station_middle_{word}", (10200, y, -96), f"wing_outer_{word}", "bend")
	node = m.joint(f"pylon_middle_{word}", (10200, y, -96), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	floor = lambda s: stations.FLOOR
	top = lambda s, v: float(A.wing_at(s, abs(v), -1)) + 14
	blade(m, node, f"pylon.middle.{word}", y, lambda t: 8925 + (9112 - 8925) * t, lambda t: 11150 + 190 * t, floor, top, 42, 230, 260, 10)
	# the launcher: a box whose front swells into a rounded hood, with the guide the missile's hangers run in below
	node = m.joint(f"launcher_middle_{word}", (9700, y, -368), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	rows = []
	for s, high, wide in ((8240, -400, 20), (8244, -384, 38), (8254, -362, 52), (8272, -336, 63), (8300, -312, 71), (8340, -296, 75), (8400, -291, 76), (8640, -291, 76), (8644, -293, 74), (8652, -293, 74), (8656, -291, 72), (9000, -291, 68), (10900, -291, 68), (11040, -300, 62), (11110, -324, 50)):
		low = -444.0 if s > 8300 else -444 + (8300 - s) * 0.32
		mid, tall = (high + low) / 2, (high - low) / 2
		r = min(26.0, tall * 0.6, wide * 0.5) if s < 8700 else 12.0
		corner = np.linspace(0, np.pi / 2, 5)
		ring = [[s, y + a * (wide - r) + r * np.cos(b), mid + c * (tall - r) + r * np.sin(b)] for a, c, turn in ((1, 1, 0), (-1, 1, np.pi / 2), (-1, -1, np.pi), (1, -1, 1.5 * np.pi)) for b in corner + turn]
		rows.append(ring)
	rows = np.array(rows)
	m.loft(node, f"launcher.{word}", rows, lambda i, j: "aerial" if i < 7 else "gap" if i in (8,) else "paint", closed=True)
	m.cap(node, f"launcher.{word}.front", rows[0], "aerial", rows[-1].mean(0), smooth=True)
	m.cap(node, f"launcher.{word}.rear", rows[-1], "paint", rows[0].mean(0))
	for k in (-1, 1):
		lip = np.array([[[s, y + k * a, -444 + z] for a, z in ((8, 4), (8, -15), (30, -15), (30, 4))] for s in (8720, 10980)])
		m.loft(node, f"launcher.guide.{word}.{k}", lip, "rail", closed=True, smooth=False)
		for e in (0, 1):
			m.cap(node, f"launcher.guide.{word}.{k}.{e}", lip[e], "rail", lip[1 - e].mean(0))
	for flank in (-1, 1):
		for k, s in enumerate((8720, 8860, 9300, 9340, 9900, 10300, 10340, 10800)):
			c = np.array([s, y + flank * (67.5 if s > 9000 else 68 + 4 * (9000 - s) / 344), -330 if k % 2 else -404])
			m.tube(node, f"launcher.bolt.{word}.{flank}.{k}", [c - [0, flank * 3, 0], c + [0, flank * 2, 0]], [7, 6], "steel", columns=12)


def centre(m, belly):
	node = m.joint("pylon_centre", (8500, 0, -520), None, "show", (0, 0, 1), "stores", SHOW, built=1.0)
	below = floor("centre")
	s = np.linspace(6700, 10700, 41)
	lines = {}
	for w in (0.0, 30.0, 60.0):
		found, _ = belly.meet(np.array([[v, w, -1500.0] for v in s]), (0, 0, 1))
		lines[w] = found[:, 2]
	top = lambda v, w: float(np.interp(abs(w), [0, 30, 60], [np.interp(v, s, lines[k]) for k in (0.0, 30.0, 60.0)])) + 14
	blade(m, node, "pylon.centre", 0.0, lambda t: 6800 + 185 * t, lambda t: 10330 - 70 * max(t - 0.45, 0) / 0.55, below, top, 60, 270, 120, 40)
	ejector(m, node, 0.0, below, LUGS["centre"], 60)
	hooks(m, node, 0.0, below, LUGS["centre"], 60)
	node, radius, height = drop(m, "tank_centre", SLIM, 0.0, None, "tank.slim")
	shoe(m, node, 0.0, 10170, lambda v: float(height(v) + radius(v)) - 3, float(below(10170)) + 6)
