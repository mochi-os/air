# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The forms a cockpit's soft and moulded parts take (seat.py, hands.py, interior.py), over the kit's flat faces: smooth lines, lofted
# bodies, stuffed pads, webbing, buckles, hoses with their fittings, rivets. Techniques of tools/typhoon's and tools/f22's seats, in
# inches. Triangles (n, 3, 3) facing out in the measuring frame. numpy only.
import numpy as np

from solids import quads, real, rings, round_, unit


DETAIL = 1.0        # how finely the forms are cut: less for the outside views' copy of the cockpit (cockpit.fittings)


def coarser(count, least):
	return max(int(round(count * DETAIL)), min(least, count))


def smooth(points, count, closed=False):
	# A smooth line through places, evenly spaced
	p = np.asarray(points, float)
	if closed:
		p = np.vstack([p, p[:1]])
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	way = np.zeros_like(p)
	way[1:-1] = (p[2:] - p[:-2]) / (step[2:] - step[:-2])[:, None]
	if closed:
		way[0] = way[-1] = (p[1] - p[-2]) / (step[1] - step[0] + step[-1] - step[-2])
	else:
		way[0], way[-1] = (p[1] - p[0]) / (step[1] - step[0]), (p[-1] - p[-2]) / (step[-1] - step[-2])
	at = np.linspace(0, step[-1], count, endpoint=not closed)
	i = np.clip(np.searchsorted(step, at, "right") - 1, 0, len(p) - 2)
	h = (step[i + 1] - step[i])[:, None]
	t = ((at - step[i]) / h[:, 0])[:, None]
	return p[i] * (1 + 2 * t) * (1 - t) ** 2 + way[i] * h * t * (1 - t) ** 2 + p[i + 1] * t * t * (3 - 2 * t) + way[i + 1] * h * t * t * (t - 1)


def eased(keys, at):
	# A smooth curve through [(place, value or values), ...], level past its ends, with no overshoot (Fritsch-Carlson)
	x = np.array([k[0] for k in keys], float)
	y = np.array([np.atleast_1d(np.asarray(k[1:] if len(k) > 2 else k[1], float)) for k in keys])
	at = np.clip(np.asarray(at, float), x[0], x[-1])
	h = np.diff(x)[:, None]
	d = np.diff(y, axis=0) / h
	m = np.zeros_like(y)
	if len(x) > 2:
		a, b = d[:-1], d[1:]
		with np.errstate(divide="ignore", invalid="ignore"):
			mean = 3 * (h[:-1] + h[1:]) / ((2 * h[1:] + h[:-1]) / a + (h[1:] + 2 * h[:-1]) / b)
		m[1:-1] = np.where(a * b > 0, mean, 0)
	m[0], m[-1] = d[0], d[-1]
	i = np.clip(np.searchsorted(x, at, "right") - 1, 0, len(x) - 2)
	t = ((at - x[i]) / h[i, 0])[..., None]
	return y[i] * (1 + 2 * t) * (1 - t) ** 2 + m[i] * h[i] * t * (1 - t) ** 2 + y[i + 1] * t * t * (3 - 2 * t) + m[i + 1] * h[i] * t * t * (t - 1)


def oval(a, b, power=2.4, columns=28, middle=(0.0, 0.0)):
	# A rounded outline about a middle: half sizes a and b, squarer as `power` grows, its places evenly spread
	t = np.linspace(0, 2 * np.pi, columns * 8, endpoint=False)
	c, s = np.cos(t), np.sin(t)
	q = np.stack([a * np.sign(c) * np.abs(c) ** (2 / power), b * np.sign(s) * np.abs(s) ** (2 / power)], 1)
	return evened(q, columns) + middle


def evened(outline, columns):
	# A closed outline's places spread evenly along it, straight between
	q = np.vstack([outline, outline[:1]])
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
	at = np.linspace(0, step[-1], columns, endpoint=False)
	return np.stack([np.interp(at, step, q[:, k]) for k in range(q.shape[1])], 1)


