# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's nodes: the shapes of airframe.py and surfaces.py as faces, cut into
# the parts that move, with the joints they move on (claude/plans/air-j20.md,
# Contract). A node's faces stand where they are on the jet at rest (gear stowed,
# surfaces neutral, doors, bays and canopy shut), in Blender's axes; build.py sets each
# on its joint. Places here are in the facts' frame: metres aft of the nose tip,
# up, out to starboard. numpy only.
import functools
import math

import numpy as np

import airframe as shape
import aft, bays, cockpit, fairings, fittings, gear, mesh, stores, surfaces, wells
from mesh import Part, cap, ladder, loft
from shapes import Maker

ORIGIN = 12.4      # the engine's origin: metres aft of the nose tip, at its height, on the centreline (Contract, Frame)
FACTS = shape.FACTS
SIDES = {"left": -1, "right": 1}


def metres(p):
	# The facts' frame (aft, up, out) in Blender's axes: x forward, y to port, z up
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], -p[..., 2], p[..., 1]], -1)


def back(p):
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], p[..., 2], -p[..., 1]], -1)


def turned(grid, side):
	# A starboard grid on its own side
	return np.asarray(grid, float) * [1, 1, SIDES[side]]


def take(part, *others):
	# Other parts' faces added to one
	part.__dict__.update(mesh.joining(part, *others).__dict__)


def solid(part, name, grid, finish, start, along=1, round_=1, ends=(True, True)):
	# A closed loft with both its ends shut by rungs either side of column `start`
	p = metres(grid)
	loft(part, name, p, finish, along, round_, closed=True)
	middle = p.mean((0, 1))
	for ring, wanted, end in ((p[0], ends[0], "fore"), (p[-1], ends[1], "aft")):
		if wanted:
			ladder(part, f"{name}.{end}", ring, start, finish if not callable(finish) else finish(0, 0), middle)


# --- body ---------------------------------------------------------------------------------------------------------
LID = FACTS["canopy"]["frame"][-1][0]            # where the canopy's lid ends
SKIN, OPEN = 30, 30      # columns over the top from the chine to the canopy's frame, and across the frame's opening


def cowl_stations():
	nose, box = surfaces.rooted()
	front = np.concatenate([np.arange(5.6, 12.0, 0.08), np.arange(5.6, 6.7, 0.025), np.arange(6.72, 7.5, 0.04), [7.72, 7.74], [LID - 0.01, LID]])
	return np.unique(np.round(np.concatenate([front, nose, box, [surfaces.LIPS[1] + 0.004, 17.87, 17.915], [17.98, 18.04, 18.1, 18.2, 18.3, 18.4, 18.43]]), 5))


@functools.lru_cache(maxsize=2)
def rim(which):
	# The canopy's frame or the edge of its glass (aft, out, up): its front edge one smooth curve from the apex to the corner,
	# the nearest to the measured points; its sides bowed through theirs
	p = np.array(FACTS["canopy"][which], float)
	front = k = int(np.flatnonzero(np.diff(p[:, 1]) < 0.5 * np.diff(p[:, 0]))[0])              # the front corner
	run, t = p[: k + 1], p[: k + 1, 1] / p[k, 1]
	fine = np.linspace(0, 1, 41)
	along = lambda x: np.stack([x**3 - x], -1)
	height = lambda x: np.stack([x**2 * (1 - x**2), x**4 * (1 - x**2)], -1)
	out = [None, fine * p[k, 1], None]
	for c, power, shape_ in ((0, 1, along), (2, 2, height)):
		plain = lambda x: run[0, c] + (run[-1, c] - run[0, c]) * x**power
		out[c] = plain(fine) + shape_(fine) @ np.linalg.lstsq(shape_(t), run[:, c] - plain(t), rcond=None)[0]
	# the aft edge the same, bending most at its apex: a hyperbola from the corner, the nearest to its points
	k = int(np.flatnonzero(np.diff(p[:, 1]) < -0.2 * np.diff(p[:, 0]))[0])
	(s, z, u), end = p[k:].T, p[-1, 0]
	bent = lambda x, r: (np.hypot(x, r) - r) / (math.hypot(z[0], r) - r)
	r = min(np.linspace(0.01, 0.4, 79), key=lambda r: float(((end - (end - s[0]) * bent(z, r) - s) ** 2).sum()))
	wide = np.linspace(1, 0, 41) ** 1.5 * z[0]
	tail = np.stack([end - (end - s[0]) * bent(wide, r), wide, np.interp(wide, z[::-1], u[::-1])], -1)
	along = np.linspace(p[front, 0], p[k, 0], 41)[1:-1]
	side = np.stack([along, *(shape.curved(p[front : k + 1], c)(along) for c in (1, 2))], -1)
	return np.vstack([np.stack(out, -1), side, tail])


def sweep(which):
	# The stations where an edge of the canopy is a round share of the way out, so that its rings draw its ends as curves
	p = rim(which)
	k = int(p[:, 1].argmax())
	out = np.array([0.0, 0.004, 0.012, 0.024, 0.04, 0.06, 0.085, 0.115, 0.15, 0.19, 0.24, 0.3])
	fore, aft_ = p[: k + 1], p[k:][::-1]
	return np.concatenate([np.interp(out, half[:, 1], half[:, 0]) for half in (fore, aft_)])


