# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The arresting hook in its fairing between the engines: the slot, the two long doors under it, the panel ahead of them
# which two arms carry forward, the banded shank and its damper. Drawn stowed. Places are in the facts' frame. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
from gear import OUT, Rig, bar, ram, unit
from aft import END
from shapes import Maker, turning
from wells import UP, Cast, Ribs, bitten, leaf, lipped, opening, skinned, stretch, tray

FACTS = shape.FACTS["hook"]
FIRST = 0.30          # the part of the drive in which the doors open; the shank comes down after


def line(points):
	p = np.array(points, float)
	return lambda s: float(np.interp(s, p[:, 0], p[:, 1]))


def plan(points, side=1):
	return np.array([[s, 0.0, z * side] for s, z in points])


def build(body):
	f = FACTS
	fore = f["door"]
	front = plan([*fore, *[(s, -z) for s, z in fore[-2:0:-1]]])
	near, far = stretch(body, [14.0, -0.75, -0.35], [16.3, 0.06, 0.35])
	under = skinned(body, [14.0, -0.75, -0.35], [16.4, 0.12, 0.35])
	(s0, z0), (s1, z1) = fore[-2:]                              # the long doors begin where the panel ends
	z = FACTS["leaves"]["out"]
	lead, tail_ = [[s1, z1], [s0 + (s1 - s0) * (z - z0) / (z1 - z0), z]], FACTS["leaves"]["aft"]
	low = lambda q: q[:, 1] < 0.03
	# the wall that shuts the body's own end, inside the fairing: none of it across the box, where the hook lies, nor cut with the doors
	top, wall = line(FACTS["room"]["roof"])(END), 0.135
	_, near = bitten(near, [[END, -0.45, -wall], [END, -0.45, wall], [END, top, wall], [END, top, -wall]], np.array([1.0, 0, 0]), lambda q: abs(q[:, 0] - END) < 0.004, away=2)
	panel, near = bitten(near, front, UP, low, away=0.2)
	leaves = {}
	for side, sign in (("left", -1), ("right", 1)):
		leaves[side], near = bitten(near, plan([*lead, *tail_[::-1]], sign), UP, low, away=0.2)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, [panel, *leaves.values()], "hook", UP, deep=0.012)
	rig = Rig(1)
	shank(rig)
	fore_door(rig, panel, front)
	rigs = [rig]
	for side, sign in (("left", -1), ("right", 1)):
		rigs.append(door(leaves[side], side, sign, lead, tail_, under))
	slot(body, under)
	return rigs


def slot(body, under):
	# The box the hook lies in: wide over the front panel, narrow between the long doors, its frames and pipes
	r = FACTS["room"]
	roof, half = line(r["roof"]), r["half"]
	sections = []
	for s in np.unique(np.concatenate([[14.215, 14.545, 14.60], np.arange(14.215, 16.13, 0.10), [16.13]]).round(5)):
		w, rim = (0.146, 0.156) if s < 14.55 else (half, 0.135)
		b, t = under(s, rim) + 0.0105, roof(s)
		sections.append([[s, b, -rim], [s, b + 0.007, -w], [s, t - 0.025, -w], [s, t, -w + 0.025], [s, t, w - 0.025], [s, t - 0.025, w], [s, b + 0.007, w], [s, b, rim]])
	tray(body, "hook.slot", sections, "green", 1)
	make = Maker(body)
	for s in np.arange(14.72, 15.90, 0.22):
		t, b = roof(s), under(s, 0.1) + 0.035
		slope = unit([0.36, 0.13, 0])
		make.block("frame", [s, t - 0.010, 0], slope * 0.007, [0, 0.014, 0], [0, 0, half - 0.004], "green", 0.002)
		for z in (-1, 1):
			make.block("frame", [s, (t + b) / 2, z * (half - 0.008)], [0.007, 0, 0], [0, (t - b) / 2, 0], [0, 0, 0.010], "green", 0.002)
	for z, drop, radius, wear in ((0.102, 0.045, 0.007, "metal"), (0.102, 0.075, 0.006, "yellow"), (0.102, 0.100, 0.006, "metal")):
		make.tube("run", [[s, roof(s) - drop, z] for s in np.linspace(14.62, 15.95, 14)], radius, wear, sides=8)
	p = np.array(FACTS["pivot"] + [0.0])
	for z in (-1, 1):          # the pivot's cheeks and the arms' brackets
		make.plate("cheek", [p + np.array(q) for q in ((-0.085, 0.215, 0), (0.085, 0.215, 0), (0.055, 0.0, 0), (0.030, -0.036, 0), (-0.030, -0.036, 0), (-0.055, 0.0, 0))] + OUT * z * 0.118, OUT * 0.018, "metal")
		make.turned("nut", p + OUT * z * 0.126, OUT * z, [(0, 0.036), (0.008, 0.036), (0.012, 0.028)], "metal", sides=18, ends=(False, True))
	make.turned("pivot", p - OUT * 0.136, OUT, [(0, 0.021), (0.272, 0.021)], "chrome", sides=20)
	d = FACTS["damper"]["root"]
	make.block("damper.lug", np.array(d) + [0.02, 0.035, 0], [0.030, 0, 0], [0, 0.040, 0], [0, 0, 0.012], "metal", 0.01)


