# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125's distant models, from the painted build at rest, made as the SR22's are (../sr22/far.py): "airframe", the medium
# stage, and "far", the last before a dot, each in flat colours, without the faces hidden from outside. The rotors are apart from
# both: "blades", as they stand when stopped, and "disc", the see-through discs they turn into, the far model's own thinned.
# "up", "down" and "burner", which the engine asks a distant aircraft for, are specks here.
#
# usage: python3 -I far.py MODEL.glb POINTS.json FAR.glb [--work DIR] [--plain FILE.glb]     (--plain: the stages before they are packed)
import importlib.util
import json
import struct
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
spec = importlib.util.spec_from_file_location("sr22_far", HERE.parent / "sr22" / "far.py")
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
sys.path[:0] = [str(HERE)]
import numpy as np  # noqa: E402

shared.COLOURS = 12   # the exhaust's bronze among them
GLASS = ("glass", "tinted")
DISCS = ("rotor_main_disc", "rotor_tail_disc")
SLING = ("hook_", "mirror_")   # the sling hook and its mirror, a part of their own: only some carry them
BLADES = ("rotor_main_blade", "rotor_tail_blade")
ROUND = 48   # a disc's sides, and its rings below: enough that its edge is round at the medium stage's size
RINGS = 6


def triangles(path, points, want, drives=None):
	"""The faces of the nodes wanted, as the model rests but for any drives given: their corners' places and colours, linear, each as bright as its paint is once laid matte, as the game lays these stages: a metal gives back the light round it only as a glint."""
	stages = shared.stages
	model, images, surface = stages.mod.Model(path), stages.atlases(path), shared.surfaces(path)
	worlds = model.worlds(stages.mod.pose(stages.mod.joints(points), drives or {}))
	places, colours = [], []
	for i, node in enumerate(model.nodes):
		if node["mesh"] is None or not want(node["name"]):
			continue
		if i not in worlds:
			raise SystemExit(f"{node['name']} is not there at rest")
		for (tris, material), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]], strict=True):
			image, factor = images.get(material, (None, np.ones(3)))

			def read(at):
				return stages.sample(image, at) * factor * (1 - (stages.sample(surface[material], at)[:, 2:] / 255 if material in surface else 0))
			placed = tris @ worlds[i][:3, :3].T + worlds[i][:3, 3]
			placed, uv = shared.halved(placed, np.zeros((len(tris), 3, 2)) if uv is None else uv.reshape(-1, 3, 2))
			if material in GLASS:
				colour = np.broadcast_to(stages.TINT, (len(placed), 3, 3))
			elif image is None:
				colour = np.broadcast_to(factor, (len(placed), 3, 3))
			else:
				colour = sum(np.stack([read(np.einsum("k,ikj->ij", np.roll(w, c), uv)) for c in range(3)], 1) for w in shared.INSIDE) / len(shared.INSIDE)
			places.append(placed)
			colours.append(colour)
	if not places:
		raise SystemExit("nothing answers to those names")
	return np.concatenate(places), np.concatenate(colours)


def discs(path):
	"""Both rotors' discs with fewer sides: places, normals, and colours with how much each corner covers. A ring's cover is its own by area, so what the disc hides is what the model's hides."""
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	j, data = json.loads(raw[20:20 + size]), raw[28 + size:]

	def rows(i, wide):
		a = j["accessors"][i]
		v = j["bufferViews"][a["bufferView"]]
		if "byteStride" in v or a["componentType"] not in (5126, 5123):
			raise SystemExit("a disc is laid another way than paint.py lays it")
		return np.frombuffer(data, {5126: np.float32, 5123: np.uint16}[a["componentType"]], a["count"] * wide, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, wide)
	at = {}

	def walk(i, place):
		node = j["nodes"][i]
		place = place + np.array(node.get("translation", (0, 0, 0)), float)
		at[node["name"]] = i, place
		for kid in node.get("children", ()):
			walk(kid, place)
	for i in j["scenes"][0]["nodes"]:
		walk(i, np.zeros(3))
	out = []
	for name in DISCS:
		i, hub = at[name]
		(p,) = j["meshes"][j["nodes"][i]["mesh"]]["primitives"]
		points, normals, tones = rows(p["attributes"]["POSITION"], 3).astype(float), rows(p["attributes"]["NORMAL"], 3).astype(float), rows(p["attributes"]["COLOR_0"], 4).astype(float)
		axis = normals[0] / np.linalg.norm(normals[0])
		one = np.cross(axis, (1, 0, 0) if abs(axis[0]) < 0.8 else (0, 0, 1))
		one /= np.linalg.norm(one)
		two = np.cross(axis, one)
		off, high = np.linalg.norm(points - (points @ axis)[:, None] * axis, axis=1), points @ axis
		order = np.argsort(off, kind="stable")
		edges = np.linspace(off.min(), off.max(), RINGS + 1)
		fine = np.linspace(off.min(), off.max(), 400)
		tone = np.stack([np.interp(fine, off[order], tones[order, k]) for k in range(4)], 1)
		lift = np.interp(edges, off[order], high[order])
		ring = []
		for k, r in enumerate(edges):   # a corner's cover: the mean, by area, half a ring either side
			some = np.abs(fine - r) <= (edges[1] - edges[0]) / 2
			ring.append(np.average(tone[some], axis=0, weights=fine[some] + 1e-6))
		turn = np.arange(ROUND) * 2 * np.pi / ROUND
		way = np.cos(turn)[:, None] * one + np.sin(turn)[:, None] * two
		grid = np.stack([hub + way * r / np.cos(np.pi / ROUND) ** 0.5 + axis * h for r, h in zip(edges, lift)])
		for k in range(RINGS):
			for s in range(ROUND):
				n = (s + 1) % ROUND
				a, b, c, d = grid[k, s], grid[k + 1, s], grid[k + 1, n], grid[k, n]
				for face, own in (((a, b, c), (k, k + 1, k + 1)), ((a, c, d), (k, k + 1, k))):
					out.append((np.array(face), np.tile(axis, (3, 1)), np.array([ring[o] for o in own])))
					out.append((np.array(face)[::-1], np.tile(-axis, (3, 1)), np.array([ring[o] for o in own])[::-1]))
	return tuple(np.stack(v) for v in zip(*out))


