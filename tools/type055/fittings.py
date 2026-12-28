# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands fixed on the Type 055's hull and houses: windows, radar faces, doors,
# lamps, ladders, louvres, aerials, rafts, rails and nets. Positions are
# facts.json's; each function gives one Mesh in the ship's axes.
import functools
import math

import numpy as np

import ship as S
from shape import Face, Mesh, UP, area, basis, between, box, dome, ellipse, inset, lathe, loft, plate, prism, rail, raised, rectangle, rounded, shoe, sweep, tube, turn, unit

L, F = S.L, S.F
PORT = S.PORT


# --- faces ------------------------------------------------------------------

def put(face, x=None, y=None, z=None):
	# The point of a face with two of its coordinates given
	n, o = face.normal, face.origin
	p = [x, y, z]
	k = p.index(None)
	rest = sum(n[i] * (p[i] - o[i]) for i in range(3) if i != k)
	p[k] = o[k] - rest / n[k]
	return np.array(p, float)


@functools.lru_cache(maxsize=None)
def plating():
	# The hull's outward triangles to starboard, listed by the metre of her length they cross
	points, faces, _ = S.hull().triangles()
	bins = {}
	for a, b, c in points[faces]:
		turn_ = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if turn_ > 1e-6 and max(a[2], b[2], c[2]) > 0:
			for k in range(math.floor(min(a[0], b[0], c[0]) - 1e-6), math.floor(max(a[0], b[0], c[0]) + 1e-6) + 1):
				bins.setdefault(k, []).append((*a, *b, *c, turn_))
	return {k: np.array(rows) for k, rows in bins.items()}


def plated(x, y):
	# How far out her plating stands at a point of her side, or None where there is none
	t = plating().get(math.floor(x))
	if t is None:
		return None
	u = ((x - t[:, 0]) * (t[:, 7] - t[:, 1]) - (y - t[:, 1]) * (t[:, 6] - t[:, 0])) / t[:, 9]
	v = ((t[:, 3] - t[:, 0]) * (y - t[:, 1]) - (t[:, 4] - t[:, 1]) * (x - t[:, 0])) / t[:, 9]
	on = (u > -1e-6) & (v > -1e-6) & (u + v < 1 + 1e-6)
	return float((t[:, 2] + u * (t[:, 5] - t[:, 2]) + v * (t[:, 8] - t[:, 2]))[on].max()) if on.any() else None


class Side:
	# The hull's plating to starboard as a face: u along her, v up, each point on
	# the curved side itself, or on the flare where the middle lies under the knuckle
	def __init__(self, x=0.0, y=0.0, lean=0.0):
		self.origin, self.lean = np.array([x, y, 0.0]), lean
		knuckle = S.KNUCKLE(x)[0]
		self.skin = S.side if y > knuckle else S.flare
		up, down = (0.5, 0.5 if y > knuckle + 0.5 else 0.0) if y > knuckle else (min(0.5, knuckle - y), 0.5)
		z = lambda x, y: float(self.skin(x, y))
		self.normal = unit(np.array([z(x - 0.5, y) - z(x + 0.5, y), (z(x, y - down) - z(x, y + up)) / (up + down), 1.0]))

	def at(self, u, v, height=0.0):
		x, y = self.origin[0] + u + self.lean * v, self.origin[1] + v
		return np.array([x, y, self.out(x, y)]) + self.normal * height

	def out(self, x, y):
		# on the plating as built; past its edge or over a bay, on the curve, as far off it as the nearest plating below is
		for down in (0.0, 0.03, 0.1, 0.3, 0.6):
			z = plated(x, y - down)
			if z is not None and abs(z - self.skin(x, y - down)) < 0.1:
				return z + float(self.skin(x, y) - self.skin(x, y - down))
		return float(self.skin(x, y))

	def flat(self, point):
		return point[0] - self.origin[0], point[1] - self.origin[1]

	ring = Face.ring
	sheet = Face.sheet
	recess = Face.recess

	def flattened(self, wide, high):
		# the flat plane that lies against the plating over a rectangle about the middle, and how deep the plating falls away behind it
		flat = Side(*self.origin[:2], self.lean)
		places = [self.at(u, v) for u in np.linspace(-wide / 2, wide / 2, 9) for v in np.linspace(-high / 2, high / 2, 9)]
		x, y, z = np.array(places).T
		plane = np.linalg.lstsq(np.stack([x, y, np.ones(len(x))], axis=1), z, rcond=None)[0]
		over = z - plane[0] * x - plane[1] * y - plane[2]
		flat.out = lambda x, y: float(plane[0] * x + plane[1] * y + plane[2] + over.max())
		flat.normal = unit(np.array([-plane[0], -plane[1], 1.0]))
		return flat, float(over.max() - over.min())

	def square(self, wide, high):
		# the same plane as a face of its own, upright in it, for what is laid square on plating that leans far over
		flat, deep = self.flattened(wide, high)
		return Face(flat.at(0, 0), flat.normal), deep

	def slab(self, outline, proud=0.02, sunk=0.02, paint="grey", edge=None):
		if area(outline) < 0:
			outline = list(outline)[::-1]
		mesh = loft([[self.at(x, y, -sunk) for x, y in outline], [self.at(x, y, proud) for x, y in outline]], edge or paint)
		mesh.paints[-1] = paint
		return mesh


FRONT = Face((S.bridge_x(15), 15, 0), (1, F["bridge"][0], 0))
FOREWARD = Face(S.fore_corner(12, 6), (1, F["fore"][0], 1))
AFTWARD = Face((S.aft_x(17, 6), 17, 6), (-1, F["aft"][0], 1))
WAIST = Face((8.0 + 0.36 * 11 - F["waist"][1], 11, 8.0), (-1, F["waist"][0], 1))
HOUSE = Face((20, 17, S.house_side(17)), (0, F["house"]["side"][0], 1))
CORNER = Face(S.diagonal(17.0), np.cross(S.diagonal(17.0, 6.5) - S.diagonal(17.0), S.diagonal(18.0) - S.diagonal(17.0)))
CASING = Face((0, 14, S.casing_side(14)), (0, L["casing"]["side"][2], 1))
HANGAR = S.hangar_face()


def band(a, b, c, d):
	# A face through four corners given in turn
	o = (np.asarray(a, float) + b + c + d) / 4
	return Face(o, np.cross(np.subtract(b, a), np.subtract(d, a)))


def across(face, z0, y0, z1, y1, radius=0.0, foot=False):
	# A rectangle between two corners given by their (z, y) on a face that looks fore,
	# aft or aslant. Its sides stand at the zs of its upper edge
	top = max(y0, y1)
	u0, u1 = (face.flat(put(face, y=top, z=z))[0] for z in (z0, z1))
	v0, v1 = (face.flat(put(face, y=y, z=z0))[1] for y in (y0, y1))
	return _outline(u0, v0, u1, v1, radius, foot)


def _outline(u0, v0, u1, v1, radius, foot):
	u0, u1 = sorted((u0, u1))
	v0, v1 = sorted((v0, v1))
	return rounded([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], [0, 0, radius, radius] if foot else radius, 4) if radius else rectangle(u0, v0, u1, v1)


def along(face, x0, y0, x1, y1, radius=0.0, foot=False):
	# A rectangle between two corners in the ship's axes on a face along her
	if isinstance(face, Side):
		(u0, v0), (u1, v1) = face.flat((x0, y0)), face.flat((x1, y1))
	else:
		(u0, v0), (u1, v1) = face.flat(put(face, x=x0, y=y0)), face.flat(put(face, x=x1, y=y1))
	return _outline(u0, v0, u1, v1, radius, foot)


# --- small things -----------------------------------------------------------

def lamp(face, u, v, wide=0.28, high=0.19):
	# A bulkhead light, as openday-985 shows them: a hood flat on top and round
	# beneath, growing from the wall to its mouth, which leans toward the deck,
	# its glass a little inside
	n, mesh = 18, Mesh()

	def ring(k, reach, lean=0.0):
		out = []
		for i in range(n):
			c, q = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
			x = math.copysign(abs(c) ** 0.7, c) * wide / 2 * k
			y = (0.62 * abs(q) ** 0.45 if q > 0 else q) * high / 2 * k
			out.append(face.at(u + x, v + y, reach + lean * y / high))
		return out
	loops = [ring(0.72, -0.01), ring(0.8, 0.03), ring(1.0, 0.11, 0.1), ring(0.9, 0.114, 0.1), ring(0.86, 0.095, 0.1)]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(4) for i in range(n)]
	return mesh.add([p for q in loops for p in q], faces, "grey", True).add(loops[-1], [tuple(range(n))], "lights")


def hooded(face, u, v, wide=0.27, high=0.18):
	# A box lamp on its plate: the body draws in to a narrow face, a lit slot in its upper part
	body = lambda w, h, drop, reach: [face.at(*q, reach) for q in rectangle(u - w / 2, v - drop - h / 2, u + w / 2, v - drop + h / 2)]
	mesh = _slab(face, u, v, wide, high, 0.008) + loft([body(wide * 0.84, high * 0.86, 0.0, 0.0), body(wide * 0.82, high * 0.8, 0.0, 0.03), body(wide * 0.63, high * 0.48, 0.005, 0.15)])
	front = Face(face.at(u, v - 0.005, 0.15), face.normal, UP)
	return mesh + _slab(front, 0.0, high * 0.08, wide * 0.48, 0.032, 0.002, "dark") + _slab(front, 0.0, high * 0.08, wide * 0.41, 0.013, 0.004, "lights")


def strip(face, u, v, wide, high):
	# A long lamp: its cells behind clear glass, in a frame bolted all round
	q = rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2)
	mesh = face.ring(q, inset(q, 0.026), 0.05, 0.01) + face.slab(inset(q, 0.026), 0.03, 0.0) + _studs(face, inset(q, 0.013), 0.13, 0.005, 0.054)
	along_, n = (np.array([1.0, 0]), max(1, round(wide / 0.13))) if wide > high else (np.array([0, 1.0]), max(1, round(high / 0.13)))
	step, broad = (max(wide, high) - 0.052) / n, min(wide, high) - 0.052
	for k in range(n):
		m = np.array([u, v]) + along_ * step * (k - (n - 1) / 2)
		mesh += _slab(face, *m, *((step - 0.012, broad - 0.008) if wide > high else (broad - 0.008, step - 0.012)), 0.036, "lights")
	return mesh


def downlight(face, u, v, wide=0.31, high=0.1, deep=0.17):
	# A floodlight under a round hood, its mouth to the deck: v is the hood's lower edge
	m, n, mesh = 6, 16, Mesh()
	at = lambda t, e, k=1.0, drop=0.0: face.at(u + wide / 2 * k * math.cos(t) * math.cos(e), v + drop + high * math.sin(e) * k, deep * k * math.sin(t) * math.cos(e) - 0.01)
	ts, es = np.linspace(0, math.pi, n + 1), np.linspace(0, math.pi / 2, m + 1)
	points = [at(t, e) for e in es for t in ts]
	faces = [(i * (n + 1) + k, i * (n + 1) + k + 1, (i + 1) * (n + 1) + k + 1, (i + 1) * (n + 1) + k) for i in range(m) for k in range(n)]
	faces = [tuple(q for a, q in enumerate(f) if np.linalg.norm(points[q] - points[f[a - 1]]) > 1e-6) for f in faces]
	c = face.at(u, v, 0)
	mesh += S.facing(Mesh().add(points, faces, "grey", True), lambda p: p - c)
	# its rim, and the glass a little way up inside it
	rim = [[at(t, 0.0, k, d) for t in ts] for k, d in ((1.0, 0.0), (0.86, 0.0), (0.84, 0.02))]
	mesh += S.facing(Mesh().add(rim[0] + rim[1], [(k, k + 1, n + 2 + k, n + 1 + k) for k in range(n)], "grey"), lambda p: -UP)
	mesh += S.facing(Mesh().add(rim[1] + rim[2], [(k, k + 1, n + 2 + k, n + 1 + k) for k in range(n)], "dark"), lambda p: c - p)
	return mesh + S.facing(Mesh().add(rim[2], [tuple(range(n + 1))], "lights"), lambda p: -UP)


def nozzle(face, u, v):
	# A wash-down nozzle: a dished flange, a short black neck and its bronze cap
	at = lambda h: face.at(u, v, h)
	return lathe(at(0), face.normal, [(-0.005, 0.042), (0.012, 0.042), (0.026, 0.028), (0.026, 0.0)], 20) + tube(at(0.02), at(0.05), 0.0165, segments=14, paint="black") + tube(at(0.05), at(0.056), 0.0175, segments=14, paint="bronze")


def flush_door(face, outline, proud=0.006, turned=False, hinge=0.59, mark=0.38, lever=0.0):
	# A door almost level with its bulkhead: only the seam round it shows, its lever, a plate over it and a red mark on it
	# `turned`: hinged on its far side; `hinge`, `mark`: how far below its top the upper hinge and the mark are;
	# `lever`: how long an upright lever stands in place of the short one
	low, high = np.min(outline, axis=0), np.max(outline, axis=0)
	(u0, v0), (u1, v1) = low, high
	q = rectangle(u0, v0, u1, v1)
	mesh = face.ring(inset(q, -0.006), inset(q, 0.004), 0.003, 0.0, "dark") + face.slab(inset(q, 0.004), proud, 0.0)
	u, wide = (u0 + u1) / 2, u1 - u0
	at = lambda d: u0 + d if turned else u1 - d
	strap = proud + 0.004 if 0.01 < proud < 0.02 else 0.012
	mesh += _slab(face, u, v1 + 0.03, 0.13, 0.032, 0.02 if abs(strap - 0.02) > 0.002 else 0.024, "shade") + _slab(face, at(wide - 0.03), v1 - hinge, 0.05, 0.13, strap)
	if turned:
		mesh += _slab(face, at(wide - 0.03), v0 + hinge, 0.05, 0.13, strap)
	for r in (0.054, 0.034):
		mesh += face.ring(ellipse(r, r, 20, (u, v1 - mark)), ellipse(r - 0.008, r - 0.008, 20, (u, v1 - mark)), proud + 0.003, 0.0, "red")
	mesh += _slab(face, u, v1 - mark, 0.035, 0.035, proud + 0.003, "red")
	w = v0 + (v1 - v0) * 0.46
	if lever:
		w = v0 + (v1 - v0) * 0.4
		return mesh + sweep([face.at(at(0.2), w, 0.0), face.at(at(0.2), w, 0.06), face.at(at(0.23), w + 0.01, 0.085), face.at(at(0.26), w + 0.06, 0.09), face.at(at(0.25), w + lever, 0.085)], 0.013, 8)
	return mesh + sweep([face.at(at(0.12), w, 0.0), face.at(at(0.12), w, 0.05), face.at(at(0.17), w + 0.005, 0.055), face.at(at(0.27), w - 0.05, 0.05)], 0.011, 6)


def meshed(face, outline):
	# A small opening behind wire mesh, in a raised frame with sloping sides
	q = np.asarray(outline, float)
	q = q if area(q) > 0 else q[::-1]
	loops = [[face.at(x, y, h) for x, y in inset(q, d)] for d, h in ((0.0, -0.005), (0.045, 0.05), (0.075, 0.05), (0.08, -0.05))]
	mesh = Mesh()
	for a, b in zip(loops, loops[1:]):
		mesh += Mesh().add(a + b, [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)], "grey")
	inner = inset(q, 0.079)
	(u0, v0), (u1, v1) = np.min(inner, axis=0), np.max(inner, axis=0)
	mesh += face.sheet(inner, paint="black", height=-0.045)
	for k in range(1, 16):
		u = u0 + (u1 - u0) * k / 16
		mesh += face.slab(rectangle(u - 0.003, v0, u + 0.003, v1), 0.012, -0.006, "shade")
	for k in range(1, 7):
		v = v0 + (v1 - v0) * k / 7
		mesh += face.slab(rectangle(u0, v - 0.003, u1, v + 0.003), 0.014, -0.008, "shade")
	return mesh


def _slab(face, u, v, wide, high, proud, paint="grey", radius=0.0):
	return face.slab(rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2, radius, 3), proud, 0.005, paint)


def torus(centre, axis, radius, thick, paint="orange", bands=None, segments=28, sides=8, tape="white"):
	# A ring; `bands`: how many stretches of it are taped
	c, (u, v, n) = np.asarray(centre, float), basis(axis)
	points, faces, paints = [], [], []
	for i in range(segments):
		a = 2 * math.pi * i / segments
		out = u * math.cos(a) + v * math.sin(a)
		for j in range(sides):
			b = 2 * math.pi * j / sides
			points.append(c + out * (radius + thick * math.cos(b)) + n * thick * math.sin(b))
	for i in range(segments):
		tone = tape if bands and (i * bands / segments) % 1 < 0.22 else paint
		for j in range(sides):
			k, m = (i + 1) % segments, (j + 1) % sides
			faces.append((i * sides + j, k * sides + j, k * sides + m, i * sides + m))
			paints.append(tone)
	return Mesh().add(points, faces, paints, True).outward()


def flush_hatch(face, z0, y0, z1, y1):
	# A hatch flush in a face that looks aft: its seam, the weld round it and its latch, near the side of z0
	p = across(face, z0, y0, z1, y1, radius=0.08)
	u, v = face.flat(put(face, y=y0 + (y1 - y0) * 0.48, z=z0 + (z1 - z0) * 0.1))
	return face.ring(p, inset(p, 0.012), 0.004, 0.0, "shade") + face.ring(inset(p, -0.056), inset(p, -0.042), 0.006, 0.0) + _slab(face, u, v, 0.03, 0.08, 0.02, "dark")


def lifering(face, u, v, line=(0.07, 0.2, 0.06), clips=False):
	# A lifebuoy hung on its strap, its line coiled in it
	# `line`: the coil's half width and height, and how far its middle is above the ring's; `clips`: held by three flat clips over it
	mesh = torus(face.at(u, v, 0.12), face.normal, 0.32, 0.065, "red", 4, tape="grey")
	if clips:
		for t in (math.radians(a) for a in (90, 215, 325)):
			at = lambda r, w, k: face.at(u + r * math.cos(t) - w * math.sin(t), v + r * math.sin(t) + w * math.cos(t), k)
			outer, inner = ((0.2, 0), (0.2, 0.197), (0.43, 0.197), (0.43, 0.01), (0.52, 0.01)), ((0.207, 0), (0.207, 0.19), (0.423, 0.19), (0.423, 0.002), (0.52, 0.002))
			mesh += loft([[at(a, -0.028, h), at(a, 0.028, h), at(b, 0.028, k), at(b, -0.028, k)] for (a, h), (b, k) in zip(outer, inner)])
	else:
		mesh += face.slab(rectangle(u - 0.04, v - 0.4, u + 0.04, v + 0.3), 0.05, 0.01)
	coil = lambda k, e: sweep([face.at(u + (line[0] + e) * math.sin(t), v + line[2] + (line[1] + e) * math.cos(t), k + 0.004 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 13)], 0.022, 6, "orange")
	mesh += coil(0.09, 0.0) + coil(0.1315, 0.012) + (coil(0.1, -0.035) + coil(0.09, -0.065) if clips else Mesh())
	return mesh


def door(face, outline, hinges=True, handle=True, sign=False):
	# A watertight door: its raised coaming, the leaf proud of it, hinges down one
	# side and a lever on the other
	outline = [np.asarray(q, float) for q in outline]
	low, high = np.min(outline, axis=0), np.max(outline, axis=0)
	u0, v0, u1, v1 = *low, *high
	r = min(0.14, (u1 - u0) / 4)
	frame = rectangle(u0, v0, u1, v1, r, 4)
	mesh = face.ring(frame, inset(frame, 0.055), 0.04, 0.01)
	mesh += face.slab(inset(frame, 0.075), 0.03, 0.01)
	for t in ((0.16, 0.5, 0.84) if hinges else ()):
		v = v0 + (v1 - v0) * t
		mesh += face.slab(rectangle(u0 - 0.03, v - 0.045, u0 + 0.16, v + 0.045), 0.06, 0.0)
		mesh += tube(face.at(u0 + 0.02, v - 0.06, 0.055), face.at(u0 + 0.02, v + 0.06, 0.055), 0.022, segments=6)
	if handle:
		v = v0 + (v1 - v0) * 0.5
		mesh += tube(face.at(u1 - 0.17, v, 0.02), face.at(u1 - 0.17, v, 0.09), 0.025, segments=8)
		mesh += tube(face.at(u1 - 0.17, v, 0.08), face.at(u1 - 0.17, v - 0.24, 0.08), 0.014, segments=6)
	if sign:
		mesh += _slab(face, (u0 + u1) / 2, v0 + (v1 - v0) * 0.8, 0.07, 0.11, 0.036, "red")
	return mesh


def brow(face, outline, proud=0.1):
	# The bent strip over a door that throws the water clear
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	r = 0.17
	line = [(u0 - 0.03, v1 - 0.12)] + [(u0 - 0.03 + r - r * math.cos(t), v1 + 0.13 - r + r * math.sin(t)) for t in np.linspace(0, math.pi / 2, 5)]
	line += [(u0 + u1 - u, v) for u, v in reversed(line)]
	outer = [np.asarray(q, float) for q in line]
	loops = []
	for i, q in enumerate(outer):
		t = outer[min(i + 1, len(outer) - 1)] - outer[max(i - 1, 0)]
		n = np.array([-t[1], t[0]]) / np.linalg.norm(t)
		a = q - n * 0.014
		reach = proud * (0.55 if i in (0, len(outer) - 1) else 1.0)
		loops.append([face.at(*q, -0.01), face.at(*q, reach), face.at(*a, reach), face.at(*a, -0.01)])
	return loft(loops)


def locker(face, outline, depth=0.3, seam=True):
	# A box on a bulkhead, its lid's edge and two clips
	low, high = np.min(outline, axis=0), np.max(outline, axis=0)
	u0, v0, u1, v1 = *low, *high
	mesh = face.slab(rectangle(u0, v0, u1, v1), depth - (0.015 if seam else 0.0), 0.01)
	if seam:
		mesh += face.slab(rectangle(u0 - 0.012, v0 - 0.012, u1 + 0.012, v1 + 0.012), depth + 0.012, -depth + 0.03)
		for t in (0.28, 0.72):
			v = v0 + (v1 - v0) * t
			mesh += face.slab(rectangle(u1 + 0.005, v - 0.04, u1 + 0.03, v + 0.04), depth, -depth + 0.1)
	return mesh


def ladder(face, u0, u1, v0, v1, off=0.17):
	# Rungs between two stiles stood off a bulkhead
	mesh = Mesh()
	for u in (u0, u1):
		mesh += tube(face.at(u, v0, off), face.at(u, v1, off), 0.022, segments=6)
		for v in np.linspace(v0 + 0.15, v1 - 0.15, max(2, int((v1 - v0) / 1.3) + 1)):
			mesh += tube(face.at(u, v, -0.02), face.at(u, v, off), 0.016, segments=5)
	for v in np.arange(v0 + 0.15, v1 - 0.05, 0.3):
		mesh += tube(face.at(u0, v, off), face.at(u1, v, off), 0.013, segments=5)
	return mesh


def hooked_ladder(face, u0, u1, v0, v1, off=0.13):
	# Rungs between two stiles whose ends turn in to a bolted plate on the bulkhead
	mesh = Mesh()
	for u in (u0, u1):
		mesh += sweep([face.at(u, v, h) for v, h in ((v0, -0.01), (v0, off - 0.04), (v0 + 0.04, off), (v1 - 0.04, off), (v1, off - 0.04), (v1, -0.01))], 0.021, 8)
		for v in (v0, v1):
			mesh += _slab(face, u, v, 0.12, 0.12, 0.012) + lathe(face.at(u + 0.035, v - 0.035), face.normal, [(0.01, 0.014), (0.026, 0.014), (0.026, 0)], 6)
	for v in np.arange(v0 + 0.07, v1 - 0.04, 0.3):
		mesh += tube(face.at(u0, v, off), face.at(u1, v, off), 0.013, segments=6)
	return mesh


def boxed_ladder(face, u0, u1, v0, v1, off, rungs):
	# A ladder of two pipes, each held at its head by a box arm from the wall; `rungs`: the top one's height and their spacing
	mesh, (u0, u1) = Mesh(), sorted((u0, u1))
	for u in (u0, u1):
		mesh += tube(face.at(u, v0, off), face.at(u, v1 - 0.06, off), 0.0265, segments=10)
		mesh += loft([[face.at(u + a, v1 + b, h) for a, b in ((-0.0325, -0.07), (0.0325, -0.07), (0.0325, 0.0), (-0.0325, 0.0))] for h in (-0.02, off + 0.035)], smooth=False)
		mesh += _slab(face, u, v1 - 0.035, 0.11, 0.1, 0.008)
	for v in np.arange(rungs[0], v0 + 0.1, -rungs[1]):
		mesh += loft([[face.at(u, v + b, off + a) for a, b in ((-0.015, -0.012), (0.015, -0.012), (0.015, 0.012), (-0.015, 0.012))] for u in (u0, u1)], smooth=False)
	return mesh


def floodlight(foot, r=0.14, depth=0.16, high=0.32, turn=0.0):
	# A round searchlight on its pad, turned `turn` degrees inboard from dead ahead: a drum
	# with slots round its rim, a bolted ring about its ribbed glass, a domed back
	foot, turn = np.asarray(foot, float), math.radians(turn)
	c, ahead = foot + UP * high, np.array([math.cos(turn), 0, -math.sin(turn)])
	across_ = np.cross(ahead, UP)
	x = depth / 2
	profile = [(-x, 0.0), (-x + 0.004, r * 0.5), (-x + 0.025, r * 0.86), (-x + 0.05, r * 0.97), (x - 0.012, r * 0.97), (x - 0.012, r), (x, r), (x, r * 0.8), (x - 0.012, r * 0.78), (x - 0.014, r * 0.72)]
	paints = ["grey"] * 7 + ["dark"] * 2
	for k in range(7):
		a = r * 0.72 * (1 - k / 7)
		profile += ([(x - 0.014, a)] if k else []) + [(x - 0.009, a - r * 0.03)]
	profile.append((x - 0.009, 0.0))
	mesh = lathe(c, ahead, profile, 32, paints + ["lights"] * (len(profile) - 1 - len(paints)))
	for k in range(20):
		t = 2 * math.pi * (k + 0.5) / 20
		out = UP * math.sin(t) + across_ * math.cos(t)
		wall = Face(c + ahead * 0.015 + out * r * 0.97, out, ahead)
		mesh += _slab(wall, 0.0, 0.0, 0.016, 0.062, 0.002, "black")
		if k % 2:
			mesh += tube(c + ahead * (x - 0.002) + out * r * 0.9, c + ahead * (x + 0.005) + out * r * 0.9, 0.006, segments=6, paint="dark")
	# its yoke and the pad it turns on
	return mesh + box(foot + UP * ((high - r) / 2 + 0.03), (0.07, high - r, 0.1), (ahead, UP, across_)) + tube(foot - UP * 0.01, foot + UP * 0.07, 0.09, segments=20)


def hung_ladder(face, u0, v0, u1, v1, off=0.13):
	# A ladder of two flat stiles, each hung at its head from a bolted angle that looks aft, a rung every 0.3 m
	mesh, (u0, u1) = Mesh(), sorted((u0, u1))
	plate = lambda a, b, c, d, near, far: loft([[face.at(u, v, h) for u, v in ((a, c), (b, c), (b, d), (a, d))] for h in (near, far)])
	for u in (u0, u1):
		mesh += plate(u - 0.035, u + 0.035, v0 - 0.02, v1 - 0.06, off - 0.03, off + 0.02)
		mesh += plate(u - 0.062, u - 0.048, v1 - 0.1, v1, -0.02, off + 0.022) + plate(u - 0.048, u + 0.06, v1 - 0.1, v1, off + 0.008, off + 0.022)
		mesh += tube(face.at(u - 0.058, v1 - 0.05, off * 0.45), face.at(u - 0.078, v1 - 0.05, off * 0.45), 0.015, segments=6)
	for v in np.arange(v1 - 0.12, v0 + 0.1, -0.295):
		mesh += plate(u0, u1, v - 0.025, v + 0.01, off - 0.025, off + 0.01)
	return mesh


def wedge_lamp(face, u, v):
	# A lamp that shines down the side: a wedge on a bolted plate, its glass in the slanting face beneath
	mesh = _slab(face, u, v - 0.005, 0.24, 0.22, 0.012)
	mesh += loft([[face.at(u + a, v + b, h) for h, b in ((0.0, -0.085), (0.125, -0.005), (0.115, 0.055), (0.0, 0.07))] for a in (-0.1, 0.1)])
	a, b = face.at(u, v - 0.085, 0.0), face.at(u, v - 0.005, 0.125)
	out = np.cross(b - a, face.at(u + 1, v, 0) - face.at(u, v, 0))
	under = Face((a + b) / 2, out if out[1] < 0 else -out, face.normal)
	return mesh + under.slab(rectangle(-0.075, -0.05, 0.075, 0.055), 0.004, 0.0, "lights")


def whip(foot, top, radius, tip, paint="grey"):
	# A whip aerial on its insulator, tapering to its tip along its own lean
	foot, top = np.array(foot, float), np.array(top, float)
	long_, thick = float(np.linalg.norm(top - foot)), max(0.05, radius * 1.9)
	profile = [(-0.02, thick * 1.5), (0.06, thick * 1.5), (0.08, thick), (0.42, thick * 0.9), (0.5, radius), (long_ * 0.5, (radius + tip) / 2), (long_, tip)]
	return lathe(foot, top - foot, profile, 10, paint)


def foremost(foot, top, radius, tip):
	# The bridge roof's tall whip: a post, a copper strap and two cables under a belled insulator, a thin rod
	foot, top, seat = np.array(foot, float), np.array(top, float), 0.94
	way = unit(top - foot)
	long_, p = float(np.linalg.norm(top - foot)), foot + way * seat
	mesh = lathe(foot, way, [(-0.02, 0.1), (0.03, 0.1), (0.04, 0.05), (seat - 0.03, 0.05), (seat - 0.03, 0.075), (seat, 0.075)], 14)
	mesh += lathe(p, way, [(0, 0.08), (0.015, 0.08), (0.05, 0.052), (0.1, 0.05), (0.11, 0.04), (0.13, 0.024), (0.2, 0.021), (0.21, radius), (long_ - seat, tip)], 14)
	mesh += box(p + (0, -0.05, -0.12), (0.06, 0.03, 0.26), paint="bronze")
	for k in (0, 1):
		mesh += sweep([p + (0.02, -0.03 - 0.05 * k, -0.05), p + (0.02, -0.02 - 0.05 * k, -0.2), p + (0, -0.05 - 0.05 * k, -0.3), p + (-0.05 - 0.026 * k, -0.3, -0.33), p + (-0.05 - 0.026 * k, -seat, -0.33)], 0.012, 8, "black")
	return mesh


def skirted(foot, top, radius, tip, shelf):
	# The after waist's whips: two skirted bells over a copper ring, their collar on a three-armed plate that stands on three legs
	foot, way = np.array(foot, float), unit(np.subtract(top, foot))
	long_, out = float(np.linalg.norm(np.subtract(top, foot))), 1 if foot[2] > 0 else -1
	mesh = lathe(foot, way, [(0.2, radius + 0.004), (0.33, radius + 0.003), (0.335, radius), (long_ * 0.5, (radius + tip) / 2), (long_, tip)], 14)
	mesh += lathe(foot, way, [(-0.01, 0.062), (0.07, 0.062)], 20, "orange") + lathe(foot, way, [(0.11, 0.069), (0.17, 0.069)], 20)
	for rim in (0.083, 0.183):
		mesh += lathe(foot, way, [(rim - 0.021, 0.06), (rim - 0.019, 0.076), (rim - 0.004, 0.106), (rim, 0.11), (rim + 0.006, 0.106), (rim + 0.035, 0.07), (rim + 0.041, 0.05)], 24, "white")
	mesh += lathe(foot, UP, [(-0.115, 0.082), (-0.085, 0.082), (-0.06, 0.071), (0.0, 0.069)], 20, "white")
	for t in (75, 195, 315):
		arm = np.array([math.cos(math.radians(t)), 0, out * math.sin(math.radians(t))])
		mesh += box(foot + arm * 0.085 - UP * 0.1, (0.17, 0.03, 0.075), [arm, UP, np.cross(arm, UP)], paint="white")
		mesh += tube((foot + arm * 0.12) * (1, 0, 1) + UP * (shelf - 0.01), foot + arm * 0.12 - UP * 0.1, 0.025, segments=10, paint="white") + lathe(foot + arm * 0.145 - UP * 0.086, UP, [(0, 0.016), (0.012, 0.016), (0.012, 0)], 6)
	return mesh


def pan_camera(face, u, v, reach=0.26):
	# A turning camera hung from a bracket: its cap, its neck and its white head,
	# one dark band across it for the lens
	mesh = face.slab(rectangle(u - 0.1, v - 0.07, u + 0.1, v + 0.07), 0.03, 0.01) + face.slab(rectangle(u - 0.045, v - 0.04, u + 0.045, v + 0.04), reach - 0.02, 0.0)
	c = face.at(u, v, reach)
	mesh += box(c, (0.17, 0.12, 0.2), [face.normal, UP, np.cross(face.normal, UP)])
	mesh += lathe(c, UP, [(-0.05, 0.07), (-0.12, 0.085), (-0.14, 0.1), (-0.2, 0.1)], 16)
	mesh += lathe(c - UP * 0.2, UP, [(-0.21, 0), (-0.2, 0.045), (-0.16, 0.088), (-0.1, 0.108), (0, 0.108)], 18, "white")
	mesh += box(c - UP * 0.3 + face.normal * 0.075, (0.07, 0.1, 0.1), [face.normal, UP, np.cross(face.normal, UP)], paint="dark")
	return mesh


def mushroom(x, y, z, radius=0.2, high=0.45):
	return lathe((x, y, z), UP, [(-0.05, radius * 0.6), (high * 0.62, radius * 0.6), (high * 0.62, radius), (high * 0.85, radius * 0.92), (high, radius * 0.5)], 14)


def socket(x, z, radius=0.1):
	# A round socket let into the foredeck: a thin ring about its dark mouth, square to the plating there
	y = S.foredeck(x, z)
	square = unit((S.foredeck(x - 0.2, z) - S.foredeck(x + 0.2, z), 0.4, S.foredeck(x, z - 0.2) - S.foredeck(x, z + 0.2)))
	return lathe((x, y, z), square, [(-0.02, radius * 1.25), (0.016, radius * 1.25), (0.018, radius), (0.009, radius * 0.97), (0.009, 0.0)], 18, ["deck", "deck", "dark", "dark"])


def camera_ball(centre, radius=0.2, foot=None, paint="white"):
	# A domed camera on a stub
	c = np.asarray(centre, float)
	arc = [(radius * math.sin(t), radius * math.cos(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, 11)]
	arc[0], arc[-1] = (-radius, 0), (radius, 0)
	mesh = lathe(c, UP, arc, 18, paint)
	if foot is not None:
		mesh += tube((c[0], foot, c[2]), c, radius * 0.5, segments=10)
	return mesh


def sensor_head(x, y, z, way, opens, foot=None, half=(0.207, 0.178)):
	# A warning head, as openday-1413 and 982 show it: a six-sided cap, three
	# windows on each of the faces it looks out by, in a deep round hood of its
	# own that opens to one side, on a round white plate over a drum (and a box, down to the
	# height given, of these half-widths at its foot and its top). way: where the
	# face with the green window looks
	way, opens = (unit(np.array((q[0], 0, q[2]), float)) for q in (way, opens))
	c, mesh = np.array([x, y, z], float), Mesh()
	if foot is not None:
		across = np.cross(UP, opens)
		square = lambda r, h: [c * (1, 0, 1) + UP * h + opens * a * r + across * b * r for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
		mesh += loft([square(half[0], foot - 0.02), square(half[1], y - 0.085)], "deck")
	rest = c - opens * 0.03
	mesh += lathe(rest, UP, [(-0.088, 0.206), (-0.02, 0.206)], 28, "shade") + lathe(rest, UP, [(-0.022, 0.206), (-0.012, 0.226), (0.006, 0.231), (0.012, 0.222), (0.012, 0.0)], 32, "white")
	turned = lambda k: way * math.cos(k) + np.cross(UP, way) * math.sin(k)
	rings = ((0.01, 0.21), (0.05, 0.207), (0.265, 0.108), (0.295, 0.085))
	mesh += loft([[c + UP * h + turned(math.pi / 3 * (k + 0.5)) * r for k in range(6)] for h, r in rings], "white")
	(h0, r0), (h1, r1) = rings[1], rings[2]
	outboard = 1 if np.cross(UP, way) @ opens > 0 else -1
	for k in (-1, 0, 1):
		n, flat = turned(math.pi / 3 * k), math.cos(math.pi / 6)
		face = Face(c + UP * (h0 + h1) / 2 + n * (r0 + r1) / 2 * flat, n * (h1 - h0) + UP * (r0 - r1) * flat)
		for u, v, size, paint in ((-0.012, 0.09, 0.035, "glass"), (0.045, 0.012, 0.019, "dark"), (-0.012, -0.074, 0.042, "glass" if k else "green")):
			mesh += face.ring(ellipse(size + 0.005, size + 0.005, 18, (u, v)), ellipse(size, size, 18, (u, v)), 0.005, 0.0) + face.slab(ellipse(size, size, 18, (u, v)), 0.003, 0.0, paint)
	# the hood: half a ball and a short collar, cut off at the plate
	side, middle = np.cross(UP, opens), c + UP * 0.09 - opens * 0.12
	n, rows, R = 32, 9, 0.3
	points = []
	for shell in (R, R - 0.02):
		for i in range(rows + 1):
			a = math.pi / 2 * min(1, i / (rows - 1))
			for k in range(n):
				t = 2 * math.pi * k / n
				p = middle - opens * (shell * math.cos(a) - (0.04 if i == rows else 0)) + (side * math.cos(t) + UP * math.sin(t)) * shell * math.sin(a)
				p[1] = max(p[1], y + 0.025 + 0.085 * min(1, max(0, (middle - p) @ opens / R)) + (R - shell) * 0.3)   # its lower edge rises toward its back
				points.append(p)
	m = (rows + 1) * n
	outer = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k) for i in range(rows) for k in range(n)]
	mesh += S.facing(Mesh().add(points[:m], outer, "white", True), lambda p: p - middle - opens * 0.05)
	mesh += S.facing(Mesh().add(points[m:], outer, "dark", True), lambda p: middle + opens * 0.05 - p)
	mesh += S.facing(Mesh().add(points, [(rows * n + k, rows * n + (k + 1) % n, m + rows * n + (k + 1) % n, m + rows * n + k) for k in range(n)], "white"), lambda p: opens)
	# the pivots it folds about, one on each side of it, on their arms, and the lug at its back
	for way_ in (side, -side):
		p = middle + way_ * (R - 0.004) * 0.97 - opens * 0.055
		mesh += lathe(p + UP * 0.0, way_, [(-0.02, 0.026), (0.018, 0.026), (0.024, 0.016), (0.024, 0)], 12, "white") + loft([[p + opens * a + UP * b + way_ * d for a, b in ((-0.02, 0.0), (-0.03, -0.085), (0.03, -0.085), (0.02, 0.0))] for d in (-0.05, 0.004)], "white")
	mesh += tube(middle - opens * (R - 0.01) + UP * 0.04, middle - opens * (R + 0.04) + UP * 0.05, 0.016, segments=8, paint="white")
	return mesh


