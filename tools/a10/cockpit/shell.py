# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What closes the A-10C's cockpit round the pilot: the consoles' boxes, the quilted walls over them, the sills, the floor
# and footwells, the deck under the windscreen, what stands behind the seat, and the frames of the windscreen and the
# canopy from inside, which are the exterior's own (../canopy.py) carried a little further in. The consoles' planes are the
# panels'. The floor's height is read where it meets the consoles' sides in commons-a10a-nmusaf-cockpit-3 and 4 (within
# an inch); the footwells ahead of it, the deck and all behind the seat below the glass are guessed. FS, BL, WL, inches.
# numpy only.
import functools
import hashlib
from pathlib import Path

import numpy as np

import airframe
import canopy as hood
import exterior
import mesh as skins
import thin
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, bar, quad, smooth, toward

I = kit.I
HERE = Path(__file__).resolve().parent
# The eye: the helmet's middle in three flight photos (dvids9908673, 9908687 and 9908677 of ../references.json) is FS 253,
# WL 142.5; the eye is 4 in ahead of it and 2 under. The head-up glass's top then stands a degree under the level
EYE = np.array([249.0, 0.0, 140.5]) * I
FLOOR = 101.0
HEELS = FLOOR - 3.9      # the footwells' floor, over the nose gear's well (FS 225, WL 97: facts.json's gear.nose.roof)
HULL, GLASS = airframe.Skin("body"), airframe.Skin("glass")
FRONT, REAR = 230.4, 275.0      # the consoles' two ends
SILL = np.array([(186, 118.0), (194, 118.7), (204.5, 120.0), (224, 121.2), (232, 121.5), (238.2, 120.9), (240.2, 120.0), (245.5, 120.5), (251, 121.5), (261, 123.0), (271, 124.5), (281.5, 126.1), (292, 127.8), (303, 129.7), (312, 130.7), (320, 131.4)], float)      # ../facts.json's canopy.seam aft of FS 238, and the side windows' foot ahead of it


def sill(s):
	return np.interp(s, SILL[:, 0], SILL[:, 1])


@functools.lru_cache(4096)
def outside(s, w):
	# Half the width of the aircraft at a station and a height: the hull's or the glass's, whichever stands further out
	g, h = GLASS.half(np.array([float(s)]))[0], HULL.half(np.array([float(s)]))[0]
	wide = h[:, 0].argmax()
	b = float(np.interp(w, h[wide:, 1], h[wide:, 0], right=0.0)) if w >= h[wide, 1] else float(np.interp(w, h[: wide + 1, 1], h[: wide + 1, 0]))
	return max(b, float(np.interp(w, g[:, 1], g[:, 0], left=0.0, right=0.0)))


# --- the consoles --------------------------------------------------------------------------------
# Each side's planes, front and rear, by a place on them (FS, WL) and their lean, inboard and outboard, and the stations
# they meet at: the port console slopes up later, for the throttles' plate (panels.json)
PLANES = {1: {"front": (235.3, 112.9, 70), "rear": (248, 110.75, 87), "break": 240.05, "front_outer": (235.3, 113.0, 72), "rear_outer": (248, 111.4, 86), "break_outer": 238.0},
	-1: {"front": (235.12, 112.46, 64.6), "rear": (248, 110.75, 85.5), "break": 236.83, "front_outer": (235.3, 113.22, 74.4), "rear_outer": (248, 111.4, 86), "break_outer": 239.9}}
ROLL, SEAT = float(np.tan(np.radians(13))), 17.02      # the outboard row's turn toward the pilot, and where the two rows meet


def plane(side, name, s):
	at, w, lean = PLANES[side][name]
	return w + (at - s) * float(np.tan(np.radians(90 - lean)))


def inner(s, side):
	return plane(side, "front" if s < PLANES[side]["break"] else "rear", s)


def outer(s, b, side):
	return plane(side, "front_outer" if s < PLANES[side]["break_outer"] else "rear_outer", s) + (b - 19.9) * ROLL


def console(m, side, word):
	fold, fold_outer = PLANES[side]["break"], PLANES[side]["break_outer"]
	s = np.unique(np.concatenate([np.linspace(FRONT, min(fold, fold_outer), 4), [fold, fold_outer], np.linspace(max(fold, fold_outer), REAR, 8)]))
	deep, lip = 0.32, 10.95
	rows = []
	for v in s:
		a, far = inner(v, side), min(outside(v, outer(v, 22.6, side)) - 0.3, 24.2)
		rows.append([(v, side * b, w) for b, w in ((lip + 0.25, a), (lip + 0.25, a - deep), (SEAT, a - deep), (SEAT, outer(v, SEAT, side) - deep), (far, outer(v, far, side) - deep))])
	m.loft("fixed", f"tray.{word}", np.array(rows) * I, "frame", facing=(0, 0, 1), smooth=False)
	edge = np.array([[(v, side * b, inner(v, side) + w) for b, w in ((lip + 0.25, 0.0), (lip - 0.08, 0.0), (lip - 0.16, -0.1), (lip - 0.16, -0.62), (lip, -0.7))] + [(v, side * lip, FLOOR - 0.05)] for v in s])
	m.loft("fixed", f"tray.edge.{word}", edge * I, "frame", inside=np.array([250, side * 14, 100]) * I, smooth=False)
	# the crossbar at the slope's foot, and the frame at its head
	bar(m, f"tray.bar.{word}", [(fold - 0.05, side * b, inner(fold, side) + 0.03) for b in (lip + 0.05, 17.0)], 0.34, 0.5, "frame", (0, 0, 1), bevel=0.05)
	bar(m, f"tray.bar.outer.{word}", [(fold_outer, side * b, outer(fold_outer, b, side) + 0.02) for b in (17.1, 22.3)], 0.3, 0.5, "frame", (0, 0, 1), bevel=0.05)
	bar(m, f"tray.head.{word}", [(FRONT + 0.1, side * b, w) for b, w in ((lip, inner(FRONT, side) - 0.2), (17.0, inner(FRONT, side) - 0.2), (22.3, outer(FRONT, 22.3, side) - 0.2))], 0.3, 0.5, "frame", (0, 0, 1), bevel=0.05)
	head = [(FRONT, side * lip, HEELS), (FRONT, side * lip, inner(FRONT, side)), (FRONT, side * SEAT, inner(FRONT, side)), (FRONT, side * 22.4, outer(FRONT, 22.4, side)), (FRONT, side * 24, FLOOR + 6), (FRONT, side * 24, HEELS)]
	quad(m, f"tray.front.{word}", head, "frame", (-1, 0, 0))
	for i, v in enumerate(np.arange(233.0, 268, 5.5)):      # rivets along the side's foot
		m.turned("fixed", f"tray.rivet.{word}.{i}", toward(np.array([v, side * lip, FLOOR + 0.7]) * I, (1, 0, 0), (0, 0, 1), (0, -side, 0)), 0, 0, [(3.4, -0.3), (3.2, 0.7), (2.0, 1.3)], "frame", 10)


