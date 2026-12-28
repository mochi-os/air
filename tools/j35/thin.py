# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Fewer triangles for the same shape, and the shading of the shape before it was cut: ../fewer.py's simplifier run over
# the built parts before the sheets are laid. A face keeps its island and finish, an edge between two of them stays, and so
# does every open edge. After tools/j20/thin.py. numpy only; the simplifier runs sandboxed.
import collections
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

CREASE = 32.0        # degrees between two faces past which their edge is sharp, as build.py has it
OFF = 0.0002         # metres a surface may move: under a pixel from a foot away
DEEP = {"well": 0.0005, "duct": 0.0005, "burner": 0.0005}   # and what stands inside an opening, which nobody comes so near
BAND = 0.5           # metres of span no face of a part that bends under load reaches past, so that it bends with its neighbours
SETTLED = 0.0004     # metres from the uncut skin at which a face of the cut one is still that skin
FIELDS = ("islands", "finishes", "copies", "smooth")
SMEAR = 1.25         # times a face may be stretched on its sheet past the most any of its island's was, or squeezed past the least
SMALL = 1e-6         # m², a face too small for its stretch to show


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
	return mesh.ears([(float(p @ u), float(p @ v)) for p in corners - corners[0]])


def soup(part):
	# A part's faces as triangles: (corners (T, 3, 3), their places on the sheet (T, 3, 2), each one's face, its corners' numbers)
	v, tri, flat, of = np.array(part.vertices, float), [], [], []
	for k, (f, q) in enumerate(zip(part.faces, part.flat)):
		for t in cut(v[f]) if len(f) > 3 else ((0, 1, 2),):
			tri.append([f[i] for i in t])
			flat.append([q[i] for i in t])
			of.append(k)
	tri = np.array(tri)
	return v[tri], np.array(flat, float), np.array(of), mesh.welded(part)[tri]


def facing(places):
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	return way / np.maximum(np.linalg.norm(way, axis=1), 1e-15)[:, None]


def shaded(places, corner, of, smooth):
	# Each corner's normal: the mean of the faces round it, by their angles there, as far as the first sharp edge either way.
	# of: the face each triangle was cut from, which faces one way however its triangles lean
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
	soft = (up[i] != up[j]) & ((of[f] == of[g]) | smooth[f] & smooth[g] & ((way[f] * way[g]).sum(1) > np.cos(np.radians(CREASE))))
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


