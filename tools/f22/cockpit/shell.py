# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What closes the cockpit round the pilot: the sills and the latches on them, the side walls, the trays the consoles'
# panels are let into, the footwells, the floor, the bulkhead and what stands on the deck behind the seat (the exterior's,
# ../crew.py). The canopy and its frame are the exterior's own, which the game goes on drawing round this one. The sill's
# inner edge is cast from mit-slides p. 3, its outer is the opening the exterior cuts; the footwells, the floor and all
# behind the seat are guessed. Inches in, millimetres out. numpy only.
import numpy as np

import canopy
import crew
from cockpit import kit
from cockpit import panels
from cockpit import place
from cockpit.forms import SIDES, smooth
from cockpit.front import along, quad, section

I = kit.I
EYE = place.EYE * I
FLOOR, FRONT, BACK, DECK, CONSOLE = place.FLOOR, place.FRONT, place.BACK, place.DECK, place.CONSOLE
ROOF = 26.9      # the footwells', at the main panel's foot
HUNG = [(FRONT, 25.3), (118.0, 26.3), (123.0, ROOF), (138.2, ROOF)]      # it falls ahead with the sill, to lie under it, and ends under the ledge
WALL = 24.1      # the side walls' inner faces, where the skin leaves them the room


def height(s):
	# The sill's inner edge: level beside the panel, rising aft with the opening
	s = np.asarray(s, float)
	return np.interp(s, [104.0, 110.0, 118.0, 128.0, 135.0, 150.0, 160.0, 170.0, 180.0, 190.0, 214.0], [28.6, 26.6, 27.4, 28.4, 29.0, 29.2, 30.9, 33.0, 34.8, 36.1, 37.8])


def inner(s):
	# How far out the sill's inner edge stands: under the shield's foot ahead of its lip
	s = np.asarray(s, float)
	foot = np.array([section(max(v, 107.0))[-1, 0] for v in np.atleast_1d(s)]) - 0.6
	t = np.clip((np.atleast_1d(s) - 131.0) / 5.0, 0, 1)
	return foot + (place.edge(np.atleast_1d(s)) - foot) * t * t * (3 - 2 * t)


def wall(s, w, deep=0.7):
	# How far out the side wall stands: `deep` within the skin where that leans in over it
	return np.minimum(WALL, place.wide(s, w) - deep)


