# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon FGR4's outer shape as functions, in the working frame:
# millimetres, s aft from the radome's tip, y out to starboard, z up from the
# tip (claude/plans/air-typhoon.md, Contract). Every number is in facts.json:
# its lines and points were solved from 31 photos together with their cameras.
# The shape is as dvids8904926 shows it, in level flight. numpy only: build.py
# makes the mesh, and the photos are laid on this without Blender.
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
LAYOUT = FACTS["layout"]
SHAPE = FACTS["shape"]
POINT = {k: np.array(v["at"], float) for k, v in LAYOUT["points"].items()}


def curved(points):
	# A monotone cubic (Fritsch-Carlson) through (x, value...) points, held level past its ends
	p = np.asarray(points, float)
	p = p[np.argsort(p[:, 0], kind="stable")]
	x, y = p[:, 0], p[:, 1:]
	h = np.diff(x)[:, None]
	d = np.diff(y, axis=0) / h
	inner = np.zeros((0, y.shape[1]))
	if len(d) > 1:
		a, b, u, v = d[:-1], d[1:], 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
		same = a * b > 0
		inner = np.where(same, (u + v) / (u / np.where(same, a, 1) + v / np.where(same, b, 1)), 0)
	m = np.vstack([d[:1], inner, d[-1:]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = ((v - x[i]) / h[i, 0])[..., None]
		out = (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]
		return out[..., 0] if y.shape[1] == 1 else out

	return at


def blunt(points):
	# As curved(), for a thickness by the share of the chord: it grows as the root of the distance at the nose, which rounds it
	line = curved([[k ** 0.5, v] for k, v in points])
	return lambda share: line(np.sqrt(np.clip(share, 0, 1)))


def ease(x, a, b):
	t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def through(points, columns, creases=()):
	# A section through its points on a cubic spline by their spacing, cut at
	# the creases. columns: how many steps each span takes. (stations, points, 2) -> (stations, sum + 1, 2)
	p = np.asarray(points, float)
	n = p.shape[1]
	step = np.sqrt(np.linalg.norm(np.diff(p, axis=1), axis=2)) + 1e-6   # centripetal, so a short span beside a long one does not loop
	m0, m1 = np.zeros((len(p), n - 1, 2)), np.zeros((len(p), n - 1, 2))
	slope = np.diff(p, axis=1) / step[..., None]
	cut = {0, n - 1, *creases}
	for i in range(n):
		if i in cut:
			continue
		a, b = step[:, i - 1, None], step[:, i, None]
		m = (slope[:, i - 1] * b + slope[:, i] * a) / (a + b)
		m1[:, i - 1], m0[:, i] = m, m
	for i in range(n - 1):   # at a crease or an end the curve leaves with no bend of its own
		first, last = i in cut, i + 1 in cut
		if first:
			m0[:, i] = slope[:, i] if last else 1.5 * slope[:, i] - 0.5 * m1[:, i]
		if last and not first:
			m1[:, i] = 1.5 * slope[:, i] - 0.5 * m0[:, i]
	out = []
	for i in range(n - 1):
		t = np.linspace(0, 1, columns[i] + 1)[None, : None if i == n - 2 else -1, None]
		h = step[:, i, None, None]
		out.append((1 + 2 * t) * (1 - t) ** 2 * p[:, i, None] + t * (1 - t) ** 2 * h * m0[:, i, None] + t * t * (3 - 2 * t) * p[:, i + 1, None] + t * t * (t - 1) * h * m1[:, i, None])
	return np.concatenate(out, 1)


def rings(s, section):
	# (stations, columns, 2) -> (stations, columns, 3)
	return np.concatenate([np.broadcast_to(np.asarray(s, float)[:, None, None], (*section.shape[:2], 1)), section], 2)


def both(p, middle=True):
	# A starboard half's rings carried round to port. middle: both its ends lie on the middle plane
	other = p[:, ::-1] * [1, -1, 1]
	return np.concatenate([p, other[:, 1:-1] if middle else other], 1)


# --- middle line --------------------------------------------------------------
CROWN = curved(SHAPE["crown"]["nose"] + SHAPE["crown"]["canopy"][1:] + SHAPE["crown"]["aft"])
KEEL = curved(SHAPE["keel"]["line"])
FILL, SHOULDER = curved(SHAPE["fill"]["crown"]), curved(SHAPE["fill"]["shoulder"])     # what the skin over the engines stands outside its sections
_foot = curved([[k[0], k[1], k[2]] for k in SHAPE["foot"]["knots"]])
WIDE = curved(SHAPE["nose"]["wide"])
FULL = curved(SHAPE["nose"]["full"])
GLASS = SHAPE["foot"]["from"]     # the windscreen's foot on the middle plane
RADOME = SHAPE["nose"]["joint"]
RADOME_EDGE = [(lambda k: lambda z: np.interp(z, k[:, 0], k[:, 1]))(np.array(SHAPE["nose"]["edge"][word], float)) for word in ("starboard", "port")]     # the radome's after edge by height


def FOOT(s):
	# Where the canopy, then the spine, stands on the body
	p = _foot(s)
	p[..., 1] += FILL(s)
	return p


def nose(s, turn):
	# The radome and the first of the skin behind it: (y, z) at a turn (radians) from up toward starboard
	top, bottom, half = CROWN(s), KEEL(s), WIDE(s)
	across, up = np.sin(turn), np.cos(turn)
	full = np.where(up < 0, 2 / FULL(s), 1.0)     # below its widest it fills out toward its corners
	return half * np.sign(across) * np.abs(across) ** full, (top + bottom) / 2 + (top - bottom) / 2 * np.sign(up) * np.abs(up) ** full


# --- body -----------------------------------------------------------------------
# Half sections through named points, from the foot of the canopy or the spine
# out and down. Ahead of the intake the body goes on under itself to its keel
# (`fore`). The intake's flare starts at the ramp's corner as a lip standing
# clear of the belly and joins the body's side at JOIN; from there back one skin
# runs round the wing's root and the missiles' troughs to the belly (`aft`)
def _table(entry):
	stations = sorted(entry["sections"], key=float)
	knots = np.array([[float(s), *np.ravel(entry["sections"][s])] for s in stations], float)
	line = curved(knots)
	return lambda s: line(np.asarray(s, float)).reshape(*np.shape(s), -1, 2)


_side, _waist, _under, _flank, _ridge, _brow, _lower = (_table(SHAPE[k]) for k in ("upper", "waist", "under", "flank", "ridge", "brow", "lower"))
MOUTH, JOIN, END = 4766.0, 5428.0, float(SHAPE["end"]["station"])
CORNER = 4124.0   # the ramp's corner, where the flare starts
SAG = curved(SHAPE["trough"]["sag"])
LEAN = curved(SHAPE["end"]["lean"])
SHELF = np.array(SHAPE["shelf"]["line"], float)
SIDE, UNDER, FLANK, LOWER = (6, 6, 6, 6, 6), (6, 6, 6, 6, 6, 6), (4, 6, 6, 8), (5, 5, 5, 9, 8, 8)


def upper(s):
	p = _side(s)
	p[..., 0, :] = _foot(s)
	return p


def filled(p):
	# The rings' upper part moved out by the fill: the crown's where it faces up, the shoulder's lower down, none by the waist
	q = p[:, : FOLD + 1]
	along = np.gradient(q[..., 1:], axis=1)
	out = np.stack([-along[..., 1], along[..., 0]], -1) / np.maximum(np.linalg.norm(along, axis=2, keepdims=True), 1e-9)
	out[:, 0] = [0, 1]
	faces = np.degrees(np.arctan2(out[..., 1], out[..., 0]))
	crown, shoulder = FILL(q[..., 0]), SHOULDER(q[..., 0])
	amount = np.where(faces > 28, shoulder + (crown - shoulder) * ease(faces, 28.0, 85.0), shoulder * ease(faces, -22.0, 30.0))
	q[..., 1:] += out * (amount * ease(FOLD - np.arange(FOLD + 1), 0, 7))[..., None]
	return p


def under(s):
	p = np.concatenate([_waist(s), _under(s)], -2)
	p[..., -1, :] = np.stack([np.zeros(np.shape(s)), KEEL(s)], -1)
	return p


def lower(s):
	# From the fairing's edge on the wing to the middle of the belly, the trough's round floor as two points between its lips
	p = _lower(s)
	a, b = p[..., 3, :], p[..., 4, :]
	across = b - a
	into = np.stack([across[..., 1], -across[..., 0]], -1)
	into = into / np.linalg.norm(into, axis=-1, keepdims=True)
	sag = SAG(s)[..., None]
	floor = [a + across * t + into * sag * k for t, k in ((0.18, 0.60), (0.5, 1.0), (0.82, 0.60))]
	return np.concatenate([p[..., :4, :], np.stack(floor, -2), p[..., 4:, :]], -2)


BELOW = (5, 5, 5, 4, 4, 4, 4, 4, 4, 2, 2, 2, 2)   # the steps lower()'s spans take


def fore(s):
	# The forward body from the canopy's foot to its keel, starboard half
	s = np.asarray(s, float)
	p = np.concatenate([upper(s), under(s)], 1)
	out = through(p, SIDE + UNDER)
	# ahead of the windscreen the section crosses the middle plane level: its first span leaves flat there, easing out aft
	n = SIDE[0]
	t = np.linspace(0, 1, n + 1)
	out[:, : n + 1, 1] += (p[:, 0, 1] - p[:, 1, 1])[:, None] * (1 - ease(s, 2226, 2420))[:, None] * t * (1 - t) ** 2
	return rings(s, out)


def cowl(s):
	# The intake's outer side from the flare's ridge to the belly's middle, from the mouth to where the body's side joins it
	return rings(s, through(np.concatenate([_ridge(s), _brow(s), lower(s)], 1), (4, 4, *BELOW), creases=(5, 9)))


# Where the wing's leading edge meets the body: the gun's fairing to starboard, a plain wall to port
_root = SHAPE["root"]
_wall = curved(_root["wall"]["line"])
_bulb = curved(_root["starboard"]["line"])
_nose = _root["starboard"]["line"][0]
_hands = {side: _root[word]["hands"] for side, word in ((1, "starboard"), (-1, "port"))}
FOLD, STAND = 44, 62     # the columns of the ridge above the root and of the body's side under it, before they are doubled
AROUND = 2 * (STAND - FOLD)
SPLIT = (7, 19, 10)     # how many of them lie above the bulb, on it and below it


def spaced(line, count):
	# count + 1 places evenly along a line
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	at = np.linspace(0, run[-1], count + 1)
	return np.stack([np.interp(at, run, line[:, k]) for k in range(line.shape[1])], -1)


def root(s, side, ridge, stand):
	# One station's outline from the ridge above the root to the body's side below it, as (out, up), its columns kept to the bulb's edges
	y = _wall(s)
	wall = through(np.array([[ridge, *zip(y, (-500, -604, -705)), stand]]), (24, 24, 24, 40))[0]
	if side < 0:
		return spaced(wall, AROUND)
	at = lambda z: np.array([np.interp(-z, -wall[:, 1], wall[:, 0]), z])
	fold, out, up, under, turn, foot = _bulb(s)
	foot = max(foot, stand[1] + 10)     # its foot stays on the wall it is given
	if s <= _nose[0]:     # ahead of the bulb its columns draw together toward its nose
		k = ease(s, 5500, _nose[0])
		run = np.cumsum((0, *SPLIT)) / AROUND
		wide = [ridge[1] + (stand[1] - ridge[1]) * run[1], ridge[1] + (stand[1] - ridge[1]) * run[2]]
		fold, foot = wide[0] + (_nose[1] + 5 - wide[0]) * k, wide[1] + (_nose[1] - 5 - wide[1]) * k
		line = np.array([at(z) for z in np.linspace(fold, foot, 40)])
	else:
		fold = min(fold, ridge[1] - 4) - 80 * ease(s, 6180, 6420)     # sinking under the wing's top as that comes out of it
		top, low = at(max(fold, _nose[1] + 5)), at(min(foot, _nose[1] - 5))
		hollow = [low[0] + (under - low[0]) * 0.36, turn + (foot - turn) * 0.48]
		line = through(np.array([[top, [top[0] + (out - top[0]) * 0.6, fold + (up - fold) * 0.22], [out, up], [under, turn], hollow, low]]), (24,) * 5)[0]
	above, below = wall[wall[:, 1] > line[0, 1] + 0.1], wall[wall[:, 1] < line[-1, 1] - 0.1]
	parts = [spaced(p, n) for p, n in zip((np.vstack([above, line[:1]]), line, np.vstack([line[-1:], below])), SPLIT)]
	return np.vstack([parts[0], parts[1][1:], parts[2][1:]])


_ledge = curved(_root["shelf"]["line"])


def over(s, y):
	# How high the wing's top stands at a place
	s, y = np.asarray(s, float), np.asarray(y, float)
	a, b = LEADING(y)[..., 0], TRAILING(y)[..., 0]
	return wing(y, np.clip((s - a) / (b - a), 0, 1), 1)[..., -1]


SEAM = 14     # the column that runs along the fairing's low seam


def shelved(s, line):
	# One station's outline round the root with the fairing's hollow above the wing: down from its high seam, out nearly level to
	# its low one, then into the wing. The columns past the seam keep their places on the outline once inside the wing
	out, high = _ledge(s)[:2]
	high = high * (1 - ease(s, 11910, 12090))
	k = ease(s, 7450, 7900) * (1 - ease(s, 11910, 12090))
	deep = line[:, 1] - over(s, line[:, 0]) + 14
	last = int(np.argmax(deep < 0))
	t = deep[last - 1] / (deep[last - 1] - deep[last])
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	whole = run[last - 1] + (run[last] - run[last - 1]) * t
	seam = np.array([out, over(s, out) + high])
	start, slope = line[0], line[min(3, last - 1)] - line[0]
	slope = slope / np.linalg.norm(slope)
	corner = start + slope * max((seam[1] + 6 - start[1]) / min(slope[1], -0.3), 0)     # where the side's own slope comes down to the shelf
	corner[0] = min(corner[0], out - 40)
	u = np.linspace(0, 1, 60)[:, None]
	hollow = spaced(start * (1 - u) ** 2 + 2 * corner * u * (1 - u) + seam * u ** 2, SEAM)
	inside = np.maximum(run[SEAM + 1 :], whole + 1.5 * np.arange(1, len(run) - SEAM))
	rest = np.stack([np.interp(inside, run, line[:, j]) for j in range(2)], -1)
	entry = np.array([out + 10, over(s, out) - 14]) - [np.interp(whole, run, line[:, j]) for j in range(2)]
	moved = np.vstack([hollow, rest + entry * (1 - ease(inside - whole, 0, 120))[:, None]])
	return line + (moved - line) * k


def ledge(s, count=6):
	# The fairing's shelf on the wing, a station at a time: from under the body's side out to its crest, down to its edge
	rows = []
	for a in s:
		out, high, crest, rise, edge = _ledge(a)
		y = np.concatenate([[out - 45, out - 20, out], out + (crest - 14 - out) * np.linspace(0, 1, count)[1:], [crest, crest + 10], [crest + 10 + (edge - crest - 10) * 0.55, edge]])
		share = np.clip((y - out) / max(crest - out, 1), 0, 1)
		h = high + (rise - high) * share
		h[:2] -= (24, 8)
		h[-4:] = rise * np.array([0.97, 0.87, 0.4, 0]) - [0, 0, 0, 3] if rise > 0 else rise
		if a > 11871:     # its rear end slopes down as its edge does, and in to the body's side
			h, y = np.full(len(y), -4.0), np.where(y > out, out + (y - out) * 0.4, y)
		rows.append(np.stack([np.full(len(y), a), y, over(np.full(len(y), a), y) + h], -1))
	return np.array(rows)


def troughed(p):
	# Which places of the body lie in the hollow of a missile trough, between its lips: the body's side hides them from beside it
	s, y, z = np.abs(np.asarray(p, float)).T * [[1], [1], [-1]]
	at = np.arange(4790.0, END + 1, 10)
	lips = [np.array([_lower(v)[k] for v in at]) for k in (3, 4)]
	share, ring = np.zeros(len(s)), s
	for _ in range(5):     # the skin's last rings lean back, most at the inner lip
		ring = s - ease(ring, END - 700, END) * (85 + 95 * np.clip(share, 0, 1))
		first, last = (np.stack([np.interp(ring, at, v[:, k]) for k in range(2)], -1) for v in lips)
		across, off = last - first, np.stack([y, z], -1) - first
		long = np.linalg.norm(across, axis=1)
		share = (off * across).sum(1) / long ** 2
	deep = (off[:, 1] * -across[:, 0] + off[:, 0] * across[:, 1]) / long
	return (s > 4790) & (s < 13530) & (share * long > 3) & ((1 - share) * long > 3) & (deep > 1) & (deep < 1.5 * SAG(ring) + 12)


def aft(s, side=1):
	# From JOIN to the skin's end, its last ring leaning back below; side: whose wing root, as if to starboard
	s = np.asarray(s, float)
	points, columns = np.concatenate([upper(s), _flank(s), _brow(s), lower(s)], 1), SIDE + (4, 4, 6) + (4, 4, *BELOW)
	p = through(points, columns, creases=(8, 13, 17))
	fine = through(points, [2 * c if 8 <= i < 12 else c for i, c in enumerate(columns)], creases=(8, 13, 17))
	first, last = _hands[side]
	given = (6950, 7400) if side < 0 else (first, last)
	for i in np.flatnonzero(s < given[1]):
		old = fine[i, FOLD : FOLD + AROUND + 1]
		chord = np.empty_like(old)     # the coarser ring the cowl ends on, split between its columns
		chord[::2], chord[1::2] = p[i, FOLD : STAND + 1], (p[i, FOLD:STAND] + p[i, FOLD + 1 : STAND + 1]) / 2
		even = spaced(old, AROUND)
		new = even
		if s[i] < last:
			new = root(s[i], side, p[i, FOLD], p[i, STAND])
			new = new + (even - new) * ease(s[i], first, last)
		new = chord + (new - chord) * ease(s[i], JOIN, 5500)
		fine[i, FOLD : FOLD + AROUND + 1] = new + (old - new) * ease(s[i], *given)
	for i in np.flatnonzero((s > 7450) & (s < 12300)):
		fine[i, FOLD : FOLD + AROUND + 1] = shelved(s[i], fine[i, FOLD : FOLD + AROUND + 1])
	p = rings(s, fine)
	below = ease(np.arange(p.shape[1]), 90, 102)     # under the belly the edge runs straight across
	p[..., 0] += ease(s, END - 700, END)[:, None] * (LEAN(p[..., 2]) * (1 - below) + 180.0 * below)
	return filled(p)


def flare(count=16, columns=4):
	# The flare ahead of the mouth: from the ramp's corner back, its ridge down to the ramp's side edge
	s = np.linspace(CORNER, MOUTH, count)
	ridge = _ridge(s)[:, 0]
	low = _lower(MOUTH)[0]
	corner = _ridge(CORNER)[0]
	t = ((s - CORNER) / (MOUTH - CORNER))[:, None]
	edge = corner + (low - corner) * t
	k = np.linspace(0, 1, columns + 1)[None, :, None]
	return rings(s, ridge[:, None] + (edge - ridge)[:, None] * k)


# --- intake ---------------------------------------------------------------------
_ramp = SHAPE["ramp"]
FRONT = curved([[k[1], k[0], k[2]] for k in _ramp["front"]])   # the ramp's leading edge: out -> (station, up)
EDGE = _lower(MOUTH)[0]     # the ramp's rear corner, on the flare's lower edge
ROOF = curved([*_ramp["roof"], list(EDGE)])                                     # where it meets the ducts at the mouth: out -> up


def ramp(count=12, columns=20):
	# The ramp's underside, from its leading edge to the ducts' roof at the mouth, starboard half
	out = np.linspace(0, 1, columns + 1)
	first = FRONT(out * FRONT_WIDE)
	last = out * EDGE[0]
	t = np.linspace(0, 1, count)[:, None]
	s = first[None, :, 0] + (MOUTH - first[None, :, 0]) * t
	y = out * (FRONT_WIDE + (EDGE[0] - FRONT_WIDE) * t)
	z = first[None, :, 1] + (ROOF(last)[None] - first[None, :, 1]) * t
	return np.stack([s, y, z], -1)


FRONT_WIDE = float(_ramp["front"][-1][1])


def shelf(columns=60, count=7):
	# The ramp's top and the wall behind it: from its leading edge and the
	# flare's ridge in to the belly, hollow where it turns up
	out = np.linspace(0, FRONT_WIDE, 24)
	front = np.concatenate([FRONT(out)[:, :1], out[:, None], FRONT(out)[:, 1:]], 1)
	s = np.linspace(CORNER, JOIN, 20)[1:]
	line = np.vstack([front, rings(s, _ridge(s))[:, 0]])
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	inner = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(SHELF, axis=0), axis=1))])
	at = np.linspace(0, 1, columns + 1)
	at = np.unique(np.concatenate([at, [step[len(front) - 1] / step[-1]]]))   # a column on the ramp's corner
	a = np.stack([np.interp(at * step[-1], step, line[:, k]) for k in range(3)], 1)
	b = curved(np.column_stack([inner / inner[-1], SHELF]))(at)
	t = np.linspace(0, 1, count)[None, :, None]
	p = a[:, None] + (b - a)[:, None] * t
	p[..., 2] = a[:, None, 2] + (b - a)[:, None, 2] * t[..., 0] ** 2.6   # level along the ramp, then up the wall
	return p


