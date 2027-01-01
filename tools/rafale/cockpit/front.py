# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands ahead of the pilot: the coaming and the lights under its edge, the unit that holds the head-up display's
# optics and the head-level display, its combiner on two ribbed posts, the side displays, and the pedestal between the
# footwells. Places are solved from the photos of a Rafale B's front seat (panels.json's note), the cockpit taken as the
# same on both sides; how deep things go behind what shows is guessed. s aft, y to starboard, z up, millimetres. numpy only.
import numpy as np

import airframe as A
import exterior as X
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, smooth, unit

ACROSS, UP = np.array([0, 1.0, 0]), np.array([0, 0, 1.0])
TOP = A.curved([[2385, 742], [2560, 764], [2705, 784], [2742, 818], [2900, 878], [3062, 940], [3320, 1045], [3372, 1061], [3455, 1081]])      # the coaming's middle line: crew.py's as far as the windscreen shows it, then the photos'
REAR = np.array([[183.0, 3455.0, 1081.0], [400.0, 3504.0, 872.0]])      # its rear edge's two corners a side: (out, aft, up)
LIP = 9.0


def aft(middle, normal=(1.0, 0, 0)):
	# A face that looks aft, square to the axis or nearly
	return kit.Face(middle, *panels.across(normal))


def quad(m, name, corners, finish, toward, node="fixed", thick=0.0):
	kit.wall(m, node, name, np.asarray(corners, float), finish, np.asarray(toward, float), thick)


def plate(m, node, name, corners, thick, finish, toward, bevel=1.5):
	# A flat plate through places that need not lie quite level, its outer side toward a place, `thick` behind it
	p = np.asarray(corners, float)
	c = p.mean(0)
	n = np.cross(p - c, np.roll(p, -1, 0) - c).sum(0)
	n *= np.sign(n @ (np.asarray(toward, float) - c)) / np.linalg.norm(n)
	small = c + (p - c) * (1 - bevel / np.linalg.norm(p - c, axis=1, keepdims=True))
	rows = np.array([small, p - n * bevel, p - n * (thick - bevel), small - n * thick])
	m.loft(node, name, rows, finish, closed=True, smooth=False)
	m.cap(node, f"{name}.face", rows[0], finish, c - n * thick)
	m.cap(node, f"{name}.back", rows[-1], finish, c)
	return n


# --- the coaming ------------------------------------------------------------------------
def crossing(s, inset=0.0):
	# The coaming across at a station: from the middle line out along its level top, down its side to the sill; (aft, out, up) a column.
	# Its top falls forward under the windscreen while its sides run on level from their rear edge, as the side displays' cases under them need
	near = lambda v: X.on_spine(np.array([min(v, 3500.0)]), X.foot(np.array([min(v, 3500.0)])))[0]
	foot, k = near(s), near(s)[1] / near(3455.0)[1]
	z, fall = float(TOP(s)), (REAR[0, 2] - REAR[1, 2]) / (REAR[1, 0] - REAR[0, 0])
	low = min(REAR[1, 0] * k, foot[1] - 14)
	w = float(np.clip((s - 3130) / 150, 0, 1))
	w = w * w * (3 - 2 * w)
	corner = REAR[0, 0] * k * (1 - w) + (REAR[0, 0] + (REAR[0, 2] - z) / fall) * w
	floor = min(REAR[1, 2] + (z - REAR[0, 2]) * 0.55, z - 4, foot[2] + 34 * k) * (1 - w) + (REAR[0, 2] - (low - REAR[0, 0]) * fall) * w
	late = float(np.clip((s - 2900) / 555, 0, 1)) ** 2
	columns = []
	for y, up, back in ((0, z, 0), (corner * 0.5, z, 0), (corner * 0.93, z - 0.6, 0), (corner + 2, z - 3.5, 1), *((corner + (low - corner) * t, z + (floor - z) * t, 3 + 46 * t) for t in (0.12, 0.35, 0.6, 0.85)), (low, floor, 49), (foot[1] - 7, foot[2] - 5, 60)):
		columns.append((s + back * late, max(y - (inset * 0.3 if y > corner else 0), 0), up - inset))
	return np.array(columns)


