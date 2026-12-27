# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces of the cockpit its pilot can never see, so that the build leaves them out: those no line reaches from anywhere
# the head goes, nor by the mirrors on the canopy's bow, however the controls stand. A face that alone keeps the light off one
# that shows stays, whichever side of it the light meets. Runs in Blender, for its ray caster; after the SR22's.
import itertools
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
KEEP = ("screen", "lens", "combiner")                             # what the game lights or draws on
HEADS = list(itertools.product((-115, -80, -40, 0, 35), (-125, -60, 0, 60, 125), (-50, 0, 50)))      # aft, out and up from the design eye, mm: the head's travel (sight.py's), and a little past it
STANDS = 8                                                        # ways the controls stand: more than any has positions
SPACING, FAN, LINES = 12.0, 0.3, 300000                           # mm between the points looked at on a face, degrees between the lines looked along, and how many lines of light a turn


def spread(parts):
	# Every face as triangles, mm aft, out and up, with its node, its face there and whether it always stays
	import sweep
	corner, node, face, always = [], [], [], []
	for i, part in enumerate(parts.values()):
		v = sweep.frame(part.vertices)
		rows = [(f[0], f[j], f[j + 1], k) for k, f in enumerate(part.faces) for j in range(1, len(f) - 1)]
		if not rows:
			continue
		rows = np.array(rows)
		corner.append(v[rows[:, :3]])
		node.append(np.full(len(rows), i))
		face.append(rows[:, 3])
		always.append(np.array([f in KEEP for f in part.finishes])[rows[:, 3]])
	return np.concatenate(corner), np.concatenate(node), np.concatenate(face), np.concatenate(always)


def stands(m):
	# The controls' places: at rest, then each at its every position, its neighbours at others
	rest = {n: float(m.controls[n].get("rest") or 0) for n in m.joints}
	yield rest
	for k in range(STANDS - 1):
		yield {n: j["keys"][(k + i) % len(j["keys"])][0] for i, (n, j) in enumerate(sorted(m.joints.items()))}


def posed(m, name, v, values):
	# Places on a node with the controls so
	import sweep
	while name:
		j = m.joints[name]
		at = np.interp(values[name], *zip(*j["keys"]))
		axis = np.asarray(j["axis"], float)
		v = v + axis * at if j["motion"] == "slide" else (v - j["at"]) @ sweep.turn(axis, at).T + j["at"]
		name = j["parent"]
	return v


def seated(m, at):
	# How far the seat's motor has taken it, mm
	j = m.joints["seat_bucket"]
	return np.asarray(j["axis"], float) * np.interp(at, *zip(*j["keys"]))


def rides(m, name):
	# Whether a node goes with the seat
	while name in m.joints and name != "seat_bucket":
		name = m.joints[name]["parent"]
	return name == "seat_bucket"


def looks(m, at):
	# Where the cockpit is seen from with the seat so: the head's places, and the mirrors' faces, shut and with the canopy up
	import canopy
	import interior
	eyes = [interior.EYE + h + seated(m, at) for h in HEADS]
	for p, face, along, rise, wide, tall, _ in canopy.faces():
		turned = lambda v: np.array([v[0], v[2], v[1]], float)
		for a, b in ((0, 0), (-0.45, -0.45), (0.45, -0.45), (0.45, 0.45), (-0.45, 0.45)):
			at = turned(np.asarray(p) + np.asarray(face) * 0.004 + np.asarray(along) * a * wide + np.asarray(rise) * b * tall) * 1000
			eyes += [at, posed(m, "canopy", at, {"canopy": 1.0})]
	return np.array(eyes)


def points(corner):
	# Places on each triangle, inside its edges: more on a large one. Yields (which triangles, their places)
	longest = np.linalg.norm(corner - np.roll(corner, 1, 1), axis=2).max(1)
	count = np.clip(np.ceil(longest / SPACING), 2, 8).astype(int)
	for n in np.unique(count):
		some = np.flatnonzero(count == n)
		w = np.array([(i + 1 / 3, j + 1 / 3, n - i - j - 2 / 3) for i in range(n) for j in range(n - i)] + [(i + 2 / 3, j + 2 / 3, n - i - j - 4 / 3) for i in range(n) for j in range(n - i - 1)]) / n
		yield some, np.einsum("wi,tik->twk", w, corner[some])


