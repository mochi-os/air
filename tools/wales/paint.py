# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Prince of Wales's paint: the flight deck, drawn from straight above with every mark on it (deck()), and the colour, roughness, metalness and
# relief of any other point of her from its place, the way it faces and its finish (paint()). Every number is in facts.json, layout.paint.
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
from brush import Canvas, covered_at, eased, mixed, noise, over, polygon, rectangle, ring, stroke  # noqa: E402

# How rough each finish is: a hull's paint catches a little of the sky, a deck's grit none
ROUGH = {"deck": 0.95, "grey": 0.6, "pale": 0.6, "white": 0.6, "red": 0.68, "yellow": 0.65, "orange": 0.6, "amber": 0.5, "black": 0.55, "dark": 0.85, "floor": 0.95, "raft": 0.45, "steel": 0.42, "louvre": 0.7, "bronze": 0.45, "brass": 0.42, "rust": 0.7,
	"radar": 0.55, "screen": 0.4, "window": 0.12, "shell": 0.5, "dome": 0.5, "mint": 0.6, "tan": 0.75, "casing": 0.8, "brown": 0.8, "drab": 0.7, "wood": 0.4, "slate": 0.6, "badge": 0.5, "signal": 0.55, "navy": 0.6, "warning": 0.6, "cap": 0.6, "mount": 0.6, "guide": 0.6, "flag_blue": 0.6}
METAL = {"steel": 0.75, "bronze": 0.7, "brass": 0.75}
# Letters and figures as strokes in a cell one wide and one high, up from the foot, their corners cut as her own are
_R = 0.16
LETTERS = {
	"A": [[(0, 0), (0.5, 1), (1, 0)], [(0.2, 0.36), (0.8, 0.36)]], "B": [[(0, 0), (0, 1), (1 - _R, 1), (1, 1 - _R), (1, 0.62), (0.86, 0.52), (1, 0.42), (1, _R), (1 - _R, 0), (0, 0)], [(0, 0.52), (0.86, 0.52)]],
	"C": [[(1, 0.8), (1, 1 - _R), (1 - _R, 1), (_R, 1), (0, 1 - _R), (0, _R), (_R, 0), (1 - _R, 0), (1, _R), (1, 0.2)]], "D": [[(0, 0), (0, 1), (0.7, 1), (1, 0.75), (1, 0.25), (0.7, 0), (0, 0)]], "E": [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, 0.52), (0.8, 0.52)]],
	"F": [[(1, 1), (0, 1), (0, 0)], [(0, 0.52), (0.8, 0.52)]], "G": [[(1, 0.8), (1, 1 - _R), (1 - _R, 1), (_R, 1), (0, 1 - _R), (0, _R), (_R, 0), (1 - _R, 0), (1, _R), (1, 0.48), (0.55, 0.48)]], "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.5), (1, 0.5)]],
	"I": [[(0.5, 0), (0.5, 1)]], "L": [[(0, 1), (0, 0), (1, 0)]], "N": [[(0, 0), (0, 1), (1, 0), (1, 1)]], "O": [[(_R, 0), (0, _R), (0, 1 - _R), (_R, 1), (1 - _R, 1), (1, 1 - _R), (1, _R), (1 - _R, 0), (_R, 0)]],
	"P": [[(0, 0), (0, 1), (1 - _R, 1), (1, 1 - _R), (1, 0.6), (1 - _R, 0.45), (0, 0.45)]], "R": [[(0, 0), (0, 1), (1 - _R, 1), (1, 1 - _R), (1, 0.62), (1 - _R, 0.47), (0, 0.47)], [(0.45, 0.47), (1, 0)]],
	"S": [[(1, 0.8), (1, 1 - _R), (1 - _R, 1), (_R, 1), (0, 1 - _R), (0, 0.64), (_R, 0.53), (1 - _R, 0.5), (1, 0.38), (1, _R), (1 - _R, 0), (_R, 0), (0, _R), (0, 0.2)]], "T": [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]], "/": [[(0.1, 0), (0.9, 1)]],
	"U": [[(0, 1), (0, _R), (_R, 0), (1 - _R, 0), (1, _R), (1, 1)]], "W": [[(0, 1), (0.25, 0), (0.5, 0.75), (0.75, 0), (1, 1)]],
	"1": [[(0.5, 0), (0.5, 1)]], "2": [[(0, 0.8), (0, 1 - _R), (_R, 1), (1 - _R, 1), (1, 1 - _R), (1, 0.62), (0, 0.16), (0, 0), (1, 0)]], "3": [[(0, 0.8), (0, 1 - _R), (_R, 1), (1 - _R, 1), (1, 1 - _R), (1, 0.62), (0.86, 0.52), (1, 0.42), (1, _R), (1 - _R, 0), (_R, 0), (0, _R), (0, 0.2)], [(0.4, 0.52), (0.86, 0.52)]],
	"4": [[(0.75, 0), (0.75, 1), (0, 0.3), (1, 0.3)]], "5": [[(1, 1), (0, 1), (0, 0.56), (1 - _R, 0.6), (1, 0.45), (1, _R), (1 - _R, 0), (_R, 0), (0, _R)]], "6": [[(1, 0.82), (1, 1 - _R), (1 - _R, 1), (_R, 1), (0, 1 - _R), (0, _R), (_R, 0), (1 - _R, 0), (1, _R), (1, 0.42), (1 - _R, 0.56), (0, 0.56)]],
	"7": [[(0, 1), (1, 1), (0.35, 0)]], "8": [[(_R, 0), (0, _R), (0, 0.4), (0.12, 0.52), (0, 0.64), (0, 1 - _R), (_R, 1), (1 - _R, 1), (1, 1 - _R), (1, 0.64), (0.88, 0.52), (1, 0.4), (1, _R), (1 - _R, 0), (_R, 0)], [(0.12, 0.52), (0.88, 0.52)]],
	"9": [[(0, 0.18), (0, _R), (_R, 0), (1 - _R, 0), (1, _R), (1, 1 - _R), (1 - _R, 1), (_R, 1), (0, 1 - _R), (0, 0.58), (_R, 0.44), (1, 0.44)]]}
