# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The landing gear's wells: openings cut in the finished skin, the doors made of
# what was cut out, and what is inside. Places are in the measuring frame
# (frame.py), metres; `side` is 1 to starboard, -1 to port.
import math

import numpy as np

import mesh
from airframe import BOOM_OUT, curved, edge, nacelle
from mesh import Part
from shapes import Maker, turning

ORIGIN = 13.46
SIDE = curved([(s, max(edge(s)[0] - 0.012, float(BOOM_OUT(s)) + 0.012)) for s in np.arange(11.0, 13.01, 0.1)])      # how far out the skin's underside goes, by station
CRACK = 0.0025      # the gap round a door, and half the one between two
LIP = 0.02      # how far down an opening's walls the skin's paint runs, so that a shut door's crack shows none of the well's


def back(p):
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], p[..., 2], -p[..., 1]], -1)


def metres(p):
	p = np.asarray(p, float)
	return np.stack([ORIGIN - p[..., 0], -p[..., 2], p[..., 1]], -1)


def flank(s, h):
	# How far out the nacelle's own side stands at a place
	ring = nacelle(s, np.linspace(math.pi * 0.03, math.pi * 0.97, 721))
	ring = ring[ring[:, 0] > 1.35]
	order = np.argsort(ring[:, 1])
	return float(np.interp(h, ring[order, 1], ring[order, 0]))


def cut(skin, pick, fields):
	# What of a skin lies below zero in every field (of the measuring frame), and the rest
	own = np.array([f in ("skin", "metal") for f in skin.finishes])      # not what lies inside it
	some, rest = mesh.chosen(skin, lambda middle, normal: pick(back(middle)) & own)
	outside = [rest]
	for field in fields:
		some, out = mesh.clip(some, lambda v: field(back(v)))
		outside.append(out)
	return some, mesh.joining(*outside)


def leaf(panel, fields, name, depth, inside="well"):
	# A door: its part of a panel, drawn in by the crack all round, given its thickness; its edges in the skin's paint
	for field in fields:
		panel = mesh.clip(panel, lambda v: field(back(v)) + CRACK)[0]
	return mesh.thick(mesh.stitched(panel), name, depth, inside, "skin")


def lined(part, panel, name, top, finish, between=None, seen=-1):
	# The well over an opening: walls up from its edge to `top` (a place for each
	# edge point) and the roof across, seen from below, or with `seen` 1 from above
	points = np.array(panel.vertices)
	chains = sorted(mesh.rims(panel), key=lambda c: -len(c[0]))
	chain = points[chains[0][0]]
	q = back(chain)
	roof = metres(np.array([top(p) for p in q]))
	well = Part()
	middle = metres([q[:, 0].mean(), (q[:, 1].mean() + back(roof)[:, 1].mean()) / 2, q[:, 2].mean()])
	fore = [min(p, n, key=lambda e: (round(float(e[0]), 5), round(abs(float(e[2])), 5))) for p, n in zip(q, np.roll(q, -1, 0))]      # each wall face goes by its forward end, so that both sides come out alike whichever way their edge runs
	fore = [f + [0.0015 * (max(p[0], n[0]) - f[0] > 0.003), 0, 0] for f, p, n in zip(fore, q, np.roll(q, -1, 0))]      # just past it: one that starts in a corner is of the wall it runs along, not the one across
	half = roof if between is None else metres(np.array([between(a, b) for a, b in zip(q, back(roof))]))
	low = chain + (half - chain) * np.minimum(LIP / np.maximum(np.linalg.norm(half - chain, axis=1), 1e-6), 0.5)[:, None]
	mesh.walls(well, f"{name}.wall.edge", chain, True, low, "skin", middle)
	if between is None:
		mesh.walls(well, f"{name}.wall", low, True, roof, lambda i, j: finish(fore[j]), middle)
	else:      # in two rows, meeting where `between` says for each edge point and its top; the finish is asked of each row
		mesh.walls(well, f"{name}.wall", low, True, half, lambda i, j: finish(fore[j], 0), middle)
		mesh.walls(well, f"{name}.wall.high", half, True, roof, lambda i, j: finish(fore[j], 1), middle)
	high = {tuple(np.round(p, 6)) for p in roof}
	mesh.bridge(well, f"{name}.roof", lambda v: np.array([tuple(np.round(p, 6)) in high for p in v]), [-1, 0, 0], [0, 1, 0], "bay", [0, 0, seen])
	v = np.array(well.vertices)
	well.finishes = [finish(back(v[f].mean(0))) if island.startswith(f"{name}.roof") else w for f, w, island in zip(well.faces, well.finishes, well.islands)]
	part.__dict__.update(mesh.joining(part, well).__dict__)


