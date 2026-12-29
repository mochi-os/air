# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the finished cockpit in fewer triangles, and leaves out the fixed ones that
# no head in either front seat sees and that keep no light off what it sees. A
# corner left stands where it stood and keeps its place on the painted sheets, so
# those are carried over as they are; what moves keeps every face that shows from
# somewhere. gltfpack's simplifier (../../fewer.py) and Blender's lines (../seat.py).
#
# usage: python3 -I thin.py COCKPIT.glb OUT.glb [--scratch DIR]
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent.parent)]
import fewer  # noqa: E402
import shown  # noqa: E402
import unseen  # noqa: E402

OFF = 0.0001   # metres a surface may move: under a pixel from the seat, looked at closely
FOLD, STEP = 10.0, 0.0005   # degrees a face may stand from its corners' shading before the edge under it is swapped; metres the surface may move there
WHOLE = ("display", "lights", "glass")   # left as they are: the engine draws on them and reads their outlines
KINDS = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class File:
	def __init__(self, path):
		raw = Path(path).read_bytes()
		n = struct.unpack("<I", raw[12:16])[0]
		self.j, self.data = json.loads(raw[20:20 + n]), raw[28 + n:]

	def rows(self, i):
		a = self.j["accessors"][i]
		v, kind, wide = self.j["bufferViews"][a["bufferView"]], KINDS[a["componentType"]], WIDE[a["type"]]
		if "sparse" in a:
			raise ValueError("a sparse accessor")
		size, start = np.dtype(kind).itemsize * wide, v.get("byteOffset", 0) + a.get("byteOffset", 0)
		step = v.get("byteStride", size)
		raw = np.frombuffer(self.data, np.uint8, step * (a["count"] - 1) + size, start)
		return np.ascontiguousarray(np.lib.stride_tricks.as_strided(raw, (a["count"], size), (step, 1))).view(kind).reshape(-1, wide)


def simplified(tool, name, places, normals, index, by):
	"""Some triangles laid in fewer, given and answered by the numbers of their corners: a corner's number goes through the simplifier as its texture's place, so one place under two numbers is an edge it keeps."""
	used, index = np.unique(index, return_inverse=True)
	index = index.reshape(-1).astype(np.uint32)
	middle = (places[used].min(0) + places[used].max(0)) / 2
	blocks = ((places[used] - middle).astype(np.float32), normals[used].astype(np.float32), np.stack([used // 4096, used % 4096], 1).astype(np.float32), index)
	data, views, parts = b"", [], []
	for k, block in enumerate(blocks):
		raw = block.tobytes()
		views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": 34963 if k == 3 else 34962})
		data += raw
		parts.append({"bufferView": k, "componentType": 5125 if k == 3 else 5126, "count": len(block), "type": ("VEC3", "VEC3", "VEC2", "SCALAR")[k], **({"min": block.min(0).tolist(), "max": block.max(0).tolist()} if not k else {})})
	head = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"name": "one", "mesh": 0}], "materials": [{"name": "one"}],
		"meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}], "accessors": parts, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}).encode()
	head += b" " * (-len(head) % 4)
	source, target = Path(f"{name}.glb"), Path(f"{name}-out.glb")
	source.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)
	far = float(np.ptp(places[used], axis=0).max())
	command = [str(tool), "-i", str(source), "-o", str(target), "-noq", "-kv", "-kn", "-km", "-slb", "-si", "0.02", "-se", f"{by / far:.7f}"]
	subprocess.run(([str(fewer.SANDBOX)] if fewer.SANDBOX.exists() else []) + command, check=True, stdout=subprocess.DEVNULL, env={**os.environ, "BWRAP_PROJECT": str(tool.parent)}, cwd=tool.parent)
	made, out = File(target), []
	for mesh in made.j["meshes"]:
		for p in mesh["primitives"]:
			which = np.round(made.rows(p["attributes"]["TEXCOORD_0"])).astype(np.int64)
			which = which[:, 0] * 4096 + which[:, 1]
			if np.abs(made.rows(p["attributes"]["POSITION"]) + middle - places[which]).max() > 1e-5:
				raise ValueError(f"{name}: a corner came back elsewhere")
			out.append(which[made.rows(p["indices"]).ravel()].reshape(-1, 3))
	return np.concatenate(out)


