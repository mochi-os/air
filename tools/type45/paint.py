# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ship's paint, worked out for any point of her from its place, the way it
# faces and its finish: the colours, the decks' lines, her numbers, name and
# crest, the draught figures, and her wear. numpy only.
import json
import math
from pathlib import Path

import numpy as np

import below
import houses
import ship
import walls

L = ship.L
COLOURS = {k: np.array(v, np.float32) for k, v in L["colours"].items() if k != "note"}
# How rough each finish is: a hull's paint catches a little of the sky, a deck's grit none
ROUGH = {"deck": 0.95, "grey": 0.62, "antifouling": 0.7, "boot": 0.6, "panel": 0.75, "radome": 0.5, "satellite": 0.45, "black": 0.75, "dark": 0.85, "bore": 0.9, "rubber": 0.9, "bronze": 0.35, "brass": 0.4,
	"steel": 0.5, "white": 0.5, "raft": 0.45, "orange": 0.6, "red": 0.5, "lid": 0.7, "cap": 0.6, "yellow": 0.6, "warning": 0.6, "pot": 0.75, "green": 0.6, "canvas": 0.95, "badge": 0.5,
	"starboard light": 0.3, "port light": 0.3, "tile": 0.75, "mesh": 0.75, "cream": 0.5, "lens": 0.25, "amber": 0.5, "flare": 0.35, "gasket": 0.8, "wood": 0.6, "glass": 0.08}
METAL = {"bronze": 0.8, "brass": 0.8, "steel": 0.5, "flare": 0.6}


def mixed(a, b, c, seed):
	# A number in 0..1 for each whole-numbered place, the same every run
	h = (a.astype(np.int64) * 73856093 ^ b.astype(np.int64) * 19349663 ^ c.astype(np.int64) * 83492791 ^ seed * 2654435761).astype(np.uint64)
	h = (h ^ (h >> np.uint64(15))) * np.uint64(0x2545F4914F6CDD1D)
	h = (h ^ (h >> np.uint64(27))) * np.uint64(0x9E3779B97F4A7C15)
	return ((h >> np.uint64(40)).astype(np.float32)) / np.float32(1 << 24)


def noise(p, step, seed):
	# Smooth noise, -1..1, changing over `step` metres (one number, or one an axis)
	q = p / np.asarray(step, np.float32)
	whole = np.floor(q)
	part = (q - whole).astype(np.float32)
	part = part * part * (3 - 2 * part)
	whole = whole.astype(np.int64)
	total = np.zeros(len(p), np.float32)
	for i in (0, 1):
		for j in (0, 1):
			for k in (0, 1):
				weight = (part[:, 0] if i else 1 - part[:, 0]) * (part[:, 1] if j else 1 - part[:, 1]) * (part[:, 2] if k else 1 - part[:, 2])
				total += weight * mixed(whole[:, 0] + i, whole[:, 1] + j, whole[:, 2] + k, seed)
	return total * 2 - 1


def eased(x, low, high):
	t = np.clip((x - low) / (high - low), 0, 1)
	return t * t * (3 - 2 * t)


# --- shapes drawn flat: how far a point lies outside each, metres, below 0 inside ---

def rectangle(x, y, x0, x1, y0, y1):
	return np.maximum(np.maximum(min(x0, x1) - x, x - max(x0, x1)), np.maximum(min(y0, y1) - y, y - max(y0, y1)))


def ring(x, y, cx, cy, outer, inner):
	r = np.hypot(x - cx, y - cy)
	return np.maximum(r - outer, inner - r)


def stroke(x, y, a, b, width):
	a, b = np.asarray(a, float), np.asarray(b, float)
	way = b - a
	t = np.clip(((x - a[0]) * way[0] + (y - a[1]) * way[1]) / max(float(way @ way), 1e-12), 0, 1)
	return np.hypot(x - a[0] - t * way[0], y - a[1] - t * way[1]) - width / 2


def polygon(x, y, corners):
	corners = np.asarray(corners, float)
	near, inside = np.full(len(x), np.inf), np.zeros(len(x), bool)
	for a, b in zip(corners, np.roll(corners, -1, 0)):
		near = np.minimum(near, stroke(x, y, a, b, 0))
		over = (a[1] > y) != (b[1] > y)
		with np.errstate(divide="ignore", invalid="ignore"):
			inside ^= over & (x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0])
	return np.where(inside, -near, near)


