# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's ejection seat, the Martin-Baker US16E (interior.json `seat`, facts.json `cockpit.seat`): headbox, parachute container, gun
# tubes, back and thigh cushions, harness, firing handle, arming handle, the left side's boxes. Its places are the seat's own: inches
# ahead of the corner where its back meets its pan, to port, and up along its rails. numpy only.
import json, os

import numpy as np

import cockpit
from forms import banded, buckle, creased, eased, eased_rows, flat_pad, oval, pad, piped, rivets, sheet, smooth, striped, webbing
from kit import Face, circle, inset, rectangle, rounded
from solids import beam, box, rings, round_, tube, unit

K = cockpit.K["seat"]
NODE = "seat_bucket"
_a = np.radians(K["lean"])
FORE, PORT, UP = np.array([-np.cos(_a), 0, np.sin(_a)]), np.array([0, 1.0, 0]), np.array([np.sin(_a), 0, np.cos(_a)])
CORNER = np.array([K["corner"][0], 0, K["corner"][1]], float)


def way(p):
	return np.asarray(p, float) @ np.array([FORE, PORT, UP])


def at(p):
	return CORNER + way(p)


def side(y, f=0.0, u=0.0):
	# A face looking to port or starboard, by the sign of y: its across runs forward to starboard and aft to port
	return Face(at((f, y, u)), FORE if y < 0 else -FORE, UP)


def slab(m, node, outline, y0, y1, finish, bevel=0.06):
	# A plate standing fore and aft: an outline of (fore, up) between two places out
	low, high = sorted((y0, y1))
	face = Face(at((0, 0, 0)), FORE, UP)        # it looks to starboard
	m.solid_through(node, face, outline, -high, -low, finish, bevel)


def tab(m, node, middle, along, over, long, wide, thick, finish, bevel=0.04):
	# A small block by its middle and ways, in the seat's own places
	a, n = unit(way(along)), unit(way(over))
	m.put(node, box(at(middle), a, unit(np.cross(n, a)), (long, wide, thick), bevel), finish)


def holed(outline, *holes):
	# An outline with holes in it as one line, joined by slits too thin to see
	q = np.asarray(outline, float)
	turned = lambda p: np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]) > 0
	q = q if turned(q) else q[::-1]
	for h in holes:
		h = np.asarray(h, float)
		h = h[::-1] if turned(h) else h
		d = np.linalg.norm(q[:, None] - h[None], axis=2)
		i, j = np.unravel_index(d.argmin(), d.shape)
		gap = unit(np.array([(h[j] - q[i])[1], -(h[j] - q[i])[0]])) * 5e-4        # the way back runs beside the way in, on the side away from the plate: on the other the line crosses itself and faces are cut across the hole
		ring = np.roll(h, -j, 0)
		q = np.concatenate([q[: i + 1] + 0.0, ring, [ring[0] + gap], [q[i] + gap], q[i + 1 :]])
	return q


def arched(m, words, face, radius, height, middle, node, top=True, out=0.0):
	# Lettering round an arc: middle, where its middle stands in degrees clockwise from up
	step = height * 1.02 / radius
	for k, c in enumerate(words):
		if c != " ":
			a = np.radians(middle) + (k - (len(words) - 1) / 2) * step * (1 if top else -1)
			m.text(c, face, radius * np.sin(a), radius * np.cos(a), height, node, turn=np.degrees(a) + (0 if top else 180), group="placard", out=out)


# --- the headbox and what stands behind it ------------------------------------------------
def headbox(m, d):
	u = np.concatenate([np.linspace(19.2, 21.5, 9), np.linspace(22.1, 31.6, 17), np.linspace(31.9, 33.0, 6)])
	wide, front = eased(d["wing"]["wide"], u)[:, 0], eased(d["wing"]["front"], u)[:, 0]
	for sign in (1, -1):        # the stuffed wings either side, each with its seam
		rows = []
		for k, w, f in zip(u, wide, front):
			inner, back = 3.0, -1.7
			q = oval((w - inner) / 2, (f - back) / 2, 2.7, 44, ((w + inner) / 2, (f + back) / 2))
			ahead = np.clip((q[:, 1] - (f + back) / 2) / ((f - back) / 2), 0, 1)
			seam = 3.6 + (w - 3.6) * 0.52
			q[:, 1] -= 0.16 * np.exp(-(((q[:, 0] - seam) / 0.17) ** 2)) * ahead
			q[:, 1] += 0.07 * creased(q[:, 0], np.full(len(q), k), 1.0 + sign) * ahead
			q[:, 0] += 0.06 * creased(q[:, 1], np.full(len(q), k), 2.0 + sign)
			rows.append(at(np.stack([q[:, 1], q[:, 0] * sign, np.full(len(q), k)], 1)))
		m.put(NODE, rings(rows), "waffle")
	# the broad pad between them, its flap over the lower edge, its collar round the hood
	u = np.concatenate([np.linspace(19.1, 20.6, 7), np.linspace(21.2, 31.4, 14), np.linspace(31.8, 35.0, 12)])
	wide, front = eased(d["pad"]["wide"], u)[:, 0], eased(d["pad"]["front"], u)[:, 0]
	rows = []
	for k, w, f in zip(u, wide, front):
		back = 0.4
		q = oval(w, (f - back) / 2, 5.0, 56, (0.0, (f + back) / 2))
		ahead = np.clip((q[:, 1] - (f + back) / 2) / ((f - back) / 2), 0, 1)
		q[:, 1] += (0.05 * creased(q[:, 0] * 0.8, np.full(len(q), k), 4.0) + 0.12 * (1 - (q[:, 0] / w) ** 2)) * ahead * min((k - 19.0) / 2, 1)
		q[:, 1] -= 0.09 * np.exp(-(((k - 32.0) / 0.12) ** 2)) * ahead        # the collar's seam
		rows.append(at(np.stack([q[:, 1], q[:, 0], np.full(len(q), k)], 1)))
	m.put(NODE, rings(rows), "waffle")
	for sign in (1, -1):        # the flap's piped edges, standing over the slits
		edge = [(float(eased(d["pad"]["front"], [k])[0, 0]) - 0.25, sign * (float(eased(d["pad"]["wide"], [k])[0, 0]) + 0.02), k) for k in np.linspace(20.2, 31.6, 12)]
		piped(m, NODE, at(edge), 0.1, "cloth", 8)
	hood = rounded([(4.15, 33.4), (4.05, 35.1), (3.7, 35.45), (0.6, 36.0), (0.2, 35.7), (0.0, 33.0)], 0.25)
	slab(m, NODE, hood, -2.55, 2.55, "carbon", 0.16)
	face = Face(at((2.1, 0, 35.74)), -PORT, FORE - UP * 0.177)        # the white bars on its top
	m.solid(NODE, face, rounded(rectangle(4.4, 2.2), 0.15), -0.05, 0.03, "white", 0.01)
	m.hazard(NODE, face, rectangle(4.2, 2.0), 0.034, 0.62, 45, ("carbon", "white"))


