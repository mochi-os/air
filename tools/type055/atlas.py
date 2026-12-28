# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ship's triangles, gathered from every node, and their places on the
# sheets (the painted images): each sheet a material of its own, its faces
# grouped into islands that lie nearly flat, and packed. numpy only: Blender is
# asked for the occlusion alone (occlude.py).
import collections
import math

import numpy as np

import below
import parts
import shape
import ship

# The sheets and how many texels across each is
# (marks holds what identifies the ship, and nothing else does: another of her class differs by that one picture)
SHEETS = {"hull": 4096, "deck": 4096, "house": 4096, "fittings": 4096, "mounts": 4096, "marks": 2048}
MARKED = ship.L["marked"]
# The paints drawn in one plain colour, a material each: thin bars and cords, glass and lamps
PLAIN = ("glass", "lights", "net", "rail")
# The large parts are cut along a grid, so that what lies under something else can go
# (thin.py), and their islands end at some of its lines, so that none is longer than a sheet
GRID = {"decks": 1.5, "house": 2.0, "fittings": 2.0}   # metres
LONG = ("hull", "decks", "house", "appendages")
CUTS = (-60.0, -30.0, 0.0, 30.0, 60.0)
WATER = -0.4   # under this the hull is drawn coarser
# Round each column of draught figures, a plate drawn finer: [axis across it, its middle, whether it is her stern's]
COLUMNS = [(0, ship.L["draught"]["bow"][0], False), (0, ship.L["draught"]["middle"][0], False), (2, ship.L["draught"]["stern"][0], True)]
PLATE, FINE = (0.15, -0.12, 1.78), 4   # its half-width, foot and head in metres, and how many times finer
# How far an island's faces may turn from its first and largest, and a smooth face's neighbours from it
FLAT, SMOOTH = math.cos(math.radians(50)), math.cos(math.radians(42))
GAP = 2       # texels kept clear round an island
FOLD = 1e-3   # metres two faces of an island may lie over each other once it is flat, and pass as meeting along an edge
PATTERNS = ("cell_lid_",)   # the lid the engine copies


class Soup:
	# Every triangle of the ship at rest: corners in the ship's axes, their
	# normals, and by triangle its node, its paint, its sheet (or plain paint)
	# and the island it lies on
	def __init__(self):
		self.nodes = {}   # name: (parent, hinge)
		self.places = None   # (T, 3, 3)
		self.normals = None  # (T, 3, 3)
		self.node, self.paint, self.wears, self.smooth = [], [], [], []
		self.level = []      # the normal of the plate each was split from
		self.uv = None       # (T, 3, 2), in sheets' widths, down from the top as glTF has it


def marked(node, paint, corners):
	# Whether a triangle lies where the marks that identify a ship are painted, or on what each ship paints her own way
	if paint == "bolster":
		return True
	place, across = {("hull", "grey"): ("bow", 1), ("decks", "deck"): ("deck", 2)}.get((node, paint), (None, 0))
	if not place or (place == "deck" and np.abs(corners[:, 1] - ship.L["decks"]["flight"]).max() > 0.15):
		return False
	return all((corners[:, axis] > low - 1e-6).all() and (corners[:, axis] < high + 1e-6).all() for axis, (low, high) in zip((0, across), MARKED[place]))


def wears(node, paint):
	# The sheet a face lies on, or the plain paint's own name
	if node == "nets":
		return "net" if paint == "net" else "rail"
	if paint in PLAIN:
		return paint
	if node in ("hull", "appendages") or node.startswith(below.MOVING):
		return "hull"
	if paint == "deck":
		return "deck"
	if node in ("house", "decks"):
		return "house"
	return "fittings" if node in ("fittings", "lids", "cell_lid_strike") else "mounts"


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


def broad(points, triangles, step):
	# Which triangles belong to a solid that has one longer than a step: a solid is
	# cut whole or not at all, so that no edge is cut on one of its faces only
	_, at = np.unique(np.round(points * 1e4).astype(np.int64), axis=0, return_inverse=True)
	corner = at.reshape(-1)[triangles]
	head = np.arange(corner.max() + 1)
	while True:
		low = head[corner].min(1)
		after = head.copy()
		for i in range(3):
			np.minimum.at(after, corner[:, i], low)
		after = after[after]
		if (after == head).all():
			break
		head = after
	p = points[triangles]
	large = (p.max(1) - p.min(1)).max(1) > step
	return np.isin(head[corner[:, 0]], np.unique(head[corner[large, 0]]))


