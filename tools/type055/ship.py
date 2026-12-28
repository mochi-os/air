# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Type 055's geometry from facts.json, in the ship's axes, without Blender:
# parts() gives every node of the model as (mesh in the ship's axes, parent,
# hinge), which build.py makes into objects and look.py lays over the photos.
import functools
import json
import math
from pathlib import Path

import numpy as np

from shape import (Face, Mesh, UP, area, basis, between, box, dome, ellipse, faired, inset, lathe, loft, monotone, pierced,
	plate, prism, rail, raised, rectangle, rounded, sweep, tube, turn, unit)

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())
L = FACTS["layout"]
PORT = np.array([1.0, 1.0, -1.0])
STEP = 1.0   # metres between the hull's sections
TIP, KNOSE = L["hull"]["knuckle"][0][0], L["hull"]["knuckle"][0][1]   # where the knuckle meets the plate rolled round the stem, and how high
# The openings in her side, the boats' behind roller shutters and the torpedoes' behind a plate: [aft, foot, fore, head, corner's radius, depth]
BAYS = {"boat": (*L["panels"]["boat"], L["bays"]["boat"]["round"], L["bays"]["boat"]["depth"]), "torpedo": (*L["panels"]["torpedo"], L["bays"]["torpedo"]["round"], L["bays"]["torpedo"]["depth"])}


def line(knots):
	# A straight run between the knots [(x, value)], level past the ends
	k = np.array(sorted(knots), float)
	return lambda x: float(np.interp(x, k[:, 0], k[:, 1]))


# --- the hull's lines -------------------------------------------------------

def lines():
	h = L["hull"]
	knuckle = monotone(faired(h["knuckle"], 0.03, held=(TIP, 87, -89.05)))
	gunwale = monotone(faired(h["gunwale"], 0.02, held=(87.5, 28)))
	boot = monotone([(x, z) for x, z in faired(h["boot"]["beam"], 0.05, held=(h["boot"]["beam"][0][0],))])
	stem = monotone([(y, x) for y, x in h["stem"]])
	return knuckle, gunwale, boot, stem


def kept(f):
	# The same line, each value worked out once
	known = {}

	def value(x):
		x = round(float(x), 6)
		if x not in known:
			known[x] = f(x)
		return known[x]
	return value


KNUCKLE, GUNWALE, BOOT, STEM = map(kept, lines())
PLATE = kept(monotone(L["hull"]["plate"]["edge"]))   # the stem's plate, by height: how far aft of the stem its welds run, and their half-breadth
CAP = L["hull"]["plate"]["cap"]
BLUNT = kept(monotone(L["hull"]["plate"]["blunt"]))
LEAN = line(L["hull"]["lean"])
BOW = L["decks"]["bow"][0]
FORE = 28.0   # the foredeck's edge is its own line ahead of this, the side's plane aft of it
EASE = L["hull"]["ease"]   # where that plane starts to turn toward the edge line's lean


def side(x, y):
	# The half-breadth of the hull's side above the knuckle
	k = KNUCKLE(x)
	if x >= FORE:
		g = GUNWALE(min(x, BOW))
		return k[1] + (g[1] - k[1]) * (y - k[0]) / max(0.05, g[0] - k[0])
	lean = LEAN(x)
	if x > EASE:
		# to the edge line's own lean at FORE
		k0, g0 = KNUCKLE(FORE), GUNWALE(FORE)
		t = (x - EASE) / (FORE - EASE)
		lean += ((k0[1] - g0[1]) / (g0[0] - k0[0]) - LEAN(FORE)) * t * t * (3 - 2 * t)
	return k[1] - lean * (y - k[0])


def crease(y):
	# Where at a height the weld between the stem's plate and the side runs
	return STEM(y) - PLATE(y)[0]


def crease_height(x):
	# The height at which that weld crosses x, above its foot
	low, high = -3.0, KNOSE
	for _ in range(40):
		m = (low + high) / 2
		low, high = (m, high) if crease(m) < x else (low, m)
	return (low + high) / 2


@functools.lru_cache(None)
def nose(y, steps=32):
	# The stem's plate at a height, from the stem to its weld to starboard, as points (how far aft of the stem, half-breadth): a
	# conic that crosses the stem square and runs into the side's plating without a corner, but low down, where that would
	# leave the stem sharp, at a slight one
	back, wide = PLATE(y)
	aft = max(y, BOOTED)
	lean = (flare(crease(aft) - 0.3, aft) - PLATE(aft)[1]) / 0.3
	before = max(BLUNT(y) * wide, wide - lean * back)
	t, w = np.linspace(0, 1, steps + 1), L["hull"]["plate"]["full"]
	share = (1 - t) ** 2 + 2 * w * t * (1 - t) + t * t
	return np.stack([t * t * back / share, (2 * w * t * (1 - t) * before + t * t * wide) / share], 1)


KEEL = kept(monotone(L["below"]["keel"]))
FORM = kept(monotone(L["below"]["form"]))
BOOTED = L["hull"]["boot"]["height"]


FOREFOOT = crease(BOOTED)   # where the boot top meets the stem's plate
HEEL = L["hull"]["stem"][-1][1]   # where the stem's profile runs into the bow dome


def floor(x):
	# The height of the hull's lowest line at a station
	return crease_height(x) if x > HEEL else KEEL(x)


def fan(x, y):
	# Near the bow, the half-breadth by the distance aft of the plate's weld at that
	# height: the boot top's own waterline low down, the knuckle's at the top
	d = max(0.0, crease(y) - x)
	s = (y - BOOTED) / (KNOSE - BOOTED)
	return PLATE(y)[1] + (1 - s) * (BOOT(FOREFOOT - d) - BOOT(FOREFOOT)) + s * (KNUCKLE(TIP - d)[1] - KNUCKLE(TIP)[1])


def flare(x, y):
	# The half-breadth between the boot top and the knuckle: straight, and
	# fanned round the stem toward the bow so that no crease runs up from it
	if x > crease(min(y, KNOSE)) + 1e-6:
		# on the stem's plate, ahead of its weld
		return float(np.interp(STEM(y) - x, *nose(round(float(min(y, KNOSE)), 6)).T, left=0.0))
	k = KNUCKLE(x)
	low = crease_height(x) if x > FOREFOOT else BOOTED
	t = (y - low) / (k[0] - low)
	straight = BOOT(x) + (k[1] - BOOT(x)) * t if x <= FOREFOOT else 0.0
	if x <= 48:
		return straight
	foot = BOOT(x) if x <= FOREFOOT else PLATE(low)[1]
	fanned = fan(x, y) + t * (k[1] - fan(x, k[0])) + (1 - t) * (foot - fan(x, low))
	w = min(1.0, (x - 48) / 24)
	w = w * w * (3 - 2 * w) if x <= FOREFOOT else 1.0
	return straight + (fanned - straight) * w


def ports(way):
	# The mooring ports down one side (1 starboard, -1 port), [x, y, lean]: the foremost stands further aft to port
	o = L["openings"]
	return [o["square"][0] if way > 0 else o["port"], *o["square"][1:]]


def bolster(turns):
	# The cone the port anchor lies against: its foot on the plating and the ring at its end, a point of each by the turn
	# from forward up, and the ring's middle and the way it faces
	b = L["anchor"]["bolster"]
	(x, y), (fore, up), lies = b["foot"]["middle"], b["foot"]["half"], b["foot"]["turn"]
	lean = math.cos(math.atan(flare(x, y + 0.5) - flare(x, y - 0.5)))
	middle, n = np.array(b["ring"]["middle"], float), unit(b["ring"]["facing"])
	aft = unit(np.cross(UP, n))
	rise, foot, ring = np.cross(n, aft), [], []
	for t in turns:
		reach = fore * up / math.hypot(up * math.cos(t - lies), fore * math.sin(t - lies))
		a, h = x + reach * math.cos(t), y + reach * math.sin(t) * lean
		foot.append(np.array([a, h, -flare(a, h)]))
		ring.append(middle + b["ring"]["radius"] * (rise * math.sin(t) - aft * math.cos(t)))
	return foot, ring, middle, n


def anchor(name):
	# Where the bower on the stem or to port stands: its middle, and its ways as columns: along the crown, the flukes, through it
	a = L["anchor"][name]
	c = unit(a["across"])
	through = unit(np.cross(c, a["flukes"]))
	return np.array(a["middle"], float), np.stack([c, np.cross(through, c), through], 1)


def under(x, y):
	# The half-breadth below the boot top
	keel, (p, q) = floor(x), FORM(x)
	t = min(1.0, max(0.0, (y - keel) / (BOOTED - keel)))
	return BOOT(x) * (1 - (1 - t) ** p) ** (1 / q)


STRAKES = 16   # strips of the hull between the knuckle and the boot top: her flare curves up her side
ROWS = 14   # rings of the hull between the boot top and the keel


def section(x):
	# One side of the hull at a station, from the knuckle to the keel, as (y, z)
	k = KNUCKLE(x)
	foot = crease_height(x) if x > FOREFOOT else BOOTED
	upper = [(k[0] + (foot - k[0]) * t, flare(x, k[0] + (foot - k[0]) * t)) for t in np.linspace(0, 1, STRAKES + 1)]
	if x > FOREFOOT:
		return upper
	keel = floor(x)
	lower = []
	for i in range(1, ROWS + 1):
		# closer together toward the keel, where the bilge turns
		t = 1 - (1 - i / ROWS) ** 1.25
		y = BOOTED + (keel - BOOTED) * t
		lower.append((y, max(PLATE(y)[1] if x > 40 else 0.12, under(x, y))))
	return upper + lower


