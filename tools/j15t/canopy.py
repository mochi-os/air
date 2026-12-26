# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The windscreen, fixed, and the canopy that lifts with its whole tail cone:
# airframe.bubble()'s shape cut along the curved edges in facts.json, each pane
# in its black seal, and behind the metal its frames, rails, the deck that
# closes the lid's tail, its mirrors and its handles.
# Places round the glass run from 0 at the crown by 1 at the widest to 2 at the foot.
import math

import numpy as np

import airframe as shape
import mesh
from mesh import Part
from shapes import ORIGIN, Maker

C, L = shape.CANOPY, shape.FACTS["layout"]["canopy"]
SEAL = 0.009                       # the black strip round a pane
BASE = {"screen": 0.001, "lid": 0.032}      # the metal below the glass, up from the foot: none under the windscreen, whose strip lies on the skin
BROAD = [4.1, 4.75], [0.020, 0.011]          # how tall that strip is, by station
_stations = np.linspace(C["front"], C["tail"], 90)
FOOT = np.array([shape.bubble(s)[-2][1] for s in _stations])


def foot(s):
	return np.interp(s, _stations, FOOT)


def section(s):
	# Half width, the widest place's height, the crown's, the squareness, the foot's side and height
	half, middle, top, square = (np.asarray(shape._canopy[k](s), float) for k in ("half", "middle", "top", "square"))
	return half, middle, top, square, np.asarray(shape._sill(s), float), np.minimum(foot(s), middle)


def on(s, v, deep=0.0):
	# The outline's point at a station and a place round it, port below zero; deep: in from it, square to it
	s, v = np.broadcast_arrays(np.asarray(s, float), np.asarray(v, float))
	half, middle, top, square, sill, low = section(s)

	def at(w):
		t, u = np.minimum(w, 1) * math.pi / 2, np.maximum(w - 1, 0)
		z = np.where(w <= 1, half * np.sin(t) ** (2 / square), half + (sill - half) * u**2)
		h = np.where(w <= 1, middle + (top - middle) * np.cos(t).clip(0) ** (2 / square), middle + (low - middle) * u)
		return np.stack([h, z], -1)

	a = np.abs(v)
	p = at(a)
	run = at(np.minimum(a + 0.02, 2)) - at(np.maximum(a - 0.02, 0))
	run = np.where((a < 0.02)[..., None], np.array([0, 1.0]), run / np.maximum(np.linalg.norm(run, axis=-1, keepdims=True), 1e-9))
	p = p + np.stack([-run[..., 1], run[..., 0]], -1) * np.asarray(deep, float)[..., None]      # in, square to its run
	return np.stack([s, p[..., 0], p[..., 1] * np.where(v < 0, -1, 1)], -1)


def faired(points):
	# A frame's edge, station by place round the glass: a cubic in height through its
	# readings, 7 mm at most from any. By place it kinks at the widest point, where
	# the outline turns from the arch to the wall below it
	v, s = np.array(points, float).T
	along = np.polyfit(on(s, v)[:, 1], s, 3)
	places = np.linspace(0, 2, 401)
	out = np.interp(places, v, s)
	for _ in range(6):
		out = np.polyval(along, on(out, places)[:, 1])
	return lambda w: np.interp(w, places, out)


LINE = {k: shape.curved(v) if k == "end" else faired(v) for k, v in C["lines"].items()}


def wall(s, h, deep=0.0):
	# How far out the glass stands at a station and a height, above its widest place or below; deep: in from it
	v = np.linspace(0, 2, 161)
	p = on(np.full(161, float(s)), v, deep)
	return float(np.interp(-h, -p[:, 1], p[:, 2]))


def around(p):
	# A place's own share round the glass, 0 to 2
	half, middle, top, square, _, low = section(p[:, 0])
	h, z = p[:, 1], np.abs(p[:, 2])
	up = np.clip((h - middle) / np.maximum(top - middle, 1e-6), 0, None) ** (square / 2)
	return np.where(h >= middle, np.arctan2((z / np.maximum(half, 1e-6)) ** (square / 2), up) * 2 / math.pi, 1 + np.clip((middle - h) / np.maximum(middle - low, 1e-6), 0, 1))


