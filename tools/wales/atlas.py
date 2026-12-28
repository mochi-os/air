# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Prince of Wales's triangles, gathered from her shape, and the sheets they are painted on (../sheets.py). The flight deck, the lifts' tops
# and the ramp share one sheet seen straight from above, so that its lines run on across every joint; the rest is cut into islands and packed.
import math
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
import arms  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402

SIZES = {"hull": (4096, 4096), "sides": (4096, 4096), "island": (4096, 4096), "fittings": (4096, 4096), "gear": (2048, 2048), "deck": (8192, 2048)}
DECK = ((-141.0, 142.0), (-36.0, 37.0))   # what the deck's sheet covers, along the ship and across her, metres
PLAIN = ("glass", "net", "rail")   # paints drawn in one plain colour, a material each
NET = 0.5, 0.3   # metres of net in one repeat of the nets' picture (build.netted): nets lying out from the deck's edges, as the Ford's, and the finer ones on the railings
CUTS = (-105.0, -70.0, -35.0, 0.0, 35.0, 70.0, 105.0)   # the long parts' islands end here, and at the water
WATER = -0.4   # below this the hull is drawn coarser
SHARES = {"deep": 0.3, "dark": 0.5}   # how finely those are drawn against the rest of their sheet
# Paints near enough in tone to lie side by side on a sheet; one family's islands are packed clear of the next's, as a sheet drawn small mixes neighbours:
# grey beside red drew pale lines along the red's joins
FAMILIES = (("black", "dark", "radar", "screen", "window", "guide", "flag_blue", "navy"), ("red", "wood"), ("grey", "pale", "raft", "mint", "tan", "badge", "steel", "mount"),
	("white", "shell", "dome"), ("deck", "floor", "cap", "louvre", "slate", "casing", "brown", "rust", "bronze", "drab"), ("signal", "orange"), ("amber", "yellow", "warning"), ("brass",))
TRIM = 2.0, 1.2, 4, 0.4   # square metres, metres, times cut into four, a share: a face this large with this much of it hidden is cut down to its pieces that show
FIRST = 14.0   # metres: a face this long is looked at first in 64 pieces, a shorter one in 16
DOUBT = 0.5, 0.35, 8   # square metres: a face this large that seems hidden is looked at again in pieces, this many metres along a side or, on a larger face, this many to a side
BARE = 0.003, 0.02, 1392   # square metres, metres, looks: a hidden face goes back where without it, over this much summed over those looks (one pixel), the next thing is this much farther off
LARGE = 6.0   # square metres: a plate this large is drawn with the sides, a smaller one with the fittings


def nodes(layout):
	# every node's parent and hinge; the fixed ones stand at the origin
	out = {"hull": (None, (0, 0, 0)), "island": (None, (0, 0, 0))}
	for joint in layout["joints"]:
		out[joint["node"]] = (joint.get("parent"), tuple(joint["pivot"]))
	for mount in arms.mounts(layout):
		out[f"{mount['name']}_train"] = (None, tuple(float(v) for v in mount["pivot"]))
		out[f"{mount['name']}_elevation"] = (f"{mount['name']}_train", tuple(float(v) for v in mount["trunnion"]))
	return out


def sheet_of(mesh, large, paint, flush):
	if paint in PLAIN:
		return paint
	if flush and paint == "deck":
		return "deck"
	if mesh.node == "island":
		return "island"
	group = getattr(mesh, "group", None)
	if mesh.name == "hull" or group == "below":
		return "hull"
	if mesh.node != "hull" or mesh.name.startswith("cannon_"):
		return "gear"
	return "sides" if (group, mesh.name) in large else "fittings"


def plates(layout):
	# the parts of her sides large enough to share a sheet, as (group, name): the solids, and any plate whose widest face is
	out = {(None, e["name"]) for e in layout["solids"] + layout["deck"]["pieces"]} | {(None, "ramp")}
	for name, entries in layout["groups"].items():
		if not name.startswith("island"):
			for e in entries["solids"]:
				p = np.array([q for r in e["rings"] for q in r])
				a, b = sorted(np.ptp(p, axis=0))[1:]
				if a * b > LARGE:
					out |= {(name, e["name"]), (name, e["name"] + "_recess")}
			out |= {(name, e["name"] + "_recess") for e in entries["panels"] if e.get("cut")}
	return out