def sill(m, side, word):
	s = np.concatenate([np.arange(107.6, 214.0, 2.2), [214.0]])
	tuck, out, low = place.SKIN.at(s, np.interp(s, *np.transpose(canopy.FRAME)) + 0.25, 0.015), place.opening(s, 0.05), place.opening(s, 0.95)      # from the skin's underside, a little way in from its edge
	y, w = inner(s), np.minimum(height(s), low[:, 2] - 0.2)
	deep = np.interp(s, [147.0, 153.0], [2.9, 2.0])      # its inner face, deep enough ahead to carry the placards
	rows = [tuck, out, low, np.stack([s, low[:, 1] - 1.15, np.maximum(low[:, 2] - 0.25, w + 0.15)], 1), np.stack([s, y + 0.18, w], 1), np.stack([s, y, w - 0.18], 1), np.stack([s, y + 0.08, w - deep], 1), np.stack([s, np.maximum(y + 0.3, wall(s, w - deep - 0.2)), w - deep - 0.2], 1)]
	flip = [1, side, 1]
	inside = np.array([160, side * 21.5, 27]) * I
	m.loft("fixed", f"sill.{word}", np.array(rows[:5]) * flip * I, "sill", facing=(0, 0, 1), smooth=False)
	m.loft("fixed", f"sill.face.{word}", np.array(rows[4:7]) * flip * I, "black", facing=(0, -side, 0), smooth=False)
	m.loft("fixed", f"sill.under.{word}", np.array(rows[6:8]) * flip * I, "black", facing=(0, 0, -1), smooth=False)
	k = s > 131
	m.loft("fixed", f"wall.{word}", np.array([rows[7][k], np.stack([s[k], np.full(k.sum(), WALL), np.full(k.sum(), 17.5)], 1)]) * flip * I, "wall", facing=(0, -side, 0), smooth=False)
	for i, v in enumerate((147.0, 158.0, 169.0, 180.0)):      # the hull's frames standing out of the wall, and a cable's conduit along it
		top = float(np.interp(v, s, rows[7][:, 2]))
		post = np.array([[(v + a, side * (float(wall(v, top)) * t + WALL * (1 - t) + b), 17.6 + (top - 17.6) * t) for a, b in ((-0.45, 0.05), (-0.45, -0.55), (-0.37, -0.65), (0.37, -0.65), (0.45, -0.55), (0.45, 0.05))] for t in (0, 1)])
		m.loft("fixed", f"wall.frame.{word}.{i}", post * I, "wall", facing=(0, -side, 0), smooth=False)
	m.tube("fixed", f"wall.conduit.{word}", np.array([(v, side * (float(wall(v, z)) - 0.75), z) for v in np.linspace(145.0, 189.0, 16) for z in [np.interp(v, s, rows[7][:, 2]) - 1.7]]) * I, 0.32 * I, "black", columns=10)
	for i, v in enumerate(np.arange(118.0, 204.0, 6.2)):      # the latches that hold the canopy shut
		a = float(np.interp(v, *np.array(canopy.FRAME[3:]).T)) - 0.7
		at = place.SKIN.at(v, side * a, 1.35)[0]
		m.box("fixed", f"sill.latch.{word}.{i}", at * I, np.array([0.55, 0.34, 0.42]) * I, "tan" if i % 3 else "steel_dark", bevel=3)
		m.box("fixed", f"sill.latch.pin.{word}.{i}", (at + [0, -side * 0.44, -0.12]) * I, np.array([0.32, 0.16, 0.18]) * I, "steel_dark", bevel=1.5)
	for i, v in enumerate(np.arange(140.0, 188.0, 5.0)):      # and the fasteners along it
		a, b = (np.array([np.interp(v, s, r[:, j]) for j in range(3)]) for r in (rows[3], rows[4]))
		g = kit.Face((a * 0.35 + b * 0.65) * flip * I, (1, 0, 0), (a - b) * flip)
		g = g if g.normal[2] > 0 else kit.Face(g.middle, -g.across, g.up)
		m.screw("fixed", f"sill.screw.{word}.{i}", g, 0, 0, 3.2)


def hose(m):
	# The pilot's air and suit hose, stowed: from its block on the port aft panel over the console to a clip on the seat's side (guessed)
	line = smooth(np.array([(163.0, -20.6, 20.6), (163.2, -20.6, 23.0), (164.6, -19.2, 24.4), (167.4, -16.4, 23.6), (170.6, -13.4, 22.0), (173.6, -11.2, 21.6), (176.4, -9.9, 23.4), (177.6, -9.5, 26.4)]) * I, 90, closed=False)
	m.tube("fixed", "hose", line, np.where(np.arange(90) % 2, 0.50, 0.62) * I, "boot", columns=14)
	m.box("fixed", "hose.clip", np.array([177.4, -9.3, 25.4]) * I, np.array([0.9, 0.5, 0.35]) * I, "steel_dark", bevel=2)


