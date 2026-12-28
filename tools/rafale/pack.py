# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the Rafale or of one of its stores for the game, with the J-20's packer (../j20/pack.py): the
pictures in KTX2, which stay compressed on the graphics card, and the geometry meshopt-compressed. No parts are merged,
so each is held to the build under its own name, at rest and flexed. Keep the build: the checks and the distant stages
read it. The detailed cockpit has its pictures alone packed: ../texswap.py OUT.glb GAME.glb uastc "" 3.

usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [QUALITY]"""
import importlib.util
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("j20_pack", TOOLS / "j20" / "pack.py")
j20 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(j20)


def main():
	gltf = j20.ford.read(Path(sys.argv[1]).read_bytes())[0]
	j20.KEEP = tuple(n["name"] for n in gltf["nodes"] if "mesh" in n)
	j20.main()


if __name__ == "__main__":
	main()
