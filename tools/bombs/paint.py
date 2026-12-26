# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A bomb's paint (claude/plans/air-ground.md, Model files): what each texel of
# its atlas shows and how it shines, and the normal map of its coating's bumps,
# from the bakes build.py makes (the base colour, the texel's place and normal
# on the bomb and which part it is on) and the layout (facts.json
# layout.<bomb>): the coating's colour, mottle and bumps, the yellow bands, the
# stencilled nomenclature and lot number, the service wear its own round shows
# (rust specks, stains, rubbed patches, the white ring at its tail), and on the
# proximity sensor's radome the disc at its tip and the screw heads in its
# bosses, and on a fin's cone its joints, covers, holes, tape and lettering. Plain numpy
# and Pillow, so it runs and is tested outside Blender.
#
# Places are in the bomb's own terms: stations (inches aft of the case's nose
# face), rolls (degrees from the top toward the bomb's right) and, for
# markings, the arc round the surface from a side's middle (inches, + toward
# the top). A marking is painted on the sides it names (both unless it says):
# its lettering upright with the lugs up on each, reading aft on the left and
# forward on the right. An "upward" marking's lines run round the body
# instead, read up the side: on the left their tops toward the nose, the
# first line forward.
import json
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INCH = 0.0254
DENSITY = 60   # pixels per inch a marking is drawn at before it is sampled
# the parts build.py tells apart (each object's pass index)
PARTS = {"body": 1, "fin": 2, "hung": 3, "collar": 4, "blade_1": 5, "blade_2": 6, "blade_3": 7, "blade_4": 8, "strut_1": 9, "strut_2": 10, "strut_3": 11, "strut_4": 12, "wing_1": 13, "wing_2": 14, "wing_3": 15, "wing_4": 16, "ballute": 17, "lid": 18}


def linear(srgb):
	c = np.asarray(srgb, float) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def encoded(c):
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def places(where, centre):
	# each texel's station, roll and distance off the axis (inches) from its
	# place in Blender's axes (metres: x forward, y port, z up)
	station = centre - where[..., 0] / INCH
	roll = np.degrees(np.arctan2(-where[..., 1], where[..., 2])) % 360
	off = np.hypot(where[..., 1], where[..., 2]) / INCH
	return station, roll, off


# value noise's own spread (its standard deviation, 0..1 values), so a layer
# of it can be given as the spread the photos measure
SPREAD = 0.185


def noise(points, scale, seed):
	# smooth value noise in 0..1 over 3D points (inches), its features about
	# `scale` inches across: hashed lattice values, trilinear and smoothstepped
	p = np.asarray(points, float) / scale
	cell = np.floor(p)
	f = p - cell
	f = f * f * (3 - 2 * f)
	cell = cell.astype(np.int64)

	def value(dx, dy, dz):
		h = (cell[..., 0] + dx) * 73856093 ^ (cell[..., 1] + dy) * 19349663 ^ (cell[..., 2] + dz) * 83492791 ^ seed * 2654435761
		h = (h ^ (h >> 13)) * 1274126177
		return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0

	out = 0
	for dx in (0, 1):
		for dy in (0, 1):
			for dz in (0, 1):
				w = (f[..., 0] if dx else 1 - f[..., 0]) * (f[..., 1] if dy else 1 - f[..., 1]) * (f[..., 2] if dz else 1 - f[..., 2])
				out = out + w * value(dx, dy, dz)
	return out


def cover(distance, size):
	# the share of a texel (`size` inches across) inside an edge `distance`
	# inches away (+ inside), so an edge is drawn within a texel
	return np.clip(distance / np.maximum(size, 1e-9) + 0.5, 0, 1)


def eased(low, high, x):
	t = np.clip((np.asarray(x, float) - low) / (high - low), 0, 1)
	return t * t * (3 - 2 * t)


# the unrolled sheets the wear is drawn on: pixels per inch, and how much
# finer its marks are drawn before they are averaged down to it
SHEET, FINER = 30, 2


def around(roll, middle):
	# degrees from `middle`, within half a turn either way
	return (roll - middle + 180) % 360 - 180


DRAWN = {}   # the sheets drawn so far, by what they were drawn from


def broad(place, scale, seed, step=5):
	# noise() over a sheet, for features many times its pixels: worked every
	# `step` pixels and read between, its rows joined up round the body
	h, w = place.shape[:2]
	rows, columns = np.arange(0, h, step), np.minimum(np.arange(0, w + step, step), w - 1)
	coarse = noise(place[np.ix_(rows, columns)], scale, seed)
	coarse = np.concatenate([coarse, coarse[:1]])
	y, x = np.interp(np.arange(h), np.append(rows, h), np.arange(len(rows) + 1)), np.interp(np.arange(w), columns[:-1] if columns[-1] == columns[-2] else columns, np.arange(len(columns) - (columns[-1] == columns[-2])))
	y0, x0 = np.minimum(y.astype(int), len(rows) - 1), np.minimum(x.astype(int), len(columns) - 2)
	fy, fx = (y - y0)[:, None], (x - x0)[None, :]
	return (coarse[np.ix_(y0, x0)] * (1 - fx) + coarse[np.ix_(y0, x0 + 1)] * fx) * (1 - fy) + (coarse[np.ix_(y0 + 1, x0)] * (1 - fx) + coarse[np.ix_(y0 + 1, x0 + 1)] * fx) * fy