LETTERS["0"] = LETTERS["O"]


def colours(layout):
	return {k: np.array(v, np.float32) for k, v in layout["paint"]["colours"].items() if k != "note"}


def written(u, v, text, high, wide, pitch, width):
	# How far each point lies outside a line of writing whose first letter's foot is at nought, read along u and up v
	out = np.full(len(u), np.inf)
	for i, letter in enumerate(text):
		if letter == " ":
			continue
		mine = np.flatnonzero((u > i * pitch - 2 * width) & (u < i * pitch + wide + 2 * width) & (v > -2 * width) & (v < high + 2 * width))
		if not len(mine):
			continue
		at = lambda p: (i * pitch + width / 2 + p[0] * (wide - width), width / 2 + p[1] * (high - width))
		for run in LETTERS[letter]:
			for a, b in zip(run, run[1:]):
				out[mine] = np.minimum(out[mine], stroke(u[mine], v[mine], at(a), at(b), width))
	return out


# --- the flight deck ----------------------------------------------------------

def bounds(points, more=0.0):
	p = np.array(points, float)
	return tuple((float(a) - more, float(b) + more) for a, b in zip(p.min(0), p.max(0)))


def turned(q, angle):
	# Places turned about the vertical, so that noise laid over them does not line up with the ship
	c, s = math.cos(angle), math.sin(angle)
	return np.stack([q[:, 0] * c - q[:, 2] * s, q[:, 1], q[:, 0] * s + q[:, 2] * c], 1).astype(np.float32)


def dots(q, chance, cell, widest, seed):
	# Round dots strewn over the deck, at most one in each square `cell` across, their radii up to `widest`: how dark each point is under them
	at = np.floor(q[:, (0, 2)] / cell)
	pick = [mixed(at[:, 0], at[:, 1], np.full(len(q), n), seed) for n in range(4)]
	radius = widest * (0.45 + 0.55 * pick[0])
	middle = (0.5 + (np.stack(pick[1:3], 1) - 0.5) * (1 - 2 * radius / cell)[:, None]) * cell
	off = np.hypot(*(q[:, (0, 2)] - at * cell - middle).T) + 0.045 * noise(q, 0.12, seed + 1)
	return np.where(pick[3] < chance, (1 - eased(off / radius, 0.55, 1.05)) * (0.3 + 0.5 * mixed(at[:, 0], at[:, 1], np.full(len(q), 4), seed)), 0).astype(np.float32)


