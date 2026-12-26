# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The landing gear. Each leg is drawn as it hangs in flight, from the photos
# facts.json names, and the build stows it: its nodes rest gear up, and the
# keys bring them back down.
import math

import numpy as np

from shapes import Maker, after, between, turning
import airframe as shape
import mesh

UP, OUT = np.array([0, 1.0, 0]), np.array([0, 0, 1.0])
AHEAD = np.array([-1.0, 0, 0])
STILL = (np.eye(3), np.zeros(3))


def point(s, h, z=0.0):
	return np.array([s, h, z], float)


class Rig:
	# One leg's nodes: where each hangs, how it stows, and its joint
	def __init__(self, side):
		self.side, self.stow, self.joints, self.parts = side, {None: STILL}, {}, {}

	def add(self, name, parent, axis, origin, stowed=0.0, drive=None, keys=None, motion="rotate"):
		# axis, origin: as the leg hangs. stowed: how far it turns from hanging to
		# rest. keys: (drive, how far from hanging), or None for 0 stowed to 1 hanging
		base = self.stow[parent]
		own = turning(axis, stowed, origin) if motion == "rotate" else STILL
		self.stow[name] = after(base, own)
		place, way = base[0] @ np.asarray(origin, float) + base[1], base[0] @ (np.asarray(axis, float) / np.linalg.norm(axis))
		place = place * [1, 1, self.side]
		if motion == "rotate":     # the frame mirrors the engine's, so a turn there runs the other way; a port one's axis is mirrored as a turn is
			way = way * ([1, 1, 1] if self.side > 0 else [-1, -1, 1])
			keys = [[0, 0], [1, stowed]] if keys is None else [[u, stowed - v] for u, v in keys]
		else:
			way = way * [1, 1, self.side]
		self.joints[name] = (motion, way, drive, keys and [[round(float(u), 5), round(float(v), 6) + 0.0] for u, v in keys], place, parent)
		self.parts[name] = mesh.Part()
		return Maker(self.parts[name], self.side, self.stow[name])


def tyre(make, centre, radius, width, rim):
	# A tyre with its tread's grooves, turned about its axle
	w, r = width / 2, radius
	half = [(w * 0.80, rim), (w * 0.97, rim + 0.18 * (r - rim)), (w, rim + 0.45 * (r - rim)), (w * 0.95, rim + 0.74 * (r - rim)), (w * 0.80, r - 0.055 * r), (w * 0.62, r - 0.016 * r)]
	groove = [(w * 0.52, r - 0.006 * r), (w * 0.50, r - 0.022 * r), (w * 0.44, r - 0.022 * r), (w * 0.42, r - 0.004 * r), (w * 0.12, r), (w * 0.10, r - 0.02 * r), (w * 0.03, r - 0.02 * r), (w * 0.01, r)]
	right = half + groove
	profile = [(-u, v) for u, v in right] + right[::-1]
	make.turned("tyre", centre, OUT, profile, "rubber", sides=48, ends=(False, False))


def linked(near, far, one, two, toward):
	# The elbow of two links between two places, bent toward a direction
	d = far - near
	reach = np.linalg.norm(d)
	along = (one**2 - two**2 + reach**2) / (2 * reach)
	side = toward - d * (toward @ d) / reach**2
	return near + d / reach * along + side / np.linalg.norm(side) * math.sqrt(max(one**2 - along**2, 0))


# --- the nose leg -------------------------------------------------------------
# Its pivot and how it lies stowed are the ones that take the tyre in clear of the
# bay's measured fore edge (s 5.54) and hold the brace's knuckle and the links' knee
# inside the shut doors; the hanging leg is the photos'
NOSE = {
	"pivot": point(8.17, -0.22), "axle": point(8.04, -2.50), "stowed": point(5.90, 0.02), "top": point(8.112, -0.25), "foot": point(7.985, -2.44),
	"knuckle": point(8.365, -1.40), "brace": point(10.02, -0.16), "travel": 0.48, "static": 0.43, "radius": 0.31, "width": 0.18, "spread": 0.238,
	"link": (point(8.15, -1.79), point(8.12, -2.46), 0.42, 0.42), "bar": point(7.80, -1.73), "tip": point(6.965, -1.54), "loaded": 0.41, "shuttle": 0.15,
	"held": ((-0.66, 0.405), (-1.42, 0.09)),      # the holdback's ends on the catapult: ahead of the axle, over the deck
}


def seated():
	# The launch bar's tip in the shuttle, as high over the deck as the ship holds it, the
	# leg drawn in as far as the film of a hook-up shows it (layout.gear)
	n = NOSE
	deck = n["axle"][1] + n["loaded"] - n["radius"]
	drop = deck + n["shuttle"] - n["bar"][1]
	return n["bar"] + point(-math.sqrt(np.linalg.norm(n["tip"] - n["bar"]) ** 2 - drop**2), drop)


