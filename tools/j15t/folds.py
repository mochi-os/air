# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The wing's fold: both ends opened into shallow boxes, and in them the hinge,
# the lock pins and their lugs, the covers, pipes, links and the fold's drive.
# Places are (station, share of the wing's depth down from its upper skin,
# distance into the wing from the fold), drawn starboard, turned about for port.
import math

import numpy as np

import airframe as shape
import mesh
from airframe import FACTS, FLAP, GAP, SLAT
from mesh import fill, loft
from shapes import Maker
from wells import back

F, FOLD = FACTS["fold"], FACTS["wing"]["fold"]
AXIS = float(shape.wing(14.3, FOLD, 1)) - F["sunk"]      # the hinge's height
UP, OUT, AFT = np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([1.0, 0, 0])


class End:
	# One end of the fold: way -1 the fixed wing's, 1 the folding panel's
	def __init__(self, part, side, way):
		self.make, self.way = Maker(part, side), way

	def at(self, s, down, deep):
		top, low = float(shape.wing(s, FOLD, 1)), float(shape.wing(s, FOLD, -1))
		return np.array([s, top + (low - top) * down, FOLD + self.way * deep])

	def ring(self, deep, inset=0.0):
		# The end's outline at a depth, drawn in by the skin's thickness
		z = FOLD + self.way * deep
		grid = shape.strip([z], lambda z: SLAT(z) + GAP + 1.5 * inset, lambda z: FLAP(z) - GAP - 4 * inset, (0.75, -0.75))[0]
		if inset:      # each height a share of its own depth: an offset along the outline's normals comes out through the hollow the flap turns in
			top, low = (shape.wing(grid[:, 0], z, way) for way in (1, -1))
			grid[:, 1] = (top + low) / 2 + (grid[:, 1] - (top + low) / 2) * (1 - 2 * inset / (top - low))
		return grid

	def bar(self, s, wide, a, b, deep, proud, finish, name="fold.bar"):
		# An upright web on the box's floor, from one share of the depth to another
		rows = [[self.at(s - wide / 2, d, deep), self.at(s - wide / 2, d, deep - proud), self.at(s + wide / 2, d, deep - proud), self.at(s + wide / 2, d, deep)] for d in (a, b)]
		self.make.rings(name, rows, finish, smooth=False)

	def oval(self, s, down, long_, tall, deep, proud, finish, name="fold.cover", square=3.2, count=28):
		# A cover with round ends lying on the floor
		t = np.linspace(0, 2 * math.pi, count, endpoint=False)
		c = self.at(s, down, deep)
		shape_ = lambda k: np.stack([long_ / 2 * k * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** (2 / square), tall / 2 * k * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** (2 / square), 0 * t], 1)
		rows = [c + shape_(k) - OUT * self.way * p for k, p in ((1, -0.004), (1, proud), (0.96, proud + 0.002))]
		self.make.rings(name, rows, finish, ends=(False, True), smooth=False)
		return c

	def line(self, name, points, radius, finish, sides=8):
		p = np.array([self.at(*q) for q in points])
		if len(p) > 2:      # through the points on a smooth curve
			t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
			fine = np.linspace(0, t[-1], 5 * len(p))
			slope = np.gradient(p, t, axis=0)
			k = np.clip(np.searchsorted(t, fine, side="right") - 1, 0, len(t) - 2)
			d = (t[k + 1] - t[k])[:, None]
			u = ((fine - t[k])[:, None]) / d
			p = (2 * u**3 - 3 * u**2 + 1) * p[k] + (u**3 - 2 * u**2 + u) * d * slope[k] + (3 * u**2 - 2 * u**3) * p[k + 1] + (u**3 - u**2) * d * slope[k + 1]
		self.make.tube(name, p, radius, finish, sides=sides)

	def box(self, name, s, down, deep, long_, tall, thick, finish, chamfer=0.003):
		self.make.block(name, self.at(s, down, deep), AFT * long_ / 2, UP * tall / 2, OUT * thick / 2, finish, chamfer=chamfer)

	def crossing(self, s, radius, down, finish, drift=0.0, deep=0.055, sides=10):
		# This end's half of a pipe that runs over the hinge
		self.line("fold.pipe", [(s, 0.09, radius + 0.006), (s + drift * 0.3, down * 0.45, radius + 0.010), (s + drift, down * 0.85, deep * 0.6), (s + drift, down, deep + 0.03)], radius, finish, sides)


