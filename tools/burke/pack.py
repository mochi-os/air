# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build of the Arleigh Burke for the game as HMS Defender's tool packs her (../type45/pack.py), and each other ship's marks that the
# build wrote beside it (OUT-SHIP.jpg) in the same KTX2: beside GAME.glb as burke-new.glb, burke-SHIP-new.ktx2.
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]
import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import points  # noqa: E402
import texswap  # noqa: E402

spec = importlib.util.spec_from_file_location("type45_pack", HERE.parent / "type45" / "pack.py")
type45 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(type45)

# Kept whole though they are no joints: the closed lids, and those the engine copies over a cell that fires
type45.KEEP = ("lids", "cell_lid_cell", "cell_lid_vent")
# The sheets whose colour carries figures and lines
type45.LETTERED = ("marks", "hull", "deck", "house")


def marks(source, game):
	with tempfile.TemporaryDirectory(prefix="marks") as work:
		shutil.copy(texswap.GLTFPACK, f"{work}/gltfpack")
		for sheet in sorted(source.parent.glob(f"{source.stem}-*.jpg")):
			ship = sheet.stem[len(source.stem) + 1:]
			data = sheet.read_bytes()
			packed = texswap.encode_ktx2(data, "image/jpeg", ship, "uastc", "color", work, type45.QUALITY)
			game.with_name(game.stem.replace("burke", f"burke-{ship}", 1) + ".ktx2").write_bytes(packed)
			print(f"marks {ship}: {len(data)} -> {len(packed)} bytes ({texswap.transfer(packed)})")


if __name__ == "__main__":
	points.carried(Path(sys.argv[2]), HERE.parent.parent / "web" / "src" / "assets")
	if "--work" not in sys.argv:
		sys.argv += ["--work", str(type45.ford.WORK / "burke")]
	failed = type45.main()
	if not failed:
		marks(Path(sys.argv[1]).resolve(), Path(sys.argv[3]).resolve())
	sys.exit(failed)
