# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the cockpit nobody can see, so that the build leaves them out: those no line reaches from anywhere the head
# goes, the seat up or down, or from round and above it, where the model viewer looks in, however the controls stand. A face that alone keeps the light off one that shows stays,
# whichever side of it the light meets. Runs in Blender, for its ray caster; after the Rafale's.
import itertools
import sys
from pathlib import Path

import numpy as np

KEEP = ("screen", "lens", "glass")     # what the game lights, draws on or draws through
HEADS = list(itertools.product((-150, -75, 0, 40), (-135, -65, 0, 65, 135), (-115, -55, 0, 60, 115)))     # aft, starboard and up from the eye, mm: the head's travel (sight.py), with the seat's
ROUND = [(2200 * np.cos(e) * np.cos(a), 2200 * np.cos(e) * np.sin(a), 2200 * np.sin(e)) for e in np.radians((12, 35, 60)) for a in np.radians(range(0, 360, 30))] + [(0, 0, 2200)]     # the same, on a dome over it
CONE, FINE = 40.0, 0.2     # degrees: how wide the dome's places look, and between their lines
FIRST = ((0, 0, 0), (-150, -135, 0), (-150, 135, 0), (40, -135, 60), (40, 135, 60), (-75, 0, -115), (0, -65, 0), (0, 65, 0), (-75, -65, 60), (-75, 65, 60), (0, 0, 60), (0, 0, -55))
STANDS = 8     # ways the controls stand: more than any has positions
THIN = 1.5     # mm: a face no higher than this over its longest edge can lie between the lines, and stays with the one along that edge
SPACING, FAN, LINES = 12.0, 0.1, 300000     # mm between the points looked at on a face, degrees between the lines looked along, and how many lines of light a turn


def spread(parts, working):
	# Every face as triangles, mm aft, starboard and up, with its node, its face there and whether it always stays
	corner, node, face, always = [], [], [], []
	for i, part in enumerate(parts.values()):
		v = working(part.vertices)
		rows = np.array([(f[0], f[j], f[j + 1], k) for k, f in enumerate(part.faces) for j in range(1, len(f) - 1)])
		corner.append(v[rows[:, :3]])
		node.append(np.full(len(rows), i))
		face.append(rows[:, 3])
		always.append(np.array([f in KEEP for f in part.finishes])[rows[:, 3]])
	return tuple(np.concatenate(v) for v in (corner, node, face, always))


def stands(m):
	# The controls' places: as they rest, then each at its every position, its neighbours at others
	moving = {n: j for n, j in sorted(m.joints.items()) if j.get("keys")}
	yield {n: float(m.controls.get(n, {}).get("rest") or 0) for n in moving}
	for k in range(STANDS - 1):
		yield {n: j["keys"][(k + i) % len(j["keys"])][0] for i, (n, j) in enumerate(moving.items())}


def turning(axis, angle):
	x, y, z = axis
	cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + np.sin(angle) * cross + (1 - np.cos(angle)) * cross @ cross


def posed(m, name, v, values):
	# Places on a node, as they are built, with the controls so
	while name in m.joints:
		j = m.joints[name]
		if j.get("keys"):
			drives, places = zip(*[k[:2] for k in j["keys"]])
			by = np.interp(values.get(name, j["built"]), drives, places) - np.interp(j["built"], drives, places)
			v = v + j["axis"] * by if j["motion"] == "slide" else (v - j["at"]) @ turning(j["axis"], by).T + j["at"]
		name = j["parent"]
	return v


def looks(m, eye):
	# Where the cockpit is seen from within: the head's places
	if m.mirrors:
		raise ValueError("what the mirrors show is not looked at here")
	return np.array([np.asarray(eye, float) + h for h in HEADS])


