# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burke's paint: the colour, roughness, metalness and relief of any
# point of her from its place, the way it faces and its finish. Every number is
# in facts.json, layout.paint; heights there are over the band. numpy only.
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent) if str(p) not in sys.path]
import arms  # noqa: E402
import below  # noqa: E402
from brush import covered_at, eased, figure, mixed, noise, over, polygon, rectangle, ring, stroke, union  # noqa: E402
from ship import L  # noqa: E402

P, BAND = L["paint"], L["waterline"]["band"]
TONE = {k: np.array(v, np.float32) for k, v in P["colours"].items()}
# How rough each finish is: a hull's paint catches a little of the sky, a deck's grit none
ROUGH = {"grey": 0.6, "deck": 0.95, "panel": 0.5, "radome": 0.5, "boot": 0.55, "antifouling": 0.75, "lid": 0.85, "raft": 0.45, "rubber": 0.8, "window": 0.7, "canvas": 0.92, "soot": 0.9, "dark": 0.85, "steel": 0.42, "bronze": 0.4,
	"white": 0.6, "ring": 0.6, "orange": 0.6, "red": 0.6, "badge": 0.5}
METAL = {"steel": 0.75, "bronze": 0.8}
# Letters as strokes in a cell one wide and one high
LETTERS = {"T": [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]], "E": [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, 0.5), (0.8, 0.5)]], "D": [[(0, 0), (0, 1), (0.72, 1), (1, 0.75), (1, 0.25), (0.72, 0), (0, 0)]],
	"S": [[(1, 0.82), (0.78, 1), (0.22, 1), (0, 0.82), (0, 0.66), (0.2, 0.5), (0.8, 0.5), (1, 0.34), (1, 0.18), (0.78, 0), (0.22, 0), (0, 0.18)]], "V": [[(0, 1), (0.5, 0), (1, 1)]], "N": [[(0, 0), (0, 1), (1, 0), (1, 1)]],
	"U": [[(0, 1), (0, 0.2), (0.22, 0), (0.78, 0), (1, 0.2), (1, 1)]], "J": [[(0.8, 1), (0.8, 0.2), (0.6, 0), (0.2, 0), (0, 0.2)]], "A": [[(0, 0), (0.5, 1), (1, 0)], [(0.2, 0.33), (0.8, 0.33)]], "L": [[(0, 1), (0, 0), (0.78, 0)]],
	"C": [[(1, 0.8), (0.78, 1), (0.22, 1), (0, 0.8), (0, 0.2), (0.22, 0), (0.78, 0), (1, 0.2)]], "K": [[(0, 0), (0, 1)], [(1, 1), (0, 0.42)], [(0.35, 0.62), (1, 0)]], "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.5), (1, 0.5)]],
	"I": [[(0.5, 0), (0.5, 1)]], "M": [[(0, 0), (0, 1), (0.5, 0.3), (1, 1), (1, 0)]], "O": [[(0.22, 0), (0.78, 0), (1, 0.2), (1, 0.8), (0.78, 1), (0.22, 1), (0, 0.8), (0, 0.2), (0.22, 0)]],
	"P": [[(0, 0), (0, 1), (0.75, 1), (1, 0.85), (1, 0.62), (0.75, 0.48), (0, 0.48)]], "R": [[(0, 0), (0, 1), (0.75, 1), (1, 0.85), (1, 0.62), (0.75, 0.48), (0, 0.48)], [(0.5, 0.48), (1, 0)]], "B": [[(0, 0), (0, 1), (0.75, 1), (0.95, 0.85), (0.95, 0.65), (0.75, 0.52), (0, 0.52)], [(0.75, 0.52), (1, 0.36), (1, 0.16), (0.75, 0), (0, 0)]], "G": [[(1, 0.82), (0.78, 1), (0.22, 1), (0, 0.8), (0, 0.2), (0.22, 0), (0.78, 0), (1, 0.2), (1, 0.45), (0.6, 0.45)]]}
ROUND = {"1": [[(0.35, 0), (0.35, 1)]], "2": [[(0, 0.72), (0.08, 0.9), (0.3, 1), (0.7, 1), (0.92, 0.9), (1, 0.72), (0.9, 0.5), (0, 0), (1, 0)]],
	"5": [[(0.95, 1), (0.1, 1), (0.05, 0.56), (0.3, 0.63), (0.7, 0.63), (0.95, 0.5), (1, 0.32), (0.92, 0.12), (0.7, 0), (0.3, 0), (0, 0.16)]],
	"8": [[(0.3, 0.52), (0.08, 0.63), (0.04, 0.8), (0.28, 1), (0.72, 1), (0.96, 0.8), (0.92, 0.63), (0.7, 0.52), (0.3, 0.52), (0.05, 0.36), (0, 0.18), (0.25, 0), (0.75, 0), (1, 0.18), (0.95, 0.36), (0.7, 0.52)]],
	"9": [[(1, 0.7), (0.92, 0.52), (0.7, 0.42), (0.3, 0.42), (0.08, 0.52), (0, 0.71), (0.08, 0.9), (0.3, 1), (0.7, 1), (0.92, 0.9), (1, 0.7), (1, 0.3), (0.92, 0.1), (0.7, 0), (0.3, 0), (0.06, 0.12)]]}


def lettered(x, y, strokes, left, foot, wide, high, width):
	# How far each point lies from a letter's edge
	half = width / 2
	at = lambda p: (left + half + p[0] * (wide - width), foot + half + p[1] * (high - width))
	return union(*(stroke(x, y, at(a), at(b), width) for s in strokes for a, b in zip(s, s[1:])))


# --- the hull's marks -----------------------------------------------------------

SHIPS = P["ships"]   # what identifies each ship that wears this model. ship, below, is one of its entries, or None for her bare paint


def marked(node, finish, corners, normals):
	# Which triangles can carry what identifies a ship: they have a sheet of their own, the only one that differs from ship to ship
	low, high, grey = corners.min(1), corners.max(1), finish == "grey"
	out = (finish == "badge") | ((node == "gun_train") & grey & (normals[:, 0] < -0.25))
	for name in ("number", "quarter", "name"):
		x, y, z = P["marked"][name]
		box = np.array([x, [y[0] + BAND, y[1] + BAND], z])
		out |= (node == "hull") & grey & (low < box[:, 1]).all(1) & (high > box[:, 0]).all(1) & (np.abs(normals[:, 1]) < 0.92)
	return out


def within(name, x, y):
	(a, b), (c, d), _ = P["marked"][name]
	return (x > a) & (x < b) & (y > c) & (y < d)


