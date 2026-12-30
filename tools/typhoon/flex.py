# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How the wing bends under load, in the working frame of airframe.py: a rise
# growing with the square of the span outboard of the body, straight in the load.
# No source gives it. Guessed for a stiff delta: 110 mm at the tip at 9 g. What
# hangs on the wing rides it as one stiff piece each. numpy only.
import json
import struct
from pathlib import Path

import numpy as np

ROOT, TIP = 1000.0, 5475.0
RISE = 110.0 / 9     # at the tip, for each g
LOADS = (-3.0, 9.0)


def bent(points, load=1.0):
	# Places on the wing, moved as it bends
	p = np.array(points, float)
	t = np.clip((np.abs(p[..., 1]) - ROOT) / (TIP - ROOT), 0, None)
	p[..., 2] += RISE * load * t * t
	return p


def riding(points, origin):
	# The turn about an axis at `origin`, and the slide, that best carry a stiff piece along with the
	# wing at 1 g: (axis, angle, direction, distance, the most any point is left behind)
	a, b, o = np.asarray(points, float), bent(points), np.asarray(origin, float)
	u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
	turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	angle = float(np.arccos(np.clip((np.trace(turn) - 1) / 2, -1, 1)))
	axis = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / (2 * np.sin(angle))
	move = b.mean(0) + turn @ (o - a.mean(0)) - o
	left = float(np.linalg.norm(a @ turn.T + (b.mean(0) - turn @ a.mean(0)) - b, axis=1).max())
	return axis, angle, move / np.linalg.norm(move), float(np.linalg.norm(move)), left


def carried(name, vertices, joints):
	# The vertices of everything below a joint
	below = {name}
	for n in joints:     # a joint's parent is always named before it
		if joints[n]["parent"] in below:
			below.add(n)
	return np.concatenate([vertices[n] for n in below if n in vertices and len(vertices[n])])


def fill(vertices, joints):
	# The rested model's `bend` joints given their axis, direction and keys [load, turn, slide]
	worst = {}
	for name, joint in joints.items():
		if joint.get("motion") == "bend":
			axis, angle, direction, distance, left = riding(carried(name, vertices, joints), joint["at"])
			joint |= {"axis": axis, "direction": direction, "drive": "load", "keys": [[v, v * angle, v * distance] for v in LOADS]}
			worst[name] = left * LOADS[1]
	return worst


def opened(path):
	# A built file's document, its data, and what reads an accessor as rows so many wide
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), raw[28 + size :]

	def read(i, wide):
		a = document["accessors"][i]
		kind = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
		return np.frombuffer(data, kind, a["count"] * wide, document["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)
	return document, data, read


def shade(path, origin):
	# Writes how each corner's shading turns with the bend at 1 g into a built file, from bent() itself, 0.1 mm either way along
	# the skin: asked for it, Blender's exporter smooths the shading at rest over every sharp edge too. origin: the file's, in the
	# working frame. After the F-16's
	document, data, read = opened(path)
	data, unit = bytearray(data), lambda v: v / np.linalg.norm(v, axis=1)[:, None]
	ours = lambda v: np.stack([-v[:, 0], v[:, 2], v[:, 1]], 1)     # to aft, starboard, up from the engine's x, y, z
	nodes = document["nodes"]
	above = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
	for i, node in enumerate(nodes):
		at, k = np.zeros(3), i
		while k is not None:
			at, k = at + nodes[k].get("translation", (0, 0, 0)), above.get(k)
		for piece in [p for p in document["meshes"][node["mesh"]]["primitives"] if p.get("targets")] if "mesh" in node else []:
			places, normal = (read(piece["attributes"][k], 3).astype(float) for k in ("POSITION", "NORMAL"))
			places, normal = ours(places + at) * 1000 + origin, unit(ours(normal))
			one = unit(np.cross(normal, np.eye(3)[np.abs(normal).argmin(1)]))
			along = [bent(places + 0.1 * v) - bent(places - 0.1 * v) for v in (one, np.cross(normal, one))]
			turn = unit(np.cross(*along)) - normal
			turn = np.stack([-turn[:, 0], turn[:, 2], turn[:, 1]], 1).astype("<f4").tobytes()
			data += b"\0" * (-len(data) % 4)
			document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(turn)})
			document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126, "count": len(places), "type": "VEC3"})
			piece["targets"][0]["NORMAL"] = len(document["accessors"]) - 1
			data += turn
	document["buffers"][0]["byteLength"] = len(data)
	text = json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode()
	text += b" " * (-len(text) % 4)
	data += b"\0" * (-len(data) % 4)
	Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)
