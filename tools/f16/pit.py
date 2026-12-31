# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit as the F-16's glass shows it from outside: the detailed one's own
# pieces (cockpit/), all but the smallest, and what lines the glass's frames.
# Also what the two share: the walls and deck that close it, the head-up
# display and the ACES II seat. The pilot is crew.py's. Numbers in facts.json
# under `pit`; places as in exterior.py: FS, BL, WL, inches. The engine hides
# these nodes from the pilot's own seat, which has the detailed file.
import json
from pathlib import Path

import numpy as np

import airframe
import fittings as F
import mesh
from cockpit import lining

curved = airframe.curved
WHOLE = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())
FACTS = WHOLE["pit"]
LAYOUT = FACTS["layout"]
SIDES = ((1, "right"), (-1, "left"))
NODE, LID = "cockpit", "cockpit_canopy"      # what stays, and what rides on the canopy
SEAT, LEAN = np.array(FACTS["seat"]["at"], float), np.radians(FACTS["seat"]["lean"])
SKIN = airframe.Skin("nose")
SILL = curved(WHOLE["canopy"]["sill"])

# Linear colours, roughness, metalness: the detailed cockpit's
FINISHES = {f"pit_{k}": (lining.COLOURS[k], *lining.SURFACES[k]) for k in lining.SEEN} | {"hud": ((0.55, 0.60, 0.50, 0.16), 0.03, 0)}
LEAST, SMALL, MANY = 8 / 25.4, 35 / 25.4, 24      # a piece no longer than the first is left out; one under the second with more faces than the third is drawn as a prism


def table(rows):
	rows = np.array(rows, float)
	return [curved(rows[:, [0, k]]) for k in range(1, rows.shape[1])]


def wall(s, w):
	"""The skin's half width at a station and waterline, over its widest place or under it."""
	half = SKIN.half(np.array([float(s)]))[0]
	k = int(half[:, 0].argmax())
	part = half[k:] if w >= half[k, 1] else half[: k + 1]
	order = np.argsort(part[:, 1])
	return float(np.interp(w, part[order, 1], part[order, 0]))


def solid(m, name, rings, finish, node=NODE, smooth=False):
	rings = np.asarray(rings, float)
	m.loft(node, name, rings, finish, closed=True, smooth=smooth)
	for k, other, tag in ((0, 1, "a"), (-1, -2, "b")):
		m.cap(node, f"{name}.{tag}", rings[k], finish, rings[other].mean(0) + (rings[other].mean(0) - rings[k].mean(0)))


def disc(m, name, at, way, radius, finish, columns=14, node=NODE):
	u, v = F.around(way)
	t = np.linspace(0, 2 * np.pi, columns + 1)[:-1]
	at = np.asarray(at, float)
	m.cap(node, name, np.array([at + radius * (np.cos(a) * u + np.sin(a) * v) for a in t]), finish, at - np.asarray(way, float))


