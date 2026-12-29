# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which of the detailed cockpit's faces anything in the game can ever see, so the
# painted build (cockpit.py paint()) leaves the rest out: the backs of the
# panels, the undersides of the consoles, what stands inside the boxes.
#
# A face is kept when a line reaches it, from either side, from a place the
# pilot's eye may stand, off one of the canopy's mirrors from there, or from
# straight above (the plan the canopy's glass reflects,
# web/src/game/glazing.ts), with any control anywhere in its travel; or when it
# alone keeps the sun off a face that is kept. seen() tells the three apart: only
# what the eye sees itself needs its paint sharp.
#
# What moves hides a line only if one part of it stands in the way wherever that
# part's own drives put it: the seat hides the bulkhead behind it at every
# height, a guard hides nothing for good. Parts that share a drive move together,
# so a switch on the stick is judged past the grip as the grip carries it.
#
# Each view is taken both ways. From the eye, sight lines spread evenly over all
# it can turn to look at find the broad faces, down to a sliver past an edge;
# and to each face not yet found, lines to points spread over it find the small
# ones, which fall between the first. Last, lines cast at random from random
# places, every control at a random place at once, find the slivers both miss.
#
# Runs inside Blender (mathutils' trees), sharing the work among the processors it
# may use, in portions that do not depend on how many those are.
import itertools, math, multiprocessing, os

import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

INCH = 0.0254
# How close, metres, a line must come to the end it is cast at to have reached
# it: the trees hold single-precision places, a few millionths of a metre out
NEAR = 3e-5
# The angle, radians, between neighbouring sight lines over all the eye can turn
# to, and over a moving part or a mirror, which are smaller in its view
BROAD, FINE = math.radians(0.45), math.radians(0.2)
# The most sight lines from one place over all of a moving part's poses, shared
# among them: a seat's back fills half the view at each of a hundred poses, and
# the lines to its own faces' points find what these miss
LINES = 100000
# The points spread over a face, inches apart
SPREAD = 0.4
# How high above a point, metres, the line from straight above it starts
HIGH = 5.0
# The sun's directions tried, and how far below the jet's own level the lowest
# stands, degrees: from lower the airframe under the cockpit stops it
SUNS, LOWEST = 160, -10.0
# Faces judged at a time
PORTION = 200
# The random looks, and the lines each casts from the eye, off the mirrors and
# from above
LOOKS, STRAY, STRAY_EYE, STRAY_GLASS, STRAY_ABOVE = 256, 300000, 60000, 30000, 30000
STILL = Matrix.Identity(4)
# What becomes of a face: nothing sees it; nothing does, but it shades one that is
# seen; only a mirror, the glass or an eye beyond its places shows it; the eye sees
# it from where it stands
OUT, SHADE, GLIMPSED, SEEN = 0, 1, 2, 3


class Part:
	# The faces that move as one: their places in the cockpit's list of faces,
	# their tree, and each one's points (spread()); `travel`, its drives' values
	# to try ([{}] for what never moves), and `loose`, whether the canopy carries
	# it off when it is let go
	def __init__(self, name, vertices, faces, chosen, travel, loose=False):
		self.name, self.travel, self.loose = name, travel, loose
		self.drives = sorted(travel[0])
		self.faces = list(chosen)
		used = sorted({i for f in self.faces for i in faces[f]})
		place = {v: k for k, v in enumerate(used)}
		self.vertices = np.array([vertices[i] for i in used], np.float64).reshape(-1, 3)
		self.corners = [tuple(place[i] for i in faces[f]) for f in self.faces]
		self.tree = BVHTree.FromPolygons(self.vertices.tolist(), self.corners, epsilon=0.0) if self.faces else None
		self.points = [spread(self.vertices[list(c)]) for c in self.corners]
		self.middle = (self.vertices.min(0) + self.vertices.max(0)) / 2 if self.faces else np.zeros(3)
		self.radius = float(np.linalg.norm(self.vertices - self.middle, axis=1).max()) if self.faces else 0.0


