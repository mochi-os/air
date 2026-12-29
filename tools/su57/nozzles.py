# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's round nozzles: a sleeve of plates and its rings fixed to the body,
# the ball the nozzle swivels on, then what swivels: a collar, a row of plates
# and sixteen petals with the seals between them, each petal on its own hinge.
# Inside, the throat, the afterburner's liner, its flame holders and tail cone.
import math

import numpy as np

import airframe as shape
from gear import laid
from mesh import grid, unit
from solids import lathe, rod

SPEC = shape.FACTS["nozzles"]
AT = np.array(shape.AFT["nozzle"]["at"])
COUNT = SPEC["petals"]["value"]
PITCH = 2 * math.pi / COUNT
WIDE = math.radians(SPEC["petal_width"]["value"])
BLADES = 48   # the turbine's, half the lines of a band


def middle(s):
	return np.array([float(s), float(shape.curved(AT, 1)(np.array(float(s)))), float(shape.curved(AT, 2)(np.array(float(s))))])


def radius(s):
	return float(shape.curved(AT, 3)(np.array(float(s))))


def ring(s, r, angles):
	# Points round the nozzle's own middle: angle 0 outboard, a quarter turn up
	a = np.asarray(angles, float)
	return middle(s) + np.stack([np.zeros(len(a)), r * np.cos(a), r * np.sin(a)], -1)


def away(angle):
	return np.array([0, math.cos(angle), math.sin(angle)])


def band(rows, columns=96, inner=False):
	# A turned band through (station, radius) rows, seen from outside or from within
	turn = np.linspace(0, 2 * math.pi, columns + 1)[:-1]
	faces = []
	for a, b in zip(rows, rows[1:]):   # each run on its own, its edges sharp
		p = np.stack([ring(a[0], a[1], turn), ring(b[0], b[1], turn)])
		m = (middle(a[0]) + middle(b[0])) / 2
		if abs(a[0] - b[0]) < 1e-6:   # a flat step faces along the nozzle
			faces += grid(p, out=[1.0 if (a[1] > b[1]) != inner else -1.0, 0, 0], closed=True)
			continue
		f = grid(p, inside=m, closed=True)
		faces += [g[::-1] * [1, 1, 1, -1, -1, -1, 1, 1] for g in f] if inner else f
	return faces


def leaf(stations, reach, angle, width, depth, inner=False, columns=5, ends=(False, True), backed=0):
	# One plate of a row: its face at reach(station), its two sides and the ends that show
	turn = angle + np.linspace(-width / 2, width / 2, columns)
	face = np.stack([ring(s, reach(s), turn) for s in stations])
	back = np.stack([ring(s, reach(s) + (depth if inner else -depth), turn) for s in stations])
	out = away(angle) * (-1 if inner else 1)
	side = np.array([0, -math.sin(angle), math.cos(angle)])
	faces = grid(face, out=out)
	faces += grid(np.stack([face[:, -1], back[:, -1]]), out=side) + grid(np.stack([face[:, 0], back[:, 0]]), out=-side)
	if backed:   # its back too, over the last few stations
		faces += grid(back[-backed:], out=-out)
	if ends[0]:
		faces += grid(np.stack([face[0], back[0]]), out=[-1, 0, 0])
	if ends[1]:
		faces += grid(np.stack([face[-1], back[-1]]), out=[1, 0, 0])
	return faces


def heat(name, place):
	# How brightly each point of a piece in the burner's finish glows, as a share of the light the engine gives it: one light
	# over the whole of it hides the flame holders, the cone and the depth of the pipe
	piece = name.removeprefix("engine.").removesuffix(".port")
	hot = SPEC["inside"]["heat"]
	near = place * [1, math.copysign(1, place[:, 1].mean()), 1]   # the port engine as its mirror image
	if piece == "turbine":   # its blades, a line of the band to each and one to each gap
		m = middle(SPEC["inside"]["cone"][0])
		turn = np.arctan2(near[:, 2] - m[2], near[:, 1] - m[1])
		return np.interp(np.cos(BLADES * turn), [-1, 1], hot["turbine"])
	if piece == "cone":
		return np.interp(near[:, 0], SPEC["inside"]["cone"][:2], hot["cone"])
	if piece == "holder":
		return np.interp(near[:, 0] - SPEC["inside"]["holder"], [-0.05, -0.03, 0.02], [hot["holder"][0], hot["holder"][1], np.mean(hot["holder"])])
	if piece == "holder.strut":
		return np.full(len(near), hot["strut"])
	if piece == "liner":
		return np.interp(near[:, 0], [SPEC["inside"]["holder"], SPEC["bands"]["collar"][0]], hot["liner"])
	if piece.startswith("throat"):
		return np.interp(near[:, 0], [SPEC["throat"]["front"][0], SPEC["throat"]["at"][0]], hot["throat"])
	return np.zeros(len(near))


