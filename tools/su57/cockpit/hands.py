# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the pilot flies by: the stick on its bellows, the one throttle grip for both engines, and the pedals. The stick is
# met by the two solved cockpit photos (13 mm) and its form read off them and inside-cockpit-zvezda-stick; the throttle is
# placed by inside-cockpit-georgen-509-cockpit alone, its slot on the console's plane; the pedals' form is guessed.
# Millimetres. numpy only.
import numpy as np

from cockpit import kit
from cockpit.forms import Frame, body, button, hat, oval, smooth, unit

ACROSS = (0, 1, 0)


def plate(m, node, face, words, u, v, wide, tall, height=2.8):
	# A small black plate with its legend
	m.solid(node, f"stick.plate.{words[:3]}.{u}", face, kit.rectangle(wide, tall, 1.2) + [u, v], -1.0, 0.9, "black", 0.4)
	from cockpit import panels
	panels.rows(m, face, node, u, v, words, height, out=1.05)


def stick(m, base=(3845.0, 0.0, 508.0), lean=17.0):
	# From its bellows' foot on the pedestal, whose top slopes down aft; the stick leans aft over it
	a = np.radians(lean)
	deck = kit.Face(base, (0, 1, 0), (-np.cos(a), 0, np.sin(a)))
	m.solid("fixed", "stick.base", deck.moved(0, 6), kit.rounded([(66, -78), (74, 40), (56, 82), (-56, 82), (-74, 40), (-66, -78)], 8), -16, 5, "panel_light", 1.2)
	for u, v in ((60, -66), (-60, -66), (66, 40), (-66, 40), (50, 80), (-50, 80), (0, 84), (69, -12), (-69, -12)):
		m.screw("fixed", f"stick.base.screw.{u}.{v}", deck.moved(0, 0, 5), u, v, 3.0)
	middle = deck.at(0, 0, 5)
	m.joint("stick_pitch", middle, None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.17], [1, 0.17]])
	m.joint("stick_roll", middle, "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.15], [1, 0.15]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	rows = []
	for k in range(6):      # the boot's steps, narrowing up the stem
		r, u = 58 - k * 6.2, 5 + k * 10.5
		rows += [(r - 1.5, u), (r, u + 2), (r - 0.8, u + 6.5), (r - 5.0, u + 8.5), (r - 6.0, u + 10.4)]
	m.turned(node, "stick.boot", deck, 0, 0, rows, "rubber", 40)
	m.turned(node, "stick.stem", deck, 0, 0, [(25, 60), (24, 84), (22, 110)], "panel", 28)
	f = Frame(deck.at(0, 0, 100), 0)      # the grip, upright from its collar
	grip = [((3, 0, 6), oval(25, 27)), ((4, 0, 24), oval(25, 28)), ((6, 0, 46), oval(23, 25)), ((12, 0, 70), oval(19.5, 21)), ((18, 0, 100), oval(18, 19)), ((22, 0, 130), oval(18, 19)), ((22, 0, 160), oval(18.5, 19.5)), ((18, 0, 184), oval(19.5, 21)), ((9, -1, 206), oval(20, 23)), ((-4, -2, 224), oval(21, 26)), ((-20, -3, 240), oval(25, 31))]
	body(m, f, node, "stick.grip", [(c, ACROSS, (1, 0, 0.0 if k < 6 else -0.12 * (k - 5)), q) for k, (c, q) in enumerate(grip)], "grip", rows=44)
	m.turned(node, "stick.collar", kit.Face(f((3, 0, 0)), (0, 1, 0), (-1, 0, 0)), 0, 0, [(27.5, -4), (29, -1), (29, 6), (27, 9)], "black", 32, smooth=False)
	back = kit.Face(f((26, 0, 34)), (0, 1, 0), f.way(unit((0.10, 0, 1))))      # what is lettered on its aft and port sides
	port = kit.Face(f((5, -26, 30)), (-1, 0, 0), (0, 0, 1))
	port = port if port.normal[1] < 0 else kit.Face(port.middle, (1, 0, 0), (0, 0, 1))
	plate(m, node, port.moved(0, 14), "АВТ\nСТАРТ ТОРМОЗ", 0, 0, 34, 11, 3.0)
	# the head: a rounded box ahead of the grip's top, its aft face looking back and up at the pilot
	out, right = unit((0.86, 0.0, 0.52)), np.array([0.0, 1.0, 0.0])
	up = np.cross(out, right)
	up *= np.sign(up[2])
	middle = np.array((2.0, -4.0, 262.0))
	outline = smooth(np.array([(38, -14), (40, 12), (30, 33), (4, 38), (-26, 34), (-40, 18), (-41, -12), (-34, -32), (-10, -34), (16, -37), (32, -30)], float), 44, closed=True)
	rows = [(middle - out * d + up * e, right, up, outline * k) for d, k, e in ((0, 0.90, 0), (4, 1.0, 0), (30, 1.04, 0), (58, 1.0, 0), (74, 0.86, -1), (83, 0.62, -3), (87, 0.3, -5))]
	body(m, f, node, "stick.head", rows, "grip")
	face = kit.Face(f(middle), f.way(right), f.way(up))
	face = face if face.normal[0] > 0 else kit.Face(face.middle, -face.across, face.up)
	top = face.moved(0, 0, 0.4)
	button(m, "weapon_release", top, -23, 17, node, 7.0, 7.0, "red")
	button(m, "stick_button", top, 23, 17, node, 6.4, 9.0, "white")
	hat(m, "trim", top, 1, 6, node, 7.0, 12)
	hat(m, "sensor_control", kit.Face(top.at(-25, -14, 0), top.across + 0.25 * top.normal, top.up), 0, 0, node, 9.5, 13)
	f2 = top.moved(20, -13)
	m.turned(node, "stick.wheel.seat", f2, 0, 0, [(14, -1), (14, 2), (12, 3), (11.4, 1.0)], "black", 26, top="dark")
	wheel = m.control("stick_manoeuvre", f2.at(0, 0, 1), "rotate", f2.across, [[0, 0.2], [1, 0], [2, -0.2]], parent=node, positions=3, rest=1, grip=(f2.at(0, 0, 5), 9))
	m.solid(wheel, "stick.wheel", f2, kit.rectangle(8, 19, 2), 0, 6.4, "knob", 1.4)
	for k in range(4):
		m.solid(wheel, f"stick.wheel.rib.{k}", f2, kit.rectangle(8, 1.2, 0.4) + [0, (k - 1.5) * 4], 6.0, 7.4, "knob", 0.3)
	plate(m, node, top, "МАНЕВР", 24, 3.6, 19, 5.6, 2.8)
	side = kit.Face(f(middle - out * 36 + np.array([0, -42.2, -6])), f.way(-out), f.way(up))
	side = side if side.normal[1] < 0 else kit.Face(side.middle, -side.across, side.up)
	plate(m, node, side, "УПРАВЛ\nСТРОБОМ", 0, 0, 28, 13, 3.4)
	# the horn over its front, and the trigger under it
	horn = f(np.array([middle - out * 58 + up * 34 + right * 18, middle - out * 60 + up * 50 + right * 18, middle - out * 63 + up * 62 + right * 18]))
	m.tube(node, "stick.horn", horn, [7, 6.4, 5.2], "grip", columns=12)
	trigger = m.control("trigger", f(middle - out * 66 - up * 26), "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f(middle - out * 72 - up * 52), 12))
	line = f(smooth(np.array([middle - out * 62 - up * 24, middle - out * 78 - up * 36, middle - out * 78 - up * 56, middle - out * 68 - up * 76, middle - out * 72 - up * 86]), 22, closed=False))
	m.tube(trigger, "stick.trigger", line, np.linspace(6.0, 4.2, 22), "red", columns=12)
	paddle = f(middle - out * 30 + right * 40 - up * 4)      # a bar off its starboard side
	bar = m.control("stick_view", paddle, "rotate", f.way(up), [[0, 0], [1, 0.14]], parent=node, momentary=True, grip=(paddle + [-24, 20, 0], 10))
	m.loft(bar, "stick.bar", np.array([kit.Face(paddle + [-k * 46, 2 + k * 24, -k * 3], f.way(up), f.way(right)).ring(kit.rectangle(13 - 4 * k, 7 - 3 * k, 2), 0) for k in np.linspace(0, 1, 7)]), "grip", closed=True, smooth=False)
	m.cap(bar, "stick.bar.end", kit.Face(paddle + [-46, 26, -3], f.way(up), f.way(right)).ring(kit.rectangle(9, 4, 2), 0), "grip", paddle)
	# the white button under the thumb and the task key's legend
	thumb = kit.Face(f((20, -20, 168)), f.way(unit((0.72, 0.70, 0))), (0, 0, 1))
	thumb = thumb if thumb.normal[1] < 0 else kit.Face(thumb.middle, -thumb.across, thumb.up)
	button(m, "autopilot_off", thumb, 0, 0, node, 7.6, 6.0, "white")
	plate(m, node, thumb.moved(0, -17, 1.0), "ОБНУЛ\nЗАДАЧ", 0, 0, 18, 9, 2.7)
	# the long lever hooked over the grip's front: autostart and the wheels' brakes
	pivot = f((-26, 0, 34))
	lever = m.control("stick_paddle", pivot, "rotate", (0, 1, 0), [[0, 0], [1, 0.2]], parent=node, momentary=True, grip=(f((-60, 0, 78)), 16))
	m.box(node, "stick.lever.lug", f((-28, 0, 32)), (12, 9, 10), "black", bevel=2.5)
	m.tube(node, "stick.lever.pin", f(np.array([(-32, -12, 34), (-32, 12, 34)])), 5, "metal", columns=14)
	line = f(smooth(np.array([(-32, 0, 30), (-44, 0, 40), (-50, 0, 60), (-54, 0, 84), (-66, 0, 104), (-82, 0, 112)], float), 26, closed=False))
	way = np.gradient(line, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	over = np.cross(way, (0, 1.0, 0))
	wide = np.interp(np.linspace(0, 1, 26), [0, 0.3, 0.8, 1], [7, 9.5, 9, 5])
	rows = np.array([[p + np.array([0, y * w, 0]) + n * z for y, z in ((1, 2.4), (0.8, 3.6), (-0.8, 3.6), (-1, 2.4), (-1, -2.4), (-0.8, -3.4), (0.8, -3.4), (1, -2.4))] for p, n, w in zip(line, over, wide)])
	m.loft(lever, "stick.lever", rows, "black", closed=True, smooth=False)
	m.cap(lever, "stick.lever.a", rows[0], "black", rows[1].mean(0))
	m.cap(lever, "stick.lever.b", rows[-1], "black", rows[-2].mean(0))


# --- the throttle -----------------------------------------------------------------------
PIVOT = np.array([3952.0, -362.0, 440.0])
INNER, OUTER = np.array([4025.0, -338.0, 716.0]), np.array([4080.0, -424.0, 722.0])      # the drum's two ends, off 509


def throttle(m):
	node = "throttle_left"
	m.joint(node, PIVOT, None, "rotate", (0, -1, 0), "cockpit.throttle_left", [[-0.1, -0.05], [0, 0], [0.75, 0.33], [1, 0.46]])
	m.controls[node] = {"flown": True}
	# the quadrant's cover, a shallow drum let into the console, its slot, and a scale beside it
	a = np.linspace(-0.62, 0.62, 25)
	arc = lambda r, y: np.stack([PIVOT[0] + r * np.sin(a), np.full_like(a, y), PIVOT[2] + r * np.cos(a)], -1)
	for k, (y0, y1, r) in enumerate(((-452, -374, 146), (-350, -300, 146), (-300, -276, 138))):
		rows = np.array([arc(r - 30, y0), arc(r - 3, y0), arc(r, y0 + 3), arc(r, y1 - 3), arc(r - 3, y1), arc(r - 30, y1)])
		m.loft("fixed", f"throttle.cover.{k}", rows, "panel", inside=PIVOT + [0, (y0 + y1) / 2 - PIVOT[1], 0], smooth=False)
	rows = np.array([arc(141, -375), arc(141, -349)])
	m.loft("fixed", "throttle.slot", rows, "dark", inside=PIVOT, smooth=False)
	for k, b in list(enumerate(np.linspace(-0.5, 0.5, 11)))[2:]:      # the first two would lie under the forward panel
		p = PIVOT + [138.2 * np.sin(b), 74, 138.2 * np.cos(b)]
		m.mark([[(-1.6, 0), (1.6, 0)]], kit.Face(p, (0, 1, 0), (-np.cos(b), 0, np.sin(b))), 3.4 if k % 5 else 5.0)
	# the arm up from the slot, broadening to a block of switches under the drum's inboard end
	axis = unit(OUTER - INNER)
	drum = kit.Face(INNER, unit(np.cross((0, 0, 1.0), axis)), np.cross(axis, unit(np.cross((0, 0, 1.0), axis))))
	drum = drum if drum.normal @ axis < 0 else kit.Face(drum.middle, -drum.across, drum.up)      # it looks inboard, at the pilot
	low, high = np.array([3980.0, -362.0, 572.0]), INNER + [0, -4, -18]
	aft = unit((1.0, 0.25, 0.1))
	rows = np.array([[p + aft * x * d + np.array([0.0, 1.0, 0.0]) * y * w for x, y in ((1, 0.7), (0.8, 1), (-0.8, 1), (-1, 0.7), (-1, -0.7), (-0.8, -1), (0.8, -1), (1, -0.7))] for p, d, w in ((low, 10, 9), (low + (high - low) * 0.18, 11, 10), (low + (high - low) * 0.3, 19, 13), (low + (high - low) * 0.75, 22, 15), (high, 20, 15))])
	m.loft(node, "throttle.arm", rows, "grip", closed=True, smooth=False)
	m.cap(node, "throttle.arm.top", rows[-1], "grip", rows[-2].mean(0))
	m.cap(node, "throttle.arm.foot", rows[0], "grip", rows[1].mean(0))
	long = np.linalg.norm(OUTER - INNER)
	profile = [(33, 0), (37, -1), (39.5, -4), (39.5, -8), (36.5, -12), (35.5, -30), (36.5, -48), (34.2, -49.5), (34.2, -51.5), (36.5, -53), (37.5, -76), (37, -92), (38.5, -95), (38.5, -99), (34, -long)]
	m.turned(node, "throttle.drum", drum, 0, 0, [(r, o) for r, o in profile[::-1]], "grip", 48, top="black", smooth=False)
	m.turned(node, "throttle.rim", drum, 0, 0, [(39.8, -7.6), (39.8, -4.4), (37.3, -0.7)], "metal", 48, top="black", smooth=False)
	m.cap(node, "throttle.drum.back", drum.ring(kit.circle(34, 48), -long), "black", INNER)
	# on the drum's end: the cursor's five-sided hat, a grey button; on the block below: a grey button, a hat of four ways, more keys
	end = drum.moved(0, 0, 0.2)
	hat(m, "throttle_cursor", end, 4, 12, node, 8.0, 12)
	block = kit.Face(low + (high - low) * 0.72 + aft * 0 + np.array([0, 15.2, 0]), drum.across, high - low)
	block = block if block.normal[1] > 0 else kit.Face(block.middle, -block.across, block.up)
	aftward = kit.Face(low + (high - low) * 0.6 + aft * 21.5, (0, 1, 0), high - low)
	aftward = aftward if aftward.normal[0] > 0 else kit.Face(aftward.middle, -aftward.across, aftward.up)
	button(m, "throttle_button_1", end, -14, -13, node, 7.0, 7.0, "tin")
	button(m, "throttle_button_2", aftward, -2, 0, node, 7.0, 6.0, "tin")
	hat(m, "throttle_view", block, 0, -26, node, 6.5, 10)
	for k, (u, v) in enumerate(((-9, 4), (9, 4))):
		m.turned(node, f"throttle.stud.{k}", block, u, v, [(5.5, -1), (5.5, 2), (4.4, 3)], "black", 18)
	m.text("+", block, -9, 4, 5.0, node, out=3.1)
	m.text("−", block, 9, 4, 5.0, node, out=3.1)
	for name, u, y in (("throttle_paddle_1", -12, -70), ("throttle_paddle_2", 12, -70)):      # two flat catches ahead of the drum's foot
		at = INNER + axis * -y * 0.8 + np.array([-8 + u, 0, -40])
		tab = m.control(name, at, "slide", (0, 0, 1), [[0, 0], [1, 6]], parent=node, momentary=True, grip=(at - [0, 0, 12], 10))
		m.box(tab, f"throttle.tab.{u}", at - [0, 0, 14], (9, 12, 16), "black", bevel=2)
		for k in range(4):
			m.box(tab, f"throttle.tab.rib.{u}.{k}", at + [9.6, 0, -6 - 5 * k], (0.8, 11, 0.9), "black")
	knob = kit.Face((INNER + OUTER) / 2 + [-8, 0, 36], (0, 1, 0), (-1, 0, 0))      # the round button on the drum's top, off 509
	knob = knob if knob.normal[2] > 0 else kit.Face(knob.middle, -knob.across, knob.up)
	button(m, "throttle_top", knob, 0, 0, node, 7.0, 6.0, "metal")


# --- the pedals --------------------------------------------------------------------------
def pedals(m, at=(3622.0, 150.0, 455.0), reach=(-60.0, 90.0)):
	# Dark ribbed plates hung from above on an arm each, their heels on the floor's rail; both ride a beam the adjuster moves
	m.joint("pedal_adjust", (at[0], 0, at[2]), None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[-1, reach[0]], [0, 0], [1, reach[1]]])
	m.controls["pedal_adjust"] = {"flown": True}
	for side, word in ((1, "right"), (-1, "left")):
		f = Frame((at[0], side * at[1], at[2]), 24.0)
		slide = f"pedal_{word}"
		m.joint(slide, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -60 * side], [1, 60 * side]])
		m.controls[slide] = {"flown": True}
		face = f.face((0, 0, 0), (0, 1, 0), (0, 0, 1))
		face = face if face.normal[0] > 0 else kit.Face(face.middle, -face.across, face.up)
		m.solid(slide, f"pedal.{word}", face, kit.rounded([(44, -98), (54, 60), (40, 100), (-40, 100), (-54, 60), (-44, -98)], 8), -8, 0, "black", 1.2, foot=True)
		for k in range(7):
			m.solid(slide, f"pedal.{word}.rib.{k}", face, kit.rectangle(84, 5, 1.5) + [0, 78 - 24 * k], -0.5, 4, "steel_dark", 1.0)
		for s in (1, -1):
			m.solid(slide, f"pedal.{word}.rim.{s}", face, kit.rectangle(5, 170, 2) + [s * 46, -8], -8, 12, "black", 1.2, foot=True)
		m.solid(slide, f"pedal.{word}.heel", face, kit.rectangle(100, 6, 1) + [0, -99], -8, 42, "black", 1.2, foot=True)
		m.tube(slide, f"pedal.{word}.arm", f(np.array([(-10, 0, 60), (-60, 0, 100), (-150, 0, 120)])), [12, 12, 12], "steel", columns=16)
