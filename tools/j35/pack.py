# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs the J-35's builds for the game, the last step on each: pictures in KTX2, which stay compressed on the graphics card,
and the exterior's and the distant stages' geometry meshopt-compressed, unquantised. Each packed file is held to its build: the
exterior by ../j20/pack.py, triangle by triangle as the game decodes it; the distant stages the same way, their colours with
them; the cockpit's and the folding PL-15's shapes, which are not packed, byte for byte. Any difference fails the run. Keep the
builds: the checks and the distant stages read them.

usage: python3 -I pack.py BUILDS OUT [exterior|cockpit|round|far ...]     (folders of the files under the names the game loads)"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
import texswap

spec = importlib.util.spec_from_file_location("ford_pack", TOOLS / "ford" / "pack.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)
QUALITY = 3     # of 10: how closely the pictures are kept


def pictures(path):
	# Fails unless every picture is compressed: texswap.py passes over small ones
	left = [i["name"] for i in ford.read(path.read_bytes())[0]["images"] if i["mimeType"] != "image/ktx2"]
	assert not left, f"{path.name}: pictures left as they were: {left}"


def exterior(build, out):
	subprocess.run([sys.executable, "-I", str(TOOLS / "j20" / "pack.py"), str(build), str(build.with_suffix(".json")), str(out), str(QUALITY)], check=True)
	pictures(out)


def repainted(build, out):
	# The pictures alone packed, and the rest seen to be the build's
	count = len(ford.read(build.read_bytes())[0]["images"])
	texswap.swap(str(build), str(out), "uastc", range(count), QUALITY)
	pictures(out)
	(before, x), (after, y) = ford.read(build.read_bytes()), ford.read(out.read_bytes())
	view = lambda gltf, binary, i: binary[gltf["bufferViews"][i].get("byteOffset", 0):][:gltf["bufferViews"][i]["byteLength"]]
	images = {i["bufferView"] for i in before["images"]}
	assert len(before["bufferViews"]) == len(after["bufferViews"]), f"{out.name}: its parts differ from the build's"
	for i in set(range(len(before["bufferViews"]))) - images:
		assert view(before, x, i) == view(after, y, i), f"{out.name}: its shape differs from the build's"
	for key in ("nodes", "meshes", "accessors", "skins", "scenes"):
		assert before.get(key) == after.get(key), f"{out.name}: its {key} differ from the build's"
	print(f"{out.name}: the shape is its build's, byte for byte")


def drawn(data):
	# {node: its triangles in one order}: a corner's position, normal and colour, each triangle from its least corner on
	gltf, binary = ford.read(data)
	_, world = ford.tree(gltf)
	out = {}
	for i, node in enumerate(gltf["nodes"]):
		if "mesh" not in node:
			continue
		assert np.allclose(world[i], np.eye(4)), node["name"]
		corners = []
		for p in gltf["meshes"][node["mesh"]]["primitives"]:
			at = [ford.accessor(gltf, binary, p["attributes"][k]) for k in ("POSITION", "NORMAL", "COLOR_0")]
			at = [a.astype(float) / (np.iinfo(a.dtype).max if a.dtype.kind == "u" else 1) for a in at]
			corners.append(np.concatenate(at, 1)[ford.accessor(gltf, binary, p["indices"]).astype(int).reshape(-1, 3)])
		t = np.concatenate(corners)
		t = t[np.linalg.norm(np.cross(t[:, 1, :3] - t[:, 0, :3], t[:, 2, :3] - t[:, 0, :3]), axis=1) > 1e-12]
		turns = np.stack([np.roll(t, -k, 1).reshape(len(t), -1) for k in range(3)], 1)
		first = [min(range(3), key=lambda k: tuple(turn[k])) for turn in turns]
		t = turns[np.arange(len(t)), first]
		out[node["name"]] = t[np.lexsort(t.T[::-1])]
	return out


def far(build, out):
	with tempfile.TemporaryDirectory(prefix="j35pack") as folder:
		work = Path(folder)
		shutil.copy(ford.GLTFPACK, work / "gltfpack")
		shutil.copy(build, work / "far.glb")
		subprocess.run(texswap.boxed([str(work / "gltfpack"), "-i", str(work / "far.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-vc", "16", "-kn", "-km", "-ke"]),
			check=True, cwd=work, env=dict(os.environ, BWRAP_PROJECT=folder))
		out.write_bytes(ford.names((work / "packed.glb").read_bytes()))
	before, after = drawn(build.read_bytes()), drawn(ford.plain(out))
	assert set(before) == set(after), f"{out.name}: its stages differ from the build's: {set(before) ^ set(after)}"
	for name, t in before.items():
		assert t.shape == after[name].shape and np.array_equal(t, after[name]), f"{out.name}: {name} differs from the build's"
	print(f"{out.name}: {sum(map(len, before.values()))} triangles in {len(before)} parts, all the build's")


FILES = {"exterior": ("j35.glb", exterior), "cockpit": ("j35-cockpit.glb", repainted), "round": ("pl15e.glb", repainted), "far": ("j35-far.glb", far)}


def main():
	builds, folder = (Path(a).resolve() for a in sys.argv[1:3])
	assert builds != folder, "the packed files would replace their builds"
	folder.mkdir(parents=True, exist_ok=True)
	for name in sys.argv[3:] or FILES:
		file, work = FILES[name]
		build, out = builds / file, folder / file
		out.unlink(missing_ok=True)
		work(build, out)
		print(f"{file}: {build.stat().st_size / 1e6:.2f} -> {out.stat().st_size / 1e6:.2f} MB", flush=True)


if __name__ == "__main__":
	main()
