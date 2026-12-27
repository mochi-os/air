# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.

# The stern below the round-down (layout.transom), as parts for build.shape()
# in the ship's frame (x forward, y up, z starboard, metres): the lower
# transom raked out to the walkway's edge, the mooring platform aft of it on
# its sloping bracket, the two fender frames with their fenders and booms, the
# boat landing between them, the gun deck to starboard with its raised plinth
# and the box behind it, their outer sides one plane with the hull's quarter, in the bay its trunk and its walls' fittings, the
# brackets under the overhang and the two jettison chutes let into the
# round-down. Plain Python, so it is tested without Blender.

import math

from edge import box, pierced, rounded
from gallery import crate, prism, rail
from mast import DARK, GREY, RAIL, rod, turned
from mast import solid as lofted

PALE, RED, WHITE = "panel", "red", "white"


APART = 0.004   # metres one floor lies under another it runs in beneath: level with it, the two would fight for the pixels


def solid(rings, paint=GREY, smooth=False):
	return lofted(rings, paint, smooth)


def line(points, z):
	# A plan line's x at a z ([[x, z], ...], z rising), held past its ends
	if z <= points[0][1]:
		return points[0][0]
	for (xa, za), (xb, zb) in zip(points, points[1:]):
		if z <= zb:
			return xa + (xb - xa) * (z - za) / (zb - za)
	return points[-1][0]


def bar(a, b, size, paint=GREY):
	return {"kind": "path", "path": [list(a), list(b)], "size": size, "paint": paint}


def plate(corners, outward, thickness=0.04, paint=GREY):
	return {"kind": "plate", "corners": [list(q) for q in corners], "outward": list(outward), "thickness": thickness, "paint": paint}


def raked(r, y, z, x0):
	# The lower transom's face at a height and a z: from the hull's own at the
	# foot, x0, curving out to the walkway's edge at the top
	t = min(1.0, max(0.0, (y - r["foot"]) / (r["top"] - r["foot"])))
	return x0 + (line(r["edge"], z) - x0) * t ** r["power"]


def counter(r, half, x0, fold=None):
	# The lower transom above the hull's own flat one: a solid standing on it
	# from `foot` to `top`, as wide at each height as the hull is (half(y, side),
	# side -1 to port),
	# its after face raked and rounded in plan. One ring a level, port to
	# starboard along the face and back inside the hull
	# Its top is the walkway's floor, which ends just inside the plating over
	# it (`fold`, its line in plan) and a hair under the bay's own floor there
	rows, columns = r["rows"], r["columns"]
	rings = []
	for i in range(rows + 1):
		y = r["foot"] + (r["top"] - r["foot"]) * i / rows
		port, starboard = -half(y, -1), half(y, 1)
		face = [[raked(r, y, z, x0), y, z] for z in (port + (starboard - port) * k / columns for k in range(columns + 1))]
		back = [starboard, *(min(max(z, port), starboard) for _, z in (fold or [])[-2:0:-1]), port]
		rings.append(face + [[line(fold, z) + 0.02, y - APART, z] if fold and i == rows else [x0 + 0.3, y, z] for z in back])
	return solid(rings, GREY, True)


def platform(p, r, x0):
	# The mooring platform aft of the walkway: its floor and plated edge, its
	# underside sloping in to `root` and level from there into the transom, the closed chocks and bollards on
	# it, and the rub plate hung under its edge
	(xa, za), (xb, zb) = p["aft"]
	inboard = lambda z: line(r["edge"], z)
	ring = lambda x, z: [[inboard(z) + 0.02, r["top"] - APART, z], [x, r["top"], z], [x, p["fascia"], z], [p["root"][0], p["root"][1], z], [raked(r, p["root"][1], z, x0) + 0.2, p["root"][1], z]]
	out = [solid([ring(xa, za), ring(xb, zb)])]
	at = lambda z: xa + (xb - xa) * (z - za) / (zb - za)
	for z in p["chocks"]:
		out += closed_chock(at(z) + 0.12, r["top"], z)
	for z in p["bollards"]:
		out += bollard(at(z) + 1.0, r["top"], z)
	s = p["shelf"]
	(z0, z1), (y0, y1) = s["z"], s["y"]
	out.append(box([s["x"], s["x"] + 0.12], [y0, y1], [z0, z1]))
	for k in range(s["knees"]):
		z = z0 + 0.06 + (z1 - z0 - 0.12) * k / (s["knees"] - 1)
		out.append(solid([[[s["x"] + 0.1, y0 + 0.05, q], [s["x"] + 0.1, y1, q], [s["x"] + 1.7, y1 - 0.25, q], [s["x"] + 1.7, y1 - 0.6, q]] for q in (z - 0.04, z + 0.04)]))
	return out


