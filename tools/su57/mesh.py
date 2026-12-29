# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Faces for the Su-57's build, cut and gathered with numpy alone, so the shape
# can be looked at and measured without Blender. All in the working frame
# (airframe.py): station, offset, height, in metres.
#
# A patch is one surface: a list of polygons, each an array of corners
# (n, 8): place (3), the surface's normal there (3), and its place on the
# surface laid flat (2), in metres. Cuts carry all of them along.
import math

import numpy as np

EPS = 1e-9


def unit(v):
	v = np.asarray(v, float)
	return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def normals(p, closed=False):
	# A grid's normals (rings, columns, 3) from its neighbours, ring then column: a ring or column drawn to a point takes its neighbours' own
	along = np.gradient(p, axis=0)
	q = np.concatenate([p[:, -1:], p, p[:, :1]], 1) if closed else p
	across = np.gradient(q, axis=1)
	across = across[:, 1:-1] if closed else across
	n = np.cross(along, across)
	long = np.linalg.norm(n, axis=-1)
	bad = long < 1e-10
	n = unit(n)
	if bad.any():
		for i, j in np.argwhere(bad):
			near = [k for d in range(1, 6) for k in ((i + d, j), (i - d, j)) if 0 <= k[0] < p.shape[0] and not bad[k]]
			n[i, j] = n[near[0]] if near else (0, 0, 1)
	return n


def grid(p, out=None, inside=None, closed=False, keep=None):
	# A patch through a grid of points (rings, columns, 3). Its faces and normals
	# turn away from the point `inside`, or toward the direction `out`. keep(i, j):
	# whether a face is wanted
	p = np.asarray(p, float)
	n = normals(p, closed)
	if closed:
		p, n = np.concatenate([p, p[:, :1]], 1), np.concatenate([n, n[:, :1]], 1)
	middle = p.reshape(-1, 3)
	lean = (n.reshape(-1, 3) * (middle - np.asarray(inside, float) if inside is not None else np.broadcast_to(np.asarray(out, float), middle.shape))).sum()
	turned = lean < 0
	n = -n if turned else n
	across = np.concatenate([np.zeros((len(p), 1)), np.cumsum(np.linalg.norm(np.diff(p, axis=1), axis=2), axis=1)], 1)
	across -= across.mean(1, keepdims=True)
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=2).mean(1))])
	full = np.concatenate([p, n, across[..., None], np.broadcast_to(along[:, None, None], (*p.shape[:2], 1))], -1)
	faces = []
	for i in range(p.shape[0] - 1):
		for j in range(p.shape[1] - 1):
			if keep is None or keep(i, j):
				f = full[[i, i + 1, i + 1, i], [j, j, j + 1, j + 1]]
				f = tidy(f[::-1] if turned else f)
				if f is not None:
					faces.append(f)
	return faces


def tidy(f):
	# A polygon without repeated corners, None if nothing is left of it
	keep = np.linalg.norm(f[:, :3] - np.roll(f[:, :3], 1, 0), axis=1) > 1e-6
	f = f[keep]
	return f if len(f) > 2 and area(f) > 1e-9 else None


def area(f):
	p = f[:, :3] - f[0, :3]
	return 0.5 * float(np.linalg.norm(np.cross(p[1:-1], p[2:]).sum(0)))


def flat(corners, out, thickness=None):
	# One flat polygon facing `out`; with a thickness, the two faces and the sides
	p = np.asarray(corners, float)
	n = unit(np.cross(p[1:-1] - p[0], p[2:] - p[0]).sum(0))
	if n @ np.asarray(out, float) < 0:
		p, n = p[::-1], -n
	u = unit(p[1] - p[0])
	v = np.cross(n, u)
	return [np.concatenate([p, np.broadcast_to(n, p.shape), np.stack([(p - p[0]) @ u, (p - p[0]) @ v], -1)], 1)]


def fan(ring, out, middle=None):
	# A ring of points closed about its middle, flat shaded
	p = np.asarray(ring, float)
	m = p.mean(0) if middle is None else np.asarray(middle, float)
	faces = []
	for a, b in zip(p, np.roll(p, -1, 0)):
		if np.linalg.norm(a - b) > 1e-7:
			faces += flat([m, a, b], out)
	return faces


