# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Fewer triangles for the same shape, and the shading of the shape before it was cut: ../fewer.py's simplifier run over
# the built parts before the sheets are laid. A face keeps its island and finish, an edge between two of them stays, and so
# does every open edge. The simplifier keeps to its distance on the whole and not everywhere: where it moved the skin too far, the
# faces there are left as they were. Then the edges that ran past a corner beside them are given it (../seams.py). numpy, and
# Blender's own search for how far; the simplifier runs sandboxed. After the F-22's.
import collections
import itertools
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(1, str(Path(__file__).resolve().parent.parent))
import fewer  # noqa: E402
import mesh  # noqa: E402
import seams  # noqa: E402

CREASE = 32.0        # degrees between two faces past which their edge is sharp, as blend.py has it
OFF = 0.001          # metres a surface may move: a pixel from two metres away, and nothing in the game comes so near
FAR = 2.0            # times as far as asked that any place may lie from where it was
APART, MOST = 0.03, 60        # metres between the places measured along an edge, and the most of them
PANES = ("glass",)   # the finish of a pane, flat to its edge
BAND = 1.0           # metres of span no face of a part that bends under load reaches past, so that it bends with its neighbours
SLACK = 1.5e-4       # metres an edge may run past a corner and still be given it: what lies on the skin stands off it by more
SMEAR = 1.25         # times a face may be stretched on its sheet past the most any of its island's was
SMALL = 1e-6         # m², a face too small for its stretch to show
FIELDS = ("islands", "finishes", "copies", "smooth")


def creased(mesh, way):
	# Marks a Blender mesh's edges whose two sides are given shading apart, way holding every corner's. The occlusion's bake parts
	# the corners round a point at marked edges alone, and shades the rest as one of them: beside an unmarked edge it comes out
	# nearly black. After the J-20's
	corner, edge, start, count = (np.empty(n, np.int32) for n in (len(mesh.loops), len(mesh.loops), len(mesh.polygons), len(mesh.polygons)))
	mesh.loops.foreach_get("vertex_index", corner)
	mesh.loops.foreach_get("edge_index", edge)
	mesh.polygons.foreach_get("loop_start", start)
	mesh.polygons.foreach_get("loop_total", count)
	after = np.arange(len(corner)) + 1
	after[start + count - 1] = start
	ends, both = np.concatenate([np.arange(len(corner)), after]), np.tile(edge, 2)
	_, first, group = np.unique(both.astype(np.int64) * len(mesh.vertices) + corner[ends], return_index=True, return_inverse=True)
	sharp = np.zeros(len(mesh.edges), bool)
	sharp[both[(way[ends] * way[ends[first[group.ravel()]]]).sum(1) < np.cos(np.radians(1))]] = True
	(mesh.attributes.get("sharp_edge") or mesh.attributes.new("sharp_edge", "BOOLEAN", "EDGE")).data.foreach_set("value", sharp)


def shade(mesh, name, normals):
	# Gives a Blender mesh the shading worked out for its corners, as it is: normals_split_custom_set() averages those a degree or two apart
	mesh.shade_smooth()
	asked = np.asarray(normals, np.float32).reshape(-1, 3)
	mesh.attributes.new("custom_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", asked.ravel())
	mesh.update()
	back = np.empty(len(mesh.loops) * 3, np.float32)
	mesh.corner_normals.foreach_get("vector", back)
	off = np.degrees(np.arccos(np.clip((back.reshape(-1, 3) * asked).sum(1), -1, 1)))
	if off.max() > 0.2:
		raise RuntimeError(f"{name}: {(off > 0.2).sum()} corners shaded up to {off.max():.0f} degrees off what was asked")
	creased(mesh, asked)


