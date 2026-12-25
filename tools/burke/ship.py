# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burke's hull, decks, deckhouses and stacks from facts.json, in the
# ship's axes (x forward, y up, z starboard, metres), without Blender. Heights
# here are above the top edge of her black band, as they were measured;
# parts.py lifts the whole ship to the waterline.
import json
import math
import os
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small solves crawl when shared out

import numpy as np

from shape import Face, Mesh, UP, area, between, faired, inset, lathe, loft, monotone, plate, raised, rectangle, rounded, tube, unit

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())
L = FACTS["layout"]
H = L["hull"]
HOUSE = L["house"]
AFTER = L["after"]
STEP = 1.0   # metres between the hull's sections


def line(knots):
	# A straight run between the knots [(x, value)], level past the ends
	k = np.array(sorted(knots), float)
	return lambda x: float(np.interp(x, k[:, 0], k[:, 1]))


def tabled(f, low, high, step=0.05):
	# The same line read off a fine table, straight between its rows, held past its ends
	rows = int(round((high - low) / step))
	step = (high - low) / rows
	values = [f(low + step * i) for i in range(rows + 1)]

	def value(x):
		t = min(max((x - low) / step, 0.0), rows)
		i = min(int(t), rows - 1)
		return values[i] + (values[i + 1] - values[i]) * (t - i)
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
	return [np.asarray(p, float) for p in half] + [np.asarray(p, float) * (1, 1, -1) for p in half[::-1]]


def solid(halves, paint="grey", ends=None):
	return loft([whole(h) for h in halves], paint, ends=ends)


# --- the hull's lines -------------------------------------------------------

AFT, FORE = -77.8, 77.7
STEM = tabled(monotone(H["stem"]), H["stem"][-1][0], H["stem"][0][0], 0.02)
LINE = tabled(line(H["line"]), AFT, FORE)          # the height of her side's upper edge: sheer, main deck, flight deck
EDGE = tabled(monotone(faired([p for p in H["edge"] if p[0] >= -54], 0.03, held=(77.6, -54)) + [tuple(p) for p in H["edge"] if p[0] < -54]), AFT, FORE)
BAND = tabled(monotone(faired(H["band"], 0.05, held=(67.7, -76.7))), AFT, FORE)
KEEL = tabled(monotone(L["below"]["keel"]), AFT, FORE)
FORM = [tabled(monotone([(p[0], p[i]) for p in L["below"]["form"]]), AFT, FORE) for i in (1, 2)]
BULGE = tabled(line(H["bulge"]), AFT, FORE)
FLIGHT = tabled(line(L["flight"]["deck"]), AFT, FORE)   # the flight deck's height: it rises aft
FOREFOOT, STERN = STEM(0.0), -77.86
BREAK, HANGAR = -54.0, -56.2   # her side's edge drops to the flight deck between these


def inverse(f, low, high):
	# Where a rising line reaches a value
	q = np.linspace(low, high, 1600)
	v = np.maximum.accumulate([f(p) for p in q])
	return lambda value: float(np.interp(value, v, q))


stem_height = inverse(STEM, H["stem"][-1][0], H["stem"][0][0])   # the height at which the stem's profile crosses x
_aft = inverse(lambda q: STEM(LINE(-q)) + q, -77.6, -10.0)


def abreast(d):
	# The station whose edge lies a distance d abaft the stem at its own height
	return -_aft(d)


def side(x, y):
	# The half-breadth of the plating between the band and the edge. Toward the bow
	# the sections fan round the stem: each height takes the band's own breadth and
	# the edge's at the same distance abaft it
	t = y / LINE(x)
	straight = BAND(min(x, FOREFOOT)) + (EDGE(x) - BAND(min(x, FOREFOOT))) * t + BULGE(x) * 4 * t * (1 - t)
	if x <= 40:
		return straight
	d = max(0.0, STEM(y) - x)
	s = max(0.0, t) ** H["flare"]
	fanned = 0.05 + (1 - s) * BAND(FOREFOOT - d) + s * EDGE(abreast(d))
	w = min(1.0, (x - 40) / 22)
	w = w * w * (3 - 2 * w)
	return straight + (fanned - straight) * w if x < FOREFOOT else fanned


def plating(x, y):
	# The half-breadth of the plating below the band, but for the sonar dome. Toward the bow it fans round the stem as the side does
	if x > AHEAD - 4:
		w = min(1.0, max(0.0, (x - AHEAD + 4) / 12))
		x = x + (FOREFOOT - FRONT(y)) * w * w * (3 - 2 * w)
	keel, p, q = KEEL(x), FORM[0](x), FORM[1](x)
	t = min(1.0, max(0.0, (y - keel) / (0 - keel)))
	return BAND(x) * (1 - (1 - t) ** p) ** (1 / q)


# --- the sonar dome, and the bow over it, one skin -----------------------------

DOME = L["dome"]
LEVEL, AHEAD = 56.0, 49.5   # abaft which the forefoot's columns stand upright; the station the dome and its fairing have run out by
_front = [tuple(p) for p in H["stem"] if p[0] <= 0] + [tuple(p) for p in DOME["front"]]
FRONT = tabled(monotone(_front), _front[-1][0], 0.0, 0.02)   # how far forward she reaches at each height below the band: her stem, the dome's nose, its foot
FOOT = tabled(monotone(DOME["foot"]), AHEAD, _front[-1][1])
HALF = tabled(monotone([(d, z * z) for d, z in DOME["half"]]), 0.0, DOME["half"][-1][0], 0.02)   # squared: the nose is round
OVER, UNDER, SEAM = (tabled(monotone(DOME[k]), DOME[k][-1][0], DOME[k][0][0]) for k in ("over", "under", "seam"))


def _eased(share):
	share = min(1.0, max(0.0, share))
	return share * share * (3 - 2 * share)


def _least(x):
	# Half the thickness she never falls under: her stem's narrow face, and the skeg behind the dome
	return 0.05 + 0.07 * min(1.0, max(0.0, (60 - x) / 6))


def _bulge(half, x):
	# How far the dome stands out where nothing else holds it: toward the tail no fuller than its height leaves room to turn in
	thin = min(half, _least(x))
	return thin + (half - thin) * min(1.0, (SEAM(x) - FOOT(x)) / 0.7)


# where her two sides end below: the foot, but over her skeg higher by the round of the bar that closes it
HEEL = tabled(lambda x: FOOT(x) + 0.9 * _least(x) * min(1.0, (x - AHEAD) / 1.5) * math.exp(-(max(0.0, _bulge(math.sqrt(HALF(min(DOME["nose"] - x, DOME["half"][-1][0]))), x) - _least(x)) / 0.25) ** 2), AHEAD, _front[-1][1])