def fill(ring, out):
	# A flat ring of any outline closed by triangles of its own corners, none outside it
	p = np.asarray(ring, float)
	p = p[[np.linalg.norm(a - b) > 1e-7 for a, b in zip(p, np.roll(p, 1, 0))]]
	n = unit(np.asarray(out, float))
	u = unit(np.cross(n, [0, 0, 1.0] if abs(n[2]) < 0.9 else [1.0, 0, 0]))
	q = np.stack([p @ u, p @ np.cross(n, u)], -1)
	turn_ = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	left = list(range(len(p)))
	if sum(turn_(q[0], q[i], q[i + 1]) for i in range(1, len(q) - 1)) < 0:
		left.reverse()
	faces = []
	while len(left) > 3:
		best = None
		for k in range(len(left)):
			a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
			area_ = turn_(q[a], q[b], q[c])
			if area_ <= 1e-12:
				if abs(area_) <= 1e-12:   # three in line: nothing to close
					best = (9, k, None)
					break
				continue
			if any(turn_(q[a], q[b], q[i]) > -1e-12 and turn_(q[b], q[c], q[i]) > -1e-12 and turn_(q[c], q[a], q[i]) > -1e-12 for i in left if i not in (a, b, c) and min(abs(q[i] - q[j]).max() for j in (a, b, c)) > 1e-9):
				continue
			long = max(np.linalg.norm(q[a] - q[b]), np.linalg.norm(q[b] - q[c]), np.linalg.norm(q[c] - q[a]))
			if best is None or area_ / long ** 2 > best[0]:   # the best shaped corner first
				best = (area_ / long ** 2, k, (a, b, c))
		if best is None:
			raise ValueError("a ring that crosses itself cannot be closed")
		if best[2]:
			faces += flat(p[list(best[2])], out)
		left.pop(best[1])
	return faces + flat(p[left], out)


def pierced(ring, hole, out):
	# A flat ring closed as fill does, with a hole through it: cut to the hole where they are nearest
	r, h = np.asarray(ring, float), np.asarray(hole, float)
	n = unit(np.asarray(out, float))
	turns = lambda p: float(np.cross(p, np.roll(p, -1, 0)).sum(0) @ n)
	if turns(r) * turns(h) > 0:
		h = h[::-1]
	i, j = np.unravel_index(np.linalg.norm(r[:, None] - h[None], axis=2).argmin(), (len(r), len(h)))
	h = np.roll(h, -j, 0)
	return fill(np.concatenate([r[:i + 1], h, h[:1], r[i:]]), out)


def threaded(faces, line, near=1e-3):
	# Faces whose edges run along a line of points, given each of the line's own corners between an edge's ends,
	# so that two skins of different columns meet without a gap. A line that ends where it starts is closed
	line = np.asarray(line, float)
	step = np.diff(line, axis=0)
	long = np.linalg.norm(step, axis=1)
	way = np.concatenate([[0], np.cumsum(long)])
	closed = np.linalg.norm(line[0] - line[-1]) < 1e-9

	def place(p):
		t = np.clip(((p - line[:-1]) * step).sum(1) / np.maximum(long ** 2, 1e-18), 0, 1)
		off = np.linalg.norm(line[:-1] + step * t[:, None] - p, axis=1)
		k = int(off.argmin())
		return way[k] + long[k] * t[k] if off[k] < near else None

	out, low, high = [], line.min(0) - near, line.max(0) + near
	for f in faces:
		if ((f[:, :3] >= low) & (f[:, :3] <= high)).all(1).sum() < 2:
			out.append(f)
			continue
		at, rows = [place(p) for p in f[:, :3]], []
		for i, (a, b) in enumerate(zip(at, at[1:] + at[:1])):
			one, two = f[i], f[(i + 1) % len(f)]
			rows.append(one)
			if a is None or b is None:
				continue
			run = b - a
			if closed and abs(run) > way[-1] / 2:   # the shorter way round
				run -= way[-1] * np.sign(run)
			knots = way[:-1] if closed else way
			t = (knots - a) / run if abs(run) > 1e-9 else knots * 0
			if closed and abs(run) > 1e-9:
				t = np.where(t < 0, t + way[-1] / abs(run), np.where(t > way[-1] / abs(run), t - way[-1] / abs(run), t))
			edge = 2e-5 / max(abs(run), 1e-9)
			for k in sorted(np.flatnonzero((t > edge) & (t < 1 - edge)), key=lambda k: t[k]):
				c = one + (two - one) * t[k]
				c[:3], c[3:6] = line[k], unit(c[3:6])
				rows.append(c)
		out.append(np.array(rows))
	return out


