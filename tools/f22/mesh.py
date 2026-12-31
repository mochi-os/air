# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Faces gathered for a node, each with its finish and its place on the atlas,
# and lofts through rings of points. numpy only, so shapes can be measured
# without Blender.
import math

import numpy as np


class Part:
	# Faces gathered for one node: vertices in place, each face's finish and
	# its corners on the atlas, in metres, every island at its own spot
	# (`island`), which pack() lays out. Copies of one shape (`copy` above 0)
	# share the first one's island
	def __init__(self):
		self.vertices, self.faces, self.finishes, self.flat, self.islands, self.copies, self.smooth = [], [], [], [], [], [], []

	def add(self, vertices, faces, finish, flat, island, copy=0, smooth=True):
		base = len(self.vertices)
		self.vertices += [tuple(map(float, v)) for v in vertices]
		for k, face in enumerate(faces):
			self.faces.append([base + i for i in face])
			self.finishes.append(finish[k] if isinstance(finish, list) else finish)
			self.flat.append(flat[k])
			self.islands.append(island if not isinstance(island, list) else island[k])
			self.copies.append(copy)
			self.smooth.append(smooth)


def volume(p):
	# Six times the volume a tube of rings holds, its ends closed on their
	# middles: positive where faces wound ring, next ring, next column face out
	q = np.roll(p, -1, 1)
	a, b, c, d = p[:-1], p[1:], q[1:], q[:-1]
	total = np.einsum("ijk,ijk", a, np.cross(b, c)) + np.einsum("ijk,ijk", a, np.cross(c, d))
	for ring, after, sign in ((p[0], q[0], -1), (p[-1], q[-1], 1)):
		total += sign * np.einsum("jk,jk", np.broadcast_to(ring.mean(0), ring.shape), np.cross(after, ring))
	return total


def leaning(p, point):
	# How far an open sheet of rings faces away from a point, as volume() winds it
	normal = np.cross(p[1:, :-1] - p[:-1, :-1], p[1:, 1:] - p[:-1, :-1]) + np.cross(p[1:, 1:] - p[:-1, :-1], p[:-1, 1:] - p[:-1, :-1])
	middle = (p[1:, :-1] + p[1:, 1:] + p[:-1, :-1] + p[:-1, 1:]) / 4
	return float(np.einsum("ijk,ijk", normal, middle - np.asarray(point, float)))