def weathered(layout, radius, end):
	# The case's wear drawn on its skin unrolled (layout.wear): each layer a
	# sheet, its columns the stations from the face to `end`, its rows the
	# rolls from the top round by the bomb's right. The rust specks (their
	# number a square foot at the top, the side and the bottom, gathered in
	# clusters, thicker downward), lines of rust scratched round the body,
	# the brown stain grown over the coat until its spots run together, the
	# pale places rubbed smooth, the grey scrapes beside the lugs, and the
	# chalky scuffs straps leave round it
	wear = layout["wear"]
	key = json.dumps([wear, layout["profile"], end])
	if key in DRAWN:
		return DRAWN[key]
	random = np.random.default_rng(wear.get("seed", 1))
	wide = max(float(np.max(radius(np.linspace(0, end, 60)))), 1.0)
	w, h = int(math.ceil(end * SHEET)), int(round(2 * math.pi * wide * SHEET))
	station = (np.arange(w) + 0.5) / SHEET
	roll = (np.arange(h) + 0.5) / h * 360
	s, r = np.meshgrid(station, roll)
	a = np.radians(r)
	off = radius(station)[None, :]
	place = np.stack([s, off * np.sin(a), off * np.cos(a)], -1)   # so the noise joins up round the body
	down = np.abs(around(r, 0.0))   # degrees from the top
	out = {}
	# pale places rubbed smooth: soft-edged, longer round the body than along it
	pale = np.zeros((h, w))
	ragged = broad(place, 0.9, 21) - 0.5
	for at, turn, along, over in wear.get("patches", []):
		reach = np.hypot((s - at) / (along / 2), np.radians(around(r, turn)) * off / (over / 2))
		pale = np.maximum(pale, 1 - eased(0.75, 1.15, reach + 0.55 * ragged))
	smooth = pale.copy()
	for at, turn in wear.get("lenses", []):   # a lens rubbed bare, its long way round the body
		across, along = np.radians(around(r, turn)) * off, s - at
		reach = np.hypot(across / 2.85, (along - 0.045 * across ** 2) / 0.42)
		lens = 1 - eased(0.85, 1.1, reach + 0.12 * ragged)
		pale, smooth = np.maximum(pale, lens * 1.4), np.maximum(smooth, lens)
	for at, turn, along, over in wear.get("labels", []):   # where a label or tape kept the coat clean
		inside = np.minimum(along / 2 - np.abs(s - at), over / 2 - np.abs(np.radians(around(r, turn)) * off))
		pale = np.maximum(pale, 1.5 * eased(-0.06, 0.06, inside + 0.35 * (noise(place, 0.2, 22) - 0.5)))
	out["pale"], out["smooth"] = pale, smooth
	# the stain: spots about a third of an inch across, more and larger where
	# it is heavy, until only pale islands are left between them
	stain = wear.get("stain", 0.0)
	near = np.zeros((h, w))
	for at in wear.get("soiled", []):   # it starts by the lugs and the wells
		near = np.maximum(near, np.exp(-((s - at) / 3.0) ** 2 - (down / 38) ** 2))
	field = 0.55 * broad(place, 6.0, 23) + 0.25 * broad(place, 2.2, 24) + 0.2 * eased(20, 120, down)
	amount = np.clip(stain * (0.35 + 1.3 * field) + 0.22 * near * min(1.0, 3 * stain + 0.4), 0, 0.95) * (1 - np.clip(pale, 0, 1))
	for at, turn, along, over in wear.get("patches", []):   # and gathers round a rubbed place
		reach = np.hypot((s - at) / (along / 2), np.radians(around(r, turn)) * off / (over / 2))
		amount = np.maximum(amount, min(0.55, 2.2 * stain) * np.exp(-((reach + 0.9 * ragged - 1.35) / 0.28) ** 2) * eased(0.3, 0.6, broad(place, 1.8, 40)))
	spots = 0.6 * noise(place, 0.38, 25) + 0.4 * noise(place, 0.16, 26)
	level = 0.5 + 0.165 * 1.9 * (1 - 2 * np.clip(amount, 0.0, 1.0))
	out["stain"] = eased(level - 0.05, level + 0.05, spots) * eased(0.02, 0.12, amount)
	out["film"] = eased(0.1, 0.7, amount)
	# the specks and scratches, drawn finer and averaged down
	drawn = Image.new("L", (w * FINER, h * FINER), 0)
	pen = ImageDraw.Draw(drawn)
	fine = SHEET * FINER
	top, side, low = wear["specks"]
	area = w * h / SHEET ** 2 / 144   # square feet
	most = max(top, side, low) * 2.2
	count = int(area * most)
	xs, ys = random.uniform(0, w, count), random.uniform(0, h, count)
	turn = np.abs(around(ys / h * 360, 0.0))
	wanted = np.interp(turn, [0, 20, 50, 80, 112, 180], [top, top, (top + side) / 2, side, (side + low) / 2, low])
	at = (np.clip(ys.astype(int), 0, h - 1), np.clip(xs.astype(int), 0, w - 1))
	cluster = eased(0.3, 0.75, 0.6 * noise(place[at], 4.0, 27) + 0.4 * noise(place[at], 1.3, 28)) * 1.9 + 0.12
	kept = random.uniform(0, 1, count) < wanted / most * cluster * (1 - np.clip(1.6 * pale[at], 0, 1)) * np.where(xs / SHEET > wear["ring"][0] if "ring" in wear else np.zeros(count, bool), 0.12, 1.0)
	sizes = np.clip(np.exp(random.normal(math.log(wear.get("speck", 0.085)), 0.5, count)), 0.035, 0.42)
	shades = np.clip(random.normal(0.62, 0.2, count) + 0.5 * (sizes - 0.1), 0.25, 1.0)
	spin, lengths = random.uniform(0, 2 * math.pi, count), random.uniform(1.0, 1.9, count)
	corners = random.uniform(0.65, 1.2, (count, 6))
	for i in np.flatnonzero(kept):
		half = sizes[i] / 2 * fine
		stretch = wide / max(float(off[0, min(int(xs[i]), w - 1)]), 0.5)   # the sheet is as wide as the case's widest
		points = []
		for k in range(6):
			t = k * math.pi / 3
			u, v = half * corners[i, k] * math.cos(t), half * corners[i, k] * math.sin(t) * lengths[i]
			points.append((xs[i] * FINER + u * math.cos(spin[i] * 0.2) - v * math.sin(spin[i] * 0.2), (ys[i] * FINER + u * math.sin(spin[i] * 0.2) + v * math.cos(spin[i] * 0.2) * stretch)))
		pen.polygon(points, fill=int(255 * shades[i]))
	for _ in range(wear.get("scratches", 0)):   # thin lines of rust round the body
		x, y = random.uniform(2, end - 4) * fine, random.uniform(0.18, 0.82) * h * FINER
		steps, lean = int(random.uniform(1.0, 2.6) * 6), random.normal(0, 0.12)
		points = [(x, y)]
		for _ in range(steps):
			points.append((points[-1][0] + (lean + random.normal(0, 0.12)) * fine / 6, points[-1][1] + fine / 6))
		pen.line(points, fill=int(random.uniform(110, 210)), width=max(1, round(0.03 * fine)))
	out["specks"] = np.asarray(drawn.resize((w, h), Image.BOX), float) / 255
	# scrapes beside the lugs, bare and grey, and chalky scuffs under straps
	scrape = np.zeros((h, w))
	streaks = noise(np.stack([s * 9, off * a * 0.5, 0 * s], -1), 1.0, 29)   # drawn out round the body
	for at, low_, high_ in wear.get("scrapes", []):
		span = np.minimum(around(r, low_), -around(r, high_))
		scrape = np.maximum(scrape, eased(0.0, 0.25, 0.72 - np.abs(s - at) + 0.5 * (streaks - 0.5)) * eased(0, 9, span + 10 * (streaks - 0.5)))
	out["scrape"] = scrape
	scuff = np.zeros((h, w))
	for at, width, strength in wear.get("scuffs", []):
		lean = at + 0.35 * np.sin(a + at)
		scuff = np.maximum(scuff, strength * eased(0.0, 0.3, width / 2 - np.abs(s - lean) + 0.5 * (streaks - 0.5)) * eased(0.42, 0.75, 0.5 * noise(place, 0.22, 30) + 0.5 * broad(place, 2.5, 31)))
	out["scuff"] = scuff
	DRAWN[key] = {name: layer.astype(np.float32) for name, layer in out.items()}
	return DRAWN[key]