def shell(end):
	# The skin carried on to the crack, its edge, and the box inside it
	make, floor = end.make, F["floor"]["fixed" if end.way < 0 else "folding"]
	middle = lambda deep: make.place(end.at(14.2, 0.5, deep))
	skin = F["skin"]
	loft(make.part, make.name("fold.skin"), make.place(np.array([end.ring(0.022), end.ring(GAP)])), "skin", closed=True, inside=middle(0.013))
	loft(make.part, make.name("fold.edge"), make.place(np.array([end.ring(GAP), end.ring(GAP, skin)])), "bare", closed=True, facing=make.place(-OUT * end.way) - make.place(np.zeros(3)), smooth=False)
	loft(make.part, make.name("fold.wall"), make.place(np.array([end.ring(GAP, skin), end.ring(floor, skin)])), "bay", closed=True, inside=middle(floor / 2), inward=True, smooth=False)
	fill(make.part, make.name("fold.floor"), make.place(end.ring(floor, skin)), "bay", make.place(end.at(14.2, 0.5, floor + 1.0)))
	return floor


def slot(end, node):
	# The upper skin cut back along the hinge, which stands in a shallow tray there; from below the joint is a crack
	f, make = F["slot"], end.make
	(full, wide), turn = f["fixed" if end.way < 0 else "folding"], -1 if make.side < 0 else 1
	corners = [(f["from"], FOLD - end.way * 0.01), (f["to"], FOLD - end.way * 0.01), (f["to"], FOLD + end.way * wide), (full, FOLD + end.way * wide), (f["from"], FOLD + end.way * GAP)]
	top = lambda q: shape.wing(q[:, 0], FOLD, 1)
	near = lambda m, n: ((np.abs(np.asarray(n)[:, 2]) > 0.5) | (np.abs(back(m)[:, 2] * turn - FOLD) < 0.006)) & (np.abs(back(m)[:, 1] - top(back(m))) < np.where(np.abs(np.asarray(n)[:, 2]) > 0.5, 0.03, 0.007)) & (np.abs(back(m)[:, 2] * turn - FOLD) < 0.6) & (back(m)[:, 0] > f["from"] - 0.8) & (back(m)[:, 0] < f["to"] + 0.8)
	_, rest = mesh.window(node, corners, lambda v: back(v)[:, [0, 2]] * [1, turn], near)
	node.__dict__.update(rest.__dict__)
	rows = []
	for s in np.unique(np.concatenate([np.linspace(f["from"], f["to"], 30), [full]])):
		reach = GAP + 0.0005 + (wide - 0.001 - GAP) * min(1, (s - f["from"]) / (full - f["from"]))      # its rim just inside the cut
		rim, high, low = float(shape.wing(s, FOLD + end.way * reach, 1)), float(shape.wing(s, FOLD, 1)), 0.004
		rows.append([[s, h, FOLD + end.way * z] for z, h in ((reach, rim), (reach, high - f["deep"]), (GAP, high - f["deep"]), (GAP, high - f["deep"] - low), (reach + low, high - f["deep"] - low), (reach + low, rim - 0.001))])
	make.rings("fold.tray", rows, "dark", smooth=False)
	s, high = f["to"], float(shape.wing(f["to"], FOLD, 1))
	make.block("fold.tray.end", [s + 0.002, high - f["deep"] / 2 - 0.002, FOLD + end.way * (GAP + wide) / 2], AFT * 0.002, UP * (f["deep"] / 2), OUT * (wide - GAP) / 2, "dark", chamfer=0.0005)


