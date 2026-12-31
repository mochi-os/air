# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The jet as build.py shapes it, written as a bare GLB without Blender or paint: positions, nodes, finishes by name and the wing's bend.
# What check.py, clear.py's findings and the measuring scripts run on between painted builds.
# usage: python3 plain.py OUT.glb      (OUT.json, its points file, goes beside it)
import json
import os
import struct
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

import build  # noqa: E402
import exterior  # noqa: E402
import mesh  # noqa: E402

FLOAT, WHOLE = 5126, 5125                                           # glTF's names for float32 and uint32


def engine(p):
	# Blender's axes to the file's
	return np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1)


def main(out):
	frame = build.Frame(exterior.assemble())
	points = build.points(frame)                                    # read before the parts are tidied below
	bends = {n: f for n, f in build.bent(frame).items() if n in frame.model.parts and frame.model.parts[n].faces}
	blob, views, accessors, meshes, nodes, finishes = bytearray(), [], [], [], [], []

	def put(a, kind, shape):
		a = np.ascontiguousarray(a)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes})
		blob.extend(a.tobytes() + b"\0" * (-a.nbytes % 4))
		accessors.append({"bufferView": len(views) - 1, "componentType": kind, "count": len(a), "type": shape})
		return len(accessors) - 1

	places = {n: frame.blender(j["at"]) for n, j in frame.joints.items()}
	names = list(dict.fromkeys([*frame.model.parts, *frame.joints]))
	for n in names:
		home, parent = places.get(n, np.zeros(3)), frame.joints.get(n, {}).get("parent")
		node = {"name": n, "translation": engine((home - (places.get(parent, np.zeros(3)) if parent else 0))[None])[0].tolist()}
		part = frame.model.parts.get(n)
		if part is not None and part.faces:
			part.vertices = [tuple(p) for p in frame.blender(frame.vertices[n])]
			mesh.tidy(part)
			v, by, pieces = np.array(part.vertices, float), {}, []
			for face, finish in zip(part.faces, part.finishes):
				by.setdefault(finish, []).extend((face[0], face[k], face[k + 1]) for k in range(1, len(face) - 1))
			at = put(engine(v - home).astype(np.float32), FLOAT, "VEC3")
			bend = put(engine(bends[n](v) - v).astype(np.float32), FLOAT, "VEC3") if n in bends else None
			for finish, faces in by.items():
				if finish not in finishes:
					finishes.append(finish)
				piece = {"attributes": {"POSITION": at}, "indices": put(np.array(faces, np.uint32).reshape(-1), WHOLE, "SCALAR"), "material": finishes.index(finish)}
				pieces.append(piece if bend is None else piece | {"targets": [{"POSITION": bend}]})
			meshes.append({"primitives": pieces} if bend is None else {"primitives": pieces, "extras": {"targetNames": ["flex"]}})
			node["mesh"] = len(meshes) - 1
		nodes.append(node)
	roots = []
	for k, n in enumerate(names):
		parent = frame.joints.get(n, {}).get("parent")
		(nodes[names.index(parent)].setdefault("children", []) if parent else roots).append(k)
	document = {
		"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": roots}], "nodes": nodes, "meshes": meshes, "materials": [{"name": f} for f in finishes],
		"accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
	}
	head = json.dumps(document).encode()
	head += b" " * (-len(head) % 4)
	Path(out).write_bytes(b"glTF" + struct.pack("<II", 2, 28 + len(head) + len(blob)) + struct.pack("<I", len(head)) + b"JSON" + head + struct.pack("<I", len(blob)) + b"BIN\0" + blob)
	Path(out).with_suffix(".json").write_text(json.dumps(build.described(frame, bends, points), indent="\t") + "\n")
	print(len(names), "nodes,", len(finishes), "finishes")


if __name__ == "__main__":
	main(sys.argv[1])
