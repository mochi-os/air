# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's two exhaust nozzles: the ring of tiles behind the nacelle, eighteen
# outer petals with the seals between them, the inner flaps as far as the throat,
# and what is seen up the pipe. Each nozzle's moving parts are one node with a
# shape key, `closed`: every petal turns on its own hinge between the two shapes,
# and eighteen nodes a side would be drawn one by one. Numbers: facts.json, fittings.nozzle.
import math

import numpy as np

import mesh
from airframe import FACTS, ease
from mesh import Part
from shapes import Maker

F = FACTS["fittings"]["nozzle"]
SIDE = 1.257
COUNT = F["count"]


def axis(s):
	# The height of the engine's axis, which drops a little along the nozzle
	return -0.43 - 0.046 * float(ease(s, 19.4, 20.3))


def around(s, r, angle):
	return np.array([s, axis(s) + r * math.cos(angle), SIDE + r * math.sin(angle)])


class Plate:
	# One hinged plate: places by (along from the hinge, across, inward from its outer face)
	def __init__(self, hinge, tip, angle):
		(self.s, self.r), (s, r) = hinge, tip
		long = math.hypot(s - self.s, r - self.r)
		self.along = np.array([(s - self.s) / long, (r - self.r) / long])
		self.angle = angle

	def at(self, x, y, d):
		s, r = np.array([self.s, self.r]) + self.along * x - np.array([-self.along[1], self.along[0]]) * d
		return around(s, r, self.angle + y / r)

	def sheet(self, make, name, rows, thick, finish, columns=4, smooth=True):
		# rows: (along, half its width there, how far in)
		rings = []
		for x, half, d in rows:
			line = [half * k for k in np.linspace(-1, 1, columns + 1)]
			rings.append([self.at(x, y, d) for y in line] + [self.at(x, y, d + thick) for y in line[::-1]])
		make.rings(name, rings, finish, smooth=smooth)

	def box(self, make, name, x, y, d, finish):
		# x, y, d: each a pair of bounds
		make.rings(name, [[self.at(u, v, w) for v, w in ((y[0], d[0]), (y[1], d[0]), (y[1], d[1]), (y[0], d[1]))] for u in x], finish, smooth=False)


def moving(side, closed, like=None):
	# The petals, seals and inner flaps of one nozzle, open (0) or closed (1), its caps cut as those of the shape it is like
	part = Part()
	if like is not None:
		part.follows = like.cuts
	make = Maker(part, side)
	mix = lambda key: np.array(F[key][0]) + (np.array(F[key][1]) - np.array(F[key][0])) * closed
	hinge, tip = F["hinge"], mix("lip")
	long = F["length"]
	pitch = 2 * math.pi / COUNT
	wide = hinge[1] * pitch / 2 - 0.002
	narrow = F["width"] / 2
	for k in range(COUNT):
		p = Plate(hinge, tip, k * pitch)
		start = F["wedge"] * long
		edge = lambda x: wide * (1 - 0.03 * min(x / start, 1)) if x <= start else wide * 0.97 + (narrow - wide * 0.97) * (x - start) / (long - start)
		p.sheet(make, "petal", [(x, edge(x), 0) for x in (0, start * 0.5, start, (start + long) / 2, long)], 0.004, "petal", 5)
		for sign in (-1, 1):      # its stiffening edges, and the ribs that stand its lining off it
			make.rings("petal.edge", [[p.at(x, sign * (edge(x) - a), d) for a, d in ((0, 0.002), (0.004, 0.002), (0.004, 0.024), (0, 0.024))] for x in (0.03, start, long - 0.004)], "petal", smooth=False)
		for y in np.linspace(-0.85, 0.85, 5):
			p.box(make, "petal.rib", (long - 0.045, long + 0.004), (y * narrow * 0.94 - 0.002, y * narrow * 0.94 + 0.002), (0.003, 0.038), "petal")
		p.box(make, "petal.rail", (long - 0.010, long - 0.006), (-narrow * 0.92, narrow * 0.92), (0.003, 0.038), "petal")
		p.sheet(make, "lining", [(long - 0.29, 0.056, 0.050), (long - 0.10, 0.060, 0.040), (long + 0.022, 0.0625, 0.036)], 0.003, "lining", 4)
		for x in (0.30, 0.70):
			for y in (-0.36, 0.36):
				c, n = p.at(x * long, y * edge(x * long) * 2 * 0.72, 0), p.at(x * long, y * edge(x * long) * 2 * 0.72, -1)
				make.turned("petal.bolt", c - (n - c) * 0.002, n - c, [(0, 0.0095), (0.0035, 0.0085), (0.0036, 0.003)], "strut", sides=8, ends=(False, True))
		q = Plate(hinge, tip, (k + 0.5) * pitch)
		q.sheet(make, "seal", [(start * 0.7, 0.012, 0.026), (long * 0.6, 0.030, 0.026), (long - 0.02, 0.046, 0.024)], 0.003, "black", 2)
		q.sheet(make, "seal.lining", [(long - 0.285, 0.046, 0.056), (long - 0.10, 0.049, 0.046), (long + 0.018, 0.052, 0.042)], 0.003, "lining", 3)
		for x in (0.48, 0.66, 0.84):
			a = max(edge(long * 0.5) * 0 + (hinge[1] * pitch / 2 - edge(x * long)) + 0.012, 0.012)
			make.tube("seal.rod", [q.at(x * long, -a, 0.012), q.at(x * long, a, 0.012)], 0.006, "strut", sides=8)
		# the inner flaps: from their fixed hinge in to the throat, then out toward the lip
		throat, inner = mix("throat"), mix("inner")
		for which, a, b, half0, half1, over in (("converging", F["root"], throat, 0.094, 0.049, 0.5), ("diverging", throat, inner, 0.049, 0.052, 1.0)):
			f = Plate(a, b, k * pitch)
			run = math.hypot(b[0] - a[0], b[1] - a[1])
			f.sheet(make, which, [(x * run, half0 + (half1 - half0) * x, 0) for x in (0, 0.5, 1)], 0.005, "flap", 4)
			g = Plate(a, b, (k + 0.5) * pitch)
			g.sheet(make, f"{which}.seal", [(x * run, h, -0.007) for x, h in ((0, 0.030 if which == "converging" else 0.026), (0.5, 0.030), (1, 0.034 if which == "converging" else 0.044))], 0.004, "flap", 3)
			if which == "diverging":
				f.box(make, "flap.vent", (run * 0.34, run * 0.43), (-0.020, 0.020), (0.004, 0.009), "black")
				f.box(make, "flap.window", (run * 0.50, run * 0.60), (-0.016, 0.016), (0.004, 0.008), "petal")
				f.box(make, "flap.bracket", (run - 0.030, run + 0.012), (-0.014, 0.014), (-0.026, 0.0), "lining")
				g.box(make, "flap.clip", (run - 0.020, run + 0.010), (-0.010, 0.010), (-0.022, -0.006), "lining")
				f.sheet(make, "flap.end", [(run - 0.004, half1 * 0.96, -0.004), (run + 0.004, half1 * 0.96, -0.004)], 0.012, "lining", 4)
	return part


