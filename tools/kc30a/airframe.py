# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The KC-30A's outer shape as functions, in the working frame: millimetres, s
# aft from the nose, y to port, z up from the middle of the constant fuselage
# section (claude/plans/air-kc30a.md, Frame). Its lines are Airbus's own
# (cad.json); what the photos add to them (pods, antennas, the wing's bend) is
# in facts.json. The shape is the one the CAD draws, parked; flex() bends the
# wing to 1 g. numpy only: build.py makes the mesh.
import json, math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
LAYOUT = FACTS["layout"]
LINES = {k: np.array(v["points"], float) for k, v in json.loads((HERE / "cad.json").read_text())["lines"].items()}
ORIGIN = 26600.0


def _moved(line, rows):
	# A line of the CAD's across the wing, (station, out), with what the photos put it further aft by at spans out
	line, rows = line[np.argsort(line[:, 1], kind="stable")], np.array(rows, float)
	y = np.unique(np.concatenate([line[:, 1], rows[(rows[:, 0] > line[0, 1]) & (rows[:, 0] < line[-1, 1]), 0]]))
	return np.stack([np.interp(y, line[:, 1], line[:, 0]) + np.interp(y, *rows.T), y], -1)


for _name, _rows in LAYOUT["surfaces"]["lines"]["value"].items():
	LINES[_name] = _moved(LINES[_name], _rows)


def metres(p):
	# Working frame to Blender's axes (x forward, y port, z up), metres
	p = np.asarray(p, float)
	return np.stack([(ORIGIN - p[..., 0]) / 1000, p[..., 1] / 1000, p[..., 2] / 1000], -1)


# How far out the wing's rings stand
SPANS = np.unique(np.concatenate([np.linspace(2350, 4200, 8), np.linspace(4200, 28400, 45), [7930, 8010, 8386, 8700, 8899, 9060, 9300, 9526], [28570, 28640, 28700, 28755, 28805]]))


def table(points):
	# A line's second coordinate read against its first, linear between points
	p = np.asarray(points, float)
	p = p[np.argsort(p[:, 0], kind="stable")]
	return lambda x: np.interp(x, p[:, 0], p[:, 1])