def welded(part, reach=2e-5):
	# Each vertex's number once those in one place are one: the first of them.
	# Three grids set off from each other, so no place lies on a cell's edge in all
	v = np.array(part.vertices)
	out = np.arange(len(v))
	cells = [np.unique(np.floor(v / reach + off).astype(np.int64), axis=0, return_inverse=True)[1].reshape(-1) for off in (0.0, 0.37, 0.71)]
	while True:
		before = out
		for cell in cells:
			low = np.full(cell.max() + 1, len(v))
			np.minimum.at(low, cell, out)
			out = low[cell]
		if (out == before).all():
			return out


def cut(corners):
	# A face's triangles, by its corners' numbers: a fan from the first, or for one whose outline turns inward, its corners cut off in turn
	fan = [(0, k, k + 1) for k in range(1, len(corners) - 1)]
	if len(fan) < 2:
		return fan
	way = np.cross(corners[1:-1] - corners[0], corners[2:] - corners[0])
	total = way.sum(0)
	if np.linalg.norm(total) < 1e-12 or (way @ total).min() > -1e-6 * (total @ total):
		return fan
	total /= np.linalg.norm(total)
	u = np.cross(total, np.eye(3)[np.abs(total).argmin()])
	u /= np.linalg.norm(u)
	v = np.cross(total, u)
	try:
		return mesh.ears("a face", [(float(p @ u), float(p @ v)) for p in corners - corners[0]])
	except ValueError:      # a sliver a cut left, whose corners lie on one another: thinner than a tenth of a millimetre, or the outline is wrong
		if np.linalg.norm(way.sum(0)) > 1e-4 * np.ptp(corners, axis=0).max():
			raise
		return fan


def soup(part):
	# A part's faces as triangles: (corners (T, 3, 3), their places on the sheet (T, 3, 2), each one's face, its corners' numbers)
	v, tri, flat, of = np.array(part.vertices, float), [], [], []
	for k, (f, q) in enumerate(zip(part.faces, part.flat)):
		for t in cut(v[f]) if len(f) > 3 else ((0, 1, 2),):
			tri.append([f[i] for i in t])
			flat.append([q[i] for i in t])
			of.append(k)
	tri, flat, of = np.array(tri), np.array(flat, float), np.array(of)
	wide = np.linalg.norm(np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]]), axis=1) > fewer.LEAST      # one whose corners stand in a line shows nothing and faces nowhere
	tri, flat, of = tri[wide], flat[wide], of[wide]
	return v[tri], flat, of, welded(part)[tri]


def shaded(places, corner, of, pane):
	# Each corner's normal: the mean of the faces round it, by their angles there, as far as the first sharp edge either way.
	# of: the face each triangle was cut from. As Blender has it (set_sharp_from_angle), a face faces one way, however its
	# triangles lean, it is smooth across the cut between them, and one marked flat is as smooth as the rest. pane: whether each
	# is of one, whose edges are sharp
	count, whole = int(corner.max()) + 1, np.zeros((int(of.max()) + 1, 3))
	np.add.at(whole, of, np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]))
	way = (whole / np.maximum(np.linalg.norm(whole, axis=1), 1e-15)[:, None])[of]
	a, b = corner, np.roll(corner, -1, 1)
	key, up = (np.minimum(a, b) * count + np.maximum(a, b)).ravel(), (a < b).ravel()
	order = np.argsort(key, kind="stable")
	_, first, many = np.unique(key[order], return_index=True, return_counts=True)
	pair = first[many == 2]
	i, j = order[pair], order[pair + 1]
	f, g = i // 3, j // 3
	soft = (up[i] != up[j]) & (pane[f] == pane[g]) & ((of[f] == of[g]) | ((way[f] * way[g]).sum(1) > np.cos(np.radians(CREASE))))
	i, j, f, g = i[soft], j[soft], f[soft], g[soft]
	# the two corners at each end of a soft edge: an edge starts at corner k of its face and ends at k + 1
	one, two = np.concatenate([i, f * 3 + (i % 3 + 1) % 3]), np.concatenate([g * 3 + (j % 3 + 1) % 3, j])
	fan = np.arange(corner.size)
	while True:
		low = np.minimum(fan[one], fan[two])
		new = fan.copy()
		np.minimum.at(new, one, low)
		np.minimum.at(new, two, low)
		new = new[new]
		if (new == fan).all():
			break
		fan = new
	edge, back = np.roll(places, -1, 1) - places, np.roll(places, 1, 1) - places
	edge /= np.maximum(np.linalg.norm(edge, axis=2), 1e-15)[..., None]
	back /= np.maximum(np.linalg.norm(back, axis=2), 1e-15)[..., None]
	angle = np.arccos(np.clip((edge * back).sum(2), -1, 1))
	total = np.zeros((corner.size, 3))
	np.add.at(total, fan, (way[:, None] * angle[..., None]).reshape(-1, 3))
	out = total[fan]
	size = np.linalg.norm(out, axis=1)
	flat = size < 1e-9
	out[flat], size[flat] = np.repeat(way, 3, 0)[flat], 1
	return (out / size[:, None]).reshape(-1, 3, 3)