def gather(layout):
	soup, places = sheets.Soup(), []
	soup.nodes = nodes(layout)
	soup.source = []
	height, large = layout["deck"]["height"], plates(layout)
	for mesh in shape.parts(layout):
		points = np.array(mesh.points, float)
		name = f"{mesh.group}:{mesh.name}" if hasattr(mesh, "group") else mesh.name
		for face, paint, bend in zip(mesh.faces, mesh.paints, mesh.bend if isinstance(mesh.bend, list) else [mesh.bend] * len(mesh.faces), strict=True):
			corners = points[face]
			for t in shape.triangles([tuple(c) for c in corners]):
				piece = corners[list(t)]
				way = np.cross(piece[1] - piece[0], piece[2] - piece[0])
				size = np.linalg.norm(way)
				if size < 2e-9:
					continue
				flush = way[1] > 0.99 * size and abs(piece[:, 1] - height).max() < 0.03 or mesh.name == "ramp" and way[1] > 0.5 * size
				wears = sheet_of(mesh, large, paint, flush)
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
					soup.source.append(name)
	soup.places = np.array(places)
	soup.normals = sheets.normals(soup)
	return soup


def pieces(corners, step, most):
	# Triangles cut into like ones, `step` along a side at most unless that takes over `most` to a side, and which each came from
	parts, source = [], []
	count = np.minimum(np.ceil(np.linalg.norm(corners - np.roll(corners, 1, 1), axis=2).max(1) / step), most).astype(int)
	for k in np.unique(count):
		mine = np.flatnonzero(count == k)
		cut = np.array([c for i in range(k) for j in range(k - i) for c in ([((i, j), (i + 1, j), (i, j + 1))] + ([((i + 1, j), (i + 1, j + 1), (i, j + 1))] if i + j < k - 1 else []))]) / k
		weights = np.concatenate([1 - cut.sum(2, keepdims=True), cut], 2)
		parts.append(np.einsum("pcw,twk->tpck", weights, corners[mine]).reshape(-1, 3, 3))
		source.append(np.repeat(mine, len(weights)))
	return np.concatenate(parts), np.concatenate(source)


LEVEL, STEEP = sheets.directions, 64


def around():
	# Every side she is looked at from: sheets' own, which stop at 50 degrees below the level, and from there to straight below. She lists and goes
	# down, and a jet low beside her looks up under her galleries
	low = math.sin(math.radians(50))
	y = -low - (1 - low) * (np.arange(STEEP) + 0.5) / STEEP
	turn, reach = np.arange(STEEP) * math.pi * (3 - math.sqrt(5)), np.sqrt(1 - y * y)
	return np.concatenate([LEVEL(), np.stack([reach * np.cos(turn), y, reach * np.sin(turn)], 1)])


sheets.directions = around   # sheets.seen looks from these


def spread(count, turned=0.0):
	# So many ways evenly all round her. turned: a set of ways apart from another as large
	y = -1 + 2 * (np.arange(count) + 0.5) / count
	turn, reach = np.arange(count) * math.pi * (3 - math.sqrt(5)) + turned, np.sqrt(1 - y * y)
	return np.stack([reach * np.cos(turn), y, reach * np.sin(turn)], 1)


def hidden(soup, folder=None):
	# Which triangles are kept: a face of the fixed ship that no side sees goes. What moves is kept, and hides nothing
	node, wears = np.array(soup.node), np.array(soup.wears)
	fixed = np.isin(node, ("hull", "island"))
	_, size = sheets.flats(soup)
	hiding = np.flatnonzero(fixed & (size > 0.1) & ~np.isin(wears, PLAIN))
	keep = sheets.seen(soup, np.flatnonzero(fixed & (size > sheets.SMALL) & (wears != "glass")), hiding, folder)
	# seven points stand for a face there, and a strip of a large one can show between them
	doubt = np.flatnonzero(~keep & (size > DOUBT[0]))
	if len(doubt):
		parts, source = pieces(soup.places[doubt], *DOUBT[1:])
		whole = SimpleNamespace(places=np.concatenate([soup.places, parts]), node=list(soup.node) + ["piece"] * len(parts))
		found = sheets.seen(whole, np.arange(len(keep), len(whole.places)), hiding, folder)[len(keep):]
		keep[doubt[np.unique(source[found])]] = True
	covers = fixed & ~np.isin(wears, PLAIN)
	keep[bare(soup.places[covers & keep], soup.places[covers & ~keep], np.flatnonzero(covers & ~keep), folder)[0]] = True
	return keep


