# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the cockpit nobody can see, so that the build leaves them out: those no line reaches from anywhere the head
# goes, the seat up or down, by its mirrors, or from round and above it, where the model viewer looks in, however the controls stand. A face that alone keeps the light off one that shows stays,
# whichever side of it the light meets. Runs in Blender, for its ray caster; after the F-22's and the Rafale's.
import itertools
import sys
from pathlib import Path

import numpy as np

KEEP = ("screen", "lens", "glass")     # what the game lights, draws on or draws through
HEADS = list(itertools.product((-150, -75, 0, 40), (-135, -65, 0, 65, 135), (-115, -55, 0, 60, 115)))     # aft, starboard and up from the eye, mm: the head's travel (sight.py), with the seat's
ROUND = [(2200 * np.cos(e) * np.cos(a), 2200 * np.cos(e) * np.sin(a), 2200 * np.sin(e)) for e in np.radians((12, 35, 60)) for a in np.radians(range(0, 360, 30))] + [(0, 0, 2200)]     # the same, on a dome over it
CONE, FINE = 40.0, 0.2     # degrees: how wide the dome's places look, and between their lines
FIRST = ((0, 0, 0), (-150, -135, 0), (-150, 135, 0), (40, -135, 60), (40, 135, 60), (-75, 0, -115))
STANDS = 8     # ways the controls stand: more than any has positions
SPACING, FAN, LINES = 12.0, 0.3, 300000     # mm between the points looked at on a face, degrees between the lines looked along, and how many lines of light a turn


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
	# Where the cockpit is seen from: the head's places, and the mirrors' faces, shut and with the canopy up
	eyes = [np.asarray(eye, float) + h for h in HEADS]
	for r in m.mirrors:
		for a, b in ((0, 0), (-0.45, -0.4), (0.45, -0.4), (0.45, 0.4), (-0.45, 0.4)):
			at = r["at"] + r["normal"] * 3 + r["right"] * a * r["size"][0] + r["up"] * b * r["size"][1]
			eyes += [at, posed(m, r["joint"], at, {"canopy": 1.0})]
	return np.array(eyes)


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
	fan = np.concatenate([np.stack([np.cos(e) * np.cos(b), np.cos(e) * np.sin(b), np.full(len(b), np.sin(e))], 1) for e in rise for b in [np.arange(0, 2 * np.pi, np.radians(FAN) / max(np.cos(e), 0.01))]]).tolist()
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
		if k == 0:     # first along lines a third of a degree apart, which finds most
			for head in FIRST:
				start = Vector(np.asarray(eye, float) + head)
				for way in fan:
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
	tell(f"unseen: {int((~seen).sum())} of {len(seen)} triangles", flush=True)
	out = {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	return out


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
