# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Small parts laid on a face, the same on any ship: doors, lamps, louvres,
# ladders, lockers. The Zhuhai's, with this ship's own side.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import ship as S
from shape import Face, Mesh, UP, area, basis, box, ellipse, inset, lathe, loft, rectangle, rounded, sweep, tube, unit

PORT = S.PORT


def put(face, x=None, y=None, z=None):
	# The point of a face with two of its coordinates given
	n, o = face.normal, face.origin
	p = [x, y, z]
	k = p.index(None)
	rest = sum(n[i] * (p[i] - o[i]) for i in range(3) if i != k)
	p[k] = o[k] - rest / n[k]
	return np.array(p, float)


class Side:
	# The hull's plating to starboard as a face: u along her, v up, each point on
	# the curved side itself
	def __init__(self, x=0.0, y=0.0):
		self.origin = np.array([x, y, 0.0])
		n = np.array([-(S.plating(x + 0.5, y) - S.plating(x - 0.5, y)), -(S.plating(x, y + 0.5) - S.plating(x, y - 0.5)) if y > S.KNUCKLE(x)[0] + 0.5 else -(S.plating(x, y + 0.5) - S.plating(x, y)) * 2, 1.0])
		self.normal = unit(n)

	def at(self, u, v, height=0.0):
		x, y = self.origin[0] + u, self.origin[1] + v
		return np.array([x, y, S.plating(x, y)]) + self.normal * height

	def flat(self, point):
		return point[0] - self.origin[0], point[1] - self.origin[1]

	ring = Face.ring
	sheet = Face.sheet
	recess = Face.recess

	def slab(self, outline, proud=0.02, sunk=0.02, paint="grey", edge=None):
		if area(outline) < 0:
			outline = list(outline)[::-1]
		mesh = loft([[self.at(x, y, -sunk) for x, y in outline], [self.at(x, y, proud) for x, y in outline]], edge or paint)
		mesh.paints[-1] = paint
		return mesh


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


def lamp(face, u, v, wide=0.32, high=0.22):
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
	loops = [ring(0.72, -0.01), ring(0.76, 0.05), ring(1.0, 0.19, 0.14), ring(0.9, 0.195, 0.14), ring(0.86, 0.17, 0.14)]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(4) for i in range(n)]
	return mesh.add([p for q in loops for p in q], faces, "grey", True).add(loops[-1], [tuple(range(n))], "lights")


def strip(face, u, v, wide, high):
	# A long lamp behind ribbed glass
	mesh = face.slab(rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2), 0.05, 0.01)
	return mesh + _slab(face, u, v, wide - 0.05, high - 0.05, 0.062, "lights")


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


def lifering(face, u, v):
	# A lifebuoy on its bracket, its line coiled in it, its light in a box beside it
	mesh = torus(face.at(u, v, 0.12), face.normal, 0.32, 0.065, "red", 4, tape="grey")
	mesh += face.slab(rectangle(u - 0.3, v - 0.46, u + 0.3, v - 0.4), 0.2, 0.01)
	mesh += face.slab(rectangle(u - 0.04, v - 0.4, u + 0.04, v + 0.3), 0.05, 0.01)
	coil = lambda k, e: sweep([face.at(u + (0.07 + e) * math.sin(t), v + 0.06 + (0.2 + e) * math.cos(t), k) for t in np.linspace(0, 2 * math.pi, 13)], 0.022, 6, "orange")
	mesh += coil(0.09, 0.0) + coil(0.125, 0.02)
	mesh += face.slab(rectangle(u + 0.44, v - 0.2, u + 0.62, v + 0.12, 0.02, 2), 0.14, 0.01)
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
	mesh = face.slab(rectangle(u0, v0, u1, v1), depth, 0.01)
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


def whip(foot, top, radius, tip, paint="grey"):
	# A whip aerial on its insulator, tapering to its tip along its own lean
	foot, top = np.array(foot, float), np.array(top, float)
	long_, thick = float(np.linalg.norm(top - foot)), max(0.05, radius * 1.9)
	profile = [(-0.02, thick * 1.5), (0.06, thick * 1.5), (0.08, thick), (0.42, thick * 0.9), (0.5, radius), (long_ * 0.5, (radius + tip) / 2), (long_, tip)]
	return lathe(foot, top - foot, profile, 10, paint)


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


def bollard(x, y, z, radius=0.15, high=0.5):
	return lathe((x, y, z), UP, [(-0.05, radius * 1.6), (0.05, radius * 1.6), (0.06, radius), (high * 0.8, radius * 0.95), (high * 0.86, radius * 1.3), (high, radius * 1.22)], 14)


