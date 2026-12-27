# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's hull and houses from facts.json, in the ship's axes, without
# Blender: parts() gives every node of the model as (mesh in the ship's axes,
# parent, hinge), which build.py makes into objects and look.py lays over the photos.
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shape import (Face, Mesh, UP, area, basis, box, faired, lathe, loft, monotone, opened, pierced, prism, rectangle, tube, turn, unit)

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())
L = FACTS["layout"]
PORT = np.array([1.0, 1.0, -1.0])
STEP = 1.0   # metres between the hull's sections


def line(knots):
	# A straight run between the knots [(x, value)], level past the ends
	k = np.array(sorted(knots), float)
	return lambda x: float(np.interp(x, k[:, 0], k[:, 1]))


def kept(f):
	# The same line, each value worked out once
	known = {}

	def value(x):
		x = round(float(x), 6)
		if x not in known:
			known[x] = f(x)
		return known[x]
	return value


def facing(mesh, way):
	# An open skin's faces, each turned toward way(its middle)
	for i, f in enumerate(mesh.faces):
		p = [mesh.points[k] for k in f]
		n = sum(np.cross(p[k] - p[0], p[k + 1] - p[0]) for k in range(1, len(p) - 1))
		if n @ np.asarray(way(sum(p) / len(p)), float) < 0:
			mesh.faces[i] = f[::-1]
	return mesh


def whole(half):
	# A loop given for the starboard side from forward aft, closed round to port
	return [np.asarray(p, float) for p in half] + [np.asarray(p, float) * PORT for p in half[::-1]]


def solid(halves, paint="grey", ends=None):
	return loft([whole(h) for h in halves], paint, ends=ends)


def lerp(a, b, t):
	return np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * t


# --- the hull's lines -------------------------------------------------------

H = L["hull"]
BOW, STERN = H["knuckle"][0][0], H["knuckle"][-1][0]
TIP = H["knuckle"][0][1]
KNUCKLE = kept(monotone(faired([k for k in H["knuckle"] if k[0] <= 72], 0.04, held=(72, STERN)) + [tuple(k) for k in H["knuckle"] if k[0] > 72]))
WATER = kept(monotone([q for q in faired(H["water"], 0.06, held=(68.5, -74.55))]))
BULGE = line(H["bulge"])
STEM = kept(monotone([(y, x) for y, x in H["stem"]]))
BAND = kept(monotone(H["band"]))
RED = H["red"]
KEEL = kept(monotone(L["below"]["keel"]))
FORM = kept(monotone(L["below"]["form"]))
DOME = {k: kept(monotone(v)) if isinstance(v, list) else v for k, v in L["below"]["dome"].items()}
NOSE = H["stem"][-1]   # the dome's foremost point (y, x)
TAIL, (LOWEST, DEEPEST) = L["below"]["dome"]["foot"][0][0], L["below"]["dome"]["foot"][-1]   # where it leaves the keel, and its deepest
NECK, HEEL = min(H["stem"], key=lambda k: k[1])   # where the stem comes furthest aft, over the dome
FOREFOOT = STEM(0.0)
EDGE = 0.04   # the stem's half breadth: a sharp edge, a plate's thickness
LEAN = kept(monotone(L["side"]["lean"]))
CREASES = 7   # rows of the side above the water


def nose(d):
	# The deck's half-breadth a distance aft of the tip: a round nose
	return KNUCKLE(BOW - d)[1] if d > 1.3 else math.sqrt(H["nose"] * d) if d > 0 else 0.0


def edge(x):
	# The deck's edge: its height and half-breadth
	return KNUCKLE(x)[0], nose(BOW - x)


def stem_height(x):
	# The height at which the stem's profile crosses x
	low, high = NECK, TIP
	for _ in range(40):
		m = (low + high) / 2
		low, high = (m, high) if STEM(m) < x else (low, m)
	return (low + high) / 2


def fan(x, t, y):
	# Toward the bow, the half-breadth by the distance aft of the stem at that
	# height: the waterline's own shape low down, the deck's at the top
	d = max(0.0, STEM(y) - x)
	return EDGE + (1 - t) * WATER(FOREFOOT - d) + t * nose(d)


def side(x, y):
	# The half-breadth of her side between the waterline (or the stem) and the deck's edge
	top, z = edge(x)
	low = stem_height(x) if x > FOREFOOT else 0.0
	t = min(1.0, max(0.0, (y - low) / max(1e-6, top - low)))
	foot = max(EDGE, WATER(x)) if x <= FOREFOOT else EDGE
	straight = foot + (z - foot) * t
	if x > 44:
		at = lambda q, v: fan(x, v / max(top, 1e-6), v)
		fanned = at(t, y) + t * (z - at(1, top)) + (1 - t) * (foot - at(0, low))
		w = min(1.0, (x - 44) / 16)
		w = w * w * (3 - 2 * w)
		straight += (fanned - straight) * w
	return max(EDGE if t < 1 else 0.0, straight + BULGE(x) * 4 * t * (1 - t) * (min(1.0, z / 4)))


def bottom(x):
	# The dome's lowest at a station: its foot's line, then round up to its nose
	if x <= LOWEST:
		return DOME["foot"](x)
	return NOSE[0] + (DEEPEST - NOSE[0]) * max(0.0, 1 - ((x - LOWEST) / (NOSE[1] - LOWEST)) ** DOME["blunt"]) ** (1 / DOME["blunt"])


def front(y):
	# How far forward she reaches at a height under the neck: down the stem to the
	# dome's nose, then round under it
	if y >= NOSE[0]:
		return STEM(y)
	return LOWEST + (NOSE[1] - LOWEST) * max(0.0, 1 - ((y - NOSE[0]) / (DEEPEST - NOSE[0])) ** DOME["blunt"]) ** (1 / DOME["blunt"])


def floor(x):
	# The lowest of her at a station; ahead of the heel, of what hangs from the stem
	return stem_height(x) if x > HEEL else bottom(x) if x > TAIL else KEEL(x)


def swell(x, y):
	# The sonar dome's half-breadth: a ball at its foot, drawn in over that to
	# nothing in her side, and rounded forward to the stem
	at = min(x, DOME["full"])
	if x <= TAIL:
		return 0.0
	middle = DOME["middle"](at)
	if y < middle:
		part = math.sqrt(max(0.0, 1 - ((middle - y) / (middle - bottom(min(x, LOWEST)))) ** 2))
	else:
		part = ((1 + math.cos(math.pi * min(1.0, (y - middle) / DOME["neck"](at)))) / 2) ** DOME["shoulder"]
	if x > at:
		reach = front(y) - at
		part *= max(0.0, 1 - ((x - at) / reach) ** DOME["round"]) ** 0.5 if reach > 1e-6 else 0.0
	return DOME["breadth"](at) * part


def under(x, y):
	# The half-breadth below the waterline, the dome one skin with her
	keel, (p, q) = stem_height(x) if x > HEEL else KEEL(x), FORM(x)
	t = min(1.0, max(0.0, (y - keel) / (0.0 - keel)))
	own = max(EDGE if x > 40 else 0.1, WATER(x) * (1 - (1 - t) ** p) ** (1 / q))
	return (own ** DOME["join"] + swell(x, y) ** DOME["join"]) ** (1 / DOME["join"]) if x > TAIL and y < 0 else own


