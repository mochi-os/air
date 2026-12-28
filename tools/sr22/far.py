# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SR22's and SR22T's distant models, from the painted build at rest: every part in one mesh a stage, each corner in the flat colour
# its paint has there, the faces hidden from outside left out (../fa18c/stages.py's flood), thinned and packed by gltfpack. The parts
# the engine asks a distant jet for (engine.ts stages_attach): "airframe", the medium stage; "up" and "down", what a gear leg drawn in
# or out would be, nothing here but a speck, since this gear is fixed and lies in the airframe; "far", the last stage before a dot.
# The propeller's blades are left out, a faint disc in flight and thinner than a pixel where these stages are drawn; its spinner stays, the nose of the outline.
#
# usage: python3 -I far.py MODEL.glb POINTS.json FAR.glb [--work DIR] [--plain FILE.glb]     (--plain: the stages before they are packed)
import importlib.util, io, json, os, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import fewer  # noqa: E402

spec = importlib.util.spec_from_file_location("stages", HERE.parent / "fa18c" / "stages.py")
stages = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stages)

AWAY = ("registration", "propeller_blade", "propeller_disc")   # nodes, by how their names begin
VOXEL = 0.04   # metres of the flood that finds what is hidden
EDGE = 0.05    # metres: a longer edge is halved before the colours are read, so that a line between two follows the paint
GLASS = (0.0085, 0.0085, 0.013)   # linear: a window from outside, the cabin dark behind it; from the full model drawn in the game, 80 pixels long in the sun
GLINT = 0.15   # how much of a metal's own colour comes back as its glint, by the red paint's flake in the same pictures; it scatters none
COLOURS = 8   # flat ones, in which the whole paint is told
THIN = {"airframe": (0.01, 0.05), "far": (0.03, 0.2)}   # metres a surface may move, and the size of a loose piece left out
SKY = {"airframe": 0.1, "far": 0.3}   # metres round a corner over which the share of the sky it sees is a mean: about its faces' size
SHADES = 32   # steps in which that share is told, so that corners alike stay one
INSIDE = ((1 / 3, 1 / 3, 1 / 3), (0.6, 0.2, 0.2), (0.4, 0.4, 0.2), (0.4, 0.2, 0.4), (0.8, 0.1, 0.1))   # where in a face each corner's colour is read


def halved(places, uv):
	"""Triangles with every edge longer than EDGE split, the same from both its sides."""
	while True:
		long = np.linalg.norm(places - np.roll(places, -1, 1), axis=2) > EDGE   # edge k runs from corner k to the next
		if not long.any():
			return places, uv
		both = np.concatenate([places, uv], 2)
		out = [both[~long.any(1)]]
		middle = (both + np.roll(both, -1, 1)) / 2
		for code in range(1, 8):
			some = (long @ (1, 2, 4)) == code
			if not some.any():
				continue
			c, m = both[some], middle[some]
			a, b, d, ab, bd, da = c[:, 0], c[:, 1], c[:, 2], m[:, 0], m[:, 1], m[:, 2]
			cut = {1: ((a, ab, d), (ab, b, d)), 2: ((a, b, bd), (a, bd, d)), 4: ((a, b, da), (da, b, d)), 3: ((ab, b, bd), (a, ab, bd), (a, bd, d)), 6: ((bd, d, da), (a, b, bd), (a, bd, da)), 5: ((a, ab, da), (ab, b, d), (ab, d, da)),
				7: ((a, ab, da), (ab, b, bd), (da, bd, d), (ab, bd, da))}[code]
			out += [np.stack(t, 1) for t in cut]
		both = np.concatenate(out)
		places, uv = both[:, :, :3], both[:, :, 3:]


def surfaces(path):
	"""Each painted material's surface picture, {material: 0 to 255 by texel}: the share of the sky it sees, its roughness, how metallic it is. The game lays every other material matte, open to the whole sky."""
	data = Path(path).read_bytes()
	length = struct.unpack_from("<I", data, 12)[0]
	document, binary, out = json.loads(data[20:20 + length]), data[28 + length:], {}
	for m in document["materials"]:
		texture = m.get("pbrMetallicRoughness", {}).get("metallicRoughnessTexture", {}).get("index")
		if texture is not None:
			view = document["bufferViews"][document["images"][document["textures"][texture]["source"]]["bufferView"]]
			start = view.get("byteOffset", 0)
			out[m["name"]] = np.asarray(Image.open(io.BytesIO(binary[start:start + view["byteLength"]])).convert("RGB"))
	return out