def _along(knots, last):
	# One of the window's lines; abaft the window it goes by its share of the way from the seam down to the foot, eased to `last` at the tail
	f, end = monotone(knots), knots[-1][0]
	share = (float(f(end)) - SEAM(end)) / (HEEL(end) - SEAM(end))

	def at(x):
		if x >= end:
			return float(f(x))
		w = min(1.0, (end - x) / 3.5)
		return SEAM(x) + (share + (last - share) * w * w * (3 - 2 * w)) * (HEEL(x) - SEAM(x))
	return tabled(at, AHEAD, knots[0][0])


TOP, WIDE, LOW = (_along(DOME[k], last) for k, last in (("upper", 0.4), ("widest", 0.7), ("lower", 0.88)))
RUBBER = tabled(monotone([(y, x) for x, y in DOME["window"]]), -9.9, -7.4)   # the rubber's after end
FLARE = tabled(monotone(DOME["flare"]), 0.0, 1.0, 0.01)


def floor(x):
	# Her lowest at a station: the keel, the dome's foot, and ahead of that the underside of its nose
	if x <= AHEAD:
		return KEEL(x)
	return FOOT(x) if x <= _front[-1][1] else _nose(x)


def _nose(x):
	low, high = _front[-1][0], max(DOME["front"], key=lambda p: p[1])[0]   # from the foot up to the nose's foremost
	for _ in range(30):
		middle = (low + high) / 2
		low, high = (low, middle) if FRONT(middle) > x else (middle, high)
	return high


def _turned(t, thin=0.0):
	# How far down from the window's lower edge to the foot the underside has gone, t of the way along its curve, which arrives level, or
	# where she is `thin` runs on down into her skeg
	return (2.7 - 1.2 * thin) * (1 - t) ** 2 * t + (3 - 1.05 * thin) * (1 - t) * t * t + t ** 3


def under(x, y):
	# The half-breadth below the band, the dome's where it stands out of the plating
	if x <= AHEAD:
		return plating(x, y)
	a, b = plating(x, y), _least(x)
	plate_ = (a + b + math.hypot(a - b, 0.1) - (math.hypot(b, 0.1) - b) * math.exp(-5 * a)) / 2   # her V turning down into the skeg
	abaft = FRONT(y) - x
	if abaft <= 0:
		return 0.0
	# how far behind the nose, for a level whose own front stands behind it
	back = abaft + (DOME["nose"] - FRONT(y)) * (1 - math.exp(-abaft / 1.2))
	if y >= SEAM(x) or back >= DOME["half"][-1][0]:
		return plate_
	half, top, wide, low, foot = _bulge(math.sqrt(max(0.0, HALF(back))), x), TOP(x), WIDE(x), LOW(x), HEEL(x)
	most = max(2.0, math.sqrt(HALF(DOME["nose"] - x)))
	over, beneath = 1 - OVER(x) / most, 1 - UNDER(x) / most
	if y > top:
		share = (y - top) / (SEAM(x) - top)
		tail = min(1.0, max(0.0, (56 - x) / 3))   # a fillet along the window, an even S over the tail
		share = FLARE(share) * (1 - tail) + (1 - share * share * (3 - 2 * share)) * tail
		grown = (1 - math.exp(-abaft / 0.25)) ** (1 - share)   # sharp at the stem, blunt by the window
		return plate_ + max(0.0, half * over - plate_) * share * grown
	if y > wide:
		half *= 1 - (1 - over) * ((y - wide) / (top - wide)) ** DOME["round"][0]
	elif y > low:
		half *= 1 - (1 - beneath) * ((wide - y) / (wide - low)) ** DOME["round"][1]
	else:   # it leaves the window along the window's own slope, turns under and arrives level
		edge, share = half * beneath, min(1.0, (low - y) / (low - foot))
		corner = max(0.3 * edge, min(edge, _least(x)), edge - half * (1 - beneath) * DOME["round"][1] / (wide - low) * (low - foot))
		a, b, thin = 0.0, 1.0, max(math.exp(-(max(0.0, corner - _least(x)) / 0.25) ** 2), min(1.0, max(0.0, (54 - x) / 2)))
		for _ in range(40):
			t = (a + b) / 2
			a, b = (t, b) if _turned(t, thin) < share else (a, t)
		half = edge * (1 - t) ** 3 + 3 * (1 - t) ** 2 * t * (edge + 0.9 * (corner - edge)) + 3 * (1 - t) * t * t * (0.9 * corner + 0.1 * _least(x)) + t ** 3 * _least(x)
	if x < 53.5:   # over the last of the tail she closes on her skeg in one even S
		share, tail, thin = min(1.0, max(0.0, 2 * (y - foot) / (SEAM(x) - foot))), min(1.0, (53.5 - x) / 2), _least(x)
		half = thin + max(0.0, half - thin) * (1 - tail + tail * share * share * (3 - 2 * share))
	return max(half, plate_)


UPPER, ROWS = 9, 14   # rings of the hull above the band and below it


def section(x):
	# One side of the hull at a station, from the edge to the keel, as (y, z)
	head, foot = LINE(x), stem_height(x) if x > FOREFOOT else 0.0
	upper = [(head + (foot - head) * t, side(x, head + (foot - head) * t)) for t in np.linspace(0, 1, UPPER)]
	if x > AHEAD:
		return upper
	keel = floor(x)
	boot = max(H["boot"], keel * 0.55)
	lower = [(boot * k / 2, max(0.05, under(x, boot * k / 2))) for k in (1, 2)]
	for i in range(1, ROWS - 1):
		t = 1 - (1 - i / (ROWS - 2)) ** 1.3
		y = boot + (keel - boot) * t
		lower.append((y, max(0.12, under(x, y))))
	return upper + lower


transom_x = line(H["transom"])


def displacement(draught=0.0):
	# Tonnes at the waterline, by the sections
	top, xs, areas = -L["waterline"]["band"], np.linspace(-76.4, DOME["nose"] - 0.01, 150), []
	for x in xs:
		ys = np.linspace(floor(x), top, 60)
		areas.append(2 * np.trapezoid([under(x, y) for y in ys], ys))
	return float(np.trapezoid(areas, xs)) * 1.025


# --- hull -------------------------------------------------------------------

def inside(c):
	return (0.15 if c[0] > 40 else 0, c[1] - 6 if c[1] < 0 else 0, 3 + abs(c[2]))


