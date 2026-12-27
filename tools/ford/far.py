# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""The Ford's distant model: what the game draws in place of the full model once the ship is small on
screen (below ford.json's stages.far). The build is posed as the game draws it (the deck-edge whips lowered,
as the engine sets them on loading, every other part at rest) and drawn in one call: every part but the
deck, its skirt and underside, which the full model keeps drawing at every range once it is loaded
(CARRIER_KEEP). Those are a second part, `deck`, drawn until then: a ship that is not the pilot's own stands
far off with no full model. Each part is carried into the model frame, each corner coloured by its paint as
an area of the paint's image round its UV (linear light, as glTF vertex colours are) in the shade of its
occlusion. A cut-out paint keeps the triangles whose image round their corners is mostly solid, coloured by
its solid part (the island's plating round its windows), and loses those mostly holes (the nets); a
see-through one (the vehicles' panes) reads as its own tint. gltfpack simplifies each paint by itself, and
their triangles are laid in one call in the order the game draws the full model's paints: where the game draws
this one the depth buffer cannot tell her parts tens of metres apart, and the last drawn shows. compress.mjs
packs them without changing that order. Then checked against the build: the same extent, one primitive a part,
no images.

usage: python3 -I far.py OUT.glb OUT.json FAR.glb [--ratio R] [--work DIR]
(R the share of triangles gltfpack keeps, default RATIO; DIR as pack.py's). The game's own model
(web/src/assets/ford.glb) gives the order of the paints: pack it first"""
import io, json, re, struct, subprocess, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402
import pack  # noqa: E402

KEEP = re.compile(r"^deck(_baked|_underside|_skirt)?$")   # engine.ts CARRIER_KEEP
# The nearest the game draws the far model: until the ship's length is back up to her far stage's size
# (the shipped ford.json's stages.far, which claude/scripts/air/stagemeasure.py measures in the game) times
# STAGE_MARGIN (engine.ts) reference pixels, each 1/1080 of the view's height, so a pixel there spans PIXEL
# metres; the far model's extent holds to within one
LENGTH, MARGIN = 332.6, 1.15
LIMIT = json.loads((HERE.parent.parent / "web/src/assets/ford.json").read_text())["stages"]["far"]
PIXEL = LENGTH / (LIMIT * MARGIN)
RATIO = 0.25
STRAY = 0.001   # how far simplifying may move a surface, as a share of the extent of what wears its paint: a third of a metre at most
GRID = 16383    # the steps her length is divided into for her corners' places, 2 cm each
GAME = HERE.parent.parent / "web/src/assets/ford.glb"
COMPRESS = HERE / "compress.mjs"
PAINT = {"name": "far", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.9}}
# The share of a part's light that comes from the sky, which the full model's occlusion shadows and this one's
# colours take in: by the game's day (engine.ts: a sun of 2.4 at 60 degrees, a hemisphere light of 0.9) a quarter
# on a deck, a third on a side in the sun and all of it on one out of it
SKY = 0.4
# Whether a ship's occlusion goes in a fourth value of her colours instead, by which the engine dims the sky's light alone (engine.ts ship_occlude), as the
# full model's surface map does. Measure both on each ship before choosing: a ship may match well enough with SKY, as the Ford does (2 views of 144 changed too
# much at 34 pixels, where 82 of the Prince of Wales's did)
APART = False
BOX = 512   # an image is averaged over a box 1/BOX of its width round each UV: its colour as a few pixels see it


def linear(srgb):
	return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


class Paint:
	# A material's colour at a UV: its factor times its image, averaged over a box round the UV; for a
	# cut-out paint, over the box's solid texels, with the share of them (its cover). `shade` is the image
	# whose red is the material's occlusion
	def __init__(self, material, image, shade=None):
		pbr = material.get("pbrMetallicRoughness", {})
		self.factor = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1])[:3], float)
		self.cut = material.get("alphaMode") == "MASK"
		self.table = None
		if image is not None:
			from PIL import Image
			rgba = np.asarray(Image.open(io.BytesIO(image)).convert("RGBA"), float) / 255
			solid = rgba[:, :, 3] >= material.get("alphaCutoff", 0.5) if self.cut else np.ones(rgba.shape[:2], bool)
			light, open_ = linear(rgba[:, :, :3]), np.ones(rgba.shape[:2])
			if shade is not None:
				open_ = np.asarray(Image.open(io.BytesIO(shade)).convert("RGB").getchannel("R").resize((rgba.shape[1], rgba.shape[0]), Image.BILINEAR), float) / 255
				light *= 1 if APART else 1 - SKY * (1 - open_[:, :, None])
			pixels = np.concatenate([light * solid[:, :, None], solid[:, :, None], (open_ * solid)[:, :, None]], axis=2)
			self.height, self.width = pixels.shape[:2]
			self.table = np.zeros((self.height + 1, self.width + 1, 5))
			self.table[1:, 1:] = pixels.cumsum(axis=0).cumsum(axis=1)
			self.reach = max(1, self.width // BOX)

	def colour(self, uv):
		# (colours, covers) at each UV
		if self.table is None or uv is None:
			n = len(uv) if uv is not None else 1
			return np.tile([*self.factor, 1][:3 + APART], (n, 1)), np.ones(n)
		x = np.floor((uv[:, 0] % 1.0) * self.width).astype(int)
		y = np.floor((uv[:, 1] % 1.0) * self.height).astype(int)
		x0, x1 = np.clip(x - self.reach, 0, self.width), np.clip(x + self.reach + 1, 0, self.width)
		y0, y1 = np.clip(y - self.reach, 0, self.height), np.clip(y + self.reach + 1, 0, self.height)
		t = self.table
		total = t[y1, x1] - t[y0, x1] - t[y1, x0] + t[y0, x0]
		solid = total[:, 3]
		return np.concatenate([self.factor * total[:, :3], total[:, 4:4 + APART]], axis=1) / np.maximum(solid, 1)[:, None], solid / ((x1 - x0) * (y1 - y0))


def spread(paint, uv, triangles, steps=6):
	# Each corner the mean paint of the triangles it is on, each weighing its area on the image and read in the
	# middles of steps * steps equal pieces: read at its corners alone, a large face's stains and lines are
	# whatever lay under three points of it
	i, j = np.meshgrid(np.arange(steps), np.arange(steps), indexing="ij")
	two = np.concatenate([np.stack([i, j], 2)[i + j < steps] + 1 / 3, np.stack([i, j], 2)[i + j < steps - 1] + 2 / 3]) / steps
	at = uv[triangles]
	a, b = at[:, 1] - at[:, 0], at[:, 2] - at[:, 0]
	area = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) + 1e-12
	mean = sum(paint.colour(at[:, 0] + a * s + b * t)[0] for s, t in two) / len(two)
	total, weight = np.zeros((len(uv), mean.shape[1])), np.zeros(len(uv))
	for k in range(3):
		np.add.at(total, triangles[:, k], mean * area[:, None])
		np.add.at(weight, triangles[:, k], area)
	return total / np.maximum(weight, 1e-300)[:, None]


def posed(path, ship):
	# Each node's world matrix as the game draws the ship: the whips lowered (engine.ts init_carrier_model
	# sets every antenna_ joint to its last key), every other joint at rest
	joints = ship.get("joints", {})
	lowered = {name: j["keys"][-1][1] for name, j in joints.items() if name.startswith("antenna_")}
	return verify.Model(path).worlds(verify.pose(joints, {"joints": lowered}))


def kept(gltf, parent, i):
	# Whether the full model keeps drawing node i at every range (it or a node above it is CARRIER_KEEP's)
	while i is not None:
		if KEEP.match(gltf["nodes"][i].get("name", "")):
			return True
		i = parent.get(i)
	return False


def gather(path, ship, whole=False, deck=False):
	# The parts the far model draws, as (positions, normals, colours, triangles) in the model frame, or with
	# `deck` those the full model keeps drawing; `whole` colours a painted face by the mean over it (spread()),
	# not by its corners; and `paints`, each triangle's paint by its place in the file, -1 for none
	data = Path(path).read_bytes()
	gltf, binary = pack.read(data)
	parent, _ = pack.tree(gltf)
	worlds = posed(path, ship)
	images = []
	for image in gltf.get("images", []):
		v = gltf["bufferViews"][image["bufferView"]]
		images.append(binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])
	paints = {}

	def paint(m):
		if m not in paints:
			material = gltf["materials"][m]
			texture = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
			source = lambda t: images[gltf["textures"][t["index"]]["source"]] if t else None
			paints[m] = Paint(material, source(texture), source(material.get("occlusionTexture")))
		return paints[m]

	out = {"positions": [], "normals": [], "colours": [], "triangles": [], "paints": []}
	count = 0
	for i, n in enumerate(gltf["nodes"]):
		if "mesh" not in n or i not in worlds or kept(gltf, parent, i) != deck:
			continue
		M = worlds[i]
		R, t = M[:3, :3], M[:3, 3]
		flip = np.linalg.det(R) < 0
		for p in gltf["meshes"][n["mesh"]]["primitives"]:
			at = p["attributes"]
			corners = pack.accessor(gltf, binary, at["POSITION"]).astype(float)
			index = pack.accessor(gltf, binary, p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(len(corners)).reshape(-1, 3)
			if flip:
				index = index[:, [0, 2, 1]]
			normal = pack.accessor(gltf, binary, at["NORMAL"]).astype(float) @ np.linalg.inv(R) if "NORMAL" in at else np.zeros_like(corners)
			normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
			uv = pack.accessor(gltf, binary, at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else None
			colour, cover = paint(p["material"]).colour(uv) if "material" in p else (np.ones((len(corners), 3 + APART)), np.ones(len(corners)))
			cover = np.broadcast_to(cover, (len(corners),))
			index = index[cover[index].mean(axis=1) >= 0.5]   # a cut-out's triangles mostly holes go
			if whole and uv is not None and len(index) and "material" in p and paint(p["material"]).table is not None and not paint(p["material"]).cut:
				colour = spread(paint(p["material"]), uv, index)
			out["positions"].append(corners @ R.T + t)
			out["normals"].append(normal)
			out["colours"].append(np.broadcast_to(colour, (len(corners), 3 + APART)))
			out["triangles"].append(index + count)
			out["paints"].append(np.full(len(index), p.get("material", -1)))
			count += len(corners)
	return {k: np.concatenate(v) for k, v in out.items()}


def model(parts, deck=None):
	# A GLB of one node drawing the parts in one primitive, its colours in its vertices; with the deck's parts,
	# a second node of the same make, named as the full model's so that the engine knows it (CARRIER_KEEP)
	out = pack.Writer()
	nodes, meshes = [], []
	for name, drawn in (("far", parts), ("deck", deck)):
		if drawn is None:
			continue
		attributes = {
			"POSITION": out.accessor(drawn["positions"].astype(np.float32), {"componentType": 5126, "type": "VEC3", "min": [], "max": []}, 34962),
			"NORMAL": out.accessor(drawn["normals"].astype(np.float32), {"componentType": 5126, "type": "VEC3"}, 34962),
			"COLOR_0": out.accessor(np.clip(drawn["colours"], 0, 1).astype(np.float32), {"componentType": 5126, "type": f"VEC{drawn['colours'].shape[1]}"}, 34962),
		}
		indices = out.accessor(drawn["triangles"].reshape(-1).astype(np.uint32), {"componentType": 5125, "type": "SCALAR"}, 34963)
		nodes.append({"name": name, "mesh": len(meshes)})
		meshes.append({"name": name, "primitives": [{"attributes": attributes, "indices": indices, "material": 0}]})
	gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes,
		"materials": [PAINT],
		"accessors": out.accessors, "bufferViews": out.views}
	blob = b"".join(out.chunks)
	gltf["buffers"] = [{"byteLength": len(blob)}]
	return pack.write(gltf, blob)


def drawn(gltf):
	# The names of a model's paints in the order the game draws them: as they first come in its scene, which is the order the engine takes
	# its own copies of them in (ship_copy) and three.js sorts by
	names, waiting = [], gltf["scenes"][gltf.get("scene", 0)]["nodes"][::-1]
	while waiting:
		n = gltf["nodes"][waiting.pop()]
		for p in gltf["meshes"][n["mesh"]]["primitives"] if "mesh" in n else []:
			name = gltf["materials"][p["material"]]["name"]
			if name not in names:
				names.append(name)
		waiting += n.get("children", [])[::-1]
	return names


def ordered(parts, deck, names, order, work, ratio=RATIO, stray=STRAY):
	# The far model's GLB with each part's triangles in the order of their paints (`names`, by gather()'s numbers; `order`, by drawn()):
	# each paint simplified by itself, then all laid in one primitive and compressed as they lie. deck may be None
	drawing = {"far": parts, **({"deck": deck} if deck else {})}
	raw, prims, paints = pack.Writer(), [], []
	for part, d in drawing.items():
		place = np.array([order.index(n) if n in order else -1 for n in names] + [-1])[d["paints"]]
		if (place < 0).any():
			raise ValueError(f"the game's model lacks a paint of the {part}'s: {sorted({names[i] for i in set(d['paints'][place < 0].tolist())})}")
		for k in np.unique(place):
			corner, index = np.unique(d["triangles"][place == k], return_inverse=True)
			prims.append({"attributes": {
				"POSITION": raw.accessor(d["positions"][corner].astype(np.float32), {"componentType": 5126, "type": "VEC3", "min": [], "max": []}, 34962),
				"NORMAL": raw.accessor(d["normals"][corner].astype(np.float32), {"componentType": 5126, "type": "VEC3"}, 34962),
				"COLOR_0": raw.accessor(np.clip(d["colours"][corner], 0, 1).astype(np.float32), {"componentType": 5126, "type": f"VEC{d['colours'].shape[1]}"}, 34962)},
				"indices": raw.accessor(index.reshape(-1).astype(np.uint32), {"componentType": 5125, "type": "SCALAR"}, 34963), "material": len(paints)})
			paints.append({"name": f"{part}_{k:03}"})   # gltfpack merges by paint, so each keeps its place in its name
	blob = b"".join(raw.chunks)
	(work / "far-raw.glb").write_bytes(pack.write({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
		"meshes": [{"primitives": prims}], "materials": paints, "accessors": raw.accessors, "bufferViews": raw.views, "buffers": [{"byteLength": len(blob)}]}, blob))
	pack.sandboxed([str(pack.GLTFPACK), "-i", str(work / "far-raw.glb"), "-o", str(work / "far-simple.glb"), "-km", "-si", str(ratio), "-se", str(stray)])
	gltf, binary = pack.read((work / "far-simple.glb").read_bytes())
	_, world = pack.tree(gltf)
	pieces = sorted(((gltf["materials"][p["material"]]["name"], i, p) for i, n in enumerate(gltf["nodes"]) if "mesh" in n for p in gltf["meshes"][n["mesh"]]["primitives"]), key=lambda q: q[:2])

	def values(p, name):
		a = pack.accessor(gltf, binary, p["attributes"][name])
		return a.astype(float) / (np.iinfo(a.dtype).max if gltf["accessors"][p["attributes"][name]].get("normalized") else 1)
	out, nodes, meshes = pack.Writer(), [], []
	for part in drawing:
		mine = [(world[i], p) for name, i, p in pieces if name.rsplit("_", 1)[0] == part]
		corners = [values(p, "POSITION") for _, p in mine]
		first = np.cumsum([0] + [len(c) for c in corners])
		at = np.concatenate([c @ m[:3, :3].T + m[:3, 3] for c, (m, _) in zip(corners, mine)])
		low = at.min(axis=0)
		step = float((at.max(axis=0) - low).max()) / GRID
		normals = np.concatenate([values(p, "NORMAL")[:, :3] for _, p in mine])   # each piece only moved and scaled alike all ways
		normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-9)[:, None]
		colours = np.concatenate([values(p, "COLOR_0")[:, :parts["colours"].shape[1]] for _, p in mine])
		index = np.concatenate([pack.accessor(gltf, binary, p["indices"]).astype(np.int64) + n for (_, p), n in zip(mine, first)]).astype(np.uint32)
		padded = lambda v, kind: np.concatenate([v, np.zeros((len(v), 4 - v.shape[1]), v.dtype)], axis=1).round().astype(kind)
		attributes = {}
		for name, v, like in (("POSITION", padded((at - low) / step, np.uint16), {"componentType": 5123, "type": "VEC3"}),
				("NORMAL", padded(normals * 127, np.int8), {"componentType": 5120, "type": "VEC3", "normalized": True}),
				("COLOR_0", padded(np.clip(colours, 0, 1) * 255, np.uint8), {"componentType": 5121, "type": f"VEC{colours.shape[1]}", "normalized": True})):
			attributes[name] = out.accessor(v, like, 34962)
			out.views[-1]["byteStride"] = v.itemsize * 4
			if name == "POSITION":
				out.accessors[-1].update(min=v[:, :3].min(axis=0).tolist(), max=v[:, :3].max(axis=0).tolist())
		nodes.append({"name": part, "mesh": len(meshes), "translation": low.tolist(), "scale": [step] * 3})
		meshes.append({"name": part, "primitives": [{"attributes": attributes, "indices": out.accessor(index, {"componentType": 5125, "type": "SCALAR"}, 34963), "material": 0}]})
	blob = b"".join(out.chunks)
	(work / "far-plain.glb").write_bytes(pack.write({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes, "materials": [PAINT],
		"accessors": out.accessors, "bufferViews": out.views, "buffers": [{"byteLength": len(blob)}], "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"]}, blob))
	subprocess.run(["node", str(COMPRESS), str(work / "far-plain.glb"), str(work / "far.glb")], check=True)
	return (work / "far.glb").read_bytes()


def extent(positions):
	return positions.min(axis=0), positions.max(axis=0)


def check(parts, far, slack=PIXEL, deck=None):
	# What is wrong with a far model (plain) against the parts it was made from: a list, none if sound
	gltf, binary = pack.read(far)
	problems = []
	if gltf.get("images"):
		problems.append("it carries images")
	parent, world = pack.tree(gltf)
	corners, calls = {"far": [], "deck": []}, {"far": 0, "deck": 0}
	for i, n in enumerate(gltf["nodes"]):
		if "mesh" in n:
			part = "deck" if kept(gltf, parent, i) else "far"
			for p in gltf["meshes"][n["mesh"]]["primitives"]:
				calls[part] += 1
				if "COLOR_0" not in p["attributes"]:
					problems.append("a primitive without vertex colours")
				raw = pack.accessor(gltf, binary, p["attributes"]["POSITION"])
				v = raw.astype(float)
				if gltf["accessors"][p["attributes"]["POSITION"]].get("normalized"):
					v /= np.iinfo(raw.dtype).max
				corners[part].append(v @ world[i][:3, :3].T + world[i][:3, 3])
	for part, made, its in (("far", parts, "its"), ("deck", deck, "its deck's")):
		wanted = 0 if made is None else 1
		if calls[part] != wanted:
			problems.append(f"{'it draws' if part == 'far' else 'its deck is drawn'} in {calls[part]} calls, not {wanted}")
		if made is None or not corners[part]:
			continue
		low, high = extent(np.concatenate(corners[part]))
		want_low, want_high = extent(made["positions"])
		for axis, name in enumerate("xyz"):
			if abs(low[axis] - want_low[axis]) > slack or abs(high[axis] - want_high[axis]) > slack:
				problems.append(f"{its} extent in {name} is {low[axis]:.2f}..{high[axis]:.2f}, the parts' {want_low[axis]:.2f}..{want_high[axis]:.2f}")
	return problems


def main():
	args = sys.argv[1:]
	ratio = float(args[args.index("--ratio") + 1]) if "--ratio" in args else RATIO
	work = Path(args[args.index("--work") + 1]) if "--work" in args else pack.WORK
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	work = work.resolve()
	work.mkdir(parents=True, exist_ok=True)
	parts = gather(source, json.loads(ship.read_text()), whole=True)
	deck = gather(source, json.loads(ship.read_text()), whole=True, deck=True)
	names = [m["name"] for m in pack.read(source.read_bytes())[0]["materials"]]
	out.write_bytes(ordered(parts, deck, names, drawn(pack.read(GAME.read_bytes())[0]), work, ratio))
	problems = check(parts, pack.plain(out), deck=deck)
	for p in problems:
		print("FAIL", p)
	gltf, _ = pack.read(pack.plain(out))
	triangles = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
	print(f"far: {len(parts['triangles']) + len(deck['triangles'])} triangles -> {triangles}, {out.stat().st_size / 1e6:.2f} MB, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
