# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Reads a glTF binary back as plain faces, for the H125's painter (paint.py) and
# its checks (check.py). numpy only.
import json
import struct
from pathlib import Path

import numpy as np

COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Model:
	# A glTF binary's faces, corner by corner, with what each node, mesh and shape key adds
	def __init__(self, path):
		raw = Path(path).read_bytes()
		size = struct.unpack_from("<I", raw, 12)[0]
		self.document, self.data = json.loads(raw[20:20 + size]), raw[28 + size:]
		d = self.document
		self.place, self.parent = {}, {}
		def walk(i, offset, parent):
			n = d["nodes"][i]
			if "rotation" in n or "scale" in n or "matrix" in n:
				raise ValueError(f"{n['name']} rests turned or scaled")
			offset = offset + np.array(n.get("translation", (0, 0, 0)), float)
			self.place[i], self.parent[i] = offset, parent
			for c in n.get("children", ()):
				walk(c, offset, i)
		for i in d["scenes"][0]["nodes"]:
			walk(i, np.zeros(3), None)
		self.pieces = []   # (node, material, corners (T * 3, 3), normals, targets [(places, normals), ...])
		for i, n in enumerate(d["nodes"]):
			if "mesh" not in n:
				continue
			for p in d["meshes"][n["mesh"]]["primitives"]:
				index = self.read(p["indices"]).astype(int).ravel()
				take = lambda a: self.read(a["POSITION"])[index], lambda a: self.read(a["NORMAL"])[index] if "NORMAL" in a else np.zeros((len(index), 3), np.float32)
				places, normals = take[0](p["attributes"]), take[1](p["attributes"])
				self.pieces.append((i, d["materials"][p["material"]]["name"], places, normals, [(take[0](t), take[1](t)) for t in p.get("targets", ())]))

	def read(self, number):
		a = self.document["accessors"][number]
		if "sparse" in a or "bufferView" not in a:
			base = np.zeros((a["count"], WIDTH[a["type"]]), COMPONENT[a["componentType"]])
			if "bufferView" in a:
				base = self.view(a["bufferView"], a.get("byteOffset", 0), COMPONENT[a["componentType"]], a["count"], WIDTH[a["type"]]).copy()
			if "sparse" in a:
				s = a["sparse"]
				at = self.view(s["indices"]["bufferView"], s["indices"].get("byteOffset", 0), COMPONENT[s["indices"]["componentType"]], s["count"], 1).ravel()
				base[at] = self.view(s["values"]["bufferView"], s["values"].get("byteOffset", 0), COMPONENT[a["componentType"]], s["count"], WIDTH[a["type"]])
			return base
		return self.view(a["bufferView"], a.get("byteOffset", 0), COMPONENT[a["componentType"]], a["count"], WIDTH[a["type"]])

	def view(self, number, offset, kind, count, width):
		v = self.document["bufferViews"][number]
		if v.get("byteStride", 0) not in (0, width * np.dtype(kind).itemsize):
			raise ValueError("interleaved attributes")
		return np.frombuffer(self.data, kind, count * width, v.get("byteOffset", 0) + offset).reshape(count, width)