def breadth(x, y):
	return side(x, y) if y >= 0 else under(x, y)


ROWS, LOW = 5, 28   # rows of the red from its edge to the neck's height, and from there to the foot


def deep(x, top, foot):
	# The rows' heights at a station from the neck's to the foot, closing up where the bottom rounds: less over the dome
	power = float(np.interp(x, (48, 57), (1.7, 1.25)))
	return [top + (foot - top) * (1 - (1 - i / LOW) ** power) for i in range(LOW + 1)]


def section(x):
	# One side of the hull at a station from the deck's edge to the keel, as (y,
	# z), with a row on the black band's edges; ahead of the heel to the stem
	top = edge(x)[0]
	foot = stem_height(x) if x > FOREFOOT else 0.0
	band = max(BAND(x), foot + 1e-3 * (top - foot)) if x > 69 else BAND(x)
	upper = [(y, side(x, y)) for y in list(np.linspace(top, band, CREASES)) + [band + (foot - band) * s for s in (0.5, 1.0)]]
	if x > FOREFOOT:
		return upper
	# (the neck's height, of the whole depth where she has no neck)
	keel = KEEL(min(x, 58))
	neck = stem_height(x) if x > HEEL else NECK * keel / KEEL(58)
	red = max(RED, neck + 1e-3 * (0 - neck))
	lower = [red * s for s in (0.5, 1.0)] + [red + (neck - red) * i / ROWS for i in range(1, ROWS + 1)]
	if x <= HEEL:
		lower += deep(x, neck, floor(x))[1:]
	return upper + [(y, under(x, y)) for y in lower]


BLACK, REDS = CREASES - 1, CREASES + 3   # the rows whose faces are black, and from which they are red


def transom_x(y):
	x, top = H["transom"]["deck"]
	return x + H["transom"]["lean"] * (top - y)


def displacement():
	# Tonnes at the waterline, by the sections
	xs = np.linspace(-74.4, FOREFOOT - 0.05, 160)
	areas = []
	for x in xs:
		ys = np.linspace(floor(x), 0, 60)
		areas.append(2 * np.trapezoid([under(x, y) for y in ys], ys))
	return float(np.trapezoid(areas, xs)) * 1.025


# --- hull -------------------------------------------------------------------

def girdle(points):
	# The convex outline round points in a plane
	p = sorted({(round(float(x), 5), round(float(y), 5)) for x, y in points})
	out = []
	for way in (p, p[::-1]):
		line = []
		for c in way:
			while len(line) > 1 and (line[-1][0] - line[-2][0]) * (c[1] - line[-2][1]) - (line[-1][1] - line[-2][1]) * (c[0] - line[-2][0]) <= 0:
				line.pop()
			line.append(c)
		out += line[:-1]
	return out


def lip(shrink=0.0):
	# The line of the bullnose's lip round the stem, on the plating to each side
	q, path = L["bow"]["bullnose"], []
	for t in 2 * math.pi * np.arange(40) / 40:
		y, z = q["middle"] + (q["high"] - shrink) * math.sin(t), (q["wide"] - shrink) * math.cos(t)
		low, high = STEM(y) - 4, STEM(y)
		for _ in range(30):
			m = (low + high) / 2
			low, high = (m, high) if side(m, y) > abs(z) else (low, m)
		path.append((low, y, z))
	return path


def abeam(c):
	# Outward from a skin that is one breadth at each place seen from abeam
	return (0, 0, 1)


def out_of(c):
	# Outward from the hull's middle line, to starboard
	return (0.2 if c[0] > 40 else 0, c[1] - 4 if c[1] < 0 else 0, 3 + abs(c[2]))


def tone(j):
	return "grey" if j < BLACK else "boot" if j < REDS else "antifouling"


def stations():
	# Where the hull's sections stand, forward to aft: those ahead of the forefoot, and the rest
	bow = [BOW - d for d in (0.04, 0.12, 0.25, 0.45, 0.7, 1.0)] + [float(x) for x in np.arange(74.9, FOREFOOT, -0.25)]
	fine = [55.4, 55.5, 55.7, 55.95] + [float(x) for x in np.arange(56.5, 64, 0.5)] + [float(x) for x in np.arange(64.25, HEEL - 0.1, 0.25)]   # along the dome
	return bow, sorted({FOREFOOT - 0.02, HEEL, STEM(RED), 68.2, 67.9, 67.7, 67.3, 67.15, 67.07} | {float(x) for x in np.arange(-73, 67, STEP)} | set(fine), reverse=True)


