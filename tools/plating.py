# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The kinds of part a plated ship is made of, as plain meshes and without Blender: closed bodies, panels, bars, boxes, turned parts, railings,
# pipes and nets, each from a dictionary a ship's facts.json holds, the holes cut through them, and the joints that move them. A part is a Mesh:
# name, node, points [x, y, z] in the ship's frame (x forward, y up from the water, z starboard, metres) and faces, each wound anticlockwise seen
# from outside, with a paint each. The Fujian's and the Prince of Wales's shape.py build on it.
import math



class Mesh:
	# bend: how far, in degrees, the faces of a round part turn from each other and still shade as one; 0 for flat plate
	def __init__(self, name, node="hull", bend=0):
		self.name, self.node, self.bend, self.points, self.faces, self.paints = name, node, bend, [], [], []

	def add(self, points):
		start = len(self.points)
		self.points += [tuple(p) for p in points]
		return list(range(start, start + len(points)))

	def face(self, corners, paint):
		# corners that share a place count once; a face of fewer than three places is left out
		seen = []
		for c in corners:
			if not seen or self.points[seen[-1]] != self.points[c]:
				seen.append(c)
		if len(seen) > 1 and self.points[seen[0]] == self.points[seen[-1]]:
			seen.pop()
		if len(seen) > 2:
			self.faces.append(seen)
			self.paints.append(paint)

	def strip(self, a, b, paint, flip=False):
		# the band between two rows of as many points
		for i in range(len(a) - 1):
			quad = [a[i], a[i + 1], b[i + 1], b[i]]
			self.face(quad[::-1] if flip else quad, paint(i) if callable(paint) else paint)


class Knife:
	# cuts a mesh's faces by planes: an edge met twice is cut at one shared point, so two faces that share it still meet
	def __init__(self, mesh):
		self.mesh, self.made = mesh, {}

	def halves(self, face, side):
		# the part of a face where side(point) is negative or nothing, then the part where it is positive
		points, parts = self.mesh.points, ([], [])
		at = [side(points[c]) for c in face]
		at = [0.0 if abs(v) < 1e-7 else v for v in at]
		if max(at) <= 0:
			return face, None
		if min(at) >= 0:
			return None, face
		for (c, v), (d, w) in zip(zip(face, at), zip(face[1:] + face[:1], at[1:] + at[:1])):
			for part, keep in zip(parts, (v <= 0, v >= 0)):
				if keep:
					part.append(c)
			if v * w < 0:
				key = (min(c, d), max(c, d))
				a, b, p, q = (points[c], points[d], v, w) if c < d else (points[d], points[c], w, v)
				share = p / (p - q)
				found = next((n for s, n in self.made.get(key, []) if abs(s - share) < 1e-7), None)
				if found is None:
					found = self.mesh.add([[m + (n - m) * share for m, n in zip(a, b)]])[0]
					self.made.setdefault(key, []).append((share, found))
				parts[0].append(found)
				parts[1].append(found)
		return parts

	def joined(self):
		# faces beside a cut take its new points into their edges
		def along(a, b):
			split = self.made.get((min(a, b), max(a, b)))
			if not split:
				return [a]
			row = [n for _, n in sorted(split, reverse=a > b)]
			return [c for p, q in zip([a, *row], [*row, b]) for c in along(p, q)]

		self.mesh.faces = [[c for a, b in zip(face, face[1:] + face[:1]) for c in along(a, b)] for face in self.mesh.faces]


def dipped(mesh, height):
	# red below a height, whatever each face's paint was
	knife, faces, paints = Knife(mesh), [], []
	for face in mesh.faces:
		for part, paint in zip(knife.halves(face, lambda p: p[1] - height), ("red", "grey")):
			if part and len(part) > 2:
				faces.append(part)
				paints.append(paint)
	mesh.faces, mesh.paints = faces, paints
	return mesh


def frame(normal):
	# two directions across a normal, turned so that across x up = normal
	across = unit(cross((0, 1, 0), normal)) if abs(normal[1]) < 0.9 else unit(cross((1, 0, 0), normal))
	return across, cross(normal, across)


