# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the skin carries: the refuelling probe behind its door, the braking parachutes under theirs, the air data
# probes, the housings beside the intakes, the vents, the lights and the windows let into the skin. Places are in the
# facts' frame. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
from bays import cut
from gear import Rig, eased, times, unit
from shapes import Maker, across, between, turning
from wells import Cast, Ribs, leaf, lipped, stretch, tray

FACTS = shape.FACTS["fittings"]
SIDES = {"left": -1, "right": 1}
CHORD = np.array([1.0, 0, 0])


def facing(outline):
	# The way to look in through an outline: square to it, toward the body's middle
	p = np.asarray(outline, float)
	n = np.cross(p - p.mean(0), np.roll(p, -1, 0) - p.mean(0)).sum(0)
	n /= np.linalg.norm(n)
	inside = np.array([p[:, 0].mean(), 0.0, 0.0]) - p.mean(0)
	return n * np.sign(n @ inside)


def around(*outlines):
	p = np.vstack(outlines)
	return p.min(0) - 0.12, p.max(0) + 0.12


def stands(body, place, reach=0.25):
	# (the nearest place on the skin, its outward normal)
	from parts import back
	near, _ = stretch(body, np.asarray(place) - reach, np.asarray(place) + reach)
	way = -unit([0, 0, place[2]]) if abs(place[2]) > 0.3 * abs(place[1]) else -unit([0, place[1], 0])
	own, _ = mesh.chosen(near, lambda middle, normal: np.array([f in ("skin", "edge", "radome", "aerial") for f in near.finishes]) & (np.stack([-normal[:, 0], normal[:, 2], -normal[:, 1]], -1) @ way < -0.05))
	cast = Cast(own, way)
	p, n = cast.on([place])
	return p[0], n[0]


def painted(panel, finish):
	# A panel wearing one finish all over
	panel.finishes = [finish] * len(panel.finishes)
	return panel


def inlaid(body, outlines, finishes):
	# Panes flush with the skin: outlines from the innermost out, each with its finish
	panels, _ = cut(body, *around(*outlines), [np.asarray(o, float) for o in outlines], facing(outlines[-1]), 0.4)
	body.__dict__.update(mesh.joining(body, *(painted(p, f) for p, f in zip(panels, finishes))).__dict__)


def opened(body, name, outline, deep, lining="dark", floor="dark", way=None):
	# A hole through the skin with walls and a floor: (the way in, the panel taken out)
	way = facing(outline) if way is None else way
	(panel,), _ = cut(body, *around(outline), [np.asarray(outline, float)], way, 0.4)
	lipped(body, [panel], name, way, lining, deep)
	base = mesh.joining(panel)
	base.vertices = [tuple(map(float, np.asarray(v) + np.array([-way[0], -way[2], way[1]]) * deep)) for v in base.vertices]
	base.islands = [f"{name}.floor"] * len(base.islands)
	body.__dict__.update(mesh.joining(body, painted(base, floor)).__dict__)
	return way, panel