def closed_chock(x, floor, z, d=(0.0, 1.0)):
	# A closed chock on a deck's edge, across the plan direction d: an upright
	# frame rounded at its shoulders, a flat oval throat through it, its lip
	# standing proud on either face
	w, h = 0.65, 0.76
	up = lambda ring: [[u, floor - 0.02 + v] for u, v in ring]
	oval = lambda a, b, n=20: [[a * math.cos(math.tau * k / n), 0.42 + b * math.sin(math.tau * k / n)] for k in range(n)]
	frame = [[-w, 0], [w, 0], [w * 0.94, h * 0.6], [w * 0.7, h], [-w * 0.7, h], [-w * 0.94, h * 0.6]]
	return [pierced([x, z], list(d), up(rounded(frame, 0.1)), [up(oval(0.34, 0.17))], 0.34), pierced([x, z], list(d), up(oval(0.43, 0.26)), [up(oval(0.34, 0.17))], 0.42)]


def recessed(r, y, z, x0):
	# A recessed bitt in the lower transom: a pointed oval plate on its face,
	# the dark mouth in it and the post across the mouth
	on = lambda u, v, d: [raked(r, y + v, z + u, x0) - d, y + v, z + u]
	pointed = lambda a, b, n=9: [[a * (2 * k / n - 1), b * (1 - (2 * k / n - 1) ** 2)] for k in range(n)] + [[a * (1 - 2 * k / n), -b * (1 - (1 - 2 * k / n) ** 2)] for k in range(n)]
	oval = [[0.3 * math.cos(math.tau * k / 16), 0.2 * math.sin(math.tau * k / 16)] for k in range(16)]
	return [solid([[on(u * f, v * f, d) for u, v in pointed(0.7, 0.34)] for f, d in ((1.0, -0.05), (1.0, 0.04), (0.94, 0.08))]),
		solid([[on(u, v, d) for u, v in oval] for d in (0.03, 0.09)], DARK),
		rod(on(0, -0.27, 0.1), on(0, 0.27, 0.1), 0.09, GREY, 12)]


def horned(r, y, z, x0):
	# A horned cleat on the lower transom
	x = raked(r, y, z, x0)
	return [box([x - 0.14, x + 0.05], [y - 0.09, y + 0.09], [z - 0.16, z + 0.16]),
		{"kind": "path", "round": True, "size": 0.1, "paint": GREY, "path": [[x - 0.2, y + 0.06, z - 0.4], [x - 0.17, y, z - 0.16], [x - 0.17, y, z + 0.16], [x - 0.2, y + 0.06, z + 0.4]]}]


def bollard(x, floor, z):
	# A pair of bitts on their plate
	out = [crate([x, floor, z], [0.5, 0.05, 1.25])]
	for k in (-0.36, 0.36):
		out.append(turned([x, floor + 0.04, z + k], [0, 1, 0], [[0, 0.15], [0.5, 0.15], [0.53, 0.2], [0.6, 0.2], [0.62, 0.17]], GREY, 14))
	return out