# the stations of her sections, which the decks' edges share: aft of the forefoot, and ahead of it
STATIONS = sorted({FOREFOOT, 67.68, 67.6, 67.55, 67.4, 67.25, 67.1, 66.9, 66.7, 66.3, 66.0, 65.5, 28.0, BREAK, HANGAR, -54.2, -54.6, -55.1, -55.6} | {float(x) for x in np.arange(-76, 66, STEP)} | {float(x) for x in np.arange(AHEAD, 66, 0.5)} | {50.25, 50.75, 51.1, 51.25, 51.75, 52.25, 52.75, 53.25}, reverse=True)
BOW = [77.55, 77.3] + [float(x) for x in np.arange(77, FOREFOOT + 0.2, -0.5)] + [FOREFOOT]


def transom():
	# The last section, on the transom's own slant: its head is the flight deck's end
	rows, head, first = section(-76.4), LINE(-77.7), LINE(-76.4)
	rows = [(y * head / first if y > 0 else y, z) for y, z in rows]
	return [(transom_x(y), y, side(max(transom_x(y), -77.7), y) if y > 0 else z) for y, z in rows]


RUNS = ((lambda x: 0.0, 2), (lambda x: H["boot"], 6), (lambda x: max(SEAM(x) + 0.1, KEEL(x) + 0.22), 1), (SEAM, 10), (TOP, 6), (WIDE, 9), (LOW, 8), (HEEL, 0))   # the forefoot's rows: the lines they run along, and how many to the next


def forefoot():
	# Her starboard side below the band from the stem back to AHEAD, with the dome in it: rows of points from the band down to the middle of
	# her underside, closer together toward the nose the blunter each row's end is. With them, which of the lines each row follows or lies under
	xs, rows, runs = [x for x in STATIONS if x >= AHEAD], [], []
	# the rings abaft run straight across the corner where her plating meets the skeg: her rows leave the last on its own line, and ease into the corner
	high, wide = np.array(section(AHEAD)[UPPER - 1:])[::-1].T
	across = lambda x, y: (np.interp(y, high, wide) - max(_least(x), plating(AHEAD, y))) * (1 - _eased((x - AHEAD) / 1.5)) if x < AHEAD + 1.5 and y > high[0] else 0.0
	for run, (line_, count) in enumerate(RUNS):
		for part in range(max(count, 1)):
			share = part / max(count, 1)
			if run == len(RUNS) - 2:
				share = _turned(share)
			after = RUNS[min(run + 1, len(RUNS) - 1)][0]
			level = lambda x: line_(x) + (after(x) - line_(x)) * share
			front = FOREFOOT if run == part == 0 else 66.8
			for _ in range(40):
				front = 0.5 * front + 0.5 * FRONT(level(front)) if run or part else FOREFOOT
			y = level(front)
			blunt = min(1.0, max(0.0, (-4.5 - y) / 2.6))
			blunt = blunt * blunt * (3 - 2 * blunt)
			front -= 0.045 * (1 - blunt) if run or part else 0   # room for the bar's round face, whose front is on the stem's line
			row = []
			for x in xs:
				# each column straight up and down abaft LEVEL; ahead of it drawn up behind the row's own front, closer together where that is blunt
				w = (FOREFOOT - x) / (FOREFOOT - LEVEL)
				close = _eased((-7.3 - y) / 0.7)
				if len(row) < 3:   # the first of them evenly apart where her stem is sharp, close to it round the nose
					w = close * w + (1 - close) * (FOREFOOT - xs[3]) / (FOREFOOT - LEVEL) * len(row) / 3
				if w < 1:
					x = front - (front - LEVEL) * ((1 - blunt) * w + blunt * w * (0.15 + 0.85 * w * (2 - w)))
					# no closer than 2 cm there, nor toward the foot, where her underside is level: points crowded beside the bar would lie in line
					x = min(x, front - 0.02 * len(row) * (1.0 if run == len(RUNS) - 1 else share if run == len(RUNS) - 2 else 1 - close))
				y = level(x)
				z = section(x)[UPPER - 1][1] if not (run or part) else _least(x) if len(row) == 0 or run == len(RUNS) - 1 else max(_least(x), under(x, y)) + across(x, y)
				row.append((x, y, z))
			rows.append(row)
			runs.append(run)
	return rows, runs