def nose_stations():
	# The hull's rings: finer round the canopy's ends and the hump, and one wherever a line turns, each kept only clear of
	# those named before it
	out = np.array([0.004, 0.012, LID - 0.004, LID, rim("frame")[0, 0], rim("glass")[0, 0], rim("glass")[-1, 0], 4.83, 4.91, 4.915, 4.925, 4.94, 4.97])
	regular = np.concatenate([[0.025, 0.045, 0.07, 0.1, 0.14, 0.19, 0.25, 0.32], np.arange(0.4, 2.6, 0.1), np.arange(2.6, 7.3, 0.05), np.arange(2.7, 3.3, 0.025), np.arange(5.3, 6.7, 0.025)])
	for more, clear in ((np.concatenate([sweep("frame"), sweep("glass")]), 0.002), (regular, 0.008)):
		for s in more:
			if np.abs(out - s).min() > clear:
				out = np.append(out, s)
	return np.unique(np.round(out, 4))


NOSE = nose_stations()


def framed(s):
	# How far out the canopy's frame stands at stations: 0 ahead of it. Behind it the same column opens out again over the hump
	# and the back, 0.3 m out
	f = rim("frame")
	t = np.clip((s - LID) / 0.5, 0, 1)
	return np.where(s < f[0, 0], 0, np.where(s > f[-1, 0], 0.3 * t * t * (3 - 2 * t), np.interp(s, f[:, 0], f[:, 1])))


def topped(grid, first, stations):
	# A half skin whose columns past `first` (the chine) are respaced so that one runs along the canopy's frame: SKIN columns up
	# to it, OPEN across what it covers
	out = []
	for ring, s, edge in zip(grid, stations, framed(stations)):
		top = shape.humped(ring[first:])
		k = min(int(np.flatnonzero(top[:, 2] >= edge)[-1]), len(top) - 2)      # the last column outside the frame
		if edge > 0:
			t = (top[k, 2] - edge) / max(top[k, 2] - top[k + 1, 2], 1e-9)
			corner = top[k] + (top[k + 1] - top[k]) * t
			one, two = np.vstack([top[: k + 1], corner]), np.vstack([corner, top[k + 1 :]])
		else:
			one, two = top, np.repeat(top[-1:], 2, 0)
		out.append(np.vstack([ring[:first], mesh.even(one, SKIN), mesh.even(two, OPEN)[1:]]))
	return np.array(out)


def columns(which):
	# Where each named corner of a half section lies among its columns: its middle one. The cowl's edge stands twice
	if which == "nose":
		return shape.slot(shape.HULL)
	k = shape.COWL.index("edge")
	return shape.slot(shape.COWL[:k] + ("edge_under", "edge_over") + shape.COWL[k + 1 :])


@functools.lru_cache(maxsize=1)
def skins():
	# The hull's and the cowl's half skins, starboard, with the same columns over the top
	stations = cowl_stations()
	cowl = topped(shape.Body("cowl").grid(stations), columns("cowl")["chine"], stations)
	return topped(shape.hull(NOSE), columns("nose")["chine"], NOSE), aft.reshaped(cowl, columns("cowl"))


def crossing(grid):
	# Where each column of a starboard grid passes the lips' plane, between the rings either side as a cut puts it
	d = lips(metres(grid))
	out = []
	for j in range(grid.shape[1]):
		i = int(np.flatnonzero(d[:-1, j] * d[1:, j] <= 0)[0])
		t = d[i, j] / (d[i, j] - d[i + 1, j])
		out.append(grid[i, j] + (grid[i + 1, j] - grid[i, j]) * t)
	return np.array(out)


def severed(part):
	# The edge a cut along the lips' plane left: {corner: its neighbours along it}, facts' frame
	v, count, links = back(np.array(part.vertices)), {}, {}
	near = np.abs(lips(np.array(part.vertices))) < 1e-6
	for face in part.faces:
		for a, b in zip(face, np.roll(face, -1).tolist()):
			if near[a] and near[b]:
				count[min(a, b), max(a, b)] = count.get((min(a, b), max(a, b)), 0) + 1
	for (a, b), n in count.items():
		if n == 1:
			a, b = (tuple(np.round(v[k], 6)) for k in (a, b))
			links.setdefault(a, []).append(b)
			links.setdefault(b, []).append(a)
	return links


def between(links, a, b):
	# The corners a cut's edge runs through from one place on it to the next, each with how far along it stands; none where it
	# runs straight there
	a, b = (min(links, key=lambda k: np.linalg.norm(np.subtract(k, p))) for p in (a, b))
	path, todo = {a: None}, [a]
	while todo and b not in path:
		at = todo.pop(0)
		for k in links[at]:
			if k not in path:
				path[k] = at
				todo.append(k)
	if a == b or b not in path:
		return []
	way = [b]
	while way[-1] != a:
		way.append(path[way[-1]])
	way = np.array(way[::-1])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(way, axis=0), axis=1))])
	return list(zip(way[1:-1], along[1:-1] / along[-1])) if along[-1] < 1.2 * np.linalg.norm(way[-1] - way[0]) else []


