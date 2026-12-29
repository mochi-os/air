# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the cockpit's panels from panels.json: each a flat plate by its middle, the way across it and the way up it, its
# outline, and what stands on it by kind, name and place (across, up), millimetres. numpy only.
import json
from pathlib import Path

import numpy as np

from cockpit import kit

FACTS = json.loads((Path(__file__).resolve().parent / "panels.json").read_text())


def face(spec):
	return kit.Face(spec["middle"], spec["across"], spec["up"])


def grouped(parts):
	# The rows of a panel, each a kind and what it takes, its last a table of the rest
	for row in parts:
		row = list(row)
		yield row[0], row[1:-1] if isinstance(row[-1], dict) else row[1:], dict(row[-1]) if isinstance(row[-1], dict) else {}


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
	# A small pull handle lying fore and aft in a dark recess, a yellow strip along it
	g = f.moved(u, v, turn=90)
	m.frame("fixed", f"handle.{name}", g, kit.rectangle(34, 17, 2), kit.rectangle(30, 13, 1.5), -0.5, 1.4, "black", -12, 0.4, "dark")
	m.flat("fixed", f"handle.{name}.floor", g, kit.rectangle(30.4, 13.4), -11.5, "dark")
	node = m.control(name, g.at(0, 0, 0), "slide", g.normal, [[0, 0], [1, 28]], positions=2, rest=0, grip=(g.at(0, 0, 3), 9))
	m.solid(node, f"handle.{name}.bar", g, kit.rectangle(27, 8, 2), -4, 2.6, "black", 1.2, foot=True)
	m.flat(node, f"handle.{name}.strip", g, kit.rectangle(23, 4.6), 2.7, "orange")
	for x in (-1, 1):
		m.solid(node, f"handle.{name}.leg.{x}", g, kit.rectangle(3, 5) + [x * 11, 0], -40, -3.5, "steel", 0)


def rows(m, f, node, u, v, words, height=2.6, gap=1.45, out=0.15):
	# Lettering in rows about a middle
	each = words.split("\n")
	for i, row in enumerate(each):
		if row:
			m.text(row, f, u, v + ((len(each) - 1) / 2 - i) * height * gap, height, node, out=out)


def stand(m, f, node, name, u, v, wide, tall, high, finish="panel", radius=2.0, bevel=1.0, low=-0.5, top=None):
	m.solid(node, name, f, kit.rectangle(wide, tall, radius) + [u, v], low, high, finish, bevel, top)


def slot(m, f, node, name, u, v, wide, tall, finish="black", brush="brush"):
	# A lever's slot, closed by two rows of bristles that meet along its middle
	m.frame(node, f"slot.{name}", f, kit.rectangle(wide + 5, tall + 5, 3.5) + [u, v], kit.rectangle(wide, tall, 1.5) + [u, v], -0.5, 1.2, finish, 0.2, 0.4)
	for side in (-1, 1):
		m.flat(node, f"slot.{name}.brush.{side}", f, kit.rectangle(wide / 2 - 0.3, tall) + [u + side * wide / 4, v], 0.45, brush)
	m.flat(node, f"slot.{name}.line", f, kit.rectangle(0.8, tall) + [u, v], 0.32, "dark")


def lay(m, name, spec, node="fixed"):
	# One panel and everything on it; returns its face
	f = face(spec)
	finish = spec.get("finish", "panel")
	if "outline" in spec:
		m.solid(node, name, f, outline(spec["outline"], spec.get("radius", 0)), -spec.get("thick", 12.0), 0.0, finish, spec.get("bevel", 0.8))
	place(m, name, f, spec.get("parts", []), node, finish)
	return f


SET = ("key", "knob", "toggle", "guard", "handle", "lamp", "window", "port", "wheel", "vent", "bracket", "screws", "slot", "turn")
DRAWN = {"text": 0.3, "turned": 0.3, "line": 0.15, "joint": 0.25, "flat": 0.3, "hazard": 0.3}      # how far each stands out where nothing says


def under(q, u, v):
	# Whether a place lies inside an outline
	a, b = np.asarray(q, float), np.roll(np.asarray(q, float), -1, 0)
	cross = (a[:, 1] > v) != (b[:, 1] > v)
	return bool(np.sum(u < (a[cross, 0] + (v - a[cross, 1]) * (b[cross, 0] - a[cross, 0]) / (b[cross, 1] - a[cross, 1]))) % 2)


def place(m, name, f, parts, node="fixed", finish="panel"):
	base, rows_ = f, list(grouped(parts))
	plates = [(at[0], how.get("high", 2.0)) for kind, at, how in rows_ if kind == "plate"]
	for k, (kind, at, how) in enumerate(rows_):
		own = f"{name}.{kind}.{k}"
		# each part stands on the plate it lies on
		if kind == "screws":
			spots = at[0]
		elif kind in ("line", "joint", "flat", "hazard"):
			spots = [q for line in at[0] for q in line] if kind == "line" else at[0]
		else:
			i = next((i for i, x in enumerate(at) if isinstance(x, (int, float))), None)
			spots = [] if i is None or kind == "plate" else [((at[i] + at[i + 1]) / 2, at[i + 2])] if kind == "bracket" else [at[i:i + 2]]
		level = max((high for q, high in plates if any(under(q, *spot) for spot in spots)), default=0.0)
		f = base.moved(0, 0, level) if kind in SET else base
		if kind in DRAWN and level >= how.get("out", 0.0) and level:
			how["out"] = level + DRAWN[kind]
		if kind == "key":
			m.key(at[0], f, *at[1:3], **how)
		elif kind == "knob":
			m.knob(at[0], f, *at[1:3], **how)
		elif kind == "toggle":
			m.toggle(at[0], f, *at[1:3], **how)
		elif kind == "guard":
			m.guarded(at[0], f, *at[1:3], **how)
		elif kind == "handle":
			handle(m, at[0], f, *at[1:3])
		elif kind == "lamp":
			m.lamp(at[0], f, *at[1:], **({"node": node} | how))
		elif kind == "window":
			m.window(at[0], f, *at[1:5], **how)
		elif kind == "port":
			m.port(at[0], f, *at[1:4], **how)
		elif kind == "wheel":
			m.wheel(at[0], f, *at[1:5], **how)
		elif kind == "vent":
			m.vent(at[0], f, *at[1:3], **how)
		elif kind == "text":
			rows(m, f, node, at[1], at[2], at[0], **how)
		elif kind == "turned":      # lettering that does not run level: words, place, degrees clockwise
			m.text(at[0], f, at[1], at[2], how.get("height", 2.6), node, at[3], out=how.get("out", 0.15))
		elif kind == "line":
			stroke(m, f, node, at[0], **how)
		elif kind == "bracket":
			bracket(m, f, node, *at, **how)
		elif kind == "screws":
			for i, (u, v) in enumerate(at[0]):
				m.screw(node, f"{own}.{i}", f, u, v, **how)
		elif kind == "joint":      # the gap between two plates, painted dark
			for i, (a, b) in enumerate(zip(at[0][:-1], at[0][1:])):
				a, b = np.asarray(a, float), np.asarray(b, float)
				n = np.array([a[1] - b[1], b[0] - a[0]]) / np.linalg.norm(b - a) * how.get("wide", 0.9) / 2
				m.flat(node, f"{own}.{i}", f, np.array([a - n, b - n, b + n, a + n]), how.get("out", 0.25), how.get("finish", "dark"))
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
