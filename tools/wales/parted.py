# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Two fittings whose faces lie over each other in one plane tear where they are drawn, and hundreds of hers do: a knee's side flush with its floor's end, a
# lamp's foot with its yard. The smaller fitting's face is moved off the larger's by the few millimetres the game's camera needs to tell them apart
# (../ford/depth.py): in behind it where both wear one paint, out in front where they differ, so that no paint is lost. What shares more than MOST is a
# fault in the shape, and is left for ../ford/stacks.py to find if it can be seen.
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
sys.path.append(str(HERE.parent / "ford"))   # last: it holds modules named as some here are
import depth  # noqa: E402
import sheets  # noqa: E402

LEAST, MOST = 1e-4, 3.0   # square metres shared: less than this shows nowhere, more is not a fitting's
NEAR, SAME = 4e-3, 5e-4   # metres: faces this near lie in one plane, and this near neither was set before the other
GAP = 2e-3, 0.02   # metres: the least and the most a face is moved
PLAIN = ("net", "rail", "glass")
CELL, SHEET, BATCH = 0.03, 0.02, 400


def clipped(p, q, way):
	# The area two triangles share seen along `way`, and the first's height over the second in the middle of it
	x = np.cross(way, (1.0, 0, 0) if abs(way[0]) < 0.7 else (0, 1.0, 0))
	x /= np.linalg.norm(x)
	y = np.cross(way, x)
	part, other = ([(float(v @ x), float(v @ y)) for v in t] for t in (p, q))
	for i in range(3):
		(ax, ay), (bx, by) = other[i], other[(i + 1) % 3]
		off = [(bx - ax) * (v[1] - ay) - (by - ay) * (v[0] - ax) for v in part]
		kept = []
		for k, v in enumerate(part):
			if (off[k - 1] < 0) != (off[k] < 0):
				u, r = part[k - 1], off[k - 1] / (off[k - 1] - off[k])
				kept.append((u[0] + (v[0] - u[0]) * r, u[1] + (v[1] - u[1]) * r))
			if off[k] >= 0:
				kept.append(v)
		part = kept
		if len(part) < 3:
			return 0.0, 0.0
	area = sum(part[i - 1][0] * part[i][1] - part[i][0] * part[i - 1][1] for i in range(len(part))) / 2
	middle = x * np.mean([v[0] for v in part]) + y * np.mean([v[1] for v in part])
	high = []
	for t in (p, q):
		n = np.cross(t[1] - t[0], t[2] - t[0])
		high.append(float((t[0] - middle) @ n / (way @ n)))
	return area, high[0] - high[1]


def shared(places, source, asked):
	# Every two triangles of different fittings that lie over each other in one plane, facing one way: [(one, the other, area, height between them)]
	flat = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(flat, axis=1) / 2
	mine = np.flatnonzero(asked & (size > LEAST))
	t, n, whose = places[mine], flat[mine] / (2 * size[mine])[:, None], source[mine]
	off, low, high, pairs = (t.mean(1) * n).sum(1), t.min(1), t.max(1), set()
	for shift in (0, 0.5):   # filed twice, half a cell apart, so that no edge of a cell parts two alike
		key = np.concatenate([np.floor(n / CELL + shift + 0.25), np.floor(off / SHEET + shift)[:, None]], 1).astype(np.int64)
		_, cell = np.unique(key, axis=0, return_inverse=True)
		cell = cell.ravel()
		order = np.argsort(cell, kind="stable")
		for group in np.split(order, np.flatnonzero(np.diff(cell[order])) + 1):
			if len(np.unique(whose[group])) < 2:
				continue
			for first in range(0, len(group), BATCH):
				some = group[first:first + BATCH]
				i, j = np.nonzero(((low[some, None] < high[None, group] + NEAR) & (low[None, group] < high[some, None] + NEAR)).all(2))
				i, j = some[i], group[j]
				good = (i < j) & (whose[i] != whose[j])
				i, j = i[good], j[good]
				good = ((n[i] * n[j]).sum(1) > 0.999) & (np.abs(((t[j].mean(1) - t[i][:, 0]) * n[i]).sum(1)) < 0.03)
				pairs.update(zip(i[good].tolist(), j[good].tolist()))
	out = []
	for i, j in sorted(pairs):
		area, high_ = clipped(t[i], t[j], n[i])
		if area > LEAST / 10 and abs(high_) < NEAR:
			out.append((int(mine[i]), int(mine[j]), area, high_))
	return out


