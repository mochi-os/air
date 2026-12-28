# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Rafale EH's outer shape as functions, in the working frame: millimetres,
# s aft from the radome's tip, y out to starboard, z up from the tip
# (claude/plans/air-rafale.md, Contract). Every number is in facts.json, most of
# them solved from 24 photos together with their cameras. numpy only: the photos
# are laid on this without Blender.
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
SHAPE = FACTS["shape"]
POINT = {k: np.array(v["at"], float) for k, v in FACTS["layout"]["points"].items()}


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


def ease(x, a, b):
	t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def through(points, columns, creases=()):
	# A section through its points on a cubic by their spacing, cut at the creases.
	# columns: how many steps each span takes. (stations, points, 2) -> (stations, sum + 1, 2)
	p = np.asarray(points, float)
	n = p.shape[1]
	step = np.sqrt(np.linalg.norm(np.diff(p, axis=1), axis=2)) + 1e-6
	m0, m1 = np.zeros((len(p), n - 1, 2)), np.zeros((len(p), n - 1, 2))
	slope = np.diff(p, axis=1) / step[..., None]
	cut = {0, n - 1, *creases}
	for i in range(n):
		if i in cut:
			continue
		a, b = step[:, i - 1, None], step[:, i, None]
		m = (slope[:, i - 1] * b + slope[:, i] * a) / (a + b)
		m1[:, i - 1], m0[:, i] = m, m
	for i in range(n - 1):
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


def table(sections):
	stations = sorted(sections, key=float)
	line = curved([[float(s), *np.ravel(sections[s])] for s in stations])
	return lambda s: line(np.asarray(s, float)).reshape(*np.shape(s), -1, 2)


# --- middle line ----------------------------------------------------------------
CROWN, KEEL, WIDE, FOOT = curved(SHAPE["crown"]["line"]), curved(SHAPE["keel"]["line"]), curved(SHAPE["wide"]["line"]), curved(SHAPE["foot"]["line"])
GLASS = SHAPE["foot"]["line"][0][0]     # the windscreen's foot on the middle plane
RADOME = 1490.0      # the joint behind the radome
LIP, JOIN, SETTLED, BLENDED, SHOULDER, END = 5180.0, 5850.0, 6600.0, 7600.0, 11500.0, 13610.0      # the intake's lip, where the cowl meets the body, where the table's sections hold, where the shoulder has sunk into them, where the engines' sides start to stand over the wing, the skin's end

# --- the forward body ---------------------------------------------------------------
_upper, _lower = table(SHAPE["fore"]["upper"]), table(SHAPE["fore"]["lower"])
FORE = (7, 6, 6, 6, 7, 7, 7, 7)
EDGE = 4      # which of fore()'s points is the widest place


def fore(s, columns=FORE):
	# From the middle, or the canopy's foot, round the widest place to the keel, starboard half
	s = np.asarray(s, float)
	foot = np.where((s < GLASS)[:, None], np.stack([np.zeros(len(s)), CROWN(s)], 1), FOOT(s))
	wide, keel = WIDE(s), KEEL(s)
	a, b = _upper(s), _lower(s)
	up = np.stack([foot[:, None, 0] + (wide[:, None, 0] - foot[:, None, 0]) * a[..., 0], wide[:, None, 1] + (foot[:, None, 1] - wide[:, None, 1]) * a[..., 1]], -1)
	down = np.stack([wide[:, None, 0] * b[..., 0], wide[:, None, 1] - (wide[:, 1] - keel)[:, None] * b[..., 1]], -1)
	p = np.concatenate([foot[:, None], up, wide[:, None], down, np.stack([np.zeros(len(s)), keel], 1)[:, None]], 1)
	return rings(s, through(p, columns))


def nose(s, count=33):
	# The radome and the skin as far as the windscreen, (stations, columns, 3) from the top round to the keel: two quarter curves met at the widest place
	s = np.asarray(s, float)
	top, bottom, wide = CROWN(s), KEEL(s), WIDE(s)
	a = np.linspace(0, np.pi, count)
	n = 2.0 + 0.12 * ease(s, 900, 1900)
	c, d = np.abs(np.cos(a)) ** (2 / n[:, None]), np.abs(np.sin(a)) ** (2 / n[:, None])
	z = np.where(a <= np.pi / 2, wide[:, 1:] + (top[:, None] - wide[:, 1:]) * c, wide[:, 1:] - (wide[:, 1:] - bottom[:, None]) * c)
	return rings(s, np.stack([wide[:, :1] * d, z], -1))