def number(x, y, starboard, digits):
	# The bow number's figures and their shadow: distances. Read from outside, so its own axis runs aft on the port side and forward on the other
	n = P["number"]
	middle, up = n["starboard" if starboard else "port"]
	v = y - up
	u = (x - middle if starboard else middle - x) + n["lean"] * (v - n["foot"]) * (1 if starboard else -1)
	shapes = [(n["figures"][d], left) for d, left in zip(digits, n["slots"])]
	figure_ = lambda a, b, f: np.maximum(polygon(a, b, f["outline"]), -union(*(polygon(a, b, h) for h in f["holes"]))) if f["holes"] else polygon(a, b, f["outline"])
	drawn = lambda a, b: union(*(figure_(a - left, b, f) for f, left in shapes))
	steps = [drawn(u - n["shadow"][0] * k / 5, v - n["shadow"][1] * k / 5) for k in range(6)]
	return steps[0], union(*steps)


def quarter(x, y, starboard, digits):
	q = P["quarter"]
	start, foot = q["starboard" if starboard else "port"]
	u = x - start if starboard else start - x
	return union(*(lettered(u, y, ROUND[k], left, foot, q["wide"], q["high"], q["stroke"]) for k, left in zip(digits, q["left"])))


def draught(x, y, starboard):
	d, out = P["draught"], np.full(len(x), np.inf)
	(wide, high), gap = d["size"], d["gap"]
	for middle, low, top in d["columns"]:
		u = x - middle if starboard else middle - x
		for n in range(low, top + 1):
			foot = (n - d["zero"]) * 0.3048
			mine = np.flatnonzero((np.abs(u) < 0.2) & (y > foot - 0.03) & (y < foot + high + 0.03))
			if len(mine):
				out[mine] = np.minimum(out[mine], union(*(figure(u[mine], y[mine], k, -gap / 2 - wide + i * (wide + gap), foot, wide, high, d["stroke"]) for i, k in enumerate(str(n)))))
	return out


def hull(at, x, y, z, colour, relief, texel, is_, ship):
	# at: the texels on her plating
	p, starboard = P["plates"], z > 0
	grey, i = is_("grey"), at
	if len(i):
		# plates welded edge to edge, each a hair off its neighbours' shade, hollowed between the frames and stringers behind them
		high, long_ = p["high"], p["long"]
		row = np.floor((y[i] - p["foot"]) / high)
		along = x[i] / long_ + np.where(row % 2 == 0, 0.0, 0.5)
		plate = mixed(np.floor(along), row, np.sign(z[i]), 11) * 2 - 1
		colour[i] *= (1 + 0.010 * plate)[:, None]
		level = (y[i] - p["foot"]) / high
		seam = np.minimum(np.abs(along - np.round(along)) * long_, np.abs(level - np.round(level)) * high)
		bead = covered_at(seam - p["bead"], texel[i])
		colour[i] *= (1 + 0.09 * bead * grey[i])[:, None]   # her beads stand a shade lighter in dvids9969446
		fore = eased(x[i], 38, 44)
		bay = lambda pitch: np.abs(np.sin(math.pi * x[i] / pitch))
		rib = np.abs(np.sin(math.pi * y[i] / p["ribs"]))
		uneven = 0.7 + 0.5 * mixed(np.floor(x[i] / p["frames"][1]), np.floor(y[i] / high), np.sign(z[i]), 12)
		hollow = fore * bay(p["frames"][0]) ** 0.7 * 0.6 + (1 - fore) * np.sqrt(bay(p["frames"][1])) * rib ** 0.8
		relief[i] += 0.0025 * bead - p["dish"] * uneven * hollow
		# her drains and discharges, and three round ports to port, each a dark crescent where its bore is open
		for side, name in ((False, "port"), (True, "starboard")):
			for cx, cy, r in P["holes"][name]:
				k = i[(starboard[i] == side) & (np.abs(x[i] - cx) < r + 0.3) & (y[i] < cy + r + 0.1) & (y[i] > cy - 1.6)]
				if len(k):
					far = np.hypot(x[k] - cx, y[k] - cy)
					stain = np.clip(1 - np.abs(x[k] - cx) / (r * 0.8), 0, 1) * eased(cy - y[k], 0, r) * (1 - eased(cy - y[k], 0.3, 1.5))
					colour[k] = over(colour[k], TONE["rust"], 0.13 * stain)
					colour[k] = over(colour[k], TONE["dark"], covered_at(far - r, texel[k]))
		for cx, cy, r, open_ in P["ports"]:
			k = i[~starboard[i] & (np.abs(x[i] - cx) < r + 0.2) & (np.abs(y[i] - cy) < r + 0.2)]
			if len(k):
				far = np.hypot(x[k] - cx, y[k] - cy)
				colour[k] = over(colour[k], TONE["dark"], 0.6 * covered_at(np.abs(far - r) - 0.015, texel[k]))
				colour[k] = over(colour[k], TONE["dark"], covered_at(np.maximum(far - r, r - np.hypot(x[k] - cx - open_, y[k] - cy + open_ * 0.3)), texel[k]))
	# the bow number: light on the haze grey, with a dark shadow
	for side in (False, True):
		digits = ship and ship.get("number")
		k = np.flatnonzero(grey & (starboard == side) & within("number", x, y))
		k = k[np.isin(k, at)]
		if len(k) and digits:
			face, shadow = number(x[k], y[k], side, digits)
			colour[k] = over(colour[k], TONE["shadow"], covered_at(shadow, texel[k]))
			colour[k] = over(colour[k], TONE["letter"], covered_at(face, texel[k]))
		k = np.flatnonzero(grey & (starboard == side) & within("quarter", x, y))
		k = k[np.isin(k, at)]
		if len(k) and digits:
			colour[k] = over(colour[k], TONE["letter"] * 0.92, 0.9 * covered_at(quarter(x[k], y[k], side, digits), texel[k]))
		k = np.flatnonzero((starboard == side) & (x > 64.8) & (x < 66.5) & (y < 0.1) & (y > -6))
		k = k[np.isin(k, at)]
		if len(k):
			colour[k] = over(colour[k], TONE["white"], covered_at(draught(x[k], y[k], side), texel[k]))


def transom(k, y, z, colour, texel, n):
	n = {**P["name"], **n}
	letters = [c for c in n["text"] if c != " "]
	shape = union(*(lettered(z[k], y[k], LETTERS[c], left, n["foot"], n["wide"], n["high"], n["stroke"]) for c, left in zip(letters, n["left"])))
	colour[k] = over(colour[k], TONE[n["tone"]] * n["share"], covered_at(shape, texel[k]))