def container(m, d):
	# The parachute's container behind the headbox: its box, its lid with two cross straps, the tray it stands in, its placards
	w = d["half"]
	slab(m, NODE, rounded(d["box"], 0.35), -w, w, "satin", 0.18)
	lid = np.array(d["lid"], float)
	along = unit(lid[1] - lid[0])
	out = np.array([along[1], -along[0]])
	slab(m, NODE, rounded([lid[0] - along * 0.3, lid[1] + along * 0.25, lid[1] + along * 0.25 + out * 0.32, lid[0] - along * 0.3 + out * 0.32], 0.1), -w - 0.22, w + 0.22, "satin", 0.08)
	for y in (-3.9, 3.9):        # straps across the lid, a toggle at each end
		a, b = lid[0] + along * 0.4 + out * 0.42, lid[1] - along * 0.1 + out * 0.42
		m.put(NODE, beam(at((a[0], y, a[1])), at((b[0], y, b[1])), PORT, [(0, 0.95, 0.22), (0.12, 0.7, 0.22), (0.88, 0.7, 0.22), (1, 1.1, 0.3)], 0.07), "satin")
		for t in (0.05, 0.95):
			p = a + (b - a) * t + out * 0.1
			m.put(NODE, round_(at((p[0], y, p[1])), way((out[0], 0, out[1])), [(0, 0.2), (0.12, 0.2), (0.18, 0.12)], 12), "steel")
	slab(m, NODE, d["tray"], -w - 0.35, w + 0.35, "satin", 0.08)
	low, high = np.array(d["tray"][1], float), np.array(d["tray"][2], float)
	for sign in (1, -1):
		y = sign * (w + 0.37)
		for t in np.linspace(0.08, 0.92, 7):        # ribs up the tray's side
			p = low + (high - low) * t
			tab(m, NODE, (p[0] - 0.15, y, p[1] + 0.75), (0, 0, 1), (0, sign, 0), 1.3, 0.12, 0.2, "satin", 0.03)
		m.region = "trim"
		q = np.array(d["box"], float)
		middle = q.mean(0)
		for a, b in zip(q, np.roll(q, -1, 0)):        # rivets inside the box's edges
			a, b = a + (middle - a) * 0.09, b + (middle - b) * 0.09
			for t in np.linspace(0.06, 0.94, max(int(np.linalg.norm(b - a) / 1.5), 2)):
				p = a + (b - a) * t
				rivets(m, NODE, [at((p[0], sign * w, p[1]))], PORT * sign, 0.085)
		m.region = "seat"
		run = np.array([-0.906, -0.423]) * sign        # down and aft to port, read up and forward to starboard
		face = Face(at((d["placard"][0], sign * (w + 0.012), d["placard"][1])), way((run[0], 0, run[1])), way((-0.423, 0, 0.906)))
		m.flat(NODE, face, rounded(rectangle(4.0, 1.4), 0.08), 0.0, "red")
		m.hazard(NODE, face, rectangle(2.5, 0.52) + [0.05, 0.36], 0.008, 0.62)
		m.text("DANGER", face, 0.05, -0.24, 0.4, NODE, group="placard", out=0.012)
		m.text("DO\nNOT\nPULL", face, -1.62, 0.1, 0.17, NODE, group="placard", out=0.012)
		m.text("HANDLE", face, 1.65, 0.1, 0.15, NODE, turn=90, group="placard", out=0.012)