# --- wing ----------------------------------------------------------------------------
_wing = SHAPE["wing"]
LEADING, TRAILING, CAMBER, THICK = (curved(_wing[k]) for k in ("leading", "trailing", "camber", "thick"))
ROOT, ALONG = curved(_wing["root"]["line"]), curved(_wing["root"]["share"])


def _half(t):
	# Half thickness as a share of the greatest, a thin section with its trailing edge 5% open
	return (0.2969 * np.sqrt(t) - 0.126 * t - 0.3516 * t ** 2 + 0.2843 * t ** 3 - 0.1000 * t ** 4) / 0.1


def spread(count, sharp=2.0):
	t = np.linspace(0, 1, count)
	return (1 - np.cos(np.pi * t)) / 2 * 0.65 + 0.35 * t ** sharp


def wing(span, share, side):
	# Points on the wing: span out, share of the chord, side 1 above or -1 below
	span, share = np.broadcast_arrays(np.asarray(span, float), np.asarray(share, float))
	a, b = LEADING(span), TRAILING(span)
	z = a[..., 1] + (b[..., 1] - a[..., 1]) * share + CAMBER(span) * 4 * share * (1 - share) + side * (_half(share) * THICK(span) / 2 + ROOT(span) * ALONG(share))
	return np.stack([a[..., 0] + (b[..., 0] - a[..., 0]) * share, span, z], -1)


def wing_at(s, span, side):
	# The wing's height over a place
	a, b = LEADING(span)[..., 0], TRAILING(span)[..., 0]
	return wing(span, np.clip((np.asarray(s, float) - a) / (b - a), 0, 1), side)[..., 2]


# --- the body from the intake back ----------------------------------------------------
_aft = table(SHAPE["aft"]["sections"])
RIB = curved(SHAPE["rib"]["line"])
UPPER, LOWER = (8, 7, 7, 6, 6), (6, 6, 7, 7, 8)
RISES = (7142.0, 7340.0)


def sections(s):
	# The table's points, its ends on the spine's foot and the wing
	s = np.asarray(s, float)
	p = _aft(s)
	k = ease(s, 6300, SETTLED)[:, None]
	p[:, 0] = p[:, 0] * (1 - k) + FOOT(s) * k
	on = (s >= 7142) & (s <= SHOULDER)
	for i, side in ((5, 1), (6, -1)):
		p[on, i, 0] = RIB(s[on])
		p[on, i, 1] = wing_at(s[on], RIB(s[on]), side)
	# just behind where the wing's leading edge starts, the upper skin's edge rises evenly inside the wing, whose own round nose shows
	near = np.flatnonzero((s > RISES[0]) & (s < RISES[1]))
	if len(near):
		(a, b), t = RISES, (s[near] - RISES[0]) / (RISES[1] - RISES[0])
		low, high = wing_at(a, RIB(a), 1), wing_at(b, RIB(b), 1)
		slope = float(high - wing_at(b - 5.0, RIB(b - 5.0), 1)) / 5 * (b - a)
		p[near, 5, 1] = np.minimum(p[near, 5, 1], low + (high - low) * (3 * t**2 - 2 * t**3) + slope * (t**3 - t**2))
	return p


def cowl(s):
	# The intake's skin from the lip back to JOIN: its top outside the slot, the chine, and round below to its inner foot
	return rings(s, np.concatenate([through(sections(s)[:, :6], UPPER)[:, :-1], through(sections(s)[:, 6:], LOWER)], 1))


def inner(s, columns=12):
	# The cowl's wall beside the slot, from its inner foot up to where its top starts
	p = sections(s)
	a, b = p[:, 11], p[:, 0]
	bulge = np.array([[0.30, 0.38], [0.62, 0.68]])
	mid = a[:, None] + (b - a)[:, None] * bulge
	return rings(s, through(np.concatenate([a[:, None], mid, b[:, None]], 1), (4, 4, 4)))


SHARES = (0.0, 0.24, 0.45, 0.54, 0.63, 0.72, 0.85, 1.0)     # where along the settled skin the shoulder's points end up
COLUMNS = (7, 7, 4, 4, 3, 4, 5)     # as many as UPPER has together


