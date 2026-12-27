# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The island's mast (layout.island.mast): its tapered trunk, the two ribbed
# rings on their eight-sided collars, the platforms, the two yards (box girders
# under a deck), the eight-sided house with its open, framed underside, the
# gaff, the masthead, and what stands on them. Plain geometry in the ship
# frame (x forward, y up, z starboard, metres), without Blender: parts() gives
# the parts build.py's shape() draws.
#
# layout.island.mast: {"axis": [x, z],
#   "trunk": {"foot": {"y", "x": [aft, forward], "z": [port, starboard]}, "head": the same},
#   "rings": [{"foot", "radius", "band": height, "ribs", "collar": {"radius": to its corners, "height"}}, ...], foot the collar's,
#   "house": {"foot", "top", "outline": {"foot", "top"}: a quarter turn at a time from the forward face's starboard corner, "rim"},
#   "gussets": {"width", "drop": below the rim at the house's wall, "head": their underside's height at the trunk},
#   "platforms": [{"name", "top", "fascia", "outline", "rail": [corner indices it runs through], ...}],
#   "yards": [{"name", "x": [aft, forward] of the girder, "top", "fascia", "deck": outlines, "foot": [[z, y], ...], "end": [port, starboard],
#     "strut": [[z, y] at the girder, [z, y] at the trunk] a side, "radius"}],
#   "gaff": {"z": [port, starboard], "x": [end, root], "top", "foot": [[x, y], ...], "open": x its bottom plate ends at},
#   "masthead": {...}, "clusters", "poles", "radars", "horns", "cameras", "domes": see place() for each}
import math

import numpy as np

# `mast` is the mast's own grey, faded pinker than the ship's; its boxes, drums
# and antennas are the ship's
GREY, MAST, RAIL, DARK, GLASS = "grey", "mast", "rail", "dark", "glass"


def area(outline):
	return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1])) / 2


def inset(outline, distance):
	# A closed plan drawn in by `distance`, its corners mitred
	sign = 1 if area(outline) > 0 else -1
	n, out = len(outline), []
	for i in range(n):
		a, b, c = (np.array(outline[(i + k) % n], float) for k in (-1, 0, 1))
		u, v = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
		p, q = np.array([-u[1], u[0]]) * sign, np.array([-v[1], v[0]]) * sign
		out.append((b + (p + q) / max(0.3, 1 + float(p @ q)) * distance).tolist())
	return out


def greyed(parts):
	# Parts in the ship's grey where they would take the mast's
	return [{**p, "paint": GREY} if p.get("paint") == MAST else p for p in parts]


def level(outline, y):
	return [[x, y, z] for x, z in outline]


def solid(rings, paint=MAST, smooth=False, closed=False):
	# A solid lofted from ring to ring, corner for corner, its two ends capped;
	# `closed` joins the last ring to the first instead (a band round something)
	return {"kind": "solid", "rings": [[[float(c) for c in p] for p in ring] for ring in rings], "paint": paint, "smooth": smooth, "closed": closed}


def tray(outline, top, fascia, floor=0.07, lip=0.05):
	# A platform: a floor within a fascia, open beneath
	inner = inset(outline, lip)
	return solid([level(outline, top), level(outline, top - fascia), level(inner, top - fascia), level(inner, top - floor)])


def beam(a, b, width, depth, paint=MAST):
	# A bar of a rectangular section whose top runs from a to b, `width` across
	# on the level and `depth` down
	a, b = np.array(a, float), np.array(b, float)
	along = (b - a) / np.linalg.norm(b - a)
	side = np.cross(along, (0, 1, 0))
	side = side / np.linalg.norm(side) * width / 2
	down = np.array([0, -depth, 0])
	return solid([[p - side, p + side, p + side + down, p - side + down] for p in (a, b)], paint)


def knee(foot, head, tip, thickness=0.05):
	# A bracket: a triangular plate from its foot up the wall to its head, out to its tip
	foot, head, tip = (np.array(p, float) for p in (foot, head, tip))
	side = np.cross(head - foot, tip - foot)
	side = side / np.linalg.norm(side) * thickness / 2
	return solid([[p - side for p in (foot, head, tip)], [p + side for p in (foot, head, tip)]])


def across(outline, run, at):
	# The stretches of a closed plan crossed by the line x = at (`run` z) or
	# z = at (`run` x), as pairs along the other axis
	i = 0 if run == "z" else 1
	hits = []
	for a, b in zip(outline, outline[1:] + outline[:1]):
		if (a[i] > at) != (b[i] > at):
			hits.append(a[1 - i] + (b[1 - i] - a[1 - i]) * (at - a[i]) / (b[i] - a[i]))
	hits.sort()
	return list(zip(hits[::2], hits[1::2]))


