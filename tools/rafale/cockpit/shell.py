# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What closes the cockpit round the pilot: the sheets and rails of its walls, the sills the canopy shuts on, the consoles'
# trays, the block the stick stands on, the footwells, the windscreen's arch, the canopy's frame from inside with its
# mirrors, and the bulkhead and cover behind the seat. The skin and the canopy's edges are the exterior's own
# (../exterior.py); the opening's edge at the sill, the wall's rail and the sill's fittings are solved from the photos of
# a Rafale B's front seat (panels.json's note); the floor and what no photo looks into are guessed. Nothing reaches the
# skin. Millimetres. numpy only.
import numpy as np

import airframe as A
import crew
import exterior as X
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, eased, smooth, unit
from cockpit.front import ceiling, quad
from cockpit.hands import facing, toward
from cockpit.seat import Shared

EYE = crew.EYE + [68, 0, 0]      # 68 aft of where the helmets in four photos put the pilot's: each of a pilot's two eyes sees past the head-level display to the side display on its own side, and the game's one eye sees about as much from here
FLOOR = 150.0
EDGE = A.curved([[3700, 489, 735], [3738, 491, 737], [5000, 522, 754], [5950, 512, 748]])      # the opening's edge: how far out, how high
LIP = A.curved([[3700, 385, 742], [3780, 386, 743], [3900, 392, 748], [4080, 402, 758], [5000, 405, 764], [5950, 400, 760]])      # the sill's inner edge
ROUND = 114.0      # from the skin's crease, where ../exterior.py's canopy section ends, down to that edge
ARCH = A.curved([[0, 3515], [100, 3525], [200, 3545], [300, 3565], [400, 3590], [500, 3615], [600, 3645], [700, 3672], [790, 3700], [906, 3740]])
FRONT = A.curved([[0, 3555], [100, 3558], [200, 3570], [300, 3590], [400, 3612], [500, 3640], [600, 3670], [700, 3715], [750, 3755], [906, 3800]])


def skin(s, round_, deep=0.0):
	# A place on the canopy's or the sill's skin, `round_` from the middle line along its section, `deep` under it
	s, v = np.broadcast_arrays(np.asarray(s, float), np.asarray(round_, float))
	foot = X.foot(s)
	p = X.on_spine(s, np.minimum(v, foot))
	e = EDGE(s)
	t = np.clip((v - foot) / ROUND, 0, 1.1)[..., None]
	p = p + (np.stack([s, e[..., 0], e[..., 1]], -1) - p) * t
	way = np.stack([0 * s, -p[..., 1], 640 - p[..., 2]], -1)
	return p + way / np.linalg.norm(way, axis=-1, keepdims=True) * np.asarray(deep, float)[..., None]


# --- the walls ---------------------------------------------------------------------------
SHEET = 6.0      # the side sheet's thickness; the arch goes down behind it, CLEAR of the middle line where the two pass
CLEAR = 398.0
TOPS = A.curved([[3400, 930], [3480, 893], [3530, 884], [3620, 876], [3690, 866]])


def top(s):
	# The wall's upper edge: the sheet beside the windscreen, then the sill's
	sill = LIP(s)[1]
	if s < 3500:      # under the coaming's edge
		return min(float(TOPS(s)), ceiling(s, 386) - 2)
	line, slant = float(TOPS(min(s, 3690))), 866 - 127 * (s - 3690) / 89
	return max(sill, line - 7 * float(np.logaddexp(0, (line - slant) / 7)))      # its corner rounded (front-01, front-04)


