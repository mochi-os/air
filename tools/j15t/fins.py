# The J-15T's fins: each fin and its rudder, the ventral fin, and what is
# mounted on them. Places in the measuring frame (frame.py), metres
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import numpy as np  # noqa: E402

import airframe as shape  # noqa: E402
import mesh  # noqa: E402
from airframe import FACTS  # noqa: E402
from fittings import Skin  # noqa: E402
from mesh import Part, ladder, loft  # noqa: E402
from shapes import Maker  # noqa: E402
from wells import back, metres  # noqa: E402

FIN, F = FACTS["fin"], FACTS["fittings"]["fin"]
GAP = shape.GAP
SIDES = {"right": 1, "left": -1}
ACROSS, UP, AFT = (metres(v) - metres([0, 0, 0]) for v in ([0, 0, 1], [0, 1, 0], [1, 0, 0]))


def solid(part, name, grid):
	p = metres(grid)
	loft(part, name, p, "skin", closed=True)
	middle = p.mean((0, 1))
	for ring, end in ((p[0], "fore"), (p[-1], "aft")):
		ladder(part, f"{name}.{end}", ring, 0, "skin", middle)


FOOT = 0.45      # how high the fin's outer face starts to draw in to the boom's side
_flush = {}


def flush(skin):
	# How far the fin's outer face would stand past the boom's side along its foot
	stations = np.arange(15.4, 18.5, 0.1)
	low = [float(shape.BOOM_TOP(s)) - 0.10 for s in stations]
	past = [face(s, h) - skin.cast([s, h, 2.42], [0, 0, -1])[0][2] for s, h in zip(stations, low)]
	_flush["past"] = shape.curved(np.stack([stations, np.maximum(past, 0)], 1))


def footed(grid, count):
	# The outer face brought onto the boom's side, into which it runs with no
	# ledge (1518-airbrake-hires), its lowest rows following the boom's top, and
	# the inner one carried down past the foot of the wall it is one with
	# (06-planform-top)
	out = grid.copy()
	for row in out:
		s, n = row[:count, 0], row[:count, 1].copy()
		if n[0] >= FOOT:
			continue
		top = np.array([float(shape.BOOM_TOP(v)) for v in s])
		held = shape.ease(s, 15.6, 16.0) * (1 - shape.ease(s, 18.0, 18.4))
		h = n + (top - 0.12) * (1 - n / FOOT) * held
		past = np.array([float(_flush["past"](v)) for v in np.clip(s, 15.4, 18.4)]) * held
		row[:count, 1] = h
		row[:count, 2] -= past * (1 - shape.ease(h, top - 0.10, FOOT)) + 0.012 * held * (1 - shape.ease(h, top - 0.12, top - 0.09))
		s = row[count:, 0]
		row[count:, 1] += (np.minimum([float(shape.LEDGE(v)) for v in s], 0) - 0.05) * (1 - row[count:, 1] / FOOT) * shape.ease(s, 16.2, 16.8) * (1 - shape.ease(s, 17.8, 18.3))
	return out


def whole(side):
	part, count = Part(), 41
	grid = shape.upright(FIN["leading"], FIN["trailing"], FIN["side"], FIN["thickness"], spans=14, count=count, low=np.arange(0.03, FOOT + 0.01, 0.03))
	solid(part, f"fin_{side}", footed(grid, count) * [1, 1, SIDES[side]])
	return part


def ventral(part, side):
	# A plate with a bevelled fore part: two flat faces a side, meeting on its crease
	v = FACTS["ventral"]
	lead, crease, trail = (np.array(v[k], float) for k in ("leading", "crease", "trailing"))
	fore, aft = v["edges"]
	rows = []
	for k in (0, 1):
		half = np.array([aft, v["thick"][k], fore]) / 2
		line = np.array([trail[k], crease[k], lead[k]])
		rows.append([[*line[n], v["side"] + way * half[n]] for way, order in ((1, (0, 1, 2)), (-1, (2, 1, 0))) for n in order])
	# Its root carried up the flank until its outer face stands under the skin
	top, up = np.array(rows[0]), v["root"]
	top[:, :2] += (top[:, :2] - np.array(rows[1])[:, :2]) * (up / (top[:, 1] - np.array(rows[1])[:, 1]))[:, None]
	for point, sunk in zip(top, (0.004,) * 3 + (0.03,) * 3):
		half = shape.section(round(float(point[0]), 2), True)
		cut = [a + (b - a) * (point[1] - a[1]) / (b[1] - a[1]) for a, b in zip(half[:-1], half[1:]) if (a[1] - point[1]) * (b[1] - point[1]) < 0]
		point[2] = max(c[0] for c in cut) - sunk
	p = metres(np.array([top, *rows]) * [1, 1, SIDES[side]])
	loft(part, f"ventral_{side}", p, "skin", closed=True, smooth=False)
	for ring, end in ((p[0], "fore"), (p[-1], "aft")):
		ladder(part, f"ventral_{side}.{end}", ring, 0, "skin", p.mean((0, 1)))


