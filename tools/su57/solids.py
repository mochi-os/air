# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Closed bodies for the Su-57's gear and fittings, as patches (mesh.py) in the
# working frame: turned bodies, swept tubes, extruded plates and boxes, and a
# panel of skin given its thickness. Every face looks outward.
import math

import numpy as np

from mesh import convex, flat, tidy, unit


def square(axis):
	# Two directions square to an axis and to each other
	a = unit(axis)
	u = unit(np.cross(a, [0, 0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0, 0]))
	return u, np.cross(a, u)


def corners(p, n, flats):
	return np.concatenate([p, n, flats], 1)


def lathe(origin, axis, profile, columns=24, sharp=35.0, start=0.0):
	# A body turned about an axis: its profile as (distance along, radius), in either
	# direction round the solid, from the axis to the axis or closed on itself
	q = np.asarray(profile, float)
	loop = q[0, 1] > 1e-6 and q[-1, 1] > 1e-6
	ends = np.concatenate([q, q[:1]]) if loop else q
	ring = np.concatenate([ends, ends[:1]])
	lean = float((ring[:-1, 0] * ring[1:, 1] - ring[1:, 0] * ring[:-1, 1]).sum())
	if lean > 0:
		ends = ends[::-1]
	d = np.diff(ends, axis=0)
	size = np.linalg.norm(d, axis=1)
	d, ends = d[size > 1e-7], np.concatenate([ends[:1], ends[1:][size > 1e-7]])
	face = unit(np.stack([-d[:, 1], d[:, 0]], -1))   # each run's outward direction, (along, out)
	a = unit(axis)
	u, v = square(a)
	turn = start + np.linspace(0, 2 * math.pi, columns + 1)
	out = np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * v
	limit = math.cos(math.radians(sharp))
	faces, far = [], 0.0
	for i in range(len(d)):
		one, two = ends[i], ends[i + 1]
		near = [face[i], face[i]]
		for k, j in ((0, i - 1), (1, i + 1)):
			j = j % len(d) if loop else j
			if 0 <= j < len(d) and face[j] @ face[i] > limit:
				near[k] = unit(face[j] + face[i])
		step = float(np.linalg.norm(two - one))
		for c in range(columns):
			p, n, f = [], [], []
			for (t, r), m, e, s in ((one, near[0], c, far), (one, near[0], c + 1, far), (two, near[1], c + 1, far + step), (two, near[1], c, far + step)):
				p.append(np.asarray(origin, float) + a * t + out[e] * r)
				n.append(a * m[0] + out[e] * m[1])
				f.append(((e - columns / 2) / columns * 2 * math.pi * r, s))
			g = corners(np.array(p), np.array(n), np.array(f))
			w = np.cross(g[1, :3] - g[0, :3] + 1e-12, g[2, :3] - g[0, :3]) + np.cross(g[2, :3] - g[0, :3], g[3, :3] - g[0, :3])
			g = tidy(g if w @ g[:, 3:6].mean(0) > 0 else g[::-1])
			if g is not None:
				faces.append(g)
		far += step
	return faces


def rod(a, b, radius, end=None, columns=16, bevel=0.0):
	# A round bar between two points, tapering to `end`
	a, b = np.asarray(a, float), np.asarray(b, float)
	long, end = float(np.linalg.norm(b - a)), radius if end is None else end
	e = min(bevel, long / 3, radius * 0.9, end * 0.9)
	profile = [(0, 0), (0, radius - e), (e, radius), (long - e, end), (long, end - e), (long, 0)] if e else [(0, 0), (0, radius), (long, end), (long, 0)]
	return lathe(a, b - a, profile, columns)


def tube(path, radius, columns=10, ends=True):
	# A round tube along a path of points, its radius one number or one a point
	p = np.asarray(path, float)
	r = np.broadcast_to(np.asarray(radius, float), (len(p),))
	along = unit(np.gradient(p, axis=0))
	u, _ = square(along[0])
	rings, outs = [], []
	turn = np.linspace(0, 2 * math.pi, columns + 1)
	for k in range(len(p)):
		u = unit(u - along[k] * (u @ along[k]))
		out = np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * np.cross(along[k], u)
		rings.append(p[k] + out * r[k])
		outs.append(out)
	far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	faces = []
	for k in range(len(p) - 1):
		for c in range(columns):
			g = [np.concatenate([rings[i][j], outs[i][j], [turn[j] * r[i], far[i]]]) for i, j in ((k, c), (k, c + 1), (k + 1, c + 1), (k + 1, c))]
			f = tidy(np.array(g))
			if f is not None:
				faces.append(f)
	if ends:
		faces += flat(rings[0][:-1], -along[0]) + flat(rings[-1][:-1], along[-1])
	return faces


