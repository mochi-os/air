# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What a load hangs from under the wings: at each station a pylon, the launcher
# an air to air missile rides on and the rack an anti-ship missile hangs from;
# and the radar reflector under the belly. Each is a node of its own, hidden until
# the loadout shows it. The hangers are the J-15T's (tools/j15t/stores.py), moved to
# this wing. Drawn starboard and turned about for port.
import math

import numpy as np

import surfaces
from airframe import FACTS
from mesh import Part
from shapes import Maker

F = FACTS["pylons"]
PYLON, LAUNCHER, RACK = F["pylon"], F["launcher"], F["rack"]
AFT, UP, OUT = np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])


def under(s, y):
	# The wing's lower surface
	middle, half = surfaces.height(s, y)
	return float(middle - half)


def stations():
	# (its number, the side it is on, where it stands out along the wing, how far its parts stand from where they are drawn, the node it rides on)
	for f in F["stations"].values():
		ahead = f["nose"] - PYLON["nose"]
		middle = (PYLON["nose"] + PYLON["tail"]) / 2
		up = under(middle + ahead, f["side"]) - f["deep"] - crown(middle)
		for side, number in ((1, f["numbers"][1]), (-1, f["numbers"][0])):
			yield number, side, f["side"], np.array([ahead, up, 0.0]), f"wing_{'right' if side > 0 else 'left'}" if f["side"] > surfaces.FOLD else None


def axis(s):
	# The height of the round's own axis under the outer pylon
	return F["axis"][1] + F["slope"] * (s - F["axis"][0])


def crown(s):
	# The pylon's foot, on the launcher's back
	return axis(s) + float(np.interp(s, *zip(*LAUNCHER["back"][2:4])))


def pylon(make, z, shift):
	# A blade: a round nose leaning ahead as it comes down, flat sides, a short wedge aft, from inside the wing down to the launcher
	a, b, half, long_ = PYLON["nose"], PYLON["tail"], PYLON["half"], PYLON["round"]
	nose = [(long_ * (1 - math.cos(v)), 0.03 + 0.97 * math.sin(v) ** 0.9) for v in np.linspace(0, math.pi / 2, 14)]
	outline = nose + [(u, 1.0) for u in np.linspace(long_, b - a - PYLON["wedge"], 5)[1:]] + [(b - a - 0.002, 0.30), (b - a, 0.24)]
	rings = []
	for t in (0.0, 0.12, 0.35, 0.65, 0.975, 1.0):
		ring = []
		for way, side in ((1, outline), (-1, outline[::-1])):
			for u, w in side:
				s = a + u + PYLON["lean"] * (1 - t) * max(1 - u / 0.6, 0)
				top = under(s + shift[0], z) + 0.022 - shift[1]
				ring.append([s + shift[0], top + (crown(s) - 0.003 - top) * t + shift[1], z + way * half * w * (0.95 if t == 1.0 else 1.0)])
		rings.append(ring)
	make.rings("pylon", rings, "skin")


def box(s, half, low, top, r, z):
	# One section of the launcher: a box, its corners rounded
	r = min(r, half * 0.9, (top - low) / 2 * 0.9)
	out = []
	for cy, cz, start in ((top - r, half - r, 0), (top - r, r - half, 1), (low + r, r - half, 2), (low + r, half - r, 3)):
		out += [[s, cy + r * math.sin(v), z + cz + r * math.cos(v)] for v in (start + np.linspace(0, 1, 5)) * math.pi / 2]
	return out