INNER = curved([[-1052, SHAPE["duct"]["inner"][0]], [-954, SHAPE["duct"]["inner"][1]], [-600, SHAPE["duct"]["inner"][1]]])     # the wall between the ducts at the mouth: up -> half its thickness


def duct(side, stations=None, columns=48):
	# One engine's intake from the mouth in: a box at the mouth, its corners
	# rounded, then outside the nose wheel's bay and over the main wheel's, round
	# where it meets the engine
	e = SHAPE["duct"]
	room = np.array(e["room"], float)
	s = np.asarray(stations if stations is not None else np.concatenate([[MOUTH, MOUTH + 40, MOUTH + 90], np.arange(MOUTH + 150, room[0, 0], 60), np.arange(room[0, 0], room[-1, 0] - 60, 130), [room[-1, 0]]]), float)
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False) + np.pi / columns
	middle, n = np.array(e["middle"], float), e["corner"]
	roofed = lambda y: float(ROOF(abs(y)))
	low, high = np.interp(e["outer"][0], [0, 420, 820], e["floor"]), roofed(e["outer"][1])
	corners = [(e["outer"][1], high), (e["outer"][0], low), (e["inner"][0], e["floor"][0]), (e["inner"][1], roofed(e["inner"][1]))]
	turn = np.unwrap([np.arctan2(y - middle[0], z - middle[1]) for y, z in corners])
	turn = np.concatenate([[turn[3] - 2 * np.pi], turn, [turn[0] + 2 * np.pi]])     # the bearings of the mouth's corners, and the columns that stand at them
	mouth = []
	for v in np.interp(a, np.radians([-45, 45, 135, 225, 315, 405]), turn):   # the mouth's four sides met along each bearing from its middle, the nearest taken with a round to it
		c, d = np.sin(v), np.cos(v)
		at = lambda r: (middle[0] + c * r, middle[1] + d * r)
		sides = [lambda y, z: y - INNER(z), lambda y, z: np.interp(z, [-962, -494], e["outer"]) - y, lambda y, z: z - np.interp(y, [0, 420, 820], e["floor"]), lambda y, z: float(ROOF(abs(y))) - z]
		found = []
		for gap in sides:
			if gap(*at(3000.0)) > 0:
				continue
			low, high = 0.0, 3000.0
			for _ in range(40):
				r = (low + high) / 2
				low, high = (r, high) if gap(*at(r)) > 0 else (low, r)
			found.append(low)
		r = np.sum(np.array(found) ** -float(n)) ** (-1 / n)
		mouth.append(at(r))
	mouth = np.array(mouth)
	inner, outer, floor, roof, square, rise = curved(np.column_stack([room[:, 0], room[:, 1:]]))(np.maximum(s, room[0, 0])).T
	c, d = np.sin(a)[None], np.cos(a)[None]     # the corners stand at 45 degrees
	half = np.stack([(outer - inner) / 2, (roof - floor) / 2], 1)
	k = (np.abs(c) ** square[:, None] + np.abs(d) ** square[:, None]) ** (-1 / square[:, None])
	box = np.stack([((outer + inner) / 2)[:, None] + half[:, :1] * c * k, ((roof + floor) / 2)[:, None] + half[:, 1:] * d * k], -1)
	share = np.clip((box[..., 0] - inner[:, None]) / (outer - inner)[:, None], 0, 1)     # the belly rises outboard, and the floor with it
	box[..., 1] += rise[:, None] * share ** 2 * (roof[:, None] - box[..., 1]) / (roof - floor)[:, None]
	t = ease(s, MOUTH, room[0, 0])[:, None, None]
	return rings(s, mouth[None] * (1 - t) + box * t) * [1, side, 1]


