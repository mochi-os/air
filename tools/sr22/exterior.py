# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SR22's exterior as faces, node by node, from airframe.py's shapes: which part each face belongs to, its finish and
# the joint it rides. Inches, [FS, WL, BL]; faces wind outward in the engine's frame. numpy only.
import functools, json
from pathlib import Path

import numpy as np

import airframe as A

FACTS = A.FACTS
MIRROR = np.array([1.0, 1.0, -1.0])


def cut(points, faces, field):
	"""Triangles cut where a field over their points passes 0: those above it and those below, on points of their own."""
	p, f, v = np.asarray(points, float), np.asarray(faces, int), np.where(np.abs(field) < 1e-7, 1e-7, field)
	above = v[f] > 0
	kept = [f[above.all(1)], f[~above.any(1)]]
	new, made, sides = [], {}, [[], []]

	def across(i, j):
		key = (min(i, j), max(i, j))
		if key not in made:
			a, b = key
			made[key] = len(p) + len(new)
			new.append(p[a] + (p[b] - p[a]) * v[a] / (v[a] - v[b]))
		return made[key]

	for tri, up in zip(f[above.any(1) & ~above.all(1)], above[above.any(1) & ~above.all(1)], strict=True):
		lone = int(np.nonzero(up == (up.sum() == 1))[0][0])
		a, b, c = tri[lone], tri[(lone + 1) % 3], tri[(lone + 2) % 3]
		ab, ca = across(a, b), across(c, a)
		one, two = (0, 1) if up[lone] else (1, 0)
		sides[one].append((a, ab, ca))
		sides[two] += [(ab, b, c), (ab, c, ca)]
	q = np.vstack([p, new]) if new else p
	out = []
	for side, whole in zip(sides, kept, strict=True):
		g = np.concatenate([whole, np.array(side, int).reshape(-1, 3)])
		used, inverse = np.unique(g, return_inverse=True)
		out.append((q[used], inverse.reshape(-1, 3)))
	return out


def within(x, y, outline):
	"""How far inside a closed outline each point lies, below 0 outside it."""
	p = np.stack([np.ravel(x), np.ravel(y)], -1)
	a = np.asarray(outline, float)
	b = np.roll(a, -1, 0)
	d = b - a
	whole, low, high = p, a.min(0) - 2, a.max(0) + 2
	close = ((p > low) & (p < high)).all(1)   # a cut only asks the sign further off
	p = p[close]
	near, hit = np.full(len(p), np.inf), np.zeros(len(p), bool)
	for i in range(len(a)):
		v = p - a[i]
		t = np.clip((v @ d[i]) / max(d[i] @ d[i], 1e-12), 0, 1)
		near = np.minimum(near, np.hypot(*(v - t[:, None] * d[i]).T))
		crosses = (a[i, 1] > p[:, 1]) != (b[i, 1] > p[:, 1])
		with np.errstate(divide="ignore", invalid="ignore"):
			hit ^= crosses & (p[:, 0] < a[i, 0] + (p[:, 1] - a[i, 1]) * d[i, 0] / d[i, 1])
	out = np.full(len(whole), -1.0)
	out[close] = np.where(hit, near, -near)
	return out


class Part:
	"""Faces gathered for one node: points, triangles, each one's finish and the patch it came from."""

	def __init__(self):
		self.patches = {}   # name: (points, triangles, finish)

	def add(self, points, faces, finish, patch):
		points, faces = np.asarray(points, float).reshape(-1, 3), np.asarray(faces, int).reshape(-1, 3)
		if patch in self.patches:
			raise ValueError(f"{patch} twice")
		self.patches[patch] = points, faces, finish


class Model:
	def __init__(self):
		self.parts, self.joints = {}, {}
		self.lights = {}   # each lamp the game lights: (place, colour, kind)

	def node(self, name):
		return self.parts.setdefault(name, Part())

	def grid(self, node, patch, grid, finish, closed=False, inside=None, both=False, caps=(False, False), out=None, inward=False):
		"""Faces through rows of points. Outward is away from `inside` (a point, or one a row), or by the volume a closed
		tube holds, or the way `out` points. both: with its port twin, in the node named for the other side."""
		g = np.asarray(grid, float)
		n, m = g.shape[:2]
		i, j = np.meshgrid(np.arange(n - 1), np.arange(m if closed else m - 1), indexing="ij")
		k = (j + 1) % m
		a, b, c, d = i * m + j, (i + 1) * m + j, (i + 1) * m + k, i * m + k
		p = g.reshape(-1, 3)
		# split each square along its shorter diagonal
		short = (np.linalg.norm(p[a] - p[c], axis=-1) <= np.linalg.norm(p[b] - p[d], axis=-1))[..., None]
		one = np.where(short, np.stack([a, b, c], -1), np.stack([a, b, d], -1)).reshape(-1, 3)
		two = np.where(short, np.stack([a, c, d], -1), np.stack([b, c, d], -1)).reshape(-1, 3)
		f = np.concatenate([one, two])
		if closed:   # a ring drawn in to next to nothing is a middle, never a hole
			wide = np.ptp(g, axis=1).max(1)
			caps = tuple(c or w < 0.12 * wide.max() for c, w in zip(caps, (wide[0], wide[-1])))
		if caps[0] or caps[1]:
			p = np.vstack([p, g[0].mean(0), g[-1].mean(0)])
			q = np.arange(m)
			if caps[0]:
				f = np.vstack([f, np.stack([q, (q + 1) % m, np.full(m, n * m)], -1)])
			if caps[1]:
				q = q + (n - 1) * m
				f = np.vstack([f, np.stack([(q - (n - 1) * m + 1) % m + (n - 1) * m, q, np.full(m, n * m + 1)], -1)])
		t = p[f]
		normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		keep = np.linalg.norm(normal, axis=1) > 1e-7
		f, t, normal = f[keep], t[keep], normal[keep]
		# [FS, WL, BL] is a left-handed frame against the engine's: aft for forward. So a face whose normal, taken here,
		# points out winds inward there, and is turned about
		if out is not None:
			sense = (normal @ np.asarray(out, float)).sum()
		elif inside is not None:
			sense = (normal * (t.mean(1) - np.asarray(inside, float))).sum()
		else:
			q = t - g.reshape(-1, 3).mean(0)   # from its own middle: an open end counts for its distance from where the volume is taken
			sense = np.einsum("ij,ij", q[:, 0], np.cross(q[:, 1], q[:, 2]))
		if (sense > 0) != inward:
			f = f[:, ::-1]
		self.node(node).add(p, f, finish, patch)
		if both:
			self.node(node.replace("right", "left")).add(p * MIRROR, f[:, ::-1], finish, patch.replace("right", "left"))

	def slab(self, node, patch, plan, near, far, finish, both=True):
		"""A plate of any outline: its plan, [across, up], and where its points lie on its two faces."""
		plan, p, n = np.asarray(plan, float), np.vstack([near, far]), len(plan)
		face, i = np.array(filled(plan)), np.arange(n)
		k = (i + 1) % n
		f = np.concatenate([face, face[:, ::-1] + n, np.stack([i, i + n, k + n], 1), np.stack([i, k + n, k], 1)])
		t = p[f]
		if np.einsum("ij,ij", t[:, 0], np.cross(t[:, 1], t[:, 2])) > 0:   # the station axis runs aft: as grid() has it
			f = f[:, ::-1]
		self.node(node).add(p, f, finish, patch)
		if both:
			self.node(node.replace("right", "left")).add(p * MIRROR, f[:, ::-1], finish, patch.replace("right", "left"))

	def sheet(self, node, patch, grid, finish, **how):
		"""Sections open at their trailing edge, and the edge that closes them."""
		self.grid(node, patch, grid, finish, **how)
		self.grid(node, patch + ".edge", np.array([grid[:, 0], grid[:, -1]]), finish, out=[1, 0, 0], both=how.get("both", False))

	def take(self, node, patch, field, to=None, finish=None, name=None):
		"""Cut a patch where field(points) passes 0: the part above it goes, or moves to another node or finish."""
		p, f, own = self.parts[node].patches.pop(patch)
		inside, outside = cut(p, f, np.asarray(field(p), float))
		self.node(node).add(*outside, own, patch)
		if to is not None:
			self.node(to).add(*inside, finish or own, name or patch)

	def twin(self, node, patch, finish=None, where=None):
		"""The other face of a thin sheet, where both its sides are seen, or of as much of it as lies where a field is above 0."""
		p, f, own = self.parts[node].patches[patch]
		if where:
			(p, f), _ = cut(p, f, where(p))
		self.node(node).add(p, f[:, ::-1], finish or own, f"{patch}.back")

	def hem(self, node, patch, inner, along, finish):
		"""The thickness of a skin at an edge: faces from a patch's open edges, where along(points), in to inner(points)."""
		p, f, _ = self.parts[node].patches[patch]
		key = np.unique(np.round(p, 5), axis=0, return_inverse=True)[1].reshape(-1)
		edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
		named = key[edges]
		both = {(int(a), int(b)) for a, b in named}
		here = along(p)
		rim = edges[[(int(b), int(a)) not in both and a != b for a, b in named]]
		rim = rim[here[rim].all(1)]
		if not len(rim):
			raise ValueError(f"{patch} has no edge there")
		n = len(rim)
		q = np.concatenate([p[rim[:, 0]], p[rim[:, 1]]])
		i = np.arange(n)
		walls = np.concatenate([np.stack([i + n, i, i + 2 * n], 1), np.stack([i + n, i + 2 * n, i + 3 * n], 1)])
		self.node(node).add(np.vstack([q, inner(q)]), walls, finish, f"{patch}.hem")

	def recess(self, node, patches, shift, finish="dark"):
		"""The floor and walls of the hole these patches close together: a copy moved in, and faces from their edge down to it."""
		parts, patch = [self.parts[node].patches[name] for name in patches], patches[0]
		start = np.cumsum([0] + [len(q[0]) for q in parts])
		p, f = np.vstack([q[0] for q in parts]), np.vstack([q[1] + s for q, s in zip(parts, start)])
		key = np.unique(np.round(p, 5), axis=0, return_inverse=True)[1].reshape(-1)   # one name for the points two faces share
		edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
		named = key[edges]
		both = {(int(a), int(b)) for a, b in named}
		rim = edges[[(int(b), int(a)) not in both and a != b for a, b in named]]
		n, shift = len(p), shift(p) if callable(shift) else shift
		self.node(node).add(p + shift, f, finish, f"{patch}.well")
		walls = np.concatenate([np.stack([rim[:, 0], rim[:, 1], rim[:, 1] + n], 1), np.stack([rim[:, 0], rim[:, 1] + n, rim[:, 0] + n], 1)])
		self.node(node).add(np.vstack([p, p + shift]), walls, finish, f"{patch}.sides")

	def joint(self, name, parent, at, axis, drive, keys=((0, 0), (1, 1)), kind="turn"):
		self.joints[name] = {"parent": parent, "at": at, "axis": axis, "drive": drive, "keys": keys, "kind": kind}


GIRTH = 25.0   # inches of skin a radian of a section's angle is counted as


def flat(p):
	"""Points on the body laid flat: station, and the angle round AXIS as inches of skin."""
	return np.stack([p[..., 0], np.arctan2(np.abs(p[..., 2]), A.AXIS - p[..., 1]) * GIRTH], -1)


@functools.cache
def outline(name):
	"""An opening's outline laid flat, smooth through its points: [FS, WL] ones on the skin, or [FS, "b", BL] ones from above."""
	out = []
	for q in FACTS["openings"][name]:
		r = A.section_whole(float(q[0]))
		if q[1] == "a":
			out.append([q[0], q[2]])
		elif len(q) == 3:
			b = r * np.sin(A.WHOLE)
			i = int(np.argmax(b))
			out.append([q[0], np.interp(-q[2], -b[i:], A.WHOLE[i:]) * GIRTH])
		else:
			out.append([q[0], np.interp(q[1], A.AXIS - r * np.cos(A.WHOLE), A.WHOLE) * GIRTH])
	ease = 1.3 if name == "windscreen" else 0.7 if name.startswith("window") else 0.2   # inches a corner is eased over: read by hand, their points are not fair
	if out[0][1] > 78:   # one that crosses the middle: its other half beyond it
		p = A.through(out, 8)
		p = np.vstack([p, (p * [1, -1] + [0, 2 * np.pi * GIRTH])[-2::-1]])
		p = eased(p[:-1] if np.allclose(p[0], p[-1]) else p, ease)
		half = p[p[:, 1] <= np.pi * GIRTH]
		cut_ = int(np.argmax(np.linalg.norm(np.diff(np.vstack([half, half[:1]]), axis=0), axis=1))) + 1
		half = np.roll(half, -cut_, 0)
		return np.vstack([half, [[half[-1][0], np.pi * GIRTH + 3], [half[0][0], np.pi * GIRTH + 3]]])
	return eased(A.through([*out, out[0]], 8)[:-1], ease)


def eased(p, reach, step=0.2):
	"""A closed line at an even step, each point the mean of those about it."""
	q = np.vstack([p, p[:1]])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
	n = int(np.ceil(along[-1] / step))
	even = np.stack([np.interp(np.arange(n) * along[-1] / n, along, q[:, i]) for i in (0, 1)], 1)
	k = np.arange(-int(4 * reach / step), int(4 * reach / step) + 1)
	weight = np.exp(-0.5 * (k * step / reach) ** 2)
	return sum(w * np.roll(even, i, 0) for i, w in zip(k, weight / weight.sum()))


SEAL = 0.75   # inches of black round each pane
GAP = 0.12   # and of shadow round each door
DRAWN, JAMB, SPREAD = 0.35, 0.2, 1.2   # inches a door's edge draws in toward its inside, and its opening's edge back from it, so that it swings clear; and how far from the edge the lining gives way


def tapered(name, by):
	"""Points of the skin near an opening's edge moved along the skin, by so many inches in from the edge, or out where below 0, and less further off."""
	a = outline(name)
	b = np.roll(a, -1, 0)
	turn = np.sign((a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1]).sum())
	run = np.roll(a, -1, 0) - np.roll(a, 1, 0)
	way = np.stack([-run[:, 1], run[:, 0]], 1) * turn / np.linalg.norm(run, axis=1, keepdims=True)   # inward at each corner

	def moved(p):
		p = np.asarray(p, float)
		q = flat(p).reshape(-1, 2)
		close = np.flatnonzero(((q > a.min(0) - SPREAD - 1) & (q < a.max(0) + SPREAD + 1)).all(1))
		out = p.reshape(-1, 3).copy()
		for i in close:
			d = b - a
			k = np.clip(((q[i] - a) * d).sum(1) / (d * d).sum(1), 0, 1)
			off = np.linalg.norm(a + d * k[:, None] - q[i], axis=1)
			j = int(np.argmin(off))
			into = way[j] * (1 - k[j]) + way[(j + 1) % len(a)] * k[j]
			into /= np.linalg.norm(into)
			far = abs(off[j] * (1 if (q[i] - a[j]) @ into > 0 else -1) - GAP) / SPREAD
			if far < 1:
				to = q[i] + into * by * (1 - far * far) ** 2
				step = A.place(to[0], to[1] / GIRTH) - A.place(q[i][0], q[i][1] / GIRTH)
				out[i] += step * [1, 1, 1 if out[i][2] >= 0 else -1]
		return out.reshape(p.shape)
	return moved