# --- the glare shield and the head-up display ------------------------------------------------------------------------
def headup(m, top):
	f = FACTS["hud"]
	(s0, w0, h0), (s1, w1, h1) = f["base"], f["top"]
	line = lambda v, off: float(top(v)) + off
	# its body: the housing ahead with a sloped front, the lens behind it, the two side rails with their turned knobs
	rows = []
	for x, off, wide in ((102.0, -2.6, 2.2), (103.4, -0.9, 2.5), (107.4, -0.7, 2.7), (108.6, -1.9, 2.8)):
		w = line(x, off)
		rows.append([[x, b, z] for b, z in ((-wide, line(x, -3.3)), (wide, line(x, -3.3)), (wide, w - 0.5), (wide - 0.8, w), (0.8 - wide, w), (-wide, w - 0.5))])
	solid(m, "hud.housing", rows, "pit_box")
	m.box(NODE, "hud.tray", (113.6, 0, line(113.6, -2.6)), (6.0, 3.1, 0.5), "pit_box", bevel=0.15)
	t = np.linspace(0, 2 * np.pi, 25)[:-1]
	m.cap(NODE, "hud.lens", np.array([[111.4 + 2.0 * np.sin(a), 2.7 * np.cos(a), line(111.4 + 2.0 * np.sin(a), -1.95)] for a in t]), "pit_lens", (111.4, 0, 110))
	m.tube(NODE, "hud.lens.rim", [[111.4 + 2.1 * np.sin(a), 2.8 * np.cos(a), line(111.4 + 2.1 * np.sin(a), -1.9)] for a in np.append(t, t[0])], 0.14, "pit_box", columns=6, ends=False)
	for side, word in SIDES:
		m.tube(NODE, f"hud.arm.{word}", [[x, side * 3.15, line(x, -0.42)] for x in (105.6, 110, 115.2)], 0.28, "pit_box", columns=8)
		m.tube(NODE, f"hud.knob.{word}", [[x, side * 3.6, line(x, -0.45)] for x in (102.2, 102.3, 103.3, 103.4, 104.7, 104.8)], [0.4, 0.55, 0.55, 0.42, 0.42, 0.3], "pit_metal", columns=12)
		# the combiner's post, and the bracket behind it down to the shield
		foot, head = np.array([s0, side * h0, w0]), np.array([s1, side * h1, w1])
		s2, w2 = f["foot"]
		thin = np.array([0, side * 0.34, 0])
		outline = np.array([foot + [-0.35, 0, -0.5], head + [-0.45, 0, 0.1], head + [0.35, 0, 0.05], [s2 - 0.1, side * (h0 + h1) / 2, w2 + 1.2], [s2, side * h0, w2 - 0.4], foot + [2.0, 0, -0.9]])
		inner = np.array([foot + [1.35, 0, 0.35], head + [-0.35, 0, -1.7], [s2 - 0.55, side * (h0 + h1) / 2, w2 + 1.2], [s2 - 0.7, side * h0, w2 + 0.1]])
		solid(m, f"hud.post.{word}", [outline[[0, 1, 2]].tolist() + [(foot + [0.45, 0, 0]).tolist()], (np.array(outline[[0, 1, 2]].tolist() + [(foot + [0.45, 0, 0]).tolist()]) - thin * 1.6).tolist()], "pit_box")
		solid(m, f"hud.bracket.{word}", [[inner[2] + [0, 0, 0], head + [0.3, 0, -0.1], [s2 + 0.1, side * h0, w2 - 0.4], [s2 - 0.7, side * h0, w2 - 0.4]], np.array([inner[2] + [0, 0, 0], head + [0.3, 0, -0.1], [s2 + 0.1, side * h0, w2 - 0.4], [s2 - 0.7, side * h0, w2 - 0.4]]) - thin], "pit_box")
		shoe = [(116.3, line(116.3, 0)), (118.15, line(118.15, 0.02)), (s2 - 0.2, w2 - 0.4), (s2 - 0.2, w2 - 0.05), (118.6, line(118.6, 0.62)), (116.5, line(116.5, 0.5))]      # its foot on the shield's top
		solid(m, f"hud.shoe.{word}", [[[v, side * b, w] for v, w in shoe] for b in (h0 - 0.25, h0 + 0.7)], "pit_box")
	# the glass, its top bowed, and the bright bar at its foot
	k = np.linspace(-1, 1, 11)
	low = np.array([[s0, b * (h0 - 0.35), w0] for b in k])
	high = np.array([[s1 + 0.25 * (1 - b * b), b * (h1 - 0.25), w1 + (f["crown"] - w1) * (1 - b * b)] for b in k])
	glass = np.array([low + (high - low) * t for t in np.linspace(0, 1, 5)])
	m.loft(NODE, "hud.glass", glass, "hud", facing=(-1, 0, 0.5))
	m.loft(NODE, "hud.glass.edge", np.array([high, high + [0.22, 0, 0.02]]), "pit_white", facing=(0, 0, 1), smooth=False)
	m.box(NODE, "hud.bar", (s0 - 0.05, 0, w0 - 0.12), (0.14, h0, 0.14), "pit_metal", bevel=0.03)
	# the camera on its foot, and the two indicators beside the glass
	m.tube(NODE, "hud.camera", [[x, 0, 126.0] for x in (112.4, 112.5, 114.9)], [0.42, 0.52, 0.52], "pit_box", columns=16)
	disc(m, "hud.camera.lens", (112.38, 0, 126.0), (-1, 0, 0), 0.3, "pit_screen", 12)
	m.box(NODE, "hud.camera.foot", (113.8, 0, 125.0), (0.9, 0.35, 0.7), "pit_box", bevel=0.1)
	(a, b), (y0, y1), (z0, z1) = f["box"]
	pitch, wide, tall = f["lamps"]
	for side, word in SIDES:
		# a tall narrow box, its foot drawn in, on a stalk off the shield, and the knob that dims it on its outer side
		mid = (y0 + y1) / 2
		ring = lambda v, k: [[v, side * y, z] for y, z in ((mid - 0.2, z0 + k), (mid + 0.2, z0 + k), (y1 - k, z0 + 0.27), (y1 - k, z1 - k), (y0 + k, z1 - k), (y0 + k, z0 + 0.27))]
		solid(m, f"hud.indicator.{word}", [ring(a, 0.04), ring(a + 0.05, 0), ring(b - 0.05, 0), ring(b, 0.04)], "pit_box")
		x, ground = (a + b) / 2, line((a + b) / 2, 0)
		m.tube(NODE, f"hud.indicator.stalk.{word}", [[x, side * mid, w] for w in (ground - 0.05, ground + 0.17, ground + 0.19, z0 + 0.05)], [0.3, 0.3, 0.2, 0.2], "pit_box", columns=16)
		m.tube(NODE, f"hud.indicator.knob.{word}", [[x + 0.2, side * y, z1 - 0.62] for y in (y1 - 0.05, y1 + 0.45)], 0.05, "pit_metal", columns=8)
		for i in (-1, 0, 1):      # its three lights, facing the pilot
			m.box(NODE, f"hud.indicator.lamp.{word}", (b + 0.02, side * mid, (z0 + 0.27 + z1) / 2 + i * pitch), (0.04, wide / 2, tall / 2), "pit_lens", copy=i + 1)
	m.tube(NODE, "hud.cable", [[104.6, -2.9, line(104.6, -0.5)], [107, -3.2, line(107, 0.1)], [110, -2.9, line(110, -0.3)], [112.6, -3.1, line(112.6, -0.9)]], 0.12, "pit_box", columns=6)