def middle(h):
	# The side of the fin's own plane at a height
	(h0, z0), (h1, z1) = FIN["side"]
	return z0 + (z1 - z0) * (h - h0) / (h1 - h0)


def face(s, h):
	# The side of its outer face at a place
	a, b = np.array(FIN["leading"], float), np.array(FIN["trailing"], float)
	fore, aft = np.interp(h, a[:, 1], a[:, 0]), np.interp(h, b[:, 1], b[:, 0])
	thick = FIN["thickness"][0] + (FIN["thickness"][1] - FIN["thickness"][0]) * h / a[-1, 1]
	return middle(h) + thick * (aft - fore) * float(shape.aerofoil((s - fore) / (aft - fore)))


def upright(side):
	# The fin and its rudder, cut apart: along the rudder's hinge, and below it
	# where an opening stands before the rudder, down to the boom
	(a, b), (c, d) = FIN["hinge"]
	along = np.array([c - a, d - b]) / math.hypot(c - a, d - b)
	off = np.array([along[1], -along[0]])      # aft of the hinge
	foot, open_ = F["foot"], F["opening"]
	aft = lambda v: (back(v)[:, :2] - [a, b]) @ off
	at, height = (lambda v: back(v)[:, 0]), (lambda v: back(v)[:, 1])
	top = d - GAP
	lower, upper = mesh.clip(whole(side), lambda v: height(v) - b)
	fixed, moving = mesh.clip(upper, lambda v: aft(v) + GAP)
	_, cap = mesh.clip(moving, lambda v: height(v) - top - 2 * GAP)
	rudder = mesh.clip(mesh.clip(moving, lambda v: aft(v) - GAP)[1], lambda v: height(v) - top)[0]
	stub, rest = mesh.clip(lower, lambda v: at(v) - open_)
	below = mesh.clip(mesh.clip(rest, lambda v: at(v) - a - GAP)[1], lambda v: height(v) - foot)[1]
	fixed, rudder = mesh.stitched(mesh.joining(fixed, cap, stub)), mesh.stitched(mesh.joining(rudder, below))
	flat = 1e-5
	hinge = metres([along[0], along[1], 0]) - metres([0, 0, 0])
	above = lambda v: height(v) > b - flat
	mesh.bridge(fixed, f"fin_{side}.hinge", lambda v: (np.abs(aft(v) + GAP) < flat) & above(v), hinge, ACROSS, "skin", AFT)
	mesh.bridge(fixed, f"fin_{side}.high", lambda v: np.abs(height(v) - top - 2 * GAP) < flat, AFT, ACROSS, "skin", -UP)
	mesh.bridge(fixed, f"fin_{side}.lintel", lambda v: (np.abs(height(v) - b) < flat) & (at(v) > open_ - flat) & (aft(v) < -GAP + flat), AFT, ACROSS, "dark", -UP)
	mesh.bridge(fixed, f"fin_{side}.jamb", lambda v: (np.abs(at(v) - open_) < flat) & (height(v) < b + flat), UP, ACROSS, "dark", AFT)
	mesh.bridge(rudder, f"rudder_{side}.hinge", lambda v: (np.abs(aft(v) - GAP) < flat) & above(v), hinge, ACROSS, "skin", -AFT)
	mesh.bridge(rudder, f"rudder_{side}.nose", lambda v: (np.abs(at(v) - a - GAP) < flat) & (height(v) < b + flat), UP, ACROSS, "skin", -AFT)
	mesh.bridge(rudder, f"rudder_{side}.low", lambda v: np.abs(height(v) - foot) < flat, AFT, ACROSS, "skin", -UP)
	mesh.bridge(rudder, f"rudder_{side}.high", lambda v: np.abs(height(v) - top) < flat, AFT, ACROSS, "skin", UP)
	return fixed, rudder


