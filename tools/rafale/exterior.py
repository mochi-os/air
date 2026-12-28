# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Rafale EH's exterior as gathered faces (mesh.py), one part a joint, in the
# working frame of airframe.py: millimetres, s aft, y to starboard, z up. numpy
# only, so it can be looked at and measured without Blender (look.py); build.py
# makes the model of it. Model, patch(), blade(), nosed(), cove() and the joints'
# pattern follow the Typhoon's exterior.py, so the jets share one build.
import numpy as np

import airframe as A
import mesh
import rig

SIDES = ((1, "right"), (-1, "left"))
PORT = np.array([1, -1, 1])
WHOLE = [[-np.pi, -np.pi], [np.pi, np.pi]]   # a joint its drive turns as it reads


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
		mesh.loft(self.part(node), name, rings, finish, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		mesh.cap(self.part(node), name, ring, finish, inside, **how)

	def pair(self, node, name, rings, finish, inside=None, facing=None, **how):
		# A starboard sheet and its mirror image on one part
		for side, word in SIDES:
			mirror = lambda v: None if v is None else np.asarray(v, float) * [1, side, 1]
			self.loft(node, f"{name}.{word}", mirror(rings), finish, inside=mirror(inside), facing=mirror(facing), **how)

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


def steps(a, b, step):
	return np.linspace(a, b, max(2, int(np.ceil(abs(b - a) / step)) + 1))


def flat(v):
	return lambda x: np.full(np.shape(x), float(v))


GLAZED = np.unique(np.concatenate([A.GLASS + (2850 - A.GLASS) * np.linspace(0, 1, 16) ** 1.7, steps(2850, A.JOIN, 50)]))     # the body's rings under the canopy
HEEL = 6020.0     # where the skin behind the canopy becomes one with the body's top


# --- body -----------------------------------------------------------------------------
WING = 7142.0     # where the body's edge becomes the wing's leading edge


def rounded(s, up, low):
	# The body's edge ahead of the wing turned round, as the wing's nose is (ex-FR24b, ex-INamb1, ex-FR130): the upper skin ends
	# and the lower one starts at the middle of an arc that leaves each 17 mm from the corner. Behind it the same columns, evenly
	over, under = [], []
	for x, u, l in zip(s, up, low):
		if x <= WING:
			corner = (u[-1] + l[0]) / 2
			a, b = u[-2] - corner, l[1] - corner
			a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
			reach = 0.2 + 16.8 * float(A.ease(x, A.JOIN, A.JOIN + 350))
			half = np.arccos(np.clip(a @ b, -1, 1)) / 2
			way = (a + b) / np.linalg.norm(a + b)
			middle = corner + way * reach / np.cos(half)
			first, last = corner + a * reach - middle, corner + b * reach - middle
			whole = np.pi - 2 * half
			arc = [middle + (first * np.sin((1 - t) * whole) + last * np.sin(t * whole)) / np.sin(whole) for t in (0, 0.25, 0.5, 0.75, 1)]
			over.append(np.vstack([u[:-1], arc[:3]]))
			under.append(np.vstack([arc[2:], l[1:]]))
		else:
			between = lambda p, q: [p + (q - p) * t for t in (1 / 3, 2 / 3)]
			over.append(np.vstack([u[:-1], *between(u[-2], u[-1]), u[-1]]))
			under.append(np.vstack([l[0], *between(l[0], l[1]), l[1:]]))
	return np.array(over), np.array(under)


DISPENSER = A.FACTS["layout"]["dispenser"]
SHELF = tuple(DISPENSER["along"])     # where the dispensers' shelf starts, starts to rise and is back up to the skin
STRIP = A.UPPER[4] + 3     # the upper skin's columns from their seam out to its edge, both counted
HEELS = A.curved(DISPENSER["foot"])     # the foot of the shelf's inner wall


def seam(s):
	# How far along the upper skin the dispensers' seam runs, as chart.py reads it
	ring = A.aft(np.array([float(s)]))[0][0]
	return float(np.linalg.norm(np.diff(ring[: 1 - A.UPPER[4]], axis=0), axis=1)[: sum(A.UPPER[:4])].sum())


def shelf(s, strip):
	# The shelf's section at stations: from the seam down its wall to the foot and out to the edge, in the skin's own columns there; aft the foot climbs to the seam
	s = np.asarray(s, float)
	seam, edge = strip[:, :1], strip[:, -1:]
	climb = np.clip((s - SHELF[1]) / (SHELF[2] - 30 - SHELF[1]), 0, 1)[:, None, None]
	foot = np.column_stack([s, HEELS(s)])[:, None] * (1 - climb) + seam * climb
	t = np.linspace(0, 1, strip.shape[1] - 2)[None, :, None]
	deep = np.concatenate([seam, seam * 0.55 + foot * 0.45 + [0, 7, 0] * (1 - climb), foot * (1 - t) + edge * t], 1)
	k = np.clip((SHELF[2] - s) / 30, 0, 1)[:, None, None]
	return strip + (deep - strip) * k


def on_shelf(s, v):
	# Places on the starboard shelf: aft, and across it from its wall's foot as a share of the way to the edge
	s, v = np.broadcast_arrays(np.asarray(s, float), np.asarray(v, float))
	flat_ = s.ravel()
	up = rounded(flat_, *A.aft(flat_))[0][:, -STRIP:]
	ring = shelf(flat_, up)[:, 2:]
	at = v.ravel() * (ring.shape[1] - 1)
	i = np.clip(at.astype(int), 0, ring.shape[1] - 2)
	k, n = (at - i)[:, None], np.arange(len(flat_))
	return (ring[n, i] * (1 - k) + ring[n, i + 1] * k).reshape(*s.shape, 3)


def body(m):
	tip = A.RADOME * np.linspace(0, 1, 40) ** 1.6
	tip[0] = 0.5
	radome = A.nose(tip)
	m.loft("airframe", "radome", A.both(radome), "radome", closed=True, round_=2)
	m.cap("airframe", "radome.tip", A.both(radome)[0], "radome", (100, 0, 0))
	s = steps(A.RADOME, A.GLASS, 45)
	m.loft("airframe", "collar", A.both(A.front(s)), "paint", closed=True, round_=2)
	m.pair("airframe", "fore", A.fore(GLAZED), "paint", inside=(3800, 0, 200), along=2)
	s = np.unique(np.concatenate([steps(A.JOIN, 7600, 35), [WING, WING - 12], steps(7600, A.END, 60), [HEEL, A.SHOULDER], SHELF, steps(SHELF[1], SHELF[2] - 30, 42)]))
	cuts = (A.JOIN, HEEL, 8300, 9800, A.SHOULDER, SHELF[0], SHELF[2], A.END)
	for a, b in zip(cuts, cuts[1:]):
		part = np.unique(np.concatenate([[a], s[(s > a) & (s < b)], [b]]))
		up, low = A.aft(part)
		if a >= HEEL:     # the spine and the body's top are one skin
			up = np.concatenate([on_spine(part[:, None], columns_(part)), up[:, 1:]], 1)
		up, low = rounded(part, up, low)
		if a == SHELF[0]:     # the dispensers' shelf, sunk in the skin between their seam and the outer edge
			sunken = shelf(part, up[:, -STRIP:])
			m.pair("airframe", "shelf", sunken, "paint", inside=((a + b) / 2, 1000, -400))
			for side, word in SIDES:
				m.cap("airframe", f"shelf.step.{word}", np.vstack([up[0, -STRIP:], sunken[0, -2:0:-1]]) * [1, side, 1], "paint", (a - 100, side * 1150, 170))
			up = up[:, : 1 - STRIP]
		m.pair("airframe", f"upper.{a:.0f}", up, "paint", inside=((a + b) / 2, 300, 0))
		m.pair("airframe", f"lower.{a:.0f}", low, "paint", inside=((a + b) / 2, 300, 0))
	# the dispensers' housing and the side fairing: their outer face, from over the wing back past the elevon's root
	s = np.unique(np.concatenate([s[s >= A.SHOULDER], [A.SHOULDER]]))
	p = A.sections(s)
	m.pair("airframe", "side", np.stack([np.column_stack([s, p[:, 5]]), np.column_stack([s, p[:, 6]])], 1), "paint", inside=(12700, 500, 0))


# --- intakes -----------------------------------------------------------------------------
# The front edge of each intake, round from the top of its inner wall over the lip and under to the wall's foot and back up it:
# (out, up, station), met from ex-FR24b and ex-IN8468424 (marks-2026-12-22/edge.py)
EDGE = np.array([[559, -50, 4941], [619, 19, 4950], [698, 74, 4963], [798, 123, 4983], [897, 163, 5004], [985, 176, 5027], [1035, 170, 5090], [1062, 140, 5140], [1077, 100, 5160], [1079, 0, 5153], [1061, -100, 5145], [1029, -200, 5139], [974, -300, 5137], [894, -389, 5142], [779, -454, 5147], [600, -479, 5123], [470, -478, 5080], [380, -492, 4990], [321, -500, 4932], [288, -503, 4924], [329, -415, 4932], [371, -332, 4936], [412, -264, 4936], [457, -198, 4936], [507, -126, 4935], [559, -50, 4941]], float)
FACE = 10420.0     # the engines' front face
MOUTH = 44.0       # how far back the edge's round reaches


def loop(s):
	# The whole ring of an intake's outside at stations: the cowl from the top of its inner wall round to its foot, then up that wall
	s = np.asarray(s, float)
	return np.concatenate([A.cowl(s), A.inner(s)[:, 1:-1]], 1)


def _along(p, line):
	# How far along a line of points each place lies, by the nearest point of it, 0 to 1
	a, b = line[:-1], line[1:]
	d = b - a
	t = np.clip(((p[:, None] - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-9), 0, 1)
	near = np.linalg.norm(p[:, None] - (a + d * t[..., None]), axis=2)
	k = near.argmin(1)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(d, axis=1))])
	return (step[k] + t[np.arange(len(p)), k] * np.linalg.norm(d[k], axis=1)) / step[-1]


