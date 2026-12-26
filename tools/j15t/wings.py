# The J-15T's outer wing beyond its plain panels: the double slotted flaps, their
# brackets, the wing tip's launcher and lamps. Places in the measuring frame
# (frame.py), metres, drawn as the starboard wing
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import numpy as np  # noqa: E402

import airframe as shape  # noqa: E402
from airframe import FACTS, FLAP, GAP, SPLIT, TRAILING, ease, wing  # noqa: E402
from mesh import Part, cap, ladder, loft  # noqa: E402
from shapes import Maker  # noqa: E402
from wells import metres  # noqa: E402

WING, RAIL, F = FACTS["wing"], FACTS["rail"], FACTS["fittings"]["wing"]
SIDES = {"right": 1, "left": -1}
SLOT = F["slot"]      # the aft element's round nose and the lip and cove it stows in
MAIN = 13             # columns along a skin


def solid(part, name, rings, side, finish="skin"):
	# A closed loft shut at both ends by rungs from its first column round
	p = metres(np.asarray(rings, float) * [1, 1, side])
	loft(part, name, p, finish, closed=True)
	for ring, end in ((p[0], "in"), (p[-1], "out")):
		ladder(part, f"{name}.{end}", ring, 0, finish if isinstance(finish, str) else "skin", p.mean((0, 1)))


def bow(a, b, by, count):
	# From a to b on a half ellipse standing out `by`, both ends left out
	t = np.linspace(0, math.pi, count + 2)[1:-1, None]
	return a + (b - a) * (1 - np.cos(t)) / 2 + np.array([by, 0]) * np.sin(t)


def nose(z, grow, count, stop=0.0):
	# The aft element's nose from its top behind the lip to its foot ahead of the
	# split: a quarter ellipse, drawn `grow` larger for the cove round it, stopped
	# `stop` above the foot
	s, long_ = float(SPLIT(z)), SLOT["lip"] - SLOT["foot"]
	upper, lower = float(wing(s + SLOT["lip"], z, 1)) - SLOT["step"] + grow, float(wing(s + SLOT["foot"], z, -1))
	t = np.linspace(0, math.acos(stop / (upper - lower)), count)
	return np.stack([s + SLOT["lip"] - (long_ + grow) * np.sin(t), lower + (upper - lower) * np.cos(t)], 1)


def fore(z):
	# The flap's fore element at one place along the wing, from the lip's edge
	# forward over the top, round the front, back beneath and up the cove
	a, b, clear = float(FLAP(z)) + GAP, float(SPLIT(z)), SLOT["clear"]
	edge = b + SLOT["lip"]
	x = np.concatenate([np.linspace(edge, b + SLOT["foot"], MAIN), np.linspace(b + SLOT["foot"], a, MAIN)[1:]])
	upper = np.stack([x, wing(x, z, 1)], 1)
	cove = nose(z, clear, MAIN)
	x = np.linspace(cove[-1, 0], a, MAIN)[1:]
	lower = np.stack([x, wing(x, z, -1)], 1)
	half = np.linalg.norm(upper[-1] - lower[-1]) / 2
	ring = np.vstack([upper, bow(upper[-1], lower[-1], -0.7 * half, 5), lower[::-1], cove[::-1]])
	return np.concatenate([ring, np.full((len(ring), 1), z)], 1)


def aft(z):
	# The aft element, from its trailing edge forward over the top to the step
	# under the lip, down its round nose and back beneath
	a, b = float(SPLIT(z)) + SLOT["foot"], float(TRAILING(z))
	edge, round_ = float(SPLIT(z)) + SLOT["lip"] + 0.004, 0.014
	x = np.linspace(b, edge, MAIN)
	upper = np.stack([x, wing(x, z, 1)], 1)
	front = nose(z, 0.0, MAIN, round_)
	t = np.linspace(0, math.pi / 2, 5)[1:]
	(s, h), last = front[-1], a + round_
	foot = np.stack([s + (last - s) * (1 - np.cos(t)), h - (h - float(wing(last, z, -1))) * np.sin(t)], 1)
	x = np.linspace(last, b, 2 * MAIN)[1:-1]
	lower = np.stack([x, wing(x, z, -1)], 1)
	ring = np.vstack([upper, front, foot, lower])
	return np.concatenate([ring, np.full((len(ring), 1), z)], 1)