def openings(m):
	def inside(name, inset=0.0):
		return lambda p: within(*flat(p).T, outline(name)) - inset

	def glaze(node, patch, name, pane, to):
		m.take(node, patch, inside(name), to, "seal", f"{pane}.seal")
		m.take(to, f"{pane}.seal", inside(name, SEAL), to, "glass", pane)
		m.twin(to, f"{pane}.seal")

	def door(patch, name, node, own):
		m.take("airframe", patch, inside(name), "airframe", "dark", f"{own}.gap")
		m.take("airframe", f"{own}.gap", inside(name, GAP), node, "paint", own)

	for side in ("right", "left"):
		body = f"body.{side}"
		glaze("airframe", body, "windscreen", f"windscreen.{side}", "airframe")
		glaze("airframe", body, "window rear", f"window.rear.{side}", "airframe")
		glaze("airframe", body, "window back", f"window.back.{side}", "airframe")
		door(body, "door", f"door_{side}", f"door.{side}")
		glaze(f"door_{side}", f"door.{side}", "window door", f"window.door.{side}", f"door_{side}")
		m.take("airframe", body, inside("cover parachute"), "airframe", "paint", f"cover.{side}")
		m.take("airframe", body, channel, "airframe", "paint", f"strap.{side}")
		m.recess("airframe", (f"strap.{side}",), sunk)
	# under them the parachute's bay, and the channel each forward strap lies in
	m.recess("airframe", ("cover.right", "cover.left"), np.array([0, -FACTS["rig"]["straps"]["bay"], 0]))
	for side in ("right", "left"):
		for node, name in (("parachute_cover", f"cover.{side}"), (f"strap_cover_{side}", f"strap.{side}")):
			m.node(node).add(*m.parts["airframe"].patches.pop(name), name)
	door("body.left", "door baggage", "door_baggage", "door.baggage")


