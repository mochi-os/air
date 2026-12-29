# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the H125 for the game: its pictures in KTX2 (../texswap.py), which stay compressed on the graphics
card, and the exterior's geometry meshopt-compressed, unquantised. No part is moved or merged. The smallest copies of the
exterior's pictures are cut (../levels.py): in them its red, white and blue run together, which draws it grey from afar.
The packed exterior is then decoded as the game decodes it and held to the build with the F/A-18C's comparison
(../fa18c/pack.py), triangle by triangle, at rest and flexed, texture places and vertex colours included; any difference
is printed and fails the run.
The cockpit, one skinned mesh a paint, has its pictures alone packed, and every other byte is held to the build's.

Texture places are kept on every paint: the callsign's faces carry no picture, and the engine lays the letters by them.

usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [QUALITY]     (1 to 10, how closely the pictures are kept: 3)
       python3 -I pack.py --compare OUT.glb OUT.json GAME.glb"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location("hornet_pack", TOOLS / "fa18c" / "pack.py")
hornet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hornet)
ford = hornet.ford
import levels
import texswap

texswap.MIN = 0     # the smallest pictures too: a plain normal map of 29 kB takes 5.6 MB of the card unpacked

# How many copies of each of the exterior's pictures stay, each half the size of the one before
COPIES = {"skin": 6, "trim": 6, "parts": 6, "skin_surface": 4, "trim_surface": 4, "parts_surface": 4}


def paint(gltf, backs, node, m):
	# How a part's paint is drawn: as the build has it, where the F/A-18C's draws all it sees through on both sides
	material = gltf["materials"][m]
	both = bool(material.get("doubleSided"))
	return hornet.look(gltf, material), both, json.dumps(material.get("extras", {}).get("lining")) if both else None


def pictures(source, out, quality):
	# The model with its pictures in KTX2, finely encoded: every sheet carries lettering, fine lines or a number a channel
	texswap.swap(str(source), str(out), "uastc", (), quality)
	left = [image.get("name") for image in ford.read(out.read_bytes())[0]["images"] if image["mimeType"] != "image/ktx2"]
	assert not left, f"pictures left as they were: {left}"


def level(path, source):
	# Says of each flexing part whose build tells of no turning normals that its normals do not turn, so that hornet.turned()
	# gives back only those the build has: the rotor's disc has none
	told = lambda p: all("NORMAL" in t for t in p.get("targets", []))
	built = ford.read(source)[0]
	still = {n["name"] for n in built["nodes"] if "mesh" in n and not all(told(p) for p in built["meshes"][n["mesh"]]["primitives"])}
	gltf, binary = ford.read(path.read_bytes())
	for m in gltf["meshes"]:
		for target in (t for p in m["primitives"] for t in p.get("targets", []) if m["name"] in still):
			count = gltf["accessors"][target["POSITION"]]["count"]
			binary += b"\0" * (-len(binary) % 4)
			gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": 12 * count})
			gltf["accessors"].append({"bufferView": len(gltf["bufferViews"]) - 1, "componentType": 5126, "count": count, "type": "VEC3"})
			target["NORMAL"] = len(gltf["accessors"]) - 1
			binary += b"\0" * (12 * count)
	gltf["buffers"][0]["byteLength"] = len(binary)
	path.write_bytes(ford.write(gltf, binary))


def packed(build, out, quality):
	with tempfile.TemporaryDirectory(prefix="h125pack") as folder:
		work = Path(folder)
		pictures(build, work / "ktx.glb", quality)
		shutil.copy(ford.GLTFPACK, work / "gltfpack")
		subprocess.run(texswap.boxed([str(work / "gltfpack"), "-i", str(work / "ktx.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-kn", "-km", "-ke", "-kv"]),
			check=True, cwd=work, env=dict(os.environ, BWRAP_PROJECT=folder))
		out.write_bytes(ford.names((work / "packed.glb").read_bytes()))
		level(out, build.read_bytes())
		hornet.turned(build.read_bytes(), out)
		levels.main(str(out), str(out), *(f"{name}={count}" for name, count in COPIES.items()))


def coloured(data):
	# {part: the places of its corners that carry a colour, in millimetres, each with it in 255ths, the step gltfpack keeps colours to}
	gltf, binary = ford.read(data)
	parent, _ = ford.tree(gltf)
	found = {}
	for i, n in enumerate(gltf["nodes"]):
		for p in gltf["meshes"][n["mesh"]]["primitives"] if "mesh" in n else []:
			if "COLOR_0" not in p["attributes"]:
				continue
			colour = ford.accessor(gltf, binary, p["attributes"]["COLOR_0"])
			colour = np.floor((colour if colour.dtype == np.float32 else colour / np.iinfo(colour.dtype).max) * 255 + 0.5)
			used = np.unique(ford.accessor(gltf, binary, p["indices"]))
			rows = np.hstack([np.round(ford.accessor(gltf, binary, p["attributes"]["POSITION"]) * 1000), colour])[used].astype(int)
			found.setdefault(gltf["nodes"][ford.owner(gltf, parent, i)]["name"], set()).update(map(tuple, rows.tolist()))
	return found


def compare(source, game, joints):
	gltf = ford.read(source)[0]
	fixed = [n["name"] for n in gltf["nodes"] if "mesh" in n and n["name"] not in joints]
	hornet.KEEP, hornet.NAMED, hornet.paint = tuple(fixed), re.compile(".*"), paint     # a part stays whole, and a paint is itself, by its name
	ford.textured = lambda material: True     # texture places are compared on every paint
	problems = hornet.compare(source, game, joints, {})
	before, after = coloured(source), coloured(game)
	return problems + [f"{part}: its corners' colours differ" for part in sorted(set(before) | set(after)) if before.get(part) != after.get(part)]


def unchanged(source, game):
	# What differs but the pictures between a model and its copy with its pictures packed
	(b, was), (g, now) = ford.read(source), ford.read(game)
	pictured = {image["bufferView"] for image in b["images"]}
	data = lambda gltf, binary, v: binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
	problems = [f"buffer view {i}: differs" for i, (v, w) in enumerate(zip(b["bufferViews"], g["bufferViews"])) if i not in pictured and data(b, was, v) != data(g, now, w)]
	problems += [f"{key}: differ" for key in ("nodes", "meshes", "skins", "accessors", "scenes") if b.get(key) != g.get(key)]
	return problems + [f"paint {m['name']}: differs" for m, n in zip(b["materials"], g["materials"], strict=True) if hornet.images(b, m) != hornet.images(g, n)]


def main():
	args = [a for a in sys.argv[1:] if a != "--compare"]
	build, points, out = [Path(a).resolve() for a in args[:3]]
	source = build.read_bytes()
	skinned, quality = bool(ford.read(source)[0].get("skins")), int(args[3]) if len(args) > 3 else 3
	if "--compare" not in sys.argv:
		pictures(build, out, quality) if skinned else packed(build, out, quality)
	problems = unchanged(source, out.read_bytes()) if skinned else compare(source, ford.plain(out), set(json.loads(points.read_text())["joints"]))
	for p in problems:
		print("FAIL", p)
	game = out.read_bytes()
	print(f"pack: {len(source) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(source)} -> {ford.draws(game)}, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
