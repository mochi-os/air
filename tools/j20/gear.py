# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The landing gear. Each leg is drawn as it hangs in flight, from the photos
# facts.json names, and the build stows it: its nodes rest gear up, and the
# keys bring them back down. Places are metres aft of the nose tip, up, out.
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


def carried(p, u):
	# Where a place on a main leg, told as it hangs, stands at its drive's value
	s = FACTS["main"]["stow"]
	r, o = turning(unit(s["axis"]), math.radians(s["angle"]) * (1 - eased(u, SPAN)), point(*s["hinge"]))
	return r @ np.asarray(p, float) + o


class Rig:
	# One leg's nodes: where each hangs, how it stows, and its joint
	def __init__(self, side):
		self.side, self.stow, self.joints, self.parts = side, {None: STILL}, {}, {}

	def add(self, name, parent, axis, origin, stowed=0.0, drive=None, keys=None, motion="rotate"):
		# axis, origin: as the leg hangs. stowed: how far it turns from hanging to
		# rest. keys: (drive, how far from hanging)
		base = self.stow[parent]
		own = turning(axis, stowed, origin) if motion == "rotate" else STILL
		self.stow[name] = after(base, own)
		place, way = base[0] @ np.asarray(origin, float) + base[1], base[0] @ unit(axis)
		place = place * [1, 1, self.side]
		if motion == "rotate":     # the frame mirrors the engine's, so a turn there runs the other way; a port one's axis is mirrored as a turn is
			way = way * ([1, 1, 1] if self.side > 0 else [-1, -1, 1])
			keys = [[u, stowed - v] for u, v in keys]
		else:
			way = way * [1, 1, self.side]
		self.joints[name] = (motion, way, drive, [[round(float(u), 5), round(float(v), 6) + 0.0] for u, v in keys], place, parent)
		self.parts[name] = mesh.Part()
		return Maker(self.parts[name], self.side, self.stow[name])


def tyre(make, centre, radius, width, rim, grooves=(0.55, 0.18)):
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


