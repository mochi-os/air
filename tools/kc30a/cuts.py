# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Cuts a door's outline out of a lofted skin: the skin's own faces, split along
# the outline where it crosses them, so the door and what is left of the skin
# keep the skin's shape and its place on the atlas. Then what stands behind a
# cut: inner faces, rims and walls. Runs inside Blender (mathutils).
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt


def within(points, line):
	# Whether each flat point lies inside a closed outline
	p, line = np.atleast_2d(np.asarray(points, float)), np.asarray(line, float)
	inside = np.zeros(len(p), bool)
	for (x1, y1), (x2, y2) in zip(line, np.roll(line, -1, 0)):
		if y1 != y2:
			inside ^= ((y1 > p[:, 1]) != (y2 > p[:, 1])) & (p[:, 0] < (x2 - x1) * (p[:, 1] - y1) / (y2 - y1) + x1)
	return inside


def meets(polygon, a, b):
	# Which of the segments a to b run through a convex flat polygon or stand in it
	low, high = np.zeros(len(a)), np.ones(len(a))
	d, middle = b - a, polygon.mean(0)
	for p, q in zip(polygon, np.roll(polygon, -1, 0)):
		n = np.array([p[1] - q[1], q[0] - p[0]])
		n = n * np.sign(n @ (middle - p))
		at, along = (a - p) @ n, d @ n
		with np.errstate(divide="ignore", invalid="ignore"):
			t = -at / along
		low = np.where(along > 1e-12, np.maximum(low, t), low)
		high = np.where(along < -1e-12, np.minimum(high, t), high)
		high = np.where((np.abs(along) <= 1e-12) & (at < 0), -1, high)
	return high - low > 1e-9


def weights(q, corners):
	# A flat point as shares of a convex face's corners, straight along its edges
	best = None
	for k in range(1, len(corners) - 1):
		a, b, c = corners[0], corners[k], corners[k + 1]
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if abs(area) < 1e-12:
			continue
		v = ((q[0] - a[0]) * (c[1] - a[1]) - (q[1] - a[1]) * (c[0] - a[0])) / area
		w = ((b[0] - a[0]) * (q[1] - a[1]) - (b[1] - a[1]) * (q[0] - a[0])) / area
		least = min(1 - v - w, v, w)
		if best is None or least > best[0]:
			best = least, k, v, w
	_, k, v, w = best
	out = np.zeros(len(corners))
	out[0], out[k], out[k + 1] = 1 - v - w, v, w
	return out


def spread(q):
	# A flat face's area
	return abs(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])) / 2


class Sheet:
	# A piece of skin on its own: vertices (metres), faces, and each face's
	# finish, atlas corners and island
	def __init__(self):
		self.vertices, self.faces, self.finishes, self.flat, self.islands = [], [], [], [], []
		self._known = {}

	def take(self, points, finish, flat, island):
		face = []
		for p in points:
			key = tuple(np.round(p, 6))
			if key not in self._known:
				self._known[key] = len(self.vertices)
				self.vertices.append(np.asarray(p, float))
			face.append(self._known[key])
		if len(set(face)) < 3:
			return
		keep = [k for k in range(len(face)) if face[k] != face[k - 1]]
		self.faces.append([face[k] for k in keep])
		self.flat.append([flat[k] for k in keep])
		self.finishes.append(finish)
		self.islands.append(island)

	def normals(self):
		# Each vertex's own, the mean of its faces' by area
		v, out = np.array(self.vertices), np.zeros((len(self.vertices), 3))
		for f in self.faces:
			for k in range(1, len(f) - 1):
				n = np.cross(v[f[k]] - v[f[0]], v[f[k + 1]] - v[f[0]])
				out[[f[0], f[k], f[k + 1]]] += n
		return out / np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]

	def rim(self):
		# Its open edges, each as the face beside it runs
		seen = {}
		for f in self.faces:
			for a, b in zip(f, f[1:] + f[:1]):
				seen[(a, b)] = seen.get((a, b), 0) + 1
		return [(a, b) for (a, b) in seen if (b, a) not in seen]


