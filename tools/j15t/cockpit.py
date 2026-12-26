# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit as every view from outside sees it through the glass: the tub, the
# coaming over the panel, the head-up display and what stands round it, the
# seat, and the pilot. Three nodes, so the pilot's own view can put them away:
# `cockpit`, `cockpit_combiner` (the display's glass) and `pilot`.
import math

import numpy as np

import airframe as shape
import canopy
import mesh
import seat
from mesh import Part, fill, loft
from seat import LEAN, PAD, ellipse, smooth
from shapes import Maker

P = shape.FACTS["cockpit"]
C = shape.CANOPY
AFT, UP, OUT = np.eye(3)


def sheet(make, name, grid, thickness, finish, back, inside):
	# A plate from a grid of points (rows, columns), its back a thickness behind it, away from the side seen
	g, name = np.asarray(grid, float), make.name(name)
	one = Part()
	loft(one, name, make.place(g), finish, inside=make.place(inside), smooth=False)
	made = mesh.thick(one, name, thickness, back, finish)
	make.part.__dict__.update(mesh.joining(make.part, made).__dict__)


# --- the tub -------------------------------------------------------------------
def edge(s):
	# The opening's edge in the skin at a station: (out from the middle, height)
	seam = C["seam"]
	if seam[0][0] < s < seam[-1][0]:
		z = float(shape._seam(s))
		return z, float(shape.at_side(shape.section(float(s), False), z)[1][1])
	return max(float(shape._sill(s)), 0.012), float(canopy.foot(s))


def rise(s, z, h):
	# How far the rim stands up inside the windscreen: 18 mm where the glass leaves it room, less where it slopes in low over the front
	line = np.asarray(shape.bubble(float(s), 161), float)
	line = line[line[:, 0] >= 0]
	line = line[np.argsort(line[:, 1])]
	tall = np.linspace(0.0, 0.018, 37)
	clear = np.interp(h + tall, line[:, 1], line[:, 0]) >= z - 0.02 + 0.004
	return float(tall[clear].max()) if clear.any() else 0.0


FLOOR, DECK, AFTER = 0.10, 0.55, 5.57      # the floor, the deck behind the seat, the wall between