def channel(p):
	"""How far inside the strip a forward strap tears out of the skin each point lies, below 0 outside it and under the wing root's fairing."""
	c = FACTS["rig"]["straps"]["channel"]
	line, q, near = A.through(c["middle"], 4), flat(p), np.full(len(p), np.inf)
	for a, b in zip(line[:-1], line[1:], strict=True):
		t = np.clip((q - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
		near = np.minimum(near, np.hypot(*(q - a - t[:, None] * (b - a)).T))
	return np.minimum(c["wide"] / 2 - near, -within(*q.T, A.contact() * [1, GIRTH]))


def sunk(p):
	"""From the skin in to the floor of a strap's channel: its way in is taken along the strip's middle and both edges, and read between."""
	c, q = FACTS["rig"]["straps"]["channel"], flat(p)
	line = A.through(c["middle"], 1)
	stations, middle, off = line[:, 0], np.interp(q[:, 0], *line.T), np.array([-1, 0, 1]) * c["wide"]
	ways = np.array([[A.way(s, (u + o) / GIRTH) for s, u in line] for o in off])
	n = np.array([[np.interp(q[:, 0], stations, ways[i, :, k]) for k in range(3)] for i in range(3)])   # offset, axis, point
	t = np.clip((q[:, 1] - middle) / c["wide"] + 1, 0, 2)
	i = np.minimum(t.astype(int), 1)
	at, across = np.arange(len(p)), t - i
	n = n[i, :, at] * (1 - across)[:, None] + n[i + 1, :, at] * across[:, None]
	return -n / np.linalg.norm(n, axis=1)[:, None] * np.where(p[:, 2:] < 0, MIRROR, 1.0) * c["deep"]


def fuselage(m):
	angle = np.linspace(0, np.pi, 145)
	stations = np.unique(np.round(np.concatenate([np.arange(A.JOIN, 101, 1.0), np.arange(101, 128, 0.5), np.arange(128, 230, 0.6), np.arange(230, A.aft()[0] - 0.1, 1.0), [s for s in A.aft() if s < 324], [324]]), 6))
	turns = [angle * A.foot(s) / np.pi for s in stations]   # up to the fairing's foot, and the crown ahead of it
	g = np.array([np.stack([np.full(len(a), s), A.AXIS - r * np.cos(a), r * np.sin(a)], -1) for s, a, r in ((s, a, A.section(float(s), a)) for s, a in zip(stations, turns))])
	m.grid("airframe", "body.right", g, "paint", inside=[190, 100, 0], both=True)
	m.grid("airframe", "body.right.crown", A.dorsal([s for s in A.aft() if s <= A.FIN["fairing"]["from"]]), "paint", out=[0, 1, 0], both=True)
	for side in ("right", "left"):   # the strip that leads to the fairing, one skin with the rest, so that what is cut out of that takes it too
		(p, f, finish), (q, h, _) = (m.parts["airframe"].patches.pop(f"body.{side}{end}") for end in ("", ".crown"))
		m.parts["airframe"].add(np.vstack([p, q]), np.vstack([f, h + len(p)]), finish, f"body.{side}")
	m.grid("airframe", "nose.right", A.nose(angle), "paint", inside=[75, 100, 0], both=True)
	for side in ("right", "left"):   # the lips are a finer skin of their own
		m.take("airframe", f"nose.{side}", lambda p: np.where(p[:, 0] < 62, A.LIP[0] - 0.06 - A.opening(p[:, 2], p[:, 1]), -1))
	throat, i = A.inlet(), FACTS["nose"]["inlet"]
	m.grid("airframe", "inlet.right", throat, "paint", closed=True, out=[-1, 0, 0], both=True)
	# behind the painted wall the space opens out, dark, to the baffles round the cylinders
	middle = throat[-1].mean(0)
	deep = [middle + (throat[-1] - middle) * k + [d, 0, 0] for k, d in ((1.0, 0.0), (1.06, 0.1), (1.06, 7.0))]
	m.grid("airframe", "throat.right", np.array(deep), "dark", closed=True, inside=middle + [3, 0, 0], inward=True, both=True)
	m.grid("airframe", "wall.right", np.array([deep[-1], np.broadcast_to(deep[-1].mean(0), deep[-1].shape)]), "dark", closed=True, out=[-1, 0, 0], both=True)
	at, turn = np.array(i["bolt"]), np.linspace(0, 2 * np.pi, 13)[:-1]
	inward = np.array([0.0, 0.0, 1.0])
	dome = [at + inward * h + r * np.stack([np.cos(turn), np.sin(turn), 0 * turn], -1) for r, h in ((0.2, -0.15), (0.2, 0.05), (0.13, 0.13), (0.02, 0.15))]
	m.grid("airframe", "inlet.bolt.right", np.array(dome), "metal", closed=True, both=True)
	c = FACTS["nose"]["collar"]
	hub = A.turned([[c["face"] + 0.25, c["radius"] - 0.65], [c["face"] + 3.5, c["radius"] - 0.75], [c["face"] + 3.5, 0.05]], A.AXIS)
	m.grid("airframe", "hub", hub, "dark", closed=True, out=[-1, 0, 0])


BREAK = FACTS["wing"]["aileron"]["span"][0] - 0.05   # the span station outside which the wing goes when it is shot off: between flap and aileron
RIB, TORN = 0.3, 1.5   # inches an end wall stands in from its skin's edge: one that shows as a surface moves, and one that shows only where the wing has gone. Flush with it, a wall in the sun draws through the joint as dots
WALL, SHORT = 0.1, 0.06   # inches a skin's inner face stands inside it, and an end wall stops short of it: on it, the faces shade each other black in the bake, and the wall draws through the skin as dots


def inset(grid, deep):
	"""The section of a run of them that lies `deep` inches in from its first."""
	in_ = np.abs(grid[:, :, 2].mean(1) - grid[0, :, 2].mean())
	i = float(np.interp(deep, in_, np.arange(len(grid))))
	k = min(int(i), len(grid) - 2)
	return grid[k] + (grid[k + 1] - grid[k]) * (i - k)


def inward(ring):
	"""The way into a section from each of its points, in its own plane."""
	along = np.gradient(ring[:, :2], axis=0)
	way = np.stack([along[:, 1], -along[:, 0], 0 * along[:, 0]], 1) / np.maximum(np.linalg.norm(along, axis=1), 1e-9)[:, None]
	return way * np.sign((way * (ring.mean(0) - ring)).sum())


def shrunk(ring):
	"""A section SHORT inside itself, less toward its trailing edge, which its points run from round the nose and back to."""
	thick = np.where(ring[:, 0] < ring[:, 0].min() + 2, np.inf, np.linalg.norm(ring - ring[::-1], axis=1))
	return ring + inward(ring) * np.minimum(SHORT, 0.25 * thick)[:, None]


def room(p, way, t):
	"""How far a line from each point runs along its way before it meets one of the triangles."""
	a, u, v = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
	out = np.full(len(p), np.inf)
	for k in range(len(p)):
		h = np.cross(way[k], v)
		over = (u * h).sum(1)
		ok = np.abs(over) > 1e-12
		s = p[k] - a[ok]
		b = (s * h[ok]).sum(1) / over[ok]
		q = np.cross(s, u[ok])
		c, far = (way[k] * q).sum(1) / over[ok], (v[ok] * q).sum(1) / over[ok]
		far = far[(b > -1e-9) & (c > -1e-9) & (b + c < 1 + 1e-9) & (far > 1e-4)]
		if len(far):
			out[k] = far.min()
	return out


def lining(m, node, patch, ring, deep, beside=(), finish="dark"):
	"""The inner face of a skin from its edge, a section, in past the wall that stands `deep` inside it: a quarter of
	WALL inside the skin at that edge, and all of it from RIB on, less where the skins stand close."""
	side = 1 if ".right" in patch else -1
	lean = np.linalg.lstsq(np.column_stack([ring[:, :2], np.ones(len(ring))]), ring[:, 2], rcond=None)[0]
	p, f, _ = m.parts[node].patches[patch]
	off = lambda q: q[:, 2] * side - q[:, :2] @ lean[:2] - lean[2]
	way = np.sign(off(p)[np.abs(off(p)).argmax()])
	(p, f), _ = cut(p, f, deep + RIB - off(p) * way)
	used, at = np.unique(f, return_inverse=True)
	p, f = p[used], at.reshape(f.shape)
	t, into = p[f], np.zeros_like(p)
	for k in range(3):
		np.add.at(into, f[:, k], np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))   # inward, in this frame (grid)
	into /= np.maximum(np.linalg.norm(into, axis=1), 1e-12)[:, None]
	skins = np.concatenate([m.parts[node].patches[n][0][m.parts[node].patches[n][1]] for n in (patch, *beside)])
	skins = skins[(np.abs(off(skins.reshape(-1, 3))).reshape(-1, 3) < deep + 3).any(1)]
	depth = np.minimum(WALL, 0.35 * room(p, into, skins)) * np.clip(off(p) * way / RIB, 0.25, 1)
	m.node(node).add(p + into * depth[:, None], f[:, ::-1], finish, f"{patch}.back")


def gapped(ring, across):
	"""The dark floor of the gap beside a section, a little under its skin, and the lip down to it, which hides the wall set in behind."""
	return np.array([ring, ring + inward(ring) * 0.03, ring + inward(ring) * 0.03 + [0, 0, across]])


def wings(m):
	w, inside = FACTS["wing"], [150, 92, 100]
	f, a = w["flap"], w["aileron"]
	step = w["leading outboard"][0][0]
	g = A.fairing()
	m.grid("airframe", "fairing.right", g, "paint", inside=[160, 84, 15], both=True)
	m.grid("airframe", "fairing.right.edge", np.array([g[:13, 0], g[::-1][:13, 0]]), "paint", out=[1, 0, 0], both=True)
	root = A.panel(w["rib"], f["span"][0] - 0.05, 9, 49)
	stretch = (f["span"][0] - 0.05, step, 30), (step, a["span"][0] - 0.05, 5)
	inner = A.panel(*stretch[0], seam=f["seam"], lip=f["lip"], outer=False)
	middle = A.panel(*stretch[1], seam=f["seam"], lip=f["lip"], outer=True)
	outer = A.panel(a["span"][0] - 0.05, a["span"][1] + 0.05, 18, seam=a["seam"], under=a["under"], outer=True)
	end = A.panel(a["span"][1] + 0.05, w["joint"], 6, outer=True)
	m.sheet("airframe", "wing.right.root", root, "paint", both=True)
	m.sheet("airframe", "wing.right.end", end, "paint", both=True)
	m.grid("airframe", "wing.right.step", np.array([inner[-1], middle[0]]), "paint", out=[0, 0, -1], both=True)
	for name, g in (("inner", inner), ("middle", middle), ("outer", outer)):
		m.grid("airframe", f"wing.right.{name}", g, "paint", inside=inside, both=True)
	m.grid("airframe", "wing.right.outer.wall", A.shut(outer), "dark", out=[1, 0, 0], both=True)
	bays = [A.BAY.lining(*stretch[0], False), A.BAY.lining(*stretch[1], True)]
	for name, g in zip(("inner", "middle"), bays, strict=True):
		m.grid("airframe", f"wing.right.{name}.bay", g, "paint", out=[1, -0.3, 0], both=True)
	m.grid("airframe", "wing.right.step.bay", np.array([bays[0][-1], bays[1][0]]), "paint", out=[0, 0, -1], both=True)
	for i, bracket_ in enumerate(FACTS["fittings"]["brackets"]):   # a slot up the lining behind each bracket's outer side
		at = [min(bracket_["at"] - 0.3 + k * 0.2, a["span"][0] - 0.1) for k in (-1, 1)]
		slot = np.array([A.BAY.section(b)[0][1:16] for b in at])
		m.grid("airframe", f"wing.right.slot.{i}", slot + [0.03, -0.03, 0], "dark", out=[1, -0.3, 0], both=True)
	# where the flap's bay meets the aileron's: each side's section, ahead of what lines it
	near = inset(middle[::-1], TORN)
	near = near + inward(near) * SHORT
	fore = np.vstack([near[len(near) // 2:], inset(bays[1][::-1], TORN)[1:] - [SHORT, 0, 0]])
	over = near[len(near) // 2::-1]
	m.grid("airframe", "wing.right.middle.cap", np.array([np.stack([np.interp(fore[:, 0], over[:, 0], over[:, k]) for k in range(3)], 1), fore]), "dark", out=[0, 0, 1], both=True)   # what is left to see where the outer wing has gone
	wall = lambda g: np.array([g, g * 0.5 + g[::-1] * 0.5])
	m.grid("airframe", "wing.right.outer.torn", wall(shrunk(inset(outer, TORN))), "dark", out=[0, 0, -1], both=True)
	# the ends of the bays the flap and aileron leave: the section there, behind the bay's front, its cap facing the bay
	front = bays[0][0][:, 0].min(), bays[1][-1][:, 0].min(), A.shut(outer)[-1][:, 0].min()
	for name, g, way, from_ in (("root", root[::-1], 1, front[0]), ("outer", outer, -1, front[1]), ("end", end, -1, front[2])):
		m.grid("airframe", f"wing.right.{name}.cap", wall(shrunk(inset(g, RIB))), "paint", out=[0, 0, way], both=True)
		for side in ("right", "left"):
			m.take("airframe", f"wing.{side}.{name}.cap", lambda p: from_ - 0.5 - p[:, 0])
	# and what lines each bay, on in to that cap
	on = A.BAY.lining(f["span"][0] - 0.05 - RIB, f["span"][0] - 0.05, 2, False), A.shut(A.panel(a["span"][1] + 0.05, a["span"][1] + 0.05 + RIB, 2, seam=a["seam"], under=a["under"], outer=True))
	for run, k in zip(on, (0, 1)):   # there clear of the skin over and under it
		up = np.sign(run[k, -1, 1] - run[k, 0, 1]) * SHORT
		run[k, 0, 1] += up
		run[k, -1, 1] -= up
	m.grid("airframe", "wing.right.root.bay", on[0], "paint", out=[1, -0.3, 0], both=True)
	m.grid("airframe", "wing.right.end.bay", on[1], "dark", out=[1, 0, 0], both=True)
	for name, ring, across in (("root", root[-1], 0.045), ("end", end[0], -0.045)):
		m.grid("airframe", f"wing.right.{name}.gap", gapped(ring, across), "dark", inside=ring.mean(0), both=True)
	for side in ("right", "left"):
		for patch, ring, deep, beside in (("root", root[-1], RIB, ()), ("middle", middle[-1], TORN, ("middle.bay",)), ("middle.bay", middle[-1], TORN, ("middle",)), ("outer", outer[0], TORN, ()), ("end", end[0], RIB, ())):
			lining(m, "airframe", f"wing.{side}.{patch}", ring, deep, [f"wing.{side}.{n}" for n in beside])
	tips(m)
	m.grid("flap_right", "flap.right", A.BAY.flap(32), "paint", closed=True, both=True, caps=(True, True))
	m.grid("aileron_right", "aileron.right", A.surface(*a["span"], 18, a), "paint", closed=True, both=True, caps=(True, True))


def tips(m):
	"""The wingtip, drawn out to one edge, with its lights behind a window along that edge."""
	f, g = FACTS["tip"]["lens"], A.tip()
	rows, columns = g.shape[:2]
	nose = columns // 2
	last = g[-1]
	edge = np.array([(last[nose - j] + last[nose + j]) / 2 for j in range(nose + 1)])   # from the joint's front aft to the tip
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))])
	part = along / along[-1]
	column = part[np.abs(np.arange(columns) - nose)]
	back = np.linalg.norm(np.diff(g, axis=0), axis=2)[::-1].cumsum(0)[::-1]
	back = np.vstack([back, np.zeros((1, columns))])   # inches in from the edge
	strip = np.array([last[nose::-1], last[nose:]])
	panes = [("lens", f, 0.14, "lens"), ("insert", FACTS["tip"]["insert"], 0.0, "metal"), ("halo", FACTS["tip"]["halo"], 0.1, "lens")]   # name, facts, its black edge, finish
	field, ends = [], []
	for _, own, _, _ in panes:
		low, high = own["run"]
		half = np.interp(column, *np.array(own["half"]).T)
		run = np.minimum(column - low, high - column if high < 1 else 1) * along[-1]   # inches inside its two ends, cut square
		field.append(np.minimum(half[None] - back, run[None]).ravel())
		half = np.minimum(half, run)
		ends.append(np.concatenate([half[nose::-1], half[nose:]]))
	field, ends = np.array(field).T, np.array(ends).T
	low, high = f["run"]
	at = lambda q: np.array([np.interp(q, part, edge[:, i]) for i in range(3)])
	m.grid("airframe", "tip.right", g, "paint", inside=[152, 103, 216], both=True)
	m.grid("airframe", "tip.right.edge", strip, "paint", inside=[152, 103, 216], both=True)
	m.grid("airframe", "tip.right.aft", np.array([g[:, 0], g[:, -1]]), "paint", out=[1, 0, 0], both=True)   # its trailing edge
	for side, sign in (("right", 1), ("left", -1)):
		for patch, own in ((f"tip.{side}", field), (f"tip.{side}.edge", ends)):
			node = m.parts["airframe"]
			p, faces, finish = node.patches.pop(patch)
			rest, others = np.column_stack([p, own]), faces   # the fields ride along as further columns
			for k, (name, _, edge_, own_) in enumerate(panes, 3):
				(window, inner), (rest, others) = cut(rest, others, rest[:, k])
				if edge_:
					(window, inner), (rim, black) = cut(window, inner, window[:, k] - edge_)
					node.add(rim[:, :3], black, "seal", f"{patch}.{name}.rim")
				node.add(window[:, :3], inner, own_, f"{patch}.{name}")
			node.add(rest[:, :3], others, finish, patch)
		def facing(q):
			"""A place on the edge, the way it faces seen from above, and the way across that."""
			way = at(q + 0.02) - at(q - 0.02)
			way = np.array([-way[2], 0, way[0]]) / np.hypot(way[0], way[2])
			way = way if way[0] < 0 else -way
			return at(q), way, np.array([way[2], 0, -way[0]])

		def inward(run, deep):   # in from the edge, square to it, and a little toward its middle
			spots, ways = (np.array(v) for v in list(zip(*(facing(q) for q in np.linspace(*run, 161))))[:2])

			def shift(p):
				i = ((p[:, None, ::2] - (spots * [1, 1, sign])[None, :, ::2]) ** 2).sum(-1).argmin(1)
				return -ways[i] * [1, 0, sign] * deep - (p - spots[i] * [1, 1, sign]) * [0, 0.12, 0]
			return shift

		m.recess("airframe", (f"tip.{side}.lens", f"tip.{side}.edge.lens"), inward(f["run"], 1.1))
		halo = FACTS["tip"]["halo"]
		m.recess("airframe", (f"tip.{side}.halo", f"tip.{side}.edge.halo"), inward((halo["run"][0], 0.995), halo["deep"]), "metal")
		hues = {"landing": "white", "strobe": "white", "position": "green" if sign > 0 else "red"}
		for kind, q in (("landing", float(np.mean(f["landing"]))), ("position", float(np.mean(f["position"]))), ("strobe", f["strobe"][0])):
			m.lights[f"{kind}_tip_{side}"] = facing(q)[0] * [1, 1, sign], hues[kind], kind
		for kind in ("position", "strobe"):   # one lamp behind the clear strip's aft end shows both, white
			m.lights[f"{kind}_aft_{side}"] = facing(halo["lamp"])[0] * [1, 1, sign], "white", kind
		turn = np.linspace(0, 2 * np.pi, 21)[:-1]
		for name, places, finish, size in (("landing", f["landing"], "lamp", 0.4), ("position", f["position"], "starboard" if sign > 0 else "port", 0.32), ("strobe", f["strobe"], "flash", 0.34)):
			for i, q in enumerate(places):
				spot, way, across = facing(q)
				size_ = min(size, float(np.interp(q, *np.array(f["half"]).T)) * 0.62)
				disc = lambda r, d: spot + way * d + size_ * r * (np.outer(np.cos(turn), across) + np.outer(np.sin(turn), [0, 1.0, 0]))
				m.grid("airframe", f"{name}.{i}.bowl.{side}", np.array([disc(1, -1.1), disc(1, -0.42), disc(0.88, -0.42), disc(0.45, -0.75)]) * [1, 1, sign], "metal", closed=True, out=[-1, 0, 0])
				m.grid("airframe", f"{name}.{i}.{side}", np.array([disc(0.5, -0.75), disc(0.42, -0.5), disc(0.02, -0.42)]) * [1, 1, sign], finish, closed=True, out=[-1, 0, 0])
		for i, q in enumerate(f["walls"]):
			spot, way, across = facing(q)
			high = float(np.interp(q, *np.array(f["half"]).T)) * 0.36
			face = np.array([[spot + way * d + [0, h * high, 0] for h in (-1, 0, 1)] for d in (-1.2, -0.3)]) * [1, 1, sign]
			m.grid("airframe", f"wall.{i}.{side}", face, "metal", out=across * [1, 1, sign])
			m.twin("airframe", f"wall.{i}.{side}")


def tail(m):
	t = A.TAIL
	fixed = A.tailplane(2.0, t["horn"] - 0.1, 20, 0.0, 0.5)
	m.grid("airframe", "tailplane.right", fixed, "paint", inside=[305, 106, 40], both=True)
	m.grid("airframe", "tailplane.right.wall", A.shut(fixed, 0.25), "dark", out=[1, 0, 0], both=True)
	wall = lambda g: np.array([g, g * 0.5 + g[::-1] * 0.5])
	m.grid("airframe", "tailplane.right.cap", wall(shrunk(inset(fixed[::-1], RIB))), "paint", out=[0, 0, 1], both=True)   # seen as the horn beyond it turns
	ring = fixed[-1]   # the gap before the horn: dark from just under the skin, as it is in its own shadow
	m.grid("airframe", "tailplane.right.gap", gapped(ring, 0.09), "dark", inside=ring.mean(0), both=True)
	horn = A.tailplane(t["horn"], 78.0, 12, 0.0, 1.0)
	m.grid("elevator", "horn.right.end", np.array([horn[-1], horn[-1] * 0.5 + horn[-1][::-1] * 0.5]), "paint", out=[0, 0, 1], both=True)
	m.sheet("elevator", "elevator.right", A.tailplane(t["root"], t["horn"], 20, 1.004, 1.0), "paint", inside=[315, 106, 40], both=True)
	m.sheet("elevator", "horn.right", horn, "paint", inside=[309, 105.5, 74], both=True)
	m.grid("elevator", "horn.right.cap", wall(shrunk(inset(horn, RIB))), "paint", out=[0, 0, -1], both=True)
	m.grid("elevator", "horn.right.lip", gapped(horn[0], 0)[:2], "dark", out=[0, 0, -1], both=True)
	for side in ("right", "left"):
		lining(m, "airframe", f"tailplane.{side}", fixed[-1], RIB)
		lining(m, "elevator", f"horn.{side}", horn[0], RIB)
	f = A.FIN
	rings = A.aft()
	m.grid("airframe", "dorsal.right", A.dorsal(rings[rings >= f["fairing"]["from"]]), "paint", out=[0, 0.5, 1], both=True)
	side = A.finlet(rings[rings > A.curved(f["leading"])(f["fairing"]["split"]) - 1e-6])
	m.grid("airframe", "fin.right", side, "paint", out=[0, 0, 1], both=True)
	fin = A.fin(104, f["cap"], 40, 0, 0.5, before=0.12)
	edge = fin[:, 0]
	m.grid("airframe", "fin.wall", A.cove(edge[:, 0], edge[:, 1], np.abs(edge[:, 2]) - 0.01), "dark", out=[1, 0, 0])
	m.twin("airframe", "fin.wall")   # its foot stands within the wider body, open to view from the side
	m.grid("airframe", "fin.cap", np.array([side[-1], side[-1] * MIRROR]), "paint", out=[0, 1, 0])
	leaf = A.rudder()
	m.sheet("rudder", "rudder", leaf, "paint", inside=[330, 130, 0])
	m.grid("rudder", "rudder.foot", np.array([leaf[0], leaf[0] * 0.5 + leaf[0][::-1] * 0.5]), "paint", out=[0, -1, 0])
	hinge = A.curved(f["hinge"])
	for name in ("body.right", "body.left", "dorsal.right", "dorsal.left"):
		m.take("airframe", name, lambda p: p[:, 0] - hinge(p[:, 1]) + 0.12)
	shut = np.array([[[float(hinge(w)) + d, w, 0] for d in (-1.0, 0.7)] for w in np.arange(98, 109, 1.0)])   # no daylight through the gap
	for way in (1, -1):
		m.grid("airframe", f"rudder.shut.{way}", shut, "dark", out=[0, 0, way])
	level = np.linspace(94.1, 111, 60)   # the wall ahead of the rudder's foot: the body's end, the fillet's and the fin's
	wide = np.interp(level, *np.array(A.rump(), float).T) - 0.01
	m.grid("airframe", "stern", A.cove(hinge(level) - 0.12, level, wide), "dark", out=[1, 0, 0])
	m.twin("airframe", "stern")
	cap = A.fin(f["cap"] + 0.1, f["top"], 14, 0, 1)
	m.sheet("rudder", "rudder.cap", cap, "paint", inside=[338, 158, 0])
	m.grid("rudder", "rudder.cap.top", np.array([cap[-1], cap[-1] * 0.5 + cap[-1][::-1] * 0.5]), "paint", out=[0, 1, 0])
	m.grid("rudder", "rudder.cap.under", np.array([cap[0], cap[0] * 0.5 + cap[0][::-1] * 0.5]), "paint", out=[0, -1, 0])


BENDS = ("gear_{}_bend_1", "gear_{}_bend_2", "gear_{}_bend_3", "gear_{}_leg")   # a main leg's stretches, each hung on the one before


def gear(m):
	m.grid("gear_right_leg", "pant.main.right", A.flown(A.pod("main")), "paint", closed=True, both=True, caps=(True, True))
	root, flange, parts, foot = A.legs()
	m.grid("airframe", "leg.root.right", root, "paint", closed=True, both=True, inside=[157, 82, 33])
	m.grid("airframe", "leg.flange.right", flange, "paint", closed=True, both=True, inside=[158, 84, 32])
	seam = A.FACTS["gear"]["main"]["joints"]["wing"]["seam"]   # where the moulding closes round the leg, and its screws
	line_ = np.array([struck(root, seam["station"], w)[0] for w in np.linspace(*seam["rise"], 9)])
	m.grid("airframe", "leg.seam.right", np.array([line_ + [k * 0.035, 0, 0.012] for k in (-1, 1)]), "seal", both=True, out=[0, 0, 1])
	for i, (s, w) in enumerate(seam["screws"]):
		at, way = struck(root, s, w)
		m.grid("airframe", f"leg.screw.{i}.right", tube([at - way * 0.1, at + way * 0.03], seam["head"], 12), "metal", closed=True, both=True, caps=(True, True))
	m.grid("gear_right_leg", "leg.foot.right", foot, "paint", closed=True, both=True, inside=foot.mean(1).mean(0))
	for i, g in enumerate(parts, 1):
		m.grid(BENDS[i - 1].format("right"), f"leg.{i}.right", g, "paint", closed=True, both=True, inside=g.mean(1).mean(0))
	m.grid("gear_nose_steering", "pant.nose", A.pod("nose"), "paint", closed=True, caps=(True, True))
	m.grid("gear_nose_oleo", "leg.nose", A.leg("nose")[0], "paint", closed=True, caps=(True, True))
	neck(m)
	for which, node in (("main", "gear_right_wheel"), ("nose", "gear_nose_wheel")):
		ring = A.tyre(which) if which == "nose" else A.flown(A.tyre(which))
		m.grid(node, f"tyre.{which}.right", np.concatenate([ring, ring[:1]]), "rubber", closed=True, both=which == "main")


def neck(m):
	"""The fairing at the nose leg's head, which turns with it, and the collar the cowl turns down round that."""
	f = FACTS["gear"]["nose"]["collar"]
	top, edge = (A.curved(f[k]) for k in ("top", "edge"))
	m.grid("gear_nose_oleo", "neck.nose", A.neck(73.4, 79.4, rows=30), "paint", closed=True, inside=[91, 77, 0])
	m.take("gear_nose_oleo", "neck.nose", lambda p: p[:, 1] - top(p[:, 0]))
	m.twin("gear_nose_oleo", "neck.nose", "dark")   # seen into past the collar
	lid = [[[s, float(top(s)) - 0.02, side * max(A.beside(s, float(top(s))) - 0.02, 0.02)] for side in (1, -1)] for s in np.linspace(83.35, 95.64, 24)]
	m.grid("gear_nose_oleo", "neck.lid", lid, "dark", out=[0, 1, 0])
	under_ = lambda p: edge(p[:, 0]) - p[:, 1]
	m.grid("airframe", "collar.nose", A.neck(78.0, 82.0, f["proud"], f["aft"], rows=34), "paint", closed=True, inside=[89, 80, 0])
	m.take("airframe", "collar.nose", under_)
	def inward(q):
		way = np.stack([np.clip(q[:, 0], 86, 93) - q[:, 0], 0 * q[:, 0], -q[:, 2]], 1)
		return q + way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-6) * f["proud"] * 0.7

	m.twin("airframe", "collar.nose")   # the neck moves behind it, and its inside shows round that
	m.hem("airframe", "collar.nose", inward, lambda q: np.abs(under_(q)) < 0.02, "paint")


