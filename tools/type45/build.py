# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds our own Type 45 destroyer HMS Defender, D36 (claude/plans/air-type45.md),
# from nothing on each run: every number comes from facts.json, which says what
# each was read from. The shape is worked out in numpy (parts.py and what it
# gathers), laid on sheets (atlas.py) and painted (paint.py); Blender traces the
# occlusion (occlude.py). Last, every plate's edge is given the corners that lie
# along it (../seams.py).
#
# Writes the model as glTF binary and its points file (the plan's Contract):
# metres, x forward, y up, z starboard, origin on the centreline at the
# waterline, midway along her length. Each moving part is a node on its hinge,
# at rest with no rotation.
#
# usage: python3 build.py OUT.glb OUT.json [--draft] [--cache DIR]
# --draft leaves the occlusion out, and draws the sheets at half size.
import copy
import hashlib
import json
import os
import pickle
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import atlas  # noqa: E402
import below  # noqa: E402
import paint  # noqa: E402
import points  # noqa: E402
import seams  # noqa: E402
import shape  # noqa: E402
import thin  # noqa: E402
import tuck  # noqa: E402
from sheets import filled  # noqa: E402

REACH, SAMPLES = 10.0, 48   # metres the occlusion's rays go, and how many a texel
# The plain paints' roughness, and the sheets' share of the size their surface and relief are kept at
PLAIN = {"glass": 0.08, "lights": 0.25, "net": 0.9, "rail": 0.6}
COARSE = 2
FLAT = 5   # steps of 127 a relief may lean and still be left out as flat: about 2 degrees
TRIAL = 512   # texels across a sheet painted only to try the painter
SHAPE = ("shape.py", "kit.py", "ship.py", "below.py", "walls.py", "houses.py", "masts.py", "foredeck.py", "fore.py", "arms.py", "aft.py", "parts.py", "atlas.py", "thin.py", "points.py", "../fewer.py", "../shown.py", "../sheets.py", "../occlude.py")
MOVING = ("hangar_", "lids", "caps", "cell_lid_", "vent_leaf_", *below.MOVING)   # what stands off to uncover what lies under it, or turns before it
STILL = ("hull", "appendages", "decks", "house", "fittings", "nets")   # what never moves against the rest
ONLY_PAINT = ("colours", "marks", "plating", "stains", "regions")


def digest(*pieces):
	h = hashlib.sha256()
	for p in pieces:
		p = p if isinstance(p, bytes) else json.dumps(p, sort_keys=True).encode()
		h.update(len(p).to_bytes(8, "little"))
		h.update(p)
	return h.hexdigest()[:24]


def kept(folder, name, key, make):
	# What `make` gives, from the cache when a build has seen the same inputs;
	# the latest of each name stays
	if not folder:
		return make()
	folder = Path(folder)
	folder.mkdir(parents=True, exist_ok=True)
	place = folder / f"{name}-{key}.pickle"
	if place.exists():
		print(f"{name}: from the cache", flush=True)
		return pickle.loads(place.read_bytes())
	out = make()
	partial = place.with_suffix(f".{os.getpid()}")
	partial.write_bytes(pickle.dumps(out, protocol=5))
	partial.replace(place)
	for old in sorted(folder.glob(f"{name}-*.pickle"), key=lambda p: p.stat().st_mtime)[:-2]:
		old.unlink()
	return out


def geometry():
	soup = atlas.gather()
	keep = thin.seen(soup, os.environ.get("TYPE45_SCRATCH"))
	print(f"{len(keep)} triangles, {int((~keep).sum())} hidden from every side", flush=True)
	return thin.thinner(atlas.taken(soup, keep), os.environ.get("TYPE45_SCRATCH"))