def rails(m, d):
	# What the seat rides up: two gun tubes, the beams between them, the rods beside the headbox, the oxygen bottle, the pipes down its back
	f, y, r = d["tube"]
	for sign in (1, -1):
		m.put(NODE, tube(at((f, y * sign, -16.5)), at((f, y * sign, 27.0)), r, n=28, bevel=0.15), "satin")
		for low, high, more in ((-16.5, -14.2, 0.28), (-6.0, -5.2, 0.16), (3.0, 3.6, 0.14), (11.0, 11.6, 0.14), (16.6, 21.4, 0.3), (24.6, 27.2, 0.3)):
			m.put(NODE, tube(at((f, y * sign, low)), at((f, y * sign, high)), r + more, n=28, bevel=0.1), "black")
		m.put(NODE, tube(at((-9.6, 7.9 * sign, 17.2)), at((-9.6, 7.9 * sign, 21.4)), 0.78, n=20, bevel=0.12), "satin")
		tab(m, NODE, (-7.8, 7.6 * sign, 19.3), (1, 0, 0), (0, 1, 0), 3.8, 2.6, 1.2, "satin", 0.15)
		tab(m, NODE, (-7.0, 8.45 * sign, 18.6), (1, 0, 0), (0, 1, 0), 0.7, 0.9, 0.12, "tan", 0.02)        # the pale inspection plates
		tab(m, NODE, (f, (y + r + 0.05) * sign, 6.5), (1, 0, 0), (0, 1, 0), 0.7, 0.9, 0.08, "tan", 0.02)
		# the rod beside the headbox, in its bracket, a horn behind it
		b, t = np.array(d["rod"][0], float), np.array(d["rod"][1], float)
		o = lambda p: at((p[0], p[1] * sign, p[2]))
		m.put(NODE, round_(o(b), o(t) - o(b), [(0, 0.27), (0.5, 0.27), (0.55, 0.2), (4.75, 0.2), (4.8, 0.14), (5.0, 0.16), (5.12, 0.16), (5.3, 0.05)], 16), "steel")
		tab(m, NODE, (b[0] - 0.3, b[1] * sign, b[2] - 0.45), (1, 0, 0), (0, 0, 1), 1.8, 0.75, 1.0, "satin", 0.12)
		m.put(NODE, round_(at((-4.6, 8.3 * sign, 28.0)), way((-0.35, 0.0, 1)), [(0, 0.5), (0.9, 0.5), (1.1, 0.32), (2.2, 0.14)], 14), "satin")
		tab(m, NODE, (-3.6, 8.2 * sign, 27.6), (1, 0, 0), (0, 1, 0), 4.4, 1.5, 0.7, "satin", 0.12)
		for k in (0, 1):        # the yellow pair on the bracket
			tab(m, NODE, (-5.7 - 0.55 * k, 8.75 * sign, 26.6), (0, 0, 1), (0, 1, 0), 0.9, 0.16, 0.2, "yellow", 0.03)
		# the restraint's strap beside the headbox, hung from a plate
		slab(m, NODE, rounded([(-2.7, 31.6), (-1.6, 32.7), (-0.5, 32.4), (-0.4, 31.7), (-1.0, 31.0), (-1.1, 28.6), (-2.9, 28.2)], 0.2), 9.12 * sign, 9.28 * sign, "satin", 0.03)
		webbing(m, NODE, at([(-2.0, 9.3 * sign, 28.9), (-2.05, 9.4 * sign, 25.0), (-2.2, 9.3 * sign, 20.0), (-2.2, 8.9 * sign, 17.0), (-1.2, 8.3 * sign, 15.9), (0.0, 7.4 * sign, 16.6)]), 1.45, "webbing", PORT * sign, stitched="stitch")
	for low, high, fore, aft in ((17.4, 21.0, -3.6, -8.4), (24.9, 27.0, -2.6, -8.0), (4.0, 6.0, -4.4, -7.4)):        # the beams
		slab(m, NODE, rounded([(fore, low), (fore, high), (aft, high), (aft, low)], 0.3), -y, y, "satin", 0.15)
	slab(m, NODE, rounded([(-1.0, 3.0), (-1.4, 33.0), (-2.6, 33.0), (-2.6, 3.0)], 0.2), -7.2, 7.2, "black", 0.1)        # the back's own plate
	# the bottle on its clamp, starboard, and its pipe
	c = np.array(d["bottle"], float)
	a = np.linspace(-np.pi / 2, np.pi / 2, 15)
	m.put(NODE, round_(at(c), UP, [(2.2 * np.sin(k), 2.2 * np.cos(k)) for k in a], 28), "green")
	m.put(NODE, tube(at(c + [0, 0, -3.0]), at(c + [0, 0, -1.9]), 0.55, n=14, bevel=0.08), "metal")
	piped(m, NODE, at([c + [0, 0, -2.6], c + [1.6, 0.2, -3.0], c + [2.6, 0.2, 0.4], (-6.4, c[1] - 1.6, 21.8)]), 0.16, "satin", 8)
	for k, (y0, wide) in enumerate(((6.9, 0.27), (7.5, 0.2), (-7.0, 0.24), (-7.7, 0.18), (6.3, 0.16))):        # the pipes and cables down the back
		line = piped(m, NODE, at([(-8.3, y0, 17.6), (-8.7, y0 * 1.02, 12), (-8.4, y0 * 1.0, 4), (-8.8, y0 * 1.02, -4), (-8.5, y0, -13)]), wide, "rubber", 10)
		banded(m, NODE, line, wide, [(0.18 + 0.07 * k, 0.55, wide * 1.12, "yellow"), (0.42 + 0.05 * k, 1.1, wide * 1.7, "bronze"), (0.47 + 0.05 * k, 0.3, wide * 1.8, "blue")])


