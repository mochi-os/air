# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the Su-57's triangles out on its sheets, each an image and a material of
# its own: the paint seen from above and the sides, the paint seen from below,
# and the fittings. A piece of surface facing one way is an island, laid flat
# as it is seen from there; paint.py colours each texel by the place it shows,
# so an island may be cut anywhere. numpy alone.
import math

import numpy as np

GAP = 3   # texels kept clear round an island
WAYS = np.array([[0, 0, 1], [0, 0, -1], [0, 1, 0], [0, -1, 0], [1, 0, 0], [-1, 0, 0]], float)   # up, down, starboard, port, aft, fore
SHEETS = {"paint": 4096, "under": 4096, "fittings": 4096}
LAMPS = ("port", "starboard", "tail", "flash")     # the outside lamps' glass, by the names the engine lights it by (engine.ts LENSES)
PLAIN = {"glass", "windscreen", "lens", *LAMPS, "lamp", "chrome", "burner"}   # finishes that wear no sheet


def unit(v):
	return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def neighbours(corners):
	# Pairs of triangles sharing an edge, and the edge's two points
	edge = np.sort(np.concatenate([corners[:, [0, 1]], corners[:, [1, 2]], corners[:, [2, 0]]]), 1)
	of = np.tile(np.arange(len(corners)), 3)
	order = np.lexsort((of, edge[:, 1], edge[:, 0]))
	edge, of = edge[order], of[order]
	same = (edge[1:] == edge[:-1]).all(1)
	return np.stack([of[:-1][same], of[1:][same]], 1), edge[:-1][same]


def joined(count, pairs):
	# Each thing's group, by its lowest member, things in a pair being of one group
	label = np.arange(count)
	while len(pairs):
		low = np.minimum(label[pairs[:, 0]], label[pairs[:, 1]])
		new = label.copy()
		np.minimum.at(new, label[pairs[:, 0]], low)
		np.minimum.at(new, label[pairs[:, 1]], low)
		while (new[new] != new).any():
			new = new[new]
		if (new == label).all():
			break
		label = new
	return label


LONGEST = 3.0   # metres: the longest side of an island


def bounds(flat, number):
	# The least and most of each island's corners: (islands, 2) each
	count = number.max() + 1
	low, high = np.full((count, 2), np.inf), np.full((count, 2), -np.inf)
	np.minimum.at(low, number, flat.min(1))
	np.maximum.at(high, number, flat.max(1))
	return low, high


def tight(flat, number):
	# Each island turned to lie in the least box
	best, angle = np.full(number.max() + 1, np.inf), np.zeros(number.max() + 1)
	for a in np.arange(30) * math.pi / 60:
		c, s = math.cos(a), math.sin(a)
		low, high = bounds(flat @ np.array([[c, s], [-s, c]]), number)
		area = (high - low + 0.02).prod(1)
		less = area < best * 0.999
		best[less], angle[less] = area[less], a
	c, s = np.cos(angle)[number][:, None], np.sin(angle)[number][:, None]
	return np.stack([flat[..., 0] * c - flat[..., 1] * s, flat[..., 0] * s + flat[..., 1] * c], -1)