def beams(outline, top, spec, width=0.07, depth=0.2, paint=GREY):
	# Beams under a floor, one every `pitch` between two stations, each from
	# edge to edge of the floor
	out = []
	count = max(1, round(abs(spec["to"] - spec["from"]) / spec["pitch"]))
	for k in range(count + 1):
		at = spec["from"] + (spec["to"] - spec["from"]) * k / count
		for a, b in across(outline, spec["run"], at):
			if b - a > 0.3:
				ends = [[at, top, v] if spec["run"] == "z" else [v, top, at] for v in (a + 0.02, b - 0.02)]
				out.append(beam(*ends, width, depth, paint))
	return out


def turned(centre, axis, profile, paint=GREY, segments=20):
	return {"kind": "turned", "centre": list(map(float, centre)), "axis": list(axis), "profile": [[float(a), float(r)] for a, r in profile], "segments": segments, "paint": paint}


def post(x, y, z, height, radius, paint=MAST, segments=8):
	return {"kind": "cylinder", "base": [x, y, z], "axis": [0, 1, 0], "length": height, "radius": radius, "segments": segments, "paint": paint}


def rod(a, b, radius, paint=MAST, segments=8):
	return {"kind": "cylinder", "base": list(map(float, a)), "end": list(map(float, b)), "radius": radius, "segments": segments, "paint": paint}


def railing(path, height=1.05, posts=1.5):
	return {"kind": "railing", "path": [list(map(float, p)) for p in path], "height": height, "posts": posts}


def polygon(sides, radius, axis, turn=0.0):
	# A regular plan, a flat side forward
	return [[axis[0] + radius * math.cos(a), axis[1] + radius * math.sin(a)] for a in (turn + 2 * math.pi * (k + 0.5) / sides for k in range(sides))]


def trunk_at(m, y):
	# The trunk's plan at a height: ([aft, forward], [port, starboard])
	f, h = m["trunk"]["foot"], m["trunk"]["head"]
	t = min(1.0, max(0.0, (y - f["y"]) / (h["y"] - f["y"])))
	mix = lambda a, b: [p + (q - p) * t for p, q in zip(a, b)]
	return mix(f["x"], h["x"]), mix(f["z"], h["z"])


def on_trunk(m, y, towards):
	# The point of the trunk's walls at a height that faces a plan point
	(aft, fore), (port, starboard) = trunk_at(m, y)
	c = np.array([(aft + fore) / 2, (port + starboard) / 2])
	d = np.array(towards, float) - c
	s = min((fore - aft) / 2 / max(abs(d[0]), 1e-9), (starboard - port) / 2 / max(abs(d[1]), 1e-9))
	x, z = c + d * min(s, 1.0) * 0.98
	return [x, y, z]


def trunk(m):
	rings = []
	for end in ("foot", "head"):
		t = m["trunk"][end]
		(a, f), (p, s) = t["x"], t["z"]
		rings.append(level([[a, p], [f, p], [f, s], [a, s]], t["y"]))
	return [solid(rings)]


def ring(m, r):
	# A ribbed band standing on an eight-sided collar, brackets under that
	axis, c = m["axis"], r["collar"]
	outline = polygon(8, c["radius"], axis)
	top = r["foot"] + c["height"]
	out = [tray(outline, top, c["height"], 0.09, 0.06)]
	base = top + r["gap"]
	radius, inner = r["radius"], r["radius"] - 0.28
	out.append(turned([axis[0], top - 0.02, axis[1]], [0, 1, 0], [[0, inner - 0.12], [r["gap"] + 0.03, inner - 0.12]], MAST, 24))
	out.append(turned([axis[0], base, axis[1]], [0, 1, 0], [[0, radius], [r["band"], radius]], MAST, r["ribs"]))
	for k in range(r["ribs"]):
		a = 2 * math.pi * k / r["ribs"]
		d, s = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]) * 0.014
		foot = np.array([axis[0], base + 0.01, axis[1]]) + d * (radius - 0.02)
		rise, proud = np.array([0, r["band"] - 0.02, 0]), d * 0.035
		out.append(solid([[foot - s, foot + s, foot + s + proud, foot - s + proud], [foot + rise - s, foot + rise + s, foot + rise + s + proud, foot + rise - s + proud]]))
	for x, z in outline:
		tip = [axis[0] + (x - axis[0]) * 0.93, top - 0.06, axis[1] + (z - axis[1]) * 0.93]
		out.append(knee(on_trunk(m, r["foot"] - 0.45, [x, z]), on_trunk(m, top - 0.06, [x, z]), tip))
	return out