def lines(name, corners, solid=True):
	# Where a part's triangle is cut: (axis, station)
	low, high = corners.min(0), corners.max(0)
	out = [(0, s) for s in CUTS if low[0] < s < high[0]] if name in LONG else []
	if name in ("hull", "appendages") and low[1] < WATER < high[1]:
		out.append((1, WATER))
	if name == "hull":
		half, foot, head = PLATE
		out += [(1, y) for y in (foot, head, *MARKED["bow"][1]) if low[1] < y < high[1]] + [(0, x) for x in MARKED["bow"][0] if low[0] < x < high[0]]
		for axis, middle, astern in COLUMNS:
			if not astern or high[0] < -86.9:
				out += [(axis, s) for s in (middle - half, middle + half) if low[axis] < s < high[axis]]
	step = GRID.get(name)
	if step and solid:
		for axis in range(3):
			out += [(axis, k * step) for k in range(math.ceil((low[axis] + 1e-6) / step), math.floor((high[axis] - 1e-6) / step) + 1)]
	return out


def gather(made=None):
	soup, places = Soup(), []
	for name, (mesh, parent, hinge) in (made or parts.parts()).items():
		soup.nodes[name] = (parent, tuple(float(v) for v in (hinge if hinge is not None else (0, 0, 0))))
		if mesh is None:
			continue
		points = np.array(mesh.points)
		triangles, faces, levels = [], [], []
		for k, face in enumerate(mesh.faces):
			q = points[list(face)]
			way = np.cross(q - q[0], np.roll(q, -1, 0) - q[0]).sum(0)
			levels.append(way / max(np.linalg.norm(way), 1e-14))
			for t in shape.split(q):
				triangles.append([face[i] for i in t])
				faces.append(k)
		solid = broad(points, np.array(triangles), GRID[name]) if name == "fittings" else [True] * len(faces)
		for t, k, whole in zip(triangles, faces, solid):
			pieces = [points[t]]
			for axis, station in lines(name, pieces[0], whole):
				pieces = [q for p in pieces for q in cut(p, axis, station)]
			for piece in pieces:
				places.append(piece)
				soup.node.append(name)
				soup.paint.append(mesh.paints[k])
				soup.smooth.append(mesh.smooth[k])
				soup.wears.append("marks" if marked(name, mesh.paints[k], piece) else wears(name, mesh.paints[k]))
				soup.level.append(levels[k])
	# a grid line that meets a face within rounding of its corner leaves a sliver
	# with two corners alike, once written in 32 bits: it covers nothing
	soup.places = np.array(places)
	near = soup.places.astype(np.float32).astype(float)
	real = np.linalg.norm(np.cross(near[:, 1] - near[:, 0], near[:, 2] - near[:, 0]), axis=1) > 2e-9
	soup.places = soup.places[real]
	for name in ("node", "paint", "smooth", "wears", "level"):
		setattr(soup, name, [v for v, kept in zip(getattr(soup, name), real) if kept])
	soup.normals = _normals(soup)
	return soup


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


