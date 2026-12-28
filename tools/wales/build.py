# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds HMS Prince of Wales: her shape from facts.json (shape.py, arms.py), laid on sheets (atlas.py), what no side sees left out, shaded
# (../occlude.py, which runs Blender), painted (paint.py) and written as one glTF binary with its points file beside it.
#
# usage: python3 -B build.py OUT.glb OUT.json [--draft] [--cache FOLDER]
# --draft paints at half size and leaves the shading out. Working files go to WALES_SCRATCH if it is set.
import copy
import io
import json
import os
import struct
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its threads spin over small arrays: on a busy machine the shape takes ten times as long

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
import atlas  # noqa: E402
import paint  # noqa: E402
import parted  # noqa: E402
import points  # noqa: E402
import seams  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402
import tuck  # noqa: E402

REACH, SAMPLES = 12.0, 48   # how far off a surface still shades another, metres; rays a texel
ENDLESS = 1000.0   # metres: past anything of hers
PLAIN = {"glass": (0.12, 0.0), "net": (0.9, 0.0), "rail": (0.6, 0.0)}   # roughness and metalness of the plain paints
BLOCK = 16   # texels: where a square this size of a sheet is all blank, it holds one colour
FLAT = 5   # steps of 127 a relief picture may lean and still be left out as flat: about 2 degrees
TILE, MESHES, CORD = 64, 4, 3   # the nets' picture: its size, the meshes across it, a cord's width, in texels


def texels(soup, scales):
	# The metres a texel covers, by triangle
	out = np.ones(len(soup.node), np.float32)
	wears = np.array(soup.wears)
	for name, scale in scales.items():
		mine = wears == name
		out[mine] = 1 / scale[0] if name == "deck" else 1 / (scale * soup.weight[soup.island[mine]])
	return out


def brushes(layout, soup, sizes, cache):
	names, nodes = sorted(set(soup.paint)), sorted(set(soup.node))
	unknown = set(names) - set(paint.ROUGH) - set(atlas.PLAIN)
	if unknown:
		raise ValueError(f"no finish for {sorted(unknown)}")
	used = [n if n in paint.ROUGH else "grey" for n in names]
	finish, node = np.array([names.index(p) for p in soup.paint]), np.array([nodes.index(n) for n in soup.node])

	def common(y, x, t, where, normal, sky, texel):
		return paint.paint(layout, where, normal, finish[t], used, node[t], nodes, sky, texel)

	def deck():
		key = sheets.digest((HERE / "paint.py").read_bytes(), (HERE.parent / "brush.py").read_bytes(), layout["paint"], layout["elevators"], atlas.DECK, sizes["deck"])
		drawn = sheets.kept(cache, "deck", key, lambda: (paint.deck(layout, atlas.DECK, sizes["deck"]).colour * 65535 + 0.5).clip(0, 65535).astype(np.uint16))

		def brush(y, x, t, where, normal, sky, texel):
			_, rough, metal, relief = common(y, x, t, where, normal, sky, texel)
			return drawn[y, x] / np.float32(65535), rough, metal, relief
		return brush
	return {n: deck if n == "deck" else lambda: common for n in sizes}


def netted(path, tone):
	# The nets' material made a net of cord with its holes cut out, as the Ford's (../ford/build.py): a small picture whose alpha is the cord, laid
	# square on each panel's own plane
	raw = Path(path).read_bytes()
	size = struct.unpack("<I", raw[12:16])[0]
	document, data = json.loads(raw[20:20 + size]), bytearray(raw[28 + size:])
	number = next((i for i, m in enumerate(document["materials"]) if m["name"] == "net"), None)
	if number is None:
		return

	def view(piece, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(piece), **({"target": target} if target else {})})
		data.extend(piece)
		return len(document["bufferViews"]) - 1

	def read(index):
		a = document["accessors"][index]
		return np.frombuffer(data, np.float32, a["count"] * 3, document["bufferViews"][a["bufferView"]]["byteOffset"]).reshape(-1, 3).astype(float)

	cord = np.arange(TILE) % (TILE // MESHES) < CORD
	light = np.array(tone[:3])
	screen = np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055)
	picture = np.zeros((TILE, TILE, 4), np.uint8)
	picture[..., :3] = np.round(screen * 255)
	picture[..., 3] = 255 * (cord[:, None] | cord[None])
	file = io.BytesIO()
	Image.fromarray(picture).save(file, "PNG")
	document.setdefault("images", []).append({"name": "net", "mimeType": "image/png", "bufferView": view(file.getvalue())})
	document.setdefault("samplers", []).append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
	document.setdefault("textures", []).append({"sampler": len(document["samplers"]) - 1, "source": len(document["images"]) - 1})
	document["materials"][number] = {"name": "net", "pbrMetallicRoughness": {"baseColorTexture": {"index": len(document["textures"]) - 1}, "metallicFactor": PLAIN["net"][1], "roughnessFactor": PLAIN["net"][0]},
		"alphaMode": "MASK", "doubleSided": True}
	for mesh in document["meshes"]:
		for piece in mesh["primitives"]:
			if piece["material"] != number:
				continue
			place, normal = (read(piece["attributes"][n]) for n in ("POSITION", "NORMAL"))
			along = np.stack([normal[:, 2], np.zeros(len(normal)), -normal[:, 0]], 1)   # level, in the panel's plane; a level panel's runs fore and aft
			level = np.linalg.norm(along, axis=1) < 0.05
			along[level] = np.cross([0.0, 0.0, 1.0], normal[level])
			along /= np.linalg.norm(along, axis=1)[:, None]
			tile = np.where(np.abs(normal[:, 1]) < 0.5, atlas.NET[1], atlas.NET[0])
			uv = np.stack([(place * along).sum(1), (place * np.cross(normal, along)).sum(1)], 1) / tile[:, None]
			document["accessors"].append({"bufferView": view(uv.astype(np.float32).tobytes(), 34962), "componentType": 5126, "count": len(uv), "type": "VEC2"})
			piece["attributes"]["TEXCOORD_0"] = len(document["accessors"]) - 1
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x004E4942) + data)