def transom_x(y):
	t = L["hull"]["transom"]
	return line([(p[1], p[0]) for p in (t["deck"], t["knuckle"], t["boot"], t["foot"])])(y)


def displacement():
	# Tonnes at the waterline, by the sections
	xs = np.linspace(-87.5, 78.4, 160)
	areas = []
	for x in xs:
		keel = KEEL(x)
		ys = np.linspace(keel, 0, 60)
		areas.append(2 * np.trapezoid([under(x, y) for y in ys], ys))
	return float(np.trapezoid(areas, xs)) * 1.025


# --- hull -------------------------------------------------------------------

def top_line():
	# The wall's upper edge, as knots from forward aft. Where it runs up beside a
	# slanting bulkhead it ends in that bulkhead's own corner
	if not TOP:
		k, y1, slope = L["after"]["diagonal"]
		quarter = lambda y: meet(-41.0, lambda x: side(x, y), lambda z: -k - slope * (y - y1) - z)
		for x, y in L["hull"]["top"]:
			if x > 0 and y > WING["sweep"]:
				x = hull_corner(y, F["fore"], 1, 0.0)[0] + ahead(y)
			elif -9 < x < 0 and y > 10:
				x = hull_corner(y, F["waist"], -1, 0.0)[0]
			elif -42 < x < -41 and y > 11.3:
				# (below the roof the plating runs on ahead of the corner, a curved web)
				x = quarter(y)
			TOP.append((float(x), y))
	return TOP


TOP = []
WING = L["hull"]["wing"]


def ahead(y):
	# How far the wall's edge stands ahead of the slanting face's corner: it flares out down to the free edge's square top
	return WING["ahead"] * min(1.0, max(0.0, (WING["flare"] - y) / (WING["flare"] - WING["top"]))) ** 2


def wall_top(x):
	# How high the wall stands at x
	top = top_line()
	return float(np.interp(-x, [-a for a, _ in top], [b for _, b in top]))


def facing(mesh, way):
	# An open skin's faces, each turned toward way(its middle)
	for i, f in enumerate(mesh.faces):
		p = [mesh.points[k] for k in f]
		n = sum(np.cross(p[k] - p[0], p[k + 1] - p[0]) for k in range(1, len(p) - 1))
		if n @ np.asarray(way(sum(p) / len(p)), float) < 0:
			mesh.faces[i] = f[::-1]
	return mesh


def inside(c):
	# Outward from the hull's middle line, to starboard
	return (0.15 if c[0] > 40 else 0, c[1] - 6 if c[1] < 0 else (0.6 if c[1] > 8.6 and c[0] > 80 else 0), 3 + abs(c[2]))


def gunwale(x):
	# The foredeck's edge, and ahead of it the ridge of the cap down to the tip
	if x <= BOW:
		return GUNWALE(x)
	s, g = (90 - x) / (90 - BOW), GUNWALE(BOW)
	return np.array([KNOSE + (g[0] - KNOSE) * s, g[1] * s])


def prow(y, share):
	# A point of the plate rolled round the stem: `share` of the way round from the stem, 1 its weld to starboard, -1 to port
	way = nose(round(float(y), 6))
	back, wide = (float(np.interp(abs(share), np.linspace(0, 1, len(way)), v)) for v in way.T)
	return np.array([STEM(y) - back, y, math.copysign(wide, share) if share else 0.0])


def columns():
	# The stations of the hull's wall, from forward aft. The last lies on the transom, which leans, and none just ahead
	# of it, which would land there too
	xs = {x for x, _ in top_line()} | {float(x) for x in np.arange(-89, FORE, STEP)} | {FORE} | {x for b in BAYS.values() for x in (b[0], b[2])}
	return sorted((x for x in xs if not -89.95 < x < -88.9), reverse=True)


def brim(x, y):
	# How far out a deck runs at x: to the inner edge of the wall's rim, straight from one of the wall's stations to the next
	xs = columns()[::-1]
	k = min(max(int(np.searchsorted(xs, x)), 1), len(xs) - 1)
	return float(np.interp(x, xs[k - 1:k + 1], [side(max(c, -89.05), y) - WALL for c in xs[k - 1:k + 1]]))