def pierce(bodies, name, outline, normal, depth, lift=0.4, paint="black", side="grey", lined=None, floor=None, node="hull"):
	# cuts a hole through every body an outline meets, looking along -normal, from `lift` outside the outline to `depth` inside it, and
	# returns the recess behind it: walls from each cut edge down to a flat back. the outline is convex. lined: the bodies the walls hang from
	u, v = frame(normal)
	dot = lambda a, b: sum(p * q for p, q in zip(a, b))
	middle = [sum(c[i] for c in outline) / len(outline) for i in range(3)]
	base, flat = dot(middle, normal), [(dot(c, u), dot(c, v)) for c in outline]
	if sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(flat, flat[1:] + flat[:1])) < 0:
		flat = flat[::-1]
	edges = [((b[1] - a[1]) / math.dist(a, b), (a[0] - b[0]) / math.dist(a, b), a) for a, b in zip(flat, flat[1:] + flat[:1]) if math.dist(a, b) > 1e-6]
	low, high = [min(p[i] for p in flat) for i in (0, 1)], [max(p[i] for p in flat) for i in (0, 1)]
	recess, cut = Mesh(name, node), 0
	for mesh in bodies:
		spots = [(dot(p, u), dot(p, v), dot(p, normal) - base) for p in mesh.points]
		if not any(low[0] - 60 < p[0] < high[0] + 60 for p in spots):
			continue
		knife, faces, paints, gone = Knife(mesh), [], [], []
		for face, colour in zip(mesh.faces, mesh.paints):
			at = [spots[c] for c in face]
			if any(max(p[i] for p in at) <= low[i] or min(p[i] for p in at) >= high[i] for i in (0, 1)) or max(p[2] for p in at) < -depth or min(p[2] for p in at) > lift:
				faces.append(face)
				paints.append(colour)
				continue
			whole, kept, lost = [face] if len(face) < 5 else [[face[i] for i in t] for t in triangles([mesh.points[c] for c in face])], [], []
			for part in whole:
				for a, b, start in edges:
					inside, outside = knife.halves(part, lambda p: (dot(p, u) - start[0]) * a + (dot(p, v) - start[1]) * b)
					if outside and len(outside) > 2:
						kept.append(outside)
					part = inside
					if not part or len(part) < 3:
						break
				else:
					deep = sum(dot(mesh.points[c], normal) for c in part) / len(part) - base
					(lost if -depth <= deep <= lift else kept).append(part)
			if not lost:
				kept = [face]
			gone += lost
			faces += kept
			paints += [colour] * len(kept)
		if not gone:
			continue
		mesh.faces, mesh.paints = faces, paints
		knife.joined()
		cut += len(gone)
		if lined is not None and mesh.name not in lined:
			continue
		rim, places = {}, {}

		def sunk(c):
			p = mesh.points[c]
			by = dot(p, normal) - base + depth
			return [m - n * by for m, n in zip(p, normal)]

		for part in gone:
			# only the skin that faces out carries walls and a back
			ways = [0.0, 0.0, 0.0]
			for a, b in zip(part, part[1:] + part[:1]):
				ways = [w + c for w, c in zip(ways, cross(mesh.points[a], mesh.points[b]))]
			if dot(ways, normal) <= 0:
				continue
			for c in part:
				if c not in places:
					places[c] = recess.add([mesh.points[c], sunk(c)])
			recess.face([places[c][1] for c in part], paint)
			for a, b in zip(part, part[1:] + part[:1]):
				rim[(a, b)] = True
		for a, b in rim:
			if (b, a) not in rim:
				level = cross([q - p for p, q in zip(mesh.points[a], mesh.points[b])], [-n for n in normal])
				recess.face([places[a][0], places[b][0], places[b][1], places[a][1]], floor if floor and level[1] > 0.8 * math.dist(mesh.points[a], mesh.points[b]) else side)
	if not cut:
		raise ValueError(f"{name} meets no skin")
	return recess