def eased_rows(rows, count):
	# A loft's rows run on through their columns by smooth curves
	r = np.asarray(rows, float)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(r.mean(1), axis=0), axis=1) + 1e-6)])
	at = np.linspace(0, step[-1], count)
	flat = r.reshape(len(r), -1)
	return eased([(s, *row) for s, row in zip(step, flat)], at).reshape(count, *r.shape[1:])


def sheet(m, node, grid, finish, inside=None, over=None):
	# A grid of places as one open surface, facing away from a place within it, or along a way
	g = np.asarray(grid, float)
	t = real(quads(g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]))
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	way = np.asarray(over, float) if over is not None else t.mean(1) - np.asarray(inside, float)
	m.put(node, t if (n * way).sum() > 0 else t[:, ::-1], finish)


def creased(a, b, seed=0.0):
	# The slight unevenness of stuffed cloth, -1 to 1, over places in inches
	return (np.sin(a * 1.7 + 1.3 * np.sin(b * 0.9 + seed) + seed) * 0.5 + np.sin(b * 2.3 + 1.1 * np.sin(a * 1.1 + 2 * seed) + 2.1 * seed) * 0.35 + np.sin((a + b) * 3.7 + 3 * seed) * 0.15)


def pad(m, node, base, over, size, thick, finish, round_=0.9, crown=0.35, cells=0.45, seams=(), uneven=0.04, seed=0.0, foot=0.5, power=2.0):
	# A stuffed pad: base(a, b) gives the places it lies on for a and b each -1 to 1, over(a, b) the way it faces there, size its length
	# along a and its width along b. Rounded `round_` in from its edges, fullest in its middle; seams: [(a or b, where, width, depth), ...]
	# pulled in along lines
	rows, columns = (max(int(np.ceil(s / cells * DETAIL)) + 5, 8) for s in size)
	spread = lambda n: np.sign(np.linspace(-1, 1, n)) * (1 - (1 - np.abs(np.linspace(-1, 1, n))) ** 1.5)
	a, b = np.meshgrid(spread(rows), spread(columns), indexing="ij")
	off = np.minimum((1 - np.abs(a)) * size[0] / 2, (1 - np.abs(b)) * size[1] / 2) / round_
	near = 1 - np.minimum(off, 1)
	lift = (1 - near**power) ** (1 / power) * (1 - crown) + crown * (1 - a**2) ** 0.8 * (1 - b**2) ** 0.8
	for axis, where, wide, deep in seams:
		c, s = (a, size[0]) if axis == "a" else (b, size[1])
		lift = lift - deep / thick * np.exp(-(((c - where) * s / 2) / wide) ** 2) * np.minimum(off * 2, 1)
	lift = lift * thick + uneven * creased(a * size[0] / 2, b * size[1] / 2, seed) * np.minimum(off, 1)
	p, n = base(a, b), over(a, b)
	top = p + n * lift[..., None]
	sheet(m, node, top, finish, over=n.reshape(-1, 3).mean(0))
	turn = lambda g: np.concatenate([g[0], g[1:, -1], g[-1, -2::-1], g[-2:0:-1, 0]])
	rim, out = turn(top), turn(n)
	low = rim - out * thick * foot
	g = np.stack([np.vstack([rim, rim[:1]]), np.vstack([low, low[:1]])])
	sheet(m, node, g, finish, inside=rim.mean(0))
	return top


def flat_pad(m, node, middle, along, over, long, wide, thick, finish, **more):
	# A stuffed pad on a plane
	c, u, n = np.asarray(middle, float), unit(along), unit(over)
	n = unit(n - (n @ u) * u)
	v = np.cross(u, n)
	v = v if v[1] >= 0 else -v
	return pad(m, node, lambda a, b: c + a[..., None] * u * long / 2 + b[..., None] * v * wide / 2, lambda a, b: np.broadcast_to(n, (*a.shape, 3)), (long, wide), thick, finish, **more)


