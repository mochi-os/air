# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Fujian's triangles, gathered from her shape, and the sheets they are painted on (../sheets.py). The flight deck and what lies flush in it
# share one sheet seen straight from above, so that its lines run on across every joint; the rest is cut into islands and packed.
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
import arms  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402

SIZES = {"hull": (4096, 4096), "sides": (4096, 4096), "island": (4096, 4096), "fittings": (4096, 4096), "gear": (4096, 4096), "deck": (8192, 2048)}
DECK = ((-161.8, 162.0), (-42.0, 42.0))   # what the deck's sheet covers, along the ship and across her, metres
PLAIN = ("glass", "lights", "net", "rail")   # paints drawn in one plain colour, a material each
CUTS = (-120.0, -80.0, -40.0, 0.0, 40.0, 80.0, 120.0)   # the long parts' islands end here, and at the water
WATER = -0.4   # below this the hull is drawn coarser, but for her bow ahead of BULB and the plates that carry her draught figures
BULB = 138.0
SHARES = {"deep": 0.3, "dark": 0.5, "figures": 2.5}   # how finely those are drawn against the rest of their sheet: the figures those at the bow, the only ones seen near
# Paints near enough in tone to lie side by side on a sheet; one family's islands are packed clear of the next's. Drawn small, a sheet's texels are
# means of those round them: a grey island beside a red one drew a pale line down every join of the red
FAMILIES = (("black", "bore", "rubber", "dark", "strut", "slat"), ("red",), ("blue", "orange", "yellow", "pipe"), ("steel", "bronze"), ("deck", "canvas", "deflector", "plate", "pot", "shade", "louvre"), ("grey", "radar", "pale"), ("track", "raft", "white"))
FLUSH = ("deck", "deflector")   # what is painted with the deck where it lies level with it


def nodes(layout):
	# every node's parent and hinge; the fixed ones stand at the origin
	out = {"hull": (None, (0, 0, 0)), "island": (None, (0, 0, 0))}
	for joint in layout["joints"]:
		out[joint["node"]] = (joint.get("parent"), tuple(joint["pivot"]))
	for mount in arms.mounts(layout):
		for part, hinge in mount["hinges"].items():
			name = part.split("_", 1)[-1]
			out[f"{mount['name']}_{name}"] = (None if name == "train" else f"{mount['name']}_train", tuple(float(v) for v in hinge))
		if mount["covers"]:
			out[mount["covers"]] = (f"{mount['name']}_elevation", tuple(float(v) for v in mount["hinges"]["elevation"]))
	return out


def sheet_of(mesh, large, paint, level):
	if paint in PLAIN:
		return paint
	if level and paint in FLUSH:
		return "deck"
	if mesh.node == "island":
		return "island"
	if mesh.name.startswith(("cannon_", "launcher_", "decoy_")) or mesh.node != "hull" and not mesh.node.startswith(("propeller_", "rudder_")):
		return "gear"
	if mesh.name == "hull":
		return "hull"
	return "sides" if mesh.name in large else "fittings"


def gather(layout):
	soup, places = sheets.Soup(), []
	soup.nodes = nodes(layout)
	soup.source = []
	height = layout["deck"]["height"]
	large = {e["name"] for e in layout["solids"]} | {"flight_deck"} | {c["name"] for c in layout["cuts"]} | {e["name"] for e in layout["groups"]["starboard"]["solids"] if e["name"].startswith(("girder", "edge"))}
	for mesh in shape.parts(layout):
		points = np.array(mesh.points, float)
		for face, paint, bend in zip(mesh.faces, mesh.paints, mesh.bend if isinstance(mesh.bend, list) else [mesh.bend] * len(mesh.faces)):
			corners = points[face]
			for t in shape.triangles([tuple(c) for c in corners]):
				piece = corners[list(t)]
				way = np.cross(piece[1] - piece[0], piece[2] - piece[0])
				size = np.linalg.norm(way)
				if size < 2e-9:
					continue
				level = way[1] > 0.99 * size and abs(piece[:, 1] - height).max() < 0.03
				wears = sheet_of(mesh, large, paint, level)
				pieces = [piece]
				if wears in ("hull", "sides"):
					for axis, stations in ((0, CUTS), (1, (WATER,) if wears == "hull" else ())):
						for station in stations:
							pieces = [q for p in pieces for q in sheets.cut(p, axis, station)]
				for q in pieces:
					places.append(q)
					soup.node.append(mesh.node)
					soup.paint.append(paint)
					soup.smooth.append(math.cos(math.radians(bend)) if bend else 2.0)
					soup.wears.append(wears)
					soup.source.append(mesh.name)
	soup.places = np.array(places)
	soup.normals = sheets.normals(soup)
	return soup