# --- the panel, the consoles, and what closes the cockpit ------------------------------------------------------------
def closing(m):
	"""The sill's trim, walls, floor, bulkhead and the deck under the fixed glass, so no line of sight leaves the cockpit."""
	floor = LAYOUT["floor"]
	(b0, wb0), (b1, wb1) = LAYOUT["bulkhead"]
	behind = lambda w: b0 + (w - wb0) * (b1 - b0) / (wb1 - wb0)
	s = np.linspace(89.5, 172.0, 34)
	for side, word in SIDES:
		rows = []
		for x in s:
			z = float(SILL(x))
			h = wall(x, z)
			lie = lambda w, off: wall(x, w) - off
			rows.append([[x, side * (h + 0.02), z - 0.15], [x, side * (h - 1.1), z + 0.05], [x, side * (h - 2.2), z - 0.1], [x, side * (h - 2.4), z - 1.2], [x, side * min(h - 1.6, lie(z - 3.0, 1.2)), z - 3.0], [x, side * lie(107, 1.5), 107], [x, side * min(lie(100, 1.6), 21.0), 100], [x, side * min(lie(floor, 1.8), 17.0), floor]])
		m.loft(NODE, f"wall.{word}", np.array(rows), lambda i, j: "pit_slot" if j == 0 else "pit_plate" if j < 3 else "pit_wall", inside=(130, 0, 112), inward=True, smooth=False)
		line = np.array([[x, side * wall(x, float(SILL(x))) - side * 1.05, float(SILL(x)) + 0.1] for x in np.linspace(92, 170, 30)])
		m.tube(NODE, f"sill.seal.{word}", line, 0.22, "pit_slot", columns=6)
	b, top = airframe.Skin("glass").half(np.array([LAYOUT["deck"][0][0]]))[0, 0]
	over = float(SILL(LAYOUT["deck"][0][0])) - 0.15      # above the sill it keeps inside the deck's sides
	wide = lambda x, w: min(wall(x, w) - 0.9, 21.0) if w < over else float(np.interp(w, [over, top], [wall(x, over) - 3.0, b - 0.7]))
	m.loft(NODE, "floor", np.array([[[x, b * 17.5, floor] for b in (-1, 1)] for x in np.linspace(89, 156, 4)]), "pit_wall", facing=(0, 0, 1), smooth=False)
	m.loft(NODE, "bulkhead", np.array([[[behind(w), k * wide(behind(w), w), w] for k in np.linspace(-1, 1, 5)] for w in [*np.linspace(wb0, over - 0.01, 8), *np.linspace(over, wb1, 3)]]), "pit_wall", facing=(-1, 0, 0.5), smooth=False)
	m.loft(NODE, "front", np.array([[[89.5, k * (wall(89.5, w) - 0.5), w] for k in np.linspace(-1, 1, 5)] for w in np.linspace(floor, 111.7, 5)]), "pit_slot", facing=(1, 0, 0), smooth=False)
	# the deck behind the seat, up to the glass's foot
	x = np.linspace(LAYOUT["deck"][0][0], 222, 26)
	high = curved(np.array(LAYOUT["deck"] + [[224.0, 130.0]], float))
	low = airframe.Skin("glass").half(x)[:, 0]
	rows = []
	for v, (b, w) in zip(x, low):
		z, dip = min(float(high(v)), w - 0.3), 0.05 + 0.45 * float(np.clip((v - 196) / 8, 0, 1))     # aft, its edge goes under the skin the glass stands on
		rows.append([[v, -b + 0.05, w - dip], [v, -b * 0.93, z + (w - z) * 0.5], [v, -b * 0.82, z], [v, 0, z + 0.2], [v, b * 0.82, z], [v, b * 0.93, z + (w - z) * 0.5], [v, b - 0.05, w - dip]])
	m.loft(NODE, "deck", np.array(rows), "pit_wall", facing=(0, 0, 1), smooth=False)
	first = np.array(rows[0])
	low = first * [1, 1, 0] + [0, 0, over]
	low[[0, -1], 1] = np.array([-1, 1]) * (wall(first[0, 0], over) - 2.6)      # its foot spreads to the deck's sides
	first[[0, -1], 1] *= 0.985
	m.loft(NODE, "deck.front", np.array([first, low]), "pit_wall", facing=(-1, 0, 0), smooth=False)
	for side, word in SIDES:      # under its edges down to the sill, which shows past the raised canopy
		x = behind(over)      # from the bulkhead's edge aft
		start = np.array([x, side * (wall(x, over) - 2.4), over])
		skirt = [[start + (np.array(rows[0][6 if side > 0 else 0]) - start) * 0.05, start, [x, side * (wall(x, over) - 0.05), over]]]
		for r in (r for r in rows if r[0][0] < 194):
			x, z = r[0][0], float(SILL(r[0][0])) - 0.15
			skirt.append([r[6 if side > 0 else 0], [x, side * (wall(x, z) - 2.4), z], [x, side * (wall(x, z) - 0.05), z]])
		m.loft(NODE, f"deck.side.{word}", np.array(skirt, float) - [0, 0, 0.01], "pit_wall", facing=(0, side, 1), smooth=False)
		m.loft(NODE, f"deck.side.back.{word}", (np.array(skirt, float)[:, :2] - [0, side * 0.015, 0.02]).swapaxes(0, 1), "pit_wall", facing=(0, -side, -1), smooth=False)      # and from ahead, beside the bulkhead; laid the other way round, to fold along the same lines
		edge, foot, skin = np.array(skirt[-1], float) - [0, 0, 0.01]      # and closed off at its rear end, from the deck out to the skin
		t = np.linspace(0, 1, 7)
		up = [edge + (skin - edge) * k for k in t]
		up = [np.array([p[0], side * (wall(p[0], p[2]) - 0.05), p[2]]) for p in up]
		end = np.array([[edge + (foot - edge) * k for k in t], [edge, *up[1:]]])
		m.loft(NODE, f"deck.end.{word}", end, "pit_wall", facing=(1, 0, 0), smooth=False)
		m.loft(NODE, f"deck.end.fore.{word}", end - [0.06, 0, 0], "pit_wall", facing=(-1, 0, 0), smooth=False)      # seen from ahead under the raised canopy
	for side, word in SIDES:      # two riveted plates either side of a dark channel (dvids4300957)
		for i, (a, b, near, far) in enumerate(((184.5, 189.5, 3.6, 8.2), (190.2, 199.0, 3.4, 8.0), (199.7, 206.5, 3.0, 6.0))):
			rows = [[[v, side * (near + (far - near) * k), float(high(v)) + lift + 0.9 * (1 - k)] for k in (0, 0.5, 1)] for v, lift in ((a, 0.35), (b, 0.35))]
			m.loft(NODE, f"deck.plate.{word}.{i}", np.array(rows), "pit_plate", facing=(0, 0, 1), smooth=False)
			m.loft(NODE, f"deck.plate.edge.{word}.{i}", np.array([[r[0] for r in rows], [[r[0][0], r[0][1], r[0][2] - 1.6] for r in rows]]), "pit_plate", facing=(0, -side, 0), smooth=False)
			m.loft(NODE, f"deck.plate.end.{word}.{i}", np.array([rows[0], [[x, y, z - 1.3] for x, y, z in rows[0]]]), "pit_plate", facing=(-1, 0, 0), smooth=False)
			for j in range(5):
				for l, r in ((0, rows[0]), (1, rows[1])):
					k = j / 4 * 0.9 + 0.05
					x, y, z = np.array(r[0]) + (np.array(r[2]) - np.array(r[0])) * k
					disc(m, f"deck.rivet.{word}.{i}.{j}.{l}", (x + (0.35 if l == 0 else -0.35), y, z + 0.03), (0, 0, 1), 0.11, "pit_metal", 6)
	m.box(NODE, "deck.box", (176.5, 0, float(high(176.5)) + 0.7), (4.2, 5.4, 0.9), "pit_box", bevel=0.25)
	m.box(NODE, "deck.channel", (194.0, 0, float(high(194.0)) + 0.4), (11.0, 2.6, 0.5), "pit_box", bevel=0.2)
	# the canopy's strut, off the seat's side to the arch: a guess from paf10801close
	m.tube(NODE, "canopy.mount", [[164.5, 0, 117.5], [168.0, 0, 122.0]], [1.5, 1.2], "pit_metal", columns=14)