def hull(closed=False):
	# `closed`: without the openings through her skin, for the shading they cut across (atlas.py)
	mesh, open_ = Mesh(), (lambda skin, *_: skin) if closed else opened
	bow, xs = stations()
	rings = [[(x, y, z) for y, z in section(x)] for x in xs]
	foot = H["transom"]["foot"]
	# the last ring lies on the transom, which leans, and ends on its foot
	last = []
	for i, (y, z) in enumerate(section(-74.0)):
		if i < CREASES:
			y = float(np.interp(i, [0, CREASES - 1], [H["transom"]["deck"][1], BAND(-75)]))
			last.append((transom_x(y), y, side(max(transom_x(y), STERN), y)))
		else:
			# along the foot from the side to the middle
			s = (i - CREASES + 1) / (len(rings[-1]) - CREASES)
			q = foot[-1][0] * (1 - s ** 1.2)
			y = float(monotone(foot)(q))
			last.append((transom_x(y), y, q))
	rings.append(last)
	starts, points = np.cumsum([0] + [len(r) for r in rings]), [p for ring in rings for p in ring]
	spans = [(starts[i], starts[i + 1], j) for i in range(len(rings) - 1) for j in range(min(len(rings[i]), len(rings[i + 1])) - 1)]
	half = facing(Mesh().add(points, [(int(a + j), int(a + j + 1), int(b + j + 1), int(b + j)) for a, b, j in spans], [tone(j) for _, _, j in spans], True), abeam)
	# the dome ahead of the heel, level by level from the heel's ring forward to the stem's sweep and the nose
	heel, reach = rings[xs.index(HEEL)][-LOW - 1:], np.sin(np.linspace(0, math.pi / 2, 15))
	ball, n = [heel], LOW + 1
	for f in reach[1:]:
		ball.append([(x, y, under(x, y)) for y in (p[1] for p in heel) for x in (HEEL + (max(HEEL, front(y)) - HEEL) * f,)])
	corners = lambda i, j: [i * n + j, i * n + j + 1] + ([(i + 1) * n + j + 1] if j < LOW - 1 else []) + ([(i + 1) * n + j] if j else [])
	half += facing(Mesh().add([p for ring in ball for p in ring], [tuple(corners(i, j)) for i in range(len(ball) - 1) for j in range(LOW)], "antifouling", True), abeam)
	# ahead of the forefoot: the flare down to the stem
	rows, points = CREASES + 2, []
	for x in bow:
		points += [(x, y, z) for y, z in section(x)]
	points += rings[0][:rows]
	faces = [(i * rows + j, i * rows + j + 1, (i + 1) * rows + j + 1, (i + 1) * rows + j) for i in range(len(bow)) for j in range(rows - 1)]
	middle = lambda f: np.mean([points[i] for i in f], axis=0)
	half += facing(Mesh().add(points, faces, ["grey" if c[1] > BAND(c[0]) else "boot" for c in map(middle, faces)], True), out_of)
	half += facing(Mesh().add([(BOW, TIP, 0.0)] + points[:rows], [(0, j + 1, j + 2) for j in range(rows - 1)], "grey", True), lambda c: (1, 0, 0.5))
	# the anchor's pocket across the stem, and the slots over the fore fairleads
	q = L["bow"]
	half = open_(half, q["pocket"], (0, 0, 0))
	throat = [(x + 0.06, y) for x, y, z in lip(0.06)]
	low, high = min(y for _, y in throat), max(y for _, y in throat)
	throat = girdle(throat + [(BOW, low), (BOW, high)])
	half = open_(half, throat, (0, 0, 0), ("dark", "dark"))
	n = Face((0, 0, 0), np.cross((1, 0, -(side(72.6, 7.2) - side(72.2, 7.2)) / -0.4), (0, 1, -(side(72.4, 7.4) - side(72.4, 7.0)) / -0.4))).normal
	half = open_(half, q["slot"], n * (-0.45 if n[2] > 0 else 0.45), ("grey", "black"))
	mesh += half.mirrored()
	# behind the mouth of the starboard anchor's hawse, which its bolster covers
	face, _, mouth = bolster()
	mesh += open_(half, girdle([tuple(face.at(u * 1.05, v)[:2]) for u, v in mouth]))
	# the stem's own edge, and the keel's
	fore = [r[-1] for r in rings if r[0][0] > HEEL]
	ends = [(BOW, TIP, 0.0)] + [points[(i + 1) * rows - 1] for i in range(len(bow) + 1)] + fore + ball[-1] + [r[-1] for r in rings[len(fore) + 1:-1]]
	points = [q for p in ends for q in (p, (p[0], p[1], -p[2]))]
	mesh += open_(open_(facing(Mesh().add(points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(ends) - 1)], ["grey" if ends[i][1] > BAND(ends[i][0]) else "boot" if ends[i][1] > RED else "antifouling" for i in range(len(ends) - 1)], True), lambda c: (0, -1, 0) if c[0] < 60 else (1, -1, 0) if c[1] > NECK else (c[0] - LOWEST, c[1] - NOSE[0], 0)), q["pocket"]), throat)

	# the last of the keel, closing to the transom's foot
	a, b = rings[-2][-1], rings[-1][-1]
	mesh += facing(Mesh().add([a, (a[0], a[1], -a[2]), b], [(0, 1, 2)], "boot"), lambda c: (0, -1, 0))
	mesh += transom(last)
	mesh += wedge()
	return mesh


def bolster():
	# The starboard anchor's: its face, its four corners on that face and the hawse's
	# mouth in it, u aft to fore and v up from the middle of its foot
	q = L["bow"]["side"]
	on = lambda p, h: np.array([p[0], p[1], side(*p) + h])
	head, foot = [on(p, q["proud"][0]) for p in q["top"]], [on(p, q["proud"][1]) for p in q["foot"]]
	n = np.cross(head[1] - head[0], head[0] - foot[0])
	middle = (foot[0] + foot[1]) / 2
	face = Face(middle, n if n[2] > 0 else -n, (head[0] + head[1]) / 2 - middle)
	return face, [face.flat(p) for p in (foot[0], foot[1], head[1], head[0])], q["mouth"]


def wedge():
	# The wedge under the transom's foot: its after face slopes down and aft from
	# the foot to a blunt edge, its underside runs forward into the bottom
	q = H["transom"]["wedge"]
	foot, edge_ = monotone(H["transom"]["foot"]), monotone(q["edge"])
	wide, ahead = q["edge"][-1][0], q["ahead"]
	rings = []
	for s in np.linspace(-1, 1, 25):
		z = wide * math.sin(s * math.pi / 2)
		top, low = float(foot(abs(z))), float(edge_(abs(z)))
		low = min(low, top - 0.04)
		back = transom_x(top) - q["reach"] * min(1.0, (top - low) / 0.3)
		# where the bottom meets this breadth, a little inside it
		ys = np.linspace(KEEL(ahead), 0, 200)
		y = next((float(v) for v in ys if under(ahead, v) >= abs(z)), 0.0) + 0.03
		rings.append([(transom_x(top) + 0.1, top, z), (transom_x(top), top, z), (back, low + 0.03, z), (back, low, z), (ahead, min(y, top), z)])
	return loft(rings, paint="boot", ends=("boot", "boot"))


def transom(last):
	# The flat stern between its corners
	x, top = H["transom"]["deck"]
	face = Face((x, top, 0), (-1, -H["transom"]["lean"], 0))
	outline = [face.flat(p) for p in last] + [face.flat(np.asarray(p) * PORT) for p in last[:-1][::-1]]
	cut = BAND(-75)
	i = next(k for k, p in enumerate(last) if p[1] <= cut + 1e-6)
	up = [face.flat(p) for p in last[:i + 1]] + [face.flat(np.asarray(p) * PORT) for p in last[:i + 1][::-1]]
	low = [face.flat(p) for p in last[i:]] + [face.flat(np.asarray(p) * PORT) for p in last[i:-1][::-1]]
	wind = lambda q: q if area(q) > 0 else q[::-1]
	# the square port over the number, a recess behind it
	z0, y0, z1, y1 = L["stern"]["hole"]
	at = lambda z, y: face.flat((transom_x(y), y, z))
	hole = [at(z0, y1), at(z1, y1), at(z1, y0), at(z0, y0)]
	hole = hole if area(hole) > 0 else hole[::-1]
	rim, back = [face.at(*q, 0) for q in hole], [face.at(*q, -0.5) for q in hole]
	middle = (sum(rim) + sum(back)) / 8
	recess = facing(Mesh().add(rim + back, [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)] + [(4, 5, 6, 7)], ["pot"] * 4 + ["dark"]), lambda c: middle - c)
	return face.sheet(wind(up), [hole], "grey") + face.sheet(wind(low), (), "boot") + recess


# --- the leaning side and what stands on it ---------------------------------

S = L["side"]


def wall(x, y):
	# The half-breadth of her side above the deck's edge
	k = KNUCKLE(x)
	return k[1] - LEAN(x) * (y - k[0])


def plating(x, y):
	# The half-breadth of her outside above the water, hull or leaning side
	return wall(x, y) if y > KNUCKLE(x)[0] else side(x, y)


def hangar_x(y):
	x, y0, lean = S["hangar"]
	return x + lean * (y - y0)


def fore_x(y):
	# The plane of the front under the bridge
	return S["fore"]["foot"][0] + S["fore"]["slope"] * (S["fore"]["foot"][1] - y)