def intake(part, hull, cowl, edges):
	# The lip and the passage behind it to the engine's face, both sides: rings round the mouth, along the cowl's edge from
	# the lower corner round to the upper one and back down the bump. edges: what the cut left of the hull and of the cowl,
	# whose every corner the passage's own edge passes through: between two of their columns the cut bows
	h, c = columns("nose"), columns("cowl")
	one, two = crossing(cowl[:, c["bilge"] : c["chine"] + 1]), crossing(hull[:, h["bilge"] : h["chine"] + 1])[::-1]
	ring = np.vstack([one, two[1:-1]])
	n = len(one)
	middle = ring.mean(0)
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([ring, ring[:1]]), axis=0), axis=1))])
	at = lambda by: np.stack([np.interp((along[:-1] + by) % along[-1], along, np.r_[ring[:, k], ring[0, k]]) for k in range(3)], -1)
	ahead = at(0.02) - at(-0.02)                                     # over a real length: some of the skin's columns nearly meet here
	inward = np.cross(ahead, shape.MOUTH[[0, 2, 1]])                 # in the lips' plane, towards the opening
	inward /= np.maximum(np.linalg.norm(inward, axis=1), 1e-9)[:, None]
	inward *= np.sign(((middle - ring) * inward).sum(1).mean())
	lip = np.zeros(len(ring))
	lip[:n] = 1                                                      # the cowl's edge has a thickness; the bump runs straight in
	lip[[0, n - 1]] = 0.0
	face, r = np.array(FACTS["duct"]["face"]["at"]), FACTS["duct"]["face"]["radius"]
	thick = FACTS["duct"]["lip"]
	angle = np.unwrap(np.arctan2(ring[:, 1] - middle[1], ring[:, 2] - middle[2]))
	way = np.sign(angle[-1] - angle[0])                               # always onward round the passage, though the mouth's edge steps back in places
	angle = way * (np.maximum.accumulate(angle * way) + np.minimum.accumulate((angle * way)[::-1])[::-1]) / 2
	angle = 0.94 * angle + 0.06 * (angle[0] + way * np.linspace(0, 2 * np.pi, len(angle), endpoint=False))
	step = lambda by, back_: ring + (inward * by + [back_, 0, 0]) * lip[:, None]
	follow = [1.0] * 5                                                # how much of the edge's bow each ring keeps
	rings = [ring, step(thick * 0.3, -thick * 0.5), step(thick, -thick * 0.7), step(thick * 1.9, 0.0), step(thick * 2.5, 0.06) + [0.06, 0, 0] * (1 - lip[:, None])]
	start = rings[-1]
	low, high, near, far, power = (shape.curved(FACTS["duct"]["bounds"], k) for k in range(1, 6))
	first = FACTS["duct"]["bounds"][0][0]
	turn_ = lambda f, k: np.sign(f) * np.abs(f) ** (2 / k)
	for t in np.linspace(0, 1, 40)[1:]:
		s = start[:, 0] + (face[0] - start[:, 0]) * t
		e = np.clip((s - start[:, 0]) / (first - start[:, 0]), 0, 1)
		e = (e * e * (3 - 2 * e))[:, None]
		u = np.maximum(s, first)
		k = power(u)
		p = np.stack([(low(u) + high(u)) / 2 + (high(u) - low(u)) / 2 * turn_(np.sin(angle), k), (near(u) + far(u)) / 2 + (far(u) - near(u)) / 2 * turn_(np.cos(angle), k)], -1)
		p = start[:, 1:] * (1 - e) + p * e
		rings.append(np.column_stack([s, p]))
		follow.append(1 - e)
	grid, whole = [], n
	for j in range(len(ring)):
		k = (j + 1) % len(ring)
		grid.append([r[j] for r in rings])
		for p, f in between(edges[1] if j < n - 1 else edges[0], ring[j], ring[k]):
			off = p - ring[j] * (1 - f) - ring[k] * f
			grid.append([r[j] * (1 - f) + r[k] * f + off * (w if np.isscalar(w) else (w[j] * (1 - f) + w[k] * f)) for r, w in zip(rings, follow)])
			whole += j < n - 1
	n, rings = whole, np.array(grid).transpose(1, 0, 2)
	for side in SIDES:
		g = metres(turned(rings, side))
		loft(part, f"duct_{side}", g, lambda i, j: "edge" if i < 3 and j < n - 1 else "duct", closed=True, inward=True)
		cap(part, f"face_{side}", g[-1], "dark", metres(turned(face + [2, 0, 0], side)))


