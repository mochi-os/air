# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Faces gathered for a node, each with its finish and its place on the atlas,
# and lofts through rings of points. numpy only, so shapes can be measured
# without Blender.
import json, math
from pathlib import Path

import numpy as np


def measured(name):
	# The sizes the far model stands in at, which claude/scripts/air/stagemeasure.py measures in the game into the installed
	# points file: carried over until it measures again. A machine without that file has none to carry, so the build says so
	path = Path(__file__).resolve().parents[2] / "web/src/assets" / name
	stages = json.loads(path.read_text()).get("stages") if path.exists() else None
	if not stages:
		print(f"no measured stages to carry over from {path}")
	return {"stages": stages} if stages else {}


class Part:
	# Faces gathered for one node: vertices in place, each face's finish and
	# its corners on the atlas, in metres, every island at its own spot
	# (`island`), which pack() lays out. Copies of one shape (`copy` above 0)
	# share the first one's island
	def __init__(self):
		self.vertices, self.faces, self.finishes, self.flat, self.islands, self.copies, self.smooth = [], [], [], [], [], [], []

	def add(self, vertices, faces, finish, flat, island, copy=0, smooth=True):
		base = len(self.vertices)
		self.vertices += [tuple(map(float, v)) for v in vertices]
		for k, face in enumerate(faces):
			self.faces.append([base + i for i in face])
			self.finishes.append(finish[k] if isinstance(finish, list) else finish)
			self.flat.append(flat[k])
			self.islands.append(island if not isinstance(island, list) else island[k])
			self.copies.append(copy)
			self.smooth.append(smooth)


def volume(p):
	# Six times the volume a tube of rings holds, its ends closed on their
	# middles: positive where faces wound ring, next ring, next column face out
	q = np.roll(p, -1, 1)
	a, b, c, d = p[:-1], p[1:], q[1:], q[:-1]
	total = np.einsum("ijk,ijk", a, np.cross(b, c)) + np.einsum("ijk,ijk", a, np.cross(c, d))
	for ring, after, sign in ((p[0], q[0], -1), (p[-1], q[-1], 1)):
		total += sign * np.einsum("jk,jk", np.broadcast_to(ring.mean(0), ring.shape), np.cross(after, ring))
	return total


def leaning(p, point):
	# How far an open sheet of rings faces away from a point, as volume() winds it
	normal = np.cross(p[1:, :-1] - p[:-1, :-1], p[1:, 1:] - p[:-1, :-1]) + np.cross(p[1:, 1:] - p[:-1, :-1], p[:-1, 1:] - p[:-1, :-1])
	middle = (p[1:, :-1] + p[1:, 1:] + p[:-1, :-1] + p[:-1, 1:]) / 4
	return float(np.einsum("ijk,ijk", normal, middle - np.asarray(point, float)))


