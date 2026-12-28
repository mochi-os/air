# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The wing's fold: the raised strip over its hinge, both ends opened into shallow boxes, and in them the knuckles, the
# lock's lugs and pins, the turning drives, covers and pipes. A place in an end is (station, share of the wing's depth
# down from its upper skin, distance into the wing from the joint), drawn starboard. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
import surfaces
from shapes import Maker

F, FOLD = shape.FACTS["fold"], surfaces.FOLD
GAP = 0.002
AXIS = [11.6, F["axis"], FOLD]
UP, OUT, AFT = np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), np.array([1.0, 0, 0])


def outline(y, back, sunk=0.0, tail=False):
	# The wing's section at a place out, between its hinges' coves; sunk: the box inside it, the skin's thickness in, its
	# ends upright behind the coves' deepest places; tail: the back edge where no drum turns behind it
	ring = surfaces.fixed([(y, False, tail, False)], back)[0]
	if sunk:
		_, hinges, r = surfaces.lips(y, back)
		a, b = hinges[0] + (r[0] + surfaces.GAP) * surfaces.swept(surfaces.slat_hinge, y) + sunk, hinges[1] - (r[1] + surfaces.GAP) * surfaces.swept(back, y) - sunk
		b = float(tail(y)) - sunk if tail else b
		top = 45                                                       # surfaces.fixed's count along either face
		aft, fore = np.arange(top, top + 9), np.arange(2 * top + 9, len(ring))
		s = np.clip(ring[:, 0], a, b)
		s[aft], s[fore] = b, a
		m, h = surfaces.height(s, y)
		share = np.concatenate([np.ones(top), np.linspace(1, -1, 11)[1:-1], -np.ones(top), np.linspace(-1, 1, len(fore) + 2)[1:-1]])
		ring[:, 0], ring[:, 1] = s, m + (h - sunk) * share
	return ring


class End:
	# One end of the fold: way -1 the fixed wing's, 1 the folding panel's
	def __init__(self, part, sign, way):
		self.make, self.way, self.back = Maker(part, sign), way, surfaces.flap_hinge if way < 0 else surfaces.aileron_hinge

	def at(self, s, down, deep):
		m, h = (float(v) for v in surfaces.height(s, FOLD))
		return np.array([s, m + h - 2 * h * down, FOLD + self.way * deep])

	def ring(self, deep, sunk=0.0):
		return outline(FOLD + self.way * deep, self.back, sunk, surfaces.beside if self.way < 0 else False)

	def box(self, name, s, down, deep, long, tall, thick, finish, chamfer=0.003):
		self.make.block(name, self.at(s, down, deep), AFT * long / 2, UP * tall / 2, OUT * thick / 2, finish, chamfer)

	def line(self, name, points, radius, finish, sides=8):
		self.make.tube(name, [self.at(*p) for p in points], radius, finish, sides=sides)


def shell(end):
	# The end's own edge, the walls inside it and the floor of the box
	make, floor = end.make, F["floor"]["fixed" if end.way < 0 else "folding"]
	middle = make.place(end.at(11.6, 0.5, floor / 2))
	facing = make.place(-OUT * end.way) - make.place(np.zeros(3))
	mesh.loft(make.part, make.name("fold.edge"), make.place(np.array([end.ring(GAP), end.ring(GAP, F["skin"])])), "metal", closed=True, facing=facing, smooth=False)
	mesh.loft(make.part, make.name("fold.wall"), make.place(np.array([end.ring(GAP, F["skin"]), end.ring(floor, F["skin"])])), "well", closed=True, inside=middle, inward=True, smooth=False)
	mesh.lid(make.part, make.name("fold.floor"), make.place(end.ring(floor, F["skin"])), "well", make.place(end.at(11.6, 0.5, floor + 1.0)))
	if end.way < 0:                                  # the rubber across the joint, all round just under the skin
		from wells import inset
		ring, rows = end.ring(0.0), []
		for sunk, out in ((0.002, -GAP), (0.002, GAP * 0.8), (0.004, GAP * 0.8), (0.004, -GAP)):
			line = inset(ring[:, :2], sunk)
			rows.append(np.column_stack([line, ring[:, 2] + out]))
		for name, a, b, looks in (("outer", 0, 1, False), ("edge", 1, 2, None), ("inner", 2, 3, True)):
			pair, kind = make.place(np.array([rows[a], rows[b]])), {"facing": facing} if looks is None else {"inside": middle, "inward": looks}
			mesh.loft(make.part, make.name(f"fold.seal.{name}"), pair, "seal", closed=True, smooth=False, **kind)
	return floor


def strip(part, sign):
	# The cover over the hinge, inboard of the joint: flush along its inner side, a low step along its outer one
	f, rows = F["strip"], []
	for y in np.linspace(f["inner"], FOLD - GAP, 7):
		u = (y - f["inner"]) / (FOLD - GAP - f["inner"])
		(first, last), _, _ = surfaces.lips(y, surfaces.flap_hinge)
		s = np.linspace(first + 0.006, last - 0.006, 40)
		m, h = surfaces.height(s, y)
		crest = np.interp(s, *np.array(f["crest"]).T) - (m + h)          # what stands over the hinge, and never less than a step
		crest = 0.5 * (crest + f["rise"] + np.hypot(crest - f["rise"], 0.004))
		rise = 0.0012 + (crest - 0.0012) * u * u * (3 - 2 * u)
		rows.append(np.concatenate([np.stack([s, m + h + rise, np.full(40, y)], -1), np.stack([s, m + h - 0.003, np.full(40, y)], -1)[::-1]]))
	from parts import solid
	side = "left" if sign < 0 else "right"
	solid(part, f"fold_strip_{side}", np.array(rows) * [1, 1, sign], "skin", 0)


