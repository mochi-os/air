# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ejection seat, a K-36D-5, in a frame of its own: `aft` square to its back, `out` to starboard and `up` along its
# rails, millimetres from where a sitter's back meets the cushion. Forms by eye off inside-cockpit-seat-k36d5-techcult and
# the techinsider photos of the seat with a dummy; its place off the exhibit's cushion and the two photos' red handles.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, across, buckle, cushion, slab, smooth, strap, unit

PLACE, TILT = (4300.0, 0.0, 487.0), 22.0      # the crease of the exhibit's cushion (5 cm), 28 lower: the rest's top as 2026-starboard-takeoff and 02glits-port see it, 1372 and 1378 up. The lean is guessed

RISE = 65.0      # how far it runs either way along its rails: guessed, no lower than clears the floor


def loop(m, node, name, f, line, radius, finish):
	p = f(smooth(np.asarray(line, float), 60, closed=False))
	m.tube(node, name, p, radius, finish, columns=14)
	return p


def build(m, at=PLACE, tilt=TILT, wide=430.0):
	f = Frame(at, tilt)
	half = wide / 2
	node = m.control("seat_bucket", f((0, 0, 0)), "slide", f.up, [[-1, -RISE], [0, 0], [1, RISE]], positions=None, flown=True)
	level = np.radians(tilt)
	fore = unit((-np.cos(level), 0, -np.sin(level) + 0.14))      # the way the thighs lie, 8 degrees up from level
	g = Frame(at, 0.0)
	# --- the pan: its two sides, the black tub under it and the soft guards that hang before the calves
	for side, word in SIDES:
		outline = [(60, -120), (90, 60), (40, 150), (-60, 78), (-200, 64), (-350, 74), (-385, 40), (-372, -150), (-300, -190), (20, -190)]
		slab(m, g, node, f"seat.side.{word}", outline, side * half, side * (half - 9), "pan", 1.6)
		for k, (a, u) in enumerate(((-340, 20), (-340, -110), (-180, -150), (-60, 20), (10, -140), (-250, 36))):
			face = g.face((a, side * half, u), (-side, 0, 0), (0, 0, 1))
			m.turned(node, f"seat.rivet.{word}.{k}", face, 0, 0, [(4.4, -0.2), (4.4, 1.2), (3, 2.2)], "steel", 10)
		roll = [(-376, 30), (-404, 10), (-418, -60), (-410, -150), (-380, -176), (-352, -150), (-346, 0)]
		across(m, g, node, f"seat.guard.{word}", [(side * y, [(a + d, u) for a, u in roll]) for y, d in ((62, 14), (78, 3), (130, 0), (184, 3), (204, 16))], "pan")
		strap(m, g, node, f"seat.legstrap.{word}", [(-300, side * 120, 66), (-370, side * 132, 62), (-416, side * 140, 20), (-424, side * 146, -60), (-420, side * 150, -130)], 26, "webbing", over=(-1, 0, 0.3))
		strap(m, g, node, f"seat.tag.{word}", [(-412, side * 96, -140), (-420, side * 97, -190), (-416, side * 99, -232)], 14, "orange", over=(-1, 0, 0))
	tub = [(-352, 30), (-352, -150), (-300, -186), (10, -186), (50, -120), (60, 30)]
	across(m, g, node, "seat.tub", [(-half + 9, tub), (half - 9, tub)], "dark", smooth=False)
	on = cushion(m, g, node, "seat.cushion", (-182, 0, 34), (-1, 0, 0.14), (0.14, 0, 1), wide - 40, 392, 52, "cushion", 58, 0.42, taper=(0.94, 1.0))
	seams = [(lean, 107 * (k - 1.5) + shift) for lean, shift in ((0.45, 12), (-0.45, -12)) for k in range(4)]      # its quilting, read off the exhibit's: two sets of four, 24 degrees either way of fore and aft
	for k, (lean, out) in enumerate(seams):
		ahead = np.linspace(-1, 1, 81) * 0.985
		half_ = (wide - 40) / 2 * (0.94 + 0.03 * (ahead + 1))
		across_ = (out + lean * ahead * 196) / half_
		keep = np.abs(across_) < 0.975
		m.tube(node, f"seat.cushion.seam.{k}", g(on(ahead[keep], across_[keep])), 0.8, "pad", columns=6)
	# --- the twin red handles in their holster
	holster = [(-352, 66), (-400, 74), (-412, 10), (-396, -60), (-352, -60)]
	across(m, g, node, "seat.holster", [(y, [(a + d, u) for a, u in holster]) for y, d in ((-54, 10), (-44, 0), (44, 0), (54, 10))], "pan", smooth=False)
	pull = m.control("eject", g((-378, 0, 60)), "slide", unit((-0.35, 0, 0.94)), [[0, 0], [1, 60]], parent=node, positions=2, rest=0, grip=(g((-392, 0, 140)), 46))
	for side, word in SIDES:
		line = [(-380, side * 10, 56), (-384, side * 7, 100), (-398, side * 10, 152), (-404, side * 30, 180), (-402, side * 66, 178), (-396, side * 88, 152), (-386, side * 74, 104), (-378, side * 48, 58)]
		loop(m, pull, f"seat.handle.{word}", g, line, 8.6, "red")
		face = g.face((-402 + 9.0, side * 48, 183), (0, 1, 0), (-0.35, 0, 0.94))
		face = face if face.normal[0] > 0 else kit.Face(face.middle, -face.across, face.up)
		panels.rows(m, face, pull, 0, 0, "ТЯНУТЬ ТОЛЬКО ПРИ\nКАТАПУЛЬТИРОВАНИИ", 3.6, out=0.4)
	m.box(pull, "seat.handle.clip", g((-404, 0, 176)), (11, 17, 13), "orange", np.array([g.aft, g.out, g.up]), bevel=3)
	# --- the back: its shell, the pad and the harness on it
	slab(m, f, node, "seat.shell", [(92, -60), (92, 640), (46, 640), (46, -20)], -half + 6, half - 6, "pan", 3.0)
	cushion(m, f, node, "seat.back", (40, 0, 300), (0, 0, 1), (-1, 0, 0), wide - 60, 560, 52, "cloth", 40, 0.22, taper=(1.0, 0.82))
	for side, word in SIDES:
		cushion(m, f, node, f"seat.lumbar.{word}", (6, side * 78, 170), (0, 0, 1), (-1, 0, 0), 124, 210, 26, "cloth", 24, 0.3)
		x = side
		strap(m, f, node, f"seat.shoulder.{word}", [(30, x * 46, 640), (-10, x * 52, 585), (-26, x * 66, 480), (-34, x * 82, 360), (-40, x * 74, 250), (-52, x * 40, 170), (-60, x * 14, 130)], 40, "webbing")
		buckle(m, f, node, f"seat.buckle.{word}", (-40, x * 84, 392), (0, -x * 0.12, -1), (-1, 0, 0), 56, 40)
		m.solid(node, f"seat.release.{word}", f.face((-46, x * 85, 392), (0, 1, 0), (0, 0, 1)) if f.face((0, 0, 0), (0, 1, 0), (0, 0, 1)).normal[0] < 0 else f.face((-46, x * 85, 392), (0, -1, 0), (0, 0, 1)), kit.rectangle(30, 16, 3), -2, 5, "red", 1.0)
		strap(m, f, node, f"seat.lap.{word}", [(20, x * 196, 40), (-70, x * 176, 72), (-140, x * 110, 74), (-172, x * 40, 78)], 44, "webbing", over=(-0.4, 0, 1))
		buckle(m, f, node, f"seat.lap.buckle.{word}", (-112, x * 140, 82), (-0.55, -x * 0.83, 0.02), (-0.35, 0, 1), 58, 38)
		# its end folded round the lug that plugs into the clasp, guessed
		way, over = unit((-32, -x * 70, 4)), np.array([-0.06, 0, 1.0])
		end = f.face(np.array([-172, x * 40, 79.5]), np.cross(way, over) * -1, way)
		end = end if end.normal @ f.up > 0 else kit.Face(end.middle, -end.across, end.up)
		m.solid(node, f"seat.lap.fold.{word}", end, kit.rectangle(45, 34, 2) + [0, -17], -2.5, 3.0, "webbing", 1.0)
		m.solid(node, f"seat.lap.lug.{word}", end, kit.rounded([(23, -3), (23, 9), (10, 17), (9, 44), (-9, 44), (-10, 17), (-23, 9), (-23, -3)], 2.5), -1.2, 1.4, "tin", 0.6)
		m.flat(node, f"seat.lap.lug.eye.{word}", end, kit.rounded([(5, 28), (5, 38), (-5, 38), (-5, 28)], 2), 1.55, "dark")
		# the long black paddles that hold the arms in, folded against its sides
		slab(m, f, node, f"seat.paddle.{word}", [(64, 150), (80, 210), (70, 520), (44, 560), (24, 520), (8, 200), (26, 140)], x * (half + 5), x * (half + 17), "black", 3.0)
		pivot = f.face((46, x * (half + 17), 190), (-x, 0, 0), (0, 0, 1))
		m.turned(node, f"seat.paddle.pin.{word}", pivot, 0, 0, [(17, -1), (17, 7), (13, 10)], "steel_dark", 22, smooth=False)
	m.solid(node, "seat.clasp", f.face((-62, 0, 128), (0, -1, 0), (0, 0, 1)), kit.rounded([(26, -14), (18, 22), (-18, 22), (-26, -14)], 5), -4, 7, "tin", 1.5)
	# --- the head box: the rest's pad, the box behind it, the two stabilising booms' tubes and their bright ends
	box = [(196, 640), (208, 930), (170, 985), (92, 985), (60, 940), (52, 700), (70, 640)]
	across(m, f, node, "seat.headbox", [(y, [(a + (d if a < 100 else -d), u) for a, u in box]) for y, d in ((-150, 22), (-136, 0), (136, 0), (150, 22))], "pan", smooth=False)
	outline = smooth(np.array([(108, -112), (134, -40), (126, 70), (84, 128), (0, 138), (-84, 128), (-126, 70), (-134, -40), (-108, -112), (0, -122)], float), 48, closed=True)
	rest = f.face((52, 0, 838), (0, -1, 0), (0, 0, 1))
	rest = rest if rest.normal @ f.aft < 0 else kit.Face(rest.middle, -rest.across, rest.up)
	rows = [rest.ring(outline * k, o) for k, o in ((0.97, -14), (1.0, 6), (0.985, 20), (0.92, 31), (0.78, 38), (0.5, 41), (0.2, 42))]
	m.loft(node, "seat.rest", np.array(rows), "cloth", closed=True, inside=rest.at(0, 0, -200))
	m.cap(node, "seat.rest.middle", rows[-1], "cloth", rest.at(0, 0, -200), smooth=True)
	for side, word in SIDES:
		tube = kit.Face(f((30, side * 176, 700)), f.way((0, 1, 0)), f.way((0, 0, 1)))
		tube = tube if tube.normal @ f.aft < 0 else kit.Face(tube.middle, -tube.across, tube.up)
		m.turned(node, f"seat.boom.{word}", tube, 0, 0, [(31, -230), (33, -226), (33, -8)], "black", 28, smooth=False)
		m.turned(node, f"seat.boom.end.{word}", tube, 0, 0, [(34.5, -40), (34.5, 0), (31, 5), (24, 5), (23, 1)], "tin", 28, top="dark", smooth=False)
		m.box(node, f"seat.boom.clamp.{word}", f((130, side * 158, 700)), (26, 20, 40), "pan", np.array([f.aft, f.out, f.up]), bevel=4)
	# --- its rails up the bulkhead, and what is worked at its sides
	for side, word in SIDES:
		m.box("fixed", f"seat.rail.{word}", f((130, side * 120, 468)), (16, 18, 422), "steel_dark", np.array([f.aft, f.out, f.up]), bevel=3)
	lock = g((-300, -(half + 8), 70))      # the grey lever on its port side: the harness's lock
	pull = m.control("harness_lock", lock, "rotate", (0, 1, 0), [[0, 0], [1, 0.5]], parent=node, positions=2, grip=(lock + [-22, 0, 62], 16))
	m.tube(pull, "seat.lock", [lock, lock + [-12, -2, 34], lock + [-26, -4, 72]], [7, 7.5, 8.5], "tin", columns=12)
	m.box(pull, "seat.lock.head", lock + [-27, -4, 78], (17, 8, 8), "tin", bevel=3)
	# The switch that runs it up and down, sprung to its middle, on a box behind the lock: guessed, after the F/A-18C's
	m.box(node, "seat.height.box", g((-206, -(half + 8), 58)), (22, 8, 11), "pan", bevel=2)
	ahead = g.face((-228, -(half + 8), 58), (0, -1, 0), (0, 0, 1))
	m.turned(node, "seat.height.nut", ahead, 0, 0, [(5.5, -0.5), (5.5, 2.0), (3.6, 2.6), (3.2, 5.0)], "steel", 14, smooth=False)
	pull = m.control("seat_height", ahead.at(0, 0, 2), "rotate", -ahead.across, [[0, -0.35], [1, 0], [2, 0.35]], parent=node, positions=3, rest=1, springs=[0, 2], grip=(ahead.at(0, 0, 19), 6))
	m.turned(pull, "seat.height.lever", ahead, 0, 0, [(1.8, 2), (1.8, 11), (3.0, 19), (2.7, 23), (1.6, 25)], "tin", 14)
	raised = g((-150, half + 6, 62))
	switch = kit.Face(raised, (0, 1, 0), (-1, 0, 0))
	m.solid(node, "seat.connector", switch if switch.normal[2] > 0 else kit.Face(raised, (0, -1, 0), (-1, 0, 0)), kit.rounded([(26, -80), (26, 80), (-14, 80), (-14, -80)], 5), -60, 6, "tin", 2.0)
	m.knob("oxygen_emergency", kit.Face(raised + [0, 6, 6], (0, 1, 0), (-1, 0, 0)) if kit.Face(raised, (0, 1, 0), (-1, 0, 0)).normal[2] > 0 else kit.Face(raised + [0, 6, 6], (0, -1, 0), (-1, 0, 0)), 0, 40, radius=14, tall=20, finish="red", points=[0, 90], pointer=False)
	line = smooth(np.array([raised + [40, 6, 0], raised + [60, 20, 60], raised + [150, 26, 130], raised + [230, -10, 160]]), 30, closed=False)
	m.tube(node, "seat.hose", line, 15, "hose", columns=16)
	way = unit(line[-1] - line[-2])      # the coupling the mask's hose plugs into, guessed
	side = unit(np.cross((0, 0, 1), way))
	m.turned(node, "seat.hose.end", kit.Face(line[-1], side, np.cross(way, side)), 0, 0, [(15.5, -20), (18.5, -18), (18.5, 2), (21, 4), (21, 17), (18, 19), (13.5, 19), (13, 6)], "tin", 24, top="dark", smooth=False)
