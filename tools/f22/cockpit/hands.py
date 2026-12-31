# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the hands and feet work: the side stick on the starboard console and the forearm's rest behind it, the throttles'
# two-part grip on the port one, the pedals, the landing gear's lever and the placards on the sill. Places are cast from
# mit-slides p. 3 to about 0.6 in, the stick's travel is cited (mit-transcript: half an inch aft and to either side, a
# quarter forward); the forms are read off the same slide, and the pedals, the grip's far side and what each hat does are
# guessed, after the F-16's (../../f16/cockpit/hands.py). Inches in, millimetres out. numpy only.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit import place
from cockpit.forms import SIDES, Frame, body, button, castle, oval, smooth, unit

I = kit.I
ACROSS = (0, 1, 0)


def toward(middle, across, up, way):
	# A face that looks the way it is asked to
	f = kit.Face(middle, across, up)
	return f if f.normal @ np.asarray(way, float) > 0 else kit.Face(f.middle, -f.across, f.up)


def pale(m, name, face, u, v, node, radius=8.5, tall=8.0):
	# A pale round hat worked four ways, dished, on a dark collar
	f = face.moved(u, v)
	m.turned(node, f"hat.{name}.seat", f, 0, 0, [(radius * 1.12, -1), (radius * 1.12, 1.0), (radius * 0.8, 1.6)], "black", 24)
	m.control(f"{name}_vertical", f.middle, "rotate", f.across, [[-1, 0.21], [0, 0], [1, -0.21]], parent=node, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.middle, "rotate", f.up, [[-1, -0.21], [0, 0], [1, 0.21]], parent=f"{name}_vertical", momentary=True)
	own = f"{name}_lateral"
	m.turned(own, f"hat.{name}", f, 0, 0, [(radius * 0.45, 0.5), (radius * 0.45, tall * 0.4), (radius * 0.92, tall * 0.55), (radius, tall * 0.8), (radius * 0.9, tall), (radius * 0.7, tall * 1.02), (radius * 0.25, tall * 0.88)], "hat_pale", 26)


# --- the stick ---------------------------------------------------------------------------
STICK = np.array([150.1, 15.1, 20.9])      # its foot, on the console
REST = np.array([149.35, 14.9, 24.6])      # the grip's, on the hand's rest: a grey oval set out to starboard of it
TOP = np.array([149.2, 14.92, 31.5])      # the shaft's: its head hangs over to port