def occlusion(soup, sizes):
	# The share of the sky each texel sees, 0..1 in 8 bits, by sheet
	names = list(sizes)
	number = {n: i for i, n in enumerate(names)}
	# the lids the engine copies are seen open: they are looked at so, clear of the rest and of each other
	places, normals = soup.places.copy(), soup.normals.copy()
	for k, name in enumerate(n for n in soup.nodes if n.startswith(atlas.PATTERNS)):
		mine, hinge = np.array(soup.node) == name, np.array(soup.nodes[name][1])
		swing = shape.turn(np.array([0, 0, 1.0]), -points.OPEN.get(name, 0))
		places[mine] = (places[mine] - hinge) @ swing.T + hinge + (0, 200 + 30 * k, 0)
		normals[mine] = normals[mine] @ swing.T
	arrays = {"places": places.astype(np.float32), "normals": normals.astype(np.float32), "uv": soup.uv.astype(np.float32),
		"sheet": np.array([number.get(w, -1) for w in soup.wears]), "moving": np.array([n.startswith(MOVING) for n in soup.node]),
		"sizes": np.array([sizes[n] for n in names]), "reach": REACH, "samples": SAMPLES, "rows": min(1024, *sizes.values())}

	def bake():
		with tempfile.TemporaryDirectory(dir=os.environ.get("TYPE45_SCRATCH")) as folder:
			source, target = Path(folder) / "in.npz", Path(folder) / "out.npz"
			np.savez(source, **arrays)
			subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "occlude.py"), "--", str(source), str(target)],
				check=True, stdout=subprocess.DEVNULL)
			made = np.load(target)
			return {n: made[f"s{i}"] for i, n in enumerate(names)}
	key = digest((HERE / "occlude.py").read_bytes(), *(np.asarray(arrays[k]).tobytes() for k in sorted(arrays)))
	return key, bake


def painted(soup, name, size, scale, sky, weight):
	# One sheet's pictures: colour, surface (occlusion, roughness, metalness) and relief as a normal map
	middle, index, twice = atlas.raster(soup, name, size)
	if twice > 8:   # (a texel or two where faces meet)
		sys.exit(f"{name}: {twice} texels are claimed by two faces each, which would show each other's paint")
	index = atlas.grown(index)
	sky = atlas.settled(soup, index, atlas.lent(soup, index, middle, sky), SAMPLES) if sky is not None else None
	names = sorted(set(soup.paint))
	nodes = sorted(set(soup.node))
	finish = np.array([names.index(p) if p in paint.ROUGH else 0 for p in soup.paint], np.int16)
	node = np.array([nodes.index(n) for n in soup.node], np.int16)
	used = [n if n in paint.ROUGH else "grey" for n in names]
	mean = (paint.encoded(paint.COLOURS["deck" if name == "deck" else "grey"]) * 255).astype(np.uint8)
	colour, surface = np.empty((size, size, 3), np.uint8), np.empty((size, size, 3), np.uint8)
	colour[:], surface[:] = mean, (255, 160, 0)
	height = np.zeros((size, size), np.float32)
	per = np.ones(soup.island.max() + 1, np.float32)
	per[: len(weight)] = weight
	for start in range(0, size, 256):
		y, x, t, where, normal = atlas.places(soup, index, size, slice(start, min(start + 256, size)))
		if not len(t):
			continue
		light = sky[y, x].astype(np.float32) / 255 if sky is not None else np.ones(len(t), np.float32)
		c, rough, metal, relief = paint.paint(where, normal, finish[t], used, node[t], nodes, light, 1 / (scale * per[soup.island[t]]))
		colour[y, x] = paint.encoded(c) * 255 + 0.5
		surface[y, x] = np.stack([light, rough, metal], 1) * 255 + 0.5
		height[y, x] = relief
	# the gaps take the paint nearest them, or its colour would come into the edges as she is drawn smaller
	colour, surface = filled(colour, index < 0), filled(surface, index < 0)
	# the slope of the relief between texels of one island, as glTF turns it: green up the picture
	island = np.where(index >= 0, soup.island[index], -1)
	texel = 1 / (scale * np.where(island >= 0, per[island], 1))
	normals = np.zeros((size, size, 3), np.float32)
	for axis in (0, 1):
		a, b = np.roll(height, 1, axis), np.roll(height, -1, axis)
		same = (np.roll(island, 1, axis) == island) & (np.roll(island, -1, axis) == island) & (island >= 0)
		slope = np.where(same, (b - a) / (2 * texel), 0)
		normals[..., 1 - axis] = -slope if axis else slope
	normals[..., 2] = 1
	normals /= np.linalg.norm(normals, axis=2)[..., None]
	return colour, _halved(surface.astype(np.float32)), _halved(normals * 127.5 + 127.5)


def _halved(image):
	n = image.shape[0] // COARSE
	return (image.reshape(n, COARSE, n, COARSE, -1).mean((1, 3)) + 0.5).astype(np.uint8)


