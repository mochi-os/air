# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Finds what hangs on nothing: every separate piece of a model has to touch another that is itself held up, all the way
# back to the body. Triangles in, working frame, millimetres.
import numpy as np


def pieces(tris):
	# Which separate piece each triangle belongs to: those that share a corner's place, to a hundredth of a millimetre
	_, corner = np.unique(np.round(tris.reshape(-1, 3), 2), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	least = np.arange(corner.max() + 1)
	while True:     # each corner takes the lowest label its faces hold until none changes
		low = least[corner].min(1)
		new = least.copy()
		for k in range(3):
			np.minimum.at(new, corner[:, k], low)
		new = new[new]
		if (new == least).all():
			return np.unique(least[corner[:, 0]], return_inverse=True)[1]
		least = new


def point(p, a, b, c):
	# Each place's distance to its own triangle
	ab, ac, ap = b - a, c - a, p - a
	n = np.cross(ab, ac)
	size = np.maximum((n * n).sum(1), 1e-12)
	v = (np.cross(ap, ac) * n).sum(1) / size
	w = (np.cross(ab, ap) * n).sum(1) / size
	flat = np.abs((ap * n).sum(1)) / np.sqrt(size)
	out = np.where((v >= 0) & (w >= 0) & (v + w <= 1) & (size > 1e-9), flat, np.inf)
	for s, e in ((a, b), (b, c), (c, a)):
		r = e - s
		t = np.clip(((p - s) * r).sum(1) / np.maximum((r * r).sum(1), 1e-12), 0, 1)
		out = np.minimum(out, np.linalg.norm(p - s - t[:, None] * r, axis=1))
	return out


def edges(p, q, a, b):
	# Each edge's distance to its own other edge
	d, e, r = q - p, b - a, p - a
	dd, ee, de = (d * d).sum(1), (e * e).sum(1), (d * e).sum(1)
	dr, er = (d * r).sum(1), (e * r).sum(1)
	even = np.maximum(dd * ee - de * de, 1e-12)
	s = np.clip((de * er - dr * ee) / even, 0, 1)
	t = np.clip((de * s + er) / np.maximum(ee, 1e-12), 0, 1)
	s = np.clip((de * t - dr) / np.maximum(dd, 1e-12), 0, 1)
	return np.linalg.norm(p + s[:, None] * d - a - t[:, None] * e, axis=1)


def pierces(p, q, a, b, c):
	# Whether each edge goes through its own triangle
	n = np.cross(b - a, c - a)
	high, low = ((p - a) * n).sum(1), ((q - a) * n).sum(1)
	t = high / np.where(high == low, 1, high - low)
	at = p + t[:, None] * (q - p)
	inside = np.ones(len(p), bool)
	for u, v in ((a, b), (b, c), (c, a)):
		inside &= (np.cross(v - u, at - u) * n).sum(1) >= 0
	return (high * low < 0) & inside


def gap(one, other, limit):
	# How near two bodies of triangles come to each other, or infinity where that is over the limit
	best = np.inf
	low, high = other.min(1) - limit, other.max(1) + limit
	first, last = one.min(1), one.max(1)
	for k in range(0, len(one), 256):
		i, j = np.nonzero(((first[k : k + 256, None] <= high) & (last[k : k + 256, None] >= low)).all(2))
		for m in range(0, len(i), 200000):
			t, o = one[i[m : m + 200000] + k], other[j[m : m + 200000]]
			for u in range(3):
				v = (u + 1) % 3
				best = min(best, point(t[:, u], *o.transpose(1, 0, 2)).min(), point(o[:, u], *t.transpose(1, 0, 2)).min())
				if pierces(t[:, u], t[:, v], *o.transpose(1, 0, 2)).any() or pierces(o[:, u], o[:, v], *t.transpose(1, 0, 2)).any():
					return 0.0
				for w in range(3):
					best = min(best, edges(t[:, u], t[:, v], o[:, w], o[:, (w + 1) % 3]).min())
			if best <= 0.01:
				return best
	return best if best <= limit else np.inf


def loose(tris, piece, limit, reach=60.0):
	# The pieces nothing holds up: [(gap to what does, the pieces that hang together)], widest gap first
	order = np.argsort(piece, kind="stable")
	tris, start = tris[order], np.searchsorted(piece[order], np.arange(piece.max() + 2))
	each = [tris[a:b] for a, b in zip(start, start[1:])]
	first, last = tris.min(1), tris.max(1)
	low, high = np.minimum.reduceat(first, start[:-1]), np.maximum.reduceat(last, start[:-1])
	group = np.arange(len(each))

	def head(k):
		while group[k] != k:
			group[k] = group[group[k]]
			k = group[k]
		return k

	def near(k, far):
		found = np.flatnonzero(((low <= high[k] + far) & (high >= low[k] - far)).all(1))
		return found[found != k]

	def facing(k, h, far):     # the faces of one that lie within reach of the other's box
		a, b = start[h], start[h + 1]
		kept = np.arange(a, b)
		for q in range(3):
			kept = kept[(first[kept, q] <= high[k, q] + far) & (last[kept, q] >= low[k, q] - far)]
		return tris[kept]

	size = np.array([len(t) for t in each])
	for k in np.argsort(size):
		for h in sorted(near(k, limit), key=lambda h: -size[h]):
			if head(k) != head(h):
				t, o = facing(h, k, limit), facing(k, h, limit)
				if len(t) and len(o) and gap(t, o, limit) <= limit:
					group[head(k)] = head(h)
	heads = np.array([head(k) for k in range(len(each))])
	names, count = np.unique(heads, return_inverse=True)
	total = np.bincount(count, weights=size)
	out = []
	for k in np.flatnonzero(names != names[total.argmax()]):
		own = np.flatnonzero(count == k)
		best = np.inf
		for a in own:
			for h in near(a, reach):
				if count[h] != k:
					t, o = facing(h, a, reach), facing(a, h, reach)
					if len(t) and len(o) and len(t) * len(o) < 4e7:
						best = min(best, gap(t, o, min(reach, best)))
		out.append((float(best), own))
	return sorted(out, key=lambda r: -r[0]), each
