# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Solids and plates in the ship's own axes (x forward, y up, z starboard,
# metres), in plain numpy, so that the ship is built and laid over the photos
# without Blender (look.py). A Mesh holds faces of any number of corners, wound
# to face outward, each with its paint and whether it is drawn smooth.
import math

import numpy as np

UP = np.array([0.0, 1.0, 0.0])


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


class Mesh:
	def __init__(self):
		self.points, self.faces, self.paints, self.smooth = [], [], [], []

	def add(self, points, faces, paint="grey", smooth=False):
		# `paint` names every face's paint, or is a list, one a face
		first = len(self.points)
		self.points.extend(np.asarray(p, float) for p in points)
		self.faces.extend(tuple(first + i for i in f) for f in faces)
		self.paints.extend(paint if isinstance(paint, list) else [paint] * len(faces))
		self.smooth.extend(smooth if isinstance(smooth, list) else [smooth] * len(faces))
		return self

	def __iadd__(self, other):
		return self.add(other.points, other.faces, list(other.paints), list(other.smooth))

	def __add__(self, other):
		return Mesh().add(self.points, self.faces, list(self.paints), list(self.smooth)).__iadd__(other)

	def moved(self, turn=None, by=(0, 0, 0), about=(0, 0, 0)):
		# Turned by a 3x3 matrix about a point, then shifted
		out, about = Mesh(), np.asarray(about, float)
		turn = np.eye(3) if turn is None else np.asarray(turn, float)
		return out.add([turn @ (p - about) + about + np.asarray(by, float) for p in self.points], self.faces, list(self.paints), list(self.smooth))

	def mirrored(self):
		# The same to port: z reversed, and every face wound back; her side light turns red
		return Mesh().add([p * (1, 1, -1) for p in self.points], [f[::-1] for f in self.faces], ["port light" if p == "starboard light" else p for p in self.paints], list(self.smooth))

	def both(self):
		self.__iadd__(self.mirrored())
		return self

	def volume(self):
		total = 0.0
		for f in self.faces:
			a = self.points[f[0]]
			for i in range(1, len(f) - 1):
				total += a @ np.cross(self.points[f[i]], self.points[f[i + 1]])
		return total / 6

	def outward(self):
		# A closed piece turned to face out, by its signed volume
		if self.volume() < 0:
			self.faces = [f[::-1] for f in self.faces]
		return self

	def triangles(self):
		points, out, paints = np.array(self.points), [], []
		for f, paint in zip(self.faces, self.paints):
			for t in split(points[list(f)]):
				out.append([f[i] for i in t])
				paints.append(paint)
		return points, np.array(out, int).reshape(-1, 3), paints


def turn(axis, degrees):
	# The matrix that turns about an axis, by the right hand
	x, y, z = unit(axis)
	c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
	k = 1 - c
	return np.array([[c + x * x * k, x * y * k - z * s, x * z * k + y * s], [y * x * k + z * s, c + y * y * k, y * z * k - x * s], [z * x * k - y * s, z * y * k + x * s, c + z * z * k]])


def basis(normal, up=UP):
	# Two directions in a face, (right as seen from outside, up), and its normal
	n = unit(normal)
	if abs(n @ unit(up)) > 0.999:
		up = np.array([1.0, 0, 0])
	right = unit(np.cross(up, n))
	return right, np.cross(n, right), n


# --- polygons ---------------------------------------------------------------

def area(polygon):
	x, y = np.asarray(polygon, float).T
	return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) / 2)