class Rig:
	# The still cockpit, the parts that move, and `pose(name, values)`, the
	# matrix that takes a part from where it was built to where its drives'
	# values put it (None: not shown)
	def __init__(self, fixed, parts, pose):
		self.fixed, self.parts, self.pose = fixed, parts, pose
		self.memory = {}
		# the ball each part stays inside over its travel
		self.centres, self.reaches = np.zeros((len(parts), 3)), np.zeros(len(parts))
		for k, part in enumerate(parts):
			middles = np.array([m @ Vector(part.middle) for m, _ in self.placed(part, {}) if m is not None] or [part.middle])
			self.centres[k] = (middles.min(0) + middles.max(0)) / 2
			self.reaches[k] = np.linalg.norm(middles - self.centres[k], axis=1).max() + part.radius + 0.25 * INCH

	def placed(self, part, given):
		# The part's poses over its travel, each with its inverse, the drives
		# `given` names held at its values
		held = tuple((d, given[d]) for d in part.drives if d in given)
		if (part.name, held) not in self.memory:
			tried = dict.fromkeys(tuple({**values, **dict(held)}[d] for d in part.drives) for values in part.travel)
			poses = [self.pose(part.name, dict(zip(part.drives, values))) if part.drives else STILL for values in tried]
			self.memory[part.name, held] = [(m, m and m.inverted()) for m in poses]
		return self.memory[part.name, held]

	def hidden(self, start, end, given, target):
		# Whether something other than `target` always stands between the two, the
		# drives `given` names at its values: the still cockpit, or one part
		# wherever its other drives put it
		way = end - start
		length = way.length
		way = way / length
		if target is not self.fixed and self.fixed.faces and self.fixed.tree.ray_cast(start, way, length - NEAR)[0] is not None:
			return True
		from_start = self.centres - np.array(start)
		along = np.clip(from_start @ np.array(way), 0, length)
		off = from_start - along[:, None] * np.array(way)
		for k in np.flatnonzero((off * off).sum(1) < self.reaches * self.reaches).tolist():
			part = self.parts[k]
			if part is target or part.loose and not target.loose:
				continue
			for _, back in self.placed(part, given):
				if back is None or part.tree.ray_cast(back @ start, back.to_3x3() @ way, length - NEAR)[0] is None:
					break
			else:
				return True
		return False


class View:
	# Where lines of sight come from: a place the eye may stand; with `glass`
	# (a mirror: its middle, the way it faces, its right and up, and its width and
	# height) that place's reflection in it, seen through the glass alone;
	# with no place, straight above. `given`: the values its place holds drives at
	def __init__(self, place=None, glass=None, given=None):
		self.given = given or {}
		self.glass = glass
		self.place = place
		if glass:
			at, normal = glass["at"], glass["normal"]
			self.place = place - normal * (2 * (place - at).dot(normal))

	def starts(self, points):
		# Where the line to each of the points (n, 3) starts, and which it has
		if self.place is None:
			return points + (0.0, 0.0, HIGH), np.ones(len(points), bool)
		place = np.array(self.place)
		if not self.glass:
			return np.broadcast_to(place, points.shape), np.ones(len(points), bool)
		at, normal, right, up = (np.array(self.glass[k]) for k in ("at", "normal", "right", "up"))
		width, height = self.glass["size"]
		way = points - place
		front = (at - place) @ normal
		run = way @ normal
		good = run > front * (1 + 1e-6)
		share = front / np.where(good, run, 1.0)
		crossing = place + way * share[:, None]
		good &= (np.abs((crossing - at) @ right) <= width / 2) & (np.abs((crossing - at) @ up) <= height / 2)
		return crossing + way * 1e-5, good

	def ways(self):
		# Lines over all it looks at: (start, way) pairs
		if self.glass:
			at, right, up = (self.glass[k] for k in ("at", "right", "up"))
			step = (at - self.place).length * FINE
			counts = [max(2, int(math.ceil(side / step))) for side in self.glass["size"]]
			for i, j in itertools.product(*map(range, counts)):
				x, y = ((k + 0.5) / n - 0.5 for k, n in ((i, counts[0]), (j, counts[1])))
				through = at + right * (x * self.glass["size"][0]) + up * (y * self.glass["size"][1])
				way = (through - self.place).normalized()
				yield through + way * NEAR, way
		elif self.place is not None:
			for way in sphere(int(math.ceil(4 * math.pi / (BROAD * BROAD)))).tolist():
				yield self.place, Vector(way)


