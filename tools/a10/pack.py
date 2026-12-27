# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs the A-10C and its stores for the game, the last step on a build: their pictures in KTX2, which stay compressed on
the graphics card. The jet goes through the F-16C's packer (../f16/pack.py), which also compresses its geometry and holds every
triangle to the build; the cockpit and the stores have their pictures alone packed (../texswap.py), and everything else in the
file is held byte for byte. Each picture is then decoded by the game's own transcoder and held to the build's, slot by slot. Any
difference is printed and fails the run. Keep the build: the checks and the distant stages read it.

usage: python3 -B pack.py BUILD.glb GAME.glb [POINTS.json]     (the points file for the jet alone)"""
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
QUALITY = "3"     # of 10: with nothing to see, and smaller
SIZES = 8         # the fewest smaller copies a picture must carry, or it shimmers far off
# The most a picture may be off, of 255: on the whole, and any one patch of this many texels a side on average, a channel at a
# time. A surface sheet carries three unlike numbers a texel (its share of the sky, roughness, metal), and a block across a hard
# shadow's edge can only keep the first near: 3 of 255 is about a hundredth of the sky's light, there alone
WHOLE, PATCH = 4.0, {"colour": (16, (3.0, 3.0, 3.0)), "surface": (32, (3.0, 2.0, 2.0))}


def load(path):
	data = Path(path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	return json.loads(data[20:20 + length]), data[28 + length:]


def view(gltf, binary, i):
	v = gltf["bufferViews"][i]
	return binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]


def slots(gltf):
	"""The image in each slot of each material: {(material, slot): image}."""
	found = {}
	for m in gltf["materials"]:
		bright = m.get("pbrMetallicRoughness", {})
		for slot, at in (("colour", bright.get("baseColorTexture")), ("light", m.get("emissiveTexture")), ("surface", bright.get("metallicRoughnessTexture")),
				("occlusion", m.get("occlusionTexture")), ("normal", m.get("normalTexture"))):
			if at:
				t = gltf["textures"][at["index"]]
				found[m["name"], slot] = t.get("source", t.get("extensions", {}).get("KHR_texture_basisu", {}).get("source"))
	return found


def decoded(data):
	"""A KTX2 picture as the game's transcoder reads it, (height, width, 3), and how many sizes it carries."""
	with tempfile.TemporaryDirectory() as folder:
		packed, raw = Path(folder) / "picture.ktx2", Path(folder) / "picture.raw"
		packed.write_bytes(data)
		width, height, sizes = map(int, subprocess.run(["node", str(HERE / "decode.mjs"), str(packed), str(raw)], capture_output=True, text=True, check=True).stdout.split())
		return np.fromfile(raw, np.uint8).reshape(height, width, 4)[..., :3].astype(np.float32), sizes


def pictures(build, game):
	"""What is wrong with the packed model's pictures, each held to the build's in the same slot."""
	(was, held), (now, packed) = load(build), load(game)
	one, two = slots(was), slots(now)
	problems, done = [f"{k}: its picture lost" for k in one.keys() - two.keys()] + [f"{k}: a picture from nowhere" for k in two.keys() - one.keys()], set()
	for key in sorted(one.keys() & two.keys()):
		pair = one[key], two[key]
		if pair in done:
			continue
		done.add(pair)
		source, image = was["images"][pair[0]], now["images"][pair[1]]
		if image["mimeType"] != "image/ktx2":
			problems.append(f"{key}: left as it was")
			continue
		true = np.asarray(Image.open(io.BytesIO(view(was, held, source["bufferView"]))).convert("RGB"), np.float32)
		try:
			seen, sizes = decoded(view(now, packed, image["bufferView"]))
		except subprocess.CalledProcessError:
			problems.append(f"{key}: does not decode")
			continue
		if seen.shape != true.shape:
			problems.append(f"{key}: {true.shape} became {seen.shape}")
			continue
		off = seen - true
		side, most = PATCH["colour" if key[1] in ("colour", "light") else "surface"]
		h, w = (n // side * side for n in off.shape[:2])
		whole, patch = float(np.sqrt((off ** 2).mean())), np.abs(off[:h, :w].reshape(h // side, side, w // side, side, 3).mean((1, 3))).max((0, 1))
		print(f"{key[0]} {key[1]}: {seen.shape[1]} by {seen.shape[0]}, {sizes} sizes, off by {whole:.2f} of 255, a patch of {side} texels by {patch.round(2).tolist()} at most")
		if whole > WHOLE or (patch > most).any() or sizes < SIZES:
			problems.append(f"{key}: too far off, or without its smaller sizes")
	return problems


def shape(build, game):
	"""What differs between two models whose pictures alone should: every other byte is the build's."""
	(was, held), (now, packed) = load(build), load(game)
	images = {i["bufferView"] for i in was["images"]}
	problems = [f"buffer view {i} differs" for i in range(len(was["bufferViews"])) if i not in images and view(was, held, i) != view(now, packed, i)]
	return problems + [f"its {k} differ" for k in ("nodes", "meshes", "accessors", "materials", "scenes", "samplers", "skins", "animations") if was.get(k) != now.get(k)]


def main():
	build, game = (Path(a).resolve() for a in sys.argv[1:3])
	if len(sys.argv) > 3:
		subprocess.run([sys.executable, "-I", str(TOOLS / "f16" / "pack.py"), str(build), str(Path(sys.argv[3]).resolve()), str(game), QUALITY], check=True)
		problems = []
	else:
		subprocess.run([sys.executable, "-B", str(TOOLS / "texswap.py"), str(build), str(game), "uastc", "", QUALITY], check=True)
		problems = shape(build, game)
	problems += pictures(build, game)
	for p in problems:
		print("FAIL", p)
	print(f"{build.name}: {build.stat().st_size / 1e6:.2f} -> {game.stat().st_size / 1e6:.2f} MB, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