def camera_ball(centre, radius=0.2, foot=None, paint="white"):
	# A domed camera on a stub
	c = np.asarray(centre, float)
	arc = [(radius * math.sin(t), radius * math.cos(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, 11)]
	arc[0], arc[-1] = (-radius, 0), (radius, 0)
	mesh = lathe(c, UP, arc, 18, paint)
	if foot is not None:
		mesh += tube((c[0], foot, c[2]), c, radius * 0.5, segments=10)
	return mesh


def port_lid(face, u, v, wide, high, open_=False):
	# A square mooring port: its rim, and the lid shut in it
	outline = rectangle(u - wide / 2, v - high / 2, u + wide / 2, v + high / 2, 0.07, 3)
	mesh = face.ring(inset(outline, -0.05), outline, 0.03, 0.02)
	mesh += face.slab(inset(outline, 0.012), 0.012, 0.01)
	for t in (-0.3, 0.3):
		mesh += face.slab(rectangle(u + wide * t - 0.05, v + high / 2 - 0.02, u + wide * t + 0.05, v + high / 2 + 0.07), 0.05, 0.0)
	return mesh


def chock(face, u, v, wide, high, lip=0.055):
	# An oval lead with its black rounded lip, dark within
	mesh = Mesh()
	outer, crown, inner = (ellipse(wide / 2 + d, high / 2 + d, 28, (u, v)) for d in (lip * 0.9, 0.0, -lip))
	n = len(outer)
	points = [face.at(x, y, h) for outline, h in ((outer, -0.01), (outer, 0.035), (crown, 0.075), (inner, 0.03), (inner, 0.006)) for x, y in outline]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(4) for i in range(n)]
	return mesh.add(points, faces, "rubber", True).add([face.at(x, y, 0.006) for x, y in inner], [tuple(range(n))], "black")


def _lead(face, wide, high, lip=0.13):
	# A rounded black lead across the stem
	outer, crown, inner = (ellipse(wide / 2 + d, high / 2 + d, 28) for d in (0.02, -lip * 0.5, -lip))
	n = len(outer)
	points = [face.at(x, y, h) for outline, h in ((outer, -0.35), (outer, 0.02), (crown, 0.12), (inner, 0.03), (inner, 0.0)) for x, y in outline]
	faces = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(4) for i in range(n)]
	return Mesh().add(points, faces, "rubber", True).add([face.at(x, y, 0.0) for x, y in inner], [tuple(range(n))], "black")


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


def pane(face, corners):
	# A bridge window: the glass sunk behind a rounded frame of bolted bar
	c = [np.asarray(q, float) for q in corners]
	if area(c) < 0:
		c = c[::-1]
	outer, inner = rounded(inset(c, -0.085), 0.12, 3), rounded(inset(c, 0.0), 0.07, 3)
	mesh = face.ring(outer, inner, 0.04, 0.01)
	mesh += face.slab(inner, 0.018, 0.0, "glass", "dark")
	# the wiper's motor over the glass, its blade parked along the top
	top = [q for q in c]
	u = sum(q[0] for q in c) / len(c)
	v = max(q[1] for q in c)
	mesh += _slab(face, u, v + 0.05, 0.14, 0.06, 0.07) + tube(face.at(u - 0.26, v - 0.035, 0.03), face.at(u + 0.26, v - 0.035, 0.03), 0.01, segments=5, paint="black")
	return mesh


def _studs(face, outline, spacing, radius, height, closed=True):
	# Round bolt heads along an outline, the smallest with fewer sides
	out, n = Mesh(), 7 if radius > 0.02 else 5
	for i in range(len(outline) if closed else len(outline) - 1):
		a, b = np.asarray(outline[i], float), np.asarray(outline[(i + 1) % len(outline)], float)
		count = max(2, round(float(np.linalg.norm(b - a)) / spacing))
		for k in range(count):
			q = a + (b - a) * k / count
			ring = lambda r, h: [face.at(q[0] + r * math.cos(t), q[1] + r * math.sin(t), h) for t in (2 * math.pi * m / n for m in range(n))]
			out.add(ring(radius, height - 0.004) + ring(radius * 0.7, height + radius * 0.8), [(m, (m + 1) % n, n + (m + 1) % n, n + m) for m in range(n)] + [tuple(range(n, 2 * n))], "grey")
	return out


def _tile(face, corners):
	c = [np.asarray(q, float) for q in corners]
	if area(c) < 0:
		c = c[::-1]
	mesh = face.slab(inset(c, -0.075), 0.03, 0.02) + face.slab(c, 0.05, 0.0, "panel", "grey")
	return mesh + _studs(face, inset(c, -0.038), 0.127, 0.018, 0.03)


def bent(points, times=2):
	# A line with its corners rounded off
	p = [np.asarray(q, float) for q in points]
	for _ in range(times):
		p = [p[0]] + [a + (b - a) * t for a, b in zip(p, p[1:]) for t in (0.25, 0.75)] + [p[-1]]
	return p


def ribs(face, outline, pitch=0.05, across_=True, dark=0.3, low=0.004, high=0.028, paints=("pot", "mesh")):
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


