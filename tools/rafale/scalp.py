# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SCALP cruise missile as the jet carries it, its wings folded along its
# back, built from facts.json `layout.scalp`. The wings swing out on the `open`
# drive. The shapes stores share are the Typhoon's (../typhoon/stores.py).
#
#   blender -b --factory-startup --python-exit-code 1 -P scalp.py -- OUT.glb OUT.json [--draft] [--whole] [--cache DIR] [--images DIR]
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "typhoon"))
import chart, stores  # noqa: E402
sys.path.append(str(HERE))
import thin  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())["layout"]["scalp"]
LENGTH = 5100.0
FORE, AFT, SPLIT = FACTS["nose"]["stations"][-1], FACTS["tail"]["stations"][0], FACTS["intake"]["foot"]
BELLY, KEEL = FACTS["nose"]["low"][-1], FACTS["tail"]["low"][0]
LUGS = FACTS["lugs"]
WHITE, RED, GREEN = (0.72, 0.72, 0.70), (0.45, 0.02, 0.025), (0.02, 0.16, 0.06)
COLOURS = {"paint": (0.130, 0.136, 0.142), "plate": (0.120, 0.126, 0.132), "metal": (0.42, 0.40, 0.38), "duct": (0.02, 0.02, 0.022), "strip": (0.62, 0.63, 0.58), "strip_dark": (0.045, 0.048, 0.05)}
SURFACES = {"paint": (0.55, 0), "plate": (0.55, 0), "metal": (0.3, 0.9), "duct": (0.85, 0), "strip": (0.35, 0), "strip_dark": (0.3, 0)}
PAINTED = ("paint", "plate")
ROUND = 10     # points round each corner


def run(part, line):
	return stores.smooth(FACTS[part]["stations"], FACTS[part][line])


LINES = {(p, n): run(p, n) for p in ("nose", "tail") for n in ("top", "low", "wide")}


def line(part, name, s):
	# A line's height or width at a station: its part's own, but the back and the sides run straight from the nose's last station to the tail's first
	if name != "low" and FORE < s < AFT:
		return float(np.interp(s, [FORE, AFT], [FACTS["nose"][name][-1], FACTS["tail"][name][0]]))
	return float(LINES[part, name](s))


def rounded(corners, radii):
	# An outline through corners, each but its ends rounded on ROUND + 1 points, and points laid along each flat near its ends,
	# so the shading of a round does not run out across it
	out, last = [], np.array(corners[0], float)
	for i in range(1, len(corners)):
		b = np.array(corners[i], float)
		if i == len(corners) - 1:
			arc = [b]
		else:
			u, v = np.array(corners[i - 1], float) - b, np.array(corners[i + 1], float) - b
			lu, lv = np.linalg.norm(u), np.linalg.norm(v)
			u, v = u / lu, v / lv
			half = math.acos(np.clip(u @ v, -1, 1)) / 2
			reach = min(radii[i] / math.tan(half), lu * (0.49 if i > 1 else 0.96), lv * (0.49 if i < len(corners) - 2 else 0.96))
			r = reach * math.tan(half)
			middle = b + (u + v) / np.linalg.norm(u + v) * r / math.sin(half)
			p, q = b + u * reach - middle, b + v * reach - middle
			turn = math.pi - 2 * half
			arc = [middle + (p * math.sin((1 - t) * turn) + q * math.sin(t * turn)) / math.sin(turn) for t in np.linspace(0, 1, ROUND + 1)]
		out += [last + (arc[0] - last) * t for t in (0, 0.06, 0.5, 0.94)] + (arc[:-1] if i < len(corners) - 1 else arc)
		last = np.asarray(arc[-1])
	return np.array(out)


