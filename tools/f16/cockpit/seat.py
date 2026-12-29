# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ACES II seat from the pilot's own place. Its frame, headbox and rails are the exterior's (../pit.py); the cushion,
# the harness lying open on it, the handle and the arming lever are read off flickr4542377490 and flickr4133245772, their
# depths guessed. FS, BL, WL, inches. numpy only.
import numpy as np

import pit
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, buckle, cushion, smooth, strap, unit
from cockpit.front import Shared
from cockpit.hands import toward

I = kit.I
LIFT = 24.0      # the pan rises this much toward the knees, degrees: its front at FS 122, WL 110 in both photos
TRAVEL = 2.5      # the seat's motor, inches up and down its rails; the switch that runs it is the console's (panels.json seat_adjust)


def build(m):
	node = m.control("seat_bucket", pit.SEAT * I, "slide", (np.sin(pit.LEAN), 0, np.cos(pit.LEAN)), [[-1, -TRAVEL * I], [0, 0], [1, TRAVEL * I]], positions=None, flown=True)
	pit.seat(Shared(m, ("seat.cushion", "seat.handle", "seat.back"), node))
	seated = lambda a, y, u: pit.seated(a, y, u) * I
	g = Frame((pit.SEAT + [0, 0, 0.9]) * I, 0.0)      # level: aft, out, up, millimetres; the seat's motor at its middle
	a = np.radians(LIFT)
	fore, over = np.array([-np.cos(a), 0, np.sin(a)]), np.array([np.sin(a), 0, np.cos(a)])
	at = lambda ahead, y, height: fore * ahead * I + np.array([0, y * I, 0]) + over * height * I
	# --- the cushion: one pad, and a lobe under each thigh either side of the handle
	cushion(m, g, node, "seat.cushion", at(3.9, 0, -0.1), fore, over, 17.6 * I, 11.0 * I, 1.7 * I, "cushion", 34, 0.24, rows=16, columns=24)
	for side, word in SIDES:
		cushion(m, g, node, f"seat.cushion.{word}", at(11.1, side * 6.0, 0.0), fore, over, 5.6 * I, 4.6 * I, 1.7 * I, "cushion", 30, 0.26, rows=12, columns=14)
		# a fold where the two meet, and the piping round the edge
		m.tube(node, f"seat.cushion.fold.{word}", g(np.array([at(9.1, side * y, 0.95 + 0.1 * np.sin(y * 2)) for y in np.linspace(3.4, 8.0, 14)])), 2.2, "cushion_dark", columns=8)
	# --- the pan under it: a tub with its front lip, and the plate the handle comes out of
	for side, word in SIDES:
		outline = [(4.5, -7.5), (4.5, 1.2), (-1.0, 1.0), (-12.0, 5.7), (-12.7, 5.0), (-12.0, -7.5)]
		face = g.face((0, min(side * 8.65, side * 9.1) * I, 0), (-1, 0, 0), (0, 0, 1))
		m.solid(node, f"seat.tub.{word}", face, np.array([(-x * I, z * I) for x, z in outline])[::-1], 0, 0.45 * I, "frame", 1.6, foot=True)
		for k, (x, z) in enumerate(((-11.4, 4.4), (-7.6, 2.2), (-3.0, 0.2), (2.4, -0.6))):
			inner = toward(g((x * I, side * 8.65 * I, z * I)), (1, 0, 0), (0, 0, 1), (0, -side, 0))
			m.turned(node, f"seat.tub.rivet.{word}.{k}", inner, 0, 0, [(3.4, -0.2), (3.4, 0.9), (2.2, 1.7)], "steel", 10)
	front = toward(g(at(13.3, 0, -2.6)), (0, 1, 0), over, (-1, 0, 0.1))
	m.solid(node, "seat.lip", front, kit.rectangle(17.0 * I, 5.0 * I, 8), -10, 4, "frame", 2.0, foot=True)
	well = toward(g(at(11.0, 0, 0.1)), (0, 1, 0), fore, over)
	m.solid(node, "seat.well", well, kit.rectangle(6.3 * I, 4.8 * I, 5), -8, 0, "frame", 1.5, foot=True)
	for u, v in ((-1.6, -1.8), (1.6, -1.8), (-1.6, 1.8), (1.6, 1.8)):
		m.screw(node, f"seat.well.screw.{u}.{v}", well, u * I, v * I, 3.4)
	# --- the ejection handle: a yellow loop standing between the thighs, its label across the top
	foot = g(at(12.4, 0, 0.1))
	rise = unit(np.array([-0.10, 0, 0.99]))
	pull = m.control("eject", foot, "slide", rise, [[0, 0], [1, 2.2 * I]], parent=node, positions=2, rest=0, grip=(foot + rise * 2.6 * I, 1.5 * I))
	loop = toward(foot, (0, 1, 0), rise, (1, 0, 0))
	line = smooth(np.array([(0.55, 0.0), (0.75, 0.5), (1.35, 1.0), (1.9, 1.8), (2.15, 2.9), (1.85, 3.65), (1.0, 3.86), (0, 3.9), (-1.0, 3.86), (-1.85, 3.65), (-2.15, 2.9), (-1.9, 1.8), (-1.35, 1.0), (-0.75, 0.5), (-0.55, 0.0)]) * I, 60, closed=False)
	m.tube(pull, "seat.handle", loop.at(line[:, 0], line[:, 1]), 0.29 * I, "yellow", columns=16)
	m.box(pull, "seat.handle.neck", loop.at(0, 0.0, 0), np.array([0.42, 0.75, 0.55]) * I, "metal", bevel=4)
	label = toward(loop.at(0, 3.92 * I, 0.31 * I), (0, 1, 0), rise, (1, 0, 0.3))
	m.solid(pull, "seat.handle.label", label, kit.rectangle(4.1 * I, 0.62 * I, 3), -3, 1.4, "yellow", 0.6, foot=True)
	for side, word in SIDES:
		m.hazard(pull, f"seat.handle.stripe.{word}", label, kit.rectangle(0.62 * I, 0.56 * I) + [side * 1.72 * I, 0], 1.5, pitch=8.0)
	m.painted("PULL TO EJECT", label, 0, 0, 0.27 * I, pull, out=1.55)
	# --- the ejection lever beside the pan's port edge, its label toward the pilot: on flickr4542377490's lines of sight, 2.8 in over the
	# panel beside it, which it clears with the seat at the bottom of its rails. flickr4133245772 has another seat's, at another angle. The
	# photo's leans 14 degrees outboard: 5 leaves room for the gear handle's wheel as the seat rides up past it
	# Up and forward it locks the seat, as both photos have it; armed it lies back and down along the bucket's side, its words underneath
	# (ejectionsite.com/acesiitech.htm): how far down is a guess
	flag = panels.face(panels.FACTS["gear"]).moved(4.33 * I, -2.89 * I, 2.8 * I, -5.0)
	lever = m.control("ejection_arm", flag.at(0, -1.5 * I, -2), "rotate", flag.across, [[0, 0], [1, 2.53]], parent=node, positions=2, rest=0, grip=(flag.at(0, 0, 5), 20))
	body = flag.moved(0, 0.3 * I)
	m.solid(lever, "seat.arm", body, kit.rectangle(1.02 * I, 3.5 * I, 7), -5, 3, "metal", 1.2, foot=True)
	m.solid(lever, "seat.arm.flag", flag, kit.rectangle(0.83 * I, 2.14 * I, 3), 2.5, 4.4, "yellow", 0.4)
	m.flat(lever, "seat.arm.strip", flag, kit.rectangle(0.25 * I, 2.1 * I), 4.5, "black")
	for side, word in SIDES:
		for k in range(8):      # a row of black diamonds either side of the words
			m.flat(lever, f"seat.arm.diamond.{word}.{k}", flag, np.array([(0, -1.0), (1.0, 0), (0, 1.0), (-1.0, 0)]) * 1.6 + [side * 0.27 * I, (k - 3.5) * 0.26 * I], 4.5, "black")
	m.painted("EJECTION CONTROLS LOCKED", flag.moved(0, 0, 0, -90), 0, 0, 0.108 * I, lever, finish="white", out=4.6)
	foot = flag.at(0, -1.5 * I, -2)
	m.tube(node, "seat.arm.lug", [foot, [foot[0], -8.9 * I, foot[2]]], 5.5, "metal", columns=14)
	# --- the harness: lap belts lying open over the thighs, the shoulder straps down the back
	for side, word in SIDES:
		line = [at(-0.6, side * 7.9, 0.4), at(1.0, side * 7.3, 1.75), at(4.0, side * 6.3, 2.02), at(7.5, side * 5.7, 2.0), at(9.4, side * 5.5, 1.75), at(11.5, side * 5.5, 2.12), at(13.2, side * 5.6, 1.5), at(13.9, side * 5.7, 0.2)]
		strap(m, g, node, f"seat.lap.{word}", line, 1.75 * I, "webbing", over=over, thick=2.6)
		buckle(m, g, node, f"seat.lap.buckle.{word}", at(6.4, side * 5.95, 2.16), fore, over, 62, 40)
		straps = [pit.seated(x, side * y, u) * I for x, y, u in ((1.4, 2.6, 27.4), (-0.3, 2.9, 25.6), (-0.75, 3.6, 21.0), (-0.8, 4.3, 14.0), (-0.75, 4.6, 8.0), (-0.9, 4.2, 4.5))]
		back = Frame((0, 0, 0), 0.0)
		strap(m, back, node, f"seat.shoulder.{word}", straps, 1.75 * I, "webbing", over=(-np.cos(pit.LEAN), 0, np.sin(pit.LEAN)), thick=2.6)
		buckle(m, back, node, f"seat.shoulder.buckle.{word}", straps[4] + np.array([-4, 0, 2]), unit(straps[3] - straps[4]), (-np.cos(pit.LEAN), 0, np.sin(pit.LEAN)), 58, 38)
	f = Frame(pit.SEAT * I, np.degrees(pit.LEAN))
	cushion(m, f, node, "seat.back", (0.9 * I, 0, 13.0 * I), (0, 0, 1), (-1, 0, 0), 13.4 * I, 24.0 * I, 1.5 * I, "cushion", 34, 0.24, rows=18, columns=16)
	for k, u in enumerate((6.0, 11.5, 17.0)):
		m.tube(node, f"seat.back.fold.{k}", f(np.array([(-0.42 * I - 6 * (1 - (y / 6.2) ** 2), y * I, u * I) for y in np.linspace(-5.9, 5.9, 15)])), 2.0, "cushion_dark", columns=8)
