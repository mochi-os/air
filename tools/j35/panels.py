# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the cockpit's panels from interior.json: each a plate with its own face, and the rows of what stands on it, a kind,
# what it takes and a table of the rest. Then the displays, whose keys stand all round their screens. Millimetres. numpy only.
import json
from pathlib import Path

import numpy as np

import kit

FACTS = json.loads((Path(__file__).resolve().parent / "interior.json").read_text())
SOFT = (5, 7)      # a display's keys along its top and foot, and up each side
DISPLAYS = {"display_left": (-235, 5), "display_right": (235, 5), "display_centre": (0, -76)}      # their middles on the panel


def face(name):
	spec = FACTS[name]
	return kit.Face(spec["middle"], spec["across"], spec["up"])


def outline(q, radius=0.0):
	return kit.rounded(q, radius) if np.any(radius) else np.asarray(q, float)


def stroke(m, f, node, lines, height=2.6, out=0.15):
	m.mark([np.asarray(line, float) / height for line in lines], f, height, node, out=out)


def lay(m, name):
	# One panel and everything on it
	spec, f = FACTS[name], face(name)
	finish = spec.get("finish", "grey")
	units = any(row[0] == "section" for row in spec["parts"])      # a console's units stand on it, their faces the panel's own
	m.solid("fixed", name, f, outline(spec["outline"], spec.get("radius", 0)), -spec.get("thick", 12.0), -1.8 if units else 0.0, finish, spec.get("bevel", 0.8), middle=spec.get("centre"))
	for k, row in enumerate(spec["parts"]):
		row = list(row)
		how = dict(row.pop()) if isinstance(row[-1], dict) else {}
		place(m, f"{name}.{row[0]}.{k}", f, row[0], row[1:], how, spec)
	return f


def place(m, own, f, kind, at, how, spec):
	node = "fixed"
	if kind == "key":
		m.key(at[0], f, *at[1:3], **how)
	elif kind == "knob":
		m.knob(at[0], f, *at[1:3], **how)
	elif kind == "toggle":
		m.toggle(at[0], f, *at[1:3], **{"holds": None} | how)
	elif kind == "guard":
		m.guard(at[0], f, *at[1:6], **how)
	elif kind == "lamp":
		m.lamp(at[0], f, *at[1:6], **how)
	elif kind == "window":
		m.window(at[0], f, *at[1:5], **how)
	elif kind == "text":
		m.text(at[0], f, at[1], at[2], **{"height": 2.6} | how)
	elif kind == "screws":
		up = how.pop("out", 0.0)
		for i, (u, v) in enumerate(at[0]):
			m.screw(node, f"{own}.{i}", f.moved(0, 0, up), u, v, **{"radius": 3.8} | how)
	elif kind == "plate":
		m.solid(node, own, f, outline(at[0], how.get("radius", 0)), how.get("low", -0.5), how.get("high", 2.0), how.get("finish", "wall"), how.get("bevel", 0.6))
	elif kind == "turn":
		m.turned(node, own, f, at[0], at[1], at[2], how.get("finish", "metal"), how.get("columns", 24), smooth=False)
	elif kind == "slot":      # a lever's slot, closed by two rows of bristles that meet along its middle
		name, u, v, wide, tall = at
		m.frame(node, f"slot.{name}", f, kit.rectangle(wide + 6, tall + 6, 4) + [u, v], kit.rectangle(wide, tall, 2) + [u, v], -0.5, 1.6, "black", 0.2, 0.5)
		for side in (-1, 1):
			m.flat(node, f"slot.{name}.brush.{side}", f, kit.rectangle(wide / 2 - 0.4, tall) + [u + side * wide / 4, v], 0.7, "brush")
	elif kind == "section":      # one unit let into a console: a plate of its own held by a screw at each corner, titled along its top
		top, foot, words = at
		half = (np.max([p[0] for p in spec["outline"]]) - 5, np.min([p[0] for p in spec["outline"]]) + 3)
		right = half[0] - 11 if spec["outline"][2][0] < 115 or spec["outline"][3][0] < 115 else half[0]      # what the narrower ends leave
		m.solid(node, own, f, kit.rectangle(right - half[1], top - foot, 2.5) + [(right + half[1]) / 2, (top + foot) / 2], -4, 0.0, "black", 0.5)
		if words:
			m.text(words, f, (right + half[1]) / 2, top - 5.5, 2.8)
			for u in (half[1] + 5, right - 5):
				for v in (top - 5, foot + 5):
					m.screw(node, f"{own}.{u:.0f}.{v:.0f}", f, u, v, 3.4)
	elif kind == "line_keys":      # five keys down each side of the up-front screen, an arrow on each toward its line
		name, columns, top, pitch = at
		for u, first, last in columns:
			for i in range(first, last + 1):
				v, way = top + pitch * (i - first), 1 if u < 0 else -1
				key = m.key(f"{name}_{i}", f, u, v, 20, 13, finish="key", rim=1.2)
				stroke(m, key, f"{name}_{i}", [[(-5 * way, 0), (5 * way, 0)], [(1.5 * way, 2.6), (5 * way, 0), (1.5 * way, -2.6)]], 3.2, 3.1)
	elif kind == "keypad":
		wide, tall, pitch, v, keys = at
		for key in keys:
			if key is None:
				v -= pitch
			else:
				u, name, words = key
				m.key(name, f, u, v, wide if len(words) > 1 else 23, tall, words=words, height=4.6 if len(words) == 1 else 2.9)
	elif kind == "dial":
		dial(m, own, f, *at, **how)
	elif kind == "lever":
		lever(m, f, *at, **how)
	else:
		raise ValueError(f"{own}: no kind of part called {kind}")