def _points(curve, shares):
	# Places along a line at shares of its length
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
	return np.stack([np.interp(np.asarray(shares) * step[-1], step, curve[:, k]) for k in (0, 1)], 1)


def _shares():
	# SHARES at every column between them
	return np.concatenate([np.linspace(a, b, n + 1)[1 if i else 0 :] for i, (a, b, n) in enumerate(zip(SHARES, SHARES[1:], COLUMNS))])


def shoulder(s):
	# The forward body's round shoulder, the hollow under it and the cowl's top, as one line of aft()'s columns (ex-IN8468424)
	body = fore(np.array([s]), (16,) * 8)[0, :, 1:]
	upper, low = body[:65], body[64:]     # to the widest place, and below it
	at = lambda z: np.array([np.interp(-z, -low[:, 1], low[:, 0]), z])
	p = sections(np.array([JOIN]))
	cowl_ = through(p[:, :6], (24,) * 5)[0]
	cowl_ = cowl_[cowl_[:, 0] >= 960.0]
	k = ((cowl_[:, 0] - 960) / (cowl_[-1, 0] - 960))[:, None]
	cowl_ = cowl_ + k * (sections(np.array([s]))[0, 5] - cowl_[-1])     # its edge runs out to the wing
	split = SHARES[1] / SHARES[2]
	first = _points(upper, np.concatenate([np.linspace(0, split, COLUMNS[0] + 1), np.linspace(split, 1, COLUMNS[1] + 1)[1:]]))
	hollow = through(np.array([[upper[-1], at(upper[-1, 1] - 118), at(345), cowl_[0]]]), COLUMNS[2:5])[0]
	split = (SHARES[6] - SHARES[5]) / (1 - SHARES[5])
	last = _points(cowl_, np.concatenate([np.linspace(0, split, COLUMNS[5] + 1), np.linspace(split, 1, COLUMNS[6] + 1)[1:]]))
	return np.concatenate([first, hollow[1:], last[1:]])


def aft(s):
	# One skin from JOIN back: the forward body's shoulder and the cowl, eased into the table's sections. Two halves, above and below the chine or the wing
	s = np.asarray(s, float)
	p = sections(s)
	up, low = through(p[:, :6], UPPER), through(p[:, 6:], LOWER)
	k = (ease(s, SHOULDER, 11790) * (1 - ease(s, 12900, END)))[:, None, None]
	up = up * (1 - k) + through(p[:, :6], UPPER, creases=(4,)) * k     # flat beyond the dispensers' seam
	for i in np.nonzero(s < BLENDED)[0]:
		q = p[i, :6]
		if s[i] < SETTLED:     # before the table settles: its first settled section, its edge drawn in to where the cowl's is
			q = sections(np.array([SETTLED]))[0, :6]
			first, last = q[0, 0], q[5, 0]
			q = np.column_stack([FOOT(s[i])[0] + (q[:, 0] - first) * (p[i, 5, 0] - FOOT(s[i])[0]) / (last - first), FOOT(s[i])[1] + (q[:, 1] - q[0, 1]) * (p[i, 5, 1] - FOOT(s[i])[1]) / (q[5, 1] - q[0, 1])])
		settled = _points(through(q[None], (24,) * 5)[0], _shares())
		k = np.array([ease(s[i], JOIN, v) for v in (BLENDED, BLENDED, BLENDED, 7350, 7000, 7000, 7350, BLENDED)])
		k = np.interp(np.arange(sum(COLUMNS) + 1), np.concatenate([[0], np.cumsum(COLUMNS)]), k)[:, None]
		up[i] = shoulder(s[i]) * (1 - k) + settled * k
	t = np.clip((s - BLENDED) / 500, 0, 1)
	for i in np.nonzero((s >= BLENDED) & (s < BLENDED + 500))[0]:     # and from its columns to the table's own
		q = through(p[i : i + 1, :6], (24,) * 5)[0]
		a = _points(q, _shares())
		up[i] = a * (1 - t[i]) + up[i] * t[i]
	return rings(s, up), rings(s, belly(s, low))


FLUSH = 6700.0     # where the body's keel has sunk into the flat between the intakes