def struck(rings, s, w):
	"""Where a line across the aircraft from starboard, at a station and a waterline, first meets a closed run of rings, and which way it faces there."""
	a, b, c, d = rings[:-1], np.roll(rings, -1, 1)[:-1], np.roll(rings, -1, 1)[1:], rings[1:]
	p, q, r = (np.concatenate([x.reshape(-1, 3), y.reshape(-1, 3)]) for x, y in ((a, a), (b, c), (c, d)))
	u, v, at = q[:, :2] - p[:, :2], r[:, :2] - p[:, :2], np.array([s, w]) - p[:, :2]
	area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
	area = np.where(np.abs(area) < 1e-9, np.nan, area)
	i, j = (at[:, 0] * v[:, 1] - at[:, 1] * v[:, 0]) / area, (u[:, 0] * at[:, 1] - u[:, 1] * at[:, 0]) / area
	reach = np.where((i >= 0) & (j >= 0) & (i + j <= 1), p[:, 2] + i * (q[:, 2] - p[:, 2]) + j * (r[:, 2] - p[:, 2]), -np.inf)
	k = int(np.argmax(reach))
	if not np.isfinite(reach[k]):
		raise ValueError(f"nothing stands at {s}, {w}")
	way = np.cross(q[k] - p[k], r[k] - p[k])
	return np.array([s, w, reach[k]]), way * np.sign(way[2]) / np.linalg.norm(way)


def filled(plan):
	"""The triangles that fill an outline, hollows and all: its ears cut off one at a time, the roundest first."""
	p = np.asarray(plan, float)
	turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
	left = list(range(len(p)))
	if sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in left) < 0:
		left.reverse()
	out = []
	while len(left) > 3:
		best = None
		for k, b in enumerate(left):
			a, c = left[k - 1], left[(k + 1) % len(left)]
			area = turn(p[a], p[b], p[c])
			if area <= 1e-9 or any(min(turn(p[a], p[b], p[q]), turn(p[b], p[c], p[q]), turn(p[c], p[a], p[q])) >= 0 for q in left if q not in (a, b, c)):
				continue
			sides = [np.linalg.norm(p[a] - p[b]), np.linalg.norm(p[b] - p[c]), np.linalg.norm(p[c] - p[a])]
			round_ = area / max(sides) ** 2
			if best is None or round_ > best[0]:
				best = round_, k, (a, b, c)
		if best is None:
			raise ValueError("an outline that crosses itself")
		out.append(best[2])
		del left[best[1]]
	if turn(*p[left]) <= 0:
		raise ValueError("an outline that crosses itself")
	return [*out, tuple(left)]


def plate(outline, axis, at, half, bevel=0.0):
	"""A flat plate's two outlines, and two more set in where its edges are eased: rings for a closed grid."""
	p = np.asarray(outline, float)
	middle = p.mean(0)
	rows = [(at - half, bevel), (at - half + bevel, 0), (at + half - bevel, 0), (at + half, bevel)] if bevel else [(at - half, 0), (at + half, 0)]
	return np.array([np.insert(p - (p - middle) / np.maximum(np.linalg.norm(p - middle, axis=1, keepdims=True), 1e-9) * inset, axis, v, axis=1) for v, inset in rows])


def tube(path, radius, count=12):
	"""A round bar along a line of points, its joints mitred."""
	p = np.asarray(path, float)
	r = np.broadcast_to(np.asarray(radius, float), len(p))
	step = np.diff(p, axis=0)
	step /= np.linalg.norm(step, axis=1, keepdims=True)
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	up = np.array([0, 1.0, 0]) if abs(step[0][1]) < 0.9 else np.array([1.0, 0, 0])
	out = []
	for i in range(len(p)):
		a, b = step[max(i - 1, 0)], step[min(i, len(step) - 1)]
		way = (a + b) / np.linalg.norm(a + b)
		side = np.cross(way, up)
		side /= np.linalg.norm(side)
		up = np.cross(side, way)
		out.append(p[i] + r[i] * (np.outer(np.cos(turn), side) + np.outer(np.sin(turn), up)))
	return np.array(out)


def lozenge(fore, aft, half, foot, high, count=32, crown=0.6):
	"""A low rounded housing on a level foot: rings from its foot up."""
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	c, d = np.cos(turn), np.sin(turn)
	x, z = np.sign(c) * np.abs(c) ** 0.7 * (aft - fore) / 2, np.sign(d) * np.abs(d) ** 0.7 * half
	rows = [(1.0, -0.6), (1.0, high * crown), (0.94, high * 0.88), (0.8, high)]
	return np.array([np.stack([(fore + aft) / 2 + x * k, np.full(count, foot + h), z * k], -1) for k, h in rows])


def curve(points, steps=4):
	"""A run of points drawn as a smooth curve through them."""
	p = np.asarray(points, float)
	at = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	slope = np.gradient(p, at, axis=0)
	out = [p[:1]]
	for a, z, u, v, step in zip(p, p[1:], slope, slope[1:], np.diff(at)):
		t = np.linspace(0, 1, steps + 1)[1:, None]
		out.append(a * (1 + 2 * t) * (1 - t) ** 2 + u * step * t * (1 - t) ** 2 + z * t * t * (3 - 2 * t) - v * step * t * t * (1 - t))
	return np.vstack(out)


def bracket(m, i, b, common):
	"""One of the flap's hinges: a channel folded round its front edge and bolted up into the wing at the lip, and between
	its two sides the flap's arm, a pair of pressed plates on the hinge's bolt. All of it stands square to the hinge line."""
	bay, wing, w = A.BAY, A.WING, FACTS["wing"]["flap"]
	at, wide, thin, bend = b["at"], common["wide"], common["sheet"], common["bend"]
	place = lambda plan, shift: bay.square(at, plan, shift)
	pivot = place(np.zeros(2), 0.0)

	def solid(node, name, rings, finish):
		m.grid(node, f"bracket.{i}.{name}.right", rings, finish, closed=True, both=True, caps=(True, True))

	def skin(f):   # how far above the hinge line the wing's lower skin stands, or the flap's own
		s = pivot[0] + f
		return float(wing.point(np.array(at - 0.5), wing.part(at - 0.5, s), -1)[1]) - pivot[1]

	front, back = np.array(b["front"], float), curve(b["back"])
	lip = float(A.line(w["lip"])(at)) - pivot[0]
	flat = float(np.interp(lip, [front[0, 0], back[-1, 0]], [front[0, 1], back[-1, 1]]))
	front[0] += (front[0] - front[1]) / (front[0, 1] - front[1, 1]) * (skin(front[0, 0]) + common["seat"] - front[0, 1])   # run on up into the skin
	top = [[lip, flat], [lip, skin(lip) + common["seat"]]] if skin(lip) > flat else []
	step = np.gradient(front, axis=0)
	square = np.stack([-step[:, 1], step[:, 0]], 1) / np.linalg.norm(step, axis=1)[:, None]   # aft, into the plate
	side = np.vstack([front + square * bend, back, np.reshape(top, (-1, 2))])
	for name, outer in (("outer", 0.0), ("inner", thin - wide)):
		m.slab("airframe", f"bracket.{i}.{name}.right", side, place(side, outer), place(side, outer - thin), "paint")
	quarter = np.linspace(0, np.pi / 2, 5)
	fold = [(bend - (bend - inset) * np.sin(t), (bend - inset) * (1 - np.cos(t)) + inset) for inset, turn in ((0, quarter), (thin, quarter[::-1])) for t in turn]
	out, back_ = fold[:5], fold[5:]
	loop = [(u, -v) for u, v in out] + [(u, v - wide) for u, v in out[::-1]] + [(u, v - wide) for u, v in back_[::-1][::-1]] + [(u, -v) for u, v in back_[::-1]]
	rows = np.array([place(front + square * u, v) for u, v in loop]).transpose(1, 0, 2)
	solid("airframe", "web", rows, "paint")
	for k, bolt in enumerate([[0, 0], *b["bolts"]]):
		spin = np.linspace(0, 2 * np.pi, 13)[:-1]
		ring = lambda r, turn: np.array(bolt) + r * np.stack([np.cos(turn), np.sin(turn)], 1)
		solid("airframe", f"bolt.{k}", np.array([place(ring(common["head"] * (1 if n in (0, 1, 4, 5) else 0.6), spin[::2]), v) for n, v in enumerate((0.17, 0.02, 0.02, -wide - 0.02, -wide - 0.02, -wide - 0.17))]), "metal")
		for name, v, way in (("washer", 0.0, 1), ("washer.inner", -wide, -1)):
			solid("airframe", f"bolt.{k}.{name}", np.array([place(ring(common["washer"], spin), v), place(ring(common["washer"] * 0.9, spin), v + 0.05 * way)]), "metal")
	arm(m, i, b, common)


def arm(m, i, b, common):
	"""The flap's arm between a bracket's sides; at the outer one it is the flap's own end plate, drawn down to the bolt."""
	bay, half = A.BAY, common["wide"] / 2
	end = i == 2
	fore, aft = np.array(b["arm"]["fore"], float), np.array(b["arm"]["aft"], float)
	if not end:
		fore, aft = curve(fore), curve(aft)
	turn = np.linspace(0, 1, 7)
	low, high = np.arctan2(*(aft[1] - aft[0])[::-1]) - np.pi / 2, np.arctan2(*(fore[1] - fore[0])[::-1]) + np.pi / 2 - 2 * np.pi
	hub = common["hub"] * np.stack([np.cos(high + (low - high) * turn), np.sin(high + (low - high) * turn)], 1)   # round under the bolt, from the fore edge to the aft
	shape = np.vstack([fore[::-1], hub, aft])
	middle = -half

	def place(plan, shift):
		p = bay.square(b["at"], plan, middle + shift)
		if end:   # its foot stands between the bracket's sides and its head on the flap's end
			t = np.clip(np.asarray(plan, float)[..., 1] / 5.5, 0, 1)[..., None]
			face = np.array([A.WING.raised(FACTS["wing"]["flap"]["span"][1] + 0.04 + shift, *q[:2]) for q in p.reshape(-1, 3)]).reshape(p.shape)
			p[..., 2:] = p[..., 2:] * (1 - t) + face[..., 2:] * t
		return p

	def solid(name, rings, finish):
		m.grid("flap_right", f"bracket.{i}.{name}.right", rings, finish, closed=True, both=True, caps=(True, True))

	if end:
		m.slab("flap_right", f"bracket.{i}.arm.right", shape, place(shape, -0.04), place(shape, 0.04), "paint")
		spin = np.linspace(0, 2 * np.pi, 25)[:-1]
		for k, (f, h, r) in enumerate(b["arm"]["disc"]):
			ring = np.array([f, h]) + r * np.stack([np.cos(spin), np.sin(spin)], 1)
			solid(f"disc.{k}", np.array([place(ring, 0.0), place(ring, 0.055)]), "paint" if k == 0 else "metal")
	else:
		for name, v in (("arm", 0.17), ("arm.inner", -0.17)):
			m.slab("flap_right", f"bracket.{i}.{name}.right", shape, place(shape, v - 0.04), place(shape, v + 0.04), "paint")
			inner = np.vstack([(fore + (aft_on(aft, fore) - fore) * 0.27)[::-1], hub * 0.0 + [0.35, 1.05] + 0.35 * (hub / common["hub"]), aft + (aft_on(fore, aft) - aft) * 0.27])
			solid(f"{name}.bead", tube(place(inner, v + np.sign(v) * 0.03), 0.075, 6), "paint")
		core = np.vstack([(fore + (aft_on(aft, fore) - fore) * 0.15)[::-1], hub * 0.7, aft + (aft_on(fore, aft) - aft) * 0.15])
		m.slab("flap_right", f"bracket.{i}.arm.core.right", core, place(core, -0.12), place(core, 0.12), "dark")
	spin = np.linspace(0, 2 * np.pi, 17)[:-1]
	solid("hub", np.array([place(0.42 * np.stack([np.cos(spin), np.sin(spin)], 1), v) for v in (0.05 - half + common["sheet"], half - common["sheet"] - 0.05)]), "metal")


def aft_on(line_, points):
	"""The nearest points of a run of points to others."""
	d = np.linalg.norm(np.asarray(points)[:, None] - np.asarray(line_)[None], axis=2)
	return np.asarray(line_)[d.argmin(1)]