def _normals(soup):
	# Flat faces keep their plate's normal, one for all its triangles where its
	# corners lie a hair off one plane; a smooth one's corner takes the mean, by
	# the angle each has there, of the smooth faces of its node round it that turn little from it
	flat, _ = flats(soup)
	level = np.array(soup.level)
	out = np.repeat(np.where((flat * level).sum(1)[:, None] > 0.999, level, flat)[:, None], 3, 1).reshape(-1, 3)
	number = {n: i for i, n in enumerate(soup.nodes)}
	part = np.array([number[n] for n in soup.node])
	# her knuckle is a crease all along, however little her side turns there
	middle = soup.places.mean(1)
	over = np.flatnonzero((part == number["hull"]) & (middle[:, 1] > 3) & np.array(soup.smooth, bool))
	knuckle = np.array([ship.KNUCKLE(min(max(x, -89.05), 90))[0] for x in middle[over, 0]])
	part[over[middle[over, 1] > knuckle]] = len(number)
	spot = (welded(soup) * (len(number) + 1) + part[:, None]).reshape(-1)
	p = soup.places
	turns = []
	for i in range(3):
		a, b = p[:, (i + 1) % 3] - p[:, i], p[:, (i + 2) % 3] - p[:, i]
		c = np.einsum("ij,ij->i", a, b) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-14)
		turns.append(np.arccos(np.clip(c, -1, 1)))
	turns = np.stack(turns, 1).reshape(-1)
	corners = np.flatnonzero(np.repeat(np.array(soup.smooth, bool), 3))
	corners = corners[np.argsort(spot[corners], kind="stable")]
	_, starts, counts = np.unique(spot[corners], return_index=True, return_counts=True)
	for size in np.unique(counts):
		if size == 1:
			continue
		groups = corners[starts[counts == size][:, None] + np.arange(size)]
		n, w = flat[groups // 3], turns[groups]
		near = np.einsum("gik,gjk->gij", n, n) > SMOOTH
		total = np.einsum("gij,gj,gjk->gik", near, w, n)
		out[groups] = total / np.maximum(np.linalg.norm(total, axis=2), 1e-14)[..., None]
	return out.reshape(-1, 3, 3)


def places_high(soup):
	return soup.places[:, :, 1].max(1)


def taken(soup, keep):
	# The ship without the triangles not kept
	for name in ("places", "normals"):
		setattr(soup, name, getattr(soup, name)[keep])
	for name in ("node", "paint", "wears", "smooth", "level"):
		if hasattr(soup, name):
			setattr(soup, name, [v for v, k in zip(getattr(soup, name), keep.tolist()) if k])
	return soup


def plates(soup):
	# The number of the draught figures' plate each triangle lies in, from 1, or 0
	half, foot, head = PLATE
	p, out = soup.places, np.zeros(len(soup.places), int)
	level = (np.array(soup.node) == "hull") & (p[..., 1].min(1) > foot - 1e-3) & (p[..., 1].max(1) < head + 1e-3)
	for k, (axis, middle, astern) in enumerate(COLUMNS):
		mine = level & (np.abs(p[..., axis] - middle).max(1) < half + 1e-3) & ((p[..., 0].max(1) < -86.9) == astern)
		out[mine] = 1 + k
	return out


def pieces(soup):
	# The number of the stretch of the ship each triangle lies in, which no island reaches out of: between two of the cuts
	# along her, above or under water, on a plate of draught figures or off it, and on the marks' sheet or not
	out = np.zeros(len(soup.places), int)
	for station in CUTS:
		out += soup.places[:, :, 0].mean(1) > station
	out[~np.isin(soup.node, LONG)] = 0
	out = (out * 2 + (places_high(soup) < WATER + 1e-3)) * (len(COLUMNS) + 1) + plates(soup)
	return out * 2 + (np.array(soup.wears) == "marks")


def flattened(p, way):
	# Corners laid flat along `way`
	along = np.cross(way, np.eye(3)[np.abs(way).argmin()])
	along = along / np.linalg.norm(along)
	return np.stack([p @ along, p @ np.cross(way, along)], -1)


def shared(one, other):
	# Whether each flat triangle of `one` lies over its fellow in `other`, by more than FOLD whichever way it is pushed off
	out = (np.minimum(one.max(1), other.max(1)) - np.maximum(one.min(1), other.min(1)) > FOLD).all(1)
	for sides in (one, other):
		edge = np.roll(sides, -1, 1) - sides
		across = np.stack([-edge[..., 1], edge[..., 0]], -1)
		across = across / np.maximum(np.linalg.norm(across, axis=2), 1e-12)[..., None]
		a, b = np.einsum("pkc,pvc->pkv", across, one), np.einsum("pkc,pvc->pkv", across, other)
		out &= (np.minimum(a.max(2), b.max(2)) - np.maximum(a.min(2), b.min(2)) > FOLD).all(1)
	return out


def folded(q):
	# Whether any two of an island's flat triangles lie over each other
	low, high = q.min(1), q.max(1)
	for first in range(0, len(q), 400):
		i, j = np.nonzero((np.minimum(high[first:first + 400, None], high[None]) - np.maximum(low[first:first + 400, None], low[None]) > FOLD).all(2))
		i, j = i[i + first < j] + first, j[i + first < j]
		if len(i) and shared(q[i], q[j]).any():
			return True
	return False


def unfolded(soup, out, count, beside, flat, size):
	# An island that would fold over itself once flat gives up the faces that come down on others, to islands of their own:
	# the paint of two walls on one place of a sheet shows each the other's shade
	order = np.argsort(out, kind="stable")
	bounds = np.searchsorted(out[order], np.arange(count + 1))
	waiting = [(k, order[bounds[k]:bounds[k + 1]]) for k in range(count)]
	while waiting:
		k, faces = waiting.pop()
		if len(faces) < 2 or (flat[faces] @ flat[faces[size[faces].argmax()]]).min() > 0.9998:
			continue
		way = (flat[faces] * size[faces, None]).sum(0)
		q = flattened(soup.places[faces], way / np.linalg.norm(way))
		if not folded(q):
			continue
		# grown again from its largest face, leaving out what would lie over a face already in it
		spot = {t: i for i, t in enumerate(faces.tolist())}
		first = int(size[faces].argmax())
		held, tried, left = [first], {first}, collections.deque([first])
		while left:
			for j in beside[faces[left.popleft()]]:
				i = spot.get(j)
				if i is None or i in tried:
					continue
				tried.add(i)
				if not shared(np.broadcast_to(q[i], (len(held), 3, 2)), q[held]).any():
					held.append(i)
					left.append(i)
		waiting.append((k, faces[np.sort(held)]))
		rest = set(faces.tolist()) - set(faces[held].tolist())
		while rest:
			start = min(rest)
			group, left = [start], [start]
			rest.remove(start)
			while left:
				for j in beside[left.pop()]:
					if j in rest:
						rest.remove(j)
						group.append(j)
						left.append(j)
			out[group] = count
			waiting.append((count, np.array(sorted(group))))
			count += 1
	return out, count


def islands(soup):
	# An island's number for every triangle on a sheet, -1 for the plain ones:
	# from the largest face not yet taken, out over the edges it shares with
	# faces of its paint, as far as they turn little from it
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
	piece = pieces(soup)
	out, count = np.full(len(corner), -1), 0
	for first in np.argsort(-np.round(size, 9), kind="stable").tolist():
		if out[first] >= 0 or soup.wears[first] not in SHEETS:
			continue
		out[first], left, way = count, [first], flat[first]
		while left:
			for j in beside[left.pop()]:
				if out[j] < 0 and piece[j] == piece[first] and flat[j] @ way > FLAT:
					out[j] = count
					left.append(j)
		count += 1
	return unfolded(soup, out, count, beside, flat, size)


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


def skyline(boxes, size):
	# Large boxes [(w, h)] laid each where its top comes lowest, either way up:
	# [(x, y, turned)], or None if they do not fit, and the height they reach
	line, out, top_ = [(0, 0, size)], {}, 0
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


def place(boxes, share, size):
	# The islands' places in texels at the finest scale they fit: (N, 2) corners,
	# whether each is turned, and texels a metre
	def laid(scale):
		need = boxes * (share * scale)[:, None]
		gap = np.where(need.min(1) < 3, 1, GAP)[:, None]
		texels = np.maximum(np.ceil(need), 1).astype(int) + 2 * gap
		large = np.flatnonzero(texels.max(1) > 96)
		if len(large) and texels[large].max() > size:
			return None
		spots, high = skyline([tuple(t) for t in texels[large].tolist()], size) if len(large) else ([], 0)
		if spots is None:
			return None
		small = np.flatnonzero(texels.max(1) <= 96)
		rows, over = shelves(texels[small], size, high)
		if rows is None:
			return None
		at, turned = np.zeros((len(boxes), 2), int), np.zeros(len(boxes), bool)
		for k, (x, y, t) in zip(large, spots):
			at[k], turned[k] = (x, y), t
		at[small], turned[small] = rows, over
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


def share(soup, index, count):
	# How finely each island is drawn against its sheet's own density: what lies
	# under water, which is seldom seen, coarser
	out = np.ones(count)
	high = np.full(count, -1e9)
	np.maximum.at(high, index[index >= 0], soup.places[index >= 0][:, :, 1].max(1))
	out[high < WATER + 1e-3] = 0.3
	fine = plates(soup) > 0
	out[index[fine & (index >= 0)]] = FINE
	return out


def lay(soup, sheets=SHEETS, tell=print):
	# The corners' places on the sheets, into soup.uv, and texels a metre by sheet
	index, count = islands(soup)
	corners, boxes = spread(soup, index, count)
	weight = share(soup, index, count)
	soup.island, soup.uv, scales = index, np.zeros((len(index), 3, 2)), {}
	sheet = np.array(soup.wears)
	first = np.zeros(count, int)
	first[index[index >= 0]] = np.flatnonzero(index >= 0)
	for name, size in sheets.items():
		mine = np.flatnonzero(sheet[first] == name)
		if not len(mine):
			continue
		at, turned, scale = place(boxes[mine], weight[mine], size)
		k = scale * weight[mine]
		number = np.full(count, -1)
		number[mine] = np.arange(len(mine))
		faces = np.flatnonzero(sheet == name)
		i = number[index[faces]]
		# an island thinner than its texels lies across their middle
		need = boxes[mine] * k[:, None]
		shift = np.maximum(np.ceil(need), 1) - need
		q = corners[faces] * k[i][:, None, None] + shift[i][:, None] / 2
		over = turned[i]
		wide = np.maximum(np.ceil(need), 1)[i]
		q[over] = np.stack([q[over][..., 1], wide[over][:, None, 0] - q[over][..., 0]], -1)
		soup.uv[faces] = (q + at[i][:, None]) / size
		scales[name] = scale
		used = float((need.prod(1)).sum()) / size**2
		tell(f"{name}: {len(mine)} islands, {1000 / scale:.1f} mm a texel at {size}, {used:.0%} of the sheet")
	return scales


def raster(soup, name, size):
	# The triangle each texel of a sheet shows at its middle, -1 for none; the
	# same with the texels a triangle only touches, so that a strip thinner than a
	# texel is painted all along; and how many texels two islands claim, or two
	# faces of one that folds over itself
	out, touched = np.full((size, size), -1, np.int32), np.full((size, size), -1, np.int32)
	faces = np.flatnonzero(np.array(soup.wears) == name)
	uv = soup.uv[faces] * size
	low = np.maximum(np.floor(uv.min(1) - 0.5).astype(int), 0)
	high = np.minimum(np.ceil(uv.max(1) + 0.5).astype(int), size)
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
		x, y = (soup.uv[t].mean(0) * size).astype(int)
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


def lent(soup, index, middle, baked):
	# The occlusion of every texel painted: the bake reaches those whose middles
	# lie on a face, and leaves the rest black, so each of them takes the mean of
	# its neighbours on its island, from the baked ones outward
	height, width = index.shape
	out = baked.astype(np.float32)
	edge = np.zeros(index.shape, bool)
	bare = middle < 0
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
			good = known[v, u] & (index[v, u] >= 0)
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


def settled(soup, index, sky, rays):
	# The occlusion without the bake's noise, which shows in the shade as dents:
	# each texel takes the mean of those within two of it on its island, the less
	# the further one's value lies from its own beside what so few rays can tell
	# apart, so that a shadow's edge stays
	island = np.where(index >= 0, soup.island[index], -1)
	out = sky.astype(np.float32)
	for spread in (2.5, 1.5):
		share = np.clip(out / 255, 0.03, 0.97)
		limit = 2 * (spread * 255) ** 2 * share * (1 - share) / rays
		total, weight = out.copy(), np.ones(out.shape, np.float32)
		for j in range(-2, 3):
			for i in range(-2, 3):
				if not (i or j):
					continue
				near = tuple(slice(max(0, d), n + min(0, d)) for d, n in zip((j, i), out.shape))
				here = tuple(slice(max(0, -d), n + min(0, -d)) for d, n in zip((j, i), out.shape))
				w = np.exp(-(out[near] - out[here]) ** 2 / limit[here] - (i * i + j * j) / 4.5) * ((island[near] == island[here]) & (island[here] >= 0))
				total[here] += w * out[near]
				weight[here] += w
		out = total / weight
	return (out + 0.5).astype(np.uint8)


def places(soup, index, size, rows):
	# What the texels of some rows of a sheet show: (rows, columns), the triangle,
	# the place on the ship and the normal there
	y, x = np.nonzero(index[rows] >= 0)
	y = y + rows.start
	t = index[y, x]
	a, b, c = (soup.uv[t, i] * size for i in range(3))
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