# --- the seat ----------------------------------------------------------------------------------------------------------
def seated(a, y, u):
	"""A place in the seat's own frame: aft square to its back, out, up along it."""
	return SEAT + [a * np.cos(LEAN) + u * np.sin(LEAN), y, u * np.cos(LEAN) - a * np.sin(LEAN)]


AXES = np.array([seated(1, 0, 0) - SEAT, [0, 1.0, 0], seated(0, 0, 1) - SEAT])


def block(m, name, a, y, u, finish, bevel=0.15, copy=0):
	"""A box in the seat's frame from its bounds."""
	middle = seated(sum(a) / 2, sum(y) / 2, sum(u) / 2)
	m.box(NODE, name, middle, ((a[1] - a[0]) / 2, (y[1] - y[0]) / 2, (u[1] - u[0]) / 2), finish, axes=AXES, bevel=bevel, copy=copy)


def seat(m):
	h = FACTS["seat"]["head"]
	half, front = h["half"], h["front"]
	# the parachute's soft pack in the headbox, bulging over it, and the plate ahead of it with its wavy top
	top = curved(np.array(h["top"], float))
	a = np.linspace(front + 1.4, 12.6, 9)
	rows = []
	for v in a:
		u = float(top(v))
		wide = half - 0.4 - 0.5 * ((v - 7.5) / 6) ** 2
		rows.append([seated(v, y, z) for y, z in ((-wide, 25.0), (-wide - 0.15, u - 5.5), (-wide, u - 2.6), (-wide * 0.86, u - 0.8), (-wide * 0.5, u - 0.1), (0, u), (wide * 0.5, u - 0.1), (wide * 0.86, u - 0.8), (wide, u - 2.6), (wide + 0.15, u - 5.5), (wide, 25.0))])
	solid(m, "seat.pack", rows, "pit_pack")
	wave = [(-half, 24.0), (half, 24.0), (half, 35.6), (half * 0.86, 36.5), (half * 0.6, 36.2), (half * 0.25, 36.7), (-half * 0.25, 36.7), (-half * 0.6, 36.2), (-half * 0.86, 36.5), (-half, 35.6)]
	solid(m, "seat.plate", [[seated(front, y, u) for y, u in wave], [seated(front + 0.45, y, u) for y, u in wave]], "pit_plate")
	block(m, "seat.rest", (front - 1.7, front + 0.1), (-3.6, 3.6), (27.0, 33.8), "pit_pack", 0.7)
	for side, word in SIDES:
		y = lambda p, q: tuple(sorted((side * p, side * q)))
		solid(m, f"seat.wing.{word}", [[seated(p, side * q, u) for p, u in ((front - 1.4, 27.0), (front - 1.4, 33.6), (front - 0.3, 34.4), (front + 0.8, 34.4), (front + 0.8, 26.4))] for q in (half - 0.12, half + 0.12)], "pit_plate")
		block(m, f"seat.beam.{word}", (front + 0.3, front + 1.5), y(half - 0.2, half + 0.55), (4.0, 36.0), "pit_plate", 0.12)
		block(m, f"seat.side.{word}", (front + 0.5, 10.6), y(half + 0.1, half + 1.2), (18.4, 24.6), "pit_box", 0.2)
		block(m, f"seat.case.{word}", (front + 1.4, 9.8), y(half + 0.6, half + 2.6), (11.6, 17.8), "pit_plate", 0.2)
		block(m, f"seat.tag.{word}", (front + 3.0, 7.6), y(half + 2.6, half + 2.64), (13.6, 16.4), "pit_orange", 0)
		block(m, f"seat.placard.{word}", (front + 2.2, 8.2), y(half + 1.2, half + 1.24), (20.2, 22.4), "pit_white", 0)
		for i, u in enumerate((27.0, 30.0, 33.2)):      # the straps and lines down the headbox's side
			line = [seated(front + 1.6 + 0.4 * i, side * (half + 0.15), u + 1.4), seated(front + 4.2, side * (half + 0.22), u + 1.0), seated(9.6, side * (half + 0.05), u - 0.2)]
			m.tube(NODE, f"seat.line.{word}.{i}", line, 0.14, "pit_strap" if i == 1 else "pit_box", columns=6)
		# the back's frame, and the pan's side with its handle
		block(m, f"seat.frame.{word}", (0.2, 5.5), y(7.0, 7.7), (-3.0, 24.0), "pit_plate", 0.15)
		block(m, f"seat.pan.{word}", (-15.5, 4.0), y(7.9, 8.5), (-6.0, 2.6), "pit_plate", 0.25)
		p = FACTS["seat"]["post"]
		q = np.radians(p["lean"])
		up, fore = np.array([np.sin(q), 0, np.cos(q)]), np.array([np.cos(q), 0, -np.sin(q)])
		head = np.array([p["top"][0], side * p["half"], p["top"][1]])
		m.box(NODE, f"seat.post.{word}", head - up * 20, (p["deep"] / 2, p["wide"] / 2, 20), "pit_plate", axes=np.array([fore, [0, 1.0, 0], up]), bevel=0.12)
		m.box(NODE, f"seat.shoe.{word}", head - up * 12, (p["deep"] / 2 + 0.3, p["wide"] / 2 + 0.3, 1.2), "pit_box", axes=np.array([fore, [0, 1.0, 0], up]), bevel=0.12)
	bottle = lambda u: seated(6.2, -(half + 2.6), u)      # clear of the console as the seat rides
	m.tube(NODE, "seat.bottle", [bottle(u) for u in (2.0, 2.5, 3.2, 9.4, 10.0, 10.4)], [0.5, 1.1, 1.35, 1.35, 1.0, 0.4], "pit_bottle", columns=14)
	block(m, "seat.back", (0.0, 1.8), (-6.8, 6.8), (1.0, 25.5), "pit_cushion", 0.6)
	block(m, "seat.shell", (1.7, 4.6), (-7.2, 7.2), (-4.0, 26.0), "pit_plate", 0.3)
	# the pan and its cushion lift toward the knees
	rise = np.radians(16.0)
	fore, up = np.array([-np.cos(rise), 0, np.sin(rise)]), np.array([np.sin(rise), 0, np.cos(rise)])
	m.box(NODE, "seat.cushion", SEAT + fore * 8.3 - up * 1.4, (8.0, 7.4, 1.4), "pit_cushion", axes=np.array([fore, [0, -1.0, 0], up]), bevel=0.8)
	m.box(NODE, "seat.kit", SEAT + fore * 5.3 - up * 5.4, (5.7, 7.8, 2.8), "pit_plate", axes=np.array([fore, [0, -1.0, 0], up]), bevel=0.3)
	ring = SEAT + fore * 17.2 + up * 0.6
	m.tube(NODE, "seat.handle", [ring + [0, 1.5, -2.2], ring + [0, 1.6, 0.2], ring + [0, 0.9, 1.2], ring + [0, -0.9, 1.2], ring + [0, -1.6, 0.2], ring + [0, -1.5, -2.2]], 0.28, "pit_yellow", columns=8)