def shank(rig):
	f = FACTS
	pivot = np.array(f["pivot"] + [0.0])
	rise, fall = math.radians(f["stowed"]), math.radians(f["lowered"])
	run = np.array([math.cos(rise), math.sin(rise), 0.0])
	tall = np.array([-run[1], run[0], 0.0])                # up out of the shank as it lies stowed: forward when it hangs
	turn = opening(OUT, pivot, rise + fall, pivot + run)
	make = rig.add("hook", None, OUT, pivot, 0.0, "hook", [[0, 0], [FIRST, 0], [FIRST + 0.12, turn * 0.10], [0.88, turn * 0.90], [1, turn]])
	at = lambda t, y=0.0, z=0.0: pivot + run * t + tall * y + OUT * z
	w, h = f["shank"]
	c = 0.010
	ring = lambda t, k=1.0, m=1.0: [at(t, y * m, z * k) for z, y in ((-w + c, -h), (w - c, -h), (w, -h + c), (w, h - c), (w - c, h), (-w + c, h), (-w, h - c), (-w, -h + c))]
	# the head on its pivot, dark, to the fork
	make.turned("eye", pivot - OUT * 0.076, OUT, [(0, 0.036), (0.006, 0.042), (0.146, 0.042), (0.152, 0.036)], "seal", sides=26)
	make.rings("root", [ring(0.02, 0.92, 0.62), ring(0.10, 0.80, 0.78), ring(0.24, 0.80, 0.80), ring(0.30, 0.88, 0.86)], "seal", smooth=False)
	make.rings("collar", [ring(0.235, 1.0, 0.95), ring(0.245, 1.04, 1.0), ring(0.315, 1.04, 1.0), ring(0.325, 1.0, 0.95)], "leg", smooth=False)
	# a swivel: a block with an upright pin between two cheeks, the shank free to swing a little sideways under it
	make.rings("block", [ring(0.32, 0.45, 0.80), ring(0.44, 0.45, 0.80)], "seal", smooth=False)
	for z in (-1, 1):
		side = [at(t, y, z * w * 0.88) for t, y in ((0.36, -0.042), (0.40, -0.058), (0.56, -0.058), (0.64, -0.040), (0.64, 0.040), (0.56, 0.058), (0.40, 0.058), (0.36, 0.042))]
		make.plate("cheek", side, OUT * 0.018, "leg")
		make.turned("cheek.boss", at(0.485, 0, z * (w * 0.88 + 0.008)), OUT * z, [(0, 0.034), (0.005, 0.034), (0.008, 0.025), (0.013, 0.025), (0.013, 0.012)], "leg", sides=20)
	make.turned("cross", at(0.485, 0, -w * 0.88 - 0.025), OUT, [(0, 0.012), (w * 1.76 + 0.050, 0.012)], "chrome", sides=14)
	make.rings("tongue", [ring(0.46, 0.52, 0.55), ring(0.52, 0.55, 0.70), ring(0.62, 0.62, 0.86), ring(0.70, 0.95, 0.96)], "leg", smooth=False)
	for t in (0.60, 0.655):
		for y in (-1, 1):
			make.turned("bolt", at(t, y * 0.024, -w * 0.88 - 0.016), OUT, [(0, 0.007), (w * 1.76 + 0.032, 0.007)], "metal", sides=6)
	# the shank and its bands
	edges, tones = [0.69], []
	for a, b in f["bands"]:
		edges += [a, b]
		tones += ["black", "white"]
	edges.append(f["end"] - 0.195)
	tones.append("black")
	size = np.interp(edges, [0.69, 0.80, 1.6], [1.0, 1.0, 0.92])
	make.rings("shank", [ring(t, k, k) for t, k in zip(edges, size)], lambda i, j: tones[min(i, len(tones) - 1)], smooth=False)
	# the claw: a white shoe, and under it (ahead of it as it hangs) the dark beak that catches the wire
	e = f["end"]
	shoe = []
	for t, k, y0, y1 in ((e - 0.205, 0.96, -h * 0.95, h * 0.95), (e - 0.170, 1.05, -h * 1.0, h * 1.10), (e - 0.10, 1.10, -h * 0.90, h * 1.30), (e - 0.045, 1.08, -h * 0.62, h * 1.30), (e - 0.012, 1.0, -h * 0.35, h * 1.15), (e, 0.86, -h * 0.05, h * 0.90)):
		q, m = w * k, 0.012
		shoe.append([at(t, y, z) for z, y in ((-q + m, y0), (q - m, y0), (q, y0 + m), (q, y1 - m), (q - m, y1), (-q + m, y1), (-q, y1 - m), (-q, y0 + m))])
	make.rings("shoe", shoe, "white", smooth=False)
	beak = [(e - 0.130, -h * 0.70), (e - 0.118, -h * 1.02), (e - 0.080, -h * 1.48), (e - 0.040, -h * 1.62), (e - 0.016, -h * 1.45), (e - 0.006, -h * 0.6), (e - 0.03, -h * 0.1), (e - 0.07, -h * 0.6)]
	rows = []
	for z in (-0.92, -0.80, 0.80, 0.92):
		k = 1.0 if abs(z) < 0.9 else 0.86
		middle = np.mean(beak, 0)
		rows.append([at(*(middle + (np.array(q) - middle) * k), z * w) for q in beak])
	make.rings("beak", rows, "seal", smooth=False)
	for t in (1.42, 1.505):         # two plates standing off its back, which the photo shows end on
		make.block("plate", at(t, h * 0.92 + 0.020, 0), run * 0.010, tall * 0.026, OUT * w * 0.75, "white", 0.003)
	make.tube("rod", [at(1.35, h + 0.004, 0), at(1.42, h + 0.014, 0), at(1.46, h + 0.014, 0), at(1.505, h + 0.012, 0)], 0.008, "metal", sides=10)
	# its damper, from the slot's roof to a lug on the shank's port side
	d = f["damper"]
	root, side_ = np.array(d["root"], float), d["root"][2]
	lug = at(d["lug"], h * 0.30, side_)
	make.turned("damper.pin", at(d["lug"], h * 0.30, side_ - 0.017), OUT, [(0, 0.011), (0.075, 0.011)], "chrome", sides=12)
	moments = [0, FIRST, *np.linspace(FIRST + 0.03, 1, 18)]
	angle = lambda u: float(np.interp(u, [0, FIRST, FIRST + 0.12, 0.88, 1], [0, 0, turn * 0.10, turn * 0.90, turn]))
	def moved(p, u):
		m = turning(OUT, angle(u), pivot)
		return m[0] @ p + m[1]
	ram(rig, "hook_damper", OUT, root, lug, moved, "hook", moments, 0.016)