def corner(y):
	# The front's outer corner: upright to the apex, then leaning back with the side
	f = S["fore"]
	a, b = (f["foot"], f["apex"]) if y < f["apex"][1] else (f["apex"], f["head"])
	return lerp(a, b, (y - a[1]) / (b[1] - a[1]))


def crease(y):
	# The front's facet: from the corner's apex in to its head
	f = S["fore"]
	return corner(y) if y <= f["apex"][1] else lerp(f["apex"], f["facet"], (y - f["apex"][1]) / (f["facet"][1] - f["apex"][1]))


def along(a, b):
	# The stations along the side between two, forward to aft, ends included: the hull's own, or a hair's gap opens
	# along the knuckle where one's straight runs leave the other's
	return [a] + [float(x) for x in np.arange(math.ceil(a / STEP) * STEP, b, -STEP) if a - 0.05 > x > b + 0.05] + [b]


def band(low, high, x0, x1, paint="grey"):
	# A strip of the starboard side between two heights (each a number or a
	# function of x), from x0 aft to x1 (each a number or a function of y). Each edge has a corner at every
	# station it reaches, as what meets it there has, so an end that leans gives one edge more than the other
	at = lambda f, q: f(q) if callable(f) else f
	points, rows = [], []
	for y in (low, high):
		xs = along(*(at(end, at(y, at(end, 9.0))) for end in (x0, x1)))
		rows.append((["fore"] + xs[1:-1] + ["aft"], range(len(points), len(points) + len(xs))))
		points += [(x, at(y, x), wall(x, at(y, x))) for x in xs]
	shared = [k for k in rows[0][0] if k in rows[1][0]]
	faces = []
	for a, b in zip(shared, shared[1:]):
		under_, over = (list(corners[keys.index(a):keys.index(b) + 1]) for keys, corners in rows)
		faces.append(tuple(under_ + over[::-1]))
	return facing(Mesh().add(points, faces, paint), lambda c: (0, 0.4, 1))


def deck(y, loop, paint="deck"):
	# A level floor through half a loop [(x, z)] from forward aft
	f = Face((0, y, 0), UP, (1, 0, 0))
	q = [f.flat(p) for p in whole([(x, y, z) for x, z in loop])]
	return f.sheet(q if area(q) > 0 else q[::-1], (), paint)


def sheet(corners, way, paint="grey"):
	# One flat face through its corners
	return facing(Mesh().add(corners, [tuple(range(len(corners)))], paint), lambda c: way)


def decks():
	# The foredeck and the flight deck, on the deck's edge: a corner at each of the hull's, or the one curve's
	# straight runs leave the other's
	line = sum(stations(), [])
	y, z = edge(line[0])
	mesh = facing(Mesh().add([(BOW, TIP, 0.0), (line[0], y, z), (line[0], y, -z)], [(0, 1, 2)], "deck"), lambda c: (0, 1, 0))
	for xs in ([x for x in line if x > 25.0] + [25.0], [-47.0] + [x for x in line if x < -47.0] + [STERN]):
		points = []
		for x in xs:
			y, z = edge(x)
			points += [(x, y, z), (x, y, -z)]
		mesh += facing(Mesh().add(points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(xs) - 1)], "deck"), lambda c: (0, 1, 0))
	return mesh


def ramp(line):
	# A line [(y, x)] read by height
	return lambda y: float(np.interp(y, [p[0] for p in sorted(line)], [p[1] for p in sorted(line)]))


def sides():
	# Her side from the bridge to the hangar, the decks it bounds and the
	# bulkheads across them, up to the hangar's roof
	mesh, half, f, y1 = Mesh(), Mesh(), S["fore"], S["deck"]
	k = lambda x: KNUCKLE(x)[0]
	block = L["after"]["block"]
	aft, far = ramp(block["back"]), ramp(block["port"]["back"])
	(y0, x0), (y2, x2) = block["front"]   # carried on down to the bulwark's foot, which runs into it
	under_ = S["bulwark"]["foot"]
	front = ramp([(under_, x0 + (x2 - x0) * (under_ - y0) / (y2 - y0)), (y2, x2)])
	back, roof, low = f["back"], block["roof"], L["after"]["roof"]
	# the side itself: under the bridge, along the waist, and the block under the radar with the hangar
	top = L["bridge"]["slab"]["low"]
	pts = [corner(y) for y in (f["foot"][1], f["apex"][1], top)] + [np.array([back, top, wall(back, top)])] + [np.array([x, k(x), KNUCKLE(x)[1]]) for x in along(25.5, back)[::-1]]
	middle = np.array([24.5, 9.0, wall(24.5, 9.0)])
	half += facing(Mesh().add([middle] + pts, [(0, i + 1, (i + 1) % len(pts) + 1) for i in range(len(pts))], "grey"), lambda c: (0, 0.4, 1))
	b = S["bulwark"]
	bulge = [sponson()["fold"][i][0] for i in (0, 3)]
	for fore, after_ in zip([back] + bulge, bulge + [front]):   # a corner where the bulwark leaves her side and comes back to it
		half += band(k, b["foot"], fore, after_)
	half += band(k, b["foot"], front, hangar_x)
	half += band(b["foot"], y1, front, hangar_x) + band(y1, low, front, hangar_x)   # a corner where the block's front has one
	half += bulwark(back, front)
	# the front, its two halves and the facet
	c = lambda y: np.array([fore_x(y), y, 0.0])
	half += sheet([c(f["foot"][1]), corner(f["foot"][1]), corner(f["apex"][1]), crease(top), c(top)], (1, 0.2, 0))
	half += sheet([corner(f["apex"][1]), corner(top), crease(top)], (1, 0.2, 0.4))
	half += sheet([(back, y1, wall(back, y1)), (back, top, wall(back, top)), (back, top, 0), (back, y1, 0)], (-1, 0, 0))
	# the block's front
	half += sheet([(front(y1), y1, 0), (front(y1), y1, wall(front(y1), y1)), (front(low), low, wall(front(low), low)), (front(roof), roof, wall(front(roof), roof)), (front(roof), roof, 0)], (1, 0.2, 0))
	mesh += half
	mesh += half.mirrored()
	# its after end: to starboard down to a shelf, to port further aft
	mesh += band(low, roof, front, aft)
	mesh += band(low, roof, front, far).mirrored()
	inner = block["port"]["inner"]
	mesh += sheet([(aft(low), low, -inner), (aft(low), low, wall(aft(low), low)), (aft(roof), roof, wall(aft(roof), roof)), (aft(roof), roof, -inner)], (-1, 0.2, 0))
	mesh += sheet([(aft(low), low, -inner), (far(low), low, -inner), (far(roof), roof, -inner), (aft(roof), roof, -inner)], (0, 0, 1))
	mesh += sheet([(far(low), low, -inner), (far(low), low, -wall(far(low), low)), (far(roof), roof, -wall(far(roof), roof)), (far(roof), roof, -inner)], (-1, 0.2, 0))
	flat = Face((0, roof, 0), UP, (1, 0, 0))
	loop = [(x, roof, wall(x, roof)) for x in along(front(roof), aft(roof))] + [(aft(roof), roof, -inner), (far(roof), roof, -inner)] + [(x, roof, -wall(x, roof)) for x in along(front(roof), far(roof))[::-1]]
	q = [flat.flat(p) for p in loop]
	mesh += flat.sheet(q if area(q) > 0 else q[::-1], (), "deck")
	v = block["shelf"]
	a, b, y = v["x"][0], v["x"][1], v["top"]
	mesh += loft([[(a + 0.3, h, v["inner"]), (a + 0.3, h, wall(a, h) - 0.003), (x, h, wall(x, h) - 0.003), (x, h, v["inner"])] for h, x in ((low - 0.05, b - 0.75), (low + 0.2, b - 0.6), (low + 0.4, b - 0.3), (low + 0.65, b - 0.15), (y, b))], ends=("grey", "deck"))
	b = S["bulwark"]
	mesh += deck(y1, [(x, z) for x, _, z in inward(waist_line(back, lambda _: front(y1), b["foot"], "fold"), b["thick"] - 0.015)])   # inside the bulwark's plate, which leans in from its foot, and aft to the block's front, which leans back from its own
	# the roof, open under the hollow ridge at its after end
	end, z = L["after"]["ridge"]["fore"][1], ridge_side(low)
	mesh += deck(low, [(x, wall(x, low)) for x in along(front(low), end)])
	mesh += facing(Mesh().add([(end, low, z), (end, low, wall(end, low)), (hangar_x(low), low, wall(hangar_x(low), low)), (hangar_x(low), low, z)], [(0, 1, 2, 3)], "deck"), lambda c: UP).both()
	return mesh