# --- the hull ---------------------------------------------------------------

def port_lid(face, u, v, wide, high, open_=False):
	# A square mooring port: the bead welded round its frame, the frame, and the lid shut in it, flush, in a black seam
	outline, deep = rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2, 0.09, 4), 0.0
	if isinstance(face, Side):
		face, deep = (face.square if face.skin is S.flare else face.flattened)(wide + 0.13, high + 0.13)
	return face.ring(inset(outline, -0.062), inset(outline, -0.046), 0.014, deep) + face.slab(inset(outline, -0.014), 0.004, deep + 0.004, "black") + face.ring(inset(outline, -0.05), inset(outline, -0.012), 0.008, deep) + face.slab(outline, 0.011, deep)


def chock(face, u, v, wide, high, through=False):
	# A mooring lead: a fat black lip, straight above and below and round at its ends, swelling
	# off the plate and turning in to its throat: through the plate, or shut by a black one just off it
	mesh, points, n = Mesh(), [], 0
	steps = ((0, -0.03), (0, 0.03), (0.012, 0.065), (0.035, 0.088), (0.06, 0.095), (0.09, 0.085), (0.12, 0.06), *(((0.14, 0.02), (0.15, -0.05), (0.155, -0.2)) if through else ((0.145, 0.04), (0.155, 0.025))))
	for d, h in steps:
		loop = rectangle(u - wide / 2 + d, v - high / 2 + d, u + wide / 2 - d, v + high / 2 - d, high / 2 - d - 0.001, 12)
		n = len(loop)
		points += [face.at(x, y, h) for x, y in loop]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(steps) - 1) for i in range(n)]
	mesh.add(points, faces, "rubber", True)
	return mesh if through else mesh.add(points[-n:], [tuple(range(n))], "black")


def hull_openings():
	o, half = L["openings"], Mesh()
	for x, y, lean in o["square"][1:]:
		half += port_lid(Side(x, y, lean), 0, 0, *o["size"])
	for x, y, *size in o["oval"]:
		half += chock(Side(x, y), 0, 0, *(size or o["chock"]))
	# pipes' ends, and the deck's drains under its edge: stubs aft, flush holes along the foredeck
	proud, (hole, r) = o["outlets"]["proud"], o["drain"]
	for x, y, r in [(*p, o["outlets"]["radius"]) for p in o["outlets"]["at"]] + [(*p, r) for p in o["scuppers"] if p[0] < 0]:
		face = Side(x, y)
		half += lathe(face.at(0, 0), face.normal, [(-0.02, r), (proud, r), (proud, r * 0.78), (0.02, r * 0.78)], 10) + lathe(face.at(0, 0), face.normal, [(0.018, r * 0.8), (0.02, 0)], 10, "dark")
	for x, y, r in [(*p, hole) for p in o["scuppers"] if p[0] > 0] + [(*p, o["outlets"]["radius"]) for p in o["outlets"]["holes"]]:
		half += Side(x, y).ring(ellipse(r + 0.004, r + 0.004, 12), ellipse(r - 0.001, r - 0.001, 12), 0.009, 0.003) + Side(x, y).slab(ellipse(r, r, 12), 0.006, 0.0, "dark")
	# the plates down her side, seen as raised edges: the rafts' bulwark boards, the slot aft of the boat bay
	w = L["faces"]
	y0, y1 = w["shields"]["y"]
	for x0, x1, count in w["shields"]["runs"]:
		face = Side((x0 + x1) / 2, y0)
		for i in range(count):
			a, b = x0 + (x1 - x0) * i / count, x0 + (x1 - x0) * (i + 1) / count
			half += face.slab(along(face, a + 0.015, y0, b - 0.015, y1), 0.045, 0.02)
	x, low, high, wide = w["slot"]
	face = Side(x, low)
	half += face.slab(along(face, x - wide / 2, low, x + wide / 2, high), 0.05, 0.02)
	x, y, r = w["arc"]
	face, bow = Side(x, y), []
	for t in np.linspace(math.pi * 0.52, math.pi * 1.48, 15):
		bow.append(face.at(r * math.cos(t), r * math.sin(t), 0.0))
	half += sweep(bow, 0.018, 5)
	for x0, y0, x1, y1, proud, pitch, thick in L["panels"]["trunks"]:
		half += trunk(Side((x0 + x1) / 2, (y0 + y1) / 2), x0, x1, y0, y1, proud, pitch, thick)
	half.both()
	# the foremost port, which stands in another place on each side
	starboard, port = (port_lid(Side(*S.ports(way)[0]), 0, 0, *o["fore"]) for way in (1, -1))
	return half + starboard + port.mirrored()


def anchor():
	# The bow anchor housed under the stem: the pocket in each side for its fluke, and the lip over the hawse
	a, mesh, half = L["anchor"], Mesh(), Mesh()
	(x, y), (wide, high) = a["fairlead"]["middle"], a["fairlead"]["size"]
	mesh += stem_lead(y, wide, high, a["fairlead"]["square"])

	def skin(x, y, off):
		# On the flare, or on the stem's plate ahead of it
		low, high = 0.0, 1.0
		if x <= S.crease(y):
			return np.array([x, y, S.flare(x, y) + off])
		for _ in range(30):
			mid = (low + high) / 2
			low, high = (mid, high) if S.prow(y, mid)[0] > x else (low, mid)
		return round_stem(y, low, off)
	line = np.array(flowing(a["pocket"]["line"], 3))
	most = int(line[:, 0].argmin())
	roof, floor = line[most::-1], line[most:]   # from its after end forward, over and under
	columns, rows = [*np.linspace(roof[0, 0] + 0.004, roof[0, 0] + 0.12, 6), *np.linspace(roof[0, 0] + 0.17, 83.28, 18)], 9
	low = lambda x: np.interp(x, floor[:, 0], floor[:, 1]) if x < floor[-1, 0] else np.interp(x, [S.STEM(y) for y in np.linspace(3, 5.4, 49)], np.linspace(3, 5.4, 49)) + 0.012
	points = [skin(x, y, 0.035) for x in columns for y in np.linspace(np.interp(x, roof[:, 0], roof[:, 1]), low(x), rows)]
	faces = [(i * rows + j, i * rows + j + 1, (i + 1) * rows + j + 1, (i + 1) * rows + j) for i in range(len(columns) - 1) for j in range(rows - 1)]
	half += S.facing(Mesh().add(points, faces, "black", True), lambda c: (0, 0, 1))
	half += sweep([skin(x, y, 0.012) for x, y in line], 0.03, 8, "black")
	half += sweep([skin(x, y, 0.035) for x, y in flowing(a["pocket"]["bead"], 4)], 0.008, 6, "black")
	mesh += half.both()
	mesh += chin(skin)
	line = [(-s, y) for s, y in a["lip"]["line"][:0:-1]] + a["lip"]["line"]
	lip = [round_stem(y, s, a["lip"]["off"]) for s, y in flowing(line, 5)[:len(line) // 2 * 5 - 1:-1]]   # from its end up to the middle
	mesh += sweep(lip + [p * PORT for p in lip[-2::-1]], a["lip"]["radius"], 12, "rubber")
	# the hawse's black mouth across the stem's plate, turned back round its sides
	ys, n = [5.05, 4.8, 4.55, 4.3], 9
	points = [round_stem(y, s, 0.025) for y, far in zip(ys, (0.62, 0.62, 0.62, 0.62)) for s in np.linspace(-far, far, n)]
	mesh += S.facing(Mesh().add(points, [(n * i + j, n * i + j + 1, n * i + j + n + 1, n * i + j + n) for i in range(len(ys) - 1) for j in range(n - 1)], "black"), lambda c: (1, 0, 4 * c[2]))
	return mesh + bower("stem")


def chin(skin):
	# The casting under the stem's anchor: from the plating either side out ahead of the stem, square with its edges rounded,
	# its foot running up and forward from the stem
	c, rings = L["anchor"]["chin"], []
	front, breadth, leaves, r = S.kept(S.monotone(c["front"])), S.kept(S.monotone(c["half"])), S.kept(S.monotone(c["foot"])), c["round"]
	for y in np.linspace(c["front"][0][0], c["front"][-1][0], 33):
		x, wide = front(y), breadth(y)
		foot = skin(min(leaves(y), S.STEM(y) - 0.02), y, 0.02)
		start = max(foot[2], 0.03)
		wide = max(wide, start + 0.02)
		q = min(r, wide - 0.01, (x - foot[0]) * 0.6)
		corner = [(x - q + q * math.cos(t), wide - q + q * math.sin(t)) for t in np.linspace(math.pi / 2, 0, 7)]
		side = [(foot[0] + (corner[0][0] - foot[0]) * t, start + (wide - start) * (1 - (1 - t) ** 3)) for t in np.linspace(0, 1, 9)[:-1]]
		half = [(p, y, q) for p, q in side + corner]
		rings.append(half + [(p, y, -q) for p, _, q in half[::-1]])
	n = len(rings[0])
	faces = [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j) for i in range(len(rings) - 1) for j in range(n - 1)]
	# (its rings run from starboard round the front to port, so its faces look outward as they are wound)
	return Mesh().add([p for ring in rings for p in ring], faces, "black", True) + S.facing(Mesh().add(rings[-1], [(j, j + 1, n - 2 - j, n - 1 - j) for j in range(n // 2 - 1)], "black"), lambda p: (0, 1, 0)) + S.facing(Mesh().add(rings[0], [(j, j + 1, n - 2 - j, n - 1 - j) for j in range(n // 2 - 1)], "black"), lambda p: (0, -1, 0))


def flowing(points, steps):
	# A smooth curve through points, `steps` to each stretch: a cubic that leaves each along its neighbours' chord
	p = np.array(points, float)
	at = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	way = np.gradient(p, at, axis=0, edge_order=2)
	out = []
	for k, long_ in enumerate(np.diff(at)):
		for t in np.arange(steps) / steps:
			out.append((1 + 2 * t) * (1 - t) ** 2 * p[k] + t * (1 - t) ** 2 * long_ * way[k] + t * t * (3 - 2 * t) * p[k + 1] + t * t * (t - 1) * long_ * way[k + 1])
	return [*out, p[-1]]


def bower(name):
	# A stockless anchor: the crown a box hollow underneath, ribbed, the shank's square end in its middle; two flukes, each
	# with a plate up either face from the crown's edge; and the shank, square to neither, into the hawse
	b, mesh = L["anchor"]["bower"], Mesh()
	(h, g, foot, top), (root, tip) = b["crown"], b["thick"]
	box_ = lambda c, f, d: between([min(v) for v in (c, f, d)], [max(v) for v in (c, f, d)], "black")
	outer, inner = rectangle(-h, -g, h, g), rectangle(-h + 0.08, -g + 0.07, h - 0.08, g - 0.07)
	under = Face((0, foot, 0), (0, -1, 0), (0, 0, 1))
	drawn = lambda f: 1 + (b["taper"] / g - 1) * (f - foot) / (top - foot)   # its depth at a height, as a share of that at its foot
	mesh += under.sheet(outer, [inner], "black")
	deep = foot + 0.22
	hollow = [(c, f, d * drawn(f)) for f in (foot, deep) for c, d in inner]
	mesh += S.facing(Mesh().add(hollow, [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)] + [(4, 5, 6, 7)], "black"), lambda p: (-p[0] * g, 0, -p[2] * h) if p[1] < deep - 0.01 else (0, -1, 0))
	ends = [[(c, f, d * drawn(f)) for c, d in outer] for f in (foot, top)]
	mesh += S.facing(loft(ends, "black", caps=(False, True)), lambda p: (p[0] * g, p[1] - foot, p[2] * h) if p[1] < top - 1e-6 else (0, 1, 0))

	def lug(at, along, out, long_, wide, high=0.05):
		# A pointed lug standing out of the foot's edge: three-cornered, `high` thick up from the foot, where it starts at
		# the edge itself, and following the wall in above that
		at, along, out = (np.array(v, float) for v in (at, along, out))
		drawn_in = abs(at @ out) - abs(at @ out) * (drawn(foot + high) if out[2] else 1) + 0.01
		three = lambda back: [at - along * wide - out * back, at - along * 0.015 + out * long_, at + along * 0.015 + out * long_, at + along * wide - out * back]
		return loft([[p + (0, k, 0) for p in three(back)] for k, back in ((0.0, 0.0), (high, drawn_in))], "black")
	(long_, wide), (at_, up_, broad) = b["nub"], b["back"]
	mesh += lug((at_, foot, -g), (1, 0, 0), (0, 0, -1), up_, broad)
	for s in (1, -1):
		# (a rib's edge runs level with the foot across her middle, and up into the crown toward either side)
		rib = [(-0.27, deep - 0.05), (-0.2, foot + 0.06), (-0.15, foot + 0.01), (0.15, foot + 0.01), (0.2, foot + 0.06), (0.27, deep - 0.05), (0.2, deep + 0.02), (-0.2, deep + 0.02)]
		rib = [(math.copysign(min(abs(d), (g - 0.05) * drawn(f)), d), f) for d, f in rib]
		mesh += loft([[(s * b["rib"] + w, f, d) for d, f in rib] for w in (-0.025, 0.025)], "black")
		mesh += box_((s * b["cheek"] - 0.02, s * b["cheek"] + 0.02), (foot + 0.09, deep + 0.01), (-0.17, 0.17))
		mesh += box_(sorted((s * (b["cheek"] + 0.01), s * (b["rib"] - 0.01))), (foot + 0.1, deep + 0.01), (-0.02, 0.02))
		mesh += lug((s * h, foot, 0), (0, 0, 1), (s, 0, 0), long_, wide)
		(c, up, broad) = b["lug"]
		mesh += lug((s * c, foot, g), (1, 0, 0), (0, 0, 1), up, broad)
		# the fluke: a ridge round its edge, bevelled up to its thickness either side
		thick = lambda f: root + (tip - root) * f / b["fluke"][2][1]
		ridge = [(c, top - 0.04 if f == 0 else f) for c, f in b["fluke"]]
		within = inset(ridge, b["bevel"])
		flat = lambda way: [(s * c, f, way * thick(max(f, 0))) for c, f in within]
		m = len(ridge)
		faces = [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)]
		centre = np.array([s * sum(c for c, _ in ridge) / m, sum(f for _, f in ridge) / m, 0])
		for way in (1, -1):
			blade = Mesh().add([(s * c, f, 0.0) for c, f in ridge] + flat(way), faces + [tuple(range(m, 2 * m))], "black")
			mesh += S.facing(blade, lambda p: (0.4 * (p[0] - centre[0]), 0.4 * (p[1] - centre[1]), way))
		c = (b["fluke"][0][0] + b["fluke"][-1][0]) / 2
		for way in (1, -1):
			mesh += loft([[(s * (c + w), top - 0.04, way * 0.02), (s * (c + w), top - 0.04, way * g * drawn(top - 0.04) * 0.97), (s * (c + w), b["web"], way * thick(b["web"]) * 0.9)] for w in (-0.035, 0.035)], "black")
	mesh += box_((-0.13, 0.13), (foot + 0.05, deep + 0.01), (-0.13, 0.13))
	way = unit(b["shank"])
	mesh += box(way * 0.5, (0.3, 1.0, 0.3), basis_along(way), "black")
	at, ways = S.anchor(name)
	return mesh.moved(ways, at)


def basis_along(way):
	# Three ways square to each other, the second along `way`
	a, b, n = basis(way)
	return [a, n, b]


def port_anchor():
	# The second anchor, to port: a cone of plate from the flare out to a ring, square to the pull of the chain, the
	# rounded lip welded on it round the hawse, and the anchor drawn up against that. (The lip's outline starts behind the
	# bore's floor: one that crosses itself is turned inside out)
	n, b = 48, L["anchor"]["bolster"]
	foot, ring, middle, way = S.bolster([2 * math.pi * k / n for k in range(n)])
	# (its foot runs on a little way inside the plating)
	foot = [p + unit(p - q) * 0.06 for p, q in zip(foot, ring)]
	faces, axis = [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], unit(middle - sum(foot) / n)
	mesh = S.facing(Mesh().add(foot + ring, faces, "bolster", True), lambda p: p - middle - axis * ((p - middle) @ axis))
	r, deep = b["ring"]["radius"], b["lip"]
	start = unit(ring[0] - middle)
	profile = [(-0.32, r - 0.28), (-0.03, r - 0.01), (0.0, r + 0.008), (0.015, r + 0.008), (0.02, r - 0.004), (deep * 0.5, r - 0.015), (deep * 0.85, r - 0.06), (deep, r - 0.13), (deep * 0.9, r - 0.21), (deep * 0.5, r - 0.27), (-0.12, r - 0.31), (-0.3, r - 0.32), (-0.3, 0)]
	return mesh + lathe(middle, way, profile, n, "black", start=start) + bower("port")


def round_stem(y, share, off):
	# A point so far off the plate rolled round the stem, square to it: `share` of the way round to its weld
	turn = S.prow(y, min(1.0, share + 0.1)) - S.prow(y, max(-1.0, share - 0.1))
	n = np.cross(S.prow(y + 0.2, share) - S.prow(y - 0.2, share), turn)
	return S.prow(y, share) + unit(n * (1 if n[0] > 0 else -1)) * off


def stem_lead(middle, long_, wide, square):
	# The rounded black lead in the stem, bent round its plate
	slope = (S.STEM(middle + 0.4) - S.STEM(middle - 0.4)) / 0.8

	def at(across, up, off):
		y = middle + up / math.hypot(1, slope)
		way = S.nose(round(y, 6))
		along = np.r_[0, np.cumsum(np.hypot(*np.diff(way, axis=0).T))]
		return round_stem(y, math.copysign(float(np.interp(abs(across), along, np.linspace(0, 1, len(way)))), across), off)
	turns = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	rounded = lambda v: np.sign(v) * np.abs(v) ** (2 / square)
	outline = lambda d: np.stack([rounded(np.cos(turns)) * (wide / 2 + d), rounded(np.sin(turns)) * (long_ / 2 + d)], 1).tolist()
	loops = [(outline(d), h) for d, h in ((0.0, -0.03), (0.0, 0.03), (-0.02, 0.055), (-0.05, 0.065), (-0.08, 0.055), (-0.11, 0.025), (-0.12, 0.012))]
	n = len(turns)
	faces = [(k * n + i, (k + 1) * n + i, (k + 1) * n + (i + 1) % n, k * n + (i + 1) % n) for k in range(len(loops) - 1) for i in range(n)]
	lip = Mesh().add([at(x, y, h) for loop, h in loops for x, y in loop], faces, "rubber", True)
	return lip + S.facing(Mesh().add([at(x * s, y * s, 0.012) for s in (1, 0.5) for x, y in loops[-1][0]] + [at(0, 0, 0.012)], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [(n + i, n + (i + 1) % n, 2 * n) for i in range(n)], "black"), lambda c: (1, -0.6, 3 * c[2]))


def _lead(face, wide, high, lip=0.13):
	# A rounded black lead across the stem
	outer, crown, inner = (ellipse(wide / 2 + d, high / 2 + d, 28) for d in (0.02, -lip * 0.5, -lip))
	n = len(outer)
	points = [face.at(x, y, h) for outline, h in ((outer, -0.35), (outer, 0.02), (crown, 0.12), (inner, 0.03), (inner, 0.012)) for x, y in outline]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(4) for i in range(n)]
	return Mesh().add(points, faces, "rubber", True).add([face.at(x, y, 0.012) for x, y in inner], [tuple(range(n))], "black")


def rollers(face, u, v, wide, high):
	# A fairlead: a dark mouth with a roller up each side and one along its head and foot, held at the corners
	mouth = rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2)
	mesh = face.ring(inset(mouth, -0.05), mouth, 0.03, 0.01) + face.slab(mouth, 0.008, 0.0, "black")
	for s in (1, -1):
		mesh += tube(face.at(u + s * (wide / 2 - 0.06), v - high / 2 + 0.03, 0.05), face.at(u + s * (wide / 2 - 0.06), v + high / 2 - 0.03, 0.05), 0.05, segments=10, paint="dark")
		mesh += tube(face.at(u - wide / 2 + 0.03, v + s * (high / 2 - 0.06), 0.03), face.at(u + wide / 2 - 0.03, v + s * (high / 2 - 0.06), 0.03), 0.045, segments=10, paint="dark")
		for t in (1, -1):
			a, b = u + s * wide / 2, v + t * high / 2
			mesh += face.slab(rectangle(min(a, a - s * 0.09), min(b, b - t * 0.08), max(a, a - s * 0.09), max(b, b - t * 0.08)), 0.11, 0.0)
	return mesh


def transom():
	# The lids, lips, hatch and lamps on her stern
	o, t = L["openings"]["transom"], L["hull"]["transom"]
	face = Face((t["knuckle"][0], t["knuckle"][1], 0), (-(t["deck"][1] - t["knuckle"][1]), -(t["knuckle"][0] - t["deck"][0]), 0))
	flat = lambda z, y: face.flat(put(face, y=y, z=z))
	mesh = Mesh()
	for i, (z, y) in enumerate(o["square"]):
		mesh += port_lid(face, *flat(z, y), *o["size"])
	for z, y, wide, high in o["rollers"]:
		mesh += rollers(face, *flat(z, y), wide, high)
	for z, y in o["drains"]:
		mesh += face.slab(ellipse(0.05, 0.05, 10, flat(z, y)), 0.008, 0.0, "black")
	for z, y in o["oval"]:
		mesh += chock(face, *flat(z, y), *o["chock"], through=True)
	z0, y0, z1, y1 = o["hatch"]
	hatch = across(face, z0, y0, z1, y1, 0.18)
	mesh += face.ring(inset(hatch, -0.035), hatch, 0.03, 0.01) + face.ring(hatch, inset(hatch, 0.05), 0.008, 0.0, "black") + face.slab(inset(hatch, 0.018), 0.02, 0.0)
	for z, y, wide, high in o["lamps"]:
		mesh += strip(face, *flat(z, y), wide, high)
	return mesh


# --- the houses -------------------------------------------------------------

def pane(face, corners, wiper=None):
	# A bridge window: the glass sunk behind a rounded frame of bolted bar. `wiper` is which end its wiper hangs at
	# (-1 or 1 along the face), how far in from that edge the motor is and how far in the blade
	c = [np.asarray(q, float) for q in corners]
	if area(c) < 0:
		c = c[::-1]
	outer, inner = rounded(inset(c, -0.085), 0.12, 3), rounded(inset(c, 0.0), 0.07, 3)
	mesh = face.ring(outer, inner, 0.04, 0.01)
	mesh += face.slab(inner, 0.018, 0.0, "glass", "dark")
	mesh += _heads(face, rounded(inset(c, -0.045), 0.1, 3), 0.11, 0.009, 0.046)
	u0, u1, v0, v1 = min(q[0] for q in c), max(q[0] for q in c), min(q[1] for q in c), max(q[1] for q in c)
	if not wiper:
		return mesh
	end, motor, tip = wiper
	edge = u1 if end > 0 else u0
	m, t = edge - end * motor, edge - end * tip
	mesh += face.slab(rectangle(m - 0.08, v1 + 0.04, m + 0.08, v1 + 0.1), 0.1, 0.0, "black") + face.slab(rectangle(m - 0.03, v1 - 0.01, m + 0.03, v1 + 0.05), 0.085, -0.04, "black")
	knee = (t, v1 - 0.4 * (v1 - v0))
	for k in (-0.025, 0.025):
		mesh += tube(face.at(m + k, v1 + 0.02, 0.07), face.at(knee[0] + k, knee[1], 0.05), 0.009, segments=6, paint="black")
	mesh += face.slab(rectangle(knee[0] - 0.035, knee[1] - 0.02, knee[0] + 0.035, knee[1] + 0.02), 0.06, -0.035, "black")
	mesh += face.slab(rectangle(t - 0.011, v0 + 0.04, t + 0.011, v1 - 0.05), 0.045, -0.02, "black")
	# the washers' bent pipes over the glass, two to a long window
	for f in ((0.28, 0.65) if u1 - u0 > 1.1 else (0.45,)):
		u = u0 + f * (u1 - u0)
		mesh += sweep([face.at(u - 0.045, v1 + 0.085, 0.02), face.at(u - 0.045, v1 + 0.085, 0.08), face.at(u, v1 + 0.075, 0.09), face.at(u + 0.03, v1 + 0.03, 0.08)], 0.009, 5, "black")
	return mesh


def visor(face, u0, u1, v0, v1, deep):
	# The hollow cover over the wipers' motors: a top, a front and two ends of plate
	mesh = face.slab(rectangle(u0, v0, u1, v1), deep, 0.012 - deep)
	mesh += face.slab(rectangle(u0 + 0.002, v1 - 0.012, u1 - 0.002, v1 - 0.002), deep - 0.005, 0.02)
	for u in (u0 + 0.006, u1 - 0.016):
		mesh += face.slab(rectangle(u, v0 + 0.002, u + 0.01, v1 - 0.006), deep - 0.009, 0.02)
	return mesh


def windows():
	h, w = F["house"], L["windows"]
	sill, eave = h["sill"], h["eave"]
	front = band((sill[1], sill[0], sill[2]), (sill[1], sill[0], -sill[2]), (eave[1], eave[0], -eave[2]), (eave[1], eave[0], eave[2]))
	mesh = Mesh()
	port = np.sign(front.flat(put(front, y=sill[0], z=-1))[0] - front.flat(put(front, y=sill[0], z=1))[0])
	for i, q in enumerate(w["front"]):
		# each wiper at its window's port end, the port short window's at its other
		mesh += pane(front, [front.flat(put(front, y=y, z=z)) for z, y in q], (port if i else -port, 0.11, 0.11))
	cover = w["visor"]
	low, high = cover["height"]
	on = lambda z, y: front.flat(put(front, y=y, z=z))
	for z0, z1 in cover["front"]:
		(u0, v0), (u1, v1) = on(z0, low), on(z1, high)
		mesh += visor(front, min(u0, u1), max(u0, u1), v0, v1, cover["deep"])
	for z in cover["boxes"]["front"]:
		mesh += _slab(front, *on(z, high + 0.05), 0.13, 0.08, 0.13)
	half = Mesh()
	a, b, c, d = (sill[3], sill[0], sill[4]), (sill[1], sill[0], sill[2]), (eave[1], eave[0], eave[2]), (eave[3], eave[0], eave[4])
	slant = band(b, a, d, c)
	if slant.normal[2] < 0:
		slant = band(a, b, c, d)
	# three windows across the slanting face, by their middles' x
	for x, top, wide in w["side"]:
		u, v1 = slant.flat(put(slant, x=x, y=top))
		v0 = slant.flat(put(slant, x=x, y=17.0))[1]
		half += pane(slant, rectangle(u - wide / 2, v0, u + wide / 2, v1), (np.sign(slant.flat(put(slant, x=x + 1, y=top))[0] - u), 0.24, 0.07))
	(u0, v0), (u1, v1) = (slant.flat(put(slant, x=x, y=y)) for x, y in zip(cover["side"], (low, high)))
	half += visor(slant, min(u0, u1), max(u0, u1), v0, v1, cover["deep"])
	half += _slab(slant, *slant.flat(put(slant, x=cover["boxes"]["side"], y=high + 0.05)), 0.13, 0.08, 0.13)
	# the wings' windows and door, each side
	q = L["faces"]["house"]
	for leaf in q["doors"]:
		leaf = along(HOUSE, *_swap(leaf))
		half += door(HOUSE, leaf) + brow(HOUSE, leaf)
	x0, x1, y0, y1 = q["ladder"]
	(u0, v0), (u1, v1) = HOUSE.flat(put(HOUSE, x=x0, y=y0)), HOUSE.flat(put(HOUSE, x=x1, y=y1))
	half += ladder(HOUSE, u0, u1, v0, v1) + lifering(HOUSE, *HOUSE.flat(put(HOUSE, x=q["ring"][0], y=q["ring"][1])))
	for x, y, wide, high in q["boxes"]:
		half += _slab(HOUSE, *HOUSE.flat(put(HOUSE, x=x, y=y)), wide, high, 0.1)
	for x, y in q["lamps"]:
		half += lamp(HOUSE, *HOUSE.flat(put(HOUSE, x=x, y=y)))
	# the tall locker in the corner, the raised panel under the roof's edge, the weld before it
	x0, x1, deep, tiers = q["locker"]
	for y0, y1 in tiers:
		half += locker(HOUSE, along(HOUSE, x0, y0, x1, y1), deep)
	half += _rolled(q["panel"])
	x, y0, y1 = q["weld"]
	(u, v0), (_, v1) = HOUSE.flat(put(HOUSE, x=x, y=y0)), HOUSE.flat(put(HOUSE, x=x, y=y1))
	half += HOUSE.slab(rectangle(u - 0.011, v0, u + 0.011, v1), 0.006, 0.005)
	# on the wall behind it: a lamp, the lifebuoy and a telephone's box
	on = lambda z, y: CORNER.flat(put(CORNER, y=y, z=z))
	d = q["corner"]
	half += lamp(CORNER, *on(*d["lamp"])) + lifering(CORNER, *on(*d["ring"]))
	u, v = on(*d["box"])
	half += locker(CORNER, rectangle(u - 0.11, v - 0.16, u + 0.11, v + 0.16), 0.14, seam=False) + CORNER.slab(rectangle(u - 0.08, v - 0.13, u + 0.08, v + 0.13), 0.145, -0.1, "dark")
	half.both()
	return mesh + half


def _rolled(q):
	# The sheet let into the roof's edge beside the bridge, its top and foot rolled back
	(x0, foot, x1, top), (face, deep), r = q["mouth"], q["deep"], q["roll"]
	turn = math.acos(1 - (deep - face) / r)
	bend = np.linspace(0, turn, 7)
	rise = r * math.sin(turn)
	low, high = foot + 0.008, top + 0.004
	line = [(low + rise - r * math.sin(t), -face - r * (1 - math.cos(t))) for t in bend[::-1]] + [(high - rise + r * math.sin(t), -face - r * (1 - math.cos(t))) for t in bend]
	at = lambda x, y, d: put(HOUSE, x=x, y=y) + HOUSE.normal * d
	n = len(line)
	points = [at(x, y, d) for x in (x0 + 0.006, x1 - 0.006) for y, d in line]
	return S.facing(Mesh().add(points, [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)], smooth=True), lambda p: HOUSE.normal)


def _swap(q):
	# [x0, x1, y0, y1] as two corners
	return q[0], q[2], q[1], q[3]


def arrays():
	# The four big radar faces on the bridge, the pair along her sides under it, and the small ones up the mast
	a, half = L["arrays"], Mesh()
	for name, face in (("fore", FOREWARD), ("aft", AFTWARD)):
		corners = [put(face, y=y, z=z) for _, y, z in a[name]]
		half += _radar(face, [face.flat(p) for p in corners], a["proud"], a["sides"])
	face = Side((a["side"][0][0] + a["side"][1][0]) / 2, 12.2)
	half += _radar(face, [face.flat(p) for p in a["side"]], a["low"]["proud"], a["low"]["sides"])
	# the plain cover on the hangar's side, no radar
	(x1, y1), _, (x0, y0), _ = a["after"]
	face = Side((x0 + x1) / 2, (y0 + y1) / 2)
	half += bolted_cover(face, along(face, x0, y0, x1, y1))
	half.both()
	# up the mast: ahead and astern on its slanting faces, and each side
	m = L["mast"]
	(y0, xf, zf, xa, za), (y1, tf, wf, ta, wa) = m["foot"], m["top"]
	sides = {"front": Face(((xf + tf) / 2, (y0 + y1) / 2, 0), (1, (xf - tf) / (y1 - y0), 0)), "back": Face(((xa + ta) / 2, (y0 + y1) / 2, 0), (-1, (ta - xa) / (y1 - y0), 0))}
	flank = Face(((xf + xa) / 2, y0, (zf + za) / 2), np.cross(np.subtract((tf, y1, wf), (xf, y0, zf)), np.subtract((xa, y0, za), (xf, y0, zf))) * 1.0)
	if flank.normal[2] < 0:
		flank = Face(flank.origin, -flank.normal)
	flat = Mesh()
	pitch = a["mast"]["pitch"]
	for (x0, low, x1, high), spacing in zip(a["mast"]["side"], pitch):
		q = [flank.flat(put(flank, x=x, y=y)) for x, y in ((x0, low), (x1, low), (x1, high), (x0, high))]
		flat += _tile(flank, q, spacing)
	flat.both()
	for (top, z0, z1, low), spacing in zip(L["faces"]["mast"]["panels"], pitch):
		face = sides["front"]
		flat += _tile(face, across(face, z0, low, z1, top), spacing)
	for (z0, low, z1, high), spacing in zip(a["mast"]["front"], pitch):
		face = sides["back"]
		flat += _tile(face, across(face, z0, low, z1, high), spacing)
	return half + flat


def _radar(face, corners, proud, sides):
	# A radar's cover, moulded in one piece: sides standing nearly square off the
	# plating, their edges and corners rounded, inside a narrow bolted flange.
	# sides: how far in from the outline their foot stands, their head where the
	# rounding starts, and the flat face
	c = [np.asarray(q, float) for q in corners]
	if area(c) < 0:
		c = c[::-1]
	flange, foot, head, flat = L["arrays"]["flange"], *sides
	mesh = face.ring(inset(c, -flange), inset(c, foot + 0.06), 0.025)
	turn_ = flat - head
	profile = [(foot, 0.02), (head, proud - turn_)] + [(flat - turn_ * math.cos(t), proud - turn_ * (1 - math.sin(t))) for t in (math.radians(a) for a in (22, 45, 68, 90))]
	profile.append((flat + 0.03, proud))
	loops = [[face.at(x, y, h) for x, y in rounded(inset(c, d), 0.12 - 0.4 * (d - foot), 3)] for d, h in profile]
	n = len(loops[0])
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(loops) - 1) for i in range(n)]
	mesh.add([p for q in loops for p in q], faces, "panel", True).add(loops[-1], [tuple(range(n))], "panel")
	return mesh + _studs(face, inset(c, (foot - flange) / 2), 0.127, 0.022, 0.025)


def _studs(face, outline, spacing, radius, height, closed=True):
	# Round bolt heads along an outline
	out = Mesh()
	for i in range(len(outline) if closed else len(outline) - 1):
		a, b = np.asarray(outline[i], float), np.asarray(outline[(i + 1) % len(outline)], float)
		count = max(2, round(float(np.linalg.norm(b - a)) / spacing))
		for k in range(count):
			_stud(out, face, a + (b - a) * k / count, radius, height)
	return out


def _stud(out, face, q, radius, height):
	n = 7
	ring = lambda r, h: [face.at(q[0] + r * math.cos(t), q[1] + r * math.sin(t), h) for t in (2 * math.pi * m / n for m in range(n))]
	out.add(ring(radius, height - 0.004) + ring(radius * 0.7, height + radius * 0.8), [(m, (m + 1) % n, n + (m + 1) % n, n + m) for m in range(n)] + [tuple(range(n, 2 * n))], "grey")


def _heads(face, outline, spacing, radius, height):
	# The same heads round a closed outline with rounded corners, evenly all the way
	p = np.array(list(outline) + [outline[0]], float)
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	out = Mesh()
	for d in np.linspace(0, run[-1], round(run[-1] / spacing), endpoint=False):
		_stud(out, face, [np.interp(d, run, p[:, k]) for k in (0, 1)], radius, height)
	return out


TILE = 0.048   # how proud the mast's plates stand


def _tile(face, corners, spacing=0.06):
	# A thin plate laid on the wall, its bolts just inside its edge
	c = [np.asarray(q, float) for q in corners]
	if area(c) < 0:
		c = c[::-1]
	return face.slab(c, TILE, 0.02, "panel", "grey") + _studs(face, inset(c, 0.028), spacing, 0.008, TILE + 0.004)