def clip(polygon):
	# A simple polygon as triangles (indices), by ears
	p = [tuple(map(float, q)) for q in polygon]
	left = list(range(len(p)))
	if area(p) < 0:
		left.reverse()
	cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	out, stuck = [], 0
	while len(left) > 3 and stuck < len(left):
		best = None
		for i in range(len(left)):
			a, b, c = left[i - 1], left[i], left[(i + 1) % len(left)]
			A, B, C = p[a], p[b], p[c]
			turned = cross(A, B, C)
			if turned <= 1e-12:
				continue
			inside = False
			for q in left:
				Q = p[q]
				if q in (a, b, c) or Q in (A, B, C):
					continue
				if cross(A, B, Q) >= -1e-12 and cross(B, C, Q) >= -1e-12 and cross(C, A, Q) >= -1e-12:
					inside = True
					break
			if inside:
				continue
			longest = max(math.dist(A, B), math.dist(B, C), math.dist(C, A))
			quality = turned / (longest * longest)
			if best is None or quality > best[0]:
				best = (quality, i, (a, b, c))
			if quality > 0.4:
				break
		if best is None:
			# only corners of no area are left: drop one
			flat = next((i for i in range(len(left)) if abs(cross(p[left[i - 1]], p[left[i]], p[left[(i + 1) % len(left)]])) <= 1e-12), None)
			if flat is None:
				raise ValueError("a polygon that crosses itself")
			left.pop(flat)
			continue
		out.append(best[2])
		left.pop(best[1])
	if len(left) == 3 and cross(*(p[i] for i in left)) > 1e-12:
		out.append(tuple(left))
	return out


def pierced(outline, holes):
	# A polygon with holes as one list of 2D points and its triangles, wound
	# anticlockwise: each hole joined to the outline by a cut, then clipped
	outline = [tuple(map(float, q)) for q in outline]
	if area(outline) < 0:
		outline.reverse()
	points = list(outline)
	ring = list(range(len(outline)))
	loops = []
	for h in holes:
		h = [tuple(map(float, q)) for q in h]
		if area(h) > 0:
			h.reverse()
		loops.append(list(range(len(points), len(points) + len(h))))
		points += h
	loops.sort(key=lambda loop: -max(points[i][0] for i in loop))
	crosses = lambda a, b, c, d: (side(a, b, c) * side(a, b, d) < -1e-15) and (side(c, d, a) * side(c, d, b) < -1e-15)
	side = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	for k, loop in enumerate(loops):
		walls = [(ring[i - 1], ring[i]) for i in range(len(ring))] + [(other[i - 1], other[i]) for other in loops[k:] for i in range(len(other))]
		pairs = sorted((math.dist(points[a], points[b]), i, j) for i, a in enumerate(ring) for j, b in enumerate(loop))
		for _, i, j in pairs:
			a, b = points[ring[i]], points[loop[j]]
			if any(crosses(a, b, points[c], points[d]) for c, d in walls):
				continue
			# the cut leaves the ring's corner into the polygon, not out of it
			before, after = points[ring[i - 1]], points[ring[(i + 1) % len(ring)]]
			convex = side(before, a, after) > 0
			within = side(before, a, b) > 0 and side(a, after, b) > 0 if convex else not (side(before, a, b) <= 0 and side(a, after, b) <= 0)
			if within:
				ring = ring[:i + 1] + loop[j:] + loop[:j + 1] + ring[i:]
				break
		else:
			raise ValueError("a hole that cannot be joined to its outline")
	return points, [tuple(ring[i] for i in t) for t in clip([points[i] for i in ring])]


def split(corners):
	# A flat face's triangles, as indices into its corners
	if len(corners) == 3:
		return [(0, 1, 2)]
	n = sum(np.cross(corners[i] - corners[0], corners[(i + 1) % len(corners)] - corners[0]) for i in range(len(corners)))
	if np.linalg.norm(n) < 1e-12:
		return []
	right, up, _ = basis(n)
	flat = [(c @ right, c @ up) for c in corners]
	if len(corners) == 4:
		s = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if s(flat[0], flat[1], flat[2]) > 0 and s(flat[0], flat[2], flat[3]) > 0:
			return [(0, 1, 2), (0, 2, 3)]
		if s(flat[1], flat[2], flat[3]) > 0 and s(flat[1], flat[3], flat[0]) > 0:
			return [(1, 2, 3), (1, 3, 0)]
	return clip(flat)