def pane(part, name, corners, finish, glass, rim, depth, inside):
	# A flat many-sided face in a frame: the frame's face, its reveal in pale sealant, and the glass set back in it. rim: the
	# frame's width all round, or the glass's own corners and how round they are
	p = np.asarray(corners, float)
	middle = p.mean(0)
	n = np.cross(p - middle, np.roll(p, -1, 0) - middle).sum(0)
	n /= np.linalg.norm(n)
	n *= np.sign(n @ (middle - np.asarray(inside, float)))
	if not np.isscalar(rim):
		square, turn = rim
		square = np.array([v - n * ((v - middle) @ n) for v in np.asarray(square, float)])
		ring = []      # each corner's arc, its middle point shared by the two sides
		for k in range(len(square)):
			a, b, c = square[k - 1], square[k], square[(k + 1) % len(square)]
			u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
			half = np.arccos(np.clip(u @ v, -1, 1)) / 2
			centre, out = b + (u + v) / np.linalg.norm(u + v) * turn / np.sin(half), -(u + v) / np.linalg.norm(u + v)
			side = u - out * (u @ out)
			side /= np.linalg.norm(side)
			ring.append([centre + (out * np.cos(t) + side * np.sin(t)) * turn for t in np.linspace(1, -1, 5) * (np.pi / 2 - half)])
		for k in range(len(p)):
			m = (k + 1) % len(p)
			flat(part, f"{name}.rim.{k}", [p[k], p[m], ring[m][0], ring[k][4]], finish, n)
			for at, arc in ((p[k], ring[k][2:]), (p[m], ring[m][:3])):      # the corners, in faces that are not hollow
				for a, b in zip(arc, arc[1:]):
					flat(part, f"{name}.rim.{k}", [at, a, b], finish, n)
		edge = [v for r in ring for v in r]
		for k, (a, b) in enumerate(zip(edge, edge[1:] + edge[:1])):
			flat(part, f"{name}.reveal.{k}", [a, b, b - n * depth, a - n * depth], "leg", middle - (a + b) / 2)
		flat(part, f"{name}.glass", [v - n * depth for v in edge], glass, n)
		return
	q = []
	for k in range(len(p)):      # each side moved in by the frame's width
		a, b, c = p[k - 1], p[k], p[(k + 1) % len(p)]
		u, v = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
		one, two = np.cross(n, u), np.cross(n, v)
		one, two = (w * np.sign(w @ (middle - b)) for w in (one, two))
		q.append(b + (one + two) * rim / (1 + one @ two))
	q = np.array(q)
	back_ = q - n * depth
	for k in range(len(p)):
		m = (k + 1) % len(p)
		for name_, quad, away in (("rim", [p[k], p[m], q[m], q[k]], n), ("reveal", [q[k], q[m], back_[m], back_[k]], middle - (q[k] + q[m]) / 2)):
			flat(part, f"{name}.{name_}.{k}", quad, finish if name_ == "rim" else "leg", away)
	flat(part, f"{name}.glass", back_, glass, n)


def flat(part, name, corners, finish, facing, copy=0):
	# One flat face looking a given way, places in the facts' frame
	v, way = metres(corners), metres(facing) - metres([0, 0, 0])
	n = np.cross(v[1] - v[0], v[2] - v[0])
	if len(v) > 3:
		n = n + np.cross(v[2] - v[0], v[3] - v[0])
	face = list(range(len(v)))
	u = (v[1] - v[0]) / np.linalg.norm(v[1] - v[0])
	w = np.cross(n / np.linalg.norm(n), u)
	if n @ way < 0:
		face = face[::-1]
	at = [(float((x - v[0]) @ u), float((x - v[0]) @ w)) for x in v]
	part.add(v, [face], finish, [[at[i] for i in face]], name, copy, False)


def sensor(part):
	# The faceted housing under the chin: two panes forward either side of a rib, two at the sides, a fairing behind them
	f = {k: np.array(v, float) for k, v in FACTS["sensor"].items() if isinstance(v, list) and len(v) == 3}
	inside = np.array([2.25, -0.6, 0])
	glass, turn = {k: np.array(v, float) for k, v in FACTS["sensor"]["glass"].items() if k != "round"}, FACTS["sensor"]["glass"]["round"]
	on = lambda a, b: a + (a - b) * 0.05 / (a - b)[1]      # an upper corner carried on into the nose along its own edge
	for side, sign in SIDES.items():
		p = {k: v * [1, 1, sign] for k, v in f.items()}
		a, b, c, face = on(p["high"], p["low"]), p["low"], on(p["tip"], p["low"]), {k: v * [1, 1, sign] for k, v in glass.items()}
		pane(part, f"sensor_front_{side}", [on(p["front"], p["rib"]), a, b, p["rib"]], "housing", "sensor", (face["front"], turn), 0.004, inside)
		cut = lambda t: b + (c - b) * t
		top, foot = FACTS["sensor"]["side"]                 # how far along its upper and lower edges the side pane reaches
		pane(part, f"sensor_side_{side}", [a, a + (c - a) * top, cut(foot), b], "housing", "sensor", (face["side"], turn), 0.004, inside)
		flat(part, f"sensor_cheek_{side}", [a + (c - a) * top, c, cut(foot)], "housing", [0, -0.5, sign])
		n = np.cross(c - a, b - a)
		n *= np.sign(n[2] * sign) / np.linalg.norm(n)
		bolt = np.array([*FACTS["sensor"]["bolt"], 0.0])
		bolt[2] = a[2] - (bolt - a)[:2] @ n[:2] / n[2]
		make = Maker(part)
		make.turned(f"sensor_bolt_{side}", bolt - n * 0.004, n, [(0, 0.014), (0.0055, 0.014), (0.0055, 0.0095), (0.003, 0.009)], "leg", sides=16, recess="leg")
		flat(part, f"sensor_tail_{side}", [c, on(p["aft"], p["bottom"]), p["bottom"], b], "housing", [0.6, -1, 0.3 * sign])
	low, other = f["low"], f["low"] * [1, 1, -1]
	point, wide = glass["foot"]
	pane(part, "sensor_foot", [f["rib"], low, other], "housing", "sensor", ([point, wide, wide * [1, 1, -1]], turn / 2), 0.003, inside)
	flat(part, "sensor_heel", [low, f["bottom"], other], "housing", [0, -1, 0])