def quilt(m, side, word):
	# The padded grey cloth on the wall over a console, sewn in diamonds
	s, t = np.linspace(FRONT + 0.4, REAR, 92), np.linspace(0, 1, 19)
	rows = []
	for v in s:
		low, high = np.array([min(outside(v, outer(v, 22.6, side)) - 0.35, 23.6), 0.0]), np.array([0.0, sill(v) - 1.55])
		low[1] = outer(v, low[0], side) - 0.9
		high[0] = outside(v, sill(v)) - 1.75
		row = []
		for k in t:
			b, w = low + (high - low) * k
			b = min(b + 0.55 * np.sin(np.pi * k), outside(v, w) - 0.42)      # it bellies out to the skin
			x, y = v / 2.6, w / 2.6
			puff = np.sqrt(abs(np.sin(np.pi * (x + y) / 1.0)) * abs(np.sin(np.pi * (x - y) / 1.0)))
			row.append((v, side * (b - 0.3 * puff * min(1.0, 9 * k - 1.2, 9 * (1 - k)) * (k > 0.14)), w))
		rows.append(row)
	m.loft("fixed", f"quilt.{word}", np.array(rows) * I, "quilt", inside=np.array([250, side * 40, 116]) * I)


def rails(m, side, word):
	# The black sill the canopy shuts on, its worn metal strip along the top
	s = np.concatenate([np.linspace(226.6, 238.2, 7), np.linspace(239.2, 311, 40)])
	rows = np.array([[(v, side * (h + b), w + z) for b, z in ((-0.14, -0.14), (-1.85, -0.14), (-2.1, -0.4), (-2.1, -1.45), (-1.7, -1.75), (-0.6, -1.75))] for v, h, w in ((v, outside(v, sill(v)), sill(v)) for v in s)])
	m.loft("fixed", f"sill.{word}", rows * I, "rail", inside=np.array([268, side * 21, 122]) * I, smooth=False)
	bar(m, f"sill.strip.{word}", [(v, side * (outside(v, sill(v)) - 1.45), sill(v) - 0.12) for v in np.linspace(241, 300, 24)], 0.42, 0.1, "steel", (0, 0, 1), bevel=0.02)
	for i, v in enumerate((243.5, 256.0, 268.5, 281.0, 293.0)):      # the sockets the canopy's hooks run into
		h, w = outside(v, sill(v)) - 2.15, sill(v) - 0.8
		m.box("fixed", f"sill.socket.{word}.{i}", np.array([v, side * h, w]) * I, np.array([0.95, 0.16, 0.42]) * I, "steel_dark", bevel=1.5)
		m.box("fixed", f"sill.socket.hole.{word}.{i}", np.array([v, side * (h - 0.17), w]) * I, np.array([0.5, 0.02, 0.2]) * I, "dark")
		for k in (-0.72, 0.72):
			m.turned("fixed", f"sill.socket.bolt.{word}.{i}.{k}", toward(np.array([v + k, side * (h - 0.16), w]) * I, (1, 0, 0), (0, 0, 1), (0, -side, 0)), 0, 0, [(3.0, -0.2), (2.8, 1.2), (1.6, 1.9)], "steel", 8)


# --- the floor and the wells ahead of it -------------------------------------------------------------
def floor(m):
	fore, aft, lip = 217.4, 241.0, 10.95
	b = 5.0      # the strip either side of the stick's sunken plate
	for side, word in SIDES:
		m.loft("fixed", f"floor.{word}", np.array([[(v, side * y, w) for y, w in ((b, FLOOR - 0.45), (b, FLOOR), (lip + 0.02, FLOOR))] for v in np.linspace(fore, 268, 12)]) * I, "deck", facing=(0, -side * 0.2, 1), smooth=False)
		# the grey strips riveted over the plate's joints (dvidsv953583-t2813)
		for i, y in enumerate((b + 0.6, lip - 0.75)):
			bar(m, f"floor.strip.{word}.{i}", [(fore + 0.2, side * y, FLOOR + 0.02), (241.0, side * y, FLOOR + 0.02)], 1.1, 0.07, "frame", (0, 0, 1), bevel=0.02)
		for i, v in enumerate(np.linspace(fore + 1.5, 240, 9)):
			m.turned("fixed", f"floor.rivet.{word}.{i}", toward(np.array([v, side * (b + 0.6), FLOOR + 0.055]) * I, (1, 0, 0), (0, 1, 0), (0, 0, 1)), 0, 0, [(3.6, -0.2), (3.4, 0.6), (2.2, 1.2)], "steel_dark", 10)
	quad(m, "floor.plate", [(fore, -b, FLOOR - 0.45), (fore, b, FLOOR - 0.45), (aft, b, FLOOR - 0.45), (aft, -b, FLOOR - 0.45)], "deck", (0, 0, 1))
	quad(m, "floor.fore", [(fore, -15, FLOOR), (fore, 15, FLOOR), (fore, 15, HEELS), (fore, -15, HEELS)], "wall", (-1, 0, 0))
	quad(m, "floor.aft", [(aft, -b, FLOOR - 0.45), (aft, b, FLOOR - 0.45), (aft, b, 93), (aft, -b, 93)], "wall", (1, 0, 0))
	quad(m, "floor.under", [(aft, -11, 93), (aft, 11, 93), (REAR, 11, 93), (REAR, -11, 93)], "dark", (0, 0, 1))
	for side, word in SIDES:
		quad(m, f"floor.under.side.{word}", [(aft, side * b, FLOOR), (268, side * b, FLOOR), (268, side * b, 93), (aft, side * b, 93)], "dark", (0, -side, 0))
		quad(m, f"floor.under.wall.{word}", [(268, side * lip, FLOOR), (REAR, side * lip, FLOOR), (REAR, side * lip, 93), (268, side * lip, 93)], "dark", (0, -side, 0))
		quad(m, f"floor.under.end.{word}", [(268, side * b, FLOOR), (268, side * lip, FLOOR), (268, side * lip, 93), (268, side * b, 93)], "dark", (1, 0, 0))


def footwells(m):
	# Dark tunnels to the pedals either side of the pedestal, a grey frame at each one's outer side
	fore, low, high = 201.0, HEELS, 117.6
	quad(m, "footwell.end", [(fore, -15, low), (fore, 15, low), (fore, 15, high), (fore, -15, high)], "dark", (1, 0, 0))
	quad(m, "footwell.floor", [(fore, -15, low), (fore, 15, low), (217.4, 15, low), (217.4, -15, low)], "wall", (0, 0, 1))
	quad(m, "footwell.roof", [(fore, -15, high), (fore, 15, high), (229.6, 15, high), (229.6, -15, high)], "dark", (0, 0, -1))
	for side, word in SIDES:
		quad(m, f"footwell.side.{word}", [(fore, side * 15, low), (fore, side * 15, high), (FRONT, side * 15, high), (FRONT, side * 15, low)], "wall", (0, -side, 0))
		quad(m, f"footwell.step.{word}", [(217.4, side * 10.9, FLOOR), (217.4, side * 15, FLOOR), (FRONT, side * 15, FLOOR), (FRONT, side * 10.9, FLOOR)], "deck", (0, 0, 1))
		for i, v in enumerate((208.5, 219.5)):      # the ribs that carry the consoles' fronts
			bar(m, f"footwell.rib.{word}.{i}", [(v, side * 14.7, low), (v, side * 14.7, high)], 1.3, 0.6, "frame", (0, -side, 0), bevel=0.08)
		bar(m, f"footwell.strut.{word}", [(217.8, side * 13.2, FLOOR), (221.5, side * 13.6, 109.0), (222.5, side * 14.0, 117.4)], 1.5, 0.5, "frame", (0.3, -side, 0), bevel=0.08)
		bar(m, f"footwell.brace.{word}", [(228.5, side * 12.0, FLOOR), (222.0, side * 13.4, 110.5)], 0.9, 0.4, "frame", (0, -side, 0.4), bevel=0.06)


