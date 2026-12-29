# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The rockets' and their pods' paint (claude/plans/air-ground.md, Model files):
# what each texel of an atlas shows and how it shines, and the normal map of the
# LAU-61's thermal coating, from the bakes build.py makes (each texel's finish, ambient
# occlusion, place, normal and part) and the layout (facts.json
# layout.<kind>): the finishes' colours, the coatings' mottle, a rocket's
# coloured bands, the stencils, the lettering on a pod's plates and on its
# two bulkheads, and light service wear. Plain numpy and Pillow, so it runs
# and is tested outside Blender.
#
# Places are in the model's own terms: stations (inches aft of the rocket's
# fuze tip, or of the pod's front face), rolls (degrees from the top toward
# the right) and, for a stencil, the arc round the surface from a side's
# middle (inches, + toward the top). A stencil's lettering is upright with the
# lugs up, reading aft on the left side and forward on the right; an "aft"
# one, as a rocket carries, reads aft on both; and an "upward" one's lines run
# round the body instead, their tops toward the nose, so up the left side and
# down the right. Lettering on a bulkhead is placed by inches to the right and
# up, and reads as it is faced.
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INCH = 0.0254
DENSITY = 60   # pixels per inch a marking is drawn at before it is sampled
# the parts build.py tells apart (each object's pass index)
PARTS = {"body": 1, "seal": 2, "fin_1": 3, "fin_2": 4, "fin_3": 5, "fin_4": 6, "wing_1": 7, "wing_2": 8, "wing_3": 9, "wing_4": 10}
# how light a tube's wall stays far down it, against its mouth
DEEP = 0.1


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


def polygons(shapes, width, height):
	# Polygons drawn flat in a box of `width` by `height` pixels, their corners in
	# shares of it from its top left: coverage 0..1
	width, height = max(2, round(width)), max(2, round(height))
	ink = Image.new("L", (4 * width, 4 * height), 0)
	for corners in shapes:
		ImageDraw.Draw(ink).polygon([(4 * x * width, 4 * y * height) for x, y in corners], fill=255)
	return np.asarray(ink.resize((width, height), Image.BOX), float) / 255


def stencil(marking):
	# A stencil's drawing, as its (station, arc) box holds it: a shape as it
	# stands there; or its text, an upward one drawn across the box's height,
	# then turned a quarter so it runs up the arc, its first line forward
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	across, down = (s1 - s0) * DENSITY, (a1 - a0) * DENSITY
	if "shape" in marking:
		return polygons(marking["shape"], across, down)
	style = {"share": marking.get("height", 0.78), "weight": marking.get("weight", 0.015), "fixed": marking.get("fixed", False)}
	if marking.get("upward"):
		return np.rot90(lettered(marking["text"], down, across, **style))
	return lettered(marking["text"], across, down, **style)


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


def sides(marking, station, roll, radius):
	# each side's (u, v) for a stencil: across its box as read, and down it
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	out = []
	for side in marking.get("sides", ("left", "right")):
		if side == "left":
			arc = np.radians(((roll - 270 + 180) % 360) - 180) * radius
			u = (station - s0) / (s1 - s0)
		else:
			arc = np.radians(((90 - roll + 180) % 360) - 180) * radius
			u = (s1 - station) / (s1 - s0)
		v = (a1 - arc) / (a1 - a0)
		out.append((1 - u, 1 - v) if side == "right" and (marking.get("upward") or marking.get("aft")) else (u, v))
	return out


def lined(line, station, roll, radius, texel):
	# How far a line round a cover covers each texel: the edge of a rectangle
	# lying on the body, `half` degrees either side of each of its rolls, its
	# corners rounded; dashed, `dash` inches drawn and left by turns
	(s0, s1), high = line["station"], math.radians(line["half"]) * radius
	out = np.zeros(station.shape)
	for middle in line["roll"]:
		arc = np.radians((roll - middle + 180) % 360 - 180) * radius
		x, y = np.abs(station - (s0 + s1) / 2) - (s1 - s0) / 2 + line["corner"], np.abs(arc) - high + line["corner"]
		away = np.hypot(np.maximum(x, 0), np.maximum(y, 0)) + np.minimum(np.maximum(x, y), 0) - line["corner"]
		drawn = cover(line["width"] / 2 - np.abs(away), texel)
		if "dash" in line:
			on, off = line["dash"]
			along = np.where(y > x, station - s0, arc + high) % (on + off)
			drawn = drawn * cover(on / 2 - np.abs(along - on / 2), texel)
		out = np.maximum(out, drawn)
	return out


