# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the Su-57 for the game, with the F/A-18C's encoders and comparison (../fa18c/pack.py): the pictures in
KTX2, which stay compressed on the graphics card (as they were, one jet took 450 MB of it), and the geometry
meshopt-compressed, unquantised. No part is moved or merged. The packed file is then decoded as the game decodes it and
held to the build, triangle by triangle, at rest and flexed; any difference is printed and fails the run. Keep the build:
the checks and the distant stages read it. The detailed cockpit and the missiles have their pictures alone packed:
../texswap.py OUT.glb GAME.glb uastc "" 3.

usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [QUALITY]     (1 to 10, how closely the pictures are kept: 3)"""
import importlib.util
import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location("hornet_pack", TOOLS / "fa18c" / "pack.py")
hornet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hornet)
import texswap  # noqa: E402

ford = hornet.ford


def paint(gltf, backs, node, m):
	# How a part's paint is drawn: as the build has it, where the F/A-18C's draws all it sees through on both sides
	material = gltf["materials"][m]
	both = bool(material.get("doubleSided"))
	return hornet.look(gltf, material), both, json.dumps(material.get("extras", {}).get("lining")) if both else None


def main():
	build, points, out = [Path(a).resolve() for a in sys.argv[1:4]]
	joints = set(json.loads(points.read_text())["joints"])
	source = build.read_bytes()
	gltf = ford.read(source)[0]
	fixed = [n["name"] for n in gltf["nodes"] if "mesh" in n and n["name"] not in joints]     # the body, and what the game shows and hides by name
	assert {"body", "cockpit", "cockpit_canopy", "pilot"} <= set(fixed), f"the build's fixed parts are {fixed}"
	hornet.KEEP, hornet.NAMED, hornet.paint = tuple(fixed), re.compile(".*"), paint     # a paint is itself, by its name
	hornet.IMAGES = {image["name"]: "uastc" for image in gltf["images"]}     # every sheet carries lettering, fine lines or a number a channel
	texswap.MIN = 0     # the burner's strip too
	hornet.packed(source, out, int(sys.argv[4]) if len(sys.argv) > 4 else 3)
	problems = hornet.compare(source, ford.plain(out), joints, {})
	for p in problems:
		print("FAIL", p)
	game = out.read_bytes()
	print(f"pack: {len(source) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(source)} -> {ford.draws(game)}, {len(problems)} findings")
	sys.exit(1 if problems else 0)


if __name__ == "__main__":
	main()