def tub(part):
	lines = {"nose": np.concatenate([C["front"] + np.array([0.04, 0.055, 0.07, 0.09, 0.11, 0.135, 0.16, 0.19, 0.22, 0.26, 0.3]), [3.95, 3.99]]), "pit": np.unique(np.concatenate([[3.991, 4.1, 4.25, 4.4, 4.55, 4.7, 4.82, 4.8849, 4.8851, 4.894, 4.905, 4.918, 4.931], np.linspace(4.95, AFTER, 9)])), "after": np.unique(np.concatenate([np.linspace(AFTER, 6.89, 14), [6.895, 6.92, 6.95, 6.985, 7.015, 7.04, 7.05, 7.08, 7.1, 7.2, 7.35, 7.5, 7.6, 7.625]]))}
	for side in (-1, 1):
		make = Maker(part, side)
		for name, stations in lines.items():
			rows = []
			for s in stations:
				z, h = edge(float(s))
				lid = C["seam"][0][0] < s < 7.045
				floor = {"nose": 0.50, "pit": FLOOR, "after": DECK}[name]
				ledge = min(0.07 if lid else 0.055, z * 0.5)
				wall_ = max(min(z - ledge, 0.44), float(np.interp(s, [4.40, 4.70], [0.30, 0.44]))) if name == "pit" else min(z - ledge, 0.44)      # beside the consoles it leans out under the ledge
				up = 0.0 if lid else rise(s, z, h)
				low = min(0.60, h - 0.06) if name != "after" else max(floor + 0.02, min(0.6, h - 0.06))
				rows.append([[s, h - (0.0005 if lid else 0.003), z - (0.0005 if lid else 0.002)], [s, h - 0.020 if lid else h + up, z - (ledge if lid else 0.02)], [s, h - 0.030 if lid else h + up - 0.004, z - ledge], [s, low, wall_], [s, floor, wall_ * 0.94], [s, floor, 0]])
				if name == "after" and s >= 6.895:      # the lid's tail and its skirt's corner swing down under the skin here: the walls stand back from the opening, its end behind the tail's reach
					out = max(float(np.interp(s, [6.95, 6.985, 7.015, 7.05, 7.08, 7.1], [0.455, 0.445, 0.43, 0.385, 0.32, 0.255])), z + 0.02)
					roof, end = float(shape.at_side(shape.section(float(s), False), out)[1][1]) - 0.015, 7.68 if s == stations[-1] else s
					rows[-1][1:] = [[s, h - 0.018, z + 0.012], [end, roof, out], [end, low, out], [end, floor, out], [end, floor, 0]]
			finish = lambda i, j: ("holder" if stations[i] > 4.885 else "ledge") if j < 2 else "bay" if name == "after" or j == 2 else "black"
			loft(part, make.name(f"tub.{name}"), make.place(rows), finish, inside=make.place([stations.mean(), 0.7, 0.0]), inward=True, smooth=False)
			r = np.array(rows)
			if name == "pit":      # up to the shallower floor ahead, and the wall behind the seat
				s, w = stations[0], r[0][4][2]
				fill(part, make.name("tub.step"), make.place([[s, FLOOR, 0], [s, FLOOR, w], [s, 0.50, r[0][3][2]], [s, 0.50, 0]]), "black", make.place([s - 1, 0.3, 0.1]))
				a, w = r[-1], stations[-1]
				top = min(0.86, a[2][1])
				if side == 1:      # one plate right across
					half = [[FLOOR, a[4][2] + 0.004], [a[3][1], a[3][2] + 0.004], [top, a[2][2] + 0.004]]
					make.rings("tub.wall", [[[w + by, h, z] for h, z in half + [[h, -z] for h, z in half[::-1]]] for by in (0, 0.012)], "bay", smooth=False)
			else:
				a = r[0 if name == "nose" else -1]
				fill(part, make.name(f"tub.{name}.end"), make.place(np.vstack([a[2:], [[a[2][0], a[2][1], 0]]])), "black", make.place([a[0][0] + (-1 if name == "nose" else 1), 0.5, 0.1]))
	make = Maker(part)
	for s in (5.98, 6.3, 6.62):      # frames across the deck behind the seat, and what stands on it
		z, h = edge(s)
		make.block("tub.frame", [s, DECK + 0.02, 0], AFT * 0.012, UP * 0.02, OUT * (min(z - 0.07, 0.44) - 0.005), "holder", 0.002)
	make.block("tub.unit", [6.14, DECK + 0.085, 0.17], AFT * 0.11, UP * 0.085, OUT * 0.10, "black", 0.01)
	make.block("tub.unit", [6.46, DECK + 0.07, -0.13], AFT * 0.12, UP * 0.07, OUT * 0.12, "bay", 0.01)
	air = canopy.L["pipe"]
	for side in (-1, 1):      # the lower end of each air pipe, which stays when the lid lifts
		mine = Maker(part, side)
		mine.tube("tub.pipe", canopy.bent(air["pit"], 0.04), air["radius"], "white", 14)
		canopy.collar(mine, "tub.pipe.collar", np.array(air["pit"][0]) + [-0.024, -0.005, 0], np.array(air["pit"][1]) - air["pit"][0], air["radius"])
	make.rings("tub.cover", [ellipse([5.86 + 0.02 * k, DECK + h, -0.27], AFT * 0.055 * w, OUT * 0.07 * w, 16, 2.6) for k, (h, w) in enumerate(((0, 1.05), (0.08, 1.0), (0.17, 0.85), (0.22, 0.55)))], "canvas")


# --- the coaming ----------------------------------------------------------------
def lines():
	# The coaming's lines over it, inboard edge to foot: each its fore, joint and aft point
	q, inner = P["coaming"], []
	runs = [np.array(q[k], float) for k in ("inner", "outer", "slope")]
	runs.insert(0, runs[0] - [0, 0.10, 0])
	aft = np.array(q["aft"], float)
	share = np.linspace(0, 1, len(aft) + 1)[1:]
	for k, a in zip(share, aft):
		ends = []
		for name, top in (("fore", runs[-1][0]), ("joint", runs[-1][1])):
			chain = np.vstack([runs[3][0 if name == "fore" else 1], q[name]])
			run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(chain, axis=0), axis=1))])
			ends.append([np.interp(k * run[-1], run, chain[:, i]) for i in range(3)])
		inner.append(np.array([*ends, a]))
	return np.array(runs + inner)      # (lines, fore/joint/aft, 3)