def laid(sheet, station, roll):
	# a wear sheet read at stations and rolls, bilinear, joined up round the body
	h, w = sheet.shape
	x, y = np.clip(station * SHEET - 0.5, 0, w - 1.001), (roll % 360) / 360 * h - 0.5
	x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
	fx, fy = x - x0, y - y0
	y1, x1 = (y0 + 1) % h, np.minimum(x0 + 1, w - 1)
	y0 = y0 % h
	return (sheet[y0, x0] * (1 - fx) + sheet[y0, x1] * fx) * (1 - fy) + (sheet[y1, x0] * (1 - fx) + sheet[y1, x1] * fx) * fy


# the wear's colours, as shares of the coat's own in linear light
SPECK, HEART, STAIN, FILM, PALE, SCRAPE, GRIME, RING, PIT = (0.55, 0.46, 0.40), (0.27, 0.23, 0.21), (0.37, 0.33, 0.29), (0.80, 0.76, 0.70), (1.10, 1.14, 1.19), (0.40, 0.44, 0.46), (0.66, 0.62, 0.58), 1.45, (0.30, 0.24, 0.20)


def worn(layout, sheets, here, sheen, station, roll, inches, rise):
	# The wear laid over the coat's skin `here` (linear) and its surface: the
	# grime rising from below, the stain, the rubbed places, the scuffs, the
	# scrapes and the specks; `rise` is the coat's bumps in spreads of their
	# height, whose pits hold the dirt
	wear = layout["wear"]
	read = {name: laid(sheet, station, roll) for name, sheet in sheets.items()}

	def tint(share, colour):
		nonlocal here
		here = here * (1 + (np.asarray(colour) - 1) * np.clip(share, 0, 1.6)[..., None])
	down = np.abs(around(roll, 0.0))
	behind = eased(-0.1, 0.1, station - wear["ring"][0]) if "ring" in wear else 0.0   # the coat aft of the ring stays clean
	tint(wear.get("grime", 0.0) * eased(85, 165, down + 40 * (noise(inches, 3.0, 32) - 0.5)) * (1 - 0.6 * behind), GRIME)
	tint(read["film"] * (1 - 0.85 * behind), FILM)
	tint(read["stain"] * (1 - 0.9 * behind) * (0.75 + 0.25 * np.clip(-rise, -1, 1)), STAIN)
	tint(read["pale"], PALE)
	tint(read["scuff"] * eased(-0.8, 0.8, rise), (1.5, 1.52, 1.55))   # it catches the bumps' tops
	tint(read["scrape"], SCRAPE)
	specks = np.clip(read["specks"], 0, 1)
	tint(eased(0.08, 0.6, specks), SPECK)
	tint(eased(0.72, 1.0, specks), np.asarray(HEART) / np.asarray(SPECK))
	# the dirt and rust in the coat's pits: a fine freckle, thicker in places
	tint(wear.get("pits", 0.0) * (1.2 * np.clip(-rise - 0.2, 0, 2) + 3.0 * eased(1.0, 1.7, -rise) * eased(0.4, 0.7, noise(inches, 2.0, 39))) * (1 - 0.8 * np.clip(read["smooth"], 0, 1)) * (1 - 0.6 * behind), (0.42, 0.34, 0.28))
	bare = np.clip(np.maximum(read["smooth"], read["scrape"]), 0, 1)[..., None]
	return here, sheen + (np.array([0.62, 0.0]) - sheen) * bare * 0.7


