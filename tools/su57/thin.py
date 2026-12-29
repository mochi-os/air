# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Fewer triangles for the same shape: ../fewer.py's simplifier run over the welded parts before they are laid on the sheets.
# A face keeps its patch, an edge between two patches stays, and so does every open edge. A pair is cut once, for both sides.
from types import SimpleNamespace

import numpy as np

import fewer

OFF, DEEP = 0.0002, 0.0005     # metres a surface may move: under a pixel from a foot away; and what stands inside an opening, which nobody comes so near
INSIDE = ("well", "dark", "duct", "burner", "primer", "wall")
BAND = 0.5     # metres of span no face of a part that bends under load reaches past, so that it bends with its neighbours
GRID = 1e-5    # metres apart two corners are always two
MOVED = 200    # corners of a part, at most, that the weld moved on one side of the jet alone


def cells(points):
	return np.floor(points / GRID).astype(np.int64) @ np.array([1 << 42, 1 << 21, 1])


def stood(place, points):
	# Which of the places each point is, one of them being where it stood
	key = cells(place)
	order = np.argsort(key, kind="stable")
	key, out, left = key[order], np.zeros(len(points), int), np.arange(len(points))
	for x in (0, -1, 1):
		for y in (0, -1, 1):
			for z in (0, -1, 1):      # rounding may have carried it over the edge of its cell
				mine = cells(points[left] + np.array([x, y, z]) * GRID / 4)
				at = np.minimum(np.searchsorted(key, mine), len(key) - 1)
				found = key[at] == mine
				out[left[found]], left = order[at[found]], left[~found]
	if len(left) > MOVED:
		raise RuntimeError(f"{len(left)} corners stand where none stood before")
	for k in left:      # joined to a neighbour on the one side of the jet and not on the other
		off = np.linalg.norm(place - points[k], axis=1)
		out[k] = off.argmin()
		if off[out[k]] > OFF:
			raise RuntimeError(f"a corner stands {off[out[k]]:.4f} m from where any stood before")
	return out


def apart(place, corners):
	# Two faces back to back on the same corners: the second on corners of its own
	first, which = np.unique(np.sort(corners, 1), axis=0, return_index=True, return_inverse=True)[1:]
	twin = first[which.ravel()] != np.arange(len(corners))
	used, corners = np.unique(corners, return_inverse=True)
	place, corners = place[used], corners.reshape(-1, 3)
	own = np.arange(twin.sum() * 3).reshape(-1, 3) + len(place)
	place = np.concatenate([place, place[corners[twin].ravel()]])
	corners[twin] = own
	return place, corners


def twins(welded):
	# {a port part: its starboard one}, where the two have one another's places and patches in mirror image
	out = {}
	for name, (place, corners, _, of) in welded.items():
		other = name[:-5] + "_right"
		if name.endswith("_left") and other in welded and len(welded[other][0]) == len(place) and np.array_equal(np.bincount(welded[other][3]), np.bincount(of)):
			try:
				spot = stood(place * [1, -1, 1], welded[other][0])
			except RuntimeError:
				continue
			if len(np.unique(spot)) == len(np.unique(cells(place))):
				out[name] = other
	return out


def thinned(welded, finishes, bends, folder=None):
	# welded: {part: (its places, its triangles' corners among them, each corner's normal, each triangle's patch)}, given back in
	# fewer triangles; finishes: {part: its patches' finishes}; bends: the parts that bend under load
	pairs = twins(welded)
	soup, off = SimpleNamespace(places=[], normals=[], node=[], patch=[], region=[]), []
	for name, (place, corners, normal, of) in welded.items():
		if name in pairs:
			continue
		p = place[corners]
		soup.places.append(p)
		soup.normals.append(normal)
		soup.node += [name] * len(p)
		soup.patch += of.tolist()
		soup.region += (np.abs(p[..., 1].mean(1)) // BAND).astype(int).tolist() if name in bends else [0] * len(p)
		off += [DEEP if finishes[name][k] in INSIDE else OFF for k in of]
	soup.places, soup.normals = np.concatenate(soup.places), np.concatenate(soup.normals)
	soup = fewer.held(soup, off, 2, folder, print)
	node, patch, out = np.array(soup.node), np.array(soup.patch), {}
	for name, (place, *_) in welded.items():
		mine = node == pairs.get(name, name)
		p, n, of = soup.places[mine], soup.normals[mine] / np.linalg.norm(soup.normals[mine], axis=2)[..., None], patch[mine]
		if name in pairs:
			p, n = p[:, ::-1] * [1, -1, 1], n[:, ::-1] * [1, -1, 1]
		spot = stood(place, p.reshape(-1, 3)).reshape(-1, 3)
		good = (spot != np.roll(spot, 1, 1)).all(1)
		out[name] = (*apart(place, spot[good]), n[good], of[good])
	return out