def lined(part, name, wanted, deep):
	"""The dark inner faces, `deep` behind them, of a part's own faces that `wanted` picks."""
	metal, _ = mesh.chosen(part, lambda *_: np.asarray(wanted, bool))
	sheet = mesh.thick(metal, name, deep, "pit_dark")
	return mesh.chosen(sheet, lambda *_: np.array([i.startswith(name + ".") for i in sheet.islands]))[0]


def frame(m):
	"""What lines the canopy's metal, the fixed glass's, and the skin round the opening."""
	metal = lambda part, at: [f in ("paint", "seal") and i.startswith(at) for f, i in zip(part.finishes, part.islands)]
	part = m.part("canopy")
	m.add(LID, lined(part, "frame", metal(part, ("pane", "fore")), 0.8))
	part = m.part("airframe")
	v = np.array(part.vertices)
	middle = np.array([v[f].mean(0) for f in part.faces])
	near = (middle[:, 0] > 86) & (middle[:, 0] < 232) & (middle[:, 2] > 110)
	outer = np.array([not i.endswith(".under") for i in part.islands])      # the fixed glass has an inner sheet already
	spine = np.array(metal(part, ("body.flare",))) & (middle[:, 0] < 224) & (middle[:, 2] > 128)      # the spine's lip over the fixed glass's end
	point = (middle[:, 0] > 225.5) & (np.abs(middle[:, 1]) < 3)      # the glass's end lies on the spine, too narrow to line: its two sides' linings would cross and stand out
	m.add(NODE, lined(part, "lining", near & outer & ~point & (np.array(metal(part, ("pane", "fore"))) | spine), 0.35))