def fore_door(rig, panel, outline):
	# The panel ahead of the long doors: two arms swing it forward and down, and it turns back on their ends
	s = FACTS["swing"]
	pivot, lug = np.array(FACTS["pivot"] + [0.0]), np.array(s["lug"] + [0.0])
	whole = opening(OUT, lug, math.radians(s["turn"]), lug + [0.3, 0, 0])            # its aft end goes down
	c0, c1 = (np.array(p + [0.0]) for p in s["to"])
	r, _ = turning(OUT, whole, c0)
	goal = c1 + r @ (lug - c0)
	swing = math.atan2(np.cross(lug - pivot, goal - pivot) @ OUT, (lug - pivot) @ (goal - pivot))
	arms = rig.add("door_hook_arm", None, OUT, pivot, 0.0, "hook", [[0, 0], [FIRST, swing], [1, swing]])
	make = rig.add("door_hook_fore", "door_hook_arm", OUT, lug, 0.0, "hook", [[0, 0], [FIRST, whole - swing], [1, whole - swing]])
	rig.parts["door_hook_fore"].__dict__.update(leaf(panel, outline, UP, "hook.fore").__dict__)
	own = rig.parts["door_hook_fore"]
	own.finishes = ["green" if w == "well" else w for w in own.finishes]
	draw = Ribs(make, Cast(panel, UP), np.array([1, 1, 1]))
	for z in (-0.105, 0.105):
		draw.line("stringer", [[x, 0, z] for x in np.linspace(14.31, 14.52, 6)], 0.005)
	for x in (14.30, 14.42, 14.52):
		draw.line("rib", [[x, 0, z] for z in np.linspace(-0.10, 0.10, 6)], 0.005)
	for z in (-1, 1):
		o = OUT * z * s["out"]
		bar(arms, "arm", [pivot + o, pivot + (lug - pivot) * 0.5 + o + [0, 0.014, 0], lug + o], 0.007, 0.017, "metal")
		arms.turned("arm.eye", pivot + o - OUT * 0.008, OUT, [(0, 0.036), (0.016, 0.036)], "metal", sides=22)
		arms.turned("arm.pin", lug + o - OUT * 0.018, OUT, [(0, 0.009), (0.036, 0.009)], "chrome", sides=12)
		foot, _ = draw.cast([[lug[0] - 0.105, 0, z * 0.083], [lug[0] - 0.020, 0, z * 0.083]])
		make.plate("lug", [foot[0] + [0, 0.012, 0], foot[1] + [0, 0.012, 0], lug + OUT * z * 0.083 + [0.014, 0.0, 0], lug + OUT * z * 0.083 + [0.004, 0.013, 0], lug + OUT * z * 0.083 + [-0.014, 0.012, 0]], OUT * 0.008, "well")