def face(end, floor):
	# The plate ahead of the box, near the crack, its two openings dark
	make, deep = end.make, F["plate"]["deep"]
	a, b = F["plate"]["from"], F["plate"]["to"]
	top = [(s, F["plate"]["top"]) for s in np.linspace(a, b, 7)]
	low = [(s, 0.95) for s in np.linspace(b, a, 7)]
	make.plate("fold.plate", [end.at(s, d, deep) for s, d in top + low], OUT * 0.004, "rib")
	for s, wide in F["plate"]["openings"]:
		end.oval(s, 0.47, wide, 0.105, deep - 0.002, 0.0015, "dark", "fold.opening", 5.0)
	for s in (a + 0.02, b - 0.02):
		for d in (0.24, 0.45, 0.67, 0.88):
			make.turned("fold.rivet", end.at(s, d, deep - 0.002), -OUT * end.way, [(0, 0.005), (0.002, 0.004)], "strut", sides=8, ends=(False, True))


def arm(end, s, drift, down, size):
	# This end's half of a yellow swivel link: a cast arm from the hinge to a bolted flange
	make = end.make
	a, b = end.at(s, 0.06 + size * 1.3, 0.026), end.at(s + drift, down, 0.050)
	run = (b - a) / np.linalg.norm(b - a)
	wide = np.cross(run, OUT)
	wide /= np.linalg.norm(wide)
	rows = []
	for t, w, deep in ((0, 0.45, 0.6), (0.12, 0.62, 0.75), (0.5, 0.55, 0.8), (0.85, 0.75, 0.9), (1.0, 0.9, 0.7)):
		c = a + (b - a) * t
		n = np.cross(run, wide)
		rows.append([c + wide * size * w * 0.5 * math.cos(v) + n * size * deep * 0.32 * math.sin(v) for v in np.linspace(0, 2 * math.pi, 14, endpoint=False)])
	make.rings("fold.link", rows, "yellow")
	make.turned("fold.link.knuckle", end.at(s, 0.06 + size * 1.3, 0.026) - AFT * size * 0.45, AFT, [(0, size * 0.30), (size * 0.42, size * 0.30)], "yellow", sides=16)
	make.turned("fold.link.flange", b + OUT * end.way * 0.016, -OUT * end.way, [(0, size * 0.62), (0.010, size * 0.62), (0.012, size * 0.40), (0.026, size * 0.36)], "yellow", sides=24)
	make.bolts("fold.link.bolt", b + OUT * end.way * 0.006, -OUT * end.way, size * 0.51, 6, size * 0.075, 0.006, "bare")


def hinge(ends):
	# Knuckles by turns on either end, a bright pin through them
	h = F["hinge"]
	count = round((h["to"] - h["from"]) / h["pitch"])
	for i in range(count):
		s = h["from"] + i * h["pitch"]
		make = ends[i % 2].make
		make.turned("fold.knuckle", [s + 0.007, AXIS, FOLD], AFT, [(0, h["radius"]), (h["pitch"] - 0.022, h["radius"])], "black", sides=14)
		way = ends[i % 2].way
		wide = F["slot"]["fixed" if way < 0 else "folding"][1]
		leaf = [s + h["pitch"] / 2 - 0.004, AXIS - 0.004, FOLD + way * (wide + 0.002) / 2]
		make.block("fold.leaf", leaf, AFT * (h["pitch"] / 2 - 0.011), UP * 0.005, OUT * (wide - 0.002) / 2, "black", chamfer=0.002)
		make.turned("fold.leaf.bolt", leaf + UP * 0.004 + OUT * way * wide * 0.22, UP, [(0, 0.007), (0.004, 0.007), (0.0055, 0.005)], "bare", sides=8, ends=(False, True))
	ends[0].make.tube("fold.pin", [[h["from"], AXIS, FOLD], [h["to"], AXIS, FOLD]], h["radius"] * 0.72, "bare", sides=10)


