# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Section outlines for the J-15T's body: simple closed shapes in one section's
# plane joined into one, the hollow corners where they meet filled to a radius,
# and the outline read back as evenly spaced points. numpy only, so a shape can
# be tried without Blender. A section's plane is (side, height), metres, and
# every section is the same to both sides, so only its starboard half is kept.
#
# Below them, faces gathered for a node (Part), lofts through rings of points,
# and the cuts that open the skin and shut what is cut out of it.
import math
import numpy as np

STEP = 0.02      # the grid the outlines are read from


def distance(points, outline):
	# How far each point lies from a closed outline, below zero inside it
	a = np.asarray(outline, np.float64)
	b = np.roll(a, -1, 0)
	d = b - a
	length = np.maximum((d * d).sum(1), 1e-18)
	out = np.empty(len(points))
	for first in range(0, len(points), 4096):
		p = points[first : first + 4096]
		v = p[:, None] - a[None]
		t = np.clip((v * d[None]).sum(2) / length, 0, 1)
		off = v - t[..., None] * d[None]
		near = np.sqrt((off * off).sum(2).min(1))
		above, after = a[:, 1] > p[:, None, 1], b[:, 1] > p[:, None, 1]
		with np.errstate(divide="ignore", invalid="ignore"):
			crossing = a[:, 0] + (p[:, None, 1] - a[:, 1]) * d[:, 0] / np.where(d[:, 1] == 0, 1e-18, d[:, 1])
		inside = ((above != after) & (p[:, None, 0] < crossing)).sum(1) % 2 == 1
		out[first : first + 4096] = np.where(inside, -near, near)
	return out


def trace(field, x, y, value):
	# The outline where a field on the grid (y, x) passes a value, from where it
	# leaves the middle (x[0]) at the top round to where it comes back to it
	f = field - value
	f = np.where(f == 0, 1e-12, f)
	inside = f < 0
	points, links = {}, {}

	def across(i, j):
		key = ("a", i, j)
		if key not in points:
			t = f[i, j] / (f[i, j] - f[i, j + 1])
			points[key] = (x[j] + t * (x[j + 1] - x[j]), y[i])
		return key

	def up(i, j):
		key = ("u", i, j)
		if key not in points:
			t = f[i, j] / (f[i, j] - f[i + 1, j])
			points[key] = (x[j], y[i] + t * (y[i + 1] - y[i]))
		return key

	corner = inside[:-1, :-1] * 1 + inside[:-1, 1:] * 2 + inside[1:, 1:] * 4 + inside[1:, :-1] * 8
	for i, j in np.argwhere((corner > 0) & (corner < 15)):
		c = corner[i, j]
		bottom, right, top, left = (across, i, j), (up, i, j + 1), (across, i + 1, j), (up, i, j)
		pairs = {1: [(left, bottom)], 2: [(bottom, right)], 3: [(left, right)], 4: [(right, top)], 6: [(bottom, top)], 7: [(left, top)], 8: [(top, left)], 9: [(top, bottom)], 11: [(top, right)], 12: [(right, left)], 13: [(right, bottom)], 14: [(bottom, left)], 5: [(left, top), (right, bottom)], 10: [(bottom, left), (top, right)]}[int(c)]
		for one, other in pairs:
			p, q = one[0](*one[1:]), other[0](*other[1:])
			links.setdefault(p, []).append(q)
			links.setdefault(q, []).append(p)
	starts = sorted((k for k in points if k[0] == "u" and k[2] == 0), key=lambda k: -points[k][1])
	if not starts:
		raise ValueError("no outline reaches the middle")
	chain, last = [starts[0]], None
	while True:
		here = chain[-1]
		onward = [k for k in links[here] if k != last]
		if not onward or (len(chain) > 1 and here[0] == "u" and here[2] == 0):
			break
		last = here
		chain.append(onward[0])
	return np.array([points[k] for k in chain])


def reach(points, chain):
	# How far each point lies from an open line
	a, b = np.asarray(chain, float)[:-1], np.asarray(chain, float)[1:]
	d = b - a
	length = np.maximum((d * d).sum(1), 1e-18)
	out = np.empty(len(points))
	for first in range(0, len(points), 2048):
		p = points[first : first + 2048]
		x, y = p[:, None, 0] - a[:, 0], p[:, None, 1] - a[:, 1]
		t = np.clip((x * d[:, 0] + y * d[:, 1]) / length, 0, 1)
		out[first : first + 2048] = np.sqrt(((x - t * d[:, 0]) ** 2 + (y - t * d[:, 1]) ** 2).min(1))
	return out