# --- canopy and spine -----------------------------------------------------------
_spine = _table(SHAPE["spine"])   # each section's points as shares of its foot's width and its height over the foot
SPINE = (5, 5, 5, 5, 5)


def spine(s):
	# The windscreen, the canopy and the spine behind it, from the middle plane down to their foot, starboard half
	s = np.asarray(s, float)
	foot, top = FOOT(s), CROWN(s)
	share = _spine(s)
	p = np.stack([share[..., 0] * foot[:, None, 0], foot[:, None, 1] + share[..., 1] * (top - foot[:, 1])[:, None]], -1)
	# over the engines its sides draw in, straight, to the end (dvids7636971, dvids8904926, flickr40028715581, flickr48390065017)
	wide = np.maximum(foot[:, 0], 1.0)
	line = (150.0 - 68.0 * (s - 13950.0) / 672.0)[:, None]
	near = 12.0 * np.exp(-np.abs(line - p[..., 0]) / 16.0) * np.clip((s - 13600.0) / 500.0, 0, 1)[:, None] * np.clip(p[..., 0] / 60.0, 0, 1)
	p[..., 0] = np.minimum(p[..., 0], line) - near
	# and its crown squares off by the rear face, round shouldered (mod45166134)
	over = ease(s, 14250.0, 14600.0)
	for i in np.nonzero(over > 0)[0]:
		y, z, low, round_ = float(line[i, 0]), float(top[i]), float(foot[i, 1]), 38.0
		a = np.linspace(np.pi / 2, 0, 9)
		square = np.vstack([[0, z], [y - round_, z - 1.5], np.column_stack([y - round_ + round_ * np.cos(a[1:]), z - round_ + round_ * np.sin(a[1:])]), [y, low]])
		length = lambda q: np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
		own, there = length(p[i]), length(square)
		square = np.column_stack([np.interp(own / own[-1] * there[-1], there, square[:, j]) for j in (0, 1)])
		p[i] = p[i] * (1 - over[i]) + square * over[i]
	return rings(s, through(p, SPINE))