def oval(end, s, long, tall, floor):
	# A bolted cover on a box's floor
	h = float(surfaces.height(s, FOLD)[1]) * 2 * tall
	t = np.linspace(0, 2 * math.pi, 28, endpoint=False)
	c, power = end.at(s, 0.52, floor), 2 / 3.4
	edge = lambda k: np.stack([long / 2 * k * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** power, h / 2 * k * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** power, 0 * t], 1)
	end.make.rings("fold.cover", [c + edge(k) - OUT * end.way * p for k, p in ((1, -0.002), (1, 0.004), (0.96, 0.006))], "metal", ends=(False, True), smooth=False)
	for p in edge(0.86)[::2]:
		end.make.turned("fold.bolt", c + p - OUT * end.way * 0.005, -OUT * end.way, [(0, 0.004), (0.003, 0.0035)], "dark", sides=6, ends=(False, True))


def knuckles(ends):
	# By turns on either end, a bright pin through each run of them
	k = F["knuckles"]
	pitch = (k["to"] - k["from"]) / k["count"]
	for i in range(k["count"]):
		end, s = ends[i % 2], k["from"] + i * pitch
		end.make.turned("fold.knuckle", [s + 0.006, AXIS[1], FOLD], AFT, [(0, k["radius"]), (pitch - 0.012, k["radius"])], "dark", sides=12)
		middle = s + pitch / 2
		root = end.at(middle, 0.10, 0.022)
		end.make.plate("fold.leaf", [[middle + a, h, y] for a, h, y in ((-pitch * 0.4, AXIS[1] - 0.004, FOLD + end.way * 0.002), (pitch * 0.4, AXIS[1] - 0.004, FOLD + end.way * 0.002), (pitch * 0.4, root[1], root[2]), (-pitch * 0.4, root[1], root[2]))], UP * 0.006, "metal")
	ends[0].make.tube("fold.pin", [[k["from"], AXIS[1], FOLD], [k["to"], AXIS[1], FOLD]], k["radius"] * 0.55, "chrome", sides=8)


def lugs(inner, outer):
	# The lock along the foot: forks on the fixed end with a bright pin drawn back in each, tongues on the panel's
	p = F["pins"]
	for i in range(p["count"]):
		s = p["from"] + i * p["pitch"]
		for d in (-0.024, 0.024):
			inner.box("fold.fork", s + d, 0.84, 0.040, 0.014, 0.034, 0.070, "metal", 0.005)
		inner.line("fold.lock", [(s - 0.075, 0.84, 0.030), (s - 0.036, 0.84, 0.030)], 0.008, "chrome", 12)
		inner.box("fold.guide", s - 0.085, 0.84, 0.045, 0.030, 0.028, 0.050, "metal", 0.005)
		outer.box("fold.tongue", s, 0.84, 0.032, 0.022, 0.034, 0.056, "metal", 0.006)
	first, last = p["from"] - 0.10, p["from"] + p["pitch"] * (p["count"] - 1) - 0.07
	inner.line("fold.rod", [(s, 0.70, 0.052) for s in np.linspace(first, last, 12)], 0.006, "chrome")


def drives(inner, outer):
	# The turning drives, coaxial with the hinge: a drum on the fixed end and the arm it turns on the panel's
	for a, b in F["drive"]:
		s = (a + b) / 2
		for end, wear in ((inner, "metal"), (outer, "leg")):
			end.make.plate("fold.arm", [end.at(x, d, t) for x, d, t in ((a, 0.16, 0.016), (b, 0.16, 0.016), (b - 0.02, 0.58, 0.050), (a + 0.02, 0.58, 0.050))], OUT * 0.014, wear)
			for x in (a + 0.035, s, b - 0.035):
				end.make.turned("fold.bolt", end.at(x, 0.42, 0.030), -OUT * end.way, [(0, 0.007), (0.008, 0.007)], "dark", sides=6, ends=(False, True))
		inner.line("fold.shaft", [(a - 0.30, 0.34, 0.070), (a, 0.34, 0.070)], 0.009, "chrome", 10)
		inner.box("fold.gearbox", a - 0.05, 0.36, 0.072, 0.07, 0.060, 0.050, "dark", 0.010)


def add(out):
	# Both wings' folds, in the nodes that carry their two ends
	for name, sign in (("right", 1), ("left", -1)):
		inner, outer = End(out["body"], sign, -1), End(out[f"wing_{name}"], sign, 1)
		strip(out["body"], sign)
		for end in (inner, outer):
			floor = shell(end)
			for s in F["webs"]:
				d = 2 * float(surfaces.height(s, FOLD)[1])
				end.box("fold.web", s, 0.5, floor - 0.012, 0.014, d * 0.80, 0.030, "well", 0.002)
			for s, long, tall in F["covers"]:
				oval(end, s, long, tall, floor)
			for s, r, down, drift, wear in F["pipes"]:
				end.line("fold.pipe", [(s, 0.13, r + 0.004), (s + drift * 0.4, down * 0.55, r + 0.012), (s + drift, down * 0.9, floor * 0.6), (s + drift, down, floor + 0.01)], r, wear)
		knuckles((inner, outer))
		lugs(inner, outer)
		drives(inner, outer)