def smooth(points, count):
	# A path eased through its points (Catmull-Rom), at `count` places
	p = np.asarray(points, float)
	q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
	t = np.linspace(0, len(p) - 1 - 1e-9, count)
	i, f = t.astype(int), (t % 1)[:, None]
	a, b, c, d = q[i], q[i + 1], q[i + 2], q[i + 3]
	return 0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f**2 + (3 * b - a - 3 * c + d) * f**3)


def plate(outline, origin, u, v, thickness, bevel=0.0):
	# A flat outline, (along u, along v) from an origin, given a thickness either side
	q = np.asarray(outline, float)
	u, v = unit(u), unit(v)
	n = unit(np.cross(u, v))
	lay = lambda w, h: np.asarray(origin, float) + w[:, :1] * u + w[:, 1:] * v + n * h
	half = thickness / 2
	faces, small = [], q
	if bevel:
		m = q.mean(0)
		small = m + (q - m) * (1 - bevel / np.linalg.norm(q - m, axis=1).mean())
	for side in (1, -1):
		for c in convex(small):
			faces += flat(lay(np.array(c), side * half), side * n)
	low = half - bevel
	for i in range(len(q)):
		j = (i + 1) % len(q)
		e = q[j] - q[i]
		turned = 1 if (np.roll(q, -1, 0)[:, 1] * q[:, 0] - np.roll(q, -1, 0)[:, 0] * q[:, 1]).sum() > 0 else -1
		out = (u * e[1] - v * e[0]) * turned
		one, two = q[[i, j]], small[[i, j]]
		faces += flat(np.concatenate([lay(one, low), lay(one, -low)[::-1]]), out)
		if bevel:
			for side in (1, -1):
				faces += flat(np.concatenate([lay(one, side * low), lay(two, side * half)[::-1]]), out + side * n)
	return faces


def box(middle, sizes, u=(1, 0, 0), v=(0, 1, 0), bevel=0.0):
	# A box about its middle: its sizes along u, v and square to both
	a, b, c = sizes
	return plate([(-a / 2, -b / 2), (a / 2, -b / 2), (a / 2, b / 2), (-a / 2, b / 2)], middle, u, v, c, bevel)


# --- panels of skin ----------------------------------------------------------------
def rim(faces, seams=()):
	# The edges only one face of a patch has, each as its two corners in that face's
	# own direction. seams: planes (axis, value) two patches meet on with corners of
	# their own, where neither has an edge
	key = lambda p: tuple(np.round(p[:3], 5))
	seen = {}
	for f in faces:
		for a, b in zip(f, np.roll(f, -1, 0)):
			one, two = key(a), key(b)
			if one == two:
				continue
			if (two, one) in seen:
				del seen[(two, one)]
			else:
				seen[(one, two)] = (a, b)
	on = lambda a, b: any(abs(a[k] - v) < 1e-4 and abs(b[k] - v) < 1e-4 for k, v in seams)
	return [(a, b) for a, b in seen.values() if not on(a, b)]


def inward(faces, depth):
	# A patch's own back, a depth inside it and facing in
	out = []
	for f in faces:
		g = f[::-1].copy()
		g[:, :3] -= g[:, 3:6] * depth
		g[:, 3:6] *= -1
		out.append(g)
	return out


def edges(faces, depth, turned=False, seams=()):
	# The walls round a patch, from its face to a depth inside: a panel's own sides, or, turned, the sides of the hole it leaves
	out = []
	for a, b in rim(faces, seams):
		p = np.array([a[:3], b[:3], b[:3] - b[3:6] * depth, a[:3] - a[3:6] * depth])
		n = np.cross(b[:3] - a[:3], (a[3:6] + b[3:6]) / 2)
		if np.linalg.norm(n) > 1e-9:
			out += flat(p, -n if turned else n)
	return out