def held():
	# The holdback's two ends, at the knee's hook and in the deck's fitting, the leg loaded as the film has it
	n = NOSE
	axle = n["axle"] - (n["foot"] - n["top"]) / np.linalg.norm(n["foot"] - n["top"]) * n["loaded"]
	return [point(axle[0] - x, axle[1] - n["radius"] + y) for x, y in n["held"]]


def nose():
	n, rig = NOSE, Rig(1)
	turn = between(n["axle"] - n["pivot"], n["stowed"] - n["pivot"], OUT)
	leg = rig.add("gear_nose_strut", None, OUT, n["pivot"], turn, "gear.nose")
	along = (n["foot"] - n["top"]) / np.linalg.norm(n["foot"] - n["top"])
	at = lambda h, z=0.0, ahead=0.0: n["top"] + along * ((h - n["top"][1]) / along[1]) + point(-ahead, 0, z)

	leg.tube("cross", [n["pivot"] - OUT * 0.33, n["pivot"] + OUT * 0.33], 0.05, "strut")
	leg.tube("cylinder", [at(-0.14), at(-1.36)], 0.085, "strut", sides=22)
	for h in (-0.58, -0.80, -1.02):
		leg.turned("band", at(h), along, [(0, 0.085), (0.004, 0.091), (0.022, 0.091), (0.026, 0.085)], "strut", ends=(False, False))
	for z in (-1, 1):          # the two struts beside it, spread to the hinge
		head, low = point(8.15, -0.17, 0.285 * z), point(8.12, -1.17, 0.092 * z)
		leg.tube("side", [head, low], 0.047, "strut", sides=16)
		leg.turned("side.head", head, OUT, [(-0.035, 0.054), (0.035, 0.054)], "strut", sides=16)
		way = (low - head) / np.linalg.norm(low - head)
		for t in (0.32, 0.52, 0.72):
			leg.turned("strap", head + way * t, way, [(0, 0.047), (0.002, 0.052), (0.016, 0.052), (0.018, 0.047)], "chrome", sides=16, ends=(False, False))
		leg.block("side.fork", low - UP * 0.02, AHEAD * 0.045, UP * 0.05, OUT * 0.03, "strut", 0.012)
		leg.turned("side.pin", low - UP * 0.03, OUT, [(-0.05, 0.02), (0.05, 0.02)], "strut", sides=10)
		for k in (0, 1):     # pipes clipped along each
			ahead = 0.052 + 0.02 * k
			leg.tube("pipe", [head + point(-ahead, -0.05, -0.01 * k), head + way * 0.55 + point(-ahead, 0, 0.012 * k), low + point(-ahead - 0.01, 0.12, 0), at(-1.22, 0.10 * z, 0.09 + 0.02 * k)], 0.006, "chrome" if k else "black", sides=6)

	glass = rig.add("lamp_gear_nose", "gear_nose_strut", OUT, at(-0.90, 0.0, 0.165), motion=None)      # the lamps' lenses apart, which the engine lights

	def lamp(centre, size, way=AHEAD):
		leg.turned("lamp", centre, way, [(-0.075, size * 0.45), (-0.05, size * 0.8), (0.0, size * 0.95), (0.004, size * 1.06), (0.016, size * 1.06), (0.018, size * 0.94), (0.010, size * 0.92)], "strut", sides=28, ends=(True, False))
		glass.turned("lamp.lens", centre, way, [(0.004, size * 0.92), (0.011, size * 0.92)], "lamp", sides=28, ends=(False, True))

	lamp(at(-0.90, 0.0, 0.165), 0.075)
	leg.block("lamp.arm", at(-0.90, 0, 0.10), AHEAD * 0.05, UP * 0.03, OUT * 0.03, "strut")
	for z in (-0.098, 0.098):
		lamp(at(-0.53, z, 0.145), 0.080)
	leg.block("lamps.arm", at(-0.53, 0, 0.09), AHEAD * 0.03, UP * 0.02, OUT * 0.10, "strut")
	leg.eye("shackle", at(-1.075, 0, 0.115), AHEAD, 0.062, 0.036, 0.030, "strut")
	leg.block("shackle.lug", at(-1.01, 0, 0.10), AHEAD * 0.035, UP * 0.022, OUT * 0.055, "strut")
	leg.turned("shackle.pin", at(-1.01, 0, 0.115), OUT, [(-0.075, 0.013), (0.075, 0.013)], "chrome", sides=10)
	# the three lamps the deck reads the approach angle by
	box = at(-1.17, -0.155, 0.075)
	leg.block("angle", box, OUT * 0.030, UP * 0.095, AHEAD * 0.022, "strut", 0.02)
	leg.plate("angle.bracket", [at(-1.07, -0.13, 0.05), at(-1.27, -0.13, 0.05), at(-1.27, -0.06, 0.0), at(-1.07, -0.06, 0.0)], AHEAD * 0.01, "strut")
	for k, wear in enumerate(("green", "amber", "red")):
		c = box + UP * (0.058 * (1 - k)) + AHEAD * 0.022
		leg.torus("angle.rim", c, AHEAD, [(0, 0.020), (0, 0.027), (0.010, 0.027), (0.010, 0.020)], "strut", sides=16)
		rig.add(f"lamp_approach_{wear}", "gear_nose_strut", OUT, c, motion=None).turned("angle.lens", c, AHEAD, [(0.0, 0.020), (0.006, 0.020)], wear, sides=16, ends=(False, True))
	# valves and their pipes, starboard and ahead
	leg.block("valve", at(-1.25, 0.075, 0.115), AHEAD * 0.045, UP * 0.055, OUT * 0.045, "strut", 0.01)
	leg.block("valve.top", at(-1.165, 0.085, 0.115), AHEAD * 0.028, UP * 0.032, OUT * 0.028, "strut", 0.008)
	leg.block("valve.low", at(-1.335, 0.095, 0.105), AHEAD * 0.05, UP * 0.028, OUT * 0.05, "strut", 0.01)
	leg.turned("valve.end", at(-1.25, 0.12, 0.115), OUT, [(0, 0.018), (0.035, 0.018), (0.036, 0.012), (0.055, 0.012)], "chrome", sides=10)
	leg.block("pump", at(-1.315, -0.10, 0.09), AHEAD * 0.04, UP * 0.035, OUT * 0.04, "black", 0.012)
	for bend in ([at(-1.17, 0.06, 0.13), at(-1.20, -0.02, 0.17), at(-1.32, -0.12, 0.15), at(-1.39, -0.20, 0.13)], [at(-1.30, 0.10, 0.15), at(-1.37, 0.05, 0.20), at(-1.36, -0.08, 0.20), at(-1.40, -0.28, 0.15)], [at(-1.10, -0.06, 0.09), at(-1.24, -0.09, 0.14), at(-1.36, -0.06, 0.17)]):
		leg.tube("hose", bend, 0.008, "black", sides=6)
	# the web to the drag brace, and its lugs
	leg.plate("web", [point(8.09, -1.10), point(8.17, -1.09), point(8.35, -1.32), point(8.40, -1.42), point(8.34, -1.47), point(8.17, -1.50), point(8.07, -1.50)], OUT * 0.075, "strut")
	for z in (-0.052, 0.052):
		leg.eye("knuckle", n["knuckle"] + OUT * z, OUT, 0.062, 0.026, 0.028, "strut")
	leg.eye("tow", n["knuckle"] + point(0.030, -0.075), OUT, 0.040, 0.022, 0.035, "strut")
	leg.turned("knuckle.pin", n["knuckle"], OUT, [(-0.085, 0.026), (0.085, 0.026)], "chrome", sides=12)
	# the collar the steering turns in, and its jack
	leg.turned("collar", at(-1.33), along, [(0, 0.085), (0.004, 0.128), (0.030, 0.128), (0.032, 0.145), (0.052, 0.145), (0.054, 0.132), (0.125, 0.132), (0.127, 0.150), (0.150, 0.150), (0.152, 0.134), (0.198, 0.134)], "strut", sides=32)
	leg.bolts("collar.bolt", at(-1.385), along, 0.138, 12, 0.007, 0.012, "strut")
	jack = (at(-1.425, 0.13, 0.13), at(-1.415, -0.32, 0.20))
	leg.tube("jack", jack, 0.030, "strut", sides=16)
	for a, b in (jack, jack[::-1]):
		way = (a - b) / np.linalg.norm(a - b)
		leg.turned("jack.end", a, way, [(-0.05, 0.034), (0.006, 0.034), (0.010, 0.028)], "strut", sides=16)
	leg.block("jack.house", at(-1.425, -0.03, 0.155), AHEAD * 0.045, UP * 0.048, OUT * 0.085, "strut", 0.012)

	# what turns with the wheels: the casting, the launch bar's bearings and the links' lugs
	steer = rig.add("gear_nose_steering", "gear_nose_strut", along * [1, 1, 1], at(-1.5), 0.0, "steering", [[-math.pi, -math.pi], [math.pi, math.pi]])
	steer.turned("casting", at(-1.525), along, [(0, 0.134), (0.025, 0.134), (0.045, 0.112), (0.215, 0.112), (0.225, 0.098), (0.272, 0.098), (0.276, 0.114), (0.300, 0.114), (0.302, 0.075)], "strut", sides=32)
	for z in (-0.118, 0.118):
		steer.plate("cheek", [point(8.23, -1.74, z), point(8.20, -1.61, z), point(8.13, -1.555, z), point(7.94, -1.555, z), point(7.86, -1.63, z), point(7.765, -1.70, z), point(7.765, -1.765, z), point(7.90, -1.785, z), point(8.16, -1.82, z)], OUT * 0.028, "strut")
		steer.tube("cheek.rod", [point(8.20, -1.59, z * 1.27), point(7.85, -1.70, z * 1.27)], 0.011, "strut", sides=8)
		for q in (point(8.20, -1.59, z * 1.27), point(7.85, -1.70, z * 1.27)):
			steer.turned("cheek.eye", q, OUT, [(-0.014, 0.020), (0.014, 0.020)], "strut", sides=12)
		steer.plate("cheek.lug", [point(7.80, -1.64, z * 1.15), point(7.835, -1.64, z * 1.15), point(7.835, -1.80, z * 1.15), point(7.815, -1.845, z * 1.15), point(7.79, -1.80, z * 1.15)], OUT * 0.014, "strut")
	steer.turned("trunnion", n["bar"], OUT, [(-0.165, 0.022), (-0.150, 0.034), (0.150, 0.034), (0.165, 0.022)], "strut", sides=16)
	steer.turned("damper", point(8.225, -1.605, 0.06), OUT, [(0, 0.05), (0.002, 0.076), (0.05, 0.076), (0.052, 0.06), (0.058, 0.06)], "strut", sides=28)
	steer.plate("scale", [point(8.12, -1.71, 0.152), point(8.20, -1.70, 0.152), point(8.235, -1.76, 0.152), point(8.18, -1.80, 0.152), point(8.135, -1.79, 0.152)], OUT * 0.004, "white")
	steer.tube("lock", [point(8.16, -1.655, -0.07), point(8.33, -1.665, -0.07)], 0.022, "black", sides=12)
	steer.block("sight", point(7.83, -1.60, 0.055), AHEAD * 0.028, UP * 0.032, OUT * 0.05, "strut", 0.008)

	# the launch bar: held up ahead on the ground and in flight, folded back along the leg as it stows
	reach = n["tip"] - n["bar"]
	fold = rig.add("launch_bar_fold", "gear_nose_steering", OUT, n["bar"], between(reach, along, OUT), "gear.nose")
	del fold
	bar = rig.add("launch_bar", "launch_bar_fold", OUT, n["bar"], 0.0, "bar", [[0, 0], [1, between(reach, seated() - n["bar"], OUT)]])
	way = reach / np.linalg.norm(reach)
	over = np.cross(OUT, way)
	over *= np.sign(over[1])
	for z in (-1, 1):
		bar.turned("bar.eye", n["bar"] + OUT * 0.075 * z, OUT, [(-0.018, 0.045), (0.018, 0.045)], "strut", sides=16)
		bar.tube("bar.arm", [n["bar"] + OUT * 0.075 * z, n["bar"] + way * 0.15 + OUT * 0.03 * z], (0.026, 0.02), "strut", sides=10)
	stations = [0.11, 0.30, 0.44, 0.60, 0.78, 0.815]
	def beam(t):      # an I in section, tapering to the head
		h, w = 0.030 - 0.010 * t / 0.8, 0.034 - 0.006 * t / 0.8
		return [n["bar"] + way * t + over * a + OUT * b for a, b in ((h, w), (h * 0.62, w), (h * 0.45, w * 0.4), (-h * 0.45, w * 0.4), (-h * 0.62, w), (-h, w), (-h, -w), (-h * 0.62, -w), (-h * 0.45, -w * 0.4), (h * 0.45, -w * 0.4), (h * 0.62, -w), (h, -w))]
	bar.rings("bar", [beam(t) for t in stations], lambda i, j: "black" if i == 3 else "strut", smooth=False)
	bar.block("bar.head", n["bar"] + way * 0.835, way * 0.032, over * 0.022, OUT * 0.034, "strut", 0.008)
	bar.turned("bar.lugs", n["bar"] + way * 0.845, OUT, [(-0.082, 0.014), (-0.075, 0.021), (0.075, 0.021), (0.082, 0.014)], "chrome", sides=16)

	# the piston, its axle and the wheels
	oleo = rig.add("gear_nose_oleo", "gear_nose_steering", -along, at(-1.8), 0.0, "oleo.nose", [[0, 0], [n["travel"], n["travel"]]], motion="slide")
	oleo.tube("piston", [at(-1.60), at(-2.40)], 0.064, "chrome", sides=24)
	oleo.tube("boss", [at(-2.36), at(-2.38), at(-2.55), at(-2.57)], [0.064, 0.082, 0.082, 0.05], "strut", sides=20)
	oleo.tube("axle", [n["axle"] - OUT * 0.20, n["axle"] + OUT * 0.20], 0.048, "strut", sides=16)
	oleo.block("lug", n["link"][1] + point(-0.03, 0.0), AHEAD * 0.05, UP * 0.035, OUT * 0.05, "strut", 0.012)
	wheel = rig.add("gear_nose_wheel", "gear_nose_oleo", -OUT, n["axle"], 0.0, "wheel.nose", [[-math.pi, -math.pi], [math.pi, math.pi]])
	for z in (-1, 1):
		c = n["axle"] + OUT * n["spread"] * z
		tyre(wheel, c, n["radius"], n["width"], 0.182)
		face = OUT * z
		wheel.turned("hub", c, face, [(-0.075, 0.05), (-0.072, 0.182), (0.070, 0.182), (0.076, 0.176), (0.072, 0.166), (0.052, 0.160), (0.040, 0.150), (0.034, 0.095), (0.036, 0.088)], "hub", sides=36, ends=(True, False))
		wheel.bolts("hub.bolt", c + face * 0.036, face, 0.125, 10, 0.008, 0.016, "hub")
		wheel.turned("hub.cap", c, face, [(0.030, 0.088), (0.046, 0.086), (0.050, 0.080), (0.050, 0.052), (0.066, 0.048), (0.070, 0.034), (0.092, 0.030), (0.094, 0.016)], "chrome", sides=28, ends=(False, True))
		wheel.bolts("hub.nut", c + face * 0.049, face, 0.067, 6, 0.005, 0.005, "strut")

	links(rig, "gear_nose", "gear_nose_steering", "gear_nose_oleo", n["link"], n["travel"], -along, "oleo.nose", (0.03, 0.022), holdback=True)
	brace(rig, n, turn)
	holdback(rig)
	return rig