def carve(part, chosen, plan, outlines, keep=False):
	# The chosen faces of a part split along closed outlines drawn in its plan
	# (plan(vertices) -> flat points): {name: Sheet}, the first outline a piece
	# stands in taking it. Unless kept, the part loses what they take
	v = np.array(part.vertices)
	flat = plan(v)
	lines = {n: np.asarray(p, float) for n, p in outlines.items()}
	starts = np.vstack(list(lines.values()))
	ends = np.vstack([np.roll(p, -1, 0) for p in lines.values()])
	low, high = np.minimum(starts, ends).min(0), np.maximum(starts, ends).max(0)
	out, crossed, taken = {n: Sheet() for n in lines}, [], set()
	owner = lambda q: next((n for n, p in lines.items() if within(q, p)[0]), None)
	for k in chosen:
		q = flat[part.faces[k]]
		if (q.max(0) < low).any() or (q.min(0) > high).any():
			continue
		if meets(q, starts, ends).any():
			crossed.append(k)
			continue
		name = owner(q.mean(0))
		if name:
			out[name].take(v[part.faces[k]], part.finishes[k], part.flat[k], part.islands[k])
			taken.add(k)
	left = []
	if crossed:
		index = {i: n for n, i in enumerate(sorted({i for k in crossed for i in part.faces[k]}))}
		points = [flat[i] for i in index]
		faces, turned = [], []
		for k in crossed:
			f, q = [index[i] for i in part.faces[k]], flat[part.faces[k]]
			area = np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])
			turned.append(area < 0)
			faces.append(f[::-1] if area < 0 else f)
		edges = []
		for p in lines.values():
			base = len(points)
			points += list(p)
			edges += [(base + i, base + (i + 1) % len(p)) for i in range(len(p))]
		middle = np.mean(points, 0)   # Blender's vectors are single precision: kept near nothing, they hold a hair
		at, _, pieces, _, _, _ = delaunay_2d_cdt([Vector(p - middle) for p in points], edges, faces, 1, 1e-3)
		at = np.array([tuple(p) for p in at]) + middle
		whole = sum(spread(flat[part.faces[k]]) for k in crossed)
		boxes = np.array([(*flat[part.faces[k]].min(0), *flat[part.faces[k]].max(0)) for k in crossed])
		for piece in pieces:
			q = at[list(piece)]
			if abs((q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[1, 1] - q[0, 1]) * (q[2, 0] - q[0, 0])) < 1e-3:
				continue
			# whose piece it is by where it lies, not by the triangulator's word, which a sliver can lead astray
			heart = q.mean(0)
			held = np.nonzero((boxes[:, :2] <= heart).all(1) & (boxes[:, 2:] >= heart).all(1))[0]
			o = next((o for o in held if within(heart, flat[part.faces[crossed[o]]])[0]), None)
			if o is None:
				continue
			whole -= spread(q)
			k = crossed[o]
			corners = part.faces[k]
			shares = [weights(p, flat[corners]) for p in q]
			places, spots = [w @ v[corners] for w in shares], [tuple(w @ np.array(part.flat[k])) for w in shares]
			if turned[o]:
				places, spots = places[::-1], spots[::-1]
			name = owner(q.mean(0))
			if name:
				out[name].take(places, part.finishes[k], spots, part.islands[k])
			else:
				left.append((places, part.finishes[k], spots, part.islands[k], part.copies[k], part.smooth[k]))
		if abs(whole) > 50:   # square millimetres
			raise ValueError(f"cutting {', '.join(lines)}: {whole:.0f} mm2 of the skin's faces lost (gained, if less than none)")
	if not keep:
		gone = taken | set(crossed)
		for field in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
			setattr(part, field, [x for k, x in enumerate(getattr(part, field)) if k not in gone])
		for places, finish, spots, island, copy, smooth in left:
			part.add(places, [[0, 1, 2]], finish, [spots], island, copy, smooth)
	for name, sheet in out.items():
		if not sheet.faces:
			raise ValueError(f"nothing of the skin lies in {name}")
	return out


