# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands ahead of the pilot: the two displays, the up-front panel over them, the small display on the starboard side,
# the head-up unit with its glass, and the shield over them. Sizes and places: the bench units laid flat in their own photos
# (zvezda-bench-*, 1 mm), carried to where the two solved cockpit photos have them. Millimetres. numpy only.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, across, slab, smooth, unit

SIDES = ((1, "right"), (-1, "left"))


def leaning(middle, lean):
	# A face looking aft whose top leans forward
	a = np.radians(lean)
	return kit.Face(middle, (0, 1, 0), (-np.sin(a), 0, np.cos(a)))


# --- the displays ------------------------------------------------------------------
LEAN = 10.0
APART = 150.5      # production's pair fill the opening T-50-9's single one stands in
KEYED = {"top": [(x, 113) for x in (-128, -106, -82, -59, -36, -13, 10, 33, 57, 79, 102, 124)], "bottom": [(x, -107) for x in (-128, -106, -82, -59, -36, -13, 10, 33, 57, 79, 102, 124)], "port": [(-145, y) for y in (89, 70, 49, 29, 9, -12, -32, -52)], "starboard": [(145, y) for y in (89, 70, 49, 29, 9, -12, -32, -52)]}
THREE = [[(0, 0), (0, 1.0)], [(0, 0), (-0.8, -0.55)], [(0, 0), (0.8, -0.55)]]      # the three-armed mark on every key


