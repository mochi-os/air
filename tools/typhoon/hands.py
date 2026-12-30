# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the Typhoon's pilot flies by: the stick with its bellows, the two throttles in their slots, and the pedals. Forms
# read off nine_instruments, nine_3, ap_stick and cTribp; the sides no photo shows, and what each switch does, are guessed.
# Frames as the seat's: `aft`, `out` to starboard and `up`, millimetres from the part's own foot.
import numpy as np

import fittings
import kit
from seat import Frame


def unit(v):
	return np.asarray(v, float) / np.linalg.norm(v)


def oval(a, b, power=2.4, columns=28, left=1.0, ahead=1.0):
	# A rounded outline, half as wide as `a` across and `b` deep; left, ahead: how far its port and forward halves reach
	t = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	c, s = np.cos(t), np.sin(t)
	u, v = a * np.sign(c) * np.abs(c) ** (2 / power), b * np.sign(s) * np.abs(s) ** (2 / power)
	return np.stack([np.where(u < 0, u * left, u), np.where(v < 0, v * ahead, v)], 1)


def body(m, f, node, name, sections, finish, foot=True, top=True, rows=0):
	# A body through outlines each at its own middle, across and deep ways: [(middle, across, deep, outline), ...]
	p = np.array([f(np.asarray(c, float) + q[:, :1] * unit(a) + q[:, 1:2] * unit(b)) for c, a, b, q in sections])
	if rows:      # eased through the sections by curves along each column
		p = np.stack([fittings.smooth(p[:, k], rows, closed=False) for k in range(p.shape[1])], 1)
	m.loft(node, name, p, finish, closed=True)
	if foot:
		m.cap(node, f"{name}.foot", p[0], finish, p[1].mean(0), smooth=True)
	if top:
		m.cap(node, f"{name}.top", p[-1], finish, p[-2].mean(0), smooth=True)
	return p


def hat(m, name, face, u, v, node, radius=8.0, tall=15.0, ribbed=True, words=None):
	# A small lever worked four ways: ribs across its head, a skirt round its foot
	f = face.moved(u, v)
	m.turned(node, f"hat.{name}.seat", f, 0, 0, [(radius * 1.35, -1), (radius * 1.35, 1.2), (radius * 1.1, 2.4)], "black", 20)
	m.control(f"{name}_vertical", f.at(0, 0, 1), "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.at(0, 0, 1), "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	rows = [f.ring(kit.rectangle(radius * k * 1.5, radius * k * 1.8, radius * k * 0.35), tall * t) for t, k in ((0.05, 0.62), (0.4, 0.66), (0.62, 0.95), (0.9, 1.0), (1.0, 0.86))]
	m.loft(own, f"hat.{name}", np.array(rows), "grip", closed=True, smooth=False)
	m.cap(own, f"hat.{name}.top", rows[-1], "grip", f.middle)
	if ribbed:
		for k in range(5):
			m.solid(own, f"hat.{name}.rib.{k}", f, kit.rectangle(radius * 1.3, radius * 0.16) + [0, (k - 2) * radius * 0.34], tall * 0.97, tall * 1.08, "grip", 0.3)


def castle(m, name, face, u, v, node, radius=9.0, tall=7.0):
	# A hat with a tooth each way
	f = face.moved(u, v)
	m.turned(node, f"hat.{name}.seat", f, 0, 0, [(radius * 1.2, -1), (radius * 1.2, 0.8)], "dark", 20)
	m.control(f"{name}_vertical", f.middle, "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.middle, "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	m.turned(own, f"hat.{name}", f, 0, 0, [(radius * 0.8, 0.5), (radius, tall * 0.45), (radius * 0.72, tall * 0.55), (radius * 0.66, tall * 0.35)], "grip", 20)
	for k in range(4):
		a = np.pi / 2 * k + 0.12
		at = f.moved(np.cos(a) * radius * 0.86, np.sin(a) * radius * 0.86)
		m.turned(own, f"hat.{name}.tooth.{k}", at, 0, 0, [(radius * 0.34, tall * 0.3), (radius * 0.34, tall * 0.85), (radius * 0.2, tall)], "grip", 10)


def button(m, name, face, u, v, node, radius=4.0, tall=4.0, finish="grip", collar=True):
	f = face.moved(u, v)
	if collar:
		m.turned(node, f"button.{name}.collar", f, 0, 0, [(radius * 1.45, -1), (radius * 1.45, tall * 0.35), (radius * 1.15, tall * 0.5), (radius * 1.08, -0.4)], "dark", 18)
	m.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -1.4]], parent=node, momentary=True, grip=(f.at(0, 0, tall), max(radius, 4)))
	m.turned(name, f"button.{name}", f, 0, 0, [(radius, -0.8), (radius, tall * 0.8), (radius * 0.72, tall)], finish, 18)