def deck(layout, box, size):
	# The deck's paint from straight above, linear, on a sheet `size` texels across and down
	p, tone = layout["paint"]["deck"], colours(layout)
	named = lambda t: tone[t] if isinstance(t, str) else np.array(t, np.float32)
	c = Canvas(box, size, tone["deck"])
	area = lambda e: c.paint(bounds(e["box"]), lambda x, z: polygon(x, z, e["box"]), named(e["tone"]))
	flat = lambda x, z: np.stack([x, np.zeros_like(x), z], -1).astype(np.float32)
	for e in p["fields"]:   # the old coat's have no edge of their own: each runs raggedly into the next
		c.paint(bounds(e["box"], 1.5), lambda x, z: polygon(x, z, e["box"]) + 0.9 * noise(flat(x, z), (2.6, 1, 1.1), 51) + 0.3 * noise(flat(x, z), 0.45, 52), named(e["tone"]))
	for rows, u, v, q in strips(c):   # grime trodden in as dots under a foot across: `share` of the coat each area has under them
		share = np.zeros(len(u), np.float32)
		for d in p["dabs"]:
			(x0, x1), (z0, z1) = bounds(d["box"])
			share = np.maximum(share, d["share"] * (1 - eased(rectangle(u, v, x0, x1, z0, z1) + 1.5 * noise(q, 5.0, 60), -2.5, 1.5)))
		dab = np.maximum(dots(turned(q, 0.6), share / 0.56, 0.5, 0.17, 58), dots(turned(q, 1.9), share / 0.56, 0.36, 0.13, 59))
		stain = eased(noise(turned(q, 0.4), (3.2, 1, 2.6), 53) + 0.45 * noise(turned(q, 1.3), (0.7, 1, 0.7), 54), 0.62, 1.15)      # oil and hydraulic fluid, wide and soft
		c.colour[rows] = over(c.colour[rows].reshape(-1, 3), tone["soot"], (1 - (1 - dab) * (1 - 0.3 * stain)).astype(np.float32)).reshape(c.colour[rows].shape)
	worn(c, p, tone, 0)   # the coats laid since lie over the older wear
	for e in p["coats"]:
		area(e)
	area(p["ramp"])
	worn(c, p, tone, 1)
	area(p["band"])

	for x in np.arange(p["plates"]["at"][0], box[0][1], p["plates"]["along"]):
		c.line((x, box[1][0]), (x, box[1][1]), 0.05, tone["dark"], lambda u, v: 0.28 * eased(noise(flat(u.ravel(), v.ravel()), (0.5, 1, 3.0), 56), -0.5, 0.5).reshape(u.shape))
	for z in np.arange(p["plates"]["at"][1], box[1][1], p["plates"]["across"]):
		c.line((box[0][0], z), (box[0][1], z), 0.05, tone["dark"], lambda u, v: 0.28 * eased(noise(flat(u.ravel(), v.ravel()), (4.0, 1, 0.5), 57), -0.4, 0.6).reshape(u.shape))

	# black and yellow: black under slanted stripes; about a spine the stripes lean both ways and meet on it
	for h in p["hatches"]:
		outline, spine, texel = h["outline"], h.get("spine"), 1 / min(c.across, c.down)

		def stripes(x, z):
			if spine:
				(ax, az), (bx, bz) = spine
				long = math.hypot(bx - ax, bz - az)
				along, off = ((x - ax) * (bx - ax) + (z - az) * (bz - az)) / long, np.abs((z - az) * (bx - ax) - (x - ax) * (bz - az)) / long
			else:
				(x0, x1), (z0, z1) = bounds(outline)
				long_x = x1 - x0 > z1 - z0
				along, off = (x1 - x, z - z0) if long_x else (z - z0, x1 - x)
			# the share of a stripe under each texel: the first begins `first` along, and each runs `lean` across for one along
			step = h["pitch"] * abs(h["lean"]) / math.hypot(1, h["lean"])
			t = ((along - h["first"] - off / h["lean"]) / h["pitch"] - h["share"] / 2 + 0.5) % 1.0
			return np.clip(0.5 + (h["share"] / 2 - np.abs(t - 0.5)) * step / texel, 0, 1)
		inside = lambda x, z: polygon(x, z, outline)
		c.paint(bounds(outline), inside, tone["hatch"])
		c.paint(bounds(outline), inside, tone["line_yellow"], stripes)

	for d in p["dashes"]:
		c.dashes(d["from"], d["to"], d["width"], named(d["tone"]), d["period"], d["first"], d["on"])
	for l in p["lines"]:
		c.line(l["from"], l["to"], l["width"], named(l["tone"]))
	for s in p["strokes"]:
		q = s["points"]
		c.paint(bounds(q, s["width"]), lambda x, z: np.min([stroke(x, z, a, b, s["width"]) for a, b in zip(q, q[1:])], 0), named(s["tone"]))
	for f in p["figures"]:
		# read looking forward: up is ahead, to the right is to starboard; `at` is the middle of the writing
		(x0, z0), long = f["at"], (len(f["text"]) - 1) * f["pitch"] + f["wide"]
		c.paint(((x0 - f["high"], x0 + f["high"]), (z0 - long, z0 + long)), lambda x, z: written(z - z0 + long / 2, x - x0 + f["high"] / 2, f["text"], f["high"], f["wide"], f["pitch"], f["stroke"]), named(f["tone"]))
	for x0, z0, long, wide, t, turn in p["blocks"]:
		way = np.array([-math.cos(math.radians(turn)), math.sin(math.radians(turn))]) * long / 2
		c.line((x0 - way[0], z0 - way[1]), (x0 + way[0], z0 + way[1]), wide, tone[t])
	for x0, z0 in p["lamps"]:
		c.paint(((x0 - 0.4, x0 + 0.4), (z0 - 0.4, z0 + 0.4)), lambda x, z: ring(x, z, x0, z0, 0.2, -1), tone["white"])

	# the lifts' joints, the ramp's foot, the runway lamps let into the deck, the tie-downs: a cup's dark rim, its bar across it
	for lift in layout["elevators"]:
		o = lift["outline"]
		for a, b in zip(o, o[1:]):
			c.line(a, b, 0.05, tone["black"], 0.85, 0.02)
	for x0, z0, radius in p["fixtures"]:
		around = ((x0 - 0.3, x0 + 0.3), (z0 - 0.3, z0 + 0.3))
		c.paint(around, lambda x, z: ring(x, z, x0, z0, radius, -1), tone["steel"] * 0.6)
		c.paint(around, lambda x, z: ring(x, z, x0, z0, radius * 0.45, -1), tone["lights"], 0.7)
	t, rust = p["tiedowns"], [(bounds(q["box"]), q["amount"]) for q in p["rust"]]
	for q in t["stretches"]:
		x0, x1 = sorted((q["from"], q["to"]))
		for i in range(math.ceil((x0 - q["at"][0]) / q["along"]), math.floor((x1 - q["at"][0]) / q["along"]) + 1):
			for k in range(math.ceil((q["sides"][0] - q["at"][1]) / t["across"]), math.floor((q["sides"][1] - q["at"][1]) / t["across"]) + 1):
				x, z = q["at"][0] + i * q["along"], q["at"][1] + k * t["across"]
				chance = [float(mixed(*(np.array([v]) for v in (round(x * 10), round(z * 10), n)), 61)[0]) for n in range(5)]
				rusty = min(0.9, max([6 * a for ((u0, u1), (v0, v1)), a in rust if u0 < x < u1 and v0 < z < v1], default=0.05))
				if chance[0] < rusty:   # rust weeps from the cup, and runs aft and down the camber from it
					around = ((x - 0.9, x + 0.9), (z - 0.9, z + 0.9))
					size, u0, v0 = 0.1 + 0.2 * chance[1] ** 2, x - 0.12 * chance[2], z + 0.12 * (chance[3] - 0.5)
					c.paint(around, lambda u, v: np.hypot((u - u0) * 0.8, v - v0) - size * 2.1 + 0.16 * noise(flat(u, v), 0.16, 62), 0.6 * tone["ochre"] + 0.4 * tone["soot"], 0.16 + 0.25 * rusty * chance[4])
					c.paint(around, lambda u, v: np.hypot((u - u0) * 0.8, v - v0) - size + 0.1 * noise(flat(u, v), 0.09, 63), 0.4 * tone["ochre"] + 0.4 * tone["soot"], 0.35 + 0.45 * chance[4])
				around = ((x - 0.2, x + 0.2), (z - 0.2, z + 0.2))
				c.paint(around, lambda u, v: ring(u, v, x, z, t["radius"], -1), tone["cup"], 0.8)
				c.paint(around, lambda u, v: ring(u, v, x, z, t["radius"] * 0.45, -1), tone["dark"], 0.6)

	# grit, broad unevenness, and the dust and soot over the marks as well as the coat
	for rows, u, v, q in strips(c):
		here = c.colour[rows].reshape(-1, 3)
		speck = mixed(np.floor(u / 0.035), np.zeros_like(u), np.floor(v / 0.035), 5) * 2 - 1
		here *= (1 + 0.05 * noise(q, (7, 1, 3.5), 6) + 0.05 * noise(q, 1.1, 7) + 0.035 * noise(q, (3.5, 1, 0.09), 8) + 0.09 * speck)[:, None]
		# soot where jets come down, thickest in the middle, ragged and drawn out aft
		dark, rough = np.zeros(len(u), np.float32), 1 + 0.35 * noise(q, 1.7, 9) + 0.25 * noise(q, (1.6, 1, 0.3), 10)
		for x, z, radius, amount in p["soot"]:
			dark = np.maximum(dark, amount * np.exp(-((((u - x) / 1.25) ** 2 + (v - z) ** 2) / (0.62 * radius * rough) ** 2)))
		here = over(here, tone["soot"], np.clip(0.95 * dark, 0, 1).astype(np.float32))
		# scuffs along her, spilt oil
		scuff = eased(noise(q, (2.8, 1, 0.13), 11), 0.62, 0.95) * eased(noise(q, (9, 1, 6), 12), 0.0, 0.6)
		spilt = eased(noise(q, 0.9, 13) + 0.3 * noise(q, 0.2, 14), 0.78, 0.95) * eased(noise(q, 7.0, 15), 0.1, 0.5)
		c.colour[rows] = over(here, tone["soot"], np.clip(0.35 * scuff + 0.5 * spilt, 0, 0.6).astype(np.float32)).reshape(c.colour[rows].shape)
	return c


