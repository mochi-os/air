# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the cockpit's panels from panels.json: each a flat plate by its middle, its lean and its roll, its outline, and
# what stands on it by kind, name and place (to starboard, up its face). The file is in inches; the kit works in
# millimetres, so every length is turned once, here. numpy only.
import json
from pathlib import Path

import numpy as np

from cockpit import forms
from cockpit import kit

I = kit.I
FACTS = json.loads((Path(__file__).resolve().parent / "panels.json").read_text())
LENGTHS = {"size", "tall", "radius", "height", "high", "low", "proud", "wide", "long", "deep", "rim", "ring", "nut", "thick", "bevel", "out", "lift", "travel", "pitch", "band", "tick"}      # what of a part's table is a length


def leaning(middle, lean, roll=0.0):
	# A face by its middle (FS, BL, WL), how far its top leans forward from upright and how far it turns to port, degrees
	a, b = np.radians([lean, roll])
	out = np.array([np.cos(a) * np.cos(b), -np.sin(b), np.sin(a) * np.cos(b)])
	up = np.array([-np.sin(a), 0.0, np.cos(a)])
	return kit.Face(np.asarray(middle, float) * I, np.cross(up, out), up)


def face(spec):
	return leaning(spec["middle"], spec["lean"], spec.get("roll", 0.0)).moved(0, 0, spec.get("lift", 0.0) * I)


def scaled(value):
	# A number or a table of them, in millimetres
	return value if isinstance(value, (str, bool)) else [scaled(v) for v in value] if isinstance(value, (list, tuple)) else value * I


def measured(how):
	return {k: scaled(v) if k in LENGTHS and v is not None else v for k, v in how.items()}


def grouped(parts):
	# The rows of a panel, each a kind and what it takes, its last a table of the rest
	for row in parts:
		row = list(row)
		at, how = (row[1:-1], measured(row[-1])) if isinstance(row[-1], dict) else (row[1:], {})
		yield row[0], [scaled(v) for v in at[:3]] + at[3:] if row[0] == "marks" else [scaled(v) for v in at], how      # a mark's list is of degrees


def outline(q, radius=0.0):
	return kit.rounded(q, radius) if np.any(radius) else np.asarray(q, float)


def bracket(m, f, node, u0, u1, v, drop=5.0, gap=None, height=2.6):
	# A white line over a group, turned down at its ends, broken where its title stands
	ends = [[(u0, v - drop), (u0, v)], [(u1, v), (u1, v - drop)]]
	if gap:
		lines = [ends[0] + [(gap[0], v)], [(gap[1], v)] + ends[1]]
	else:
		lines = [ends[0] + ends[1]]
	stroke(m, f, node, lines, height)


def stroke(m, f, node, lines, height=3.4, out=0.15):
	m.mark([np.asarray(line, float) / height for line in lines], f, height, node, out=out)


def handle(m, name, f, u, v):
	# A small pull handle lying in a dark recess, a yellow strip along it
	g = f.moved(u, v)
	m.frame("fixed", f"handle.{name}", g, kit.rectangle(34, 17, 2), kit.rectangle(30, 13, 1.5), -0.5, 1.4, "black", -12, 0.4, "dark")
	m.flat("fixed", f"handle.{name}.floor", g, kit.rectangle(30.4, 13.4), -11.5, "dark")
	node = m.control(name, g.at(0, 0, 0), "slide", g.normal, [[0, 0], [1, 28]], positions=2, rest=0, grip=(g.at(0, 0, 3), 9))
	m.solid(node, f"handle.{name}.bar", g, kit.rectangle(27, 8, 2), -4, 2.6, "black", 1.2, foot=True)
	m.flat(node, f"handle.{name}.strip", g, kit.rectangle(23, 4.6), 2.7, "orange")
	for x in (-1, 1):
		m.solid(node, f"handle.{name}.leg.{x}", g, kit.rectangle(3, 5) + [x * 11, 0], -40, -3.5, "steel", 0)