# --- wing -------------------------------------------------------------------------
_wing = SHAPE["wing"]
LEADING, TRAILING = curved(_wing["leading"]), curved(_wing["trailing"])   # span -> (station, height)
_half = blunt(_wing["thickness"])     # share of the chord -> half the thickness, as a share of the chord


def spread(count, sharp=2.0):
	# Shares of the chord from the leading edge, closer together toward it and the trailing edge
	t = np.linspace(0, 1, count) ** 1.3
	return (1 - np.cos(np.pi * t)) / 2 * 0.65 + 0.35 * t ** sharp


# Its underside turns down into the body's side at the main bay's front and across it: the fall under the wing's own surface at a
# distance out from the body, read off the open leg door's edge (flickr19330034343, both sides), and where the body's side stands
FALL = curved([[0, 115], [23, 72], [81, 43], [158, 28], [270, 12], [340, 5], [390, 0]])
BESIDE = curved([[6400, 960], [7100, 974], [7700, 992], [8200, 1000], [8550, 1003], [8700, 1010], [8850, 1024], [9000, 1030], [9300, 1036], [9600, 1045], [9850, 1054], [10000, 1060], [10500, 1080]])


def fillet(s, y):
	out = np.asarray(y, float) - BESIDE(s)
	return np.where(out > 0, np.where(out < 390, FALL(np.clip(out, 0, 390)), 0), np.maximum(115 + 1.5 * out, 0)) * ease(s, 8550, 8850) * (1 - ease(s, 9800, 10500))