def pieces(part):
	"""A part's faces by the pieces they make up: which faces share a corner."""
	at = list(range(len(part.vertices)))

	def root(i):
		while at[i] != i:
			at[i] = at[at[i]]
			i = at[i]
		return i
	for f in part.faces:
		a = root(f[0])
		for i in f[1:]:
			at[root(i)] = a
	out = {}
	for k, f in enumerate(part.faces):
		out.setdefault(root(f[0]), []).append(k)
	return list(out.values())


def prism(p, sides=8):
	"""A round piece's places as a prism's: two rings about the axis that differs most from the other two."""
	middle = (p.min(0) + p.max(0)) / 2
	spread, axes = np.linalg.eigh(np.cov((p - p.mean(0)).T))
	k = 0 if spread[1] - spread[0] > spread[2] - spread[1] else 2
	way, u = axes[:, k], axes[:, (k + 1) % 3]
	v = np.cross(way, u)
	q = p - middle
	along, across = q @ way, np.stack([q @ u, q @ v], -1)
	middle = middle + way * (along.min() + along.max()) / 2
	radius = np.linalg.norm(across, axis=1).max()
	a = (np.arange(sides) + 0.5) * 2 * np.pi / sides
	ring = (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v) * radius
	half = max(np.ptp(along) / 2, 0.01)
	return [middle - way * half + ring, middle + way * half + ring], middle