def lips(p):
	# How far points in Blender's axes lie behind the intakes' lips, along the plane's normal
	q = back(p)
	return (q[..., 0] - shape._middle[0]) * shape.MOUTH[0] + (np.abs(q[..., 2]) - shape._middle[1]) * shape.MOUTH[1] + (q[..., 1] - shape._middle[2]) * shape.MOUTH[2]


def body():
	part = Part()
	hull, cowl = skins()
	chine, under, over = columns("nose")["chine"], columns("cowl")["edge_under"], columns("cowl")["edge_over"]
	st = cowl_stations()
	bump = lambda i, j: columns("nose")["bilge"] <= j < chine and NOSE[i] > FACTS["bump"]["apex"][0] - 1e-6      # it wears the intake's pale paint, up to its front edge
	band = lambda i, j: None if under <= j < over and 12.1 < (st[i] + st[i + 1]) / 2 < surfaces.LIPS[1] else "skin"
	edges = {}
	for side in SIDES:
		whole = Part()
		loft(whole, f"nose_{side}", metres(turned(hull, side)), lambda i, j: None if j >= chine + SKIN - 1 and 2.68 < (NOSE[i] + NOSE[i + 1]) / 2 < LID else "edge" if bump(i, j) else "skin", along=3, round_=2, inside=metres([3.5, 0, 0]), short=True)
		front, _ = mesh.clip(whole, lips)
		take(part, front)
		edges[side] = [severed(front)]
		whole = Part()
		# the seam across the wing's root is shut by the wing
		loft(whole, f"cowl_{side}", metres(turned(cowl, side)), band, along=4, round_=2, inside=metres([12, -0.1, 0]), short=True)
		_, rear = mesh.clip(whole, lips)
		take(part, rear)
		edges[side].append(severed(rear))
	tip = np.vstack([hull[0], turned(hull[0], "left")[::-1][1:-1]])
	cap(part, "tip", metres(tip), "skin", metres([1.0, 0, 0]), True, middle=metres([0.0, 0.0, 0.0]))
	intake(part, hull, cowl, edges["right"])
	sensor(part)
	tail(part, cowl[-1])
	return part


def tail(part, last):
	# What the skin parts into: the booms, the valley's end between the nozzles, the housings' toothed ends and the pipes
	closing(part, last)
	solid(part, "wedge", aft.wedge(last), "skin", 0, ends=(False, True))
	spike = surfaces.boom([18.43, 18.6, 18.75, 18.9, 19.0, 19.13, 19.2, 19.3, 19.44, 19.5, 19.55, 19.565, 19.57, 19.69, 19.81, 19.94, 20.08, 20.18, 20.35, 20.5, 20.62, 20.8, 21.0, 21.2])
	skin, seal = aft.collar()
	inside, shelf = aft.pipe()
	for side in SIDES:
		solid(part, f"boom_{side}", turned(spike, side), "skin", 0, ends=(False, True))
		tooth(part, side)
		loft(part, f"housing_{side}", metres(turned(skin, side)), lambda i, j: "skin" if i < 4 else "dark", closed=True)
		loft(part, f"seal_{side}", metres(turned(seal, side)), lambda i, j: "seal" if i < 4 else "dark", closed=True)
		loft(part, f"pipe_{side}", metres(turned(inside, side)), lambda i, j: "petal_inner" if i < 3 else "burner", closed=True, inward=True)
		cap(part, f"pipe_{side}.fore", metres(turned(inside, side)[-1]), "dark", metres(turned(inside, side)[-1].mean(0) - [1, 0, 0]))
		hoops, cone, struts = aft.burner()
		for k, g in enumerate(hoops):
			loft(part, f"gutter_{side}.{k}", metres(turned(np.concatenate([g, g[:1]]), side)), "metal", closed=True)
		loft(part, f"cone_{side}", metres(turned(cone, side)), "metal", closed=True)
		for k, g in enumerate(struts):
			solid(part, f"strut_{side}.{k}", turned(g, side), "metal", 0)
		loft(part, f"shelf_{side}", metres(turned(shelf, side)), "dark", facing=[-1, 0, 0], closed=True)


def tooth(part, side):
	# The underside's pointed end between the body's side and the boom, where the gap beside the nozzle begins
	f, sign = FACTS["nacelle"]["tooth"], SIDES[side]
	root, foot = aft.beneath(18.43, np.array([2.43, 0.116]))[0], surfaces.corners(18.43)["low"]
	tip = [f["tip"], surfaces.corners(f["tip"])["low"][0], aft.flank(f["tip"]) - 0.006]
	low = np.array([[18.42, foot[0], foot[1] + 0.004], [18.42, root[1], root[0] - 0.01], tip]) * [1, 1, sign]
	high = low + [0, f["thick"], 0]
	flat(part, f"tooth_{side}.low", low, "skin", [0, -1, 0])
	flat(part, f"tooth_{side}.high", high, "skin", [0, 1, 0])
	flat(part, f"tooth_{side}.edge", [low[0], low[2], high[2], high[0]], "skin", [1, 0, sign])