def ceiling(s, y, below=6.0):
	# How high a wall may stand under the coaming at a station, `y` out
	c = crossing(s, below)
	return float(np.interp(abs(y), c[:-1, 1], c[:-1, 2]))


def coaming(m):
	s = np.unique(np.concatenate([X.steps(2374, 2690, 45), [2690, 2705, 2722, 2742], X.steps(2742, 3455, 48)]))
	rows = np.array([crossing(v) for v in s])
	m.pair("fixed", "hood", rows, "shield", inside=(3200, 0, 400))
	point = X.on_spine(np.full(9, 2374.0), np.linspace(0, float(X.foot(np.array([2374.0]))[0]), 9)) - [0, 0, 1]      # up to the glass where the windscreen comes to its point
	ring = np.vstack([point[::-1] * [1, -1, 1], point[1:]])
	m.cap("fixed", "hood.tip", np.vstack([ring, ring[-1] - [0, 0, 20], ring[0] - [0, 0, 20]]), "shield", (2200, 0, 750))
	s = 2362 + 148 * np.linspace(0, 1, 36) ** 2      # and along its foot, from the glass down to the top
	foot = X.foot(s)
	strip = lambda r, deep: X.on_spine(s, r) - [0, 0, deep]
	m.pair("fixed", "hood.foot", np.array([strip(np.maximum(foot - 17, 0), 1.5), strip(np.maximum(foot - 6, 0), 0.2), strip(foot, 0.2), strip(foot, 24)]), "shield", inside=(2450, 900, 600), smooth=False)
	edge = rows[-1]
	eased, under = edge + [1.5, 0, -1.2], edge + [1.5, 0, -LIP]
	m.pair("fixed", "hood.lip", np.array([edge, eased, under]), "edge", facing=(1, 0, 0.1), smooth=False)
	low = np.array([crossing(v, LIP) for v in np.linspace(3455, 3190, 7)])
	low[0] = under
	m.pair("fixed", "hood.under", low, "dark", inside=(3300, 0, 2400), smooth=False)
	for side, word in SIDES:
		# the plates at the posts' feet, lying on the top just short of its edge, the slot in the starboard one, the pocket under the starboard edge, and the fasteners along the slope
		g = kit.Face((3432, side * 165, float(TOP(3432)) + 1.5), (0, 1, 0), (-1, 0, -0.236))
		m.solid("fixed", f"hood.plate.{word}", g, kit.rounded([(side * u, v) for u, v in ((-53, -18), (-10, -18), (0, -6), (1, 14), (-8, 32), (-44, 32))], 4), -3, 3.0, "shield", 0.8, foot=True)
		if side > 0:
			m.flat("fixed", "hood.plate.slot", g, kit.rectangle(8, 2, 0.8) + [-19, 2], 3.1, "dark")
		for i, (v, t) in enumerate(((3392, 0.25), (3392, 0.8), (3300, 0.25), (3300, 0.8), (3180, 0.3), (3180, 0.75), (3040, 0.5), (2900, 0.5))):
			p, q = crossing(v), crossing(v - 12)
			at = p[3] + (p[-2] - p[3]) * t
			g = kit.Face(at * [1, side, 1], (p[-2] - p[3]) * [1, side, 1], (q[3] - p[3]) * [1, side, 1])
			g = g if g.normal[2] > 0 else kit.Face(g.middle, -g.across, g.up)
			m.screw("fixed", f"hood.screw.{word}.{i}", g.moved(0, 0, 0.6), 0, 0, 3.4)
	flap = [(3468, 352, 921), (3508, 383, 889), (3560, 378, 893), (3648, 379, 872), (3660, 377, 852), (3600, 376, 838), (3500, 374, 850), (3466, 356, 890)]
	plate(m, "fixed", "hood.pocket", [(a, b - 3, c) for a, b, c in flap], 7, "case", (3600, 0, 1000), 2.0)
	for i, p in enumerate(((3500, 366, 888), (3530, 370, 876))):
		m.screw("fixed", f"hood.pocket.screw.{i}", kit.Face((p[0], p[1] - 3, p[2]), (1, -0.1, 0), (0, 0.1, 1)), 0, 0, 3.6, "steel")
	# further forward: the light sensor's box, a square opening and the demisting louvre
	m.box("fixed", "hood.sensor", (3087, 0, 957), (20, 26, 29), "case", bevel=4)
	eye = aft((3108, 0, 966))
	m.turned("fixed", "hood.sensor.ring", eye, 0, 0, [(13, -1), (13, 2.0), (10, 2.6)], "black", 28, top="lens_blue")
	for i, (x, y) in enumerate(((3180, -108), (3180, 108))):
		z = float(TOP(x))
		g = kit.Face((x, y, z), (0, 1, 0), (-1, 0, 0.4))
		m.frame("fixed", f"hood.opening.{i}", g, kit.rectangle(46, 40, 3), kit.rectangle(38, 32, 2), -1, 1.4, "case", 0.2, 0.4)
		m.flat("fixed", f"hood.opening.floor.{i}", g, kit.rectangle(39, 33), 0.5, "dark")
		for k in range(4):
			m.solid("fixed", f"hood.opening.slat.{i}.{k}", g, kit.rectangle(38, 3) + [0, (k - 1.5) * 8], 0.4, 1.3, "case", 0.3)