def loop(m, name, f, u, v, wide, long):
	# A pull handle: a yellow frame standing up round a black well, one bar across it, on two short stems
	g = f.moved(u, v)
	m.solid("fixed", f"loop.{name}.seat", g, kit.rectangle(wide + 3, long + 3, 3), -0.5, 0.8, "black", 0.3)
	node = m.control(name, g.middle, "slide", g.normal, [[0, 0], [1, 30]], positions=2, rest=0, grip=(g.at(0, 0, 9), wide * 0.7))
	outer, inner = kit.star(kit.rectangle(wide, long, 3), kit.rectangle(wide - 9, long - 9, 2))
	m.frame(node, f"loop.{name}", g, outer, inner, 6, 11, "yellow", 6, 1.0)
	m.solid(node, f"loop.{name}.bar", g, kit.rectangle(wide - 8, 5), 6, 10.4, "yellow", 0.8, foot=True)
	for s in (-1, 1):
		m.hazard(node, f"loop.{name}.stripe.{s}", g, kit.rectangle(3.2, long - 2) + [s * (wide / 2 - 2.6), 0], 11.1, pitch=6.0)
		m.solid(node, f"loop.{name}.stem.{s}", g, kit.rectangle(4, 6) + [s * (wide / 2 - 2.4), 0], -36, 6.4, "steel", 0)


def rows(m, f, node, name, u, v, words, height=2.6, gap=1.45, out=0.15, lamp=None, colour=None):
	# Lettering in rows about a middle
	each = words.split("\n")
	for i, row in enumerate(each):
		if row:
			m.text(row, f, u, v + ((len(each) - 1) / 2 - i) * height * gap, height, None if node == "fixed" else node, out=out, lamp=lamp, colour=colour)


def stand(m, f, node, name, u, v, wide, tall, high, finish="panel", radius=2.0, bevel=1.0, low=-0.5, top=None):
	m.solid(node, name, f, kit.rectangle(wide, tall, radius) + [u, v], low, high, finish, bevel, top)


def selector(m, name, button, f, u, v, radius, tall, points, rest=0):
	# A silver ring turned to a mode by the pointer on its rim, a striped push button standing in its middle
	g = f.moved(u, v, 0, points[rest])
	m.control(name, g.middle, "rotate", g.normal, [[i, float(-np.radians(p - points[rest]))] for i, p in enumerate(points)], positions=len(points), rest=rest, grip=(g.at(0, radius * 1.15, tall * 0.6), radius * 0.42))
	rows = [(radius, 0.5), (radius * 1.02, tall * 0.3), (radius * 0.98, tall * 0.8), (radius * 0.9, tall), (radius * 0.76, tall), (radius * 0.7, tall * 0.86), (radius * 0.7, 0.4)]
	m.loft(name, f"selector.{name}", np.array([g.ring(kit.circle(r, 40), out) for r, out in rows]), "metal", closed=True, smooth=False)
	m.solid(name, f"selector.{name}.pointer", g, np.array([(0.22, 0.9), (0.09, 1.45), (-0.09, 1.45), (-0.22, 0.9)]) * radius, 0.6, tall * 0.72, "metal", 1.0, foot=True)
	m.control(button, g.middle, "slide", g.normal, [[0, 0], [1, -2.2]], momentary=True, grip=(g.at(0, 0, tall * 0.8), radius * 0.62))
	m.turned(button, f"button.{button}", g, 0, 0, [(radius * 0.64, 0.2), (radius * 0.64, tall * 0.72), (radius * 0.58, tall * 0.8)], "yellow", 32, smooth=False)
	m.hazard(button, f"button.{button}.stripe", g, kit.circle(radius * 0.56, 32), tall * 0.8 + 0.08, pitch=radius * 0.36)


def striped(m, f, node, name, u, v, wide, tall, band):
	# A yellow and black band painted round a control or its words
	(a, b), k = (wide / 2, tall / 2), band
	for i, q in enumerate(([(a, -b), (a, b), (a - k, b - k), (a - k, -b + k)], [(-a, b), (-a, -b), (-a + k, -b + k), (-a + k, b - k)], [(a, b), (-a, b), (-a + k, b - k), (a - k, b - k)], [(-a, -b), (a, -b), (a - k, -b + k), (-a + k, -b + k)])):
		m.hazard(node, f"{name}.{i}", f, np.array(q) + [u, v], 0.12, pitch=5.4)