def triangles(corners):
	# the triangles of a flat face given by its corners in order, concave or not, as places in that list
	n = len(corners)
	if n == 3:
		return [(0, 1, 2)]
	normal = [0.0, 0.0, 0.0]
	for a, b in zip(corners, corners[1:] + corners[:1]):
		for k in range(3):
			i, j = (k + 1) % 3, (k + 2) % 3
			normal[k] += (a[i] - b[i]) * (a[j] + b[j])
	k = max(range(3), key=lambda i: abs(normal[i]))
	i, j = ((k + 1) % 3, (k + 2) % 3) if normal[k] > 0 else ((k + 2) % 3, (k + 1) % 3)
	flat = [(c[i], c[j]) for c in corners]

	def turn(a, b, c):
		return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

	left, out = list(range(n)), []
	while len(left) > 3:
		best = None
		for at in range(len(left)):
			a, b, c = left[at - 1], left[at], left[(at + 1) % len(left)]
			size = turn(flat[a], flat[b], flat[c])
			if size <= 1e-9:
				continue
			if any(q not in (a, b, c) and turn(flat[a], flat[b], flat[q]) >= 0 and turn(flat[b], flat[c], flat[q]) >= 0 and turn(flat[c], flat[a], flat[q]) >= 0 for q in left):
				continue
			sides = [((flat[p][0] - flat[q][0]) ** 2 + (flat[p][1] - flat[q][1]) ** 2) for p, q in ((a, b), (b, c), (c, a))]
			score = size / max(sides)
			if best is None or score > best[0]:
				best = (score, at)
		at = best[1] if best else min(range(len(left)), key=lambda q: abs(turn(flat[left[q - 1]], flat[left[q]], flat[left[(q + 1) % len(left)]])))
		out.append((left[at - 1], left[at], left[(at + 1) % len(left)]))
		left.pop(at)
	return out + [tuple(left)]


def volume(mesh):
	# six times the volume the faces close, positive when they are wound outward
	total = 0.0
	for face in mesh.faces:
		for i, j, k in triangles([mesh.points[p] for p in face]):
			a, b, c = (mesh.points[face[p]] for p in (i, j, k))
			total += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
	return total


def bent(ring):
	# the turn at an outline's corners if it stands for a round one: twelve corners or more, none sharp, its sides much of a length
	n = len(ring)
	sides = [[b - a for a, b in zip(ring[i], ring[(i + 1) % n])] for i in range(n)]
	longs = [math.sqrt(sum(v * v for v in s)) for s in sides]
	if n < 12 or min(longs) < max(longs) / 4:
		return 0
	turns = [math.degrees(math.acos(max(-1, min(1, sum(a * b for a, b in zip(sides[i - 1], sides[i])) / longs[i - 1] / longs[i])))) for i in range(n)]
	return max(turns) + 1 if max(turns) < 36 else 0


def solid(entry):
	# a closed body: its outlines joined corner to corner, a cap at each end, wound outward
	mesh = Mesh(entry["name"], entry.get("node", "hull"), entry.get("bend", bent(entry["rings"][0])))
	rows = [mesh.add(ring) for ring in entry["rings"]]
	paint = entry["faces"].__getitem__ if "faces" in entry else entry["paint"]   # one for each side, from its first corner to the next
	for a, b in zip(rows, rows[1:]):
		mesh.strip(a + a[:1], b + b[:1], paint)
	if entry.get("loop"):
		mesh.strip(rows[-1] + rows[-1][:1], rows[0] + rows[0][:1], paint)
	else:
		mesh.face(rows[0][::-1], entry["caps"][0])
		mesh.face(rows[-1], entry["caps"][1])
	return outward(mesh)


def cross(a, b):
	return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
	size = sum(v * v for v in a) ** 0.5
	return tuple(v / size for v in a)


def outward(mesh):
	if volume(mesh) < 0:
		mesh.faces = [face[::-1] for face in mesh.faces]
	return mesh


def spread(corners, normal, by):
	# a flat outline moved outward by a distance in its own plane, its corners mitred
	out, n = [], len(corners)
	edges = [unit(cross([b - a for a, b in zip(corners[i], corners[(i + 1) % n])], normal)) for i in range(n)]
	for i in range(n):
		a, b = edges[i - 1], edges[i]
		share = 1 + sum(p * q for p, q in zip(a, b))
		out.append(tuple(c + by * (p + q) / max(share, 0.3) for c, p, q in zip(corners[i], a, b)))
	return out


def rounded(corners, radius, steps=4):
	# a flat four-cornered outline with its corners rounded
	out, n = [], len(corners)
	for i in range(n):
		p, a, b = corners[i], corners[i - 1], corners[(i + 1) % n]
		u, v = unit([q - s for q, s in zip(a, p)]), unit([q - s for q, s in zip(b, p)])
		for k in range(steps + 1):
			w = math.pi / 2 * k / steps
			out.append(tuple(c + radius * ((1 - math.sin(w)) * e + (1 - math.cos(w)) * f) for c, e, f in zip(p, u, v)))
	return out