def unlooped(line, ring, spare=5):
	# An outline set in from `ring` further than a corner's radius loops over itself there: cut at the crossing, its columns laid along what is left as
	# they lie along the ring
	n, p = len(line), line[:, 1:]
	turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	cross = [(i, j) for i in range(n - 1) for j in range(i + 2, min(i + n // 4, n - 1))
		if turn(p[i], p[i + 1], p[j]) * turn(p[i], p[i + 1], p[j + 1]) < 0 and turn(p[j], p[j + 1], p[i]) * turn(p[j], p[j + 1], p[i + 1]) < 0]
	if not cross:
		return line
	i, j = max(cross, key=lambda c: c[1] - c[0])
	if i < spare or j + 1 + spare >= n or any(b < i or a > j for a, b in cross):
		raise ValueError("the intake's lip loops somewhere else too")
	one, two = turn(p[j], p[j + 1], p[i]), turn(p[j], p[j + 1], p[i + 1])
	at = line[i] + (line[i + 1] - line[i]) * one / (one - two)
	low, high = i - spare, j + 1 + spare
	kept = np.vstack([line[low:i + 1], at, line[j + 1:high + 1]])
	along = lambda q: np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q[:, 1:], axis=0), axis=1))])
	old, new = along(ring[low:high + 1]), along(kept)
	out = line.copy()
	out[low:high + 1] = np.stack([np.interp(old / old[-1], new / new[-1], kept[:, k]) for k in range(3)], 1)
	return out


def intakes(m):
	first = loop(np.array([A.LIP]))[0]
	n = len(first)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(EDGE[:, :2], axis=0), axis=1))])
	front = np.interp(_along(first[:, 1:], EDGE[:, :2]), step / step[-1], EDGE[:, 2])
	for _ in range(3):
		front = (np.roll(front, 1) + 2 * front + np.roll(front, -1)) / 4
	grid = np.unique(np.concatenate([[4900.0, A.LIP], steps(A.LIP, A.JOIN, 40)]))
	dense = loop(grid)
	def at(stations):     # the ring with each column at its own station
		i = np.clip(np.searchsorted(grid, stations, "right") - 1, 0, len(grid) - 2)
		t = ((stations - grid[i]) / (grid[i + 1] - grid[i]))[..., None]
		c = np.broadcast_to(np.arange(n), stations.shape)
		out = dense[i, c] * (1 - t) + dense[i + 1, c] * t
		out[..., 0] = stations
		return out
	start = front + MOUTH
	outer = at(start + (A.JOIN - start) * np.linspace(0, 1, 20)[:, None])
	# inward across the ring, square to it
	ring = at(start)
	way = np.roll(ring, -1, 0) - np.roll(ring, 1, 0)
	inward = np.stack([np.zeros(n), way[:, 2], -way[:, 1]], 1)
	for _ in range(2):
		inward = np.roll(inward, 1, 0) + 2 * inward + np.roll(inward, -1, 0)
	inward /= np.linalg.norm(inward, axis=1, keepdims=True)
	middle = ring.mean(0)
	inward *= np.sign(((middle - ring) * inward).sum(1).mean())
	thick = 34 + 14 * A.ease(5130 - front, 0, 150)     # the lip's, and the wall's
	a = np.linspace(0, np.pi, 11)
	inside = unlooped(ring + inward * thick[:, None], ring)     # the wall is thicker than the lower corner's radius
	nose = np.array([ring + (inside - ring) * (1 - np.cos(v)) / 2 - [MOUTH * np.sin(v), 0, 0] for v in a])
	inner = nose[-1]
	# the duct: from the mouth's own outline to the engine's round face
	hub = inner[:, 1:].mean(0)
	turn = np.arctan2(inner[:, 1] - hub[0], inner[:, 2] - hub[1])
	path = A.curved([[5000, *hub], [5700, hub[0] - 50, hub[1] + 90], [7450, 430, 371], [8400, 430, 371], [FACE - 200, 507, 122], [FACE, 507, 118]])     # over the main wheels' bays, guessed: as high as the spine allows, and flattened there
	shift = hub - path(inner[:, 0])     # the mouth is swept: each column starts on the lip, wherever the path has got to there
	rows = []
	for t in np.linspace(0, 1, 44) ** 1.15:
		s = inner[:, 0] + (FACE - inner[:, 0]) * t
		k = A.ease(s, 5200, 7500)[:, None]
		c = path(s) + shift * (1 - k)
		flat = 1 - np.where(np.cos(turn) < 0, 0.275, 0.14) * A.ease(s, 6600, 7450) * (1 - A.ease(s, 8550, 9400))     # flatter below, over the stowed wheel
		q = (inner[:, 1:] - hub) * (1 - k) + (345 + 20 * A.ease(s, 8400, 10000))[:, None] * np.stack([np.sin(turn), flat * np.cos(turn)], 1) * k
		rows.append(np.column_stack([s, c + q]))
	duct = np.array(rows)
	fade = 9     # rows of the duct in the skin's grey before it goes dark
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		m.loft("airframe", f"cowl.{word}", outer * mirror, "paint", closed=True)
		m.loft("airframe", f"lip.{word}", nose * mirror, "paint", inside=(5600, *(ring.mean(0) * mirror)[1:]), closed=True)
		m.loft("airframe", f"duct.{word}", duct * mirror, lambda i, j: "paint" if i < 2 else "duct", closed=True, inward=True)
		face = duct[-1] * mirror
		m.cap("airframe", f"fan.{word}", face, "dark", face.mean(0) + [500, 0, 0])
		fan(m, word, face.mean(0) - [30, 0, 0], 365.0)
	diverter(m)


def fan(m, word, middle, radius):
	# The engine's front face down the duct: vanes and spinner, guessed
	turn = np.linspace(0, 2 * np.pi, 20, endpoint=False)
	m.loft("airframe", f"spinner.{word}", [[middle + [-(1 - (r / 110) ** 2) * 170 - 40, r * np.sin(a), r * np.cos(a)] for a in turn] for r in (2, 30, 60, 85, 102, 110)], "metal", closed=True)
	for i in range(15):
		a = 2 * np.pi * i / 15
		u, v = np.array([0, np.sin(a), np.cos(a)]), np.array([0, np.cos(a), -np.sin(a)])
		rows = [[middle + u * r + v * (w * t) + [-60 + 45 * t, 0, 0] for t in (-1, 1)] for r, w in ((102, 26), (230, 44), (radius - 4, 62))]
		m.loft("airframe", f"blade.{word}", rows, "metal", facing=(-1, 0, 0), copy=i, smooth=False)


