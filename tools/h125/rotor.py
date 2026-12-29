# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125's rotors (build.py), from facts.json's sizes and layout.json's
# measured heads. Each blade's parts are made pointing aft in the rotor's own
# frame (out along the blade, back across its chord, up the mast) and then
# turned to their place. Millimetres.
import math

import numpy as np

from discs import Frame
from mesh import box, curve, loft, merge, painted, prism, rod, tube, turned, unit
from parts import aerofoil


def blade(l):
	# A main blade, straight: its square neck, the oblique step where the
	# aerofoil begins, the twist, the tip; pitch about the quarter chord
	chord, radius = l["chord"], l["radius"]
	section = aerofoil(l["thickness"], l["camber"], 0.4, 16, blunt=0.008)
	count = len(section)
	neck = l["neck"]
	# the neck's outline at the same number of points, starting at the trailing edge's top
	square = []
	for k in range(count):
		a = 2 * math.pi * k / count
		c, s = math.cos(a), math.sin(a)
		n = 6
		square.append((abs(c) ** (2 / n) * math.copysign(1, c), abs(s) ** (2 / n) * math.copysign(1, s)))
	square = np.array(square)
	rings = []
	for r in l["stations"]:
		w = np.clip((r - l["step"][0]) / (l["step"][1] - l["step"][0]), 0, 1)
		w = w * w * (3 - 2 * w)
		grow = np.clip((r - neck["from"]) / (l["step"][0] - neck["from"]), 0, 1)
		half, high = neck["half"][0] * (1 - grow) + neck["half"][1] * grow, neck["high"][0] * (1 - grow) + neck["high"][1] * grow
		first = square * (half, high) + (neck["middle"], 0)
		full = (section - (0.25, 0)) * chord
		p = first * (1 - w) + full * w
		pitch = math.radians(np.interp(r, l["twist"][0], l["twist"][1]))
		c, s = math.cos(pitch), math.sin(pitch)
		# leading edge up is positive: the leading edge lies at negative back
		rings.append([(r, x * c + y * s, y * c - x * s) for x, y in p])
	# the tip's corners rounded in plan
	for d, k in ((6, 0.985), (9, 0.93)):
		last = np.array(rings[-1])
		middle = last.mean(0)
		rings.append([(radius - 9 + d, middle[1] + (q[1] - middle[1]) * k, middle[2] + (q[2] - middle[2]) * (0.8 if d == 6 else 0.35)) for q in np.array(rings[len(l["stations"]) - 1])])
	body = loft(rings)
	tabs = []
	for low, high in l["tabs"]:
		m = (low + high) / 2
		pitch = math.radians(np.interp(m, l["twist"][0], l["twist"][1]))
		tabs.append(box((m, 0.75 * chord * math.cos(pitch) + 14, -0.75 * chord * math.sin(pitch)), (high - low, 36, 2)))
	return merge(painted(body, "composite"), *[painted(t, "composite") for t in tabs])


def bands(l, colour):
	# The coloured clips that tell the blades apart, round the neck
	out = []
	for r in l["bands"]:
		h, w = l["neck"]["high"][0] + 2, l["neck"]["half"][0] + 2
		m = l["neck"]["middle"]
		ring = [(m - w, -h), (m + w, -h), (m + w, h), (m - w, h)]
		out.append(loft([[(r + d, y, z) for y, z in ring] for d in (-7, 7)]))
	return painted(merge(*out), colour)


def sleeve(l):
	# The two flanges that carry a blade out from the star, upper and lower,
	# spread round the arm and bolted through at the blade; with the bolts
	out = []
	for s in (1, -1):
		rings = []
		for r, middle, half, thick in l["flange"]:
			z = s * middle
			rings.append([(r, -half, z - thick / 2), (r, -half + 6, z - thick / 2 - 3), (r, half - 6, z - thick / 2 - 3), (r, half, z - thick / 2), (r, half, z + thick / 2), (r, half - 6, z + thick / 2 + 3), (r, -half + 6, z + thick / 2 + 3), (r, -half, z + thick / 2)])
		out.append(loft(rings))
		end = l["flange"][-1]
		for r, y in l["bolts"]:
			z = s * (end[1] + end[3] / 2 + 3)
			out.append(painted(turned([(15, 0), (15, 5), (10, 5), (10, 22), (6, 22), (6, 27), (0, 27)], (r, y, z), (0, 0, s), 8), "metal"))
		for r in l["pads"]:
			out.append(painted(box((r, l["flange"][0][2] * 0.1, s * (end[1] + end[3] / 2 + 7)), (92, 84, 14), bevel=5), "metal"))
	return merge(*out)


