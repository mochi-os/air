# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-35's outer shape as functions and grids of points, in the facts' frame:
# metres aft of the nose tip, up from the nose tip, out to starboard. The
# numbers are facts.json's `body` and `wing`. numpy only, so shapes can be
# measured and drawn over the photos without Blender.
#
# The body is two skins that share most of their lines, as the J-20's is: the
# hull, from the nose tip to the intakes' inner ends, the canopy's outside in it,
# and the cowl, the outside behind the intakes' lips. The heel is where the lower lip
# meets the hull's side; the swell is the crest of the bump ahead of the intake. A half section is a polygon of
# named lines run along the body from the keel round the side to the spine; each
# corner is rounded by its own share of the way to its neighbours (0 sharp, 1 a
# smooth curve through the sides' middles). Each line is a cubic spline through
# few knots, so what the photos do not ask for cannot wave.
import json, os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = json.load(open(os.path.join(HERE, "facts.json")))
BODY = FACTS["body"]
SHARED = ("keel", "belly", "bilge", "heel", "chine", "valley", "brow", "shoulder", "crown", "ridge", "spine")
HULL = ("keel", "belly", "bilge", "heel", "lower", "upper", "swell", "chine", "valley", "brow", "shoulder", "crown", "ridge", "spine")            # keel to spine
COWL = ("keel", "belly", "bilge", "heel", "corner", "wall", "edge", "chine", "valley", "brow", "shoulder", "crown", "ridge", "spine")
SPLIT = 6      # columns round each corner
RUN = 4        # columns along each flat between two


def curved(points, column=1):
	# A cubic spline through points with no bend at its ends, held level past them
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, column]
	n, h = len(x), np.diff(x)
	if n < 3:
		return lambda v: np.interp(np.asarray(v, float), x, y)
	A = np.zeros((n, n))
	b = np.zeros(n)
	A[0, 0] = A[-1, -1] = 1
	k = np.arange(1, n - 1)
	A[k, k - 1], A[k, k], A[k, k + 1] = h[:-1], 2 * (h[:-1] + h[1:]), h[1:]
	b[k] = 6 * (np.diff(y[1:]) / h[1:] - np.diff(y[:-1]) / h[:-1])
	m = np.linalg.solve(A, b)

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, n - 2)
		a, c, w = x[i + 1] - v, v - x[i], h[i]
		return (m[i] * a**3 + m[i + 1] * c**3) / (6 * w) + (y[i] / w - m[i] * w / 6) * a + (y[i + 1] / w - m[i + 1] * w / 6) * c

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


def seam(s, y, up):
	# The body's edge where the wing grows from it: (its height, half its thickness). The wing owns the line along its root;
	# ahead of it and behind, the body's own height comes back over a metre
	s, y = np.asarray(s, float), np.asarray(y, float)
	first, last = leading(y), trailing(y)
	away = np.clip(np.maximum(first - s, s - last), 0, 1)
	share = 1 - away * away * (3 - 2 * away)
	middle, half = wing(s, y)
	return up + (middle - up) * share, np.where((s < first) | (s > last), 0, half)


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
		p, r = c[..., :2], np.clip(c[..., 2:], 0, 1)
		if "edge" in self.names:
			k = self.names.index("edge")
			height, half = seam(s, p[..., k, 0], p[..., k, 1])
			p = p.copy()
			p[..., k, 1] = height
			g = np.stack([np.zeros(np.shape(s)), half], -1)
			p = np.concatenate([p[..., :k, :], (p[..., k, :] - g)[..., None, :], (p[..., k, :] + g)[..., None, :], p[..., k + 1 :, :]], -2)
			r = np.concatenate([r[..., :k, :], np.zeros_like(r[..., :2, :]), r[..., k + 1 :, :]], -2)
		count = p.shape[-2]
		mirror = np.array([-1.0, 1.0])
		before = np.concatenate([p[..., 1:2, :] * mirror, p[..., :-1, :]], -2)
		after = np.concatenate([p[..., 1:, :], p[..., -2:-1, :] * mirror], -2)
		start, end = p + (before - p) * r / 2, p + (after - p) * r / 2
		out = []
		for k in range(count):
			span = np.linspace(0, 1, SPLIT + 1)
			span = span[SPLIT // 2:] if k == 0 else span[: SPLIT // 2 + 1] if k == count - 1 else span
			for t in span:
				out.append((1 - t) ** 2 * start[..., k, :] + 2 * t * (1 - t) * p[..., k, :] + t * t * end[..., k, :])
			if k < count - 1:
				for t in np.linspace(0, 1, RUN + 1)[1:-1]:
					out.append(end[..., k, :] * (1 - t) + start[..., k + 1, :] * t)
		return np.stack(out, -2)

	def grid(self, stations):
		# The starboard half skin: (stations, columns, 3) as aft, up, out
		s = np.asarray(stations, float)
		h = self.half(s)
		return np.stack([np.broadcast_to(s[:, None], h.shape[:-1]), h[..., 1], h[..., 0]], -1)


def slot(names):
	# Each named corner's middle column in a half section
	out, at = {}, 0
	double = "edge" in names
	i = 0
	for n in names:
		for twin in (("edge_under", "edge_over") if n == "edge" else (n,)):
			out[twin] = 0 if i == 0 else at + SPLIT // 2
			at += (SPLIT // 2 if i in (0, len(names) - 1 + double) else SPLIT) + RUN
			i += 1
	return out


_tip, _notch, _low, _inner = (np.array(BODY["mouth"]["corners"][n], float) for n in ("tip", "notch", "bottom_outer", "bottom_inner"))   # aft, out, up


def lip(side, up):
	# The station of the intake's lips at a place across: the top lip's line above, the side lip's and the bottom lip's
	# below. Two planes that meet along the line from the tip to the bottom's inner corner
	planes = []
	for a, b, c in ((_tip, _notch, _inner), (_tip, _low, _inner)):
		A = np.array([[1, p[1], p[2]] for p in (a, b, c)])
		planes.append(np.linalg.solve(A, [a[0], b[0], c[0]]))
	over = (np.asarray(side) - _tip[1]) * (_inner[2] - _tip[2]) - (np.asarray(up) - _tip[2]) * (_inner[1] - _tip[1])
	first = planes[0][0] + planes[0][1] * side + planes[0][2] * up
	second = planes[1][0] + planes[1][1] * side + planes[1][2] * up
	return np.where(over > 0, first, second)


def ahead(points):
	# Whether points (aft, up, out; either side) lie ahead of the intake's lips
	p = np.asarray(points, float)
	return p[..., 0] < lip(np.abs(p[..., 2]), p[..., 1])


def frame(grid):
	# From aft, up, out to the solve's x forward, y up, z starboard about the nose tip
	return np.asarray(grid) * [-1, 1, 1]