def loft(part, name, rings, finish, along=1, round_=1, closed=False, inside=None, facing=None, inward=False, smooth=True, copy=0):
	# Faces through rings of points (rings, columns, 3), metres in Blender's
	# axes. finish: one, or finish(ring, column) -> name, None for no face;
	# along, round_: how many islands it is cut into each way; closed: the last
	# column joins the first, the faces turned out by the volume they hold;
	# inside: a point an open one's faces turn away from, facing: the way a flat
	# one's look; inward: turned about
	p = np.asarray(rings, float)
	if facing is not None:
		inside = p.mean((0, 1)) - 1e4 * np.asarray(facing, float)
	if not closed and inside is None:
		raise ValueError(f"{name} is open: say which side is inside")
	flip = ((volume(p - p.mean((0, 1))) if inside is None else leaning(p, inside)) < 0) != inward
	n, m = p.shape[:2]
	q = np.concatenate([p, p[:, :1]], 1) if closed else p
	across = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(q, axis=1), axis=2), axis=1)], 1)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=2).mean(1))])
	columns = q.shape[1] - 1
	faces, flat, island, paint = [], [], [], []
	for i in range(n - 1):
		a = i * along // (n - 1)
		for j in range(columns):
			b = j * round_ // columns
			first, last = -(-b * columns // round_), min(-(-(b + 1) * columns // round_), columns)
			middle = (across[:, first] + across[:, last]) / 2   # each ring at its own width round its island's middle
			k = (j + 1) % m if closed else j + 1
			corners = [(i, j, j), (i + 1, j, j), (i + 1, k, j + 1), (i, k, j + 1)]
			wears = finish(i, j) if callable(finish) else finish
			if wears is None:
				continue
			if flip:
				corners = corners[::-1]
			faces.append([r * m + c for r, c, _ in corners])
			flat.append([(across[r, u] - middle[r], step[r]) for r, _, u in corners])
			island.append(f"{name}.{a}.{b}")
			paint.append(wears)
	part.add(p.reshape(-1, 3), faces, paint, flat, island, copy, smooth)


def cap(part, name, ring, finish, inside, smooth=False, copy=0, middle=None):
	# A ring of points closed with a fan about its middle, facing away from `inside`
	p = np.asarray(ring, float)
	middle = p.mean(0) if middle is None else np.asarray(middle, float)
	normal = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	normal /= np.linalg.norm(normal)
	flip = np.dot(normal, middle - np.asarray(inside, float)) < 0
	u = p[0] - middle
	u -= normal * (u @ normal)
	u /= np.linalg.norm(u)
	v = np.cross(normal, u)
	flat = [(float((x - middle) @ u), float((x - middle) @ v)) for x in p] + [(0.0, 0.0)]
	n = len(p)
	corners, fan = np.vstack([p, middle]), [[i, (i + 1) % n, n] for i in range(n)]
	sizes = np.array([_turn(*(flat[k] for k in f)) for f in fan])
	if sizes.min() < -1e-6 * abs(sizes.sum()):     # the outline turns away from its middle, as a hook's does: a fan would fill its hollow
		corners, fan = p, ears(name, flat[:n])
	faces = [f[::-1] if flip else f for f in fan]
	part.add(corners, faces, finish, [[flat[k] for k in f] for f in faces], name, copy, smooth)


def _turn(a, b, c):
	# Twice the area of a flat triangle, positive anticlockwise
	return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def ears(name, flat):
	# The triangles of a flat outline of any shape, anticlockwise: a corner nothing else stands in is cut off, the best shaped first, until none is left
	left, out = list(range(len(flat))), []
	least = 1e-9 * abs(sum(_turn((0.0, 0.0), flat[i - 1], flat[i]) for i in left))
	while len(left) > 3:
		best = None
		for k in range(len(left)):
			i, j, l = left[k - 1], left[k], left[(k + 1) % len(left)]
			a, b, c = flat[i], flat[j], flat[l]
			size = _turn(a, b, c)
			if size < -least:
				continue
			if size > least and any(min(_turn(a, b, flat[q]), _turn(b, c, flat[q]), _turn(c, a, flat[q])) > -least for q in left if q not in (i, j, l) and flat[q] not in (a, b, c)):
				continue
			shape = size / max(math.dist(a, b), math.dist(b, c), math.dist(c, a)) ** 2
			if best is None or shape > best[0]:
				best = shape, k, [i, j, l], size
		if best is None:
			raise ValueError(f"{name}: its outline crosses itself")
		if best[3] > least:
			out.append(best[2])
		left.pop(best[1])
	return out + [left]


# --- cutting ------------------------------------------------------------------
def _split(points, flat, where, point, normal):
	# A face cut by a line in the plane it is cut in: (its part inside, its part outside), each (vertices, atlas) or None. where: (n, 2) places in that plane
	d = (where - point) @ normal
	if (d <= 1e-9).all():
		return (points, flat, where), None
	if (d >= -1e-9).all():
		return None, (points, flat, where)
	inside, outside = [], []
	n = len(points)
	for i in range(n):
		j = (i + 1) % n
		here = (points[i], flat[i], where[i])
		if d[i] <= 0:
			inside.append(here)
		if d[i] >= 0:
			outside.append(here)
		if d[i] * d[j] < 0:
			t = d[i] / (d[i] - d[j])
			a, b = (i, j) if tuple(points[i]) < tuple(points[j]) else (j, i)   # the same place whichever face asks
			u = t if a == i else 1 - t
			new = tuple(p[a] + (p[b] - p[a]) * u for p in (points, flat, where))
			inside.append(new)
			outside.append(new)
	return tuple(tuple(np.array(k) for k in zip(*side)) if len(side) > 2 else None for side in (inside, outside))


def _area(where):
	a, b = where, np.roll(where, -1, 0)
	return abs((a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]).sum()) / 2