def single(place, spot):
	# Triangles parted so that in no part has one place two spots on the sheet: a tube's seam, a box's corner. place: (T, 3) by
	# number, spot: (T, 3, 2)
	beside, part, left, number = {}, np.full(len(place), -1), list(range(len(place))), 0
	places, spots_ = place.tolist(), [[tuple(s) for s in t] for t in spot.tolist()]
	for t, corners in enumerate(places):
		for k in range(3):
			beside.setdefault((min(corners[k], corners[k - 1]), max(corners[k], corners[k - 1])), []).append(t)
	near = lambda a, b: abs(a[0] - b[0]) < 3 and abs(a[1] - b[1]) < 3
	while left:
		stood = {}
		for first in left:
			queue = collections.deque([first])
			while queue:
				t = queue.popleft()
				if part[t] >= 0 or not all(near(stood.get(c, s), s) for c, s in zip(places[t], spots_[t])):
					continue
				part[t] = number
				stood.update((c, s) for c, s in zip(places[t], spots_[t]) if c not in stood)
				for k in range(3):
					queue += [o for o in beside[min(places[t][k], places[t][k - 1]), max(places[t][k], places[t][k - 1])] if part[o] < 0]
		left, number = [t for t in left if part[t] < 0], number + 1
	return part


def kinds(part, places, flat, of, corner, bends):
	# Each triangle's patch, by number, and the rows they stand for. An island that meets itself round a tube is two patches, or
	# a face could reach across the seam its sheet is cut along
	rows = list(zip(*(getattr(part, f) for f in FIELDS)))
	number = {r: i for i, r in enumerate(dict.fromkeys(rows))}
	kind = np.array([number[r] for r in rows])[of]
	spot = np.round(flat * 1e4).astype(np.int64)
	key = np.stack([np.repeat(kind, 3), corner.ravel()], 1)
	_, place = np.unique(key, axis=0, return_inverse=True)
	low, high = np.full((place.max() + 1, 2), np.iinfo(np.int64).max), np.full((place.max() + 1, 2), np.iinfo(np.int64).min)
	np.minimum.at(low, place.reshape(-1), spot.reshape(-1, 2))
	np.maximum.at(high, place.reshape(-1), spot.reshape(-1, 2))
	twice = ((high - low)[place.reshape(-1)].reshape(-1, 3, 2) > 2).any((1, 2))      # one place on the part, two on the sheet
	half, place = np.zeros(len(kind), int), place.reshape(-1, 3)
	for k in np.unique(kind[twice]):
		mine = np.flatnonzero(kind == k)
		half[mine] = single(place[mine], spot[mine])
	band = np.floor(np.abs(places[..., 1].mean(1)) / BAND).astype(int) if bends else np.zeros(len(kind), int)
	_, first, patch = np.unique(np.stack([kind, half, band], 1), axis=0, return_index=True, return_inverse=True)
	return patch.reshape(-1), [rows[of[k]] for k in first]