def diverter(m):
	# What closes the slot between the body and each intake's wall: a ramp from the body back to the wall, two openings in it (ex-FR562, ex-FR24b)
	near, far = A.fore(np.array([5215.0]))[0], loop(np.array([5470.0]))[0]
	body_ = near[(near[:, 2] < 420) & (near[:, 1] < 1060)]
	k = np.linspace(0, 1, 25)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(body_, axis=0), axis=1))])
	a = np.column_stack([np.interp(k * step[-1] * 0.93, step, body_[:, i]) for i in range(3)])
	def belly(at, y):     # the body's underside, y out
		ring = A.fore(np.array([at]))[0]
		low = ring[ring[:, 1].argmax():][::-1]
		return float(np.interp(y, low[:, 1], low[:, 2]))
	foot = far[-10:][::-1]
	over = np.array([q[2] - belly(q[0], q[1]) for q in foot])
	n = int(np.argmax(over < 0))
	foot = np.vstack([foot[:n], foot[n - 1] + (foot[n] - foot[n - 1]) * over[n - 1] / (over[n - 1] - over[n])])     # down to where the wall passes the belly
	wall = np.vstack([far[:14][::-1], foot])     # from the top's outer side in over the wall and down it to its foot
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(wall, axis=0), axis=1))])
	b = np.column_stack([np.interp(k * step[-1], step, wall[:, i]) for i in range(3)])
	rows = np.array([a * (1 - t) + b * t for t in np.linspace(0, 1, 7)])
	for row in rows:     # its foot along the belly, not straight across under it
		row[:, 2] += (belly(*row[-1, :2]) + 2 - row[-1, 2]) * A.ease(np.arange(len(k)), 16, 24)
	m.pair("airframe", "diverter", rows, lambda i, j: "dark" if 1 <= i < 6 and (10 <= j < 14 or 15 <= j < 20) else "paint", facing=(-1, 0.3, 0))
	# and the slot's end, where the body's skin and the intake's become one
	own = A.fore(np.array([A.JOIN]))[0][:, 1:]
	under = own[own[:, 0].argmax():]
	lies = lambda z: np.interp(-z, -under[:, 1], under[:, 0])     # how far out the body's lower side stands at a height
	top = A.cowl(np.array([A.JOIN]))[0][:, 1:]
	top = top[: top[:, 0].argmax()]
	top = np.vstack([top[top[:, 0] < 960.0], [960.0, np.interp(960.0, top[:, 0], top[:, 1])]])[::-1]     # from where the one skin starts, in toward the body
	n = int(np.argmax(lies(top[:, 1]) >= top[:, 0]))
	floor = top[: n + 1]
	z = np.linspace(345.0, floor[-1, 1], 6)
	ring = np.vstack([np.column_stack([lies(z), z]), floor[::-1]])
	for side, word in SIDES:
		q = np.column_stack([np.full(len(ring), A.JOIN + 5), ring[:, 0] * side, ring[:, 1]])
		m.cap("airframe", f"diverter.end.{word}", q, "paint", q.mean(0) + [300, 0, 0])


# --- canopy --------------------------------------------------------------------------------
# Edges across it, read off the photos laid on its skin (chart.py): how far round from the middle line, mm -> station
SCREEN = A.curved([[0, 3445], [100, 3450], [200, 3460], [300, 3475], [400, 3500], [500, 3530], [600, 3565], [650, 3585]])     # the windscreen glass's rear edge
ARCH = A.curved([[0, 3515], [100, 3525], [200, 3545], [300, 3565], [400, 3590], [500, 3615], [600, 3645], [700, 3672], [790, 3700]])     # the joint between windscreen and canopy
FRONT = A.curved([[0, 3555], [100, 3558], [200, 3570], [300, 3590], [400, 3612], [500, 3640], [600, 3670], [700, 3715], [750, 3755]])     # the main glass's front edge
REAR = A.curved([[0, 4825], [200, 4815], [300, 4800], [400, 4780], [500, 4750], [600, 4715], [650, 4695], [700, 4655], [750, 4590]])     # and its rear
PANE = A.curved([[0, 4890], [100, 4885], [200, 4880], [300, 4868], [400, 4850], [500, 4830], [600, 4805], [650, 4790]])     # the rear pane's front edge
LAST = A.curved([[0, 5945], [100, 5915], [200, 5890], [300, 5860], [400, 5835], [500, 5795]])     # and its rear
SEAM = A.curved([[0, 5985], [300, 6005], [560, 6010]])     # the canopy's own rear edge
# The panes' lower edges, station -> how far round
LOW_SCREEN = A.curved([[2358, -14], [3440, -14], [3500, -26], [3545, -62], [3585, -130]])     # below the skin's foot by so much less
LOW_MAIN = A.curved([[3755, 750], [3780, 772], [3810, 785], [3850, 790], [4450, 790], [4500, 783], [4550, 768], [4590, 750]])
# The canopy's joint with the body, station -> how far round the body's skin below the canopy's foot (ex-IN028a, ex-FR4GX, ex-FR30GE closed, 5; ex-FR130 open)
HEM = A.curved([[3500, 133], [3744, 130], [4000, 126], [4200, 119], [4500, 105], [4800, 91], [5000, 76], [5200, 67], [5300, 63], [5400, 55], [5500, 46], [5600, 37], [5700, 27], [5800, 16], [5900, 6], [5960, 0]])
LOW_REAR = A.curved([[4790, 700], [4800, 716], [4830, 719], [5000, 692], [5200, 655], [5400, 615], [5600, 575], [5700, 550], [5760, 528], [5795, 500]])


def _dense():
	s = np.unique(np.concatenate([[A.GLASS + 0.5], GLAZED[1:], steps(A.JOIN, 14500, 25)]))
	p = A.spine(s, 160)
	step = np.concatenate([np.zeros((len(s), 1)), np.cumsum(np.linalg.norm(np.diff(p[..., 1:], axis=1), axis=2), axis=1)], 1)
	return s, p, step


_s, _p, _step = _dense()


def foot(s):
	# How far round the canopy's or the spine's section its foot is from the middle line
	return np.interp(s, _s, _step[:, -1])


def on_spine(s, round_):
	# Points on the windscreen, the canopy and the spine, `round_` mm from the middle line along the section
	s, v = np.broadcast_arrays(np.asarray(s, float), np.asarray(round_, float))
	i = np.clip(np.searchsorted(_s, s, "right") - 1, 0, len(_s) - 2)
	t = np.clip((s - _s[i]) / (_s[i + 1] - _s[i]), 0, 1)
	share = np.clip(v / np.maximum(foot(s), 1e-6), 0, 1)
	def one(k):
		want = share * _step[k, -1]
		j = np.clip((_step[k] < want[..., None]).sum(-1) - 1, 0, _step.shape[1] - 2)
		u = np.clip((want - _step[k, j]) / np.maximum(_step[k, j + 1] - _step[k, j], 1e-9), 0, 1)[..., None]
		return _p[k, j] * (1 - u) + _p[k, j + 1] * u
	out = one(i) * (1 - t)[..., None] + one(i + 1) * t[..., None]
	out[..., 0] = s
	return out


def hem(s):
	# The canopy's joint with the body, starboard: points at stations
	out = []
	for v in np.atleast_1d(np.asarray(s, float)):
		ring = A.fore(np.array([v]))[0] if v <= A.JOIN else A.aft(np.array([v]))[0][0]
		along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring[:, 1:], axis=0), axis=1))])
		out.append([v, *(np.interp(float(HEM(v)), along, ring[:, k]) for k in (1, 2))])
	return np.array(out)


def hinge():
	# The canopy's hinge, along the starboard side of its joint: (a place on it, its direction)
	a, b = hem([3900.0, 5700.0])
	return a + [0, 14, -10], a - b


def columns_(s, count=30):
	return np.linspace(0, 1, count)[None] * foot(np.asarray(s, float))[:, None]


def patch(first, last, low, high, along, columns, near=1.0, far=1.0):
	# A sheet on the canopy between two edges across it (mm round -> station) and from `low` to `high` (station -> mm round)
	# near, far: above 1, how much closer together its rows stand toward either edge
	k = np.linspace(0, 1, columns)[None, :]
	t = np.linspace(0, 1, along)[:, None]
	t = t ** near if far == 1 else 1 - (1 - t) ** far
	v = np.broadcast_to(k * 700, (along, columns)).copy()
	for _ in range(30):   # the edges depend on each other: settle both
		a, b = first(v), last(v)
		s = a + (b - a) * t
		v = low(s) + (high(s) - low(s)) * k
	return on_spine(s, v)