def hull():
	mesh = Mesh()
	rings = [[(x, y, z) for y, z in section(x)] for x in STATIONS] + [transom()]
	n, ahead = len(rings[-1]), sum(x >= AHEAD for x in STATIONS)
	faces, paints, points = [], [], [p for ring in rings for p in ring + [ring[-1]] * (n - len(ring))]
	for i in range(len(rings) - 1):
		for j in range(n - 1 if i >= ahead else UPPER - 1):
			faces.append((i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j))
			paints.append("grey" if j < UPPER - 1 else "boot" if j < UPPER + 1 else "antifouling")
	# below the band forward, and the strip that joins its closer rows to the first section aft of it
	fore, runs = forefoot()
	first, m = len(points), len(fore[0])
	points += [p for row in fore for p in row]
	bow, coats = [], []
	for j in range(len(fore) - 1):
		for i in range(m - 1):
			a, b, c, d = first + j * m + i, first + j * m + i + 1, first + (j + 1) * m + i + 1, first + (j + 1) * m + i
			quads = [(a, b, c, d)] if i else [(a, b, d), (b, c, d)]   # at the front three of its corners can lie in line
			bow += quads
			x, y, _ = (np.array(fore[j][i]) + fore[j + 1][i + 1]) / 2
			coats += ["boot" if runs[j] == 0 else "window" if runs[j] in (4, 5) and x > RUBBER(y) else "antifouling"] * len(quads)
	a, b, i, j = [first + j * m + m - 1 for j in range(len(fore))], [ahead * n + j for j in range(UPPER - 1, n)], 0, 0
	while i < len(a) - 1 or j < len(b) - 1:
		down = j == len(b) - 1 or (i < len(a) - 1 and points[a[i + 1]][1] >= points[b[j + 1]][1])
		if points[a[min(i + 1, len(a) - 1)]][1] == points[b[min(j + 1, len(b) - 1)]][1] and i < len(a) - 1 and j < len(b) - 1:
			faces.append((a[i], a[i + 1], b[j + 1], b[j]))
			i, j = i + 1, j + 1
		elif down:
			faces.append((a[i], a[i + 1], b[j]))
			i += 1
		else:
			faces.append((a[i], b[j + 1], b[j]))
			j += 1
		paints.append("boot" if min(points[a[i]][1], points[b[j]][1]) >= H["boot"] - 1e-6 else "antifouling")
	half = facing(Mesh().add(points, faces, paints, True), inside)
	half.faces, half.paints, half.smooth = half.faces + bow, half.paints + coats, half.smooth + [True] * len(bow)   # wound by their rows: over the dome they face up
	# ahead of the forefoot: the flare down to where the stem's rounded face takes over, that face's front on the stem's own line. The
	# rounding is let in over the first stations, where her tip closes it, and out over the last, where the sections aft end square
	bow, points, round_ = BOW, [], []
	foot = [np.array((x, section(x)[UPPER - 1][0], 0.0)) for x in bow]
	for i, x in enumerate(bow):
		way = unit(np.cross(foot[max(i - 1, 0)] - foot[min(i + 1, len(bow) - 1)], (0, 0, 1)))
		way = way * (1 if way[0] > 0 else -1)
		breadth = lambda u: side(*(foot[i] - way * u)[:2])
		flat, lean = breadth(0), 0.0
		for _ in range(4):   # an arc that lies on both plates where it leaves them: how far back that is, and their lean there
			u = flat * math.cos(lean)
			lean = math.atan2(breadth(u + 0.1) - breadth(u), 0.1)
		share = min(1.0, 0.5 * i, 0.5 * (len(bow) - 1 - i))
		end = foot[i] - way * u * share
		head = np.array((x, LINE(x), 0.0))
		for t in np.linspace(0, 1, UPPER):
			p = head + (end - head) * t
			points.append((p[0], p[1], side(p[0], p[1])))
		round_.append((np.array(points[-1]), way, lean, min(1.0, 0.5 * i)))
	points[-UPPER:] = rings[0][:UPPER]
	round_[-1] = (np.array(points[-1]), *round_[-1][1:])
	faces = [(i * UPPER + j, i * UPPER + j + 1, (i + 1) * UPPER + j + 1, (i + 1) * UPPER + j) for i in range(len(bow) - 1) for j in range(UPPER - 1)]
	half += facing(Mesh().add(points, faces, "grey", True), inside)
	mesh += half
	mesh += half.mirrored()
	# the stem's own narrow face, closed at the head by her tip
	points, m = [], 9
	for i, (p, way, lean, share) in enumerate(round_):
		share = min(share, 0.5 * (len(round_) - 1 - i))
		radius, most = p[2] / math.cos(lean), math.pi / 2 - lean
		for turn in np.linspace(-most, most, m):
			points.append((p[0], p[1], radius * math.sin(turn)) + way * share * radius * (math.cos(turn) - math.cos(most)))
	mesh += facing(Mesh().add(points, [(m * i + j, m * i + j + 1, m * i + m + j + 1, m * i + m + j) for i in range(len(round_) - 1) for j in range(m - 1)], "grey", True), lambda c: (1, 0, c[2]))
	head = section(bow[0])
	tip = (H["stem"][0][1], H["stem"][0][0], 0)
	loop = [(bow[0], y, z) for y, z in head]
	points = [tip] + loop + [(x, y, -z) for x, y, z in loop]
	m = len(loop)
	faces = [(0, 1 + i, 2 + i) for i in range(m - 1)] + [(0, 1 + m + i, 2 + m + i) for i in range(m - 1)] + [(0, m, 2 * m)]
	mesh += facing(Mesh().add(points, faces, "grey"), lambda c: (1, 0, c[2] * 6))
	# down the stem, round the dome's nose and along the keel: a narrow bar between the two sides, rounded to meet them; and the transom
	keel = [np.array(p) for p in [row[0] for row in fore] + fore[-1][1:] + [r[-1] for r in rings[ahead:]]]
	# the way each side leaves the bar, by the first of its points 5 cm off; under the nose by the fourth column's, the ones before it being close to the bar
	ups = [row[1:] for row in fore[:-1]] + [[row[max(i, 3)] for row in fore[-2::-1]] for i in range(len(fore[0]))] + [r[-2::-1] for r in rings[ahead:]]
	beside = [next(np.array(q) for q in up if math.dist(p, q) > 0.05) for p, up in zip(keel, ups)]
	points, m = [], 7
	for i, (p, q) in enumerate(zip(keel, beside)):
		along_ = keel[min(i + 1, len(keel) - 1)] - keel[max(i - 1, 0)]
		out = unit(np.array((-along_[1], along_[0], 0.0)))
		lean = min(math.radians(85), max(0.0, math.atan2(-(q - p) @ out, max(1e-6, q[2] - p[2])))) * min(1.0, i / 2, (len(keel) - 1 - i) / 2)
		for t in np.linspace(-1, 1, m):
			rise = p[2] * (math.cos(t * lean) - math.cos(lean)) / math.sin(lean) if lean > 0.02 else 0.0
			points.append((*(p + out * rise)[:2], p[2] * (math.sin(t * lean) / math.sin(lean) if lean > 0.02 else t)))
	paints = ["boot" if j < len(runs) and runs[j] == 0 else "window" if j < len(runs) and runs[j] in (4, 5) else "antifouling" for j in range(len(keel) - 1) for _ in range(m - 1)]
	mesh.add(points, [(i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j) for i in range(len(keel) - 1) for j in range(m - 1)], paints, True)
	last = rings[-1]
	points = [q for p in last for q in (p, (p[0], p[1], -p[2]))]
	paints = ["grey" if last[i][1] > 0.01 else "boot" if last[i][1] > H["boot"] else "antifouling" for i in range(len(last) - 1)]
	mesh += facing(Mesh().add(points, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(len(last) - 1)], paints), lambda c: (-1, 0, 0))
	return mesh


