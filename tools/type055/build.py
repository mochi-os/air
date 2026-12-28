# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds our own Type 055 destroyer of the second batch (claude/plans/air-type055.md),
# from nothing on each run: every number comes from facts.json, which says what
# each was read from. The shape is worked out in numpy (ship.py, fittings.py,
# arms.py), laid on sheets (atlas.py) and painted (paint.py); Blender traces the
# occlusion (occlude.py).
#
# Writes the model as glTF binary and its points file (the plan's Contract):
# metres, x forward, y up, z starboard, origin on the centreline at the
# waterline, midway along her length. Each moving part is a node on its hinge,
# at rest with no rotation.
#
# OUT.glb wears Zhuhai's marks (183). Beside it, OUT-SHIP.jpg is the marks
# sheet's colour for each other ship of facts.json: put in that sheet's place, it
# turns her into that ship.
#
# usage: python3 build.py OUT.glb OUT.json [--draft] [--cache DIR]
# --draft leaves the occlusion out, and draws the sheets at half size.
import copy
import hashlib
import inspect
import json
import os
import pickle
import shutil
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

REACH, SAMPLES = 10.0, 48   # metres the occlusion's rays go, and how many a texel
# The plain paints' roughness, and the sheets' share of the size their surface and relief are kept at
PLAIN = {"glass": 0.08, "lights": 0.25, "net": 0.9, "rail": 0.6}
COARSE = 2
PLATED = ("hull", "deck", "house")   # the sheets whose faces run on inside one another
SHUT, OPEN = 45, 90   # of 255: a texel under the one is shut in, one over the other is open
CLOSE, LEVEL = 0.05, 2e-3   # metres an open face may lie from one shut in to lend it its shade, and behind it
NEAR = 1e-3   # metres between two corners made one where a seam stays open
SHAPE = ("shape.py", "ship.py", "fittings.py", "arms.py", "parts.py", "atlas.py", "thin.py", "points.py", "../fewer.py", "../shown.py", "../sheets.py", "../occlude.py")
MOVING = ("hangar_", "boat_", "torpedo_", "lids", "cell_lid_", *below.MOVING)   # what is left out of the others' shade, and they out of its
STILL = ("hull", "decks", "house", "appendages", "fittings", "rails", "nets")   # the nodes that never move, whose plates meet one another's
ONLY_PAINT = ("colours", "number", "plating", "regions", "ships")
SHIP = "zhuhai"   # whose marks the model itself wears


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
	keep = thin.seen(soup, os.environ.get("TYPE055_SCRATCH"))
	print(f"{len(keep)} triangles, {int((~keep).sum())} hidden from every side", flush=True)
	return thin.thinner(atlas.taken(soup, keep), os.environ.get("TYPE055_SCRATCH"))


def occlusion(soup, sizes):
	# The share of the sky each texel sees, 0..1 in 8 bits, by sheet
	names = list(sizes)
	number = {n: i for i, n in enumerate(names)}
	# the lid the engine copies is seen open: it is looked at so, clear of the rest
	places, normals = soup.places.copy(), soup.normals.copy()
	for name in soup.nodes:
		if name.startswith(atlas.PATTERNS):
			mine, hinge = np.array(soup.node) == name, np.array(soup.nodes[name][1])
			swing = shape.turn(np.array([0, 0, 1.0]), -points.L["cells"]["open"])
			places[mine] = (places[mine] - hinge) @ swing.T + hinge + (0, 200, 0)
			normals[mine] = normals[mine] @ swing.T
	arrays = {"places": places.astype(np.float32), "normals": normals.astype(np.float32), "uv": soup.uv.astype(np.float32),
		"sheet": np.array([number.get(w, -1) for w in soup.wears]), "moving": np.array([n.startswith(MOVING) for n in soup.node]),
		"sizes": np.array([sizes[n] for n in names]), "reach": REACH, "samples": SAMPLES}

	def bake():
		with tempfile.TemporaryDirectory(dir=os.environ.get("TYPE055_SCRATCH")) as folder:
			source, target = Path(folder) / "in.npz", Path(folder) / "out.npz"
			np.savez(source, **arrays)
			subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(HERE / "occlude.py"), "--", str(source), str(target)],
				check=True, stdout=subprocess.DEVNULL)
			made = np.load(target)
			return {n: made[f"s{i}"] for i, n in enumerate(names)}
	key = digest((HERE / "occlude.py").read_bytes(), *(np.asarray(arrays[k]).tobytes() for k in sorted(arrays)))
	return key, bake