# --- the pan, the cushions, the harness ---------------------------------------------------
def structure(m, d):
	# The side plates and their ribs, the carbon shell the back cushion lies in, the pan under the thighs and the leg pads
	for sign in (1, -1):
		y = 8.2 * sign
		q = rounded(d["plate"], 0.4)
		slab(m, NODE, q, y - 0.12 * sign, y + 0.12 * sign, "black", 0.04)
		ridge = lambda a, b, w=0.32: m.put(NODE, beam(at((a[0], y + 0.18 * sign, a[1])), at((b[0], y + 0.18 * sign, b[1])), way((b[1] - a[1], 0, a[0] - b[0])), [(0, w, 0.16), (1, w, 0.16)], 0.05), "black")
		p = np.array(d["plate"], float)
		for a, b in zip(p, np.roll(p, -1, 0)):
			ridge(a, b, 0.4)
		for a, b in (((0.4, -0.8), (4.8, -8.8)), ((5.2, -2.0), (1.6, -8.8)), ((5.4, -2.0), (10.6, -9.2)), ((11.2, -3.4), (5.8, -9.0)), ((5.2, -1.8), (5.2, -9.6)), ((-2.4, 6.0), (0.4, 0.6)), ((-5.8, 4.0), (-2.6, 9.6))):
			ridge(a, b)
		m.region = "trim"
		places = [a + (b - a) * t for a, b in zip(p, np.roll(p, -1, 0)) for t in np.linspace(0.08, 0.92, max(int(np.linalg.norm(b - a) / 1.6), 2))]
		rivets(m, NODE, [at((a[0], y + 0.27 * sign, a[1])) for a in places], PORT * sign, 0.09)
		m.region = "seat"
	slab(m, NODE, rounded([(-0.9, -9.0), (-0.9, 5.0), (0.3, 5.0), (0.3, -3.0), (3.0, -4.0), (3.0, -9.0)], 0.2), -7.95, 7.95, "black", 0.08)        # behind the cushions, down to the pan
	slab(m, NODE, smooth(d["ear"], 110, True), 8.02, 8.3, "satin", 0.05)        # the port plate's front, round the cushion's corner
	u = np.linspace(-1.6, 19.0, 30)
	wide, lobe = eased(d["shell"]["wide"], u)[:, 0], eased(d["shell"]["lobe"], u)[:, 0]
	rows = []
	for k, w, f in zip(u, wide, lobe):
		a = np.linspace(np.pi, 0, 11)
		roll = np.stack([w - 0.85 + 0.85 * np.cos(a), f - 0.75 + 0.75 * np.sin(a)], 1)[::-1]        # from the outer side over the lobe to the inner
		half = np.concatenate([[(w - 0.05, -1.1)], roll, [(w - 2.0, 0.35), (3.0, 0.3)]])
		line = np.concatenate([half, (half * [-1, 1])[::-1]])
		rows.append(at(np.stack([line[:, 1], line[:, 0], np.full(len(line), k)], 1)))
	m.put(NODE, rings(rows), "carbon")
	b = d["back"]
	flat_pad(m, NODE, at((0.5, 0, (b["low"] + b["high"]) / 2)), UP, FORE, b["high"] - b["low"], b["wide"], b["thick"], "waffle", round_=1.1, crown=0.25, uneven=0.07, seed=0.6, seams=[("b", -0.62, 0.22, 0.12), ("b", 0.62, 0.22, 0.12)])
	# the pan: a dark case under the cushions, its front beam with two pins and their marks
	m.put(NODE, rings([[at((f, y * w, u_)) for y, u_ in ((-1, low), (1, low), (1, high), (-1, high))] for f, w, low, high in ((-1.0, 7.9, -8.5, -2.6), (10.0, 7.9, -10.0, -3.6), (14.4, 7.8, -7.5, -3.4), (16.1, 7.7, -6.0, -3.8))]), "black")
	slab(m, NODE, rounded([(14.6, -3.7), (16.35, -3.9), (16.5, -5.6), (14.6, -5.6)], 0.15), -7.75, 7.75, "satin", 0.08)
	front = Face(at((16.44, 0, -4.75)), PORT, UP - FORE * 0.09)
	for x in (-4.7, 4.7):
		m.turned(NODE, front, x, 0.1, [(0.2, -0.05), (0.2, 0.06), (0.14, 0.12), (0.05, 0.13)], "metal", 14)
		m.flat(NODE, front, rectangle(0.48, 0.09) + [x + (0.55 if x > 0 else -0.55), 0.1], 0.012, "white")
	c = d["thigh"]
	line = smooth(np.array(c["line"], float), 60)
	turn = np.gradient(line, axis=0)
	turn /= np.linalg.norm(turn, axis=1)[:, None]
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
	along /= along[-1]
	length = float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum())
	pick = lambda g, a: np.stack([np.interp((a + 1) / 2, along, g[:, k]) for k in range(2)], -1)
	for sign in (1, -1):
		def base(a, b):
			q = pick(line, a)
			return at(np.stack([q[..., 0], sign * c["middle"] + b * c["wide"] / 2, q[..., 1]], -1))

		def over(a, b):
			t = pick(turn, a)
			n = np.stack([-t[..., 1], np.zeros(a.shape), t[..., 0]], -1)
			return way(n / np.linalg.norm(n, axis=-1, keepdims=True))
		pad(m, NODE, base, over, (length, c["wide"]), c["thick"], "waffle", round_=1.35, crown=0.22, uneven=0.06, seed=1.7 + sign, seams=[("a", 0.34, 0.2, 0.07)])
		slab(m, NODE, rounded([(1.0, -3.0), (13.6, -2.2), (15.6, -3.4), (15.8, -4.4), (1.0, -4.6)], 0.5), sign * (c["middle"] - c["wide"] / 2 + 0.12), sign * (c["middle"] + c["wide"] / 2 - 0.12), "cloth", 0.1)
		# the calf's pad below the front beam, creased down its middle
		q = np.array(d["calf"], float)
		k = smooth(q, 24)
		t = np.gradient(k, axis=0)
		t /= np.linalg.norm(t, axis=1)[:, None]
		s_ = np.linspace(0, 1, 24)
		mix = lambda g, a: np.stack([np.interp((a + 1) / 2, s_, g[:, i]) for i in range(2)], -1)
		pad(m, NODE, lambda a, b: at(np.stack([mix(k, a)[..., 0], sign * 4.6 + b * 2.95, mix(k, a)[..., 1]], -1)), lambda a, b: way(np.stack([-mix(t, a)[..., 1], np.zeros(a.shape), mix(t, a)[..., 0]], -1)), (8.0, 5.9), 0.75, "foam", round_=0.5, crown=0.1, uneven=0.02, seed=sign, seams=[("b", 0.05, 0.25, 0.25)])