def rounded(corners, radius, steps=4):
	# A convex outline (2D) with its corners rounded; one radius, or one a corner
	c = [np.asarray(q, float) for q in corners]
	radii = radius if isinstance(radius, (list, tuple)) else [radius] * len(c)
	out = []
	for i, (q, r) in enumerate(zip(c, radii)):
		a, b = unit(c[i - 1] - q), unit(c[(i + 1) % len(c)] - q)
		if r <= 0:
			out.append(q)
			continue
		half = math.acos(max(-1, min(1, a @ b))) / 2
		back = r / math.tan(half)
		middle = q + unit(a + b) * r / math.sin(half)
		s, e = q + a * back - middle, q + b * back - middle
		sweep = math.acos(max(-1, min(1, unit(s) @ unit(e))))
		way = 1 if s[0] * e[1] - s[1] * e[0] > 0 else -1
		for k in range(steps + 1):
			t = way * sweep * k / steps
			out.append(middle + np.array([s[0] * math.cos(t) - s[1] * math.sin(t), s[0] * math.sin(t) + s[1] * math.cos(t)]))
	return out


def inset(polygon, distance):
	# A convex outline drawn in by a distance (out, where it is negative)
	c = [np.asarray(q, float) for q in polygon]
	way = 1 if area(c) > 0 else -1
	out = []
	for i, q in enumerate(c):
		a, b = unit(q - c[i - 1]), unit(c[(i + 1) % len(c)] - q)
		na, nb = way * np.array([-a[1], a[0]]), way * np.array([-b[1], b[0]])
		m = na + nb
		out.append(q + m * distance / max(0.2, 1 + na @ nb))
	return out


def ellipse(rx, ry, segments=24, centre=(0, 0)):
	return [(centre[0] + rx * math.cos(2 * math.pi * k / segments), centre[1] + ry * math.sin(2 * math.pi * k / segments)) for k in range(segments)]


# --- solids -----------------------------------------------------------------

def arcs(outline):
	# Which sides of an outline shade as one curve: those of its rounded corners,
	# three or more as long as each other that turn alike, and the straight sides
	# such a corner runs into
	p = np.asarray(outline, float)
	n = len(p)
	side = np.roll(p, -1, 0) - p
	long_ = np.linalg.norm(side, axis=1)
	out = [False] * n
	if n < 6 or long_.min() < 1e-6:
		return out
	way = side / long_[:, None]
	turn = np.degrees(np.arccos(np.clip((np.roll(way, 1, 0) * way).sum(1), -1, 1)))   # at each side's first corner
	bends = (turn > 3) & (turn < 40)
	alike = lambda a, b: abs(a - b) < 0.02 * max(a, b)
	for i in range(n):
		j, k = (i + 1) % n, (i + 2) % n
		if bends[j] and bends[k] and alike(turn[j], turn[k]) and alike(long_[i], long_[j]) and alike(long_[j], long_[k]):
			for q in (i, j, k):
				out[q] = True
	curved = list(out)
	for i in range(n):
		out[i] = out[i] or (curved[i - 1] and bends[i]) or (curved[(i + 1) % n] and bends[(i + 1) % n])
	return out


def loft(loops, paint="grey", smooth=False, caps=(True, True), ends=None):
	# A solid through loops of as many corners each; `paint` may be a list,
	# one a side of the loop. `ends`: the caps' paints. A side on a rounded
	# corner shades as a curve whether `smooth` is asked for or not
	n = len(loops[0])
	assert n > 2, "a loop of two corners has no inside"
	round_ = [smooth] * n if smooth else arcs(max(loops, key=lambda loop: np.ptp(np.asarray(loop, float), axis=0).max()))
	points = [p for loop in loops for p in loop]
	faces, paints, marks = [], [], []
	for k in range(len(loops) - 1):
		for i in range(n):
			j = (i + 1) % n
			face = [k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i]
			# corners that coincide are one
			kept = [q for a, q in enumerate(face) if np.linalg.norm(np.subtract(points[q], points[face[a - 1]])) > 1e-6]
			if len(kept) > 2:
				faces.append(tuple(kept))
				paints.append(paint[i] if isinstance(paint, list) else paint)
				marks.append(round_[i])
	ends = ends or (paint[0] if isinstance(paint, list) else paint,) * 2
	if caps[0]:
		faces.append(tuple(range(n))[::-1])
		paints.append(ends[0])
		marks.append(False)
	if caps[1]:
		faces.append(tuple(range((len(loops) - 1) * n, len(loops) * n)))
		paints.append(ends[1])
		marks.append(False)
	mesh = Mesh().add(points, faces, paints, marks)
	return mesh.outward() if all(caps) else mesh


