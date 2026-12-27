# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Pieces that share a face's plane, set apart. Where two pieces overlap in one plane and face the same way, the depth
buffer can't tell which is in front and draws both in stripes and teeth (stacks.py finds them). The smaller piece's
face goes in behind the larger's by what their overlap needs (depth.py), or stands out of it where it is of another
paint, a mark meant to be seen. A thin piece moves whole; no piece is pressed to less than PRESSED of its depth."""
import itertools, math

import numpy as np

from depth import needed

PLANE = 1.5e-3   # metres: faces this near one plane share it
FACING = 0.9998  # the cosine within which they are parallel
OVERLAP = 1.5e-3   # metres: the least width of an overlap that counts
CELL = 4.0       # metres: faces are sought in cells this wide
LEAST = 2e-3     # metres: the least a face moves
MOST = 0.03      # and the most
PRESSED = 0.6


def pieces(vertices, edges):
	# The loose piece each vertex is of: the least vertex joined to it
	label = np.arange(vertices)
	if not len(edges):
		return label
	while True:
		least = np.minimum(label[edges[:, 0]], label[edges[:, 1]])
		new = label.copy()
		np.minimum.at(new, edges[:, 0], least)
		np.minimum.at(new, edges[:, 1], least)
		new = new[new]
		if (new == label).all():
			return label
		label = new


def grid(corners, normals, spread=CELL):
	# The cells of space each triangle's plane passes through within its box:
	# (triangle, cell, how far the plane lies from the cell's middle)
	low, high = np.floor((corners.min(1) - PLANE) / spread).astype(np.int64), np.floor((corners.max(1) + PLANE) / spread).astype(np.int64)
	size = high - low + 1
	count = size.prod(1)
	who = np.repeat(np.arange(len(corners)), count)
	k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
	s = size[who]
	cell = low[who] + np.stack([k % s[:, 0], k // s[:, 0] % s[:, 1], k // (s[:, 0] * s[:, 1])], 1)
	off = np.einsum("ij,ij->i", normals[who], (cell + 0.5) * spread - corners[who, 0])
	inside = np.abs(off) <= spread * math.sqrt(3) / 2 + PLANE
	return who[inside], cell[inside], off[inside]


def pairs(corners, normals, piece):
	# Every two triangles of different pieces that lie in one plane near each
	# other and face the same way, each once
	who, cell, off = grid(corners, normals)
	place = ((cell[:, 0] + (1 << 15)) << 32) | ((cell[:, 1] + (1 << 15)) << 16) | (cell[:, 2] + (1 << 15))
	found = []
	# (their facing and their depth in the cell rounded two ways, so that no
	# two alike are parted by where the rounding falls)
	for shift in itertools.product((0.0, 0.5), repeat=4):
		n = np.floor(normals[who] / 0.05 + shift[:3]).astype(np.int64) + 64
		d = np.floor(off / 0.05 + shift[3]).astype(np.int64) + 512
		rest = (n[:, 0] << 34) | (n[:, 1] << 27) | (n[:, 2] << 20) | d
		order = np.lexsort((who, rest, place))
		a, b = place[order], rest[order]
		start = np.flatnonzero(np.r_[True, (a[1:] != a[:-1]) | (b[1:] != b[:-1])])
		length = np.diff(np.r_[start, len(order)])
		row = np.arange(len(order)) - np.repeat(start, length)
		left = np.repeat(length, length) - row - 1   # the ones after it in its group
		first = np.repeat(np.arange(len(order)), left)
		second = first + 1 + np.arange(left.sum()) - np.repeat(np.cumsum(left) - left, left)
		for at in range(0, len(first), 1 << 23):
			i, j = who[order[first[at:at + (1 << 23)]]], who[order[second[at:at + (1 << 23)]]]
			keep = piece[i] != piece[j]
			i, j = i[keep], j[keep]
			keep = np.einsum("ij,ij->i", normals[i], normals[j]) > FACING
			i, j = i[keep], j[keep]
			gap = lambda p, q: np.abs(np.einsum("nkj,nj->nk", corners[q] - corners[p][:, :1], normals[p])).max(1)
			keep = np.minimum(gap(i, j), gap(j, i)) < PLANE
			found.append(np.stack([np.minimum(i, j), np.maximum(i, j)], 1)[keep])
	found = np.unique(np.concatenate(found), axis=0) if found else np.zeros((0, 2), np.int64)
	return found[lapped(corners[found[:, 0]], corners[found[:, 1]], normals[found[:, 0]])] if len(found) else found


def lapped(a, b, normals):
	# Which of the triangles a (N, 3, 3) overlap b in their plane, by more
	# than OVERLAP every way across them: no line along any side parts them
	least = np.full(len(a), np.inf)
	for t in (a, b):
		for k in range(3):
			side = t[:, (k + 1) % 3] - t[:, k]
			across = np.cross(normals, side)
			across /= np.maximum(np.linalg.norm(across, axis=1), 1e-12)[:, None]
			p, q = np.einsum("nkj,nj->nk", a, across), np.einsum("nkj,nj->nk", b, across)
			least = np.minimum(least, np.minimum(p.max(1), q.max(1)) - np.maximum(p.min(1), q.min(1)))
	return least > OVERLAP


def common(a, b, normal):
	# The corners of the two triangles' overlap, in a's plane
	poly = [q for q in a]
	middle = b.mean(0)
	for k in range(3):
		p, q = b[k], b[(k + 1) % 3]
		way = np.cross(normal, q - p)
		if way @ (middle - p) < 0:
			way = -way
		side = [float(way @ (v - p)) for v in poly]
		new = []
		for m in range(len(poly)):
			i, j = side[m], side[(m + 1) % len(poly)]
			if i >= 0:
				new.append(poly[m])
			if (i > 0 > j) or (i < 0 < j):
				new.append(poly[m] + (poly[(m + 1) % len(poly)] - poly[m]) * (i / (i - j)))
		poly = new
		if len(poly) < 3:
			return []
	return poly


def breadth(points, normal):
	# The least width of a flat spread of points, looked across every 5
	# degrees and square to a few of its own sides: a bound on
	# the largest square in it
	p = np.array(points) - points[0]
	u = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal))])
	u /= np.linalg.norm(u)
	turns = np.radians(np.arange(0, 180, 5))[:, None]
	ways = np.cos(turns) * u + np.sin(turns) * np.cross(normal, u)
	sides = [q - r for q, r in zip(points, points[1:]) if np.linalg.norm(q - r) > 1e-3]
	ways = np.concatenate([ways] + [np.cross(normal, s / np.linalg.norm(s))[None] for s in sides[:12]])
	return np.ptp(p @ ways.T, axis=0).min()


def apart(places, triangles, piece, paint, still):
	"""Each vertex's move (N, 3), and what could not be set apart.
	places (N, 3); triangles (M, 3) of them; piece (N,) as pieces(); paint (M,); still (N,), those never moved."""
	moves = np.zeros_like(places, np.float64)
	corners = places[triangles].astype(np.float64)
	normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
	double = np.linalg.norm(normals, axis=1)
	flat = np.flatnonzero(double > 1e-6)
	normals = normals / np.maximum(double, 1e-12)[:, None]
	of = piece[triangles[:, 0]]
	two = pairs(corners[flat], normals[flat], of[flat])
	if not len(two):
		return moves, []
	two = flat[two]
	names = np.unique(of)
	area = dict(zip(names.tolist(), np.bincount(np.searchsorted(names, of), double / 2).tolist()))
	low = {}
	mine = {int(p): None for p in np.unique(of[two])}
	order = np.argsort(piece, kind="stable")
	for p, some in zip(*((lambda u, at: (u.tolist(), np.split(order, at[1:])))(*np.unique(piece[order], return_index=True)))):
		if p in mine:
			mine[p], low[p] = some, tuple(np.round(places[some].min(0), 3).tolist())
	held = {p: bool(still[some].any()) for p, some in mine.items()}
	# the still first, then the largest: each is set against those before it
	rank = {p: k for k, p in enumerate(sorted(mine, key=lambda p: (not held[p], -round(area[p], 4), low[p], tuple(np.round(places[mine[p]].max(0), 3).tolist()), p)))}
	planes = {}   # a piece's planes: [(normal, a point on it)]

	def plane(t):
		p = int(of[t])
		for k, (n, q) in enumerate(planes.setdefault(p, [])):
			if n @ normals[t] > FACING and abs(n @ (corners[t, 0] - q)) < PLANE:
				return p, k
		planes[p].append((normals[t], corners[t, 0]))
		return p, len(planes[p]) - 1
	laps = {}
	for i, j in sorted(two.tolist(), key=lambda t: (-max(double[t[0]], double[t[1]]), t)):
		if rank[int(of[i])] > rank[int(of[j])]:
			i, j = j, i
		shared = common(corners[i], corners[j], normals[i])
		if len(shared) > 2:
			points, kinds = laps.setdefault((plane(j), plane(i)), ([], set()))
			points += shared
			kinds.add(paint[i] == paint[j])
	level, short = {}, []
	behind = {}
	for (small, large), lap in laps.items():
		behind.setdefault(small, []).append((large, lap))
	for small in sorted(behind, key=lambda f: (rank[f[0]], f[1])):
		p, k = small
		n, q = planes[p][k]
		if held[p]:
			short.append((p, "still"))
			continue
		against = behind[small]
		out = not any(True in kinds for _, (_, kinds) in against)   # of another paint than all it lies on
		sign = 1 if out else -1
		far = max(sign * level.get(large, 0.0) + min(MOST, max(LEAST, 1.25 * needed(breadth(points, n)))) for large, (points, _) in against)
		far = max(far, LEAST)
		some = mine[p]
		depth = (places[some] - q) @ n
		thick = -depth.min()
		if not out and far > PRESSED * thick:   # too thin to press: all of it goes
			move = some
		else:
			move = some[depth > -PLANE]
		level[small] = sign * far
		moves[move] += n * sign * far
	return moves, short