def fixed(end, floor):
	# The inboard end: the lock pins along its foot, their rod, the valves and pipes over them
	make, pins = end.make, F["pins"]
	for i in range(pins["count"]):
		s = pins["from"] + i * pins["pitch"]
		end.line("fold.lock", [(s - 0.030, 0.89, 0.030), (s + 0.030, 0.89, 0.030)], 0.010, "bare", 12)
		for d in (-0.5, -0.30, 0.30, 0.5) if i == pins["count"] - 1 else (-0.5, -0.30, 0.30):
			end.box("fold.lug", s + d * pins["pitch"], 0.87, 0.045, 0.022 if abs(d) < 0.4 else 0.034, 0.040, 0.072, "black", 0.006)
	first, last = pins["from"] - 0.09, pins["from"] + pins["pitch"] * (pins["count"] - 1) + 0.09
	end.line("fold.rod", [(first, 0.73, 0.045), (last, 0.73, 0.045)], 0.006, "bare")
	for i in range(0, pins["count"], 2):
		end.box("fold.guide", pins["from"] + (i + 0.5) * pins["pitch"], 0.73, 0.060, 0.026, 0.026, 0.040, "strut")
	for s in (13.22, 13.72, 14.40, 14.62, 15.22, 15.30):
		end.bar(s, 0.022, 0.12, 0.80, floor, 0.030, "bay")
	end.box("fold.valve", 13.51, 0.30, 0.070, 0.070, 0.036, 0.05, "duct")
	end.line("fold.valve.stem", [(13.42, 0.30, 0.070), (13.475, 0.30, 0.070)], 0.011, "yellow", 12)
	end.line("fold.valve.out", [(13.545, 0.32, 0.070), (13.60, 0.42, 0.070), (13.68, 0.55, 0.075), (13.80, 0.55, 0.080)], 0.007, "strut")
	end.oval(13.93, 0.46, 0.16, 0.10, floor, 0.004, "strut", "fold.port", 2.6)
	end.oval(13.93, 0.46, 0.11, 0.06, floor - 0.004, 0.002, "dark", "fold.port", 2.6)
	end.box("fold.block", 14.04, 0.40, 0.070, 0.045, 0.075, 0.045, "strut", 0.012)
	end.line("fold.jack", [(14.05, 0.58, 0.072), (14.14, 0.58, 0.072)], 0.007, "chrome", 10)
	end.line("fold.jack", [(14.14, 0.58, 0.072), (14.26, 0.58, 0.072)], 0.019, "duct", 16)
	end.line("fold.jack", [(14.26, 0.58, 0.072), (14.31, 0.58, 0.072)], 0.010, "strut", 10)
	end.line("fold.accumulator", [(14.17, 0.27, 0.080), (14.27, 0.27, 0.080)], 0.014, "strut", 14)
	end.box("fold.plate", 14.695, 0.38, floor - 0.004, 0.100, 0.105, 0.008, "strut", 0.004)
	for x in (-0.042, -0.014, 0.014, 0.042):
		for y in (0.20, 0.56):
			make.turned("fold.rivet", end.at(14.695 + x, y, floor - 0.008), OUT, [(0, 0.004), (0.002, 0.003)], "bare", sides=8, ends=(False, True))
	end.box("fold.selector", 14.84, 0.40, 0.072, 0.052, 0.070, 0.05, "green", 0.010)
	end.box("fold.selector", 14.87, 0.62, 0.070, 0.070, 0.030, 0.04, "green", 0.008)
	end.line("fold.selector.pipe", [(14.86, 0.34, 0.066), (14.93, 0.36, 0.060), (14.93, 0.56, 0.060), (14.88, 0.60, 0.062)], 0.008, "strut", 10)
	for y in (0.28, 0.52):
		end.line("fold.selector.union", [(14.79, y, 0.070), (14.82, y, 0.070)], 0.010, "yellow", 10)
	for k, (y, deep, bow) in enumerate(((0.13, 0.060, 0.05), (0.18, 0.075, -0.06), (0.23, 0.088, 0.10))):
		points = [(s, y + bow * math.sin(3.1 * i + k), deep) for i, s in enumerate(np.linspace(13.24, 14.60, 9))]
		end.line("fold.pipe", points, 0.0045, "bare" if k != 1 else "strut", 7)


