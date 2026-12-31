# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands round the A-10C's instrument panel (panels.py): the two colour displays, the glareshield with its fire
# handles and its two hooded boxes, the keypad over them, the head-up display in its lattice, the boxes on the windscreen's
# arch, the gear handle and the air outlets. FS, BL, WL, inches. Read in commons-a10c-cockpit-2012 (C), dvids2968112 (D)
# and commons-a10a-nmusaf-cockpit-1 (N), triangulated where two or three see a corner (within 0.2 in); the lattice's
# profile off dvids9369076, scaled by the glass's two ends (within an inch); the lettering, and what only one shows, by
# eye from the same and dvidsv953583's and dvidsv593024's frames. The A-10A in N gives places, never fittings. The keypad's
# third row lies in shadow behind the fire handles in every photo but D. numpy only.
import numpy as np

import airframe
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, bar, quad, smooth, toward

I = kit.I
AFT, UP, OUT = np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0])


def cross_screw(m, name, f, u, v, radius=3.0, node="fixed", finish="steel"):
	m.screw(node, name, f, u * I, v * I, radius, finish, 0.8)


# --- the two colour displays ----------------------------------------------------------------------
SCREENS = {"left": ((228.5, -10.25, 126.57), 10.6), "right": ((228.21, 9.68, 126.36), 10.6)}
GLASS, CASE = 5.33, (3.45, -3.4, 3.62)
KEYS = {"top": [(u, 3.0) for u in (-1.5, -0.75, 0, 0.75, 1.5)], "right": [(3.07, v) for v in (1.7, 0.95, 0.2, -0.53, -1.28)], "bottom": [(u, -2.97) for u in (-1.5, -0.75, 0, 0.75, 1.5)], "left": [(-3.07, v) for v in (1.7, 0.95, 0.2, -0.53, -1.28)]}
ROCKERS = (("adjust", "ADJ", -3.07, 2.65, 0), ("display", "DSP", 3.07, 2.6, 0), ("contrast", "CON", -3.07, -2.2, 0), ("bright", "BRT", 3.07, -2.2, 0), ("symbols", "SYM", 2.42, -2.97, 1))