def ahead(s):
	# Half a section (y, z) ahead of the intake, from the middle of its back round to the middle of its belly
	top, low, wide = (line("nose", n, s) for n in ("top", "low", "wide"))
	tall, back = top - low, line("nose", "top", max(s, FORE))
	level = (back - KEEL) * (1 - FACTS["crease"]) / (back - BELLY)     # how far down the widest line lies, as behind the intake, so the sides run on into it
	foot = wide * (FACTS["back"] + (1 - FACTS["back"]) / float(level))
	return rounded([(0, top), (wide * FACTS["back"], top), (foot, low), (0, low)], [0, tall * FACTS["round"][0], tall * FACTS["round"][1], 0])


def astern(s):
	# And behind it, with the fairing under the belly, turning round toward the tail's end
	top, low, wide = (line("tail", n, s) for n in ("top", "low", "wide"))
	tall = top - low
	q = rounded([(0, top), (wide * FACTS["back"], top), (wide, low + tall * FACTS["crease"]), (FACTS["keel"] * wide, low), (0, low)], [0, tall * FACTS["round"][2], 60, 45, 0])
	k = np.clip((s - AFT) / (FACTS["tail"]["stations"][-1] - AFT), 0, 1)
	if k > 0:
		a = np.linspace(0, math.pi, 721)
		ring = np.stack([wide * np.sin(a), (top + low) / 2 + tall / 2 * np.cos(a)], -1)
		way = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
		at = way / way[-1] * math.pi
		at = np.stack([np.interp(at, a, ring[:, j]) for j in (0, 1)], -1)
		share = k * k * (3 - 2 * k)
		q = q * (1 - share) + at * share
	sunk = FACTS["bed"]["depth"] * float(np.clip((s - FACTS["bed"]["run"][0]) / 40, 0, 1) * np.clip((FACTS["bed"]["run"][1] - s) / 160, 0, 1))
	q[:, 1] = np.minimum(q[:, 1], top - sunk)     # the bed the folded wings lie in
	return q


def whole(q, s):
	# Both sides of a half section, as a ring in the store's frame; s: its station, or one a point
	s = np.broadcast_to(np.asarray(s, float), len(q))
	right = np.stack([s, q[:, 0], q[:, 1]], -1)
	return np.concatenate([right, (right * [1, -1, 1])[-2:0:-1]])


def raked(q, s):
	# The stations of a section's points by the intake: its mouth leans back below the belly, easing upright behind it
	lean = FACTS["intake"]["lean"] * np.clip((s - SPLIT) / 700, 0, 1) * -1 + FACTS["intake"]["lean"]
	return s + np.maximum(0, BELLY - q[:, 1]) * lean


def body(m):
	tip = FACTS["nose"]["stations"][0]
	stations = np.unique(np.concatenate([[2, 6, 14, 28], np.linspace(45, FORE, 40), np.linspace(FORE, SPLIT, 14)]))
	m.loft("body", "skin.fore", [whole(ahead(s), s) for s in stations], "paint", closed=True, along=2, round_=2)
	m.cap("body", "skin.tip", whole(ahead(stations[0]), stations[0]), "paint", (FORE, 0, 0), smooth=True)
	m.cap("body", "skin.step", whole(ahead(SPLIT), SPLIT), "paint", (tip, 0, 0))
	stations = np.unique(np.concatenate([np.linspace(SPLIT, FACTS["bed"]["run"][0], 9), FACTS["bed"]["run"][0] + np.array([0, 13, 27, 40]), np.linspace(FACTS["bed"]["run"][0] + 40, AFT, 14), np.linspace(AFT, FACTS["bed"]["run"][1] - 160, 12), np.linspace(FACTS["bed"]["run"][1] - 160, FACTS["bed"]["run"][1], 7), np.linspace(FACTS["bed"]["run"][1], FACTS["tail"]["stations"][-1], 22)]))
	rings = []
	first = astern(SPLIT)
	at = int(np.flatnonzero((first[:-1, 1] > BELLY) & (first[1:, 1] <= BELLY) & (first[:-1, 0] > 1))[0])     # the side's own point at the belly's height, where the mouth's edge leaves the step: without it the skin's edge cuts the corner behind the lip
	share = (first[at, 1] - BELLY) / (first[at, 1] - first[at + 1, 1])
	for s in stations:
		q = astern(s)
		q = np.insert(q, at + 1, q[at] + (q[at + 1] - q[at]) * share, axis=0)
		rings.append(whole(q, raked(q, s)))
	m.loft("body", "skin.aft", rings, "paint", closed=True, along=3, round_=2)
	return rings