def framed(m, node, name, p, deep=26.0):
	# A frame's skin and the side it shows to the cockpit
	m.pair(node, name, p, "paint", inside=(p[..., 0].mean(), 0, 620))
	middle = np.stack([p[..., 0], p[..., 1] * 0, np.full(p.shape[:2], 640.0)], -1)
	way = middle - p
	q = p + way / np.linalg.norm(way, axis=2, keepdims=True) * deep
	m.pair(node, f"{name}.lining", q, "cockpit", inside=(p[..., 0].mean(), 0, 620), inward=True)
	edges = [("fore", p[0], q[0], p[0] - p[1]), ("aft", p[-1], q[-1], p[-1] - p[-2]), ("foot", p[:, -1], q[:, -1], p[:, -1] - p[:, -2])]
	if np.abs(p[:, 0, 1]).max() > 1:     # one that stops at a pane's edge, not on the middle line
		edges.append(("pane", p[:, 0], q[:, 0], p[:, 0] - p[:, 1]))
	for word, a, b, way in edges:
		m.pair(node, f"{name}.edge.{word}", np.array([a, b]), "cockpit", facing=way.mean(0), smooth=False)


def canopy(m):
	low = lambda s: foot(s) + LOW_SCREEN(s)
	start = flat(A.GLASS + 0.5)
	m.pair("airframe", "screen", patch(start, SCREEN, flat(0), lambda s: np.maximum(low(s), foot(s) * 0.5), 44, 30, near=2.0), "glass", inside=(3300, 0, 500))
	framed(m, "airframe", "screen.sill", patch(start, flat(3585), lambda s: np.maximum(low(s), foot(s) * 0.5), foot, 44, 5, near=2.0), 16)
	framed(m, "airframe", "screen.arch", patch(SCREEN, ARCH, flat(0), foot, 5, 34))
	# the canopy: one piece from the arch back, hinged along its starboard sill (ex-FR130, ex-IN8468338)
	at, way = hinge()
	node = m.joint("canopy", at, None, "rotate", way, "canopy", rig.eased(0.96))
	# below its foot it carries on down over the body's side to the joint: that strip is cut from the body's skin
	line = hem(np.concatenate([steps(3690, 5960, 30), [6100.0]]))
	above = lambda v: np.stack([v[:, 0], v[:, 2] - np.interp(v[:, 0], line[:, 0], line[:, 2])], 1)
	for side, word in SIDES:
		strip = mesh.cut(m.part("airframe"), [(3744.5, 0), (3663.0, 200), (6008, 200), (6008, 0)], above, lambda f, n, c, side=side: f == "paint" and n[1] * side > 0 and abs(c[1]) > 380, 0.5)
		mesh.plate(strip, f"canopy.skirt.{word}", 24.0, "cockpit", "cockpit")
		mesh.merge(m.part(node), strip)
	head = lambda v: ARCH(v) + 5
	framed(m, node, "canopy.front", patch(head, FRONT, flat(0), foot, 4, 34))
	m.pair(node, "canopy.glass", patch(FRONT, REAR, flat(0), LOW_MAIN, 36, 34), "glass", inside=(4200, 0, 500))
	framed(m, node, "canopy.sill", patch(flat(3755), flat(4590), LOW_MAIN, foot, 26, 4))
	framed(m, node, "canopy.middle", patch(REAR, PANE, flat(0), foot, 4, 34))
	m.pair(node, "canopy.pane", patch(PANE, LAST, flat(0), LOW_REAR, 36, 30), "glass", inside=(5300, 0, 500))
	framed(m, node, "canopy.heel.sill", patch(flat(4790), flat(5795), LOW_REAR, foot, 30, 4))
	framed(m, node, "canopy.heel", patch(LAST, SEAM, flat(0), foot, 6, 30))
	m.pair("airframe", "spine.fore", patch(lambda v: SEAM(v) + 4, flat(HEEL), flat(0), foot, 3, 30), "paint", inside=(6000, 0, 300))
	for name, edge, gap in (("front", ARCH, 5), ("rear", SEAM, 4)):     # the seal behind each joint, which the gap shows
		p = patch(lambda v: edge(v) - 9, lambda v: edge(v) + gap + 9, flat(0), foot, 2, 30)
		way = np.stack([0 * p[..., 0], -p[..., 1], 640 - p[..., 2]], -1)
		m.pair("airframe", f"canopy.seal.{name}", p + way / np.linalg.norm(way, axis=2, keepdims=True) * 7, "dark", inside=(p[..., 0].mean(), 0, 620))
	tub(m)


def tub(m):
	# The cockpit's walls and floor under the glass, seen from outside: from the joint down where the canopy opens, else from the glass's foot
	s = np.concatenate([[2372.0, 2420, 2560, 2700], steps(2850, 3650, 100), [3700.0, 3745.0], steps(3800, 6000, 100)])
	ledge = np.where((s >= 3745)[:, None], hem(s), on_spine(s, foot(s)))
	edge = ledge - [0, 1, 0] * np.minimum(ledge[:, 1:2] * 0.4, 22) - [0, 0, 6]
	half = np.minimum(edge[:, 1] * 0.97, 360.0)
	floor = np.interp(s, [2372, 2420, 2700, 3000, 3480, 3600, 5000, 5950], [690, 640, 420, 110, 100, 40, 40, 560])
	rows = np.stack([ledge, edge, np.column_stack([s, half, edge[:, 2] - 60]), np.column_stack([s, half, floor]), np.column_stack([s, 0 * s, floor])], 1)
	m.pair("airframe", "tub", rows, "cockpit", inside=(4300, 0, 500), inward=True, smooth=False)
	for k, name in ((0, "fore"), (-1, "aft")):
		ring = np.vstack([rows[k], rows[k][-2::-1] * PORT])
		m.cap("airframe", f"tub.{name}", ring, "cockpit", ring.mean(0) + [-300 if k == 0 else 300, 0, 0])
	arch = patch(lambda v: SEAM(v) + 4, flat(HEEL), flat(0), foot, 3, 30)[0]     # and what closes the spine behind them, seen through the rear pane
	arch = np.vstack([arch, arch[-1] - [0, 0, 60]])
	m.cap("airframe", "spine.face", np.vstack([arch, arch[:0:-1] * PORT]), "cockpit", arch.mean(0) + [300, 0, 0])


def tailbox(m):
	# The box under the fin, past the body's end: narrowing, its lower corners rounding in, its end a pale cap leaning forward (ex-IN028b, ex-IN8468424)
	turn = np.linspace(0, 2 * np.pi, 64, endpoint=False) + np.pi / 64
	def ring(s, grow=0.0):
		k = A.ease(s, A.END, 14300)
		first = on_spine(np.full(1, A.END), foot(np.array([A.END])))[0]
		half = first[1] + (118.0 - first[1]) * (0.6 * (s - A.END) / (14430 - A.END) + 0.4 * A.ease(s, A.END, 14430))
		top, low = float(on_spine(np.array([min(s, 14400.0)]), np.zeros(1))[0, 2]), first[2] + (497.0 - first[2]) * k
		# above the widest place the spine's own section, below it a corner that opens from square
		z0 = low + (top - low) * 0.42 * k
		power = 3.0
		y, z = np.sin(turn), np.cos(turn)
		up = z >= 0
		lower = 9.0 - 6.2 * k
		out = np.sign(y) * np.abs(y) ** (2 / np.where(up, power, lower)) * (half - grow)
		rise = np.where(up, np.abs(z) ** (2 / power) * (top - grow - z0), -np.abs(z) ** (2 / lower) * (z0 - low - grow))
		return np.column_stack([np.full(64, s), out, z0 + rise])
	rows = [ring(s) for s in steps(A.END, 14400, 60)]
	lean = lambda p, by: p + np.column_stack([(822 - p[:, 2]) / 325 * 48 * by, 0 * p[:, 1], 0 * p[:, 2]])
	rows = [lean(p, A.ease(p[0, 0], 14250, 14400)) for p in rows]
	for d, g in ((14418, 2), (14430, 7), (14438, 14), (14442, 24)):
		rows.append(lean(ring(14400.0, g) + [d - 14400, 0, 0], 1.0))
	m.loft("airframe", "box", np.array(rows), "paint", closed=True)
	m.cap("airframe", "box.end", rows[-1], "paint", (14000, 0, 660))


# --- fin ------------------------------------------------------------------------------------
HINGE = (np.array([13131.0, 857.0]), np.array([14370.0, 2850.0]))   # the rudder's hinge line: (station, up) at its foot and its top
FOOT, TOP = 864.0, 2862.0     # the rudder's ends