def frames(f, r, x0):
	# The fender frames: each group's upright channels faced with black
	# rubbing strips, tied by cross bars and struts to the transom, a ladder
	# between two of them, its fender hung from a boom in front
	out = []
	x = f["x"]
	for g in f["groups"]:
		zs = g["z"]
		for z in zs:
			out.append(box([x + 0.02, x + 0.3], [f["bottom"] + 0.05, g["top"] - 0.03], [z - 0.13, z + 0.13]))
			out.append(box([x - 0.16, x + 0.04], [f["bottom"], g["top"]], [z - 0.11, z + 0.11], DARK))
		for y in f["bars"]:
			out.append(bar([x + 0.2, y, zs[0]], [x + 0.2, y, zs[-1]], 0.11))
		for y in f["rails"]:
			out.append(rod([x + 0.24, y, zs[0]], [x + 0.24, y, zs[-1]], 0.025, RAIL, 6))
		for z in (zs[0], zs[-1]):
			# a level strut and a brace in to the transom
			out.append(bar([x + 0.2, f["bars"][-1], z], [raked(r, f["bars"][-1], z, x0) + 0.1, f["bars"][-1], z], 0.12))
			out.append(bar([x + 0.2, f["bars"][-1] - 0.1, z], [raked(r, g["top"] - 0.4, z, x0) + 0.1, g["top"] - 0.4, z], 0.1))
		k = g["ladder"]
		z = (zs[k] + zs[k + 1]) / 2
		out.append({"kind": "ladder", "bottom": [x + 0.28, 0.6, z], "top": g["top"] - 0.1, "along": [0, 1], "width": 0.45, "paint": RAIL})
		out += fender(g["fender"], f["fender"])
		out += boom(g["boom"], g["fender"], r, x0)
	return out


def fender(at, size):
	# A foam fender: a black cylinder with rounded shoulders, a steel end
	# plate with its ring of studs, and two chafing straps
	x, y, z0, z1 = at
	radius, q = size["radius"], size["radius"] * 0.42
	length = z1 - z0
	bend = [[q * (1 - math.cos(a)), radius - q * (1 - math.sin(a))] for a in (0, math.pi / 6, math.pi / 3, math.pi / 2)]
	profile = [[0.0, 0.0]] + bend + [[length - u, v] for u, v in bend[::-1]] + [[length, 0.0]]
	out = [{**turned([x, y, z0], [0, 0, 1], profile, DARK, 28)}]
	for k, end in ((-1, z0), (1, z1)):
		face = lambda d: end + k * d
		out.append(turned([x, y, end], [0, 0, k], [[-0.02, radius * 0.5], [0.03, radius * 0.5], [0.05, radius * 0.46]], GREY, 24))
		out.append(turned([x, y, face(0.03)], [0, 0, k], [[0, 0.16], [0.09, 0.16], [0.12, 0.12]], WHITE, 14))
		for n in range(10):
			a = 2 * math.pi * n / 10
			c = [x + math.cos(a) * radius * 0.4, y + math.sin(a) * radius * 0.4]
			out.append(rod([*c, face(0.02)], [*c, face(0.08)], 0.028, WHITE, 6))
	for u in (0.27, 0.73):
		out.append(turned([x, y, z0 + length * u - 0.04], [0, 0, 1], [[0, radius + 0.004], [0, radius + 0.022], [0.08, radius + 0.022], [0.08, radius + 0.004]], GREY, 28))
	return out


def boom(b, at, r, x0):
	# The boom over a fender: a tube along it, hooks down in front of the
	# fender, slings it hangs in, arms back to the transom or the platform, and
	# the lacing between
	x, y, (z0, z1) = b["x"], b["y"], b["z"]
	out = [rod([x, y, z0], [x, y, z1], 0.085, GREY, 10)]
	fx, fy, *_ = at
	for z in b["hooks"]:
		out.append(bar([x, y + 0.12, z], [x - 0.08, y - 0.02, z], 0.14))
		out.append(bar([x - 0.08, y, z], [fx - 0.68, fy + 0.45, z], 0.12))
		out.append(rod([x, y, z], [fx, fy + 0.55, z], 0.03, DARK, 6))
	arms = []
	for z, (hx, hy) in b["arms"]:
		head = [hx if hx is not None else raked(r, hy, z, x0) + 0.08, hy, z]
		out.append(bar([x, y, z], head, 0.14))
		arms.append([[x, y, z], head])
	if b.get("laced"):
		mix = lambda a, t: [a[0][k] + (a[1][k] - a[0][k]) * t for k in range(3)]
		for a, c in zip(arms, arms[1:]):
			out.append(bar(mix(a, 0.05), mix(c, 0.55), 0.08))
		out.append(bar(mix(arms[0], 0.55), mix(arms[-1], 0.55), 0.08))
	return out