def launcher(make, z, shift):
	# A long flat sided box, its chin low and ahead, its back broken twice at each end; what holds the round shows along its foot
	half, under, back = LAUNCHER["half"], LAUNCHER["under"], LAUNCHER["back"]
	a, b = under[0][0], under[-1][0]
	move = lambda p: np.asarray(p, float) + shift
	low, high = (lambda s, line=line: axis(s) + float(np.interp(s, *zip(*line))) for line in (under, back))
	corners = {s for line in (under, back) for s, _ in line}
	stations = sorted({round(float(s), 4) for s in [*corners, *np.linspace(a, a + LAUNCHER["narrows"], 7), *np.linspace(a + LAUNCHER["narrows"], b - 0.3, 6)]})
	rings = []
	for s in stations:
		t, u = min((s - a) / LAUNCHER["narrows"], 1), min((b - s) / 0.09, 1)
		rings.append(move(box(s, half * (0.26 + 0.74 * (1 - (1 - t) ** 2) ** 0.75) * (0.86 + 0.14 * u), low(s), high(s), 0.007, z)))
	make.rings("launcher", rings, "skin")
	for s in LAUNCHER["bolts"]:      # the pylon's two lugs, each let into the launcher's side by a round ended notch, and its bolt
		for way in (1, -1):
			def tongue(r, foot):
				turn = [[s + r * math.cos(v), high(s) - 0.043 - r * math.sin(v), z + way * half] for v in np.linspace(0, math.pi, 17)]
				return move([[s + r, high(s) + foot, z + way * half], *turn, [s - r, high(s) + foot, z + way * half]])
			make.plate("launcher.notch", tongue(0.044, 0.001), OUT * 0.002, "dark")
			make.plate("launcher.lug", tongue(0.039, 0.004), OUT * 0.005, "skin")
			at = move([s, high(s) - 0.043, z + way * half])
			make.turned("launcher.bolt", at, OUT * way, [(0.002, 0.021), (0.006, 0.021), (0.007, 0.018), (0.0072, 0.012), (0.011, 0.011)], "strut", sides=20, ends=(False, True))
	for s in LAUNCHER["hooks"]:      # the two hooks the round hangs from, in their windows
		foot = low(s)
		for way in (1, -1):
			wall = z + way * half
			window = [[s - 0.034, foot, wall], [s - 0.034, foot + 0.038, wall], [s - 0.020, foot + 0.052, wall], [s + 0.024, foot + 0.052, wall], [s + 0.040, foot + 0.034, wall], [s + 0.040, foot, wall]]
			make.plate("launcher.window", move(window), OUT * 0.002, "dark")
			make.block("launcher.sear", move([s - 0.012, foot + 0.024, wall]), AFT * 0.015, UP * 0.013, OUT * 0.004, "strut", chamfer=0.003)
			make.turned("launcher.pin", move([s + 0.020, foot + 0.028, wall]), OUT * way, [(0, 0.007), (0.005, 0.007), (0.006, 0.005)], "bare", sides=12, ends=(False, True))
		make.block("launcher.hook", move([s, foot - 0.004, z]), AFT * 0.062, UP * 0.010, OUT * 0.034, "black", chamfer=0.004)
	s = LAUNCHER["snubber"]
	make.block("launcher.snubber", move([s, low(s) - 0.003, z]), AFT * 0.032, UP * 0.009, OUT * 0.040, "black", chamfer=0.004)
	s = LAUNCHER["foot"]
	make.block("launcher.foot", move([s, low(s) - 0.002, z]), AFT * 0.070, UP * 0.009, OUT * 0.046, "strut", chamfer=0.006)


def rack(make, z, shift):
	# The ejector under a bare pylon: its body, two pairs of arms with their pads, the hooks between
	s0, long_, half, deep = RACK["middle"], RACK["length"] / 2, RACK["half"], RACK["deep"]
	move = lambda p: np.asarray(p, float) + shift
	rows = []
	for s in np.linspace(s0 - long_, s0 + long_, 9):
		t = min((long_ - abs(s - s0)) / 0.10, 1)
		rows.append(move(box(s, half * (0.7 + 0.3 * t), crown(s) - deep * (0.45 + 0.55 * t), crown(s) + 0.01, 0.010, z)))
	make.rings("rack", rows, "black")
	for d in (-RACK["arms"], RACK["arms"]):
		s = s0 + d
		h = crown(s) - deep * 0.5
		for way in (1, -1):
			root, end = [s, h, z + way * half * 0.7], [s, h - 0.022, z + way * RACK["reach"]]
			make.tube("rack.arm", [move(root), move([s, h + 0.002, z + way * RACK["reach"] * 0.7]), move(end)], [0.020, 0.016, 0.013], "black", sides=10)
			make.tube("rack.screw", [move([s, h + 0.012, z + way * (RACK["reach"] + 0.004)]), move([s, h - 0.052, z + way * (RACK["reach"] - 0.010)])], 0.007, "bare", sides=10)
			make.turned("rack.pad", move([s, h - 0.050, z + way * (RACK["reach"] - 0.010)]), -UP - OUT * way * 0.45, [(-0.008, 0.012), (0, 0.021), (0.007, 0.021)], "black", sides=16)
	for d in (-RACK["hooks"], RACK["hooks"]):
		s = s0 + d
		make.plate("rack.hook", [move([s + x, crown(s) - deep + y, z]) for x, y in ((-0.022, 0.02), (-0.022, -0.020), (-0.008, -0.034), (0.014, -0.034), (0.014, -0.022), (-0.004, -0.018), (-0.004, 0.02))], OUT * 0.014, "bare")


def add(out):
	# The nodes: pylon_3, launcher_3, rack_3 and so on by station
	for number, side, z, shift, wing in stations():
		for name, build in (("pylon", pylon), ("launcher", launcher), ("rack", rack)):
			if name != "rack" or not wing:
				part = out[f"{name}_{number}"] = Part()
				build(Maker(part, side), z, shift)


