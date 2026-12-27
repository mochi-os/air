# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Fujian's distant model, drawn in place of all but her flight deck once she is small on screen, by the Ford's tool (../ford/far.py): every other part
# at rest carried into one mesh, each corner coloured by the mean paint of the faces it is on, each paint simplified by itself and all of them laid in the
# order the game draws the full model's (at her ranges the depth buffer cannot tell her parts apart, and the last drawn shows), and its extent held to the
# build's within a pixel at the nearest it is drawn. Her deck is a second part, drawn only while her full model is not there yet.
#
# usage: python3 -I far.py OUT.glb OUT.json FAR.glb [--game GAME.glb] [--ratio R] [--stray S] [--work DIR]
# (GAME her packed model, pack.py's, whose paints' order is taken: the one the game has unless named, so pack her first)
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def module(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	made = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(made)
	return made


mine = module("fujian_pack", HERE / "pack.py")
sys.path.insert(0, str(HERE.parent / "ford"))   # far.py's own imports
ford = module("ford_far", HERE.parent / "ford" / "far.py")
pack = ford.pack
ford.APART = True   # her occlusion beside the colours, in their fourth value: the engine takes it off the sky's light alone

# The least share of the triangles kept, and how far a surface may move, as a share of her length: gltfpack stops at 0.01 unless told, 3 m on her
RATIO, STRAY = 0.25, 0.001
SHIPPED = mine.SHIPPED   # holds the size on screen she swaps at; until that is measured, the Ford's


def pixel(length):
	# Metres a pixel spans at the nearest the game draws the distant model
	stages = mine.measured(SHIPPED)
	print(f"the size she swaps at: {stages['far'] if stages else ford.LIMIT}, {'measured' if stages else 'as the Ford does, not measured yet'}")
	return length / ((stages["far"] if stages else ford.LIMIT) * ford.MARGIN)


def installed():
	# The packed model the game has, with -new to its name until she is released
	file = SHIPPED.with_suffix(".glb")
	return file if file.exists() else file.with_name(f"{file.stem}-new.glb")


def main():
	args = sys.argv[1:]
	game = Path(args[args.index("--game") + 1]).resolve() if "--game" in args else installed()
	stray = float(args[args.index("--stray") + 1]) if "--stray" in args else STRAY
	ratio = float(args[args.index("--ratio") + 1]) if "--ratio" in args else RATIO
	work = Path(args[args.index("--work") + 1] if "--work" in args else pack.WORK / "fujian").resolve()
	source, ship, out = [Path(a).resolve() for a in args[:3]]
	points = json.loads(ship.read_text())
	along = [x for x, _ in points["deck"]["outline"]]
	spans = pixel(max(along) - min(along))
	work.mkdir(parents=True, exist_ok=True)
	(work / "decked.glb").write_bytes(mine.decked(source.read_bytes()))
	parts, deck = (ford.gather(work / "decked.glb", points, whole=True, deck=d) for d in (False, True))
	names = [m["name"] for m in pack.read((work / "decked.glb").read_bytes())[0]["materials"]]
	(work / "far.glb").write_bytes(ford.ordered(parts, deck, names, ford.drawn(pack.read(game.read_bytes())[0]), work, ratio, stray))
	made = pack.plain(work / "far.glb")
	problems = ford.check(parts, made, spans, deck)
	for p in problems:
		print("FAIL", p)
	gltf, _ = pack.read(made)
	triangles = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
	print(f"far: {len(parts['triangles']) + len(deck['triangles'])} triangles -> {triangles}, {(work / 'far.glb').stat().st_size / 1e6:.2f} MB, a pixel {spans:.1f} m, {len(problems)} findings")
	if problems:
		return 1
	out.write_bytes((work / "far.glb").read_bytes())
	return 0


if __name__ == "__main__":
	sys.exit(main())