def sunk(points):
	# The starboard wing's top kept below the bulb's until the bulb's rear seam, where it comes out of it
	s, y = points[..., 0], points[..., 1]
	return points - np.stack([0 * s, 0 * s, 26 * (1 - ease(s, 6100, 6260)) * (1 - ease(y, 1040, 1130))], -1)


FULLER = curved(SHAPE["wing"]["root"]["line"])     # how much its top stands over its section at the root
RAISED, SHARED = (curved(SHAPE["wing"]["root"]["under"][k]) for k in ("line", "out"))     # and its underside, by the distance behind the leading edge and the distance out


def wing(span, share, side):
	# Points on the wing: span out, share of the chord, side 1 above or -1 below
	span, share = np.asarray(span, float), np.asarray(share, float)
	a, b = LEADING(span), TRAILING(span)
	chord = np.hypot(b[..., 0] - a[..., 0], b[..., 1] - a[..., 1])
	s = a[..., 0] + (b[..., 0] - a[..., 0]) * share
	z = a[..., 1] + (b[..., 1] - a[..., 1]) * share + side * _half(share) * chord
	y = np.broadcast_to(span, s.shape)
	return np.stack([s, y, z - fillet(s, y) + RAISED(np.maximum(s - a[..., 0], 0)) * SHARED(y) if side < 0 else z + FULLER(y) * (1 - (1 - np.clip((s - a[..., 0]) / 260, 0, 1)) ** 2) ** 0.75 * (1 - ease(s, 6700, 8000))], -1)