def coaming(part):
	made = lines()
	for side in (-1, 1):
		make = Maker(part, side)
		inside = [4.4, 0.72, 0.1]
		joint, aft, fore = made[:, 1], made[:, 2], made[:, 0]
		across_ = lambda a, b, t: a + (b - a) * t
		sheet(make, "coaming.fore", [across_(fore, joint, t) - (0, 0.004, 0) for t in (0, 0.5, 0.995)], 0.005, "panel", "black", inside)
		sheet(make, "coaming.aft", [across_(joint, aft, t) for t in (0.0, 0.33, 0.66, 1.0)], 0.005, "panel", "black", inside)
		front = [p + [0.014, -0.004, 0] for p in fore[1:] if p[1] > 0.6]      # the plate under its fore edge, down to the deck
		front = [[*front[0][:2], 0.095], *front]
		make.rings("coaming.front", [[p, [p[0] + 0.02, 0.56, p[2]], [p[0] + 0.026, 0.56, p[2]], [p[0] + 0.006, p[1], p[2]]] for p in front], "panel", smooth=False)
		run = [joint[1], joint[2], joint[3], joint[8]]      # the joint's pale lip
		rows = []
		for i, p in enumerate(run):
			d = run[min(i + 1, 3)] - run[max(i - 1, 0)]
			d /= np.linalg.norm(d)
			n = np.cross(d, AFT)
			n *= np.sign(n @ (p - np.array([p[0], 0.6, 0.1]))) or 1
			n /= np.linalg.norm(n)
			rows.append([p - AFT * 0.008 - n * 0.003, p - AFT * 0.008 + n * 0.0025, p + AFT * 0.002 + n * 0.0025, p + AFT * 0.002 - n * 0.003])
		make.rings("coaming.joint", rows, "trim", smooth=False)
		for t, k in ((0.14, 0.3), (0.55, 0.25), (0.14, 0.75), (0.55, 0.8), (-0.3, 0.3), (-0.3, 0.7), (-0.75, 0.3)):      # its fasteners
			a = across_(joint, aft, t) if t > 0 else across_(joint, fore, -t) - (0, 0.004, 0)
			p, n = a[2] + (a[3] - a[2]) * k, np.cross(aft[2] - joint[2], a[3] - a[2])
			make.turned("coaming.screw", p, n * np.sign(n[1]), [(-0.001, 0.0042), (0.0022, 0.0036)], "strut", 8, (False, True))


