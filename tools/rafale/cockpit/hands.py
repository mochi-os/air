# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the hands and feet work: the side stick on its raised block to starboard, the throttle to port with the rest it
# carries for the arm, the pad for the right wrist, and the pedals. The two grips' faces, their buttons and the outline
# of the throttle's rest are solved from three photos each (panels.json's note), the grips' forms read off them laid flat;
# the pedals, every travel and what each unlettered button does are guessed. Millimetres. numpy only.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, body, button, castle, oval, smooth, unit


def toward(middle, across, up, way):
	# A face that looks the way it is asked to
	f = kit.Face(middle, across, up)
	return f if f.normal @ np.asarray(way, float) > 0 else kit.Face(f.middle, -f.across, f.up)


def facing(middle, normal):
	return kit.Face(np.asarray(middle, float), *panels.across(normal))


PLAIN = Frame((0, 0, 0), 0.0)


def ringed(m, node, name, face, u, v, radius, tall, finish="grip"):
	# A round head with rings pressed in its top, standing in a dark seat
	m.turned(node, f"{name}.seat", face, u, v, [(radius * 1.3, -1), (radius * 1.3, 0.9), (radius * 1.12, 1.5)], "dark", 28)
	rows = [(radius * 0.94, 0.5), (radius, tall * 0.55), (radius * 0.94, tall * 0.86)]
	for k in (0.78, 0.58, 0.38):
		rows += [(radius * k, tall * 0.93), (radius * (k - 0.04), tall * 0.82), (radius * (k - 0.13), tall * 0.82)]
	m.turned(node, name, face, u, v, [*rows, (radius * 0.2, tall)], finish, 28, smooth=False)


# --- the stick ---------------------------------------------------------------------------
HEAD = facing((3555, 301, 834), (0.755, -0.162, 0.635))
STICK = [(-33, -28), (-39, 5), (-30, 27), (-8, 36), (18, 34), (36, 18), (40, -4), (34, -28), (20, -46), (10, -58), (-14, -60), (-25, -48)]


