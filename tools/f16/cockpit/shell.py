# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What closes the cockpit round the pilot: the sills, walls, floor, bulkhead and deck (the exterior's, ../pit.py), the
# trays the consoles' panels are let into, the footwells, the ledge between the shield and the sill, and the canopy's
# frame from inside. The trays' planes are the panels'; the footwells, the floor and all behind the seat are guessed.
# Nothing reaches the skin. FS, BL, WL, inches. numpy only.
import numpy as np

import airframe
import pit
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES
from cockpit.front import Shared, quad, section, under

I = kit.I
FACTS = pit.WHOLE
CANOPY = FACTS["canopy"]
SILL, FLOOR = pit.SILL, pit.LAYOUT["floor"]
# The eye: midway between the pilots' helmets in three side views (facts.json pit.pilot), 4 in ahead of their middle, 2.4
# under it; the head-up glass's top then stands 3.5 degrees over the level. A guess within an inch
EYE = np.array([136.0, 0.0, 131.0]) * I
GLASS = airframe.Skin("glass")
wall = pit.wall


# --- the trays the panels lie in -------------------------------------------------------------
# Each side's faces and their edges: (panel whose plane it is, inboard edge, outboard edge, foremost, rearmost), inches on that face
TRAYS = {"left": ("radio", 3.85, -6.45, 8.75, -27.0), "right": ("lighting", 4.6, -5.75, 8.65, -27.0)}


def tray(m, side, word):
	name, inner, outer, ahead, astern = TRAYS[word]
	if side > 0:
		inner, outer = outer, inner
	f = panels.face(panels.FACTS[name]).moved(0, 0, -0.27 * I)
	v = np.linspace(ahead, astern, 16)
	edge = lambda u: f.at(np.full(len(v), u * I), v * I) / I
	near, far = edge(inner), edge(outer)
	low = np.maximum(near[:, 2], 0)
	reach = np.array([[s, side * (wall(s, w) - 1.2), w + 0.05] for s, w in far[:, [0, 2]]])
	lip = near + [0, -side * 0.12, -0.35]
	foot = np.stack([near[:, 0], near[:, 1] - side * 0.12, np.full(len(v), FLOOR)], 1)
	m.loft("fixed", f"tray.{word}", np.array([near, far]) * I, "frame", facing=(0, 0, 1), smooth=False)
	m.loft("fixed", f"tray.edge.{word}", np.array([far, reach]) * I, "frame", facing=(0, 0, 1), smooth=False)
	m.loft("fixed", f"tray.side.{word}", np.array([near, lip, foot]) * I, "frame", facing=(0, -side, 0), smooth=False)
	return near, reach


def auxiliary(m, side, word, near, reach):
	# The leaning plate ahead of a console: closed out to the wall and down to the floor
	spec = panels.FACTS["gear" if side < 0 else "gauges"]
	f = panels.face(spec).moved(0, 0, -0.02 * I)
	q = np.array(spec["outline"], float)
	inboard = q[np.argsort(q[:, 1])]
	outside = np.array([p for p in inboard if p[0] * side > 1.0 and p[0] * side > 0])
	inside = np.array([p for p in inboard if p[0] * side < 0])
	line = f.at(outside[:, 0] * I, outside[:, 1] * I) / I
	out = np.array([[s, side * (wall(s, w) - 1.2), w] for s, w in line[:, [0, 2]]])
	m.loft("fixed", f"tray.outboard.{word}", np.array([np.vstack([[near[0] * [1, 0, 1] + [0, reach[0, 1] * 0 + line[0, 1], 0]], line]), np.vstack([[reach[0]], out])]) * I, "frame", facing=(1, 0, 1), smooth=False)
	line = f.at(inside[:, 0] * I, inside[:, 1] * I) / I
	line = np.vstack([[near[0]], line, [[108.0, line[-1, 1], 113.4]]])
	foot = line * [1, 1, 0] + [0, -side * 0.0, FLOOR]
	m.loft("fixed", f"footwell.side.{word}", np.array([line, foot]) * I, "frame", facing=(0, -side, 0), smooth=False)
	return line


