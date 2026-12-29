# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's landing gear. Each leg is laid out hanging free, extended, from
# facts.json; swing() then lays it stowed, which is how the model rests, and
# gives the turn that brings it down. parts.py owns the doors and the wells.
import math

import numpy as np

import airframe as shape
from mesh import turn, unit
from solids import box, lathe, plate, rod, smooth, tube

SPEC = shape.FACTS["gear"]
PORTWARD = np.array([0, -1.0, 0])   # a wheel's axis: positive rolls the aircraft forward


def swing(leg):
	# A leg's turn from extended to stowed: (pivot, axis, angle), the angle positive. The pivot is the
	# trunnion's where that stands off the leg's own line, else the leg's top
	one = SPEC[leg]
	return np.array(one["swing"].get("pivot", one["pivot"]), float), unit(one["swing"]["axis"]), math.radians(one["swing"]["angle"])


class Leg:
	# A leg's own frame, extended: distances down it from its pivot, aft of it and starboard of it
	def __init__(self, leg):
		one = SPEC[leg]
		self.pivot, self.foot = np.array(one["pivot"], float), np.array(one["foot"], float)
		self.down = unit(self.foot - self.pivot)
		self.out = unit(np.array([0, 1.0, 0]) - self.down * self.down[1])
		self.aft = np.cross(self.out, -self.down)
		self.aft *= np.sign(self.aft[0])
		self.length = float(np.linalg.norm(self.foot - self.pivot))

	def at(self, down, aft=0.0, out=0.0):
		return self.pivot + self.down * down + self.aft * aft + self.out * out

	def path(self, *points):
		return np.array([self.at(*p) for p in points])


class Lever:
	# The nose leg's trailing arm: pinned to the end of the shock strut's rod, its top held by a
	# link from the steering collar, so the axle swings back and up as the rod goes in. Places are
	# [down, aft] in the leg's frame. The pins are measured on a jet standing a little low on its leg
	def __init__(self):
		one = SPEC["nose"]["lever"]
		self.collar, self.link, self.axle = (np.array(one[k], float) for k in ("collar", "link", "axle"))
		self.rod = np.array([one["rod"], 0.0])
		self.long, self.short = float(np.linalg.norm(self.link - self.collar)), float(np.linalg.norm(self.link - self.rod))
		self.hang, self.top = one["hang"], one["top"]
		self.stand = self.reaching(one["stand"])

	def pose(self, rod):
		# With the rod's end that far down the leg: (the link's turn, the arm's turn, the axle), the turns
		# from the measured pose, down toward aft
		end = np.array([rod, 0.0])
		d = end - self.collar
		far = float(np.linalg.norm(d))
		x = (far**2 + self.long**2 - self.short**2) / (2 * far)
		n = np.array([d[1], -d[0]]) / far
		pin = self.collar + d / far * x + n * math.sqrt(self.long**2 - x**2)
		lean = lambda v: math.atan2(v[1], v[0])
		round_ = lambda a: (a + math.pi) % (2 * math.pi) - math.pi
		turn_ = round_(lean(pin - end) - lean(self.link - self.rod))
		c, s = math.cos(turn_), math.sin(turn_)
		return round_(lean(pin - self.collar) - lean(self.link - self.collar)), turn_, end + np.array([[c, -s], [s, c]]) @ (self.axle - self.rod)

	def reaching(self, axle):
		# The rod's place that puts the axle that far down the leg
		low, high = self.top, self.hang
		for _ in range(50):
			middle = (low + high) / 2
			low, high = (middle, high) if self.pose(middle)[2][0] < axle else (low, middle)
		return (low + high) / 2

	def rise(self, rod):
		# How far the axle stands up the leg from where it hangs: what the leg's drive reads
		return float(self.pose(self.hang)[2][0] - self.pose(rod)[2][0])

	def keys(self, count=13):
		# (rise, rod's travel, the link's turn, the arm's) through the stroke, from hanging
		first = self.pose(self.hang)
		rows = [(self.rise(r), self.hang - r, self.pose(r)[0] - first[0], self.pose(r)[1] - first[1]) for r in np.linspace(self.hang, self.top, count)]
		return np.array(rows).T