def aboard(m):
	from cockpit import build     # which takes its walls and seat from here
	m.joint(NODE, (0, 0, 0))
	m.joint(LID, (0, 0, 0), "canopy")
	for node, part in build.model().parts.items():
		to, v = m.part(LID if node == "canopy" else NODE), np.array(part.vertices, float).reshape(-1, 3) / 25.4
		for n, faces in enumerate(pieces(part)):
			used = sorted({i for k in faces for i in part.faces[k]})
			p, name = v[used], f"{part.islands[faces[0]].rsplit('.', 2)[0]}.{node}.{n}"
			longest = np.ptp(p, axis=0).max()
			if longest <= LEAST:
				continue
			finish = lambda k: "hud" if part.finishes[k] == "glass" else f"pit_{part.finishes[k]}"
			if longest < SMALL and len(faces) > MANY:
				worn = [finish(k) for k in faces]
				(low, high), middle = prism(p)
				worn = max(sorted(set(worn)), key=worn.count)
				mesh.loft(to, name, [low, high], worn, closed=True)
				for ring, end in ((low, "a"), (high, "b")):
					mesh.cap(to, f"{name}.{end}", ring, worn, middle)
				continue
			at = {i: j for j, i in enumerate(used)}
			to.add(p, [[at[i] for i in part.faces[k]] for k in faces], [finish(k) for k in faces], [[(a / 25.4, b / 25.4) for a, b in part.flat[k]] for k in faces], [f"{name}.{part.islands[k]}" for k in faces], smooth=False)
			to.smooth[-len(faces):] = [part.smooth[k] for k in faces]
	frame(m)
