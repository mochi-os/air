# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Packs a build of the Typhoon for the game with the F-35's pack (../f35/pack.py), which says how: what never moves drawn as one
mesh a paint, what moves as another whose bones are its joints, the legs and their bays as a third, the pictures in KTX2 and the
geometry meshopt-compressed; then decoded as the game decodes it and held to the build, triangle by triangle, at rest, moved and
flexed. Any difference is printed and fails the run. Keep the build: the checks read it. The detailed cockpit, already one skinned
mesh a sheet, and the missiles have their pictures alone packed: ../texswap.py OUT.glb GAME.glb uastc "" 3.

usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--plain]     (GAME.json is written beside it; --plain leaves the pictures and the geometry as they are)"""
import collections
import importlib.util
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location("lightning_pack", TOOLS / "f35" / "pack.py")
lightning = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lightning)
lightning.IMAGES = collections.defaultdict(lambda: "uastc")     # every sheet carries lettering, fine lines or a number a channel

if __name__ == "__main__":
	lightning.main()
