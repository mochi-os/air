# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Plates drawn in behind the faces they end on. Where a plate's side lies exactly on another's face (a deck against
# the outer skin of a wall), the two are as near as each other along it, and pixels of the plate behind win through
# the face as a dotted line. Each such side is drawn in a little behind the face, which hides it. Plain numpy.
import numpy as np

DEPTH = 2e-3    # metres a side is drawn in
ON = 1e-4       # metres off a face's plane a side may lie and still be on it
INSIDE = 2e-3   # metres from the face's own edges: nearer, the side runs along the seam, where both end
LEAST = 0.03    # metres: a shorter side shows as a point at most
FACE = 4e-3     # square metres: a smaller face holds no such side
BLOCK = 0.4     # metres: sides are looked up by blocks of this size
PAIRS = 4_000_000   # looked at together


def _normals(places):
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(way, axis=1)
	return way / np.maximum(size, 1e-300)[:, None], size / 2


def _spread(counts):
	# For counts [2, 3]: which each is of, and how far along it, [0 0 1 1 1] and [0 1 0 1 2]
	which = np.repeat(np.arange(len(counts)), counts)
	return which, np.arange(len(which)) - np.repeat(np.cumsum(counts) - counts, counts)


def ends(places):
	# The sides that end on a face, away from its edges, their triangle behind it: (face, triangle, side) each
	places = np.asarray(places, float)
	normal, area = _normals(places)
	after = np.roll(places, -1, 1)
	triangle, side = np.nonzero((np.linalg.norm(after - places, axis=2) > LEAST) & (area > 1e-9)[:, None])
	start, end, across = places[triangle, side], after[triangle, side], places[triangle, (side + 2) % 3]
	middle = (start + end) / 2
	low = np.floor(places.min((0, 1)) / BLOCK).astype(np.int64) - 1
	wide = np.floor(places.max((0, 1)) / BLOCK).astype(np.int64) - low + 2
	number = lambda block: ((block[..., 0] - low[0]) * wide[1] + block[..., 1] - low[1]) * wide[2] + block[..., 2] - low[2]
	block = number(np.floor(middle / BLOCK).astype(np.int64))
	order = np.argsort(block, kind="stable")
	block = block[order]
	faces = np.flatnonzero(area > FACE)
	first = np.floor((places[faces].min(1) - ON) / BLOCK).astype(np.int64)
	span = np.floor((places[faces].max(1) + ON) / BLOCK).astype(np.int64) - first + 1
	which, along = _spread(span.prod(1))
	cell = first[which] + np.stack([along // (span[which, 1] * span[which, 2]), along // span[which, 2] % span[which, 1], along % span[which, 2]], 1)
	# only the blocks the face itself passes through
	face = faces[which]
	near = np.abs((((cell + 0.5) * BLOCK - places[face, 0]) * normal[face]).sum(1)) <= BLOCK / 2 * np.abs(normal[face]).sum(1) + ON
	face, cell = face[near], number(cell[near])
	from_ = np.searchsorted(block, cell, "left")
	count = np.searchsorted(block, cell, "right") - from_
	face, from_, count = face[count > 0], from_[count > 0], count[count > 0]
	found, total = [], np.cumsum(count)
	cuts = np.searchsorted(total, np.arange(0, total[-1] + PAIRS, PAIRS)) if len(total) else []
	for a, b in zip([0, *cuts], [*cuts, len(count)]):
		if a == b:
			continue
		which, along = _spread(count[a:b])
		f, s = face[a:b][which], order[from_[a:b][which] + along]
		off = lambda at: ((at - places[f, 0]) * normal[f]).sum(1)
		for keep in (lambda: np.abs(off(middle[s])) < ON, lambda: np.abs(off(start[s])) < ON, lambda: np.abs(off(end[s])) < ON, lambda: off(across[s]) < -1e-3):
			k = keep()
			f, s = f[k], s[k]
		inside = np.full(len(f), np.inf)
		for j in range(3):
			inward = np.cross(normal[f], after[f, j] - places[f, j])
			inward /= np.maximum(np.linalg.norm(inward, axis=1), 1e-300)[:, None]
			inside = np.minimum(inside, ((middle[s] - places[f, j]) * inward).sum(1))
		f, s = f[inside > INSIDE], s[inside > INSIDE]
		found.append(np.stack([f, triangle[s], side[s]], 1))
	found = np.concatenate(found) if found else np.zeros((0, 3), int)
	return found[np.lexsort(found.T[::-1])]


def tucked(places, group, passes=3):
	# The triangles with those sides drawn in. A corner moves for every triangle of its group that has it, so no seam opens; one that a face
	# lying in the same plane has too is on the skin and stays, and so does one whose move would turn a triangle over
	places, group = np.array(places, float), np.unique(group, return_inverse=True)[1]
	for _ in range(passes):
		found = ends(places)
		if not len(found):
			break
		normal, _ = _normals(places)
		name = lambda t, k: (int(group[t]), places[t, k].tobytes())
		wanted = {}
		for f, t, k in found.tolist():
			for j in (k, (k + 1) % 3):
				ways = wanted.setdefault(name(t, j), [])
				if not any(normal[f] @ normal[g] > 0.9999 for g in ways):
					ways.append(f)
		at = {place for _, place in wanted}
		having, skin = {}, {}
		for t in range(len(places)):
			for k in range(3):
				place = places[t, k].tobytes()
				if place in at:
					skin.setdefault(place, []).append(t)
					having.setdefault((int(group[t]), place), []).append((t, k))
		moved = 0
		for key, ways in wanted.items():
			ways = [f for f in ways if not any(normal[t] @ normal[f] > 0.9999 for t in skin[key[1]] if group[t] == group[f])]
			if not ways:
				continue
			some = np.array(having[key])
			before = places[some[:, 0]]
			after = before.copy()
			after[np.arange(len(some)), some[:, 1]] -= DEPTH * normal[ways].sum(0)
			a, b = (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) for p in (before, after))
			if ((a * b).sum(1) <= 0.5 * (a * a).sum(1)).any():
				continue
			places[some[:, 0], some[:, 1]] = after[np.arange(len(some)), some[:, 1]]
			moved += 1
		if not moved:
			break
	return places