def blocked(fill):
	# sheets.py's way of filling the blanks round the islands, but with one colour to each square no island or margin comes into: a blend there shows
	# nowhere, and costs the packed game model 4 MB
	def made(picture, bare):
		picture = fill(picture, bare)
		high, wide = bare.shape
		rows, columns = np.nonzero(bare.reshape(high // BLOCK, BLOCK, wide // BLOCK, BLOCK).all((1, 3)))
		for y, x in zip(rows * BLOCK, columns * BLOCK):
			square = picture[y : y + BLOCK, x : x + BLOCK]
			square[:] = square.mean((0, 1)) + 0.5
		return picture
	return made


def smoothed(path):
	# Takes out each relief picture that nowhere turns the light by more than FLAT: nobody can see it, and the game would load it and read it at
	# every pixel. The pictures' own places in the file go with them.
	raw = Path(path).read_bytes()
	size = struct.unpack("<I", raw[12:16])[0]
	document, data = json.loads(raw[20:20 + size]), raw[28 + size:]
	views, images, textures = document["bufferViews"], document.get("images", []), document.get("textures", [])
	piece = lambda v: data[v["byteOffset"]:v["byteOffset"] + v["byteLength"]]
	out = set()
	for m in document["materials"]:
		if "normalTexture" in m:
			image = textures[m["normalTexture"]["index"]]["source"]
			lean = np.asarray(Image.open(io.BytesIO(piece(views[images[image]["bufferView"]]))).convert("RGB"))[..., :2].astype(int) - 128
			if np.abs(lean).max() <= FLAT:
				out.add(image)
				del m["normalTexture"]
	gone = {images[i]["bufferView"] for i in out}
	place, kept = {}, bytearray()
	for i, v in enumerate(views):
		if i not in gone:
			kept.extend(b"\0" * (-len(kept) % 4))
			place[i], start = len(place), len(kept)
			kept.extend(piece(v))
			v["byteOffset"] = start
	kept.extend(b"\0" * (-len(kept) % 4))
	image_, texture_ = ({old: new for new, old in enumerate(o)} for o in ([i for i in range(len(images)) if i not in out], [i for i, t in enumerate(textures) if t["source"] not in out]))
	document["bufferViews"] = [v for i, v in enumerate(views) if i not in gone]
	document["images"] = [{**im, "bufferView": place[im["bufferView"]]} for i, im in enumerate(images) if i not in out]
	document["textures"] = [{**t, "source": image_[t["source"]]} for t in textures if t["source"] not in out]
	for a in document["accessors"]:
		a["bufferView"] = place[a["bufferView"]]
	for m in document["materials"]:
		for slot in (m.get("pbrMetallicRoughness", {}).get("baseColorTexture"), m.get("pbrMetallicRoughness", {}).get("metallicRoughnessTexture"), m.get("occlusionTexture"), m.get("normalTexture")):
			if slot:
				slot["index"] = texture_[slot["index"]]
	document["buffers"][0]["byteLength"] = len(kept)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(kept)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(kept), 0x004E4942) + kept)
	return sorted(images[i]["name"] for i in out)