def footwell(m, side, word, line):
	b = line[-1, 1]
	c = b * 0.82      # drawn in ahead, to stay inside the glare shield's foot
	quad(m, f"footwell.wall.{word}", [(89.6, c, FLOOR), (89.6, c, 113.4), (108.0, b, 113.4), (108.0, b, FLOOR)], "frame", (100, 0, 104))
	o = side * 0.06      # and its other side, which a look past the raised canopy finds beside the ledge
	quad(m, f"footwell.wall.back.{word}", [(89.6, c + o, FLOOR), (89.6, c + o, 113.4), (108.0, b + o, 113.4), (108.0, b + o, FLOOR)], "frame", (100, side * 40, 104))
	quad(m, f"footwell.roof.{word}", [(89.6, 0, 113.3), (89.6, c, 113.3), (108.0, b, 113.3), (111.4, b, 113.3), (111.4, 0, 113.3)], "dark", (100, 0, 80))
	quad(m, f"footwell.roof.top.{word}", [(89.6, 0, 113.31), (89.6, c, 113.31), (108.0, b, 113.31), (111.46, b, 113.31), (111.46, 0, 113.31)], "dark", (110, 0, 130))
	# from the displays' foot down to the roof, and out to the panels on either side
	quad(m, f"footwell.lintel.{word}", [(110.8, side * 3.4, 113.9), (110.8, side * 10.4, 113.9), (111.4, side * 10.4, 113.2), (111.4, side * 3.4, 113.2)], "black", (130, 0, 110))
	quad(m, f"footwell.corner.{word}", [(111.3, b - side * 0.05, 113.3), (111.3, side * 14.0, 113.3), (111.3, side * 14.0, 110.0), (111.3, b - side * 0.05, 110.0)], "frame", (130, 0, 110))
	quad(m, f"footwell.corner.fore.{word}", [(111.24, b - side * 0.05, 113.3), (111.24, side * 14.0, 113.3), (111.24, side * 14.0, 110.0), (111.24, b - side * 0.05, 110.0)], "frame", (90, 0, 110))


def ledge(m, side, word):
	# The pale plate at the sill's height from the shield's foot out to the canopy's sill; its rear end stands on the leaning panel's top
	end = panels.FACTS["shield"]["ledge"]
	x = np.append(np.linspace(95.0, 112.6, 10), [113.2, end])
	inner = lambda s: section(min(s, 113.0))[-1, 0] - 0.15
	rows = np.array([[(s, side * inner(s), float(SILL(s)) + 0.35), (s, side * (wall(s, float(SILL(s))) - 1.9), float(SILL(s)) - 0.03)] for s in x])
	m.loft("fixed", f"ledge.{word}", rows * I, "plate", facing=(0, 0, 1), smooth=False)
	a, b = rows[-1]
	m.loft("fixed", f"ledge.end.{word}", np.array([[a, b], [a - [0.9, 0, 1.6], b - [0.4, 0, 1.6]]]) * I, "frame", facing=(1, 0, 0.2), smooth=False)