def elastomer(l):
	# The damper blocks between the flanges either side of the arm's end
	low, high, half, tall = l["block"]
	out = []
	for s in (1, -1):
		out.append(prism([(low, -half), (high - 2, -half), (high - 2, half), (low, half)], 16, (0, 0, s * (tall - 8))))
		out.append(prism([(low + 12, -half + 10), (high - 12, -half + 10), (high - 12, half - 10), (low + 12, half - 10)], tall - 30, (0, 0, s * (tall / 2 + 6))))
	out.append(prism([(high - 18, -half - 3), (high, -half - 3), (high, half + 3), (high - 18, half + 3)], tall * 2 - 4, (0, 0, 0)))
	return merge(*out)


def horn(l):
	# The curved arm from a sleeve's lower flange to its pitch rod
	path = curve(l["path"], 16)
	wide = np.interp(np.linspace(0, 1, 16), [0, 0.5, 1], l["wide"])
	eye = np.array(l["path"][-1], float)
	return merge(tube(path, wide, 10, flat=0.55, up=(0, 0, 1)), painted(turned([(17, -15), (17, 15), (0, 15)], eye, (1, 0, 0), 14), "metal"))


def star(l):
	# The head's three-armed star: a thick middle, each arm waisted and thinned
	# out to its bearing. One arm, from the middle to its end
	rings = []
	for r, half, thick, z in l["arm"]:
		n = 5
		rings.append([(r, half * math.copysign(abs(math.cos(a)) ** (2 / n), math.cos(a)), z + thick / 2 * math.copysign(abs(math.sin(a)) ** (2 / n), math.sin(a))) for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)])
	r, half, thick, z = l["arm"][-1]
	return merge(loft(rings), painted(turned([(thick * 0.5, 0), (thick * 0.62, 10), (thick * 0.62, 44), (thick * 0.4, 52), (0, 52)], (r - 6, 0, z), (1, 0, 0), 16), "metal"))


def head(l):
	# The turning middle: the star's hub, mast head and hat with its absorber
	top = l["hat"]
	out = [turned([(l["hub"]["radius"], -l["hub"]["half"]), (l["hub"]["radius"] + 10, -l["hub"]["half"] + 14), (l["hub"]["radius"] + 10, l["hub"]["half"] - 14), (l["hub"]["radius"], l["hub"]["half"]), (0, l["hub"]["half"])], (0, 0, 0), (0, 0, 1), 36)]
	out.append(turned([(r, z) for r, z in top["profile"]], (0, 0, 0), (0, 0, 1), 56))
	for k in range(top["screws"]):
		a = 2 * math.pi * (k + 0.5) / top["screws"]
		out.append(painted(turned([(8, 0), (8, 5), (0, 6)], (top["ring"] * math.cos(a), top["ring"] * math.sin(a), top["screw"]), (0, 0, 1), 8), "metal"))
	# the vibration absorber's boxes under the hat, one between each pair of arms' roots
	b = l["absorber"]
	for k in range(3):
		a = math.radians(60 + 120 * k)
		d, t = np.array((math.cos(a), math.sin(a), 0)), np.array((-math.sin(a), math.cos(a), 0))
		out.append(box(d * b["out"] + (0, 0, b["height"]), b["size"], (d, t, (0, 0, 1)), bevel=6))
	for k in range(3):
		a = math.radians(120 * k)
		d, t = np.array((math.cos(a), math.sin(a), 0)), np.array((-math.sin(a), math.cos(a), 0))
		out.append(box(d * b["out"] * 0.92 + (0, 0, b["height"]), (b["size"][0] * 0.7, b["size"][1] * 0.8, b["size"][2]), (d, t, (0, 0, 1)), bevel=6))
	out.append(painted(turned([(b["out"] + 10, -30), (b["out"] + 10, 30)], (0, 0, b["height"]), (0, 0, 1), 28), "seam"))
	out.append(painted(turned([(r, z) for r, z in l["mast"]], (0, 0, 0), (0, 0, 1), 28), "metal"))
	return merge(*out)


def boot(l):
	# The ribbed rubber boot round the mast's foot
	low, high, wide, narrow, folds = l["low"], l["high"], l["wide"], l["narrow"], l["folds"]
	profile = []
	for k in range(folds * 2 + 1):
		f = k / (folds * 2)
		r = wide * (1 - f) + narrow * f
		profile.append((r if k % 2 == 0 else r - 13, low + (high - low) * f))
	return painted(turned(profile, (0, 0, 0), (0, 0, 1), 32), "rubber")


def swashplate(l, turning):
	# The fixed plate or the turning one above it, with its three lugs
	p = l["turning" if turning else "fixed"]
	out = [turned([(p["inner"], p["low"]), (p["radius"], p["low"]), (p["radius"] + 6, p["low"] + 6), (p["radius"] + 6, p["high"] - 6), (p["radius"], p["high"]), (p["inner"], p["high"]), (0, p["high"])], (0, 0, 0), (0, 0, 1), 40)]
	for a in p["lugs"]:
		a = math.radians(a)
		d, t = np.array((math.cos(a), math.sin(a), 0)), np.array((-math.sin(a), math.cos(a), 0))
		out.append(box(d * (p["radius"] + p["reach"]) / 1 + (0, 0, (p["low"] + p["high"]) / 2), (p["reach"] * 2 + 30, 44, (p["high"] - p["low"]) * 0.8), (d, t, (0, 0, 1)), bevel=8))
	return painted(merge(*out), "metal")


