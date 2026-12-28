# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's body as functions and grids of points, in the jet's own frame: inches of fuselage station (FS, aft),
# waterline (WL, up) and buttline (BL, out to starboard). The numbers are facts.json's `body`. numpy only, so a shape
# can be measured and drawn over the photos without Blender.
#
# A half section is a polygon of named lines run along the body from the keel round the side to the spine; each
# corner is rounded by its own share of the way to its neighbours (0 sharp, 1 a smooth curve through the sides'
# middles). Two skins:
#   body   the whole fuselage from the nose to the tail cone, closed under the canopy
#   glass  the windscreen and canopy, which stand on the sill
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
BODY = FACTS.get("body")
SKINS = {
	"body": ("keel", "chine", "side", "shoulder", "brow", "spine"),
	"glass": ("foot", "flank", "haunch", "crown"),
}
OPEN = ("glass",)  # skins that stand on another: their first line is their foot
MIDDLE = ("keel", "spine", "crown")  # lines on the middle, whose BL is always 0
SPLIT, RUN = 6, 4  # columns round each corner, and along each flat between two


def curved(points, column=1):
	"""A monotone cubic (Fritsch-Carlson) through points, held level past its ends."""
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


def nosed(s):
	"""Stations stretched toward the nose's tip by their root, and only scaled aft of FS 175, so that a line run evenly along
	them closes on the tip as a round nose does: square to the axis, where one run along the stations makes a cone."""
	ahead = np.asarray(s, float) - BODY["ends"][0]
	near = np.clip(ahead, 0, 45.0)
	return near + 10 * np.sqrt(near) + np.maximum(ahead - 45.0, 0) * (1 + 5 / np.sqrt(45.0)) + np.minimum(ahead, 0)


def line(at, column):
	"""One column of a body line's knots [FS, ...] as a function of the station."""
	p = np.asarray(at, float)
	f = curved(np.column_stack([nosed(p[:, 0]), p[:, column]]))
	return lambda s: f(nosed(s))


def rounded(p, r, split=None, run=None, open=False):
	"""Half sections from their corners (..., lines, 2) and rounding shares (..., lines): both ends lie on the middle and
	are rounded into their own mirror image, but the first of an open one, which starts sharp on its foot. Columns stand
	at fixed places round the corners and along the flats."""
	split, run = split or SPLIT, run or RUN
	count, mirror, r = p.shape[-2], np.array([-1.0, 1.0]), np.clip(r, 0, 1)[..., None]
	before = np.concatenate([p[..., :1, :] if open else p[..., 1:2, :] * mirror, p[..., :-1, :]], -2)
	if open:
		r = np.concatenate([np.zeros_like(r[..., :1, :]), r[..., 1:, :]], -2)
	after = np.concatenate([p[..., 1:, :], p[..., -2:-1, :] * mirror], -2)
	start, end, out = p + (before - p) * r / 2, p + (after - p) * r / 2, []
	for k in range(count):
		span = np.linspace(0, 1, split + 1)
		span = span[split // 2 :] if k == 0 else span[: split // 2 + 1] if k == count - 1 else span
		out += [(1 - t) ** 2 * start[..., k, :] + 2 * t * (1 - t) * p[..., k, :] + t * t * end[..., k, :] for t in span]
		if k < count - 1:
			out += [end[..., k, :] * (1 - t) + start[..., k + 1, :] * t for t in np.linspace(0, 1, run + 1)[1:-1]]
	return np.stack(out, -2)


class Skin:
	"""One skin from a table of lines, {line: {"at": [[FS, BL, WL, rounding share], ...]}}."""

	def __init__(self, which, table=None):
		table = table or BODY["lines"]
		self.which, self.names = which, SKINS[which]
		self.lines = [[line(table[n]["at"], k) for k in (1, 2, 3)] for n in self.names]

	def corners(self, s):
		"""The corners at stations: (..., lines, 3) as BL, WL, rounding share."""
		return np.stack([np.stack([f(s) for f in line], -1) for line in self.lines], -2)

	def half(self, s, split=None, run=None):
		"""The half sections at stations: (..., columns, 2), BL and WL, from the keel round to the spine."""
		c = self.corners(np.asarray(s, float))
		return rounded(c[..., :2], c[..., 2], split, run, open=self.which in OPEN)

	def grid(self, s, split=None, run=None):
		"""The starboard half: (stations, columns, 3) as FS, WL, BL."""
		s = np.asarray(s, float)
		h = self.half(s, split, run)
		return np.stack([np.broadcast_to(s[:, None], h.shape[:-1]), h[..., 1], h[..., 0]], -1)

	def even(self, s, inch):
		"""The same as grid(), its columns spaced evenly between one line's corner and the next, about `inch` apart: for
		building, where grid()'s own bunch up at the corners. The columns' count is one for the whole stretch."""
		return spaced(self.grid(s, 12, 8), [column(self.which, n, 12, 8) for n in self.names], inch)

	def side(self, s, w):
		"""The half breadth at a station and waterline."""
		h = self.half(float(s), 12, 8)
		k = np.argsort(h[:, 1], kind="stable")
		return float(np.interp(w, h[k, 1], h[k, 0]))


def spaced(grid, corners, inch):
	"""A grid's rows laid out again, evenly between the columns given as corners, about `inch` apart at their mean length."""
	out = []
	for k, (a, b) in enumerate(zip(corners, corners[1:])):
		run = np.concatenate([np.zeros((len(grid), 1)), np.cumsum(np.linalg.norm(np.diff(grid[:, a : b + 1], axis=1), axis=2), axis=1)], 1)
		n = max(1, int(np.ceil(run[:, -1].mean() / inch)))
		for t in np.linspace(0, 1, n + 1)[0 if k == 0 else 1 :]:
			out.append(np.stack([[np.interp(t * r[-1], r, row[:, c]) for c in range(3)] for r, row in zip(run + 1e-9 * np.arange(run.shape[1]), grid[:, a : b + 1])]))
	return np.stack(out, 1)


def column(which, line, split=None, run=None):
	"""The column at a corner's middle in a half section."""
	split, run = split or SPLIT, run or RUN
	k = SKINS[which].index(line)
	return 0 if k == 0 else split // 2 + 1 + (k - 1) * (split + 1) + k * (run - 1) + split // 2


def shapes(triangles):
	"""Every part so far as triangles for look.py: {name: (triangles, colour)}."""
	import nacelle, surfaces
	ends = BODY["ends"]
	run = np.linspace(0, 1, 14) ** 2
	out = {
		"body": (triangles(Skin("body").grid(np.concatenate([ends[0] + 14 * run, np.linspace(ends[0] + 18, ends[1] - 18, 150), ends[1] - 14 * run[::-1]]))), "skin"),
		"glass": (triangles(Skin("glass").grid(np.linspace(*BODY["glass"], 70))), "glass"),
	}
	return out | surfaces.shapes(triangles) | nacelle.shapes(triangles)