def joined(stages, step=STEP):
	# Shapes as one half outline, hollow corners filled to a radius, outer corners
	# kept. stages: (shapes, radius) in turn, each joining its shapes to those
	# before it. A shape is a closed outline: one across the middle the same to
	# both sides, or one wholly to starboard, whose twin to port goes without saying
	every = [np.asarray(s, float) for shapes, _ in stages for s in shapes]
	margin = max(r for _, r in stages) + 3 * step
	wide = max(np.abs(s[:, 0]).max() for s in every) + margin
	low, high = min(s[:, 1].min() for s in every) - margin, max(s[:, 1].max() for s in every) + margin
	x, y = np.arange(0, wide + step, step), np.arange(low, high + step, step)
	grid = np.stack(np.meshgrid(x, y), -1).reshape(-1, 2)
	field = np.full(len(grid), 9.0)
	for shapes, radius in stages:
		for shape in shapes:
			field = np.minimum(field, distance(grid, shape))
		if radius > step / 4:
			swollen = trace(field.reshape(len(y), len(x)), x, y, radius)
			swollen = even(swollen, max(len(swollen) * 2 // 5, 8))   # it has no corners, so this moves it under a millimetre
			hollow = (field > -step) & (field < radius)
			field[hollow] = np.minimum(field[hollow], radius - reach(grid[hollow], swollen))
	return trace(field.reshape(len(y), len(x)), x, y, 0)


def even(line, count):
	# A line's points respaced evenly along it, both ends kept
	line = np.asarray(line, float)
	run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
	at = np.linspace(0, run[-1], count)
	return np.stack([np.interp(at, run, line[:, k]) for k in range(line.shape[1])], 1)


class Part:
	# Faces gathered for one node: vertices in place, each face's finish and
	# its corners on the atlas, in metres, every island at its own spot
	# (`island`), which pack() lays out. Copies of one shape (`copy` above 0)
	# share the first one's island
	def __init__(self):
		self.vertices, self.faces, self.finishes, self.flat, self.islands, self.copies, self.smooth = [], [], [], [], [], [], []
		self.cuts, self.follows = {}, {}      # how each cap was cut into triangles, and the cuts to repeat: a second shape of one mesh is cut as the first was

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
	# one's look; inward: turned about. Answers whether they run against the rings' own way round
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
	return flip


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
			longest = max(math.dist(a, b), math.dist(b, c), math.dist(c, a))
			shape = size / longest ** 2 if longest else 1.0      # corners on one another go first
			if best is None or shape > best[0]:
				best = shape, k, [i, j, l], size
		if best is None:
			raise ValueError(f"{name}: its outline crosses itself")
		if best[3] > least:
			out.append(best[2])
		left.pop(best[1])
	return out + [left]


def cap(part, name, ring, finish, inside, smooth=False, copy=0, middle=None):
	# A ring of points closed with a fan about its middle, or about the point given, facing away from `inside`: a point, or whether to run
	# against the ring's own way round, as the end of a wall does whose profile doubles back into it
	p, given = np.asarray(ring, float), middle is not None
	middle = np.asarray(middle, float) if given else p.mean(0)
	normal = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	normal /= np.linalg.norm(normal)
	flip = inside if isinstance(inside, bool) else np.dot(normal, middle - np.asarray(inside, float)) < 0
	u = p[0] - middle
	u -= normal * (u @ normal)
	u /= np.linalg.norm(u)
	v = np.cross(normal, u)
	flat = [(float((x - middle) @ u), float((x - middle) @ v)) for x in p] + [(0.0, 0.0)]
	n = len(p)
	corners, fan = np.vstack([p, middle]), [[i, (i + 1) % n, n] for i in range(n)]
	sizes = np.array([_turn(*(flat[k] for k in f)) for f in fan])
	if name in part.follows:
		corners, fan = corners[: part.follows[name][0]], part.follows[name][1]
	elif not given and sizes.min() < -1e-6 * abs(sizes.sum()):     # the outline turns away from its middle, as a hook's does: a fan would fill its hollow
		corners, fan = p, ears(name, flat[:n])
	part.cuts[name] = len(corners), fan
	faces = [f[::-1] if flip else f for f in fan]
	part.add(corners, faces, finish, [[flat[k] for k in f] for f in faces], name, copy, smooth)


def joining(*parts):
	# Parts as one
	out = Part()
	for p in parts:
		base = len(out.vertices)
		out.vertices += p.vertices
		out.faces += [[base + i for i in f] for f in p.faces]
		for name in ("finishes", "flat", "islands", "copies", "smooth"):
			getattr(out, name).extend(getattr(p, name))
	return out


def clip(part, field):
	# A part cut in two along field(points) = 0: (where it is below zero, where it
	# is above). A cut edge's new corner is the same point in both faces beside it
	v = np.array(part.vertices)
	d = np.asarray(field(v), float)
	d = np.where(np.abs(d) < 1e-7, 0.0, d)
	out, made, moved = (Part(), Part()), {}, ({}, {})

	def corner(side, key, point):
		if key not in moved[side]:
			moved[side][key] = len(out[side].vertices)
			out[side].vertices.append(tuple(map(float, point)))
		return moved[side][key]

	for k, face in enumerate(part.faces):
		at = d[face]
		sides = (0,) if at.max() <= 0 else (1,) if at.min() >= 0 else (0, 1)
		for side in sides:
			ring, flat = [], []
			for i in range(len(face)):
				a, b = face[i], face[(i + 1) % len(face)]
				if len(sides) == 1 or (d[a] <= 0 if side == 0 else d[a] >= 0):
					ring.append(corner(side, a, v[a]))
					flat.append(tuple(part.flat[k][i]))
				if len(sides) == 2 and d[a] * d[b] < 0:
					key = (min(a, b), max(a, b))
					if key not in made:
						t = d[key[0]] / (d[key[0]] - d[key[1]])
						made[key] = (t, v[key[0]] + (v[key[1]] - v[key[0]]) * t)
					t = made[key][0] if a < b else 1 - made[key][0]
					p, q = np.asarray(part.flat[k][i], float), np.asarray(part.flat[k][(i + 1) % len(face)], float)
					ring.append(corner(side, key, made[key][1]))
					flat.append(tuple(p + (q - p) * t))
			if len(ring) < 3:
				continue
			o = out[side]
			o.faces.append(ring)
			o.flat.append(flat)
			for name in ("finishes", "islands", "copies", "smooth"):
				getattr(o, name).append(getattr(part, name)[k])
	return out


def chosen(part, pick):
	# A part's faces parted by pick(middles, normals) -> true or false: (the true, the rest)
	v = np.array(part.vertices)
	middle = np.array([v[f].mean(0) for f in part.faces])
	normal = np.array([np.cross(v[f[1]] - v[f[0]], v[f[2]] - v[f[0]]) + (np.cross(v[f[2]] - v[f[0]], v[f[3]] - v[f[0]]) if len(f) > 3 else 0) for f in part.faces])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-18)[:, None]
	yes = np.asarray(pick(middle, normal), bool)
	out = []
	for wanted in (yes, ~yes):
		o, index = Part(), {}
		for k in np.flatnonzero(wanted):
			ring = []
			for i in part.faces[k]:
				if i not in index:
					index[i] = len(o.vertices)
					o.vertices.append(part.vertices[i])
				ring.append(index[i])
			o.faces.append(ring)
			for name in ("finishes", "flat", "islands", "copies", "smooth"):
				getattr(o, name).append(getattr(part, name)[k])
		out.append(o)
	return tuple(out)


def window(part, corners, project, pick):
	# What of a part lies inside a convex outline seen one way: project(points) ->
	# (N, 2) in the outline's plane, pick(middles, normals) the faces it may cut.
	# (inside, the rest)
	some, rest = chosen(part, pick)
	p = np.asarray(corners, float)
	q = np.roll(p, -1, 0)
	turn = np.sign(np.sum(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]))
	outside = [rest]
	for a, b in zip(p, q):
		n = turn * np.array([b[1] - a[1], a[0] - b[0]]) / np.hypot(*(b - a))   # out of the outline
		some, out = clip(some, lambda v: (project(v) - a) @ n)
		outside.append(out)
	return some, joining(*outside)


