# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds a ship's model from plain triangles without Blender: they are laid on sheets (the painted images), each a material of its own, their
# faces grouped into islands that lie nearly flat and packed; what no eye can reach is left out; each sheet is painted texel by texel, and the
# whole is written as glTF binary. numpy and Pillow; Blender only traces the occlusion (occlude.py). The Fujian's build uses it; most of it was first written for the Type 055 (type055/atlas.py, seen.py and build.py).
import collections
import hashlib
import json
import math
import os
import pickle
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

GAP = 2           # texels kept clear round an island
APART = 32        # and between two groups of them, so that neither runs into the other as the sheet is drawn up to 16 times smaller
PIXEL = 0.06      # metres: the pictures seen() looks at
DIRECTIONS = 168  # spread evenly over every bearing, from 50 degrees below the level to overhead
OFF = 0.05        # a face's points are looked for this far off it, so that it never hides itself
SMALL = 0.02      # square metres: a smaller face is kept without looking


class Soup:
	# Every triangle at rest: corners in the ship's axes, their normals, and by triangle its node, its paint, its sheet (or plain paint), how
	# far a smooth face's neighbours may turn from it (a cosine, 2 for a flat face) and the island it lies on
	def __init__(self):
		self.nodes = {}   # name: (parent, hinge)
		self.places = self.normals = None   # (T, 3, 3)
		self.node, self.paint, self.wears, self.smooth = [], [], [], []
		self.uv = self.island = None        # (T, 3, 2), in sheets' widths and heights, down from the top as glTF has it; (T,)


def digest(*pieces):
	h = hashlib.sha256()
	for p in pieces:
		p = p if isinstance(p, bytes) else json.dumps(p, sort_keys=True).encode()
		h.update(len(p).to_bytes(8, "little"))
		h.update(p)
	return h.hexdigest()[:24]


def kept(folder, name, key, make):
	# What `make` gives, from the cache when a build has seen the same inputs;
	# the latest of each name stays
	if not folder:
		return make()
	folder = Path(folder)
	folder.mkdir(parents=True, exist_ok=True)
	place = folder / f"{name}-{key}.pickle"
	if place.exists():
		print(f"{name}: from the cache", flush=True)
		return pickle.loads(place.read_bytes())
	out = make()
	partial = place.with_suffix(f".{os.getpid()}")
	partial.write_bytes(pickle.dumps(out, protocol=5))
	partial.replace(place)
	for old in sorted(folder.glob(f"{name}-*.pickle"), key=lambda p: p.stat().st_mtime)[:-2]:
		old.unlink()
	return out


def cut(corners, axis, station):
	# A triangle cut across at a station of an axis, its new corners the same
	# whichever of the two faces on an edge is cut
	side = corners[:, axis] - station
	if (side > -1e-6).all() or (side < 1e-6).all():
		return [corners]
	halves = ([], [])
	for i in range(3):
		a, b = corners[i], corners[(i + 1) % 3]
		p, q = side[i], side[(i + 1) % 3]
		for k, sign in enumerate((1, -1)):
			if p * sign > -1e-6:
				halves[k].append(a)
		if p * q < 0 and min(abs(p), abs(q)) > 1e-6:
			first, last = (a, b) if tuple(a) < tuple(b) else (b, a)
			middle = first + (last - first) * ((station - first[axis]) / (last[axis] - first[axis]))
			middle[axis] = station
			halves[0].append(middle)
			halves[1].append(middle)
	out = []
	for half in halves:
		out += [np.array([half[0], half[i], half[i + 1]]) for i in range(1, len(half) - 1)]
	return out


def welded(soup):
	# Each corner's place as a number, one for all that meet there
	flat = np.round(soup.places.reshape(-1, 3) * 1e4).astype(np.int64)
	_, index = np.unique(flat, axis=0, return_inverse=True)
	return index.reshape(-1, 3)


def flats(soup):
	# Every face's own normal, and its area
	p = soup.places
	n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	size = np.linalg.norm(n, axis=1)
	return n / np.maximum(size, 1e-14)[:, None], size / 2