def louvre(face, outline, pitch=0.05, paints=("pot", "mesh")):
	# A framed opening behind fine slats, stiffened down its middle where it is wide
	c = [np.asarray(q, float) for q in outline]
	if area(c) < 0:
		c = c[::-1]
	inner = inset(c, 0.045)
	mesh = face.ring(c, inner, 0.035, 0.01) + ribs(face, inner, pitch, paints=paints)
	(u0, v0), (u1, v1) = np.min(inner, axis=0), np.max(inner, axis=0)
	if u1 - u0 > 0.7:
		mesh += face.slab(rectangle((u0 + u1) / 2 - 0.006, v0, (u0 + u1) / 2 + 0.006, v1), 0.034, 0.0)
	return mesh


def clipped(u0, v0, u1, v1, cut):
	# A rectangle with its corners cut off
	return [np.array(q, float) for q in ((u0 + cut, v0), (u1 - cut, v0), (u1, v0 + cut), (u1, v1 - cut), (u1 - cut, v1), (u0 + cut, v1), (u0, v1 - cut), (u0, v0 + cut))]


def framed(face, outline, proud=0.05, bars=0, pitch=0.045):
	# A plate of fine upright ribs set back in a square bolted frame, wider at its
	# foot, where its maker's plate is; `proud`: how far it stands off the wall (baltops)
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	wide, foot = min(0.11, 0.24 * min(u1 - u0, v1 - v0)), min(0.15, 0.28 * (v1 - v0))
	inner = rectangle(u0 + wide, v0 + foot, u1 - wide, v1 - wide)
	low = max(0.004, proud - 0.05)
	mesh = face.ring(rectangle(u0, v0, u1, v1), inner, proud, 0.01) + ribs(face, inner, pitch, False, 0.0, low, low + 0.022)
	mesh += _studs(face, rectangle(u0 + wide * 0.4, v0 + wide * 0.4, u1 - wide * 0.4, v1 - wide * 0.4), 0.2, 0.011, proud)
	for k in range(bars):
		v = v0 + foot + (v1 - wide - v0 - foot) * (k + 1) / (bars + 1)
		mesh += face.slab(rectangle(u0 + wide - 0.01, v - 0.012, u1 - wide + 0.01, v + 0.012), low + 0.032, -low)
	return mesh + face.slab(rectangle((u0 + u1) / 2 - 0.055, v0 + foot * 0.62 - 0.02, (u0 + u1) / 2 + 0.055, v0 + foot * 0.62 + 0.02), proud + 0.006, -proud + 0.002, "brass")


def slotted(face, outline, foot, head, pitch=0.07):
	# A column of coarse slots, black behind their blades, in one tall frame
	(u0, v0), (u1, v1) = np.min(outline, axis=0), np.max(outline, axis=0)
	low, high = min(foot, head), max(foot, head)
	outer = clipped(u0, v0, u1, v1, 0.06)
	mesh = face.ring(outer, inset(outer, 0.05), 0.03, 0.01) + face.slab(inset(outer, 0.05), 0.012, 0.0)
	mesh += face.slab(rectangle(u0 + 0.1, low, u1 - 0.1, high), 0.016, 0.0, "black")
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
	mesh = plank(u0, v0, u1, v1, -0.01, 0.065) + plank(u0 + rim, v0 + rim, u1 - rim, v1 - rim, 0.06, 0.135)
	for a, b in [(a, b) for a, b in zip(edge, edge[1:]) if a[1] == b[1]] + [((u, v0 + rim), (u, v1 - rim)) for u in (u0 + rim / 2, u1 - rim / 2)]:
		mesh += _studs(face, [a, b], 0.145, 0.032, 0.065, False)
	return mesh


def _cover(face, outline, proud=0.3):
	# A plate standing off a wall over an air trunk, open all round
	low, high = np.min(outline, axis=0), np.max(outline, axis=0)
	u0, v0, u1, v1 = *low, *high
	mesh = face.slab(rectangle(u0 + 0.06, v0 + 0.06, u1 - 0.06, v1 - 0.06), 0.012, 0.0, "dark")
	mesh += loft([[face.at(u, v, h) for u, v in rectangle(u0, v0, u1, v1, 0.03, 2)] for h in (proud - 0.08, proud)])
	for u in (u0 + 0.1, u1 - 0.1):
		for v in (v0 + 0.12, (v0 + v1) / 2, v1 - 0.12):
			mesh += tube(face.at(u, v, -0.01), face.at(u, v, proud - 0.06), 0.03, segments=6)
	return mesh


def lug(face, outer, hole, thick=0.05):
	# A lifting lug: a plate standing on edge with a hole through it
	mesh = Mesh()
	for h, way in ((thick / 2, 1), (-thick / 2, -1)):
		mesh += S.facing(face.sheet(outer, [hole], height=h), lambda p, w=way: face.normal * w)
	for loop, way in ((outer, 1), (hole, -1)):
		n, c = len(loop), face.at(*(sum(np.array(q) for q in loop) / len(loop)))
		mesh += S.facing(Mesh().add([face.at(*q, h) for h in (-thick / 2, thick / 2) for q in loop], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]), lambda p, w=way: (p - c) * w)
	return mesh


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
