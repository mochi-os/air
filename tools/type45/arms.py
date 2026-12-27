# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's guns on their mounts, each as a part that trains and a part that
# elevates, drawn at rest in the ship's axes. mounts() gives every one with its
# pivot, trunnion and muzzles for the points file.
import importlib.util
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import ship as S
from kit import _slab, _studs, ladder
from shape import Face, Mesh, UP, area, box, inset, lathe, loft, pierced, plate, prism, rectangle, sweep, tube, turn, unit

L = S.L
PORT = S.PORT
FORD = Path(__file__).resolve().parent.parent / "ford"
PHALANX = json.loads((FORD / "facts.json").read_text())["layout"]["weapons"]["kinds"]["phalanx"]   # its sizes, as measured for the Ford's


def flat_face(corners, middle):
	# A face through corners of one plane, turned away from a point inside
	n = np.cross(np.subtract(corners[1], corners[0]), np.subtract(corners[2], corners[0]))
	return Face(corners[0], n if n @ (np.mean(corners, axis=0) - middle) > 0 else -n)


def skin(corners, middle, holes=(), paint="grey"):
	face = flat_face(corners, middle)
	q = [face.flat(p) for p in corners]
	return face.sheet(q if area(q) > 0 else q[::-1], [[face.flat(p) for p in h] for h in holes], paint)


# --- the 4.5 inch gun -------------------------------------------------------

