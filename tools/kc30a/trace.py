# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Traces the tanker's painted markings from public photos laid flat on the
# model's own skin: a photo's pixels are read through its solved camera at each
# point of a chart, the ink's outline taken where the tone crosses half way,
# and written to markings.json in millimetres for paint.py.
import numpy as np


def contours(field, level):
	# Closed outlines where a grid crosses a level: [(n, 2)] as (column, row),
	# linear between samples, ink (below the level) on one side throughout
	f = np.pad(np.asarray(field, float), 1, constant_values=level + abs(level) + 1) - level
	f = np.where(f == 0, 1e-9, f)
	inside = f < 0
	following = {}

	def cross(a, b):
		(r, c), (r2, c2) = a, b
		t = f[r, c] / (f[r, c] - f[r2, c2])
		return (c + (c2 - c) * t - 1, r + (r2 - r) * t - 1)

	code = inside[:-1, :-1] * 1 + inside[:-1, 1:] * 2 + inside[1:, 1:] * 4 + inside[1:, :-1] * 8
	points = {}
	for r, c in zip(*np.nonzero((code > 0) & (code < 15))):
		corner = [(r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c)]
		# walk the cell's edges: ink on the left of each step
		starts, ends = [], []
		for k in range(4):
			a, b = corner[k], corner[(k + 1) % 4]
			if inside[a] != inside[b]:
				edge = (min(a, b), max(a, b))
				points[edge] = cross(a, b)
				(starts if inside[a] else ends).append(edge)
		if len(starts) == 2 and not inside[r, c]:   # a saddle: keep the ink's corners apart
			ends = ends[::-1]
		for a, b in zip(starts, ends):
			following[a] = b
	out = []
	while following:
		first, at = following.popitem()
		line = [points[first]]
		while at != first:
			line.append(points[at])
			at = following.pop(at, first)
		if len(line) > 3:
			out.append(np.array(line))
	return out


def simplified(line, slack):
	# A closed outline with only the corners it needs to stay within `slack`
	line = np.asarray(line, float)
	far = int(np.argmax(((line - line[0]) ** 2).sum(1)))
	keep = {0, far}
	stack = [(0, far), (far, len(line))]
	ring = np.vstack([line, line[:1]])
	while stack:
		a, b = stack.pop()
		if b - a < 2:
			continue
		d = ring[b] - ring[a]
		q = ring[a + 1 : b] - ring[a]
		t = np.clip((q @ d) / max(d @ d, 1e-12), 0, 1)
		off = np.linalg.norm(q - t[:, None] * d, axis=1)
		k = int(np.argmax(off))
		if off[k] > slack:
			k += a + 1
			keep.add(k)
			stack += [(a, k), (k, b)]
	return line[sorted(keep)]


def area(line):
	x, y = np.asarray(line).T
	return float((x * np.roll(y, -1) - y * np.roll(x, -1)).sum() / 2)


def smoothed(field, radius):
	# A box's mean, twice: less grain before a trace
	f = np.asarray(field, float)
	for _ in range(2):
		for axis in (0, 1):
			f = sum(np.roll(f, k, axis) for k in range(-radius, radius + 1)) / (2 * radius + 1)
	return f