def beyond(along, across, corner):
	# How far outside a rectangle each texel lies, from how far it is past its
	# ends and its sides, its corners rounded: less than nothing inside it
	past = np.maximum(along, across)
	return np.where((along > -corner) & (across > -corner), np.hypot(along + corner, across + corner) - corner, past) if corner else past


# how much finer than a stencil a plate's or bulkhead's lettering is drawn
FINE = 3


def plate(items, wide, tall):
	# A plate's lettering drawn whole, `wide` by `tall` inches: its items'
	# boxes, frames and polygons in shares of it, from its forward top corner;
	# a "filled" box's lines run its whole width
	density = DENSITY * FINE
	w, h = round(wide * density), round(tall * density)
	ink = Image.new("L", (w, h), 0)
	pen = ImageDraw.Draw(ink)
	for item in items:
		if "polygon" in item:
			pen.polygon([(x * w, y * h) for x, y in item["polygon"]], fill=255)
		elif "frame" in item:
			x0, y0, x1, y1 = item["frame"]
			pen.rectangle((x0 * w, y0 * h, x1 * w, y1 * h), outline=255, width=max(1, round(0.025 * density)))
		else:
			x0, y0, x1, y1 = item["box"]
			across, down = (x1 - x0) * w, (y1 - y0) * h
			drawn = np.rot90(lettered(item["text"], down, across, 0.9)) if item.get("upward") else lettered(item["text"], across, down, filled=item.get("filled", False))
			drawn = Image.fromarray((drawn * 255).astype(np.uint8))
			ink.paste(255, (round(x0 * w), round(y0 * h)), drawn)
	return np.asarray(ink, float) / 255


def bulkhead(layout, face, across, up, texel):
	# How far a bulkhead's lettering and dots cover each texel (0..1), and how
	# far its small holes do
	ink, hole = np.zeros(across.shape), np.zeros(across.shape)
	way = 1 if face == "aft" else -1   # seen from behind, the pod's right is on the right
	for mark in layout["marks"][face]:
		(a, u), (wide, tall) = mark["place"], mark["size"]
		x, y = (across - a) * way, up - u
		if "turn" in mark:   # degrees to the left, as it is read
			lean = math.radians(mark["turn"])
			x, y = x * math.cos(lean) + y * math.sin(lean), y * math.cos(lean) - x * math.sin(lean)
		if mark.get("dot"):
			ink = np.maximum(ink, cover(wide / 2 - np.hypot(x, y), texel))
		else:
			text = mark["text"]
			drawn = lettered(text if isinstance(text, list) else [text], wide * DENSITY * FINE, tall * DENSITY * FINE, 0.95, 0.0 if face == "aft" else 0.03, True)   # the aft one's is cut into the metal
			ink = np.maximum(ink, sample(softened(drawn, DENSITY * FINE, texel), x / wide + 0.5, 0.5 - y / tall))
	for a, u in layout[face]["holes"]:
		hole = np.maximum(hole, cover(layout["fittings"]["hole"] - np.hypot(across - a, up - u), texel))
	return ink, hole