def step(f, count=24):
	"""The boarding step: an oval bar bent out level at its foot, a gripping sleeve on the tread, its end cut fore and aft."""
	top, bend, end = np.array(f["path"], float)
	turn = np.linspace(0, 2 * np.pi, count + 1)[:-1]
	down, out = [v / np.linalg.norm(v) for v in (bend - top, end - bend)]
	wide = np.array([1.0, 0, 0]) - down[0] * down
	wide /= np.linalg.norm(wide)
	ring = np.outer(f["half"][0] * np.cos(turn), wide) + np.outer(f["half"][1] * np.sin(turn), np.cross(down, wide))

	def along(points, way, foot, square):   # carried along a way to the plane through foot
		return points + np.outer((foot - points) @ square / (way @ square), way)
	joint = along(bend + ring, down, bend, down + out)
	face = np.array([0, 0, 1.0])
	start, last = along(joint, out, bend + out * f["grip"], out), along(joint, out, end, face)
	swell = lambda points, k: points.mean(0) + (points - points.mean(0)) * k
	return np.array([top + ring, joint, along(joint, out, bend + out * (f["grip"] + 0.1), out)]), np.array([swell(start, 1.0), swell(start, 1.05), swell(last, 1.05)]), np.array([swell(last - face * 0.25, 1.1), swell(last, 1.1), swell(last + face * 0.06, 1.02)])


def fittings(m, variant):
	f = FACTS["fittings"]

	def solid(node, name, rings, finish, both=False):
		m.grid(node, name, rings, finish, closed=True, both=both, caps=(True, True))

	for i, b in enumerate(f["brackets"]):
		bracket(m, i, b, f["bracket"])
	for w, sign in (("right", 1),):
		s = f["strake"]
		tip = np.array(s["tip"])
		along = np.interp(tip[:, 0], tip[[0, -1], 0], [q[0] for q in s["root"]])
		root = np.array([[q, s["root"][0][1], A.skin(round(q, 2), s["root"][0][1]) - 0.3] for q in along])
		m.grid("airframe", "strake.right.top", np.array([root, tip]), "paint", out=[0, 1, 0], both=True)
		m.grid("airframe", "strake.right.under", np.array([root, tip]) - [0, 0.2, 0], "paint", out=[0, -1, 0], both=True)
		rim = np.vstack([root[:1], tip, root[-1:]])
		m.grid("airframe", "strake.right.rim", np.array([rim, rim - [0, 0.2, 0]]), "paint", out=[0, 0, 1], both=True)
	solid("airframe", "step.stub.right", tube(f["step"]["stub"], [1.5, 1.05], 20), "paint", True)
	strut, sleeve, cap = step(f["step"])
	solid("airframe", "step.right", strut, "metal", True)
	solid("airframe", "step.grip.right", sleeve, "rubber", True)
	solid("airframe", "step.cap.right", cap, "rubber", True)
	for i, (fore, aft, foot, high, half) in enumerate(f["puck"]):
		tilt = np.array([A.section_whole(v)[-1] + 100 for v in (fore, aft)])
		g = lozenge(fore, aft, half, 0.0, high)
		g[..., 1] += np.interp(g[..., 0], [fore, aft], tilt) - 0.05
		solid("airframe", f"puck.{i}", g, "white")
	twin = f["twin"]
	fore, aft, half = twin["base"]
	g = lozenge(fore, aft, half, 0.0, 0.45)
	g[..., 1] += A.section_whole(156.5)[-1] + 99.95
	solid("airframe", "twin.base", g, "white")
	solid("airframe", "twin.blade.right", plate(twin["outline"], 2, twin["blades"], 0.42, 0.25), "white", True)
	base = [[s, min(w, A.section_whole(float(s))[-1] + 100 - 0.15) if i in (0, len(f["whip"]["base"]) - 1) else w] for i, (s, w) in enumerate(f["whip"]["base"])]   # its foot let into the roof
	solid("airframe", "whip.base", plate(base, 2, 0.0, 0.75, 0.45), "white")
	rod = f["whip"]["rod"]
	solid("airframe", "whip.rod", tube([[*rod[0], 0.0], [*rod[1], 0.0]], [0.22, 0.09], 8), "white")
	for i, b in enumerate(f["blades"]):
		solid("airframe", f"blade.belly.{i}", plate(b["outline"], 2, b["at"], 0.35, 0.2), "white")
	solid("airframe", "wire.belly", tube(f["wire"], 0.11, 8), "rubber")   # dark in every photo but one, and standing free at its end
	solid("airframe", "tiedown", plate(f["tiedown"], 2, 0.0, 0.4, 0.12), "rubber")
	(fore, w0), (aft, w1) = f["grab"]
	a, b = (np.array([s, w, A.skin(s, w)]) for s, w in f["grab"])
	out = np.array([0, 0.55, 0.85])
	solid("airframe", "grab.right", tube([a - out * 0.2, a + out * 0.75, a + out + (b - a) * 0.12, b + out - (b - a) * 0.12, b + out * 0.75, b - out * 0.2], 0.19, 8), "rubber", True)
	exhausts(m, solid, variant)
	belly(m, solid, variant)
	lights(m)
	rods(m, solid)
	details(m, solid, variant)


def tray(m):
	"""The cowl's floor between the exhausts' hoods, and its screws."""
	f = FACTS["nose"]["tray"]
	b = np.linspace(-1, 1, 65) * f["across"][-1][0]
	rows = []
	for s in np.linspace(f["drop"][0][0], f["end"], 72):
		w = A.tray(s, b)
		rows.append(np.column_stack([np.full(len(b), s), w + 0.05 * np.exp(-(A.level(s, b) - w) / 0.1), b]))   # inside the cowl until it stands clear of it
	m.grid("airframe", "tray.cowl", rows, "paint", out=[0, -1, 0])
	for i, (s, b) in enumerate(f["screws"]):
		for side, sign in (("right", 1), ("left", -1)):
			stud(m, f"tray.screw.{i}.{side}", s, b * sign)


def exhausts(m, solid, variant):
	tray(m)
	f = FACTS["exhaust"]
	g, lined = A.bulge()
	(s0, w0), (s1, w1) = f["cut"]
	below = lambda p: np.where(p[:, 0] > 95, (w0 + (p[:, 0] - s0) * (w1 - w0) / (s1 - s0)) - p[:, 1], -1.0)
	m.grid("airframe", "bulge.right", g, "paint", out=[0, -1, 0], both=True)
	m.grid("airframe", "bulge.right.lining", lined[4:], "dark", out=[0, 1, 0], both=True)
	for side, sign in (("right", 1), ("left", -1)):
		m.take("airframe", f"bulge.{side}", below)
		m.take("airframe", f"bulge.{side}.lining", below)
		m.twin("airframe", f"bulge.{side}.lining")
		shape = np.concatenate([g, lined], 2)[:, ::3].reshape(-1, 6) * [1, 1, sign, 1, 1, sign]
		def inward(q, shape=shape):   # to the lining beside it
			near = shape[np.argmin(((q[:, None] - shape[None, :, :3]) ** 2).sum(-1), 1)]
			return q + near[:, 3:] - near[:, :3]
		m.hem("airframe", f"bulge.{side}", inward, lambda q: (q[:, 0] > 95) & (np.abs(below(q)) < 0.02), "paint")
	p = f["pipe"]
	a, b = np.array([*p["from"], p["middle"]]), np.array([*p["to"], p["middle"]])
	(x0, y0), (x1, y1) = p["slash"][variant]
	way = (b - a) / np.linalg.norm(b - a)

	def cutoff(points):   # run on along the pipe to the slanted face
		face = np.array([y1 - y0, -(x1 - x0), 0])
		t = ((np.array([x0, y0, 0]) - points) @ face) / (way @ face)
		return points + way * t[:, None]

	for name, radius, finish, turnabout in (("out", p["radius"], "exhaust", False), ("in", p["radius"] - 0.09, "dark", True)):
		g = tube([a, b], radius, 28)
		g[-1] = cutoff(g[-1])
		m.grid("airframe", f"pipe.right.{name}", g, finish, closed=True, both=True, inside=(a + b) / 2, inward=turnabout)
	rim = np.array([cutoff(tube([a, b], r, 28)[-1]) for r in (p["radius"], p["radius"] - 0.09)])
	m.grid("airframe", "pipe.right.rim", rim, "exhaust", closed=True, both=True, out=[0, -1, 0])


def lights(m):
	s, w, half, high = FACTS["fittings"]["side light"]
	turn = np.linspace(0, 2 * np.pi, 49)[:-1]

	def ring(size, proud):
		p = [(s + half * size * np.cos(a), w + high * size * np.sin(a)) for a in turn]
		return np.array([[x, y, A.skin(round(x, 1), y) + proud] for x, y in p])

	m.grid("airframe", "light.side.rim.right", np.array([ring(1.12, -0.02), ring(1.08, 0.05), ring(0.98, 0.05)]), "seal", closed=True, both=True, out=[0, 0, 1])
	m.grid("airframe", "light.side.right", np.array([ring(0.98, 0.04), ring(0.6, 0.08), ring(0.02, 0.1)]), "lamp", closed=True, both=True, out=[0, 0, 1])
	for side, sign in (("right", 1), ("left", -1)):
		m.lights[f"ice_{side}"] = np.array([s, w, A.skin(round(s, 1), w) * sign]), "white", "ice"


def under(s, b):
	"""A point of the body's underside at a buttline."""
	r = A.section_whole(round(float(s), 2))
	half = len(r) // 2
	return np.array([s, np.interp(abs(b), (r * np.sin(A.WHOLE))[:half], (A.AXIS - r * np.cos(A.WHOLE))[:half]), b])


def belly(m, solid, variant):
	"""The underside's openings, the feet its aerials stand on, the rod, the drains, and the tube beside each pipe."""
	f = FACTS["fittings"]["belly"]
	turn = np.linspace(0, 2 * np.pi, 49)[:-1]
	for name, side, finish in (("mesh", "left", "dark"), ("outlet", "right", "paint")):
		v = f[name]
		round_ = np.array(v["middle"]) + np.stack([np.cos(turn), np.sin(turn)], -1) * v["half"]
		m.take("airframe", f"body.{side}", lambda p: np.where(p[:, 1] < 86, within(p[:, 0], p[:, 2], round_), -1), "airframe", finish, f"belly.{name}")
		m.recess("airframe", (f"belly.{name}",), np.array([0, v["depth"], 0]), finish)
		del m.parts["airframe"].patches[f"belly.{name}"]   # the lid
	v = f["mesh"]
	(s, b), (long, wide) = v["middle"], v["half"]
	bars = [(np.array([x, x]), np.array([-1, 1]) * wide * np.sqrt(max(1 - ((x - s) / long) ** 2, 0)) + b) for x in np.arange(s - 3 * v["pitch"], s + long, v["pitch"])]
	bars += [(np.array([-1, 1]) * long * np.sqrt(1 - (k / wide) ** 2) + s, np.array([b + k, b + k])) for k in (-1.95, -0.65, 0.65, 1.95)]
	for i, (x, y) in enumerate(bars):
		q = np.array([under(x[0] + (x[1] - x[0]) * t, y[0] + (y[1] - y[0]) * t) + [0, 0.22, 0] for t in np.linspace(0, 1, 6)])
		solid("airframe", f"belly.bar.{i}", tube(q, 0.07, 6), "metal")

	def foot(fore, aft, middle, half):   # a thin plate under the skin, its corners round
		c, d = np.cos(turn), np.sin(turn)
		x, y = (fore + aft) / 2 + np.sign(c) * np.abs(c) ** 0.4 * (aft - fore) / 2, np.sign(d) * np.abs(d) ** 0.4 * half
		level = lambda k, down: np.array([under((fore + aft) / 2 + (a - (fore + aft) / 2) * k, middle + e * k) - [0, down, 0] for a, e in zip(x, y)])
		return np.array([level(1.0, -0.15), level(1.0, 0.22), level(0.94, 0.32), level(0.5, 0.33)])

	fore, aft, half = f["foot"]["plate"]
	for i, (x0, x1, y, h) in enumerate([[fore, aft, 0.2, half], *f["plates"]]):
		solid("airframe", f"foot.{i}", foot(x0, x1, y, h), "white")
	solid("airframe", "foot.wire", plate(f["foot"]["outline"], 2, 0.2, 0.28, 0.12), "white")
	a, b = np.array(f["rod"])
	solid("airframe", "rod.belly", tube([a, b], 0.09, 8), "metal")
	ball = np.stack([np.sin(turn[1:12] * 2), np.cos(turn[1:12] * 2)], -1)
	solid("airframe", "rod.ball", np.array([b + 0.25 * np.stack([r * np.cos(turn[::4]), np.full(12, h), r * np.sin(turn[::4])], -1) for r, h in ball]), "rubber")
	for i, (x, y) in enumerate(f["pins"]):
		q = under(x, y)
		solid("airframe", f"pin.{i}", tube([q + [0, 0.3, 0], q - [0, 0.62, 0]], 0.13, 10), "metal")
	bar = tube(f["tube"]["path"], f["tube"]["radius"], 14)
	m.grid("airframe", "tube.right", bar, "rubber", closed=True, both=True)
	m.grid("airframe", "tube.right.end", np.array([bar[-1], bar[-1].mean(0) + (bar[-1] - bar[-1].mean(0)) * 0.02]), "rubber", closed=True, both=True, out=[1, 0, 0])
	v = f["louvres"]
	if variant not in v["variants"]:
		return
	arc, middle = np.linspace(0, np.pi, 13), A.curved(v["row"])
	for k, row in enumerate(v["rows"]):
		for i, s in enumerate(np.linspace(*row["stations"], row["count"])):
			# each a scoop on the slope of the cowl's floor, rising toward its open end, which looks aft
			def place(x, a, h):
				b = float(middle(x))
				way = np.array([float(A.tray(x, b + 0.2) - A.tray(x, b - 0.2)), 0.4])
				way /= np.linalg.norm(way)
				at = np.array([float(A.tray(x, b)), b]) + way * a + np.array([-way[1], way[0]]) * h
				return [x, *at]

			scoop = []
			for t in np.linspace(0, 1, 8):
				x, half, high = s + (t - 0.5) * v["long"], v["wide"] / 2 * np.sqrt(0.12 + 0.88 * t), v["proud"] * np.sin(t * np.pi / 2)
				scoop.append([place(x, a, h) for a, h in zip(half * np.cos(arc), high * np.sin(arc) ** 0.7 - 0.03)])
			name = f"louvre.cowl.{k}.{i}"
			m.grid("airframe", f"{name}.right", scoop, "paint", out=[0, -1, 0], both=True)
			m.twin("airframe", f"{name}.right")
			m.twin("airframe", f"{name}.left")
			end = np.array(scoop[-1]) - [0.1, 0, 0]
			m.grid("airframe", f"{name}.mouth.right", [end, np.repeat(end[[0, -1]].mean(0)[None], len(end), 0)], "dark", out=[1, 0, 0], both=True)


def stud(m, name, s, b, radius=0.2):
	"""A domed screw on the skin of the cowl's underside."""
	at = lambda s, b: np.array([s, float(A.tray(s, b)), b])
	foot, near, over = at(s, b), at(s + 0.4, b) - at(s - 0.4, b), at(s, b + 0.4) - at(s, b - 0.4)
	near, over = near / np.linalg.norm(near), over / np.linalg.norm(over)
	out = np.cross(near, over)
	out *= -np.sign(out[1]) / np.linalg.norm(out)
	turn = np.linspace(0, 2 * np.pi, 13)[:-1]
	ring = np.outer(np.cos(turn), near) + np.outer(np.sin(turn), over)
	m.grid("airframe", name, np.array([foot + out * h + ring * r for r, h in ((radius, -0.05), (radius, 0.03), (radius * 0.75, 0.09), (0.01, 0.12))]), "metal", closed=True)