def bay_door(x, y):
	# Metres outside a boat bay door's round-cornered edge, less than nothing within it
	q = L["quarter"]["door"]
	(x1, x0), (y0, y1), r = q["x"], q["y"], q["radius"]
	a, b = np.abs(x - (x0 + x1) / 2) - (x1 - x0) / 2 + r, np.abs(y - (y0 + y1) / 2) - (y1 - y0) / 2 + r
	return np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r


def union(*shapes):
	out = shapes[0]
	for s in shapes[1:]:
		out = np.minimum(out, s)
	return out


# --- lettering ----------------------------------------------------------------

# Each letter's strokes in a cell one wide and one high, up from the foot
_LETTERS = {"D": [[(0, 0), (0, 1), (0.6, 1), (1, 0.72), (1, 0.28), (0.6, 0), (0, 0)]], "E": [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, 0.5), (0.8, 0.5)]], "F": [[(1, 1), (0, 1), (0, 0)], [(0, 0.5), (0.8, 0.5)]],
	"N": [[(0, 0), (0, 1), (1, 0), (1, 1)]], "R": [[(0, 0), (0, 1), (0.7, 1), (1, 0.86), (1, 0.62), (0.7, 0.48), (0, 0.48)], [(0.5, 0.48), (1, 0)]], "M": [[(0, 0), (0, 1), (0.5, 0.4), (1, 1), (1, 0)]],
	"0": [[(0, 0), (0, 1), (1, 1), (1, 0), (0, 0)]], "1": [[(0.5, 0), (0.5, 1)]], "2": [[(0, 1), (1, 1), (1, 0.5), (0, 0.5), (0, 0), (1, 0)]], "3": [[(0, 1), (1, 1), (1, 0), (0, 0)], [(0.2, 0.5), (1, 0.5)]],
	"4": [[(0, 1), (0, 0.5), (1, 0.5)], [(1, 1), (1, 0)]], "5": [[(1, 1), (0, 1), (0, 0.5), (1, 0.5), (1, 0), (0, 0)]], "6": [[(1, 1), (0, 1), (0, 0), (1, 0), (1, 0.5), (0, 0.5)]], "7": [[(0, 1), (1, 1), (1, 0)]],
	"8": [[(0, 0), (0, 1), (1, 1), (1, 0), (0, 0)], [(0, 0.5), (1, 0.5)]], "9": [[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0.5), (1, 0.5)]]}


def run(x, y, lines, width):
	return union(*(stroke(x, y, a, b, width) for line in lines for a, b in zip(line, line[1:])))


def words(x, y, text, left, foot, wide, high, pitch, width):
	# A line of letters from its left end: each `wide` over its strokes' outsides, `pitch` from the next
	half, out = width / 2, []
	for i, letter in enumerate(text):
		at = lambda p: (left + i * pitch + half + p[0] * (wide - width), foot + half + p[1] * (high - width))
		out.append(run(x, y, [[at(p) for p in line] for line in _LETTERS[letter]], width))
	return union(*out)


# --- the lines and numbers ----------------------------------------------------

def flight_marks(x, z):
	# The flight deck's white paint
	m = L["marks"]["deck"]
	w, (xa, xb, z0) = m["wide"], m["centre"]
	cx, cz, r = m["circle"]
	shapes = [stroke(x, z, (xa, z0), (xb, z0), w), stroke(x, z, (m["cross"][0], -m["cross"][1]), (m["cross"][0], m["cross"][1]), w), ring(x, z, cx, cz, r + w / 2, r - w / 2)]
	shapes += [stroke(x, z, (a, b), (c, d), w) for a, b, c, d in m["diagonals"]] + [stroke(x, z, (a, b), (a, c), w) for a, b, c in m["dashes"]]
	a, b = m["mark"]
	shapes += [rectangle(x, z, a + s * 0.17 - 0.05, a + s * 0.17 + 0.05, b - 0.23, b + 0.23) for s in (-1, 1)]
	# the letters, read from astern: up is forward
	for letter, top, foot, right, left in m["letters"]:
		shapes.append(words(z, x, letter, left, foot, right - left, top - foot, 1, 0.16))
	return union(*shapes)


def fore_marks(x, z):
	# The foredeck's two lines from the stem to the breakwater
	(xa, za), (xb, zb), wide = L["marks"]["fore"]["lines"]
	return stroke(x, np.abs(z), (xa, za), (xb, zb), wide)