def washed(k, x, y, place, colour):
	# The band and what is under it: salt where the sea dries, weed at the water, scum below
	q = place[k]
	long_ = noise(q * (1, 1, 0), (9, 0.05, 9), 12)
	wet = y[k] + BAND   # above the water
	wash = eased(wet, -0.45, -0.05) * (1 - eased(wet, 0.18, 0.32)) * (0.4 + 0.35 * long_)
	colour[k] = over(colour[k], np.array([0.055, 0.056, 0.055], np.float32), np.clip(0.6 * wash, 0, 1))
	salt = np.exp(-(((wet - 0.10 - 0.05 * noise(q * (1, 0, 1), 3.0, 14)) / 0.05) ** 2)) * eased(noise(q, (2.5, 0.05, 2.5), 15), -0.1, 0.6)
	colour[k] = over(colour[k], TONE["salt"], 0.12 * salt)
	deep = 1 - eased(wet, -1.2, -0.2)
	colour[k] = over(colour[k], TONE["scum"], np.clip(deep * (0.2 + 0.2 * noise(q, 1.6, 19)), 0, 1))


# --- the decks' lines -----------------------------------------------------------

def hatch(x, z, cx, cz, half, across):
	# A flush hatch: how far in from its rounded outline
	r = min(half, across) * 0.55
	return np.hypot(np.maximum(np.abs(x - cx) - half + r, 0), np.maximum(np.abs(z - cz) - across + r, 0)) - r


def hatched(k, x, z, hatches, colour, relief, texel):
	for cx, cz, half, across in hatches:
		m = k[(np.abs(x[k] - cx) < half + 0.3) & (np.abs(z[k] - cz) < across + 0.3)]
		d = hatch(x[m], z[m], cx, cz, half, across)
		colour[m] = over(colour[m], TONE["dark"], 0.8 * covered_at(np.abs(d) - 0.025, texel[m]))
		colour[m] = over(colour[m], TONE["deck"] * 0.72, 0.6 * covered_at(np.abs(d + 0.09) - 0.05, texel[m]))
		wheel = ring(x[m], z[m], cx, cz, min(half, across) * 0.42, min(half, across) * 0.36)
		colour[m] = over(colour[m], TONE["dark"], 0.6 * covered_at(wheel, texel[m]))
		relief[m] += 0.006 * covered_at(d, texel[m])


def flight(k, x, z, colour, relief, texel):
	# The landing deck, every mark a distance on the plan
	f, w = P["flight"], P["flight"]["line"]
	u, v, t = x[k], z[k], texel[k]
	lay = lambda shape, tone, amount=1.0: colour.__setitem__(k, over(colour[k], TONE[tone] if isinstance(tone, str) else tone, amount * covered_at(shape, t)))
	bar = lambda x0, x1, z0, z1: rectangle(u, v, x0, x1, z0, z1)
	# the tie-down cups and the tracks go under the lines
	c = f["cups"]
	(ax, az), (dx, dz) = c["at"], c["pitch"]
	r = np.full(len(u), np.inf)
	for half in (0, 0.5):
		a, b = (u - ax) / dx - half, (v - az) / dz - half
		r = np.minimum(r, np.hypot((a - np.round(a)) * dx, (b - np.round(b)) * dz))
	inside = (np.abs(v) < 7.0) & (u > -76.5) & (u < -56)
	r = np.where(inside, r, np.inf)
	lay(r - c["worn"], TONE["deck"] * 1.35, 0.5)
	lay(r - c["radius"], "dark", 0.9)
	a, b = (u - ax) / dx, (v - az) / dz
	cross = np.where(r < c["radius"], np.minimum(np.abs((a * 2 - np.round(a * 2)) * dx / 2), np.abs((b * 2 - np.round(b * 2)) * dz / 2)) - 0.012, np.inf)
	lay(cross, "steel", 0.7)
	n = f["track"]
	for s in (-1, 1):
		p, q = (np.array([e[0], s * e[1]]) for e in n["ends"])
		long_ = float(np.hypot(*(q - p)))
		way = (q - p) / long_
		along, off = (u - p[0]) * way[0] + (v - p[1]) * way[1], np.abs((v - p[1]) * way[0] - (u - p[0]) * way[1])
		within = np.maximum(-along, along - long_)
		lay(np.maximum(off - n["half"], within), TONE["deck"] * 0.86, 0.85)
		lay(np.maximum(np.abs(off - n["half"]) - 0.012, within), "dark", 0.7)
		pitch, rows = n["bolts"]
		for row in rows:
			lay(np.maximum(np.hypot(along - np.round(along / pitch) * pitch, off - row) - 0.021, within), TONE["steel"] * 1.5, 0.55)
		lay(np.maximum(off - n["slot"] / 2, within), "dark")
	hatched(k, x, z, f["hatches"], colour, relief, texel)
	# the white lines
	b = f["box"]
	port, fore, aft = b["port"], b["fore"], b["aft"]
	side = b["starboard"]
	line = [bar(aft - w / 2, fore + w / 2, port - w / 2, port + w / 2), bar(fore - w / 2, fore + w / 2, port, side[-1][1] + w / 2), bar(aft - w / 2, aft + w / 2, port, side[0][1] + w / 2)]
	line += [bar(p[0] - w / 2, q[0] + w / 2, min(p[1], q[1]) - w / 2, max(p[1], q[1]) + w / 2) for p, q in zip(side, side[1:])]
	line.append(bar(*f["centreline"], -w / 2, w / 2))
	cx, cz, outer, inner = f["circle"]
	line.append(ring(u, v, cx, cz, outer, inner))
	line.append(ring(u, v, *f["spot"], -1))
	at, r, places = f["discs"]
	line += [ring(u, v, at, q, r, -1) for q in places]
	for (at, half, wide, places), tab in ((f["tees"], 0.30), (f["dashes"], 0.36)):
		for q in places:
			line += [bar(at - wide / 2, at + wide / 2, q - half, q + half), bar(at - wide / 2 - tab, at, q - 0.15, q + 0.15)]
	line += [bar(q - r, q + r, s - r, s + r) for q, s, r in f["squares"]]
	line += [bar(q - w / 2, q + w / 2, z0, z1) for q, z0, z1 in f["ticks"]]
	worn = 0.90 + 0.08 * noise(np.stack([u, 0 * u, v], -1), 0.5, 31)
	lay(union(*line), "line", worn)
	for q, s, r in f["yellow"]:
		lay(ring(u, v, q, s, r, 0.07), "yellow", worn)
	q, s, r = f["plate"]
	lay(bar(q - r, q + r, s - r, s + r), "yellow", worn)