def platform(m, p):
	# A platform round or beside the trunk, its floor within a fascia, a
	# bracket to each corner it names, and a railing on the corners it names
	out = [tray(p["outline"], p["top"], p["fascia"])]
	for spec in p.get("beams", []):
		out += beams(p["outline"], p["top"] - 0.05, spec, depth=p["fascia"] - 0.08, paint=MAST)
	for i in p.get("knees", []):
		x, z = p["outline"][i]
		root = on_trunk(m, p["top"] - 0.05, [x, z])
		tip = [root[0] + (x - root[0]) * 0.94, p["top"] - 0.05, root[2] + (z - root[2]) * 0.94]
		reach = math.hypot(tip[0] - root[0], tip[2] - root[2])
		low = on_trunk(m, p["top"] - p["fascia"] - 0.35 * reach, [x, z])
		out.append(knee(low, root, tip))
	rail = inset(p["outline"], 0.05)
	for run in p.get("rail", []):
		out.append(railing([[rail[i][0], p["top"], rail[i][1]] for i in run], p.get("height", 1.05), p.get("posts", 1.2)))
	return out


def corners(house, end, axis):
	# The house's eight corners at its foot or its top, from the forward
	# face's starboard corner round by starboard; given as half breadths and
	# distances from the axis
	h = house["outline"][end]
	x, z = axis
	return [[x + h["forward"], z + h["face"]], [x + h["side"][0], z + h["beam"]], [x + h["side"][1], z + h["beam"]], [x + h["aft"], z + h["stern"]],
		[x + h["aft"], z - h["stern"]], [x + h["side"][1], z - h["beam"]], [x + h["side"][0], z - h["beam"]], [x + h["forward"], z - h["face"]]]


def house(m):
	h, g, axis = m["house"], m["gussets"], m["axis"]
	foot, top = corners(h, "foot", axis), corners(h, "top", axis)
	# the outline a height above its foot, the walls leaning in
	raised = lambda rise: [[a[0] + (b[0] - a[0]) * rise / (h["top"] - h["foot"]), a[1] + (b[1] - a[1]) * rise / (h["top"] - h["foot"])] for a, b in zip(foot, top)]
	ceiling = h["foot"] + 0.36
	inner = inset(raised(0.36), 0.08)
	out = [solid([level(top, h["top"]), level(foot, h["foot"]), level(inset(foot, 0.08), h["foot"]), level(inner, ceiling)])]
	# the band round its foot, a little proud of the walls
	at = raised(h["rim"])
	proud = lambda o: inset(o, -0.025)
	out.append(solid([level(proud(at), h["foot"] + h["rim"]), level(proud(foot), h["foot"] - 0.01), level(inset(foot, 0.03), h["foot"] - 0.01), level(inset(at, 0.03), h["foot"] + h["rim"])], closed=True))
	# forward and aft a box girder under it to the trunk; the yards carry its sides
	for sign, reach in ((1, h["outline"]["foot"]["forward"]), (-1, h["outline"]["foot"]["aft"])):
		wall = axis[0] + reach + sign * 0.02
		(aft, fore), _ = trunk_at(m, g["head"])
		root = (fore if sign > 0 else aft) - sign * 0.1
		half = g["width"] / 2
		out.append(solid([[[x, ceiling, axis[1] - half], [x, ceiling, axis[1] + half], [x, y, axis[1] + half], [x, y, axis[1] - half]]
			for x, y in ((wall, h["foot"] - g["drop"]), (root, g["head"]))]))
	# the framing between them: angles square to each oblique wall
	for a, b in ((0, 1), (2, 3), (4, 5), (6, 7)):
		p, q = np.array(inner[a]), np.array(inner[b])
		along = (q - p) / np.linalg.norm(q - p)
		into = np.array([-along[1], along[0]])
		if into @ (np.array(axis) - (p + q) / 2) < 0:
			into = -into
		for s in (0.2, 0.5, 0.8):
			one = p + (q - p) * s
			# to the girder or the yard, whichever it meets first
			reach = min(max(0.0, (abs(one[1] - axis[1]) - g["width"] / 2) / max(abs(into[1]), 1e-6)), max(0.0, (abs(one[0] - axis[0]) - 0.5) / max(abs(into[0]), 1e-6)))
			two = one + into * reach
			out.append(beam([one[0], ceiling + 0.02, one[1]], [two[0], ceiling + 0.02, two[1]], 0.09, 0.26))
	# a bolted hatch on each oblique wall
	for a, b in ((0, 1), (2, 3), (4, 5), (6, 7)):
		f0, f1, t0, t1 = (np.array([o[i][0], y, o[i][1]]) for o, y in ((foot, h["foot"]), (top, h["top"])) for i in (a, b))
		wall = lambda s, r: (f0 + (f1 - f0) * s) * (1 - r) + (t0 + (t1 - t0) * s) * r
		outward = np.cross(f1 - f0, t0 - f0)
		outward *= math.copysign(1, outward @ ((f0 + f1) / 2 - np.array([axis[0], h["foot"], axis[1]])))
		for (s0, s1, r0, r1), thickness, paint in (((0.24, 0.78, 0.24, 0.8), 0.03, MAST), ((0.3, 0.72, 0.33, 0.72), 0.045, DARK), ((0.315, 0.705, 0.355, 0.695), 0.06, GREY)):
			out.append({"kind": "plate", "corners": [wall(s, r).tolist() for s, r in ((s0, r0), (s1, r0), (s1, r1), (s0, r1))], "outward": outward.tolist(), "thickness": thickness, "paint": paint})
	rail = inset(top, 0.06)
	for run in h["rail"]:
		out.append(railing([[rail[i][0] + (rail[j][0] - rail[i][0]) * s, h["top"], rail[i][1] + (rail[j][1] - rail[i][1]) * s] for i, j, s in run], 1.05, 1.1))
	return out