def bare(kept, gone, names, folder=None, workers=4):
	# Where she is open without the faces `gone`: which of them (by these names) was the nearest thing turned to the eye, and the places on it, one a
	# pixel. The points looked at on a face miss a strip of it thinner than they stand apart, as the deck's underside past her side at the bow, and the
	# ways seen() takes miss what shows only between them, as the rims of the radars' screens: these are others, and more
	ways, kids = spread(BARE[2]), []
	turned = lambda corners: np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
	front, back, everything = turned(kept), turned(gone), np.concatenate([kept, gone]).reshape(-1, 3)
	if not len(gone):
		return np.zeros(0, int), np.zeros((0, 3))
	box = np.array([[x, y, z] for x, y, z in np.stack(np.meshgrid(*zip(everything.min(0), everything.max(0))), -1).reshape(-1, 3)])

	def look(out):
		right = np.cross((0, 1, 0), out)
		right /= np.linalg.norm(right)
		up = np.cross(out, right)
		same = np.stack([box, box + right * 1e-6, box + up * 1e-6], 1)   # every picture spans all of her
		mine = np.flatnonzero(back @ out > 0)
		(near, low), (lost, _) = (sheets.depths(np.concatenate([t, same]), right, up, out) for t in (kept[front @ out > 0], gone[mine]))
		y, x = np.nonzero(lost > near + BARE[1])
		points = (right * (x + low[0] + 0.5)[:, None] + up * (y + low[1] + 0.5)[:, None]) * sheets.PIXEL + out * lost[y, x][:, None]
		return owners(points, gone, mine), points

	with tempfile.TemporaryDirectory(dir=folder) as place:
		for k in range(workers):
			kid = os.fork()
			if kid == 0:
				try:
					found = [look(out) for out in ways[k::workers]]
					np.savez(Path(place) / f"{k}.npz", face=np.concatenate([f for f, _ in found]), points=np.concatenate([p for _, p in found]))
					os._exit(0)
				finally:
					os._exit(1)
			kids.append(kid)
		if any([os.waitpid(kid, 0)[1] for kid in kids]):
			raise RuntimeError("a look for holes in the ship failed")
		looks = [np.load(Path(place) / f"{k}.npz") for k in range(workers)]
		face, points = (np.concatenate([q[n] for q in looks]) for n in ("face", "points"))
	enough = np.bincount(face, minlength=len(gone)) * sheets.PIXEL**2 >= BARE[0]
	return names[face[enough[face]]], points[enough[face]]


def shares(points, corners):
	# Each point's place on its triangle, as the three corners' weights, and how far it lies off its plane
	a, u, v = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
	d, across = points - a, np.cross(u, v)
	uu, uv, vv, du, dv = (np.einsum("ij,ij->i", *q) for q in ((u, u), (u, v), (v, v), (d, u), (d, v)))
	whole = np.maximum(uu * vv - uv * uv, 1e-18)
	b, c = (vv * du - uv * dv) / whole, (uu * dv - uv * du) / whole
	return np.stack([1 - b - c, b, c], 1), np.abs(np.einsum("ij,ij->i", d, across)) / np.maximum(np.linalg.norm(across, axis=1), 1e-12)


def owners(points, corners, among):
	# The face, of those `among`, that each point was drawn from
	low, high, out = corners[among].min(1) - 1e-3, corners[among].max(1) + 1e-3, np.zeros(len(points), int)
	for i, p in enumerate(points):
		near = among[((p >= low) & (p <= high)).all(1)]
		weights, off = shares(np.repeat(p[None], len(near), 0), corners[near])
		out[i] = near[np.argmin(off + np.maximum(-weights.min(1), 0))]
	return out