def appendages():
	b, mesh, paint = L["below"], Mesh(), "antifouling"
	half = Mesh()
	(x0, y0), (x1, y1) = b["keels"]["root"]
	loops = []
	for i, x in enumerate(np.linspace(x0, x1, 18)):
		y = y0 + (y1 - y0) * i / 17
		z = under(x, y)
		out = unit((0, -(under(x, y + 0.2) - under(x, y - 0.2)) / 0.4, 1))
		reach = b["keels"]["depth"] * min(1, 0.15 + min(i, 17 - i) / 2.5)
		root, tip = np.array([x, y, z]) - out * 0.15, np.array([x, y, z]) + out * reach
		across = np.array([0, out[2], -out[1]])
		loops.append([root + across * 0.08, tip + across * 0.02, tip - across * 0.02, root - across * 0.08])
	half += loft(loops, paint)
	s = b["shafts"]
	start, end = np.array([*s["leaves"], s["z"]]), np.array([*s["screw"], s["z"]])
	along = unit(end - start)
	half += tube(start - along * 3, end + along * 0.2, s["radius"], segments=16, paint=paint)
	for x in s["brackets"]:
		p = start + along * ((x - start[0]) / along[0])
		half += lathe(p - along * 0.8, along, [(0, 0.4), (0.15, 0.5), (1.45, 0.5), (1.6, 0.4)], 16, paint)
		for lean in (-0.6, 0.25):
			way = unit((0, 1, lean))
			top = p + way * 0.3
			while top[1] < 0 and (top[1] < KEEL(x) + 0.35 or abs(top[2]) > under(x, top[1]) - 0.15):
				top = top + way * 0.1
			ring = lambda c, w: [c + (a * w, 0, 0) + np.cross(way, (1, 0, 0)) * e * 0.09 for a, e in ((0.5, 0), (0.2, 1), (-0.3, 0.8), (-0.5, 0), (-0.3, -0.8), (0.2, -1))]
			half += loft([ring(p, 0.8), ring(top, 1.0)], paint)
	w = b["screws"]
	hub = end + along * 0.2
	half += lathe(hub, along, [(0, w["hub"] * 0.85), (0.3, w["hub"]), (1.0, w["hub"] * 0.9), (1.6, w["hub"] * 0.35), (1.7, 0)], 20, "bronze")
	from shape import basis
	u, v, _ = basis(along)
	for i in range(w["blades"]):
		angle, loops = 2 * math.pi * i / w["blades"], []
		for t in np.linspace(0, 1, 9):
			r = w["hub"] * 0.8 + (w["radius"] - w["hub"] * 0.8) * t
			skew, pitch = angle + 0.55 * t * t, math.atan2(4.6 / (2 * math.pi), r)
			chord = 1.9 * (0.62 + 0.9 * t - 1.35 * t ** 3) if t < 1 else 0.15
			radial, tangent = u * math.cos(skew) + v * math.sin(skew), -u * math.sin(skew) + v * math.cos(skew)
			way = tangent * math.cos(pitch) + along * math.sin(pitch)
			normal = np.cross(radial, way)
			c, thick = hub + along * 0.55 + radial * r, 0.1 * (1 - 0.85 * t)
			loops.append([c + way * chord * a + normal * thick * e for a, e in ((0.5, 0), (0.2, 1), (-0.25, 0.8), (-0.5, 0), (-0.25, -0.5), (0.2, -0.6))])
		half += loft(loops, "bronze", True)
	r = b["rudders"]
	foil = lambda y, chord, thick, lead: [(r["x"] + lead - chord * q, y, r["z"] + thick * h / 2) for q, h in ((0, 0), (0.05, 0.6), (0.25, 1), (0.6, 0.7), (1, 0.06), (0.6, -0.7), (0.25, -1), (0.05, -0.6))]
	head = KEEL(r["x"]) - 0.35
	half += loft([foil(r["foot"], r["chord"] * 0.75, r["thickness"] * 0.7, r["chord"] * 0.28), foil(head, r["chord"], r["thickness"], r["chord"] * 0.36)], paint, True)
	half += tube((r["x"], head - 0.1, r["z"]), (r["x"], KEEL(r["x"]) + 0.8, r["z"]), 0.55, segments=16, paint=paint)
	mesh += half
	mesh += half.mirrored()
	# the skeg on the centreline
	xs, loops = np.linspace(-20, -46, 12), []
	for i, x in enumerate(xs):
		foot = KEEL(-12) - 0.02 + 1.9 * max(0, (i - 7) / 4) ** 2
		loops.append([(x, foot, 0.12), (x, KEEL(x) + 0.3, 0.3), (x, KEEL(x) + 0.3, -0.3), (x, foot, -0.12)])
	mesh += loft(loops, paint)
	return mesh


# --- decks ------------------------------------------------------------------

def hangar_face(y):
	(y0, x0), (y1, x1) = AFTER["hangar"]
	return x0 + (x1 - x0) * (y - y0) / (y1 - y0)


def decks():
	mesh = Mesh()
	# the forecastle, cambered
	xs = BOW + [x for x in STATIONS if 28 <= x < FOREFOOT]
	points = []
	for x in xs:
		y, z = section(x)[0]
		c = 0.14 * min(1, z / 8)
		points += [(x, y, z), (x, y + c * 0.75, z / 2), (x, y + c, 0), (x, y + c * 0.75, -z / 2), (x, y, -z)]
	faces = [(5 * i + j, 5 * i + j + 1, 5 * i + j + 6, 5 * i + j + 5) for i in range(len(xs) - 1) for j in range(4)]
	mesh += facing(Mesh().add(points, faces, "deck"), lambda c: (0, 1, 0))
	# the main deck: across her, then a strip each side of the after house, clear of the hangars' bays
	flat = lambda rows: facing(Mesh().add([p for row in rows for p in row], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(rows) - 1)], "deck"), lambda c: (0, 1, 0))
	edge = lambda x: np.array([x, *section(x)[0]])
	mesh += flat([(edge(x), edge(x) * (1, 1, -1)) for x in STATIONS if -36 <= x <= 28])
	for s in (1, -1):
		low = LINE(BREAK)
		last = hangar_face(low) + 0.01
		mesh += flat([(edge(x) * (1, 1, s), (x, LINE(x), 7.6 * s)) for x in STATIONS if BREAK <= x <= -36] + [((last, low, s * side(last, low)), (last, low, 7.6 * s))])
	# the flight deck, from under the hangars' face to the transom's head
	x = AFTER["hangar"][0][1] + 0.12
	flight = [(q, FLIGHT(q), side(q, FLIGHT(q)) - 0.05) for q in np.linspace(x, HANGAR + 0.2, 5)] + [(q, *section(q)[0]) for q in STATIONS if -76.4 < q <= HANGAR] + [transom()[0]]
	mesh += flat([(p, np.multiply(p, (1, 1, -1))) for p in flight])
	return mesh


# --- the forward house ------------------------------------------------------

def house_side(y):
	z, lean, y0 = HOUSE["side"]
	return z - lean * (y - y0)


def between_(knots, y):
	# [(y, value...)], straight and run on past the ends
	(a, *p), (b, *q) = knots[0], knots[-1]
	t = (y - a) / (b - a)
	return [u + (v - u) * t for u, v in zip(p, q)]


def front(y):
	x, z = between_(HOUSE["front"], y)
	return np.array([x, y, z])


def shoulder(y):
	# The first level's front, flush with the box under the bridge and then slanting back to her side
	x, z, end = between_(HOUSE["fore"], y)
	return [np.array([x, y, z]), np.array([end, y, house_side(y)])]


def corner(y):
	return np.array([between_(HOUSE["corner"], y)[0], y, house_side(y)])


def back(y, z):
	# The face the after arrays stand on
	a, b, c, d = HOUSE["back"]
	return np.array([(d + b * y + c * z) / a, y, z])


def after_end(y):
	x, lean, y0 = HOUSE["aft"]
	return x + lean * (y - y0)