def walls(m):
	s = np.unique(np.concatenate([X.steps(3396, 3480, 60), X.steps(3480, 3556, 9), X.steps(3556, 3666, 40), X.steps(3666, 3779, 8), X.steps(3779, 4460, 70)]))
	for side, word in SIDES:
		rows, over = [], []
		for v in s:
			y, z = LIP(v)
			out = 386.0 if v < 3779 else y
			low = 708.0 if v < 3779 else z - 24
			rows.append([(v, side * out, top(v)), (v, side * out, low), (v, side * (out + 5), low - 14), (v, side * 446, 600), (v, side * 530, 510), (v, side * 530, 330)])
		m.loft("fixed", f"wall.{word}", np.array(rows), lambda i, j: "frame" if j == 0 and s[i] < 3779 else "black", inside=(3800, side * 900, 640), smooth=False)
		# the ledge from the sheet's top out to the windscreen's foot, as far as the arch; from there the sheet stands clear inboard of it (front-01, -04, -05), and shows its own thickness
		out = lambda v: X.foot(v) + min(float(X.LOW_SCREEN(min(v, 3570))), -13) - 1      # as high as the glass comes down
		ledge = np.array([[(v, side * 386, top(v)), (v, side * (float(skin(v, out(v))[1]) - 3), float(skin(v, out(v))[2]) - 2), (v, side * (float(skin(v, X.foot(v) + 30)[1]) - 2), float(skin(v, X.foot(v) + 30)[2]))] for v in s[s <= 3556]])
		m.loft("fixed", f"ledge.{word}", ledge, "frame", facing=(0, -side * 0.3, 1), smooth=False)
		quad(m, f"ledge.end.{word}", [*ledge[-1], (3556, side * (float(EDGE(3556.0)[0]) - 4), 730), (3556, side * 386, 730)], "frame", (3900, side * 400, 1100))      # shut under its end, seen past the arch's foot
		lip = np.array([[(v, side * 386, top(v)), (v, side * (386 + SHEET), top(v)), (v, side * (386 + SHEET), max(top(v) - 40, 700))] for v in s[(s >= 3556) & (s <= 3779)]])
		m.loft("fixed", f"wall.edge.{word}", lip, "frame", inside=(3700, side * 390, 600), smooth=False)
		quad(m, f"wall.behind.{word}", [(3705, side * y, z) for y, z in ((386, 690), (386, 846), (428, 832), (488, 736), (492, 690))], "dark", (3900, side * 440, 780))      # the pocket between the sheet and the skin, shut behind its slanting edge
		# the rail along the wall under it, a channel with its screws, as far as the pad's tab
		rail = np.array([[(v, side * 383, z + 11), (v, side * 379, z + 9), (v, side * 379, z - 9), (v, side * 383, z - 11)] for v, z in ((3425, 716), (3560, 706), (3700, 694), (3829, 682))], float)
		m.loft("fixed", f"wall.rail.{word}", rail, "black", inside=(3600, side * 900, 700), smooth=False)
		m.cap("fixed", f"wall.rail.end.{word}", rail[-1], "black", (3600, side * 380, 700))
		for i, v in enumerate((3440, 3500, 3580, 3660, 3730, 3815)):
			z = float(np.interp(v, [3425, 3829], [716, 682]))
			m.screw("fixed", f"wall.screw.{word}.{i}", toward((v, side * 378.8, z), (1, 0, 0), (0, 0, 1), (0, -side, 0)), 0, 0, 3.8, "steel")
		for i, (v, z) in enumerate(((3470, 860), (3470, 740), (3560, 740), (3690, 740), (3690, 840))):
			m.screw("fixed", f"wall.sheet.screw.{word}.{i}", toward((v, side * 385.7, z), (1, 0, 0), (0, 0, 1), (0, -side, 0)), 0, 0, 3.0)
		for i, v in enumerate(np.arange(3820, 4400, 74)):      # the channels pressed in the wall below the lip
			f = toward((v, side * 424, 648), (1, 0, 0), (0, 0.35 * -side, 0.94), (0, -side, -0.35))
			m.solid("fixed", f"wall.rib.{word}.{i}", f, kit.rectangle(26, 150, 9), -3, 3.5, "black", 2.0)
	# the placard of frequencies on its black patch, to starboard
	f = toward((3622, 385.4, 842), (-1, 0, 0), (0, 0, 1), (0, -1, 0)).moved(0, 0, 0, -4)
	m.solid("fixed", "wall.patch", f, kit.rounded([(68, -34), (66, 24), (-62, 30), (-76, -30)], 3), -0.5, 1.0, "black", 0.3)
	card = f.moved(-3, -2, 1.0)
	m.solid("fixed", "wall.placard", card, kit.rectangle(95, 47, 1.5), -0.3, 0.8, "card", 0.3)
	names = (("GARDE", "243.000"), ("DETRESSE", "121.500"), ("NATO TWR", "257.800"), ("COM GND", "118.300"), ("NATO APP", "362.300"), ("COM CCT", "122.100"))
	for i, (a, b) in enumerate(names):
		v = 17 - i * 6.8
		m.painted(a, card, -24, v, 4.0, out=0.95)
		m.painted(b, card, 22, v, 4.0, out=0.95)
		m.flat("fixed", f"wall.placard.line.{i}", card, kit.rectangle(90, 0.35) + [0, v - 3.5], 0.9, "black")
	bolt = toward((3707, 385.4, 719), (-1, 0, 0), (0, 0, 1), (0, -1, 0))
	m.solid("fixed", "wall.brittle", bolt, kit.rectangle(52, 12, 1.5) + [30, 0], -0.5, 0.8, "white", 0.2)
	m.painted("BRITTLE", bolt.moved(30, 0), 0, 0, 7, out=0.95)