def welded(part, reach=2e-5):
	# Each vertex's number once those in one place are one: the first of them.
	# Three grids set off from each other, so no place lies on a cell's edge in all
	v = np.array(part.vertices)
	out = np.arange(len(v))
	cells = [np.unique(np.floor(v / reach + off).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1) for off in (0.0, 0.37, 0.71)]
	while True:
		before = out
		for cell in cells:
			low = np.full(cell.max() + 1, len(v))
			np.minimum.at(low, cell, out)
			out = low[cell]
		if (out == before).all():
			return out


def rims(part):
	# The open edges of a part, chained: [(vertex numbers in the way their faces
	# run, whether the chain closes)]
	name = welded(part).tolist()
	count = {}
	for f in part.faces:
		r = [name[i] for i in f]
		for a, b in zip(r, r[1:] + r[:1]):
			if a != b:
				count[(a, b)] = count.get((a, b), 0) + 1
	onward = {}
	for (a, b), n in sorted(count.items()):
		if n > count.get((b, a), 0):
			onward.setdefault(a, []).append(b)
	out = []
	come = {b for v in onward.values() for b in v}
	for start in sorted(onward, key=lambda a: (a in come, a)):
		while onward.get(start):
			chain = [start]
			while onward.get(chain[-1]):
				chain.append(onward[chain[-1]].pop(0))
				if chain[-1] == start:
					break
			out.append((chain[:-1], True) if chain[-1] == start else (chain, False))
	return out


