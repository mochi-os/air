# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How far each texel of a sheet lies from the nearest corner that stands out, where paint chips and hands rub, and a height
# laid on a sheet as a normal map. The A-10C's (../../a10/cockpit/worn.py). numpy only.
import numpy as np

SHARP = 28.0      # degrees two faces turn apart at a corner that wears
STEPS = 14        # texels from a corner the paint is told of


def corners(part, laid):
	# The corners of a part that stand out, each as its two ends on the sheet, in texels: laid is {face: (N, 2)}
	points = np.round(np.asarray(part.vertices, float) / 2e-5).astype(np.int64)
	_, same = np.unique(points, axis=0, return_inverse=True)
	same, where = same.reshape(-1), np.asarray(part.vertices, float)
	ends, face, spot, middles, normals = [], [], [], np.zeros((len(part.faces), 3)), np.zeros((len(part.faces), 3))
	for number, f in enumerate(part.faces):
		v = where[f]
		middles[number] = v.mean(0)
		normals[number] = np.cross(v - v[0], np.roll(v, -1, 0) - v[0]).sum(0)
		for k in range(len(f)):
			ends.append((same[f[k]], same[f[(k + 1) % len(f)]]))
			face.append(number)
			spot.append(k)
	normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-15)
	ends, face, spot = np.sort(np.array(ends), 1), np.array(face), np.array(spot)
	order = np.lexsort((ends[:, 1], ends[:, 0]))
	ends, face, spot = ends[order], face[order], spot[order]
	first = np.flatnonzero(np.r_[True, (ends[1:] != ends[:-1]).any(1)])
	pair = first[np.diff(np.r_[first, len(ends)]) == 2]      # an edge two faces share
	a, b = face[pair], face[pair + 1]
	turned = (normals[a] * normals[b]).sum(1) < np.cos(np.radians(SHARP))
	apart = middles[b] - middles[a]
	out_ = (apart * normals[a]).sum(1) < -1e-3 * np.linalg.norm(apart, axis=1)      # not two faces lying in one plane
	keep = pair[turned & out_]
	rows = []
	for k in np.r_[keep, keep + 1]:
		uv = laid.get(int(face[k]))
		if uv is not None and not part.copies[face[k]]:
			rows.append((uv[spot[k]] - 0.5, uv[(spot[k] + 1) % len(uv)] - 0.5))
	return np.array(rows, np.float32).reshape(-1, 2, 2)


def scales(parts, laid, islands):
	# Each island's texel, millimetres, by its faces' own outlines: a sheet gives some surfaces fewer than others
	real, drawn, index = np.zeros(len(islands)), np.zeros(len(islands)), {n: i for i, n in enumerate(islands)}
	for name, faces in laid.items():
		part, where = parts[name], np.asarray(parts[name].vertices, float)
		for number, uv in faces.items():
			if not part.copies[number]:
				v, k = where[part.faces[number]], index[part.islands[number]]
				real[k] += np.linalg.norm(np.roll(v, -1, 0) - v, axis=1).sum() * 1000
				drawn[k] += np.linalg.norm(np.roll(uv, -1, 0) - uv, axis=1).sum()
	return np.where(drawn > 0, real / np.maximum(drawn, 1e-9), 1.0).astype(np.float32)


def distance(parts, laid, island):
	# How many texels each lies from such a corner of its own island, those past STEPS as far as that
	size = island.shape[0]
	rows = np.concatenate([corners(parts[name], faces) for name, faces in laid.items()])
	near = np.full((size, size), -1, np.int32)
	count = np.maximum(np.ceil(np.linalg.norm(rows[:, 1] - rows[:, 0], axis=1) * 2), 1).astype(int) + 1
	which = np.repeat(np.arange(len(rows)), count)
	along = (np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)) / np.repeat(count - 1, count)
	seeds = (rows[which, 0] + (rows[which, 1] - rows[which, 0]) * along[:, None]).astype(np.float32)
	x, y = np.clip(np.round(seeds).astype(int), 0, size - 1).T
	near[y, x] = np.arange(len(seeds))
	near[island < 0] = -1
	r, c = np.mgrid[0:size, 0:size].astype(np.float32)
	far = np.full((size, size), np.float32(STEPS * STEPS))
	on = near >= 0
	far[on] = (seeds[near[on], 0] - c[on]) ** 2 + (seeds[near[on], 1] - r[on]) ** 2
	ways = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)]
	for _ in range(STEPS):
		before = near.copy()
		for dy, dx in ways:
			to = (slice(max(dy, 0), size + min(dy, 0)), slice(max(dx, 0), size + min(dx, 0)))
			of = (slice(max(-dy, 0), size + min(-dy, 0)), slice(max(-dx, 0), size + min(-dx, 0)))
			hop = np.flatnonzero((before[of] >= 0) & (island[to] == island[of]) & (island[to] >= 0))
			seed = before[of].reshape(-1)[hop]
			d = (seeds[seed, 0] - c[to].reshape(-1)[hop]) ** 2 + (seeds[seed, 1] - r[to].reshape(-1)[hop]) ** 2
			closer = d < far[to].reshape(-1)[hop]
			wide = near[to].shape[1]
			j, i = np.divmod(hop[closer], wide)
			near[to][j, i], far[to][j, i] = seed[closer], d[closer]
	return np.sqrt(far)


def relief(height, covered):
	# A height (in texels, rows up from the bottom) as a normal map, green up the picture. Where a neighbour is bare the sheet lies flat
	size = height.shape[0]
	out = np.empty((size, size, 3), np.uint8)
	for start in range(0, size, 512):      # in bands, a row over each side
		rows = np.arange(start - 1, min(start + 512, size) + 1) % size
		h, on = height[rows], covered[rows]
		n = np.ones((len(rows), size, 3), np.float32)
		for axis in (0, 1):
			both = np.roll(on, 1, axis) & np.roll(on, -1, axis) & on
			n[..., 1 - axis] = np.where(both, (np.roll(h, 1, axis) - np.roll(h, -1, axis)) / 2, 0)
		n = n[1:-1] / np.linalg.norm(n[1:-1], axis=2)[..., None]
		out[start : start + len(n)] = n * 127.5 + 128
	return out