# --- the sills ------------------------------------------------------------------------------
def sills(m):
	s = X.steps(3712, 5900, 60)
	for side, word in SIDES:
		a, b = LIP(s), EDGE(s)
		row = lambda y, z: np.stack([s, side * y, z], 1)
		m.loft("fixed", f"sill.{word}", np.array([row(a[:, 0] + 3, a[:, 1]), row(a[:, 0] + 26, a[:, 1] + 1), row(436 + 0 * s, a[:, 1] + 1), row(b[:, 0] - 14, b[:, 1] + 6), row(b[:, 0] - 5, b[:, 1] - 3)]), "black", facing=(0, 0, 1), smooth=False)
		m.loft("fixed", f"sill.lip.{word}", np.array([row(a[:, 0], a[:, 1] - 3), row(a[:, 0] + 3, a[:, 1])]), "worn", facing=(0, -side, 1), smooth=False)
		m.loft("fixed", f"sill.lip.face.{word}", np.array([row(a[:, 0], a[:, 1] - 3), row(a[:, 0], a[:, 1] - 26)]), "black", facing=(0, -side, 0), smooth=False)
		m.loft("fixed", f"sill.seal.{word}", np.array([row(b[:, 0] - 30, b[:, 1] + 4), row(b[:, 0] - 26, b[:, 1] + 11), row(b[:, 0] - 18, b[:, 1] + 11), row(b[:, 0] - 14, b[:, 1] + 4)]), "seal", facing=(0, 0, 1), smooth=True)
		at = lambda v, y, up=1.0: np.array([v, side * y, float(LIP(v)[1]) + up])
		# the pale strip aft of the arch's foot, and bolts down the sill
		g = facing(at(3764, 442, 2), (0, 0, 1))
		m.solid("fixed", f"sill.plate.{word}", g, kit.rounded([(22, -26), (22, 26), (-22, 26), (-22, -26)], 5), -2, 3, "worn", 1.0)
		for i, (v, y) in enumerate([(3752, 428), (3776, 456), (3816, 443), (3837, 441), (4010, 452), (4010, 414), (4210, 420), (4300, 420), (4390, 420), (4480, 420)]):
			m.turned("fixed", f"sill.bolt.{word}.{i}", facing(at(v, y), (0, 0, 1)), 0, 0, [(6, -1), (6, 3.5), (4.6, 4.6)], "steel", 6 if i > 3 else 14, smooth=False)
		# the bright latch that takes the canopy's hook: a lever on its pivot
		pivot = facing(at(3872, 422, 1), (0, 0, 1))
		m.solid("fixed", f"sill.latch.seat.{word}", pivot, kit.rounded([(17, -34), (17, 24), (-17, 24), (-17, -34)], 8), -1, 3, "steel_dark", 1.0)
		m.turned("fixed", f"sill.latch.boss.{word}", pivot, 0, 0, [(13, 2), (13, 13), (9, 17)], "metal", 24)
		line = smooth(np.array([at(3860, 420, 14), at(3888, 422, 21), at(3920, 425, 17), at(3950, 428, 11), at(3974, 430, 7)]), 22, closed=False)
		wide = np.interp(np.linspace(0, 1, 22), [0, 0.3, 0.7, 1], [9, 8, 6, 8])
		rows = np.array([[p + np.array([0, y * w, z * 4.5]) for y, z in ((1, -0.4), (1, 0.4), (0.5, 1), (-0.5, 1), (-1, 0.4), (-1, -0.4), (-0.5, -1), (0.5, -1))] for p, w in zip(line, wide)])
		m.loft("fixed", f"sill.latch.{word}", rows, "metal", closed=True)
		for k, other in ((0, 1), (-1, -2)):
			m.cap("fixed", f"sill.latch.{word}.{k}", rows[k], "metal", rows[other].mean(0))
	# to port an oval step let into a bolted plate, then two pins; to starboard a clamp with its label
	g = facing((4132, -428, float(LIP(4132)[1]) + 1), (0, 0, 1))
	oval = lambda a, b: np.array([(np.cos(t) * a, np.sign(np.sin(t)) * (b - a) + np.sin(t) * a) for t in np.linspace(0, 2 * np.pi, 41)[:-1]])
	outer = np.array([kit.star(kit.rounded([(33, -72), (33, 72), (-33, 72), (-33, -72)], 5), oval(20, 44))])
	m.frame("fixed", "sill.step.plate", g, outer[0][0], outer[0][1], -1, 3, "case", -30, 0.8, "metal")
	m.flat("fixed", "sill.step.floor", g, oval(20.5, 44.5), -29, "worn")
	m.loft("fixed", "sill.step.rim", np.array([g.ring(oval(24, 48), 2.8), g.ring(oval(23, 47), 5.4), g.ring(oval(20.5, 44.5), 5.4), g.ring(oval(20, 44), 2)]), "metal", closed=True, inside=g.at(0, 0, 3), smooth=False)
	for u in (-27, 27):
		for v in (-64, -22, 22, 64):
			m.turned("fixed", f"sill.step.bolt.{u}.{v}", g, u, v, [(3.8, 2.5), (3.8, 5), (2.8, 6)], "steel", 12)
	for i, v in enumerate((4560, 4640)):
		m.turned("fixed", f"sill.pin.{i}", facing((v, -424, float(LIP(v)[1])), (0, 0, 1)), 0, 0, [(19, -1), (19, 4), (13, 5), (13, 26), (10, 30)], "metal", 28)
	m.solid("fixed", "sill.pin.plate", facing((4600, -424, float(LIP(4600)[1])), (0, 0, 1)), kit.rectangle(54, 150, 6), -1, 3, "case", 1.0)
	g = facing((4083, 416, float(LIP(4083)[1]) + 1), (0, 0, 1))
	m.solid("fixed", "sill.clamp", g, kit.rounded([(18, -22), (18, 22), (-18, 22), (-18, -22)], 4), -1, 9, "steel_dark", 1.5)
	m.solid("fixed", "sill.clamp.label", g, kit.rectangle(24, 12, 1), 8.5, 9.6, "brass", 0.2)
	for v in (4560, 4660):
		m.turned("fixed", f"sill.pin.right.{v}", facing((v, 424, float(LIP(v)[1])), (0, 0, 1)), 0, 0, [(19, -1), (19, 4), (13, 5), (13, 26), (10, 30)], "metal", 28)
	a, b = np.array([4700.0, 420, 782]), np.array([5180.0, 418, 800])      # the canopy's jack, lying along the sill while it is shut
	m.tube("fixed", "sill.jack", [a, a + (b - a) * 0.6], 17, "steel", columns=22)
	m.tube("fixed", "sill.jack.rod", [a + (b - a) * 0.6, b], 10, "metal", columns=18)
	for i, p in enumerate((a, b)):
		m.box("fixed", f"sill.jack.lug.{i}", p - [0, 0, 10], (20, 14, 20), "steel_dark", bevel=4)


