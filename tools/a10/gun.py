# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What shows of the A-10's gun (exterior.py's Model): seven barrels in a slotted sleeve that turn together, and the dark
# housing they come out of. In exterior.py's order: FS, BL, WL. The numbers are facts.json's `gun`.
import numpy as np

import airframe

FACTS = airframe.FACTS["gun"]
AXIS = np.array([FACTS["muzzle"], FACTS["offset"], FACTS["level"]], float)     # the middle of the barrels' ends


def ring(s, r, count=48, turn=0.0):
	a = np.linspace(0, 2 * np.pi, count, endpoint=False) + turn
	return np.column_stack([np.full(count, s), AXIS[1] + r * np.sin(a), AXIS[2] + r * np.cos(a)])


def mouth(p):
	"""How far a place on the skin lies outside the hole the gun comes out of, a little inside the casing's own outline; below zero inside it."""
	ring_ = outline(0)[:, 1:]
	a, d = ring_, np.roll(ring_, -1, 0) - ring_
	q = p[:, None, 1:] - a
	along = np.clip((q * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
	away = np.linalg.norm(q - along[..., None] * d, axis=2).min(1)
	y, z, y1, z1 = a[:, 0], a[:, 1], a[:, 0] + d[:, 0], a[:, 1] + d[:, 1]
	crosses = (z > p[:, None, 2]) != (z1 > p[:, None, 2])
	with np.errstate(divide="ignore", invalid="ignore"):
		inside = (crosses & (p[:, None, 1] < y + (p[:, None, 2] - z) * (y1 - y) / (z1 - z))).sum(1) % 2 == 1
	# the skin's triangles are an inch across, so its cut edge is a chord: it stays well inside the casing, and behind its front
	return np.maximum.reduce([np.where(inside, -away, away) + 0.45, p[:, 0] - FACTS["deep"], FACTS["housing"]["from"] + 0.1 - p[:, 0]])


def fit(m):
	f = FACTS
	node = m.joint("gun_barrels", AXIS, None, "rotate", (-1, 0, 0), "gun", [[-np.pi, -np.pi], [np.pi, np.pi]])
	disc, radius = f["disc"], f["radius"]
	# the clamp's face, pierced by the barrels, and the sleeve behind it
	profile = [(disc, radius * 0.94), (disc + 0.18, radius), (disc + 1.5, radius), (disc + 1.55, radius * 0.965), (disc + f["sleeve"], radius * 0.965), (disc + f["sleeve"] + 0.5, radius * 0.99), (f["deep"], radius * 0.99)]
	m.loft(node, "gun.sleeve", [ring(s, r) for s, r in profile], "gun", closed=True)
	m.cap(node, "gun.face", ring(disc, radius * 0.94), "gun", (disc + 10, *AXIS[1:]))
	for i in range(7):
		t = 2 * np.pi * i / 7
		middle = AXIS + [0, f["circle"] * np.sin(t), f["circle"] * np.cos(t)]
		a = np.linspace(0, 2 * np.pi, 20, endpoint=False)
		round_ = lambda s, r: np.column_stack([np.full(20, s), middle[1] + r * np.sin(a), middle[2] + r * np.cos(a)])
		b, o = f["bore"] / 2, f["barrel"] / 2
		m.loft(node, "gun.barrel", [round_(s, r) for s, r in ((disc + 0.4, o), (f["muzzle"] + 0.1, o), (f["muzzle"], o - 0.08), (f["muzzle"], b + 0.03))], "gun", closed=True, copy=i, inside=middle + [8.0, 0, 0])
		m.loft(node, "gun.bore", [round_(s, r) for s, r in ((f["muzzle"], b + 0.03), (f["muzzle"] + 0.1, b), (f["muzzle"] + 6, b))], "dark", closed=True, inward=True, copy=i)
		m.cap(node, "gun.bore.end", round_(f["muzzle"] + 6, b), "dark", middle + [12, 0, 0], copy=i)
		# three slots along the sleeve between each two barrels
		for j in range(3):
			q = t + np.pi / 7
			s0 = disc + 2.6 + j * f["pitch"]
			u = np.linspace(0, 2 * np.pi, 12, endpoint=False)
			s, w = s0 + 0.78 * np.cos(u), 0.42 * np.sin(u)
			r = radius * 0.965 + 0.03
			oval = np.column_stack([s, AXIS[1] + r * np.sin(q + w / r), AXIS[2] + r * np.cos(q + w / r)])
			m.cap(node, "gun.slot", oval, "dark", AXIS + [s0 - AXIS[0], 0, 0], copy=3 * i + j)
	hub = [(disc + 0.05, 0.86), (disc - 0.25, 0.86), (disc - 0.25, 0.58), (disc - 0.75, 0.55), (disc - 0.8, 0.1)]
	m.loft(node, "gun.hub", [ring(s, r, 6) for s, r in hub], "gun", closed=True, inside=(disc + 5, *AXIS[1:]), smooth=False)
	m.cap(node, "gun.hub.end", ring(disc - 0.8, 0.1, 6), "gun", (disc + 5, *AXIS[1:]))
	# the hole's dark walls, from the housing's front back
	m.loft("airframe", "gun.hole", [ring(s, f["hole"]) for s in np.linspace(f["front"], f["deep"], 6)], "dark", closed=True, inward=True)
	m.cap("airframe", "gun.hole.back", ring(f["deep"] - 0.05, f["hole"]), "dark", (f["deep"] + 20, *AXIS[1:]))
	housing(m), scoop(m)


def outline(s, k=1.0, count=60):
	"""The casing across: round below, and drawn in above the flanges to the neck that runs up into the nose. k draws it in all round."""
	h = FACTS["housing"]
	a = np.linspace(0, 2 * np.pi, count, endpoint=False)          # from the top, round by starboard
	z, w = np.array(h["neck"], float).T
	run = np.concatenate([[0], np.cumsum(np.hypot(np.diff(z), np.diff(w)))])
	up = 1 - np.abs((a + np.pi) % (2 * np.pi) - np.pi) / (np.pi / 2)            # 1 at the top, 0 at the flanges
	over = up >= 0
	along = np.clip(up, 0, 1) * run[-1]
	high = np.where(over, np.interp(along, run, z), h["deep"] * np.cos(a))
	wide = np.where(over, np.interp(along, run, w) * np.sign(np.sin(a)) * (np.abs(np.sin(a)) > 1e-9), h["half"] * np.sin(a))
	return np.column_stack([np.full(count, s), AXIS[1] + k * wide, AXIS[2] + np.where(high > 5, high, k * high)])


def housing(m):
	"""The casing that carries the barrels out from under the nose: its front a flat collar about the sleeve, a flange each side."""
	f, h = FACTS, FACTS["housing"]
	s = np.concatenate([[h["from"] + 0.12], np.linspace(h["from"] + 0.6, h["to"], 12)])
	m.loft("airframe", "gun.housing", np.array([outline(v) for v in s]), "paint", closed=True)
	front = outline(h["from"], 0.98)
	way = front - [h["from"], *AXIS[1:]]          # each of the hole's corners on the line out to the casing's own, or the face folds over itself up the neck
	hole = [h["from"], *AXIS[1:]] + way * (f["hole"] / np.linalg.norm(way, axis=1))[:, None]
	m.loft("airframe", "gun.lip", np.array([outline(s[0]), front, hole]), "paint", closed=True, inside=(h["to"], *AXIS[1:]), smooth=False)
	end = outline(h["to"])
	rim = [end, *(AXIS * [0, 1, 1] + [h["to"], 0, 0] + (end - [h["to"], *AXIS[1:]]) * [1, k, k] + [d, 0, 0] for d, k in ((0.12, 0.985), (0, 0.95), (-2.5, 0.94)))]
	m.loft("airframe", "gun.housing.end", np.array(rim), lambda i, j: "dark" if i == 2 else "paint", closed=True, inside=(h["to"] - 1.2, *AXIS[1:]), smooth=False)
	m.cap("airframe", "gun.housing.back", rim[-1], "dark", (h["from"], *AXIS[1:]))
	for i, side in enumerate((1, -1)):       # the flange each side, where the nose's skin is screwed to it
		y = AXIS[1] + side * h["half"]
		m.box("airframe", "gun.flange", ((h["from"] + h["flange"]) / 2, y + side * 0.2, AXIS[2] + 0.4), ((h["flange"] - h["from"]) / 2, 0.45, 0.1), "paint", copy=i)


def scoop(m):
	"""The box under the housing's rear, open ahead, that dies away into the belly behind."""
	f = FACTS["scoop"]
	skin = airframe.Skin("body").half(np.array([f["to"]], float))[0]
	side = abs(f["middle"]) + f["half"][-1][1] - f["corner"] / 2      # where the belly has curved up furthest over its floor
	belly = float(np.interp(side, skin[:8, 0], skin[:8, 1]))
	low = airframe.curved(np.array(f["low"] + [[f["to"], belly + 0.15]], float))       # its end sinks into the belly
	broad = airframe.curved(np.array(f["half"], float))
	t = np.linspace(0, np.pi / 2, 7)

	cut, back = f["cut"], f["cut"]["radius"]

	def u(s, k):
		w, r, z = float(broad(s)) - k, f["corner"] - k * 0.6, float(low(s)) + k
		right = np.column_stack([w - r + r * np.sin(t), z + r - r * np.cos(t)])
		wall = np.array([[w, z + cut["height"] - k + back * v] for v in (0, 0.25, 0.45, 0.62, 0.77, 0.88, 0.95, 0.99, 1)])
		half = np.vstack([[0, z], [w * 0.4, z], right, wall, [w, 78.0]])
		whole = np.vstack([half[::-1], half[1:] * [-1, 1]])
		# the mouth is cut back in a quarter circle above its floor, the rest drawn after it
		rise = np.clip((whole[:, 1] - z + k - cut["height"]) / back, 0, 1)
		ahead = back * (1 - np.sqrt(1 - rise ** 2)) * (f["to"] - s) / (f["to"] - f["from"])
		return np.column_stack([s - ahead, f["middle"] + whole[:, 0], whole[:, 1]])
	s = np.linspace(f["from"], f["to"], 24)
	inside = (180, f["middle"], 76)
	m.loft("airframe", "gun.scoop", np.array([u(v, 0) for v in s]), "paint", inside=inside)
	rim, panel, high = f["door"]["rim"], f["door"]["panel"], f["door"]["high"]       # the raised frame of its door, and the dark panel in it

	def floor(q, lift):
		# Places [FS, BL] on the trough's underside, round its corner too, some way below it
		r = f["corner"]
		off = np.clip(np.abs(q[..., 1] - f["middle"]) - (broad(q[..., 0]) - r), 0, r * 0.95)
		return np.concatenate([q, (low(q[..., 0]) + r - np.sqrt(r * r - off * off) - lift)[..., None]], -1)

	def around(s0, s1, y0, y1, lift):
		p = np.array([(s0, y0), (s1, y0), (s1, y1), (s0, y1)], float)
		q = np.vstack([p[i] + (p[(i + 1) % 4] - p[i]) * np.linspace(0, 1, 7)[:-1, None] for i in range(4)])
		return floor(q, lift)
	pull = np.array([0.1, -0.1, -0.1, 0.1])
	m.loft("airframe", "gun.scoop.door", np.array([around(*rim, -0.1), around(*rim, high * 0.6), around(*(rim + pull), high), around(*(panel - pull), high), around(*panel, high * 0.6), around(*panel, -0.1)]), "paint", closed=True, facing=(0, 0, -1), smooth=False)
	m.loft("airframe", "gun.scoop.window", floor(np.stack(np.meshgrid(np.linspace(*panel[:2], 7), np.linspace(*panel[2:], 13), indexing="ij"), -1), 0.12), "black", facing=(0, 0, -1), smooth=False)
	deep = np.linspace(f["from"], f["back"], 6)
	m.loft("airframe", "gun.scoop.inside", np.array([u(v, 0.3) for v in deep]), "gap", inside=inside, inward=True)
	m.loft("airframe", "gun.scoop.lip", np.array([u(s[0], 0), u(s[0], 0.3)]), "paint", facing=(-1, 0, 0), smooth=False)
	m.cap("airframe", "gun.scoop.back", u(f["back"] - 0.05, 0.3), "dark", (f["back"] + 20, *inside[1:]))