def coded(marking, width, height):
	# a square of dark and light cells, as a label's matrix code, its cells
	# from its own seed and its two solid edges; or the bars of a bar code
	count = marking["code"]
	cells = np.random.default_rng(marking.get("seed", 5)).integers(0, 2, (1 if marking.get("bars") else count, count)) * 255
	cells[:, 0] = 255
	if not marking.get("bars"):
		cells[-1, :] = 255
	return np.asarray(Image.fromarray(cells.astype(np.uint8)).resize((width, height), Image.NEAREST), float) / 255


def draw(marking):
	# a marking's lettering drawn flat, upright as read, filling its box at
	# DENSITY: coverage 0..1. Each line fills its share of the box, drawn large
	# in Pillow's own font, made bold, cropped to its ink and fitted to its
	# place
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	w, h = max(2, round((s1 - s0) * DENSITY)), max(2, round((a1 - a0) * DENSITY))
	if "code" in marking:
		return coded(marking, w, h)
	if marking.get("filled"):   # a label's own ground, its box whole, or six-sided, a point above and below
		if "point" not in marking:
			return np.ones((h, w))
		down, across = np.arange(h) + 0.5, np.abs((np.arange(w) + 0.5) / w * 2 - 1)
		reach = np.clip(np.minimum(down, h - down) / (marking["point"] * DENSITY), 0, 1)
		return np.clip((reach[:, None] - across) * w / 2 + 0.5, 0, 1)
	if "stroke" in marking:   # a mark drawn in lines: an oval round its box, or runs of (across, down) shares of it
		drawn, stroke = Image.new("L", (w * 4, h * 4), 0), max(1, round(marking["stroke"] * DENSITY * 4))
		if marking.get("oval"):
			ImageDraw.Draw(drawn).ellipse((0, 0, w * 4 - 1, h * 4 - 1), outline=255, width=stroke)
		for run in marking.get("strokes", []):
			ImageDraw.Draw(drawn).line([(u * w * 4, v * h * 4) for u, v in run], fill=255, width=stroke, joint="curve")
		return np.asarray(drawn.resize((w, h), Image.BOX), float) / 255
	ink = Image.new("L", (w, h), 0)
	lines = marking.get("text", [])
	rows = max(len(lines), 1)
	pitch = h / rows
	drawn = []
	for i, text in enumerate(lines):
		if not text.strip():
			continue
		size = 96
		font = ImageFont.load_default(size=size)
		stroke = round(size * marking.get("weight", 0.06))
		box = ImageDraw.Draw(ink).textbbox((0, 0), text, font=font, stroke_width=stroke)
		glyphs = Image.new("L", (box[2] - box[0] + 4, box[3] - box[1] + 4), 0)
		ImageDraw.Draw(glyphs).text((2 - box[0], 2 - box[1]), text, font=font, fill=255, stroke_width=stroke, stroke_fill=255)
		glyphs = glyphs.crop(glyphs.getbbox() or (0, 0, 1, 1))
		height = max(1, round(pitch * marking.get("height", 0.78)))
		drawn.append((i, glyphs, height, glyphs.width * height / glyphs.height))
	longest = max((natural for *_, natural in drawn), default=1)
	for i, glyphs, height, natural in drawn:
		# a line too long for its box is drawn narrower; cut from one set of
		# stencils ("even"), every line is, by as much
		width = max(1, round(min(natural, w) if not marking.get("even") else natural * min(1, w / longest)))
		glyphs = glyphs.resize((width, height), Image.LANCZOS)
		ink.paste(255, (0, round(i * pitch + (pitch - height) / 2)), glyphs)
	return np.asarray(ink, float) / 255