def strips(c, step=128):
	# The canvas by bands of rows: the rows, each texel's place, and the same as points
	for start in range(0, c.size[1], step):
		rows = slice(start, min(c.size[1], start + step))
		u, v = np.meshgrid((np.arange(c.size[0]) + 0.5) / c.across + c.x0, (np.arange(rows.start, rows.stop) + 0.5) / c.down + c.z0)
		u, v = u.ravel(), v.ravel()
		yield rows, u, v, np.stack([u, np.zeros_like(u), v], -1).astype(np.float32)


def worn(c, p, tone, turn):
	# Rust spread thin over the old coat, by areas; then thinner over the ramp and the coats laid since
	share = 1.0 if turn == 0 else 0.45
	for rows, u, v, q in strips(c):
		amount = np.zeros(len(u), np.float32)
		for area in p["rust"]:
			(x0, x1), (z0, z1) = bounds(area["box"])
			if v.max() < z0 - 6 or v.min() > z1 + 6:
				continue
			amount = np.maximum(amount, area["amount"] * (1 - eased(rectangle(u, v, x0, x1, z0, z1) + 2.5 * noise(q, 6.0, 64), -3, 3)))
		broad, fine = noise(q, (3.2, 1, 2.0), 32), noise(q, (0.5, 1, 0.22), 33)
		stain = amount * (0.55 + 0.95 * eased(broad + 0.5 * fine, -0.2, 0.9))
		here = c.colour[rows].reshape(-1, 3)
		c.colour[rows] = over(here, tone["ochre"], np.clip(share * stain, 0, 0.8).astype(np.float32)).reshape(c.colour[rows].shape)


# --- everything else ------------------------------------------------------------

def streaked(place, x0, top, long, wide, lean):
	# One run of rust down her side: fine threads a few centimetres wide in a thinner stain, fullest at its top and thinning as it falls
	fall = top - place[:, 1]
	down = fall / long
	across = place[:, 0] - x0 - lean * fall + 0.12 * wide * noise(place, (9, 0.7, 9), 41)
	line = np.stack([across, np.zeros(len(place)), np.full(len(place), x0)], 1).astype(np.float32)
	ragged = 0.22 * noise(line, (0.11, 1.0, 1.0), 46)       # each thread starts and ends at its own height
	body = np.exp(-((across / (wide * (0.68 - 0.16 * down))) ** 2)) * (1 - eased(down + ragged, 0.6, 1.08)) * eased(down + ragged, 0.0, 0.16)
	thread = noise(line + place * (0, 1, 0), (0.09, 5.0, 1.0), 42) + 0.6 * noise(line + place * (0, 1, 0), (0.05, 2.5, 1.0), 45)
	return body * (0.45 + 1.9 * eased(thread, 0.05, 0.6))