def hull():
	mesh = Mesh()
	t = L["hull"]["transom"]
	top = top_line()
	# below the knuckle: rings from the stem to the transom
	stations = sorted({FOREFOOT, 78.25, 78.05, 78.0, 77.93, 77.895, 77.877, 77.872, HEEL, 77.6, 77.3} | {float(x) for x in np.arange(-87, 78, STEP)}, reverse=True)
	rings = []
	for x in stations:
		rings.append([(x, y, z) for y, z in section(x)])
	# the last ring lies on the transom, which leans
	last = [(transom_x(y), y, z) for y, z in section(-89.05)]
	rings.append(last)
	n = len(rings[0])
	points = [p for ring in rings for p in ring]
	faces, paints = [], []
	for i in range(len(rings) - 1):
		for j in range(n - 1):
			faces.append((i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j))
			paints.append("grey" if j < STRAKES else "antifouling")
	half = facing(Mesh().add(points, faces, paints, True), inside)
	# ahead of the forefoot: the flare down to the weld along the stem's plate
	bow = [TIP] + sorted({CAP} | {float(x) for x in np.arange(89, FOREFOOT + 0.2, -0.5)}, reverse=True) + [FOREFOOT]
	rows, points = STRAKES + 1, []
	for x in bow:
		points += [(x, y, z) for y, z in (section(x)[:rows] if x < TIP else [tuple(KNUCKLE(TIP))] * rows)]
	faces = [(i * rows + j, i * rows + j + 1, (i + 1) * rows + j + 1, (i + 1) * rows + j) for i in range(1, len(bow) - 1) for j in range(rows - 1)]
	half += facing(Mesh().add(points, faces, "grey", True).add([points[0]] + points[rows:2 * rows], [(0, j + 1, j + 2) for j in range(rows - 1)], "grey", True), inside)
	# the foredeck's plating, the knuckle to the gunwale, ahead of which its weld to the cap comes down to the tip
	xs = [x for x in bow[1:] if x >= CAP] + [float(x) for x in np.arange(math.ceil(CAP) - 1, FORE - 0.5, -STEP)]
	points = [(TIP, *KNUCKLE(TIP))]
	for x in xs:
		k, g = KNUCKLE(x), GUNWALE(CAP) + (KNUCKLE(TIP) - GUNWALE(CAP)) * max(0.0, (x - CAP) / (TIP - CAP))
		g = g if x >= CAP else GUNWALE(x)
		points += [(x, k[0], k[1]), (x, g[0], g[1])]
	faces = [(0, 1, 2)] + [(2 * i + 1, 2 * i + 3, 2 * i + 4, 2 * i + 2) for i in range(len(xs) - 1)]
	half += facing(Mesh().add(points, faces, "grey", True), inside)
	# the wall from the foredeck to the transom, up to its cut edge
	xs = columns()
	height, sweep_ = wall_top, max(x for x, y in top if y > WING["flare"] - 0.01)
	outer, inner = [], []
	for x in xs:
		k, y = KNUCKLE(max(x, -89.05)), height(x)
		foot = (x, k[0], k[1]) if x > -88.9 else (transom_x(k[0]), k[0], k[1])
		levels = [k[0] + (y - k[0]) * s for s in (1 / 3, 2 / 3, 1)]
		for b in BAYS.values():
			if b[0] - 1e-6 <= x <= b[2] + 1e-6:
				levels[:2] = b[1], b[3]
		outer.append([foot] + [((x if x > -88.9 else transom_x(v)), v, side(max(x, -89.05), v)) for v in levels])
		inner.append([(p[0], p[1], p[2] - 0.14) for p in outer[-1]])
	# the plating lies against the transom at its end
	n = 4
	points = [p for column in outer for p in column]
	bay = lambda i: any(b[0] - 1e-6 <= xs[i + 1] and xs[i] <= b[2] + 1e-6 for b in BAYS.values())
	faces = [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1) for i in range(len(xs) - 1) for j in range(n - 1) if j != 1 or not bay(i)]
	half += facing(Mesh().add(points, faces, "grey", True), inside)
	# the bays' rounded corners, filled in
	for x0, y0, x1, y1, radius, _ in BAYS.values():
		if radius:
			for x, y, h, v in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x1, y1, -1, -1), (x0, y1, 1, -1)):
				arc = [(x + h * radius * (1 - math.sin(t)), y + v * radius * (1 - math.cos(t))) for t in np.linspace(0, math.pi / 2, 7)]
				fan = [(a, b, side(a, b)) for a, b in [(x, y)] + arc]
				half += facing(Mesh().add(fan, [(0, k, k + 1) for k in range(1, 7)], "grey"), inside)
	# its thickness where it stands free: a rim, and the inside
	low = lambda x: (L["decks"]["waist"] if x > -52 else L["decks"]["flight"]) - 0.05
	points, faces = [], []
	for column, x in zip(outer, xs):
		o = np.array(column[-1])
		# beside a slanting bulkhead the rim runs on in that bulkhead's plane
		lies = 1 if x > 0 and WING["flare"] - 0.01 < o[1] else -1 if -9 < x < 0 and 10 < o[1] else 1 if -42 < x < -41 and 11.3 < o[1] else 0
		lip = o + (lies * (WALL + 0.02) - 0.004 * lies, -0.004 * abs(lies), -WALL - (0.02 if lies else 0))
		if -63.3 < x < -62 and o[1] > 7:
			# down the hangar's leaning after face it laps over that face's edge
			hx, hy, lean = L["after"]["hangar"]
			lip = np.array([hx + lean * (hy - o[1]) - 0.004, o[1], o[2] - WALL - 0.02])
		points += [o, lip, (o[0], min(low(x), o[1] - 0.01), side(max(x, -89.05), low(x)) - 0.14)]
	rims = [(3 * i, 3 * i + 3, 3 * i + 4, 3 * i + 1) for i in range(len(xs) - 1) if xs[i] <= sweep_]
	# (up the slanting bulkhead abaft the waist house it runs on till the house hides it)
	free = lambda i: max(height(xs[i]), height(xs[i + 1])) < (12.5 if -12 < xs[i] < -5 or -45 < xs[i] < -38 else 8.8 if xs[i] > -50 else 11.0)
	faces = [(3 * i + 1, 3 * i + 4, 3 * i + 5, 3 * i + 2) for i in range(len(xs) - 1) if free(i) and xs[i] <= sweep_]
	half += facing(Mesh().add(points, rims, "grey"), lambda c: (0, 1, 0))
	half += facing(Mesh().add(points, faces, "grey"), lambda c: (0, 0, -1))
	# the foredeck's edge: the plating's lip, its dark inner face, the waterway to the
	# deck; it runs on under the bridge front, up the wing's sweep and along the wall's
	# free edge ahead of the slanting face, black where that flares out
	lip = [float(x) for x in np.arange(math.ceil(BOW - 2), FORE + 0.5, -STEP)] + [x for x in xs if sweep_ <= x <= FORE]
	points = []
	for x in lip:
		(y, z), (inner_, floor, _) = gunwale(x) if x >= FORE else (height(x), side(x, height(x))), fore_section(x)
		thick = 0.02 if x < FORE and y > WING["sweep"] else float(np.interp(x, [24.5, 26.4], [WING["thick"], 0.03]))
		foot = z if x >= FORE else side(x, floor)
		points += [(x, y, z), (x, y, z - thick), (x, floor, foot - thick - 0.005), (x, floor, inner_)] if x < BOW - 2 else [(x, y, z)] * 4
	strip = lambda k: [(4 * i + k, 4 * i + 4 + k, 4 * i + 5 + k, 4 * i + 1 + k) for i in range(len(lip) - 1)]
	black = lambda x: x < FORE and height(x) > WING["top"] - 0.01
	half += facing(Mesh().add(points, strip(0), ["black" if black(x) else "grey" for x in lip[1:]]), lambda c: (0, 1, 0))
	half += facing(Mesh().add(points, strip(1), ["deck" if x > FORE else "black" if black(x) else "grey" for x in lip[1:]]), lambda c: (0, 0, -1))
	half += facing(Mesh().add(points, strip(2), "deck"), lambda c: (0, 1, 0))
	# the slanting face's own plating, out to that edge's inside, and the flat bar that thickens the edge
	at = lambda y: np.array(hull_corner(y, F["fore"], 1, 0.0))
	points = [q for y in np.linspace(WING["flare"] + 0.01, 8.3, 7) for q in (at(y) + (0.001, 0, -0.005), at(y) + (WALL + 0.016, 0, -WALL - 0.02))]
	half += facing(Mesh().add(points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(6)], "grey"), lambda c: (1, 0, 1))
	t = WING["thick"] + 0.002
	half += loft([[at(y) + (d, 0, -k) for d, k in ((0, 0.004), (0, t), (WING["ahead"] + 0.008, t), (WING["ahead"] + 0.008, 0.004))] for y in (WING["sweep"], WING["top"])], "grey")
	mesh += half
	mesh += half.mirrored()
	# the plate rolled round the stem between its welds; below the boot top it closes the rings' own feet, down to where the
	# keel plate takes over
	round_ = np.linspace(1, -1, 17)
	ys = [KNOSE] + [crease_height(x) for x in bow[1:-1]] + [BOOTED] + [ring[-1][1] for ring in rings if HEEL - 1e-6 <= ring[-1][0] < FOREFOOT - 1e-6]
	points, n = [prow(y, s) for y in ys for s in round_], len(round_)
	faces = [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j) for i in range(len(ys) - 1) for j in range(n - 1)]
	mesh += facing(Mesh().add(points, faces, ["grey" if ys[f[0] // n] > BOOTED + 0.01 else "antifouling" for f in faces], True), lambda c: (1, -0.3, 4 * c[2]))
	# and the cap over its tip, from there up to the deck's edge
	head = [(x, *gunwale(x)) for x in np.linspace(CAP, BOW, 6)]
	head += [(BOW, head[-1][1], head[-1][2] * s) for s in (2 / 3, 1 / 3)]
	head = whole(head + [(BOW, head[-1][1], 0.0)])
	del head[n // 2]
	faces = [(j, j + 1, n + j + 1, n + j) for j in range(n - 1)]
	mesh += facing(Mesh().add([prow(KNOSE, s) for s in round_] + head, faces, "grey", True), lambda c: (1, 2, 3 * c[2]))
	# the keel plate and the transom
	keel = [p[-1] for p in rings if p[-1][0] <= HEEL]
	points = [q for p in keel for q in (p, (p[0], p[1], -p[2]))]
	mesh += facing(Mesh().add(points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(keel) - 1)], "antifouling", True), lambda c: (0, -1, 0))
	mesh += transom([p for p in last])
	return mesh


def transom(last):
	# The flat stern, its leaning plates above and below the knuckle, holes and all
	mesh, o = Mesh(), L["openings"]["transom"]
	t = L["hull"]["transom"]
	normal = unit((-(t["deck"][1] - t["knuckle"][1]), 0, 0) + np.array([0, t["knuckle"][0] - t["deck"][0], 0]) * -1)
	face = Face((t["knuckle"][0], t["knuckle"][1], 0), normal)
	slope = math.hypot(t["deck"][0] - t["knuckle"][0], t["deck"][1] - t["knuckle"][1]) / (t["deck"][1] - t["knuckle"][1])
	v = lambda y: (y - t["knuckle"][1]) * slope
	k, d = KNUCKLE(-89.05)[1], side(-89.05, t["deck"][1])
	# seen from astern starboard lies to the right
	right = float(face.right[2])
	holes, leads = [], []
	for z, y in o["square"]:
		w, h = o["size"]
		holes.append(rectangle((z - w / 2) * right, v(y) - h / 2, (z + w / 2) * right, v(y) + h / 2, 0.08, 3))
	for z, y in o["oval"]:
		w, h = o["chock"]
		leads.append(rectangle(z * right - w / 2 + 0.13, v(y) - h / 2 + 0.13, z * right + w / 2 - 0.13, v(y) + h / 2 - 0.13, h / 2 - 0.131, 12))
	cut = v(t["knuckle"][1] + 0.0)
	z0, y0, z1, y1 = o["hatch"]
	hatch = inset(rectangle(z0 * right, v(y0), z1 * right, v(y1), 0.18), 0.04)   # its leaf and frame cover it (fittings.py)
	# up her sides by the wall's own points
	low = KNUCKLE(-89.05)[0]
	rise = [(side(-89.05, y), v(y)) for y in (low + (t["deck"][1] - low) * s for s in (1 / 3, 2 / 3))]
	upper = [(-k, cut), (k, cut), *rise, (d, v(t["deck"][1])), (-d, v(t["deck"][1])), *[(-z, h) for z, h in rise[::-1]]]
	mesh += face.sheet(upper, [h for h in holes + leads + [hatch] if min(q[1] for q in h) > cut + 0.02])
	for k, h in enumerate(holes + leads):
		if min(q[1] for q in h) <= cut + 0.02:
			raise ValueError("a stern opening crosses the knuckle")
		mesh += face.recess(h, 0.5, "grey" if k < len(holes) else "dark")
	for h in holes:
		mesh += face.ring(inset(h, -0.05), h, 0.035)
	# below the knuckle: down to the boot top, then to the foot
	below = [p for p in last if p[1] <= t["knuckle"][1] + 1e-6]
	points = [q for p in below for q in (p, (p[0], p[1], -p[2]))]
	mesh += facing(Mesh().add(points, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(len(below) - 1)], ["grey" if below[i][1] > BOOTED + 0.01 else "antifouling" for i in range(len(below) - 1)]), lambda c: (-1, 0, 0))
	return mesh


# --- decks and deckhouses ---------------------------------------------------

F = L["front"]
WALL = 0.14   # the hull's plating where it stands above a deck


def whole(half):
	# A loop given for the starboard side from forward aft, closed round to port
	return [np.asarray(p, float) for p in half] + [np.asarray(p, float) * PORT for p in half[::-1]]


def solid(halves, paint="grey", ends=None):
	return loft([whole(h) for h in halves], paint, ends=ends)


def fore_section(x):
	# The foredeck across her at x: how far out its plating runs, its height there, its crown's height
	d, inner = L["decks"], x < BOW - 2
	g = gunwale(x) if x >= FORE else np.array([float(np.interp(x, [22, FORE], [8.4, 8.45])), side(x, 8.45)])
	z = max(0.001, g[1] - (WALL if inner else 0.0))
	drop = d["lip"] if inner else 0.0
	return z, g[0] - drop, g[0] - (0.02 if inner else 0.0) + d["camber"] * min(1, z / 8)


def foredeck(x, z):
	# The height of the foredeck's plating
	out, edge, crown = fore_section(x)
	return float(np.interp(abs(z) / out, [0, 0.5, 1], [crown, edge + (crown - edge) * 0.75, edge]))


def waist(z):
	# The waist deck's height at a distance from her middle line
	return L["decks"]["waist"] + L["decks"]["crown"] * (1 - (z / 9.55) ** 2)


def decks():
	d, mesh = L["decks"], Mesh()
	# the foredeck, cambered, from the cap to under the bridge front
	xs = [float(x) for x in np.linspace(BOW, CAP, 6)] + [float(x) for x in np.arange(math.ceil(CAP) - 1, 23, -STEP)]
	points = []
	for x in xs:
		z, y, crown = fore_section(x)
		half_ = y + (crown - y) * 0.75
		points += [(x, y, z), (x, half_, z / 2), (x, crown, 0), (x, half_, -z / 2), (x, y, -z)]
	faces = [(5 * i + j, 5 * i + j + 1, 5 * i + j + 6, 5 * i + j + 5) for i in range(len(xs) - 1) for j in range(4)]
	paints = ["grey" if xs[f[0] // 5] > BOW - 2 else "deck" for f in faces]
	mesh += facing(Mesh().add(points, faces, paints), lambda c: (0, 1, 0))
	for y, x0, x1 in ((d["waist"], -5.0, -43.0), (d["flight"], L["after"]["hangar"][0] + L["after"]["hangar"][2] * (L["after"]["hangar"][1] - d["flight"]) + 0.01, -89.99)):
		xs = sorted({x0, x1} | {x for x in columns() if x1 < x < x0}, reverse=True)
		across = np.linspace(1, -1, 9 if y == d["waist"] else 2)
		n, points = len(across), []
		for x in xs:
			x = max(x, -90 + WALL)
			wide = brim(x, y)
			points += [(x, waist(wide * t) if n > 2 else y, wide * t) for t in across]
		mesh += facing(Mesh().add(points, [(n * i + j, n * i + j + 1, n * i + n + j + 1, n * i + n + j) for i in range(len(xs) - 1) for j in range(n - 1)], "deck"), lambda c: (0, 1, 0))
	# the flight deck's after edge
	(x0, z0), (x1, z1) = ((x, brim(x, d["flight"])) for x in (-90 + WALL, -90))
	mesh += facing(Mesh().add([(x0, d["flight"], z0), (x0, d["flight"], -z0), (x1, d["flight"], -z1), (x1, d["flight"], z1)], [(0, 1, 2, 3)], "grey"), lambda c: (0, 1, 0))
	return mesh


def bridge_x(y):
	return F["bridge"][1] - F["bridge"][0] * y


def fore_corner(y, z=None):
	# Where the diagonal forward face meets the bridge front, or a side at half-breadth z
	a, k = F["fore"]
	if z is None:
		x = bridge_x(y)
		return np.array([x, y, k - a * y - x])
	return np.array([k - a * y - z, y, z])


def meet(x, z_of, make):
	# A corner between a diagonal and a curved side, by turns
	for _ in range(30):
		x = make(z_of(x))
	return x


def unsided(mesh):
	# A block whose sides are the hull's own plating: the faces behind it are left out
	keep = []
	for i, f in enumerate(mesh.faces):
		p = [mesh.points[k] for k in f]
		if not all(beside(q) for q in p):
			keep.append(i)
	points, faces = list(mesh.points), []
	for i in keep:
		f, out = mesh.faces[i], []
		for a, b in zip(f, f[1:] + f[:1]):
			out.append(a)
			p, q = points[a], points[b]
			if beside(p) and beside(q) and p[2] * q[2] > 0 and abs(p[0] - q[0]) > 1.5:
				for x in np.linspace(p[0], q[0], int(abs(p[0] - q[0])) + 1)[1:-1]:
					out.append(len(points))
					points.append(np.array([x, p[1], math.copysign(side(x, p[1]) - WALL, p[2])]))
		faces.append(tuple(out))
	return Mesh().add(points, faces, [mesh.paints[i] for i in keep], [mesh.smooth[i] for i in keep])


def beside(q):
	# Whether a point lies on the inside of her plating
	return abs(abs(q[2]) - (side(q[0], q[1]) - WALL)) < 1e-3


def room(x0, y0, x1, y1, deep, floor_="deck", wall="grey"):
	# The space behind an opening in her side: its walls facing in, open to starboard
	xs = [x0, *(float(x) for x in np.arange(-89, FORE, STEP) if x0 < x < x1), x1]
	n, out = len(xs), [(x, y, side(x, y) - WALL) for y in (y0, y1) for x in xs]
	c = [(x0, y0, deep), (x1, y0, deep), (x1, y1, deep), (x0, y1, deep), *out]
	middle = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (deep + out[0][2]) / 2])
	low, high = [4 + k for k in range(n)], [4 + n + k for k in range(n)]
	return facing(Mesh().add(c, [(0, 1, 2, 3), (0, 1, *low[::-1]), (3, 2, *high[::-1]), (0, 3, high[0], low[0]), (1, 2, high[-1], low[-1])], [wall, floor_, wall, wall, wall]), lambda q: middle - q)


def bays():
	# The boats' and the torpedo tubes' bays, both sides
	half = Mesh()
	for x0, y0, x1, y1, radius, depth in BAYS.values():
		# the plating's thickness round the opening, then the room behind it
		corners = rectangle(x0, y0, x1, y1, radius, 6) if radius else rectangle(x0, y0, x1, y1)
		# with a point wherever the plating has one, since her side curves along the opening
		outline = []
		for (a, b), (c, d) in zip(corners, corners[1:] + corners[:1]):
			cuts = [q for q in {float(v) for v in np.arange(-89, FORE, STEP)} if min(a, c) + 1e-6 < q < max(a, c) - 1e-6]
			outline += [(a, b)] + [(q, b + (d - b) * (q - a) / (c - a)) for q in sorted(cuts, reverse=c < a)]
		n = len(outline)
		points = [(a, b, side(a, b) - d) for d in (0, WALL) for a, b in outline]
		c = np.array([(x0 + x1) / 2, (y0 + y1) / 2, 0])
		half += facing(Mesh().add(points, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "grey"), lambda q: (c - q) * (1, 1, 0))
		half += room(x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.25, side((x0 + x1) / 2, y0) - depth)
	return half.both()


def hull_corner(y, plane, sign, gap=WALL):
	a, k = plane
	x = meet(0.0, lambda x: side(x, y) - gap, (lambda z: k - a * y - z) if sign > 0 else (lambda z: z + a * y - k))
	return np.array([x, y, side(x, y) - gap])


def aft_x(y, z):
	a, k = F["aft"]
	return z + a * y - k


def house_side(y):
	s = F["house"]["side"]
	return s[1] - s[0] * (y - s[2])


def aft_face(y):
	x, top, lean = F["upper"]["aft"]
	x = x - lean * (top - y)
	a, k = F["aft"]
	return np.array([x, y, k - a * y + x])


def aft_wall():
	# The bridge house's after face, under the mast
	y = L["faces"]["mast"]["recess"]["mouth"][1]
	return Face((aft_face(y)[0], y, 0), (-1, F["upper"]["aft"][2], 0))


def recessed(mesh, face, mouth, back, depth):
	# A block with a recess let into one of its flat faces, its sides sloping in
	lies = lambda f: all(abs((mesh.points[k] - face.origin) @ face.normal) < 1e-6 for k in f)
	(i,) = [k for k, f in enumerate(mesh.faces) if lies(f)]
	rest = [k for k in range(len(mesh.faces)) if k != i]
	out = Mesh().add(mesh.points, [mesh.faces[k] for k in rest], [mesh.paints[k] for k in rest], [mesh.smooth[k] for k in rest])
	outline = [np.array(face.flat(mesh.points[k])) for k in mesh.faces[i]]
	out += face.sheet(outline if area(outline) > 0 else outline[::-1], [mouth], mesh.paints[i])
	n = len(mouth)
	points = [face.at(*q) for q in mouth] + [face.at(*q, -depth) for q in back]
	return out.add(points, [(n + i, n + (i + 1) % n, (i + 1) % n, i)[::-1] for i in range(n)] + [tuple(range(n, 2 * n))])


def casing_side(y):
	z, top, lean = L["casing"]["side"]
	return z + lean * (top - y)


def diagonal(y, z=None):
	# The after block's wall from the house's side out to the slanting face: its
	# outer edge at a height, or where it stands at half-breadth z
	(low, wide), (high, narrow), run = F["upper"]["edge"][0], F["upper"]["edge"][1], F["upper"]["run"]
	edge = wide + (narrow - wide) * (y - low) / (high - low)
	z = edge if z is None else z
	return np.array([aft_x(y, edge) + (edge - z) * run, y, z])


def crossing(y, k):
	# The half-breadth at which the diagonal wall meets the upright plane x - z = k
	x, _, z = diagonal(y)
	run = F["upper"]["run"]
	return (x + z * run - k) / (1 + run)


def bridge():
	mesh, roof, low, h, w = Mesh(), F["roof"], F["terrace"], F["house"], F["wing"]
	# the block under the bridge, up to the terrace by the forward funnel, its sides the hull's own plating
	a, k = F["waist"]
	inner = lambda y: (casing_side(y) - 0.3 + a * y - k, y, casing_side(y) - 0.3)
	halves = [[fore_corner(y), hull_corner(y, F["fore"], 1), hull_corner(y, F["waist"], -1), inner(y)] for y in (7.6, 11.0, low)]
	mesh += unsided(solid(halves, ends=("grey", "deck")))
	# the mast house's own foot, on from there to the wings' tier
	halves = []
	for y in (low, roof):
		x = meet(0.0, lambda x: side(x, y) - WALL, lambda z: aft_x(y, z))
		halves.append([fore_corner(y), hull_corner(y, F["fore"], 1), np.array([x, y, side(x, y) - WALL]), aft_face(y)])
	mesh += unsided(solid(halves, ends=("grey", "deck")))
	mesh += bulwark(halves[0][2][0], halves[1][2][0])
	# the wings' tier: out to the wings' knuckle, then in to their deck
	y1, x0, x1, z1 = w["knuckle"]
	yt, xt0, xt1, zt = w["top"]
	yd, t = w["deck"], (w["deck"] - y1) / (yt - y1)
	rim = lambda y: np.array([x0 + (xt0 - x0) * (y - y1) / (yt - y1), x1 + (xt1 - x1) * (y - y1) / (yt - y1), z1 + (zt - z1) * (y - y1) / (yt - y1)])
	halves = []
	low0, low1 = hull_corner(roof, F["fore"], 1, 0.0), None
	x = meet(0.0, lambda x: side(x, roof), lambda z: aft_x(roof, z))
	low1 = np.array([x, roof, side(x, roof)])
	halves.append([fore_corner(roof), low0, low1, aft_face(roof)])
	for y in (y1, yd):
		a, b, z = rim(y)
		halves.append([fore_corner(y), fore_corner(y, z), (aft_x(y, z), y, z), aft_face(y)])
	mesh += solid(halves, ends=("grey", "deck"))
	# the bridge itself, up to the sill, the windows' band leaning out, the roof's edge and its parapet
	sill, eave, foot, top = h["sill"], h["eave"], h["foot"], h["top"]
	step = F["house"]["step"]
	back = lambda y: step + 0.02 * (F["upper"]["top"] - y)   # the front of the after half
	ring = lambda q: [(q[1], q[0], q[2]), (q[3], q[0], q[4]), (back(q[0]), q[0], q[4])]
	z = house_side(yd)
	start = [fore_corner(yd), fore_corner(yd, z), (back(yd), yd, z)]
	lower = solid([start, ring(sill)])
	mesh += lower
	mesh += solid([ring(sill), ring(eave)])
	cap = [np.array(p, float) for p in ring(eave)]
	cap[2] = np.array([back(eave[0]), eave[0], eave[4]])
	base = [np.array(p, float) for p in ring(foot)]
	base[2] = np.array([back(foot[0]), foot[0], house_side(foot[0])])
	base[1][2] = house_side(foot[0])
	# the ledge between the band and the roof's edge, painted as the decks are
	ledge = solid([cap, base], ends=("grey", "grey"))
	for i, f in enumerate(ledge.faces):
		p = [ledge.points[k] for k in f]
		if unit(np.cross(p[1] - p[0], p[2] - p[0]))[1] > 0.9:
			ledge.paints[i] = "deck"
	mesh += ledge
	lip = [np.array(p, float) for p in ring(top)]
	lip[2] = np.array([back(foot[0]), top[0], house_side(top[0])])
	lip[1][1] = lip[2][1] = h["lip"]
	lip[1][2] = lip[2][2] = house_side(h["lip"])
	mesh += parapet(base, lip, h["deck"], 0.1, sides=False)
	half = roof_edge(base, lip, 0.1, L["faces"]["house"]["panel"])
	mesh += half + half.mirrored()
	# the after half, a tier higher, with the after radar faces' blocks on its corners
	top = F["upper"]["top"]
	halves = []
	for y in (yd, top):
		s = house_side(y)
		halves.append([(back(y), y, s * 0.35), (back(y), y, s), diagonal(y, s), diagonal(y), aft_face(y)])
	# with the recess in its after face for the long white cover
	q, wall = L["faces"]["mast"]["recess"], aft_wall()
	level = lambda y: (y - wall.origin[1]) * math.hypot(1, F["upper"]["aft"][2])
	z, a, b = q["mouth"]
	mouth = rectangle(-z, level(a), z, level(b), 0.05, 2)
	z, a, b = q["back"]
	mesh += recessed(solid(halves, ends=("grey", "deck")), wall, mouth, rectangle(-z, level(a), z, level(b), 0.05, 2), q["depth"])
	# the wings' bulwarks: hollow walls as thick as the slanting faces need, upright inside
	bay = [np.array([x, yt, z]) for x, z in w["inside"]]   # the fore corner by the house, aft to the after corner
	k = bay[-1][0] - bay[-1][2]
	rims = []
	for y, v in ((yd, yd - 0.02), (yt, yt)):
		_, _, z = rim(y)
		rims.append([fore_corner(y, house_side(y) if y < sill[0] else sill[4]), fore_corner(y, z), np.array([aft_x(y, z), y, z]), diagonal(y)])
		# the after wall's inside runs on to meet the diagonal wall
		rims[-1] = (rims[-1], [*(p * (1, 0, 1) + (0, v, 0) for p in bay), diagonal(v, crossing(v, k))])
	half = Mesh()
	(low, inner), (high, lip) = rims
	c = np.array([17.0, 16.5, 7.6])   # inboard of every length of the inner wall
	for a, b, way in [(low, high, 1), (inner, lip, -1)]:
		n = len(a)
		half += facing(Mesh().add([*a, *b], [(q, q + 1, n + q + 1, n + q) for q in range(n - 1)]), lambda p, way=way: way * (p - c) * (1, 0, 1))
	f = Face((0, yt, 0), UP, (1, 0, 0))
	outline = [np.array(f.flat(p)) for p in [*high, *lip[::-1]]]
	half += f.sheet(outline if area(outline) > 0 else outline[::-1])
	mesh += half + half.mirrored()
	return mesh


def bulwark(foot, head):
	# The wall round the terrace: inside the hull's plating from the mast house aft (its corner
	# there at the wall's foot and head), then across the slanting after end to the casing
	low, high, (a, k), t, half = F["terrace"], F["roof"], F["waist"], 0.14, Mesh()
	corner = lambda y: hull_corner(y, (a, k - t), -1)
	n = 14
	loops = [[np.array([x, y, side(x, y) - WALL]) for x in np.linspace(start, corner(y)[0], n)] for y, start in ((low - 0.02, foot), (high, head))]
	half += facing(Mesh().add(loops[0] + loops[1], [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]), lambda p: (0, 0, -1))
	z = lambda y: casing_side(y) - 0.05
	outer = [hull_corner(high, F["waist"], -1), np.array([z(high) + a * high - k, high, z(high)])]
	inner = [corner(high), np.array([z(high) + a * high - k + t, high, z(high)])]
	feet = [np.array([z(y) + a * y - k + d, y, z(y)]) if e else hull_corner(y, (a, k - d), -1) for y, d in ((low, 0), (low - 0.02, t)) for e in (0, 1)]
	half += facing(Mesh().add([*outer, feet[1], feet[0]], [(0, 1, 2, 3)]), lambda p: (-1, 0, 1)) + facing(Mesh().add([*inner, feet[3], feet[2]], [(0, 1, 2, 3)]), lambda p: (1, 0, -1))
	half += facing(Mesh().add([*outer, *inner[::-1]], [(0, 1, 2, 3)]), lambda p: (0, 1, 0))
	return half + half.mirrored()


def roof_edge(base, lip, thick, q):
	# The bridge parapet's side, starboard, in three lengths, the middle one let in for the
	# rolled sheet and lower at its top
	(x0, foot, x1, top), deep = q["mouth"], q["deep"][1]
	(low, high), aft = (base[1][1], lip[1][1]), lip[2][0]
	inner = house_side(high) - thick
	plain = lambda x: [(x, low, house_side(low)), (x, high, house_side(high)), (x, high, inner), (x, low, inner)]
	fore = [base[1], lip[1], (lip[1][0] - thick, high, inner), (lip[1][0] - thick, low, inner)]
	cut = lambda x: [(x, low, house_side(low)), (x, foot, house_side(foot)), (x, foot, house_side(foot) - deep), (x, top, house_side(top) - deep), (x, top, inner), (x, low, inner)]
	return loft([fore, plain(x1)]) + loft([cut(x1), cut(x0)]) + loft([plain(x0), plain(aft)])


def parapet(base, lip, floor_, thick, sides=True):
	# A wall round a roof between two loops, open to the deck inside it. The
	# loops are halves from forward aft; the after end is left to what stands there
	outer = [whole(base), whole(lip)]
	middle = np.array([20.0, 0, 0])
	drawn = lambda loop: [p - np.array([math.copysign(min(thick, abs(p[0] - middle[0])), p[0] - middle[0]) if i not in (2, 3) else 0, 0, math.copysign(thick, p[2])]) for i, p in enumerate(loop)]
	inner = drawn(outer[1])
	low = [np.array([p[0], floor_, p[2]]) for p in inner]
	mesh, n = Mesh(), len(outer[0])
	points = outer[0] + outer[1] + inner + low
	kept = [i for i in range(n) if i != 2 and (sides or i not in (1, 3))]
	walls = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in kept]
	rims = [(n + i, n + (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i) for i in kept]
	backs = [(2 * n + i, 2 * n + (i + 1) % n, 3 * n + (i + 1) % n, 3 * n + i) for i in kept]
	c = sum(outer[0]) / n
	out = lambda q: ((q - c) * (1, 0, 1))
	mesh += facing(Mesh().add(points, walls), out)
	mesh += facing(Mesh().add(points, rims), lambda q: (0, 1, 0))
	mesh += facing(Mesh().add(points, backs), lambda q: -out(q))
	mesh += facing(Mesh().add(low, [tuple(range(n))], "deck"), lambda q: (0, 1, 0))
	return mesh


def uptakes(rim, lip, seat, openings, depth, paint="brown"):
	# What an open casing's top shows from above: its rim, the plating's inside,
	# and a plate across it with the uptakes' mouths [x0, x1, z0, z1]. rim, lip and
	# seat are half loops of two corners: the top's outside, its inside, the plate's edge
	mesh, n = Mesh(), 4
	points = whole(rim) + whole(lip) + whole(seat)
	c = sum(np.asarray(p) for p in points[-n:]) / n
	quads = lambda k: [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)]
	mesh += facing(Mesh().add(points, quads(0)), lambda p: (0, 1, 0))
	mesh += facing(Mesh().add(points, quads(1), paint), lambda p: (c - p) * (1, 0, 1))
	(xa, ya, _), (xb, yb, _) = seat
	slope = (ya - yb) / (xa - xb)
	f = Face((xb, yb, 0), (-slope, 1, 0), (1, 0, 0))
	at = lambda x, z: f.flat((x, yb + slope * (x - xb), z))
	holes = []
	for o in openings:
		(u0, v0), (u1, v1) = at(o[0], o[2]), at(o[1], o[3])
		holes.append(rectangle(min(u0, u1), min(v0, v1), max(u0, u1), max(v0, v1), 0.55, 6))
	mesh += f.sheet([f.flat(p) for p in points[-n:]], holes, paint)
	for hole in holes:
		mesh += f.recess(hole, depth, "black", "black")
	return mesh


def chimney(corners, low, top, openings, drop, depth):
	# A casing whose top is open: corners(y) its half loop, the mouths' plate a drop below the rim
	loops = [whole(corners(low)), whole(corners(top))]
	mesh = loft(loops, "grey", caps=(False, False))
	c = sum(loops[1]) / len(loops[1])
	facing(mesh, lambda q: (q - c) * (1, 0, 1))
	within = lambda y: [(x + way * 0.09, y, z - 0.09) for (x, _, z), way in zip(corners(y), (-1, 1))]
	return mesh + uptakes(corners(top), within(top), within(top - drop), openings, depth, "dark")   # sooted black, where the forward hood is brown


def casing():
	c, mesh, low = L["casing"], Mesh(), F["terrace"] - 0.02
	x0, x1, high, floor_ = c["trough"]
	corners = lambda a, b: (lambda y: [(a if np.isscalar(a) else a(y), y, casing_side(y)), (b if np.isscalar(b) else b(y), y, casing_side(y))])
	# the low trough between the mast house and the forward funnel, with the intakes in its floor
	h = hood_planes()
	front = lambda y: aft_face(y)[0] - 0.05
	run = corners(front, h["fore"])
	mesh += solid([run(low), run(floor_)], ends=("grey", "deck"))
	for s in (1, -1):
		loops = [[np.array([x, y, z * s]) for x, z in ((front(y), casing_side(y)), (h["fore"](y), casing_side(y)), (h["fore"](y) - 0.02, casing_side(y) - 0.14), (front(y), casing_side(y) - 0.14))] for y in (floor_, high)]
		mesh += loft(loops)
	u = c["uptakes"]
	a1, b1, top1 = c["after"]
	mesh += solid([corners(-9.3, a1)(7.6), corners(-9.3, a1)(low)])
	mesh += solid([corners(h["fore"], a1)(low), corners(h["fore"], a1)(c["roof"])], ends=("grey", "deck"))
	mesh += hood()
	(sx, sy) = c["slope"]
	back = lambda y: b1 + (sx - b1) * (y - top1) / (sy - top1)
	mesh += chimney(corners(a1, back), 7.6, top1, [(u["after"][0], u["after"][1], s * u["after"][3], s * u["after"][2]) for s in (1, -1)], u["drop"], u["depth"])
	low, end = c["low"]
	tail = lambda y: end + (c["foot"][0] - end) * (low - y) / (low - c["foot"][1])
	# its after corners are rounded, where every other is sharp
	bend = lambda y: [(x, y, z) for x, z in rounded([(tail(y), 0.0), (back(y), 0.0), (back(y), casing_side(y)), (tail(y), casing_side(y))], [0, 0, 0, c["corner"]], 8)[2:]]
	block = solid([bend(7.6), bend(low)], ends=("grey", "deck"))
	n = len(bend(low))
	for k in [*range(1, n - 1), *range(n, 2 * n - 2)]:
		block.smooth[k] = True
	return mesh + block


def hood_planes():
	# The forward funnel's hood as planes: where its fore, after and side faces
	# stand at each height, and its sloping top's height along her
	(f0, f1), (t0, t1) = L["hood"]["foot"], L["hood"]["top"]
	fore = lambda y: f0[0] + (t0[0] - f0[0]) * (y - f0[1]) / (t0[1] - f0[1])
	aft = lambda y: f1[0] + (t1[0] - f1[0]) * (y - f1[1]) / (t1[1] - f1[1])
	# one plane a side, the mean of its two edges' leans
	lean = ((f0[2] - t0[2]) / (t0[1] - f1[1]) + (f1[2] - t1[2]) / (t1[1] - f1[1])) / 2
	return {"fore": fore, "aft": aft, "side": lambda y: f1[2] - lean * (y - f1[1]), "top": lambda x: t1[1] + (t0[1] - t1[1]) * (x - t1[0]) / (t0[0] - t1[0])}


def hood_plate(x):
	# The height of the plate inside the hood
	(xa, ya), (xb, yb) = L["hood"]["plate"]
	return yb + (ya - yb) * (x - xb) / (xa - xb)


def hood():
	# The raised hood over the forward funnel's uptakes: plates leaning in to an
	# open top that slopes down aft, stiffened inside by knees that stand on the
	# plate the two mouths are cut in
	h, q, mesh = hood_planes(), L["hood"], Mesh()
	base, thick = L["casing"]["roof"], 0.02
	planes = (("fore", -1), ("aft", 1))

	def edge(height, inside=0.0):
		# half the outline where the hood's planes meet a sloping surface, height(x)
		out = []
		for name, way in planes:
			x = h[name](17.0) + way * inside
			for _ in range(30):
				x = h[name](height(x)) + way * inside
			out.append((x, height(x), h["side"](height(x)) - inside))
		return out

	foot, rim, lip, seat = edge(lambda x: base), edge(h["top"]), edge(h["top"], thick), edge(hood_plate, thick)
	c = sum(np.asarray(p) for p in whole(foot)) / 4
	mesh += facing(loft([whole(foot), whole(rim)], "grey", caps=(False, False)), lambda p: (p - c) * (1, 0, 1))
	x0, x1, z0, z1 = q["mouth"]
	mesh += uptakes(rim, lip, seat, [(x0, x1, s * z0, s * z1) for s in (1, -1)], q["depth"])

	def knee(head, foot, inward, reach):
		# a web tapering up from its foot on the plate to nothing at the rim, its free edge flanged
		head, foot, inward = (np.asarray(v, float) for v in (head, foot, inward))
		across = np.cross(foot - head, inward)
		across /= np.linalg.norm(across)
		toe = foot + inward * reach
		out = Mesh()
		for way in (1, -1):
			out += facing(Mesh().add([p + across * way * 0.01 for p in (head, foot, toe)], [(0, 1, 2)], "brown"), lambda p, way=way: across * way)
		wide, proud = across * q["flange"] / 2, inward * 0.012
		return out + loft([[p + wide, p + wide + proud, p - wide + proud, p - wide] for p in (toe, head)], "scorched")

	lean, (count, step), (first, gap, along) = q["knee"], q["ribs"], q["sides"]
	for k in range(-count, count + 1):
		z = k * step
		high, low = lip[0][1] - 0.03, seat[0][1]
		mesh += knee((h["fore"](high) - thick, high, z), (h["fore"](low) - thick, low, z), (-1, 0, 0), lean * (high - low))
	for k in range(along):
		x = first - k * gap
		high, low = h["top"](x) - 0.03, hood_plate(x)
		for s in (1, -1):
			mesh += knee((x, high, s * (h["side"](high) - thick)), (x, low, s * (h["side"](low) - thick)), (0, 0, -s), lean * (high - low))
	return mesh


def hangar_face():
	x, y, lean = L["after"]["hangar"]
	return Face((x, y, 0), (-1, -lean, 0))


def door_outline(face, z0, y0, z1, y1, radius=0.0, foot=True):
	# A rectangle between two corners in the ship's axes on a face across her;
	# with `foot` only the upper corners are rounded
	x = lambda y: face.origin[0] - face.normal[1] / face.normal[0] * (y - face.origin[1])
	(u0, v0), (u1, v1) = face.flat((x(y0), y0, z0)), face.flat((x(y1), y1, z1))
	u0, u1 = sorted((u0, u1))
	return rounded([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], [0, 0, radius, radius] if foot else radius, 5) if radius else rectangle(u0, v0, u1, v1)


def hangar(edge):
	# The hangar's after face, its two doorways, and the hangar behind them
	h, face, mesh = L["hangar"], hangar_face(), Mesh()
	outline = [face.flat(p) for p in edge] + [face.flat(np.asarray(p) * PORT) for p in edge[::-1] if abs(p[2]) > 1e-6]
	z0, z1, y0, y1 = h["door"]
	holes = [door_outline(face, s * z0, y0 - 0.02, s * z1, y1, h["round"]) for s in (1, -1)]
	mesh += face.sheet(outline, holes)
	for hole in holes:
		n = len(hole)
		# the plating's own edge, then the shutter's guide, dark
		points = [face.at(x, y, d) for d in (0.0, -0.06, -0.22) for x, y in hole]
		c = face.at(*(sum(hole) / n), -0.1)
		for k, paint in enumerate(("grey", "black")):
			mesh += facing(Mesh().add(points, [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for i in range(n)], paint), lambda q: c - q)
	x1, z, low, high = face.origin[0] + h["depth"], 7.15, y0 - 0.02, h["ceiling"]
	lean = L["after"]["hangar"][2]
	c = [(x1 if fore else face.origin[0] + lean * (face.origin[1] - y) + 0.01, y, w) for fore in (0, 1) for y in (low, high) for w in (-z, z)]
	walls = [(0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5), (4, 5, 7, 6)]
	middle = np.array([x1 - 6, (low + high) / 2, 0])
	mesh += facing(Mesh().add(c, walls, ["deck", "grey", "grey", "grey", "grey"]), lambda q: middle - q)
	return mesh


def after_roof(z):
	# The height of the hangar roof's after edge across her: cambered, its crown on the centreline
	a = L["after"]
	return a["roof"] + a["camber"][0] * max(0.0, 1 - (z / a["camber"][1]) ** 2)


def after_deck(z):
	# The roof itself, lower than the lip along its sides and after edge
	return after_roof(z) - L["after"]["lip"][0]


def after_house():
	a, mesh, roof = L["after"], Mesh(), L["after"]["roof"]
	x0, y0, lean = a["front"]
	k, y1, slope = a["diagonal"]
	hx, hy, hl = a["hangar"]
	halves = []
	for y in (5.4, 8.5, roof):
		x = x0 - lean * (y - y0)
		diagonal = -k - slope * (y - y1)   # x + z along the slanting face
		z = lambda x: side(x, y) - WALL
		xc = meet(-41.0, z, lambda q: diagonal - q)
		if y < 7:
			# below the waist deck nothing shows but the hangar's face
			x = x0
		end = hx + hl * (hy - y)
		halves.append([(x, y, abs(diagonal - x)), (xc, y, z(xc)), (end, y, z(end))])
	# the front has no lip: its wall ends at the roof's own height
	drop, bar, strip = a["lip"]
	front = lambda y, z: min(x0 - lean * (y - y0), -k - slope * (y - y1) - abs(z))
	low = roof - drop
	(_, _, zf), (xc, _, zc), (xe, _, ze) = halves[-1]
	along = (zc - ze) / (xc - xe)   # the side's line at the lip
	xc = meet(-41.0, lambda x: side(x, low) - WALL, lambda q: front(low, q))
	zc = side(xc, low) - WALL
	halves[-1][:2] = [(front(low, zf), low, zf), (xc, low, zc)]
	block = unsided(solid(halves, ends=("grey", "deck")))
	# its after face is the hangar's, with the doors cut through it
	aft = [i for i, f in enumerate(block.faces) if all(abs(block.points[k][0] - hx - hl * (hy - block.points[k][1])) < 1e-6 for k in f) or all(block.points[k][1] > low - 1e-6 for k in f)]
	mesh += Mesh().add(block.points, [f for i, f in enumerate(block.faces) if i not in aft], [p for i, p in enumerate(block.paints) if i not in aft])
	# the cambered roof over it, and what that adds to the walls' tops: the hangar's face, the front and its slanting corners
	edge = halves[-1][-1][2]
	across = np.array([edge * math.sin(t) for t in np.linspace(0, math.pi / 2, 13)])
	across = np.unique(np.concatenate([across, [halves[-1][0][2], halves[-1][1][2]]]))
	across = np.concatenate([-across[:0:-1], across])
	high = [after_roof(z) for z in across]
	mesh += hangar([h[-1] for h in halves] + [(hx + hl * (hy - y), y, z) for y, z in zip(high[::-1], across[::-1]) if edge - 1e-6 > z >= 0])
	# the roof within its lip: a flat bar along the sides and the after edge, a drop to the roof abaft and a pale strip sloping to it down each side
	columns = across[abs(across) < edge + 1e-6]

	def line_(ends, sides, height):
		# forward end to forward end, round the after edge, drawn in from it
		e = ze + along * ends - sides
		z = np.sign(columns) * np.interp(abs(columns), [0, zf, ze], [0, zf, e])
		aft = [(hx + hl * (hy - height(w)) + ends, height(w), w) for w in z]
		corner = meet(xc, lambda x: ze + along * (x - xe) - sides, lambda q: front(height(q), 0) if q < zf else -k - slope * (height(q) - y1) - q)
		c = ze + along * (corner - xe) - sides
		return [(corner, height(c), -c)] + aft + [(corner, height(c), c)]

	lines = [line_(0, 0, after_roof), line_(bar, bar, after_roof), line_(bar + 0.005, bar + strip, after_deck)]
	# (the wall's top ends where the lip's own forward end begins: run on to the corner, the two lay in one plane)
	reach = lines[2][-1][2]
	tops = np.concatenate([[-reach], across[abs(across) < reach - 1e-6], [reach]])
	n = len(tops)
	points = [(front(after_deck(z), z), after_deck(z), z) for z in tops] + [(front(low, z), low, z) for z in tops]
	mesh += facing(Mesh().add(points, [(i, i + 1, n + i + 1, n + i) if i else (1, n + 1, n) for i in range(n - 2)] + [(n - 2, 2 * n - 1, 2 * n - 2)], "grey"), lambda c: (1, 0, 0))
	n = len(lines[0])
	for outer, inner, paint in zip(lines, lines[1:], ("deck", "pot")):
		mesh += facing(Mesh().add(outer + inner, [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)], [paint if i in (0, n - 2) else "deck" for i in range(n - 1)]), lambda c: ((-50 - c[0]) * 0.1, 1, -c[2] * 0.1))
	stations, bar_, end = np.linspace(0, 1, 24)[:, None], [np.array(q) for q in lines[0][-2:]], -k - slope * (roof - y1) - 0.01   # end: the slanting end of the plating, x + z
	for s in (1, -1):
		# from the bar's straight edge out under the curving plating's, as far as its skin
		near = bar_[0] + (bar_[1] - bar_[0]) * stations
		rows = [near.tolist()] + [[(x, roof - drop, max(min(side(x, roof) - inside, end - x), z + 0.002)) for x, _, z in near] for drop, inside in ((0.004, WALL), (0.02, 0.002))]
		mesh += facing(Mesh().add([(x, y, s * z) for row in rows for x, y, z in row], [(i, i + 1, 24 + i + 1, 24 + i) for k in (0, 24) for i in range(k, k + 23)], "deck"), lambda c: (0, 1, 0))
		# the lip's forward end
		(x1_, y1_, z1_), (x2, y2, z2), (x3, y3, z3) = (line[-1] for line in lines)
		mesh += facing(Mesh().add([(x1_, y1_, s * z1_), (x2, y2, s * z2), (x3, y3, s * z3), (front(low, zc), low, s * zc)], [(0, 1, 2, 3)], "deck"), lambda c: (1, 0, 0))
	aft = lines[2]
	fore = [aft[0]] + [(front(after_deck(z), z), after_deck(z), z) for _, _, z in aft[1:-1]] + [aft[-1]]
	mesh += facing(Mesh().add(fore + aft[1:-1], [(0, 1, n)] + [(i, i + 1, n + i, n + i - 1) for i in range(1, n - 2)] + [(n - 2, n - 1, 2 * n - 3)], "deck"), lambda c: (0, 1, 0))
	(ya, fa, ba, za), (yb, fb, bb, zb) = a["house"]["foot"], a["house"]["top"]
	mesh += solid([[(fa, ya, za), (ba, ya, za)], [(fb, yb, zb), (bb, yb, zb)]], ends=("grey", "deck"))
	return mesh + dome_house() + pit()