def cut(part, outline, project, chosen, least=0.0, spare=False):
	# Takes the faces inside an outline out of a part, cutting those that cross
	# it, and gives them as a new part. outline: corners (n, 2) of a shape that
	# bulges everywhere, in the plane project(points) -> (n, 2) lays the faces
	# on; chosen(finish, normal, middle) -> whether a face may be cut; spare: finding none is no fault
	corners = np.asarray(outline, float)
	edge = np.roll(corners, -1, 0) - corners
	normal = np.stack([edge[:, 1], -edge[:, 0]], 1)
	normal *= np.sign(((corners - corners.mean(0)) * normal).sum(1, keepdims=True)) / np.linalg.norm(normal, axis=1, keepdims=True)
	low, high = corners.min(0), corners.max(0)
	vertices = np.array(part.vertices)
	where = project(vertices)
	size = np.array([len(f) for f in part.faces])
	start = np.concatenate([[0], np.cumsum(size)[:-1]])
	flat = where[np.concatenate(part.faces)]
	near = np.flatnonzero((np.maximum.reduceat(flat, start) >= low).all(1) & (np.minimum.reduceat(flat, start) <= high).all(1))
	out, rest, taken = Part(), [], []
	for k in near:
		face = part.faces[k]
		at, p = where[face], vertices[face]
		turn = np.cross(p[1] - p[0], p[2] - p[0]) + (np.cross(p[2] - p[0], p[3] - p[0]) if len(p) > 3 else 0)
		if not chosen(part.finishes[k], turn / max(np.linalg.norm(turn), 1e-12), p.mean(0)):
			continue
		row = (part.finishes[k], part.islands[k], part.copies[k], part.smooth[k])
		pieces, outside = (p, np.asarray(part.flat[k], float), at), []
		for c, n in zip(corners, normal):
			pieces, other = _split(*pieces, c, n)
			if other is not None:
				outside.append(other)
			if pieces is None:
				break
		if pieces is None or _area(pieces[2]) <= least:
			continue
		_keep(out, pieces[0], pieces[1], row)
		taken.append(k)
		rest += [(q[0], q[1], row) for q in outside]
	if not taken:
		if spare:
			return out
		raise ValueError("the outline cuts nothing")
	gone = set(taken)
	stay = [k for k in range(len(part.faces)) if k not in gone]
	for name in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
		have = getattr(part, name)
		setattr(part, name, [have[k] for k in stay])
	for points, atlas, row in rest:
		_keep(part, points, atlas, row)
	return out


def tidy(part):
	# Drops the vertices no face uses any more
	used = np.zeros(len(part.vertices), bool)
	used[np.concatenate(part.faces)] = True
	number = np.cumsum(used) - 1
	part.vertices = [v for v, u in zip(part.vertices, used) if u]
	part.faces = [[int(number[i]) for i in f] for f in part.faces]


def _keep(part, vertices, flat, row):
	finish, island, copy, smooth = row
	part.add(vertices, [list(range(len(vertices)))], finish, [[tuple(map(float, f)) for f in flat]], island, copy, smooth)


def joined(part, near=1e-6):
	# A part's faces on shared corners: (vertices, faces of their numbers)
	v = np.array(part.vertices)
	_, first, number = np.unique(np.round(v / near).astype(np.int64), axis=0, return_index=True, return_inverse=True)
	return v[first], [[int(number.ravel()[i]) for i in f] for f in part.faces]


def mended(v, edges, slack=2e-3):
	# Open edges with those taken out that only stand open because a neighbour's corners fall along them: each is cut at every corner
	# within `slack` of it, corners as close as that are taken as one, and what then runs both ways is shared
	if not edges:
		return []
	use = np.unique(np.array(edges))
	p = v[use]
	one = {}
	for i, q in zip(use.tolist(), p):
		same = np.flatnonzero(np.linalg.norm(p - q, axis=1) < slack)
		one[i] = int(use[same[0]])
	for i in one:
		while one[one[i]] != one[i]:
			one[i] = one[one[i]]
	kept = np.array(sorted(set(one.values())))
	p = v[kept]
	pieces = {}
	for a, b in edges:
		a, b = one[a], one[b]
		if a == b:
			continue
		way = v[b] - v[a]
		long = np.linalg.norm(way)
		t = (p - v[a]) @ way / long ** 2
		on = np.linalg.norm(p - v[a] - t[:, None] * way, axis=1) < slack
		on &= (t * long > slack) & ((1 - t) * long > slack)
		stops = [a, *kept[on][np.argsort(t[on])].tolist(), b]
		for c, d in zip(stops, stops[1:]):
			pieces[c, d] = pieces.get((c, d), 0) + 1
	return [e for e, n in pieces.items() for _ in range(n - pieces.get(e[::-1], 0))]