def floor(m):
	# A pressed floor: ribs along it, rows of rivets, and a scuffed plate for each heel
	quad(m, "floor", [(FRONT, -CONSOLE, FLOOR), (FRONT, CONSOLE, FLOOR), (BACK, CONSOLE, FLOOR), (BACK, -CONSOLE, FLOOR)], "floor", (150, 0, 60))
	level = kit.Face(np.array([0, 0, FLOOR]) * I, (0, 1, 0), (-1, 0, 0))
	for side, word in SIDES:
		for k, y in enumerate((5.1, 6.9, 8.7, 10.2)):
			m.solid("fixed", f"floor.rib.{word}.{k}", level.moved(side * y * I, -148.0 * I), kit.rounded(np.array([(0.28, -13.5), (0.28, 11.5), (-0.28, 11.5), (-0.28, -13.5)]) * I, 6), -0.5, 0.22 * I, "floor", 3.0)
		for k, s in enumerate(np.arange(137.0, 161.0, 2.0)):
			for j, y in enumerate((6.0, 7.8, 9.5)):
				m.turned("fixed", f"floor.rivet.{word}.{k}.{j}", level, side * y * I, -s * I, [(3.0, -0.2), (3.0, 0.8), (1.8, 1.4)], "steel", 8)
		m.solid("fixed", f"floor.heel.{word}", level.moved(side * 7.75 * I, -130.0 * I), kit.rounded(np.array([(2.6, -4.2), (2.6, 4.2), (-2.6, 4.2), (-2.6, -4.2)]) * I, 10), -0.5, 0.14 * I, "steel_dark", 1.5)


def nose(m):
	# The deck round the shield's nose, from the opening's front edge in under it
	n = 49
	path = along([p for p in canopy.FRAME if p[0] < 107.6] + [(107.6, 18.5)], n)
	run = np.gradient(path, axis=0)
	aside = np.stack([-run[:, 1], run[:, 0]], 1) / np.linalg.norm(run, axis=1)[:, None]      # out from the opening's edge: ahead at its tip, where a low eye far forward looks along under the skin
	tuck, out, low = (place.SKIN.at(*(path + aside * more).T, d) for more, d in ((0.25, 0.02), (0.0, 0.05), (0.0, 0.95)))
	u = np.linspace(0, 1, n)
	last = float(inner(107.6)[0])
	near = np.stack([106.4 + 1.2 * u, last * u, np.interp(u, [0, 0.5, 1], [27.6, 27.2, min(float(height(107.6)), out[-1, 2] - 1.1)])], 1)
	for side, word in SIDES:
		m.loft("fixed", f"sill.nose.{word}", np.array([tuck, out, low, near]) * [1, side, 1] * I, "sill", facing=(0, 0, 1), smooth=False)
		drop = near.copy()
		drop[:, 2] = 22.0
		m.loft("fixed", f"sill.nose.under.{word}", np.array([near, drop]) * [1, side, 1] * I, "dark", facing=(1, 0, 0), smooth=False)
		m.loft("fixed", f"sill.nose.back.{word}", (np.array([near, drop]) - [0.1, 0, 0.03]) * [1, side, 1] * I, "dark", facing=(-1, 0, 0), smooth=False)      # its other side, seen past the shield with the canopy up