def gather(path, points):
	"""The aircraft at rest: its triangles, their corners' normals and colours, each as bright as its paint is once laid matte, as the game lays these stages: a metal scatters none of the light round it, and gives back a little as its glint."""
	model = stages.mod.Model(path)
	joints, images, surface = stages.mod.joints(points), stages.atlases(path), surfaces(path)
	worlds = model.worlds(stages.mod.pose(joints, {}))
	places, colours, skies = [], [], []
	for i, node in enumerate(model.nodes):
		if node["mesh"] is None or i not in worlds or node["name"].startswith(AWAY):
			continue
		for (tris, material), uv in zip(model.meshes[node["mesh"]], model.uvs[node["mesh"]]):
			image, factor = images.get(material, (None, np.ones(3)))

			def paint(at):   # its colour, and the share of the sky it sees
				seen = stages.sample(surface[material], at) / 255 if material in surface else np.array([[1.0, 1, 0]])
				return np.concatenate([stages.sample(image, at) * (1 - seen[:, 2:] * (1 - GLINT)) * factor, np.broadcast_to(seen[:, :1], (len(at), 1))], 1)

			placed = tris @ worlds[i][:3, :3].T + worlds[i][:3, 3]
			placed, uv = halved(placed, np.zeros((len(tris), 3, 2)) if uv is None else uv.reshape(-1, 3, 2))
			if material == "glass":
				told = np.broadcast_to([*GLASS, 1], (len(placed), 3, 4))
			elif image is None:
				told = np.broadcast_to([*factor, 1], (len(placed), 3, 4))
			else:
				told = sum(np.stack([paint(np.einsum("k,ikj->ij", np.roll(w, c), uv)) for c in range(3)], 1) for w in INSIDE) / len(INSIDE)
			places.append(placed)
			colours.append(told[:, :, :3])
			skies.append(told[:, :, 3].mean(1))
	return np.concatenate(places), np.concatenate(colours), np.concatenate(skies)


def middle(values, weight):
	"""The value half the area lies under."""
	order = np.argsort(values, kind="stable")
	under = np.cumsum(weight[order])
	return values[order[np.searchsorted(under, under[-1] / 2)]]


def flat(places, colours):
	"""The colours told in a few flat ones, each the middle one, by area, of what it stands for: a mean takes in the lines and lettering a paint meets at its edges, and browned the red."""
	weight = np.repeat(np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1), 3)
	every = colours.reshape(-1, 3)
	eye = np.sqrt(every)   # nearer to how different two look
	bins, which = np.unique((eye * 15.999).astype(int), axis=0, return_inverse=True)   # what shades there are, and the area of each
	area = np.bincount(which.ravel(), weight)
	shade = np.stack([np.bincount(which.ravel(), weight * eye[:, c]) for c in range(3)], 1) / np.maximum(area, 1e-12)[:, None]
	apart = ((shade[:, None] - shade[None]) ** 2).sum(2)
	left, chosen = np.full(len(shade), np.inf), []
	for _ in range(min(COLOURS, len(shade))):   # each the shade that brings the whole nearest its own colours, by area: a speck far from any takes no place from a paint
		chosen.append(int(np.argmin((np.minimum(left[None], apart) * area).sum(1)))); left = np.minimum(left, apart[chosen[-1]])
	palette = shade[chosen]
	for _ in range(12):
		of = np.argmin(np.stack([((eye - p) ** 2).sum(1) for p in palette], 1), 1)
		for k in range(len(palette)):
			if (of == k).any():
				palette[k] = np.average(eye[of == k], axis=0, weights=weight[of == k] + 1e-12)
	told = np.stack([[middle(every[of == k, c], weight[of == k] + 1e-12) for c in range(3)] if (of == k).any() else np.zeros(3) for k in range(len(palette))])
	return told[of].reshape(-1, 3, 3)