def stick(m):
	foot, flange = STICK * I, REST * I
	reach = 7.4      # from its foot to the middle of the hand, inches: what the cited travel is taken at
	m.joint("stick_pitch", foot, None, "rotate", (0, 1, 0), "cockpit.pitch", [[-1, -0.25 / reach], [0, 0], [1, 0.5 / reach]])
	m.joint("stick_roll", foot, "stick_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[-1, -0.5 / reach], [1, 0.5 / reach]])
	for name in ("stick_pitch", "stick_roll"):
		m.controls[name] = {"flown": True}
	node = "stick_roll"
	c = panels.face(panels.FACTS["console_right_middle"])
	u, v, _ = c.of(foot)
	deck = c.moved(u, v)
	m.turned("fixed", "stick.mount", deck, 0, 0, [(48, -0.5), (48, 2.2), (45.5, 3.6), (41, 3.6), (40, 1.6)], "black", 48, smooth=False)
	for k in range(8):
		a = np.pi / 4 * k + 0.3
		m.screw("fixed", f"stick.mount.screw.{k}", deck.moved(0, 0, 3.4), 43.3 * np.cos(a), 43.3 * np.sin(a), 1.9, "steel_dark")
	axis = unit(flange - foot)
	column = toward(foot, ACROSS, np.cross(axis, ACROSS), axis)
	long = np.linalg.norm(flange - foot)
	rows = [(39, -8), (38.5, 1)]      # its black ringed boot: broad low pleats, narrowing up under the rest
	for k in range(7):
		t = k / 6
		r, u = 38 - 16 * t ** 0.8, 2 + (long - 16) * t ** 1.15
		rise = (long - 16) * (min(1, (k + 1) / 6) ** 1.15 - t ** 1.15) if k < 6 else 8
		rows += [(r, u), (r + 1.5, u + rise * 0.3), (r + 0.6, u + rise * 0.6), (r - 4.5, u + rise * 0.8)]
	m.turned(node, "stick.boot", column, 0, 0, rows, "boot", 48)
	f = Frame(flange, 0)
	low = unit((0, 1, -0.3))      # it falls away to starboard
	rows = [((0, 24 + 0.6 * d, -13 + d - 7), low, (1, 0, 0), oval(37 * k, 22 * k, 2.0, 44)) for d, k in ((-9, 0.5), (-5, 0.78), (-2, 0.95), (0, 1.0), (3, 1.0), (4.6, 0.96), (5.6, 0.86))]
	body(m, f, node, "stick.rest", rows, "grip")
	lean = (TOP - REST) * I
	at = lambda t, aft=0.0, out=0.0: (lean[0] * t + aft, lean[1] * t + out, lean[2] * t)
	shapes = ((-0.10, 13, 16, 3, 0), (0.02, 12.5, 16, 3, 0), (0.10, 11.5, 15, 2, 0), (0.24, 10.6, 14.5, 0, 0.5), (0.42, 10.4, 15, -2, 1), (0.58, 10.6, 15, -2, 1), (0.70, 11.4, 16, -2, 0), (0.82, 14.5, 19.5, -3, -5), (0.92, 20, 22.5, -4, -10))
	body(m, f, node, "stick.grip", [(at(t, aft, side), ACROSS, (1, 0, -0.05), oval(a, b)) for t, a, b, aft, side in shapes], "grip", rows=40)
	# the head: a rounded block, its aft face turned up to the pilot, three pale hats and a red button on it
	out = unit((0.72, -0.16, 0.68))
	right = unit(np.array([0.0, 1.0, 0.0]) - out * out[1])
	up = np.cross(out, right)
	up *= np.sign(up[2])
	centre = np.array(at(0.985, 0, -13)) - out * 6
	outline = smooth(np.array([(27, -14), (29, 4), (24, 20), (8, 27), (-12, 25), (-25, 14), (-28, -4), (-20, -20), (0, -27), (18, -24)], float), 44, closed=True)
	rows = [(centre - out * d + up * e, right, up, outline * k) for d, k, e in ((0, 0.86, 0), (2.5, 0.97, 0), (8, 1.0, 0), (20, 0.96, 0), (30, 0.82, -2), (38, 0.58, -4), (42, 0.32, -5))]
	body(m, f, node, "stick.head", rows, "grip")
	top = toward(f(centre), f.way(right), f.way(up), f.way(out)).moved(0, 0, 0.3)
	pale(m, "trim", top, 15, 11.5, node, 9.5, 9)
	pale(m, "target_management", top, -16.5, -10, node, 8.0, 8)
	pale(m, "display_management", top, 7.5, -13, node, 8.0, 8)
	button(m, "weapon_release", top, -8, 10, node, 6.0, 6.5, "red")
	# a paddle standing up the shaft's port side, a white button at its head
	pivot = f(at(0.08, -4, -10))
	lever = m.control("paddle", pivot, "rotate", (0, 1, 0), [[0, 0], [1, 0.12]], parent=node, momentary=True, grip=(f(at(0.34, -9, -18)), 12))
	line = smooth(np.array([at(0.0, -3, -6), at(0.18, -6, -13.5), at(0.36, -8, -18.5), at(0.52, -9, -26)], float), 20, closed=False)
	rows = np.array([f(p + np.array([(z, y, 0) for y, z in ((6.2, -7), (6.2, 7), (4.6, 9), (-4.6, 9), (-6.2, 7), (-6.2, -7), (-4.6, -9), (4.6, -9))], float)) for p in line])
	m.loft(lever, "stick.paddle", rows, "grip", closed=True, smooth=False)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(lever, f"stick.paddle.{k}", rows[k], "grip", rows[other].mean(0))
	thumb = toward(f(at(0.52, -1, -27)), (0, 1, 0), (0, 0, 1), (1, -0.4, 0.4))
	thumb = kit.Face(thumb.middle, thumb.across, np.cross(unit((0.75, -0.3, 0.6)), thumb.across))
	thumb = thumb if thumb.normal[0] > 0 else kit.Face(thumb.middle, thumb.across, -thumb.up)
	m.solid(node, "stick.lug", thumb, kit.rectangle(18, 18, 3), -14, 0, "grip", 1.6, foot=True)
	button(m, "expand", thumb, 0, 0, node, 7.2, 6.0, "hat_pale")
	trigger = m.control("trigger", f(at(0.90, -20, 0)), "rotate", (0, 1, 0), [[0, 0], [1, 0.16]], parent=node, momentary=True, grip=(f(at(0.78, -34, 0)), 11))
	line = f(smooth(np.array([at(0.88, -20), at(0.84, -36), at(0.74, -38), at(0.64, -29), at(0.58, -32)], float), 20, closed=False))
	m.tube(trigger, "stick.trigger", line, np.linspace(5.6, 4.2, 20), "grip", columns=12)


def rest(m):
	# The forearm's rest behind it, folded low: a black pad on a post, and the thinner arm that carries it across to a clamp
	c = panels.face(panels.FACTS["console_right_middle"])
	base = c.moved(0, 0.1 * I)
	node = m.control("armrest", base.middle, "slide", base.normal, [[0, 0], [1, 22]], positions=2, rest=0, grip=(base.at(-1.2 * I, 0, 0.9 * I), 22))
	for k, (x, wide) in enumerate(((-1.5, 0.5), (2.2, 0.42))):
		m.solid("fixed", f"armrest.clamp.{k}", base, kit.rounded(np.array([(wide, -0.55), (wide, 0.55), (-wide, 0.55), (-wide, -0.55)]) * I, 3) + [x * I, 0], -0.5, (0.34, 0.62)[k] * I, "black", 1.4)
		m.turned(node, f"armrest.post.{k}", base, x * I, 0, [(5, -18), (5, 0.6 * I)], "steel_dark", 16)
	m.solid(node, "armrest.arm", base, kit.rounded(np.array([(2.45, -0.32), (2.45, 0.32), (-1.0, 0.38), (-1.0, -0.38)]) * I, 4), 0.4 * I, 0.78 * I, "black", 2.0, foot=True)
	pad = kit.Face(base.at(-1.35 * I, 0, 0.45 * I), base.across - base.normal * 0.07, base.up)
	m.solid(node, "armrest.pad", pad, kit.rounded(np.array([(1.05, -0.62), (1.0, 0.72), (-1.05, 0.66), (-1.1, -0.7)]) * I, 9), 0, 0.62 * I, "boot", 5.0, foot=True, smooth=False)


# --- the throttles ---------------------------------------------------------------------------
GRIP = np.array([155.6, 0, 25.6])      # the drum's middle fore and aft and up, at idle: as the slide's jet stands, shut down
ENDS = (-17.6, -15.12, -15.02, -12.9)      # the port half's two ends, then the starboard's
TRAVEL = [[-0.1, 0.8], [0.0, 0.0], [0.75, -5.2], [1.0, -6.6]]      # off, idle, full dry, full reheat: how far aft, inches; the slot allows it, the stops are guessed
SLOT = (147.8, 158.0)


def throttles(m):
	c = panels.face(panels.FACTS["console_left_front"])
	on = lambda s, y: float((c.middle[2] - (s * I - c.middle[0]) * c.normal[0] / c.normal[2]) / I)      # the console's height there
	# the plate they run in, its slot, and the detents' scale beside it
	plate = [(-0.95, 8.55), (3.3, 8.55), (3.3, -0.7), (-3.0, -0.7), (-3.0, 5.2)]
	m.solid("fixed", "tray.throttle", c.moved(0, 0, -0.12 * I), np.array(plate[::-1]) * I, -0.4 * I, 0, "console", 0.8)
	inlay = [(-3.0, -0.6), (-3.0, 5.2), (-2.3, 6.1), (2.95, 6.1), (2.95, -0.6)]      # black under the grip and round its slot
	m.solid("fixed", "tray.throttle.inlay", c.moved(0, 0, -0.12 * I), np.array(inlay) * I, -0.5, 0.05 * I, "black", 0.4)
	for tag, a, b, y0, y1 in (("in", SLOT[0], SLOT[1], -11.55, -11.4), ("out", SLOT[0], SLOT[1], -13.0, -12.85)):
		rows = np.array([[(s, y, on(s, y) + z) for s in (a, b)] for y, z in ((y0, -0.1), (y0, 0.1), (y1, 0.1), (y1, -0.1))])
		m.loft("fixed", f"throttle.rail.{tag}", rows * I, "steel_dark", facing=(0, 0, 1), smooth=False)
	m.loft("fixed", "throttle.slot", np.array([[(s, y, on(s, y) - 0.06) for s in SLOT] for y in (-12.85, -11.55)]) * I, "dark", facing=(0, 0, 1), smooth=False)
	for words, s in (("OFF", 158.6), ("IDLE", 155.9), ("MIL", 150.4), ("MAX", 148.6)):
		x = c.of(np.array([s, -11.75, on(s, 0)]) * I)
		m.text(words, c, 3.0 * I - 2, x[1], 0.085 * I, out=0.2)
	n = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	for k, (word, low, high) in enumerate((("left", ENDS[0], ENDS[1]), ("right", ENDS[2], ENDS[3]))):
		node = f"throttle_{word}"
		m.joint(node, np.array([GRIP[0], (low + high) / 2, GRIP[2]]) * I, None, "slide", (1, 0, 0), "cockpit.throttle", [[a, b * I] for a, b in TRAVEL])
		m.controls[node] = {"flown": True}
		drum = lambda y, r: np.stack([GRIP[0] * I + np.cos(n) * r * 1.12, np.full(40, y * I), GRIP[2] * I + np.sin(n) * r * 0.96], 1)
		full = 1.42 * I
		inner, outer = (0.985, 0.9) if word == "right" else (1.0, 0.94)      # the seam's side stays full, the free ends round off
		ends = [(low, 0.80), (low + 0.09, 0.93), (low + 0.3, 1.0), (high - 0.06, 1.0), (high, 0.97)] if word == "left" else [(low, 0.97), (low + 0.06, 1.0), (high - 0.35, 1.0), (high - 0.09, 0.95), (high, 0.84)]
		rows = np.array([drum(y, full * r * (inner if y < -14 else outer) if word == "right" else full * r) for y, r in ends])
		m.loft(node, f"throttle.grip.{word}", rows, "throttle", closed=True, inside=np.array([GRIP[0], (low + high) / 2, GRIP[2]]) * I)
		for i in (0, -1):
			m.cap(node, f"throttle.grip.{word}.{i}", rows[i], "throttle", np.array([GRIP[0], (low + high) / 2, GRIP[2]]) * I)
		# each its own arm out of the slot, the port one cranked under its neighbour
		y = -12.48 if word == "left" else -11.92
		line = [(GRIP[0] + 0.3, y, 19.9), (GRIP[0] + 0.3, y, 21.6)] + ([(GRIP[0] + 0.3, -13.2, 22.9), (GRIP[0] + 0.2, -15.6, 23.6), (GRIP[0], -16.2, 24.8)] if word == "left" else [(GRIP[0] + 0.3, -12.3, 22.8), (GRIP[0] + 0.1, -13.4, 24.0), (GRIP[0], -13.7, 25.0)])
		p = smooth(np.array(line) * I, 22, closed=False)
		rows = np.array([q + np.array([(a * 13, b * 5.5, 0) for a, b in ((1, -0.7), (1, 0.7), (0.8, 1), (-0.8, 1), (-1, 0.7), (-1, -0.7), (-0.8, -1), (0.8, -1))]) for q in p])
		m.loft(node, f"throttle.arm.{word}", rows, "steel_dark", closed=True, smooth=False)
	right, left = "throttle_right", "throttle_left"
	end = toward(np.array([GRIP[0], ENDS[3] + 0.02, GRIP[2]]) * I, (-1, 0, 0), (0, 0, 1), (0, 1, 0))      # the thumb's: up its face is up, across it aft or fore as it looks inboard
	pale(m, "throttle_cursor", end, 14 * end.across[0] * -1, 16, right, 8.0, 9)
	pale(m, "throttle_radio", end, -4 * end.across[0], 0, right, 7.5, 9)
	pale(m, "throttle_sensor", end, -18 * end.across[0] * -1, -12, right, 7.0, 9)
	ahead = lambda y, node: toward(np.array([GRIP[0] - 1.42 * 1.12 * 0.80, y, GRIP[2] + 1.42 * 0.96 * 0.6]) * I, ACROSS, (0.75, 0, 1), (-1, 0, 0.75))
	for name, y, node in (("throttle_dogfight", -17.0, left), ("throttle_countermeasures", -15.9, left), ("throttle_speedbrake", -14.4, right), ("throttle_zoom", -13.45, right)):      # the fingers', along its front
		g = ahead(y, node)
		tab = m.control(name, g.middle, "slide", g.across, [[-1, -3.5], [0, 0], [1, 3.5]], parent=node, momentary=True, grip=(g.at(0, 0, 5), 8))
		m.solid(node, f"throttle.seat.{name}", g, kit.rectangle(21, 13, 2.5), -5, 1.2, "black", 0.6)
		m.solid(tab, f"throttle.switch.{name}", g, kit.rounded([(6.5, -4.2), (6.5, 4.2), (-6.5, 4.2), (-6.5, -4.2)], 2), 0, 7, "hat_pale", 1.6)
	for name, y, node in (("throttle_cage", -15.55, left), ("throttle_hold", -13.35, right)):      # and two buttons low on its back
		g = toward(np.array([GRIP[0] + 1.42 * 1.12 * 0.84, y, GRIP[2] - 1.42 * 0.96 * 0.50]) * I, ACROSS, (0.5, 0, 0.84), (0.84, 0, -0.5))
		button(m, name, g, 0, 0, node, 6.0, 6.5, "hat_pale", low=-6)      # its collar sunk where the grip rounds away


# --- the pedals -------------------------------------------------------------------------------
PEDAL = np.array([125.5, 7.75, 15.6])      # 37 in ahead of the seat, as the F-16's stand


def pedals(m, reach=(-3.2, 2.6)):
	m.joint("pedal_adjust", PEDAL * [1, 0, 1] * I, None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[-1, reach[0] * I], [0, 0], [1, reach[1] * I]])
	m.controls["pedal_adjust"] = {"flown": True}
	for side, word in SIDES:
		f = Frame(PEDAL * [1, side, 1] * I, 22.0)
		node = f"pedal_{word}"
		m.joint(node, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -32 * side], [1, 32 * side]])
		m.controls[node] = {"flown": True}
		face = toward(f((0, 0, 0)), ACROSS, f.way((0, 0, 1)), (1, 0, 0))
		m.solid(node, f"pedal.{word}", face, kit.rounded([(58, -70), (60, 58), (50, 70), (-50, 70), (-60, 58), (-58, -70)], 8), -9, 0, "steel_dark", 1.6, foot=True)
		for k in range(8):
			m.solid(node, f"pedal.{word}.rib.{k}", face, kit.rectangle(104, 5, 1.5) + [0, 58 - 16 * k], -0.5, 4, "steel_dark", 1.0)
		m.solid(node, f"pedal.{word}.heel", face, kit.rectangle(116, 6, 1) + [0, -69], -8.5, 36, "steel_dark", 0.7, foot=True)
		for k in (-1, 1):
			m.solid(node, f"pedal.{word}.cheek.{k}", face, kit.rectangle(4, 120, 1) + [k * 58, 0], -8.5, 15, "steel_dark", 1.0, foot=True)
		m.tube(node, f"pedal.{word}.arm", f(np.array([(-9, 0, 34), (-50, 0, 90), (-84, 0, 170), (-94, 0, 262)])), 11, "steel", columns=16)
	for side, word in SIDES:      # the rails the pair runs on, under the footwell's roof
		m.box("fixed", f"pedal.rail.{word}", np.array([121.0, side * PEDAL[1], 26.2]) * I, np.array([7.5, 0.7, 0.5]) * I, "steel_dark", bevel=2)


