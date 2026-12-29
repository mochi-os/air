# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125 build's groundwork (build.py): simple solids given in the
# aircraft's own millimetres (X aft, Y starboard, Z up), and what turns them
# into Blender's nodes. A mesh is (vertices, faces) or (vertices, faces, a
# material a face, None for the node's own).
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ORIGIN = (3320.0, 0.0, 1500.0)   # the engine frame's origin (the plan's Contract, Frame)


def at(point):
	# Blender's axes (x forward, y port, z up), metres, from the aircraft's own
	return Vector(((ORIGIN[0] - point[0]) / 1000, (ORIGIN[1] - point[1]) / 1000, (point[2] - ORIGIN[2]) / 1000))


def along(direction):
	return Vector((-direction[0], -direction[1], direction[2])).normalized()


def exported(vector):
	# A point or direction of Blender's in the engine's frame (x forward, y up, z starboard)
	return [round(vector.x, 5), round(vector.z, 5), round(-vector.y, 5)]


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def across(direction):
	# Two directions square to one another and to `direction`, right-handed with it
	d = unit(direction)
	side = np.cross((0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0), d)
	side = unit(side)
	return side, np.cross(d, side)


def curve(points, count):
	# A smooth curve through the points (centripetal Catmull-Rom), `count` points evenly along it
	p = np.asarray(points, float)
	p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	fine = []
	for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
		t0 = 0
		t1 = t0 + max(np.linalg.norm(b - a), 1e-9) ** 0.5
		t2 = t1 + max(np.linalg.norm(c - b), 1e-9) ** 0.5
		t3 = t2 + max(np.linalg.norm(d - c), 1e-9) ** 0.5
		for t in np.linspace(t1, t2, 24, endpoint=False):
			e, f, g = (a * (t1 - t) + b * (t - t0)) / (t1 - t0), (b * (t2 - t) + c * (t - t1)) / (t2 - t1), (c * (t3 - t) + d * (t - t2)) / (t3 - t2)
			h, i = (e * (t2 - t) + f * (t - t0)) / (t2 - t0), (f * (t3 - t) + g * (t - t1)) / (t3 - t1)
			fine.append((h * (t2 - t) + i * (t - t1)) / (t2 - t1))
	fine = np.array(fine + [p[-2]])
	run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))]
	return np.stack([np.interp(np.linspace(0, run[-1], count), run, fine[:, k]) for k in range(fine.shape[1])], 1)


def merge(*pieces):
	vertices, faces, paints = [], [], []
	for piece in pieces:
		if not piece:
			continue
		base = len(vertices)
		vertices += [tuple(v) for v in piece[0]]
		faces += [tuple(base + i for i in f) for f in piece[1]]
		paints += list(piece[2]) if len(piece) > 2 else [None] * len(piece[1])
	return vertices, faces, paints


def painted(piece, name):
	return piece[0], piece[1], [name] * len(piece[1])


def mirrored(piece):
	# The other side's twin
	return [(v[0], -v[1], v[2]) for v in piece[0]], [tuple(reversed(f)) for f in piece[1]], *(piece[2:])


def outward(piece):
	# One closed solid with its faces turned out, by its signed volume
	v = np.asarray(piece[0], float)
	v = v - v.mean(0)
	volume = sum(float(v[f[0]] @ np.cross(v[f[k]], v[f[k + 1]])) for f in piece[1] for k in range(1, len(f) - 1))
	return piece if volume > 0 else (piece[0], [tuple(reversed(f)) for f in piece[1]], *piece[2:])


def loft(rings, caps=(True, True), closed=True):
	# Rings of equal length joined one to the next; closed rings run round
	rings = [np.asarray(r, float) for r in rings]
	n = len(rings[0])
	vertices = [tuple(v) for r in rings for v in r]
	faces = []
	for i in range(len(rings) - 1):
		for j in range(n if closed else n - 1):
			k = (j + 1) % n
			faces.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
	if closed and caps[0]:
		faces.append(tuple(reversed(range(n))))
	if closed and caps[1]:
		faces.append(tuple((len(rings) - 1) * n + j for j in range(n)))
	return vertices, faces