def rotated(marking):
	# a marking whose lettering runs round the body (read upward), as the
	# missiles' (../missiles/paint.py): drawn across its box's height, then
	# turned a quarter so it runs up the arc, its first line forward
	if marking.get("turned"):   # stuck on upside down
		return rotated(dict(marking, turned=False))[::-1, ::-1]
	if not marking.get("upward"):
		return draw(marking)
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	return np.rot90(draw(dict(marking, station=[0, a1 - a0], arc=[0, s1 - s0], upward=False)))


def sample(image, u, v):
	# bilinear sample of a marking's drawing at (u across, v down), 0..1;
	# outside it, nothing
	h, w = image.shape
	x, y = u * w - 0.5, v * h - 0.5
	inside = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
	x0, y0 = np.clip(np.floor(x).astype(int), 0, w - 1), np.clip(np.floor(y).astype(int), 0, h - 1)
	x1, y1 = np.clip(x0 + 1, 0, w - 1), np.clip(y0 + 1, 0, h - 1)
	fx, fy = np.clip(x - x0, 0, 1), np.clip(y - y0, 0, 1)
	out = (image[y0, x0] * (1 - fx) * (1 - fy) + image[y0, x1] * fx * (1 - fy) + image[y1, x0] * (1 - fx) * fy + image[y1, x1] * fx * fy)
	return np.where(inside, out, 0.0)


def sides(marking, station, roll, radius):
	# each side's (u, v) for a marking: across its box as read, and down it
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	out = []
	for side in marking.get("sides", ("left", "right")):
		if side == "left":
			arc = np.radians(((roll - 270 + 180) % 360) - 180) * radius
			u = (station - s0) / (s1 - s0)
		else:
			arc = np.radians(((90 - roll + 180) % 360) - 180) * radius
			u = (s1 - station) / (s1 - s0)
		out.append((u, (a1 - arc) / (a1 - a0)))
	return out


def bands(layout, station, size, wobble=0.0):
	# the yellow bands round the case: each band's coverage 0..1, edges drawn
	# within a texel, wandering by `wobble` inches as a brush or a mask leaves them
	out = np.zeros(station.shape)
	station = station + wobble
	for band in layout.get("bands", []):
		s0, s1 = band["station"]
		out = np.maximum(out, np.minimum(cover(station - s0, size), cover(s1 - station, size)))
	return out


def tail(layout, here, sheen, station, roll, off, size, spec=None):
	# A fin's cone as the photos show it, over the paint `here` (linear) and
	# its surface `sheen` (roughness, metalness): the
	# joints round and along it and the edges of its covers, dark lines; its
	# holes, or screws, each in its washer; then the tape round it, its label
	# and its own lettering
	spec = layout["tail"] if spec is None else spec
	line = np.zeros(station.shape)
	for ring in spec.get("rings", []):
		across = cover(ring["width"] / 2 - np.abs(station - ring["station"]), size)
		if "rolls" in ring:   # a lap part of the way round, from one roll to the next
			first, last = ring["rolls"]
			across = np.where((roll - first) % 360 <= (last - first) % 360, across, 0.0)
		line = np.maximum(line, across)
	for seam in spec.get("seams", []):
		s0, s1 = seam["station"]
		away = np.abs(np.radians((roll - seam["roll"] + 180) % 360 - 180)) * off
		line = np.maximum(line, np.minimum(cover(JOINT / 2 - away, size), cover(np.minimum(station - s0, s1 - station), size)))
	for plate in spec.get("covers", []):
		(s0, s1), (a0, a1) = plate["station"], plate["arc"]
		for u, v in sides(plate, station, roll, off):
			inside = np.minimum(np.minimum(u, 1 - u) * (s1 - s0), np.minimum(v, 1 - v) * (a1 - a0))
			line = np.maximum(line, cover(JOINT / 2 - np.abs(inside), size))
	here = here * (1 - 0.6 * line)[..., None]
	for hole in spec.get("holes", []):
		for at in hole["rolls"]:
			away = np.hypot(station - hole["station"], np.radians((roll - at + 180) % 360 - 180) * off)
			if "washer" in hole:
				here = here + (linear(layout["finishes"]["cable"]) - here) * cover(hole["washer"] - away, size)[..., None]
			here = here * (1 - 0.9 * cover(hole["radius"] - away, size))[..., None]
	tape = spec.get("tape")
	if tape:
		s0, s1 = tape["station"]
		share = np.minimum(cover(station - s0, size), cover(s1 - station, size))
		here = here + (linear(tape["colour"]) - here) * share[..., None]
		sheen = sheen + (np.array(layout["surfaces"]["tape"]) - sheen) * share[..., None]
	label = spec.get("label")
	if label:
		(s0, s1), (a0, a1) = label["station"], label["arc"]
		for u, v in sides(label, station, roll, off):
			inside = np.minimum(np.minimum(u, 1 - u) * (s1 - s0), np.minimum(v, 1 - v) * (a1 - a0))
			share = cover(inside, size)[..., None]
			here = here + (linear(label["colour"]) - here) * share
			sheen = sheen + (np.array(layout["surfaces"]["label"]) - sheen) * share
	ink, tint = stencils(spec, station, roll, off)
	return here + (tint - here) * ink[..., None], sheen