def forecastle(k, x, z, colour, relief, texel):
	f, w = P["bow"], P["bow"]["line"]
	u, v, t = x[k], z[k], texel[k]
	hatched(k, x, z, f["hatches"], colour, relief, texel)
	x0, x1, z0, z1 = f["box"]
	box = np.maximum(rectangle(u, v, x0 - w / 2, x1 + w / 2, z0 - w / 2, z1 + w / 2), -rectangle(u, v, x0 + w / 2, x1 - w / 2, z0 + w / 2, z1 - w / 2))
	worn = 0.88 + 0.10 * noise(np.stack([u, 0 * u, v], -1), 0.5, 32)
	colour[k] = over(colour[k], TONE["line"], worn * covered_at(np.minimum(box, np.abs(u - f["across"]) - w / 2), t))
	cx, cz, r, wide = f["circle"]
	colour[k] = over(colour[k], TONE["red"], 0.8 * covered_at(ring(u, v, cx, cz, r + wide / 2, r - wide / 2), t))


# --- the gun's back, the badge ---------------------------------------------------

def laid(photo, corners):
	# The plane map that carries four corners of a photo to four places on a face
	a, b = [], []
	for (u, v), (x, y) in zip(photo, corners):
		u, v = u / 500, v / 500
		a += [[u, v, 1, 0, 0, 0, -x * u, -x * v], [0, 0, 0, u, v, 1, -y * u, -y * v]]
		b += [x, y]
	h = np.append(np.linalg.solve(np.array(a), np.array(b)), 1).reshape(3, 3)

	def put(p):
		q = h @ (p[0] / 500, p[1] / 500, 1)
		return q[0] / q[2], q[1] / q[2]
	return put


def star(x, y, cx, cy, radius):
	points = [(cx + radius * (1 if i % 2 == 0 else 0.42) * math.sin(math.pi * i / 5), cy + radius * (1 if i % 2 == 0 else 0.42) * math.cos(math.pi * i / 5)) for i in range(10)]
	return polygon(x, y, points)


def gunhouse(k, x, y, z, colour, texel):
	# Alaska's flag over the crossed guns, seen from behind: starboard to the right
	f, g = P["flag"], P["guns"]
	foot = L["mounts"]["list"][0]["place"]
	v, u, t = y[k] - foot[1], z[k], texel[k]
	back = x[k] - foot[0]
	(low, a), (high, b) = f["knee"], f["brow"]
	upper = (v > low - 0.004) & (v < high + 0.01) & (back < -1.75) & (np.abs(u) < a + (b - a) * (v - low) / (high - low) + 0.004)
	colour[k[upper]] = TONE["flag"]
	put = laid(f["photo"], [(-b, high), (b, high), (a, low), (-a, low)])
	stars = [star(u, v, *put(s), f["star"]) for s in f["stars"]] + [star(u, v, *put(f["pole"][0]), f["pole"][1])]
	colour[k] = over(colour[k], TONE["gold"], covered_at(union(*stars), t) * upper)
	lower = ~upper & (back < -1.5)
	shapes = []
	for p, q in g["strokes"]:
		p, q = np.array(p), np.array(q)
		way = (q - p) / np.hypot(*(q - p))
		side = np.array([-way[1], way[0]])
		corners = [(0, g["muzzle"]), (0.86, g["breech"] * 0.7), (0.86, g["breech"]), (1, g["breech"])]
		long_ = np.hypot(*(q - p))
		outline = [p + way * long_ * s + side * wide / 2 for s, wide in corners] + [p + way * long_ * s - side * wide / 2 for s, wide in corners[::-1]]
		shapes.append(polygon(u, v, outline))
	for shape in shapes:
		colour[k] = over(colour[k], TONE["shadow"] * 0.6, covered_at(shape - g["edge"], t) * lower)
		colour[k] = over(colour[k], TONE["dark"] * 0.6, covered_at(shape, t) * lower)


def words(lay, u, v, edge, a, border, rim, high, tone, lines):
	# The words round a badge's border: the upper ones stand on the field, the lower ones on the rim, both read from left to right
	turned, middle = np.degrees(np.arctan2(u, v)), -rim - (border - rim) / 2
	for line, first, last, way in lines:
		for i, c in enumerate(line):
			if c == " ":
				continue
			angle = first + (last - first) * i / (len(line) - 1)
			off = np.radians((turned - angle + 180) % 360 - 180) * (a - border / 2) * way
			near = np.flatnonzero(np.abs(off) < 0.08)
			shape = np.full(len(u), np.inf)
			strokes = LETTERS.get(c) or ROUND[c]
			shape[near] = lettered(off[near], (edge[near] - middle) * way, strokes, -high * 0.36, -high / 2, high * 0.72, high, high * 0.17)
			lay(shape, tone)


def stevens(lay, u, v, edge, a, b):
	p = P["badge"]
	lay(edge, "orange")
	lay(edge + p["rim"], "white")
	words(lay, u, v, edge, a, p["border"], p["rim"], p["letters"], "flag", (("USS TED STEVENS", -84, 84, 1), ("DDG 128", 218, 142, -1)))
	lay(edge + p["border"], "flag")
	inside = edge + p["border"] + 0.025
	lay(inside, "field")
	cut = lambda shape: np.maximum(shape, inside)
	for s in (-1, 1):
		lay(cut(polygon(u, v, [(s * 0.26, 0.56), (s * 0.22, 0.60), (s * 0.12, 0.18), (s * 0.20, 0.16)])), "dark")   # the flukes
	lay(cut(polygon(u, v, [(-0.42, -0.02), (-0.24, 0.16), (-0.12, 0.10), (0, 0.27), (0.12, 0.10), (0.24, 0.16), (0.42, -0.02), (0.42, -0.2), (-0.42, -0.2)])), [0.25, 0.10, 0.09])
	lay(cut(polygon(u, v, [(-0.30, 0.10), (-0.24, 0.16), (-0.18, 0.12), (-0.24, 0.06)])), "white")
	lay(cut(polygon(u, v, [(0.30, 0.10), (0.24, 0.16), (0.18, 0.12), (0.24, 0.06)])), "white")
	lay(cut(polygon(u, v, [(-0.12, 0.10), (0, 0.27), (0.12, 0.10), (0, 0.04)])), "white")
	for drop in (0, 0.10):
		lay(cut(union(stroke(u, v, (-0.40, -0.20 - drop), (0, -0.02 - drop), 0.045), stroke(u, v, (0, -0.02 - drop), (0.40, -0.20 - drop), 0.045))), "white")
	lay(cut(polygon(u, v, [(-0.42, -0.30), (0, -0.12), (0.42, -0.30), (0.42, -0.8), (-0.42, -0.8)])), "flag", 0.9)
	lay(cut(np.maximum(ring(u, v, 0, -0.18, 0.46, 0.34), v + 0.24)), "white")
	lay(ring(u, v, 0, -0.30, 0.13, -1), "gold")