def tray(m, side, word):
	c = panels.face(panels.FACTS[f"console_{word}_front"]).moved(0, 0, -0.42 * I)
	place_ = lambda s, y: np.array([s, y, (c.middle[2] - (s * I - c.middle[0]) * c.normal[0] / c.normal[2]) / I])
	s = np.linspace(142.6, BACK, 16)
	near = np.array([place_(v, side * CONSOLE) for v in s])
	far = np.array([place_(v, side * (WALL + 0.1)) for v in s])
	m.loft("fixed", f"tray.{word}", np.array([near, far]) * I, "tray", facing=(0, 0, 1), smooth=False)
	lip = near + [0, -side * 0.06, -0.12]
	foot = np.stack([s, np.full(len(s), side * (CONSOLE - 0.06)), np.full(len(s), FLOOR)], 1)
	m.loft("fixed", f"tray.side.{word}", np.array([near, lip, foot]) * I, "wall_pale", facing=(0, -side, 0), smooth=False)
	inboard = kit.Face(np.array([0, side * (CONSOLE - 0.06), 0]) * I, (side, 0, 0), (0, 0, 1))
	inboard = inboard if inboard.normal[1] * side < 0 else kit.Face(inboard.middle, -inboard.across, inboard.up)
	sign = np.sign(inboard.across[0])
	for k, v in enumerate(np.arange(144.0, 188.0, 2.4)):      # the row of fasteners under its edge, and its bead lower down
		m.turned("fixed", f"tray.rivet.{word}.{k}", inboard, sign * v * I, (place_(v, 0)[2] - 0.7) * I, [(2.6, -0.2), (2.6, 0.6), (1.6, 1.1)], "steel", 10)
	# ahead of it, the leaning panel's body: its inboard side, and its plate out to the wall
	q = panels.face(panels.FACTS[f"quarter_{word}"]).moved(0, 0, -0.55 * I)
	x = q.of(np.array([0, side * CONSOLE, 0]) * I)[0]
	top, low = q.at(x, 3.5 * I) / I, q.at(x, -3.7 * I) / I
	cheek = side * (CONSOLE + 0.02)      # behind the panel's edge and the footwell's wall, not in their plane; its foot runs down past the floor's edge, which it stands clear of
	quad(m, f"tray.cheek.{word}", [(top[0] - 0.6, cheek, ROOF), top * [1, 0, 1] + [0, cheek, 0], low * [1, 0, 1] + [0, cheek, 0], (low[0], cheek, FLOOR - 0.2), (128.0, cheek, FLOOR - 0.2), (128.0, cheek, ROOF)], "wall_pale", (140, 0, 18))
	# and the box's own black side plate on it, riveted round its edge (the museum's jet; its reach forward by eye)
	flat_ = lambda p: np.array([sign * p[0], p[2]]) * I
	t, l = flat_(top + [-0.05, 0, -0.1]), flat_(low + [-0.05, 0, 0.1])
	fore = np.array([-sign, 0]) * I
	corners = [t, l, l + (t - l) * 0.56 + fore * 4.6, t + fore * 3.1]
	beside = inboard.moved(0, 0, -0.08 * I)
	m.solid("fixed", f"tray.plate.{word}", beside, np.array(corners), -0.3, 0.07 * I, "panel", 0.8)
	centre = np.mean(corners, 0)
	for k in range(4):
		a, b = (c + (centre - c) / np.linalg.norm(centre - c) * 0.42 * I for c in (corners[k], corners[(k + 1) % 4]))
		count = max(1, int(round(np.linalg.norm(b - a) / (1.1 * I))))
		for n in range(count):
			u, v = a + (b - a) * n / count
			m.turned("fixed", f"tray.plate.{word}.rivet.{k}.{n}", beside, u, v, [(2.3, 0.05 * I), (2.3, 0.07 * I + 0.25), (1.5, 0.07 * I + 0.6)], "bronze", 10)
	wide = q.of(np.array([0, side * WALL, 0]) * I)[0]
	high = q.at(wide, 3.5 * I) / I
	high = q.of(np.array([high[0], side * float(wall(high[0], high[2], 0.4)), high[2]]) * I)[0]      # its upper corner cut to the skin
	plate = [q.at(u, v * I) / I for u, v in ((x, 3.5), (high, 3.5), (wide, 0.0), (wide, -3.7), (x, -3.7))]
	quad(m, f"tray.plate.{word}", plate, "tray", (160, side * 14, 45))
	quad(m, f"tray.step.{word}", [plate[4], plate[3], plate[3] - [0, 0, 1.4], plate[4] - [0, 0, 1.4]], "tray", (170, side * 14, 22))