def dial(m, own, f, name, u, v, radius, numbers=(), sweep=270.0):
	# A round gauge: a rim, a black face with its numbers and ticks, and a needle its own drive turns from the first to the last
	g = f.moved(u, v)
	m.solid("fixed", f"{own}.plate", g, kit.rounded(kit.rectangle(2 * radius + 6, 2 * radius + 6), 9), -0.5, 2.0, "black", 0.8)
	n = 40
	ring = lambda r, o: g.ring(kit.circle(r, n), o)
	m.loft("fixed", f"{own}.rim", np.array([ring(radius, 1.5), ring(radius, 5.5), ring(radius - 1, 6.5), ring(radius - 2.5, 6.5), ring(radius - 3.2, 3.0)]), "black", closed=True, inside=g.at(0, 0, -500), smooth=False)
	m.flat("fixed", f"{own}.face", g, kit.circle(radius - 3.0, n), 3.0, "dark")
	turn = lambda k: np.radians(-sweep / 2 + sweep * k)
	way = lambda a: np.array([np.sin(a), np.cos(a)])
	lines = [[way(turn(k)) * (radius - 4.2), way(turn(k)) * (radius - (7.0 if i % 2 == 0 else 5.8))] for i, k in enumerate(np.linspace(0, 1, 2 * len(numbers) - 1))]
	stroke(m, g, None, lines, 2.0, 3.1)
	for k, word in zip(np.linspace(0, 1, len(numbers)), numbers):
		m.text(word, g, *(way(turn(k)) * (radius - 9.2)), 2.3, out=3.1)
	m.joint(name, g.at(0, 0, 3.6), None, "rotate", g.normal, f"cockpit.{name}", [[0, float(-turn(0))], [1, float(-turn(1))]])
	m.controls[name] = {"flown": True}
	m.solid(name, f"needle.{name}", g, np.array([(-0.9, -3.5), (0.9, -3.5), (0.35, radius - 5.5), (-0.35, radius - 5.5)]), 3.5, 4.1, "white")
	m.turned(name, f"needle.{name}.hub", g, 0, 0, [(2.0, 3.3), (2.0, 4.6), (1.4, 5.0)], "dark", 12)


def lever(m, f, name, u, v, travel, head="wheel", rest=0):
	# A handle worked up and down its slot: an arm out of the panel to a wheel for the gear, or a striped hook's bar
	m.frame("fixed", f"slot.{name}", f, kit.rectangle(15, travel + 16, 5) + [u, v], kit.rectangle(8, travel + 8, 3) + [u, v], -0.5, 2.0, "black", 0.2, 0.6)
	m.flat("fixed", f"slot.{name}.floor", f, kit.rectangle(8.2, travel + 8, 3) + [u, v], 0.3, "dark")
	hinge = f.at(u, v, -60)
	reach = 60 + 42
	half = float(np.arcsin(travel / 2 / reach))
	m.control(name, hinge, "rotate", -f.across, [[0, half], [1, -half]], positions=2, rest=rest, grip=(f.at(u, v, 42), 15))
	m.box(name, f"lever.{name}", f.at(u, v, -8), (50, 2.6, 5), "metal", np.array([f.normal, f.across, f.up]), 1.0)
	if head == "wheel":      # a clear-rimmed wheel, as the gear's own
		w = kit.Face(f.at(u, v, 42), f.up, f.normal)
		rows = [(9.0, -7.5), (15.0, -7.5), (17.0, -5.5), (17.0, 5.5), (15.0, 7.5), (9.0, 7.5)]
		m.loft(name, f"lever.{name}.tyre", np.array([w.ring(kit.circle(r, 32), o) for r, o in rows]), "grip", closed=True, smooth=False)
		for k, way in ((-7.5, 100), (7.5, -100)):
			m.cap(name, f"lever.{name}.hub.{k}", w.ring(kit.circle(9.0, 32), k), "red", w.at(0, 0, way))
	else:      # a bar across, striped yellow and black
		w = kit.Face(f.at(u, v, 42), f.up, f.normal)
		for i, x in enumerate(np.linspace(-20, 20, 9)[:-1]):
			m.turned(name, f"lever.{name}.bar.{i}", w, 0, 0, [(6.4, x), (6.4, x + 5)], "yellow" if i % 2 else "black", 18)
		m.turned(name, f"lever.{name}.bar.end", w, 0, 0, [(6.4, 20), (4.6, 22)], "black", 18)
		m.turned(name, f"lever.{name}.bar.foot", kit.Face(w.middle, -w.across, w.up), 0, 0, [(6.4, 20), (4.6, 22)], "black", 18)