# the line drawn along a seam or a cover's edge, inches wide
JOINT = 0.07


def stencils(layout, station, roll, radius):
	# the stencilled lettering: (coverage 0..1, linear colour) over the texels
	ink = np.zeros(station.shape)
	tint = np.zeros(station.shape + (3,))
	for marking in layout.get("stencils", []):
		drawn = rotated(marking)
		colour = linear(marking["colour"])
		for u, v in sides(marking, station, roll, radius):
			c = sample(drawn, u, v) * marking.get("opacity", 0.9)
			ink = ink + c * (1 - ink)
			tint = tint + (colour - tint) * c[..., None]
	return ink, tint


def plated(layout, here, inches, normal, station):
	# the lettering on the flat faces that stand out from the body (canards,
	# a wing group's arms): each marking given by its plate's roll, the side
	# it is on (+1 facing the way roll grows), its stations and its reach off
	# the axis; upright with the plate's tip up
	for marking in layout.get("plates", []):
		drawn = rotated(dict(marking, arc=marking["reach"]))
		colour = linear(marking["colour"])
		(s0, s1), (r0, r1) = marking["station"], marking["reach"]
		for turn in marking["rolls"]:
			a = math.radians(turn)
			outward, turning = np.array([0, -math.sin(a), math.cos(a)]), np.array([0, -math.cos(a), -math.sin(a)])
			for side in marking.get("sides", (1, -1)):
				reach = inches @ outward
				on = (normal @ turning * side > 0.8) & (inches @ turning * side > 0) & (inches @ turning * side < 1.5) & (station > s0) & (station < s1) & (reach > r0) & (reach < r1)
				if not on.any():
					continue
				u = (s1 - station[on]) / (s1 - s0) if side > 0 else (station[on] - s0) / (s1 - s0)
				share = sample(drawn, u, (r1 - reach[on]) / (r1 - r0)) * marking.get("opacity", 0.9)
				here[on] = here[on] + (colour - here[on]) * share[..., None]
	return here


def handled(layout, here, inches, station):
	# a kit's flat paint in service: a faint unevenness, brown smudges where
	# hands and slings took hold, and a film of dirt streaked round and aft
	much = layout["handled"]
	uneven = (noise(inches, 2.5, 41) - 0.5 + 0.4 * (noise(inches, 0.5, 42) - 0.5)) / SPREAD
	smudge = eased(0.58, 0.85, 0.6 * noise(inches, 3.2, 43) + 0.4 * noise(inches, 0.8, 44)) * much
	low = np.clip(-inches[..., 2] / np.maximum(np.hypot(inches[..., 1], inches[..., 2]), 1e-6), 0, 1)   # 1 straight below
	flecks = eased(0.82, 0.92, noise(inches, 0.22, 45)) * eased(0.45, 0.7, noise(inches, 4.0, 46)) * much
	here = here * (1 + 0.025 * uneven)[..., None]
	for share, tone in ((smudge, (0.80, 0.77, 0.68)), (0.35 * much * low ** 2, (0.74, 0.71, 0.65)), (0.7 * flecks, (0.60, 0.53, 0.45))):
		here = here * (1 + (np.asarray(tone) - 1) * share[..., None])
	return here


def surfaced(layout, albedo):
	# Each texel's roughness and metalness (layout.surfaces), its finish told by
	# the colour its material was baked in: two finishes of one colour must
	# shine alike, or a texel's could not be told
	out, best, seen = np.zeros(albedo.shape[:-1] + (2,)), np.full(albedo.shape[:-1], np.inf), {}
	for name, srgb in layout["finishes"].items():
		sheen = layout["surfaces"][name]
		if seen.setdefault(tuple(srgb), sheen) != sheen:
			raise ValueError(f"{name}: another finish of its colour {srgb} shines otherwise")
		away = np.abs(albedo - linear(srgb)).max(-1)
		nearer = away < best
		out[nearer], best[nearer] = sheen, away[nearer]
	return out


def sewn(spec, out, inches, station, roll, off, size):
	# The ballute's cloth: its seams' doubled hems, eight down it and one round
	# it at each of `rounds` (stations), a little darker with a line of
	# stitching either side, and a soft unevenness between them
	away = np.abs(np.radians((roll + 22.5) % 45 - 22.5)) * off
	for s in spec["rounds"]:
		away = np.minimum(away, np.abs(station - s))
	hem = cover(spec["hem"] / 2 - away, size)
	stitch = cover(spec["stitch"] / 2 - np.abs(away - spec["hem"] / 2), size)
	uneven = 1 + spec["uneven"] * 2 * (noise(inches, 5.0, 51) - 0.5)
	return out * (uneven * (1 - spec["shade"] * hem) * (1 - spec["thread"] * stitch))[..., None]


def told(layout, albedo, finish):
	# Whether each texel is `finish`: within 0.02 of the colour it was baked in,
	# and as near to no other finish's
	near = lambda name: np.abs(albedo - linear(layout["finishes"][name])).max(-1)
	away = near(finish)
	out = away < 0.02
	for name, srgb in layout["finishes"].items():
		if srgb != layout["finishes"][finish]:
			out &= away < near(name)
	return out