def tray(p, tops, deck, wall=0.12, after=False):
	# A platform hung on the house's side: three flat plates leaning in from its foot, the last,
	# `after`, the after arrays' own face run on outboard; solid to its deck, a bulwark over it
	y0, *foot = p["foot"]
	foot = [np.array(q, float) for q in foot]

	def ring(y, inward=0.0):
		lines = []
		for a, b, lean in zip(foot, foot[1:], p["lean"]):
			way = unit(b - a)
			n = np.array([-way[1], way[0]])
			n = n if n @ (foot[0] + foot[3] - 2 * a) > 0 else -n
			lines.append((a + n * (lean * (y - y0) + inward), way))
		cross = lambda p, q: p[0] + p[1] * np.linalg.solve(np.stack([p[1], -q[1]], 1), q[0] - p[0])[0]
		if after:
			a, b = back(y, 8.0)[[0, 2]], back(y, 10.0)[[0, 2]]
			lines[2] = (a + np.array([inward / HOUSE["back"][0], 0]), unit(b - a))
		ends = lines[0][0] - lines[0][1] * 0.5, back(y, house_side(y))[[0, 2]] + (inward / HOUSE["back"][0], 0) if after else lines[2][0] + lines[2][1] * (np.linalg.norm(foot[3] - foot[2]) + 0.5)
		return [np.array([x, y, z]) for x, z in (ends[0], cross(lines[0], lines[1]), cross(lines[1], lines[2]), ends[1])]

	def floor(y):
		r = ring(y)
		return [r[0] - at(0, 0, 1.0)] + r + [r[3] - at(0, 0, 0.5 if after else 1.0) + at(0.6 if after else 0, 0, 0)]
	at = lambda x, y, z: np.array([x, y, z], float)
	mesh = loft([floor(y0), floor(deck)], ends=("grey", "deck"))
	for k, top in enumerate(tops):
		mesh += loft([[ring(y)[k], ring(y)[k + 1], ring(y, wall)[k + 1], ring(y, wall)[k]] for y in (deck - 0.02, top)])
	return mesh, ring


def passages(mesh, wall, p, slant):
	# A dark way through each slanting wall: the wall's own faces come out of the mesh and go back pierced
	out = Mesh()
	for s in (1, -1):
		face = wall if s > 0 else Face(wall.origin * (1, 1, -1), wall.normal * (1, 1, -1), UP)
		on = lambda f: all(abs(face.flat(q)[0]) < 9 and abs((np.array(q) - face.origin) @ face.normal) < 0.03 and q[2] * s > 0 for q in f)
		keep = [i for i, f in enumerate(mesh.faces) if not on([mesh.points[k] for k in f])]
		assert len(mesh.faces) - len(keep) in (2, 4), f"{len(mesh.faces) - len(keep)} faces on the slanting wall"
		mesh.faces, mesh.paints, mesh.smooth = ([listed[i] for i in keep] for listed in (mesh.faces, mesh.paints, mesh.smooth))
		corners = [face.flat(np.array(q) * (1, 1, s)) for q in (slant[0][0], slant[0][1], slant[1][1], slant[1][0])]
		way = np.sign(corners[0][0] - corners[1][0])
		u = [corners[0][0] - way * d for d in p["across"]]
		v0, v1 = p["foot"] - 5.3, p["head"] - 5.3
		if u[0] > u[1]:
			u = u[::-1]
		hole = rounded([(u[0], v0), (u[1], v0), (u[1], v1), (u[0], v1)], 0.42, 5)
		out += face.sheet(corners, [hole])
		out += face.recess(hole, p["deep"], "grey", "dark")
	return out


def forward():
	h, d = HOUSE, HOUSE["decks"]
	mesh = Mesh()
	at = lambda x, y, z: np.array([x, y, z], float)
	# the first level, her sides' own plating carried up
	first, second, shelf = d["first"], d["second"], h["shelf"]
	# as far as the shelf its after end runs in at the slant to the fore stack's foot, a passage forward through it
	x0, z0, run = shelf["slant"]
	edge = lambda y: [at(x0 + run * (house_side(y) - z0), y, house_side(y)), at(x0, y, z0), at(shelf["end"], y, z0)]
	mesh += solid([shoulder(y) + edge(y) for y in (5.3, first)], ends=("grey", "deck"))
	# the second, its corners cut off for the forward arrays
	mesh += solid([[front(y), corner(y)] + edge(y) for y in (first, shelf["height"])], ends=("grey", "deck"))
	end = lambda y: shelf["wall"][0] + shelf["wall"][1] * (y - shelf["wall"][2])
	mesh += solid([[front(y), corner(y), at(end(y), y, house_side(y))] for y in (shelf["height"], second)], ends=("grey", "deck"))
	slant = [edge(y) for y in (5.3, shelf["height"])]
	wall = Face((slant[0][0] + slant[0][1]) / 2, (-1, 0, run), UP)
	mesh += passages(mesh, wall, shelf["passage"], slant)
	# the side's plate, faired down to the shelf
	r, y = shelf["fillet"], shelf["height"]
	arc = [(end(y + r * (1 - math.sin(t))) - r * 0.9 * (1 - math.cos(t)), y + r * (1 - math.sin(t))) for t in np.linspace(0, math.pi / 2, 9)]
	gusset = [(end(y + r) + 0.3, y + r)] + arc + [(end(y) + 0.3, y)]
	mesh += loft([[(x, q, house_side(q) - k) for x, q in gusset] for k in (0.10, 0.0)]).both()
	# up to the bridge's sill, its after corners cut off for the after ones
	step, sill, upper = d["step"], d["sill"], d["upper"]
	inner = h["inner"]
	tower = lambda y, z: [front(y), corner(y), back(y, house_side(y)), back(y, z)]
	mesh += solid([tower(second, inner[0]), tower(step, inner[0])], ends=("grey", "deck"))
	mesh += solid([tower(step, inner[1]), tower(sill, inner[1])], ends=("grey", "deck"))
	# the after half, a level higher
	# level with the bridge's roof, open from side to side round the mast, a block for each after dome standing on it
	u = h["upper"]
	def rim(y):
		t = (y - sill) / (upper - sill)
		x, z, side = (a + (b - a) * t for a, b in zip((*u["front"][:2], u["side"][0]), (*u["front"][2:], u["side"][1])))
		return [at(x, y, z), back(y, side), back(y, inner[1])]
	mesh += solid([rim(sill), rim(u["deck"])], ends=("grey", "deck"))
	x, z = u["inner"]
	mesh += loft([rim(y) + [at(x, y, z)] for y in (u["deck"] - 0.05, upper)], ends=("grey", "deck")).outward().both()
	# the pilothouse: its band of windows, then the roof's slope
	b = h["bridge"]
	y0, y1, y2 = b["heights"]
	ring = lambda name, y: [at(x, y, z) for x, z in b[name]]
	mesh += solid([ring("sill", y0), ring("eave", y1)])
	mesh += solid([ring("eave", y1), ring("roof", y2)], ends=("grey", "deck"))
	# the mast's own house over it
	m = h["masthouse"]
	mesh += solid([[at(x, y, z) for x, z in m[name]] for name, y in zip(("foot", "top"), m["heights"])], ends=("grey", "deck"))
	# the box under the bridge windows, a notch in its head
	f = h["front_box"]
	halves = [[at(x, y, z), at(27.6, y, r)] for y, (x, z), r in zip(f["heights"], f["front"], f["root"])]
	mesh += solid(halves[:4], ends=("grey", "deck"))
	half, y = f["notch"][0], f["heights"]
	for s in (1, -1):
		loops = [[(p[0][0], p[0][1], s * half), p[0] * (1, 1, s), p[1] * (1, 1, s), (27.6, p[0][1], s * half)] for p in halves[3:5]]
		mesh += loft(loops, "grey", ends=("grey", "canvas"))
	x = [halves[k][0][0] - f["notch"][2] for k in (3, 4)]
	mesh += loft([[(x[0] - 0.4 * k, y[3 + k], half), (27.6, y[3 + k], half), (27.6, y[3 + k], -half), (x[0] - 0.4 * k, y[3 + k], -half)] for k in (0, 1)], "grey", ends=("grey", "canvas"))
	# the wings and the jammers' platforms
	w, s = h["wing"], h["sponson"]
	half, ring = tray(w, w["top"], w["deck"], after=True)
	# the screen on its forward plate
	(a, b), (c, d) = ring(w["top"][0])[:2], ring(w["top"][0], 0.05)[:2]
	up = at(0, w["screen"] - w["top"][0], 0)
	half += loft([[a, b, d, c], [a + up, b + up, d + up, c + up]])
	# what carries its after end: the arrays' face run out past the house's corner, sloping back under to its side
	y, x = w["gusset"]
	low, high = [lambda z, q=q: back(q, z) for q in (y, w["foot"][0] + 0.01)]
	tip, z0, z1 = w["foot"][4][1], house_side(y) - 0.02, house_side(w["foot"][0]) - 0.02
	half += loft([[low(z0), low(z0 + 0.01), at(x, y, z0 + 0.01), at(x, y, z0)], [high(z1), high(tip), at(x, w["foot"][0] + 0.01, z1 + 0.01), at(x, w["foot"][0] + 0.01, z1)]])
	half += tray(s, [], s["top"])[0]
	mesh += half
	mesh += half.mirrored()
	return mesh