def display(m, name, f, u, v, wide=190.0, tall=240.0, screen=(152.0, 203.0)):
	# A display: its frame standing off the panel, its screen sunk behind it, soft keys along every side, each with a white
	# box on it, a rocker at each corner, and a screw beyond each
	g = f.moved(u, v)
	high = 15.0
	outer, inner = kit.rectangle(wide, tall, 7), kit.rectangle(*screen, 3)
	m.frame("fixed", f"display.{name}", g, outer, inner, -0.5, high, "bezel_black", high - 5, 1.6, "dark")
	m.flat("fixed", f"display.{name}.glass", g, kit.rectangle(screen[0] + 0.4, screen[1] + 0.4, 3), high - 4.6, "screen")
	m.screens[name] = [g.at(x * screen[0] / 2, y * screen[1] / 2, high - 4.6) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = g.moved(0, 0, high)
	across, up = (wide + screen[0]) / 4 + 0.6, (tall + screen[1]) / 4 + 0.6
	columns, rows = (np.arange(SOFT[0]) - (SOFT[0] - 1) / 2) * 27.0, ((SOFT[1] - 1) / 2 - np.arange(SOFT[1])) * 26.0
	places = [(c, up) for c in columns] + [(across, r) for r in rows] + [(c, -up) for c in columns[::-1]] + [(-across, r) for r in rows[::-1]]      # numbered clockwise from the top left
	for i, (a, b) in enumerate(places, 1):
		level = abs(b) == up
		size = (15.0, 10.0) if level else (10.0, 15.0)
		m.key(f"{name}_button_{i}", top, a, b, *size, proud=2.6, rim=0.8, travel=1.2)
		stroke(m, top.moved(a, b), f"{name}_button_{i}", [np.array([(-3.4, -2.2), (3.4, -2.2), (3.4, 2.2), (-3.4, 2.2), (-3.4, -2.2)]) @ (np.eye(2) if level else np.array([[0, 1], [1, 0]]))], 2.6, 2.7)
	for word, a, b, plus, minus in (("brightness", -across, 1, "+", "-"), ("contrast", across, 1, "+", "-"), ("symbology", -across, -1, "+", "-"), ("gain", across, -1, "+", "-")):      # a rocker at each corner
		own = f"{name}_{word}"
		h = top.moved(a, b * (rows[0] + 21.5))
		m.control(own, h.at(0, 0, 0.5), "rotate", h.across, [[-1, 0.12], [0, 0], [1, -0.12]], momentary=True, grip=(h.at(0, 0, 3), 7))
		m.frame("fixed", f"well.{own}", h, kit.rectangle(11.5, 19.5, 2), kit.rectangle(9.6, 17.6, 1.2), -0.5, 0.7, "black", 0.1)
		m.solid(own, f"rocker.{own}", h, kit.rectangle(9.0, 17.0, 1.2), -2, 3.0, "key", 0.9)
		stroke(m, h, own, [[(-1.5, 5), (1.5, 5)], [(0, 3.5), (0, 6.5)], [(-1.5, -5), (1.5, -5)]], 2.6, 3.1)
	for a in (-1, 1):
		for b in (-1, 1):
			m.screw("fixed", f"display.{name}.screw.{a}.{b}", top, a * (wide / 2 - 7) * 0.80, b * (tall / 2 - 5.2), 2.6)
	return g


def build(m):
	for name, spec in FACTS.items():
		if isinstance(spec, dict):
			lay(m, name)
	f = face("panel")
	for name, (u, v) in DISPLAYS.items():
		display(m, name, f, u, v)