def write(path, parts):
	"""A node and a mesh for each part, {name: (places, normals, colours)}, its corners that are alike made one."""
	data, views, accessors, meshes, nodes = b"", [], [], [], []

	def add(array, kind, code, target, **more):
		nonlocal data
		raw = array.tobytes()
		views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target})
		data += raw + b"\0" * (-len(raw) % 4)
		accessors.append({"bufferView": len(views) - 1, "componentType": code, "count": len(array), "type": kind, **more})
		return len(accessors) - 1
	for name, (places, normals, colours) in parts.items():
		corner = np.concatenate([np.round(places.reshape(-1, 3), 5), np.round(normals.reshape(-1, 3), 2), colours.reshape(-1, colours.shape[2])], 1).astype(np.float32) + 0.0
		one, index = np.unique(corner, axis=0, return_inverse=True)
		index = index.reshape(-1, 3)
		index = index[(index != np.roll(index, 1, 1)).all(1)].astype(np.uint32).ravel()
		meshes.append({"name": name, "primitives": [{"material": 0, "indices": add(index, "SCALAR", 5125, 34963), "attributes": {
			"POSITION": add(one[:, :3], "VEC3", 5126, 34962, min=one[:, :3].min(0).tolist(), max=one[:, :3].max(0).tolist()), "NORMAL": add(one[:, 3:6], "VEC3", 5126, 34962), "COLOR_0": add(one[:, 6:], f"VEC{one.shape[1] - 6}", 5126, 34962)}}]})
		nodes.append({"name": name, "mesh": len(meshes) - 1})
	head = json.dumps({"asset": {"version": "2.0", "generator": "apps/air/tools/sr22/far.py"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "materials": [{"name": "far"}],
		"meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)


def packed(folder, source, target, *options):
	"""gltfpack on one file, sandboxed."""
	tool = Path(folder) / "gltfpack"
	if not tool.exists():
		shutil.copy(fewer.TOOL, tool)
	command = [str(tool), "-i", str(source), "-o", str(target), "-kn", *options]
	subprocess.run(([str(fewer.SANDBOX)] if fewer.SANDBOX.exists() else []) + command, check=True, stdout=subprocess.DEVNULL, env={**os.environ, "BWRAP_PROJECT": str(folder)}, cwd=folder)


def turned(places):
	"""Each corner's normal: the mean, by area, of the faces round it that turn no more than 40 degrees from its own."""
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	size = np.linalg.norm(way, axis=1, keepdims=True)
	unit = way / np.maximum(size, 1e-15)
	from types import SimpleNamespace
	import sheets
	return sheets.normals(SimpleNamespace(places=places, normals=unit, nodes={"one": None}, node=["one"] * len(places), smooth=[float(np.cos(np.radians(40)))] * len(places)))


def closed(places, seen, rounds=4):
	"""The faces seen, and those within a few of one: the flood's grid steps over a small face here and there, which would be a hole."""
	_, at = np.unique(np.round(places.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)
	at = at.reshape(-1, 3)
	for _ in range(rounds):
		mark = np.zeros(at.max() + 1, bool)
		mark[at[seen].ravel()] = True
		seen = mark[at].any(1)
	return seen


def pieces(places):
	"""The size of the loose piece each triangle is of: its longest side, metres."""
	_, at = np.unique(np.round(places.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)
	at = at.reshape(-1, 3)
	label = np.arange(at.max() + 1)
	while True:   # each corner takes the least number round it, and then that one's own
		least = label[at].min(1)
		new = label.copy()
		for k in range(3):
			np.minimum.at(new, at[:, k], least)
		new = new[new]
		if (new == label).all():
			break
		label = new
	of, count = np.unique(label[at[:, 0]], return_inverse=True)
	low, high = np.full((len(of), 3), np.inf), np.full((len(of), 3), -np.inf)
	np.minimum.at(low, count, places.min(1))
	np.maximum.at(high, count, places.max(1))
	return (high - low).max(1)[count]


def pairs(points, middles, reach):
	"""Every point with each face whose middle lies in its cube of a grid of this reach or one beside it: a lot of pairs at a time, the points and the faces."""
	cell = lambda x: np.floor(x / reach).astype(np.int64)
	low = cell(middles).min(0) - 2
	wide = cell(middles).max(0) - low + 3
	key = lambda c: ((c - low) * (wide[1] * wide[2], wide[2], 1)).sum(1)
	order = np.argsort(key(cell(middles)), kind="stable")
	keys = key(cell(middles))[order]
	here = np.clip(cell(points), low + 1, low + wide - 2)
	for step in np.ndindex(3, 3, 3):
		want = key(here + step - 1)
		at, end = np.searchsorted(keys, want), np.searchsorted(keys, want, "right")
		left = np.flatnonzero(at < end)
		while len(left):
			yield left, order[at[left]]
			at[left] += 1
			left = left[at[left] < end[left]]


def skylit(points, ways, middles, faces, areas, skies, reach):
	"""The share of the sky each point sees: the mean, by area and nearness, of what the faces within reach that look much its way see. The whole sky where there are none."""
	total, weight = np.zeros(len(points)), np.zeros(len(points))
	for point, face in pairs(points, middles, reach):
		off = ((middles[face] - points[point]) ** 2).sum(1) / reach ** 2
		near = areas[face] * np.maximum(1 - off, 0) * ((faces[face] * ways[point]).sum(1) > 0.6)
		total += np.bincount(point, near * skies[face], len(points))
		weight += np.bincount(point, near, len(points))
	return np.where(weight > 0, total / np.maximum(weight, 1e-15), 1.0)


def outermost(points, ways, own, middles, faces, colours, reach=0.03, skin=0.003):
	"""The colour of the outside at each point: the face's that lies furthest out along the way it looks, of those within reach that look much the same way. And whether that is foreign to its own: there is one, and none on the outside within reach is of its own colour."""
	def near():   # each pair of a point and a face within reach, and how far out the face lies
		for point, face in pairs(points, middles, reach):
			off = middles[face] - points[point]
			out = (off * ways[point]).sum(1)
			good = (np.linalg.norm(off - out[:, None] * ways[point], axis=1) < reach) & (np.abs(out) < reach) & ((faces[face] * ways[point]).sum(1) > 0.6)
			yield point[good], face[good], out[good]
	best, found = np.full(len(points), -np.inf), np.full(len(points), -1)
	for point, face, out in near():
		more = out > best[point]
		best[point[more]], found[point[more]] = out[more], face[more]
	kin = found < 0
	for point, face, out in near():
		like = (out > best[point] - skin) & (np.abs(np.sqrt(colours[face]) - np.sqrt(own[point])).max(1) < 0.12)
		kin[point[like]] = True
	return colours[found], ~kin


def repainted(made, places, colours):
	"""A thinned part, each face whose whole extent is foreign to the outside there given the outside's colour: a hidden face the thinning let through, or a mark's corner drawn out over the paint beside it."""
	corners, normals, paint = made
	middles, across = places.mean(1), np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	faces = across / np.maximum(np.linalg.norm(across, axis=1, keepdims=True), 1e-15)
	way = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
	way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-15)
	centre, own = corners.mean(1), paint.mean(1)
	told = [outermost(x, way, own, middles, faces, colours.mean(1)) for x in (centre, *(corners[:, k] * 0.7 + centre * 0.3 for k in range(3)))]
	foreign = np.sum([odd for _, odd in told], 0) >= 3
	paint = paint.copy()
	paint[foreign] = np.stack([told[k + 1][0][foreign] for k in range(3)], 1)
	print(f"{foreign.sum()} faces repainted", flush=True)
	return corners, normals, paint


def main():
	words, options = sys.argv[1:], {}
	for name in ("work", "plain"):
		if f"--{name}" in words:
			i = words.index(f"--{name}")
			options[name] = Path(words[i + 1]).resolve()
			del words[i:i + 2]
	model, data, out = (Path(w).resolve() for w in words)
	out.unlink(missing_ok=True)
	places, colours, skies = gather(model, json.loads(data.read_text()))
	print(f"{len(places)} triangles", flush=True)
	seen = closed(places, stages.exterior(places, VOXEL))
	places, colours, skies = places[seen], colours[seen], skies[seen]
	colours, normals = flat(places, colours), turned(places)
	middles, across = places.mean(1), np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	areas = np.linalg.norm(across, axis=1)
	faces = across / np.maximum(areas, 1e-15)[:, None]
	print(f"{len(places)} face the outside", flush=True)
	size = np.ptp(places.reshape(-1, 3), axis=0).max()
	speck = np.zeros((1, 3, 3)) + (0, 0, 0)
	with tempfile.TemporaryDirectory(dir=options.get("work")) as folder:
		made, whole = {}, pieces(places)
		for name, (off, least) in THIN.items():
			some = whole >= least
			write(f"{folder}/{name}.glb", {name: (places[some], normals[some], colours[some])})
			packed(folder, f"{folder}/{name}.glb", f"{folder}/{name}-thin.glb", "-noq", "-sp", "-si", "0.001", "-se", f"{off / size:.6f}")
			corners, turns, paint = repainted(read(f"{folder}/{name}-thin.glb"), places, colours)
			share = np.round(skylit(corners.reshape(-1, 3), turns.reshape(-1, 3), middles, faces, areas, skies, SKY[name]) * SHADES) / SHADES
			made[name] = corners, turns, np.concatenate([paint, share.reshape(-1, 3, 1)], 2)   # beside the colour, in its fourth value, by which the engine dims the sky's light alone (engine.ts ship_occlude)
			print(f"{name}: {len(corners)} triangles, seeing {share.mean():.2f} of the sky, at least {share.min():.2f}", flush=True)
			for k in range(3):
				reach = made[name][0][:, :, k].min() - places[:, :, k].min(), made[name][0][:, :, k].max() - places[:, :, k].max()
				if max(map(abs, reach)) > 2 * off + least:
					raise SystemExit(f"{name}: its reach along axis {k} moved {reach} m")
		for name in ("up", "down", "burner"):
			made[name] = speck + np.array([[0, 0, 0], [1e-3, 0, 0], [0, 1e-3, 0]]), speck + (0, 0, 1), speck + 0.2
		write(f"{folder}/all.glb", made)
		if "plain" in options:
			options["plain"].write_bytes(Path(f"{folder}/all.glb").read_bytes())
		packed(folder, f"{folder}/all.glb", f"{folder}/out.glb", "-cc", "-vpf", "-vc", "16")
		out.write_bytes(Path(f"{folder}/out.glb").read_bytes())
	print(f"{out.stat().st_size} bytes", flush=True)


def read(path, wide=3):
	"""The one mesh of a file: its triangles' places, normals and colours, of the colours the first `wide` values."""
	raw = Path(path).read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data, out = json.loads(raw[20:20 + size]), raw[28 + size:], []
	for part in [p for m in document["meshes"] for p in m["primitives"]]:
		def values(i):
			a = document["accessors"][i]
			view, wide = document["bufferViews"][a["bufferView"]], {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
			kind = {5126: np.dtype(np.float32), 5125: np.dtype(np.uint32), 5123: np.dtype(np.uint16), 5121: np.dtype(np.uint8)}[a["componentType"]]
			step, start = view.get("byteStride", kind.itemsize * wide), view.get("byteOffset", 0) + a.get("byteOffset", 0)
			rows = np.lib.stride_tricks.as_strided(np.frombuffer(data, np.uint8, step * (a["count"] - 1) + kind.itemsize * wide, start), (a["count"], kind.itemsize * wide), (step, 1))
			rows = np.ascontiguousarray(rows).view(kind).reshape(-1, wide)
			return rows / np.iinfo(kind).max if a.get("normalized") else rows
		index = values(part["indices"]).ravel()
		out.append([values(part["attributes"][n])[index][:, :w].reshape(-1, 3, w).astype(float) for n, w in (("POSITION", 3), ("NORMAL", 3), ("COLOR_0", wide))])
	return tuple(np.concatenate(v) for v in zip(*out))


if __name__ == "__main__":
	main()
