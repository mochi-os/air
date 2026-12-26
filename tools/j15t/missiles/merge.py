# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The last step of a missile's build: what never moves becomes one node, "body", and finishes that are the same paint on the same
# sheet under different names become one, so that a round costs a draw call for each finish it has and one for each fin. Every
# triangle stays as it was, its corners, shading and place on the sheet; same() proves it.
#
# usage: python3 -I merge.py IN.glb POINTS.json OUT.glb
import json, struct, sys

import numpy as np

WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}
KIND = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
FIELDS = ("POSITION", "NORMAL", "TEXCOORD_0")


def read(path):
	raw = open(path, "rb").read()
	size = struct.unpack_from("<I", raw, 12)[0]
	return json.loads(raw[20 : 20 + size]), raw[28 + size :]


def values(document, data, k):
	a = document["accessors"][k]
	view = document["bufferViews"][a["bufferView"]]
	if "byteStride" in view or "sparse" in a:
		raise ValueError("an accessor this does not read")
	return np.frombuffer(data, KIND[a["componentType"]], a["count"] * WIDE[a["type"]], view.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(a["count"], -1)


def finish(document, k):
	# What a material looks like, whatever its name: two alike are one. Each texture by what it is, since the exporter numbers one anew for every material
	def told(value):
		if isinstance(value, dict):
			return {key: document["textures"][v] if key == "index" else told(v) for key, v in value.items() if key != "name"}
		return value
	return json.dumps(told(document["materials"][k]), sort_keys=True)


def pieces(document, data, moving):
	# Each node's faces as they lie on the missile: (the node, or "body" for one that never moves; its finish; corners by field (T, 3, n))
	for node in document["nodes"]:
		if "mesh" not in node:
			continue
		if set(node) - {"mesh", "name", "translation"}:
			raise ValueError(f"{node['name']}: turned, scaled or carrying another")
		for p in document["meshes"][node["mesh"]]["primitives"]:
			if set(p["attributes"]) - set(FIELDS):
				raise ValueError(f"{node['name']}: carries more than places, shading and its sheet")
			index = values(document, data, p["indices"]).reshape(-1, 3)
			corners = [values(document, data, p["attributes"][f])[index] if f in p["attributes"] else np.zeros((len(index), 3, 2), np.float32) for f in FIELDS]
			if node["name"] not in moving:
				corners[0] = corners[0] + np.array(node.get("translation", (0, 0, 0)), np.float32)
			yield node["name"] if node["name"] in moving else "body", p["material"], corners


def same(before, after):
	# Whether two lists of pieces hold the same triangles, wearing the same
	def rows(some):
		return sorted(row for node, look, corners in some for row in np.concatenate([c.reshape(len(c), -1) for c in corners], 1).astype(np.float32).tolist() for row in [(node, look, *row)])
	return rows(before) == rows(after)


def merged(source, points, target):
	document, data = read(source)
	moving = set(json.load(open(points))["joints"])
	looks, name = {}, {}
	for k, m in enumerate(document["materials"]):
		looks.setdefault(finish(document, k), []).append(k)
	for ks in looks.values():      # the one the loader knows by name, else the first
		first = next((k for k in ks if document["materials"][k]["name"] == "paint"), ks[0])
		name |= {k: first for k in ks}
	before = [(node, name[k], corners) for node, k, corners in pieces(document, data, moving)]
	groups = {}
	for node, k, corners in before:
		groups.setdefault(node, {}).setdefault(k, []).append(corners)
	used = sorted({k for g in groups.values() for k in g})
	out = {key: document[key] for key in ("asset", "scene", "samplers") if key in document}
	blob, views, accessors, meshes, nodes = b"", [], [], [], []

	def view(raw, **more):
		nonlocal blob
		blob += b"\0" * (-len(blob) % 4)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), **more})
		blob += raw
		return len(views) - 1

	for node in [n["name"] for n in document["nodes"] if n["name"] in groups]:
		primitives = []
		for k in sorted(groups[node]):
			corners = [np.concatenate(c).reshape(-1, c[0].shape[2]) for c in zip(*groups[node][k])]
			rows, index = np.unique(np.concatenate(corners, 1).astype(np.float32), axis=0, return_inverse=True)
			attributes, at = {}, 0
			for field, c in zip(FIELDS, corners):
				block, at = rows[:, at : at + c.shape[1]], at + c.shape[1]
				if field == "TEXCOORD_0" and "Texture" not in json.dumps(document["materials"][k]) and not block.any():
					continue
				accessors.append({"bufferView": view(np.ascontiguousarray(block).tobytes(), target=34962), "componentType": 5126, "count": len(rows), "type": f"VEC{c.shape[1]}",
					**({"min": block.min(0).tolist(), "max": block.max(0).tolist()} if field == "POSITION" else {})})
				attributes[field] = len(accessors) - 1
			small = np.uint16 if len(rows) < 65535 else np.uint32
			accessors.append({"bufferView": view(index.reshape(-1).astype(small).tobytes(), target=34963), "componentType": 5123 if small is np.uint16 else 5125, "count": index.size, "type": "SCALAR"})
			primitives.append({"attributes": attributes, "indices": len(accessors) - 1, "material": used.index(k)})
		meshes.append({"name": node, "primitives": primitives})
		was = next(n for n in document["nodes"] if n["name"] == node)
		nodes.append({"mesh": len(meshes) - 1, "name": node, **({"translation": was["translation"]} if node in moving and "translation" in was else {})})
	out["materials"] = [document["materials"][k] for k in used]
	out["textures"], out["images"] = document.get("textures", []), []
	for image in document.get("images", []):
		v = document["bufferViews"][image["bufferView"]]
		out["images"].append(image | {"bufferView": view(data[v.get("byteOffset", 0) : v.get("byteOffset", 0) + v["byteLength"]])})
	blob += b"\0" * (-len(blob) % 4)
	out |= {"scenes": [{"name": "Scene", "nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
	head = json.dumps(out, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(target, "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(blob)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(blob), 0x4E4942) + blob)
	document, data = read(target)
	if not same(before, [(node, used[k], corners) for node, k, corners in pieces(document, data, moving)]):
		raise RuntimeError("the merged missile is not the one it was")
	print(f"{sum(len(m['primitives']) for m in meshes)} draw calls, {sum(a['count'] for a in accessors if a['type'] == 'SCALAR') // 3} triangles, every one as it was")


if __name__ == "__main__":
	merged(*sys.argv[1:])