def tube(points, radius, sides=12, caps=(True, True), flat=1.0, up=None):
	# A round tube along a line of points, `radius` one number or one a point;
	# `flat` squashes it along `up`, the direction its frame starts from
	p = np.asarray(points, float)
	radius = np.broadcast_to(np.asarray(radius, float), len(p))
	t = np.gradient(p, axis=0)
	t /= np.linalg.norm(t, axis=1)[:, None]
	normal = np.asarray(up, float) if up is not None else across(t[0])[1]
	rings = []
	for q, d, r in zip(p, t, radius):
		normal = unit(normal - d * (normal @ d))
		side = np.cross(d, normal)
		a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
		rings.append(q + r * (np.cos(a)[:, None] * side + np.sin(a)[:, None] * normal * flat))
	return loft(rings, caps)


def rod(a, b, radius, end=None, sides=12, caps=(True, True)):
	return tube([a, b], [radius, radius if end is None else end], sides, caps)


def turned(profile, origin, axis, sides=32, caps=(True, True)):
	# A body of revolution: profile points (radius, height along the axis)
	side, up = across(axis)
	d, o = unit(axis), np.asarray(origin, float)
	a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
	return loft([o + d * h + max(r, 0.01) * (np.cos(a)[:, None] * side + np.sin(a)[:, None] * up) for r, h in profile], caps)


def box(middle, size, frame=None, bevel=0.0):
	# A block, its size along the frame's three directions (the aircraft's own unless given)
	f = np.eye(3) if frame is None else np.array([unit(v) for v in frame])
	x, y, z = np.asarray(size, float) / 2
	if not bevel:
		outline = [(-x, -y), (x, -y), (x, y), (-x, y)]
		return prism(outline, z * 2, middle, f)
	b = min(bevel, x * 0.9, y * 0.9, z * 0.9)
	rings = []
	for height, inset in ((-z, b), (-z + b, 0), (z - b, 0), (z, b)):
		u, v = x - inset, y - inset
		c = min(b, u, v)
		outline = [(-u + c, -v), (u - c, -v), (u, -v + c), (u, v - c), (u - c, v), (-u + c, v), (-u, v - c), (-u, -v + c)]
		rings.append([np.asarray(middle, float) + f[0] * p + f[1] * q + f[2] * height for p, q in outline])
	return loft(rings)


def prism(outline, depth, middle=(0, 0, 0), frame=None):
	# A flat outline (first two directions of the frame) `depth` thick about the middle
	f = np.eye(3) if frame is None else np.array([unit(v) for v in frame])
	m = np.asarray(middle, float)
	return loft([[m + f[0] * p + f[1] * q + f[2] * h for p, q in outline] for h in (-depth / 2, depth / 2)])


def circle(radius, count=16, middle=(0, 0)):
	return [(middle[0] + radius * math.cos(2 * math.pi * i / count), middle[1] + radius * math.sin(2 * math.pi * i / count)) for i in range(count)]


def rounded_outline(width, height, radius, steps=4):
	# A rectangle about the origin with round corners
	out = []
	for cx, cy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
		for i in range(steps + 1):
			a = math.radians(start + 90 * i / steps)
			out.append((cx * (width / 2 - radius) + radius * math.cos(a), cy * (height / 2 - radius) + radius * math.sin(a)))
	return out


def sealed(bm):
	# A bmesh's closed islands, each a list of faces (after the F/A-18C's)
	seen, out = set(), []
	for start in bm.faces:
		if start in seen:
			continue
		island, stack, closed = [], [start], True
		seen.add(start)
		while stack:
			f = stack.pop()
			island.append(f)
			for e in f.edges:
				if len(e.link_faces) != 2:
					closed = False
				for g in e.link_faces:
					if g not in seen:
						seen.add(g)
						stack.append(g)
		if closed:
			out.append(island)
	return out


def enclosure(faces):
	middle = sum((v.co for f in faces for v in f.verts), Vector()) / sum(len(f.verts) for f in faces)
	volume = 0.0
	for f in faces:
		corners = [v.co - middle for v in f.verts]
		for i in range(1, len(corners) - 1):
			volume += corners[0].dot(corners[i].cross(corners[i + 1])) / 6
	return volume


def tidy(data, recalculate=True, sharp=35):
	# Welds coincident vertices, turns every closed island outward by the volume
	# it encloses, and shades smooth but for edges sharper than `sharp` degrees
	bm = bmesh.new()
	bm.from_mesh(data)
	bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
	bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
	if recalculate:
		bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
	for faces in sealed(bm):
		if enclosure(faces) < 0:
			bmesh.ops.reverse_faces(bm, faces=faces)
	bm.to_mesh(data)
	bm.free()
	data.shade_smooth()
	data.set_sharp_from_angle(angle=math.radians(sharp))