def sheets(soup, sizes, scales, sky, folder):
	# Every sheet painted, two at a time, as files: {name: (colour, surface, normal)}
	index, _ = soup.island, None
	weight = atlas.share(soup, index, index.max() + 1)
	out, names, running = {}, list(sizes), []
	for name in names:
		# (JPEG holds blue worst, and the surface's is its metalness: at 90 the bronze's one value came back as 184 to 224)
		out[name] = tuple(Path(folder) / f"{name}{kind}" for kind in (".jpg", "_surface.png", "_normal.jpg"))
		while len(running) > 1:
			_, status = os.waitpid(running.pop(0), 0)
			if status:
				raise RuntimeError("a sheet failed to paint")
		sys.stdout.flush()
		kid = os.fork()
		if kid == 0:
			try:
				made = painted(soup, name, sizes[name], scales[name], sky and sky[name], weight)
				if np.abs(made[2][..., :2].astype(int) - 128).max() <= FLAT:   # nobody could see it
					made = made[:2]
				for picture, file, quality in zip(made, out[name], (98, None, 94)):
					Image.fromarray(picture).save(file, **({"quality": quality, "subsampling": 0} if quality else {}))
				os._exit(0)
			except BaseException:
				import traceback
				traceback.print_exc()
				sys.stderr.flush()
				os._exit(1)
		running.append(kid)
	if any([os.waitpid(kid, 0)[1] for kid in running]):
		raise RuntimeError("a sheet failed to paint")
	return out