def ridge_side(y):
	# How far out from her middle the raised edge over the hangar's door runs at a height, into the fins, which lean as her side does
	return wall(-45.2, y) - L["after"]["stub"]["width"][1] + 0.05


def sponson():
	# The corners of the bulge under a Phalanx at its three heights, its roots on her side
	q, b = S["sponson"], S["bulwark"]
	heights = {"top": b["top"], "fold": b["foot"], "foot": q["low"]}
	return {k: [(x, wall(x, y if k != "foot" else q["root"]) if z is None else z) for x, z in q[k]] for k, y in heights.items()}


def inward(line, by):
	# A line round her side from forward aft, drawn in by a plate's thickness
	p = np.asarray(line, float)
	d = np.diff(p[:, [0, 2]], axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	n = np.stack([-d[:, 1], d[:, 0]], 1)
	a, b = np.vstack([n[:1], n]), np.vstack([n, n[-1:]])
	step = (a + b) / (1 + np.einsum("ij,ij->i", a, b))[:, None] * by
	return [(x + u, y, z + v) for (x, y, z), (u, v) in zip(p, step)]


def waist_line(back, front, y, key):
	# A line along the waist's side at a height, forward to aft, and round the bulge
	run, q = (lambda a, b: [(x, y, wall(x, y)) for x in along(a, b)]), sponson()[key]
	return run(back, q[0][0]) + [(x, y, z) for x, z in q[1:3]] + run(q[3][0], front(y))


def bulwark(back, front):
	# The waist's bulwark, hinged along its foot, its flat top and its inside; and
	# the bulge it runs round abreast each Phalanx
	b, q, mesh = S["bulwark"], S["sponson"], Mesh()
	plan = sponson()
	y0, y1, wide = b["foot"], b["top"], b["lip"]
	top, fold = waist_line(back, front, y1, "top"), waist_line(back, front, y0, "fold")
	n, bend = len(top), next(i for i, p in enumerate(fold) if p[0] == plan["fold"][1][0])   # the bulge's first corner
	assert n == len(fold)
	# the outside, the top's flat edge and the thin plate's inside under it
	inside = inward
	lip, under_ = inside(top, wide), [(x, y - 0.05, z) for x, y, z in inside(top, wide)]
	plate_, foot = [(x, y - 0.05, z) for x, y, z in inside(top, b["thick"])], [(x, S["deck"], z) for x, _, z in inward(fold, b["thick"])]
	rows = [fold, top, lip, under_, plate_, foot]
	ways = [lambda c: (0, 0.4, 1), lambda c: UP, lambda c: (0, 0, -1), lambda c: -UP, lambda c: (0, -0.4, -1)]
	pierced_ = (bend - 1, bend)   # the bulge's fore face, between its root and its corner, and its outer one
	for i, way in enumerate(ways):
		# cut alike on both skins, which twist: cut two ways, one would come through the other
		cut = [(k, k + 1, n + k + 1) if t else (k, n + k + 1, n + k) for k in range(n - 1) if k not in pierced_ or i not in (0, 4) for t in (1, 0)]
		if i == 4:   # this row runs from the top down to the foot
			cut = [(n + k, n + k + 1, k + 1) if t else (n + k, k + 1, k) for k in range(n - 1) if k not in pierced_ for t in (1, 0)]
		mesh += facing(Mesh().add(rows[i] + rows[i + 1], cut), way)
	mesh += light_window(*([[rows[i][bend], rows[i][k], rows[j][k], rows[j][bend]] for i, j in ((0, 1), (5, 4))] for k in (bend - 1, bend + 1)))
	# the bulge's lip under the fold, leaning in, and its underside
	f = [(x, y0, z) for x, z in plan["fold"]]
	g = [(x, q["low"] if 0 < i < 3 else q["root"], z) for i, (x, z) in enumerate(plan["foot"])]
	mesh += facing(Mesh().add(f + g, [(k, k + 1, 5 + k, 4 + k) for k in range(3)]), lambda c: (0, -0.2, 1))
	mesh += facing(Mesh().add(g, [(0, 1, 2, 3)]), lambda c: -UP)
	return mesh


def light_window(fore, outer):
	# The bulge's fore face and its outer one, each with its outside and its inside, and the
	# window cut through both round their corner, the side light standing behind it. A face's
	# corners: the foot at the corner and at its other end, then the top's
	s, mesh, rims = S["sponson"]["slot"], Mesh(), []
	low, high = fore[0][0][1], fore[0][2][1]

	def at(corners, u, v):
		a, b, c, d = (np.asarray(p, float) for p in corners)
		return (a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + c * u) * v
	for (outside, inside), key in ((fore, "fore"), (outer, "outer")):
		cut = [(u, (y - low) / (high - low)) for y, u in s[key]]
		points, triangles = pierced([(0, 0), (1, 0), (1, 1), (0, 1), (0, cut[1][1]), cut[1], cut[0], (0, cut[0][1])], [])
		out = np.cross(np.subtract(outside[1], outside[0]), np.subtract(outside[3], outside[0]))
		out = out if out @ (1, 0, 1) > 0 else -out
		mesh += facing(Mesh().add([at(outside, *p) for p in points], triangles), lambda c: out)
		mesh += facing(Mesh().add([at(inside, *p) for p in points], triangles), lambda c: -out)
		rims.append([[at(skin, *p) for p in ((0, cut[0][1]), cut[0], cut[1], (0, cut[1][1]))] for skin in (outside, inside)])
		if key == "fore":
			middle, ahead = at(outside, 0.2, 0.5), out
	for outside, inside in rims:
		mesh += facing(Mesh().add(outside + inside, [(i, i + 1, 5 + i, 4 + i) for i in range(3)], "black"), lambda c: middle - c)
	out = ahead
	# the black-lined box they stand in, open to the window
	(f0, f1, f2, f3), (_, o1, o2, _) = (inside for _, inside in rims)
	loop = [f1, f0, o1, o2, f3, f2]
	c, deep = sum(loop) / 6, -unit(ahead * (1, 0, 1) + (0, 0, 1)) * 0.7
	for wide, more, paint, way in ((1.0, 0.0, "black", 1), (1.06, 0.03, "grey", -1)):
		near = [c + (p - c) * wide for p in loop]
		skin = Mesh().add(near + [p + deep * (1 + more) for p in near], [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)] + [(6, 6 + i, 7 + i) for i in range(1, 5)], paint)
		mesh += facing(skin, lambda q: (c + deep / 2 - q) * way)
	# two lanterns, one over the other, on a bracket from the deck
	c = middle - unit(out) * 0.42
	mesh += loft([[(c[0] + a * 0.1, y, c[2] + b * 0.1) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for y in (S["deck"] - 0.02, c[1] - 0.3)])
	for y in (c[1] - 0.3, c[1] - 0.08):
		mesh += lathe((c[0], y, c[2]), UP, [(0, 0.095), (0.03, 0.095), (0.03, 0.075), (0.15, 0.075), (0.15, 0.095), (0.2, 0.07)], 16, ["grey", "grey", "starboard light", "grey", "grey"])
	return mesh


def stubs():
	# The two fins at the hangar's after corners, and the raised edge between them
	s, r = L["after"]["stub"], L["after"]["ridge"]
	low = L["after"]["roof"]
	wide = lambda y: float(np.interp(y, [r["top"], s["top"]], s["width"][::-1]))
	# (each side's plate rises off the roof in a curve, to the block ahead and to the fin abaft)
	mesh = Mesh()
	from_ = {"fin": ramp(s["curve"]), "block": ramp(L["after"]["block"]["port"]["back"]), "shelf": lambda y: L["after"]["block"]["shelf"]["x"][1] - 0.45}   # inside the shelf's sloping end at every height
	for side_, root, edge_ in s["rises"]:
		if root == "block":
			# from where it leaves the block: above there it runs inside it, and the plate would turn inside out
			clear = [from_[root](y) - x for x, y in edge_]
			k = next(i for i, c in enumerate(clear) if c > 0)
			edge_ = [lerp(edge_[k - 1], edge_[k], (0.005 - clear[k - 1]) / (clear[k] - clear[k - 1]))] + edge_[k:]
		plate_ = loft([[(from_[root](y), y, wall(from_[root](y), y)), (x, y, wall(x, y)), (x, y, wall(x, y) - 0.03), (from_[root](y), y, wall(from_[root](y), y) - 0.03)] for x, y in edge_], caps=(True, False)).outward()
		mesh += plate_ if side_ == "starboard" else plate_.mirrored() if side_ == "port" else plate_.both()
	loop = lambda y, x: [(x, y, wall(x, y)), (hangar_x(y), y, wall(hangar_x(y), y)), (hangar_x(y), y, wall(hangar_x(y), y) - wide(y)), (x, y, wall(x, y) - wide(y))]
	mesh += without_back(loft([loop(y, x) for y, x in s["curve"][::-1]]), r["top"]).both()
	(z, w), middle = map(ridge_side, (low, r["top"])), np.array([-45.75, low, 0.0])
	mesh += without_back(facing(loft([[(r["fore"][1], low, z), (hangar_x(low), low, z), (hangar_x(low), low, -z), (r["fore"][1], low, -z)], [(r["fore"][0], r["top"], w), (hangar_x(r["top"]), r["top"], w), (hangar_x(r["top"]), r["top"], -w), (r["fore"][0], r["top"], -w)]], caps=(False, True)), lambda q: q - middle), r["top"])
	return mesh


def without_back(mesh, top):
	# A piece less its faces in the plane of the hangar's after face, which that face covers up to `top`
	keep = [not all(abs(mesh.points[i][0] - hangar_x(mesh.points[i][1])) < 1e-6 and mesh.points[i][1] < top + 1e-6 for i in f) for f in mesh.faces]
	some = lambda values: [v for v, k in zip(values, keep) if k]
	mesh.faces, mesh.paints, mesh.smooth = some(mesh.faces), some(mesh.paints), some(mesh.smooth)
	return mesh


def hangar_face():
	x, y, lean = S["hangar"]
	return Face((x, y, 0), (-1, lean, 0))


def hangar():
	# The hangar's after face with its doorway, and the hangar behind it
	d, face, mesh, low = L["hangar"], hangar_face(), Mesh(), L["after"]["roof"]
	k = KNUCKLE(-47.35)
	low = L["after"]["ridge"]["top"]
	edge_ = [(hangar_x(y), y, wall(hangar_x(y), y)) for y in (k[0], S["deck"], low)]
	z0, z1, y0, y1 = d["door"]
	# the doorway stands on the deck, so it notches the outline rather than piercing it
	door = [(hangar_x(y), y, z) for y, z in ((k[0], z0), (y1, z0), (y1, z1), (k[0], z1))]
	outline = [face.flat(p) for p in edge_] + [face.flat(np.asarray(p) * PORT) for p in edge_[::-1]] + [face.flat(p) for p in door]
	mesh += face.sheet(outline if area(outline) > 0 else outline[::-1], ())
	x1 = hangar_x(y0) + d["depth"]
	top, half = d["ceiling"], d["half"]
	c = [(x1 if fore else hangar_x(y) + 0.01, y, z) for fore in (0, 1) for y in (y0, top) for z in (-half, half)]
	middle = np.array([x1 - 6, 9.0, 0])
	mesh += facing(Mesh().add(c, [(0, 1, 5, 4), (0, 2, 6, 4), (1, 3, 7, 5), (4, 5, 7, 6)], ["deck", "grey", "grey", "grey"]), lambda q: middle - q)
	# the ceiling, open over the doorway into the hollow ridge that the folded door rises into
	over, wide, x2 = d["well"]
	aft_ = lambda y: hangar_x(y) + 0.01
	mesh += facing(Mesh().add([(x2, top, half), (x1, top, half), (x1, top, -half), (x2, top, -half)], [(0, 1, 2, 3)]), lambda q: middle - q)
	for s in (1, -1):
		mesh += facing(Mesh().add([(aft_(top), top, s * wide), (x2, top, s * wide), (x2, top, s * half), (aft_(top), top, s * half)], [(0, 1, 2, 3)]), lambda q: middle - q)
	c = [(x, y, z) for y in (top, over) for x, z in ((aft_(y), -wide), (x2, -wide), (x2, wide), (aft_(y), wide))]
	inner = np.array([(aft_(over) + x2) / 2, (top + over) / 2, 0])
	mesh += facing(Mesh().add(c, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (4, 5, 6, 7)]), lambda q: inner - q)
	return mesh