def yard(m, y):
	# A box girder from tip to tip through the trunk, tapering to its ends
	# below, under a deck whose wider stretches stand on brackets, and a strut
	# to the trunk either side
	aft, fore = y["x"]
	top = y["top"] - y["fascia"] + 0.03
	out = [solid([[[aft, top, z], [fore, top, z], [fore, foot, z], [aft, foot, z]] for z, foot in y["foot"]])]
	depth = lambda z: float(np.interp(z, [q[0] for q in y["foot"]], [q[1] for q in y["foot"]]))
	for outline in y["deck"]:
		out.append(tray(outline, y["top"], y["fascia"], 0.06, 0.04))
	for x, z, reach in ((x, z, r) for x, zs, r in y.get("knees", []) for z in zs):
		wall = fore if x > 0 else aft
		out.append(knee([wall - x * 0.02, max(depth(z) + 0.1, y["top"] - 0.12 - 0.55 * reach), z], [wall - x * 0.02, y["top"] - 0.05, z], [wall + x * reach, y["top"] - 0.05, z]))
	middle = (aft + fore) / 2
	for (z0, y0), (z1, y1) in y["strut"]:
		a, b = np.array([middle, y0, z0]), np.array([middle, y1, z1])
		out.append(rod(a, b, y["radius"], segments=14))
		# the plate its head is welded to
		way = math.copysign(1, z0 - z1)
		out.append(solid([[[middle - 0.03, y0 + 0.3, z0 + way * 0.7], [middle - 0.03, y0 + 0.3, z0 - way * 0.9], [middle - 0.03, y0 - 0.35, z0 - way * 0.75]],
			[[middle + 0.03, y0 + 0.3, z0 + way * 0.7], [middle + 0.03, y0 + 0.3, z0 - way * 0.9], [middle + 0.03, y0 - 0.35, z0 - way * 0.75]]]))
	for path in y["rail"]:
		out.append(railing([[x, y["top"], z] for x, z in path], y.get("height", 1.05), 1.4))
	return out


def gaff(m):
	# A box girder running aft from the house, its bottom plate ending short of
	# its tip, where it is a channel open below, under a plate across its end
	g = m["gaff"]
	(port, starboard), (tip, root), top = g["z"], g["x"], g["top"]
	depth = lambda x: float(np.interp(x, [q[0] for q in g["foot"]], [q[1] for q in g["foot"]]))
	out = [solid([[[x, top, port], [x, top, starboard], [x, depth(x), starboard], [x, depth(x), port]] for x in (root, g["open"])])]
	for z, way in ((port, 1), (starboard, -1)):
		out.append(solid([[[x, top - 0.05, z], [x, top - 0.05, z + way * 0.05], [x, depth(x), z + way * 0.05], [x, depth(x), z]] for x in (g["open"], tip)]))
	out.append(solid([level([[tip, port], [tip, starboard], [g["open"], starboard], [g["open"], port]], h) for h in (top - 0.06, top)]))
	out.append(solid([level([[tip - 0.04, port - 0.06], [tip - 0.04, starboard + 0.06], [tip + 0.06, starboard + 0.06], [tip + 0.06, port - 0.06]], h) for h in (depth(tip) - 0.03, top + 0.03)]))
	middle = (port + starboard) / 2
	(x0, y0), (x1, y1) = g["strut"]
	out.append(rod([x0, y0, middle], [x1, y1, middle], 0.13, segments=12))
	out.append(rod([m["axis"][0] + m["house"]["outline"]["foot"]["aft"] * 0.62, m["house"]["foot"] - m["gussets"]["drop"] - 0.05, m["axis"][1]], [trunk_at(m, g["brace"])[0][0] + 0.1, g["brace"], m["axis"][1]], 0.13, segments=12))
	for path in g["rail"]:
		out.append(railing([[x, top, z] for x, z in path], 0.95, 1.4))
	return out