def colour(layout, centre, albedo, where, normal, part, size, radius):
	# The atlas's linear colour, texel by texel, and its surface: (roughness,
	# metalness). The shade round its parts is the surface map's (build.py),
	# which the engine dims the sky's light by, never the colour's as well.
	# albedo: the materials' base colours; where: each texel's place (Blender's
	# axes, metres); normal: its surface's, in the same axes; part: PARTS'
	# index; size: each texel's width on the bomb (inches); radius: the case's
	# radius at a station (inches), so the case's skin is told from what stands
	# on it
	wear = layout.get("wear", {})
	sheets = weathered(layout, radius, layout["profile"][-1][0]) if "specks" in wear else None
	station, roll, off = places(where, centre)
	inches = where / INCH
	out, sheen = albedo, surfaced(layout, albedo)
	paint = linear(layout["finishes"]["paint"])
	painted = told(layout, albedo, "paint")
	# the coating: a mottle over an inch or two and a fine grain, as spread
	# as the photos measure it
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (SPREAD * math.sqrt(1.25))
	grain = (noise(inches, 0.15, 8) - 0.5) / SPREAD
	out = out * np.where(painted, 1 + wear.get("mottle", 0.03) * mottle + wear.get("grain", 0.012) * grain, 1.0)[..., None]
	# the case's skin (not its ends or what stands on it): the bands, then the
	# stencils over them
	radial = np.stack([np.zeros_like(roll), -np.sin(np.radians(roll)), np.cos(np.radians(roll))], -1)
	skin = (part == PARTS["body"]) & painted & (np.einsum("...i,...i->...", normal, radial) > 0.5) & (np.abs(off - radius(station)) < 0.1)
	# the nose face round the nose fitting, which the first band covers as well
	face = (part == PARTS["body"]) & painted & (station < 0.02) & (normal[..., 0] > 0.5)
	if face.any():
		here = out[face]
		yellow = bands(layout, np.full(here.shape[:1], 0.01), size[face])
		out[face] = here + (here * (linear(layout["yellow"]) / paint) - here) * yellow[..., None]
	if skin.any():
		at, turn, spot = station[skin], roll[skin], inches[skin]
		here, shine = out[skin], sheen[skin]
		rise = bumped(layout, spot) if "bumps" in layout else np.zeros(at.shape)
		if sheets:
			here, shine = worn(layout, sheets, here, shine, at, turn, spot, rise)
		wobble = wear.get("wobble", 0.0) * 4 * (0.7 * (noise(spot, 0.5, 33) - 0.5) + 0.3 * (noise(spot, 0.15, 34) - 0.5)) if "wobble" in wear else 0.0
		if "ring" in wear:   # white, crisp ahead over a small step, brushed out ragged behind
			front, back = wear["ring"]
			ragged = (1.0 * (noise(spot, 0.45, 35) - 0.5) + 0.8 * (noise(spot, 0.14, 41) - 0.5) - 0.05 * rise) * wear.get("ragged", 0.5)
			white = cover(at + 0.4 * wobble - front, size[skin]) * (1 - eased(-0.05, 0.05, at - back + ragged))
			here = here * (1 + (RING - 1) * white * (0.8 + 0.2 * noise(spot, 0.8, 36)))[..., None]
			here = here * (1 - 0.35 * cover(0.03 - np.abs(at + 0.4 * wobble - front), size[skin]))[..., None]
		yellow = bands(layout, at, size[skin], wobble)
		if "rubbed" in wear:   # worn through to the coat along its top
			crown = eased(35, 5, np.abs(around(turn, wear["rubbed"]))) if yellow.any() else 0.0
			yellow = yellow * (1 - 0.9 * eased(0.55, 0.75, crown * 0.5 + 0.5 * noise(spot, 0.8, 37) + 0.12 * rise * crown))
		# a band keeps what lies on the coating, in its own colour, its deepest pits rusted
		lit = here * (linear(layout["yellow"]) / paint)
		if "pits" in wear:
			lit = lit * (1 + (np.asarray(PIT) - 1) * (0.8 * eased(1.6, 2.1, -rise) * eased(0.5, 0.75, noise(spot, 1.2, 38)))[..., None])
		here = here + (lit - here) * yellow[..., None]
		ink, tint = stencils(layout, at, turn, off[skin])
		fade = 1 - wear.get("fade", 0.15) * noise(spot, 0.4, 3)
		if "pits" in wear:   # the stencil's paint missed the bumps' feet
			fade = fade * (1 - 0.8 * eased(0.55, 1.5, -rise))
		here = here + (tint - here) * (ink * fade)[..., None]
		out[skin], sheen[skin] = here, shine
	# the kits' flat paints as handled
	if "handled" in layout:
		flat = np.zeros(station.shape, bool)
		for name in ("fin", "kit", "olive", "band"):
			if name in layout["finishes"]:
				flat |= np.abs(albedo - linear(layout["finishes"][name])).max(-1) < 0.004
		flat &= ~painted
		if flat.any():
			out[flat] = handled(layout, out[flat], inches[flat], station[flat])
	# the round parts of the fin and the kits, told by the layout's own radii:
	# their joints, covers, labels and lettering
	fin = layout.get("fin", {})
	cone = fin.get("cone") or fin.get("tail", {}).get("profile") or fin.get("tube")
	for spec, profile, only in [(layout.get("tail"), cone, PARTS["fin"])] + [(g, g["profile"], None) for g in layout.get("groups", [])]:
		if not spec:
			continue
		along = np.array(profile, float)
		on = (np.einsum("...i,...i->...", normal, radial) > 0.5) & (np.abs(off - np.interp(station, along[:, 0], along[:, 1])) < 0.1) & (station > along[0, 0]) & (station < along[-1, 0])
		if only is not None:
			on &= part == only
		if on.any():
			out[on], sheen[on] = tail(layout, out[on], sheen[on], station[on], roll[on], off[on], size[on], spec)
	if "cloth" in layout:
		cloth = part == PARTS["ballute"]
		if cloth.any():
			out[cloth] = sewn(layout["cloth"], out[cloth], inches[cloth], station[cloth], roll[cloth], off[cloth], size[cloth])
	if "plates" in layout:
		out = plated(layout, out, inches, normal, station)
	# the sensor's radome: the flush disc at its dome's tip, a fine line round
	# it, and the button at the disc's centre
	sensor = layout.get("sensor")
	radome = told(layout, albedo, "sensor") if sensor else None
	if sensor and "disc" in sensor:
		dome = radome & (station < -sensor["dome"][0])
		if dome.any():
			ring, button = sensor["disc"]
			line = cover(DISC / 2 - np.abs(off[dome] - ring), size[dome])
			out[dome] = out[dome] * (1 - 0.3 * line - 0.15 * cover(button - off[dome], size[dome]))[..., None]
	# and the socket-head screw in each boss's pocket, on its back, round the
	# skirt's foot midway between the tabs: bare metal
	if sensor and "bosses" in sensor:
		bosses = sensor["bosses"]
		front, middle = -(sensor["collar"] + bosses["length"] - bosses["pocket"][1]), sensor["skirt"] + bosses["height"] / 2   # the pocket's back
		face = radome & (np.abs(station - front) < 0.03) & (normal[..., 0] > 0.5)
		if face.any():
			head = np.zeros(int(face.sum()))
			for k in range(bosses["count"]):
				a = math.radians(360 * (k + 0.5) / bosses["count"])
				away = np.hypot(inches[face][:, 1] + middle * math.sin(a), inches[face][:, 2] - middle * math.cos(a))
				head = np.maximum(head, cover(bosses["screw"] - away, size[face]))
			out[face] = out[face] + (linear(layout["finishes"]["metal"]) - out[face]) * head[..., None]
			sheen[face] = sheen[face] + (np.array(layout["surfaces"]["metal"]) - sheen[face]) * head[..., None]
	return np.clip(out, 0, 1), sheen