def pedestal(m):
	# The grey box the circuit breakers stand on, between the footwells
	f = panels.face(panels.FACTS["pedestal"])
	top, foot, half = 4.55, -8.25, 3.45
	m.solid("fixed", "pedestal.face", f, kit.rounded(np.array([(half, foot), (half, top), (-half, top), (-half, foot)]) * I, 2.5), -0.9 * I, -0.12 * I, "frame", 1.2)
	a, b = f.at(0, top * I, -0.8 * I) / I, f.at(0, foot * I, -0.8 * I) / I
	for side, word in SIDES:
		quad(m, f"pedestal.side.{word}", [(a[0], side * half * 0.985, a[2]), (b[0], side * half * 0.985, b[2]), (b[0] - 0.4, side * half * 0.985, FLOOR - 0.45), (218.5, side * half * 0.985, FLOOR - 0.45), (218.5, side * half * 0.985, a[2])], "frame", (0, side, 0))
	quad(m, "pedestal.foot", [(b[0], -half * 0.985, b[2]), (b[0], half * 0.985, b[2]), (b[0] - 0.4, half * 0.985, FLOOR - 0.45), (b[0] - 0.4, -half * 0.985, FLOOR - 0.45)], "dark", (1, 0, 0))
	quad(m, "pedestal.back", [(218.5, -half, FLOOR - 0.45), (218.5, half, FLOOR - 0.45), (218.5, half, a[2]), (218.5, -half, a[2])], "frame", (-1, 0, 0))
	quad(m, "pedestal.crown", [(218.5, -half, a[2]), (218.5, half, a[2]), (a[0], half, a[2]), (a[0], -half, a[2])], "frame", (0, 0, 1))


# --- the deck under the windscreen ------------------------------------------------------------------
def deck(m):
	# Black, from the windscreen's foot to the instrument panel, and the closing plates beside the panel
	s = np.concatenate([[191.7, 194], np.linspace(198, 228.8, 10)])
	k = np.linspace(-1, 1, 15)
	m.loft("fixed", "ledge", np.array([[(v, y * (outside(v, sill(v) - 0.35) - 0.12), sill(v) - 0.35) for y in k] for v in s]) * I, "shield", facing=(0, 0, 1), smooth=False)
	for side, word in SIDES:
		q = [(228.9, 16.2), (230.15, 16.2)]
		high, low = float(sill(229)) - 0.36, 110.0
		m.loft("fixed", f"ledge.side.{word}", np.array([[(a, side * b, w), (a, side * (outside(a, w) - 0.15), w)] for (a, b), w in zip(np.linspace(q[0], q[1], 7), np.linspace(high, low, 7))]) * I, "black", facing=(1, 0, 0), smooth=False)
		quad(m, f"ledge.gap.{word}", [(229.2, side * 14.9, 109.0), (229.2, side * 17.4, 109.0), (229.2, side * 17.4, 118.2), (229.2, side * 14.9, 118.2)], "black", (1, 0, 0))
	# the instruments' cowl: their plate's upper half carried forward and down
	plate = panels.face(panels.FACTS["main"])
	top = np.array([(16.2, -0.6), (12.95, 8.75)]) * I
	back = plate.at(top[:, 0], top[:, 1], -0.45 * I) / I
	low = np.array([[back[0, 0], back[0, 1], 119.5], back[0], back[1], [back[1, 0], 0, back[1, 2]]])
	rows = [low, low - [7.0, 0, 0] * np.ones((4, 1)), np.array([(210.0, 12.6, 119.0), (210.0, 12.0, 121.2), (210.0, 10.2, 126.8), (210.0, 0, 127.2)]), np.array([(206.5, 11.2, 118.6), (206.5, 10.9, 119.5), (206.5, 9.6, 120.2), (206.5, 0, 120.4)])]
	m.pair("fixed", "ledge.cowl", np.array(rows) * I, "shield", inside=np.array([220, 0, 100]) * I, smooth=False)
	# the plate ahead of the head-up display, its four openings
	f = toward(np.array([200.2, 0, 121.7]) * I, (0, 1, 0), (-1, 0, -0.18), (0, 0, 1))
	m.solid("fixed", "ledge.plate", f, kit.rounded(np.array([(4.5, -5.4), (3.9, 6.6), (-3.9, 6.6), (-4.5, -5.4)]) * I, 5), -30, 3, "case", 1.2)
	for i, (u, v) in enumerate(((-1.05, 2.0), (1.05, 2.0), (-1.05, 4.1), (1.05, 4.1))):
		m.solid("fixed", f"ledge.plate.opening.{i}", f, kit.rectangle(1.45 * I, 1.45 * I, 8) + [u * I, v * I], 2, 3.4, "dark", 0.2)