def bridge_front():
	# What stands on the bridge's front, its slanting faces and the platform before it
	w, mesh, half = L["faces"], Mesh(), Mesh()
	h = w["horns"]
	u, v = FRONT.flat(put(FRONT, y=h["at"][0], z=h["at"][1]))
	(wide, tall, corner), r, (pitch, thick) = h["plate"], h["radius"], h["slats"]
	half += FRONT.slab(rectangle(u - wide / 2, v - tall / 2, u + wide / 2, v + tall / 2, corner, 4), 0.02) + FRONT.slab(ellipse(r, r, 24, (u, v)), 0.024, 0.0, "dark")
	for k in range(-round(r / pitch) + 1, round(r / pitch)):
		reach = math.sqrt(r * r - (k * pitch) ** 2)
		half += FRONT.slab(rectangle(u - reach, v + k * pitch - thick / 2, u + reach, v + k * pitch + thick / 2), 0.03, 0.022, "shade")
	d = w["diagonal"]
	on = lambda z, y: FOREWARD.flat(put(FOREWARD, y=y, z=z))
	starboard, port = Mesh(), Mesh()
	for own, q in ((starboard, d), (port, d["port"])):
		for z0, z1, y0, y1 in q["doors"]:
			leaf = across(FOREWARD, z0, y0, z1, y1)
			own += flush_door(FOREWARD, leaf, 0.016, mark=0.33) + brow(FOREWARD, leaf, 0.09)
		for p in q["lamps"]:
			own += lamp(FOREWARD, *on(*p))
		for p in q["hoods"]:
			own += hooded(FOREWARD, *on(*p))
		u, v = on(*q["hook"])
		own += sweep([FOREWARD.at(u, v + 0.07, -0.01), FOREWARD.at(u, v + 0.07, 0.1), FOREWARD.at(u, v - 0.07, 0.1), FOREWARD.at(u, v - 0.07, -0.01)], 0.011, 8)
	a, b = (np.array(FOREWARD.flat(put(FOREWARD, y=y, z=z))) for z, y in d["weld"])
	half += FOREWARD.slab(ordered([a + (0, 0.01), a - (0, 0.01), b - (0, 0.01), b + (0, 0.01)]), 0.006, 0.005)
	z0, z1, y0, y1 = d["cover"]
	starboard += _cover(FOREWARD, across(FOREWARD, z0, y0, z1, y1), 0.14) + lifering(FOREWARD, *on(*d["ring"]), line=(0.1, 0.17, 0.0), clips=True)
	# a short steel mast on its bracket, both sides together, the wall's cut edge, a black line
	# running down the corner from the wing's foot, a drain
	z, y0, y1, out = d["mast"]
	k = put(FOREWARD, y=y0, z=z) + FOREWARD.normal * (1, 0, 1) * out
	wall = put(FOREWARD, y=y0 + 0.02, z=z)
	starboard += tube(k - UP * 0.04, k + UP * (y1 - y0), 0.042, segments=16, paint="rail") + tube(wall, k + (0, 0.0, 0), 0.03, segments=8) + tube(wall - UP * 0.16, k - UP * 0.01, 0.018, segments=6) + _slab(FOREWARD, *FOREWARD.flat(wall - UP * 0.07), 0.12, 0.26, 0.015)
	starboard += sweep([k - UP * 0.03, k + (0.03, -0.16, 0.03), k + (0.0, -0.24, 0.0), wall + (0.01, -0.2, 0.01)], 0.012, 6, "black")
	mesh += starboard + port.mirrored()
	ends = [S.hull_corner(y, F["fore"], 1, 0.0)[2] for y in d["edge"]]
	run = [FOREWARD.flat(put(FOREWARD, y=y, z=z)) for y, z in zip(d["edge"], ends)]
	for a, b in zip(run, run[1:]):
		half += FOREWARD.slab(ordered([(a[0] - 0.012, a[1]), (a[0] + 0.012, a[1]), (b[0] + 0.012, b[1]), (b[0] - 0.012, b[1])]), 0.012, 0.01, "black")
	z, y = d["drain"]
	half += FOREWARD.slab(ellipse(0.03, 0.03, 12, FOREWARD.flat(put(FOREWARD, y=y, z=z))), 0.006, 0.01, "dark")
	half += wing_side(w["wing"], d["plate"])
	q = w["waist"]
	for z0, z1, y0, y1 in q["doors"]:
		leaf = across(WAIST, z0, y0, z1, y1)
		half += flush_door(WAIST, leaf, 0.03) + brow(WAIST, leaf)
	for z0, y0, z1, y1 in q["boxes"]:
		box_ = across(WAIST, z0, y0, z1, y1)
		(u0, v0), (u1, v1) = np.min(box_, axis=0), np.max(box_, axis=0)
		half += WAIST.slab(box_, 0.08, 0.01) + _slab(WAIST, (u0 + u1) / 2, v0 - 0.01, 0.07, 0.06, 0.105)
	for z, y in q["drains"]:
		half += WAIST.slab(ellipse(0.03, 0.03, 12, WAIST.flat(put(WAIST, y=y, z=z))), 0.006, 0.01, "dark")
	# to starboard alone: the covers, the wide one's seam, the alarm's red horn beside its bottle and lamp, a lifebuoy
	for z0, z1, y0, y1 in q["covers"]:
		mesh += _cover(WAIST, across(WAIST, z0, y0, z1, y1), 0.14)
	z, y0, y1 = q["seam"]
	mesh += WAIST.slab(across(WAIST, z - 0.007, y0, z + 0.007, y1), 0.1435, -0.13, "dark")
	u, v = WAIST.flat(put(WAIST, y=q["horn"][1], z=q["horn"][0]))
	mesh += _slab(WAIST, u, v, 0.1, 0.1, 0.05) + lathe(WAIST.at(u, v, 0.05), WAIST.normal, [(0, 0.035), (0.06, 0.04), (0.16, 0.075), (0.165, 0.065), (0.13, 0.03), (0.13, 0)], 14, "red") + lathe(WAIST.at(u, v, 0.178), WAIST.normal, [(0.0, 0.03), (0.008, 0.03), (0.008, 0.0)], 14, "dark")
	bottle = WAIST.at(u - 0.14, v - 0.18, 0.07)
	mesh += lathe(bottle, UP, [(0, 0.03), (0.01, 0.042), (0.24, 0.042), (0.26, 0.025), (0.3, 0.025)], 14) + lathe(bottle + UP * 0.3, UP, [(0, 0.034), (0.05, 0.034), (0.075, 0.02), (0.08, 0)], 14, "red") + _slab(WAIST, u - 0.14, v - 0.05, 0.05, 0.16, 0.05)
	mesh += lifering(WAIST, *WAIST.flat(put(WAIST, y=q["ring"][1], z=q["ring"][0])))
	for z in q["lamps"]:
		half += lamp(WAIST, *WAIST.flat(put(WAIST, y=q["lamp_y"], z=z)))
	# the platform: its front, and its sides
	p, q = w["platform"], F["platform"]
	(yt, x0, z0, x1, z1), (yb, x2, z2, x3, z3) = q["top"], q["foot"]
	face = Face((x0, yt, 0), (1, (x2 - x0) / (yt - yb), 0))
	put_ = lambda z, y: face.flat(put(face, y=y, z=z))
	z, y = p["knobs"]
	half += nozzle(face, *put_(z, y))
	a0, b0, a1, b1 = p["plate"]
	mesh += face.slab(across(face, a0, b0, a1, b1), 0.05, -0.03, "pot")
	for a in (a0 - 0.03, a1 + 0.03):
		for b in (b0 + 0.03, b1 - 0.03):
			mesh += tube(face.at(*put_(a, b), -0.01), face.at(*put_(a, b), 0.056), 0.012, segments=6)
	# the red lamp on its collar, its horn below, on a short arm
	foot = put(face, y=p["red"][1], z=p["red"][0])
	tip = foot + (0.17, 0.0, 0.0)
	mesh += _slab(face, *put_(*p["red"]), 0.08, 0.1, 0.02) + tube(foot, tip, 0.02, segments=8)
	mesh += lathe(tip, UP, [(-0.05, 0.03), (-0.03, 0.048), (0.0, 0.05), (0.01, 0.04)], 16) + lathe(tip, UP, [(0.005, 0.038), (0.05, 0.038), (0.075, 0.028), (0.08, 0.0)], 16, "red")
	mesh += lathe(tip - UP * 0.04, (0.55, -1, 0), [(0, 0.022), (0.1, 0.026), (0.16, 0.036), (0.2, 0.038), (0.2, 0.03), (0.12, 0.022)], 14)
	mesh += lamp(face, *put_(*p["lamp"]), 0.285, 0.17)
	for a0, b0, a1, b1 in p["boxes"]:
		q = across(face, a0, b0, a1, b1)
		for a in (a0 - 0.05, a1 + 0.05):
			mesh += _slab(face, put_(a, 0)[0], put_(0, (b0 + b1) / 2)[1], 0.03, (b1 - b0) * 0.85, 0.045)
		mesh += face.slab(q, 0.115, -0.04) + face.slab(q, 0.3, -0.12)
	# the welds, the handrail on its hooks, the louvre low down
	r = p["round"]
	edge = lambda y: z0 + (z2 - z0) * (yt - y) / (yt - yb)
	y = p["seam"]
	mesh += _slab(face, 0.0, put_(0, y)[1], 2 * (edge(y) - r), 0.022, 0.014)
	z = p["weld"]
	a, b = put_(z, yt - 0.03), put_(z, yb)
	half += face.slab([(a[0] - 0.01, b[1]), (a[0] + 0.01, b[1]), (a[0] + 0.01, a[1]), (a[0] - 0.01, a[1])], 0.006, 0.005)
	y, z = p["rail"]
	grip = lambda q: face.at(*put_(q, y), 0.1)
	mesh += tube(grip(z), grip(-z), 0.024, segments=10)
	for q in np.linspace(z - 0.07, -z + 0.07, 6):
		k = grip(q)
		mesh += sweep([k, k - UP * 0.05 + face.normal * 0.0, k - UP * 0.075 - face.normal * 0.035, k - UP * 0.075 - face.normal * 0.1], 0.013, 6) + face.slab(ellipse(0.04, 0.04, 12, face.flat(k - UP * 0.075)), 0.012, 0.01)
	# the louvred door: its seam, the leaf a little proud, the slats sunk in it, a long handle beside them
	q = p["louvre"]
	leaf, field = (across(face, a, d, b, c) for a, b, c, d in (q["frame"], q["field"]))
	mesh += face.ring(leaf, inset(leaf, 0.02), 0.014, 0.0) + face.ring(inset(leaf, 0.02), inset(leaf, 0.029), 0.008, 0.0, "dark") + face.sheet(inset(leaf, 0.029), [field], "grey", 0.022)
	mesh += face.ring(inset(leaf, 0.028), inset(leaf, 0.034), 0.0255, 0.0) + ribs(face, field, q["pitch"], dark=0.24, low=0.01, high=0.023, paints=("dark", "grey"))
	z, a, b = q["handle"]
	mesh += face.slab(across(face, z + 0.012, b, z - 0.012, a), 0.035, -0.012, "white")
	flank = band(*S.platform_side())
	if flank.normal[2] < 0:
		flank = Face(flank.origin, -flank.normal)
	for a, b, top in p["doors"]:
		q = along(flank, a, p["foot"], b, top)
		half += flush_door(flank, q, 0.016, True, 0.36, 0.34) + brow(flank, q, 0.04)
	for a, b, y0, y1 in p["covers"]:
		q = along(flank, a, y0, b, y1 - 0.065)
		half += flank.ring(q, inset(q, 0.05), 0.05, 0.01) + _cover(flank, along(flank, a, y0, b, y1), 0.138, 0.031, 0.008)
		half += _slab(Face(flank.at(0, 0, 0.138), flank.normal), *flank.flat(put(flank, x=a + (b - a) * 0.6, y=y1 - 0.045)), 0.12, 0.045, 0.004, "shade")
	for a, b, y0, y1 in p["cabinets"]:
		half += door(flank, along(flank, a, y0, b, y1), False, False)
	for x, y in p["dogs"]:
		u, w = flank.flat(put(flank, x=x, y=y))
		half += tube(flank.at(u, w + 0.05, 0.0), flank.at(u, w + 0.05, 0.06), 0.016, segments=8) + sweep([flank.at(u, w + 0.05, 0.05), flank.at(u + 0.01, w, 0.055), flank.at(u + 0.025, w - 0.06, 0.05)], 0.01, 6)
	v = flank.flat(put(flank, x=33, y=p["seam"]))[1]
	stops = [flank.flat(put(flank, x=x, y=p["seam"]))[0] for x in (x0 - r, p["covers"][1][1], p["covers"][1][0], p["doors"][1][1] + 0.03, p["covers"][0][0], p["doors"][0][1] + 0.03, p["doors"][0][0] - 0.03, 29.4)]
	for a, b in zip(stops[::2], stops[1::2]):
		half += _slab(flank, (a + b) / 2, v, abs(a - b), 0.022, 0.006)
	for x in p["welds"]:
		a, b = flank.flat(put(flank, x=x, y=yt - 0.03)), flank.flat(put(flank, x=x + 0.1, y=yb))
		half += flank.slab([(b[0] - 0.01, b[1]), (b[0] + 0.01, b[1]), (a[0] + 0.01, a[1]), (a[0] - 0.01, a[1])], 0.009, 0.005)
	a, b, _ = p["ladder"]
	(u0, v0), (u1, v1) = flank.flat(put(flank, x=a, y=8.6)), flank.flat(put(flank, x=b, y=p["ladder"][2]))
	half += boxed_ladder(flank, u0, u1, v0, v1, 0.2, (flank.flat(put(flank, x=a, y=p["rungs"][0]))[1], p["rungs"][1]))
	for x, y in p["nozzles"]:
		half += nozzle(flank, *flank.flat(put(flank, x=x, y=y)))
	x, y = p["hooded"]
	u, v = flank.flat(put(flank, x=x, y=y))
	half += hooded(flank, u, v)
	x, z, high, turn = p["floodlight"]
	half += floodlight((x, yt, z), high=high, turn=turn)
	half += lifering(flank, *flank.flat(put(flank, x=p["ring"][0], y=p["ring"][1])), line=(0.085, 0.13, -0.06), clips=True)
	for x in p["lamps"]:
		half += lamp(flank, *flank.flat(put(flank, x=x, y=p["lamp_y"] - 0.12)))
	half.both()
	return mesh + half


def _hatch(face, corners):
	# A small port behind a bolted frame: the frame's edges stand proud round a flat pane
	low, high = np.min(corners, axis=0), np.max(corners, axis=0)
	q = rectangle(*low, *high)
	wide = min(high - low) * 0.27
	mesh = face.slab(q, 0.02, 0.0) + face.ring(inset(q, wide * 0.62), inset(q, wide), 0.045, 0.0) + face.slab(inset(q, wide), 0.026, 0.0, "panel")
	return mesh + _studs(face, inset(q, wide * 0.3), 0.07, 0.009, 0.024)


def _bolted(face, corners):
	c = [np.asarray(q, float) for q in corners]
	if area(c) < 0:
		c = c[::-1]
	mesh = face.slab(c, 0.03, 0.01)
	for i in range(len(c)):
		a, b = np.asarray(inset(c, 0.06)[i]), np.asarray(inset(c, 0.06)[(i + 1) % len(c)])
		for k in range(6):
			q = a + (b - a) * (k + 0.5) / 6
			mesh += _slab(face, q[0], q[1], 0.04, 0.04, 0.045)
	return mesh


def casing_sides():
	# Louvres, doors, ladders and lamps down the funnels' casing
	c, w, half = L["casing"], L["faces"]["casing"], Mesh()
	for run in (w["fore"], c["fore"]):
		for x0, x1 in run:
			q = along(CASING, x0, w["louvre"][0], x1, w["louvre"][1], 0.05)
			half += louvre(CASING, q, 0.06)
			if run is w["fore"]:
				# a hood across the head of each of the forward four
				(a, v), (b, _) = sorted(q, key=lambda p: p[1])[-2:]
				a, b = sorted((a, b))
				half += CASING.slab([(a, v - 0.075), (b, v - 0.075), (b, v + 0.005), (a, v + 0.005)], 0.075, 0.01)
	for x0, x1 in c["louvres"]:
		for y0, y1 in c["rows"]:
			half += louvre(CASING, along(CASING, x0, y0, x1, y1, 0.1))
	for x0, x1 in c["panels"]:
		half += framed(CASING, along(CASING, x0, c["panel"][0], x1, c["panel"][1]))
	x0, x1, y0, y1, foot, head = c["column"]
	half += slotted(CASING, along(CASING, x0, y0, x1, y1), *(CASING.flat(put(CASING, x=x0, y=y))[1] for y in (foot, head)))
	x0, y0, x1, y1 = c["tall"]
	half += CASING.slab(along(CASING, x0, y0, x1, y1, 0.16), 0.02) + CASING.slab(along(CASING, x0 + 0.02, y0 + 0.02, x1 - 0.02, y1 - 0.085, 0.13), 0.055)
	# a flush hatch near its after corner, a thin brow over it, its lever by its after edge
	x0, y0, x1, y1 = c["hatch"]
	p = along(CASING, x0, y0, x1, y1, 0.05)
	half += CASING.slab(inset(p, 0.012), 0.012, 0.0) + CASING.ring(p, inset(p, 0.014), 0.004, 0.0, "shade") + CASING.ring(inset(p, -0.03), inset(p, -0.008), 0.006, 0.0)
	at = lambda x, y, h: CASING.at(*CASING.flat(put(CASING, x=x, y=y)), h)
	half += sweep([at(x, y, 0.012) for x, y in ((x0 - 0.06, y1 + 0.05), (x0 - 0.02, y1 + 0.075), (x1 - 0.04, y1 + 0.075), (x1 + 0.03, y1 + 0.03))], 0.014, 6)
	half += lathe(at(x0 + 0.07, y0 + 0.33, 0.0), CASING.normal, [(0.0, 0.03), (0.05, 0.03), (0.055, 0.02)], 10) + tube(at(x0 + 0.07, y0 + 0.36, 0.05), at(x0 + 0.1, y0 + 0.22, 0.05), 0.012, segments=6, paint="dark")
	for x0, x1 in c["doors"]:
		q = along(CASING, x0, c["door"][0], x1, c["door"][1])
		half += flush_door(CASING, q, 0.03, True, 0.35, 0.35, 0.3) + brow(CASING, q, 0.045)
	for x0, x1 in w["ladders"]:
		half += hung_ladder(CASING, *CASING.flat(put(CASING, x=x0, y=F["terrace"])), *CASING.flat(put(CASING, x=x1, y=15.68)))
	for x, y in w["pins"]:
		p = CASING.at(*CASING.flat(put(CASING, x=x, y=y)))
		half += lathe(p, CASING.normal, [(-0.02, 0.012), (0.09, 0.012), (0.095, 0.036), (0.115, 0.036), (0.122, 0.022)], 12)
	x0, x1, y0, y1 = w["hatch"]
	q = along(CASING, x0, y0, x1, y1)
	half += flush_door(CASING, q, 0.03, True, 0.35, 0.35, 0.3) + brow(CASING, q, 0.045)
	x0, x1, y0, y1 = w["plate"]
	q = along(CASING, x0, y0, x1, y1, 0.03)
	(u0, v0), (u1, v1) = np.min(q, axis=0), np.max(q, axis=0)
	half += CASING.slab(q, 0.012) + CASING.slab(ellipse((u1 - u0) * 0.4, (v1 - v0) * 0.42, 24, ((u0 + u1) / 2, (v0 + v1) / 2)), 0.022)
	# the edge up her side ahead of the after louvres, the rail by it, the seam under the funnel's top strake
	x, (x0, x1, y0) = w["seam"], w["rod"]
	half += CASING.slab(along(CASING, x - 0.03, F["terrace"], x + 0.03, 15.84), 0.04) + CASING.slab(along(CASING, -18.8, w["lap"] - 0.006, -14.02, w["lap"] + 0.006), 0.004, 0.0, "shade")
	half += tube(at(x0, y0, 0.08), at(x1, y0, 0.08), 0.016, segments=8)
	for t in np.linspace(0.04, 0.96, 5):
		half += tube(at(x0 + (x1 - x0) * t, y0, -0.01), at(x0 + (x1 - x0) * t, y0, 0.08), 0.013, segments=6)
	# beside the tall plate: a hand rail, a lug, a coil of white line on its hook; the slotted plate's lever
	x0, x1, y0 = w["grip"]
	half += sweep([at(x0, y0, -0.01), at(x0, y0, 0.06), at(x0 + 0.02, y0, 0.08), at(x1 - 0.02, y0, 0.08), at(x1, y0, 0.06), at(x1, y0, -0.01)], 0.012, 6)
	x, y = w["lug"]
	half += sweep([at(x, y + 0.055, -0.01), at(x, y + 0.055, 0.07), at(x, y + 0.03, 0.095), at(x, y - 0.03, 0.095), at(x, y - 0.055, 0.07), at(x, y - 0.055, -0.01)], 0.011, 6)
	x, y = w["coil"]
	half += tube(at(x, y + 0.1, -0.01), at(x, y + 0.1, 0.15), 0.012, segments=6, paint="dark")
	for k, (lean, wide, tall) in enumerate(((0.02, 0.11, 0.15), (-0.03, 0.1, 0.17), (0.0, 0.13, 0.14))):
		half += sweep([at(x + lean + wide * math.sin(t), y - 0.04 + tall * math.cos(t), 0.09 + 0.022 * k) for t in np.linspace(0, 2 * math.pi, 17)], 0.011, 6, "white")
	x, y = w["lever"]
	half += sweep([at(x, y, 0.0), at(x, y, 0.06), at(x + 0.01, y + 0.03, 0.08), at(x + 0.02, y + 0.27, 0.075)], 0.013, 6)
	for x, y in w["nozzles"]:
		half += nozzle(CASING, *CASING.flat(put(CASING, x=x, y=y)))
	for x, y in w["wedges"]:
		half += wedge_lamp(CASING, *CASING.flat(put(CASING, x=x, y=y)))
	# the bent vent pipe
	x, y = w["horn"]
	p = CASING.at(*CASING.flat(put(CASING, x=x, y=y)))
	n = CASING.normal
	mouth = p + n * 0.12 - UP * 0.03 - (0.2, 0, 0)
	half += sweep([p - n * 0.02 - UP * 0.08, p + n * 0.1 - UP * 0.07, p + n * 0.15 - UP * 0.03, p + n * 0.165 + UP * 0.03, p + n * 0.15 + UP * 0.075 - (0.05, 0, 0), p + n * 0.13 + UP * 0.08 - (0.14, 0, 0), p + n * 0.12 + UP * 0.05 - (0.19, 0, 0), mouth], 0.032, 10) + lathe(mouth, -UP, [(-0.01, 0.034), (0.012, 0.044), (0.02, 0.044)], 12)
	for x0, y0, x1, y1 in c["cabinets"]:
		# a plate held off the wall by a bracket at each corner
		q = along(CASING, x0, y0, x1, y1)
		half += CASING.slab(q, 0.13, -0.075)
		(u0, v0), (u1, v1) = np.min(q, axis=0), np.max(q, axis=0)
		for u in (u0 + 0.06, u1 - 0.06):
			for v in (v0 + 0.05, v1 - 0.05):
				half += CASING.slab(rectangle(u - 0.04, v - 0.046, u + 0.04, v + 0.046), 0.08, 0.01)
	for x, y in w["lamps"]:
		half += lamp(CASING, *CASING.flat(put(CASING, x=x, y=y)))
	fore, high, aft = w["ring"]
	rings = [lifering(CASING, *CASING.flat(put(CASING, x=x, y=high)), clips=True) for x in (fore, aft)]
	half.both()
	a = c["aft"]
	back = Face((c["after"][1], c["after"][2], 0), (-1, (c["after"][1] - c["slope"][0]) / (c["after"][2] - c["slope"][1]), 0))
	# a flush hatch in its after face, low down: its seam, the weld round it and its latch; the top strake's seam carried round
	z = S.casing_side(w["lap"]) - 0.02
	half += flush_hatch(back, *w["hatches"]) + back.slab(across(back, -z, w["lap"] - 0.006, z, w["lap"] + 0.006), 0.004, 0.0, "shade")
	for y0, y1 in a["rows"]:
		for z0, z1 in a["columns"]:
			for s in (1, -1):
				half += louvre(back, across(back, s * z0, y0, s * z1, y1, 0.12))
	return half + rings[0] + rings[1].mirrored() + casing_end()


def casing_end():
	# The low casing's after face: six ribbed grilles in cut-cornered frames, a ladder up its
	# middle, a lifebuoy at each corner, and on the deck a plinth to either side with two lids over it
	c, q = L["casing"], L["faces"]["end"]
	(low, end), (tip, level) = c["low"], c["foot"]
	lean = (end - tip) / (low - level)
	face = Face((end, low, 0), (-1, lean, 0))
	mesh, half, wall = Mesh(), Mesh(), lambda y: end - lean * (low - y)
	at = lambda z, y: face.flat(put(face, y=y, z=z))
	y0, y1 = q["grille"]
	for z0, z1 in q["columns"]:
		half += framed(face, across(face, z0, y0, z1, y1), 0.1, 0.045, 0.35, 2)
	# the ladder stands on the deck, its stiles turned in to the wall at their heads, and over it a bar on the roof for either hand
	a, b, off, head = q["ladder"]
	x0, x1, high = q["bars"]
	for z in (a, b):
		(u, v0), (_, v1) = at(z, S.waist(z)), at(z, head)
		mesh += sweep([face.at(u, v, h) for v, h in ((v0 - 0.02, off), (v1 - 0.05, off), (v1 - 0.01, off - 0.03), (v1, off - 0.07), (v1, -0.01))], 0.024, 8)
		mesh += lathe(face.at(u, v0, off), UP, [(-0.02, 0.045), (0.03, 0.045), (0.05, 0.024)], 10)
		mesh += sweep([(x0, low - 0.01, z), (x0, low + high - 0.03, z), (x0 + 0.03, low + high, z), (x1 - 0.03, low + high, z), (x1, low + high - 0.03, z), (x1, low - 0.01, z)], 0.017, 8)
	for k in range(8):
		y = S.waist(0) + 0.13 + 0.298 * k
		mesh += tube(face.at(*at(a, y), off), face.at(*at(b, y), off), 0.016, segments=6)
	half += _lockers(q["lockers"], wall) + lifering(face, *at(*q["ring"]), clips=True)
	for z in q["pipes"]:
		deck = S.waist(z)
		p = np.array([wall(deck) - 0.35, deck, z])
		# a valve on its pipe, the starboard one's body green, a branch from it into the wall, its wheel on a spindle
		mesh += lathe(p, UP, [(-0.02, 0.075), (0.02, 0.075), (0.03, 0.05), (0.4, 0.05)], 14) + lathe(p, UP, [(0.4, 0.07), (0.43, 0.085), (0.52, 0.085), (0.56, 0.06)], 14, "green" if z > 0 else "dark")
		mesh += lathe(p, UP, [(0.55, 0.055), (0.68, 0.055), (0.7, 0.035), (0.76, 0.03), (0.77, 0.014), (0.85, 0.014)], 14) + tube(p + UP * 0.6, p + (0.4, 0.6, 0), 0.032, segments=10) + torus(p + UP * 0.83, UP, 0.075, 0.011, "grey", segments=14)
		for t in (0.3, 0.3 + math.pi / 3 * 2, 0.3 + math.pi / 3 * 4):
			mesh += tube(p + UP * 0.83, p + (0.075 * math.cos(t), 0.83, 0.075 * math.sin(t)), 0.008, segments=5)
	z, x = q["boxes"]
	deck = S.waist(z)
	half += between((x - 0.12, deck - 0.03, z - 0.2), (x + 0.12, deck + 0.1, z + 0.2)) + between((x - 0.14, deck + 0.09, z - 0.22), (x + 0.14, deck + 0.13, z + 0.22))
	for z in q["lamps"]:
		half += lamp(face, *at(z, q["lamp_y"]))
	return mesh + lamp(face, *at(q["lamp"], q["lamp_y"])) + half.both()


def _lockers(q, wall):
	# A plinth against the casing, open at its top; two lids on struts stand over the opening
	(a0, a1), (b0, b1), (x0, x1), rim = q["foot"], q["top"], q["front"], q["rim"]
	foot = min(S.waist(a0), S.waist(a1)) - 0.03
	loop = lambda x, y, z0, z1: [(wall(y) + 0.05, y, z0), (x, y, z0), (x, y, z1), (wall(y) + 0.05, y, z1)]
	fore, y0, aft, y1 = q["lid"]
	left, right, mid = q["lids"][0] + 0.04, q["lids"][3] - 0.04, (q["lids"][1] + q["lids"][2]) / 2
	mesh = loft([loop(x0, foot, a0, a1), loop(x1, rim, b0, b1)], caps=(True, False))
	top = Face((0, rim, 0), UP, (1, 0, 0))
	plan = lambda xa, za, xb, zb: rectangle(*top.flat((xa, 0, za)), *top.flat((xb, 0, zb)))
	wells = [plan(x1 + 0.05, a, fore + 0.02, b) for a, b in ((left, mid - 0.03), (mid + 0.03, right))]
	mesh += top.sheet(plan(x1, b0, wall(rim) + 0.05, b1), wells)
	for w in wells:
		mesh += top.recess(w, 0.2, "grey", "dark")
	for z0, z1 in (q["lids"][:2], q["lids"][2:]):
		lid = lambda d, r: [(aft + r, y1 + d, z0 + r), (fore - r, y0 + d, z0 + r), (fore - r, y0 + d, z1 - r), (aft + r, y1 + d, z1 - r)]
		mesh += loft([lid(-0.035, 0.0), lid(-0.006, 0.0), lid(0.0, 0.006)])
		mesh += between((aft - 0.012, y1 - 0.045, (z0 + z1) / 2 - 0.05), (aft + 0.02, y1 - 0.008, (z0 + z1) / 2 + 0.05), "dark")
		for z in np.linspace(z0 + 0.09, z1 - 0.09, 4):
			for s in (-0.03, 0.03):
				mesh += between((x1 + 0.012, rim - 0.01, z + s - 0.012), (x1 + 0.042, y1 - 0.02, z + s + 0.012), "grey")
		for z in (z0 + 0.1, z1 - 0.1):
			mesh += between((fore + 0.029, rim - 0.01, z - 0.016), (fore + 0.051, y0 - 0.024, z + 0.016), "grey") + between((fore - 0.03, y0 - 0.05, z - 0.02), (fore + 0.055, y0 - 0.02, z + 0.02), "grey")
	return mesh


def ribs(face, outline, pitch=0.05, across_=True, dark=0.3, low=0.004, high=0.028, paints=("pot", "grey")):
	# A sheet of fine slats filling a convex outline: each a blade leaning out over
	# the dark gap under it, or with no gap (dark 0) a plain corrugation
	c = [np.asarray(q, float) for q in outline]
	s, t = (0, 1) if across_ else (1, 0)
	first, last = min(q[t] for q in c), max(q[t] for q in c)

	def reach(at):
		at, hits = min(max(at, first + 1e-6), last - 1e-6), []
		for a, b in zip(c, c[1:] + c[:1]):
			if (a[t] - at) * (b[t] - at) <= 0 and abs(a[t] - b[t]) > 1e-9:
				hits.append(a[s] + (b[s] - a[s]) * (at - a[t]) / (b[t] - a[t]))
		return min(hits), max(hits)
	count = max(2, round((last - first) / pitch))
	step, mesh = (last - first) / count, Mesh()
	for k in range(count):
		a = first + step * k
		points = []
		for at, h in ((a, low), (a + step * (dark or 0.5), high), (a + step, low)):
			points += [face.at(*((q, at) if across_ else (at, q)), h) for q in reach(at)]
		faces = [(0, 1, 3, 2), (2, 3, 5, 4)]
		mesh.add(points, faces if across_ else [f[::-1] for f in faces], [paints[0] if dark else paints[1], paints[1]])
	return mesh


def louvre(face, outline, pitch=0.05, paints=("shade", "grey"), dark=0.72):
	# A framed opening behind fine slats, stiffened down its middle where it is wide: each slat
	# mostly its own shaded underside, its lip catching the light
	c = [np.asarray(q, float) for q in outline]
	if area(c) < 0:
		c = c[::-1]
	inner = inset(c, 0.045)
	mesh = face.ring(c, inner, 0.035, 0.01) + ribs(face, inner, pitch, dark=dark, paints=paints)
	(u0, v0), (u1, v1) = np.min(inner, axis=0), np.max(inner, axis=0)
	if u1 - u0 > 0.7:
		mesh += face.slab(rectangle((u0 + u1) / 2 - 0.006, v0, (u0 + u1) / 2 + 0.006, v1), 0.034, 0.0)
	return mesh


def clipped(u0, v0, u1, v1, cut):
	# A rectangle with its corners cut off
	return [np.array(q, float) for q in ((u0 + cut, v0), (u1 - cut, v0), (u1, v0 + cut), (u1, v1 - cut), (u1 - cut, v1), (u0 + cut, v1), (u0, v1 - cut), (u0, v0 + cut))]


def framed(face, outline, wide=0.085, pitch=0.045, dark=0.0, bars=0):
	# A plate of fine upright ribs in a flat bolted frame, its corners cut
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	inner = clipped(u0 + wide, v0 + wide, u1 - wide, v1 - wide, 0.16)
	mesh = face.ring(clipped(u0, v0, u1, v1, 0.2), inner, 0.05, 0.01) + ribs(face, inner, pitch, False, dark, 0.004, 0.026)
	mesh += _studs(face, clipped(u0 + wide / 2, v0 + wide / 2, u1 - wide / 2, v1 - wide / 2, 0.18), 0.24, 0.012, 0.05)
	for k in range(bars):
		v = v0 + (v1 - v0) * (k + 1) / (bars + 1)
		mesh += face.slab(rectangle(u0 + wide - 0.01, v - 0.012, u1 - wide + 0.01, v + 0.012), 0.036, 0.0)
	return mesh


def slotted(face, outline, foot, head, pitch=0.07):
	# A column of coarse slots, black behind their blades, in one tall frame
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	low, high = min(foot, head), max(foot, head)
	outer = clipped(u0, v0, u1, v1, 0.06)
	mesh = face.ring(outer, inset(outer, 0.05), 0.03, 0.01) + face.slab(inset(outer, 0.05), 0.012, 0.0)
	mesh += face.slab(rectangle(u0 + 0.1, low, u1 - 0.1, high), 0.0185, 0.0, "black")
	for k in range(round((high - low) / pitch)):
		v = low + pitch * (k + 0.72)
		mesh += loft([[face.at(u, v + d, h) for d, h in ((-0.016, 0.05), (0.022, 0.014), (0.03, 0.014), (-0.01, 0.056))] for u in (u0 + 0.09, u1 - 0.09)])
	return mesh


def bolted_cover(face, outline, rim=0.09, count=10):
	# A long flat plate over a bolted rim, along her side
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)

	def plank(a0, b0, a1, b1, low, high):
		return loft([[face.at(u, v, h) for v, h in ((b0, low), (b0, high), (b1, high), (b1, low))] for u in np.linspace(a0, a1, count + 1)])
	edge = [(u0 + (u1 - u0) * k / count, v) for v in (v0 + rim / 2, v1 - rim / 2) for k in range(count + 1)]
	r = rim + 0.03
	mesh = plank(u0, v0, u1, v0 + r, -0.01, 0.065) + plank(u0, v1 - r, u1, v1, -0.01, 0.065) + plank(u0, v0 + r, u0 + r, v1 - r, -0.01, 0.065) + plank(u1 - r, v0 + r, u1, v1 - r, -0.01, 0.065) + plank(u0 + rim, v0 + rim, u1 - rim, v1 - rim, 0.06, 0.105)
	for a, b in [(a, b) for a, b in zip(edge, edge[1:]) if a[1] == b[1]] + [((u, v0 + rim), (u, v1 - rim)) for u in (u0 + rim / 2, u1 - rim / 2)]:
		mesh += _studs(face, [a, b], 0.145, 0.032, 0.065, False)
	return mesh


