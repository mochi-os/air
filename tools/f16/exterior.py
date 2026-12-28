# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16C's exterior as gathered faces (mesh.py), one part a joint, in the jet's own frame: inches of fuselage
# station (aft), buttline (out to starboard) and waterline (up), in that order. numpy only, so it can be looked at and
# measured without Blender (look.py); build.py makes the model of it. The joints' pattern is rig.py's, and Model
# follows the Rafale's exterior.py, so the jets share one build.
import numpy as np

import aft as A
import airframe
import conformal
import crew
import details
import gear
import mesh
import parachute
import pit
import rig
import stores
import surfaces

SIDES = ((1, "right"), (-1, "left"))
PORT = np.array([1, -1, 1])
FACTS = airframe.FACTS
CANOPY = FACTS["canopy"]
curved = airframe.curved


def framed(grid):
	"""Points as airframe.py and its fellows give them, FS, WL, BL, put in this file's order."""
	return np.asarray(grid, float)[..., [0, 2, 1]]


def steps(a, b, step):
	return np.linspace(a, b, max(2, int(np.ceil(abs(b - a) / step)) + 1))


class Model:
	# parts: {joint: Part}; joints: {name: its place, parent and motion (rig.py)}
	def __init__(self):
		self.parts, self.joints = {}, {}

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def joint(self, name, at, parent=None, motion=None, axis=None, drive=None, keys=None, built=0.0):
		# A moving part's node: its hinge, the node it rides on and how it moves; `built` is the value of its drive it is drawn at
		self.joints[name] = {"at": np.asarray(at, float), "parent": parent}
		if motion:
			self.joints[name] |= {"motion": motion, "drive": drive, "keys": keys, "built": built} | ({"axis": np.asarray(axis, float) / np.linalg.norm(axis)} if axis is not None else {})
		return name

	def loft(self, node, name, rings, finish, **how):
		mesh.loft(node if isinstance(node, mesh.Part) else self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(node if isinstance(node, mesh.Part) else self.part(node), name, ring, finish, inside, **how)

	def add(self, node, part):
		self.parts[node] = mesh.joining(self.part(node), part)

	def pair(self, node, name, rings, finish, inside=None, **how):
		# A starboard sheet and its mirror image on one part
		for side, word in SIDES:
			self.loft(node, f"{name}.{word}", np.asarray(rings, float) * [1, side, 1], finish, inside=None if inside is None else np.asarray(inside, float) * [1, side, 1], **how)

	def tube(self, node, name, line, radius, finish, columns=12, ends=True, **how):
		# A round bar along a line of points; radius one or one a point
		p = np.asarray(line, float)
		r = np.broadcast_to(np.asarray(radius, float), len(p))
		way = np.gradient(p, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		u = np.cross(way[0], np.eye(3)[np.argmin(np.abs(way[0]))])
		u /= np.linalg.norm(u)
		a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
		rings = []
		for i in range(len(p)):
			u = u - way[i] * (u @ way[i])
			u /= np.linalg.norm(u)
			v = np.cross(way[i], u)
			rings.append(p[i] + r[i] * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v))
		self.loft(node, name, rings, finish, closed=True, **how)
		if ends:
			for k, at, other in ((0, "a", 1), (-1, "b", -2)):
				self.cap(node, f"{name}.{at}", rings[k], finish, p[other], copy=how.get("copy", 0))

	def box(self, node, name, middle, half, finish, axes=None, bevel=0.0, **how):
		# A block about a place, its half sizes along axes (rows; the frame's by default), its long edges bevelled
		axes = np.eye(3) if axes is None else np.asarray(axes, float)
		a, b, c = half
		k = bevel
		out = [(b - k, -c), (b, -c + k), (b, c - k), (b - k, c), (-b + k, c), (-b, c - k), (-b, -c + k), (-b + k, -c)] if k else [(b, -c), (b, c), (-b, c), (-b, -c)]
		rings = [np.asarray(middle, float) + np.array([[s, y, z] for y, z in out]) @ axes for s in (-a, a)]
		self.loft(node, name, rings, finish, closed=True, smooth=False, **how)
		self.cap(node, f"{name}.a", rings[0], finish, middle, copy=how.get("copy", 0))
		self.cap(node, f"{name}.b", rings[1], finish, middle, copy=how.get("copy", 0))


def both(ring):
	"""A half section from the keel round to the spine, with its twin: one closed ring."""
	ring = np.asarray(ring, float)
	return np.concatenate([ring, ring[..., -2:0:-1, :] * PORT], -2)


# --- body ------------------------------------------------------------------------------------------------------------
RADOME = 64.1
GLASS = (91.8, 228.8)
nose, intake, hull, housing, glass, base, flare = (airframe.Skin(n) for n in ("nose", "intake", "body", "housing", "glass", "base", "flare"))
foot = lambda s: glass.half(np.asarray(s, float))[..., 0, :]  # the canopy glass's lower edge at a station: BL, WL


def inside_glass(p):
	"""How far a place lies outside the canopy glass's edge, seen from above: below zero inside it."""
	s = np.clip(p[:, 0], *GLASS)
	wide = foot(s)[:, 0]
	ahead = np.maximum(GLASS[0] - p[:, 0], p[:, 0] - GLASS[1])
	low = 108 - p[:, 2]
	return np.maximum(np.maximum(np.abs(p[:, 1]) - wide, ahead), low)


def moving(p):
	"""The canopy's rails on the body's skin: below zero on them."""
	s, b, w = p[:, 0], np.abs(p[:, 1]), p[:, 2]
	aft, low, high = CANOPY["tongue"]
	rail = np.maximum.reduce([curved(CANOPY["sill"])(s) - w, s - CANOPY["rear"], curved(CANOPY["front"])(b) - s])
	tongue = np.maximum.reduce([low - w, w - high, s - aft, 170 - s])
	return np.minimum(rail, tongue)


def body(m, plus=False):
	tip = -6.8 + (RADOME + 6.8) * np.linspace(0, 1, 34) ** 1.5
	rings = both(framed(nose.even(tip, 1.8)))
	m.loft("airframe", "radome", rings, "radome", closed=True, round_=2)
	m.cap("airframe", "radome.tip", rings[0], "radome", (20, 0, 90))
	fore = mesh.Part()
	s = np.unique(np.concatenate([steps(RADOME, 86, 2.4), steps(86, 98, 0.6), steps(98, 172, 2.0), steps(172, 190, 1.0), steps(190, airframe.BODY["step"], 1.6)]))
	m.pair(fore, "fore", framed(nose.even(s, 1.3)), "paint", inside=(150, 0, 100), along=2, round_=2)
	_, fore = mesh.clip(fore, inside_glass)
	rail, fore = mesh.clip(fore, moving)
	m.add("airframe", fore)
	aft, ring = airframe.BODY["aft"], airframe.BODY["ring"]
	joint = airframe.BODY["joint"]["at"]
	for a, b, front, back in ((airframe.BODY["flare"][1], joint - 0.1, 0.2, 0.2), (joint + 0.1, 400, 0.2, 0), (400, aft, 0, 0)):
		grid = framed(hull.even(steps(a, b, 2.5), 1.6))
		grid[0, :, 0] -= front     # the two skins lap at the joint across the wing's root, where the section steps
		grid[-1, :, 0] += back
		m.pair("airframe", f"body.{a:.0f}", grid, "paint", inside=((a + b) / 2, 0, 95), round_=2)
	wall(m)
	s = np.unique(np.concatenate([steps(aft, 514, 1.5), steps(514, ring, 1.5)]))
	m.pair("airframe", "housing", framed(housing.even(s, 1.5)), lambda i, j: "paint" if s[i] < 513.9 else "bare", inside=(510, 0, 99.7))
	fairing(m, plus)
	last = both(framed(hull.grid([aft]))[0])     # the body's rear face, seen in the corners between the shelves and the housing, open round the tailpipe
	middle = np.array([aft, 0, A.middle(aft)])
	m.loft("airframe", "body.end", [last, middle + (last - middle) * 20 / np.linalg.norm(last - middle, axis=1, keepdims=True)], "paint", facing=(1, 0, 0), closed=True, smooth=False)
	return rail


def bevelled(half, by):
	"""A half section drawn in by a distance on every side: (columns, 2)."""
	low, high = half[:, 1].min(), half[:, 1].max()
	middle = (low + high) / 2
	return np.stack([half[:, 0] * (1 - by / half[:, 0].max()), middle + (half[:, 1] - middle) * (1 - 2 * by / (high - low))], 1)


def wall(m):
	"""The body behind the step, where the wall over the intake starts as a knife edge and flares out over the rounded shoulder to become the body's side; and the slot between that edge and the wedge."""
	first, last = airframe.BODY["flare"]
	s = np.unique(np.concatenate([steps(first, 235, 1.0), steps(235, last, 2.0)]))
	names = airframe.SKINS["flare"]
	at = {n: airframe.column("flare", n, 12, 8) for n in names}
	grid = flare.grid(s, 12, 8)
	plain = hull.grid(s, 12, 8)
	a, b = (airframe.column("body", n, 12, 8) for n in ("wall", "root"))
	for k, (new, old) in enumerate(zip(grid, plain)):     # over its last inches it runs into the plain section behind it
		t = np.clip((s[k] - (last - 22)) / 22, 0, 1)
		if t <= 0:
			continue
		run = lambda q: np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
		mine, its = run(new[at["wall"] : at["root"] + 1]), run(old[a : b + 1])
		side = np.stack([np.interp(mine / mine[-1], its / its[-1], old[a : b + 1, c]) for c in range(3)], -1)
		target = np.vstack([old[:a], side, old[b + 1 :]])
		grid[k] = new + (target - new) * (t * t * (3 - 2 * t))
	runs = [(0, "wall", 1.6), ("wall", "crease", 0.7), ("crease", "root", 1.0), ("root", "under", 1.6), ("under", "over", 1.6), ("over", grid.shape[1] - 1, 1.6)]
	pieces = [airframe.spaced(grid, [at.get(a, a), at.get(b, b)], inch) for a, b, inch in runs]
	grid = np.concatenate([pieces[0], *(q[:, 1:] for q in pieces[1:])], 1)
	m.pair("airframe", "body.flare", framed(grid), "paint", inside=((first + last) / 2, 0, 95), round_=2)
	# the skin ahead ends up to 0.23 lower under the strake: the step up to this one faces aft
	ahead, here = framed(nose.even([first], 1.3))[0], framed(grid)[0]
	low = lambda ring, b: np.interp(b, *(lambda q: q[np.argsort(q[:, 0])].T)(np.array([[abs(y), z] for _, y, z in ring if 19 < abs(y) < 33 and 92 < z < 98])))
	b = np.linspace(20.8, 31.2, 14)
	for side, word in SIDES:
		m.loft("airframe", f"body.flare.step.{word}", np.array([np.column_stack([np.full(14, first), side * b, low(ring, b) + up]) for ring, up in ((ahead, 0), (here, 0.03))]), "paint", facing=(1, 0, 0), smooth=False)
	# the slot: the wall's edge has a thickness, and the way in is dark
	inner = DUCT["wedge"][-1][1]
	q = np.arange(first, 224.1, 1.0)
	out, low, high = (curved([[k[0], k[c]] for k in airframe.BODY["lines"][n]["at"]])(q) for n, c in (("root", 1), ("crease", 2), ("root", 2)))
	thin = np.minimum(0.12 + (q - first) * 0.12, 0.4)
	face = lambda b, w0, w1: np.stack([np.column_stack([q, b, w]) for w in (w0, w1)], 1)
	m.pair("airframe", "slot.edge", np.array([[(first, out[0], w), (first, out[0] - thin[0], w)] for w in np.linspace(low[0], high[0], 3)]), "paint", facing=(-1, 0, 0), smooth=False)
	m.pair("airframe", "slot.out", face(out - thin, low - 0.6, high + 0.6), lambda i, j: "paint" if i < 1 else "dark", inside=(220, 60, 91), smooth=False)
	m.pair("airframe", "slot.in", face(np.full(len(q), inner), low - 0.6, high + 0.6), "dark", inside=(220, 0, 91), smooth=False)
	for name, w, up in (("floor", low - 0.15, 1), ("roof", high + 0.1, -1)):
		m.pair("airframe", f"slot.{name}", np.stack([np.column_stack([q, np.full(len(q), inner - 0.2), w]), np.column_stack([q, out - thin + 0.05, w])], 1), "dark", facing=(0, 0, up), smooth=False)
	m.pair("airframe", "slot.end", np.array([[(q[-1], inner - 0.2, w), (q[-1], out[-1], w)] for w in (low[-1] - 1, high[-1] + 1)]), "dark", facing=(-1, 0, 0), smooth=False)


def fairing(m, plus):
	"""What the fin stands on: from its point on the spine to the two boxes over the nozzle, the tail light between them; on the
	Block 52+ to the parachute's housing."""
	end = A.AFT["fairing"]
	last = parachute.JOINS[0] if plus else end["low"] - 1
	s = np.unique(np.concatenate([[346.85], 346.8 + 13.7 * np.linspace(0, 1, 10)[1:] ** 2, steps(360.5, last, 3)]))
	rows = framed(base.even(s, 1.3))
	first = airframe.column("body", "over", 12, 8)
	for at, foot in zip(s, rows[:, 0]):     # its hem sunk into the spine wherever it would stand clear of it
		if at < end["clear"]:
			q = hull.half(np.array([min(at, airframe.BODY["aft"])]), 12, 8)[0][first:][::-1]
			foot[2] = min(foot[2], np.interp(foot[1], q[:, 0], q[:, 1]) - 0.12)
	m.pair("airframe", "fairing", rows, "paint", inside=(440, 0, 125), along=2)
	if plus:
		return parachute.fit(m, lambda x: base.half(np.array([x]))[0], both)
	clear = rows[max(int(np.argmax(s > end["clear"])) - 1, 0) :]     # from where the hem is still sunk
	m.loft("airframe", "fairing.under", np.stack([clear[:, 0], clear[:, 0] * PORT], 1), "paint", facing=(0, 0, -1))
	for name, low, first, last in (("low", 0, end["low"] - 1, end["low"]), ("high", end["part"], end["low"] - 9, end["high"])):
		def section(at):
			half = base.half(np.array([min(at, 528)]))[0]
			if low:
				k = np.linspace(0, 1, len(half))
				wide = np.interp(low, half[:, 1], half[:, 0])
				up = low + (half[-1, 1] + 0.25 - low) * np.interp(k, [0, 0.35, 1], [0, 0.5, 1])
				half = np.stack([np.interp(up - 0.25, half[:, 1], half[:, 0]) + 0.12, up], 1)
				half = np.vstack([[0, low], [wide * 0.6, low], half])
			else:
				half = np.vstack([[0, half[0, 1]], half])
			return half
		stations = [first] if not low else list(steps(first, last - 1, 2))
		rings = [np.column_stack([np.full(len(h), v), h]) for v, h in ((v, section(v)) for v in stations)]
		final = section(last)
		for a in (30, 60, 90):
			rings.append(np.column_stack([np.full(len(final), last - 1 + np.sin(np.radians(a))), bevelled(final, 1 - np.cos(np.radians(a)))]))
		rings = both(np.array(rings))
		m.loft("airframe", f"fairing.{name}", rings, "paint", closed=True)
		m.cap("airframe", f"fairing.{name}.end", rings[-1], "paint", rings[0].mean(0))
	lamp = end["light"]
	m.tube("airframe", "light.tail.body", [lamp["at"], (lamp["end"] - 0.9, 0, lamp["at"][2])], lamp["radius"], "paint", ends=False)
	m.tube("airframe", "light.tail", [(lamp["end"] - 0.9, 0, lamp["at"][2]), (lamp["end"] - 0.25, 0, lamp["at"][2]), (lamp["end"], 0, lamp["at"][2])], [lamp["radius"] * 0.95, lamp["radius"] * 0.9, lamp["radius"] * 0.5], "tail_clear")
	a, b = end["post"]
	m.box("airframe", "fairing.post", ((a + b) / 2, 0, 123.5), ((b - a) / 2, 1.6, 3), "gap")


# --- intake ----------------------------------------------------------------------------------------------------------
DUCT = FACTS["duct"]


def edged(count=140):
	"""The intake's leading edge, FS, BL, WL, a smooth line evenly spaced from the keel round to the middle of the top, and the way it runs."""
	p = np.array(DUCT["edge"]["at"], float)
	q = np.vstack([p[1] * [1, -1, 1], p, p[-2] * [1, -1, 1]])
	out = []
	for a, b, c, d in zip(q[:-3], q[1:-2], q[2:-1], q[3:]):
		u = np.linspace(0, 1, 24, endpoint=False)[:, None]
		out.append(0.5 * (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (3 * b - a - 3 * c + d) * u**3))
	line = np.vstack([*out, p[-1:]])
	for _ in range(60):     # fair what marks read to a few tenths left in it
		whole = np.vstack([line[1:2] * [1, -1, 1], line, line[-2:-1] * [1, -1, 1]])
		line = line + ((whole[:-2] + whole[2:]) / 2 - line) * 0.5
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	line = np.stack([np.interp(np.linspace(0, run[-1], count), run, line[:, k]) for k in range(3)], -1)
	way = np.gradient(line, axis=0)
	way[0], way[-1] = (0, 1, 0), (0, -1, 0)
	return line, way / np.linalg.norm(way, axis=1, keepdims=True)


def cowl():
	"""The intake's skin from behind its rounded edge to the step: a grid of the starboard half, FS, BL, WL; and the edge's rim, rows from the skin round to the duct."""
	step, thick, fades = curved(airframe.BODY["rake"]["step"]), DUCT["lip"], DUCT["edge"]["fades"]
	line, way = edged()
	middle = np.array([0, 75.5])
	bearing = lambda b, w: np.arctan2(b / 25.7, (middle[1] - w) / 11.0)     # 0 at the keel, a half turn at the top
	turn = bearing(line[:, 1], line[:, 2])
	turn[0], turn[-1] = 0, np.pi
	h = intake.half(160.0, 12, 8)
	at = np.maximum.accumulate(bearing(h[:, 0], h[:, 1]) + 1e-9 * np.arange(len(h)))
	lip = np.stack([np.interp(at, turn, line[:, k]) for k in range(3)], -1)
	off = lip[:, 1:] - np.stack([intake.half(lip[:, 0], 12, 8)[np.arange(len(at)), np.arange(len(at)), k] for k in (0, 1)], -1)
	rows = []
	for t in np.linspace(0, 1, 27):
		s = lip[:, 0].copy()
		for _ in range(12):
			q = intake.half(s, 12, 8)[np.arange(len(at)), np.arange(len(at))]
			s = lip[:, 0] + (step(q[:, 1]) - lip[:, 0]) * t
		k = np.clip((s - lip[:, 0]) / fades, 0, 1)
		rows.append(np.column_stack([s, q + off * (1 - k * k * (3 - 2 * k))[:, None]]))
	grid = np.array(rows)
	fine = framed(airframe.spaced(grid[..., [0, 2, 1]], [0, grid.shape[1] - 1], 1.3))
	edge = fine[0]
	along = np.gradient(edge, axis=0)
	along[0], along[-1] = (0, 1, 0), (0, -1, 0)
	along /= np.linalg.norm(along, axis=1, keepdims=True)
	aft = fine[2] - fine[0]
	aft -= along * (aft * along).sum(1, keepdims=True)
	aft /= np.linalg.norm(aft, axis=1, keepdims=True)
	inward = np.cross(along, aft)
	inward *= np.sign((inward[:, 1:] * (middle - edge[:, 1:])).sum(1, keepdims=True))
	rim = np.array([edge + aft * thick * 1.3 * (1 - np.sin(v)) - inward * thick * np.cos(v) for v in np.linspace(0, np.pi, 9)])
	# the skin takes up from the rim's outer side, eased onto its own line
	lift = rim[0] - edge
	k = np.clip(np.arange(len(fine)) / 4, 0, 1)
	fine = fine + lift * (1 - k * k * (3 - 2 * k))[:, None, None]
	return fine, rim


def intakes(m):
	grid, rim = cowl()
	m.loft("airframe", "intake", both(grid), "paint", closed=True, round_=4)
	rim = both(rim)
	m.loft("airframe", "intake.lip", rim, "paint", closed=True, inside=rim[0].mean(0) + [30, 0, 0])
	mouth = rim[-1]
	hub = mouth[:, 1:].mean(0)
	hub[1] = 75.5
	end, high, radius = DUCT["face"]
	run = np.array(DUCT["path"], float)
	mid, wide, tall = (curved(run[:, [0, k]]) for k in (1, 2, 3))
	size = np.abs(mouth[:, 1:] - hub).max(0)
	unit = (mouth[:, 1:] - hub) / size
	round_ = unit / np.linalg.norm(unit, axis=1, keepdims=True)
	rows, grey = [], 4
	for t in np.concatenate([np.linspace(-1, 0, grey, endpoint=False), np.linspace(0, 1, 46)]):
		s = DUCT["painted"] + ((DUCT["painted"] - mouth[:, 0]) if t < 0 else np.full(len(mouth), end - DUCT["painted"])) * t
		k = np.clip((s - 170) / 90, 0, 1)
		j = np.clip((s - mouth[:, 0]) / 24, 0, 1)     # from the mouth's own size to the duct's
		k, j = (v * v * (3 - 2 * v) for v in (k, j))
		shape = unit + (round_ - unit) * k[:, None]
		half = np.column_stack([size[0] + (wide(s) - size[0]) * j, size[1] + (tall(s) - size[1]) * j])
		rows.append(np.column_stack([s, shape[:, 0] * half[:, 0], hub[1] + (mid(s) - hub[1]) * j + shape[:, 1] * half[:, 1]]))
	m.loft("airframe", "duct", np.array(rows), lambda i, j: "paint" if i < grey else "duct", closed=True, inward=True, round_=2)
	fan(m, np.array([end, 0, high]), radius)
	a, b = DUCT["post"]
	m.box("airframe", "intake.post", ((a + b) / 2, 0, 75), ((b - a) / 2, 0.35, 9.4), "duct")
	wedge(m, grid)


def fan(m, middle, radius):
	"""The engine's front down the duct: a spinner, fixed vanes and the blades behind them; their count guessed from the engine's photos."""
	m.cap("airframe", "engine.face", [middle + [0, radius * np.sin(a), radius * np.cos(a)] for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)], "dark", middle + [30, 0, 0])
	turn = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	hub = radius * 0.3
	m.loft("airframe", "engine.spinner", [[middle + [-(1 - (r / hub) ** 2) * 6 - 2, r * np.sin(a), r * np.cos(a)] for a in turn] for r in (0.1, hub * 0.4, hub * 0.7, hub * 0.9, hub)], "steel", closed=True)
	for i in range(20):
		a = 2 * np.pi * i / 20
		u, v = np.array([0, np.sin(a), np.cos(a)]), np.array([0, np.cos(a), -np.sin(a)])
		rows = [[middle + u * r + v * (w * t) + [-2.4 + 1.6 * t, 0, 0] for t in (-1, 1)] for r, w in ((hub * 0.95, 0.9), (radius * 0.65, 1.7), (radius * 0.99, 2.4))]
		m.loft("airframe", "engine.vane", rows, "steel", facing=(-1, 0, 0), copy=i, smooth=False)


