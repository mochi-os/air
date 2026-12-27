# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Corners put on the edges they lie on. Where a triangle's corner lies part way along a neighbour's edge, the
# two sides of the seam are drawn between different corners, a hair apart once placed on the screen, and what is
# behind shows through as a row of single dark points. Each such edge is given the corner: its triangle is cut
# from there to the corner across, or the sliver between them filled, and nothing it looks like changes. Plain numpy.
import itertools

import numpy as np

SLACK = 3e-4   # metres off the edge a corner may lie and still be on it, and between two corners that are one: parts meant to stand apart do so by half a millimetre at least
ROUNDING = 1e-5   # metres: what the file's own numbers are rounded by, 140 m from the middle. A triangle thinner than this is none
BLOCK = 2.0    # metres: the corners are looked up by blocks of this size


def meets(places, group, slack=SLACK):
	# The corners part way along each side of the triangles (T, 3, 3): {(triangle, side): [(share of the way along, place)]}.
	# Only triangles of one group, which move together, meet
	out = {}
	for one in np.unique(group):
		mine = np.flatnonzero(np.asarray(group) == one)
		points, index = np.unique(places[mine].reshape(-1, 3), axis=0, return_inverse=True)
		index = index.reshape(-1, 3)
		start, end = index.reshape(-1), index[:, [1, 2, 0]].reshape(-1)
		edges, edge = np.unique(np.stack([np.minimum(start, end), np.maximum(start, end)], 1), axis=0, return_inverse=True)
		edge = edge.reshape(-1)
		on = _along(points, edges, slack)
		for side in np.flatnonzero(np.isin(edge, list(on))):
			t, k = divmod(int(side), 3)
			found = [(s, i) for s, i in on[edge[side]] if i not in index[t]]
			if start[side] != edges[edge[side], 0]:
				found = [(1 - s, i) for s, i in reversed(found)]
			if found:
				out[int(mine[t]), k] = [(s, points[i]) for s, i in found]
	return out