def spread(words, height):
	# How wide a word runs
	glyphs = [kit.GLYPHS[c] for c in words.upper()]
	return (sum(g["advance"] for g in glyphs[:-1]) + glyphs[-1]["width"]) * height if glyphs else 0.0


def marks(m, f, node, name, u, v, radius, at, height=2.0, arc=None, arrow=False, tick=1.6):
	# What a knob's pointer is read against: a tick and a word at each place, degrees clockwise from up, and a line round it
	way = lambda a: np.array([np.sin(np.radians(a)), np.cos(np.radians(a))])
	lines = []
	for angle, words in at:
		d = way(angle)
		if words or not arrow:
			lines.append([np.array([u, v]) + d * radius, np.array([u, v]) + d * (radius + tick)])
		if words:
			half = np.array([spread(words, height) / 2, height / 2]) + 0.35
			reach = min(h / max(abs(c), 1e-6) for h, c in zip(half, d))      # out to where the word's own box clears the tick
			m.text(words, f, *(np.array([u, v]) + d * (radius + tick + 0.55 + reach)), height, None if node == "fixed" else node)
	if arc:
		t = np.linspace(*arc, max(int(abs(arc[1] - arc[0]) / 12), 4) + 1)
		line = [np.array([u, v]) + way(a) * radius for a in t]
		lines.append(line)
		if arrow:
			tip, along = line[-1], way(arc[1] + 90 * np.sign(arc[1] - arc[0]))
			lines.append([tip - along * 1.1 + way(arc[1]) * 0.7, tip, tip - along * 1.1 - way(arc[1]) * 0.7])
	if lines:
		stroke(m, f, node, lines, height)


def rocker(m, name, f, u, v, wide, tall, proud, finish, ink, height):
	# A tall key pushed at its upper or its lower end, an arrow on each
	g = f.moved(u, v)
	m.frame("fixed", f"well.{name}", g, kit.rectangle(wide + 2, tall + 2, 2), kit.rectangle(wide + 0.7, tall + 0.7, 1.2), -0.5, 0.9, "black", 0.2)
	m.flat("fixed", f"well.{name}.floor", g, kit.rectangle(wide + 0.9, tall + 0.9, 1.2), 0.25, "dark")
	m.control(name, g.at(0, 0, proud * 0.4), "rotate", -g.across, [[0, -0.09], [1, 0], [2, 0.09]], positions=3, rest=1, springs=[0, 2], grip=(g.at(0, 0, proud), np.hypot(wide, tall) / 2 * 0.75))
	m.solid(name, f"key.{name}", g, kit.rectangle(wide, tall, 1.2), -3.0, proud, finish, 0.8)
	for k, arrow in ((1, "\u2191"), (-1, "\u2193")):
		m.painted(arrow, g, 0, k * tall * 0.25, height, name, ink, proud + 0.1)


def capped(m, name, f, u, v, radius):
	# A connector under a knurled cap, which a lanyard keeps
	g = f.moved(u, v)
	q = kit.rectangle(radius * 2.5, radius * 2.5, radius * 0.5)
	m.solid("fixed", f"capped.{name}.flange", g, q, -0.5, 1.6, "panel", 0.6)
	for k, (x, y) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
		m.screw("fixed", f"capped.{name}.screw.{k}", g.moved(0, 0, 1.5), x * radius * 0.97, y * radius * 0.97, 1.9)
	n = np.arange(72)
	a = n * 2 * np.pi / 72
	rim = np.stack([np.cos(a), np.sin(a)], 1) * radius * (1 - 0.035 * (n % 3 == 0))[:, None]
	rows = np.array([g.ring(rim * k, out) for k, out in ((0.96, 1.4), (1.0, 2.2), (1.0, 8.6), (0.94, 9.6), (0.66, 9.6), (0.6, 8.8))])
	m.loft("fixed", f"capped.{name}", rows, "steel_dark", closed=True, smooth=False)
	m.cap("fixed", f"capped.{name}.top", rows[-1], "steel_dark", g.at(0, 0, 0))
	t = np.linspace(0, 1, 40)[:, None]
	a, b, c, d = (np.array(p) * radius for p in ((0.2, 0.0), (1.5, 0.7), (1.7, -1.9), (0.9, -1.75)))
	line = a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t * t * (1 - t) + d * t ** 3
	out = np.interp(t[:, 0], [0, 0.18, 0.55, 1], [9.2, 9.8, 2.0, 1.6])
	m.tube("fixed", f"capped.{name}.lanyard", np.array([g.at(*p, h) for p, h in zip(line, out)]), 0.75, "steel", columns=8)
	m.screw("fixed", f"capped.{name}.anchor", g, *d, 2.4, "steel")


