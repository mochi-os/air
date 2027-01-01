# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The islands of a build's atlas: how narrow each is, for a build that widens
# those too thin to hold a texel (stretched() in bombs, racks and rockets), and
# those that lie over themselves, laid apart before they are packed. Blender's own
# convex_hull_2d (5.0) leaves a corner out of some right-angled triangles, and
# such an island then measures as a line.
import math


def outline(points):
	# The corners of the points' convex outline in order round it, those on a
	# straight side left out (within what a float leaves of it)
	points = sorted(set((float(x), float(y)) for x, y in points))
	if len(points) < 3:
		return points

	def side(points):
		kept = []
		for p in points:
			while len(kept) > 1 and (kept[-1][0] - kept[-2][0]) * (p[1] - kept[-2][1]) - (kept[-1][1] - kept[-2][1]) * (p[0] - kept[-2][0]) < 1e-12:
				kept.pop()
			kept.append(p)
		return kept[:-1]
	return side(points) + side(points[::-1])


def narrowest(points):
	# (width, direction, start): the points' least width over every direction,
	# the way it runs across them as a unit (x, y), and where along that way
	# they begin
	corners = outline(points)
	best = 0.0, (1.0, 0.0), corners[0][0]
	if len(corners) < 2:
		return best
	found = math.inf
	for a, b in zip(corners, corners[1:] + corners[:1]):
		long = math.hypot(b[0] - a[0], b[1] - a[1])
		way = (a[1] - b[1]) / long, (b[0] - a[0]) / long
		reach = [way[0] * x + way[1] * y for x, y in corners]
		if max(reach) - min(reach) < found:
			found = max(reach) - min(reach)
			best = found, way, min(reach)
	return best