def landing(l, r, x0):
	# The boat landing: a grating the width of the frames at the water, its
	# edge beams, its bars, and railings with a gap at the boats' side; the
	# door it serves, and the round fairleads on the transom behind it
	(z0, z1), y = l["z"], l["y"]
	inner, outer = x0 - 0.02, l["x"]
	out = [bar([outer, y, z0], [outer, y, z1], 0.16), bar([inner - 0.05, y, z0], [inner - 0.05, y, z1], 0.14)]
	for z in (z0, z1):
		out.append(bar([inner, y, z], [outer, y, z], 0.16))
		out.append(bar([inner, y + 0.6, z], [outer, y + 0.6, z], 0.1))
	count = round((inner - outer) / l["pitch"])
	for k in range(1, count):
		out.append(box([outer + (inner - outer) * k / count - 0.05, outer + (inner - outer) * k / count + 0.05], [y - 0.02, y + 0.05], [z0, z1], RAIL))
	for z in l["beams"]:
		out.append(bar([inner, y - 0.1, z], [outer, y - 0.1, z], 0.12))
	for path in l["railings"]:
		out.append({"kind": "railing", "path": [[x, y + 0.05, z] for x, z in path], "height": 1.0, "posts": 1.3, "rails": 3, "paint": RAIL})
	lower = l["step"]
	out.append(bar([outer, lower["y"], lower["z"][0]], [outer, lower["y"], lower["z"][1]], 0.12))
	for z in (lower["z"][0] + 0.06, lower["z"][1] - 0.06):
		out.append(bar([outer, lower["y"], z], [outer, y, z], 0.1))
	d = l["door"]
	(za, zb), (ya, yb) = d["z"], d["y"]
	out.append(plate([[raked(r, q, z, x0) - 0.02, q, z] for q, z in ((ya, za), (ya, zb), (yb, zb), (yb, za))], [-1, 0, 0], 0.05, PALE))
	for z, q in l["fairleads"]:
		x = raked(r, q, z, x0) - 0.02
		out += [turned([x, q, z], [-1, 0, 0], [[0, 0.46], [0.1, 0.46], [0.14, 0.4], [0.14, 0.3], [0.05, 0.28]], GREY, 20), turned([x - 0.04, q, z], [-1, 0, 0], [[0, 0.27], [0.03, 0.27]], DARK, 14),
			rod([x - 0.1, q, z - 0.31], [x - 0.1, q, z + 0.31], 0.06, GREY, 8)]
	return out


def quarter(p, x, y):
	# The |z| of the starboard quarter's plane (gun_deck.plane) at a place
	# along the ship and a height: `z` at `y` and `x`, `rise` out for each
	# metre up and `run` for each forward
	return p["z"] + p["rise"] * (y - p["y"]) + p["run"] * (x - p["x"])