def normals(soup):
	# Flat faces keep their own normal; a smooth one's corner takes the mean, by
	# the angle each has there, of the smooth faces of its node round it that turn no further from it than the lesser of their limits
	flat, _ = flats(soup)
	out = np.repeat(flat[:, None], 3, 1).reshape(-1, 3)
	number = {n: i for i, n in enumerate(soup.nodes)}
	part = np.array([number[n] for n in soup.node])
	spot = (welded(soup) * len(number) + part[:, None]).reshape(-1)
	p = soup.places
	turns = []
	for i in range(3):
		a, b = p[:, (i + 1) % 3] - p[:, i], p[:, (i + 2) % 3] - p[:, i]
		c = np.einsum("ij,ij->i", a, b) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-14)
		turns.append(np.arccos(np.clip(c, -1, 1)))
	turns = np.stack(turns, 1).reshape(-1)
	bend = np.repeat(np.array(soup.smooth, float), 3)
	corners = np.flatnonzero(bend < 1.5)
	corners = corners[np.argsort(spot[corners], kind="stable")]
	_, starts, counts = np.unique(spot[corners], return_index=True, return_counts=True)
	for size in np.unique(counts):
		if size == 1:
			continue
		groups = corners[starts[counts == size][:, None] + np.arange(size)]
		n, w = flat[groups // 3], turns[groups]
		near = np.einsum("gik,gjk->gij", n, n) > np.maximum(bend[groups][:, :, None], bend[groups][:, None])
		total = np.einsum("gij,gj,gjk->gik", near, w, n)
		out[groups] = total / np.maximum(np.linalg.norm(total, axis=2), 1e-14)[..., None]
	return out.reshape(-1, 3, 3)


def islands(soup, sheets, piece, flattest=math.cos(math.radians(50))):
	# An island's number for every triangle on a sheet, -1 for the plain ones:
	# from the largest face not yet taken, out over the edges it shares with
	# faces of its paint and piece, as far as they turn little from it
	corner = welded(soup).tolist()
	flat, size = flats(soup)
	edges = collections.defaultdict(list)
	for i, (a, b, c) in enumerate(corner):
		for edge in ((a, b), (b, c), (c, a)):
			edges[edge].append(i)
	beside = [[] for _ in corner]
	for (a, b), faces in edges.items():
		other = edges.get((b, a), ())
		if a < b and len(faces) == 1 and len(other) == 1:
			i, j = faces[0], other[0]
			if (soup.node[i], soup.paint[i]) == (soup.node[j], soup.paint[j]):
				beside[i].append(j)
				beside[j].append(i)
	out, count = np.full(len(corner), -1), 0
	for first in np.argsort(-np.round(size, 9), kind="stable").tolist():
		if out[first] >= 0 or soup.wears[first] not in sheets:
			continue
		out[first], left, way = count, [first], flat[first]
		while left:
			for j in beside[left.pop()]:
				if out[j] < 0 and piece[j] == piece[first] and flat[j] @ way > flattest:
					out[j] = count
					left.append(j)
		count += 1
	return out, count


def spread(soup, index, count):
	# Each island laid flat, turned to lie along whichever of its outline's longer
	# edges gives it the smallest box: its corners in metres from its own low
	# corner, and its size
	order = np.argsort(index, kind="stable")
	order = order[np.searchsorted(index[order], 0):]
	bounds = np.searchsorted(index[order], np.arange(count + 1))
	flat, size = flats(soup)
	corners, boxes = np.zeros((len(index), 3, 2)), np.zeros((count, 2))
	# an edge on the outline: no other face of the island runs back along it
	corner = welded(soup)
	ends = np.stack([corner, np.roll(corner, -1, 1)], -1)
	number = lambda a, b: (index[:, None].astype(np.int64) + 1) * (corner.max() + 1) ** 2 + a * (corner.max() + 1) + b
	inner = np.isin(number(ends[..., 0], ends[..., 1]), number(ends[..., 1], ends[..., 0]))
	for k in range(count):
		faces = order[bounds[k]:bounds[k + 1]]
		way = (flat[faces] * size[faces, None]).sum(0)
		p = soup.places[faces]
		way = way / np.linalg.norm(way)
		sides = (np.roll(p, -1, 1) - p)[~inner[faces]]
		if not len(sides):
			sides = (np.roll(p, -1, 1) - p).reshape(-1, 3)
		sides = sides - (sides @ way)[:, None] * way
		best = None
		for along in sides[np.argsort(-np.round((sides**2).sum(1), 9), kind="stable")[:6]]:
			along = along / max(np.linalg.norm(along), 1e-12)
			q = np.stack([p @ along, p @ np.cross(way, along)], -1)
			low, high = q.reshape(-1, 2).min(0), q.reshape(-1, 2).max(0)
			if best is None or (high - low).prod() < best[0] * 0.999:
				best = ((high - low).prod(), q - low, high - low)
		_, corners[faces], boxes[k] = best
	return corners, boxes


def skyline(boxes, size, start=0):
	# Large boxes [(w, h)] laid each where its top comes lowest, either way up:
	# [(x, y, turned)], or None if they do not fit, and the height they reach. They lie from `start` down
	line, out, top_ = [(0, start, size)], {}, start
	for k in sorted(range(len(boxes)), key=lambda k: (-max(boxes[k]), -min(boxes[k]), k)):
		best = None
		for turned in (False, True):
			w, h = boxes[k][::-1] if turned else boxes[k]
			for i, (x, _, _) in enumerate(line):
				if x + w > size:
					break
				top, left, j = 0, w, i
				while left > 0:
					top = max(top, line[j][1])
					left -= line[j][2]
					j += 1
				if top + h <= size and (best is None or (top + h, x) < best[:2]):
					best = (top + h, x, top, w, turned)
		if best is None:
			return None, size
		high, x, top, w, turned = best
		out[k], top_ = (x, top, turned), max(top_, high)
		fresh = [(a, y, min(wide, x - a)) for a, y, wide in line if a < x]
		fresh += [(max(a, x + w), y, a + wide - max(a, x + w)) for a, y, wide in line if a + wide > x + w]
		fresh = sorted(fresh + [(x, high, w)])
		line = [fresh[0]]
		for a, y, wide in fresh[1:]:
			if y == line[-1][1]:
				line[-1] = (line[-1][0], y, line[-1][2] + wide)
			else:
				line.append((a, y, wide))
	return [out[k] for k in range(len(boxes))], top_


def shelves(boxes, size, start):
	# Small boxes in rows, the tallest first, each laid on its long side
	turned = boxes[:, 1] > boxes[:, 0]
	wide, high = np.where(turned, boxes[:, 1], boxes[:, 0]), np.where(turned, boxes[:, 0], boxes[:, 1])
	order = np.lexsort((np.arange(len(boxes)), -wide, -high))
	spots, x, y, row = np.zeros((len(boxes), 2), int), 0, start, 0
	for k in order.tolist():
		if x + wide[k] > size:
			x, y, row = 0, y + row, 0
		if not row:
			row = int(high[k])
			if y + row > size:
				return None, turned
		spots[k] = x, y
		x += int(wide[k])
	return spots, turned


def place(boxes, share, size, group=None):
	# The islands' places in texels at the finest scale they fit: (N, 2) corners,
	# whether each is turned, and texels a metre. group: a number by island; those of one lie together, APART from the next's
	groups = [np.arange(len(boxes))] if group is None else [np.flatnonzero(group == g) for g in np.unique(group)]

	def laid(scale):
		need = boxes * (share * scale)[:, None]
		gap = np.where(need.min(1) < 3, 1, GAP)[:, None]
		texels = np.maximum(np.ceil(need), 1).astype(int) + 2 * gap
		if len(texels) and texels.max() > size:
			return None
		at, turned, start = np.zeros((len(boxes), 2), int), np.zeros(len(boxes), bool), 0
		for mine in groups:
			large = mine[texels[mine].max(1) > 96]
			spots, high = skyline([tuple(t) for t in texels[large].tolist()], size, start) if len(large) else ([], start)
			if spots is None:
				return None
			small = mine[texels[mine].max(1) <= 96]
			rows, over = shelves(texels[small], size, high)
			if rows is None:
				return None
			for k, (x, y, t) in zip(large, spots):
				at[k], turned[k] = (x, y), t
			at[small], turned[small] = rows, over
			start = max(high, int((rows[:, 1] + texels[small].min(1)).max()) if len(small) else 0) + APART
		return at + gap, turned, scale
	low, high = 0.0, size / math.sqrt(float((boxes.prod(1) * share**2).sum()) + 1e-9) * 1.05
	best = None
	while high - low > high * 0.004:
		middle = (low + high) / 2
		found = laid(middle)
		if found:
			low, best = middle, found
		else:
			high = middle
	return best


def raster(soup, name, size):   # size: (across, down)
	# The triangle each texel of a sheet shows at its middle, -1 for none; the
	# same with the texels a triangle only touches, so that a strip thinner than a
	# texel is painted all along; and how many texels two islands claim, or two
	# faces of one that folds over itself
	out, touched = np.full((size[1], size[0]), -1, np.int32), np.full((size[1], size[0]), -1, np.int32)
	faces = np.flatnonzero(np.array(soup.wears) == name)
	uv = soup.uv[faces] * np.array(size)
	low = np.maximum(np.floor(uv.min(1) - 0.5).astype(int), 0)
	high = np.minimum(np.ceil(uv.max(1) + 0.5).astype(int), np.array(size))
	twice = 0
	for t, (a, b, c), (x0, y0), (x1, y1) in zip(faces.tolist(), uv.tolist(), low.tolist(), high.tolist()):
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if abs(area) < 1e-12:
			continue
		x, y = np.arange(x0, x1) + 0.5, (np.arange(y0, y1) + 0.5)[:, None]
		u = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
		v = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
		inside = (u >= -1e-7) & (v >= -1e-7) & (u + v <= 1 + 1e-7)
		window, beside = out[y0:y1, x0:x1], touched[y0:y1, x0:x1]
		# how far each side's own measure runs from a texel's middle to its corner
		p, q, r = (0.499 * (abs(d[0] - e[0]) + abs(d[1] - e[1])) / abs(area) for d, e in ((a, c), (a, b), (b, c)))
		xs, ys = sorted((a[0], b[0], c[0])), sorted((a[1], b[1], c[1]))
		near = (u > -p) & (v > -q) & (u + v < 1 + r) & (x > xs[0] - 0.499) & (x < xs[2] + 0.499) & (y > ys[0] - 0.499) & (y < ys[2] + 0.499)
		beside[near & (beside < 0)] = t
		if inside.any():
			deep = (u > 1e-3) & (v > 1e-3) & (u + v < 1 - 1e-3)
			twice += int((deep & (window >= 0)).sum())
			window[inside & (window < 0)] = t
	# an island that covers no texel's middle takes the one it lies in
	seen = np.zeros(soup.island.max() + 1, bool)
	seen[soup.island[out[out >= 0]]] = True
	for t in faces[~seen[soup.island[faces]]].tolist():
		x, y = np.clip((soup.uv[t].mean(0) * np.array(size)).astype(int), 0, np.array(size) - 1)
		if out[y, x] < 0:
			out[y, x] = t
	return out, np.where(out < 0, touched, out), twice


def grown(index, steps=GAP + 1):
	# The texels round the islands filled from their edge, so that no smaller
	# picture made of the sheet brings another colour in
	out = index.copy()
	for _ in range(steps):
		before = out.copy()
		for to, of in (((slice(1, None), slice(None)), (slice(None, -1), slice(None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None))),
			((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(None), slice(None, -1)), (slice(None), slice(1, None)))):
			take = (out[to] < 0) & (before[of] >= 0)
			out[to][take] = before[of][take]
	return out


def filled(picture, bare):
	# The texels no island or its margin covers, given the paint nearest them, softer the further out. JPEG keeps a picture in blocks of 8 by 8
	# texels: a blank of another colour beside an island ripples into its paint, and comes in with every smaller picture made of the sheet
	level, known, levels = picture, ~bare, []
	while not known.all() and min(known.shape) > 1:
		high, wide = known.shape
		count = known.reshape(high // 2, 2, wide // 2, 2).sum((1, 3), dtype=np.uint8)
		total = np.where(known[..., None], level, 0).reshape(high // 2, 2, wide // 2, 2, 3).sum((1, 3), dtype=np.float32)
		levels.append((level, known))
		level, known = total / np.maximum(count, 1)[..., None], count > 0
	if not known.any():
		return picture
	level = level.copy() if level is picture else level
	level[~known] = level[known].mean(0)
	for finer, known in reversed(levels):
		rows, columns = np.nonzero(~known)
		for start in range(0, len(rows), 1 << 20):
			y, x = rows[start : start + (1 << 20)], columns[start : start + (1 << 20)]
			v, u = y >> 1, x >> 1
			down, across = np.clip(v + (y & 1) * 2 - 1, 0, len(level) - 1), np.clip(u + (x & 1) * 2 - 1, 0, level.shape[1] - 1)
			value = level[v, u] * 0.5 + level[down, u] * 0.25 + level[v, across] * 0.25
			finer[y, x] = value + 0.5 if finer.dtype == np.uint8 else value
		level = finer
	return picture


def lent(soup, index, middle, baked):
	# The occlusion of every texel painted: the bake reaches those whose middles lie on a face and leaves the rest black, so each of them
	# takes the mean of its neighbours on its island, from the baked ones outward
	height, width = index.shape
	out, bare = baked.astype(np.float32), middle < 0
	edge = np.zeros(index.shape, bool)
	edge[1:] |= bare[:-1]
	edge[:-1] |= bare[1:]
	edge[:, 1:] |= bare[:, :-1]
	edge[:, :-1] |= bare[:, 1:]
	known = ~bare & ~(edge & (baked == 0))
	y, x = np.nonzero((index >= 0) & ~known)
	mine = soup.island[index[y, x]]
	while len(y):
		total, count = np.zeros(len(y), np.float32), np.zeros(len(y), np.int8)
		for j, i in ((-1, 0), (1, 0), (0, -1), (0, 1)):
			v, u = np.clip(y + j, 0, height - 1), np.clip(x + i, 0, width - 1)
			good = known[v, u]
			good[good] = soup.island[index[v[good], u[good]]] == mine[good]
			total += np.where(good, out[v, u], 0)
			count += good
		done = count > 0
		if not done.any():
			break
		out[y[done], x[done]] = total[done] / count[done]
		known[y[done], x[done]] = True
		y, x, mine = y[~done], x[~done], mine[~done]
	# an island the bake never reached
	out[y, x] = np.median(baked[middle >= 0]) if len(y) else 0
	return (out + 0.5).astype(np.uint8)


def places(soup, index, size, rows):
	# What the texels of some rows of a sheet show: (rows, columns), the triangle,
	# the place on the ship and the normal there
	y, x = np.nonzero(index[rows] >= 0)
	y = y + rows.start
	t = index[y, x]
	a, b, c = (soup.uv[t, i] * np.array(size) for i in range(3))
	area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
	area = np.where(np.abs(area) < 1e-12, 1e-12, area)
	u = ((x + 0.5 - a[:, 0]) * (c[:, 1] - a[:, 1]) - (y + 0.5 - a[:, 1]) * (c[:, 0] - a[:, 0])) / area
	v = ((b[:, 0] - a[:, 0]) * (y + 0.5 - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x + 0.5 - a[:, 0])) / area
	u, v = np.clip(u, 0, 1), np.clip(v, 0, 1)
	over = np.maximum(u + v, 1)
	weight = np.stack([1 - (u + v) / over, u / over, v / over], 1)
	where = np.einsum("ti,tik->tk", weight, soup.places[t])
	normal = np.einsum("ti,tik->tk", weight, soup.normals[t])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-9)[:, None]
	return y, x, t, where, normal


def directions(count=DIRECTIONS):
	low = -math.sin(math.radians(50))
	out = []
	for i in range(count):
		y = low + (1 - low) * (i + 0.5) / count
		a = i * math.pi * (3 - math.sqrt(5))
		r = math.sqrt(1 - y * y)
		out.append((r * math.cos(a), y, r * math.sin(a)))
	return np.array(out)


def depths(corners, right, up, out):
	# The nearest thing's height toward the eye, over the ship seen from `out`
	q = np.stack([corners @ right, corners @ up], -1) / PIXEL
	low = np.floor(q.reshape(-1, 2).min(0)).astype(int) - 2
	q = q - low
	w, h = np.ceil(q.reshape(-1, 2).max(0)).astype(int) + 3
	near, d = np.full((h, w), -np.inf, np.float32), corners @ out
	first, last = np.floor(q.min(1)).astype(int), np.ceil(q.max(1)).astype(int) + 1
	for (a, b, c), (da, db, dc), (x0, y0), (x1, y1) in zip(q.tolist(), d.tolist(), first.tolist(), last.tolist()):
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if abs(area) < 1e-6:
			continue
		x, y = np.arange(x0, x1) + 0.5, (np.arange(y0, y1) + 0.5)[:, None]
		u = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
		v = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
		inside = (u >= 0) & (v >= 0) & (u + v <= 1)
		if inside.any():
			window = near[y0:y1, x0:x1]
			height = da + u * (db - da) + v * (dc - da)
			np.maximum(window, np.where(inside, height, -np.inf), out=window)
	return near, low


def looked(corners, normals, hiding, faced, ways, off=OFF):
	# Which faces show a point of theirs to any of these directions
	# (seven points a face: its middle, near its corners, and between them)
	weights = np.array([[1, 1, 1], [10, 1, 1], [1, 10, 1], [1, 1, 10], [6, 6, 1], [1, 6, 6], [6, 1, 6]], float)
	weights /= weights.sum(1)[:, None]
	points = np.einsum("wi,tik->twk", weights, corners) + normals[:, None] * off
	seen = np.zeros(len(corners), bool)
	for out in ways:
		right = np.cross((0, 1, 0), out)
		right /= np.linalg.norm(right)
		up = np.cross(out, right)
		near, low = depths(hiding[faced @ out > 0], right, up, out)
		faces = np.flatnonzero(~seen & (normals @ out > 0.03))
		p = points[faces]
		x, y = (np.floor(p @ way / PIXEL).astype(int) - l for way, l in ((right, low[0]), (up, low[1])))
		inside = (x >= 0) & (y >= 0) & (x < near.shape[1]) & (y < near.shape[0])
		held = near[np.clip(y, 0, near.shape[0] - 1), np.clip(x, 0, near.shape[1] - 1)]
		seen[faces[((p @ out >= held) | ~inside).any(1)]] = True
	return seen


def taken(soup, keep):
	# The model without the triangles not kept
	soup.places, soup.normals = soup.places[keep], soup.normals[keep]
	for name in [n for n in ("node", "paint", "wears", "smooth", "source") if hasattr(soup, n)]:
		setattr(soup, name, [v for v, k in zip(getattr(soup, name), keep.tolist()) if k])
	return soup


def seen(soup, asked, hiding, folder=None, workers=4):
	# Whether to keep each triangle: those `asked` (their numbers) only if one of their points shows from some side past those `hiding`
	corner, (flat, _), ways = welded(soup), flats(soup), directions()
	node, kids = soup.node, []
	with tempfile.TemporaryDirectory(dir=folder) as place_:
		for k in range(workers):
			kid = os.fork()
			if kid == 0:
				try:
					np.save(Path(place_) / f"{k}.npy", looked(soup.places[asked], flat[asked], soup.places[hiding], flat[hiding], ways[k::workers]))
					os._exit(0)
				finally:
					os._exit(1)
			kids.append(kid)
		if any([os.waitpid(kid, 0)[1] for kid in kids]):
			raise RuntimeError("a look at the ship failed")
		found = np.any([np.load(Path(place_) / f"{k}.npy") for k in range(workers)], 0)
	keep = np.ones(len(node), bool)
	keep[asked] = found
	# a hidden face beside one that is seen, in the same plane, stays: what the directions step over at the edge of an opening is no wider
	beside = {}
	for i in asked[found].tolist():
		for c in corner[i].tolist():
			beside.setdefault(c, []).append(i)
	for i in asked[~found].tolist():
		if any(flat[i] @ flat[j] > 0.999 and node[i] == node[j] for c in corner[i].tolist() for j in beside.get(c, ())):
			keep[i] = True
	return keep


def laid(corners, boxes, index, mine, faces, weight, size, group=None):
	# The corners of `faces`, which lie on the islands `mine`, on a square sheet `size` texels across at the finest scale they fit: their
	# places in sheets' widths, texels a metre, and the share of the sheet they cover. group: as place() has it, by island
	found = place(boxes[mine], weight[mine], size, None if group is None else group[mine])
	if found is None:
		raise ValueError("the islands fit the sheet at no scale")
	at, turned, scale = found
	k, number = scale * weight[mine], np.full(len(boxes), -1)
	number[mine] = np.arange(len(mine))
	i = number[index[faces]]
	# an island thinner than its texels lies across their middle
	need = boxes[mine] * k[:, None]
	wide = np.maximum(np.ceil(need), 1)
	q = corners[faces] * k[i][:, None, None] + (wide - need)[i][:, None] / 2
	over = turned[i]
	q[over] = np.stack([q[over][..., 1], wide[i][over][:, None, 0] - q[over][..., 0]], -1)
	return (q + at[i][:, None]) / size, scale, float(need.prod(1).sum()) / size**2


def occlusion(soup, sizes, moving, reach, samples=48, folder=None):
	# The key of, and a call that makes, the share of the sky each texel sees, 0..255 by sheet. moving: by triangle, whether it is on a part
	# that moves: those are looked at as they rest, everything else with them off, so that what one uncovers is not black
	names = list(sizes)
	number = {n: i for i, n in enumerate(names)}
	arrays = {"places": soup.places.astype(np.float32), "normals": soup.normals.astype(np.float32), "uv": soup.uv.astype(np.float32), "sheet": np.array([number.get(w, -1) for w in soup.wears]),
		"moving": np.asarray(moving, bool), "sizes": np.array([sizes[n] for n in names]), "reach": np.float64(reach), "samples": np.int64(samples)}
	script = Path(__file__).resolve().parent / "occlude.py"

	def bake():
		with tempfile.TemporaryDirectory(dir=folder) as place_:
			source, target = Path(place_) / "in.npz", Path(place_) / "out.npz"
			np.savez(source, **arrays)
			subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--", str(source), str(target)], check=True, stdout=subprocess.DEVNULL)
			made = np.load(target)
			return {n: made[f"s{i}"] for i, n in enumerate(names)}
	return digest(script.read_bytes(), *(np.asarray(arrays[k]).tobytes() for k in sorted(arrays))), bake


def painted(soup, name, size, texel, sky, brush, blank, fill=False):
	# One sheet's pictures: colour, and at half its size the surface (occlusion, roughness, metalness) and the relief as a normal map.
	# texel: by triangle the metres a texel covers. brush(rows, columns, triangles, places, normals, sky, texel) gives each texel's colour
	# (linear), roughness, metalness and relief (metres); blank is the colour, linear, where no island lies, unless fill gives it the paint nearest
	middle, index, twice = raster(soup, name, size)
	if twice > 8:   # (a texel or two where faces meet)
		print(f"warning: {name}: {twice} texels are claimed by two faces each, which show each other's paint", flush=True)
	index = grown(index)
	sky = lent(soup, index, middle, sky) if sky is not None else None
	del middle
	wide, high = size
	colour, surface = np.empty((high, wide, 3), np.uint8), np.empty((high, wide, 3), np.uint8)
	encode = lambda v: np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(np.maximum(v, 1e-9), 1 / 2.4) - 0.055)
	colour[:], surface[:] = encode(np.asarray(blank, float)) * 255 + 0.5, (255, 160, 0)
	height = np.zeros((high, wide), np.float32)
	for start in range(0, high, 128):
		y, x, t, where, normal = places(soup, index, size, slice(start, min(start + 128, high)))
		if len(t):
			light = sky[y, x].astype(np.float32) / 255 if sky is not None else np.ones(len(t), np.float32)
			c, rough, metal, relief = brush(y, x, t, where, normal, light, texel[t])
			colour[y, x] = encode(np.clip(c, 0, 1)) * 255 + 0.5
			surface[y, x] = np.stack([light, rough, metal], 1) * 255 + 0.5
			height[y, x] = relief
	if fill:
		colour, surface = filled(colour, index < 0), filled(surface, index < 0)
	# the slope of the relief between texels of one island, as glTF turns it: green up the picture
	halved = lambda image: (image.reshape(len(image) // 2, 2, wide // 2, 2, 3).mean((1, 3), dtype=np.float32) + 0.5).astype(np.uint8)
	bumps = np.empty((high // 2, wide // 2, 3), np.uint8)
	for start in range(0, high, 512):   # in bands, a row over each side
		rows = np.arange(start - 1, min(start + 512, high) + 1) % high
		band = index[rows]
		island, step, h = np.where(band >= 0, soup.island[band], -1), np.where(band >= 0, texel[band], 1).astype(np.float32), height[rows]
		normals = np.zeros((len(rows), wide, 3), np.float32)
		for axis in (0, 1):
			same = (np.roll(island, 1, axis) == island) & (np.roll(island, -1, axis) == island) & (island >= 0)
			slope = np.where(same, (np.roll(h, -1, axis) - np.roll(h, 1, axis)) / (2 * step), 0)
			normals[..., 1 - axis] = -slope if axis else slope
		normals = normals[1:-1]
		normals[..., 2] = 1
		normals /= np.linalg.norm(normals, axis=2)[..., None]
		bumps[start // 2 : (start + len(normals)) // 2] = halved(normals * 127.5 + 127.5)
	return colour, halved(surface), bumps


def pictures(soup, sizes, texel, sky, brushes, blank, folder, workers=2, quality=(93, 90, 94), fill=False):
	# Every sheet painted, `workers` at a time, as files: {name: (colour, surface, normal)}. brushes: by sheet a call that gives its brush
	out, running = {}, []
	for name in sizes:
		out[name] = tuple(Path(folder) / f"{name}{kind}.jpg" for kind in ("", "_surface", "_normal"))
		while len(running) >= workers:
			if os.waitpid(running.pop(0), 0)[1]:
				raise RuntimeError("a sheet failed to paint")
		kid = os.fork()
		if kid == 0:
			try:
				for picture, file, q in zip(painted(soup, name, sizes[name], texel, sky and sky[name], brushes[name](), blank, fill), out[name], quality):
					Image.fromarray(picture).save(file, "JPEG", quality=q, subsampling=0)
				os._exit(0)
			except BaseException:
				import traceback
				traceback.print_exc()
				os._exit(1)
		running.append(kid)
	if any([os.waitpid(kid, 0)[1] for kid in running]):
		raise RuntimeError("a sheet failed to paint")
	return out


def write(soup, pictures, path, name, plain, generator):
	# The model as glTF binary. pictures: by sheet the files of its colour, its surface (occlusion, roughness, metalness) and its relief as a
	# normal map; plain: by plain paint its colour (linear), roughness and metalness, and for a sheet the same where there are no pictures
	document = {"asset": {"version": "2.0", "generator": generator}, "scene": 0, "scenes": [{"name": name, "nodes": []}],
		"nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [{}]}
	data = bytearray()

	def view(raw, target=None):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
		data.extend(raw)
		return len(document["bufferViews"]) - 1

	def accessor(array, kind, target, bounds=False):
		component = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123}[array.dtype]
		entry = {"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind}
		if bounds:
			entry.update(min=array.min(0).tolist(), max=array.max(0).tolist())
		document["accessors"].append(entry)
		return len(document["accessors"]) - 1

	number = {}
	for sheet in sorted(set(soup.wears)):
		number[sheet] = len(document["materials"])
		if sheet not in pictures:
			tone, rough, metal = plain[sheet]
			document["materials"].append({"name": sheet, "pbrMetallicRoughness": {"baseColorFactor": [*(round(float(v), 4) for v in tone), 1.0], "metallicFactor": metal, "roughnessFactor": rough}})
			continue
		textures = []
		for kind, file in zip(("", "_surface", "_normal"), pictures[sheet]):
			document.setdefault("images", []).append({"name": f"{sheet}{kind}", "mimeType": "image/jpeg", "bufferView": view(Path(file).read_bytes())})
			document.setdefault("samplers", [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}])
			document.setdefault("textures", []).append({"sampler": 0, "source": len(document["images"]) - 1})
			textures.append(len(document["textures"]) - 1)
		document["materials"].append({"name": sheet, "pbrMetallicRoughness": {"baseColorTexture": {"index": textures[0]}, "metallicRoughnessTexture": {"index": textures[1]}},
			"occlusionTexture": {"index": textures[1]}, "normalTexture": {"index": textures[2]}})

	node, wears = np.array(soup.node), np.array(soup.wears)
	order = list(soup.nodes)
	for part in order:
		parent, hinge = soup.nodes[part]
		above = soup.nodes[parent][1] if parent else (0, 0, 0)
		entry = {"name": part}
		offset = [round(a - b, 6) for a, b in zip(hinge, above)]
		if any(offset):
			entry["translation"] = offset
		primitives = []
		for paint_ in sorted(set(wears[node == part])):
			mine = (node == part) & (wears == paint_)
			corners = np.concatenate([(soup.places[mine] - hinge).reshape(-1, 3), soup.normals[mine].reshape(-1, 3), soup.uv[mine].reshape(-1, 2)], 1).astype(np.float32)
			corners[:, 3:6] = np.round(corners[:, 3:6], 4)
			corners += 0.0   # no negative noughts
			points, index = np.unique(corners, axis=0, return_inverse=True)
			index = index.reshape(-1, 3)
			attributes = {"POSITION": accessor(points[:, :3].copy(), "VEC3", 34962, True), "NORMAL": accessor(_unit(points[:, 3:6]), "VEC3", 34962)}
			if paint_ in pictures:
				attributes["TEXCOORD_0"] = accessor(points[:, 6:].copy(), "VEC2", 34962)
			kind = np.uint16 if len(points) < 65536 else np.uint32
			primitives.append({"attributes": attributes, "indices": accessor(index.astype(kind).reshape(-1), "SCALAR", 34963), "material": number[paint_]})
		if primitives:
			entry["mesh"] = len(document["meshes"])
			document["meshes"].append({"name": part, "primitives": primitives})
		document["nodes"].append(entry)
	for i, part in enumerate(order):
		parent = soup.nodes[part][0]
		if parent:
			document["nodes"][order.index(parent)].setdefault("children", []).append(i)
		else:
			document["scenes"][0]["nodes"].append(i)
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	with open(path, "wb") as f:
		f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(head) + 8 + len(data)))
		f.write(struct.pack("<II", len(head), 0x4E4F534A) + head)
		f.write(struct.pack("<II", len(data), 0x004E4942))
		f.write(data)
	print(f"{path}: {len(soup.places)} triangles, {len(order)} nodes, {sum(len(m['primitives']) for m in document['meshes'])} primitives, {os.path.getsize(path) / 1e6:.1f} MB")


def _unit(v):
	return (v / np.maximum(np.linalg.norm(v, axis=1), 1e-9)[:, None]).astype(np.float32)