def intake(m):
	# The mouth under the belly: a lip round the fairing's edge, and the duct running aft from it, up into the body
	wide, tall = line("tail", "wide", SPLIT), line("tail", "top", SPLIT) - KEEL
	crease, corner = np.array([wide, KEEL + tall * FACTS["crease"]]), np.array([FACTS["keel"] * wide, KEEL])
	along = (corner - crease) / np.linalg.norm(corner - crease)

	def lower(inset):
		# The fairing's outline below the belly, drawn in by its skin's thickness, closed across its top
		on, top, low = crease + np.array([along[1], -along[0]]) * inset, BELLY + 1, KEEL + inset
		return rounded([(0, top), on + along * (top - on[1]) / along[1], on + along * (low - on[1]) / along[1], (0, low)], [0, 6 if inset else 0.4, 45 - inset, 0])
	outer, inner = lower(0), lower(9)
	middle = (outer + inner) / 2
	under = outer[:, 1] < BELLY + 0.5
	both = lambda q, s: whole(q, raked(q, s))
	lip = [both(outer, SPLIT), both(middle, SPLIT) - [4, 0, 0], both(inner, SPLIT)]
	keep = np.concatenate([under, under[-2:0:-1]])
	first = int(np.flatnonzero(keep)[0]) - ROUND - 1     # from before the inner corner's round, whose start the outer's sharp corner stands beside
	last = int(np.flatnonzero(keep)[-1]) + ROUND + 1
	m.loft("body", "lip", [r[first : last + 1] for r in lip], "paint", inside=m.place((LENGTH, 0, -300)))
	rows = [both(inner, SPLIT)]
	way = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(inner, axis=0).T))])
	way *= math.pi / way[-1]
	end = np.stack([120 * np.sin(way), -95 + 85 * np.cos(way)], -1)     # bent up into the body, so no eye ahead of the mouth sees its end
	for t in (0.12, 0.3, 0.5, 0.7, 0.87, 1):
		q = inner * (1 - t * t * (3 - 2 * t)) + end * t * t * (3 - 2 * t)
		s = SPLIT + 900 * t
		rows.append(whole(q, s + np.maximum(0, BELLY - inner[:, 1]) * FACTS["intake"]["lean"] * (1 - t)))
	m.loft("body", "duct", rows, "duct", closed=True, inward=True)
	m.cap("body", "duct.end", rows[-1], "duct", (LENGTH, 0, -95))


def nozzle(m):
	# A bare metal ring on the tail's end, and the pipe inside it
	s = FACTS["tail"]["stations"][-1]
	q = astern(s)
	middle = np.array([0, (q[0, 1] + q[-1, 1]) / 2])
	at = lambda grow, s: whole(middle + (q - middle) * grow, s)
	m.loft("body", "ring", [at(1, s), at(1.0, s + 3), at(0.985, s + 6), at(0.955, LENGTH - 4), at(0.93, LENGTH), at(0.905, LENGTH - 2)], "metal", closed=True, inside=None)
	m.loft("body", "pipe", [at(0.905, LENGTH - 2), at(0.86, LENGTH - 60), at(0.8, LENGTH - 260)], "duct", closed=True, inward=True)
	m.cap("body", "pipe.end", at(0.8, LENGTH - 260), "duct", (0, 0, 0))


