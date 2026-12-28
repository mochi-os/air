# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The KC-30A's landing gear: how it folds, and its members' forms. Written with
# the gear down and hanging, in the working frame (millimetres: s aft, y to
# port, z up), the port main gear for both, and turned to its stowed place,
# where the model rests, for the build. Measured places are facts.json
# layout.gear; numpy only.
import json, math
from pathlib import Path

import numpy as np

import airframe as shape
from mesh import cap, loft

HERE = Path(__file__).resolve().parent
SPEC = {k: {n: v["value"] for n, v in rows.items() if isinstance(v, dict)} for k, rows in json.loads((HERE / "facts.json").read_text())["layout"]["gear"].items() if isinstance(rows, dict)}
MAIN, NOSE = SPEC["main"], SPEC["nose"]
FLIP = np.array([-1.0, 1.0, 1.0])   # the working frame is left-handed: turns are worked out with s forward
STEPS = np.linspace(0, 1, 41)       # the swing's samples, 0 stowed to 1 down
LATERAL = np.array([0.0, 1.0, 0.0])


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


def turning(axis, angle, at):
	# A turn about an axis through a point, 4 by 4
	x, y, z = unit(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	out = np.eye(4)
	out[:3, :3] = np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k
	out[:3, 3] = np.asarray(at, float) - out[:3, :3] @ np.asarray(at, float)
	return out


def sliding(axis, distance):
	out = np.eye(4)
	out[:3, 3] = unit(axis) * distance
	return out


def moved(m, p):
	p = np.asarray(p, float)
	return p @ m[:3, :3].T + m[:3, 3]


def angle(a, b, axis):
	# The turn about an axis that lays the way a goes on the way b goes
	axis = unit(axis)
	a, b = (np.asarray(v, float) - axis * (axis @ np.asarray(v, float)) for v in (a, b))
	return math.atan2(axis @ np.cross(a, b), a @ b)


class Rig:
	# Joints in order, a parent before its children, each (motion, axis,
	# origin, parent, drive, inputs, outputs) with the gear down and hanging:
	# outputs in radians or millimetres from there, frame s forward
	def __init__(self):
		self.joints = {}

	def add(self, name, motion, axis, origin, parent, drive, inputs, outputs):
		self.joints[name] = (motion, unit(axis), np.asarray(origin, float), parent, drive, np.asarray(inputs, float), np.asarray(outputs, float))

	def pose(self, **drives):
		# {joint: its transform from down and hanging}, drives by name with _ for a dot; what is not named is down, still and hanging
		held = {"gear_main": 1.0, "gear_nose": 1.0, "gear_doors": 1.0, **drives}
		out = {}
		for name, (motion, axis, origin, parent, drive, inputs, outputs) in self.joints.items():
			v = float(np.interp(held.get(drive.replace(".", "_"), 0.0), inputs, outputs))
			own = turning(axis, v, origin) if motion == "rotate" else sliding(axis, v)
			out[name] = out[parent] @ own if parent in out else own
		return out

	def stowed(self):
		return self.pose(gear_main=0.0, gear_nose=0.0, gear_doors=0.0)


def _swung(rig, name):
	# Where a joint of the swing stands at each of its samples
	key = "gear_nose" if name.startswith("gear_nose") else "gear_main"
	return [rig.pose(**{key: t})[name] for t in STEPS]


def linked(a, b, long, short, way):
	# The knee of two members from a to b, bending toward `way`
	reach = b - a
	d = np.linalg.norm(reach)
	if not abs(long - short) < d < long + short + 1e-6:
		raise ValueError(f"members of {long:.0f} and {short:.0f} cannot span {d:.0f}")
	along = (d * d + long * long - short * short) / (2 * d)
	side = np.asarray(way, float) - reach * (np.asarray(way, float) @ reach) / d**2
	return a + reach / d * along + unit(side) * math.sqrt(max(long * long - along * along, 0))


def main_leg(rig, side="left"):
	# The port main gear's joints. Its leg swings inboard about an axis along the
	# body while the sliding tube is drawn up into it; the bogie levels as the
	# leg shortens, held by a link of one length from the leg's fore bracket to
	# its fore end; a stay in two pieces, folding up and out, and a lock in two
	# more, straight when down
	name = lambda part="": f"gear_{side}{'_' + part if part else ''}"
	spec, swing = MAIN, MAIN["swing"]
	axis, at = np.array(swing["axis"], float) * FLIP, np.array(swing["at"], float) * FLIP
	pivot = np.array(spec["pivot"]["hanging"], float) * FLIP
	down = unit(np.array([spec["pivot"]["rake"], 0, -1.0]) * FLIP)
	full = math.radians(swing["angle"])
	sign = min((1, -1), key=lambda k: moved(turning(axis, k * full, at), pivot)[1])   # the foot goes inboard
	rig.add(name(), "rotate", axis, at, None, "gear.main", [0, 1], [sign * full, 0.0])
	stow, reach = spec["closure"]["stowed"], np.linspace(0, spec["closure"]["full"], 25)
	drawn = stow * np.interp(1 - STEPS, spec["closure"]["drawn"], [0, 1])
	rig.add(name("shrink"), "slide", -down, pivot, name(), "gear.main", STEPS, drawn)
	rig.add(name("oleo"), "slide", -down, pivot, name("shrink"), f"oleo.{side}", reach / 1000, reach)
	# the bogie: nose up while it hangs, by the link's one length
	knee, fore = np.array([-spec["trimmer"]["knee"][0], pivot[1], spec["trimmer"]["knee"][1]]), spec["trimmer"]["reach"]
	hanging = math.radians(spec["pivot"]["pitch"])
	end = lambda closed, pitch: pivot - down * closed + fore * np.array([math.cos(pitch), 0, math.sin(pitch)])
	length = np.linalg.norm(end(0, hanging) - knee)

	def level(closed):
		low, high = math.radians(-12), hanging + 0.02
		for _ in range(50):
			middle = (low + high) / 2
			low, high = (low, middle) if np.linalg.norm(end(closed, middle) - knee) < length else (middle, high)
		return (low + high) / 2

	lean = lambda closed: hanging - level(closed)   # nose down is positive about an axis to port, x forward and z up
	rig.add(name("bogie_stow"), "rotate", LATERAL, pivot, name("oleo"), "gear.main", STEPS, [lean(c) for c in drawn])
	rig.add(name("bogie"), "rotate", LATERAL, pivot, name("bogie_stow"), f"oleo.{side}", reach / 1000, [lean(c) for c in reach])
	along = np.array([math.cos(hanging), 0, math.sin(hanging)]) * spec["wheels"]["apart"] / 2
	for which, k in (("fore", 1), ("aft", -1)):
		rig.add(name(f"wheels_{which}"), "rotate", LATERAL, pivot + k * along, name("bogie"), f"wheel.{side}", [-math.pi, math.pi], [-math.pi, math.pi])

	def paired(part, origin, parent, turn):
		# a member whose turn hangs on how far the leg is closed: drawn up on its way in, or stood on
		rig.add(name(part + "_stow"), "rotate", LATERAL, origin, parent, "gear.main", STEPS, [turn(c) for c in drawn])
		rig.add(name(part), "rotate", LATERAL, origin, name(part + "_stow"), f"oleo.{side}", reach / 1000, [turn(c) for c in reach])

	first = end(0, hanging) - knee
	paired("trimmer", knee, name(), lambda c: angle(first, end(c, level(c)) - knee, LATERAL))
	upper, apex, lower = (np.array([-spec["torque"][k][0], pivot[1], spec["torque"][k][1]]) for k in ("upper", "apex", "lower"))
	long, short = np.linalg.norm(apex - upper), np.linalg.norm(apex - lower)
	bent = lambda c: linked(upper, lower - down * c, long, short, [-1, 0, 0])
	paired("torque_upper", upper, name(), lambda c: angle(apex - upper, bent(c) - upper, LATERAL))
	paired("torque_lower", lower, name("oleo"), lambda c: angle(apex - lower, bent(c) - (lower - down * c), LATERAL))
	# the side stay: a cross-pinned head on the wing, turning about a fixed pin and swinging on the one it carries, which the knee's pin is parallel to
	foot, knee, top = (np.array(spec["stay"][k], float) * FLIP for k in ("foot", "knee", "top"))
	knee = top + (foot - top) * ((knee - top) @ (foot - top)) / ((foot - top) @ (foot - top))   # straight when down
	folded = braced(rig, name, "stay", [moved(m, foot) for m in _swung(rig, name())], top, knee, foot, np.array(spec["stay"]["fold"], float) * FLIP, None)
	hinge, top = (np.array(spec["lock"][k], float) * FLIP for k in ("hinge", "top"))
	line = unit(knee - top)
	braced(rig, name, "lock", folded, top, hinge, knee, hinge - top - line * ((hinge - top) @ line), None)   # bending on, the way it stands a little bent
	# the retraction actuator: its barrel on the leg, its rod's head on the wing
	foot, head = (np.array(spec["actuator"][k], float) * FLIP for k in ("foot", "top"))
	ways = [moved(np.linalg.inv(m), head) - foot for m in _swung(rig, name())]   # the head, as the leg sees it
	normal = unit(np.cross(ways[0], ways[-1])) * np.sign(np.cross(ways[0], ways[-1]) @ axis)
	rig.add(name("actuator"), "rotate", normal, foot, name(), "gear.main", STEPS, np.unwrap([angle(ways[-1], w, normal) for w in ways]))
	rig.add(name("actuator_rod"), "slide", ways[-1], foot, name("actuator"), "gear.main", STEPS, [np.linalg.norm(w) - np.linalg.norm(ways[-1]) for w in ways])


def braced(rig, name, part, feet, top, knee, foot, fold, parent):
	# Two members from a pin at `top` to a foot that moves, their knee bending
	# toward `fold`: the turn about the fold's own line at the top, the swing
	# about the pin square to it, and the knee's. Returns where the knee goes
	fold = unit(fold)
	upper, lower = np.linalg.norm(knee - top), np.linalg.norm(foot - knee)
	first = unit(np.cross(fold, foot - top))   # the pins, down
	turn, swing, bend, knees = [], [], [], []
	for f in feet:
		f = np.asarray(f, float)
		pin = unit(np.cross(fold, f - top))
		k = linked(top, f, upper, lower, fold)
		about = turning(fold, angle(first, pin, fold), top)
		turn.append(angle(first, pin, fold))
		was = moved(about, knee) - top
		swing.append(angle(was, k - top, pin))
		carried = turning(pin, swing[-1], top) @ about
		bend.append(angle(moved(carried, foot) - k, f - k, pin))
		knees.append(k)
	rig.add(name(part + "_turn"), "rotate", fold, top, parent, "gear.main", STEPS, np.unwrap(turn))
	rig.add(name(part + "_upper"), "rotate", first, top, name(part + "_turn"), "gear.main", STEPS, np.unwrap(swing))
	rig.add(name(part + "_lower"), "rotate", first, knee, name(part + "_upper"), "gear.main", STEPS, np.unwrap(bend))
	return knees


def steered(k):
	# A steering jack's trunnion on the leg and its rod's pin on the collar, wheels straight; k: 1 to port
	(s, y, z), pin = NOSE["steering"]["trunnion"], NOSE["steering"]["pin"]
	return np.array([s, k * y, z], float), np.array([pin[0], k * pin[1], z], float)


def nose_leg(rig):
	# The nose gear: the leg swings forward about a pin across the body, its drag
	# stay folding up ahead of it; the steered collar carries the torque links
	name = lambda part="": f"gear_nose{'_' + part if part else ''}"
	spec = NOSE
	at = np.array([-spec["swing"]["at"][0], 0, spec["swing"]["at"][1]], float)
	hub = np.array([-spec["hub"]["hanging"][0], 0, spec["hub"]["hanging"][1]], float)
	full = math.radians(spec["swing"]["angle"])
	rig.add(name(), "rotate", LATERAL, at, None, "gear.nose", [0, 1], [-full, 0.0])   # forward and up is negative about port
	up, line = np.array([0, 0, 1.0]), np.array([-spec["line"], 0, hub[2]], float)
	turn = spec["steering"]["range"]
	rig.add(name("collar"), "rotate", -up, line, name(), "steering", np.radians([-turn, turn]), np.radians([-turn, turn]))
	steps = np.radians(np.arange(-turn, turn + 1, 2.0))
	for side, k in (("left", 1), ("right", -1)):   # the jacks that turn it: each swings on the leg as its rod follows the collar's pin round
		foot, pin = steered(k)
		foot, pin = foot * FLIP, pin * FLIP
		ways = [moved(turning(-up, a, line), pin) - foot for a in steps]
		rig.add(name(f"jack_{side}"), "rotate", up, foot, name(), "steering", steps, [angle(pin - foot, w, up) for w in ways])
		rig.add(name(f"jack_rod_{side}"), "slide", pin - foot, foot, name(f"jack_{side}"), "steering", steps, [np.linalg.norm(w) - np.linalg.norm(pin - foot) for w in ways])
	reach = np.linspace(0, spec["closure"]["full"], 25)
	rig.add(name("oleo"), "slide", up, line, name("collar"), "oleo.nose", reach / 1000, reach)
	rig.add(name("wheels"), "rotate", LATERAL, hub, name("oleo"), "wheel.nose", [-math.pi, math.pi], [-math.pi, math.pi])
	upper, apex, lower = (np.array([-spec["torque"][k][0], 0, spec["torque"][k][1]], float) for k in ("upper", "apex", "lower"))
	long, short = np.linalg.norm(apex - upper), np.linalg.norm(apex - lower)
	bent = lambda c: linked(upper, lower + up * c, long, short, [-1, 0, 0])
	rig.add(name("torque_upper"), "rotate", LATERAL, upper, name("collar"), "oleo.nose", reach / 1000, [angle(apex - upper, bent(c) - upper, LATERAL) for c in reach])
	rig.add(name("torque_lower"), "rotate", LATERAL, lower, name("oleo"), "oleo.nose", reach / 1000, [angle(apex - lower, bent(c) - (lower + up * c), LATERAL) for c in reach])
	foot, knee, top = (np.array([-spec["stay"][k][0], 0, spec["stay"][k][1]], float) for k in ("foot", "knee", "top"))
	long, short = np.linalg.norm(knee - top), np.linalg.norm(foot - knee)
	feet = [moved(m, foot) for m in _swung(rig, name())]
	knees = [linked(top, f, long, short, [0, 0, 1.0]) for f in feet]
	swing = np.unwrap([angle(knee - top, k - top, LATERAL) for k in knees])
	rig.add(name("stay_upper"), "rotate", LATERAL, top, None, "gear.nose", STEPS, swing)
	rig.add(name("stay_lower"), "rotate", LATERAL, knee, name("stay_upper"), "gear.nose", STEPS, np.unwrap([angle(moved(turning(LATERAL, a, top), foot) - k, f - k, LATERAL) for a, k, f in zip(swing, knees, feet)]))


def assembled():
	rig = Rig()
	main_leg(rig)
	nose_leg(rig)
	return rig


# --- the members' forms, gear down and hanging, the port side's -------------
SIDE = float(MAIN["pivot"]["hanging"][1])   # the main leg's own distance out
metres = shape.metres


def basis(way):
	# Two directions square to one
	d = unit(way)
	u = unit(np.cross(d, [1, 0, 0] if abs(d[0]) < 0.8 else [0, 1, 0]))
	return d, u, np.cross(d, u)


def turned(part, name, at, way, profile, finish, count=24, copy=0, smooth=True, ends=(True, True), face=0):
	# A body of revolution about a line from `at` along `way`: profile rows of
	# (along, radius) or (along, radius, the finish from there on), millimetres.
	# face: 1 or -1 for a dish, which holds no volume, looking along `way` or back
	d, u, v = basis(way)
	t = np.arange(count) / count * 2 * math.pi
	round_ = np.cos(t)[:, None] * u + np.sin(t)[:, None] * v
	rings = metres(np.array([np.asarray(at, float) + d * row[0] + round_ * max(row[1], 0.5) for row in profile]))
	wears = []
	for row in profile:
		wears.append(row[2] if len(row) > 2 else wears[-1] if wears else finish)
	loft(part, name, rings, lambda i, j: wears[i], closed=True, facing=metres(d * face) - metres([0, 0, 0]) if face else None, copy=copy, smooth=smooth, along=max(1, len(profile) // 14))
	for k, (row, ring, wear) in enumerate(((profile[0], rings[0], wears[0]), (profile[-1], rings[-1], wears[-1]))):
		if ends[k]:
			cap(part, f"{name}.{'ab'[k]}", ring, wear, metres(np.asarray(at, float) + d * (row[0] + (1000 if k == 0 else -1000))), copy=copy)


def bar(part, name, a, b, radius, finish, count=16, copy=0, far=None, waist=None):
	# A round bar between two points, its ends rounded over; far: the radius at b; waist: at its middle
	a, b = np.asarray(a, float), np.asarray(b, float)
	long = np.linalg.norm(b - a)
	far = radius if far is None else far
	mid = [(long * 0.5, waist)] if waist else []
	turned(part, name, a, b - a, [(0, radius * 0.8), (radius * 0.2, radius)] + mid + [(long - far * 0.2, far), (long, far * 0.8)], finish, count, copy)


def plate(part, name, outline, at, u, v, half, finish, bevel=6.0, copy=0):
	# A flat outline (in its own u and v, millimetres) made as thick as `half` either way of it, its edges bevelled
	line = np.asarray(outline, float)
	u, v = unit(u), unit(v)
	n = np.cross(u, v)
	middle = line.mean(0)
	reach = np.abs(line - middle).max()
	less = 1 - min(bevel / max(reach, 1), 0.3)
	rings = []
	for h, k in ((-half, less), (-half + bevel, 1), (half - bevel, 1), (half, less)):
		q = middle + (line - middle) * k
		rings.append(np.asarray(at, float) + q[:, :1] * u + q[:, 1:] * v + n * h)
	rings = metres(np.array(rings))
	loft(part, name, rings, finish, closed=True, copy=copy, smooth=False)
	cap(part, name + ".a", rings[0], finish, rings[1].mean(0), copy=copy)
	cap(part, name + ".b", rings[-1], finish, rings[-2].mean(0), copy=copy)


def link(part, name, a, b, ra, rb, across, half, finish, waist=1.0, copy=0, steps=7):
	# A forged link: a flat bar with a round eye at each end, `across` the way its
	# pins run; waist: its width between the eyes, as a share of the straight taper's
	a, b = np.asarray(a, float), np.asarray(b, float)
	u = unit(b - a)
	v = unit(np.cross(across, u))
	long = np.linalg.norm(b - a)
	t = np.linspace(math.pi / 2, 3 * math.pi / 2, steps)
	line = [(ra * math.cos(k), ra * math.sin(k)) for k in t]
	low = [] if waist == 1 else [(long * 0.3, -waist * (ra * 0.7 + rb * 0.3)), (long * 0.7, -waist * (ra * 0.3 + rb * 0.7))]
	line += low + [(long + rb * math.cos(k), rb * math.sin(k)) for k in t + math.pi] + [(x, -y) for x, y in low[::-1]]
	plate(part, name, line, a, u, v, half, finish, min(6.0, half * 0.4), copy)


def pin(part, name, at, across, half, radius, finish="steel", copy=0):
	# A pin's two ends, or one through
	d = unit(across)
	turned(part, name, np.asarray(at, float) - d * half, d, [(0, radius * 0.75), (5, radius), (2 * half - 5, radius), (2 * half, radius * 0.75)], finish, 14, copy)


def hose(part, name, path, radius, finish="hose", sides=7, copy=0):
	# A pipe through points, on a smooth curve
	p = np.asarray(path, float)
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	t = np.linspace(0, run[-1], max(int(run[-1] // 70), 3 * len(p)))
	q = np.stack([shape.curved(np.stack([run, p[:, k]], -1))(t) for k in range(3)], -1)
	q[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
	way = np.gradient(q, axis=0)
	u = basis(way[0])[1]
	turn = np.arange(sides) / sides * 2 * math.pi
	rings = []
	for at, d in zip(q, way):
		d = unit(d)
		u = unit(u - d * (u @ d))
		rings.append(at + radius * (np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * np.cross(d, u)))
	rings = metres(np.array(rings))
	loft(part, name, rings, finish, closed=True, copy=copy, along=max(1, int(run[-1] // 1500)))
	cap(part, name + ".a", rings[0], finish, rings[1].mean(0), copy=copy)
	cap(part, name + ".b", rings[-1], finish, rings[-2].mean(0), copy=copy)


def spring(part, name, a, b, radius, wire, coils, finish, copy=0):
	# A coiled spring between two points
	a, b = np.asarray(a, float), np.asarray(b, float)
	d, u, v = basis(b - a)
	t = np.linspace(0, coils * 2 * math.pi, coils * 9)
	middle = a + (b - a) * (t / t[-1])[:, None]
	line = middle + radius * (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v)
	way = np.gradient(line, axis=0)
	turn = np.arange(5) / 5 * 2 * math.pi
	rings = []
	for at, w, m in zip(line, way, middle):
		out = unit(at - m)
		rings.append(at + wire * (np.cos(turn)[:, None] * out + np.sin(turn)[:, None] * np.cross(unit(w), out)))
	rings = metres(np.array(rings))
	loft(part, name, rings, finish, closed=True, copy=copy, along=max(1, coils // 6))
	cap(part, name + ".a", rings[0], finish, rings[1].mean(0), copy=copy)
	cap(part, name + ".b", rings[-1], finish, rings[-2].mean(0), copy=copy)


def tyre(part, name, centre, spec, out, copy):
	# One wheel: the tyre with its grooves, the rim, and outboard a hub with its
	# bolts and slotted cap, inboard the hollow the brake stands in. out: 1 where its outer face looks to port
	r, half = spec["radius"], spec["width"] / 2
	rim = r * 0.46
	axle = LATERAL * out
	grooves = [k * half for k in ((-0.58, -0.3, 0.0, 0.3, 0.58) if spec["width"] > 450 else (-0.5, -0.17, 0.17, 0.5))]
	crown = lambda x: r - 0.10 * half * (abs(x) / half) ** 2.4 * (1 + abs(x) / half)
	side = [(-0.80 * half, rim), (-0.93 * half, rim + 0.10 * r), (-half, rim + 0.24 * r), (-0.985 * half, r * 0.83), (-0.90 * half, r * 0.925)]
	tread = []
	for g in grooves:
		tread += [(g - 9, crown(g)), (g - 6, crown(g) - 11), (g + 6, crown(g) - 11), (g + 9, crown(g))]
	shoulder = [(-0.78 * half, crown(0.78 * half))]
	rows = side + shoulder + tread + [(-x, y) for x, y in (side + shoulder)[::-1]]
	turned(part, name + ".tyre", centre, axle, rows, "tyre", 56, copy, ends=(False, False))
	a = 0.80 * half
	if spec["width"] < 450:
		return nose_face(part, name, centre, axle, rim, a, spec["cap"], copy)
	# white out to its lip, a dark well with its ring of bolts, and a pale collar under a perforated cap (Landing_gear_on_RAAF_A39_002)
	face = [(a - 8, rim + 5, "rim"), (a + 4, rim + 1), (a + 8, rim - 4), (a + 6, rim - 20), (a - 30, rim * 0.86), (a - 70, rim * 0.83, "link"), (a - 104, rim * 0.80), (a - 108, rim * 0.62), (a - 96, rim * 0.57, "leg"), (a - 70, rim * 0.55), (a - 62, rim * 0.50), (a - 60, rim * 0.43, "cap"), (spec["cap"] - 8, rim * 0.41), (spec["cap"] - 2, rim * 0.36), (spec["cap"], rim * 0.12), (spec["cap"], 2)]
	turned(part, name + ".rim", centre, axle, face, "rim", 40, copy, ends=(False, True), face=1)
	well = [(-a + 8, rim + 5, "rim"), (-a - 3, rim + 1), (-a - 6, rim - 6), (-a + 10, rim - 26), (a - 130, rim - 44, "dark"), (a - 122, 60)]
	turned(part, name + ".back", centre, axle, well, "rim", 40, copy, ends=(False, False), face=-1)
	for k in range(24):
		t = k / 24 * 2 * math.pi
		at = np.asarray(centre, float) + axle * (a - 107) + rim * 0.72 * np.array([math.cos(t), 0, math.sin(t)])
		turned(part, name + ".bolt", at, axle, [(0, 21, "leg"), (9, 21), (9, 12, "steel"), (30, 12), (34, 7)], "steel", 8, copy * 24 + k, False, (False, True))
	at = np.asarray(centre, float) + axle * (spec["cap"] + 1.6)
	for k in range(6):   # the cap's holes, in six panes of three by three, widening outward
		for row, (low, high) in enumerate(((0.205, 0.25), (0.262, 0.307), (0.319, 0.35))):
			for column in range(3):
				t = np.array([-1, 1, 1, -1]) * 0.115 + (column - 1) * 0.27 + k * math.pi / 3
				far = rim * np.array([low, low, high, high])
				q = metres(at + np.stack([np.cos(t) * far, 0 * t, np.sin(t) * far], -1))
				order = [0, 1, 2, 3] if np.cross(q[1] - q[0], q[2] - q[1]) @ (metres(at + axle * 100) - metres(at)) > 0 else [3, 2, 1, 0]
				part.add(q, [order], "dark", [[(float(far[i] * math.cos(t[i])) / 1000, float(far[i] * math.sin(t[i])) / 1000) for i in order]], name + ".hole", 54 * copy + 9 * k + 3 * row + column, False)


def nose_face(part, name, centre, axle, rim, a, cap_, copy):
	# A nose wheel's faces: a broad white flange a little hollow, a bore with
	# twelve nuts in dark recesses on the web at its foot, and a plain white cap
	# level with the flange (dvids2059948, dvids8429072), its pressure sensor's
	# lead looping from the cap's foot to the web
	at, up = np.asarray(centre, float), np.array([0, 0, 1.0])
	face = [(a - 8, rim + 5, "rim"), (a + 4, rim + 1), (a + 8, rim - 4), (a + 2, rim * 0.96), (a - 8, rim * 0.90), (a - 9, rim * 0.84), (a - 2, rim * 0.795), (a - 7, rim * 0.775), (a - 74, rim * 0.755, "leg"), (a - 94, rim * 0.72), (a - 98, rim * 0.67), (a - 96, rim * 0.55), (a - 84, rim * 0.50), (a - 62, rim * 0.475), (a - 58, rim * 0.455, "dark"), (a - 58, rim * 0.40, "rim"), (cap_ - 5, rim * 0.397), (cap_, rim * 0.38), (cap_, 2)]
	turned(part, name + ".rim", at, axle, face, "rim", 40, copy, ends=(False, True), face=1)
	well = [(-a + 8, rim + 5, "rim"), (-a - 3, rim + 1), (-a - 6, rim - 6), (-a + 10, rim - 26), (a - 130, rim - 44, "dark"), (a - 122, 60)]
	turned(part, name + ".back", at, axle, well, "rim", 40, copy, ends=(False, False), face=-1)
	for k in range(12):
		t = (k + 0.5) / 12 * 2 * math.pi
		turned(part, name + ".bolt", at + axle * (a - 99) + rim * 0.668 * np.array([math.cos(t), 0, math.sin(t)]), axle, [(0, 18, "dark"), (4, 18), (4, 11, "steel"), (16, 11), (19, 8)], "steel", 8, copy * 12 + k, False, (False, True))
	aside = np.cross(axle, up)
	lead = lambda out, far, turn: at + axle * out + rim * far * (up * math.cos(turn) + aside * math.sin(turn))
	hose(part, name + ".lead", [lead(a - 60, 0.44, -0.1), lead(a - 48, 0.56, 0.05), lead(a - 52, 0.62, 0.3), lead(a - 70, 0.58, 0.6), lead(a - 92, 0.60, 0.85)], 5, copy=copy)


def brake(part, name, centre, spec, inward, copy):
	# A brake's housing inboard of its wheel: a white carrier with a ring of dark pistons, its pipes' block at the top
	axle = LATERAL * inward
	at = np.asarray(centre, float) + axle * (spec["width"] / 2 * 0.42)
	turned(part, name + ".pack", at, axle, [(0, 292, "steel"), (62, 292), (66, 262, "brake"), (96, 258), (120, 236), (124, 120), (150, 108), (158, 92)], "brake", 32, copy, ends=(False, True))
	for k in range(8):
		t = (k + 0.5) / 8 * 2 * math.pi
		p = at + axle * 112 + 196 * np.array([math.cos(t), 0, math.sin(t)])
		turned(part, name + ".piston", p, axle, [(0, 40, "brake"), (26, 38, "seal_black"), (54, 34), (60, 22)], "brake", 12, copy * 8 + k, ends=(False, True))
	plate(part, name + ".block", [(-70, 0), (70, 0), (50, 60), (-50, 60)], at + axle * 130 + [0, 0, 236], [1, 0, 0], [0, 0, 1], 34, "brake", copy=copy)


def main_members(parts):
	# The port main gear's, each on its joint's node
	spec, side = MAIN, "gear_left"
	y = SIDE
	line = lambda z, off=0.0, out=0.0: np.array([spec["pivot"]["hanging"][0] - spec["pivot"]["rake"] * (z - spec["pivot"]["hanging"][2]) + off, y + out, z])   # a point beside the leg's own line
	down = unit(line(-4000) - line(-3000))
	leg = parts[side]
	reach = lambda z: (line(-1500)[2] - z) / -down[2]
	turned(leg, "leg.cylinder", line(-1500), down, [(reach(z), r) for z, r in ((-1500, 150), (-1560, 172), (-2030, 172), (-2042, 184), (-2130, 184), (-2142, 171), (-2470, 171), (-2482, 192), (-2640, 192), (-2652, 171), (-2895, 171), (-2905, 188), (-2985, 188), (-2997, 171), (-3380, 171), (-3392, 184), (-3560, 184), (-3575, 171), (-3640, 171), (-3655, 206), (-3930, 206), (-3950, 186), (-3985, 176), (-3990, 142))], "leg", 40)
	# the head: a block growing out of the cylinder about the pin it swings on
	at, axis = np.array(spec["swing"]["at"], float), unit(spec["swing"]["axis"])
	head, t = [], np.arange(32) / 32 * 2 * math.pi
	for z, long, wide, power in ((-1700, 171, 171, 2.0), (-1590, 186, 172, 2.2), (-1470, 250, 172, 2.8), (-1370, 300, 152, 3.4), (-1230, 312, 142, 3.6), (-1165, 296, 132, 3.4), (-1140, 260, 112, 3.0)):
		c, s_ = np.cos(t), np.sin(t)
		middle = line(z) * (1 if z < -1500 else 0) + (0 if z < -1500 else 1) * np.array([line(z)[0], y, z])
		head.append(middle + np.stack([long * np.sign(c) * np.abs(c) ** (2 / power), wide * np.sign(s_) * np.abs(s_) ** (2 / power) * (1 - (0.5 * np.clip(c, 0, 1) if long > 171 else 0)), 0 * t], -1))   # narrower behind, where the wing it folds into is
	head = metres(np.array(head))
	loft(leg, "leg.head", head, "leg", closed=True)
	cap(leg, "leg.head.top", head[-1], "leg", head[-2].mean(0))
	turned(leg, "leg.trunnion.fore", at - axis * 270, -axis, [(0, 128), (60, 120), (470, 98), (480, 112), (580, 112), (590, 84), (640, 84)], "leg", 24)
	turned(leg, "leg.trunnion.aft", at + axis * 250, axis, [(0, 92), (40, 90), (120, 80), (130, 64), (240, 64)], "leg", 24)   # the wing thins aft
	# the fore bracket: its arm, the rod under it, the short piece that joins them, the lugs on the collar
	b = {k: np.array([spec["trimmer"][k][0], y, spec["trimmer"][k][1]], float) for k in ("knee", "upper", "arm", "root")}
	for k in (1, -1):
		link(leg, "bracket.arm", b["arm"] + [120, k * 105, -20], b["upper"] + [0, k * 128, 0], 105, 62, LATERAL, 24, "leg", 0.8, copy=int(k < 0))
		link(leg, "bracket.lug", b["root"] + [150, k * 60, 20], b["root"] + [0, k * 60, 0], 95, 60, LATERAL, 20, "leg", copy=int(k < 0))
		link(leg, "bracket.drop", b["upper"] + [0, k * 88, 0], b["knee"] + [0, k * 88, 0], 58, 58, LATERAL, 14, "leg", copy=int(k < 0))
	bar(leg, "bracket.web", b["arm"] + [60, -100, -30], b["arm"] + [60, 100, -30], 60, "leg")
	bar(leg, "bracket.rod", b["root"], b["knee"] + (b["root"] - b["knee"]) * 0.08, 44, "leg", waist=52)
	pin(leg, "bracket.pin.upper", b["upper"], LATERAL, 172, 38)
	pin(leg, "bracket.pin.root", b["root"], LATERAL, 96, 36)
	# the torque links' lugs behind the collar, the side stay's, the actuator's, and the leg's brace to its aft trunnion
	q = {k: np.array([spec["torque"][k][0], y, spec["torque"][k][1]], float) for k in ("upper", "apex", "lower")}
	half, waist = spec["torque"]["half"], spec["torque"]["waist"]
	for k in (1, -1):
		link(leg, "torque.lug", line(-3800, 60, k * (half - 62)), q["upper"] + [0, k * (half - 62), 0], 105, 66, LATERAL, 30, "leg", copy=int(k < 0))
	pin(leg, "torque.pin", q["upper"], LATERAL, half + 14, 34)
	foot = np.array(spec["stay"]["foot"], float)
	across = unit(np.cross(np.array(spec["stay"]["knee"], float) - foot, spec["stay"]["fold"]))
	for k in (1, -1):
		link(leg, "stay.lug", line(foot[2] - 40, -70, -90) + across * k * 74, foot + across * k * 74, 120, 74, across, 22, "leg", copy=int(k < 0))
	pin(leg, "stay.pin", foot, across, 108, 40)
	foot = np.array(spec["actuator"]["foot"], float)
	for k in (1, -1):
		link(leg, "actuator.lug", line(foot[2] - 10, -40, -110) + [k * 78, 0, 0], foot + [k * 78, 0, 0], 110, 66, [1, 0, 0], 20, "leg", copy=int(k < 0))
	pin(leg, "actuator.pin", foot, [1, 0, 0], 112, 36)
	# pipes down its back, and its plates
	for k, out in enumerate((-70, -20, 34, 84)):
		off = 178 + 10 * (k % 2)
		hose(leg, f"pipe.{k}", [line(z, off + extra, out) for z, extra in ((-1650, 0), (-2050, 12), (-2100, 12), (-2560, 20), (-2950, 16), (-3300, 0), (-3470, 14), (-3640, 40), (-3900, 44))], 13 if k % 2 else 10, "leg" if k in (0, 3) else "hose")
	for z in (-1900, -2300, -2780, -3180, -3480):
		plate(leg, "pipe.clip", [(-120, -14), (120, -14), (120, 14), (-120, 14)], line(z, 186), LATERAL, down, 9, "leg", 3, copy=int(z != -1900))
	plate(leg, "leg.placard", [(-90, -130), (90, -130), (90, 130), (-90, 130)], line(-2310, -176), LATERAL, down, 5, "link", 2)

	# the sliding tube and its fork about the bogie
	oleo, pivot = parts[side + "_oleo"], np.array(spec["pivot"]["hanging"], float)
	turned(oleo, "tube", line(-3300), down, [(0, 138), ((-3300 + 4640) / -down[2], 138), ((-3300 + 4660) / -down[2], 150, "leg"), ((-3300 + 4760) / -down[2], 164), ((-3300 + 4860) / -down[2], 178)], "chrome", 36, ends=(False, True))
	for k in (1, -1):
		link(oleo, "fork", line(-4790, 0, k * 178), pivot + [0, k * 178, 0], 176, 152, LATERAL, 46, "leg", 0.92, copy=int(k < 0), steps=11)
		link(oleo, "fork.lug", pivot + [30, k * 206, 210], q["lower"] + [0, k * (half - 62), 0], 100, 62, LATERAL, 30, "leg", copy=int(k < 0))
		turned(oleo, "fork.boss", pivot + [0, k * 220, 0], LATERAL * k, [(0, 128), (34, 124), (40, 96, "steel"), (62, 92), (64, 60, "dark"), (40, 56)], "leg", 28, copy=int(k < 0), ends=(False, True))
	pin(oleo, "torque.pin", q["lower"], LATERAL, half + 14, 34)

	# the bogie's beam, its axles and brakes, and the rods beneath that hold them
	bogie, wheels = parts[side + "_bogie"], spec["wheels"]
	lean = math.radians(spec["pivot"]["pitch"])
	fore = np.array([-math.cos(lean), 0, math.sin(lean)])
	up = np.array([math.sin(lean), 0, math.cos(lean)])
	hub = {k: pivot + fore * way * wheels["apart"] / 2 for k, way in (("fore", 1), ("aft", -1))}
	long = wheels["apart"] / 2
	turned(bogie, "beam", pivot - fore * (long + 210), fore, [(-34, 62, "steel"), (-28, 74), (-26, 112, "leg"), (-10, 138), (14, 152), (40, 158), (330, 158), (420, 128), (long - 70, 122), (long + 20, 146), (long + 210, 158), (long + 400, 146), (long + 490, 122), (2 * long, 128), (2 * long + 90, 158), (2 * long + 380, 158), (2 * long + 406, 152), (2 * long + 430, 138), (2 * long + 446, 112), (2 * long + 448, 74, "steel"), (2 * long + 454, 62)], "leg", 32)
	for name, at_ in hub.items():
		copy = int(name == "aft")
		turned(bogie, "axle", at_ - LATERAL * 640, LATERAL, [(0, 62), (90, 74), (420, 78), (480, 118), (560, 128), (720, 128), (800, 118), (860, 78), (1190, 74), (1280, 62)], "steel", 24, copy)
		for k in (1, -1):
			brake(bogie, "brake", at_ + LATERAL * k * wheels["twin"] / 2, wheels, -k, 2 * copy + int(k < 0))
			low = 1 if name == "fore" else -1
			bar(bogie, "brake.rod", at_ + LATERAL * k * 300 - up * 235, pivot + LATERAL * k * 120 - up * 235 + fore * low * 130, 24, "steel", 10, copy=2 * copy + int(k < 0))
			link(bogie, "brake.arm", at_ + LATERAL * k * 300 - up * 90, at_ + LATERAL * k * 300 - up * 235, 60, 40, LATERAL, 16, "brake", copy=2 * copy + int(k < 0))
	link(bogie, "beam.lug", pivot - up * 90, pivot - up * 250, 130, 60, LATERAL, 130, "leg")
	end = pivot + fore * spec["trimmer"]["reach"]
	for k in (1, -1):
		link(bogie, "beam.eye", end - fore * 90 + [0, k * 54, 0], end + [0, k * 54, 0], 70, 46, LATERAL, 14, "leg", copy=int(k < 0))
		hose(bogie, "brake.pipe", [pivot + up * 170 + LATERAL * k * 60, pivot + up * 185 + fore * 300 + LATERAL * k * 70, hub["fore"] - fore * 180 + up * 200 + LATERAL * k * 150, hub["fore"] + up * 262 + LATERAL * k * 330], 11, copy=int(k < 0))
		hose(bogie, "brake.pipe.aft", [pivot + up * 170 + LATERAL * k * 40, pivot + up * 185 - fore * 300 + LATERAL * k * 70, hub["aft"] + fore * 180 + up * 200 + LATERAL * k * 150, hub["aft"] + up * 262 + LATERAL * k * 330], 11, copy=int(k < 0))
	pin(bogie, "beam.pin", end, LATERAL, 74, 26)
	for number, name in enumerate(("fore", "aft")):
		for k in (1, -1):
			tyre(parts[f"{side}_wheels_{name}"], "wheel", hub[name] + LATERAL * k * wheels["twin"] / 2, wheels, k, 2 * number + int(k < 0))

	# the bogie's trimming strut, the torque links
	trim, knee = parts[side + "_trimmer"], b["knee"]
	way = unit(end - knee)
	far = np.linalg.norm(end - knee)
	turned(trim, "barrel", knee + way * 50, way, [(0, 40), (20, 66), (330, 66), (345, 78), (395, 78), (405, 60)], "leg", 22)
	turned(trim, "rod", knee + way * 440, way, [(0, 40, "chrome"), (far - 520, 40, "leg"), (far - 505, 52), (far - 470, 52)], "chrome", 18)
	link(trim, "eye.upper", knee, knee + way * 80, 56, 44, LATERAL, 60, "leg")
	link(trim, "eye.lower", end, end - way * 60, 44, 40, LATERAL, 34, "leg")
	pin(trim, "pin", knee, LATERAL, 122, 34)
	for node, root, half_ in (("upper", q["upper"], half), ("lower", q["lower"], half)):
		arm = parts[f"{side}_torque_{node}"]
		way = unit(q["apex"] - root)
		normal = np.cross(way, LATERAL)
		far = np.linalg.norm(q["apex"] - root)
		for k in (1, -1):   # a leg either side, running in to the apex
			a, z = root + LATERAL * k * (half_ - 128), q["apex"] + LATERAL * k * waist * 0.36
			line_ = [(0, 58), (far * 0.45, 50), (far, 46), (far + 40, 20), (far + 40, -20), (far, -46), (far * 0.45, -50), (0, -58), (-52, -28), (-52, 28)]
			lateral = unit(z - a)
			plate(arm, "arm", line_, a, lateral, np.cross(lateral, LATERAL), 34, "leg", 8, copy=int(k < 0))
			turned(arm, "arm.eye", root + LATERAL * k * (half_ - 168), LATERAL * k, [(0, 62), (74, 62)], "leg", 18, copy=int(k < 0))
		plate(arm, "web", [(far * 0.5, -half_ * 0.30), (far * 0.97, -waist * 0.42), (far * 0.97, waist * 0.42), (far * 0.5, half_ * 0.30)], root, way, LATERAL, 15, "leg", 4)
		off = normal * (22 if node == "upper" else -22)
		turned(arm, "apex", q["apex"] - LATERAL * 78 + off * 0, LATERAL, [(0, 40), (8, 48), (70, 48), (78, 48), (148, 48), (156, 40)] if node == "upper" else [(20, 47), (136, 47)], "leg", 18)
	pin(parts[f"{side}_torque_upper"], "apex.pin", q["apex"], LATERAL, 104, 26)

	# the side stay: its head on the wing, a short flat upper piece, a round lower one forked at the knee
	stay = {k: np.array(spec["stay"][k], float) for k in ("foot", "top")}
	stay["knee"] = moved_line(stay["top"], stay["foot"], spec["stay"]["knee"])
	way = unit(stay["foot"] - stay["knee"])
	head = parts[side + "_stay_turn"]
	turned(head, "stay.head", stay["top"] - unit(spec["stay"]["fold"]) * 118, unit(spec["stay"]["fold"]), [(0, 60), (10, 72), (226, 72), (236, 60)], "leg", 22)
	upper, lower = parts[side + "_stay_upper"], parts[side + "_stay_lower"]
	for k in (1, -1):
		link(upper, "stay.upper", stay["top"] + across * k * 92, stay["knee"] + across * k * 92, 92, 100, across, 26, "leg", 0.86, copy=int(k < 0))
	flat_ = np.cross(across, way)
	wide = np.linalg.norm(stay["knee"] - stay["top"])
	plate(upper, "stay.web", [(wide * 0.2, -66), (wide * 0.8, -66), (wide * 0.8, 66), (wide * 0.2, 66)], stay["top"], way, across, 20, "leg", 4)
	pin(upper, "stay.knee", stay["knee"], across, 134, 46)
	far = np.linalg.norm(stay["foot"] - stay["knee"])
	link(lower, "stay.eye", stay["knee"], stay["knee"] + way * 190, 98, 84, across, 58, "leg")
	turned(lower, "stay.tube", stay["knee"] + way * 120, way, [(0, 60), (90, 94), (140, 98), (far - 330, 98), (far - 280, 88), (far - 190, 60)], "leg", 28)
	link(lower, "stay.end", stay["foot"], stay["foot"] - way * 190, 70, 76, across, 46, "leg")
	turned(lower, "stay.band", stay["knee"] + way * (far * 0.5), way, [(0, 96), (6, 106), (60, 106), (66, 96)], "leg", 28, ends=(False, False))

	# the lock links, their unlocking jack and the springs that pull them straight
	lock = {k: np.array(spec["lock"][k], float) for k in ("hinge", "top")}
	pins = unit(np.cross(lock["hinge"] - lock["top"], stay["knee"] - lock["hinge"]))
	for node, a, z, ra, rz in ((f"{side}_lock_upper", lock["top"], lock["hinge"], 40, 34), (f"{side}_lock_lower", lock["hinge"], stay["knee"], 32, 44)):
		arm = parts[node]
		for k in (1, -1):
			off = pins * k * (52 if node.endswith("upper") else 34)
			link(arm, "lock.side", a + off, z + off, ra, rz, pins, 11, "link", 0.62, copy=int(k < 0))
		middle, long_ = (a + z) / 2, np.linalg.norm(z - a)
		bar(arm, "lock.tie", middle - pins * 40, middle + pins * 40, 18, "link", 10)
	pin(parts[side + "_lock_upper"], "lock.pin", lock["hinge"], pins, 66, 17)
	turned(parts[side + "_lock_turn"], "lock.head", lock["top"] - pins * 70, pins, [(0, 30), (8, 36), (132, 36), (140, 30)], "link", 16)
	coil = parts[side + "_stay_upper"]
	a, z = stay["top"] + way * 90 - across * 146, stay["knee"] - way * 60 - across * 146
	spring(coil, "stay.spring", a, z, 27, 6, 22, "rim")
	bar(coil, "stay.spring.pin", a - across * 20, a + across * 60, 14, "steel", 8)
	bar(coil, "stay.spring.pin", z - across * 20, z + across * 60, 14, "steel", 8, copy=1)

	# the retraction actuator
	foot, top = (np.array(spec["actuator"][k], float) for k in ("foot", "top"))
	way = unit(top - foot)
	far = np.linalg.norm(top - foot)
	turned(parts[side + "_actuator"], "barrel", foot + way * 40, way, [(0, 60), (70, 88), (120, 110), (180, 113), (600, 113), (612, 122), (690, 122), (702, 104), (740, 98)], "leg", 30)
	link(parts[side + "_actuator"], "barrel.eye", foot, foot + way * 90, 62, 56, [1, 0, 0], 52, "leg")
	rod_ = parts[side + "_actuator_rod"]
	turned(rod_, "rod", foot + way * 720, way, [(0, 58, "chrome"), (far - 810, 58, "leg"), (far - 800, 70), (far - 740, 70)], "chrome", 24)
	link(rod_, "rod.eye", top, top - way * 80, 60, 52, [1, 0, 0], 50, "leg")


def moved_line(a, b, p):
	# The point of the line from a to b nearest another
	a, b, p = (np.asarray(v, float) for v in (a, b, p))
	return a + (b - a) * ((p - a) @ (b - a)) / ((b - a) @ (b - a))


def nose_members(parts):
	# The nose gear's
	spec, side = NOSE, "gear_nose"
	s = float(spec["line"])
	line = lambda z, off=0.0, out=0.0: np.array([s + off, out, z], float)
	at = line(spec["swing"]["at"][1])
	leg, down = parts[side], np.array([0, 0, -1.0])
	turned(leg, "leg.cylinder", line(-2060), down, [(0, 118), (30, 132), (330, 132), (342, 120), (780, 116), (792, 128), (860, 128), (872, 116), (1130, 116),
		(1150, 124), (1334, 124), (1340, 114), (1468, 114), (1472, 130), (1530, 130), (1540, 111), (1626, 111), (1632, 113), (1728, 113), (1738, 104), (1740, 86)], "leg", 36)   # its widths: dvids8500955 head on, dvids2059948
	turned(leg, "leg.trunnion", at - LATERAL * 610, LATERAL, [(0, 52), (60, 52), (66, 70), (150, 74), (440, 104), (520, 120), (700, 120), (780, 104), (1070, 74), (1154, 70), (1160, 52), (1220, 52)], "leg", 24)
	for k in (1, -1):   # the braces from the trunnion's ends to the leg
		bar(leg, "leg.brace", at + [0, k * 500, -30], line(-2880, 0, k * 90), 46, "leg", 16, copy=int(k < 0), far=54)
	# the drag stay's lugs, the lamps and their brackets
	foot = np.array([spec["stay"]["foot"][0], 0, spec["stay"]["foot"][1]], float)
	for k in (1, -1):
		link(leg, "stay.lug", line(foot[2] + 10, -60, k * 62), foot + [0, k * 62, 0], 96, 60, LATERAL, 22, "leg", copy=int(k < 0))
		for name, spot, r in (("low", (6236, 200, -3278), 58), ("high", (6300, 300, -2728), 100)):
			p = np.array(spot, float) * [1, k, 1]
			turned(leg, f"lamp.{name}", p + [r * 1.5, 0, 0], [-1, 0, -0.06], [(0, r * 0.62, "link"), (r * 0.1, r * 0.8), (r * 1.15, r * 0.93), (r * 1.47, r, "steel"), (r * 1.61, r), (r * 1.61, r * 0.92, "lamp"), (r * 1.67, r * 0.6), (r * 1.7, 3)], "link", 24, copy=int(k < 0), ends=(True, False))
			bar(leg, f"lamp.{name}.arm", p + [r * 1.2, 0, 0], line(spot[2] - 10, 0, k * 90), 20, "leg", 10, copy=int(k < 0))
	pin(leg, "stay.pin", foot, LATERAL, 100, 34)
	for k, out in enumerate((-46, 0, 46)):
		hose(leg, f"pipe.{k}", [line(z, 128 + extra, out) for z, extra in ((-2300, 0), (-2700, 6), (-2850, 18), (-3150, 4), (-3260, 16))], 10, "leg" if k == 1 else "hose")

	# the turning collar, between two arms of the leg that carry the jacks' trunnions
	collar, line_ = parts[side + "_collar"], spec["torque"]
	q = {k: np.array([line_[k][0], 0, line_[k][1]], float) for k in ("upper", "apex", "lower")}
	turned(collar, "collar", line(-3402), down, [(0, 116), (0, 126), (5, 131), (119, 131), (124, 126), (124, 116)], "leg", 36, ends=(False, False))
	for k in (1, -1):
		link(collar, "torque.lug", line(-3455, 60, k * (line_["half"] - 40)), q["upper"] + [0, k * (line_["half"] - 40), 0], 60, 48, LATERAL, 20, "leg", copy=int(k < 0))
		at, far = steered(k)
		way, long, again = unit(far - at), spec["steering"]["barrel"], {"copy": int(k < 0)}
		for name, z, half in (("upper", 94, 20), ("lower", -92, 16)):   # the leg's arms, thick at the root and thin in the trunnion's forks
			a, b = line(at[2] + z, -60, k * 95), at + [0, 0, z]
			link(leg, f"steering.arm.{name}", a, b, 55, 34, down, 9, "leg", **again)
			link(leg, f"steering.root.{name}", a, a + (b - a) * 0.52, 57, 47, down, half, "leg", **again)
			pin(leg, f"steering.trunnion.{name}", b, down, 25, 13, **again)
		jack = parts[f"{side}_jack_{'left' if k > 0 else 'right'}"]
		turned(jack, "steering.jack", at - way * long, way, [(0, 52), (5, 57), (62, 57), (68, 50), (318, 50), (336, 60), (352, 60)], "leg", 28, **again)
		body = [(472, 310), (492, 270), (530, 205), (612, 205), (612, 225), (548, 225), (548, 250), (612, 250), (624, 290), (632, 322), (632, 428), (612, 458), (548, 458), (548, 485), (612, 485), (612, 505), (540, 505), (500, 480), (472, 410)]
		plate(jack, "steering.body", [((x - 557) * 0.8, (355 - y) * 0.8) for x, y in body], at, way, -down, 52, "leg", 14, **again)   # traced on dvids2059948
		turned(parts[f"{side}_jack_rod_{'left' if k > 0 else 'right'}"], "steering.rod", at - way * 330, way, [(0, 14), (np.linalg.norm(far - at) + 316, 14)], "chrome", 14, **again)
		turned(parts[f"{side}_jack_rod_{'left' if k > 0 else 'right'}"], "steering.eye", far - down * -17, -down, [(0, 22), (3, 26), (31, 26), (34, 22)], "leg", 18, **again)
		for name, z in (("above", 28), ("below", -28)):   # the collar's fork about the rod's eye
			link(collar, f"steering.lug.{name}", line(at[2] + z, *(far - line(0))[:2] * 0.4), far + [0, 0, z], 52, 28, down, 10, "leg", **again)
		pin(collar, "steering.pin", far, down, 46, 13, **again)
	pin(collar, "torque.pin", q["upper"], LATERAL, line_["half"] + 8, 26)
	plate(collar, "collar.placard", [(-41, -9), (41, -9), (41, 9), (-41, 9)], line(-3498, -131), LATERAL, down, 4, "seal", 2)

	# the sliding tube, its foot and the axle
	oleo, hub = parts[side + "_oleo"], np.array([spec["hub"]["hanging"][0], 0, spec["hub"]["hanging"][1]], float)
	turned(oleo, "tube", line(-3300), down, [(0, 82), (852, 82), (862, 90, "leg"), (1000, 90), (1030, 96), (1090, 98)], "chrome", 32, ends=(False, True))
	link(oleo, "foot", line(-4340), hub, 122, 104, LATERAL, 108, "leg", steps=11)
	turned(oleo, "axle", hub - LATERAL * 500, LATERAL, [(40, 52), (110, 60), (330, 64), (372, 92), (390, 100), (610, 100), (628, 92), (670, 64), (890, 60), (960, 52)], "steel", 22)
	for k in (1, -1):
		link(oleo, "torque.lug", hub + [-20, k * (line_["half"] - 40), 60], q["lower"] + [0, k * (line_["half"] - 40), 0], 84, 48, LATERAL, 20, "leg", copy=int(k < 0))
	pin(oleo, "torque.pin", q["lower"], LATERAL, line_["half"] + 8, 26)
	bar(oleo, "tow.bar", hub + [-150, -150, 10], hub + [-150, 150, 10], 24, "steel", 12)
	link(oleo, "tow.arm", hub + [-60, 0, 10], hub + [-150, 0, 10], 60, 40, LATERAL, 60, "leg")
	for k in (1, -1):
		tyre(parts[side + "_wheels"], "nose_wheel", hub + LATERAL * k * spec["wheels"]["twin"] / 2, spec["wheels"], k, int(k < 0))

	# the torque links, and the drag stay: a flat triangle below, a fork above it spreading to the bay's sides
	for node, root in (("upper", q["upper"]), ("lower", q["lower"])):
		arm = parts[f"{side}_torque_{node}"]
		far = np.linalg.norm(q["apex"] - root)
		way = unit(q["apex"] - root)
		half = line_["half"]
		for k in (1, -1):
			a, z = root + LATERAL * k * (half - 78), q["apex"] + LATERAL * k * 30
			lateral = unit(z - a)
			plate(arm, "arm", [(0, 40), (far * 0.5, 34), (far, 32), (far + 28, 12), (far + 28, -12), (far, -32), (far * 0.5, -34), (0, -40), (-36, -18), (-36, 18)], a, lateral, np.cross(lateral, LATERAL), 18, "leg", 5, copy=int(k < 0))
		plate(arm, "web", [(far * 0.45, -half * 0.3), (far * 0.96, -34), (far * 0.96, 34), (far * 0.45, half * 0.3)], root, way, LATERAL, 10, "leg", 3)
	pin(parts[f"{side}_torque_upper"], "apex.pin", q["apex"], LATERAL, 62, 20)
	pins = {k: np.array([spec["stay"][k][0], 0, spec["stay"][k][1]], float) for k in ("knee", "top")}
	knee, top, half = pins["knee"], pins["top"], spec["stay"]["half"]
	lower, upper = parts[side + "_stay_lower"], parts[side + "_stay_upper"]
	way = unit(foot - knee)   # below, a flat triangle with an arm at each corner of its base
	far = np.linalg.norm(foot - knee)
	plate(lower, "stay.lower", [(far * 0.5, -half + 14), (far * 0.62, -half + 10), (far - 70, -40), (far, -36), (far, 36), (far - 70, 40), (far * 0.62, half - 10), (far * 0.5, half - 14)], knee, way, LATERAL, 26, "leg", 8)
	link(lower, "stay.foot", foot, foot - way * 130, 56, 46, LATERAL, 38, "leg")
	for k in (1, -1):
		link(lower, "stay.arm", knee + LATERAL * k * (half - 38), knee + way * far * 0.56 + LATERAL * k * (half - 34), 48, 40, LATERAL, 15, "leg", copy=int(k < 0))
	up = unit(top - knee)   # above, a fork, each prong a pair about the arm below; webbed across, then spreading to the bay's sides so that the leg folds up between them
	far = np.linalg.norm(top - knee)
	for k in (1, -1):
		link(upper, "stay.prong", knee + LATERAL * k * half, knee + up * far * 0.62 + LATERAL * k * half, 54, 58, LATERAL, 18, "leg", 0.86, copy=int(k < 0))
		link(upper, "stay.cheek", knee + LATERAL * k * (half - 74), knee + up * far * 0.4 + LATERAL * k * (half - 74), 50, 54, LATERAL, 13, "leg", 0.86, copy=int(k < 0))
		bar(upper, "stay.spread", knee + up * far * 0.6 + LATERAL * k * half, top + LATERAL * k * spec["stay"]["spread"], 40, "leg", 16, copy=int(k < 0), far=48)
		turned(upper, "stay.head", top + LATERAL * k * (spec["stay"]["spread"] - 30), LATERAL * k, [(0, 52), (70, 52), (76, 36), (108, 36)], "leg", 16, copy=int(k < 0))
		spring(lower, "stay.spring", foot - way * 60 + LATERAL * k * 74, knee + way * 120 + LATERAL * k * 74, 26, 6, 13, "link", copy=int(k < 0))
	plate(upper, "stay.web", [(far * 0.34, -half), (far * 0.5, -half), (far * 0.5, half), (far * 0.34, half)], knee, up, LATERAL, 30, "leg", 8)
	pin(upper, "stay.knee", knee, LATERAL, half + 36, 30)


if __name__ == "__main__":
	rig = assembled()
	for t in (0.0, 0.25, 0.5, 0.75, 1.0):
		p = rig.pose(gear_main=t, gear_nose=t)
		spots = {"pivot": ("gear_left_oleo", np.array(MAIN["pivot"]["hanging"]) * FLIP), "stay knee": ("gear_left_stay_upper", np.array(MAIN["stay"]["knee"]) * FLIP), "stay foot": ("gear_left_stay_lower", np.array(MAIN["stay"]["foot"]) * FLIP), "on the leg": ("gear_left", np.array(MAIN["stay"]["foot"]) * FLIP), "lock hinge": ("gear_left_lock_upper", np.array(MAIN["lock"]["hinge"]) * FLIP), "lock foot": ("gear_left_lock_lower", np.array(MAIN["stay"]["knee"]) * FLIP), "rod head": ("gear_left_actuator_rod", np.array(MAIN["actuator"]["top"]) * FLIP), "nose hub": ("gear_nose_oleo", np.array([-NOSE["hub"]["hanging"][0], 0, NOSE["hub"]["hanging"][1]])), "nose knee": ("gear_nose_stay_upper", np.array([-NOSE["stay"]["knee"][0], 0, NOSE["stay"]["knee"][1]])), "nose foot": ("gear_nose_stay_lower", np.array([-NOSE["stay"]["foot"][0], 0, NOSE["stay"]["foot"][1]])), "nose on the leg": ("gear_nose", np.array([-NOSE["stay"]["foot"][0], 0, NOSE["stay"]["foot"][1]]))}
		print(t, {k: np.round(moved(p[j], q) * FLIP).astype(int).tolist() for k, (j, q) in spots.items()})
	for name, j in rig.joints.items():
		print(f"{name:28s} {j[0]:7s} {np.round(j[1], 3).tolist()} {j[4]:12s} {np.round(j[6][[0, len(j[6]) // 2, -1]], 3).tolist()}")