def hinge_share(z):
	a, b = A.FIN_LEADING(z), A.FIN_TRAILING(z)
	s = HINGE[0][0] + (np.asarray(z, float) - HINGE[0][1]) * (HINGE[1][0] - HINGE[0][0]) / (HINGE[1][1] - HINGE[0][1])
	return (s - a) / (b - a)


def nosed(points, at, start, columns=7, back=1.0, count=14):
	# A control surface's ring: its skin from the rear edge to its start, round its nose about the hinge, and back
	k = np.linspace(back, start, count)
	top, low = points(at, k, 1), points(at, k[::-1], -1)
	middle, half = (top[-1] + low[0]) / 2, (top[-1] - low[0]) / 2
	forward = np.cross(half, np.cross(half, top[-2] - top[-1]))
	forward = forward / np.linalg.norm(forward) * np.linalg.norm(half) * 0.92
	a = np.linspace(0, np.pi, columns + 2)[1:-1]
	return np.vstack([top, middle + half * np.cos(a)[:, None] + forward * np.sin(a)[:, None], low])


def cove(points, at, first, last, columns=7, count=20, sharp=2.2):
	# A fixed surface's ring ending in a hollow the control's nose turns in
	k = first + (last - first) * np.linspace(0, 1, count) ** sharp     # closest at the nose, which is round
	top, low = points(at, k[::-1], 1), points(at, k[1:], -1)
	middle, half = (top[0] + low[-1]) / 2, (top[0] - low[-1]) / 2
	forward = np.cross(half, np.cross(half, top[0] - top[1]))
	forward = forward / np.linalg.norm(forward) * np.linalg.norm(half)
	a = np.linspace(np.pi, 0, columns + 2)[1:-1]
	return np.vstack([top, low, middle + half * np.cos(a)[:, None] - forward * np.sin(a)[:, None]])


def fin(m):
	z = np.unique(np.concatenate([steps(820, 1700, 55), steps(1700, 2720, 110), steps(2720, 2896, 16)]))     # close where the edge turns under the block
	last = lambda v: float(np.clip(hinge_share(v) - 26.0 / (A.FIN_TRAILING(v) - A.FIN_LEADING(v)), 0.05, 0.97))
	rows = np.array([cove(A.fin, np.array(v), 0.0, last(v), count=24) for v in z])
	m.loft("airframe", "fin", rows, lambda i, j: "gap" if j >= 47 else "paint", closed=True)
	joint = m.joint("rudder", (HINGE[0][0], 0, HINGE[0][1]), None, "rotate", (HINGE[0][0] - HINGE[1][0], 0, HINGE[0][1] - HINGE[1][1]), "rudder", WHOLE)
	rows = np.array([nosed(A.fin, np.array(v), float(hinge_share(v) - 6.0 / (A.FIN_TRAILING(v) - A.FIN_LEADING(v)))) for v in steps(FOOT, TOP, 90)])
	m.loft(joint, "rudder", rows, "paint", closed=True)
	m.cap(joint, "rudder.foot", rows[0], "paint", rows.mean((0, 1)))
	m.cap(joint, "rudder.top", rows[-1], "paint", rows.mean((0, 1)))
	block(m)


def block(m):
	# The housing across the fin's top: its nose and edges rounded, tapered at its rear (ex-IN028a, ex-FR130, ex-INamb1)
	line = A.curved(A.SHAPE["fin"]["block"]["line"])
	turn = np.linspace(0, 2 * np.pi, 36, endpoint=False)
	blunt = lambda v: np.sign(v) * np.abs(v) ** 0.42
	first, last, cap = 13318.0, 15262.0, A.SHAPE["fin"]["block"]["cap"]     # its black front ends at the cap's seam
	rows = []
	for s in np.unique(np.concatenate([first + 70 * (1 - np.cos(np.linspace(0, np.pi / 2, 9))), steps(first + 70, cap, 60), steps(cap, 15000, 160), steps(15000, last, 90)])):
		low, high, _ = line(s)
		k = np.sqrt(max(1 - max((first + 70 - s) / 70, 0) ** 2, 0)) * 0.34 + 0.66
		wide = 78.0
		m_, h = (low + high) / 2, (high - low) / 2
		lean = 16 * min(max((cap - s) / (cap - first), 0), 1)     # its front face leans forward at the top
		rows.append(np.column_stack([s - lean * blunt(np.cos(turn)), wide * k * blunt(np.sin(turn)), m_ + h * (0.55 + 0.45 * k) * blunt(np.cos(turn))]))
	rows = np.array(rows)
	m.loft("airframe", "block", rows, lambda i, j: "aerial" if rows[min(i + 1, len(rows) - 1), :, 0].mean() <= cap + 0.1 else "paint", closed=True)
	m.cap("airframe", "block.fore", rows[0], "aerial", (14000, 0, 3000))
	m.cap("airframe", "block.aft", rows[-1], "paint", (14000, 0, 3000))
	# the fairing above it: a round-topped blade
	t = np.array(A.SHAPE["fin"]["top"], float)
	middle = np.array([14650.0, 3300.0])
	rim = np.array([middle + (q - middle) * k for k in (1.0,) for q in t])
	inner = middle + (rim - middle) * 0.90
	for side, word in SIDES:
		rows = np.array([np.column_stack([rim[:, 0], np.full(len(t), side * 3.0), rim[:, 1]]), np.column_stack([inner[:, 0], np.full(len(t), side * 14.0), inner[:, 1]])])
		m.loft("airframe", f"top.edge.{word}", rows, "paint", closed=True, inside=(14650, -side * 200, 3300))
		m.cap("airframe", f"top.{word}", rows[1], "paint", (14650, -side * 200, 3300))
	m.loft("airframe", "top.rim", np.array([np.column_stack([rim[:, 0], np.full(len(t), v), rim[:, 1]]) for v in (-3.0, 3.0)]), "paint", closed=True, smooth=False, inside=(14650, 0, 3300))


# --- wings ------------------------------------------------------------------------------------
ROOT, SLATS, TIP = 1200.0, (2106.0, 3349.0, 4874.0), 4890.0     # the wing's inner end inside the body, the slats' ends, its tip
ELEVONS = (1268.0, 2722.0, 4868.0)     # the elevons' ends
BREAK = ELEVONS[1]     # where a wing shot through parts, the outer half a node of its own with all that rides on it (the server's strips 4 to 7 of 8)
HINGE_LINE = A.curved([[1200, 11792], [1263, 11795], [2717, 11808], [4890, 11826]])
SLAT_REAR = A.curved([[2106, 420], [3200, 330], [4000, 236], [4874, 152]])     # the slat's upper rear edge behind its nose, along the stream
SLAT_LOW = 115.0
SLAT_ARM = 360.0     # how far below the edge the slats turn about, which carries them out as they droop: guessed


def share_(y, s):
	return (s - A.LEADING(y)[..., 0]) / (A.TRAILING(y)[..., 0] - A.LEADING(y)[..., 0])


