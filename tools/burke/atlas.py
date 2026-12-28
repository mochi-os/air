# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burke's triangles, gathered from her shape (parts.py), and the
# sheets they are painted on (../sheets.py), all cut into islands and packed.
# What identifies the ship lies on a sheet of its own, `marks`, so that another
# of her class differs by that one picture.
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
import arms  # noqa: E402
import below  # noqa: E402
import paint  # noqa: E402
import parts  # noqa: E402
import sheets  # noqa: E402

SIZES = {"hull": (4096, 4096), "house": (4096, 4096), "deck": (4096, 4096), "gear": (4096, 4096), "fittings": (4096, 4096), "marks": (2048, 2048)}
PLAIN = ("glass", "lights", "net", "rail")   # paints drawn in one plain colour, a material each
FIXED = ("hull", "deck", "deckhouse", "stacks", "mast", "fittings")   # the nodes that never move, less the rails and nets
CUTS = (-60.0, -45.0, -30.0, -15.0, 0.0, 15.0, 30.0, 45.0, 60.0)   # the long parts' islands end here
SHARES = {"antifouling": 0.3, "window": 0.3, "bronze": 0.3, "boot": 0.6, "dark": 0.5}   # how finely these are drawn against the rest of their sheet
FAMILIES = (("boot", "window", "soot", "dark"), ("antifouling",), ("deck", "rubber", "canvas", "steel"), ("grey", "panel", "raft", "lid", "radome"), ("white", "badge"), ("ring", "orange", "red", "bronze"))   # paints near enough alike to lie side by side on a sheet: drawn small, from far off, neighbours run together
BEND = math.cos(math.radians(40))   # a smooth face's neighbours turn from it by no more
PLATE = math.cos(math.radians(15))   # the triangles of one flat plate turn from its middle by no more: past it the plate is folded there
PATTERNS = {"cell": "cell_lid_cell", "vent": "cell_lid_vent"}


def patterns():
	# One lid of each pattern as it stands shut on the first of its cells whose hinge is ahead: {node: (mesh, hinge)}
	hatches, out = arms.hatches(), {}
	for name, group in zip(PATTERNS, arms.cells()):
		first = next(c for c in group if c["hinge"] == 0)
		place = np.asarray(arms.hinge(first), float) + (0, parts.LIFT, 0)
		out[PATTERNS[name]] = (hatches[name].moved(None, place), place)
	return out


def sheet_of(node, paint):
	if paint in PLAIN:
		return paint
	if node.startswith(below.MOVING):
		return "hull"
	if node not in FIXED:
		return "gear"
	if paint == "deck":
		return "deck"
	return {"hull": "hull", "fittings": "fittings"}.get(node, "house")


def facing(corners, triangles):
	# The way one plate faces, for all its triangles, though its corners are not quite level; None where it is folded
	ways = np.array([np.cross(corners[b] - corners[a], corners[c] - corners[a]) for a, b, c in triangles])
	size, whole = np.linalg.norm(ways, axis=1), ways.sum(0)
	whole /= max(np.linalg.norm(whole), 1e-14)
	return whole if (ways @ whole >= PLATE * size).all() else None


def gather():
	soup, places, level = sheets.Soup(), [], []
	everything = {n: (mesh, hinge, parent) for n, (mesh, hinge, parent) in parts.parts().items()}
	everything.update({n: (mesh, hinge, None) for n, (mesh, hinge) in patterns().items()})
	for node, (mesh, hinge, parent) in everything.items():
		soup.nodes[node] = (parent, tuple(float(v) for v in hinge) if hinge is not None else (0.0, 0.0, 0.0))
		points = np.array(mesh.points, float)
		for face, coat, smooth in zip(mesh.faces, mesh.paints, mesh.smooth):
			wears = sheet_of(node, coat)
			corners = points[list(face)]
			way = None if smooth or len(face) == 3 else facing(corners, parts.split(corners))
			for t in parts.split(corners):
				pieces = [corners[list(t)]]
				if wears in ("hull", "house", "deck"):
					for station in CUTS:
						pieces = [q for p in pieces for q in sheets.cut(p, 0, station)]
				for q in pieces:
					if np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])) < 2e-9:
						continue
					if way is not None:
						level.append((len(places), way))
					places.append(q)
					soup.node.append(node)
					soup.paint.append(coat)
					soup.smooth.append(BEND if smooth else 2.0)
					soup.wears.append(wears)
	soup.places = np.array(places)
	own = paint.marked(np.array(soup.node), np.array(soup.paint), soup.places, sheets.flats(soup)[0])
	soup.wears = np.where(own, "marks", soup.wears).tolist()
	soup.normals = sheets.normals(soup)
	# a plate takes the light as one face, with no crease across it where it is cut into triangles
	soup.normals[[i for i, _ in level]] = np.array([w for _, w in level])[:, None]
	return soup


