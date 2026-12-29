# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The light on a bent wing: Blender writes where each corner of a wing goes as the load bends it, and this writes how
# far the way it faces turns with it, from the bend itself. Asked for that, Blender's exporter works the resting
# normals out afresh as well, smooth over every sharp edge.
import json
import struct
from pathlib import Path

import numpy as np

from mesh import unit

AXES = np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]], float)   # the file's ahead, up and starboard from the working frame's aft, out and up


def turned(path, rig):
	# Every other byte stays as it was. A corner's two ways along the skin are carried 0.1 mm either way through the bend
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), bytearray(raw[28 + size :])

	def read(number):
		a = document["accessors"][number]
		if (a["componentType"], a["type"]) != (5126, "VEC3"):
			raise ValueError(f"{path}: accessor {number} holds no plain directions or places")
		view = document["bufferViews"][a["bufferView"]]
		return np.frombuffer(bytes(data), "<f4", a["count"] * 3, view.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3).astype(float) @ AXES

	done = 0
	for node in document["nodes"]:
		if node.get("name") not in rig.rides or "mesh" not in node:
			continue
		for piece in document["meshes"][node["mesh"]]["primitives"]:
			target, = piece["targets"]
			at, facing = read(piece["attributes"]["POSITION"]) + rig.origin[node["name"]], unit(read(piece["attributes"]["NORMAL"]))
			one = unit(np.cross(facing, np.eye(3)[np.abs(facing).argmin(1)]))
			ways = [rig.bent(node["name"], at + 1e-4 * v) - rig.bent(node["name"], at - 1e-4 * v) for v in (one, np.cross(facing, one))]
			turn = ((unit(np.cross(*ways)) - facing) @ AXES.T).astype("<f4").tobytes()
			data += b"\0" * (-len(data) % 4)
			document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(turn)})
			document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": 5126, "count": len(at), "type": "VEC3"})
			target["NORMAL"] = len(document["accessors"]) - 1
			data += turn
			done += 1
	if not done:
		raise ValueError(f"{path}: no wing that bends")
	data += b"\0" * (-len(data) % 4)
	document["buffers"][0]["byteLength"] = len(data)
	text = json.dumps(document, separators=(",", ":")).encode()
	text += b" " * (-len(text) % 4)
	Path(path).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)
	return done


def creased(corners, normal, edge, many):
	# Which of a mesh's `many` edges have faces shaded two ways at either end. edge: each triangle's three, each from its corner to the next
	after = np.roll(corners, -1, 1)
	pair = np.stack([normal, np.roll(normal, -1, 1)], 2).reshape(-1, 2, 3)      # at the edge's start and its end
	pair = np.where((corners > after).reshape(-1, 1, 1), pair[:, ::-1], pair)
	first = np.zeros(many, int)
	first[edge] = np.arange(len(edge))
	out = np.zeros(many, bool)
	out[edge[(np.abs(pair - pair[first[edge]]) > 0.002).any((1, 2))]] = True
	return out


def held(name, finish, have, want):
	# One part's corners as they face against how they were given, either in one frame, to the file's own rounding
	lean = np.degrees(np.arccos(np.clip((have * want).sum(-1), -1, 1)))
	off = ~(lean < 0.1)
	if off.any():
		raise RuntimeError(f"{name}: {off.sum()} corners of {finish} shaded otherwise than they were given, by up to {np.nanmax(lean):.1f} degrees")


def upheld(path, given):
	# Every corner's shading in the file against what its part was given: {part: (normals by triangle and corner, the material
	# each triangle wears)}. A mesh in Blender can go on reading its normals from memory it has freed, and exports those
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), raw[28 + size :]
	nodes = {node["name"]: node for node in document["nodes"]}

	def read(number, wide):
		a = document["accessors"][number]
		kind = {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]
		return np.frombuffer(data, kind, a["count"] * wide, document["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)

	for name, (normal, worn) in given.items():
		for piece in document["meshes"][nodes[name]["mesh"]]["primitives"]:
			finish = document["materials"][piece["material"]]["name"]
			want = unit(normal[worn == finish]) @ AXES.T
			wrote = read(piece["attributes"]["NORMAL"], 3)[read(piece["indices"], 1)[:, 0]].reshape(-1, 3, 3)
			if wrote.shape != want.shape:
				raise RuntimeError(f"{name}: {len(wrote)} triangles of {finish} in the file, of {len(want)}")
			held(name, f"{finish} in the file", wrote, want)