def gun_deck(g):
	# The starboard gun deck: its flared body from its sloping underside to
	# its floor, the raised plinth the mount stands on with a bulwark leaning
	# in round either side of the opening aft, the box on the face behind it,
	# and what stands about them. Their outer sides lie on the hull's
	# quarter's own plane: a corner without a z is on it
	lay = lambda ring: [[x, y, quarter(g["plane"], x, y) if z is None else z] for x, y, z in ring]
	out = [solid([lay(ring) for ring in g[part]]) for part in ("body", "plinth", "bulwark")]
	# the raised seam along it, a strip lying a little into the plane
	s = g["seam"]
	lean = math.hypot(1, g["plane"]["rise"])
	off = lambda x, y, d: [x, y - d * g["plane"]["rise"] / lean, quarter(g["plane"], x, y) + d / lean]
	out.append(solid([[off(x, s["y"][0], -0.02), off(x, s["y"][0], s["out"]), off(x, s["y"][1], s["out"]), off(x, s["y"][1], -0.02)] for x in s["x"]]))
	out.append(solid([[list(q) for q in ring] for ring in g["coaming"]]))
	for (x0, x1), y, z in g["ledges"]:
		out.append(box([x0, x1], y, z))
	# the box, its lower outboard corner cut off, under its lid
	b = g["box"]
	ends = (lambda z: b["back"], lambda z: line(b["plan"], z))
	out.append(solid([[[end(z or b["plan"][-1][1]), y, quarter(g["plane"], end(z or b["plan"][-1][1]), y) if z is None else z] for z, y in b["section"]] for end in ends]))
	(z0, z1), top = b["lid"], b["section"][-1][1]
	out.append(prism([[b["back"], z0], [line(b["plan"], z0) - 0.05, z0], [line(b["plan"], z1) - 0.05, z1], [b["back"], z1]], top - 0.02, top + 0.07))   # clear of the box's top (depth.py)
	for path in g["railings"]:
		out.append({"kind": "railing", "path": path, "height": 1.05, "posts": 1.6, "rails": 3, "paint": RAIL})
	x, z, d = g["chock"]
	out += closed_chock(x, g["floor"], z, d)
	l = g["ladder"]
	(x, y, z), top = l["bottom"], l["top"]
	out.append({"kind": "ladder", "bottom": [x, y, z], "top": top, "along": [0, 1], "width": 0.5, "paint": RAIL})
	for k in range(l["hoops"]):
		q = y + 0.9 + (top - 0.1 - y - 0.9) * k / (l["hoops"] - 1)
		out.append({"kind": "path", "round": True, "size": 0.04, "paint": RAIL, "path": [[x, q, z - 0.38], [x - 0.5, q, z - 0.38], [x - 0.75, q, z - 0.15], [x - 0.75, q, z + 0.15], [x - 0.5, q, z + 0.38], [x, q, z + 0.38]]})
	for k in (-0.38, -0.15, 0.15, 0.38):
		depth = 0.5 if abs(k) > 0.3 else 0.75
		out.append(rod([x - depth, y + 0.9, z + k], [x - depth, top - 0.1, z + k], 0.018, RAIL, 6))
	return out