def _along(points, edges, slack):
	blocks = {}
	for i, block in enumerate(map(tuple, np.floor(points / BLOCK).astype(int))):
		blocks.setdefault(block, []).append(i)
	blocks = {k: np.array(v) for k, v in blocks.items()}
	from_, way = points[edges[:, 0]], points[edges[:, 1]] - points[edges[:, 0]]
	length, out = np.linalg.norm(way, axis=1), {}
	for e in np.flatnonzero(length > 4 * slack):
		line = from_[e] + np.linspace(0, 1, 2 * int(length[e] // BLOCK) + 3)[:, None] * way[e]
		near = {tuple(b) for off in (-slack, slack) for b in np.floor((line + off) / BLOCK).astype(int)}
		if len(near) > 1:
			near = {(x + i, y + j, z + k) for x, y, z in near for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)}
		some = np.concatenate([blocks[b] for b in near if b in blocks])
		reach = points[some] - from_[e]
		share = reach @ way[e] / length[e] ** 2
		on = (share * length[e] > slack) & ((1 - share) * length[e] > slack)
		on[on] = np.linalg.norm(reach[on] - share[on, None] * way[e], axis=1) < slack
		if on.any():
			order = np.argsort(share[on], kind="stable")
			out[e] = list(zip(share[on][order].tolist(), some[on][order].tolist()))
	return out


def joined(places, group, slack=SLACK):
	# The triangles with corners nearer than the slack made one: each moved onto the first, in the order of their places, that it is so near to
	places = places.copy()
	for one in np.unique(group):
		mine = np.flatnonzero(np.asarray(group) == one)
		points, index = np.unique(places[mine].reshape(-1, 3), axis=0, return_inverse=True)
		blocks, onto = {}, np.arange(len(points))
		for i, (point, block) in enumerate(zip(points, np.floor(points / slack).astype(np.int64).tolist())):
			about = (j for x, y, z in itertools.product((-1, 0, 1), repeat=3) for j in blocks.get((block[0] + x, block[1] + y, block[2] + z), ()))
			near = min((j for j in about if np.linalg.norm(points[j] - point) < slack), default=None)
			if near is None:
				blocks.setdefault(tuple(block), []).append(i)
			else:
				onto[i] = near
		places[mine] = points[onto[index.reshape(-1)]].reshape(-1, 3, 3)
	return places


def gaps(places, group, slack=SLACK, shared=True):
	# Of the sides that meet a corner, those something can show through: no neighbour runs the whole side the other way, or one that ends at
	# the corner runs along it so and no other has that edge. Between two that share both corners nothing can, however thin either is.
	# Without `shared`, only the sides no neighbour runs
	facing = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	facing /= np.maximum(np.linalg.norm(facing, axis=1), 1e-300)[:, None]
	group, runs, out = np.unique(group, return_inverse=True)[1].tolist(), {}, {}   # by number, whatever the parts are named by
	name = lambda one, a, b: (one, a.tobytes(), b.tobytes())
	meeting = meets(places, group, slack)
	corners = {(group[t], place.tobytes()) for t, found in ((t, found) for (t, _), found in meeting.items()) for _, place in found}
	near = {(group[t], places[t, k].tobytes()) for t, _ in meeting for k in range(3)} | corners
	for t in range(len(places)):
		for k in range(3):
			a, b = places[t, k], places[t, (k + 1) % 3]
			if (group[t], a.tobytes()) in near or (group[t], b.tobytes()) in near:
				runs.setdefault(name(group[t], a, b), []).append(t)
	loose = lambda t, a, b: not any(facing[t] @ facing[i] > -0.99 for i in runs.get(name(group[t], b, a), ()))   # a sheet's other face is no neighbour
	ends = {}
	for (one, a, b), some in runs.items():
		a, b = np.frombuffer(a), np.frombuffer(b)
		if any(loose(t, a, b) for t in some):
			ends.setdefault((one, a.tobytes()), []).append((b, b - a))
			ends.setdefault((one, b.tobytes()), []).append((a, b - a))
	for (t, side), found in meeting.items():
		a, b = places[t, side], places[t, (side + 1) % 3]
		long = np.linalg.norm(b - a)
		way = (b - a) / long
		along = lambda place: np.linalg.norm(place - a - (place - a) @ way * way) < slack and -slack < (place - a) @ way < long + slack
		found = [(share, place) for share, place in found if loose(t, a, b) or shared and any(run @ way < 0 and along(end) for end, run in ends.get((group[t], place.tobytes()), ()))]
		if found:
			out[t, side] = found
	return out


def sealed(places, group, carried=(), slack=SLACK, passes=6):
	# The triangles with every open side cut at the corners it meets: their places, each of `carried` ((T, 3, n), what a triangle spreads
	# evenly over itself, such as normals) cut the same way, and the triangle each came from. Again while a cut's own side meets a corner;
	# then what no cut could close is filled
	source, group = np.arange(len(places)), np.asarray(group)
	for shared in (False, True):   # a side with its neighbour only once no other takes the corner
		for _ in range(passes):
			places, carried, kept, cut = _sealed(places, group[source], carried, slack, shared)
			source = source[kept]
			if not cut:
				break
	places, carried, kept = _filled(places, group[source], carried, slack)
	return places, carried, source[kept]


def _filled(places, group, carried, slack):
	# Beside a corner less than a millimetre from the side's own, a cut can turn a piece over: the sliver between the side and the corners
	# out from it is given a triangle of its own, in the colours of the side
	made = []
	widths = np.cumsum([3] + [c.shape[2] for c in carried])
	for (t, side), found in sorted(gaps(places, group, slack).items()):
		whole = np.concatenate([places[t], *(c[t] for c in carried)], axis=1)
		facing = np.cross(places[t, 1] - places[t, 0], places[t, 2] - places[t, 0])
		one, two = whole[side], whole[(side + 1) % 3]
		corners = [np.concatenate([place, (one * (1 - share) + two * share)[3:]]) for share, place in found]
		todo = [(one, corners, two)]
		while todo:
			a, between, b = todo.pop()
			out = [np.cross(p[:3] - a[:3], b[:3] - a[:3]) @ facing for p in between]   # the farthest out first, so that none lies beyond the edge left
			if out and max(out) > 0:
				k = int(np.argmax(out))
				made.append((t, np.stack([a, between[k], b])))
				todo += [(a, between[:k], between[k]), (between[k], between[k + 1:], b)]
	kept = np.concatenate([np.arange(len(places)), np.array([t for t, _ in made], int)])
	new = np.array([p for _, p in made]).reshape(-1, 3, widths[-1])
	return np.concatenate([places, new[:, :, :3]]), [np.concatenate([c, new[:, :, a:b]]) for c, a, b in zip(carried, widths, widths[1:])], kept


def _sealed(places, group, carried, slack, shared):
	# One of no width is left out, and the neighbour along its long side takes its corner
	places = joined(places, group, slack)
	long = np.linalg.norm(places - np.roll(places, 1, axis=1), axis=2).max(1)
	facing = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	stands = np.linalg.norm(facing, axis=1) > ROUNDING * long
	meeting, cut = {}, []
	for (t, side), found in gaps(np.where(stands[:, None, None], places, places[:, :1]), group, slack, shared).items():
		meeting.setdefault(t, {})[side] = found
	widths = np.cumsum([3] + [c.shape[2] for c in carried])
	for t in sorted(meeting):
		whole = np.concatenate([places[t], *(c[t] for c in carried)], axis=1)
		off = lambda side, share, place: np.linalg.norm(places[t, side] * (1 - share) + places[t, (side + 1) % 3] * share - place)
		near = {}   # each corner with the side it is nearest: at a thin end it can lie along two
		for side, found in meeting[t].items():
			for share, place in found:
				near[tuple(place)] = min(near.get(tuple(place), (np.inf, 3)), (off(side, share, place), side))
		for most in (slack, slack / 30):   # moved onto its neighbour's corner, a piece of a thin one could turn over: then only what lies on its sides but for rounding
			pieces = _pieces(whole, {side: [(share, place) for share, place in found if near[tuple(place)][1] == side and near[tuple(place)][0] < most] for side, found in meeting[t].items()})
			if all(np.cross(p[1, :3] - p[0, :3], p[2, :3] - p[0, :3]) @ facing[t] > 0 for p in pieces):
				cut += [(t, p) for p in pieces if len(pieces) > 1]
				break
	source = np.array([t for t, _ in cut], int)
	keep = np.setdiff1d(np.flatnonzero(stands), source)
	made = np.array([p for _, p in cut]).reshape(-1, 3, widths[-1])
	return (np.concatenate([places[keep], made[:, :, :3]]), [np.concatenate([c[keep], made[:, :, a:b]]) for c, a, b in zip(carried, widths, widths[1:])],
		np.concatenate([keep, source]), len(cut))


def _pieces(whole, sides):
	# One triangle cut at the corners along its sides, each time at a side's middle one to the corner across, so that no piece is needlessly thin
	todo, done = [(whole, sides)], []
	while todo:
		corners, sides = todo.pop()
		k = next((k for k in range(3) if sides.get(k)), None)
		if k is None:
			done.append(corners)
			continue
		found = sides[k]
		middle = len(found) // 2
		share, place = found[middle]
		one, two, across = corners[k], corners[(k + 1) % 3], corners[(k + 2) % 3]
		new = one * (1 - share) + two * share
		new[:3] = place
		todo.append((np.stack([one, new, across]), {0: [(s / share, p) for s, p in found[:middle]], 2: sides.get((k + 2) % 3)}))
		todo.append((np.stack([new, two, across]), {0: [((s - share) / (1 - share), p) for s, p in found[middle + 1:]], 1: sides.get((k + 1) % 3)}))
	return done