def webbing(m, node, line, wide, finish, over, thick=0.07, count=None, stitched=None, hem=0.0):
	# A band of webbing along a line of places, its flat side facing `over` (a way, or one a place); stitched: a finish for the stitching
	# along both its edges; hem: a doubled end that long, at its last place
	p = smooth(line, count or max(len(line) * 5, 8))
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	over = np.asarray(over, float)
	if over.ndim == 2:
		at = np.linspace(0, 1, len(over))
		over = np.stack([np.interp(np.linspace(0, 1, len(p)), at, over[:, k]) for k in range(3)], 1)
	else:
		over = np.broadcast_to(over, p.shape)
	side = np.cross(way, over)
	side /= np.linalg.norm(side, axis=1, keepdims=True)
	face = np.cross(side, way)
	face *= np.sign((face * over).sum(1))[:, None]
	band = lambda q, w, t: np.stack([q + side * w / 2 + face * t, q - side * w / 2 + face * t, q - side * w / 2 - face * t, q + side * w / 2 - face * t], 1)
	m.put(node, rings(band(p, wide, thick / 2)), finish)
	if hem:
		along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
		last = along > along[-1] - hem
		if last.sum() > 1:
			m.put(node, rings(np.stack([p + side * wide * 0.49 + face * thick * 1.6, p - side * wide * 0.49 + face * thick * 1.6, p - side * wide * 0.49, p + side * wide * 0.49], 1)[last]), finish)
	if stitched:
		for k in (-1, 1):
			q = p + side * k * wide * 0.36 + face * (thick / 2 + 0.004)
			g = np.stack([q + side * 0.018, q - side * 0.018], 1)
			t = quads(g[:-1:2, 0], g[1::2, 0][: len(g[:-1:2])], g[1::2, 1][: len(g[:-1:2])], g[:-1:2, 1])        # every other step: a stitch, a gap
			n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
			m.put(node, real(np.where(((n * over[0]).sum(1) < 0)[:, None, None], t[:, ::-1], t)), stitched)
	return p, side, face


def buckle(m, node, face, wide, long, finish="black", bar="black"):
	# A strap's adjuster: a bevelled frame, its sprung bar, and the pins it turns on
	from kit import inset, rectangle, rounded
	outer = rounded(rectangle(wide, long), 0.12)
	m.frame(node, face, outer, rounded(rectangle(wide - 0.42, long - 0.62), 0.12), -0.06, 0.2, finish, -0.06, 0.04)
	m.solid(node, face, rounded(rectangle(wide - 0.3, 0.3), 0.08), 0.0, 0.26, bar, 0.04)
	m.solid(node, face, rounded(rectangle(wide + 0.12, 0.34) + [0, long / 2 - 0.2], 0.1), -0.08, 0.3, finish, 0.05)
	for x in (-1, 1):
		m.put(node, round_(face.at(x * (wide / 2 + 0.02), long / 2 - 0.2, 0.1), face.across * x, [(0, 0.09), (0.09, 0.09), (0.12, 0.05)], 10), "metal")


def piped(m, node, points, radius, finish, columns=10, count=None):
	# A hose or a cable along a smooth line, its ends closed
	columns = coarser(columns, 5)
	p = smooth(points, coarser(count or max(len(points) * 6, 10), 6)) if len(points) > 2 else np.asarray(points, float)
	d = np.gradient(p, axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	a = unit(np.cross(d[0], [0, 0, 1.0] if abs(d[0][2]) < 0.9 else [1.0, 0, 0]))
	turn, out = np.linspace(0, 2 * np.pi, columns, endpoint=False), []
	r = np.broadcast_to(np.asarray(radius, float), len(p)) if np.ndim(radius) == 0 else np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(radius)), radius)
	for c, u, k in zip(p, d, r):
		a = unit(a - (a @ u) * u)
		out.append(c + k * (np.cos(turn)[:, None] * a + np.sin(turn)[:, None] * np.cross(u, a)))
	m.put(node, rings(out), finish)
	return p, d


def banded(m, node, line, radius, bands):
	# Fittings strung on a pipe: [(share of its length, length, radius, finish), ...] round it
	p, d = line
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	for share, long, wide, finish in bands:
		at = share * along[-1]
		c = np.array([np.interp(at, along, p[:, k]) for k in range(3)])
		u = unit(np.array([np.interp(at, along, d[:, k]) for k in range(3)]))
		e = min(0.06, long * 0.2)
		m.put(node, round_(c - u * long / 2, u, [(0, wide - e), (e, wide), (long - e, wide), (long, wide - e)], coarser(40, 16)), finish)