def rounded_run(points, count=6):
	# A hose's run through its points, rounded (Catmull-Rom)
	p = np.array(points, float)
	p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	t = np.linspace(0, 1, count, endpoint=False)[:, None]
	out = [0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3) for a, b, c, d in zip(p, p[1:], p[2:], p[3:])]
	return np.vstack([*out, p[-2:-1]])


def rib(make, name, line, inward, width, height, finish):
	# A stiffener standing on a surface along a line, its foot a little into it
	p, n = np.asarray(line, float), np.asarray(inward, float)
	run = np.gradient(p, axis=0)
	run /= np.linalg.norm(run, axis=1)[:, None]
	wide = np.cross(n, run)
	wide /= np.linalg.norm(wide, axis=1)[:, None]
	make.rings(name, np.stack([p - wide * width / 2 - n * 0.004, p - wide * width / 2 + n * height, p + wide * width / 2 + n * height, p + wide * width / 2 - n * 0.004], 1), finish, smooth=False)


def inner(panel, s, low, high, side, depth, count=14):
	# The line a door's inside follows at a station between two heights or sides:
	# places and the way in, read off the panel's faces cut at that station
	v = back(np.array(panel.vertices)) * [1, 1, side]
	found = []
	for f in panel.faces:
		p = v[f]
		d = p[:, 0] - s
		if d.min() > 0 or d.max() < 0:
			continue
		normal = np.cross(p[1] - p[0], p[2] - p[0])
		normal /= max(np.linalg.norm(normal), 1e-12)
		for a, b, x, y in zip(p, np.roll(p, -1, 0), d, np.roll(d, -1)):
			if x * y < 0:
				found.append((*(a + (b - a) * x / (x - y)), *normal))
	found = np.array(found)
	found = found[np.argsort(found[:, 2])]
	found = found[(found[:, 2] > low) & (found[:, 2] < high)]
	if len(found) < 3:
		return None, None
	at = np.linspace(found[0, 2], found[-1, 2], count)
	line = np.stack([np.full(count, s), np.interp(at, found[:, 2], found[:, 1]), at], 1)
	run = np.gradient(line, axis=0)
	n = np.cross([1.0, 0, 0], run)
	n /= np.linalg.norm(n, axis=1)[:, None]
	n *= np.sign(n[:, 1:2]) + (n[:, 1:2] == 0)      # up, into the jet
	return line + n * depth, n


class Door:
	def __init__(self, part, axis, origin, angle, side):
		# angle: how far it opens, right handed in the measuring frame's own axes, as a starboard one
		self.part, self.angle, self.side = part, angle, side
		self.axis = np.asarray(axis, float) / np.linalg.norm(axis) * ([1, 1, 1] if side > 0 else [-1, -1, 1])
		self.origin = np.asarray(origin, float) * [1, 1, side]


# --- the nose wheel's ---------------------------------------------------------
NOSE = {"fore": 5.54, "aft": 8.26, "half": curved([(5.5, 0.365), (8.3, 0.315)]), "slot": 0.095, "end": 9.97, "roof": 0.37,
	"hinge": ([5.54, -0.381, 0.366], [8.26, -0.285, 0.345]), "angle": math.radians(84)}


