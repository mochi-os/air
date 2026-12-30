# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Cuts outlines into the H125's skin (build.py). Each outline is laid flat
# along the direction its stretch of skin faces; every face it crosses is cut
# along it, so a window's edge, a door's gap or a seam runs exactly where it
# was measured and not along the loft's rings. Millimetres, the aircraft's own
# frame.

import bmesh
import numpy as np
from mathutils import Vector


class Flat:
	# The plane an outline is laid on: `facing` the way the skin faces there
	# (outward), or the outline's own best plane turned to `facing`
	def __init__(self, points, facing=None):
		p = np.asarray(points, float)
		self.middle = p.mean(0)
		if facing is None:
			q = p - self.middle
			area = np.cross(q, np.roll(q, -1, 0)).sum(0)
			facing = area if np.linalg.norm(area) > 1 else np.linalg.svd(q)[2][2]
			outward = self.middle * (0, 1, 1) - (0, 0, 1450)
			facing = facing if facing @ outward > 0 else -np.asarray(facing)
		self.n = np.asarray(facing, float) / np.linalg.norm(facing)
		up = np.array((0, 0, 1.0)) if abs(self.n[2]) < 0.9 else np.array((1.0, 0, 0))
		self.u = np.cross(up, self.n)
		self.u /= np.linalg.norm(self.u)
		self.v = np.cross(self.n, self.u)

	def lay(self, points):
		q = np.asarray(points, float) - self.middle
		return np.stack([q @ self.u, q @ self.v], -1)

	def lift(self, points):
		# Places on the plane back in the aircraft's frame
		q = np.asarray(points, float)
		return self.middle + q[:, :1] * self.u + q[:, 1:] * self.v

	def depth(self, points):
		return (np.asarray(points, float) - self.middle) @ self.n


def signed_area(polygon):
	x, y = np.asarray(polygon, float).T
	return 0.5 * (x * np.roll(y, -1) - np.roll(x, -1) * y).sum()


def inside(polygon, points):
	# Which points a closed flat outline holds (even-odd)
	p = np.asarray(polygon, float)
	q = np.roll(p, -1, 0)
	points = np.atleast_2d(points)
	out = np.zeros(len(points), bool)
	for a, b in zip(p, q):
		cross = (a[1] > points[:, 1]) != (b[1] > points[:, 1])
		if cross.any():
			at = (b[0] - a[0]) * (points[:, 1] - a[1]) / ((b[1] - a[1]) or 1e-12) + a[0]
			out ^= cross & (points[:, 0] < at)
	return out


def grown(polygon, by):
	# A closed flat outline moved outward by `by` (inward if negative), each
	# corner along its two sides' bisector
	p = np.asarray(polygon, float)
	if signed_area(p) < 0:
		return grown(p[::-1], by)[::-1]
	d = np.roll(p, -1, 0) - p
	d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
	n = np.stack([d[:, 1], -d[:, 0]], 1)
	m = n + np.roll(n, 1, 0)
	m /= np.maximum(np.linalg.norm(m, axis=1), 1e-9)[:, None]
	return p + m * (by / np.maximum((m * n).sum(1), 0.5))[:, None]


def single(polygon):
	# A closed flat outline without the loops it makes where it crosses itself, as one moved in by more than a corner's
	# own radius does there
	p = np.asarray(polygon, float)
	i, j = np.triu_indices(len(p), 2)
	a, d = p, np.roll(p, -1, 0) - p
	across = d[i, 0] * d[j, 1] - d[i, 1] * d[j, 0]
	between = a[j] - a[i]
	with np.errstate(divide="ignore", invalid="ignore"):
		s = (between[:, 0] * d[j, 1] - between[:, 1] * d[j, 0]) / across
		t = (between[:, 0] * d[i, 1] - between[:, 1] * d[i, 0]) / across
	meet = np.flatnonzero((s > 0) & (s < 1) & (t > 0) & (t < 1))
	if not len(meet):
		return p
	i, j, at = i[meet[0]], j[meet[0]], a[i[meet[0]]] + d[i[meet[0]]] * s[meet[0]]
	return single(max(np.vstack([at, p[i + 1:j + 1]]), np.vstack([p[:i + 1], at, p[j + 1:]]), key=lambda q: abs(signed_area(q))))