def panel(entry, middle):
	# a flat piece on a wall, seen from the side away from the middle: a face alone, a plate standing `thick` off the wall, a face inside
	# a raised frame (its width and height), or any of them with rounded corners. a face with a grid is parted by bars into so many panes
	# across and up; in an opening the upright ones stand back against its floor
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	corners = [tuple(c) for c in entry["corners"]]
	centre = [sum(c[i] for c in corners) / len(corners) for i in range(3)]
	arms = [[a - b for a, b in zip(c, centre)] for c in corners]
	normal = unit([sum(v) for v in zip(*(cross(a, b) for a, b in zip(arms, arms[1:] + arms[:1])))])
	facing = entry.get("out") or [c - m for c, m in zip(centre, middle)]
	if (normal[1] if entry.get("up") else sum(n * f for n, f in zip(normal, facing))) < 0:
		corners, normal = corners[::-1], tuple(-n for n in normal)
	quad = corners
	if entry.get("round"):
		corners = rounded(corners, entry["round"])
	paint, thick, deep = entry["paint"], entry.get("thick", 0), entry.get("deep", 0.02)   # deep: how far its back lies within the wall

	def off(points, by):
		return mesh.add([[c + n * by for c, n in zip(p, normal)] for p in points])

	if entry.get("cut"):
		mesh.hole = (corners, normal)
		thick = 0
	else:
		front = off(corners, thick)
		mesh.face(front, paint)
	if thick:
		back = off(corners, -deep)
		mesh.strip(back + back[:1], front + front[:1], entry.get("edge", "grey"))
	if entry.get("frame"):
		width, height = entry["frame"]
		outer = spread(corners, normal, width)
		rows = [off(outer, -deep), off(outer, height), off(corners, height), off(corners, -0.05)]
		for a, b in zip(rows, rows[1:]):
			mesh.strip(a + a[:1], b + b[:1], entry.get("rim", "grey"))
	if entry.get("grid"):
		wide, deep = entry.get("bars", (0.05, 0.02))
		between = lambda a, b, t: [p + (q - p) * t for p, q in zip(a, b)]
		sides = ((quad[0], quad[1], quad[3], quad[2]), (quad[0], quad[3], quad[1], quad[2]))
		if abs(quad[1][1] - quad[0][1]) > math.dist(quad[0], quad[1]) * 0.7:   # the first side runs up: the panes across lie along the second
			sides = sides[::-1]
		for count, (a, b, c, d), foot in zip(entry["grid"], sides, (-entry.get("cut", 0), 0)):
			for k in range(1, count):
				ends = between(a, b, k / count), between(c, d, k / count)
				over = [w * wide / 2 for w in cross(normal, unit([q - p for p, q in zip(*ends)]))]
				rows = [mesh.add([[p + s * o + n * h for p, o, n in zip(end, over, normal)] for s, h in ((-1, thick + foot - 0.01), (-1, thick + foot + deep), (1, thick + foot + deep), (1, thick + foot - 0.01))]) for end in ends]
				mesh.strip(rows[1], rows[0], "louvre" if foot else entry.get("rim", "grey"))
	return mesh


def around(radius, sag=0.004):
	# how many sides a round part takes for its flats to stand no more than `sag` metres inside the circle, in fours
	return max(8, 4 * math.ceil(math.pi / math.acos(1 - min(sag / max(radius, 1e-6), 0.5)) / 4))


def eased(entry, sides):
	# how far a turned body's faces may turn from one another and still be shaded as one curve: a step round it, and with `round` each turn up its profile
	# of no more degrees than that, so a dome is not lit in bands while its sharper shoulders stay sharp
	ways = [math.degrees(math.atan2(d[1] - c[1], d[0] - c[0])) for c, d in zip(entry["profile"], entry["profile"][1:])]
	return max([360 / sides] + [abs(a - b) for a, b in zip(ways, ways[1:]) if abs(a - b) <= entry.get("round", 0)]) + 1


def turned(entry, sides=None):
	# a body turned about an upright axis: a profile of [height, radius] from its foot up
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	largest = max(r for _, r in entry["profile"])
	sides = sides or (around(largest) if largest > 0.06 else 6)
	mesh.bend = eased(entry, sides)
	x, z = entry["centre"]
	rows = [mesh.add([(x + r * math.cos(2 * math.pi * k / sides), y, z + r * math.sin(2 * math.pi * k / sides)) for k in range(sides)]) for y, r in entry["profile"]]
	for a, b in zip(rows, rows[1:]):
		mesh.strip(a + a[:1], b + b[:1], entry["paint"])
	mesh.face(rows[0][::-1], entry["paint"])
	mesh.face(rows[-1], entry["paint"])
	return outward(mesh)