def dome_house():
	# The open house round the big dome: walls about a well, the raking after face scorched, its upper corners cut off
	d, mesh = L["after"]["dome"], Mesh()
	(y0, z0, f0, a0), (y1, z1, f1, a1) = d["levels"]
	y2, cut, tip = d["top"]
	on = lambda p, q, y: p + (q - p) * (y - y0) / (y1 - y0)
	f2, a2, z2 = on(f0, f1, y2), on(a0, a1, y2), on(z0, z1, y2)
	c, side = np.array([-42.0, 15.0, 0.0]), [(f0, y0, z0), (a0, y0, z0), (a1, y1, z1), (cut, y2, z2), (f2, y2, z2)]
	port = lambda points: [np.array(p) * PORT for p in points]
	for points in (side, port(side)):
		mesh += facing(Mesh().add(points, [tuple(range(5))]), lambda p: (0, 0, p[2]))
	corner = [(a1, y1, z1), (a2, y2, tip), (cut, y2, z2)]
	for points in (corner, port(corner)):
		mesh += facing(Mesh().add(points, [(0, 1, 2)]), lambda p: (p - c) * (1, 1, 1))
	fore, aft = [(f0, y0, z0), (f2, y2, z2)], [(a0, y0, z0), (a1, y1, z1), (a2, y2, tip)]
	mesh += facing(Mesh().add(fore + port(fore)[::-1], [(0, 1, 2, 3)]), lambda p: (1, 0, 0)) + facing(Mesh().add(aft + port(aft)[::-1], [tuple(range(6))], "scorch"), lambda p: (-1, 0, 0))
	# the well: abaft the step its walls are single plates, before it they are capped, and black inside
	w = d["well"]
	f = Face((w["fore"], y2, 0), UP, (1, 0, 0))
	thin = w["plate"]
	within = [(w["fore"], y2, w["half"]), (w["step"], y2, w["half"]), (w["step"], y2, z2 - thin), (cut + thin / 2, y2, z2 - thin), (a2 + thin, y2, tip - thin / 2)]
	hole = [f.flat(p) for p in within + port(within)[::-1]]
	rim = [(f2, y2, z2), (cut, y2, z2), (a2, y2, tip)]
	mesh += f.sheet([f.flat(p) for p in rim + port(rim)[::-1]], [hole[::-1]])
	walls = f.recess(hole, y2 - w["floor"], "grey", "deck")
	before = lambda face: min(walls.points[k][0] for k in face) > w["step"] - 1e-6 and max(walls.points[k][0] for k in face) > w["step"] + 1e-6
	return mesh + Mesh().add(walls.points, walls.faces, ["black" if p == "grey" and before(q) else p for q, p in zip(walls.faces, walls.paints)])