# the line round the radome's tip disc, inches wide: a moulding's joint
DISC = 0.04


def height(layout, where, part, painted, centre=0.0, radius=None):
	# The coating's bumps, inches proud of its mean surface: two octaves of
	# noise at the sizes and depth the close-ups measure, on the coated texels
	inches = where / INCH
	rise = bumped(layout, inches)
	wear = layout.get("wear", {})
	if "specks" in wear and radius is not None:   # rubbed and scraped places are worn level
		station, roll, _ = places(where, centre)
		sheets = weathered(layout, radius, layout["profile"][-1][0])
		rise = rise * (1 - 0.75 * np.clip(np.maximum(laid(sheets["smooth"], station, roll), laid(sheets["scrape"], station, roll)), 0, 1))
	return np.where(painted, rise * layout["bumps"]["depth"], 0.0)


# a quarter turn's odd angles, so that the bumps' two octaves share no lattice
TILT = np.array([[0.8138, 0.4698, -0.3420], [-0.5438, 0.8232, -0.1632], [0.2049, 0.3188, 0.9254]])


def bumped(layout, inches):
	# the coating's bumps in spreads (standard deviations) of their height
	bumps = layout["bumps"]
	h = (noise(inches, bumps["size"], 11) - 0.5) + bumps.get("fine", 0.4) * (noise(inches @ TILT.T, bumps["size"] * 0.4, 12) - 0.5)
	return h / (SPREAD * math.hypot(1, bumps.get("fine", 0.4)))


def normals(rise, where, covered, texel):
	# The normal map in the faces' tangent space as glTF reads it (0.5 + half
	# each component; rows from the atlas's bottom, as Blender keeps them):
	# each texel's slope of `rise` (inches) against its neighbours on its own
	# island, along the columns (the tangent) and the rows (the bitangent)
	place = where / INCH
	out = np.zeros(covered.shape + (3,))
	out[..., 2] = 1.0

	def slope(axis):
		steps = []
		for shift in (-1, 1):
			apart = np.linalg.norm(np.roll(place, shift, axis) - place, axis=-1)
			near = np.roll(covered, shift, axis) & covered & (apart < 1.5 * texel)
			steps.append((np.where(near, np.roll(rise, shift, axis), rise), np.where(near, apart, 0.0)))
		(ahead, a), (behind, b) = steps
		return np.where(a + b > 0, (ahead - behind) / np.maximum(a + b, 1e-12), 0.0)

	out[..., 0] -= slope(1)
	out[..., 1] -= slope(0)
	out /= np.linalg.norm(out, axis=-1, keepdims=True)
	out[~covered] = (0.0, 0.0, 1.0)
	return 0.5 + 0.5 * out