# --- the canopy's frame ------------------------------------------------------------------------
def canopy(m):
	s, w = CANOPY["hinge"]
	t = np.linspace(0, 1, 13)
	angle = np.radians(CANOPY["opens"])
	node = m.joint("canopy", np.array([s, 0, w]) * I, None, "rotate", (0, 1, 0), "cockpit.canopy", [[float(a), float(angle * a * a * (3 - 2 * a))] for a in t])
	m.controls[node] = {"flown": True}
	# the rails along the sill: from the skin's opening up and in to the glass's foot
	x = np.linspace(94.4, 177.0, 40)
	foot = GLASS.half(x)[:, 0]
	shield = panels.FACTS["shield"]

	def thick(v, b, w, full):
		# How far in from the glass the rail stands at a height: thinner beside the glare shield, which the canopy has to clear as it opens
		if v > shield["rear"]:
			return full
		q = section(max(v, 95.5))[::-1]
		return min(full, b - float(np.interp(w, q[:, 1], q[:, 0])) - shield["clear"])
	for side, word in SIDES:
		rows = []
		for v, (b, z) in zip(x, foot):
			low = float(SILL(v)) + 0.12
			h = min(wall(v, low), wall(v, min(low + 0.4, 117)))
			z = max(z, low + 0.8)
			rows.append([(v, side * (h - 0.3), low), (v, side * (h - 1.5), low), (v, side * (h - 1.75), low + 0.5), (v, side * (h - 1.95 + (b - 0.9 - h + 1.95) * 0.5), (low + z) / 2 + 0.2), (v, side * (b - thick(v, b, z - 0.25, 0.95)), z - 0.25), (v, side * (b - thick(v, b, z + 0.35, 0.85)), z + 0.35), (v, side * (b - 0.3), z + 0.35)])
		rows = np.array(rows, float) * I
		m.loft(node, f"rail.{word}", rows, lambda i, j: "seal" if j == 0 else "rail", inside=np.array([135, side * 20, 124]) * I, smooth=False)
		for i, v in enumerate((104.0, 121.0, 138.0, 155.0)):      # the hooks that hold it shut
			z = float(SILL(v)) + 1.1
			m.box(node, f"rail.hook.{word}.{i}", np.array([v, side * (wall(v, z - 1) - 2.0), z]) * I, np.array([0.5, 0.25, 0.3]) * I, "steel_dark", bevel=2.5)
		for i, v in enumerate(np.arange(99.0, 172.0, 6.0)):      # and its screws
			b, z = np.array([np.interp(v, x, foot[:, k]) for k in (0, 1)])
			low = float(SILL(v))
			p = np.array([v, side * ((wall(v, low) - 1.95 + b - 0.95) / 2 - 0.05), (low + 0.12 + z) / 2])
			g = kit.Face(p * I, (side, 0, 0), np.array([0, side * (b - wall(v, low) + 1.0), z - low - 0.6]))
			if g.normal[1] * side > 0:
				g = kit.Face(g.middle, -g.across, g.up)
			m.screw(node, f"rail.screw.{word}.{i}", g, 0, 0, 3.4)
	# the arch behind the head, between its two edges, which are given by the angle up from the level at WL 121; `turn` is from the top
	turn = np.linspace(0, 90, 25)
	fore, aft = (np.interp(90 - turn, *np.transpose(CANOPY[k])) for k in ("fore", "aft"))
	aft = aft - 0.08      # clear of the rim of what lines the metal over it

	def ring(at, deep):
		# Places round the glass's inside at a station a turn, `deep` under it, from the top to where the glass's foot cuts it off
		fine = np.linspace(0, 90, 361)
		h = GLASS.half(np.interp(fine, turn, at))
		past = fine >= np.degrees(np.arctan2(h[..., 0], h[..., 1] - 121.0)).max(1)
		turns = np.linspace(0, fine[past.argmax()] if past.any() else 90, len(turn))
		out = []
		for a, v in zip(np.radians(turns), np.interp(turns, turn, at)):
			h = GLASS.half(np.array([v]))[0]
			around = np.arctan2(h[:, 0], h[:, 1] - 121.0)
			order = np.argsort(around)
			r = np.interp(min(a, around.max()), around[order], np.hypot(h[order, 0], h[order, 1] - 121.0)) - deep
			a = min(a, around.max())
			out.append((v, r * np.sin(a), 121.0 + r * np.cos(a)))
		return np.array(out)
	rows = np.array([ring(fore, 0.25), ring(fore, 0.9), ring(fore + 0.6, 1.5), ring(aft - 0.6, 1.5), ring(aft, 0.9), ring(aft, 0.25)]) * I
	m.pair(node, "arch", rows, "rail", inside=np.array([172, 0, 160]) * I, smooth=False)
	m.pair(node, "arch.back", np.array([rows[-1], rows[0]]), "rail", inside=np.array([172, 0, 118]) * I, smooth=False)      # its side against the glass, seen past its feet with the canopy up
	for side, word in SIDES:
		m.cap(node, f"arch.end.{word}", rows[:, -1] * [1, side, 1], "rail", rows[:, -2].mean(0) * [1, side, 1])