def pit():
	# The generators' exhausts abaft it: three scorched pipes athwart in a low box on small feet
	q, deck = L["after"]["intake"], L["after"]["house"]["top"][0]
	(ya, fa, ba, za), (yb, fb, bb, zb) = q["foot"], q["top"]
	loops = [whole([(fa, ya, za), (ba, ya, za)]), whole([(fb, yb, zb), (bb, yb, zb)])]
	c = sum(loops[0]) / 4
	mesh = facing(loft(loops, caps=(False, False)), lambda p: (p - c) * (1, 0, 1)) + facing(Mesh().add(loops[0], [(0, 1, 2, 3)], "dark"), lambda p: (0, -1, 0))
	for z in q["feet"]:
		mesh += between((ba + 0.02, deck - 0.01, z - 0.012), (ba + 0.07, ya + 0.01, z + 0.012))
	for x in np.linspace(ba + 0.5, fa - 0.2, 3):
		for s in (1, -1):
			mesh += between((x - 0.012, deck - 0.01, s * (za - 0.05) - 0.025), (x + 0.012, ya + 0.01, s * (za - 0.05) + 0.025))
	x0, x1, z, deep = q["well"]
	f = Face((x0, yb, 0), UP, (1, 0, 0))
	hole = rectangle(*f.flat((x0, yb, -z)), *f.flat((x1, yb, z)))
	mesh += f.sheet([f.flat(p) for p in loops[1]], [hole]) + f.recess(hole, deep, "scorch", "scorch")
	radius, top = q["pipe"]
	for x, z in q["pipes"]:
		tall = top - (yb - deep)
		mesh += lathe((x, yb - deep, z), UP, [(0, radius), (tall - 0.01, radius), (tall, radius - 0.008), (tall, radius - 0.018), (tall - 0.02, radius - 0.025), (0.05, radius - 0.025), (0.04, 0)], 36, ["scorch"] * 4 + ["black"] * 2)
	return mesh