# --- the landing gear's lever, and the sill's placards -----------------------------------------------
def gear(m):
	# A grey lever up out of a dark recess in a striped frame, its head a ribbed wheel of clear plastic with a red light in it (its
	# paleness mit-slides p. 3's, its form look-topmach-manual's); down as the model stands. The three lights over it are panels.json's
	f = panels.face(panels.FACTS["quarter_left"]).moved(1.8 * I, 0.25 * I)
	m.frame("fixed", "gear.frame", f, *kit.star(kit.rectangle(2.45 * I, 2.55 * I, 0.8), kit.rectangle(1.95 * I, 2.05 * I, 0.8)), -0.5, 0.14 * I, "yellow", -0.2, 0.8, "dark")
	panels.striped(m, f.moved(0, 0, 0.14 * I), "fixed", "gear.stripe", 0, 0, 2.39 * I, 2.49 * I, 0.2 * I)
	m.flat("fixed", "gear.floor", f, kit.rectangle(2.0 * I, 2.1 * I), 0.03 * I, "dark")
	m.frame("fixed", "gear.gate", f.moved(-0.3 * I, 0), kit.rectangle(0.72 * I, 1.96 * I, 2), kit.rectangle(0.34 * I, 1.6 * I, 1.5), 0, 0.1 * I, "black", 0.03 * I, 0.4, "dark")
	pivot = f.at(-0.3 * I, 0, -1.1 * I)
	low, high = -0.30, 0.30
	way = lambda a: f.normal * np.cos(a) + f.up * np.sin(a)
	reach = lambda a, r: pivot + way(a) * r * I
	node = m.control("gear", pivot, "rotate", -f.across, [[0, 0], [1, high - low]], positions=2, rest=0, grip=(reach(low, 3.1), 17))
	upright = way(low + np.pi / 2)
	ring = [(0.13, -0.1), (0.13, 0.1), (0.08, 0.15), (-0.08, 0.15), (-0.13, 0.1), (-0.13, -0.1), (-0.08, -0.15), (0.08, -0.15)]
	m.loft(node, "gear.arm", np.array([[reach(low, r) + (f.across * x + upright * y) * k * I for x, y in ring] for r, k in ((0.2, 1.0), (2.4, 1.0), (2.7, 1.35), (2.85, 1.35))]), "grey", closed=True, smooth=False)
	head = kit.Face(reach(low, 2.8), f.across, upright)
	head = head if head.normal @ f.normal > 0 else kit.Face(head.middle, -head.across, head.up)
	n = np.arange(96)
	a, r = n * 2 * np.pi / 96, 0.45 * I
	hub = head.moved(0, 0, 0.18 * I)
	rim = np.stack([np.cos(a), np.sin(a)], 1) * (1 - 0.06 * (n % 4 >= 2))[:, None]
	rings = [np.array([hub.at(x * I, *(p * r * k)) for p in rim]) for x, k in ((-0.33, 0.8), (-0.29, 0.95), (-0.24, 1.0), (0.24, 1.0), (0.29, 0.95), (0.33, 0.8))]
	m.loft(node, "gear.head", np.array(rings), "clear", closed=True, smooth=False)
	for k, other in ((0, 1), (-1, -2)):
		m.cap(node, f"gear.head.{k}", rings[k], "clear", rings[other].mean(0))
	m.lamp("gear_handle", hub.moved(0, 0, r), 0, 0, 0.46 * I, 0.3 * I, "red", node=node, proud=0.6)
	for words, v in (("UP", 0.82), ("LDG\nGR", 0.28), ("FULL\nRETRACT\nPULL", -0.24), ("DOWN", -0.8)):
		panels.rows(m, f, "fixed", "gear.words", 0.6 * I, v * I, words, (0.075 if "PULL" in words else 0.1) * I, 1.3, out=1.0)


