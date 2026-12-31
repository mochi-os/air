# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the F-22A for the game, with the F/A-18C's encoders and comparison (../fa18c/pack.py): the pictures in
KTX2, which stay compressed on the graphics card, and the geometry meshopt-compressed, unquantised. The surface maps
(occlusion, roughness, metalness) go in at half their size, and every picture at the encoder's lowest number: from a few
metres in the viewer neither shows. blend.py has merged what never moves already, and draws every paint on its front
alone, so no part is moved here. The packed file is then decoded as the game decodes it and held to the build, triangle
by triangle, at rest and flexed; any difference is printed and fails the run. Keep the build: the checks and the distant
stages read it. The detailed cockpit, one skinned mesh read from a foot away, has its pictures alone packed, whole and
closer: ../texswap.py OUT.glb GAME.glb uastc "" 3.

usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [QUALITY]     (1 to 10, how closely the pictures are kept: 1)"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

TOOLS = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("hornet_pack", TOOLS / "fa18c" / "pack.py")
hornet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hornet)
sys.path.insert(0, str(TOOLS))
import texswap  # noqa: E402

ford = hornet.ford
KEEP = ("cockpit", "pilot")     # no joints, but nodes of their own: first person hides them


def halved(source):
	# the build with its surface maps at half their size
	Image.MAX_IMAGE_PIXELS = None     # our own bakes, 8192 square at most
	g, data = ford.read(source)
	new, out = {}, b""
	for image in g["images"]:
		if image["name"].endswith("_surface"):
			view = g["bufferViews"][image["bufferView"]]
			at = view.get("byteOffset", 0)
			file = io.BytesIO()
			Image.open(io.BytesIO(data[at:at + view["byteLength"]])).reduce(2).save(file, "JPEG", quality=95, subsampling=0)
			new[image["bufferView"]] = file.getvalue()
	assert new, "no surface map to halve"
	for k, view in enumerate(g["bufferViews"]):
		at = view.get("byteOffset", 0)
		part = new.get(k, data[at:at + view["byteLength"]])
		out += b"\0" * (-len(out) % 4)
		view["byteOffset"], view["byteLength"] = len(out), len(part)
		out += part
	g["buffers"] = [{"byteLength": len(out)}]
	return ford.write(g, out)


def packed(source, out, quality):
	# every picture carries lettering or a number a channel, so all are UASTC
	with tempfile.TemporaryDirectory(prefix="f22pack") as folder:
		work = Path(folder)
		(work / "build.glb").write_bytes(halved(source))
		texswap.swap(str(work / "build.glb"), str(work / "ktx.glb"), "uastc", set(), quality)
		left = [image.get("name") for image in ford.read((work / "ktx.glb").read_bytes())[0].get("images", []) if image["mimeType"] != "image/ktx2"]
		assert not left, f"pictures left as they were: {left}"
		shutil.copy(ford.GLTFPACK, work / "gltfpack")
		subprocess.run(texswap.boxed([str(work / "gltfpack"), "-i", str(work / "ktx.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-kn", "-km", "-ke"]),
			check=True, cwd=work, env=dict(os.environ, BWRAP_PROJECT=folder))
		out.write_bytes(ford.names((work / "packed.glb").read_bytes()))
	hornet.turned(source, out)


def main():
	build, points, out = [Path(a).resolve() for a in sys.argv[1:4]]
	joints = set(json.loads(points.read_text())["joints"])
	source = build.read_bytes()
	hornet.KEEP, hornet.NAMED = KEEP, re.compile(".*")     # a paint is itself, by its name
	packed(source, out, int(sys.argv[4]) if len(sys.argv) > 4 else 1)
	problems = hornet.compare(source, ford.plain(out), joints, {})
	for p in problems:
		print("FAIL", p)
	game = out.read_bytes()
	print(f"pack: {len(source) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(source)} -> {ford.draws(game)}, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