def arcs(x, z, y):
	# The dashed rings a gun's barrel or a mount turns within: how far a point lies from one, and whether its dash is yellow
	m = L["marks"]["fore"]
	near, yellow = np.full(len(x), np.inf), np.zeros(len(x), bool)
	for cx, cz, r, level in m["arcs"]:
		away = np.where(np.abs(y - level) < 0.75, np.abs(np.hypot(x - cx, np.abs(z) - cz) - r) - m["thick"] / 2, np.inf)
		count = round(2 * math.pi * r / m["dash"])
		on = np.floor(np.arctan2(np.abs(z) - cz, x - cx) / (2 * math.pi) * count * 2) % 2 == 0
		yellow = np.where(away < near, on, yellow)
		near = np.minimum(near, away)
	return near, yellow


def side_number(x, y, z):
	# How far each point lies outside the strokes of D36, on the port side turned about its middle
	m = L["marks"]["side"]
	return run(np.where(z > 0, x, 2 * m["middle"] - x), y, m["strokes"], m["width"])


def stern_number(z, y):
	# The same figures, smaller, on the flat stern
	m, n = L["marks"]["side"], L["marks"]["number"]
	low, high = n["y"]
	w, out = n["width"], []
	for name, (a, b) in zip(m["figures"], n["letters"]):
		lines = [np.array(m["strokes"][k]) for k in name]
		x0, y0 = np.min([q.min(0) for q in lines], 0)
		x1, y1 = np.max([q.max(0) for q in lines], 0)
		out.append(run(z, y, [np.stack([a + w / 2 + (q[:, 0] - x0) / (x1 - x0) * (b - a - w), low + w / 2 + (q[:, 1] - y0) / (y1 - y0) * (high - low - w)], 1) for q in lines], w))
	return union(*out)


def name(x, y, z):
	# DEFENDER in red on each quarter
	n = L["marks"]["name"]
	fore, aft = n["x"]
	low, high = n["y"]
	pitch = (fore - aft + n["gap"]) / 8
	return words(np.where(z > 0, x - aft, fore - x), y, "DEFENDER", 0, low, pitch - n["gap"], high - low, pitch, n["width"])


def draught(x, y, z):
	# The draught figures at the bow, amidships and the stern, metres with an M and the tenths
	# between them alone, their last letters in line; and the sign beside the bow's for her dome
	out = np.full(len(x), np.inf)
	d = L["marks"]["draught"]
	high = d["high"]
	for at, (top, height) in d["columns"]:
		across = np.where(z > 0, x - at, at - x)
		for n in range(round(top * 10), 54, -2):
			foot = height + (n - top * 10) / 10
			mine = np.flatnonzero((np.abs(across + 0.1) < 0.3) & (y > foot - 0.05) & (y < foot + high + 0.05))
			if not len(mine):
				continue
			text = f"{n // 10}M" + (str(n % 10) if n == round(top * 10) and n % 10 else "") if n % 10 == 0 or n == round(top * 10) else str(n % 10)
			wide, pitch = high * 0.62, high * 0.8
			out[mine] = np.minimum(out[mine], words(across[mine], y[mine], text, -(len(text) - 1) * pitch - wide / 2, foot, wide, high, pitch, 0.016))
	line, wide = d["bulb"]
	for a, b in zip(line, line[1:]):
		out = np.minimum(out, stroke(x, y, a, b, wide))
	return out


def field(u, v):
	# The crest's red field with the sword and the shield on it
	c = L["marks"]["crest"]
	cx, cy, _, inner = c["ring"]
	out = [("red", np.hypot(u - cx, v - cy) - inner), ("steel", stroke(u, v, *c["blade"], 0.04)), ("white", stroke(u, v, *c["blade"], 0.018))]
	out += [("brass", stroke(u, v, *line, wide)) for *line, wide in c["hilt"]]
	bx, by, a, b, k = c["shield"]
	q = np.hypot(u - bx, v - by)
	return out + [("brass", q - a), ("raft", q - b), ("brass", q - k)]


