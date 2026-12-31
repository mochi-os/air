# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the hands and feet work: the side stick on the starboard console, the throttle on the port wall, the pedals, the
# starboard armrest and the canopy's handles. The stick's foot, weapon button and trim hat are placed by flickr4133245772
# and flickr4542377490 together, to 0.1 in, the throttle's grip by the same two, to 1 in, both jets shut down; their forms
# are read off those two, flickr51284201813 and flickr7323431476. The pedals' form, the throttle's quadrant's size and
# every travel are guessed.
# Inches in, millimetres out. numpy only.
import numpy as np

import pit
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, body, button, castle, hat, oval, smooth, unit

I = kit.I
ACROSS = (0, 1, 0)


def toward(middle, across, up, way):
	# A face that looks the way it is asked to
	f = kit.Face(middle, across, up)
	return f if f.normal @ np.asarray(way, float) > 0 else kit.Face(f.middle, -f.across, f.up)


# --- the stick ---------------------------------------------------------------------------
def stick(m):
	# It hardly moves: a quarter inch at its top for a full pull
	foot, flange = np.array([127.5, 10.8, 105.6]) * I, np.array([126.7, 10.75, 110.2]) * I
	m.joint("stick_pitch", foot, None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.022], [1, 0.022]])
	m.joint("stick_roll", foot, "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.022], [1, 0.022]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	deck = toward(foot + [0, 0, -14], (0, 1, 0), (-1, 0, 0), (0, 0, 1))
	m.solid("fixed", "stick.mount", deck, kit.rounded([(44, -56), (44, 52), (-40, 52), (-40, -56)], 8), -30, 14, "plate", 2.0)      # clear of the seat as it rides
	for u, v in ((37, -48), (-33, -48), (37, 44), (-33, 44)):
		m.screw("fixed", f"stick.mount.screw.{u}.{v}", deck.moved(0, 0, 14), u, v, 3.4)
	axis = unit(flange - foot)
	column = toward(foot, (0, 1, 0), np.cross(axis, (0, 1, 0)), axis)
	long = np.linalg.norm(flange - foot)
	rows = [(33, 4), (33, 10), (30, 12)]      # its pleated grey boot, narrowing up to the hand rest
	for k in range(8):
		r, u = 31 - k * 1.1, 14 + k * (long - 30) / 8
		rows += [(r, u), (r + 1.4, u + 3.5), (r + 1.2, u + 7.5), (r - 3.4, u + 9.6)]
	m.turned(node, "stick.boot", column, 0, 0, rows, "boot", 40)
	rest = toward(flange, (0, 1, 0), np.cross(unit(axis + [0.16, 0, 0]), (0, 1, 0)), axis)
	m.turned(node, "stick.rest", rest, 0, 0, [(28, -13), (36, -9), (44, -5), (47, -1), (47, 3), (45, 5.5), (38, 6.5)], "grip", 44, smooth=False)
	f = Frame(rest.at(0, 0, 4), 0)
	grip = [((3, 0, 0), oval(21, 25)), ((3, 0, 16), oval(19, 23)), ((1, 0, 34), oval(17, 21)), ((-2, 0, 58), oval(16, 21)), ((-4, 0, 82), oval(16.5, 22)), ((-7, 0, 104), oval(18, 23)), ((-12, 0, 122), oval(21, 25))]
	body(m, f, node, "stick.grip", [(c, ACROSS, (1, 0, -0.03 * k), q) for k, (c, q) in enumerate(grip)], "grip", rows=36)
	# the head: a block across the grip's top, its aft face up at the pilot, two lobes for the button and the hat
	at = lambda p: f.back(np.asarray(p, float) * I)
	weapon, trim = at([125.7, 9.3, 116.6]), at([125.5, 10.4, 116.5])
	out, right = unit((0.62, 0.0, 0.78)), np.array([0.0, 1.0, 0.0])
	up = np.cross(out, right)
	up *= np.sign(up[2])
	centre = (weapon + trim) / 2 + right * 4 - out * 9
	outline = smooth(np.array([(31, -8), (32, 10), (22, 22), (4, 23), (-14, 23), (-29, 14), (-30, -6), (-24, -24), (-10, -40), (12, -42), (25, -28)], float), 44, closed=True)
	rows = [(centre - out * d + up * e, right, up, outline * k) for d, k, e in ((0, 0.84, 0), (3, 0.96, 0), (9, 1.0, 0), (24, 1.0, 0), (36, 0.92, -1), (44, 0.74, -2), (48, 0.44, -3))]
	body(m, f, node, "stick.head", rows, "grip")
	top = toward(f(centre), f.way(right), f.way(up), f.way(out)).moved(0, 0, 0.3)
	place = lambda p: top.of(f(np.asarray(p, float)))[:2]
	button(m, "weapon_release", top, *place(weapon), node, 7.2, 8.0, "red")
	hat(m, "trim", top, *place(trim), node, 7.4, 12)
	castle(m, "target_management", top, 13, -13, node, 8.4, 8.0)
	hat(m, "display_management", top, -12, -17, node, 7.0, 10)
	low = toward(f((6, -19, 88)), unit((0.55, 0.83, 0)), (0, 0, 1), (0.8, -0.6, 0))
	castle(m, "countermeasures", low, 0, 0, node, 7.6, 7.0)
	thumb = toward(f((-10, -20, 112)), (1, 0, 0), (0, 0, 1), (0, -1, 0))
	button(m, "expand", thumb, 0, 0, node, 5.4, 6.0, "steel")
	trigger = m.control("trigger", f((-30, 0, 122)), "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f((-38, 0, 104)), 11))
	line = f(smooth(np.array([(-28, 0, 124), (-41, 0, 116), (-42, 0, 102), (-34, 0, 88), (-37, 0, 80)], float), 20, closed=False))
	m.tube(trigger, "stick.trigger", line, np.linspace(5.6, 4.2, 20), "grip", columns=12)
	pivot = f((-22, 0, 12))      # the long paddle at the grip's foot, forward of it
	lever = m.control("paddle", pivot, "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f((-34, 0, 40)), 13))
	line = smooth(np.array([(-24, 0, 6), (-31, 0, 16), (-34, 0, 34), (-37, 0, 52), (-46, 0, 60)], float), 22, closed=False)
	rows = np.array([f(p + np.array([(z, y * 8.5, 0) for y, z in ((1, 1.6), (0.8, 2.6), (-0.8, 2.6), (-1, 1.6), (-1, -1.6), (-0.8, -2.4), (0.8, -2.4), (1, -1.6))], float)) for p in line])
	m.loft(lever, "stick.paddle", rows, "steel_dark", closed=True, smooth=False)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(lever, f"stick.paddle.{k}", rows[k], "steel_dark", rows[other].mean(0))


# --- the throttle ---------------------------------------------------------------------------
INNER, OUTER = np.array([135.5, -9.2, 115.0]), np.array([135.9, -13.0, 114.6])      # the grip's two ends, shut down
QUADRANT = (-20.05, 106.0)      # its slot: BL and the console's height there. The arm leaves the wall there in flickr4542377490, a toothed arc beside it in flickr51284201813
TRAVEL = [[-0.1, 0.0], [0.0, 0.9], [0.75, 6.2], [1.0, 7.9]]      # off, idle, full dry, full reheat: how far forward, inches, a guess


def throttle(m):
	# The control stands at its idle stop as the drive's zero, so the model is drawn there: 0.9 in ahead of the photos' place
	ahead = np.array([-TRAVEL[1][1], 0, 0])
	inner, outer = (INNER + ahead) * I, (OUTER + ahead) * I
	node = "throttle"
	m.joint(node, inner, None, "slide", (-1, 0, 0), "cockpit.throttle", [[a, (b - TRAVEL[1][1]) * I] for a, b in TRAVEL])
	m.controls[node] = {"flown": True}
	# the quadrant it runs in: a low arched housing on the console's outer edge by the wall, a slot along it, its inboard rail toothed
	s = np.linspace(125.0, 138.6, 29)
	top = QUADRANT[1] + 1.5 * (1 - ((s - 131.8) / 6.8) ** 2) + 0.12
	low = np.full(len(s), QUADRANT[1] - 0.7)
	row = lambda b, z: np.stack([s, np.full(len(s), QUADRANT[0] + b), z], 1)
	for tag, a, b in (("in", 0.32, 0.8), ("out", -0.8, -0.32)):
		m.loft("fixed", f"throttle.quadrant.{tag}", np.array([row(a, low), row(a, top - 0.06), row(a + 0.06, top), row(b - 0.06, top), row(b, top - 0.06), row(b, low)]) * I, "plate", inside=np.array([131.8, QUADRANT[0] + (a + b) / 2, QUADRANT[1] - 0.4]) * I, smooth=False)
	m.loft("fixed", "throttle.slot", np.array([row(-0.34, top - 0.5), row(0.34, top - 0.5)]) * I, "dark", facing=(0, 0, 1), smooth=False)
	for k in range(2, 27):
		m.box("fixed", f"throttle.tooth.{k}", np.array([s[k], QUADRANT[0] + 0.56, top[k] + 0.04]) * I, np.array([0.11, 0.2, 0.09]) * I, "steel_dark", bevel=0.8)
	for k, x in enumerate((s[0], s[-1])):      # its two ends turned down on to the console
		m.box("fixed", f"throttle.quadrant.end.{k}", np.array([x, QUADRANT[0], QUADRANT[1] - 0.3]) * I, np.array([0.12, 0.8, 0.42]) * I, "plate", bevel=1.5)
	axis = unit(outer - inner)
	arm = smooth(np.array([[inner[0] / I + 0.3, QUADRANT[0], QUADRANT[1] + 0.4], [inner[0] / I + 0.4, QUADRANT[0] + 0.2, QUADRANT[1] + 2.6], [inner[0] / I + 0.4, -18.0, 110.4], [inner[0] / I + 0.3, -15.7, 112.9], outer / I - axis * 0.6]) * I, 30, closed=False)
	way = np.gradient(arm, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	side = np.cross(way, (1.0, 0, 0))
	side /= np.linalg.norm(side, axis=1, keepdims=True)
	wide = np.interp(np.linspace(0, 1, 30), [0, 0.35, 0.75, 1], [13, 17, 25, 27])
	thick = np.interp(np.linspace(0, 1, 30), [0, 0.35, 0.75, 1], [7, 11, 19, 25])
	section = oval(1, 1, 3.0, 20)
	rows = np.array([p + np.outer(section[:, 0] * w, (1, 0, 0)) + np.outer(section[:, 1] * t, s) for p, w, t, s in zip(arm, wide, thick, side)])
	m.loft(node, "throttle.arm", rows, "grip", closed=True)
	m.cap(node, "throttle.arm.foot", rows[0], "grip", rows[1].mean(0))
	# the grip lies across, swelling toward the wall, its switches on its inboard end and along its front
	drum = toward(inner, np.cross(axis, (0, 0, 1.0)), np.cross(axis, np.cross(axis, (0, 0, 1.0))), -axis)
	profile = [(20, -100), (29, -97), (31.5, -86), (31, -62), (29.5, -36), (29.5, -12), (27.5, -4), (22, 0)]
	n = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	rows = np.array([drum.ring(np.stack([np.cos(n) * r * 1.06, np.sin(n) * r * 0.94], 1), o) for r, o in profile])
	m.loft(node, "throttle.grip", rows, "grip", closed=True, inside=drum.at(0, 0, -50))
	m.cap(node, "throttle.grip.end", rows[-1], "grip", drum.at(0, 0, -50), smooth=True)
	m.cap(node, "throttle.grip.wall", rows[0], "grip", drum.at(0, 0, -50), smooth=True)
	end = drum if drum.up[2] > 0 else kit.Face(drum.middle, -drum.across, -drum.up)
	castle(m, "throttle_cursor", end, 3, 8, node, 9.0, 9.0)
	m.knob("throttle_elevation", end, -10, -9, radius=8.2, tall=8, finish="grip", pointer=False, flutes=14)
	m.joints["throttle_elevation"]["parent"] = node
	forward = toward(drum.at(0, 0, -30) + np.array([-29.5, 0, 6]), ACROSS, (0.2, 0, 1), (-1, 0, 0))
	hat(m, "throttle_radio", forward, 6, 0, node, 7.4, 10)
	switch = toward(drum.at(0, 0, -58) + np.array([-29, 0, 10]), ACROSS, (0.2, 0, 1), (-1, 0, 0))
	dog = m.control("throttle_dogfight", switch.middle, "slide", switch.across, [[0, -5], [1, 0], [2, 5]], parent=node, positions=3, rest=1, grip=(switch.at(0, 0, 6), 9))
	m.solid(dog, "throttle.dogfight", switch, kit.rectangle(12, 15, 2), -2, 7, "steel_dark", 1.4)
	aft = toward(drum.at(0, 0, -34) + np.array([28, 0, 9]), ACROSS, (-0.2, 0, 1), (1, 0, 0.25))
	brake = m.control("throttle_speedbrake", aft.middle, "slide", aft.across, [[-1, -4], [0, 0], [1, 4]], parent=node, momentary=True, grip=(aft.at(0, 0, 5), 9))
	m.solid(brake, "throttle.speedbrake", aft, kit.rectangle(15, 10, 2), -2, 6, "steel_dark", 1.2)
	for k in range(4):
		m.solid(brake, f"throttle.speedbrake.rib.{k}", aft, kit.rectangle(1.4, 9, 0.4) + [(k - 1.5) * 3.4, 0], 5.6, 7.2, "steel_dark", 0.3)
	catch = drum.at(0, 0, -52) + np.array([-8, 0, -33])      # the catch under it that lets it past idle to off
	tab = m.control("throttle_cutoff", catch, "slide", (0, 0, 1), [[0, 0], [1, 5]], parent=node, momentary=True, grip=(catch + [0, 0, -6], 10))
	m.box(tab, "throttle.catch", catch, (9, 15, 4), "steel_dark", bevel=1.5)


# --- the pedals -------------------------------------------------------------------------------
def pedals(m, reach=(-1.6, 3.6)):
	# Dark ribbed bars on an arm each, hung from the footwell's roof; both ride a frame the adjuster moves
	s, b, w = 97.3, 7.7, 101.0      # the bar at FS 98, WL 103, BL 5 to 10.5 in both photos
	m.joint("pedal_adjust", np.array([s, 0, w]) * I, None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[-1, reach[0] * I], [0, 0], [1, reach[1] * I]])
	m.controls["pedal_adjust"] = {"flown": True}
	for side, word in SIDES:
		f = Frame(np.array([s, side * b, w]) * I, 20.0)
		node = f"pedal_{word}"
		m.joint(node, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -30 * side], [1, 30 * side]])
		m.controls[node] = {"flown": True}
		face = toward(f((0, 0, 0)), (0, 1, 0), f.way((0, 0, 1)), (1, 0, 0))
		m.solid(node, f"pedal.{word}", face, kit.rounded([(60, -62), (62, 50), (52, 62), (-52, 62), (-62, 50), (-60, -62)], 8), -9, 0, "steel_dark", 1.6, foot=True)
		m.tube(node, f"pedal.{word}.bar", [face.at(-66, 46, 6), face.at(66, 46, 6)], 15, "steel_dark", columns=22)
		for k in range(13):      # the bar's ribs
			m.tube(node, f"pedal.{word}.bar.rib.{k}", [face.at(-61.5 + 10 * k, 46, 6), face.at(-58.5 + 10 * k, 46, 6)], 17, "steel_dark", columns=22)
		for k in range(4):
			m.solid(node, f"pedal.{word}.rib.{k}", face, kit.rectangle(108, 5, 1.5) + [0, 18 - 22 * k], -0.5, 4, "steel_dark", 1.0)
		m.solid(node, f"pedal.{word}.heel", face, kit.rectangle(120, 6, 1) + [0, -60], -9, 34, "steel_dark", 1.2, foot=True)
		m.tube(node, f"pedal.{word}.arm", f(np.array([(-9, 0, 30), (-60, 0, 90), (-90, 0, 190), (-90, 0, 330)])), 11, "steel", columns=16)


# --- what lies beside the pilot -----------------------------------------------------------------
def armrest(m):
	# The pad for the right forearm, on an arm hinged at the wall
	hinge = np.array([136.0, 17.4, 107.0]) * I
	node = m.control("armrest", hinge, "rotate", (0, 1, 0), [[0, 0], [1, 1.35]], positions=2, rest=0, grip=(np.array([128.5, 15.0, 107.8]) * I, 24))
	m.tube("fixed", "armrest.pin", [hinge + [0, -26, 0], hinge + [0, 34, 0]], 9, "metal", columns=18)
	m.box("fixed", "armrest.lug", hinge + [4, 26, -14], (20, 7, 28), "plate", bevel=3)
	line = np.array([[136.0, 16.6, 107.0], [133.0, 16.4, 107.3], [130.0, 15.6, 107.4], [127.0, 14.9, 107.4]]) * I
	rows = np.array([[p + [0, y * 12, z * 9] for y, z in ((1, -0.5), (1, 0.5), (0.6, 1), (-0.6, 1), (-1, 0.5), (-1, -0.5), (-0.6, -1), (0.6, -1))] for p in smooth(line, 16, closed=False)])
	m.loft(node, "armrest.arm", rows, "plate", closed=True, smooth=False)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(node, f"armrest.arm.{k}", rows[k], "plate", rows[other].mean(0))
	pad = toward(np.array([127.6, 14.2, 107.75]) * I, (0, 1, 0), (-1, 0.08, 0), (0, 0, 1))
	m.solid(node, "armrest.pad", pad, kit.rounded([(33, -62), (30, 48), (18, 60), (-18, 60), (-30, 48), (-33, -62)], 10), -7, 8, "pad", 4.0, foot=True, smooth=False)


def sheet(m, node, name, left, right, finish, thick=3.2, bevel=0.6, ends=(True, True)):
	# Bent plate: a strip between two edges, places in millimetres, its face on the side `left to right` crossed with `along`
	# looks to and its thickness behind that. Each strip its own part
	a, b = np.asarray(left, float), np.asarray(right, float)
	across = (b - a) / np.linalg.norm(b - a, axis=1, keepdims=True)
	along = np.gradient((a + b) / 2, axis=0)
	face = np.cross(across, along)
	face /= np.linalg.norm(face, axis=1, keepdims=True)
	k = bevel
	rows = np.stack([a + across * k, b - across * k, b - face * k, b - face * (thick - k), b - across * k - face * thick, a + across * k - face * thick, a - face * (thick - k), a - face * k], 1)
	m.loft(node, name, rows, finish, closed=True, smooth=False)
	for end, ring, other in ((0, rows[0], rows[1]), (1, rows[-1], rows[-2])):
		if ends[end]:
			m.cap(node, f"{name}.end.{end}", ring, finish, other.mean(0))


def bent(corner, before, after, radius, steps=4):
	# The places round a bend at a corner, from the way in to the way out
	return [corner - unit(before) * radius * (1 - t) ** 2 + unit(after) * radius * t ** 2 for t in np.linspace(0, 1, steps + 1)]


def canopy_handle(m):
	# The canopy's lock handle, one bent sheet on a shaft under the port sill: a plate, two thin legs aft with their ends turned down
	# into pads, a wide arm inboard with a thumb plate along its forward edge and a tab turned down at its end. Its corners are
	# triangulated from flickr4133245772 and flickr51284201813, two jets, to a pixel or two in each; where the whole stands holds to about
	# 0.3 in. The sheet's thickness, the shaft's hidden length and the bracket's back are guessed.
	# Places are inches on the sheet's own plane, which leans 45 degrees: aft, inboard and down, and out of it toward the pilot
	f = kit.Face(np.array([123.0, -13.08, 111.36]) * I, (1, 0.042, 0.042), (0, 0.7071, -0.7071))
	at = lambda u, v, out=0.0: f.at(np.asarray(u, float) * I, np.asarray(v, float) * I, np.asarray(out, float) * I)
	pivot = at(0.45, -2.15, 0.22)
	node = m.control("canopy_handle", pivot, "rotate", (1, 0, 0), [[0, 0], [1, 0.35]], positions=2, rest=0, grip=(at(-0.2, 1.3), 24))
	aft, down, out = f.across, f.up, f.normal
	yellow = lambda name, left, right, **how: sheet(m, node, f"handle.canopy.{name}", left, right, "yellow", **how)
	yellow("plate", [at(-0.61, -1.51), at(-0.61, -1.48), at(-0.60, -0.97), at(-0.60, -0.91)], [at(0.86, -1.54), at(0.87, -1.48), at(0.86, -0.97), at(0.86, -0.91)])
	lip = bent(at(0.13, -0.91), down, -out, 1.6, 2) + [at(0.13, -0.91, -0.44), at(0.10, -0.91, -0.52), at(-0.18, -0.91, -0.90), at(-0.24, -0.91, -1.02)]      # turned down along its inboard edge, deeper ahead
	half = np.array([0.70, 0.70, 0.70, 0.70, 0.66, 0.36, 0.26]) * I
	yellow("lip", [p - aft * h for p, h in zip(lip, half)], [p + aft * h for p, h in zip(lip, half)], thick=2.4)
	# the sleeve: up from the plate's outer edge, round the shaft, on as a flange and out at its end
	turn = np.radians(np.linspace(-25, 175, 13))
	knuckle = [(-1.54, 0.0), (-1.70, 0.0)] + [(-2.15 + 0.34 * np.cos(a), 0.22 + 0.34 * np.sin(a)) for a in turn] + [(-2.52, 0.22), (-2.72, 0.24), (-2.84, 0.32), (-2.92, 0.46)]
	wide = [(0.86, 0.06)] * (len(knuckle) - 4) + [(0.86, 0.30), (0.86, 0.34), (0.84, 0.36), (0.80, 0.40)]
	yellow("sleeve", [at(w[0], v, o) for (v, o), w in zip(knuckle, wide)], [at(w[1], v, o) for (v, o), w in zip(knuckle, wide)], thick=2.6)
	# the legs: the inner one straight to a square pad, the outer one bent level, its pad round
	hang = lambda p, way, long: p + unit(way) * long * I
	fold = bent(at(3.93, -0.84, 0.0), aft, -out, 4.0)
	middle = [at(0.87, -1.14), at(1.50, -1.115), at(2.6, -1.01), at(3.55, -0.92), at(3.72, -0.89)] + fold + [hang(at(3.93, -0.84), -out, 0.45), hang(at(3.95, -0.87), -out, 0.90), hang(at(3.95, -0.88), -out, 1.02)]
	half = np.array([0.185, 0.185, 0.155, 0.14, 0.20] + [0.27, 0.29, 0.30, 0.30, 0.30] + [0.30, 0.30, 0.22]) * I
	yellow("leg.inner", [p + down * h for p, h in zip(middle, half)], [p - down * h for p, h in zip(middle, half)])
	inner = [at(0.87, -1.33), at(1.51, -1.31), at(1.95, -1.46), at(2.45, -1.68), at(2.80, -1.83)]
	outer = [at(0.89, -1.66), at(1.20, -1.55), at(1.52, -1.70), at(1.85, -1.88), at(2.20, -2.09)]
	level = [np.array(p) * I for p in ((125.81, -14.40, 112.90), (125.81, -15.28, 113.04), (125.22, -14.95, 112.84), (125.37, -15.53, 112.92))]
	yellow("leg.outer", inner + [level[0], level[1]], outer + [level[2], level[3]])
	a, b = inner[-1], level[1]
	way = unit(b - a)
	edge, down_ = (a + b) / 2, np.array([0.12, 0.0, -1.0])
	run = [edge - [2.5, 0, 0.35]] + bent(edge + [3.0, 0, 0], (1, 0, 0), down_, 3.0, 3) + [hang(edge + [3.0, 0, 0], down_, d) for d in (0.22, 0.34, 0.44, 0.50, 0.53)]
	half = np.linalg.norm(b - a) / 2 * np.array([1, 1, 1, 1, 1, 1, 0.93, 0.76, 0.50, 0.28])
	yellow("pad.outer", [p - way * h for p, h in zip(run, half)], [p + way * h for p, h in zip(run, half)])
	# the arm, its end's tab and its thumb plate, which stands a little proud of it along a groove
	yellow("arm", [at(0.17, -0.91), at(0.16, 0.50), at(0.15, 0.62), at(0.17, 1.0), at(0.28, 1.95), at(0.34, 1.99)], [at(0.76, -0.91), at(0.74, 0.50), at(0.74, 0.90), at(0.77, 1.32), at(0.82, 1.45), at(0.82, 1.84)], thick=4.2)
	run = bent(at(0.96, 1.64), aft, -out, 3.6) + [at(0.97, 1.64, -d) for d in (0.35, 0.55, 0.68, 0.75)]
	half = np.array([0.20] * 6 + [0.195, 0.15, 0.08]) * I
	yellow("tab", [p + down * h for p, h in zip(run, half)], [p - down * h for p, h in zip(run, half)])
	run = [(0.66, -0.62, 0.13), (0.72, -0.64, 0.13), (1.0, -0.63, 0.155), (1.75, -0.55, 0.225), (1.90, -0.50, 0.24), (1.98, -0.38, 0.245), (2.01, -0.24, 0.25)]
	yellow("thumb", [at(u, v, 0.07) for v, u, _ in run], [at(u, v, 0.07) for v, _, u in run], thick=5.0, bevel=0.9)
	m.turned(node, "handle.canopy.rivet", f, *(np.array([0.50, 0.58]) * I), [(2.2, -0.4), (2.2, 0.5), (1.4, 0.9)], "metal", 12)
	m.turned(node, "handle.canopy.rivet.flange", f, *(np.array([0.60, -2.66]) * I), [(2.0, 4.0), (2.0, 6.6), (1.2, 7.2)], "steel_dark", 12)
	# the catch behind the arm: a steel bar on its stud
	bar = kit.Face(at(0.72, 0.15, -0.40), down, -aft)
	bar = bar if bar.normal @ out > 0 else kit.Face(bar.middle, -bar.across, bar.up)
	m.solid(node, "handle.canopy.catch", bar, kit.rounded(kit.rectangle(1.12 * I, 0.26 * I), 1.2), -1.4, 1.4, "steel", 0.5, foot=True)
	m.box(node, "handle.canopy.catch.stud", at(0.62, 0.15, -0.25), np.array([0.16, 0.10, 0.11]) * I, "steel_dark", axes=np.array([down, aft, out]), bevel=0.8)
	# what holds it: a yoke of two rounded lugs on a block under the sill, the shaft through them with its nut aft, and ahead of it the
	# end of the brown tube it turns
	side = kit.Face(pivot, down, out)      # looks aft
	round_ = [(0.31 * np.cos(a), 0.31 * np.sin(a)) for a in np.radians(np.linspace(-90, 90, 13))]
	tongue = np.array([(-1.50, -0.31), (0.0, -0.31), *round_[1:-1], (0.0, 0.31), (-0.92, 0.31)]) * I      # cut level where the block takes it
	for word, low, high in (("aft", 0.44, 0.75), ("fore", -0.72, -0.43)):
		m.solid("fixed", f"handle.canopy.lug.{word}", side, tongue, low * I, high * I, "frame", 0.9, foot=True, middle=(-0.2 * I, 0))
	m.turned("fixed", "handle.canopy.shaft", side, 0, 0, [(0.19 * I, -0.8 * I), (0.19 * I, 0.86 * I)], "steel", 20)
	m.solid("fixed", "handle.canopy.nut", side, kit.circle(0.21 * I, 6), 0.75 * I, 0.98 * I, "metal", 0.8)
	m.turned("fixed", "handle.canopy.bolt", side, 0, 0, [(0.12 * I, 0.9 * I), (0.12 * I, 1.10 * I), (0.09 * I, 1.14 * I)], "steel", 14)
	m.box("fixed", "handle.canopy.block", np.array([123.45, -15.85, 113.38]) * I, np.array([0.98, 0.72, 0.50]) * I, "frame", bevel=2.0)
	face = toward(np.array([123.45, -15.13, 113.38]) * I, (1, 0, 0), (0, 0, 1), (0, 1, 0))
	for k, x in enumerate((-0.72, 0.72)):
		m.screw("fixed", f"handle.canopy.screw.{k}", face, x * I * face.across[0], -0.12 * I, 3.2)
	tube = kit.Face(at(-1.24, -1.6, -0.80), aft, out)
	tube = tube if tube.normal @ down > 0 else kit.Face(tube.middle, -tube.across, tube.up)
	m.turned("fixed", "handle.canopy.tube", tube, 0, 0, [(6.6, -34), (6.6, -0.8), (5.8, 0), (5.0, -0.4), (4.8, -9)], "bronze", 24, top="dark")


def crest(x):
	"""How high the top of the pan's sides stands, `x` aft of its middle, inches."""
	return 1.22 + max(1.6 - x, 0) * np.tan(pit.LEAN)


def handles(m):
	# The canopy's own handle on the port sill, yellow; its jettison pull inboard of the port console; the striped chute handle to starboard
	canopy_handle(m)
	# the emergency oxygen's green ring, the seat's own: it lies along the top of the pan's port side behind the harness's lock, its cable over the edge
	# (flickr4542377490); how high it stands and its clips are guessed
	side = lambda x, y, up: (pit.SEAT + [x, y, 0.9 + crest(x) + up]) * I
	along = side(0, 0, 0) - side(1, 0, 0)
	ring = kit.Face(side(1.0, -8.85, 0.42), np.array([0, -0.94, 0.34]), along / np.linalg.norm(along))
	ring = ring if ring.normal[2] > 0 else kit.Face(ring.middle, -ring.across, ring.up)
	node = m.control("oxygen_emergency", ring.middle, "slide", ring.normal, [[0, 0], [1, 26]], parent="seat_bucket", positions=2, rest=0, grip=(ring.middle, 16))
	a = np.linspace(0, 2 * np.pi, 41)
	m.tube(node, "handle.oxygen", [ring.at(np.cos(t) * 9.5, np.sin(t) * 26) for t in a], 2.7, "green", columns=12, ends=False)
	for k, v in enumerate((-26, 26)):
		m.tube("seat_bucket", f"handle.oxygen.clip.{k}", [ring.at(0, v, 3.4), ring.at(0, v, 0) - [0, 0, 12]], 2.6, "steel", columns=12)
	m.tube("seat_bucket", "handle.oxygen.cable", [ring.at(0, -26, -2), side(2.9, -8.93, 0.09), side(3.6, -9.05, -0.03)], 1.0, "steel", columns=8)
	# yellow, on its two feet on the pan's starboard edge: flickr4542377490's rays to its two ends, taken where they pass over that edge, slope as the pan does
	a, b = np.array([129.16, 8.95, 107.45]) * I, np.array([133.6, 8.95, 105.96]) * I
	node = m.control("chute_manual", (a + b) / 2, "slide", (0, 0, 1), [[0, 0], [1, 60]], parent="seat_bucket", positions=2, rest=0, grip=((a + b) / 2, 26))      # the seat's own, and rides with it
	way = unit(b - a)
	bar = smooth(np.array([a - [0, 0, 62], a - [0, 0, 20], a + way * 9, (a + b) / 2, b - way * 9, b - [0, 0, 20], b - [0, 0, 62]]), 40, closed=False)
	rows = np.array([[p + np.array([0, 1.0, 0]) * y * 6.5 + np.cross(unit(d), (0, 1.0, 0)) * z * 5 for y, z in ((1, -0.6), (1, 0.6), (0.6, 1), (-0.6, 1), (-1, 0.6), (-1, -0.6), (-0.6, -1), (0.6, -1))] for p, d in zip(bar, np.gradient(bar, axis=0))])
	m.loft(node, "handle.chute", rows, "yellow", closed=True, smooth=False)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(node, f"handle.chute.{k}", rows[k], "yellow", rows[other].mean(0))
	over = unit(np.cross(way, (0, 1.0, 0)))
	over = over * np.sign(over[2])
	face = toward((a + b) / 2 + over * 5.2, way, (0, 1, 0), over)
	panels.rows(m, face, node, "handle.chute", 0, 0, "EMERGENCY\nMANUAL CHUTE", 3.2, out=0.6)


def build(m):
	stick(m)
	throttle(m)
	pedals(m)
	armrest(m)
	handles(m)