def slot(m, f, node, name, u, v, wide, tall, finish="black", brush="brush"):
	# A lever's slot, closed by two rows of bristles that meet along its middle
	m.frame(node, f"slot.{name}", f, kit.rectangle(wide + 5, tall + 5, 3.5) + [u, v], kit.rectangle(wide, tall, 1.5) + [u, v], -0.5, 1.2, finish, 0.2, 0.4)
	for side in (-1, 1):
		m.flat(node, f"slot.{name}.brush.{side}", f, kit.rectangle(wide / 2 - 0.3, tall) + [u + side * wide / 4, v], 0.45, brush)
	m.flat(node, f"slot.{name}.line", f, kit.rectangle(0.8, tall) + [u, v], 0.32, "dark")


def louvre(m, f, name, u, v, wide, tall, slats=8, finish="black"):
	# An outlet's grille: a frame let into the panel, slats that turn the air aft across it, the duct dark behind them
	g = f.moved(u, v)
	m.frame("fixed", f"louvre.{name}", g, kit.rectangle(wide, tall, 2), kit.rectangle(wide - 5, tall - 5, 1), -0.5, 2.2, finish, -14, 0.5, "dark")
	m.flat("fixed", f"louvre.{name}.floor", g, kit.rectangle(wide - 4.6, tall - 4.6), -13.5, "dark")
	step = (tall - 5) / slats
	for k in range(slats):
		at = kit.Face(g.at(0, -tall / 2 + 2.5 + (k + 0.5) * step, -3.0), g.across, g.up * 0.74 + g.normal * 0.67)
		m.solid("fixed", f"louvre.{name}.slat.{k}", at, kit.rectangle(wide - 5, step * 0.95), -0.5, 0.5, finish, 0, foot=True)
	for k in (-1, 0, 1):
		m.solid("fixed", f"louvre.{name}.stay.{k}", g, kit.rectangle(1.4, tall - 5) + [k * (wide - 5) / 4, 0], -5, 0.6, finish, 0.3)


def card(m, f, name, u, v, wide, tall):
	# A white card under a clear cover, ruled for the day's frequencies
	m.solid("fixed", f"card.{name}", f, kit.rectangle(wide, tall, 1.2) + [u, v], -0.3, 1.2, "card", 0.3)
	top = f.moved(u, v, 1.3)
	for k in range(7):
		m.flat("fixed", f"card.{name}.row.{k}", top, kit.rectangle(wide * 0.92, 0.45) + [0, tall * (k / 6 - 0.5) * 0.86], 0.0, "black")
	for k in range(4):
		m.flat("fixed", f"card.{name}.column.{k}", top, kit.rectangle(0.45, tall * 0.86) + [wide * (k / 3 - 0.5) * 0.92, 0], 0.03, "black")


def cautions(m, f, u, v, wide, tall, words):
	# A block of small caution lights, each lettered: the letters light, the lens stays dark
	high, broad = tall / len(words), wide / len(words[0])
	for i, row in enumerate(words):
		for j, text in enumerate(row):
			name, x, y = "caution_" + text.lower().replace(" ", "_"), u + (j + 0.5) * broad - wide / 2, v + tall / 2 - (i + 0.5) * high
			m.lamp(name, f, x, y, broad - 0.8, high - 0.8, "amber", proud=1.0)
			lines = text.split(" ")
			lines = [lines[0], " ".join(lines[1:])] if len(lines) > 1 else lines
			rows(m, f, "fixed", name, x, y, "\n".join(lines), 1.75, 1.35, out=1.15, lamp=name, colour="amber")