# --- the refuelling probe -----------------------------------------------------
def probe(body):
	# A sleeve on a skewed hinge at the back of its bay, a middle stage in it that carries the door, and a tube in that
	# with the nozzle. The door stays fixed to the middle stage and leaves its hole with the arm
	f = FACTS["probe"]
	outline = np.array(f["outline"], float)
	pivot, tip = np.array(f["pivot"]), np.array(f["tip"])
	elbow = tip + CHORD * f["nozzle"]
	shut, out = unit(np.array(f["along"]) - pivot), unit(elbow - pivot)
	axis = unit(np.cross(shut, out))
	turn = between(shut, out, axis)
	reach = np.linalg.norm(elbow - pivot)
	first, second = f["slides"][0], reach - f["length"] - f["slides"][0]
	way = facing(outline)
	(panel,), whole = cut(body, *around(outline), [outline], way, 0.5)
	lipped(body, [panel], "probe", way, "dark", 0.024)

	# its bay
	skin = Cast(mesh.chosen(whole, lambda middle, normal: normal[:, 1] < 0.1)[0], way)
	lower, upper = outline[[1, 0, 5, 4]], outline[[1, 2, 3, 4]]
	edge = lambda chain, s: np.array([s, *(np.interp(-s, -chain[:, 0], chain[:, i]) for i in (1, 2))])
	side = unit(np.cross(way, shut))
	side = side * np.sign(side @ (outline[3] - outline[5]))
	sections = []
	for s in (4.548, 4.52, 4.47, 4.40, 4.25, 4.10, 3.95, 3.85, 3.80, 3.72, 3.64, 3.61, 3.582):
		near = min(s, 4.42)                                 # behind the hinge it stays as wide as there, under the skin, where the hole draws in to its corner
		(p, q), (m, n) = skin.on([edge(lower, s), edge(upper, s)])[0], skin.on([edge(lower, near), edge(upper, near)])[0] + CHORD * (s - near)
		p, q, m, n = (e + way * 0.020 + side * 0.005 * k for e, k in ((p, -1), (q, 1), (m, -1), (n, 1)))
		deep = float(np.interp(s, [3.80, 3.95], f["deep"])) * min(1.0, 0.35 + np.linalg.norm(n - m) / 0.16)
		draw = (n - m) * 0.12
		sections.append([p, m + way * deep * 0.12, m + way * deep * 0.6, m + way * deep + draw, (m + n) / 2 + way * (deep + 0.008), n + way * deep - draw, n + way * deep * 0.6, n + way * deep * 0.12, q])
	tray(body, "probe", sections, "well", 1)
	make = Maker(body)
	for s in np.arange(4.34, 3.70, -0.13):
		(p, q), _ = skin.on([edge(lower, s), edge(upper, s)])
		make.block("frame", p + way * 0.10 + side * 0.004, CHORD * 0.006, way * 0.075, side * 0.012, "well", 0.002)      # none above, where the arm's collars swing out past the edge
	down = unit(way - axis * (way @ axis))
	for k in (-1, 1):                     # the hinge's cheeks, and the pin between them
		c = pivot + axis * 0.075 * k
		make.plate("cheek", [c + shut * x + down * y for x, y in ((-0.045, 0.02), (-0.03, -0.035), (0.03, -0.035), (0.055, 0.02), (0.075, f["deep"][1] - 0.09), (-0.055, f["deep"][1] - 0.09))], axis * 0.014, "well")
	make.turned("pin", pivot, axis, [(-0.088, 0.014), (0.088, 0.014)], "chrome", sides=14)
	for at, wear, radius in ((0.062, "metal", 0.008), (-0.058, "dark", 0.011)):
		make.tube("run", [pivot + shut * x + side * at + way * (0.085 if x < 0.62 else 0.10) for x in np.linspace(0.02, 0.70, 9)], radius, wear, sides=8)

	rig = Rig(1)
	moments = times()
	swing = [[u, turn * eased(u, (0.05, 0.72))] for u in moments]
	lead = lambda u: abs(eased(u, (0.05, 0.72))) ** f["lead"]
	arm = rig.add("probe", None, axis, pivot, 0.0, "probe", swing)
	middle = rig.add("probe_door", "probe", shut, pivot, 0.0, "probe", [[u, first * lead(u)] for u in moments], motion="slide")
	tube = rig.add("probe_tube", "probe_door", shut, pivot, 0.0, "probe", [[u, second * eased(u, (0.45, 1.0))] for u in moments], motion="slide")
	at = lambda x, y=0.0, z=0.0: pivot + shut * x + side * y - way * z

	r, long = f["radii"], f["length"]
	arm.turned("trunnion", pivot, axis, [(-0.062, 0.030), (-0.060, 0.034), (0.060, 0.034), (0.062, 0.030)], "metal", sides=20)
	arm.turned("sleeve", pivot, shut, [(-0.052, 0.030), (-0.048, 0.044), (0.02, 0.048), (0.06, r[0]), (long - 0.099, r[0]), (long - 0.097, r[0] + 0.005), (long - 0.051, r[0] + 0.005), (long - 0.049, r[1] + 0.002), (0.42, r[1] + 0.002)], "red", sides=28, ends=(True, False))
	for x in (0.10, 0.34):
		arm.band("band", at(x), shut, [(-0.010, r[0]), (-0.008, r[0] + 0.004), (0.008, r[0] + 0.004), (0.010, r[0])], "metal", sides=28)
	middle.turned("stage", pivot, shut, [(0.10, r[1]), (long - 0.041, r[1]), (long - 0.039, r[1] + 0.006), (long - 0.009, r[1] + 0.006), (long - 0.007, r[2] + 0.002), (0.42, r[2] + 0.002)], "red", sides=28, ends=(True, False))
	tube.turned("tube", pivot, shut, [(0.12, r[2]), (long - 0.012, r[2])], "chrome", sides=24)

	# the nozzle: level and straight ahead once it is out
	back_ = turning(axis, turn, pivot)[0].T
	ahead = back_ @ -CHORD
	knee = at(long)
	bend = [knee - shut * 0.02, knee, knee + ahead * 0.02]
	tube.tube("elbow", bend, [r[2], r[2] + 0.004, r[2]], "red", sides=24)
	tube.turned("nozzle", knee, ahead, [(0.012, 0.030), (0.030, 0.037), (0.052, 0.037), (0.056, 0.031), (0.085, 0.029), (0.112, 0.022), (0.140, 0.022), (0.148, 0.029), (0.170, 0.031), (f["nozzle"] - 0.012, 0.024), (f["nozzle"], 0.014), (f["nozzle"], 0.010), (f["nozzle"] - 0.03, 0.010)], "chrome", sides=28, recess="dark")

	# the door on the middle stage: ribs inside it, a collar ahead and a shoe that rides along the sleeve behind
	rig.parts["probe_door"].__dict__.update(mesh.joining(rig.parts["probe_door"], painted_inside(leaf(panel, outline, way, "probe_door", 0.018, True, 0.007), "red")).__dict__)
	draw = Ribs(middle, Cast(panel, way), np.ones(3))
	mix = lambda s, t: edge(lower, s) * (1 - t) + edge(upper, s) * t
	for t in (0.14, 0.86):
		draw.line("stringer", [mix(s, t) for s in np.linspace(4.44, 3.68, 14)], 0.016)
	for s in (4.40, 4.22, 4.04, 3.86, 3.70):
		draw.line("rib", [mix(s, t) for t in np.linspace(0.12, 0.88, 7)], 0.020)
	for x, bore in ((long - 0.024, r[1] + 0.004), (0.16, r[0] + 0.002)):
		middle.band("shoe", at(x), shut, [(-0.016, bore), (-0.014, bore + 0.005), (0.014, bore + 0.005), (0.016, bore)], "metal", sides=24)
		for k in (-1, 1):
			middle.block("bracket", at(x, 0.030 * k, (0.080 + bore) / 2), shut * 0.012, way * (0.084 - bore) / 2, side * 0.006, "red", 0.002)
	painted_inside(rig.parts["probe_door"], "red")
	return rig