def door(panel, side, sign, lead, tail_, under):
	# One of the two long doors, hinged along the fairing's corner
	f, rig, flip = FACTS["leaves"], Rig(sign), np.array([1, 1, sign])
	(s0, z0), (s1, z1) = lead[1], tail_[1]
	near, far = np.array([s0, under(s0, z0) - 0.008, z0]), np.array([s1, under(s1, z1) - 0.008, z1])      # its pins just proud of the skin, whose edge bends a little
	way = unit(far - near)
	name = f"door_hook_{side}"
	turn = opening(way, near, math.radians(f["angle"]), near + way * 0.7 - OUT * 0.12)
	make = rig.add(name, None, way, near, 0.0, "hook", [[0, 0], [FIRST, turn], [1, turn]])
	outline = plan([*lead, *tail_[::-1]], sign)
	rig.parts[name].__dict__.update(leaf(panel, outline, UP, f"hook.leaf.{side}", 0.010).__dict__)
	own = rig.parts[name]
	own.finishes = ["green" if w == "well" else w for w in own.finishes]
	draw = Ribs(make, Cast(panel, UP), flip)
	for s in np.arange(14.78, 16.03, 0.155):
		draw.line("rib", [[s, 0, z] for z in np.linspace(0.018, 0.112, 5)], 0.010, 0.008)
	draw.line("stringer", [[s, 0, 0.016] for s in np.linspace(14.74, 16.02, 16)], 0.010, 0.008)
	for s in (14.86, 15.17, 15.48, 15.79):
		make.turned("hinge", near + way * (s - near[0]) / way[0] + [0, 0.010, -0.004], way, [(-0.030, 0.007), (0.030, 0.007)], "metal", sides=10)
	return rig