def nozzle(side):
	# One nozzle's moving parts, open, with where each point stands closed
	part = moving(side, 0.0)
	shut = moving(side, 1.0, part)
	if part.faces != shut.faces:
		raise RuntimeError("the nozzle's two shapes are not the same mesh")
	part.shut = {"closed": np.array(shut.vertices)}
	return part


def fixed(part, side):
	# What does not move: the ring of tiles, and what is seen up the pipe
	make = Maker(part, side)
	turn = np.arange(72) * 2 * math.pi / 72
	ring = lambda s, r: [around(s, r, t) for t in turn]
	(s0, r0), (s1, r1) = F["tiles"]
	make.rings("tiles", [ring(s0 - 0.05, r0 - 0.004), ring(s0, r0), ring((s0 + s1) / 2, (r0 + r1) / 2 + 0.001), ring(s1, r1), ring(s1 + 0.004, r1 - 0.012), ring(s1 - 0.08, r1 - 0.012)], "metal", ends=(False, False))
	for k in range(COUNT):
		t = k * 2 * math.pi / COUNT
		p = Plate((s0, r0 + 0.0012), (s1, r1 + 0.0012), t)
		p.box(make, "tile.slot", (0.008, F["slot"]), (-0.006, 0.006), (0, 0.006), "black")
		for y in (-0.085, 0.085):
			for x in (0.10, 0.27, 0.43):
				c, n = p.at(x, y, 0.001), p.at(x, y, -1)
				make.turned("tile.bolt", c, n - c, [(0, 0.0085), (0.003, 0.0075), (0.0031, 0.003)], "strut", sides=8, ends=(False, True))
	s, r = F["root"]
	make.rings("shroud", [ring(s1 - 0.004, r1 - 0.013), ring((s + s1) / 2, r + 0.075), ring(s + 0.02, r + 0.055), ring(s + 0.018, r + 0.004)], "black", ends=(False, False), inward=True)
	line = [(s + 0.03, r + 0.05), (s + 0.02, r + 0.006)]
	waves = np.linspace(s + 0.01, 17.85, 49)      # the liner's corrugations
	line += [(x, r - 0.004 + 0.007 * math.cos(i * math.pi / 2)) for i, x in enumerate(waves)]
	line += [(17.62, r - 0.02)]
	make.rings("liner", [ring(x, y) for x, y in line], "pipe", ends=(False, False), inward=True)
	mesh.cap(part, make.name("liner.back"), make.place(np.array(ring(17.62, r - 0.02))), "black", make.place(around(17.0, 0, 0)))
	middle = around(17.62, 0, 0)
	make.turned("cone", middle, [1, 0, 0], [(0, 0.23), (0.10, 0.215), (0.17, 0.175), (0.20, 0.12), (0.205, 0.022)], "pipe", sides=40)
	make.turned("cone.hole", middle + [0.2045, 0, 0], [1, 0, 0], [(0, 0.018), (0.0015, 0.018)], "dark", sides=20)
	for radius, thick, x in ((0.225, 0.020, 0.20), (0.385, 0.024, 0.24)):      # the flame holder's two gutters and its arms
		make.torus("gutter", middle + [x, 0, 0], [1, 0, 0], [(thick * math.cos(t), radius + thick * 0.8 * math.sin(t)) for t in np.arange(8) * math.pi / 4], "holder", 48)
	for k in range(F["arms"]):
		t = (k + 0.5) * 2 * math.pi / F["arms"]
		out = np.array([0, math.cos(t), math.sin(t)])
		over = np.array([0, -math.sin(t), math.cos(t)])
		for a, b, w in ((0.235, 0.375, 0.017), (0.395, r - 0.02, 0.014)):
			make.rings("arm", [[middle + [0.19 + d, 0, 0] + out * q + over * e for d, e in ((0.030, 0), (0.0, w), (-0.045, w * 0.8), (-0.045, -w * 0.8), (0.0, -w))] for q in (a, b)], "holder", smooth=False)
