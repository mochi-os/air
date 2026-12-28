# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The refuelling probe on the nose's starboard side: its bay, the long and the short door over it, and the cranked arm that
# swings out of it. Drawn stowed. Places are in the facts' frame. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
from gear import Rig, ram, times, unit
from shapes import Maker, turning
from wells import LIP, Cast, Ribs, bitten, leaf, lipped, stretch, tray

FACTS = shape.FACTS["probe"]
OUTWARD = unit(FACTS["way"])
WAY = -OUTWARD
FIRST = 0.30           # the part of the drive in which the doors open; the arm follows


def edges():
	# The opening's upper and lower edges, each a run of places from its fore end to its aft one
	long, short, split = (np.array(FACTS[k], float) for k in ("long", "short", "split"))
	return np.array([short[1], short[0], long[0], long[1], long[2]]), np.array([short[1], short[2], split[0], long[3], long[2]])


def on(run, s):
	return np.array([s, *(np.interp(s, run[:, 0], run[:, k]) for k in (1, 2))])


def build(body):
	long, short, split = (np.array(FACTS[k], float) for k in ("long", "short", "split"))
	room = lambda q: (q[:, 2] > 0.35) & (q[:, 1] > 0.08)
	near, far = stretch(body, [2.0, 0.0, 0.3], [4.4, 0.6, 1.0])
	big = np.vstack([long, split])
	small = np.vstack([long[:1], split[::-1], short[::-1]])
	one, near = bitten(near, big, WAY, room)
	two, near = bitten(near, small, WAY, room)
	body.__dict__.update(mesh.joining(far, mesh.stitched(mesh.cleaned(near))).__dict__)
	lipped(body, [one, two], "probe", WAY, deep=0.010)
	high, low = edges()
	rig = Rig(1)
	bay(Maker(body), body, high, low)
	arm(rig, body, high, low)
	door(rig, one, "door_probe_aft", big, (long[0], long[1]), FACTS["open"]["long"], low, (2.80, 4.10))
	door(rig, two, "door_probe_fore", small, (short[0], long[0]), FACTS["open"]["short"], low, (2.32, 2.60))
	return [rig]


def deep(s):
	return float(np.interp(s, *np.array(FACTS["room"]["deep"], float).T))


def corner(s):
	# The trough's inner upper corner, the nearest it comes to the cockpit: (up, out)
	return (on(edges()[0], s) + WAY * deep(s))[1:]


def bay(make, body, high, low):
	sections = []
	first, last = high[0, 0] + 0.006, high[-1, 0] - 0.006
	for s in np.unique(np.concatenate([[first, last], high[1:-1, 0], low[1:-1, 0], np.arange(first + 0.09, last, 0.11), [2.55, 2.95]]).round(5)):
		u, v, d = on(high, s), on(low, s), deep(s)
		over = unit(u - v) if np.linalg.norm(u - v) > 1e-6 else np.zeros(3)
		sections.append([u + WAY * 0.008 + over * 0.004, u + WAY * (d - 0.02), u + WAY * d - over * 0.02 * min(1, np.linalg.norm(u - v) / 0.1), v + WAY * d + over * 0.02 * min(1, np.linalg.norm(u - v) / 0.1), v + WAY * (d - 0.02), v + WAY * 0.008 - over * 0.004])
	tray(body, "probe.bay", sections, "well", 1)
	for s in np.arange(2.50, 4.12, 0.23):
		u, v, d = on(high, s), on(low, s), deep(s)
		o = unit(u - v)
		m = (u + v) / 2
		half = np.linalg.norm(u - v) / 2
		make.block("frame", m + WAY * (d - 0.007), [0.006, 0, 0], o * (half - 0.004), WAY * 0.008, "well", 0.002)
		for k in (-1, 1):
			make.block("frame", m + o * k * (half - 0.006) + WAY * (d + 0.03) / 2, [0.006, 0, 0], WAY * (d / 2 - 0.026), o * 0.007, "well", 0.002)
	for k, r, wear in ((0.86, 0.008, "metal"), (0.70, 0.006, "yellow")):
		line = []
		for s in np.linspace(2.62, 4.10, 16):
			u, v = on(high, s), on(low, s)
			line.append((u + v) / 2 - unit(u - v) * np.linalg.norm(u - v) / 2 * k + WAY * (deep(s) - 0.022))
		make.tube("run", line, r, wear, sides=8)