def after_faces():
	# The after deckhouse: its front, slanting corners, and the small house on its roof
	a, half, mesh = L["after"], Mesh(), Mesh()
	x0, y0, lean = a["front"]
	front = Face((x0, y0, 0), (1, lean, 0))
	k, y1, slope = a["diagonal"]
	slant = Face((-k + 0 - 7.5, y1, 7.5), (1, slope, 1))
	half += door(slant, across(slant, 7.75, 8.25, 7.0, 9.95))
	half += lifering(slant, *slant.flat(put(slant, y=9.16, z=8.31)))   # openday-649, 1352 and 1644 (measure/ringfit.py), 0.07 m
	half += lamp(slant, *slant.flat(put(slant, y=10.3, z=7.35)))
	half += door(front, across(front, 5.1, 8.25, 4.35, 9.95))
	half += lamp(front, *front.flat(put(front, y=10.3, z=4.7)))
	# the hoods over its air trunks, open upward behind bars, up to the roof
	for z0, z1, low, high, slots in a["hoods"]:
		mesh += _hood_box(front, z0, z1, low, high, slots)
	z0, y0, z1, y1 = a["step"]
	mesh += front.slab(across(front, z0, y0, z1, y1), 0.12)
	mesh += lamp(front, *front.flat(put(front, y=a["lamp"][1], z=a["lamp"][0])))
	(ya, fa, ba, za), (yb, fb, bb, zb) = a["house"]["foot"], a["house"]["top"]
	# on the small house's front a square opening, on the dome house's a plate
	face = Face((fa, ya, 0), (1, (fa - fb) / (yb - ya), 0))
	q = across(face, *a["opening"])
	mesh += face.ring(q, inset(q, 0.07), 0.05, 0.01) + face.slab(inset(q, 0.06), 0.006, 0.0, "black")
	(y0, _, x0, _), (y1, _, x1, _) = a["dome"]["levels"]
	face = Face((x0, y0, 0), (1, (x0 - x1) / (y1 - y0), 0))
	mesh += _bolted(face, across(face, *a["panel"]))
	side = Face(((fa + ba) / 2, ya, za), (0, (za - zb) / (yb - ya), 1))
	back = Face((ba, ya, 0), (-1, (bb - ba) / (yb - ya), 0))
	y0, y1 = a["door"]
	for x0, x1 in a["doors"]:
		q = along(side, x0, y0, x1, y1)
		half += flush_door(side, q, 0.03, True, 0.36, 0.37, 0.35) + brow(side, q)
	*places, y = a["lamps"]
	for x in places:
		half += lamp(side, *side.flat(put(side, x=x, y=y)))
	x0, x1, y0, y1 = a["ladder"]
	(u0, v0), (u1, v1) = side.flat(put(side, x=x0, y=y0)), side.flat(put(side, x=x1, y=y1))
	half += hooked_ladder(side, u0, u1, v0, v1)
	half += _scoop(side, *a["scoop"])
	# the plates standing off its after face, a lamp over each
	z0, z1, y0, y1 = a["covers"]
	for s in (1, -1):
		mesh += _cover(back, across(back, s * z0, y0, s * z1, y1), 0.14)
		mesh += lamp(back, *back.flat(put(back, y=13.62, z=s * 2.64)))
	for k, (z0, y0, z1, y1) in enumerate(a["boxes"]):
		mesh += locker(back, across(back, z0, y0, z1, y1), 0.32 - 0.1 * k)
	mesh += pan_camera(back, *back.flat(put(back, y=a["camera"][1], z=a["camera"][0])), 0.38)
	mesh += flush_hatch(back, *a["hatch"])
	# the dome house's sides: two openings behind brown slats, a cable and a weld along them, a bell, a switch
	# with its rod, a covered sight on a bar, a camera on an arm by each fore corner
	d = a["dome"]
	(ya, za, fa, ba), (yb, zb, fb, bb) = d["levels"]
	side, both = Face(((fa + ba) / 2, ya, za), (0, (za - zb) / (yb - ya), 1)), Mesh()
	at = lambda x, y: side.flat(put(side, x=x, y=y))
	on = lambda x, y, h: side.at(*at(x, y), h)
	for q in d["louvres"]:
		q = along(side, *q, 0.05)
		both += side.slab(q, 0.008, 0.0, "dark") + ribs(side, inset(q, 0.004), 0.05, dark=0.3, low=0.009, high=0.02, paints=("dark", "brown"))
	*places, y = d["lamps"]
	for x in places:
		both += lamp(side, *at(x, y))
	x, y, reach = d["arm"]
	both += _slab(side, *at(x + 0.12, y), 0.3, 0.26, 0.12) + pan_camera(side, *at(x, y), reach + 0.14)
	both += lathe(on(*d["bell"], 0), side.normal, [(-0.01, 0.022), (0.04, 0.022), (0.055, 0.048), (0.08, 0.052), (0.092, 0.03), (0.095, 0)], 16, "white")
	x, y, middle, low = d["switch"]
	both += _slab(side, *at(x, y), 0.1, 0.13, 0.15) + sweep([on(x, y - 0.05, 0.1), on(x, middle, 0.14), on(x, low + 0.03, 0.14), on(x, low, 0.12), on(x, low, -0.01)], 0.014, 6) + tube(on(x, middle, -0.01), on(x, middle, 0.14), 0.012, segments=6)
	(x, _), y = d["canvas"], d["shelf"]
	both += loft([[on(x + e, y + k, h) for e, k in ((-w, 0.0), (w, 0.0), (w, 0.012), (-w, 0.012))] for h, w in ((-0.01, 0.11), (0.28, 0.08))]) + loft([[on(x + e, y - k, h) for h, k in ((-0.01, 0.0), (0.2, 0.0), (-0.01, 0.12))] for e in (-0.006, 0.006)])
	u, v = at(*d["canvas"])
	both += loft([[side.at(u + e, v + k, 0.2 + h) for e, h in ((-w, -w), (w, -w), (w, w), (-w, w))] for k, w in ((-0.145, 0.05), (-0.12, 0.054), (0.03, 0.043), (0.12, 0.028), (0.145, 0.014))], "green")
	both += sweep([on(x, y, 0.2), on(x + 0.01, y - 0.13, 0.2), on(x, y - 0.19, 0.16), on(x - 0.03, y - 0.2, 0.08), on(x - 0.04, y - 0.18, -0.01)], 0.011, 6, "black")
	weld, y, x = d["seams"]
	after = lambda y_: ba + (bb - ba) * (y_ - ya) / (yb - ya) + 0.01
	both += tube(on(after(y), y, 0.012), on(x, y, 0.012), 0.012, segments=6)
	both += tube(on(after(weld), weld, 0.0), on(x, weld, 0.0), 0.006, segments=4, paint="dark") + tube(on(x, weld, 0.0), on(x, d["top"][0], 0.0), 0.006, segments=4, paint="shade")
	end = on(after(y), y, 0.012)
	mesh += tube(end * PORT + (-0.02, 0, 0), end + (-0.02, 0, 0), 0.014, segments=6, paint="black") + box(end * (1, 1, -0.15) + (-0.03, 0, 0), (0.06, 0.1, 0.05), paint="black")
	both.both()
	x0, y0, x1, y1 = d["door"]
	q = along(side, x0, y0, x1, y1, 0.08)
	mesh += flush_door(side, q, 0.03, True, 0.3, 0.38) + brow(side, q)
	# a cable along the wall's foot, from its after corner to the door
	mesh += sweep([on(x, ya + 0.025, h) for x, h in ((ba + 0.05, 0.03), (ba + 0.4, 0.1), (x0 - 0.9, 0.11), (x0 - 0.15, 0.09), (x0 + 0.1, 0.02))], 0.02, 6, "black")
	return mesh + half.both() + both


def _cover(face, outline, proud=0.3, thick=0.08, corner=0.03):
	# A plate standing off a wall over an air trunk, open all round
	low, high = np.min(outline, axis=0), np.max(outline, axis=0)
	u0, v0, u1, v1 = *low, *high
	mesh = face.slab(rectangle(u0 + 0.06, v0 + 0.06, u1 - 0.06, v1 - 0.06), 0.012, 0.0, "dark")
	mesh += loft([[face.at(u, v, h) for u, v in rectangle(u0, v0, u1, v1, corner, 2)] for h in (proud - thick, proud)])
	for u in (u0 + 0.1, u1 - 0.1):
		for v in (v0 + 0.12, (v0 + v1) / 2, v1 - 0.12):
			mesh += tube(face.at(u, v, -0.01), face.at(u, v, proud - thick + 0.02), 0.03, segments=6)
	return mesh


def _hood_box(face, z0, z1, low, high, slots, proud=0.42):
	# A box on a wall with a barred mouth in its top
	(u0, v0), (u1, v1) = face.flat(put(face, y=low, z=z0)), face.flat(put(face, y=high, z=z1))
	u0, u1 = min(u0, u1), max(u0, u1)
	mesh = loft([[face.at(u, v, h) for u, h in ((u0, -0.02), (u1, -0.02), (u1, d), (u0, d))] for v, d in ((v0, 0.06), (v0 + 0.35, proud), (v1, proud))])
	top = Face(face.at((u0 + u1) / 2, v1, proud / 2), UP, face.normal)
	wide = (u1 - u0 - 0.1) / slots
	for k in range(slots):
		p = [face.at(u0 + 0.05 + wide * (k + e), v1, h) for e, h in ((0.12, 0.1), (0.88, 0.1), (0.88, proud - 0.07), (0.12, proud - 0.07))]
		mesh += top.slab([top.flat(q) for q in p], 0.006, 0.0, "dark")
	return mesh


def trunk(face, x0, x1, low, high, proud, pitch, thick):
	# A louvred air trunk on her side: a plate standing off it, shut at top and foot a
	# little inside the plate's edges, planks across the mouths at its ends, and a rail
	# on the wall at each
	(u0, v0), (u1, v1) = (np.array(f(along(face, x0, low, x1, high), axis=0)) for f in (np.min, np.max))
	foot, head, back = v0 + 0.05, v1 - 0.05, proud - 0.03
	solid_ = lambda a, b, c, d, near, far: loft([[face.at(u, v, h) for u, v in rectangle(a, b, c, d)] for h in (near, far)]).outward()
	mesh = solid_(u0, v0, u1, v1, proud - 0.035, proud) + face.slab(rectangle(u0 + 0.03, foot, u1 - 0.03, head), 0.008, 0.0, "dark")
	mesh += solid_(u0 + 0.02, foot - 0.012, u1 - 0.02, foot, -0.02, back) + solid_(u0 + 0.02, head, u1 - 0.02, head + 0.012, -0.02, back)
	mesh += solid_(u0, foot - 0.02, u0 + 0.03, head + 0.02, -0.02, 0.03) + solid_(u1 - 0.03, foot - 0.02, u1, head + 0.02, -0.02, 0.03)
	n = round((head - foot) / pitch)
	for k in range(1, n):
		v = foot + (head - foot) * k / n
		for a, b in ((u0 + 0.03, u0 + 0.16), (u1 - 0.03, u1 - 0.16)):
			mesh += loft([[face.at(u, v + d + rise, h) for u, d, rise in ((a, -thick / 2, 0), (b, -thick / 2, pitch * 0.35), (b, thick / 2, pitch * 0.35), (a, thick / 2, 0))] for h in (0.0, back)]).outward()
	return mesh


def _scoop(face, x0, x1, low, high, proud=0.27, pitch=0.25, thick=0.035):
	# An air trunk on a wall: a plate standing off it, planks across its mouths at
	# either end, fins across those at its top and foot
	q = along(face, x0, low, x1, high)
	(u0, v0), (u1, v1) = np.min(q, axis=0), np.max(q, axis=0)
	mesh = face.slab(inset(q, 0.03), 0.01, 0.0, "dark")
	mesh += loft([[face.at(u, v, h) for u, v in rectangle(u0, v0, u1, v1)] for h in (proud - 0.03, proud)])
	n, deep = max(3, round((v1 - v0) / pitch)), min(0.3, (u1 - u0) / 3)
	for k in range(n):
		v = v0 + (v1 - v0) * (k + 0.5) / n
		for a, b in ((u0 + 0.01, u0 + deep), (u1 - 0.01, u1 - deep)):
			mesh += loft([[face.at(u, v + d + (0.0 if u in (u0 + 0.01, u1 - 0.01) else pitch * 0.35), h) for u, d in ((a, -thick / 2), (b, -thick / 2), (b, thick / 2), (a, thick / 2))] for h in (0.0, proud - 0.02)]).outward()
	count = max(3, round((u1 - u0) / 0.225))
	for k in range(count):
		u = u0 + (u1 - u0) * (k + 0.5) / count
		for v, w in ((v0 + 0.005, v0 + 0.08), (v1 - 0.08, v1 - 0.005)):
			mesh += loft([[face.at(u + e, d, h) for e, d in ((0.015, w), (0.015, v), (-0.015, v), (-0.015, w))] for h in (-0.01, proud - 0.02)])
	return mesh


def hangar_fittings():
	# On the hangar's after face
	h, face, mesh = L["hangar"], HANGAR, Mesh()
	at = lambda z, y: face.flat(put(face, y=y, z=z))
	for s in (1, -1):
		z0, z1, y0, y1 = h["side"]
		mesh += door(face, across(face, s * z0, y0, s * z1, y1))
		z0, y0, z1, y1 = h["vents"]
		mesh += meshed(face, across(face, s * z0, y0, s * z1, y1))
		z, y = h["heads"]
		mesh += pan_camera(face, *at(s * z, y))
		z, y = h["eyelets"]
		u, v = at(s * z, y)
		mesh += _slab(face, u, v, 0.1, 0.19, 0.03) + torus(face.at(u, v + 0.03, 0.05), (0, 0, 1), 0.035, 0.012, "grey", segments=12, sides=6)
		# the doorways' rims
		z0, z1, y0, y1 = h["door"]
		outline = S.door_outline(face, s * z0, y0, s * z1, y1, h["round"])
		mesh += face.ring(inset(outline, -0.07), outline, 0.03, 0.01)
	mesh += flush_door(face, across(face, *h["middle"]), 0.013) + lathe(face.at(*at(*h["knob"])), face.normal, [(0, 0.02), (0.03, 0.02), (0.035, 0.028), (0.06, 0.028), (0.062, 0)], 12)
	for z0, y0, z1, y1, deep in h["boxes"]:
		mesh += locker(face, across(face, z0, y0, z1, y1), deep)
	z0, y0, z1, y1 = h["cabinet"]
	mesh += locker(face, across(face, z0, y0, z1, y1), 0.3)
	for z0, y0, z1, y1 in h["lamps"]:
		(u0, v0), (u1, v1) = at(z0, y0), at(z1, y1)
		mesh += strip(face, (u0 + u1) / 2, (v0 + v1) / 2, abs(u1 - u0), abs(v1 - v0))
	mesh += landing_aids(face, at)
	for z, y in h["eyes"]:
		mesh += downlight(face, *at(z, y))
	mesh += pane(face, across(face, *h["pane"]))
	mesh += louvre(face, across(face, *h["louvre"]), 0.06)
	z, y, r = h["speaker"]
	mesh += face.slab(ellipse(r, r, 24, at(z, y)), 0.012, 0.0, "shade")
	mesh += tracker(face)
	# the grey cup by the landing officer's window, a round-topped head in it, a box at its side
	q = h["receiver"]
	(z, y0), y1, radius, half = q["foot"], q["seam"], q["radius"], q["wide"] / 2
	out = put(face, y=y1, z=z)[0]
	plan = [(0.0, -half), (-0.3, -half), (-0.44, -half * 0.62), (-0.44, half * 0.2), (-0.3, half), (0.0, half)]
	mesh += loft([[(out + x * k + (0.02 if x == 0 else 0), y, z + w * k) for x, w in plan] for y, k in ((y0, 0.86), (y0 + 0.05, 0.94), (y1 - 0.02, 1.0), (y1, 1.0))])
	c = np.array([out - 0.21, y1, z - 0.02])
	mesh += lathe(c, UP, [(-0.01, radius)] + [(radius * 0.96 * math.sin(t), radius * math.cos(t)) for t in np.linspace(0, math.pi / 2 - 0.05, 8)] + [(radius * 0.96, 0)], 26)
	# the slot in the head for its eye, a clip on the cup, and the box at its side with its hinges
	mesh += sweep([c + radius * 1.003 * np.array([-math.cos(b) * math.cos(e), 0.96 * math.sin(e), math.sin(b) * math.cos(e)]) for b, e in ((0.95, 0.05), (0.88, 0.4), (0.75, 0.75), (0.5, 1.05))], 0.012, 5, "black")
	mesh += between((out - 0.452, y1 - 0.16, z - 0.03), (out - 0.43, y1 - 0.04, z - 0.005), "shade")
	z0, z1 = q["box"]
	mesh += between((out - 0.3, y0 + 0.02, z0), (out + 0.03, y1 - 0.02, z1)) + between((out - 0.31, y0 - 0.005, z1 - 0.07), (out + 0.03, y1 + 0.005, z1 - 0.045))
	for y in (y0 + 0.1, y1 - 0.1):
		mesh += tube((out - 0.31, y - 0.03, z1 - 0.057), (out - 0.31, y + 0.03, z1 - 0.057), 0.0175, segments=6)
	z, y = h["wind"]
	p = put(face, y=y, z=z) - (0.3, 0, 0)
	mesh += tube(p + (0.3, -0.1, 0), p, 0.02, segments=6) + tube(p, p + UP * 0.3, 0.02, segments=6) + tube(p + (-0.12, 0.3, 0), p + (0.12, 0.3, 0), 0.03, 0.01, 6, "black")
	return mesh



def tracker(face):
	# The dish that follows an aircraft in, to port of the port doorway: a shallow drum in a yoke, on a cone that
	# stands on a round shelf out from the wall
	d = L["hangar"]["tracker"]
	z, y = d["foot"]
	p = np.array([put(face, y=y, z=z)[0] - d["out"], y, z])
	wall = lambda y_: put(face, y=y_, z=z)[0] + 0.02
	r = d["shelf"]
	mesh = lathe(p, UP, [(-0.03, r - 0.02), (0.0, r), (0.03, r), (0.035, 0.29), (0.07, 0.262), (0.12, 0.255), (0.52, 0.165), (0.53, 0.19), (0.57, 0.19)], 32)
	for t in np.arange(12) * math.pi / 6:
		mesh += lathe(p + (0.31 * math.cos(t), 0.03, 0.31 * math.sin(t)), UP, [(0, 0.014), (0.012, 0.012)], 6)
	mesh += lathe(p - UP * 0.1, UP, [(0, 0.05), (0.08, 0.05)], 10, "dark")
	# its bracket: the shelf's plate run back to the wall over two gussets
	mesh += loft([[(p[0], y - 0.03, z + s * w), (wall(y - 0.03), y - 0.03, z + s * w), (wall(y + 0.0), y + 0.0, z + s * w), (p[0], y + 0.0, z + s * w)] for s, w in ((-1, 0.3), (1, 0.3))])
	for s in (-0.26, 0.26):
		mesh += loft([[(p[0] + 0.1, y - 0.02, z + s + e), (p[0] + 0.1, y - 0.06, z + s + e), (wall(y - 0.3), y - 0.3, z + s + e), (wall(y - 0.02), y - 0.02, z + s + e)] for e in (-0.008, 0.008)])
	# the yoke: a turntable, a cheek each side with a box on the inboard one, the works between them
	drum, half = np.array([p[0], d["axis"], z]), d["yoke"] / 2
	base = y + 0.57
	mesh += box((p[0], base + 0.03, z), (0.352, 0.08, 2 * half - 0.008))
	for s in (-1, 1):
		mesh += loft([[(p[0] + a, b, z + s * w) for a, b in ((-0.18, base), (0.2, base), (0.2, d["axis"] - 0.02), (0.1, d["axis"] + 0.1), (-0.08, d["axis"] + 0.1), (-0.18, d["axis"] - 0.06))] for w in (half - 0.09, half)])
	mesh += box((p[0] + 0.02, d["axis"] - 0.12, z + half + 0.05), (0.2, 0.22, 0.1)) + box((p[0] + 0.08, d["axis"] - 0.22, z), (0.16, 0.3, 2 * half - 0.2), paint="dark")
	mesh += sweep([(p[0], d["axis"] - 0.05, z + half + 0.1), (p[0], d["axis"] - 0.12, z + half + 0.17), (p[0] + 0.03, d["axis"] - 0.3, z + half + 0.15), (p[0] + 0.1, base, z + half + 0.02)], 0.012, 6, "black")
	# the drum, laid up and a little outboard
	up, out = (math.radians(a) for a in d["laid"])
	way, r = np.array([-math.cos(up) * math.cos(out), math.sin(up), -math.cos(up) * math.sin(out)]), d["drum"]
	return mesh + lathe(drum, way, [(-0.16, 0.12), (-0.15, r - 0.05), (-0.08, r), (0.05, r + 0.005), (0.075, r - 0.012), (0.085, r - 0.05), (0.11, 0.0)], 32, ["dark", "grey", "grey", "grey", "grey", "panel"])


def landing_aids(face, at):
	# Between the doorways: the lit horizon bar with its square lamps, the landing
	# officer's window, the signs that wave a helicopter in
	h, mesh = L["hangar"], Mesh()
	z0, y0, z1, y1 = h["bar"]
	(u0, v0), (u1, v1) = at(z0, y0), at(z1, y1)
	u0, u1 = sorted((u0, u1))
	n = 11
	mesh += face.slab(rectangle(u0, v0, u1, v1), 0.32, -0.2)
	for k in range(n):
		a, b = u0 + (u1 - u0) * k / n, u0 + (u1 - u0) * (k + 1) / n
		mesh += face.slab(rectangle(a + 0.006, v0 + 0.01, b - 0.006, v1 - 0.01), 0.327, -0.31, "lights")
	for t in (0.2, 0.8):
		u = u0 + (u1 - u0) * t
		mesh += face.slab(rectangle(u - 0.03, v0 + 0.01, u + 0.03, v1 - 0.01), 0.22, 0.0)
	mesh += face.slab(rectangle((u0 + u1) / 2 - 0.27, v0 - 0.13, (u0 + u1) / 2 + 0.27, v0 - 0.02), 0.12, 0.0)
	z = h["squares"][-1][0]
	(u, low), (_, high) = at(z, h["squares"][-1][1]), at(z, h["squares"][-3][1])
	mesh += face.slab(rectangle(u - 0.03, low, u + 0.03, high), 0.2, 0.0)
	for z, y in h["squares"]:
		u, v = at(z, y)
		mesh += face.slab(rectangle(u - 0.07, v - 0.07, u + 0.07, v + 0.07), 0.3, -0.16) + face.slab(rectangle(u - 0.048, v - 0.048, u + 0.048, v + 0.048), 0.306, -0.29, "lights")
	mesh += officer_window(face)
	# the dark board: a cross, a triangle and a ring over two lamps
	q = across(face, *h["sign"])
	(u0, v0), (u1, v1) = np.min(q, axis=0), np.max(q, axis=0)
	u, wide = (u0 + u1) / 2, (v1 - v0 - 0.02) / 3.6
	mesh += face.slab(q, 0.06)

	def line(a, b, over=0.0):
		a, b = np.array(a), np.array(b)
		n = np.array([b[1] - a[1], a[0] - b[0]]) / np.linalg.norm(b - a) * 0.007
		return face.slab([a + n, b + n, b - n, a - n], 0.07 + over, 0.0, "white")
	middle = [v1 - 0.01 - wide * (k + 0.5) for k in range(3)]
	r = wide * 0.32
	for v in middle:
		mesh += _slab(face, u, v, u1 - u0 - 0.024, wide - 0.014, 0.066, "dark")
	mesh += line((u - r, middle[0] - r), (u + r, middle[0] + r)) + line((u - r, middle[0] + r), (u + r, middle[0] - r), 0.003)
	corners = [(u - r, middle[1] - r * 0.8), (u + r, middle[1] - r * 0.8), (u, middle[1] + r)]
	for k, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1])):
		mesh += line(a, b, 0.003 * k)
	mesh += face.ring(ellipse(r, r, 20, (u, middle[2])), ellipse(r - 0.014, r - 0.014, 20, (u, middle[2])), 0.07, 0.0, "white")
	for e in (-0.05, 0.05):
		mesh += face.slab(ellipse(0.022, 0.022, 10, (u + e, v0 + wide * 0.3)), 0.075, 0.0, "black")
	# small lit arrows
	for z, y, way, tint in h["arrows"]:
		u, v = at(z, y)
		q = rectangle(u - 0.069, v - 0.069, u + 0.069, v + 0.069)
		mesh += face.slab(q, 0.022) + _studs(face, inset(q, 0.014), 0.05, 0.004, 0.025) + _slab(face, u, v, 0.106, 0.106, 0.026, "dark")
		if way != "none":
			x, y = {"right": (1, 0), "left": (-1, 0), "up": (0, 1), "down": (0, -1)}[way]
			p = lambda a, b: np.array((u + a * x - b * y, v + a * y + b * x))
			mesh += face.slab([p(0.04, 0), p(0.002, 0.038), p(-0.01, 0.026), p(0.006, 0.009), p(-0.04, 0.009), p(-0.04, -0.009), p(0.006, -0.009), p(-0.01, -0.026), p(0.002, -0.038)], 0.03, 0.0, "lens" if tint == "red" else "coaming")
	return mesh


def officer_window(face):
	# A bay on the wall: a front pane that leans out over the deck, a slanting one each side, and one in its roof
	h, mesh = L["hangar"]["window"], Mesh()
	((xt, high, top), (xf, low, foot)), (whigh, wfoot, wlow) = h["front"], h["wall"]
	wall = lambda z, y: put(face, y=y, z=z) + (0.02, 0, 0)
	front = [np.array(q) for q in ((xf, low, foot), (xf, low, -foot), (xt, high, -top), (xt, high, top))]
	# each cheek a plane: its upper corner on the wall follows from the other three
	across_ = np.cross(front[3] - front[0], wall(wfoot, wlow) - front[0])
	p = wall(0.0, whigh)
	wtop = float(-(across_ @ (p - front[0])) / across_[2])
	back = [wall(wfoot, wlow), wall(-wfoot, wlow), wall(-wtop, whigh), wall(wtop, whigh)]
	middle = (sum(front) + sum(back)) / 8
	quads = [(0, 1, 2, 3), (0, 3, 7, 4), (1, 5, 6, 2), (3, 2, 6, 7), (0, 4, 5, 1)]
	mesh += S.facing(Mesh().add(front + back, quads), lambda p: p - middle)
	# the panes: glass in a flat bolted frame with round corners
	f = Face((xf, low, 0), (low - high, xt - xf, 0))
	half, y0, y1 = h["glass"]
	mesh += _bolted_pane(f, across(f, -half, y0, half, y1), 0.1)
	near = lambda s: (np.array((xf, low, s * foot)), np.array((xt, high, s * top)))
	for a, b, c, d in [(near(s)[0], wall(s * wfoot, wlow), wall(s * wtop, whigh), near(s)[1]) for s in (1, -1)] + [(near(1)[1], near(-1)[1], wall(-wtop, whigh), wall(wtop, whigh))]:
		f = band(a, b, c, d)
		if f.normal @ (f.origin - middle) < 0:
			f = Face(f.origin, -f.normal)
		q = [np.array(f.flat(p)) for p in (a, b, c, d)]
		q = q if area(q) > 0 else q[::-1]
		mesh += _bolted_pane(f, inset(q, 0.075), 0.03, 0.055)
	# the wiper's box over the front pane, the arms and the blade parked at the pane's port edge
	x0, x1, y0, y1, z0, z1 = h["box"]
	mesh += between((x0, y0, z0), (x1, y1, z1)) + between((x1 - 0.01, y0 - 0.04, z0 + 0.03), (x1 + 0.12, y0 + 0.02, z1 - 0.03), "dark")
	a, b, c, d = h["lug"]
	mesh += between((a, y1 - 0.01, c), (b, y1 + 0.05, d))
	pane = lambda z, y, out: put(f_, y=y, z=z) + f_.normal * out
	f_ = Face((xf, low, 0), (low - high, xt - xf, 0))
	z, elbow, end, head = h["wiper"]
	for k in (-0.02, 0.02):
		mesh += tube(pane(z + k, y0 - 0.02, 0.06), pane(z + k, elbow, 0.05), 0.007, segments=6, paint="black")
	mesh += between(*(pane(z + s * 0.035, elbow + s * 0.03, 0.05 + s * 0.012) for s in (-1, 1)), "black")
	mesh += loft([[pane(z + a, y, b) for a, b in ((-0.012, 0.022), (0.012, 0.022), (0.012, 0.045), (-0.012, 0.045))] for y in (end, head)], "black")
	# its leads: out of the wall under a black hood and down to the roof, one of them along the roof's port edge to the box
	for run in h["leads"]:
		run = [np.array(p, float) for p in run]
		mesh += sweep(run[1:], 0.013, 8) + sweep([put(face, y=run[0][1], z=run[0][2]) + (0.02, 0, 0), run[0], run[1]], 0.018, 8, "black")
	return mesh


def _bolted_pane(face, corners, radius, wide=0.075):
	outer, inner = rounded(inset(corners, -wide), radius + 0.05, 4), rounded(corners, radius, 4)
	return face.ring(outer, inner, 0.02, 0.01) + face.slab(inner, 0.008, 0.0, "glass", "dark") + _studs(face, inset(corners, -wide / 2), 0.12, 0.009, 0.02)


# --- the roofs --------------------------------------------------------------

def slope_box(corners, low, high, lean=0.2):
	# A box on a roof edge: its plan's four corners at the foot, the outer two leaning in to its top
	c = [np.array([x, low, z]) for x, z in corners]
	middle = sum(c) / 4
	top = []
	for p in c:
		d = unit((middle - p) * (1, 0, 1))
		top.append(p + UP * (high - low) + d * lean)
	return loft([c, top])


def bridge_roofs():
	r, w, half, mesh = L["roofs"], L["faces"]["roof"], Mesh(), Mesh()
	deck, upper = F["house"]["deck"], F["upper"]["top"]
	# the long boxes over the slanting faces, bow and quarter
	out = np.array([1.0, 0, 1.0]) / math.sqrt(2)
	half += edge_cover(r["fore"], *w["fore"]) + _blocks(r["bridge"]["blocks"], deck)
	half += edge_cover(r["aft"], *w["aft"])
	q = r["bridge"]
	# the boxes behind the front parapet
	for x0, x1, z, y in q["front"]:
		mesh += between((x1, deck - 0.02, -z), (x0, y, z)) + between((x1 + 0.05, y - 0.02, -z + 0.05), (x0 - 0.05, y + 0.02, z - 0.05))
	mesh += turret(q["turret"], deck)
	x, z, radius, y = q["ball"]
	mesh += ball_camera((x, z, radius, y), deck)
	for x, z in q["studs"]:
		mesh += mushroom(x, deck, z, 0.12, 0.45)
	x, z, top, radius = q["cone"]
	mesh += lathe((x, deck, z), UP, [(-0.02, 0.2), (0.05, 0.2), (0.07, 0.17), (top - deck - 0.03, radius), (top - deck - 0.03, radius + 0.006), (top - deck, radius + 0.004), (top - deck, 0)], 24)
	# a pipe out of its side, a black hose down from that
	bend = [(x, top - 0.24, z + 0.05), (x, top - 0.24, z + 0.18), (x, top - 0.25, z + 0.27), (x, top - 0.31, z + 0.33), (x, top - 0.42, z + 0.31), (x, deck + 0.02, z + 0.29)]
	mesh += sweep(bend[:2], 0.035, 10) + sweep(bend[1:], 0.026, 10, "black")
	mesh += _signal_lamp(q["lamp"], deck)
	# the plate on the parapet's face, its lower corners round
	z0, z1, y0, y1 = q["plate"]
	h = F["house"]
	face = Face((h["top"][1], h["top"][0], 0), (h["top"][0] - h["foot"][0], h["foot"][1] - h["top"][1], 0))
	mesh += S.raised([face.at(*c) for c in across(face, z0, y0, z1, y1)], face.normal, 0.05, 0.015)
	# the joints either side of it
	for z in q["joints"]:
		mesh += face.slab(across(face, z - 0.006, h["foot"][0] + 0.02, z + 0.006, h["top"][0] - 0.02), 0.006, 0.005, "dark")
	for x, z, radius, top in q["drums"]:
		mesh += lathe((x, deck, z), UP, [(-0.02, radius * 1.1), (0.08, radius * 1.1), (0.1, radius), (top - deck - 0.05, radius), (top - deck, radius * 0.85)], 22)
	for x0, x1, z0, z1, y in q["lockers"]:
		half += between((x0, deck - 0.02, z0), (x1, y, z1)) + between((min(x0, x1) - 0.02, y - 0.06, min(z0, z1) - 0.02), (max(x0, x1) + 0.02, y + 0.02, max(z0, z1) + 0.02))
	# small lockers along the inside of the slanting faces
	for x, z in q["corners"]:
		half += box((x, deck + 0.35, z), (0.5, 0.72, 0.52), [out, UP, np.cross(out, UP)])
	x, z, y = q["heads"]
	half += sensor_head(x, y, z, *q["looks"], deck)
	x, z = q["necks"]
	half += _swan(x, z, deck, 0.7, (0, 0, 1))
	x, z = q["stalk"]
	half += _swan(x, z, deck, 1.5, (0.7, 0, 0.7))
	x, z = q["peg"]
	half += mushroom(x, deck, z, 0.14, 0.5)
	x, z, size, y = q["box"]
	mesh += between((x - size / 2, deck - 0.02, z - size / 2), (x + size / 2, y, z + size / 2))
	x0, x1, z0, z1, y = q["cabinets"]
	half += between((x1, deck - 0.02, z0), (x0, y, z1)) + between((x1 - 0.02, y - 0.03, z0 - 0.02), (x0 + 0.02, y + 0.03, z1 + 0.02))
	x, z, long_, wide = q["raft"]
	# the skylight in its six-sided coaming
	six = lambda a, b: [(x + a / 2, z), (x + a * 0.32, z + b / 2), (x - a * 0.32, z + b / 2), (x - a / 2, z), (x - a * 0.32, z - b / 2), (x + a * 0.32, z - b / 2)]
	mesh += prism(six(long_, wide), deck - 0.02, deck + 0.4, six(long_ * 0.96, wide * 0.95))
	mesh += prism(six(long_ * 0.72, wide * 0.6), deck + 0.38, deck + 0.52, paint="dark") + between((x - 0.42, deck + 0.4, z - 0.28), (x + 0.42, deck + 0.58, z + 0.28), "white")
	# the upper roof: cameras in their housings, small posts, a white plate by the mast
	u = r["upper"]
	for x, z, turned in u["housings"]:
		half += housing((x, upper, z), turned, u["window"])
	half += mushroom(*u["post"][:1], upper, u["post"][1], 0.11, 0.4)
	x, z = u["plate"]
	half += between((x - 0.27, upper - 0.02, z - 0.12), (x + 0.27, upper + 0.06, z + 0.12), "white")
	# a white dome on its drum, and a pair of ribbed lamps on a post's cross-head
	x, z, radius, top = u["dome"]
	crown = 0.38
	half += lathe((x, upper, z), UP, [(-0.02, radius * 1.04), (0.03, radius * 1.04), (0.035, radius), (top - upper - crown, radius)] + [(top - upper - crown + crown * math.sin(t), radius * math.cos(t)) for t in np.linspace(0.12, math.pi / 2 - 0.05, 10)] + [(top - upper, 0)], 30, "panel")
	x, z, y = u["lamps"]
	half += tube((x, upper - 0.02, z), (x, y - 0.4, z), 0.032, segments=10)
	half += loft([[(x - 0.05, v, z - w), (x + 0.05, v, z - w), (x + 0.05, v, z + w), (x - 0.05, v, z + w)] for v, w in ((y - 0.42, 0.05), (y - 0.27, 0.1), (y - 0.26, 0.14), (y - 0.18, 0.13))], paint="white")
	for s in (1, -1):
		rings = [q for k in range(6) for q in ((0.026 * k, 0.052), (0.026 * k + 0.016, 0.042))]
		half += lathe((x, y - 0.18, z + 0.073 * s), UP, [(0, 0), *rings, (0.16, 0.05), (0.18, 0.045), (0.18, 0)], 16, "white")
	# a camera's box on the mast's foot, looking aft
	x, z, y = u["camera"]
	half += between((x - 0.1, y - 0.16, z - 0.1), (x + 0.1, y + 0.16, z + 0.1), "white") + between((x - 0.06, y - 0.1, 2.3), (x + 0.06, y - 0.02, z))
	face = Face((x - 0.1, y + 0.05, z), (-1, 0, 0))
	half += face.ring(ellipse(0.06, 0.06, 18, (0, 0)), ellipse(0.046, 0.046, 18, (0, 0)), 0.02, 0.01) + face.slab(ellipse(0.046, 0.046, 18, (0, 0)), 0.004, 0.01, "black")
	half += _blocks(u["blocks"], upper)
	# the raised corner abaft the long cover, its outer side the wall's own carried up
	a, b, c, high = u["step"]
	lean = F["aft"][0] / 2 * (high + 0.02)
	lower = [(x, upper - 0.02, z) for x, z in (a, b, c)]
	half += (loft([lower, [(a[0] + lean, upper + high - 0.004, a[1] - lean), (b[0], upper + high - 0.004, b[1]), (c[0] + lean, upper + high - 0.004, c[1] - lean)]], ends=("grey", "deck")))
	# the lamp on its shelf over the middle window, a camera to starboard
	x = F["house"]["eave"][1]
	y = F["house"]["eave"][0] - 0.02
	mesh += loft([[(x - 0.7, y - 0.12, s * 0.19) for s in (1, -1)] + [(x + 0.42, y + 0.02, -0.19), (x + 0.42, y + 0.02, 0.19)], [(x - 0.7, y + 0.06, s * 0.19) for s in (1, -1)] + [(x + 0.42, y + 0.06, -0.19), (x + 0.42, y + 0.06, 0.19)]])
	mesh += lathe((x + 0.24, y + 0.06, 0.015), UP, [(-0.01, 0.075), (0.06, 0.07), (0.07, 0.086), (0.095, 0.086), (0.1, 0.076), (0.13, 0.076)], 20) + lathe((x + 0.24, y + 0.19, 0.015), UP, [(0, 0.068), (0.09, 0.068)], 20, "glass") + lathe((x + 0.24, y + 0.28, 0.015), UP, [(0, 0.072), (0.012, 0.07), (0.018, 0.04), (0.018, 0)], 20, "dark")
	# a turning camera on the parapet, to starboard: its body hung from an arm, its ball and lens under it
	c = np.array([26.35, 18.56, 2.15])
	mesh += box((26.18, 18.8, 2.15), (0.4, 0.05, 0.09)) + lathe(c, UP, [(0.0, 0.112), (0.09, 0.115), (0.16, 0.1), (0.165, 0.085), (0.26, 0.082), (0.27, 0.07), (0.27, 0)], 22, "white")
	mesh += lathe(c, -UP, [(0.095 * math.sin(t), 0.095 * math.cos(t)) for t in np.linspace(0, math.pi / 2 - 0.05, 7)] + [(0.095, 0)], 20, "white") + lathe(c, (1, -0.12, 0), [(0.06, 0.078), (0.1, 0.075), (0.102, 0.058), (0.09, 0.055)], 18) + lathe(c, (1, -0.12, 0), [(0.085, 0.055), (0.092, 0.05), (0.092, 0)], 16, "black")
	# in each wing: the bearing dial on its stand by the bulwark, held to it by an arm; and to starboard the box on its
	# shelf by the door
	w, floor_ = r["wing"], F["wing"]["deck"]
	x, z = w["dial"]
	half += lathe((x, floor_, z), UP, [(-0.02, 0.17), (0.04, 0.17), (0.05, 0.095), (1.12, 0.095), (1.2, 0.14), (1.24, 0.14), (1.245, 0.23), (1.27, 0.235), (1.275, 0.15), (1.31, 0.135), (1.32, 0.15), (1.36, 0.15), (1.38, 0.12), (1.41, 0.11)], 28)
	half += tube((x, floor_ + 0.9, z), (x, floor_ + 0.9, F["wing"]["top"][3] - 0.05), 0.03, segments=8)
	x0, x1, y, deep = w["shelf"]
	v = HOUSE.flat(put(HOUSE, x=x0, y=y))[1]
	u0, u1 = sorted(HOUSE.flat(put(HOUSE, x=x, y=y))[0] for x in (x0, x1))
	mesh += HOUSE.slab(rectangle(u0, v - 0.02, u1, v), deep, 0.02) + HOUSE.slab(rectangle(u0 + 0.004, v - 0.09, u0 + 0.024, v - 0.01), deep * 0.7, 0.02) + HOUSE.slab(rectangle(u1 - 0.024, v - 0.09, u1 - 0.004, v - 0.01), deep * 0.7, 0.02)
	x, long_, wide, high = w["box"]
	z = put(HOUSE, x=x, y=y)[2] + deep * 0.5
	mesh += between((x - long_ / 2, y - 0.005, z - wide / 2), (x + long_ / 2, y + high, z + wide / 2), paint="white") + between((x - long_ / 2 - 0.01, y + high - 0.05, z - wide / 2 - 0.01), (x + long_ / 2 + 0.01, y + high - 0.03, z + wide / 2 + 0.01), paint="white")
	mesh += tube((x + 0.05, y + high - 0.01, z), (x + 0.05, y + high + 0.12, z), 0.03, segments=10, paint="white")
	return mesh + half.both()