def mast():
	m, mesh = L["mast"], Mesh()
	y0, xf, zf, xa, za = m["foot"]
	y1, tf, wf, ta, wa = m["top"]
	mesh += solid([[(xf, y0, zf), (xa, y0, za)], [(tf, y1, wf), (ta, y1, wa)]], ends=("grey", "deck"))
	x = m["axis"]
	mesh += lathe((x, 0, 0), UP, [tuple(q) for q in m["cone"]], 40)
	# the pole through the aerials, eight-sided between them, a collar and a round post over the last
	for run in m["pole"]:
		mesh += lathe((x, 0, 0), UP, [tuple(q) for q in run], 8, smooth=False)
	mesh += lathe((x, 0, 0), UP, [tuple(q) for q in m["collar"]], 28) + lathe((x, 0, 0), UP, [(m["collar"][-1][0] - 0.02, m["post"]), (m["disc"][0] + 0.03, m["post"])], 18)
	# the yard: an arm each side, swept aft
	yard = m["yard"]
	(rx, r0, r1, rz, rw), (tx, t0, t1, tz, tw) = yard["root"], yard["tip"]
	drop = yard["drop"] / 2   # the after web's foot hangs lower than the fore one's

	def section(z):
		t = (z - rz) / (tz - rz)
		x, y0, y1, w = (a + (b - a) * t for a, b in ((rx, tx), (r0, t0), (r1, t1), (rw, tw)))
		return [(x + w / 2, y0 + drop, z), (x + w / 2, y1, z), (x - w / 2, y1, z), (x - w / 2, y0 - drop, z)]
	# carried on inside the mast
	half = loft([[(a, b - 0.004, c) for a, b, c in section(rz - 0.4)], section(tz)])
	mesh += half
	mesh += half.mirrored()
	return mesh