def draught(layout, x, y):
	# The draught figures: a metre and its tenths every 0.2 m, at the bow, amidships and the stern
	d = layout["paint"]["draught"]
	(wide, high), out = d["size"], np.full(len(x), np.inf)
	pitch = wide + d["gap"]
	for at, first, last in d["at"]:
		for n in range(round(first * 10), round(last * 10) + 1, 2):
			foot = n / 10 - d["zero"]
			mine = np.flatnonzero((np.abs(x - at) < 0.3) & (y > foot - 0.05) & (y < foot + high + 0.05))
			if len(mine):
				text = f"{n // 10}" if n % 10 == 0 else f"{n % 10}"
				out[mine] = np.minimum(out[mine], written(x[mine] - at + (len(text) * pitch - d["gap"]) / 2, y[mine] - foot, text, high, wide, pitch, d["stroke"]))
	return out


def badge(u, v, tone):
	# Her badge on its disc, metres from its middle, as a list of (distance, colour) from the back forward: three white feathers through a gold crown,
	# and a dark blue ribbon with ICH DIEN. Laid out on port-2024-10-24-amidships-original rectified, 200 pixels a metre
	at = lambda *points: [((x - 430) / 200, (430 - y) / 200) for x, y in points]
	white, navy, gold, shade, out = tone["white"], tone["navy"], tone["gold"], tone["white"] * 0.42, []

	def shape(points, colour, edge=0.035):
		d = polygon(u, v, at(*points))
		out.extend([(d - edge, navy), (d, colour)])

	def ball(x, y, across, high):
		(cx, cy), a, b = at((x, y))[0], across / 200, high / 200
		d = (np.hypot((u - cx) / a, (v - cy) / b) - 1) * min(a, b)
		out.extend([(d - 0.045, navy), (d, white)])

	def lines(points, width, colour):
		q = at(*points)
		out.extend((stroke(u, v, a, b, width), colour) for a, b in zip(q, q[1:]))
	for tail in ([(292, 590), (360, 590), (346, 684), (340, 712), (306, 712), (302, 682)], [(366, 590), (460, 590), (431, 704), (425, 754), (391, 754), (388, 704)], [(466, 590), (552, 590), (531, 680), (526, 714), (496, 714), (490, 680)]):
		shape(tail, white)
		(a, b), (d, _) = tail[0], tail[1]
		for k in range(4):
			y = b + 22 * k + 14
			lines([(a + 12 + 5 * k, y), ((a + d) / 2, y + 16), (d - 12 - 5 * k, y)], 0.018, shade)
	for quill, middle in (([(236, 250), (352, 244), (356, 450), (264, 450)], (300, 311)), ([(512, 244), (630, 250), (600, 450), (498, 450)], (571, 548)), ([(362, 226), (500, 226), (482, 440), (372, 440)], (430, 426))):
		shape(quill, white, 0.05)
		lines([(middle[0], quill[0][1]), (middle[1], quill[2][1])], 0.05, navy)
		for k in range(9):
			y, t = quill[0][1] + 20 * k + 18, k / 9
			left, right, mid = quill[0][0] + (quill[3][0] - quill[0][0]) * t + 6, quill[1][0] + (quill[2][0] - quill[1][0]) * t - 6, middle[0] + (middle[1] - middle[0]) * t
			lines([(left, y - 9), (mid - 7, y + 9)], 0.016, shade)
			lines([(mid + 7, y + 9), (right, y - 9)], 0.016, shade)
	for x, y, a, b, curl in ((278, 202, 66, 60, [(268, 152), (274, 190), (284, 222)]), (585, 192, 64, 56, [(594, 146), (592, 182), (578, 214)]), (428, 154, 90, 82, [(434, 78), (442, 118), (430, 178)])):
		ball(x, y, a, b)
		lines(curl, 0.045, shade)
	for side in (-1, 1):
		m = lambda x: 422 + side * (x - 422)
		(cx, cy), ribbon = at((m(668), 598))[0], [(m(x), y) for x, y in ((706, 624), (672, 632), (556, 606), (552, 668), (566, 690), (660, 696), (674, 684))]
		out.append((np.hypot(u - cx, v - cy) - 0.19, navy))
		d = polygon(u, v, at(*ribbon))
		out.extend([(d - 0.03, navy), (d, gold * 1.2), (d + 0.035, navy)])
	for x, text, pitch in ((181, "ICH", 31), (566, "DIEN", 25)):
		(cx, cy) = at((x, 674))[0]
		out.append((written(u - cx, v - cy, text, 0.15, 0.1, pitch / 200, 0.03), white))
	for x in (240, 422, 596):   # crosses, and lilies between them
		half = 46 if x == 422 else 38
		for a, b in (((x - half, 440), (x + half, 440)), ((x - half * 0.9, 520), (x + half * 0.9, 520))):
			shape([a, b, (x + 7, 482), (x - 7, 482)], gold)
		for k in (-1, 1):
			shape([(x + k * half * 1.05, 458), (x + k * half * 1.05, 506), (x + k * 6, 487), (x + k * 6, 477)], gold)
	for x in (325, 512):
		shape([(x, 414), (x + 17, 452), (x + 13, 490), (x + 32, 520), (x - 32, 520), (x - 13, 490), (x - 17, 452)], gold)
	shape([(216, 528), (290, 540), (420, 546), (550, 540), (614, 528), (606, 598), (550, 604), (420, 612), (290, 606), (222, 602)], gold)
	for y in (550, 588):
		lines([(222, y - 10), (420, y + 4), (608, y - 10)], 0.018, navy)
	for x in range(250, 600, 34):
		lines([(x, 566), (x + 12, 574)], 0.045, gold * 0.55)
	return out