def wedge(m, grid):
	"""The wall between the body and the intake's top that turns the body's slow air aside, a point ahead and widening aft."""
	s = np.concatenate([[152, 152.6, 154], steps(156, 215.2, 4)])
	b = np.interp(s, *np.array(DUCT["wedge"], float).T)
	b[0] = 0     # a sharp edge ahead, closed on the middle line
	rows = []
	for at, out in zip(s, b):
		high = nose.half(np.array([min(at, 214.9)]))[0]
		wide = high[:, 0].argmax()
		low = np.array([[np.interp(at, c[:, 0], c[:, k]) for k in (1, 2)] for c in grid.transpose(1, 0, 2)])     # the intake's own top there
		top = low[low[:, 0].argmax() :][::-1]
		rows.append([(at, out, np.interp(out, top[:, 0], top[:, 1]) - 0.6), (at, out, np.interp(out, high[: wide + 1, 0], high[: wide + 1, 1]) + 0.6)])
	m.pair("airframe", "wedge", np.array(rows), "paint", inside=(200, 0, 88))


# --- canopy ----------------------------------------------------------------------------------------------------------
def canopy(m, rail):
	s, w = CANOPY["hinge"]
	node = m.joint("canopy", (s, 0, w), None, "rotate", (0, 1, 0), "canopy", rig.eased(np.radians(CANOPY["opens"])))
	m.add(node, rail)
	grid = np.unique(np.concatenate([91.8 + 6 * np.linspace(0, 1, 14) ** 2, steps(97.8, 207.6, 1.8), steps(208.5, 226.5, 0.9), 228.8 - 2.3 * np.linspace(1, 0, 8) ** 2]))
	pane = mesh.Part()
	m.pair(pane, "pane", framed(glass.grid(grid)), "glass", inside=(150, 0, 118))
	hem = framed(glass.grid(grid))[:, 0]     # its foot stands a little over the skin: what it is set in reaches down inside
	under = []
	for v, b, w in hem:
		half = (nose if v < airframe.BODY["step"] else hull).half(np.array([v]))[0]
		over = half[half[:, 0].argmax() :][::-1]
		under.append((v, b, min(w, np.interp(b, over[:, 0], over[:, 1])) - 0.15))
	m.pair(node, "pane.foot", np.stack([hem, np.array(under)], 1), "seal", inside=(150, 0, 118), smooth=False)
	turn = lambda p: np.degrees(np.arctan2(p[:, 2] - 121, np.abs(p[:, 1])))
	edge = lambda name, by=0.0: lambda p: p[:, 0] - curved(CANOPY[name])(turn(p)) - by

	def seal(p, wide=0.9):     # the dark strip the glass stands in along its foot
		lie = foot(np.clip(p[:, 0], *GLASS))
		return np.hypot(np.abs(p[:, 1]) - lie[:, 0], p[:, 2] - lie[:, 1]) - wide

	def split(part, field, inner, outer):
		one, other = mesh.clip(part, field)
		one.finishes, other.finishes = [inner or f for f in one.finishes], [outer or f for f in other.finishes]
		return one, other

	front, rest = mesh.clip(pane, edge("fore"))
	arch, rear = mesh.clip(rest, edge("aft"))
	strip, front = split(front, seal, "seal", None)
	lip, front = split(front, lambda p: -edge("fore", -0.8)(p), "seal", None)
	for part in (strip, front, lip):
		m.add(node, part)
	arch.finishes = ["paint"] * len(arch.faces)
	m.add(node, arch)
	mid, side, power = CANOPY["tail"]
	across = lambda p: np.minimum(np.abs(p[:, 1]) / np.maximum(foot(np.clip(p[:, 0], *GLASS))[:, 0], 0.05), 1)
	behind = lambda by: lambda p: mid - (mid - side) * across(p) ** power - by - p[:, 0]
	tail, rear = split(rear, behind(0), "paint", None)
	bead, rear = split(rear, behind(0.3), "seal", None)
	strip, rear = split(rear, lambda p: seal(p, 0.7), "paint", None)
	lip, rear = split(rear, edge("aft", 0.6), "seal", None)
	under = mesh.Part()      # the strip's underside, which shows past the raised canopy: a little inside it, or the build joins the two
	inner = np.array(lip.vertices, float)
	inner[:, 1:] -= (inner[:, 1:] - [0, 118]) / np.linalg.norm(inner[:, 1:] - [0, 118], axis=1, keepdims=True) * 0.05
	under.add(inner, [f[::-1] for f in lip.faces], list(lip.finishes), [f[::-1] for f in lip.flat], [f"{i}.under" for i in lip.islands])
	for part in (tail, bead, strip, lip, under, rear):
		m.add("airframe", part)
	plate(m, node)


