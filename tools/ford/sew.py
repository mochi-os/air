# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""The finished model with every plate's edge given the corners that lie part way along it (../seams.py), so that
nothing shows through the seams: build.py's last step on the painted model. What moves together is sewn together: all
that never moves, and what rides each joint. Shapes, shading, paint and parts stay as they were. The plates are cut into
lengths first: a hundred corners along an edge 78 m long, all joined to the one corner across, made needles as long, and
hairs of sky showed between them close by.

usage: python3 -I sew.py IN.glb SHIP.json OUT.glb"""
import json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import pack  # noqa: E402
import seams  # noqa: E402

LENGTH = 10.0   # metres: a triangle reaching farther than this along any of the ship's axes is cut where the axis passes its multiples. Of 6, 7, 8 and 10 the one that leaves the fewest sides open (13; at 7 and 8, 33 and 35, a cut falling beside corners millimetres apart)
BESIDE = 1e-3   # metres: a corner this near such a place stands on it


def gathered(gltf, binary, joints):
	# Every triangle's corners in the ship's frame, their normals and UVs, the joint it rides (0: none) and its primitive; the primitives, each
	# with where its node stands
	parent, world = pack.tree(gltf)
	places, normals, uvs, group, owner, primitives = [], [], [], [], [], []
	for i, n in enumerate(gltf["nodes"]):
		if "mesh" not in n:
			continue
		assert np.array_equal(world[i][:3, :3], np.eye(3)), f"{n['name']} is turned"
		joint = i
		while joint is not None and gltf["nodes"][joint].get("name") not in joints:
			joint = parent.get(joint)
		for p in gltf["meshes"][n["mesh"]]["primitives"]:
			at = {k: pack.accessor(gltf, binary, a).astype(float) for k, a in p["attributes"].items()}
			assert set(at) <= {"POSITION", "NORMAL", "TEXCOORD_0"} and "indices" in p, f"{n['name']} carries more than places, normals and UVs"
			index = pack.accessor(gltf, binary, p["indices"]).astype(int).reshape(-1, 3)
			places.append((at["POSITION"] + world[i][:3, 3])[index])
			normals.append(at["NORMAL"][index])
			uvs.append(at["TEXCOORD_0"][index] if "TEXCOORD_0" in at else np.zeros((len(index), 3, 2)))
			group.append(np.full(len(index), 0 if joint is None else joint + 1))
			owner.append(np.full(len(index), len(primitives)))
			primitives.append((p, world[i][:3, 3]))
	return *(np.concatenate(a) for a in (places, normals, uvs, group, owner)), primitives


def opened(data, joints):
	# The sides left open by a corner part way along them, {(triangle, side): corners}, by the triangles' order in the file
	gltf, binary = pack.read(data)
	places, _, _, group, _, _ = gathered(gltf, binary, set(joints))
	return seams.gaps(places, group)


def longest(data):
	# How far any triangle reaches along one of the ship's axes
	places = gathered(*pack.read(data), set())[0]
	return float(np.ptp(places, axis=1).max())


def shortened(places, carried, length=LENGTH):
	# The triangles cut into lengths: their places, each of `carried` cut the same way, and the triangle each came from
	widths = np.cumsum([3] + [c.shape[2] for c in carried])
	whole, source = np.concatenate([places, *carried], axis=2), np.arange(len(places))
	for axis in range(3):
		while True:
			at = whole[:, :, axis]
			low, high = at.min(1), at.max(1)
			middle = np.round((low + high) / 2 / length) * length   # the multiple nearest its middle
			cut = (high - low > length + 2 * BESIDE) & (low < middle - BESIDE) & (high > middle + BESIDE)
			if not cut.any():
				break
			made, of = [whole[~cut]], [source[~cut]]
			for corners, place, t in zip(whole[cut], middle[cut], source[cut]):
				pieces = _halves(corners, corners[:, axis] - place)
				made.append(pieces)
				of.append(np.full(len(pieces), t))
			whole, source = np.concatenate(made), np.concatenate(of)
	return whole[:, :, :3], [whole[:, :, a:b] for a, b in zip(widths, widths[1:])], source


def _halves(corners, off):
	# A triangle cut where `off`, its corners' distances from a plane, passes nought, each side's pieces wound as it was
	off = np.where(np.abs(off) <= BESIDE, 0, off)
	pieces = []
	for side in (1, -1):
		ring = []
		for k in range(3):
			a, b = off[k] * side, off[(k + 1) % 3] * side
			if a >= 0:
				ring.append(corners[k])
			if a * b < 0:
				ring.append(corners[k] + (corners[(k + 1) % 3] - corners[k]) * (a / (a - b)))
		pieces += [np.stack([ring[0], ring[k], ring[k + 1]]) for k in range(1, len(ring) - 1)]
	return np.stack(pieces)


def sewn(data, joints):
	# The model's bytes sewn, and how many triangles that added. A primitive nothing touched keeps its own data
	gltf, binary = pack.read(data)
	assert len({n["mesh"] for n in gltf["nodes"] if "mesh" in n}) == sum("mesh" in n for n in gltf["nodes"]), "two parts share a mesh"
	places, normals, uvs, group, owner, primitives = gathered(gltf, binary, set(joints))
	short, carried, first = shortened(places, (normals, uvs))
	new, (normal, uv), source = seams.sealed(short, group[first], carried)
	source = first[source]
	normal = normal / np.maximum(np.linalg.norm(normal, axis=2, keepdims=True), 1e-12)
	out = pack.Writer()
	for image in gltf.get("images", []):
		view = gltf["bufferViews"][image["bufferView"]]
		image["bufferView"] = out.view(binary[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]])
	accessors = gltf["accessors"]
	for k, (p, stands) in enumerate(primitives):
		mine = np.flatnonzero(owner[source] == k)
		mine = mine[np.argsort(source[mine], kind="stable")]
		at = p["attributes"]
		if np.array_equal(source[mine], np.flatnonzero(owner == k)) and np.array_equal(new[mine], places[source[mine]]):
			values, index = {name: pack.accessor(gltf, binary, a) for name, a in at.items()}, pack.accessor(gltf, binary, p["indices"])
		else:
			assert len(mine), "a part sewn away"
			corners = np.concatenate([new[mine] - stands, normal[mine], uv[mine]], axis=2).reshape(-1, 8).astype(np.float32) + np.float32(0)
			corners, index = np.unique(corners, axis=0, return_inverse=True)
			values = {name: corners[:, some] for name, some in (("POSITION", slice(0, 3)), ("NORMAL", slice(3, 6)), ("TEXCOORD_0", slice(6, 8))) if name in at}
			index = index.reshape(-1).astype(np.uint32 if len(corners) > 65535 else np.uint16)
		kind = {np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[index.dtype]
		p["attributes"] = {name: out.accessor(np.ascontiguousarray(v), accessors[at[name]], 34962) for name, v in values.items()}
		p["indices"] = out.accessor(index, {"componentType": kind, "type": "SCALAR"}, 34963)
	gltf["accessors"], gltf["bufferViews"] = out.accessors, out.views
	blob = b"".join(out.chunks)
	gltf["buffers"] = [{"byteLength": len(blob)}]
	return pack.write(gltf, blob), len(new) - len(places)


def main():
	source, ship, target = map(Path, sys.argv[1:])
	data, more = sewn(source.read_bytes(), json.loads(ship.read_text())["joints"])
	target.write_bytes(data)
	print(f"{more} triangles more, so that plates are no longer than {LENGTH:g} m and meet corner to corner")


if __name__ == "__main__":
	main()
