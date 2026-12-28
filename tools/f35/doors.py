# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Openings cut in the F-35's skin along outlines (facts.json `doors`), and the doors made of what was cut out: triangles
# (n, 3, 3) facing out, in the measuring frame. An outline is seen square from below or above. numpy only.
import numpy as np


def corners(t):
	return np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)


def real(t):
	return t[corners(t) > 1e-7]


def parted(t, f):
	# Triangles cut along where a field given at their corners is nothing: what lies above it, what lies below
	f = np.where(np.abs(f) < 1e-7, 0, f)
	above, below = (f >= 0).all(1), (f <= 0).all(1)
	over, under = [t[above]], [t[below & ~above]]
	rows = np.nonzero(~above & ~below)[0]
	if len(rows):
		g, p = f[rows], t[rows]
		odd = np.where((g > 0).sum(1) == 1, np.argmax(g > 0, 1), np.argmax(g < 0, 1))
		turn = (odd[:, None] + np.arange(3)) % 3
		n = np.arange(len(rows))[:, None]
		p, v = p[n, turn], g[n, turn]
		cut = lambda k: p[:, 0] + (p[:, k] - p[:, 0]) * (v[:, 0] / (v[:, 0] - v[:, k]))[:, None]
		one, two = cut(1), cut(2)
		tip, rest = np.stack([p[:, 0], one, two], 1), [np.stack([one, p[:, 1], p[:, 2]], 1), np.stack([one, p[:, 2], two], 1)]
		up = v[:, 0] > 0
		over += [tip[up]] + [r[~up] for r in rest]
		under += [tip[~up]] + [r[up] for r in rest]
	return real(np.concatenate(over)), real(np.concatenate(under))


def within(q, outline):
	# Whether places (n, 2) lie in a polygon
	a, b = outline, np.roll(outline, -1, 0)
	cross = (a[:, 1] > q[:, 1:2]) != (b[:, 1] > q[:, 1:2])
	at = a[:, 0] + (q[:, 1:2] - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(a[:, 1] == b[:, 1], 1e-12, b[:, 1] - a[:, 1])
	return (cross & (q[:, :1] < at)).sum(1) % 2 == 1


def off(q, outline):
	# How far places (n, 2) are from a polygon's edge
	a, d = outline, np.roll(outline, -1, 0) - outline
	k = np.clip(((q[:, None] - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
	return np.linalg.norm(q[:, None] - a - k[..., None] * d, axis=2).min(1)


def cut(t, outline, above=False, top=np.inf):
	# A skin cut along an outline seen from below, or from above: what is left, and what the outline holds. Faces over `top` are left be
	o = np.asarray(outline, float)
	face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2] * (1 if above else -1) > 0
	face &= t[..., 2].max(1) < top
	low, high = t[..., :2].min(1), t[..., :2].max(1)
	near = face & (low < o.max(0)).all(1) & (high > o.min(0)).all(1)
	some, rest = t[near], t[~near]
	for c in o:        # each corner made a vertex, so that no edge along the outline runs past it
		p = some[..., :2]
		d1, d2, d = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0], c - p[:, 0]
		whole = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
		whole = np.where(np.abs(whole) < 1e-12, np.inf, whole)
		u, v = (d[:, 0] * d2[:, 1] - d[:, 1] * d2[:, 0]) / whole, (d1[:, 0] * d[:, 1] - d1[:, 1] * d[:, 0]) / whole
		hit = (u > -1e-9) & (v > -1e-9) & (u + v < 1 + 1e-9) & np.isfinite(whole)
		if hit.any():
			h = some[hit]
			m = h[:, 0] + (h[:, 1] - h[:, 0]) * u[hit, None] + (h[:, 2] - h[:, 0]) * v[hit, None]
			some = np.concatenate([some[~hit], *(real(np.stack([m, h[:, i], h[:, (i + 1) % 3]], 1)) for i in range(3))])
	for a, b in zip(o, np.roll(o, -1, 0)):
		u = (b - a) / np.hypot(*(b - a))
		n = np.array([-u[1], u[0]])
		v = (some[..., :2] - a) @ n
		w = (some[..., :2] - a) @ u
		over = (v.min(1) < -1e-7) & (v.max(1) > 1e-7)
		# where the edge's line enters and leaves each triangle, against the edge's own ends
		first, last = np.full(len(some), np.inf), np.full(len(some), -np.inf)
		for i in range(3):
			j = (i + 1) % 3
			m = (v[:, i] > 0) != (v[:, j] > 0)
			k = v[:, i] / np.where(m, v[:, i] - v[:, j], 1)
			at = np.where(m, w[:, i] + (w[:, j] - w[:, i]) * k, np.nan)
			first, last = np.fmin(first, at), np.fmax(last, at)
		over &= (last > 1e-6) & (first < np.hypot(*(b - a)) - 1e-6)
		if over.any():
			some = np.concatenate([some[~over], *parted(some[over], v[over])])
	inside = within(some[..., :2].mean(1), o)
	return np.concatenate([rest, some[~inside]]), some[inside]


def normals(t):
	# The smooth way out at each corner of a skin: (n, 3, 3)
	_, index = np.unique(np.round(t.reshape(-1, 3), 4), axis=0, return_inverse=True)
	index = index.reshape(-1)
	face = np.repeat(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), 3, 0)
	total = np.stack([np.bincount(index, face[:, k]) for k in range(3)], 1)
	total /= np.maximum(np.linalg.norm(total, axis=1), 1e-12)[:, None]
	return total[index].reshape(-1, 3, 3)


def beside(t, o, reach):
	# Which triangles come near an outline's box
	return ((t[..., :2].min(1) < o.max(0) + reach) & (t[..., :2].max(1) > o.min(0) - reach)).all(1)


def rim(t, outline, slack=2e-4):
	# The edges of a cut piece that lie on its outline, in the order its faces run round them: rows of (triangle, corner)
	o = np.asarray(outline, float)
	some = np.nonzero(beside(t, o, 0.01))[0]
	t = t[some]
	p = t[..., :2]
	on = off(p.reshape(-1, 2), o).reshape(-1, 3) < slack
	mid = off(((p + np.roll(p, -1, 1)) / 2).reshape(-1, 2), o).reshape(-1, 3) < slack
	long = np.linalg.norm(t - np.roll(t, -1, 1), axis=2) > 1e-6
	at = np.argwhere(on & np.roll(on, -1, 1) & mid & long)
	return np.stack([some[at[:, 0]], at[:, 1]], 1)


def strip(a, b, c, d):
	# Faces between two runs of edges: from a-b to d-c
	return real(np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]))