def nose(skin):
	# (the skin with the bay and the brace's slot cut, {node: Door}, the slot's own panel)
	n = NOSE
	below = lambda q: (q[:, 1] < -0.1) & (np.abs(q[:, 2]) < 0.75) & (q[:, 0] > n["fore"] - 0.3) & (q[:, 0] < n["end"] + 0.3)
	ends = [lambda q: n["fore"] - q[:, 0], lambda q: q[:, 0] - n["aft"]]
	sides = [lambda q: q[:, 2] - n["half"](q[:, 0]), lambda q: -q[:, 2] - n["half"](q[:, 0])]
	panel, skin = cut(skin, below, ends + sides)
	panel = mesh.stitched(panel)
	slot = [lambda q: n["aft"] - q[:, 0], lambda q: q[:, 0] - n["end"], lambda q: q[:, 2] - n["slot"], lambda q: -q[:, 2] - n["slot"]]
	cover, skin = cut(skin, below, slot)
	cover = mesh.stitched(cover)

	def top(p):
		s, h, z = p
		wide = float(np.interp(s, [5.5, 7.6, 7.9, 8.26], [1.0, 1.0, 1.2, 1.2]))
		return [s + (0.08 if s > n["aft"] - 0.002 else 0), n["roof"] if s < 7.9 else 0.13, z * wide]      # the aft wall leans back, for the leg's side struts

	well = Part()
	lined(well, panel, "nose.bay", top, lambda p: "bay")
	# a shallow trough for the brace, deep only about its root
	lined(well, cover, "nose.slot", lambda p: [p[0], float(np.interp(p[0], [9.18, 9.22], [-0.13, 0.03])), p[2]], lambda p: "skin" if p[0] < 9.2 else "bay")
	# the bay opens into it, for the brace to fold through
	wide = n["slot"] + 0.001
	_, well = mesh.window(well, [(-wide, -0.6), (wide, -0.6), (wide, -0.13), (-wide, -0.13)], lambda v: back(v)[:, [2, 1]], lambda m, k: (np.abs(back(m)[:, 0] - n["aft"]) < 0.05) & (np.abs(k[:, 0]) > 0.7))
	# and the slot's own sides and roof start at the leaning wall, not ahead of it
	q = back(panel.vertices)
	low = float(q[(np.abs(q[:, 0] - n["aft"]) < 0.002) & (np.abs(q[:, 2]) < 0.1), 1].mean())
	some, well = mesh.chosen(well, lambda m, k: (np.abs(k[:, 0]) < 0.7) & (np.abs(back(m)[:, 2]) < 0.1) & (back(m)[:, 1] < -0.1) & (np.abs(back(m)[:, 0] - n["aft"]) < 1.0) & (back(m)[:, 0] > n["aft"]))
	some = mesh.clip(some, lambda v: back(v)[:, 0] - n["aft"] - 0.08 * (back(v)[:, 1] - low) / (0.13 - low))[1]
	well = mesh.joining(well, some)
	skin.__dict__.update(mesh.joining(skin, mesh.stitched(well)).__dict__)
	doors = {}
	for name, side in (("left", -1), ("right", 1)):
		part = leaf(panel, ends + sides + [lambda q, side=side: -q[:, 2] * side], f"nose.door.{name}", 0.022)
		make = Maker(part, side)
		half = lambda s: float(n["half"](s))
		for s in (5.60, 6.05, 6.55, 7.05, 7.55, 8.18):
			line, up = inner(panel, s, 0.03, half(s) - 0.015, side, 0.022)
			rib(make, "rib", line, up, 0.028, 0.024, "well")
		for z0, z1 in ((0.03, 0.03), (half(5.6) - 0.034, half(8.18) - 0.034)):    # the long edges, the outer clear of its crack
			run = []
			for s in np.linspace(5.58, 8.21, 24):
				line, up = inner(panel, s, 0.005, 0.39, side, 0.022, 30)
				k = np.abs(line[:, 2] - (z0 + (z1 - z0) * (s - 5.58) / 2.63)).argmin()
				run.append((line[k], up[k]))
			rib(make, "edge", [r[0] for r in run], [r[1] for r in run], 0.030, 0.026, "well")
		(a, b) = (np.array(p) for p in n["hinge"])
		for s, k in ((5.58, 1), (6.78, 1), (7.84, 0.5)):      # goose necks from the hinge inside the bay round the opening's edge; the aft one's pin lies 14 mm inside the skin
			hinge = a + (b - a) * (s - a[0]) / (b[0] - a[0])
			line, up = inner(panel, s, 0.02, half(s) - 0.01, side, 0.022)
			foot = line[-4] + up[-4] * 0.03
			arc = [hinge, hinge + [0, 0.045, -0.035], (hinge + foot) / 2 + [0, 0.055, -0.02], foot + up[-4] * 0.03, foot + (line[-7] - line[-4]) * 1.0]
			make.tube("neck", arc, [0.018 * k, 0.02, 0.02, 0.018, 0.014], "well", sides=10)
			make.turned("neck.pin", hinge, [1, 0, 0], [(-0.03, 0.022 * k), (0.03, 0.022 * k)], "well", sides=12)
		line, up = inner(panel, 6.30, 0.10, 0.27, side, 0.022)
		mid, k = line[len(line) // 2], up[len(up) // 2]
		across = np.cross(k, [1, 0, 0])
		make.plate("placard", [mid + [u, 0, 0] + across * w for u, w in ((-0.09, -0.07), (0.09, -0.07), (0.09, 0.07), (-0.09, 0.07))], k * 0.006, "white")
		doors[f"gear_nose_door_{name}"] = Door(part, b - a, a, n["angle"] * -1, side)
	bay(skin)
	return skin, doors, channel(cover)


def channel(cover):
	# The brace's cover: the skin over its slot, with sides standing up from the
	# long edges, deepest at its hinge
	n = NOSE
	part = mesh.thick(cover, "brace.cover", 0.010, "strut", "strut")
	make = Maker(part)
	for z in (-1, 1):
		rows = []
		for s in np.linspace(n["aft"] + 0.02, n["end"] - 0.02, 14):
			line, _ = inner(cover, s, -0.094, 0.094, 1, 0.0, 9)
			foot = float(line[0 if z < 0 else -1][1])
			high = foot + float(np.interp(s, [n["aft"], 8.6, n["end"]], [0.07, 0.10, 0.145]))
			rows.append([[s, h, z * w] for h, w in ((foot, 0.093), (high, 0.088), (high, 0.082), (foot + 0.008, 0.086))])
		make.rings("cover.side", rows, lambda i, j: "skin" if j == 0 else "strut", smooth=False, tip="skin")
	return part


def bay(skin):
	# What stands inside the nose bay: frames across its walls and roof, pipes and boxes
	make = Maker(skin)
	roof = NOSE["roof"]
	make.block("step", [5.5625, 0.233, 0], [0.0245, 0, 0], [0, 0.141, 0], [0, 0, 0.356], "bay", 0.002)      # round the cockpit's floor, which reaches in here ahead of the stowed wheel
	for s in np.arange(5.72, 7.8, 0.29):
		w, low = float(NOSE["half"](s)), float(np.interp(s, [6.6, 7.9], [-0.36, -0.285]))      # down to just over the shut doors
		for z in (-1, 1):
			make.block("frame", [s, (roof + low) / 2, z * (w - 0.012)], [0.012, 0, 0], [0, (roof - low) / 2, 0], [0, 0, 0.014], "bay", 0.004)
		make.block("beam", [s, roof - 0.014, 0], [0.012, 0, 0], [0, 0.016, 0], [0, 0, w], "bay", 0.004)
	for z, h, r, wear in ((0.105, 0.348, 0.011, "chrome"), (0.132, 0.352, 0.008, "orange"), (-0.104, 0.347, 0.012, "chrome"), (-0.128, 0.352, 0.008, "black"), (-0.142, 0.336, 0.007, "orange")):      # between the tyres, then out to the walls
		make.tube("pipe", [[5.60, h, z], [6.35, h, z], [6.6, h, z * 2.0], [7.8, h, z * 2.0]], r, wear, sides=8)
	for s, z, w, d, t in ((6.45, 0.30, 0.10, 0.07, 0.03), (7.45, -0.30, 0.11, 0.08, 0.03), (7.35, 0.29, 0.09, 0.10, 0.035)):
		make.block("box", [s, 0.03, z], [w, 0, 0], [0, d, 0], [0, 0, t], "strut", 0.01)


# --- the main wheels' ----------------------------------------------------------
# Shut outlines from 2024-pair-below, open ones from six gear-down photos, turned
# back about hinges the photos show (references/research/doors-2026-12-22). The
# wheel's door is one piece with a flat neck, which lies in the wing's underside
# when shut and hangs from its outboard edge; the leg's hinges where the housing
# meets the wing. "trough" is the step inboard which the leg swings through
MAIN = {"fore": 11.38, "aft": 15.55, "high": -0.085, "out": 2.448, "neck": curved([(11.3, -0.13), (11.42, -0.12), (11.6, -0.03), (11.75, 0.045), (13.0, 0.045)]),
	# how far out each door's low edge lies on the shut skin, side and height together, and its side alone: the open
	# doors' corners turned back about their hinges, the leg's within 11 mm in four photos, the wheel's 25
	"low": {"wheel": curved([(11.2, 1.46), (11.5, 1.33), (12.0, 1.17), (12.4, 1.08), (12.8, 1.04)]), "leg": curved([(12.5, 1.26), (12.95, 1.26), (14.2, 1.24), (15.55, 1.256)])},
	"edge": {"wheel": curved([(11.2, 1.80), (11.74, 1.79), (12.09, 1.757), (12.43, 1.74), (12.8, 1.739)]), "leg": curved([(12.5, 1.886), (15.6, 1.89)])},
	# the red pocket the wheel lies in is an arch in the nacelle's side, its aft end leaning back from `lip` as it rises:
	# five photos. Behind it the side runs on up to a low ceiling in the skin's paint, just over the stowed leg, as far
	# as the leg's own dark bay, which starts at "sill"
	"lip": (12.06, 12.56), "arch": curved([(11.38, -0.36), (11.45, -0.39), (11.55, -0.44), (11.66, -0.55), (11.83, -0.60), (12.06, -0.60)]), "ceiling": curved([(12.5, -0.09), (12.9, -0.09), (13.4, -0.065), (13.9, -0.035)]), "bay": 13.86, "sill": -0.53,
	"lean": curved([(12.06, 0.05), (12.6, 0.11), (13.0, 0.15), (13.6, 0.15), (14.4, 0.12), (15.0, 0.05)]),      # and leans in over it, for the leg
	# the strips between the doors' low edges and the nacelle's side, which the wheel and the leg pass on their way in,
	# each with a cover: open, no photo shows them, so both turn in out of sight behind the side (tuck.py, tuck2.py), guessed
	"covers": {
		"rim": {"fore": 11.38, "aft": 12.9, "floor": curved([(11.38, -0.47), (11.6, -0.575), (11.85, -0.63), (12.05, -0.67), (12.25, -0.73), (12.5, -0.765), (12.8, -0.77)]), "high": -0.3, "hinge": ([11.40, -0.684, 1.694], [12.78, -1.003, 1.816]), "angle": 1.344},
		"trough": {"fore": 12.7, "aft": 14.68, "floor": curved([(12.7, -0.77), (13.6, -0.775), (14.7, -0.79)]), "high": -0.55, "hinge": ([12.85, -1.078, 1.994], [14.66, -0.968, 2.021]), "angle": 0.705}},
	"seam": curved([(1.05, 12.78), (1.2, 12.80), (1.35, 12.83), (1.65, 12.83), (1.85, 12.81), (1.97, 12.76), (2.06, 12.66), (2.13, 12.56), (2.2, 12.545), (2.45, 12.545)]),      # between the doors, by side and height together, down the section
	"hinge": {"wheel": ([11.46, -0.045, 2.46], [12.90, -0.045, 2.46]), "leg": ([12.60, -0.07, 2.19], [15.55, -0.07, 2.31])},
	"wheel": math.radians(87), "leg": math.radians(51)}


def main(skin, side, roof):
	# One main well; roof(s, z): how high the skin over it is
	m = MAIN
	k = [1, 1, side]
	near = lambda q: (q[:, 0] > m["fore"] - 0.3) & (q[:, 0] < m["aft"] + 0.3) & (q[:, 2] * side > 1.3) & (q[:, 2] * side < 2.6) & (q[:, 1] < 0.05) & (q[:, 1] > -1.1)
	covers, name = m["covers"], "left" if side < 0 else "right"
	seam = lambda q: q[:, 0] - m["seam"](q[:, 2] * side + q[:, 1])
	low = {which: lambda q, edge_=edge_: (edge_(q[:, 0]) - q[:, 2] * side - q[:, 1]) * 0.7071 for which, edge_ in m["low"].items()}
	fields = {"wheel": [seam, lambda q: m["fore"] - q[:, 0], low["wheel"], lambda q: q[:, 2] * side - np.minimum(m["out"], SIDE(q[:, 0])), lambda q: q[:, 1] - m["neck"](q[:, 0])],
		"leg": [lambda q: -seam(q), lambda q: q[:, 0] - m["aft"], low["leg"], lambda q: q[:, 1] - m["high"]]}
	beside = {"rim": ("wheel", seam), "trough": ("leg", lambda q: -seam(q))}
	for which, c in covers.items():
		fields[which] = [lambda q, c=c: c["fore"] - q[:, 0], beside[which][1], lambda q, w=beside[which][0]: -low[w](q), lambda q, c=c: q[:, 0] - c["aft"],
			lambda q, c=c: q[:, 1] - c["high"], lambda q, c=c: c["floor"](q[:, 0]) - q[:, 1]]
	panels = {}
	for which, edges in fields.items():
		own = [*edges]
		if which in covers:      # up to the edge the door beside it left, not a second cut along the same line
			own[2] = lambda q, w=beside[which][0]: -low[w](q) - 0.003
		panels[which], skin = cut(skin, near, own)
		panels[which] = mesh.stitched(panels[which])
	whole = mesh.stitched(mesh.joining(*panels.values()))

	def top(p):
		s, h, z = p * k
		inboard = float(np.clip((2.0 - z) / 0.1, 0, 1))
		if m["lip"][0] < s < m["bay"]:
			s = s + (float(np.interp(s, [m["lip"][0], 12.95, 14], [m["lip"][1], 12.95, 14])) - s) * inboard
			return np.array([s, max(float(m["ceiling"](s)), h + 0.02), z - float(m["lean"](s)) * inboard]) * k
		if s <= m["lip"][0]:      # room for the wheel over the intake's duct
			z = z - 0.52 * float(np.interp(s, [m["fore"], 11.6], [0, 1])) * inboard
			s = s + (float(np.interp(s, [m["fore"], m["lip"][0]], [m["fore"], m["lip"][1]])) - s) * inboard
		else:
			z = z - float(m["lean"](s)) * inboard
		z = min(z, edge(s)[0] - float(np.interp(s, [11.38, 11.45, 11.5, 11.6, 11.85], [0.48, 0.3, 0.25, 0.15, 0.02])))      # its fore outer corner leans in under the wing's root, which starts further in than the cowl below it
		z = min(z, float(BOOM_OUT(s)) + float(np.interp(s, [14.9, 15.3], [0.05, -0.04])))      # and its aft end in from the boom's side, which stands bare beside the flap
		return np.array([s, roof(s, z) - 0.012, z]) * k

	def under(s, h, z):      # an edge point the nacelle's side stands over, up to the pocket's arch
		return m["fore"] + 0.001 < s <= m["lip"][0] and h < float(m["arch"](s)) - 0.02 and z < flank(s, h) + 0.05

	def sill(p, q):      # where a wall changes from the nacelle's side to the pocket or the bay above it
		s, h, z = p * k
		if under(s, h, z) or (s <= m["fore"] + 0.001 and z < flank(s, h) + 0.015):      # with the corner
			high = float(m["arch"](s))
			return np.array([s, high, flank(s, high)]) * k
		t = min(max((m["sill"] - h) / max((q * k)[1] - h, 1e-6), 0.02), 0.98) if s > m["lip"][0] and z < 1.86 and h < m["sill"] - 0.02 else 0.5
		return p + (q - p) * t + (np.array([0, 0, float(m["lean"](s)) * t * 0.7]) * k if t != 0.5 and s > m["bay"] else 0)

	def tone(p, high=None):
		s, h, z = p * k
		if s < m["lip"][0 if high is not None and z < 1.9 else 1] + 0.004 and not (high == 0 and under(s, h, z)):
			return "well"
		return "skin" if s < m["bay"] or (high == 0 and z < 1.86) else "bay"
	lined(skin, whole, f"main.well.{name}", top, tone, sill)
	doors = {}
	for which, depth in (("wheel", 0.026), ("leg", 0.024)):
		a, b = (np.array(p) for p in m["hinge"][which])
		part = leaf(panels[which], fields[which], f"{which}.door.{name}", depth)
		make = Maker(part, side)
		lip(make, panels[which], which, side, depth)
		if which == "wheel":
			link(make)
		doors[f"gear_{which}_door_{name}"] = Door(part, b - a, a, -m[which], side)
	for which, c in covers.items():
		a, b = (np.array(p) for p in c["hinge"])
		doors[f"gear_{which}_door_{name}"] = Door(leaf(panels[which], fields[which], f"{which}.door.{name}", 0.02), b - a, a, -c["angle"], side)
	fill(skin, side, roof)
	return skin, doors


def lip(make, panel, which, side, depth):
	# The red liner standing out past a door's low edge, under the door beside it when shut, with the wheel door's
	# lobes. What the crack between the two looks onto wears the skin's paint, or it shows as a red hairline.
	m = MAIN
	first, last = (m["fore"] + 0.03, 12.74) if which == "wheel" else (12.86, m["aft"] - 0.04)
	rows = []
	for s in np.linspace(first, last, 56 if which == "wheel" else 40):
		line, up = inner(panel, s, float(m["edge"][which](s)) - 0.02, 2.3, side, depth, 24)
		if line is None:
			continue
		way = line[0] - line[2]
		way /= np.linalg.norm(way)
		reach = 0.014 if which == "leg" else 0.022 + 0.030 * math.exp(-(((s - 12.14) / 0.07) ** 4)) + 0.026 * math.exp(-(((s - 11.62) / 0.09) ** 4))
		p, n = line[0], up[0]
		off = [(q - v * depth)[1:].sum() - float(m["low"][which](s)) for q, v in zip(line[:2], up)]
		past = -off[0] * float((line[1] - p) @ way) / (off[1] - off[0])      # the door's edge, from p toward the lip's
		band = [p + way * min(past + k, reach - 0.001) + n * 0.002 for k in (0.010, -0.003)]
		rows.append([p - way * 0.07 + n * 0.002, p - way * 0.07 + n * 0.014, p + way * reach + n * 0.014, p + way * reach + n * 0.002, *band])
	make.rings("lip", np.array(rows), lambda i, j: "skin" if j == 4 else "well", smooth=False, tip="well")
	if which == "wheel":      # and a tab at its fore edge
		line, up = inner(panel, m["fore"] + 0.05, 1.8, 2.2, side, depth, 12)
		make.turned("tab", line[3] + [-0.036, 0, 0] + up[3] * 0.026, up[3], [(0, 0.075), (0.012, 0.075)], "well", sides=24)


def link(make):
	# The rod at the wheel door's fore low corner, met by 1518-below-official and 1518-below-rear-stbd
	# within 7 mm with the door open, here turned back with it
	a, angle = np.array(MAIN["hinge"]["wheel"][0]), MAIN["wheel"]
	c, d = math.cos(angle), math.sin(angle)
	shut = lambda p: np.array([p[0], a[1] + (p[1] - a[1]) * c - (p[2] - a[2]) * d, a[2] + (p[2] - a[2]) * c + (p[1] - a[1]) * d])
	top, foot = shut([11.44, -0.69, 2.735]), shut([11.43, -0.765, 2.62])
	make.tube("link", [top, foot], 0.011, "chrome", sides=10)
	for p, r in ((top, 0.024), (foot, 0.020)):
		make.turned("link.eye", p, [1, 0, 0], [(-0.018, r), (0.018, r)], "strut", sides=14)


def fill(skin, side, roof):
	# Inside a main well: frames over the leg's bay, its lagged hoses and boxes, and what hangs under the
	# low ceiling, all by eye from 1518-below-official, 1518-below-rear-stbd and below-gear-down
	make = Maker(skin, side)
	ceiling = MAIN["ceiling"]
	for s in (14.62, 15.05, 15.42):
		high = float(roof(s, 2.12)) - 0.03
		make.block("frame", [s, high - 0.03, 2.10], [0.012, 0, 0], [0, 0.05, 0], [0, 0, 0.19], "bay", 0.004)
	for points, r, wear in (
		(([15.45, 0.02, 2.20], [15.15, -0.10, 2.20], [14.98, -0.20, 2.17], [14.80, -0.22, 2.12], [14.62, -0.14, 2.10], [14.56, 0.02, 2.08]), 0.027, "orange"),
		(([15.45, -0.06, 2.10], [15.20, -0.20, 2.12], [15.02, -0.27, 2.10], [14.84, -0.26, 2.04], [14.70, -0.16, 2.0]), 0.024, "orange"),
		(([15.45, 0.06, 2.03], [15.1, 0.02, 2.02], [14.75, 0.0, 1.98], [14.6, 0.05, 1.97]), 0.013, "chrome"),
		(([15.40, -0.02, 1.98], [15.05, -0.14, 1.99], [14.9, -0.28, 2.02], [14.78, -0.33, 2.0]), 0.012, "black")):
		make.tube("hose", rounded_run(points), r, wear, sides=10)
	for s, h, z, u, v, w in ((14.86, 0.04, 2.0, 0.13, 0.06, 0.07), (15.2, 0.04, 2.14, 0.09, 0.07, 0.06), (15.32, -0.12, 2.0, 0.07, 0.05, 0.05)):
		make.block("box", [s, h, z], [u, 0, 0], [0, v, 0], [0, 0, w], "strut", 0.012)
	# the loom at the ceiling's outboard corner: a red plate, its plugs and the hose to the pocket's lip
	at = lambda s, z, down: [s, max(float(ceiling(s)), -0.07) - down, z]
	make.block("loom.plate", at(12.93, 2.12, 0.012), [0.085, 0, 0], [0, 0.006, 0], [0, 0, 0.055], "well", 0.004)
	for s, z, r, long, wear in ((12.88, 2.14, 0.017, 0.07, "orange"), (12.93, 2.10, 0.014, 0.055, "chrome"), (12.965, 2.14, 0.015, 0.08, "orange"), (12.99, 2.09, 0.012, 0.05, "black")):
		make.turned("loom.plug", at(s, z, 0.018), [0.3, -1, 0.25], [(0, r), (long * 0.6, r), (long * 0.62, r * 0.7), (long, r * 0.6)], wear, sides=12)
	make.tube("loom.hose", rounded_run((at(12.90, 2.12, 0.05), at(12.78, 2.13, 0.035), at(12.62, 2.12, 0.03), at(12.50, 2.13, 0.03))), 0.011, "black", sides=8)
	# on the nacelle's side behind the pocket: a box with its plugs and hoses, and dark holes, from 1518-below-official and 1518-below-rear-stbd
	wall = lambda s, h, out=0.0: [s, h, flank(s, -0.77) - float(MAIN["lean"](s)) * (h + 0.77) / 0.68 + out]
	make.block("side.box", wall(12.88, -0.28, 0.016), [0.085, 0, 0], [0, 0.045, -0.009], [0, 0.004, 0.022], "strut", 0.008)
	for s, h, wear in ((12.825, -0.255, "orange"), (12.865, -0.30, "black"), (12.90, -0.26, "orange"), (12.935, -0.30, "chrome")):
		make.turned("side.plug", wall(s, h, 0.034), [-0.2, 0.25, 1], [(0, 0.013), (0.028, 0.013), (0.03, 0.009), (0.045, 0.008)], wear, sides=12)
	for points, r_ in (([(12.80, -0.27, 0.03), (12.72, -0.24, 0.035), (12.66, -0.17, 0.03), (12.60, -0.11, 0.02)], 0.012), ([(12.96, -0.29, 0.03), (13.04, -0.27, 0.03), (13.08, -0.18, 0.025), (13.09, -0.09, 0.02)], 0.009)):
		make.tube("side.hose", rounded_run([wall(*p) for p in points]), r_, "black", sides=8)
	for s, h, r_ in ((13.24, -0.14, 0.036), (13.225, -0.30, 0.022), (13.41, -0.29, 0.018), (13.68, -0.10, 0.018)):
		make.turned("side.hole", wall(s, h, 0.0), [0, 0.2, 1], [(0, r_), (0.003, r_)], "black", sides=20)
	# the fittings in the pocket's outboard corner, clear of the tyre
	for s, h, z, u, v, w, wear in ((12.40, 0.06, 2.33, 0.035, 0.045, 0.045, "black"), (12.32, 0.10, 2.36, 0.04, 0.035, 0.03, "strut"), (12.43, 0.12, 2.27, 0.02, 0.03, 0.03, "chrome")):
		make.block("fitting", [s, h, z], [u, 0, 0], [0, v, 0], [0, 0, w], wear, 0.008)
	make.tube("pocket.hose", rounded_run(([11.82, 0.04, 2.36], [11.98, 0.045, 2.41], [12.2, 0.045, 2.41], [12.38, 0.05, 2.38])), 0.016, "orange", sides=10)
	for z in (1.93, 2.09):      # the leg's bearings
		make.block("bearing", [14.24, 0.02, z + 0.02], [0.14, 0, 0], [0, 0.10, 0], [0, 0, 0.02], "strut", 0.02)