def tree(corner):
	from mathutils.bvhtree import BVHTree
	return BVHTree.FromPolygons(corner.reshape(-1, 3).tolist(), np.arange(len(corner) * 3).reshape(-1, 3).tolist(), all_triangles=True)


def kept(parts, m, tell=print):
	# {node: whether each of its faces is kept}
	from mathutils import Vector
	sys.path[:0] = [p for p in (str(HERE), str(HERE.parent)) if p not in sys.path]
	corner, node, face, always = spread(parts)
	names, seen = list(parts), always.copy()
	solid = ~np.isin(np.concatenate([np.array(p.finishes)[face[node == i]] for i, p in enumerate(parts.values())]), ("combiner",))
	a = np.radians(np.arange(-90 + FAN / 2, 90, FAN))
	fan = np.concatenate([np.stack([np.cos(e) * np.cos(b), np.cos(e) * np.sin(b), np.full(len(b), np.sin(e))], 1) for e in a for b in [np.arange(0, 2 * np.pi, np.radians(FAN) / max(np.cos(e), 0.01))]])
	rest = None
	for k, values in enumerate(stands(m)):
		places, eyes = corner.copy(), looks(m, values["seat_bucket"])
		for i, name in enumerate(names):
			if name in m.joints:
				places[node == i] = posed(m, name, places[node == i].reshape(-1, 3), values).reshape(-1, 3, 3)
		rest = places if rest is None else rest
		stand, own = tree(places[solid]), np.flatnonzero(solid)
		normal = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
		normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
		before = int(seen.sum())
		if k == 0:      # first along lines a third of a degree apart, which finds most
			for eye in eyes[[HEADS.index(h) for h in ((0, 0, 0), (-115, 125, 0), (-115, -125, 0), (35, 125, 50), (35, -125, 50), (-40, 0, -50))]]:
				start = Vector(eye)
				for way in fan.tolist():
					i = stand.ray_cast(start, way)[2]
					if i is not None:
						seen[own[i]] = True
		for some, at in points(places):
			at = at + normal[some][:, None] * 0.2
			for eye in eyes:
				ask = np.flatnonzero(~seen[some] & (((eye - places[some, 0]) * normal[some]).sum(1) > 0))
				for i in ask.tolist():
					for p in at[i]:
						way = eye - p
						far = float(np.linalg.norm(way))
						if stand.ray_cast(Vector(p), Vector(way / far), far - 1.0)[0] is None:
							seen[some[i]] = True
							break
		tell(f"unseen from the seat: stand {k}, {int(seen.sum()) - before} more seen, {int((~seen).sum())} of {len(seen)} left", flush=True)
	import shown
	seen = shown.ringed(rest / 1000, seen)
	seen = lit(rest, solid, seen, tell)
	tell(f"unseen from the seat: {int((~seen).sum())} of {len(seen)} triangles", flush=True)
	out = {}
	for i, (name, part) in enumerate(parts.items()):
		out[name] = np.zeros(len(part.faces), bool)
		np.logical_or.at(out[name], face[node == i], seen[node == i])
	return out


def lit(places, solid, seen, tell):
	# With the faces that keep the light off those seen: a line from one of them to the open air has to stop where it stopped
	from mathutils import Vector
	seen, random, own = seen.copy(), np.random.default_rng(15), np.flatnonzero(solid)
	every = tree(places[solid])
	side = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(side, axis=1)
	side = side / np.maximum(size, 1e-12)[:, None]
	for turn in range(16):
		rest = tree(places[seen & solid])
		chance = np.where(seen, np.minimum(size, 2000.0), 0)      # a large face no more than ten by ten centimetres' worth
		on = random.choice(len(places), LINES, p=chance / chance.sum())
		a, b = random.random((2, LINES))
		a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
		at = places[on, 0] + a[:, None] * (places[on, 1] - places[on, 0]) + b[:, None] * (places[on, 2] - places[on, 0]) + side[on] * 0.2
		way = random.normal(size=(LINES, 3))
		way = way / np.linalg.norm(way, axis=1)[:, None] + side[on]      # as much of it as the face takes from each direction
		way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
		new = 0
		for p, w in zip(at.tolist(), way.tolist()):
			p, w = Vector(p), Vector(w)
			if rest.ray_cast(p, w)[0] is None:
				i = every.ray_cast(p, w)[2]
				if i is not None and not seen[own[i]]:
					seen[own[i]] = True
					new += 1
		tell(f"unseen from the seat: {new} more keep the light out", flush=True)
		if new < 3 and turn > 2:
			break
	return seen