def footwell(m, side, word):
	quad(m, f"footwell.wall.{word}", [(FRONT, side * CONSOLE, FLOOR), *((v, side * CONSOLE, w) for v, w in HUNG[:3]), (128.1, side * CONSOLE, ROOF), (128.1, side * CONSOLE, FLOOR)], "wall_pale", (120, 0, 16))
	for k, w in enumerate((11.5, 14.5, 17.5, 20.5)):      # its pressed beads, a third of a pipe standing out (the museum's jet)
		line = np.array([(114.0, side * (CONSOLE + 0.16), w - 1.2), (120.0, side * (CONSOLE + 0.16), w - 0.4), (127.0, side * (CONSOLE + 0.16), w + 0.6), (134.0, side * (CONSOLE + 0.16), w + 1.6)]) * I
		m.tube("fixed", f"footwell.bead.{word}.{k}", line, 0.32 * I, "wall_pale", columns=12)
	# behind the main panel, from its edge out to the wall: what the gaps beside the displays and under the shield's foot see
	main = panels.face(panels.FACTS["main"]).moved(0, 0, -0.45 * I)
	at = lambda u, v: main.at(side * u * I, v * I) / I
	rim = float(inner(137.4)[0]) + 0.08      # behind the sill's inner face there
	wing = [at(CONSOLE + 0.05, -9.5), at(WALL + 0.2, -9.5), at(WALL + 0.2, -6.6), at(WALL - 0.5, -4.4), at(20.4, -4.4), at(20.4, -1.6), at(rim, -1.6), at(rim, 0.2), at(11.03, 0.2), at(11.03, -2.55), at(CONSOLE + 0.05, -2.55)]
	quad(m, f"footwell.wing.{word}", wing, "dark", (160, side * 14, 40))      # below the footwell's roof its edge lies outboard of the side wall, or it shows there as a black line
	quad(m, f"footwell.wing.back.{word}", [p - [0.15, 0, 0] for p in wing], "dark", (110, side * 14, 10))      # seen from ahead and above with the canopy up
	upper = [p - [0.02, 0, 0] for p in (at(11.03, 0.1), at(16.6, 0.1), at(15.2, 2.6), at(13.0, 4.0), at(11.03, 4.0))]      # just ahead of the one it laps
	quad(m, f"footwell.wing.upper.{word}", upper, "dark", (160, side * 14, 40))
	quad(m, f"footwell.wing.fore.{word}", [p - [0.1, 0, 0] for p in upper], "dark", (110, side * 14, 30))      # and its other side, seen from ahead past the skirt's end


def skirt(m):
	# What closes the shield's foot down to the sill, so that nobody looks in under it from outside: round its nose, then back to the main panel's plane
	s, t = np.linspace(107.0, 135.6, 14), np.linspace(107.6, 136.4, 14)
	foot = np.array([section(v)[-1] for v in s])
	low = np.minimum(height(t), place.opening(t, 0.95)[:, 2] - 0.2) - 0.1
	out = np.maximum(foot[:, 0] - 0.1, inner(t) + 0.3)
	nose = section(107.0)[-1, 0] * 0.9
	for side, word in SIDES:
		rows = np.array([[(105.6, 0, 28.4), (105.6, side * nose, 28.4), *((v, side * y, w) for v, (y, w) in zip(s, foot))], [(106.6, 0, 27.4), (107.5, side * nose, low[0] + 0.2), *zip(t, side * out, low)]])
		m.loft("fixed", f"skirt.{word}", rows * I, "shield", inside=np.array([124.0, 0, 29.0]) * I, smooth=False)


def behind(m):
	q = kit.Inches(m, {"cable": "boot", "gap": "dark"})
	q.solid = lambda node, name, rings, finish, smooth=False, **how: solids(q, node, name, rings, finish, smooth)
	crew.behind(Behind(q), "fixed")


def solids(q, node, name, rings, finish, smooth=False):
	rings = np.asarray(rings, float)
	q.loft(node, name, rings, finish, closed=True, smooth=smooth)
	for k, other, tag in ((0, 1, "a"), (-1, -2, "b")):
		q.cap(node, f"{name}.{tag}", rings[k], finish, rings[other].mean(0) + (rings[other].mean(0) - rings[k].mean(0)))


class Behind:
	# The exterior's deck, without the consoles and the plate this cockpit builds itself
	SKIPPED = ("console.",)

	def __init__(self, q):
		self.q = q

	def __getattr__(self, kind):
		make = getattr(self.q, kind)
		return lambda node, name, *rest, **how: None if name.startswith(self.SKIPPED) else make(node, name, *rest, **how)