def astray(faces, places, texel):
	# For each face of an island, those a lookup in it would read by mistake:
	# on the sheet they come within a texel or so of it, though on the part the
	# two stand over six apart, as the lips of a hooked rail do, laid over one
	# another. Each face comes as its triangles' corners, `faces` on the sheet
	# and `places` on the part, both in the sheet's measure
	import numpy as np
	owner = np.repeat(np.arange(len(faces)), [len(face) for face in faces])
	flat, solid = (np.array([t for face in some for t in face], float) for some in (faces, places))
	# every triangle sampled twice a texel, along its longest side (a to b) and up to the corner over it (c)
	each, sides = np.arange(len(flat)), np.stack([np.linalg.norm(flat[:, i] - flat[:, i - 2], axis=1) for i in range(3)], 1)
	i = sides.argmax(1)
	a, b, c = i, (i + 1) % 3, (i + 2) % 3
	along, up = flat[each, b] - flat[each, a], flat[each, c] - flat[each, a]
	height = np.abs(along[:, 0] * up[:, 1] - along[:, 1] * up[:, 0]) / np.maximum(sides[each, i], 1e-30)
	long, high = (2 + (2 * size / texel).astype(int) for size in (sides[each, i], height))
	which = np.repeat(each, long * high)
	place = np.arange(len(which)) - np.repeat(np.cumsum(long * high) - long * high, long * high)
	s, r = (place // high[which] / (long[which] - 1))[:, None], (place % high[which] / (high[which] - 1))[:, None]
	a, b, c = a[which], b[which], c[which]
	flat, solid = ((1 - r) * ((1 - s) * q[which, a] + s * q[which, b]) + r * q[which, c] for q in (flat, solid))
	cell, owner = np.floor(flat / texel).astype(np.int64), owner[which]
	cell -= cell.min(0) - 1
	wide = int(cell[:, 0].max()) + 3
	key = cell[:, 1] * wide + cell[:, 0]
	_, one = np.unique(key * len(faces) + owner, return_index=True)   # one sample of each face in each texel, in the texels' order
	key, solid, owner = key[one], solid[one], owner[one]
	found = [set() for _ in faces]
	for step in (0, 1, wide - 1, wide, wide + 1):   # a texel with itself and half of those round it; the rest have it among theirs
		first, last = np.searchsorted(key, key + step), np.searchsorted(key, key + step, side="right")
		one = np.repeat(np.arange(len(key)), last - first)
		two = np.arange(len(one)) - np.repeat(np.cumsum(last - first) - (last - first), last - first) + np.repeat(first, last - first)
		far = (owner[one] != owner[two]) & (((solid[one] - solid[two]) ** 2).sum(1) > (6 * texel) ** 2)
		for a, b in np.unique(np.stack([owner[one[far]], owner[two[far]]], 1), axis=0):
			found[a].add(int(b))
			found[b].add(int(a))
	return found


def folded(faces, places, texel):
	# How many texels of an island two places over six texels apart on the part
	# both cover (their middles), faces and places as astray() takes them. A
	# steep step brings such places near one another too, but covers none twice
	import numpy as np
	flat, solid = (np.array([t for face in some for t in face], float) for some in (faces, places))
	flat = flat / texel - 0.5
	side, up = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
	around = side[:, 0] * up[:, 1] - side[:, 1] * up[:, 0]
	low, high = np.ceil(flat.min(1)).astype(np.int64), np.floor(flat.max(1)).astype(np.int64)
	wide, found = int(high[:, 0].max() - low[:, 0].min()) + 1, []
	for k in np.flatnonzero((np.abs(around) > 1e-9) & (high >= low).all(1)):
		x, y = np.arange(low[k, 0], high[k, 0] + 1)[None], np.arange(low[k, 1], high[k, 1] + 1)[:, None]
		s = ((x - flat[k, 0, 0]) * up[k, 1] - (y - flat[k, 0, 1]) * up[k, 0]) / around[k]
		r = (side[k, 0] * (y - flat[k, 0, 1]) - side[k, 1] * (x - flat[k, 0, 0])) / around[k]
		within = (s >= 0) & (r >= 0) & (s + r <= 1)
		if within.any():
			found.append(((y * wide + x)[within], solid[k, 0] + s[within, None] * (solid[k, 1] - solid[k, 0]) + r[within, None] * (solid[k, 2] - solid[k, 0])))
	if not found:
		return 0
	key, spot = (np.concatenate(some) for some in zip(*found))
	_, first, which, many = np.unique(key, return_index=True, return_inverse=True, return_counts=True)
	again = many[which] > 1
	far = np.linalg.norm(spot[again] - spot[first[which[again]]], axis=1) > 6 * texel
	return len(np.unique(key[again][far]))


def doubled(places, corners, size):
	# The area of a built model's faces that wear paint another place of it wears too, whichever islands they lie on:
	# two cover a texel's middle, though on the model they stand over six texels apart there. places, corners: each
	# face's three corners on the model and on its sheet, size texels a side
	import numpy as np
	places, laid = np.asarray(places, float), np.asarray(corners, float) * size - 0.5
	a, along, up = laid[:, 0], laid[:, 1] - laid[:, 0], laid[:, 2] - laid[:, 0]
	around = along[:, 0] * up[:, 1] - along[:, 1] * up[:, 0]
	area = np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1) / np.maximum(np.abs(around), 1e-12)   # a texel's, on each
	low, high = np.ceil(laid.min(1)).astype(int), np.floor(laid.max(1)).astype(int)
	keys, owners, spots = [], [], []
	for i in np.flatnonzero((np.abs(around) > 1e-9) & (high >= low).all(1)):
		x, y = np.arange(low[i, 0], high[i, 0] + 1) - a[i, 0], np.arange(low[i, 1], high[i, 1] + 1)[:, None] - a[i, 1]
		s, r = (x * up[i, 1] - y * up[i, 0]) / around[i], (along[i, 0] * y - along[i, 1] * x) / around[i]
		down, across = np.nonzero((s > 1e-6) & (r > 1e-6) & (s + r < 1 - 1e-6))
		keys.append((low[i, 1] + down) * size + low[i, 0] + across)
		owners.append(np.full(len(down), i))
		spots.append(places[i, 0] + s[down, across, None] * (places[i, 1] - places[i, 0]) + r[down, across, None] * (places[i, 2] - places[i, 0]))
	if not keys:
		return 0.0
	order = np.argsort(np.concatenate(keys), kind="stable")
	key, owner, spot = (np.concatenate(some)[order] for some in (keys, owners, spots))
	shared, reach = np.zeros(len(key), bool), 6 * np.sqrt(area[owner])
	for step in range(1, int(np.unique(key, return_counts=True)[1].max())):   # each place with every other on its texel
		far = (key[step:] == key[:-step]) & (np.linalg.norm(spot[step:] - spot[:-step], axis=1) > np.maximum(reach[step:], reach[:-step]))
		shared[step:] |= far
		shared[:-step] |= far
	return float(area[owner[shared]].sum())