def surface(m, node, name, corners, axis, half, finish="paint", tip=0.45):
	# A thin surface through its outline's corners (station, height along axis from the root): each row its leading and trailing
	# edge. corners: rows of (point on the leading edge, point on the trailing edge), in the store's frame; axis: across it
	rows = []
	for k, (lead, trail) in enumerate(corners):
		lead, trail = np.asarray(lead, float), np.asarray(trail, float)
		t = half * (1 - (1 - tip) * k / (len(corners) - 1))
		rows.append([lead + (trail - lead) * share + np.asarray(axis, float) * t * side for share, side in ((0, 0.12), (0.12, 0.62), (0.3, 1), (0.6, 0.9), (1, 0.1), (1, -0.1), (0.6, -0.9), (0.3, -1), (0.12, -0.62), (0, -0.12))])
	m.loft(node, name, rows, finish, closed=True, round_=2, smooth=True)
	m.cap(node, name + ".tip", rows[-1], finish, np.mean(rows[0], 0))
	m.cap(node, name + ".root", rows[0], finish, np.mean(rows[-1], 0))


def tail(m):
	d = FACTS["surfaces"]
	for side in (1, -1):
		word = "right" if side > 0 else "left"
		upright = [[(s, side * y, z) for s, y, z in row] for row in d["upper"]]
		surface(m, "body", f"upper.{word}", upright, (0, 1, 0), 9)
		hanging = [[(s, side * y, z) for s, y, z in row] for row in d["lower"]]
		surface(m, "body", f"lower.{word}", hanging, (0, 1, 0), 10)


def back(m):
	# The plate over the wings' roots, and its lugs
	d = FACTS["plate"]
	z = line("nose", "top", sum(LUGS) / 2)
	front, wide, end, narrow = d["front"], d["wide"], d["end"], d["narrow"]
	arc = [(front + (1 - math.sin(a)) * 170, wide * math.cos(a)) for a in np.linspace(0, math.pi, 25)]
	outline = [(end, narrow), (d["step"] + 60, narrow), (d["step"], wide)] + arc + [(d["step"], -wide), (d["step"] + 60, -narrow), (end, -narrow)]
	low = [np.array([s, y, z - 3]) for s, y in outline]
	high = [p + [0, 0, 3 + d["thick"]] for p in low]
	m.loft("body", "plate.edge", [low, high], "plate", closed=True, smooth=False)
	m.cap("body", "plate.top", high, "plate", (front + 400, 0, -500))
	z += d["thick"]
	for name, s in zip(("fore", "aft"), LUGS):     # a NATO heavy lug: a squared eye standing across the body
		eye = [(-34, -4), (-34, 40), (-30, 52), (-20, 58), (20, 58), (30, 52), (34, 40), (34, -4)]
		hole = [(-18, -4), (-18, 30), (-15, 37), (-10, 40), (10, 40), (15, 37), (18, 30), (18, -4)]
		(fore, aft), (fore_, aft_) = ([[np.array([x, y, z + h]) for y, h in line] for x in (s - 13, s + 13)] for line in (eye, hole))
		m.loft("body", f"lug.{name}", [fore, aft, aft_, fore_, fore], "metal", inside=m.place((s, 0, z + 49)), smooth=False)
		m.post("body", f"lug.{name}.seat", s, 0, [(z - 2, 52), (z + 2.5, 52), (z + 4, 50)], "metal", columns=28)


def folded(point, side):
	# Where a wing's point, as it stands swung out, lies when folded: (station, side)
	px, py = FACTS["wing"]["pivot"]
	a = -FACTS["wing"]["swing"]
	s, y = point[0] - px, point[1] - py
	return px + s * math.cos(a) - y * math.sin(a), side * (py + s * math.sin(a) + y * math.cos(a))


def wings(m):
	d, out = FACTS["wing"], {}
	for side in (1, -1):
		node = f"wing_{'right' if side > 0 else 'left'}"
		rows = []
		for y, lead, trail in d["plan"]:
			rows.append([np.array([*folded((s, y), side), d["height"]]) for s in (lead, trail)])
		surface(m, node, node, rows, (0, 0, 1), d["half"], tip=0.7)
		px, py = d["pivot"]
		at = np.array([px, side * py, d["height"]])
		out[node] = (at, np.array([0, 0, 1.0]) * side)
	return out