def quarter(weights, times):
	# Which of quarters()' pieces of a triangle holds each of these places on it
	piece, w = np.zeros(len(weights), int), weights
	for _ in range(times):
		corner = np.where(w.max(1) >= 0.5, w.argmax(1), 3)
		inner = np.stack([1 - 2 * w[:, 2], 1 - 2 * w[:, 0], 1 - 2 * w[:, 1]], 1)
		outer = 2 * w - np.eye(4, 3)[corner]   # at a corner: that corner's weight is what the other two leave
		w, piece = np.where((corner == 3)[:, None], inner, outer), piece * 4 + corner
	return piece


def quarters(corners, times):
	# Each triangle cut into four at its sides' middles, `times` over: the pieces of one lie together, and of each piece's four likewise
	for _ in range(times):
		a, b, c = corners[:, 0], corners[:, 1], corners[:, 2]
		d, e, f = (a + b) / 2, (b + c) / 2, (c + a) / 2
		corners = np.stack([np.stack(t, 1) for t in ((a, d, f), (d, b, e), (f, e, c), (d, e, f))], 1).reshape(-1, 3, 3)
	return corners


def trimmed(soup, folder=None):
	# A large face of which most is hidden, such as a wall's top under the deck that lies on it, cut down to what some side sees: left whole, one strip
	# that shows would keep all of it, and from far off the depth buffer draws it through what covers it. A lift is judged by itself, wherever it stands
	node, wears = np.array(soup.node), np.array(soup.wears)
	_, size = sheets.flats(soup)
	gone, parts, source = np.zeros(len(node), bool), [], []
	for whole in (("hull", "island"), *((n,) for n in sorted(set(node.tolist())) if n.startswith("elevator"))):
		mine = np.isin(node, whole) & ~np.isin(wears, PLAIN)
		asked, hiding = np.flatnonzero(mine & (size > TRIM[0])), np.flatnonzero(mine & (size > 0.1))

		def shown(cuts):
			# whether some side sees each piece of each of these: [(faces, times cut)] to [(a row a face)]
			cut = np.concatenate([quarters(np.asarray(soup.places[f], float), k) for f, k in cuts])
			whose = np.concatenate([np.repeat(f, 4 ** k) for f, k in cuts])
			with_ = SimpleNamespace(places=np.concatenate([soup.places, cut]), node=list(soup.node) + whose.astype(str).tolist())
			found = sheets.seen(with_, np.arange(len(node), len(with_.places)), hiding, folder)[len(node):]
			return [part.reshape(len(f), -1) for (f, _), part in zip(cuts, np.split(found, np.cumsum([len(f) * 4 ** k for f, k in cuts])[:-1]))]

		if not len(asked):
			continue
		reach = np.linalg.norm(soup.places[asked] - np.roll(soup.places[asked], 1, 1), axis=2).max(1)
		# a first look in few pieces, but a very large face in more: a piece beside one that shows counts as shown, and could be all of them
		first = [(asked[long], k) for k, long in ((2, reach < FIRST), (3, reach >= FIRST)) if long.any()]
		asked = np.sort(np.concatenate([faces[seen.mean(1) < 1 - TRIM[3] / 2] for (faces, _), seen in zip(first, shown(first))]))
		if not len(asked):
			continue
		reach = np.linalg.norm(soup.places[asked] - np.roll(soup.places[asked], 1, 1), axis=2).max(1)
		before, had = len(parts), set()
		times = np.clip(np.ceil(np.log2(reach / TRIM[1])), 2, TRIM[2]).astype(int)
		cuts = [(asked[times == k], k) for k in np.unique(times).tolist()]
		for (faces, k), seen in zip(cuts, shown(cuts)):
			most = seen.mean(1) < 1 - TRIM[3]
			faces, seen = faces[most], seen[most]
			gone[faces] = True
			had |= {(int(faces[r]), int(c)) for r, c in zip(*np.nonzero(seen))}
			for level in range(k + 1):   # the largest pieces seen whole, then what is left of each in smaller ones
				groups = seen.reshape(len(faces), 4 ** level, -1).all(2)
				row, place = np.nonzero(groups)
				if len(row):
					parts.append(quarters(np.asarray(soup.places[faces], float), level).reshape(len(faces), -1, 3, 3)[row, place])
					source.append(faces[row])
					seen = np.where(np.repeat(groups, seen.shape[1] // groups.shape[1], 1), False, seen)
		lost, solid = asked[gone[asked]], mine & ~gone
		face, points = bare(np.concatenate([soup.places[solid], *parts[before:]]), soup.places[lost], lost, folder)
		for k in np.unique(times).tolist():   # and the pieces without which she is open there, but none twice: a kept piece's edge can round to the next pixel
			here = np.isin(face, asked[times == k])
			weights, _ = shares(points[here], np.asarray(soup.places[face[here]], float))
			row = np.array(sorted({*zip(face[here].tolist(), quarter(weights, k).tolist())} - had), int)
			if len(row):
				whole, which = np.unique(row[:, 0], return_inverse=True)
				parts.append(quarters(np.asarray(soup.places[whole], float), k).reshape(len(whole), -1, 3, 3)[which, row[:, 1]])
				source.append(row[:, 0])
	return ~gone, np.concatenate(parts) if parts else np.zeros((0, 3, 3)), np.concatenate(source) if source else np.zeros(0, int)


def trim(soup, found):
	# The faces trimmed() names taken out of the model, and their pieces put in
	keep, parts, source = found
	names = [n for n in ("node", "paint", "wears", "smooth", "source") if hasattr(soup, n)]
	more = {n: [getattr(soup, n)[i] for i in source.tolist()] for n in names}
	corner = np.asarray(soup.places, float)[source]   # a piece's corners take the whole face's normals, each by its place on it
	u, v, p = corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0], parts - corner[:, :1]
	uu, uv, vv = (u * u).sum(1)[:, None], (u * v).sum(1)[:, None], (v * v).sum(1)[:, None]
	pu, pv = np.einsum("tck,tk->tc", p, u), np.einsum("tck,tk->tc", p, v)
	b, c = (vv * pu - uv * pv) / (uu * vv - uv * uv), (uu * pv - uv * pu) / (uu * vv - uv * uv)
	normals = np.einsum("tcw,twk->tck", np.stack([1 - b - c, b, c], 2), soup.normals[source])
	normals = (normals / np.linalg.norm(normals, axis=2, keepdims=True)).astype(soup.normals.dtype)
	sheets.taken(soup, keep)
	soup.places, soup.normals = np.concatenate([soup.places, parts.astype(soup.places.dtype)]), np.concatenate([soup.normals, normals])
	for n in names:
		setattr(soup, n, list(getattr(soup, n)) + more[n])
	return int((~keep).sum()), len(parts)


def lay(soup, sizes=SIZES, tell=print):
	# The corners' places on the sheets, into soup.uv, and texels a metre by sheet: one number, or along and down the deck's
	wears, low = np.array(soup.wears), soup.places[:, :, 1].max(1) < WATER + 1e-3
	piece = np.zeros(len(wears), int)
	for station in CUTS:
		piece += soup.places[:, :, 0].mean(1) > station
	piece[~np.isin(wears, ("hull", "sides"))] = 0
	packed = [n for n in sizes if n != "deck"]
	# an island keeps to one sheet: one paint can lie on two
	index, count = sheets.islands(soup, packed, (piece * 2 + low) * len(sizes) + np.array([list(sizes).index(w) if w in sizes else 0 for w in wears.tolist()]))
	corners, boxes = sheets.spread(soup, index, count)
	first = np.zeros(count, int)
	first[index[index >= 0]] = np.flatnonzero(index >= 0)
	weight = np.where(low[first] & (wears[first] == "hull"), SHARES["deep"], np.where(np.isin(np.array(soup.paint)[first], ("black", "dark", "bronze", "brass")), SHARES["dark"], 1.0))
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