# --- the consoles' trays, the stick's block, the footwells --------------------------------------
def level(s, lift):
	# The consoles' own plane, raised by `lift`
	return 491.9 - (s - 3871.8) * 0.213 / 0.975 + lift


def trays(m):
	s = np.array([3690.0, 3800, 4000, 4200, 4440])
	for side, word in SIDES:
		y = lambda v: np.full(len(s), side * v)
		row = lambda v, z: np.stack([s, y(v), np.broadcast_to(z, s.shape)], 1)
		m.loft("fixed", f"tray.{word}", np.array([row(532, level(s, -9)), row(336, level(s, -9)), row(334, level(s, -11)), row(334, level(s, -34)), row(283, level(s, -34)), row(279, level(s, -37)), row(279, FLOOR)]), "frame", inside=(4000, side * 400, 200), smooth=False)
		edge = row(281, level(s, -34.4))
		m.tube("fixed", f"tray.edge.{word}", edge, 2.4, "worn", columns=8)
		for i, v in enumerate(np.arange(3750, 4420, 82)):
			m.screw("fixed", f"tray.screw.{word}.{i}", facing((v, side * 308, level(v, -34)), (0.213, 0, 0.975)), 0, 0, 3.4, "steel")
		m.box("fixed", f"tray.end.{word}", (4446, side * 378, 430), (8, 112, 90), "frame", bevel=2)


def block(m):
	# The raised block the side stick stands on: black plate over grey sides that slope to the console
	low = FLOOR
	corners = np.array([(3517, 273), (3662, 273), (3664, 386), (3520, 386)], float)
	foot = np.array([(3500, 256), (3694, 256), (3694, 396), (3500, 396)], float)
	rows = [np.column_stack([corners, np.full(4, 637.0)]), np.column_stack([foot, np.full(4, 528.0)]), np.column_stack([foot * [1, 1], np.full(4, low)])]
	m.loft("fixed", "block", np.array(rows), "frame", closed=True, smooth=False)
	top_ = facing((3590, 329, 637), (0, 0, 1))
	outline = kit.rounded([top_.of(np.array([s, y, 637.0]))[:2] for s, y in corners[::-1]], 4)
	m.solid("fixed", "block.plate", top_, outline if np.sum(outline[:, 0] * np.roll(outline[:, 1], -1) - outline[:, 1] * np.roll(outline[:, 0], -1)) > 0 else outline[::-1], -3, 0.6, "black", 0.4)
	a, b = np.array([3519.0, 273.5, 637.4]), np.array([3660.0, 273.5, 637.4])
	m.tube("fixed", "block.edge", [a, b], 1.6, "red", columns=6)
	for i, (s, y) in enumerate(((3528, 283), (3652, 283), (3654, 376), (3528, 376), (3590, 378), (3652, 330))):
		m.screw("fixed", f"block.screw.{i}", facing((s, y, 637.6), (0, 0, 1)), 0, 0, 3.4, "steel")
	for i, (s, z) in enumerate(((3540, 600), (3630, 600), (3530, 545), (3660, 545))):
		t = (637 - z) / 109
		m.screw("fixed", f"block.side.screw.{i}", toward((s, 273 - 17 * t - 0.4, z), (1, 0, 0), (0, 0.15, 1), (0, -1, 0)), 0, 0, 3.4)


def on(name, back):
	# The plane of a panel (panels.json), `back` behind its face: how far aft it stands at a place across and up
	spec = panels.FACTS[name]
	c, n = np.array(spec["middle"], float), np.array(spec["normal"], float)
	c = c - n / np.linalg.norm(n) * back
	return lambda y, z: (float(c[0] - ((y - c[1]) * n[1] + (z - c[2]) * n[2]) / n[0]), y, z)