def surface(spans, count, points):
	# Rings along the span, each round the section from the trailing edge over the top to it again below
	share = spread(count)
	return np.stack([np.concatenate([points(y, share[::-1], 1), points(y, share[1:], -1)]) for y in spans])


# --- canard and fin ----------------------------------------------------------------
_canard = SHAPE["canard"]
_blade = blunt(_canard["thickness"])


def canard(span, share, side):
	# As wing(), in dvids8904926's stance
	a, b = np.array(_canard["leading"], float), np.array(_canard["trailing"], float)
	span, share = np.asarray(span, float), np.asarray(share, float)
	lead = np.stack([np.interp(span, a[:, 1], a[:, 0]), np.interp(span, a[:, 1], a[:, 2])], -1)
	tail = np.stack([np.interp(span, b[:, 1], b[:, 0]), np.interp(span, b[:, 1], b[:, 2])], -1)
	chord = tail[..., 0] - lead[..., 0]
	s = lead[..., 0] + chord * share
	return np.stack([s, np.broadcast_to(span, s.shape), lead[..., 1] + (tail[..., 1] - lead[..., 1]) * share + side * _blade(share) * chord], -1)


def canards(spans, count):
	# As surface(), its first rings easing from the inner edge the photo shows to the first span
	share, line = spread(count), curved(_canard["root"]["line"])
	root = np.full(count, 580.0)
	for _ in range(40):
		root = line(canard(root, share, 0)[..., 0])
	out = []
	for y in [*(root + (spans[0] - root) * t for t in (0, 0.3, 0.65)), *(np.full(count, v) for v in spans)]:
		out.append(np.concatenate([canard(y[::-1], share[::-1], 1), canard(y[1:], share[1:], -1)]))
	return np.stack(out)