def panel(part):
	# The instrument panel under the coaming, seen from behind through the glass
	make = Maker(part)
	top, foot = np.array([4.655, 0.965]), np.array([4.60, 0.46])
	at = lambda h, z, by=0.0: np.array([np.interp(h, [foot[1], top[1]], [foot[0], top[0]]) + by, h, z])
	outline = [(0.46, 0.13), (0.62, 0.15), (0.64, 0.33), (0.90, 0.332), (0.965, 0.195), (0.965, 0)]
	ring = [at(h, z) for h, z in outline] + [at(h, -z) for h, z in outline[-2::-1]]
	make.rings("panel", [[p - AFT * 0.05 for p in ring], ring], "black", smooth=False)
	screens = [(0.725, 0.0, 0.17, 0.215), (0.75, 0.215, 0.17, 0.215), (0.75, -0.215, 0.17, 0.215), (0.905, 0.0, 0.20, 0.105), (0.545, 0.0, 0.13, 0.09)]
	for h, z, wide, tall in screens:
		for by, k, finish in ((0.012, 1.0, "black"), (0.013, 0.82, "screen")):
			make.rings("panel.display", [[at(h + tall / 2 * k * i, z + wide / 2 * k * j, b) for i, j in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for b in (0.0, by)], finish, (False, True), smooth=False)
	for side in (-1, 1):      # the side consoles, their panels stepped along them
		make = Maker(part, side)
		for a, b, h in ((4.66, 4.86, 0.60), (4.87, 5.1, 0.605), (5.11, 5.33, 0.60), (5.34, 5.58, 0.595)):
			make.rings("console", [[[s, y, z] for y, z in ((0.3, 0.27), (h - 0.012, 0.262), (h, 0.27), (h + 0.02, 0.425), (0.3, 0.425))] for s in (a, b)], "black", smooth=False)
			for i in range(3):
				for j in range(2):
					make.turned("console.knob", [a + (b - a) * (0.2 + 0.3 * i), h + 0.004, 0.305 + 0.07 * j], UP, [(0, 0.011), (0.012, 0.010), (0.016, 0.006)], "strut" if (i + j) % 2 else "bay", 12, (False, True))
	make = Maker(part)
	make.tube("stick", smooth([[4.72, FLOOR, 0], [4.73, 0.32, 0], [4.79, 0.44, 0], [4.80, 0.50, 0]], 9), 0.013, "black", 10)
	make.rings("stick.grip", [ellipse(c, AFT * a, OUT * b, 14, 2.4) for c, a, b in (([4.80, 0.49, 0], 0.020, 0.017), ([4.803, 0.53, 0], 0.024, 0.019), ([4.80, 0.57, 0], 0.022, 0.018), ([4.79, 0.60, 0], 0.028, 0.024), ([4.785, 0.625, 0], 0.024, 0.021))], "black")
	make.block("throttle", [4.90, 0.655, -0.31], AFT * 0.045, UP * 0.022, OUT * 0.03, "black", 0.012)
	make.block("throttle.arm", [4.90, 0.625, -0.31], AFT * 0.012, UP * 0.03, OUT * 0.012, "strut", 0.003)


# --- the head-up display -----------------------------------------------------------
def leaning(h, z, off=0.0):
	# A place on the combiner's plane, off it along its own square
	(s1, h1), (s0, h0) = P["combiner"]["top"], P["combiner"]["foot"]
	n = np.array([h1 - h0, -(s1 - s0), 0]) / math.hypot(h1 - h0, s1 - s0)
	return np.array([s0 + (s1 - s0) * (h - h0) / (h1 - h0), h, z]) + n * off


def loop(line, off=0.0, out=0.0, count=96):
	# The whole outline from its starboard half, evenly divided, corners at the foot kept
	half = smooth([[0, *q] for q in line], count // 2 - 6)[:, 1:]
	foot = [[half[-1][0], z] for z in np.linspace(half[-1][1], -half[-1][1], 14)[1:-1]]
	whole = np.vstack([half, foot, (half * [1, -1])[:0:-1]])
	run = np.roll(whole, -1, 0) - np.roll(whole, 1, 0)      # and by how much out from it
	whole = whole + np.stack([run[:, 1], -run[:, 0]], 1) / np.linalg.norm(run, axis=1)[:, None] * out
	return np.array([leaning(h, z, off) for h, z in whole])


def display(part, glass):
	make, q = Maker(part), P["combiner"]
	outer, inner = (lambda off: loop(q["glass"], off, q["rim"])), (lambda off: loop(q["glass"], off))
	rings = np.stack([outer(-0.005), outer(0.005), inner(0.005), inner(-0.005), outer(-0.005)])
	loft(part, make.name("combiner.frame"), make.place(rings).transpose(1, 0, 2)[:, :4], "black", closed=True, smooth=False)
	first = make.place(rings).transpose(1, 0, 2)[[-1, 0], :4]      # and round to where it began
	loft(part, make.name("combiner.frame"), first, "black", closed=True, smooth=False)
	clear = Maker(glass)
	for off, way in ((0.0015, 1), (-0.0015, -1)):
		ring = loop(q["glass"], off)
		fill(glass, clear.name("combiner"), clear.place(ring), "combiner", clear.place(ring.mean(0) - way * AFT))
	for side in (-1, 1):      # the arms that hold it, broad fore and aft, and the rails they stand on
		make = Maker(part, side)
		sheet(make, "combiner.arm", [[[a + (b - a) * t, h, z + 0.007] for t in (0, 0.5, 1)] for h, a, b, z in q["arm"]], 0.007, "black", "black", [4.62, 1.05, 0])
		low = [leaning(h, z) for h, z in ((1.036, 0.133), (1.012, 0.106), (0.990, 0.076))]      # the clamps on the frame's lower corners
		for a, b in zip(low, low[1:]):
			d = b - a
			side_ = np.cross(d, AFT)
			make.block("combiner.clamp", (a + b) / 2, d * 0.53, side_ / np.linalg.norm(side_) * 0.0095, AFT * 0.012, "black", 0.002)
		a, b = np.array(P["box"]["lug"]) + [0.02, -0.004, 0.006], np.array([4.60, 0.988, 0.116])
		up = np.cross(OUT, b - a)
		up /= np.linalg.norm(up) * (1 if up[1] > 0 else -1)
		make.block("combiner.rail", (a + b) / 2 - up * 0.014, (b - a) / 2, up * 0.017, OUT * 0.009, "black", 0.004)
		lug = np.array(P["box"]["lug"])
		make.block("combiner.lug", lug + [0.012, -0.016, 0.002], AFT * 0.016, UP * 0.024, OUT * 0.015, "black", 0.005)
		make.turned("combiner.bolt", lug + [-0.004, -0.004, 0.002], [-1, 0.25, 0], [(0, 0.0085), (0.004, 0.0085), (0.0045, 0.006)], "strut", 16, (False, True))
		make.turned("combiner.bolt", lug + [-0.008, -0.003, 0.002], [-1, 0.25, 0], [(0, 0.004), (0.002, 0.004)], "black", 10, (False, True))
	make, box = Maker(part), P["box"]
	top = np.array(box["top"], float)
	under = [[4.128, 0.862], [4.140, 0.62], [4.60, 0.62], [4.615, 0.85], [4.66, 0.862]]      # clear of the panel's back and of the key panel's
	for z, w in ((0, box["half"]),):
		ring = np.array([*top, *under])
		make.rings("display.box", [[[s, h, z + w * k] for s, h in ring] for k in (-1, 1)], "panel", smooth=False)
	square = lambda a, b: np.array([a[1] - b[1], b[0] - a[0], 0]) / math.hypot(*(b - a)) * (1 if b[0] > a[0] else -1)
	def lid(a, b, wide, by, finish, z=0.0, name="display.lid"):
		n = np.array([-(b - a)[1], (b - a)[0], 0]) / math.hypot(*(b - a))
		n = n if n[1] > 0 else -n
		make.rings(name, [[[*p, z + w] + n * t for p, w in ((a, wide), (a, -wide), (b, -wide), (b, wide))] for t in (-0.002, by)], finish, (False, True), smooth=False)
	go = lambda i, t: top[i] + (top[i + 1] - top[i]) * t
	lid(go(1, 0.02), go(1, 0.985), box["half"] - 0.002, 0.0025, "panel")
	lid(go(2, 0.03), go(2, 0.98), box["half"] - 0.002, 0.0015, "panel")
	lid(go(0, 0.12), go(0, 0.88), box["half"] - 0.022, 0.003, "lens")
	for i, ts in ((1, (0.06, 0.35, 0.65, 0.94)), (2, (0.1, 0.5, 0.9))):
		for t in ts:
			for z in (-0.089, 0.089):
				p = go(i, t)
				make.turned("display.screw", [*p, z], [-0.23, 1, 0], [(0, 0.0032), (0.0036, 0.0028)], "strut", 8, (False, True))
	mouth = np.array(box["tube"]) + [-0.016, -0.002, 0]
	make.turned("display.tube", mouth, [1, -0.05, 0], [(0, 0.0145), (0.0005, 0.0185), (0.006, 0.0205), (0.036, 0.0205)], "black", 24, (False, True))
	make.bore("display.tube", mouth, [-1, 0.05, 0], 0.0145, 0.026, "dark")
	make.turned("display.plunger", np.array(box["plunger"]) + [0.006, -0.002, 0], [-1, 0.6, 0], [(0, 0.0085), (0.012, 0.0085), (0.014, 0.006)], "black", 16, (False, True))
	unit(make)


def unit(make):
	# The connector unit in the dark below the display's box, and its two white cables
	u = P["unit"]
	(s1, h1), (s0, h0), (a, b) = u["top"], u["foot"], u["side"]
	z, wide = (a + b) / 2, (b - a) / 2
	middle, up = np.array([(s0 + s1) / 2, (h0 + h1) / 2, z]), np.array([s1 - s0, h1 - h0, 0]) / 2
	make.block("unit.frame", middle, up * 1.04, OUT * wide * 1.05, AFT * 0.004, "brown", 0.003)
	make.block("unit.body", middle + up * 0.55 - AFT * 0.012, up * 0.36, OUT * wide * 0.60, AFT * 0.010, "bay", 0.004)
	make.block("unit.body", middle - up * 0.50 - AFT * 0.012, up * 0.40, OUT * wide * 0.55, AFT * 0.010, "black", 0.004)
	make.block("unit.lamp", middle + up * 0.16 - AFT * 0.012, up * 0.10, OUT * wide * 0.45, AFT * 0.012, "green", 0.002)
	for t in np.linspace(-0.92, 0.92, 7):
		for w in (-0.88, 0.88):
			make.turned("unit.screw", middle + up * t + OUT * wide * w - AFT * 0.004, -AFT, [(0, 0.0028), (0.002, 0.0022)], "strut", 8, (False, True))
	for t, drop in ((0.02, 0.03), (-0.62, 0.0)):
		p = middle + up * t - AFT * 0.022
		q = np.array([4.052, p[1] - drop * 0.5, z + 0.022])
		make.tube("unit.plug", smooth([p, p - AFT * 0.016, q], 7), [0.0125, 0.0125, 0.0125, 0.0125, 0.012, 0.012, 0.0115], "black", 14)
		way = np.array([-0.25, -0.35 if drop else -0.02, 0.9])
		for by in (-0.009, 0.009) if drop else (0.0,):      # the upper one splits in two
			make.tube("unit.cable", smooth([q + UP * by * 0.6 - way * 0.004, q + UP * by + way * 0.025, q + UP * by + way * 0.075, q + UP * (by - 0.02) + way * 0.13 + AFT * 0.02], 9), 0.0085, "white", 12)


def units(part):
	# What stands on and beside the coaming
	make, u = Maker(part), P["units"]
	slope = np.array([4.705 - 4.307, 1.019 - 0.911, 0]) / math.hypot(4.705 - 4.307, 1.019 - 0.911)
	n = np.array([-slope[1], slope[0], 0])
	g = np.array(u["green"])
	upright, ahead = np.array([0.36, 0.933, 0]), np.array([-0.933, 0.36, 0])      # it stands facing forward
	slope, n = upright, ahead
	make.block("unit.green", g, slope * 0.024, OUT * 0.0185, n * 0.007, "circuit", 0.002)
	make.block("unit.green.face", g + n * 0.009, slope * 0.014, OUT * 0.012, n * 0.004, "black", 0.003)
	for i in (-1, 1):
		for j in (-1, 1):
			make.turned("unit.green.screw", g + n * 0.007 + slope * 0.017 * i + OUT * 0.0135 * j, n, [(0, 0.003), (0.004, 0.0025)], "bare", 8, (False, True))
	make.block("unit.green.foot", g - upright * 0.018 - ahead * 0.012, upright * 0.014, OUT * 0.014, ahead * 0.006, "black", 0.002)
	make.tube("unit.cable", smooth([g + n * 0.016, g + n * 0.030 - slope * 0.02, g + [-0.065, -0.005, 0.020], [4.40, 0.948, -0.126]], 14), 0.0042, "bare", 8)
	b = np.array(u["black"])
	make.block("unit.black", b, AFT * 0.046, UP * 0.034, OUT * 0.016, "black", 0.005)
	make.block("unit.black.foot", b - UP * 0.04, AFT * 0.030, UP * 0.012, OUT * 0.012, "bay", 0.003)
	make.turned("unit.black.lens", b - OUT * 0.016 + [-0.02, 0.012, 0], -OUT, [(0, 0.006), (0.003, 0.005)], "bare", 12, (False, True))
	c = np.array(u["camera"])
	reach = canopy.wall(4.728, c[1], 0.02)      # on the windscreen's own frame, ahead of the lid's
	for k in range(4):
		make.block("unit.camera", c + UP * (0.018 - 0.012 * k), AFT * 0.020, OUT * (0.026 - 0.002 * (k % 2)), UP * 0.0048, "black", 0.006)
	make.block("unit.camera.body", c - UP * 0.047 + AFT * 0.004, UP * 0.022, OUT * 0.0225, AFT * 0.015, "duct", 0.004)
	make.block("unit.camera.label", c - UP * 0.046 - AFT * 0.0115, UP * 0.013, OUT * 0.016, AFT * 0.001, "white", 0.001)
	make.tube("unit.camera.arm", [c + UP * 0.005 + OUT * 0.02, [4.728, c[1] + 0.008, reach]], 0.007, "black", 10)
	make.tube("unit.cable", smooth([c - UP * 0.066, c - UP * 0.10 + OUT * 0.015, [4.77, 0.94, 0.375], [4.80, 0.80, 0.40]], 12), 0.003, "strut", 8)


# --- the pilot --------------------------------------------------------------------
# ANSUR II's median male, metres, as the F/A-18C's pilot (tools/fa18c, layout.pilot)
BODY = {"shoulder": 0.60, "neck": 0.68, "chest": 0.44, "waist": 0.22, "arm": 0.363, "fore": 0.3485, "thigh": 0.52, "shin": 0.42}


def limb(make, name, points, radii, finish, count=9):
	p = smooth(points, count)
	r = np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(radii)), radii)
	make.tube(name, p, r, finish, 16)