def masthead(m):
	# A ribbed pole with a ladder, a six-sided grating on brackets with the
	# ladder's way through it, and on that the drum and disc of its antenna
	h = m["masthead"]
	x, z = h["pole"]
	foot, top, half = h["foot"], h["top"], h["half"]
	out = [solid([level([[x - half, z - half], [x + half, z - half], [x + half, z + half], [x - half, z + half]], y) for y in (foot, top - 0.05)])]
	# junction boxes and cable runs up its sides
	for k, y in enumerate(np.arange(foot + 0.7, top - 0.7, 0.62)):
		side = 1 if k % 2 else -1
		out.append({"kind": "box", "centre": [x + 0.02, float(y), z + side * (half + 0.07)], "size": [0.24, 0.42, 0.16], "paint": GREY})
	out.append(post(x + half + 0.05, foot, z, top - foot - 0.1, 0.045))
	outline = h["outline"]
	c = np.mean(outline, axis=0)
	well = h["well"]   # the bay between two corners left open for the ladder
	n = len(outline)
	for k in range(n):
		a, b = np.array(outline[k]), np.array(outline[(k + 1) % n])
		if k != well:
			out.append(tray([a.tolist(), b.tolist(), (c + (b - a) * 0.02).tolist()], top, 0.1, 0.05, 0.03))
		out.append(beam([a[0], top + 0.03, a[1]], [b[0], top + 0.03, b[1]], 0.07, 0.17))
		out.append(knee([x + (a[0] - x) * 0.12, top - 0.75, z + (a[1] - z) * 0.12], [x + (a[0] - x) * 0.12, top - 0.06, z + (a[1] - z) * 0.12], [a[0], top - 0.06, a[1]], 0.06))
	d = h["drum"]
	at = [d["x"], top, d["z"]]
	out.append(turned(at, [0, 1, 0], [[0, 0.16], [d["foot"], 0.16]], segments=12))
	out.append(turned(at, [0, 1, 0], [[d["foot"], d["radius"][0] - 0.06], [d["foot"] + 0.04, d["radius"][0]], [d["foot"] + 0.16, d["radius"][0]], [d["head"] - 0.03, d["radius"][1]], [d["head"], d["radius"][1] - 0.05]], segments=28))
	out.append(turned(at, [0, 1, 0], [[d["head"] - 0.01, 0.17], [d["disc"], 0.12]], segments=12))
	out.append(turned(at, [0, 1, 0], [[d["disc"] - 0.02, d["plate"] * 0.55], [d["disc"], d["plate"] - 0.02], [d["disc"] + 0.05, d["plate"]], [d["disc"] + 0.09, d["plate"] - 0.03], [d["disc"] + 0.15, d["plate"] * 0.55], [d["disc"] + 0.17, 0.05]], segments=32))
	out.append(turned(at, [0, 1, 0], [[d["disc"] + 0.15, 0.06], [d["disc"] + 0.3, 0.045], [d["disc"] + 0.32, 0.028], [h["whip"], 0.02]], segments=10))
	# the ladder up through the open bay
	(lx, lz), way = h["ladder"], h["face"]
	out.append({"kind": "ladder", "bottom": [lx, foot, lz], "top": top + 0.9, "along": way, "width": 0.42, "rungs": 0.3, "paint": RAIL})
	for y in np.arange(foot + 0.8, top - 0.3, 1.3):
		for s in (-0.2, 0.2):
			out.append(rod([lx + way[0] * s, float(y), lz + way[1] * s], [x, float(y), z + way[1] * s * 0.6], 0.02, segments=6))
	# an obstruction lamp out on an arm at two corners
	for i in h["lamps"]:
		a = np.array(outline[i])
		o = a + (a - c) / np.linalg.norm(a - c) * 0.38
		out.append(beam([a[0], top - 0.02, a[1]], [o[0], top - 0.02, o[1]], 0.1, 0.05))
		out.append(turned([o[0], top - 0.02, o[1]], [0, 1, 0], [[0, 0.07], [0.1, 0.07], [0.12, 0.05]], segments=10))
		out.append(turned([o[0], top + 0.1, o[1]], [0, 1, 0], [[0, 0.05], [0.1, 0.05], [0.15, 0.02]], "red", segments=10))
	return out


def disc(m):
	# The middle of the antenna's disc over the masthead, which the photos mark
	h = m["masthead"]
	return [h["drum"]["x"], h["top"] + h["drum"]["disc"] + 0.075, h["drum"]["z"]]


def cluster(x, y, z, height):
	# A communications mast: a pole carrying three pairs of flat panel
	# antennas on arms, under a small discone
	out = [post(x, y, z, height * 0.86, 0.055), post(x, y, z, 0.12, 0.12)]
	middle = y + height * 0.44
	for k in range(4):
		a = math.pi / 4 + k * math.pi / 2
		d, s = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)])
		for rise in (-0.24, 0.24):
			out.append(rod([x, middle + rise, z], np.array([x, middle + rise, z]) + d * 0.35, 0.022, segments=6))
		face = np.array([x, middle, z]) + d * 0.32
		out.append(solid([[face + d * o + s * p + np.array([0, q, 0]) for p, q in ((-0.1, -0.36), (0.1, -0.36), (0.1, 0.36), (-0.1, 0.36))] for o in (0, 0.07)]))
	head = y + height * 0.86
	out.append(turned([x, head, z], [0, 1, 0], [[0, 0.03], [0.02, 0.09], [0.05, 0.09], [0.07, 0.03], [height * 0.14, 0.025]], segments=10))
	for k in range(6):
		a = k * math.pi / 3
		out.append(rod([x, head + 0.03, z], [x + 0.24 * math.cos(a), head - 0.13, z + 0.24 * math.sin(a)], 0.01, segments=4))
	return out