def rear(m):
	# The bulkhead the seat's rails stand on, and the deck over the avionics out to the sills
	high = float(wall(BACK, 33.8, 0.4))
	quad(m, "bulkhead", [(BACK, -WALL, FLOOR), (BACK, WALL, FLOOR), (BACK, WALL, 28.5), (BACK, high, 33.8), (BACK, 20.2, 33.8), (BACK, 20.2, DECK), (BACK, -20.2, DECK), (BACK, -20.2, 33.8), (BACK, -high, 33.8), (BACK, -WALL, 28.5)], "wall", (150, 0, 25))
	s = np.linspace(BACK, 226.0, 121)
	line = np.array([place.opening(v, 0.02)[0] for v in s])
	reach = np.maximum(np.minimum(line[:, 1], place.wide(s, DECK) - 0.3), 0.5)
	lip = place.SKIN.at(s, np.maximum(np.interp(s, *np.transpose(canopy.FRAME)) - 1.1, 0.0), 1.3)
	for side, word in SIDES:
		m.loft("fixed", f"deck.{word}", np.array([np.stack([s, s * 0, np.full(len(s), DECK)], 1), np.stack([s, side * reach, np.full(len(s), DECK)], 1), np.stack([s, side * line[:, 1], line[:, 2]], 1)]) * I, "wall", facing=(0, 0, 1), smooth=False)
		m.loft("fixed", f"deck.edge.{word}", np.array([np.stack([s, side * line[:, 1], line[:, 2]], 1), lip * [1, side, 1]]) * I, "wall", facing=(0, 0, 1), smooth=False)      # its edge, rising inboard under the canopy's frame: seen from above
	end = lip[-1]
	quad(m, "deck.end", [(226.0, -line[-1, 1], DECK), (226.0, line[-1, 1], DECK), (226.0, line[-1, 1], line[-1, 2]), (226.0, end[1], end[2]), (226.0, 0, place.under(226.0, 0.0, 1.4)), (226.0, -end[1], end[2]), (226.0, -line[-1, 1], line[-1, 2])], "wall", (180, 0, 45))
	# behind it, under the shut canopy's frame, what closes the opening's point down to that end: seen with the canopy up
	path = along([(226.0, np.interp(226.0, *np.transpose(canopy.FRAME))), *(p for p in canopy.FRAME if p[0] > 226.01)], 21)
	tuck, out, low = (place.SKIN.at(path[:, 0], path[:, 1] + more, d) for more, d in ((0.7, 0.08), (0.0, 0.05), (0.0, 1.5)))      # its floor below the end's top, which hides it from the seat
	u = np.linspace(0, 1, 21)[:, None]
	near = np.array(end)[None] * (1 - u) + np.array([[226.0, 0, place.under(226.0, 0.0, 1.4)]]) * u
	for side, word in SIDES:
		m.loft("fixed", f"deck.point.{word}", np.array([tuck, out, low, near]) * [1, side, 1] * I, "wall", facing=(0, 0, 1), smooth=False)
	behind(m)


def build(m):
	for side, word in SIDES:
		sill(m, side, word)
		tray(m, side, word)
		footwell(m, side, word)
	nose(m)
	skirt(m)
	rear(m)
	floor(m)
	hose(m)
	high = HUNG[0][1]
	quad(m, "front", [(FRONT, -CONSOLE, FLOOR), (FRONT, CONSOLE, FLOOR), (FRONT, CONSOLE, high), (FRONT, -CONSOLE, high)], "dark", (150, 0, 18))
	m.loft("fixed", "footwell.roof", np.array([[(v, y, w) for v, w in HUNG] for y in (-CONSOLE, CONSOLE)]) * I, "dark", facing=(0, 0, -1), smooth=False)
	quad(m, "footwell.ledge", [(v, y, ROOF + 0.06) for v, y in ((130.0, -CONSOLE), (130.0, CONSOLE), (138.4, CONSOLE), (138.4, -CONSOLE))], "dark", (134, 0, 60))      # its top, which shows under the displays