def pilot(part):
	make = Maker(part)
	up, ahead = np.array([*LEAN, 0]), np.array([-LEAN[1], LEAN[0], 0])
	seated = np.array([5.208, 0.415, 0])      # where the back meets the cushion
	at = lambda high, fore, z=0.0: seated + up * high + ahead * fore + OUT * z
	rows = []
	for high, wide, deep, power in ((-0.01, 0.15, 0.20, 2.6), (0.03, 0.188, 0.245, 2.6), (0.12, 0.185, 0.245, 2.5), (BODY["waist"], 0.172, 0.250, 2.4), (0.34, 0.172, 0.275, 2.4), (BODY["chest"], 0.180, 0.295, 2.4), (0.52, 0.190, 0.270, 2.5), (0.565, 0.186, 0.225, 2.5), (0.60, 0.160, 0.185, 2.3), (0.63, 0.115, 0.155, 2.1), (0.655, 0.080, 0.135, 2.0)):
		rows.append(ellipse(at(high, 0.004 + deep / 2), OUT * wide, ahead * deep / 2, 28, power))
	make.rings("pilot.trunk", rows, "suit")
	vest = []
	for high, wide, deep, power in ((0.16, 0.176, 0.250, 2.6), (0.17, 0.187, 0.272, 2.6), (0.30, 0.186, 0.292, 2.6), (0.42, 0.190, 0.312, 2.6), (0.52, 0.176, 0.290, 2.6), (0.575, 0.150, 0.235, 2.6), (0.585, 0.135, 0.215, 2.4)):
		vest.append(ellipse(at(high, 0.002 + deep / 2), OUT * wide, ahead * deep / 2, 28, power))
	make.rings("pilot.vest", vest, "vest")
	for z in (-1, 1):
		m = Maker(part, z)
		m.block("pilot.pouch", at(0.27, 0.300, 0.085), up * 0.050, OUT * 0.045, ahead * 0.018, "vest", 0.010)
		m.block("pilot.pouch", at(0.41, 0.312, 0.090), up * 0.040, OUT * 0.038, ahead * 0.014, "vest", 0.008)
		m.rings("pilot.strap", [[p + OUT * w + n_ for w, n_ in ((-0.021, ahead * 0), (-0.021, ahead * 0.004), (0.021, ahead * 0.004), (0.021, ahead * 0))] for p in smooth([at(0.18, 0.272, 0.05), at(0.32, 0.306, 0.062), at(0.45, 0.318, 0.078), at(0.545, 0.275, 0.088)], 10)], "webbing", smooth=False)
	helmet(part)
	neck = at(0.63, 0.10)
	c = np.array([*P["helmet"], 0.0])
	make.tube("pilot.neck", [neck - up * 0.02, neck + (c - neck) * 0.45, c - UP * 0.05], [0.082, 0.070, 0.068], "suit", 20)
	right, left = np.array([4.805, 0.575, 0.012]), np.array([4.905, 0.665, -0.305])
	for z, hand in ((1, right), (-1, left)):
		shoulder = at(0.548, 0.088, 0.205 * z)
		reach_ = hand - shoulder
		far = min(float(np.linalg.norm(reach_)), BODY["arm"] + BODY["fore"] - 0.02)
		d = reach_ / np.linalg.norm(reach_)
		along = (BODY["arm"] ** 2 - BODY["fore"] ** 2 + far**2) / (2 * far)
		bow = math.sqrt(max(BODY["arm"] ** 2 - along**2, 0))
		way = np.array([0.35, -0.80, 0.48 * z])
		way -= d * (way @ d)
		elbow = shoulder + d * along + way / np.linalg.norm(way) * bow
		lift = np.array([0.01, 0.015, -0.03 * z])
		limb(make, "pilot.arm", [shoulder + lift, (shoulder + elbow) / 2 + [0, 0.004, 0.006 * z], elbow], [0.072, 0.070, 0.062, 0.055, 0.052], "suit", 11)
		limb(make, "pilot.arm", [elbow + (elbow - hand) / np.linalg.norm(elbow - hand) * 0.02, elbow + (hand - elbow) * 0.45, hand - (hand - elbow) * 0.16], [0.052, 0.054, 0.046, 0.038], "suit", 9)
		w = (hand - elbow) / np.linalg.norm(hand - elbow)
		make.tube("pilot.glove", [hand - w * 0.085, hand - w * 0.05, hand - w * 0.01, hand + w * 0.03, hand + w * 0.05], [0.036, 0.034, 0.045, 0.042, 0.020], "glove", 14)
		hip, knee = at(0.085, 0.10, 0.095 * z), np.array([4.605, 0.585, 0.135 * z])
		ankle = np.array([4.32, 0.235, 0.13 * z])
		limb(make, "pilot.leg", [hip, (hip + knee) / 2 + [0, 0.012, 0], knee], [0.098, 0.094, 0.084, 0.070, 0.064], "suit", 11)
		limb(make, "pilot.leg", [knee + [0.01, 0.02, 0], (knee + ankle) / 2 + [0.02, 0.01, 0], ankle], [0.064, 0.062, 0.056, 0.044], "suit", 9)
		make.rings("pilot.boot", [ellipse(ankle + [s, h, 0], a, OUT * b, 16, 2.6) for s, h, a, b in ((0.055, 0.02, UP * 0.045, 0.040), (0.02, -0.015, UP * 0.060, 0.045), (-0.05, -0.02, UP * 0.045, 0.048), (-0.12, 0.0, UP * 0.030, 0.050), (-0.17, 0.02, UP * 0.018, 0.038))], "black")