def gun():
	g, train, laid = L["gun"], Mesh(), Mesh()
	c = {k: np.array(v, float) for k, v in g["corners"].items()}
	x0 = g["axis"][0]
	inside = np.array([51.7, 10.2, 0])
	slot, high, low = g["slot"]
	quads = [("roof_aft", "roof_fore", "crease_fore", "crease_aft"), ("roof_aft", "crease_aft", "rear"), ("roof_fore", "brow", "crease_fore"), ("brow", "nose", "crease_fore"), ("crease_aft", "crease_fore", "nose", "belt_aft"), ("belt_aft", "nose", "foot_fore", "foot_aft"), ("rear", "crease_aft", "belt_aft", "foot_aft", "rear_foot")]
	for names in quads:
		p = [c[n] for n in names]
		# the plates are flat to a few millimetres only: fans of triangles from the first corner
		half = S.facing(Mesh().add(p, [(0, i, i + 1) for i in range(1, len(p) - 1)]), lambda m: m - inside)
		train += half + half.mirrored()
	pair = lambda n: (c[n], c[n] * PORT)
	for a, b in (("roof_aft", "roof_fore"), ("roof_aft", "rear"), ("rear", "rear_foot")):
		train += skin([pair(a)[0], pair(b)[0], pair(b)[1], pair(a)[1]], inside)
	train += S.facing(Mesh().add([c[n] * s for n in ("rear_foot", "foot_aft", "foot_fore") for s in (1, PORT)], [(0, 2, 4, 5, 3, 1)], "dark"), lambda m: -UP)
	# the front, open down its middle for the barrel
	on = lambda a, b, y: a + (b - a) * (y - a[1]) / (b[1] - a[1])
	line = [on(c["roof_fore"], c["brow"], high), c["brow"], on(c["brow"], c["nose"], low)]
	middle = lambda p, s: np.array([p[0], p[1], s * slot])
	for s in (1, -1):
		k = np.array([1, 1, s])
		train += S.facing(Mesh().add([c["roof_fore"] * k, c["brow"] * k, middle(c["brow"], s), middle(c["roof_fore"], s)], [(0, 1, 2, 3)]), lambda m: (1, 1, 0))
		train += S.facing(Mesh().add([c["brow"] * k, c["nose"] * k, middle(c["nose"], s), middle(c["brow"], s)], [(0, 1, 2, 3)]), lambda m: (1, 0.2, 0))
		train += S.facing(Mesh().add([c["nose"] * k, c["foot_fore"] * k, middle(c["foot_fore"], s), middle(c["nose"], s)], [(0, 1, 2, 3)]), lambda m: (1, 0, 0))
	bar = lambda p, q: S.facing(Mesh().add([middle(p, 1), middle(q, 1), middle(q, -1), middle(p, -1)], [(0, 1, 2, 3)]), lambda m: (1, 0.3, 0))
	train += bar(c["roof_fore"], line[0]) + bar(line[2], c["nose"]) + bar(c["nose"], c["foot_fore"])
	deep = 51.9
	walls = line + [np.array([deep, low + 0.02, 0]), np.array([deep, high, 0])]
	hole = np.array([52.7, 10.8, 0])
	for s in (1, -1):
		train += S.facing(Mesh().add([middle(p, s) for p in walls], [tuple(range(5))]), lambda m: (0, 0, -m[2]))
	for p, q in zip(walls[2:], walls[3:] + walls[:1]):
		train += S.facing(Mesh().add([middle(p, 1), middle(q, 1), middle(q, -1), middle(p, -1)], [(0, 1, 2, 3)], "dark"), lambda m: hole - m)
	# the sight's hood low on the front's port side
	nose = flat_face([c["brow"], c["nose"], c["nose"] * PORT], inside)
	u, v = nose.flat(c["nose"] + (0, 0.28, -c["nose"][2] - 0.62))
	train += nose.slab(rectangle(u - 0.13, v - 0.16, u + 0.13, v + 0.16), 0.24, 0.02) + nose.slab(rectangle(u - 0.1, v - 0.13, u + 0.1, v + 0.13), 0.245, 0.0, "dark")
	# the bolted flap low on each side, the row of bolts along the foot
	for s in (1, -1):
		k = np.array([1, 1, s])
		low_ = flat_face([c["belt_aft"] * k, c["nose"] * k, c["foot_aft"] * k], inside)
		at = lambda x, y: low_.flat(low_.origin + (x - low_.origin[0], y - low_.origin[1], -((x - low_.origin[0]) * low_.normal[0] + (y - low_.origin[1]) * low_.normal[1]) / low_.normal[2]))
		q = [at(*p) for p in ((52.75, 9.62), (53.72, 9.6), (53.72, 8.93), (52.75, 8.93))]
		q = q if area(q) > 0 else q[::-1]
		# the plating under it is flat to 8 mm only, so it stands well off it
		train += low_.slab(q, 0.025, 0.0) + _studs(low_, inset(q, 0.04), 0.13, 0.012, 0.025)
		train += _studs(low_, [at(50.2, 8.85), at(53.8, 8.85)], 0.27, 0.014, 0.0, False)
	# the back: its door, the ladder up it and over the roof, the grab rail round the hatch
	back = flat_face([c["rear"], c["rear_foot"], c["rear"] * PORT], inside)
	(ul, vl), (uh, vh) = back.flat((49.5, 8.86, 0.5)), back.flat((49.32, 10.4, -0.52))
	from foredeck import watertight
	seam = rectangle(min(ul, uh), vl, max(ul, uh), vh, 0.07, 3)
	train += back.ring(seam, inset(seam, 0.018), 0.014, 0.0) + back.slab(inset(seam, 0.03), 0.022, 0.0)
	for t in (0.2, 0.75):
		v = vl + (vh - vl) * t
		train += back.slab(rectangle(min(ul, uh) - 0.12, v - 0.05, min(ul, uh) + 0.1, v + 0.05), 0.06, 0.0, "dark")
	rungs = lambda face, foot, top: ladder_(face, *sorted(face.flat((0, 0, z))[0] for z in (-0.1, 0.24)), foot, top)   # (hamburg_stern, cast on the slope)
	train += rungs(back, vl + 0.2, vh - 0.05)
	slope = flat_face([c["roof_aft"], c["rear"], c["roof_aft"] * PORT], inside)
	(_, v0), (_, v1) = slope.flat(c["rear"]), slope.flat(c["roof_aft"])
	train += rungs(slope, v0 + 0.12, v1 + 0.1)
	r = [(50.35, 0.45), (50.5, 0.55), (51.75, 0.55), (51.9, 0.42), (51.9, -0.42), (51.75, -0.55), (50.5, -0.55), (50.35, -0.45)]
	top = c["roof_aft"][1]
	train += sweep([(x, top + 0.12, z) for x, z in r], 0.018, 6, "dark")
	for x in (50.5, 50.92, 51.33, 51.75):
		for s in (1, -1):
			train += tube((x, top - 0.02, s * 0.55), (x, top + 0.12, s * 0.55), 0.014, segments=6, paint="dark")
	hatch = rectangle(50.45, -0.44, 51.8, 0.44, 0.06, 3)
	train += prism([tuple(p) for p in hatch], top - 0.01, top + 0.03)
	# the ring it turns on, over the fixed plinth
	r, foot = g["ring"]
	train += lathe((x0, 0, 0), UP, [(foot + 0.12, r - 0.06), (c["foot_aft"][1] - 0.12, r - 0.06), (c["foot_aft"][1] - 0.12, r + 0.02), (c["foot_aft"][1] + 0.02, r + 0.02)], 48, "dark")
	fixed = lathe((x0, 0, 0), UP, [(foot - 0.04, r + 0.08), (foot + 0.1, r + 0.08), (foot + 0.13, r - 0.02), (foot + 0.13, r - 0.1)], 48)
	a, b, half, high_ = g["plinth"]
	deck = lambda x: S.KNUCKLE(x)[0]
	cut = 0.5
	plan = lambda k: [(b - k, half - cut), (b - k, -half + cut), (b - cut, -half + k), (a + cut, -half + k), (a + k, -half + cut), (a + k, half - cut), (a + cut, half - k), (b - cut, half - k)]
	fixed += loft([[(x, deck(x) - 0.03, z) for x, z in plan(0.0)], [(x, foot, z) for x, z in plan(0.22)]])
	# the barrel, with its sleeve half way and the jacket at its root
	tx, ty = g["trunnion"]
	at = lambda x, y=0.0, z=0.0: (x, ty + y, z)
	bore, rows = g["bore"], g["barrel"]
	profile = [(x - tx, r) for x, r in rows]
	end = profile[-1][0]
	tones = ["brass"] + ["black"] * 6 + ["grey", "grey", "dark", "dark"]
	laid += lathe(at(tx), (1, 0, 0), profile + [(end, bore), (end - 0.4, bore - 0.004)], 24, tones)
	laid += lathe(at(tx), (1, 0, 0), [(0.35, 0.2), (1.35, 0.2), (1.42, 0.175), (profile[0][0] + 0.03, 0.175)], 24)
	laid += box(at(52.35, 0.02), (1.1, 0.74, 0.44)) + box(at(52.75, 0.45), (0.9, 0.16, 0.44))
	return {"name": "gun", "weapon": "gun_114", "train": train, "elevation": laid, "fixed": fixed, "pivot": (x0, foot, 0), "trunnion": (tx, ty, 0), "axis": (0, 0, 1), "heading": 0,
		"muzzles": [at(rows[-1][0])], "travel": g["travel"]}