def strips(m):
	# The light strips laid along the nose's chines, and the dark one down the middle of its belly
	for name, (a, b, finish) in FACTS["strips"].items():
		rows = {1: [], -1: []}
		for s in np.linspace(a, b, 28):
			q = ahead(s)
			if name == "belly":
				z = q[-1, 1]
				rows[1].append([(s, y, z + lift) for y, lift in ((-13, 3), (-11, -4), (11, -4), (13, 3))])
				continue
			corner = np.argmax(q @ np.array(FACTS["chines"][name]))
			p, way = q[corner], np.array(FACTS["chines"][name], float)
			way /= np.linalg.norm(way)
			over = np.array([-way[1], way[0]])
			for side in (1, -1):
				rows[side].append([(s, side * v[0], v[1]) for v in (p + over * w + way * lift for w, lift in ((-9, -3), (-7, 3), (7, 3), (9, -3)))])
		for side, r in rows.items():
			if r:
				m.loft("body", f"strip.{name}.{side}", r, finish, closed=True, smooth=False)
				m.cap("body", f"strip.{name}.{side}.fore", r[0], finish, np.mean(r[1], 0))
				m.cap("body", f"strip.{name}.{side}.aft", r[-1], finish, np.mean(r[-2], 0))


def assemble():
	m = stores.Store(FACTS["gravity"])
	body(m)
	intake(m)
	nozzle(m)
	tail(m)
	back(m)
	strips(m)
	return m


def moving(m):
	# What turns: the wings on their pivots, and the two level tail surfaces
	out = wings(m)
	d = FACTS["surfaces"]["level"]
	for side in (1, -1):
		node = f"fin_{'right' if side > 0 else 'left'}"
		surface(m, node, node, [[(s, side * y, z) for s, y, z in row] for row in d], (0, 0, 1), 12, tip=0.3)
		s, y, z = FACTS["surfaces"]["shaft"]
		ring = lambda h, r: [np.array([s + r * math.cos(t), side * (y + h), z + r * math.sin(t)]) for t in np.arange(16) * math.pi / 8]
		m.loft(node, node + ".shaft", [ring(-24, 11), ring(4, 10), ring(12, 7)], "paint", closed=True)
		out[node] = (np.array([s, side * y, z]), np.array([0, side, 0.0]))
	return out