def harness(m, d):
	# The harness as it lies in an empty seat: straps from under the headbox to the release box on the cushions, lap straps, the pair
	# between the thighs, the leg cords
	for sign in (1, -1):
		o = lambda *p: at([(f, y * sign, u) for f, y, u in p])
		webbing(m, NODE, o((0.6, 2.5, 21.0), (1.5, 2.9, 19.4), (2.3, 3.2, 18.3)), 0.8, "lilac", FORE, stitched="stitch")
		face = Face(at((2.5, 3.25 * sign, 18.0)), PORT, UP - FORE * 0.3)
		m.frame(NODE, face, rounded(rectangle(1.6, 1.3), 0.3), rounded(rectangle(1.0, 0.5), 0.3), -0.06, 0.12, "satin", -0.06, 0.03)
		webbing(m, NODE, o((1.6, 3.7, 19.0), (2.35, 4.3, 17.0), (2.5, 4.95, 13.5), (2.4, 5.1, 9.6)), 2.3, "cloth", FORE, 0.14, stitched="stitch")
		p, s, f = webbing(m, NODE, o((1.7, 3.2, 19.3), (2.95, 3.4, 17.6), (2.95, 3.9, 14.6), (2.65, 3.95, 11.0), (2.7, 3.4, 7.4), (3.3, 2.5, 4.2), (4.3, 1.75, 1.2), (4.9, 1.2, -0.1)), 1.75, "webbing", FORE + UP * 0.25, 0.09, 56, "stitch")
		k = 17
		buckle(m, NODE, Face(p[k] + f[k] * 0.06, PORT, p[k - 2] - p[k + 2]), 2.05, 1.55, "satin", "black")
		for j in (30, 38):        # the doubled, sewn ends
			run = p[j : j + 5]
			m.put(NODE, rings(np.stack([run + s[j : j + 5] * 0.86 + f[j : j + 5] * 0.13, run - s[j : j + 5] * 0.86 + f[j : j + 5] * 0.13, run - s[j : j + 5] * 0.86, run + s[j : j + 5] * 0.86], 1)), "webbing")
		webbing(m, NODE, o((2.95, 3.95, 13.6), (3.7, 4.5, 11.4), (3.6, 5.2, 8.0), (2.9, 5.0, 6.2), (2.7, 4.3, 7.6)), 1.6, "webbing", FORE)        # its loose end, looped back
		tab(m, NODE, (4.95, 1.05 * sign, -0.2), (0.5, -0.55 * sign, -0.7), (0.6, 0, 0.8), 1.3, 1.5, 0.12, "steel", 0.04)
		# the lap strap from its anchor at the hip
		tab(m, NODE, (1.7, 7.35 * sign, 0.4), (1, 0, 0.1), (0, 1, 0), 2.6, 1.9, 0.9, "satin", 0.12)
		m.put(NODE, round_(at((2.6, 6.95 * sign, 1.3)), way((0.2, 0, 1)), [(0, 0.34), (0.5, 0.34), (0.6, 0.26)], 14), "black")
		p, s, f = webbing(m, NODE, o((1.8, 6.9, 0.7), (3.2, 6.2, 0.3), (5.0, 4.6, -0.15), (5.9, 2.7, -0.35), (5.5, 1.2, -0.2)), 1.75, "webbing", UP + FORE * 0.2, 0.09, 30, "stitch")
		along = unit(p[6] - p[10])
		across = unit(np.cross(along, f[8]))
		face = Face(p[8] + f[8] * 0.06, across, along)
		buckle(m, NODE, face if face.normal @ f[8] > 0 else Face(p[8] + f[8] * 0.06, -across, along), 2.0, 1.4, "satin", "black")
		webbing(m, NODE, o((5.9, 0.42, -0.6), (7.6, 0.5, -1.5), (10.5, 0.5, -2.6), (12.4, 0.45, -3.1)), 0.85, "webbing", UP, 0.08, stitched="stitch")
		# the leg's cord over the cushion's front and down to its ring, and the tab beside the handle
		webbing(m, NODE, o((16.5, 7.1, -4.6), (17.0, 6.6, -5.4), (17.5, 5.6, -7.4), (17.75, 4.4, -9.0), (17.8, 3.2, -9.3), (17.75, 2.2, -8.2), (17.5, 1.5, -6.6), (17.0, 1.2, -5.0)), 0.45, "cord", FORE + UP * 0.1, 0.07, 60)
		webbing(m, NODE, o((12.6, 1.0, -1.7), (14.6, 1.02, -1.35), (16.4, 0.95, -2.0), (17.1, 0.92, -3.4), (17.25, 0.9, -5.2)), 0.95, "webbing", FORE + UP * 0.7, 0.08, stitched="stitch")
		webbing(m, NODE, o((17.2, 0.9, -4.9), (17.4, 0.9, -6.4), (17.35, 0.92, -8.6)), 1.25, "leather", FORE, 0.16, 8, "stitch")
	face = Face(at((5.35, 0, 0.1)), -PORT, FORE * 0.93 - UP * 0.36)        # the release box, facing up at the pilot
	m.turned(NODE, face, 0, 0, [(1.24, -0.5), (1.32, -0.35), (1.32, 0.1), (1.24, 0.24), (0.62, 0.26), (0.58, 0.2)], "satin", 40)
	m.solid(NODE, face, rounded(rectangle(1.5, 0.95) + [0, 1.35], 0.2), -0.42, 0.05, "satin", 0.06)
	m.turned(NODE, face, 0, 0, [(0.5, 0.18), (0.5, 0.3), (0.42, 0.36), (0.24, 0.36), (0.22, 0.3)], "black", 28)
	m.turned(NODE, face, 0, 0, [(0.2, 0.28), (0.2, 0.42), (0.12, 0.46), (0.07, 0.4)], "brass", 18)
	arched(m, "TURN TO AND RELEASE", face, 0.93, 0.17, 0, NODE, out=0.268)
	arched(m, "PUSH BUTTON", face, 0.93, 0.17, 180, NODE, False, out=0.268)
	for x in (-1, 1):
		piped(m, NODE, [face.at(x * 1.36, 0.5, -0.1), face.at(x * 1.55, -0.1, -0.05), face.at(x * 1.35, -0.8, -0.1), face.at(x * 0.9, -1.3, -0.2)], 0.055, "white", 6)