# --- behind the seat ------------------------------------------------------------------------------------
def aft(m):
	# The bulkhead the seat's rails stand against, the deck over it at the sill's height, the end wall under the fairing
	end = 317.05      # just behind the canopy's own rear edge, so the plate there can reach the skin all round
	s = np.linspace(REAR, end, 10)
	lean = lambda w: 263.9 + (w - 97.7) * 0.2549      # the seat's rails', just behind them
	quad(m, "bulkhead.slope", [(lean(93), -10.95, 93), (lean(93), 10.95, 93), (lean(123.6), 10.95, 123.6), (lean(123.6), -10.95, 123.6)], "wall", (-1, 0, 0.3))
	for side, word in SIDES:
		quad(m, f"bulkhead.cheek.{word}", [(lean(93), side * 10.94, 93), (lean(123.6), side * 10.94, 123.6), (REAR, side * 10.94, 123.6), (REAR, side * 10.94, 93)], "wall", (0, side, 0))
	quad(m, "bulkhead.lid", [(lean(123.6), -10.94, 123.6), (lean(123.6), 10.94, 123.6), (REAR, 10.94, 123.6), (REAR, -10.94, 123.6)], "wall", (0, 0, 1))      # seen from behind, under the headrest's box
	edge = [(float(outside(REAR, w)) - 0.3, w) for w in np.linspace(108.0, float(sill(REAR)) - 1.6, 7)]      # out to the skin, past the cloth's end
	quad(m, "bulkhead", [(REAR, -21.5, 93), (REAR, 21.5, 93)] + [(REAR, b, w) for b, w in edge] + [(REAR, -b, w) for b, w in edge[::-1]], "wall", (-1, 0, 0))
	m.loft("fixed", "deck", np.array([[(v, y * (outside(v, sill(v) - 1.65) - 0.4), sill(v) - 1.65) for y in np.linspace(-1, 1, 9)] for v in s]) * I, "black", facing=(0, 0, 1), smooth=False)
	low, tall = float(sill(312.5)) - 1.65, np.linspace(131, 140, 181)
	crown = float(max(w for w in tall if outside(end, w) > 0.2))
	ring = [(float(outside(end, w)) - 0.12, w) for w in np.linspace(low, crown - 0.1, 16)] + [(0.0, crown)]
	quad(m, "deck.end", [(end, b, w) for b, w in ring] + [(end, -b, w) for b, w in ring[-2::-1]], "black", (-1, 0, 0))
	# what stands on it: the electronics' black box behind the headrest, its strap, its connectors aft, on a dark frame
	# (dvids9369076 for what they are; their places off dvids9908697 and 9908687, within an inch; the box's breadth guessed)
	z = lambda v: float(sill(v)) - 1.65
	m.box("fixed", "deck.box", np.array([279.2, 0, 135.4]) * I, np.array([3.2, 5.6, 3.6]) * I, "case", bevel=4)
	m.box("fixed", "deck.box.rear", np.array([284.0, 0, 134.6]) * I, np.array([1.8, 4.9, 2.6]) * I, "black", bevel=4)
	for i, (y, w) in enumerate(((-3.2, 136.1), (-0.6, 136.1), (2.4, 135.8), (-2.2, 133.4), (1.4, 133.3))):
		f = toward(np.array([285.8, y, w]) * I, (0, 1, 0), (0, 0, 1), (1, 0, 0))
		m.turned("fixed", f"deck.box.connector.{i}", f, 0, 0, [(0.62 * I, -0.5), (0.62 * I, 9), (0.5 * I, 10), (0.5 * I, 24), (0.3 * I, 30)], "steel", 18)
		m.tube("fixed", f"deck.box.lead.{i}", smooth(np.array([(286.9, y, w), (288.1, y, w - 0.5), (288.9, y * 1.05, w - 2.6), (289.3, y * 1.2, z(289) + 0.4)]) * I, 14, closed=False), 0.3 * I, "black", columns=10)
	for side, word in SIDES:
		m.box("fixed", f"deck.box.strap.{word}", np.array([278.2, side * 5.66, 135.0]) * I, np.array([1.3, 0.06, 0.32]) * I, "card")
		m.box("fixed", f"deck.box.plate.{word}", np.array([277.8, side * 5.68, 137.0]) * I, np.array([0.7, 0.08, 1.4]) * I, "black", bevel=1)
		for i, (v, w) in enumerate(((276.8, 138.2), (281.5, 138.2), (276.8, 132.6), (281.5, 132.6))):
			m.screw("fixed", f"deck.box.screw.{word}.{i}", toward(np.array([v, side * 5.6, w]) * I, (1, 0, 0), (0, 0, 1), (0, side, 0)), 0, 0, 3.6, "steel", 1.2)
		bar(m, f"deck.box.leg.{word}", [(276.9, side * 4.6, z(276.9) - 0.2), (276.9, side * 4.6, 132.0)], 1.6, 0.5, "black", (0, side, 0), bevel=0.05)
		bar(m, f"deck.box.brace.{word}", [(286.0, side * 4.6, z(286) - 0.2), (278.6, side * 4.6, 132.0)], 1.2, 0.4, "black", (0, side, 0), bevel=0.05)
	m.box("fixed", "deck.battery", np.array([279.4, 9.0, 134.9]) * I, np.array([2.4, 1.9, 2.4]) * I, "olive", bevel=5)
	m.box("fixed", "deck.battery.foot", np.array([279.4, 9.0, (z(279) + 132.4) / 2]) * I, np.array([1.5, 1.4, (132.6 - z(279)) / 2]) * I, "case", bevel=3)
	for i, k in enumerate((-0.6, 0.6)):
		m.tube("fixed", f"deck.battery.lead.{i}", smooth(np.array([(279.4 + k, 9.0, 137.2), (279.8 + 1.4 * k, 8.8, 139.6), (282.2 + k, 7.4, 139.2), (284.0, 4.4 - k, 135.6)]) * I, 16, closed=False), 0.16 * I, "black", columns=8)
	# the drum of the canopy's actuator across the deck, on two lugs, and the ram up to the canopy
	m.tube("fixed", "deck.drum", np.array([(294.0, -5.5, z(294) + 3.4), (294.0, 5.5, z(294) + 3.4)]) * I, 1.9 * I, "black", columns=28)
	for side, word in SIDES:
		m.box("fixed", f"deck.drum.lug.{word}", np.array([294.0, side * 5.9, z(294) + 1.9]) * I, np.array([1.6, 0.3, 1.95]) * I, "steel_dark", bevel=3)
	for side, word in SIDES:      # hoses and looms down each side
		m.tube("fixed", f"deck.loom.{word}", smooth(np.array([(276.0, side * 13.5, z(276) + 0.4), (283, side * 14.2, z(283) + 0.6), (293, side * 13.6, z(293) + 0.6), (306, side * 11.0, z(306) + 0.6)]) * I, 22, closed=False), 0.5 * I, "black", columns=10)


EASE = 1.6      # inches over which the frames' insides are turned round a corner of the skin


# --- the frames, taken from the exterior ---------------------------------------------------------------
@functools.lru_cache(1)
def taken():
	"""The frames' sheets as the exterior cuts them, behind its glass's skin: {name: (vertices, faces)}, inches. It takes
	half a minute, so the last answer is kept beside the references, under what it came from."""
	import json
	import pickle
	own = [(HERE.parent / n).read_bytes() for n in ("canopy.py", "airframe.py", "mesh.py")] + [json.dumps({k: airframe.FACTS[k] for k in ("canopy", "body")}, sort_keys=True).encode(), b"6"]
	key = hashlib.sha256(b"".join(own)).hexdigest()
	kept = HERE.parent / "references" / "research" / "cockpit-frames.pickle"
	if kept.exists():
		found = pickle.loads(kept.read_bytes())
		if found["key"] == key:
			return found["sheets"]
	sheets, thick, grain = {}, skins.thick, hood.GRAIN

	def spied(part, name, *rest, **how):
		sheets[name] = part
		return thick(part, name, *rest, **how)
	skins.thick = spied
	try:
		m = exterior.Model()
		hood.GRAIN = 0.6      # finer than the exterior's: the eye is a foot and a half from the bow
		fore = skins.Part()
		m.pair(fore, "fore", hood.grid(hood.stations(airframe.BODY["ends"][0] + 30, 345)), "paint", inside=(240, 0, 90), along=2, round_=2)
		hood.fit(m, fore)
	finally:
		skins.thick, hood.GRAIN = thick, grain
	out = {n: (np.array(p.vertices), [list(f) for f in p.faces]) for n, p in sheets.items()}
	if kept.parent.exists():
		kept.write_bytes(pickle.dumps({"key": key, "sheets": out}))
	return out