def build(m):
	pit.closing(Shared(m, ("front", "floor")))
	# the deck's edge goes under the skin the glass stands on: a rim up to the glass's foot closes what a head turned right round sees over it
	ahead = pit.LAYOUT["deck"][0][0]
	x = np.linspace(ahead, 222.0, 53)
	rows = np.array([[(v, b - 0.05, w - 0.52), (v, b - 0.02, w)] for v, (b, w) in zip(x, GLASS.half(x)[:, 0])])
	for side, word in SIDES:
		m.loft("fixed", f"deck.rim.{word}", rows * [1, side, 1] * I, "wall", facing=(0, -side, 0), smooth=False)
		m.loft("fixed", f"deck.rim.back.{word}", (rows * [1, side, 1] + [0, side * 0.015, 0]) * I, "wall", facing=(0, side, 0), smooth=False)
		# and behind the corner where the deck's front, its side and the wall meet, which the raised seat looks down past
		z = float(SILL(ahead)) - 1.3
		quad(m, f"deck.corner.{word}", [(v, side * (wall(v, z) - off), z) for v, off in ((ahead + 0.3, 4.0), (ahead + 7, 4.0), (ahead + 7, 0.3), (ahead + 0.3, 0.3))], "wall", (ahead, 0, 140))
	quad(m, "floor", [(89.0, -17.5, FLOOR), (89.0, 17.5, FLOOR), (156.0, 17.5, FLOOR), (156.0, -17.5, FLOOR)], "floor", (120, 0, 120))
	quad(m, "front", [(89.6, -11, FLOOR), (89.6, 11, FLOOR), (89.6, 11, 113.4), (89.6, -11, 113.4)], "dark", (110, 0, 100))
	# what the raised canopy shows ahead of the glare shield: a dark deck over the footwells, out to the sills
	first = float(SILL(89.6)) + 0.15
	b = np.linspace(-1, 1, 25) * (wall(89.6, first) - 0.1)
	ahead = np.array([float(airframe.curved(pit.WHOLE["canopy"]["front"])(abs(y))) - 0.7 for y in b])      # just under the edge the canopy closes on
	rows = []
	for t in np.linspace(0, 1, 6):
		x = ahead + (95.1 - ahead) * t
		out = np.array([wall(v, first) - 0.1 for v in x])      # inside the skin at its own height, which leans in
		y = b / b[-1] * out
		rows.append(np.stack([x, y, np.interp(np.abs(y), [10.4, out.max()], [113.45, first])], 1))
	m.loft("fixed", "footwell.deck", np.array(rows) * I, "dark", facing=(0, 0, 1), smooth=False)
	top = np.array([[x, y, max(under(x, y, 0.03), z)] for x, y, z in rows[0]])      # and the wall ahead of it, up to the skin
	m.loft("fixed", "footwell.deck.front", np.array([rows[0], top]) * I, "dark", facing=(1, 0, 0), smooth=False)
	m.loft("fixed", "footwell.deck.rear", np.array([rows[-1], rows[-1] * [1, 1, 0] + [0, 0, 111.6]]) * I, "dark", facing=(1, 0, 0), smooth=False)
	quad(m, "footwell.deck.under", [(95.1, -8.8, 113.45), (95.1, 8.8, 113.45), (108.0, 8.8, 113.45), (108.0, -8.8, 113.45)], "dark", (100, 0, 130))
	for side, word in SIDES:
		near, reach = tray(m, side, word)
		line = auxiliary(m, side, word, near, reach)
		footwell(m, side, word, line)
		ledge(m, side, word)
	canopy(m)