NAMES = {-1: (("coaming_left_1", "blue", "A/P"), ("coaming_left_2", "amber", "CAUTION"), ("coaming_left_3", "red", "WARN")), 1: (("coaming_right_1", "red", "WARN"), ("coaming_right_2", "amber", "CAUTION"), ("coaming_right_3", "red", "MISSILE"))}


def lights(m):
	# Three lights a side in a dark block let into the coaming's edge, either side of the head-up display: which, and that they stand there, is guessed
	for side, word in SIDES:
		g = aft((3458.5, side * 146, 1068), (1, 0, 0.12))
		m.solid("fixed", f"hood.light.{word}", g, kit.rectangle(66, 15.5, 1.5), -24, 0, "black", 0.8, foot=True)
		for i, (name, colour, words) in enumerate(NAMES[side]):
			u = (i - 1) * 21
			m.lamp(name, g, u, 0, 19, 12, colour, proud=1.2)
			m.text(words, g, u, 0, 2.6, lamp=name, colour=colour, out=1.35)


# --- the unit in the middle: head-up optics over the head-level display -----------------------
CASE = np.array([(3510, 83, 1099), (3560, 74, 1115.5), (3595, 68, 1127), (3606, 66, 1124), (3618, 61, 1050), (3622, 56.5, 982), (3575, 52, 845), (3568, 52, 835), (3323, 74, 560), (3253, 64, 702), (3400, 90, 930), (3487, 80, 982)], float)      # its side's outline: aft, half its width there, up
LEVEL = aft((3630, 0, 1058), (0.9934, 0, 0.115))      # the head-level display's front
FRAME = [(58, -79), (73, 77), (-73, 77), (-58, -79)]
GLASS = [(48, -61), (57, 68), (-57, 68), (-48, -61)]