_fin = SHAPE["fin"]
FIN_LEADING = curved([[k[0], k[1]] for k in _fin["leading"]])
def FIN_TRAILING(height):
	# Straight from the foot to the tail light (six photos), then each short run above it
	k = np.array(_fin["trailing"], float)
	return np.interp(np.asarray(height, float), k[:, 0], k[:, 1])
_fin_half = blunt(_fin["thickness"])
_fin_width = curved(_fin["width"])


def fin(height, share, side):
	height, share = np.asarray(height, float), np.asarray(share, float)
	a, b = FIN_LEADING(height), FIN_TRAILING(height)
	s = a + (b - a) * share
	return np.stack([s, side * _fin_half(share) * _fin_width(height), np.broadcast_to(height, s.shape)], -1)


# --- pods and nozzles ----------------------------------------------------------------
def pod(side, count=40, columns=24):
	# The wing tip's pod: rings along it. side 1 starboard, -1 port
	e = SHAPE["pod_right" if side > 0 else "pod_left"]
	axis, radius = curved(e["axis"]), curved(e["radius"])
	first, last = e["radius"][0][0], e["radius"][-1][0]
	t = np.linspace(0, 1, count)
	s = first + (last - first) * (t - np.sin(2 * np.pi * t) / (2 * np.pi) * 0.9)
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	middle, r = axis(s), radius(s)
	return np.stack([np.broadcast_to(s[:, None], (count, columns)), side * (middle[:, None, 0] + r[:, None] * np.sin(a)), middle[:, None, 1] + r[:, None] * np.cos(a)], -1)


