# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build of the Type 055 for the game, by the Ford's tool (../ford/pack.py):
# the parts that never move drawn as one, a call a paint; the images in KTX2; the
# geometry meshopt-compressed; then decoded by the game's own decoder and compared
# with the build triangle by triangle. The marks of each other ship that wears her,
# which the build wrote beside it (OUT-SHIP.jpg), go in the same KTX2 beside GAME.glb,
# as GAME-SHIP.ktx2 (type055-new.glb: type055-SHIP-new.ktx2).
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]
#        python3 -I pack.py --marks OUT.glb GAME.glb   (those pictures alone)
# (DIR as the Ford's: inside the project, outside tools/)
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import points  # noqa: E402
import texswap  # noqa: E402

spec = importlib.util.spec_from_file_location("ford_pack", HERE.parent / "ford" / "pack.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)

# Kept whole though they are no joints: the closed lids and the one the engine
# copies over a cell that fires
KEEP = ("lids", "cell_lid_strike")


def marks(source, game):
	written = 0
	with tempfile.TemporaryDirectory(prefix="marks") as work:
		shutil.copy(texswap.GLTFPACK, f"{work}/gltfpack")
		for sheet in sorted(source.parent.glob(f"{source.stem}-*.jpg")):
			ship = sheet.stem[len(source.stem) + 1:]
			data = sheet.read_bytes()
			packed = texswap.encode_ktx2(data, "image/jpeg", ship, "uastc", "color", work)
			stem = game.stem.removesuffix("-new")
			game.with_name(f"{stem}-{ship}{game.stem[len(stem):]}.ktx2").write_bytes(packed)
			print(f"marks {ship}: {len(data)} -> {len(packed)} bytes ({texswap.transfer(packed)})")
			written += 1
	return written


def main():
	args = sys.argv[1:]
	if args[0] == "--marks":
		return 0 if marks(*[Path(a).resolve() for a in args[1:3]]) else 1
	work = Path(args[args.index("--work") + 1] if "--work" in args else ford.WORK / "type055").resolve()
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	work.mkdir(parents=True, exist_ok=True)
	joints = set(json.loads(ship.read_text())["joints"])
	build = source.read_bytes()
	(work / "merged.glb").write_bytes(ford.merge(build, joints, KEEP))
	# UASTC for every image: ETC1S smears figures, moves a surface map's channels
	# together, and turned the house's grey greener than the hull's beside it
	subprocess.run([sys.executable, "-I", str(HERE.parent / "texswap.py"), str(work / "merged.glb"), str(work / "ktx.glb"), "uastc"], check=True)
	ford.sandboxed([str(ford.GLTFPACK), "-i", str(work / "ktx.glb"), "-o", str(work / "packed.glb"), "-cc", "-noq", "-kn", "-km", "-ke"])
	game = ford.names((work / "packed.glb").read_bytes())
	partial = out.with_suffix(".partial")
	partial.write_bytes(game)
	problems = ford.compare(build, ford.plain(partial), joints, KEEP)
	for p in problems:
		print("FAIL", p)
	print(f"pack: {len(build) / 1e6:.2f} -> {len(game) / 1e6:.2f} MB, draws {ford.draws(build)} -> {ford.draws(game)}, {len(problems)} findings")
	if problems:
		partial.unlink()
		return 1
	partial.replace(out)
	marks(source, out)
	kept = points.carried(ship, HERE.parent.parent / "web" / "src" / "assets")
	print(f"the last build's stage size kept, {kept}: measure it again with claude/scripts/air/stagemeasure.py ship=zhuhai" if kept else "no stage size measured yet")
	return 0


if __name__ == "__main__":
	sys.exit(main())