def radar(x, y, z, height, length, turn):
	# A navigation radar: its bar turning on a gearbox on a square post
	a = math.radians(turn)
	d, s = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)])
	c = np.array([x, y, z])
	out = [solid([level([[x - 0.1, z - 0.1], [x + 0.1, z - 0.1], [x + 0.1, z + 0.1], [x - 0.1, z + 0.1]], h) for h in (y, y + height)]), beam([x - 0.25, y + height + 0.05, z], [x + 0.25, y + height + 0.05, z], 0.5, 0.05)]
	box = lambda h, k: [c + d * p * 0.24 * k + s * q * 0.18 * k + np.array([0, h, 0]) for p, q in ((-1, -0.6), (-0.6, -1), (0.6, -1), (1, -0.6), (1, 0.6), (0.6, 1), (-0.6, 1), (-1, 0.6))]
	out.append(solid([box(height + 0.04, 0.9), box(height + 0.1, 1.0), box(height + 0.4, 0.95), box(height + 0.5, 0.6)]))
	out.append(turned(c + [0, height + 0.48, 0], [0, 1, 0], [[0, 0.09], [0.08, 0.09]], segments=12))
	bar = lambda o, k: [c + d * o + s * 0.09 * k * math.cos(t) + np.array([0, height + 0.63 + 0.08 * k * math.sin(t), 0]) for t in np.arange(12) * math.pi / 6]
	out.append(solid([bar(-length / 2, 0.5), bar(-length / 2 + 0.05, 1), bar(length / 2 - 0.05, 1), bar(length / 2, 0.5)], smooth=True))
	return out


def horn(x, y, z, aim):
	# A loudhailer: a flared horn on a bracket, its driver behind
	d = np.array(aim, float) / np.linalg.norm(aim)
	c = np.array([x, y, z]) - d * 0.3
	flare = [[0.0, 0.05], [0.12, 0.075], [0.28, 0.13], [0.42, 0.22], [0.52, 0.33], [0.57, 0.36], [0.59, 0.355], [0.55, 0.32], [0.45, 0.2], [0.3, 0.1], [0.24, 0.02]]
	return [turned(c, d, flare, segments=20), turned(c - d * 0.22, d, [[0, 0.1], [0.02, 0.13], [0.2, 0.13], [0.23, 0.08]], segments=12), post(x, y - 0.5, z, 0.42, 0.05)]


def camera(x, y, z, turn):
	# A television camera under its sunshade on a pan head, on a small
	# bracketed plate over the yard's edge
	a = math.radians(turn)
	plate = [beam([x - 0.6, y - 0.03, z], [x + 0.24, y - 0.03, z], 0.44, 0.05), knee([x - 0.54, y - 0.4, z], [x - 0.54, y - 0.05, z], [x + 0.14, y - 0.05, z], 0.05)]
	d = np.array([math.cos(a), -0.12, math.sin(a)])
	c = np.array([x, y + 0.62, z])
	return plate + [turned([x, y - 0.04, z], [0, 1, 0], [[0, 0.2], [0.07, 0.2], [0.09, 0.15], [0.34, 0.15], [0.36, 0.24], [0.4, 0.24], [0.42, 0.09], [0.55, 0.09]], segments=14),
		turned(c - d * 0.28, d, [[0, 0.09], [0.03, 0.13], [0.5, 0.13], [0.6, 0.145], [0.6, 0.11], [0.55, 0.1], [0.55, 0.02]], segments=14), turned(c + d * 0.262, d, [[0, 0.1], [0.01, 0.1]], GLASS, segments=14)]


def pole(x, y, z, height, radius):
	# A whip or sleeve antenna on its foot
	return [turned([x, y, z], [0, 1, 0], [[0, radius * 3.4], [0.02, radius * 3.4], [0.16, radius * 1.4], [height * 0.62, radius * 1.4], [height * 0.62 + 0.01, radius * 2.4], [height * 0.62 + 0.03, radius * 2.4], [height * 0.62 + 0.04, radius], [height, radius]], segments=10)]