def engine(side):
	# One engine's own frame: place(station, radius, clock) -> points round its axis, the clock in radians from straight up toward outboard
	e = SHAPE["nozzle"]
	at, way = np.array(e["axis"], float), np.array([1.0, -np.tan(np.radians(e["inward"])), -np.tan(np.radians(e["droop"]))])
	along = way / np.linalg.norm(way)
	out = np.array([-along[1], along[0], 0.0]) / np.hypot(along[0], along[1])
	up = np.cross(along, out)
	def place(s, r=0.0, a=0.0):
		s, r, a = np.broadcast_arrays(np.asarray(s, float), np.asarray(r, float), np.asarray(a, float))
		return (at + (s - at[0])[..., None] * way + r[..., None] * (np.sin(a)[..., None] * out + np.cos(a)[..., None] * up)) * [1.0, side, 1.0]
	return place


def about(p):
	# The other way: the station, radius and clock of places round whichever engine they stand by
	p = np.asarray(p, float)
	place = engine(1)
	origin = place(SHAPE["nozzle"]["axis"][0])
	way, out, up = place(origin[0] + 1.0) - origin, place(origin[0], 1.0, np.pi / 2) - origin, place(origin[0], 1.0) - origin
	d = p * np.stack([np.ones(len(p)), np.where(p[:, 1] < 0, -1.0, 1.0), np.ones(len(p))], -1) - origin
	return origin[0] + d @ way / (way @ way), np.hypot(d @ out, d @ up), np.arctan2(d @ out, d @ up)


CASING, SLACK = curved(SHAPE["nozzle"]["casing"]), curved(SHAPE["nozzle"]["sag"])


def casing(s, a):
	# The radius of an engine's casing: forward of the band the plates that run to the skin's end, below the split fuller toward its front
	s, a = np.broadcast_arrays(np.asarray(s, float), np.asarray(a, float))
	r = CASING(np.maximum(s, 13575)) + 0.07 * np.maximum(13575 - s, 0)
	return r + SLACK(np.degrees(a) % 360) * np.clip((14089 - s) / 519, 0, 1.0)
