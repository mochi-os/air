# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How the meshes bend with the wing under load, and the shading that goes with it, written into a built model. numpy only.
#
# usage: python3 -B flex.py MODEL.glb
#   gives a built model's bend its shading, in place; every other byte of its data stays as it is
import json, os, struct, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import parts as built  # noqa: E402


def leant(joint, port):
	# How far a mesh's own points rise for each g, and how steeply outward, at places so far to port of the middle: the whole of
	# the wing's bend, or on what rides a bend joint what that leaves over
	up, slope = built.rise(port)
	if joint.parent:
		home = abs(joint.origin[2])
		lift, lean = built.rise(home)
		up, slope = up - lift - lean * (np.abs(port) - home), slope - lean
	return up, slope


def bending(rig):
	return {name: joint for name, joint in rig.items() if "flex" in (joint.entry or {}).get("morphs", {})}


def bent(rig):
	# The meshes' own bend for each g, Blender's axes
	def bend(p, joint):
		q = np.array(p, float)
		q[:, 2] += leant(joint, q[:, 1])[0]
		return q

	return {name: lambda p, joint=joint: bend(p, joint) for name, joint in bending(rig).items()}


def shaded(path, rig):
	# Writes the bend's own shading. A skin that only rises, by so much at each place out, turns a normal by its height times the
	# rise's slope, inward: in step with the load, so that any g is exact. The exporter's own would be smooth over every sharp edge
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), bytearray(raw[28 + size :])

	def read(i):
		a = document["accessors"][i]
		if a["componentType"] != 5126 or a["type"] != "VEC3" or "sparse" in a:
			raise RuntimeError(f"accessor {i}: not plain places")
		return np.frombuffer(bytes(data), "<f4", a["count"] * 3, document["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, 3).astype(float)

	def stored(values):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": values.nbytes})
		data.extend(values.tobytes())
		return len(document["bufferViews"]) - 1

	own, given = bending(rig), 0
	for node in document["nodes"]:
		if node["name"] not in own or "mesh" not in node:
			continue
		joint, mesh = own[node["name"]], document["meshes"][node["mesh"]]
		which = mesh["extras"]["targetNames"].index("flex")
		for p in mesh["primitives"]:
			# the file's axes: x forward, y up, z to starboard
			out = built.metres(joint.origin)[1] - read(p["attributes"]["POSITION"])[:, 2]
			turn = np.zeros((len(out), 3), "<f4")
			turn[:, 2] = leant(joint, out)[1] * np.sign(out) * read(p["attributes"]["NORMAL"])[:, 1]
			accessor, moved = {"componentType": 5126, "count": len(turn), "type": "VEC3"}, np.flatnonzero(turn.any(1))
			if len(moved) < len(turn) / 2:      # as the exporter writes a shape that moves little of its mesh
				moved = moved if len(moved) else np.zeros(1, int)
				accessor["sparse"] = {"count": len(moved), "indices": {"bufferView": stored(moved.astype("<u4")), "componentType": 5125}, "values": {"bufferView": stored(turn[moved])}}
			else:
				accessor["bufferView"] = stored(turn)
			document["accessors"].append(accessor)
			p["targets"][which]["NORMAL"] = len(document["accessors"]) - 1
			given += 1
	if not given:
		raise RuntimeError("nothing in the file bends")
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	text = json.dumps(document, separators=(",", ":")).encode()
	text += b" " * (-len(text) % 4)
	fresh = Path(f"{path}.part")
	fresh.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)
	fresh.replace(path)
	return given


def main():
	import look
	print(f"{shaded(sys.argv[1], look.built()[1])} pieces shaded as they bend")


if __name__ == "__main__":
	main()