def footwells(m):
	# Each a dark tunnel under a side display: a scratched ramp, a screwed sill at its near end, the column's flank beside it
	for side, word in SIDES:
		q = lambda *rows, side=side: [(s, side * y, z) for s, y, z in rows]
		quad(m, f"footwell.floor.{word}", q((3250, 60, 370), (3250, 238, 370), (2840, 214, 250), (2840, 60, 250)), "ramp", (3100, side * 150, 900))
		quad(m, f"footwell.sill.{word}", q((3276, 0, 373), (3276, 262, 373), (3236, 262, 373), (3236, 0, 373)), "frame", (3250, side * 100, 900), thick=6)
		quad(m, f"footwell.sill.face.{word}", q((3276, 0, 373), (3276, 279, 373), (3292, 279, FLOOR), (3292, 0, FLOOR)), "case", (3900, side * 100, 300))
		for i, y in enumerate((90, 130, 170, 210)):
			m.screw("fixed", f"footwell.screw.{word}.{i}", facing((3256, side * y, 373), (0, 0, 1)), 0, 0, 4.0, "steel")
		quad(m, f"footwell.wall.{word}", q((3300, 236, 250), (3300, 236, 860), (2840, 212, 700), (2840, 212, 240)), "case", (3100, 0, 500))
		quad(m, f"footwell.front.{word}", q((2844, 58, 240), (2844, 216, 240), (2844, 216, 700), (2844, 58, 700)), "dark", (3900, side * 100, 400))
		# the column's flank, and down past the leaning panel at its foot
		flank = q((3290, 236, 640), (3290, 236, 846), (3290, 262, 846), (3290, 262, ceiling(3290, 262)), (3372, 235, ceiling(3372, 235)), (3398, 229, 740), (3404, 240, 676))
		for i, corners in enumerate(((0, 1, 5, 6), (1, 4, 5), (1, 2, 4), (2, 3, 4))):     # both its sides: the outer one shows from the seat past its rear edge
			piece = np.array([flank[k] for k in corners], float)
			out = unit(np.cross(piece[1] - piece[0], piece[2] - piece[0]))
			out = out if out[1] * side > 0 else -out
			quad(m, f"column.side.{word}.{i}", piece, "frame", piece.mean(0) - out * 500, thick=1.0)
		quad(m, f"column.side.low.{word}", q((3290, 236, FLOOR), (3290, 236, 660), (3404, 240, 676), (3520, 255, 566), (3566, 262, 556), (3566, 262, FLOOR)), "frame", (3400, 0, 450))
		face, low = on("port_column" if side < 0 else "starboard_column", 7.0), on("port_low", 14.0)
		quad(m, f"column.back.{word}", [face(side * y, z) for y, z in ((224, 655), (224, 985), (300, ceiling(3400, 300)), (388, ceiling(3400, 388)), (388, 655))], "frame", (3900, side * 300, 800))
		quad(m, f"column.under.{word}", [low(side * y, z) for y, z in ((255, 540), (474, 540), (474, 674), (238, 674))], "frame", (3700, side * 320, 900))
		quad(m, f"column.foot.{word}", q((3540, 254, 560), (3540, 392, 560), (3560, 392, FLOOR), (3560, 254, FLOOR)), "case", (3900, side * 320, 450))
	# under the throttle's plate, down to the floor
	quad(m, "column.left.inner", [(3500, -268, 566), (3530, -280, 560), (3714, -280, 526), (3714, -279, FLOOR), (3500, -268, FLOOR)], "frame", (3600, 0, 400))
	quad(m, "column.left.aft", [(3714, -280, 530), (3714, -476, 530), (3714, -476, 400), (3714, -280, 400)], "frame", (3900, -380, 480))
	quad(m, "column.left.shelf", [(3528, -276, 556), (3528, -476, 556), (3716, -476, 515), (3716, -276, 515)], "frame", (3620, -380, 900))
	quad(m, "column.right.shelf", [(3660, 380, 534), (3660, 476, 534), (3716, 476, 517), (3716, 300, 517)], "frame", (3680, 420, 900))
	quad(m, "column.right.outer", [(3500, 392, 560), (3500, 476, 560), (3700, 476, 520), (3700, 392, 520)], "frame", (3600, 420, 900))
	quad(m, "column.left.outer", [(3500, -384, 558), (3500, -476, 558), (3720, -476, 520), (3720, -384, 520)], "frame", (3600, -420, 900))
	quad(m, "floor", [(3286, -284, FLOOR), (3286, 284, FLOOR), (4300, 284, FLOOR), (4300, -284, FLOOR)], "floor", (3800, 0, 900))


# --- the windscreen's arch and the canopy's frame ----------------------------------------------
TURN = np.concatenate([np.linspace(0, 640, 33), np.linspace(664, 906, 11)])