def painted_inside(door, finish):
	door.finishes = [finish if f == "well" else f for f in door.finishes]
	return door


# --- the braking parachutes ---------------------------------------------------
def parachute(body):
	# One lid between the engines that lifts its box and the drum in it, on two goosenecks hinged under the skin ahead of it.
	# It opens only once the parachutes have gone, so the drum stands empty
	f = FACTS["parachute"]
	half = np.array(f["fore"] + f["aft"][::-1], float)                     # (aft of the nose, out), starboard, from the middle round to the middle
	line = np.vstack([half, (half * [1, -1])[-2:0:-1]])
	way = np.array([0, -1.0, 0])
	outline = np.stack([line[:, 0], np.full(len(line), 0.45), line[:, 1]], -1)
	(panel,), whole = cut(body, *around(outline + [0, 0.18, 0], outline - [0, 0.2, 0]), [outline], way, 0.4)
	lipped(body, [panel], "parachute", way, "dark", 0.024)                 # its seam lies in the sun: a pale edge would show as a white line
	cast = Cast(mesh.chosen(whole, lambda middle, normal: normal[:, 2] > 0.4)[0], way)
	skin = lambda s, z: cast.on([[s, 0, z]])[0][0][1]
	low, wide = f["floor"], f["half"]
	fore = lambda z: float(np.interp(abs(z), [q[1] for q in f["fore"]], [q[0] for q in f["fore"]]))
	aft = lambda z: float(np.interp(abs(z), [q[1] for q in f["aft"]], [q[0] for q in f["aft"]]))
	hinge = np.array([*f["hinge"], 0.0])
	sections, head = [], hinge[0] - 0.04
	for z in (-wide, -0.22, -0.195, -0.17, -0.163, -0.13, -0.085, -0.045, 0.0, 0.045, 0.085, 0.13, 0.163, 0.17, 0.195, 0.22, wide):      # its bay, from port to starboard, reaching ahead under the skin to the hinge
		a, b = fore(z) - 0.003, aft(z) - 0.004
		sections.append([[a, skin(a, z) - 0.022, z], [head, skin(head, z) - 0.026, z], [head, 0.36, z], [head + 0.05, 0.27, z], [16.98, low, z], [b - 0.10, low, z], [b, low + 0.06, z], [b, skin(b, z) - 0.022, z]])
	tray(body, "parachute", sections, "well", 1, shut=lambda r: [[s, skin(s, r[0][2]) - 0.012, r[0][2]] for s in np.linspace(r[-1][0], r[0][0], 10)[1:-1]])
	arm, out = f["arm"], np.array([0, 0, 1.0])
	fixed = Maker(body)
	for k in (-1, 1):
		fixed.turned("pin", hinge + out * arm * k, out, [(-0.022, 0.007), (0.022, 0.007)], "metal", sides=12)
		for j in (-1, 1):                     # the lugs that hold it, hung from the skin
			c = hinge + out * (arm * k + 0.017 * j)
			fixed.plate("lug", [c + [x, y, 0] for x, y in ((-0.014, -0.012), (0.014, -0.012), (0.018, 0.0), (0.022, 0.012), (-0.022, 0.012), (-0.018, 0.0))], out * 0.005, "well")

	rig, turn = Rig(1), math.radians(f["angle"])
	make = rig.add("parachute_door", None, out, hinge, 0.0, "parachute", [[0, 0], [1, turn]])
	rig.parts["parachute_door"].__dict__.update(leaf(panel, outline, way, "parachute_door", 0.016, True, rim="dark").__dict__)
	draw = Ribs(make, Upright(cast), np.ones(3))
	for z in (-arm, arm):
		draw.line("stringer", [[s, 0, z] for s in np.linspace(16.87, 17.56, 12)], 0.040)
	for s in (16.95, 17.08, 17.21):
		draw.line("rib", [[s, 0, z] for z in np.linspace(-0.215, 0.215, 13)], 0.024)
	for k in (-1, 1):                         # the goosenecks: down under the edge of the hole and up again into the lid's stringers
		path = np.array([[0.0, 0.0], [0.028, -0.052], [0.068, -0.084], [0.165, -0.084], [0.225, -0.058], [0.300, -0.044]])
		run = np.gradient(path, axis=0)
		side = np.stack([-run[:, 1], run[:, 0]], -1) / np.linalg.norm(run, axis=1)[:, None] * 0.011
		ring = np.vstack([path + side, (path - side)[::-1]])
		at = hinge + np.stack([ring[:, 0], ring[:, 1], np.full(len(ring), arm * k)], -1)
		make.slab("gooseneck", np.array([at - out * 0.005, at + out * 0.005]), "well")
		make.turned("knuckle", hinge + out * arm * k, out, [(-0.012, 0.012), (0.012, 0.012)], "metal", sides=16)
	# the box: two side walls with a flange each, and an end wall under the lid's aft edge that rides over the drum's mouth
	level = lambda s, z: skin(s, z) - 0.014
	foot, end, radius = f["foot"], f["wall"], f["radius"]
	c = np.array(f["canister"], float)
	for k in (-1, 1):
		z = 0.205 * k
		s = np.linspace(17.02, end, 8)
		ring = [[x, level(x, z), z] for x in s] + [[end, foot, z], [17.20, foot, z]]
		make.slab("side", np.array([np.array(ring) - [0, 0, 0.004], np.array(ring) + [0, 0, 0.004]]), "well")
		corner = np.array([[end + x, level(end, z) - y, z + w * k] for x, y, w in ((0.0, 0.0, 0.006), (0.085, 0.022, 0.006), (0.085, 0.07, 0.006), (0.03, 0.15, 0.006), (0.0, 0.15, 0.006))])
		make.slab("knee", np.array([corner, corner - [0, 0, 0.022 * k]]), "well")
	z = np.linspace(-0.205, 0.205, 15)
	start = math.asin((foot - c[1]) / radius)
	over = [[end, c[1] + radius * math.sin(a), c[2] + radius * math.cos(a)] for a in np.linspace(start, math.pi - start, 25)]      # over the drum, from starboard to port
	ring = np.array([[end, level(end, v), v] for v in z] + [[end, foot, 0.205]] + over + [[end, foot, -0.205]])
	make.slab("wall", np.array([ring, ring + [0.010, 0, 0]]), "well")
	mouth = end + 0.012 - c[0]
	make.turned("canister", c, CHORD, [(-0.40, radius - 0.02), (-0.38, radius), (mouth - 0.001, radius), (mouth, radius - 0.001), (mouth, radius - 0.004), (mouth - 0.001, radius - 0.005), (-0.37, radius - 0.005), (-0.385, radius - 0.02), (-0.386, 0.001)], "well", sides=40, ends=(True, False))
	for y, v in ((0.055, 0.17), (0.055, -0.17)):
		make.turned("bolt", [end + 0.010, level(end, v) - y, v], CHORD, [(0, 0.007), (0.005, 0.006)], "metal", sides=8)
	for y in (0.07, 0.10):
		make.turned("latch", [end + 0.010, foot + y, -0.188], CHORD, [(0, 0.010), (0.006, 0.010)], "dark", sides=10)
	return rig