def ladder_(face, u0, u1, v0, v1):
	made = ladder(face, u0, u1, v0, v1, 0.11)
	made.paints = ["dark"] * len(made.paints)
	return made


# --- the 20 mm Phalanx -------------------------------------------------------

def stand(part, at, heading):
	# A part shaped facing forward about its own axis, stood at its place and turned to port
	return part.moved(turn(UP, heading)).moved(by=at)


def placed(name, weapon, q, at, heading, fixed, train, laid, muzzles, more=None):
	# A mount in the ship's axes from its parts in its own
	r, at = turn(UP, heading), np.array(at, float)
	where = lambda p: tuple(map(float, r @ np.asarray(p, float) + at))
	return {"name": name, "weapon": weapon, "fixed": fixed.moved(by=at), "train": stand(train, at, heading), "elevation": stand(laid, at, heading), "pivot": tuple(map(float, at)), "trunnion": where(q["trunnion"]),
		"axis": tuple(map(float, r @ np.array([0, 0, 1.0]))), "heading": heading, "muzzles": [where(m) for m in muzzles], "travel": q["travel"]}


def truss(face, corners, bars, wide=0.055, thick=0.02):
	# An open frame in a face: its edges and the bars across it
	c = [np.array(p, float) for p in corners]
	c = c if area(c) > 0 else c[::-1]
	mesh = face.ring(c, inset(c, wide), thick, thick)
	for a, b in bars:
		d = unit(np.append(np.subtract(b, a), 0))[:2]
		n = np.array([-d[1], d[0]]) * wide / 2
		mesh += face.slab([np.array(a) - n, np.array(b) - n, np.array(b) + n, np.array(a) + n], thick * 0.9, thick * 0.9)
	return mesh


def drilled(face, outline, holes, thick, paint):
	# A flat plate cut through, centred on its plane: `face` its origin and two directions, a hole its corners or [x, y, radius]
	o, u, v = (np.array(w, float) for w in face)
	round_ = lambda x, y, r: [(x + r * math.cos(k * math.pi / 6), y + r * math.sin(k * math.pi / 6)) for k in range(12)]
	loops = [round_(*h) if isinstance(h[0], (int, float)) else h for h in holes]
	flat, triangles = pierced(outline, loops)
	n, up = len(flat), np.cross(u, v)
	walls, first = [], 0
	for loop in [outline, *loops]:
		m = len(loop)
		walls += [(first + i, first + (i + 1) % m, n + first + (i + 1) % m, n + first + i) for i in range(m)]
		first += m
	return Mesh().add([o + u * x + v * y + up * h for h in (-thick / 2, thick / 2) for x, y in flat], [q[::-1] for q in triangles] + [tuple(n + i for i in q) for q in triangles] + walls, paint).outward()


def drawn(piece, paint):
	# One of the Ford's pieces (ford/build.py shape()) as a mesh
	kind = piece["kind"]
	if kind == "solid":
		rings = piece["rings"]
		return loft(rings + rings[:1], paint, piece["smooth"], (False, False)).outward() if piece["closed"] else loft(rings, paint, piece["smooth"])
	if kind == "turned":
		if not piece.get("closed"):
			return lathe(piece["centre"], piece["axis"], piece["profile"], piece["segments"], paint)
		mesh = lathe(piece["centre"], piece["axis"], piece["profile"] + piece["profile"][:1], piece["segments"], paint)
		for each in (mesh.faces, mesh.paints, mesh.smooth):
			del each[-2:]   # a band has no ends to close
		return mesh
	if kind == "sweep":
		return sweep(piece["path"], piece["radius"], piece["segments"], paint)
	if kind == "cylinder":
		return tube(piece["base"], piece["end"], piece["radius"], segments=piece["segments"], paint=paint)
	if kind == "pierced":
		return drilled(piece["face"], piece["points"], piece["holes"], piece["thickness"], paint)
	raise ValueError(f"no such piece: {kind}")