def write(path, parts):
	"""As the SR22's, with a second material, blended, for a part whose colours have a cover."""
	data, views, accessors, meshes, nodes = bytearray(), [], [], [], []

	def add(array, kind, code, target, **more):
		raw = array.tobytes()
		views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target})
		data.extend(raw + b"\0" * (-len(raw) % 4))
		accessors.append({"bufferView": len(views) - 1, "componentType": code, "count": len(array), "type": kind, **more})
		return len(accessors) - 1
	for name, (places, normals, colours) in parts.items():
		wide = colours.shape[-1]
		corner = np.concatenate([np.round(places.reshape(-1, 3), 5), np.round(normals.reshape(-1, 3), 2), colours.reshape(-1, wide)], 1).astype(np.float32) + 0.0
		one, index = np.unique(corner, axis=0, return_inverse=True)
		index = index.reshape(-1, 3)
		index = index[(index != np.roll(index, 1, 1)).all(1)].astype(np.uint32).ravel()
		meshes.append({"name": name, "primitives": [{"material": int(wide == 4), "indices": add(index, "SCALAR", 5125, 34963), "attributes": {
			"POSITION": add(one[:, :3], "VEC3", 5126, 34962, min=one[:, :3].min(0).tolist(), max=one[:, :3].max(0).tolist()), "NORMAL": add(one[:, 3:6], "VEC3", 5126, 34962), "COLOR_0": add(one[:, 6:], f"VEC{wide}", 5126, 34962)}}]})
		nodes.append({"name": name, "mesh": len(meshes) - 1})
	head = json.dumps({"asset": {"version": "2.0", "generator": "apps/air/tools/h125/far.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes,
		"materials": [{"name": "far"}, {"name": "rotor_disc", "alphaMode": "BLEND"}], "meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + bytes(data))


def main():
	words, options = sys.argv[1:], {}
	for name in ("work", "plain"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = Path(words[i + 1]).resolve()
			del words[i:i + 2]
	model, data, out = (Path(w).resolve() for w in words)
	points = json.loads(data.read_text())
	out.unlink(missing_ok=True)
	places, colours = triangles(model, points, lambda n: not n.startswith(("registration", *DISCS, *BLADES, *SLING)))
	seen = shared.closed(places, shared.stages.exterior(places, shared.VOXEL))
	print(f"{len(places)} triangles, {seen.sum()} face the outside", flush=True)
	places, colours = places[seen], colours[seen]
	colours, normals = shared.flat(places, colours), shared.turned(places)
	size, speck = np.ptp(places.reshape(-1, 3), axis=0).max(), np.zeros((1, 3, 3))
	with tempfile.TemporaryDirectory(dir=options.get("work")) as folder:
		made, whole = {}, shared.pieces(places)

		def thinned(name, places, normals, colours, off, size):
			write(f"{folder}/{name}.glb", {name: (places, normals, colours)})
			shared.packed(folder, f"{folder}/{name}.glb", f"{folder}/{name}-thin.glb", "-noq", "-sp", "-si", "0.001", "-se", f"{off / size:.6f}")
			return shared.read(f"{folder}/{name}-thin.glb")
		for name, (off, least) in shared.THIN.items():
			some = whole >= least
			made[name] = shared.repainted(thinned(name, places[some], normals[some], colours[some], off, size), places, colours)
			for k in range(3):
				reach = made[name][0][:, :, k].min() - places[:, :, k].min(), made[name][0][:, :, k].max() - places[:, :, k].max()
				if max(map(abs, reach)) > 2 * off + least:
					raise SystemExit(f"{name}: its reach along axis {k} moved {reach} m")
		p, c = triangles(model, points, lambda n: n.startswith(BLADES))
		made["blades"] = thinned("blades", p, shared.turned(p), np.broadcast_to(shared.middle(c.mean((1, 2)), np.ones(len(c))), c.shape).copy(), 0.01, np.ptp(p.reshape(-1, 3), axis=0).max())
		p, c = triangles(model, points, lambda n: n.startswith(SLING), {"stores": 1.0})
		made["sling"] = thinned("sling", p, shared.turned(p), c, 0.01, np.ptp(p.reshape(-1, 3), axis=0).max())
		made["disc"] = discs(model)
		for name in ("up", "down", "burner"):
			made[name] = speck + np.array([[0, 0, 0], [1e-3, 0, 0], [0, 1e-3, 0]]), speck + (0, 0, 1), speck + 0.2
		print(", ".join(f"{n} {len(v[0])}" for n, v in made.items()), "triangles", flush=True)
		write(f"{folder}/all.glb", made)
		if "plain" in options:
			options["plain"].write_bytes(Path(f"{folder}/all.glb").read_bytes())
		shared.packed(folder, f"{folder}/all.glb", f"{folder}/out.glb", "-cc", "-km", "-vpf", "-vc", "16")
		out.write_bytes(Path(f"{folder}/out.glb").read_bytes())
	print(f"{out.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
	main()