def wings(m):
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		home, far = m.joint(f"wing_{word}", (0, 0, 0), None, "morph"), m.joint(f"wing_outer_{word}", (0, 0, 0), None, "morph")
		for name, at in (("slat_inner", (8400, 2720, 0)), ("slat_middle", (8400, 2720, 0)), ("slat_outer", (10000, 4110, -110)), ("elevon_inner", (11800, 1990, -20)), ("elevon_outer", (11815, 3790, -60)), ("rail", (11300, 5040, -160))):
			m.joint(f"flex_{name}_{word}", np.array(at, float) * mirror, None if name.endswith("inner") else far, "bend")
		last = lambda y: float(share_(np.array(y), HINGE_LINE(y))) - 0.004
		def level(y, aft):     # half way between the skins, a distance behind the leading edge
			lead, tail = A.LEADING(np.array(y)), A.TRAILING(np.array(y))
			return (A.wing(np.array(y), np.array(aft / (tail[0] - lead[0])), 1) + A.wing(np.array(y), np.array(aft / (tail[0] - lead[0])), -1)) / 2
		def fixed(y):   # a section with its own leading edge, ending in the elevon's cove
			ring = cove(A.wing, np.array(y), 0.0, last(y), count=30)
			s, upper = ring[:, 0], ring[:, 2] > (A.wing_at(ring[:, 0], ring[:, 1], 1) + A.wing_at(ring[:, 0], ring[:, 1], -1)) / 2
			under = 8.0 * A.ease(A.RIB(s) - ring[:, 1], 0, 70) * A.ease(s, 7300, 7450) * (1 - A.ease(s, 8400, 9500))     # inboard of the body's edge it sinks under the body's skin, which dips up to 6 mm below it there
			ring[:, 2] -= np.where(upper, under, 0)
			return ring
		def cut(y):     # one behind the slat: the skin starts at the slat's edges and a rounded nose joins them
			lead, tail = A.LEADING(np.array(y)), A.TRAILING(np.array(y))
			chord = tail[0] - lead[0]
			a, b = float(SLAT_REAR(y)) / chord, SLAT_LOW / chord
			grid = np.linspace(0, 1, 24)
			top = A.wing(np.array(y), (a + (last(y) - a) * grid)[::-1], 1)
			low = A.wing(np.array(y), b + (last(y) - b) * grid, -1)
			front = level(y, 86.0)     # its nose inside the slat, 3 mm clear of it all round
			k = np.linspace(0, 1, 13)[1:-1, None]
			c1, c2 = front, front + [0, 0, (low[0][2] - front[2]) * 0.3]
			front = (1 - k) ** 3 * (top[-1] - [0, 0, 3.0]) + 3 * (1 - k) ** 2 * k * c1 + 3 * (1 - k) * k * k * c2 + k ** 3 * low[0]
			middle, half = (top[0] + low[-1]) / 2, (top[0] - low[-1]) / 2
			t = np.linspace(np.pi, 0, 9)[1:-1]
			hollow = middle + half * np.cos(t)[:, None] + np.array([-np.linalg.norm(half), 0, 0]) * np.sin(t)[:, None]
			return np.vstack([top, front, low, hollow])
		inner = np.array([fixed(y) for y in np.unique(np.concatenate([steps(ROOT, 1700, 55), [float(A.RIB(8000.0))], steps(1700, SLATS[0], 90)]))])
		m.loft(home, f"wing.inner.{word}", inner * mirror, lambda i, j: "paint" if j < 58 else "gap", closed=True)
		for node, name, y0, y1 in ((home, "outer", SLATS[0], BREAK), (far, "far", BREAK, SLATS[2])):
			outer = np.array([cut(y) for y in np.unique(np.concatenate([steps(y0, y1, 105), [v for v in SLATS if y0 < v < y1]]))])
			m.loft(node, f"wing.{name}.{word}", outer * mirror, lambda i, j: "paint" if j < 23 or 35 <= j < 58 else "groove" if j < 58 else "gap", closed=True)
			torn = outer[-1] if node == home else outer[0]     # the rib that closes either side of the break
			m.cap(node, f"wing.break.{name}.{word}", torn * mirror, "gap", outer.mean((0, 1)) * mirror)
		tip = np.array([fixed(y) for y in (SLATS[2], TIP)])
		m.loft(far, f"wing.tip.{word}", tip * mirror, lambda i, j: "paint" if j < 58 else "gap", closed=True)
		m.cap(home, f"wing.step.inner.{word}", inner[-1] * mirror, "gap", inner[0].mean(0) * mirror)
		m.cap(far, f"wing.step.outer.{word}", tip[0] * mirror, "gap", tip[-1].mean(0) * mirror)
		m.cap(far, f"wing.end.{word}", tip[-1] * mirror, "paint", inner[0].mean(0) * mirror)
		for name, y0, y1, whole in (("inner", SLATS[0] + 3, BREAK, (SLATS[0] + 3, SLATS[1] - 3)), ("middle", BREAK, SLATS[1] - 3, (SLATS[0] + 3, SLATS[1] - 3)), ("outer", SLATS[1] + 3, SLATS[2] - 3, None)):     # the inner slat in the two pieces the break leaves, moving as one
			def slat(y):
				lead, tail = A.LEADING(np.array(y)), A.TRAILING(np.array(y))
				chord = tail[0] - lead[0]
				a, b = (float(SLAT_REAR(y)) - 5) / chord, (SLAT_LOW - 4) / chord
				t = np.linspace(0, 1, 16) ** 1.7
				top, low = A.wing(np.array(y), (a * t)[::-1], 1), A.wing(np.array(y), (b * t)[1:], -1)
				k = np.linspace(0, 1, 11)[1:-1, None]
				fore = level(y, 70.0)
				c1, c2 = fore + [0, 0, (low[-1][2] - fore[2]) * 0.5], fore + [0, 0, (top[0][2] - fore[2]) * 0.1]
				return np.vstack([top, low, (1 - k) ** 3 * low[-1] + 3 * (1 - k) ** 2 * k * c1 + 3 * (1 - k) * k * k * c2 + k ** 3 * top[0]])
			rows = np.array([slat(y) for y in steps(y0, y1, 105)]) * mirror
			first, last_ = whole or (y0, y1)
			edge = (A.wing(np.array(last_), np.array(0.0), 1) - A.wing(np.array(first), np.array(0.0), 1)) * mirror
			middle = A.wing(np.array((first + last_) / 2), np.array(0.0), 1) * mirror + [280, 0, -SLAT_ARM]
			joint = m.joint(f"slat_{name}_{word}", middle, f"flex_slat_{name}_{word}", "rotate", -side * edge, "slat", WHOLE)
			m.loft(joint, f"slat.{name}.{word}", rows, lambda i, j: "paint" if j < 30 else "groove", closed=True)
			m.cap(joint, f"slat.{name}.{word}.a", rows[0], "groove", rows[1].mean(0))
			m.cap(joint, f"slat.{name}.{word}.b", rows[-1], "groove", rows[-2].mean(0))
		for name, y0, y1 in (("inner", ELEVONS[0], ELEVONS[1] - 4), ("outer", ELEVONS[1] + 4, ELEVONS[2])):
			rows = np.array([nosed(A.wing, np.array(y), float(share_(np.array(y), HINGE_LINE(y))) + 0.0012, count=12) for y in steps(y0, y1, 110)]) * mirror
			pin = lambda y: sum(A.wing(np.array(y), np.array(share_(np.array(y), HINGE_LINE(y))), k) for k in (1, -1)) / 2 * mirror
			joint = m.joint(f"elevon_{name}_{word}", pin(y0), f"flex_elevon_{name}_{word}", "rotate", side * (pin(y1) - pin(y0)), f"{'trailing' if name == 'inner' else 'aileron'}.{word}", WHOLE)
			m.loft(joint, f"elevon.{name}.{word}", rows, "paint", closed=True)
			m.cap(joint, f"elevon.{name}.{word}.a", rows[0], "paint", rows[1].mean(0))
			m.cap(joint, f"elevon.{name}.{word}.b", rows[-1], "paint", rows[-2].mean(0))


def canards(m):
	at = np.array([A.SHAPE["canard"]["pivot"][0], 1215.0, A.SHAPE["canard"]["pivot"][1]])
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		joint = m.joint(f"canard_{word}", at * mirror, None, "rotate", (0, 1, 0), f"canard.{word}", WHOLE)
		rows = A.surface(np.unique(np.concatenate([steps(1215, 2174, 90), [2230, 2265, 2280]])), 24, A.canard)
		tip = rows[-1].copy()
		tip[:, 1] = 2286
		tip[:, 2] = tip[:, 2].mean() + (tip[:, 2] - tip[:, 2].mean()) * 0.35
		rows = np.concatenate([rows, [tip]]) * mirror
		m.loft(joint, f"canard.{word}", rows, "paint", closed=True)
		m.cap(joint, f"canard.{word}.root", rows[0], "paint", rows[-1].mean(0))
		m.cap(joint, f"canard.{word}.end", rows[-1], "paint", rows[0].mean(0))
		# The round boss its root carries on the pivot, painted as the rest, that fills the way to the body (ex-IN8468424, ex-FR4GX); its size is read off the first
		m.tube(joint, f"canard.{word}.boss", [(at + [0, y, 0]) * mirror for y in (-200, 4, 34, 62, 84, 98)], [60, 60, 57, 48, 34, 14], "paint", columns=28)


# --- engines' nozzles ---------------------------------------------------------------------------
PETALS = 10      # ex-FRstern: ten clevises round each throat, one at the top
RING = 13642.0     # where the outer flaps hinge
THROAT = 13560.0     # where the inner petals do


