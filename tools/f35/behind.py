# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Faces the open sky sees from behind, which the engine leaves undrawn, so that the eye passes through them: shut, with everything open, and
# with the surfaces at each end of their travel. ../ford/sides.py's test, with what the F-35 needs: its surfaces at their real travels, since the
# points file's keys run half a turn either way, and each ray begun a hair behind its face, since 2 mm is past the skin a thin lip lines.
# Judge what it lists by the opening it is seen through and how wide that is: a sliver past a raised lid's edge is no fault.
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P behind.py -- MODEL.glb POINTS.json
import collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "ford"), os.path.join(HERE, "..", "verify")]
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import sides  # noqa: E402
import stacks  # noqa: E402

INCH = 0.0254
HAIR = 1e-4        # m
LEAST = 0.2 * INCH**2        # the smallest face looked at
TRAVEL = {"slat": (0, 0.52), "trailing": (-0.43, 0.61), "aileron": (-0.43, 0.52), "rudder": (-0.52, 0.52), "stabilator": (-0.42, 0.42)}        # rad
POSES = (("shut", None, "rest"), ("open", None, "far"), ("surfaces down", 1, "rest"), ("surfaces up", 0, "rest"))


def posed(points, end, which):
	# The surfaces at one end of their travel, or level, and the rest at one of stacks.py's poses
	joints = {}
	for name, joint in points["joints"].items():
		if "drive" not in joint or joint["drive"] == "load":        # unbent: a joint bent without its wing's shape stands off it
			continue
		travel = TRAVEL.get(joint["drive"].split(".")[0])
		if travel:
			joint = {**joint, "keys": [[k, travel[end] if end is not None else 0] for k in (0, 1)]}
		elif joint["drive"].startswith("steering"):
			joint = {**joint, "keys": [[-0.5, -0.5], [0.5, 0.5]]}
		joints[name] = joint
	return stacks.poses({**points, "joints": joints})[which]


def seen(tris):
	# (index, how many of the rays) of each face whose back the sky reaches
	rays = sides.hemisphere()
	tree = BVHTree.FromPolygons([Vector(v) for v in tris.reshape(-1, 3)], np.arange(len(tris) * 3).reshape(-1, 3).tolist(), all_triangles=True)
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	area = np.linalg.norm(n, axis=1) / 2
	n /= np.maximum(2 * area, 1e-15)[:, None]
	u = np.cross(n, np.where(np.abs(n[:, 2:3]) < 0.9, [[0, 0, 1.0]], [[1.0, 0, 0]]))
	u /= np.maximum(np.linalg.norm(u, axis=1), 1e-12)[:, None]
	w, middle = np.cross(n, u), tris.mean(1)
	for i in np.flatnonzero(area > LEAST):
		start = Vector(middle[i] - n[i] * HAIR)
		free = sum(tree.ray_cast(start, Vector(r[0] * u[i] + r[1] * w[i] - r[2] * n[i]))[0] is None for r in rays)
		# a sheet of two faces back to back shows the other one
		if free and not any(j != i and n[j] @ n[i] < -0.99 for _, _, j, _ in tree.find_nearest_range(Vector(middle[i]), 2 * HAIR)):
			yield i, free, area[i], n[i], middle[i]


def main():
	model, path = sys.argv[sys.argv.index("--") + 1 :][:2]
	points, glb, shades = json.load(open(path)), stacks.verify.Model(model), stacks.paints(model)
	places = {}        # by part, paint, foot of station, reach and height, and facing: each face's size, rays and poses
	for label, end, which in POSES:
		tris, nodes, paints = stacks.triangles(glb, posed(points, end, which))[:3]
		single = np.array([not any(shades.get(p, (True, False))) for p in map(str, paints)])        # neither drawn from both sides nor seen through
		clear = np.array([bool(shades.get(str(p), (True, False))[1]) for p in paints])
		tris, nodes, paints, single = np.asarray(tris)[~clear], np.asarray(nodes)[~clear], np.asarray(paints)[~clear], single[~clear]
		count = 0
		for i, free, area, way, at in seen(tris):
			if not single[i]:
				continue
			count += 1
			s, y, z = points["frame"]["station"] - at[0] / INCH, -at[2] / INCH, at[1] / INCH
			side = 1 if y >= 0 else -1
			key = (str(nodes[i]), str(paints[i]), round(s / 12), round(abs(y) / 12), round(z / 12), round(way[0]), round(-way[2] * side), round(way[1]))
			face = places.setdefault(key, {}).setdefault((round(s, 1), round(y, 1), round(z, 1)), [area / INCH**2, 0, set()])
			face[1] = max(face[1], free)
			face[2].add(label)
		print(f"{label}: {len(tris)} faces, {count} seen from behind", flush=True)
	rows = []
	for (node, material, *_, aft, out, up), faces in places.items():
		at, sizes, free = np.abs(list(faces)), np.array([f[0] for f in faces.values()]), np.array([f[1] for f in faces.values()])
		heights = np.array(list(faces))[:, 2]
		poses = ", ".join(sorted(set().union(*(f[2] for f in faces.values()))))
		rows.append((float(sizes @ free), f"{node} {material}: {len(faces)} faces, {sizes.sum():.1f} in2, {free.max()} of the rays, s {at[:, 0].min():.0f}..{at[:, 0].max():.0f} "
			f"|y| {at[:, 1].min():.0f}..{at[:, 1].max():.0f} z {heights.min():.0f}..{heights.max():.0f}, facing aft, out, up {aft, out, up}: {poses}", sizes.sum()))
	print(f"in all {sum(r[2] for r in rows):.0f} in2 in {len(rows)} places")
	for _, told, _ in sorted(rows, key=lambda r: -r[0])[:90]:
		print(told)


if __name__ == "__main__":
	main()