def lining_of(name, deep, proud=0.16):
	"""A frame's inside: the sheet `deep` within the skin, and the walls round its openings, `proud` of the exterior's own."""
	vertices, faces = taken()[name]
	p = skins.Part()
	p.add(vertices, faces, "rail", [[(0, 0)] * len(f) for f in faces], name)
	at, way = facing()
	normal = np.concatenate([np.exp(-(((v[:, None] - at[None]) / EASE) ** 2).sum(-1)) @ way for v in np.array_split(vertices, max(1, len(vertices) // 400))])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-18)[:, None]
	return vertices, faces, normal, skins.rims(p), vertices - normal * deep


def theirs(name, vertices):
	"""The inside of the exterior's own frame, laid off by its plain normals (canopy.py's fit), a place for each of the sheet's,
	and each place's number once those in one place are one."""
	part = skins.Part()
	faces = taken()[name][1]
	part.add(vertices, faces, "rail", [[(0, 0)] * len(f) for f in faces], name)
	number, plain = skins.welded(part), np.zeros_like(vertices)
	for f in faces:
		n = sum(np.cross(vertices[f[i]] - vertices[f[0]], vertices[f[i + 1]] - vertices[f[0]]) for i in range(1, len(f) - 1))
		for i in f:
			plain[number[i]] += n
	plain /= np.maximum(np.linalg.norm(plain, axis=1), 1e-18)[:, None]
	return vertices - plain[number] * {"windscreen.frame": 1.6, "canopy.frame": hood.FACTS["deep"]}[name], number


def cleared(own, number, vertices, normal, back, least=0.12):
	"""How much further in each place of a frame's inside goes to lie `least` behind the exterior's own."""
	need = np.zeros(len(vertices))
	for a in range(0, len(vertices), 200):
		d = own[None] - back[a:a + 200, None]
		along = -(d * normal[a:a + 200, None]).sum(-1)
		beside = np.linalg.norm(d + along[..., None] * normal[a:a + 200, None], axis=-1)
		need[a:a + 200] = np.where((beside < 0.6) & (np.abs(along) < 1.2), along, -9).max(1)
	need = np.maximum(need + least, 0)
	out = np.zeros(len(vertices))
	for a in range(0, len(vertices), 200):      # eased, never less than any place near by asks for
		far = np.linalg.norm(back[None] - back[a:a + 200, None], axis=-1)
		out[a:a + 200] = (np.where(far < 2.4, need * np.clip(1.6 - far / 1.5, 0, 1), 0)).max(1)
	return out[number]


@functools.lru_cache(1)
def facing():
	"""Every face of all the frames' sheets: its middle, and its normal times its area. Read together, so that two frames lie
	along each other at their seam, and neither folds over itself where the skin turns."""
	at, way = [], []
	for vertices, faces in taken().values():
		for f in faces:
			at.append(vertices[f].mean(0))
			way.append(sum(np.cross(vertices[f[i]] - vertices[f[0]], vertices[f[i + 1]] - vertices[f[0]]) for i in range(1, len(f) - 1)) / 2)
	return np.array(at), np.array(way)


def framed(m, node, name, sheet, deep, proud=0.16, finish="rail"):
	vertices, faces, normal, edges, back = lining_of(sheet, deep, proud)
	shift = np.zeros_like(vertices)
	walls = []
	for chain, closed in edges:
		ring = chain + chain[:1] if closed else chain
		for a, b in zip(ring[:-1], ring[1:]):
			n = np.cross(vertices[b] - vertices[a], normal[a])
			k = np.linalg.norm(n)
			if k > 1e-9:
				shift[a] += n / k
				shift[b] += n / k
		walls.append(ring)
	p = skins.Part()
	p.vertices = [tuple(v) for v in vertices]
	shift = shift[skins.welded(p)]      # the two halves keep corners of their own along the crown: both move
	k = np.linalg.norm(shift, axis=1, keepdims=True)
	way = into = np.where(k > 1e-9, shift / np.maximum(k, 1e-9), 0)
	shift = way * proud
	# the exterior's walls round the same openings lean by its own normals, and stood through these along the side windows' feet:
	# each inner corner goes as far into the opening as clears them, eased along its edge
	own, number = theirs(sheet, vertices)
	far = np.where(k[:, 0] > 1e-9, ((own - back) * way).sum(1) + 0.48, 0)
	rim = np.nonzero(k[:, 0] > 1e-9)[0]
	near = np.linalg.norm(vertices[rim][:, None] - vertices[rim][None], axis=-1)
	ahead = way[rim] @ way[rim].T > 0.5
	wide = np.zeros(len(vertices))
	wide[rim] = np.maximum((np.where((near < 2.4) & ahead, np.maximum(far[rim], 0)[None] * np.clip(1.6 - near / 1.5, 0, 1), 0)).max(1), proud + 0.12)
	# what lies within an inch and a half of an edge goes with it, less the further in
	lean = way * wide[:, None]
	loose = np.nonzero(k[:, 0] <= 1e-9)[0]
	apart = np.linalg.norm(vertices[loose][:, None] - vertices[rim][None], axis=-1)
	pull = np.exp(-((apart / 0.5) ** 2)) + 1e-12
	lean[loose] = (pull @ lean[rim]) / pull.sum(1, keepdims=True) * np.clip(1 - apart.min(1) / 1.5, 0, 1)[:, None]
	part = m.part(node)
	top, rest = vertices - normal * 0.12 + shift, back + shift
	moved = lean - shift - normal * cleared(own, number, vertices, normal, back)[:, None]
	edge = lambda low, b, a: np.array([top[b], top[a], low[a], low[b]])      # a stretch of the frame's edge, from its outer side to its inside's
	sides = [(b, a) for ring in walls for a, b in zip(ring[:-1], ring[1:])]
	# four slivers, under 2.5 mm across, have corners that cross as they lie: those need only stay as narrow
	whole, slivers = [f for f in faces if not creased(rest[f], rest[f])], [f for f in faces if creased(rest[f], rest[f])]
	inside, look, along = rest + moved, whole, sides
	for _ in range(80):      # no face folded over by it: what bounds one goes less far
		folded = {number[i] for f in look if creased(inside[f], rest[f]) for i in f} | {number[i] for s in along if creased(edge(inside, *s), edge(rest, *s)) for i in s}
		folded |= {number[i] for f in slivers if across(inside[f]) > thin.SLIVER * 1000 / I for i in f}
		if not folded:
			break
		moved[np.isin(number, list(folded))] *= 0.92
		inside, look, along = rest + moved, [f for f in whole if folded & {number[i] for i in f}], [s for s in sides if folded & {number[i] for i in s}]
	else:
		raise ValueError(f"{name}: faces still folded over")
	laid = [flattened(back[f]) for f in faces]      # as they lay before that: seen along an axis, the ones that moved lie over their neighbours
	faces, sheets, islands = [f[::-1] for f in faces], [], []
	for i, (f, (flat, way)) in enumerate(zip(faces, laid)):
		flat = flat[::-1]
		alone = lapping(inside[f], flat)      # a few lean so far that the triangles they are cut into would lie over one another there: each on a patch of its own
		sheets.append((level(inside[f]) if alone else flat) * I)
		islands.append(f"{name}.inside.{way}" + (f".{i}" if alone else ""))
	part.add(inside * I, faces, finish, sheets, islands, smooth=True)
	pane = round_glass(vertices, edges) if sheet == "canopy.frame" else None
	for i, ring in enumerate(walls):
		if i == pane:      # its corners crowd where the bow turns into the sill, and pleat: one even strip lies over them all
			bead(m, node, name, finish, *beading(vertices[ring], into[ring], normal[ring], top[ring], inside[ring], own[ring], inside))
			continue
		run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(vertices[ring], axis=0), axis=1))]) * I
		outer, low, n = top[ring] * I, inside[ring] * I, len(ring)
		part.add(np.vstack([outer, low]), [[j + 1, j, j + n, j + 1 + n] for j in range(n - 1)], finish, [[(run[j + 1], 0), (run[j], 0), (run[j], deep * I), (run[j + 1], deep * I)] for j in range(n - 1)], f"{name}.edge.{i}", smooth=False)


