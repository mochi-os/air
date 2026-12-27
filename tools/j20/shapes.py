# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The solids the fittings are made of: tubes, turned bodies, plates, blocks and
# wheels. Places are in the measuring frame (metres aft of the nose tip, up, out); each builder is
# made for one side of the jet, `side` turning a starboard part to port.
import math

import numpy as np

import mesh

ORIGIN = 12.4


def inset(outline, by):
	# An outline (N, 2) drawn in by a distance along its corners' own bisectors
	p = np.asarray(outline, float)
	before, after_ = p - np.roll(p, 1, 0), np.roll(p, -1, 0) - p
	area = (p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]).sum()
	normal = lambda d: np.stack([-d[:, 1], d[:, 0]], -1) / np.maximum(np.hypot(*d.T), 1e-9)[:, None] * np.sign(area)
	a, b = normal(before), normal(after_)
	m = a + b
	return p + m * by / np.maximum((m * m).sum(1) / 2, 0.5)[:, None]


def rounded(outline, times=2):
	# An outline with its corners cut, and cut again
	p = np.asarray(outline, float)
	for _ in range(times):
		q = np.roll(p, -1, 0)
		p = np.stack([p * 0.75 + q * 0.25, p * 0.25 + q * 0.75], 1).reshape(-1, p.shape[1])
	return p


def across(d):
	# Two directions square to one
	d = np.asarray(d, float) / np.linalg.norm(d)
	a = np.cross(d, [0, 1, 0]) if abs(d[1]) < 0.9 else np.cross(d, [1, 0, 0])
	a /= np.linalg.norm(a)
	return a, np.cross(d, a)