class Paint:
	def __init__(self, m):
		self.m = m
		z0, z1, w = KEEL - 200, 260, FACTS["nose"]["wide"][-1] + 60
		new = lambda a, b: chart.Chart(0, LENGTH, a, b, 0.8, COLOURS["paint"], SURFACES["paint"][0])
		self.sides, self.belly, self.top = {1: new(z0, z1), -1: new(z0, z1)}, new(-w, w), new(-w, w)
		yellow, black = stores.YELLOW, stores.BLACK
		for side, c in self.sides.items():
			for a, b, height, kind in FACTS["triangles"]:
				c.fill([[(a - 31, b - 20), (a + 31, b - 20), (a, b + 36)]], black, rough=0.5)
				c.fill([[(a - 27, b - 17.5), (a + 27, b - 17.5), (a, b + 31)]], yellow, rough=0.5)
				c.fill([chart.ellipse(a, b, 6)], black)
				if kind == "along":
					c.line([(a - 30, b - 46), (a + 26, b - 46)], 5, black)
					c.fill([[(a - 40, b - 46), (a - 24, b - 38), (a - 24, b - 54)]], black)
				else:
					c.line([(a, b - 34), (a, b - 84)], 4, black)
					c.fill([[(a, b - 100), (a - 8, b - 82), (a + 8, b - 82)]], black)
			for a, b in FACTS["labels"]:
				c.fill([chart.box(a - 27, a + 27, b - 11, b + 11)], WHITE, rough=0.5)
				self.words(c, "OPEN", a, b, 9, side)
			mid = np.mean([p[0] for p in FACTS["labels"]])
			c.line([(mid + 32 * math.cos(t), FACTS["labels"][0][1] + 14 + 24 * math.sin(t)) for t in np.linspace(0.3, math.pi - 0.3, 15)], 3, black)
			for k in (-20, 0, 20):
				c.fill([chart.ellipse(mid + k, FACTS["labels"][0][1] + 2, 4.5)], black)
			for a, b, r in FACTS["rings"]:
				c.line(chart.ellipse(a, b, r), 4, black, 0.9, closed=True)
				c.fill([chart.ellipse(a, b, 4)], black)
			a, b, r = FACTS["cross"]
			c.fill([chart.ellipse(a, b, r)], WHITE, rough=0.5)
			c.line([(a - r * 0.45, b), (a + r * 0.45, b)], 9, RED)
			c.line([(a, b - r * 0.45), (a, b + r * 0.45)], 9, RED)
			for a in FACTS["rivets"]["stations"]:
				c.fill([chart.ellipse(a, FACTS["rivets"]["height"], 8.5)], (0.03, 0.03, 0.032), rough=0.7)
				c.line(chart.ellipse(a, FACTS["rivets"]["height"], 10), 1.4, (0.2, 0.2, 0.21), 0.7, closed=True)
			a, b, r = FACTS["hole"]
			c.fill([chart.ellipse(a, b, r)], (0.012, 0.012, 0.013), rough=0.8)
			for a, b in FACTS["fasteners"]:
				c.fill([chart.ellipse(a, b, 7)], (0.05, 0.05, 0.055), rough=0.6)
			a0, a1, b0, b1 = FACTS["hatch"]
			c.line(chart.box(a0, a1, b0, b1, 14), 1.6, black, 0.6, closed=True)
			for a in (a0 + (a1 - a0) * 0.22, a0 + (a1 - a0) * 0.8):
				for b in (b0 + 16, b1 - 16):
					c.line([(a - 26, b), (a + 26, b)], 3, black, 0.7)
					c.fill([chart.ellipse(a, b, 6)], black, 0.8)
			self.words(c, FACTS["number"][0], FACTS["number"][1], FACTS["number"][2], 34, side)
		for side in (1, -1):
			a0, a1, b0, b1 = FACTS["bar"]
			if side < 0:     # as the photos show it, on the left of the belly alone
				self.belly.fill([chart.box(a0, a1, -b0, -b1)], WHITE, rough=0.5)
				self.belly.fill([[(a1 + 66, -b0 - 2), (a1 + 66, -b1 + 2), (a1 + 98, -(b0 + b1) / 2)]], yellow, rough=0.5)
		for a in np.arange(FORE + 60, SPLIT - 40, 62.0):
			for b in (-0.86, 0.86):
				self.belly.fill([chart.ellipse(a, b * FACTS["nose"]["wide"][-1], 4)], (0.05, 0.05, 0.055), rough=0.6)
		p = FACTS["plate"]
		for a in np.linspace(p["front"] + 40, p["end"] - 40, 9):
			for side in (1, -1):
				self.top.fill([chart.ellipse(a, side * (p["wide"] if p["front"] + 170 < a < p["step"] else p["narrow"]) * 0.88, 6)], (0.05, 0.05, 0.055), rough=0.6)
		for s in p["pads"]:
			for side in (1, -1):
				self.top.fill([chart.box(s - 62, s + 62, side * 62, side * 104, 8)], (0.04, 0.042, 0.045), rough=0.7)

	@staticmethod
	def words(c, text, s, z, height, side, colour=stores.BLACK):
		# Lettering upright on a side: read from the nose aft on the left, from the tail forward on the right
		picture, scale = chart.lettering(text, height, stores.FONT)
		wide, high = picture.width * scale, picture.height * scale
		mask = picture.resize((max(int(wide / c.mm), 1), max(int(high / c.mm), 1)), chart.Image.LANCZOS).transpose(chart.Image.FLIP_TOP_BOTTOM)
		if side > 0:
			mask = mask.transpose(chart.Image.FLIP_LEFT_RIGHT)
		c.image.paste(c.bytes(colour), (int((s - wide / 2 - c.u0) / c.mm), int((z - high / 2 - c.v0) / c.mm)), mask)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		skin = np.array([n.startswith("skin") for n in islands])[island]
		s, y, z = p.T
		wide = np.array(FACTS["nose"]["wide"][-1])
		under = skin & (z < BELLY + 6) & (np.abs(y) < wide * 0.93) & (s < SPLIT + 4)
		for side, c in self.sides.items():
			at = skin & ~under & (y * side > 0)
			base[at], surface[at, 0] = c.sample(s[at], z[at], texel)
		base[under], surface[under, 0] = self.belly.sample(s[under], y[under], texel)
		plate = np.array([n.startswith("plate") for n in islands])[island]
		base[plate], surface[plate, 0] = self.top.sample(s[plate], y[plate], texel)
		a, b = FACTS["band"]
		cover = lambda d, w: np.clip((w - np.abs(d)) / texel + 0.5, 0, 1)[:, None]
		k = np.where(skin, 1, 0)[:, None] * cover(s - (a + b) / 2, (b - a) / 2)
		base = base * (1 - k) + np.array(stores.YELLOW, np.float32) * k
		for at, w in [(a - 40, 1.1)] + [(v, 1.3) for v in FACTS["seams"]]:
			k = np.where(skin, 0.75, 0)[:, None] * cover(s - at, w)
			base = base * (1 - k) + np.array(stores.BLACK, np.float32) * k
		low = np.array([n.startswith("lower") for n in islands])[island]
		h, t = (z - FACTS["warning"][1]), (s - FACTS["warning"][0])
		for grow, colour in ((34, WHITE), (20, RED)):
			inside = low & (h < grow * 0.6) & (h > -grow + 1.732 * np.abs(t) * 0.95 - grow * 0.2)
			base[inside] = colour
		painted = np.array([n in PAINTED for n in names])[finish]
		return stores.weathered(p, base, surface, painted)