def arch(m):
	# The fixed bow: a plain black band inside, and a channel round its rear face crossed by ribs, which the canopy's own frame shuts against
	fore, rear = X.SCREEN(TURN) - 5, ARCH(TURN) - 1
	low = TURN > 660
	fore = np.where(low, rear - 118 + (TURN - 660) * 0.05, fore)
	at = lambda s, d: skin(s, TURN, np.full(len(TURN), float(d)))
	rows = np.array([at(fore, 3), at(fore + 6, 30), at(fore + 14, 44), at(rear - 24, 46), at(rear - 17, 40), at(rear - 17, 31), at(rear - 3, 30), at(rear - 2, 27), at(rear - 19, 26), at(rear - 19, 6), at(rear - 2, 5), at(rear, 2)])
	w = np.clip((930 - rows[..., 2]) / 36, 0, 1)
	rows[..., 1] += np.maximum(CLEAR - rows[..., 1], 0) * w * w * (3 - 2 * w)
	m.pair("fixed", "arch", rows, lambda i, j: "dark" if i == 8 else "rail", inside=(3560, 0, 3000), smooth=False)
	for side, word in SIDES:
		m.cap("fixed", f"arch.end.{word}", rows[:, -1] * [1, side, 1], "rail", rows[:, -2].mean(0) * [1, side, 1])
		for k, v in enumerate(np.arange(24.0, 880, 47.5)):      # the ribs between its pockets
			p = lambda ds, r, d: skin(float(ARCH(r)) + ds, r, d) * [1, side, 1]
			ring = np.array([[p(ds, v + r, d) for r, d in ((-6, 5), (6, 5), (6, 27.5), (-6, 27.5))] for ds in (-20, -4, -2.4)])
			ring[-1] = ring[-1].mean(0) + (ring[-1] - ring[-1].mean(0)) * 0.86
			m.loft("fixed", f"arch.rib.{word}.{k}", ring, "rail", closed=True, smooth=False)
			m.cap("fixed", f"arch.rib.{word}.{k}.top", ring[-1], "rail", ring[0].mean(0))
	# a lamp each side on a coiled lead that a small block holds, strapped to the bow just over the sheet's edge. Barrel, lead and
	# block triangulated from front-04 and front-10 to 3 mm; the stalk's bend and the strap from front-01
	for side, word in SIDES:
		p = lambda s, r, d: skin(s, r, d) * [1, side, 1]
		q = lambda *v: np.array(v, float) * [1, side, 1]
		m.tube("fixed", f"arch.lead.{word}", smooth(np.array([q(3611, 336, 1051), q(3620, 345, 1026), q(3630, 354, 1002), q(3641, 363, 975), q(3649, 370, 951)]), 48, closed=False) + np.array([[1.0 * (i % 2), 0, 0.6 * (i % 2)] for i in range(48)]), 3.0, "dark", columns=8)
		m.tube("fixed", f"arch.lamp.{word}", [q(3599, 325, 1075), q(3600, 326, 1073), q(3610, 335, 1053), q(3611, 336, 1051)], [5.4, 6.6, 6.6, 5.4], "black", columns=16)
		m.tube("fixed", f"arch.stalk.{word}", smooth(np.array([q(3600, 326, 1073), q(3595, 319, 1087), q(3587, 314, 1099)]), 8, closed=False), 3.0, "steel", columns=10)
		m.box("fixed", f"arch.block.{word}", q(3655, 373, 939), (11, 8, 13), "black", bevel=3)
		m.box("fixed", f"arch.strap.{word}", q(3650, 385, 908), (8, 2, 30), "steel_dark", axes=[(1, 0, 0), unit(q(0, 1, 0.4)), unit(q(0, -0.4, 1))], bevel=1)
		for i, (ds, r) in enumerate(((-40, 846), (-72, 846))):
			g = toward(p(float(ARCH(r)) + ds, r, 46.5), (1, 0, 0), (0, 0, 1), (0, -side, -0.2))
			m.turned("fixed", f"arch.bolt.{word}.{i}", g, 0, 0, [(8, -4), (8, 3), (6, 4.5)], "steel", 16)