def normals(part):
	# Each corner's way out of a sheet, the mean of the faces that meet there
	v, number = np.array(part.vertices), welded(part)
	normal = np.zeros_like(v)
	for f in part.faces:
		n = sum(np.cross(v[f[i]] - v[f[0]], v[f[i + 1]] - v[f[0]]) for i in range(1, len(f) - 1))
		for i in f:
			normal[number[i]] += n
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-18)[:, None]
	return normal[number]


def sunk(part, depth):
	# A sheet moved in by a depth
	out = joining(part)
	out.vertices = [tuple(p) for p in np.array(part.vertices) - normals(part) * depth]
	return out


def thick(part, name, depth, inside, rim=None):
	# A cut-out sheet given its thickness: its back `depth` behind it in finish
	# `inside`, and walls round its open edges in finish `rim`
	v = np.array(part.vertices)
	back = v - normals(part) * depth
	edges = rims(part)
	out = joining(part)
	out.add(back, [f[::-1] for f in part.faces], inside, [list(f)[::-1] for f in part.flat], [f"{name}.back.{i}" for i in part.islands], smooth=True)
	for k, (chain, closed) in enumerate(edges):
		ring = chain + chain[:1] if closed else chain
		run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(v[ring], axis=0), axis=1))])
		m = len(ring)
		out.add(np.vstack([v[ring], back[ring]]), [[i + 1, i, i + m, i + 1 + m] for i in range(m - 1)], rim or inside, [[(run[i + 1], 0), (run[i], 0), (run[i], depth), (run[i + 1], depth)] for i in range(m - 1)], f"{name}.rim.{k}", smooth=False)
	return out


def walls(part, name, chain, closed, inner, finish, inward):
	# Walls from an opening's edge, a chain of points, to the same number of points inside
	a, b = np.asarray(chain, float), np.asarray(inner, float)
	if closed:
		a, b = np.vstack([a, a[:1]]), np.vstack([b, b[:1]])
	loft(part, name, np.stack([a, b]), finish, inside=inward, inward=True, smooth=False)