def holdback(rig):
	# The bar from the leg's knee aft to the deck, there on the catapult alone: its
	# cylinder and fork at the knee's hook, its foot in the deck's fitting
	near, far = held()
	bar = rig.add("holdback", "gear_nose_steering", OUT, near, 0.0, "holdback", [[0, 0], [1, 1]], motion="show")
	way, long = (far - near) / np.linalg.norm(far - near), float(np.linalg.norm(far - near))
	over = np.cross(OUT, way)
	over *= np.sign(over[1])
	for z in (-1, 1):
		bar.plate("fork", [near + way * a + over * b + OUT * 0.040 * z for a, b in ((0.03, 0.026), (-0.05, 0.022), (-0.07, 0.0), (-0.05, -0.022), (0.03, -0.026))], OUT * 0.014, "strut")
	bar.turned("fork.pin", near - way * 0.045, OUT, [(-0.056, 0.008), (-0.054, 0.013), (0.054, 0.013), (0.056, 0.008)], "chrome", sides=12)
	bar.turned("cylinder", near, way, [(0.02, 0.030), (0.022, 0.050), (0.040, 0.050), (0.044, 0.042), (0.170, 0.042), (0.174, 0.049), (0.196, 0.049), (0.200, 0.034), (0.225, 0.030), (0.230, 0.019)], "chrome", sides=24)
	bar.tube("rod", [near + way * 0.21, near + way * (long - 0.10)], 0.019, "chrome", sides=16)
	bar.turned("collar", near + way * (long - 0.16), way, [(0, 0.019), (0.004, 0.027), (0.050, 0.027), (0.054, 0.019)], "chrome", sides=16)
	bar.block("foot", far - way * 0.055, way * 0.055, over * 0.026, OUT * 0.026, "strut", 0.008)
	bar.turned("foot.pin", far - way * 0.012, OUT, [(-0.062, 0.014), (-0.060, 0.022), (-0.030, 0.022), (-0.028, 0.015), (0.028, 0.015), (0.030, 0.022), (0.060, 0.022), (0.062, 0.014)], "strut", sides=16)


