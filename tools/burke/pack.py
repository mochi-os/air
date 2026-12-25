# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build of the Arleigh Burke for the game as HMS Defender's tool packs her (../type45/pack.py).
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("type45_pack", HERE.parent / "type45" / "pack.py")
type45 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(type45)

# Kept whole though they are no joints: the closed lids, and those the engine copies over a cell that fires
type45.KEEP = ("lids", "cell_lid_cell", "cell_lid_vent")
# The sheets whose colour carries figures and lines
type45.LETTERED = ("marks", "hull", "deck", "house")

if __name__ == "__main__":
	if "--work" not in sys.argv:
		sys.argv += ["--work", str(type45.ford.WORK / "burke")]
	sys.exit(type45.main())