class Laid:
	# One node's triangles laid flat: `sheet` each takes (-1 for none), its `island`, and its corners there in metres (`flat`)
	# single: every finish that wears a sheet takes the first
	def __init__(self, place, corners, finishes, patch, single=False):
		p = place[corners]
		cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
		self.area = np.linalg.norm(cross, axis=1) / 2
		self.normal = unit(cross)
		painted = np.array([f == "skin" for f in finishes])[patch]
		plain = np.array([f in PLAIN for f in finishes])[patch]
		score = self.normal @ WAYS.T * [1, 1, 1, 1, 0.75, 0.75]
		way = score.argmax(1)
		pairs, edge = neighbours(corners)
		long = np.linalg.norm(place[edge[:, 0]] - place[edge[:, 1]], axis=1)
		kind = np.where(plain, 2, np.where(painted, 0, 1))
		alike = kind[pairs[:, 0]] == kind[pairs[:, 1]]
		pairs, long = pairs[alike], long[alike]
		both = np.concatenate([pairs, pairs[:, ::-1]])
		for _ in range(8):   # a triangle among others facing another way goes with them, where it can be seen from there
			votes = np.zeros((len(corners), 6))
			np.add.at(votes, (both[:, 0], way[both[:, 1]]), np.tile(long, 2))
			votes[score < 0.4] = 0
			best = votes.argmax(1)
			move = (votes[np.arange(len(way)), best] > 0.6 * np.maximum(votes.sum(1), 1e-12)) & (best != way) & (votes.max(1) > 0)
			move[::2] &= _ % 2 == 0   # by turns, so two neighbours do not change places for ever
			if not move.any():
				break
			way = np.where(move, best, way)
		most = np.linalg.norm(p - np.roll(p, -1, 1), axis=2).max(1)   # a flat face's two halves, which meet along the longest edge of both, go together
		a, b = pairs[(np.abs(most[pairs] - long[:, None]) < 1e-9).all(1) & ((self.normal[pairs[:, 0]] * self.normal[pairs[:, 1]]).sum(1) > 1 - 1e-5)].T
		way[np.maximum(a, b)] = way[np.minimum(a, b)]
		self.sheet = np.where(plain, -1, np.where(painted, np.where(way == 1, 1, 0), 2))
		if single:
			self.sheet = np.where(plain, -1, 0)
		same = (way[pairs[:, 0]] == way[pairs[:, 1]]) & (self.sheet[pairs[:, 0]] == self.sheet[pairs[:, 1]])
		self.island = joined(len(corners), pairs[same])
		total = np.zeros((len(corners), 3))
		np.add.at(total, self.island, cross)
		mean = unit(total)[self.island]
		first = np.where(np.abs(mean[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
		u = unit(first - (first * mean).sum(1, keepdims=True) * mean)
		v = np.cross(mean, u)
		flat = np.stack([(p * u[:, None]).sum(2), (p * v[:, None]).sum(2)], -1)
		number = np.unique(self.island, return_inverse=True)[1]
		flat = tight(flat, number)
		low, high = bounds(flat, number)
		pieces = np.maximum(1, np.ceil((high - low) / LONGEST))[number]   # a long island is cut across, the paint not knowing it
		# ... by the middle of its longest edge, which both halves of a flat face share: apart, each island would be a comb whose teeth
		# end thinner than a texel, and read what lies beside them
		reach = np.linalg.norm(flat - np.roll(flat, -1, 1), axis=2).argmax(1)
		halfway = (flat[np.arange(len(flat)), reach] + flat[np.arange(len(flat)), (reach + 1) % 3]) / 2
		cell = np.minimum(((halfway - low[number]) / (high - low)[number] * pieces + 1e-6).astype(int), pieces.astype(int) - 1)
		kept = pairs[same]
		self.island = joined(len(corners), kept[(cell[kept[:, 0]] == cell[kept[:, 1]]).all(1)])
		self.flat = tight(flat, np.unique(self.island, return_inverse=True)[1])
		self.place, self.corners, self.patch = place, corners, patch


def skyline(boxes, size):
	# (N, 2) widths and heights in texels laid on a square, each where its top comes lowest, either way up: (N, 3) of x, y, turned, or None if they do not fit
	line, out = [[0, 0, size]], np.zeros((len(boxes), 3), int)
	for name in np.lexsort((np.arange(len(boxes)), -boxes.min(1), -boxes.max(1))).tolist():
		best = None
		for turned in (0, 1):
			w, h = boxes[name][::-1].tolist() if turned else boxes[name].tolist()
			for i, (x, high, _) in enumerate(line):
				if x + w > size:
					break
				if best is not None and high + h > best[0]:
					continue
				top, left, k = 0, w, i
				while left > 0:
					top = max(top, line[k][1])
					left -= line[k][2]
					k += 1
				if top + h <= size and (best is None or (top + h, x) < best[:2]):
					best = (top + h, x, top, w, turned)
		if best is None:
			return None
		high, x, top, w, turned = best
		out[name] = x, top, turned
		fresh = []
		for a, y, wide in line:   # what the box covers of the line under it goes
			if a < x:
				fresh.append([a, y, min(wide, x - a)])
			if a + wide > x + w:
				fresh.append([max(a, x + w), y, a + wide - max(a, x + w)])
		fresh.append([x, high, w])
		fresh.sort()
		line = [fresh[0]]
		for a, y, wide in fresh[1:]:
			if y == line[-1][1]:
				line[-1][2] += wide
			else:
				line.append([a, y, wide])
	return out


def pack(wide, size):
	# (N, 2) metres on a square sheet: the islands' places and the texels a metre, the most that fit within a percent
	low, high, best = 0.0, size / math.sqrt(wide.prod(1).sum()) * 1.02, None
	while high - low > high * 0.01:
		middle = (low + high) / 2 if best is not None else high * 0.93
		laid = skyline(np.ceil(wide * middle).astype(int) + 2 * GAP + 1, size)
		if laid is not None:
			low, best = middle, laid
		else:
			high = middle
	return best, low


def layout(nodes, sheet, size):
	# Every node's corners on one sheet, in texels: {node: (its triangles there, (n, 3, 2))}, and the texels a metre
	keys, lows, highs, rows = [], [], [], {}
	for name, laid in nodes.items():
		t = np.flatnonzero(laid.sheet == sheet)
		if not len(t):
			continue
		island, number = np.unique(laid.island[t], return_inverse=True)
		low, high = bounds(laid.flat[t], number)
		rows[name] = (t, number + len(keys), laid)
		keys += [(name, i) for i in island.tolist()]
		lows.append(low)
		highs.append(high)
	low, high = np.concatenate(lows), np.concatenate(highs)
	spots, scale = pack(np.maximum(high - low, 1e-4), size)
	out = {}
	for name, (t, number, laid) in rows.items():
		q = (laid.flat[t] - low[number][:, None]) * scale
		turned = spots[number, 2] == 1
		w = (high - low)[number][:, None, 0] * scale
		q = np.where(turned[:, None, None], np.stack([q[..., 1], w - q[..., 0]], -1), q)
		out[name] = t, q + spots[number][:, None, :2] + GAP + 0.5
	print(f"sheet {sheet}: {len(keys)} islands, {1000 / scale:.2f} mm a texel at {size}, {(high - low).prod(1).sum() * scale ** 2 / size ** 2:.0%} used", flush=True)
	return out, scale


def raster(corners, size):
	# Which triangle each texel shows (a row of `corners` (n, 3, 2), -1 for none) and its place in it: the weights of its
	# second and third corners. An edge's own texels are covered to three quarters of a texel past it, where no other face lies
	index = np.full((size, size), -1, np.int32)
	weight = np.zeros((size, size, 2), np.float32)
	a, e, f = corners[:, 0] - 0.5, corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
	area = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
	good = np.abs(area) > 1e-9
	long = np.max([np.linalg.norm(e, axis=1), np.linalg.norm(f, axis=1), np.linalg.norm(e - f, axis=1)], 0)
	low = np.floor(corners.min(1) - 1.5).astype(int)
	reach = np.minimum(0.75 * long / np.maximum(np.abs(area), 1e-9), 40)
	span = (np.ceil(corners.max(1) + 0.5).astype(int) - low).max(1) + 1
	group = np.ceil(np.log2(np.maximum(span, 4)) * 2).astype(int)
	for strict in (False, True):   # the margins first, then the faces themselves over them
		for g in np.unique(group[good]):
			which = np.flatnonzero(good & (group == g))
			n = int(span[which].max())
			y, x = np.mgrid[0:n, 0:n]
			for s in range(0, len(which), max(1, (1 << 22) // (n * n))):
				k = which[s: s + max(1, (1 << 22) // (n * n))]
				px, py = low[k, 0][:, None, None] + x, low[k, 1][:, None, None] + y
				dx, dy = px - a[k, 0][:, None, None], py - a[k, 1][:, None, None]
				over = 1 / area[k][:, None, None]
				wb = (dx * f[k, 1][:, None, None] - dy * f[k, 0][:, None, None]) * over
				wc = (e[k, 0][:, None, None] * dy - e[k, 1][:, None, None] * dx) * over
				r = -1e-6 if strict else 0
				r = 1e-6 if strict else reach[k][:, None, None]
				keep = (wb >= -r) & (wc >= -r) & (wb + wc <= 1 + r) & (px >= 0) & (py >= 0) & (px < size) & (py < size)
				t, _, _ = np.nonzero(keep)
				i, j = py[keep], px[keep]
				index[i, j] = k[t]
				b, c = np.clip(wb[keep], 0, 1), np.clip(wc[keep], 0, 1)
				total = np.maximum(b + c, 1)
				weight[i, j] = np.stack([b / total, c / total], -1)
	return index, weight


def spread(covered, steps=GAP + 3):
	# For each uncovered texel near an island the covered one it repeats, so the smaller mip levels bleed no other colour in: (their flat index, their sources')
	size = covered.shape[0]
	source = np.where(covered, np.arange(size * size, dtype=np.int32).reshape(size, size), -1)
	for _ in range(steps):
		before = source.copy()
		for to, of in (((slice(1, None), slice(None)), (slice(None, -1), slice(None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None))), ((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(None), slice(None, -1)), (slice(None), slice(1, None)))):
			take = (source[to] < 0) & (before[of] >= 0)
			source[to][take] = before[of][take]
	new = np.flatnonzero((source >= 0) & ~covered)
	return new, source.reshape(-1)[new]


NEAR = 0.014   # metres: two nodes' painted edges closer than this are the two sides of one gap


def seams(nodes, facing):
	# The painted edges along which one node's skin meets another's, as lines on the charts: {chart: [(two points, width)]}
	ends, ways, owners, names = [], [], [], list(nodes)
	for name, laid in nodes.items():
		skin = np.flatnonzero((laid.sheet == 0) | (laid.sheet == 1))
		if not len(skin):
			continue
		c = laid.corners[skin]
		edge = np.sort(np.concatenate([c[:, [0, 1]], c[:, [1, 2]], c[:, [2, 0]]]), 1)
		of = np.tile(skin, 3)
		_, first, times = np.unique(edge, axis=0, return_index=True, return_counts=True)
		first = first[times == 1]
		ends.append(laid.place[edge[first]])
		ways.append(laid.normal[of[first]])
		owners.append(np.full(len(first), names.index(name.replace("_outer", ""))))   # no seam is painted where a whole wing would part
	ends, ways, owners = np.concatenate(ends), np.concatenate(ways), np.concatenate(owners)
	long = np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1)
	count = np.maximum(1, np.ceil(long / 0.008)).astype(int)
	of = np.repeat(np.arange(len(ends)), count)
	at = np.arange(len(of)) - np.repeat(np.cumsum(count) - count, count)
	t = ((at + 0.5) / count[of])[:, None]
	points = ends[of, 0] * (1 - t) + ends[of, 1] * t
	cell = np.floor(points / NEAR).astype(np.int64)
	key = lambda c: (c[:, 0] * 73856093) ^ (c[:, 1] * 19349663) ^ (c[:, 2] * 83492791)
	order = np.argsort(key(cell), kind="stable")
	sorted_ = key(cell)[order]
	met = np.zeros(len(points), bool)
	for shift in np.ndindex(3, 3, 3):
		k = key(cell + np.array(shift) - 1)
		low, high = np.searchsorted(sorted_, k, "left"), np.searchsorted(sorted_, k, "right")
		for step in range(int((high - low).max(initial=0))):
			has = np.flatnonzero((low + step < high) & ~met)
			other = order[low[has] + step]
			met[has] |= (owners[of[has]] != owners[of[other]]) & (np.linalg.norm(points[has] - points[other], axis=1) < NEAR)
	out = {}
	some = np.zeros(len(ends), bool)
	some[of[met]] = True
	for i in np.flatnonzero(some):
		chart = str(facing(ends[i].mean(0)[None], ways[i][None], names[owners[i]])[0])
		pick = [0, 1] if chart in ("above", "below") else [0, 2]
		out.setdefault(chart, []).append((ends[i][:, pick].tolist(), 0.006))
	return out


def based(shade, island):
	# The island each texel of a baked sheet was baked on, -1 for none, from the finer sheet's own (`island`, square)
	middles = ((np.arange(len(shade)) + 0.5) * len(island) / len(shade)).astype(int)
	return np.where(shade < 0, -1, island[np.ix_(middles, middles)])


def finer(image, coarse, rows, columns, own, size):
	# A coarser square image read between its texels at a finer one's, from those baked on the texel's own island alone (the next lies
	# nearer on the sheet than one coarse texel is wide, and may be the inside of something, all but black), and whether any was near
	n = image.shape[0]
	y, x = (np.clip((q + 0.5) * n / size - 0.5, 0, n - 1.001) for q in (rows, columns))
	i, j = y.astype(np.int32), x.astype(np.int32)
	total, count = np.zeros(len(i), np.float32), np.zeros(len(i), np.float32)
	for reach in (0, 1, 2):   # further out where none of the four beside it is its own
		left = np.flatnonzero(count < 1e-3)
		if not len(left):
			break
		a, b, c, v, u = i[left], j[left], own[left], y[left], x[left]
		light, heavy = np.zeros(len(left), np.float32), np.zeros(len(left), np.float32)
		for down in range(-reach, reach + 2):
			for across in range(-reach, reach + 2):
				p, q = np.clip(a + down, 0, n - 1), np.clip(b + across, 0, n - 1)
				weight = (np.maximum(1 + reach - np.abs(v - p), 0) * np.maximum(1 + reach - np.abs(u - q), 0) * (coarse[p, q] == c)).astype(np.float32)
				light += image[p, q] * weight
				heavy += weight
		total[left], count[left] = light, heavy
	return total / np.maximum(count, 1e-3), count >= 1e-3


def lent(shade, coarse, flat, isles, size, place, corners, normal):
	# One node's shade at its triangles' corners (T, 3), for the slivers no baked texel is near: each corner takes what its own island was
	# baked there, or what the faces that meet it on the model were, those facing its way before the rest, or else the nearest corner's
	from mathutils import kdtree
	spots = flat.reshape(-1, 2) - 0.5
	value, known = finer(shade, coarse, spots[:, 1], spots[:, 0], np.repeat(isles, 3), size)
	need, have = np.flatnonzero(~known), np.flatnonzero(known)
	if not len(need) or not len(have):
		return np.where(known, value, shade[shade >= 0].mean()).reshape(-1, 3)
	where, way = place[corners].reshape(-1, 3), normal.reshape(-1, 3)
	spot = np.unique(np.round(where * 1e5).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1)
	order = have[np.argsort(spot[have], kind="stable")]
	at, start, many = np.unique(spot[order], return_index=True, return_counts=True)
	tree = kdtree.KDTree(len(at))
	for k, one in enumerate(order[start].tolist()):
		tree.insert(where[one].tolist(), k)
	tree.balance()
	for one in need.tolist():
		k = tree.find(where[one].tolist())[1]
		some = order[start[k]: start[k] + many[k]]
		weight = np.maximum(way[some] @ way[one], 0) + 0.02
		value[one] = (value[some] * weight).sum() / weight.sum()
	return value.reshape(-1, 3)


CHUNK = 1 << 20   # texels coloured at once


def coloured(nodes, corners, size, scale, shade, worker, painted):
	# One sheet's colour and its surface (half its size: occlusion, roughness, metalness), rows running up from the bottom.
	# nodes: {name: place, corners, normal, finishes, of}; corners: layout()'s; worker: a paint.Paint
	names = list(corners)
	starts = np.cumsum([0] + [len(corners[n][0]) for n in names])
	index, weight = raster(np.concatenate([corners[n][1] for n in names]), size)
	covered = index >= 0
	to, of = spread(covered)
	at = np.flatnonzero(covered)
	index, weight = index.reshape(-1)[at], weight.reshape(-1, 2)[at]
	home = np.searchsorted(starts, index, "right") - 1
	isles = np.concatenate([np.unique(nodes[n].flat.island[corners[n][0]], return_inverse=True)[1] + starts[k] for k, n in enumerate(names)])   # each triangle's island, by a number no other node has
	own = isles[index]
	island = np.full(size * size, -1, np.int32)
	island[at] = own
	coarse = based(shade, island.reshape(size, size))
	del island
	corner = np.concatenate([lent(shade, coarse, corners[n][1], isles[a: b], size, nodes[n].place, nodes[n].corners[corners[n][0]], nodes[n].normal[corners[n][0]]) for n, a, b in zip(names, starts, starts[1:])])
	short = 0
	image, sheen = np.zeros((size * size, 3), np.uint8), np.empty((size * size, 3), np.uint8)
	sheen[:] = 255, 140, 0
	total = np.zeros(3)
	for k, name in enumerate(names):
		node, rows = nodes[name], corners[name][0]
		mine = np.flatnonzero(home == k)
		finish = None if painted else np.array(node.of)[rows]
		for a in range(0, len(mine), CHUNK):
			m = mine[a: a + CHUNK]
			t = rows[index[m] - starts[k]]
			w = np.concatenate([1 - weight[m].sum(1, keepdims=True), weight[m]], 1).astype(float)
			p = np.einsum("ij,ijk->ik", w, node.place[node.corners[t]])
			if painted:
				colour, surface = worker.skin(p, unit(np.einsum("ij,ijk->ik", w, node.normal[t])), name, 1 / scale)
			else:
				colour, surface = np.empty((len(m), 3), np.float32), np.empty((len(m), 2), np.float32)
				kinds = np.array(node.finishes)[finish[index[m] - starts[k]]]
				for kind in np.unique(kinds).tolist():
					q = np.flatnonzero(kinds == kind)
					colour[q], surface[q] = worker.fitting(p[q], kind)
			spot = at[m]
			image[spot] = worker.encoded(colour) * 255 + 0.5
			light, near = finer(shade, coarse, spot // size, spot % size, own[m], size)
			sheen[spot, 0] = np.clip(np.where(near, light, (corner[index[m]] * w).sum(1)), 0, 1) * 255 + 0.5
			short += (~near).sum()
			sheen[spot, 1:] = surface * 255 + 0.5
			total += colour.sum(0)
	image[np.setdiff1d(np.flatnonzero(~covered), to, assume_unique=True)] = worker.encoded(total / len(at)) * 255 + 0.5
	image[to], sheen[to] = image[of], sheen[of]
	print(f"painted {len(at) / size ** 2:.0%} of {size} square; {short / len(at):.2%} of that no baked texel is near", flush=True)
	return image.reshape(size, size, 3), sheen.reshape(size // 2, 2, size // 2, 2, 3).mean((1, 3)).astype(np.uint8)


# --- Blender ----------------------------------------------------------------------
def occlusion(objects, name, size, reach, samples=48):
	# Cycles' ambient occlusion over one material's sheet, as the objects stand: (size, size), rows running up from the bottom, -1 where
	# nothing was baked. Every other material bakes to a scrap
	import bpy
	scene = bpy.context.scene
	scene.render.engine = "CYCLES"
	scene.cycles.device = "CPU"
	scene.cycles.samples = samples
	scene.cycles.seed = 0
	scene.world = scene.world or bpy.data.worlds.new("world")
	scene.world.light_settings.distance = reach
	made = []
	for m in sorted({slot.material for o in objects for slot in o.material_slots}, key=lambda m: m.name):
		wide = size if m.name == name else 8
		image = bpy.data.images.new("occlusion." + m.name, wide, wide, alpha=False, float_buffer=True)
		image.colorspace_settings.name = "Non-Color"
		image.pixels.foreach_set(np.full(wide * wide * 4, -1, np.float32))
		target = m.node_tree.nodes.new("ShaderNodeTexImage")
		target.image = image
		m.node_tree.nodes.active = target
		made.append((m, target, image))
	bpy.ops.object.select_all(action="DESELECT")
	worn = [o for o in objects if any(slot.material.name == name for slot in o.material_slots)]
	for o in worn:
		o.select_set(True)
	bpy.context.view_layer.objects.active = worn[0]
	bpy.ops.object.bake(type="AO", use_clear=False, margin=0)      # a margin would be laid over the texels of the objects baked before
	for m, target, image in made:
		if m.name == name:
			pixels = np.empty(size * size * 4, np.float32)
			image.pixels.foreach_get(pixels)
			out = pixels.reshape(size, size, 4)[..., 0].copy()
		m.node_tree.nodes.remove(target)
		bpy.data.images.remove(image)
	return out


def unshut(rest, parted):
	# The occlusion at rest, but for what lies shut against another part there: that is seen only when the two have parted
	return np.where(rest < 0.05, np.maximum(rest, parted), rest)


def picture(array, file, quality):
	# An image from rows that run up from the bottom, packed into the scene
	import bpy
	from PIL import Image
	Image.fromarray(array[::-1]).save(file, "JPEG", quality=quality, subsampling=0)
	image = bpy.data.images.load(str(file))
	image.pack()
	image.name = file.stem
	return image


def ember():
	# How the burner's finish glows from cold, left, to its hottest, right: redder as it cools
	level = (np.arange(256) + 0.5)[None, :, None] / 256
	light = level * np.array([1, 0.45, 0.25]) ** (1 - level)
	return np.tile(np.clip(255 * light ** (1 / 2.2) + 0.5, 0, 255).astype(np.uint8), (8, 1, 1))


def glow(material, colour):
	# A material's light by its picture. The game sets how strong it is; anything else shows it all but out
	import bpy
	nodes, links = material.node_tree.nodes, material.node_tree.links
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = colour
	links.new(texture.outputs["Color"], nodes["Principled BSDF"].inputs["Emission Color"])
	nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.01


def wear(material, colour, surface):
	# A material's colour, and its occlusion, roughness and metalness from one image as glTF packs them
	import bpy
	nodes, links = material.node_tree.nodes, material.node_tree.links
	shader = nodes["Principled BSDF"]
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = colour
	links.new(texture.outputs["Color"], shader.inputs["Base Color"])
	surface.colorspace_settings.name = "Non-Color"
	texture = nodes.new("ShaderNodeTexImage")
	texture.image = surface
	split = nodes.new("ShaderNodeSeparateColor")
	links.new(texture.outputs["Color"], split.inputs["Color"])
	links.new(split.outputs["Green"], shader.inputs["Roughness"])
	links.new(split.outputs["Blue"], shader.inputs["Metallic"])
	group = bpy.data.node_groups.get("glTF Material Output")   # where the exporter looks for occlusion
	if group is None:
		group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
		group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
	node = nodes.new("ShaderNodeGroup")
	node.node_tree = group
	links.new(split.outputs["Red"], node.inputs["Occlusion"])