class Upright:
	# A skin whose stiffeners hang straight down from it, not square to it
	def __init__(self, cast):
		self.own = cast

	def on(self, places):
		p, _ = self.own.on(places)
		return p, np.broadcast_to([0, 1.0, 0], p.shape)


# --- on the skin ----------------------------------------------------------------
def mast(make, f, skin, side):
	# An air data probe: a flat mast square out of the skin, and a tube on it with a hole ahead and a pointed tail
	root, tip = np.array(f["root"]), np.array(f["tip"])
	p, _ = skin
	d = unit(tip - root)
	thick = unit(np.cross(d, CHORD))
	fore = unit(-CHORD + d * (CHORD @ d))
	a = np.linspace(0, 2 * math.pi, 20, endpoint=False)
	rings = []
	for t, chord, t_ in ((-0.12, 0.034, 0.0085), (0.05, 0.032, 0.008), (0.5, 0.026, 0.0068), (0.92, 0.021, 0.006)):
		x, y = np.cos(a), np.sin(a)
		rings.append(root + (tip - root) * t + fore * (chord * x)[:, None] + thick * (t_ * np.sign(y) * np.abs(y) ** 1.25)[:, None])
	make.rings("mast", rings, "metal")
	plate = f["plate"]
	n = np.array([0, math.copysign(0.0, 1), 0]) + skin[1]
	u = unit(CHORD - n * (CHORD @ n))
	v = np.cross(n, u)
	make.plate("foot", [p + u * x * plate[0] + v * y * plate[1] for x, y in ((1, 0), (0.6, 0.8), (0, 1), (-0.6, 0.8), (-1, 0), (-0.6, -0.8), (0, -1), (0.6, -0.8))], n * 0.006, "metal")
	make.turned("head", tip, -CHORD, [(-0.052, 0.0008), (-0.036, 0.0062), (-0.018, 0.0100), (0.0, 0.0112), (0.022, 0.0100), (0.030, 0.0088), (0.031, 0.0062), (0.012, 0.0050)], "metal", sides=20, recess="dark")
	make.turned("drain", tip + d * 0.0108, d, [(-0.002, 0.0022), (0.0004, 0.0022)], "dark", sides=8)