def crest(place):
	# The ship's crest: [(tone, how strongly each point has it)], drawn in turn
	face = walls.wall("funnel side")
	_, _, _, x, y = next(e for e in L["houses"]["list"] if e[0] == "badge")
	u0, v0 = houses.spot("funnel side", face, x, y)
	middle, right, up = face.at(u0, v0, 0), face.at(1, 0, 0) - face.at(0, 0, 0), face.at(0, 1, 0) - face.at(0, 0, 0)
	port = place[:, 2] < 0
	d = place * np.where(port[:, None], (1, 1, -1), 1) - middle
	u, v, c = np.where(port, -1, 1) * (d @ right), d @ up, L["marks"]["crest"]
	cx, cy, outer, inner = c["ring"]
	r, turn = np.hypot(u - cx, v - cy), np.arctan2(v - cy, u - cx)
	out = [("brass", np.maximum(r - outer, inner - r)), ("canvas", np.maximum(np.maximum(r - outer + 0.02, inner + 0.02 - r), np.abs(((turn * 11 / math.pi + (r - inner) / (outer - inner) * 0.9) % 1) - 0.5) * 0.17 - 0.012))]
	out += field(u, v)
	out += [("brass", polygon(u, v, shape)) for shape in c["crown"]] + [("orange", rectangle(u, v, *box)) for box in c["sails"]]
	x0, y0, x1, y1 = c["plate"]
	out.append(("brass", rectangle(u, v, x0, x1, y0, y1)))
	pitch = (x1 - x0 - 0.05) / 8
	out.append(("black", words(u, v, "DEFENDER", x0 + 0.03, y0 + 0.04, pitch * 0.78, y1 - y0 - 0.08, pitch, 0.014)))
	return out


# --- the whole ----------------------------------------------------------------

def over(colour, tone, amount):
	return colour + (tone - colour) * amount[:, None]