def bar(entry):
	# a straight square member between two points
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	a, b, half = entry["from"], entry["to"], entry["size"] / 2
	along = unit([q - p for p, q in zip(a, b)])
	side = unit(cross(along, (0, 1, 0) if abs(along[1]) < 0.9 else (1, 0, 0)))
	over = cross(side, along)
	rows = [mesh.add([[p + half * (s * u + o * v) for p, s, o in zip(end, side, over)] for u, v in ((1, 1), (1, -1), (-1, -1), (-1, 1))]) for end in (a, b)]
	mesh.strip(rows[0] + rows[0][:1], rows[1] + rows[1][:1], entry["paint"])
	mesh.face(rows[0][::-1], entry["paint"])
	mesh.face(rows[1], entry["paint"])
	return outward(mesh)


def box(entry):
	# a block by its centre and its size along x, y and z, turned about the upright by degrees
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	(x, y, z), (a, b, c), t = entry["centre"], entry["size"], math.radians(entry.get("turn", 0))
	rows = [mesh.add([(x + u * a / 2 * math.cos(t) - v * c / 2 * math.sin(t), y + w * b / 2, z + u * a / 2 * math.sin(t) + v * c / 2 * math.cos(t)) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) for w in (-1, 1)]
	mesh.strip(rows[0] + rows[0][:1], rows[1] + rows[1][:1], entry["paint"])
	mesh.face(rows[0][::-1], entry["paint"])
	mesh.face(rows[1], entry["paint"])
	return outward(mesh)


def lathe(entry):
	# a body turned about any axis: a profile of [distance along it, radius] from its foot
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	axis = unit(entry["axis"])
	side = unit(cross(axis, (0, 1, 0) if abs(axis[1]) < 0.9 else (1, 0, 0)))
	over = cross(side, axis)
	largest = max(r for _, r in entry["profile"])
	sides = around(largest)
	mesh.bend = eased(entry, sides)
	rows = []
	for along, radius in entry["profile"]:
		turns = [(math.cos(2 * math.pi * k / sides) * radius, math.sin(2 * math.pi * k / sides) * radius) for k in range(sides)]
		rows.append(mesh.add([[c + along * a + u * s + v * o for c, a, s, o in zip(entry["foot"], axis, side, over)] for u, v in turns]))
	for a, b in zip(rows, rows[1:]):
		mesh.strip(a + a[:1], b + b[:1], entry["paint"])
	mesh.face(rows[0][::-1], entry["paint"])
	mesh.face(rows[-1], entry.get("face", entry["paint"]))
	return outward(mesh)


def wedge(entry):
	# a triangular bracket: three corners and a thickness across them
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	a, b, c = entry["corners"]
	across = [v * entry["thick"] / 2 for v in unit(cross([q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]))]
	rows = [mesh.add([[p + s * n for p, n in zip(q, across)] for q in (a, b, c)]) for s in (-1, 1)]
	mesh.strip(rows[0] + rows[0][:1], rows[1] + rows[1][:1], entry["paint"])
	mesh.face(rows[0][::-1], entry["paint"])
	mesh.face(rows[1], entry["paint"])
	return outward(mesh)


RAIL, POST = 0.045, 0.05


def tube(mesh, path, size, paint, closed=False):
	# a square bar along a path as one piece: its four edges run on from each stretch to the next, cut off by the plane that halves the corner, so
	# it neither twists nor thins whichever way the path turns
	n = len(path)
	runs = [unit([b - a for a, b in zip(path[i], path[(i + 1) % n])]) for i in range(n if closed else n - 1)]
	level = next((r for r in runs if abs(r[1]) < 0.95), (0, 0, 1)) if abs(runs[0][1]) >= 0.95 else runs[0]
	side = cross(level, (0, 1, 0))
	side = unit([s - r * sum(a * b for a, b in zip(side, runs[0])) for s, r in zip(side, runs[0])])
	over = cross(side, runs[0])
	edges = [[p + size / 2 * (s * u + o * v) for p, s, o in zip(path[0], side, over)] for u, v in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
	rows = []
	for i, point in enumerate(path):
		before = runs[i - 1] if closed or i else runs[0]
		after = runs[i] if closed or i < n - 1 else runs[-1]
		along = unit([a + b for a, b in zip(before, after)])
		run = before if i else after
		# each edge run on to level with the corner, then what it lacks of the corner's plane; at a sharp corner the drawn point stops short of it
		share = sum(a * b for a, b in zip(along, run))
		edges = [[q + r * far for q, r in zip(edge, run)] for edge in edges for far in [sum(r * (p - q) for r, p, q in zip(run, point, edge))]]
		short = [sum(a * (p - q) for a, p, q in zip(along, point, edge)) for edge in edges]
		rows.append(mesh.add([tuple(q + r * far / max(0.35, share) for q, r in zip(edge, run)) for edge, far in zip(edges, short)]))
		edges = [[q + r * far / max(0.02, share) for q, r in zip(edge, run)] for edge, far in zip(edges, short)]
	for a, b in zip(rows, rows[1:] + (rows[:1] if closed else [])):
		mesh.strip(a + a[:1], b + b[:1], paint)
	if not closed:
		mesh.face(rows[0][::-1], paint)
		mesh.face(rows[-1], paint)


def rail(entry):
	# a railing along a line of floor points: its bars at the heights given, posts at every corner and evenly between
	mesh = Mesh(entry["name"], entry.get("node", "island"))
	path, closed, paint = [tuple(p) for p in entry["path"]], entry.get("closed", False), entry.get("paint", "rail")
	top = max(entry["bars"])
	for height in entry["bars"]:
		tube(mesh, [(x, y + height, z) for x, y, z in path], RAIL, paint, closed)
	feet = []
	for a, b in zip(path, path[1:] + (path[:1] if closed else [])):
		count = max(1, round(math.dist(a, b) / entry["posts"]))
		feet += [tuple(p + (q - p) * k / count for p, q in zip(a, b)) for k in range(count)]
	for x, y, z in feet + ([] if closed else path[-1:]):
		tube(mesh, [(x, y - 0.02, z), (x, y + top - RAIL / 2, z)], POST, paint)
	return outward(mesh)


def pipe(entry):
	mesh = Mesh(entry["name"], entry.get("node", "hull"))
	tube(mesh, [tuple(p) for p in entry["path"]], entry["size"], entry["paint"], entry.get("closed", False))
	return outward(mesh)


def net(entry):
	# a safety net: a frame of tubes round four corners (inner start, inner end, outer end, outer start), cross tubes between its bays, and
	# the netting as one sheet, seen from both sides
	mesh = Mesh(entry["name"], entry.get("node", "hull"))
	a, b, c, d = [tuple(p) for p in entry["corners"]]
	tube(mesh, [a, b, c, d], entry["size"], entry["paint"], True)
	for k in range(1, entry["bays"]):
		at = k / entry["bays"]
		tube(mesh, [tuple(p + (q - p) * at for p, q in zip(a, b)), tuple(p + (q - p) * at for p, q in zip(d, c))], entry["size"] * 0.8, entry["paint"])
	outward(mesh)
	mesh.face(mesh.add([a, b, c, d]), "net")
	return mesh


KINDS = {"turned": turned, "bar": bar, "box": box, "lathe": lathe, "wedge": wedge, "rail": rail, "pipe": pipe, "net": net}


def read(keys, value):
	# a joint's keys, [input, output], read linearly and held at both ends
	if value <= keys[0][0]:
		return keys[0][1]
	for (a, p), (b, q) in zip(keys, keys[1:]):
		if value <= b:
			return p + (q - p) * (value - a) / (b - a)
	return keys[-1][1]


def posed(meshes, layout, pose):
	# the meshes with their moving parts where `pose` puts them: each joint's share of its travel, 0 at rest to 1 at the last key. what
	# follows a joint, and what hangs from one, moves with it
	joints = {j["node"]: j for j in layout.get("joints", [])}
	for name in pose:
		if name not in joints:
			raise ValueError(f"no joint {name}")

	def amount(joint):
		if joint.get("follows"):
			return read(joint["keys"], amount(joints[joint["follows"]]))
		return read(joint["keys"], pose.get(joint["node"], 0) * joint["keys"][-1][0])

	def moved(point, joint):
		by, axis, at = amount(joint), joint["axis"], joint["pivot"]
		if joint["motion"] == "slide":
			point = [p + a * by for p, a in zip(point, axis)]
		else:
			arm = [p - q for p, q in zip(point, at)]
			along, over = sum(a * b for a, b in zip(axis, arm)), cross(axis, arm)
			c, s = math.cos(by), math.sin(by)
			point = [q + a * c + o * s + x * along * (1 - c) for q, a, o, x in zip(at, arm, over, axis)]
		return moved(point, joints[joint["parent"]]) if joint.get("parent") else point

	for mesh in meshes:
		if mesh.node in joints:
			mesh.points = [tuple(moved(p, joints[mesh.node])) for p in mesh.points]
	return meshes