def spots(before, flat, patch, after, which, own=None):
	# Which corner before, by number, each corner left is: one of its patch that stood in the same place. Where a patch comes to a point,
	# or meets itself, one place on the part is several on its sheet: a face takes those that keep its edges' lengths. own: the
	# triangle before that each is, for those left as they were, else -1
	table = {}
	grid = 1e-4
	seat = np.round(flat.reshape(-1, 2) / grid).astype(np.int64).tolist()
	for i, key in enumerate(zip(np.repeat(patch, 3).tolist(), *np.floor(before.reshape(-1, 3) / grid).astype(np.int64).T.tolist())):
		table.setdefault(key, {})[tuple(seat[i])] = i
	p, k = after.reshape(-1, 3), np.repeat(which, 3).tolist()
	out, left, several = np.zeros(len(p), int), np.arange(len(p)), {}
	for step in np.stack(np.meshgrid((0, -3e-6, 3e-6), (0, -3e-6, 3e-6), (0, -3e-6, 3e-6), indexing="ij"), -1).reshape(-1, 3):
		cell, still = np.floor((p[left] + step) / grid).astype(np.int64).tolist(), []
		for i, c in zip(left.tolist(), cell):
			spot = table.get((k[i], *c))
			if spot is None:
				still.append(i)
			else:
				out[i], *more = spot.values()
				if more:
					several[i] = list(spot.values())
		left = np.array(still, int)
		if not len(left):
			break
	else:
		raise RuntimeError(f"{len(left)} corners stand where none stood before")
	out, sheet = out.reshape(-1, 3), flat.reshape(-1, 2)
	if own is not None:
		out[own >= 0] = own[own >= 0, None] * 3 + np.arange(3)
	for f in sorted({i // 3 for i in several}):
		if own is not None and own[f] >= 0:
			continue
		choice = np.array(list(itertools.product(*(several.get(f * 3 + c, [out[f, c]]) for c in range(3)))))
		q = sheet[choice]
		off = np.linalg.norm(q - np.roll(q, -1, 1), axis=2) - np.linalg.norm(after[f] - np.roll(after[f], -1, 0), axis=1)
		out[f] = choice[np.abs(off).sum(1).argmin()]
	return out


def covered(flat, island, low, cell, start):
	# The cells of its island's sheet whose middles each triangle covers, row by row: (triangles' numbers, cells' numbers)
	q = (flat - low[island][:, None]) / cell[island][:, None, None] - 0.5
	twice = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 1, 1] - q[:, 0, 1]) * (q[:, 2, 0] - q[:, 0, 0])
	first, last = np.ceil(q[..., 0].min(1)).astype(np.int64), np.floor(q[..., 0].max(1)).astype(np.int64)
	many = np.where(np.abs(twice) < 1e-6, 0, np.maximum(last - first + 1, 0))
	who = np.repeat(np.arange(len(q)), many)
	row = first[who] + np.arange(len(who)) - np.repeat(np.cumsum(many) - many, many)
	least, most = np.full(len(who), -np.inf), np.full(len(who), np.inf)
	for k in range(3):
		a, b = q[who, k], q[who, (k + 1) % 3]
		run = (b[:, 0] - a[:, 0]) * np.sign(twice[who])
		with np.errstate(divide="ignore", invalid="ignore"):
			cross = a[:, 1] + (b[:, 1] - a[:, 1]) * (row - a[:, 0]) / (b[:, 0] - a[:, 0])
		least, most = np.where(run > 0, np.maximum(least, cross), least), np.where(run < 0, np.minimum(most, cross), most)
	from_, to = np.ceil(least + 1e-4), np.floor(most - 1e-4)
	wide = np.where(np.isfinite(from_) & np.isfinite(to), np.maximum(to - from_ + 1, 0), 0).astype(np.int64)
	on = np.repeat(np.arange(len(who)), wide)
	column = from_[on].astype(np.int64) + np.arange(len(on)) - np.repeat(np.cumsum(wide) - wide, wide)
	return who[on], start[island[who[on]]] + row[on] * 100_000 + column