# --- the bridge, masts and funnels ------------------------------------------

def slab():
	# The foot and the top of the bridge wings' slab to starboard, from her middle aft: a bolted
	# plate crosses each wing's fore corner, and the top falls a little abaft it
	s = L["bridge"]["slab"]
	return [np.array([x, s["low"], z]) for x, z in s["foot"]], [np.array(p, float) for p in s["top"]]


def bridge():
	b, mesh = L["bridge"], Mesh()
	s, h = b["slab"], b["house"]
	foot, top = slab()
	n = len(foot)
	# the wings' slab: its outside, its underside, its bulwark's top, inside and floor
	loops = [whole(foot), whole(top)]
	t = s["wall"]
	inner = whole([(x - (t if i < 3 else -t if i != 4 else 0), y, z - t) for i, (x, y, z) in enumerate(top)])
	low = [a + (b - c) * (1, 0, 1) + (0, s["deck"] - a[1], 0) for a, b, c in zip([lerp(p, q, (s["deck"] - p[1]) / (q[1] - p[1])) for p, q in zip(*loops)], inner, loops[1])]
	m = 2 * n
	walls = lambda k: [(k * m + i, k * m + (i + 1) % m, (k + 1) * m + (i + 1) % m, (k + 1) * m + i) for i in range(m) if i != n - 1]
	c = np.array([21.0, 13.0, 0])
	points = loops[0] + loops[1] + inner + low
	mesh += facing(Mesh().add(points, walls(0)), lambda q: (q - c) * (1, 0, 1))
	mesh += facing(Mesh().add(points, walls(1)), lambda q: UP)
	mesh += facing(Mesh().add(points, walls(2)), lambda q: (c - q) * (1, 0, 1))
	under_ = deck(s["low"], [(x, z) for x, z in s["foot"]], "grey")
	mesh += facing(under_, lambda q: -UP)
	mesh += deck(s["deck"], [(p[0], p[2]) for p in low[:n]])
	# the house: foot to sill, the windows' band, the roof's edge
	back, inner_ = h["back"]
	loops = []
	for y, *p in (h["foot"], h["sill"], h["head"], h["roof"]):   # the after wall leans out as the others do
		loops.append([(x, y, z) for x, z in p] + [(back + p[-1][0] - h["sill"][-1][0], y, inner_ + p[-1][1] - h["sill"][-1][1])])
	mesh += solid(loops, ends=("grey", "deck"))
	return mesh