def settled(places, normals, names, whole):
	# The corners that lie on the skin before anything was cut in it, given that skin's own shading there.
	# whole: the same three of it
	way, least = facing(places), np.cos(np.radians(CREASE))
	# a corner of the uncut skin: the shading there that lies nearest the face's own
	_, spot = np.unique(np.round(np.concatenate([whole[0].reshape(-1, 3), places.reshape(-1, 3)]), 6), axis=0, return_inverse=True)
	theirs, mine = np.split(spot.reshape(-1), [whole[0].size // 3])
	order = np.argsort(theirs, kind="stable")
	first, last = (np.searchsorted(theirs[order], mine, side) for side in ("left", "right"))
	best, value = np.full(len(mine), -1.0), np.zeros((len(mine), 3))
	for k in range(int((last - first).max(initial=0))):
		some = np.flatnonzero(first + k < last)
		n = whole[1].reshape(-1, 3)[order[first[some] + k]]
		near = (n * np.repeat(way, 3, 0)[some]).sum(1)
		some, n, near = (v[near > best[some]] for v in (some, n, near))
		best[some], value[some] = near, n
	known = (last > first).reshape(-1, 3)
	good = (best > least).reshape(-1, 3)
	normals[good] = value.reshape(-1, 3, 3)[good]
	home, count = {}, int(good.sum())
	for k, name in enumerate(whole[2]):
		home.setdefault(name, []).append(k)
	at = {}
	for k, name in enumerate(names):
		if name in home and not known[k].all():      # a corner a cut added
			at.setdefault(name, []).append(k)
	for name, mine in at.items():
		mine, theirs = np.array(mine), np.array(home[name])
		t, n = whole[0][theirs], whole[1][theirs]
		side = facing(t)
		points, which = np.unique(np.round(places[mine].reshape(-1, 3), 7), axis=0, return_inverse=True)
		which = which.reshape(-1, 3)
		best, value, face = np.full(len(points), np.inf), np.zeros((len(points), 3)), np.zeros((len(points), 3))
		e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
		d11, d12, d22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
		size = d11 * d22 - d12**2
		good = size > 1e-20
		t, n, side, e1, e2, d11, d12, d22, size = (v[good] for v in (t, n, side, e1, e2, d11, d12, d22, size))
		if not len(t):
			continue
		for some in np.array_split(np.arange(len(points)), len(points) * len(t) // 4000000 + 1):
			q = points[some][:, None] - t[None, :, 0]
			q1, q2 = np.einsum("ijk,jk->ij", q, e1), np.einsum("ijk,jk->ij", q, e2)
			u, w = (d22 * q1 - d12 * q2) / size, (d11 * q2 - d12 * q1) / size
			out = np.maximum(np.maximum(-u, -w), np.maximum(u + w - 1, 0)) * np.sqrt(np.maximum(d11, d22))
			off = np.abs(np.einsum("ijk,jk->ij", q, side)) + out
			k = off.argmin(1)
			r = np.arange(len(some))
			u, w = np.clip(u[r, k], 0, 1), np.clip(w[r, k], 0, 1)
			best[some], face[some] = off[r, k], side[k]
			value[some] = n[k, 0] * (1 - u - w)[:, None] + n[k, 1] * u[:, None] + n[k, 2] * w[:, None]
		value /= np.maximum(np.linalg.norm(value, axis=1), 1e-9)[:, None]
		good = ~known[mine] & (best[which] < SETTLED) & (np.einsum("ijk,ik->ij", value[which], way[mine]) > least)
		new = normals[mine]
		new[good] = value[which][good]
		normals[mine] = new
		count += int(good.sum())
	return count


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


def spots(before, patch, after, which):
	# Which corner before, by number, each corner left is: one of its patch that stood in the same place
	table = {}
	grid = 1e-4
	for i, key in enumerate(zip(np.repeat(patch, 3).tolist(), *np.floor(before.reshape(-1, 3) / grid).astype(np.int64).T.tolist())):
		table[key] = i
	p, k = after.reshape(-1, 3), np.repeat(which, 3).tolist()
	out, left = np.zeros(len(p), int), np.arange(len(p))
	for step in np.stack(np.meshgrid((0, -3e-6, 3e-6), (0, -3e-6, 3e-6), (0, -3e-6, 3e-6), indexing="ij"), -1).reshape(-1, 3):
		cell, still = np.floor((p[left] + step) / grid).astype(np.int64).tolist(), []
		for i, c in zip(left.tolist(), cell):
			spot = table.get((k[i], *c))
			if spot is None:
				still.append(i)
			else:
				out[i] = spot
		left = np.array(still, int)
		if not len(left):
			return out.reshape(-1, 3)
	raise RuntimeError(f"{len(left)} corners stand where none stood before")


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
	# How far each triangle is stretched on its sheet, the most and the least of any direction, and its area, m² (after j15t's)
	u, w = places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]
	long = np.maximum(np.linalg.norm(u, axis=1), 1e-12)[:, None]
	along = (w * u / long).sum(1)[:, None]
	high = np.maximum(np.linalg.norm(w - along * u / long, axis=1), 1e-9)[:, None]
	a = (flat[:, 1] - flat[:, 0]) / long
	s = np.linalg.svd(np.stack([a, (flat[:, 2] - flat[:, 0] - along * a) / high], 2), compute_uv=False)
	return s[:, 0], s[:, 1], (long * high)[:, 0] / 2


def knit(part, normals, rounds=12):
	# A face left out because its corners stand in a line leaves one of them on its neighbour's edge, where pinholes show between
	# the two: the neighbour is split there. Its sheet, its shading and its shape stay as they were
	at, face = np.array(part.vertices, float), np.array(part.faces)
	flat, rows = np.array(part.flat, float).reshape(-1, 3, 2), np.arange(len(face))
	for _ in range(rounds):
		_, spot = np.unique(np.round(at, 5), axis=0, return_inverse=True)
		spot = spot.reshape(-1)
		ends = np.stack([spot[face], np.roll(spot[face], -1, 1)], -1)      # by triangle and side
		_, of, count = np.unique(np.sort(ends.reshape(-1, 2), 1), axis=0, return_inverse=True, return_counts=True)
		free = np.flatnonzero((count[of.reshape(-1)] == 1) & (ends[..., 0] != ends[..., 1]).ravel())
		_, one = np.unique(spot[face.ravel()[free]], return_index=True)      # every free edge's start, once a place
		rim = face.ravel()[free][one]
		rim = rim[np.argsort(at[rim, 0], kind="stable")]
		split, more = {}, []
		for k, side in zip((free // 3).tolist(), (free % 3).tolist()):
			if k in split:
				continue
			a, b, c = (at[face[k, (side + i) % 3]] for i in range(3))
			low, high = np.searchsorted(at[rim, 0], [min(a[0], b[0]) - 2e-5, max(a[0], b[0]) + 2e-5])
			along = ((at[rim[low:high]] - a) @ (b - a)) / ((b - a) @ (b - a))
			gap = np.linalg.norm(at[rim[low:high]] - a - along[:, None] * (b - a), axis=1)
			on = np.flatnonzero((gap < 2e-5) & (along * np.linalg.norm(b - a) > 2e-5) & ((1 - along) * np.linalg.norm(b - a) > 2e-5))
			if len(on):
				split[k] = side, sorted(zip(along[on].tolist(), rim[low:high][on].tolist()))
		if not split:
			break
		for k, (side, stops) in split.items():
			i, j, o = side, (side + 1) % 3, (side + 2) % 3
			mix = lambda v, share: v[i] + (v[j] - v[i]) * share
			line = [(face[k, i], flat[k, i], normals[k, i])] + [(m, mix(flat[k], t), mix(normals[k], t)) for t, m in stops] + [(face[k, j], flat[k, j], normals[k, j])]
			more += [(k, *([x[f] for x in (u, w, (face[k, o], flat[k, o], normals[k, o]))] for f in range(3))) for u, w in zip(line, line[1:])]
		stay = np.ones(len(face), bool)
		stay[list(split)] = False
		source = np.array([m[0] for m in more])
		face, flat = np.concatenate([face[stay], np.array([m[1] for m in more])]), np.concatenate([flat[stay], np.array([m[2] for m in more])])
		new = np.array([m[3] for m in more])
		normals = np.concatenate([normals[stay], new / np.linalg.norm(new, axis=2)[..., None]])
		rows = np.concatenate([rows[stay], rows[source]])
	out = mesh.Part()
	out.vertices, out.faces, out.flat = part.vertices, face.tolist(), list(flat)
	for field in FIELDS:
		setattr(out, field, [getattr(part, field)[k] for k in rows.tolist()])
	return out, normals


def thinned(parts, bends=(), whole=None, folder=None, off=OFF, leave=(), tell=print):
	# {node: (its part in fewer faces, each corner's normal (T, 3, 3))}, but for the nodes left alone, which come back as they
	# were with no normals. bends: the nodes that bend under load; whole: the parts before anything was cut in them
	out, skins = {}, {}
	for name, part in (whole or {}).items():
		if getattr(part, "shut", {}):
			continue
		p, _, of, corner = soup(part)
		skins[name] = (p, shaded(p, corner, of, np.array(part.smooth)[of]), [part.islands[k] for k in of])
	if skins:
		skin = tuple(np.concatenate([v[i] for v in skins.values()]) for i in (0, 1)) + (sum((v[2] for v in skins.values()), []),)
	with tempfile.TemporaryDirectory(dir=folder) as place, ThreadPoolExecutor(4) as pool:
		tool = Path(place) / "gltfpack"
		shutil.copy(fewer.TOOL, tool)

		def one(name):
			part = parts[name]
			if getattr(part, "shut", {}) or name in leave:
				return part, None
			p, flat, of, corner = soup(part)
			way = shaded(p, corner, of, np.array(part.smooth)[of])
			if skins:
				settled(p, way, [part.islands[k] for k in of], skin)
			# a face whose corners stand in a line carries the shading past it, but shows nothing and faces nowhere
			wide = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > fewer.LEAST
			p, flat, of, corner, way = (v[wide] for v in (p, flat, of, corner, way))
			patch, rows = kinds(part, p, flat, of, corner, name in bends)
			reach = np.array([DEEP.get(part.finishes[k], off) if off == OFF else off for k in range(len(part.faces))])[of]
			island = np.unique(np.array([str(r[0]) for r in rows]), return_inverse=True)[1].reshape(-1)
			keep = np.zeros(len(p), bool)      # those left as they were, for the sheet's sake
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
				stood = spots(p, patch, q, which)
				stood[own >= 0] = own[own >= 0, None] * 3 + np.arange(3)
				over, under, laps = lapped(flat, flat.reshape(-1, 2)[stood], island[patch], island[which])
				# and any whose corners lie round an edge of its sheet, or on another strip of it: its paint would smear
				wide, narrow, area = stretched(q, flat.reshape(-1, 2)[stood])
				smeared = np.flatnonzero((area > SMALL) & ((wide > SMEAR * most[island[which]]) | (narrow < least[island[which]] / SMEAR)))
				if not laps and not len(smeared):
					break
				over = np.union1d(over, smeared)
				# and those round the corners of each face that lies over another, further out the longer it goes on: held too near, the next fold is beside it
				point = np.repeat(patch, 3) * (int(corner.max()) + 1) + corner.ravel()
				held = np.isin(point, point[stood[over]]).reshape(-1, 3).any(1)
				held[under] = True
				for _ in range(again // 2):
					held = np.isin(point, point[np.repeat(held, 3)]).reshape(-1, 3).any(1)
				keep |= held
			else:
				raise RuntimeError(f"{name}: {laps} places on its sheets still lie under two faces, and {len(smeared)} faces are smeared")
			if again:
				tell(f"{name}: {int(keep.sum())} of {len(p)} triangles left as they were, or its sheet would fold over or smear, after {again + 1} goes", flush=True)
			new = mesh.Part()
			points, face = np.unique(np.round(q.reshape(-1, 3), 6), axis=0, return_inverse=True)
			new.vertices, new.faces = [tuple(v) for v in points.tolist()], face.reshape(-1, 3).tolist()
			new.flat = list(flat.reshape(-1, 2)[stood])
			for i, field in enumerate(FIELDS):
				setattr(new, field, [rows[k][i] for k in which.tolist()])
			seen = set()
			for k, f in enumerate(new.faces):      # two on the same corners, back to back: the second on corners of its own
				if tuple(sorted(f)) in seen:
					new.faces[k] = list(range(len(new.vertices), len(new.vertices) + 3))
					new.vertices += [new.vertices[i] for i in f]
				seen.add(tuple(sorted(f)))
			return knit(new, n)
		for name, made in zip(parts, pool.map(one, parts)):
			out[name] = made
			before, after = (sum(len(f) - 2 for f in v.faces) for v in (parts[name], made[0]))
			tell(f"{name}: {before} triangles, {after} left", flush=True)
	return out