def loft(part, name, rings, finish, along=1, round_=1, closed=False, inside=None, facing=None, inward=False, smooth=True, copy=0, split=None):
	# Faces through rings of points (rings, columns, 3), metres in Blender's
	# axes. finish: one, or finish(ring, column) -> name, None for no face;
	# along, round_: how many islands it is cut into each way; closed: the last
	# column joins the first, the faces turned out by the volume they hold;
	# inside: a point an open one's faces turn away from, facing: the way a flat
	# one's look; inward: turned about; split(column): each face in two, from
	# its first ring's first corner to its next ring's second (False) or across (True)
	p = np.asarray(rings, float)
	if facing is not None:
		inside = p.mean((0, 1)) - 1e4 * np.asarray(facing, float)
	if not closed and inside is None:
		raise ValueError(f"{name} is open: say which side is inside")
	flip = ((volume(p - p.mean((0, 1))) if inside is None else leaning(p, inside)) < 0) != inward
	n, m = p.shape[:2]
	q = np.concatenate([p, p[:, :1]], 1) if closed else p
	across = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(q, axis=1), axis=2), axis=1)], 1)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=2).mean(1))])
	columns = q.shape[1] - 1
	faces, flat, island, paint = [], [], [], []
	for i in range(n - 1):
		a = i * along // (n - 1)
		for j in range(columns):
			b = j * round_ // columns
			first, last = -(-b * columns // round_), min(-(-(b + 1) * columns // round_), columns)
			middle = (across[:, first] + across[:, last]) / 2   # each ring at its own width round its island's middle
			k = (j + 1) % m if closed else j + 1
			corners = [(i, j, j), (i + 1, j, j), (i + 1, k, j + 1), (i, k, j + 1)]
			wears = finish(i, j) if callable(finish) else finish
			if wears is None:
				continue
			for corners in [corners] if split is None else [corners[:2] + corners[3:], corners[1:]] if split(j) else [corners[:3], corners[2:] + corners[:1]]:
				if flip:
					corners = corners[::-1]
				faces.append([r * m + c for r, c, _ in corners])
				flat.append([(across[r, u] - middle[r], step[r]) for r, _, u in corners])
				island.append(f"{name}.{a}.{b}")
				paint.append(wears)
	part.add(p.reshape(-1, 3), faces, paint, flat, island, copy, smooth)


def cap(part, name, ring, finish, inside, smooth=False, copy=0, middle=None):
	# A ring of points closed with a fan about its middle, facing away from `inside`
	p = np.asarray(ring, float)
	middle = p.mean(0) if middle is None else np.asarray(middle, float)
	normal = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	if not np.linalg.norm(normal) > 1e-9:
		raise ValueError(f"{name} closes a ring of no size")
	normal /= np.linalg.norm(normal)
	flip = np.dot(normal, middle - np.asarray(inside, float)) < 0
	u = p[0] - middle
	u -= normal * (u @ normal)
	u /= np.linalg.norm(u)
	v = np.cross(normal, u)
	flat = [(float((x - middle) @ u), float((x - middle) @ v)) for x in p] + [(0.0, 0.0)]
	n = len(p)
	corners, fan = np.vstack([p, middle]), [[i, (i + 1) % n, n] for i in range(n)]
	sizes = np.array([_turn(*(flat[k] for k in f)) for f in fan])
	if sizes.min() < -1e-6 * sizes.sum():   # the outline turns away from its middle, as a hook's does, and a fan would fold back over itself
		corners, fan = p, ears(name, flat[:n])
	faces = [f[::-1] if flip else f for f in fan]
	part.add(corners, faces, finish, [[flat[k] for k in f] for f in faces], name, copy, smooth)


def _turn(a, b, c):
	# Twice the area of a flat triangle, positive anticlockwise
	return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def ears(name, flat):
	# The triangles of a flat outline of any shape, anticlockwise: a corner nothing else stands in is cut off, the best shaped first, until none is left
	left, out = list(range(len(flat))), []
	least = 1e-9 * abs(sum(_turn((0.0, 0.0), flat[i - 1], flat[i]) for i in left))
	while len(left) > 3:
		best = None
		for k in range(len(left)):
			i, j, l = left[k - 1], left[k], left[(k + 1) % len(left)]
			a, b, c = flat[i], flat[j], flat[l]
			size = _turn(a, b, c)
			if size < -least:
				continue
			if size > least and any(min(_turn(a, b, flat[q]), _turn(b, c, flat[q]), _turn(c, a, flat[q])) > -least for q in left if q not in (i, j, l) and flat[q] not in (a, b, c)):
				continue
			shape = size / max(math.dist(a, b), math.dist(b, c), math.dist(c, a)) ** 2
			if best is None or shape > best[0]:
				best = shape, k, [i, j, l], size
		if best is None:
			raise ValueError(f"{name}: its outline crosses itself")
		if best[3] > least:
			out.append(best[2])
		left.pop(best[1])
	return out + [left]