def bay(b, floor):
	# What stands in the bay: the trunk between its two halves, ribbed to the
	# ceiling, with its lockers; the starboard half's wall and what hangs on
	# it; the port half's frames and desk; the drums
	# and the hose reel on the floor
	k = b["trunk"]
	(xa, xf), (z0, z1), top = k["x"], k["z"], k["top"]
	out = [box([xa, xf], [floor - 0.01, top], [z0, z1])]
	for z in k["ribs"]:
		out.append(box([xa - 0.22, xa + 0.02], [floor, k["ceiling"]], [z - 0.09, z + 0.09]))
	out.append(box([xa - 0.1, xa + 0.02], [top - 0.3, top - 0.12], [z0, z1]))
	for c in k["lockers"]:
		(ya, yb), (za, zb) = c["y"], c["z"]
		out.append({"kind": "rounded", "along": "x", "radius": 0.04, "centre": [xa - c["depth"] / 2, (ya + yb) / 2, (za + zb) / 2], "size": [c["depth"], yb - ya, zb - za], "paint": GREY})
		out.append(box([xa - c["depth"] - 0.015, xa - c["depth"] + 0.01], [ya + 0.08, yb - 0.08], [za + 0.07, zb - 0.07], GREY))
		out.append(box([xa - c["depth"] - 0.05, xa - c["depth"]], [(ya + yb) / 2 - 0.09, (ya + yb) / 2 + 0.09], [zb - 0.16, zb - 0.12], DARK))
	w = b["wall"]
	(za, zb), x = w["z"], w["x"]
	out.append(box([x, k["x"][1]], [floor - 0.01, k["ceiling"]], [za, zb]))
	for z in w["ribs"]:
		out.append(box([x - 0.14, x + 0.02], [floor, k["ceiling"]], [z - 0.05, z + 0.05]))
	for y in w["stringers"]:
		out.append(box([x - 0.1, x + 0.02], [y - 0.05, y + 0.05], [za, zb]))
	for d in w["doors"]:
		out += door(x - 0.14, d["y"], d["z"])
	for m in w["mounts"]:
		(ya, yb), (zc, zd) = m["y"], m["z"]
		out.append(box([x - m["depth"], x + 0.02], [ya, yb], [zc, zd], m["paint"]))
	s = b["side"]
	for q in s["ribs"]:
		out.append(box([q - 0.06, q + 0.06], [floor, k["ceiling"]], [s["z"] - 0.16, s["z"] + 0.02]))
	p = b["port"]
	for z in p["ribs"]:
		out.append(box([p["x"] - 0.2, p["x"] + 0.02], [floor, p["ceiling"]], [z - 0.06, z + 0.06]))
	for y in p["stringers"]:
		out.append(box([p["x"] - 0.12, p["x"] + 0.02], [y - 0.06, y + 0.06], [p["z"], z0]))
	d = b["desk"]
	(xb, xc), z = d["x"], z0
	out += [box([xb, xc], [floor, floor + 1.0], [z - 0.6, z + 0.01]), box([xb + 0.1, xc - 0.1], [floor + 1.25, floor + 2.0], [z - 0.3, z + 0.01], PALE),
		box([xb + 0.18, xc - 0.18], [floor + 1.33, floor + 1.92], [z - 0.32, z - 0.28], DARK), box([xb - 0.75, xb - 0.15], [floor + 0.7, floor + 1.7], [z - 0.35, z + 0.01], PALE)]
	for q in d["pipes"]:
		out.append(rod([q, floor, z - 0.12], [q, p["ceiling"], z - 0.12], 0.06, GREY, 8))
	for x, z, h in b["drums"]:
		out.append(turned([x, floor, z], [0, 1, 0], [[0, 0.27], [0.03, 0.29], [h * 0.33, 0.29], [h * 0.35, 0.305], [h * 0.38, 0.29], [h * 0.66, 0.29], [h * 0.68, 0.305], [h * 0.71, 0.29], [h - 0.03, 0.29], [h, 0.27]], GREY, 18))
	h = b["reel"]
	(x, y, z), radius = h["centre"], h["radius"]
	out += [turned([x, y, z - 0.3], [0, 0, 1], [[0, 0.12], [0, radius], [0.04, radius], [0.05, radius * 0.75], [0.55, radius * 0.75], [0.56, radius], [0.6, radius], [0.6, 0.12]], RED, 20),
		bar([x, floor, z - 0.36], [x, y + 0.1, z - 0.36], 0.08), bar([x, floor, z + 0.36], [x, y + 0.1, z + 0.36], 0.08)]
	return out


def door(x, y, z):
	# A watertight door on a wall facing aft: its frame, its leaf and six dogs
	(ya, yb), (za, zb) = y, z
	leaf = lambda d: rounded([[za + d, ya + d], [zb - d, ya + d], [zb - d, yb - d], [za + d, yb - d]], 0.16)
	out = [solid([[[x - h, q, p] for p, q in leaf(d)] for h in (-0.16, w)]) for d, w in ((0.0, 0.03), (0.08, 0.07))]
	for k in (0.2, 0.5, 0.8):
		for q in (za + 0.13, zb - 0.13):
			out.append(bar([x - 0.09, ya + (yb - ya) * k - 0.08, q], [x - 0.09, ya + (yb - ya) * k + 0.08, q], 0.035))
	return out