def unfolded(o, texel):
	# Lays apart the stretches that read one another's paint (astray()) of an
	# island that lies over itself (folded()): a projection looks at a hooked
	# rail's two lips down the one line, and lays one on the other. An island
	# that does not stays as it is. Each flat face goes whole, since half
	# of a long one would end in a point no margin reaches, and keeps to the
	# first stretch beside it that it can share; how many islands it did
	from bpy_extras import mesh_utils
	mesh, layer = o.data, o.data.uv_layers.active.data
	mesh.calc_loop_triangles()
	triangles = {}
	for t in mesh.loop_triangles:
		triangles.setdefault(t.polygon_index, []).append(t)
	count = 0

	def laid(some):      # triangles' corners on the sheet
		return [[tuple(layer[i].uv) for i in t.loops] for t in some]

	def stood(some, scale):      # and on the part, in the sheet's measure
		return [[tuple(mesh.vertices[v].co / scale) for v in t.vertices] for t in some]

	for island in mesh_utils.mesh_linked_uv_islands(mesh):
		some = [t for p in sorted(island) for t in triangles[p]]
		shares = sorted(math.sqrt(t.area / max(abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2, 1e-30)) for t, (a, b, c) in zip(some, laid(some)) if t.area > 1e-12)
		if len(island) < 2 or not shares:
			continue
		scale = shares[len(shares) // 2]
		if not folded([laid(some)], [stood(some, scale)], texel):
			continue
		flats = flat_faces(mesh, sorted(island))
		cut = [[t for p in flat for t in triangles[p]] for flat in flats]
		sheet = [laid(some) for some in cut]
		apart = astray(sheet, [stood(some, scale) for some in cut], texel)
		if not any(apart):
			continue
		corners, beside = {}, [set() for _ in flats]
		for k, flat in enumerate(flats):
			for i in (i for p in flat for i in mesh.polygons[p].loop_indices):
				corners.setdefault((mesh.loops[i].vertex_index, tuple(layer[i].uv)), set()).add(k)
		for some in corners.values():
			for k in some:
				beside[k] |= some
		across = [corner[0] for some in sheet for t in some for corner in t]
		left, stretch = set(range(len(flats))), 0
		while left:
			held, edge = set(), [min(left)]
			while edge:
				k = edge.pop(0)
				if k in left and not apart[k] & held:
					held.add(k)
					left.discard(k)
					edge += sorted(beside[k] & left)
			for i in (i for k in held for p in flats[k] for i in mesh.polygons[p].loop_indices):
				layer[i].uv.x += stretch * (max(across) - min(across) + 2 * texel)
			stretch += 1
		count += 1
	return count


def flat_faces(mesh, some):
	# The mesh's polygons `some` gathered into flat faces: those that share an
	# edge and lie in one plane
	edges, face = {}, {p: p for p in some}
	def first(p):
		while face[p] != p:
			p = face[p]
		return p
	for p in some:
		for key in mesh.polygons[p].edge_keys:
			for q in edges.setdefault(key, []):
				if mesh.polygons[p].normal.dot(mesh.polygons[q].normal) > 0.9999:
					low, high = sorted((first(p), first(q)))
					face[high] = low
			edges[key].append(p)
	whole = {}
	for p in some:
		whole.setdefault(first(p), []).append(p)
	return list(whole.values())