def masthead():
	# The flat round aerial at the masthead, on its bearing
	low, rim, radius, top = L["mast"]["disc"]
	x, middle = L["mast"]["axis"], (low + rim) / 2
	at = lambda y, share: (y - middle, radius * share)
	return lathe((x, middle, 0), UP, [at(low, 0), at(low, 0.5), at(low + 0.03, 0.74), at(rim - 0.03, 0.965), at(rim - 0.012, 1.0), at(rim + 0.012, 1.0), at(rim + 0.03, 0.95), at(top - 0.06, 0.82), at(top - 0.015, 0.6), at(top, 0.3), at(top, 0)], 48)


def grille(face, outline, slats, across=True, depth=0.1, paint="grey", back="dark", proud=0.03):
	# A louvred opening: a frame, a shallow recess and its slats
	u0, v0 = np.min(outline, axis=0)
	u1, v1 = np.max(outline, axis=0)
	mesh = face.ring(rectangle(u0, v0, u1, v1), rectangle(u0 + 0.05, v0 + 0.05, u1 - 0.05, v1 - 0.05), proud, 0.0, paint)
	mesh += face.slab(rectangle(u0 + 0.05, v0 + 0.05, u1 - 0.05, v1 - 0.05), 0.006, 0.0, back)
	for k in range(slats):
		t = (k + 0.5) / slats
		if across:
			v = v0 + 0.05 + (v1 - v0 - 0.1) * t
			w = (v1 - v0 - 0.1) / slats
			c = [face.at(u, v + dv, h) for u in (u0 + 0.05,) for dv, h in ((-w * 0.36, 0.022), (w * 0.3, 0.008), (w * 0.36, 0.012), (-w * 0.3, 0.027))]
			d = [face.at(u, v + dv, h) for u in (u1 - 0.05,) for dv, h in ((-w * 0.36, 0.022), (w * 0.3, 0.008), (w * 0.36, 0.012), (-w * 0.3, 0.027))]
		else:
			u = u0 + 0.05 + (u1 - u0 - 0.1) * t
			w = (u1 - u0 - 0.1) / slats
			c = [face.at(u + du, v0 + 0.05, h) for du, h in ((-w * 0.36, 0.022), (w * 0.3, 0.008), (w * 0.36, 0.012), (-w * 0.3, 0.027))]
			d = [face.at(u + du, v1 - 0.05, h) for du, h in ((-w * 0.36, 0.022), (w * 0.3, 0.008), (w * 0.36, 0.012), (-w * 0.3, 0.027))]
		mesh += loft([c, d], paint)
	return mesh