def points(corner):
	# Places on each triangle, inside its edges: more on a large one. Yields (which triangles, their places)
	longest = np.linalg.norm(corner - np.roll(corner, 1, 1), axis=2).max(1)
	count = np.clip(np.ceil(longest / SPACING), 2, 8).astype(int)
	for n in np.unique(count):
		some = np.flatnonzero(count == n)
		up = [(i + 1 / 3, j + 1 / 3, n - i - j - 2 / 3) for i in range(n) for j in range(n - i)]
		down = [(i + 2 / 3, j + 2 / 3, n - i - j - 4 / 3) for i in range(n) for j in range(n - i - 1)]
		yield some, np.einsum("wi,tik->twk", np.array(up + down) / n, corner[some])


def outside(places, normal, solid, seen, look, middle, closely):
	# Marks what shows from a place on the dome. The game draws no face's back, so there a line goes on through it
	from mathutils import Vector
	front = ((look - places[:, 0]) * normal).sum(1) > 0
	own, start = np.flatnonzero(front & solid), Vector(look)
	stand, ahead = tree(places[own]), (middle - look) / np.linalg.norm(middle - look)
	right = np.cross(ahead, [0, 1, 0] if abs(ahead[2]) > 0.9 else [0, 0, 1])
	right /= np.linalg.norm(right)
	a, b = (np.radians(v).ravel() for v in np.meshgrid(*[np.arange(-CONE, CONE, FINE)] * 2))
	some = np.hypot(a, b) < np.radians(CONE)
	for way in (ahead + np.tan(a[some])[:, None] * right + np.tan(b[some])[:, None] * np.cross(right, ahead)).tolist():
		i = stand.ray_cast(start, way)[2]
		if i is not None:
			seen[own[i]] = True
	left = np.flatnonzero(front & ~seen) if closely else ()
	for some, at in points(places[left]) if len(left) else ():
		for i, spots in zip(left[some], at + normal[left[some]][:, None] * 0.2):
			for p in spots:
				way = look - p
				far = float(np.linalg.norm(way))
				if stand.ray_cast(Vector(p), Vector(way / far), far - 1.0)[0] is None:
					seen[i] = True
					break


def tree(corner):
	from mathutils.bvhtree import BVHTree
	return BVHTree.FromPolygons(corner.reshape(-1, 3).tolist(), np.arange(len(corner) * 3).reshape(-1, 3).tolist(), all_triangles=True)