def points(m):
	at = m.engine
	z = line("nose", "top", sum(LUGS) / 2) + FACTS["plate"]["thick"]
	reach, tips = stores.reached(m)
	return {
		"length": LENGTH / 1000, "width": 2 * FACTS["nose"]["wide"][-1] / 1000, "depth": round((line("nose", "top", FORE) - BELLY) / 1000, 4),
		"nose": at((0, 0, 0)), "exit": at((LENGTH, 0, (line("tail", "top", LENGTH) + line("tail", "low", LENGTH)) / 2)), "gravity": [0.0, 0.0, 0.0],
		"mount": at((sum(LUGS) / 2, 0, z)),
		"lugs": [at((s, 0, z)) for s in LUGS],
		"fins": {"tips": tips},
		"span": round(2 * max(row[0] for row in FACTS["wing"]["plan"]) / 1000, 4),
		"reach": reach,
	}


def main():
	arguments = sys.argv[sys.argv.index("--") + 1 :]
	kept = "--whole" in arguments     # every triangle, to compare with
	arguments = [a for a in arguments if a != "--whole"]
	sys.argv = sys.argv[: sys.argv.index("--") + 1] + arguments
	fewer = None if kept or "--draft" in arguments else lambda parts: thin.thinned(parts, within=thin.NEAR)
	stores.build("scalp", assemble, moving, COLOURS, SURFACES, Paint, points, share=lambda island, finish: 0.35 if finish == "duct" else 1.5 if island.startswith(("lug", "strip")) else 1, thin=fewer)
	out = Path([a for a in arguments if a.endswith(".json")][0])     # the wings answer the drive that opens them, not the controls
	document = json.loads(out.read_text())
	for node in ("wing_left", "wing_right"):
		document["joints"][node].update(drive="open", keys=[[0, 0], [1, FACTS["wing"]["swing"]]])
	out.write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