def lapped(before, after, name_before, name_after):
	# The faces after that lie over another on their island's sheet where there were fewer before, and those before under them. Each
	# texel shows the paint of one place alone: a cut that hardly moves the skin can fold the sheet over
	names, island = np.unique(np.concatenate([name_before, name_after]), return_inverse=True)
	one, two = island[:len(before)], island[len(before):]
	low, high = np.full((len(names), 2), np.inf), np.full((len(names), 2), -np.inf)
	for flat, which in ((before, one), (after, two)):
		np.minimum.at(low, np.repeat(which, 3), flat.reshape(-1, 2))
		np.maximum.at(high, np.repeat(which, 3), flat.reshape(-1, 2))
	cell = np.clip((high - low).max(1) / 1000, 0.0005, 0.003)

	def size(flat, which):
		u, v = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
		return np.bincount(which, np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / 2, len(names)) / cell**2
	batch = (np.cumsum(size(before, one) + size(after, two)) // 2e7).astype(int)      # some islands at a time, for the memory
	start, over, under, laps = np.arange(len(names), dtype=np.int64) * 10**10, [], [], 0
	for k in np.unique(batch):
		mine, new = np.flatnonzero(batch[one] == k), np.flatnonzero(batch[two] == k)
		(f, u), (g, v) = covered(before[mine], one[mine], low, cell, start), covered(after[new], two[new], low, cell, start)
		cells, count = np.unique(v, return_counts=True)
		cells, count = cells[count > 1], count[count > 1]
		if len(cells):
			there, had = np.unique(u, return_counts=True)
			at = np.minimum(np.searchsorted(there, cells), len(there) - 1)
			many = cells[count > np.maximum(1, np.where(there[at] == cells, had[at], 0))]
			over.append(new[np.unique(g[np.isin(v, many)])])
			under.append(mine[np.unique(f[np.isin(u, many)])])
			laps += len(many)
	return np.concatenate(over or [np.zeros(0, int)]), np.concatenate(under or [np.zeros(0, int)]), laps


def stretched(places, flat):
	# How far each triangle is stretched on its sheet, the most and the least of any direction, and its area, m²
	u, w = places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]
	long = np.maximum(np.linalg.norm(u, axis=1), 1e-12)[:, None]
	along = (w * u / long).sum(1)[:, None]
	high = np.maximum(np.linalg.norm(w - along * u / long, axis=1), 1e-9)[:, None]
	a = (flat[:, 1] - flat[:, 0]) / long
	s = np.linalg.svd(np.stack([a, (flat[:, 2] - flat[:, 0] - along * a) / high], 2), compute_uv=False)
	return s[:, 0], s[:, 1], (long * high)[:, 0] / 2


def joined(corner):
	# The connected piece each triangle is of, by number
	low = np.arange(corner.max() + 1)
	while True:
		before = low.copy()
		np.minimum.at(low, corner.ravel(), np.repeat(before[corner].min(1), 3))
		low = low[low]
		if (low == before).all():
			return np.unique(low[corner[:, 0]], return_inverse=True)[1].reshape(-1)