def settled(soup, cache=None, scratch=None, tell=lambda what: None):
	# The shape as it is drawn: the faces no side sees taken, those in one plane parted, the large ones mostly hidden cut down
	key = sheets.digest(*((HERE.parent / "sheets.py").read_bytes(), (HERE / "atlas.py").read_bytes(), (HERE / "parted.py").read_bytes()), soup.places.tobytes(), soup.node, soup.wears)
	sheets.taken(soup, sheets.kept(cache, "seen", key, lambda: atlas.hidden(soup, scratch)))
	# after the hidden faces are gone: a block's foot moved off another it never shows beside would lift its walls off what it stands on
	moved, large = parted.part(soup)
	tell(f"{moved} faces parted from others in their plane; {len(large)} too large to part")
	cut, pieces = atlas.trim(soup, sheets.kept(cache, "trimmed", key, lambda: atlas.trimmed(soup, scratch)))
	tell(f"{len(soup.node)} triangles kept; {cut} large ones mostly hidden cut down to {pieces} pieces")
	return soup


def lifted(soup, sizes, sky, far, fixed):
	# The shade of the sheets with every fixed face nothing gets out from (`far`: the same bake, looking without end) in the shade of those beside
	# it. The walls shut in behind the stern's after face are so: nobody sees them, but their black ran into the last texels of the plates they
	# end, and through the blocks of four by four a packed picture is made of, as a dark line up the corner with dark patches beside it
	out = {}
	for name in sky:
		middle, index, _ = sheets.raster(soup, name, sizes[name])
		on, most = middle >= 0, np.zeros(len(soup.node), np.uint8)
		np.maximum.at(most, middle[on], far[name][on])
		shut = on & ((most == 0) & fixed)[middle]
		out[name] = sheets.lent(soup, index, np.where(shut, -1, middle), sky[name])
		print(f"{name}: {shut.sum() / max(on.sum(), 1):.1%} of what is painted is shut in", flush=True)
	return out


def sewn(soup):
	# Every plate's edge given the corners that lie along it (../seams.py), once all is painted: no shape, shade or paint changes. How many triangles that adds.
	# Then a plate that ends on another's face ends just behind it (../tuck.py), or its edge shows through the face as a dotted line
	node, before = np.array(soup.node), len(soup.node)
	soup.places, (soup.normals, soup.uv), source = seams.sealed(soup.places, np.where(node == "island", "hull", node), (soup.normals, soup.uv))
	soup.node, soup.paint, soup.wears, soup.smooth, soup.source = ([one[t] for t in source.tolist()] for one in (soup.node, soup.paint, soup.wears, soup.smooth, soup.source))
	soup.island = soup.island[source]
	node = np.array(soup.node)
	soup.places = tuck.tucked(soup.places, np.where(node == "island", "hull", node))
	return len(soup.node) - before


def main():
	sheets.filled = blocked(sheets.filled)
	args = sys.argv[1:]
	draft = "--draft" in args
	cache = args[args.index("--cache") + 1] if "--cache" in args else None
	model, scratch, began = Path(args[0]).resolve(), os.environ.get("WALES_SCRATCH"), time.time()
	model.unlink(missing_ok=True)
	tell = lambda what: print(f"{time.time() - began:.0f} s: {what}", flush=True)
	sizes = {n: (w // 2, h // 2) if draft else (w, h) for n, (w, h) in atlas.SIZES.items()}
	layout = shape.load()
	soup = atlas.gather(layout)
	tell(f"{len(soup.node)} triangles gathered")
	whole = copy.copy(soup)   # the ship file is read off the whole shape, not what is left once the faces no side sees are taken
	settled(soup, cache, scratch, tell)
	scales = atlas.lay(soup, sizes, tell)
	sky = None
	if not draft:
		fixed = np.isin(np.array(soup.node), ("hull", "island"))
		key, bake = sheets.occlusion(soup, sizes, ~fixed, REACH, SAMPLES, scratch)
		sky = sheets.kept(cache, "occlusion", key, bake)
		key, bake = sheets.occlusion(soup, sizes, ~fixed, ENDLESS, SAMPLES, scratch)
		sky = lifted(soup, sizes, sky, sheets.kept(cache, "shut", key, bake), fixed)
		tell("shaded")
	tone = paint.colours(layout)
	plain = {n: (tone[n], *v) for n, v in PLAIN.items()}
	with tempfile.TemporaryDirectory(dir=scratch) as folder:
		made = sheets.pictures(soup, sizes, texels(soup, scales), sky, brushes(layout, soup, sizes, cache), tone["grey"], folder, quality=(93, 100, 94), fill=True)   # the surface sheet's blue is the metalness, which JPEG keeps worst
		tell("painted")
		tell(f"{sewn(soup)} triangles more, so that plates meet corner to corner")
		sheets.write(soup, made, model, "wales", plain, "apps/air/tools/wales/build.py")
	tell(f"left out as flat: {', '.join(smoothed(model)) or 'none'}")
	netted(model, tone["net"])
	points.write(points.points(layout, whole, scratch), Path(args[1]).resolve())
	tell("written")


if __name__ == "__main__":
	main()