def nozzles(m):
	at = A.curved(A.SHAPE["nozzle"]["axis"])
	size = A.curved(A.SHAPE["nozzle"]["radius"])
	for side, word in SIDES:
		axis = lambda s: np.array([s, side * at(s)[..., 0], at(s)[..., 1]], float)
		round_ = lambda profile, columns=80: A.round_axis(side, profile, columns)
		m.loft("airframe", f"collar.{word}", round_([(RING + 20, 424), (13541, 424), (13540, 436), (13552, 446), (13560, 451), (13600, 455), (RING - 6, 455), (RING - 4, 446), (RING - 4, 428), (RING + 20, 428), (RING + 20, 424)]), "nozzle", closed=True)
		m.loft("airframe", f"liner.{word}", round_([(13640, 404), (13620, 398), (13560, 396), (13200, 396), (12800, 390), (12500, 376), (12380, 350)]), "liner", closed=True, inward=True)
		burner(m, word, round_, axis)
		for i in range(PETALS):     # clips over the collar's front edge, one to each seam between the petals (ex-IN8468424)
			t = 2 * np.pi * (i + 0.5) / PETALS
			out = np.array([0, np.sin(t), np.cos(t)])
			m.box("airframe", f"collar.clip.{word}", axis(13581.0) + out * 457, (40, 27, 11), "steel", axes=[np.array([1.0, 0, 0]), np.array([0, np.cos(t), -np.sin(t)]), out], bevel=3, copy=i)
		for i in range(PETALS):
			a = 2 * np.pi * i / PETALS
			u, v = np.array([0, np.sin(a), np.cos(a)]), np.array([0, np.cos(a), -np.sin(a)])
			outer = m.joint(f"nozzle_{word}_petal_{i + 1}", axis(RING) + u * 446, None, "rotate", v, "nozzle", [[0, 0], [1, 0.075]], built=0.2)
			throat = m.joint(f"nozzle_{word}_throat_{i + 1}", axis(THROAT) + u * 394, None, "rotate", v, "nozzle", [[0, 0], [1, 0.20]], built=0.2)
			petal(m, outer, throat, word, i, axis, size, u, v)


def petal(m, outer, throat, word, number, axis, size, u, v):
	# One of ten: the outer flap with the strip that seals the seam beside it, the throat's petal inside it, and the links on the petal's back (ex-FRstern)
	half = np.pi / PETALS
	place = lambda s, r, turn: axis(s) + r * (u * np.cos(turn) + v * np.sin(turn))
	s = np.concatenate([[RING], steps(13690, 14125, 62), [14140.0]])
	def shell(name, first, last, lift, thick, count):
		out = np.array([[place(x, float(size(x)) - lift, w) for w in np.linspace(first, last, count)] for x in s])
		back = np.array([[place(x, float(size(x)) - lift - thick, w) for w in np.linspace(first, last, count)] for x in s])
		ring = np.concatenate([out, back[:, ::-1]], 1)
		m.loft(outer, f"{name}.{word}", ring, "nozzle", closed=True, copy=number)
		for k, end in ((0, "foot"), (-1, "end")):
			m.cap(outer, f"{name}.{word}.{end}", ring[k], "nozzle", ring[-1 - k].mean(0), copy=number)
	shell("flap", -half + 0.003, half - 0.003, 0.0, 7.0, 9)
	shell("flap.seal", half - 0.16, half + 0.10, 8.5, 5.0, 4)
	for x in (13720.0, 13760.0):   # a rib across the flap's inside at its foot, where it bends
		m.loft(outer, f"flap.rib.{word}.{x:.0f}", np.array([[place(x + d, float(size(x)) - r, w) for d, r in ((-6, 7), (-6, 22), (6, 22), (6, 7))] for w in np.linspace(-half * 0.8, half * 0.8, 7)]), "nozzle", inside=place(x, 440, 0), copy=number, smooth=False)
	# the throat: flat plates narrowing to the opening, the seal behind each seam
	line = [(THROAT - 40, 392), (THROAT, 390), (13660, 372), (13800, 332), (13930, 288), (13985, 271)]
	def plate(name, share, turn, lift, thick, finish):
		w = half * share
		face = np.array([[place(x, (r + lift) * np.cos(half * share) / np.cos(a), a + turn) for a in (-w, 0.0, w)] for x, r in line])
		back = np.array([[place(x, (r + lift + thick) * np.cos(half * share) / np.cos(a), a + turn) for a in (-w, 0.0, w)] for x, r in line])
		ring = np.concatenate([face, back[:, ::-1]], 1)
		m.loft(throat, f"{name}.{word}", ring, finish, closed=True, copy=number, smooth=False)
		m.cap(throat, f"{name}.{word}.end", ring[-1], "petal", ring[0].mean(0), copy=number)
	plate("throat", 0.70, 0.0, 6.0, 9.0, "petal")
	plate("throat.seal", 0.42, half, 0.0, 6.0, "petal")
	# on each petal's back: a clevis near its end, struts from it to the fat cross tube, the tube's brackets; on each seal a bent spring clip
	bar = [place(13860, 368, w * half) for w in (-0.62, -0.5, -0.48, 0.48, 0.5, 0.62)]
	m.tube(throat, f"link.bar.{word}", bar, [17, 17, 12.5, 12.5, 17, 17], "linkage", columns=10, copy=number)
	for k in (-1, 1):
		m.tube(throat, f"link.strut.{word}.{k}", [place(13960, 300, k * 0.035), place(13870, 362, k * 0.30 * half + k * 0.02)], 6, "linkage", columns=6, copy=number)
		m.tube(throat, f"link.post.{word}.{k}", [place(13840, 330, k * 0.56 * half), place(13858, 362, k * 0.56 * half)], [11, 7], "linkage", columns=8, copy=number)
		m.box(throat, f"link.lug.{word}.{k}", place(13966, 300, k * 0.034), (12, 4.5, 14), "petal", axes=[(1, 0, 0), v, u], bevel=2, copy=number)
	m.box(throat, f"link.foot.{word}", place(13968, 288, 0), (10, 23, 5), "petal", axes=[(1, 0, 0), v, u], bevel=2, copy=number)
	clip = [place(13978, 284 + r, half + w) for r, w in ((0, -0.105), (14, -0.10), (16, -0.045), (6, -0.02), (6, 0.02), (16, 0.045), (14, 0.10), (0, 0.105))]
	m.tube(throat, f"link.clip.{word}", clip, 4, "petal", columns=5, copy=number)


def burner(m, word, round_, axis):
	# Far ahead of the throat: the flame holder's ring and its nine double arms from the hub (ex-FRstern), glowing in reheat (ex-FR4IRa)
	place = lambda s, r, a: axis(s) + [0, r * np.sin(a), r * np.cos(a)]
	back = round_([(12380, 350), (12380, 2)], 40)
	m.loft("airframe", f"burner.back.{word}", back, "dark", facing=(1, 0, 0), closed=True, smooth=False)
	m.loft("airframe", f"burner.ring.{word}", round_([(12560, 292), (12590, 296), (12600, 286), (12590, 276), (12560, 280)], 60), "holder", closed=True)
	turn = np.linspace(0, np.pi / 2, 7)
	m.loft("airframe", f"burner.hub.{word}", round_([(12400, 74), (12600, 66)] + [(12600 + 60 * np.sin(q), max(66 * np.cos(q), 0.5)) for q in turn[1:]], 24), "holder", closed=True)
	for i in range(9):
		a = 2 * np.pi * i / 9
		u, v = np.array([0, np.sin(a), np.cos(a)]), np.array([0, np.cos(a), -np.sin(a)])
		rows = [[axis(12580.0) + u * r + v * w * x + [d, 0, 0] for x, d in ((-1, 0), (0, -26), (1, 0))] for r, w in ((60, 12), (290, 15), (356, 15))]
		m.loft("airframe", f"burner.arm.{word}", np.array(rows), "holder", facing=(1, 0, 0), copy=i, smooth=False)