def lucas(lay, u, v, edge, a, b):
	# Read off her badge laid flat, 600 pixels a metre from the plate's upper left corner: the Medal of Honor and its ribbon, and the ship under it
	x, y = (u + a) * 600, (b - v) * 600
	shape = lambda *points: polygon(x, y, points) / 600
	line = lambda p, q, wide: stroke(x, y, p, q, wide) / 600
	disc = lambda cx, cy, r: (np.hypot(x - cx, y - cy) - r) / 600
	lay(edge, [0.56, 0.36, 0.09])
	strand = np.abs((np.arctan2(u, v) * a + edge) / 0.034 % 1 - 0.5) * 0.034 - 0.004
	lay(np.maximum(strand, edge), [0.72, 0.62, 0.36])
	lay(edge + 0.055, [0.16, 0.012, 0.04])
	words(lay, u, v, edge, a, 0.19, 0.055, 0.08, "white", (("USS JACK", -43, -6, 1), ("H LUCAS", 14, 48, 1), ("DDG 125", 212, 156, -1)))
	lay(shape((447, 57), (522, 68), (531, 107), (462, 98)), "white")
	lay(shape((447, 57), (483, 62), (489, 82), (456, 78)), "flag")
	for drop in (74, 88, 102):
		lay(np.maximum(line((456, drop - 4), (531, drop + 5), 5), shape((447, 57), (522, 68), (531, 107), (462, 98))), "red")
	inside = edge + 0.20
	lay(edge + 0.19, "white")
	lay(inside, [0.42, 0.45, 0.66])
	cut = lambda s: np.maximum(s, inside)
	lay(cut((y - 330) / 600), [0.27, 0.32, 0.57])   # deeper overhead
	lay(cut((545 - y) / 600), [0.012, 0.045, 0.14])   # the sea
	for points in (((100, 500), (200, 450), (250, 450), (250, 600), (110, 610)), ((640, 545), (690, 550), (765, 590), (640, 605)), ((110, 625), (190, 632), (120, 650)), ((660, 625), (748, 618), (755, 632), (700, 640))):
		lay(cut(shape(*points)), [0.62, 0.67, 0.76])
	lay(cut(shape((330, 290), (400, 200), (520, 195), (605, 320), (640, 430), (640, 560), (240, 560), (215, 460), (245, 390))), [0.012, 0.018, 0.045])   # the mountain
	for points in (((190, 215), (285, 145), (400, 213), (400, 312), (350, 300)), ((540, 233), (655, 180), (740, 262), (540, 322))):
		lay(cut(shape(*points)), [0.02, 0.21, 0.62])
	lay(cut(shape((390, 203), (405, 165), (440, 128), (470, 106), (492, 126), (528, 160), (530, 205), (500, 192), (460, 178), (425, 196))), [0.66, 0.68, 0.70])   # the flag raisers
	# the medal: an anchor over a star of five points down, a trefoil on each, and the ring they stand on
	gold, bronze = [0.60, 0.36, 0.12], [0.40, 0.21, 0.08]
	lay(cut(shape((342, 302), (362, 345), (400, 378), (465, 392), (530, 380), (566, 352), (586, 328), (580, 370), (545, 402), (465, 416), (385, 400), (348, 360))), gold)
	star_ = shape((238, 312), (445, 440), (690, 362), (643, 588), (812, 785), (560, 790), (425, 965), (300, 772), (72, 722), (268, 548))
	trefoils = union(*(disc(px + dx, py + dy, 17) for px, py in ((238, 312), (690, 362), (812, 785), (72, 722)) for dx, dy in ((-15, 4), (15, 4), (0, -13), (0, 8))))
	low = np.maximum(union(star_, trefoils), edge + 0.055)
	lay(low, gold)
	lay(np.maximum(star_ + 0.022, low), bronze)
	lay(cut(np.maximum(disc(455, 645, 205), (y - 760) / 600)), gold)
	lay(cut(np.maximum(disc(455, 645, 165), (y - 760) / 600)), [0.30, 0.20, 0.16])
	for p, q in (((280, 380), (330, 455)), ((645, 410), (590, 490))):
		lay(cut(line(p, q, 13)), "white")
	plate = shape((400, 230), (414, 213), (526, 221), (540, 238), (540, 314), (526, 329), (414, 318), (400, 302))
	lay(cut(plate), [0.05, 0.33, 0.74])
	lay(cut(union(*(disc(*p, 8) for p in ((468, 230), (445, 243), (492, 247), (420, 262), (466, 264), (512, 268), (445, 278), (490, 284), (422, 292), (466, 298), (510, 302), (440, 311), (488, 318))))), "white")
	# the ship, head on: mast, house, radar faces, hull and bow wave
	lay(cut(union(shape((452, 308), (490, 310), (502, 522), (422, 522)), line((385, 312), (582, 326), 7), line((365, 384), (560, 400), 7))), [0.055, 0.065, 0.09])
	lay(cut(shape((308, 552), (340, 556), (378, 540), (385, 515), (520, 515), (530, 556), (578, 580), (596, 620), (585, 694), (420, 645), (300, 610))), [0.085, 0.10, 0.125])
	lay(cut(union(shape((338, 560), (357, 560), (366, 572), (366, 596), (357, 608), (338, 608), (329, 596), (329, 572)), shape((504, 570), (524, 570), (533, 582), (533, 606), (524, 618), (504, 618), (495, 606), (495, 582)))), [0.36, 0.39, 0.43])
	lay(cut(shape((246, 640), (308, 606), (420, 634), (604, 692), (592, 760), (330, 760), (268, 690))), [0.010, 0.016, 0.040])
	for i, c in enumerate("125"):
		lay(cut(lettered(x - 360 - 24 * i, 697 - y, ROUND[c], 0, 0, 19, 42, 7) / 600), "white")
	lay(cut(shape((340, 762), (375, 730), (440, 709), (520, 711), (600, 735), (690, 785), (600, 768), (500, 745), (420, 742))), [0.66, 0.78, 0.86])
	lay(cut(shape((244, 688), (280, 700), (325, 752), (300, 752), (262, 712))), [0.66, 0.78, 0.86])
	# the parachute, the bulldog, and the two divisions' patches
	lay(cut(np.maximum(disc(735, 432, 46), (y - 432) / 600)), [0.03, 0.035, 0.05])
	lay(cut(union(line((693, 432), (733, 512), 3), line((777, 432), (733, 512), 3), line((733, 505), (733, 532), 9))), [0.03, 0.035, 0.05])
	lay(cut(shape((125, 520), (160, 497), (225, 492), (250, 520), (246, 562), (205, 570), (190, 592), (155, 592), (150, 560), (125, 556))), [0.09, 0.10, 0.12])
	lay(np.maximum(disc(208, 690, 32), low), gold)
	lay(np.maximum(disc(208, 690, 26), low), "red")
	lay(rectangle(x, y, 657, 707, 713, 763) / 600, "red")
	lay(disc(685, 735, 22), "flag")
	# the scroll across her, and its word along it
	lay(shape((112, 768), (130, 740), (748, 793), (764, 818), (758, 878), (742, 902), (130, 878), (110, 850)), [0.02, 0.025, 0.035])
	lay(shape((120, 771), (134, 748), (744, 800), (756, 820), (750, 874), (738, 894), (134, 870), (118, 847)), [0.42, 0.45, 0.50])
	turn = math.atan2(53, 615)
	along, down = (x - 163) * math.cos(turn) + (y - 836) * math.sin(turn), (x - 163) * math.sin(turn) - (y - 836) * math.cos(turn)
	for i, c in enumerate("INDESTRUCTIBLE"):
		lay(lettered(along, down, LETTERS[c], 39.5 * i, 0, 31, 58, 10) / 600, [0.012, 0.018, 0.045])