def kept(parts, m, eye, working, tell=print):
	# {node: whether each of its faces is kept}. working(vertices): the parts' places in the frame the cockpit is laid out in
	from mathutils import Vector
	sys.path[:0] = [p for p in [str(Path(__file__).resolve().parents[2])] if p not in sys.path]
	import shown
	corner, node, face, always = spread(parts, working)
	names, seen, eyes = list(parts), always.copy(), looks(m, eye)
	solid = np.concatenate([np.array([f != "glass" for f in p.finishes])[face[node == i]] for i, p in enumerate(parts.values())])
	rise = np.radians(np.arange(-90 + FAN / 2, 90, FAN))
	rest = None
	for k, values in enumerate(stands(m)):
		places = corner.copy()
		for i, name in enumerate(names):
			mine = node == i
			places[mine] = posed(m, name, places[mine].reshape(-1, 3), values).reshape(-1, 3, 3)
		rest = places if rest is None else rest
		stand, own = tree(places[solid]), np.flatnonzero(solid)
		normal = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
		normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
		before = int(seen.sum())
		if k == 0:     # first along lines a tenth of a degree apart, 1.5 mm at the cushion: a slit beside a part shows a sliver of a large face, which the places looked at on it can all miss
			for head in FIRST:
				start = Vector(np.asarray(eye, float) + head)
				for e in rise.tolist():
					b = np.arange(0, 2 * np.pi, np.radians(FAN) / max(np.cos(e), 0.01))
					for way in np.stack([np.cos(e) * np.cos(b), np.cos(e) * np.sin(b), np.full(len(b), np.sin(e))], 1).tolist():
						i = stand.ray_cast(start, way)[2]
						if i is not None:
							seen[own[i]] = True
		for some, at in points(places):
			at = at + normal[some][:, None] * 0.2
			for look in eyes:
				ask = np.flatnonzero(~seen[some] & (((look - places[some, 0]) * normal[some]).sum(1) > 0))
				for i in ask.tolist():
					for p in at[i]:
						way = look - p
						far = float(np.linalg.norm(way))
						if stand.ray_cast(Vector(p), Vector(way / far), far - 1.0)[0] is None:
							seen[some[i]] = True
							break
		for head in ROUND:
			outside(places, normal, solid, seen, np.asarray(eye, float) + head, np.asarray(eye, float), k == 0)
		tell(f"unseen: stand {k}, {int(seen.sum()) - before} more seen, {int((~seen).sum())} of {len(seen)} left", flush=True)
	seen = lit(rest, solid, shown.ringed(rest / 1000, seen), tell)
	seen = slivers(rest, node, seen, tell)
	tell(f"unseen: {int((~seen).sum())} of {len(seen)} triangles", flush=True)
	out = {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	return out


def slivers(places, node, seen, tell):
	# With the thin faces no line happened to meet, whose neighbour along their longest edge, in the same plane, is seen: left out, they are slits to look through
	seen, before = seen.copy(), int(seen.sum())
	edge = places - np.roll(places, -1, 1)     # each corner less the next
	long = np.linalg.norm(edge, axis=2)
	side = np.cross(edge[:, 0], edge[:, 1])
	twice = np.linalg.norm(side, axis=1)
	flat = twice / np.maximum(long.max(1), 1e-9) < THIN
	side = side / np.maximum(twice, 1e-12)[:, None]
	corner = [[(int(n), *spot) for spot in t] for n, t in zip(node, np.round(places * 100).astype(int).tolist())]
	along = {}
	for i, t in enumerate(corner):
		for k in range(3):
			along.setdefault(frozenset((tuple(t[k]), tuple(t[(k + 1) % 3]))), []).append(i)
	left = np.flatnonzero(flat & ~seen).tolist()
	while True:
		new = []
		for i in left:
			k = int(long[i].argmax())
			beside = along[frozenset((tuple(corner[i][k]), tuple(corner[i][(k + 1) % 3])))]
			if any(seen[j] and side[i] @ side[j] > 0.99 for j in beside if j != i):
				new.append(i)
		if not new:
			break
		seen[new] = True
		left = [i for i in left if not seen[i]]
	tell(f"unseen: {int(seen.sum()) - before} thin faces stay with their neighbours", flush=True)
	return seen


def lit(places, solid, seen, tell):
	# With the faces that keep the light off those seen: a line from one of them to the open air has to stop where it stopped
	from mathutils import Vector
	seen, random, own = seen.copy(), np.random.default_rng(29), np.flatnonzero(solid)
	every = tree(places[solid])
	side = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(side, axis=1)
	side = side / np.maximum(size, 1e-12)[:, None]
	for turn in range(16):
		rest = tree(places[seen & solid])
		chance = np.where(seen, np.minimum(size, 2000.0), 0)     # a large face no more than ten square centimetres' worth
		on = random.choice(len(places), LINES, p=chance / chance.sum())
		a, b = random.random((2, LINES))
		a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
		at = places[on, 0] + a[:, None] * (places[on, 1] - places[on, 0]) + b[:, None] * (places[on, 2] - places[on, 0]) + side[on] * 0.2
		way = random.normal(size=(LINES, 3))
		way = way / np.linalg.norm(way, axis=1)[:, None] + side[on]     # as much of it as the face takes from each direction
		way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
		new = 0
		for p, w in zip(at.tolist(), way.tolist()):
			p, w = Vector(p), Vector(w)
			if rest.ray_cast(p, w)[0] is None:
				i = every.ray_cast(p, w)[2]
				if i is not None and not seen[own[i]]:
					seen[own[i]] = True
					new += 1
		tell(f"unseen: {new} more keep the light out", flush=True)
		if new < 3 and turn > 2:
			break
	return seen
