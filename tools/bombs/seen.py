# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Which parts of a weapon's or rack's build show the back of a face to anyone, for pack.py, which draws only those on both sides:
some line of sight from outside meets it, wherever the moving parts stand along their drives, and with whatever stays behind with
the jet (its `show` joints) gone.

usage: blender -b --factory-startup --python-exit-code 1 -P seen.py -- BUILD.glb BUILD.json OUT.json
OUT.json: the parts' names."""
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_pack", HERE.parent / "ford" / "pack.py")   # its GLB reader
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)

STEPS = (0.0, 0.25, 0.5, 0.75, 1.0)     # of each drive's travel
# A narrow slit shows a thin strip of a face to a narrow fan of eyes, which a few points all looked from along the same lines
# miss: the lines are spread among many points, so that each looks its own way
APART, LEAST = 0.005, 12                # metres between the points looked from on a face, and how many there are on the smallest
LINES, EACH = 4096, 64                  # directions, evenly round the sphere, and how many of them each point looks along
HITS = 1                                # lines of sight that must reach a back before it counts: 1 finds the finest crack
SPECK = 0.05                            # cm2 of a part's backs that must show before it counts: less is what a line finds down a crack
CLEAR = 1e-5                            # metres off the face a line starts
GRAZE = 0.03                            # the least a line leans off the face, as its sine: flatter, no one can tell it is there


def scheduled(keys, x):
	return float(np.interp(x, [k[0] for k in keys], [k[1] for k in keys]))


def turn(axis, angle):
	x, y, z = np.array(axis, float) / np.linalg.norm(axis)
	c, s, t = math.cos(angle), math.sin(angle), 1 - math.cos(angle)
	return np.array([[t * x * x + c, t * x * y - s * z, t * x * z + s * y], [t * x * y + s * z, t * y * y + c, t * y * z - s * x], [t * x * z - s * y, t * y * z + s * x, t * z * z + c]])


def posed(gltf, joints, share):
	"""Each node's place with every moving part a share of the way along its drive, as hang.ts `pose` sets them."""
	parent, _ = ford.tree(gltf)
	own = {}
	for i, node in enumerate(gltf["nodes"]):
		M = np.array(ford.local(node), float)
		joint = joints.get(node.get("name"))
		if joint and joint["motion"] != "show":
			keys = joint["keys"]
			amount = scheduled(keys, keys[0][0] + share * (keys[-1][0] - keys[0][0]))
			if joint["motion"] == "rotate":
				M[:3, :3] = turn(joint["axis"], amount)
			elif joint["motion"] == "slide":
				M[:3, 3] += np.array(joint["axis"], float) / np.linalg.norm(joint["axis"]) * amount
			elif joint["motion"] == "scale":
				M[:3, :3] = np.eye(3) * amount
			else:
				raise ValueError(f"{node['name']}: moves by {joint['motion']}")
		own[i] = M

	def world(i):
		return world(parent[i]) @ own[i] if i in parent else own[i]
	return {i: world(i) for i in own}


def faces(gltf, binary):
	"""Every triangle in its node's frame, (faces, 3, 3), and its node, in the file's order."""
	corners, nodes = [], []
	for i, node in enumerate(gltf["nodes"]):
		for p in gltf["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
			places = ford.accessor(gltf, binary, p["attributes"]["POSITION"]).astype(float)
			index = ford.accessor(gltf, binary, p["indices"]).astype(np.int64).reshape(-1, 3)
			corners.append(places[index])
			nodes.append(np.full(len(index), i))
	return np.concatenate(corners), np.concatenate(nodes)


def directions(count):
	k = np.arange(count)
	z = 1 - 2 * (k + 0.5) / count
	r, a = np.sqrt(1 - z * z), k * math.pi * (3 - math.sqrt(5))
	return np.stack([r * np.cos(a), r * np.sin(a), z], 1)


def points(face, area):
	"""Where on a face to look from: its middle, then evenly all over it, out to its edges."""
	k = np.arange(max(LEAST, math.ceil(area / APART ** 2)))
	u, v = (0.5 + k * 0.7548776662466927) % 1, (0.5 + k * 0.5698402909980532) % 1     # each next point falls where the last ones left most room
	over = u + v > 1
	u, v = np.where(over, 1 - u, u), np.where(over, 1 - v, v)
	u[0] = v[0] = 1 / 3
	return face[0] + u[:, None] * (face[1] - face[0]) + v[:, None] * (face[2] - face[0])


def reached(tree, normal, spots, lines, ways, Vector):
	"""Whether as many lines of sight as HITS reach the side of a face this normal points from."""
	leaves, hits = lines @ normal > GRAZE, 0
	for k, q in enumerate(spots):
		start, first = Vector(q + normal * CLEAR), k * EACH % LINES
		for i in range(first, first + EACH):
			if leaves[i] and tree.ray_cast(start, ways[i])[0] is None:
				hits += 1
				if hits == HITS:
					return True
	return False


def look(gltf, binary, joints, steps=STEPS):
	"""The parts whose backs show, and how many cm2 of each were found before it was told."""
	from mathutils import Vector
	from mathutils.bvhtree import BVHTree
	corners, nodes = faces(gltf, binary)
	stays = {i for i, n in enumerate(gltf["nodes"]) if joints.get(n.get("name"), {}).get("motion") == "show"}
	kept = np.isin(nodes, list(stays))
	seen, shown = np.zeros(len(corners), bool), np.zeros(len(gltf["nodes"]))
	lines = np.random.default_rng(0).permutation(directions(LINES))
	ways = [Vector(d) for d in lines]
	moving = any(j["motion"] != "show" for j in joints.values())
	for share in steps if moving else (0.0,):
		world = posed(gltf, joints, share)
		M = np.array([world[i] for i in nodes])
		placed = np.einsum("fij,fkj->fki", M[:, :3, :3], corners) + M[:, None, :3, 3]
		normal = np.cross(placed[:, 1] - placed[:, 0], placed[:, 2] - placed[:, 0])
		size = np.linalg.norm(normal, axis=1)
		normal /= np.maximum(size, 1e-30)[:, None]
		whole = np.arange(3 * len(placed)).reshape(-1, 3)
		tree = lambda some: BVHTree.FromPolygons([Vector(v) for v in placed.reshape(-1, 3)], whole[some].tolist(), all_triangles=True)
		left, carried = tree(~kept), tree(np.ones(len(placed), bool)) if kept.any() else None
		for f in np.flatnonzero(size > 1e-14):
			if not seen[f] and shown[nodes[f]] <= SPECK and reached(carried if kept[f] else left, -normal[f], points(placed[f], size[f] / 2), lines, ways, Vector):
				seen[f] = True
				shown[nodes[f]] += size[f] / 2e-4
	return {gltf["nodes"][i]["name"]: float(shown[i]) for i in np.flatnonzero(shown > SPECK)}


def main():
	build, joints, out = sys.argv[sys.argv.index("--") + 1:][:3]
	gltf, binary = ford.read(Path(build).read_bytes())
	seen = look(gltf, binary, json.loads(Path(joints).read_text())["joints"])
	Path(out).write_text(json.dumps(sorted(seen)))
	print(f"SEEN {Path(build).stem}: the backs of {', '.join(f'{name} ({area:.2f} cm2)' for name, area in sorted(seen.items())) or 'nothing'}")


if __name__ == "__main__":
	main()