def silo():
	# The open box round the after silo: its leaning walls, the rim, the wide horns
	# at its after corners, the floor and the low parapet between them
	q, mesh = L["silo"], Mesh()
	(xf, yf, zf, xa, ya, za), (xt, yt, zt, xb, yb, zb) = q["foot"], q["top"]
	fore, thick = q["wall"]
	outer = lambda x: zt + (xt - x) / (xt - xb) * (zb - zt)
	high = lambda x: yt + (xt - x) / (xt - xb) * (yb - yt)
	half = [np.array(p, float) for p in ((xf, yf, zf), (xt, yt, zt), (xb, yb, zb), (xa, ya, za))]
	for side_ in (1, -1):
		mesh += facing(Mesh().add([p * (1, 1, side_) for p in half], [(0, 1, 2, 3)]), lambda c: (0, 0.2, side_))
	mesh += facing(Mesh().add([half[0], half[1], half[1] * PORT, half[0] * PORT], [(0, 1, 2, 3)]), lambda c: (1, 0.2, 0))
	port, starboard, inner, lean = q["horn"]
	floor_ = q["floor"]
	# the rim, round the open well
	horn = lambda x: inner + 0.12 * (x - xb)
	path = [(xb, outer(xb)), (xt, outer(xt)), (xt, -outer(xt)), (xb, -outer(xb)), (xb, -horn(xb)), (port, -horn(port)), (port, thick - outer(port)), (fore, thick - outer(fore)), (fore, outer(fore) - thick), (starboard, outer(starboard) - thick), (starboard, horn(starboard)), (xb, horn(xb))]
	tilt = unit((-(yt - yb) / (xt - xb), 1, 0))
	rim = Face((xb, yb, 0), tilt, (1, 0, 0))
	flat = [rim.flat((x, high(x), z)) for x, z in path]
	mesh += rim.sheet(flat if area(flat) > 0 else flat[::-1], (), "deck")
	well = path[4:]
	back = lambda y: xa + (xb - xa) * (y - ya) / (yb - ya)
	points = [(x if 0 < i < len(well) - 1 else back(h), h, z) for i, (x, z) in enumerate(well) for h in (high(x), floor_)]
	n = len(well)
	middle = np.array([38.5, 9.8, 0])
	mesh += facing(Mesh().add(points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n - 1)], "deck"), lambda c: (0, 0, -c[2]) if abs(c[2]) > 3 and not 34 < c[0] < 36 else middle - c)
	loop = [(back(floor_), -horn(xb))] + [p for p in well[1:-1]] + [(back(floor_), horn(xb))]
	level = Face((0, floor_, 0), UP, (1, 0, 0))
	flat = [level.flat((x, floor_, z)) for x, z in loop]
	b, k = q["block"], 0.2   # open where the cells go down through it, within what holds their blocks up
	holes = [[level.flat((x, floor_, z)) for x, z in ((b["fore"] - k, c - b["half"] + k), (b["fore"] - k, c + b["half"] - k), (b["aft"] + k, c + b["half"] - k), (b["aft"] + k, c - b["half"] + k))] for c in (-b["middle"], b["middle"])]
	mesh += level.sheet(flat if area(flat) > 0 else flat[::-1], holes, "deck")
	# the after face, its head stepped by the parapet
	low, step, z0, z1, deep = q["parapet"]
	face = after_silo()
	edge_ = [(ya, -za), (yb, -zb), (yb, -horn(xb)), (low, -horn(xb)), (low, z0), (step, z0), (step, z1), (low, z1), (low, horn(xb)), (yb, horn(xb)), (yb, zb), (ya, za)]
	flat = [face.flat((back(y), y, z)) for y, z in edge_]
	mesh += face.sheet(flat if area(flat) > 0 else flat[::-1])
	mesh += loft([[(back(step) - 0.0, y, z0), (deep, y, z0), (deep, y, z1), (back(step), y, z1)] for y in (low - 0.02, step)], ends=("deck", "deck"), paint="deck")
	return mesh


def after_silo():
	(_, _, _, xa, ya, _), (_, _, _, xb, yb, _) = L["silo"]["foot"], L["silo"]["top"]
	return Face((xa, ya, 0), (-1, (xb - xa) / (yb - ya), 0))


def octagon(level):
	y, a, b, c, d = level
	return whole([(p[0], y, p[1]) for p in (a, b, c, d)])


