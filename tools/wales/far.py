# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Prince of Wales's distant model, drawn in place of all but her flight deck once she is small on screen, by the Ford's tool (../ford/far.py): each paint
# simplified by itself, then all laid in one call in the order the game draws the full model's paints, since at that range the depth buffer cannot tell her
# parts apart and the last drawn shows. Each corner takes the mean paint of the triangles it joins (`whole`), not the paint at the corner: a lift is a few large
# triangles whose corners all lie in its yellow border, and by its corners it came out yellow all over. Her deck is a second part, drawn only until her full model is there.
# Her occlusion goes beside the colours, in their fourth value (`APART`, ../ford/far.py): the engine takes it off the sky's light alone.
#
# usage: python3 -I far.py OUT.glb OUT.json FAR.glb [--game PACKED.glb] [--ratio R] [--work DIR]
# (PACKED the same build as pack.py made it for the game, which gives the order of the paints; by default the one in the game)
import functools
import importlib.util
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fujian_far", HERE.parent / "fujian" / "far.py")
fujian = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fujian)

fujian.SHIPPED = fujian.SHIPPED.with_name("wales.json")   # the size on screen she swaps at

WIDE = 2048   # texels: a sheet wider than this is read at half its size, over which the colours are averaged anyway; whole, her five took over 6 GB
STEPS = 8   # each side of a triangle in this many parts, its paint read in the middle of every piece: at the Ford's 6 a border's share came out half as much again
Plain = fujian.ford.Paint


def halved(picture, wide=WIDE):
	# A sheet at half its size as PNG, each texel the mean light of four; one small enough, or with holes in it, as it is
	image = Image.open(io.BytesIO(picture))
	if image.width <= wide or image.mode != "RGB":
		return picture
	light = fujian.ford.linear(np.arange(256) / 255).astype(np.float32)[np.asarray(image)[: image.height // 2 * 2, : image.width // 2 * 2]]
	light = (light[::2, ::2] + light[1::2, ::2] + light[::2, 1::2] + light[1::2, 1::2]) / 4
	light = np.where(light <= 0.0031308, light * 12.92, 1.055 * np.maximum(light, 1e-9) ** (1 / 2.4) - 0.055)
	held = io.BytesIO()
	Image.fromarray((light * 255 + 0.5).astype(np.uint8)).save(held, "PNG", compress_level=1)
	return held.getvalue()


class Paint(Plain):
	def __init__(self, material, image, shade=None):
		super().__init__(material, image and halved(image), shade)


ford = fujian.ford
ford.Paint, ford.spread, ford.APART = Paint, functools.partial(ford.spread, steps=STEPS), True
RATIO = 0.25   # the least share of a paint's triangles kept, where ford.STRAY does not stop it first


def given(name, default):
	return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
	source, ship, out = [Path(a).resolve() for a in sys.argv[1:4]]
	work = Path(given("--work", fujian.pack.WORK / "wales")).resolve()
	work.mkdir(parents=True, exist_ok=True)
	points = json.loads(ship.read_text())
	along = [x for x, _ in points["deck"]["outline"]]
	spans = fujian.pixel(max(along) - min(along))
	(work / "decked.glb").write_bytes(fujian.mine.decked(source.read_bytes()))
	parts, deck = (ford.gather(work / "decked.glb", points, whole=True, deck=d) for d in (False, True))
	names = [m["name"] for m in fujian.pack.read((work / "decked.glb").read_bytes())[0]["materials"]]
	order = ford.drawn(fujian.pack.read(Path(given("--game", fujian.SHIPPED.with_name("wales-new.glb"))).read_bytes())[0])
	made = ford.ordered(parts, deck, names, order, work, float(given("--ratio", RATIO)))
	plain = fujian.pack.plain(work / "far.glb")
	problems = ford.check(parts, plain, spans, deck)
	for p in problems:
		print("FAIL", p)
	gltf, _ = fujian.pack.read(plain)
	triangles = sum(gltf["accessors"][p["indices"]]["count"] // 3 for m in gltf["meshes"] for p in m["primitives"])
	print(f"paints in the order drawn: {' '.join(order)}")
	print(f"far: {len(parts['triangles']) + len(deck['triangles'])} triangles -> {triangles}, {len(made) / 1e6:.2f} MB, a pixel {spans:.1f} m, {len(problems)} findings")
	if not problems:
		out.write_bytes(made)
	return bool(problems)


if __name__ == "__main__":
	sys.exit(main())