def striped(m, node, line, radius, pitch, finishes=("yellow", "black"), share=0.55, columns=14):
	# A cord wound with a slanting stripe: rows of the mesh follow the stripe's own edges round it
	p = np.asarray(line, float)
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	place = lambda s: np.stack([np.interp(s, along, p[:, k]) for k in range(3)], -1)
	turn = np.linspace(0, 2 * np.pi, columns + 1)
	total, frames = along[-1], []
	fine = np.linspace(0, total, 160)
	q = place(fine)
	d = np.gradient(q, axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	a = unit(np.cross(d[0], [0, 1.0, 0]))
	for u in d:
		a = unit(a - (a @ u) * u)
		frames.append(a)
	frames = np.array(frames)
	edges = []
	k = -1.0
	while k * pitch < total:
		edges += [k * pitch, (k + share) * pitch]
		k += 1
	edges.append(k * pitch)
	for i, (s0, s1) in enumerate(zip(edges[:-1], edges[1:])):
		rows = []
		for t in np.linspace(0, 1, 3):
			s = np.clip(s0 + (s1 - s0) * t + turn / (2 * np.pi) * pitch, 0, total)
			c = place(s)
			a = np.stack([np.interp(s, fine, frames[:, k]) for k in range(3)], -1)
			u = np.stack([np.interp(s, fine, d[:, k]) for k in range(3)], -1)
			a /= np.linalg.norm(a, axis=1)[:, None]
			rows.append(c + radius * (np.cos(turn)[:, None] * a + np.sin(turn)[:, None] * np.cross(u, a)))
		g = np.array(rows)
		t = real(quads(g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]))
		if len(t):
			n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
			core = q[np.linalg.norm(t.mean(1)[:, None] - q, axis=2).argmin(1)]
			m.put(node, np.where(((n * (t.mean(1) - core)).sum(1) < 0)[:, None, None], t[:, ::-1], t), finishes[i % 2])


def rivets(m, node, places, over, radius=0.09, proud=0.03, finish="screw"):
	for p in places:
		m.put(node, round_(p, over, [(-0.03, radius), (proud * 0.6, radius), (proud, radius * 0.6)], 8), finish)