def mast():
	m, mesh = L["mast"], Mesh()
	levels = m["levels"][::-1]
	away = lambda c: np.array([c[0] - m["dome"]["at"], 0.0, c[2]])
	# her three after faces are black above the yards
	k = next(i for i, v in enumerate(levels) if v[0] > m["black"])
	a, b, t = levels[k - 1], levels[k], (m["black"] - levels[k - 1][0]) / (levels[k][0] - levels[k - 1][0])
	meet = [m["black"]] + [lerp(np.array(p), np.array(q), t) for p, q in zip(a[1:], b[1:])]
	mesh += facing(loft([octagon(v) for v in levels[:k] + [meet]], caps=(False, False)), away)
	mesh += facing(loft([octagon(v) for v in [meet] + levels[k:]], ["black" if i in (2, 3, 4) else "grey" for i in range(8)], caps=(False, False)), away)
	mesh += facing(deck(levels[0][0], levels[0][1:], "grey"), lambda c: -UP)   # its foot's lip over the house
	(yt, f1, a1, z1), (yb, f0, a0, z0) = m["house"]["top"], m["house"]["foot"]
	mesh += solid([[(f0, yb, z0), (a0, yb, z0)], [(f1, yt, z1), (a1, yt, z1)]], ends=("grey", "deck"))
	# its roof slopes up from the eight corners to the collar Sampson's ball turns on
	x, (foot, head, r) = m["dome"]["at"], m["dome"]["collar"]
	rim = np.array(octagon(levels[-1]))
	ways = sorted({round(math.atan2(p[2], p[0] - x), 9) for p in rim} | {round(2 * math.pi * k / 40 - math.pi, 9) for k in range(40)})
	edge = []
	for t in ways:
		d, far = np.array([math.cos(t), math.sin(t)]), []
		for a, b in zip(rim, np.roll(rim, -1, axis=0)):
			p, q = a[[0, 2]] - (x, 0), b[[0, 2]] - a[[0, 2]]
			across = d[0] * q[1] - d[1] * q[0]
			if abs(across) > 1e-9:
				along, part = (p[0] * q[1] - p[1] * q[0]) / across, (p[0] * d[1] - p[1] * d[0]) / across
				if along > 0 and -1e-6 <= part <= 1 + 1e-6:
					far.append(along)
		edge.append((x + d[0] * far[0], rim[0][1], d[1] * far[0]))
	ring = lambda y: [(x + r * math.cos(t), y, r * math.sin(t)) for t in ways]
	mesh += facing(loft([edge, ring(foot)], caps=(False, False)) + loft([ring(foot - 0.02), ring(head)], "radome", True, caps=(False, False)), away)
	mesh += facing(lathe((x, 0, 0), UP, [(head - 0.01, r - 0.01), (head, 0)], 40, "radome"), lambda c: UP)
	return mesh


def funnel():
	f, mesh = L["funnel"], Mesh()
	loop = lambda q: [(x, y, z) for x, y, z in q]
	mesh += solid([loop(f["foot"]), loop(f["top"])], ends=("grey", "deck"))
	(yt, a1, b1, z1), (yb, a0, b0, z0) = f["base"]["top"], f["base"]["foot"]
	mesh += solid([[(a0, yb, z0), (b0, yb, z0)], [(a1, yt, z1), (b1, yt, z1)]], ends=("grey", "deck"))
	return mesh


def middle_end(key, y):
	# Where the middle house's fore or after wall stands at a height
	level, x, lean = L["middle"]["house"][key]
	return x + lean * (y - level) * (1 if key == "aft" else -1)


def middle_side(x, y):
	# How far out the middle house's side stands: it leans in as it rises, and the house widens toward the stern
	(level, z, lean), (ahead, toe) = L["middle"]["house"]["side"], L["middle"]["house"]["toe"]
	return z - lean * (y - level) + toe * (ahead - x)


def middle():
	m, mesh = L["middle"], Mesh()
	h = m["house"]
	corner = lambda x, y: (x, y, middle_side(x, y))
	low, high = h["low"], h["high"]
	q = lambda y: [corner(middle_end("fore", y), y), corner(middle_end("aft", y), y)]
	mesh += solid([q(h["side"][0]), q(low)], ends=("grey", "deck"))
	outer, inner, centre = h["step"]
	loops = []
	for t in (0, 0.12, 0.3, 0.6, 1.0):
		y, back = low + h["fillet"] * t, h["fillet"] * (1 - math.sqrt(1 - (1 - t) ** 2))
		loops.append((y, back))
	loops.append((high, 0.0))
	mesh += solid([[corner(middle_end("fore", y), y), corner(outer - b, y), (outer - b, y, inner), (centre - b, y, inner)] for y, b in loops], ends=("grey", "deck"))
	q = lambda v: [(v[1], v[0], v[3]), (v[2], v[0], v[3])]
	p = m["pole"]
	# its foot runs out onto the roof in a curve, but for its fore side, which stands on the house's front
	(foot, black), r = (p["foot"], p["black"]), p["flare"]
	rows = []
	for t in (0, 0.12, 0.3, 0.6, 1.0):
		y, b = foot[0] + (high + r - foot[0]) * t, r * (1 - math.sqrt(1 - (1 - t) ** 2))
		f, a, z = (lerp(foot[i], black[i], (y - foot[0]) / (black[0] - foot[0])) for i in (1, 2, 3))
		rows.append([(f, y, z + b), (a - b, y, z + b)])
	mesh += solid(rows + [q(black)])
	mesh += solid([q(p["black"]), q(p["top"])], "black")
	return mesh


def after():
	a, mesh = L["after"], Mesh()
	yt, f1, b1, z1, w1 = a["tower"]["top"]
	yb, f0, b0, z0, w0 = a["tower"]["foot"]
	t = (a["black"] - yb) / (yt - yb)   # its after face is black above the uptakes
	meet = [(lerp(f0, f1, t), a["black"], lerp(z0, z1, t)), (lerp(b0, b1, t), a["black"], lerp(w0, w1, t))]
	out = lambda c: (c[0] - (f1 + b1) / 2, 0.0, c[2])
	mesh += facing(loft([whole([(f0, yb, z0), (b0, yb, w0)]), whole(meet)], caps=(False, False)), out)
	mesh += facing(loft([whole(meet), whole([(f1, yt, z1), (b1, yt, w1)])], ["grey", "black", "grey", "grey"], caps=(False, False)), out)
	mesh += facing(Mesh().add(whole([(f1, yt, z1), (b1, yt, w1)]), [(0, 1, 2, 3)], "deck"), lambda c: UP)
	yt, f1, b1, z1, w1 = a["uptake"]["top"]
	yb, f0, b0, z0, w0 = a["uptake"]["foot"]
	mesh += solid([[(f0, yb, z0), (b0, yb, w0)], [(f1, yt, z1), (b1, yt, w1)]], ends=("grey", "black"))
	return mesh


def parts():
	# Every node: (its mesh in the ship's axes, its parent, its hinge)
	house = Mesh()
	for make in (silo, sides, stubs, hangar, bridge, mast, funnel, middle, after):
		house += make()
	return {"hull": (hull(), None, (0, 0, 0)), "decks": (decks(), "hull", (0, 0, 0)), "house": (house, "hull", (0, 0, 0))}


if __name__ == "__main__":
	print(f"displacement {displacement():.0f} t")