def denton(lay, u, v, edge, a, b):
	# Read off her seal, 934 by 1200 pixels over the plate: her namesake's Navy Cross on a shield hung with a captive's chain, its red chief
	# blinking TORTURE in Morse as he did, between two swords, under an eagle and two tridents, over her motto
	x, y, metre = (u + a) / (2 * a) * 934, (b - v) / (2 * b) * 1200, 640.0
	shape = lambda *points: polygon(x, y, points) / metre
	line = lambda wide, *points: union(*(stroke(x, y, p, q, wide) for p, q in zip(points, points[1:]))) / metre
	disc = lambda cx, cy, r: (np.hypot(x - cx, y - cy) - r) / metre
	other = lambda points: tuple((934 - px, py) for px, py in points)
	navy, red, gold, silver, white = [0.004, 0.012, 0.052], [0.50, 0.008, 0.028], [0.76, 0.49, 0.02], [0.50, 0.51, 0.53], [0.80, 0.80, 0.80]
	lay(edge, gold)
	strand = np.abs((np.arctan2(u, v) * a + edge) / 0.06 % 1 - 0.5) * 0.06 - 0.005
	lay(np.maximum(strand, edge), [0.40, 0.24, 0.01])
	lay(edge + 0.045, navy)
	words(lay, u, v, edge, a, 0.24, 0.045, 0.1, gold, (("USS JEREMIAH DENTON", -70, 70, 1), ("DDG 129", 202, 158, -1)))
	lay(edge + 0.24, white)
	# the swords, behind the shield: their guards, grips and points
	lay(union(line(12, (207, 385), (194, 420), (198, 465), (222, 492), (268, 494), (292, 470), (318, 438)), line(26, (200, 386), (212, 384))), gold)
	lay(line(24, (222, 402), (282, 466)), [0.62, 0.56, 0.36])
	lay(union(shape((620, 444), (648, 462), (700, 408), (722, 384), (744, 420), (742, 452), (722, 480), (690, 494), (660, 488)), line(26, (704, 386), (722, 398))), gold)
	lay(line(14, (654, 448), (704, 408)), [0.05, 0.045, 0.04])
	for blade in (((292, 871), (340, 820), (374, 838), (332, 864)), ((637, 889), (592, 822), (566, 836), (606, 872))):
		lay(shape(*blade), silver)
	# the tridents, the eagle, its palm and the twisted silks they stand on
	trident = ((430, 345), (322, 262)), ((364, 232), (366, 262), (346, 282)), ((302, 314), (330, 318), (346, 290)), ((412, 268), (392, 292), (376, 298)), ((352, 346), (352, 326), (372, 306))
	lay(union(*(line(15, *f(p)) for p in trident for f in (lambda p: p, other))), red)
	lay(union(*(shape(*f(((306, 251), (351, 260), (320, 287)))) for f in (lambda p: p, other))), red)
	head = shape((426, 198), (470, 192), (500, 197), (516, 212), (512, 226), (524, 252), (530, 290), (540, 330), (430, 330), (426, 288), (432, 262), (418, 240))
	lay(head - 0.007, silver)
	lay(head, white)
	lay(shape((366, 256), (372, 224), (390, 207), (420, 207), (434, 224), (430, 246), (410, 256), (388, 250), (382, 272), (374, 280)), [0.68, 0.36, 0.02])
	lay(disc(449, 224, 11), gold)
	lay(union(disc(450, 224, 6), line(5, (428, 209), (452, 213), (474, 212))), [0.01, 0.01, 0.01])
	lay(shape((480, 345), (492, 326), (520, 318), (546, 326), (556, 350)), [0.16, 0.06, 0.02])
	palm = union(line(22, (384, 356), (420, 344), (470, 348), (520, 362), (580, 372)), line(9, (334, 392), (346, 374), (384, 356)), shape((570, 384), (614, 346), (560, 356)), shape((380, 370), (404, 322), (452, 334), (440, 370)))
	lay(palm, [0.012, 0.15, 0.04])
	silk = [(300 + 334 * k / 6, 412 - 20 * math.sin(math.pi * k / 6)) for k in range(7)]
	for k, (p, q) in enumerate(zip(silk, silk[1:])):
		lay(line(30, (p[0] + 12, p[1] + 3), (q[0] - 12, q[1] - 3)) - 0.004, silver)
		lay(line(30, (p[0] + 12, p[1] + 3), (q[0] - 12, q[1] - 3)), navy if k % 2 else white)
	# the shield: a red edge, a white bolt between two blue flanks
	half = ((467, 432), (405, 435), (338, 448), (274, 476), (280, 545), (276, 610), (288, 690), (318, 765), (372, 840), (467, 920))
	outline = shape(*half, *other(half[-2:0:-1]))
	lay(outline, red)
	inner = np.maximum(outline + 0.029, (478 - 14 * np.cos((x - 467) / 180 * 1.1) - y) / metre)
	lay(inner, [0.003, 0.028, 0.105])
	lay(np.maximum(inner, shape((352, 440), (582, 440), (500, 750), (502, 770), (467, 890), (432, 770), (430, 750))), white)
	for bolt in (((430, 748), (460, 788), (452, 735)), ((504, 748), (474, 788), (482, 735))):
		lay(shape(*bolt), white)
	dots, dashes = ((309, 473), (352, 460), (398, 449), (474, 444), (489, 444), (594, 462), (609, 467), (624, 472), (639, 478)), ((319, 470, 341, 463), (410, 447, 431, 444), (533, 449, 554, 453))
	lay(union(*(disc(px, py, 6) for px, py in dots), *(line(8, (d[0], d[1]), (d[2], d[3])) for d in dashes)), white)
	# the chain, link by link, open at the foot
	run = ((455, 480), (380, 487), (313, 506), (313, 580), (322, 680), (352, 768), (398, 822), (444, 862))
	links = []
	for p, q in zip(run, run[1:]):
		many = max(1, round(math.dist(p, q) / 25))
		links += [(p[0] + (q[0] - p[0]) * (k + 0.5) / many, p[1] + (q[1] - p[1]) * (k + 0.5) / many) for k in range(many)]
	lay(union(*(np.abs(disc(px, py, 9)) - 0.005 for px, py in links + list(other(links)))), silver)
	lay(union(*(shape(*p) for p in (((446, 507), (488, 507), (480, 545), (480, 580), (488, 617), (446, 617), (454, 580), (454, 545)), ((412, 541), (450, 549), (484, 549), (522, 541), (522, 583), (484, 575), (450, 575), (412, 583))))), [0.003, 0.028, 0.105])
	lay(disc(467, 562, 26), gold)
	lay(union(*(star(x, y, px, py, 34) for px, py in ((377, 671), (557, 671)))) / metre, silver)
	# the scroll and her motto
	fold = ((192, 634), (232, 632), (272, 616), (272, 664), (242, 672), (246, 750), (270, 826), (330, 808), (372, 836), (340, 862), (318, 900), (392, 930), (469, 940), (469, 996), (380, 984), (306, 946), (304, 866), (238, 862), (208, 780), (194, 700))
	lay(union(shape(*fold), shape(*other(fold))), gold)
	lay(union(*(shape(*f(((246, 640), (272, 634), (272, 664), (244, 670)))) for f in (lambda p: p, other)), *(shape(*f(((274, 824), (296, 812), (296, 836)))) for f in (lambda p: p, other))), navy)
	for word, way in (("ENDURE", ((216, 664), (222, 748), (247, 836))), ("PERSEVERE", ((345, 940), (467, 967), (594, 936))), ("PREVAIL", ((686, 836), (712, 748), (718, 660)))):
		(x0, y0), (x1, y1), (x2, y2) = way
		for k, c in enumerate(word):
			t = k / (len(word) - 1)
			cx, cy = (1 - t) * (1 - 2 * t) * x0 + 4 * t * (1 - t) * x1 + t * (2 * t - 1) * x2, (1 - t) * (1 - 2 * t) * y0 + 4 * t * (1 - t) * y1 + t * (2 * t - 1) * y2
			dx, dy = (4 * t - 3) * x0 + (4 - 8 * t) * x1 + (4 * t - 1) * x2, (4 * t - 3) * y0 + (4 - 8 * t) * y1 + (4 * t - 1) * y2
			c0, s0 = dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)
			along, up = (x - cx) * c0 + (y - cy) * s0, (x - cx) * s0 - (y - cy) * c0
			lay(lettered(along, up, LETTERS[c], -11, -14, 22, 28, 6) / metre, navy)