def ribbon(line, half):
	# An open flat line given a width: the closed outline round it
	p = np.asarray(line, float)
	d = np.gradient(p, axis=0)
	d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
	n = np.stack([-d[:, 1], d[:, 0]], 1) * half
	return np.vstack([p + n, (p - n)[::-1]])


class Cutter:
	def __init__(self, vertices, faces):
		self.bm = bmesh.new()
		made = [self.bm.verts.new(v) for v in vertices]
		for f in faces:
			self.bm.faces.new([made[i] for i in f])
		self.part = self.bm.faces.layers.string.new("part")
		self.paint = self.bm.faces.layers.string.new("paint")
		self.bm.normal_update()

	def near(self, flat, polygon, reach, margin=5.0):
		# The faces under an outline's box that look the way it does, no
		# further than `reach` from its plane
		low, high = polygon.min(0) - margin, polygon.max(0) + margin
		out = []
		for f in self.bm.faces:
			c = f.calc_center_median()
			if f.normal.dot(Vector(flat.n)) < 0.05 or abs((c - Vector(flat.middle)).dot(Vector(flat.n))) > reach:
				continue
			laid = flat.lay([v.co for v in f.verts])
			if (laid.max(0) >= low).all() and (laid.min(0) <= high).all():
				out.append(f)
		return out

	def cut(self, flat, polygon, reach=400.0, faces=None):
		# Cuts every face the closed outline crosses along each of its sides
		p = np.asarray(polygon, float)
		# faces are kept in the order found, never in a set's: Blender's hash by
		# their address, so a set would order the mesh afresh on every run
		faces = dict.fromkeys(self.near(flat, p, reach) if faces is None else faces)
		boxes = {f: self.box(flat, f) for f in faces}
		for a, b in zip(p, np.roll(p, -1, 0)):
			side = b - a
			length = np.linalg.norm(side)
			if length < 1e-6:
				continue
			t = side / length
			n = np.array([-t[1], t[0]])
			low, high = np.minimum(a, b) - 1e-3, np.maximum(a, b) + 1e-3
			chosen = []
			for f, (corners, bottom, top) in boxes.items():
				if top[0] < low[0] or bottom[0] > high[0] or top[1] < low[1] or bottom[1] > high[1]:
					continue
				across, run = (corners - a) @ n, (corners - a) @ t
				if across.max() < 1e-3 or across.min() > -1e-3:
					continue
				# where the side's own line runs through the face, against the side's length
				s = []
				for i in range(len(across)):
					j = (i + 1) % len(across)
					if (across[i] > 0) != (across[j] > 0):
						k = across[i] / (across[i] - across[j])
						s.append(run[i] + k * (run[j] - run[i]))
				if s and max(s) > 1e-3 and min(s) < length - 1e-3:
					chosen.append(f)
			if not chosen:
				continue
			normal = flat.u * n[0] + flat.v * n[1]
			point = flat.middle + flat.u * a[0] + flat.v * a[1]
			geometry = list(dict.fromkeys(x for f in chosen for x in (f, *f.edges, *f.verts)))
			result = bmesh.ops.bisect_plane(self.bm, geom=geometry, dist=1e-3, plane_co=point, plane_no=normal)
			touched = dict.fromkeys([*chosen, *(g for g in result["geom"] if isinstance(g, bmesh.types.BMFace))])
			for x in result["geom_cut"]:
				touched.update(dict.fromkeys(x.link_faces))
			for f in touched:
				if f.is_valid:
					boxes[f] = self.box(flat, f)
		return [f for f in boxes if f.is_valid]

	@staticmethod
	def box(flat, face):
		corners = flat.lay([v.co for v in face.verts])
		return corners, corners.min(0), corners.max(0)

	def within(self, flat, polygon, faces):
		faces = list(faces)
		if not faces:
			return []
		held = inside(polygon, flat.lay([f.calc_center_median() for f in faces]))
		return [f for f, h in zip(faces, held) if h]

	def mark(self, faces, part=None, paint=None):
		for f in faces:
			if part is not None:
				f[self.part] = part.encode()
			if paint is not None:
				f[self.paint] = paint.encode()

	def region(self, outline, facing=None, part=None, paint=None, grow=0.0, reach=400.0):
		# Cuts a closed outline out and marks what it holds; returns its faces
		flat = Flat(outline, facing)
		polygon = flat.lay(outline)
		if grow:
			polygon = grown(polygon, grow)
		faces = self.within(flat, polygon, self.cut(flat, polygon, reach))
		if not faces:
			raise RuntimeError(f"an outline cut nothing: part {part}, paint {paint}, about {flat.middle.round()}")
		self.mark(faces, part, paint)
		return faces

	def band(self, outline, facing=None, inner=0.0, outer=0.0, part=None, paint=None, reach=400.0, clear=None):
		# The strip between an outline moved out by `outer` and in by `inner`, or another, `clear`, moved in
		flat = Flat(outline, facing)
		polygon = flat.lay(outline)
		wide, narrow = grown(polygon, outer), single(grown(polygon if clear is None else flat.lay(clear), -inner))
		faces = self.cut(flat, wide, reach)
		faces = self.cut(flat, narrow, reach, faces)
		held = self.within(flat, wide, faces)
		core = self.within(flat, narrow, held)
		inner_faces = set(core)
		strip = [f for f in held if f not in inner_faces]
		if not strip:
			raise RuntimeError(f"a band cut nothing: part {part}, paint {paint}")
		self.mark(strip, part, paint)
		return strip, core

	def seam(self, line, facing=None, half=1.5, paint="seam", reach=400.0):
		flat = Flat(line, facing)
		return self.region(np.asarray(line, float), flat.n, None, paint, 0.0, reach) if half <= 0 else self._seam(flat, line, half, paint, reach)

	def _seam(self, flat, line, half, paint, reach):
		polygon = ribbon(flat.lay(line), half)
		faces = self.within(flat, polygon, self.cut(flat, polygon, reach))
		if not faces:
			raise RuntimeError(f"a seam cut nothing about {flat.middle.round()}")
		self.mark(faces, None, paint)
		return faces

	def ring_seam(self, station, low, high, half=1.5, paint="seam", bounds=None):
		# A seam square across the body at a station, between two heights
		faces = [f for f in self.bm.faces if min(v.co.x for v in f.verts) < station + half and max(v.co.x for v in f.verts) > station - half]
		for x in (station - half, station + half):
			geometry = list(dict.fromkeys(g for f in faces if f.is_valid for g in (f, *f.edges, *f.verts)))
			result = bmesh.ops.bisect_plane(self.bm, geom=geometry, dist=1e-3, plane_co=(x, 0, 0), plane_no=(1, 0, 0))
			faces = [f for f in dict.fromkeys([*faces, *(g for g in result["geom"] if isinstance(g, bmesh.types.BMFace))]) if f.is_valid]
		held = []
		for f in faces:
			c = f.calc_center_median()
			if abs(c.x - station) < half and low < c.z < high and (bounds is None or bounds(c)):
				held.append(f)
		self.mark(held, None, paint)
		return held

	def taken(self, part=None):
		# A part's faces as a mesh (vertices, faces, paints), with the name of
		# each vertex's place on the skin so that edges can be found again. The
		# faces' order and each one's first corner are settled by coordinates,
		# to a hundredth of a millimetre: Blender's own order hangs on the last
		# bit of what was cut, and so would this one if it read them whole,
		# and one processor rounds that bit unlike another. The places
		# themselves are kept whole, or slivers would lose their area
		found = []
		for f in self.bm.faces:
			if f[self.part].decode() == (part or ""):
				places = [tuple(round(c, 2) + 0.0 for c in v.co) for v in f.verts]
				# a quad only turns half way, which keeps the diagonal it is split along
				first = min((0, 2) if len(places) == 4 else range(len(places)), key=places.__getitem__)
				found.append((places[first:] + places[:first], f[self.paint].decode(), [*f.verts][first:] + [*f.verts][:first]))
		found.sort(key=lambda face: face[:2])
		index, vertices, out, paints = {}, [], [], []
		for _, paint, corners in found:
			for v in corners:
				if v not in index:
					index[v] = len(vertices)
					vertices.append(tuple(v.co))
			out.append(tuple(index[v] for v in corners))
			paints.append(paint or None)
		return vertices, out, paints