def mushroom(x, y, z, height, radius):
	# A satellite receiver's low dome on a post
	return [turned([x, y, z], [0, 1, 0], [[0, 0.09], [0.03, 0.09], [0.04, 0.045], [height - 0.16, 0.045], [height - 0.13, radius * 0.6], [height - 0.09, radius], [height - 0.05, radius], [height - 0.01, radius * 0.7], [height, 0.02]], segments=18)]


def array(x, y, z, turn, size):
	# A flat antenna tilted back on its frame, facing out along `turn`
	a = math.radians(turn)
	out, side, up = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]), np.array([0, 1, 0])
	face = out * math.cos(math.radians(16)) + up * math.sin(math.radians(16))
	rise = up * math.cos(math.radians(16)) - out * math.sin(math.radians(16))
	c = np.array([x, y + 0.42 + size[1] / 2, z])
	ring = lambda o, k: [c + face * o + side * p * size[0] / 2 * k + rise * q * size[1] / 2 * k for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
	parts = [solid([ring(-0.12, 0.9), ring(-0.06, 1.0), ring(0.12, 1.0)]), {"kind": "box", "centre": [x, y + 0.09, z], "size": [0.55, 0.18, 0.55], "paint": GREY}]
	for s in (-0.3, 0.3):
		parts.append(rod(np.array([x, y + 0.1, z]) + side * s * 0.6, c - face * 0.08 + side * s - rise * size[1] * 0.3, 0.035, segments=6))
	return parts


def lamp(m, y, side):
	# A mast head lamp on the trunk's face, a screen board behind it
	(aft, fore), (port, starboard) = trunk_at(m, y)
	x, z = (fore if side > 0 else aft), m["axis"][1] - 0.25 * side
	out = [beam([x - side * 0.05, y, z], [x + side * 0.5, y, z], 0.5, 0.07), {"kind": "box", "centre": [x + side * 0.16, y + 0.22, z], "size": [0.03, 0.36, 0.95], "paint": GREY}]
	out.append(turned([x + side * 0.32, y - 0.02, z], [0, 1, 0], [[0, 0.17], [0.09, 0.17], [0.11, 0.1]], segments=14))
	out.append(turned([x + side * 0.32, y + 0.08, z], [0, 1, 0], [[0, 0.09], [0.2, 0.09]], GLASS, segments=14))
	out.append(turned([x + side * 0.32, y + 0.28, z], [0, 1, 0], [[0, 0.12], [0.05, 0.12], [0.08, 0.06]], DARK, segments=14))
	return out


def flood(at, aim, hooded=False, size=0.35, wide=None, to=None):
	# A floodlight at its lamp's middle, aimed along `aim`: a ribbed can with a
	# heavy rim round a bright reflector, on a U-shaped yoke; `hooded`, a dark
	# can whose blue glass sits under a visor; or, `wide` metres across, a
	# shallow rectangular housing with glass over its whole front; `to` is
	# the place on what carries it that an arm runs to, from its yoke's foot
	# or a wide one's back
	c, d = np.array(at, float), np.array(aim, float) / np.linalg.norm(aim)
	side = np.cross(d, (0, 1, 0))
	side = side / np.linalg.norm(side)
	up = np.cross(side, d)
	r = size / 2
	if wide:
		ring = lambda along, w, h: [c + d * along + side * q * w / 2 + up * e * h / 2 for q, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
		out = [solid([ring(-0.2, wide * 0.8, size * 0.45), ring(-0.1, wide * 0.97, size * 0.92), ring(0.09, wide, size), ring(0.1, wide - 0.07, size - 0.07), ring(0.05, wide - 0.09, size - 0.09)]),
			solid([ring(0.045, wide - 0.1, size - 0.1), ring(0.062, wide - 0.1, size - 0.1)], "lights")]
		for q in (-0.22, 0.22):
			foot = c - d * 0.06 + side * q * wide
			out.append(rod(foot - up * size * 0.45, foot - [0, size * 0.72, 0], 0.045))
		return greyed(out + ([rod(c - d * 0.17, to, 0.04)] if to else []))
	if hooded:
		r *= 0.8
		out = [turned(c, d, [[-0.2, r * 0.45], [-0.17, r * 0.75], [-0.05, r * 0.95], [0.02, r], [0.07, r], [0.07, r * 0.88], [0.03, r * 0.86]], DARK, 16),
			turned(c, d, [[0.02, r * 0.88], [0.035, r * 0.6]], "blue", 16)]
		# the visor: a shell over the glass's upper half, longest at its top
		shell = []
		for a in np.radians(np.linspace(-15, 195, 11)):
			way = side * math.cos(a) + up * math.sin(a)
			reach = 0.09 + 0.17 * max(0.0, math.sin(a)) ** 0.8
			shell.append([c + d * 0.03 + way * r * 0.98, c + d * 0.03 + way * r * 1.05, c + d * reach + way * r * 1.1, c + d * reach + way * r * 1.03])
		out.append(solid(shell, DARK, True))
		drop, arm = 0.2, r * 1.16
	else:
		out = [turned(c, d, [[-0.19, r * 0.35], [-0.17, r * 0.55], [-0.1, r * 0.68], [-0.02, r * 0.76], [0.0, r * 0.96], [0.03, r], [0.06, r], [0.075, r * 0.9], [0.07, r * 0.8], [0.03, r * 0.78]], GREY, 16),
			turned(c, d, [[0.02, r * 0.8], [0.045, r * 0.55], [0.055, r * 0.2]], "lights", 16)]
		drop, arm = 0.25, r * 1.18
	# its yoke, square under it whatever way it is tilted
	level_side = side * arm
	path = [c + level_side, c + level_side - [0, drop * 0.55, 0], c + level_side * 0.55 - [0, drop, 0], c - level_side * 0.55 - [0, drop, 0], c - level_side - [0, drop * 0.55, 0], c - level_side]
	out.append({"kind": "sweep", "path": [q.tolist() for q in path], "radius": 0.016, "segments": 6, "paint": DARK if hooded else GREY})
	for s in (-1, 1):
		out.append(rod(c + level_side * s * 1.08, c + level_side * s * 0.8, 0.028, DARK if hooded else GREY))
	out.append(rod(c - [0, drop + 0.06, 0], c - [0, drop - 0.015, 0], 0.045))
	if to:
		out.append(rod(c - [0, drop + 0.03, 0], to, 0.03, segments=6))
	return greyed(out)


def turret(x, y, z, turn, foot=1.0):
	# A stabilised camera: two box sensors side by side under their sunshades,
	# slung between the arms of a yoke on a post, its foot `foot` below them
	a = math.radians(turn)
	d, s, up = np.array([math.cos(a), 0, math.sin(a)]), np.array([-math.sin(a), 0, math.cos(a)]), np.array([0, 1, 0])
	c = np.array([x, y, z])
	block = lambda m, w, h, l0, l1, k=1.0: solid([[m + s * q * w / 2 * j + up * e * h / 2 * j + d * o for q, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))] for o, j in ((l0, k), (l1, 1.0))])
	out = [turned(c - up * 1.0, up, [[1.0 - foot, 0.22], [1.04 - foot, 0.22], [1.05 - foot, 0.13], [0.34, 0.13], [0.36, 0.2], [0.47, 0.2]], segments=16)]
	low, high, reach = c - up * 0.5, c + up * 0.05, 0.6
	# the yoke: its arms leaning out from the turntable up to their bearings
	path = [high - s * reach, low + up * 0.12 - s * reach, low - s * reach * 0.62, low + s * reach * 0.62, low + up * 0.12 + s * reach, high + s * reach]
	profile = []
	for i, q in enumerate(path):
		t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)])
		t = t / np.linalg.norm(t)
		n = np.cross(d, t)
		profile.append([q + n * 0.05 + d * 0.13, q + n * 0.05 - d * 0.13, q - n * 0.05 - d * 0.13, q - n * 0.05 + d * 0.13])
	out.append(solid(profile))
	for k in (-1, 1):
		out.append(turned(high + s * k * (reach - 0.08), s * k, [[0, 0.16], [0.16, 0.16], [0.19, 0.12]], segments=16))
		m = high + s * k * 0.26
		out.append(block(m, 0.36, 0.34, -0.3, 0.34, 0.8))
		# its lens in a dark face, and the sunshade over both
		out.append(turned(m + d * 0.33, d, [[0, 0.13], [0.04, 0.13], [0.04, 0.1], [0.02, 0.1]], DARK, 16))
		out.append(turned(m + d * 0.352, d, [[0, 0.1], [0.006, 0.1]], GLASS, 16))
		out.append(solid([[m + up * (0.165 + h) + s * q * 0.21 + d * o for q, o in ((-1, -0.34), (1, -0.34), (1, 0.52), (-1, 0.52))] for h in (0, 0.03)], "white"))
	out.append(rod(high - s * (reach - 0.05), high + s * (reach - 0.05), 0.06))
	return out


KINDS = {"turrets": turret, "clusters": cluster, "radars": radar, "horns": horn, "cameras": camera, "poles": pole, "mushrooms": mushroom, "arrays": array}


def parts(m):
	out = trunk(m)
	for r in m["rings"]:
		out += ring(m, r)
	for p in m["platforms"]:
		out += platform(m, p)
	out += house(m)
	for y in m["yards"]:
		out += yard(m, y)
	out += gaff(m) + masthead(m)
	for kind, make in KINDS.items():
		for place in m.get(kind, []):
			out += greyed(make(*place))
	for y, side in m.get("lamps", []):
		out += lamp(m, y, side)
	for b in m.get("boxes", []):
		out.append({"kind": "box", "centre": b[:3], "size": b[3:], "paint": GREY})
	for b in m.get("solids", []):
		out.append(solid(b))
	return out