def paint(layout, place, normal, finish, names, node, nodes, sky, texel):
	# The colour (linear), the roughness, the metalness and the relief (metres) at each point. finish and node index names and nodes; sky is the
	# share of it the point sees; texel the metres each covers
	p, tone = layout["paint"], colours(layout)
	x, y, z = place.T.astype(np.float32)
	place = place.astype(np.float32)
	lying = eased(normal[:, 1], 0.55, 0.95)   # how much a face looks up: dust fades in with it, so no line shows on a dome
	colour = np.stack([tone[n] for n in names])[finish].astype(np.float32)
	rough = np.array([ROUGH[n] for n in names], np.float32)[finish]
	metal = np.array([METAL.get(n, 0.0) for n in names], np.float32)[finish]
	relief = np.zeros(len(x), np.float32)
	is_ = lambda *which: np.isin(finish, [i for i, n in enumerate(names) if n in which])
	on = lambda test: np.isin(node, [i for i, n in enumerate(nodes) if test(n)])

	# every paint a little uneven: broad patches, and where water has run
	broad, fine = noise(place, 2.2, 1), noise(place, 0.35, 2)
	runs = noise(place, (0.22, 3.5, 0.22), 3)
	uneven = 1 + 0.018 * broad + 0.014 * fine + 0.02 * runs * (1 - lying)
	metalwork = is_("grey", "white", "pale", "mount", "raft", "mint", "shell", "dome", "tan")
	floor = is_("deck", "floor")
	speck = mixed(np.floor(place[:, 0] / 0.03), np.floor(place[:, 1] / 0.03), np.floor(place[:, 2] / 0.03), 5) * 2 - 1
	uneven = np.where(floor, 1 + 0.05 * broad + 0.05 * fine + 0.05 * speck, uneven)
	relief[floor] = 0.00025 * speck[floor]
	colour *= uneven[:, None]

	# louvres: slats a hand apart, dark between
	k = np.flatnonzero(is_("louvre"))
	if len(k):
		gap = eased(np.abs(((y[k] / 0.11) % 1) - 0.5), 0.2, 0.42) * np.clip(0.06 / texel[k], 0, 1)
		colour[k] = over(colour[k], tone["dark"], 0.7 * gap)
		relief[k] -= 0.01 * gap

	side = np.abs(normal[:, 1]) < 0.6
	ship, tower = on(lambda n: n == "hull"), on(lambda n: n == "island")
	hull = ship & side & is_("grey", "red", "black")
	plain = (ship | tower) & side & is_("grey")

	# plates welded edge to edge, each a hair off its neighbours' shade, and dished between the frames behind it
	i = np.flatnonzero(plain | (hull & is_("red")))
	if len(i):
		across = np.abs(normal[i, 0]) > np.abs(normal[i, 2])   # athwart: measured along z
		run = np.where(across, z[i], x[i])
		length, height = np.where(tower[i], 4.6, p["seams"]["length"]), np.where(tower[i], 2.6, p["seams"]["height"])
		row = np.floor((y[i] + 0.3) / height)
		along = run / length + np.where(row % 2 == 0, 0.0, 0.5)
		plate = mixed(np.floor(along), row, np.sign(z[i]) + 3 * across + 7 * tower[i], 11) * 2 - 1
		colour[i] *= (1 + 0.014 * plate)[:, None]
		seam = np.minimum(np.abs(along - np.round(along)) * length, np.abs((y[i] + 0.3) / height - np.round((y[i] + 0.3) / height)) * height)
		bead = covered_at(seam - 0.01, texel[i])
		colour[i] *= (1 + 0.04 * bead)[:, None]
		relief[i] += 0.0012 * bead - 0.001 * np.abs(np.sin(math.pi * run / 0.8)) * np.abs(np.sin(math.pi * y[i] / 0.85))

	# areas of another shade or colour on her islands and, where one says so, her hull, and the seams between: polygons on the plane square to one axis
	for q in p["patches"]:
		j, k_ = (2, 0) if q["square"] == "x" else (0, 2)
		mine = np.flatnonzero((ship if q.get("of") == "hull" else tower) & is_("grey") & (place[:, k_] > q["from"]) & (place[:, k_] < q["to"]) & (normal[:, k_] * q["side"] > 0.35))
		if len(mine):
			cover = covered_at(polygon(place[mine, j], y[mine], q["outline"]), texel[mine])
			colour[mine] = colour[mine] * (1 + (q["shade"] - 1) * cover)[:, None] if "shade" in q else over(colour[mine], tone[q["tone"]], cover * q.get("amount", 1.0))
	mine = np.flatnonzero(tower & is_("grey") & side)
	for q in p["joints"]:
		a, b = np.array(q["from"], np.float32), np.array(q["to"], np.float32)
		k = mine[((place[mine] > np.minimum(a, b) - 0.6) & (place[mine] < np.maximum(a, b) + 0.6)).all(1)]
		if len(k):
			way = b - a
			t = np.clip((place[k] - a) @ way / (way @ way), 0, 1)
			# off the line up and down and along the wall, not out from it
			off = place[k] - a - t[:, None] * way
			off -= (off * normal[k]).sum(1)[:, None] * normal[k]
			cover = covered_at(np.linalg.norm(off, axis=1) - q["width"] / 2, texel[k])
			colour[k] = over(colour[k], tone[q["tone"]], cover * q.get("amount", 1.0)) if "tone" in q else colour[k] * (1 - 0.45 * cover)[:, None]

	# the boot: faded and streaked where the sea washes it, weed at the water, scum below
	k = np.flatnonzero(ship & is_("red") & (y < 4))
	if len(k):
		q = place[k]
		colour[k] = over(colour[k], tone["scum"], np.clip(0.28 + 0.2 * noise(q, 1.6, 19), 0, 1))
	k = np.flatnonzero(hull & is_("black") & (y < 4) & (y > -4))
	if len(k):
		q = place[k]
		wash = eased(y[k], -0.9, -0.2) * (1 - eased(y[k], 0.5 + 0.3 * noise(q * (1, 0, 1), 6.0, 13), 1.3)) * (0.5 + 0.5 * noise(q * (1, 1, 0), (9, 0.05, 9), 12))
		colour[k] = over(colour[k], np.array([0.075, 0.085, 0.06], np.float32), np.clip(0.6 * wash, 0, 1))
		salt = np.exp(-(((y[k] - 0.2 - 0.08 * noise(q * (1, 0, 1), 3.0, 14)) / 0.06) ** 2)) * eased(noise(q, (2.5, 0.05, 2.5), 15), -0.1, 0.6)
		colour[k] = over(colour[k], tone["salt"], 0.16 * salt)

	# the pale stain under the lifts, then rust run down her sides
	inside = (np.abs(z) < 18.8) & (np.abs(x + 25) < 70)      # behind her openings amidships, where her side stands at 19.5 m
	mine = np.flatnonzero(ship & side & ~inside & (is_("grey") | (is_("black") & (y < 3))))      # of the black, only the boot top's
	mine = mine[np.argsort(x[mine], kind="stable")]
	along = x[mine]

	def reach(x0, x1, low, high, way):
		k = mine[np.searchsorted(along, x0) : np.searchsorted(along, x1)]
		return k[(y[k] > low) & (y[k] < high) & (z[k] * way > 0)]
	for x0, x1, way, low, high, amount in p["streaks"]["washes"]:
		k = reach(x0 - 3, x1 + 3, low - 0.5, high + 0.3, way)
		k = k[~is_("black")[k]]
		if len(k):
			edge = eased(x[k], x0 - 2, x0 + 3) * (1 - eased(x[k], x1 - 3, x1 + 2)) * (1 - eased(y[k], high, high + 0.25))
			colour[k] = over(colour[k], tone["wash"], np.clip(amount * edge * (0.78 + 0.3 * noise(place[k], (1.6, 9, 1.6), 43) + 0.12 * noise(place[k], (0.35, 5, 0.35), 44)), 0, 1).astype(np.float32))
	for x0, way, top, long, wide, strength, lean in p["streaks"]["places"]:
		far = 1.3 * wide + 0.06
		k = reach(min(x0, x0 + lean * long) - far, max(x0, x0 + lean * long) + far, top - 1.1 * long, top + 0.05, way)
		if len(k):
			body = streaked(place[k], x0, top, long, wide, lean)
			colour[k] = over(colour[k], tone["stain"], np.clip(strength * body, 0, 1).astype(np.float32))

	# and below the edges of her open platforms: a line of it under the lip, threads falling from it, thickest where the water gathers
	for q in p["streaks"]["edges"]:
		a, b = np.array(q["from"], np.float32), np.array(q["to"], np.float32)
		far = float(np.linalg.norm(b - a))
		way = (b - a) / far
		k = np.flatnonzero(ship & side & is_("grey") & (y < q["top"] + 0.03) & (y > q["top"] - 1.3 * q["long"]))
		along = (place[k][:, (0, 2)] - a) @ way
		off = np.abs((place[k][:, (0, 2)] - a) @ np.array([-way[1], way[0]]))
		keep = (off < 0.3) & (along > -0.05) & (along < far + 0.05)
		k, along = k[keep], along[keep]
		if len(k):
			line = np.stack([along, np.zeros(len(k)), np.full(len(k), a[0] + a[1])], 1).astype(np.float32)
			fall = q["top"] - y[k]
			long = q["long"] * (0.35 + 0.65 * eased(noise(line, (0.35, 1, 1), 47), -0.6, 0.6))
			thread = eased(noise(line, (0.1, 1, 1), 48) + 0.5 * noise(line, (0.045, 1, 1), 49), 0.0, 0.8) * (0.25 + 0.75 * eased(noise(line, (0.8, 1, 1), 50), -0.3, 0.5))
			run = thread * (1 - eased(fall / long, 0.3, 1.05))
			lip = np.exp(-((fall / 0.045) ** 2)) * eased(noise(line, (0.5, 1, 1), 51), -0.5, 0.4)
			colour[k] = over(colour[k], tone["stain"], np.clip(q["amount"] * (run + 0.18 * (1 - eased(fall / long, 0, 1)) + 0.7 * lip), 0, 1).astype(np.float32))

	# writing on her hull, islands, boards, signs and terminals
	for t in p["texts"]:
		foot, along, rise = (np.array(t[n], np.float32) for n in ("foot", "along", "up"))
		out = np.cross(along, rise)
		where = ship & is_("grey", "black", "red") if t["on"] == "hull" else tower & is_("grey") if t["on"] == "island" else is_(t["on"])
		reach = len(t["text"]) * t["pitch"] + 1
		k = np.flatnonzero(where & (np.abs(place - foot) < np.maximum(np.abs(along) * reach + np.abs(rise) * t["high"], t["deep"]) + 0.5).all(1) & (normal @ out > 0.3))
		if not len(k):
			continue
		d = place[k] - foot
		k, d = (a[np.abs(d @ out) < t["deep"]] for a in (k, d))
		off = written(d @ along, d @ rise, t["text"], t["high"], t["wide"], t["pitch"], t["stroke"])
		if t["edge"]:
			colour[k] = over(colour[k], tone["white"], covered_at(off - t["edge"], texel[k]))
		colour[k] = over(colour[k], tone[t["tone"]], covered_at(off, texel[k]))
	for a, b, width, t, way in p["rules"]:
		k = np.flatnonzero(hull & (np.abs(x - (a[0] + b[0]) / 2) < abs(a[0] - b[0]) / 2 + 0.5) & (y < max(a[1], b[1]) + 0.2) & (y > min(a[1], b[1]) - 0.2) & (z * way > 0))
		if len(k):
			colour[k] = over(colour[k], tone[t], covered_at(stroke(x[k], y[k], a, b, width), texel[k]))
	marks = np.array([q[0] for q in p["draught"]["at"]])
	k = np.flatnonzero(hull & (np.abs(x[:, None] - marks).min(1) < 0.3) & (y > -2.2) & (y < 6.6))
	if len(k):
		# read from outside on either side: the stations run the other way to port
		near = marks[np.abs(x[k, None] - marks).argmin(1)]
		cover = covered_at(draught(layout, near + (x[k] - near) * np.sign(z[k]), y[k]), texel[k])
		dark = y[k] > np.interp(x[k], *zip(*layout["hull"]["boot"]))
		colour[k] = over(colour[k], tone["black"], cover * dark)
		colour[k] = over(colour[k], tone["white"], cover * ~dark)

	# her badge
	for q in p["badge"]:
		centre, axis = np.array(q["centre"], np.float32), np.array(q["axis"], np.float32)
		k = np.flatnonzero(is_("badge") & (np.linalg.norm(place - centre, axis=1) < q["radius"] + 0.4))
		if len(k):
			right = np.cross((0, 1, 0), axis)
			right /= np.linalg.norm(right)
			d = place[k] - centre
			for off, t in badge(d @ right, d @ np.cross(axis, right), tone):
				colour[k] = over(colour[k], t, covered_at(off, texel[k]))

	# the exhaust pipes: rust and soot, darker to their mouths; steel, bronze and the propellers' brass handled and worn
	k = np.flatnonzero(is_("rust"))
	if len(k):
		mix = np.clip(0.5 + 0.55 * noise(place[k], (0.6, 1.4, 0.6), 27), 0, 1)[:, None]
		colour[k] = np.array([0.1, 0.062, 0.048], np.float32) * (1 - mix) + np.array([0.185, 0.125, 0.083], np.float32) * mix
		for fore in (True, False):
			own = k[(place[k][:, 0] > 0) == fore]
			if len(own): colour[own] = over(colour[own], tone["soot"], (0.93 * eased(y[own], y[own].max() - 0.75, y[own].max() - 0.28)).astype(np.float32))
	k = np.flatnonzero(is_("casing"))
	if len(k): colour[k] *= (1 + 0.16 * noise(place[k], (0.5, 0.18, 0.5), 28) + 0.1 * noise(place[k], (0.07, 0.9, 0.07), 29))[:, None]
	k = np.flatnonzero(is_("steel", "bronze", "brass"))
	colour[k] *= (1 + 0.1 * noise(place[k], 0.08, 23) + 0.06 * noise(place[k], (0.5, 0.02, 0.02), 24))[:, None]

	# grime gathers where the sky is shut out; rain leaves its dust on what faces up
	shut = np.clip(1 - sky, 0, 1) ** 2
	grime = metalwork * shut * (0.07 + 0.04 * noise(place, 0.5, 20))
	colour = over(colour, np.array([0.10, 0.095, 0.085], np.float32), np.clip(grime, 0, 1).astype(np.float32))
	flat = metalwork & (lying > 0) & ~hull
	colour[flat] = over(colour[flat], np.array([0.30, 0.29, 0.26], np.float32), (lying[flat] * (0.08 + 0.055 * noise(place[flat], 0.6, 21))).astype(np.float32))
	dim = is_("black", "dark")
	colour[dim] *= (1 + 0.12 * broad + 0.1 * fine)[dim, None]
	rough = np.clip(rough + 0.05 * fine + 0.1 * shut, 0.08, 1)
	return np.clip(colour, 0, 1), rough, metal, relief
