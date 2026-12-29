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
from cockpit.forms import Frame, body, button, hat, oval, ribbon, smooth, unit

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
	m.joint("stick_pitch", middle, None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.17], [1, 0.145]])      # back and across at once, the grip still clears the seat's handles
	m.joint("stick_roll", middle, "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.12], [1, 0.12]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	rows = []
	for k in range(6):      # the boot's steps, narrowing up the stem
		r, u = 58 - k * 6.2, 5 + k * 10.5
		rows += [(r - 1.5, u), (r, u + 2), (r - 0.8, u + 6.5), (r - 5.0, u + 8.5), (r - 6.0, u + 10.4)]
	m.turned(node, "stick.boot", deck, 0, 0, rows, "rubber", 40)
	m.turned(node, "stick.stem", deck, 0, 0, [(25, 60), (24, 84), (22, 110)], "panel", 28)
	f = Frame(deck.at(0, 0, 100), 0)      # the grip, upright from its collar: a thick foot to the hand's ledge, slim over it, flaring into the head
	grip = [((0, 0, 4), oval(23, 26)), ((1, 0, 24), oval(23, 26)), ((2, 0, 60), oval(22, 26)), ((4, 0, 92), oval(21, 25.5)), ((8, 0, 110), oval(18.5, 23.5)), ((12, 0, 126), oval(15.5, 20.5)), ((15, 0, 150), oval(14.2, 19)), ((16, 0, 176), oval(14, 18.5)), ((14, 0, 196), oval(14, 18.5)), ((8, -1, 212), oval(14.8, 19.5)), ((-3, -2, 227), oval(16, 20.5)), ((-16, -2, 243), oval(19, 22))]
	body(m, f, node, "stick.grip", [(c, ACROSS, (1, 0, 0.0 if k < 9 else -0.12 * (k - 8)), q) for k, (c, q) in enumerate(grip)], "grip", rows=48)

	def skin(high, turn, proud=0.0):
		# A place on the grip and the way it looks, `turn` degrees round from aft toward starboard
		x, y, a, b = (np.interp(high, [c[2] for c, _ in grip], v) for v in ([c[0] for c, _ in grip], [c[1] for c, _ in grip], [q[:, 0].max() for _, q in grip], [q[:, 1].max() for _, q in grip]))
		c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
		c, s = np.sign(c) * np.abs(c) ** (2 / 2.4), np.sign(s) * np.abs(s) ** (2 / 2.4)
		n = unit((np.sign(c) * np.abs(c) ** 1.4 / b, np.sign(s) * np.abs(s) ** 1.4 / a, 0))
		return np.array((x + b * c, y + a * s, high)) + n * proud, n

	def on(high, turn, proud=0.0):
		place, n = skin(high, turn, proud)
		here = kit.Face(f(place), f.way(np.cross((0, 0, 1), n)), (0, 0, 1))
		return here if here.normal @ f.way(n) > 0 else kit.Face(here.middle, -here.across, here.up)
	m.turned(node, "stick.collar", kit.Face(f((0, 0, 0)), (0, 1, 0), (-1, 0, 0)), 0, 0, [(27.5, -4), (29, -1), (29, 6), (27, 9)], "black", 32, smooth=False)
	port = kit.Face(f((3, -21.9, 96)), (-1, 0, 0), (0, 0, 1))
	port = port if port.normal[1] < 0 else kit.Face(port.middle, (1, 0, 0), (0, 0, 1))
	plate(m, node, port, "АВТ\nСТАРТ ТОРМОЗ", 0, 0, 32, 11, 3.0)
	# the head, posed on 509's by its five controls: 53 mm between the red and the silver button. Its aft face looks back and a
	# little up and to starboard; an ear stands out round the release, a lobe under the sensors' cap and another round the wheel
	out, right, up = np.array((0.9815, 0.1672, 0.0936)), np.array((-0.1714, 0.9844, 0.0392)), np.array((-0.0856, -0.0546, 0.9948))
	middle = np.array((3.2, -2.6, 259.5))
	outline = smooth(np.array([(-27, 26.5), (-37.5, 20), (-39.5, 11), (-37.5, 1), (-37.5, -11), (-31, -22), (-21, -25), (-10, -22.5), (0, -21.5), (8, -26), (20, -30), (32, -25), (38, -13), (40, 2), (39.5, 17), (34, 27), (20, 30), (0, 29.5), (-14, 28.5)], float), 60, closed=True)
	rows = [(middle - out * d + up * e, right, up, outline * k) for d, k, e in ((0, 0.93, 0), (2.4, 1.0, 0), (20, 1.02, 0.5), (44, 0.98, 1.5), (60, 0.88, 2), (71, 0.68, 1), (77, 0.36, 0))]
	body(m, f, node, "stick.head", rows, "grip")
	face = kit.Face(f(middle), f.way(right), f.way(up))
	face = face if face.normal[0] > 0 else kit.Face(face.middle, -face.across, face.up)
	top = face.moved(0, 0, 0.4)
	# the release under a hood open toward its foot, the button a stepped silver cap in another, the trim a stepped cone with a
	# white square on it, the sensors' a broad grooved cap on a neck
	turn_ = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	way = np.stack([np.cos(turn_), np.sin(turn_)], 1)
	for name, u, v, r, tall, lean in (("weapon_release", -26.8, 13, 7.6, 7.0, 2.2), ("stick_button", 26, 17, 6.6, 5.0, 1.9)):
		c = top.moved(u, v)
		high = 1.5 + tall * np.clip(np.sin(turn_ - (lean - np.pi / 2)) * 0.75 + 0.55, 0, 1)
		ring = lambda k, o: c.middle + k * (way[:, :1] * c.across + way[:, 1:] * c.up) + np.broadcast_to(o, 40)[:, None] * c.normal
		m.loft(node, f"stick.hood.{name}", np.array([ring(r + 5.0, -4), ring(r + 5.0, high - 1.0), ring(r + 4.4, high), ring(r + 3.2, high), ring(r + 2.6, high - 1.0), ring(r + 2.2, -0.5)]), lambda i, j: "worn" if i in (1, 2) else "grip", closed=True, inside=c.at(0, 0, 2), smooth=False)
		m.flat(node, f"stick.hood.floor.{name}", c, kit.circle(r + 2.4, 28), 0.2, "dark")
	button(m, "weapon_release", top, -26.8, 13, node, 7.4, 7.6, "red", collar=False)
	button(m, "stick_button", top, 26, 17, node, 7.0, 6.0, "metal", collar=False)
	m.turned("stick_button", "button.stick_button.cap", top, 26, 17, [(5.8, 5.6), (5.8, 9.0), (5.2, 9.6), (3.8, 9.6), (3.5, 8.8)], "white", 24, smooth=False)
	cone = top.moved(-0.4, 6.6)
	m.turned(node, "stick.trim.seat", cone, 0, 0, [(14.4, -2), (14.4, 1.8), (13.2, 3.0), (11.2, 3.0), (10.6, 1.0)], "grip", 36, top="dark", smooth=False)
	for a in (45, 135, 225, 315):      # four small lugs round it
		m.solid(node, f"stick.trim.lug.{a}", cone.moved(0, 0, 0, a), kit.rectangle(3.4, 3.4, 0.8) + [0, 13.6], 1.0, 3.6, "grip", 0.6)
	pyramid(m, "trim", cone, node, 16.0, 6, turn=45.0)
	m.solid("trim_lateral", "hat.trim.square", cone.moved(0, 0, 0, 45), kit.rectangle(7.0, 7.0, 0.8), 11.6, 13.6, "white", 0.4)
	m.flat("trim_lateral", "hat.trim.square.middle", cone.moved(0, 0, 0, 45), kit.circle(1.9, 12), 13.65, "dark")
	cap = kit.Face(top.at(-22.5, -9.9, 0), top.across + 0.10 * top.normal, top.up)
	m.turned(node, "stick.sensor.neck", cap, 0, 0, [(15.4, -4), (15.4, 3), (13.6, 5.4), (9, 5.4), (8.6, 3)], "grip", 36, top="dark", smooth=False)
	m.control("sensor_control_vertical", cap.at(0, 0, 1), "rotate", cap.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(cap.at(0, 0, 16), 10.5))
	m.control("sensor_control_lateral", cap.at(0, 0, 1), "rotate", cap.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent="sensor_control_vertical", momentary=True)
	m.turned("sensor_control_lateral", "hat.sensor_control", cap, 0, 0, [(7.2, 3), (7.2, 8.4), (10.6, 9.6), (11.2, 11), (11.2, 16), (10.4, 17)], "grip", 40, smooth=False)
	for r, finish in ((10.5, "worn"), (8.2, "grip"), (6.1, "grip"), (4.1, "grip")):
		m.turned("sensor_control_lateral", f"hat.sensor_control.ring.{r}", cap, 0, 0, [(r, 16.6), (r, 17.5), (r - 0.8, 17.5), (r - 1.2, 16.9)], finish, 34, smooth=False)
	m.turned("sensor_control_lateral", "hat.sensor_control.dot", cap, 0, 0, [(2.5, 16.8), (2.5, 17.9), (1.6, 18.1)], "metal", 16)
	f2 = top.moved(20, -14)      # the manoeuvre wheel, a ribbed drum half sunk in a round well
	m.turned(node, "stick.wheel.seat", f2, 0, 0, [(15.4, -3), (15.4, 2.6), (14.2, 3.8), (12.6, 3.8), (12.0, 0.6)], "grip", 36, top="dark", smooth=False)
	wheel = m.control("stick_manoeuvre", f2.at(0, 0, -4), "rotate", f2.across, [[0, 0.2], [1, 0], [2, -0.2]], parent=node, positions=3, rest=1, grip=(f2.at(0, 0, 6), 10))
	drum = kit.Face(f2.at(-7.5, 0, -4), f2.up, f2.normal)
	drum = drum if drum.normal @ f2.across > 0 else kit.Face(drum.middle, -drum.across, drum.up)
	m.turned(wheel, "stick.wheel", drum, 0, 0, [(9.6, -0.1), (11.4, 0.9), (11.4, 7), (12.0, 7.4), (12.0, 14.2), (9.8, 15.1)], "knob", 40, smooth=False)
	m.flat(wheel, "stick.wheel.end", drum, kit.circle(9.8, 28), 15.1, "knob")
	for k in range(24):
		a = np.radians(15 * k)
		n, along = np.cos(a) * drum.across + np.sin(a) * drum.up, np.cos(a) * drum.up - np.sin(a) * drum.across
		m.box(wheel, f"stick.wheel.rib.{k}", drum.at(12.2 * np.cos(a), 12.2 * np.sin(a), 10.8), (0.8, 3.2, 0.8), "knob", np.array([n, drum.normal, along]), bevel=0.3)
	plate(m, node, top, "МАНЕВР", 26, 3.4, 18, 5.4, 2.8)
	side = kit.Face(f(middle - out * 30 - right * 39.6 - up * 8), f.way(-out), f.way(up))
	side = side if side.normal[1] < 0 else kit.Face(side.middle, -side.across, side.up)
	plate(m, node, side, "УПРАВЛ\nСТРОБОМ", 0, 0, 28, 13, 3.4)
	star = kit.Face(f(middle - out * 26 + right * 40.4 - up * 5), f.way(out), f.way(up))      # a round blank on its starboard side
	star = star if star.normal[1] > 0 else kit.Face(star.middle, -star.across, star.up)
	m.turned(node, "stick.head.blank", star, 0, 0, [(7.6, -1), (7.6, 0.8), (6.6, 1.3), (5.8, 1.3), (5.4, 0.5)], "grip", 28, top="black", smooth=False)
	# the ribbed horn over its front, the paddle off its starboard side and the trigger under it
	foot_ = middle - out * 56 + right * 24
	line = smooth(np.array([foot_ + up * 24, foot_ + up * 36 - out * 2, foot_ + up * 47 - out * 7, foot_ + up * 54 - out * 14]), 15, closed=False)
	ribbon(m, node, "stick.horn", f(line), [f.way(out + up * k) for k in np.linspace(0, 0.9, 15)], 11, "grip", 3.4, 15)
	for k in range(4, 14):
		n = unit(np.cross(np.gradient(line, axis=0)[k], right))
		n = n * np.sign(n @ out)
		m.box(node, f"stick.horn.rib.{k}", f(line[k] + n * 3.6), (0.9, 4.2, 0.8), "grip", np.array([n, right, np.cross(n, right)]), bevel=0.3)
	trigger = m.control("trigger", f(middle - out * 58 - up * 22), "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f(middle - out * 66 - up * 46), 12))
	line = f(smooth(np.array([middle - out * 54 - up * 18, middle - out * 68 - up * 32, middle - out * 69 - up * 50, middle - out * 61 - up * 68, middle - out * 65 - up * 78]), 22, closed=False))
	m.tube(trigger, "stick.trigger", line, np.linspace(6.0, 4.2, 22), "grip", columns=12)
	at = middle - out * 34 + right * 36 + up * 21
	paddle = f(at)
	bar = m.control("stick_view", paddle, "rotate", f.way(up), [[0, 0], [1, 0.14]], parent=node, momentary=True, grip=(f(at + right * 26 - out * 5), 12))
	blade = kit.Face(paddle, f.way(unit(right - out * 0.22)), f.way(up))
	blade = blade if blade.normal @ f.way(out) > 0 else kit.Face(blade.middle, -blade.across, blade.up)
	ahead_ = np.sign(blade.across[1])
	m.solid(bar, "stick.bar", blade, kit.rectangle(47, 13.6, 6, 6) + [ahead_ * 20, 0], -2.2, 2.2, "grip", 1.2)
	# a panel of raised diamonds down its starboard side, the ledge the hand rests on with the ring under it
	high, turn = np.linspace(134, 212, 17), np.linspace(-44, 44, 9)
	lens = 0.35 + 0.65 * np.sqrt(np.sin(np.pi * np.linspace(0.06, 0.94, 17)))      # narrowing to its ends
	inside_ = np.minimum(np.minimum(np.arange(17), np.arange(17)[::-1])[:, None] / 2.0, np.minimum(np.arange(9), np.arange(9)[::-1])[None] / 1.2)
	proud = -1.6 + 4.2 * np.sqrt(np.clip(inside_, 0, 1))      # laid round the grip and sunk into it all along its edge
	pad = np.array([[skin(h, 72 + w * k, d)[0] for w, d in zip(turn, row)] for h, k, row in zip(high, lens, proud)])
	m.loft(node, "stick.palm", f(pad), "knurl", inside=f((10, 0, 170)))
	rest = kit.Face(f((5, 27, 110)), (0, 1, 0), (-1, 0, 0))
	shelf_ = smooth(np.array([(17, -14), (19.5, 2), (15, 16), (2, 21), (-14, 18), (-19, 4), (-18, -12), (0, -18)], float), 34) * 0.84
	m.solid(node, "stick.ledge", rest, shelf_, -9, 6, "grip", 3.0, foot=True)
	m.solid(node, "stick.ledge.lower", rest, shelf_ * 0.93, -20, -10.5, "grip", 2.0, foot=True)
	m.solid(node, "stick.ledge.neck", rest, shelf_ * 0.80, -66, -8, "grip", 2.0, foot=True)
	# the white button under the thumb, on a boss that stands out to port, and the task key's legend
	place, n = skin(187, -52, 2.5)
	thumb = kit.Face(f(place), f.way(np.cross((0, 0, 1), n)), f.way(unit(np.array((0, 0, 1.0)) - 0.25 * n)))
	thumb = thumb if thumb.normal @ f.way(n) > 0 else kit.Face(thumb.middle, -thumb.across, thumb.up)
	m.turned(node, "stick.thumb.boss", thumb, 0, 0, [(13, -14), (11.4, -5), (10.2, -1.6), (10.2, 1.0), (9.4, 1.8), (8.4, 1.8), (8.0, 0.4)], "grip", 32)
	m.flat(node, "stick.thumb.floor", thumb, kit.circle(8.2, 28), 0.5, "dark")
	button(m, "autopilot_off", thumb, 0, 0, node, 6.6, 7.6, "metal", collar=False)
	m.turned("autopilot_off", "button.autopilot_off.cap", thumb, 0, 0, [(5.6, 7.2), (5.6, 8.4), (4.6, 8.8)], "white", 22, smooth=False)
	plate(m, node, on(165, -52, -0.3), "ОБНУЛ\nЗАДАЧ", 0, 0, 15, 8, 2.5)
	# the long lever hooked over the grip's front: autostart and the wheels' brakes
	pivot = f((-29, 0, 101))
	lever = m.control("stick_paddle", pivot, "rotate", (0, 1, 0), [[0, 0], [1, 0.2]], parent=node, momentary=True, grip=(f((-42, 0, 138)), 16))
	m.box(node, "stick.lever.lug", f((-24, 0, 99)), (11, 8, 9), "black", bevel=2.5)
	m.tube(node, "stick.lever.pin", f(np.array([(-29, -12, 101), (-29, 12, 101)])), 5, "metal", columns=14)
	# the finger's rest over it, hooked down to the lug
	line = f(smooth(np.array([(-4, 0, 124), (-16, 0, 125), (-25, 0, 121), (-28, 0, 112), (-27, 0, 103)], float), 20, closed=False))
	m.tube(node, "stick.rest", line, np.linspace(6.6, 4.4, 20), "grip", columns=14)
	line = f(smooth(np.array([(-32, 0, 94), (-34, 0, 110), (-38, 0, 126), (-46, 0, 144), (-55, 0, 155), (-60, 0, 156)], float), 26, closed=False))
	way = np.gradient(line, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	over = np.cross(way, (0, 1.0, 0))
	wide = np.interp(np.linspace(0, 1, 26), [0, 0.3, 0.8, 1], [7, 9, 8, 5])
	rows = np.array([[p + np.array([0, y * w, 0]) + n * z for y, z in ((1, 2.4), (0.8, 3.6), (-0.8, 3.6), (-1, 2.4), (-1, -2.4), (-0.8, -3.4), (0.8, -3.4), (1, -2.4))] for p, n, w in zip(line, over, wide)])
	m.loft(lever, "stick.lever", rows, "black", closed=True, smooth=False)
	m.cap(lever, "stick.lever.a", rows[0], "black", rows[1].mean(0))
	m.cap(lever, "stick.lever.b", rows[-1], "black", rows[-2].mean(0))


# --- the throttle -----------------------------------------------------------------------
PIVOT = np.array([3952.0, -336.0, 440.0])
INNER, OUTER = np.array([4029.0, -330.0, 721.0]), np.array([4073.0, -438.0, 713.0])      # the grip's two ends: their places off 509, how far it points at the camera off its rims' roundness
FOOT = np.array([4000.0, -334.0, 553.0])      # where its stem enters the deck
DECK = (-60.0, 60.0)      # the quadrant's ends fore and aft of the pivot


def deck(y):
	# How high the console's plate stands, how far out
	return 557.0 - (y + 340.0) * 0.599 / 0.801


def quadrant(m):
	# Two curved covers side by side over the console's slope and a lettered band inboard of them, in a dark recess whose inner
	# side the stem moves along (509)
	from cockpit import panels
	f = panels.face(panels.FACTS["port_console"])
	well = kit.rounded([(19, -4), (19, 90), (-73, 90), (-73, -4)], 4)
	m.flat("fixed", "throttle.well", f, well, 0.25, "dark")
	m.frame("fixed", "throttle.well.rim", f, *kit.star(kit.rounded([(22, -7), (22, 92), (-76, 92), (-76, -7)], 5), well), -0.5, 1.4, "panel", 0.2, 0.5)
	for u, v in ((-79, 88), (-79, 30), (-79, -4)):
		m.screw("fixed", f"throttle.well.screw.{v}", f, u, v, 2.8)
	for k, (u0, u1, rise, ends) in enumerate(((-70, -47, 15, (3932, 4014)), (-46, -24, 13, (3932, 4014)), (-23, -9, 7, (3934, 4016)))):
		y0, y1 = (-340 + u * 0.801 for u in (u0, u1))
		rows = []
		for y, drop in ((y0, 40), (y0, 2.5), (y0 + 2.5, 0), (y1 - 2.5, 0), (y1, 2.5), (y1, 40)):
			r = deck(y) - PIVOT[2] + rise
			a = np.linspace(np.arcsin((ends[0] - PIVOT[0]) / r), np.arcsin((ends[1] - PIVOT[0]) / r), 21)
			rows.append(np.stack([PIVOT[0] + (r - drop) * np.sin(a), np.full_like(a, y), PIVOT[2] + (r - drop) * np.cos(a)], -1))
		rows = np.array(rows)
		m.loft("fixed", f"throttle.cover.{k}", rows, "panel", inside=(3960, (y0 + y1) / 2, PIVOT[2]), smooth=False)
		for i, way in ((0, -1), (-1, 1)):
			m.cap("fixed", f"throttle.cover.end.{k}.{way}", rows[:, i], "panel", rows[:, i].mean(0) - np.array([way * 50.0, 0, 0]))
		if k == 2:
			middle, slope = (y0 + y1) / 2, np.array([0, 0.801, -0.599])
			r = deck(middle) - PIVOT[2] + rise
			for j, b in enumerate(np.linspace(np.arcsin((ends[0] + 8 - PIVOT[0]) / r), np.arcsin((3984 - PIVOT[0]) / r), 9)):
				p = PIVOT + [r * np.sin(b), middle - PIVOT[1], r * np.cos(b)]
				m.mark([[(-1.0 if j % 4 else -1.5, 0), (0.4, 0)]], kit.Face(p, slope, (-np.cos(b), 0, np.sin(b))), 3.4)
	m.text("МГ", f, 10, 95, 3.0, out=0.3)
	m.text("Ф", f, -40, 97, 3.0, out=0.3)


def ridge(m, node, name, face, rows, finish, inside=None):
	# Rings on a face at each their own height, closed over
	p = np.array([face.ring(q, o) for q, o in rows])
	m.loft(node, name, p, finish, closed=True, inside=inside, smooth=False)
	return p


def throttle(m):
	node = "throttle_left"
	m.joint(node, PIVOT, None, "rotate", (0, -1, 0), "cockpit.throttle_left", [[-0.1, -0.05], [0, 0], [0.75, 0.33], [1, 0.46]])
	m.controls[node] = {"flown": True}
	quadrant(m)
	axis, long = unit(OUTER - INNER), np.linalg.norm(OUTER - INNER)
	drum = kit.Face(INNER, unit(np.cross((0, 0, 1.0), axis)), np.cross(axis, unit(np.cross((0, 0, 1.0), axis))))
	drum = drum if drum.normal @ axis < 0 else kit.Face(drum.middle, -drum.across, drum.up)      # it looks inboard, at the pilot
	n = 60
	a = np.linspace(0, 2 * np.pi, n, endpoint=False)
	way = np.stack([np.cos(a), np.sin(a)], 1)

	def heart(r, share):
		# The inboard lip's outline: round, its upper and forward lobes drawn out with a dip between them
		k = 1 + share * (0.10 * np.cos(a - 1.75) + 0.06 * np.cos(2 * (a - 0.55)) - 0.05 * np.exp(-((a - 0.95) / 0.22) ** 2))
		return way * (r * k)[:, None] + np.array([4.0, 5.0]) * share
	# the grip from its flared outboard rim: two sleeves, finely knurled, either side of a split, a plain collar, the flared lip
	profile = [(-long, 30.0, 0, "grip"), (-long + 1.5, 31.2, 0, "grip"), (-long + 4, 31.0, 0, "grip"), (-long + 9, 29.0, 0, "grip"), (-long + 16, 27.2, 0, "grip"), (-long + 21, 26.8, 0, "grip"), (-long + 21.8, 27.6, 0, "knurl"), (-65, 27.6, 0, "knurl"), (-64.4, 26.6, 0, "grip"), (-63.6, 25.0, 0, "dark"), (-62, 25.0, 0, "grip"), (-61.2, 26.8, 0, "grip"), (-60.6, 27.8, 0, "knurl"), (-28, 28.0, 0, "knurl"), (-27.2, 27.0, 0, "grip"), (-20, 26.8, 0.05, "grip"), (-13, 27.0, 0.3, "grip"), (-7, 28.0, 0.75, "grip"), (-2.5, 29.4, 1.0, "metal"), (0, 30.0, 1.0, "metal"), (0.4, 29.0, 1.0, "grip"), (-1.5, 27.0, 1.0, "grip"), (-4, 25.6, 0.95, "grip")]
	rows = np.array([drum.ring(heart(r, s), o) for o, r, s, _ in profile])
	m.loft(node, "throttle.drum", rows, lambda i, j: profile[i][3], closed=True, inside=INNER + axis * long / 2, smooth=False)
	m.cap(node, "throttle.drum.end", rows[-1], "black", INNER + axis * 50)
	m.cap(node, "throttle.drum.back", rows[0], "black", INNER)
	m.turned(node, "throttle.drum.boss", kit.Face(OUTER, -drum.across, drum.up), 0, 0, [(20, -1), (20, 2.5), (17, 4)], "grip", 28, smooth=False)
	m.box(node, "throttle.drum.plate", drum.at(-3, 27.6, -41), (13, 5, 1.2), "black", np.array([axis, drum.across, drum.up]), bevel=0.8)
	# the block under the lip, down to the stem: a flat black body whose inboard face carries the switches
	top = INNER - drum.up * 30
	n_ = np.cross(top - FOOT, (1.0, 0, 0))
	n_ = unit(n_ * np.sign(n_[1]))
	block = kit.Face((FOOT + top) / 2, np.cross(unit(top - FOOT), n_), top - FOOT)
	outline = kit.rounded([(1, 92), (0, 56), (2, 22), (3, -18), (1, -46), (-9, -50), (-22, -34), (-43, -4), (-52, 42), (-50, 92)], [6, 14, 10, 8, 4, 4, 8, 14, 16, 8], 4)
	m.solid(node, "throttle.block", block, outline, -25, 0, "grip", 3.0, foot=True)
	m.solid(node, "throttle.block.plate", block, kit.inset(outline[: len(outline)], 6.0) * [1, 0.62] + [0, -8], -0.5, 1.0, "black", 0.5)
	for k, (u, v) in enumerate(((-4, 44), (-47, 70), (-46, 32), (-4, 2), (-32, 8), (-12, -34), (-30, -14))):
		m.screw(node, f"throttle.block.screw.{k}", block, u, v, 2.0, "steel_dark", 0.6)
	stem = [block.at(-8, -30, -11), block.at(-7, -46, -11), FOOT + [0, 0, 0], PIVOT + (FOOT - PIVOT) * 0.55]
	m.tube(node, "throttle.stem", stem, [10, 9, 8.5, 8.5], "grip", columns=18)
	# a stepped square hat for the cursor, and round it its dish and the lettering of its place
	end = drum.moved(-3, 4, -3.6)
	m.turned(node, "throttle.dish", end, 0, 0, [(15.5, -0.5), (15.5, 1.4), (14.2, 2.0), (12.0, 0.6)], "grip", 30, top="dark", smooth=False)
	pyramid(m, "throttle_cursor", end, node)
	panels_rows(m, end, node, 1, -21, "ВИЗИР", 2.6, 0.4)
	button(m, "throttle_button_1", block.moved(-7, 75), 0, 0, node, 6.6, 7.0, "tin")
	for r in (4.8, 2.9):
		f = block.moved(-7, 75, 7.0)
		m.turned("throttle_button_1", f"button.throttle_button_1.ring.{r}", f, 0, 0, [(r, -0.6), (r, 0.5), (r - 0.7, 0.8), (r - 1.2, 0.2)], "tin", 20, smooth=False)
	dial = block.moved(-31, 78)
	m.turned(node, "throttle.dial", dial, 0, 0, [(9.5, -0.5), (9.5, 1.5), (8.2, 2.2), (7.6, 0.8)], "grip", 28, top="black", smooth=False)
	panels_rows(m, dial, node, 1, -13.5, "ПОМЕХА", 2.6, 0.4)
	button(m, "throttle_button_2", block.moved(-41, 51), 0, 0, node, 6.8, 7.0, "tin")
	panels_rows(m, block, node, -21, 53, "СВЯЗЬ", 2.6, 0.4)
	# the white cap of four round holes, worked four ways
	view = block.moved(-21, 20)
	hat(m, "throttle_view", view, 0, 0, node, 5.6, 8, ribbed=False)
	own = "throttle_view_lateral"
	m.turned(own, "hat.throttle_view.cap", view, 0, 0, [(6.6, 6.4), (7.2, 7.2), (7.2, 9.0), (6.4, 9.8)], "white", 28, smooth=False)
	for k in range(4):
		m.flat(own, f"hat.throttle_view.hole.{k}", view, kit.circle(1.75, 12) + 3.6 * np.array([np.cos(np.pi / 4 + k * np.pi / 2), np.sin(np.pi / 4 + k * np.pi / 2)]), 9.95, "dark")
	for word, u, v in (("+", -36, 32), ("−", -8, 12), ("+", -6, 34), ("−", -34, 10)):
		m.text(word, block, u, v, 4.4, node, out=0.5)
	# a short silver-tipped switch where the block runs into its stem
	tip = kit.Face(block.at(-15, -17, 0), block.across, unit(block.up + 0.5 * block.normal))
	m.turned(node, "throttle.switch.nut", tip, 0, 0, [(5.4, -1), (5.4, 2.0), (4.0, 2.8)], "steel_dark", 14, smooth=False)
	m.turned(node, "throttle.switch", tip, 0, 0, [(2.6, 0), (3.0, 7), (4.0, 8.5), (4.0, 14), (3.0, 15.4)], "metal", 16)
	for name, t, drop in (("throttle_paddle_1", 73, 0), ("throttle_paddle_2", 50, 2)):      # two ribbed catches under the grip, for the fingers
		at = INNER + axis * t + np.array([12.0, 0, -22 - drop])
		tab = m.control(name, at, "slide", (0, 0, 1), [[0, 0], [1, 6]], parent=node, momentary=True, grip=(at - [0, 0, 14], 10))
		frame = np.array([unit(np.cross(axis, (0, 0, 1.0))), axis, (0, 0, 1.0)])
		m.box(node, f"throttle.tab.lug.{t}", at + [-4, 0, 1], (5, 7, 5), "black", frame, bevel=1.5)
		m.box(tab, f"throttle.tab.{t}", at - [0, 0, 14], (3.4, 9.4, 16), "black", frame, bevel=1.4)
		side = frame[0] * np.sign(frame[0][0])
		for k in range(9):
			m.box(tab, f"throttle.tab.rib.{t}.{k}", at - [0, 0, 2.4 + 2.9 * k] + side * 3.6, (0.7, 8.4, 0.75), "black", frame)
	knob = drum.at(4, 29, -29)      # the six-sided silver button on its top
	knob = kit.Face(knob, axis, np.cross(drum.up, axis))
	knob = knob if knob.normal[2] > 0 else kit.Face(knob.middle, -knob.across, knob.up)
	m.turned(node, "throttle.top.collar", knob, 0, 0, [(11.5, -5), (11.5, 0), (10.2, 1.4)], "grip", 24, smooth=False)
	button(m, "throttle_top", knob.moved(0, 0, 1), 0, 0, node, 6.0, 5.0, "metal", collar=False)
	m.solid("throttle_top", "button.throttle_top.hexagon", knob, kit.circle(8.4, 6), 1.2, 4.2, "metal", 0.8)


def panels_rows(m, face, node, u, v, words, height, out):
	from cockpit import panels
	panels.rows(m, face, node, u, v, words, height, out=out)


def pyramid(m, name, face, node, wide=15.0, steps=5, turn=0.0):
	# A hat like a stepped square pyramid, worked four ways
	f = face
	m.control(f"{name}_vertical", f.at(0, 0, 1), "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(f.at(0, 0, 8), 8.0))
	m.control(f"{name}_lateral", f.at(0, 0, 1), "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	rows = [(kit.rectangle(wide, wide, 2.0), 0.6)]
	for k in range(steps):
		w = wide * (1 - 0.17 * k)
		rows += [(kit.rectangle(w, w, 1.6), 3.4 + 1.7 * k), (kit.rectangle(w * 0.87, w * 0.87, 1.4), 3.6 + 1.7 * k)]
	p = ridge(m, own, f"hat.{name}", f.moved(0, 0, 0, turn), rows, "steel" if not turn else "grip")
	m.cap(own, f"hat.{name}.top", p[-1], "steel" if not turn else "grip", f.middle)


# --- the pedals --------------------------------------------------------------------------
def pedals(m, at=(3622.0, 150.0, 455.0), reach=(-60.0, 90.0)):
	# Ribbed plates in a grey ladder of a frame each, hung on two links from a shaft and braked by a rod at the toe; both ride a
	# beam the adjuster moves. 509 and the exhibit show the frame's sides, its rungs and the starboard plate's ribs; the
	# links and rods are guessed
	m.joint("pedal_adjust", (at[0], 0, at[2]), None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[-1, reach[0]], [0, 0], [1, reach[1]]])
	m.controls["pedal_adjust"] = {"flown": True}
	for side, word in ((1, "right"), (-1, "left")):
		f = Frame((at[0], side * at[1], at[2]), 24.0)
		slide = f"pedal_{word}"
		m.joint(slide, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -60 * side], [1, 60 * side]])
		m.controls[slide] = {"flown": True}
		face = f.face((0, 0, 0), (0, 1, 0), (0, 0, 1))
		face = face if face.normal[0] > 0 else kit.Face(face.middle, -face.across, face.up)
		m.solid(slide, f"pedal.{word}", face, kit.rounded([(44, -98), (50, 60), (38, 98), (-38, 98), (-50, 60), (-44, -98)], 8), -7, 0, "steel_dark", 1.2, foot=True)
		for k in range(12):
			m.solid(slide, f"pedal.{word}.rib.{k}", face, kit.rectangle(82 - (6 if k == 0 else 0), 6, 2) + [0, 84 - 15.4 * k], -0.5, 4.5, "steel_dark", 1.6)
		for s in (1, -1):      # the frame's sides: channels with holes let into them
			outline = kit.rounded([(s * 60, -112), (s * 60, 104), (s * 51, 112), (s * 51, -112)], 2)
			m.solid(slide, f"pedal.{word}.side.{s}", face, outline, -26, 15, "seat", 1.4, foot=True)
			wall = kit.Face(face.at(s * 60, 0, -6), face.up, face.normal)
			wall = wall if wall.normal @ face.across * s > 0 else kit.Face(wall.middle, -wall.across, wall.up)
			for k in range(5):
				m.turned(slide, f"pedal.{word}.hole.{s}.{k}", wall, (k - 2) * 40, 0, [(10, -0.4), (10, 1.0), (8.4, 1.4), (8.0, 0.2)], "seat", 18, top="dark", smooth=False)
			m.tube(slide, f"pedal.{word}.link.{s}", f(np.array([(6, s * 54, 96), (-20, s * 54, 150), (-34, s * 54, 214)])), [6.5, 6, 6.5], "steel", columns=12)
			m.turned(slide, f"pedal.{word}.pin.{s}", kit.Face(face.at(s * 60, 96, -6), wall.across, wall.up), 0, 0, [(7, -0.5), (7, 4), (4, 4.4), (4, 8)], "metal", 14, smooth=False)
		for k, (v, o) in enumerate(((112, -8), (-112, 0), (0, -20))):      # its rungs
			m.solid(slide, f"pedal.{word}.rung.{k}", face, kit.rectangle(118, 12, 3) + [0, v], o - 7, o + 7, "seat", 1.6, foot=True)
		m.solid(slide, f"pedal.{word}.heel", face, kit.rectangle(104, 7, 1) + [0, -101], -8, 40, "steel_dark", 1.2, foot=True)
		m.solid(slide, f"pedal.{word}.toe", face, kit.rectangle(92, 5, 1) + [0, 96], -6, 13, "steel_dark", 1.0, foot=True)
		m.tube(slide, f"pedal.{word}.shaft", f(np.array([(-34, -62, 214), (-34, 62, 214)], float)), 8.5, "steel", columns=14)
		m.tube(slide, f"pedal.{word}.rod", f(np.array([(-12, 0, 70), (-70, 0, 96), (-150, 0, 118)], float)), [6.0, 9.5, 9.5], "metal", columns=14)
		m.tube(slide, f"pedal.{word}.cylinder", f(np.array([(-72, 0, 97), (-190, 0, 128)], float)), 14, "seat", columns=18)