def strip(a, b, out=None, inside=None, smooth=True):
	# A band between two lines of points
	p = np.stack([np.asarray(a, float), np.asarray(b, float)])
	if smooth:
		return grid(p, out=out, inside=inside)
	faces = []
	for i in range(p.shape[1] - 1):
		q = p[[0, 1, 1, 0], [i, i, i + 1, i + 1]]
		if np.linalg.norm(np.cross(q[2] - q[0], q[3] - q[1])) > 1e-10:
			faces += flat(q, np.asarray(out, float) if inside is None else q.mean(0) - np.asarray(inside, float))
	return faces


def mirror(faces):
	# The port side's from the starboard side's
	flip = np.array([1, -1, 1, 1, -1, 1, 1, 1.0])
	return [f[::-1] * flip for f in faces]


def turned(faces):
	# The same faces looking the other way
	flip = np.array([1, 1, 1, -1, -1, -1, 1, 1.0])
	return [f[::-1] * flip for f in faces]


def moved(faces, distance):
	# Each corner along its own normal
	return [np.concatenate([f[:, :3] + f[:, 3:6] * distance, f[:, 3:]], 1) for f in faces]


# --- cuts: an outline drawn on one view of a patch ------------------------------
VIEWS = {"side": [0, 2], "plan": [0, 1], "front": [1, 2]}


def clip(f, at, normal, reach):
	# The part of a polygon on the near side of a line in the view: at . normal <= reach
	d = at @ normal - reach
	d = np.where(np.abs(d) < EPS, 0, d)   # a corner on the line is on it
	if (d <= EPS).all():
		return f, at
	if (d >= -EPS).all():
		return None, None
	out = []
	for i in range(len(f)):
		k = (i + 1) % len(f)
		if d[i] <= 0:
			out.append(f[i])
		if (d[i] < 0) != (d[k] < 0) and abs(d[i] - d[k]) > 1e-15:
			t = d[i] / (d[i] - d[k])
			if 1e-9 < t < 1 - 1e-9:
				q = f[i] + (f[k] - f[i]) * t
				q[3:6] = unit(q[3:6])
				out.append(q)
	out = tidy(np.array(out)) if len(out) > 2 else None
	return out, None


def convex(outline):
	# An outline as convex pieces: ears cut off one by one, then joined where the join stays convex
	p = [tuple(map(float, q)) for q in outline]
	cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) < 0:
		p = p[::-1]
	if all(cross(p[i - 1], p[i], p[(i + 1) % len(p)]) >= -1e-12 for i in range(len(p))):
		return [p]
	pieces, rest = [], p[:]
	while len(rest) > 3:
		for i in range(len(rest)):
			a, b, c = rest[i - 1], rest[i], rest[(i + 1) % len(rest)]
			if cross(a, b, c) <= 1e-12:
				continue
			if any(cross(a, b, q) >= -1e-12 and cross(b, c, q) >= -1e-12 and cross(c, a, q) >= -1e-12 for q in rest if q not in (a, b, c)):
				continue
			pieces.append([a, b, c])
			rest.pop(i)
			break
		else:
			raise ValueError("an outline that crosses itself")
	pieces.append(rest)
	joined = True
	while joined:
		joined = False
		for i in range(len(pieces)):
			for k in range(i + 1, len(pieces)):
				one, two = pieces[i], pieces[k]
				for u in range(len(one)):
					a, b = one[u], one[(u + 1) % len(one)]
					if a in two and b in two and two[(two.index(b) + 1) % len(two)] == a:
						v = two.index(a)
						whole = [one[(u + 1 + t) % len(one)] for t in range(len(one))] + [two[(v + 1 + t) % len(two)] for t in range(len(two) - 2)]
						if all(cross(whole[t - 1], whole[t], whole[(t + 1) % len(whole)]) >= -1e-12 for t in range(len(whole))):
							pieces[i] = whole
							pieces.pop(k)
							joined = True
						break
				if joined:
					break
			if joined:
				break
	return pieces