def bracket(make, z, moving):
	# One of the four places the elements are joined: the arms on the fore one,
	# the slot and the seat on the aft, and a fairing under each
	split = float(SPLIT(z))
	a, lip = split + SLOT["foot"], split + SLOT["lip"]
	low, high = float(wing(a, z, -1)), float(wing(lip, z, 1)) - SLOT["step"]
	middle, c = (low + high) / 2, F["fairing"]
	if moving:
		half = F["cut"] / 2
		front = nose(z, 0.0015, 12)
		x = np.linspace(lip + F["notch"], lip + 0.004, 5)
		line = np.vstack([np.stack([x, wing(x, z, 1) + 0.0015], 1), front])
		rows = [np.concatenate([line, np.full((len(line), 1), z + way * half)], 1) for way in (1, -1)]
		loft(make.part, make.name("bracket.slot"), make.place(np.array(rows)), "dark", inside=make.place([lip + 0.3, middle, z]))
		x = np.linspace(lip + F["notch"] - 0.010, lip + 0.010, 5)
		seat = np.stack([x, wing(x, z, 1) + 0.003], 1)
		rows = [[[s, h - 0.004, z - 0.018], [s, h, z - 0.018], [s, h, z + 0.018], [s, h - 0.004, z + 0.018]] for s, h in seat]
		make.rings("bracket.seat", rows, "skin", smooth=False)
		p = front[6]
		make.tube("bracket.bolt", [[p[0] + 0.016, p[1], z - half * 0.8], [p[0] + 0.016, p[1], z + half * 0.8]], [0.018, 0.018], "bare", sides=12)
		rows = spindle(a + 0.02, a + float(np.interp(z, *zip(*sorted(zip(F["brackets"], F["lengths"]))))), z, c["half"], c["drop"])
	else:
		b = F["arm"]
		k = min((high - low) / 0.115, 1)      # the slot is half as deep at the outer bracket as at the inner
		for way in (1, -1):
			w = z + way * b["apart"]
			outline = [[a - 0.05, low + 0.030 * k, w], [a + b["reach"], low + 0.040 * k, w], [a + b["reach"], high - 0.018 * k, w], [a + 0.07, high - 0.018 * k, w], [a - 0.05, high - 0.040 * k, w]]
			make.plate("bracket.arm", outline, [0, 0, b["thick"]], "strut")
		make.tube("bracket.pin", [[a + b["reach"] - 0.03, middle, z - 0.024], [a + b["reach"] - 0.03, middle, z + 0.024]], [0.011, 0.011], "bare", sides=10)
		rows = spindle(a - 0.012, a - c["fore"], z, c["half"], c["drop"])
	make.rings("bracket.fairing", rows, "skin")


def spindle(blunt, sharp, z, half, drop):
	# Half a spindle under the wing, cut square at `blunt` and drawn out to nothing at `sharp`
	rows = []
	for t in np.linspace(0, 1, 12):
		s, k = blunt + (sharp - blunt) * t, max(1 - t**2.2, 0.004)
		rows.append([[s, float(wing(s, z, -1)) + 0.006 - (drop * k + 0.006) * math.sin(v) ** 0.8, z + half * k**0.8 * math.cos(v)] for v in np.linspace(0, math.pi, 15)])
	return rows


# --- the wing tip -----------------------------------------------------------------------
top, low, crease = (shape.curved(RAIL[k]) for k in ("top", "low", "crease"))