def belly(s, low):
	# The forward body's keel runs on between the intakes' feet and fades into the flat behind them (ex-FR113IW, ex-FR30SJ)
	body = fore(np.array([JOIN]))[0][:, 1:]
	body = body[body[:, 0].argmax():][::-1]
	first = through(sections(np.array([JOIN]))[:, 6:], LOWER)[0][::-1]
	stands = lambda y: np.minimum(np.interp(y, body[:, 0], body[:, 1]) - np.interp(y, first[:, 0], first[:, 1]), 0)
	low = low.copy()
	for i in np.nonzero(s < FLUSH)[0]:
		k = 1 - ease(s[i], JOIN, FLUSH)
		y, z = low[i, :, 0].copy(), low[i, :, 1].copy()
		on = y < 400
		out = y[on] * (1 - 0.213 * k * (1 - ease(y[on], 136, 400)))     # a column on the crease where the two meet
		low[i, on, 0], low[i, on, 1] = out, np.interp(out, y[::-1], z[::-1]) + k * stands(out)
	# behind the wells the flat opens into the valley between the engines' covers: level at its floor and at their bottoms (ex-FR155 with ex-FR113IW)
	first = sum(LOWER[:4])
	for i in np.nonzero(s > BLENDED)[0]:
		k = ease(s[i], BLENDED, 9400)
		(y0, z0), (_, z1) = low[i, first], low[i, -1]
		y = low[i, first:, 0]
		low[i, first:, 1] = low[i, first:, 1] * (1 - k) + k * (z0 + (z1 - z0) * np.cos(np.pi / 2 * y / y0) ** 2)
	return low


def front(s):
	# The skin between the radome and the windscreen: the radome's round eased into the body's sections, both read at the same columns
	s = np.asarray(s, float)
	k = ease(s, 1800, GLASS)[:, None, None]
	return nose(s, sum(FORE) + 1) * (1 - k) + fore(s) * k


# --- canopy and spine ----------------------------------------------------------------
FULL = curved(SHAPE["spine"]["full"])


def spine(s, columns=26):
	# The windscreen, the canopy and the spine behind it, from the middle plane down to their foot, starboard half
	s = np.asarray(s, float)
	foot, top = FOOT(s), CROWN(s)
	n = FULL(s)
	a = np.linspace(0, np.pi / 2, columns)
	c, d = np.cos(a)[None] ** (2 / n[:, None]), np.sin(a)[None] ** (2 / n[:, None])
	return rings(s, np.stack([foot[:, :1] * d, foot[:, 1:] + (top[:, None] - foot[:, 1:]) * c], -1))


# --- canard and fin --------------------------------------------------------------------
_canard, _fin = SHAPE["canard"], SHAPE["fin"]


def canard(span, share, side):
	# Level, as facts.json has it
	span, share = np.broadcast_arrays(np.asarray(span, float), np.asarray(share, float))
	a, b = np.array(_canard["leading"]), np.array(_canard["trailing"])
	lead, tail = ([np.interp(span, e[:, 0], e[:, k]) for k in (1, 2)] for e in (a, b))
	t = (span - 1215) / (2284 - 1215)
	thick = _canard["thick"][0] * (1 - t) + _canard["thick"][1] * t
	return np.stack([lead[0] + (tail[0] - lead[0]) * share, span, lead[1] + (tail[1] - lead[1]) * share + side * _half(share) * thick / 2], -1)


FIN_LEADING, FIN_TRAILING, FIN_THICK, FIN_HINGE = (curved(_fin[k]) for k in ("leading", "trailing", "thick", "hinge"))


def fin(height, share, side):
	height, share = np.broadcast_arrays(np.asarray(height, float), np.asarray(share, float))
	a, b = FIN_LEADING(height), FIN_TRAILING(height)
	return np.stack([a + (b - a) * share, side * _half(share) * FIN_THICK(height) / 2, height], -1)


def surface(spans, count, points):
	# Rings along the span, each round the section from the trailing edge over the top to it again below
	share = spread(count)
	return np.stack([np.concatenate([points(y, share[::-1], 1), points(y, share[1:], -1)]) for y in spans])


# --- nozzles ----------------------------------------------------------------------------
def round_axis(side, profile, columns=72):
	# Rings round one engine's axis through (station, radius) points
	axis = curved(SHAPE["nozzle"]["axis"])
	p = np.asarray(profile, float)
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	m = axis(p[:, 0])
	return np.stack([np.broadcast_to(p[:, :1], (len(p), columns)), side * (m[:, :1] + p[:, 1:] * np.sin(a)), m[:, 1:] + p[:, 1:] * np.cos(a)], -1)