def out(s, h, by=0.0):
	return [s, h, face(s, h) + by]


def inner(s, h, by=0.0):
	# The same on the face toward the other fin
	return [s, h, 2 * middle(h) - face(s, h) - by]


def fittings(part, side):
	make = Maker(part, SIDES[side])
	# The cap's lower lip, standing proud and fairing out upward
	(s0, h0), (s1, h1) = F["lip"]
	for near in (out, inner):
		rows = []
		for t in (0, 0.02, *np.linspace(0.08, 0.92, 9), 0.98, 1):
			s, h = s0 + (s1 - s0) * t, h0 + (h1 - h0) * t
			proud = 0.014 * min(1, math.sin(math.pi * min(max(t, 0.004), 0.996)) * 6)
			lead = float(np.interp(s, *zip(*FIN["leading"])))      # the leading edge's height there, which it stays under
			tall = min(0.08, max(lead - h - 0.012, 0.004))
			rows.append([near(s, h, -0.01), near(s, h, proud), near(s, h + min(0.012, tall / 2), proud), near(s, h + tall, 0.0005), near(s, h + tall, -0.01)])
		make.rings("cap.lip", rows, "skin", smooth=False)
	(s0, h0), (s1, h1), wide = F["slot"]
	row = lambda s, h: [out(s, h, -0.01), out(s, h, 0.0015), out(s, h + wide, 0.0015), out(s, h + wide, -0.01)]
	make.rings("cap.slot", [row(s0, h0), row((s0 + s1) / 2, (h0 + h1) / 2), row(s1, h1)], "dark", smooth=False)
	# The upper fairing, its sensor's dome looking aft
	f = F["dome"]
	(s0, h), s1 = f["nose"], f["aft"]
	rows = []
	for t in np.linspace(0, 1, 9):
		s, w, o = s0 + (s1 - s0) * t, f["half"] * t**0.8 + 0.001, f["out"] * t**0.8 + 0.001
		base = face(s, h) - 0.012
		rows.append([[s, h + w * math.copysign(abs(math.cos(a)) ** 0.7, math.cos(a)), base + (o + 0.012) * math.sin(a) ** 0.7] for a in np.linspace(0, math.pi, 13)])
	make.rings("dome.fairing", rows, "skin")
	z = face(s1, h) + 0.5 * f["out"]
	r = f["radius"]
	make.turned("dome", [s1 - 0.012, h, z], [1, 0, 0], [(0, r), (0.018, r)] + [(0.018 + r * math.sin(a), r * math.cos(a)) for a in np.linspace(0.2, 1.5, 6)], "white", sides=20)
	# The tail lamp at the end of its long fairing
	f = F["lamp"]
	(s0, _), s1, r, h = f["nose"], f["aft"], f["radius"], f["height"]
	z1 = face(s1, h) + 0.6 * r
	rows = []
	for t in np.linspace(0, 1, 10):
		s, w = s0 + (s1 - s0) * t, r * math.sin(min(t * 1.25, 1) * math.pi / 2) ** 0.8 + 0.001
		middle_ = face(s, h) + (z1 - face(s1, h)) * t - 0.4 * w
		rows.append([[s, h + w * math.cos(a), middle_ + w * math.sin(a)] for a in np.linspace(0, 2 * math.pi, 18, endpoint=False)])
	make.rings("lamp.fairing", rows, "skin")
	z1 -= 0.4 * r
	make.turned("lamp.ring", [s1 - 0.004, h, z1], [1, 0, 0], [(0, r * 1.04), (0.014, r * 1.04)], "black", sides=20)
	make.turned("lamp", [s1 + 0.008, h, z1], [1, 0, 0], [(0, r * 0.93)] + [(r * 0.75 * math.sin(a), r * 0.93 * math.cos(a)) for a in np.linspace(0.25, 1.52, 6)], "tail", sides=20)
	# The formation light's two lengths, lying on the outer face
	for a, b in shape.FACTS["fittings"]["strips"]["fin"]:
		a, b = np.array(a), np.array(b)
		way = (b - a) / np.linalg.norm(b - a)
		half = np.array([way[1], -way[0]]) * shape.FACTS["fittings"]["strips"]["wide"] / 2
		rows = [[out(*(p + half * k), 0.0015) for k in (-1, 0, 1)] + [out(*(p + half * k), -0.004) for k in (1, 0, -1)] for p in (a + (b - a) * t for t in np.linspace(0, 1, 5))]
		make.rings("strip", rows, "lights", smooth=False)
	# The discharger at the rudder's upper corner
	(s0, h0), (s1, h1) = F["wick"]
	z = middle(h0)
	make.tube("wick", [[s0, h0, z], [s0 + 0.055, h0, z]], [0.013, 0.010], "skin", sides=10)
	make.tube("wick.rod", [[s0 + 0.05, h0, z], [s1, h1, z]], [0.0045, 0.004], "black", sides=8)
	# The hinges' bolts through the fin
	for s, h in F["bolts"]:
		for near, way in ((out, 1), (inner, -1)):
			make.turned("bolt", near(s, h, -0.004), [0, 0, way], [(0, 0.02), (0.008, 0.02), (0.013, 0.014)], "bare", sides=12)
	for s, h in F["sockets"]:
		for near, way in ((out, 1), (inner, -1)):
			make.turned("socket", near(s, h, -0.004), [0, 0, way], [(0, 0.02), (0.006, 0.02)], "dark", sides=12)
	# The middle hinge's fitting, standing in a break in the gap
	(s0, h0), (s1, h1) = F["joint"]
	along = np.array([s1 - s0, h1 - h0, 0.0])
	long_ = float(np.linalg.norm(along))
	for near in (out, inner):
		a, b = np.array(near(s0, h0, 0.004)), np.array(near(s1, h1, 0.004))
		for k, (t, half, r, finish) in enumerate(((0.5, 0.5, 0.017, "black"), (0.22, 0.14, 0.024, "bare"), (0.78, 0.14, 0.024, "bare"))):
			make.tube(f"joint.{k}", [a + (b - a) * (t - half), a + (b - a) * (t + half)], [r, r], finish, sides=12)
	# The rudder's drive in the opening beneath
	s, (h0, h1) = F["drive"]
	z = middle(0.2)
	make.tube("drive", [[s, h0, z], [s, h1, z]], [0.022, 0.022], "strut", sides=12)
	make.tube("drive.collar", [[s, h0 + 0.1, z], [s, h0 + 0.17, z]], [0.028, 0.028], "bare", sides=12)
	if side == "left":
		aerial(make)


