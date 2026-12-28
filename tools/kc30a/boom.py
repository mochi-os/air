# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The refuelling boom: its housing on the belly, the shells and arms it rolls
# on, the mast, the tube that slides out of it, the nozzle and the ruddevators,
# as lofts for each node. Its own frame, from facts.json: a along it, aft
# positive, y to port, b up from it. numpy only.
import json
import math
from pathlib import Path

import numpy as np

import airframe as shape
from mesh import cap, loft

SPEC = {k: v["value"] for k, v in json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["layout"]["boom"].items() if isinstance(v, dict)}
SLOPE = SPEC["frame"]["slope"]
ANGLE = math.atan(SLOPE)
PIVOT = tuple(float(v) for v in SPEC["pivot"])
NODES = ("boom_roll", "boom_pitch", "boom_tube", "boom_nozzle", "boom_rudder_left", "boom_rudder_right")   # those with faces
metres = shape.metres
TOP, BOTTOM, HALF = (shape.curved(SPEC[k]) for k in ("top", "bottom", "half"))
FLAT, BEVEL = ({k: shape.curved(v) for k, v in SPEC[n].items()} for n in ("flat", "bevel"))


def place(a, y, b):
	# The boom's own frame, stowed, to the working frame
	a, y, b = np.broadcast_arrays(*(np.asarray(v, float) for v in (a, y, b)))
	s, z = SPEC["frame"]["origin"]
	return np.stack([s + a * math.cos(ANGLE) - b * math.sin(ANGLE), y, z + a * math.sin(ANGLE) + b * math.cos(ANGLE)], -1)


def own(p):
	# The working frame to the boom's own
	p = np.asarray(p, float)
	s, z = p[..., 0] - SPEC["frame"]["origin"][0], p[..., 2] - SPEC["frame"]["origin"][1]
	return np.stack([s * math.cos(ANGLE) + z * math.sin(ANGLE), p[..., 1], z * math.cos(ANGLE) - s * math.sin(ANGLE)], -1)


HEART = own(PIVOT)   # the pivot in the boom's frame
STEPS = (3, 4, 1, 4, 4, 4, 1, 4, 3)   # columns along each stretch of half an outline, crown to keel


def outline(half, top, bottom, flat, bevel, round_=60.0):
	# A box of a section with its corners cut and rounded, from its crown round
	# by port: (y, b) in 2 * sum(STEPS) columns. flat and bevel: how wide its top
	# and underside stay flat and how far the corners turn, top then underside
	flat = [min(v, half * 0.97) for v in flat]
	corner = np.array([(0, top), (flat[0], top), (half, top - bevel[0]), (half, bottom + bevel[1]), (flat[1], bottom), (0, bottom)], float)
	long = np.linalg.norm(np.diff(corner, axis=0), axis=1)
	rows, last = [], corner[0]
	for k in range(1, 5):
		reach = min(round_, 0.48 * long[k - 1] if k > 1 else 0.9 * long[0], 0.48 * long[k] if k < 4 else 0.9 * long[4])
		p = corner[k] + (corner[k - 1] - corner[k]) / long[k - 1] * reach
		q = corner[k] + (corner[k + 1] - corner[k]) / long[k] * reach
		n = STEPS[2 * k - 2]
		rows += [last + (p - last) * i / n for i in range(n)]
		n = STEPS[2 * k - 1]
		rows += [(1 - t) ** 2 * p + 2 * t * (1 - t) * corner[k] + t * t * q for t in np.arange(n) / n]
		last = q
	rows += [last + (corner[5] - last) * i / STEPS[8] for i in range(STEPS[8])]
	side = np.array(rows)
	return np.vstack([side, [corner[5]], side[:0:-1] * [-1, 1]])