def ease(x, a, b):
	t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def curved(points):
	# A monotone cubic (Fritsch-Carlson) through points, held level past its ends
	p = np.asarray(points, float)
	x, y = p[:, 0], p[:, 1]
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	m = np.concatenate([[0 if len(d) > 1 and d[0] * d[1] <= 0 else d[0]], np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:]), 0), [d[-1]]])

	def at(v):
		v = np.clip(np.asarray(v, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, v, side="right") - 1, 0, len(h) - 1)
		t = (v - x[i]) / h[i]
		return (1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h[i] * m[i] + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h[i] * m[i + 1]

	return at


# --- fuselage ---------------------------------------------------------------
RADIUS = 2820.0
END = 57350.0      # the skin's end, where the exhaust's metal band begins
_nose = LINES["nose"]
_crown = LINES["crown"]
# aft of 46,177 the CAD's line follows the fin's fairings, so the photos' is taken
_aft = np.arange(46200.0, 57461, 20)
CROWN = table(np.vstack([_nose[(_nose[:, 1] >= -308) & (_nose[:, 0] < 1309)], [[1310, 732]], _crown[(_crown[:, 0] < 46178)], np.stack([_aft, curved(LAYOUT["crown"]["value"]["line"])(_aft)], -1)]))
_keel = table(np.vstack([[[0, -308]], LINES["keel_nose"], LINES["keel"], LINES["keel_aft"], LINES["tail"][LINES["tail"][:, 1] < 1935]]))
_raised = curved(LAYOUT["keel"]["value"])   # the belly over the stowed boom stands a little above the CAD's line


def KEEL(s):
	return _keel(s) + _raised(s)


_side = LINES["side"]
HALF = table(np.vstack([[[0, 0]], _side[_side[:, 1] > 0]]))
# How square the upper half of a section is (2 an ellipse), from points the CAD
# and the photos both give on the skin: the radome's joint and the flight
# deck's windows (references/research/cameras-2026-12-21), then round until the
# tail's crown flattens over the fin's root
SQUARE = curved([(0, 2.0), (700, 2.2), (1310, 2.65), (1819, 1.78), (2224, 1.76), (2623, 1.71), (3093, 1.67), (3400, 1.72), (4400, 1.95), (5400, 2.0), (6000, 2.0)] + LAYOUT["crown"]["value"]["square"])


# Abreast of the side panes the skin runs flatter than any such curve, drawn in
# by this share of its radius midway between the crown and the waist (the same corners)
FLAT = curved([(1500, 0), (1827, 0.004), (2623, 0.068), (3296, 0.064), (4300, 0.018), (5100, 0)])


def section(s, roll):
	# The fuselage alone at station s: (y, z) at a roll (radians) from up toward port
	top, bottom, half = CROWN(s), KEEL(s), HALF(s)
	middle = (top + bottom) / 2
	height = (top - bottom) / 2
	n = np.where(np.cos(roll) > 0, SQUARE(s), 2.0)
	c, d = np.cos(roll), np.sin(roll)
	y, z = half * np.sign(d) * np.abs(d) ** (2 / n), height * np.sign(c) * np.abs(c) ** (2 / n)
	turn = np.degrees(np.arctan2(np.abs(y), z))
	drawn = 1 - FLAT(s) * np.where(np.abs(turn - 62) < 30, np.cos(np.radians((turn - 62) * 3)) ** 2, 0)
	return y * drawn, middle + z * drawn


# The wing root's fairing, as how far it stands out from the fuselage's circle.
# Two sections, (angle from down as a share of its edge's, bulge): the front one
# at 17,523 and the greatest at 26,240, whose stretch hidden by the wing in the
# front view is faired through the plan's width
def _bulge(points):
	p = np.asarray(points, float)
	angle = np.arctan2(p[:, 0], -p[:, 1])
	edge = angle[-1]
	return table(np.stack([angle / edge, np.hypot(p[:, 0], p[:, 1]) - RADIUS], -1))


_front = _bulge(np.vstack([[[0, -2939]], LINES["fairing_section_front"]]))
_most = _bulge(np.vstack([[[0, -3247]], LINES["fairing_section"], [[3225, -1900], [3254, -1550], [3215, -1150], [3110, -800]], LINES["fairing_shoulder"][::-1]]))
_edge_front = LINES["fairing_front"]
_upper = _edge_front[np.argmin(_edge_front[:, 0]) :]
_aft = LINES["fairing_aft"]
_lower = _aft[np.argmax(_aft[:, 0]) :]
# the fairing's upper edge on the fuselage's side, hidden above the wing between the two lines
EDGE = table(np.vstack([_upper, _lower[::-1]]))
BOTTOM = table(np.vstack([[[16666, -2820]], _edge_front[(_edge_front[:, 1] < -2820)], LINES["fairing_bottom"], _aft[_aft[:, 1] < -2820], [[34280, -2820]]]))
WIDTH = table(LINES["fairing_side"])
FAIRING = (float(_edge_front[:, 0].min()), float(_aft[:, 0].max()))


def bulge(s, down):
	# How far the fairing stands out of the circle at station s, `down` radians
	# from straight down, either side
	s, down = np.broadcast_arrays(np.asarray(s, float), np.abs(np.asarray(down, float)))
	edge = np.arccos(np.clip(-EDGE(s) / RADIUS, -1, 1))
	share = down / np.maximum(edge, 1e-6)
	grown = np.clip((-BOTTOM(s) - 2939) / (3247 - 2939), 0, 1)
	fore = _front(share) * ease(s, FAIRING[0], 17523) * (1 - grown) + _most(share) * grown
	tail = _most(share) * (1 - ease(s, 31000, FAIRING[1]))   # its corner aft draws in to nothing at the fairing's end
	blend = ease(s, 25000, 28000)
	out = fore * (1 - blend) + tail * blend
	return np.where((share < 1) & (s > FAIRING[0]) & (s < FAIRING[1]), np.maximum(out, 0), 0)


def widening(s, down):
	# How far sideways the fairing goes for each time over its greatest section
	# stands out, none under it
	share = np.abs(down) / np.maximum(np.arccos(np.clip(-EDGE(s) / RADIUS, -1, 1)), 1e-6)
	return np.where((share < 1) & (s > FAIRING[0]) & (s < FAIRING[1]), _most(share) * ease(share, 0.42, 0.8), 0)


def _sides():
	# The share at each station that brings the fairing to the plan view's width
	stations, down = np.linspace(19700, 32600, 87), np.linspace(0.6, 1.7, 160)
	out = []
	for s in stations:
		low, high = -1.0, 3.0
		for _ in range(30):
			middle = (low + high) / 2
			wide = ((RADIUS + bulge(s, down)) * np.sin(down) + (middle - 1) * widening(s, down)).max()
			low, high = (middle, high) if wide < WIDTH(s) else (low, middle)
		out.append((s, (low + high) / 2))
	return np.array([[16000, 1.0], [19000, 1.0], *out, [34000, out[-1][1]]])


SIDE = table(_sides())


def fuselage(s, roll):
	# The skin, fairing and all: (..., 3)
	s, roll = np.broadcast_arrays(np.asarray(s, float), np.asarray(roll, float))
	y, z = section(s, roll)
	down = np.arctan2(np.abs(y), -z)
	r = np.hypot(y, z)
	inside = (s > FAIRING[0]) & (s < FAIRING[1])
	grown = np.where(inside, bulge(s, down), 0)
	k = np.where(r > 0, (r + grown) / np.maximum(r, 1e-9), 1)
	y, z = y * k, z * k
	y = y + np.sign(y) * (SIDE(s) - 1) * widening(s, down)
	level = np.minimum(EDGE(s), -1500)
	z = np.where(inside, z + (BOTTOM(s) - LOWEST(s)) * ease((level - z) / (level - LOWEST(s)), 0, 1), z)
	flat = np.where(inside, 1 - ease(np.abs(y), 300, 1750), 0) * (z < level)   # between its corners the belly runs level, as in the greatest section
	return np.stack([s, y, z + MIDDLE(s) * flat], -1)


def _belly():
	# Each station's lowest point before it is laid on the side view's bottom
	# line, and how far its middle then goes to stand over that line by no more
	# than the greatest section's 14 mm
	global LOWEST, MIDDLE
	LOWEST, MIDDLE, roll = BOTTOM, lambda s: 0.0, np.radians(np.linspace(60, 180, 721))
	stations = np.linspace(FAIRING[0] + 1, FAIRING[1] - 1, 360)
	drawn = lambda: [fuselage(np.full(roll.shape, s), roll)[:, 2] for s in stations]
	LOWEST = table([(s, z.min()) for s, z in zip(stations, drawn())])
	MIDDLE = table([(s, min(float(BOTTOM(s)) + 14 - z[-1], 0)) for s, z in zip(stations, drawn())])


_belly()


# --- wing -------------------------------------------------------------------
def _aerofoil():
	# The winglet's: NASA SC(2)-0714 (references/sections), its trailing edge drawn to a point
	# on the chord: (x, upper), (x, lower), shares of the chord
	rows = np.array([[float(v) for v in r.split()] for r in (HERE / "aerofoil.txt").read_text().splitlines() if r and r[0] != "#"])
	return rows


_foil = _aerofoil()
UPPER, LOWER = table(_foil[:, [0, 1]]), table(_foil[:, [0, 2]])
_lead, _trail = LINES["wing_leading"], LINES["wing_trailing"]
TIP = 28839.0
_cad_fore = table(np.vstack([[[2300, _lead[0, 0] - 300]], _lead[_lead[:, 1] < 28840][:, ::-1], [[TIP, 35860]]]))
_wings = {k: v["value"] for k, v in LAYOUT["wing"].items()}
_cad_aft, _further = table(np.vstack([[[2300, 30130]], _trail[_trail[:, 1] <= TIP][:, ::-1]])), curved(_wings["trailing"]["aft"])


def WING_AFT(y):
	# The trailing edge: the CAD's plan line, and how much further aft the photos have the flaps' edge
	return _cad_aft(y) + _further(y)


_edge = LINES["wing_side_lower"]
_edge_out = np.interp(_edge[:, 0], _lead[_lead[:, 1] > 3700][:, 0], _lead[_lead[:, 1] > 3700][:, 1])
_cad_fore_height = table(np.vstack([[[2300, -1090], [2900, -1065]], np.stack([_edge_out, _edge[:, 1]], -1)[_edge_out > 3750]]))
AFT_HEIGHT = curved(_wings["trailing"]["height"])
_section = {k: np.array(v, float) for k, v in _wings["section"].items()}


def _spread(rows):
	# Each column run smoothly through the section's span stations
	runs = [curved(np.stack([_section["stations"], column], -1)) for column in rows.T]
	return lambda y: np.stack([run(y) for run in runs], -1)


_weights, _nose_moved = {side: _spread(_section[k]) for side, k in ((1, "upper"), (-1, "lower"))}, _spread(_section["nose"])


def straight(y):
	# The leading edge run straight to the tip: the CAD's plan line and height, and how far the photos have the nose from them
	return np.stack([_cad_fore(y), _cad_fore_height(y)], -1) + _nose_moved(y)


# The winglet: its edges run straight from the wing's tip to its own
WINGLET = {"root": ((36302, 28896, 1442), (38349, 28839, 1386)), "tip": ((38265, 30126, 2780), (39008, 30124, 2742))}


def _bend():
	# Past the last slat the leading edge turns aft to the winglet's foot, round the tip's glazed nose: (out, station, height)
	bend = {k: np.array(v, float) for k, v in _wings["bend"].items()}
	foot = np.array(WINGLET["root"][0], float)[[1, 0, 2]]
	start = np.array([bend["from"], *straight(bend["from"])])
	t = np.linspace(0, 1, 33)[:, None]
	return (1 - t) ** 2 * start + 2 * t * (1 - t) * bend["corner"] + t**2 * foot


BEND = _bend()


def _nose(y, k):
	y = np.asarray(y, float)
	return np.where(y > BEND[0, 0], np.interp(y, BEND[:, 0], BEND[:, k + 1]), straight(y)[..., k])


def WING_FORE(y):
	return _nose(y, 0)


def FORE_HEIGHT(y):
	return _nose(y, 1)


def profile(y, x, side):
	# How far a side stands off the chord at share x of it, as a share of the
	# chord: a round nose, a straight tail, and eight weighed terms between
	y, x = np.broadcast_arrays(np.asarray(y, float), np.clip(np.asarray(x, float), 0, 1))
	weights = _weights[side](y)
	degree = weights.shape[-1] - 1
	terms = np.stack([math.comb(degree, i) * x**i * (1 - x) ** (degree - i) for i in range(degree + 1)], -1)
	return np.sqrt(x) * (1 - x) * (weights * terms).sum(-1)


def aerofoil(x, side):
	# The winglet's height at share x of its chord, on its upper (1) or lower (-1) side
	return np.where(np.asarray(side) > 0, UPPER(x), LOWER(x))


def wing(y, x, side):
	# A point of the port wing: span, share of the chord, upper or lower side
	y, x, side = np.broadcast_arrays(*(np.asarray(v, float) for v in (y, x, side)))
	fore, aft = WING_FORE(y), WING_AFT(y)
	z0, z1 = FORE_HEIGHT(y), AFT_HEIGHT(y)
	off = np.where(side > 0, profile(y, x, 1), -profile(y, x, -1))
	return np.stack([fore + (aft - fore) * x, y, z0 + (z1 - z0) * x + (aft - fore) * off], -1)


def winglet(u, x, side):
	# u from the root (0) to the tip (1)
	u, x, side = np.broadcast_arrays(*(np.asarray(v, float) for v in (u, x, side)))
	(a, b), (c, d) = (tuple(np.array(p, float) for p in WINGLET[k]) for k in ("root", "tip"))
	fore, aft = a + (c - a) * u[..., None], b + (d - b) * u[..., None]
	chord = np.linalg.norm(aft - fore, axis=-1)
	rise = (c + d - a - b) / 2 * [0, 1, 1]
	normal = np.array([0, -rise[2], rise[1]]) / np.linalg.norm(rise)   # up and inboard
	thick = (0.72 + (0.62 - 0.72) * u) * chord * aerofoil(x, side)
	return fore + (aft - fore) * x[..., None] + normal * thick[..., None]


# From the CAD's parked shape to 1 g the wing rises as a power of the distance
# out and twists nose down about 0.4 of its chord, so the pods it carries point
# their noses down with it (facts layout.flex)
_flex = {k: float(v["value"]) for k, v in LAYOUT["flex"].items()}
AXIS = 0.4   # the axis's place, as a share of the chord


def flex(p, share=1.0):
	# Points of the wing, and of what it carries, moved from the parked shape to `share` of the 1 g one
	p = np.array(p, float)
	out = np.abs(p[..., 1])
	span = np.clip(out, 2300, TIP)
	fore, height = np.moveaxis(straight(span), -1, 0)
	axis = fore + AXIS * (WING_AFT(span) - fore)
	middle = (height + AFT_HEIGHT(span)) / 2
	t = np.clip((out - 2800) / 26200, 0, None)
	twist = _flex["twist"] / 1000 * t ** _flex["twist_power"]
	slope = _flex["rise"] * _flex["power"] / 26200 * t ** (_flex["power"] - 1)
	s, z = p[..., 0].copy(), p[..., 2].copy()
	p[..., 2] += share * (_flex["rise"] * t ** _flex["power"] + twist * (s - axis))
	# what stands above or hangs below the wing leans with its slope and twist
	p[..., 0] -= share * twist * (z - middle)
	p[..., 1] -= np.sign(p[..., 1]) * share * slope * (z - middle)
	# and the winglet's tip leans on forward of that
	foot, tip = (np.mean([q[2] for q in WINGLET[k]]) for k in ("root", "tip"))
	p[..., 0] -= share * _flex["lean"] * np.clip((z - foot) / (tip - foot), 0, 1.05) * (out > WINGLET["root"][1][1])
	return p


# --- tail -------------------------------------------------------------------
def symmetric(x):
	# The four digit section's thickness, half of it, as a share of its own greatest
	x = np.asarray(x, float)
	return 10 * (0.2969 * np.sqrt(x) - 0.126 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)


_tail_fore, _tail_aft = LINES["tailplane_leading"], LINES["tailplane_trailing"]
TAILPLANE_FORE = table(np.vstack([[[300, 49920]], _tail_fore[:, ::-1]]))
TAILPLANE_AFT = table(np.vstack([[[300, 55197]], _tail_aft[:, ::-1]]))
_tail_over = table(np.vstack([[[300, 1697]], LINES["tailplane_front_upper"]]))
_tail_under = table(np.vstack([[[300, 1239]], LINES["tailplane_front_lower"]]))
TAILPLANE_TIP, _TIP_DRAWN = FACTS["tailplane"]["span"]["value"] * 500, 9641.0   # the manual's, and the CAD's, 59 mm short of it


TAIL_SECTION = LAYOUT["tailplane"]["section"]["value"]   # which pushes down: its edges stand up from its middle


def tail_drawn(y):
	# Where along the CAD's tailplane a distance out on ours lies
	return 300 + (np.asarray(y, float) - 300) * (_TIP_DRAWN - 300) / (TAILPLANE_TIP - 300)


def tailplane(y, x, side):
	y, x, side = np.broadcast_arrays(*(np.asarray(v, float) for v in (y, x, side)))
	at = tail_drawn(y)
	fore, aft = TAILPLANE_FORE(at), TAILPLANE_AFT(at)
	high, low = _tail_over(at), _tail_under(at)
	middle = (high + low) / 2 + TAIL_SECTION["lift"] - TAIL_SECTION["bow"] * (aft - fore) * 4 * x * (1 - x)
	return np.stack([fore + (aft - fore) * x, y, middle + side * (high - low) / 2 * TAIL_SECTION["thick"] * symmetric(x)], -1)


_fin = LINES["fin"]
FIN_DROP = curved(LAYOUT["fin"]["drop"]["value"])   # how far the fin stands under the CAD's, by station
_fin_fore = np.vstack([[[2300, 44900]], _fin[:-1][:, ::-1]])
FIN_FORE = table(np.stack([_fin_fore[:, 0] - FIN_DROP(_fin_fore[:, 1]), _fin_fore[:, 1]], -1))
_DROPPED = float(FIN_DROP(58000))
FIN_AFT = lambda z: 55669.2 + (np.asarray(z, float) + _DROPPED - 2716.8) * (58826.4 - 55669.2) / (11620.9 - 2716.8)
FIN_TIP = 11621.0 - _DROPPED
_slope = (55513 - 49125) / (11400 - 4887)
_fin_front = LINES["fin_front"]
_fin_half = table(np.vstack([[[2300, 500]], _fin_front[:, ::-1]]))
_strake = table(np.stack([(LINES["fin_section"][:, 0] - 46779) / (49882 - 46779) , LINES["fin_section"][:, 1] / 448], -1))


_root = curved(LAYOUT["fin"]["nose"]["value"])


def fin_straight(z):
	# The fin's straight leading edge
	s = 49125 + (np.asarray(z, float) - 4887) * _slope
	return s + FIN_DROP(s) * _slope


def fin_half(s, z):
	# The fin's half thickness at a station and height: the section behind its
	# own straight leading edge, its front drawn out to the dorsal strake's
	s, z = np.broadcast_arrays(np.asarray(s, float), np.asarray(z, float))
	straight = fin_straight(z)
	aft = FIN_AFT(z)
	low = 1 - ease(z, 2850, 3500)   # its nose runs sharper toward the root
	widest = straight + 0.3 * (aft - straight)
	fore = np.minimum(FIN_FORE(z), widest - 1)
	u = np.clip((s - fore) / (widest - fore), 0, 1)
	drawn = np.clip((straight - fore) / 2500, 0, 1)
	front = symmetric(0.3 * u) * (1 - drawn) + np.interp(u, [0, 1], [0, 1]) * 0 + _strake(u) * drawn
	front = front * (1 - low) + _root(u) * low
	back = symmetric(np.clip(0.3 + 0.7 * (s - widest) / (aft - widest), 0.3, 1))
	return _fin_half(z + FIN_DROP(s)) * np.where(s < widest, front, back)


def fin(z, x, side):
	z, x, side = np.broadcast_arrays(*(np.asarray(v, float) for v in (z, x, side)))
	fore, aft = FIN_FORE(z), FIN_AFT(z)
	s = fore + (aft - fore) * x
	return np.stack([s, side * fin_half(s, z), z], -1)


# --- engine -----------------------------------------------------------------
ENGINE = {"y": float(LAYOUT["engine"]["side"]["value"]), "z": -2600.0}
_cowl = LAYOUT["engine"]["cowl"]["value"]
_over, _beneath = (curved(np.array(_cowl[k], float)) for k in ("top", "bottom"))
_COWL_LONG, _COWL_RAKE = float(_cowl["top"][-1][0]), float(_cowl["bottom"][0][0])


def nacelle(u, roll):
	# The cowl's outside, u from its raked lip (0) to the fan's nozzle (1), roll from up toward port
	u, roll = np.broadcast_arrays(np.asarray(u, float), np.asarray(roll, float))
	c, d = np.cos(roll), np.sin(roll)
	high, low = u * _COWL_LONG, _COWL_RAKE + u * (_COWL_LONG - _COWL_RAKE)
	up, down = _over(high), _beneath(low)
	r = 1 / np.sqrt((d / (_cowl["wide"] * (up + down) / 2)) ** 2 + (c / np.where(c > 0, up, down)) ** 2)
	return np.stack([_cowl["front"] + (high + low) / 2 + (high - low) / 2 * c, ENGINE["y"] + r * d, ENGINE["z"] + r * c], -1)


def cowl_crown(s):
	# The cowl's top line at a station
	return ENGINE["z"] + _over(np.clip(np.asarray(s, float) - _cowl["front"], 0, _COWL_LONG))


def cowl_top(s, off):
	# The cowl's upper side at a station, `off` from its middle
	a = np.clip(np.asarray(s, float) - _cowl["front"], 0, _COWL_LONG)
	up, down = _over(a), _beneath(a)
	return ENGINE["z"] + up * np.sqrt(1 - (off / (_cowl["wide"] * (up + down) / 2)) ** 2)


PYLON = ENGINE["y"] + 20   # the pylon's own middle
_pylon = LAYOUT["engine"]["nose"]["value"]
_over_cowl, _pylon_half, _cad_pylon = curved(_pylon["crest"][:-1]), curved(_pylon["half"]), table(LINES["pylon_top"])
_ramp, _wing = np.array(_pylon["crest"][-2:], float).T, float(_pylon["crest"][-1][0])


def pylon(s):
	# The pylon's crest at stations, where its round top comes down to its sides,
	# and half its breadth: over the cowl the photos', a straight ramp up to the
	# wing, then the CAD's, sunk into it
	s = np.asarray(s, float)
	joined = _cad_pylon(s) + (_ramp[1][1] - _cad_pylon(_wing)) * (1 - ease(s, _wing, _wing + 300)) + 120 * ease(s, _wing + 100, _wing + 500)
	crest = np.where(s <= _ramp[0][0], _over_cowl(s), np.where(s <= _wing, np.interp(s, *_ramp), joined))
	low = cowl_crown(s) - 60
	low = np.minimum(low + (crest - 210 - low) * ease(s, 21600, 23100), crest - 1)
	return crest, low, np.maximum(_pylon_half(s) * (1 - 0.8 * ease(s, 25500, 29130)), 2)


def pylon_out(s, z):
	# How far out of its middle the pylon's skin stands at a height
	crest, low, half = pylon(s)
	return half * (1 - np.clip((z - low) / (crest - low), 0, 1) ** _pylon["power"]) ** (1 / _pylon["power"])


# --- flap track fairings ----------------------------------------------------
TRACKS = {1: 7460.0, 2: 10880.0, 3: 14210.0, 4: 17650.0}


def under(y, s):
	# The wing's lower surface at a span and station
	x = np.clip((np.asarray(s, float) - WING_FORE(y)) / (WING_AFT(y) - WING_FORE(y)), 0, 1)
	return wing(y, x, -1)[..., 2]


def seated(number):
	# Where a fairing meets the wing's underside: stations, and half its width there
	line, spec, y = track(number), LAYOUT["tracks"]["value"], TRACKS[number]
	first, last, edge, top = line[0, 0], line[-1, 0], float(WING_AFT(y)), spec[str(number)]["top"]
	s = np.linspace(first, edge, 40)
	half = girth(s, first, last)
	return s, half + (top - half) * ease(s, edge - 900, edge)


def girth(s, first, last):
	# Half a fairing's width along it: full from a third of its length, drawn in to its narrow end
	spec = LAYOUT["tracks"]["value"]
	full = 185 * np.sqrt(np.clip(1 - (1 - np.clip((s - first) / (0.35 * (last - first)), 0, 1)) ** 2, 0, 1))
	stern = np.clip((last - s) / spec["stern"], 0, 1)
	return np.minimum(full, spec["end"] + (185 - spec["end"]) * (1 - (1 - stern) ** 2))


def track(number):
	# A fairing's keel line, fore to aft: (s, z), its aft part drawn out to
	# where the tanker's ends and eased to that end's own height
	spec = LAYOUT["tracks"]["value"][str(number)]
	p = LINES[f"track_side_{number}"]
	low = p[np.argmin(p[:, 0]) :] if number > 2 else p
	low = low[np.argsort(low[:, 0], kind="stable")].copy()
	end, foot = spec["at"], spec["middle"] - spec["half"]
	if "keel" in spec:   # its own, measured
		own = np.array([*spec["keel"], [end, foot]], float)
		return np.vstack([low[low[:, 0] < own[0, 0] - 60], own])
	deep = low[np.argmin(low[:, 1]), 0]
	aft = low[:, 0] > deep
	u = (low[aft, 0] - deep) / (low[-1, 0] - deep)
	low[aft] = np.stack([deep + u * (end - deep), low[aft, 1] + (foot - low[-1, 1]) * u**2], -1)
	return low