def link(a, b, radius, ends=17):
	# A push rod with an eye at each end
	a, b = np.asarray(a, float), np.asarray(b, float)
	d = unit(b - a)
	side = unit(np.cross(d, (0, 0, 1)) if abs(d[2]) < 0.99 else np.cross(d, (1, 0, 0)))
	return merge(rod(a + d * ends, b - d * ends, radius, sides=12), *[turned([(ends, -9), (ends, 9), (0, 9)], p, side, 14) for p in (a, b)], *[rod(p, q, radius * 1.45, sides=8) for p, q in ((a + d * ends * 0.8, a + d * ends * 2.6), (b - d * ends * 0.8, b - d * ends * 2.6))])


def tail_blade(l):
	# A tail blade in its own frame: narrow at the spar, widening on its
	# trailing side in two steps, the yellow band at the swept-cornered tip
	section = aerofoil(l["thickness"], 0, 0.4, 10, blunt=0.01)
	rings, paints = [], []
	stations = l["planform"]
	marks = sorted({*[p[0] for p in stations], *np.linspace(stations[0][0], stations[-1][0], 14), l["band"]})
	for r in marks:
		lead, trail = (np.interp(r, [p[0] for p in stations], [p[k] for p in stations]) for k in (1, 2))
		pitch = math.radians(np.interp(r, l["twist"][0], l["twist"][1]))
		c, s = math.cos(pitch), math.sin(pitch)
		chord = trail - lead
		thick = np.interp(r, l["root"][0], l["root"][1])
		rings.append([(r, (lead + x * chord) * c + y * chord * thick * s, y * chord * thick * c - (lead + x * chord) * s) for x, y in section])
	v, f = loft(rings)
	n = len(section)
	for i in range(len(rings) - 1):
		paints += ["yellow" if marks[i] >= l["band"] - 1e-6 else "composite"] * n
	return v, f, paints + ["composite", "yellow"]


def tail_hub(l):
	# The turning middle of the tail rotor: shaft, see-saw yoke, weights
	out = [painted(rod((0, 0, -l["reach"]), (0, 0, 30), l["shaft"], sides=20), "metal")]
	out.append(painted(box((0, 0, 0), (l["yoke"][0] * 2, l["yoke"][1], l["yoke"][2]), bevel=8), "metal"))
	for s in (1, -1):
		out.append(painted(rod((s * l["yoke"][0] * 0.55, -52, 0), (s * l["yoke"][0] * 0.55, 52, 0), 15, sides=12), "metal"))
	out.append(painted(turned([(26, 30), (26, 44), (16, 52), (0, 52)], (0, 0, 0), (0, 0, 1), 16), "metal"))
	return merge(*out)


def tail_grip(l):
	# A blade's own fittings: its cuff, pitch horn and counterweight arm
	g = l["grip"]
	return merge(painted(box((g["at"], 0, 0), g["size"], bevel=8), "metal"),
		painted(rod((g["at"] - 10, -g["horn"], -8), (g["at"] - 10, 30, -4), 12, 16, sides=10), "metal"),
		painted(rod((g["at"], 20, 0), (g["at"] + 6, 24, g["weight"]), 8, sides=8), "metal"),
		painted(turned([(22, -14), (22, 14), (0, 14)], (g["at"] + 6, 24, g["weight"]), (0, 1, 0), 14), "metal"))


def tail_slider(l):
	# The pitch change spider on the shaft inboard of the hub, its links apart
	s = l["slider"]
	out = [painted(turned([(s["radius"], -s["length"] / 2), (s["radius"], s["length"] / 2), (0, s["length"] / 2)], (0, 0, s["at"]), (0, 0, 1), 20), "metal")]
	out.append(painted(box((0, 0, s["at"] + s["length"] * 0.3), (s["arm"] * 2, 34, 20), bevel=5), "metal"))
	for k in (1, -1):
		out.append(painted(rod((k * s["arm"] * 0.92, 0, s["at"] + s["length"] * 0.3), (k * s["arm"] * 0.92, -k * l["grip"]["horn"] * 0.9, -10), 8, sides=8), "metal"))
	return merge(*out)


def tail_mount(l, gearbox):
	# The fixed housing from the gearbox out to the rotor, with its flange
	a, b = np.array(gearbox, float), np.array(l["housing"]["end"], float)
	d = unit(b - a)
	n = np.linalg.norm(b - a)
	r = l["housing"]["radius"]
	return painted(turned([(r * 1.7, 0), (r * 1.7, n * 0.2), (r * 1.9, n * 0.2), (r * 1.9, n * 0.3), (r * 1.15, n * 0.33), (r, n * 0.8), (r * 1.2, n * 0.82), (r * 1.2, n), (0, n)], a, d, 24), "metal")