def build(nodes, Node, pair):
	body = nodes["body"].part
	fixed = lambda name, faces, finish="nozzle": body.add("engine." + name, faces, finish, both=True)
	pivot = middle(SPEC["pivot"]["value"])
	b, deep = SPEC["bands"], SPEC["inside"]
	# --- fixed: the sleeve's plates, the two rings behind them, and the recessed ring
	s = np.linspace(b["joint"], b["rings"][0], 5)
	fixed("sleeve", band([(v, radius(v) - 0.006) for v in s]))
	fixed("sleeve.front", band([(b["joint"], deep["liner"] + 0.01), (b["joint"], radius(b["joint"]) - 0.006)]), "dark")
	fixed("sleeve.root", band([(shape.END - 0.02, 0.471), (b["joint"], 0.471)]), "dark")   # through the bulkhead's opening to the liner
	for k in range(COUNT):
		fixed("sleeve.plate", leaf(s, radius, (k + 0.5) * PITCH, WIDE, 0.007, ends=(True, True)))
	first, last = b["rings"]
	half = (first + last) / 2
	r = radius(half)
	fixed("ring", band([(first, r - 0.004), (first, r + 0.007), (half - 0.012, r + 0.007), (half - 0.006, r - 0.002), (half + 0.006, r - 0.002), (half + 0.012, r + 0.007), (last, r + 0.007), (last, r - 0.03)]), "nozzle_ring")
	low, end = b["collar"][0] - 0.03, b["collar"][0] - 0.012
	fixed("recess", band([(last, radius(last) - 0.012), (low, radius(low) - 0.012)]))
	fixed("lip", band([(low, radius(low) - 0.012), (low, radius(low)), (end, radius(end)), (end, radius(end) - 0.02)]), "nozzle_ring")
	# the ball under the collar, about the swivel's own middle
	size = math.hypot(radius(b["collar"][0]) - 0.022, b["collar"][0] - pivot[0])
	turn = [math.asin((v - pivot[0]) / size) for v in (low, b["collar"][0] + 0.19)]
	fixed("ball", band([(pivot[0] + size * math.sin(q), size * math.cos(q)) for q in np.linspace(*turn, 9)]))
	# --- inside: the liner, the flame holders and the tail cone, all fixed
	fixed("liner", band([(b["collar"][0], deep["liner"]), (17.0, deep["liner"]), (16.5, deep["liner"]), (deep["holder"], deep["liner"]), (deep["cone"][0], deep["liner"])], inner=True), "burner")
	face = deep["cone"][0]
	fixed("turbine", band([(face, deep["liner"]), (face, deep["cone"][2] * 0.9)]), "burner")
	c = [middle(v) for v in deep["cone"][:2]]
	length = float(np.linalg.norm(c[1] - c[0]))
	fixed("cone", lathe(c[0], c[1] - c[0], [(length * t, deep["cone"][2] * math.sqrt(max(0.0, 1 - t ** 1.8))) for t in np.linspace(0, 1, 9)] + [(0, 0)], 32), "burner")
	at = middle(deep["holder"])
	along = unit(middle(deep["holder"] + 0.2) - at)
	for r in deep["rings"]:   # gutters, open aft
		fixed("holder", lathe(at, along, [(-0.05, r - 0.003), (-0.05, r + 0.003), (0.02, r + 0.024), (0.02, r + 0.019), (-0.03, r), (0.02, r - 0.019), (0.02, r - 0.024)], 48), "burner")
	for k in range(deep["struts"]):
		q = away((k + 0.5) * 2 * math.pi / deep["struts"])
		fixed("holder.strut", rod(at - along * 0.03 + q * deep["cone"][2] * 0.6, at - along * 0.03 + q * (deep["liner"] - 0.002), 0.011, columns=8), "burner")
	# --- what swivels: positive turns the jet down and in, about an axis canted from level
	aft = unit(middle(18.2) - pivot)
	cant = math.radians(SPEC["cant"]["value"])
	down = np.array([0, -math.sin(cant), -math.cos(cant)])
	down = unit(down - aft * (down @ aft))
	node = Node(pivot, np.cross(aft, down), "body", "rotate", "vector.right", [[-1, -math.radians(shape.FACTS["engine"]["vector"]["value"])], [1, math.radians(shape.FACTS["engine"]["vector"]["value"])]])
	part = node.part
	start, stop = b["collar"]
	hinge = b["hinge"]
	part.add("collar", band([(start, radius(start) - 0.006), (start, radius(start) + 0.005), (start + 0.022, radius(start) + 0.005), (start + 0.028, radius(start) - 0.001), (stop - 0.02, radius(stop) - 0.001), (stop - 0.014, radius(stop) + 0.004), (stop, radius(stop) + 0.004), (stop, radius(stop) - 0.008)]), "nozzle_ring")
	s = np.linspace(stop, hinge, 6)
	part.add("shroud", band([(v, radius(v) - 0.008) for v in s] + [(hinge, radius(hinge) - 0.02)]), "nozzle")
	part.add("shroud.inner", band([(start, radius(start) - 0.012), (hinge, radius(hinge) - 0.03)], inner=True), "dark")
	part.add("shroud.front", band([(start, radius(start) - 0.012), (start, radius(start) - 0.006)]), "dark")
	for k in range(COUNT):
		a = (k + 0.5) * PITCH
		part.add("shroud.plate", leaf(s, radius, a, WIDE, 0.010), "nozzle")
		for q in (-1, 1):   # the clips over each plate's edges
			part.add("shroud.clip", leaf(b["clips"], lambda v: radius(v) + 0.005, a + q * (WIDE / 2 - 0.012), 0.020, 0.006, columns=2, ends=(True, True)), "nozzle_ring")
	# the throat's flaps, and the dark slot between them and the petals
	neck, front = SPEC["throat"]["at"], SPEC["throat"]["front"]
	part.add("throat", band([(front[0], front[1]), ((front[0] + neck[0]) / 2, (front[1] + neck[1]) / 2 + 0.014), (neck[0] - 0.05, neck[1] + 0.004), (neck[0], neck[1])], inner=True), "burner")
	part.add("throat.lip", band([(neck[0] - 0.05, neck[1] + 0.06), (neck[0] - 0.05, neck[1] + 0.03), (neck[0], neck[1] + 0.012), (neck[0], neck[1])]), "burner")
	part.add("throat.back", band([(neck[0] - 0.05, radius(hinge) - 0.03), (neck[0] - 0.05, neck[1] + 0.05)]), "dark")
	pair(nodes, "vector_right", node)
	# --- the petals, each with the seal to one side of it
	rim, lip = b["rim"], SPEC["lip"]["value"]
	outer = lambda v: radius(v) - 0.012 * float(np.clip((rim - v) / (rim - hinge), 0, 1))
	inside = np.array(SPEC["throat"]["petal"], float)
	within = lambda v: float(np.interp(v, inside[:, 0], inside[:, 1]))
	stations = np.linspace(hinge - 0.03, rim, 8)
	inner = np.linspace(inside[0, 0], rim - 0.008, 6)
	gap = PITCH - WIDE
	shut, wide = (math.radians(SPEC["open"][q]) for q in ("shut", "wide"))
	spread = (rim - hinge) * math.sin(wide) * PITCH / radius(rim)   # a gap's growth as the petals open
	seal = PITCH / 2 + spread / 2   # so each seal reaches further under its neighbour
	for k in range(COUNT):
		a = (k + 0.5) * PITCH
		out = away(a)
		at = middle(hinge) + out * (radius(hinge) - 0.03)
		petal = Node(at, np.cross([1.0, 0, 0], out),   # its rim outward
			 "vector_right", "rotate", "nozzle", [[0, 0], [1, shut + wide]])
		p = petal.part
		p.add("petal", leaf(stations, outer, a, WIDE, 0.012, backed=2), "nozzle")
		p.add("petal.seal", leaf(stations, lambda v: outer(v) - 0.007, a + seal, gap + 0.05 + spread, 0.008, columns=4, backed=2), "nozzle")
		p.add("petal.inside", leaf(inner, within, a, WIDE * 0.96, 0.010, inner=True, ends=(True, True), backed=2), "nozzle_inside")
		p.add("petal.inside.seal", leaf(inner, lambda v: within(v) + 0.006, a + seal, gap + 0.06 + spread, 0.006, inner=True, columns=4, ends=(True, True), backed=2), "nozzle_inside")
		# the web between the two skins that the dark rim shows, set in from both edges
		for turn_, width in ((a, WIDE * 0.92), (a + PITCH / 2, gap * 0.9)):
			q = turn_ + np.linspace(-width / 2, width / 2, 4)
			p.add("petal.rim", grid(np.stack([ring(rim - 0.022, outer(rim - 0.022) - 0.004, q), ring(rim - 0.022, within(rim - 0.022) + 0.002, q)]), out=[1, 0, 0]), "dark")
		for q in (-0.36, 0.36):   # its two ribs, ending at the rim
			t = a + q * WIDE
			p.add("petal.rib", leaf((rim - 0.05, rim - 0.004), lambda v: outer(v) - 0.010, t, 0.018, outer(rim) - within(rim) - 0.014, columns=2, ends=(False, True)), "nozzle")
		# measured part open; it rests shut
		p.patches = [(name, laid(faces, petal.pivot, petal.axis, -shut), finish) for name, faces, finish in p.patches]
		pair(nodes, f"nozzle_right_petal_{k + 1}", petal)