def wing_side(wing, plate):
	# A bridge wing's outside, starboard: the raised sheet on its front and the plate bolted to it, the lamp on
	# the corner, the seams of the gate in its bulwark and of its foot, and the camera on its shelf
	(yk, x0, x1, zk), (yt, xt0, xt1, zt) = F["wing"]["knuckle"], F["wing"]["top"]
	side = Face((17.0, yt, zt), (0, (zk - zt) / (yt - yk), 1))
	corner = lambda y: np.array([x0 + (xt0 - x0) * (y - yk) / (yt - yk), y, zk + (zt - zk) * (y - yk) / (yt - yk)])
	corner_aft = lambda y: np.array([x1 + (xt1 - x1) * (y - yk) / (yt - yk), y, zk + (zt - zk) * (y - yk) / (yt - yk)])
	at = lambda x, y: side.flat(put(side, x=x, y=y))
	fore = lambda z, y: FOREWARD.flat(put(FOREWARD, y=y, z=z))
	top, foot, low = wing["panel"]
	sheet, lip = 0.03, yt - 0.02
	half = FOREWARD.slab(ordered([fore(corner(lip)[2] - 0.015, lip), fore(top, lip), fore(foot, low), fore(corner(low)[2] - 0.015, low)]), sheet)
	c = ordered([fore(z, y) for z, y in plate])
	half += FOREWARD.slab(c, sheet + 0.07) + _studs(FOREWARD, inset(c, 0.055), 0.125, 0.014, sheet + 0.075)
	a, b, sill = wing["gate"]
	for x in (a, b):
		(u0, v0), (u1, v1) = at(x, sill), at(x, yt - 0.01)
		half += side.slab(ordered([(u0 - 0.009, v0), (u0 + 0.009, v0), (u1 + 0.009, v1), (u1 - 0.009, v1)]), 0.004, 0.004, "dark")
	(u0, v0), (u1, v1) = at(a, sill), at(b, sill)
	half += side.slab(ordered([(u0, v0 - 0.009), (u1, v0 - 0.009), (u1, v0 + 0.009), (u0, v0 + 0.009)]), 0.004, 0.004, "dark")
	(u0, v0), (u1, v1) = at(b + 0.05, wing["seam"]), at(corner(wing["seam"])[0] - 0.02, wing["seam"])
	half += side.slab(ordered([(u0, v0 - 0.011), (u1, v0 - 0.011), (u1, v0 + 0.011), (u0, v0 + 0.011)]), 0.006, 0.005)
	(u0, v0), (u1, v1) = at(corner_aft(wing["seam"])[0] + 0.02, wing["seam"]), at(a - 0.05, wing["seam"])
	half += side.slab(ordered([(u0, v0 - 0.011), (u1, v0 - 0.011), (u1, v0 + 0.011), (u0, v0 + 0.011)]), 0.006, 0.005)
	half += side.slab(ellipse(0.03, 0.03, 12, at(*wing["drain"])), 0.006, 0.01, "dark")
	# its after face: a plate bolted on as before, the line of the sheet round it, and the weld at its foot
	rear, back = wing["after"], lambda z, y: AFTWARD.flat(put(AFTWARD, y=y, z=z))
	c = ordered([back(z, y) for z, y in rear["plate"]])
	half += AFTWARD.slab(c, 0.045) + _studs(AFTWARD, inset(c, 0.055), 0.125, 0.014, 0.05)
	run = [np.array(back(z, y)) for z, y in rear["edge"]]
	for k, (p, q) in enumerate(zip(run, run[1:])):
		over = unit(np.array([p[1] - q[1], q[0] - p[0]])) * 0.012
		half += AFTWARD.slab(ordered([p - over, q - over, q + over, p + over]), 0.008 + 0.004 * (k % 2), 0.01)
	(u0, v0), (u1, v1) = back(*rear["edge"][1]), back(corner_aft(rear["edge"][1][1])[2] - 0.03, rear["edge"][1][1])
	half += AFTWARD.slab(ordered([(u0, v0 - 0.011), (u1, v0 - 0.011), (u1, v0 + 0.011), (u0, v0 + 0.011)]), 0.016, 0.01)
	half += louvred(Face(side.at(*at(*wing["lamp"])), side.normal))
	wide, deep, reach = wing["shelf"]
	x, y, out = wing["camera"]
	z = put(side, x=x, y=y)[2]
	half += between((x - wide / 2, y - deep, z - 0.08), (x + wide / 2, y, z + reach)) + between((x - wide / 2 - 0.012, y - 0.03, z - 0.08), (x + wide / 2 + 0.012, y + 0.004, z + reach + 0.012))
	return half + watcher((x, y, out), (0.35, -0.05, 0.94))


def ordered(outline):
	# An outline turned to run counter-clockwise
	c = [np.asarray(q, float) for q in outline]
	return c if area(c) > 0 else c[::-1]


def louvred(face):
	# The lamp by a bridge wing's corner: a rounded housing on its plate, three slots round its fore side
	mesh = face.slab(rectangle(-0.17, -0.14, 0.17, 0.14, 0.07, 3), 0.04, 0.02)
	mesh += loft([[face.at(u, v, h) for u, v in rectangle(-w, -t, w, t, r, 4)] for h, w, t, r in ((0.03, 0.14, 0.11, 0.08), (0.15, 0.135, 0.105, 0.08), (0.185, 0.115, 0.085, 0.07), (0.195, 0.09, 0.065, 0.06))], smooth=True)
	for v in (-0.042, 0.0, 0.042):
		mesh += face.slab(rectangle(0.0, v - 0.012, 0.143, v + 0.012, 0.01, 2), 0.199, -0.06, "dark")
	return mesh


def watcher(foot, way):
	# A turning camera standing on its foot: a white head with a rounded top, a large lens over a small one
	c, way = np.asarray(foot, float), unit(np.array(way, float))
	mesh = lathe(c, UP, [(-0.01, 0.105), (0.05, 0.105), (0.06, 0.08), (0.085, 0.08)], 20)
	mesh += lathe(c, UP, [(0.08, 0.12), (0.09, 0.14), (0.28, 0.145), (0.34, 0.13), (0.395, 0.09), (0.425, 0.04), (0.43, 0.0)], 24, "white")
	for h, r in ((0.28, 0.06), (0.165, 0.033)):
		mesh += lathe(c + UP * h, way, [(0.09, r * 1.25), (0.156, r * 1.25), (0.158, r), (0.152, r * 0.95), (0.152, 0.0)], 16, "dark")
	return mesh


def edge_cover(corners, low, high, back):
	# The long round-edged cover over the roof's edge above an after radar, and the
	# dark slotted strip under its outer side. corners: its lower outer edge's two ends, then its inner's; back: how far the outer side
	# leans in by its top
	a, b, c, d = (np.array((x, 0.0, z)) for x, z in corners)
	along_, out = unit(b - a), unit(((a + b) - (c + d)) / 2)
	long_, deep = np.linalg.norm(b - a), abs((a - d) @ out)
	middle, tall = (a + b + c + d) / 4 + UP * (low + high) / 2, (high - low) / 2
	loops = []
	# its ends are cut square, their edges hardly rounded; the rings beside them keep its long sides flat
	for t, k in ((0, 0.018), (0.006, 0.006), (0.018, 0.0), (0.06, 0.0), (long_ - 0.06, 0.0), (long_ - 0.018, 0.0), (long_ - 0.006, 0.006), (long_, 0.018)):
		p, q = deep / 2 - k, tall - k
		loops.append([middle + along_ * (t - long_ / 2) + out * u + UP * v for u, v in rounded([(-p, -q), (p, -q), (p - back, q), (-p, q)], 0.12, 5)])
	mesh = loft(loops, "panel", smooth=True)
	axes = [along_, UP, np.cross(along_, UP)]
	edge = middle + out * (deep / 2 - 0.05)
	mesh += box(edge - out * 0.2 - UP * (tall + 0.03), (long_ - 0.12, 0.2, 0.4), axes, "dark")
	mesh += box(edge - UP * (tall + 0.055), (long_ - 0.128, 0.018, 0.03), axes)
	for k in range(26):
		t = (long_ - 0.3) * ((k + 0.5) / 26 - 0.5)
		mesh += box(edge + along_ * t - UP * (tall + 0.092), (0.035, 0.064, 0.022), axes)   # inside the lip's face and above the strip's foot: flush with either, two faces lay in one plane
	return mesh


def _blocks(ends, floor_):
	# The four blocks a long cover is clamped down with, along its inside
	(ax, az), (bx, bz) = ends
	line = unit(np.array([bx - ax, 0, bz - az]))
	mesh = Mesh()
	for t in np.linspace(0, 1, 4):
		mesh += box((ax + (bx - ax) * t, floor_ + 0.05, az + (bz - az) * t), (0.5, 0.14, 0.4), [line, UP, np.cross(line, UP)])
	return mesh


