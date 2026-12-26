# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What a load hangs from: under each wing two stations with a pylon, the launcher
# an air to air missile rides on and the rack an anti-ship missile hangs from, and
# outboard of them one with a rail of its own; under the belly four ejectors.
# Each is a node of its own, hidden until the loadout shows it. Placed in the
# measuring frame (frame.py), drawn starboard and turned about for port.
import json
import math
import os

import numpy as np

import airframe as shape
import wings
from airframe import FACTS
from mesh import Part
from shapes import Maker

HERE = os.path.dirname(os.path.abspath(__file__))
F = FACTS["pylons"]
PYLON, LAUNCHER, RACK, OUTER, EJECTOR = F["pylon"], F["launcher"], F["rack"], F["outer"], F["ejector"]
KINDS = ("pylon", "launcher", "rack", "ejector")      # their nodes' names
with open(os.path.join(HERE, "missiles", "facts.json")) as f:
	ROUNDS = json.load(f)
AFT, UP, OUT = np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])


def stations():
	# (its number, the side it is on, where it stands out along the wing, how far its parts stand from the outer one's, the node it rides on)
	for place, f in F["stations"].items():
		for side, number in ((1, f["numbers"][1]), (-1, f["numbers"][0])):
			yield number, side, f["side"], np.array([*f["shift"], 0.0]), f"wing_{'right' if side > 0 else 'left'}" if f["side"] > FACTS["wing"]["fold"] else None


def axis(s):
	# The height of the round's own axis under the outer pylon
	return F["axis"][1] + F["slope"] * (s - F["axis"][0])


def crown(s):
	# The pylon's foot, on the launcher's back
	return axis(s) + float(np.interp(s, *zip(*LAUNCHER["back"][2:4])))


def pylon(make, z, shift, f=PYLON, crown=crown):
	# A blade: a round nose leaning ahead as it comes down, flat sides, a short wedge aft, from inside the wing down to the launcher
	a, b, half, long_ = f["nose"], f["tail"], f["half"], f["round"]
	nose = [(long_ * (1 - math.cos(v)), 0.03 + 0.97 * math.sin(v) ** 0.9) for v in np.linspace(0, math.pi / 2, 14)]
	outline = nose + [(u, 1.0) for u in np.linspace(long_, b - a - f["wedge"], 5)[1:]] + [(b - a - 0.002, 0.30), (b - a, 0.24)]
	rings = []
	for t in (0.0, 0.12, 0.35, 0.65, 0.975, 1.0):
		ring = []
		for way, side in ((1, outline), (-1, outline[::-1])):
			for u, w in side:
				s = a + u + f["lean"] * (1 - t) * max(1 - u / 0.6, 0)
				top = float(shape.wing(s + shift[0], z, -1)) + 0.022 - shift[1]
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
	# The beam under a bare pylon that an anti-ship missile hangs from: as long and nearly as deep as a launcher, two pairs of arms with their pads, the hooks between
	a, b, half, under = *RACK["ends"], RACK["half"], RACK["under"]
	move = lambda p: np.asarray(p, float) + shift
	foot = lambda s: axis(s) + under
	head = lambda s: axis(s) + float(np.interp(s, [a, a + 0.05, a + 0.14, a + 0.34, b - 0.2, b], [under + 0.075, under + 0.125, under + 0.175, 0.313, 0.322, 0.262]))
	rows = []
	for s in np.unique(np.round([*(a + 0.34 * np.linspace(0, 1, 11) ** 2), *np.linspace(a + 0.34, b - 0.2, 6), b - 0.09, b], 4)):
		t, u = min((s - a) / 0.26, 1), min((b - s) / 0.09, 1)
		rows.append(move(box(s, half * (0.24 + 0.76 * (1 - (1 - t) ** 2) ** 0.75) * (0.86 + 0.14 * u), foot(s) + 0.050 * max(1 - (s - a) / 0.16, 0) ** 1.6 + 0.02 * (1 - u), head(s), 0.010, z)))
	make.rings("rack", rows, "skin")
	for d in (-RACK["arms"], RACK["arms"]):
		s = RACK["middle"] + d
		h = foot(s)
		for way in (1, -1):
			end = z + way * RACK["reach"]
			make.tube("rack.arm", [move([s, h + 0.034, z + way * half * 0.7]), move([s, h + 0.026, z + way * RACK["reach"] * 0.8]), move([s, h + 0.004, end])], [0.020, 0.016, 0.013], "black", sides=10)
			make.tube("rack.screw", [move([s, h + 0.030, end + way * 0.006]), move([s, h - 0.044, end - way * 0.008])], 0.007, "bare", sides=10)
			make.turned("rack.pad", move([s, h - 0.044, end - way * 0.008]), -UP - OUT * way * 0.8, [(-0.008, 0.012), (0, 0.021), (0.007, 0.021)], "black", sides=16)
	for d in (way * apart for apart in RACK["hooks"] for way in (-1, 1)):
		s = RACK["middle"] + d
		make.plate("rack.hook", [move([s + x, foot(s) + y, z]) for x, y in ((-0.022, 0.02), (-0.022, -0.020), (-0.008, -0.034), (0.014, -0.034), (0.014, -0.022), (-0.004, -0.018), (-0.004, 0.02))], OUT * 0.014, "bare")
	for s in LAUNCHER["bolts"]:
		for way in (1, -1):
			make.turned("rack.bolt", move([s, head(s) - 0.043, z + way * half]), OUT * way, [(-0.002, 0.021), (0.004, 0.021), (0.005, 0.018), (0.0052, 0.012), (0.009, 0.011)], "strut", sides=20, ends=(False, True))