# --- the stacks -------------------------------------------------------------

def stack(s):
	# A casing of leaning plates, stepped down aft, its head open round the uptakes
	mesh = Mesh()
	z0, lean, taper, x0 = s["side"]
	half = lambda x, y: z0 - lean * (y - 10) + taper * (x - x0)
	fore = lambda y: s["front"][0] + s["front"][1] * (y - 10)
	foot = s["foot"]
	loop = lambda y, x1: [np.array([fore(y), y, half(fore(y), y)]), np.array([x1, y, half(x1, y)])]
	for i, (x1, k, head) in enumerate(s["back"]):
		last = i == len(s["back"]) - 1
		aft = lambda y: x1 + k * (y - 10)
		a, b = whole(loop(foot, aft(foot))), whole(loop(head, aft(head)))
		if not last:
			mesh += loft([a, b], "grey", ends=("grey", "deck"))
			foot = head
			continue
		skin = loft([a, b], "grey", caps=(False, False))
		c = sum(b) / 4
		mesh += facing(skin, lambda q: (q - c) * (1, 0, 1))
		face = Face((c[0], head, 0), UP, (1, 0, 0))
		outline = [face.flat(p) for p in b]
		mouth = inset(outline, 0.16)
		mesh += face.sheet(outline, [mouth], "grey")
		mesh += face.recess(mouth, 1.1, "soot", "soot")
		for x, r in s["pipes"]:
			mesh += pipe((x, head - 1.1, 0), r, 0.95)
	return mesh


def pipe(foot, radius, height):
	# An uptake's end: a thin round wall, black inside
	outer = lathe(foot, UP, [(0, radius), (height, radius)], 28, "soot")
	outer.faces, outer.paints, outer.smooth = outer.faces[:-1], outer.paints[:-1], outer.smooth[:-1]
	mesh, n = outer, 28
	x, y, z = foot
	ring = lambda r, h: [(x + r * math.cos(2 * math.pi * k / n), y + h, z + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
	points = ring(radius, height) + ring(radius - 0.05, height) + ring(radius - 0.05, 0.05)
	c = np.array([x, y + height, z])
	mesh += facing(Mesh().add(points, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], "soot"), lambda q: UP)
	mesh += facing(Mesh().add(points, [(n + k, n + (k + 1) % n, 2 * n + (k + 1) % n, 2 * n + k) for k in range(n)], "soot", True), lambda q: (c - q) * (1, 0, 1))
	mesh += facing(Mesh().add(points, [tuple(range(2 * n, 3 * n))], "soot"), lambda q: UP)
	return mesh


def stacks():
	mesh = stack(L["stacks"]["fore"])
	mesh += stack(L["stacks"]["aft"])
	# the low block abaft the after stack, the close-in gun's seat
	b = L["stacks"]["block"]
	top, foot = b["top"], L["after"]["deck"] - 0.1
	points = [(top[0][0] + 0.15, foot)] + [(top[0][0] + 0.15, top[0][1])] + [tuple(p) for p in top] + [(b["back"], foot)]
	z = b["z"]
	paints = ["grey"] + ["deck" if abs(p[1] - q[1]) < 0.3 else "grey" for p, q in zip(points[1:], points[2:])] + ["grey"]
	mesh += loft([[(x, y, -z) for x, y in points], [(x, y, z) for x, y in points]], paints, ends=("grey", "grey"))
	return mesh


# --- the after house and the hangars ----------------------------------------

ROOF = line(AFTER["roof"])   # her deck's height over the after house, which dips between its stack and the hangars


def after():
	a = AFTER
	low, high = a["heights"]
	loop = lambda name, y: [np.array([x, y, z]) for x, z in a[name]["starboard"]] + [np.array([x, y, -z]) for x, z in a[name]["port"][::-1]]
	# the two sides have different corners: each is lofted to the centreline by itself
	mesh, knots = Mesh(), [x for x, _ in a["roof"]]
	for side_, s in (("starboard", 1), ("port", -1)):
		foot, head = (np.array(a[name][side_], float) for name in ("foot", "head"))
		t = sorted({*range(len(head)), *(float(np.interp(-x, -head[:, 0], np.arange(len(head)))) for x in knots)})
		foot, head = (np.array([[np.interp(k, np.arange(len(line)), line[:, i]) for i in (0, 1)] for k in t]) for line in (foot, head))
		loops = [[(foot[0, 0], low, 0.0)] + [(x, low, s * z) for x, z in foot] + [(foot[-1, 0], low, 0.0)],
			[(head[0, 0], ROOF(head[0, 0]), 0.0)] + [(x, ROOF(x), s * z) for x, z in head] + [(head[-1, 0], ROOF(head[-1, 0]), 0.0)]]
		half = loft(loops, "grey", ends=("grey", "deck"))
		# the deck over it follows its dip, so it is laid in strips and not as one lid
		n = len(loops[0])
		lid = next(i for i, f in enumerate(half.faces) if set(f) == set(range(n, 2 * n)))
		half.faces, half.paints, half.smooth = ([q for i, q in enumerate(listed) if i != lid] for listed in (half.faces, half.paints, half.smooth))
		edge = [np.array(p, float) for p in loops[1][1:-1]]
		strips = [q for p in edge for q in (p * (1, 1, 0), p)]
		half += facing(Mesh().add(strips, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(edge) - 1)], "deck"), lambda c: UP)
		keep = [i for i, f in enumerate(half.faces) if any(abs(half.points[k][2]) > 1e-6 for k in f)]   # nothing down the middle
		mesh.add(half.points, [half.faces[i] for i in keep], [half.paints[i] for i in keep], [half.smooth[i] for i in keep])
	# the hangars' face runs on down to the flight deck
	return bays(mesh, hangar_face) + shoulders(hangar_face)