def links(rig, name, above, below, link, travel, up, drive, size, holdback=False, hoses=False, z=0.0):
	# The two links behind an oleo that keep its wheel straight, folding as it goes in
	high, low, one, two = link
	elbow = linked(high, low, one, two, point(1, 0))
	keys = {"upper": [], "lower": []}
	for u in np.linspace(0, travel, 9):
		foot = low + up * u
		knee = linked(high, foot, one, two, point(1, 0))
		keys["upper"].append([u, between(elbow - high, knee - high, OUT)])
		keys["lower"].append([u, between(elbow - low, knee - foot, OUT)])
	upper = rig.add(f"{name}_link_upper", above, OUT, high, 0.0, drive, keys["upper"])
	lower = rig.add(f"{name}_link_lower", below, OUT, low, 0.0, drive, keys["lower"])
	w, t = size
	for make, a, b in ((upper, high, elbow), (lower, low, elbow)):
		way = (b - a) / np.linalg.norm(b - a)
		side = np.cross(OUT, way)
		inner = make is upper
		for k in (-1, 1):
			shift = OUT * k * (0.045 if inner else 0.028)
			make.plate("link", [a - side * w + shift, a - way * w * 0.8 + shift, a + side * w + shift, b + side * w * 0.62 + shift, b + way * w * 0.6 + shift, b - side * w * 0.62 + shift], OUT * t * 0.8, "strut")
		make.turned("link.pin", a, OUT, [(-0.07, 0.018), (0.07, 0.018)], "chrome", sides=12)
		make.block("link.web", (a + b) / 2, way * np.linalg.norm(b - a) * 0.22, side * w * 0.45, OUT * (0.045 if inner else 0.028), "strut", 0.004)
	upper.turned("knee.pin", elbow, OUT, [(-0.075, 0.02), (0.075, 0.02)], "chrome", sides=12)
	if hoses:            # the brake's, down the backs of both links in a loop round the knee
		for make, a, b in ((upper, high, elbow), (lower, low, elbow)):
			way = (b - a) / np.linalg.norm(b - a)
			over = np.cross(OUT, way)
			over = over * np.sign(over @ point(1, 0))
			for k, out in enumerate((-0.062, -0.030, 0.050)):
				off = 0.055 + 0.012 * k
				run = [a - way * 0.02 + over * 0.03, a + way * 0.10 + over * (off + 0.01), a + (b - a) * 0.6 + over * off, b - way * 0.06 + over * (off + 0.025), b + way * 0.03 + over * (off - 0.005), b + way * 0.045 + over * 0.015]
				make.tube("link.hose", mesh.even(np.array([p + OUT * out for p in run]), 13), 0.0105 if k else 0.0135, "black", sides=8)
			make.block("hose.clip", a + (b - a) * 0.6 + over * 0.052, way * 0.012, over * 0.022, OUT * 0.062, "strut", 0.004)
	if holdback:         # the fitting at the knee that holds the jet back on the catapult, and its damper
		way = (elbow - high) / np.linalg.norm(elbow - high)
		over = np.cross(OUT, way)
		over = over * np.sign(over @ point(1, 1))
		upper.block("holdback", elbow + way * 0.075, way * 0.055, over * 0.028, OUT * 0.055, "strut", 0.008)
		upper.block("holdback.hook", elbow + way * 0.155 - over * 0.01, way * 0.05, over * 0.016, OUT * 0.03, "strut", 0.008)
		mid = elbow - way * 0.13 + over * 0.085
		upper.turned("holdback.damper", mid, way, [(-0.085, 0.024), (-0.08, 0.034), (-0.05, 0.034), (-0.048, 0.028), (-0.02, 0.028), (-0.018, 0.034), (0.0, 0.034), (0.002, 0.028), (0.03, 0.028), (0.032, 0.034), (0.075, 0.034), (0.08, 0.02), (0.11, 0.016)], "black", sides=16)
		for t_ in (-0.085, 0.10):
			upper.block("holdback.lug", mid + way * t_ - over * 0.045, way * 0.014, over * 0.05, OUT * 0.012, "strut", 0.004)
	return elbow