def pieces(soup):
	# The number of the stretch of the ship each triangle lies in, which no island reaches out of
	wears, piece = np.array(soup.wears), np.zeros(len(soup.wears), int)
	for station in CUTS:
		piece += soup.places[:, :, 0].mean(1) > station
	piece[~np.isin(wears, ("hull", "house", "deck"))] = 0
	piece[wears == "marks"] = -1   # no island lies on two sheets
	return piece


def folded(corners, index, count, slack=0.002):
	# The triangles whose island, laid flat, comes back over itself there: the smaller of each two that share more
	# than `slack` metres across, or both would be painted on one place
	order = np.argsort(index, kind="stable")
	bounds, out = np.searchsorted(index[order], np.arange(count + 1)), []
	for k in np.flatnonzero(np.diff(bounds) > 2):
		mine = order[bounds[k]:bounds[k + 1]]
		q = corners[mine]
		low, high = q.min(1), q.max(1)
		a, b = (np.concatenate(v) for v in zip(*((np.full(len(j), i), j) for i in range(len(mine)) for j in [i + 1 + np.flatnonzero((np.minimum(high[i], high[i + 1:]) - np.maximum(low[i], low[i + 1:]) > slack).all(1))])))
		if not len(a):
			continue
		# two triangles are apart where some edge of either has the other wholly beyond it
		across = np.full(len(a), np.inf)
		for first, other in ((a, b), (b, a)):
			for i in range(3):
				edge = q[first, (i + 1) % 3] - q[first, i]
				beyond = np.stack([edge[:, 1], -edge[:, 0]], 1) / np.maximum(np.linalg.norm(edge, axis=1), 1e-12)[:, None]
				reach = lambda t: np.einsum("nij,nj->ni", q[t] - q[first, i][:, None], beyond)
				own, its = reach(first), reach(other)
				across = np.minimum(across, np.minimum(own.max(1), its.max(1)) - np.maximum(own.min(1), its.min(1)))
		one, two = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
		size = np.abs(one[:, 0] * two[:, 1] - one[:, 1] * two[:, 0])
		over = across > slack
		out.append(mine[np.where(size[a[over]] < size[b[over]], a[over], b[over])])
	return np.unique(np.concatenate(out)) if out else np.zeros(0, int)


def lay(soup, sizes=SIZES, tell=print):
	# The corners' places on the sheets, into soup.uv, and texels a metre by sheet
	wears, paint = np.array(soup.wears), np.array(soup.paint)
	piece = pieces(soup)
	for again in range(6):
		index, count = sheets.islands(soup, list(sizes), piece)
		corners, boxes = sheets.spread(soup, index, count)
		twice = folded(corners, index, count)
		if not len(twice):
			break
		tell(f"{len(twice)} triangles given islands of their own, laid over others")
		piece[twice] = piece.max() + 1 + index[twice]
	else:
		raise ValueError("an island still lies over itself")
	first = np.zeros(count, int)
	first[index[index >= 0]] = np.flatnonzero(index >= 0)
	weight = np.array([SHARES.get(p, 1.0) for p in paint[first]])
	family = {coat: k for k, coats in enumerate(FAMILIES) for coat in coats}
	group = np.array([family.get(p, -1) for p in paint[first]])
	if (group < 0).any():
		raise ValueError(f"no family in atlas.py for {sorted(set(paint[first[group < 0]]))}")
	soup.uv, scales = np.zeros((len(index), 3, 2)), {}
	for name in sizes:
		mine, faces = np.flatnonzero(wears[first] == name), np.flatnonzero(wears == name)
		if len(mine):
			soup.uv[faces], scales[name], used = sheets.laid(corners, boxes, index, mine, faces, weight, sizes[name][0], group)
			tell(f"{name}: {len(faces)} triangles, {len(mine)} islands, {1000 / scales[name]:.1f} mm a texel at {sizes[name][0]}, {used:.0%} of the sheet")
	soup.island, soup.weight = index, weight
	return scales