def shaded(soup, sizes, sky):
	# What the plating's sheets are painted with: the bake without its noise, and the texels shut in beside an open face given that face's shade.
	# A wall's plate that runs a little past the wall it meets shows a strip thinner than a texel, whose middle lies inside the other wall and so sees no sky: black dots all along it.
	out = {}
	for name in PLATED:
		middle, index, _ = atlas.raster(soup, name, sizes[name])
		index = atlas.grown(index)
		out[name] = index, atlas.settled(soup, index, atlas.lent(soup, index, middle, sky[name]), SAMPLES)
	texels = lambda: ((name, rows, *atlas.places(soup, index, sizes[name], rows)) for name, (index, _) in out.items() for rows in (slice(i, min(i + 512, sizes[name])) for i in range(0, sizes[name], 512)))
	open_, shut = [], []
	for name, _, y, x, _, where, normal in texels():
		light = out[name][1][y, x]
		lit, dark = light >= OPEN, light < SHUT
		open_.append(gathered(where[lit], normal[lit], light[lit]))
		shut.append((name, y[dark], x[dark], where[dark], normal[dark]))
	cells = merged(open_)
	count = 0
	for name, y, x, where, normal in shut:
		light, found = borrowed(where, normal, cells)
		out[name][1][y[found], x[found]] = light[found] + 0.5
		count += int(found.sum())
	print(f"{count} texels shut in beside an open face, of {sum(len(s[1]) for s in shut)} dark ones", flush=True)
	return {**sky, **{name: light for name, (_, light) in out.items()}}


def cell(where):
	# The number of the block of space, CLOSE across, that each place lies in
	at = np.floor(where / CLOSE).astype(np.int64) + (1 << 15)
	return ((at[:, 0] << 16 | at[:, 1]) << 16 | at[:, 2]) << 3


def gathered(where, normal, light):
	# Open texels by block and by which of six ways they face, sorted: the block's number, how many, and the sums of their places and shades
	side = np.abs(normal).argmax(1)
	key = cell(where) + side * 2 + (normal[np.arange(len(side)), side] > 0)
	key, which = np.unique(key, return_inverse=True)
	return key, np.stack([np.bincount(which, w, len(key)) for w in (None, *where.T, light)], 1)


def merged(parts):
	key, which = np.unique(np.concatenate([k for k, _ in parts]), return_inverse=True)
	total = np.zeros((len(key), 5))
	for i in range(5):
		total[:, i] = np.bincount(which, np.concatenate([s[:, i] for _, s in parts]), len(key))
	return key, total[:, 0], (total[:, 1:4] / total[:, :1]).astype(np.float32), (total[:, 4] / total[:, 0]).astype(np.float32)


def borrowed(where, normal, cells):
	# The shade of the open faces within CLOSE of each place that do not lie behind its own, the nearest counting most, and whether there is one
	key, _, place, light = cells
	total, weight = np.zeros(len(where)), np.zeros(len(where))
	if not len(key) or not len(where):
		return total, weight > 0
	for step in np.stack(np.meshgrid(*[(-1, 0, 1)] * 3, indexing="ij"), -1).reshape(-1, 3):
		block = cell(where + step * CLOSE)
		for way in range(6):
			at = np.minimum(np.searchsorted(key, block + way), len(key) - 1)
			k = np.flatnonzero(key[at] == block + way)
			to = place[at[k]] - where[k]
			far = (to ** 2).sum(1)
			good = (far < CLOSE ** 2) & ((to * normal[k]).sum(1) > -LEVEL)
			k, far, at_ = k[good], far[good], at[k][good]
			share = 1 / (far + (CLOSE / 5) ** 2)
			total[k] += share * light[at_]
			weight[k] += share
	return total / np.maximum(weight, 1e-12), weight > 0