def housing(foot, turned, window):
	# A camera's housing: a many-sided cap of flat facets, a square bay with a dark window in it standing
	# out of one side. turned: the window's bearing from aft, in degrees toward the outside; window: how
	# far out it stands, its half-width, its foot and its top over the roof
	foot, t = np.asarray(foot, float), math.radians(turned)
	way = np.array([-math.cos(t), 0, math.sin(t)])
	side = np.cross(UP, way)
	at = lambda p, u, v: foot + way * p + side * u + UP * v
	ring = lambda r, v, turn: [at(r * math.cos(a), r * math.sin(a), v) for a in (math.pi / 4 * (k + turn) for k in range(8))]
	n, loops = 8, [ring(0.33, -0.02, 0.5), ring(0.34, 0.33, 0), ring(0.25, 0.655, 0.5)]
	points, faces = [p for q in loops for p in q], [tuple(range(16, 24))]
	for i in range(n):
		faces += [(i, (i + 1) % n, n + (i + 1) % n), (i, n + (i + 1) % n, n + i)]
		faces += [(n + i, n + (i + 1) % n, 2 * n + i), (n + (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i)]
	middle = foot + UP * 0.3
	mesh = S.facing(Mesh().add(points, faces), lambda c: c - middle)
	out, wide, low, high = window
	bay = lambda p, w, a, b: [at(p, u, v) for u, v in ((w, a), (w, b - 0.05), (w - 0.05, b), (0.05 - w, b), (-w, b - 0.05), (-w, a))]
	mesh += loft([bay(0.0, wide + 0.05, low - 0.1, high + 0.08), bay(out - 0.03, wide + 0.05, low - 0.1, high + 0.08), bay(out, wide + 0.035, low - 0.08, high + 0.065)])
	face, corner = Face(at(out, 0, 0), way), 0.045
	pane = rectangle(-wide, low, wide, high, corner, 3)
	return mesh + face.ring(rectangle(-wide - 0.02, low - 0.02, wide + 0.02, high + 0.02, corner, 3), pane, 0.012, 0.01) + face.slab(pane, 0.004, 0.01, "black")


def turret(q, deck):
	# The electro-optical director behind the parapet: a head with five windows in
	# its face, hung in a yoke that turns on a box
	x0, x1, z, top = q["box"]
	mesh = between((x1, deck - 0.02, -z), (x0, top, z))
	x, middle, high, side = q["block"]
	mesh += between((x - side / 2, top - 0.02, middle - side / 2), (x + side / 2, top + high, middle + side / 2))
	x, cz, y = q["head"]
	at = lambda e, v, u: np.array([x + e, y + v, cz + u])
	mesh += lathe((x, top, cz), UP, [(-0.02, 0.27), (0.05, 0.27), (0.07, 0.235), (0.11, 0.235), (0.13, 0.2), (y - 0.43 - top, 0.2)], 28)
	# the yoke, its edges cut back fore and aft
	outer, inner = [(0.456, 0.15), (0.456, -0.32), (0.3, -0.44)], [(0.26, -0.36), (0.335, -0.27), (0.335, 0.17)]
	pulled = [(0.4, 0.12), (0.4, -0.29), (0.27, -0.42)], [(0.26, -0.37), (0.345, -0.27), (0.345, 0.14)]
	around = lambda pair: [*pair[0], *[(-a, b) for a, b in pair[0][::-1]], *[(-a, b) for a, b in pair[1][::-1]], *pair[1]]
	mesh += loft([[at(e, v, u) for u, v in around(pair)] for e, pair in ((-0.21, pulled), (-0.13, (outer, inner)), (0.13, (outer, inner)), (0.21, pulled))])
	for s in (1, -1):
		mesh += lathe(at(0, 0, s * 0.3), (0, 0, s), [(0, 0.1), (0.05, 0.1)], 18)
		for v in (0.06, -0.04, -0.14, -0.24):
			mesh += lathe(at(0.17, v, s * 0.428), (0.58, 0, s * 0.81), [(-0.01, 0.009), (0.006, 0.009), (0.008, 0.005)], 8, "dark")
	# the head: one outline seen from the side, drawn in toward each end
	side = [(0.3, -0.27), (0.3, 0.19), (0.27, 0.23), (0.06, 0.36), (-0.2, 0.36), (-0.3, 0.24), (-0.3, -0.2), (-0.2, -0.31), (0.22, -0.31)]
	near = [(0.24, -0.23), (0.24, 0.13), (0.22, 0.16), (0.04, 0.25), (-0.18, 0.25), (-0.25, 0.17), (-0.25, -0.16), (-0.17, -0.25), (0.18, -0.25)]
	mesh += loft([[at(e, v, u) for e, v in outline] for u, outline in ((-0.315, near), (-0.235, side), (0.235, side), (0.315, near))])
	face = Face(at(0.3, 0, 0), (1, 0, 0))
	port = np.sign(face.flat(at(0.3, 0, -1))[0])
	for u, v, wide, tall, paint in ((-0.13, 0.13, 0.068, 0.062, "bronze"), (-0.12, -0.035, 0.055, 0.052, "glass"), (-0.135, -0.19, 0.09, 0.076, "glass"), (0.13, 0.08, 0.09, 0.094, "glass"), (0.13, -0.155, 0.095, 0.086, "glass")):
		hole = rounded(rectangle(u * port - wide, v - tall, u * port + wide, v + tall), min(wide, tall) * 0.55, 4)
		mesh += face.ring(inset(hole, -0.012), hole, 0.008, 0.01) + face.slab(hole, 0.003, 0.01, paint)
	return mesh


def ball_camera(q, deck):
	# A camera in a round head on a flared stand, before the director: its drum
	# tilts between two cheeks, a capped lens and a small window in its flat front
	x, z, r, y = q
	at = lambda e, v, u: np.array([x + e, y + v, z + u])
	mesh = lathe((x, y, z), UP, [(deck - y - 0.02, 0.33), (-0.49, 0.33), (-0.48, 0.345), (-0.43, 0.345), (-0.32, 0.16), (-0.29, 0.155), (-0.285, 0.115), (-0.2, 0.115)], 28)
	turn_ = lambda radius, low=-9.0: [(max(low, radius * math.cos(t)), radius * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 29)[:-1]]
	flat = lambda radius, front: [(min(front, a), b) for a, b in turn_(radius)]
	mesh += loft([[at(a, b, u) for a, b in flat(r, r - 0.02)] for u in (-0.172, 0.172)])
	for s in (1, -1):
		# a cheek: round above, carried down square to the bowl
		rings = ((0.18, r - 0.012), (0.235, r * 0.8), (0.312, r * 0.42))
		mesh += loft([[at(a, b, s * u) for a, b in turn_(radius)] for u, radius in rings], smooth=False)
	bowl = lambda wide, deep, v: [at(e, v, u) for e, u in rounded(rectangle(-deep, -wide, deep, wide), min(wide, deep) * 0.6, 4)]
	mesh += loft([bowl(0.115, 0.115, -0.262), bowl(0.27, 0.17, -0.225), bowl(0.308, 0.195, -0.15), bowl(0.308, 0.16, 0.0)])
	front = Face(at(r - 0.02, 0, 0), (1, 0, 0))
	port = np.sign(front.flat(at(r - 0.02, 0, -1))[0])
	mesh += front.ring(ellipse(0.112, 0.112, 28, (-0.02 * port, -0.014)), ellipse(0.1, 0.1, 28, (-0.02 * port, -0.014)), 0.008, 0.01) + front.slab(ellipse(0.1, 0.1, 28, (-0.02 * port, -0.014)), 0.012, 0.005, "white")
	a = 0.52
	slope = Face(at(r * math.cos(a), r * math.sin(a), 0), (math.cos(a), math.sin(a), 0))
	mesh += slope.ring(ellipse(0.056, 0.056, 18, (0.093 * port, 0)), ellipse(0.045, 0.045, 18, (0.093 * port, 0)), 0.008, 0.02) + slope.slab(ellipse(0.045, 0.045, 18, (0.093 * port, 0)), 0.004, 0.02, "bronze")
	return mesh


def _signal_lamp(q, deck):
	# Two lenses, one over the other, in the open front of a six-sided case, on a pillar
	x, z, low, high = q
	mesh = lathe((x, deck, z), UP, [(-0.02, 0.17), (0.05, 0.17), (0.06, 0.145), (low - deck - 0.09, 0.145), (low - deck - 0.08, 0.125), (low - deck + 0.01, 0.125)], 24)
	middle = (high + low) / 2
	shape = ((low, 0.083, 0.13), (middle, 0.133, 0.13), (high, 0.085, 0.07))
	mesh += loft([[(x + e, y, z + s) for e, s in ((deep - 0.05, w), (deep - 0.05, -w), (-deep, -w), (-deep, w))] for y, w, deep in shape])
	for s in (1, -1):
		# the front's two cheeks, either side of the channel
		mesh += loft([[(x + e, y, z + s * u) for e, u in ((deep, 0.066), (deep, w - 0.02), (deep - 0.05, w), (deep - 0.05, 0.066))] for y, w, deep in shape])
	mesh += between((x + 0.0, low + 0.005, z - 0.067), (x + 0.082, high - 0.005, z + 0.067), "black")
	y = high - 0.09
	mesh += lathe((x + 0.07, y, z), (1, 0, 0), [(0, 0.063), (0.045, 0.063), (0.045, 0.052), (0.03, 0.052)], 22) + lathe((x + 0.07, y, z), (1, 0, 0), [(0, 0.052), (0.028, 0.052), (0.032, 0.03), (0.032, 0)], 22, "glass")
	f = Face((x + 0.115, (low + middle) / 2 + 0.01, z), (1, 0, 0))
	mesh += f.ring(rectangle(-0.066, -0.115, 0.066, 0.115), rectangle(-0.052, -0.1, 0.052, 0.1), 0.02, 0.05) + f.slab(rectangle(-0.04, 0.015, 0.04, 0.045), 0.0, 0.034, "white")
	return mesh


def _swan(x, z, foot, high, way):
	# A lamp on a bent stalk
	way = unit(np.array(way, float))
	p = np.array([x, foot, z], float)
	path = [p - UP * 0.02, p + UP * (high - 0.18), p + UP * (high - 0.05) + way * 0.06, p + UP * high + way * 0.2, p + UP * (high - 0.02) + way * 0.36]
	return lathe(p, UP, [(-0.02, 0.09), (0.04, 0.09), (0.06, 0.05)], 12) + sweep(path, 0.028, 8) + lathe(path[-1] + way * -0.02, unit(way - UP * 0.35), [(-0.05, 0.05), (0.02, 0.1), (0.12, 0.1)], 14) + lathe(path[-1] + unit(way - UP * 0.35) * 0.1, unit(way - UP * 0.35), [(0, 0.085), (0.012, 0.085)], 14, "lights")


def waist_roofs():
	r, half, mesh = L["roofs"], Mesh(), Mesh()
	y = F["terrace"]
	w = r["waist"]
	# the intakes in the deck, a dark mesh in each low coaming, bars across one
	for x0, z0, x1, z1 in w["hatches"]:
		half += between((x0, y - 0.02, z0), (x1, y + 0.05, z1), "dark") + _coaming(x0, z0, x1, z1, y, 0.07, 0.05)
	x0, z0, x1, z1 = w["well"]
	half += _coaming(x0, z0, x1, z1, y, 0.07, 0.05) + between((x0 - 0.05, y - 0.01, z0 + 0.05), (x1 + 0.05, y + 0.02, z1 - 0.05), "black")
	for i in range(5):
		x = x0 + (x1 - x0) * (i + 0.7) / 5.6
		half += between((x - 0.03, y + 0.01, z0), (x + 0.03, y + 0.06, z1))
	# a low bar on legs abaft the foremost pair
	x, z0, z1, high = w["guard"]
	half += between((x - 0.025, y + high - 0.05, z0), (x + 0.025, y + high, z1))
	for z in (z0, z1):
		half += between((x - 0.021, y - 0.02, z - 0.021), (x + 0.021, y + high - 0.004, z + 0.021))
	# the rail the halyards come down to
	x, zs, wires = w["bar"]
	half += rail([(x, y, z) for z in zs], wires[-1], [v / wires[-1] for v in wires], 99, 0.024, post=0.024)
	# a box, and the lockers along the slanting ends: by the mast house against its wall, aft clear of the bulwark
	half += between((w["box"][0] - 0.2, y - 0.02, w["box"][1] - 0.2), (w["box"][0] + 0.2, y + w["low"], w["box"][1] + 0.2))
	k, z0, z1, top = w["locker"]
	wall = lambda v, z: S.aft_x(v, z) + 0.03
	corner = lambda v, z: [(z + k, v, z), (z + k + (wall(v, z) - z - k) / 2, v, z - (wall(v, z) - z - k) / 2)]
	half += loft([[*corner(v, z0), *corner(v, z1)[::-1]] for v in (y - 0.02, top)])
	x, z, long_, wide = w["slab"]
	half += box((x, y + w["high"] / 2, z), (long_, w["high"], wide), [unit((1.0, 0, 1.0)), UP, np.cross(unit((1.0, 0, 1.0)), UP)])
	# along the mast house's foot a dark line, and on its wall a shelf
	z0, z1 = S.aft_face(y)[2], S.side(9.5, y) - 0.2
	half += loft([[(S.aft_x(v, z) - d, v, z + d) for v, d in ((y, -0.03), (y, 0.01), (y + 0.08, 0.01), (y + 0.08, -0.03))] for z in (z0, z1)], "dark")
	z0, z1, v = w["shelf"]
	half += loft([[(S.aft_x(v + h, z) - d, v + h, z + d) for d, h in ((-0.03, 0.0), (0.09, 0.0), (0.09, 0.05), (-0.03, 0.05))] for z in (z0, z1)])
	# the sound projector by the rafts: a round barred face in a drum, a yoke, a jointed foot
	x, z, middle = w["horn"]
	way, r_ = np.array([0.0, 0.0, 1.0]), 0.205
	half += box((x, (y + middle) / 2 - 0.13, z - 0.02), (0.2, middle - y - 0.24, 0.2), top=0.9) + box((x, middle - 0.27, z - 0.02), (0.13, 0.1, 0.13)) + box((x + 0.12, y + 0.2, z - 0.02), (0.08, 0.14, 0.12)) + lathe((x, middle - 0.24, z - 0.02), UP, [(0, 0.05), (0.06, 0.05)], 12, "dark")
	half += lathe((x, middle, z), way, [(-0.2, 0), (-0.2, 0.13), (-0.185, r_ - 0.02), (-0.1, r_ - 0.02), (-0.09, r_), (0.08, r_), (0.08, r_ - 0.02), (0.06, r_ - 0.02)], 32) + lathe((x, middle, z), way, [(0.0635, r_ - 0.02), (0.0655, 0)], 32, "pot")
	for k in range(9):
		b = (k - 4) * 0.041
		reach = math.sqrt((r_ - 0.02) ** 2 - b ** 2)
		half += between((x - reach, middle + b - 0.009, z + 0.055), (x + reach, middle + b + 0.009, z + 0.076))
	half += between((x - 0.012, middle - r_ + 0.03, z + 0.06), (x + 0.012, middle + r_ - 0.03, z + 0.079))
	half += projector(r["projector"])
	# the trough: the platform by the mast, the well and slots before the funnel
	t, floor_ = r["trough"], L["casing"]["trough"][3]
	mesh += platform(r["platform"], floor_)
	f = Face((0, floor_, 0), UP, (1, 0, 0))
	x0, x1, z = t["well"]
	q = rectangle(*f.flat((x0, floor_, -z)), *f.flat((x1, floor_, z)))
	mesh += f.slab(q, 0.012, 0.0, "black") + f.ring(inset(q, -0.07), q, 0.12, 0.0)
	x0, x1, reach, count = t["slots"]
	for k in range(count):
		z = -reach + (2 * reach) * (k + 0.5) / count
		q = rectangle(*f.flat((x0, floor_, z - 0.5)), *f.flat((x1, floor_, z + 0.5)), 0.08, 2)
		mesh += f.slab(q, 0.012, 0.0, "black") + f.ring(inset(q, -0.05), q, 0.09, 0.0)
	# each uptake's pipe down its mouth, a collar round it held by a ring of clips
	c = r["casing"]
	u = L["casing"]["uptakes"]
	for name, plate in (("forward", S.hood_plate), ("after", lambda x: L["casing"]["after"][2] - u["drop"])):
		x, z, radius, clips = c["uptakes"][name]
		top = plate(x) - 0.35
		for s in (1, -1):
			mesh += lathe((x, top, s * z), UP, [(-0.62, radius + 0.03), (0, radius + 0.03), (0, radius - 0.05), (-0.58, radius - 0.05), (-0.58, 0)], 48, "black")
			for k in range(clips):
				angle = 2 * math.pi * (k + 0.5) / clips
				way = np.array([math.cos(angle), 0, math.sin(angle)])
				along_ = np.array([-way[2], 0, way[0]])
				foot = np.array([x, top, s * z]) + way * (radius + 0.02)
				mesh += loft([[foot + way * a + along_ * b + (0, y, 0) for a, b in ((0, -0.06), (0.05, -0.06), (0.05, 0.06), (0, 0.06))] for y in (-0.05, 0.03)])
	# on the casing's roof: the stick aerial's drum to starboard, a ringed plate to port, the reels of line
	roof = L["casing"]["roof"]
	x, z, radius, low, high = c["can"]
	mesh += lathe((x, 0, z), UP, [(low - 0.1, 0), (low - 0.1, 0.05), (low - 0.05, 0.05), (low, radius), (high - 0.06, radius), (high, radius * 0.7), (high, 0)], 24)
	mesh += box((x, low - 0.12, z), (0.33, 0.02, 0.33)) + lathe((x, 0, z), UP, [(low - 0.112, 0), (low - 0.112, 0.08), (low - 0.095, 0.08), (low - 0.095, 0)], 16)
	for a, b in ((0.13, 0.13), (-0.13, 0.13), (0.13, -0.08), (-0.13, -0.08)):
		mesh += tube((x + a, roof - 0.02, z + b), (x + a, low - 0.12, z + b), 0.02, segments=8)
	mesh += tube((x, roof - 0.02, z), (x, low - 0.13, z), 0.022, segments=8, paint="black") + sweep([(x - 0.03, low - 0.08, z - 0.03), (x - 0.06, low - 0.07, z - 0.12), (x - 0.08, low - 0.14, z - 0.19), (x - 0.07, low - 0.23, z - 0.16), (x - 0.03, low - 0.26, z - 0.02)], 0.009, 6, "black")
	x, z, radius = c["ring"]
	mesh += between((x - 0.3, roof - 0.02, z - 0.3), (x + 0.3, roof + 0.08, z + 0.3)) + torus((x, roof + 0.1, z), UP, radius, 0.035, "grey")
	# by the leaning whip's foot: a low case, and a vent across from it
	x, z, long, wide, high = c["case"]
	mesh += between((x - long / 2, roof - 0.02, z - wide / 2), (x + long / 2, roof + high, z + wide / 2))
	x, z, radius, high = c["vent"]
	mesh += mushroom(x, roof, z, radius, high)
	x, z, top, radius, (foot, head, wide) = c["cone"]
	profile = [(0, radius), (0.49, radius), (0.51, 0.123), (0.61, 0.112), (0.95, 0.074), (0.97, 0.079), (1.0, 0.079)]
	tall = top - roof
	collar = tall - 0.497
	at = lambda t: collar + (tall - collar) * (t - 0.5) / 0.5 if t > 0.5 else collar * t / 0.5
	mesh += lathe((x, roof, z), UP, [(-0.02, radius)] + [(at(t), r) for t, r in profile[1:]] + [(tall, 0)], 24)
	# the opening in its after side, framed
	slope = Face((x - 0.108, (foot + head) / 2, z), (-1, 0.12, 0))
	hole = rectangle(-wide / 2, (foot - head) / 2, wide / 2, (head - foot) / 2, 0.03, 3)
	mesh += slope.slab(hole, 0.012, 0.03, "black") + slope.ring(inset(hole, -0.014), hole, 0.02, 0.03)
	# on the strip between the after funnel's mouths, just inside its rim: a tall cone with a caged lamp on it
	(x, z), top, (r0, r1) = c["beacon"]["place"], c["beacon"]["top"], c["beacon"]["radii"]
	foot = L["casing"]["after"][2] - u["drop"]
	mesh += lathe((x, 0, z), UP, [(foot - 0.02, r0 + 0.04), (foot + 0.03, r0 + 0.04), (foot + 0.035, r0), (top - 0.15, r1), (top - 0.145, r1 + 0.006), (top - 0.066, r1 + 0.006), (top - 0.06, r1 - 0.012), (top - 0.06, 0)], 24)
	mesh += lathe((x, 0, z), UP, [(top - 0.06, 0.028), (top - 0.015, 0.028), (top - 0.01, 0)], 12, "lights") + lathe((x, 0, z), UP, [(top - 0.012, 0), (top - 0.012, r1), (top, r1), (top, 0)], 16, "pot")
	for k in range(4):
		t = math.pi / 2 * k + 0.4
		mesh += tube((x + (r1 - 0.006) * math.cos(t), top - 0.065, z + (r1 - 0.006) * math.sin(t)), (x + (r1 - 0.006) * math.cos(t), top - 0.008, z + (r1 - 0.006) * math.sin(t)), 0.005, segments=5, paint="pot")
	# the studs in the hood's plates
	h, r = S.hood_planes(), L["hood"]
	for y, z in r["studs"]["aft"]:
		mesh += lathe((h["aft"](y), y, z), (-1, 0.1, 0), [(-0.02, 0.035), (0.012, 0.035), (0.02, 0.025), (0.02, 0)], 12, "brown")
	for x, y in r["studs"]["side"]:
		for s in (1, -1):
			mesh += lathe((x, y, s * h["side"](y)), (0, 0.25, s), [(-0.02, 0.035), (0.012, 0.035), (0.02, 0.025), (0.02, 0)], 12, "brown")
	return mesh + half.both()


def platform(q, floor_):
	# The grated platform across the trough behind the mast, on legs and the casing's walls: two rails side by
	# side, four reels of line, two rings, and over it on the mast house's wall a hatch and a camera
	mesh, half = Mesh(), Mesh()
	x0, top, wide = q["edge"]
	x1 = S.aft_face(top)[0]
	deck = top - 0.035
	for z in (-wide, wide - 0.07):
		mesh += between((x0, top - 0.07, z), (x1 + 0.02, top, z + 0.07), "black")
	for x in (x0, (x0 + x1) / 2, x1 - 0.06):
		mesh += between((x, top - 0.07, -wide + 0.06), (x + 0.07, top - 0.002, wide - 0.06), "black")
	for z in np.arange(-wide + 0.17, wide - 0.1, 0.1):
		mesh += between((x0 + 0.06, deck, z - 0.012), (x1, top - 0.006, z + 0.012), "dark")
	for x in np.arange(x0 + 0.3, x1 - 0.1, 0.3):
		mesh += between((x - 0.008, top - 0.022, -wide + 0.06), (x + 0.008, top - 0.008, wide - 0.06), "dark")
	for x, z in q["legs"]:
		mesh += between((x - 0.035, floor_ - 0.02, z - 0.035), (x + 0.035, top - 0.05, z + 0.035), "black")
	(xa, za), *_, (xb, zb) = q["legs"]
	mesh += between((xa - 0.03, floor_ - 0.01, za), (xa + 0.03, floor_ + 0.06, q["legs"][2][1]), "black") + between((xa, floor_ - 0.01, za - 0.03), (xb + 0.15, floor_ + 0.055, za + 0.03), "black")
	for x, z0, z1, head, bars in q["rails"]:
		for z in np.linspace(z0, z1, 3):
			mesh += tube((x, top - 0.03, z), (x, head, z), 0.0275, segments=10)
		for y in bars:
			mesh += tube((x, y, z0), (x, y, z1), 0.02, segments=8)
	for z in q["stays"]:
		x, y = q["rails"][0][0], q["rails"][0][4][1]
		mesh += tube((x, y, z), (S.aft_face(y)[0] + 0.02, y, z), 0.009, segments=6)
	# each reel: a drum of rope between two plates on feet, a rod across their heads with a knob away from its fellow
	x, zs, y = q["reels"]
	for z, way in zip(zs, (-1, 1)):
		mid = np.array([x, y, z])
		for s in (1, -1):
			half += Face(mid + (0, 0, s * 0.115), (0, 0, s)).slab(rounded([(-0.13, -0.19), (0.13, -0.19), (0.1, 0.17), (-0.1, 0.17)], 0.05, 3), 0.01, 0.01) + lathe(mid + (0, 0, s * 0.12), (0, 0, s), [(0, 0.035), (0.02, 0.035), (0.02, 0)], 12)
		half += lathe(mid, (0, 0, 1), [p for k in range(9) for p in ((-0.105 + 0.0233 * k, 0.098), (-0.093 + 0.0233 * k, 0.108))], 18, "rail") + between(mid + (-0.14, top - y - 0.01, -0.16), mid + (0.14, -0.165, 0.16), "dark")
		half += tube(mid + (0, 0.13, -way * 0.13), mid + (0, 0.13, way * 0.2), 0.012, segments=8) + lathe(mid + (0, 0.13, way * 0.19), (0, 0, way), [(0, 0.012), (0.008, 0.024), (0.034, 0.024), (0.042, 0)], 12)
	x, zs = q["rings"]
	for z in zs:
		mesh += torus((x, top + 0.085, z), (1, 0, 0), 0.07, 0.02, "grey", segments=20, sides=8)
	wall = S.aft_wall()
	mesh += flush_hatch(wall, *q["hatch"])
	z, y = q["camera"]
	x = put(wall, y=y + 0.3, z=z)[0]
	mesh += between((x - 0.52, y + 0.25, z - 0.2), (x + 0.03, y + 0.3, z + 0.2), "black") + lathe((x - 0.36, y, z), UP, [(0.26, 0.06), (0.16, 0.07), (0.155, 0.1)] + [(0.16 * math.cos(t), 0.16 * math.sin(t)) for t in np.linspace(0.7, math.pi, 10)], 24, "white")
	return mesh + half.both()


def projector(q):
	# The small trained mount on the waist roof's after corner: a pillar, a yoke with a sight head in it,
	# trained outboard, and on the pillar's outboard side a frame of eight open tubes laid fore and aft
	x, z = q["place"]
	foot, flange, neck, seat, top = q["heights"]
	mesh = lathe((x, 0, z), UP, [(foot - 0.02, 0.2), (flange - 0.13, 0.2), (flange - 0.125, 0.212), (flange, 0.212), (flange + 0.005, 0.19), (neck, 0.118), (neck + 0.015, 0.14), (neck + 0.045, 0.14), (neck + 0.06, 0.1), (seat - 0.08, 0.1)], 28)
	for k in range(10):
		t = math.pi / 5 * k
		mesh += lathe((x + 0.202 * math.cos(t), flange, z + 0.202 * math.sin(t)), UP, [(0, 0.009), (0.012, 0.008)], 6)
	# a plate on the pillar's flank
	mesh += loft([[(x + 0.05 * e - 0.02 * way, y, z + 0.02 * way) for e, way in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for y in (seat - 0.1, seat - 0.02)])
	t = math.radians(q["trained"])
	out, side = np.array([math.cos(t), 0, math.sin(t)]), np.array([-math.sin(t), 0, math.cos(t)])
	c, tall = np.array([x, 0, z]), top - seat
	at = lambda a, b, y: c + out * a + side * b + UP * y
	# the yoke: its floor, an arm each side with cut corners
	mesh += loft([[at(a, b, y) for a, b in ((-0.2, -0.24), (0.14, -0.24), (0.14, 0.24), (-0.2, 0.24))] for y in (seat - 0.02, seat + 0.06)])
	for s in (1, -1):
		arm = [(-0.17, seat), (0.1, seat), (0.17, seat + tall * 0.35), (0.17, top - 0.09), (0.11, top - 0.02), (-0.11, top - 0.02), (-0.17, top - 0.09), (-0.2, seat + tall * 0.35)]
		mesh += loft([[at(a, s * e, y) for a, y in arm] for e in (0.185, 0.245)]) + lathe(at(0.0, s * 0.245, seat + tall * 0.58), side * s, [(0, 0.07), (0.02, 0.07), (0.025, 0.05), (0.025, 0)], 18)
	# the head between them, its front a cut-cornered face with one large glass and three small
	outline = lambda w, low, high, cut: [(w, low + cut), (w, high - cut), (w - cut, high), (-w + cut, high), (-w, high - cut), (-w, low + cut), (-w + cut, low), (w - cut, low)]
	mesh += loft([[at(a, b, y) for b, y in outline(w, low, high, 0.05)] for a, w, low, high in ((-0.24, 0.12, seat + 0.13, top - 0.06), (-0.18, 0.17, seat + 0.08, top), (0.26, 0.17, seat + 0.08, top), (0.3, 0.15, seat + 0.1, top - 0.02))])
	middle = (seat + 0.08 + top) / 2
	for b, y, radius, paint in ((0.0, middle - 0.02, 0.085, "glass"), (-0.075, middle + 0.13, 0.032, "glass"), (0.06, middle + 0.135, 0.036, "glass"), (0.03, middle - 0.15, 0.028, "dark")):
		p, lip = at(0.3, b, y), 0.02 if paint == "glass" else 0.016
		mesh += lathe(p, out, [(-0.01, radius + 0.016), (lip, radius + 0.016), (lip, radius), (0.003, radius)], 22) + lathe(p, out, [(0.006, radius), (0.0061, 0)], 22, paint)
	# the tubes, open at both ends
	rows, pitch, radius, long_ = 2, 0.1, 0.044, 0.24
	p = np.array([x, neck + 0.13, z + 0.33])
	mesh += box(p - (0, 0, 0.22), (0.113, 0.09, 0.14)) + box(p, (long_ - 0.12, 0.235, 0.43)) + box(p - UP * 0.15, (0.1, 0.08, 0.2))
	for a in range(4):
		for b in range(rows):
			for s in (1, -1):
				m = p + np.array([0, (b - 0.5) * 0.112, (a - 1.5) * pitch])
				mesh += lathe(m, (s, 0, 0), [(long_ / 2 - 0.08, radius + 0.005), (long_ / 2, radius + 0.005), (long_ / 2, radius), (long_ / 2 - 0.05, radius)], 16) + lathe(m, (s, 0, 0), [(long_ / 2 - 0.045, radius), (long_ / 2 - 0.044, 0)], 16, "black")
	return mesh + sweep([p - UP * 0.18, p - UP * 0.24 - (0, 0, 0.08), p - UP * 0.2 - (0, 0, 0.2)], 0.013, 6, "black")


def _coaming(x0, z0, x1, z1, y, high, thick):
	# A low wall round a rectangle on a roof
	x0, x1, z0, z1 = min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1)
	f = Face(((x0 + x1) / 2, y, (z0 + z1) / 2), UP, (1, 0, 0))
	outer = rectangle(*f.flat((x0, y, z0)), *f.flat((x1, y, z1)))
	return f.ring(outer, inset(outer, thick), high, 0.02)


def low_roof():
	# The low casing abaft the funnels
	q, c, half, mesh = L["roofs"]["low"], L["casing"], Mesh(), Mesh()
	(y, last), side = c["low"], S.casing_side(c["low"][0])
	# two covers, each a plate on studs over a black coaming
	x0, z0, x1, z1 = q["hatch"]
	high, thick, pitch, coaming = q["cover"]
	f = Face((0, y, 0), UP, (1, 0, 0))
	for s in (1, -1):
		o = rectangle(*f.flat((x0, y, s * z0)), *f.flat((x1, y, s * z1)), 0.3, 4)
		mesh += f.slab(o, high, thick - high, "deck", "deck") + f.slab(inset(o, 0.02), coaming, 0.01, "deck", "dark")
		rim = [np.array(p) for p in inset(o, 0.05)]
		steps = np.concatenate([[0], np.cumsum([np.linalg.norm(b - a) for a, b in zip(rim, rim[1:] + rim[:1])])])
		for d in np.arange(0, steps[-1] - pitch / 2, pitch):
			k = int(np.searchsorted(steps, d, "right")) - 1
			a, b = rim[k], rim[(k + 1) % len(rim)]
			p = f.at(*(a + (b - a) * (d - steps[k]) / (steps[k + 1] - steps[k])))
			mesh += box(p + UP * (high - thick + coaming) / 2, (0.035, high - thick - coaming + 0.01, 0.035), paint="dark")
	# two lifting lugs standing on each, their holes looking fore and aft
	x, a, b, tall = q["lugs"]
	for z in (a, b):
		stand = Face((x, y + high, z), (-1, 0, 0))
		outer = [(-0.1, -0.01), (0.1, -0.01)] + [(0.1 * math.cos(t), tall - 0.1 + 0.1 * math.sin(t)) for t in np.linspace(0, math.pi, 13)]
		half += lug(stand, outer, [np.array((0.05 * math.cos(t), tall - 0.105 + 0.065 * math.sin(t))) for t in np.linspace(0, 2 * math.pi, 17)[:-1]], paint="deck")
	# a warning head on its stand by the edge, beside it a stout post with a ring on it and a black manifold
	x, z = q["head"]
	half += sensor_head(x, y + q["stand"][0], z, *L["roofs"]["hangar"]["looks"], y, q["stand"][1:])
	x, z = q["post"]
	half += lathe((x, y, z), UP, [(-0.02, 0.05), (0.27, 0.05), (0.28, 0.06), (0.38, 0.06), (0.4, 0.045)], 12, "black") + lathe((x, y + 0.29, z), UP, [(0, 0.065), (0.08, 0.065)], 12)
	half += between((x - 0.09, y - 0.01, z + 0.06), (x + 0.09, y + 0.11, z + 0.5), "black")
	for w in (0.17, 0.36):
		half += lathe((x, y + 0.1, z + w), UP, [(0, 0.035), (0.05, 0.035), (0.06, 0.05), (0.09, 0.05)], 10)
	# the cabinet at the after corner, on black feet over a bar: a lid standing over it, a round boss and ribs on its face, a post with a lamp beside it
	x, z0, z1, deep = q["box"]
	a, b = x - deep / 2, x + deep / 2
	half += between((a, y + 0.03, z0), (b, y + 0.064, z1 + 0.08)) + between((a - 0.03, y + 0.28, z0 - 0.02), (b + 0.03, y + 0.36, z1 + 0.04), "white") + between((a, y + 0.11, z0), (b, y + 0.29, z1))
	for z in (z0 + 0.05, (z0 + z1) / 2, z1 - 0.05):
		half += between((a + 0.03, y - 0.01, z - 0.04), (b - 0.03, y + 0.12, z + 0.04), "black")
	after = Face((a, y + 0.2, 0), (-1, 0, 0))
	at = lambda z, h=0.0: after.flat((a, y + 0.2 + h, z))
	u, v = at(z0 + 0.09)
	half += after.ring(ellipse(0.078, 0.078, 20, (u, v)), ellipse(0.062, 0.062, 20, (u, v)), 0.02, 0.0) + after.slab(ellipse(0.063, 0.063, 20, (u, v)), 0.008, 0.0, "shade")
	for h in np.arange(-0.06, 0.071, 0.02):
		half += after.slab(rectangle(*at(z0 + 0.19, h - 0.005), *at(z1 - 0.14, h + 0.005)), 0.012, 0.0, "shade")
	half += between((a, y - 0.01, z1 + 0.01), (a + 0.07, y + 0.3, z1 + 0.07), "shade") + lathe((a - 0.01, y + 0.2, z1 + 0.04), (-1, 0, 0), [(0, 0.03), (0.04, 0.03), (0.055, 0.02)], 12, "lights")
	half += between((a, y + 0.02, z0 - 0.24), (a + 0.1, y + 0.16, z0 - 0.15)) + tube((a + 0.05, y - 0.01, z0 - 0.11), (a + 0.05, y + 0.17, z0 - 0.11), 0.022, segments=8, paint="black")
	# the shelf the waist's whips stand on: a hollow wedge, level on top
	x0, x1, tip, top, foot, end = q["bracket"]
	half += loft([[(e, foot, S.casing_side(foot) - 0.05), (e, end, tip), (e, top, tip), (e, top, S.casing_side(top) - 0.1)] for e in (x0, x1)])
	# a low lip along each side, black within, and the dark strip where the sloping face comes down
	fore = c["slope"][0] - 0.03
	last += c["corner"]
	half += between((last, y - 0.02, side - 0.05), (fore, y + q["lip"], side + 0.004), "deck") + between((last, y - 0.02, side - 0.09), (fore, y + q["lip"] - 0.02, side - 0.045), "dark")
	mesh += between((fore - 0.03, y - 0.01, -side + 0.05), (fore + 0.1, y + q["strip"], side - 0.05), "dark")
	return mesh + half.both()


def after_roofs():
	# On the after house and the hangar
	q, a, mesh, half = L["roofs"]["after"], L["after"], Mesh(), Mesh()
	y = a["house"]["top"][0]
	# the thick black stick aerial, its tube on two plates over a round stand that widens to its foot, its lead looped down beside
	foot, top, profile = L["domes"]["thick"]
	foot, head, seat = np.array(foot, float), profile[0][0], L["domes"]["stand"]
	mesh += lathe(foot, np.subtract(top, foot), [(seat[0], 0), (seat[0], 0.14), (seat[0] + 0.012, 0.14), (seat[0] + 0.013, 0.09), (head - 0.03, 0.09), (head - 0.029, 0.15), (head - 0.001, 0.15), *profile, (profile[-1][0], 0)], 24, "black")
	mesh += lathe(foot, UP, [(0.09, 0), (0.09, seat[2]), (seat[0] + 0.01, seat[1]), (seat[0] + 0.01, 0)], 28, "black") + lathe(foot, UP, [(-0.02, seat[2] + 0.006), (0.1, seat[2] + 0.006), (0.1, 0)], 28, "deck")
	mesh += sweep([foot + (0, a, -b) for a, b in ((head - 0.02, 0.14), (head - 0.03, 0.26), (head - 0.17, 0.36), (0.5, 0.25), (0.25, 0.18), (0.04, 0.17))], 0.012, 8, "black")
	# the pipe that takes the after pair's leads across her, on short posts, each lead hanging from its end to the insulator
	x, high, ends, hang, posts = q["coax"]
	mesh += tube((x, y + high, -ends), (x, y + high, ends), 0.014, segments=8, paint="black")
	for z in posts:
		half += tube((x, y - 0.01, z), (x, y + high, z), 0.012, segments=8, paint="black")
	half += sweep([(x, y + high, ends - 0.01), (x, y + high - 0.05, ends + 0.05), (x - 0.02, y + high - 0.07, ends + 0.1), (x - 0.04, y + high - 0.03, hang - 0.04), (x - 0.06, y + high + 0.03, hang)], 0.009, 8, "black")
	# two boxes on the centreline, each on four legs: a round plug in the after one's side, leads into the foot of the other
	for x, z, long_, wide, low, high in q["box"]:
		mesh += box((x, y + (low + high) / 2, z), (long_, high - low, wide), top=0.78) + between((x - 0.045, y + high - 0.01, z - 0.02), (x - 0.02, y + high + 0.003, z + 0.05), "dark")
		for e in (-1, 1):
			for s in (-1, 1):
				mesh += box((x + e * (long_ / 2 - 0.03), y + low / 2, z + s * (wide / 2 - 0.05)), (0.02, low + 0.02, 0.09), top=0.85)
	(x, z, long_, wide, low, high), (x1, z1, long1, _, low1, high1) = q["box"]
	mesh += lathe((x + 0.02, y + low + 0.14, z + wide / 2 - 0.05), (0, 0, 1), [(0, 0.045), (0.03, 0.045), (0.035, 0.06), (0.07, 0.06), (0.08, 0.04), (0.085, 0)], 16, "bronze")
	for e in (-0.1, 0.0, 0.07):
		mesh += tube((x1 - long1 / 2 + 0.06, y + low1 + 0.01, z1 + e), (x1 - long1 / 2 + 0.06, y + 0.03, z1 + e), 0.026, segments=10, paint="black")
	front = lambda v, h=0.0: x1 - long1 / 2 * (1 - 0.22 * (v - low1) / (high1 - low1)) - h
	mesh += sweep([(front(low1), y + low1 - 0.05, z1 - 0.13), (front(low1 + 0.1, 0.01), y + low1 + 0.1, z1 - 0.12), (front(low1 + 0.2, 0.02), y + low1 + 0.2, z1 - 0.04), (front(low1 + 0.1, 0.01), y + low1 + 0.1, z1 + 0.06), (front(low1), y + low1 - 0.05, z1 + 0.13)], 0.007, 6, "black")
	for x, z, long_, wide, high in q["cases"]:
		mesh += box((x, y + high / 2 - 0.01, z), (long_, high + 0.02, wide), top=0.85)
	level, r_ = q["port"]
	mesh += lathe((x, level, z + wide / 2 * (1 - 0.15 * (level - y) / high)), (0, 0.15, 1), [(-0.01, r_ + 0.016), (0.012, r_ + 0.016), (0.012, r_), (0.004, r_), (0.004, 0)], 20, ["grey"] * 3 + ["black"])
	x0, z0, x1, z1 = q["hatch"]
	f = Face((0, y, 0), UP, (1, 0, 0))
	mesh += f.slab(rectangle(*f.flat((x0, y, z0)), *f.flat((x1, y, z1)), 0.12, 3), 0.03, 0.01, "deck", "grey")
	for u in (0.25, 0.75):
		x = x0 + (x1 - x0) * u
		mesh += tube((x, y + 0.045, z0 + 0.12), (x + 0.1, y + 0.045, z1 - 0.12), 0.016, segments=6)
	# a whip on a tapered pillar at the after corner, a small box on the pillar's neck, the whip's lead down its port side
	x, z, neck, head, foot, wide, narrow, top = q["post"]
	mesh += box((x, (y + neck) / 2 - 0.01, z), (foot, neck - y + 0.02, foot), top=wide / foot) + box((x, (neck + head) / 2, z), (wide, head - neck, wide), top=narrow / wide)
	mesh += between((x - 0.04, neck + 0.02, z + narrow / 2 - 0.02), (x + 0.1, head - 0.03, z + wide / 2 + 0.06)) + box((x, y + 0.03, z), (foot + 0.012, 0.09, foot + 0.012), paint="deck")
	mesh += lathe((x - 0.03, head, z), UP, [(-0.01, 0.045), (0.03, 0.045), (0.035, 0.025), (0.05, 0)], 12) + tube((x - 0.03, head, z), (x - 0.06, top, z + 0.05), 0.024, 0.018, 8)
	mesh += sweep([(x - 0.05, head + 0.02, z - 0.02), (x - 0.06, head + 0.015, z - 0.08), (x - 0.06, head - 0.08, z - narrow / 2 - 0.03), (x - 0.05, neck, z - wide / 2 - 0.03), (x - 0.04, neck - 0.05, z - wide / 2)], 0.01, 6, "black")
	# a covered aerial at each fore corner: a tapered pedestal, a ring of thin posts between two plates, open to the sky, the cover on that
	x, z, neck, collar, top, radius = q["pedestals"]
	wide, narrow = q["stem"]
	half += box((x, (y + neck) / 2 - 0.01, z), (wide, neck - y + 0.02, wide), top=narrow / wide) + box((x, y + 0.04, z), (wide + 0.01, 0.12, wide + 0.01), paint="deck")
	half += lathe((x, 0, z), UP, [(neck - 0.002, 0), (neck - 0.002, 0.23), (neck + 0.036, 0.23), (neck + 0.036, 0)], 28)
	half += lathe((x, 0, z), UP, [(collar, 0), (collar, 0.21), (collar + 0.055, 0.21), (collar + 0.055, 0)], 28)
	for k in range(6):
		t = math.radians(8 + 60 * k)
		half += box((x + 0.2 * math.cos(t), (neck + 0.036 + collar) / 2, z + 0.2 * math.sin(t)), (0.012, collar - neck - 0.03, 0.028), [(math.cos(t), 0, math.sin(t)), UP, (-math.sin(t), 0, math.cos(t))])
	for e, o, long_ in ((-0.05, -0.08, 0.075), (0.03, 0.07, 0.06)):
		half += tube((x + e, collar + 0.01, z + o), (x + e, collar - long_, z + o), 0.02, segments=10, paint="black")
	half += sweep([(x - 0.05, collar - 0.07, z - 0.08), (x - 0.08, collar - 0.11, z - 0.03), (x - 0.03, neck + 0.05, z + 0.02), (x - 0.02, neck + 0.02, z + 0.03)], 0.008, 6, "black")
	half += _drum(x, z, radius, collar + 0.07, top)
	mesh += dome_well()
	h = L["roofs"]["hangar"]
	on = lambda at: S.after_deck(at[1])
	# a searchlight on a drum, its glass clamped in a ring
	(x, z, middle, radius), low = h["lamps"], on(h["lamps"])
	high = middle - low
	half += lathe((x, low, z), UP, [(-0.02, 0.112), (high - 0.26, 0.104)], 20, "deck")
	half += lathe((x, low, z), UP, [(high - 0.262, 0.107), (high - 0.255, 0.107), (high - 0.2, 0.098), (high - 0.19, 0.092), (high - 0.19, 0.035), (high - radius * 0.8, 0.035)], 20, "white")
	half += tube((x - 0.02, middle + 0.01, z - radius), (x - 0.02, middle - 0.01, z + radius), 0.006, segments=6)
	half += lathe((x + 0.06, middle, z), (-1, 0.06, 0), [(-0.05, 0), (-0.04, radius * 0.6), (0.02, radius), (0.09, radius), (0.09, radius * 0.8), (0.075, radius * 0.8)], 22, "white") + lathe((x + 0.06, middle, z), (-1, 0.06, 0), [(0.0785, radius * 0.8), (0.0795, 0)], 22, "lights")
	for k in range(6):
		t = 2 * math.pi * k / 6
		half += box((x - 0.03, middle + radius * math.cos(t), z + radius * math.sin(t)), (0.05, 0.035, 0.035), paint="white")
	(x, z, high), low = h["posts"], on(h["posts"])
	mesh += lathe((x, low, -z), UP, [(-0.02, 0.09), (high - 0.05, 0.075), (high - 0.04, 0.11), (high, 0.11), (high + 0.001, 0)], 14, "deck")
	# a dark post with a white head in two steps
	(x, z), low = h["peg"], on(h["peg"])
	mesh += lathe((x, low, z), UP, [(-0.02, 0.072), (0.2, 0.072)], 16, "deck") + lathe((x, low, z), UP, [(0.165, 0.074), (0.172, 0.083), (0.235, 0.083), (0.245, 0.075), (0.315, 0.075), (0.33, 0.063), (0.335, 0)], 18, "white")
	(x, z, y), low = h["heads"], on(h["heads"])
	half += sensor_head(x, y, z, *h["looks"], low)
	(x, z, high), low = h["poles"], on(h["poles"])
	half += tube((x, low - 0.02, z), (x, low + high, z), 0.035, segments=8) + tube((x, low + high * 0.7, z), (x + 0.1, low, z - 0.55), 0.02, segments=6) + tube((x, low + high * 0.7, z), (x + 0.6, low, z + 0.2), 0.02, segments=6)
	(x, z), low = h["ring"], on(h["ring"])
	# two coils of cable hung on the starboard rail
	(z_, y_, r), axis = h["coil"], (-0.6, 0, 0.8)
	for e in h["coils"]:
		mesh += torus((e, y_, z_), axis, r, 0.013, "black", segments=20, sides=6) + torus((e + 0.03, y_ - 0.01, z_ - 0.02), axis, r - 0.01, 0.011, "black", segments=20, sides=6)
	# the black hawser lead by the after corner, on its foot
	y_ = low + 0.27
	mesh += torus((x, y_, z), (-0.75, 0, 0.66), 0.155, 0.032, "black", segments=28) + box((x, low + 0.05, z), (0.06, 0.14, 0.1), paint="black")
	# a low lid over a dark coaming, a handle near its outboard edge, hinged inboard
	x0, x1, z0, z1 = h["lid"]
	low, middle = S.after_deck(z1) - 0.02, (x0 + x1) / 2
	plate_ = lambda y, d: [(x, y, z) for x, z in rounded(rectangle(x0 + d, z0 + d, x1 - d, z1 - d), 0.03, 3)]
	mesh += loft([plate_(low, 0.03), plate_(low + 0.075, 0.03)], "dark") + loft([plate_(low + y, d) for y, d in ((0.07, 0.004), (0.078, 0.0), (0.1, 0.0), (0.108, 0.008))], "deck")
	mesh += tube((middle - 0.06, low + 0.12, z1 - 0.1), (middle + 0.06, low + 0.12, z1 - 0.1), 0.01, segments=6, paint="dark") + tube((middle, low + 0.1, z1 - 0.1), (middle, low + 0.125, z1 - 0.1), 0.012, segments=6, paint="dark")
	for x in (x0 + 0.16, x1 - 0.16):
		mesh += tube((x - 0.06, low + 0.095, z0 - 0.012), (x + 0.06, low + 0.095, z0 - 0.012), 0.016, segments=8, paint="dark")
	# the screens between the decoy launchers: wedges on a low plinth
	x, foot, top = (L["decoys"]["screen"][k] for k in ("x", "foot", "top"))
	outline = lambda q: [(x + a * q[3] / 2, q[0], z) for a, z in ((1, q[1]), (1, q[2]), (-1, q[2]), (-1, q[1]))]
	half += loft([outline(foot), outline(top)])
	half += loft([outline([S.after_deck(foot[2]) - 0.02, foot[1] - 0.03, foot[2] + 0.02, foot[3] + 0.04]), outline([foot[0], foot[1] - 0.02, foot[2] + 0.005, foot[3] + 0.01])], "coaming")
	return mesh + half.both()


def dome_well():
	# On the floor round the big dome: a hatch with its hinges and handles, a cable to it, a low round cover
	d = L["after"]["dome"]
	y, (x0, z0, x1, z1) = d["well"]["floor"], d["trap"]
	f = Face((0, y, 0), UP, (1, 0, 0))
	mesh = f.slab(rectangle(*f.flat((x0, y, z0)), *f.flat((x1, y, z1)), 0.12, 3), 0.04, 0.01, "deck", "deck")
	for x in (x0 + 0.14, x1 - 0.16):
		mesh += box((x, y + 0.045, z1 - 0.08), (0.07, 0.05, 0.22), paint="deck")
	mesh += tube((x0 + 0.12, y + 0.06, z1 - 0.03), (x1 - 0.14, y + 0.06, z1 - 0.03), 0.02, segments=8, paint="deck")
	# the bar that holds it open, laid along its after edge, and its handle
	mesh += tube((x0 - 0.04, y + 0.03, z0 + 0.26), (x0 - 0.04, y + 0.03, z1 - 0.18), 0.018, segments=8, paint="white")
	for z in (z0 + 0.27, z1 - 0.19):
		mesh += tube((x0 - 0.04, y - 0.01, z), (x0 - 0.04, y + 0.03, z), 0.012, segments=6, paint="white")
	ends = np.array([(x0 + 0.08, y + 0.09, z0 + 0.07), (x0 + 0.25, y + 0.09, z0 + 0.15)])
	mesh += sweep([ends[0] - (0, 0.06, 0), ends[0], ends[1], ends[1] - (0, 0.06, 0)], 0.014, 6, "white")
	mesh += sweep([(x, y + 0.014, z) for x, z in d["lead"]], 0.014, 6, "black")
	x, z, r, high = d["disc"]
	return mesh + lathe((x, y, z), UP, [(-0.01, r * 0.8), (high - 0.03, r * 0.8), (high - 0.03, r), (high, r), (high + 0.01, r * 0.9), (high + 0.01, 0)], 20)


def aerials():
	# The covered dishes and the whips
	d, mesh = L["domes"], Mesh()
	for x, z, y, radius, foot in d["big"]:
		# a bulb: the ball, drawn in to its rim, on a round stand
		neck, a = L["after"]["cover"], L["after"]["access"]
		arc = [(y + radius * math.sin(t), radius * math.cos(t)) for t in np.linspace(0, math.pi / 2, 16)]
		arc[-1] = (y + radius, 0)
		heights = np.linspace(neck[-1][0], neck[0][0], 15)[:-1]
		run = S.monotone(sorted((h, r) for h, r in neck))
		stand, lugs = L["after"]["collar"]
		mesh += lathe((x, 0, z), UP, [(neck[-1][0], stand - 0.02)] + [(h, run(h)) for h in heights] + arc, 56, "radome")
		mesh += lathe((x, 0, z), UP, [(foot - 0.02, stand), (neck[-1][0] + 0.005, stand)], 40, "deck")
		for k in range(lugs):
			t = 2 * math.pi * k / lugs + 0.03
			mesh += box((x - (stand + 0.05) * math.cos(t), neck[-1][0] - 0.02, z + (stand + 0.05) * math.sin(t)), (0.12, 0.05, 0.05), [(math.cos(t), 0, -math.sin(t)), UP, (math.sin(t), 0, math.cos(t))], paint="black")
		# the panel low in its after side, its catches and its two hinges
		skin = lambda y_, t, e: (x - (run(y_) + e) * math.cos(t), y_, z + (run(y_) + e) * math.sin(t))
		low, high, port_, starboard = a["panel"]
		rows, turns = np.linspace(low, high, 7), np.linspace(port_, starboard, 11)
		grid = [skin(h, t, 0.012) for h in rows for t in turns]
		n = len(turns)
		mesh += S.facing(Mesh().add(grid, [(i * n + k, i * n + k + 1, (i + 1) * n + k + 1, (i + 1) * n + k) for i in range(len(rows) - 1) for k in range(n - 1)], "radome", True), lambda p: p - (x, p[1], z))
		border = [(low, t) for t in turns] + [(h, starboard) for h in rows[1:]] + [(high, t) for t in turns[::-1][1:]] + [(h, port_) for h in rows[::-1][1:-1]]
		m = len(border)
		mesh += S.facing(Mesh().add([skin(h, t, e) for e in (-0.005, 0.012) for h, t in border], [(k, (k + 1) % m, m + (k + 1) % m, m + k) for k in range(m)], "radome"), lambda p: p - np.array(skin((low + high) / 2, (port_ + starboard) / 2, 0.0)))
		# its starboard edge stands open a crack, dark
		mesh += sweep([skin(h, starboard + 0.004, 0.004) for h in rows], 0.007, 6, "dark")
		out = lambda t: np.array((-math.cos(t), 0, math.sin(t)))
		along_ = lambda t: np.array((math.sin(t), 0, math.cos(t)))
		for h, t in a["catches"]:
			# a cam on a pin, its handle lying along the panel
			p = np.array(skin(h, t, 0.0))
			mesh += lathe(p, out(t), [(-0.01, 0.03), (0.035, 0.03), (0.045, 0.02), (0.045, 0)], 10, "radome") + tube(p + out(t) * 0.035, p + out(t) * 0.035 - along_(t) * 0.12, 0.009, segments=6, paint="dark")
		for h, t in a["hinges"]:
			mesh += tube(skin(h - 0.07, t, 0.018), skin(h + 0.07, t, 0.018), 0.016, segments=8, paint="radome") + box((np.array(skin(h, t + 0.05, 0.0)) + np.array(skin(h, t + 0.05, 0.022))) / 2, (0.03, 0.07, 0.09), [out(t + 0.05), UP, along_(t + 0.05)], paint="dark")
	for x, z, y, radius, foot in d["low"]:
		mesh += lathe((x, foot, z), UP, [(-0.02, radius), (y - foot, radius), (y - foot + 0.18, radius * 0.93), (y - foot + 0.33, radius * 0.72), (y - foot + 0.42, radius * 0.38), (y - foot + 0.45, 0)], 32, "panel")
	for x, z, radius, foot, top in d["drum"]:
		mesh += _drum(x, z, radius, foot, top)
	for foot, top, radius, tip in d["whips"]:
		if foot[0] < -40:
			# the after ones are black and thick, on an insulator of two bells bolted to a low drum
			foot, way = np.array(foot, float), unit(np.subtract(top, foot))
			long_ = float(np.linalg.norm(np.subtract(top, foot)))
			mesh += lathe(foot, UP, [(-0.02, 0.11), (0.122, 0.11)], 20, "deck")
			mesh += lathe(foot, way, [(0.12, 0.0), (0.12, 0.132), (0.125, 0.138), (0.155, 0.14), (0.17, 0.128), (0.22, 0.1), (0.27, 0.09), (0.33, 0.092), (0.362, 0.128), (0.378, 0.136), (0.392, 0.125), (0.45, 0.098), (0.456, 0.088), (0.5, radius), (long_ * 0.5, (radius + tip) / 2), (long_, tip), (long_, 0)], 20, "black")
			for t in np.arange(8) * math.pi / 4:
				mesh += lathe(foot + way * 0.158 + np.array([math.cos(t), 0, math.sin(t)]) * 0.122, way, [(0, 0.012), (0.018, 0.012), (0.018, 0)], 6)
		else:
			mesh += foremost(foot, top, radius, tip) if foot[0] > 24.5 else skirted(foot, top, radius, tip, L["roofs"]["low"]["bracket"][3]) if abs(foot[2]) > 6 and foot[0] < -20 else whip(foot, top, radius, tip)
	return mesh


def _drum(x, z, radius, foot, top):
	# An aerial's cover: an upright drum with a round top
	arc = [(top - radius * (1 - math.sin(t)) * 0.9, radius * math.cos(t)) for t in np.linspace(0, math.pi / 2, 10)]
	arc[-1] = (top, 0)
	return lathe((x, 0, z), UP, [(foot - 0.02, radius)] + arc, 26, "panel")



def lug(face, outer, hole, thick=0.05, paint="grey"):
	# A lifting lug: a plate standing on edge with a hole through it
	mesh = Mesh()
	for h, way in ((thick / 2, 1), (-thick / 2, -1)):
		mesh += S.facing(face.sheet(outer, [hole], height=h, paint=paint), lambda p, w=way: face.normal * w)
	for loop, way in ((outer, 1), (hole, -1)):
		n, c = len(loop), face.at(*(sum(np.array(q) for q in loop) / len(loop)))
		mesh += S.facing(Mesh().add([face.at(*q, h) for h in (-thick / 2, thick / 2) for q in loop], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], paint), lambda p, w=way: (p - c) * w)
	return mesh


def rafts():
	# The liferafts in their white drums, each lashed down on a cradle inside the bulwark
	r, y0, half = L["rafts"], F["terrace"], Mesh()
	long_, radius = r["size"]
	for x in r["x"]:
		z, y = r["z"], r["axis"]
		profile = [(-long_ / 2, 0), (-long_ / 2 + 0.03, radius * 0.7), (-long_ / 2 + 0.12, radius * 0.94)]
		for k in range(4):
			a = -long_ / 2 + 0.16 + (long_ - 0.32) * k / 4
			b = -long_ / 2 + 0.16 + (long_ - 0.32) * (k + 1) / 4
			profile += [(a + 0.02, radius), (b - 0.05, radius), (b - 0.03, radius * 0.96), (b, radius * 0.96)]
		profile += [(long_ / 2 - 0.12, radius * 0.94), (long_ / 2 - 0.03, radius * 0.7), (long_ / 2, 0)]
		half += lathe((x, y, z), (1, 0, 0), profile, 20, "raft")
		for s in (-0.42, 0.42):
			half += between((x + s - 0.04, y - radius - 0.1, z - radius * 0.8), (x + s + 0.04, y - radius * 0.6, z + radius * 0.8))
			for e in (-0.7, 0.7):
				half += between((x + s - 0.04, y0 - 0.02, z + radius * e - 0.04), (x + s + 0.04, y - radius - 0.08, z + radius * e + 0.04))
			half += torus((x + s, y, z), (1, 0, 0), radius + 0.01, 0.012, "grey", segments=20, sides=5)
		for e in (-1, 1):
			half += tube((x - 0.46, y - radius - 0.06, z + radius * 0.72 * e), (x + 0.46, y - radius - 0.06, z + radius * 0.72 * e), 0.022, segments=6)
		# the lashings: cords from round the drum's middle down to the cradle's rails
		for e in (-1, 1):
			for a in np.linspace(-long_ / 2 + 0.16, long_ / 2 - 0.16, 9):
				half += tube((x + a, y - 0.02, z + e * (radius + 0.012)), (x + a * 0.72, y - radius - 0.06, z + e * radius * 0.74), 0.012, segments=5, paint="raft")
			for a in (-1, 1):
				for b in (0.3, 0.75):
					half += tube((x + a * (long_ / 2 - 0.05), y - 0.05, z + e * radius * b), (x + a * 0.46, y - radius - 0.06, z + e * radius * b), 0.012, segments=5, paint="raft")
	return half.both()


# --- the mast ---------------------------------------------------------------