def rail():
	# The launcher's body: flat sided, its lower corners cut off, a blunt nose rounded in plan and a wedge aft
	first, last = RAIL["low"][0][0], RAIL["low"][-1][0]
	stations = np.unique(np.round(np.concatenate([first + 0.36 * np.linspace(0, 1, 14) ** 2, np.linspace(first + 0.36, 16.6, 12), np.linspace(16.6, 17.2, 9), np.linspace(17.2, 17.42, 6), np.linspace(17.42, last, 5)]), 4))
	out = []
	for s in stations:
		m = float(np.interp(s, *zip(*RAIL["middle"])))
		t = min((s - first) / RAIL["plan"], 1)
		half = RAIL["half"] * (0.16 + 0.84 * (1 - (1 - t) ** 2.4) ** (1 / 2.4))
		u, v = float(top(s)), float(low(s))
		u = max(u, v + 0.006)
		w = min(max(float(crease(s)), v + 0.001), u - 0.002)
		inset = min(RAIL["inset"], (w - v) * RAIL["inset"] / 0.07) * half / RAIL["half"]
		r = min(0.012, (u - w) / 3, half / 3)
		side = [(half - r, u), (half - 0.3 * r, u - 0.3 * r), (half, u - r), (half, w), (half - inset, v)]
		ring = [(y, m + x) for x, y in side] + [(y, m - x) for x, y in side[::-1]]
		out.append([[s, y, z] for y, z in ring])
	return np.array(out)


def foot(make, name, m, low, run, full):
	# The rail a missile's shoes run in, along a launcher's foot: two walls, their lips turned in under the shoes' flanges, the slot dark
	# between. m is its middle, low the foot's height, run where it starts, stands full, and ends
	a, b, c, d = run
	runs = ((a, 0.001), (b, 0.004), (b + 0.012, full), *((x, full) for x in np.linspace(b + 0.3, c - 0.3, 6)), (c - 0.02, full), (c, 0.004), (d, 0.003))
	for way in (1, -1):
		for piece, inner, outer, top in (("wall", 0.029, 0.034, lambda deep: 0.004), ("lip", 0.0185, 0.031, lambda deep: -0.6 * deep)):
			make.rings(f"{name}.{piece}", [[[s, float(low(s)) + y, m(s) + way * z] for y, z in ((top(deep), inner), (-deep, inner), (-deep, outer), (top(deep), outer))] for s, deep in runs], "black", smooth=False)
	rows = [[[s, float(low(s)) - 0.001, m(s) - 0.030], [s, float(low(s)) - 0.001, m(s) + 0.030]] for s in np.linspace(a, d, 12)]
	loft(make.part, make.name(f"{name}.slot"), make.place(np.array(rows)), "dark", facing=make.place([0, -1, 0]) - make.place([0, 0, 0]))


def seat():
	# Where a missile's mount stands on it: its station, its axis's height and side, and the rail's slope there
	s = RAIL["round"]
	return np.array([s, float(low(s)) - RAIL["below"], float(np.interp(s, *zip(*RAIL["middle"])))]), (float(low(s + 0.5)) - float(low(s - 0.5)))


