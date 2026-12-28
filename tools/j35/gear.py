# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The landing gear. Each leg is drawn as it hangs in flight, from the photos facts.json names, and the build stows it:
# its nodes rest gear up, and the keys bring them back down. Places are metres aft of the nose tip, up, out.
import json, math, os

import numpy as np

from shapes import Maker, after, between, inset, rounded, turning
import mesh

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "facts.json")) as f:
	FACTS = json.load(f)["gear"]
UP, OUT = np.array([0, 1.0, 0]), np.array([0, 0, 1.0])
AHEAD = np.array([-1.0, 0, 0])
STILL = (np.eye(3), np.zeros(3))
SPAN = (0.10, 0.92)     # the part of gear.main over which a main leg moves; its wheel's door opens before and shuts after
SHRUNK = (0.45, 0.96)   # and the part over which its strut lets itself out
TWISTED = (0.04, 0.49)  # and over which its lower part turns in the trunk, from the wheel lying behind its door to standing


def point(s, h, z=0.0):
	return np.array([s, h, z], float)


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def eased(u, span=(0.0, 1.0)):
	# How far down a leg is at a drive's value: still outside its span, gentle at both ends of it
	t = min(1.0, max(0.0, (u - span[0]) / (span[1] - span[0])))
	return t * t * (3 - 2 * t)


def times(span=(0.0, 1.0), count=25):
	inside = np.linspace(*span, count).round(5).tolist()
	return sorted({0.0, *inside, 1.0})


class Rig:
	# One leg's nodes: where each hangs, how it stows, and its joint
	def __init__(self, side):
		self.side, self.stow, self.joints, self.parts = side, {None: STILL}, {}, {}

	def add(self, name, parent, axis, origin, stowed=0.0, drive=None, keys=None, motion="rotate"):
		# axis, origin: as the leg hangs. stowed: how far it turns or slides from hanging to
		# rest. keys: (drive, how far from hanging)
		base = self.stow[parent]
		own = turning(axis, stowed, origin) if motion == "rotate" else (np.eye(3), unit(axis) * stowed)
		self.stow[name] = after(base, own)
		place, way = base[0] @ np.asarray(origin, float) + base[1], base[0] @ unit(axis)
		place = place * [1, 1, self.side]
		if motion == "rotate":     # the frame mirrors the engine's, so a turn there runs the other way; a port one's axis is mirrored as a turn is
			way = way * ([1, 1, 1] if self.side > 0 else [-1, -1, 1])
			keys = [[u, stowed - v] for u, v in keys]
		else:
			way = way * [1, 1, self.side]
			keys = [[u, v - stowed] for u, v in keys]
		self.joints[name] = (motion, way, drive, [[round(float(u), 5), round(float(v), 6) + 0.0] for u, v in keys], place, parent)
		self.parts[name] = mesh.Part()
		return Maker(self.parts[name], self.side, self.stow[name])


def tyre(make, centre, radius, width, rim, grooves=(0.55, 0.18), side=1):
	# A tyre with its tread's grooves, turned about its axle. Its shoulder is the superellipse the main wheel's outline
	# in the photos fits; grooves: how far out each stands, as shares of the half width
	w, r = width / 2, radius
	k = 2 / FACTS["main"]["shoulder"]
	start = r * 0.642
	round_ = lambda t: (w * math.cos(t) ** k, start + (r - start) * math.sin(t) ** k)
	half = [(w * 0.80, rim), (w * 0.93, rim + 0.35 * (start - rim)), (w * 0.99, rim + 0.75 * (start - rim))]
	run = [round_(t) for t in np.linspace(0, math.pi / 2, 40)]
	edge = np.array(run)
	high = lambda u: float(np.interp(u, edge[::-1, 0], edge[::-1, 1]))
	marks = [(u, v) for u, v in run[::3] if all(abs(u - w * g) > 0.055 * w for g in grooves) and u > 0.01 * w]
	for g in grooves:
		for x, deep in ((0.034, 0.0), (0.026, 0.012), (-0.026, 0.012), (-0.034, 0.0)):
			marks.append((w * (g + x), high(w * (g + x)) - deep * r))
	half += sorted(marks, key=lambda q: -q[0])
	profile = [(-u, v) for u, v in half] + half[::-1]
	make.torus("tyre", centre, OUT, profile, "tyre", sides=72)


def linked(near, far, one, two, toward):
	# The elbow of two links between two places, bent toward a direction
	d = far - near
	reach = np.linalg.norm(d)
	along = (one**2 - two**2 + reach**2) / (2 * reach)
	side = toward - d * (toward @ d) / reach**2
	return near + d / reach * along + unit(side) * math.sqrt(max(one**2 - along**2, 0))