def mast_fittings():
	m, w = L["mast"], L["faces"]["mast"]
	(y0, xf, zf, xa, za), (y1, tf, wf, ta, wa) = m["foot"], m["top"]
	front = Face(((xf + tf) / 2, (y0 + y1) / 2, 0), (1, (xf - tf) / (y1 - y0), 0))
	mesh, half = Mesh(), Mesh()
	at = lambda z, y: front.flat(put(front, y=y, z=z))
	y, z, wide, high = w["slot"]
	mesh += front.slab(ellipse(wide, high, 18, at(z, y)), 0.012, 0.0, "black") + front.ring(ellipse(wide + 0.03, high + 0.03, 18, at(z, y)), ellipse(wide, high, 18, at(z, y)), 0.03)
	y, z, wide = w["hole"]
	mesh += front.slab(ellipse(wide, wide, 18, at(z, y)), 0.006, 0.0, "black")
	y, z, wide = w["eyes"]
	for s in (1, -1):
		mesh += front.slab(ellipse(wide, wide, 14, at(s * z, y)), 0.006, 0.0, "black")
	# the joints down either side of it
	high, z, low, foot = w["joints"]
	for s in (1, -1):
		(u0, v0), (u1, v1) = at(s * z, high), at(s * foot, low)
		mesh += front.slab([(u0 - 0.006, v0), (u0 + 0.006, v0), (u1 + 0.006, v1), (u1 - 0.006, v1)], 0.005, 0.0, "dark")
	y, z, size = w["stud"]
	mesh += locker(front, across(front, z - size / 2, y - size / 2, z + size / 2, y + size / 2), 0.2)
	top, a, foot, b = w["box"]
	mesh += locker(front, across(front, a, foot, b, top), 0.3)
	y, z = w["lamp"]
	mesh += lamp(front, *at(z, y))
	side = Face((xf, y0, zf), np.cross((xa - xf, 0, za - zf), ((tf + ta) / 2 - xf, y1 - y0, (wf + wa) / 2 - zf)) * -1)
	if side.normal[2] < 0:
		side = Face((xf, y0, zf), -side.normal)
	x0, x1, a, b = w["flush"]
	half += side.slab(along(side, x0, a, x1, b, 0.05), 0.012, 0.0)
	x0, x1, a, b = w["case"]
	q = along(side, x0, a, x1, b)
	half += side.slab(q, 0.02, 0.0) + side.slab(inset(q, 0.055), 0.13, 0.0) + _studs(side, inset(q, 0.024), 0.09, 0.009, 0.024)
	x0, x1, a, b = w["hatch"]
	half += _hatch(side, along(side, x0, a, x1, b))
	back = Face(((xa + ta) / 2, (y0 + y1) / 2, 0), (-1, (ta - xa) / (y1 - y0), 0))
	q = across(back, *w["cover"])
	mesh += back.slab(q, 0.02, 0.01) + S.raised([back.at(*c) for c in inset(q, 0.03)], back.normal, 0.06, 0.02) + _studs(back, inset(q, 0.014), 0.08, 0.007, 0.024)
	mesh += _hatch(back, across(back, *w["frame"]))
	y, z = w["disc"]
	for z in (-z, z):
		mesh += back.slab(ellipse(0.05, 0.05, 16, back.flat(put(back, y=y, z=z))), 0.008, 0.0, "bronze") + back.slab(ellipse(0.02, 0.02, 10, back.flat(put(back, y=y, z=z))), 0.012, 0.0, "dark")
	# the eyes at its top that lines are made fast to
	y, places = w["brackets"]
	for z in places:
		u, v = back.flat(put(back, y=y, z=z))
		mesh += back.slab(rectangle(u - 0.035, v - 0.05, u + 0.035, v + 0.06), 0.012, 0.0)
		mesh += loft([[back.at(u + e, a, b) for a, b in ((v + 0.05, 0.0), (v + 0.05, 0.05), (v + 0.0, 0.11), (v - 0.035, 0.09), (v - 0.04, 0.0))] for e in (-0.01, 0.01)])
		mesh += torus(back.at(u, v - 0.045, 0.085), (0, 0, 1), 0.03, 0.007, "dark", segments=12, sides=6)
	# in the recess of the bridge house's after face under it: a long white cover
	# with round edges on a bolted flange, its cables under it
	wall, deep = S.aft_wall(), w["recess"]["depth"]
	z, a, b = w["cabinet"]
	q = across(wall, -z, a, z, b)
	mesh += wall.slab(inset(q, -0.03), -deep + 0.09, deep + 0.01, "panel")
	profile = [(0.0, -deep + 0.08), (0.0, -0.1)] + [(0.1 * (1 - math.cos(t)), -0.1 * (1 - math.sin(t))) for t in np.linspace(0, math.pi / 2, 6)[1:]]
	loops = [[wall.at(x, y, h) for x, y in rounded(inset(q, d), max(0.02, 0.09 - d * 0.6), 3)] for d, h in profile]
	n = len(loops[0])
	mesh.add([p for o in loops for p in o], [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(loops) - 1) for i in range(n)], "panel", True).add(loops[-1], [tuple(range(n))], "panel")
	for z in (-0.15, -0.1, -0.05, 0.08, 0.13, 0.18):
		u, v = wall.flat(put(wall, y=a, z=z))
		mesh += sweep([wall.at(u, v + 0.03, -deep * 0.55), wall.at(u, v - 0.1, -deep * 0.55), wall.at(u + 0.03, v - 0.17, -deep * 0.8), wall.at(u + 0.03, v - 0.18, -deep - 0.02)], 0.016, 6, "black")
	for z in (-0.95, 0.85):
		u, v = wall.flat(put(wall, y=a, z=z))
		mesh += sweep([wall.at(u - 0.07, v + 0.02, -deep * 0.6), wall.at(u - 0.06, v - 0.1, -deep * 0.6), wall.at(u + 0.05, v - 0.13, -deep * 0.6), wall.at(u + 0.08, v - 0.04, -deep * 0.6), wall.at(u + 0.06, v + 0.02, -deep * 0.6)], 0.012, 6, "black")
	# the drum on each shoulder: a hooded cup out of the side, a waist of lugs, a broad cap
	x, z, top, radius = w["sight"]
	low = put(side, x=x, y=top - 1.25)[2]
	for s in (1, -1):
		p = np.array([x, 0, s * z])
		mesh += lathe(p, UP, [(top - 0.85, 0), (top - 0.85, radius * 0.98), (top - 0.79, radius * 0.98), (top - 0.77, radius * 0.86), (top - 0.42, radius * 0.86), (top - 0.4, radius * 0.95), (top - 0.32, radius * 0.95), (top - 0.3, radius), (top - 0.05, radius), (top, radius * 0.88), (top, 0)], 26)
		for k in range(12):
			t = 2 * math.pi * k / 12
			mesh += box(p + (0.92 * radius * math.cos(t), top - 0.45, 0.92 * radius * math.sin(t)), (0.07, 0.11, 0.1), [(math.cos(t), 0, math.sin(t)), UP, (-math.sin(t), 0, math.cos(t))])
		mesh += box(p + (0.38, top - 0.55, 0.12 * s), (0.22, 0.24, 0.2))
		# the cup under it: a half cone that runs down into the mast's side, open and dark beneath, two webs in it
		rim, foot = [], []
		for t in np.linspace(-math.pi / 2, math.pi / 2, 13):
			a, b = x + radius * 1.02 * math.sin(t), z + radius * 1.02 * math.cos(t)
			rim.append((a, top - 0.84, s * b))
			foot.append((x + (a - x) * 0.92, top - 1.28, s * max(z + (b - z) * 0.5 - 0.1, low - 0.1)))
		inner = s * (low - 0.4)
		rim += [(x + radius * 1.02, top - 0.84, inner), (x - radius * 1.02, top - 0.84, inner)]
		foot += [(x + radius * 0.94, top - 1.28, inner), (x - radius * 0.94, top - 1.28, inner)]
		mesh += loft([rim, foot], ends=("grey", "dark"))
		for a in (-0.14, 0.14):
			mesh += between((x + a - 0.015, top - 1.3, min(inner, s * (z + 0.1))), (x + a + 0.015, top - 1.2, max(inner, s * (z + 0.1))))
	# a shelf and lamp on the front, under the bar aerial's gear
	mesh += loft([[(tf + e, y, k * 0.1) for e, k in ((-0.1, 1), (0.3, 1), (0.3, -1), (-0.1, -1))] for y in (y1 - 0.18, y1 - 0.12)]) + lathe((tf + 0.19, y1 - 0.12, 0), UP, [(0, 0.1), (0.14, 0.09), (0.15, 0.12), (0.2, 0.12), (0.21, 0.09), (0.32, 0.08)], 16) + lathe((tf + 0.19, y1 + 0.02, 0), UP, [(0.02, 0.085), (0.1, 0.085), (0.12, 0.06)], 16, "glass")
	x, (foot, reach) = m["axis"], m["cone"][0]
	wide, high = m["flange"]
	mesh += lathe((x, y1, 0), UP, [(0.0, wide - 0.1), (0.03, wide - 0.1)], 48, "dark") + lathe((x, y1, 0), UP, [(0.03, reach - 0.05), (0.03, wide), (0.055, wide), (0.055, reach - 0.05)], 48, smooth=False)
	for k in range(48):
		t = 2 * math.pi * (k + 0.5) / 48
		mesh += lathe((x + (wide - 0.045) * math.cos(t), y1 + 0.05, (wide - 0.045) * math.sin(t)), UP, [(0, 0.012), (0.018, 0.012), (0.022, 0.006)], 7)
	(ya, ra), (yb, rb) = m["cone"][:2]
	for k in range(6):
		t = math.pi * k / 3
		way, across_ = np.array([math.cos(t), 0, math.sin(t)]), np.array([-math.sin(t), 0, math.cos(t)])
		up = lambda y: ra + (rb - ra) * (y - ya) / (yb - ya) - 0.02
		mesh += loft([[np.array([x, 0, 0]) + way * r + UP * y + across_ * e for r, y in ((up(y1 + 0.05), y1 + 0.05), (wide - 0.07, y1 + 0.05), (wide - 0.09, y1 + 0.09), (up(y1 + high) + 0.03, y1 + high), (up(y1 + high), y1 + high))] for e in (-0.008, 0.008)])
	return mesh + half.both() + yards() + masthead()


def masthead():
	# Three aerials one over the other round the mast's pole, eight-sided: in the lowest eight plain covers
	# side by side, in the upper two plain covers on the quarters and perforated plates between them
	m, mesh = L["mast"], Mesh()
	x, inner = m["axis"], math.cos(math.pi / 8)
	for low, high, radius, wide, drilled in m["drums"]:
		reach = radius * inner
		core, side = reach - 0.045, 2 * (reach - 0.045) * math.tan(math.pi / 8)
		mesh += lathe((x, 0, 0), UP, [(low + 0.03, 0.2), (low + 0.01, core / inner - 0.03), (low + 0.03, core / inner), (high - 0.03, core / inner), (high - 0.01, core / inner - 0.03), (high - 0.03, 0.2)], 8, smooth=False)
		for k in range(8):
			t = math.pi / 4 * k
			way = np.array([math.cos(t), 0, math.sin(t)])
			f = Face(np.array([x, 0, 0]) + way * core, way)
			if k % 2 or not drilled:
				# a cover: a flat box with its edges turned
				q = rectangle(-wide / 2, low, wide / 2, high)
				mesh += loft([[f.at(u, v, h) for u, v in e] for e, h in ((q, -0.02), (q, 0.03), (inset(q, 0.015), 0.045))])
				continue
			# a drilled plate: its lattice over the dark behind it, held by a strip down each side
			q = rectangle(-drilled / 2, low + 0.03, drilled / 2, high - 0.03)
			mesh += f.slab(q, 0.004, 0.0, "pot") + _lattice(f, q, 0.043, 0.013, 0.008)
			edge = min((side - 0.01) / 2, drilled / 2 + 0.06)
			for s in (1, -1):
				mesh += f.slab(rectangle(min(s * drilled / 2, s * edge), low + 0.03, max(s * drilled / 2, s * edge), high - 0.03), 0.014, 0.0)
				mesh += _studs(f, [(s * (drilled / 2 + edge) / 2, low + 0.06), (s * (drilled / 2 + edge) / 2, high - 0.06)], 0.11, 0.008, 0.02, closed=False)
	# a drilled box on the pole's fore and after faces, over the lowest
	low, high, wide, reach = m["box"]
	for s in (1, -1):
		f = Face((x + s * (reach - 0.12), 0, 0), (s, 0, 0))
		q = rectangle(-wide / 2, low, wide / 2, high)
		mesh += f.slab(q, 0.12, 0.06) + f.slab(inset(q, 0.03), 0.123, -0.11, "pot") + _lattice(f, inset(q, 0.03), 0.043, 0.013, 0.127)
	# under the disc: two lifting eyes on the collar, the leads down the post
	top, post = m["collar"][-1][0], m["post"]
	for s in (1, -1):
		mesh += lug(Face((x, top + 0.05, s * (post + 0.045)), (1, 0, 0)), ellipse(0.055, 0.055, 14), ellipse(0.027, 0.027, 14), 0.025)
	for k in range(5):
		t = 0.5 + 1.1 * k
		way = np.array([math.cos(t), 0, math.sin(t)])
		p = np.array([x, 0, 0])
		mesh += sweep([p + way * 0.17 + UP * (m["disc"][0] + 0.02), p + way * 0.2 + UP * (m["disc"][0] - 0.1), p + way * (0.26 if k % 2 else 0.18) + UP * (m["disc"][0] - 0.22), p + way * (post + 0.01) + UP * (top + 0.06)], 0.012, 6, "black")
	# abaft it on an arm: a bar across, the gaff her ensign flies from at sea and its stays, the lightning rod
	rx, foot, high = m["rod"]
	gx, gy = m["gaff"]
	bx, by, reach = m["bar"]
	mesh += box((bx, by, 0), (0.07, 0.07, 2 * reach), paint="pot") + tube((x - post + 0.02, by - 0.02, 0), (bx, by - 0.01, 0), 0.045, segments=8)
	head = np.array([bx + (gx - bx) * 0.24, by + (gy - by) * 0.24, 0])
	for s in (1, -1):
		mesh += tube(head, (bx, by + 0.03, s * (reach - 0.05)), 0.02, segments=6)
		# a block for the halyard at each end
		mesh += tube((bx, by - 0.03, s * (reach - 0.04)), (bx, by - 0.1, s * (reach - 0.04)), 0.01, segments=6, paint="black") + lathe((bx, by - 0.13, s * (reach - 0.04) - 0.02), (0, 0, 1), [(0, 0), (0, 0.035), (0.04, 0.035), (0.04, 0)], 10, "black")
	mesh += tube((bx, by - 0.07, 0), (gx, gy, 0), 0.04, 0.026, 10) + camera_ball((gx, gy, 0), 0.04)
	return mesh + tube((rx, foot, 0), (rx, foot + 0.12, 0), 0.05, segments=10) + tube((rx, foot + 0.1, 0), (rx, high, 0), 0.028, 0.01, 8) + tube((rx, foot + 0.03, 0), (bx + 0.02, by + 0.12, 0), 0.03, segments=6)


def _lattice(face, corners, pitch, wide, proud):
	# The metal left between a drilled plate's holes: strips both ways aslant, cut to the plate
	(u0, v0), (u1, v1) = np.min(corners, axis=0), np.max(corners, axis=0)
	mesh, step, half = Mesh(), pitch * math.sqrt(2), wide / math.sqrt(2)
	for way in (1, -1):
		low = v0 - (u1 - u0) - step
		for k in range(int((v1 - low) / step) + 2):
			c = low + k * step
			# the strip v = c + w either side, w = (u - u0) or (u1 - u), as a polygon clipped to the plate
			line = lambda u, e: c + (u - u0 if way > 0 else u1 - u) + e
			q = _clip([(u0, line(u0, -half)), (u1, line(u1, -half)), (u1, line(u1, half)), (u0, line(u0, half))], v0, v1)
			if len(q) > 2 and abs(area(q)) > 1e-6:
				q = q if area(q) > 0 else q[::-1]
				mesh.add([face.at(u, v, proud + (0.0015 if way > 0 else 0)) for u, v in q], [tuple(range(len(q)))], "rail")
	return mesh


def _clip(q, low, high):
	# A polygon kept between two heights
	for edge, way in ((low, 1), (high, -1)):
		out = []
		for a, b in zip(q, q[1:] + q[:1]):
			ina, inb = (a[1] - edge) * way >= 0, (b[1] - edge) * way >= 0
			if ina:
				out.append(a)
			if ina != inb:
				t = (edge - a[1]) / (b[1] - a[1])
				out.append((a[0] + (b[0] - a[0]) * t, edge))
		q = out
	return q


def yards():
	# What stands on the two yards, the lamp shelves at their tips, and the halyards under them
	mesh, q, yard = Mesh(), L["yards"], L["mast"]["yard"]
	(rx, r0, r1, rz, rw), (tx, t0, t1, tz, tw) = yard["root"], yard["tip"]
	share = lambda z: (z - rz) / (tz - rz)
	level = lambda z: r1 + (t1 - r1) * share(z)
	under = lambda z: r0 + (t0 - r0) * share(z)
	out = unit((tx - rx, 0, tz - rz))
	ahead = np.array([out[2], 0, -out[0]])
	axes = [out, UP, ahead]
	on = lambda z, up=0.0, side_=0.0: np.array([rx + (tx - rx) * share(z), level(z) + up, z]) + ahead * side_

	def lamp_(p, r=0.045):
		# a small lamp: its holder and clear dome, p the dome's top
		return lathe(p - UP * 0.15, UP, [(0, 0), (0, 0.022), (0.015, r), (0.08, r + 0.002), (0.08, r - 0.01)], 14) + lathe(p - UP * 0.07, UP, [(0, r - 0.01), (0.035, r - 0.011), (0.058, r - 0.022), (0.07, 0)], 14, "lights")

	for name in ("starboard", "port"):
		w, half = q[name], Mesh()
		if "array" in w:
			# a post with four rods round it and four more hanging, on arms from a hub before the tip
			x, z, y, top, reach = w["array"]
			hub = np.array([x, y, z])
			half += lathe(hub, UP, [(-0.13, 0), (-0.13, 0.045), (-0.1, 0.06), (0.03, 0.06), (0.05, 0.05), (0.13, 0.05), (0.14, 0.038), (top - y, 0.034), (top - y, 0)], 16)
			half += tube(on(tz - 0.05, -0.05), hub - UP * 0.08, 0.05, segments=10) + tube(on(tz - 0.12, -0.09), hub - UP * 0.1, 0.03, segments=8)
			for way in ((0, 0, 1), (1, 0, 0), (0, 0, -1), (-1, 0, 0)):
				p = hub + np.array(way) * 0.205
				for h, s in ((0.0, 1), (-0.075, -1)):
					a, b = p + UP * h, p + UP * (h + s * (reach - y))
					half += tube(hub + UP * h, p + np.array(way) * 0.02 + UP * h, 0.022, 0.018, 8)
					half += tube(a - UP * s * 0.01, a + UP * s * 0.13, 0.016, 0.012, 8, "black") + tube(a + UP * s * 0.13, b, 0.01, 0.007, 6)
		if "pole" in w:
			# a tall stick aerial on a tilting mount: its motor's drum inboard, a gearbox outboard, the leads
			x, z, y, top = w["pole"]
			p = np.array([x, y, z])
			half += lathe(p, UP, [(-0.02, 0.03), (0.0, 0.052), (0.07, 0.052), (0.075, 0.046), (top - y - 0.01, 0.042), (top - y, 0.03), (top - y, 0)], 18) + lathe(p - UP * 0.2, UP, [(0, 0.075), (0.05, 0.075), (0.08, 0.045), (0.2, 0.045)], 16, "dark")
			dx, dy, dz = w["drum"]
			d = np.array([dx, dy, dz])
			half += lathe(d + out * 0.1, -out, [(0, 0), (0, 0.055), (0.19, 0.055), (0.2, 0.045), (0.2, 0)], 18) + lathe(d + out * 0.24, -out, [(0, 0), (0, 0.045), (0.14, 0.045)], 14, "dark")
			half += box(p + out * 0.085 - UP * 0.03 - ahead * 0.02, (0.08, 0.13, 0.1), axes) + box(p + out * 0.085 - UP * 0.16 - ahead * 0.02, (0.09, 0.12, 0.09), axes)
			half += box((d + p) / 2 * (1, 0, 1) + UP * (level(z) + 0.02), (0.46, 0.04, 0.16), axes) + box(d * (1, 0, 1) + UP * (level(dz) + dy - 0.05) / 2, (0.05, dy - 0.05 - level(dz), 0.08), axes)
			for k, r in enumerate((0.016, 0.013, 0.015, 0.012, 0.012)):
				s_, j = 0.03 * (k - 2), 0.022 * k
				half += sweep([on(3.0, 0.1 + j, s_), on(3.1, 0.22 + j * 0.8, s_), on(3.2, 0.24 + j * 0.7, s_), on(3.3, 0.21 + j * 0.6, s_ * 0.8), on(3.38 + j * 0.2, 0.15 + j * 0.4, s_ * 0.7), on(3.44 + j * 0.3, 0.07 + j * 0.2, s_ * 0.6), on(3.42 + j * 0.2, 0.03, s_ * 0.6), on(3.34, 0.012, s_ * 0.6), on(3.24, 0.004, s_ * 0.6)], r, 6, "black")
			for k, (z0, z1) in enumerate(((3.12, 3.24), (3.16, 3.34))):
				half += sweep([on(z0, 0.2, 0.04 - 0.07 * k), on(z0 + 0.03, 0.12, 0.05 - 0.08 * k), on((z0 + z1) / 2 + 0.03, 0.06, 0.05 - 0.08 * k), on(z1, 0.0, 0.04 - 0.07 * k)], 0.008, 6, "black")
			for k in range(3):
				s_ = 0.05 * (k - 1)
				half += sweep([on(2.72, 0.05 + 0.03 * k, s_), on(2.88, 0.04 + 0.04 * k, s_), on(3.04, 0.05 + 0.04 * k, s_), on(3.16, 0.015, s_), on(3.2, 0.0, s_)], 0.018, 6, "black")
			# two more from the stick itself, over the gearbox
			for up, far in ((0.17, 0.2), (0.08, 0.13)):
				half += sweep([p + UP * up + out * 0.03, p + UP * up + out * far * 0.7, p + UP * (up - 0.03) + out * far * 0.9, p + UP * (up - 0.14) + out * (far + 0.02)], 0.013, 6, "black")
			half += sweep([on(3.5, 0.02, -0.09), on(2.9, 0.03, -0.12), on(2.72, 0.04, -0.13), on(2.64, 0.13, -0.12), on(2.6, 0.17, -0.1), on(2.57, 0.1, -0.05), on(2.55, 0.0, -0.05)], 0.022, 8)
			for low, e in ((0.09, 0.0), (0.2, 0.022)):
				back = -(tw + (rw - tw) * (1 - share(2.5))) / 2 - 0.02
				half += sweep([on(2.64 + e, 0.12, -0.1), on(2.64 + e, 0.0, back), on(2.6 + e, -low * 0.8, back), on(2.52, -low, back), on(2.44 - e, -low * 0.8, back), on(2.4 - e, 0.0, back), on(2.42 - e, 0.07, back + 0.06)], 0.009, 6, "pot")
		# the wind's vane and speed, heading into the wind as it blows at sea, from ahead
		x, z, y = w["vane"]
		foot = level(z)
		half += tube((x, foot - 0.03, z), (x, y - 0.3, z), 0.034, 0.03, 10) + lathe((x, y - 0.32, z), UP, [(0, 0.03), (0.01, 0.055), (0.045, 0.055), (0.07, 0.014)], 12, "black") + tube((x, y - 0.26, z), (x, y - 0.12, z), 0.013, segments=8) + lathe((x, y - 0.125, z), UP, [(0, 0), (0, 0.024), (0.13, 0.024), (0.14, 0)], 12)
		half += tube((x - 0.3, y, z), (x + 0.07, y, z), 0.007, 0.014, 8) + lathe((x + 0.05, y, z), (1, 0, 0), [(0, 0.014), (0.02, 0.022), (0.08, 0.02), (0.11, 0.0)], 10, "black")
		half += loft([[(x + a, y + b, z + e) for a, b in ((-0.22, 0.02), (-0.255, 0.13), (-0.375, 0.135), (-0.375, -0.135), (-0.255, -0.13), (-0.22, -0.02))] for e in (-0.004, 0.004)], "panel")
		for k in range(4):
			t = math.pi / 2 * k + 0.5
			c, s = math.cos(t), math.sin(t)
			half += loft([[(x + 0.125 + a, y + r * s + b * c, z + r * c - b * s) for a, b in ((e * 0.7 * wide + thick, e * wide) for e, thick in ((1, -0.0025), (1, 0.0025), (-1, 0.0025), (-1, -0.0025)))] for r, wide in ((0.012, 0.014), (0.078, 0.024))], "black")
		# the sun shield of a thermometer: five plates over a base
		x, z, y = w["coil"]
		foot = level(z)
		half += lathe((x, foot - 0.02, z), UP, [(0, 0.055), (y - 0.31 - foot, 0.05), (y - 0.31 - foot, 0.1), (y - 0.295 - foot, 0.1), (y - 0.295 - foot, 0)], 18) + lathe((x, y - 0.32, z), UP, [(0, 0.068), (0.31, 0.068)], 16, "shade")
		for k in range(6):
			half += lathe((x, y - 0.289 + 0.054 * k, z), UP, [(0, 0.06), (-0.006, 0.1), (0.004, 0.1), (0.02, 0.06), (0.02, 0)] if k == 5 else [(0, 0.06), (-0.006, 0.1), (0.004, 0.1), (0.02, 0.06)], 20)
		# three lamps on a stem out of one box
		x, z, y = w["lamps"]
		p, foot = np.array([x, y, z]), level(z)
		half += lathe((x, foot - 0.02, z), UP, [(0, 0.05), (0.17, 0.045), (0.175, 0.06), (0.19, 0.06), (0.19, 0)], 14) + tube((x, foot + 0.16, z), (x, y - 0.55, z), 0.02, segments=8) + box((x, y - 0.48, z), (0.13, 0.15, 0.13), axes) + tube((x, y - 0.41, z), (x, y - 0.14, z), 0.012, segments=8)
		half += lamp_(p)
		for s in (1, -1):
			r = p + out * s * 0.195
			half += sweep([p + out * s * 0.05 - UP * 0.5, p + out * s * 0.15 - UP * 0.5, p + out * s * 0.185 - UP * 0.48, r - UP * 0.44, r - UP * 0.37], 0.012, 8) + lamp_(r - UP * 0.24)
		# inboard of them a lone lamp on a stand, a loop of spare cable, the hand grips
		z, y = q["signal"]
		p = on(z)
		half += lathe(p - UP * 0.02, UP, [(0, 0.06), (0.14, 0.042), (0.14, 0.036)], 14) + lathe(p + UP * 0.12, UP, [(0, 0.034), (y - p[1] - 0.14, 0.034)], 14, "lights") + lathe((p[0], y - 0.03, z), UP, [(0, 0.034), (0, 0.042), (0.025, 0.042), (0.03, 0.03), (0.03, 0)], 14)
		z, y = q["loop"]
		p = on(z) * (1, 0, 1) + UP * y
		half += sweep([p + out * 0.2 - UP * (y - level(z) - 0.012)] + [p + (out * math.cos(t) + UP * math.sin(t)) * (0.085 + 0.004 * t) + ahead * 0.012 * t for t in np.linspace(-0.5 * math.pi, 3.3 * math.pi, 26)] + [on(z - 0.18, 0.012)], 0.011, 6, "pot")
		for z in q["grips"]:
			half += sweep([on(z, -0.01, 0) + out * 0.06, on(z, 0.05, 0) + out * 0.06, on(z, 0.05, 0) - out * 0.06, on(z, -0.01, 0) - out * 0.06], 0.01, 6)
		# the lamp on its shelf, hung below the yard's tip
		x, y, z = q["shelf"]
		p = np.array([x, y, z])
		half += box(p, (0.24, 0.025, 0.28), axes) + box(p - UP * 0.035 - out * 0.06, (0.31, 0.05, 0.22), axes)
		half += lathe(p, UP, [(0.01, 0.075), (0.035, 0.07), (0.09, 0.045), (0.1, 0.045), (0.1, 0.036)], 16) + lathe(p + UP * 0.1, UP, [(0, 0.036), (0.07, 0.034), (0.1, 0.02), (0.105, 0)], 16, "lights")
		foot = lambda e, k, y: np.array([*(on(tz) + out * e + ahead * k)[:1], y, (on(tz) + out * e + ahead * k)[2]])
		half += loft([[foot(e, k, h) for e, k in corner] for h, corner in ((under(tz) + 0.02, ((-0.17, 0.115), (-0.002, 0.115), (-0.002, -0.115), (-0.17, -0.115))), (y - 0.02, ((-0.1, 0.1), (0.03, 0.1), (0.03, -0.1), (-0.1, -0.1))))])
		half += sweep([on(tz - 0.05, -0.2, 0.0), on(tz - 0.12, -0.25, 0.0), on(tz - 0.2, -0.36, 0.0), on(tz - 0.17, -0.39, 0.0), on(tz - 0.08, -0.36, 0.0)], 0.009, 6, "pot")
		# a lead along its underside
		a, b = q["lead"][name]
		half += sweep([(on(z) * (1, 0, 1) + UP * (under(z) - h)) for z, h in ((a, -0.02), (a + 0.02, 0.05), (a + 0.1, 0.07), ((a + b) / 2, 0.075), (b - 0.1, 0.07), (b - 0.02, 0.05), (b, -0.02))], 0.011, 6, "pot")
		mesh += half if name == "starboard" else half.mirrored()
	# the halyards, each rove double: from blocks under each yard down to the bars on the roof
	half, bar, ends = Mesh(), L["roofs"]["waist"]["bar"], L["roofs"]["waist"]["halyards"]
	for i, p in enumerate(q["blocks"]):
		p = np.array(p, float)
		foot = np.array([bar[0], F["terrace"] + bar[2][-1] + 0.03, ends[i]])
		half += tube((p[0], under(p[2]) + 0.03, p[2]), p + UP * 0.03, 0.009, segments=6) + lathe(p - out * 0.02, out, [(0, 0), (0, 0.03), (0.04, 0.03), (0.04, 0)], 12, "dark") + lathe(p - UP * 0.055, UP, [(0, 0), (0.01, 0.014), (0.03, 0.014)], 8, "dark")
		half += sweep([p + UP * 0.05, p + UP * 0.02 - out * 0.06, p + UP * 0.05 - out * 0.12, p * (1, 0, 1) - out * 0.13 + UP * (under(p[2] - 0.13) - 0.02)], 0.006, 5, "rail")
		for s in (1, -1):
			half += tube(p - UP * 0.01 + ahead * s * 0.028, foot + (0, 0, s * 0.03), 0.007, segments=4, paint="rail", smooth=False)
	return mesh + half.both()


# --- decks ------------------------------------------------------------------

def cells():
	# The coamings, the cells' mouths, and the hinges and posts between the lids
	c, mesh = L["cells"], Mesh()
	for group in ("forward", "after"):
		g = c[group]
		fore, aft, half, rim = g["coaming"]
		bf, ba, bh = g["block"]
		deck = (8.3 if group == "forward" else L["decks"]["waist"]) - 0.05
		# the sloping plinth, then the block that holds the lids
		f = lambda a, b, z, y: [(a, y, z), (a, y, -z), (b, y, -z), (b, y, z)]
		flat = lambda y: Face((0, y, 0), UP, (1, 0, 0))
		plan = lambda a, b, z0, z1: rectangle(*flat(0).flat((a, 0, z0)), *flat(0).flat((b, 0, z1)))
		if "step" in g:
			# (the after one low, in two steps)
			near, wide, low = g["step"]
			mesh += loft([f(fore, aft, half, deck), f(fore - 0.01, aft + 0.01, half - 0.01, low)], "coaming", caps=(False, False))
			mesh += flat(low).sheet(plan(fore - 0.01, aft + 0.01, 0.01 - half, half - 0.01), [plan(near - 0.02, aft + 0.04, 0.02 - wide, wide - 0.02)], "deck")
			mesh += loft([f(near, aft + 0.02, wide, low - 0.02), f(near - 0.01, aft + 0.03, wide - 0.01, low + 0.04), f(bf + 0.03, ba - 0.03, bh + 0.03, rim)], "coaming", caps=(False, False))
		else:
			mesh += loft([f(fore, aft, half, deck), f(fore - 0.05, aft + 0.05, half - 0.05, rim - 0.1), f(bf + 0.12, ba - 0.12, bh + 0.12, rim)], "coaming", caps=(False, False))
		edge = 0.03 if "step" in g else 0.12
		mesh += flat(rim).sheet(plan(bf + edge, ba - edge, -bh - edge, bh + edge), [plan(bf - 0.02, ba + 0.02, 0.02 - bh, bh - 0.02)], "coaming")
		top, ms = g["top"] - c["proud"], g["modules"]
		mesh += loft([f(bf, ba, bh, rim - 0.05), f(bf, ba, bh, top)], "coaming", caps=(False, False))
		# its top: a gutter with the deck's grit down the middle and between the modules, a well under each lid
		face, wide = flat(top), 4.2
		half_, gutter = (ms[0] - ms[1]) / 2, c["gutter"]
		mesh += face.sheet(plan(bf, ba, -bh, bh), [plan(ms[0] + half_ - gutter, ms[-1] - half_ + gutter, -wide, wide)], "coaming")
		for k, m in enumerate(ms):
			a, b = m + half_ - gutter, m - half_ + gutter
			for q in (1, -1):
				wells = [plan(m + s * (c["hinge"] - c["gap"] - c["lid"][0] / 2) - 0.4, m + s * (c["hinge"] - c["gap"] - c["lid"][0] / 2) + 0.4, q * z - 0.4, q * z + 0.4) for s in (1, -1) for z in c["across"]]
				mesh += face.sheet(plan(a, b, q * 0.13, q * wide), wells, "coaming")
				for w in wells:
					mesh += face.recess(w, c["well"], "coaming", "grey")
			mesh += face.sheet(plan(a, b, -0.13, 0.13), (), "deck")
			if k:
				mesh += face.sheet(plan(ms[k - 1] - half_ + gutter, a, -wide, wide), (), "deck")
		one, posts = hinge(), [c["across"][0] - 0.5 + k for k in range(5)]
		for _, _, p, bearing in lids(group):
			mesh += one.moved(turn(UP, bearing), p)
		# the posts at the lids' corners: the outer ones drilled, those on the hinges' lines bolted down
		for m in ms:
			for s in (-1, 0, 1):
				for k, z in enumerate(posts):
					for q in (1, -1):
						kind = "drilled" if k in (0, 4) else "bolted" if s else "plain"
						mesh += post((m + s * c["posts"], top, q * z), kind, q * (1 if k == 4 else -1))
	return mesh


def post(foot, kind, out):
	# A post at the corners of the lids; `out`: the side of the ship its slot looks to
	x, y, z = foot
	r, high = 0.0425, L["cells"]["post"]
	# drilled: its corners cut; plain: nearly square; bolted: six-sided and broader
	e = 0.02 if kind == "drilled" else 0.008
	section = [(-r, -r + e), (-r + e, -r), (r - e, -r), (r, -r + e), (r, r - e), (r - e, r), (-r + e, r), (-r, r - e)]
	if kind == "bolted":
		section = [(0.054 * math.sin(t), 0.054 * math.cos(t)) for t in np.arange(6) * math.pi / 3]
	mesh = prism([(x + a, z + b) for a, b in section], y - 0.01, y + high, paint="coaming")
	if kind == "bolted":
		mesh += lathe((x, y + high, z), UP, [(-0.005, 0.024), (0.004, 0.024), (0.004, 0.016), (0.014, 0.015), (0.022, 0.01), (0.025, 0.0)], 10, "coaming")
	elif kind == "drilled":
		mesh += tube((x, y + high - 0.01, z), (x, y + high + 0.002, z), 0.018, segments=8, paint="dark")
		mesh += between((x - 0.016, y + 0.045, z + out * (r - 0.01)), (x + 0.016, y + 0.085, z + out * (r + 0.002)), "dark")
	return mesh


def hinge():
	# What a lid turns on, fixed to the block: a cylinder in a housing with a collar near each end, bolted along its foot.
	# About the axis, as lid() is: the lid reaches aft of it
	c = L["cells"]
	(r, half), foot = c["cylinder"], -c["proud"] - 0.005
	arch = lambda x, y, r, z: [(x - r, foot, z)] + [(x - r * math.cos(t), y + r * math.sin(t), z) for t in np.linspace(0, math.pi, 9)] + [(x + r, foot, z)]
	mesh = loft([arch(0, 0, r, -half), arch(0, 0, r, half)], "coaming", True)
	for s in (1, -1):
		mesh += loft([arch(-0.018, 0, 0.074, s * (half - 0.107)), arch(-0.02, 0.003, 0.083, s * (half - 0.095)), arch(-0.02, 0.003, 0.083, s * (half - 0.008)), arch(-0.018, 0, 0.074, s * (half + 0.004))], "coaming", True)
		mesh += tube((0, 0, s * half), (0, 0, s * (half + 0.024)), 0.05, segments=10, paint="coaming")
	mesh += between((r - 0.01, foot, 0.004 - half), (r + 0.036, -c["proud"] + 0.01, half - 0.004), "coaming")
	for z in (-0.19, -0.095, 0, 0.095, 0.19):
		mesh += tube((r + 0.021, -c["proud"], z), (r + 0.021, -c["proud"] + 0.02, z), 0.009, segments=6, paint="coaming", smooth=False)
	return mesh


def lid():
	# One cell's lid, shut, about its hinge at the origin, level with its top: it reaches aft (-x) and swings up
	c = L["cells"]
	long_, wide, thick = c["lid"]
	near, (r, half) = -c["gap"], c["cylinder"]
	plan = lambda y, d: [(x, y, z) for x, z in rectangle(near - d, wide / 2 - d, near - long_ + d, d - wide / 2, 0.09 - d, 3)]
	mesh = loft([plan(-thick, 0.0), plan(-0.012, 0.0), plan(0.0, 0.012)], "coaming", ends=("lid", "deck"))
	# its inside: a plug over the cell, ribbed
	middle = near - long_ / 2
	mesh += between((middle - 0.36, -thick - 0.05, -0.36), (middle + 0.36, -thick + 0.005, 0.36), "lid")
	for x in (-0.24, 0, 0.24):
		mesh += between((middle + x - 0.02, -thick - 0.08, -0.34), (middle + x + 0.02, -thick - 0.045, 0.34), "lid")
	# an arm at each end of the cylinder: its boss, and a finger lying out over the lid
	for s in (1, -1):
		a, b = half + 0.018, half + 0.103
		mesh += tube((0, 0, s * a), (0, 0, s * b), 0.062, segments=14, paint="coaming")
		cut = lambda x, y0, y1, a, b: [(x, y0, s * a), (x, y1, s * a), (x, y1, s * b), (x, y0, s * b)]
		mesh += loft([cut(0.0, -0.05, 0.058, a + 0.004, b - 0.004), cut(-0.08, -0.05, 0.058, a + 0.004, b - 0.004), cut(-0.17, -0.004, 0.054, a + 0.004, b - 0.004), cut(-0.185, -0.004, 0.05, a - 0.016, b + 0.004), cut(-0.295, -0.004, 0.028, a - 0.016, b + 0.004)], "coaming")
		for y in (0.018, -0.022):
			mesh += tube((-0.07, y, s * (b - 0.005)), (-0.07, y, s * (b + 0.012)), 0.013, segments=6, paint="coaming", smooth=False)
	return mesh


def lids(only=None):
	# Where every lid lies: (group, number, hinge's position, the hinge's bearing from the lid)
	c, out = L["cells"], []
	for group in (only,) if only else ("forward", "after"):
		g, number = c[group], 0
		for m in g["modules"]:
			for s in (1, -1):
				for z in [-q for q in c["across"][::-1]] + list(c["across"]):
					number += 1
					out.append((group, number, np.array([m + s * c["hinge"], g["top"], z]), 0 if s > 0 else 180))
	return out


def lids_shut():
	# Every lid laid in place, for a model seen without the engine
	one, mesh = lid(), Mesh()
	for _, _, hinge, bearing in lids():
		mesh += one.moved(turn(UP, bearing), hinge)
	return mesh