def helmet(part):
	# The light blue helmet over its dark visor, the mask and its hose
	make = Maker(part)
	c = np.array([*P["helmet"], 0.0])
	size = np.array([0.150, 0.128, 0.126])      # its half length, height and breadth

	def ball(turn, high, by=0.0):      # a place on the shell: turn round from ahead, and up, radians
		p = np.array([-math.cos(high) * math.cos(turn), math.sin(high), math.cos(high) * math.sin(turn)])
		return c + p * (size + by)

	def rim(turn):      # how low the shell comes round the head: over the brow ahead, down over the ears to the nape
		away = abs((turn + math.pi) % (2 * math.pi) - math.pi)
		return math.radians(10 - 68 * float(shape.ease(away, 0.62, 0.98)))

	turns = np.linspace(0, 2 * math.pi, 44, endpoint=False)
	shares = np.linspace(0, 1, 13)
	outer = [[ball(t, rim(t) + (math.radians(88) - rim(t)) * k) for t in turns] for k in shares]
	inner = [[ball(t, rim(t) + (math.radians(88) - rim(t)) * k, -0.012) for t in turns] for k in (0.25, 0.0)]
	make.rings("pilot.helmet", [*inner, *outer], "helmet", (False, True))
	band = lambda a, b, low, high, by, finish, name, cols=17, rows_=7: make.rings(name, [[ball(t, v, y) for y, v_ in ((by, 0), (by - 0.006, 0)) for t, v in [(u, w) for u, w in zip(np.linspace(a, b, cols)[:: 1 if y == by else -1], np.full(cols, h))]] for h in np.linspace(low, high, rows_)], finish)
	band(-0.95, 0.95, math.radians(6), math.radians(52), 0.012, "helmet", "pilot.visor.cover")
	band(-0.82, 0.82, math.radians(-28), math.radians(7), 0.006, "visor", "pilot.visor")
	for z in (-1, 1):      # the ear cups and the visor's pivots
		m = Maker(part, z)
		m.turned("pilot.helmet.ear", c + [0.012, -0.040, 0.112], [0, -0.12, 1], [(0, 0.056), (0.008, 0.054), (0.014, 0.044), (0.016, 0.020)], "helmet", 24, (False, True))
		m.turned("pilot.visor.pivot", ball(1.0, 0.30, 0.006), [-0.6, 0.25, 0.8], [(0, 0.015), (0.008, 0.014), (0.010, 0.009)], "black", 14, (False, True))
		slot = np.linspace(0, 2 * math.pi, 20, endpoint=False)      # the dark oval on its side
		oval = lambda k, by: [ball(1.22 + 0.13 * k * math.cos(t), -0.02 + 0.27 * k * math.copysign(abs(math.sin(t)) ** 0.8, math.sin(t)), by) for t in slot]
		m.rings("pilot.helmet.slot", [oval(1.0, -0.002), oval(1.0, 0.003), oval(0.86, 0.0045)], "mask", (False, True))
	face = c + [-0.02, -0.055, 0]
	make.rings("pilot.face", [ellipse(face + [s, h, 0], UP * a, OUT * b, 18, 2.2) for s, h, a, b in ((0.06, 0.0, 0.085, 0.085), (-0.04, 0.0, 0.085, 0.082), (-0.085, 0.01, 0.060, 0.062), (-0.105, 0.015, 0.03, 0.035))], "cover")      # a dark cloth hood: no photo shows skin
	make.rings("pilot.neck", [ellipse(c + [0.035 + k * 0.012, -0.075 - k * 0.05, 0], AFT * (0.066 + 0.008 * k), OUT * (0.062 + 0.010 * k), 18, 2.1) for k in range(4)], "cover")
	m0 = c + [-0.125, -0.085, 0]
	make.rings("pilot.mask", [ellipse(m0 + [s, h, 0], a, OUT * b, 18, 2.4) for s, h, a, b in ((0.045, 0.015, [0.012, 0.058, 0], 0.052), (0.010, 0.005, [0.016, 0.052, 0], 0.047), (-0.018, -0.010, [0.018, 0.040, 0], 0.036), (-0.036, -0.022, [0.014, 0.026, 0], 0.024))], "mask")
	make.turned("pilot.mask.valve", m0 + [-0.030, -0.025, 0], [-0.8, -0.45, 0], [(0, 0.020), (0.014, 0.019), (0.016, 0.012)], "black", 18, (False, True))
	up, ahead = np.array([*LEAN, 0]), np.array([-LEAN[1], LEAN[0], 0])
	low = np.array([5.208, 0.415, 0]) + up * 0.22 + ahead * 0.335 + OUT * -0.11
	line = smooth([m0 + [-0.015, -0.055, 0.0], m0 + [-0.02, -0.12, -0.02], (m0 + low) / 2 + [-0.03, -0.01, -0.05], low, low + [0.06, -0.12, -0.07]], 34)
	make.tube("pilot.hose", line, [0.0165 + 0.0016 * (i % 2) for i in range(len(line))], "mask", 14)


def add(out):
	pit, glass, crew = Part(), Part(), Part()
	tub(pit)
	coaming(pit)
	panel(pit)
	display(pit, glass)
	units(pit)
	seat.build(pit, empty=False)
	pilot(crew)
	out["cockpit"], out["cockpit_combiner"], out["pilot"] = pit, glass, crew