def housing(make, f, skin, seat):
	# The sensor's housing beside the intake: a flat face with a square window in it, leaning forward, round ahead and cut off
	# by a ridge behind, whose sides run down to a foot on the skin that comes to a point aft. seat: a place's own on the skin
	face, window = np.array(f["face"], float), np.array(f["window"], float)
	foot = np.array([seat(p) for p in [*f["foot"], f["tail"]]])
	n, down = len(face), skin[1] * 0.015
	corners = np.vstack([face, foot, foot - down, face.mean(0)[None], foot.mean(0)[None] - down])
	tail, sunk, over, under = 2 * n, 2 * n + 1, 3 * n + 2, 3 * n + 3
	runs = {
		"side": [t for k in range(n - 1) for t in ([k, n + k, n + k + 1], [k, n + k + 1, k + 1])],
		"above": [[0, tail, n]], "below": [[n - 1, 2 * n - 1, tail]], "back": [[0, n - 1, tail]],
		"face": [[k, (k + 1) % n, over] for k in range(n)],
		"under": [[sunk + (k + 1) % (n + 1), sunk + k, under] for k in range(n + 1)],
	}
	placed, whole = make.place(corners), make.name("housing")
	middle = placed[[over, under]].mean(0)
	for name, faces in runs.items():
		p = placed[np.array(faces)]
		normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
		# each run is wound one way along itself: turned about as one where it looks in
		if (normal * (p.mean(1) - middle)).sum() < 0:
			faces = [t[::-1] for t in faces]
		a, b = across(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]).sum(0))
		flat = np.stack([placed @ a, placed @ b], -1)
		if name == "side":                                               # unrolled: along the edge, and down it
			flat[:n, 0] = flat[n : 2 * n, 0] = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff((face + foot[:-1]) / 2, axis=0), axis=1))])
			flat[:n, 1], flat[n : 2 * n, 1] = 0, np.linalg.norm(face - foot[:-1], axis=1)
		make.part.add(placed, faces, "skin", [[tuple(map(float, flat[k])) for k in t] for t in faces], f"{whole}.{name}", 0, name == "side")
	mesh.loft(make.part, f"{whole}.skirt", placed[[range(n, sunk), range(sunk, over)]], "skin", closed=True)
	out = unit(np.cross(window[1] - window[0], window[2] - window[0]))
	out = out * np.sign(out @ skin[1])
	c = window.mean(0)
	make.plate("frame", window + (window - c) * 0.07, out * 0.0016, "dark")
	make.plate("window", window + out * 0.0008, out * 0.002, "lens")