def canopy(m):
	# What moves with the glass: its front frame and mirrors, the rails along its foot with their hooks, and the bow between its two panes
	at, way = X.hinge()
	node = m.joint("canopy", at, None, "rotate", way, "cockpit.canopy", eased(0.96))
	m.controls[node] = {"flown": True}
	at = lambda s, d: skin(s, TURN, np.full(len(TURN), float(d)))
	fore, rear = ARCH(TURN) + 6, FRONT(TURN) + 3
	rows = np.array([at(fore, 3), at(fore, 34), at(fore + 5, 40), at(rear - 6, 38), at(rear, 32), at(rear, 3)])
	m.pair(node, "rail.front", rows, "rail", inside=(3620, 0, 3000), smooth=False)
	for side, word in SIDES:
		m.cap(node, f"rail.front.end.{word}", rows[:, -1] * [1, side, 1], "rail", rows[:, -2].mean(0) * [1, side, 1])
		for k, r in enumerate(np.arange(40, 760, 60)):
			p = skin(float(ARCH(r) + FRONT(r)) / 2 + 4, r, 40.0) * [1, side, 1]
			q = skin(float(ARCH(r) + FRONT(r)) / 2 + 4, r, 900.0) * [1, side, 1]
			way = unit(q - p)
			m.turned(node, f"rail.rivet.{word}.{k}", toward(p - way * 1.2, (1, 0, 0), np.cross(way, (1, 0, 0)), way), 0, 0, [(3.6, -1), (3.6, 1.6), (2.4, 2.8)], "steel_dark", 10)
	# the rails: from the glass's lower edge down to the sill
	for tag, low, first, last in (("main", X.LOW_MAIN, 3758, 4592), ("rear", X.LOW_REAR, 4792, 5795)):
		s = X.steps(first, last, 46)
		glass = low(s)
		foot = X.foot(s)
		lip, edge = LIP(s), EDGE(s)
		over = lambda y, z: np.stack([s, y, z], 1)
		rows = np.array([skin(s, glass - 13, np.full(len(s), 2.0)), skin(s, glass - 12, np.full(len(s), 11.0)), skin(s, np.minimum(glass + 22, foot + 20), np.full(len(s), 19.0)), over(X.on_spine(s, foot)[:, 1] - 11, X.on_spine(s, foot)[:, 2] - 8), over(441 + 0 * s, lip[:, 1] + 30), over(446 + 0 * s, lip[:, 1] + 16), over(edge[:, 0] - 16, edge[:, 1] + 16), over(edge[:, 0] - 10, edge[:, 1] + 3)])
		m.pair(node, f"rail.{tag}", rows, lambda i, j: "seal" if i == 5 else "rail", inside=(4400, 900, 800), smooth=False)
		for side, word in SIDES:
			for i, v in enumerate(np.arange(first + 60, last - 20, 170)):      # the hooks that go down to the sill's latches, each in a pocket
				f = toward((v, side * 440.5, float(LIP(v)[1]) + 46), (1, 0, 0), (0, 0, 1), (0, -side, 0))
				m.solid(node, f"rail.pocket.{tag}.{word}.{i}", f, kit.rectangle(44, 24, 6), -3, 1.5, "case", 0.8)
				m.solid(node, f"rail.hook.{tag}.{word}.{i}", f, kit.rounded([(9, -11), (12, 0), (4, 9), (-9, 7), (-11, -5), (0, -11)], 3), 1, 7, "metal", 1.5)
			for i, v in enumerate(np.arange(first + 24, last - 10, 42)):
				r = float(low(v)) + 9
				p, q = skin(v, r, 14.6) * [1, side, 1], skin(v, r, 600.0) * [1, side, 1]
				way = unit(q - p)
				m.turned(node, f"rail.stud.{tag}.{word}.{i}", toward(p, (1, 0, 0), np.cross(way, (1, 0, 0)), way), 0, 0, [(3.4, -2), (3.4, 1.4), (2.2, 2.4)], "steel_dark", 8)
	# the middle bow, the small unit on it, and the heel behind the rear pane
	turn = np.linspace(0, 900, 40)
	mid = lambda s, d: skin(s, turn, np.full(len(turn), float(d)))
	a, b = X.REAR(np.minimum(turn, 750)) - 5, X.PANE(np.minimum(turn, 650)) + 5
	b = np.maximum(b, a + 60)
	m.pair(node, "rail.middle", np.array([mid(a, 3), mid(a + 3, 34), mid(a + 14, 48), mid(b - 14, 48), mid(b - 3, 34), mid(b, 3)]), "rail", inside=(4800, 0, 3000), smooth=False)
	crown = skin(float(X.REAR(0.0)) + 34, 0.0, 0.0)
	m.box(node, "rail.unit", crown - [0, 0, 62], (30, 48, 16), "case", bevel=5)
	m.turned(node, "rail.unit.lens", toward(crown - [0, 0, 78], (0, 1, 0), (1, 0, 0), (0, 0, -1)), 0, 0, [(11, -1), (11, 2.5), (8, 3)], "black", 20, top="lens")
	last, end = X.LAST(np.minimum(turn, 500)) - 5, X.SEAM(np.minimum(turn, 560)) + 2
	short = X.foot(np.full(len(turn), 5900.0)) / 900 * 1.0
	heel = lambda s, d: skin(s, turn * short, np.full(len(turn), float(d)))
	m.pair(node, "rail.heel", np.array([heel(last, 3), heel(last + 4, 34), heel(end - 4, 34), heel(end, 3)]), "rail", inside=(5950, 0, 3000), smooth=False)
	# a wire grab handle at the port front corner, a stay hook opposite
	p = lambda s, r, d: skin(s, r, d) * [1, -1, 1]
	m.tube(node, "rail.grab", smooth(np.array([p(3756, 690, 40), p(3772, 684, 64), p(3820, 700, 70), p(3868, 716, 62), p(3880, 724, 26)]), 30, closed=False), 3.4, "steel_dark", columns=10)
	mirrors(m, node)


