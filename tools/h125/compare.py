# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds the painted H125, thinned and without its unseen faces (unseen.py), to
# the plain build it came from: lines of sight from all round it, with its doors
# shut and open, its rotors still and turning, and from both front seats with the
# cockpit in place, have to meet something at the same distance in both. The game
# draws no face from its back, so a line goes on through one to what is drawn, and
# is told of where that lies so far past the back that the gap would show.
#
# With --cockpit it holds the thinned cockpit (cockpit/thin.py) to the one it came
# from, from the seats.
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P compare.py -- PLAIN.glb PAINTED.glb POINTS.json COCKPIT.glb [LINES]
#        ... -- --cockpit PLAIN.glb THINNED.glb
import sys
from pathlib import Path

import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import check  # noqa: E402
import unseen  # noqa: E402

NEAR, ROUND = 0.0015, 0.006   # metres the skin may have moved along a line; and past a rounded edge the line grazes
ON = 0.00005   # metres apart, two faces lie on each other
EDGE = 0.001   # metres: a line that passes this near an outline may fall either side of it, since the outline moved by less
MOST = 0.0001   # the share of lines that may meet another thing for no such reason


def tree(places):
	return BVHTree.FromPolygons(places.reshape(-1, 3).tolist(), np.arange(len(places) * 3).reshape(-1, 3).tolist(), all_triangles=True)


def drawn(tree_, eye, way):
	"""The first face a line meets from its front, how far off, and how far before it the line met another's back."""
	start, back = 0.0, None
	for _ in range(60):
		place, normal, _, far = tree_.ray_cast(eye + way * start, way)
		if place is None:
			return None, 0.0, back
		# or from its back with another's front lying on it, which is drawn there
		if normal.dot(way) <= 0.02 or any(n.dot(way) <= 0.02 for _, n, _, _ in tree_.find_nearest_range(place, ON)):
			return place, start + far, back
		if back is None:
			back = (start + far, place)
		start += far + 1e-6
	raise ValueError(f"a line from {tuple(eye)} met 60 backs")


def grazing(eye, way, one, two, p, q):
	"""Whether a line as near as EDGE meets in either build what this one meets in the other."""
	side = way.orthogonal().normalized()
	for k in range(8):
		by = (side if k % 2 else side * 0.5) * EDGE
		by.rotate(Quaternion(way, k * np.pi / 4))
		for tree_, want in ((two, p), (one, q)):
			met = drawn(tree_, eye + by, way)
			if (met[0] is None) == (want[0] is None) and (want[0] is None or abs(met[1] - want[1]) < ROUND):
				return True
	return False


def held(told, places, one, two, eyes, count, random):
	"""Casts lines from the eyes, or from all round, at points on the plain faces and tells how far apart the two are met."""
	size = np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1)
	at = places[random.choice(len(places), count, p=np.sqrt(size) / np.sqrt(size).sum())].mean(1) + random.normal(0, 0.004, (count, 3))
	if eyes is not None:
		eye = eyes[random.integers(len(eyes), size=count)]
	else:
		way = random.normal(size=(count, 3))
		eye = at + way / np.linalg.norm(way, axis=1)[:, None] * 14
	off, met, backs, graze = [], 0, ([], []), 0
	for e, a in zip(eye.tolist(), at.tolist()):
		e = Vector(e)
		w = (Vector(a) - e).normalized()
		p, q = drawn(one, e, w), drawn(two, e, w)
		if p[0] is None and q[0] is None and p[2] is None and q[2] is None:
			continue
		met += 1
		for hit, list_ in zip((p, q), backs):
			if hit[2] and (hit[0] is None or hit[1] - hit[2][0] > NEAR):
				list_.append(tuple(hit[2][1]))
		far = 0.0 if p[0] is None and q[0] is None else 99.0 if p[0] is None or q[0] is None else abs(p[1] - q[1])
		if far > ROUND and grazing(e, w, one, two, p, q):
			graze += 1
		elif far > NEAR:
			off.append((far, tuple(p[0] if p[0] is not None else q[0]), q[0] is None))
	wide = [o for o in off if o[0] > ROUND]
	bad = len(wide) > MOST * met or met < count / 10
	print(f"{'FAIL' if bad else 'ok  '} {told}: {met} lines met it, {graze} beside an outline, {len(off)} over {NEAR * 1000:.1f} mm apart, {len(wide)} ({len(wide) / max(met, 1):.3%}) over {ROUND * 1000:.0f} mm, {sum(o[2] for o in wide)} through a hole", flush=True)
	for far, where, hole in sorted(wide, reverse=True)[:6]:
		print("      ", f"{far * 1000:.0f} mm", "hole" if hole else "", [int(round(v)) for v in check.millimetres(np.array(where))], flush=True)
	turned = len(backs[1]) > MOST * met
	print(f"{'FAIL' if turned else 'ok  '} {told}, faces seen through from their backs: {len(backs[1])}, and {len(backs[0])} in the plain build", flush=True)
	for where in backs[1][:: max(1, len(backs[1]) // 8)][:8]:
		print("       a back at", [int(round(v)) for v in check.millimetres(np.array(where))], flush=True)
	return bad or turned


def main():
	given = sys.argv[sys.argv.index("--") + 1:]
	random, heads = np.random.default_rng(7), np.array(unseen.HEADS)
	if given[0] == "--cockpit":
		plain, thinned = (unseen.inside(f) for f in given[1:3])
		sys.exit(1 if held("the cockpit, from the seats", plain, tree(plain), tree(thinned), heads, 200000, random) else 0)
	plain, painted, points, cockpit, *more = given
	count, inner, bad = int(more[0]) if more else 960000, unseen.inside(cockpit), False
	crafts = [check.Craft(f, points) for f in (plain, painted)]

	def solid(craft, pose, seat):
		places, node, finish = craft.posed(pose, only=[n for n in craft.number if n not in ("registration", "rotor_main_disc", "rotor_tail_disc", *(("cockpit",) if seat else ()))])
		places = places[~np.isin(finish, unseen.CLEAR)]
		return np.concatenate([places, inner]) if seat else places
	for seat, pose in [(False, p) for p in unseen.POSES] + [(True, unseen.POSES[0]), (True, unseen.POSES[1])]:
		one, two = (solid(c, pose, seat) for c in crafts)
		bad |= held(f"{'the seats' if seat else 'outside'}, {', '.join(list(pose)[:3]) or 'at rest'}", one, tree(one), tree(two), heads if seat else None, count, random)
	sys.exit(1 if bad else 0)


main()