def lay(soup, sizes=SIZES, tell=print, draught=None):
	# The corners' places on the sheets, into soup.uv, and texels a metre by sheet: one number, or along and down the deck's. draught is
	# layout.paint's, for the stations of her figures
	wears, low = np.array(soup.wears), soup.places[:, :, 1].max(1) < WATER + 1e-3
	piece = np.zeros(len(wears), int)
	for station in CUTS:
		piece += soup.places[:, :, 0].mean(1) > station
	piece[~np.isin(wears, ("hull", "sides"))] = 0
	x, hull = soup.places[:, :, 0], wears == "hull"
	bears = lambda name: hull & (x.min(1) < draught[name][0] + 0.25) & (x.max(1) > draught[name][0] - 0.25) & (soup.places[:, :, 1].min(1) < 5)
	fine = bears("bow") if draught else np.zeros(len(wears), bool)
	low &= ~(hull & (x.mean(1) > BULB)) & ~fine
	if draught:
		low &= ~(bears("middle") | bears("stern"))
	packed = [n for n in sizes if n != "deck"]
	index, count = sheets.islands(soup, packed, piece * 4 + 2 * fine + low)
	corners, boxes = sheets.spread(soup, index, count)
	first = np.zeros(count, int)
	first[index[index >= 0]] = np.flatnonzero(index >= 0)
	weight = np.where(fine[first], SHARES["figures"], np.where(low[first] & hull[first], SHARES["deep"], np.where(np.isin(np.array(soup.paint)[first], ("black", "bore", "dark")), SHARES["dark"], 1.0)))
	family = {paint: k for k, paints in enumerate(FAMILIES) for paint in paints}
	group = np.array([family.get(soup.paint[t], -1) for t in first])
	if (group < 0).any():
		raise ValueError(f"no family in atlas.py for {sorted({soup.paint[t] for t in first[group < 0]})}")
	soup.uv, scales = np.zeros((len(index), 3, 2)), {}
	for name in packed:
		mine, faces = np.flatnonzero(wears[first] == name), np.flatnonzero(wears == name)
		if len(mine):
			soup.uv[faces], scales[name], used = sheets.laid(corners, boxes, index, mine, faces, weight, sizes[name][0], group)
			tell(f"{name}: {len(faces)} triangles, {len(mine)} islands, {1000 / scales[name]:.1f} mm a texel at {sizes[name][0]}, {used:.0%} of the sheet")
	(x0, x1), (z0, z1) = DECK
	faces = np.flatnonzero(wears == "deck")
	soup.uv[faces] = np.stack([(soup.places[faces][..., 0] - x0) / (x1 - x0), (soup.places[faces][..., 2] - z0) / (z1 - z0)], -1)
	index[faces] = count   # the deck is one island
	scales["deck"] = (sizes["deck"][0] / (x1 - x0), sizes["deck"][1] / (z1 - z0))
	tell(f"deck: {len(faces)} triangles, {1000 / scales['deck'][0]:.1f} by {1000 / scales['deck'][1]:.1f} mm a texel")
	soup.island, soup.weight = index, np.append(weight, 1.0)
	return scales