# --- what is worked --------------------------------------------------------------------------
def handles(m, d):
	# The firing handle: a cord loop between the thighs, wound yellow and black, standing in its housing
	fore = d["loop"]["fore"]
	base = at((fore, 0, -1.2))
	slab(m, NODE, rounded([(11.6, -1.9), (14.7, -1.75), (16.7, -2.8), (16.95, -4.2), (11.6, -4.4)], 0.3), -1.32, 1.32, "satin", 0.12)
	m.put(NODE, round_(at((fore, 0, -2.2)), UP, [(0, 0.95), (0.55, 0.95), (0.68, 0.8)], 24), "black")
	line = np.array(d["loop"]["line"], float)
	whole = np.concatenate([line, (line * [-1, 1])[::-1][1:]])
	path = smooth(at(np.stack([np.full(len(whole), fore), whole[:, 0], whole[:, 1]], 1)), 220)
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
	m.joint("seat_ejection", base, "slide", UP, [[0, 0], [1, 1.0]], parent=NODE, grip=(at((fore, 0, 2.9)), 1.6), positions=2)
	cut = d["loop"]["sleeve"]
	inside = (along > cut) & (along < along[-1] - cut)
	striped(m, "seat_ejection", path[inside], d["loop"]["radius"], 0.62)
	for part in (path[along <= cut + 0.1], path[along >= along[-1] - cut - 0.1]):
		piped(m, "seat_ejection", part, d["loop"]["radius"] * 1.22, "rubber", 14, len(part))
	for sign in (1, -1):
		m.put(NODE, round_(at((fore, sign * line[0, 0], -1.75)), UP, [(0, 0.42), (0.35, 0.42), (0.5, 0.34)], 16), "satin")
	# the arming handle at the pan's front corner, starboard: a plate with a finger ring that goes over forward from SAFE to ARMED on its pivot
	h = d["arming"]
	pivot, swing = np.array(h["pivot"], float), np.radians(h["swing"])
	y = -h["out"]
	turn = np.array([[np.cos(swing), np.sin(swing)], [-np.sin(swing), np.cos(swing)]])        # drawn as it flies, ARMED: over to the front
	set_ = lambda q: (np.asarray(q, float) @ turn)
	face = Face(at((pivot[0], y + 0.17, pivot[1])), FORE, UP)        # it looks to starboard; the pilot sees the other side
	inner = Face(at((pivot[0], y + 0.17, pivot[1])), -FORE, UP)
	seen = lambda q: np.asarray(q, float) * [-1, 1]        # places of (fore, up) on the side the pilot sees
	m.joint("seat_safety", at((pivot[0], y, pivot[1])), "rotate", PORT, [[0, -float(swing)], [1, 0]], parent=NODE, grip=(at((*[pivot[0] + set_(h["ring"])[:, 0].mean()], y, pivot[1] + set_(h["ring"])[:, 1].mean())), 1.0), positions=2, rest=1)
	node = "seat_safety"
	window, slot = rounded(h["window"], 0.1), evened_slot(h["slot"])
	m.solid_through(node, face, holed(inset(set_(rounded(h["plate"], 0.18)), 0.05), inset(set_(window), -0.04), inset(set_(slot), -0.04)), 0.02, 0.32, "satin")        # its edges lie under the frames round them
	line_ = set_(rounded(h["plate"], 0.18))
	m.frame(node, inner, seen(inset(line_, -0.012)), seen(inset(line_, 0.1)), -0.32, 0.0, "satin", -0.04, 0.035)        # its edge, rolled over
	arc = smooth(np.array(h["ring"], float), 26)
	normal = np.gradient(arc, axis=0)
	normal = np.stack([-normal[:, 1], normal[:, 0]], 1) / np.linalg.norm(normal, axis=1)[:, None]
	m.put(node, rings(np.stack([face.ring(set_(arc + normal * wide), deep) for wide, deep in ((0.36, 0.08), (0.34, 0.035), (0.29, 0.015), (-0.29, 0.015), (-0.34, 0.035), (-0.36, 0.08), (-0.36, 0.26), (-0.34, 0.305), (-0.29, 0.325), (0.29, 0.325), (0.34, 0.305), (0.36, 0.26))], 1)), "satin")
	catch = set_(rounded(h["catch"], 0.08))
	m.solid_through(node, face, catch, -0.05, 0.4, "metal", 0.05)
	m.region = "trim"
	rim = set_(evened_slot(h["slot"], 0.17))
	m.frame(node, inner, seen(rim), seen(set_(slot)), -0.02, 0.03, "white", -0.3, 0.012, "satin", 0.012)
	line_ = set_(rounded(h["window"], 0.1))
	m.frame(node, inner, seen(inset(line_, -0.1)), seen(line_), -0.02, 0.05, "black", -0.3, 0.025, lip=0.025)
	for q in h["screws"]:
		x = seen(set_([q]))[0]
		m.screw(node, inner, *x, 0.17, "metal")
	m.turned(node, inner, 0, 0, [(0.44, -0.02), (0.44, 0.075), (0.43, 0.1), (0.405, 0.12), (0.37, 0.13), (0.3, 0.125), (0.24, 0.1)], "steel", 40)
	m.turned(node, inner, 0, 0, [(0.2, 0.0), (0.2, 0.165), (0.185, 0.185), (0.16, 0.192)], "metal", 6)
	m.region = "seat"
	# the fixed plate behind it, the cards its window reads, and the label below
	fixed = Face(at((pivot[0], y - 0.1, pivot[1])), FORE, UP)
	back = Face(at((pivot[0], y - 0.1, pivot[1])), -FORE, UP)
	m.solid_through(NODE, fixed, rounded(h["card"], 0.1), 0.06, 0.26, "satin", 0.03)
	card = rounded(h["window"], 0.1)
	armed = set_(card)
	m.flat(NODE, back, seen(armed), -0.054, "yellow")
	m.text("ARMED", back, *(set_([np.mean(h["window"], 0)])[0] * [-1, 1]), 0.27, NODE, turn=h["lettering"] + h["swing"], group="stencil", out=-0.045)
	m.joint("seat_safety_card", back.middle, "slide", PORT, [[0, 0], [1, -0.13]], parent=NODE, flown=True, drive="cockpit.seat_safety", rest=1)        # drawn back into the plate as the handle leaves it
	m.solid("seat_safety_card", back, seen(card), -0.09, -0.05, "tan")
	m.text("SAFE", back, *(np.mean(h["window"], 0) * [-1, 1]), 0.36, "seat_safety_card", turn=h["lettering"], group="stencil", out=-0.04)
	m.flat(NODE, back, seen(h["label"]), -0.05, "teal")
	q = np.array(h["label"], float)
	m.text("EGRESS", back, *(q.mean(0) * [-1, 1]), 0.3, NODE, turn=h["reads"], group="placard", out=-0.04)
	# the seat's height switch in a box on the right rail
	edge = Face(at((7.6, -8.75, -0.85)), -PORT, FORE - UP * 0.25)
	m.solid(NODE, edge, rounded(rectangle(1.15, 2.6), 0.14), -1.3, 0.12, "satin", 0.06)
	m.toggle("seat_height", edge.moved(0, 0, 0.12), 0, 0, (-1, 0, 1), 1, 20, 0.8)
	fix_toggle(m)
	m.text("UP", edge, 0, 0.85, 0.15, NODE, group="placard", out=0.125)
	m.text("DOWN", edge, 0, -0.85, 0.13, NODE, group="placard", out=0.125)
	m.text("SEAT", edge, 0, 1.1, 0.13, NODE, group="placard", out=0.125)