def low(s):
	# The foot of the outer station's launcher
	return OUTER["foot"][1] + OUTER["slope"] * (s - OUTER["foot"][0])


def slim(make, z, shift):
	# The outer station's launcher, the wing tip's kind: a slim body, its nose blunt and round in plan, a rail along its foot
	a, b, half, tall = OUTER["ends"][0], OUTER["ends"][1], OUTER["half"], OUTER["tall"]
	rows = []
	for s in np.unique(np.round([*(a + 0.36 * np.linspace(0, 1, 12) ** 2), *np.linspace(a + 0.36, b - 0.24, 6), *np.linspace(b - 0.24, b, 4)], 4)):
		t, u = min((s - a) / 0.30, 1), min((b - s) / 0.24, 1)
		foot = low(s) + 0.052 * max(1 - (s - a) / 0.20, 0) ** 1.6 + 0.045 * (1 - u)
		head = low(s) + 0.060 + (tall - 0.060) * (1 - (1 - t) ** 2.2) ** 0.7 - 0.03 * (1 - u)
		rows.append(box(s, half * (0.16 + 0.84 * (1 - (1 - t) ** 2.4) ** (1 / 2.4)) * (0.8 + 0.2 * u), foot, head, 0.010, z))
	make.rings("launcher", rows, "skin")
	wings.foot(make, "launcher.rail", lambda s: z, low, OUTER["rail"], FACTS["rail"]["deep"])
	for s in OUTER["bolts"]:
		for way in (1, -1):
			make.turned("launcher.bolt", [s, low(s) + tall - 0.040, z + way * half], OUT * way, [(-0.002, 0.017), (0.003, 0.017), (0.004, 0.014), (0.0042, 0.009), (0.007, 0.008)], "strut", sides=18, ends=(False, True))


def bellies():
	# (its number, its middle's station, how far out it stands, its foot's height there, and the slope of that)
	for f in EJECTOR["stations"]:
		for number, side in zip(f["numbers"], (-1, 1) if f["side"] else (1,)):
			yield number, f["middle"], f["side"] * side, f["skin"] - EJECTOR["deep"], f["slope"]


def ejector(make, middle, z, foot, slope):
	# A long shallow box against the skin, its ends drawn up; the two hooks the round's shoes hang from in their windows, four pads that steady it, and the bolts that hold the box up
	long_, half, deep = EJECTOR["length"] / 2, EJECTOR["half"], EJECTOR["deep"]
	h = lambda s: foot + slope * (s - middle)
	rows = []
	for s in middle + long_ * np.array([-1, -0.985, -0.95, -0.88, -0.78, -0.4, 0, 0.4, 0.84, 0.92, 0.975, 1]):
		t = max(min((s - middle + long_) / (0.22 * long_), (middle + long_ - s) / (0.16 * long_), 1), 0)
		rows.append(box(s, half * (0.72 + 0.28 * t ** 0.5), h(s) + 0.6 * deep * (1 - t) ** 1.6, h(s) + deep + EJECTOR["sunk"], 0.012, z))
	make.rings("ejector", rows, "skin")
	for s in (middle - EJECTOR["hooks"], middle + EJECTOR["hooks"]):
		window = lambda x, y: [[s - x, h(s) - 0.0015, z - y], [s + x, h(s) - 0.0015, z - y], [s + x, h(s) - 0.0015, z + y], [s - x, h(s) - 0.0015, z + y]]
		make.plate("ejector.window", window(0.075, 0.036), UP * 0.002, "dark")
		for way in (1, -1):
			make.block("ejector.hook", [s, h(s) - 0.004, z + way * 0.030], AFT * 0.046, UP * 0.010, OUT * 0.006, "strut", chamfer=0.003)
	for d in (-EJECTOR["pads"], EJECTOR["pads"]):
		s = middle + d
		for way in (1, -1):
			make.tube("ejector.arm", [[s, h(s) + 0.030, z + way * half * 0.8], [s, h(s) + 0.016, z + way * (half + 0.016)], [s, h(s) - 0.006, z + way * (half + 0.020)]], [0.012, 0.011, 0.010], "black", sides=10)
			make.turned("ejector.pad", [s, h(s) - 0.012, z + way * (half + 0.012)], -UP - OUT * way * 0.75, [(-0.010, 0.010), (0, 0.017), (0.006, 0.017)], "black", sides=16)
	for s in (middle - EJECTOR["hooks"] * 0.6, middle + EJECTOR["hooks"] * 0.6):
		for way in (1, -1):
			make.turned("ejector.bolt", [s, h(s) + deep * 0.6, z + way * half], OUT * way, [(-0.002, 0.015), (0.003, 0.015), (0.004, 0.012), (0.0042, 0.008), (0.007, 0.007)], "strut", sides=18, ends=(False, True))