def chute(c):
	# A jettison chute: a plate let into the round-down and running out past
	# its lip on two webs, four slots cut through its outer end and a small
	# apron turned down from it. `head` and `foot` its top's middle at its two
	# ends, `widths` across it there, `web` the webs' depth at the head
	(hx, hy, hz), (fx, fy, fz) = c["head"], c["foot"]
	length = math.dist(c["head"], c["foot"])
	flat = math.hypot(fx - hx, fz - hz)
	across = [-(fz - hz) / flat, (fx - hx) / flat]
	wide = lambda s: (c["widths"][0] + (c["widths"][1] - c["widths"][0]) * s) / 2

	def p(s, w, drop):
		# a point `s` of the way out, `w` across, `drop` under the top
		return [hx + (fx - hx) * s + across[0] * w, hy + (fy - hy) * s - drop, hz + (fz - hz) * s + across[1] * w]

	def slab(s0, s1, w0, w1, thick=0.05):
		# w0, w1 shares of the half width there
		return solid([[p(s, wide(s) * w0, 0), p(s, wide(s) * w1, 0), p(s, wide(s) * w1, thick), p(s, wide(s) * w0, thick)] for s in (s0, s1)])
	slots, size, gap = c["slots"], 0.2 / length, 0.13 / length
	end = 1 - 0.14 / length
	start = end - slots * size - (slots - 1) * gap
	out = [slab(0, start, -1, 1), slab(end, 1, -1, 1), slab(start, end, -1, -0.66), slab(start, end, 0.66, 1)]
	for k in range(1, slots):
		s = start + k * (size + gap)
		out.append(slab(s - gap, s, -0.66, 0.66))
	for k in (-1, 1):
		inner, outer = (k * 0.9, k * 0.98) if k > 0 else (k * 0.98, k * 0.9)
		out.append(solid([[p(s, wide(s) * inner, 0.04), p(s, wide(s) * outer, 0.04), p(s, wide(s) * outer, d), p(s, wide(s) * inner, d)] for s, d in ((0, c["web"]), (1, 0.12))]))
	out.append(solid([[p(1, wide(1) * w, 0), p(1.03, wide(1) * w, 0.02), p(1.03, wide(1) * w, 0.22), p(1, wide(1) * w, 0.2)] for w in (-1, 1)]))
	return out


def knees(k, face, edge, under):
	# The brackets under the round-down's overhang: a plate from the face up
	# and out to the deck's edge (edge(z) its x there) along the deck's
	# underside (under(x, z)), a flange along its rake
	out = []
	for z, foot in k["at"]:
		tip = edge(z) + k["short"]
		steps = [tip + (face - tip) * t / 6 for t in range(7)]
		head = [[x, under(x, z)] for x in steps]
		ring = lambda q: [[face + 0.02, foot, q], [face - 0.12, foot, q], [tip, head[0][1] - 0.25, q]] + [[x, y + 0.01, q] for x, y in head] + [[face + 0.02, head[-1][1] + 0.01, q]]
		out.append(solid([ring(z - 0.03), ring(z + 0.03)]))
		low = head[0][1] - 0.25
		out.append(solid([[[face - 0.1, foot + 0.02, q], [face - 0.14, foot - 0.02, q], [tip - 0.02, low - 0.04, q], [tip + 0.02, low, q]] for q in (z - 0.14, z + 0.14)]))
	return out


def parts(t, half, x0, edge, under):
	# Everything the stern's fittings take from here. half(y, side) is the
	# hull's half breadth at its transom, x0, to one side (-1 port); edge(z) the flight deck's after edge,
	# under(x, z) its underside
	r = t["rake"]
	out = [counter(r, half, x0, t["fold"])]
	out += platform(t["platform"], r, x0)
	out += frames(t["frames"], r, x0)
	out += landing(t["landing"], r, x0)
	for y, z in t["bitts"]:
		out += recessed(r, y, z, x0)
	for y, z in t["cleats"]:
		out += horned(r, y, z, x0)
	out += gun_deck(t["gun_deck"])
	out += bay(t["bay"], t["floor"])
	out += knees(t["knees"], t["face"], edge, under)
	for path in t["railings"]:
		out.append(rail(path, t["floor"], 1.05, 1.6))
	for c in t["chutes"]:
		out += chute(c)
	return out