def lamp(make, f, skin, side, name):
	# A dome on the wing's tip: its colour ahead, white behind
	p, n = skin
	u = unit(CHORD - n * (CHORD @ n))
	v = np.cross(n, u)
	long_, wide, high = *f["half"], f["stands"]
	a = np.linspace(0, math.pi, 17)
	rings = []
	runs = (-1.0, -0.97, -0.88, -0.74, -0.56, -0.36, -0.17, 0.0, 0.03, 0.06, 0.22, 0.4, 0.58, 0.74, 0.88, 0.97, 1.0)
	for t in runs:
		w = math.sqrt(max(1 - ((t + 0.08) / (0.92 if t < -0.08 else 1.08)) ** 2, 0)) + 0.01
		arc = p + u * t * long_ + v * (np.cos(a) * wide * w)[:, None] + n * (np.sin(a) * high * w - 0.004)[:, None]
		rings.append(np.vstack([arc, p + u * t * long_ - v * wide * w * 0.9 - n * 0.012, p + u * t * long_ + v * wide * w * 0.9 - n * 0.012]))
	colour = "lamp_green" if side > 0 else "lamp_red"
	make.rings(name, rings, lambda i, j: colour if runs[i] < 0 else "dark" if runs[i] < 0.06 else "lamp_white")


