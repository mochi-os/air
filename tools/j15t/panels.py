# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays the cockpit's panels from interior.json: each a plate with its own face, and the rows of what stands on it, a kind,
# what it takes and a table of the rest. Then the five displays: three of a size in a row, square keys all round their screens
# and a knob at each corner (j11b-new-panel), and a small one under each outer one (j11b-sim-panel). After the J-20's.
# Millimetres. numpy only.
import json
from pathlib import Path

import numpy as np

import kit

FACTS = json.loads((Path(__file__).resolve().parent / "interior.json").read_text())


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
	units = spec.get("units", False)      # a console's units stand on it, their faces the panel's own
	m.solid("fixed", name, f, outline(spec["outline"], spec.get("radius", 0)), -spec["thick"], -1.8 if units else 0.0, spec["finish"], spec.get("bevel", 0.8), middle=spec.get("centre"))
	for k, row in enumerate(spec["parts"]):
		row = list(row)
		how = dict(row.pop()) if isinstance(row[-1], dict) else {}
		place(m, f"{name}.{row[0]}.{k}", f, row[0], row[1:], how)
	return f


def place(m, own, f, kind, at, how):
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
	elif kind == "text":
		m.text(at[0], f, at[1], at[2], **{"height": 2.6} | how)
	elif kind == "screws":
		up = how.pop("out", 0.0)
		for i, (u, v) in enumerate(at[0]):
			m.screw(node, f"{own}.{i}", f.moved(0, 0, up), u, v, **{"radius": 3.8} | how)
	elif kind == "plate":
		m.solid(node, own, f, outline(at[0], how.get("radius", 0)), how.get("low", -0.5), how.get("high", 2.0), how.get("finish", "satin"), how.get("bevel", 0.6))
	elif kind == "turn":
		m.turned(node, own, f, at[0], at[1], at[2], how.get("finish", "metal"), how.get("columns", 24), smooth=False)
	elif kind == "slot":      # a lever's slot, closed by two rows of bristles that meet along its middle
		name, u, v, wide, tall = at
		m.frame(node, f"slot.{name}", f, kit.rectangle(wide + 6, tall + 6, 4) + [u, v], kit.rectangle(wide, tall, 2) + [u, v], -0.5, 1.6, "black", 0.2, 0.5)
		for side in (-1, 1):
			m.flat(node, f"slot.{name}.brush.{side}", f, kit.rectangle(wide / 2 - 0.4, tall) + [u + side * wide / 4, v], 0.7, "brush")
	elif kind == "section":      # one unit let into a console: a plate of its own held by a screw at each corner, titled along its top
		left, right, top, foot, words = at
		m.solid(node, own, f, kit.rectangle(right - left, top - foot, 2.5) + [(right + left) / 2, (top + foot) / 2], -4, 0.0, how.get("finish", "black"), 0.5)
		if words:
			m.text(words, f, (right + left) / 2, top - 5.0, 2.6)
		for u in (left + 5, right - 5):
			for v in (top - 5, foot + 5):
				m.screw(node, f"{own}.screw.{u:.0f}.{v:.0f}", f, u, v, 3.2)
	elif kind == "grille":      # air through slats
		u, v, wide, tall, count = at
		m.frame(node, f"{own}.frame", f, kit.rectangle(wide, tall, 4) + [u, v], kit.rectangle(wide - 12, tall - 12, 2) + [u, v], -0.5, 3.0, "black", 0.2, 0.6)
		m.flat(node, f"{own}.floor", f, kit.rectangle(wide - 12, tall - 12, 2) + [u, v], 0.2, "dark")
		pitch = (tall - 12) / count
		for i in range(count):
			m.solid(node, f"{own}.slat.{i}", f, kit.rectangle(wide - 12.4, pitch * 0.42) + [u, v + (i - (count - 1) / 2) * pitch], 0.2, 2.4, "black", 0.5)
		for x in (-1, 1):
			for y in (-1, 1):
				m.screw(node, f"{own}.screw.{x}.{y}", f.moved(0, 0, 3.0), u + x * (wide / 2 - 3.2), v + y * (tall / 2 - 3.2), 2.0)
	elif kind == "light":      # a warning light: its words on its own lens
		name, u, v, wide, tall, words, colour = at
		m.solid(node, f"well.{name}", f, kit.rectangle(wide + 4, tall + 4, 1.5) + [u, v], -0.5, 1.0, "black", 0.4)
		m.lamp(name, f.moved(0, 0, 1.0), u, v, wide, tall, colour, body="key")
		m.text(words, f, u, v, how.get("height", 2.3), lamp=name, colour=colour, out=2.1)
	elif kind == "readout":      # the key panel's read-out lines, each a narrow window of its own over one screen
		name, rows, wide, tall = at
		pitch = rows[0] - rows[1]
		middle = (rows[0] + rows[-1]) / 2
		high = rows[0] - rows[-1] + tall
		m.flat(node, f"{own}.glass", f, kit.rectangle(wide, high) + [0, middle], 0.3, "screen")
		for i, v in enumerate(rows):
			m.frame(node, f"{own}.{i}", f, kit.rectangle(wide + 5, pitch - 0.4, 1.4) + [0, v], kit.rectangle(wide, tall, 1.0) + [0, v], -0.5, 2.0, "black", 0.3, 0.4)
		m.screens[name] = [f.at(x * wide / 2, middle + y * high / 2, 0.4) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	elif kind == "pairs":      # a key each side of every read-out line, a white dash on each toward it
		name, rows, off, wide, tall = at
		for column, u in enumerate((-off, off)):
			for i, v in enumerate(rows):
				own_ = f"{name}_{column * len(rows) + i + 1}"
				key = m.key(own_, f, u, v, wide, tall, rim=1.0)
				stroke(m, key, own_, [[(-2.6, 0), (2.6, 0)]], 3.6, 3.1)
	elif kind == "bank":      # keys in rows, one size
		wide, tall, columns, rows, keys = at
		if len(keys) != len(columns) * len(rows):
			raise ValueError(f"{own}: {len(keys)} keys for {len(columns)} by {len(rows)}")
		for i, (name, words) in enumerate(keys):
			m.key(name, f, columns[i % len(columns)], rows[i // len(columns)], wide, tall, rim=0.8, words=words, height=4.4 if len(words) == 1 else 2.25)
	elif kind == "gauge":      # a round instrument the game draws, behind its own glass
		gauge(m, own, f, *at)
	elif kind == "dial":
		dial(m, own, f, *at, **how)
	elif kind == "lever":
		lever(m, f, *at, **how)
	else:
		raise ValueError(f"{own}: no kind of part called {kind}")


def rim(m, own, g, radius):
	# A round instrument's case: a rounded square plate with a screw at each corner, and its rim
	m.solid("fixed", f"{own}.plate", g, kit.rounded(kit.rectangle(2 * radius + 6, 2 * radius + 6), 9), -0.5, 2.0, "black", 0.8)
	n = 48
	ring = lambda r, o: g.ring(kit.circle(r, n), o)
	m.loft("fixed", f"{own}.rim", np.array([ring(radius, 1.5), ring(radius, 5.5), ring(radius - 1, 6.5), ring(radius - 2.5, 6.5), ring(radius - 3.2, 3.0)]), "black", closed=True, inside=g.at(0, 0, -500), smooth=False)
	for x in (-1, 1):
		for y in (-1, 1):
			m.screw("fixed", f"{own}.screw.{x}.{y}", g.moved(0, 0, 2.0), x * (radius * 0.86 + 0.6), y * (radius * 0.86 + 0.6), 2.2)


def gauge(m, own, f, name, u, v, radius):
	g = f.moved(u, v)
	rim(m, own, g, radius)
	m.flat("fixed", f"{own}.face", g, kit.circle(radius - 3.0, 48), 3.0, "dark")
	m.dials[name] = {"centre": g.at(0, 0, 3.1), "normal": g.normal, "up": g.up, "radius": radius - 3.2}


def dial(m, own, f, name, u, v, radius, numbers=(), sweep=270.0):
	# A round gauge: a rim, a black face with its numbers and ticks, and a needle its own drive turns from the first to the last
	g = f.moved(u, v)
	rim(m, own, g, radius)
	m.flat("fixed", f"{own}.face", g, kit.circle(radius - 3.0, 48), 3.0, "dark")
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


def lever(m, f, name, u, v, travel, head="ball", rest=0):
	# A handle worked up and down its slot: an arm out of the panel to a ball for the gear, or a striped bar for the hook
	m.frame("fixed", f"slot.{name}", f, kit.rectangle(15, travel + 16, 5) + [u, v], kit.rectangle(8, travel + 8, 3) + [u, v], -0.5, 2.0, "black", 0.2, 0.6)
	m.flat("fixed", f"slot.{name}.floor", f, kit.rectangle(8.2, travel + 8, 3) + [u, v], 0.3, "dark")
	hinge = f.at(u, v, -60)
	reach = 60 + 36
	half = float(np.arcsin(travel / 2 / reach))
	m.control(name, hinge, "rotate", -f.across, [[0, half], [1, -half]], positions=2, rest=rest, grip=(f.at(u, v, 36), 14))
	m.box(name, f"lever.{name}", f.at(u, v, -10), (46, 2.6, 5), "metal", np.array([f.normal, f.across, f.up]), 1.0)
	if head == "ball":
		w = kit.Face(f.at(u, v, 38), f.across, f.up)
		m.turned(name, f"lever.{name}.ball", w, 0, 0, [(13 * np.sin(t), -13 * np.cos(t)) for t in np.linspace(0.45, np.pi - 0.1, 12)], "red", 28)
		m.turned(name, f"lever.{name}.neck", w, 0, 0, [(4.5, -21), (4.5, -14), (6.5, -10)], "metal", 16)
	else:
		w = kit.Face(f.at(u, v, 36), f.up, f.normal)
		for i, x in enumerate(np.linspace(-14, 14, 8)[:-1]):
			m.turned(name, f"lever.{name}.bar.{i}", w, 0, 0, [(6.6, x), (6.6, x + 4)], "yellow" if i % 2 else "black", 18)
		m.turned(name, f"lever.{name}.bar.end", w, 0, 0, [(6.6, 14), (4.8, 16)], "black", 18)
		m.turned(name, f"lever.{name}.bar.foot", kit.Face(w.middle, -w.across, w.up), 0, 0, [(6.6, 14), (4.8, 16)], "black", 18)


BOX = {"key": np.array([(-3.0, -3.0), (3.0, -3.0), (3.0, 3.0), (-3.0, 3.0), (-3.0, -3.0)])}


def display(m, name, f, u, v):
	# One of the three: its frame standing off the panel, its screen sunk behind it, five keys over and under and six down each
	# side, a white square on each with a line toward the screen, ridges between them, and a ribbed knob at each corner
	wide, tall, high, screen, small = 176.0, 186.0, 15.0, (128.0, 138.0), 12.4
	g = f.moved(u, v)
	outer, inner = kit.rectangle(wide, tall, 6), kit.rectangle(*screen, 3)
	m.frame("fixed", f"display.{name}", g, outer, inner, -0.5, high, "bezel_black", high - 5, 1.6, "dark")
	m.flat("fixed", f"display.{name}.glass", g, kit.rectangle(screen[0] + 0.4, screen[1] + 0.4, 3), high - 4.6, "screen")
	m.screens[name] = [g.at(x * screen[0] / 2, y * screen[1] / 2, high - 4.6) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = g.moved(0, 0, high)
	across, up = (wide + screen[0]) / 4 + 0.4, (tall + screen[1]) / 4 + 0.4
	columns, rows = (np.arange(5) - 2) * 23.0, (2.5 - np.arange(6)) * 21.5
	places = [(c, up, (0, -1)) for c in columns] + [(across, r, (-1, 0)) for r in rows] + [(c, -up, (0, 1)) for c in columns[::-1]] + [(-across, r, (1, 0)) for r in rows[::-1]]      # numbered clockwise from the top left
	for i, (a, b, way) in enumerate(places, 1):
		way = np.array(way, float)
		m.key(f"{name}_button_{i}", top, a, b, small, proud=2.6, rim=0.8, travel=1.2)
		stroke(m, top.moved(a, b), f"{name}_button_{i}", [BOX["key"]], 2.6, 2.7)
		stroke(m, top.moved(a, b), None, [[way * (small / 2 + 1.4), way * (small / 2 + 4.0)]], 2.6, 0.2)
	for i in range(4):      # the ridges between the keys
		for side in (-1, 1):
			m.solid("fixed", f"display.{name}.ridge.{side}.{i}", top, kit.rectangle(2.0, 11) + [(columns[i] + columns[i + 1]) / 2, side * up], -0.3, 1.8, "bezel_black", 0.6)
	for i in range(5):
		for side in (-1, 1):
			m.solid("fixed", f"display.{name}.ridge.{side}.{i}.side", top, kit.rectangle(11, 2.0) + [side * across, (rows[i] + rows[i + 1]) / 2], -0.3, 1.8, "bezel_black", 0.6)
	for word, a, b, words in (("brightness", -1, 1, "亮|BRT"), ("contrast", 1, 1, "对比|CON"), ("symbology", -1, -1, "符号|SYM"), ("gain", 1, -1, "增益|GN")):
		x, y = a * (wide / 2 - 10.5), b * (tall / 2 - 10.5)
		m.knob(f"{name}_{word}", top, x, y, 5.6, 12.0, flutes=10)
		m.text(words, top, x - a * 11.5, y - b * 0.5, 1.7)
	return g


def minor(m, name, f, u, v):
	# A small one under each outer display: its frame, its screen and four keys under it
	wide, tall, high, screen = 114.0, 100.0, 10.0, (92.0, 70.0)
	g = f.moved(u, v)
	shift = np.array([0, 6.0])
	m.frame("fixed", f"display.{name}", g, kit.rectangle(wide, tall, 5), kit.rectangle(*screen, 2.5) + shift, -0.5, high, "bezel_black", high - 4, 1.4, "dark")
	m.flat("fixed", f"display.{name}.glass", g, kit.rectangle(screen[0] + 0.4, screen[1] + 0.4, 2.5) + shift, high - 3.6, "screen")
	m.screens[name] = [g.at(x * screen[0] / 2, shift[1] + y * screen[1] / 2, high - 3.6) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = g.moved(0, 0, high)
	for i, a in enumerate((-31.5, -10.5, 10.5, 31.5), 1):
		m.key(f"{name}_button_{i}", top, a, -tall / 2 + 10.5, 11.5, 9.5, proud=2.4, rim=0.8, travel=1.2)
		stroke(m, top.moved(a, -tall / 2 + 10.5), f"{name}_button_{i}", [BOX["key"] * [0.95, 0.75]], 2.6, 2.5)
	for a in (-1, 1):
		for b in (-1, 1):
			m.screw("fixed", f"display.{name}.screw.{a}.{b}", top, a * (wide / 2 - 5.4), b * (tall / 2 - 5.0), 2.2)
	return g


def build(m):
	for name, spec in FACTS.items():
		if isinstance(spec, dict):
			lay(m, name)
	f = face("panel")
	display(m, "display_left", f, -191, 48)
	display(m, "display_middle", f, 0, -6)
	display(m, "display_right", f, 191, 48)
	minor(m, "display_left_low", f, -191, -101)
	minor(m, "display_right_low", f, 191, -101)