def along(faces):
	# Places on each triangle, its middle and all along its edges: (places, the triangle each is on)
	ends = np.stack([faces, np.roll(faces, -1, 1)], 2).reshape(-1, 2, 3)
	steps = np.clip(np.ceil(np.linalg.norm(ends[:, 1] - ends[:, 0], axis=1) / APART), 2, MOST).astype(int)
	who = np.repeat(np.arange(len(ends)), steps)
	share = (np.arange(len(who)) - np.repeat(np.cumsum(steps) - steps, steps)) / steps[who]
	return np.concatenate([faces.mean(1), ends[who, 0] + share[:, None] * (ends[who, 1] - ends[who, 0])]), np.concatenate([np.arange(len(faces)), who // 3])


def strayed(before, corner, piece, reach, after, stood, limit):
	# (the triangles before where either shape lies further than it may from the same piece of the other, the furthest any does in times
	# what was asked). stood: the corner before, by number, that each corner after is; reach, limit: metres asked of each triangle
	from mathutils.bvhtree import BVHTree
	tree = lambda t: BVHTree.FromPolygons(t.reshape(-1, 3).tolist(), np.arange(len(t) * 3).reshape(-1, 3).tolist())
	number = np.unique(np.concatenate([np.sort(corner, 1), np.sort(corner.ravel()[stood], 1)]), axis=0, return_inverse=True)[1].reshape(-1)
	old, new = number[:len(before)], number[len(before):]
	gone, come, home = ~np.isin(old, new), ~np.isin(new, old), piece[stood[:, 0] // 3]
	far, worst = np.zeros(len(before), bool), 0.0
	for k in np.unique(np.concatenate([piece[gone], home[come]])):
		mine, theirs = np.flatnonzero(piece == k), np.flatnonzero(home == k)
		if not len(theirs):
			far[mine], worst = True, np.inf
			continue
		some = theirs[come[theirs]]
		near, (at, on) = tree(before[mine]).find_nearest, along(after[some])
		for v, f in zip(at.tolist(), some[on].tolist()):
			_, _, i, off = near(v)
			worst = max(worst, off / limit[f])
			if off > FAR * limit[f]:
				far[mine[i]] = True
		some = mine[gone[mine]]
		near, (at, on) = tree(after[theirs]).find_nearest, along(before[some])
		for v, f in zip(at.tolist(), some[on].tolist()):
			off = near(v)[3]
			worst = max(worst, off / reach[f])
			if off > FAR * reach[f]:
				far[f] = True
	return far, worst


def sealed(places, normals, flat, which):
	# The triangles with each edge given the corners that lie along it: (places, normals, places on the sheet, patches, how many more there are)
	p, (n, q), of = seams.sealed(places, np.zeros(len(places), int), (normals, flat), SLACK)
	return p, n / np.linalg.norm(n, axis=2)[..., None], q, which[of], len(p) - len(places)


def whole(places, normals, flat, which, rows):
	# Triangles as a part again, and each corner's normal
	new = mesh.Part()
	points, face = np.unique(np.round(places.reshape(-1, 3), 6), axis=0, return_inverse=True)
	face = face.reshape(-1, 3)
	some = (face != np.roll(face, 1, 1)).all(1)      # none two of whose corners round to one
	face, flat, which, normals = face[some], flat[some], which[some], normals[some]
	new.vertices, new.faces, new.flat = [tuple(v) for v in points.tolist()], face.tolist(), list(flat)
	for i, field in enumerate(FIELDS):
		setattr(new, field, [rows[k][i] for k in which.tolist()])
	seen = set()
	for k, f in enumerate(new.faces):      # two on the same corners, back to back: the second on corners of its own
		if tuple(sorted(f)) in seen:
			new.faces[k] = list(range(len(new.vertices), len(new.vertices) + 3))
			new.vertices += [new.vertices[i] for i in f]
		seen.add(tuple(sorted(f)))
	return new, normals


def grid(places):
	# Places as one number each, to a fiftieth of a millimetre
	at = np.round(np.asarray(places, float).reshape(-1, 3) * 5e4).astype(np.int64) + 2**20 * 100
	return np.ascontiguousarray(at).view([("", np.int64)] * 3).reshape(-1)


def thinned(parts, bends=(), still=(), folder=None, tell=print, within=OFF):
	# {node: (its part in fewer faces, each corner's normal (T, 3, 3))}. bends: the nodes that bend under load. still: those
	# left in the faces they have. within: how far any surface may move, metres; no place moves more than FAR times that
	# Faces at a corner two nodes share stay as they are: where a door shuts, or a wing breaks, each side made simpler alone leaves a slit between them
	out = {}
	corners, many = np.unique(np.concatenate([np.unique(grid(part.vertices)) for part in parts.values() if part.vertices]), return_counts=True)
	met = corners[many > 1]
	with tempfile.TemporaryDirectory(dir=folder) as place, ThreadPoolExecutor(4) as pool:
		tool = Path(place) / "gltfpack"
		shutil.copy(fewer.TOOL, tool)

		def one(name):
			part = parts[name]
			p, flat, of, corner = soup(part)
			way = shaded(p, corner, of, np.isin(part.finishes, PANES)[of])
			patch, rows = kinds(part, p, flat, of, corner, name in bends)
			reach = np.full(len(p), within)
			island = np.unique(np.array([str(r[0]) for r in rows]), return_inverse=True)[1].reshape(-1)
			piece, asked = joined(corner), np.zeros(int(patch.max()) + 1)
			asked[patch] = reach
			keep = np.isin(grid(p), met).reshape(-1, 3).any(1) | (name in still)      # those left as they were, for the sheet's sake or the skin's
			most, least = np.zeros(island.max() + 1), np.full(island.max() + 1, np.inf)      # how far each island's own faces are stretched on it
			wide, narrow, area = stretched(p, flat)
			np.maximum.at(most, island[patch[area > SMALL]], wide[area > SMALL])
			np.minimum.at(least, island[patch[area > SMALL]], narrow[area > SMALL])
			for again in range(20):
				got, same = [(p[keep], way[keep], patch[keep])], np.flatnonzero(keep)
				for by in np.unique(reach):
					mine = np.flatnonzero((reach == by) & ~keep)
					got.append((p[mine], way[mine], patch[mine]) if len(mine) < 24 else fewer.fair(*fewer.run(tool, Path(place) / f"{name}-{by}", p[mine], way[mine], patch[mine], by)))
				q, n, which = (np.concatenate(v) for v in zip(*got))
				wide = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) > fewer.LEAST
				own = np.concatenate([same, np.full(len(q) - len(same), -1)])[wide]
				q, n, which = q[wide], n[wide] / np.linalg.norm(n[wide], axis=2)[..., None], which[wide]
				stood = spots(p, flat, patch, q, which, own)
				over, under, laps = lapped(flat, flat.reshape(-1, 2)[stood], island[patch], island[which])
				# and any whose corners lie round an edge of its sheet, or on another strip of it: its paint would smear
				wide, narrow, area = stretched(q, flat.reshape(-1, 2)[stood])
				smeared = np.flatnonzero((area > SMALL) & ((wide > SMEAR * most[island[which]]) | (narrow < least[island[which]] / SMEAR)))
				far, worst = strayed(p, corner, piece, reach, q, stood, asked[which])
				if not laps and not len(smeared) and not far.any():
					break
				over = np.union1d(over, smeared)
				# and those round the corners of each face that lies over another or moved too far, further out the longer it goes on: held too near, the next fold is beside it
				point = np.repeat(patch, 3) * (int(corner.max()) + 1) + corner.ravel()
				held = np.isin(point, point[stood[over]]).reshape(-1, 3).any(1)
				held[under] = True
				held |= far | np.isin(point, point[np.repeat(far, 3)]).reshape(-1, 3).any(1)
				for _ in range(again // 2):
					held = np.isin(point, point[np.repeat(held, 3)]).reshape(-1, 3).any(1)
				keep |= held
			else:
				raise RuntimeError(f"{name}: {laps} places on its sheets still lie under two faces, {len(smeared)} faces are smeared and {int(far.sum())} moved up to {worst:.1f} times as far as asked")
			if again:
				tell(f"{name}: {int(keep.sum())} of {len(p)} triangles left as they were, or its sheet would fold over or smear or its skin move too far, after {again + 1} goes", flush=True)
			return (*sealed(q, n, flat.reshape(-1, 2)[stood], which), rows)
		for name, (q, n, spot, which, cut_, rows) in zip(parts, pool.map(one, parts)):
			out[name] = whole(q, n, spot, which, rows)
			tell(f"{name}: {sum(len(f) - 2 for f in parts[name].faces)} triangles, {len(out[name][0].faces)} left, {cut_} of them to meet corner to corner", flush=True)
	return out
