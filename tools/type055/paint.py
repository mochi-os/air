# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ship's paint, worked out for any point of her from its place, the way it
# faces and its finish: the colours, the deck's lines and numbers, the hull
# number, the draught figures, and her wear. numpy only.
import functools
import json
import math
from pathlib import Path

import numpy as np

import below
import ship

L = ship.L
SHIPS = {k: v for k, v in L["ships"].items() if k != "note"}   # what identifies each ship that wears this model
COLOURS = {k: np.array(v, np.float32) for k, v in L["colours"].items() if k != "note"}
COLOURS["bolster"] = COLOURS["black"]   # the port anchor's cone, but for a ship whose marks say otherwise
# How rough each finish is: a hull's paint catches a little of the sky, a deck's grit none
ROUGH = {"deck": 0.95, "grey": 0.62, "antifouling": 0.7, "panel": 0.55, "radome": 0.5, "black": 0.8, "bolster": 0.7, "dark": 0.85, "rubber": 0.9, "bronze": 0.35, "steel": 0.4, "white": 0.6,
	"raft": 0.45, "coaming": 0.45, "orange": 0.6, "red": 0.5, "lid": 0.7, "yellow": 0.6, "pot": 0.7, "shade": 0.75, "brown": 0.85, "scorched": 0.85, "scorch": 0.85, "green": 0.8, "lens": 0.4, "canvas": 0.9}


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


def union(*shapes):
	out = shapes[0]
	for s in shapes[1:]:
		out = np.minimum(out, s)
	return out