def shoulders(x):
	# Where her side's edge drops to the flight deck: her plating carried on aft to the hangars' face, and the inside of what stands up abaft it
	low, half = LINE(BREAK), Mesh()
	edge = inverse(lambda q: LINE(-q) * -1, -BREAK, -HANGAR)   # the station where the edge stands at a height
	meet = next(q for q in np.arange(BREAK, HANGAR, -0.01) if LINE(q) > 3.1 + (q - x(3.1)) / (x(4.1) - x(3.1)))
	ys = [low] + [y for y in np.linspace(low, LINE(meet), 9)][1:]
	points = [p for y in ys for p in ((-edge(-y), y, side(-edge(-y), y)), (x(y), y, side(x(y), y)))]
	half += facing(Mesh().add(points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(ys) - 1)], "grey"), lambda c: (0, 0, 1))
	xs = [float(meet)] + [q for q in STATIONS if HANGAR <= q < meet - 0.02]
	row = lambda t, d: [(q, y, side(q, y) - d) for q in xs for y in [LINE(q) + (min(FLIGHT(q), LINE(q)) - 0.02 - LINE(q)) * t]]
	faces = [(i, i + 1, len(xs) + i + 1, len(xs) + i) for i in range(len(xs) - 1)]
	half += facing(Mesh().add(row(0, 0) + row(0, 0.08), faces, "grey"), lambda c: (0, 1, 0))
	for t in (0, 0.25, 0.5, 0.75):
		half += facing(Mesh().add(row(t, 0.08) + row(t + 0.25, 0.08), faces, "grey"), lambda c: (0, 0, -1))
	return half + half.mirrored()


def bays(mesh, x):
	# The hangars behind their doors: the face's plating comes out and goes back pierced, a dark bay behind each opening
	low, high = AFTER["heights"]
	g, foot = L["flight"]["doors"], AFTER["hangar"][0][0]
	face = Face((x(low), low, 0), (-(high - foot), x(high) - x(foot), 0), UP)
	# (and the floor and the wall inside it, which would cross the bays)
	on = lambda f: all(abs((np.array(q) - face.origin) @ face.normal) < 0.02 for q in f) or all(abs(q[1] - low) < 1e-6 for q in f) or all(abs(q[0] + 52) < 1e-6 for q in f)
	keep = [i for i, f in enumerate(mesh.faces) if not on([mesh.points[k] for k in f])]
	assert len(mesh.faces) - len(keep) >= 3, "the hangars' face is not where it was"
	mesh.faces, mesh.paints, mesh.smooth = ([listed[i] for i in keep] for listed in (mesh.faces, mesh.paints, mesh.smooth))
	place = lambda y, z: face.flat((x(y), y, z))
	half = AFTER["head"]["port"][-1][1]
	deck, wide = LINE(BREAK), AFTER["foot"]["starboard"][-1][1]
	hull = [(y, side(x(y), y)) for y in np.linspace(foot, deck, 9)]
	rim = [(deck + 0.01, wide + (half - wide) * (deck - low) / (high - low)), (high, half)]
	outline = [place(y, z) for y, z in hull + rim + [(y, -z) for y, z in (hull + rim)[::-1]]]
	sill, holes = L["flight"]["doors"].get("sill", FLIGHT(x(foot)) + 0.03), []
	for s in (1, -1):
		za, zb = (z * s for z in g["z"])
		holes.append([place(y, z) for y, z in ((sill, za), (sill, zb), (g["head"], zb), (g["head"], za))])
	mesh += face.sheet(outline, holes)
	for h in holes:   # level inside, whatever the face's lean
		centre = sum(np.asarray(q) for q in h) / 4
		front = [face.at(*(q + np.sign(q - centre) * 0.01)) for q in h]   # its edges just behind the plating
		back = [np.array([-45.0, q[1], q[2]]) for q in front]
		faces = [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)] + [(4, 5, 6, 7)]
		middle = sum(front + back) / 8
		mesh += facing(Mesh().add(front + back, faces, "dark"), lambda c, m=middle: m - c)
	return mesh


def arrays():
	# The four radar faces: flat covers standing off the house's plating
	a, out = L["arrays"], {}
	for end in ("forward", "aft"):
		n = np.array(a[end]["normal"])
		corners = [np.array(c, float) - n * (np.array(c) @ n - a[end]["d"]) for c in a[end]["corners"]]
		deep = 0.75
		centre = sum(corners) / len(corners)
		order = corners if sum(np.cross(p - centre, q - centre) for p, q in zip(corners, corners[1:] + corners[:1])) @ n > 0 else corners[::-1]
		frame = loft([[c - n * deep for c in order], [c - n * 0.04 for c in order]], "grey")
		face = Face(centre, n)
		inner = inset([face.flat(c) for c in order], 0.10)
		frame += face.slab(inner, 0.0, 0.06, "panel", "panel")
		out[end] = frame
	mesh = Mesh()
	for m in out.values():
		mesh += m
		mesh += m.mirrored()
	return mesh


def deckhouse():
	mesh = forward()
	mesh += after()
	mesh += arrays()
	return mesh