def spread(corners, spacing=SPREAD * INCH):
	# Points over a flat face (its corners in order), none on its edges: each of
	# its triangles' middle and its corners drawn a tenth of the way in, and
	# where it is larger than `spacing`, a grid of points no further apart
	out = []
	for k in range(1, len(corners) - 1):
		a, b, c = corners[0], corners[k], corners[k + 1]
		middle = (a + b + c) / 3
		steps = int(math.ceil(max(np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c)) / spacing))
		out.append(middle[None])
		out.append(np.stack([a, b, c]) * 0.9 + middle * 0.1)
		if steps > 1:
			i, j = np.mgrid[0:steps, 0:steps]
			keep = i + j < steps
			i, j = (i[keep] + 1 / 3) / steps, (j[keep] + 1 / 3) / steps
			out.append(a + i[:, None] * (b - a) + j[:, None] * (c - a))
	return np.concatenate(out)


def sphere(count, turn=0):
	# Directions spread evenly over the sphere (a golden spiral), turned about
	# by `turn`, so no two views cast the same ones
	k = np.arange(count) + 0.5
	z = 1 - 2 * k / count
	around = math.pi * (1 + math.sqrt(5)) * k + 2.399 * turn
	flat = np.sqrt(np.maximum(0, 1 - z * z))
	out = np.stack([flat * np.cos(around), flat * np.sin(around), z], 1)
	return out @ np.array(Matrix.Rotation(0.7 * turn, 3, Vector((1.0, 0.6, 0.3)).normalized()))


def cone(way, half, count, turn=0):
	# `count` directions spread evenly within `half` of `way`
	k = np.arange(count) + 0.5
	z = 1 - (1 - math.cos(half)) * k / count
	around = math.pi * (1 + math.sqrt(5)) * k + 2.399 * turn
	flat = np.sqrt(np.maximum(0, 1 - z * z))
	local = np.stack([flat * np.cos(around), flat * np.sin(around), z], 1)
	return local @ np.array(Vector(way).to_track_quat("Z", "Y").to_matrix()).T


def blocked(tree, origin, way, length):
	# Whether anything in the tree stands on the line before its end
	return tree is not None and tree.ray_cast(origin, way, length - NEAR)[0] is not None


def looked(rig, view):
	# What one view sees of the still cockpit: its faces' places in that part
	found = set()
	cast = rig.fixed.tree.ray_cast
	for start, way in view.ways():
		hit, _, index, _ = cast(start, way)
		if index is not None and index not in found and not rig.hidden(start, hit, view.given, rig.fixed):
			found.add(index)
	return found