# --- mouldings: smooth bodies given by a field, below 0 inside ------------------------------
def moulded(field, low, high, cell):
	# The surface where a field of places (n, 3) crosses 0, as triangles facing out: surface nets, each corner then drawn onto the surface
	cell = cell / DETAIL
	axes = [np.arange(a, b + cell, cell) for a, b in zip(low, high)]
	shape = tuple(len(a) for a in axes)
	g = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
	v = field(g.reshape(-1, 3)).reshape(shape)
	inside = v < 0
	corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
	part = lambda a, c: a[tuple(slice(o, n - 1 + o) for o, n in zip(c, a.shape[:3]))]
	total, number = np.zeros((*(n - 1 for n in shape), 3)), np.zeros(tuple(n - 1 for n in shape))
	for c in corners:        # each cell's place: the mean of where its edges cross
		for axis in range(3):
			if c[axis]:
				continue
			e = tuple(o + (1 if k == axis else 0) for k, o in enumerate(c))
			a, b = part(v, c), part(v, e)
			cross = part(inside, c) != part(inside, e)
			t = np.where(cross, a / np.where(cross, a - b, 1), 0)[..., None]
			total += np.where(cross[..., None], part(g, c) * (1 - t) + part(g, e) * t, 0)
			number += cross
	held = number > 0
	index = np.full(held.shape, -1)
	index[held] = np.arange(held.sum())
	p = total[held] / number[held][:, None]
	small = cell * 0.02
	def laid(p, turns):        # onto the surface, down its slope
		for _ in range(turns):
			f = field(p)
			slope = np.stack([field(p + d) - field(p - d) for d in np.eye(3) * small], 1) / (2 * small)
			step = slope * (f / np.maximum((slope**2).sum(1), 1e-3))[:, None]
			p = p - step * np.minimum(1, cell * 0.5 / np.maximum(np.linalg.norm(step, axis=1), 1e-9))[:, None]
		return p, slope / np.maximum(np.linalg.norm(slope, axis=1), 1e-9)[:, None]
	p, out_ = laid(p, 4)
	faces = []
	for axis in range(3):        # a face across each of the grid's edges that crosses
		u, w = (axis + 1) % 3, (axis + 2) % 3
		a = [slice(1, n - 1) for n in shape]
		a[axis] = slice(0, shape[axis] - 1)
		b = list(a)
		b[axis] = slice(1, shape[axis])
		one, two = inside[tuple(a)], inside[tuple(b)]
		where = np.argwhere(one != two)
		if not len(where):
			continue
		out = one[tuple(where.T)]
		at = where + np.array([0 if k == axis else 1 for k in range(3)])
		def cell_(du, dw):
			q = at.copy()
			q[:, u] -= du
			q[:, w] -= dw
			return index[tuple(q.T)]
		q = np.stack([cell_(1, 1), cell_(0, 1), cell_(0, 0), cell_(1, 0)], 1)
		faces.append(np.where(out[:, None], q, q[:, ::-1]))
	i = np.concatenate(faces)
	e = np.unique(np.sort(np.concatenate([i[:, [k, (k + 1) % 4]] for k in range(4)]), 1), axis=0)
	for _ in range(6):        # corners slid along the surface toward the middle of their neighbours, so the faces come out even: slivers shade as teeth along a rounded edge
		near, count = np.zeros_like(p), np.zeros(len(p))
		for a, b in (e.T, e.T[::-1]):
			np.add.at(near, a, p[b])
			np.add.at(count, a, 1)
		shift = near / count[:, None] - p
		p, out_ = laid(p + 0.6 * (shift - (shift * out_).sum(1)[:, None] * out_), 2)
	q = p[i]
	other = np.abs(field((q[:, 1] + q[:, 3]) / 2)) < np.abs(field((q[:, 0] + q[:, 2]) / 2)) - cell * 1e-3        # cut each along the diagonal that lies nearer the surface, or a rounded edge shows as teeth
	q = np.where(other[:, None, None], np.roll(q, -1, 1), q)
	return real(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]))


def joined(a, b, k):
	# Two fields' bodies as one, their join filled to a radius of about k
	h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
	return b + (a - b) * h - k * h * (1 - h)


def shared(a, b, k):
	# What two fields' bodies have in common, its edge rounded
	return -joined(-a, -b, k)


def capsule(p, a, b, ra, rb=None):
	a, b = np.asarray(a, float), np.asarray(b, float)
	t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
	return np.linalg.norm(p - a - t[:, None] * (b - a), axis=1) - (ra + (np.asarray(rb if rb is not None else ra) - ra) * t)


def outlined(u, v, outline):
	# How far places stand outside an outline, below 0 within it
	q = np.asarray(outline, float)
	n = np.roll(q, -1, 0)
	p = np.stack([u, v], -1)
	best, inside = np.full(len(p), np.inf), np.zeros(len(p), bool)
	for a, b in zip(q, n):
		e, w = b - a, p - a
		t = np.clip(w @ e / (e @ e), 0, 1)
		best = np.minimum(best, ((w - t[:, None] * e) ** 2).sum(1))
		cross = (a[1] <= p[:, 1]) != (b[1] <= p[:, 1])
		inside ^= cross & (p[:, 0] < a[0] + (p[:, 1] - a[1]) * e[0] / (e[1] if e[1] else 1))
	return np.where(inside, -1, 1) * np.sqrt(best)


def onto(field, start, way, far=4.0):
	# Where a line first meets a field's body, and the way its surface faces there
	way = unit(way)
	p = np.asarray(start, float) + np.linspace(0, far, 400)[:, None] * way
	hit = np.flatnonzero(field(p) < 0)
	if not len(hit):
		raise ValueError(f"nothing stands ahead of {start}")
	a, b = p[max(hit[0] - 1, 0)], p[hit[0]]
	for _ in range(20):
		c = (a + b) / 2
		a, b = (a, c) if field(c[None])[0] < 0 else (c, b)
	d = np.eye(3) * 0.06
	return b, unit(field(b + d) - field(b - d))
