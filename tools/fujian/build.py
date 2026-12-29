# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Fujian: her shape from facts.json (shape.py, arms.py), what nobody can see left out (thin.py), laid on sheets (atlas.py),
# shaded (../occlude.py, which runs Blender), painted (paint.py) and written as one glTF binary with its points file beside it, her plates' edges given the
# corners that lie along them (../ford/sew.py).
#
# usage: python3 -B build.py OUT.glb OUT.json [--draft] [--cache FOLDER]
# --draft paints at half size and leaves the shading out. Working files go to FUJIAN_SCRATCH if it is set.
import copy
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
import atlas  # noqa: E402
import paint  # noqa: E402
import points  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402
import thin  # noqa: E402

own, sys.path[:] = list(sys.path), [*sys.path, str(HERE.parent / "ford")]   # the Ford has files of the same names as hers, so her folder is looked in for this one alone
import sew  # noqa: E402

sys.path[:] = own

REACH, SAMPLES = 12.0, 48   # how far off a surface still shades another, metres; rays a texel
QUALITY = (93, 100, 94)   # of the JPEGs of each sheet's colour, surface and relief: the surface's blue is her metals, which JPEG keeps worst
PLAIN = {"glass": (0.12, 0.0), "lights": (0.4, 0.0), "net": (0.9, 0.0), "rail": (0.6, 0.0)}   # roughness and metalness of the plain paints


def texels(soup, scales):
	# The metres a texel covers, by triangle
	out = np.ones(len(soup.node), np.float32)
	wears = np.array(soup.wears)
	for name, scale in scales.items():
		mine = wears == name
		out[mine] = 1 / scale[0] if name == "deck" else 1 / (scale * soup.weight[soup.island[mine]])
	return out


def open_tubes(soup):
	# The ship as she is shaded: her launchers' tubes, all as they stand to each other, far off from her, where no cover shuts them. A tube shades itself, and
	# is seen only once its cover has gone; what is round its mouth is shaded with the cover on
	out = copy.copy(soup)
	out.places = soup.places.copy()
	out.places[np.array(soup.paint) == "bore"] += (0.0, 1000.0, 0.0)
	return out


def brushes(layout, soup, sizes, cache):
	names, nodes = sorted(set(soup.paint)), sorted(set(soup.node))
	used = ["grey" if n in PLAIN else n for n in names]   # the plain ones lie on no sheet
	finish, node = np.array([names.index(p) for p in soup.paint]), np.array([nodes.index(n) for n in soup.node])

	def common(y, x, t, where, normal, sky, texel):
		return paint.paint(layout, where, normal, finish[t], used, node[t], nodes, sky, texel)

	def deck():
		key = sheets.digest((HERE / "paint.py").read_bytes(), (HERE.parent / "brush.py").read_bytes(), layout["paint"], layout["markings"], layout["stripes"], layout["landing"], layout["catapults"], layout["elevators"], sizes["deck"])
		drawn = sheets.kept(cache, "deck", key, lambda: (paint.deck(layout, atlas.DECK, sizes["deck"]).colour * 65535 + 0.5).astype(np.uint16))
		plates = np.array([n == "deflector" for n in names])

		def brush(y, x, t, where, normal, sky, texel):
			colour, rough, metal, relief = common(y, x, t, where, normal, sky, texel)
			lines = ~plates[finish[t]]
			colour[lines] = drawn[y[lines], x[lines]] / 65535
			return colour, rough, metal, relief
		return brush
	return {n: deck if n == "deck" else lambda: common for n in sizes}


def main():
	args = sys.argv[1:]
	draft = "--draft" in args
	cache = args[args.index("--cache") + 1] if "--cache" in args else None
	model, scratch, began = Path(args[0]).resolve(), os.environ.get("FUJIAN_SCRATCH"), time.time()
	model.unlink(missing_ok=True)
	tell = lambda what: print(f"{time.time() - began:.0f} s: {what}", flush=True)
	sizes = {n: (w // 2, h // 2) if draft else (w, h) for n, (w, h) in atlas.SIZES.items()}
	layout = shape.load()
	soup = atlas.gather(layout)
	tell(f"{len(soup.node)} triangles gathered")
	unfinished = sorted(set(soup.paint) - set(paint.ROUGH) - set(PLAIN))
	if unfinished:
		raise SystemExit(f"no finish in paint.py for {unfinished}")
	whole = copy.copy(soup)   # the ship file is read off the whole shape, not what is left once the faces no side sees are taken
	key = sheets.digest(*(p.read_bytes() for p in (HERE / "thin.py", HERE / "points.py", HERE.parent / "shown.py", HERE.parent / "sheets.py", HERE.parent / "occlude.py", HERE.parent / "fewer.py", HERE.parent / "type45" / "lost.py")), soup.places.tobytes(), soup.node, soup.wears)
	sheets.taken(soup, sheets.kept(cache, "seen", key, lambda: thin.seen(soup, layout, scratch, tell)))
	tell(f"{len(soup.node)} triangles can be seen")
	scales = atlas.lay(soup, sizes, tell, layout["paint"]["draught"])
	for name, size in sizes.items():
		twice = sheets.raster(soup, name, size)[2]
		if twice > 8:   # a texel or two where faces meet
			raise SystemExit(f"{name}: {twice} texels are claimed by two faces each, which would show each other's paint")
	tell("no two faces on one place of a sheet")
	sky = None
	if not draft:
		fixed = np.isin(np.array(soup.node), ("hull", "island"))
		key, bake = sheets.occlusion(open_tubes(soup), sizes, ~fixed, REACH, SAMPLES, scratch)
		sky = sheets.kept(cache, "occlusion", key, bake)
		tell("shaded")
	tone = paint.colours(layout)
	plain = {n: (tone[n], *v) for n, v in PLAIN.items()}
	with tempfile.TemporaryDirectory(dir=scratch) as folder:
		made = sheets.pictures(soup, sizes, texels(soup, scales), sky, brushes(layout, soup, sizes, cache), tone["grey"], folder, quality=QUALITY, fill=True)
		tell("painted")
		sheets.write(soup, made, model, "fujian", plain, "apps/air/tools/fujian/build.py")
	ship = points.points(layout, whole, scratch)
	points.write(ship, Path(args[1]).resolve())
	data, more = sew.sewn(model.read_bytes(), ship["joints"])
	model.write_bytes(data)
	tell(f"{more} triangles more, so that plates meet corner to corner")
	tell("written")


if __name__ == "__main__":
	main()
