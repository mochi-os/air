# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's outer shape as functions and grids of points, in the facts' frame:
# metres aft of the nose tip, out to starboard, up from the nose tip. The
# numbers are facts.json's `body`. numpy only, so shapes can be measured and
# drawn over the photos without Blender.
#
# The body is two skins that share most of their lines: the hull, from the nose
# tip on into the intakes' ducts as their inner walls, and the cowl, the outside
# behind the intakes' lips. A half section is a polygon of named lines run along
# the body from the keel round the side to the spine; each corner is rounded by
# its own share of the way to its neighbours (0 sharp, 1 a smooth curve through
# the sides' middles), so a flat stays flat and a sharp edge sharp.
import json, math, os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = json.load(open(os.path.join(HERE, "facts.json")))
BODY = FACTS["body"]
SHARED = ("keel", "belly", "bilge", "chine", "brow", "shoulder", "sill", "spine")
HULL = ("keel", "belly", "bilge", "lower", "upper", "chine", "brow", "shoulder", "sill", "spine")            # keel to spine
COWL = ("keel", "belly", "bilge", "corner", "wall", "edge", "chine", "brow", "shoulder", "sill", "spine")
SPLIT = 6      # columns round each corner
RUN = 4        # columns along each flat between two


def curved(points, column=1):
	# A monotone cubic (Fritsch-Carlson) through points, held level past its ends
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, column]
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	inner = np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:]), 0)
	m = np.concatenate([[d[0]], inner, [d[-1]]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = (v - x[i]) / h[i]
		return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]

	return at


WING = FACTS["wing"]
_front, _back, _camber, _thick = (curved(WING[k]) for k in ("leading_height", "trailing_height", "camber", "thickness"))


def _line(points, y):
	# A straight line through two points (aft, out), carried on past them
	(a, p), (b, q) = points
	return a + (b - a) * (np.asarray(y, float) - p) / (q - p)


def leading(y):
	return _line(WING["leading"], y)


def trailing(y):
	return _line(WING["trailing"], y)


def aerofoil(x):
	# Half thickness along a chord as a share of its crest: a NACA four figure
	# form with its crest moved aft and its trailing edge closed
	x = np.clip(np.asarray(x, float), 0, 1) ** (np.log(0.3) / np.log(WING["crest"]))
	return np.maximum(2.969 * np.sqrt(x) - 1.26 * x - 3.516 * x**2 + 2.843 * x**3 - 1.036 * x**4, 0) / 1.0003


def wing(s, y):
	# The wing at stations and places out: the height of its middle and half its thickness
	s, y = np.asarray(s, float), np.asarray(y, float)
	chord = trailing(y) - leading(y)
	x = np.clip((s - leading(y)) / chord, 0, 1)
	return _front(y) * (1 - x) + _back(y) * x + _camber(y) * 4 * x * (1 - x), aerofoil(x) * _thick(y) * chord / 2


_join = curved(WING["join"])


def gap(s):
	# Half the thickness of the body's edge: the wing's where it joins, and behind the step at the flap's cove drawn in along
	# the boom's root
	s, step = np.asarray(s, float), np.array(WING["step"], float)
	root = np.minimum(s, step[0, 0])
	return np.where(s < 12.11, 0, np.where(s < step[0, 0] - 1e-4, wing(root, _join(root))[1], np.interp(s, step[:, 0], step[:, 1])))


SOFT = curved(FACTS["body"]["soft"]["at"])      # how far back from the cowl's upper corner its rounding starts


class Body:
	# One of the two skins, "nose" (the hull) or "cowl", from a table of knots:
	# {group: {line: {"at": [[aft, out, up, round], ...]}}}
	def __init__(self, which, table=None):
		table = table or BODY
		self.names = HULL if which == "nose" else COWL
		self.lines = {n: [curved(table["shared" if n in SHARED else which][n]["at"], k) for k in (1, 2, 3)] for n in self.names}

	def corners(self, s):
		# The corners at stations: (..., lines, 3) as out, up, rounding share
		return np.stack([np.stack([f(s) for f in self.lines[n]], -1) for n in self.names], -2)

	def half(self, s):
		# The half sections at stations, keel to spine: (..., columns, 2), out and up
		# The cowl's edge stands twice, under and over the wing's root
		c = self.corners(s)
		p, r = c[..., :2], np.clip(c[..., 2:], 0, 0.92)              # fully round neighbours would leave the run between them no width, its columns one on another
		if "edge" in self.names:
			edge = self.names.index("edge")
			g = np.stack([np.zeros(np.shape(s)), gap(s)], -1)
			p = np.concatenate([p[..., :edge, :], (p[..., edge, :] - g)[..., None, :], (p[..., edge, :] + g)[..., None, :], p[..., edge + 1 :, :]], -2)
			r = np.concatenate([r[..., :edge, :], np.zeros_like(r[..., :2, :]), r[..., edge + 1 :, :]], -2)
		count = p.shape[-2]
		mirror = np.array([-1.0, 1.0])
		before = np.concatenate([p[..., 1:2, :] * mirror, p[..., :-1, :]], -2)
		after = np.concatenate([p[..., 1:, :], p[..., -2:-1, :] * mirror], -2)
		start, end = p + (before - p) * r / 2, p + (after - p) * r / 2
		if "corner" in self.names:      # its rounding keeps its size where the hull's lower corner, the next line in, leaves the belly
			k = self.names.index("corner")
			way = before[..., k, :] - p[..., k, :]
			start[..., k, :] = p[..., k, :] + way * np.minimum(BODY["reach"]["most"] / np.linalg.norm(way, axis=-1), 1)[..., None] * r[..., k, :] / 2
		if "edge" in self.names:      # the corner ahead of the wing's root, rounded by its own measure: both of its columns' groups along one curve
			away = lambda q: (q - p[..., edge, :]) / np.linalg.norm(q - p[..., edge, :], axis=-1)[..., None] * SOFT(s)[..., None]
			bend = p[..., edge, :], start[..., edge, :] + away(p[..., edge - 1, :]), end[..., edge + 1, :] + away(p[..., edge + 2, :])
			start[..., edge, :], end[..., edge + 1, :] = bend[1:]
		out = []
		for k in range(count):
			span = np.linspace(0, 1, SPLIT + 1)
			span = span[SPLIT // 2:] if k == 0 else span[: SPLIT // 2 + 1] if k == count - 1 else span
			for t in span:
				out.append((1 - t) ** 2 * start[..., k, :] + 2 * t * (1 - t) * p[..., k, :] + t * t * end[..., k, :])
			if k < count - 1:
				for t in np.linspace(0, 1, RUN + 1)[1:-1]:
					out.append(end[..., k, :] * (1 - t) + start[..., k + 1, :] * t)
		if "edge" in self.names:
			first = SPLIT // 2 + 1 + (edge - 1) * (SPLIT + 1) + edge * (RUN - 1)
			for i, t in enumerate(np.linspace(0, 1, 2 * (SPLIT + 1) + RUN - 1)):
				curve = (1 - t) ** 2 * bend[1] + 2 * t * (1 - t) * bend[0] + t * t * bend[2]
				out[first + i] = np.where((SOFT(s) > 0)[..., None], curve, out[first + i])
		return np.stack(out, -2)

	def grid(self, stations):
		# The starboard half skin: (stations, columns, 3) as aft, up, out
		s = np.asarray(stations, float)
		h = self.half(s)
		return np.stack([np.broadcast_to(s[:, None], h.shape[:-1]), h[..., 1], h[..., 0]], -1)


_mouth = np.array([BODY["mouth"]["corners"][n] for n in ("top_outer", "top_inner", "bottom_outer", "bottom_inner")], float)   # aft, out, up
_middle = _mouth.mean(0)
MOUTH = np.linalg.svd(_mouth - _middle)[2][2]   # the lips' plane, its normal facing aft
MOUTH = MOUTH * np.sign(MOUTH[0])


def humped(ring):
	# A half section's top, chine to middle (aft, up, out), with the back's lift and the hump behind the canopy's lid on it
	f, s, z = FACTS["hump"], float(ring[-1, 0]), np.abs(ring[:, 2])      # its own station at the middle: the sides are swept
	read = lambda key: float(curved(f[key])(s))
	out = ring.copy()
	if f["spine"][0][0] < s < f["spine"][-1][0]:
		out[:, 1] += read("spine") * np.cos(np.clip(z / f["reach"], 0, 1) * math.pi / 2) ** 2
	if f["crest"][0][0] < s < f["crest"][-1][0]:
		rise = max(read("crest") - out[-1, 1], 0.0)
		out[:, 1] += rise * (1 - np.clip(z / read("width"), 0, 1) ** f["flat"]) ** 2
	return out


def ahead(points):
	# Whether points (aft, up, out; either side) lie ahead of the intake's lips
	p = np.asarray(points, float)
	return (p[..., 0] - _middle[0]) * MOUTH[0] + (np.abs(p[..., 2]) - _middle[1]) * MOUTH[1] + (p[..., 1] - _middle[2]) * MOUTH[2] < 0


BUMP = FACTS["bump"]


def slot(names):
	# Each named corner's middle column in a half section
	out, at = {}, 0
	for i, n in enumerate(names):
		out[n] = 0 if i == 0 else at + SPLIT // 2
		at += (SPLIT // 2 if i in (0, len(names) - 1) else SPLIT) + RUN
	return out


def hull(stations):
	# The hull's starboard half, its rings swept aft beside the intake so that one runs along the front edge of the bump, and
	# the bump on it. The bump goes on past the lips into the duct
	body, at = Body("nose"), slot(HULL)
	s = np.asarray(stations, float)
	(apex, high, _), (top, *_), (foot, *_) = BUMP["apex"], BUMP["top"], BUMP["foot"]
	soft = BUMP["soft"]
	low, chine, brow = at["bilge"], at["chine"], at["brow"]
	ring = body.half(apex)
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(ring[low : chine + 1], axis=0).T))])
	t = run / run[-1]                                           # each column's share of the way up the side
	peak = float(np.interp(high, ring[low : chine + 1, 1], t))
	back = np.where(t > peak, (top - apex) * (t - peak) / (1 - peak), (foot - apex) * (peak - t) / peak)
	reach = np.linspace(0, foot - apex, 40)                     # below the point the edge runs straight in the side view: each column's own height finds its station
	tall = np.array([body.half(apex + r)[low : chine + 1, 1] for r in reach])
	for _ in range(12):
		y = np.array([np.interp(b, reach, tall[:, j]) for j, b in enumerate(back)])
		back = np.where(t > peak, back, (foot - apex) * np.clip((high - y) / (high - y[0]), 0, 1))
	ease = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
	swept = np.zeros(ring.shape[0])
	swept[low : chine + 1] = back
	swept[: low + 1] = back[0] * ease(np.arange(low + 1) / low)
	swept[chine : brow + 1] = back[-1] * ease(1 - np.arange(brow - chine + 1) / (brow - chine))
	place = s[:, None] + swept * ease((s[:, None] - 2.9) / (apex - 2.9))
	grid = np.stack([body.half(place[:, j])[:, j] for j in range(len(swept))], 1)
	grid = np.stack([place, grid[..., 1], grid[..., 0]], -1)
	side = grid[:, low : chine + 1]
	lean = math.radians(BUMP["lean"])
	front = apex + BUMP["band"] + back
	rise = np.clip((side[..., 0] - front) / np.maximum(BUMP["end"] - front, 0.35), 0, 1)
	rise = rise * rise / (rise + soft) * (1 + soft)
	height = BUMP["height"] * np.sin(np.pi * t ** BUMP["skew"]) * (1 - np.exp(-((t / BUMP["toe"]) ** 2))) * np.sin(np.pi / 2 * np.clip(rise, 0, 1)) ** BUMP["start"]
	side += height[..., None] * [0, -math.sin(lean), math.cos(lean)]
	return grid


def frame(grid):
	# From aft, up, out to the solve's x forward, y up, z starboard about the nose tip
	return np.asarray(grid) * [-1, 1, 1]