def display(m, name, side):
	at, lean = SCREENS[side]
	f = panels.face({"middle": at, "lean": lean})
	half, low, high = CASE
	outer = kit.rounded(np.array([(half, low + 0.35), (half, high - 0.35), (half - 0.35, high), (0.35 - half, high), (-half, high - 0.35), (-half, low + 0.35), (0.35 - half, low), (half - 0.35, low)]) * I, 2.5)
	outer, inner = kit.star(outer, kit.rectangle(GLASS * I, GLASS * I, 2.0))
	m.frame("fixed", name, f, outer, inner, -1.3 * I, 7.5, "panel", 3.4, 1.4, "dark")
	m.flat("fixed", f"{name}.glass", f, kit.rectangle(GLASS * I + 0.6, GLASS * I + 0.6), 3.9, "screen")
	reach = GLASS / 2 * I
	m.screens[name] = [f.at(x * reach, y * reach, 3.9) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = f.moved(0, 0, 7.5)
	for row, places in KEYS.items():
		for i, (u, v) in enumerate(places):
			own = f"{name}_{row}_{i + 1}"
			m.key(own, top, u * I, v * I, size=9.6, tall=9.6, rim=0.9, proud=3.6, travel=1.0, finish="key_grey", well="dark")
			g = top.moved(u * I, v * I, 3.7)
			m.mark([[(-1.05, -1.05), (1.05, -1.05), (1.05, 1.05), (-1.05, 1.05), (-1.05, -1.05)]], g, 3.0, own)
			# a tick from the key toward the glass, bent as the C's are
			a = np.array([u, v]) * I
			way = np.array([0, -1.0]) if row == "top" else np.array([0, 1.0]) if row == "bottom" else np.array([-np.sign(u), 0.0])
			p, q = a + way * 6.3, a + way * 9.2
			m.mark([[tuple(p / 3), tuple(q / 3)]], top, 3.0)
		for a, b in zip(places, places[1:]):      # the ribs between the keys
			u, v = (np.array(a) + b) / 2
			m.solid("fixed", f"{name}.rib.{row}.{a}", top.moved(u * I, v * I), kit.rectangle(*((2.0, 9.0) if row in ("top", "bottom") else (9.0, 2.0)), 0.8), -0.5, 3.2, "panel", 0.7)
	for word, words, u, v, lie in ROCKERS:
		own = f"{name}_{word}"
		g = top.moved(u * I, v * I, 0, -90 if lie else 0)
		m.frame("fixed", f"well.{own}", g, kit.rectangle(10.8, 21.0, 1.8), kit.rectangle(9.2, 19.4, 1.2), -0.5, 0.8, "dark", 0.2)
		m.control(own, g.at(0, 0, 0), "rotate", g.across, [[-1, 0.1], [0, 0], [1, -0.1]], momentary=True, grip=(g.at(0, 0, 3), 8.5))
		m.solid(own, f"key.{own}", g, kit.rectangle(8.8, 19.0, 1.5), -3, 3.6, "key_grey", 1.0)
		m.mark([[(-0.35, 2.3), (0.35, 2.3)], [(0, 1.95), (0, 2.65)], [(-0.35, -2.3), (0.35, -2.3)]], g.moved(0, 0, 3.7), 3.0, own)
		m.text(words, g.moved(0, 0, 0, 90 if lie else 0), 0, 0, 2.2, own, out=3.75)
	m.knob(f"{name}_power", top, -2.62 * I, -2.97 * I, 4.6, 9.5, "metal", points=(-45, 0, 45), rest=0)
	for i, words in enumerate(("DAY", "NT", "OFF")):
		m.text(words, top, -2.16 * I, (-2.75 - 0.17 * i) * I, 2.0)
	for u in (-1, 1):
		for v in (low + 0.2, high - 0.2):
			cross_screw(m, f"{name}.screw.{u}.{v:.0f}", top, u * (half - 0.62), v, 2.2, finish="steel_dark")


# --- the glareshield ------------------------------------------------------------------------------
# The hooded boxes: their face's plane, the hood's edge and the tray's, from inboard (BL, WL)
FACE = {"middle": (230.58, 0, 131.84), "lean": 23.0}
HOOD = np.array([(6.1, 133.30), (8.5, 133.32), (10.6, 133.30), (11.6, 133.21), (12.35, 132.98), (12.95, 132.65), (13.4, 132.28), (13.75, 131.92)])
TRAY = np.array([(6.1, 131.42), (10.0, 131.43), (12.2, 131.45), (13.0, 131.52), (13.6, 131.68), (13.95, 131.84)])
LIP, CREST = 232.0, 227.6
UNDER = (227.75, 130.5)      # where the underside meets the instruments' plate


def plane(w):
	return FACE["middle"][0] - (w - FACE["middle"][2]) * np.tan(np.radians(FACE["lean"]))


def border(m, name, f, line, wide, pitch, lean=0.45):
	# A yellow and black broken line along a chain of points, inches on a face
	p = np.asarray(line, float) * I
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	place = lambda s: np.array([np.interp(s, run, p[:, 0]), np.interp(s, run, p[:, 1])])
	n = int(run[-1] / pitch)
	for i in range(n):
		a, b = place(run[-1] * i / n), place(run[-1] * (i + 0.78) / n)
		way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
		side = np.array([-way[1], way[0]]) * wide / 2
		slip = way * wide * lean / 2
		m.flat("fixed", f"{name}.{i}", f, np.array([a - side - slip, b - side - slip, b + side + slip, a + side + slip]), 0.35, "yellow")


def hood(m, side, word):
	# One side's hooded box: its roof and tray are sheets that run together at the outer tip
	t = np.concatenate([np.linspace(0, 0.5, 9)[:-1], np.linspace(0.5, 1, 33)])      # fine enough over the bend that neither its roof's edge nor its shading shows a corner
	b = 6.1 + (13.75 - 6.1) * t
	high = airframe.curved(HOOD)(b)
	low = airframe.curved(TRAY)(b * 13.95 / 13.75 - 6.1 * (13.95 / 13.75 - 1))
	thick = np.minimum(0.1, (high - low) * 0.3)
	rows = []
	for i, (y, h, l, k) in enumerate(zip(b, high, low, thick)):
		lip = LIP - 0.25 * max(0, (y - 11.5) / 2.25) ** 2
		tray = 231.05 + (lip - 231.08) * max(0, (y - 11.5) / 2.25) ** 2      # out to the lip at the tip, so that nothing shows between them
		shrink = 1 - 0.13 * ((y - 6.1) / 7.65)
		rows.append([(CREST, y * 0.985, h - 0.12), (lip - 0.6, y, h), (lip, y, h - 0.01), (lip, y, h - k), (plane(h - 0.35 * min(1, (h - l) / 1.8)), y, h - 0.35 * min(1, (h - l) / 1.8)), (plane(l + k), y, l + k), (tray, y, l + k * 0.9), (tray + 0.03, y, l), (UNDER[0], y * shrink, UNDER[1])])
	rows = np.array(rows) * [1, side, 1]
	rows[-1, 4], rows[-1, 5] = rows[-1, 3] + (rows[-1, 6] - rows[-1, 3]) / 3, rows[-1, 3] + (rows[-1, 6] - rows[-1, 3]) * 2 / 3      # the gap between them shuts at the tip, so that one flat end closes the box edge to edge
	m.loft("fixed", f"hood.{word}", rows * I, "black", inside=np.array([229.5, side * 9.0, 132.2]) * I, smooth=False, inward=False)
	m.cap("fixed", f"hood.end.{word}", rows[-1] * I, "black", np.array([229.5, side * 9.0, 132.2]) * I)
	m.loft("fixed", f"hood.front.{word}", np.stack([rows[:, 0], rows[:, -1]]) * I, "black", facing=(-1, 0, 0), smooth=False)
	# the wall at its inboard end, its edge rounded
	wall = np.array([(CREST, 133.32), (231.9, 133.32), (232.12, 133.2), (232.22, 132.9), (232.22, 132.55), (232.12, 132.1), (231.8, 131.72), (231.3, 131.48), (UNDER[0], UNDER[1])])
	ring = lambda y: np.column_stack([wall[:, 0], np.full(len(wall), y), wall[:, 1]]) * I
	m.loft("fixed", f"hood.wall.{word}", np.array([ring(side * 6.02), ring(side * 6.12)]), "black", closed=True, smooth=False)
	for k, y in ((-1, 6.02), (1, 6.12)):
		m.cap("fixed", f"hood.wall.{word}.{k}", ring(side * y), "black", np.array([230, side * (y - k), 132]) * I)
	f = panels.face(FACE)
	line = [(6.33, 0.5), (8.5, 0.5), (10.6, 0.48), (11.4, 0.42), (12.1, 0.29), (12.75, 0.08), (13.15, -0.14), (13.32, -0.3)]
	border(m, f"hood.border.top.{word}", f, [(side * u, v) for u, v in line], 0.13 * I, 0.36 * I, 0.8)
	border(m, f"hood.border.low.{word}", f, [(side * u, v) for u, v in ((6.33, -0.3), (13.2, -0.3))], 0.07 * I, 0.36 * I, 0.8)
	border(m, f"hood.border.in.{word}", f, [(side * 6.33, 0.42), (side * 6.33, -0.28)], 0.12 * I, 0.36 * I, 0.8)
	for i, (u, v) in enumerate(((6.98 if side > 0 else 6.72, -0.02 if side > 0 else -0.22), (12.15, -0.06))):      # quarter-turn fasteners
		m.turned("fixed", f"hood.fastener.{word}.{i}", f, side * u * I, v * I, [(4.2, -0.2), (4.2, 0.9), (3.6, 1.3), (3.5, 0.5)], "steel_dark", 18, smooth=False)
		m.box("fixed", f"hood.fastener.slot.{word}.{i}", f.at(side * u * I, v * I, 0.62), (2.6, 0.45, 0.25), "dark", axes=[f.across, f.up, f.normal])
	return f


def shield(m):
	for side, word in SIDES:
		f = hood(m, side, word)
	# port: the button that jettisons the stores, deep in a silver cup
	g = f.moved(-7.62 * I, -0.02 * I)
	m.loft("fixed", "jettison.cup", np.array([g.ring(kit.circle(r, 32), o) for r, o in ((11.6, -0.3), (11.9, 9), (12.6, 21.5), (12.3, 23.2), (11.5, 23.0), (10.8, 9), (10.6, 0.4))]), "steel", closed=True, inside=g.at(0, 0, 1e5), inward=True)
	m.flat("fixed", "jettison.floor", g, kit.circle(10.8, 32), 0.4, "steel_dark")
	m.control("emergency_jettison", g.at(0, 0, 0), "slide", g.normal, [[0, 0], [1, -4]], momentary=True, grip=(g.at(0, 0, 14), 12))
	m.turned("emergency_jettison", "jettison.button", g, 0, 0, [(6.2, 0.2), (6.2, 13), (5.4, 14.6)], "red", 24)
	for i, words in enumerate(("EXT", "STORES", "JETT")):
		m.text(words, f, -8.72 * I, (0.17 - 0.2 * i) * I, 2.9)
	# starboard: the extinguishers' lever, its leather boot
	g = f.moved(7.98 * I, -0.06 * I)
	m.turned("fixed", "extinguisher.collar", g, 0, 0, [(7.4, -0.3), (7.4, 1.6), (6.2, 2.6), (5.0, 1.0)], "steel_dark", 22, smooth=False)
	m.control("fire_extinguisher", g.at(0, 0, 1), "rotate", g.up, [[-1, -0.42], [0, 0], [1, 0.42]], momentary=True, grip=(g.at(0, 0, 14), 9))
	m.turned("fire_extinguisher", "extinguisher.lever", g, 0, 0, [(4.4, 0), (3.6, 6), (3.7, 14), (3.3, 18.5), (1.8, 20)], "rose", 16)
	m.mark([[(-1.6, 0), (1.6, 0)], [(-1.2, 0.22), (-1.65, 0), (-1.2, -0.22)], [(1.2, 0.22), (1.65, 0), (1.2, -0.22)]], g.moved(0, 0.36 * I, 0.1), 3.0)
	for i, words in enumerate(("FIRE", "EXTING", "DISCH")):
		m.text(words, f, 9.3 * I, (0.13 - 0.21 * i) * I, 3.0)
	middle(m)


FIRE = (("left", -4.55, "L\nENG"), ("auxiliary", 0.0, "APU"), ("right", 4.55, "R\nENG"))
PLATE = 228.3


def middle(m):
	# Between the boxes: a grey plate with the three fire handles standing out of it, two dark blocks between them
	quad(m, "shield.plate", [(PLATE, -6.05, 131.5), (PLATE, 6.05, 131.5), (PLATE, 6.05, 133.2), (PLATE, -6.05, 133.2)], "frame", (1, 0, 0), thick=0.08)
	quad(m, "shield.foot", [(PLATE, -6.05, 131.5), (PLATE, 6.05, 131.5), (UNDER[0], 6.05, UNDER[1]), (UNDER[0], -6.05, UNDER[1])], "black", (1, 0, -0.4), thick=0.05)
	m.box("fixed", "shield.shelf", np.array([229.2, 0, 132.78]) * I, np.array([1.55, 6.02, 0.06]) * I, "black", bevel=0.5)
	bar(m, "shield.edge", [(230.78, -6.0, 132.79), (230.78, 6.0, 132.79)], 0.12, 0.05, "steel", (1, 0, 0))
	for side, word in SIDES:
		a, b = side * 1.56, side * 3.06
		q = np.array([(231.7, 133.34), (231.76, 133.28), (231.76, 132.56), (PLATE, 131.5), (PLATE, 131.8), (230.0, 132.25), (231.25, 133.34)])      # its back cut away under the keypad
		ring = lambda y: np.column_stack([q[:, 0], np.full(len(q), y), q[:, 1]]) * I
		m.loft("fixed", f"shield.block.{word}", np.array([ring(a), ring(b)]), "black", closed=True, smooth=False)
		for k, (y, z) in enumerate(((a, b), (b, a))):
			m.cap("fixed", f"shield.block.{word}.{k}", ring(y), "black", np.array([230, z, 132.7]) * I)
	for name, y, words in FIRE:
		own = f"fire_{name}"
		f = kit.Face(np.array([231.62, y, 132.98]) * I, OUT, UP)
		m.control(own, f.middle, "slide", f.normal, [[0, 0], [1, 1.1 * I]], positions=2, rest=0, grip=(f.at(0, 0, 4), 22))
		wide, r = 1.31 * I, 0.34 * I
		a = np.linspace(np.pi, -np.pi / 2 * 0.62, 13)
		half = np.stack([np.cos(a) * r, np.sin(a) * r], 1)
		body = np.vstack([half, [(0.24 * I, -0.36 * I), (0.24 * I, -0.5 * I), (-r, -0.5 * I)]])
		ring = lambda u, k=1.0: np.array([f.at(u, z * k, x * k) for x, z in body])
		m.loft(own, f"fire.{name}", np.array([ring(-wide, 0.86), ring(-wide + 1.2), ring(wide - 1.2), ring(wide, 0.86)]), "frosted", closed=True, smooth=False)
		for k, u in ((-1, -wide), (1, wide)):
			m.cap(own, f"fire.{name}.end.{k}", ring(u, 0.86), "frosted", f.middle)
		g = f.moved(0, 0, 0.36 * I)
		m.solid(own, f"fire.{name}.core", f, kit.rectangle(2 * wide - 5, 0.4 * I, 1), -0.2 * I, 0.31 * I, "black", 0.5)
		m.box(own, f"fire.{name}.foot", f.at(0, -0.43 * I, 0.02 * I), (wide * 0.99, 0.31 * I, 0.115 * I), "black", axes=[f.across, f.normal, f.up], bevel=0.8)
		m.hazard(own, f"fire.{name}.stripes", f.moved(0, -0.43 * I), kit.rectangle(2 * wide - 1.5, 0.2 * I), 0.336 * I, pitch=9.6, lean=38)
		for u, text in ((-0.85, "FIRE"), (0.85, "PULL")):
			m.text(text, g, u * I, 0.02 * I, 5.2, own, lamp=own, colour="white")
		rows = words.split("\n")
		for i, text in enumerate(rows):
			m.text(text, g, 0, ((len(rows) - 1) / 2 - i) * 0.19 * I + 0.02 * I, 5.0 if len(rows) == 1 else 3.6, own, lamp=own, colour="white")
		for s in (-1, 1):
			m.mark([[(s * 1.86, 0.5), (s * 2.3, 0), (s * 1.86, -0.5)]], g.moved(0, 0.02 * I), 4.0, own)      # clear of the words between them (commons-a10c-cockpit-2012)
		m.lamps[own] = {"at": g.middle, "normal": g.normal, "right": g.across, "up": g.up, "size": [2 * wide * 0.92, 0.5 * I], "colour": "red", "joint": own}
		m.tube(own, f"fire.{name}.stem", np.array([(231.5, y, 132.72), (229.6, y + 0.12, 132.45), (227.4, y + 0.2, 132.15)]) * I, 0.19 * I, "black", columns=16)
		b = kit.Face(np.array([PLATE, y + 0.17, 132.24]) * I, OUT, UP)
		m.turned("fixed", f"fire.{name}.boss", b, 0, 0, [(0.36 * I, -0.2), (0.36 * I, 3.0), (0.27 * I, 3.8), (0.24 * I, 1.0)], "steel_dark", 20, smooth=False)
		for u in (-0.85, 1.05):
			cross_screw(m, f"fire.{name}.screw.{u}", b, u, -0.32, 3.6)


# --- the keypad ---------------------------------------------------------------------------------------
PAD = {"middle": (229.32, 0, 133.38), "lean": 39.0}
ROWS = (0.80, 0.21, -0.38)
COLUMNS = (-3.26, -2.65, -2.04, -1.45, -0.83, -0.20)
PADS = ((("1", "ABC", "SYS"), ("2", "DEF", "NAV"), ("3", "GHI", "WP"), ("hack", "HACK", "POS"), ("function", "FUNC", None), ("enter", "ENT", None)),
	(("4", "JKL", "OSET"), ("5", "MNO", "FPM"), ("6", "PQR", "PREV"), ("0", "-", "STEER"), ("letter", "LTR", None), ("mark", "MK", "UPDT")),
	(("7", "STU", "FPLAN"), ("8", "VWX", "MARK"), ("9", "YZ", "MSN"), ("space", "SPC", "WAYPT"), ("clear", "CLR", "MALF"), ("alert", "ALT\nALRT", None)))


def rocker(m, own, f, u, v, tall, words=None, turn=0.0):
	g = f.moved(u * I, v * I, 0, turn)
	m.frame("fixed", f"well.{own}", g, kit.rectangle(12.0, tall + 1.6, 2), kit.rectangle(10.6, tall + 0.4, 1.4), -0.5, 0.6, "dark", 0.2)
	m.control(own, g.at(0, 0, 0), "rotate", g.across, [[-1, 0.12], [0, 0], [1, -0.12]], momentary=True, grip=(g.at(0, 0, 4), 9))
	q = tall / 2
	rows = np.array([[g.at(x * 5.0, y, o + abs(y) / q * 1.1 * lift) for x in (-1, 1)] for y, o, lift in ((-q, -3, 0), (-q, 3.6, 1), (-q * 0.9, 4.6, 1), (0, 3.6, 1), (q * 0.9, 4.6, 1), (q, 3.6, 1), (q, -3, 0))])
	m.loft(own, f"key.{own}", rows, "key_grey", inside=g.at(0, 0, -50), smooth=False)
	for k in (0, 1):
		m.cap(own, f"key.{own}.side.{k}", rows[:, k], "key_grey", g.middle)
	m.mark([[(-0.5, 1.6), (0, 2.2), (0.5, 1.6)], [(-0.5, -1.6), (0, -2.2), (0.5, -1.6)]], g.moved(0, 0, 5.4), 3.0, own)
	if words:
		m.text(words, g.moved(0, 0, 0, -turn), 0, 0, 2.2, own, out=3.75)


def keypad(m):
	f = panels.face(PAD)
	m.solid("fixed", "keypad", f, kit.rectangle(9.0 * I, 2.36 * I, 2.5), -2.6 * I, 0, "panel", 1.2, foot=True)
	for v, row in zip(ROWS, PADS):
		for u, (key, top, under) in zip(COLUMNS, row):
			own = f"up_front_{key}"
			wide = 17.5 if key == "enter" else 11.0
			u = u + 0.13 if key == "enter" else u
			g = f.moved(u * I, v * I)
			m.key(own, f, u * I, v * I, size=wide, tall=10.8, rim=0.5, proud=4.2, finish="key_grey", round=key in ("function", "letter", "clear"))
			if key.isdigit():
				m.text(key, g, 0, 1.5, 3.6, own, out=4.3)
				if top != "-":
					m.text(top, g, 0, -2.7, 2.1, own, out=4.3)
			else:
				for i, words in enumerate(top.split("\n")):
					m.text(words, g, 0, 1.4 - 2.8 * i if "\n" in top else 0, 2.3, own, out=4.3)
			if under:
				m.text(under, f, u * I, (v - 0.295) * I, 1.9)
	rocker(m, "up_front_steer", f, -3.98, 0.32, 21)
	m.text("STEER", f.moved(-3.62 * I, 0.3 * I, 0, -90), 0, 0, 1.9)
	m.solid("fixed", "keypad.light", f.moved(1.27 * I, 0.76 * I), kit.rectangle(29, 14.5, 1.0), -0.5, 6.5, "dark", 1.5)
	m.control("master_caution", f.at(1.27 * I, 0.76 * I, 6.5), "slide", f.normal, [[0, 0], [1, -1.2]], momentary=True, grip=(f.at(1.27 * I, 0.76 * I, 7), 9))      # its light is the button that puts it out
	m.lamp("master_caution", f.moved(0, 0, 6.5), 1.27 * I, 0.76 * I, 24, 9.5, "amber", node="master_caution", proud=0.9, body="lens")
	for j, v in enumerate((0.16, -0.62)):
		for i, u in enumerate((0.66, 1.31, 1.96)):
			m.key(("up_front_blank_%d" % (i + 1)) if not j else "up_front_com" if not i else f"up_front_com_{i + 1}", f, u * I, v * I, size=11.0, tall=10.4, rim=0.5, proud=4.2, finish="key_grey", words=None if not j else "COM" if not i else str(i + 1), height=2.4)
	rocker(m, "up_front_page", f, 2.52, 0.58, 23, "DATA")
	rocker(m, "up_front_select", f, 3.32, 0.58, 23, "SEL")
	rocker(m, "up_front_depress", f, 4.08, 0.2, 23)
	rocker(m, "up_front_intensity", f, 3.05, -0.62, 21, turn=90)
	m.text("DEPR", f.moved(3.78 * I, 0.2 * I, 0, -90), 0, 0, 1.9)
	m.text("INTEN", f, 3.05 * I, -0.3 * I, 2.0)
	m.text("PG", f, 2.14 * I, 0.58 * I, 2.0)
	for u, v, words in ((2.14, 0.9, "↑"), (2.14, 0.28, "↓"), (3.02, 0.24, "-")):
		m.text(words, f, u * I, v * I, 2.4)
	m.mark([[(-0.4, 0), (0.4, 0)], [(0, -0.4), (0, 0.4)]], f.moved(3.02 * I, 0.92 * I), 3.0)
	m.mark([[(-0.4, 0), (0.4, 0)], [(0, -0.4), (0, 0.4)]], f.moved(-3.98 * I, 0.86 * I), 2.4)
	for u, v in ((-4.2, 1.0), (4.28, 1.0), (4.28, -1.0), (-4.2, -1.0)):
		cross_screw(m, f"keypad.screw.{u}.{v}", f, u, v, 2.6)


# --- the head-up display ------------------------------------------------------------------------------
PANE = ((206.8, 128.75, 4.42), (221.03, 139.78, 4.52))      # the glass's foot and head: FS, WL, half width; its head just under the board, where a frame of the real one has the gun's cross on it
BOARD = 139.96     # WL of the board across its top: its near edge ends 2 degrees under the pilot's level, clear of that cross at 2.35
SIDE = 4.86      # the lattices' planes
LATTICE = (("rail.fore", (206.35, 128.1), (220.1, 139.35), 1.0), ("rail.foot", (206.9, 128.05), (220.4, 129.95), 0.6), ("strut", (223.55, 139.3), (220.3, 130.0), 0.85), ("rail.middle", (212.0, 129.7), (223.2, 138.0), 0.5), ("upright.aft", (220.6, 136.2), (219.45, 130.1), 0.36), ("upright.fore", (218.7, 133.9), (218.4, 130.0), 0.4),
	("rung.0", (217.1, 136.9), (218.3, 135.1), 0.42), ("rung.1", (218.8, 137.9), (222.2, 134.3), 0.36), ("rung.2", (215.0, 134.9), (218.35, 130.0), 0.36), ("rung.3", (212.8, 133.2), (215.7, 129.6), 0.36), ("rung.4", (210.7, 131.4), (212.2, 129.5), 0.36))


def bow(y, z):
	# The head-up glass's near side, millimetres: how far aft it stands at a place across and up it
	(s0, w0, _), (s1, w1, _) = PANE
	return (s0 + (np.asarray(z, float) / I - w0) / (w1 - w0) * (s1 - s0)) * I


def headup(m):
	for side, word in SIDES:
		over = (0, side, 0)
		for name, a, b, wide in LATTICE:
			bar(m, f"lattice.{name}.{word}", [(a[0], side * SIDE, a[1]), (b[0], side * SIDE, b[1])], wide, 0.42 if name.startswith(("rail", "strut")) else 0.3, "black", over, bevel=0.05)
		quad(m, f"lattice.corner.{word}", [(219.3, side * (SIDE + 0.06), 138.7), (220.3, side * (SIDE + 0.06), 139.84), (223.9, side * (SIDE + 0.06), 139.69), (223.4, side * (SIDE + 0.06), 137.7), (221.5, side * (SIDE + 0.06), 138.5)], "black", over)
		quad(m, f"lattice.corner.in.{word}", [(219.3, side * (SIDE - 0.06), 138.7), (220.3, side * (SIDE - 0.06), 139.84), (223.9, side * (SIDE - 0.06), 139.69), (223.4, side * (SIDE - 0.06), 137.7), (221.5, side * (SIDE - 0.06), 138.5)], "black", (0, -side, 0))
		# the thin edge that holds the glass
		(s0, w0, b0), (s1, w1, b1) = PANE
		bar(m, f"glass.edge.{word}", [(s0, side * (b0 + 0.08), w0), (s1, side * (b1 + 0.08), w1)], 0.22, 0.2, "black", (0.61, 0, -0.79), bevel=0.03)
	(s0, w0, b0), (s1, w1, b1) = PANE
	bar(m, "glass.edge.foot", [(s0, -b0, w0), (s0, b0, w0)], 0.3, 0.2, "black", (0.61, 0, -0.79))
	# the board across the top
	b = toward(np.array([222.05, 0, BOARD]) * I, (0, 1, 0), (-1, 0, 0.07), (0, 0, 1))
	m.solid("fixed", "headup.board", b, kit.rounded(np.array([(5.12, -1.75), (5.0, 1.85), (-5.0, 1.85), (-5.12, -1.75)]) * I, 3), -5.0, 5.0, "case", 1.2, foot=True)
	for u in (-4.75, 4.75):
		cross_screw(m, f"headup.board.screw.{u}", b.moved(0, 0, 5.0), u, -1.35, 3.4, finish="steel_dark")
	m.combiner.append(np.array([(s0, -b0, w0), (s0, b0, w0), (s1, b1, w1), (s1, -b1, w1)]) * I)
	quad(m, "headup.glass", [(s0, -b0, w0), (s0, b0, w0), (s1, b1, w1), (s1, -b1, w1)], "glass", (0.61, 0, -0.79), "pane")
	quad(m, "headup.glass.fore", [(s0 - 0.12, -b0, w0 + 0.15), (s0 - 0.12, b0, w0 + 0.15), (s1 - 0.12, b1, w1 + 0.15), (s1 - 0.12, -b1, w1 + 0.15)], "glass", (-0.61, 0, 0.79), "pane")
	# the projector's housing between the lattices' feet, its lens on top, a small sensor on its post
	q = [(206.3, 127.45), (206.6, 128.2), (220.5, 130.05), (222.6, 130.2), (222.6, 126.6), (219.3, 126.6), (209.8, 124.4)]
	ring = lambda y: np.array([(s, y, w) for s, w in q]) * I
	m.loft("fixed", "projector", np.array([ring(-4.62), ring(4.62)]), "black", closed=True, smooth=False)
	for k in (-1, 1):
		m.cap("fixed", f"projector.{k}", ring(4.62 * k), "black", np.array([214, 0, 127]) * I)
	top = toward(np.array([213.4, 0, 129.1]) * I, (0, 1, 0), (-1, 0, -0.133), (0, 0, 1))
	m.solid("fixed", "projector.deck", top, kit.rounded(np.array([(4.3, -6.4), (4.3, 5.6), (-4.3, 5.6), (-4.3, -6.4)]) * I, 6), -1, 2.0, "case", 1.0)
	c = top.moved(0, -0.3 * I, 2.0)
	m.loft("fixed", "projector.ring", np.array([c.ring(kit.circle(r * I, 44), o) for r, o in ((2.95, -0.4), (2.95, 5), (2.8, 7), (2.62, 7), (2.55, 1.0))]), "black", closed=True, inside=c.at(0, 0, 1e5), inward=True, smooth=False)
	m.turned("fixed", "projector.lens", c, 0, 0, [(2.6 * I, 0.6), (2.0 * I, 3.2), (1.0 * I, 4.6)], "lens", 44)
	for i in range(8):
		a = np.pi / 8 + i * np.pi / 4
		m.screw("fixed", f"projector.screw.{i}", c, 3.25 * I * np.cos(a), 3.25 * I * np.sin(a), 1.9, "steel_dark", 0.5)
	s = toward(np.array([219.0, 0, 130.0]) * I, (0, 1, 0), (-1, 0, 0), (0, 0, 1))
	m.tube("fixed", "sensor.post", [s.at(0, 0, -3), s.at(0, 0, 0.95 * I)], 0.2 * I, "black", columns=14)
	m.box("fixed", "sensor.head", s.at(0, 0, 1.35 * I), np.array([0.42, 0.42, 0.45]) * I, "black", bevel=3)
	m.turned("fixed", "sensor.eye", kit.Face(np.array([219.42, 0, 131.38]) * I, OUT, UP), 0, 0, [(0.26 * I, -0.3), (0.26 * I, 1.6), (0.2 * I, 1.9), (0.18 * I, 0.6)], "steel_dark", 18, smooth=False)


# --- the boxes on the windscreen's arch ---------------------------------------------------------------------
def boxes(m):
	marks = {"left": (("approach_slow", "red"), ("approach_right", "green"), ("approach_fast", "amber")), "right": (("refuel_ready", "green"), ("refuel_latched", "green"), ("refuel_disconnect", "amber"))}
	shapes = {"approach_slow": [[(-0.8, 0.6), (0, -0.6), (0.8, 0.6)]], "approach_right": [[(0.7 * np.cos(t), 0.7 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 17)]], "approach_fast": [[(-0.8, -0.6), (0, 0.6), (0.8, -0.6)]]}
	words = {"refuel_ready": "READY", "refuel_latched": "LATCHED", "refuel_disconnect": "DISC"}
	for side, word in SIDES:
		y, w = (6.7, 139.32) if side > 0 else (-5.68, 139.65)
		f = kit.Face(np.array([226.4, y, w]) * I, OUT, UP)
		half = 1.22 * I
		m.solid("fixed", f"arch.box.{word}", f, kit.rectangle(2 * half, 2 * half, 4, 4), -2.75 * I, 0, "case", 2.2, foot=True)
		for u in (-1, 1):
			for v in (-1, 1):
				cross_screw(m, f"arch.box.screw.{word}.{u}.{v}", f, u * 1.0, v * 1.0, 2.4)
		if side < 0:
			m.dial("accelerometer", f, 0, 0, 0.98 * I, rim=2.6, high=4.0)
			g = f.moved(-1.02 * I, -1.06 * I)
			m.knob("accelerometer_reset", g, 0, 0, 4.6, 9.0, "metal", flutes=14, pointer=False, endless=True)
			m.tube("fixed", "arch.box.connector", np.array([(224.6, y + 1.2, w - 0.7), (224.6, y + 1.95, w - 0.75)]) * I, [0.36 * I, 0.3 * I], "metal", columns=16)
			m.tube("fixed", f"arch.box.lead.{word}", smooth(np.array([(224.6, y + 1.9, w - 0.75), (224.6, y + 2.4, w - 0.5), (224.4, y + 2.4, w + 1.2), (224.5, y + 1.4, w + 3.5)]) * I, 16, closed=False), 0.13 * I, "black", columns=8)
		else:
			m.frame("fixed", "compass", f, *kit.star(kit.rounded(kit.rectangle(2.05 * I, 1.95 * I), 11, 4), kit.rectangle(1.45 * I, 1.05 * I, 6, 4)), -0.5, 5.2, "black", 0.3, 1.2, "dark")
			m.window("compass_card", f, 0, 0, 1.42 * I, 1.02 * I, deep=0.6, rim=0.3, lift=0.2)
			m.mark([[(0, 1.75), (0, -1.75)]], f.moved(0, 0, 1.6), 7.0)
			m.tube("fixed", f"arch.box.lead.{word}", smooth(np.array([(224.6, y + 1.2, w - 0.6), (225.0, y + 2.6, w - 0.9), (225.6, y + 3.4, w + 1.4), (227.4, y + 4.0, w + 3.0)]) * I, 18, closed=False), 0.13 * I, "black", columns=8)
			m.tube("fixed", "arch.box.lead.low", smooth(np.array([(224.2, y + 0.6, w - 2.6), (224.6, y + 1.9, w - 2.3), (225.2, y + 3.0, w - 0.4), (227.2, y + 3.9, w + 2.6)]) * I, 18, closed=False), 0.13 * I, "black", columns=8)
		# the lights' box under it, a hood standing over its outer side
		g = kit.Face(np.array([225.1, y, w - 2.35]) * I, OUT, UP)
		m.solid("fixed", f"arch.lights.{word}", g, kit.rectangle(1.05 * I, 1.75 * I, 2), -1.6 * I, 0, "black", 1.2, foot=True)
		m.box("fixed", f"arch.lights.neck.{word}", np.array([224.4, y, w - 1.35]) * I, np.array([0.45, 0.4, 0.3]) * I, "steel_dark", bevel=1)
		for k, u in ((0, -0.62), (1, 0.62)):
			q = np.array([(224.0, w - 1.5), (226.4, w - 1.5), (225.9, w - 3.2), (224.4, w - 3.2)])
			ring = lambda x: np.array([(s, y + x, h) for s, h in q]) * I
			m.loft("fixed", f"arch.lights.hood.{word}.{k}", np.array([ring(u - 0.03), ring(u + 0.03)]), "case", closed=True, smooth=False)
			for e in (-0.03, 0.03):
				m.cap("fixed", f"arch.lights.hood.{word}.{k}.{e}", ring(u + e), "case", np.array([225, y + u - np.sign(e), w - 2.4]) * I)
		m.box("fixed", f"arch.lights.roof.{word}", np.array([225.2, y, w - 1.47]) * I, np.array([1.2, 0.65, 0.03]) * I, "case")
		for i, (name, colour) in enumerate(marks[word]):
			p = g.moved(0, (0.53 - 0.53 * i) * I)
			m.lamp(name, p, 0, 0, 0.82 * I, 0.46 * I, colour, proud=1.0)
			if name in words:
				m.text(words[name], p, 0, 0, 3.0, lamp=name, colour=colour, out=1.1)
			else:
				m.mark(shapes[name], p, 4.4, out=1.1)
				m.legends[-1] |= {"lamp": name, "colour": colour}
		arm(m, side, word, y, w)
	# the little cover at the crown
	m.box("fixed", "arch.crown", np.array([230.6, 0, 147.55]) * I, np.array([0.55, 0.95, 0.42]) * I, "black", bevel=3)
	for y in (-0.8, 0.8):
		m.box("fixed", f"arch.crown.lug.{y}", np.array([230.7, y, 147.0]) * I, np.array([0.3, 0.2, 0.32]) * I, "black", bevel=2)
	camera(m)


LISTS = {-1: ("FLT REP", ("MISSION NO", "TARGET COORD", "TIME", "RESULTS", "REMARKS", "WEATHER")), 1: ("FENCE CHK", ("FIRE CONTROL", "ENGINES", "NAVIGATION", "COMM", "EMITTERS"))}


def arm(m, side, word, y, w):
	# The flat arm a box hangs by from the arch, its list lettered on it
	p = np.array([(228.6, side * 10.7, 143.3), (228.0, side * 8.5, 145.1), (226.1, y - side * 1.1, w + 1.2), (226.1, y + side * 1.22, w + 1.2)])
	quad(m, f"arch.arm.{word}", p, "black", (1, 0, -0.35), thick=0.14)
	a, b, c, d = p * I
	middle = p.mean(0) * I
	along = (a + b) / 2 - (c + d) / 2
	f = toward(middle, (0, 1, 0), along - OUT * along[1], (1, 0, -0.35))
	n = np.cross(b - a, d - a)
	n *= np.sign(n @ np.array([1, 0, -0.35])) / np.linalg.norm(n)
	across = np.array([0, 1.0, 0]) - n * n[1]
	f = toward(middle, across, np.cross(n, across), n)
	lean = side * 0.42      # the rows step outboard as the arm does
	title, rows = LISTS[side]
	for i, text in enumerate((title,) + rows):
		v = (1.35 - 0.36 * i) * I
		m.text(text, f, lean * v, v, 2.3 if i else 2.7, out=0.4)


def camera(m):
	# The recorder's switches low on the arch to port
	f = toward(np.array([234.7, -15.35, 123.85]) * I, (-0.62, 0.78, 0), (0.12, 0.08, 1), (1, 1, 0.1))
	m.solid("fixed", "camera", f, kit.rectangle(1.95 * I, 2.9 * I, 1.5), -1.25 * I, 0, "bezel", 1.0, foot=True)
	m.box("fixed", "camera.foot", f.at(0.1 * I, -1.75 * I, -0.75 * I), np.array([0.7, 0.5, 0.45]) * I, "black", axes=[f.across, f.up, f.normal], bevel=2)
	m.solid("fixed", "camera.recess", f.moved(0.05 * I, 0.93 * I), kit.rectangle(1.3 * I, 0.62 * I, 1), -0.4, 0.25, "dark", 0.1)
	m.toggle("camera_power", f, 0.02 * I, 0.93 * I, points=(-1, 0, 1), rest=1, turn=-90, tall=11, radius=1.7, nut=3.4)
	m.text("OFF", f, -0.62 * I, 0.86 * I, 2.9)
	m.text("REC", f, 0.68 * I, 0.72 * I, 2.9)
	m.text("STBY", f, 0.02 * I, 1.3 * I, 2.3)
	for name, u, words in (("camera_end", -0.42, "EOT"), ("camera_recording", 0.46, "REC ON")):
		m.text(words, f, u * I, 0.38 * I, 2.6)
		g = f.moved(u * I, 0.08 * I)
		m.turned("fixed", f"camera.{name}", g, 0, 0, [(3.0, -0.2), (3.0, 1.6), (2.4, 2.2)], "metal", 14, smooth=False)
		m.lamp(name, g.moved(0, 0, 2.2), 0, 0, 3.4, 3.4, "green", proud=0.9, outline=kit.circle(1.9, 14))
	for u in (-0.36, 0.44):      # the two guards beside the lower switch
		g = f.moved((0.04 + u) * I, -0.72 * I)
		m.solid("fixed", f"camera.guard.{u}", g, kit.rectangle(1.4, 0.95 * I, 0.6), -0.5, 9.5, "steel_dark", 0.6)
	m.toggle("camera_source", f, 0.05 * I, -0.72 * I, points=(-1, 0, 1), rest=1, tall=12, radius=1.8, nut=3.6)
	m.text("HUD", f, 0.05 * I, -0.36 * I, 2.4)
	m.text("TVM", f, 0.05 * I, -1.12 * I, 2.6)
	m.text("AUTO", f.moved(0.66 * I, -0.72 * I, 0, -90), 0, 0, 2.4)
	for u, v in ((-0.85, 1.32), (0.85, 1.32), (0.85, -1.32), (-0.85, -1.32)):
		cross_screw(m, f"camera.screw.{u}.{v}", f, u, v, 1.7)
	m.tube("fixed", "camera.lead", smooth(np.array([(234.0, -15.9, 122.3), (233.0, -15.6, 121.0), (231.6, -15.6, 120.2), (230.0, -16.2, 119.8), (229.2, -16.4, 119.4)]) * I, 22, closed=False), 0.2 * I, "black", columns=10)


# --- the gear handle, and the outlets under the panel ----------------------------------------------------------
def gear(m):
	# A clear wheel with a red light in it, on a pale arm out of a slot in the panel
	f = panels.face(panels.FACTS["gear"]).moved(-13.12 * I, -3.2 * I, 0.25 * I)
	m.solid("fixed", "gear.slot", f.moved(0, 0.35 * I), kit.rectangle(0.62 * I, 3.1 * I, 3), -1, 0.9, "black", 0.3)
	m.flat("fixed", "gear.slot.floor", f.moved(0, 0.35 * I), kit.rectangle(0.34 * I, 2.8 * I, 3), 1.05, "dark")
	pivot = f.at(0, 0.35 * I, -3.4 * I)
	low, high = -0.33, 0.33
	reach = lambda a, r: pivot + (f.normal * np.cos(a) + f.up * np.sin(a)) * r * I
	up = reach(low + np.pi / 2, 1) - pivot
	node = m.control("gear", pivot, "rotate", -f.across, [[0, 0], [1, high - low]], positions=2, rest=0, grip=(reach(low, 5.7), 17))
	m.loft(node, "gear.arm", np.array([[reach(low, r) + f.across * x * I + up * y for x, y in ((w, 0.12), (0.6 * w, 0.2), (-0.6 * w, 0.2), (-w, 0.12), (-w, -0.12), (-0.6 * w, -0.2), (0.6 * w, -0.2), (w, -0.12))] for r, w in ((1.0, 0.13), (4.1, 0.14), (4.7, 0.22), (5.5, 0.26))]), "plate", closed=True, smooth=False)
	wheel = kit.Face(reach(low, 5.65), reach(low, 1) - pivot, up)
	ring = [(0.55, -0.42), (0.66, -0.32), (0.7, 0), (0.66, 0.32), (0.55, 0.42), (0.3, 0.45)]
	m.loft(node, "gear.wheel", np.array([wheel.ring(kit.circle(r * I, 32), o * I) for r, o in ring]), "clear", closed=True)
	for s in (1, -1):
		m.cap(node, f"gear.wheel.{s}", wheel.ring(kit.circle((0.3 if s > 0 else 0.55) * I, 32), (0.45 if s > 0 else -0.42) * I), "clear", wheel.middle)
	face = kit.Face(reach(low, 5.65 + 0.67), f.across, up)
	m.lamp("gear_handle", face, 0, 0, 0.5 * I, 0.55 * I, "red", node=node, proud=1.4)


def outlets(m):
	f = panels.face(panels.FACTS["main"])
	for name, a, b, words in (("left", -9.6, -4.45, ("FEET",)), ("right", 4.6, 10.6, ("FEET", "FACE"))):
		u, wide = (a + b) / 2, b - a
		g = f.moved(u * I, -6.62 * I, 0.05 * I)
		q = kit.rounded(np.array([(wide / 2, -0.4), (wide / 2, 0.48), (-wide / 2, 0.48), (-wide / 2, -0.4)]) * I, 6, 4)
		m.solid("fixed", f"outlet.{name}", g, q, -2.4 * I, 1.5, "black", 0.8)
		inner = kit.rounded(np.array([(wide / 2 - 0.5, -0.28), (wide / 2 - 0.5, 0.2), (0.5 - wide / 2, 0.2), (0.5 - wide / 2, -0.28)]) * I, 4, 3)
		m.flat("fixed", f"outlet.mouth.{name}", g, inner, 1.65, "dark")
		for i in range(5):
			x = (wide - 1.2) * (i / 4 - 0.5)
			m.box("fixed", f"outlet.vane.{name}.{i}", g.at(x * I, -0.04 * I, 0.02 * I + 2.0), (0.05 * I, 0.23 * I, 1.8), "case", axes=[g.across, g.up, g.normal])
		m.wheel(f"outlet_{name}", g.moved(0, 0, 1.5), (wide / 2 - 0.28) * I, 0, 12, 5)
		for i, text in enumerate(words):
			m.text(text, g, (0.0 if len(words) == 1 else (-1.2, 1.2)[i]) * I, 0.34 * I, 2.4, out=1.65)


def build(m):
	for side in ("left", "right"):
		display(m, f"display_{side}", side)
	shield(m)
	keypad(m)
	headup(m)
	boxes(m)
	gear(m)
	outlets(m)