def prism(outline, bottom, top, upper=None, paint="grey", ends=None):
	# An outline in plan [(x, z)] stood between two heights; `upper`: its outline at the top
	return loft([[(x, bottom, z) for x, z in outline], [(x, top, z) for x, z in (upper or outline)]], paint, ends=ends)


def box(centre, sizes, axes=None, paint="grey", top=1.0):
	# Sizes along three axes (the ship's unless given); `top`: how much of the
	# first and third sizes is left at the second's far end
	axes = np.eye(3) if axes is None else np.asarray(axes, float)
	c, (a, b, d) = np.asarray(centre, float), np.asarray(sizes, float) / 2
	loop = lambda k, s: [c + axes[0] * u * a * s + axes[1] * k * b + axes[2] * v * d * s for u, v in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
	return loft([loop(-1, 1), loop(1, top)], paint)


def between(low, high, paint="grey"):
	low, high = np.asarray(low, float), np.asarray(high, float)
	return box((low + high) / 2, np.abs(high - low), paint=paint)


def tube(a, b, radius, end=None, segments=12, paint="grey", smooth=True, caps=(True, True), ends=None):
	# A round bar from a to b, tapering to `end`
	a, b = np.asarray(a, float), np.asarray(b, float)
	u, v, _ = basis(b - a, UP if abs(unit(b - a)[1]) < 0.9 else (1, 0, 0))
	ring = lambda c, r: [c + (u * math.cos(t) + v * math.sin(t)) * r for t in (2 * math.pi * (k + 0.5) / segments for k in range(segments))]
	return loft([ring(a, radius), ring(b, radius if end is None else end)], paint, smooth, caps, ends)


def lathe(centre, axis, profile, segments=24, paint="grey", smooth=True, start=None, phase=0.5):
	# A profile [(along, radius)] turned about an axis; a radius of 0 is a point.
	# `paint` may be a list, one a step of the profile
	c, n = np.asarray(centre, float), unit(axis)
	u, v, _ = basis(n, start if start is not None else (UP if abs(n[1]) < 0.9 else (1, 0, 0)))
	points, rows = [], []
	for along, r in profile:
		rows.append(len(points))
		if r < 1e-9:
			points.append(c + n * along)
		else:
			points += [c + n * along + (u * math.cos(t) + v * math.sin(t)) * r for t in (2 * math.pi * (k + phase) / segments for k in range(segments))]
	faces, paints, marks = [], [], []
	for k in range(len(profile) - 1):
		a, b = rows[k], rows[k + 1]
		tone = paint[k] if isinstance(paint, list) else paint
		for i in range(segments):
			j = (i + 1) % segments
			if profile[k][1] < 1e-9 and profile[k + 1][1] < 1e-9:
				continue
			if profile[k][1] < 1e-9:
				faces.append((a, b + j, b + i))
			elif profile[k + 1][1] < 1e-9:
				faces.append((a + i, a + j, b))
			else:
				faces.append((a + i, a + j, b + j, b + i))
			paints.append(tone)
			marks.append(smooth)
	tones = paint if isinstance(paint, list) else [paint] * max(1, len(profile) - 1)
	if profile[0][1] >= 1e-9:
		faces.append(tuple(range(rows[0], rows[0] + segments))[::-1])
		paints.append(tones[0])
		marks.append(False)
	if profile[-1][1] >= 1e-9:
		faces.append(tuple(range(rows[-1], rows[-1] + segments)))
		paints.append(tones[-1])
		marks.append(False)
	return Mesh().add(points, faces, paints, marks).outward()


def dome(centre, radius, foot, paint="radome", segments=32, neck=None, base=None):
	# A ball on a skirt down to `foot` (its height), as a satellite aerial's
	# cover; `neck`: the skirt's radius; `base`: a plinth (radius, height)
	c = np.asarray(centre, float)
	neck = neck or radius * 0.9
	low = -math.acos(min(1.0, neck / radius))
	arc = [(radius * math.sin(t), radius * math.cos(t)) for t in np.linspace(low, math.pi / 2, 14)]
	arc[-1] = (radius, 0)
	profile = [(foot - c[1], neck)] + arc
	mesh = lathe(c, UP, profile, segments, paint)
	if base:
		mesh += lathe((c[0], foot, c[2]), UP, [(0, base[0]), (base[1], base[0])], segments, "grey", smooth=True)
	return mesh


def sweep(path, radius, segments=8, paint="grey", smooth=True):
	# A round bar along a path, mitred at its corners: the ring's own directions
	# turn with each bend, and at a corner it is carried along the bar onto the mitre
	path = [np.asarray(p, float) for p in path]
	ways = [unit(b - a) for a, b in zip(path, path[1:])]
	u = basis(ways[0], UP if abs(ways[0][1]) < 0.9 else (1, 0, 0))[0]
	loops = []
	for i, p in enumerate(path):
		before, after = ways[max(0, i - 1)], ways[min(i, len(ways) - 1)]
		v, mitre = np.cross(before, u), unit(before + after)
		ring = []
		for k in range(segments):
			a = 2 * math.pi * (k + 0.5) / segments
			d = (u * math.cos(a) + v * math.sin(a)) * radius
			ring.append(p + d - before * (d @ mitre) / max(0.3, before @ mitre))
		loops.append(ring)
		axis = np.cross(before, after)
		if np.linalg.norm(axis) > 1e-9:
			angle, axis = math.atan2(np.linalg.norm(axis), before @ after), unit(axis)
			u = u * math.cos(angle) + np.cross(axis, u) * math.sin(angle) + axis * (axis @ u) * (1 - math.cos(angle))
	return loft(loops, paint, smooth)


def plate(corners, outward, proud=0.02, sunk=0.02, paint="grey", edge=None):
	# A flat outline (3D) as a plate, its face `proud` of the outline and its back `sunk` behind it
	n = unit(outward)
	mesh = loft([[np.asarray(c, float) - n * sunk for c in corners], [np.asarray(c, float) + n * proud for c in corners]], edge or paint)
	mesh.paints[-2] = edge or paint
	mesh.paints[-1] = paint
	return mesh


def raised(corners, outward, proud, bevel, sunk=0.03, paint="grey", edge="grey"):
	# A panel standing off its face with bevelled edges (a radar face's cover)
	right, up, n = basis(outward)
	c = [np.asarray(q, float) for q in corners]
	origin = c[0]
	flat = [((q - origin) @ right, (q - origin) @ up) for q in c]
	inner = inset(flat, bevel)
	back = lambda polygon, height: [origin + right * x + up * y + n * height for x, y in polygon]
	mesh = loft([back(flat, -sunk), back(flat, proud * 0.45), back(inner, proud)], edge)
	for i, f in enumerate(mesh.faces):
		if len(f) == len(c) and all(abs((mesh.points[k] - origin) @ n - proud) < 1e-6 for k in f):
			mesh.paints[i] = paint
	return mesh


class Face:
	# A flat face to lay things on: an origin on it, and coordinates (u to the
	# right as seen from outside, v up along the face) with heights off it
	def __init__(self, origin, normal, up=UP):
		self.origin = np.asarray(origin, float)
		self.right, self.up, self.normal = basis(normal, up)

	def at(self, u, v, height=0.0):
		return self.origin + self.right * u + self.up * v + self.normal * height

	def flat(self, point):
		d = np.asarray(point, float) - self.origin
		return float(d @ self.right), float(d @ self.up)

	def sheet(self, outline, holes=(), paint="grey", height=0.0):
		# An open face with holes through it
		points, triangles = pierced(outline, holes)
		return Mesh().add([self.at(x, y, height) for x, y in points], triangles, paint)

	def slab(self, outline, proud=0.02, sunk=0.02, paint="grey", edge=None):
		if area(outline) < 0:
			outline = list(outline)[::-1]
		return plate([self.at(x, y) for x, y in outline], self.normal, proud, sunk, paint, edge)

	def ring(self, outer, inner, proud, sunk=0.02, paint="grey", smooth=False):
		# A frame round an opening: both outlines with as many corners
		if area(outer) < 0:
			outer = list(outer)[::-1]
		if area(inner) < 0:
			inner = list(inner)[::-1]
		loops = [[self.at(x, y, h) for x, y in outline] for outline, h in ((outer, -sunk), (outer, proud), (inner, proud), (inner, -sunk))]
		n, mesh = len(outer), Mesh()
		faces = [(k * n + i, k * n + (i + 1) % n, ((k + 1) % 4) * n + (i + 1) % n, ((k + 1) % 4) * n + i) for k in range(4) for i in range(n)]
		walls = [arcs(outer), [False] * n, arcs(inner), [False] * n]
		return mesh.add([p for loop in loops for p in loop], faces, paint, smooth or [w for wall in walls for w in wall]).outward()

	def recess(self, outline, depth, wall="grey", back="dark"):
		# The inside of an opening: its walls and its back, facing in
		if area(outline) < 0:
			outline = list(outline)[::-1]
		n = len(outline)
		points = [self.at(x, y, h) for h in (0.0, -depth) for x, y in outline]
		faces = [(n + i, n + (i + 1) % n, (i + 1) % n, i)[::-1] for i in range(n)]
		return Mesh().add(points, faces, wall, arcs(outline)).add([self.at(x, y, -depth) for x, y in outline], [tuple(range(n))], back)


def rectangle(u0, v0, u1, v1, radius=0.0, steps=4):
	u0, u1, v0, v1 = min(u0, u1), max(u0, u1), min(v0, v1), max(v0, v1)
	corners = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
	return rounded(corners, radius, steps) if radius else [np.array(c, float) for c in corners]


# --- lines ------------------------------------------------------------------

def monotone(knots):
	# A curve through [(x, value...)] that never overshoots (Fritsch-Carlson),
	# held level past its ends
	k = np.array(sorted(knots), float)
	x, y = k[:, 0], k[:, 1:]
	h = np.diff(x)[:, None]
	d = np.diff(y, axis=0) / h
	m = np.zeros_like(y)
	if len(x) > 2:
		w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
		same = d[:-1] * d[1:] > 0
		with np.errstate(divide="ignore", invalid="ignore"):
			m[1:-1] = np.where(same, (w1 + w2) / (w1 / d[:-1] + w2 / d[1:]), 0)
	m[0], m[-1] = d[0], d[-1]

	def value(q):
		q = np.clip(q, x[0], x[-1])
		i = int(np.clip(np.searchsorted(x, q) - 1, 0, len(x) - 2))
		s, t = x[i + 1] - x[i], (q - x[i]) / (x[i + 1] - x[i])
		out = y[i] * (1 + 2 * t) * (1 - t) ** 2 + m[i] * s * t * (1 - t) ** 2 + y[i + 1] * t * t * (3 - 2 * t) + m[i + 1] * s * t * t * (t - 1)
		return out if len(out) > 1 else float(out[0])
	return value


def faired(knots, slack, held=(), step=1.0):
	# Points [(x, value...)] on the smoothest line that stays within about
	# `slack` of them, passing through those at the xs in `held`: least third
	# difference on an even grid, the points weighed against it until their
	# mean miss is the slack
	k = np.array(sorted(knots), float)
	x, y = k[:, 0], k[:, 1:]
	grid = np.linspace(x[0], x[-1], max(8, int(round((x[-1] - x[0]) / step))) + 1)
	h = grid[1] - grid[0]
	A = np.zeros((len(x), len(grid)))
	for r, q in enumerate(x):
		i = min(int((q - grid[0]) / h), len(grid) - 2)
		t = (q - grid[i]) / h
		A[r, i], A[r, i + 1] = 1 - t, t
	W = np.array([1e4 if any(abs(q - v) < 1e-6 for v in held) else 1.0 for q in x])
	D = np.diff(np.eye(len(grid)), 3, axis=0) / h ** 2.5
	left, right = -3.0, 8.0
	for _ in range(30):
		weight = 10 ** ((left + right) / 2)
		g = np.linalg.solve(A.T @ (A * W[:, None]) + weight * D.T @ D + 1e-9 * np.eye(len(grid)), A.T @ (y * W[:, None]))
		miss = math.sqrt(np.mean(np.sum((A @ g - y) ** 2, 1)))
		left, right = ((left + right) / 2, right) if miss < slack else (left, (left + right) / 2)
	return [(float(a), *map(float, b)) for a, b in zip(grid, g)]


def rail(path, height=1.0, bars=(0.33, 0.66, 1.0), spacing=1.5, radius=0.011, lean=(0, 0, 0), paint="rail", closed=False, post=0.0235):
	# A railing along a deck edge: posts square to it and thin wires from end to
	# end
	path = [np.asarray(p, float) for p in path]
	if closed:
		path = path + [path[0]]
	top = UP * height + np.asarray(lean, float)
	mesh = Mesh()
	for b in bars:
		mesh += sweep([p + top * b for p in path], radius if b == bars[-1] else radius * 0.75, 6, paint)
	for i, (a, b) in enumerate(zip(path, path[1:])):
		count = max(1, int(round(np.linalg.norm(b - a) / spacing)))
		for k in range(count + (1 if i == len(path) - 2 and not closed else 0)):
			p = a + (b - a) * k / count
			mesh += tube(p - UP * 0.02, p + top, post, segments=6, paint=paint)
	return mesh


def opened(mesh, outline, deep=None, paints=("grey", "dark")):
	# A hole cut through an open skin where a convex outline [(x, y)] is seen from
	# abeam. `deep`: how far the recess behind it runs, a way; (0, 0, 0) runs it to
	# the middle of the ship; None leaves the bare hole. paints: its walls, its back
	line = [np.asarray(p, float) for p in (outline if area(outline) > 0 else outline[::-1])]
	edges = [(a, unit(b - a)) for a, b in zip(line, line[1:] + line[:1])]
	low, high = np.min(line, axis=0), np.max(line, axis=0)
	far = lambda p, e: float(e[1][0] * (p[1] - e[0][1]) - e[1][1] * (p[0] - e[0][0]))   # above nought within

	def part(face, e, sign):
		out = []
		for a, b in zip(face, face[1:] + face[:1]):
			p, q = far(a, e) * sign, far(b, e) * sign
			if p >= 0:
				out.append(a)
			if p * q < 0:
				first, last = (a, b) if tuple(a) < tuple(b) else (b, a)   # alike from both sides of an edge
				p, q = abs(far(first, e)), abs(far(last, e))
				out.append(first + (last - first) * (p / (p + q)))
		return out
	made, walls, back = Mesh(), Mesh(), Mesh()
	place = lambda p: np.array([p[0], p[1], 0.0]) if not np.any(deep) else p + np.asarray(deep, float)
	middle = np.array([*np.mean(line, axis=0), 0.0])
	for f, paint, smooth in zip(mesh.faces, mesh.paints, mesh.smooth):
		points = np.array([mesh.points[i] for i in f])
		if (points[:, :2].max(axis=0) <= low).any() or (points[:, :2].min(axis=0) >= high).any():
			made.add(points, [tuple(range(len(f)))], paint, smooth)
			continue
		whole_, rest_ = [], []
		for t in split(points):
			rest = [points[i] for i in t]
			for e in edges:
				out = part(rest, e, -1)
				if len(out) > 2 and np.linalg.norm(_across(out)) > 1e-9:
					whole_.append(out)
				rest = part(rest, e, 1)
				if len(rest) < 3:
					break
			if len(rest) > 2 and np.linalg.norm(_across(rest)) > 1e-9:
				rest_.append(rest)
		if not rest_:
			made.add(points, [tuple(range(len(f)))], paint, smooth)
			continue
		for piece in whole_:
			made.add(piece, [tuple(range(len(piece)))], paint, smooth)
		if deep is None:
			continue
		for piece in rest_:
			if np.any(deep):
				back.add([place(p) for p in piece], [tuple(range(len(piece)))], paints[1])
			for a, b in zip(piece, piece[1:] + piece[:1]):
				if any(abs(far(a, e)) < 1e-7 and abs(far(b, e)) < 1e-7 for e in edges) and np.linalg.norm(b - a) > 1e-6:
					q = [a, b, place(b), place(a)]
					n = _across(q)
					inward = np.append(middle[:2] - (a + b)[:2] / 2, 0)
					walls.add(q if n @ inward > 0 else q[::-1], [(0, 1, 2, 3)], paints[0])
	return made + walls + back


def _across(points):
	return sum(np.cross(points[k] - points[0], points[k + 1] - points[0]) for k in range(1, len(points) - 1))