def stick(m):
	foot = np.array([3600.0, 313, 662])
	m.joint("stick_pitch", foot, None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.045], [1, 0.045]])
	m.joint("stick_roll", foot, "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.045], [1, 0.045]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	# the clamp it stands in: two plates on the block's top, their bolts, the leads out of it
	deck = facing((3600, 316, 637), (0, 0, 1))
	m.solid("fixed", "stick.clamp", deck, kit.rounded([(38, -40), (38, 34), (-38, 34), (-38, -40)], 6), -2, 9, "case", 1.5)
	m.solid("fixed", "stick.clamp.top", deck, kit.rounded([(31, -34), (31, 26), (-31, 26), (-31, -34)], 6), 8, 18, "case", 2.0)
	for u, v in ((-33, -35), (33, -35), (-33, 29), (33, 29)):
		m.turned("fixed", f"stick.bolt.{u}.{v}", deck, u, v, [(4.6, 8), (4.6, 12.5), (3.8, 13.4)], "steel", 6, smooth=False)
	m.tube("fixed", "stick.lead", smooth(np.array([(3568, 300, 652), (3552, 288, 650), (3560, 278, 641), (3592, 276, 640), (3622, 285, 639)], float), 26, closed=False), 2.6, "dark", columns=8)
	m.turned(node, "stick.boot", facing(foot - [0, 0, 6], (0, 0, 1)), 0, 0, [(28, 0), (30, 6), (26, 12), (28, 17), (24, 24)], "boot", 32)
	# the flared rest at the grip's foot, wide to starboard and aft
	rest = facing((3598, 313, 687), (0.18, -0.1, 0.975))
	flare = smooth(np.array([(40, -6), (34, 20), (8, 30), (-24, 26), (-37, 6), (-36, -18), (-14, -30), (18, -28)], float), 40)
	column = smooth(np.array([(20, -4), (17, 12), (4, 20), (-12, 18), (-20, 4), (-19, -12), (-7, -20), (10, -18)], float), 40)
	rows = np.array([rest.ring(q, o) for q, o in ((flare * 0.82, -9), (flare * 0.97, -6), (flare, -2), (flare * 0.985, 1.5), (flare * 0.8 + column * 0.2, 4), (flare * 0.45 + column * 0.55, 10), (column * 1.12, 20), (column * 0.8, 22.5))])
	m.loft(node, "stick.rest", rows, "grip", closed=True)
	m.cap(node, "stick.rest.top", rows[-1], "grip", rest.at(0, 0, -100))
	m.cap(node, "stick.rest.foot", rows[0], "grip", rest.at(0, 0, 100))
	# the grip up into the head, leaning forward
	shaft = [((3596, 312, 700), oval(20, 23), 0.10), ((3588, 310, 730), oval(18.5, 22), 0.20), ((3577, 307, 762), oval(18.5, 21), 0.33), ((3566, 304, 790), oval(21, 21), 0.5)]
	sections = [(c, (0.0, 1.0, 0.0), (1, 0, -lean), q) for c, q, lean in shaft]
	body(m, PLAIN, node, "stick.grip", sections, "grip", rows=26)
	f, outline = HEAD, smooth(np.array(STICK, float), 48)
	rows = np.array([f.ring(outline * k + [0, e], o) for k, e, o in ((0.45, -8, -50), (0.76, -5, -46), (0.93, -2, -36), (1.0, 0, -24), (1.0, 0, -6), (0.975, 0, -2), (0.92, 0, -0.4))])
	m.loft(node, "stick.head", rows, "grip", closed=True)
	m.cap(node, "stick.head.face", rows[-1], "grip", f.at(0, 0, -30))
	m.cap(node, "stick.head.back", rows[0], "grip", f.at(0, 0, 0), smooth=True)
	at = lambda p: f.of(np.array(p, float))[:2]
	button(m, "weapon_release", f, *at((3544, 282, 840)), node, 6.4, 5.5, "red")
	u, v = at((3548, 300, 845))
	m.solid(node, "stick.trim.seat", f, kit.rectangle(19, 19, 3) + [u, v], -1, 1.0, "dark", 0.4)
	castle(m, "trim", f, u, v, node, 7.0, 8.0)
	ringed(m, node, "stick.knob", f, *at((3550, 325, 845)), 7.8, 7.5)
	u, v = at((3569, 312, 817))
	hat_(m, "sensor", f, u, v, node, 9.5, 8.5)
	u, v = at((3563, 286, 821))
	for k in (-1, 1):
		m.solid(node, f"stick.rocker.{k}", f, kit.rectangle(17, 13.5, 2) + [u, v + k * 8], -1, 3.2, "grip", 1.0)
		for j in (-1, 0, 1):
			m.solid(node, f"stick.rocker.rib.{k}.{j}", f, kit.rectangle(13, 1.2, 0.3) + [u, v + k * 8 + j * 3.4], 3.0, 4.1, "grip", 0.25)
	ringed(m, node, "stick.rocker.middle", f, u, v, 4.4, 5.4)
	for u, v in ((-3, 24), (28, -14), (2, -40)):
		m.screw(node, f"stick.head.screw.{u}", f, u, v, 2.0, "steel_dark", 0.4)
	# the trigger ahead of it, and the paddle at its foot
	ahead = f.at(4, -34, -36)
	trigger = m.control("trigger", ahead, "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f.at(2, -58, -46), 12))
	line = smooth(np.array([f.at(3, -32, -38), f.at(3, -42, -52), f.at(3, -58, -52), f.at(3, -72, -44), f.at(3, -80, -46)]), 20, closed=False)
	m.tube(trigger, "stick.trigger", line, np.linspace(6.0, 4.4, 20), "grip", columns=14)
	pivot = np.array([3576.0, 309, 698])
	lever = m.control("stick_paddle", pivot, "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=((3542, 303, 724), 11))
	line = smooth(np.array([(3580, 309, 694), (3570, 308, 701), (3559, 306, 713), (3548, 304, 721), (3534, 302, 722)], float), 18, closed=False)
	rows = np.array([[p + np.array([z * 0.8, y * 8, z * 0.6]) for y, z in ((1, 1.5), (-1, 1.5), (-1, -1.5), (1, -1.5))] for p in line])
	m.loft(lever, "stick.paddle", rows, "steel_dark", closed=True, smooth=False)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(lever, f"stick.paddle.{k}", rows[k], "steel_dark", rows[other].mean(0))


def hat_(m, name, face, u, v, node, radius, tall, held=0.0):
	# A round ringed head worked four ways, and a joint a way
	f = face.moved(u, v)
	m.control(f"{name}_vertical", f.middle, "rotate", f.across, [[-1, 0.2], [0, 0], [1, -0.2]], parent=node, momentary=True, grip=(f.at(0, held, tall), radius))      # `held` off its middle where another control stands there
	m.control(f"{name}_lateral", f.middle, "rotate", f.up, [[-1, -0.2], [0, 0], [1, 0.2]], parent=f"{name}_vertical", momentary=True)
	ringed(m, f"{name}_lateral", f"hat.{name}", f, 0, 0, radius, tall)
	return f"{name}_lateral"


def wrist(m):
	# The leather pad for the right wrist on its bracket from the wall's rail
	pad = facing((3714, 330, 694), (0.12, -0.05, 0.99))
	u, v = np.linspace(-1, 1, 19), np.linspace(-1, 1, 13)
	top = np.array([[pad.at(54 * a * (1 - 0.06 * b) * np.sqrt(1 - 0.42 * b * b), 36 * b * np.sqrt(1 - 0.42 * a * a), 13 * (max(1 - a ** 6, 0) * max(1 - b ** 6, 0)) ** 0.5 - 7 * (1 - a * a) * (1 - b * b) + 3 * a * a) for a in u] for b in v])
	m.loft("fixed", "wrist.pad", top, "leather", inside=pad.at(0, 0, -300))
	rim = np.concatenate([top[0], top[1:, -1], top[-1, -2::-1], top[-2:0:-1, 0]])
	under = pad.at(*(0.86 * pad.of(rim)[:, k] for k in (0, 1)), -13)
	m.loft("fixed", "wrist.pad.side", np.array([rim, (rim + under) / 2 + pad.normal * -3 + (rim - pad.middle) * 0.04, under]), "leather", closed=True, inside=pad.at(0, 0, -5))
	m.cap("fixed", "wrist.pad.foot", under, "dark", pad.at(0, 0, 100))
	m.tube("fixed", "wrist.arm", smooth(np.array([(3716, 340, 676), (3722, 362, 668), (3734, 378, 672), (3748, 388, 680)], float), 14, closed=False), 8, "steel_dark", columns=12)
	m.box("fixed", "wrist.lug", (3748, 386, 682), (24, 5, 17), "case", bevel=2)
	# the striped tab on the rail beside it
	tab = toward((3764, 380.0, 672), (-1, 0, 0), (0, 0, 1), (0, -1, 0.2))
	shape = kit.rounded([(-30, 22), (-2, 30), (24, 26), (10, -30), (-14, -34)], 3)
	m.solid("fixed", "wrist.tab", tab, shape, -2, 1.5, "yellow", 0.6, foot=True)
	m.hazard("fixed", "wrist.tab.stripe", tab, shape * 0.95, 1.6, pitch=13)


# --- the throttle ---------------------------------------------------------------------------
GRIP = facing((3642, -315, 841), (0.773, 0.136, 0.619))
THROTTLE = [(-27, -10), (-31, 12), (-29, 33), (-8, 44), (12, 41), (30, 31), (40, 14), (42, -4), (38, -24), (21, -43), (3, -48), (-12, -44)]
AHEAD = unit((-0.977, 0, 0.213))      # it runs level with the console it stands on
TRAVEL = [[-0.1, -14.0], [0.0, 0.0], [0.75, 78.0], [1.0, 104.0]]      # off, idle, full dry, full reheat


def throttle(m):
	# Drawn at its idle stop, where the photos have it with the engines shut down
	node = "throttle"
	m.joint(node, (3700, -328, 690), None, "slide", AHEAD, "cockpit.throttle", [[a, b] for a, b in TRAVEL])
	m.controls[node] = {"flown": True}
	# the rest it carries for the arm: a rounded plate with a dark cloth pad let in, falling away all round
	top = facing((3738, -330, 711), (0.03, -0.02, 1.0))
	to = lambda *rows: np.array([top.of(np.array([s, y, 711.0]))[:2] for s, y in rows])
	outline = smooth(to((3818, -371), (3812, -330), (3795, -303), (3764, -283), (3722, -283), (3680, -288), (3648, -297), (3642, -330), (3650, -366), (3700, -376), (3760, -376)), 56)
	rows = np.array([top.ring(outline * k + [e, 0], o) for k, e, o in ((0.80, 2, -52), (0.90, 1, -40), (0.985, 0, -18), (1.0, 0, -6), (0.985, 0, -1.5), (0.955, 0, 0.0))])
	m.loft(node, "throttle.base", rows, lambda i, j: "worn" if i == 3 and 6 < j < 24 else "case", closed=True)
	m.cap(node, "throttle.base.top", rows[-1], "case", top.at(0, 0, -30))
	m.cap(node, "throttle.base.foot", rows[0], "dark", top.at(0, 0, 0))
	pad = kit.rounded(to((3808, -364), (3800, -316), (3770, -298), (3758, -304), (3758, -364)), [6, 16, 16, 8, 8], 5)
	m.frame(node, "throttle.pad.rim", top, pad * 1.07 + np.mean(pad, 0) * -0.07, pad, -1, 1.2, "case", 0.2, 0.5)
	m.solid(node, "throttle.pad", top, pad * 0.985 + np.mean(pad, 0) * 0.015, -1, 0.8, "cloth", 0.4)
	ringed(m, node, "throttle.dial", top, *top.of(np.array([3706, -301, 712.0]))[:2], 11.5, 13)
	u, v = top.of(np.array([3696, -327, 711.0]))[:2]
	m.frame(node, "throttle.wheel.rim", top, kit.rectangle(17, 27, 3) + [u, v], kit.rectangle(12, 22, 2) + [u, v], -0.5, 1.6, "case", -2, 0.5, "dark")
	m.wheel("throttle_wheel", top, u, v, 19, 10, "knob_dark")
	m.joints["throttle_wheel"]["parent"] = node
	ringed(m, node, "throttle.stud", top, *top.of(np.array([3706, -347, 711.0]))[:2], 5.0, 4.5)
	# the stalk it stands on, down through a slot in the console, the slot closed by bristles
	m.box(node, "throttle.stalk", (3668, -350, 610), (22, 11, 66), "case", bevel=4)
	# the neck, narrowing up into the head
	shaft = [((3672, -331, 706), oval(34, 30), 0.0), ((3668, -329, 722), oval(28, 25), 0.2), ((3662, -326, 748), oval(24, 21), 0.35), ((3654, -322, 780), oval(24, 20), 0.5), ((3646, -319, 802), oval(26, 20), 0.6)]
	body(m, PLAIN, node, "throttle.neck", [(c, (0, 1, 0), (1, 0, -lean), q) for c, q, lean in shaft], "grip", rows=24)
	f, shape = GRIP, smooth(np.array(THROTTLE, float), 48)
	rows = np.array([f.ring(shape * k + [0, e], o) for k, e, o in ((0.42, 2, -46), (0.74, 1, -42), (0.93, 0, -32), (1.0, 0, -20), (1.0, 0, -5), (0.975, 0, -1.5), (0.93, 0, 0.0))])
	m.loft(node, "throttle.head", rows, "grip", closed=True)
	m.cap(node, "throttle.head.face", rows[-1], "grip", f.at(0, 0, -30))
	m.cap(node, "throttle.head.back", rows[0], "grip", f.at(0, 0, 0), smooth=True)
	m.solid(node, "throttle.square", f, kit.rectangle(17, 19, 2) + [-18, 19], -1, 1.6, "grip", 0.8)
	button(m, "throttle_automatic", f, 4, 25, node, 5.8, 5.0, "grip")
	button_ = lambda name, u, v, r: m.turned(node, name, f, u, v, [(r, -0.5), (r, 2.6), (r * 0.7, 3.4)], "steel_dark", 14)
	button_("throttle.stud.high", 16, 23.5, 3.2)
	button_("throttle.stud.low", -2, 11, 3.2)
	ringed(m, node, "throttle.knob.high", f, -14.5, -6, 8.0, 7.0)
	ringed(m, node, "throttle.knob.low", f, -11.4, -24, 6.0, 5.0)
	own = hat_(m, "cursor", f, 22, 5, node, 12.5, 6.0, 11.0)      # the thumb's cursor: a cone with rings, pressed to choose
	press = f.moved(22, 5)
	m.control("cursor_press", press.middle, "slide", press.normal, [[0, 0], [1, -1.6]], parent=own, momentary=True, grip=(press.at(0, 0, 12), 8))
	m.turned("cursor_press", "hat.cursor.cone", press, 0, 0, [(9.6, 4.5), (8.4, 6.0), (7.6, 6.0), (6.6, 8.0), (5.8, 8.0), (4.8, 10.0), (4.0, 10.0), (2.4, 12.6), (1.2, 13.2)], "grip", 26, smooth=False)
	slide = f.moved(6, -17)      # the ribbed slide: the speedbrakes
	m.frame(node, "throttle.slide.rim", slide, kit.rectangle(17, 33, 3), kit.rectangle(13.5, 29, 2), -0.5, 1.2, "grip", -1, 0.4, "dark")
	brake = m.control("throttle_brake", slide.middle, "slide", slide.up, [[-1, -3.4], [0, 0], [1, 3.4]], parent=node, momentary=True, grip=(slide.at(0, 0, 5), 10))
	m.solid(brake, "throttle.slide", slide, kit.rectangle(12.5, 21, 1.5), -1.5, 3.2, "grip", 0.8)
	for k in (-3, -2, -1, 1, 2, 3):
		m.solid(brake, f"throttle.slide.rib.{k}", slide, kit.rectangle(12, 1.5, 0.4) + [0, k * 2.9], 3.0, 5.0, "grip", 0.25)
	side = f.moved(29, -21, 0, 14)      # the rocker with the red dot: chaff and flares
	m.frame(node, "throttle.rocker.rim", side, kit.rectangle(12, 28, 3), kit.rectangle(9, 25, 2), -0.5, 1.0, "grip", -1, 0.4, "dark")
	rocker = m.control("throttle_decoys", side.at(0, 0, 0), "rotate", side.across, [[-1, 0.13], [0, 0], [1, -0.13]], parent=node, momentary=True, grip=(side.at(0, 0, 4), 9))
	m.solid(rocker, "throttle.rocker", side, kit.rectangle(8.4, 24, 1.8), -1.5, 4.4, "steel_dark", 1.4)
	m.flat(rocker, "throttle.rocker.dot", side, kit.circle(1.9, 12) + [0, -7.5], 4.5, "red")
	for u, v in ((2, -38), (-6, -43), (20, -9)):
		m.screw(node, f"throttle.head.screw.{u}", f, u, v, 2.0, "steel_dark", 0.4)


def slot(m):
	# The slot the throttle's stalk runs in, bristled, in a plate level with the console's front
	f = kit.Face((3624, -334, 550), (0, 1, 0), AHEAD)
	m.solid("fixed", "throttle.plate", f, kit.rounded([(54, -88), (54, 96), (-54, 96), (-54, -88)], 4), -40, 0, "case", 1.2)
	panels.slot(m, f, "fixed", "throttle.way", -16, 2, 27, 174)
	for u, v in ((-47, -80), (47, -80), (-47, 4), (47, 4), (-47, 88)):
		m.screw("fixed", f"throttle.plate.screw.{u}.{v}", f, u, v, 3.2)


# --- the pedals -------------------------------------------------------------------------------
def pedals(m):
	# A dark ribbed plate and a heel's ledge each, hung on an arm from the footwell's roof; both ride a frame the switch moves
	s, y, z = 2952.0, 134.0, 404.0
	m.joint("pedal_adjust", (s, 0, z), None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[-1, -45], [0, 0], [1, 95]])
	m.controls["pedal_adjust"] = {"flown": True}
	for side, word in SIDES:
		f = Frame(np.array([s, side * y, z]), 24.0)
		node = f"pedal_{word}"
		m.joint(node, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -32 * side], [1, 32 * side]])
		m.controls[node] = {"flown": True}
		face = toward(f((0, 0, 0)), (0, 1, 0), f.way((0, 0, 1)), (1, 0, 0))
		m.solid(node, f"pedal.{word}", face, kit.rounded([(48, -66), (50, 52), (40, 64), (-40, 64), (-50, 52), (-48, -66)], 8), -9, 0, "steel_dark", 1.6, foot=True)
		for k in range(6):
			m.solid(node, f"pedal.{word}.rib.{k}", face, kit.rectangle(86, 6, 1.5) + [0, 50 - 20 * k], -0.5, 5, "steel_dark", 1.2)
		m.solid(node, f"pedal.{word}.heel", face, kit.rectangle(96, 6, 1) + [0, -64], -9, 32, "steel_dark", 0.9, foot=True)
		for k in (-1, 1):
			m.solid(node, f"pedal.{word}.cheek.{k}", face, kit.rectangle(4, 90, 1) + [k * 50, -10], -9, 14, "steel_dark", 0.9, foot=True)
		m.tube(node, f"pedal.{word}.arm", f(np.array([(-9, 0, 30), (-50, 0, 80), (-70, 0, 170), (-70, 0, 290)], float)), 12, "steel", columns=16)