def chin(m):
	"""The window under the nose: glass flush with the cowl in a screwed frame, and the two lamps that look ahead through it."""
	f = FACTS["nose"]["chin"]
	half = A.through(f["glass"], 5)
	whole = np.vstack([half, (half * [1, -1])[-2:0:-1]])
	field = lambda inset: lambda p: np.where(p[:, 1] < 96, within(p[:, 0], p[:, 2], whole), -1) - inset
	panes = []
	for side in ("right", "left"):
		for skin, name in (("nose", "fore"), ("body", "aft")):   # it lies across the front's join with the body
			m.take("airframe", f"{skin}.{side}", field(0), "airframe", "seal", f"chin.{side}.{name}.rim")
			m.take("airframe", f"chin.{side}.{name}.rim", field(0.05), "airframe", "lens", f"chin.{side}.{name}")
			panes.append(f"chin.{side}.{name}")
	m.recess("airframe", panes, lambda p: np.stack([0 * p[:, 0], np.maximum(f["top"] - p[:, 1], 0.6), 0 * p[:, 0]], 1), "cockpit")
	for i, (s, b) in enumerate(f["screws"]):
		stud(m, f"chin.screw.{i}", s, b)
	for i, (s, b) in enumerate(f["joint"]["screws"]):
		stud(m, f"cowl.screw.{i}", s, b)
	v = f["lamps"]
	wide, high = v["half"]
	middle, across = float(np.mean(v["rows"])), float(np.mean(v["columns"]))
	turn = np.linspace(0, 2 * np.pi, 25)[:-1]
	box = lambda b, w, x, y, r=0.12: np.array([[w + sy * (y - r) + r * np.sin(a), b + sx * (x - r) + r * np.cos(a)] for sx, sy, start in ((1, 1, 0), (-1, 1, 1), (-1, -1, 2), (1, -1, 3)) for a in np.linspace(start, start + 1, 5) * np.pi / 2])
	m.grid("airframe", "chin.unit", plate(box(0, middle, across + wide + 0.06, high + 0.04), 0, v["face"] + 0.3, 0.2), "seal", closed=True, caps=(True, True))
	for hand, sign in (("right", 1), ("left", -1)):
		m.grid("airframe", f"chin.frame.{hand}", plate(box(sign * across, middle, wide - 0.04, high), 0, v["face"] + 0.06, 0.06, 0.03), "metal", closed=True, caps=(True, True))
		for i, w in enumerate(v["rows"]):
			for j, b in enumerate(v["columns"]):
				disc = lambda r, d: np.stack([np.full(24, v["face"] - d), w + r * np.sin(turn), sign * b + r * np.cos(turn)], -1)
				m.grid("airframe", f"chin.cell.{i}.{j}.{hand}", np.array([disc(v["radius"] * 1.18, 0.005), disc(0.02, 0.006)]), "seal", closed=True, out=[-1, 0, 0])
				m.grid("airframe", f"chin.lamp.{i}.{j}.{hand}", np.array([disc(v["radius"] * r, d) for r, d in ((1.0, 0.007), (0.85, 0.06), (0.5, 0.1), (0.03, 0.115))]), "lamp", closed=True, out=[-1, 0, 0])
	m.lights["landing_cowl"] = np.array([v["face"], middle, 0]), "white", "landing"


def ducts(m, variant):
	"""Sunken inlets: a ramp down from the point ahead, walls beside it, and the dark opening it leads to."""
	for name, d in FACTS["nose"]["ducts"].items():
		if not isinstance(d, dict) or variant not in d["variants"]:
			continue
		t, over = np.linspace(0, 1, 15)[:, None], np.linspace(0, 1, 9)
		if "corners" in d:
			ahead, top, low = np.array(d["corners"], float)
			# the sides part slowly at first, then faster, and run level into the mouth
			curve = np.interp(t, *np.array(FACTS["nose"]["ducts"]["edge"]).T)
			rows = np.array([[ahead + (e - ahead) * [1, 0] * a + (e - ahead) * [0, 1] * c for a, c in zip(t[:, 0], curve[:, 0], strict=True)] for e in (top, low)])
		else:
			rows = np.array([[[s, float(A.curved(d[k])(s))] for s in d[k][0][0] + (d[k][-1][0] - d[k][0][0]) * t[:, 0]] for k in ("top", "bottom")])
		bow = lambda i, k: np.array([-4 * d.get("bow", 0) * k * (1 - k) * t[i, 0] ** 2, 0])
		mouth = [rows[0][-1] + (rows[1][-1] - rows[0][-1]) * k + bow(-1, k) for k in over[1:-1]]
		outline = np.vstack([rows[0], *mouth, rows[1][::-1][:-1]])
		for side in d["sides"]:
			sign = 1 if side == "right" else -1
			for part in ("body", "nose"):   # the low ones begin ahead of the front's join
				m.take("airframe", f"{part}.{side}", lambda p: np.where((p[:, 0] < 90) & (np.abs(p[:, 2]) > 8), within(p[:, 0], p[:, 1], outline), -1))
			skin = lambda q: np.array([q[0], q[1], A.skin(round(q[0], 2), q[1])])
			lines = np.array([[skin(rows[0][i] + (rows[1][i] - rows[0][i]) * k + bow(i, k)) for k in over] for i in range(len(t))])
			normal = np.array([[A.way(q[0], np.arctan2(q[2], A.AXIS - q[1])) for q in row[::4]] for row in lines]).mean(1)
			floor = lines - normal[:, None] * (d["depth"] * t[:, :, None] ** 0.9)
			g = lambda rows, finish, part, out: m.grid("airframe", f"duct.{name}.{part}.{side}", np.array(rows) * [1, 1, sign], finish, out=np.array(out) * [1, 1, sign])
			g(floor, "paint", "ramp", normal.mean(0))
			g([lines[:, 0], floor[:, 0]], "paint", "top", [0, -1, 0])
			g([lines[:, -1], floor[:, -1]], "paint", "low", [0, 1, 0])
			# past the mouth it runs on under the skin, which shows its thickness at the lip
			lip, along = lines[-1] - normal[-1] * 0.12, lines[-1].mean(0) - lines[-3].mean(0)
			back = along / np.linalg.norm(along) * d["depth"] * 1.2
			g([lines[-1], lip], "paint", "lip", [-1, 0, 0])
			g([floor[-1], floor[-1] + back], "dark", "well.floor", normal[-1])
			g([lip, lip + back], "dark", "well.lid", -normal[-1])
			g([lip + back, floor[-1] + back], "dark", "well.back", [-1, 0, 0])
			for k, name_ in ((0, "top"), (-1, "low")):
				g([[lip[k], floor[-1][k]], [lip[k] + back, floor[-1][k] + back]], "dark", f"well.{name_}", [0, -1 if k == 0 else 1, 0])


def details(m, solid, variant):
	f = FACTS["fittings"]
	points = FACTS["layout"]["points"]
	at = lambda name: np.array(points[name]["at"] if isinstance(points[name], dict) else points[name], float)
	chin(m)
	ducts(m, variant)

	def pad(outline, levels):
		middle = np.mean(outline, 0)
		return np.array([[[*(middle + (q - middle) * k), A.skin(round(float((middle + (q - middle) * k)[0]), 1), float((middle + (q - middle) * k)[1])) + h] for q in outline] for k, h in levels])

	h = f["handle"]
	turn = np.linspace(0, 2 * np.pi, 41)[:-1]
	c, d = np.cos(turn), np.sin(turn)
	long = (h["aft"] - h["fore"]) / 2
	shape = np.stack([(h["fore"] + h["aft"]) / 2 + np.sign(c) * np.abs(c) ** 0.35 * long, h["line"] + np.sign(d) * np.abs(d) ** 0.6 * (h["half"][0] + (h["half"][1] - h["half"][0]) * (c + 1) / 2)], -1)
	m.grid("door_right_handle", "handle.right", pad(shape, [(1.0, -0.05), (1.0, 0.03), (0.97, 0.07), (0.6, 0.09), (0.02, 0.1)]), "rubber", closed=True, both=True, out=[0, 0, 1])
	s, w, r = h["lock"]
	m.grid("door_right_handle", "lock.right", pad(np.stack([s + r * c, w + r * d], -1), [(1.0, 0.05), (1.0, 0.16), (0.9, 0.19), (0.05, 0.19)]), "metal", closed=True, both=True, out=[0, 0, 1])
	v = f["louvre"]
	box = np.array([[v["fore"], v["low"]], [v["aft"], v["low"]], [v["aft"], v["top"]], [v["fore"], v["top"]]])
	m.grid("airframe", "louvre.left", pad(box, [(1.0, -0.05), (1.0, 0.04), (0.02, 0.05)]) * MIRROR, "dark", closed=True, out=[0, 0, -1])
	for i in range(v["slats"]):
		w = v["low"] + (v["top"] - v["low"]) * (i + 0.6) / v["slats"]
		rows = np.array([[[s, w + dw, A.skin(round(s, 1), w) + db] for s in (v["fore"] + 0.2, v["aft"] - 0.2)] for dw, db in ((0.18, 0.05), (-0.2, 0.32), (-0.26, 0.3))])
		m.grid("airframe", f"louvre.slat.{i}.left", rows * MIRROR, "metal", out=[0, 0.4, -1])
	r = f["ring"]
	foot = at("ring_foot")
	loop = [foot + [r["radius"] * np.sin(a), r["radius"] * (1 - np.cos(a)) + r["bar"], 0] for a in np.linspace(-2.6, 2.6, 17)]
	solid("airframe", "ring.right", tube(loop, r["bar"], 8), "metal", True)
	for name, a, both in (("tip", at("wick_out"), True), ("rudder", at("rudder_wick"), False), ("tail", np.array([319.2, 105.7, 73.0]), True)):
		node = "rudder" if name == "rudder" else "elevator" if name == "tail" else "airframe"
		root = a - [0.6, 0, 0]
		if name != "rudder":   # the photos give the rod, which stands off the edge its foot is fixed to
			skin = np.concatenate([p[f] for patch, (p, f, _) in m.parts[node].patches.items() if patch.startswith("horn.right" if name == "tail" else "tip.right")])
			skin = skin[((skin.min(1) < a + 4) & (skin.max(1) > a - 4)).all(1)]
			weight = np.array([(i, j, 12 - i - j) for i in range(13) for j in range(13 - i)]) / 12
			spots = np.einsum("pk,tkd->tpd", weight, skin).reshape(-1, 3)
			root = spots[np.argmin(np.linalg.norm(spots - root, axis=1))]
			solid(node, f"wick.{name}.foot.right", tube([root - (a - root) * 0.1, root + (a - root) * 0.9], [0.16, 0.12], 8), "rubber", both)
		solid(node, f"wick.{name}.right", tube([root, a, a + [4.6, 0.05, 0]], 0.075, 6), "rubber", both)
	(x0, w0), (x1, w1) = f["tab"]["rudder"]
	m_ = np.array([[x0 - 1.6, w0], [x0, w0], [x1, w1], [x1 - 1.6, w1]])
	solid("rudder", "tab.rudder", plate(m_, 2, 0.0, 0.07), "paint")
	c, (s, b), t = f["cap"], FACTS["lines"]["cap"], at("wing_tab")
	turn = np.linspace(0, 2 * np.pi, 33)[:-1]
	over = lambda s, b: float(A.WING.point(b, A.WING.part(b, s), 1)[1])
	disc = lambda radius, up: np.array([[s + radius * np.cos(q), over(s + radius * np.cos(q), b + radius * np.sin(q)) + up, b + radius * np.sin(q)] for q in turn])
	solid("airframe", "cap.wing.right", np.array([disc(c["radius"], -0.15), disc(c["radius"], c["high"] - 0.04), disc(c["radius"] - 0.05, c["high"])]), "metal", True)
	wide, thick = c["tab"]
	foot = over(t[0], t[2]) + c["high"] - 0.05
	side = [[foot, t[2] - wide / 2], [foot, t[2] + wide / 2], [t[1] - 0.12, t[2] + wide / 2], [t[1], t[2] + wide / 2 - 0.12], [t[1], t[2] - wide / 2 + 0.12], [t[1] - 0.12, t[2] - wide / 2]]
	solid("airframe", "cap.tab.right", plate(side, 0, t[0], thick / 2), "metal", True)
	u = f["hump"]
	part, turn = np.linspace(0, 1, 25), np.linspace(0, 2 * np.pi, 29)[:-1]
	over, under_, wide = (A.curved(u[k])(part) for k in ("over", "under", "wide"))
	rows = [np.stack([np.full(28, u["fore"] + (u["aft"] - u["fore"]) * q), u["line"] + np.where(np.sin(turn) > 0, u["up"] * o, u["down"] * d) * np.sin(turn), u["middle"] + u["half"] * w * np.cos(turn)], -1) for q, o, d, w in zip(part, over, under_, wide)]
	solid("airframe", "hump.right", np.array(rows), "paint", True)


def rods(m, solid):
	points = FACTS["layout"]["points"]
	at = lambda name: np.array(points[name]["at"] if isinstance(points[name], dict) else points[name], float)
	a, b = at("whisker_foot"), at("whisker_tip")
	solid("airframe", "whisker.right", tube([a - (b - a) * 0.03, b], [0.14, 0.06], 8), "metal", True)
	a, b = at("pitot_root"), at("pitot_tip")
	knee = np.array([a[0] + 1.0, b[1], b[2]])
	b = b * MIRROR   # under the port wing alone (p-g7-left; m-g6-right shows none to starboard)
	solid("airframe", "pitot.mast", plate([[142.3, 101.5], [143.0, b[1] - 0.45], [147.0, b[1] - 0.45], [148.0, 101.5]], 2, b[2], 0.3, 0.15), "paint")
	solid("airframe", "pitot.tube", tube([b, b + [0.2, 0, 0], [b[0] + 7.6, b[1], b[2]], [b[0] + 8.6, b[1], b[2]]], [0.3, 0.42, 0.42, 0.1], 14), "metal")