def moved(rig, part, views):
	# What the eye sees of a part that moves, over all of its poses, by lines
	# spread over the part
	found = set()
	most = max(1, LINES // len(part.travel))
	turn = 0
	for values in part.travel:
		pose = rig.pose(part.name, values)
		if pose is None:
			continue
		back = pose.inverted()
		for view in views:
			turn += 1
			eye = back @ view.place
			way = Vector(part.middle) - eye
			away = way.length
			half = math.asin(min(1.0, part.radius / away)) if away > part.radius else math.pi
			angle = FINE if half < 0.5 else BROAD
			count = min(most, max(1, int(math.ceil(2 * math.pi * (1 - math.cos(half)) / (angle * angle)))))
			for d in cone(way, half, count, turn).tolist():
				hit, _, index, _ = part.tree.ray_cast(eye, d)
				if index is not None and index not in found and not rig.hidden(view.place, pose @ hit, values, part):
					found.add(index)
	return found


def reached(rig, part, faces, views):
	# Those of the part's `faces` that a line from a view to one of their points
	# reaches, at one of the part's poses: past the part's own other faces, and
	# past all else (Rig.hidden())
	left = {k: len(part.points[k]) for k in faces}
	found = set()
	cast = part.tree.ray_cast
	for values in part.travel:
		tried = {}
		for view in views:
			held = {**values, **{d: view.given[d] for d in part.drives if d in view.given}}
			tried.setdefault(tuple(held[d] for d in part.drives), (held, []))[1].append(view)
		for held, looking in tried.values():
			pose = rig.pose(part.name, held) if part.drives else STILL
			if pose is None or not left:
				continue
			back = pose.inverted()
			owner = np.repeat(list(left), list(left.values())).tolist()
			points = np.concatenate([part.points[k] for k in left])
			world = points @ np.array(pose.to_3x3()).T + np.array(pose.translation)
			for view in looking:
				starts, good = view.starts(world)
				for n in np.flatnonzero(good).tolist():
					k = owner[n]
					if k in found:
						continue
					start, point = Vector(starts[n]), Vector(world[n])
					eye = back @ start
					way = Vector(points[n]) - eye
					length = way.length
					if length < NEAR:
						continue
					hit, _, index, _ = cast(eye, way / length, length - NEAR)
					if (hit is None or index == k) and not rig.hidden(start, point, {**view.given, **held}, part):
						found.add(k)
						left.pop(k)
	return found


def strayed(rig, state, eyes, beyond, mirrors, seed):
	# The faces lines cast at random meet first that are better seen than their
	# `state` says: every drive at a random value or, every other look, at one of
	# its ends, and the eye anywhere in the box round its places. What the lines
	# from there find, and what the rest do: from the box round those beyond them
	# too, off a mirror and from above
	r = np.random.default_rng(seed)
	ends = {}
	for part in rig.parts:
		for d in part.drives:
			values = [v[d] for v in part.travel]
			low, high = ends.get(d, (min(values), max(values)))
			ends[d] = min(low, min(values)), max(high, max(values))
	glass = mirrors[seed % len(mirrors)] if mirrors else None
	values = {d: float(r.uniform(*ends[d]) if seed % 2 else ends[d][r.integers(2)]) for d in sorted(ends)} | (glass["given"] if glass else {})
	vertices, corners, whose = [], [], []
	for part in [rig.fixed, *rig.parts]:
		pose = rig.pose(part.name, {d: values[d] for d in part.drives}) if part.drives else STILL
		if pose is None or not part.faces:
			continue
		base = sum(map(len, vertices))
		vertices.append(part.vertices @ np.array(pose.to_3x3()).T + np.array(pose.translation))
		corners += [tuple(base + i for i in c) for c in part.corners]
		whose += part.faces
	tree = BVHTree.FromPolygons(np.concatenate(vertices).tolist(), corners, epsilon=0.0)
	lines = []
	for places, count in ((eyes, STRAY_EYE), ([*eyes, *beyond], STRAY)):
		places = np.array([tuple(e) for e in places], np.float64)
		eye = Vector(r.uniform(places.min(0), places.max(0)))
		lines += [(eye, Vector(way)) for way in r.normal(size=(count, 3)).tolist()]
	if glass:
		view = View(eye, glass)
		for x, y in r.uniform(-0.5, 0.5, (STRAY_GLASS, 2)).tolist():
			through = glass["at"] + glass["right"] * (x * glass["size"][0]) + glass["up"] * (y * glass["size"][1])
			way = (through - view.place).normalized()
			lines.append((through + way * NEAR, way))
	low, high = np.concatenate(vertices).min(0), np.concatenate(vertices).max(0)
	down = Vector((0.0, 0.0, -1.0))
	lines += [(Vector((x, y, high[2] + 1.0)), down) for x, y in r.uniform(low[:2], high[:2], (STRAY_ABOVE, 2)).tolist()]
	found = set(), set()
	for k, (start, way) in enumerate(lines):
		index = tree.ray_cast(start, way)[2]
		if index is not None and state[whose[index]] < (SEEN if k < STRAY_EYE else GLIMPSED):
			found[k >= STRAY_EYE].add(whose[index])
	return found


def shaded(points, trees, suns):
	# The faces of the first tree, the whole cockpit, met by lines toward the suns
	# that meet nothing of the second, the faces kept. `points`: (place, which
	# half of the suns) pairs
	whole, tree = trees
	more = set()
	for point, half in points:
		for sun in suns[half::2]:
			start = point + sun * 2e-4
			if tree.ray_cast(start, sun)[0] is None:
				index = whole.ray_cast(start, sun)[2]
				if index is not None:
					more.add(index)
	return more


def shading(vertices, faces, kept):
	# The faces left out that alone keep the sun off a face kept, with every
	# control at rest (the engine's shadow map draws the whole cockpit): from
	# points over the kept faces toward suns all round the sky, each line that
	# meets nothing kept but something left out brings back the first face it
	# meets. A mask of them
	whole = BVHTree.FromPolygons(vertices, faces, epsilon=0.0)
	places = np.array(vertices, np.float64)
	suns = [Vector(d) for d in sphere(2 * SUNS, 1).tolist() if d[2] > math.sin(math.radians(LOWEST))]
	brought = np.zeros(len(faces), bool)
	while True:
		chosen = np.flatnonzero(kept | brought).tolist()
		tree = BVHTree.FromPolygons(vertices, [faces[f] for f in chosen], epsilon=0.0)
		points = []
		for f in np.flatnonzero(kept).tolist():
			own = spread(places[list(faces[f])], 4 * SPREAD * INCH)
			points += [(Vector(p), (f + k) % 2) for k, p in enumerate(own[:: 4 if len(own) > 4 else 2].tolist())]
		more = set().union(*shared(shaded, [(points[k:k + 1000], (whole, tree), suns) for k in range(0, len(points), 1000)]))
		if not more:
			return brought
		brought[list(more)] = True


WORK = []   # what shared() hands its helpers, which inherit it


def portion(k):
	do, given = WORK
	return do(*given[k])


def shared(do, given):
	# do(*g) for each g of `given`, in order, over the processors this process may
	# use. The helpers are copies of this process, trees and all, so the trees
	# are made before they start and nothing but answers is sent
	workers = min(len(os.sched_getaffinity(0)), len(given), 12)
	if workers < 2:
		return [do(*g) for g in given]
	WORK[:] = do, given
	try:
		with multiprocessing.get_context("fork").Pool(workers) as pool:
			return pool.map(portion, range(len(given)), chunksize=1)
	finally:
		WORK.clear()


def seen(vertices, faces, bones, travel, pose, eyes, mirrors, loose=(), beyond=()):
	# What becomes of each of the faces (each its vertices' places in `vertices`,
	# and the bone it rides): OUT, SHADE, GLIMPSED or SEEN. `travel`: each moving
	# bone's drives' values to try (travels()), and `pose` where they put it (Rig);
	# `eyes`: the places the pilot's eye stands, and `beyond`, those round them
	# nothing may show a hole from either; `mirrors`: each canopy mirror's glass at
	# each place the canopy may hold it, with the values of the drives that do
	# (View); `loose`: the bones the canopy carries off when it is let go
	vertices = [tuple(v) for v in vertices]
	where = {}
	for f, bone in enumerate(bones):
		where.setdefault(bone, []).append(f)
	fixed = Part("fixed", vertices, faces, where.pop("fixed", []), [{}])
	parts = [Part(bone, vertices, faces, chosen, travel[bone], bone in loose) for bone, chosen in sorted(where.items())]
	rig = Rig(fixed, parts, pose)
	state = np.zeros(len(faces), np.int8)

	def found(part, places, level):
		mine = np.array(part.faces)[sorted(places)] if places else []
		state[mine] = np.maximum(state[mine], level)

	def tried(level, among, still, moving):
		# The faces of `among` lifted to `level` where the views see them, the
		# still cockpit from the first and what moves from the second
		if fixed.faces and still:
			found(fixed, set().union(*shared(looked, [(rig, view) for view in still if view.place is not None])), level)
		if all(view.place and not view.glass for view in moving):
			for part, answer in zip(parts, shared(moved, [(rig, part, moving) for part in parts])):
				found(part, answer, level)
		jobs = []
		for part in [fixed, *parts]:
			unseen = [k for k, f in enumerate(part.faces) if among[f] and state[f] < level]
			jobs += [(rig, part, unseen[k:k + PORTION], still if part is fixed else moving) for k in range(0, len(unseen), PORTION)]
		for (_, part, _, _), answer in zip(jobs, shared(reached, jobs)):
			found(part, answer, level)
	# what is small in the view, or seen in a mirror, is tried from the
	# outermost and middle places alone
	few = outer([*eyes, *beyond])
	every = np.ones(len(faces), bool)
	tried(GLIMPSED, every, [View(Vector(e)) for e in [*eyes, *beyond]], [View(e) for e in few])
	direct = state >= GLIMPSED
	glass = [View()] + [View(e, m, m["given"]) for m in mirrors for e in few]
	tried(GLIMPSED, every, glass, glass)
	tried(SEEN, direct, [View(Vector(e)) for e in eyes], [View(e) for e in outer(eyes)])
	strays = shared(strayed, [(rig, state, eyes, beyond, mirrors, seed) for seed in range(LOOKS)])
	for level, k in ((GLIMPSED, 1), (SEEN, 0)):
		state[sorted(set().union(*(answer[k] for answer in strays)))] = level
	state[shading(vertices, faces, state > SHADE)] = SHADE
	return state


def outer(eyes):
	# The outermost of the places, and the one nearest their middle
	places = np.array([tuple(e) for e in eyes], np.float64)
	middle = (places.min(0) + places.max(0)) / 2
	out = {int(np.linalg.norm(places - middle, axis=1).argmin())}
	for signs in itertools.product((-1, 0, 1), repeat=3):
		if any(signs):
			out.add(int((places @ np.array(signs, np.float64)).argmax()))
	return [Vector(places[k].tolist()) for k in sorted(out)]


def chained(joints, joint):
	# The joint and those it rides, outward
	out = []
	while joint != "fixed":
		out.append(joints[joint])
		joint = joints[joint]["parent"]
	return out


def carried(j):
	# Whether a joint carries what rides it out of sight: the canopy let go
	return j["motion"] == "slide" and sum(abs(b[1] - a[1]) for a, b in zip(j["keys"], j["keys"][1:])) > 1.0


def travels(joints, joint, step=math.radians(20.0), slide=0.25 * INCH, most=13):
	# The values of its drives to try a joint at, and every joint it rides: each
	# drive's whole range, its ends among them, a turn no more than `step` or a
	# slide no more than `slide` on from the last (at most `most` of them); a
	# joint riding two or more others tries theirs at their ends and middle alone.
	# [{drive: value}]
	chain = chained(joints, joint)
	ranges, counts, own = {}, {}, chain[0]["drive"]
	for j in chain:
		keys = j["keys"]
		low, high = keys[0][0], keys[-1][0]
		way = sum(abs(b[1] - a[1]) for a, b in zip(keys, keys[1:]))
		if carried(j):
			high = low
		n = 1 if high == low else 2 if j["motion"] == "show" else int(np.clip(math.ceil(way / (slide if j["motion"] == "slide" else step)) + 1, 3, most))
		a, b = ranges.get(j["drive"], (low, high))
		ranges[j["drive"]] = (min(a, low), max(b, high))
		counts[j["drive"]] = max(counts.get(j["drive"], 1), n)
	if len(ranges) > 2:
		counts = {d: n if d == own else min(n, 3) for d, n in counts.items()}
	axes = [np.linspace(*ranges[d], counts[d]).tolist() if counts[d] > 1 else [ranges[d][0]] for d in ranges]
	return [dict(zip(ranges, values)) for values in itertools.product(*axes)]