def phalanx():
	# The Mk 15 1B as measured for the Ford's (ford/arms.py phalanx()), facing +x with its foot at 0, in the paints Defender's wears (flickr-52942491470,
	# flickr-45654067482): the mount a darker grey than the ship, the drum and the camera white, the camera's long box pale green
	held = sys.modules.pop("mast", None)
	sys.path.insert(0, str(FORD))
	try:
		spec = importlib.util.spec_from_file_location("ford_arms", FORD / "arms.py")
		module = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(module)
	finally:
		sys.path.remove(str(FORD))
		sys.modules.pop("mast", None)
		if held:
			sys.modules["mast"] = held
	mount, out, boxed, doors = module.phalanx(PHALANX), {}, 0, 0
	for part in ("fixed", "train", "elevation"):
		out[part] = Mesh()
		for piece in mount[part]:
			if piece["paint"] == "brown":
				continue   # the Ford's worn corners
			mesh = drawn(piece, piece["paint"])
			low, high = np.min(mesh.points, axis=0), np.max(mesh.points, axis=0)
			if part == "train" and abs(low[1] - 0.5) < 0.005 and abs(high[1] - 1.11) < 0.005:
				doors += 1   # one tall door in each arm, where Defender has two
				continue
			paint = {"grey": "cap", "chock": "cap", "room": "dark", "radome": "white", "blue": "satellite"}.get(piece["paint"], piece["paint"])
			if part == "elevation" and piece["paint"] == "grey" and low[1] > PHALANX["flanges"][0] - 0.03:
				box_ = high[2] < -0.44 and high[1] < 2.06
				boxed += box_
				paint = "satellite" if box_ else "white"
			if piece["paint"] == "dark" and low[0] > 0.9 and high[2] < 0.12 and low[2] > -0.12:
				paint = "black"   # the barrels and their sleeve
			mesh.paints = [paint] * len(mesh.paints)
			if boxed:
				# the camera comes last. Defender's is shorter, and hung higher and farther aft
				body = low[1] > 2.2 and high[1] < 2.65 and piece["paint"] in ("white", "dark", "glass")
				mesh.points = [np.array([(q[0] - 0.115) * 0.71 + 0.055 if body else q[0] - 0.12, q[1] + 0.15, q[2]]) for q in mesh.points]
			out[part] += mesh
	assert (boxed, doors) == (2, 2), f"the camera's box and the arms' doors are not where they were: {boxed}, {doors}"
	arm = Face((0, 0, 0.905), (0, 0, 1))
	half = arm.slab(rectangle(-0.196, 0.684, 0.215, 1.12, 0.03), 0.015, 0.01, "cap") + arm.slab(rectangle(-0.187, 0.3, 0.2, 0.585, 0.02), 0.015, 0.01, "cap")
	for a, b in (((0.01, 0.35), (0.01, 0.52)), ((-0.08, 0.93), (0.1, 0.93))):
		half += sweep([(*a, 0.915), (*a, 0.955), (*b, 0.955), (*b, 0.915)], 0.01, 6, "cap")
	out["train"] += half.both()
	return out, mount["trunnion"], mount["muzzles"]