def stern(m):
	# Round the nozzles at the skin's end a dark frame, and between them the bare metal wall that closes the body (ex-IN028b, ex-FRstern)
	last = A.sections(np.array([A.END]))[0]
	skin = np.vstack([A.aft(np.array([A.END]))[0][0], A.aft(np.array([A.END]))[1][0]])[:, 1:]
	at = A.curved(A.SHAPE["nozzle"]["axis"])(13560.0)
	shape = np.vstack([skin * 0.996, [[0, skin[-1, 1]], [0, skin[0, 1]]]])
	wall = []
	for a in np.linspace(0, 2 * np.pi, 97):
		way = np.array([np.sin(a), np.cos(a)])
		p, q = shape, np.roll(shape, -1, 0)
		e = q - p
		cross = way[0] * e[:, 1] - way[1] * e[:, 0]
		with np.errstate(divide="ignore", invalid="ignore"):
			t = ((p - at)[:, 0] * e[:, 1] - (p - at)[:, 1] * e[:, 0]) / cross
			u = ((p - at)[:, 0] * way[1] - (p - at)[:, 1] * way[0]) / cross
		t = t[(t > 0) & (u >= -1e-6) & (u <= 1 + 1e-6)]
		reach = max(t.min(), 440.0) if len(t) else 440.0
		wall.append([[13568, *(at + way * 438)], [13568, *(at + way * reach)]])
	m.pair("airframe", "bulkhead", np.array(wall), "dark", facing=(1, 0, 0), smooth=False)
	halves = A.aft(np.array([A.END]))     # the skin's own thickness as seen from behind: its inside, back to that frame
	rim = np.vstack([halves[0][0], halves[1][0][1:]])     # from the skin's very edge, or a slit shows between them
	m.pair("airframe", "bulkhead.rim", np.array([rim, rim * [0, 0.994, 0.994] + [13566.0, 0, 0]]), "dark", inside=(13590, 300, 60), inward=True)
	# the wall between: as wide as the nozzles leave it, its foot a round-cornered block with a narrower tail (layout.tile)
	(fore, step, broad, low, corner), (tip, narrow, foot) = A.FACTS["layout"]["tile"]["block"], A.FACTS["layout"]["tile"]["tail"]
	axis, radius = A.curved(A.SHAPE["nozzle"]["axis"]), A.curved(A.SHAPE["nozzle"]["radius"])
	rows = []
	for z in np.linspace(424, foot, 24):
		def gap(s):
			c, r = axis(s), float(radius(s)) + 16
			d = r * r - (z - c[1]) ** 2
			return min(c[0] - np.sqrt(d) if d > 0 else 1e9, broad if s < step else narrow)
		end = np.interp(z, [foot, 330, 424], [tip, 14070, 14108])
		rows.append([[s, max(gap(s), 6.0), z] for s in (13560, 13650, 13740, 13830, step - 4, step + 4, 14000, end)] + [[end + 1, 0, z]])
	level = lambda row: [[s, 0.0, z] for s, _, z in row]     # its floor and its top
	rows = [level(rows[0])] + rows + [level(rows[-1])]
	m.pair("airframe", "web", np.array(rows), lambda i, j: "metal" if j > 0 else "dark", inside=(13800, 0, 90))
	turn = np.linspace(0, np.pi / 2, 6)
	half = [(fore + corner * (1 - np.cos(t)), broad - corner * (1 - np.sin(t))) for t in turn] + [(step - corner * (1 - np.sin(t)), broad - corner * (1 - np.cos(t))) for t in turn]
	plan = np.array([(s, side * y) for side, line in ((1, half), (-1, half[::-1])) for s, y in line])
	middle = plan.mean(0)
	ring = lambda z, inset: np.column_stack([middle + (plan - middle) * (1 - inset / broad), np.full(len(plan), z)])
	rows = np.array([ring(foot + 30, 0), ring(low + 5, 0), ring(low + 1.5, 1.5), ring(low, 5)])
	m.loft("airframe", "web.block", rows, "metal", closed=True)
	m.cap("airframe", "web.block.foot", rows[-1], "metal", (*middle, foot))


def rails(m):
	# The wingtips' rails: seen from above a leaf, its outer edge straight, its inner one swelling ahead of the wing and
	# behind it; in section a flat-topped D, upright and full height where the missile's slot is, its outer side a little
	# low (layout.rail). A dark cone ahead, a grey tail behind
	import stations
	shape = A.FACTS["layout"]["rail"]
	a, b = stations.RAIL
	long = np.linalg.norm(b - a)
	along = (b - a) / long
	inner, outer, tall = (A.curved(shape[k]) for k in ("inner", "outer", "tall"))
	low = np.radians(shape["roll"])
	out, up = np.array([0, np.cos(low), -np.sin(low)]), np.array([0, np.sin(low), np.cos(low)])
	fore, aft = 285.0, 2700.0     # where the dark cone ends and the tail begins
	for side, word in SIDES:
		mirror = np.array([1, side, 1])
		node = m.joint(f"rail_{word}", a * mirror, f"flex_rail_{word}")
		place = lambda d, x, z: (a + along * d + out * x + up * z) * mirror

		def skin(d):     # from the outer face's top round the inner edge to its foot
			o, w, h = float(outer(d)), float(inner(d)), float(tall(d))
			t = np.concatenate([np.linspace(0, 0.45, 5)[:-1], 0.45 + 0.55 * np.sin(np.linspace(0, np.pi / 2, 14))])
			q = np.clip((t - 0.45) / 0.55, 0, 1)
			z = h * np.sqrt(np.clip(1 - q**2.3, 0, 1))
			x = o - (o + w) * t
			return np.array([place(d, *p) for p in np.vstack([np.column_stack([x, z]), np.column_stack([x, -z])[::-1][1:]])])

		def face(d, deep):     # the outer side, with the slot
			o, h = float(outer(d)), float(tall(d))
			return np.array([place(d, o - k * deep, z * h / 58) for z, k in ((58, 0), (22, 0), (20, 1), (-20, 1), (-22, 0), (-58, 0))])
		nose = np.array([2, 8, 16, 27, 42, 61, 84, 109, 135, 165, 200, 240, fore])
		tail = np.concatenate([np.linspace(aft, 2900, 9), [2925, 2945, 2960, 2970, long - 2]])
		body_ = np.concatenate([[fore, 300, 310], np.linspace(350, 2460, 34), [2500, 2510, aft]])
		for name, at, finish in (("rail.nose", nose, "aerial"), ("rail", body_, "paint"), ("rail.tail", tail, "paint")):
			middle = (a + along * at.mean() - out * 20) * mirror
			m.loft(node, f"{name}.{word}", np.array([skin(d) for d in at]), finish, inside=middle)
			sides = np.array([face(d, 16.0 if 305 < d < 2505 else 0.0) for d in at])
			m.loft(node, f"{name}.face.{word}", sides, (lambda i, j: "rail" if 1 <= j <= 3 else "paint") if name == "rail" else finish, inside=middle, smooth=False)
		for d, name, finish, other in ((2.0, "rail.nose", "aerial", 200), (long - 2, "rail.tail", "paint", 2700)):
			ring = np.vstack([skin(d)[:-1], face(d, 0.0)[::-1][:-1]])
			m.cap(node, f"{name}.{word}.tip", ring, finish, a * mirror + along * mirror * other)
		# what joins it to the wing's end, running into it
		rows = []
		for t in np.linspace(0, 1, 9):
			s = 10920 + (12420 - 10920) * t
			top, foot = (float(A.wing_at(s, TIP, k)) for k in (1, -1))
			z = (a + along * ((s - a[0]) / along[0]))[2]
			rows.append([[s, TIP - 6, foot], [s, TIP - 6, top], [s, 5000, max(z + 30, min(top, z + 44))], [s, 5000, max(min(z - 30, foot), z - 44)]])
		m.loft(node, f"rail.root.{word}", np.array(rows) * mirror, "paint", closed=True, smooth=False)
		for k, end in ((0, rows[-1]), (-1, rows[0])):
			m.cap(node, f"rail.root.{word}.{k}", np.array(rows[k]) * mirror, "paint", np.mean(end, 0) * mirror)


def assemble(gear=True):
	m = Model()
	for make in (body, intakes, canopy, tailbox, fin, wings, canards, nozzles, stern, rails):
		make(m)
	import fittings
	if gear:
		import gear as legs
		legs.fit(m)
	fittings.fit(m)
	import carriage
	import crew
	crew.aboard(m)
	carriage.fit(m)
	mesh.stitch(m.part("airframe"), ("paint", "radome", "groove", "strip", "aerial", "gap"), ("slat", "camera"))
	crew.apart(m)
	import paint
	unknown = {(name, i, f) for name, part in m.parts.items() for i, f in zip(part.islands, part.finishes) if f not in paint.COLOURS}
	if unknown:
		raise ValueError(f"no such finish: {sorted(unknown)[:6]}")
	for name, part in m.parts.items():
		lost = ~np.isfinite(np.array(part.vertices, float)).all(1)
		if lost.any():     # a fitting laid where its line misses the skin
			raise ValueError(f"{name}: no place for {sorted({part.islands[i] for i, f in enumerate(part.faces) if lost[f].any()})}")
	return m