def glareshield():
	"""The hood's far line along the windscreen's foot, its rim over the displays, and a place on their plane by its height."""
	f = FACTS["cabin"]
	p, room = f["panel"], lambda s, w: A.skin(round(float(s), 1), float(w)) - f["wall"] - 0.2
	origin, lean = np.array(p["origin"]), np.radians(p["lean"])
	face = lambda z, w, proud=0.0: [origin[0] - (w - origin[1]) * np.tan(lean) + proud, w, z]   # a place on the displays' plane, by its height
	rim = np.array(p["rim"], float)
	ring = outline("windscreen")
	ring = np.array([A.place(s, min(a / GIRTH, np.pi)) for s, a in ring])
	foot = ring[(ring[:, 1] < 117) & (ring[:, 0] < 119)]
	foot = foot[np.argsort(foot[:, 2])]
	fore = []
	for z, w in rim:   # the hood runs forward and down from its rim to the windscreen's foot
		k = abs(z) * foot[-1, 2] / np.abs(rim[:, 0]).max()
		s, y = np.interp(k, foot[:, 2], foot[:, 0]), np.interp(k, foot[:, 2], foot[:, 1]) - p["drop"]
		fore.append([s, y, np.sign(z) * min(k, room(s, y))])
	fore = np.array(fore)
	edge = np.array([[p["station"], w, np.clip(z, -room(p["station"], w), room(p["station"], w))] for z, w in rim])
	return fore, edge, face


def cabin(m):
	"""What the windows show: the skin's lining, and in a node of their own, which the game hides from its own seat, the floor,
	seats and panel."""
	f = FACTS["cabin"]

	def inner(p, by=f["wall"]):
		middle = np.stack([p[..., 0], np.full(p.shape[:-1], 104.0), np.zeros(p.shape[:-1])], -1)
		v = p - middle
		return middle + v * (1 - by / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 4))

	stations = np.arange(f["ahead"], f["aft"] + 0.1, 2.5)
	fore, aft, high = f["baggage"]   # the baggage floor stands higher, behind the rear seats
	t = np.clip((stations - fore) / (aft - fore), 0, 1)
	belly = np.array([A.AXIS - float(A.section_whole(round(float(s), 1))[0]) + 1.5 for s in stations])
	level = np.maximum(f["floor"] + (high - f["floor"]) * t * t * (3 - 2 * t), belly)   # and rises with the belly at the back
	for node, part in list(m.parts.items()):   # the lining: the skin again, a wall's thickness in
		for name, (p, faces, _) in list(part.patches.items()):
			if name.split(".")[0] not in ("body", "door", "cover", "strap") or name.endswith((".well", ".sides")):
				continue
			q = p[faces]
			keep = (q[..., 0] > f["ahead"] - 1).any(1) & (q[..., 0] < f["aft"]).all(1) & (q[..., 1] > np.interp(q[..., 0], stations, level) - 2 * f["wall"]).any(1)   # on past the bulkhead and under the floor's edge
			if keep.any():
				used, index = np.unique(faces[keep], return_inverse=True)
				on = "airframe" if name.startswith("strap") else node   # the lining stays when a strap tears its strip away
				q = p[used]
				if on.startswith("door_"):   # a door's edge draws in toward its inside, and its opening's draws back
					q = tapered("door baggage" if on == "door_baggage" else "door", DRAWN)(q)
				else:
					q = tapered("door", -JAMB)(q)
					q = np.where(q[:, 2:] < 0, tapered("door baggage", -JAMB)(q), q)
				m.node(on).add(inner(q), index.reshape(-1, 3)[:, ::-1], "cockpit", f"lining.{name}")
	for own, node, name in (("door.right", "door_right", "door"), ("door.left", "door_left", "door"), ("door.baggage", "door_baggage", "door baggage")):
		def near(q, name=name):   # the cut runs straight across a triangle, so round a tight corner it strays from the line; the gap's outer edge and the window's are the next nearest
			w = within(*flat(q).T, outline(name))
			return (w > GAP / 2) & (w < 0.6)
		for on, patch, by, finish in ((node, own, DRAWN, "paint"), ("airframe", f"{own}.gap", -JAMB, "seal")):
			m.hem(on, patch, lambda q, by=by: inner(tapered(name, by)(q), f["wall"] + 0.02), near, finish)
	for name, node in (("windscreen", "airframe"), ("window door", "door_right"), ("window rear", "airframe"), ("window back", "airframe")):
		line = outline(name)
		over = line[:, 1] > np.pi * GIRTH + 1e-6
		run = np.roll(line, -1, 0) - np.roll(line, 1, 0)
		in_ = np.stack([-run[:, 1], run[:, 0]], 1) / np.linalg.norm(run, axis=1, keepdims=True)
		in_ *= np.sign((line[:, 0] * np.roll(line, -1, 0)[:, 1] - np.roll(line, -1, 0)[:, 0] * line[:, 1]).sum())
		ring, behind = (np.array([A.place(s, min(a / GIRTH, np.pi)) for s, a in q[~over]]) for q in (line, line + in_ * SEAL / 4))
		m.grid(node, f"reveal.{name}.right", np.array([behind - (behind - inner(behind)) * 0.01, inner(ring, f["wall"] + 0.02)]), "seal", closed=not over.any(), both=True, inside=ring.mean(0), inward=True)   # from behind the seal, so that no glance along the skin passes its edge
		for side in ("right", "left"):
			m.twin(node.replace("right", side), f"reveal.{name}.{side}")
	half = np.array([max(A.skin(round(float(s), 1), w) - f["wall"], 0.5) for s, w in zip(stations, level)])
	m.grid("cockpit", "floor", np.stack([np.stack([stations, level, half * k], -1) for k in (-1, 0, 1)], 1), "cockpit", out=[0, 1, 0])
	m.twin("cockpit", "floor")   # seen from under where it climbs behind the baggage door's sill
	sill = FACTS["openings"]["door baggage"]   # below the floor's edge there, down behind the sill: without it the open door shows the sky under the floor
	along = np.arange(min(q[0] for q in sill) - 2, max(q[0] for q in sill) + 2.1, 1.5)
	over = np.interp(along, stations, level)
	drop = np.linspace(0, 1, 5)[:, None] * (over - min(q[1] for q in sill) + 1.0)
	beside = np.array([[A.skin(round(float(s), 1), float(w)) - f["wall"] - (0.1 if i else 0) for s, w in zip(along, over - d)] for i, d in enumerate(drop)])
	m.grid("cockpit", "sill", np.stack([np.broadcast_to(along, beside.shape), over - drop, -beside], -1), "cockpit", out=[0, 0, -1])
	for side in ("right", "left"):   # and an open door's lining from its edge
		m.twin(f"door_{side}", f"lining.door.{side}")
	angle = np.linspace(0, np.pi, 41)
	for name, s, way in (("ahead", f["ahead"], 1), ("aft", f["aft"] - 1, -1)):
		r = A.section(s, angle)
		rim = inner(np.stack([np.full(41, s), A.AXIS - r * np.cos(angle), r * np.sin(angle)], -1), 0.6)
		m.grid("airframe", f"bulkhead.{name}.right", np.array([rim, rim * [1, 1, 0]]), "cockpit", out=[way, 0, 0], both=True)

	def solid(name, profile, line, half, finish, eased=0.0, both=True):
		"""A part of one side outline: its width at each height from half(WL), or one number, its long edges eased."""
		q = np.asarray(profile, float)
		before, after = np.roll(q, 1, 0), np.roll(q, -1, 0)
		along = after - before
		out = np.stack([along[:, 1], -along[:, 0]], 1) / np.maximum(np.linalg.norm(along, axis=1, keepdims=True), 1e-9)
		out *= np.sign((q[:, 0] * after[:, 1] - after[:, 0] * q[:, 1]).sum())
		wide = np.array([half(w) for w in q[:, 1]]) if callable(half) else np.full(len(q), float(half))
		edge, room = after - q, np.full(len(q), np.inf)   # how thick it is behind each corner, so that its two easings never meet
		for i in range(len(q)):
			down, to = -out[i], q - q[i]
			turn = down[0] * edge[:, 1] - down[1] * edge[:, 0]
			with np.errstate(divide="ignore", invalid="ignore"):
				far, along_ = (to[:, 0] * edge[:, 1] - to[:, 1] * edge[:, 0]) / turn, (to[:, 0] * down[1] - to[:, 1] * down[0]) / turn
			met = far[(far > 1e-6) & (along_ >= 0) & (along_ <= 1)]
			room[i] = met.min() if len(met) else np.inf
		draw = np.minimum(eased, 0.35 * room)
		while eased:   # nor two corners' easings where an edge between them is short: drawn in, every edge still runs its own way
			drawn = q - out * draw[:, None]
			short = ((np.roll(drawn, -1, 0) - drawn) * edge).sum(1) < 0.3 * (edge ** 2).sum(1)
			if not short.any():
				break
			draw[short | np.roll(short, 1)] *= 0.8
		draw = draw[:, None]
		rows = ((-1, 1), (-1 + 0.3 * eased / wide.max(), 0.3), (-1 + eased / wide.max(), 0)) if eased else ((-1, 0),)
		rows += tuple((-k, inset) for k, inset in rows[::-1])
		g = np.array([np.column_stack([q - out * inset * draw, line + k * wide]) for k, inset in rows])
		m.grid("cockpit", name, g, finish, closed=True, both=both)
		for end, ring, way in (("inner", g[0], -1), ("outer", g[-1], 1)):
			f = np.array(filled(ring[:, :2]))
			t = ring[f]
			if np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2].sum() * way > 0:
				f = f[:, ::-1]
			m.node("cockpit").add(ring, f, finish, f"{name}.{end}")
			if both:
				m.node("cockpit").add(ring * MIRROR, f[:, ::-1], finish, f"{name.replace('right', 'left')}.{end}")

	room = lambda s, w: A.skin(round(float(s), 1), float(w)) - f["wall"] - 0.2   # how far out the lining lets a part reach
	seat = f["seats"]["front"]
	for part in ("cushion", "back"):
		solid(f"seat.front.{part}.right", seat[part], seat["line"], lambda w: float(np.interp(w, *zip(*seat["half"]))), "fabric", 1.3)
	solid("seat.front.base.right", [[137.0, f["floor"] - 0.1], [151.0, f["floor"] - 0.1], [150.6, 92.0], [138.0, 93.4]], seat["line"], 6.4, "dark")   # the rails' frame under it
	seat = f["seats"]["rear"]
	for name, line, half in seat["backs"]:
		solid(f"seat.rear.{name}", seat["back"], line, half, "fabric", 1.3, both=False)
	solid("seat.rear.cushion", seat["cushion"], 0, seat["half"], "fabric", 1.3, both=False)
	low, top = f["spar"]["high"]
	solid("spar", [[f["spar"]["at"][0], low], [f["spar"]["at"][1], low], [f["spar"]["at"][1], top], [f["spar"]["at"][0], top]], 0, f["spar"]["half"], "cockpit", both=False)
	solid("console", f["console"]["outline"], 0, f["console"]["half"], "dark", 0.4, both=False)
	p = f["panel"]
	fore, edge, face = glareshield()
	m.grid("cockpit", "hood", np.array([fore + (edge - fore) * t for t in np.linspace(0, 1, 6)]), "dark", out=[0, 1, 0])
	lip = np.array([face(z, w - p["lip"]) for (z, w) in edge[:, [2, 1]]])
	m.grid("cockpit", "hood.under", np.array([edge, lip]), "dark", out=[0, -1, 0])
	section = np.array(p["section"], float)   # down from the panel's foot over the switches' shelf to the dash's lower edge
	m.grid("cockpit", "panel", np.array([lip, [face(z, section[0, 1]) for z in lip[:, 2]]]), "dark", out=[1, 0, 0])
	wide = np.linspace(-1, 1, 9)
	m.grid("cockpit", "dash", np.array([[[s, w, room(s, w) * k] for k in wide] for s, w in section]), "dark", out=[1, 0, 0])
	for name in ("hood", "hood.under", "panel", "dash"):
		m.twin("cockpit", name)
	for i, (a, b) in enumerate(p["displays"]):
		m.grid("cockpit", f"display.{i}", np.array([[face(z, w, 0.12) for z in (a, b)] for w in p["high"]]), "display", out=[1, 0, 0])
	origin, lean = np.array(p["pod"]["origin"]), np.radians(p["pod"]["lean"])   # the touch controllers' housing and the autopilot's under it, on one lean
	up, aft = np.array([-np.sin(lean), np.cos(lean)]), np.array([np.cos(lean), np.sin(lean)])
	for i, (a, b, low, top, proud, deep) in enumerate(p["pod"]["boxes"]):
		at = lambda v, d: origin + up * v + aft * d
		solid(f"pod.{i}", [at(low, proud), at(top, proud), at(top, proud - deep), at(low, proud - deep)], (a + b) / 2, (b - a) / 2, "dark", 0.15, both=False)
	for i, (a, b, low, top) in enumerate(p["pod"]["screens"]):
		m.grid("cockpit", f"display.{i + 2}", np.array([[[*(origin + up * v + aft * 0.12), z] for z in (a, b)] for v in (low, top)]), "display", out=[1, 0, 0])
	for i in range(len(p["displays"]) + len(p["pod"]["screens"])):
		m.twin("cockpit", f"display.{i}", "dark")
	stick = p["stick"]
	m.grid("cockpit", "stick.right", tube(np.array(stick["path"], float), stick["radius"], 10), "dark", closed=True, both=True, caps=(True, True))