def cut(faces, outline, view, where=None):
	# (inside, outside): a patch parted along an outline drawn on a view. where(middle, normal): the faces it may touch
	axes = VIEWS[view]
	pieces = []
	for c in convex(outline):
		c = np.array(c)
		d = np.roll(c, -1, 0) - c
		n = np.stack([d[:, 1], -d[:, 0]], -1) / np.linalg.norm(d, axis=1, keepdims=True)
		pieces.append((c.min(0), c.max(0), n, (n * c).sum(1)))
	inside, outside = [], []
	for f in faces:
		at = f[:, axes]
		low, high = at.min(0), at.max(0)
		if where is not None and not where(f[:, :3].mean(0), f[:, 3:6].mean(0)):
			outside.append(f)
			continue
		rest = [f]
		for a, b, n, reach in pieces:
			if (high < a - EPS).any() or (low > b + EPS).any():
				continue
			left = []
			for g in rest:
				for k in range(len(n)):
					q = g[:, axes]
					far, _ = clip(g, q, -n[k], -reach[k])
					if far is not None:
						left.append(far)
					g, _ = clip(g, q, n[k], reach[k])
					if g is None:
						break
				if g is not None:
					inside.append(g)
			rest = left
		outside += rest
	return inside, outside


def beyond(faces, normal, reach):
	# (near, far): a patch parted by a plane, normal . place <= reach
	normal = np.asarray(normal, float)
	near, far = [], []
	for f in faces:
		a, _ = clip(f, f[:, :3], normal, reach)
		b, _ = clip(f, f[:, :3], -normal, -reach)
		if a is not None:
			near.append(a)
		if b is not None:
			far.append(b)
	return near, far


# --- a node's faces ---------------------------------------------------------------
class Part:
	# What one node wears: patches, each with its finish and island
	def __init__(self):
		self.patches = []

	def add(self, name, faces, finish="skin", both=False):
		if len(faces):
			self.patches.append((name, faces, finish))
			if both:
				self.patches.append((name + ".port", mirror(faces), finish))
		return self

	def polygons(self):
		return [(f, finish, name) for name, faces, finish in self.patches for f in faces]

	def count(self):
		return sum(len(f) - 2 for _, faces, _ in self.patches for f in faces)


def turn(points, pivot, axis, angle):
	# Points about an axis through a pivot, right handed in the working frame
	p, k = np.asarray(points, float) - pivot, unit(axis)
	c, s = math.cos(angle), math.sin(angle)
	return pivot + p * c + np.cross(k, p) * s + np.outer(p @ k, k).reshape(p.shape) * (1 - c)


# --- a node's faces as one mesh of triangles -----------------------------------------
JOIN = 2e-5   # metres: corners closer than this are one
CREASE = 0.35   # the cosine a corner's normal may lean from its face's: past it the surface turns a sharp corner there


def clustered(p, reach=JOIN):
	# Each point's cluster: points within reach of one another are one, by cells
	# of twice the reach laid eight ways, so that no pair falls across them all
	label = np.arange(len(p))
	for shift in np.ndindex(2, 2, 2):
		cell = np.floor(p / (2 * reach) + np.array(shift) / 2).astype(np.int64)
		_, which = np.unique(cell, axis=0, return_inverse=True)
		which = which.ravel()
		for _ in range(20):   # until the clusters this laying joins have all taken their lowest label
			low = np.full(which.max() + 1, len(p))
			np.minimum.at(low, which, label)
			new = np.minimum(label, low[which])
			new = new[new]
			if (new == label).all():
				break
			label = new
	while (label[label] != label).any():
		label = label[label]
	return label


def triangles(p, n):
	# A polygon's best cut into triangles, as rows of its corners: the roundest, none of no area
	k = len(p)
	long = np.linalg.norm(p[:, None] - p[None], axis=2) if k > 2 else None
	area_ = np.einsum("ijkl,l->ijk", np.cross(p[None, :, None] - p[:, None, None], p[None, None, :] - p[:, None, None]), n)
	cost = {(i, i + 1): (0.0, None) for i in range(k - 1)}
	for span in range(2, k):
		for i in range(k - span):
			j, best = i + span, (math.inf, None)
			for m in range(i + 1, j):
				a = area_[i, m, j]
				own = (long[i, m] + long[m, j] + long[i, j]) ** 2 / a if a > 1e-11 else 1e9 * (1 - min(a, 0) * 1e9)
				total = cost[i, m][0] + cost[m, j][0] + own
				if total < best[0]:
					best = (total, m)
			cost[i, j] = best
	out, left = [], [(0, k - 1)]
	while left:
		i, j = left.pop()
		m = cost[i, j][1]
		if m is not None:
			out.append((i, m, j))
			left += [(i, m), (m, j)]
	return out