def aside(make):
	# What `make` gives, worked out by a process of its own from now on: asked for with the call returned. (No thread waits for it, since the sheets are painted by forks of this one)
	place = Path(tempfile.mkdtemp(dir=os.environ.get("TYPE055_SCRATCH"))) / "made"
	sys.stdout.flush()
	kid = os.fork()
	if kid == 0:
		try:
			place.write_bytes(pickle.dumps(make(), protocol=5))
			os._exit(0)
		except BaseException:
			import traceback
			traceback.print_exc()
			sys.stderr.flush()
			os._exit(1)

	def wait():
		if os.waitpid(kid, 0)[1]:
			raise RuntimeError("the work done aside failed")
		out = pickle.loads(place.read_bytes())
		shutil.rmtree(place.parent)
		return out
	return wait


def sewn(cache, places, node, normals, uv):
	# Every plate's edge given the corners that lie along it (../seams.py), which changes no shape, shade or paint: the triangles, and which each was cut from
	group = np.where(np.isin(node, STILL), "still", node)
	key = digest((HERE.parent / "seams.py").read_bytes(), NEAR, inspect.getsource(settled), "\n".join(group).encode(), *(np.ascontiguousarray(a).tobytes() for a in (places, normals, uv)))
	places, carried, source = kept(cache, "seams", key, lambda: settled(*seams.sealed(places, group, (normals, uv)), group))
	return tuck.tucked(places, group[source]), carried, source


def settled(places, carried, source, group):
	# What the sealing leaves: a corner along a side but within a millimetre of its end goes onto that end, wherever it is used, and a triangle left with no area goes
	for _ in range(6):
		moves = {}
		for (t, k), found in sorted(seams.gaps(places, group[source]).items()):
			for share, place in found:
				end = places[t, k if share < 0.5 else (k + 1) % 3]
				one, two = ((group[source[t]], p.tobytes()) for p in (place, end))
				if np.linalg.norm(place - end) < NEAR and one not in moves and two not in moves and not any(to.tobytes() == one[1] for to in moves.values()):
					moves[one] = end.copy()
		if not moves:
			break
		places = places.copy()
		for (part, corner), end in moves.items():
			places[(group[source] == part)[:, None] & (places == np.frombuffer(corner)).all(2)] = end
		places, carried, source = whole(places, carried, source)
	return whole(places, carried, source)


def whole(places, carried, source):
	twice = np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1)
	keep = twice > 2e-9
	return places[keep], [c[keep] for c in carried], source[keep]


def painted(soup, name, size, scale, sky, weight, marks):
	# One sheet's pictures, with one ship's marks or none: colour, surface (occlusion, roughness, metalness) and relief as a normal map
	middle, index, twice = atlas.raster(soup, name, size)
	if twice > 8:   # (a texel or two where faces meet)
		sys.exit(f"{name}: {twice} texels are claimed by two faces each, which would show each other's paint")
	index = atlas.grown(index)
	if sky is not None and name not in PLATED:   # (`shaded` has done those)
		sky = atlas.settled(soup, index, atlas.lent(soup, index, middle, sky), SAMPLES)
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
		c, rough, metal, relief = paint.paint(where, normal, finish[t], used, node[t], nodes, light, 1 / (scale * per[soup.island[t]]), marks)
		colour[y, x] = paint.encoded(c) * 255 + 0.5
		surface[y, x] = np.stack([light, rough, metal], 1) * 255 + 0.5
		height[y, x] = relief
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