def reflector(out):
	# The lemon-shaped radar reflector on its stem
	f, part = FACTS["fittings"]["reflector"], Part()
	make, (s, h) = Maker(part), f["middle"]
	long_, half = f["length"] / 2, f["half"]
	make.turned("reflector", [s, h, 0], AFT, [(long_ * t, max(half * (1 - abs(t) ** 1.9) ** 0.92, 0.004)) for t in np.concatenate([[-1, -0.985], np.linspace(-0.95, 0.95, 21), [0.985, 1]])], "skin", 32)
	a, b, w = f["stem"]
	make.rings("reflector.stem", [[[a + (b - a) * u, y, w * v] for u, v in ((0, 0.3), (0.12, 1), (0.88, 1), (1, 0.3), (1, -0.3), (0.88, -1), (0.12, -1), (0, -0.3))] for y in (h + half * 0.55, -0.74)], "skin", smooth=False)
	out["reflector"] = part


def origins():
	# {node: (its place, the node it rides on)}: the parts, and the nodes without faces that a round hangs beside where no part, or another round's, carries it
	parts = {f"{name}_{number}": (np.array([s, h, z]) * [1, 1, side] + shift, parent) for number, side, z, shift, parent in stations()
		for name, s, h in (("pylon", PYLON["nose"], crown(PYLON["nose"])), ("launcher", LAUNCHER["under"][0][0], axis(LAUNCHER["under"][0][0]) + LAUNCHER["under"][0][1]), ("rack", RACK["middle"], crown(RACK["middle"]) - RACK["deep"]))
		if name != "rack" or not parent}
	return parts | {node: (place, parent) for node, _, _, place, parent in seats() if node not in parts}


def part(name):
	# Whether a node is a pylon, launcher or rack itself, not a bare place a round hangs
	return name.split("_")[0] in ("pylon", "launcher", "rack") and name.count("_") == 1


def seats():
	# Every place a round hangs: (the node it hangs beside, its station, its kind, where its own mount sits, the node that one rides on). A mount
	# is on the round's back: a PL-15's forward shoe, a PL-10's middle one, a YJ-83K's forward lug. 
	shoe, lug, short = LAUNCHER["hooks"][0], RACK["middle"] - RACK["hooks"], FACTS["stores"]["pl10"]["shoes"]
	back = axis(shoe) + FACTS["stores"]["pl15"]["body"] / 2
	middle = sum(LAUNCHER["hooks"]) / 2 + short[1] - (short[0] + short[2]) / 2 - LAUNCHER["short"]      # a PL-10's outer shoes stand about the launcher's two hooks, and ahead
	for number, side, z, shift, parent in stations():
		at = lambda s, h: np.array([s, h, z * side]) + shift
		yield f"launcher_{number}", number, "pl15", at(shoe, back), parent
		yield f"launcher_{number}_pl10", number, "pl10", at(middle, back), parent
		if not parent:
			yield f"rack_{number}", number, "yj83k", at(lug, crown(lug) - RACK["deep"] - 0.012), parent
	m = FACTS["bay"]["missiles"]      # the weapon bay's racks, port to starboard as stations 4 to 9: the PL-15 whose fins fold, and on the middle one of each three a PL-10, its back on the same feet
	for side in (-1, 1):
		for k, (y, h) in enumerate(zip(m["out"], m["up"])):
			number = 6 - k if side < 0 else 7 + k
			yield f"bay_{number}", number, "pl15e", np.array([m["from"] + FACTS["stores"]["pl15"]["shoes"][0], h + m["radius"], y * side]), None
			if k == 1:
				yield f"bay_{number}_pl10", number, "pl10", np.array([m["short"]["from"] + short[1], h + m["radius"], y * side]), None


def points(engine, heading):
	# Each station as the engine reads it (web/src/game/hang.ts): where it meets the jet, the parts it may show, and by the node each round hangs beside its kind, where that round's own mount sits, and which way it points and its lugs face
	out, level = {}, [1.0, 0.0, 0.0]
	for number, side, z, shift, wing in stations():
		s = PYLON["nose"] + shift[0]
		out[number] = {"mount": engine([s, under(s, z), z * side]), "forward": level, "bay": "", "parts": [f"{name}_{number}" for name in ("launcher", "pylon", "rack") if name != "rack" or not wing], "rounds": {}}
	for node, number, kind, place, _ in seats():
		station = out.setdefault(number, {"mount": engine(place), "forward": level, "bay": "left" if place[2] < 0 else "right", "parts": [], "rounds": {}})
		slope = 0 if node.startswith("bay_") else F["slope"]
		station["rounds"][node] = {"kind": kind, "mount": engine(place), "forward": heading([-1, -slope, 0]), "up": heading([-slope, 1, 0])}
	return {str(number): out[number] for number in sorted(out)}