EMBLEMS = {"stevens": stevens, "lucas": lucas, "denton": denton}


def badge(k, x, y, starboard, colour, texel, name):
	cx, cy, a, b = L["fittings"]["badge"]
	u, v, t = x[k] - cx if starboard else cx - x[k], y[k] - cy, texel[k]
	edge = np.hypot(u, np.maximum(np.abs(v) - (b - a), 0)) - a   # how far out from the oval
	lay = lambda shape, tone, amount=1.0: colour.__setitem__(k, over(colour[k], TONE[tone] if isinstance(tone, str) else np.array(tone, np.float32), amount * covered_at(shape, t)))
	EMBLEMS[name](lay, u, v, edge, a, b)


# --- everything -------------------------------------------------------------------

def lids(k, x, z, colour, texel):
	# Each hatch's gritted top: its worn edge, and a small red plate by the hinge
	hatches, vents = arms.cells()
	cells = [(c["position"][0], c["position"][2], *(s / 2 for s in (arms.CELLS["lid"] if c["pattern"] == "cell" else arms.CELLS["vent"])[:2]), 1 if c["hinge"] == 0 else -1) for c in hatches + vents]
	out, plate = np.full(len(k), np.inf), np.full(len(k), np.inf)
	for cx, cz, half, across, way in cells:
		m = np.flatnonzero((np.abs(x[k] - cx) < half + 0.02) & (np.abs(z[k] - cz) < across + 0.02))
		if len(m):
			u, v = (x[k[m]] - cx) * way, z[k[m]] - cz
			out[m] = np.maximum(np.abs(u) - half, np.abs(v) - across)
			plate[m] = rectangle(u, v, half - 0.17, half - 0.09, -0.16, 0.16)
	colour[k] = over(colour[k], TONE["grey"], 0.75 * np.clip(1 + (out + 0.07) / 0.03, 0, 1).astype(np.float32) * np.isfinite(out))
	colour[k] = over(colour[k], TONE["red"], 0.85 * covered_at(plate, texel[k]))