def shrunk(outline, gap):
	# An outline drawn in by a gap, its corners mitred
	o = np.asarray(outline, float)
	if (o[:, 0] * np.roll(o[:, 1], -1) - o[:, 1] * np.roll(o[:, 0], -1)).sum() < 0:
		return shrunk(o[::-1], gap)[::-1]
	d = np.roll(o, -1, 0) - o
	d /= np.linalg.norm(d, axis=1)[:, None]
	n = np.stack([-d[:, 1], d[:, 0]], 1)
	m = n + np.roll(n, 1, 0)
	return o + m * (gap / np.maximum((m * n).sum(1), 0.3))[:, None]


def door(piece, outline, thick=1.2, lip=0.2, draw=0.5, way=None):
	# What an outline holds of a skin made a door: its skin, its edges and its inner face, drawn in a little. {finish: triangles}
	# `way`: the one way out its thickness is laid along, for a flat thin plate, not each place's own
	n = normals(piece) if way is None else np.broadcast_to(way, piece.shape)
	at = rim(piece, outline)
	i, j = at[:, 0], at[:, 1]
	k = (j + 1) % 3
	# the inner corners: straight in from the skin, those on the edge a little toward the door's middle as well
	o = np.asarray(outline, float)
	key = np.round(piece.reshape(-1, 3), 4)
	edge = off(piece[..., :2].reshape(-1, 2), o) < 2e-4
	inner = (piece - n * thick).reshape(-1, 3)
	small = shrunk(o, draw)
	if edge.any():
		q = piece[..., :2].reshape(-1, 2)[edge]
		a, d = o, np.roll(o, -1, 0) - o
		share = np.clip(((q[:, None] - a) * d).sum(2) / (d * d).sum(1), 0, 1)
		best = np.linalg.norm(q[:, None] - a - share[..., None] * d, axis=2).argmin(1)
		share = share[np.arange(len(q)), best][:, None]
		inner[edge, :2] += small[best] * (1 - share) + np.roll(small, -1, 0)[best] * share - q
	q = piece[..., :2].reshape(-1, 2)        # what lies near the edge gives way to it, or the inner face would fold over there
	a, d = o, np.roll(o, -1, 0) - o
	some = np.flatnonzero(~edge)
	share = np.clip(((q[some, None] - a) * d).sum(2) / (d * d).sum(1), 0, 1)
	gone = q[some, None] - a - share[..., None] * d
	far = np.linalg.norm(gone, axis=2)
	best = far.argmin(1)
	gone, far = gone[np.arange(len(some)), best], far[np.arange(len(some)), best]
	near = far < 3 * draw
	inner[some[near], :2] += gone[near] / far[near, None] * (draw - far[near] / 3)[:, None]
	inner = inner.reshape(-1, 3, 3)
	p, q = piece[i, j], piece[i, k]
	r, s = inner[i, j], inner[i, k]
	f = lip / thick
	pm, qm = p - n[i, j] * lip, q - n[i, k] * lip
	return {"skin": np.concatenate([piece, strip(q, p, pm, qm)]), "white": np.concatenate([inner[:, ::-1], strip(qm, pm, r, s)])}


def well(left, outline, ceiling, lip=0.2):
	# The walls of an opening from the edge left in the skin straight up to a ceiling(s, y), in the finishes of a well: {finish: triangles}
	left = left[beside(left, np.asarray(outline, float), 4.0)]
	at = rim(left, outline)
	i, j = at[:, 0], at[:, 1]
	k = (j + 1) % 3
	n = normals(left)
	p, q = left[i, j], left[i, k]
	pm, qm = p - n[i, j] * lip, q - n[i, k] * lip
	lift = lambda v: np.stack([v[:, 0], v[:, 1], np.maximum(ceiling(v[:, 0], v[:, 1]), v[:, 2])], 1)
	return {"skin": strip(q, p, pm, qm), "white": strip(qm, pm, lift(pm), lift(qm))}