def ladder(part, name, ring, start, finish, inside):
	# A ring closed by rungs between the points either side of `start`: for a
	# thin section, whose middle a fan would leave
	p = np.asarray(ring, float)
	n = len(p)
	left, right = [(start + i) % n for i in range(n // 2 + 1)], [(start - i) % n for i in range(n // 2 + 1)]
	faces = []
	for i in range(n // 2):
		f = [left[i], left[i + 1], right[i + 1], right[i]]
		f = [a for k, a in enumerate(f) if a not in f[:k]]
		if len(f) > 2:
			faces.append(f)
	middle = p.mean(0)
	normal = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	normal /= np.linalg.norm(normal)
	long = p[left[-1]] - p[start]
	long -= normal * (long @ normal)
	long /= np.linalg.norm(long)
	wide = np.cross(normal, long)
	total = sum(np.cross(p[f[i]] - p[f[0]], p[f[i + 1]] - p[f[0]]) @ (middle - np.asarray(inside, float)) for f in faces for i in range(1, len(f) - 1))
	if total < 0:
		faces = [f[::-1] for f in faces]
	flat = [(float((x - middle) @ long), float((x - middle) @ wide)) for x in p]
	part.add(p, faces, finish, [[flat[i] for i in f] for f in faces], name, smooth=False)


def fill(part, name, ring, finish, inside):
	# A ring in one plane closed over by cutting off its ears: right for a hollow one, whose rungs or fan would lie outside it
	p = np.asarray(ring, float)
	middle = p.mean(0)
	normal = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	normal /= np.linalg.norm(normal)
	long = p[np.linalg.norm(p - middle, axis=1).argmax()] - middle
	long -= normal * (long @ normal)
	long /= np.linalg.norm(long)
	q = np.stack([(p - middle) @ long, (p - middle) @ np.cross(normal, long)], 1)
	turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	left = [i for i in range(len(p)) if np.linalg.norm(p[i] - p[i - 1]) > 1e-9]
	faces = []
	while len(left) > 3:
		best = None
		for k in range(len(left)):
			a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
			if turn(q[a], q[b], q[c]) <= 1e-14:
				continue
			if any(turn(q[a], q[b], q[i]) > -1e-14 and turn(q[b], q[c], q[i]) > -1e-14 and turn(q[c], q[a], q[i]) > -1e-14 for i in left if i not in (a, b, c)):
				continue
			reach = float(np.linalg.norm(q[a] - q[c]))      # the shortest cut first: even triangles
			if best is None or reach < best[0]:
				best = reach, k, [a, b, c]
		if best is None:
			raise RuntimeError(f"{name}: the ring crosses itself")
		faces.append(best[2])
		left.pop(best[1])
	faces.append(left)
	if normal @ (middle - np.asarray(inside, float)) < 0:
		faces = [f[::-1] for f in faces]
	part.add(p, faces, finish, [[tuple(map(float, q[i])) for i in f] for f in faces], name, smooth=False)


def bridge(part, name, select, along, across, finish, outward):
	# Shuts the slot a cut leaves in a thin body: its open edges whose points
	# select(points) holds, in two chains either side of `across`, joined by
	# faces looking `outward`
	v = np.array(part.vertices)
	along, across, outward = (np.asarray(x, float) for x in (along, across, outward))
	points, order, whole = {}, {}, []
	for chain, closed in rims(part):
		ring = chain + chain[:1] if closed else chain
		held = select(v[ring])
		if any(held):
			whole.append(chain if closed and all(held) else None)
		# Points at one place along come in the order the edge runs through them, going along; where it turns back, at either end, from the middle out or in to it
		place = [round(float(x), 6) for x in v[chain] @ along]
		n, start = len(chain), next((i for i in range(len(chain)) if place[i] != place[i - 1]), 0)
		i = start
		while i < start + n:
			j = i
			while j + 1 < start + n and place[(j + 1) % n] == place[i % n]:
				j += 1
			before, here, after = place[(i - 1) % n], place[i % n], place[(j + 1) % n]
			for k in range(i, j + 1):
				off = abs(k - (i + j) / 2)
				order[chain[k % n]] = k - i if before < here < after else j - k if before > here > after else off if before > here else -off
			i = j + 1
		for i in range(len(ring) - 1):
			if held[i] and held[i + 1]:
				points[ring[i]], points[ring[i + 1]] = v[ring[i]], v[ring[i + 1]]
	if len(points) < 4:
		raise ValueError(f"{name}: no open edge to bridge")
	keys = sorted(points, key=lambda k: (round(float(points[k] @ along), 6), order[k]))
	p = np.array([points[k] for k in keys])
	t = p @ along
	# the middle between the two chains, from the widest pair at each place along
	w = p @ across
	middle = np.array([(w[np.abs(t - x) <= max(np.ptp(t) / len(t) * 3, 1e-6)].max() + w[np.abs(t - x) <= max(np.ptp(t) / len(t) * 3, 1e-6)].min()) / 2 for x in t])
	ends = {0, len(t) - 1}
	one = [i for i in range(len(t)) if w[i] >= middle[i] or i in ends]
	two = [i for i in range(len(t)) if w[i] < middle[i] or i in ends]
	if len(whole) == 1 and whole[0]:      # one closed edge: its two sides are the two ways round it
		at = {k: i for i, k in enumerate(keys)}
		ring = [at[k] for k in whole[0]]
		ring = ring[ring.index(0) :] + ring[: ring.index(0)]
		far = ring.index(len(t) - 1)
		one, two = ring[: far + 1], [0] + ring[far:][::-1]
		if w[one].mean() < w[two].mean():
			one, two = two, one
	faces, i, j = [], 0, 0
	while i < len(one) - 1 or j < len(two) - 1:
		if j == len(two) - 1 or (i < len(one) - 1 and t[one[i + 1]] <= t[two[j + 1]]):
			f = [one[i], one[i + 1], two[j]]
			i += 1
		else:
			f = [one[i], two[j + 1], two[j]]
			j += 1
		if len(set(f)) == 3:
			faces.append(f)
	total = sum(np.cross(p[f[1]] - p[f[0]], p[f[2]] - p[f[0]]) for f in faces) @ outward
	if total < 0:
		faces = [f[::-1] for f in faces]
	flat = [(float(a), float(b)) for a, b in zip(t, w)]
	part.add(p, faces, finish, [[flat[k] for k in f] for f in faces], name, smooth=False)


def stitched(part, reach=3e-5):
	# Open corners lying on another face's open edge put into that edge, so a cut
	# leaves no crack beside it
	v, name = np.array(part.vertices), welded(part).tolist()
	count = {}
	for f in part.faces:
		r = [name[i] for i in f]
		for a, b in zip(r, r[1:] + r[:1]):
			count[(a, b)] = count.get((a, b), 0) + 1
	open_ = {e for e, n in count.items() if e[0] != e[1] and n > count.get(e[::-1], 0)}
	if not open_:
		return part
	corners = np.array(sorted({i for e in open_ for i in e}))
	cell = 0.25
	boxes = {}
	for i in corners.tolist():
		boxes.setdefault(tuple(np.floor(v[i] / cell).astype(int)), []).append(i)
	out, added = joining(part), 0
	for k, f in enumerate(part.faces):
		ring, flat = [], []
		for i in range(len(f)):
			a, b = f[i], f[(i + 1) % len(f)]
			ring.append(a)
			flat.append(part.flat[k][i])
			if (name[a], name[b]) not in open_:
				continue
			p, q = v[a], v[b]
			d = q - p
			length = np.linalg.norm(d)
			low, high = np.floor((np.minimum(p, q) - reach) / cell).astype(int), np.floor((np.maximum(p, q) + reach) / cell).astype(int)
			near = [n for x in range(low[0], high[0] + 1) for y in range(low[1], high[1] + 1) for z in range(low[2], high[2] + 1) for n in boxes.get((x, y, z), ())]
			if not near:
				continue
			w = v[near] - p
			t = w @ d / length**2
			off = np.linalg.norm(w - t[:, None] * d, axis=1)
			for j in sorted((j for j in range(len(near)) if off[j] < reach and reach < t[j] * length < length - reach), key=lambda j: t[j]):
				one, two = np.asarray(part.flat[k][i], float), np.asarray(part.flat[k][(i + 1) % len(f)], float)
				ring.append(near[j])
				flat.append(tuple(one + (two - one) * t[j]))
				added += 1
		out.faces[k], out.flat[k] = ring, flat
	return out


def loops(names):
	# The simple loops a ring of names holds, each a list of places in it: one
	# that comes back to a name is parted there, a run out and back dropped
	parts, open_ = [list(range(len(names)))], []
	while parts:
		ring, seen = parts.pop(), {}
		for at, i in enumerate(ring):
			first = seen.setdefault(names[i], at)
			if first != at:
				parts += [ring[first:at], ring[:first] + ring[at:]]
				break
		else:
			if len(ring) > 2:
				open_.append(ring)
	return sorted(open_)


def simple(part):
	# No face over one corner twice, which Blender's clean-ups crash on
	name, out = welded(part).tolist(), Part()
	out.vertices = part.vertices
	for f, *rest, flat, smooth in zip(part.faces, part.finishes, part.islands, part.copies, part.flat, part.smooth):
		names = [name[i] for i in f]
		for ring in [range(len(f))] if len(set(names)) == len(f) else loops(names):
			out.faces.append([f[i] for i in ring])
			out.flat.append([flat[i] for i in ring])
			for kept, value in zip((out.finishes, out.islands, out.copies), rest):
				kept.append(value)
			out.smooth.append(smooth)
	return out
