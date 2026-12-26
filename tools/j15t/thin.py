# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Fewer triangles for the same shape, and the shading of the shape before it was cut: ../fewer.py's simplifier run over
# the built parts before the sheets are laid. A face keeps its island and finish, an edge between two of them stays, and so
# does every open edge. numpy only; the simplifier runs sandboxed. After the J-20's.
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

CREASE = 32.0        # degrees between two faces past which their edge is sharp, as build.py has it
OFF = 0.0005         # metres a surface may move: under a pixel from two metres away
NEAR = 0.0002        # and what the pilot has before him: under one from a foot
CLOSE = ("canopy", "cockpit", "pilot", "sensor")
FRAMES = ("frame", "sash", "glass", "windscreen", "combiner", "ledge", "deck", "trim")      # the same, on whatever node
SMEAR = 1.25         # times a face may be stretched on its sheet past the most any of its island's was
SMALL = 1e-6         # m², a face too small for its stretch to show
FIELDS = ("islands", "finishes", "copies", "smooth")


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
	return mesh.ears("a face", [(float(p @ u), float(p @ v)) for p in corners - corners[0]])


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
	return v[tri], flat, of, mesh.welded(part)[tri]


def shaded(places, corner, of):
	# Each corner's normal: the mean of the faces round it, by their angles there, as far as the first sharp edge either way.
	# of: the face each triangle was cut from. As Blender has it (set_sharp_from_angle), a face faces one way, however its
	# triangles lean, it is smooth across the cut between them, and one marked flat is as smooth as the rest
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
	soft = (up[i] != up[j]) & ((of[f] == of[g]) | ((way[f] * way[g]).sum(1) > np.cos(np.radians(CREASE))))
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


def kinds(part, flat, of, corner):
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
	wide = (high - low)[place.reshape(-1)].reshape(-1, 3, 2).max(1) > 20      # 2 mm apart on the sheet, one place on the part
	half = np.zeros(len(kind), int)
	for k in np.unique(kind[wide.any(1)]):
		mine = kind == k
		axis = 0 if wide[mine, 0].any() else 1
		m = flat[mine][..., axis]
		half[mine] = m.mean(1) > (m.min() + m.max()) / 2
	_, first, patch = np.unique(np.stack([kind, half], 1), axis=0, return_index=True, return_inverse=True)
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


def thinned(parts, folder=None, tell=print, within=None):
	# {node: (its part in fewer faces, each corner's normal (T, 3, 3))}, but for the nozzles, whose faces have a second shape:
	# they come back as they were with no normals. within: how far any surface may move, metres, in place of OFF and NEAR
	out = {}
	with tempfile.TemporaryDirectory(dir=folder) as place, ThreadPoolExecutor(4) as pool:
		tool = Path(place) / "gltfpack"
		shutil.copy(fewer.TOOL, tool)

		def one(name):
			part = parts[name]
			if getattr(part, "shut", {}):
				return part, None
			p, flat, of, corner = soup(part)
			way = shaded(p, corner, of)
			patch, rows = kinds(part, flat, of, corner)
			reach = np.array([within or (NEAR if name.startswith(CLOSE) or f in FRAMES else OFF) for f in part.finishes])[of]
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
				stood = spots(p, flat, patch, q, which, own)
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
			return new, n
		for name, made in zip(parts, pool.map(one, parts)):
			out[name] = made
			before, after = (sum(len(f) - 2 for f in v.faces) for v in (parts[name], made[0]))
			tell(f"{name}: {before} triangles, {after} left", flush=True)
	return out