def sheets(soup, sizes, scales, sky, folder, ship_):
	# Every sheet painted, two at a time, as files: {name: (colour, surface, normal)}; ship_: whose marks the marks sheet wears
	index, _ = soup.island, None
	weight = atlas.share(soup, index, index.max() + 1)
	out, names, running = {}, list(sizes), []
	for name in names:
		# (the surface sheet is a PNG: its blue is the metalness, which JPEG keeps worst)
		out[name] = tuple(Path(folder) / f"{name}{kind}" for kind in (".jpg", "_surface.png", "_normal.jpg"))
		while len(running) > 1:
			_, status = os.waitpid(running.pop(0), 0)
			if status:
				raise RuntimeError("a sheet failed to paint")
		sys.stdout.flush()
		kid = os.fork()
		if kid == 0:
			try:
				made = painted(soup, name, sizes[name], scales[name], sky and sky[name], weight, paint.SHIPS[ship_] if name == "marks" else None)
				for picture, file, options in zip(made, out[name], ({"quality": 93, "subsampling": 0}, {}, {"quality": 94, "subsampling": 0})):
					Image.fromarray(picture).save(file, **options)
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
	document = {"asset": {"version": "2.0", "generator": "apps/air/tools/type055/build.py"}, "scene": 0, "scenes": [{"name": "type055", "nodes": []}],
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
			document.setdefault("images", []).append({"name": f"type055_{name}{kind}", "mimeType": "image/png" if Path(file).suffix == ".png" else "image/jpeg", "bufferView": view(Path(file).read_bytes())})
			document.setdefault("samplers", [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}])
			document.setdefault("textures", []).append({"sampler": 0, "source": len(document["images"]) - 1})
			textures.append(len(document["textures"]) - 1)
		document["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": textures[0]}, "metallicRoughnessTexture": {"index": textures[1]}},
			"occlusionTexture": {"index": textures[1]}, "normalTexture": {"index": textures[2]}})

	node, wears = np.array(soup.node), np.array(soup.wears)
	order = list(soup.nodes)
	for name in order:
		parent, hinge = soup.nodes[name]
		above = soup.nodes[parent][1] if parent else (0, 0, 0)
		entry = {"name": name}
		# (the lid the engine copies lies out of sight, inside the hull)
		offset = [0, 0, 0] if name.startswith("cell_lid_") else [round(a - b, 6) for a, b in zip(hinge, above)]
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
	joined = aside(lambda: sewn(cache, soup.places, np.array(soup.node), soup.normals, soup.uv))   # ten minutes' work, done while the sheets are shaded and painted
	sky = None
	if not draft:
		key, bake = occlusion(soup, sizes)
		sky = shaded(soup, sizes, kept(cache, "occlusion", key, bake))
	with tempfile.TemporaryDirectory(dir=os.environ.get("TYPE055_SCRATCH")) as folder:
		made = sheets(soup, sizes, scales, sky, folder, SHIP)
		sewed = copy.copy(soup)   # the sheets are painted from the triangles they were laid from
		sewed.places, (sewed.normals, sewed.uv), source = joined()
		sewed.node, sewed.wears = ([one[t] for t in source.tolist()] for one in (soup.node, soup.wears))
		print(f"{len(source) - len(soup.node):+d} triangles, so that plates meet corner to corner", flush=True)
		write(sewed, made, model)
		for other in (s for s in paint.SHIPS if s != SHIP):
			(Path(folder) / other).mkdir()
			colour, *rest = sheets(soup, {"marks": sizes["marks"]}, scales, sky, Path(folder) / other, other)["marks"]
			if any(a.read_bytes() != b.read_bytes() for a, b in zip(rest, made["marks"][1:])):
				raise ValueError(f"{other}'s marks change more than the colour of their sheet")
			model.with_name(f"{model.stem}-{other}.jpg").write_bytes(colour.read_bytes())
	# (from the whole shape: her damage regions are read off it, and are not to move with the clean-up)
	points.written(points.points(atlas.gather()), Path(args[1]).resolve())


if __name__ == "__main__":
	main()
