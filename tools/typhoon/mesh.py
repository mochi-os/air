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
	held = volume(p - p.mean((0, 1))) if inside is None else leaning(p, inside)
	if inside is None and abs(held) < 1e-9 * np.ptp(p, axis=(0, 1)).max() ** 3:
		print(f"warning: {name}: a flat ring holds no volume, so rounding turns it: say which way it faces (facing)", flush=True)
	flip = (held < 0) != inward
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


def hairlines(part, near, same=1e-2, layer=None):
	# Where a part's surfaces meet without sharing corners, each open edge (of one face alone) with the open corners that
	# stand within `near` of it and not at its ends: (places, rows of edge's corners, its face, the corner, how far
	# along, how far off). `same`: places closer than this are one. Only where one surface carries the other on, and
	# both are of one layer(island): a lining's edge under its frame's is no seam
	vertices = np.array(part.vertices, float)
	_, first, number = np.unique(np.round(vertices / same).astype(np.int64), axis=0, return_index=True, return_inverse=True)
	number, places, edges = number.ravel(), vertices[first], {}
	for k, face in enumerate(part.faces):
		g = [int(number[i]) for i in face]
		for a, b in zip(g, g[1:] + g[:1]):
			if a != b:
				edges.setdefault((min(a, b), max(a, b)), []).append(k)
	alone = [(e, k[0]) for e, k in edges.items() if len(k) == 1]
	def leans(a, b, k):     # the edge's own way, and the way its face lies from it
		p, way = places[a], places[b] - places[a]
		way = way / np.linalg.norm(way)
		aside = places[[int(number[i]) for i in part.faces[k]]].mean(0) - p
		aside = aside - (aside @ way) * way
		return way, aside / max(np.linalg.norm(aside), 1e-9)
	about = {}
	for (a, b), k in alone:
		lean = leans(a, b, k)
		for i in (a, b):
			about.setdefault(i, []).append((k, lean))
	corners = np.array(sorted(about), int)
	corners = corners[np.argsort(places[corners, 0], kind="stable")] if len(corners) else corners
	at, rows = places[corners], []
	for (a, b), k in alone:
		p, q = places[a], places[b]
		low, high = np.minimum(p, q) - near, np.maximum(p, q) + near
		i, j = np.searchsorted(at[:, 0], [low[0], high[0]])
		some = np.arange(i, j)[((at[i:j] >= low) & (at[i:j] <= high)).all(1)]
		along = ((at[some] - p) @ (q - p)) / ((q - p) @ (q - p))
		off = np.linalg.norm(p + along[:, None] * (q - p) - at[some], axis=1)
		way, aside = leans(a, b, k)
		for n, t, d in zip(corners[some], along, off):
			if n not in (a, b) and 0 < t < 1 and d < near and any(o != k and abs(w @ way) > 0.9 and x @ aside < 0.7 and (layer is None or layer(part.islands[o]) == layer(part.islands[k])) for o, (w, x) in about[n]):
				rows.append((a, b, k, int(n), float(t), float(d)))
	return places, number, rows


def sew(part, near, layer=None, same=1e-2, passes=3):
	# Lofts that meet with their corners at different places leave a crack a picture shows as a row of dots: each takes the
	# other's corners into its own edge, again where an edge so bent comes to a corner it had missed. Copies keep their
	# shared island's corners
	touched = set()
	for _ in range(passes):
		places, number, rows = hairlines(part, near, same, layer)
		number, more, grown = number.tolist(), {}, False
		for a, b, k, n, t, _ in rows:
			if not part.copies[k]:
				more.setdefault((k, a, b), []).append((t, n))
		for (k, a, b), found in more.items():
			face, flat = part.faces[k], [np.asarray(q, float) for q in part.flat[k]]
			g = [number[i] for i in face]
			i = next(i for i in range(len(g)) if {g[i], g[(i + 1) % len(g)]} == {a, b})
			found = sorted((t if g[i] == a else 1 - t, n) for t, n in found if n not in g)     # its own corner would pinch it shut
			if not found:
				continue
			start, end, base = flat[i], flat[(i + 1) % len(g)], len(part.vertices)
			part.vertices += [tuple(map(float, places[n])) for _, n in found]
			number += [n for _, n in found]
			part.faces[k] = [*face[: i + 1], *range(base, base + len(found)), *face[i + 1 :]]
			part.flat[k] = [tuple(map(float, q)) for q in (*flat[: i + 1], *(start + (end - start) * t for t, _ in found), *flat[i + 1 :])]
			touched.add(k)
			grown = True
		if not grown:
			break
	for k in sorted(touched):     # left whole, such a face may be cut into slivers along its seam
		face, flat = part.faces[k], part.flat[k]
		first, *others = _shapely(np.array([part.vertices[i] for i in face], float))
		for corners in others:
			part.faces.append([face[i] for i in corners])
			part.flat.append([flat[i] for i in corners])
			for row in (part.finishes, part.islands, part.copies, part.smooth):
				row.append(row[k])
		part.faces[k], part.flat[k] = [face[i] for i in first], [flat[i] for i in first]