def rims(faces):
	# The open edges of a set of faces, joined into loops of vertex numbers,
	# each running the way its faces do
	count, onward = {}, {}
	for f in faces:
		for a, b in zip(f, f[1:] + f[:1]):
			count[(a, b)] = count.get((a, b), 0) + 1
	for a, b in count:
		if (b, a) not in count:
			onward.setdefault(a, []).append(b)
	loops = []
	while onward:
		start = min(onward)
		loop, at = [start], start
		while True:
			after = onward[at].pop()
			if not onward[at]:
				del onward[at]
			if after == start or after not in onward:
				break
			loop.append(after)
			at = after
		loops.append(loop)
	return loops


def smooth_normals(vertices, faces):
	n = np.zeros((len(vertices), 3))
	p = np.asarray(vertices, float)
	for f in faces:
		q = p[list(f)]
		a = np.cross(q - q[0], np.roll(q, -1, 0) - q[0]).sum(0)
		n[list(f)] += a
	return n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]


def flanged(piece, depth, paint, chosen=None, inward=None):
	# A skin piece with a wall turned in along its open edges, `depth` deep;
	# `chosen` picks the loops (by their points), `inward` gives a direction
	vertices, faces, paints = piece
	n = smooth_normals(vertices, faces)
	vertices, faces, paints = list(vertices), list(faces), list(paints)
	for loop in rims(piece[1]):
		points = np.array([vertices[i] for i in loop])
		if chosen is not None and not chosen(points):
			continue
		base = len(vertices)
		for i in loop:
			d = -n[i] if inward is None else np.asarray(inward(np.array(vertices[i]), n[i]), float)
			vertices.append(tuple(np.array(vertices[i]) + d * depth))
		m = len(loop)
		for k in range(m):
			a, b = loop[k], loop[(k + 1) % m]
			faces.append((b, a, base + k, base + (k + 1) % m))
			paints.append(paint)
	return vertices, faces, paints