def lay(m, name, spec, node="fixed"):
	# One panel and everything on it; returns its face
	f = face(spec)
	finish = spec.get("finish", "panel")
	if "base" in spec:      # a plate wider than the box under it: its sides run in to the box's outline over the first `deep` inches
		q, b, bevel = np.array(scaled(spec["outline"])), np.array(scaled(spec["base"])), spec.get("bevel", 0.03) * I
		rows = [f.ring(b, -spec["thick"] * I), f.ring(b, -spec["deep"] * I), f.ring(q, -bevel), f.ring(kit.inset(q, bevel), 0.0)]
		m.loft(node, name, np.array(rows), finish, closed=True, smooth=False)
		m.cap(node, f"{name}.top", rows[-1], finish, f.at(*q.mean(0), -1000))
	elif "notch" in spec:      # its corners cut away round the fasteners that hold it, whose heads lie down on what it stands on
		q, r = np.array(scaled(spec["outline"])), spec["notch"] * I
		line = []
		for i, b in enumerate(q):
			if i not in spec.get("notched", range(len(q))):
				line.append(b)
				continue
			way = [(p - b) / np.linalg.norm(p - b) for p in (q[i - 1], q[(i + 1) % len(q)])]
			middle = (way[0] + way[1]) / np.linalg.norm(way[0] + way[1])
			line += [b + r * d / np.linalg.norm(d) for t in np.linspace(0, 1, 9) for d in [way[0] * (1 - t) ** 2 + middle * 2 * t * (1 - t) + way[1] * t ** 2]]
			m.fastener(node, f"{name}.stud.{i}", f.moved(0, 0, -3.4), *(b + middle * r * 0.52), 4.0)
		m.solid(node, f"{name}.base", f, kit.inset(q, 0.3), -spec.get("thick", 0.5) * I, -3.4, finish, 0.0)
		m.solid(node, name, f, np.array(line), -3.6, 0.0, finish, spec.get("bevel", 0.03) * I)
	elif "outline" in spec:
		m.solid(node, name, f, outline(scaled(spec["outline"]), np.asarray(spec.get("radius", 0), float) * I), -spec.get("thick", 0.5) * I, 0.0, finish, spec.get("bevel", 0.03) * I, middle=scaled(spec["centre"]) if "centre" in spec else None)
	m.lit = "console" if spec["lean"] > 80 else "panel"
	place(m, name, f, spec.get("parts", []), node, finish)
	m.lit = "panel"
	return f