def links(rig, name, above, below, high, low, lengths, toward, up, travel, drive, size, wide=0.030, webs=(0.48, 0.40)):
	# The two links beside an oleo that keep its wheel straight, folding as it goes in.
	# toward: the way their knee stands out; up: the way the foot moves as the oleo goes in;
	# wide: how far apart the upper one's arms stand at the knee, so that what folds in there lies between them;
	# webs: how far along each one, upper and lower, the web between its arms stands, clear of what folds in beside it
	axis = unit(np.cross(toward, UP))
	flat = lambda v: v - axis * (v @ axis)
	elbow = linked(high, low, *lengths, toward)
	keys = {"upper": [], "lower": []}
	for u in np.linspace(0, travel, 9):
		foot = low + up * u
		knee = linked(high, foot, *lengths, toward)
		keys["upper"].append([u, between(flat(elbow - high), flat(knee - high), axis)])
		keys["lower"].append([u, between(flat(elbow - low), flat(knee - foot), axis)])
	upper = rig.add(f"{name}_link_upper", above, axis, high, 0.0, drive, keys["upper"])
	lower = rig.add(f"{name}_link_lower", below, axis, low, 0.0, drive, keys["lower"])
	w, t = size
	for make, a, b, share in ((upper, high, elbow, webs[0]), (lower, low, elbow, webs[1])):
		way = unit(b - a)
		side = np.cross(axis, way)
		inner = make is upper
		spread, tip = 0.055, wide if inner else 0.012
		for k in (-1, 1):      # two arms drawing together toward the knee
			near, far = a + axis * k * spread, b + axis * k * tip
			make.rings("arm", [[p + side * x * w * s + axis * y * t / 2 for x, y in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for p, s in ((near, 0.62), (near + (far - near) * 0.5, 0.5), (far, 0.45))], "leg", smooth=False)
			make.turned("arm.eye", near, axis, [(-t * 0.62, w * 0.78), (t * 0.62, w * 0.78)], "leg", sides=18)
		make.block("web", a + (b - a) * share, way * np.linalg.norm(b - a) * 0.10, side * w * 0.20, axis * 0.032, "leg", 0.004)
		gap = 0.041 if inner and wide > 0.04 else 0
		for k in (-1, 1) if gap else (0,):
			low_, high_ = (min(k * gap, k * (tip + t * 0.6)), max(k * gap, k * (tip + t * 0.6))) if gap else (-tip - t * 0.6, tip + t * 0.6)
			make.turned("eye", b, axis, [(low_, w * 0.60), (high_, w * 0.60)], "leg", sides=18)
		make.turned("pin", a, axis, [(-spread - t * 0.95, 0.011), (-spread - t * 0.85, 0.017), (spread + t * 0.85, 0.017), (spread + t * 0.95, 0.011)], "chrome", sides=12)
	upper.turned("knee", elbow, axis, [(-0.028 - wide, 0.012), (0.028 + wide, 0.012)], "chrome", sides=12)
	return upper, lower, elbow


def pivoted(rig, name, parent, axis, origin, target, now, drive, moments, stowed_at=0.0):
	# A member turning about an axis so that it always points at `now(u)`; drawn at u = 1
	flat = lambda v: v - axis * (v @ axis)
	keys, last = [], 0.0
	for u in sorted(moments, reverse=True):
		turn = between(flat(target - origin), flat(now(u) - origin), axis)
		turn += 2 * math.pi * round((last - turn) / (2 * math.pi))
		last = turn
		keys.append([u, turn])
	keys = keys[::-1]
	return rig.add(name, parent, axis, origin, keys[0][1], drive, keys)


def aimed(rig, name, parent, axis, origin, target, now, drive, moments):
	# A member on a universal joint, pointing at `now(u)` wherever that goes: an outer turn about an axis, and in
	# it an inner one square to that and to the member; drawn at u = 1. Both are named for the member
	axis = unit(axis)
	way = unit(target - origin)
	lean = unit(way - axis * (way @ axis))
	inner = np.cross(axis, lean)
	outer_keys, inner_keys, last = [], [], 0.0
	for u in sorted(moments, reverse=True):
		d = unit(now(u) - origin)
		turn = between(lean, d - axis * (d @ axis), axis)
		turn += 2 * math.pi * round((last - turn) / (2 * math.pi))
		last = turn
		outer_keys.append([u, turn])
		inner_keys.append([u, math.asin(way @ axis) - math.asin(max(-1.0, min(1.0, d @ axis)))])
	outer_keys, inner_keys = outer_keys[::-1], inner_keys[::-1]
	outer = rig.add(f"{name}_swivel", parent, axis, origin, outer_keys[0][1], drive, outer_keys)
	return outer, rig.add(name, f"{name}_swivel", inner, origin, inner_keys[0][1], drive, inner_keys)


def ram(rig, name, axis, root, lug, moved, drive, moments, radius, finish="metal", reach=0.045):
	# A ram in the plane square to an axis, from a fixed root to a lug that moves: its barrel swings, its rod slides in it.
	# Drawn as the lug stands at rest; moved(place, u): where a place that rides with the lug has gone
	axis, root, lug = unit(axis), np.asarray(root, float), np.asarray(lug, float)
	first = lug - root
	now = lambda u: moved(lug, u) - root
	stand = rig.add(name, None, axis, root, 0.0, drive, [[u, between(first, now(u), axis)] for u in moments])
	short, way = np.linalg.norm(first), unit(first)
	run = [np.linalg.norm(now(u)) - short for u in moments]
	barrel = short + min(0.0, *run) - reach
	if max(run) + 0.05 > barrel:
		raise ValueError(f"{name}'s rod leaves its barrel: {max(run):.3f} m out of {barrel:.3f}")
	at, r = lambda x: root + way * x, radius
	stand.turned("ram.eye", root - axis * r * 0.75, axis, [(0, r * 1.25), (r * 1.5, r * 1.25)], finish, sides=18)
	stand.tube("ram.barrel", [at(0.010), at(0.030), at(0.034), at(barrel - 0.03), at(barrel - 0.026), at(barrel)], [r * 0.75, r * 0.88, r * 0.9, r * 0.9, r, r], finish, sides=20)
	rod = rig.add(f"{name}_rod", name, way, root, 0.0, drive, [[u, d] for u, d in zip(moments, run)], motion="slide")
	rod.tube("ram.rod", [at(max(barrel - max(run) - 0.04, 0.03)), at(short - 0.012)], r * 0.6, "chrome", sides=16)
	rod.turned("ram.end", lug - axis * r * 0.75, axis, [(0, r * 1.25), (r * 1.5, r * 1.25)], finish, sides=18)


def bar(make, name, line, wide, deep, finish="leg", smooth=False):
	# A bar of rounded box section along a line of places. wide, deep: its half breadths across `out` and square to that, one
	# or each place's own
	p = np.asarray(line, float)
	run = np.gradient(p, axis=0) if len(p) > 2 else np.repeat([p[1] - p[0]], 2, 0)
	wide, deep = (np.broadcast_to(np.asarray(v, float), len(p)) for v in (wide, deep))
	rings = []
	for q, d, w, t in zip(p, run, wide, deep):
		d = unit(d)
		a = unit(OUT - d * (d @ OUT)) if abs(d @ OUT) < 0.95 else unit(AHEAD - d * (d @ AHEAD))
		b = np.cross(d, a)
		rings.append([q + a * w * x + b * t * y for x, y in ((1, 0.6), (0.7, 1), (-0.7, 1), (-1, 0.6), (-1, -0.6), (-0.7, -1), (0.7, -1), (1, -0.6))])
	make.rings(name, rings, finish, smooth=smooth)


def pinned(make, name, place, axis, half, eye, pin, finish="leg"):
	# An eye with its pin and the pin's nuts
	make.turned(f"{name}.eye", place, axis, [(-half, eye * 0.92), (-half + 0.004, eye), (half - 0.004, eye), (half, eye * 0.92)], finish, sides=22)
	make.turned(f"{name}.pin", place, axis, [(-half - 0.010, pin * 0.9), (-half - 0.008, pin), (half + 0.008, pin), (half + 0.010, pin * 0.9)], "chrome", sides=14)
	for k in (-1, 1):
		make.turned(f"{name}.nut", place + unit(axis) * k * (half + 0.002), unit(axis) * k, [(0, pin * 1.5), (0.006, pin * 1.5), (0.007, pin * 1.1), (0.012, pin)], "metal", sides=6)


def studded(make, name, centre, axis, radius, count, size, finish="metal", turn=0.0):
	make.bolts(name, centre, axis, radius, count, size, size * 0.9, finish, turn)


# --- the nose leg -------------------------------------------------------------
def nose():
	n, rig = FACTS["nose"], Rig(1)
	pivot, axle = point(*n["pivot"]), point(*n["axle"])
	floor = -0.285                       # how high the wheels' axle lies stowed: a tyre's radius over the doors
	reach = np.linalg.norm(axle - pivot)
	home = point(pivot[0] - math.sqrt(reach**2 - (floor - pivot[1]) ** 2), floor)
	turn = between(axle - pivot, home - pivot, OUT)
	moments = times()
	leg = rig.add("gear_nose_strut", None, OUT, pivot, turn, "gear.nose", [[u, turn * (1 - eased(u))] for u in moments])
	s, r = pivot[0], n["column"]
	at = lambda h, z=0.0, ahead=0.0: point(s - ahead, h, z)
	fore = AHEAD

	# the trunnion across the well, the yoke's two arms drawing in to the column, and the web between them
	leg.tube("trunnion", [pivot - OUT * 0.300, pivot + OUT * 0.300], 0.046, "leg", sides=20)
	for z in (-1, 1):
		leg.turned("trunnion.head", pivot + OUT * 0.262 * z, OUT, [(-0.026, 0.060), (-0.022, 0.064), (0.022, 0.064), (0.026, 0.060)], "leg", sides=22)
		bar(leg, "yoke", [pivot + OUT * 0.225 * z, at(-0.52, 0.185 * z), at(-0.68, 0.115 * z), at(-0.80, 0.052 * z)], [0.030, 0.032, 0.036, 0.040], [0.054, 0.058, 0.066, 0.078])
		leg.plate("yoke.web", [at(-0.40, 0.205 * z), at(-0.40, 0.03 * z), at(-0.46, 0.0), at(-0.74, 0.0), at(-0.70, 0.10 * z)], fore * 0.026, "leg")
	low, c = n["neck"][1], n["collar"]
	leg.tube("column", [at(-0.44), at(-0.60), at(-0.66), at(n["neck"][0]), at(n["neck"][0] - 0.004)], [0.050, 0.070, r, r, r + 0.006], "leg", sides=32)
	leg.turned("neck", at(n["neck"][0] + 0.010), -UP, [(0, r), (0.006, n["neck"][2]), (0.060, n["neck"][2]), (0.062, n["neck"][2] - 0.007), (0.110, n["neck"][2] - 0.007), (0.112, n["neck"][2]), (0.190, n["neck"][2]), (0.200, n["flange"][1] - 0.012), (0.215, n["flange"][1]), (0.226, n["flange"][1]), (0.228, 0.10)], "leg", sides=40)
	studded(leg, "neck.bolt", at(-1.176), fore, 0.0, 1, 0.010)
	for k in range(8):                    # lugs with bolts round the neck
		a = 2 * math.pi * (k + 0.5) / 8
		out = AHEAD * math.cos(a) + OUT * math.sin(a)
		leg.block("neck.lug", at(-1.235) + out * 0.112, out * 0.012, UP * 0.018, np.cross(out, UP) * 0.020, "leg", 0.004)
		leg.turned("neck.stud", at(-1.235) + out * 0.122, out, [(0, 0.010), (0.007, 0.010), (0.009, 0.006)], "metal", sides=6)
	# the brace's lug behind: a fork with its pin
	lug = point(*n["lug"])
	for z in (-0.052, 0.052):
		leg.slab("lug", [[p + OUT * (z + k) for p in (at(-1.02, 0, -0.07), lug + point(-0.03, 0.058), lug + point(0.030, 0.046), lug + point(0.052, 0.012), lug + point(0.048, -0.026), lug + point(0.010, -0.048), at(-1.29, 0, -0.09))] for k in (-0.014, 0.014)], "leg")
	leg.turned("lug.pin", lug, OUT, [(-0.085, 0.020), (-0.083, 0.028), (-0.068, 0.028), (-0.066, 0.022), (0.066, 0.022), (0.068, 0.028), (0.083, 0.028), (0.085, 0.020)], "chrome", sides=16)
	lamps(leg, n, at)
	dressing(leg, at, r)

	# what steers: the collar with the bar's crosshead ahead of it, the drum and the scissors' lug behind
	steer = rig.add("gear_nose_steering", "gear_nose_strut", UP, at(c[0]), 0.0, "steering", [[-math.pi, -math.pi], [math.pi, math.pi]])
	h0, h1, wide = c
	steer.turned("collar", at(h0 + 0.006), -UP, [(0, 0.09), (0.002, wide + 0.012), (0.016, wide + 0.012), (0.018, wide - 0.006), (0.075, wide - 0.006), (0.077, wide), (0.090, wide), (0.092, wide - 0.008), (h0 - h1 - 0.028, wide - 0.010), (h0 - h1 - 0.026, wide + 0.004), (h0 - h1 - 0.004, wide + 0.004), (h0 - h1, wide - 0.004), (h0 - h1 + 0.004, 0.052)], "leg", sides=44)
	launch(rig, steer, n, at)
	drum(steer, n, at)
	oleo = rig.add("gear_nose_oleo", "gear_nose_steering", UP, at(-1.5), 0.0, "oleo.nose", [[0, 0], [n["travel"], n["travel"]]], motion="slide")
	p = n["piston"]
	oleo.tube("piston", [at(h1 + 0.12), at(axle[1] + 0.10)], p, "chrome", sides=30)
	oleo.rings("foot", [[point(x + d * math.cos(t), h, w * math.sin(t)) for t in np.arange(24) * math.pi / 12] for h, x, d, w in ((axle[1] + 0.135, s, p + 0.002, p + 0.002), (axle[1] + 0.125, s, p + 0.012, p + 0.012), (axle[1] + 0.075, s + 0.010, 0.064, 0.060), (axle[1] + 0.030, axle[0] - 0.006, 0.070, 0.075), (axle[1] - 0.030, axle[0], 0.060, 0.070), (axle[1] - 0.052, axle[0], 0.040, 0.050))], "leg")
	half = n["track"] / 2
	oleo.tube("axle", [axle - OUT * (half + 0.072), axle + OUT * (half + 0.072)], 0.036, "leg", sides=22)
	for z in (-1, 1):
		oleo.turned("axle.sleeve", axle + OUT * z * 0.055, OUT * z, [(0, 0.058), (0.040, 0.046), (0.062, 0.046), (0.064, 0.054), (0.072, 0.054), (0.074, 0.040)], "leg", sides=24)
	tow = axle + AHEAD * 0.055           # what a tow bar takes hold of
	oleo.turned("tow", tow, AHEAD, [(0, 0.030), (0.045, 0.026), (0.050, 0.018), (0.150, 0.016), (0.152, 0.022), (0.178, 0.022), (0.186, 0.012)], "leg", sides=16)
	oleo.turned("tow.pin", tow + AHEAD * 0.100, OUT, [(-0.040, 0.010), (0.040, 0.010)], "chrome", sides=12)

	l = n["link"]
	high, under = point(*l["upper"]), point(*l["lower"])
	steer.block("link.lug", high + point(-0.040, 0.0), AHEAD * 0.045, UP * 0.026, OUT * 0.044, "leg", 0.008)
	oleo.block("link.lug", under + point(-0.022, 0.0), AHEAD * 0.036, UP * 0.024, OUT * 0.042, "leg", 0.008)
	_, lower, knee = links(rig, "gear_nose", "gear_nose_steering", "gear_nose_oleo", high, under, l["lengths"], point(1, 0), UP, n["travel"], "oleo.nose", (0.036, 0.020), 0.052, (0.34, 0.62))
	release(rig, n, knee, under, moments)

	wheel = rig.add("gear_nose_wheel", "gear_nose_oleo", -OUT, axle, 0.0, "wheel.nose", [[-math.pi, -math.pi], [math.pi, math.pi]])
	for z in (-1, 1):
		small(wheel, n, axle + OUT * half * z, z)
	brace(rig, n, turn, moments)
	return rig


def small(wheel, n, centre, z):
	# One nose wheel: a white dish set back in the tyre with ten bolts round it, and the axle's dark cap
	face, k = OUT * z, n["rim"]
	tyre(wheel, centre, n["radius"], n["width"], k, grooves=(0.55, 0.16))
	w = n["width"] / 2
	wheel.torus("hub", centre, face, [(-w * 0.86, k - 0.012), (-w * 0.94, k - 0.002), (-w * 0.94, k + 0.006), (w * 0.94, k + 0.006), (w * 0.96, k - 0.002), (w * 0.88, k - 0.012), (w * 0.66, k - 0.020), (w * 0.50, k - 0.030), (w * 0.36, k - 0.050), (w * 0.34, 0.072), (w * 0.44, 0.062), (w * 0.70, 0.056), (w * 0.72, 0.040), (-w * 0.5, 0.040), (-w * 0.5, k - 0.03)], "wheel", sides=52)
	wheel.bolts("hub.bolt", centre + face * w * 0.36, face, 0.088, 10, 0.0095, 0.010, "metal")
	for i in range(10):                    # the shallow dishes between the bolts
		a = 2 * math.pi * (i + 0.5) / 10
		wheel.turned("hub.hole", centre + face * w * 0.35 + (AHEAD * math.cos(a) + UP * math.sin(a)) * 0.088, face, [(0, 0.012), (0.0012, 0.012)], "dark", sides=12)
	wheel.turned("cap", centre + face * w * 0.5, face, [(0, 0.046), (w * 0.30, 0.046), (w * 0.32, 0.040), (w * 0.36, 0.038), (w * 0.37, 0.022), (w * 0.52, 0.021), (w * 0.53, 0.012)], "dark", sides=26)


def lamps(leg, n, at):
	# The panel of lamps to port, twelve square cells over a warmer row, and the strip of three on the column
	m = n["lamps"]
	x, h, z = m["panel"]
	wide, tall = m["size"]
	c = point(x, h, z)
	leg.block("lamp", c + point(0.032, 0), OUT * wide / 2, UP * tall / 2, AHEAD * 0.026, "leg", 0.012)
	leg.block("lamp.edge", c + point(0.004, 0), OUT * (wide / 2 - 0.004), UP * (tall / 2 - 0.004), AHEAD * 0.004, "leg", 0.012)
	for row in range(5):
		for column in range(4):
			p = c + point(0, tall / 2 - 0.026 - 0.0485 * row - 0.001, (column - 1.5) * 0.0335)
			leg.block("lamp.cell", p + point(-0.0012, 0), OUT * 0.0148, UP * 0.0215, AHEAD * 0.0016, "lens" if row < 4 else "lamp_warm", 0.003)
			leg.turned("lamp.dish", p + point(-0.0026, 0), AHEAD, [(0, 0.0105), (0.0012, 0.009)], "chrome", sides=12)
	leg.block("lamp.arm", (c + at(h, z * 0.4)) / 2 + point(0.050, 0.03), OUT * 0.060, UP * 0.016, AHEAD * 0.022, "leg", 0.004)
	leg.block("lamp.arm", (c + at(h, z * 0.4)) / 2 + point(0.050, -0.06), OUT * 0.060, UP * 0.016, AHEAD * 0.022, "leg", 0.004)
	x, h, z = m["strip"]
	wide, tall = m["small"]
	leg.block("strip", point(x + 0.008, h, z), OUT * wide / 2, UP * tall / 2, AHEAD * 0.020, "leg", 0.012)
	for k, wear in ((1, "red"), (0, "yellow"), (-1, "green")):       # angle of attack, for the deck to see
		leg.turned("strip.lens", point(x - 0.012, h + k * 0.040, z), AHEAD, [(0, 0.0165), (0.003, 0.0165), (0.007, 0.011)], wear, sides=18)


def dressing(leg, at, r):
	# The boxes, valves, pipes and wiring on the column
	leg.block("unit", at(-1.13, 0.150, 0.045), AHEAD * 0.042, UP * 0.050, OUT * 0.045, "leg", 0.008)
	leg.block("unit", at(-1.27, 0.165, 0.050), AHEAD * 0.030, UP * 0.026, OUT * 0.030, "leg", 0.006)
	leg.block("unit.face", at(-1.27, 0.168, 0.081), AHEAD * 0.002, UP * 0.016, OUT * 0.016, "dark", 0.001)
	leg.block("unit", at(-0.80, 0.120, 0.055), AHEAD * 0.040, UP * 0.055, OUT * 0.030, "metal", 0.008)
	leg.block("unit", at(-1.24, -0.140, 0.055), AHEAD * 0.034, UP * 0.040, OUT * 0.034, "leg", 0.006)
	leg.turned("valve", at(-1.16, -0.120, 0.075), AHEAD, [(0, 0.022), (0.030, 0.022), (0.032, 0.014), (0.050, 0.014)], "dark", sides=14)
	leg.turned("valve", at(-0.90, 0.075, 0.080), UP, [(-0.050, 0.020), (0.050, 0.020), (0.052, 0.012), (0.075, 0.011)], "metal", sides=14)
	for z, reach in ((0.020, 0.0), (0.042, 0.012), (0.075, 0.030)):
		leg.tube("wire", [at(-0.50, z, 0.075), at(-0.66, z + reach, 0.105), at(-0.84, z + 0.010, r + 0.022), at(-1.00, z + reach, r + 0.014), at(-1.10, z + 0.020, r + 0.030)], 0.0085, "dark", sides=8)
	leg.tube("wire", [at(-0.52, -0.02, 0.08), at(-0.70, -0.055, 0.115), at(-0.86, -0.09, 0.105)], 0.0075, "dark", sides=8)
	leg.tube("wire", [at(-1.06, -0.02, r + 0.012), at(-1.10, -0.055, r + 0.030), at(-1.115, -0.10, r + 0.020), at(-1.15, -0.120, r + 0.010)], 0.0075, "dark", sides=8)
	leg.tube("wire", [at(-1.06, -0.150, 0.02), at(-1.16, -0.175, 0.02), at(-1.29, -0.165, 0.03), at(-1.32, -0.130, 0.05)], 0.0085, "dark", sides=8)
	for z in (-0.045, -0.060, 0.058):
		leg.tube("pipe", [at(-0.50, z, -0.070), at(-0.70, z, -r * 0.86), at(-1.08, z, -r * 0.86), at(-1.18, z * 1.3, -r * 1.04)], 0.0055, "chrome", sides=8)
	for h in (-0.76, -0.92, -1.05):
		leg.band("band", at(h), UP, [(-0.010, r), (-0.009, r + 0.004), (0.009, r + 0.004), (0.010, r)], "leg", sides=32)


def launch(rig, steer, n, at):
	# The crosshead on the collar's front and the launch bar hung from its foot: two arms drawing in to one bar with a T at its
	# end. It folds up along the leg to stow, and lowers to the shuttle
	b = n["bar"]
	pivot, shoulder, tip = (point(*b[k]) for k in ("pivot", "shoulder", "tip"))
	wide = b["spread"]
	for z in (-1, 1):
		side = OUT * z
		steer.rings("crosshead.arm", [[p + side * i * 0.022 + UP * j * d for i, j in ((1, 0.7), (0.7, 1), (-0.7, 1), (-1, 0.7), (-1, -0.7), (-0.7, -1), (0.7, -1), (1, -0.7))] for p, d in ((at(-1.44, 0.075 * z, 0.045), 0.050), (at(-1.45, 0.110 * z, 0.150), 0.040), (pivot + side * (wide + 0.004) + point(0.050, 0.020), 0.034))], "leg", smooth=False)
		c = pivot + side * (wide + 0.030)
		steer.slab("crosshead", [[c + point(x, h) + side * k for x, h in ((-0.022, -0.028), (0.000, -0.034), (0.024, -0.022), (0.026, 0.140), (0.010, 0.168), (-0.012, 0.168), (-0.024, 0.140))] for k in (-0.013, 0.013)], "leg")
		for h in (0.028, 0.092, 0.142):
			steer.turned("crosshead.bolt", c + UP * h + side * 0.012, side, [(0, 0.012), (0.007, 0.012), (0.009, 0.007)], "metal", sides=6)
		steer.turned("crosshead.pin", c, side, [(-0.018, 0.026), (0.016, 0.026), (0.018, 0.018), (0.026, 0.017)], "metal", sides=16)
		steer.tube("stay", [c + UP * 0.120 - side * 0.02, at(-1.385, 0.135 * z, -0.02), point(*n["drum"]["at"], 0.120 * z) + AHEAD * 0.04 + UP * 0.05], 0.013, "leg", sides=12)
	folded, down = math.radians(b["fold"]), math.radians(b["down"])
	axis = OUT if between(tip - pivot, UP, OUT) > 0 else -OUT         # turning up about this
	stow = rig.add("launch_bar_stow", "gear_nose_steering", axis, pivot, folded, "gear.nose", [[u, folded * (1 - eased(u, (0.35, 0.85)))] for u in times((0.35, 0.85), 13)])
	stow.tube("bar.shaft", [pivot - OUT * (wide + 0.020), pivot + OUT * (wide + 0.020)], 0.017, "chrome", sides=16)
	make = rig.add("launch_bar", "launch_bar_stow", axis, pivot, 0.0, "bar", [[0, 0], [1, -down]])
	way = unit(tip - shoulder)
	over = np.cross(way, OUT)
	over *= np.sign(over[1])
	along = lambda x, z=0.0, h=0.0: shoulder + way * x + OUT * z + over * h
	length = np.linalg.norm(tip - shoulder)
	for z in (-1, 1):
		pinned(make, "bar.root", pivot + OUT * z * (wide - 0.018), OUT, 0.018, 0.032, 0.016)
		bar(make, "bar.arm", [pivot + OUT * z * (wide - 0.018), pivot + (shoulder - pivot) * 0.55 + OUT * z * 0.075, along(0.005, 0.020 * z), along(0.075, 0.012 * z)], [0.016, 0.017, 0.020, 0.022], [0.024, 0.024, 0.026, 0.024])
	pinned(make, "bar.joint", along(-0.045), OUT, 0.052, 0.024, 0.013)
	section = lambda x, w, h: [along(x, w * i, h * j) for i, j in ((1, 0.62), (0.72, 1), (-0.72, 1), (-1, 0.62), (-1, -0.62), (-0.72, -1), (0.72, -1), (1, -0.62))]
	d0, d1 = length - 0.255, length - 0.105
	make.rings("bar", [section(0.03, 0.036, 0.024), section(0.10, 0.030, 0.026), section(d0, 0.027, 0.024)], "leg", smooth=False, ends=(True, False))
	make.rings("bar.band", [section(d0, 0.027, 0.024), section(d1, 0.026, 0.023)], "dark", smooth=False, ends=(False, False))
	make.rings("bar.end", [section(d1, 0.026, 0.023), section(length - 0.055, 0.026, 0.023), section(length - 0.030, 0.030, 0.028)], "leg", smooth=False, ends=(False, True))
	for k in (-1, 1):
		make.block("bar.rib", along(0.14 + (d0 - 0.14) / 2, 0, 0.0245 * k), way * (d0 - 0.18) / 2, OUT * 0.010, over * 0.004, "leg", 0.002)
	pinned(make, "bar.eye", along(length), OUT, 0.034, 0.030, 0.017, "chrome")
	make.block("bar.head", along(length + 0.034, 0, 0.004), way * 0.016, over * 0.020, OUT * 0.062, "chrome", 0.008)
	return make


def drum(steer, n, at):
	# The bar's power unit across the collar's back: a drum with a red scale round one end and its motor behind
	d = n["drum"]
	c, r, half = point(*d["at"]), d["radius"], d["half"]
	steer.turned("drum", c - OUT * half, OUT, [(0, r * 0.55), (0.004, r * 0.86), (0.026, r * 0.90), (0.028, r), (0.090, r), (0.092, r * 0.93), (half * 2 - 0.092, r * 0.93), (half * 2 - 0.090, r), (half * 2 - 0.028, r), (half * 2 - 0.026, r * 0.90), (half * 2 - 0.004, r * 0.86), (half * 2, r * 0.55)], "leg", sides=36)
	for z in (-1, 1):
		face = OUT * z
		steer.turned("drum.cap", c + face * (half - 0.002), face, [(0, r * 0.46), (0.010, r * 0.46), (0.012, r * 0.36), (0.020, r * 0.34)], "metal", sides=20)
		studded(steer, "drum.bolt", c + face * (half - 0.004), face, r * 0.70, 8, 0.0075)
		for i in range(9):
			a = math.radians(-60 + 22 * i)
			out = -AHEAD * math.cos(a) + UP * math.sin(a)
			steer.block("drum.tick", c + face * (half - 0.0585) + out * (r + 0.0006), np.cross(out, OUT) * 0.0065, OUT * 0.010, out * 0.001, "red", 0.0004)
	steer.block("drum.saddle", at(-1.41, 0, -0.115), AHEAD * 0.050, UP * 0.052, OUT * 0.110, "leg", 0.012)
	way = unit(point(1, -0.50))
	steer.turned("motor", c + way * (r - 0.03) - OUT * 0.06, way, [(0, 0.034), (0.060, 0.034), (0.062, 0.026), (0.110, 0.026), (0.114, 0.019)], "metal", sides=18)
	steer.tube("drum.pipe", [c + UP * (r + 0.004) + OUT * 0.05, c + point(-0.02, r + 0.035, 0.06), at(-1.35, 0.080, -0.125), at(-1.33, 0.080, -0.090)], 0.0075, "chrome", sides=8)


def release(rig, n, knee, under, moments):
	# The holdback's release at the scissors' knee: its jaw aft, and the unit that frees it lying over the link. It folds in to stow
	h = n["holdback"]
	fold = math.radians(h["fold"])
	way = unit(knee - under)
	tail = unit(point(1, -0.30))
	turn = fold * np.sign(between(tail, UP, OUT))
	make = rig.add("gear_nose_release", "gear_nose_link_lower", OUT, knee, turn, "gear.nose", [[u, turn * (1 - eased(u, (0.35, 0.85)))] for u in times((0.35, 0.85), 13)])
	over = unit(np.cross(tail, OUT)) * -1
	over *= np.sign(over[1])
	p = lambda x, y=0.0, z=0.0: knee + tail * x + over * y + OUT * z
	for z in (-1, 1):
		make.slab("jaw", [[p(x, y, z * 0.030 + k) for x, y in ((-0.032, -0.020), (0.030, -0.040), (0.105, -0.032), (h["reach"], -0.022), (h["reach"], 0.016), (0.100, 0.026), (0.030, 0.036), (-0.028, 0.026))] for k in (-0.010, 0.010)], "leg")
	pinned(make, "jaw", p(0), OUT, 0.050, 0.034, 0.017)
	make.block("jaw.tip", p(h["reach"] - 0.004, -0.003), tail * 0.022, over * 0.019, OUT * 0.026, "dark", 0.004)
	make.block("jaw.body", p(0.060, -0.006), tail * 0.042, over * 0.022, OUT * 0.022, "metal", 0.005)
	c, a = p(-0.050, 0.078), unit(tail + over * 0.10)
	make.turned("unit", c - a * 0.075, a, [(0, 0.020), (0.004, 0.030), (0.050, 0.030), (0.052, 0.024), (0.066, 0.024), (0.068, 0.033), (0.078, 0.033), (0.080, 0.025), (0.092, 0.025), (0.094, 0.034), (0.140, 0.034), (0.144, 0.022), (0.160, 0.016), (0.172, 0.010)], "metal", sides=22)
	make.block("unit.foot", p(-0.020, 0.046), tail * 0.020, over * 0.026, OUT * 0.016, "leg", 0.004)
	make.tube("unit.lead", [c - a * 0.075, c - a * 0.11 + over * 0.015, c - a * 0.13 - over * 0.02], 0.007, "dark", sides=8)


def brace(rig, n, turn, moments):
	# The drag brace, which is also the jack: hinged in the well behind the leg and drawn out as the leg goes forward. The
	# panel that shuts its slot hangs under it
	j, pivot = n["brace"], point(*n["pivot"])
	root, end = point(*j["root"]), point(*n["lug"])
	def lug(u):
		r, o = turning(OUT, turn * (1 - eased(u)), pivot)
		return r @ end + o
	jack = pivoted(rig, "gear_nose_brace", None, OUT, root, end, lug, "gear.nose", moments)
	way, length = unit(end - root), np.linalg.norm(end - root)
	over = np.cross(OUT, way)
	over *= np.sign(over[1])
	barrel, r = (j["front"] - root[0]) / way[0], j["radius"]
	t = lambda x, y=0.0, z=0.0: root + way * x + over * y + OUT * z
	jack.tube("barrel", [t(0.02), t(0.06), t(0.245), t(0.275), t(barrel - 0.012), t(barrel)], [0.040, 0.050, 0.050, r, r, r - 0.008], "leg", sides=32)      # slender until it is clear of the slot's pointed end
	for x, k, w in ((0.285, 0.007, 0.030), (barrel - 0.150, 0.006, 0.012), (barrel - 0.030, 0.009, 0.024)):
		jack.band("barrel.ring", t(x), way, [(0, r), (0.003, r + k), (w - 0.003, r + k), (w, r)], "leg", sides=32)
	jack.turned("gland", t(barrel - 0.004), way, [(0, r - 0.010), (0.010, r - 0.012), (0.012, 0.046)], "dark", sides=26)
	pinned(jack, "root", root, OUT, 0.050, 0.052, 0.024)
	for z in (-0.030, 0.030):
		jack.tube("line", [t(barrel - 0.05, r + 0.010, z), t(barrel - 0.22, r + 0.014, z), t(0.36, r + 0.014, z), t(0.29, r + 0.012, z), t(0.12, 0.060, z)], 0.007, "chrome", sides=8)
	for x in (0.40, barrel - 0.30):
		jack.block("line.clip", t(x, r + 0.008), way * 0.010, over * 0.012, OUT * 0.046, "metal", 0.003)
	keys = [[u, np.linalg.norm(lug(u) - root) - length] for u in moments]
	rod = rig.add("gear_nose_brace_rod", "gear_nose_brace", way, root, keys[0][1], "gear.nose", keys, motion="slide")
	rod.tube("rod", [t(0.045), t(length - 0.070)], 0.040, "chrome", sides=26)
	rod.rings("rod.head", [[t(x, h * i, w * k) for i, k in ((0.6, 1), (1, 0.6), (1, -0.6), (0.6, -1), (-0.6, -1), (-1, -0.6), (-1, 0.6), (-0.6, 1))] for x, w, h in ((length - 0.105, 0.040, 0.044), (length - 0.085, 0.046, 0.054), (length - 0.040, 0.034, 0.050), (length, 0.034, 0.044))], "dark", smooth=False)
	rod.turned("rod.eye", t(length), OUT, [(-0.034, 0.044), (-0.030, 0.049), (0.030, 0.049), (0.034, 0.044)], "dark", sides=24)
	return jack


# --- the main legs ------------------------------------------------------------
def main(side):
	m, rig = FACTS["main"], Rig(1 if side == "right" else -1)
	name, s = f"gear_{side}", m["stow"]
	hinge, axis, angle = point(*s["hinge"]), unit(s["axis"]), math.radians(s["angle"])
	moments = times(SPAN)
	leg = rig.add(f"{name}_strut", None, axis, hinge, angle, "gear.main", [[u, angle * (1 - eased(u, SPAN))] for u in moments])
	def moved(p, u):        # where a place on the leg stands at a drive's value
		r, o = turning(axis, angle * (1 - eased(u, SPAN)), hinge)
		return r @ np.asarray(p, float) + o
	x, z = m["station"], m["out"]
	at = lambda h, out=0.0, ahead=0.0: point(x - ahead, h, z + out)
	b = {k: point(*v) for k, v in m["brace"].items()}
	trunk(leg, m, at, hinge, axis, b["foot"])

	# the shock strut, which draws itself up into the trunk as the leg folds: the cylinder, and what the oleo carries
	short = s["shrink"]
	twist = math.radians(s["twist"])
	rig.add(f"{name}_twist", f"{name}_strut", UP, at(-1.0), twist, "gear.main", [[u, twist * (1 - eased(u, TWISTED))] for u in times(TWISTED, 13)])
	strut = rig.add(f"{name}_shrink", f"{name}_twist", UP, at(-1.0), short, "gear.main", [[u, short * (1 - eased(u, SHRUNK))] for u in times(SHRUNK, 13)], motion="slide")
	low, r = m["cylinder"]
	c1 = m["collar"][1]
	strut.turned("cylinder", at(c1 + 0.40), -UP, [(0, r - 0.006), (0.004, r - 0.002), (0.300, r - 0.002), (0.395 - 0.0, r - 0.002), (0.440, r - 0.002), (0.442, r + 0.004), (0.470, r + 0.004), (0.472, r - 0.004), (c1 - low + 0.40 - 0.046, r - 0.006), (c1 - low + 0.40 - 0.042, r + 0.008), (c1 - low + 0.40 - 0.006, r + 0.008), (c1 - low + 0.40, r), (c1 - low + 0.402, m["piston"])], "leg", sides=44)
	oleo = rig.add(f"{name}_oleo", f"{name}_shrink", UP, at(-1.5), 0.0, f"oleo.{side}", [[0, 0], [m["travel"], m["travel"]]], motion="slide")
	axle = point(*m["axle"])
	top, foot, wide = m["housing"]
	oleo.tube("piston", [at(low + 0.24), at(top - 0.03)], m["piston"], "chrome", sides=40)
	oleo.turned("housing", at(top + 0.004), -UP, [(0, m["piston"]), (0.002, wide), (0.020, wide + 0.002), (top - foot - 0.020, wide + 0.002), (top - foot - 0.004, wide - 0.006), (top - foot, wide - 0.030)], "leg", sides=36)
	inner = at(axle[1])
	oleo.turned("axle.house", inner, OUT, [(0.02, 0.080), (wide + 0.012, 0.076), (wide + 0.030, 0.088), (wide + 0.060, 0.088), (wide + 0.064, 0.060)], "leg", sides=30)
	oleo.turned("axle", inner, OUT, [(-wide - 0.004, 0.034), (0.36, 0.048), (0.42, 0.048), (0.43, 0.036)], "chrome", sides=24)
	oleo.turned("sense", inner, -OUT, [(wide - 0.01, 0.048), (wide + 0.012, 0.048), (wide + 0.014, 0.022), (wide + 0.110, 0.020), (wide + 0.114, 0.013)], "dark", sides=18)
	oleo.turned("jack.pad", at(foot + 0.004), -UP, [(-0.01, 0.034), (0.012, 0.032), (0.022, 0.018)], "metal", sides=16)
	brake(oleo, m, axle, at)

	l = m["link"]
	high, under = point(*l["upper"], z), point(*l["lower"], z)
	strut.block("link.lug", high - point(0.050, 0), AHEAD * 0.055, UP * 0.040, OUT * 0.052, "leg", 0.010)
	oleo.block("link.lug", under - point(0.040, 0), AHEAD * 0.046, UP * 0.032, OUT * 0.050, "leg", 0.010)
	upper, lower, knee = links(rig, name, f"{name}_shrink", f"{name}_oleo", high, under, l["lengths"], point(1, 0), UP, m["travel"], f"oleo.{side}", (0.075, 0.030))
	for make, a, share in ((upper, high, 0.40), (lower, under, 0.32)):       # the scissors' lightened plates
		way = unit(knee - a)
		make.block("plate", a + (knee - a) * share, way * np.linalg.norm(knee - a) * 0.24, np.cross(OUT, way) * 0.010, OUT * 0.044, "leg", 0.004)
	pinned(upper, "root", high, OUT, 0.070, 0.036, 0.018)
	pinned(lower, "root", under, OUT, 0.066, 0.032, 0.016)
	hoses(leg, strut, upper, lower, oleo, at, high, under, knee, axle)

	wheel = rig.add(f"{name}_wheel", f"{name}_oleo", -OUT, axle, 0.0, f"wheel.{side}", [[-math.pi, -math.pi], [math.pi, math.pi]])
	big(wheel, m, axle)
	folding(rig, name, m, b, moved, moments)
	jack(rig, name, m, moved, moments, axis)
	return rig


def trunk(leg, m, at, hinge, axis, foot):
	# From the hinge in the wing's root down to the collar: a tapering casting ribbed on its front and back, the lug
	# inboard for the jack, and the collar the strut draws up through
	along = lambda k: hinge + axis * k
	leg.tube("hinge", [along(-0.20), along(0.17)], 0.055, "leg", sides=26)
	for k in (-0.165, 0.135):
		leg.turned("hinge.head", along(k), axis, [(-0.034, 0.066), (-0.030, 0.072), (0.030, 0.072), (0.034, 0.066)], "leg", sides=28)
	places = ((0.335, 0.060, 0.055), (0.250, 0.098, 0.078), (0.060, 0.120, 0.092), (-0.200, 0.126, 0.098), (-0.340, 0.128, 0.102), (-0.520, 0.130, 0.106), (-0.800, 0.132, 0.114), (-0.900, 0.134, 0.122))
	ring = np.arange(32) * math.pi / 16
	power = lambda v: abs(v) ** 0.72 * np.sign(v)
	behind = lambda h, d: min(d, float(np.interp(h, [-0.52, -0.34, 0.06, 0.25], [d, 0.062, 0.062, d])))      # its back is flat where the bay's opening ends close behind it
	leg.rings("trunk", [[at(h, w * power(math.sin(t)), (d if math.cos(t) > 0 else behind(h, d)) * power(math.cos(t))) for t in ring] for h, d, w in places], "leg")
	top, low, r = m["collar"]
	leg.turned("collar", at(top + 0.030), -UP, [(0, 0.112), (0.012, r - 0.004), (0.026, r), (0.060, r), (0.062, r - 0.012), (0.112, r - 0.012), (0.114, r), (0.150, r), (0.152, r - 0.010), (top - low + 0.026, r - 0.012), (top - low + 0.030, r - 0.022)], "leg", sides=44)
	for k in (0, 1, 2, 3, 5):                  # ears clamping it, a bolt through each pair: none inboard, where it passes the skin between the doors
		a = math.pi * (k / 3 + 1 / 6)
		out = AHEAD * math.cos(a) + OUT * math.sin(a)
		for h in (top - 0.020, low + 0.040):
			leg.block("collar.ear", at(h) + out * (r + 0.010), out * 0.020, UP * 0.014, np.cross(out, UP) * 0.030, "leg", 0.005)
		leg.turned("collar.rod", at(top + 0.002) + out * (r + 0.014), -UP, [(0, 0.016), (0.012, 0.016), (0.013, 0.010), (top - low - 0.040, 0.010), (top - low - 0.039, 0.016), (top - low - 0.026, 0.016)], "metal", sides=8)
	for z in (-1, 1):                          # ribs down its two sides
		leg.slab("rib", [[at(h, z * (w + k), d) for h, d, w in ((-0.02, 0.060, 0.086), (-0.02, 0.020, 0.090), (-0.84, 0.020, 0.112), (-0.84, 0.060, 0.106))] for k in (-0.02, 0.012)], "leg")
	leg.block("band", at(-0.720, 0, 0.0), AHEAD * 0.136, OUT * 0.116, UP * 0.010, "dark", 0.050)
	leg.turned("boss", at(-0.665, -0.06, 0.128), AHEAD, [(-0.01, 0.026), (0.010, 0.026), (0.012, 0.018), (0.030, 0.017)], "metal", sides=14)
	leg.turned("boss", at(-0.665, 0.02, 0.128), AHEAD, [(-0.01, 0.030), (0.016, 0.030), (0.018, 0.020)], "dark", sides=14)
	# the lug for the jack, a deep plate reaching inboard
	lug = point(*m["lug"])
	for k in (-0.030, 0.030):
		leg.slab("lug", [[p + AHEAD * (k + e) for p in (lug + point(0, 0.042, 0.010), lug + point(0, 0.030, -0.028), lug + point(0, 0.0, -0.038), lug + point(0, -0.032, -0.028), lug + point(0, -0.058, 0.010), at(-0.690, -0.085, 0.11), at(-0.300, -0.085, 0.11))] for e in (-0.012, 0.012)], "leg")
	leg.turned("lug.pin", lug, AHEAD, [(-0.062, 0.018), (-0.060, 0.026), (-0.046, 0.026), (-0.044, 0.020), (0.044, 0.020), (0.046, 0.026), (0.060, 0.026), (0.062, 0.018)], "chrome", sides=16)
	# the brace's foot on the collar's front
	for z in (-0.042, 0.042):
		leg.slab("foot", [[p + OUT * (z + e) for p in (foot + point(-0.044, 0.012), foot + point(-0.030, -0.036), foot + point(0.010, -0.050), point(m["station"] - 0.10, low + 0.010, foot[2]), point(m["station"] - 0.10, top + 0.02, foot[2]), foot + point(0.0, 0.046))] for e in (-0.012, 0.012)], "leg")


def big(wheel, m, axle):
	# A main wheel: a white dish in a bright rim, twelve round holes through it and a domed cap
	r, h, count = m["rim"], m["hub"], m["holes"]
	w = m["width"] / 2
	tyre(wheel, axle, m["radius"], m["width"], r, grooves=(0.60, 0.20))
	face = lambda q: w * (0.52 + 0.16 * (h / q) ** 2)
	inner, outer = 0.132, r - 0.052
	wheel.torus("rim", axle, OUT, [(-w * 0.90, r - 0.016), (-w * 0.97, r - 0.004), (-w * 0.97, r + 0.010), (-w * 0.90, r + 0.012), (-w * 0.80, r), (w * 0.80, r), (w * 0.90, r + 0.012), (w * 0.98, r + 0.010), (w * 1.0, r), (w * 0.95, r - 0.014), (w * 0.84, r - 0.020), (w * 0.80, r - 0.032), (face(outer), r - 0.036), (face(outer), outer), (face(outer) - 0.03, outer), (0.0, r - 0.030), (-w * 0.6, r - 0.026)], "wheel", sides=72)
	wheel.torus("web.inside", axle, OUT, [(face(h) - 0.036, h - 0.040), (face(h), h - 0.040), (face(inner), inner), (face(inner) - 0.034, inner)], "wheel", sides=60)
	step = 2 * math.pi / count
	for i in range(count):
		rows = []
		for k in range(13):
			t = 0.5 - 0.5 * math.cos(math.pi * k / 12)
			q = inner + (outer - inner) * t
			hole = 0.0295 * math.sqrt(max(0.0, 1 - ((q - 0.171) / 0.0295) ** 2)) if abs(q - 0.171) < 0.0295 else 0.0
			half = step / 2 - math.asin(min(1.0, hole / q))
			f = face(q)
			rows.append([axle + OUT * d + q * (AHEAD * math.cos(i * step + a) + UP * math.sin(i * step + a)) for d, a in ((f - 0.003, half), (f, half - 0.02), (f, 0.02 - half), (f - 0.003, -half), (f - 0.032, -half), (f - 0.032, half))])
		wheel.rings("web", rows, "wheel", smooth=False)
	wheel.turned("cap", axle, OUT, [(face(h) - 0.01, h - 0.036), (face(h) + 0.004, h - 0.036), (face(h) + 0.006, h - 0.048), (w * 0.86, h - 0.050), (w * 0.90, h - 0.056), (w * 0.92, 0.030), (w * 0.88, 0.026), (w * 0.88, 0.001)], "wheel", sides=40)
	wheel.bolts("cap.bolt", axle + OUT * (face(h) + 0.003), OUT, h - 0.042, 8, 0.0065, 0.007, "metal")
	wheel.turned("cap.eye", axle + OUT * w * 0.88 + AHEAD * 0.022 - UP * 0.018, OUT, [(0, 0.013), (0.010, 0.013)], "dark", sides=14)
	wheel.block("valve", axle + OUT * w * 0.90 + (AHEAD * 0.6 - UP * 0.8) * (r - 0.020), (AHEAD * 0.6 - UP * 0.8) * 0.014, (AHEAD * 0.8 + UP * 0.6) * 0.006, OUT * 0.010, "red", 0.002)


def brake(oleo, m, axle, at):
	# The brake within the wheel: its stack, the ring of pistons on its inboard face and the pipes to them
	w = m["width"] / 2
	oleo.turned("brake", axle, OUT, [(-w * 1.02, 0.075), (-w * 1.00, 0.170), (-w * 0.80, 0.182), (-w * 0.76, 0.206), (0.020, 0.206), (0.022, 0.09)], "dark", sides=44)
	oleo.bolts("brake.piston", axle - OUT * w * 1.0, -OUT, 0.132, 8, 0.030, 0.020, "metal")
	oleo.torus("brake.plate", axle - OUT * w * 1.0, OUT, [(-0.010, 0.082), (-0.010, 0.104), (0.004, 0.104), (0.004, 0.082)], "leg", sides=36)
	for a, drop in ((2.2, 0.03), (2.9, 0.05)):
		end = axle - OUT * (w + 0.020) + (AHEAD * math.cos(a) + UP * math.sin(a)) * 0.132
		oleo.tube("brake.pipe", [at(-1.68, 0.03, -0.095), at(-1.72, 0.06, -0.145), (at(-1.74, 0.10, -0.150) + end) / 2 - UP * drop, end], 0.0085, "dark", sides=8)


def hoses(leg, strut, upper, lower, oleo, at, high, under, knee, axle):
	# The brake's hoses: down the trunk's inboard side and its back, over the scissors and on to the wheel
	run = [at(-0.36, -0.115, -0.02), at(-0.62, -0.135, 0.0), at(-0.70, -0.090, 0.0)]      # into the trunk, and out again on the strut that turns in it
	for k, r in ((0.0, 0.0105), (0.022, 0.0075)):
		leg.tube("loom", [p + AHEAD * k for p in run], r, "dark", sides=8)
	for i in (0, 1):
		leg.block("loom.clip", run[i] + point(-0.010, 0, 0.020), AHEAD * 0.026, UP * 0.008, OUT * 0.026, "metal", 0.003)
	strut.tube("loom", [at(-1.158, -0.112, -0.03), at(-1.19, -0.135, -0.04), at(-1.245, -0.115, -0.06)], 0.009, "dark", sides=8)
	strut.block("loom.block", at(-1.235, -0.108, -0.055), AHEAD * 0.022, UP * 0.020, OUT * 0.016, "metal", 0.004)
	one, two = unit(knee - high), unit(under - knee)
	n1 = np.cross(OUT, one)
	n1 = n1 * np.sign(n1[1])
	n2 = np.cross(OUT, two)
	n2 = n2 * -np.sign(n2[1])
	l1, l2 = np.linalg.norm(knee - high), np.linalg.norm(under - knee)
	for z in (-0.030, 0.0, 0.030):
		upper.tube("hose", [high + n1 * 0.050 + one * 0.03 + OUT * z, high + one * l1 * 0.35 + n1 * 0.062 + OUT * z, high + one * l1 * 0.75 + n1 * 0.060 + OUT * z, knee + (n1 + one * 0.6) * 0.052 + OUT * z], 0.0095, "dark", sides=8)
		lower.tube("hose", [knee + (n1 + one * 0.6) * 0.052 + OUT * z, knee + point(0.052, -0.04, z), knee + two * l2 * 0.35 + n2 * 0.075 + OUT * z, knee + two * l2 * 0.75 + n2 * 0.050 + OUT * z], 0.0095, "dark", sides=8)
	for make, p, d, n in ((upper, high + one * l1 * 0.50, one, n1), (lower, knee + two * l2 * 0.50, two, n2)):
		make.block("hose.clamp", p + n * 0.052, d * 0.012, n * 0.018, OUT * 0.046, "metal", 0.004)
	pinned(upper, "knee", knee, OUT, 0.060, 0.034, 0.017, "dark")


def folding(rig, name, m, b, moved, moments):
	# The folding brace ahead of the leg. Its two links are hinged alike, so they stay in one plane, but the leg's hinge is
	# skewed to their pins: the whole brace swivels at its top to follow
	top, elbow, foot = b["top"], b["elbow"], b["foot"]
	line = unit(foot - top)
	axis = unit(OUT - line * (line @ OUT))
	flat = lambda v: v - axis * (v @ axis)
	elbow = top + flat(elbow - top)
	foot_ = top + flat(foot - top)
	one, two = np.linalg.norm(elbow - top), np.linalg.norm(foot_ - elbow)
	swivel = line
	# which way the pins and the elbow point is carried from place to place as the brace folds
	spun, pins, bend = {}, axis, unit(np.cross(axis, line)) * np.sign(np.cross(axis, line) @ (elbow - top))
	count = 200
	for u in np.linspace(1, 0, count + 1):
		chord = moved(foot, u) - top
		q = np.cross(swivel, chord)
		q = pins if np.linalg.norm(q) < 1e-3 else unit(q)
		pins = q * np.sign(q @ pins)
		spun[round(float(u), 3)] = between(axis, pins, swivel)
	def level(u):       # how far the brace has swivelled, and the foot's place in its plane
		lower_, upper_ = math.floor(u * count) / count, math.ceil(u * count) / count
		k = (u - lower_) * count
		about = spun[round(lower_, 3)] * (1 - k) + spun[round(upper_, 3)] * k
		return about, turning(swivel, -about, top)
	def planted(u):
		r, o = level(u)[1]
		return r @ moved(foot, u) + o
	sides = {}
	for u in np.linspace(1, 0, count + 1):
		n = np.cross(axis, unit(flat(planted(u) - top)))
		bend = n * np.sign(n @ bend)
		sides[round(float(u), 3)] = bend
	def knee(u):
		return linked(top, top + flat(planted(u) - top), one, two, sides[round(round(u * count) / count, 3)])
	turns = [[u, level(u)[0]] for u in moments]
	yoke = rig.add(f"{name}_brace", None, swivel, top, turns[0][1], "gear.main", turns)
	upper = pivoted(rig, f"{name}_brace_upper", f"{name}_brace", axis, top, elbow, knee, "gear.main", moments)
	def below(u):       # the foot, told in the upper link's own frame
		r, _ = turning(axis, between(flat(elbow - top), flat(knee(u) - top), axis), top)
		return r.T @ (planted(u) - top) + top
	lower = pivoted(rig, f"{name}_brace_lower", f"{name}_brace_upper", axis, elbow, foot_, below, "gear.main", moments)
	yoke.turned("swivel", top - swivel * 0.02, swivel, [(-0.070, 0.030), (0.052, 0.030)], "chrome", sides=18)
	yoke.block("swivel.cross", top, swivel * 0.034, np.cross(axis, swivel) * 0.030, axis * 0.036, "leg", 0.008)

	# the upper link: two dark rails with a spring between them; the lower a white bar forked at the elbow
	way, over = unit(elbow - top), None
	over = np.cross(axis, way)
	over *= np.sign(over @ AHEAD)
	t = lambda x, w=0.0, d=0.0: top + way * x + axis * w + over * d
	for z in (-1, 1):
		upper.rings("rail", [[t(x, z * w + i * 0.013, j * d) for i, j in ((1, 0.8), (0.6, 1), (-0.6, 1), (-1, 0.8), (-1, -0.8), (-0.6, -1), (0.6, -1), (1, -0.8))] for x, w, d in ((-0.010, 0.046, 0.030), (0.080, 0.048, 0.034), (one * 0.6, 0.064, 0.036), (one - 0.060, 0.077, 0.034), (one + 0.012, 0.078, 0.032))], "dark", smooth=False)
	for x in (0.16, one * 0.62, one - 0.13):
		upper.tube("rail.tie", [t(x, -0.066), t(x, 0.066)], 0.014, "dark", sides=12)
	for i in range(8):
		upper.torus("spring", t(0.17 + 0.020 * i, 0, 0.004), way, [(0.0060 * math.cos(v), 0.030 + 0.0060 * math.sin(v)) for v in np.arange(8) * math.pi / 4], "metal", sides=22)
	upper.tube("spring.core", [t(0.10, 0, 0.004), t(one * 0.66, 0, 0.004)], 0.017, "dark", sides=14)
	pinned(upper, "head", top, axis, 0.064, 0.038, 0.018, "dark")
	upper.turned("elbow.pin", elbow, axis, [(-0.112, 0.016), (-0.110, 0.024), (-0.094, 0.024), (-0.092, 0.019), (0.092, 0.019), (0.094, 0.024), (0.110, 0.024), (0.112, 0.016)], "dark", sides=16)
	down = unit(foot_ - elbow)
	front = np.cross(axis, down)
	front *= np.sign(front @ AHEAD)
	q = lambda x, w=0.0, d=0.0: elbow + down * x + axis * w + front * d
	section = lambda x, w, d, z=0.0: [q(x, z + w * i, d * j) for i, j in ((1, 0.6), (0.6, 1), (-0.6, 1), (-1, 0.6), (-1, -0.6), (-0.6, -1), (0.6, -1), (1, -0.6))]
	for z in (-1, 1):
		lower.rings("fork", [section(x, w, d, z * o) for x, w, d, o in ((-0.034, 0.014, 0.022, 0.044), (0.0, 0.017, 0.040, 0.044), (0.060, 0.018, 0.040, 0.040), (0.110, 0.024, 0.038, 0.026))], "leg", smooth=False)
	lower.rings("bar", [section(0.075, 0.050, 0.036), section(0.110, 0.050, 0.038), section(0.160, 0.040, 0.038), section(two - 0.150, 0.034, 0.036), section(two - 0.060, 0.030, 0.036), section(two, 0.028, 0.034)], "leg", smooth=False)
	pinned(lower, "foot", foot_, axis, 0.029, 0.038, 0.019)
	lower.turned("foot.pin", foot_, axis, [(-0.074, 0.018), (0.074, 0.018)], "chrome", sides=16)


def jack(rig, name, m, moved, moments, axis):
	# The jack that lifts the leg: from the bay's roof to the trunk's inboard lug, a ball at each end
	root, lug = point(*m["jack"]["root"]), point(*m["lug"])
	first, final = unit(lug - root), unit(moved(lug, 0.0) - root)
	swing = unit(np.cross(first, final))
	stand, make = aimed(rig, f"{name}_jack", None, swing, root, lug, lambda u: moved(lug, u), "gear.main", moments)
	way, length = first, np.linalg.norm(lug - root)
	reach = {u: np.linalg.norm(moved(lug, u) - root) for u in moments}
	short, r = min(reach.values()), 0.046
	barrel = short - 0.085
	t = lambda x: root + way * x
	stand.turned("jack.ball", root, swing, [(-0.030, 0.012), (-0.020, 0.026), (0.0, 0.032), (0.020, 0.026), (0.030, 0.012)], "chrome", sides=18)
	make.tube("jack.barrel", [t(0.020), t(0.050), t(0.056), t(barrel - 0.050), t(barrel - 0.046), t(barrel - 0.004), t(barrel)], [0.026, 0.030, r, r, r + 0.007, r + 0.007, r + 0.002], "leg", sides=26)
	make.turned("jack.gland", t(barrel), way, [(-0.004, 0.036), (0.010, 0.036), (0.012, 0.026)], "metal", sides=22)
	side_ = unit(np.cross(way, swing))
	make.tube("jack.pipe", [t(barrel - 0.060) + side_ * (r + 0.004), t(barrel - 0.10) + side_ * (r + 0.016), t(0.16) + side_ * (r + 0.016), t(0.090) + side_ * (r + 0.004)], 0.006, "chrome", sides=8)
	keys = [[u, reach[u] - length] for u in moments]
	rod = rig.add(f"{name}_jack_rod", f"{name}_jack", way, root, keys[0][1], "gear.main", keys, motion="slide")
	most = max(v for _, v in keys)
	if most + 0.06 > barrel:
		raise ValueError(f"the jack's rod leaves its barrel: {most:.3f} m out of {barrel:.3f}")
	rod.tube("jack.rod", [t(barrel - most - 0.05 if barrel - most - 0.05 > 0.05 else 0.05), t(length - 0.040)], 0.024, "chrome", sides=22)
	rod.turned("jack.eye", t(length), AHEAD, [(-0.026, 0.030), (-0.022, 0.034), (0.022, 0.034), (0.026, 0.030)], "leg", sides=22)
