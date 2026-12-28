# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How the wing bends under load, in exterior.py's frame (FS, BL, WL, inches): a
# rise growing with the square of the span outboard of its root, straight in the
# load. No source gives it. Guessed for a short thin wing with a missile on its
# tip: 6 in at the tip at 9 g. What hangs on the wing rides it as one stiff piece
# each. numpy only.
import json, struct
from pathlib import Path

import numpy as np

INCH = 0.0254
ROOT, TIP = 54.3, 180.0
RISE = 6.0 / 9     # at the tip, for each g
LOADS = (-3.0, 9.0)


def bent(points, load=1.0):
	# Places on the wing, moved as it bends
	p = np.array(points, float)
	t = np.clip((np.abs(p[..., 1]) - ROOT) / (TIP - ROOT), 0, None)
	p[..., 2] += RISE * load * t * t
	return p


def riding(points, origin, slide=None):
	# The turn about an axis at `origin`, and the slide, that best carry a stiff piece along with the
	# wing at 1 g: (axis, angle, direction, distance, the most any point is left behind). slide: where another
	# piece it stays joined to takes its origin; it then turns about a line fore and aft alone, or their chords part
	a, b, o = np.asarray(points, float), bent(points), np.asarray(origin, float)
	one, two = (a.mean(0), b.mean(0)) if slide is None else (o, o + slide)
	u, _, v = np.linalg.svd((a - one).T @ (b - two))
	turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	if slide is not None:
		(y, z), (far, up) = (a - one)[:, 1:].T, (b - two)[:, 1:].T
		roll = np.arctan2((y * up - z * far).sum(), (y * far + z * up).sum())
		turn = np.array([[1, 0, 0], [0, np.cos(roll), -np.sin(roll)], [0, np.sin(roll), np.cos(roll)]])
	twist = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2     # the axis by the turn's sine, which a small turn keeps
	angle = float(np.arcsin(np.clip(np.linalg.norm(twist), 0, 1)))
	axis = twist / np.linalg.norm(twist)
	move = two + turn @ (o - one) - o
	left = float(np.linalg.norm(a @ turn.T + (two - turn @ one) - b, axis=1).max())
	return axis, angle, move / np.linalg.norm(move), float(np.linalg.norm(move)), left


def carried(name, vertices, joints):
	# The vertices of everything below a joint
	below = {name}
	for n in joints:     # a joint's parent is always named before it
		if joints[n]["parent"] in below:
			below.add(n)
	return np.concatenate([vertices[n] for n in below if n in vertices and len(vertices[n])])


def taken(joint, place):
	# How far a filled `bend` joint moves a place at 1 g
	(low, a0, s0), (high, a1, s1) = joint["keys"]
	angle, arm, axis = (a1 - a0) / (high - low), np.asarray(place, float) - joint["at"], np.asarray(joint["axis"], float)
	return arm * (np.cos(angle) - 1) + np.cross(axis, arm) * np.sin(angle) + axis * (axis @ arm) * (1 - np.cos(angle)) + np.asarray(joint["direction"]) * (s1 - s0) / (high - low)


def fill(vertices, joints):
	# The rested model's `bend` joints given their axis, direction and keys [load, turn, slide]. An outer flap stays
	# joined to the inner one where a torn wing would part them
	worst = {}
	for name, joint in joints.items():
		if joint.get("motion") == "bend":
			axis, angle, direction, distance, left = riding(carried(name, vertices, joints), joint["at"], taken(joints[name.replace("_outer", "")], joint["at"]) if "_outer" in name else None)
			joint |= {"axis": axis, "direction": direction, "drive": "load", "keys": [[v, v * angle, v * distance] for v in LOADS]}
			worst[name] = left * LOADS[1]
	return worst


def opened(path):
	# A built file's document, its data, and what reads an accessor as rows so many wide
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20 : 20 + size]), raw[28 + size :]

	def rows(a, view, kind, count, wide, more=0):
		return np.frombuffer(data, {5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[kind], count * wide, document["bufferViews"][view].get("byteOffset", 0) + a.get("byteOffset", 0) + more).reshape(-1, wide)

	def read(i, wide):
		a = document["accessors"][i]
		out = rows(a, a["bufferView"], a["componentType"], a["count"], wide) if "bufferView" in a else np.zeros((a["count"], wide), "<f4")
		if "sparse" in a:     # only the rows that differ are written, as the exporter writes a shape key's
			some, out = a["sparse"], out.copy()
			at, new = some["indices"], some["values"]
			out[rows(at, at["bufferView"], at["componentType"], some["count"], 1)[:, 0]] = rows(new, new["bufferView"], a["componentType"], some["count"], wide)
		return out
	return document, data, read


def pieces(document):
	# The pieces that bend, and where each stands: [(node's name, its origin in the file's frame, piece)]
	nodes, out = document["nodes"], []
	above = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
	for i, node in enumerate(nodes):
		at, k = np.zeros(3), i
		while k is not None:
			at, k = at + nodes[k].get("translation", (0, 0, 0)), above.get(k)
		out += [(node["name"], at, p) for p in document["meshes"][node["mesh"]]["primitives"] if p.get("targets")] if "mesh" in node else []
	return out


def shade(path, origin):
	# Writes how each corner's shading turns with the bend at 1 g into a built file, from bent() itself, 0.1 mm either way
	# along the skin: asked for it, Blender's exporter smooths the shading at rest over every sharp edge too. origin: the
	# file's, FS, BL, WL
	document, data, read = opened(path)
	data, unit = bytearray(data), lambda v: v / np.linalg.norm(v, axis=1)[:, None]
	ours = lambda v: np.stack([-v[:, 0], v[:, 2], v[:, 1]], 1)     # to FS, BL, WL from x, y, z
	for _, at, piece in pieces(document):
		places, normal = (read(piece["attributes"][k], 3).astype(float) for k in ("POSITION", "NORMAL"))
		places, normal = ours(places + at) / INCH + origin, unit(ours(normal))
		one = unit(np.cross(normal, np.eye(3)[np.abs(normal).argmin(1)]))
		along = [bent(places + 0.004 * v) - bent(places - 0.004 * v) for v in (one, np.cross(normal, one))]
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