def tip(part, side):
	make = Maker(part, side)
	grid = metres(rail() * [1, 1, side])
	name = f"rail_{'right' if side > 0 else 'left'}"
	loft(part, name, grid, "skin", closed=True)
	cap(part, name + ".fore", grid[0], "skin", grid[1].mean(0))
	cap(part, name + ".aft", grid[-1], "skin", grid[-2].mean(0))
	# What stands behind the wing's box between the launcher and the aileron, running out to a thin edge
	inner = F["inner"]
	hinge, last = float(FLAP(inner)) - 0.05, RAIL["low"][-1][0]
	rows = []
	for s in np.linspace(hinge, last, 10):
		t = float(ease(s, hinge, last))
		a, b = float(wing(min(s, float(TRAILING(inner)) - 0.01), inner, 1)), float(wing(min(s, float(TRAILING(inner)) - 0.01), inner, -1))
		u, v = a + (float(top(last)) - a) * t, b + (float(low(last)) - b) * t
		m = float(np.interp(s, *zip(*RAIL["middle"])))
		rows.append([[s, max(u, v + 0.012), inner], [s, max(u, v + 0.012), m], [s, float(low(s)) + 0.002, m], [s, min(v, float(low(s)) + 0.03), inner]])
	make.rings("tip.wedge", rows, "skin", smooth=False)
	m = lambda s: float(np.interp(s, *zip(*RAIL["middle"])))
	# The side lamp on its stepped base
	s, h = RAIL["lamp"]
	z = m(s) + RAIL["half"]
	oval = lambda by, k, back=0.0: [[s + back + 0.074 * k * math.cos(v), h + back * -0.05 + 0.036 * k * math.sin(v), z + by] for v in np.linspace(0, 2 * math.pi, 28, endpoint=False)]
	make.rings("lamp.base", [oval(-0.004, 1.0), oval(0.006, 1.0), oval(0.008, 0.97)], "skin", ends=(False, True))
	make.rings("lamp.step", [oval(0.006, 0.84), oval(0.016, 0.84), oval(0.018, 0.80)], "skin", ends=(False, True))
	rows = [oval(0.016 + 0.040 * math.sin(v), 0.72 * math.cos(v), -0.006 * math.sin(v)) for v in np.linspace(0, 1.5, 9)]
	make.rings("lamp.glass", rows, "starboard" if side > 0 else "port", ends=(False, True))
	# The discharger off the trailing edge
	(s0, h0, z0), long_ = RAIL["wick"], 0.10
	make.tube("tip.wick", [[s0 - 0.03, h0, z0], [s0 + 0.035, h0, z0]], [0.011, 0.009], "skin", sides=10)
	make.tube("tip.wick.rod", [[s0 + 0.03, h0, z0], [s0 + long_, h0, z0]], [0.005, 0.004], "black", sides=8)
	# The small lamp under the wing, a fairing behind it
	s, z = F["lamp"]
	h = float(wing(s, z, -1))
	rows = [[[s + 0.11 * t, h + 0.004 - (0.034 * (1 - t) ** 0.7 + 0.004) * math.sin(v), z + 0.020 * (1 - t) ** 0.6 * math.cos(v)] for v in np.linspace(0, math.pi, 13)] for t in np.linspace(0, 0.99, 9)]
	make.rings("under.fairing", rows, "skin")
	make.turned("under.lamp", [s + 0.004, h - 0.014, z], [-1, 0, 0], [(0, 0.017), (0.006, 0.0165)] + [(0.006 + 0.016 * math.sin(v), 0.0165 * math.cos(v)) for v in np.linspace(0.3, 1.5, 5)], "starboard" if side > 0 else "port", sides=16)


def add(out):
	# The flaps' two elements and the tip into {node: Part}
	fold, join, root = (WING[k] for k in ("fold", "junction", "flap_root"))
	spans = {"inner": np.linspace(root, fold - 0.006, 6), "outer": np.linspace(fold + 0.006, join - 0.005, 7)}
	for name, side in SIDES.items():
		for which, span in spans.items():
			for node, section in (("flap_trailing", fore), ("flap_aft", aft)):
				part = out[f"{node}_{which}_{name}"] = Part()
				solid(part, f"{node}_{which}_{name}", [section(float(z)) for z in span], side)
				make = Maker(part, side)
				for z in F["brackets"]:
					if span[0] < z < span[-1]:
						bracket(make, z, node == "flap_aft")
				if node == "flap_trailing":
					(z0, z1) = F["links"][which]
					a, b = float(SPLIT(z0)) + SLOT["foot"], float(SPLIT(z1)) + SLOT["foot"]
					make.tube("link", [[a - 0.04, float(wing(a, z0, -1)) + 0.045, z0], [b + 0.17, float(wing(b, z1, -1)) + 0.05, z1]], [0.012, 0.012], "black", sides=10)
					make.turned("link.eye", [b + 0.17, float(wing(b, z1, -1)) + 0.038, z1], [0, 1, 0], [(0, 0.016), (0.022, 0.016)], "bare", sides=12)
		tip(out[f"wing_{name}"], side)
		part = out[f"rail_{12 if side > 0 else 1}"] = Part()
		foot(Maker(part, side), "rail", lambda s: float(np.interp(s, *zip(*RAIL["middle"]))), low, RAIL["rail"], RAIL["deep"])