def fix_toggle(m):
	# The kit's toggle stands on the cockpit: this one rides the seat, and springs back to its middle
	j = m.joints["seat_height"]
	j["parent"], j["keys"], j["how"] = NODE, [[k - 1, v] for k, v in j["keys"]], {"momentary": True}
	for k in range(len(m.nodes["fixed"]) - 1, -1, -1):        # its nut and collar, just laid
		if m.regions["fixed"][k] != "seat":
			break
		t, finish = m.nodes["fixed"].pop(k)
		m.regions["fixed"].pop(k)
		m.put(NODE, t, finish)


def evened_slot(slot, more=0.0, n=10):
	# A round-ended slot between two places, as an outline
	a, b, r = np.array(slot[0], float), np.array(slot[1], float), slot[2] + more
	u = unit(b - a)
	v = np.array([-u[1], u[0]])
	t = np.linspace(-np.pi / 2, np.pi / 2, n)
	return np.concatenate([[b + r * (np.cos(k) * u + np.sin(k) * v) for k in t], [a - r * (np.cos(k) * u + np.sin(k) * v) for k in t]])


def left(m, d):
	# The pan's left side: the case the pilot's hoses meet in, the backup oxygen's lever on its head, the arm and leg restraints' links
	slab(m, NODE, rounded([(-1.2, 3.5), (4.3, 1.7), (4.5, -5.4), (-1.2, -4.0)], 0.2), 8.35, 9.5, "satin", 0.07)
	slab(m, NODE, rounded([(4.6, 1.9), (9.3, 0.55), (9.6, -0.4), (8.6, -5.8), (4.6, -5.4)], 0.2), 8.2, 9.55, "satin", 0.07)
	top = Face(at((7.0, 8.85, 1.24)), -PORT, FORE * 0.96 - UP * 0.276)
	m.solid(NODE, top, rounded(rectangle(1.25, 4.2), 0.1), -0.05, 0.05, "black", 0.02)
	m.turned(NODE, top, 0, 0.5, [(0.3, 0.0), (0.3, 0.12), (0.16, 0.2), (0.11, 0.24), (0.11, 0.8)], "metal", 16)
	ball = np.linspace(-1.2, np.pi / 2, 10)
	m.put(NODE, round_(top.at(0, 0.5, 1.05), top.normal, [(0.34 * np.sin(k), 0.34 * np.cos(k)) for k in ball], 20), "green")
	m.text("BOS", top, 0, 1.35, 0.2, NODE, group="placard", out=0.055)
	m.text("ON", top, 0.05, -0.2, 0.16, NODE, group="placard", out=0.055)
	m.turned(NODE, top, 0.1, -1.2, [(0.22, 0), (0.22, 0.3), (0.16, 0.36), (0.05, 0.36)], "black", 14)
	m.text("MANUAL", top, 0, -0.72, 0.11, NODE, group="placard", out=0.055)
	flange = Face(at((9.75, 8.85, 1.25)), PORT, UP - FORE * 0.12)        # the drilled plate that keeps a knee off the lever
	behind = Face(at((9.6, 8.85, 1.25)), -PORT, UP - FORE * 0.12)
	edge = flange.ring(rounded(rectangle(1.45, 1.5), 0.2))
	m.band(NODE, [edge, edge + behind.middle - flange.middle], "satin", (flange.middle + behind.middle) / 2)
	for f in (flange, behind):
		m.flat(NODE, f, rounded(rectangle(1.45, 1.5), 0.2), 0, "satin")
		for x in np.linspace(-0.5, 0.5, 4):
			for v in np.linspace(-0.5, 0.5, 4):
				m.flat(NODE, f, circle(0.1, 10) + [x, v], 0.004, "dark")
	m.region = "trim"
	for a, v in ((-0.7, 2.9), (3.7, 1.3), (4.0, -4.9), (-0.7, -3.6), (5.1, 1.3), (8.8, 0.2), (8.2, -5.3), (5.1, -5.0)):
		rivets(m, NODE, [at((a, 9.55, v))], PORT, 0.1)
	m.region = "seat"
	# the hoses down the side plate into the case, each with its band and its coupling
	for f, y, r in ((0.2, 8.75, 0.42), (-1.7, 8.8, 0.36)):
		line = piped(m, NODE, at([(f - 1.6, y - 0.6, 17.6), (f - 0.3, y, 15.6), (f, y, 11.5), (f + 0.2, y, 7.2), (f + 0.5, y, 3.0)]), r, "hose", 14)
		banded(m, NODE, line, r, [(0.12, 1.1, r * 1.35, "rubber"), (0.3, 0.6, r * 1.06, "yellow"), (0.46, 0.35, r * 1.3, "black"), (0.62, 0.5, r * 1.06, "yellow"), (0.76, 1.6, r * 1.25, "rubber"), (0.88, 0.9, r * 1.6, "bronze"), (0.955, 0.4, r * 1.75, "blue")])
	line = piped(m, NODE, at([(-1.4, -8.7, 12.0), (-1.0, -8.95, 8.2), (-1.9, -9.0, 4.4), (-4.2, -8.9, 0.6), (-6.4, -8.4, -1.6)]), [0.5, 0.55, 0.42, 0.3, 0.26], "rubber", 14)
	banded(m, NODE, line, 0.4, [(0.16, 1.5, 0.74, "satin"), (0.27, 0.5, 0.66, "steel"), (0.72, 0.4, 0.34, "yellow")] + [(0.32 + 0.045 * k, 0.24, 0.56 - 0.02 * k, "rubber") for k in range(5)])
	# the restraints' links ahead of the case
	for a, b, w in (((14.2, 2.3), (13.7, -1.9), 1.0), ((13.6, -1.6), (13.0, -7.4), 0.8), ((13.0, -7.4), (8.6, -7.6), 0.9), ((11.8, -0.6), (11.2, -6.6), 0.7)):
		m.put(NODE, beam(at((a[0], 8.62, a[1])), at((b[0], 8.62, b[1])), way((b[1] - a[1], 0, a[0] - b[0])), [(-0.03, w * 0.6, 0.24), (0.06, w, 0.26), (0.9, w * 0.8, 0.26), (1.03, w * 0.5, 0.24)], 0.07), "satin")
		for p in (a, b):
			m.put(NODE, round_(at((p[0], 8.6, p[1])), PORT, [(0, 0.24), (0.18, 0.24), (0.22, 0.19), (0.24, 0.1)], 14), "steel")


def seat(m):
	with open(os.path.join(cockpit.airframe.HERE, "interior.json")) as f:
		d = json.load(f)["seat"]
	m.joint(NODE, at((0, 0, 0)), "slide", UP, [[-1, -1.5], [1, 1.5]], flown=True, drive="cockpit.seat")
	headbox(m, d)
	container(m, d["container"])
	rails(m, d["rails"])
	structure(m, d)
	harness(m, d)
	handles(m, d)
	left(m, d)