def display(m, name, side):
	# One of the pair: a black box with cut corners, its glass let in, keys all round, a brightness knob at its outer foot
	middle = np.array([3660 + 0.985 * 5, side * APART, 893 - 0.985 * 114])
	middle[0] = 3660 + np.tan(np.radians(LEAN)) * 114
	f = leaning(middle, LEAN)
	box = [(149, -108), (149, 108), (135, 121), (-135, 121), (-149, 108), (-149, -108), (-135, -121), (135, -121)]
	outer, inner = kit.star(kit.rounded(box, 3), kit.rounded([(135, -98), (135, 98), (128, 105), (-128, 105), (-135, 98), (-135, -98), (-128, -105 + 7), (128, -105 + 7)], 1.5))
	m.frame("fixed", name, f, outer, inner, -70, 6, "bezel", 0.0, 1.6, "dark")
	m.flat("fixed", f"{name}.glass", f, kit.rectangle(271, 211, 4), 0.6, "screen")
	m.screens[name] = [f.at(x * 130, y * 100, 0.6) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = f.moved(0, 0, 6)
	for row, places in KEYED.items():
		upright = row in ("port", "starboard")
		for k, (u, v) in enumerate(places):
			key = f"{name}_{row}_{k + 1}"
			size = (8.6, 15.5) if upright else (17.5, 9.0)
			m.key(key, top, u, v, size=size[0], tall=size[1], rim=0.6, proud=1.6, travel=1.0, finish="key")
			m.mark(THREE, top.moved(u, v, 1.65), 2.6, key, group="key")
	outer_foot = side * 143
	m.knob(f"{name}_bright", top, outer_foot, -91, radius=6.8, tall=10, finish="knob", sweep=270)
	for u, v in ((-140, 113), (140, 113), (-side * 143, -100), (side * 128, -115)):
		m.screw("fixed", f"{name}.screw.{u}.{v}", top, u, v, 2.4, "steel", 0.6)
	for u in (-60, 60):      # the finger loops under it
		m.tube("fixed", f"{name}.loop.{u}", [top.at(u - 9, -119, -4), top.at(u - 8, -130, -3), top.at(u, -134, -3), top.at(u + 8, -130, -3), top.at(u + 9, -119, -4)], 1.3, "steel", columns=8)


# --- the up-front panel ------------------------------------------------------------
# Read off zvezda-hud-rig-front at 0.363 mm a pixel, its box taken as 228 mm across the displays' own scale
UP = {"middle": (3836, 0, 1045), "lean": -12.0}
FIRST = (("mode_navigation", "НВГ"), ("mode_far_surface", "ДБП"), ("mode_near_surface", "ББП"), ("mode_near_air", "ББВ"), ("mode_far_air", "ДБВ"), ("mode_intercept", "НВД"))
SIDEWAYS = (("radio", "Р/С", -89, 22), ("side_go", "ГО", -89, 4), ("side_gd", "ГД", 85, 23), ("side_low", "МВП", 85, 5), ("side_nm", "Н/М", 85, -13))
PAD = (("options", "ОПЦ"), ("digit_1", "ППМ\n1+"), ("digit_2", "МРШ\n2"), ("digit_3", "ПНТ\n3"), ("digit_4", "ПЗК\n4"), ("digit_5", "ВЗВ\n5"), ("correct", "КОР"), ("designate", "ЦУ"), ("enter", "ВВД"), ("digit_6", "ПЗ\n6"), ("digit_7", "ВСТ\n7"), ("digit_8", "РМ\n8"), ("digit_9", "БРЖ\n9"), ("digit_0", "ПОС\n0−"), ("clear", "ОЧС"), ("reset", "СБР"))
RAYS = [[(np.cos(a) * 0.3, np.sin(a) * 0.3), (np.cos(a), np.sin(a))] for a in np.linspace(0, 2 * np.pi, 9)[:-1] + np.pi / 8]      # the pale star on every knob's head


def upfront(m):
	f = leaning(UP["middle"], UP["lean"])
	box = [(98, -61), (98, -14), (114, 8), (114, 60), (-114, 60), (-114, 14), (-98, -4), (-98, -61)]
	m.solid("fixed", "upfront", f, kit.rounded(box, 3), -62, 0, "black", 2.0, foot=True)
	key = {"size": 15.2, "rim": 0.8, "proud": 3.4, "travel": 1.4}
	for (name, words), u in zip(FIRST, (-46, -28, -9, 9, 28, 46)):
		m.key(name, f, u, 49, words=words, height=3.6, **key)
	for name, words, u, v in SIDEWAYS:
		m.key(name, f, u, v, words=words, height=3.6, size=14.6, rim=0.8, proud=3.4, travel=1.4)
	for k in range(6):
		s, v = -1 if k < 3 else 1, (22, 4.5, -13.5)[k % 3]
		name = f"select_{'left' if s < 0 else 'right'}_{k % 3 + 1}"
		m.key(name, f, s * 69, v, size=14.6, rim=0.8, proud=3.4, travel=1.4)
		top = f.moved(s * 69, v, 3.5)
		drop = np.array([(4.6, 0), (1.5, 1.5), (-1.5, 2.0), (-3.2, 1.5), (-3.8, 0), (-3.2, -1.5), (-1.5, -2.0), (1.5, -1.5)])
		m.flat(name, f"key.{name}.arrow", top, drop * [-s, 1], 0.05, "white")
		m.mark([[(-1.7, -s * 0.7), (1.7, s * 0.7)] if s < 0 else [(-1.7, 0.7), (1.7, -0.7)]], f.moved(s * 55, v + 1.5, 0.2), 3.4)
	m.window("upfront_screen", f, 0, 8, 94, 56, deep=1.6, rim=2.4, radius=1.5)
	for i, (name, words) in enumerate(PAD):
		u, v = (-55, -37, -19, -1, 17, 35, 53, 71)[i % 8], (-33, -51)[i // 8]
		m.key(name, f, u, v, words=words, height=3.0, **key)
	for name, u, v, words, at in (("bright_head", -106, 44, "ЯРК\nКАИ", (-87, 49)), ("bright_video", 106, 45, "ЯРК\nТВ", (87, 50)), ("bright_panel", -89, -52, "ЯРК\nПВИ", (-86, -25))):
		m.knob(name, f, u, v, radius=8.4, tall=17, finish="knob", skirt=0.08, pointer=False)
		m.mark(RAYS, f.moved(u, v, 17.1), 6.4, name)
		panels.rows(m, f, "fixed", *at, words, 3.4)
	for s, name in ((1, "volume_right"), (-1, "volume_left")):      # a ring knob let into either end of the box, two pale bands on it
		g = kit.Face(f.at(s * 112, 11, -26), -s * f.normal, f.up)
		m.knob(name, g, 0, 0, radius=11, tall=19, finish="knob", pointer=False, flutes=24)
		for k, (r, o) in enumerate(((11.4, 5.5), (11.4, 14.0))):
			m.loft(name, f"knob.{name}.band.{k}", np.array([g.ring(kit.circle(r, 32), o), g.ring(kit.circle(r, 32), o + 2.4)]), "white", closed=True, smooth=True)
	for u, v in ((-73, 52), (73, 52), (-107, 27), (106, 27), (85, -56), (-107, 16)):
		m.screw("fixed", f"upfront.screw.{u}.{v}", f, u, v, 2.3, "steel", 0.6)


# --- the gear's lever ----------------------------------------------------------------
def gear(m):
	# On the pillar to port: an arm out of the slot to a pale spoked wheel (509, video-left-console); down as the model stands
	f = panels.face(panels.FACTS["pillar_port"]).moved(-3, -28)
	pivot = f.at(0, 0, -30)
	low, high = -0.21, 0.23
	reach = lambda a, r: pivot + (f.normal * np.cos(a) + f.up * np.sin(a)) * r
	node = m.control("gear", pivot, "rotate", -f.across, [[0, 0], [1, high - low]], positions=2, rest=0, grip=(reach(low, 88), 16))
	m.tube(node, "gear.arm", [reach(low, 24), reach(low, 60), reach(low, 78)], [4.6, 4.2, 4.0], "black", columns=14)
	wheel = kit.Face(reach(low, 88), reach(low + np.pi / 2, 1) - pivot, reach(low, 1) - pivot)
	ring = [(16.5, -3.5), (17.5, -2.2), (17.5, 2.2), (16.5, 3.5), (13.0, 3.5), (12.4, 2.4), (12.4, -2.4), (13.0, -3.5)]
	m.loft(node, "gear.wheel", np.array([wheel.ring(kit.circle(r, 36), o) for r, o in (*ring, ring[0])]), "tin", closed=True, smooth=False)
	m.turned(node, "gear.hub", wheel, 0, 0, [(4.6, -4.2), (4.6, 4.2), (3.4, 5)], "tin", 18, smooth=False)
	m.turned(node, "gear.hub.far", kit.Face(wheel.middle, -wheel.across, wheel.up), 0, 0, [(4.6, 4.2), (3.4, 5)], "tin", 18, smooth=False)
	for k in range(6):
		a = k * np.pi / 3 + 0.3
		d = np.array([np.cos(a), np.sin(a)])
		m.tube(node, f"gear.spoke.{k}", [wheel.at(*(d * 4)), wheel.at(*(d * 13))], 1.5, "tin", columns=8, ends=False)


# --- the small display -------------------------------------------------------------
def small(m):
	spec = panels.FACTS["starboard_forward"]
	base = panels.face(spec)
	f = base.moved(0, 0, 12)
	outer, inner = kit.star(kit.rounded([(64, -72), (64, 80.5), (-64, 80.5), (-64, -72), (-56, -80.5), (56, -80.5)], 3), kit.rectangle(87, 128, 2) + [-4, 6])
	m.frame("fixed", "small", f, outer, inner, -26, 6, "bezel", 0.0, 1.4, "dark")
	m.flat("fixed", "small.glass", f, kit.rectangle(88, 129, 2) + [-4, 6], 0.6, "screen")
	m.screens["display_small"] = [f.at(-4 + x * 43.5, 6 + y * 64, 0.6) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = f.moved(0, 0, 6)
	how = {"rim": 0.6, "proud": 1.6, "travel": 1.0}
	for k in range(5):
		m.key(f"display_small_top_{k + 1}", top, -40 + 18 * k, 75.4, size=14, tall=7.4, **how)
	for k in range(6):
		m.key(f"display_small_port_{k + 1}", top, -55.5, 54 - 19.5 * k, size=8.4, tall=14.5, **how)
		m.key(f"display_small_starboard_{k + 1}", top, 52, 54 - 19.5 * k, size=8.4, tall=14.5, **how)
	for k in range(4):
		m.key(f"display_small_bottom_{k + 1}", top, -26 + 20 * k, -67.6, size=15, tall=9, **how)
	m.knob("display_small_bright", top, -54, -68, radius=6.8, tall=10)
	for u, v in ((-57, 75), (57, 75), (57, -68)):
		m.screw("fixed", f"small.screw.{u}.{v}", top, u, v, 2.3, "steel", 0.6)


# --- the head-up unit ---------------------------------------------------------------
# Its glass's outline is read off zvezda-hud-rig-front, square on. Its place is red 52's own, seen through the windscreen
# from outside: with the outline held, 52-head-on-snow and 2026-front-above put its foot at 3652 (15) aft and 1061 (3) up,
# its edges within 3 px in both, its lean free at 0.39 (0.13) against the 22 degrees guessed; georgen-509-cockpit's pane
# lies where that says, and the rig's photo wants the same 130 mm between it and the up-front panel's face
GLASS = ((1061, 118), (1075, 127), (1095, 137), (1121, 144), (1149, 147), (1175, 146), (1201, 141), (1225, 131), (1243, 116), (1255, 98), (1257, 92))      # height, half width
FORE, LOW, LEAN_GLASS = 3652.0, 1061.0, 0.404


def bow(y, z):
	# The head-up glass's near side: it leans aft going up and curves aft toward its edges
	return FORE + LEAN_GLASS * (np.asarray(z, float) - LOW) + 0.0010 * np.square(y)


def half_glass(z):
	return np.interp(z, *np.transpose(GLASS))


def head(m):
	f = Frame((0, 0, 0), 0)
	# the unit: a ribbed black box from the up-front panel's back out onto the shield, the glass across it and its lens aft of
	# the glass's foot, which sends its light forward and up
	side = [(3786, 930), (3786, 1030), (3640, 1032), (3387, 1007), (3347, 969), (3347, 880)]
	across(m, f, "fixed", "head.body", [(-104, side), (104, side)], "black", smooth=False)
	deck = kit.Face((3509, 0, 1020), (0, 1, 0), (-244, 0, -26))
	deck = deck if deck.normal[2] > 0 else kit.Face(deck.middle, -deck.across, deck.up)
	for k in range(9):      # cooling fins across its forward half
		m.solid("fixed", f"head.fin.{k}", deck, kit.rectangle(196, 3.0, 0.8) + [0, 24 + k * 10.5], -0.5, 9, "black", 0.6)
	outer, inner = kit.star(kit.rectangle(190, 128, 8), kit.rounded([(82, -52), (82, 34), (56, 52), (-56, 52), (-82, 34), (-82, -52)], 12, 5))
	lens = kit.Face((3719, 0, 1031.5), (0, 1, 0), (-1, 0, 0.014))
	lens = lens if lens.normal[2] > 0 else kit.Face(lens.middle, -lens.across, lens.up)
	m.frame("fixed", "head.rim", lens, outer, inner, -0.5, 10, "black", -10, 2.0)
	middle = inner.mean(0)
	rings = np.array([lens.ring((inner - middle) * k + middle, -8 + 8 * (1 - k * k)) for k in (1.01, 0.85, 0.65, 0.4, 0.18)])
	m.loft("fixed", "head.lens", rings, "lens", closed=True, inside=lens.at(0, 0, -400))
	m.cap("fixed", "head.lens.middle", rings[-1], "lens", lens.at(0, 0, -400), smooth=True)
	for s, word in SIDES:      # its cheeks, bolted
		slab(m, f, "fixed", f"head.cheek.{word}", [(3653, 949), (3653, 1047), (3607, 1051), (3507, 1015), (3507, 959)], s * 104, s * 112, "black", 1.5)
		for k, (a, u) in enumerate(((3635, 1025), (3635, 981), (3583, 1017), (3583, 979), (3531, 999))):
			face = kit.Face((a, s * 112, u), (-s, 0, 0), (0, 0, 1))
			m.turned("fixed", f"head.bolt.{word}.{k}", face, 0, 0, [(6.5, -0.5), (6.5, 2.2), (5, 3)], "steel", 16, smooth=False)
			m.flat("fixed", f"head.bolt.slot.{word}.{k}", face, kit.rectangle(8, 1.4), 3.1, "black")
	# the glass, and the bar across its foot
	z = np.unique(np.concatenate([np.linspace(1061, 1219, 11), np.linspace(1219, 1257, 8)]))
	t = np.linspace(-1, 1, 25)
	pane = np.array([[(bow(k * half_glass(h), h), k * half_glass(h), h) for k in t] for h in z])
	m.loft("pane", "head.glass", pane, "glass", inside=(3000, 0, 900))
	m.loft("pane", "head.glass.far", pane - [6, 0, 0], "glass", inside=(4500, 0, 900))
	rim = np.concatenate([pane[0], pane[1:, -1], pane[-1, -2::-1], pane[-2:0:-1, 0]])
	m.loft("fixed", "head.glass.edge", np.array([rim, rim - [6, 0, 0]]), "clear", closed=True, smooth=False)
	m.combiner.append(rim[::2])
	section = np.array([(9, 0, -9), (9, 0, 2), (5, 0, 5), (-11, 0, 5), (-13, 0, 1), (-13, 0, -9)], float)
	bar = np.array([np.array([bow(y, 1057) - 3, y, 1057.0]) + section for y in np.linspace(-150, 150, 17)])
	m.loft("fixed", "head.bar", bar, "black", closed=True, smooth=False)
	for k in (0, -1):
		m.cap("fixed", f"head.bar.end.{k}", bar[k], "black", (3652, 0, 1057))
	# an arm up either side: a bar along the glass's edge, a strut from ahead of its foot, a block where they meet
	for s, word in SIDES:
		reach = lambda h: np.interp(h, [1047, 1061, 1075, 1095, 1121, 1149, 1173], [126, 127, 134, 143, 150, 153, 153])      # close outside the glass's edge
		rows = []
		for h in np.linspace(1047, 1173, 15):
			at = np.array([bow(reach(h), h) - 4, s * reach(h), h])
			rows.append(at + np.array([(9, -4, 0), (9, 4, 0), (-13, 4, 0), (-13, -4, 0)]) * [1, s, 1])
		m.loft("fixed", f"head.arm.{word}", np.array(rows), "black", closed=True, smooth=False)
		m.cap("fixed", f"head.arm.top.{word}", rows[-1], "black", (3667, s * 157, 1129))
		foot, top = np.array([3583.0, s * 126, 1037.0]), np.array([bow(153, 1165) - 8, s * 153, 1165.0])
		h = np.linspace(1037, 1165, 18)      # the strut stands ahead of the arm, bowed forward, and follows it outboard
		k = (h - 1037) / 128
		line = np.stack([foot[0] + (top[0] - foot[0]) * k ** 1.5 - 10 * np.sin(np.pi * k), s * reach(np.maximum(h, 1047)), h], 1)
		way = np.gradient(line, axis=0)
		over = np.cross(way, (0, 1.0, 0))
		over /= np.linalg.norm(over, axis=1, keepdims=True)
		m.loft("fixed", f"head.strut.{word}", np.array([[p + o * a + np.array([0, b, 0]) for a, b in ((8, 4), (-8, 4), (-8, -4), (8, -4))] for p, o in zip(line, over)]), "black", closed=True, smooth=False)
		for n, at in enumerate((5, 10)):      # two webs tie it to the arm
			p = line[at]
			q = np.array([bow(reach(p[2] + 10), p[2] + 10) - 14, p[1], p[2] + 10])
			lift = np.array([0, 0, 5.0])
			m.loft("fixed", f"head.web.{word}.{n}", np.array([[c + [0, 3, 0] + lift, c + [0, -3, 0] + lift, c + [0, -3, 0] - lift, c + [0, 3, 0] - lift] for c in (p, q)]), "black", closed=True, smooth=False)
		m.box("fixed", f"head.block.{word}", top + [2, 0, 6], (17, 6, 11), "black", bevel=2.5)
		m.box("fixed", f"head.lug.{word}", foot + [4, 0, -4], (22, 9, 10), "black", bevel=2.5)
		for k, h in enumerate((1061, 1089, 1165)):
			face = kit.Face((bow(reach(h), h) - 6, s * (reach(h) + 4), h), (-s, 0, 0), (0, 0, 1))
			m.turned("fixed", f"head.arm.bolt.{word}.{k}", face, 0, 0, [(5, -0.5), (5, 1.6), (4, 2.2)], "steel", 14, smooth=False)


def build(m):
	display(m, "display_left", -1)
	display(m, "display_right", 1)
	upfront(m)
	gear(m)
	small(m)
	head(m)