def folding(end, floor):
	# The panel's end: closed ribs with bolted covers, tabs for the pins along its foot
	make, pins = end.make, F["pins"]
	for i in range(pins["count"] + 1):
		s = pins["from"] + (i - 0.5) * pins["pitch"]
		end.box("fold.tab", s, 0.86, 0.030, 0.034, 0.044, 0.050, "strut", 0.006)
	for s, wide, tall in F["covers"]:
		c = end.oval(s, 0.55, wide, tall, floor, 0.004, "rib", square=3.6)
		n = 14 if wide > 0.12 else 6
		for v in np.linspace(0, 2 * math.pi, n, endpoint=False):
			x, y = (0.44 * k * abs(math.cos(v) if j == 0 else math.sin(v)) ** 0.62 * math.copysign(1, math.cos(v) if j == 0 else math.sin(v)) for j, k in enumerate((wide, tall)))
			make.turned("fold.cover.bolt", c + [x, y, -0.005], -OUT, [(0, 0.0045), (0.003, 0.0035)], "black", sides=8, ends=(False, True))
	for s in F["webs"]:
		end.bar(s, 0.030, 0.14, 0.97, floor, 0.022, "black")
		for y in (0.25, 0.42, 0.59, 0.76):
			make.turned("fold.rivet", end.at(s, y, floor - 0.022), -OUT, [(0, 0.005), (0.003, 0.004)], "strut", sides=8, ends=(False, True))


def drive(fixed_, folding_):
	# The fold's own crank: a broad forked bracket on the panel, its link's fork and seat on the wing
	a, b = F["drive"]
	middle, half = (a + b) / 2, (b - a) / 2
	for end, rows in ((folding_, ((0.80, 1.0, 0.050), (0.45, 1.0, 0.030), (0.20, 0.72, 0.022))), (fixed_, ((0.10, 0.72, 0.022), (0.32, 0.66, 0.026)))):
		outline = [end.at(middle + half * w, d, t) for d, w, t in rows] + [end.at(middle - half * w, d, t) for d, w, t in rows[::-1]]
		end.make.plate("fold.crank", outline, OUT * 0.016, "duct")
		for x in (-0.55, 0, 0.55):
			d = (0.02, 0.22) if end is folding_ else (0.30, 0.58)
			points = [end.at(middle + half * x, d[0], 0.024), end.at(middle + half * x, d[1], 0.024)]
			end.make.block("fold.crank.finger", (points[0] + points[1]) / 2, AFT * half * 0.17, (points[1] - points[0]) / 2, OUT * 0.012, "duct", chamfer=0.004)
	fixed_.line("fold.crank.pin", [(middle - half * 0.85, 0.50, 0.026), (middle + half * 0.85, 0.50, 0.026)], 0.012, "strut", 12)
	fixed_.box("fold.crank.seat", middle, 0.72, 0.050, half * 1.8, 0.070, 0.07, "black", 0.012)


def add(out):
	# Both wings' folds, in the nodes that carry their two ends
	for name, side in (("right", 1), ("left", -1)):
		for node, island in (("body", f"wing_inner_{name}.aft"), (f"wing_{name}", f"wing_{name}.fore")):
			part = out[node]
			keep = [i for i, v in enumerate(part.islands) if v != island]
			if len(keep) == len(part.islands):
				raise RuntimeError(f"{node} has no {island} to open")
			for field in ("faces", "finishes", "flat", "islands", "copies", "smooth"):
				setattr(part, field, [getattr(part, field)[i] for i in keep])
		inner, outer = End(out["body"], side, -1), End(out[f"wing_{name}"], side, 1)
		for end, fit in ((inner, fixed), (outer, folding)):
			floor = shell(end)
			slot(end, out["body"] if end is inner else out[f"wing_{name}"])
			face(end, floor)
			fit(end, floor)
			for s, r, down, drift, finish in F["pipes"]:
				end.crossing(s, r, down, finish, drift * (1 if end is inner else 0.4))
		for s, size in F["links"]:
			arm(inner, s, 0.035 * size / 0.05, 0.52, size)
			arm(outer, s, -0.010, 0.62, size)
		hinge((inner, outer))
		drive(inner, outer)