def rim(part, near=1e-6):
	# The open edges round a part, as lists of points in order, its faces to their left
	v, faces = joined(part, near)
	count = {}
	for f in faces:
		for a, b in zip(f, f[1:] + f[:1]):
			if a != b:
				count[(a, b)] = count.get((a, b), 0) + 1
	after = {}
	for a, b in mended(v, [(a, b) for a, b in count if (b, a) not in count]):
		after.setdefault(a, []).append(b)
	loops = []
	while after:
		start = next(iter(after))
		loop, at = [start], after[start].pop()
		while at != start and at in after and after[at]:
			loop.append(at)
			at = after[at].pop()
		after = {k: q for k, q in after.items() if q}
		if len(loop) > 2:
			loops.append(v[loop])
	return loops


def normals(part, near=1e-6):
	# At each vertex of a part, the mean direction its faces look, faces sharing a place taken together
	v, faces = joined(part, near)
	total = np.zeros_like(v)
	for f in faces:
		p = v[f]
		n = sum(np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(p) - 1))
		for i in f:
			total[i] += n
	total /= np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-12)
	key = {tuple(k): i for i, k in enumerate(np.round(v / near).astype(np.int64).tolist())}
	return np.array([total[key[tuple(k)]] for k in np.round(np.array(part.vertices) / near).astype(np.int64).tolist()])


def plate(part, name, depth, inside, edge=None):
	# Gives a sheet cut from the skin its thickness: its inner side `depth`
	# below, wearing `inside`, and walls round its edges
	v = np.array(part.vertices)
	n = normals(part)
	count = len(part.faces)
	inner = Part()
	for k in range(count):
		f = part.faces[k][::-1]
		_keep(inner, v[f] - n[f] * depth, part.flat[k][::-1], (inside, f"{name}.inside", part.copies[k], part.smooth[k]))
	place = {tuple(np.round(p * 1e6).astype(np.int64).tolist()): q for p, q in zip(v, n)}
	for j, loop in enumerate(rim(part)):
		below = np.array([p - place[tuple(np.round(p * 1e6).astype(np.int64).tolist())] * depth for p in loop])
		wall(part, f"{name}.edge.{j}", loop, below, edge or inside)
	merge(part, inner)
	return part


def wall(part, name, top, bottom, finish, closed=True):
	# A band between two lines of as many points, flat across, facing right of the way they run with `top` above
	top, bottom = np.asarray(top, float), np.asarray(bottom, float)
	n = len(top)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([top, top[:1]]), axis=0), axis=1))])
	for i in range(n if closed else n - 1):
		j = (i + 1) % n
		deep = [float(np.linalg.norm(top[k] - bottom[k])) for k in (i, j)]
		part.add([top[i], bottom[i], bottom[j], top[j]], [[0, 1, 2, 3]], finish, [[(step[i], 0), (step[i], deep[0]), (step[i + 1], deep[1]), (step[i + 1], 0)]], name, 0, False)


def merge(part, other):
	base = len(part.vertices)
	part.vertices += other.vertices
	part.faces += [[base + i for i in f] for f in other.faces]
	for k in ("finishes", "flat", "islands", "copies", "smooth"):
		getattr(part, k).extend(getattr(other, k))


def triangles(part):
	v = np.array(part.vertices)
	return np.array([[v[f[0]], v[f[i]], v[f[i + 1]]] for f in part.faces for i in range(1, len(f) - 1)]), [part.finishes[k] for k, f in enumerate(part.faces) for _ in range(1, len(f) - 1)]
