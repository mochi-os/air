# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""The castings the hands close on: the stick's grip and the two throttle grips.

A grip is one casting whose surfaces run into each other (a column into a bowl, a housing into a column, a finger
groove into a flank), which no loft of sections holds. Each is described here as solids in the grip's own frame,
inches, joined or cut in turn with a blend's radius (facts.json: layout.panel stick and throttles, `casting`),
and meshed from the distance to them: field() is negative inside, and cast() lays a net of quads on its zero.

Every solid is a dictionary: `solid` names its kind (SOLIDS), `cut` takes it away in place of adding it, `blend` is
the radius it runs into what stands before it with, and `in` a frame of its own ({"origin", "turns": [[axis,
degrees], ...]}: its points turned about the grip's axes in order, then stood on the origin).
"""
import numpy as np


# ---- distances: each takes a solid and points (n, 3) and gives how far outside it each lies ----

def rounded(sides, radius):
	# the distance to the corner two or three slabs make, its edges rounded: sides (n, k) each slab's own distance
	q = sides + radius
	return np.sqrt((np.maximum(q, 0.0) ** 2).sum(1)) + np.minimum(q.max(1), 0.0) - radius


def met(a, b, blend):
	# two distances joined, the crease between them filled to a blend's radius
	if blend <= 0:
		return np.minimum(a, b)
	h = np.maximum(blend - np.abs(a - b), 0.0) / blend
	return np.minimum(a, b) - h * h * blend * 0.25


def superellipse(a, b, reach, side, k):
	# how far outside a superellipse's quarter a point (a, b) lies: its measure less one over that measure's slope,
	# so an offset of it is as thick all round
	u, v = np.maximum(a / reach, 1e-6), np.maximum(b / side, 1e-6)
	e = (u ** k + v ** k) ** (1.0 / k)
	slope = np.sqrt((e ** (1 - k) * u ** (k - 1) / reach) ** 2 + (e ** (1 - k) * v ** (k - 1) / side) ** 2)
	return (e - 1.0) / np.maximum(slope, 0.3 / np.maximum(reach, side))


def section(across, along, reach, side, round_fore, round_aft):
	# the distance to a section's outline about its middle: along to its reach either way, across to its side, its
	# corners rounded
	r = np.minimum(np.where(along >= 0, round_fore, round_aft), np.minimum(reach, side))
	a, b = np.abs(along) - reach + r, np.abs(across) - side + r
	return np.sqrt(np.maximum(a, 0.0) ** 2 + np.maximum(b, 0.0) ** 2) + np.minimum(np.maximum(a, b), 0.0) - r


def eased(rows, along, steps):
	# rows of numbers read as curves through them (each column a monotone cubic over `along`, which never overshoots
	# between two rows), `steps` rows to each one given
	rows, x = np.array(rows, float), np.array(along, float)
	h = np.diff(x)
	slope = np.diff(rows, axis=0) / h[:, None]
	m = np.zeros_like(rows)
	if len(rows) > 2:
		w1, w2 = (2 * h[1:] + h[:-1])[:, None], (h[1:] + 2 * h[:-1])[:, None]
		same = slope[:-1] * slope[1:] > 0
		a, b = np.where(same, slope[:-1], 1.0), np.where(same, slope[1:], 1.0)
		m[1:-1] = np.where(same, (w1 + w2) / (w1 / a + w2 / b), 0.0)
	m[0], m[-1] = slope[0], slope[-1]
	out = []
	for k in range(len(h)):
		t = (np.arange(steps) / steps)[:, None]
		out.append((2 * t ** 3 - 3 * t ** 2 + 1) * rows[k] + (t ** 3 - 2 * t ** 2 + t) * h[k] * m[k] + (3 * t ** 2 - 2 * t ** 3) * rows[k + 1] + (t ** 3 - t ** 2) * h[k] * m[k + 1])
	return np.concatenate([*out, rows[-1:]])


def curve(rows, x):
	# a line given as [place, value] rows, read as a curve through them
	rows = np.array(rows, float)
	return np.interp(x, *eased(rows, rows[:, 0], 6).T)


def limb(s, p):
	# a limb through sections: each row [aft point's height and reach, fore point's, middle across, half across]
	# lies in the plane through its two points and the across axis; between two rows the section is the one the
	# point's share of the way from one plane to the next gives, its corners rounded by the row's last two (fore,
	# aft)
	rows = np.array(s["rows"], float)
	middles = (rows[:, 0:2] + rows[:, 2:4]) / 2
	rows = eased(rows, np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(middles, axis=0), axis=1))]), s.get("steps", 4))
	aft, fore, middle, half = rows[:, 0:2], rows[:, 2:4], rows[:, 4], rows[:, 5]
	centre, reach = (aft + fore) / 2, np.linalg.norm(fore - aft, axis=1) / 2
	ahead = (fore - aft) / (2 * reach[:, None])
	up = np.stack([ahead[:, 1], -ahead[:, 0]], 1)
	flat, across = p[:, :2], p[:, 2]
	over = flat @ up.T - (centre * up).sum(1)   # each row's plane's distance under the point
	count = len(rows)
	under = over < 0
	index = np.where(under.any(1), np.clip(under.argmax(1) - 1, 0, count - 2), count - 2)   # the last row under the first one the point is under
	n = np.arange(len(p))
	low, high = over[n, index], over[n, index + 1]
	t = np.clip(low / np.where(np.abs(low - high) < 1e-9, 1.0, low - high), 0.0, 1.0)
	mix = lambda v: v[index] + (v[index + 1] - v[index]) * (t[:, None] if v.ndim == 2 else t)
	c, r, f = mix(centre), mix(reach), mix(ahead)
	f = f / np.linalg.norm(f, axis=1)[:, None]
	along = ((flat - c) * f).sum(1)
	h, m = mix(half), mix(middle)
	first, last = mix(rows[:, 6]), mix(rows[:, 7])
	d = section(across - m, along, r, h, first, last)
	ends = np.maximum(-over[:, 0], over[:, -1])
	return rounded(np.stack([d, ends], 1), s.get("round", 0.05))


def stack(s, p):
	# sections stood one over another along the first axis: rows [height, fore, aft, right, left], each reach a
	# place on its axis (the second, and the third across); an exponent's superellipse about the row's middle
	rows = np.array(s["rows"], float)
	if len(rows) > 2:
		rows = eased(rows, np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(rows[:, :2], axis=0), axis=1))]), 4)
	z = np.clip(p[:, 0], rows[0, 0], rows[-1, 0])
	fore, aft, right, left = (np.interp(z, rows[:, 0], rows[:, k]) for k in (1, 2, 3, 4))
	# the middle where the section is widest: this share of the way from its aft edge to its fore
	middle = aft + (fore - aft) * s.get("middle", 0.5)
	centre = (right + left) / 2
	along, across = p[:, 1] - middle, p[:, 2] - centre
	half = (right - left) / 2
	k = np.where(along >= 0, s["exponents"][0], s["exponents"][1])
	reach = np.where(along >= 0, fore - middle, middle - aft)
	return superellipse(np.abs(along), np.abs(across), reach, half, k)


def bowl(s, p):
	# the stick's head in its face's frame (out of the face, toward the hood, across): the bowl's sections up to
	# the face, and round the face a lip, a band proud of the bowl, from the step (`step`: [toward the hood, out],
	# where the band starts) up to its rim (`rim`: its left and right sides' heights, each [toward the hood, out])
	face = {**s, "rows": [[-1.0, *s["rows"][-1][1:]], [1.0, *s["rows"][-1][1:]]]}
	body = rounded(np.stack([stack(s, p), p[:, 0], s["rows"][0][0] - p[:, 0]], 1), 0.02)
	edge = stack(face, p)
	left, right = (np.interp(p[:, 1], *np.array(s["rim"][k], float).T) for k in ("left", "right"))
	share = np.clip((p[:, 2] - s["rim"]["from"]) / (s["rim"]["to"] - s["rim"]["from"]), 0.0, 1.0)
	share = share * share * (3 - 2 * share)
	top = left + (right - left) * share
	step = np.interp(p[:, 1], *np.array(s["step"], float).T)
	lip = rounded(np.stack([edge - s["proud"], step - p[:, 0], p[:, 0] - top, -(edge + s["wall"])], 1), 0.035)
	return met(body, lip, 0.04)


def polygon(outline, q):
	# the distance to a closed outline (m, 2), negative inside
	a = np.array(outline, float)
	b = np.roll(a, -1, 0)
	d = np.full(len(q), np.inf)
	inside = np.zeros(len(q), bool)
	for (ax, ay), (bx, by) in zip(a, b):
		ex, ey = bx - ax, by - ay
		wx, wy = q[:, 0] - ax, q[:, 1] - ay
		t = np.clip((wx * ex + wy * ey) / max(ex * ex + ey * ey, 1e-12), 0.0, 1.0)
		d = np.minimum(d, (wx - ex * t) ** 2 + (wy - ey * t) ** 2)
		inside ^= ((ay > q[:, 1]) != (by > q[:, 1])) & (q[:, 0] < ex * (q[:, 1] - ay) / (by - ay if by != ay else 1e-12) + ax)
	return np.where(inside, -np.sqrt(d), np.sqrt(d))


def plate(s, p):
	# an outline on two axes (`axes`) carried between two places on the third (`span`), its edges rounded
	i, j = s["axes"]
	k = 3 - i - j
	low, high = s["span"]
	return rounded(np.stack([polygon(s["outline"], p[:, [i, j]]), np.abs(p[:, k] - (low + high) / 2) - (high - low) / 2], 1), s.get("round", 0.04))


def shell(s, p):
	# a throttle grip's body: its side's outline (length, height), as tall at each place across as `crest` gives
	# (across, height; the outline drawn as tall as `height`), between its inboard end and its outboard, which
	# leans over from a height ([place, from height, degrees])
	top = curve(s["crest"], p[:, 1])
	low = s.get("base", 0.0)   # below it the outline keeps its height
	z = np.where(p[:, 2] > low, low + (p[:, 2] - low) * (s["height"] - low) / (top - low), p[:, 2])
	side = polygon(s["outline"], np.stack([p[:, 0], z], 1))
	ends = []
	for name, sign in (("inboard", 1), ("outboard", -1)):
		place, over, lean = s[name]
		slope = np.tan(np.radians(lean))
		ends.append(((p[:, 1] - place) * sign + np.maximum(p[:, 2] - over, 0.0) * slope * sign) / np.sqrt(1 + slope * slope))
	return rounded(np.stack([side, *ends], 1), s.get("round", 0.04))


def swell(s, p):
	# the rounded bulge on a grip's inboard end beside its switches: over the plane at `plane` it stands `height`
	# ([height up the grip, proud]) just ahead of the line its foot follows (`line`: [height, length]), rising over
	# `rise`, and falls away in a quarter round to the grip's own front (`front`: [height, length])
	z = p[:, 2]
	foot, front, peak = curve(s["line"], z), curve(s["front"], z), curve(s["height"], z)
	t = np.clip((p[:, 0] - foot) / s["rise"], 0.0, 1.0)
	up = t * t * (3 - 2 * t)
	u = np.clip((p[:, 0] - foot - s["rise"]) / np.maximum(front - foot - s["rise"], 0.05), 0.0, 1.0)
	fall = np.sqrt(np.maximum(1 - u ** s.get("fall", 2.2), 0.0))
	proud = p[:, 1] - s["plane"] - peak * up * fall
	return rounded(np.stack([proud * 0.6, p[:, 0] - front, foot - p[:, 0], -z, z - s["height"][-1][0], s["plane"] - 0.3 - p[:, 1]], 1), 0.03)


def rod(s, p):
	# a round bar between two points, its ends' edges rounded
	a, b = np.array(s["from"], float), np.array(s["to"], float)
	axis = b - a
	length = np.linalg.norm(axis)
	axis /= length
	along = (p - a) @ axis
	out = np.linalg.norm(p - a - along[:, None] * axis, axis=1)
	return rounded(np.stack([out - s["radius"], np.abs(along - length / 2) - length / 2], 1), s.get("round", 0.04))


SOLIDS = {"limb": limb, "stack": stack, "bowl": bowl, "plate": plate, "shell": shell, "swell": swell, "rod": rod}


def turned(frame):
	# a solid's own frame's axes, as columns, from its turns about the grip's axes in order
	m = np.eye(3)
	for axis, degrees in frame.get("turns", []):
		c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
		i, j = [(1, 2), (2, 0), (0, 1)][axis]
		r = np.eye(3)
		r[i, i], r[j, j], r[j, i], r[i, j] = c, c, s, -s
		m = r @ m
	return m


def field(solids, p):
	# how far outside the casting each point lies, its solids joined and cut in their order
	d = np.full(len(p), np.inf)
	for s in solids:
		if s["solid"] not in SOLIDS:
			raise ValueError(f"no solid {s['solid']}")
		q = p
		if "in" in s:
			q = (p - np.array(s["in"]["origin"], float)) @ turned(s["in"])
		e = SOLIDS[s["solid"]](s, q)
		d = -met(-d, e, s.get("blend", 0.0)) if s.get("cut") else met(d, e, s.get("blend", 0.0))
	return d


def cast(solids, low, high, cell):
	# the casting's surface as a net of quads (vertices, faces): a vertex in each cell its surface crosses, at the
	# middle of the crossings on the cell's edges, then drawn onto the surface along the field's slope; a face
	# round each grid edge the surface crosses, facing out. The same solids give the same net
	low, high = np.array(low, float), np.array(high, float)
	n = np.ceil((high - low) / cell).astype(int) + 1
	# the field read in blocks of cells, and point by point only in those the surface may cross
	side = 6
	blocks = np.ceil(n / side).astype(int)
	middles = np.stack(np.meshgrid(*[low[k] + cell * (side * np.arange(blocks[k]) + (side - 1) / 2) for k in range(3)], indexing="ij"), -1).reshape(-1, 3)
	rough = np.concatenate([field(solids, middles[i: i + 50000]) for i in range(0, len(middles), 50000)]).reshape(blocks)
	d = np.repeat(np.repeat(np.repeat(rough, side, 0), side, 1), side, 2)[:n[0], :n[1], :n[2]].copy()
	near = np.argwhere(np.abs(d) < 2.0 * cell * side * 0.87)
	for i in range(0, len(near), 100000):
		g = near[i: i + 100000]
		d[tuple(g.T)] = field(solids, low + cell * g)
	inside = d < 0
	if inside[0].any() or inside[-1].any() or inside[:, 0].any() or inside[:, -1].any() or inside[:, :, 0].any() or inside[:, :, -1].any():
		raise ValueError("the casting reaches out of its box")
	total, count = np.zeros((*(n - 1), 3)), np.zeros(n - 1)
	corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
	cut = lambda c: tuple(slice(c[k], n[k] - 1 + c[k]) for k in range(3))
	for a in corners:
		for k in range(3):
			if a[k]:
				continue
			b = tuple(a[m] + (m == k) for m in range(3))
			da, db = d[cut(a)], d[cut(b)]
			crossed = (da < 0) != (db < 0)
			t = np.where(crossed, da / np.where(crossed, da - db, 1.0), 0.0)
			for m in range(3):
				total[..., m] += np.where(crossed, a[m] + (t if m == k else 0.0), 0.0)
			count += crossed
	held = count > 0
	index = np.full(n - 1, -1)
	index[held] = np.arange(held.sum())
	at = np.argwhere(held)
	vertices = low + cell * (at + total[held] / count[held][:, None])
	reach = vertices.copy()
	for _ in range(5):
		value = field(solids, reach)
		slope = np.stack([(field(solids, reach + e) - value) / 0.001 for e in np.eye(3) * 0.001], 1)
		size = np.maximum((slope ** 2).sum(1), 0.05)
		move = np.clip(-(value / size)[:, None] * slope, -0.3 * cell, 0.3 * cell)
		reach = np.clip(reach + move, vertices - 0.6 * cell, vertices + 0.6 * cell)
	faces = []
	for k in range(3):
		i, j = (k + 1) % 3, (k + 2) % 3
		a = [slice(None)] * 3
		b = [slice(None)] * 3
		a[k], b[k] = slice(0, -1), slice(1, None)
		crossed = inside[tuple(a)] != inside[tuple(b)]
		g = np.argwhere(crossed)
		quads = []
		for di, dj in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
			c = g.copy()
			c[:, i] += di
			c[:, j] += dj
			quads.append(index[tuple(c.T)])
		quads = np.stack(quads, 1)
		out = inside[tuple(g.T)]
		quads[~out] = quads[~out][:, ::-1]
		faces.append(quads)
	return reach, np.concatenate(faces)