def place(m, name, f, parts, node="fixed", finish="panel"):
	for k, (kind, at, how) in enumerate(grouped(parts)):
		own = f"{name}.{kind}.{k}"
		g, f = f, f.moved(0, 0, how.pop("lift", 0.0)) if kind != "window" else f      # what stands on a raised plate
		if kind == "key":
			m.key(at[0], f, *at[1:3], **how)
		elif kind == "knob":
			m.knob(at[0], f, *at[1:3], **how)
		elif kind == "toggle":
			m.toggle(at[0], f, *at[1:3], **how)
		elif kind == "guard":
			m.guarded(at[0], f, *at[1:3], **how)
		elif kind == "loop":
			loop(m, at[0], f, *at[1:3], **how)
		elif kind == "handle":
			handle(m, at[0], f, *at[1:3])
		elif kind == "lamp":
			if how.pop("round", False):
				how["outline"] = kit.circle(at[3] / 2, 20)
			m.lamp(at[0], f, *at[1:], **({"node": node} | how))
		elif kind == "button":
			ring = how.pop("ring", None)
			forms.button(m, at[0], f, *at[1:3], None, **how)
		elif kind == "fourway":
			forms.fourway(m, at[0], f, *at[1:3], **how)
		elif kind == "louvre":
			louvre(m, f, at[0], *at[1:5], **how)
		elif kind == "card":
			card(m, f, at[0], *at[1:5])
		elif kind == "cautions":
			cautions(m, f, *at)
		elif kind == "frame":      # a thin rim round a block of lights
			u, v, wide, tall = at[0]
			m.frame(node, own, f, kit.rectangle(wide, tall, 1.5) + [u, v], kit.rectangle(wide - 3, tall - 3, 1.5) + [u, v], -0.5, 1.6, how.get("finish", finish), 0.0, 0.4)
		elif kind == "window":
			m.window(at[0], f, *at[1:5], **how)
		elif kind == "port":
			m.port(at[0], f, *at[1:4], **how)
		elif kind == "wheel":
			m.wheel(at[0], f, *at[1:5], **how)
		elif kind == "vent":
			m.vent(at[0], f, *at[1:3], **how)
		elif kind == "text":
			rows(m, f, node, own, at[1], at[2], at[0], **how)
		elif kind == "turned":      # lettering that does not run level, `turn` degrees clockwise
			m.text(at[0], f, at[1], at[2], how.get("height", 2.6), node, how["turn"])
		elif kind == "column":      # a title down a panel's edge, a letter a row
			high = how.get("height", 3.0)
			for i, letter in enumerate(at[0]):
				if letter != " ":
					m.text(letter, f, at[1], at[2] + ((len(at[0]) - 1) / 2 - i) * high * how.get("gap", 1.5), high, node)
		elif kind == "dial":
			m.dial(at[0], f, *at[1:4], **how)
		elif kind == "legend":      # lettering lit by a lamp: a lens's caption
			rows(m, f, node, own, at[2], at[3], at[1], lamp=at[0], **how)
		elif kind == "table":      # a printed card or placard: rows of lettering on a plate
			m.solid(node, own, f, kit.rectangle(at[3], at[4], 0.5) + [at[1], at[2]], -0.3, 0.5, how.get("finish", "black"), 0.2)
			rows(m, f, node, own, at[1], at[2], at[0], how.get("height", 2.0), out=0.7)
		elif kind == "line":
			stroke(m, f, node, at[0], **how)
		elif kind == "bracket":
			bracket(m, f, node, *at, **how)
		elif kind == "screws":
			for i, (u, v) in enumerate(at[0]):
				m.screw(node, f"{own}.{i}", f, u, v, **how)
		elif kind == "fasteners":
			for i, (u, v) in enumerate(at[0]):
				m.fastener(node, f"{own}.{i}", f, u, v, **how)
		elif kind == "marks":
			marks(m, f, node, own, *at, **how)
		elif kind == "striped":
			striped(m, f, node, own, *at, **how)
		elif kind == "selector":
			selector(m, at[0], at[1], f, *at[2:4], **how)
		elif kind == "rocker":
			rocker(m, at[0], f, *at[1:3], **how)
		elif kind == "capped":
			capped(m, at[0], f, *at[1:3], **how)
		elif kind == "joint":      # the gap between two plates, painted dark
			for i, (a, b) in enumerate(zip(at[0][:-1], at[0][1:])):
				a, b = np.asarray(a, float), np.asarray(b, float)
				n = np.array([a[1] - b[1], b[0] - a[0]]) / np.linalg.norm(b - a) * how.get("wide", 0.9) / 2
				m.flat(node, f"{own}.{i}", f, np.array([a - n, b - n, b + n, a + n]), 0.25, how.get("finish", "dark"))
		elif kind == "hazard":
			m.hazard(node, own, f, outline(at[0], how.pop("radius", 0) if "radius" in how else 0), how.pop("out", 0.3), **how)
		elif kind == "plate":
			m.solid(node, own, f, outline(at[0], how.get("radius", 0)), how.get("low", -0.5), how.get("high", 2.0), how.get("finish", finish), how.get("bevel", 0.6), how.get("top"))
		elif kind == "flat":
			m.flat(node, own, f, outline(at[0], how.get("radius", 0)), how.get("out", 0.3), how.get("finish", finish))
		elif kind == "slot":
			slot(m, f, node, at[0], *at[1:5], **how)
		elif kind == "turn":
			m.turned(node, own, f, at[0], at[1], at[2], how.get("finish", finish), how.get("columns", 24), how.get("top"), how.get("smooth", False))
		else:
			raise ValueError(f"{name}: no kind of part called {kind}")
		f = g