def aerial(make):
	# The port fin's aerial: a slim body at the trailing edge, four swept fins and the broken ring they carry
	f = F["aerial"]
	s0, s1, s2, s3 = f["stations"]
	h, z = f["height"], middle(f["height"]) + 0.012
	make.turned("aerial.body", [s0, h, z], [1, 0, 0], [(0, 0.002), (0.05, 0.014), (0.14, 0.024), (s1 - s0 - 0.02, 0.030), (s1 - s0, 0.026)], "skin", sides=18)
	make.turned("aerial.neck", [s1 - 0.004, h, z], [1, 0, 0], [(0, 0.022), (s2 - s1, 0.014), (s2 - s1 + 0.05, 0.012)], "black", sides=14)
	make.turned("aerial.tip", [s2 + 0.02, h, z], [1, 0, 0], [(0, 0.010), (0.03, 0.013), (0.05, 0.018), (s3 - s2 - 0.035, 0.010), (s3 - s2 - 0.02, 0.003)], "white", sides=14)
	reach = f["reach"]
	for k in range(4):
		a = math.pi / 4 + k * math.pi / 2
		d, e = np.array([0, math.cos(a), math.sin(a)]), np.array([0, -math.sin(a), math.cos(a)])
		c = np.array([s1, h, z])
		blade = [c + d * 0.015, c + [0.05, 0, 0] + d * 0.015, c + [0.075, 0, 0] + d * reach, c + [0.055, 0, 0] + d * reach]
		make.plate(f"aerial.fin.{k}", blade, e * 0.004, "black")
		arc = [np.array([s1 + 0.065, h + reach * math.cos(a + x), z + reach * math.sin(a + x)]) for x in np.linspace(-0.42, 0.42, 7)]
		make.tube(f"aerial.ring.{k}", arc, [0.007] * 7, "black", sides=8)


def add(out_):
	# Both fins into {node: Part}
	flush(Skin(out_["body"]))
	for side in SIDES:
		fixed, rudder = upright(side)
		ventral(fixed, side)
		fittings(fixed, side)
		out_["body"].__dict__.update(mesh.joining(out_["body"], fixed).__dict__)
		out_[f"rudder_{side}"] = rudder