def _shapely(p):
	# An outline's cut into triangles whose worst is the best shaped any cut has: threes of its corners' numbers
	n = len(p)
	whole = sum(np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, n - 1))
	whole = whole / max(np.linalg.norm(whole), 1e-12)
	a, b, c = p[:, None, None], p[None, :, None], p[None, None, :]
	size = np.cross(b - a, c - a) @ whole
	long = np.maximum(np.maximum(((b - a) ** 2).sum(-1), ((c - b) ** 2).sum(-1)), ((c - a) ** 2).sum(-1))
	shape = size / np.maximum(long, 1e-12)
	best, pick = np.full((n, n), np.inf), np.zeros((n, n), int)
	for wide in range(2, n):
		for i in range(n - wide):
			j = i + wide
			worst = np.minimum(np.minimum(best[i, i + 1 : j], best[i + 1 : j, j]), shape[i, i + 1 : j, j])
			m = int(worst.argmax())
			best[i, j], pick[i, j] = worst[m], i + 1 + m
	out, left = [], [(0, n - 1)]
	while left:
		i, j = left.pop()
		if j - i >= 2:
			m = int(pick[i, j])
			out.append((i, m, j))
			left += [(i, m), (m, j)]
	return out


def _keep(part, vertices, flat, row):
	finish, island, copy, smooth = row
	part.add(vertices, [list(range(len(vertices)))], finish, [[tuple(map(float, f)) for f in flat]], island, copy, smooth)


def joined(part, near=1e-6):
	# A part's faces on shared corners: (vertices, faces of their numbers)
	v = np.array(part.vertices)
	_, first, number = np.unique(np.round(v / near).astype(np.int64), axis=0, return_index=True, return_inverse=True)
	return v[first], [[int(number.ravel()[i]) for i in f] for f in part.faces]


def rim(part, near=1e-6):
	# The open edges round a part, as lists of points in order, its faces to their left
	v, faces = joined(part, near)
	count = {}
	for f in faces:
		for a, b in zip(f, f[1:] + f[:1]):
			if a != b:
				count[(a, b)] = count.get((a, b), 0) + 1
	after = {}
	for a, b in count:
		if (b, a) not in count:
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


def whole(part, name, near=1.5, same=0.02):
	# Fails on a sheet whose pieces part along a line they share: given its thickness, each would wall the crack's own side,
	# and no later check would see it. Two pieces along one curve take the same corners
	places, _, rows = hairlines(part, near, same)
	rows = [r for r in rows if r[-1] > 0.1]     # a corner lying on the edge itself opens nothing
	if rows:
		raise ValueError(f"{name}: {len(rows)} corners up to {max(r[-1] for r in rows):.2f} off a neighbour's edge, one at {places[rows[0][3]].round(1).tolist()}")
	return part


def inwards(part, depth):
	# {vertex: how far and which way its place on the inner side of a sheet `depth` thick lies}: along the mean of the ways its faces
	# look, or, at a fold sharper than that serves, the way that stands behind them all; and never half way to a face behind
	v = np.array(part.vertices)
	n = normals(part)
	place = {}
	looks, solid = {}, []
	for f in part.faces:
		p = v[f]
		c = sum(np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(p) - 1))
		if np.linalg.norm(c) > 1e-6:
			for i in f:
				looks.setdefault(tuple(np.round(v[i] * 1e4).astype(np.int64).tolist()), []).append(c / np.linalg.norm(c))
			solid += [(p[0], p[i], p[i + 1]) for i in range(1, len(p) - 1)]
	first, one, two = (np.array([s[k] for s in solid]) for k in range(3))
	one, two = one - first, two - first
	out = np.zeros_like(v)
	for i, p in enumerate(v):
		key = tuple(np.round(p * 1e4).astype(np.int64).tolist())
		if key not in place:
			ways, best = np.array(looks.get(key, [n[i]])), n[i]
			if (ways @ best).min() < 0.3:
				way = best
				for _ in range(200):
					way = way + 0.1 * ways[(ways @ way).argmin()]
					way = way / np.linalg.norm(way)
					best = way if (ways @ way).min() > (ways @ best).min() else best
			across = np.cross(-best, two)
			flat = (one * across).sum(1)
			since = p - best * 0.05 - first
			turned = np.cross(since, one)
			with np.errstate(divide="ignore", invalid="ignore"):
				u, w, far = (since * across).sum(1) / flat, (turned @ -best) / flat, (two * turned).sum(1) / flat
				met = far[(np.abs(flat) > 1e-9) & (u >= 0) & (w >= 0) & (u + w <= 1) & (far > 0)]
			place[key] = -best * min(depth, 0.4 * met.min() if len(met) else depth)
		out[i] = place[key]
	return out


def plate(part, name, depth, inside, edge=None):
	# Gives a sheet cut from the skin its thickness: its inner side `depth`
	# below, wearing `inside`, and walls round its edges
	v = np.array(part.vertices)
	n = inwards(part, depth)
	count = len(part.faces)
	inner = Part()
	for k in range(count):
		f = part.faces[k][::-1]
		_keep(inner, v[f] + n[f], part.flat[k][::-1], (inside, f"{name}.inside", part.copies[k], part.smooth[k]))
	place = {tuple(np.round(p * 1e6).astype(np.int64).tolist()): q for p, q in zip(v, n)}
	for j, loop in enumerate(rim(part)):
		below = np.array([p + place[tuple(np.round(p * 1e6).astype(np.int64).tolist())] for p in loop])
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
