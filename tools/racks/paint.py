# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The twin store rack's paint (claude/plans/air-ground.md, Model files): what
# each texel of its atlas shows and how it shines, from the bakes build.py makes (each texel's
# finish, ambient occlusion, place, normal and part) and the layout
# (facts.json layout.<kind>): the finishes' colours, the ejector units'
# placards, the lettering on the nose and the data plates, and service wear.
# Plain numpy and Pillow, so it runs and is tested outside Blender.
#
# Places are in the build's own terms, inches: x forward and y to port from
# midway between the rack's lugs, z up from the crown; and on an ejector unit
# v along its outer plate, to the right as it is faced, d down from the
# plate's top edge and p out from the plate. A placard reads as its plate is
# faced; the nose's lettering as it is read from ahead, looking down on it.
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INCH = 0.0254
DENSITY = 120   # pixels per inch a marking is drawn at before it is sampled
# the parts build.py tells apart (each object's pass index)
PARTS = {"body": 1, "brace_left": 2, "brace_right": 3, "piston_left": 4, "piston_right": 5}


def kind(table, name):
	# A kind's facts: a rack made from another (its `base`) takes the base's,
	# its own laid over them table by table, and leaves out what it sets null
	own = table[name]
	if "base" not in own:
		return own
	return over(kind(table, own["base"]), {k: v for k, v in own.items() if k != "base"})