def cannon(side):
	# The Phalanx on the base the Royal Navy stands it on: class-104 from ahead, class-105 and 089 from the side, class-098 from behind
	q = L["cannon"]
	x, y, z = q["at"]
	deep, broad, thick = q["table"]
	# the table on its four mounts, over a trunk down to the deck
	fixed, foot = Mesh(), S.S["deck"] - y
	corner = lambda k, h: [(a * (deep / 2 - k), h, b * (broad / 2 - k)) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
	fixed += loft([[(a * deep / 2 * s, h, b * broad / 2 * t) for a, b, s, t in ((1, 1, 1, 0.62), (1, -1, 1, 0.62), (1, -1, 0.7, 1), (-1, -1, 0.7, 1), (-1, -1, 1, 0.62), (-1, 1, 1, 0.62), (-1, 1, 0.7, 1), (1, 1, 0.7, 1))] for h in (-thick, 0.0)], "cap")
	fixed += loft([corner(0.06, foot - 0.02), corner(0.06, -thick - 0.14)], "cap")
	for a in (1, -1):
		for b in (1, -1):
			fixed += lathe((a * (deep / 2 - 0.2), 0, b * (broad / 2 - 0.2)), UP, [(-thick - 0.16, 0.15), (-thick - 0.02, 0.15), (-thick + 0.01, 0.11)], 16, "dark")
	w = q["locker"]
	fixed += loft([[(a * w[0] / 2, h, (-w[3] - (0 if b > 0 else w[1])) * -side) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for h in (foot - 0.02, w[2] - y)]).outward()
	made, trunnion, muzzles = phalanx()
	fixed += made["fixed"]
	train, laid = made["train"], made["elevation"]
	# the radiation placard at the top of each arm's front
	front = lambda v: 0.298 + 0.212 * (1.606 - v)
	for s in (1, -1):
		card = lambda a, b, c, d: [(front(v), v, s * 0.774 + w) for v, w in ((a, c), (a, d), (b, d), (b, c))]
		train += plate(card(1.385, 1.585, -0.1, 0.1), (1, 0.212, 0), 0.004, 0.01, "white") + plate(card(1.395, 1.485, -0.09, 0.09), (1, 0.212, 0), 0.007, 0.01, "warning")
	return placed(f"cannon_{'starboard' if side < 0 else 'port'}", "phalanx", {**q, "trunnion": trunnion}, (x, y, z * -side), q["heading"][0 if side > 0 else 1], fixed, train, laid, muzzles)


# --- the 30 mm guns ----------------------------------------------------------

def machine_gun(side):
	# class-098 on its left, 095 and 118 on its right, 101 from its rear quarter
	q = L["machine_gun"]
	x, y, z = q["at"]
	tx, ty, _ = q["trunnion"]
	fixed = lathe((0, 0, 0), UP, [(-0.03, 0.72), (0.0, 0.72), (0.16, 0.58), (0.19, 0.58)], 40, "dark")
	ring = 0.545
	fixed += lathe((0, 0, 0), UP, [(0.17, ring), (0.2, ring + 0.02), (0.23, ring), (0.48, ring), (0.5, ring + 0.02), (0.53, ring + 0.02), (0.54, ring - 0.05)], 10, "grey", False, phase=0.0)
	for k in range(10):
		a = 2 * math.pi * (k + 0.5) / 10
		face = Face((math.cos(a) * ring * 0.951, 0.35, math.sin(a) * ring * 0.951), (math.cos(a), 0, math.sin(a)))
		if k % 3:
			fixed += face.slab(rectangle(-0.13, -0.1, 0.13, 0.1), 0.018, 0.0)
		else:
			for u in np.linspace(-0.11, 0.11, 6):
				fixed += face.slab(rectangle(u - 0.01, -0.11, u + 0.01, 0.11), 0.045, 0.0)
	fixed += box((0.9, 0.12, -0.2), (0.64, 0.27, 0.34))
	train = lathe((0, 0, 0), UP, [(0.53, 0.54), (0.58, 0.54)], 40, "dark") + lathe((0, 0, 0), UP, [(0.57, 0.58), (0.63, 0.58)], 40)
	# the ready box on its left, two rails along it, its lid's hinges
	def slabbed(points, z0, z1, paint="grey"):
		return loft([[(u, v, z0) for u, v in points], [(u, v, z1) for u, v in points]], paint)
	left = [(-0.47, 0.54), (0.52, 0.54), (0.52, 1.18), (-0.47, 1.18)]
	train += slabbed(left, -0.9, -0.36) + box((0.02, 1.215, -0.63), (1.06, 0.07, 0.62))
	face = Face((0.02, 0.86, -0.9), (0, 0, -1))
	for v in (-0.12, 0.09):
		train += face.slab(rectangle(-0.4, v - 0.03, 0.4, v + 0.03), 0.05, 0.0) + face.slab(rectangle(0.02, v - 0.024, 0.34, v + 0.024), 0.054, 0.0, "dark")
	train += face.slab(rectangle(-0.21, 0.13, 0.17, 0.26), 0.012, 0.0, "warning") + face.slab(rectangle(-0.21, -0.07, 0.17, 0.05), 0.012, 0.0, "warning")
	for u in (-0.28, 0.28):
		train += box((u, 1.24, -0.92), (0.07, 0.1, 0.05), paint="dark")
	train += slabbed([(0.52, 0.6), (0.74, 0.6), (0.74, 0.96), (0.52, 1.0)], -0.84, -0.42)
	# the body and the arms that carry the gun
	body = [(-0.46, 0.6), (0.36, 0.6), (0.2, 1.36), (0.14, 1.66)] + [(tx + 0.02 + 0.27 * math.cos(a), ty + 0.27 * math.sin(a)) for a in np.linspace(0.35, math.pi - 0.2, 7)] + [(-0.47, 1.4)]
	train += slabbed(body, 0.24, 0.34) + slabbed(inset(body, 0.03), 0.33, 0.365) + slabbed([(-0.38, 0.6), (0.2, 0.6), (-0.06, 1.4), (-0.12, 1.74), (-0.38, 1.74), (-0.46, 1.5)], -0.36, -0.24)
	for s in (1, -1):
		train += tube((tx, ty, 0.36 * s), (tx, ty, 0.4 * s), 0.17, segments=24) + tube((tx, ty, 0.4 * s), (tx, ty, 0.43 * s), 0.1, segments=20)
	train += slabbed([(-0.3, 0.6), (0.3, 0.6), (0.3, 1.02), (-0.02, 1.02), (-0.3, 0.68)], -0.24, 0.24, "dark")   # cut away behind, where the tail comes down as the barrel rises
	# the shield and the works ahead of it on its right
	nose = [(0.22, 0.52), (0.62, 0.52), (0.98, 0.84), (0.98, 0.92), (0.5, 1.38), (0.3, 1.46), (0.22, 1.3)]
	train += slabbed(nose, 0.36, 0.42) + slabbed(nose, 0.88, 0.92)
	shell = [(0.62, 0.52), (0.98, 0.84), (0.98, 0.92), (0.5, 1.38), (0.3, 1.46)]
	for a, b in zip(shell, shell[1:]):
		n = unit((-(a[1] - b[1]), a[0] - b[0], 0)) * (-1)
		train += plate([(a[0], a[1], 0.42), (a[0], a[1], 0.88), (b[0], b[1], 0.88), (b[0], b[1], 0.42)], n if n[0] > 0 or n[1] > 0 else -n, 0.0, 0.03)
	train += box((0.36, 0.72, 0.64), (0.34, 0.36, 0.46), paint="dark") + box((0.4, 1.18, 0.64), (0.34, 0.3, 0.48))
	# the gunner's seat and its stays, his hand grips
	seat = [np.array(p) for p in ((-0.34, 1.2, 0.66), (-0.2, 0.84, 0.66), (0.06, 0.82, 0.66), (0.16, 0.88, 0.66))]
	square = [np.array([-d[1], d[0], 0]) for d in (unit(b - a) for a, b in zip(seat, seat[1:]))]
	mitres = [(a + b) / (1 + a @ b) for a, b in zip(square[:1] + square, square + square[-1:])]
	train += loft([[p + n * h + np.array([0, 0, w]) for h, w in ((0, -0.2), (0.045, -0.2), (0.045, 0.2), (0, 0.2))] for p, n in zip(seat, mitres)])
	for w in (0.5, 0.82):
		train += tube((-0.4, 0.62, w), (-0.26, 1.02, w), 0.02, segments=6)
	train += box((-0.42, 0.62, 0.66), (0.2, 0.03, 0.5))
	# what elevates: the receiver, its tail, the feeder's hood on its left
	at = lambda u, v: (u, ty + v)
	tail = [at(0.2, 0.18), at(-0.42, 0.18), at(-0.98, 0.04), at(-1.02, -0.02), at(-1.02, -0.12), at(-0.8, -0.24), at(-0.2, -0.24), at(0.2, -0.2)]
	laid = slabbed(tail, -0.2, 0.2)
	laid += slabbed([at(-0.99, 0.03), at(-0.72, 0.1), at(-0.72, 0.15), at(-0.99, 0.08)], -0.13, 0.13)
	for w in (0.1, -0.1):
		laid += lathe((-1.02, ty - 0.07, w), (-1, 0, 0), [(0, 0.055), (0.07, 0.055), (0.08, 0.045)], 14)
	laid += lathe((-0.56, ty + 0.13, 0.1), unit((-0.35, 1, 0)), [(0, 0.12), (0.03, 0.12), (0.05, 0.1), (0.2, 0.1), (0.21, 0.04), (0.27, 0.04)], 18)
	hood = [at(0.05, 0.36), at(-0.04, 0.58), at(-0.38, 0.52), at(-0.50, 0.3), at(-0.46, -0.12), at(-0.30, -0.3), at(-0.10, -0.28), at(0.08, 0.05)]
	laid += slabbed(hood, -0.66, -0.2)
	laid += slabbed([at(0.07, 0.34), at(-0.03, 0.6), at(-0.40, 0.54), at(-0.52, 0.3), at(-0.50, 0.24), at(0.05, 0.28)], -0.69, -0.18)
	laid += slabbed([at(-0.42, -0.02), at(-0.20, -0.02), at(-0.20, 0.2), at(-0.42, 0.2)], -0.68, -0.64)
	laid += slabbed([at(-0.6, 0.2), at(-0.1, 0.32), at(-0.16, 0.5), at(-0.62, 0.36)], -0.1, 0.24)
	laid += box((0.02, ty + 0.037, 0), (0.42, 0.314, 0.32))
	bore = lambda rows, tone: lathe((0, ty - 0.08, 0), (1, 0, 0), rows, 18, tone)
	laid += bore([(0.2, 0.075), (0.42, 0.075), (0.45, 0.05), (0.5, 0.036), (2.16, 0.031), (2.18, 0.043), (2.4, 0.043), (2.4, 0.015), (2.2, 0)], ["black"] * 7 + ["dark"])
	return placed(f"machine_gun_{'starboard' if side < 0 else 'port'}", "cannon_30", q, (x, y, z * -side), q["heading"][0], fixed, train, laid, [(2.4, ty - 0.08, 0)])


# --- the sighting heads ---------------------------------------------------------

def director(side):
	# class-116 (both heads near, one from ahead and one end on), baltops-fore: a
	# ten-sided barrel, two seams round it, in a cradle under its ends
	q = L["director"]
	x, y, z = q["at"]
	mid, broad, high = q["ball"]
	h, r, seam, end = broad / 2, high / 2, q["seam"], q["end"] / 2
	fixed = lathe((0, 0, 0), UP, [(-0.03, 0.18), (0.025, 0.18), (0.03, 0.16)], 24)
	out, foot, thick, wide = q["cradle"]
	train = lathe((0, 0, 0), UP, [(0.03, 0.15), (foot + 0.01, 0.15)], 24)
	a, b, low = out - thick / 2, mid - 0.2, foot + thick / 2
	yoke = [np.array(p) for p in ((0, b, a), (0, low + 0.13, a), (0, low + 0.04, a - 0.05), (0, low, a - 0.14), (0, low, -a + 0.14), (0, low + 0.04, -a + 0.05), (0, low + 0.13, -a), (0, b, -a))]
	loops = []
	for i, p in enumerate(yoke):
		n = np.cross(unit(yoke[min(i + 1, 7)] - yoke[max(i - 1, 0)]), (1, 0, 0)) * thick / 2
		loops.append([p + n * k + np.array([j * wide / 2, 0, 0]) for k, j in ((1, 1), (1, -1), (-1, -1), (-1, 1))])
	train += loft(loops)
	girth = lambda u: float(np.interp(abs(u), [0.1, seam, h], [r, r * 0.915, end]))
	half = [(0.1, r), (seam - 0.008, girth(seam - 0.008)), (seam - 0.008, girth(seam) - 0.012), (seam + 0.008, girth(seam) - 0.012), (seam + 0.008, girth(seam + 0.008)), (h, end)]
	tones = ["grey", "dark", "dark", "dark", "grey"]
	laid = lathe((0, mid, 0), (0, 0, 1), [(-u, g) for u, g in half[::-1]] + half, 10, tones + ["grey"] + tones, False, start=(0, 1, 0), phase=0.0)
	for s in (1, -1):
		laid += lathe((0, mid, s * h), (0, 0, s), [(-0.01, 0.02), (0.004, 0.02)], 10, "dark")
	for u, v, across, tall, round_ in q["windows"]:
		# each lies on the barrel where it is met from ahead, and shows its shape from there
		t = math.asin(v / girth(u))
		side_ = math.radians(36) * math.floor(t / math.radians(36)) + math.radians(18)
		span = tall / 2 / girth(u)
		lean = side_ if abs(t - side_) + span < math.radians(20) else t
		reach = girth(u) * (math.cos(math.radians(18)) if lean == side_ else 1.0)
		way = np.array([math.cos(lean), math.sin(lean), 0])
		face = Face(np.array([0, mid, 0]) + way * reach, way)
		c = (v - reach * math.sin(lean)) / math.cos(lean)
		shape_ = lambda grow: [(u + (across / 2 + grow) * math.cos(k), c + (tall / 2 / math.cos(lean) + grow) * math.sin(k)) for k in np.linspace(0, 2 * math.pi, 20, endpoint=False)] if round_ else rectangle(u - across / 2 - grow, c - tall / 2 - grow, u + across / 2 + grow, c + tall / 2 + grow, 0.012)
		laid += face.slab(shape_(0.01), 0.01, 0.05, "grey") + face.slab(shape_(0.0), 0.016, 0.0, "glass", "dark")
	at = dict(q, trunnion=(0, mid, 0))
	return placed(f"director_{'starboard' if side < 0 else 'port'}", "director", at, (x, y, z * -side), 0, fixed, train, laid, [(r + 0.1, mid, 0)])


# --- the radars that turn --------------------------------------------------------

def bar(name):
	# A navigation radar: its gear box fixed on the ship, its bar turning on top, at rest athwart
	r = L["radars"][name]
	(x, y, z), (long_, high, wide), (deep, broad, foot, stand) = r["pivot"], r["bar"], r["box"]
	low = y - high / 2
	stem = low - 0.12
	loops = [[(x + a * deep / 2 * k, y_, z + b * broad / 2 * k) for a, b in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for y_, k in ((foot + stand - 0.02, 1.0), (stem - 0.03, 1.0), (stem, 0.93))]
	fixed = loft(loops, "cream") + lathe((x, 0, z), UP, [(stem - 0.02, 0.1), (low - 0.01, 0.1)], 18, "white")
	if stand:
		fixed += box((x, foot + stand / 2 - 0.02, z), (deep * 0.8, stand + 0.02, broad * 0.8), paint="pot")
	section = lambda k, e: [(x + a * wide / 2 * k, y + b * high / 2 * k, z + e) for a, b in ((1, 0.55), (0.75, 1), (-0.75, 1), (-1, 0.55), (-1, -0.55), (-0.75, -1), (0.75, -1), (1, -0.55))]
	h = long_ / 2
	turning = loft([section(k, e) for k, e in ((0.55, -h), (0.72, -h + 0.05), (1.0, -h * 0.35), (1.0, h * 0.35), (0.72, h - 0.05), (0.55, h))], "white")
	# the boat-shaped foot under it
	turning += loft([[(x + a * d, y_, z + b * w) for a, b in ((1, 0.8), (0.6, 1), (-0.6, 1), (-1, 0.8), (-1, -0.8), (-0.6, -1), (0.6, -1), (1, -0.8))] for y_, d, w in ((low - 0.1, 0.1, 0.12), (low - 0.02, wide * 0.4, 0.3), (low + 0.03, wide * 0.4, 0.32))], "cream").outward()
	tall = min(0.035, high * 0.2)
	for s in (1, -1):   # the maker's name in red near one end, on both faces
		ends = [(np.interp(e, (h * 0.35, h - 0.05), (1.0, 0.72)) * wide / 2, e) for e in (max(h * 0.62 - 0.3, h * 0.35 + 0.02), min(h * 0.62 + 0.3, h - 0.07))]   # on the bar's own taper
		corners = [(x + s * u, y + v, z - e) for (u, e), v in ((ends[0], -tall), (ends[1], -tall), (ends[1], tall), (ends[0], tall))]
		(u0, e0), (u1, e1) = ends
		turning += plate(corners, (s * (e1 - e0), 0, -(u0 - u1)), 0.004, 0.01, "red")
	return {"node": f"radar_navigation_{name}_turn", "fixed": fixed, "turn": turning, "pivot": (x, y, z)}


def search():
	# The S1850M: a long flat face leaning back ahead of a round-backed house
	q = L["radars"]["search"]
	x, z = q["at"]
	long_, thick, foot, head = q["face"]
	lean = unit((head[0] - foot[0], head[1] - foot[1], 0))
	n = np.array([lean[1], -lean[0], 0])
	face = Face((x + foot[0], foot[1], z), n)
	tall = math.dist(foot, head)
	h = long_ / 2
	loops = [[face.at(u, v, -d) for u, v in rectangle(-h + k, k, h - k, tall - k, 0.16 - k, 3)] for d, k in ((thick, 0.12), (thick - 0.1, 0.0), (0.06, 0.0), (0.0, 0.05))]
	mesh = loft(loops, "black")
	for v in (tall * k / 5 for k in range(1, 5)):
		mesh += face.slab(rectangle(-h + 0.06, v - 0.012, h - 0.06, v + 0.012), 0.012, 0.0, "black")
	loops = []
	for y, fore, back, half in q["hump"]:
		a, b, c = fore, -back, half
		loops.append([(x + u, y, z + w) for u, w in ((a, c), (a + (b - a) * 0.67, c * 0.94), (a + (b - a) * 0.9, c * 0.68), (b, c * 0.34), (b, -c * 0.34), (a + (b - a) * 0.9, -c * 0.68), (a + (b - a) * 0.67, -c * 0.94), (a, -c))])
	mesh += loft(loops, "black").outward()
	r, y0, y1 = q["ring"]
	mesh += lathe((x, 0, z), UP, [(y0, r), (y1 - 0.05, r), (y1 - 0.04, r + 0.03), (y1 + 0.04, r + 0.03)], 48, "black")
	r0, y0, r1, y1 = q["skirt"]
	fixed = lathe((x, 0, z), UP, [(y0 - 0.03, r0), (y0, r0), (y1, r1)], 48, "black")
	return {"node": "radar_search_turn", "fixed": fixed, "turn": mesh, "pivot": (x, L["after"]["tower"]["top"][0], z)}


def sampson():
	# The ball the Sampson's two arrays turn in, its lightning rods clear of the way
	# each looks. At rest one looks ahead and one astern
	d, q = L["mast"]["dome"], L["rods"]["ball"]
	x, (y, r), high = d["at"], d["wide"], d["top"] - d["wide"][0]
	arc = [(y + high * math.sin(t), r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 14)]
	arc[-1] = (d["top"], 0)
	turning = lathe((x, 0, 0), UP, [tuple(p) for p in d["below"]] + arc, 48, "radome")
	out, half, lean, up = r * math.sqrt(1 - ((q["y"] - y) / high) ** 2), *(math.radians(q[k]) for k in ("half", "lean", "rise"))
	for end in (0, math.pi):
		for s in (1, -1):
			t, w = end + s * half, end + s * lean
			foot = np.array([x + out * math.cos(t), q["y"], out * math.sin(t)])
			way = np.array([math.cos(w) * math.cos(up), math.sin(up), math.sin(w) * math.cos(up)])
			turning += tube(foot - way * 0.05, foot + way * q["long"], 0.024, 0.013, 8)
			turning += lathe(foot, unit(foot - (x, y, 0)), [(-0.04, 0.075), (0.03, 0.07), (0.07, 0.035)], 10, "radome")
	# what stays still beside it: the cover on the collar's front, and the box on the roof's fore edge
	low, _, ring = d["collar"]
	middle, wide, tall = d["plate"]
	face = Face((x + ring - 0.004, middle, 0), (1, 0, 0))
	fixed = face.slab(rectangle(-wide / 2, -tall / 2, wide / 2, tall / 2), 0.03, 0.02)
	bx, bz, long_, broad, top = d["box"]
	foot = L["mast"]["levels"][0][0] - 0.03
	fixed += box((bx, (foot + top) / 2, bz), (long_, top - foot, broad)).outward()
	face = Face((bx + long_ / 2, (foot + top) / 2 + 0.03, bz), (1, 0, 0))
	fixed += face.slab(rectangle(-broad / 2 + 0.05, -0.09, broad / 2 - 0.05, 0.09), 0.006, 0.0, "dark")
	return {"node": "radar_sampson_turn", "fixed": fixed, "turn": turning, "pivot": (x, d["collar"][1], 0)}


def turning():
	return [sampson(), bar("upper"), bar("lower"), bar("aft"), search()]


def mounts():
	return [gun()] + [make(side) for make in (cannon, machine_gun, director) for side in (1, -1)]


def nodes(all_=None):
	# {node: (mesh, parent, hinge)}
	out = {}
	for m in all_ or mounts():
		name = m["name"]
		out[name + "_train"] = (m["train"], "hull", m["pivot"])
		out[name + "_elevation"] = (m["elevation"], name + "_train", m["trunnion"])
	for r in turning():
		out[r["node"]] = (r["turn"], "hull", r["pivot"])
	return out


def bases(all_=None):
	mesh = Mesh()
	for m in all_ or mounts():
		mesh += m["fixed"]
	for r in turning():
		mesh += r["fixed"]
	return mesh


if __name__ == "__main__":
	for m in mounts():
		print(m["name"], m["pivot"], m["trunnion"], m["muzzles"])