def stick(m, at, lean=0.0):
	# The stick, from the middle of its bellows' foot
	f = Frame(at, lean)      # the grip's own lean, over a level foot
	base = Frame(at, 0).face((0, 0, 0), (0, 1, 0), (-1, 0, 0))
	m.solid("fixed", "stick.base", base, kit.rounded([(44, -49), (74, -18), (74, 20), (62, 74), (-62, 74), (-74, 20), (-74, -18), (-44, -49)], 14, 4), -8, 4, "grey", 1.5)
	m.turned("fixed", "stick.flange", base, 0, 0, [(48, 3), (48, 6.5), (46.5, 7.5), (36, 7.5)], "grey", 40, smooth=False)
	for k in range(3):
		a = np.radians(150 + 120 * k)
		m.screw("fixed", f"stick.flange.screw.{k}", base.moved(0, 0, 7.4), 42.5 * np.cos(a), 42.5 * np.sin(a), 3.0)
	m.joint("stick_pitch", f((0, 0, 0)), None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.15], [1, 0.15]])
	m.joint("stick_roll", f((0, 0, 0)), "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.15], [1, 0.15]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	# bellows and the ribbed ring
	rows = []
	for k in range(9):
		u, r = 7 + k * 6.6, 37.5 - k * 0.55
		rows += [(r - 4.2, u), (r, u + 1.6), (r + 0.4, u + 3.2), (r - 0.6, u + 5.0)]
	m.turned(node, "stick.bellows", base, 0, 0, rows, "rubber", 32)
	n = 96
	a = np.linspace(0, 2 * np.pi, n, endpoint=False)
	ring = lambda r, u: base.ring(np.stack([np.cos(a), np.sin(a)], 1) * np.reshape(r, (-1, 1)), u)
	ribs = 35.0 + 0.9 * (np.arange(n) % 2)
	m.loft(node, "stick.ring", np.array([ring(33, 66), ring(35, 67), ring(ribs, 68), ring(ribs, 84), ring(35, 85), ring(33.5, 87), ring(28, 87)]), "steel", closed=True, smooth=False)
	# the grip: its collar, the shelf and flared rest under the hand, the barrel, shoulder and neck
	across, deep = (0, 1, 0), (1, 0, 0)
	body(m, f, node, "stick.collar", [((0, 0, 84), across, deep, oval(30, 32, 2.2)), ((-2, 0, 100), (0, 1, -0.06), (1, 0, 0.1), oval(31, 35, 2.6)), ((-3, -1, 122), (0, 1, -0.12), (1, 0, 0.16), oval(32, 37, 2.8)), ((-4, -2, 130), (0, 1, -0.12), (1, 0, 0.18), oval(30, 34, 2.8))], "grip")
	plate = kit.Face(f((4, -5, 128)), f.way(unit((0.02, 1, -0.16))), f.way(unit((-1, 0, -0.18))))
	m.solid(node, "stick.shelf", plate, kit.rounded([(35, -44), (36, 10), (24, 34), (-24, 34), (-39, 8), (-41, -44)], 9), 0, 6, "grip", 1.6, foot=True)
	m.solid(node, "stick.shelf.lower", plate.moved(-4, -4, -9), kit.rounded([(30, -42), (31, 10), (20, 30), (-22, 30), (-38, 8), (-39, -42)], 8), 0, 6, "grip", 1.6, foot=True)
	rest = [((4, 2, 134), (0.0, 1, -0.2), (1, 0, 0.2), oval(30, 31, 2.4)), ((3, 4, 141), (0, 1, -0.3), (1, 0, 0.2), oval(44, 40, 2.3, left=0.72, ahead=0.8)), ((1, 5, 147), (0, 1, -0.34), (1, 0, 0.2), oval(46, 41, 2.3, left=0.7, ahead=0.78)), ((-1, 3, 152), (0, 1, -0.3), (1, 0, 0.16), oval(33, 31, 2.3))]
	body(m, f, node, "stick.rest", rest, "grip")
	barrel = [((-2, 0, 146), across, (1, 0, 0.12), oval(28, 31, 2.3)), ((-6, -3, 172), across, (1, 0, 0.14), oval(27, 30, 2.3)), ((-11, -7, 200), across, (1, 0, 0.18), oval(27, 29, 2.3, left=1.12)), ((-16, -10, 222), across, (1, 0, 0.22), oval(26, 28, 2.3, left=1.34)),
		((-20, -9, 238), across, (1, 0, 0.28), oval(23, 27, 2.3, left=1.42)), ((-25, -7, 250), across, (1, 0, 0.34), oval(21, 26, 2.3, left=1.12)), ((-31, -6, 266), across, (1, 0, 0.42), oval(20.5, 27, 2.3)), ((-46, -5, 290), across, (1, 0, 0.5), oval(23, 27, 2.4)), ((-57, -5, 306), across, (1, 0, 0.55), oval(22, 24, 2.4))]     # behind the head's face: 8 mm through it, it hid a button
	body(m, f, node, "stick.barrel", barrel, "grip", rows=32)
	# the head: a face looking back and up at the pilot, and the hood ahead of it
	out = unit((0.82, -0.16, 0.55))
	right = unit(np.cross((0, 0, 1), out))      # to starboard
	up = np.cross(out, right)
	right *= np.sign(right[1])
	up *= np.sign(up[2])
	middle = np.array((-24.0, -6.0, 312.0))
	pear = fittings.smooth(np.array([(45, 2), (41, 22), (24, 36), (0, 39), (-24, 36), (-41, 21), (-43, 0), (-33, -18), (-20, -33), (-9, -45), (6, -45), (18, -34), (34, -24)], float), 44, closed=True)
	hood = []
	for ahead, scale, drop in ((0, 0.93, 0), (3.5, 1.0, 0), (22, 1.03, 0), (44, 1.0, 1), (62, 0.9, 3), (76, 0.72, 6), (85, 0.48, 9), (89, 0.2, 11)):
		q = pear * [1, 1]
		q = np.where(q[:, 1:2] < -14, q * [1, 1 - min(ahead / 60, 1) * 0.42], q) * scale
		hood.append((middle - out * ahead + up * -drop, right, up, q))
	body(m, f, node, "stick.hood", hood, "grip")
	face = kit.Face(f(middle), f.way(right), f.way(up))
	m.flat(node, "stick.face", face, inset_(pear, 0.93, 3.0), 0.3, "seat")
	castle(m, "stick_trim", face, -27, 3, node)
	hat(m, "stick_view", face, 1, 23, node, 9.5, 11)
	button(m, "stick_event", face, 5, -13, node, 3.0, 5.0)
	button(m, "stick_uncage", face, -15, -21, node, 3.4, 7.0)
	button(m, "stick_release", face.moved(1, -38, 0.6), 0, 0, node, 5.0, 3.0)
	# the slider and its fence on the face's right
	m.solid(node, "stick.fence", face, kit.rounded([(37, -20), (39, 16), (17, 30), (13, 30), (13, 26), (31, 12), (30, -20)], 2), 0, 9, "grip", 1.0)
	track = m.control("stick_weapon", face.at(20, -4, 0), "slide", face.up, [[0, -5], [1, 0], [2, 5]], parent=node, positions=3, rest=1, grip=(face.at(20, -4, 9), 9))
	m.solid(track, "stick.slider", face, kit.rectangle(21, 24, 2) + [20, -4], 0.6, 10, "grip", 1.5)
	m.solid(track, "stick.slider.ridge", face, kit.rectangle(5, 24, 1.6) + [22, -4], 9.5, 13, "grip", 1.0)
	# the shoulder's hat and button to port, the trigger ahead, the catch at the front
	shoulder = kit.Face(f((-10, -39, 238)), f.way(unit((0.35, 0.9, 0.3))), f.way(unit((-0.8, 0.45, 0.2))))
	if shoulder.normal @ f.up < 0:
		shoulder = kit.Face(shoulder.middle, -shoulder.across, shoulder.up)
	m.turned(node, "stick.shoulder", shoulder, 0, 0, [(15, -12), (15, -1), (13, 0.6)], "grip", 24)
	hat(m, "stick_sensor", shoulder, 0, 4, node, 7.5, 17)
	button(m, "stick_mark", shoulder, 0, -9, node, 3.0, 3.5)
	pivot = f((-42, -6, 262))
	trigger = m.control("stick_trigger", pivot, "rotate", f.out, [[0, 0], [1, 0.08], [2, 0.16]], parent=node, momentary=True, grip=(f((-56, -6, 236)), 12))
	line = np.array([(-46, -6, 262), (-57, -6, 250), (-58, -6, 236), (-52, -6, 220), (-53, -6, 208)], float)
	p = fittings.smooth(line, 14, closed=False)
	m.loft(trigger, "stick.trigger", f(np.stack([p + [a, b, 0] for a, b in ((-3, -5), (-3, 5), (0, 7), (4, 6), (4, -6), (0, -7))], 1)), "grip", closed=True)
	m.cap(trigger, "stick.trigger.a", f(np.stack([p[0] + [a, b, 0] for a, b in ((-3, -5), (-3, 5), (0, 7), (4, 6), (4, -6), (0, -7))])), "grip", f(p[1]))
	m.cap(trigger, "stick.trigger.b", f(np.stack([p[-1] + [a, b, 0] for a, b in ((-3, -5), (-3, 5), (0, 7), (4, 6), (4, -6), (0, -7))])), "grip", f(p[-2]))
	paddle = m.control("stick_disconnect", f((-30, 26, 176)), "rotate", f.out, [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f((-40, 18, 160)), 10))
	m.box(paddle, "stick.paddle", f((-38, 14, 164)), (4, 9, 17), "grip", np.array([f.way(unit((1, 0, 0.12))), f.out, f.way(unit((-0.12, 0, 1)))]), bevel=2.5)


def inset_(outline, scale, by):
	return kit.inset(outline * scale, by)


def throttles(m, at, tilt=0.0, stroke=(30.0, 190.0), slots=(-66.0, 24.0), lean=0.0):
	# The two throttles, sliding along their slots on hidden stems: `at` where the console's top meets the levers' middle at
	# idle, stroke: how far each is drawn back to its stop, and forward to full reheat
	f = Frame(at, tilt, lean)
	back, ahead = stroke
	for name, side in (("throttle_left", 0), ("throttle_right", 1)):
		m.joint(name, f((0, 0, 0)), None, "slide", -f.aft, f"cockpit.{name}", [[-0.1, -back], [0, 0], [0.75, ahead * 0.664], [1, ahead]])
		m.controls[name] = {"flown": True}
	profile = np.array([(56, 34), (54, 58), (40, 78), (14, 90), (-16, 88), (-38, 76), (-50, 58), (-50, 40), (-40, 28), (-10, 22), (28, 22)], float)
	def section(y, scale, shift=(0, 0), reach=0.0):
		q = fittings.smooth(profile, 40, closed=True)
		middle = q.mean(0)
		q = (q - middle) * scale + middle + shift
		q[:, 0] = np.where(q[:, 0] < middle[0], middle[0] + (q[:, 0] - middle[0]) * (1 + reach), q[:, 0])
		return [(a, y, u) for a, u in q]
	def shell(node, name, rows):
		p = f(np.array(rows))
		m.loft(node, name, p, "grip", closed=True)
		m.cap(node, f"{name}.a", p[0], "grip", p[1].mean(0), smooth=True)
		m.cap(node, f"{name}.b", p[-1], "grip", p[-2].mean(0), smooth=True)
	shell("throttle_left", "throttle.left", [section(y, k) for y, k in ((-76, 0.55), (-74, 0.78), (-68, 0.93), (-58, 1.0), (-30, 1.03), (-25, 1.02), (-23.6, 0.985))])
	shell("throttle_right", "throttle.right", [section(y, k, s, r) for y, k, s, r in ((-22.4, 0.985, (0, 0), 0), (-21, 1.02, (0, 0), 0), (4, 1.03, (0, 0), 0), (26, 1.0, (0, -1), 0.02), (48, 0.94, (2, -3), 0.05), (60, 0.82, (4, -5), 0.06), (64, 0.7, (5, -6), 0.06))])
	for node, y, word in (("throttle_left", slots[0], "left"), ("throttle_right", slots[1], "right")):
		m.box(node, f"throttle.stem.{word}", f((2, y, 0)), (26, 3.2, 40), "black", np.array([f.aft, f.out, f.up]), bevel=1.5)
	m.box("throttle_right", "throttle.neck", f((2, slots[1] + 6, 24)), (30, 20, 8), "grip", np.array([f.aft, f.out, f.up]), bevel=4)
	m.box("throttle_left", "throttle.neck.left", f((2, slots[0] + 7, 24)), (30, 20, 8), "grip", np.array([f.aft, f.out, f.up]), bevel=4)
	# the inboard end: the round knob with its cross, a screw, a hat and two buttons
	node = "throttle_right"
	end = kit.Face(f((10, 62.5, 50)), f.way(unit((-1, 0.1, 0))), f.way(unit((0, -0.25, 1))))
	m.turned(node, "throttle.knob.seat", end, 0, 0, [(17, -4), (17, 1), (15, 2.5)], "steel", 26)
	m.control("throttle_cursor_vertical", end.middle, "rotate", end.across, [[-1, 0.2], [1, -0.2]], parent=node, smooth=True, rest=0.0, grip=(end.at(0, 0, 8), 12))
	m.control("throttle_cursor_lateral", end.middle, "rotate", end.up, [[-1, -0.2], [1, 0.2]], parent="throttle_cursor_vertical", smooth=True, rest=0.0)
	own = "throttle_cursor_lateral"
	m.turned(own, "throttle.knob", end, 0, 0, [(11.5, 0), (12.5, 5), (12.5, 9), (11, 10.5), (9.5, 10.5), (9, 8)], "black", 26)
	for turn in (45, 135):
		m.solid(own, f"throttle.knob.bar.{turn}", end.moved(0, 0, 0, turn), kit.rectangle(19, 4, 1), 7, 10.5, "steel", 0.8)
	m.screw(node, "throttle.screw", end.moved(30, 12, 0.8), 0, 0, 4.5, "steel", 1.5)
	button(m, "throttle_communication", end, 33, -8, node, 4.6, 6)
	front = kit.Face(f((-38, 30, 84)), f.way(unit((0, 1, 0))), f.way(unit((-0.75, 0, -0.66))))
	if front.normal @ f.up < 0:
		front = kit.Face(front.middle, -front.across, front.up)
	m.solid(node, "throttle.block", front, kit.rounded([(26, -18), (24, 20), (-24, 20), (-26, -18)], 6), -14, 6, "grip", 3.0)
	hat(m, "throttle_target", front.moved(0, 0, 6), 13, 2, node, 7.0, 12)
	hat(m, "throttle_mode", front.moved(0, 0, 6), -13, 2, node, 6.0, 10)
	top = kit.Face(f((2, 34, 89.5)), f.way(unit((0, 1, -0.06))), f.way(unit((-1, 0, 0.03))))
	brake = m.control("throttle_airbrake", top.at(0, 0, 0), "slide", top.up, [[0, -6], [1, 0], [2, 6]], parent=node, positions=3, rest=1, grip=(top.at(0, 0, 6), 8))
	m.solid(node, "throttle.brake.track", top, kit.rectangle(17, 32, 3), -4, 1.5, "dark", 0.8)
	m.solid(brake, "throttle.brake", top, kit.rectangle(13, 15, 2), 1, 6.5, "grip", 1.5)
	for k in range(3):
		m.solid(brake, f"throttle.brake.rib.{k}", top, kit.rectangle(12, 1.8, 0.7) + [0, (k - 1) * 4.4], 6.2, 7.6, "grip", 0.4)
	# the lift catches ahead of each lever, that let it back past idle
	for name, y, word in (("throttle_left", -48, "left"), ("throttle_right", 8, "right")):
		catch = m.control(f"{name}_lift", f((-46, y, 40)), "slide", f.up, [[0, 0], [1, 8]], parent=name, positions=2, grip=(f((-56, y, 44)), 10))
		m.box(catch, f"throttle.catch.{word}", f((-54, y, 42)), (8, 15, 3), "grip", np.array([f.way(unit((1, 0, 0.2))), f.out, f.way(unit((-0.2, 0, 1)))]), bevel=1.5)


def pedal(m, at, side, tilt=20.0):
	# One rudder pedal, off cRIAT2010 and ap_cockpit: a dark plate pierced by four rounded holes, its lower corners cut, a white
	# line across its second bar; its toe turns for the brake, and it rides an arm from ahead
	f = Frame(at, tilt)      # its face leans away from the pilot at the top
	word = "right" if side > 0 else "left"
	slide = f"pedal_{word}"
	m.joint(slide, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -76 * side], [1, 76 * side]])
	m.joint(f"{slide}_brake", f((14, 0, -112)), slide, "rotate", (0, -1, 0), f"cockpit.{slide}_brake", [[0, 0], [1, 0.16]])
	m.controls[slide], m.controls[f"{slide}_brake"] = {"flown": True}, {"flown": True}
	node = f"{slide}_brake"
	face = f.face((0, 0, 0), (0, 1, 0), (0, 0, 1))
	pitch, tall = 58.0, 132.0
	import front
	for k in range(4):      # the plate, a hole at a time
		v = (1.5 - k) * pitch
		top, foot = tall if k == 0 else v + pitch / 2, -tall if k == 3 else v - pitch / 2
		q = [(52, foot), (52, top), (-52, top), (-52, foot)]
		if k == 0:
			q = [(52, foot), (52, top - 14), (40, top), (-40, top), (-52, top - 14), (-52, foot)]
		if k == 3:
			q = [(24, foot), (52, foot + 30), (52, top), (-52, top), (-52, foot + 30), (-24, foot)]
		outer, inner = front.star(np.array(q, float) - [0, v], kit.rectangle(50, 40, 8))
		tile = face.moved(0, v)
		for high, way, name in ((0, 1, "plate"), (-7, -1, "back")):      # the tiles meet edge to edge: only the whole plate has a rim
			m.loft(node, f"pedal.{word}.{name}.{k}", np.array([tile.ring(outer, high), tile.ring(inner, high)]), "wall", closed=True, inside=tile.at(0, 0, high - 1000 * way), smooth=False)
		m.loft(node, f"pedal.{word}.hole.{k}", np.array([tile.ring(inner, 0), tile.ring(inner, -7)]), "wall", closed=True, inside=tile.at(0, 0, 0), inward=True, smooth=False)
	rim = np.array([(52, 30 - tall), (52, tall - 14), (40, tall), (-40, tall), (-52, tall - 14), (-52, 30 - tall), (-24, -tall), (24, -tall)], float)
	m.loft(node, f"pedal.{word}.edge", np.array([face.ring(rim, -7), face.ring(rim, 0)]), "wall", closed=True, inside=face.at(0, 0, -3.5), smooth=False)
	m.flat(node, f"pedal.{word}.line", face, kit.rectangle(96, 2.4) + [0, pitch * 0.0 + 3], 0.3, "white")
	for s in (1, -1):      # its rims, turned toward the foot
		m.solid(node, f"pedal.{word}.rim.{s}", face, kit.rectangle(6, 150, 2) + [s * 49, 18], -7.2, 7, "wall", 1.2, foot=True)
	m.box(node, f"pedal.{word}.heel", f((22, 0, -130)), (28, 40, 3), "wall", np.array([f.aft, f.out, f.up]), bevel=1)
	m.tube(slide, f"pedal.{word}.shaft", f(np.array([(14, -62, -112), (14, 62, -112)])), [8, 8], "steel", columns=14)
	# its arm, level where it slides through a collar in the front bulkhead, long enough for the whole of its travel
	bend = f(np.array([(10, 0, -112), (-60, 0, -90)]))
	level = lambda s: np.array([s, *bend[1][1:]])
	m.tube(slide, f"pedal.{word}.arm", np.vstack([bend, level(bend[1][0] - 30), level(2760.0)]), [13, 13, 13, 13], "black", columns=16)
	m.tube("fixed", f"pedal.{word}.collar", [level(2950.0), level(2968.0), level(2972.0)], [26, 26, 21], "black", columns=20)
	m.box(slide, f"pedal.{word}.fork", f((-6, 0, -108)), (14, 26, 11), "black", np.array([f.aft, f.out, f.up]), bevel=3)