def brace(rig, n, turn):
	# The drag brace: a jack from the belly to the leg's web, drawn out as the leg goes
	# forward, its cover closing the slot it lies in
	root, end = n["brace"], n["knuckle"]
	line, length = end - root, np.linalg.norm(end - root)
	swing, stretch, stowed = [], [], None
	for u in np.linspace(0, 1, 17):
		r, o = turning(OUT, turn * (1 - u), n["pivot"])
		now = r @ end + o - root
		swing.append([u, between(line, now, OUT)])
		stretch.append([u, np.linalg.norm(now) - length])
	stowed = swing[0][1]
	jack = rig.add("gear_nose_brace", None, OUT, root, stowed, "gear.nose", swing)
	way = line / length
	over = np.cross(OUT, way)
	over *= np.sign(over[1])
	jack.tube("jack", [root - way * 0.03, root + way * 0.06, root + way * 0.07, root + way * 1.46, root + way * 1.47, root + way * 1.52], [0.05, 0.05, 0.056, 0.056, 0.062, 0.062], "strut", sides=22)
	for t in (0.45, 0.85, 1.25):
		jack.turned("jack.band", root + way * t, way, [(0, 0.056), (0.004, 0.062), (0.024, 0.062), (0.028, 0.056)], "strut", ends=(False, False))
	jack.turned("jack.pin", root, OUT, [(-0.10, 0.03), (0.10, 0.03)], "strut", sides=12)
	lying = turning(OUT, stowed, root)
	for t in np.linspace(0.3, 1.42, 5):      # stays down to the cover, which wells.py cuts from the skin: as long as the gap under the stowed jack
		place = lying[0] @ (root + way * t) + lying[1]
		gap = float(place[1] - shape.section(round(float(place[0]), 2), False)[:, 1].min()) - 0.012
		for z in (-0.05, 0.05):
			jack.block("cover.stay", root + way * t + OUT * z - over * (gap + 0.02) / 2, way * 0.018, over * (gap - 0.02) / 2, OUT * 0.010, "strut", 0.004)
	rod = rig.add("gear_nose_brace_rod", "gear_nose_brace", way, root, 0.0, "gear.nose", [[u, v - stretch[0][1]] for u, v in stretch], motion="slide")
	pull = stretch[0][1]        # at rest it stands drawn out
	rod.tube("rod", [root + way * (0.28 + pull), root + way * (length - 0.10 + pull)], 0.038, "chrome", sides=18)
	rod.turned("rod.spring", root + way * (length - 0.21 + pull), way, [(0, 0.038), (0.002, 0.052), (0.05, 0.052), (0.052, 0.045), (0.07, 0.045)], "strut", sides=18)
	rod.block("rod.fork", root + way * (length - 0.075 + pull), way * 0.045, over * 0.035, OUT * 0.034, "strut", 0.01)
	rod.turned("rod.eye", root + way * (length + pull), OUT, [(-0.036, 0.048), (0.036, 0.048)], "strut", sides=18)