def colour(layout, centre, finish, occlusion, where, normal, part, texel):
	# The atlas's linear colour and its surface (shade, roughness, metalness,
	# each 0..1), texel by texel. finish: each one's place in
	# finishes(layout), from 1 (0 where no face reaches); occlusion: ambient
	# occlusion 0..1; where: its place (Blender's axes, metres); normal: its
	# surface's; part: PARTS' index; texel: the atlas's usual texel on the
	# model, inches
	names = finishes(layout)
	table = np.stack([np.zeros(3)] + [linear(layout["finishes"][n]) for n in names])
	shine = np.stack([np.array([1.0, 0.0])] + [np.asarray(layout["surfaces"][n], float) for n in names])
	number = {n: i + 1 for i, n in enumerate(names)}
	wear = layout.get("wear", {})
	station, roll, off = places(where, centre)
	inches = where / INCH
	across, up = -inches[..., 1], inches[..., 2]
	out, sheen = table[finish], shine[finish]

	def over(mask, tint, amount, surface=None):
		# lay a colour over the masked texels, by its cover there, and its
		# roughness and metalness where they are not what it lies on's
		out[mask] = out[mask] + (tint - out[mask]) * amount[..., None]
		if surface is not None:
			sheen[mask] = sheen[mask] + (np.asarray(surface, float) - sheen[mask]) * amount[..., None]

	# the rocket's coloured bands: the warhead's yellow behind its fuze, the
	# motor's brown near its head
	for name, key, tint in (("paint", "yellow", "yellowed"), ("white", "band", "brown")):
		if key in layout:
			here = finish == number[name]
			s0, s1 = layout[key]
			over(here, linear(layout[tint]), np.minimum(cover(station[here] - s0, texel), cover(s1 - station[here], texel)))
	# the coatings: a mottle over an inch or two and a fine grain; the bare
	# metal's handling marks are broader and fainter
	matte = shine[finish][..., 1] == 0
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (SPREAD * math.sqrt(1.25))
	grain = (noise(inches, 0.15, 8) - 0.5) / SPREAD
	out = out * np.where(matte, 1 + wear.get("mottle", 0.03) * mottle + wear.get("grain", 0.012) * grain, 1 + 0.05 * mottle)[..., None]
	# the aft bulkhead's bare metal, specked with dirt in patches
	if "pale" in number:
		here = finish == number["pale"]
		# two layers turned against each other, so neither's lattice shows
		turned = inches[here] @ np.array([[1, 0, 0], [0, 0.8, -0.6], [0, 0.6, 0.8]])
		specks = np.clip((0.5 * noise(inches[here], 0.09, 31) + 0.5 * noise(turned, 0.11, 33) - 0.6) / 0.12, 0, 1) * np.clip((noise(turned, 1.4, 32) - 0.3) / 0.4, 0, 1)
		over(here, np.zeros(3), wear.get("speckle", 0.0) * specks, [0.9, 0])
	# a tube's wall sees less of the sky the deeper it lies: the share of the
	# mouth's own that a cylinder's wall sees through its end. In the paint, as
	# the sun's light needs it too, the engine casting no store's own shadow
	if "bore" in number:
		here = finish == number["bore"]
		deep = np.clip(np.minimum(station[here] - layout["faces"]["front"], layout["faces"]["aft"] - station[here]), 0, None) / layout["tubes"]["bore"]
		out[here] = out[here] * (DEEP + (1 - DEEP) * ((deep ** 2 + 2) / np.sqrt(deep ** 2 + 4) - deep))[..., None]
		occlusion = np.where(here, 1.0, occlusion)
	# the stencils on the body's skin
	radial = np.stack([np.zeros_like(roll), -np.sin(np.radians(roll)), np.cos(np.radians(roll))], -1)
	facing = np.einsum("...i,...i->...", normal, radial) > 0.5
	coated = np.isin(finish, [number[n] for n in ("paint", "white", "fuze", "groove", "section", "chrome") if n in number])
	skin = (part == PARTS["body"]) & coated & facing
	if "ring" in layout:   # the pod's own skin, not what stands on it
		size = layout["ring"]["radius"] + layout["ring"].get("step", 0.2)
		skin &= np.abs(off - size) < 0.05
	fade = 1 - wear.get("fade", 0.15) * noise(inches, 0.4, 3)
	# the lines round the covers in a guidance section's skin, or a pod's panel
	for line in layout.get("lines", []):
		here = skin & (finish == number[line.get("finish", "section")])
		over(here, linear(line["colour"]), lined(line, station[here], roll[here], off[here], texel))
	for marking in layout.get("stencils", []):
		s0, s1 = marking["station"]
		here = skin & (station > s0) & (station < s1)
		if not here.any():
			continue
		drawn = softened(stencil(marking), DENSITY, texel)
		for u, v in sides(marking, station[here], roll[here], off[here]):
			over(here, linear(marking["colour"]), sample(drawn, u, v) * 0.92 * fade[here])
	black = linear([34, 33, 32])
	# the pod's plates: the sealer brushed round each, dark on the coating;
	# their own lettering on their rust-stained faces; and under each, on the
	# skin, its colour, so where depth runs out at a distance the two agree. One
	# on the pod's right reads forward, any other aft
	for spot in layout.get("plates", []):
		(s0, s1), (r0, r1) = spot["station"], spot["roll"]
		turned = roll - 360 * (roll > (r0 + r1) / 2 + 180)   # one across the top line runs from under 0
		aside = beyond(np.maximum(s0 - station, station - s1), np.radians(np.maximum(r0 - turned, turned - r1)) * size, spot.get("corner", 0.0))
		under = skin & (aside < 0)
		over(under, linear(layout["finishes"]["decal"]), np.ones(int(under.sum())), layout["surfaces"]["decal"])
		rim = skin & (aside >= 0) & (aside < 0.7)
		out[rim] = out[rim] * (1 - wear.get("seal", 0.35) * np.clip((0.25 + 0.5 * noise(inches[rim], 0.35, 23) - aside[rim]) / 0.15, 0, 1))[..., None]
		here = (aside < 0) & (finish == number["decal"]) & facing
		if here.any():
			drawn = softened(plate(layout["lettering"][spot["name"]], s1 - s0, math.radians(r1 - r0) * size), DENSITY * FINE, texel / 3)
			rust = noise(inches[here], 0.9, 21) * 0.7 + noise(inches[here], 0.3, 22) * 0.3
			if "stain" in layout:
				over(here, linear(layout["stain"]), wear.get("stain", 0.7) * np.clip((rust - 0.48) / 0.3, 0, 1), [0.9, 0])
			along, down = (station[here] - s0) / (s1 - s0), (r1 - turned[here]) / (r1 - r0)
			over(here, black, sample(drawn, *((1 - along, 1 - down) if 0 < (r0 + r1) / 2 < 180 else (along, down))) * 0.9)
	# the bulkheads' lettering and holes
	for face, name, way in (("front", "dark", 1), ("aft", "pale", -1)):
		if "marks" not in layout:
			break
		level = np.abs(station - layout["faces"][face]) < 0.09
		here = level & (normal[..., 0] * way > 0.7) & np.isin(finish, [number[n] for n in (name, "arm", "label", "red") if n in number])
		if not here.any():
			continue
		ink, hole = bulkhead(layout, face, across[here], up[here], texel)
		over(here, linear(layout["inks"][face]), ink * 0.9)
		over(here, linear([10, 10, 10]), hole, [0.9, 0])
	# the maker's tag, lettered along its length
	if "tag" in layout:
		corners = np.array(layout["tag"]["corners"], float)
		start, end = (corners[2] + corners[3]) / 2, (corners[0] + corners[1]) / 2   # read upward, from its lower end
		length, wide = np.linalg.norm(end - start), np.linalg.norm(corners[1] - corners[0])
		along = (end - start) / length
		top = np.array([-along[1], along[0]])
		flat = np.stack([across - start[0], up - start[1]], -1)
		u, v = flat @ along / length, 0.5 - flat @ top / wide
		here = (np.abs(station - layout["faces"]["aft"]) < 0.09) & (finish == number["metal"]) & (normal[..., 0] < -0.7) & (u > 0) & (u < 1) & (v > 0) & (v < 1)
		drawn = lettered([layout["marks"]["tag"]], length * 0.9 * DENSITY * FINE, wide * DENSITY * FINE, 0.6)
		over(here, black, sample(softened(drawn, DENSITY * FINE, texel), (u[here] - 0.05) / 0.9, v[here]) * 0.9)
	# the foil's three small holes at its edge, on every third land
	if "seal" in layout:
		foil = layout["seal"]
		here = (finish == number["foil"]) & (normal[..., 0] < -0.3)
		away = np.min([np.hypot(across[here] - foil["ring"] * math.sin(t), up[here] - foil["ring"] * math.cos(t)) for t in (math.radians(layout["mouth"]["roll"] + 120 * k) for k in range(3))], axis=0)
		over(here, linear([16, 16, 16]), cover(foil["holes"] - away, texel), [0.9, 0])
	# the shade, roughness and metalness: the engine dims the sky's light by the
	# shade, so the colour carries none
	surface = np.concatenate([occlusion[..., None], sheen], -1)
	# texels no part covers: the coat, open to the sky, so smaller mip levels
	# bleed no black into the edges
	out[finish == 0], surface[finish == 0] = linear(layout["finishes"]["paint"]), [1, *layout["surfaces"]["paint"]]
	return np.clip(out, 0, 1), np.clip(surface, 0, 1)


def height(layout, where, painted):
	# The coating's bumps, inches proud of its mean surface: two octaves of
	# noise at the size and depth the close-ups measure, on the coated texels
	bumps = layout["bumps"]
	inches = where / INCH
	h = (noise(inches, bumps["size"], 11) - 0.5) + 0.4 * (noise(inches, bumps["size"] * 0.4, 12) - 0.5)
	return np.where(painted, h * bumps["depth"] / SPREAD, 0.0)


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
	return 0.5 + 0.5 * out