SKINS = ("hull", "cowl", "intake", "upper", "edge")   # the body's own sheets: they meet on rings whose corners differ


def reach(one, two):
	# How far apart two patches' edges may lie and still be one seam, metres
	one, two = one.removesuffix(".port"), two.removesuffix(".port")
	if one == two or one.startswith("break.") != two.startswith("break."):   # what a break shows stands a hair inside the skin
		return 2 * JOIN
	return 6e-3 if one.split(".")[0] in SKINS and two.split(".")[0] in SKINS else 1.5e-3


class Seams:
	# The edges of a node's faces that no other face shares, to look up by place
	def __init__(self, rings, place, patch):
		self.a = np.concatenate(rings)
		self.b = np.concatenate([np.roll(r, -1) for r in rings])
		self.owner = np.repeat(np.arange(len(rings)), [len(r) for r in rings])
		self.at = np.concatenate([np.arange(len(r)) for r in rings])
		size = len(place)
		self.loose = np.flatnonzero(~np.isin(self.a * size + self.b, self.b * size + self.a))
		self.patch = np.asarray(patch)[self.owner]


def drawn(rings, place, patch, names):
	# Loose corners drawn onto the loose edges of the patches laid before theirs, where the two run as one seam
	seams = Seams(rings, place, patch)
	e = seams.loose
	p, q, of = place[seams.a[e]], place[seams.b[e]], seams.patch[e]
	low, high = np.minimum(p, q), np.maximum(p, q)
	mine = {}
	for v, k in zip(np.concatenate([seams.a[e], seams.b[e]]).tolist(), np.concatenate([of, of]).tolist()):
		mine.setdefault(v, set()).add(k)
	table = np.array([[reach(a, b) if i != k else 0.0 for k, b in enumerate(names)] for i, a in enumerate(names)])
	most = table.max()
	out = place.copy()
	for v, own in mine.items():
		if len(own) > 1:   # a seam already
			continue
		k = next(iter(own))
		near = np.flatnonzero((of < k) & (low <= place[v] + most).all(1) & (high >= place[v] - most).all(1))
		if not len(near):
			continue
		d = q[near] - p[near]
		t = np.clip(((place[v] - p[near]) * d).sum(1) / np.maximum((d * d).sum(1), 1e-18), 0, 1)
		foot = p[near] + d * t[:, None]
		off = np.linalg.norm(foot - place[v], axis=1) - table[k, of[near]]
		i = int(np.lexsort((np.arange(len(off)), np.linalg.norm(foot - place[v], axis=1) + 1e3 * (off > 0)))[0])
		if off[i] > 0:
			continue
		ends = np.stack([p[near[i]], q[near[i]]])
		gap = np.linalg.norm(ends - foot[i], axis=1)
		out[v] = ends[gap.argmin()] if gap.min() < table[k, of[near[i]]] / 2 else foot[i]
	return out


def stitched(rings, corners, place, patch, names):
	# Corners put into the edges other faces' corners lie on, so that no gap opens where a cut ended at
	# an uncut neighbour or two patches meet. rings: each polygon's points by number; corners: its rows (n, 8)
	seams = Seams(rings, place, patch)
	a, b, loose = seams.a, seams.b, seams.loose
	ends, spot = np.concatenate([a[loose], b[loose]]), np.concatenate([seams.patch[loose]] * 2)
	pairs = np.unique(np.stack([ends, spot], 1), axis=0)
	pairs = pairs[np.argsort(place[pairs[:, 0], 0], kind="stable")]
	ends, spot = pairs.T
	q, line = place[ends], place[ends, 0]
	table = np.array([[reach(x, y) for y in names] for x in names])
	most, put = table.max(), {}
	for e in loose:
		p, d = place[a[e]], place[b[e]] - place[a[e]]
		far = float(d @ d)
		low, high = np.searchsorted(line, [min(p[0], p[0] + d[0]) - most, max(p[0], p[0] + d[0]) + most])
		if high - low < 3 or far < 1e-9:
			continue
		r = q[low:high] - p
		t = r @ d / far
		near = np.flatnonzero((t * far ** 0.5 > JOIN) & ((1 - t) * far ** 0.5 > JOIN) & (np.linalg.norm(r - t[:, None] * d, axis=1) < table[seams.patch[e], spot[low:high]]))
		if len(near):
			put.setdefault(int(seams.owner[e]), []).append((int(seams.at[e]), [(float(t[i]), int(ends[low + i])) for i in near[np.argsort(t[near], kind="stable")]]))
	for i, rows in put.items():
		ring, row = list(rings[i]), list(corners[i])
		for k, found in sorted(rows, reverse=True):
			one, two = corners[i][k], corners[i][(k + 1) % len(corners[i])]
			for t, v in reversed(found):
				if v not in ring:
					c = one + (two - one) * t
					c[:3], c[3:6] = place[v], unit(c[3:6])
					ring.insert(k + 1, v)
					row.insert(k + 1, c)
		rings[i], corners[i] = np.array(ring), np.array(row)
	return len(put)