def paint(place, normal, finish, names, node, nodes, sky, texel):
	# The colour (linear), the roughness, the metalness and the relief (metres)
	# at each point. finish and node index names and nodes; sky is the share of
	# it the point sees; texel the metres each covers
	x, y, z = place.T.astype(np.float32)
	place = place.astype(np.float32)
	upward = normal[:, 1] > 0.75
	lying = eased(normal[:, 1], 0.55, 0.95)   # what weather leaves goes by how flat a face lies, with no line where a dome turns over
	colour = np.stack([COLOURS[n] for n in names])[finish].astype(np.float32)
	rough = np.array([ROUGH[n] for n in names], np.float32)[finish]
	metal = np.array([METAL.get(n, 0.0) for n in names], np.float32)[finish]
	relief = np.zeros(len(x), np.float32)
	# (a name can stand in the list more than once: what this sheet leaves out passes as grey)
	is_ = lambda *which: np.isin(finish, [i for i, n in enumerate(names) if n in which])
	on = lambda *which: np.isin(node, [i for i, n in enumerate(nodes) if n in which])
	m = L["marks"]

	# every paint a little uneven: broad patches, and where water has run
	broad, fine = noise(place, 2.2, 1), noise(place, 0.35, 2)
	runs = noise(place, (0.22, 3.5, 0.22), 3)
	tone = 1 + 0.018 * broad + 0.014 * fine + 0.02 * (1 - lying) * runs
	metalwork = is_("grey", "white", "panel", "radome", "satellite", "raft", "lid", "tile", "mesh", "cream")

	i = np.flatnonzero(is_("deck"))
	if len(i):
		p, a, b = place[i], x[i], z[i]
		# grit: each texel its own shade, over worn and touched-up patches, paler where feet and wheels go
		speck = mixed(np.floor(p[:, 0] / 0.03), np.floor(p[:, 1] / 0.03), np.floor(p[:, 2] / 0.03), 5) * 2 - 1
		tone[i] = 1 + 0.06 * noise(p, 3.7, 6) + 0.05 * noise(p, 0.8, 7) + 0.05 * speck + 0.14 * eased(noise(p, (0.7, 1, 3.2), 24), 0.45, 0.8)
		relief[i] = 0.00025 * speck
		up = upward[i]
		k = i[up & (a < -47.6) & on("decks")[i]]
		if len(k):
			# lines wear thin where feet and wheels cross them
			worn = 1 - 0.25 * eased(noise(place[k], 0.12, 8) + 0.6 * noise(place[k], 0.9, 9), 0.35, 1.0)
			d = m["deck"]
			fore, aft, port, starboard = d["grid"]
			plate = rectangle(x[k], z[k], fore, aft, port, starboard)
			colour[k] = over(colour[k], COLOURS["rust"] * 0.4, covered_at(plate, texel[k]))
			cells = np.maximum(np.abs(((x[k] - aft) / 0.1) % 1 - 0.5), np.abs(((z[k] - port) / 0.1) % 1 - 0.5))
			colour[k] = over(colour[k], COLOURS["black"], 0.55 * (plate < -0.12) * eased(-cells, -0.38, -0.22))
			colour[k] = over(colour[k], COLOURS["rust"] * 0.8, covered_at(np.abs(plate + 0.06) - 0.03, texel[k]))
			colour[k] = over(colour[k], COLOURS["red"], covered_at(stroke(x[k], z[k], (d["red"][0], -d["red"][1]), (d["red"][0], d["red"][1]), d["wide"]), texel[k]) * worn * 0.9)
			colour[k] = over(colour[k], COLOURS["line"], covered_at(flight_marks(x[k], z[k]), texel[k]) * worn)
			# tyres' rubber where she sets down
			r = np.hypot(x[k] - d["circle"][0] - 1.5, z[k])
			colour[k] = over(colour[k], COLOURS["rubber"], 0.2 * np.exp(-((r - 2.2) / 2.6) ** 2) * eased(noise(place[k], (1.8, 1, 0.3), 10), -0.2, 0.9))
		k = i[up & (a > 25) & on("decks")[i]]
		if len(k):
			colour[k] = over(colour[k], COLOURS["line"], 0.75 * covered_at(fore_marks(x[k], z[k]), texel[k]))
		k = i[up]
		if len(k):
			away, yellow = arcs(x[k], z[k], y[k])
			line = covered_at(away, texel[k])
			colour[k] = over(colour[k], np.where(yellow[:, None], COLOURS["yellow"], COLOURS["black"]), 0.92 * line)
	colour *= tone[:, None]

	# her hull
	hull = on("hull") & is_("grey", "boot", "antifouling")
	i = np.flatnonzero(hull & (normal[:, 1] < 0.6))
	if len(i):
		side, stern = place[i], (normal[i, 0] < -0.7) & (x[i] < -74)
		grey = is_("grey")[i]
		# plates welded edge to edge, each a hair off its neighbours' shade, and dished between the frames behind it
		along = np.where(stern, z[i], x[i])
		plate, weld = plated(along, y[i] - L["plating"]["rise"] * np.maximum(x[i] - 47, 0), np.where(stern, 2, np.sign(z[i])), L["plating"]["side"])
		bead = covered_at(weld - 0.008, texel[i])
		colour[i] *= (1 + 0.014 * plate - 0.05 * bead)[:, None]
		relief[i] += 0.0012 * bead - 0.0011 * np.abs(np.sin(math.pi * along / 0.75)) * np.abs(np.sin(math.pi * y[i] / 0.8))
		seams = covered_at(union(*(stroke(x[i], y[i], (a, b), (c, d), 0.014) for name_ in ("quarter", "waist") for a, b, c, d in m["seams"][name_])), texel[i]) * ~stern
		colour[i] *= (1 - 0.3 * seams)[:, None]
		relief[i] -= 0.002 * seams
		# the boot band: grey with salt above the water, green and brown with weed at it
		boot = is_("boot")[i]
		salt = boot * eased(noise(side, (2.5, 0.25, 2.5), 15), -0.1, 0.7) * eased(y[i], 0.05, 0.4)
		colour[i] = over(colour[i], COLOURS["salt"], 0.07 * salt)
		weed = boot * (1 - eased(np.abs(y[i]), 0.0, 0.3 + 0.12 * noise(side, (0.5, 1, 0.5), 16)))
		colour[i] = over(colour[i], COLOURS["scum"], 0.5 * weed)
		# what the overboard outlets, the anchors and the rails' feet have let down the side
		for a, top, length, wide, tone_, amount, way in L["stains"]["runs"]:
			across = np.abs(x[i] - a - 0.03 * noise(side, (9, 0.7, 9), 17))
			down = top - y[i]
			mark = np.exp(-((across / wide) ** 2)) * (down > 0) * np.exp(-np.maximum(down, 0) / length) * (0.7 + 0.3 * noise(side, (0.06, 1.2, 9), 18)) * (~stern) * ((way == 0) | (np.sign(z[i]) == way))
			colour[i] = over(colour[i], COLOURS[tone_], np.clip(amount * mark, 0, 1))
		# her numbers, her name and the draught figures, over all that
		for k, away in ((i[~stern & (x[i] > 21) & (x[i] < 26.6) & (y[i] > 4.6) & (y[i] < 6.8)], lambda k: side_number(x[k], y[k], z[k])),
			(i[stern & (np.abs(z[i]) < 2.3) & (y[i] > 2.4) & (y[i] < 4.1)], lambda k: stern_number(z[k], y[k]))):
			if len(k):
				d = away(k)
				colour[k] = over(colour[k], COLOURS["line"], covered_at(d - m["side"]["outline"], texel[k]))
				colour[k] = over(colour[k], COLOURS["black"], covered_at(d, texel[k]))
		k = i[~stern & (x[i] > -75) & (x[i] < -72.3) & (y[i] > 5.5) & (y[i] < 6.05)]
		if len(k):
			colour[k] = over(colour[k], COLOURS["red"], covered_at(name(x[k], y[k], z[k]), texel[k]))
		k = i[~stern & (np.min([np.abs(x[i] - c[0]) for c in m["draught"]["columns"]], axis=0) < 0.75) & (y[i] > -0.4) & (y[i] < 3.6)]
		if len(k):
			figures = covered_at(draught(x[k], y[k], z[k]), texel[k])
			colour[k] = over(colour[k], np.where(is_("grey")[k][:, None], COLOURS["black"], COLOURS["white"]), figures)
		del grey
	under = on("hull", "appendages", *(n for n in nodes if n.startswith(below.MOVING))) & (y < -0.1)
	growth = np.clip((-0.25 - y[under] + 0.15 * noise(place[under], (2.5, 0.8, 2.5), 23)) / 0.6, 0, 1)   # thinning out toward the waterline
	colour[under] = over(colour[under], COLOURS["scum"], np.clip(0.2 + 0.2 * noise(place[under], 1.4, 19), 0, 1) * growth)

	# her upper works' plates, thinner, so that their frames show through
	# and what has run down her upper side
	for a, top, length, wide, tone_, amount, way in L["stains"]["upper"]:
		k = np.flatnonzero(on("house") & is_("grey") & (np.abs(x - a) < 4 * wide) & (y < top) & (y > 6) & (z * way > 7))
		mark = np.exp(-(((x[k] - a - 0.02 * noise(place[k], (9, 0.7, 9), 17)) / wide) ** 2)) * np.exp((y[k] - top) / length)
		colour[k] = over(colour[k], COLOURS[tone_], np.clip(amount * mark, 0, 1))
	# the joints of her side along the waist, its doors, and the outlet under the long one
	k = np.flatnonzero(on("house", "hull") & is_("grey") & (np.abs(normal[:, 2]) > 0.6) & (np.abs(z) > 8) & (x > -24.5) & (x < 22.5) & (y > 5.5) & (y < 11))
	if len(k):
		joint = covered_at(union(*(stroke(x[k], y[k], a, b, 0.016) for line in m["waist"] for a, b in zip(line, line[1:]))), texel[k])
		colour[k] *= (1 - 0.45 * joint)[:, None]
		relief[k] -= 0.003 * joint
		colour[k] = over(colour[k], COLOURS["black"], covered_at(polygon(x[k], y[k], m["outlet"]), texel[k]))

	# the beads round panels welded over openings: on the middle house's sides, and on the fore silo's screen
	for name_, near in (("middle", (np.abs(normal[:, 2]) > 0.85) & (x > -21) & (x < -13) & (y > 9.7) & (np.abs(z) < 5.4)), ("screen", (normal[:, 0] > 0.8) & (x > 43) & (x < 45) & (y > 7.5) & (y < 10.4))):
		k = np.flatnonzero(on("house") & is_("grey") & near)
		if len(k):
			across = x[k] if name_ == "middle" else z[k]
			bead = covered_at(union(*(stroke(across, y[k], a, b, 0.016) for line in m["beads"][name_] for a, b in zip(line, line[1:]))), texel[k])
			colour[k] *= (1 - 0.14 * bead)[:, None]
			relief[k] += 0.004 * bead

	k = np.flatnonzero(on("house") & is_("grey", "black") & (np.abs(normal[:, 1]) < 0.8))
	if len(k):
		out = normal[k][:, (0, 2)] / np.maximum(np.hypot(normal[k, 0], normal[k, 2]), 1e-6)[:, None]
		along = x[k] * out[:, 1] - z[k] * out[:, 0]
		after = (normal[k, 0] < -0.7) & (x[k] < -46.5) & (y[k] < 13.5)   # the hangar's face, its seams each traced
		plate, weld = plated(along, y[k], np.round(3 * np.arctan2(out[:, 1], out[:, 0])), L["plating"]["house"])
		bead = covered_at(weld - 0.007, texel[k]) * ~after
		if after.any():
			bead = np.maximum(bead, after * covered_at(union(*(stroke(z[k], y[k], (a, b), (c, d), 0.014) for a, b, c, d in m["seams"]["hangar"])), texel[k]))
		# the boat bays' doors: one plate a leaf, shut on their frames
		q = L["quarter"]["door"]
		(x1, x0), (y0, y1) = q["x"], q["y"]
		bay = (np.abs(normal[k, 2]) > 0.7) & (x[k] > x0 - 0.1) & (x[k] < x1 + 0.1) & (y[k] > y0 - 0.1) & (y[k] < y1 + 0.1)
		edge = bay_door(x[k], y[k])
		bead *= ~(bay & (edge < 0.05))
		gap = bay * covered_at(np.minimum(np.abs(edge), np.where(edge < 0, np.min([np.abs(y[k] - j) for j in q["joints"]], axis=0), 9)) - 0.013, texel[k])
		colour[k] = over(colour[k], COLOURS["black"], 0.6 * gap)
		relief[k] -= 0.004 * gap
		colour[k] *= (1 + 0.01 * plate * ~after - 0.05 * bead)[:, None]
		dish = np.abs(np.sin(math.pi * along / 0.62)) * (0.45 + 0.55 * np.abs(np.sin(math.pi * y[k] / 1.27)))
		relief[k] += 0.0012 * bead - 0.0017 * dish * (0.7 + 0.3 * noise(place[k], 1.6, 23))
		# rust weeping from under the decks' edges and the fittings, a little, here and there
		weep = eased(noise(place[k], (0.16, 2.6, 0.16), 25), 0.72, 0.95) * eased(noise(place[k], 3.1, 26), 0.1, 0.6) * is_("grey")[k]
		colour[k] = over(colour[k], COLOURS["rust"], 0.16 * weep)

	# the hangar door's stripes, down every leaf and the wall over them
	k = np.flatnonzero((on("hangar_leaf_1", "hangar_leaf_2", "hangar_leaf_3", "hangar_leaf_4", "house")) & is_("grey") & (normal[:, 0] < -0.7) & (x < -46.4) & (y < 13.5) & (z > -1) & (z < 1))
	if len(k):
		for a, b in L["aftface"]["leaves"]["stripes"]:
			colour[k] = over(colour[k], COLOURS["white"], covered_at(np.maximum(a - z[k], z[k] - b), texel[k]) * 0.95)

	# the tiles on the after face of the black pole
	low, high, wide, tall = m["tiles"]
	k = np.flatnonzero(on("house") & is_("black") & (normal[:, 0] < -0.8) & (x < -14) & (x > -18) & (y > low) & (y < high))
	if len(k):
		joint = np.minimum(np.abs((z[k] / wide + 0.5) % 1 - 0.5) * wide, np.abs(((y[k] - low) / tall + 0.5) % 1 - 0.5) * tall)
		line = covered_at(joint - 0.012, texel[k])
		colour[k] = over(colour[k], COLOURS["mesh"], 0.13 * line)
		relief[k] -= 0.002 * line

	# the joints of Sampson's ball: a ring through the rods' feet and one down from each
	k = np.flatnonzero(on("radar_sampson_turn") & is_("radome"))
	if len(k):
		q, d = L["rods"]["ball"], L["mast"]["dome"]
		a, b = x[k] - d["at"], z[k]
		out = np.hypot(a, b)
		turn = np.arctan2(np.abs(b), np.abs(a)) - math.radians(q["half"])
		down = np.maximum(np.abs(turn) * out - 0.012, y[k] - q["y"])
		seam = covered_at(np.minimum(down, np.abs(y[k] - q["y"]) - 0.012), texel[k]) * (out < d["wide"][1] + 0.02)
		colour[k] *= (1 - 0.22 * seam)[:, None]
		relief[k] -= 0.001 * seam

	# four lines of small print on the danger signs, too fine to read at this distance
	k = np.flatnonzero(is_("amber") & (np.abs(normal[:, 2]) > 0.5))
	if len(k):
		a0, y0, a1, y1 = next(e[3:7] for e in L["houses"]["list"] if e[0] == "sign" and e[-1] == "amber")
		s, t = (x[k] - a0) / (a1 - a0), (y[k] - y1) / (y0 - y1)
		s = np.where(normal[k, 2] > 0, s, 1 - s)
		ink = np.zeros(len(k), np.float32)
		for left, right, low, high in ((0.24, 0.68, 0.74, 0.88), (0.05, 0.9, 0.5, 0.6), (0.05, 0.9, 0.33, 0.43), (0.3, 0.62, 0.12, 0.22)):
			ink = np.maximum(ink, ((s > left) & (s < right) & (t > low) & (t < high)) * (0.25 + 0.6 * (mixed(np.floor(s / 0.035), np.floor(t / 0.1), np.zeros(len(k)), 31) > 0.3)))
		colour[k] = over(colour[k], COLOURS["dark"], 0.6 * ink)

	k = np.flatnonzero(is_("badge") & (np.abs(normal[:, 2]) > 0.7))
	if len(k):
		for tone_, away in crest(place[k]):
			colour[k] = over(colour[k], COLOURS[tone_], covered_at(away, texel[k]))
	# the same arms, small, in the ring on the bridge's front (baltops-fore)
	k = np.flatnonzero(is_("badge") & (normal[:, 0] > 0.7))
	if len(k):
		(_, y0, z0, r), (cx, cy, _, inner) = L["bridgefront"]["badge"], L["marks"]["crest"]["ring"]
		scale = inner / r
		colour[k] = COLOURS["red"]
		for tone_, away in field((z0 - z[k]) * scale + cx, (y[k] - y0 + 0.06) * scale + cy)[1:]:
			colour[k] = over(colour[k], COLOURS[tone_], covered_at(away / scale, texel[k]))

	# grime gathers where the sky is shut out, and thins the paint's own tone little
	shut = np.clip(1 - sky, 0, 1) ** 2
	grime = metalwork * shut * (0.10 + 0.05 * noise(place, 0.5, 20))
	colour = over(colour, np.array([0.10, 0.095, 0.085], np.float32), np.clip(grime, 0, 1))
	# rain leaves its dust along the foot of what faces up
	flat = metalwork & (lying > 0) & ~hull
	colour[flat] = over(colour[flat], np.array([0.30, 0.29, 0.26], np.float32), lying[flat] * (0.12 + 0.08 * noise(place[flat], 0.6, 21)))
	# soot greys the black paint in patches
	black = is_("black", "dark", "bore", "rubber")
	colour[black] *= (1 + 0.12 * broad + 0.1 * fine)[black, None]
	# bare metal browned where ropes don't rub it
	bare = is_("steel")
	colour[bare] = over(colour[bare], COLOURS["rust"], np.clip(0.25 + 0.3 * noise(place[bare], (0.12, 0.3, 0.12), 22), 0, 1))
	rough = np.clip(rough + 0.05 * fine + 0.1 * shut, 0.2, 1)
	return np.clip(colour, 0, 1), rough, metal, relief


def plated(along, y, face, rule):
	# A shade for the plate each point of a wall lies on, -1 to 1, and how far it is from the nearest weld
	seams, butts = np.array(rule["seams"], np.float32), np.array(rule["butts"], np.float32)
	row = np.searchsorted(seams, y)
	bay = (along - butts[row, 0]) / butts[row, 1]
	away = np.minimum(np.abs(y - seams[np.maximum(row - 1, 0)]), np.abs(y - seams[np.minimum(row, len(seams) - 1)]))
	return mixed(np.floor(bay), row, face, 11) * 2 - 1, np.minimum(np.abs(bay - np.round(bay)) * butts[row, 1], away)


def covered_at(distance, texel):
	return np.clip(0.5 - distance / texel, 0, 1).astype(np.float32)


def encoded(v):
	# Linear light as sRGB, 0..1
	v = np.clip(v, 0, 1)
	return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(np.maximum(v, 1e-9), 1 / 2.4) - 0.055)