def fair(places, normals, sheet, face, rounds=12):
	"""The simplifier leaves slivers folded out of the surface, which shade as scratches: each such one's edge with a neighbour is swapped for the other diagonal of the two, where both then lie better and neither turns over on the sheet. No corner moves (../../fewer.py does the same before there are sheets)."""
	face, count = face.copy(), len(places)

	def spread(f):   # twice its area on the sheet, signed
		a, b = sheet[f[..., 1]] - sheet[f[..., 0]], sheet[f[..., 2]] - sheet[f[..., 0]]
		return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]
	for _ in range(rounds):
		off = fewer.turn(places[face], normals[face])
		edge = (face * count + np.roll(face, -1, 1)).ravel()   # each face's edges the way it winds
		order = np.argsort(edge, kind="stable")
		sorted_ = edge[order]

		def many(key):
			return np.searchsorted(sorted_, key, "right") - np.searchsorted(sorted_, key)
		f, k = (v.ravel() for v in np.meshgrid(np.flatnonzero(off > FOLD), np.arange(3), indexing="ij"))
		a, b, p = face[f, k], face[f, (k + 1) % 3], face[f, (k + 2) % 3]
		one = (many(a * count + b) == 1) & (many(b * count + a) == 1)
		f, a, b, p = f[one], a[one], b[one], p[one]
		other = order[np.searchsorted(sorted_, b * count + a)]
		g, d = other // 3, face[other // 3, (other % 3 + 2) % 3]
		one = (d != p) & (many(d * count + p) == 0) & (many(p * count + d) == 0)
		f, g, a, b, p, d = f[one], g[one], a[one], b[one], p[one], d[one]
		two = np.stack([np.stack([a, d, p], 1), np.stack([d, b, p], 1)], 1)
		size = np.linalg.norm(np.cross(places[two[:, :, 1]] - places[two[:, :, 0]], places[two[:, :, 2]] - places[two[:, :, 0]]), axis=2).min(1)
		between = np.cross(places[b] - places[a], places[p] - places[d])
		moved = np.abs(((places[p] - places[a]) * between).sum(1)) / np.maximum(np.linalg.norm(between, axis=1), 1e-20)
		gain = np.maximum(off[f], off[g]) - fewer.turn(places[two], normals[two]).max(1)
		way = np.sign(spread(face[g]))
		laid = (np.sign(spread(two)) == way[:, None]).all(1) & (way != 0)
		good = np.flatnonzero((size > fewer.LEAST) & (moved < STEP) & (gain > 0.5) & laid)
		used, new = set(), set()
		for i in good[np.argsort(-gain[good], kind="stable")].tolist():
			pair, line = {int(f[i]), int(g[i])}, (int(min(p[i], d[i])), int(max(p[i], d[i])))
			if pair & used or line in new:
				continue
			face[f[i]], face[g[i]] = two[i]
			used |= pair
			new.add(line)
		if not used:
			break
	return face