def round_glass(vertices, edges):
	"""Which of the canopy frame's edges runs round the glass."""
	return max(range(len(edges)), key=lambda i: -np.abs(hood.aside(hood.PANE)(vertices[edges[i][0]])).mean())


BEAD, LEVELS = 0.35, np.array([0.12, 0.42, 0.85, 1.3])      # inches: how far apart its rings stand, and how deep in the opening its columns run
OVER, EASED = 0.7, 0.6      # how far it laps over the frame's inside, and over what length it is evened out


def beading(line, way, normal, top, low, own, sheet):
	"""A strip round the glass, from under its edge to the frame's inside and a little over that, lying clear of everything the
	opening's walls hold, ours and the exterior's: its places (rings, columns, 3), and at each ring its line, the way into the
	opening, the skin's normal, how far out it stands at each level and how deep its corner lies."""
	new = np.concatenate([[True], np.linalg.norm(np.diff(line, axis=0), axis=1) > 0.02])
	p, f, n = line[new], way[new], normal[new]
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	count = int(round(run[-1] / BEAD))
	s = np.linspace(0, run[-1], count + 1)
	closed = np.linalg.norm(p[0] - p[-1]) < 0.05
	even = lambda q: np.stack([np.interp(s, run, q[:, k]) for k in range(q.shape[1])], 1)

	def eased(q, wide):      # no further than the window the most is taken over reaches
		k = np.arange(-int(np.ceil(wide * 2 / BEAD)), int(np.ceil(wide * 2 / BEAD)) + 1)
		g = np.exp(-((k * BEAD / wide) ** 2) / 2)
		at = np.arange(len(q))[:, None] + k
		at = at % (len(q) - 1) if closed else np.clip(at, 0, len(q) - 1)
		return (q[at] * (g / g.sum()).reshape((1, -1) + (1,) * (q.ndim - 1))).sum(1)
	p, f, n = eased(even(p), 0.45), eased(even(f), 0.7), eased(even(n), 0.7)
	t = (np.roll(p, -1, 0) - np.roll(p, 1, 0)) if not closed else np.concatenate([p[1:], p[1:2]]) - np.concatenate([p[-2:-1], p[:-1]])
	if not closed:
		t[0], t[-1] = p[1] - p[0], p[-1] - p[-2]
	unit = lambda q: q / np.linalg.norm(q, axis=1, keepdims=True)
	t = unit(t)
	n = unit(n - (n * t).sum(1, keepdims=True) * t)
	side = np.cross(t, n)
	side *= np.sign((side * f).sum(1, keepdims=True))
	k = np.linspace(0, 1, 13)[:, None, None]
	filled = lambda a, b: (lambda w: np.concatenate([w[:, :-1] + (w[:, 1:] - w[:, :-1]) * j for j in np.linspace(0, 1, 6)], 1).reshape(-1, 3))(a[None] * (1 - k) + b[None] * k)
	wall = np.concatenate([filled(top, low), filled(line, own)])
	corner = filled(low, low)
	reach = 2 * EASED + 0.15
	out, deep, back = np.zeros((len(p), len(LEVELS) + 1)), np.zeros(len(p)), np.zeros(len(p))
	for i in range(len(p)):
		def seen(q):
			d = q - p[i]
			d = d[(np.abs(d @ t[i]) < reach) & ((d ** 2).sum(1) < 16)]      # beside it, not across the cockpit
			return d @ side[i], -(d @ n[i])
		u, h = seen(corner)
		deep[i] = h[np.abs(u) < 1.6].max() + 0.06
		u, h = seen(wall)
		near = np.abs(u) < 1.6
		for j, level in enumerate([*LEVELS, deep[i] - 0.1]):
			out[i, j] = u[near & (np.abs(h - level) < 0.4)].max() + 0.1
		u, h = seen(sheet)
		near = (u > out[i, -1] - OVER - 0.5) & (u < out[i, -1]) & (h < deep[i] + 1.0)
		back[i] = max(h[near].max() if near.any() else 0, deep[i] - 0.06) + 0.05
	out, deep, back = eased(np.maximum.accumulate(out, 1), EASED), eased(deep, EASED), eased(back, EASED)
	rows = [(out[:, j], np.full(len(p), h)) for j, h in enumerate(LEVELS)]
	rows += [(out[:, -1], deep - 0.12), (out[:, -1] - 0.04, deep - 0.035), (out[:, -1] - 0.13, deep), (out[:, -1] - OVER, back), (out[:, -1] - OVER - 0.03, back - 0.3)]
	places = np.stack([p + side * u[:, None] - n * h[:, None] for u, h in rows], 1)
	return places, p, side, n, out, deep