def add(out):
	# The nodes: pylon_3, launcher_3, rack_3 and so on by station
	for number, side in zip(OUTER["numbers"], (-1, 1)):
		out[f"pylon_{number}"], out[f"launcher_{number}"] = Part(), Part()
		pylon(Maker(out[f"pylon_{number}"], side), OUTER["side"], np.zeros(3), OUTER["pylon"], lambda s: low(s) + OUTER["tall"])
		slim(Maker(out[f"launcher_{number}"], side), OUTER["side"], np.zeros(3))
	for number, middle, z, foot, slope in bellies():
		part = out[f"ejector_{number}"] = Part()
		ejector(Maker(part, 1 if z >= 0 else -1), middle, abs(z), foot, slope)
	for number, side, z, shift, _ in stations():
		for name, build in (("pylon", pylon), ("launcher", launcher), ("rack", rack)):
			part = out[f"{name}_{number}"] = Part()
			build(Maker(part, side), z, shift)


def origins():
	# {node: (its place, the node it rides on)}
	outer = {f"{name}_{number}": (np.array([s, h, OUTER["side"] * side]), f"wing_{'right' if side > 0 else 'left'}") for number, side in zip(OUTER["numbers"], (-1, 1))
		for name, s, h in (("pylon", OUTER["pylon"]["nose"], low(OUTER["pylon"]["nose"]) + OUTER["tall"]), ("launcher", OUTER["ends"][0], low(OUTER["ends"][0])))}
	belly = {f"ejector_{number}": (np.array([middle, foot, z]), None) for number, middle, z, foot, _ in bellies()}
	return outer | belly | {f"{name}_{number}": (np.array([s, h, z]) * [1, 1, side] + shift, parent) for number, side, z, shift, parent in stations()
		for name, s, h in (("pylon", PYLON["nose"], crown(PYLON["nose"])), ("launcher", LAUNCHER["under"][0][0], axis(LAUNCHER["under"][0][0]) + LAUNCHER["under"][0][1]), ("rack", RACK["middle"], axis(RACK["middle"]) + RACK["under"]))}


def points(engine, heading):
	# Each station as the engine reads it (web/src/game/hang.ts): where it meets the wing, the parts it may show, and for each part that
	# carries a round its kind, where that round's own mount sits (missiles/facts.json), and which way it points and its lugs face
	shoe, lug = LAUNCHER["round"], RACK["middle"] - RACK["hooks"][1]
	level = [1.0, 0.0, 0.0]
	def hold(kind, at, slope, axis=False):      # at is the mount itself, on the round's back, or the round's axis beneath it
		up = np.array([-slope, 1, 0]) / math.hypot(slope, 1)
		return {"kind": kind, "mount": engine(np.asarray(at) + up * axis * ROUNDS[kind]["diameter"]["value"] / 2000), "forward": heading([-1, -slope, 0]), "up": heading(up)}
	out = {}
	for number, side, z, shift, _ in stations():
		at = lambda s, h: np.array([s, h, z * side]) + shift
		s = PYLON["nose"]
		out[str(number)] = {"mount": engine([s + shift[0], float(shape.wing(s + shift[0], z, -1)), z * side]), "forward": level, "parts": sorted(f"{part}_{number}" for part in ("pylon", "launcher", "rack")),
			"rounds": {f"launcher_{number}": hold("pl15", at(shoe, axis(shoe)), F["slope"], axis=True), f"rack_{number}": hold("yj83k", at(lug, axis(lug) + RACK["under"] - 0.012), F["slope"])}}
	for number, side in zip(OUTER["numbers"], (-1, 1)):
		s, z, top = OUTER["round"], OUTER["side"], OUTER["pylon"]["nose"]
		out[str(number)] = {"mount": engine([top, float(shape.wing(top, z, -1)), z * side]), "forward": level, "parts": [f"launcher_{number}", f"pylon_{number}"],
			"rounds": {f"launcher_{number}": hold("pl10", [s, low(s) - FACTS["rail"]["below"], z * side], OUTER["slope"], axis=True)}}
	for number, middle, z, foot, slope in bellies():
		s = middle - EJECTOR["hooks"]
		out[str(number)] = {"mount": engine([middle, foot + EJECTOR["deep"], z]), "forward": level, "parts": [f"ejector_{number}"],
			"rounds": {f"ejector_{number}": hold("pl15", [s, foot + slope * (s - middle) - EJECTOR["below"], z], slope, axis=True)}}
	place, slope = wings.seat()
	for number, side in ((1, -1), (12, 1)):      # the wing tips, whose rails are always there
		out[str(number)] = {"mount": engine([place[0], place[1] + FACTS["rail"]["below"], place[2] * side]), "forward": level, "parts": [], "rounds": {f"rail_{number}": hold("pl10", place * [1, 1, side], slope, axis=True)}}
	return dict(sorted(out.items(), key=lambda kv: int(kv[0])))