def tracks():
	# The middle line of the helicopter's starboard track, [x, z], its two bends eased
	path, out = [np.array(p, float) for p in L["marks"]["tracks"]["path"]], []
	for i, p in enumerate(path):
		if i in (0, len(path) - 1):
			out.append(p)
			continue
		a, b = path[i - 1] - p, path[i + 1] - p
		r = min(L["marks"]["tracks"]["bend"], np.linalg.norm(a) * 0.45, np.linalg.norm(b) * 0.45)
		a, b = p + a / np.linalg.norm(a) * r, p + b / np.linalg.norm(b) * r
		out += [(1 - t) ** 2 * a + 2 * t * (1 - t) * p + t * t * b for t in np.linspace(0, 1, 6)]
	return out


def platform_side():
	# The corners of the platform's starboard side, one flat wall carried on aft into the
	# bridge's slanting face: its head and foot forward, its foot and head aft
	(yt, x0, z0, x1, _), (yb, x2, z2, x3, z3) = F["platform"]["top"], F["platform"]["foot"]
	a, b, c = (np.array(p, float) for p in ((x0, yt, z0), (x2, yb, z2), (x3, yb, z3)))
	n = np.cross(b - a, c - a)
	on = lambda x, y: np.array([x, y, a[2] - (n[0] * (x - a[0]) + n[1] * (y - a[1])) / n[2]])
	return a, b, on(x3 - 1.5, yb), on(x1 - 0.5, yt)


def platform():
	# The step ahead of the bridge that carries the 30 mm gun
	p = F["platform"]
	(yt, x0, z0, x1, z1), (yb, x2, z2, x3, z3) = p["top"], p["foot"]
	a, b, c, d = platform_side()
	slope = (yb - 8.0) * (b - a) / (yt - yb)
	low, high = [tuple(b + slope), tuple(c + slope)], [tuple(a), tuple(d)]
	# its front corners bent to a radius
	def bent(half):
		a, b, r = np.array(half[0], float), np.array(half[1], float), L["faces"]["platform"]["round"]
		d = (b - a) / np.linalg.norm(b - a)
		p, q = a - (0, 0, r), a + d * r
		return [tuple((1 - s) ** 2 * p + 2 * s * (1 - s) * a + s * s * q) for s in np.linspace(0, 1, 7)] + [tuple(b)]
	return solid([bent(low), bent(high)], ends=("grey", "deck"))


def parts():
	# Every node: (its mesh in the ship's axes, its parent, its hinge)
	house = Mesh()
	for make in (bridge, bays, casing, after_house, mast, platform):
		house += make()
	return {"hull": (hull(), None, (0, 0, 0)), "decks": (decks(), "hull", (0, 0, 0)), "house": (house, "hull", (0, 0, 0)),
		"radar_masthead_turn": (masthead(), "hull", (L["mast"]["axis"], 34.6, 0))}