def plate(m, node):
	"""The cover over the glass's front edge, between its two clips."""
	b = np.linspace(-CANOPY["plate"], CANOPY["plate"], 15)
	s = np.linspace(91.8, 98, 80)
	near = np.interp(np.abs(b), foot(s)[:, 0], s)
	high = foot(near)[:, 1]
	low = curved(CANOPY["front"])(np.abs(b))
	row, sunk = [], []
	for t in np.linspace(0, 1, 7):
		at = low + (near + 0.35 - low) * t
		half = framed(nose.grid(at))
		skin = np.array([np.interp(abs(x), h[::-1, 1][: len(h) // 2], h[::-1, 2][: len(h) // 2]) for x, h in zip(b, half)])
		lift = np.maximum(high + 0.35 - skin, 0) * (3 * t * t - 2 * t**3) + 0.06
		row.append(np.stack([at, b, skin + lift], 1))
		sunk.append(np.stack([at, b, skin - 0.2], 1)[[0, -1]])
	for k, way in ((0, -1), (-1, 1)):     # its two ends, down to the skin
		m.loft(node, f"plate.end.{way}", np.array([[r[k], u[k]] for r, u in zip(row, sunk)]), "paint", facing=(0, way, 0), smooth=False)
	row.append(row[-1] - [0, 0, 0.4])
	m.loft(node, "plate", row, "paint", inside=(92, 0, 100))
	under = np.array(row) - [0, 0, 0.06]      # its underside, which the raised canopy shows, and the inside of its lip
	under[-2:, :, 0] -= 0.06
	m.loft(node, "plate.under", under, "paint", inside=(92, 0, 100), inward=True)
	for k, way in ((0, (-1, 0, -0.3)), (-1, (0, 0, -1))):
		m.loft(node, f"plate.edge.{k % 9}", np.array([row[k], under[k]]), "paint", facing=way, smooth=False)


# --- lifting surfaces --------------------------------------------------------------------------------------------------
wing = surfaces.Wing()
SLAT, FLAPERON, BREAK = FACTS["surfaces"]["wing"]["slat"], FACTS["surfaces"]["wing"]["flaperon"], FACTS["surfaces"]["wing"]["break"]["bl"]


def share(hinge, b):
	"""Where a hinge line crosses the chord at a buttline, a share of it."""
	b = np.asarray(b, float)
	return (surfaces.line(hinge, b) - surfaces.line(wing.leading, b)) / wing.chord(b)


def panel(b, first, last, count, close=1.0):
	"""The wing's lower and upper skins between two shares of the chord: (2, stations, columns, 3), from the front aft."""
	b = np.asarray(b, float)[:, None]
	t = np.linspace(0, 1, count)[None] ** close
	x = np.asarray(first, float).reshape(-1, 1) * (1 - t) + np.asarray(last, float).reshape(-1, 1) * t
	return np.stack([framed(wing.point(x, b, -1)), framed(wing.raised(wing.point(x, b, 1)))])


def ribbed(m, node, name, low, high, finish, sides, ends=(True, True), front=None, rear=None, nose=None):
	"""A wing's piece between its lower and upper skins, its ends closed ("torn": by the rib of the break), its front and rear edges as given
	(rows of points, None or, for a trailing edge, "blunt": the strip its thickness leaves); nose: a front edge drawn apart."""
	if isinstance(rear, str):
		rear, blunt = np.stack([low[:, -1], high[:, -1]], 1), True
	else:
		blunt = False
	for side, word in sides:
		k = np.array([1, side, 1])
		mid = (low.mean((0, 1)) + high.mean((0, 1))) / 2 * k
		where = node.format(word)
		m.loft(where, f"{name}.under.{word}", low * k, finish, inside=mid + [0, 0, 50])
		m.loft(where, f"{name}.over.{word}", high * k, finish, inside=mid - [0, 0, 50])
		for i, at, on in ((0, "in", ends[0]), (-1, "out", ends[1])):
			if on == "torn":     # its whole outline, the round of its front and the hollow of its rear included
				fore, hind = front if nose is None else nose, rear
				ring = np.concatenate([low[i], *([] if hind is None else [hind[i][1:-1]]), high[i][::-1], *([] if fore is None else [fore[i][::-1][1:-1]])])
				ring = ring[np.linalg.norm(ring - np.roll(ring, 1, 0), axis=1) > 1e-4]
				m.cap(where, f"{name}.{at}.{word}", ring * k, "gap", mid)
			elif on:
				rows = np.stack([low[i], high[i]]) * k
				m.loft(where, f"{name}.{at}.{word}", rows, finish, facing=(0, side * (1 if i else -1), 0), smooth=False)
		for rows, at, way in ((front, "front", -1), (rear, "rear", 1)):
			if rows is not None:
				m.loft(where, f"{name}.{at}.{word}", rows * k, finish if at == "rear" else "gap", facing=(way, 0, 0), smooth=not (blunt and at == "rear"))


def rounded(low, high, way, columns=7):
	"""A half round between a lower and an upper edge, standing out along FS by half the gap: (stations, columns, 3)."""
	a = np.linspace(0, np.pi, columns)[None, :, None]
	middle, half_ = (low + high) / 2, (high - low) / 2
	r = np.linalg.norm(half_, axis=1)[:, None, None]
	return middle[:, None] - half_[:, None] * np.cos(a) + np.array([way, 0, 0]) * r * np.sin(a)


def wings(m):
	inner, tip = SLAT["span"][0], SLAT["span"][1]
	# the glove inboard of the leading-edge flap, a whole section, and the box outboard of it between the two hinge lines
	b = np.array([38, 41.6, 41.85, 43.3, 46, 50, 53.2, inner])     # a step up under the body's edge to the raised strip along the root
	hind = share(FLAPERON["hinge"], b)
	low, high = panel(b, np.zeros(len(b)), hind, 64, 1.5)
	ribbed(m, "airframe", "glove", low, high, "paint", SIDES, ends=(False, True))
	end = FLAPERON["span"][1]
	b = np.concatenate([np.linspace(inner, BREAK, 9), np.linspace(BREAK, end, 18), np.linspace(end, tip, 12)])
	hind = np.where(np.arange(len(b)) < 27, share(FLAPERON["hinge"], b), 1.0)
	fore = share(SLAT["hinge"], b)
	low, high = panel(b, fore, hind, 12)
	for side, word in SIDES:
		m.joint(f"wing_{word}", (320.7, side * inner, 99.3), None, "morph")
		m.joint(f"wing_outer_{word}", (320.7, side * BREAK, 99.3), None, "morph")     # what a torn wing loses, and all that rides on it
	for node, name, at, ends in (("wing_{}", "box", slice(0, 9), (True, "torn")), ("wing_outer_{}", "box.far", slice(9, 27), ("torn", False))):
		ribbed(m, node, name, low[at], high[at], "paint", SIDES, ends=ends, front=rounded(low[at, 0], high[at, 0], 1), rear=cove(low[at, -1], high[at, -1]))
	ribbed(m, "wing_outer_{}", "tip", low[27:], high[27:], "paint", SIDES, ends=(True, True), front=rounded(low[27:, 0], high[27:, 0], 1), rear="blunt")
	b = np.array([41.85, 43.3, 46, 50, 53.2, inner])
	low, high = panel(b, share(FLAPERON["hinge"], b) - 0.02, share(FLAPERON["hinge"], b), 2)
	for side, word in SIDES:
		m.loft("airframe", f"glove.rear.{word}", cove(low[:, -1], high[:, -1]) * [1, side, 1], "gap", facing=(1, 0, 0))
	# the leading-edge flap, its rear a half round about the hinge, turning in the box's hollow front
	b = np.concatenate([np.linspace(inner + 0.12, BREAK, 8), np.linspace(BREAK, tip, 27)])
	low, high = panel(b, np.zeros(len(b)), share(SLAT["hinge"], b) - 0.12 / wing.chord(b), 12, 1.9)
	hinge = (low[[0, -1], -1] + high[[0, -1], -1]) / 2
	for side, word in SIDES:
		k = [1, side, 1]
		for name, at, home in (("flap_leading", hinge[0], None), ("flap_leading_outer", parted(hinge), f"wing_outer_{word}")):
			m.joint(f"flex_{name}_{word}", at * k, home, "bend")
			m.joint(f"{name}_{word}", at * k, f"flex_{name}_{word}", "rotate", (hinge[0] - hinge[1]) * k * side, "slat", [[-1.0, -1.0], [1.0, 1.0]])
	for node, name, at, ends in (("flap_leading_{}", "slat", slice(0, 8), (True, "torn")), ("flap_leading_outer_{}", "slat.far", slice(8, 35), ("torn", True))):
		ribbed(m, node, name, low[at], high[at], "paint", SIDES, ends=ends, rear=rounded(low[at, -1], high[at, -1], 0.92))
	horn = FACTS["fittings"]["horn"]
	a, c, d = (np.array(horn[k])[[0, 2, 1]] for k in ("face", "taper", "end"))
	r = horn["radius"]
	for side, word in SIDES:     # the radar warning horn through the flap's nose
		k = [1, side, 1]
		way = (c - a) / np.linalg.norm(c - a)
		m.tube(f"flap_leading_outer_{word}", f"horn.{word}", [v * k for v in (a, a + way * 0.12, a + way * 0.4, a + way * 0.42, c, c + (d - c) * 0.5, d)], [r * 0.55, r * 0.86, r * 0.97, r, r, r * 0.72, r * 0.12], lambda i, j: "black" if i < 2 else "paint", columns=20, ends=False)
		m.cap(f"flap_leading_outer_{word}", f"horn.face.{word}", np.array([a * k + r * 0.55 * np.array([0, np.cos(q), np.sin(q)]) for q in np.linspace(0, 2 * np.pi, 21)[:-1]]), "black", c * k)
	# the flaperon, its nose a half round in the box's cove
	b = np.concatenate([np.linspace(FLAPERON["span"][0] + 0.15, BREAK, 12), np.linspace(BREAK, end - 0.15, 17)])
	low, high = panel(b, share(FLAPERON["hinge"], b) + 0.15 / wing.chord(b), np.ones(len(b)), 12, 1.0)
	front = rounded(low[:, 0], high[:, 0], -0.92)
	hinge = (low[[0, -1], 0] + high[[0, -1], 0]) / 2
	for side, word in SIDES:
		k = [1, side, 1]
		for name, at, home, rows, far in (("flaperon", hinge[0], None, slice(0, 12), ""), ("flaperon_outer", parted(hinge), f"wing_outer_{word}", slice(12, 29), ".far")):
			m.joint(f"flex_{name}_{word}", at * k, home, "bend")
			m.joint(f"{name}_{word}", at * k, f"flex_{name}_{word}", "rotate", (hinge[0] - hinge[1]) * k * side, f"trailing.{word}", [[-1.0, -1.0], [1.0, 1.0]])
			m.loft(f"{name}_{word}", f"flaperon{far}.nose.{word}", front[rows] * k, "paint", facing=(-1, 0, 0))
	for node, name, at, ends in (("flaperon_{}", "flaperon", slice(0, 12), (True, "torn")), ("flaperon_outer_{}", "flaperon.far", slice(12, 29), ("torn", True))):
		ribbed(m, node, name, low[at], high[at], "paint", SIDES, ends=ends, rear="blunt", nose=front[at])


def parted(hinge):
	"""Where a hinge line crosses the break."""
	return hinge[0] + (hinge[1] - hinge[0]) * (BREAK - hinge[0][1]) / (hinge[1][1] - hinge[0][1])


def cove(low, high):
	"""The hollow the flaperon's nose turns in: a half round cut forward into the box."""
	return rounded(low, high, -1)


def plated(m, node, name, p, along, x, finish="paint", ends=(True, True), sides=((1, ""),)):
	"""A tail's piece: p a surfaces.Plate, along its span, x two shares of the chord at each place or whole numbers. An edge
	that is the plate's own, leading or trailing, is closed by the strip its thickness leaves."""
	whole = [np.ndim(v) == 0 and v == k for v, k in zip(x, (0, 1))]
	first, last = (np.broadcast_to(np.asarray(v, float), len(along))[:, None] for v in x)
	t = surfaces.spread(12, True)[None]
	s = np.asarray(along, float)[:, None]
	one, other = (framed(p.point(first * (1 - t) + last * t, s, side)) for side in (-1, 1))
	for side, word in sides:
		k = np.array([1, side, 1])
		tag = f"{name}.{word}" if word else name
		mid = (one.mean((0, 1)) + other.mean((0, 1))) / 2
		away = one.mean((0, 1)) - other.mean((0, 1))
		away /= np.linalg.norm(away)
		m.loft(node.format(word), f"{tag}.a", one * k, finish, inside=(mid - away * 50) * k)
		m.loft(node.format(word), f"{tag}.b", other * k, finish, inside=(mid + away * 50) * k)
		run = one[-1].mean(0) - one[0].mean(0)
		for i, at, on in ((0, "in", ends[0]), (-1, "out", ends[1])):
			if on:
				m.loft(node.format(word), f"{tag}.{at}", np.stack([one[i], other[i]]) * k, finish, facing=run * k * (1 if i else -1), smooth=False)
		for i, at, on in ((0, "nose", whole[0]), (-1, "edge", whole[1])):
			if on:
				m.loft(node.format(word), f"{tag}.{at}", np.stack([one[:, i], other[:, i]], 1) * k, finish, facing=(1 if i else -1, 0, 0), smooth=False)
	return one, other


def tails(m):
	p = surfaces.Plate("tailplane")
	low, kink, tip = p.span
	along = np.unique(np.concatenate([np.linspace(low + 0.4, kink, 14), np.linspace(kink, tip, 8)]))
	pivot = FACTS["surfaces"]["tailplane"]["pivot"]["fs"]
	up, out = p.place["run"]
	for side, word in SIDES:
		at = np.array([pivot, side * (low + 0.4), p.place["from"][0] + (low + 0.4 - p.place["at"]) * up / out])
		m.joint(f"stabilator_{word}", at, None, "rotate", (0, 1, side * up / out), f"stabilator.{word}", rig_whole(FACTS["surfaces"]["tailplane"]["datum"]["deg"]))     # its shaft runs along its droop
	plated(m, "stabilator_{}", "stabilator", p, along, (0, 1), sides=SIDES)
	fin = surfaces.Plate("fin")
	rudder = FACTS["surfaces"]["fin"]["rudder"]
	low, top = rudder["span"]
	at = lambda w: (surfaces.line(rudder["hinge"], w) - surfaces.line(fin.leading, w)) / (surfaces.line(fin.trailing, w) - surfaces.line(fin.leading, w))
	w = np.linspace(low, top, 20)
	plated(m, "airframe", "fin", fin, w, (0, at(w)), ends=(False, False))
	plated(m, "airframe", "fin.foot", fin, np.array([140, 143, low]), (0, 1), ends=(False, True))
	plated(m, "airframe", "fin.cap", fin, np.array([top, 223, 225, 227, 228]), (0, 1))
	hinge = [(surfaces.line(rudder["hinge"], v), 0, v) for v in (low, top)]
	m.joint("rudder", hinge[0], None, "rotate", np.subtract(hinge[1], hinge[0]), "rudder", rig_whole())
	c = lambda v: surfaces.line(fin.trailing, v) - surfaces.line(fin.leading, v)
	w = np.linspace(low + 0.2, top - 0.2, 20)
	one, other = plated(m, "rudder", "rudder", fin, w, (at(w) + 0.15 / c(w), 1))
	m.loft("rudder", "rudder.nose", rounded(one[:, 0], other[:, 0], -0.9), "paint", facing=(-1, 0, 0))
	w = np.linspace(low, top, 20)     # the whole slot, the gaps under and over the rudder too
	one, other = (framed(fin.point(at(w), w, side)) for side in (-1, 1))
	m.loft("airframe", "fin.cove", rounded(one, other, -1), "gap", facing=(1, 0, 0))
	v = surfaces.Plate("ventral")
	plated(m, "airframe", "ventral", v, np.linspace(v.span[0], v.span[1], 8), (0, 1), sides=SIDES, ends=(False, True))


def rig_whole(datum=0.0):
	# Turned by its drive's own angle, from datum degrees
	return [[-np.pi, -np.pi + np.radians(datum)], [np.pi, np.pi + np.radians(datum)]]


# --- the aft end -------------------------------------------------------------------------------------------------------
def aftward(m):
	half = A.SHELF
	for side, word in SIDES:
		k = np.array([1, side, 1])
		rows = framed(A.shelf()) * k
		m.loft("airframe", f"shelf.{word}", rows, "paint", closed=True, smooth=False)
		mesh.ladder(m.part("airframe"), f"shelf.end.{word}", rows[-1], 0, "paint", rows[-2].mean(0))     # what the open speedbrakes show
		mesh.ladder(m.part("airframe"), f"shelf.front.{word}", rows[0], 0, "paint", rows[1].mean(0))     # square where the body's edge ahead is round
		for which in ("upper", "lower"):
			node = f"speedbrake_{word}_{which}"
			rows = framed(A.brake(which))
			hinge = rows[0].reshape(2, -1, 3).mean(0)     # the parting line and the skin, at the hinge
			edge = framed(A.level("middle", half["hinge"], 10))
			m.joint(node, edge[0] * k, None, "rotate", np.array([0, 1, 0]) * (1 if which == "upper" else -1), "speedbrake", rig.eased(np.radians(FACTS["travel"]["speedbrake"]["value"]) / 1))
			m.loft(node, f"brake.{which}.{word}", rows * k, "paint", closed=True, smooth=False)
			for i in (0, -1):
				mesh.ladder(m.part(node), f"brake.{which}.{word}.{i}", rows[i] * k, 0, "paint", rows[1 if i == 0 else -2].mean(0) * k)
	nozzle(m)


def nozzle(m):
	turn = np.linspace(0, 2 * np.pi, 49)[:-1]
	for k in range(A.COUNT):
		face, back = A.outer(k)
		face, back = framed(face), framed(back)
		a = A.turn(k)
		hinge = framed(A.ring(A.NOZZLE["fore"], A.ramp(A.NOZZLE["radius"], A.NOZZLE["fore"]), a))
		node = m.joint(f"nozzle_petal_{k + 1}", hinge, None, "rotate", (0, np.sin(a), -np.cos(a)), "nozzle", [[0.0, 0.0], [1.0, np.radians(A.NOZZLE.get("closes", 12))]])
		axis = np.array([540, 0, 100.0])
		m.loft(node, "petal", face, "burnt", inside=axis, copy=k)
		m.loft(node, "petal.back", back, "burnt", inside=axis, inward=True, copy=k)
		rim = np.concatenate([face[:, 0], face[-1, 1:], face[::-1, -1][1:]]), np.concatenate([back[:, 0], back[-1, 1:], back[::-1, -1][1:]])
		m.loft(node, "petal.rim", np.stack(rim), "burnt", inside=face.mean((0, 1)), copy=k, smooth=False)
		inside, behind = (framed(v) for v in A.inner(k))
		m.loft(node, "lip", inside, "nozzle", inside=axis, inward=True, copy=k)
		m.loft(node, "lip.back", behind, "burnt", inside=axis, copy=k)
		m.loft(node, "lip.edge", np.stack([behind[-1], inside[-1]]), "burnt", facing=(1, 0, 0), copy=k)
	throat = framed(A.throat())[:, :-1]
	ring = both(framed(housing.even([airframe.BODY["ring"]], 1.5)))[0]
	middle = np.array([airframe.BODY["ring"], 0, A.middle(airframe.BODY["ring"])])
	reach = np.linalg.norm(ring - middle, axis=1, keepdims=True)
	m.loft("airframe", "housing.end", [ring, middle + (ring - middle) * 19 / reach], "bare", facing=(1, 0, 0), closed=True, smooth=False)
	fore, r = A.NOZZLE["fore"], A.ramp(A.NOZZLE["radius"], A.NOZZLE["fore"])
	around = np.linspace(0, 2 * np.pi, 61)[:-1]
	m.loft("airframe", "nozzle.band", [framed(A.ring(s, v, around)) for s, v in ((fore - 0.4, r - 1.6), (fore - 0.4, r + 0.35), (fore + 0.5, r + 0.35), (fore + 0.5, r - 1.6))], "bare", closed=True, smooth=False)
	m.loft("airframe", "throat", throat, "nozzle", closed=True, inward=True)
	tailpipe(m)


def tailpipe(m):
	"""What shows through the nozzle: the liner's stepped rings, the flameholder in it with its spray rings, and the turbine with its cone."""
	t = FACTS["aft"]["tailpipe"]
	liner, holder, turbine = t["liner"], t["holder"], t["turbine"]
	around = lambda count: np.linspace(0, 2 * np.pi, count, endpoint=False)
	rings = lambda rows, count: [framed(A.ring(s, r, around(count))) for s, r in rows]
	radial = lambda s, a: (np.array([0, np.cos(a), np.sin(a)]), np.array([0, -np.sin(a), np.cos(a)]), np.array([s, 0, A.middle(s)]))     # out from the axis, round it, and the axis there
	# each ring of the liner draws in to its edge and the next starts outside it, so each step faces aft
	wide, less, ahead = liner["radius"], liner["radius"] - liner["step"], turbine["at"] - 4
	rows = [(ahead, wide)]
	for s in [*liner["lips"], liner["rim"]]:
		rows += [(s, less), (s + 0.02, wide)]
	m.loft("airframe", "liner", rings([*rows[:-1], (liner["rim"], wide + 0.5)], 48), "liner", closed=True, inward=True)
	# between the liner and the turbine's case the bypass's way in, dark
	case = turbine["case"]
	m.loft("airframe", "liner.back", rings([(ahead, wide), (ahead, case)], 48), "dark", facing=(1, 0, 0), closed=True, smooth=False)
	m.loft("airframe", "turbine.case", rings([(ahead, case + 0.15), (turbine["at"] + 5, case + 0.15), (turbine["at"] + 5, case)], 48), "nozzle", closed=True)
	m.loft("airframe", "turbine.case.in", rings([(ahead, case), (turbine["at"] + 5, case)], 48), "nozzle", closed=True, inward=True)
	m.cap("airframe", "turbine.back", rings([(ahead + 0.5, case)], 48)[0], "dark", [ahead - 30, 0, A.middle(ahead)])
	hub, tip = turbine["hub"], turbine["tip"]
	pitch = 2 * np.pi / turbine["blades"]
	for i in range(turbine["blades"]):
		u, v, middle = radial(turbine["at"], (i + 0.5) * pitch)
		m.loft("airframe", "rotor", [[middle + u * r + v * (r * pitch * x) + [d, 0, 0] for x, d in ((-0.30, -1.9), (0.22, 0))] for r in (hub - 0.1, (hub + tip) / 2, tip)], "nozzle", facing=(1, 0, 0), copy=i, smooth=False)
	for i in range(turbine["struts"]):
		u, v, middle = radial(turbine["at"] + 1.6, i * 2 * np.pi / turbine["struts"])
		m.box("airframe", "strut", middle + u * (hub + case) / 2, ((case - hub) / 2 + 0.05, 0.12, 0.5), "nozzle", axes=[u, v, (1, 0, 0)], copy=i)
	cone = turbine["cone"]
	m.loft("airframe", "flange", rings([(ahead + 0.5, hub), *cone[:3]], 36), "nozzle", closed=True)
	m.loft("airframe", "turbine.cone", rings(cone[2:], 36), "nozzle", closed=True)
	m.cap("airframe", "turbine.cone.end", rings(cone[-1:], 36)[0], "nozzle", [cone[0][0], 0, A.middle(cone[0][0])])
	# the flameholder: gutters open aft, a ring and its arms; what holds the ring stands ahead of it
	at, (inner, outer), deep, half = holder["at"], holder["ring"], holder["deep"], holder["wide"]
	between = (inner + outer) / 2
	m.loft("airframe", "holder.ring", rings([(at, outer), (at - deep, between), (at, inner), (at - deep * 0.7, between), (at, outer)], 60), "burner", closed=True)
	for i in range(holder["arms"]):
		u, v, middle = radial(at, i * 2 * np.pi / holder["arms"])
		for word, near, far in (("out", outer - 0.1, holder["out"]), ("in", inner + 0.1, holder["in"][i % 2 == 0])):
			for face, lift in (("", 0.0), (".front", -0.35)):
				row = lambda r, d: [middle + u * r + v * (half * x) + [-d * (1 - abs(x)) + lift * (1 - abs(x)), 0, 0] for x in (-1, 0, 1)]
				m.loft("airframe", f"holder.{word}{face}", [row(near, 1.0), row(far, 1.0)], "burner", facing=(-1 if lift else 1, 0, 0), copy=i, smooth=False)
	for i in range(6):
		u, v, middle = radial(at, (i + 0.5) * np.pi / 3)
		m.tube("airframe", "holder.stay", [middle + u * between - [deep, 0, 0], middle + u * (case + 0.1) - [at - turbine["at"] - 4.5, 0, 0]], 0.3, "nozzle", columns=5, copy=i)
	for k, (s, r) in enumerate(t["spray"]):
		m.loft("airframe", f"holder.spray.{k}", rings([(s, r + 0.22), (s - 0.22, r), (s, r - 0.22), (s + 0.22, r), (s, r + 0.22)], 36), "nozzle", closed=True)


def assemble(plus=False):
	"""The Block 52, or with plus the Block 52+."""
	m = Model()
	rail = body(m, plus)
	intakes(m)
	canopy(m, rail)
	wings(m)
	tails(m)
	aftward(m)
	gear.fit(m)
	details.fit(m, gear.opened, gear.outlined, plus)
	pit.aboard(m)
	crew.aboard(m)
	stores.fit(m, lambda s, b: wing.point((np.asarray(s, float) - surfaces.line(wing.leading, b)) / wing.chord(b), b, -1)[..., 1])
	if plus:
		conformal.fit(m)
	return m