# --- the main legs ------------------------------------------------------------
MAIN = {
	"station": 14.27, "leg": 1.935, "axle": point(14.185, -2.48, 2.33), "stowed": point(12.03, 0.10, 1.60), "lean": 9.0, "travel": 0.50, "static": 0.43, "radius": 0.495, "width": 0.34,
	"link": (point(14.39, -1.74, 1.935), point(14.39, -2.40, 1.935), 0.44, 0.44),
}


def stowing():
	# The one turn that takes a main leg from hanging to stowed: its hinge's place
	# and direction, and how far it turns. The wheel ends nearly flat, its outer
	# face up and its inboard edge the higher by `lean`, over the intake's duct:
	# the place and lean that keep every part inside the shut doors (scratch search
	# in references/research/doors-2026-12-22/stow.py), guessed otherwise
	m = MAIN
	down, x, z = np.array([0, -1.0, 0]), m["station"], m["leg"]
	lean = math.radians(m["lean"])
	r, height = np.eye(3), -0.2
	for _ in range(60):     # the hinge on the leg's own line, the axle's offset from that line carried round with it
		hinge = point(x, height, z)
		off = m["axle"] - point(x, m["axle"][1], z)
		way = m["stowed"] - hinge - r @ off
		height += 0.5 * (np.linalg.norm(way) - (hinge[1] - m["axle"][1]))
		way /= np.linalg.norm(way)
		normal = np.array([0, math.cos(lean), math.sin(lean)])
		normal -= way * (normal @ way)
		normal /= np.linalg.norm(normal)
		first, last = np.stack([down, OUT, np.cross(down, OUT)], 1), np.stack([way, normal, np.cross(way, normal)], 1)
		r = last @ first.T
	angle = math.acos((np.trace(r) - 1) / 2)
	axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) / (2 * math.sin(angle))
	return hinge, axis, angle, hinge[1] - m["axle"][1]