def over(under, own):
	# One table laid over another: what both hold as tables in the same way, all
	# else its own
	out = dict(under)
	for k, v in own.items():
		if v is None:
			del out[k]
		else:
			out[k] = over(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
	return out


def finishes(layout):
	# The finishes' names in the order the build numbers them
	return sorted(k for k, v in layout["finishes"].items() if isinstance(v, list))


def linear(srgb):
	c = np.asarray(srgb, float) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def encoded(c):
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def places(where, centre):
	# each texel's x, y and z in the build's inches from its place in
	# Blender's axes (metres from the centre of gravity)
	return tuple(where[..., i] / INCH + centre[i] for i in range(3))


def plated(layout, cant, x, y, z):
	# each place's v, d and p on the ejector unit of its own side
	out, up = layout["unit"]["corner"]
	side = np.where(y > 0, 1.0, -1.0)
	across, rise = side * y - out, z - up
	return -side * x, across * math.sin(cant) - rise * math.cos(cant), across * math.cos(cant) + rise * math.sin(cant)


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
	return np.clip(distance / max(size, 1e-9) + 0.5, 0, 1)


def lettered(lines, width, height, share=0.78, weight=0.015, middle=False, fixed=False, filled=False):
	# Lettering drawn flat in a box of `width` by `height` pixels: coverage
	# 0..1. Each line fills its share of the box's height, drawn large in
	# Pillow's own font, its strokes thickened by `weight` of its size either
	# side, cropped to its ink, and no wider than the box; from its left, or
	# its middle. `fixed`: a printer's fixed pitch, every character in a cell
	# of its own, the longest line filling the box; `filled`: letters so broad
	# that each line runs the box's width
	width, height = max(2, round(width)), max(2, round(height))
	ink = Image.new("L", (width, height), 0)
	pitch = height / max(len(lines), 1)
	size = 96
	font = ImageFont.load_default(size=size)
	stroke = round(size * weight)
	if fixed:
		cell = width / max(map(len, lines))
		pen = ImageDraw.Draw(ink)
		top, foot = pen.textbbox((0, 0), "H", font=font, stroke_width=stroke)[1::2]
		broad = pen.textlength("N", font=font) + 2 * stroke
		tall = max(1, round(pitch * share * 1.3))   # the font's height over its capitals', for a comma's tail
		for i, text in enumerate(lines):
			for k, letter in enumerate(text):
				if letter == " ":
					continue
				glyph = Image.new("L", (round(broad), round((foot - top) * 1.3)), 0)
				ImageDraw.Draw(glyph).text((broad / 2, -top), letter, font=font, fill=255, stroke_width=stroke, stroke_fill=255, anchor="ma")
				glyph = glyph.resize((max(1, round(cell * 0.82)), tall), Image.LANCZOS)
				ink.paste(255, (round((k + 0.09) * cell), round((i + (1 - share) / 2) * pitch)), glyph)
		return np.asarray(ink, float) / 255
	for i, text in enumerate(lines):
		if not text.strip():
			continue
		box = ImageDraw.Draw(ink).textbbox((0, 0), text, font=font, stroke_width=stroke)
		glyphs = Image.new("L", (box[2] - box[0] + 4, box[3] - box[1] + 4), 0)
		ImageDraw.Draw(glyphs).text((2 - box[0], 2 - box[1]), text, font=font, fill=255, stroke_width=stroke, stroke_fill=255)
		glyphs = glyphs.crop(glyphs.getbbox() or (0, 0, 1, 1))
		tall = max(1, round(pitch * share))
		wide = width if filled else max(1, min(round(glyphs.width * tall / glyphs.height), width))
		glyphs = glyphs.resize((wide, tall), Image.LANCZOS)
		ink.paste(255, (round((width - wide) / 2) if middle else 0, round(i * pitch + (pitch - tall) / 2)), glyphs)
	return np.asarray(ink, float) / 255


def sample(image, u, v):
	# bilinear sample of a drawing at (u across, v down), 0..1; outside it,
	# nothing
	h, w = image.shape
	x, y = u * w - 0.5, v * h - 0.5
	inside = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
	x0, y0 = np.clip(np.floor(x).astype(int), 0, w - 1), np.clip(np.floor(y).astype(int), 0, h - 1)
	x1, y1 = np.clip(x0 + 1, 0, w - 1), np.clip(y0 + 1, 0, h - 1)
	fx, fy = np.clip(x - x0, 0, 1), np.clip(y - y0, 0, 1)
	out = (image[y0, x0] * (1 - fx) * (1 - fy) + image[y0, x1] * fx * (1 - fy) + image[y1, x0] * (1 - fx) * fy + image[y1, x1] * fx * fy)
	return np.where(inside, out, 0.0)


def softened(image, density, texel):
	# A drawing at `density` pixels an inch brought down to two pixels a texel
	# of the atlas, each the mean of what it covers, so strokes finer than a
	# texel fade evenly instead of breaking up
	share = min(1.0, 2 / (texel * density))
	if share == 1.0:
		return image
	h, w = image.shape
	small = Image.fromarray((image * 255).astype(np.uint8)).resize((max(1, round(w * share)), max(1, round(h * share))), Image.BOX)
	return np.asarray(small, float) / 255


def sector(centre, radius, start, end, steps=24):
	# A ring's sector as an outline: angles in degrees from the right, turning
	# up the plate
	turn = [math.radians(start + (end - start) * i / steps) for i in range(steps + 1)]
	(v, d), (r0, r1) = centre, radius
	return [(v + r1 * math.cos(a), d - r1 * math.sin(a)) for a in turn] + [(v + r0 * math.cos(a), d - r0 * math.sin(a)) for a in reversed(turn)]


# the stretch of an outer plate its markings are drawn over: v, then d
PANEL = ((-7.5, 7.5), (3.4, 6.2))


def panel(layout):
	# An outer plate's markings drawn whole over PANEL, as it is faced: how
	# far white covers each pixel, and how far black does under it (0..1)
	(v0, v1), (d0, d1) = PANEL
	size = round((v1 - v0) * DENSITY), round((d1 - d0) * DENSITY)
	white, black = Image.new("L", size, 0), Image.new("L", size, 0)
	pens = {"white": ImageDraw.Draw(white), "black": ImageDraw.Draw(black)}

	def fill(pen, outline, shade=255):
		pens[pen].polygon([((v - v0) * DENSITY, (d - d0) * DENSITY) for v, d in outline], fill=shade)

	def disc(pen, centre, radius, shade=255):
		(v, d) = centre
		pens[pen].ellipse(((v - radius - v0) * DENSITY, (d - radius - d0) * DENSITY, (v + radius - v0) * DENSITY, (d + radius - d0) * DENSITY), fill=shade)

	fan = layout["fan"]
	fill("white", sector(fan["centre"], fan["radius"], fan["from"], fan["to"]))
	for bar in fan["dark"]:
		fill("white", sector(fan["centre"], fan["radius"], *bar), 0)
		fill("black", sector(fan["centre"], fan["radius"], *bar))
	for placard in layout["placards"]:
		if "outline" in placard:
			fill("black", placard["outline"])
		else:
			disc("black", placard["centre"], placard["radius"])
		for mark in placard["marks"]:
			if "text" in mark:
				a, b, c, e = mark["box"]
				drawn = lettered(mark["text"], (c - a) * DENSITY, (e - b) * DENSITY, 0.74, 0.03)
				white.paste(255, (round((a - v0) * DENSITY), round((b - d0) * DENSITY)), Image.fromarray((drawn * 255).astype(np.uint8)))
			elif "arrow" in mark:   # pointing down
				a, b, c, e = mark["arrow"]
				middle, half, neck = (a + c) / 2, (c - a) / 2, e - (c - a)
				fill("white", [(middle - half * 0.62, b), (middle + half * 0.62, b), (middle + half * 0.62, neck), (c, neck), (middle, e), (a, neck), (middle - half * 0.62, neck)])
			elif "turn" in mark:   # an arrow round its centre, its head at `from`
				ring = mark["turn"]
				(v, d), (r0, r1) = ring["centre"], ring["radius"]
				fill("white", sector(ring["centre"], ring["radius"], ring["from"] + 16, ring["to"]))
				r, wide = (r0 + r1) / 2, 0.1
				at = lambda angle, radius: (v + radius * math.cos(math.radians(angle)), d - radius * math.sin(math.radians(angle)))
				fill("white", [at(ring["from"] + 18, r - wide), at(ring["from"] - 6, r), at(ring["from"] + 18, r + wide)])
			else:   # a keyhole between two white ticks, its hole dark
				v, d = mark["key"]
				for way in (-1, 1):
					fill("white", [(v - 0.035, d + way * 0.18), (v + 0.035, d + way * 0.18), (v + 0.035, d + way * 0.36), (v - 0.035, d + way * 0.36)])
				disc("white", (v, d), 0.17, 90)
				fill("white", [(v - 0.05, d - 0.15), (v + 0.05, d - 0.15), (v + 0.05, d + 0.15), (v - 0.05, d + 0.15)], 0)
	return np.asarray(white, float) / 255, np.asarray(black, float) / 255


def beside(spots, line):
	# How far each of (n, 2) places lies from an open line of points
	least = np.full(len(spots), np.inf)
	for a, b in zip(np.asarray(line[:-1], float), np.asarray(line[1:], float)):
		run = b - a
		along = np.clip((spots - a) @ run / (run @ run), 0, 1)
		least = np.minimum(least, np.linalg.norm(spots - a - along[:, None] * run, axis=1))
	return least


def edged(outline, v, d):
	# how far each place lies from an outline's nearest edge
	away = np.full(v.shape, np.inf)
	for (a, b), (c, e) in zip(outline, outline[1:] + outline[:1]):
		run = max(math.hypot(c - a, e - b), 1e-9)
		along = np.clip(((v - a) * (c - a) + (d - b) * (e - b)) / run ** 2, 0, 1)
		away = np.minimum(away, np.hypot(v - a - along * (c - a), d - b - along * (e - b)))
	return away


def colour(layout, centre, cant, finish, occlusion, where, normal, texel):
	# The atlas's linear colour and its surface (shade, roughness, metalness,
	# each 0..1), texel by texel. finish: each one's place in
	# finishes(layout), from 1 (0 where no face reaches); occlusion: ambient
	# occlusion 0..1; where: its place (Blender's axes, metres); normal: its
	# surface's; texel: the atlas's usual texel on the model, inches
	names = finishes(layout)
	table = np.stack([np.zeros(3)] + [linear(layout["finishes"][n]) for n in names])
	shine = np.stack([np.array([1.0, 0.0])] + [np.asarray(layout["surfaces"][n], float) for n in names])
	number = {n: i + 1 for i, n in enumerate(names)}
	wear, unit = layout["wear"], layout["unit"]
	x, y, z = places(where, centre)
	inches = np.stack([x, y, z], -1)
	v, d, p = plated(layout, cant, x, y, z)
	out, sheen = table[finish], shine[finish]

	def over(mask, tint, amount, surface=None):
		# lay a colour over the masked texels, by its cover there, and its
		# roughness and metalness where they are not what it lies on's
		out[mask] = out[mask] + (tint - out[mask]) * amount[..., None]
		if surface is not None:
			sheen[mask] = sheen[mask] + (np.asarray(surface, float) - sheen[mask]) * amount[..., None]

	painted = finish == number["paint"]
	bare = shine[finish][..., 1] > 0
	# the paint: a broad unevenness over inches, a mottle over one or two and
	# a fine grain; the bare metal's handling marks are broader and fainter
	broad = (noise(inches, 6.0, 2) - 0.5) / SPREAD
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (SPREAD * math.sqrt(1.25))
	grain = (noise(inches, 0.15, 8) - 0.5) / SPREAD
	out = out * np.where(bare, 1 + 0.06 * mottle, 1 + wear["mottle"] * (0.7 * broad + mottle) + wear["grain"] * grain)[..., None]
	# the outer plates' markings, on their own thin plates and, where depth
	# runs out at a distance, on the skin under them alike
	white, black = (softened(drawn, DENSITY, texel / 2) for drawn in panel(layout))
	(v0, v1), (d0, d1) = PANEL
	face = (np.abs(p) < 0.05) & (np.abs(y) > 8) & (np.isin(finish, [number["paint"], number["placard"]])) & (np.abs(normal[..., 1]) > 0.8) & (v > v0) & (v < v1) & (d > d0) & (d < d1)
	place = (v[face] - v0) / (v1 - v0), (d[face] - d0) / (d1 - d0)
	rub = 1 - 0.25 * noise(inches[face], 0.4, 3)
	over(face, linear(layout["finishes"]["placard"]), sample(black, *place), layout["surfaces"]["placard"])
	over(face, linear([222, 221, 214]), sample(white, *place) * 0.94 * rub, layout["surfaces"]["placard"])
	# the joint along each unit's top
	seam = layout["seam"]
	here = painted & (np.abs(d) < 0.05) & (np.abs(v) < seam["half"]) & (np.abs(y) > 8)
	over(here, linear([40, 41, 42]), cover(seam["wide"] / 2 - np.abs(-p[here] - seam["across"]), texel) * 0.8)
	# where the fairings' lips lie over the strongback, each side alike
	here = painted & (normal[..., 2] > 0.6) & (z > -1.6) & (np.abs(y) < 9.8) & (np.abs(x) < 19)
	if here.any():
		spots = np.stack([x[here], np.abs(y[here])], -1)
		near = np.min([beside(spots, line) for line in layout["joints"]], 0)
		over(here, linear([46, 47, 48]), cover(0.035 - near, texel) * 0.75)
	# the nose's lettering, read from ahead: its lines run to port, their tops
	# aft
	letters = layout["lettering"]
	(x0, x1), (y0, y1) = letters["x"], letters["y"]
	here = painted & (normal[..., 2] > 0.6) & (x > x0) & (x < x1) & (y > y0) & (y < y1)
	if here.any():
		drawn = softened(lettered(letters["text"], (y1 - y0) * DENSITY, (x1 - x0) * DENSITY, 0.8, 0.02, True), DENSITY, texel)
		over(here, linear(letters["colour"]), sample(drawn, (y[here] - y0) / (y1 - y0), (x[here] - x0) / (x1 - x0)) * 0.85 * (1 - 0.3 * noise(inches[here], 0.4, 3)))
	# the data plates' small lines, none of them legible in the photos
	here = finish == number["data"]
	if here.any():
		lines = (np.abs(((p[here] / 0.16) % 1) - 0.5) < 0.22) & (noise(np.stack([v[here], p[here] // 0.16, p[here] * 0], -1), 0.11, 14) > 0.45)
		over(here, linear(layout["finishes"]["placard"]), lines * 0.7)
	# dirt: over the lower faces and round what stands on them, in patches
	patches = np.clip((0.65 * noise(inches, 2.6, 21) + 0.35 * noise(inches, 0.7, 22) - 0.42) / 0.3, 0, 1)
	low = np.clip((-1.2 - z) / 3.6, 0, 1) * 0.7 + np.clip(-normal[..., 2], 0, 1) * 0.5
	dirt = wear["grime"] * np.clip(low + (1 - occlusion) * 0.9, 0, 1.2) * patches
	over(painted, linear([92, 84, 72]), dirt[painted], [0.9, 0])
	# paint chipped to its primer and the metal along the plates' and lips'
	# edges and the nose's rim, and a few scars on the open faces
	outer = painted & (np.abs(p) < 0.12) & (np.abs(y) > 8) & (np.abs(x) < 19)
	rim = np.full(x.shape, np.inf)
	plate = [(-unit["half"], 0.0)] + [tuple(q) for q in unit["plate"]] + [(unit["half"], 0.0)]
	rim[outer] = edged(plate, v[outer], d[outer])
	chip = 0.7 * noise(inches, 0.32, 31) + 0.3 * noise(inches, 0.11, 32)
	worn = np.clip((chip - 0.56 - rim * 0.55) / 0.05, 0, 1)
	tip = painted & (x > layout["ends"][0] - 4)
	worn[tip] = np.maximum(worn[tip], np.clip((chip[tip] - 0.66 + (x[tip] - layout["ends"][0]) * 0.02) / 0.05, 0, 1))
	scar = painted & ~outer
	worn[scar] = np.maximum(worn[scar], np.clip((chip[scar] - 0.79) / 0.04, 0, 1))
	over(painted, linear([186, 184, 178]), (worn * wear["chips"])[painted], [layout["surfaces"]["metal"][0], 0])
	# the shade, roughness and metalness: the engine dims the sky's light by the
	# shade, so the colour carries none
	surface = np.concatenate([occlusion[..., None], sheen], -1)
	# texels no part covers: the paint, open to the sky, so smaller mip levels
	# bleed no black into the edges
	out[finish == 0], surface[finish == 0] = linear(layout["finishes"]["paint"]), [1, *layout["surfaces"]["paint"]]
	return np.clip(out, 0, 1), np.clip(surface, 0, 1)