LEVER = Lever()
SPEC["nose"]["parked"], SPEC["nose"]["travel"] = LEVER.rise(LEVER.stand), LEVER.rise(LEVER.top)
SPEC["nose"]["wheel"]["middle"] = Leg("nose").at(*LEVER.pose(LEVER.hang)[2]).tolist()


def wheel(middle, radius, width, rim, grooves=4, outer=1, columns=56):
	# {name: (faces, finish)} for one wheel about a line across the aircraft: its
	# tyre, and its rim with the dished outer face on side `outer`
	h, shoulder = width / 2, width * 0.27
	depth = radius - rim
	belly = rim + depth * 0.46
	crown = lambda x: belly + (radius - belly) * (1 - abs(x / h) ** 2.5) ** (1 / 2.5)
	side = [(-h * 0.80, rim), (-h * 0.93, rim + depth * 0.14), (-h * 0.985, rim + depth * 0.30)] + [(-h * q, crown(h * q)) for q in (1, 0.985, 0.95, 0.89, 0.81, 0.71, 0.62)]
	tread = []
	for k in range(grooves):
		x = shoulder * (2 * (k + 0.5) / grooves - 1)
		tread += [(x - 0.006, crown(x - 0.006)), (x - 0.004, crown(x) - 0.007), (x + 0.004, crown(x) - 0.007), (x + 0.006, crown(x + 0.006))]
	profile = side + tread + [(-a, b) for a, b in side[::-1]]
	out = {"tyre": (lathe(middle, [0, 1, 0], profile, columns, 40), "tyre")}
	w, r = h * 0.80, rim
	# the outer face: a lip, a step down to the bead seat, a dished web and the hub's cap
	dish = [(-w, 0), (-w, r * 0.80), (-w * 0.98, r), (w * 0.98, r), (w * 1.02, r * 0.985), (w * 1.02, r * 0.93), (w * 0.80, r * 0.91), (w * 0.74, r * 0.80), (w * 0.52, r * 0.76), (w * 0.44, r * 0.62), (w * 0.60, r * 0.57), (w * 0.60, r * 0.50), (w * 0.46, r * 0.46), (w * 0.50, r * 0.33)]
	cap = [(w * 0.50, r * 0.33), (w * 0.86, r * 0.30), (w * 0.86, r * 0.25), (w * 0.80, r * 0.24), (w * 0.80, 0)]
	out["hub"] = (lathe(middle, [0, outer, 0], dish + [(w * 0.50, 0)], columns, 30), "hub")
	out["cap"] = (lathe(middle, [0, outer, 0], [(w * 0.4, 0)] + cap, 28, 30), "dark")
	bolts = []
	for q in np.linspace(0, 2 * math.pi, 10)[:-1]:
		p = np.asarray(middle, float) + [math.cos(q) * r * 0.69, outer * w * 0.44, math.sin(q) * r * 0.69]
		bolts += rod(p, p + [0, outer * w * 0.12, 0], r * 0.035, columns=8)
	out["bolts"] = (bolts, "hub")
	return out


def links(top, foot, long, forward):
	# The knee two links of one length meet at, between points given as (down, aft)
	a, b = np.array(top, float), np.array(foot, float)
	d = b - a
	half = float(np.linalg.norm(d)) / 2
	if long < half:
		raise ValueError(f"links of {long:.3f} m do not reach across {2 * half:.3f} m")
	n = unit(np.array([d[1], -d[0]]))
	n = n if (n[1] < 0) == forward else -n
	return (a + b) / 2 + n * math.sqrt(long**2 - half**2)