def main(side):
	m, rig = MAIN, Rig(1 if side == "right" else -1)
	hinge, axis, angle, _ = stowing()
	name = f"gear_{side}"
	z, x = m["leg"], m["station"]
	leg = rig.add(f"{name}_strut", None, axis, hinge, angle, "gear.main")
	at = lambda h, aft=0.0, out=0.0: point(x + aft, h, z + out)
	leg.tube("hinge", [hinge - axis * 0.24, hinge + axis * 0.24], 0.07, "strut", sides=18)
	leg.tube("cylinder", [at(hinge[1] + 0.10), at(hinge[1] + 0.09), at(-1.66), at(-1.67), at(-1.76), at(-1.775)], [0.08, 0.115, 0.115, 0.13, 0.13, 0.10], "strut", sides=28)
	for h in (-0.62, -0.92, -1.24, -1.52):
		leg.turned("band", at(h), -UP, [(0, 0.115), (0.003, 0.121), (0.014, 0.121), (0.017, 0.115)], "chrome", sides=28, ends=(False, False))
	for h, size in ((-1.36, 0.030), (-1.63, 0.026)):   # lugs on its front
		leg.block("lug", at(h, -0.13), AHEAD * 0.03, UP * size, OUT * 0.035, "strut", 0.008)
		leg.eye("lug.eye", at(h, -0.165), OUT, size + 0.006, 0.013, 0.03, "strut", 14)
	# the arm behind that the lock in the nacelle takes hold of
	for k in (-1, 1):
		a, b = at(-1.31 + 0.04 * k, 0.09, -0.05), at(-1.315 + 0.028 * k, 0.285, -0.155)
		leg.tube("arm", [a, b], 0.018, "strut", sides=10)
	leg.turned("arm.roller", at(-1.315, 0.295, -0.16), UP, [(-0.06, 0.028), (0.06, 0.028)], "chrome", sides=14)
	leg.block("arm.foot", at(-1.31, 0.10, -0.05), AHEAD * 0.03, UP * 0.075, OUT * 0.05, "strut", 0.01)
	for k, (off, out, end) in enumerate(((0.10, -0.075, -0.062), (0.122, -0.05, -0.030), (0.128, -0.02, 0.050))):    # pipes down its back, to the union the links' hoses start from
		leg.tube("pipe", [at(-0.35, off, out), at(-0.9, off + 0.004, out), at(-1.45, off + 0.004, out - 0.01), at(-1.59, off + 0.018, (out + end) / 2), at(-1.67, 0.150, end), at(-1.715, 0.140, end)], 0.009 if k else 0.013, "black", sides=8)
	leg.block("hose.union", at(-1.715, 0.135, -0.006), AHEAD * 0.026, UP * 0.020, OUT * 0.078, "strut", 0.006)
	for h in (-0.7, -1.05, -1.45):
		leg.block("clip", at(h, 0.118, -0.05), AHEAD * 0.018, UP * 0.012, OUT * 0.05, "strut", 0.004)
	leg.tube("rod", [at(-0.70, 0.22, 0.10), at(-1.62, 0.15, 0.09)], 0.018, "chrome", sides=10)     # the thin jack behind it
	leg.tube("rod.body", [at(-0.55, 0.23, 0.10), at(-1.12, 0.19, 0.095)], 0.030, "strut", sides=12)
	leg.block("rod.lug", at(-1.64, 0.13, 0.07), AHEAD * 0.05, UP * 0.022, OUT * 0.03, "strut", 0.008)
	leg.block("link.lug", m["link"][0] + point(-0.05, 0.0, 0), AHEAD * 0.07, UP * 0.04, OUT * 0.045, "strut", 0.012)

	oleo = rig.add(f"{name}_oleo", f"{name}_strut", UP, at(-1.8), 0.0, f"oleo.{side}", [[0, 0], [m["travel"], m["travel"]]], motion="slide")
	h = m["axle"][1]
	oleo.tube("piston", [at(-1.55), at(-2.33)], 0.082, "chrome", sides=28)
	oleo.tube("boss", [at(-2.29), at(-2.31), at(h - 0.06), at(h - 0.11), at(h - 0.12)], [0.082, 0.098, 0.105, 0.075, 0.05], "strut", sides=24)
	oleo.block("axle.house", [(x + m["axle"][0]) / 2, h, z + 0.02], [(x - m["axle"][0]) / 2 + 0.10, 0, 0], [0, 0.085, 0], [0, 0, 0.075], "strut", 0.03)
	oleo.turned("axle", point(m["axle"][0], h, z), OUT, [(-0.165, 0.05), (-0.16, 0.085), (0.07, 0.085), (0.075, 0.062), (0.46, 0.055), (0.47, 0.04)], "strut", sides=24)
	oleo.turned("brake", m["axle"], OUT, [(-0.27, 0.10), (-0.265, 0.185), (-0.225, 0.19), (-0.22, 0.225), (-0.12, 0.225), (-0.115, 0.15)], "black", sides=32)
	oleo.bolts("brake.piston", m["axle"] - OUT * 0.265, -OUT, 0.15, 9, 0.024, 0.022, "strut")
	oleo.turned("jack.ball", at(h - 0.115, 0, 0), -UP, [(0, 0.034), (0.022, 0.030), (0.026, 0.014), (0.050, 0.013), (0.055, 0.020), (0.068, 0.026), (0.083, 0.022), (0.092, 0.008)], "strut", sides=16, ends=(False, True))
	oleo.block("axle.plate", [(x + m["axle"][0]) / 2 + 0.03, h + 0.088, z - 0.01], [(x - m["axle"][0]) / 2 + 0.13, 0, 0], [0, 0.011, 0], [0, 0, 0.088], "strut", 0.005)
	oleo.tube("earth", [at(h - 0.05, 0.05, -0.05), at(h - 0.16, 0.16, -0.05), at(h - 0.30, 0.31, -0.045), at(h - 0.40, 0.42, -0.04)], 0.0045, "black", sides=6)      # the wire that earths it to the ground
	oleo.block("link.lug", m["link"][1] + point(-0.06, 0, 0), AHEAD * 0.07, UP * 0.035, OUT * 0.045, "strut", 0.012)
	oleo.tube("hose", [at(-2.22, 0.10, -0.05), at(-2.30, 0.17, -0.02), at(-2.42, 0.17, 0.06), at(h - 0.02, 0.13, 0.11)], 0.010, "black", sides=8)

	c = m["axle"]
	wheel = rig.add(f"{name}_wheel", f"{name}_oleo", -OUT, c, 0.0, f"wheel.{side}", [[-math.pi, -math.pi], [math.pi, math.pi]])
	tyre(wheel, c, m["radius"], m["width"], 0.295)
	wheel.turned("hub", c, OUT, [(-0.115, 0.23), (-0.142, 0.27), (-0.145, 0.295), (0.138, 0.295), (0.146, 0.288), (0.140, 0.272), (0.100, 0.262), (0.092, 0.225), (0.104, 0.212), (0.104, 0.186), (0.078, 0.176), (0.074, 0.120), (0.088, 0.108), (0.118, 0.100), (0.124, 0.090), (0.124, 0.050), (0.110, 0.044), (0.1105, 0.003)], "hub", sides=48, ends=(False, True))
	wheel.torus("hub.inside", c, OUT, [(-0.115, 0.23), (0.05, 0.23), (0.05, 0.24), (-0.115, 0.24)], "hub", sides=36)
	wheel.bolts("hub.bolt", c + OUT * 0.104, OUT, 0.199, 12, 0.010, 0.012, "hub")
	wheel.bolts("hub.lobe", c + OUT * 0.073, OUT, 0.148, 8, 0.021, 0.012, "hub", turn=0.2)
	wheel.bolts("hub.cap", c + OUT * 0.123, OUT, 0.070, 8, 0.006, 0.006, "hub")
	links(rig, name, f"{name}_strut", f"{name}_oleo", m["link"], m["travel"], UP, f"oleo.{side}", (0.036, 0.026), hoses=True, z=z)
	return rig