# --- the gear's handle ---------------------------------------------------------------------------
def gear(m):
	# Two red paddles on one lever at the lower port plate's side, up for up; its throw is guessed
	f = panels.face(panels.FACTS["port_low"]).moved(27, 2)
	m.frame("fixed", "handle.gear.gate", f, kit.rectangle(11, 40, 2), kit.rectangle(6, 34, 2), -0.5, 1.4, "panel", -10, 0.4, "dark")
	m.flat("fixed", "handle.gear.floor", f, kit.rectangle(6.6, 34.6), -9.5, "dark")
	throw = np.radians(24)
	node = m.control("gear", f.at(0, 0, -8), "rotate", -f.across, [[0, -throw], [1, throw]], positions=2, rest=0, grip=(f.at(0, 0, 32), 12))
	m.solid(node, "handle.gear.stem", kit.Face(f.at(0, 0, 0), f.across, f.normal), kit.rectangle(4.4, 46, 1) + [0, 9], -3.4, 3.4, "steel", 0.6, foot=True)
	for side in (-1, 1):
		g = kit.Face(f.at(side * 5.4, 0, 30), f.normal, f.up)
		m.solid(node, f"handle.gear.paddle.{side}", g, kit.rounded([(13, -9), (13, 9), (-11, 7), (-11, -7)], 5), -2.6, 2.6, "red", 1.0, foot=True)
	m.turned(node, "handle.gear.pin", kit.Face(f.at(-9, 0, 26), f.up, f.normal), 0, 0, [(2.4, 0), (2.4, 18)], "steel", 12)


def build(m):
	gear(m)
	stick(m)
	wrist(m)
	throttle(m)
	slot(m)
	pedals(m)