class Maker:
	# Adds solids to one part, drawn as the starboard one. move: a (3x3, offset)
	# applied to every point, as a leg's stowing is, before a port part is turned about
	def __init__(self, part, side=1, move=None):
		self.part, self.side, self.move, self.count = part, side, move, 0

	def place(self, p):
		p = np.asarray(p, float)
		if self.move is not None:
			p = p @ self.move[0].T + self.move[1]
		p = p * [1, 1, self.side]
		return np.stack([ORIGIN - p[..., 0], -p[..., 2], p[..., 1]], -1)

	def name(self, name):
		self.count += 1
		return f"{name}.{self.count}.{'l' if self.side < 0 else 'r'}"

	def rings(self, name, rings, finish, ends=(True, True), smooth=True, inward=False, tip=None, recess=None):
		# recess: the finish at the bottom, where the last rings turn back into the solid
		rings, name = np.asarray(rings, float), self.name(name)
		mesh.loft(self.part, name, self.place(rings), finish, closed=True, smooth=smooth, inward=inward)
		wear = finish if isinstance(finish, str) else None
		middles = rings.mean(1)
		for k, i in enumerate((0, -1)):
			if ends[k]:
				# the nearest ring that lies off the end's own plane tells which way is in
				n = np.cross(rings[i] - middles[i], np.roll(rings[i], -1, 0) - middles[i]).sum(0)
				off = np.abs((middles - middles[i]) @ n / np.linalg.norm(n)) > 1e-5
				order = range(len(rings)) if i == 0 else range(len(rings) - 1, -1, -1)
				other = next((j for j in order if off[j]), 1 if i == 0 else -2)
				sunk = recess and k == 1
				inside = rings[i].mean(0) * 2 - rings[other].mean(0) if sunk else rings[other].mean(0)
				mesh.cap(self.part, f"{name}.end{k}", self.place(rings[i]), recess if sunk else tip or wear or finish(0 if i == 0 else len(rings) - 2, 0), self.place(inside))

	def tube(self, name, points, radii, finish, sides=14, ends=(True, True)):
		# Round, along a line of points; radii one or each point's own
		p = np.asarray(points, float)
		radii = np.broadcast_to(np.asarray(radii, float), len(p))
		run = np.gradient(p, axis=0) if len(p) > 2 else np.repeat([p[1] - p[0]], 2, 0)
		a, _ = across(run[0])
		t, out = np.arange(sides) * 2 * math.pi / sides, []
		for q, d, r in zip(p, run, radii):
			d = d / np.linalg.norm(d)
			a = a - d * (a @ d)
			a /= np.linalg.norm(a)
			b = np.cross(d, a)
			out.append(q + r * (np.cos(t)[:, None] * a + np.sin(t)[:, None] * b))
		self.rings(name, out, finish, ends)

	def turned(self, name, centre, axis, profile, finish, sides=24, ends=(True, True), recess=None):
		# A body of revolution: profile of (along the axis, radius)
		d = np.asarray(axis, float) / np.linalg.norm(axis)
		a, b = across(d)
		t = np.arange(sides) * 2 * math.pi / sides
		c = np.asarray(centre, float)
		self.rings(name, [c + d * u + r * (np.cos(t)[:, None] * a + np.sin(t)[:, None] * b) for u, r in profile], finish, ends, recess=recess)

	def plate(self, name, outline, thickness, finish, middle=True):
		# A flat plate with a convex or star-shaped outline of points; thickness: a vector, laid half each side
		o, h = np.asarray(outline, float), np.asarray(thickness, float)
		o = o - h / 2 if middle else o
		self.rings(name, [o, o + h], finish, smooth=False)

	def slab(self, name, rings, finish):
		# A plate of any simple outline: its rings from one face to the other, each face closed with the outline's own triangles
		rings = np.asarray(rings, float)
		self.rings(name, rings, finish, ends=(False, False), smooth=False)
		whole = f"{name}.{self.count}.{'l' if self.side < 0 else 'r'}"
		for i, other in ((0, 1), (-1, -2)):
			p = self.place(rings[i])
			middle = p.mean(0)
			normal = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
			normal /= np.linalg.norm(normal)
			u, v = across(normal)
			if np.cross(u, v) @ normal < 0:
				v = -v
			flat = np.stack([(p - middle) @ u, (p - middle) @ v], -1)
			faces = [list(f) for f in mesh.ears(flat)]
			if normal @ (middle - self.place(rings[other]).mean(0)) < 0:
				faces = [f[::-1] for f in faces]
			self.part.add(p, faces, finish, [[tuple(map(float, flat[k])) for k in f] for f in faces], f"{whole}.face{i % 2}", 0, False)

	def block(self, name, centre, u, v, w, finish, chamfer=0.006):
		# A box from its middle and its three half edges, the edges along w taken off
		c, u, v, w = (np.asarray(x, float) for x in (centre, u, v, w))
		a, b = 1 - chamfer / np.linalg.norm(u), 1 - chamfer / np.linalg.norm(v)
		self.plate(name, [c + u * i + v * j for i, j in ((1, b), (a, 1), (-a, 1), (-1, b), (-1, -b), (-a, -1), (a, -1), (1, -b))], w * 2, finish)

	def eye(self, name, centre, axis, outer, inner, width, finish, sides=20):
		# A ring with a hole: a lug's eye, a shackle, a rim
		self.torus(name, centre, axis, [(-width / 2, inner), (-width / 2, outer), (width / 2, outer), (width / 2, inner)], finish, sides)

	def torus(self, name, centre, axis, section, finish, sides=24):
		# A section of (along, radius) swept round an axis and closed on itself
		d = np.asarray(axis, float) / np.linalg.norm(axis)
		a, b = across(d)
		t = np.arange(sides + 1) * 2 * math.pi / sides
		c = np.asarray(centre, float)
		grid = np.array([[c + d * u + r * (math.cos(v) * a + math.sin(v) * b) for u, r in section] for v in t])
		name = self.name(name)
		mesh.loft(self.part, name, self.place(grid), finish, closed=True, smooth=True)

	def band(self, name, centre, axis, profile, finish, sides=24, deep=0.004):
		# A ring round something solid: its profile of (along, radius), closed a little inside what it lies on
		low = min(r for _, r in profile) - deep
		self.torus(name, centre, axis, [(profile[0][0], low), *profile, (profile[-1][0], low)], finish, sides)

	def bolts(self, name, centre, axis, radius, count, size, length, finish, turn=0.0):
		# A ring of bolt heads standing along the axis
		d = np.asarray(axis, float) / np.linalg.norm(axis)
		a, b = across(d)
		for i in range(count):
			t = turn + i * 2 * math.pi / count
			p = np.asarray(centre, float) + radius * (math.cos(t) * a + math.sin(t) * b)
			self.turned(name, p, d, [(0, size), (length, size)], finish, sides=6)


def turning(axis, angle, origin):
	# The (3x3, offset) that turns by an angle about an axis through a place, right handed in the frame's own axes
	x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	r = np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k
	o = np.asarray(origin, float)
	return r, o - r @ o


def after(second, first):
	# One motion done after another
	return second[0] @ first[0], second[0] @ first[1] + second[1]


def between(a, b, axis):
	# The angle about an axis from one direction to another
	axis = np.asarray(axis, float) / np.linalg.norm(axis)
	a, b = (np.asarray(v, float) - axis * (np.asarray(v, float) @ axis) for v in (a, b))
	return math.atan2(np.cross(a, b) @ axis, a @ b)
