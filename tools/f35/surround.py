# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands round the F-35's pilot beside the panels (interior.py lays the surfaces these stand on): the fittings of the canopy's bow and
# rail (dv6241879, dv6241875, dv8600883), the arm's rest beside the stick (dvDem5993318, dvDem5993320),
# and, where no photo looks, looms, boxes and the foot well, guessed from what a fighter keeps there. numpy only.
import numpy as np

from forms import banded, flat_pad, piped, rivets, sheet, smooth
from kit import Face, circle, inset, rectangle, rounded
from solids import beam, box, rings, round_, tube, unit

X, Y, Z = np.eye(3)
RIGHT = -Y


def pair(m, node, build):
	# A part and its mirror twin: build(sign), sign 1 to port
	for sign in (1, -1):
		build(node, sign)


def port(m, node, face, u, v, radius, finish="black"):
	# A round hole in a wall: its rim, its dark inside
	f = face.moved(u, v)
	m.turned(node, f, 0, 0, [(radius * 1.16, -0.02), (radius * 1.16, 0.05), (radius * 1.08, 0.08), (radius * 1.0, 0.06), (radius * 0.98, 0.006)], finish, 28)
	m.flat(node, f, circle(radius, 28), 0.012, "dark")


# --- the canopy: its bow and its rail ----------------------------------------------------------
def bow(m, node, rows):
	# The bow's section on its inner side: a spine down its middle between two grooves, small fasteners either side, joints near its feet
	mean, span = rows.mean(1), np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rows.mean(1), axis=0), axis=1))])
	middle = (rows[:, 4] + rows[:, 5]) / 2
	wide = rows[:, 5] - rows[:, 4]
	wide /= np.linalg.norm(wide, axis=1)[:, None]
	way = np.gradient(middle, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	out = np.cross(way, wide)
	out *= np.sign((out * (middle - mean)).sum(1))[:, None]
	section = [(-0.27, -0.05), (-0.23, 0.07), (0.23, 0.07), (0.27, -0.05)]
	m.put(node, rings(np.stack([middle + wide * a + out * b for a, b in section], 1)), "satin")
	for x in (-0.36, 0.36):        # the grooves
		m.put(node, rings(np.stack([middle + wide * (x + a) + out * b for a, b in ((-0.05, -0.05), (-0.05, 0.008), (0.05, 0.008), (0.05, -0.05))], 1)), "dark")
	place = lambda s, q: np.array([np.interp(s, span, q[:, k]) for k in range(3)])
	for s in np.arange(4.0, span[-1] - 3.5, 4.4):
		for a, b in ((3, 4), (5, 6)):
			p = (rows[:, a] + rows[:, b]) / 2
			n = np.cross(way, rows[:, b] - rows[:, a])
			n /= np.linalg.norm(n, axis=1)[:, None]
			n *= np.sign((n * (p - mean)).sum(1))[:, None]
			m.put(node, round_(place(s, p), place(s, n), [(-0.04, 0.12), (0.012, 0.12), (0.03, 0.07)], 8), "screw")
	for a, b, t in ((6, 7, 0.42), (3, 2, 0.42)):        # a groove down its aft and forward faces, a raised bead beside it
		p = rows[:, a] + (rows[:, b] - rows[:, a]) * t
		w = (rows[:, b] - rows[:, a]) / np.linalg.norm(rows[:, b] - rows[:, a], axis=1)[:, None]
		n = np.cross(way, w)
		n /= np.linalg.norm(n, axis=1)[:, None]
		n *= np.sign((n * (p - mean)).sum(1))[:, None]
		for x, half, high, finish in ((0.0, 0.05, 0.01, "dark"), (0.13, 0.07, 0.045, "satin")):
			m.put(node, rings(np.stack([p + w * (x + e * half) + n * h for e, h in ((-1, -0.05), (-0.7, high), (0.7, high), (1, -0.05))], 1)), finish)
	for s in (7.5, span[-1] - 7.5):        # a joint plate across it
		p, w, o, t = (place(s, q) for q in (middle, wide, out, way))
		face = Face(p, w, unit(np.cross(o, w)) if unit(np.cross(o, w)) @ t > 0 else -unit(np.cross(o, w)))
		face = face if face.normal @ o > 0 else Face(p, -face.across, face.up)
		m.solid(node, face, rounded(rectangle(0.95, 2.2), 0.1), -0.05, 0.12, "black", 0.03)
		for v in (-0.75, 0.75):
			m.screw(node, face.moved(0, 0, 0.12), 0, v, 0.13, "steel")


def feet(m, node, d):
	# What the canopy's frame carries behind the bow's feet. To starboard a black cylinder banded in yellow, held in a clamp with a steel
	# ball at its end, the box ahead of it that a wire comes to, and a socket beside it with a hexagonal nut (dvFms2390272 from above,
	# dv6241879 from beside). To port a plain clamp and its strap, guessed
	c = d["cylinder"]
	a, b = np.array(c["from"], float), np.array(c["to"], float)
	way, long = unit(b - a), float(np.linalg.norm(b - a))
	side = unit(np.cross(way, Z))
	side = side if side[1] < 0 else -side        # outboard
	up = np.cross(way, side) if np.cross(way, side)[2] > 0 else np.cross(side, way)
	r = c["radius"]
	m.put(node, round_(a, way, [(0, r), (long, r)], 26), "black")
	for start, wide in c["bands"]:        # each a sleeve with slanted black stripes in it
		m.put(node, round_(a + way * start, way, [(0, r + 0.012), (0.03, r + 0.03), (wide - 0.03, r + 0.03), (wide, r + 0.012)], 26), "yellow")
		for k in range(6):
			t = np.linspace(0, 1, 5)
			turn = 2 * np.pi * (np.stack([k + 0.7 * t + e for e in np.linspace(0, 0.24, 4)], 1) / 6)
			g = a + way * (start + 0.03 + t * (wide - 0.06))[:, None, None] + (r + 0.044) * (np.cos(turn)[..., None] * side + np.sin(turn)[..., None] * up)
			sheet(m, node, g, "black", inside=a + way * (start + wide / 2))
	m.put(node, round_(b, way, [(-0.02, r + 0.02), (0.1, r + 0.02), (0.14, r - 0.04), (0.14, 0.36), (0.5, 0.34), (0.55, 0.28)], 26), "black")        # its shoulder and flat cap
	m.put(node, round_(a, -way, [(0, r * 0.98), (0.12, r * 0.98), (0.2, r * 0.8)], 24), "steel")
	m.put(node, round_(a - way * 0.12, -way, [(0, 0.44), (0.12, 0.42), (0.26, 0.34), (0.36, 0.22), (0.42, 0.06)], 22), "metal")        # the ball
	m.put(node, round_(a - way * 0.5, -way, [(0, 0.09), (0.32, 0.09), (0.34, 0.05)], 10), "steel")
	for t in c["clamps"]:        # the clamp's halves, their ears and bolts, and the foot on the frame
		q = a + way * t
		m.put(node, round_(q - way * 0.3, way, [(0, r + 0.1), (0.04, r + 0.14), (0.56, r + 0.14), (0.6, r + 0.1)], 24), "satin")
		m.put(node, box(q - up * (r + 0.42) + side * 0.1, way, side, (0.62, 1.5, 0.95), 0.06), "satin")
		m.put(node, box(q - side * (r + 0.28), way, side, (0.6, 0.5, 0.34), 0.05), "satin")
		m.put(node, round_(q - side * (r + 0.32) + up * 0.17, up, [(0, 0.17), (0.12, 0.17), (0.16, 0.12)], 6), "steel")
		m.put(node, round_(q - side * (r + 0.32) + up * 0.12, up, [(0, 0.22), (0.05, 0.22)], 14), "metal")
	# the box ahead of it, the bright edge of its lid, and the one beside it with its nut
	e = c["box"]
	o = np.array(e["at"], float)
	m.put(node, box(o, way, side, e["size"], 0.1), "black")
	m.put(node, box(o + way * e["size"][0] * 0.24 + up * e["size"][2] / 2, way, side, (0.09, e["size"][1] - 0.06, 0.1), 0.02), "steel")
	lid = Face(o + up * e["size"][2] / 2, side, way)
	for u in (-0.42, 0.42):
		m.screw(node, lid, u * e["size"][1], 0.35, 0.1, "steel")
	q = np.array(c["beside"], float)
	m.put(node, round_(q - way * 0.95, way, [(0, 0.34), (0.06, 0.42), (1.1, 0.42), (1.2, 0.5), (1.6, 0.5), (1.66, 0.44)], 22), "black")
	m.put(node, round_(q + way * 0.72, way, [(0, 0.34), (0.34, 0.34), (0.4, 0.27)], 6), "steel")
	m.put(node, round_(q + way * 0.5, way, [(0, 0.47), (0.12, 0.47)], 20), "lime")
	m.put(node, box(q - up * 0.6, way, side, (1.5, 0.8, 0.7), 0.06), "satin")
	# the wire: from the frame ahead of the bow, under its foot, over a clip with two bright screws, into the box
	places = np.array(d["wire"]["places"], float)
	line = piped(m, node, places, d["wire"]["radius"], "hose", 9, 60)
	banded(m, node, line, d["wire"]["radius"], [(0.3, 0.3, 0.13, "black")])
	k = np.array(d["wire"]["clip"], float)
	m.put(node, box(k + [0.1, -0.05, -0.13], unit([1, -0.45, 0]), unit([0.45, 1, 0]), (1.5, 0.6, 0.09), 0.02), "satin")
	for t in (-0.45, 0.05):
		m.put(node, round_(k + np.array([1, -0.45, 0]) * t + np.array([0.45, 1, 0]) * 0.16 - Z * 0.09, Z, [(0, 0.15), (0.08, 0.15), (0.13, 0.09)], 12), "metal")
	# the safety pin's lanyard, twisted steel, from the clamp round to its pin
	q = a + way * c["clamps"][0]
	piped(m, node, [q + up * (r + 0.14), q + up * (r + 0.5) - way * 0.3, q + up * (r + 0.35) - way * 0.9 + side * 0.3, o + up * (e["size"][2] / 2 + 0.25) + side * 0.35, o + up * (e["size"][2] / 2 - 0.02) + side * 0.35], 0.035, "steel", 6, 36)
	# to port
	g = d["clamp"]
	f = Face(np.array(g["at"], float), -X, Y)
	m.solid(node, f, rounded(rectangle(*g["size"]), 0.15), -0.35, 0.16, "satin", 0.04)
	for u in (-1, 1):
		m.put(node, round_(f.at(u * (g["size"][0] / 2 - 0.35), 0, 0.16), Z, [(0, 0.24), (0.05, 0.24), (0.06, 0.18), (0.2, 0.18), (0.24, 0.12)], 6), "steel")
	m.put(node, rings([f.at(0, v, h) + np.array([[-0.3, 0, 0], [0.3, 0, 0], [0.3, 0, 0.07], [-0.3, 0, 0.07]]) for v, h in ((-g["size"][1] / 2 - 0.2, 0.0), (-g["size"][1] / 2 + 0.1, 0.18), (-0.3, 0.42), (0.3, 0.42), (g["size"][1] / 2 - 0.1, 0.18), (g["size"][1] / 2 + 0.2, 0.0))]), "steel")


def rail(m, node, line, normal):
	# The rail's inner face: round lightening holes along it, groups of small fasteners between, a seal along the glass, lugs for the latches.
	# line(s), its middle; normal(s), the way it faces; both to port
	def one(node, sign):
		mirror = np.array([1, sign, 1.0])
		for k, s in enumerate(np.arange(119.5, 166, 5.6)):
			p, n = line(s) * mirror, normal(s) * mirror
			along = unit((line(s + 0.5) - line(s - 0.5)) * mirror)
			face = Face(p, along, unit(np.cross(n, along)))
			face = face if face.normal @ n > 0 else Face(p, -along, face.up)
			port(m, node, face, 0, 0, 0.5)
			for u, v in ((-2.8, 0.45), (-2.8, -0.45), (-2.2, 0.0), (-3.4, 0.0), (-1.5, 0.75), (1.5, -0.75)):
				m.put(node, round_(face.at(u, v), face.normal, [(-0.05, 0.13), (0.02, 0.13), (0.045, 0.08)], 8), "steel" if v == 0 else "screw")
			if k % 3 == 1:        # a latch lug in its recess
				g = face.moved(-0.6, -1.75)
				m.solid(node, g, rounded([(-1.1, 0.5), (1.1, 0.5), (0.45, -0.75), (-0.45, -0.75)], 0.15), -0.3, 0.32, "satin", 0.06)
				m.turned(node, g, 0, -0.25, [(0.2, 0.3), (0.2, 0.42), (0.12, 0.46)], "metal", 14)
			if k % 3 == 2:        # a small hook for the sunshade
				piped(m, node, [face.at(-0.5, 0.95, 0), face.at(-0.5, 1.05, 0.35), face.at(0.0, 1.1, 0.42), face.at(0.5, 1.05, 0.35), face.at(0.5, 0.95, 0)], 0.055, "steel", 6)
	pair(m, node, one)


# --- the sills and the consoles ------------------------------------------------------------------
def knurled(m, node, at_, way, radius, long, finish, count=26):
	# A round knob knurled for the fingers, from its foot along its axis
	way = unit(way)
	u = unit(np.cross(way, Z if abs(way[2]) < 0.9 else X))
	w = np.cross(way, u)
	m.put(node, round_(at_, way, [(0, radius * 0.86), (0.04, radius), (long - 0.04, radius), (long, radius * 0.86)], 26), finish)
	for k in range(count):
		a = 2 * np.pi * k / count
		out = u * np.cos(a) + w * np.sin(a)
		m.put(node, box(np.asarray(at_) + way * long / 2 + out * radius, way, unit(np.cross(out, way)), (long - 0.1, 0.07, 0.05), 0.01), finish)


def rests(m, d, top):
	# Starboard, the arm's rest in its recess: a drilled upright, a collar that slides on it with a knurled knob, a tongue and its gusset, a
	# fork bolted to the tongue, the block the fork carries and the pad on it; behind the recess a second knob on a stem. To port a plain
	# stuffed pad on brackets, guessed
	node = "fixed"
	s0, s1, y0, y1, low = d["recess"]        # what the shelf is cut away for
	corner = [[s0, -y0], [s1, -y0], [s1, -y1], [s0, -y1]]
	floor = Face([0, 0, low], RIGHT, -X)
	m.flat(node, floor, [(-y, -s) for s, y in corner], 0.0, "dark")
	m.band(node, [floor.ring([(-y, -s) for s, y in corner], h) for h in (0.0, top - low + 0.0)], "black", [(s0 + s1) / 2, -(y0 + y1) / 2, top], True)
	o = np.array(d["upright"], float)
	outline = rounded(rectangle(0.78, 0.74), 0.13)
	m.solid(node, Face([o[0], o[1], low], RIGHT, -X), outline, 0.0, o[2] - low, "fitting", 0.07)
	face = Face(o + X * 0.37, RIGHT, Z)
	face = face if face.normal[0] > 0 else Face(face.middle, -face.across, Z)
	for k in range(7):        # the holes its pin drops into
		m.turned(node, face, 0, -0.45 - 0.4 * k, [(0.155, -0.02), (0.15, 0.008), (0.125, 0.004)], "fitting", 14)
		m.flat(node, face, circle(0.126, 14) + [0, -0.45 - 0.4 * k], 0.005, "dark")
	c = np.array([o[0], o[1], d["collar"]])
	m.put(node, box(c, X, Y, (1.25, 1.2, 0.85), 0.1), "fitting")
	m.put(node, round_(c + [0.55, 0.12, -0.12], X, [(0, 0.34), (0.3, 0.34), (0.42, 0.27), (0.44, 0.13), (0.62, 0.13)], 20), "fitting")        # the plunger's housing, its knob
	knurled(m, node, c + [1.14, 0.12, -0.12], X, 0.33, 0.42, "metal")
	# the tongue: a stepped bar with two holes, and the gusset under it
	z = c[2] + 0.32
	plate_ = Face([o[0] - 0.4, o[1] + 0.55, z], X, Y)
	plate_ = plate_ if plate_.normal[2] > 0 else Face(plate_.middle, -X, Y)
	m.solid(node, plate_, rounded([(0.37, -0.1), (0.37, 0.72), (0.25, 0.82), (0.25, 1.62), (-0.25, 1.62), (-0.25, 0.82), (-0.37, 0.72), (-0.37, -0.1)], 0.05), -0.42, 0.0, "fitting", 0.04)
	for v in (0.22, 0.5):
		m.flat(node, plate_, circle(0.1, 12) + [0, v], 0.005, "dark")
	m.put(node, rings([[[o[0] - 0.4 + e, y, h] for y, h in ((o[1] + 0.5, z - 0.35), (o[1] + 1.95, z - 0.45), (o[1] + 1.98, z - 1.0), (o[1] + 1.2, z - 1.5), (o[1] + 0.5, z - 1.75))] for e in (-0.09, 0.09)]), "fitting")
	# the fork: a foot on the block, two round-ended arms, the bolt through them
	y_ = o[1] + 1.95        # the bolt's own
	for e in (-0.42, 0.42):
		m.put(node, rings([[[o[0] - 0.4 + e + t, y_ + a, z - 0.2 + b] for a, b in [(1.0, -0.36), (0.0, -0.36)] + [(-0.36 * np.sin(q), -0.36 * np.cos(q)) for q in np.linspace(0.35, np.pi - 0.35, 7)] + [(0.0, 0.36), (1.0, 0.36)]] for t in (-0.1, 0.1)]), "fitting")
	m.put(node, box([o[0] - 0.4, y_ + 0.95, z - 0.2], X, Y, (1.04, 0.24, 0.72), 0.04), "fitting")
	bolt = np.array([o[0] - 0.4, y_, z - 0.2])
	m.put(node, round_(bolt - X * 0.86, X, [(0, 0.15), (0.06, 0.17), (0.3, 0.17), (0.32, 0.25), (0.36, 0.25), (0.38, 0.12), (1.36, 0.12), (1.38, 0.27), (1.44, 0.27)], 18), "steel")
	m.put(node, round_(bolt + X * 0.58, X, [(0, 0.21), (0.17, 0.21), (0.2, 0.16)], 6), "steel")
	m.put(node, round_(bolt + X * 0.76, X, [(0, 0.12), (0.12, 0.12), (0.15, 0.08)], 12), "metal")
	# the block, its aft upper edge cut off, and the pad
	b_ = d["block"]
	section = lambda fall: [(b_["fore"], b_["low"]), (b_["fore"], b_["high"]), (b_["aft"] - 1.25, b_["high"]), (b_["aft"] - fall * 0.3, b_["high"] - 0.42 - fall), (b_["aft"] - fall * 0.3, b_["low"])]
	m.put(node, rings([[[s, -y, h] for s, h in section(fall)] for y, fall in ((b_["inner"], 0.55), (b_["outer"] - 0.8, 0.3), (b_["outer"] - 0.6, 0.0), (b_["outer"], 0.0))]), "fitting")
	m.put(node, box([(b_["fore"] + b_["aft"]) / 2, -(b_["inner"] + 1.0), (b_["low"] + low) / 2], X, Y, (1.2, 1.0, b_["low"] - low), 0.05), "satin")
	s, y, long, wide = d["pad"]
	flat_pad(m, node, [s, -y, b_["high"] - 0.06], X, Z, long, wide, 0.7, "leather", round_=0.45, crown=0.25, uneven=0.02, cells=0.25)
	# the grey plate behind the recess, rounded where it turns down into it, and the knob on its stem outboard (dvDem5993318, dvDem5993320)
	g = d["plate"]
	section = [(g[0], low - top), (g[0], 0.06), (g[0] + 0.1, 0.24), (g[0] + 0.36, 0.32), (g[1] - 0.05, 0.32), (g[1], 0.27), (g[1], 0.0)]
	m.put(node, rings([[[s, -y, top + h] for s, h in section] for y in g[2:]]), "grey")
	level = Face([(g[0] + g[1]) / 2, -(g[2] + g[3]) / 2, top + 0.32], RIGHT, -X)
	m.solid(node, level, rounded(rectangle(g[3] - g[2] - 0.06, g[1] - g[0] - 0.85) + [0, -0.36], 0.1), 0.0, 0.035, "satin", 0.02)        # dark behind its front strip
	for u in (-(g[3] - g[2]) / 2 + 0.3, (g[3] - g[2]) / 2 - 0.3):
		for v in (-1.2, 0.5):
			m.screw(node, level.moved(0, 0, 0.035), u, v, 0.1, "screw")
	a, b = np.array(d["knob"]["from"], float), np.array(d["knob"]["to"], float)
	way = unit(b - a)
	m.put(node, round_(a, way, [(0, 0.165), (float(np.linalg.norm(b - a)), 0.165)], 18), "brass")
	knurled(m, node, b, way, 0.46, 0.27, "brass", 36)
	m.put(node, round_(a - way * 0.25, way, [(0, 0.42), (0.36, 0.42), (0.4, 0.36)], 6), "fitting")
	m.put(node, box([a[0], a[1], (a[2] + top) / 2], X, Y, (0.55, 0.5, a[2] - top), 0.05), "fitting")
	for s in (132.8, 140.2):        # to port
		m.put(node, beam([s, 18.9, top], [s, 18.5, top + 1.9], X, [(0, 1.6, 0.8), (0.7, 1.1, 0.45), (1, 1.6, 0.7)], 0.08), "satin")
	m.put(node, box([136.5, 18.45, top + 1.98], X, Y, (12.6, 1.9, 0.22), 0.07), "satin")
	flat_pad(m, node, [136.5, 18.45, top + 2.08], X, Z, 12.4, 1.85, 0.62, "leather", round_=0.55, crown=0.2, uneven=0.03, seams=[("a", -0.34, 0.14, 0.08), ("a", 0.34, 0.14, 0.08)], cells=0.3)


def looms(m, wall, top):
	# The bundles that run aft under the sills in their clamps, ports in the sills' walls, a light on its coiled lead. wall(s): how far out
	# the wall stands at a station
	node = "fixed"

	def one(node, sign):
		for k, (off, up, r, s0, s1, finish) in enumerate(((0.42, 0.42, 0.3, 108.5, 146.5, "rubber"), (0.95, 0.3, 0.19, 111, 146.5, "webbing"), (0.35, 0.98, 0.16, 108.5, 147, "rubber"))):
			if sign < 0 and k == 1:
				continue
			s = np.linspace(s0, s1, 9)
			line = piped(m, node, np.stack([s, sign * (wall(s) - off - 0.05 * np.sin(s * 0.8 + k)), np.full(9, top + up) + 0.04 * np.sin(s * 1.1 + 2 * k)], 1), r, finish, 10)
			banded(m, node, line, r, [(t + 0.03 * k, 0.45, r * 1.06, "white" if k else "yellow") for t in (0.18, 0.55, 0.82)])
		for s in (112.6, 119.4, 126.2, 133.0, 139.8, 145.4):
			y = float(wall(s))
			m.put(node, rings([[[s + e * 0.28, sign * (y - a), top + b] for a, b in ((0.02, 0.02), (1.25, 0.02), (1.25, 0.12), (0.85, 0.72), (0.62, 1.22), (0.02, 1.3))] for e in (-1, 1)]), "satin")
			m.put(node, round_([s, sign * (y - 0.98), top + 0.5], unit([0, -sign * 0.8, 0.55]), [(0, 0.11), (0.06, 0.11), (0.09, 0.07)], 8), "steel")
	pair(m, node, one)
	# to port, where the loom starts, a small red lamp in its clip (dvFms2390272)
	y = float(wall(114.7))
	m.put(node, box([114.7, y - 0.55, top + 0.72], X, Y, (0.9, 1.1, 0.5), 0.06), "black")
	m.put(node, round_([114.75, y - 0.62, top + 0.94], unit([0.25, -0.35, 1]), [(0, 0.24), (0.1, 0.24), (0.14, 0.2)], 14), "steel")
	m.put(node, round_([114.77, y - 0.66, top + 1.03], unit([0.25, -0.35, 1]), [(0, 0.17), (0.08, 0.15), (0.13, 0.07)], 12), "red")
	# a utility light clipped to the starboard wall, its lead coiled
	y = -float(wall(142.0)) + 0.9
	a, d = np.array([141.8, y, top + 2.0]), unit([-1, 0.12, 0.05])
	m.put(node, round_(a, d, [(-1.4, 0.24), (-1.3, 0.34), (0.5, 0.34), (0.6, 0.45), (1.15, 0.45), (1.2, 0.38)], 20), "black")
	m.put(node, round_(a, d, [(1.17, 0.36), (1.19, 0.36)], 20), "lens")
	m.put(node, box(a + [0, -0.45, -0.2], X, Z, (0.6, 0.9, 0.3), 0.05), "satin")
	t = np.linspace(0, 1, 150)
	c = a - d * 1.4 + np.stack([t * 2.2, -0.1 * np.ones(150), -1.05 * np.minimum(t * 3, 1)], 1)
	piped(m, node, c + np.stack([np.zeros(150), 0.2 * np.sin(t * 2 * np.pi * 9), 0.2 * np.cos(t * 2 * np.pi * 9)], 1), 0.055, "rubber", 6, 150)


def boxes(m, wall, lean):
	# On the bulkhead behind the consoles, guessed: a finned box with its connectors to starboard, the pilot's services to port.
	# wall(z): the bulkhead's station at a height; lean: how far it leans aft, radians
	node, m.region = "fixed", "boxes"
	z = 24.4
	up = np.array([np.sin(lean), 0, np.cos(lean)])
	for sign, words in ((-1, "BATTERY\nCHARGER"), (1, "OXYGEN")):
		f = Face([wall(z), sign * 14.0, z], RIGHT, up)
		f = f if f.normal[0] < 0 else Face(f.middle, -RIGHT, up)
		m.solid(node, f, rounded(rectangle(5.4, 5.6), 0.25), -0.4, 1.9, "satin", 0.1)
		f = f.moved(0, 0, 1.9)
		for u, v in ((-2.35, -2.45), (2.35, -2.45), (-2.35, 2.45), (2.35, 2.45)):
			m.screw(node, f, u, v, 0.18, "steel")
		if sign < 0:
			for u in np.linspace(-1.9, 1.9, 11):
				m.solid(node, f, rectangle(0.12, 2.0) + [u, 0.0], -0.02, 0.35, "satin", 0.02)
			m.text(words, f, 0, 1.95, 0.17, node, out=0.02)
			for u in (-1.5, 0.0, 1.5):
				m.turned(node, f, u, -1.75, [(0.5, 0), (0.5, 0.12), (0.4, 0.16), (0.4, 0.5), (0.34, 0.55)], "bronze", 22)
				line = piped(m, node, [f.at(u, -1.75, 0.4), f.at(u, -2.1, 1.1), f.at(u * 0.9, -3.6, 1.1), f.at(u * 0.8, -5.0, 0.4), f.at(u * 0.8, -6.4, -0.6)], 0.19, "rubber", 8)
				banded(m, node, line, 0.19, [(0.42, 0.35, 0.21, "yellow")])
		else:
			m.turned(node, f, 0.9, 0.6, [(1.1, 0), (1.1, 0.12), (0.95, 0.2), (0.78, 0.2), (0.74, 0.7), (0.6, 0.78)], "satin", 32)
			t = np.linspace(0, 1, 90)
			way = smooth([f.at(0.9, 0.6, 0.7), f.at(0.9, 0.3, 1.6), f.at(0.8, -1.4, 2.1), f.at(0.5, -3.8, 1.5), f.at(0.4, -5.4, 0.2), f.at(0.4, -6.4, -1.0)], 90)
			piped(m, node, way, 0.58 + 0.07 * np.sin(t * 2 * np.pi * 34), "rubber", 16, 90)        # a corrugated hose
			m.text(words, f, -1.35, 1.95, 0.17, node, out=0.02)
			for v in (0.9, -0.3):
				m.turned(node, f, -1.35, v, [(0.42, 0), (0.42, 0.1), (0.3, 0.16), (0.3, 0.55), (0.24, 0.6)], "steel" if v > 0 else "bronze", 20)


def well(m, station, floor):
	# The foot well: treadplates under the heels, the walls' ribs, a loom and a duct down each side
	node = "fixed"
	for sign in (1, -1):
		f = Face([station + 12.5, sign * 5.6, floor + 0.3], RIGHT, -X)
		m.solid(node, f, rounded(rectangle(5.6, 15.0), 0.3), -0.3, 0.0, "tread", 0.05)
		for v in np.linspace(-6.6, 6.6, 12):
			m.solid(node, f, rounded(rectangle(4.8, 0.34), 0.1) + [0, v], 0.0, 0.07, "rubber", 0.02)
		for u, v in ((-2.55, -7.1), (2.55, -7.1), (-2.55, 7.1), (2.55, 7.1)):
			m.screw(node, f, u, v, 0.16, "steel")
		for s in (86.0, 92.0, 98.0, 104.0):        # the walls' ribs
			m.put(node, box([s, sign * 9.35, floor + 6.0], Z, X, (12.0, 0.9, 0.5), 0.08), "satin")
			for z in (1.0, 4.0, 8.0, 11.0):
				rivets(m, node, [[s, sign * 9.1, floor + z]], [0, -sign, 0], 0.1)
		line = piped(m, node, [[82, sign * 9.0, floor + 9.0], [90, sign * 8.9, floor + 8.4], [99, sign * 8.9, floor + 8.9], [107, sign * 9.0, floor + 8.2]], 0.34, "rubber", 10)
		banded(m, node, line, 0.34, [(0.3, 0.5, 0.36, "yellow"), (0.62, 0.5, 0.4, "satin")])
		piped(m, node, [[82, sign * 8.6, floor + 3.2], [92, sign * 8.5, floor + 2.8], [102, sign * 8.6, floor + 3.0], [110, sign * 8.8, floor + 2.6]], 0.62, "hose", 14)