def bead(m, node, name, finish, places, *rest):
	m.loft(node, f"{name}.bead", places * I, finish, along=max(1, len(places) // 24), inside=EYE, inward=True)


@functools.lru_cache(1)
def beaded():
	"""The strip round the glass as frames() lays it."""
	pit = kit.Pit()
	held = []
	global bead
	was, bead = bead, lambda m, node, name, finish, *how: held.append(how)
	try:
		framed(pit, "fixed", "arch.canopy", "canopy.frame", 1.92)
	finally:
		bead = was
	return held[0]


def stands(at, deep):
	"""How far into the opening the strip stands beside a place on the glass's edge, at a depth."""
	_, p, _, _, out, _ = beaded()
	i = np.linalg.norm(p - np.asarray(at, float), axis=1).argmin()
	return float(np.interp(deep, LEVELS, out[i, :-1]))


def across(p):
	"""How wide a face is where it is narrowest."""
	middle = p - p.mean(0)
	return np.ptp(middle @ np.linalg.svd(middle)[2][1])


def creased(p, was):
	"""Whether a face's outline has come to cross itself, or turned over."""
	ways = [np.cross(q[1:-1] - q[0], q[2:] - q[0]) for q in (p, was)]
	n, m = ways[0].sum(0), ways[1].sum(0)
	if n @ m <= 0:
		return True
	if (ways[0] @ n > 0).all():
		return False
	u = p[1] - p[0]
	v = np.cross(n, u)
	try:
		cut = skins.ears([(float(q @ u), float(q @ v / np.linalg.norm(n))) for q in p - p[0]])
	except ValueError:
		return True
	return any(np.cross(p[b] - p[a], p[c] - p[a]) @ n < -1e-9 * (n @ n) for a, b, c in cut)      # the last of them is what was left, whichever way it faces


def lapping(p, q):
	"""Whether any of the triangles a face will be cut into (thin.cut) is turned over where it is laid, q: it lies over the others there."""
	a, b, c = (q[list(k)] for k in zip(*thin.cut(p * I / 1000)))
	u, v = b - a, c - a
	area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
	return (area * np.sign(area.sum())).min() < -1e-9


def level(p):
	"""A face laid out on its own plane."""
	n = np.cross(p[1:-1] - p[0], p[2:] - p[0]).sum(0)
	n = n / np.linalg.norm(n)
	u = np.cross(np.eye(3)[np.abs(n).argmin()], n)
	u /= np.linalg.norm(u)
	return np.column_stack([(p - p[0]) @ u, (p - p[0]) @ np.cross(n, u)])


def flattened(p):
	"""A face laid flat, near enough for a frame: from the side where it stands upright, else from above; and which way it looks."""
	n = np.cross(p[1] - p[0], p[2] - p[0])
	a = np.abs(n)
	k = 2 if a[2] >= max(a[0], a[1]) else 1 if a[1] >= a[0] else 0
	return p[:, [i for i in range(3) if i != k]], "xyz"[k] + (".fore" if n[k] < 0 else ".back")


def frames(m):
	framed(m, "fixed", "arch.windscreen", "windscreen.frame", 1.72)
	s, w = hood.FACTS["hinge"]
	t = np.linspace(0, 1, 17)
	node = m.joint("canopy", np.array([s, 0, w]) * I, None, "rotate", (0, 1, 0), "cockpit.canopy", [[float(a), float(np.radians(hood.FACTS["opens"]) * a * a * (3 - 2 * a))] for a in t])
	m.controls[node] = {"flown": True}
	framed(m, node, "arch.canopy", "canopy.frame", 1.92)
	fittings(m, node)


@functools.lru_cache(1)
def rounds():
	"""The glass's edge on the canopy's bow, from the crown to starboard: (inches from the crown, places, the skin's normals)."""
	vertices, _, normal, edges, _ = lining_of("canopy.frame", 1.0)
	edge = max((c for c, _ in edges), key=lambda c: -np.abs(hood.aside(hood.PANE)(vertices[c])).mean())
	p, n = vertices[edge], normal[edge]
	pick = (p[:, 1] >= -1e-6) & (p[:, 0] < 241.0) & (p[:, 2] > 126.0)
	p, n = p[pick], n[pick]
	order = np.argsort(np.arctan2(p[:, 1], p[:, 2] - 120))
	p, n = p[order], n[order]
	keep = np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-3])
	p, n = p[keep], n[keep]
	return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]), p, n


def on_bow(run, deep=0.0, aft=0.0):
	"""A place on the bow: `run` inches from the crown (to port below zero), `deep` within the skin, `aft` of the strip on its edge; and
	its way along, the skin's normal, and the way its edge faces."""
	s, p, n = rounds()
	at = lambda r: np.array([np.interp(r, s, p[:, k]) for k in range(3)])
	r, side = abs(run), -1.0 if run < 0 else 1.0
	here, out = at(r), np.array([np.interp(r, s, n[:, k]) for k in range(3)])
	along = at(r + 0.4) - (at(r - 0.4) if r > 0.4 else at(0.4 - r) * [1, -1, 1])
	along, out = along / np.linalg.norm(along), out / np.linalg.norm(out)
	face = np.cross(along, out)
	face *= np.sign(face[0]) / np.linalg.norm(face)
	turn = np.array([1, side, 1])
	aft = aft + stands(here * turn, deep)
	return (here - out * deep + face * aft) * turn, along * turn, out * turn, face * turn


def fittings(m, node):
	# On the bow's aft face: three curved mirrors, a row of snaps down each side, a yellow pull handle at each foot; along
	# the rails a thin shroud and a louvred flood light, and to starboard the pilot's lamp in its clamp
	# (dvidsv393813-t132, dvidsv593024-t13, dvids9369076; their sizes by eye against the bow's breadth)
	last = rounds()[0][-1]
	for name, middle, long in (("middle", 0.0, 3.9), ("left", -10.4, 3.5), ("right", 10.4, 3.5)):
		at, along, out, face = on_bow(middle, 1.05, 0.95)
		look = EYE / I - at
		look = look / np.linalg.norm(look) + np.array([1.0, 0, 0.02])
		look /= np.linalg.norm(look)
		across = along - look * (along @ look)
		across *= np.sign(across[1]) / np.linalg.norm(across)
		f = toward(at * I, across, np.cross(look, across), look)
		t = np.sin(np.linspace(-1, 1, 23) * np.pi / 2)
		spine = np.array([f.of(on_bow(middle + long * k, 1.05, 0.95)[0] * I)[:2] for k in t])
		def ring(half, less):
			line = spine * [(long * I - less) / (long * I), 1]
			w = np.stack([np.zeros(len(t)), half * (1 - np.abs(t) ** 7) ** 0.5], 1)
			return np.vstack([line - w, (line + w)[::-1][1:-1]])
		case, glass = ring(0.98 * I, 0.0), ring(0.98 * I - 3.0, 3.0)
		m.solid(node, f"arch.mirror.{name}", f, case, -9, 0, "black", 1.4, foot=True)
		m.flat(node, f"arch.mirror.glass.{name}", f, glass, 0.4, "metal")
		m.mirrors.append({"at": f.at(0, 0, 0.6), "normal": f.normal, "right": f.across, "up": f.up, "size": [2 * long * I - 6, 1.96 * I - 6], "outline": glass, "joint": node})
		for k in (-0.55, 0.55):
			a, b = on_bow(middle + long * k, 1.05, -0.1)[0], on_bow(middle + long * k, 1.05, 0.5)[0]
			a, b = a * I, b * I
			near, far = f.of(a)[2], f.of(b)[2]
			m.tube(node, f"arch.mirror.post.{name}.{k}", np.array([a, a + (b - a) * np.clip((-7.0 - near) / (far - near), 0, 1)]), 0.3 * I, "black", columns=12)      # ends within the case, short of the glass
	for side, word in SIDES:
		for i, run in enumerate([15.4 + 1.75 * k for k in range(7)] + [5.4]):      # the row runs on over the side mirror (dvidsv593024-t13)
			at, along, out, face = on_bow(side * run, 1.0, 0.05)
			f = toward(at * I, along, out, face)
			m.turned(node, f"arch.snap.{word}.{i}", f, 0, 0, [(0.44 * I, -1.0), (0.44 * I, 1.2), (0.36 * I, 2.4), (0.16 * I, 3.0)], "black", 20)
		handle(m, node, side, word, last - 4.2)
		rail(m, node, side, word)