def rig(m, blades):
	"""Where each part turns, in the engine's axes: x forward, y up, z to starboard."""
	f, r, w, g = FACTS, FACTS["rig"], A.WING, FACTS["gear"]
	metre = lambda v: np.array([-v[0], v[1], v[2]]) / np.linalg.norm(v)   # a direction, from [FS, WL, BL]

	def line(a, b):
		return metre(np.asarray(b, float) - np.asarray(a, float))

	def middle(bl, station):   # the wing's middle at a station
		x = np.linspace(0.3, 0.95, 131)
		mean = (w.point(np.full(131, bl), x, np.ones(131), True) + w.point(np.full(131, bl), x, -np.ones(131), True)) / 2
		return np.array([np.interp(station, mean[:, 0], mean[:, k]) for k in range(3)])

	full = [[-np.pi, -np.pi], [np.pi, np.pi]]
	(b0, s0), (b1, s1) = f["wing"]["aileron"]["seam"]
	a, b = middle(b0, s0), middle(b1, s1)
	flap = [np.array([q[1], q[2], q[0]]) for q in f["wing"]["flap"]["hinge"]]
	door, bag = r["door"], r["baggage"]
	strut = A.strut()
	hub = A.flown(g["main"]["axle"])
	spin = A.flown(np.array(g["main"]["axle"]) + [0, 0, 1]) - hub
	for side, k in (("right", 1), ("left", -1)):
		s = np.array([1, 1, k])
		out = 1 if k > 0 else -1
		m.joint(f"aileron_{side}", None, a * s, line(a * s, b * s) * out, f"aileron.{side}", full)
		m.joint(f"flap_{side}", None, flap[0] * s, line(flap[0] * s, flap[-1] * s) * out, f"trailing.{side}", full)
		m.joint(f"door_{side}", None, np.array(door["foot"]) * s, line(np.array(door["foot"]) * s, np.array(door["top"]) * s) * out, f"door.{side}", full)
		m.joint(f"door_{side}_handle", f"door_{side}", np.array(r["handle"]) * s, [0, 0, 1], f"handle.{side}", full)
		parent = None
		for name, at, share in zip(BENDS, strut["at"], strut["share"], strict=True):   # how far each turns for the tyre's foot to rise by each compression
			bend = [[round(float(v), 4), round(float(share * whole), 5)] for v, whole in zip(strut["rise"], strut["whole"])]
			m.joint(name.format(side), parent, at * s, [-out, 0, 0], f"oleo.{side}", bend)
			parent = name.format(side)
		m.joint(f"gear_{side}_wheel", parent, hub * s, [0, spin[1] * out, spin[2]], f"wheel.{side}", full)
	m.joint("elevator", None, [f["tailplane"]["hinge"], 105.7, 0], [0, 0, 1], "elevator", full)
	h = f["fin"]["hinge"]
	m.joint("rudder", None, [h[0][1], h[0][0], 0], line([h[-1][1], h[-1][0], 0], [h[0][1], h[0][0], 0]), "rudder", full)
	m.joint("door_baggage", None, bag["foot"], line(bag["top"], bag["foot"]), "door.baggage", full)
	m.joint("parachute_cover", None, [240, 125, 0], None, "parachute", [[0, 1], [0.01, 0]], "show")
	for side, k in (("right", 1), ("left", -1)):   # the straps come taut as the parachute begins to fill, two seconds after the pull (flight manual, section 10)
		m.joint(f"strap_cover_{side}", None, [170, 98, 25 * k], None, "parachute", [[0, 1], [1.99, 1], [2, 0]], "show")
	ahead, up = A.THRUST * [1, -1, 0], A.RISE * [-1, 1, 0]   # in the engine's axes, whose x is forward
	m.joint("propeller", None, A.DISC, ahead, "propeller", full)
	# turning faster than the eye follows, the blades give way to the disc they are seen as (disc, below)
	m.joint("propeller_blades", "propeller", A.DISC, None, "propeller.speed", [[0, 1], [FAST - 0.1, 1], [FAST, 0]], "show")
	m.joint("propeller_disc", None, A.DISC, None, "propeller.speed", [[0, 0], [FAST - 0.1, 0], [FAST, 1]], "show")
	for i in range(blades):
		turn = 2 * np.pi * i / blades
		m.joint(f"propeller_blade_{i + 1}", "propeller_blades", A.DISC, up * np.cos(turn) + np.array([0, 0, 1.0]) * np.sin(turn), "pitch", full)
	axle = np.array(g["nose"]["axle"])
	pivot = np.array([*g["nose"]["pivot"], 0.0])   # the drive is how far the wheel's foot has come up, of which the leg's turn gives a fixed share and the tyre flattens by the rest
	ahead, below = pivot[0] - axle[0], pivot[1] - axle[1]
	rise = lambda a: (ahead * np.sin(a) + below * (1 - np.cos(a))) * 0.0254
	share, tried, foot = rise(g["nose"]["turn"]) / r["stance"]["nose"], np.linspace(0, 0.3, 601), np.linspace(0, r["travel"]["nose"], 7)
	m.joint("gear_nose_oleo", None, pivot, [0, 0, 1], "oleo.nose", [[round(float(v), 4), round(float(np.interp(v * share, rise(tried), tried)), 5)] for v in foot])
	m.joint("gear_nose_steering", "gear_nose_oleo", r["swivel"], [0, -1, 0], "steering", full)
	m.joint("gear_nose_wheel", "gear_nose_steering", axle, [0, 0, 1], "wheel.nose", full)


def turning(v, axis, angle):
	k = np.asarray(axis, float) / np.linalg.norm(axis)
	return v * np.cos(angle) + np.cross(k, v) * np.sin(angle) + np.outer(v @ k, k) * (1 - np.cos(angle))


def nose(m, blades):
	"""The propeller: a spinner cut away round each blade, the hub and the bulkhead's flange seen through the gaps, the
	domed screws round its rim, and the blades."""
	n = FACTS["nose"]
	cut_, bay = n["notch"], 2 * np.pi / blades
	profile = curved_profile(n["spinner"])
	if blades == 4:   # its own spinner, which reaches further forward
		profile = curved_profile(n["spinner four"]) - [n["thrust"]["four"], 0]

	def notch(p):
		along, up, side = A.about(p).T
		turn = (np.arctan2(side, up) + bay / 2) % bay - bay / 2
		across, aft = np.hypot(up, side) * np.sin(turn), along - n["disc"]
		round_ = np.hypot(aft / cut_["ahead"], across / cut_["half"])
		return np.where(aft < 0, 1 - round_, 1 - np.abs(across) / cut_["half"]) * cut_["half"]

	m.grid("propeller", "spinner", A.spun(profile, 192), "propeller", closed=True)
	m.take("propeller", "spinner", notch)
	m.twin("propeller", "spinner", "dark")   # its inside, seen past the blades' roots
	middle = A.TIP + A.THRUST * n["disc"]
	m.hem("propeller", "spinner", lambda p: p + (middle - p) / np.linalg.norm(middle - p, axis=1, keepdims=True) * 0.12, lambda p: A.about(p)[:, 0] > 9, "propeller")
	at, wide = cut_["flange"]
	last = n["spinner"][-1][0]
	m.grid("propeller", "flange", A.spun([[at, wide - 0.35], [at, wide], [last + 0.06, wide], [last + 0.06, 0.05]], 96), "metal", closed=True)
	m.grid("propeller", "hub.body", A.spun([[n["disc"] - 3.4, 0.05], [n["disc"] - 3.2, 2.4], [n["disc"] - 1.9, 3.3], [n["disc"] + 1.9, 3.3], [at, 3.3]], 48), "dark", closed=True)
	m.grid("propeller", "hub.back", A.spun([[at - 0.02, 0.05], [at - 0.02, wide - 0.35]], 48), "dark", closed=True, out=[-1, 0, 0])
	screw = cut_["screws"]
	turn = np.linspace(0, 2 * np.pi, 13)[:-1]
	for i in range(blades):
		for j, angle in enumerate(screw["three" if blades == 3 else "four"]):
			a = bay * i + np.radians(angle)
			out = A.RISE * np.cos(a) + np.array([0, 0, 1.0]) * np.sin(a)
			over = np.cross(out, A.THRUST)
			foot = A.TIP + A.THRUST * screw["at"] + out * float(np.interp(screw["at"], *np.array(profile).T))
			ring = np.outer(np.cos(turn), A.THRUST) + np.outer(np.sin(turn), over)
			m.grid("propeller", f"spinner.screw.{i}.{j}", np.array([foot + out * h + ring * r for r, h in ((screw["radius"], -0.05), (screw["radius"], 0.03), (screw["radius"] * 0.75, 0.09), (0.01, 0.12))]), "metal", closed=True)
	b = A.blade(blades=blades)
	for i in range(blades):
		m.grid(f"propeller_blade_{i + 1}", f"blade.{i + 1}", turning((b - A.DISC).reshape(-1, 3), A.THRUST, bay * i).reshape(b.shape) + A.DISC, "propeller", caps=(True, True), closed=True)


FAST = 32.0   # rad/s, about 300 rpm: at sixty frames a second a blade then moves a quarter of the way to the next, or more


def disc(blades):
	"""What the eye makes of the blades turning fast: at each radius, how much of the circle they cover, and their mean colour there, the
	pale bands on the side that looks ahead alone. Rings of points out from the spinner, faces, normals, and colours in linear light
	with that cover for their alpha. They stand at the pitch of a cruise, some 10 degrees coarser than parked (guessed)."""
	k, painted = A.blade_shape(blades), FACTS["lines"]["blade"]
	painted = {**painted, **(painted["four"] if blades == 4 else {})}
	n = FACTS["nose"]
	first = float(np.interp(n["disc"], *np.array(curved_profile(n["spinner"])).T)) - 0.3
	edges = [v for band in painted["bands"] for e in band for v in (e - 0.12, e + 0.12)]
	out = np.unique(np.clip([first, 8, 10, 13, 16, 20, 24, 28, *edges, k[-1, 0] - 0.25, k[-1, 0] + 0.1], first, None))
	chord, twist = A.curved(k[:, [0, 1]])(out) - A.curved(k[:, [0, 2]])(out), A.curved(k[:, [0, 3]])(out)
	cover = blades * chord * np.cos(np.radians(twist + 10)) / (2 * np.pi * out)
	cover[-1] = 0
	pale = np.any([(out > low) & (out < high) for low, high in painted["bands"]], 0)
	turn = np.linspace(0, 2 * np.pi, 97)[:-1]
	ring = np.cos(turn)[:, None] * A.RISE + np.sin(turn)[:, None] * np.array([0, 0, 1.0])
	points = A.DISC + out[:, None, None] * ring[None]
	i, j = np.meshgrid(np.arange(len(out) - 1), np.arange(96), indexing="ij")
	a, b, c, d = i * 96 + j, i * 96 + (j + 1) % 96, (i + 1) * 96 + (j + 1) % 96, (i + 1) * 96 + j
	faces = np.stack([np.stack([a, b, c], -1), np.stack([a, c, d], -1)], -2).reshape(-1, 3)
	p = points.reshape(-1, 3)
	corner = metres(p)[faces]
	if (np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])[:, 0] > 0).mean() < 0.5:
		faces = faces[:, ::-1]
	ahead = A.THRUST * [1, -1, 0]   # in the engine's axes
	sides = []
	for band in (pale, np.zeros(len(out), bool)):
		sides.append(np.repeat(np.concatenate([np.where(band[:, None], 0.68, 0.013) * np.ones((1, 3)), cover[:, None]], 1), 96, 0))
	return np.concatenate([p, p]), np.concatenate([faces, faces[:, ::-1] + len(p)]), np.concatenate([np.tile(ahead, (len(p), 1)), np.tile(-ahead, (len(p), 1))]), np.concatenate(sides)


def curved_profile(knots, count=44):
	"""A spinner's outline, closer together toward its tip and evenly round its rim."""
	k = np.asarray(knots, float)
	at = np.unique(np.concatenate([np.linspace(0, 1, count) ** 1.6 * k[-1, 0], [0.08]]))
	return np.stack([at, A.curved(k)(at)], -1)


def assemble(variant="sr22t"):
	m = Model()
	fuselage(m)
	openings(m)
	wings(m)
	tail(m)
	gear(m)
	fittings(m, variant)
	blades = 4 if variant == "sr22t" else 3
	nose(m, blades)
	cabin(m)
	rig(m, blades)
	panels(m)
	return m


def panels(m):
	"""Each wing outboard of its flap, with its tip, lights and wicks, as a node of its own that the game takes away (battle's shed)."""
	node = m.parts["airframe"]
	for name, (points, faces, finish) in list(node.patches.items()):
		z = np.asarray(points, float)[np.unique(faces), 2]
		if not len(z):   # cut away whole
			continue
		if name.startswith(("wing.right.outer", "wing.left.outer")) or np.abs(z).min() > BREAK + 1:   # a section leans with the wing, so it strays from its station by less than an inch
			m.node("wing_outer_right" if z[0] > 0 else "wing_outer_left").patches[name] = node.patches.pop(name)
		elif np.abs(z).max() > BREAK + 1:
			raise ValueError(f"{name} reaches across the wing's break at BL {BREAK:.1f}")
	for side in ("left", "right"):
		m.joints[f"aileron_{side}"]["parent"] = f"wing_outer_{side}"


def lettering(m):
	"""The faces the player's registration is drawn on: the skin's own on each side of the tail, standing just off it. Points, faces,
	normals, and each point's place in the lettering, in capitals' heights from its middle: along the line as it is read, and up."""
	r = FACTS["livery"]["registration"]
	(s0, w0), (s1, w1) = r["middle"]
	level = lambda s: w0 + (w1 - w0) * (s - s0) / (s1 - s0)
	half = r["high"] * 0.6
	all_, count = [[], [], [], []], 0
	for name, (points, faces, finish) in m.parts["airframe"].patches.items():
		if finish != "paint" or name.split(".")[0] != "body":
			continue
		corner = np.asarray(points, float)[faces]
		face = np.cross(corner[:, 2] - corner[:, 0], corner[:, 1] - corner[:, 0])   # outward: stations run aft, which mirrors the frame
		_, same = np.unique(np.round(points, 4), axis=0, return_inverse=True)
		normal = np.zeros((same.max() + 1, 3))
		for i in range(3):
			np.add.at(normal, same.reshape(-1)[faces[:, i]], face)
		normal = normal[same.reshape(-1)]
		normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
		for sign in (1, -1):
			mine = (corner[:, :, 2].mean(1) * sign > 0) & (face[:, 2] * sign > 0.3 * np.linalg.norm(face, axis=1))
			p, f = np.hstack([points, normal]), np.asarray(faces)[mine]
			for field in (lambda q: q[:, 0] - r["reach"][0], lambda q: r["reach"][1] - q[:, 0], lambda q: q[:, 1] - level(q[:, 0]) + half, lambda q: level(q[:, 0]) + half - q[:, 1]):
				if len(f):
					(p, f), _ = cut(p, f, field(p))
			if not len(f):
				continue
			n = p[:, 3:] / np.linalg.norm(p[:, 3:], axis=1)[:, None]
			middle = (r["reach"][0] + r["reach"][1]) / 2
			for out, one in zip(all_, (p[:, :3] + n * r["proud"], f + count, n, np.stack([(middle - p[:, 0]) * sign, p[:, 1] - level(p[:, 0])], 1) / r["high"]), strict=True):
				out.append(one)
			count += len(p)
	return tuple(np.concatenate(one) for one in all_)


INCH = 0.0254
DATUM = np.array([145.0, 90.0, 0.0])


def metres(p):
	"""[FS, WL, BL] in inches to the engine's axes: x forward, y up, z to starboard."""
	return (np.asarray(p, float) - DATUM) * [-INCH, INCH, INCH]


def posed(m, pose):
	"""Each node's faces with its joints turned: {node: (4, 4) in the engine's axes}. pose: {drive: value}."""
	out = {}

	def matrix(name):
		if name is None or name not in m.joints:
			return np.eye(4)
		if name not in out:
			j = m.joints[name]
			value = float(np.interp(pose.get(j["drive"], 0.0), *np.array(j["keys"], float).T))
			here = np.eye(4)
			if j["kind"] == "slide":
				here[:3, 3] = np.array(j["axis"]) * value
			elif j["kind"] == "turn" and value:
				k, c, s = np.array(j["axis"], float), np.cos(value), np.sin(value)
				cross_ = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
				here[:3, :3] = np.eye(3) + s * cross_ + (1 - c) * cross_ @ cross_
				at = metres(j["at"])
				here[:3, 3] = at - here[:3, :3] @ at
			out[name] = matrix(j["parent"]) @ here
		return out[name]

	return {node: matrix(node) for node in m.parts}


def soup(pose, variant):
	m = assemble(variant)
	turned = posed(m, pose)
	for node, part in m.parts.items():
		for points, faces, finish in part.patches.values():
			p = metres(points) @ turned[node][:3, :3].T + turned[node][:3, 3]
			yield node, finish, p[faces]