def arm(rig, body, high, low):
	f = FACTS["arm"]
	place = lambda s, d: (on(high, s) + on(low, s)) / 2 + WAY * d
	pivot, elbow = place(f["pivot"], f["deep"]), place(f["elbow"], f["deep"])
	run = unit(elbow - pivot)
	axis = unit(np.cross(run, OUTWARD))
	angle = math.radians(f["turn"])
	if (turning(axis, angle, pivot)[0] @ run) @ OUTWARD < 0:
		axis = -axis
	share = lambda u: float(np.interp(u, [0, FIRST, FIRST + 0.12, 0.90, 1], [0, 0, 0.07, 0.94, 1]))
	moments = [0, FIRST, FIRST + 0.12, *np.linspace(FIRST + 0.18, 0.84, 9), 0.90, 1]
	make = rig.add("probe", None, axis, pivot, 0.0, "probe", [[u, angle * share(u)] for u in (0, FIRST, FIRST + 0.12, 0.90, 1)])
	out = turning(axis, angle, pivot)[0]
	ahead = out.T @ unit([-1.0, 0.035, 0.0])                    # the head points along the flight when it is out
	r, tip = f["radius"], elbow + ahead * f["head"]
	bend = [pivot + run * 0.09, pivot + run * 0.13, elbow - run * 0.115, elbow - run * 0.055, elbow - run * 0.018 + ahead * 0.010, elbow + ahead * 0.045, elbow + ahead * 0.080]
	make.tube("probe.arm", bend, [r * 1.05, r, r * 0.92, r * 0.92, r * 0.92, r * 0.92, r * 0.92], "leg", sides=24)
	for t in (0.30, 0.62):
		make.turned("probe.band", pivot + run * (np.linalg.norm(elbow - pivot) * t), run, [(-0.014, r * 1.0), (-0.012, r * 1.09), (0.012, r * 1.09), (0.014, r * 1.0)], "metal", sides=24, ends=(False, False))
	make.turned("probe.nose", tip, -ahead, [(0, 0.006), (0.03, 0.017), (0.055, 0.024), (0.062, 0.0255), (0.066, 0.029), (0.092, 0.030)], "chrome", sides=24, ends=(True, False))
	make.turned("probe.head", tip, -ahead, [(0.092, 0.030), (0.094, 0.034), (0.17, 0.036), (0.172, 0.038), (f["head"] - 0.10, 0.038), (f["head"] - 0.075, 0.034)], "metal", sides=24, ends=(False, True))
	make.turned("probe.ring", tip, -ahead, [(0.300, 0.038), (0.302, 0.041), (0.322, 0.041), (0.324, 0.038)], "chrome", sides=24, ends=(False, False))
	side = np.cross(axis, run)
	make.turned("probe.hub", pivot - axis * 0.048, axis, [(0, 0.046), (0.006, 0.052), (0.090, 0.052), (0.096, 0.046)], "leg", sides=26)
	make.rings("probe.root", [[pivot + run * t + axis * x * w + side * y * h for x, y in ((1, 0.6), (0.6, 1), (-0.6, 1), (-1, 0.6), (-1, -0.6), (-0.6, -1), (0.6, -1), (1, -0.6))] for t, w, h in ((0.02, 0.044, 0.044), (0.10, 0.040, 0.042), (0.145, 0.037, 0.038))], "leg", smooth=False)
	# the ram that swings it, from the bay's floor to a lug on the arm
	j = FACTS["jack"]
	lug = pivot + run * (f["pivot"] - j["lug"]) / -run[0] + WAY * 0.0 - side * np.sign(side @ OUTWARD) * (r + 0.026)      # its eye clear of the arm
	root = place(j["root"][0], j["root"][1])
	root = root - axis * ((root - lug) @ axis)                  # in the lug's own plane
	def moved(p, u):
		m = turning(axis, angle * share(u), pivot)
		return m[0] @ p + m[1]
	make_ = Maker(body)
	for k in (-1, 1):
		o = axis * k * 0.021
		make_.plate("probe.mount", [root + o + run * a + WAY * b for a, b in ((-0.030, 0.030), (0.030, 0.030), (0.014, -0.016), (-0.014, -0.016))], axis * 0.006, "well")
	make_.turned("probe.mount.pin", root - axis * 0.028, axis, [(0, 0.008), (0.056, 0.008)], "chrome", sides=12)
	ram(rig, "probe_ram", axis, root, lug, moved, "probe", moments, 0.018, reach=0.035)
	for k in (-1, 1):
		o = axis * k * 0.022
		make.plate("probe.lug", [lug + o + run * a - side * np.sign(side @ OUTWARD) * b for a, b in ((-0.045, -0.020), (0.045, -0.020), (0.018, 0.018), (-0.018, 0.018))], axis * 0.008, "leg")
	make.turned("probe.lug.pin", lug - axis * 0.030, axis, [(0, 0.009), (0.060, 0.009)], "chrome", sides=12)


def door(rig, panel, name, outline, hinge, angle, low, ends):
	a, b = (np.array(p, float) for p in hinge)
	cast = Cast(panel, WAY)
	run = cast.on([on(edges()[0], s) for s in np.linspace(a[0] + 0.01, b[0] - 0.01, 30)])[0]
	proud = max((run - a - np.outer((run - a) @ unit(b - a), unit(b - a))) @ OUTWARD) + 0.002      # as far out as the bowed edge stands
	a, b = a + OUTWARD * max(proud, 0.0), b + OUTWARD * max(proud, 0.0)
	way = unit(b - a)
	free = on(low, (a[0] + b[0]) / 2)
	turn = max((1, -1), key=lambda k: (turning(way, math.radians(angle) * k, a)[0] @ (free - a))[1]) * math.radians(angle)
	make = rig.add(name, None, way, a, 0.0, "probe", [[0, 0], [FIRST, turn], [1, turn]])
	rig.parts[name].__dict__.update(leaf(panel, outline, WAY, name, 0.012).__dict__)
	draw = Ribs(make, cast, np.array([1, 1, 1]))
	high, _ = edges()
	s0, s1 = ends
	across = lambda s, t: on(high, s) + (on(low, s) - on(high, s)) * t
	for t in (0.14, 0.86):
		draw.line("stringer", [across(s, t) for s in np.linspace(s0, s1, 12)], 0.012, 0.009)
	for s in np.linspace(s0, s1, max(2, int(round((s1 - s0) / 0.21)) + 1)):
		draw.line("rib", [across(s, t) for t in np.linspace(0.14, 0.86, 6)], 0.012, 0.009)
	for s in np.linspace(s0 + 0.06, s1 - 0.06, max(2, int(round((s1 - s0) / 0.45)) + 1)):
		c = a + way * (s - a[0]) / way[0] + WAY * 0.012
		make.turned("hinge", c, way, [(-0.028, 0.0075), (0.028, 0.0075)], "metal", sides=10)