def thinned(file, folder=None):
	"""Each primitive's corners and what is left of its triangles, by the number of its mesh."""
	out, tool = {}, Path(folder) / "gltfpack"
	shutil.copy(fewer.TOOL, tool)
	bones = [file.j["nodes"][i]["name"] for i in file.j["skins"][0]["joints"]]
	solid, normal, where, jobs = [], [], [], []
	for m, mesh in enumerate(file.j["meshes"]):
		(p,) = mesh["primitives"]
		a = p["attributes"]
		places, index = file.rows(a["POSITION"]).astype(float), file.rows(p["indices"]).ravel().astype(np.int64)
		if (file.rows(a["WEIGHTS_0"])[:, 0] < 0.999).any():
			raise ValueError(f"{mesh['name']}: a corner on two bones")
		bone, finish = file.rows(a["JOINTS_0"])[:, 0], file.j["materials"][p["material"]]["name"]
		out[m] = [places, index.reshape(-1, 3), np.array(bones, object)[bone], finish]
		if finish in WHOLE:
			continue
		if len(places) >= 1 << 24:
			raise ValueError("more corners than the numbers hold")
		triangle = index.reshape(-1, 3)
		normals = file.rows(a["NORMAL"]).astype(float)
		made = []
		for b in np.unique(bone[triangle[:, 0]]).tolist():
			mine = np.flatnonzero(bone[triangle[:, 0]] == b)
			jobs.append((m, f"{folder}/{m}-{b}", places, normals, file.rows(a["TEXCOORD_0"]).astype(float), triangle[mine]))
		out[m].append(made)

	def one(job):
		_, name, places, normals, sheet, triangle = job
		return triangle if len(triangle) < 24 else fair(places, normals, sheet, simplified(tool, name, places, normals, triangle.ravel(), OFF))
	with ThreadPoolExecutor(4) as pool:
		for job, left in zip(jobs, pool.map(one, jobs)):
			out[job[0]][4].append(left)
	for v in out.values():
		if len(v) == 5:
			v[1] = np.concatenate(v.pop())
	return out


def seen(made, folder=None):
	"""By mesh, which of its triangles the model keeps."""
	names = [m for m, v in made.items() if v[3] not in WHOLE]
	faces = np.concatenate([made[m][0][made[m][1]] for m in names])
	fixed = np.concatenate([made[m][2][made[m][1][:, 0]] == "fixed" for m in names])
	keep = np.ones(len(faces), bool)
	keep[fixed] = unseen.seats(faces[fixed], faces[fixed], folder, beside=faces[~fixed])
	keep = shown.ringed(faces, keep)
	return dict(zip(names, np.split(keep, np.cumsum([len(made[m][1]) for m in names])[:-1])))


def write(file, made, path):
	"""The file with the triangles left and the corners they use, everything else as it was."""
	j, data, at = json.loads(json.dumps(file.j)), bytearray(), {}
	new = {}
	for m, (_, triangle, *_) in made.items():
		(p,) = j["meshes"][m]["primitives"]
		used, index = np.unique(triangle, return_inverse=True)
		new[p["indices"]] = index.reshape(-1, 1).astype(np.uint32 if len(used) > 65535 else np.uint16)
		for i in p["attributes"].values():
			new[i] = file.rows(i)[used]
	for i, rows in new.items():
		a = j["accessors"][i]
		a["count"], a["componentType"] = len(rows), next(k for k, v in KINDS.items() if np.dtype(v) == rows.dtype)
		if "min" in a:
			a["min"], a["max"] = rows.min(0).tolist(), rows.max(0).tolist()
	views = {}
	for i, a in enumerate(j["accessors"]):
		if a["bufferView"] in views:
			raise ValueError("two rows of numbers in one view")
		views[a["bufferView"]] = new[i].tobytes() if i in new else None
	for k, v in enumerate(j["bufferViews"]):
		raw = views.get(k)
		if raw is None:
			start = v.get("byteOffset", 0)
			raw = file.data[start:start + v["byteLength"]]
		data += b"\0" * (-len(data) % 4)
		v["byteOffset"], v["byteLength"] = len(data), len(raw)
		data += raw
	data += b"\0" * (-len(data) % 4)
	j["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(j, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)


def main(source, target, scratch=None):
	file = File(source)
	with tempfile.TemporaryDirectory(dir=scratch) as folder:
		made = thinned(file, folder)
		for m, v in made.items():
			print(f"{v[3]}: {file.j['accessors'][file.j['meshes'][m]['primitives'][0]['indices']]['count'] // 3} triangles, {len(v[1])} thinned", flush=True)
		for m, keep in seen(made, folder).items():
			made[m][1] = made[m][1][keep]
			print(f"{made[m][3]}: {keep.sum()} of them seen", flush=True)
	write(file, made, target)
	print(f"{target}: {sum(len(v[1]) for v in made.values())} triangles")


if __name__ == "__main__":
	given = sys.argv[1:]
	main(*given[:2], given[given.index("--scratch") + 1] if "--scratch" in given else None)