def part(soup):
	# Moves the faces, and says how many and which two fittings share too much
	places = np.array(soup.places, float)
	names, source = np.unique(np.array(soup.source), return_inverse=True)
	paint, asked = np.array(soup.paint), ~np.isin(np.array(soup.wears), PLAIN)
	flat = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(flat, axis=1) / 2
	whole = np.bincount(source, size)
	order = np.argsort(source, kind="stable")
	bounds = np.searchsorted(source[order], np.arange(len(names) + 1))
	faces = lambda s: order[bounds[s]:bounds[s + 1]]
	found, sides, meets = {}, [], {}

	def side(face):
		# the fitting's face a triangle belongs to, by its plane
		way = flat[face] / (2 * size[face])
		middle = places[face].mean(0)
		for k in found.setdefault(int(source[face]), []):
			if sides[k][1] @ way > 0.9999 and abs((middle - sides[k][2]) @ sides[k][1]) < 1e-3:
				return k
		sides.append((int(source[face]), way, middle))
		found[int(source[face])].append(len(sides) - 1)
		return len(sides) - 1

	for i, j, area, high in shared(places, source, asked):
		a, b = side(i), side(j)
		m = meets.setdefault((min(a, b), max(a, b)), [0.0, 0.0, False])
		m[0] += area
		m[1] += area * (high if a < b else -high)
		m[2] |= bool(paint[i] != paint[j])
	near, large = {}, []
	for (a, b), (area, high, differ) in sorted(meets.items()):
		if area > MOST:
			large.append((area, names[sides[a][0]], names[sides[b][0]]))
		elif area > LEAST:
			near.setdefault(a, []).append((b, area, high / area, differ))
			near.setdefault(b, []).append((a, area, -high / area, differ))
	shift, moved = {}, np.zeros_like(places)
	for a in sorted(near, key=lambda k: (-whole[sides[k][0]], names[sides[k][0]], k)):
		s, way, middle = sides[a]
		mine = places[faces(s)]
		thick = float(np.ptp(mine @ way))
		behind, before = 0.0, 0.0
		for b, area, high, differ in near[a]:
			if b not in shift:
				continue
			gap = min(max(GAP[0], 1.5 * depth.needed(area ** 0.5)), GAP[1], max(thick / 3, 1e-3))
			if high > SAME or differ and high > -SAME:
				before = max(before, shift[b] - high + gap)
			else:
				behind = min(behind, shift[b] - high - gap)
		shift[a] = before or behind if max(before, -behind) > 1e-6 else 0.0
		if shift[a]:
			moved[faces(s)] += np.where(np.abs((mine - middle) @ way)[..., None] < 1e-3, way * shift[a], 0)
	soup.places = places + moved
	soup.normals = sheets.normals(soup)
	return sum(1 for v in shift.values() if v), sorted(large, reverse=True)


def fighting(soup):
	# What still lies too near to tell apart, by the two fittings: {(one, the other): square metres}
	out, source, wears = {}, np.array(soup.source), np.array(soup.wears)
	pairs = [p for p in shared(np.array(soup.places, float), np.unique(source, return_inverse=True)[1], ~np.isin(wears, PLAIN)) if abs(p[3]) < depth.needed(p[2] ** 0.5)]
	for i, j, area, _ in pairs:
		two = tuple(sorted((str(source[i]), str(source[j]))))
		out[two] = out.get(two, 0) + area
	return out