def paint(place, normal, finish, names, node, nodes, sky, texel, ship=None):
	# The colour (linear), the roughness, the metalness and the relief (metres) at each point. finish and node index names and nodes; sky is the
	# share of it the point sees; texel the metres each covers; ship whose marks she wears (SHIPS), none of them without
	place = place.astype(np.float32)
	x, y, z = place[:, 0], place[:, 1] - BAND, place[:, 2]
	lying = eased(normal[:, 1], 0.55, 0.95).astype(np.float32)   # how far a face lies level: eased, or dust would stop at a line on a dome
	colour = np.stack([TONE[n] for n in names])[finish].astype(np.float32)
	rough = np.array([ROUGH[n] for n in names], np.float32)[finish]
	metal = np.array([METAL.get(n, 0.0) for n in names], np.float32)[finish]
	relief = np.zeros(len(x), np.float32)
	is_ = lambda *which: np.isin(finish, [i for i, n in enumerate(names) if n in which])
	on = lambda *which: np.isin(node, [i for i, n in enumerate(nodes) if n in which])

	# every paint a little uneven: broad patches, and where water has run
	broad, fine = noise(place, 2.2, 1), noise(place, 0.35, 2)
	runs = noise(place, (0.22, 3.5, 0.22), 3)
	uneven = 1 + 0.018 * broad + 0.014 * fine + 0.022 * runs * (1 - lying)
	metalwork, floor, gritted = is_("grey", "white", "raft", "panel", "radome"), is_("deck"), is_("deck", "lid")
	speck = mixed(np.floor(place[:, 0] / 0.03), np.floor(place[:, 1] / 0.03), np.floor(place[:, 2] / 0.03), 5) * 2 - 1
	uneven = np.where(floor, 1 + 0.05 * broad + 0.05 * fine + 0.05 * speck, np.where(is_("lid"), 1 + 0.10 * speck + 0.06 * fine, uneven))
	relief[gritted] = 0.00025 * speck[gritted]
	colour *= uneven[:, None]

	# her grit wears, and the anchor's gear and the guns' cases stain it brown forward (dvids9855410)
	k = np.flatnonzero(floor)
	if len(k):
		q = place[k]
		stain = eased(noise(q, (3.2, 1, 1.4), 40), 0.05, 0.8) * (0.55 + 0.45 * noise(q, 0.5, 41))
		stain *= np.where(x[k] > 30, 0.34, np.where(x[k] < -55, 0.10, 0.18))
		colour[k] = over(colour[k], TONE["rust"] * 1.3, np.clip(stain, 0, 1).astype(np.float32))
		trod = eased(noise(q, (5.0, 1, 0.8), 42), 0.1, 0.9)
		colour[k] = over(colour[k], TONE["dust"], (0.05 + 0.10 * trod).astype(np.float32))

	plating = on("hull")
	i = np.flatnonzero(plating & (np.abs(normal[:, 1]) < 0.92) & is_("grey", "boot", "antifouling"))
	if len(i):
		sides = i[np.abs(normal[i, 0]) < 0.9]
		hull(sides, x, y, z, colour, relief, texel, is_, ship)
		_, (low, high), (port, starboard) = P["marked"]["name"]
		k = i[(normal[i, 0] < -0.8) & (x[i] < -76) & (z[i] > port) & (z[i] < starboard) & (y[i] > low) & (y[i] < high)]
		if len(k) and ship and "name" in ship:
			transom(k, y, z, colour, texel, ship["name"])
	k = np.flatnonzero(on("hull", *(n for n in nodes if n.startswith(below.MOVING))) & is_("boot", "antifouling"))
	if len(k):
		washed(k, x, y, place, colour)

	k = np.flatnonzero(floor & on("deck") & (x < -55) & (y < 4.6))
	if len(k):
		flight(k, x, z, colour, relief, texel)
	k = np.flatnonzero(floor & on("deck") & (x > 36) & (y > 5.5))
	if len(k):
		forecastle(k, x, z, colour, relief, texel)
	k = np.flatnonzero(on("gun_train") & (normal[:, 0] < -0.25) & is_("grey"))
	if len(k) and ship and "gunhouse" in ship:
		gunhouse(k, x, y, z, colour, texel)
	for side in (False, True):
		k = np.flatnonzero(is_("badge") & ((z > 0) == side))
		if len(k) and ship and "badge" in ship:
			badge(k, x, y, side, colour, texel, ship["badge"])
		elif len(k):
			colour[k] *= TONE["grey"] / TONE["badge"]   # painted over
	k = np.flatnonzero(is_("lid"))
	if len(k):
		lids(k, x, z, colour, texel)
	for tone, (x0, x1), (y0, y1), (z0, z1) in P["signs"]:
		k = np.flatnonzero(is_("grey") & (x > x0) & (x < x1) & (y > y0) & (y < y1) & (z > z0) & (z < z1))
		colour[k] = TONE[tone]
		if tone == "rust":      # run down in streaks over what is dark behind the anchor
			colour[k] = over(colour[k], TONE["dark"], np.clip(0.45 + 0.6 * noise(place[k], (0.05, 0.6, 0.05), 27), 0, 1).astype(np.float32))

	# the tiles the radar faces' slanting corners cut across are a plain grey
	for a in (L["arrays"]["forward"], L["arrays"]["aft"]):
		n, corners = np.array(a["normal"]), np.array(a["corners"])
		across = np.cross((0, 1.0, 0), n)
		across /= np.linalg.norm(across)
		q = np.stack([x, y, np.abs(z)], 1) - corners.mean(0)
		k = np.flatnonzero(is_("panel") & (np.abs(q @ n) < 0.4) & (np.linalg.norm(q, axis=1) < 3))
		if len(k):
			flat, edge = (np.abs(np.stack([w @ across, w @ np.cross(n, across)], 1)) for w in (q[k], corners - corners.mean(0)))
			tile = (np.floor(np.minimum(flat, 2.09) / 0.7) + 1) * 0.7
			colour[k[tile.sum(1) > edge.sum(1).mean() + 0.1]] *= (0.90, 0.86, 0.80)

	# steel handled and worn, brighter along its length; soot thickest at the stacks' mouths; canvas creased
	k = np.flatnonzero(is_("steel"))
	colour[k] *= (1 + 0.12 * noise(place[k], 0.08, 23) + 0.08 * noise(place[k], (0.5, 0.02, 0.02), 24))[:, None]
	k = np.flatnonzero(is_("canvas"))
	if len(k):
		fold = noise(place[k], (0.25, 0.9, 0.25), 25)
		colour[k] *= (1 + 0.10 * fold)[:, None]
		relief[k] += 0.008 * fold
	k = np.flatnonzero(on("stacks") & is_("grey") & (y > 15.4))
	if len(k):
		smoke = eased(y[k], 15.6, 17.4) * (0.35 + 0.35 * noise(place[k], (0.8, 2.5, 0.8), 26))
		colour[k] = over(colour[k], TONE["soot"], np.clip(0.55 * smoke, 0, 1).astype(np.float32))

	# grime gathers where the sky is shut out; rain leaves its dust on what faces up
	shut = np.clip(1 - sky, 0, 1) ** 2
	grime = metalwork * shut * (0.08 + 0.05 * noise(place, 0.5, 20))
	colour = over(colour, np.array([0.10, 0.095, 0.085], np.float32), np.clip(grime, 0, 1).astype(np.float32))
	flat = metalwork & (lying > 0) & ~plating
	colour[flat] = over(colour[flat], TONE["dust"], (lying[flat] * (0.08 + 0.06 * noise(place[flat], 0.6, 21))).astype(np.float32))
	dim = is_("dark", "soot", "boot")
	colour[dim] *= (1 + 0.12 * broad + 0.1 * fine)[dim, None]
	rough = np.clip(rough + 0.05 * fine + 0.1 * shut, 0.2, 1)
	return np.clip(colour, 0, 1), rough, metal, relief
