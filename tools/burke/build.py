# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the Arleigh Burke: her shape from facts.json (parts.py), laid on sheets
# (atlas.py), what nobody can see left out and the rest thinned (thin.py), shaded (../occlude.py, which runs
# Blender), painted (paint.py) and written as one glTF binary with its points
# file beside it.
#
# OUT.glb wears Ted Stevens' marks. Beside it, OUT-SHIP.jpg is the marks
# sheet's colour for each other ship in facts.json: nothing else differs.
#
# usage: python3 -B build.py OUT.glb OUT.json [--draft] [--cache FOLDER]
# --draft paints at half size and leaves the shading out. Working files go to
# BURKE_SCRATCH if it is set.
import copy
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
import atlas  # noqa: E402
import paint  # noqa: E402
import points  # noqa: E402
import seams  # noqa: E402
import sheets  # noqa: E402
import thin  # noqa: E402

SHIP = "stevens"   # whose marks the model itself wears
REACH, SAMPLES = 12.0, 48   # how far off a surface still shades another, metres; rays a texel
QUALITY = (93, 100, 94)   # of the JPEGs of each sheet's colour, surface and relief: the surface's blue is her metals, which JPEG keeps worst
PLAIN = {"glass": (0.12, 0.0), "lights": (0.4, 0.0), "net": (0.9, 0.0), "rail": (0.6, 0.0)}   # roughness and metalness of the plain paints


def texels(soup, scales):
	# The metres a texel covers, by triangle
	out, wears = np.ones(len(soup.node), np.float32), np.array(soup.wears)
	for name, scale in scales.items():
		mine = wears == name
		out[mine] = 1 / (scale * soup.weight[soup.island[mine]])
	return out


def brushes(soup, sizes, ship):
	# The painter for each sheet. ship: whose marks the marks sheet wears
	names, nodes = sorted(set(soup.paint)), sorted(set(soup.node))
	used = [n if n in paint.ROUGH else "grey" for n in names]
	finish, node = np.array([names.index(p) for p in soup.paint]), np.array([nodes.index(n) for n in soup.node])

	def brush(marks):
		return lambda y, x, t, where, normal, sky, texel: paint.paint(where, normal, finish[t], used, node[t], nodes, sky, texel, marks)
	return {n: lambda n=n: brush(paint.SHIPS[ship] if n == "marks" else None) for n in sizes}


def sewn(soup):
	# Every plate's edge given the corners that lie along it (../seams.py), once all is painted: no shape, shade or paint changes. How many triangles that adds
	node, before = np.array(soup.node), len(soup.node)
	soup.places, (soup.normals, soup.uv), source = seams.sealed(soup.places, np.where(np.isin(node, atlas.FIXED), "hull", node), (soup.normals, soup.uv))
	soup.node, soup.paint, soup.wears, soup.smooth = ([one[t] for t in source.tolist()] for one in (soup.node, soup.paint, soup.wears, soup.smooth))
	soup.island = soup.island[source]
	return len(soup.node) - before


def main():
	args = sys.argv[1:]
	draft = "--draft" in args
	cache = args[args.index("--cache") + 1] if "--cache" in args else None
	model, scratch, began = Path(args[0]).resolve(), os.environ.get("BURKE_SCRATCH"), time.time()
	model.unlink(missing_ok=True)
	tell = lambda what: print(f"{time.time() - began:.0f} s: {what}", flush=True)
	sizes = {n: (w // 2, h // 2) if draft else (w, h) for n, (w, h) in atlas.SIZES.items()}
	soup = atlas.gather()
	tell(f"{len(soup.node)} triangles gathered")
	whole = copy.copy(soup)   # the points file is read off the whole shape, not what is left once the faces no side sees are taken
	key = sheets.digest(*(p.read_bytes() for p in (HERE / "thin.py", HERE / "points.py", HERE.parent / "shown.py", HERE.parent / "sheets.py", HERE.parent / "occlude.py")), soup.places.tobytes(), soup.node)
	sheets.taken(soup, sheets.kept(cache, "seen", key, lambda: thin.seen(soup, scratch, tell)))
	tell(f"{len(soup.node)} kept")
	thin.thinner(soup, scratch, tell)
	scales = atlas.lay(soup, sizes, tell)
	sky = None
	if not draft:
		# a sheet at a time: Cycles holds some 190 bytes for every texel it bakes
		sky = {}
		for name in sizes:
			key, bake = sheets.occlusion(soup, {name: sizes[name]}, ~np.isin(np.array(soup.node), atlas.FIXED), REACH, SAMPLES, scratch)
			sky.update(sheets.kept(cache, f"occlusion_{name}", key, bake))
			tell(f"{name} shaded")
	plain = {n: (paint.TONE[n], *v) for n, v in PLAIN.items()}
	with tempfile.TemporaryDirectory(dir=scratch) as folder:
		made = sheets.pictures(soup, sizes, texels(soup, scales), sky, brushes(soup, sizes, SHIP), paint.TONE["grey"], folder, quality=QUALITY, fill=True)
		tell("painted")
		for ship in (s for s in paint.SHIPS if s not in (SHIP, "note")):
			(Path(folder) / ship).mkdir()
			colour, *rest = sheets.pictures(soup, {"marks": sizes["marks"]}, texels(soup, scales), sky, brushes(soup, ["marks"], ship), paint.TONE["grey"], Path(folder) / ship, quality=QUALITY, fill=True)["marks"]
			if any(a.read_bytes() != b.read_bytes() for a, b in zip(rest, made["marks"][1:])):
				raise ValueError(f"{ship}'s marks change more than the colour of their sheet")
			shutil.copyfile(colour, model.with_name(f"{model.stem}-{ship}.jpg"))
			tell(f"{ship}'s marks painted")
		tell(f"{sewn(soup)} triangles more, so that plates meet corner to corner")
		# the lids' patterns are painted where one stands, and kept at the ship's middle, under her plating, until the engine draws them
		nodes = np.array(soup.node)
		for name in atlas.PATTERNS.values():
			soup.places[nodes == name] -= soup.nodes[name][1]
			soup.nodes[name] = (None, (0.0, 0.0, 0.0))
		sheets.write(soup, made, model, "burke", plain, "apps/air/tools/burke/build.py")
	if hasattr(points, "points"):
		points.write(points.points(whole, scratch), Path(args[1]).resolve())
	tell("written")


if __name__ == "__main__":
	main()