def mirrors(m, node):
	# Three mirrors on the front frame, as the exterior has them (../crew.py), each turned to show the eye what is behind
	for name, round_, long, deep, back in (("middle", 0.0, 118.0, 52.0, 50.0), ("left", -500.0, 70.0, 48.0, 32.0), ("right", 500.0, 70.0, 48.0, 32.0)):
		side, edge = np.sign(round_) or 1, float(FRONT(abs(round_)))
		at = lambda s, r: X.on_spine(np.array([s]), np.array([r]))[0] * [1, side, 1]
		here = at(edge + back, abs(round_))
		out = at(edge + back, abs(round_) + 40) - here
		out[0] = 0
		out = unit(out) * side
		inward = np.cross([1.0, 0, 0], out)
		inward *= np.sign(inward @ (np.array([here[0], 0, 900.0]) - here))
		middle = here + inward * deep
		look = unit(unit(EYE - middle) + unit(np.array([1.0, middle[1] * 0.0006, 0.02])))      # halfway between the eye and what lies behind
		across = unit(out - look * (out @ look))
		f = kit.Face(middle, across, np.cross(look, across))
		f = f if f.normal @ look > 0 else kit.Face(middle, across, -np.cross(look, across))
		if f.across[1] < 0:
			f = kit.Face(middle, -f.across, -f.up)
		shape = kit.rounded([(long, -21), (long, 21), (-long, 21), (-long, -21)], 19, 7)
		m.solid(node, f"mirror.{name}", f, shape, -14, 1.0, "black", 3.0, foot=True)
		glass = kit.rounded([(long - 4, -17), (long - 4, 17), (4 - long, 17), (4 - long, -17)], 15, 7)
		m.flat(node, f"mirror.glass.{name}", f, glass, 1.4, "tin")
		m.mirrors.append({"at": f.at(0, 0, 1.4), "normal": f.normal, "right": f.across, "up": f.up, "size": [2 * long - 8, 34.0], "outline": glass, "joint": node})
		m.box(node, f"mirror.block.{name}", f.at(0, 0, -20), (13, 12, 8), "black", axes=[f.across, f.up, f.normal], bevel=3)
		m.tube(node, f"mirror.arm.{name}", [f.at(0, 0, -20), at(edge - 14, abs(round_)) + inward * 34], 7, "black", columns=12)


# --- behind the seat -----------------------------------------------------------------------------
def behind(m):
	# A bulkhead leaning back with the seat's rails up to the deck, the deck out to the sills, and the ribbed cover on it
	half = [(4440, 532, FLOOR), (4446, 532, 690), (4447, 500, 742), (4447, 408, 757), (4448, 408, 846)]      # inside the sill, then in line with the deck's sides
	quad(m, "bulkhead", half + [(a, -b, c) for a, b, c in half[::-1]], "case", (3700, 0, 600))
	for i, y in enumerate((-330, -250, 250, 330)):
		a, b = np.array([4434.0, y, 380]), np.array([4440.0, y, 800])
		m.box("fixed", f"bulkhead.rib.{i}", (a + b) / 2, (np.linalg.norm(b - a) / 2, 9, 9), "case", axes=[unit(b - a), (0, 1, 0), np.cross(unit(b - a), (0, 1, 0))], bevel=3)
	quad(m, "deck.fore", [(4438, -408, 846), (4438, 408, 846), (4500, 408, 849), (4500, -408, 849)], "case", (4450, 0, 1500))
	crew.cover(Shared(m, "fixed", ("console", "stick", "throttle")))
	s = X.steps(4426, 5930, 100)
	for side, word in SIDES:
		y = X.on_spine(s, X.foot(s))[:, 1] - 32
		for face, way, thick, top in (("", side, 0.0, 850.0), (".inner", -side, 0.6, 851.0)):     # seen over from the seat, and down on through the pane beside it
			m.loft("fixed", f"deck.side.{word}{face}", np.array([np.stack([s - 2 * thick, side * (y - thick), np.full(len(s), top)], 1), np.stack([s - 2 * thick, side * (y - thick), LIP(s)[:, 1] - 2], 1)]), "case", facing=(0, way, 0), smooth=False)
	# louvres and an oval lid in the cover's top, over the rear cockpit's displays
	for side in (-1, 1):
		for k in range(5):
			x = 4990 + 16 * k
			m.box("fixed", f"cover.louvre.{side}.{k}", (x, side * 150, 1100), (5, 46, 2.4), "dark", bevel=1)


def build(m):
	walls(m)
	sills(m)
	trays(m)
	block(m)
	footwells(m)
	arch(m)
	canopy(m)
	behind(m)