def handle(m, node, side, word, run):
	# A hollow yellow pull: a rounded loop to put the fingers through, drawn in to its foot on the bow
	at, along, out, face = on_bow(side * run, 1.15, 0.0)
	f = toward(at * I, out, along, face)
	loop = lambda long, wide: kit.rounded(np.array([(wide / 2, -long / 2), (wide / 2, long / 2), (-wide / 2, long / 2), (-wide / 2, -long / 2)]) * I, wide * 0.49 * I, 6)
	rows = [(2.4, 0.75, -0.1), (2.9, 0.95, 0.5), (3.6, 1.2, 1.35), (3.8, 1.3, 1.62), (3.72, 1.22, 1.7), (3.5, 1.0, 1.7), (3.42, 0.92, 1.6), (2.7, 0.7, 0.5), (2.3, 0.5, 0.25)]
	m.loft(node, f"arch.handle.{word}", np.array([f.ring(loop(a, b), o * I) for a, b, o in rows]), "yellow", closed=True, smooth=False)
	m.cap(node, f"arch.handle.floor.{word}", f.ring(loop(2.3, 0.5), 0.25 * I), "yellow", f.at(0, 0, -1000))


def rail(m, node, side, word):
	low = np.array([(p[0], p[1]) for p in hood.PANE if 243 < p[0] < 300 and p[1] < 140])
	low = low[np.argsort(low[:, 0])]
	seam = np.array([(p[0], p[1]) for p in hood.SEAM if 239 < p[0] < 312 and p[1] < 132])
	seam = seam[np.argsort(seam[:, 0])]
	top = lambda v: float(np.interp(v, low[:, 0], low[:, 1]))
	foot = lambda v: float(np.interp(v, seam[:, 0], seam[:, 1]))
	def at(v, share, deep):
		w = foot(v) + (top(v) - foot(v)) * share
		return np.array([v, side * (outside(v, w) - deep), w])
	v = np.linspace(245.5, 291, 26)
	_, line, into, skin, out, corner = beaded()
	here = np.nonzero((line[:, 1] * side > 0) & (line[:, 2] < 140) & (line[:, 0] > 243) & (line[:, 0] < 293))[0]
	here = here[np.argsort(line[here, 0])]
	lies = (line + into * (out[:, -1:] - 0.62) - skin * (corner[:, None] + 0.14))[here]      # over the strip round the glass, its top edge a little past the strip's corner
	along = lambda rows: np.stack([np.interp(v, lies[:, 0], rows[here, j] if len(rows) == len(line) else rows[:, j]) for j in range(3)], 1)
	half = np.interp(v, [245.5, 247, 289, 291], [0.45, 0.75, 0.75, 0.45])[:, None]
	head, hem = along(lies) + along(into) * half, along(lies) - np.array([0, 0.148 * side, 0.989]) * half      # its head as the frame leans, or it cuts into the strip; its foot in, before what the exterior has there
	bar(m, f"arch.shroud.{word}", (head + hem) / 2, np.linalg.norm(head - hem, axis=1), 0.07, "rail", np.array([0, -0.989 * side, 0.148]) - along(skin), node)
	for i, k in enumerate(np.linspace(247, 289, 7)):
		m.box(node, f"arch.shroud.clip.{word}.{i}", at(k, 0.93, 2.1) * I, np.array([0.45, 0.24, 0.1]) * I, "rail", bevel=1)
	for i, k in enumerate(np.arange(243.5, 306, 3.4)):      # the rivets of its seal's retainer
		p = at(k, 0.22, 1.93)
		m.turned(node, f"arch.rivet.{word}.{i}", toward(p * I, (1, 0, 0.1), (0, 0, 1), (0, -side, 0.05)), 0, 0, [(3.0, -0.6), (2.8, 0.7), (1.7, 1.3)], "stud", 9)
	p = at(257.5, 0.5, 1.95)
	f = toward(p * I, (1, 0, 0.13), (-0.13, 0, 1), (0, -side, 0.08))
	m.frame(node, f"arch.flood.{word}", f, kit.rectangle(3.3 * I, 2.2 * I, 2), kit.rectangle(2.95 * I, 1.85 * I, 1.5), -4, 11, "case", 7.0, 0.8)
	m.flat(node, f"arch.flood.glass.{word}", f, kit.rectangle(3.0 * I, 1.9 * I), 7.0, "card")
	for i in range(7):
		m.box(node, f"arch.flood.slat.{word}.{i}", f.at(0, (i - 3) * 0.25 * I, 8.6), (1.46 * I, 0.5, 1.5), "white", axes=[f.across, f.up, f.normal])
	m.lamps[f"flood_{word}"] = {"at": f.at(0, 0, 7.4), "normal": f.normal, "right": f.across, "up": f.up, "size": [2.9 * I, 1.8 * I], "colour": "green", "joint": node}
	p = at(247.5, 0.45, 2.0)
	m.box(node, f"arch.junction.{word}", p * I, np.array([1.5, 0.55, 0.7]) * I, "case", bevel=2)
	m.tube(node, f"arch.junction.plug.{word}", np.array([p + [1.4, 0, -0.1], p + [2.7, 0, 0.0]]) * I, 0.42 * I, "steel_dark", columns=14)
	m.tube(node, f"arch.wire.{word}", smooth(np.array([p + [2.6, -side * 0.1, 0.0], p + [4.4, -side * 0.3, 0.4], p + [6.4, -side * 0.15, 0.7], p + [8.4, -side * 0.1, 0.9]]) * I, 14, closed=False), 0.12 * I, "black", columns=8)
	if side > 0:
		p = at(266.0, 0.45, 2.9)
		m.tube(node, "arch.lamp", np.array([p + [-2.4, 0, -0.25], p + [-2.1, 0, -0.22], p + [1.0, 0, 0.1], p + [1.1, 0, 0.11], p + [2.0, 0, 0.2]]) * I, np.array([0.5, 0.75, 0.75, 0.6, 0.6]) * I, "black", columns=22, smooth=False)
		f = toward((p + [0.2, 0, 0]) * I, (0, 1, 0), (0, 0, 1), (1, 0, 0.1))
		m.loft(node, "arch.lamp.clamp", np.array([f.ring(kit.circle(r * I, 24), o * I) for r, o in ((0.78, -0.25), (0.92, -0.25), (0.92, 0.25), (0.78, 0.25))]), "steel_dark", closed=True, smooth=False)
		m.box(node, "arch.lamp.foot", (p + [0.2, 0.75, -0.2]) * I, np.array([0.4, 0.5, 0.35]) * I, "steel_dark", bevel=2)
		a = np.linspace(0, 2 * np.pi * 9, 150)
		line = np.stack([p[0] + 2.0 + 3.6 * a / a[-1], p[1] - 0.05 + 0.3 * np.cos(a), p[2] + 0.2 + 0.25 * a / a[-1] + 0.3 * np.sin(a)], 1)
		m.tube(node, "arch.lamp.cord", line * I, 0.075 * I, "black", columns=6)


def build(m):
	for side, word in SIDES:
		console(m, side, word)
		quilt(m, side, word)
		rails(m, side, word)
	floor(m)
	footwells(m)
	pedestal(m)
	deck(m)
	aft(m)
	frames(m)