def _arc(x, y, wide, high, start, end):
	# Points along an ellipse's edge, degrees anticlockwise from its right
	return [(x + wide * math.cos(t), y + high * math.sin(t)) for t in np.radians(np.linspace(start, end, 2 + int(abs(end - start) // 22)))]


# The figures as a plain rounded face draws them: lines down the middle of the stroke, in a cell one wide and one high, up from the foot
_FACE = {
	"0": [_arc(0.5, 0.5, 0.5, 0.5, 0, 360)],
	"1": [[(0.18, 0.74), (0.6, 1), (0.6, 0)]],
	"2": [_arc(0.48, 0.71, 0.45, 0.29, 165, -35) + [(0, 0), (1, 0)]],
	"3": [_arc(0.45, 0.76, 0.43, 0.24, 155, -90) + _arc(0.45, 0.27, 0.53, 0.27, 90, -155)],
	"4": [[(0.72, 0), (0.72, 1), (0, 0.27), (1, 0.27)]],
	"5": [[(0.93, 1), (0.17, 1), (0.06, 0.5)] + _arc(0.46, 0.32, 0.53, 0.32, 132, -155)],
	"6": [_arc(0.5, 0.31, 0.5, 0.31, 0, 360), _arc(0.58, 0.36, 0.58, 0.64, 180, 48)],
	"7": [[(0, 1), (1, 1), (0.36, 0)]],
	"8": [_arc(0.5, 0.77, 0.43, 0.23, 0, 360), _arc(0.5, 0.27, 0.5, 0.27, 0, 360)]}
_FACE["9"] = [[(1 - a, 1 - b) for a, b in line] for line in _FACE["6"]]


def figure(x, y, digit, left, foot, wide, high, width):
	half = width / 2
	at = lambda p: (left + half + p[0] * (wide - width), foot + half + p[1] * (high - width))
	return union(*(stroke(x, y, at(a), at(b), width) for line in _FACE[digit] for a, b in zip(line, line[1:])))


# --- the lines and numbers ----------------------------------------------------

def deck_marks(x, z):
	# The flight deck's white paint
	m = L["marks"]
	shapes = [rectangle(x, z, m["line"][0], m["line"][1], -m["line"][2] / 2, m["line"][2] / 2)]
	for at, a, b, wide in m["bars"] + m["ticks"]:
		shapes.append(rectangle(x, z, at - wide / 2, at + wide / 2, a, b))
	for name in ("circle", "ring"):
		shapes.append(ring(x, z, *m[name]))
	t = m["ts"]
	for a, b in t["z"]:
		for s in (1, -1):
			middle, w = (a + b) / 2 * s, t["foot"]
			shapes.append(rectangle(x, z, t["x"] - t["width"] / 2, t["x"] + t["width"] / 2, a * s, b * s))
			shapes.append(rectangle(x, z, t["x"] - w[0], t["x"], middle - w[1] / 2, middle + w[1] / 2))
	shapes.append(rectangle(x, z, m["stem"][0], m["stem"][1], -m["stem"][2] / 2, m["stem"][2] / 2))
	(xa, za), (xb, zb), wide = m["sides"]
	edge = za + (x - xa) * (zb - za) / (xb - xa)
	shapes.append(np.maximum(np.maximum(xb - x, x - xa), np.abs(np.abs(z) - edge) - wide / 2))
	shapes.append(rectangle(x, z, m["stern"][0], m["stern"][1], -zb, zb))
	h, w = m["letter"], m["letter"]["stroke"]
	(top, foot), (a, b) = h["x"], h["z"]
	shapes += [rectangle(x, z, top, foot, a, a + w), rectangle(x, z, top, foot, b - w, b), rectangle(x, z, (top + foot) / 2 - w / 2, (top + foot) / 2 + w / 2, a, b)]
	return union(*shapes)


def rounded(loop, own, bay):
	# An outline with its cut corners rounded, the paint's own to one radius and a bay's to another
	loop, out = np.asarray(loop, float), []
	for a, b, c in zip(np.roll(loop, 1, 0), loop, np.roll(loop, -1, 0)):
		u, v = (b - a) / math.dist(a, b), (c - b) / math.dist(b, c)
		turn = math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)
		if abs(turn) > math.radians(70):
			out.append(b)
			continue
		radius = own if turn > 0 else bay
		start, way = b - u * radius * math.tan(abs(turn) / 2), np.array([-u[1], u[0]]) * math.copysign(1, turn)
		for t in np.linspace(0, abs(turn), 6):
			out.append(start + radius * (u * math.sin(t) + way * (1 - math.cos(t))))
	return np.array(out)


FIGURES = {name: [rounded(loop, *L["number"]["round"]) for loop in loops] for name, loops in L["number"]["figures"].items()}


def figures(x, y, placed, head, foot):
	# A number's figures, [which, left, right] each, from the foot to the head
	out = np.full(len(x), np.inf)
	for name, left, right in placed:
		ink, *holes = FIGURES[name]
		size = np.array([right - left, head - foot]) / ink.max(0)
		near = np.flatnonzero((np.abs(x - (left + right) / 2) < (right - left) / 2 + 0.25) & (np.abs(y - (head + foot) / 2) < (head - foot) / 2 + 0.25))
		if len(near):
			ink, *holes = (polygon(x[near], y[near], loop * size + (left, foot)) for loop in (ink, *holes))
			out[near] = np.minimum(out[near], np.maximum(ink, -union(*holes)) if holes else ink)
	return out


def deck_number(x, z, placed):
	# The number on the flight deck, read from astern: up is forward
	return figures(z, x, placed, *L["marks"]["digits"]["x"])


def sweeps(x, z):
	m = L["marks"]
	return union(*(ring(x, z, a, b, r + m["sweep"] / 2, r - m["sweep"] / 2) for a, b, r in m["circles"]))


def off_track(x, z):
	# How far a point lies from the middle of a helicopter track
	path = ship.tracks()
	return union(*(stroke(x, np.abs(z), a, b, 0) for a, b in zip(path, path[1:])))


def number(x, y, z, n):
	# A ship's number on her bows, to port turned about its middle: its white and its shadow. Its figures stand upright, or lean
	# forward about their half height
	x = x - n.get("lean", 0) * (y - sum(n["y"]) / 2)
	x = np.where(z > 0, x, 2 * n["middle"] - x)
	across, up = L["number"]["shadow"]
	white = figures(x, y, n["figures"], *n["y"])
	shadow = white.copy()
	# (it reaches no further from the white than its own length)
	by = np.flatnonzero((white > -0.02) & (white < math.hypot(across, up) + 0.02))
	for t in np.linspace(0, 1, 24)[1:]:
		shadow[by] = np.minimum(shadow[by], figures(x[by] - across * t, y[by] - up * t, n["figures"], *n["y"]))
	return white, shadow


def draught(x, y, z):
	# The draught figures at the bow, amidships and across the transom
	d = L["draught"]
	(wide, high), gap, width = d["size"], d["gap"], d["stroke"]
	out = np.full(len(x), np.inf)
	for name in ("bow", "middle", "stern"):
		at, first, last = d[name]
		across = (z if name == "stern" else np.where(z > 0, x, -x + 2 * at)) - at
		here = (x < -86) if name == "stern" else (np.abs(x) > 0) & (x > -80)
		for n in range(first, last + 1, 2):
			foot = (n - 78) / 10
			mine = np.flatnonzero(here & (np.abs(across) < 0.2) & (y > foot - 0.05) & (y < foot + high + 0.05))
			if len(mine):
				a, b = f"{n:02d}"
				out[mine] = np.minimum(out[mine], union(figure(across[mine], y[mine], a, -wide - gap / 2, foot, wide, high, width), figure(across[mine], y[mine], b, gap / 2, foot, wide, high, width)))
	return out


# --- the whole ----------------------------------------------------------------

def over(colour, tone, amount):
	return colour + (tone - colour) * amount[:, None]


def paint(place, normal, finish, names, node, nodes, sky, texel, marks=None):
	# The colour (linear), the roughness, the metalness and the relief (metres)
	# at each point. finish and node index names and nodes; sky is the share of
	# it the point sees; texel the metres each covers; marks one of SHIPS, whose
	# number and bolster are painted, in the colour alone
	x, y, z = place.T.astype(np.float32)
	place = place.astype(np.float32)
	upward, lying = normal[:, 1] > 0.75, eased(normal[:, 1], 0.55, 0.95)
	colour = np.stack([COLOURS[n] for n in names])[finish].astype(np.float32)
	rough = np.array([ROUGH[n] for n in names], np.float32)[finish]
	metal = np.array([0.8 if n in ("bronze", "steel") else 0.0 for n in names], np.float32)[finish]
	relief = np.zeros(len(x), np.float32)
	# (a name can stand in the list more than once: what this sheet leaves out passes as grey)
	is_ = lambda *which: np.isin(finish, [i for i, n in enumerate(names) if n in which])
	on = lambda *which: np.isin(node, [i for i, n in enumerate(nodes) if n in which])

	if marks:
		colour[is_("bolster")] = COLOURS[marks["bolster"]]
	# every paint a little uneven: broad patches, and where water has run
	broad, fine = noise(place, 2.2, 1), noise(place, 0.35, 2)
	runs = noise(place, (0.22, 3.5, 0.22), 3)
	tone = 1 + 0.018 * broad + 0.014 * fine + 0.02 * runs * (1 - lying)
	metalwork = is_("grey", "white", "panel", "radome", "raft")

	deck = is_("deck")
	if deck.any():
		i = np.flatnonzero(deck)
		p, a, b = place[i], x[i], z[i]
		# grit: each texel its own shade, over worn and touched-up patches
		speck = mixed(np.floor(p[:, 0] / 0.03), np.floor(p[:, 1] / 0.03), np.floor(p[:, 2] / 0.03), 5) * 2 - 1
		tone[i] = 1 + 0.05 * noise(p, 3.7, 6) + 0.05 * noise(p, 0.8, 7) + 0.05 * speck
		relief[i] = 0.00025 * speck
		up = upward[i]
		# the helicopter's tracks, out of the hangar and down the deck, under all that is painted on it
		tracks = np.flatnonzero(up & (np.abs(y[i] - L["decks"]["flight"]) < 0.16) & (a < -49))
		if len(tracks):
			k, m = i[tracks], L["marks"]["tracks"]
			(hx, hy, lean) = L["after"]["hangar"]
			sill = hx + lean * (hy - L["decks"]["flight"])   # the foot of the doors
			away, (stop, plate, end) = off_track(x[k], z[k]), m["ends"]
			# a smooth strip, its edges' bands polished by what runs along them, and past the slot's end a lid
			smooth = covered_at(np.maximum(away - m["strip"] / 2, end - x[k]), texel[k]) * (x[k] < sill)
			band = covered_at(np.maximum(np.abs(away - m["edges"][0]) - m["edges"][1] / 2, plate - x[k]), texel[k]) * (x[k] < sill)
			colour[k] = over(colour[k], COLOURS["deck"] * 0.9, 0.8 * smooth)
			colour[k] = over(colour[k], COLOURS["deck"] * 1.3, 0.6 * band)
			rough[k] += (0.45 - rough[k]) * smooth + (0.3 - 0.45) * band
			relief[k] *= 1 - smooth
			joint = covered_at(np.maximum(np.abs(np.maximum(away - m["strip"] / 2, np.abs(x[k] - (plate + end) / 2) - (plate - end) / 2)) - 0.006, x[k] - plate - 0.02), texel[k])
			colour[k] = over(colour[k], COLOURS["black"], 0.4 * joint)
			relief[k] -= 0.003 * joint
		flight = up & (np.abs(y[i] - L["decks"]["flight"]) < 0.16) & (a < -60)
		j = np.flatnonzero(flight)
		if len(j):
			k = i[j]
			# lines wear thin where feet and wheels cross them
			worn = 1 - 0.22 * eased(noise(place[k], 0.12, 8) + 0.6 * noise(place[k], 0.9, 9), 0.35, 1.0)
			line = covered_at(deck_marks(x[k], z[k]), texel[k]) * worn
			colour[k] = over(colour[k], COLOURS["line"], line)
			# tyres' and skids' rubber round the circle
			c = L["marks"]["circle"]
			r = np.hypot(x[k] - c[0], z[k])
			dark = 0.16 * np.exp(-((r - 1.2) / 2.6) ** 2) * eased(noise(place[k], (1.8, 1, 0.3), 10), -0.2, 0.9)
			colour[k] = over(colour[k], COLOURS["rubber"], dark)
		# the tracks' slots, cut through the lines, and in the hangar the lines beside them
		if len(tracks):
			k = i[tracks]
			for off, wide in m["inside"]:
				line = covered_at(np.abs(np.abs(np.abs(z[k]) - m["path"][0][1]) - off) - wide / 2, texel[k]) * (x[k] > sill)
				colour[k] = over(colour[k], COLOURS["line"], line)
			if marks:
				# the number, over the strips and their lids
				worn = 1 - 0.22 * eased(noise(place[k], 0.12, 8) + 0.6 * noise(place[k], 0.9, 9), 0.35, 1.0)
				colour[k] = over(colour[k], COLOURS["line"], covered_at(deck_number(x[k], z[k], marks["deck"]), texel[k]) * worn * (1 - 0.7 * joint))
			off, *at = m["lifts"]
			hold = union(*(rectangle(x[k], away, c - 0.1, c + 0.1, off - 0.012, off + 0.012) for c in at))
			slot = covered_at(np.maximum(away - m["slot"] / 2, stop - x[k]), texel[k])
			for dark, amount in ((covered_at(hold, texel[k]), 0.85), (slot, 0.95)):
				colour[k] = over(colour[k], COLOURS["black"], amount * dark)
				relief[k] -= 0.008 * dark
			colour[k] = over(colour[k], COLOURS["grey"], 0.7 * covered_at(np.maximum(away - m["slot"] * 0.7, np.abs(x[k] - (stop + plate) / 2) - (stop - plate) / 2), texel[k]))
		j = np.flatnonzero(up & (a > -60))
		if len(j):
			k = i[j]
			colour[k] = over(colour[k], COLOURS["yellow"], covered_at(sweeps(x[k], z[k]), texel[k]) * 0.92)
	colour *= tone[:, None]

	# the red's upper edge, which the hull's own crease only comes near
	edge = np.array(L["draught"]["red"]["edge"], float)
	k = np.flatnonzero(on("hull") & is_("grey", "antifouling") & (y > 0.7) & (y < 1.8))
	reds = is_("antifouling").astype(np.float32)
	if len(k):
		reds[k] = covered_at(y[k] - np.interp(x[k], edge[:, 0], edge[:, 1]), texel[k])
		colour[k] = over(np.broadcast_to(COLOURS["grey"], (len(k), 3)), COLOURS["antifouling"], reds[k]) * tone[k, None]

	hull = on("hull") & is_("grey", "antifouling", "dark")
	i = np.flatnonzero(hull & (normal[:, 1] < np.where(x > ship.FOREFOOT, 0.97, 0.5)))   # the cap over the bow lies far over
	if len(i):
		side = place[i]
		# plates welded edge to edge, each a hair off its neighbours' shade, and dished between the frames behind it
		plate, weld = np.zeros(len(i), np.float32), np.full(len(i), 9.0)
		k = np.flatnonzero((np.abs(normal[i, 2]) > 0.5) | (x[i] > ship.FOREFOOT))
		if len(k):
			plate[k], weld[k], proud = welded(x[i[k]], y[i[k]], np.sign(z[i[k]]), texel[i[k]])
			relief[i[k]] += proud
		bead = covered_at(weld - 0.008, texel[i])
		colour[i] *= (1 + 0.012 * plate - 0.045 * bead)[:, None]
		# a weld a few millimetres proud: its upper side light, its lower dark (openday-1546, 1.38 and 0.62 of the plate)
		relief[i] += 0.008 * bead - 0.0011 * np.abs(np.sin(math.pi * x[i] / 0.75)) * np.abs(np.sin(math.pi * y[i] / 0.8))
		# her stern's own welds, as openday-982 has them
		k = i[(normal[i, 0] < -0.7) & (x[i] < -87)]
		if len(k):
			weld = union(*(stroke(z[k], y[k], (a, b), (c, d), 0.016) for a, b, c, d in L["openings"]["transom"]["seams"]))
			bead = covered_at(weld, texel[k])
			colour[k] *= (1 - 0.12 * bead)[:, None]
			relief[k] += 0.002 * bead
		# the red above the water faded, darker below a wavering line, with salt dried along it and weed at the water
		red = reds[i]
		level = 0.8 + 0.09 * noise(side * (1, 0, 1), 5.0, 12) + 0.03 * noise(side * (1, 0, 1), 0.8, 13)
		faded = red * eased(y[i], level - 0.03, level + 0.05)
		colour[i] = over(colour[i], COLOURS["antifouling"] * (1.6, 2.0, 2.0), 0.55 * faded)
		salt = red * np.exp(-((y[i] - 0.5 - 0.05 * noise(side * (1, 0, 1), 3.0, 14)) / 0.035) ** 2) * eased(noise(side, (2.5, 0.05, 2.5), 15), -0.1, 0.6)
		colour[i] = over(colour[i], COLOURS["salt"], 0.3 * salt)
		weed = red * (1 - eased(y[i], 0.0, 0.32 + 0.1 * noise(side, (0.5, 1, 0.5), 16)))
		colour[i] = over(colour[i], COLOURS["scum"], 0.4 * weed)
		# what the overboard outlets and the mooring ports have let down the side
		for a, top, length_, wide, tone_, amount in runs_down():
			across = np.abs(x[i] - a - 0.03 * noise(side, (9, 0.7, 9), 17))
			down = top - y[i]
			mark = np.exp(-((across / wide) ** 2)) * (down > 0) * np.exp(-np.maximum(down, 0) / length_) * (0.7 + 0.3 * noise(side, (0.06, 1.2, 9), 18))
			colour[i] = over(colour[i], COLOURS[tone_], np.clip(amount * mark, 0, 1))
		# the hull number and the draught figures, over all that
		k = i[(x[i] > 71) & (x[i] < 78.5) & (y[i] > 3.5) & (y[i] < 7.2)]
		if marks and len(k):
			white, shadow = number(x[k], y[k], z[k], marks["bow"])
			colour[k] = over(colour[k], COLOURS["black"] * 1.5, covered_at(shadow, texel[k]))
			colour[k] = over(colour[k], COLOURS["white"] * (1 + 0.02 * fine[k, None]), covered_at(white, texel[k]))
		k = i[(y[i] > -0.1) & (y[i] < 1.8)]
		if len(k):
			marks = covered_at(draught(x[k], y[k], z[k]), texel[k])
			colour[k] = over(colour[k], COLOURS["black"], marks * (reds[k] < 0.5))
			colour[k] = over(colour[k], COLOURS["white"], marks * (reds[k] >= 0.5))
	# the joints between the boat door's planks
	k = np.flatnonzero(on("boat_starboard", "boat_port") & is_("grey") & (np.abs(normal[:, 2]) > 0.5))
	for level, dark in L["plating"]["planks"] if len(k) else ():
		colour[k] *= (1 - dark * covered_at(np.abs(y[k] - level) - 0.006, texel[k]))[:, None]
	# and those down the hangar's doors
	k = np.flatnonzero(on("hangar_starboard", "hangar_port") & is_("grey") & (normal[:, 0] < -0.5))
	if len(k):
		low, pitch, count, dark = L["hangar"]["joints"]
		away = np.abs(y[k] - low - pitch * np.clip(np.round((y[k] - low) / pitch), 0, count - 1))
		colour[k] *= (1 - dark * covered_at(away - 0.006, texel[k]))[:, None]
	under = on("hull", "appendages", *(n for n in nodes if n.startswith(below.MOVING))) & (y < -0.4)
	colour[under] = over(colour[under], COLOURS["scum"], np.clip(0.25 + 0.2 * noise(place[under], 1.4, 19), 0, 1))

	# the deckhouse's plates, thinner, so that its frames show through
	k = np.flatnonzero(on("house") & is_("grey") & (np.abs(normal[:, 1]) < 0.8))
	if len(k):
		out = normal[k][:, (0, 2)] / np.maximum(np.hypot(normal[k, 0], normal[k, 2]), 1e-6)[:, None]
		along = x[k] * out[:, 1] - z[k] * out[:, 0]
		plate, weld = plated(along, y[k], np.round(3 * np.arctan2(out[:, 1], out[:, 0])), L["plating"]["house"])
		bead = covered_at(weld - 0.007, texel[k])
		colour[k] *= (1 + 0.01 * plate - 0.045 * bead)[:, None]
		dish = np.abs(np.sin(math.pi * along / 0.62)) * (0.45 + 0.55 * np.abs(np.sin(math.pi * y[k] / 1.27)))
		relief[k] += 0.004 * bead - 0.0017 * dish * (0.7 + 0.3 * noise(place[k], 1.6, 23))

	# the decks' paint is carried a little way up the walls that stand on them
	k = np.flatnonzero(on("house") & is_("grey") & (np.abs(normal[:, 1]) < 0.7) & (y < 13))
	if len(k):
		rise = y[k] - standing(x[k], z[k], normal[k])
		k, rise = k[rise > -0.05], rise[rise > -0.05]
		colour[k] = over(colour[k], COLOURS["deck"], covered_at(rise - L["decks"]["skirt"], texel[k]))

	# grime gathers where the sky is shut out, and thins the paint's own tone little
	shut = np.clip(1 - sky, 0, 1) ** 2
	grime = metalwork * shut * (0.10 + 0.05 * noise(place, 0.5, 20))
	colour = over(colour, np.array([0.10, 0.095, 0.085], np.float32), np.clip(grime, 0, 1))
	# rain leaves its dust on what faces up, less the more it slopes
	flat = metalwork & (lying > 0) & ~hull
	colour[flat] = over(colour[flat], np.array([0.30, 0.29, 0.26], np.float32), lying[flat] * (0.12 + 0.08 * noise(place[flat], 0.6, 21)))

	# the funnels' tops: soot over the black, the hot metal of the forward one's hood browned
	hood = L["hood"]
	fore, aft, foot = hood["foot"][0][0], hood["foot"][1][0], hood["foot"][0][1]
	black = is_("black", "dark", "rubber")
	hot = black & (x < fore + 0.6) & (x > aft - 0.6) & (y > foot - 0.5) & (np.abs(z) < 4.2)
	colour[hot] = over(colour[hot], np.array([0.085, 0.052, 0.034], np.float32), np.clip(0.45 + 0.4 * noise(place[hot], (0.3, 0.6, 0.3), 22), 0, 1))
	colour[black] *= (1 + 0.12 * broad + 0.1 * fine)[black, None]
	rough = np.clip(rough + 0.05 * fine + 0.1 * shut, 0.2, 1)
	return np.clip(colour, 0, 1), rough, metal, relief


def standing(x, z, normal):
	# The height of the deck a wall of the houses stands on at each point, far above it where that is the ship's own side
	a, out = L["after"], np.full(len(x), 99.0, np.float32)
	flight = (x < -60) & (normal[:, 0] < -0.7)
	out[flight] = L["decks"]["flight"]
	# (the lip round the hangar's roof stands on it too, but its outer side is the ship's)
	roof = (x > a["hangar"][0] + 0.02) & (x < -38.8) & ~flight & (np.abs(z) < 9) & ((np.abs(z) < 8) | (normal[:, 2] * z < 0))
	out[roof] = a["roof"] + a["camber"][0] * np.maximum(0, 1 - (z[roof] / a["camber"][1]) ** 2) - a["lip"][0]
	waist = (x > -39) & (x < -6.5) & ~roof
	out[waist] = ship.waist(z[waist])
	xs = np.arange(24.0, 42.0)
	wide, edge, crown = (np.array(c) for c in zip(*(ship.fore_section(v) for v in xs)))
	fore = (x > 24.6) & (x < 41)
	wide, edge, crown = (np.interp(x[fore], xs, c) for c in (wide, edge, crown))
	t = np.abs(z[fore]) / wide
	out[fore] = np.where(t < 0.5, crown - (crown - edge) * 0.5 * t, edge + (crown - edge) * 1.5 * (1 - np.minimum(t, 1)))
	return out


@functools.lru_cache(None)
def welds():
	# The welds between her side's plates, [x, y, x, y]: those listed, and those of the plate rolled round her stem, where its
	# edges lie: up each side, round the cap over its tip to the deck's edge, the two across it, and the narrower one's low down
	p, bow = L["plating"], L["hull"]["plate"]
	up = [(ship.crease(y), y) for y in np.linspace(ship.BOOTED, ship.KNOSE, 15)] + [(ship.CAP, ship.GUNWALE(ship.CAP)[0])]
	low = [(ship.STEM(y) - back, y) for y, back in bow["lower"]]
	return p["welds"] + p["more"] + [[*a, *b] for a, b in [*zip(up, up[1:]), *zip(low, low[1:])]] + [[ship.crease(y), y, ship.STEM(y) + 0.1, y] for y in bow["seams"]]


@functools.lru_cache(None)
def plates():
	# Which plate of her side each decimetre of it belongs to, a number apiece: flooded between the welds and the knuckle
	p = L["plating"]
	low, high = np.array([-93.0, -8.0]), np.array([93.0, 15.0])
	wide, tall = np.ceil((high - low) * 10).astype(int)
	number = np.zeros((tall, wide), np.int32)
	edge = sorted(L["hull"]["knuckle"])
	for a, b, c, d in welds() + [[*q[:2], *r[:2]] for q, r in zip(edge, edge[1:])]:
		t = np.linspace(0, 1, int(math.hypot(c - a, d - b) / 0.03) + 2)
		u, v = ((a + (c - a) * t - low[0]) * 10).astype(int), ((b + (d - b) * t - low[1]) * 10).astype(int)
		inside = (u >= 0) & (u < wide) & (v >= 0) & (v < tall)
		number[v[inside], u[inside]] = -1
	count = 0
	for v, u in zip(*np.nonzero(number == 0)):
		if number[v, u]:
			continue
		count += 1
		number[v, u], left = count, [(v, u)]
		while left:
			b, a = left.pop()
			for q in ((b - 1, a), (b + 1, a), (b, a - 1), (b, a + 1)):
				if 0 <= q[0] < tall and 0 <= q[1] < wide and not number[q]:
					number[q] = count
					left.append(q)
	# a weld's own cells go to the plate beside it
	for way in ((0, 1), (0, -1), (1, 0), (-1, 0)):
		number = np.where(number < 0, np.roll(number, way, (0, 1)), number)
	return low, number


def welded(x, y, side, texel):
	# Her side's plates: each one's shade, -1 to 1; how far a point is from the nearest weld (9 where none is near); and how
	# proud it stands, metres, as the plates thicker than their neighbours do, eased back over a metre from their edges
	p = L["plating"]
	low, number = plates()
	v, u = (np.clip(((c - o) * 10).astype(int), 0, n - 1) for c, o, n in zip((y, x), low[::-1], number.shape))
	shade = mixed(number[v, u], np.zeros(len(x), int), side, 11) * 2 - 1
	weld, proud = np.full(len(x), 9.0), np.zeros(len(x), np.float32)
	for a, b, c, d in welds():
		k = np.flatnonzero((x > min(a, c) - 0.1) & (x < max(a, c) + 0.1) & (y > min(b, d) - 0.1) & (y < max(b, d) + 0.1))
		weld[k] = np.minimum(weld[k], stroke(x[k], y[k], (a, b), (c, d), 0))
	for step in p["steps"]:
		edge = np.array(step["edge"], float)
		k = np.flatnonzero((x > edge[:, 0].min() - 0.1) & (x < edge[:, 0].max() + 4) & (y > edge[:, 1].min() - 4) & (y < edge[:, 1].max() + 4))
		if not len(k):
			continue
		most, last = np.zeros(len(k)), len(edge) - 2
		for j, (a, b) in enumerate(zip(edge, edge[1:])):
			long_ = np.hypot(*(b - a))
			way = (b - a) / long_
			along, off = (x[k] - a[0]) * way[0] + (y[k] - a[1]) * way[1], (y[k] - a[1]) * way[0] - (x[k] - a[0]) * way[1]
			here = covered_at(-off, texel[k]) * np.exp(-np.maximum(off, 0)) * ((along >= 0) & (along <= long_))
			if j == 0:
				here = here * np.clip(along / 0.8, 0, 1)
			if j == last:
				here = here * np.clip((long_ - along) / 0.8, 0, 1)
			most = np.maximum(most, here)
		proud[k] += step["proud"] / 1000 * most
	return shade, weld, proud


def plated(along, y, face, rule):
	# A shade for the plate each point of a wall lies on, -1 to 1, and how far it is from the nearest weld
	seams, butts = np.array(rule["seams"], np.float32), np.array(rule["butts"], np.float32)
	row = np.searchsorted(seams, y)
	bay = (along - butts[row, 0]) / butts[row, 1]
	away = np.minimum(np.abs(y - seams[np.maximum(row - 1, 0)]), np.abs(y - seams[np.minimum(row, len(seams) - 1)]))
	return mixed(np.floor(bay), row, face, 11) * 2 - 1, np.minimum(np.abs(bay - np.round(bay)) * butts[row, 1], away)


def covered_at(distance, texel):
	return np.clip(0.5 - distance / texel, 0, 1).astype(np.float32)


def runs_down():
	# Stains down the hull: [x, top, how far, how wide, what, how strong]
	out = [(1.3, 1.5, 0.45, 0.07, "scum", 0.75), (6.97, 1.5, 0.3, 0.07, "scum", 0.7)]   # two outlets' (openday-649)
	o = L["openings"]
	for a, b, *_ in o["oval"]:
		out.append((a, b - o["chock"][1] / 2, 0.7, 0.12, "rust", 0.10))
	return out


def encoded(v):
	# Linear light as sRGB, 0..1
	v = np.clip(v, 0, 1)
	return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(np.maximum(v, 1e-9), 1 / 2.4) - 0.055)