def section(a, grown=0.0):
	# The mast's outline at a station, stood off by `grown`
	a = float(a)
	swell = float(np.interp(a, [-11600, -11200, -10400, -10000, -3700, -2150, -1000, 43], [70, 80, 60, 34, 34, 130, 150, 70]))
	q = outline(float(HALF(a)), float(TOP(a)), float(BOTTOM(a)), [float(FLAT[k](a)) for k in ("top", "bottom")], [float(BEVEL[k](a)) for k in ("top", "bottom")], swell)
	if grown:
		along = np.roll(q, -1, 0) - np.roll(q, 1, 0)
		q = q + np.stack([-along[:, 1], along[:, 0]], -1) / np.linalg.norm(along, axis=1)[:, None] * grown
	return q


def underside(a, y):
	# The height of the mast's lower face at a distance off its middle
	q = section(a)
	half = q[: len(q) // 2 + 1]
	low = half[half[:, 1] < (TOP(a) + BOTTOM(a)) / 2][::-1]
	return float(np.interp(abs(y), low[:, 0], low[:, 1]))


def rod(part, name, a, b, radius, finish, count=12, end=None, along=None):
	# A round bar between two working-frame points, closed at both ends; along:
	# [(share of the way, radius)] in place of the one radius
	a, b = np.array(a, float), np.array(b, float)
	d = (b - a) / np.linalg.norm(b - a)
	u = np.cross(d, [1, 0, 0] if abs(d[0]) < 0.8 else [0, 1, 0])
	u /= np.linalg.norm(u)
	v = np.cross(d, u)
	t = np.arange(count) / count * 2 * math.pi
	rings = np.array([a + (b - a) * k + r * (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v) for k, r in (along or ((0, radius), (1, end or radius)))])
	loft(part, name, metres(rings), finish, closed=True)
	cap(part, name + ".a", metres(rings[0]), finish, metres(rings[1]).mean(0))
	cap(part, name + ".b", metres(rings[-1]), finish, metres(rings[-2]).mean(0))


def block(part, name, corners, finish):
	# A box from its low corner to its high one in the boom's frame, edges bevelled
	(a0, y0, b0), (a1, y1, b1) = corners
	cut = min(a1 - a0, y1 - y0, b1 - b0) * 0.18
	face = lambda inset: [(y0 + inset, b0 + cut), (y0 + inset + cut, b0), (y1 - inset - cut, b0), (y1 - inset, b0 + cut), (y1 - inset, b1 - inset - cut), (y1 - inset - cut, b1 - inset), (y0 + inset + cut, b1 - inset), (y0 + inset, b1 - inset - cut)]
	rings = metres(np.array([place(a, *np.array(face(i)).T) for a, i in ((a0, cut), (a0 + cut, 0), (a1 - cut, 0), (a1, cut))]))
	loft(part, name, rings, finish, closed=True)
	cap(part, name + ".fore", rings[0], finish, rings[1].mean(0))
	cap(part, name + ".aft", rings[-1], finish, rings[-2].mean(0))


def sliced(spec, angles):
	# The rings of a ball about the pivot sliced flat at both sides, at the
	# angles given (up from aft, stowed)
	corner, half = spec["corner"], spec["half"]
	bend = np.linspace(0, math.pi / 2, 5)
	edge = half - corner + corner * np.sin(bend)
	across = np.concatenate([-edge[::-1], np.linspace(corner - half, half - corner, 13)[1:-1], edge])
	sunk = np.concatenate([corner * (1 - np.cos(bend))[::-1], np.zeros(11), corner * (1 - np.cos(bend))])
	profile = np.vstack([[[100, -spec["half"]]], np.stack([np.sqrt(spec["radius"] ** 2 - across ** 2) - sunk, across], -1), [[100, spec["half"]]]])
	t = np.radians(angles)[:, None]
	return np.stack([PIVOT[0] + np.cos(t) * profile[:, 0], np.broadcast_to(profile[:, 1], (len(t), len(profile))), PIVOT[2] + np.sin(t) * profile[:, 0]], -1)


def shell(part, name, spec, angles, finish, inward=False):
	# Such a ball's skin; inward: its inside. Its rings, to close its edges by
	rings = sliced(spec, angles)
	middle = np.radians(np.mean(angles))
	loft(part, name, metres(rings), finish, inside=metres([PIVOT[0] + 100 * math.cos(middle), 0, PIVOT[2] + 100 * math.sin(middle)]), inward=inward)
	return rings


def housing(part, side):
	# The fixed housing: a trough of a section run up into the belly, flared round
	# the root and cut off along the edge the photos show; behind the root a dark
	# recess. side(s): the skin's (distances off the middle, heights) below its waist
	spec = SPEC["housing"]
	edge = np.array(spec["edge"], float)
	fore, front, back = spec["at"][0], 45300.0, spec["back"]
	# columns closest where the edge runs along the housing
	turn = np.linspace(0, 1, 27)
	e = np.unique(np.concatenate([turn, np.linspace(0.42, 0.72, 13)]))
	e = np.concatenate([-e[:0:-1], e]) * math.pi / 2

	def at(s, inset=0.0):
		# points of its section, a station for each column
		s = np.broadcast_to(np.asarray(s, float), e.shape)
		grown = np.sqrt(np.clip(1 - (1 - np.clip((s - fore) / 660, 0, 1)) ** 2, 0, 1))
		flare = shape.ease(s, 45350, 46060)
		w = np.maximum(spec["half"] * grown + (spec["flare"] - spec["half"]) * flare, 6) - inset
		n = 2 / (3.0 - 0.75 * flare)
		keel = shape.KEEL(s)
		low = keel - 8 + (spec["bottom"] - keel + 8) * grown + inset
		y = w * np.sign(np.sin(e)) * np.abs(np.sin(e)) ** n
		skin = np.array([np.interp(abs(v), *side(k)) for v, k in zip(y, s)])
		z = skin + 40 + (low - skin - 40) * np.abs(np.cos(e)) ** n
		return np.stack([s, y, z], -1)

	def cut(share, inset=0.0):
		# a ring part of the way from the front station to the edge
		s = np.full(e.shape, front)
		for _ in range(12):
			s = s * 0.5 + 0.5 * (front + (np.interp(at(s, inset)[:, 2], edge[:, 0], edge[:, 1]) - front) * share)
		return at(s, inset)

	rows = [at(s) for s in np.concatenate([fore + 660 * np.linspace(0, 1, 13) ** 2, np.linspace(44300, front, 5)])]
	rows += [cut(t) for t in np.linspace(0, 1, 13)[1:]]
	middle = metres([(fore + front) / 2, 0, 1500])
	loft(part, "housing", metres(np.array(rows)), "skin", inside=middle, along=2)
	lip = [rows[-1], cut(1.0, 7.0)]
	loft(part, "housing.lip", metres(np.array(lip)), "skin", inside=metres(rows[-3].mean(0)))
	lining = [at(back, 9.0)] + [cut(t, 9.0) for t in np.linspace((back - front) / (46100 - front), 1, 8)[1:]] + [lip[-1]]
	loft(part, "housing.lining", metres(np.array(lining)), "tunnel", inside=metres([45800, 0, -1800]), inward=True)
	wall = lining[0]
	cap(part, "housing.back", metres(wall), "dark", metres([back - 500, 0, -1800]))


def rolling(part):
	# What rolls: the shell below the pivot and the arms that carry its pin
	ball = SPEC["ball"]
	angles = np.linspace(-172, SPEC["cheek"]["fore"] + 14, 21)
	outer = shell(part, "boom.ball", ball, angles, "boom")
	inner = shell(part, "boom.ball.inside", {"radius": ball["radius"] - 8, "half": ball["half"] - 8, "corner": ball["corner"]}, angles, "tunnel", inward=True)
	for k, m in ((0, -1), (-1, 1)):   # its plate's edges: across each end, then round the pin at each side
		t = math.radians(angles[k])
		loft(part, f"boom.ball.edge.{k}", metres(np.stack([outer[k], inner[k]])), "boom", facing=[m * math.sin(t), 0, m * math.cos(t)])
		loft(part, f"boom.ball.eye.{k}", metres(np.stack([outer[:, k], inner[:, k]])), "boom", inside=metres(PIVOT), inward=True)
	s, _, z = PIVOT
	for m in (1, -1):
		rows = [[(x, m * y, h) for y, h in ((230, z - 95), (345, z - 95), (345, z + 95), (230, z + 95))] for x in (45540, s + 60)]
		rows = metres(np.array(rows, float))
		loft(part, f"boom.arm.{m}", rows, "tunnel", closed=True)
		cap(part, f"boom.arm.{m}.end", rows[-1], "tunnel", rows[0].mean(0))
	rod(part, "boom.pin", (s, -350, z), (s, 350, z), 62, "tunnel", 14)


def mast(part):
	# What pitches: the root, the mast and the fairing at its end, one skin
	spec = SPEC["rim"]
	rim = lambda b: np.interp(b, [BOTTOM(-11560) + 30, TOP(-11560) - 10], [spec["bottom"], spec["top"]])
	rings = []
	line = np.concatenate([np.linspace(-11560, -11200, 9), np.linspace(-11140, -10380, 14), np.linspace(-10280, -9900, 4), np.linspace(-9600, -7750, 7), np.linspace(-7550, -6000, 11), np.linspace(-5700, -3700, 8), np.linspace(-3500, -300, 26), np.linspace(-200, -20, 5)])
	for a in line:
		q = section(a)
		t = np.clip((-11200 - a) / 360, 0, 1)
		rings.append(place(a + (rim(q[:, 1]) + 11560) * t, *q.T))
	q = section(43)
	mouth = np.interp(q[:, 1], [BOTTOM(43), TOP(43)], [43, 28])
	rings.append(place(mouth, *q.T))
	loft(part, "boom.mast", metres(np.array(rings)), "boom", closed=True, along=6)
	# its fore end is hollow: lowered all the way, the housing's lip stands inside it
	hollow = SPEC["rim"]["hollow"]
	inside = [section(a, -8.0) for a in (-11560, -11560 + hollow)]
	lining = [rings[0]] + [place(rim(q[:, 1]) + a, *q.T) for q, a in zip(inside, (0, hollow))]
	loft(part, "boom.rim.lining", metres(np.array(lining)), lambda i, j: "boom" if i == 0 else "tunnel", closed=True, inward=True)
	cap(part, "boom.rim", metres(lining[-1]), "tunnel", metres(place(-11000, 0, -450)))
	# the lug on that wall which takes the pin
	block(part, "boom.lug", ((HEART[0] - 95, -170, HEART[2] - 110), (-11500 + hollow, 170, HEART[2] + 110)), "tunnel")
	# its mouth, wide enough inside for what slides into it
	tunnel = SPEC["mouth"]
	inner = lambda half, top, bottom, flat, bevel, round_: outline(half, top, bottom, flat, bevel, round_)
	wall = 7.0
	lip = section(43, -wall)
	hold = inner(tunnel["half"], tunnel["top"], tunnel["bottom"], (110, 100), (60, 70), 50)
	rows = [rings[-1], place(mouth - 1, *lip.T), place(-240, *(lip * 0.6 + hold * 0.4).T), place(-620, *hold.T), place(-tunnel["depth"], *hold.T)]
	rows = metres(np.array(rows))
	loft(part, "boom.mouth", rows, lambda i, j: "boom" if i == 0 else "tunnel", closed=True, inward=True)
	cap(part, "boom.mouth.back", rows[-1], "dark", rows[-1].mean(0) + [1, 0, 0])
	cheek = SPEC["cheek"]
	angles = np.linspace(cheek["fore"], 4, 11)
	outer = shell(part, "boom.cheek", cheek, angles, "boom")
	under = sliced({**SPEC["ball"], "radius": SPEC["ball"]["radius"] - 3, "half": SPEC["ball"]["half"] - 3}, angles)
	t = math.radians(cheek["fore"])   # the step down into the ball it laps: at its fore edge, then round the pin at each side
	loft(part, "boom.cheek.edge", metres(np.stack([outer[0], under[0]])), "boom", facing=[-math.sin(t), 0, -math.cos(t)])
	for k in (0, -1):
		loft(part, f"boom.cheek.eye.{k}", metres(np.stack([outer[:, k], under[:, k]])), "boom", inside=metres(PIVOT), inward=True)


def strakes(part):
	# The two strips of round holes under it: on the mast's flat they lie against
	# it, and where its fairing's corners round away they stand out as fences
	spec = SPEC["strakes"]
	half, wide = shape.curved(spec["half"]), shape.curved(spec["wide"])
	fore, aft = spec["at"]
	for m in (1, -1):
		rows = []
		for a in np.concatenate([[fore, fore + 40], np.linspace(fore + 200, -3800, 11), np.linspace(-3600, aft - 60, 22), [aft]]):
			outer = float(half(a))
			y = np.linspace(outer - float(wide(a)), outer, 5)
			b = underside(a, y[0]) - (1 if a == fore else spec["proud"]) + (y - y[0]) * 0.1
			rows.append(place(a, m * np.concatenate([y, y[::-1]]), np.concatenate([b, b[::-1] + spec["thick"]])))
		name, rows = f"boom.strake.{'port' if m > 0 else 'starboard'}", metres(np.array(rows))
		loft(part, name, rows, "strake", closed=True, along=3)
		cap(part, name + ".fore", rows[0], "strake", rows[1].mean(0))
		cap(part, name + ".aft", rows[-1], "strake", rows[-2].mean(0))


def carried(part):
	# What the mast carries: the raised strap, the small covers, the strut, the
	# cable's fitting and the uplock's block and lug
	spec = SPEC["saddle"]
	columns = section(np.mean(spec["at"]))[:, 1] > spec["low"]
	n = int(columns[: len(columns) // 2].sum())
	order = np.concatenate([np.arange(-n + 1, 0), np.arange(0, n)])
	rows = [place(a, *section(a, grown)[order].T) for a, grown in ((spec["at"][0], -3), (spec["at"][0] + 14, spec["proud"]), (np.mean(spec["at"]), spec["proud"]), (spec["at"][1] - 14, spec["proud"]), (spec["at"][1], -3))]
	rows = np.array(rows)
	low = (rows[:, :1] + (rows[:, :1] - rows[:, 1:2]) * 0.01) * [1, 0.93, 1], (rows[:, -1:] + (rows[:, -1:] - rows[:, -2:-1]) * 0.01) * [1, 0.93, 1]
	loft(part, "boom.saddle", metres(np.concatenate([low[0], rows, low[1]], 1)), "boom", inside=metres(place(np.mean(spec["at"]), 0, -350)))
	spec = SPEC["vents"]
	long, tall, proud = spec["size"]
	for k, b in enumerate(spec["heights"]):
		for m in (1, -1):
			w = float(HALF(spec["at"]))
			x = np.array([(-0.5, 0.36, -0.1), (-0.34, 0.5, 0.75), (0.1, 0.5, 1.0), (0.5, 0.42, 0.5)])
			rows = np.array([[place(spec["at"] + long * u, m * (w + proud * h * v - 3), b + tall * wide * c) for c, v in ((-1, 0), (-0.8, 0.8), (0, 1), (0.8, 0.8), (1, 0))] for u, wide, h in x])
			loft(part, f"boom.vent.{k}.{m}", metres(rows), "boom", inside=metres(place(spec["at"], 0, b)))
			end = rows[-1]
			cap(part, f"boom.vent.{k}.{m}.end", metres(end), "tunnel", metres(place(spec["at"], m * w, b)))
	spec = SPEC["strut"]
	foot, top = (np.array([s, 0, z], float) for s, z in (spec["foot"], spec["top"]))
	body, stem, tip = spec["radius"]
	up = (top - foot) / np.linalg.norm(top - foot)
	rod(part, "boom.strut", foot - up * 55, foot + (top - foot) * 0.56, body, "boom", 16, along=((0, body * 1.5), (0.16, body * 1.5), (0.18, body), (0.9, body), (0.92, body * 1.18), (1, body * 1.18)))
	rod(part, "boom.strut.stem", foot + (top - foot) * 0.55, foot + (top - foot) * 0.93, stem, "steel", 14)
	rod(part, "boom.strut.tip", foot + (top - foot) * 0.91, top, tip, "strip", 14, along=((0, tip * 0.8), (0.3, tip), (0.75, tip), (1, tip * 0.55)))
	a, _, b = own([SPEC["cable"]["fitting"][0], 0, SPEC["cable"]["fitting"][1]])
	block(part, "boom.fitting", ((a - 55, -26, float(TOP(a)) - 12), (a + 55, 26, float(TOP(a)) + 34)), "strip")
	rod(part, "boom.eye", place(a, 0, float(TOP(a)) + 20), place(a + 18, 0, float(TOP(a)) + 74), 20, "steel", 10)
	long, wide, tall = SPEC["uplock"]["size"]
	a, _, _ = own([SPEC["uplock"]["block"][0], 0, SPEC["uplock"]["block"][1]])
	block(part, "boom.uplock", ((a - long / 2, -wide / 2, float(TOP(a)) - 20), (a + long / 2, wide / 2, float(TOP(a)) + tall)), "boom")
	a, _, _ = own([SPEC["uplock"]["lug"][0], 0, SPEC["uplock"]["lug"][1]])
	t = np.linspace(0, math.pi, 7)
	side = np.vstack([[[a - 62, float(TOP(a)) - 24]], np.stack([a - 24 * np.cos(t), float(TOP(a)) + 52 + 22 * np.sin(t)], -1), [[a + 62, float(TOP(a)) - 24]]])
	rings = metres(np.array([place(side[:, 0], y, side[:, 1]) for y in (-15, 15)]))
	loft(part, "boom.lug.eye", rings, "strip", closed=True)
	for k in (0, 1):
		cap(part, f"boom.lug.eye.{k}", rings[k], "strip", rings[1 - k].mean(0))


def tube(part):
	# What slides: the tube, its dark strips, the fairing at its end and the
	# collar the nozzle's ball joint stands in
	spec, rails, fairing = SPEC["tube"], SPEC["rails"], SPEC["fairing"]
	red, middle = spec["red"], spec["centre"]
	ring = lambda a, half, tall, rise=0.0, bevel=20.0, round_=22.0: place(a, *(outline(half, middle + rise + tall, middle + rise - tall, (half - bevel, half - bevel), (bevel, bevel), round_)).T)
	stations = np.concatenate([[spec["inner"]], np.linspace(red - 3000, red + 1360, 9)])
	rows = metres(np.array([ring(a, spec["half"], spec["tall"]) for a in stations]))
	loft(part, "boom.tube", rows, "pole", closed=True, along=3)
	cap(part, "boom.tube.inner", rows[0], "tunnel", rows[1].mean(0))
	for name, m in (("top", 1), ("bottom", -1)):
		a0, a1 = (red + v for v in rails[name])
		b = middle + m * spec["tall"]
		w, h = rails["half"], rails["tall"]
		rows = metres(np.array([place(a, np.array([-w, -w, w, w]), b + m * np.array([-4, up, up, -4])) for a, up in ((a0, 0), (a0 + 20, h), ((a0 + a1) / 2, h), (a1 - 20, h), (a1, 0))]))
		loft(part, f"boom.rail.{name}", rows, "strip", inside=metres(place((a0 + a1) / 2, 0, b - m * 100)))
	long, up = rails["lump"]
	b = middle + spec["tall"]
	for k in range(int((rails["top"][1] - rails["top"][0]) // rails["pitch"]) + 1):
		a = red + rails["top"][1] - 60 - k * rails["pitch"]
		block(part, f"boom.lump.{k}", ((a - long / 2, -rails["half"] - 7, b + 2), (a + long / 2, rails["half"] + 7, b + up + 2)), "strip")
	rows = [ring(red + a, tall * 0.93, tall, rise, tall * 0.36, tall * 0.3) for a, tall, rise in fairing["profile"]]
	rows = [ring(red + fairing["profile"][0][0], spec["half"] - 4, spec["tall"] - 4, 0, 20, 22)] + rows
	end = np.array(rows[-1])
	centre = end.mean(0)
	rows += [centre + (end - centre) * 0.55]
	loft(part, "boom.fairing", metres(np.array(rows)), "white", closed=True, along=2)
	# the shaft, the split collar and the hose round the ball joint
	nozzle = SPEC["nozzle"]
	base, long, b = red + nozzle["at"], nozzle["length"], middle + nozzle["rise"]
	at = lambda x: place(base + x * long, 0, b)
	fore, aft, wide = nozzle["collar"]
	rod(part, "boom.shaft", at(-0.52), at(fore + 0.02), nozzle["neck"] * long, "strip", 24)
	for k in (0, 1):   # its two halves, a slot between them each side
		t = np.linspace(-1, 1, 13) * math.radians(83) + (math.pi / 2 if k == 0 else -math.pi / 2)
		half = lambda x, r: place(base + x * long, r * long * np.cos(t), b + r * long * np.sin(t))
		rows = metres(np.array([half(fore, wide * 0.6), half(fore, wide * 0.95), half(fore + 0.012, wide), half(aft - 0.012, wide), half(aft, wide * 0.95), half(aft, wide * 0.6)]))
		loft(part, f"boom.collar.{k}", rows, "steel", inside=metres(at((fore + aft) / 2)))
		for j, inside in ((0, 1), (-1, -2)):   # the slot's walls
			cap(part, f"boom.collar.{k}.wall.{j}", rows[:, j], "steel", rows[:, inside].mean(0))
	rod(part, "boom.collar.core", at(fore + 0.015), at(aft - 0.015), wide * 0.86 * long, "strip", 24)
	rod(part, "boom.hose", at(aft - 0.03), at(nozzle["joint"]), nozzle["hose"] * long, "strip", 24, along=((0, nozzle["hose"] * long), (0.6, nozzle["hose"] * long), (1, nozzle["hose"] * long * 0.93)))


def nozzle(part):
	# The nozzle, turning on its ball joint
	spec = SPEC["nozzle"]
	base, long, b = SPEC["tube"]["red"] + spec["at"], spec["length"], SPEC["tube"]["centre"] + spec["rise"]
	t = np.arange(32) / 32 * 2 * math.pi
	ring = lambda x, r: place(base + x * long, r * long * np.sin(t), b + r * long * np.cos(t))
	profile = [tuple(row) for row in spec["profile"]]
	fore, aft = spec["latch"]
	out = []
	for (x0, r0, _), (x1, r1, wears) in zip(profile[:-1], profile[1:]):   # a ring at the latches' ends too
		for x in (fore, aft):
			if x0 < x < x1:
				out.append((x, r0 + (r1 - r0) * (x - x0) / (x1 - x0), wears))
		out.append((x1, r1, wears))
	out = [profile[0]] + out
	side = np.abs(np.abs((t + math.pi / 32) - math.pi) - math.pi / 2) < math.radians(20)   # the columns the latches' windows take, each side
	dark = lambda i, j: "dark" if side[j] and fore - 1e-6 <= out[i][0] and out[i + 1][0] <= aft + 1e-6 else out[i + 1][2]
	rows = metres(np.array([ring(x, r) for x, r, _ in out]))
	loft(part, "boom.nozzle", rows, dark, closed=True)
	cap(part, "boom.nozzle.root", rows[0], "white", rows[1].mean(0))
	radius, deep = spec["bore"]
	last = out[-1]
	rows = metres(np.array([ring(last[0], last[1]), ring(last[0], radius), ring(last[0] - deep, radius)]))
	loft(part, "boom.bore", rows, lambda i, j: "steel" if i == 0 else "dark", closed=True, inward=True)
	cap(part, "boom.bore.end", rows[-1], "dark", metres(place(base, 0, b)))
	rod(part, "boom.joint", place(base + (spec["joint"] - 0.02) * long, 0, b), place(base + 4, 0, b), spec["hose"] * long * 0.96, "strip", 24)
	for m in (1, -1):   # each window's latch, a little inside the bore's line
		y = 0.128 * long
		block(part, f"boom.latch.{m}", ((base + (fore + 0.03) * long, min(m * (y - 14), m * (y + 2)), b - 13), (base + (aft - 0.03) * long, max(m * (y - 14), m * (y + 2)), b + 13)), "steel")


def rudder(part, port, chordwise):
	# A ruddevator with the dark fairing round its spindle
	spec, hub = SPEC["rudder"], SPEC["hub"]
	name, m = ("left", 1) if port else ("right", -1)
	x, up = chordwise(13)
	(a0, a1), (b0, b1) = (np.array(spec[k], float) for k in ("root", "tip"))
	rows = []
	for t in (0.0, 0.5, 0.97, 1.0):
		fore, aft = a0 + (b0 - a0) * t, a1 + (b1 - a1) * t
		chord = np.linalg.norm(aft - fore)
		normal = np.cross(aft - fore, b0 - a0)
		normal /= np.linalg.norm(normal)
		thick = spec["thick"] * chord * (0.5 if t == 1 else 1)
		rows.append(fore + (aft - fore) * x[:, None] + normal * (up * thick * shape.symmetric(x) / 2)[:, None])
	rows = metres(np.array(rows) * [1, m, 1])
	loft(part, f"boom.rudder.{name}", rows, "rudder", closed=True, round_=2)
	cap(part, f"boom.rudder.{name}.tip", rows[-1], "rudder", rows[0].mean(0))
	cap(part, f"boom.rudder.{name}.root", rows[0], "rudder", rows[-1].mean(0))
	foot, end = spindle(port)
	along = (a1 - a0) / np.linalg.norm(a1 - a0) * [1, m, 1]
	out = (end - foot) / np.linalg.norm(end - foot)
	over = np.cross(out, along)
	t = np.arange(16) / 16 * 2 * math.pi
	middle = foot - out * hub["half"] * 0.55 - along * hub["long"] * 0.06
	rows = [middle + along * hub["long"] * u + (np.cos(t)[:, None] * over * hub["tall"] / 2 + np.sin(t)[:, None] * out * hub["half"]) * r for u, r in ((-0.5, 0.2), (-0.46, 0.45), (-0.32, 0.86), (-0.12, 1.0), (0.12, 1.0), (0.32, 0.86), (0.46, 0.45), (0.5, 0.2))]
	rows = metres(np.array(rows))
	loft(part, f"boom.hub.{name}", rows, "rudder", closed=True)
	cap(part, f"boom.hub.{name}.fore", rows[0], "rudder", rows[1].mean(0))
	cap(part, f"boom.hub.{name}.aft", rows[-1], "rudder", rows[-2].mean(0))
	rod(part, f"boom.spindle.{name}", foot - out * 330, foot, hub["spindle"], "rudder", 16)


def spindle(port):
	# The axis a ruddevator turns on: its root's end and its tip's
	spec = SPEC["rudder"]
	(a0, a1), (b0, b1) = (np.array(spec[k], float) for k in ("root", "tip"))
	aft = spec["axis"]
	return tuple((a * (1 - aft) + b * aft) * [1, 1 if port else -1, 1] for a, b in ((a0, a1), (b0, b1)))


def build(parts, chordwise):
	# Every moving part, each on its node
	rolling(parts["boom_roll"])
	mast(parts["boom_pitch"])
	strakes(parts["boom_pitch"])
	carried(parts["boom_pitch"])
	tube(parts["boom_tube"])
	nozzle(parts["boom_nozzle"])
	for port in (True, False):
		rudder(parts[f"boom_rudder_{'left' if port else 'right'}"], port, chordwise)


def joint():
	# The nozzle's ball joint, stowed
	spec = SPEC["nozzle"]
	return place(SPEC["tube"]["red"] + spec["at"] + spec["joint"] * spec["length"], 0, SPEC["tube"]["centre"] + spec["rise"])


def tip():
	# The nozzle's end, stowed
	spec = SPEC["nozzle"]
	return place(SPEC["tube"]["red"] + spec["at"] + spec["profile"][-1][0] * spec["length"], 0, SPEC["tube"]["centre"] + spec["rise"])


def fitting():
	# Where the hoist's cable takes hold of the mast, stowed
	a = own([SPEC["cable"]["fitting"][0], 0, SPEC["cable"]["fitting"][1]])[0]
	return place(a + 18, 0, float(TOP(a)) + 74)