def back(vertices):
	v = np.asarray(vertices, float)
	return np.stack([ORIGIN - v[:, 0], v[:, 2], -v[:, 1]], 1)


def inside(radius, *distances):
	# How far within several edges at once, the corners where two meet rounded
	d = np.stack(distances)
	near = np.clip(radius - d, 0, None)
	return np.where((near > 0).sum(0) > 1, radius - np.sqrt((near**2).sum(0)), d.min(0))


def outer():
	# The whole outline as faces, finer by the edges and by the foot
	edges = [float(LINE[k](v)) for k in ("glass", "parting", "hoop", "bow_fore", "bow_aft", "end") for v in (0, 2)]
	stations = np.concatenate([C["front"] + np.array([0.01, 0.03, 0.06, 0.1, 0.16, 0.23]), np.arange(3.86, 4.6, 0.05), np.arange(4.6, 5.06, 0.016), np.arange(5.1, 5.88, 0.06), np.arange(5.9, 6.13, 0.016), np.arange(6.17, 6.62, 0.05), np.arange(6.64, 6.75, 0.016), np.linspace(6.78, C["tail"] - 0.002, 20)])
	assert min(edges) > 4.6 and max(edges) < 6.75
	fine = shape.bubble(4.5, 161)
	n = len(fine)
	low = np.concatenate([np.arange(0, 26), np.arange(28, n // 2, 4)])
	columns = np.unique(np.concatenate([low, [n // 2], n - 1 - low]))
	rings = np.stack([np.concatenate([np.full((len(columns), 1), s), r[columns][:, 1:2], r[columns][:, 0:1]], 1) for s in stations for r in [shape.bubble(s, 161)]])
	lip = rings[0].copy()      # its front edge, laid on the skin just ahead
	lip[:, 0] -= 0.008
	skin = shape.tube(float(lip[0, 0]))[: len(shape.TURN) // 2 + 1]
	lip[:, 1] = [min(float(shape.at_side(skin, abs(z))[1][1]) - 0.006, h) for h, z in lip[:, 1:]]
	rings = np.concatenate([lip[None], rings])
	out = Part()
	mesh.loft(out, "canopy", Maker(out).place(rings), "glass", inside=Maker(out).place([5.4, 0.9, 0]))
	return out


JOINT = 0.002      # the lid's edge stands this far in from the skin's, and the seal shows between them


def seal(part, side):
	# The rubber along the skin's edge that the lid shuts on, behind the joint
	rows = []
	for s in shape.SEAM:
		half = shape.section(float(s), False)
		wide = float(shape._seam(s))
		k0, p = shape.at_side(half, wide - JOINT - 0.001)
		k1, q = shape.at_side(half, wide + 0.009)
		line = mesh.even(np.vstack([[p], half[k0:k1], [q]]), 5)
		run = np.gradient(line, axis=0)
		line = line + np.stack([-run[:, 1] * np.sign(run[:, 0]), run[:, 0] * np.sign(run[:, 0])], 1) * -0.0035 / np.hypot(*run.T)[:, None]
		rows.append([[s, h, z] for z, h in line])
	make = Maker(part, side)
	mesh.loft(part, f"canopy.seal_{side}", make.place(rows), "black", inside=make.place([5.9, 0.3, 0]))


def skirt(part, side):
	# The metal below the canopy's foot, on the body's own outline down to the seam
	rows = []
	for s in shape.SEAM:
		half = shape.section(float(s), False)
		_, low = shape.at_side(half, float(shape._seam(s)) - JOINT)
		_, high = shape.at_side(half, min(float(shape._sill(s)), float(shape._seam(s)) - JOINT - 1e-4))
		k0, k1 = (int(np.argmax(half[:, 0] >= q[0])) for q in (high, low))
		rows.append([[s, h, z] for z, h in mesh.even(np.vstack([[high], half[k0:k1], [low]]), 7)])
	own = Part()
	make = Maker(own, side)
	mesh.loft(own, f"skirt_{side}", make.place(rows), "skin", inside=make.place([5.9, 0.3, 0]))
	part.__dict__.update(mesh.joining(part, mesh.thick(own, "skirt.lining", 0.003, "black")).__dict__)
	return np.array(rows)


def band(make, name, first, last, deep, finish, lift=0.004, foot_=1.96, count=57):
	# A frame on the glass's inside from foot to foot between two edges: functions of the place round it
	v = np.linspace(-foot_, foot_, count)
	a, b = np.asarray(first(np.abs(v)), float), np.asarray(last(np.abs(v)), float)
	rings = np.stack([on(a, v, lift), on(b, v, lift), on(b, v, deep), on(a, v, deep)], 1)
	make.rings(name, rings, finish)
	return rings


def rail(part, side, rows):
	# The lid's side beam: from the glass's lower edge down inside the skirt to the seam's flange
	make = Maker(part, side)
	stations = np.unique(np.concatenate([[4.889, 4.905, 4.93, 4.965], np.linspace(5.0, 6.72, 30), np.linspace(6.76, 6.93, 6)]))
	rings = []
	for s in stations:
		k = np.array([[np.interp(s, rows[:, i, 0], rows[:, i, c]) for c in (1, 2)] for i in (0, 3, 6)])      # the sill, half way, the seam: height and side
		up = float(foot(s)) + BASE["lid"] - 0.004
		up = np.array([up, wall(s, up, 0.006)])
		drop = np.array([-0.006, -0.004])
		thin = min(1.0, (6.96 - s) / 0.25)
		sill, half, seam = k[0] + drop, k[1] + drop, k[2] + [0.001, -0.004]
		seam[0] = min(seam[0], half[0])      # at its fore end the skirt has no depth, and what lies inside keeps clear of the beam's outer side
		low = min(k[2][0] + 0.012, half[0] - 0.002)
		inner = [[low, k[2][1] - 0.055 * thin - 0.01], [max(k[0][0] - 0.035, low + 0.008), k[0][1] - 0.040 * thin], up + [-0.012, -0.042 * thin]]
		rings.append([[s, *up], [s, *sill], [s, *half], [s, *seam], *([s, *q] for q in inner)])
	make.rings("canopy.rail", rings, "black", smooth=False)
	for s in np.linspace(5.12, 6.5, 6):      # the brackets along it
		make.block("canopy.bracket", [s, float(foot(s)) + BASE["lid"] - 0.012, wall(s, float(foot(s)) + BASE["lid"]) - 0.04], [0.014, 0, 0], [0, 0.012, 0], [0, 0, 0.012], "bare", 0.003)


def deck(part):
	# What closes the lid's tail under the rear glass: a riveted dome rising aft from its front edge to the glass's end
	make = Maker(part)
	q = L["deck"]
	stations = np.linspace(6.055, 6.715, 23)
	z = np.linspace(-1, 1, 41)
	rise = shape.curved(q["rise"])
	rows = []
	for s in stations:
		edge = float(foot(s)) + BASE["lid"] - 0.01
		wide = wall(s, edge, 0.012)
		line = on(np.full(81, s), np.linspace(0, 2, 81), 0.017)
		over = np.interp(np.abs(z) * wide, np.maximum.accumulate(line[:, 2]), line[:, 1])
		rows.append(np.stack([np.full(len(z), s), edge + np.maximum(over - edge, 0) * float(rise(s)), z * wide], 1))
	top = np.array(rows)

	def at(s, across, by=0.0):
		# Its surface at stations and places across it, lifted by
		s, across = np.broadcast_arrays(np.asarray(s, float), np.asarray(across, float))
		out = []
		for a, b in zip(s, across):
			k = min(max(int(np.searchsorted(stations, a)) - 1, 0), len(stations) - 2)
			u = (a - stations[k]) / (stations[k + 1] - stations[k])
			h = [np.interp(b, r[:, 2], r[:, 1]) for r in (top[k], top[k + 1])]
			out.append([a, h[0] + (h[1] - h[0]) * u + by, b])
		return np.array(out)

	def strip(name, s, across, half, along, finish):
		# A band lying on it, its edges down on the sheet, riveted down the middle
		s, across = np.broadcast_arrays(np.asarray(s, float), np.asarray(across, float))
		s, across = s.copy(), across.copy()
		side = (np.array([0, half]) if along else np.array([half, 0]))
		edges = [at(s + k * side[0], across + k * side[1], by) for k, by in ((-1, -0.004), (-1, 0.003), (1, 0.003), (1, -0.004))]
		make.rings(name, np.stack(edges, 1), finish, smooth=False)
		mid = at(s, across, 0.003)
		run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(mid, axis=0), axis=1))])
		for u in np.arange(q["pitch"] / 2, run[-1], q["pitch"]):
			p = np.array([np.interp(u, run, mid[:, i]) for i in range(3)])
			up = np.cross(at([p[0]], [p[2] + 0.01])[0] - at([p[0]], [p[2] - 0.01])[0], at([p[0] + 0.01], [p[2]])[0] - at([p[0] - 0.01], [p[2]])[0])
			up = up / np.linalg.norm(up) * (np.sign(up[1]) or 1)
			make.turned(name + ".rivet", p - up * 0.001, up, [(0, 0.0045), (0.0028, 0.0035)], "strut", 6, (False, True))

	mesh.loft(part, "canopy.deck", make.place(top), "deck", inside=make.place([6.4, 0.3, 0]))
	low = top - [0, 0.02, 0]
	mesh.loft(part, "canopy.deck.under", make.place(low), "bay", inside=make.place([6.4, 3.0, 0]))
	mesh.loft(part, "canopy.deck.lip", make.place(np.array([top[0], low[0]])), "bare", facing=make.place([5.0, 1, 0]) - make.place([6.0, 1, 0]))
	reach = lambda s: float(np.interp(s, stations, top[:, -1, 2])) - 0.012
	strip("canopy.deck.edge", 6.069, np.linspace(-reach(6.069), reach(6.069), 33), 0.012, False, "bare")
	lines = []
	for middle, bow in q["ribs"]:      # each band bows forward to the sides
		side = np.linspace(0, 0.5, 200)
		wide = max(b for b in side if b <= reach(max(middle - bow * b * b, 6.09)) and middle - bow * b * b >= 6.09)
		across = np.linspace(-wide, wide, 29)
		strip("canopy.deck.rib", middle - bow * across**2, across, 0.011, False, "sash")
		lines.append(lambda b, middle=middle, bow=bow: middle - bow * b * b)
	for b, s in ((0, lines[1](0)), (q["pair"], 6.70), (-q["pair"], 6.70)):
		strip("canopy.deck.stringer", np.linspace(6.085, s, 14), b, 0.011, True, "sash")
	return at


def bent(points, radius, count=5):
	# A line of points with its corners rounded
	p = np.asarray(points, float)
	out = [p[0]]
	for a, b, c in zip(p, p[1:], p[2:]):
		u, v = a - b, c - b
		k = min(radius, 0.45 * np.linalg.norm(u), 0.45 * np.linalg.norm(v))
		u, v = b + u * k / np.linalg.norm(u), b + v * k / np.linalg.norm(v)
		out += [(1 - t) ** 2 * u + 2 * t * (1 - t) * b + t * t * v for t in np.linspace(0, 1, count)]
	return np.array([*out, p[-1]])


def collar(make, name, at_, way, radius):
	make.turned(name, np.asarray(at_, float) - 0.011 * np.asarray(way, float) / np.linalg.norm(way), way, [(0, radius), (0, radius + 0.004), (0.009, radius + 0.004), (0.010, radius + 0.002), (0.012, radius + 0.002), (0.013, radius + 0.004), (0.022, radius + 0.004), (0.022, radius)], "white", 16, (False, False))


def pipe(make):
	# The air pipe each side that lifts with the lid: aft from beside the headrest, round, and forward again to the joint where it parts
	q = L["pipe"]
	line = np.array(q["lid"], float)
	make.tube("canopy.pipe", bent(line, 0.05), q["radius"], "white", 14)
	for k in (3, len(line) - 1):
		collar(make, "canopy.pipe.collar", line[k], line[k] - line[k - 1], q["radius"])


def strut():
	# The rod between the headrest and the dome's front edge: its part, and the joint that turns it as the lid lifts
	q = L["strut"]
	a, b = np.array(q["head"], float), np.array(q["deck"], float)
	hinge = np.array([*L["hinge"], 0], float)

	def lean(share):
		c, s = math.cos(share * L["angle"]), math.sin(share * L["angle"])
		p = b - hinge
		p = np.array([c * p[0] + s * p[1], c * p[1] - s * p[0], 0]) + hinge - a
		return math.atan2(p[1], p[0]), math.hypot(p[0], p[1])

	keys = [[round(float(t), 3), round(lean(0)[0] - lean(t)[0], 5)] for t in np.linspace(0, 1, 9)]
	part = Part()
	make = Maker(part)
	way = np.array([math.cos(lean(0)[0]), math.sin(lean(0)[0]), 0])
	long_ = lean(1)[1]
	make.tube("canopy.strut", [a, a + way * long_], 0.009, "black", 12)
	make.turned("canopy.strut.eye", a - [0, 0, 0.012], [0, 0, 1], [(0, 0.014), (0.024, 0.014)], "strut", 14)
	return part, keys, a


def faces():
	# The three mirrors on the front frame, over the pilot and to each side: each one's middle, facing, across, up, width,
	# height and outline (across, up) at a share of its size
	for v in L["mirrors"]["at"]:
		s = float(LINE["hoop"](abs(v))) + 0.075
		p, up = on(s, v, L["mirrors"]["deep"]), on(s, v, 0.0)
		out = (up - p) / np.linalg.norm(up - p)
		along = np.cross([1, 0, 0], out)
		wide, tall = L["mirrors"]["size"] if v == 0 else L["mirrors"]["side"]
		face = np.array([math.cos(0.35), 0, 0]) + out * math.sin(0.35)
		t = np.linspace(0, 2 * math.pi, 24, endpoint=False)
		shape_ = lambda k, wide=wide, tall=tall: [(np.sign(math.cos(a)) * abs(math.cos(a)) ** 0.55 * wide / 2 * k, np.sign(math.sin(a)) * abs(math.sin(a)) ** 0.55 * tall / 2 * k) for a in t]
		yield p, face, along, np.cross(along, face), wide, tall, shape_


def mirrors(make):
	for v, (p, face, along, rise, _, _, outline) in zip(L["mirrors"]["at"], faces()):
		s = float(LINE["hoop"](abs(v))) + 0.075
		up = on(s, v, 0.0)
		out = (up - p) / np.linalg.norm(up - p)
		shape_ = lambda k: [x * along + y * rise for x, y in outline(k)]
		make.rings("canopy.mirror", [[p - face * d + q for q in shape_(k)] for d, k in ((0.016, 0.82), (0.010, 1.0), (0.0, 1.0))], "black" if v == 0 else "ledge", ends=(True, False))
		make.rings("canopy.mirror.glass", [[p + face * d + q for q in shape_(k)] for d, k in ((0.0, 1.0), (0.001, 0.93))], "chrome", ends=(False, True), smooth=False)
		make.tube("canopy.mirror.stalk", [p - face * 0.012, p + out * 0.02 - [0.02, 0, 0], on(s - 0.045, v, 0.03)], 0.006, "black", 8)


def handles(part, side):
	# A white grip each side behind the front frame, the round lock below it, and the air pipe
	make = Maker(part, side)
	h = lambda s: float(foot(s)) + BASE["lid"]
	at = lambda s, up, deep: [s, h(s) + up, wall(s, h(s) + up, deep)]
	s = float(LINE["hoop"](1)) + 0.03
	make.tube("canopy.grip", [at(s - 0.02, 0.20, 0.03), at(s + 0.01, 0.20, 0.055), at(s + 0.035, 0.185, 0.075), at(s + 0.05, 0.15, 0.08), at(s + 0.05, 0.03, 0.08), at(s + 0.035, -0.005, 0.075), at(s + 0.01, -0.015, 0.055)], 0.009, "white", 10)
	make.turned("canopy.lock", at(s + 0.05, 0.0, 0.045), [0, 0, -1], [(-0.02, 0.028), (0.025, 0.030), (0.036, 0.020)], "bay", 20)
	pipe(make)


def beneath(p):
	# How far a point of the windscreen lies outside the housing behind the search and track ball (fittings.sensor), below zero under it
	f = shape.FACTS["fittings"]["sensor"]
	at = lambda name: shape.curved(f[name])(p[:, 0])
	start, end = f["tail"]
	k = (1 - np.clip((p[:, 0] - start) / (end - start), 0, 1) ** 2.5) ** 0.4
	middle = f["widest"] + 0.018      # its widest height, aft of its seam
	rise = np.clip(p[:, 1] - middle, 0, None) / ((at("roof") - middle) * np.maximum(k, 1e-3) ** 0.4)
	return np.maximum(np.hypot(p[:, 2] - at("middle"), rise * f["radius"] * k) - f["radius"] * k, p[:, 0] - end)


def add(out):
	# The windscreen onto the body, and the canopy's own node
	whole = outer()
	line = lambda name: lambda v: (lambda p: p[:, 0] - np.asarray(LINE[name](around(p)), float))(back(v))
	up = lambda v: (lambda p: p[:, 1] - foot(p[:, 0]))(back(v))
	round_ = L["corner"]
	screen, rest = mesh.clip(whole, line("parting"))
	_, rest = mesh.clip(rest, lambda v: line("parting")(v) - 0.007)      # the gap the seal shows in
	side, end = shape.FACTS["fittings"]["sensor"]["notch"]      # the metal beside the search and track ball, where the glass is cut away

	def pane(v):
		p = back(v)
		clear = np.minimum(inside(round_, -line("glass")(v), up(v) - BASE["screen"]), -inside(0.035, p[:, 2] - side, end - p[:, 0]))
		return np.minimum(clear, beneath(p) + SEAL - 0.004)      # none under its housing, whose hollow it would show from the seat

	panes = lambda v: np.maximum(inside(round_, line("hoop")(v), -line("bow_fore")(v), up(v) - BASE["lid"]), inside(round_ * 0.6, line("bow_aft")(v), -line("end")(v), up(v) - BASE["lid"]))
	made = []
	for piece, field, glass in ((screen, pane, "windscreen"), (rest, panes, "glass")):
		metal, clear = mesh.clip(piece, field)
		low = (lambda v: up(v) - BASE["screen"] - np.interp(back(v)[:, 0], *BROAD)) if piece is screen else (lambda v: np.full(len(v), 1.0))
		dark, clear = mesh.clip(clear, lambda v, field=field, low=low: np.minimum(field(v) - SEAL, low(v)))
		for p, finish in ((metal, "sash"), (dark, "black"), (clear, glass)):
			p.finishes = [finish] * len(p.faces)
		made.append(mesh.joining(mesh.thick(mesh.stitched(mesh.joining(metal, dark)), "canopy.lining", 0.003, "black"), clear))      # with their inner side, seen through the glass and under the open lid
	fixed, lid = made
	make = Maker(fixed)
	by = lambda name, off: lambda v: np.asarray(LINE[name](v), float) + off
	band(make, "windscreen.arch", by("glass", -0.012), by("parting", -0.001), 0.018, "bay")
	band(make, "windscreen.seal", by("parting", -0.004), by("parting", 0.005), 0.030, "black", lift=0.0025, foot_=1.99)
	make = Maker(lid)
	band(make, "canopy.arch", by("parting", 0.008), by("hoop", 0.014), 0.038, "holder")
	band(make, "canopy.bow", by("bow_fore", -0.016), by("bow_aft", 0.012), 0.020, "bay")
	band(make, "canopy.end", by("end", -0.014), by("end", 0.02), 0.016, "bay")
	for side in (-1, 1):
		seal(fixed, side)
		rail(lid, side, skirt(lid, side))
		handles(lid, side)
	deck(lid)
	mirrors(make)
	out["body"].__dict__.update(mesh.joining(out["body"], fixed).__dict__)
	out["canopy"] = lid
	out["canopy_strut"] = strut()[0]