def closing(part, ring):
	# The skin's last section shut outside the engine housings: the shelf, the outline's run
	# off a housing closed by the housing's own arc. Cut into triangles by ears
	s = float(ring[0, 0])
	half = ring[:, [2, 1]]
	outline = np.array([p for k, p in enumerate(half) if k == 0 or np.hypot(*(p - half[k - 1])) > 1e-6])
	round_ = aft.housing(s, 720)
	off = np.array([np.hypot(*(round_ - p).T).min() for p in outline]) > 0.004
	n = len(outline)
	runs, k0 = [], int(np.flatnonzero(~off)[0])
	order = [(k0 + k) % n for k in range(n + 1)]                    # from a point on the housing, round past the middle line
	for k in order:
		if off[k] and not (runs and runs[-1][-1] == (k - 1) % n):
			runs.append([k])
		elif off[k]:
			runs[-1].append(k)
	for index, run in enumerate(runs):
		if 0 in run or n - 1 in run:
			continue                                                      # the valley between the housings goes on behind (aft.wedge)
		first, last = (int(np.hypot(*(round_ - outline[k]).T).argmin()) for k in ((run[0] - 1) % n, (run[-1] + 1) % n))
		span = (first - last + 360) % 720 - 360                      # back along the housing the short way
		arc = round_[(last + np.linspace(0, span, max(abs(span) // 10, 2) + 1).round().astype(int)) % 720]
		shape_ = np.vstack([outline[run], arc])
		faces = mesh.ears(shape_)
		for side, sign in SIDES.items():
			v = metres(np.stack([np.full(len(shape_), s), shape_[:, 1], shape_[:, 0] * sign], -1))
			made = faces
			i, j, m = max(faces, key=lambda f: np.linalg.norm(np.cross(v[f[1]] - v[f[0]], v[f[2]] - v[f[0]])))
			if np.cross(v[j] - v[i], v[m] - v[i])[0] > 0:             # x runs forward: these faces look aft
				made = [f[::-1] for f in faces]
			part.add(v, made, "skin", [[tuple(shape_[i]) for i in f] for f in made], f"closing_{index}_{side}", smooth=False)


@functools.lru_cache(maxsize=1)
def foot():
	# Where the canopy's frame meets the skin, starboard, front to aft
	stations = NOSE[(NOSE >= 2.684) & (NOSE <= LID + 1e-6)]
	return topped(shape.hull(stations), columns("nose")["chine"], stations)[:, columns("nose")["chine"] + SKIN - 1]


@functools.cache
def lidded():
	# The canopy's outside, starboard: a ring from the frame's foot over its glass to the middle at every station, and how many of
	# each are the frame's
	c = FACTS["canopy"]
	stations = NOSE[(NOSE >= 2.684) & (NOSE <= LID + 1e-6)]
	foot_ = foot()
	crown = shape.curved(c["crown"])
	g = rim("glass")
	inside = (stations > g[0, 0]) & (stations < g[-1, 0])
	out, up = np.interp(stations, g[:, 0], g[:, 1]), np.interp(stations, g[:, 0], g[:, 2])
	top = crown(stations)
	out, up = np.where(inside, out, 0), np.where(inside, up, top)
	band, dome = 7, 25
	rings = []
	for s, f, y, z, t in zip(stations, foot_, out, up, top):
		edge = np.array([s, z, y])
		t_ = np.linspace(0, 1, band)[:, None]
		a = f + (edge - f) * t_
		# past the glass's ends the two sides meet over the middle in one round crest
		w = 1 - min(y / 0.15, 1.0)
		middle = np.array([s, z, y + 0.5 * (f[2] - y)])
		a += w * w * (3 - 2 * w) * (f * (1 - t_) ** 2 + 2 * middle * t_ * (1 - t_) + edge * t_**2 - a)
		w = np.sin(np.linspace(np.pi / 2, 0, dome))
		b = np.stack([np.full(dome, s), t - (t - z) * w ** c["arch"], y * w], -1)
		rings.append(np.vstack([a, b[1:]]))
	return np.array(rings), band


def canopy():
	# One piece: its frame, and the glass in it. What lies inside them is lid.py's
	part, (rings, band) = Part(), lidded()
	for side in SIDES:
		loft(part, f"canopy_{side}", metres(turned(rings, side)), lambda i, j: "frame" if j < band - 1 else "glass", inside=metres([4.3, 0.5, 0]), short=True)
	return part


def nozzle(side):
	# One engine's petals, open, with where every corner stands when they are shut (`shut`): one mesh, whose faces stay as they are
	both = []
	for shut in (False, True):
		part = Part()
		for k in range(FACTS["nozzle"]["petals"]):
			angle = 2 * math.pi * k / FACTS["nozzle"]["petals"]
			for name, made, finish in (("petal", aft.petal(angle, shut), "petal"), ("inner", aft.inner(angle, shut), "petal_inner")):
				for n, g in enumerate(made):
					inward = g.shape[1] // 2      # the outer petals' inner faces are bare
					solid(part, f"{name}_{n}_{side}_{k}", turned(g, side), finish if name == "inner" else lambda i, j, inward=inward: "petal_inner" if inward <= j < 2 * inward - 1 else "petal", 0)
		both.append(mesh.cleaned(part))
	if both[0].faces != both[1].faces:
		raise RuntimeError("the nozzle's petals are cut differently open and shut")
	both[0].shut = {"closed": both[1].vertices}
	return both[0]


def rigs():
	return [gear.nose(), gear.main("left"), gear.main("right")]


def closed():
	# Every part but the legs', the skin still whole
	out = {"body": body(), "canopy": canopy()}
	fixed, (moving, tip) = surfaces.fixed(), surfaces.slat()
	split = FACTS["wing"]["split"]
	inner = surfaces.tail(FACTS["wing"]["inner"]["at"][0][1], split - 0.004, 11, FACTS["wing"]["inner"]["at"])
	outer = surfaces.tail(split + 0.004, FACTS["wing"]["tip"] - 0.002, 11)
	canard, _ = surfaces.canard()
	fin, stub, _, ridge = surfaces.fin()
	ventral, _ = surfaces.ventral()
	canoes, lens = fairings.canoes(), fairings.lens()
	for side in SIDES:
		body_ = out["body"]
		p = metres(turned(fixed, side))
		loft(body_, f"wing_{side}", p, "skin", 2, 1, closed=True)
		cap(body_, f"wing_{side}.aft", p[-1], "skin", p.mean((0, 1)))      # its tip, hollow at the back where the aileron turns
		cove = metres(turned(fixed[0][44:55], side))                  # the flap's cove shut at the body
		cap(body_, f"cove_{side}", cove, "skin", cove.mean(0) + [0, SIDES[side], 0], middle=cove[[0, -1]].mean(0) * 0.5 + cove[5] * 0.5)
		solid(body_, f"stub_{side}", turned(stub, side), "skin", 0)
		solid(body_, f"ridge_{side}", turned(ridge, side), "skin", 0)
		solid(body_, f"ventral_{side}", turned(ventral, side), "edge", 0)
		for name, grid in (("flap_leading", moving), ("flap_leading_outer", tip), ("flap_trailing", inner), ("aileron", outer), ("canard", canard), ("fin", fin)):
			p = out[f"{name}_{side}"] = Part()
			solid(p, f"{name}_{side}", turned(grid, side), "skin", -6 if grid is inner else -0.5 if grid is fin else 0)      # no planes: the flap's inner end, its rungs square across it from its nose's middle, and the fin's foot
		p = metres(turned(lens, side))
		loft(body_, f"lens_{side}", p, "skin", closed=True)
		cap(body_, f"lens_{side}.middle", p[-1], "skin", p[0].mean(0) + [0, 0, 0.5], True)
		for (which, end), grid in canoes.items():
			solid(body_ if end == "fore" else out[f"{'flap_trailing' if which == 'inner' else 'aileron'}_{side}"], f"canoe_{which}_{end}_{side}", turned(grid, side), "skin", 0)
	fairings.press(out["body"])
	fairings.pod(out["body"])
	fairings.post(out["body"])
	out["body"] = mesh.sewn(mesh.stitched(mesh.cleaned(out["body"])))         # first, or a cut across a seam finds its cracks
	return {name: mesh.stitched(mesh.cleaned(p)) for name, p in out.items() if p.faces} | {f"nozzle_{side}": nozzle(side) for side in SIDES}


@functools.lru_cache(maxsize=1)
def whole():
	# (every node's part, the rigs of the legs, the bays and the fittings)
	out, legs = closed(), rigs()
	wells.nose(out["body"], legs[0])
	for rig, side in zip(legs[1:], ("left", "right")):
		wells.main(out["body"], rig, side)
	legs = [*legs, *bays.build(out["body"])]
	legs = [*legs, *fittings.build(out["body"])]
	for rig in legs:
		out.update({name: mesh.stitched(mesh.cleaned(p)) for name, p in rig.parts.items() if p.faces})
	out.update(stores.build()[0])
	torn(out)
	cockpit.add(out)
	return out, legs


def torn(out):
	# The wings' outer halves off the body, each a node of its own (points.sheds): what stands past where a wing that is shot
	# through parts, both ends closed
	ring = next(r for r in surfaces.fixed() if abs(r[0, 2] - surfaces.BREAK) < 1e-9)
	for side, sign in SIDES.items():
		out["body"], part = mesh.clip(out["body"], lambda v: -v[:, 1] * sign - surfaces.BREAK)
		end = metres(turned(ring, side))
		along = np.roll(end, -1, 0) - np.roll(end, 1, 0)
		within = np.stack([-along[:, 2], np.zeros(len(end)), along[:, 0]], 1) / np.linalg.norm(along[:, [0, 2]], axis=1)[:, None]
		within *= np.sign(((end.mean(0) - end) * within).sum())
		for half, way in ((out["body"], -1), (part, 1)):       # each end set back behind a lip: one in the seam's own plane flickers through it on a whole wing
			back = end + within * 0.0025 + [0, -way * sign * 0.004, 0]
			loft(half, f"break_{side}.lip", [end, back], "metal", closed=True, facing=[0, way * sign, 0])
			cap(half, f"break_{side}", back, "metal", back.mean(0) + [0, -way * sign, 0])
		# the fairing over the aileron's actuator spans the tear: its two halves are closed too, a little back from it
		over = np.array(sorted({part.vertices[i] for f, name in zip(part.faces, part.islands) if str(name).startswith("canoe_outer") for i in f if abs(-part.vertices[i][1] * sign - surfaces.BREAK) < 1e-6}))
		middle = (over.max(0) + over.min(0)) / 2
		round_ = over[np.argsort(np.arctan2(*((over - middle) / np.maximum(np.ptp(over, 0), 1e-9))[:, [2, 0]].T))]
		for half, way in ((out["body"], -1), (part, 1)):
			back = middle + (round_ - middle) * [0.99, 1, 0.9] + [0, -way * sign * 0.004, 0]
			cap(half, f"break_{side}.fairing", back, "metal", back.mean(0) + [0, -way * sign, 0])
		out[f"wing_outer_{side}"] = part


def assemble():
	return whole()[0]


# --- joints -------------------------------------------------------------------------------------------------------
class Joint:
	# A node that moves: its entry in the points file (None for one that only stands there), its place and the node it rides on
	def __init__(self, entry, origin, parent=None):
		self.entry, self.origin, self.parent = entry, np.asarray(origin, float), parent


def engine(p, digits=5):
	# A place in the engine's axes: x forward, y up, z to starboard
	s, h, z = (float(v) for v in p)
	return [round(v, digits) + 0.0 for v in (ORIGIN - s, h, z)]


def heading(v):
	# A direction in the engine's axes, unit length
	d = np.array([-v[0], v[1], v[2]], float)
	return [round(float(x), 5) + 0.0 for x in d / np.linalg.norm(d)]


FULL = [[-math.pi, -math.pi], [math.pi, math.pi]]      # a surface turns by the angle the game gives it


def turn(axis, drive, keys=None):
	return {"motion": "rotate", "axis": heading(axis), "drive": drive, "keys": keys or FULL}


def hinged(line, ends, side):
	# A hinge along the wing: (its middle, the way along it to starboard), facts' frame
	inner, outer = (np.array([s := float(surfaces.along(line, y)), float(surfaces.height(s, y)[0]), y * SIDES[side]]) for y in ends)
	return (inner + outer) / 2, (outer - inner) * SIDES[side]


def rise(y):
	# How far the wing stands up at a distance out for each g, and its slope there
	b = FACTS["wing"]["bend"]
	span = FACTS["wing"]["tip"] - b["from"]
	t = np.maximum((np.abs(y) - b["from"]) / span, 0)
	return b["rise"] * t * t, 2 * b["rise"] * t / span


LOAD = {"flex": {"drive": "load", "keys": [[-3.0, -3.0], [9.0, 9.0]]}}


def bend(at, parent=None):
	# A joint that carries what is hinged on the bending wing with the wing: a turn about the way ahead, and a rise
	lift, slope = (float(v) for v in rise(at[2]))
	return Joint({"motion": "bend", "axis": [1.0, 0.0, 0.0], "direction": [0.0, 1.0, 0.0], "drive": "load", "keys": [[g, round(-slope * float(np.sign(at[2])) * g, 7), round(lift * g, 7)] for g in (-3.0, 9.0)]}, at, parent)


def joints():
	out, w, f = {"body": Joint({"motion": "morph", "morphs": LOAD}, [ORIGIN, 0, 0])}, FACTS["wing"], FACTS["fin"]
	panel = surfaces.fin()[2]
	foot = panel.flat(np.array(f["foot_bend"], float)), panel.flat(np.array(f["root_aft"], float))
	fore = panel.flat(np.array(f["root_front"], float))[0]
	spindle = fore + (foot[1][0] - fore) * f["spindle"]["at"]
	for side, sign in SIDES.items():
		own, outer = np.array([1, 1, sign]), f"wing_outer_{side}"
		out[outer] = Joint({"motion": "morph", "morphs": LOAD}, [ORIGIN, 0, 0])
		for name, line, ends, way, drive in (("flap_leading", surfaces.SLAT, w["slat_ends"], -1, "slat"), ("flap_leading_outer", surfaces.SLAT, w["slat_ends"], -1, "slat"), ("flap_trailing", surfaces.FLAP, (2.476, w["split"]), 1, f"trailing.{side}"), ("aileron", surfaces.FLAP, (w["split"], w["tip"]), 1, f"aileron.{side}")):
			at, along = hinged(line, ends, side)
			out[f"flex_{name}_{side}"] = bend(at, outer if name in ("flap_leading_outer", "aileron") else None)
			out[f"{name}_{side}"] = Joint(turn(along * way, drive) | {"morphs": LOAD}, at, f"flex_{name}_{side}")
		x, up, z = FACTS["canard"]["pivot"]["axis"]
		out[f"canard_{side}"] = Joint(turn(np.array([-x, up, z * sign]) * sign, f"canard.{side}"), np.array(FACTS["canard"]["pivot"]["at"]) * own)
		out[f"fin_{side}"] = Joint(turn(-panel.across * own, f"rudder.{side}"), panel.place(spindle, (foot[0][1] + foot[1][1]) / 2, 0.0) * own)
		up, z = FACTS["nozzle"]["middle"]
		out[f"nozzle_{side}"] = Joint({"motion": "morph", "morphs": {"closed": {"drive": "nozzle", "keys": [[0, 0], [1, 1]]}}}, [FACTS["nozzle"]["hinge"][0], up, z * sign])
	c = FACTS["canopy"]["open"]
	out["canopy"] = Joint(turn([0, 0, 1], "canopy", [[0, 0], [1, round(math.radians(c["angle"]), 5)]]), [*c["hinge"], 0])
	out["cockpit_canopy"] = Joint(None, [*c["hinge"], 0], "canopy")
	for rig in whole()[1]:
		for name, (motion, way, drive, keys, place, parent) in rig.joints.items():
			out[name] = Joint({"motion": motion, "axis": heading(way), "drive": drive, "keys": keys}, place, parent)
	out.update(stores.build()[1])
	return out