def deck_locker(x, z, turn):
	# The box ahead of the bridge, clear of the deck on a dark plinth: upright to a
	# crease, then drawing in; its outboard end stands further aft
	s, t = math.copysign(1, z), math.radians(turn)
	ahead, out = np.array([math.cos(t), 0, s * math.sin(t)]), np.array([-math.sin(t), 0, s * math.cos(t)])
	low, crease, top = L["foredeck"]["locker"]
	at = lambda u, v, y: np.array([x, y, z]) + ahead * u + out * v
	level = lambda y, u0, u1, v1, v0=-0.625: [at(u, v, y) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
	mesh = loft([level(low, -0.33, 0.33, 0.57), level(crease, -0.33, 0.33, 0.57), level(top, -0.25, 0.29, 0.51)])
	mesh += loft([level(y, -0.26, 0.26, 0.5, -0.555) for y in (S.foredeck(x, z) - 0.05, low + 0.01)], "dark")
	# its catches in the crease, a hole in its front
	front = Face(at(0.33, 0, crease), ahead, UP)
	side_ = lambda v: float(front.flat(at(0.33, v, crease))[0])
	for v in (0.31, -0.295):
		mesh += _slab(front, side_(v), -0.012, 0.15, 0.012, 0.003, "dark")
		for w in (-0.066, 0.066):
			mesh += _slab(front, side_(v + w), -0.012, 0.012, 0.035, 0.007, "dark")
	return mesh + front.slab(ellipse(0.02, 0.02, 14, (side_(0.06), -0.15)), 0.003, 0.004, "dark")


def ventilator(x, z):
	# A round trunk up to a bolted flange, a square head on it open under its lid
	foot = S.foredeck(x, z)
	mesh = lathe((x, foot, z), UP, [(-0.02, 0.17), (0.03, 0.17), (0.036, 0.115), (9.09 - foot, 0.115), (9.095 - foot, 0.165), (9.15 - foot, 0.165), (9.155 - foot, 0.15), (9.2 - foot, 0.15)], 24)
	for k in range(10):
		t = 2 * math.pi * k / 10
		p = np.array([x + 0.148 * math.cos(t), 9.08, z + 0.148 * math.sin(t)])
		mesh += tube(p, p + UP * 0.085, 0.009, segments=6, paint="dark")
	level = lambda y, a, b: [(x + a, y, z + b), (x + a, y, z - b), (x - a, y, z - b), (x - a, y, z + b)]
	mesh += loft([level(9.19, 0.14, 0.14), level(9.27, 0.2, 0.225), level(9.35, 0.2, 0.225)])
	mesh += loft([level(9.34, 0.17, 0.195), level(9.4, 0.17, 0.195)], "dark")
	return mesh + loft([level(9.39, 0.2, 0.225), level(9.52, 0.2, 0.225), level(9.55, 0.18, 0.205)])


def jackstaff(q):
	# A pole tapering out of its shoe, a collar with the halyards' cleats, a ring that
	# leads them, a truck across its head; two stays from lugs abaft its sleeve
	(x, top), (reach, wide, meet) = q["staff"], q["stays"]
	foot = S.foredeck(x, 0)
	pole, last = lambda h: 0.0545 - 0.0027 * h, top - foot
	profile = [(-0.05, 0.066), (0.075, 0.066), (0.08, 0.058), (0.17, 0.058), (0.173, pole(0.173))]
	for low, high, r in ((0.8, 0.895, 0.061), (meet - 0.095, meet + 0.11, 0.0565), (3.04, 3.135, 0.053), (last - 0.16, last - 0.06, 0.044)):
		profile += [(low, pole(low)), (low + 0.003, r), (high, r), (high + 0.003, pole(high))]
	mesh = lathe((x, foot, 0), UP, profile + [(last - 0.04, 0.03), (last, 0.012)], 20)
	at = lambda dx, h, z=0.0: np.array([x + dx, foot + h, z])
	mesh += lathe(at(0, 0.848), (1, 0, 0), [(-0.09, 0.02), (-0.083, 0.038), (-0.06, 0.043), (0.06, 0.043), (0.083, 0.038), (0.09, 0.02)], 14)
	mesh += between(at(-0.088, 3.05, -0.012), at(-0.04, 3.125, 0.012)) + tube(at(0, last - 0.11, -0.085), at(0, last - 0.11, 0.085), 0.012, segments=8)
	half = sweep([at(-0.005, last - 0.115, 0.08), at(-0.075, 3.08, 0.02), at(-0.08, 0.86, 0.02)], 0.004, 5, "rail")
	low, high = np.array([reach, S.foredeck(reach, wide), wide]), at(-0.126, meet, 0.05)
	way = unit(high - low)
	half += tube(low - way * 0.04, high, 0.035) + tube(high, high + way * 0.025, 0.035, 0.018)
	half += tube(low - way * 0.04, low + way * 0.17, 0.041) + tube(high - way * 0.17, high - way * 0.03, 0.041)
	half += between(at(-0.15, meet - 0.028, 0.041), at(-0.045, meet + 0.028, 0.059), "dark")
	return mesh + half.both()


def foredeck():
	q, mesh, half = L["foredeck"], Mesh(), Mesh()
	y = lambda x: S.gunwale(x)[0] - 0.02
	mesh += jackstaff(q)
	x, z = q["vent"]
	mesh += lathe((x, y(x), z), UP, [(-0.05, 0.22), (0.5, 0.22), (0.52, 0.38), (0.72, 0.36), (0.8, 0.22)], 18)
	# ahead of the gun a low round hood on its foot, and beside it a dark box with a light lid
	x, z, r, high = q["hood"]
	mesh += lathe((x, S.foredeck(x, z), z), UP, [(-0.03, r * 0.62), (0.16, r * 0.62)], 20, "dark") + lathe((x, S.foredeck(x, z), z), UP, [(0.17, 0.0), (0.13, r - 0.02), (0.14, r), (0.17, r), (0.27, r * 0.86), (0.38, r * 0.58), (high - 0.03, r * 0.3), (high, 0.0)], 28)
	x0, z0, x1, z1, high, lid = q["box"]
	foot = S.foredeck((x0 + x1) / 2, (z0 + z1) / 2)
	ring = lambda d, h: [(a, foot + h, b) for a, b in rounded(rectangle(x1 + d, z0 + d, x0 - d, z1 - d), 0.13 - d / 2, 4)]
	mesh += loft([ring(0.03, -0.06), ring(0.0, 0.02), ring(0.0, high - lid - 0.03), ring(0.02, high - lid)], "dark") + loft([ring(0.05, high - lid - 0.01), ring(0.04, high - 0.012), ring(0.055, high)])
	mesh += between((x1 + 0.12, foot + high - 0.01, (z0 + z1) / 2 - 0.025), (x0 - 0.12, foot + high + 0.012, (z0 + z1) / 2 + 0.025), "dark")
	for x, z in q["sockets"]:
		half += socket(x, z)
	# the mooring bitts by the rail: a flanged post with a bar through it
	x, z, top = q["bitt"]
	foot = S.foredeck(x, z)
	half += lathe((x, foot, z), UP, [(-0.03, 0.13), (0.02, 0.13), (0.026, 0.092), (top - foot - 0.02, 0.092), (top - foot - 0.013, 0.112), (top - foot, 0.11)], 24, "black")
	half += lathe((x, top - 0.265, z), (1, 0, 0), [(-0.215, 0.058), (-0.2, 0.062), (-0.194, 0.05), (0.194, 0.05), (0.2, 0.062), (0.215, 0.058)], 16, "black")
	# the fairlead's two upright rollers: a dark plate behind each, a block under it and a strap over it
	c = q["fairlead"]
	z, low, top = c["z"], *c["roller"]
	for x, reach in c["stands"]:
		foot, head = S.foredeck(x, z) - 0.02, top + 0.05
		half += between((x - reach, foot, z - 0.095), (x + reach, head, z - 0.035), "black")
		half += between((x - 0.08, foot, z - 0.035), (x + 0.08, low - 0.01, z + 0.11)) + between((x - 0.08, head - 0.016, z - 0.035), (x + 0.08, head, z + 0.11)) + between((x - 0.03, low - 0.01, z + 0.096), (x + 0.03, head - 0.016, z + 0.11))
		half += lathe((x, low - 0.01, z + 0.035), UP, [(0.0, 0.028), (0.01, 0.028), (0.01, 0.041), (top - low + 0.01, 0.041), (top - low + 0.01, 0.028), (top - low + 0.044, 0.028)], 18, ["black", "black", "rail", "black", "black"])
	for x, z in q["lockers"]:
		mesh += deck_locker(x, z, q["turn"])
	for x, z in q["ventilators"]:
		mesh += ventilator(x, z)
	x, z = q["plugs"]
	half += mushroom(x, 8.42, z - 0.35, 0.16, 0.5)
	return mesh + half.both()


def waist_fittings():
	q, half = L["waist"], Mesh()
	# the bitts by the side on their plate
	(x0, z0), (x1, z1) = q["drums"]
	y = S.waist(z0)
	half += between((min(x0, x1) - 0.4, y - 0.02, z0 - 0.34), (max(x0, x1) + 0.4, y + 0.06, z0 + 0.3))
	for x, z in q["drums"]:
		half += lathe((x, y, z), UP, [(0, 0.24), (0.55, 0.22), (0.57, 0.27), (0.63, 0.27), (0.66, 0.22)], 18, "black")
	ring = lambda x, z, y, long_, wide, r: [(x + a, y, z + b) for a, b in rounded(rectangle(-long_ / 2, -wide / 2, long_ / 2, wide / 2), max(r, 0.01), 3)]
	# the chests, their lower half drawn in
	for x, z, long_, wide, top in q["chests"]:
		foot = S.waist(z)
		half += loft([ring(x, z, h, long_ - d, wide - d, 0.05) for h, d in ((foot - 0.03, 0.18), (foot + (top - foot) * 0.48, 0.0), (foot + (top - foot) * 0.52, 0.0), (top - 0.02, 0.1), (top, 0.14))])
	# the camera on its post, two rings round it, its window outboard
	(x, z, r, top), y = q["post"], S.waist(q["post"][1])
	half += lathe((x, 0, z), UP, [(y - 0.02, 0.12), (y + 0.09, 0.12)], 16, "black")
	rings = [p for h in q["rings"] for p in ((h - 0.012, r), (h - 0.011, r - 0.012), (h, r - 0.012), (h + 0.001, r + 0.012), (h + 0.018, r + 0.012), (h + 0.02, r))]
	half += lathe((x, 0, z), UP, [(y + 0.08, 0.0), (y + 0.08, r + 0.02), (y + 0.12, r + 0.02), (y + 0.125, r), *rings] + [(top - r + r * math.sin(t), r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 8)], 24)
	low, high = q["window"]
	for a, b, out, paint in ((low, high, 0.004, "dark"), ((low + high) / 2 - 0.012, (low + high) / 2 + 0.012, 0.008, "grey")):
		wide = np.linspace(-0.62, 0.62, 9)
		points = [(x + (R + out) * math.sin(t), h, z + (R + out) * math.cos(t)) for h in np.linspace(a, b, 6) for t in wide for R in (r if h < top - r else math.sqrt(r * r - (h - top + r) ** 2),)]
		half += S.facing(Mesh().add(points, [(9 * i + j, 9 * i + j + 1, 9 * i + j + 10, 9 * i + j + 9) for i in range(5) for j in range(8)], paint), lambda c: (0, 0, 1))
	# the cowl, the black fairlead inside the rail, a low lid
	x, z, wide, top = q["cowl"]
	half += loft([ring(x, z, h, wide - d, wide - d, 0.12 - d / 4) for h, d in ((S.waist(z) - 0.02, 0.06), (top - 0.18, 0.0), (top - 0.07, 0.04), (top - 0.02, 0.14), (top, 0.28))], smooth=True)
	x, z, long_ = q["lead"]
	y = S.waist(z)
	half += between((x - long_ / 2, y - 0.02, z - 0.15), (x + long_ / 2, y + 0.05, z + 0.15), "black")
	for s in (-1, 1):
		half += lathe((x + s * long_ * 0.27, y, z), UP, [(0.04, 0.13), (0.09, 0.09), (0.3, 0.09), (0.34, 0.14), (0.38, 0.14), (0.4, 0.1)], 16, "black")
	x, z, long_, wide = q["hatch"]
	y = S.waist(z)
	half += loft([ring(x, z, h, long_ - d, wide - d, 0.05) for h, d in ((y - 0.03, 0.06), (y + 0.06, 0.06), (y + 0.065, 0.0), (y + 0.09, 0.0), (y + 0.1, 0.02))])
	# flush in the deck: the plug in its collar, the four sockets
	x, z = q["plug"]
	half += lathe((x, S.waist(z), z), UP, [(-0.01, 0.13), (0.012, 0.125), (0.014, 0.095)], 16) + lathe((x, S.waist(z), z), UP, [(-0.01, 0.09), (0.016, 0.09)], 16, "black")
	for x, z in q["sockets"]:
		half += lathe((x, S.waist(z), z), UP, [(-0.01, 0.12), (0.008, 0.115)], 16, "pot")
	# the stand of two boxes, plugs beneath them, a leg to each and their leads to the deck
	*cases, z = q["stand"]
	y = S.waist(z)
	half += between((cases[0][0] + 0.05, y - 0.02, z - 0.1), (cases[1][1] - 0.02, y + 0.02, z + 0.1))
	half += between((cases[0][0] + 0.03, cases[0][2] - 0.13, z - 0.08), (cases[1][1] - 0.03, cases[0][2] - 0.1, z + 0.08))
	for x0, x1, foot, top in cases:
		half += loft([ring((x0 + x1) / 2, z, h, x1 - x0 - d, 0.24 - d, 0.02) for h, d in ((foot, 0.0), (top - 0.01, 0.0), (top, 0.02))])
		half += between(((x0 + x1) / 2 - 0.04, y, z - 0.04), ((x0 + x1) / 2 + 0.04, foot + 0.01, z + 0.04))
		for x in np.linspace(x0 + 0.06, x1 - 0.06, 3):
			for s in (-0.06, 0.06):
				half += tube((x, foot + 0.01, z + s), (x, foot - 0.09, z + s), 0.024, segments=8, paint="black")
	half += sweep([(cases[1][1] - 0.06, cases[1][2] - 0.08, z + 0.06), (cases[1][1] + 0.02, y + 0.35, z + 0.08), (cases[1][1] + 0.05, y + 0.05, z + 0.06), (cases[1][1] + 0.12, y - 0.01, z)], 0.02, 6, "black")
	# the winch: its case, its drum under a hood, an arm out to the side
	(x0, x1, z, top), (x2, x3, _, high) = q["winch"]
	y = S.waist(z)
	half += loft([ring((x0 + x1) / 2, z, h, x1 - x0 - d, 0.5 - d, 0.05) for h, d in ((y - 0.02, 0.0), (top - 0.06, 0.0), (top, 0.1))])
	middle = high - 0.23
	half += tube((x2 + 0.03, middle, z), (x3 - 0.03, middle, z), 0.17, segments=18, paint="black") + tube((x1 - 0.02, middle, z), (x3, middle, z), 0.05, segments=10)
	for x in (x2, x3 - 0.02):
		half += tube((x, middle, z), (x + 0.02, middle, z), 0.215, segments=20) + between((x, y - 0.02, z - 0.09), (x + 0.02, middle, z + 0.09))
	shell = lambda R: [(R * math.sin(t), R * math.cos(t)) for t in np.linspace(-1.5, 1.5, 11)]
	half += loft([[(x, middle + b, z + a) for a, b in shell(0.23) + shell(0.215)[::-1]] for x in (x2 - 0.005, x3 + 0.005)])
	half += between(((x0 + x1) / 2 - 0.05, y + 0.52, z + 0.2), ((x0 + x1) / 2 + 0.05, y + 0.62, S.side(x0, y + 0.55) - 0.12))
	return half.both()


def flight_deck():
	# The jackstaff, the traversing tracks' slots, the round grid and the tie-down pots
	m, y, mesh = L["marks"], L["decks"]["flight"], Mesh()
	flat = Face((-78, y, 0), UP, (1, 0, 0))
	at = lambda x, z: flat.flat((x, y, z))
	x, z, radius = m["dark"]
	mesh += flat.slab(ellipse(radius - 0.03, radius - 0.03, 36, at(x, z)), 0.03, 0.0, "dark") + flat.ring(ellipse(radius, radius, 36, at(x, z)), ellipse(radius - 0.07, radius - 0.07, 36, at(x, z)), 0.04, 0.0, "dark")
	for k in range(6):
		t = 2 * math.pi * (k + 0.5) / 6
		mesh += flat.slab(ellipse(0.06, 0.06, 8, at(x + 0.7 * math.cos(t), z + 0.7 * math.sin(t))), 0.04, 0.0, "grey")
	# the flush tie-down points, a bar across each; on the edge line, the pads and lamps
	f, half = L["flight"], Mesh()
	r = f["radius"]
	for x, z in f["pots"]:
		half += flat.slab(ellipse(r, r, 16, at(x, z)), 0.006, 0.0, "pot") + flat.slab(ellipse(r * 0.55, r * 0.09, 8, at(x, z)), 0.008, 0.0, "dark")
	edge = lambda x: S.side(max(x, -89.05), y) - 0.42
	for x in f["pads"]:
		half += box((x, y + 0.03, edge(x)), (0.95, 0.1, 0.36), top=0.94)
	for x in f["lamps"]:
		half += box((x, y + 0.03, edge(x)), (0.34, 0.08, 0.26)) + lathe((x, y + 0.06, edge(x)), UP, [(0, 0.07), (0.1, 0.07), (0.12, 0.1), (0.2, 0.1)], 12) + lathe((x, y + 0.26, edge(x)), UP, [(0, 0.09), (0.05, 0.085), (0.08, 0.05)], 12, "lights")
	# the bent vents at the hangar's foot: a pipe to a head by the wing, its flap inboard
	x, z, out, low, high = f["vent"]
	half += lathe((x, y - 0.02, z), UP, [(0, 0.132), (0.17, 0.132)], 16, "deck")
	half += sweep([(x, y + 0.1, z), (x, y + 0.22, z), (x, y + 0.32, z + (out - z) * 0.18), (x, y + 0.45, z + (out - z) * 0.75), (x, y + 0.54, out), (x, low + 0.04, out)], 0.118, 14)
	head = [(z_, y_) for z_, y_ in ((out - 0.18, low), (out + 0.18, low), (out + 0.18, high - 0.02), (out + 0.13, high + 0.05), (out - 0.1, high + 0.05), (out - 0.18, high - 0.04))]
	half += loft([[(e, y_, z_) for z_, y_ in head] for e in (x - 0.18, x + 0.18)])
	half += loft([[(e, y_, z_) for z_, y_ in ((out - 0.19, high - 0.05), (out - 0.215, high - 0.05), (out - 0.265, low + 0.1), (out - 0.24, low + 0.1))] for e in (x - 0.15, x + 0.15)], "dark")
	x = f["ring"]
	half += torus((x, y + 0.55, edge(x) + 0.28), (0, 0.15, -1), 0.32, 0.065, "orange", 4)
	mesh += half.both()
	return mesh + ensign_staff(y)


def ensign_staff(y):
	# A pole on a pin between two ears, thinner above its upper collar, and two
	# stays forward to feet of their own
	q = L["flight"]["staff"]
	(x, top), (reach, wide, meet) = q["pole"], q["stays"]
	low, middle, high = q["collars"]
	profile = [(0.1, 0.03), (0.13, 0.044)]
	for h, r in ((low, 0.056), (middle, 0.056), (meet, 0.058), (high, 0.054)):
		pole = 0.044 if h < high else 0.039
		profile += [(h - 0.045, 0.044), (h - 0.042, r), (h + 0.042, r), (h + 0.045, pole)]
	mesh = lathe((x, y, 0), UP, profile + [(top - 0.06, 0.039)], 18) + lathe((x, y, 0), UP, [(top - 0.07, 0.03), (top - 0.055, 0.045), (top - 0.005, 0.045), (top, 0.038)], 18, "black")
	mesh += box((x, y + 0.012, 0), (0.2, 0.03, 0.2)) + tube((x, y + 0.115, -0.075), (x, y + 0.115, 0.075), 0.014, segments=8)
	half = between((x - 0.045, y + 0.02, 0.046), (x + 0.045, y + 0.165, 0.06)) + between((x - 0.03, y + high - 0.03, 0.05), (x + 0.03, y + high + 0.03, 0.095))
	foot, head = np.array([reach, y + 0.1, wide]), np.array([x + 0.03, y + meet, 0.09])
	way = unit(head - foot)
	half += tube(foot + way * 0.05, head - way * 0.05, 0.03, segments=12) + tube(foot - way * 0.03, foot + way * 0.075, 0.017, segments=8) + tube(head - way * 0.075, head + way * 0.015, 0.02, segments=8)
	half += between((x + 0.0, y + meet - 0.03, 0.05), (x + 0.06, y + meet + 0.03, 0.105)) + box((reach, y + 0.012, wide), (0.16, 0.03, 0.14))
	for s in (-0.035, 0.035):
		half += between((reach + s - 0.007, y + 0.02, wide - 0.035), (reach + s + 0.007, y + 0.14, wide + 0.035))
	half += tube((reach - 0.05, y + 0.1, wide), (reach + 0.05, y + 0.1, wide), 0.011, segments=8)
	return mesh + half.both()


def nets():
	# The safety nets lowered flat from the flight deck's edge: frames of pipe with
	# round corners, two bars across each, cord between, on a pipe hinge with its brackets
	q, y, mesh, half = L["flight"]["nets"], L["decks"]["flight"], Mesh(), Mesh()
	wide = q["wide"]

	def panel(a, b, out, last=False):
		part, way = Mesh(), unit(b - a)
		a, b = a + way * 0.06, b - way * 0.06
		long_, r = float(np.linalg.norm(b - a)), 0.16
		at = lambda s, t, up=0.0: a + way * s + out * t + UP * up
		# the pipe, from one hinge leg round to the other
		ring = [(0, 0.0), (0, wide - r)] + [(r - r * math.cos(t), wide - r + r * math.sin(t)) for t in np.linspace(0, math.pi / 2, 5)[1:]]
		ring += [(long_ - s, t) for s, t in reversed(ring)]
		part += sweep([at(*p) for p in ring], 0.028, 8, "rail") + tube(at(0, 0.24), at(long_, 0.24), 0.024, segments=8, paint="rail")
		for t in (1 / 3, 2 / 3):
			part += tube(at(long_ * t, 0.0), at(long_ * t, wide), 0.022, segments=6, paint="rail")
		# the cord
		rows = int(round((wide - 0.24) / 0.12))
		for k in range(1, rows):
			t = 0.24 + (wide - 0.24) * k / rows
			part += tube(at(0, t), at(long_, t), 0.005, segments=3, paint="net", smooth=False)
		count = int(round(long_ / 0.13))
		for k in range(1, count):
			s = long_ * k / count
			part += tube(at(s, 0.24), at(s, wide), 0.005, segments=3, paint="net", smooth=False)
		# the hinge and its brackets on the plating
		part += tube(at(0.02, 0.0), at(long_ - 0.02, 0.0), 0.036, segments=10)
		for t in (0.0, 1 / 3, 2 / 3, 1.0) if last else (0.0, 1 / 3, 2 / 3):
			p = at(long_ * t, -0.03, -0.03)
			part += box(p, (0.13, 0.13, 0.16) if abs(way[0]) > 0.5 else (0.16, 0.13, 0.13))
		return part
	fore, aft, frames = q["side"]
	xs = np.linspace(fore, aft, frames + 1)
	for a, b in zip(xs, xs[1:]):
		p, r = (np.array([x, y - 0.03, S.side(max(x, -89.05), y) + 0.07]) for x in (a, b))
		half += panel(p, r, unit((0, 0.06, 1)), b == xs[-1])
	mesh += half.both()
	z, frames = q["stern"]
	zs = np.linspace(-z, z, frames + 1)
	for a, b in zip(zs, zs[1:]):
		mesh += panel(np.array([-90.07, y - 0.03, a]), np.array([-90.07, y - 0.03, b]), unit((-1, 0.06, 0)), b == zs[-1])
	return mesh


def rails():
	# Every railing: her foredeck, waist, roofs and the edges round the hangar's roof
	mesh, half = Mesh(), Mesh()
	# her foredeck's: each post a pair of flat bars leaning in, a stout pipe through their heads, rods between
	q, high, bars, lean, gate = (L["foredeck"][k] for k in ("rail", "high", "bars", "lean", "gate"))
	edge = lambda x: (lambda g: np.array([x, g[0], g[1] - 0.1]))(S.gunwale(x) if x >= S.FORE else np.array([8.45, S.side(x, 8.45)]))
	xs = np.arange(q[0], q[1], -0.01)
	line = np.array([edge(x) for x in xs])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	path = [edge(np.interp(d, along, xs)) for d in np.arange(0, along[-1], q[2])]
	pipes = (0.01, 0.01, 0.021)
	over = lambda p, h: p + np.array([0, h, -lean * h / high])
	drop = L["decks"]["lip"] + 0.02
	for i, p in enumerate(path):
		way = unit((path[max(i - 1, 0)] - path[min(i + 1, len(path) - 1)]) * (1, 0, 1))
		out = np.cross(UP, way) * (-1 if np.cross(UP, way)[2] < 0 else 1)
		for s in (-0.06, 0.06):
			half += loft([[over(p, h) + out * w + way * (s + t) for w, h in ((-0.025, -drop), (0.025, -drop), (0.025, high + 0.01), (0.006, high + 0.03), (-0.025, high + 0.03))] for t in (-0.0075, 0.0075)], "rail")
	stop = edge(gate[0])
	runs = [[p for p in path if p[0] > gate[0]] + [stop], [p for p in path if p[0] < gate[0]]]
	# ahead of the first pair the two sides meet at one flat post on the centreline, raked aft
	x, head, crown = L["foredeck"]["meet"]
	low, crown = np.array([x, S.foredeck(x, 0), 0]), np.array([head, crown, 0])
	way = unit(crown - low)
	side_ = np.cross(way, (0, 0, 1))
	mesh += loft([[c + side_ * w + np.array([0, 0, t]) for w, t in ((-0.0275, -0.007), (0.0275, -0.007), (0.0275, 0.007), (-0.0275, 0.007))] for c in (low - way * 0.03, crown)], "rail") + camera_ball(crown, 0.027, paint="rail")
	for bar, r in zip(bars[:-1], pipes):
		start, end = over(path[0], high * bar), low + (crown - low) * bar / bars[-1] + (0, 0, 0.003)
		half += tube(start + unit(end - start) * 0.06, end, r, segments=6, paint="rail")
	for run in runs:
		half += sweep(([crown] if run is runs[0] else []) + [over(p, high * bars[-1]) for p in run], pipes[-1], 8, "rail")
		for a, b in zip(run, run[1:]):
			step = unit(b - a)
			for bar, r in zip(bars[:-1], pipes):
				half += tube(over(a, high * bar) + step * 0.06, over(b, high * bar) - step * (0.0 if b is stop else 0.06), r, segments=6, paint="rail")
	# abaft the last pair the bars run on past a thin post to the wing's edge
	last, (x, *_) = path[-1], L["foredeck"]["thin"]
	rise = [(b, a) for a, b in S.top_line() if 20 < a < 26.5]
	for bar, r in zip(bars, pipes):
		y = last[1] + high * bar
		wide = float(np.interp(y, *zip(*rise)))
		tip = np.array([wide - 0.01, y, S.side(wide, y) - 0.04])
		half += tube(over(last, high * bar), tip, r, segments=8 if r == pipes[-1] else 6, paint="rail")
		if r == pipes[-1]:
			head = over(last, high * bar)
			half += tube(over(edge(x), -drop), head + (tip - head) * ((head[0] - x) / (head[0] - tip[0])), 0.013, segments=8, paint="rail")
	# the opening by the fairlead: its thin end post, a chain hanging from it
	half += tube(over(stop, -drop), over(stop, high * bars[-1]), 0.013, segments=8, paint="rail")
	half += sweep([over(stop, high * h) + (-0.03 - 0.01 * (k % 2), 0, 0.02) for k, h in enumerate(np.linspace(0.93, gate[1], 9))], 0.008, 5, "rail")
	# her waist's: posts where the photo has them, some in dark shoes, the wires run to the plating at both ends
	top = S.top_line()
	height = lambda x: float(np.interp(-x, [-a for a, _ in top], [b for _, b in top]))
	foot = lambda x: np.array([x, height(x), S.side(x, height(x)) - 0.07])
	high, *wires = L["waist"]["wires"]
	path = [foot(x) for x, _ in L["waist"]["rail"]]
	for p, (_, shod) in zip(path, L["waist"]["rail"]):
		half += tube(p - UP * 0.02, p + UP * high, 0.0235, segments=6, paint="rail")
		if shod:
			half += shoe(p)
	fore, aft = [q for q in top if -8.6 < q[0] < -5.5], [q for q in top if -41.8 < q[0] < -39]
	for w in wires:
		y = path[1][1] + w
		ends = [(x, y, S.side(x, y) - 0.05) for x in (float(np.interp(y, [b for _, b in fore[::-1]], [a for a, _ in fore[::-1]])) - 0.03, float(np.interp(y, [b for _, b in aft], [a for a, _ in aft])) + 0.03)]
		half += sweep([ends[0], *(p + UP * w for p in path), ends[1]], 0.009, 6, "rail")
	# abaft the hangar's foot: two posts, the wires run on to the wing's edge
	q, deck = L["flight"]["rail"], L["decks"]["flight"]
	path = [(x, deck, S.side(x, deck) - 0.07) for x in q]
	half += rail(path, 1.0, (0.36, 0.68, 1.0), 99)
	ahead = [(-x, y) for x, y in top if x < -62.9]
	for bar in (0.36, 0.68, 1.0):
		x = -float(np.interp(-(deck + bar), [-y for _, y in ahead], [x for x, _ in ahead]))
		half += tube(np.add(path[0], (0, bar, 0)), (x + 0.03, deck + bar, S.side(x, deck + bar) - 0.05), 0.011, segments=6, paint="rail")
	# the gun platform
	(yt, x0, z0, x1, z1), _ = F["platform"]["top"], 0
	a, b = np.array([x0 - 0.1, yt, z0 - 0.08]), np.array([x1 - 0.1, yt, z1 - 0.02])
	stops = [a] + [a + (b - a) * (a[0] - x) / (a[0] - b[0]) for x in L["faces"]["platform"]["posts"]] + [b]
	half += rail(stops, 0.98, (0.34, 0.67, 1.0), 99, 0.011, post=0.026)
	mesh += rail([a, (x0 - 0.1, yt, 0), a * PORT], 0.98, (0.34, 0.67, 1.0), 99, 0.011, post=0.026, posts=(False, False))
	# the hangar's roof
	y, h = L["after"]["roof"], L["after"]["hangar"]
	path = [(x, S.after_roof(S.side(x, y)), S.side(x, y) - 0.12) for x in L["roofs"]["hangar"]["rail"]]
	high, *wires = L["roofs"]["hangar"]["wires"]
	half += rail(path, high, [w / high for w in wires], 99, socket=0.1)
	x, _, z = path[0]
	# across the after edge the posts stand on the roof within the lip, their wires level with the sides'
	drop = L["after"]["lip"][0]
	mesh += rail([(x, S.after_deck(w), w) for w in np.linspace(z, -z, int(round(2 * z / 2.4)) + 1)], high - 0.05 + drop, [(w - 0.05 + drop) / (high - 0.05 + drop) for w in wires], 99, socket=0.1, posts=(False, False))
	x0, y0, lean = L["after"]["front"]
	fore = x0 - lean * (y - y0) - 0.45
	posts, bars = L["roofs"]["hangar"]["front"], (0.17, 0.54, 0.95)
	half += rail([(fore, S.after_deck(w), w) for w in posts], 1.0, bars, 99, socket=0.1)
	half += rail([(fore, S.after_deck(posts[-1]), posts[-1]), (-41.4, S.after_deck(8.35), 8.35)], 1.0, bars, 1.5, posts=(False, True))
	# the after house's roof
	(yb, fb, bb, zb) = L["after"]["house"]["top"]
	x0, x1 = L["roofs"]["after"]["rail"]
	bb = max(x1, bb + 0.06)
	high, *wires = L["roofs"]["hangar"]["wires"]
	bars, z = [w / high for w in wires], zb - 0.1
	half += rail([(x0, yb, z), (bb, yb, z)], high, bars, 2.76)
	middle = L["roofs"]["after"]["posts"]
	mesh += rail([(bb, yb, w) for w in (z, middle, -middle, -z)], high, bars, 99, posts=(False, False))
	return mesh + half.both()


# --- the shutters and what stands in the bays -------------------------------

def shutter(face, outline, slat=0.12, sunk=0.1, thick=0.05, step=0.006):
	# A roller shutter, its slats seen as shallow steps
	c = [np.asarray(q, float) for q in outline]
	if area(c) < 0:
		c = c[::-1]
	(u0, v0), (u1, v1) = np.min(c, axis=0), np.max(c, axis=0)
	mesh = Mesh()
	count = max(3, int(round((v1 - v0) / slat)))
	# each slat as wide as the opening at its height
	def width(v):
		xs = []
		for a, b in zip(c, c[1:] + c[:1]):
			if (a[1] - v) * (b[1] - v) <= 0 and abs(a[1] - b[1]) > 1e-9:
				xs.append(a[0] + (b[0] - a[0]) * (v - a[1]) / (b[1] - a[1]))
		return (min(xs), max(xs)) if xs else (u0, u1)
	n = 12 if isinstance(face, Side) else 2
	for k in range(count):
		a, b = v0 + (v1 - v0) * k / count, v0 + (v1 - v0) * (k + 1) / count
		low, high = width(a + 1e-4), width(b - 1e-4)
		loops = []
		for t in np.linspace(0, 1, n):
			p, q = low[0] + (low[1] - low[0]) * t, high[0] + (high[1] - high[0]) * t
			loops.append([face.at(p, a, -sunk - thick), face.at(p, a, -sunk), face.at(p + (q - p) * 0.8, a + (b - a) * 0.8, -sunk), face.at(q, b, -sunk - step), face.at(q, b, -sunk - thick)])
		mesh += loft(loops)
	return mesh


def hangar_door(side):
	h = L["hangar"]
	z0, z1, y0, y1 = h["door"]
	s = 1 if side == "starboard" else -1
	outline = S.door_outline(HANGAR, s * z0, y0, s * z1, y1, h["round"])
	return HANGAR.slab(inset(outline, 0.022), -0.12, 0.17), put(HANGAR, y=y1, z=s * (z0 + z1) / 2) + np.array([0.12, 0, 0])


def boat_door(side):
	x0, y0, x1, y1, _, _ = S.BAYS["boat"]
	face = Side((x0 + x1) / 2, y0)
	# square-cornered: the plating covers its corners where the opening's are round
	# and it runs a little way behind the plating all round, in its guides
	mesh = shutter(face, along(face, x0 - 0.02, y0 - 0.05, x1 + 0.02, y1 + 0.02), 0.95, 0.02, 0.04, 0.003)
	top = np.array([(x0 + x1) / 2, y1, S.side((x0 + x1) / 2, y1)])
	return (mesh, top) if side == "starboard" else (mesh.mirrored(), top * PORT)


def torpedo_door(side):
	# One plate, flush, hinged along its head behind the plating
	x0, y0, x1, y1, radius, _ = S.BAYS["torpedo"]
	face = Side((x0 + x1) / 2, (y0 + y1) / 2)
	gap = 0.008
	mesh = face.slab(along(face, x0 + gap, y0 + gap, x1 - gap, y1 - gap, radius - gap), 0.0, 0.05)
	top = np.array([(x0 + x1) / 2, y1 - gap, S.side((x0 + x1) / 2, y1 - gap) + 0.01])
	return (mesh, top) if side == "starboard" else (mesh.mirrored(), top * PORT)


def boats():
	# A rigid inflatable on its cradle in each bay
	x0, y0, x1, y1, _, _ = S.BAYS["boat"]
	c, half = np.array([(x0 + x1) / 2 - 0.2, y0 + 0.75, 7.1]), Mesh()
	long_, beam = L["bays"]["boat"]["length"], L["bays"]["boat"]["beam"]
	# the tubes, round the bow
	path = [c + (-long_ / 2, 0.45, beam / 2 - 0.25), c + (long_ * 0.2, 0.5, beam / 2 - 0.25)]
	for t in np.linspace(0, math.pi, 9)[1:-1]:
		path.append(c + (long_ * 0.2 + (long_ * 0.3) * math.sin(t), 0.5 + 0.22 * math.sin(t), (beam / 2 - 0.25) * math.cos(t)))
	path += [c + (long_ * 0.2, 0.5, -beam / 2 + 0.25), c + (-long_ / 2, 0.45, -beam / 2 + 0.25)]
	half += sweep(path, 0.26, 12, "orange")
	# the hull under them, the deck in it, console, seats and engine
	keel = [(-long_ / 2 + 0.1, -0.05), (0, -0.12), (long_ * 0.3, 0.0), (long_ * 0.46, 0.42)]
	loops = []
	for x, k in keel:
		w = (beam / 2 - 0.35) * (1 if x < long_ * 0.25 else 0.55 if x < long_ * 0.4 else 0.08)
		loops.append([c + (x, k, 0), c + (x, 0.32, w), c + (x, 0.42, w * 0.9), c + (x, 0.42, -w * 0.9), c + (x, 0.32, -w)])
	half += loft(loops, "grey")
	half += box(c + (-0.1, 0.95, 0), (0.7, 1.05, 0.8), top=0.7) + between(c + (-0.05, 1.45, -0.35), c + (0.0, 1.85, 0.35), "glass")
	half += between(c + (-1.7, 0.4, -0.35), c + (-0.8, 0.95, 0.35), "black") + between(c + (-long_ / 2 + 0.1, 0.4, -0.55), c + (-long_ / 2 + 1.2, 1.05, 0.55), "dark")
	for x in (-2.1, 1.3):
		half += box(c + (x, -0.32, 0), (0.25, 0.85, 1.7), top=0.55)
	# the davit's beam over it
	half += between((c[0] - 2.6, y1 + 0.02, 5.9), (c[0] - 2.3, y1 + 0.24, 8.7)) + between((c[0] + 2.3, y1 + 0.02, 5.9), (c[0] + 2.6, y1 + 0.24, 8.7))
	for x in (-2.45, 2.45):
		half += tube(c + (x * 0.8, 0.5, 0), (c[0] + x, y1 + 0.05, 7.1), 0.02, segments=5, paint="black")
	return half.both()


def tubes():
	# The triple torpedo tubes behind each door, square to her side: a guess (facts.json, bays)
	x0, y0, x1, _, _, _ = S.BAYS["torpedo"]
	half, long_ = Mesh(), L["bays"]["torpedo"]["length"]
	for x, y, z in tube_places():
		half += lathe((x, y, z - long_), (0, 0, 1), [(0, 0), (0, 0.17), (0.05, 0.215), (0.3, 0.215), (0.32, 0.19), (long_ - 0.25, 0.19), (long_ - 0.23, 0.215), (long_, 0.215), (long_, 0.168)], 18) + lathe((x, y, z - 0.04), (0, 0, 1), [(0, 0.17), (0.02, 0.17)], 18, "black")
	x, _, z = tube_places()[0]
	for d in (0.7, 2.6):
		half += between((x0 + 0.25, y0 - 0.03, z - d - 0.08), (x1 - 0.25, y0 + 0.22, z - d + 0.08))
	return half.both()


def tube_places():
	# The middles of the three tubes' muzzles, starboard side
	q, (x0, y0, x1, _, _, _) = L["bays"]["torpedo"], S.BAYS["torpedo"]
	x = (x0 + x1) / 2
	return [(x + across_, y0 + up, float(S.side(x, y0 + up)) - q["inside"]) for up, across_ in q["tubes"]]


def fixed():
	# Everything small that never moves, apart from rails and nets
	mesh = Mesh()
	for make in (hull_openings, anchor, port_anchor, transom, windows, arrays, bridge_front, casing_sides, after_faces, hangar_fittings, bridge_roofs, waist_roofs, low_roof, after_roofs, aerials, rafts, mast_fittings, cells, foredeck, waist_fittings, flight_deck, boats, tubes):
		mesh += make()
	return mesh