def main():
	# {node: [(name, faces, finish)]} for the starboard main leg, extended
	one, leg = SPEC["main"], Leg("main")
	at, down, out, aft, long = leg.at, leg.down, leg.out, leg.aft, leg.length
	nodes = {"strut": [], "link_upper": [], "link_lower": [], "oleo": [], "wheel": []}
	strut, oleo = nodes["strut"], nodes["oleo"]
	add = lambda node, name, faces, finish="strut_dark": nodes[node].append((name, faces, finish))
	add("strut", "cylinder", lathe(at(0), down, [(-0.13, 0), (-0.13, 0.085), (-0.10, 0.10), (0.02, 0.125), (0.63, 0.125), (0.65, 0.137), (0.72, 0.137), (0.74, 0.118), (1.02, 0.112), (1.04, 0.137), (1.14, 0.137), (1.16, 0.10), (1.16, 0)], 32))
	k = unit(one["swing"]["axis"])
	held = swing("main")[0]
	add("strut", "trunnion", lathe(held - k * 0.13, k, [(0, 0), (0, 0.055), (0.04, 0.055), (0.04, 0.075), (0.32, 0.075), (0.32, 0.055), (0.37, 0.055), (0.37, 0)], 24))
	add("strut", "trunnion.arm", rod(at(-0.02), held, 0.07, 0.055, columns=20, bevel=0.006))
	for side in (1, -1):
		add("strut", "web", plate([(0.02, 0.09), (0.02, 0.21), (0.10, 0.21), (0.50, 0.11), (0.50, 0.09)], at(0), down, out * side, 0.05, 0.006))
	top, low = one["brace"]["lug"]
	lug = at(top, low)
	add("strut", "lug", plate([(-0.09, 0.03), (0.09, 0.03), (0.045, -low - 0.0 if low > 0 else abs(low) + 0.03), (-0.045, abs(low) + 0.03)], at(top), down, -aft, 0.07, 0.006))
	d, x, y = one["ram"]["lug"]
	add("strut", "ram.lug", rod(at(d, x, 0), at(d, x, y - 0.05), 0.045, 0.034, columns=16, bevel=0.005))
	# the shock absorber's rod and the casting that carries the axle and the brake
	foot = long
	add("oleo", "piston", rod(at(0.71), at(foot - 0.12), 0.072, columns=28), "chrome")
	add("oleo", "casting", lathe(at(0), down, [(foot - 0.40, 0), (foot - 0.40, 0.085), (foot - 0.36, 0.10), (foot - 0.28, 0.10), (foot - 0.24, 0.088), (foot - 0.10, 0.095), (foot + 0.06, 0.095), (foot + 0.10, 0.07), (foot + 0.10, 0)], 28))
	hub = np.array(one["wheel"]["middle"], float)
	across = np.array([0, 1.0, 0])
	add("oleo", "axle", lathe(at(foot), across, [(-0.105, 0), (-0.105, 0.06), (-0.09, 0.070), (0.12, 0.070), (0.13, 0.055), (0.30, 0.055), (0.30, 0)], 24))
	add("oleo", "brake", lathe(at(foot), across, [(0.15, 0.06), (0.15, 0.17), (0.16, 0.20), (0.185, 0.20), (0.185, 0.222), (0.30, 0.222), (0.30, 0.06)], 40))
	for q in np.linspace(0, 2 * math.pi, 9)[:-1] + 0.2:
		p = at(foot) + np.array([math.cos(q) * 0.15, 0.15, math.sin(q) * 0.15])
		add("oleo", "brake.piston", rod(p - across * 0.045, p + across * 0.01, 0.026, columns=10, bevel=0.004))
	# the torque links ahead of it
	a, b, size = one["links"]["top"], [foot - one["links"]["foot"][0], one["links"]["foot"][1]], one["links"]["length"]
	knee = links(a, b, size, True)
	for name, (p, q), node in (("link.upper", (a, knee), "link_upper"), ("link.lower", (b, knee), "link_lower")):
		p, q = at(*p), at(*q)
		d = unit(q - p)
		far = float(np.linalg.norm(q - p))
		add(node, name, plate([(-0.03, -0.085), (far * 0.45, -0.055), (far + 0.028, -0.035), (far + 0.028, 0.035), (far * 0.45, 0.055), (-0.03, 0.085)], p, d, out, 0.036, 0.007))
		add(node, name + ".pin", rod(p - out * 0.10, p + out * 0.10, 0.024, columns=12))
	add("link_upper", "link.knee", rod(at(*knee) - out * 0.05, at(*knee) + out * 0.05, 0.028, columns=12))
	add("strut", "link.lug", box(at(a[0], a[1] * 0.65), (0.09, 0.13, 0.10), down, out, 0.01))
	add("oleo", "link.lug", box(at(b[0], b[1] * 0.65), (0.09, 0.13, 0.10), down, out, 0.01))
	# brake lines and wiring down the leg's inboard side
	for r, x, y, bow in ((0.009, -0.05, -0.135, 0.03), (0.008, 0.03, -0.140, 0.045), (0.007, 0.075, -0.125, 0.025)):
		add("strut", "hose", tube(smooth(leg.path((0.16, x, y), (0.59, x, y - 0.01), (0.89, x, y), (1.07, x, y - 0.015)), 18), r, 8), "rubber")
		add("oleo", "hose", tube(smooth(leg.path((foot - 0.62, x, y - 0.02), (foot - 0.45, x, y - bow), (foot - 0.28, x, y - bow * 0.8), (foot - 0.10, x, y - 0.005)), 16), r, 8), "rubber")
	for t in (0.41, 0.81, 1.05):
		add("strut", "clip", box(at(t, 0.01, -0.13), (0.03, 0.17, 0.03), down, aft, 0.004))
	add("oleo", "valve", box(at(foot - 0.20, -0.02, -0.105), (0.15, 0.12, 0.06), down, aft, 0.010))
	for name, (faces, finish) in wheel(hub, one["wheel"]["radius"], one["wheel"]["width"], one["wheel"]["rim"], 4).items():
		add("wheel", name, faces, finish)
	return nodes