def ringed(corners, label, patch):
	# Each polygon as its corners' numbers, without those that have become one
	rings, kept, owner, start = [], [], [], 0
	for f, k in zip(corners, patch):
		r = label[start: start + len(f)]
		start += len(f)
		keep = r != np.roll(r, 1)
		r, f = r[keep], f[keep]
		if len(r) > 2:
			rings.append(r)
			kept.append(f)
			owner.append(k)
	return rings, kept, owner


def weld(part):
	# A node's patches as one mesh: (places (v, 3), triangles (t, 3), and per triangle's corner its normal
	# (t, 3, 3) and place laid flat (t, 3, 2), and each triangle's patch)
	corners, patch = [], []
	for k, (_, faces, _) in enumerate(part.patches):
		corners += faces
		patch += [k] * len(faces)
	names = [name for name, _, _ in part.patches]
	place = np.concatenate(corners)[:, :3]
	label = clustered(place)
	rings, kept, owner = ringed(corners, label, patch)
	moved_ = drawn(rings, place, owner, names)
	place = moved_[label]   # every corner with the one it is joined to
	label = clustered(place)
	rings, kept, owner = ringed(corners, label, patch)
	stitched(rings, kept, place, owner, names)
	out, normal, spread, of = [], [], [], []
	for r, f, k in zip(rings, kept, owner):
		p = place[r]
		q = p - p[0]
		n = np.cross(q[1:-1], q[2:]).sum(0)
		if np.linalg.norm(n) < 2e-10:   # a splinter with no area to show
			continue
		for t in ([(0, 1, 2)] if len(r) == 3 else triangles(p, unit(n))):
			t = list(t)
			if len(set(r[t])) == 3:
				out.append(r[t])
				normal.append(f[t, 3:6])
				spread.append(f[t, 6:8])
				of.append(k)
	out, normal, spread, of = np.array(out), np.array(normal), np.array(spread), np.array(of)
	faced = np.cross(place[out[:, 1]] - place[out[:, 0]], place[out[:, 2]] - place[out[:, 0]])
	size = np.linalg.norm(faced, axis=1)
	good = size > 1e-11
	out, normal, spread, of, faced = out[good], normal[good], spread[good], of[good], unit(faced[good])
	normal = np.where(np.linalg.norm(normal, axis=2, keepdims=True) < 0.5, 0, unit(normal))
	leaning = np.einsum("tcd,td->tc", normal, faced) < CREASE   # none, or past a crease: the face's own
	normal[leaning] = np.broadcast_to(faced[:, None], normal.shape)[leaning]
	# two sheets back to back on the same corners: the second on corners of its own
	_, first, which = np.unique(np.sort(out, 1), axis=0, return_index=True, return_inverse=True)
	twin = first[which.ravel()] != np.arange(len(out))
	used, out = np.unique(out, return_inverse=True)
	out = out.reshape(-1, 3)
	place = place[used]
	if twin.any():
		own = np.arange(twin.sum() * 3).reshape(-1, 3) + len(place)
		place = np.concatenate([place, place[out[twin].ravel()]])
		out[twin] = own
	return place, out, normal, spread, of


def loose(out, size):
	# The edges of a mesh of triangles that no neighbour shares
	a, b = out.ravel(), np.roll(out, -1, 1).ravel()
	return np.stack([a, b], 1)[~np.isin(a * size + b, b * size + a)]
