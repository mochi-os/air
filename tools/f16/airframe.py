# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16C's outer shape as functions and grids of points, in the jet's own frame: inches of fuselage station (FS,
# aft), waterline (WL, up) and buttline (BL, out to starboard). The numbers are facts.json's `body`. numpy only, so
# a shape can be measured and drawn over the photos without Blender.
#
# A half section is a polygon of named lines run along the body from the keel round the side to the spine; each
# corner is rounded by its own share of the way to its neighbours (0 sharp, 1 a smooth curve through the sides'
# middles). Four skins share lines:
#   nose     the radome back to the step where the gap over the intake ends
#   intake   the intake's body from its lip to that step, closed over the top
#   body     from the step back, the two made one, the strake's edge opening into the wing's root and the shelf's side
#   housing  the round engine housing behind FS 495, where the shelves leave it (aft.py), with its bare ring
# `glass`, the canopy with the fixed glass behind its arch, stands on the canopy frame's upper edge, which the sill follows; `base`, the fairing the fin stands on, on
# the engine housing's top, clear of it behind FS 494.
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
BODY = FACTS.get("body")
UPPER = ("over", "brow", "shoulder", "sill", "spine")
SKINS = {
	"nose": ("chin", "cheek", "bilge", "under", *UPPER),
	"intake": ("keel", "belly", "corner", "wall", "top", "crease", "roof"),
	"flare": ("keel", "belly", "corner", "wall", "top", "crease", "root", "strake", "under", *UPPER),
	"body": ("keel", "belly", "corner", "wall", "root", "strake", "under", *UPPER),
	"housing": ("keel", "belly", "corner", "wall", "side", "brow", "shoulder", "sill", "spine"),
	"glass": ("foot", "flank", "haunch", "crown"),
	"base": ("hem", "panel", "rim", "ridge"),
}
OPEN = ("glass", "base")  # skins that stand on another: their first line is their foot
MIDDLE = ("chin", "keel", "roof", "spine", "crown", "ridge")  # lines on the middle, whose BL is always 0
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


ROOT = (240.0, 276.0)     # the stations the strake takes to become the wing


class Skin:
	"""One skin from a table of lines, {line: {"at": [[FS, BL, WL, rounding share], ...]}}."""

	def __init__(self, which, table=None):
		table = table or BODY["lines"]
		self.which, self.names = which, SKINS[which]
		self.lines = [[curved(table[n]["at"], k) for k in (1, 2, 3)] for n in self.names]

	def corners(self, s):
		"""The corners at stations: (..., lines, 3) as BL, WL, rounding share."""
		return np.stack([np.stack([f(s) for f in line], -1) for line in self.lines], -2)

	def half(self, s, split=None, run=None):
		"""The half sections at stations: (..., columns, 2), BL and WL, from the keel round to the spine."""
		s = np.asarray(s, float)
		c = self.corners(s)
		h = rounded(c[..., :2], c[..., 2], split, run, open=self.which in OPEN)
		if self.which not in ("body", "flare") or not np.any((s > ROOT[0]) & (s < ROOT[1])):
			return h
		k = self.names.index("over")     # the wing's blunt nose stands up at the strake's edge, not across the whole blend inboard of it
		rise = self.lines[k][1]
		ends = [(rise(x), (rise(x + way) - rise(x)) * way) for x, way in ((ROOT[0], -1.0), (ROOT[1], 1.0))]
		long = ROOT[1] - ROOT[0]
		u = np.clip((s - ROOT[0]) / long, 0, 1)
		fair = (1 + 2 * u) * (1 - u) ** 2 * ends[0][0] + u * (1 - u) ** 2 * long * ends[0][1] + u * u * (3 - 2 * u) * ends[1][0] + u * u * (u - 1) * long * ends[1][1]
		smooth = c.copy()
		smooth[..., k, 1] = np.where((s > ROOT[0]) & (s < ROOT[1]), fair, c[..., k, 1])
		eased = rounded(smooth[..., :2], smooth[..., 2], split, run)
		inboard = np.maximum(c[..., k, 0][..., None] - h[..., 0], 0)
		inboard[..., : column(self.which, "over", split, run)] = 0
		return h + (eased - h) * (1 - np.exp(-((inboard / 2.5) ** 2)))[..., None]

	def grid(self, s, split=None, run=None):
		"""The starboard half: (stations, columns, 3) as FS, WL, BL."""
		s = np.asarray(s, float)
		h = self.half(s, split, run)
		return np.stack([np.broadcast_to(s[:, None], h.shape[:-1]), h[..., 1], h[..., 0]], -1)

	def even(self, s, inch):
		"""The same as grid(), its columns spaced evenly between one line's corner and the next, about `inch` apart: for
		building, where grid()'s own bunch up at the corners. The columns' count is one for the whole stretch."""
		return spaced(self.grid(s, 12, 8), [column(self.which, n, 12, 8) for n in self.names], inch)

	def raked(self, front, aft, share, split=None, run=None):
		"""The same between two raked ends, each FS as a function of WL: share runs 0 to 1 between them, on each column."""
		share = np.asarray(share, float)[:, None]
		s = np.broadcast_to(front(80) + (aft(80) - front(80)) * share, (len(share), self.half(100.0, split, run).shape[0])).copy()
		for _ in range(12):  # each column's height settles where its ends lie
			h = self.half(s, split, run)[..., np.arange(s.shape[1]), np.arange(s.shape[1]), :]
			s = front(h[..., 1]) * (1 - share) + aft(h[..., 1]) * share
		return np.stack([s, h[..., 1], h[..., 0]], -1)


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
	b = BODY
	lip, step = curved(b["rake"]["lip"]), curved(b["rake"]["step"])
	out = {
		"nose": (triangles(Skin("nose").grid(np.concatenate([np.linspace(-6.8, 2, 8), np.linspace(4, 222, 90)]))), "skin"),
		"intake": (triangles(Skin("intake").raked(lip, step, np.linspace(0, 1, 16))), "skin"),
		"body": (triangles(Skin("body").grid(np.linspace(b["step"], b["aft"], 100))), "skin"),
		"housing": (triangles(Skin("housing").grid(np.linspace(b["aft"], b["ring"], 14))), "skin"),
		"base": (triangles(Skin("base").grid(np.linspace(346.5, 531, 70))), "skin"),
		"glass": (triangles(Skin("glass").grid(np.concatenate([91.8 + 6 * np.linspace(0, 1, 14) ** 2, np.linspace(100, 224, 60), 228.8 - 4 * np.linspace(1, 0, 14) ** 2]))), "glass"),
	}
	import aft, surfaces
	return out | surfaces.shapes(triangles) | aft.shapes(triangles)