def links(rig, name, above, below, high, low, lengths, toward, up, travel, drive, size):
	# The two links beside an oleo that keep its wheel straight, folding as it goes in.
	# toward: the way their knee stands out; up: the way the foot moves as the oleo goes in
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
	for make, a, b in ((upper, high, elbow), (lower, low, elbow)):
		way = unit(b - a)
		side = np.cross(axis, way)
		inner = make is upper
		spread, tip = 0.055, 0.030 if inner else 0.012
		for k in (-1, 1):      # two arms drawing together toward the knee
			near, far = a + axis * k * spread, b + axis * k * tip
			make.rings("arm", [[p + side * x * w * s + axis * y * t / 2 for x, y in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for p, s in ((near, 0.62), (near + (far - near) * 0.5, 0.5), (far, 0.45))], "leg", smooth=False)
			make.turned("arm.eye", near, axis, [(-t * 0.62, w * 0.78), (t * 0.62, w * 0.78)], "leg", sides=18)
		m = a + (b - a) * 0.62
		make.block("web", m, way * np.linalg.norm(b - a) * 0.10, side * w * 0.20, axis * 0.032, "leg", 0.004)
		make.turned("eye", b, axis, [(-tip - t * 0.6, w * 0.60), (tip + t * 0.6, w * 0.60)], "leg", sides=18)
		make.turned("pin", a, axis, [(-spread - t * 0.95, 0.011), (-spread - t * 0.85, 0.017), (spread + t * 0.85, 0.017), (spread + t * 0.95, 0.011)], "chrome", sides=12)
	upper.turned("knee", elbow, axis, [(-0.058, 0.012), (0.058, 0.012)], "chrome", sides=12)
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


# --- the nose leg -------------------------------------------------------------
def strut(n):
	# The nose strut's own line: a place on it by height, and off it ahead and out
	d = unit(point(n["slope"], 1.0))     # up along it
	at = lambda h, z=0.0, ahead=0.0: point(n["pivot"][0] + (h - n["pivot"][1]) * n["slope"], h, z) + np.array([-d[1], d[0], 0]) * ahead
	return d, at


def nose():
	n, rig = FACTS["nose"], Rig(1)
	pivot, axle = point(*n["pivot"]), point(*n["axle"])
	turn = between(axle - pivot, point(*n["stowed"]) - pivot, OUT)
	moments = times()
	leg = rig.add("gear_nose_strut", None, OUT, pivot, turn, "gear.nose", [[u, turn * (1 - eased(u))] for u in moments])
	up, at = strut(n)
	fore = at(0, 0, 1.0) - at(0)
	c, r = n["collar"], n["column"]

	# the yoke: a trunnion across the well, two arms down to the column and the web between them
	leg.tube("trunnion", [pivot - OUT * 0.285, pivot + OUT * 0.285], 0.042, "leg", sides=18)
	for z in (-1, 1):
		leg.turned("trunnion.head", pivot + OUT * 0.225 * z, OUT, [(-0.022, 0.056), (0.022, 0.056)], "leg", sides=18)
		arm = [(pivot + point(0, 0, 0.205 * z), 0.052, 0.030), (at(-0.62, 0.180 * z), 0.056, 0.030), (at(-0.76, 0.115 * z), 0.060, 0.034), (at(-0.86, 0.045 * z), 0.064, 0.044)]
		leg.rings("yoke", [[p + fore * x * a + OUT * y * b for x, y in ((1, 0.6), (0.6, 1), (-0.6, 1), (-1, 0.6), (-1, -0.6), (-0.6, -1), (0.6, -1), (1, -0.6))] for p, a, b in arm], "leg", smooth=False)
		leg.plate("yoke.web", [at(-0.575, 0.19 * z), at(-0.575, 0.05 * z), at(-0.62, 0.015 * z), at(-0.80, 0.01 * z), at(-0.80, 0.06 * z), at(-0.70, 0.13 * z)], fore * 0.030, "leg")
	leg.tube("column", [at(-0.50), at(-0.78), at(c + 0.06), at(c + 0.055)], [0.045, r, r, r + 0.004], "leg", sides=28)
	for h in (-0.875, -1.085):       # the bands that hold the lamps' bracket
		leg.band("band", at(h), up, [(-0.014, r), (-0.012, r + 0.007), (0.012, r + 0.007), (0.014, r)], "leg", sides=28)
		for z in (-1, 1):
			leg.block("band.lug", at(h, 0.078 * z, 0.0), fore * 0.020, up * 0.012, OUT * 0.014, "leg", 0.004)
			leg.turned("band.bolt", at(h, 0.082 * z, 0.016), fore, [(-0.036, 0.006), (0.012, 0.006)], "metal", sides=8)
	# the drag jack's lug behind
	lug = point(*n["jack"]["lug"])
	for z in (-0.030, 0.030):
		leg.plate("lug", [at(-0.93, z, -0.03), lug + point(-0.01, 0.050, z), lug + point(0.036, 0.030, z), lug + point(0.046, -0.004, z), lug + point(0.026, -0.038, z), at(-1.075, z, -0.03)], OUT * 0.022, "leg")
	leg.turned("lug.pin", lug, OUT, [(-0.058, 0.016), (-0.056, 0.024), (-0.046, 0.024), (-0.044, 0.016), (0.044, 0.016), (0.046, 0.024), (0.056, 0.024), (0.058, 0.016)], "chrome", sides=12)

	lamps(leg, n, at, up, fore)

	# the wiring: from the well down the column's front to the lamps, and down its back to the steering
	for z in (-1, 1):
		leg.tube("wire", [at(-0.58, 0.03 * z, 0.075), at(-0.70, 0.035 * z, 0.088), at(-0.76, -0.012 * z, 0.110), at(-0.755, 0.050 * z, 0.125), at(-0.80, 0.072 * z, 0.120), at(-0.866, 0.068 * z, 0.115)], 0.0075, "dark", sides=8)
		leg.turned("plug", at(-0.868, 0.068 * z, 0.115), -up, [(-0.028, 0.010), (-0.026, 0.0125), (0.0, 0.0125), (0.002, 0.0145), (0.013, 0.0145)], "dark", sides=12)
		leg.turned("plug.ring", at(-0.880, 0.068 * z, 0.115), -up, [(0, 0.0125), (0.010, 0.0125)], "blue", sides=12)
	leg.tube("wire.back", [at(-0.60, -0.06, -0.075), at(-0.86, -0.045, -0.082), at(-1.00, -0.050, -0.082), at(-1.12, -0.048, -0.085), at(-1.20, -0.030, -0.105)], 0.010, "dark", sides=8)
	for h in (-0.90, -1.10):
		leg.turned("wire.clip", at(h, -0.047, -0.082), up, [(-0.007, 0.0135), (0.007, 0.0135)], "yellow", sides=10)
	for z in (0.012, 0.034):
		leg.tube("pipe", [at(-0.55, z, 0.072), at(-0.82, z, 0.074), at(-1.07, z, 0.074)], 0.006, "chrome", sides=8)
	leg.plate("placard", [at(h, z, 0.0675) for h, z in ((-0.665, -0.045), (-0.665, 0.045), (-0.70, 0.045), (-0.70, -0.045))], fore * 0.002, "dark")

	# the collar the steering turns in, its jack and the damper beside it
	leg.turned("collar", at(c + 0.055), -up, [(0, 0.070), (0.002, 0.083), (0.016, 0.083), (0.018, 0.074), (0.052, 0.074), (0.054, 0.090), (0.072, 0.090), (0.074, 0.076), (0.112, 0.076), (0.114, 0.088), (0.128, 0.088), (0.130, 0.074), (0.158, 0.074), (0.160, 0.060)], "leg", sides=32)
	jack = (at(-1.205, 0.100, 0.345), at(-1.205, -0.005, 0.050))
	run = unit(jack[0] - jack[1])
	leg.tube("steer", [jack[0], jack[1]], 0.036, "leg", sides=20)
	leg.turned("steer.end", jack[0], run, [(-0.020, 0.036), (-0.018, 0.043), (0.002, 0.043), (0.004, 0.034)], "metal", sides=12)
	leg.turned("steer.nut", jack[0] + run * 0.003, run, [(0, 0.024), (0.010, 0.024), (0.012, 0.018)], "dark", sides=6)
	leg.tube("steer.rod", [jack[0], jack[0] + run * 0.055], 0.0125, "chrome", sides=12)
	leg.block("steer.foot", at(-1.205, 0.000, 0.066), run * 0.045, up * 0.040, unit(np.cross(run, up)) * 0.050, "leg", 0.010)
	damper = (at(-1.168, 0.050, 0.315), at(-1.178, -0.040, 0.125), at(-1.184, -0.092, 0.015))
	leg.tube("damper", damper[:2], 0.017, "dark", sides=16)
	leg.tube("damper.rod", damper[1:], 0.007, "chrome", sides=8)
	for p, q in (damper[:2], damper[1::-1]):
		leg.turned("damper.end", p, unit(p - q), [(-0.022, 0.017), (-0.020, 0.0195), (0.002, 0.0195), (0.004, 0.012)], "chrome", sides=14)
	leg.turned("damper.eye", damper[2], up, [(-0.014, 0.016), (0.014, 0.016)], "leg", sides=14)
	leg.block("damper.lug", at(-1.202, -0.080, 0.005), fore * 0.026, up * 0.008, OUT * 0.026, "leg", 0.004)
	for h, z in ((-1.165, 0.030), (-1.235, -0.020)):     # valves on its front
		leg.block("valve", at(h, z, 0.088), fore * 0.018, up * 0.014, OUT * 0.026, "leg", 0.005)
		leg.turned("valve.end", at(h, z - 0.026, 0.088), -OUT, [(0, 0.009), (0.018, 0.009), (0.020, 0.006), (0.028, 0.006)], "metal", sides=8)
	leg.tube("hose", [at(-1.16, 0.052, 0.095), at(-1.145, 0.0, 0.115), at(-1.15, -0.055, 0.090), at(-1.18, -0.075, 0.020), at(-1.215, -0.070, -0.060)], 0.0055, "dark", sides=8)
	leg.tube("hose", [at(-1.10, 0.03, 0.105), at(-1.14, 0.055, 0.110), at(-1.20, 0.100, 0.060), at(-1.27, 0.088, 0.045), at(-1.285, 0.030, 0.080)], 0.005, "chrome", sides=8)

	# what turns with the wheel: the sleeve, the piston, the fork
	steer = rig.add("gear_nose_steering", "gear_nose_strut", up, at(c), 0.0, "steering", [[-math.pi, -math.pi], [math.pi, math.pi]])
	steer.turned("sleeve", at(c - 0.105), -up, [(0, 0.055), (0.002, 0.070), (0.036, 0.070), (0.040, 0.064), (0.053, 0.064), (0.055, 0.050)], "leg", sides=28)
	high, low = (point(*n["link"][k]) for k in ("upper", "lower"))
	steer.block("link.lug", high + point(-0.030, 0.004), AHEAD * 0.034, UP * 0.020, OUT * 0.040, "leg", 0.008)
	oleo = rig.add("gear_nose_oleo", "gear_nose_steering", up, at(-1.4), 0.0, "oleo.nose", [[0, 0], [n["travel"], n["travel"]]], motion="slide")
	crown = n["crown"]
	oleo.tube("piston", [at(-1.20), at(crown + 0.02)], n["piston"], "chrome", sides=28)
	fork(oleo, n, at, up, fore, axle)
	oleo.block("link.lug", low + point(-0.026, -0.006), AHEAD * 0.034, UP * 0.022, OUT * 0.040, "leg", 0.008)
	links(rig, "gear_nose", "gear_nose_steering", "gear_nose_oleo", high, low, n["link"]["lengths"], point(1, 0), up, n["travel"], "oleo.nose", (0.030, 0.018))

	wheel = rig.add("gear_nose_wheel", "gear_nose_oleo", -OUT, axle, 0.0, "wheel.nose", [[-math.pi, -math.pi], [math.pi, math.pi]])
	tyre(wheel, axle, n["radius"], n["width"], n["rim"])
	for z in (-1, 1):
		face, k = OUT * z, n["rim"]
		wheel.torus("hub", axle, face, [(0.0, 0.030), (0.0, k - 0.02), (0.092, k), (0.099, k + 0.004), (0.101, k - 0.002), (0.094, k - 0.010), (0.084, k - 0.013), (0.080, k - 0.022), (0.060, k - 0.030), (0.040, k - 0.055), (0.036, 0.062), (0.052, 0.052), (0.070, 0.044), (0.084, 0.043), (0.085, 0.030)], "wheel", sides=48)
		wheel.bolts("hub.bolt", axle + face * 0.037, face, 0.092, 12, 0.009, 0.020, "metal")
		wheel.torus("hub.seal", axle, face, [(0.072, 0.028), (0.072, 0.045), (0.088, 0.045), (0.088, 0.028)], "dark", sides=24)
	brace(rig, n, turn, moments)
	return rig


def lamps(leg, n, at, up, fore):
	# The pair of lamps on the column's front: each a black case with a rounded top
	# and foot, four rows of small lenses behind one glass
	m = n["lamps"]
	middle = at(m["height"])
	deep = middle[0] - m["station"]           # how far ahead of the column's line the glass stands
	w, h = m["width"] / 2, m["tall"] / 2
	def ring(z, ahead, shrink):
		a = np.linspace(0, math.pi, 13)
		r = w - shrink
		q = [(r * math.cos(t), h - w + r * math.sin(t)) for t in a] + [(-r * math.cos(t), -(h - w) - r * math.sin(t)) for t in a]
		return [at(m["height"] + y, z + x, ahead) for x, y in q]
	for side in (-1, 1):
		z = m["side"] * side
		leg.rings("lamp", [ring(z, deep - 0.078, 0.016), ring(z, deep - 0.070, 0.006), ring(z, deep - 0.006, 0.002), ring(z, deep, 0.0), ring(z, deep + 0.006, 0.003), ring(z, deep + 0.006, 0.010), ring(z, deep - 0.012, 0.011), ring(z, deep - 0.030, 0.0115)], "dark", recess="lamp_white")
		q = np.array(ring(z, 0.0, 0.0125))[13:]                          # dark behind the lenses, pale above them
		q = np.vstack([q[-1] + up * (0.050 + h - w), q[0] + up * (0.050 + h - w), q])
		leg.slab("lamp.floor", np.array([q + fore * (deep - k) for k in (0.0310, 0.0293)]), "dark")
		dish = lambda y, x, size, back=0.0: leg.turned("dish", at(m["height"] + y, z + x, deep - 0.0305 - back), fore, [(0.0, size * 0.80), (0.016, size), (0.017, size * 0.94), (0.006, size * 0.62), (0.002, size * 0.30)], "chrome", sides=16, recess="lens")
		for height, back in ((0.040, 0.002), (0.019, 0.0), (-0.011, 0.0), (-0.036, 0.002)):      # each row lapped by the next
			for j in (-1, 0, 1):
				dish(height, j * 0.0318, 0.0168, back)
		dish(-0.079, 0.0, 0.0215)
		for j in (-1, 1):        # beside the lowest, ribbed glass
			for k in range(3):
				leg.block("rib", at(m["height"] - 0.079, z + j * (0.0255 + 0.0055 * k), deep - 0.024), fore * 0.006, up * (0.016 - 0.0025 * k), OUT * 0.0019, "lens", 0.001)
		for height, half in ((0.0045, 0.0017), (-0.081, 0.0013)):
			leg.block("bar", at(m["height"] + height, z, deep - 0.0125), fore * 0.0015, up * half, OUT * (w - 0.0115 if height > 0 else w - 0.019), "metal", 0.0004)
		for j in (-1, 1):        # its fixings along the side
			for t in (-0.05, 0.0, 0.05):
				leg.turned("lamp.screw", at(m["height"] + t, z + j * (w - 0.002), deep - 0.03), OUT * j, [(0, 0.005), (0.005, 0.005)], "metal", sides=6)
	for t in (-0.084, 0.092):
		leg.block("lamps.arm", at(m["height"] + t, 0, 0.068), fore * 0.022, up * 0.012, OUT * 0.095, "dark", 0.004)


def fork(oleo, n, at, up, fore, axle):
	# The fork: a crown over the tyre and an arm each side with two slots through it, drawn
	# back to the axle. One band of rounded section run over the wheel
	f, crown = n["fork"], n["crown"]
	head = at(crown)
	oleo.turned("crown", head, up, [(-0.055, 0.050), (-0.040, 0.060), (0.0, 0.058), (0.018, 0.050), (0.022, 0.046)], "leg", sides=28)
	w = (f["outer"] + f["inner"]) / 2
	# the arch: across the top from the middle to where the arm goes straight
	run = []        # (place, half thickness, half depth fore and aft)
	drop = axle[1] - crown
	for t in np.linspace(0, math.pi / 2, 9):
		z, h = w * math.sin(t), crown - 0.022 - 0.120 * (1 - math.cos(t))
		run.append((point(at(h)[0] + 0.010 * math.sin(t), h, z), math.pi / 2 - t, 0.030, 0.060 - 0.010 * math.sin(t)))
	low = run[-1][0]
	def arm(h):       # below the arch: how far back, how thick and how deep
		k = (low[1] - h) / (low[1] - axle[1])
		return point(low[0] + (axle[0] - low[0]) * (k * k * (3 - 2 * k)), h, w + 0.004 * k), 0.0, 0.028 - 0.013 * k, 0.050 - 0.012 * k
	def section(place, turn, a, b, side):
		out = np.array([0, math.sin(turn), math.cos(turn)])
		q = [(1, 0.62), (0.62, 1), (-0.62, 1), (-1, 0.62), (-1, -0.62), (-0.62, -1), (0.62, -1), (1, -0.62)]
		return [(place + out * x * a + fore * y * b) * [1, 1, side] for x, y in q]
	for side in (-1, 1):
		oleo.rings("arch", [section(*r, side) for r in run], "leg")
		side_ = lambda q: np.asarray(q) * [1, 1, side]
		top, foot = low[1] - 0.052, axle[1] + 0.052
		oleo.rings("arm.head", [section(*run[-1], side), section(*arm(low[1] - 0.03), side), section(*arm(top), side)], "leg", smooth=False)
		levels = np.linspace(top + 0.004, foot - 0.004, 13)
		for k in (-1, 1):       # its rails
			rows = []
			for h in levels:
				q, _, x, y = arm(h)
				rows.append([side_(q + OUT * i * x + fore * k * j) for i, j in ((1, y * 0.55), (1, y * 0.86), (0.7, y), (-0.7, y), (-1, y * 0.86), (-1, y * 0.55))])
			oleo.rings("arm.rail", rows, "leg", smooth=False)
			wide = lambda h: arm(h)[3] * 0.60      # and half the web, the slots' half cut out of its middle
			line = [(wide(h), h) for h in levels] + [(0.0, foot - 0.004)]
			for middle in ((top + foot) / 2 - 0.050, (top + foot) / 2 + 0.050):
				line += [(0.0, middle - 0.036)] + [(0.0185 * abs(math.sin(v)) ** 0.5, middle - 0.036 * np.sign(math.cos(v)) * abs(math.cos(v)) ** 0.5) for v in np.linspace(0.12, math.pi - 0.12, 15)] + [(0.0, middle + 0.036)]
			line += [(0.0, top + 0.004)]
			oleo.slab("arm.web", [[side_(arm(h)[0] + OUT * arm(h)[2] * i + fore * k * r) for r, h in line] for i in (-0.72, 0.72)], "leg")
		oleo.rings("arm.foot", [section(*arm(foot), side), section(*arm(axle[1] + 0.03), side), section(*arm(axle[1]), side)], "leg", smooth=False)
		oleo.turned("axle.boss", axle + OUT * side * (w + 0.004), OUT * side, [(-0.030, 0.034), (-0.018, 0.037), (0.016, 0.037), (0.018, 0.030), (0.030, 0.029), (0.030, 0.018), (0.012, 0.018)], "leg", sides=24, recess="leg")
	oleo.tube("axle", [axle - OUT * (w + 0.02), axle + OUT * (w + 0.02)], 0.026, "chrome", sides=18)
	# the towing lug on the crown's front
	tow = at(crown - 0.050, 0.0, 0.075)
	for h in (-0.026, 0.026):
		oleo.block("tow", tow + up * h - fore * 0.004, fore * 0.022, up * 0.006, OUT * 0.017, "leg", 0.004)
	oleo.turned("tow.roller", tow + fore * 0.006, up, [(-0.034, 0.011), (0.034, 0.011)], "metal", sides=12)
	oleo.turned("tow.nut", tow + fore * 0.006 - up * 0.034, -up, [(0, 0.013), (0.010, 0.013), (0.016, 0.006)], "leg", sides=10)


def brace(rig, n, turn, moments):
	# The drag brace, which is also the jack: hinged in the well behind the leg and
	# drawn out as the leg goes forward. The panel that shuts its slot hangs under it
	j, pivot = n["jack"], point(*n["pivot"])
	root, end = point(*j["root"]), point(*j["lug"])
	def lug(u):
		r, o = turning(OUT, turn * (1 - eased(u)), pivot)
		return r @ end + o
	jack = pivoted(rig, "gear_nose_brace", None, OUT, root, end, lug, "gear.nose", moments)
	way, length = unit(end - root), np.linalg.norm(end - root)
	over = np.cross(OUT, way)
	over *= np.sign(over[1])
	barrel, r = np.linalg.norm(point(j["front"], root[1] + (j["front"] - root[0]) * way[1] / way[0]) - root), j["radius"]
	t = lambda x: root + way * x
	jack.tube("barrel", [t(-0.02), t(0.03), t(0.035), t(barrel - 0.10), t(barrel - 0.095), t(barrel - 0.008), t(barrel)], [0.03, 0.038, r, r, r + 0.006, r + 0.006, r + 0.001], "leg", sides=26)
	jack.band("barrel.band", t(barrel - 0.33), way, [(0, r), (0.001, r + 0.001), (0.032, r + 0.001), (0.033, r)], "metal", sides=26)
	jack.band("barrel.ring", t(barrel - 0.47), way, [(0, r), (0.002, r + 0.007), (0.022, r + 0.007), (0.024, r)], "leg", sides=26)
	jack.turned("gland", t(barrel - 0.012), way, [(0, r + 0.0005), (0.012, r + 0.0005), (0.013, 0.024)], "metal", sides=20)
	jack.turned("root.pin", root, OUT, [(-0.075, 0.020), (0.075, 0.020)], "chrome", sides=12)
	jack.turned("root.eye", root, OUT, [(-0.034, 0.040), (0.034, 0.040)], "leg", sides=18)
	jack.tube("line", [t(barrel - 0.06) + over * 0.062, t(barrel - 0.22) + over * 0.066, t(barrel - 0.45) + over * 0.062, t(0.08) + over * 0.060], 0.006, "chrome", sides=8)
	jack.block("port", t(barrel - 0.055) + over * 0.056, way * 0.020, over * 0.014, OUT * 0.016, "leg", 0.004)
	jack.turned("port.end", t(barrel - 0.055) + over * 0.068, over, [(0, 0.009), (0.014, 0.009), (0.016, 0.006), (0.022, 0.006)], "metal", sides=8)
	keys = [[u, np.linalg.norm(lug(u) - root) - length] for u in moments]
	pull = keys[0][1]        # at rest it stands drawn out
	rod = rig.add("gear_nose_brace_rod", "gear_nose_brace", way, root, 0.0, "gear.nose", [[u, v - pull] for u, v in keys], motion="slide")
	p = lambda x: root + way * (x + pull)
	rod.tube("rod", [p(barrel - 0.40), p(length - 0.030)], 0.021, "chrome", sides=18)
	rod.turned("rod.nut", p(length - 0.050), way, [(-0.016, 0.026), (0.012, 0.026)], "leg", sides=6)
	rod.turned("rod.eye", p(length), OUT, [(-0.018, 0.032), (0.018, 0.032)], "leg", sides=20)


# --- the main legs ------------------------------------------------------------
def standing(m):
	# The strut's own line: a place on it by height, off it along the scissors' way, and across that
	d = -unit(m["along"])       # up along it
	c, way = point(*m["centre"]), unit(m["link"]["toward"])
	across = np.cross(d, way)
	across *= np.sign(across @ OUT)
	at = lambda h, fore=0.0, side=0.0: c + d * ((h - c[1]) / d[1]) + way * fore + across * side
	return d, way, across, at


def main(side):
	m, rig = FACTS["main"], Rig(1 if side == "right" else -1)
	name, s = f"gear_{side}", m["stow"]
	hinge, axis, angle = point(*s["hinge"]), unit(s["axis"]), math.radians(s["angle"])
	moments = times(SPAN)
	leg = rig.add(f"{name}_strut", None, axis, hinge, angle, "gear.main", [[u, angle * (1 - eased(u, SPAN))] for u in moments])
	moved = carried
	up, fore, across, at = standing(m)
	b = {k: point(*v) if isinstance(v, list) else v for k, v in m["brace"].items()}
	yoke(leg, m, hinge, axis)
	trunk(leg, m, b["foot"], unit(b["pin"]), at, up)

	l = m["link"]
	high, low = at(*l["upper"]), at(*l["lower"])
	leg.block("link.lug", high - fore * 0.030, fore * 0.040, up * 0.036, across * 0.040, "leg", 0.010)
	leg.turned("link.bolt", high - across * 0.075, -across, [(0, 0.024), (0.030, 0.022), (0.034, 0.012), (0.055, 0.011)], "leg", sides=14)

	# what the oleo carries: the piston, the housing round the axle, the brake
	oleo = rig.add(f"{name}_oleo", f"{name}_strut", up, at(-1.5), 0.0, f"oleo.{side}", [[0, 0], [m["travel"], m["travel"]]], motion="slide")
	axle, end, r = point(*m["axle"]), m["foot"], m["housing"]
	oleo.tube("piston", [at(m["cylinder"] + 0.14), at(end + 0.27)], m["piston"], "chrome", sides=32)
	oleo.rings("housing", [[at(h) + fore * a * math.cos(t) + across * w * math.sin(t) for t in np.arange(28) * math.pi / 14] for h, a, w in ((end + 0.285, r - 0.003, r - 0.003), (end + 0.280, r, r), (end + 0.16, r, r + 0.001), (end + 0.05, r - 0.002, r), (end + 0.006, r - 0.004, r - 0.002), (end, r - 0.010, r - 0.008))], "leg")
	inner = at(axle[1])
	oleo.tube("axle.house", [inner + (axle - inner) * t for t in (0.0, 0.20, 0.40, 0.52, 0.56)], [0.074, 0.080, 0.092, 0.094, 0.082], "leg", sides=28)
	oleo.turned("axle", axle, OUT, [(-0.24, 0.045), (0.10, 0.045), (0.12, 0.036)], "chrome", sides=20)
	oleo.turned("jack.pad", at(end + 0.002) - AHEAD * 0.035, -up, [(-0.02, 0.018), (0.012, 0.017), (0.026, 0.010)], "chrome", sides=14)
	oleo.block("link.lug", low - fore * 0.034, fore * 0.040, up * 0.030, across * 0.040, "leg", 0.010)
	brake(oleo, m, axle, at)
	upper, lower, knee = links(rig, name, f"{name}_strut", f"{name}_oleo", high, low, l["lengths"], fore, up, m["travel"], f"oleo.{side}", (0.046, 0.030))
	hoses(leg, upper, lower, oleo, at, fore, across, up, high, low, knee, axle)

	wheel = rig.add(f"{name}_wheel", f"{name}_oleo", -OUT, axle, 0.0, f"wheel.{side}", [[-math.pi, -math.pi], [math.pi, math.pi]])
	hubbed(wheel, m, axle)
	folding(rig, name, m, b, moved, moments)
	return rig


def yoke(leg, m, hinge, axis):
	# The broad casting the leg hangs from: a plate facing ahead, its inboard arm reaching up to one end of the hinge
	# and down to the jack's lug, with the hinge's tube behind it
	y = m["yoke"]
	turn, middle = math.radians(y["turn"]), point(*y["place"])
	aft = np.array([math.cos(turn), 0, -math.sin(turn)])
	on = lambda z, h, d=0.0: point(middle[0] + (z - middle[2]) * math.tan(turn), h, z) + aft * d
	def slab(name, outline, faces, finish):
		leg.slab(name, [[on(z, h, d) for z, h in (inset(outline, by) if by else outline)] for by, d in faces], finish)
	slab("yoke", rounded(y["outline"]), ((0.012, 0.0), (0.004, 0.004), (0.0, 0.013), (0.0, 0.072), (0.010, 0.085)), "leg")
	slab("yoke.rib", rounded(y["rib"]), ((0.012, -0.007), (0.004, -0.005), (0.0, 0.004)), "leg")
	(z0, h0, r0), (z1, h1, r1) = y["bosses"]
	leg.turned("yoke.disc", on(z1, h1), -aft, [(-0.004, r1), (0.003, r1), (0.005, r1 - 0.003)], "leg", sides=32)
	for z, h, k in ((z0, h0, 0.007), (z1, h1, 0.005)):
		leg.turned("yoke.boss", on(z, h), -aft, [(-0.004, 0.022), (k + 0.005, 0.021), (k + 0.007, 0.018)], "leg", sides=8)
		leg.turned("yoke.bolt", on(z, h), -aft, [(0.0, 0.008), (k + 0.0085, 0.008)], "dark", sides=14)
	z, h, r = y["hole"]
	leg.turned("yoke.hole", on(z, h), -aft, [(-0.004, r), (0.0082, r)], "dark", sides=26)

	# the hinge's tube, from the end of the inboard arm up and aft to the outboard pivot, and the ribs that tie it to the plate
	along = lambda z: hinge + axis * ((z - hinge[2]) / axis[2])
	leg.tube("hinge", [along(1.055), along(1.575)], 0.043, "leg", sides=24)
	for z in (1.080, 1.550):
		leg.turned("hinge.head", along(z), axis, [(-0.032, 0.052), (-0.028, 0.057), (0.028, 0.057), (0.032, 0.052)], "leg", sides=26)
	for z, high, low in ((1.12, -0.375, -0.53), (1.26, -0.330, -0.58), (1.40, -0.310, -0.62), (1.51, -0.310, -0.50)):
		c = along(z)
		leg.slab("hinge.rib", [[p + OUT * k for p in (on(z, high, 0.06), on(z, low, 0.06), c - unit(point(-axis[1], axis[0])) * 0.040, c + point(0.036, 0.020), c + unit(point(-axis[1], axis[0])) * 0.040)] for k in (-0.012, 0.012)], "leg")
	leg.slab("hinge.arm", [[on(z, h, d) for z, h in ((1.455, -0.31), (1.545, -0.31), (1.548, -0.42), (1.470, -0.47))] for d in (0.05, 0.10)] + [[along(z) + point(0.0, k) for z, k in ((1.44, 0.035), (1.545, 0.035), (1.545, -0.035), (1.44, -0.035))]], "leg")

	# the jack's lug at the end of the inboard arm
	lug = point(*m["jack"]["lug"])
	for k in (-0.027, 0.027):
		leg.turned("jack.lug", lug + axis * k, axis, [(-0.009, 0.030), (-0.007, 0.034), (0.007, 0.034), (0.009, 0.030)], "leg", sides=22)
		root = on(1.215, -0.615, 0.030) + axis * k * 0.8
		way = unit(root - lug)
		over = unit(np.cross(axis, way))
		leg.plate("jack.arm", [lug + over * 0.032, lug - over * 0.032, root - over * 0.040, root + over * 0.040], axis * 0.018, "leg")
	leg.turned("jack.pin", lug, axis, [(-0.050, 0.013), (0.050, 0.013)], "chrome", sides=14)
	leg.turned("jack.nut", lug - axis * 0.036, -axis, [(0, 0.022), (0.016, 0.022), (0.018, 0.016), (0.026, 0.014)], "leg", sides=6)

	# the makers' plate low on its front: how the oleo and the tyres are filled
	p = y["placard"]
	corners = [on(z, h, -0.0012) for z, h in ((p[0][0], p[0][1]), (p[0][0] - 0.091, p[0][1] - 0.016), (p[1][0], p[1][1]), (p[1][0] + 0.091, p[1][1] + 0.016))]
	leg.plate("placard", corners, aft * 0.002, "strip")


def trunk(leg, m, foot, axis, at, up):
	# From the yoke down to the collar: a box with two cheeks ahead of it that hold the brace's foot, and the
	# flange that clamps the cylinder, a bolt through its ears either side
	places = ((-0.640, 13.205, 0.060, 1.388, 0.082), (-0.760, 13.214, 0.070, 1.380, 0.078), (-0.840, 13.214, 0.074, 1.374, 0.078), (-0.940, 13.205, 0.088, 1.370, 0.077), (-1.020, 13.200, 0.093, 1.372, 0.080), (-1.100, 13.198, 0.094, 1.380, 0.083), (-1.185, 13.198, 0.096, 1.393, 0.088))
	def column(h, grown=0.0):       # its section: middle and half breadth aft and out, between a circle and a square
		s_, a_, z_, c_ = (np.interp(-h, [-q[0] for q in places], [q[i] for q in places]) for i in (1, 2, 3, 4))
		ring = np.linspace(0, 2 * math.pi, 32, endpoint=False)
		return [point(s_ + (a_ + grown) * abs(math.cos(v)) ** 0.7 * np.sign(math.cos(v)), h, z_ + (c_ + grown) * abs(math.sin(v)) ** 0.7 * np.sign(math.sin(v))) for v in ring]
	leg.rings("trunk", [column(q[0]) for q in places], "leg")
	leg.rings("trunk.band", [column(h, k) for h, k in ((-0.898, -0.004), (-0.8982, 0.0014), (-0.9258, 0.0014), (-0.926, -0.004))], "aerial")
	back = np.cross(axis, up)
	back *= np.sign(-back @ AHEAD)          # square to the pin, as the cheeks stand
	lay = lambda x, y: back * x + up * y
	for k in (-1, 1):
		c = foot + axis * k * 0.0735
		a = np.linspace(0, math.pi, 13)
		nose = [c + lay(-0.047 * math.sin(t), 0.047 * math.cos(t)) for t in a[:10]]
		line = [c + lay(0.110, -0.03), c + lay(0.110, 0.0), c + lay(0.050, 0.030), *nose, c + lay(-0.016, -0.120), c + lay(0.020, -0.212), c + lay(0.110, -0.212)]
		flat = [((p - c) @ back, (p - c) @ up) for p in line]
		leg.slab("cheek", [[c + lay(*q) + axis * d for q in (inset(flat, by) if by else flat)] for by, d in ((0.004, -0.0125), (0.0, -0.0085), (0.0, 0.0085), (0.004, 0.0125))], "leg")
		leg.turned("cheek.pad", c + axis * k * 0.0115, axis * k, [(-0.002, 0.040), (0.004, 0.038), (0.005, 0.030)], "leg", sides=26)
	# the pocket between the cheeks: a face set back, and the lip under it
	inside = foot + back * 0.045
	leg.block("pocket", inside + lay(0.022, -0.115), back * 0.018, up * 0.095, axis * 0.066, "leg", 0.006)
	leg.block("pocket.lip", inside + lay(0.004, -0.200), back * 0.034, up * 0.016, axis * 0.066, "leg", 0.010)
	leg.turned("foot.pin", foot, axis, [(-0.090, 0.018), (-0.088, 0.022), (0.088, 0.022), (0.090, 0.018)], "chrome", sides=20)
	for k in (-1, 1):
		leg.turned("foot.nut", foot + axis * k * 0.0865, axis * k, [(0, 0.030), (0.003, 0.031), (0.004, 0.026), (0.015, 0.026), (0.017, 0.020), (0.022, 0.019)], "leg", sides=6)
	# the flange, two rings bolted face to face, and the cylinder below it
	c, bottom = m["collar"], m["cylinder"]
	leg.turned("flange", at(c + 0.040), -up, [(0, 0.096), (0.010, 0.107), (0.034, 0.107), (0.036, 0.104), (0.039, 0.104), (0.041, 0.107), (0.060, 0.106), (0.068, 0.098), (0.090, 0.088), (0.125, 0.0805), (0.150, 0.078)], "leg", sides=40)
	leg.turned("cylinder", at(c - 0.08), -up, [(0, 0.077), (abs(bottom - c) - 0.088, 0.077), (abs(bottom - c) - 0.080, 0.075)], "leg", sides=36)
	ear = unit(point(0.36, 0, 0.93))
	flat = np.cross(up, ear)
	for k in (-1, 1):
		for h, t in ((-1.043, 0.030), (-1.083, 0.024), (c + 0.017, 0.022), (c - 0.012, 0.026)):
			q = at(h)
			tip = q + ear * k * m["ears"]
			round_ = [tip + ear * k * 0.024 * math.cos(v) + flat * 0.024 * math.sin(v) for v in np.linspace(-1.35, 1.35, 9)]
			leg.plate("ear", [q + ear * k * 0.060 - flat * 0.050, *round_, q + ear * k * 0.060 + flat * 0.050], up * t, "leg")
		web = [(0.055, -1.025), (0.112, -1.030), (0.112, -1.068), (0.100, -1.083), (0.093, -1.105), (0.092, c + 0.050), (0.099, c + 0.030), (0.112, c + 0.020), (0.112, c - 0.004), (0.055, c - 0.004)]
		leg.slab("ear.web", [[at(h) + ear * k * r + flat * j for r, h in web] for j in (-0.028, 0.028)], "leg")
		rod = lambda h: at(h) + ear * k * m["ears"]
		leg.tube("ear.rod", [rod(-1.03), rod(c - 0.02)], 0.0095, "leg", sides=12)
		leg.turned("ear.nut", rod(-1.028), up, [(0, 0.022), (0.003, 0.022), (0.004, 0.019), (0.022, 0.019), (0.024, 0.012), (0.032, 0.011)], "leg", sides=6)
		leg.turned("ear.head", rod(c - 0.025), -up, [(0, 0.020), (0.016, 0.020), (0.018, 0.016)], "leg", sides=6)


def hoses(leg, upper, lower, oleo, at, fore, across, up, high, low, knee, axle):
	# The wiring and pipes down behind the leg and round its flange's inboard side, and the brake's three hoses: from a block on the scissors'
	# upper link, over their knee, down the lower link and on to the wheel. Each run rides on the member it is clipped to
	side = lambda h, out, aft=0.0: at(h) - OUT * out + point(aft, 0)
	run = [side(-0.62, 0.030, 0.085), side(-0.86, 0.052, 0.096), side(-0.975, 0.072, 0.088), side(-1.05, 0.166, 0.0), side(-1.14, 0.176, -0.01), side(-1.22, 0.150, -0.01), side(-1.30, 0.105, 0.0)]
	leg.tube("loom", run, 0.0125, "dark", sides=10)
	leg.tube("loom.loop", [side(-1.30, 0.105, 0.0), side(-1.36, 0.100, -0.045), side(-1.375, 0.098, -0.085), side(-1.35, 0.080, -0.105), side(-1.31, 0.055, -0.105)], 0.0105, "dark", sides=10)
	for i, a in enumerate((0.030, 0.042, 0.054)):
		leg.tube("pipe", [p + point(a, 0) for p in run], 0.0042, "chrome", sides=8)
	for i, h in ((3, -1.05), (1, -0.86), (5, -1.22)):
		leg.block("loom.clip", run[i] + point(0.022, 0), point(0.042, 0), up * 0.009, OUT * 0.016, "leg", 0.004)
	leg.turned("loom.tie", run[4], up, [(-0.005, 0.0145), (0.005, 0.0145)], "yellow", sides=12)

	hinge = unit(np.cross(fore, UP))
	hinge *= np.sign(hinge @ OUT)
	one, two = unit(knee - high), unit(low - knee)
	n1, n2 = np.cross(one, hinge), np.cross(two, hinge)
	n1, n2 = n1 * np.sign(n1 @ (fore + up)), n2 * np.sign(n2 @ (fore - up))
	first = lambda x, off, z=0.0: high + one * x + n1 * off + hinge * z
	second = lambda x, off, z=0.0: knee + two * x + n2 * off + hinge * z
	upper.block("manifold", first(0.075, 0.048), one * 0.030, n1 * 0.024, hinge * 0.055, "leg", 0.005)
	for z in (-0.032, 0.0, 0.032):
		upper.turned("union", first(0.100, 0.050, z), one, [(0, 0.013), (0.012, 0.013), (0.013, 0.010), (0.030, 0.010), (0.031, 0.012), (0.046, 0.012)], "metal", sides=6)
		upper.tube("brake.hose", [first(0.135, 0.050, z), first(0.21, 0.052, z), first(0.28, 0.062, z), knee + (n1 + n2) * 0.058 + hinge * z], 0.0092, "dark", sides=10)
		lower.tube("brake.hose", [knee + (n1 + n2) * 0.058 + hinge * z, second(0.055, 0.092, z), second(0.135, 0.090, z), second(0.215, 0.064, z), second(0.29, 0.056, z)], 0.0092, "dark", sides=10)
	for make, place, way, off in ((upper, first(0.20, 0.052), one, n1), (lower, second(0.135, 0.090), two, n2)):
		make.block("hose.clamp", place, way * 0.011, off * 0.0145, hinge * 0.052, "chrome", 0.005)
	upper.block("hose.bracket", knee - one * 0.02 + n1 * 0.036, one * 0.030, n1 * 0.014, hinge * 0.046, "leg", 0.005)
	lower.block("hose.stay", second(0.135, 0.050), two * 0.010, n2 * 0.030, hinge * 0.012, "leg", 0.004)
	oleo.block("hose.block", low + fore * 0.052 - up * 0.012, fore * 0.012, up * 0.016, hinge * 0.050, "leg", 0.005)
	for z, turn, drop in ((-0.032, 3.55, 0.05), (0.0, 4.15, 0.02), (0.032, 2.75, 0.0)):
		end = axle - OUT * 0.140 + (AHEAD * math.cos(turn - math.pi) + UP * math.sin(turn - math.pi)) * 0.150
		start = low + fore * 0.055 - up * 0.020 + hinge * z
		oleo.tube("brake.pipe", [start, start - up * 0.05 + fore * 0.018, (start + end) / 2 + fore * 0.045 - OUT * 0.02 - up * drop, end - OUT * 0.035, end], 0.0088, "red", sides=10)
		oleo.turned("brake.union", end, -OUT, [(-0.028, 0.014), (0.014, 0.014), (0.016, 0.011), (0.026, 0.010)], "chrome", sides=12)


def brake(oleo, m, axle, at):
	# The brake inside the wheel: its housing, the ring of pistons round it, and the wheel's speed sensor's lead
	oleo.turned("brake", axle, OUT, [(-0.112, 0.092), (-0.110, 0.176), (-0.086, 0.186), (-0.080, 0.200), (0.030, 0.200), (0.032, 0.10)], "dark", sides=40)
	oleo.bolts("brake.piston", axle - OUT * 0.110, -OUT, 0.142, 9, 0.032, 0.022, "metal")
	oleo.torus("brake.ring", axle - OUT * 0.112, OUT, [(-0.006, 0.100), (-0.006, 0.108), (0.004, 0.108), (0.004, 0.100)], "wheel", sides=36)
	side = lambda h, out, aft=0.0: at(h) - OUT * out + point(aft, 0)
	oleo.tube("sense", [side(-1.985, 0.074, -0.03), side(-1.93, 0.082, -0.03), side(-1.885, 0.090, -0.045), side(-1.880, 0.092, -0.080), side(-1.925, 0.070, -0.125), axle + point(-0.115, -0.045, -0.15)], 0.0075, "dark", sides=8)
	oleo.turned("sense.clip", side(-1.935, 0.081, -0.03), UP, [(-0.012, 0.013), (0.012, 0.013)], "yellow", sides=10)


def hubbed(wheel, m, axle):
	# A main wheel: a dark rim, and a bare casting nearly flush with the tyre's side, fifteen oval holes round it
	r, h, count = m["rim"], m["hub"], m["holes"]
	tyre(wheel, axle, m["radius"], m["width"], r, grooves=(0.62, 0.22))
	wheel.torus("rim", axle, OUT, [(-0.125, r - 0.014), (-0.134, r - 0.004), (-0.134, r + 0.010), (-0.126, r + 0.012), (-0.112, r - 0.001), (0.112, r - 0.001), (0.126, r + 0.012), (0.135, r + 0.010), (0.136, r - 0.002), (0.128, r - 0.012), (0.110, r - 0.018), (0.104, r - 0.030), (0.060, r - 0.034), (0.040, r - 0.024), (-0.080, r - 0.022)], "dark", sides=72)
	# the web: a ring at the hub and one at the rim, and between them a spoke either side of each hole, waisted as the holes are oval
	inner, outer, step = 0.134, 0.208, 2 * math.pi / count
	face = lambda q: 0.124 - 0.020 * (q - h) / (r - h)          # how far out the web's face stands: it cones in toward the rim
	wheel.torus("web.inside", axle, OUT, [(face(h) - 0.040, h - 0.012), (face(h), h - 0.012), (face(inner), inner + 0.001), (face(inner) - 0.036, inner + 0.001)], "metal", sides=60)
	wheel.torus("web.outside", axle, OUT, [(face(outer) - 0.032, outer - 0.001), (face(outer), outer - 0.001), (face(r - 0.026), r - 0.026), (face(r - 0.026) - 0.030, r - 0.026)], "metal", sides=60)
	for i in range(count):
		rows = []
		for k in range(11):
			t = 0.5 - 0.5 * math.cos(math.pi * k / 10)
			q = inner + (outer - inner) * t
			open_ = (0.50 + 0.10 * (1 - t)) * math.sqrt(max(0.0, 1 - abs(2 * t - 1) ** 2.6))       # the hole's share of the step here
			half = step * (1 - open_) / 2
			f = face(q)
			rows.append([axle + OUT * d + q * (AHEAD * math.cos(i * step + a) + UP * math.sin(i * step + a)) for d, a in ((f - 0.004, half), (f, half * 0.75), (f, -half * 0.75), (f - 0.004, -half), (f - 0.034, -half), (f - 0.034, half))])
		wheel.rings("web", rows, "metal", smooth=False)
	wheel.turned("hub", axle, OUT, [(0.050, h), (0.128, h), (0.133, h - 0.004), (0.135, h - 0.018), (0.142, h - 0.027), (0.146, h - 0.042), (0.147, 0.040), (0.153, 0.036), (0.155, 0.018)], "metal", sides=48)
	wheel.bolts("hub.bolt", axle + OUT * 0.133, OUT, h - 0.012, 10, 0.006, 0.007, "metal", turn=0.35)
	wheel.bolts("rim.bolt", axle + OUT * (face(r - 0.034) - 0.001), OUT, r - 0.034, count, 0.0050, 0.007, "dark", turn=step / 2)


def folding(rig, name, m, b, moved, moments):
	# The folding brace ahead of the leg, and the jack that lifts it. The brace's two links are hinged alike, so they
	# stay in one plane, but the leg's hinge is skewed to their pins: the whole brace swivels at its top to follow
	axis = unit(b["pin"])
	flat = lambda v: v - axis * (v @ axis)
	top, elbow, foot = b["top"], b["elbow"], b["foot"]
	one, two = np.linalg.norm(flat(elbow - top)), np.linalg.norm(flat(foot - elbow))
	line = unit(flat(foot - top))
	ahead = np.cross(axis, line)
	ahead *= np.sign(ahead @ AHEAD)
	tilt = math.radians(b["cardan"])
	swivel = unit(line * math.cos(tilt) + ahead * math.sin(tilt))
	# standing, the links run in one line but for a little bend aft, and it is that way they fold: which way the
	# pins and the elbow point is carried from place to place
	spun, pins, bend = {}, axis, flat(elbow - (top + foot) / 2)
	for u in np.linspace(1, 0, 201):
		chord = moved(foot, u) - top
		q = unit(np.cross(swivel, chord))
		pins = q * np.sign(q @ pins)
		spun[round(float(u), 3)] = between(axis, pins, swivel)
	def level(u):       # how far the brace has swivelled, and the foot's place in its plane
		lower_, upper_ = math.floor(u * 200) / 200, math.ceil(u * 200) / 200
		k = (u - lower_) * 200
		about = spun[round(lower_, 3)] * (1 - k) + spun[round(upper_, 3)] * k
		return about, turning(swivel, -about, top)
	def planted(u):
		r, o = level(u)[1]
		return r @ moved(foot, u) + o
	sides = {}
	for u in np.linspace(1, 0, 201):
		n = np.cross(axis, unit(flat(planted(u) - top)))
		bend = n * np.sign(n @ bend)
		sides[round(float(u), 3)] = bend
	def knee(u):
		return linked(top, top + flat(planted(u) - top), one, two, sides[round(round(u * 200) / 200, 3)]) + axis * ((elbow - top) @ axis)
	turns = [[u, level(u)[0]] for u in moments]
	yoke_ = rig.add(f"{name}_brace", None, swivel, top, turns[0][1], "gear.main", turns)
	upper = pivoted(rig, f"{name}_brace_upper", f"{name}_brace", axis, top, elbow, knee, "gear.main", moments)
	def under(u):       # the foot, told in the upper link's own frame
		r, _ = turning(axis, between(flat(elbow - top), flat(knee(u) - top), axis), top)
		return r.T @ (planted(u) - top) + top
	lower = pivoted(rig, f"{name}_brace_lower", f"{name}_brace_upper", axis, elbow, foot, under, "gear.main", moments)
	# the lower link's foot turns about the link, under its band, to stay on the leg's pin as that leans away
	down = unit(foot - elbow)
	twists, last = [], 0.0
	for u in sorted(moments, reverse=True):
		d = unit(flat(planted(u) - knee(u)))
		pin = level(u)[1][0] @ (moved(foot + axis, u) - moved(foot, u))
		turn = between(axis, pin - d * (pin @ d), d)
		last = turn + 2 * math.pi * round((last - turn) / (2 * math.pi))
		twists.append([u, last])
	twists = twists[::-1]
	shoe = rig.add(f"{name}_brace_foot", f"{name}_brace_lower", down, elbow + down * b["swivel"], twists[0][1], "gear.main", twists)
	yoke_.turned("swivel", top, swivel, [(-0.052, 0.026), (0.052, 0.026)], "chrome", sides=16)
	yoke_.block("swivel.cross", top, swivel * 0.030, unit(np.cross(axis, swivel)) * 0.026, axis * 0.034, "leg", 0.008)

	way, length = unit(elbow - top), np.linalg.norm(elbow - top)
	face = unit(np.cross(axis, way))
	face *= np.sign(face @ AHEAD)
	wide = np.cross(way, face)
	wide *= np.sign(wide @ OUT)
	spare = length - 0.42        # its upper end, out of sight: the places along it are told from the elbow
	t = lambda x, w=0.0, d=0.0: top + way * (x + spare) + wide * w + face * d
	# the upper link: a deep frame with two windows, its springs behind them, then two arms down to the elbow
	windows = ((0.021, 0.079), (0.112, 0.191))
	edges = [0.050 - spare, *[v for w in windows for v in w], 0.236]
	half = lambda x: 0.054 + 0.027 * min(1.0, max(0.0, (x + 0.02) / 0.40))
	corner = ((1, -0.034), (1, 0.016), (0.93, 0.026), (-0.93, 0.026), (-1, 0.016), (-1, -0.034))
	for x0, x1 in zip(edges[0::2], edges[1::2]):
		upper.rings("frame", [[t(x, w * half(x), d) for w, d in corner] for x in (x0, x1)], "leg", smooth=False)
	for z in (-1, 1):
		for x0, x1 in windows:       # either side of a window, its corners rounded
			rows = []
			for x in (x0, x0 + 0.004, x0 + 0.016, x1 - 0.016, x1 - 0.004, x1):
				near = min(x - x0, x1 - x) / 0.016
				gap = (0.030 + 0.060 * x) - 0.016 * (1 - math.sqrt(max(0.0, 1 - (1 - min(near, 1.0)) ** 2)))
				rows.append([t(x, z * w, d) for w, d in ((half(x), -0.034), (half(x), 0.016), (half(x) * 0.93, 0.026), (gap, 0.026), (gap, -0.034))])
			upper.rings("frame.side", rows, "leg", smooth=False)
		upper.rings("frame.arm", [[t(x, z * w, d) for w, d in ((h1, -deep), (h1, 0.014), (h1 - 0.006, 0.022), (h1 - k, 0.022), (h1 - k, -deep))] for x, h1, k, deep in ((0.228, 0.0725, 0.026, 0.034), (0.258, 0.0745, 0.0185, 0.040), (0.320, 0.0775, 0.0175, 0.046), (0.365, 0.0800, 0.0195, 0.046), (0.400, 0.0810, 0.0220, 0.044))], "leg", smooth=False)
		upper.turned("frame.eye", elbow + axis * z * 0.070, axis * z, [(-0.011, 0.040), (-0.009, 0.045), (0.009, 0.045), (0.011, 0.042)], "leg", sides=26)
		upper.turned("frame.nut", elbow + axis * z * 0.081, axis * z, [(0, 0.032), (0.003, 0.032), (0.004, 0.024), (0.014, 0.024), (0.016, 0.018), (0.022, 0.017)], "leg", sides=6)
		upper.turned("frame.hole", t(0.300, 0.0768 if z > 0 else -0.0590, -0.020), wide, [(-0.0005, 0.010), (0.0012, 0.010)], "dark", sides=14)
		# the lock's two small releases beside the frame, their leads going up
		upper.block("release.lug", t(0.243, z * (half(0.20) + 0.010), -0.008), wide * 0.016, face * 0.016, way * 0.004, "leg", 0.003)
		upper.turned("release", t(0.172, z * (half(0.20) + 0.018), -0.008), way, [(0, 0.010), (0.002, 0.014), (0.026, 0.0145), (0.027, 0.0135), (0.066, 0.0135), (0.067, 0.017), (0.074, 0.017), (0.075, 0.010), (0.084, 0.010), (0.085, 0.014), (0.094, 0.014), (0.096, 0.007), (0.106, 0.007)], "metal", sides=16)
		upper.turned("release.cap", t(0.170, z * (half(0.20) + 0.018), -0.008), way, [(0, 0.0148), (0.026, 0.0150)], "yellow", sides=16)
		upper.tube("release.lead", [t(-0.05, z * 0.066, -0.05), t(0.03, z * 0.076, -0.04), t(0.11, z * 0.082, -0.02), t(0.171, z * (half(0.20) + 0.018), -0.008)], 0.0095, "dark", sides=10)
	coils = 9
	for i in range(coils):        # the spring seen through the windows
		upper.torus("spring", t(0.012 + 0.0215 * i, 0, -0.018), way, [(0.0065 * math.cos(v), 0.031 + 0.0065 * math.sin(v)) for v in np.arange(8) * math.pi / 4], "metal", sides=24)
	upper.tube("spring.core", [t(0.0, 0, -0.018), t(0.205, 0, -0.018)], 0.020, "dark", sides=16)
	for z in (-1, 1):
		upper.turned("head", top + axis * z * 0.050, axis, [(-0.013, 0.032), (-0.011, 0.035), (0.011, 0.035), (0.013, 0.032)], "leg", sides=20)
		upper.rings("head.arm", [[top + way * x + wide * z * w + face * d for w, d in ((0.063, -0.030), (0.063, 0.022), (0.037, 0.022), (0.037, -0.030))] for x in (0.0, 0.060)], "leg", smooth=False)
	upper.turned("head.pin", top, axis, [(-0.068, 0.016), (0.068, 0.016)], "chrome", sides=14)
	upper.turned("elbow.pin", elbow, axis, [(-0.082, 0.017), (0.082, 0.017)], "chrome", sides=16)

	# the lower link: a broad fork at the elbow, a round tube with a bright band, and a fork again at the leg
	reach, split = np.linalg.norm(foot - elbow), b["swivel"]
	front = unit(np.cross(axis, down))
	front *= np.sign(front @ AHEAD)
	q = lambda x, w=0.0, d=0.0: elbow + down * x + axis * w + front * d
	turn = np.linspace(0, 2 * math.pi, 24, endpoint=False)
	for z in (-1, 1):
		lower.turned("fork.eye", q(0, z * 0.0445), axis, [(-0.0135, 0.040), (-0.0115, 0.043), (0.0115, 0.043), (0.0135, 0.040)], "leg", sides=26)
		lower.rings("fork.cheek", [[q(x, z * w, d) for w, d in ((o, -k), (o, k * 0.8), (o - 0.006, k), (i + 0.004, k), (i, k * 0.8), (i, -k))] for x, o, i, k in ((0.0, 0.0575, 0.032, 0.041), (0.045, 0.0570, 0.032, 0.043), (0.090, 0.0530, 0.026, 0.044))], "leg", smooth=False)
	def oval(x, a, c, n=2.0):       # a section of the link: half width along the pin, half depth, how square
		return [q(x, a * abs(math.cos(v)) ** (2 / n) * np.sign(math.cos(v)), c * abs(math.sin(v)) ** (2 / n) * np.sign(math.sin(v))) for v in turn]
	start = reach - 0.074         # where the foot's arch begins
	lower.rings("tube", [oval(0.070, 0.052, 0.040, 3.4), oval(0.095, 0.054, 0.043, 3.2), oval(0.130, 0.050, 0.044, 2.6), oval(0.165, 0.0455, 0.044, 2.2), oval(0.200, 0.0440, 0.0440), oval(split, 0.0440, 0.0440)], "leg")
	shoe.turned("sleeve", q(split), down, [(-0.060, 0.0425), (0.002, 0.0425)], "chrome", sides=30)
	shoe.rings("tube", [oval(split + 0.0005, 0.0440, 0.0440), oval(start - 0.100, 0.0440, 0.0440), oval(start - 0.060, 0.0460, 0.044, 2.2), oval(start - 0.025, 0.0530, 0.042, 2.8), oval(start, 0.0560, 0.040, 3.2)], "leg")
	lower.band("tube.band", q(split - 0.017), down, [(0, 0.044), (0.0005, 0.0468), (0.034, 0.0468), (0.0345, 0.044)], "aerial", sides=30)
	lower.block("tube.buckle", q(split, -0.0455, 0.010), down * 0.021, front * 0.013, axis * 0.004, "dark", 0.003)
	for z in (-1, 1):
		arch = [(start - 0.004, 0.002), *[(start + 0.028 * (1 - math.cos(v)), 0.028 * math.sin(v)) for v in np.linspace(0.12, math.pi / 2, 7)], (reach, 0.028)]
		shoe.rings("foot.fork", [[q(x, z * w, d) for w, d in ((0.0565, -k), (0.0565, k * 0.8), (0.0505, k), (i + 0.003, k), (i, k * 0.8), (i, -k))] for x, i in arch for k in (0.040 - 0.005 * (x - start) / 0.074,)], "leg", smooth=False)
		shoe.turned("foot.eye", q(reach, z * 0.0422), axis, [(-0.0140, 0.034), (-0.0125, 0.036), (0.0125, 0.036), (0.0140, 0.034)], "leg", sides=24)

	# the over-centre lock ahead of the elbow: a forked link hung from the frame's sill, and a strap up from the
	# lower link's lugs to meet it, folding forward as the brace does
	k = b["strap"]
	hung, held = t(k["above"], 0, 0.020), q(k["below"], 0, k["proud"])
	reach_ = [k["links"][0], k["links"][1]]
	def lock(u):        # its joint in the well's frame, from where the two links hold its ends
		e, f = knee(u), planted(u)
		spin = turning(axis, between(flat(elbow - top), flat(e - top), axis), top)
		swing = turning(axis, between(flat(foot - elbow), flat(f - e), axis), np.zeros(3))
		one_, two_ = spin[0] @ hung + spin[1], swing[0] @ (held - elbow) + e
		gap = np.linalg.norm(two_ - one_)
		if not abs(reach_[0] - reach_[1]) < gap < sum(reach_):
			raise ValueError(f"the brace's lock cannot reach at {u:.3f}: {gap:.3f} m apart")
		return linked(one_, two_, *reach_, spin[0] @ face), spin, swing, e
	joint = lock(1.0)[0]
	def from_upper(u):
		j, (r, o), _, _ = lock(u)
		return r.T @ (j - o)
	def from_lower(u):
		j, _, (r, _), e = lock(u)
		return r.T @ (j - e) + elbow
	hanger = pivoted(rig, f"{name}_lock_upper", f"{name}_brace_upper", axis, hung, joint, from_upper, "gear.main", moments)
	strap = pivoted(rig, f"{name}_lock_lower", f"{name}_brace_lower", axis, held, joint, from_lower, "gear.main", moments)
	upper.block("lock.sill", hung - face * 0.006, axis * 0.024, face * 0.012, way * 0.013, "leg", 0.004)
	d1 = unit(joint - hung)
	f1 = unit(np.cross(axis, d1))
	f1 *= np.sign(f1 @ AHEAD)
	v1, r1 = lambda x, w=0.0, d=0.0: hung + d1 * x + axis * w + f1 * d, reach_[0]
	bar = lambda name_, spots: hanger.rings(name_, [[v1(x, w + dw, d) for dw, d in ((-c, -0.010), (-c, 0.007), (-c + 0.003, 0.010), (c - 0.003, 0.010), (c, 0.007), (c, -0.010))] for x, w, c in spots], "leg", smooth=False)
	bar("lock.head", ((0.0, 0.0, 0.052), (0.013, 0.0, 0.054)))
	for z in (-1, 1):
		bar("lock.side", ((0.010, z * 0.046, 0.0085), (0.030, z * 0.041, 0.0075), (0.056, z * 0.025, 0.0085)))
		bar("lock.tine", ((0.050, z * 0.0265, 0.0085), (0.066, z * 0.0290, 0.0085), (r1, z * 0.0290, 0.0085)))
		hanger.turned("lock.eye", joint + axis * z * 0.029, axis, [(-0.0085, 0.017), (0.0085, 0.017)], "leg", sides=18)
		hanger.turned("lock.nut", joint + axis * z * 0.0375, axis * z, [(0, 0.012), (0.008, 0.012), (0.009, 0.008), (0.014, 0.007)], "metal", sides=6)
		lower.slab("lock.lug", [[held + axis * z * w + down * x + front * d for x, d in ((0.020, -0.066), (-0.012, -0.030), (-0.019, -0.004), (-0.012, 0.013), (0.004, 0.018), (0.018, 0.010), (0.050, -0.026), (0.105, -0.028), (0.105, -0.066))] for w in (0.029, 0.043)], "leg")
		lower.turned("lock.lug.nut", held + axis * z * 0.043, axis * z, [(-0.002, 0.012), (0.008, 0.012), (0.009, 0.008), (0.014, 0.007)], "metal", sides=6)
	bar("lock.waist", ((0.048, 0.0, 0.034), (0.060, 0.0, 0.037)))
	hanger.turned("lock.pin", joint, axis, [(-0.037, 0.0085), (0.037, 0.0085)], "chrome", sides=12)
	d2 = unit(held - joint)
	f2 = unit(np.cross(axis, d2))
	f2 *= np.sign(f2 @ AHEAD)
	size = reach_[1]
	strap.rings("strap", [[joint + d2 * x + axis * w * i + f2 * d for i, d in ((-1, -0.011), (-1, 0.008), (-0.86, 0.012), (0.86, 0.012), (1, 0.008), (1, -0.011))] for x, w in ((-0.012, 0.0150), (0.022, 0.0155), (0.046, 0.0180), (0.068, 0.0245), (0.086, 0.0272), (size + 0.004, 0.0275))], "leg", smooth=False)
	strap.turned("strap.head", joint, axis, [(-0.0150, 0.0135), (0.0150, 0.0135)], "leg", sides=18)
	strap.turned("strap.foot", held, axis, [(-0.0275, 0.0155), (0.0275, 0.0155)], "leg", sides=18)
	strap.turned("strap.pin", held, axis, [(-0.044, 0.0085), (0.044, 0.0085)], "chrome", sides=12)
	strap.turned("strap.dot", joint + d2 * 0.012 + f2 * 0.012, f2, [(-0.002, 0.0065), (0.003, 0.0055)], "red", sides=10)

	# the jack that lifts the leg: from the top of the well down to the yoke's inboard arm, a ball at each end
	root, lug = point(*m["jack"]["root"]), point(*m["jack"]["lug"])
	first, final = unit(lug - root), unit(moved(lug, 0.0) - root)
	swing = unit(np.cross(first, final))
	stand, jack = aimed(rig, f"{name}_jack", None, swing, root, lug, lambda u: moved(lug, u), "gear.main", moments)
	way, length = first, np.linalg.norm(lug - root)
	reach_ = {u: np.linalg.norm(moved(lug, u) - root) for u in moments}
	short = min(reach_.values())
	barrel, r = short - 0.090, 0.041
	t = lambda x: root + way * x
	pin = unit(np.cross(way, OUT))
	stand.turned("jack.ball", root, swing, [(-0.030, 0.012), (-0.020, 0.026), (0.0, 0.032), (0.020, 0.026), (0.030, 0.012)], "chrome", sides=18)
	jack.tube("jack.barrel", [t(0.020), t(0.050), t(0.056), t(barrel - 0.050), t(barrel - 0.046), t(barrel - 0.004), t(barrel)], [0.026, 0.030, r, r, r + 0.007, r + 0.007, r + 0.002], "leg", sides=26)
	jack.turned("jack.gland", t(barrel), way, [(-0.004, 0.034), (0.010, 0.034), (0.012, 0.024)], "metal", sides=22)
	side_ = unit(np.cross(way, swing))
	for x in (0.080, barrel - 0.075):
		jack.block("jack.port", t(x) + side_ * (r + 0.008), way * 0.016, side_ * 0.012, swing * 0.014, "leg", 0.004)
	jack.tube("jack.pipe", [t(barrel - 0.075) + side_ * (r + 0.018), t(barrel - 0.16) + side_ * (r + 0.022), t(0.16) + side_ * (r + 0.022), t(0.080) + side_ * (r + 0.018)], 0.006, "chrome", sides=8)
	pull = reach_[0.0] - length
	rod = rig.add(f"{name}_jack_rod", f"{name}_jack", way, root, 0.0, "gear.main", [[u, reach_[u] - length - pull] for u in moments], motion="slide")
	q = lambda x: root + way * (x + pull)
	rod.tube("jack.rod", [q(length - barrel + 0.035 if length - barrel + 0.035 > 0.10 - pull else 0.10 - pull), q(length - 0.052)], 0.0225, "chrome", sides=22)
	rod.turned("jack.collar", q(length - 0.092), way, [(0, 0.026), (0.003, 0.033), (0.026, 0.033), (0.030, 0.028), (0.044, 0.026)], "metal", sides=20)
	eye = unit(b["pin"])
	eye = unit(eye - way * (eye @ way))
	rod.rings("jack.shank", [[q(x) + eye * w * i + unit(np.cross(eye, way)) * d * j for i, j in ((1, 0.6), (0.6, 1), (-0.6, 1), (-1, 0.6), (-1, -0.6), (-0.6, -1), (0.6, -1), (1, -0.6))] for x, w, d in ((length - 0.055, 0.021, 0.024), (length - 0.036, 0.017, 0.029), (length - 0.010, 0.016, 0.034))], "leg", smooth=False)
	rod.eye("jack.eye", q(length), eye, 0.041, 0.022, 0.034, "leg", sides=26)
	rod.turned("jack.bearing", q(length), eye, [(-0.019, 0.0225), (0.019, 0.0225)], "chrome", sides=20)


if __name__ == "__main__":
	for r in (nose(), main("right")):
		for k, v in r.joints.items():
			print(k, v[0], np.round(v[1], 3), v[2], v[3][0], v[3][-1], np.round(v[4], 3), v[5])
