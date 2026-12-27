# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build of HMS Prince of Wales for the game as the Fujian's tool packs hers (../fujian/pack.py): her fixed flight deck on a node of its own,
# which the engine keeps drawing at every range, everything else that never moves drawn as one.
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]
# (DIR as the Ford's: inside the project, outside tools/)
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fujian_pack", HERE.parent / "fujian" / "pack.py")
fujian = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fujian)

# The sheets whose colour carries figures and lines: her number, name and badge are on the islands. Her side plates' too: flat paint over tens of
# metres, on which ETC1S's coarser colours showed as faint yellow squares 0.3 m across
fujian.LETTERED = ("deck", "hull", "island", "sides")
# Kept closely enough that nothing shows beside the build, enlarged, at 20 to 30% less than the encoder's own setting
fujian.QUALITY = 3

if __name__ == "__main__":
	if "--work" not in sys.argv:
		sys.argv += ["--work", str(fujian.ford.WORK / "wales")]
	failed = fujian.main()
	if not failed:   # the sizes measured on her last build, which a new build's file lacks
		fujian.carried(Path(sys.argv[2]), fujian.SHIPPED.with_name("wales.json"))
	sys.exit(failed)