def middle(m):
	c = CASE.copy()
	inner = CASE.copy()
	inner[:, [0, 2]] = c[:, [0, 2]].mean(0) + (c[:, [0, 2]] - c[:, [0, 2]].mean(0)) * 0.985
	ring = lambda q, k, less=0.0: np.column_stack([q[:, 0], k * (q[:, 1] - less), q[:, 2]])
	rows = np.array([ring(inner, -1), ring(c, -1, 2.5), ring(c, 1, 2.5), ring(inner, 1)])
	pale = {0: "worn", 1: "worn"}      # the top is rubbed to bare metal
	m.loft("fixed", "unit", rows, lambda i, j: pale.get(j, "case") if i == 1 else "copper" if j in (0, 1, 2) else "case", closed=True, smooth=False)
	for k, word in ((0, "left"), (-1, "right")):
		m.cap("fixed", f"unit.side.{word}", rows[k], "case", (3480, 0, 850), middle=(3480, (1 if k else -1) * 76, 850))
	# the plate with a slot near the top's rear edge, scraped white round it
	g = kit.Face((3578, 0, 1121.8), (0, 1, 0), (-1, 0, -0.335))
	m.solid("fixed", "unit.slot", g, kit.rectangle(58, 11, 2), -0.5, 1.6, "edge", 0.5)
	m.flat("fixed", "unit.slot.line", g, kit.rectangle(40, 2.4), 1.7, "dark")
	# the display: a thick rounded frame, its glass let in, blue-coated
	f = LEVEL
	m.frame("fixed", "unit.frame", f, kit.rounded(FRAME, 9, 5), kit.rounded(GLASS, 5, 5), -24, 9, "bezel", -9, 5.0, "dark")
	m.flat("fixed", "unit.glass", f, kit.rounded(np.array(GLASS) * 1.004, 5, 5), -8.5, "screen_blue")
	m.screens["display_level"] = [f.at(x * 49, 4 + y * 49, -8.4) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	# under it a plate leaning forward: two wheels at its corners, a flat cover, its catch, worn edges
	a, b = np.array([3629.0, 0, 977]), np.array([3579.0, 0, 847])
	low = kit.Face((a + b) / 2, (0, 1, 0), a - b)
	m.solid("fixed", "unit.lower", low, kit.rounded([(48, -66), (53, 64), (-53, 64), (-48, -66)], 3), -14, 2.0, "case", 1.2)
	m.wheel("bright_head", low.moved(0, 0, 2.0), -37, 47, 17, 9, "knob_dark")
	m.wheel("bright_level", low.moved(0, 0, 2.0), 37, 47, 17, 9, "knob_dark")
	m.text("HUD", low, -37, 33, 2.8, out=2.2)
	m.text("HLD", low, 37, 33, 2.8, out=2.2)
	m.solid("fixed", "unit.cover", low, kit.rectangle(60, 62, 3) + [0, -20], 1.5, 4.0, "case", 0.8)
	for u, v in ((-25, 6), (25, 6), (-25, -46), (25, -46), (-43, 10), (43, 10), (-41, -58), (41, -58)):
		m.screw("fixed", f"unit.lower.screw.{u}.{v}", low.moved(0, 0, 4.0 if abs(u) < 30 else 2.0), u, v, 2.4)
	m.solid("fixed", "unit.catch", low, kit.rectangle(30, 7, 1.5) + [0, 40], 1.5, 6.0, "steel_dark", 1.0)
	m.solid("fixed", "unit.foot", low, kit.rectangle(94, 4.5, 1) + [0, -66], -8, 5.0, "copper", 0.8)
	under = kit.Face((3530, 0, 795), (0, 1, 0), (CASE[8] - CASE[7]) * [1, 0, 1])      # what hangs under its lower edge: a brass strip and the lever that frees the unit
	under = under if under.normal[0] > 0 else kit.Face(under.middle, -under.across, under.up)
	m.solid("fixed", "unit.strip", under, kit.rectangle(70, 9, 1), -1, 3, "brass", 0.6, foot=True)
	m.solid("fixed", "unit.lever", under, kit.rounded([(9, -26), (6, 10), (-6, 10), (-9, -26)], 3), 2, 7, "steel_dark", 1.0, foot=True)
	for side, word in SIDES:
		# the small grid of holes low on each side, and rivets along its edges
		face = kit.Face((3370, side * 73.5, 665), (side, 0, 0), (0, 0, 1))
		for i in range(5):
			for j in range(6):
				m.flat("fixed", f"unit.hole.{word}.{i}.{j}", face.moved((i - 2) * 6 * side, (j - 2.5) * 6 - (i - 2) * 1.0), kit.circle(1.7, 8), 6.0, "dark")
		for i, (s, z) in enumerate(((3300, 690), (3420, 905), (3480, 960), (3340, 590), (3440, 712), (3540, 832), (3600, 985), (3592, 1090))):
			near = CASE[np.argmin(np.hypot(CASE[:, 0] - s, CASE[:, 2] - z))]
			m.turned("fixed", f"unit.rivet.{word}.{i}", kit.Face((s, side * (near[1] - 1.0), z), (side, 0, 0), (0, 0, 1)), 0, 0, [(3.2, -3), (3.2, 3.0), (2.2, 3.8)], "screw", 10)


POST = np.array([(3368, 129, 1141), (3417, 120, 1165), (3510, 84, 1099), (3488, 80, 982), (3372, 131, 1050)], float)      # each side plate's corners: the post, and the shroud that comes down over the unit's side


def pane(t):
	# The combiner's plane: a place `t` of the way up it, on the middle line
	return np.array([3375.0, 0, 1130]) + np.array([127.0, 0, 166]) * t


def bow(y, z):
	# How far aft the combiner's near face stands at a height; it is flat, so `y` does not matter
	return 3375.0 + (4 * np.hypot(166, 127) + 127 * (z - 1130)) / 166


COMBINER = [(0.0, 112), (0.21, 117), (0.506, 115), (0.60, 107), (1.0, 42)]      # half its outline: share of its height, half width


def head_up(m):
	for side, word in SIDES:
		q = POST * [1, side, 1]
		plate(m, "fixed", f"unit.shroud.{word}", q, 4.0, "case", (3440, side * 900, 1060), 0.8)
		m.tube("fixed", f"unit.shroud.edge.{word}", np.array([q[2], q[3], q[4]]) + [0, side * 0.6, 0], 1.3, "copper", columns=6)
		# the post inside it: two flanges and the ribs between them, open toward the glass
		a, b, c, d = (np.array(v, float) * [1, side, 1] for v in ((3371, 126, 1139), (3415, 118, 1160), (3492, 88, 1102), (3378, 126, 1062)))
		inward = np.array([0, -side * 17.0, 0])
		for tag, p, r in (("fore", a, d), ("aft", b, c)):
			quad(m, f"unit.post.{tag}.{word}", [p, r, r + inward, p + inward * 0.55], "case", (3440 + (400 if tag == "aft" else -400), 0, 1400), thick=3.0)
		for k, t in enumerate((0.06, 0.3, 0.54, 0.78)):
			p, r = a + (d - a) * t, b + (c - b) * t
			w = 0.55 + 0.45 * t
			quad(m, f"unit.post.rib.{word}.{k}", [p, r, r + inward * w, p + inward * w], "case", (p + r) / 2 + [0, 0, 500], thick=2.5)
		tip = (a + b) / 2
		m.box("fixed", f"unit.post.cap.{word}", tip + [2, -side * 4, 3], (26, 7, 5), "case", axes=[unit(b - a), [0, 1, 0], unit(np.cross(b - a, [0, 1, 0]))], bevel=2)
		m.screw("fixed", f"unit.post.screw.{word}", kit.Face(tip + [2, -side * 10.8, 0], (-side, 0, 0), (0, 0, 1)), 0, 0, 2.2, "steel")
	# the housing under the lens, and the lens itself, violet-coated
	low = [(3345, 98, 940), (3345, 104, 1070), (3372, 104, 1092), (3508, 80, 1096), (3500, 80, 960)]
	ring = lambda k: np.array([(s, k * y, z) for s, y, z in low])
	m.loft("fixed", "unit.optics", np.array([ring(-1), ring(1)]), "case", closed=True, smooth=False)
	for k, word in ((-1, "left"), (1, "right")):
		m.cap("fixed", f"unit.optics.{word}", ring(k), "case", (3430, 0, 1000))
	s, k = np.linspace(3384, 3502, 9), np.linspace(-1, 1, 13)
	half = np.interp(s, [3384, 3502], [92, 76])
	z = np.interp(s, [3384, 3502], [1094, 1098])
	over = np.array([[(a, h * b, w + 9 * np.sqrt(max(1 - b ** 4, 0)) * np.sqrt(max(1 - ((a - 3443) / 60) ** 4, 0))) for b in k] for a, h, w in zip(s, half, z)])
	m.loft("fixed", "unit.lens", over, "lens_violet", inside=(3443, 0, 700))
	rim = np.array([(3378, -99, 1097), (3378, 99, 1097), (3508, 82, 1101), (3508, -82, 1101)], float)
	hole = np.array([(3388, -90, 1097), (3388, 90, 1097), (3499, 75, 1101), (3499, -75, 1101)], float)
	m.loft("fixed", "unit.rim", np.array([rim, rim + [0, 0, 5], hole + [0, 0, 5], hole]), "black", closed=True, inside=(3443, 0, 1099), smooth=False)
	# the combiner: a six-sided plate leaning back, its edge ground pale
	back, front = [], []
	for t, y in [*COMBINER, *((t, -y) for t, y in COMBINER[::-1])]:
		front.append(pane(t) + [0, y, 0])
	front = np.array(front)
	n = unit(np.array([166.0, 0, -127]))
	front = front if front[0, 1] > 0 else front[::-1]
	m.cap("pane", "pane", front + n * 4, "glass", front.mean(0))
	m.loft("fixed", "unit.edge", np.array([front, front + n * 4.4]), "edge_glass", closed=True, smooth=False)
	m.combiner.append(front + n * 4)


# --- the side displays, and what they stand on ------------------------------------------------
SIDE = (3283.0, 182.0, 918.0)
CASED = 76.5      # half a side display's case


def display(m, side, word):
	f = aft((SIDE[0], side * SIDE[1], SIDE[2]))
	name, half = f"display_{word}", 63.5
	outer = lambda r, k: kit.rounded([(r, -r), (r, r), (-r, r), (-r, -r)], k, 4)
	m.frame("fixed", f"{name}.case", f, outer(CASED, 5), outer(half + 5, 3), -40, 15, "bezel", 4.0, 2.5, "bezel")
	m.frame("fixed", f"{name}.inner", f, outer(half + 5.2, 3), outer(half, 2), -1, 5.0, "edge", -0.4, 1.2, "dark")
	m.flat("fixed", f"{name}.glass", f, outer(half + 0.4, 2), 0.0, "screen")
	m.screens[name] = [f.at(x * half, y * half, 0.1) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	top = f.moved(0, 0, 15)
	for k in range(5):      # the tabs that hold its lower lip, and the ledge under them
		m.solid("fixed", f"{name}.tab.{k}", f, kit.rounded([(6, -5), (4, 5), (-4, 5), (-6, -5)], 2) + [(k - 2) * 29, -CASED - 3], 4, 17, "case", 1.2, foot=True)
	for u, v in ((-1, 1), (1, 1), (1, -1), (-1, -1)):
		m.screw("fixed", f"{name}.screw.{u}.{v}", top, u * (CASED - 6), v * (CASED - 6), 2.4, "steel", 0.5)
	m.box("fixed", f"{name}.shelf", (SIDE[0] + 6, side * SIDE[1], SIDE[2] - CASED - 11), (20, CASED + 4, 2.5), "case", bevel=1)


def surround(m):
	# The wall the side displays stand in, the footwells' roofs behind it, and the plates between the unit and each display
	for side, word in SIDES:
		q = lambda *rows, side=side: [(s, side * y, z) for s, y, z in rows]
		quad(m, f"front.wall.{word}", q((3262, 60, 826), (3262, 60, ceiling(3262, 60)), (3262, 170, ceiling(3262, 170)), (3262, 330, ceiling(3262, 330)), (3262, 330, 826)), "case", (3900, side * 180, 1000))
		quad(m, f"front.roof.{word}", q((3300, 60, 828), (3262, 236, 828), (2700, 200, 640), (2700, 60, 640)), "dark", (3200, side * 150, 0))
		quad(m, f"front.roof.lip.{word}", q((3300, 62, 828), (3300, 236, 828), (3262, 236, 829), (3262, 62, 829)), "case", (3280, side * 150, 1500))
		quad(m, f"front.roof.edge.{word}", q((3300, 62, 828), (3300, 236, 828), (3299, 236, 818), (3299, 62, 818)), "case", (3900, side * 150, 900))
		# a housing plate with two small squares of mesh, running down to the footwell; the long flank beside the pedestal
		upper = kit.Face((3331, side * 83, 930), unit((-0.62 * side, 0.78, 0)) * side, (0, 0, 1))
		upper = upper if upper.normal[0] > 0 else kit.Face(upper.middle, -upper.across, upper.up)
		m.solid("fixed", f"front.plate.{word}", upper, kit.rounded([(30, -96), (30, 70), (22, 84), (-22, 84), (-30, 70), (-30, -96)], 3), -4, 2.0, "case", 0.8, foot=True)
		for i, v in enumerate((48, -36)):
			mesh_(m, f"front.mesh.{word}.{i}", upper.moved(0, v, 2.0), 24, 24)
		for u, v in ((-22, 74), (22, 74), (-24, 4), (24, 4), (-24, -88), (24, -88)):
			m.screw("fixed", f"front.plate.screw.{word}.{u}.{v}", upper.moved(0, 0, 2.0), u, v, 2.8)
		quad(m, f"front.plate.side.{word}", q((3314, 104, 830), (3314, 104, 1012), (3262, 104, 1012), (3262, 104, 830)), "case", (3300, side * 400, 930))
		quad(m, f"front.shoulder.{word}", q((3352, 64, 834), (3312, 104, 834), (3262, 104, 700), (3380, 66, 690)), "case", (3800, side * 300, 700))
		quad(m, f"front.flank.{word}", q((3380, 66, 690), (3262, 104, 700), (3215, 72, 330), (3392, 64, 330)), "case", (3500, side * 500, 500))
		quad(m, f"front.flank.inner.{word}", q((3380, 64, 690), (3262, 102, 700), (3215, 70, 330), (3392, 62, 330)), "case", (3300, side * -500, 500))
		quad(m, f"front.flank.edge.{word}", q((3380, 64, 690), (3380, 66, 690), (3392, 64, 330), (3392, 62, 330)), "case", (3900, side * 65, 500))
		quad(m, f"front.flank.fore.{word}", q((3312, 104, 834), (3262, 104, 700), (3215, 72, 330), (2860, 66, 240), (2860, 96, 700)), "case", (3000, side * 500, 500))
		for i, t in enumerate(np.linspace(0.06, 0.94, 6)):
			p = np.array([3272, side * 100, 690]) * (1 - t) + np.array([3232, side * 71, 345]) * t
			m.screw("fixed", f"front.flank.screw.{word}.{i}", kit.Face(p, unit((-0.95 * side, 0.3, 0)) * side, (0, 0, 1)) if side > 0 else kit.Face(p, unit((0.95, 0.3, 0)), (0, 0, 1)), 0, 0, 3.0)
		lead = [(3322, side * 96, 836), (3332, side * 96, 780), (3322, side * 104, 690), (3330, side * 92, 560), (3352, side * 82, 450), (3400, side * 74, 392)]      # the braided lead that hangs down it
		m.tube("fixed", f"front.lead.{word}", smooth(np.array(lead, float), 34, closed=False), 5.0, "webbing", columns=10)


def mesh_(m, name, face, wide, tall, pitch=3.4):
	m.solid("fixed", name, face, kit.rectangle(wide, tall, 2), -0.5, 0.8, "black", 0.3)
	for i in range(int(wide // pitch) - 1):
		for j in range(int(tall // pitch) - 1):
			m.flat("fixed", f"{name}.{i}.{j}", face.moved((i - (wide // pitch - 2) / 2) * pitch, (j - (tall // pitch - 2) / 2) * pitch), kit.circle(1.1, 6), 0.9, "dark")


def pedestal(m):
	# Between the pilot's shins: a box with a rounded grille in its rear face, dark pads at its corners
	face = aft((3410, 0, 520), (0.985, 0, 0.17))
	m.solid("fixed", "pedestal", face, kit.rounded([(62, -200), (62, 176), (-62, 176), (-62, -200)], 6), -150, 0, "case", 2.5, middle=(0, 0))
	g = face.moved(0, 92)
	m.solid("fixed", "pedestal.plate", g, kit.rounded([(44, -46), (44, 30), (30, 46), (-30, 46), (-44, 30), (-44, -46)], 8), -0.5, 2.5, "case", 1.0)
	for i in range(9):
		for j in range(9):
			u, v = (i - 4) * 7.4, (j - 4) * 7.4
			if abs(u) + abs(v) < 50:
				m.flat("fixed", f"pedestal.hole.{i}.{j}", g.moved(u, v), kit.circle(2.6, 8), 2.6, "dark")
	for u, v in ((-54, 168), (54, 168), (-54, 40), (54, 40), (-54, -80), (54, -80), (-54, -190), (54, -190), (-38, 52), (38, 52)):
		m.screw("fixed", f"pedestal.screw.{u}.{v}", face, u, v, 3.0)
	for side, word in SIDES:
		m.solid("fixed", f"pedestal.pad.{word}", face, kit.rectangle(26, 60, 4) + [side * 42, -30], -0.5, 5, "webbing", 1.5)


def build(m):
	coaming(m)
	lights(m)
	middle(m)
	head_up(m)
	for side, word in SIDES:
		display(m, side, word)
	surround(m)
	pedestal(m)