def nose():
	# {node: [(name, faces, finish)]} for the nose leg, extended
	one, leg = SPEC["nose"], Leg("nose")
	at, down, out, aft, long = leg.at, leg.down, leg.out, leg.aft, leg.length
	nodes = {"strut": [], "steering": [], "link": [], "oleo": [], "arm": [], "wheel": []}
	add = lambda node, name, faces, finish="strut": nodes[node].append((name, faces, finish))
	add("strut", "barrel", lathe(at(0), down, [(-0.08, 0), (-0.08, 0.07), (-0.05, 0.088), (0.60, 0.088), (0.62, 0.100), (0.74, 0.100), (0.755, 0.080), (0.775, 0.080), (0.775, 0)], 28), "strut_dark")
	add("strut", "trunnion", lathe(at(0) - out * 0.27, out, [(0, 0), (0, 0.045), (0.05, 0.045), (0.05, 0.065), (0.49, 0.065), (0.49, 0.045), (0.54, 0.045), (0.54, 0)], 24), "strut_dark")
	lug = one["jack"]["lug"]
	add("strut", "jack.lug", plate([(-0.10, 0.05), (0.09, 0.05), (0.035, lug[1] + 0.035), (-0.035, lug[1] + 0.035)], at(lug[0]), down, aft, 0.06, 0.006), "strut_dark")
	# the steering unit: its case, a pair of cylinders fore and aft either side and the collar it turns
	t = one["steering"]
	add("strut", "steering.case", box(at(t, 0, 0), (0.11, 0.30, 0.24), down, out, 0.015), "strut_dark")
	for side in (1, -1):
		p, q = (at(*end, side * 0.105) for end in one["cylinder"])
		add("strut", "steering.cylinder", lathe(p, q - p, [(0, 0), (0, 0.036), (0.012, 0.045), (0.205, 0.045), (0.215, 0.034), (0.33, 0.034), (0.34, 0.045), (0.533, 0.045), (0.545, 0.036), (0.545, 0)], 18))
		add("strut", "steering.valve", box(at(t + 0.045, 0.02, side * 0.165), (0.07, 0.05, 0.16), down, out, 0.008), "strut_dark")
	# two landing and taxi lamps side by side ahead of the barrel, a little unlike in size
	for inner, outer, high, low in one["lamps"]["panels"]:
		middle = np.array([one["lamps"]["station"] + 0.035, (inner + outer) / 2, (high + low) / 2])
		size = (abs(outer - inner), high - low)
		add("strut", "lamp.case", box(middle, (*size, 0.07), out, [0, 0, 1], 0.012), "hub")
		cell = size[0] / 4
		for i in range(4):
			for j in range(max(1, int(round(size[1] / cell)))):
				p = middle + [-0.034, (i - 1.5) * cell * 0.9, ((j + 0.5) * cell - size[1] / 2) * 0.94]
				add("strut", "lamp.lens", lathe(p, [-1, 0, 0], [(0, 0), (0, cell * 0.43), (0.006, cell * 0.40), (0.012, cell * 0.22), (0.013, 0)], 10, 60), "lamp")
	add("strut", "lamp.bracket", box(at(0.42, -0.10, 0), (0.12, 0.30, 0.06), down, out, 0.01), "strut_dark")
	# what turns to steer: the lower collar, with the ears its link swings from
	lever = LEVER
	c, k, r, w = lever.collar, lever.link, lever.rod, lever.axle
	add("steering", "collar", lathe(at(0), down, [(0.765, 0), (0.765, 0.078), (0.775, 0.088), (0.89, 0.084), (0.90, 0.076), (0.955, 0.074), (0.965, 0.058), (0.98, 0.056), (0.98, 0)], 28), "strut_dark")
	for side in (1, -1):
		add("steering", "ear", plate([(c[0] - 0.055, -0.03), (c[0] - 0.035, c[1] - 0.025), (c[0] - 0.010, c[1] - 0.036), (c[0] + 0.022, c[1] - 0.030), (c[0] + 0.036, c[1]), (c[0] + 0.055, -0.03)], at(0, 0, side * 0.045), down, aft, 0.028, 0.004), "strut_dark")
		add("steering", "tow", rod(at(0.935, -0.02, side * 0.06), at(0.935, -0.02, side * 0.125), 0.012, columns=12, bevel=0.003))
		add("steering", "sensor", box(at(0.87, -0.01, side * 0.128), (0.075, 0.055, 0.050), down, out, 0.008), "strut_dark")
		add("steering", "sensor.foot", box(at(0.87, 0.0, side * 0.095), (0.045, 0.035, 0.040), down, out, 0.004), "strut_dark")
	add("oleo", "piston", rod(at(0.70), at(lever.hang - 0.03), 0.042, columns=24), "chrome")
	add("oleo", "eye", rod(at(lever.hang, 0, -0.026), at(lever.hang, 0, 0.026), 0.046, columns=24, bevel=0.005))
	# the link and the arm are laid as they were measured, then carried to where they hang
	sense = float(np.sign(np.cross(down, aft) @ out))
	linked, swung, _ = lever.pose(lever.hang)
	hung = lambda faces: moved(laid(faces, at(*r), out * sense, swung), down * (lever.hang - r[0]))
	link = lambda name, faces, finish="strut": add("link", name, laid(faces, at(*c), out * sense, linked), finish)
	arm = lambda name, faces, finish="strut": add("arm", name, hung(faces), finish)
	d = (k - c) / lever.long
	for side in (1, -1):   # two cheeks drawing in from the collar's pin to the tongue at the arm's
		a, b = at(*c, side * 0.074), at(*k, side * 0.0125)
		u = unit(b - a)
		v = unit((aft * d[0] - down * d[1]) - u * ((aft * d[0] - down * d[1]) @ u))
		far = float(np.linalg.norm(b - a))
		link("link", plate([(-0.030, -0.018), (-0.018, -0.034), (0.03, -0.050), (far * 0.75, -0.050), (far + 0.018, -0.034), (far + 0.032, 0), (far + 0.018, 0.028), (far * 0.7, 0.026), (0.03, 0.032), (-0.018, 0.030), (-0.030, 0.014)], a, u, v, 0.024, 0.004))
		link("link.boss", lathe(at(*c, side * 0.062), out * side, [(0, 0), (0, 0.034), (0.036, 0.034), (0.040, 0.030), (0.056, 0.030), (0.060, 0.026), (0.060, 0.013), (0.050, 0.013), (0.050, 0)], 20))
	middle = c + d * lever.long * 0.62
	link("link.web", box(at(middle[0] - 0.010 * d[1], middle[1] - 0.012), (0.075, 0.055, 0.050), down * d[0] + aft * d[1], out, 0.006))
	link("link.pin", rod(at(*k, -0.064), at(*k, 0.064), 0.017, columns=14, bevel=0.004))
	for side in (1, -1):
		arm("arm.clevis", plate(SPEC["nose"]["lever"]["clevis"], at(0, 0, side * 0.040), down, aft, 0.026, 0.006))
		arm("arm.cheek", plate(SPEC["nose"]["lever"]["cheek"], at(0, 0, side * 0.047), down, aft, 0.036, 0.007))
		arm("arm.bracket", plate(SPEC["nose"]["lever"]["bracket"], at(0, 0, side * 0.036), down, aft, 0.012, 0.002))
	arm("arm.pin", rod(at(*r, -0.075), at(*r, 0.075), 0.026, columns=16, bevel=0.005), "strut_dark")
	way = np.array(SPEC["nose"]["lever"]["arm"], float)
	line = smooth(leg.path(*way[:, :2]), 34)
	arm("arm", tube(line, np.interp(np.linspace(0, 1, 34), np.linspace(0, 1, len(way)), way[:, 2]), 22))
	p = SPEC["nose"]["lever"]["bracket"][-3]
	arm("arm.roller", rod(at(p[0] + 0.012, p[1] - 0.004, -0.060), at(p[0] + 0.012, p[1] - 0.004, 0.060), 0.011, columns=10), "strut_dark")
	arm("arm.clamp", box(at(1.174, -0.168), (0.088, 0.032, 0.136), down, aft, 0.006))
	for q in (1.146, 1.202):
		arm("arm.tow", box(at(q, -0.212), (0.020, 0.066, 0.056), down, aft, 0.004))
	arm("arm.tow.pin", rod(at(1.130, -0.226), at(1.218, -0.226), 0.009, columns=10), "strut_dark")
	hub, span = np.array(one["wheel"]["middle"], float), one["wheel"]["offset"]
	parked = at(*w)
	arm("axle", lathe(parked, out, [(-span - 0.10, 0), (-span - 0.10, 0.03), (-span + 0.06, 0.045), (-0.045, 0.045), (-0.045, 0.058), (0.045, 0.058), (0.045, 0.045), (span - 0.06, 0.045), (span + 0.10, 0.03), (span + 0.10, 0)], 20))
	# the guard behind the wheels: a plate on each end of the axle and the bars between them
	g = one["guard"]
	for side in (1, -1):
		arm("guard.plate", plate(g["plate"], parked + [0, side * g["offset"], 0], [1, 0, 0], [0, 0, 1], 0.012))
	for p in g["bars"]:
		q = parked + [p[0], 0, p[1]]
		arm("guard.bar", rod(q - [0, g["reach"], 0], q + [0, g["reach"], 0], 0.0085, columns=8))
	for r_, x, y in ((0.008, 0.05, 0.095), (0.007, 0.085, -0.095)):
		add("strut", "hose", tube(smooth(leg.path((0.05, x, y), (0.35, x + 0.02, y * 1.15), (0.62, x + 0.02, y * 1.2), (0.86, x, y * 1.25)), 18), r_, 8), "rubber")
		arm("hose", tube(smooth(leg.path((1.0, -0.115, y * 0.78), (1.11, -0.085, y * 0.86), (1.22, 0.0, y * 0.78), (1.32, 0.15, y * 0.60)), 16), r_, 8), "rubber")
	for side in (1, -1):
		for name, (faces, finish) in wheel(hub + [0, side * span, 0], one["wheel"]["radius"], one["wheel"]["width"], one["wheel"]["rim"], 3, side, 48).items():
			add("wheel", name, faces, finish)
	return nodes


def stood(which):
	# Where a leg's axle stands parked, starboard or on the middle
	leg = Leg(which)
	if which == "nose":
		return leg.at(*LEVER.pose(LEVER.stand)[2])
	return np.array(SPEC[which]["wheel"]["middle"], float) - leg.down * SPEC[which]["parked"]


def laid(faces, pivot, axis, angle):
	# Faces turned about an axis, their normals with them
	out = []
	for f in faces:
		g = f.copy()
		g[:, :3] = turn(f[:, :3], pivot, axis, angle)
		g[:, 3:6] = turn(f[:, 3:6], np.zeros(3), axis, angle)
		out.append(g)
	return out


def moved(faces, by):
	# Faces carried along
	return [np.concatenate([f[:, :3] + by, f[:, 3:]], 1) for f in faces]