def placard(m, side, name, s, w, wide, tall, rows):
	# A white-lined black placard on the sill's inner face
	y = place.edge(s) - 0.06
	along = np.array([1.0, side * (place.edge(s + 1) - place.edge(s - 1)) / 2, 0])
	f = toward(np.array([s, side * y, w]) * I, along, (0, 0, 1), (0, -side, 0))
	m.solid("fixed", f"placard.{name}", f, kit.rectangle(wide * I, tall * I, 5), -1.5, 0.5, "black", 0.2)
	line = 0.055
	m.frame("fixed", f"placard.{name}.line", f, kit.rectangle((wide - 0.1) * I, (tall - 0.1) * I, 4), kit.rectangle((wide - 0.1 - 2 * line) * I, (tall - 0.1 - 2 * line) * I, 3), 0.4, 0.62, "white", 0.4)
	for words, x, v, h in rows:
		m.text(words, f, x * I, v * I, h * I, out=0.7)
	return f


def placards(m):
	f = placard(m, 1, "canopy", 144.1, 27.9, 2.9, 1.75, (("CANOPY", -0.72, 0.2, 0.17), ("SWITCH", -0.72, -0.1, 0.17), ("UP", 0.95, 0.5, 0.15), ("HOLD", 0.95, 0.0, 0.15), ("DOWN", 0.95, -0.5, 0.15)))
	high = 0.17
	m.mark([np.array(q) / high for q in ([(0.62, 0.5), (0.12, 0.5), (0.12, -0.5), (0.62, -0.5)], [(0.12, 0), (0.55, 0)])], f, high * I, out=0.7)
	m.toggle("canopy_switch", f, 0.35 * I, -1.35 * I, points=(-1, 0, 1), rest=1, throw=18, tall=0.6 * I, radius=2.4, springs=[0, 2])
	f = placard(m, -1, "gear", 143.9, 27.9, 1.75, 1.7, (("EMER", 0, 0.45, 0.17), ("LDG GEAR", 0, 0.1, 0.17), ("PULL", 0, -0.35, 0.2)))
	# what it says to pull, which no photo shows: a small striped handle under it, guessed after the canopy's switch across the cockpit
	g = f.moved(0, -1.2 * I)
	m.solid("fixed", "pull.seat", g, kit.rectangle(1.3 * I, 0.5 * I, 4), -3.0, 1.4, "black", 0.5)
	node = m.control("gear_emergency", g.middle, "slide", g.normal, [[0, 0], [1, 26]], positions=2, rest=0, grip=(g.at(0, 0, 9), 13))
	m.solid(node, "pull.bar", g, kit.rectangle(1.15 * I, 0.36 * I, 4), 5.0, 12.0, "yellow", 1.6, foot=True)
	m.hazard(node, "pull.stripe", g, kit.rectangle(1.0 * I, 0.22 * I), 12.1, pitch=7.0)
	for x in (-1, 1):
		m.solid(node, f"pull.stem.{x}", g, kit.rectangle(4, 4) + [x * 0.4 * I, 0], -28, 6, "steel", 0)


def build(m):
	stick(m)
	rest(m)
	throttles(m)
	pedals(m)
	gear(m)
	placards(m)