def thickened(piece, depth, paint, glass=("glass", "tinted"), chosen=None, facing=None):
	# A skin piece made a panel: its inner side `depth` in (a number, or what gives one for each place) and its edges walled,
	# the inside in `paint` (a name, or what gives one for a face's middle); glass keeps its own single sheet. `chosen` picks,
	# by a face's middle, which faces get an inner side. `facing` gives the way the
	# skin itself faces at places on it: the slivers an outline's cut leaves turn
	# this way and that, and an edge set in along their own normals comes out ragged
	vertices, faces, paints = piece
	solid = [i for i, p in enumerate(paints) if p not in glass]
	finish = lambda corners: paint(np.mean(corners, axis=0)) if callable(paint) else paint
	n = smooth_normals(vertices, faces) if facing is None else facing(np.asarray(vertices, float))
	out, all_faces, all_paints = list(vertices), list(faces), list(paints)
	backed = [i for i in solid if chosen is None or chosen(np.mean([vertices[v] for v in faces[i]], axis=0))]
	count = {}
	for i in solid:
		f = faces[i]
		for a, b in zip(f, f[1:] + f[:1]):
			count[(a, b)] = 1
	walls = [(a, b) for a, b in count if (b, a) not in count]
	used = sorted({v for i in backed for v in faces[i]} | {v for wall in walls for v in wall})
	inner = {v: len(out) + k for k, v in enumerate(used)}
	deep = depth(np.asarray(vertices, float)) if callable(depth) else np.full(len(vertices), float(depth))
	out += [tuple(np.array(vertices[v]) - n[v] * deep[v]) for v in used]
	for i in backed:
		all_faces.append(tuple(inner[v] for v in reversed(faces[i])))
		all_paints.append(finish([vertices[v] for v in faces[i]]))
	for a, b in walls:
		all_faces.append((b, a, inner[a], inner[b]))
		all_paints.append(finish([vertices[a], vertices[b]]))
	return out, all_faces, all_paints