def vents(body):
	# The holes in the top and the sides: each cut through the skin, dark behind, some with slats
	for name, f in FACTS["vents"].items():
		outline = np.array(f["outline"], float)
		way, _ = opened(body, f"vent.{name}", outline, f["deep"])
		if "slats" in f:
			make = Maker(body)
			a, b, c, d = outline[:4]                     # the slats run from the side a-d to the side b-c
			pitch = np.linalg.norm(b - a) / f["slats"]
			for t in (np.arange(f["slats"]) + 0.5) / f["slats"]:
				p, q = a + (d - a) * t, b + (c - b) * t
				run = unit(q - p)
				over = np.cross(run, way)
				m, half = (p + q) / 2 - way * 0.009, np.linalg.norm(q - p) / 2 + 0.002
				lean = unit(way * 0.35 + over)      # nearly shut: a thin dark gap shows between two
				make.block("slat", m, run * half, lean * pitch * 0.48, np.cross(run, lean) * 0.0022, "slat", 0.0008)


def lights(body):
	# The formation strips beside the nose, and the windows flush with the skin
	for f in FACTS["strips"]:
		a, b = np.array(f["line"], float)
		d = unit(b - a)
		for side in (-1, 1):
			flip = np.array([1, 1, side])
			_, n = stands(body, (a + b) / 2 * flip)
			up = unit(np.cross(n * flip, d))
			box = lambda w, l: np.array([a - d * l - up * w, b + d * l - up * w, b + d * l + up * w, a - d * l + up * w]) * flip
			inlaid(body, [box(f["half"], 0.0)], ["strip"])
	for f in FACTS["windows"]:
		for side in (-1, 1):
			inlaid(body, [np.array(f["outline"], float) * [1, 1, side]], [f["finish"]])
	# the pane that looks aft over the back, let into the top of the hump behind the lid
	(fore, narrow), (aft, wide) = shape.FACTS["hump"]["window"]
	crest = shape.curved(shape.FACTS["hump"]["crest"])
	pane = np.array([[fore, crest(fore), -narrow], [fore, crest(fore), narrow], [aft, crest(aft), wide], [aft, crest(aft), -wide]], float)
	inlaid(body, [pane], ["glass_red"])


def build(body):
	# Everything the skin carries, on the body once the wells and bays are cut: (the rigs of what moves)
	lights(body)
	vents(body)
	rigs = [probe(body), parachute(body)]
	for side in (-1, 1):
		flip = np.array([1, 1, side])
		make = Maker(body, side)
		for name, place, draw in (("data", FACTS["data"]["root"], mast), ("housing", FACTS["housing"]["middle"], housing)):
			p, n = stands(body, np.array(place) * flip)
			draw(make, FACTS[name], (p * flip, n * flip), *([lambda place, flip=flip: stands(body, np.asarray(place) * flip)[0] * flip] if draw is housing else [side]))
		for name, way in (("lamp", 1), ("lamp_lower", -1)):
			p, n = face(body, np.array(FACTS["lamp"]["middle"]) * flip, way)
			lamp(make, FACTS["lamp"], (p * flip, n * flip), side, name)
	return rigs


def face(body, place, way):
	# (the place on the wing's upper face, way 1, or its lower, -1, over or under a point, its normal)
	near, _ = stretch(body, place - [0.3, 0.2, 0.3], place + [0.3, 0.2, 0.3])
	own, _ = mesh.chosen(near, lambda middle, normal: normal[:, 2] * way > 0.5)
	p, n = Cast(own, [0, -1.0 * way, 0]).on([place])
	return p[0], n[0]