def lay(part, sheet, copy=0):
	# A piece of skin as it was
	part.add(sheet.vertices, sheet.faces, sheet.finishes, sheet.flat, sheet.islands, copy, True)


def behind(part, name, sheet, depth, finish, flat, edge=None, inset=0.0, copy=0, along=None):
	# The face behind a piece of skin, `depth` metres in (one, or each vertex's own), looking the other way,
	# and, given an edge's finish, the band round it. flat(vertices) -> its
	# atlas corners in metres; inset: how far in from the skin's edge it ends;
	# along(middles) -> which of its edges take the band, all of them if None.
	# Returns its vertices
	v, n = np.array(sheet.vertices), sheet.normals()
	depth = np.broadcast_to(depth, len(v))
	inner = v - n * depth[:, None]
	rim = sheet.rim()
	if inset:
		push, ways = np.zeros_like(v), []
		for a, b in rim:   # in from the edge, square to it and to the skin
			way = np.cross(n[a] + n[b], v[b] - v[a])
			way /= max(np.linalg.norm(way), 1e-12)
			push[a] += way
			push[b] += way
			ways.append(way)
		size = np.linalg.norm(push, axis=1)
		inner = inner + push / np.maximum(size, 1e-12)[:, None] * inset * (size > 1e-9)[:, None]
		start, run_ = np.array([v[a] for a, _ in rim]), np.array([v[b] - v[a] for a, b in rim])
		for k in set(range(len(v))) - {i for e in rim for i in e}:   # a corner of the skin's own nearer the edge than that comes in as far, or it folds over the band
			t = np.clip(((v[k] - start) * run_).sum(1) / np.maximum((run_ ** 2).sum(1), 1e-18), 0, 1)
			for e in np.flatnonzero(np.linalg.norm(start + run_ * t[:, None] - v[k], axis=1) < inset):
				inner[k] += ways[e] * max(inset - (inner[k] + n[k] * depth[k] - start[e]) @ ways[e], 0.0)
		for tries in range(5):   # where the edge turns within a few mm the band's inner side crosses itself: the point beside the corner comes round to it
			crossed = [(a, b) for a, b in rim if (inner[b] - inner[a]) @ (v[b] - v[a]) < 0]
			if not crossed:
				break
			if tries == 4:
				raise ValueError(f"{name}: the band round its edge crosses itself at {len(crossed)} places")
			for a, b in crossed:
				corner, other = (a, b) if size[a] <= size[b] else (b, a)
				way = (v[other] - v[corner]) / np.linalg.norm(v[other] - v[corner])
				inner[other] = inner[corner] + way * 0.0003 - n[other] * (depth[other] - depth[corner])
	at = flat(inner)
	part.add(inner, [f[::-1] for f in sheet.faces], finish, [[tuple(at[i]) for i in f[::-1]] for f in sheet.faces], f"{name}.inner", copy, True)
	if edge:
		faces, spots, points, island = [], [], [], []
		run = 0.0
		if along:
			rim = [e for e, held in zip(rim, along(np.array([(v[a] + v[b]) / 2 for a, b in rim]))) if held]
		for a, b in rim:
			long = float(np.linalg.norm(v[b] - v[a]))
			base = len(points)
			points += [v[a], v[b], inner[b], inner[a]]
			faces.append([base + 3, base + 2, base + 1, base])
			spots.append([(run, depth[a]), (run + long, depth[b]), (run + long, 0.0), (run, 0.0)])
			island.append(f"{name}.rim.{int(run // 2)}")   # in lengths the atlas has room for
			run += long
		part.add(points, faces, edge, spots, island, copy, False)
	return inner