def write(soup, pictures, path):
	# The model as glTF binary
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/type45/build.py"}, "scene": 0, "scenes": [{"name": "type45", "nodes": []}],
		"nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [{}]}
	data = bytearray()

	def view(raw, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
		data.extend(raw)
		return len(document["bufferViews"]) - 1

	def accessor(array, kind, target, bounds=False):
		component = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[array.dtype]
		entry = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind}
		if bounds:
			entry.update(min=array.min(0).tolist(), max=array.max(0).tolist())
		document["accessors"].append(entry)
		return len(document["accessors"]) - 1

	number = {}
	for name in sorted(set(soup.wears)):
		number[name] = len(document["materials"])
		if name in PLAIN or not pictures:
			tone = paint.COLOURS[name if name in PLAIN else {"deck": "deck"}.get(name, "grey")]
			document["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*map(float, tone), 1.0], "metallicFactor": 0.0, "roughnessFactor": PLAIN.get(name, 0.7)}})
			continue
		textures = []
		for kind, file in zip(("", "_surface", "_normal"), pictures[name]):
			if not Path(file).exists():
				continue
			document.setdefault("images", []).append({"name": f"type45_{name}{kind}", "mimeType": {".png": "image/png"}.get(Path(file).suffix, "image/jpeg"), "bufferView": view(Path(file).read_bytes())})
			document.setdefault("samplers", [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}])
			document.setdefault("textures", []).append({"sampler": 0, "source": len(document["images"]) - 1})
			textures.append(len(document["textures"]) - 1)
		document["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": textures[0]}, "metallicRoughnessTexture": {"index": textures[1]}},
			"occlusionTexture": {"index": textures[1]}, **({"normalTexture": {"index": textures[2]}} if len(textures) > 2 else {})})

	node, wears = np.array(soup.node), np.array(soup.wears)
	order = list(soup.nodes)
	for name in order:
		parent, hinge = soup.nodes[name]
		above = soup.nodes[parent][1] if parent else (0, 0, 0)
		entry = {"name": name}
		# (the lids the engine copies lie out of sight, inside the hull)
		offset = [0, 0, 0] if name.startswith(atlas.PATTERNS) else [round(a - b, 6) for a, b in zip(hinge, above)]
		if any(offset):
			entry["translation"] = offset
		primitives = []
		for paint_ in sorted(set(wears[node == name])):
			mine = (node == name) & (wears == paint_)
			corners = np.concatenate([(soup.places[mine] - hinge).reshape(-1, 3), soup.normals[mine].reshape(-1, 3), soup.uv[mine].reshape(-1, 2)], 1).astype(np.float32)
			corners[:, 3:6] = np.round(corners[:, 3:6], 4)
			corners += 0.0   # no negative noughts
			points, index = np.unique(corners, axis=0, return_inverse=True)
			index = index.reshape(-1, 3)
			attributes = {"POSITION": accessor(points[:, :3].copy(), "VEC3", 34962, True), "NORMAL": accessor(_unit(points[:, 3:6]), "VEC3", 34962)}
			if paint_ not in PLAIN and pictures:
				attributes["TEXCOORD_0"] = accessor(points[:, 6:].copy(), "VEC2", 34962)
			kind = np.uint16 if len(points) < 65536 else np.uint32
			primitives.append({"attributes": attributes, "indices": accessor(index.astype(kind).reshape(-1), "SCALAR", 34963), "material": number[paint_]})
		if primitives:
			entry["mesh"] = len(document["meshes"])
			document["meshes"].append({"name": name, "primitives": primitives})
		document["nodes"].append(entry)
	for i, name in enumerate(order):
		parent = soup.nodes[name][0]
		if parent:
			document["nodes"][order.index(parent)].setdefault("children", []).append(i)
		else:
			document["scenes"][0]["nodes"].append(i)
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(path, "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(head) + 8 + len(data)))
		f.write(struct.pack("<II", len(head), 0x4E4F534A) + head)
		f.write(struct.pack("<II", len(data), 0x004E4942))
		f.write(data)
	print(f"{path}: {len(soup.places)} triangles, {len(order)} nodes, {sum(len(m['primitives']) for m in document['meshes'])} primitives, {os.path.getsize(path) / 1e6:.1f} MB")


def sewn(soup):
	# The ship with every plate's edge given the corners that lie along it, or what is behind shows through the seam as single dark points. Only for
	# what is drawn, once all is painted: no shape, shade or paint changes
	out = copy.copy(soup)
	out.places, (out.normals, out.uv), source = seams.sealed(soup.places, np.where(np.isin(soup.node, STILL), "hull", soup.node), (soup.normals, soup.uv))
	out.node, out.wears = ([v[t] for t in source.tolist()] for v in (soup.node, soup.wears))
	print(f"{len(soup.places)} -> {len(source)} triangles, plates meeting corner to corner", flush=True)
	# and a plate that ends on another's face ends just behind it, or its edge shows through the face as a dotted line
	out.places = tuck.tucked(out.places, np.where(np.isin(out.node, STILL), "hull", out.node))
	return out


def _unit(v):
	return (v / np.maximum(np.linalg.norm(v, axis=1), 1e-9)[:, None]).astype(np.float32)


def laid(cache, sizes):
	# The ship's triangles without the hidden ones, on their sheets, and texels a metre by sheet
	facts = json.loads((HERE / "facts.json").read_text())
	for name in ONLY_PAINT:
		facts["layout"].pop(name)
	key = digest(facts, *((HERE / f).read_bytes() for f in SHAPE))
	soup = kept(cache, "geometry", key, geometry)
	return soup, atlas.lay(soup, sizes)


def main():
	args = sys.argv[1:]
	draft = "--draft" in args
	cache = args[args.index("--cache") + 1] if "--cache" in args else None
	model = Path(args[0]).resolve()
	model.unlink(missing_ok=True)
	sizes = {n: s // 2 if draft else s for n, s in atlas.SHEETS.items()}
	soup, scales = laid(cache, sizes)
	sky = None
	if not draft:
		# every sheet painted small first: a slip in the painter shows before the long bake, not after it
		with tempfile.TemporaryDirectory(dir=os.environ.get("TYPE45_SCRATCH")) as folder:
			sheets(soup, {n: TRIAL for n in sizes}, {n: scales[n] * TRIAL / sizes[n] for n in sizes}, None, folder)
		key, bake = occlusion(soup, sizes)
		sky = kept(cache, "occlusion", key, bake)
	with tempfile.TemporaryDirectory(dir=os.environ.get("TYPE45_SCRATCH")) as folder:
		key = digest(np.asarray(soup.places).tobytes(), np.asarray(soup.normals).tobytes(), np.asarray(soup.uv).tobytes(), list(soup.node), list(soup.wears), *(Path(m.__file__).read_bytes() for m in (seams, tuck, sys.modules[__name__])))
		write(kept(cache, "sewn", key, lambda: sewn(soup)), sheets(soup, sizes, scales, sky, folder), model)
	points.written(points.points(soup), Path(args[1]).resolve())


if __name__ == "__main__":
	main()
