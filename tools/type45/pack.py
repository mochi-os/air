# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Packs a build of HMS Defender for the game, by the Ford's tool (../ford/pack.py):
# the parts that never move drawn as one, a call a paint; the images in KTX2; the
# geometry meshopt-compressed; then decoded by the game's own decoder and compared
# with the build triangle by triangle.
#
# usage: python3 -I pack.py OUT.glb OUT.json GAME.glb [--work DIR]
# (DIR as the Ford's: inside the project, outside tools/)
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ford_pack", HERE.parent / "ford" / "pack.py")
ford = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ford)

# Kept whole though they are no joints: the closed lids and caps, and those the
# engine copies over a cell that fires
KEEP = ("lids", "caps", "cell_lid_sylver", "vent_leaf_sylver", "cell_lid_ceptor")
# How closely the images are kept (texswap.py). At 3, 1.5 MB smaller, the shade along one deck edge came out in ticks, one every four texels
QUALITY = 6


def main():
	args = sys.argv[1:]
	work = Path(args[args.index("--work") + 1] if "--work" in args else ford.WORK / "type45").resolve()
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	work.mkdir(parents=True, exist_ok=True)
	joints = set(json.loads(ship.read_text())["joints"])
	build = source.read_bytes()
	(work / "merged.glb").write_bytes(ford.merge(build, joints, KEEP))
	# every image UASTC: ETC1S's blocks smear figures and lines, move a surface map's three channels together, and on flat paint came out as
	# squares up to 10 of 255 yellower or bluer than the build's
	subprocess.run([sys.executable, "-I", str(HERE.parent / "texswap.py"), str(work / "merged.glb"), str(work / "ktx.glb"), "uastc", "", str(QUALITY)], check=True)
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
	return 0


if __name__ == "__main__":
	sys.exit(main())
