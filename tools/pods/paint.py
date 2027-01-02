# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Litening pod's paint (claude/plans/air-ground.md, Model files): what each
# texel of its atlas shows and how it shines, from the bakes build.py makes
# (each texel's finish, ambient occlusion, place, normal and part) and the
# layout (facts.json): the finishes' colours, the coat's mottle, the panels'
# seams and flush screws, the warnings and plates' lettering, and the marks on
# the turret. Each texel is worked out by itself, so the build paints the
# atlas a band at a time. Plain numpy and Pillow, so it runs and is tested
# outside Blender.
#
# Places are in the layout's own terms: stations (inches aft of the nose's
# tip) and rolls (degrees up from the middle of one side: on the body the side
# the cooling duct is on, on the nose section the pod's right). Lettering is
# upright with the lugs up and reads aft on the pod's left and forward on its
# right, whichever side the duct is on.
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INCH = 0.0254
DENSITY = 160   # pixels per inch a marking is drawn at before it is sampled
RADIUS = 8.0   # the round skin's, inches: rolls and arcs along it
# the parts build.py tells apart (each object's pass index)
PARTS = {"body": 1, "nose": 2, "ball": 3, "pylon": 4}
# a seam's usual width, inches
SEAM = 0.05
# a label's own shine: roughness, metalness
LABEL = (0.5, 0.0)


def plain(entry):
	# An entry of the facts with its sources stripped, at every depth: each {"value": ...}
	# its value, each other table its keys' plain values, less the notes
	if isinstance(entry, dict):
		if "value" in entry:
			return entry["value"]
		return {k: plain(v) for k, v in entry.items() if k not in ("about", "source", "where")}
	return entry


def worn(layout, kind):
	# The layout as one kind of pod wears it: its own coat's finishes, lettering and
	# labels (layout.coats) in place of the others'
	own = layout.get("coats", {}).get(kind, {})
	return {**{k: {**v, **own[k]} if k in own else v for k, v in layout.items() if k != "coats"}, **{k: v for k, v in own.items() if k not in layout}}


def finishes(layout):
	# The finishes' names in the order the build numbers them
	return sorted(k for k, v in layout["finishes"].items() if isinstance(v, list))


def linear(srgb):
	c = np.asarray(srgb, float) / 255
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def encoded(c):
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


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


def places(where, centre):
	# each texel's station, inches to the right and inches up, from its place
	# in Blender's axes (metres: x forward, y port, z up)
	return centre - where[..., 0] / INCH, -where[..., 1] / INCH, where[..., 2] / INCH


def turn(up, middle):
	# how far a roll lies past another, -180 to 180
	return (up - middle + 180) % 360 - 180


def boxed(box, station, up):
	# how far each place lies inside a box of stations and rolls (inches, + in),
	# across and round, and its half sizes
	s0, s1, u0, u1 = box
	across, round_ = (s1 - s0) / 2, math.radians((u1 - u0) / 2) * RADIUS
	return np.abs(station - (s0 + s1) / 2), np.abs(np.radians(turn(up, (u0 + u1) / 2)) * RADIUS), across, round_


def seam(spec, station, up):
	# how far each place lies from a seam's middle, inches: a box's outline
	# with rounded corners, a ring round the pod or a line along it
	if "box" in spec:
		box = spec["box"]
		if spec.get("side") == "left":   # given up from the left
			box = [*box[:2], 180 - box[3], 180 - box[2]]
		x, y, across, round_ = boxed(box, station, up)
		corner = min(spec["round"], across, round_)
		x, y = x - across + corner, y - round_ + corner
		return np.abs(np.hypot(np.maximum(x, 0), np.maximum(y, 0)) + np.minimum(np.maximum(x, y), 0) - corner)
	if "ring" in spec:
		away = np.abs(station - spec["ring"])
		off = np.abs(turn(up, 0))
		out = (off < spec["beyond"]) if "beyond" in spec else (off > spec["within"]) if "within" in spec else False
		return np.where(out, 1e3, away)
	s0, s1, middle = spec["line"]
	return np.hypot(np.radians(turn(up, middle)) * RADIUS, np.maximum(np.maximum(s0 - station, station - s1), 0))


# Lettering, drawn flat at DENSITY


def written(text, tall, wide, bold=0.0):
	# one line's ink, its capitals `tall` pixels high, no wider than `wide`
	font = ImageFont.load_default(size=96)
	stroke = round(96 * bold)
	pen = ImageDraw.Draw(Image.new("L", (1, 1)))
	top, foot = pen.textbbox((0, 0), "H", font=font, stroke_width=stroke)[1::2]
	low = pen.textbbox((0, 0), "Hg,", font=font, stroke_width=stroke)[3]
	length = pen.textlength(text, font=font) + 2 * stroke
	ink = Image.new("L", (max(1, math.ceil(length)), low - top), 0)
	ImageDraw.Draw(ink).text((stroke, -top), text, font=font, fill=255, stroke_width=stroke, stroke_fill=255)
	scale = tall / (foot - top)
	return ink.resize((max(1, round(min(length * scale, wide))), max(1, round(ink.height * scale))), Image.LANCZOS)


def triangle(pen, x, y, size, mark):
	# a warning triangle `size` pixels high about its middle, its sign cut out
	half = size * 0.56
	pen.polygon([(x, y - size / 2), (x + half, y + size / 2), (x - half, y + size / 2)], fill=255)
	if mark == "antenna":
		pen.line([(x, y - size * 0.05), (x, y + size * 0.4)], fill=0, width=max(1, round(size * 0.06)))
		for r in (0.1, 0.18):
			pen.arc((x - size * r, y - size * (0.08 + r), x + size * r, y - size * (0.08 - r)), 200, 340, fill=0, width=max(1, round(size * 0.04)))
	else:
		pen.line([(x, y - size * 0.18), (x, y + size * 0.2)], fill=0, width=max(1, round(size * 0.1)))
		pen.ellipse((x - size * 0.05, y + size * 0.28, x + size * 0.05, y + size * 0.38), fill=0)


def stencil(marking):
	# a marking's ink as it is read, 0..1: plain lines from its left, or a
	# framed warning, its sign and title over its lines
	s0, s1, u0, u1 = marking["box"]
	wide, tall = round((s1 - s0) * DENSITY), round(math.radians(u1 - u0) * RADIUS * DENSITY)
	ink = Image.new("L", (wide, tall), 0)
	pen = ImageDraw.Draw(ink)
	lines, top, left, right = marking["text"], 0.0, 0, wide
	if marking.get("frame"):
		line = round(0.03 * DENSITY)
		pen.rectangle((0, 0, wide - 1, tall - 1), outline=255, width=line)
		top = marking["head"] * tall
		pen.line([(0, top), (wide, top)], fill=255, width=line)
		title = written(marking["title"], top * 0.56, wide * 0.72, 0.03)
		capital, gap = top * 0.56, top * 0.35
		start = (wide - title.width - gap - capital * 1.2) / 2
		triangle(pen, start + capital * 0.6, top / 2, top * 0.72, "triangle")
		ink.paste(255, (round(start + capital * 1.2 + gap), round((top - capital) / 2)), title)
		left, right = 0.05 * wide, 0.96 * wide
		if marking["sign"] == "antenna":
			triangle(pen, wide * 0.12, (top + tall) / 2, (tall - top) * 0.62, "antenna")
			left = wide * 0.24
			pen.line([(left - wide * 0.02, top), (left - wide * 0.02, tall)], fill=255, width=line)
		elif marking.get("burst"):
			x, y, r = wide * 0.12, tall * marking["burst"], wide * 0.05
			for k in range(16):
				a = 2 * math.pi * k / 16
				pen.line([(x, y), (x + r * (1 if k % 2 else 0.6) * math.cos(a), y + r * (1 if k % 2 else 0.6) * math.sin(a))], fill=255, width=max(1, line // 2))
			left = wide * 0.2
	pitch = (tall - top) / (len(lines) + (0.4 if marking.get("frame") else 0))
	share = 0.6 if marking.get("large") else 0.66 if marking.get("frame") else 0.72
	for i, text in enumerate(lines):
		if not text:
			continue
		drawn = written(text, pitch * share, right - left, 0.03 if marking.get("large") else 0.01)
		x = (wide - drawn.width) / 2 if marking.get("large") else left
		y = top + pitch * (i + (0.2 if marking.get("frame") else 0)) + pitch * (1 - share) / 2
		ink.paste(255, (round(x), round(y)), drawn)
	return np.asarray(ink, float) / 255


def label(marking):
	# A label that carries its own colours, as it is read: its linear colour by its
	# cover, then its cover (h, w, 4). Its layers lie one over another, places in
	# inches right and down from its top left corner: a `band` [left, top, right,
	# foot]; a `polygon`, filled or (`width`) as its outline; a warning `triangle`
	# [x, y, size] with its sign cut out; a laser's `burst` [x, y, radius]; or a line
	# of `text` in the box `at` [left, top, right, foot], from its left or (`middle`)
	# in its middle
	s0, s1, u0, u1 = marking["box"]
	wide, tall = round((s1 - s0) * DENSITY), round(math.radians(u1 - u0) * RADIUS * DENSITY)
	out = np.zeros((tall, wide, 4))

	def lay(image, tint):
		ink = np.asarray(image, float)[..., None] / 255
		out[:] = out * (1 - ink) + np.append(linear(tint), 1) * ink
	if "ground" in marking:
		sheet = Image.new("L", (wide, tall), 0)
		ImageDraw.Draw(sheet).rounded_rectangle((0, 0, wide - 1, tall - 1), radius=marking["round"] * DENSITY, fill=255)
		lay(sheet, marking["ground"])
	for layer in marking["layers"]:
		sheet = Image.new("L", (wide, tall), 0)
		pen, scaled = ImageDraw.Draw(sheet), lambda values: [v * DENSITY for v in values]
		if "band" in layer:
			pen.rectangle(scaled(layer["band"]), fill=255)
		elif "polygon" in layer:
			corners = [tuple(scaled(p)) for p in layer["polygon"]]
			if "width" in layer:
				pen.line([*corners, *corners[:2]], fill=255, width=round(layer["width"] * DENSITY), joint="curve")
			else:
				pen.polygon(corners, fill=255)
		elif "triangle" in layer:
			triangle(pen, *scaled(layer["triangle"]), "triangle")
		elif "burst" in layer:
			x, y, r = scaled(layer["burst"])
			for k in range(24):
				a, reach = 2 * math.pi * k / 24, r * (1 if k % 2 else 0.68)
				pen.line([(x, y), (x + reach * math.cos(a), y + reach * math.sin(a))], fill=255, width=max(1, round(r * 0.07)))
			pen.ellipse((x - r * 0.3, y - r * 0.3, x + r * 0.3, y + r * 0.3), fill=255)
		else:
			left, top, right, foot = scaled(layer["at"])
			drawn = written(layer["text"], foot - top, right - left, layer.get("bold", 0.01))
			sheet.paste(drawn, (round(left + ((right - left) - drawn.width) / 2 if layer.get("middle") else left), round(top)))
		lay(sheet, layer["tint"])
	return out


def shrunk(image, texel):
	# A label brought down to two pixels a texel of the atlas, as softened() does a drawing
	share = min(1.0, 2 / (texel * DENSITY))
	h, w = image.shape[:2]
	size = max(1, round(w * share)), max(1, round(h * share))
	return np.stack([np.asarray(Image.fromarray(image[..., k].astype(np.float32)).resize(size, Image.BOX), float) for k in range(4)], -1)


def reading(box, station, up, way):
	# Which places a marking's box holds, and where each lies on the marking as it
	# is read: across and down it, 0..1. way: the side its rolls start from, as colour()
	s0, s1, u0, u1 = box
	x, y, across, round_ = boxed(box, station, up)
	here = (x < across) & (y < round_)
	middle = (u0 + u1) / 2
	near = math.cos(math.radians(middle)) > 0   # on the side its rolls start from
	rightward = near == (way == 1)
	u = (s1 - station[here]) / (s1 - s0) if rightward else (station[here] - s0) / (s1 - s0)
	v = 0.5 - turn(up[here], middle) / (u1 - u0) * (1 if near else -1)
	return here, u, v


def curved(text, height):
	# lettering that runs round a circle, laid out straight: its ink, and how
	# many inches high that is, its capitals `height` of them from the top
	ink = written(text, round(height * DENSITY), 1e6, 0.03)
	return np.asarray(ink, float) / 255, ink.height / DENSITY


def arrow(spec, x, y, texel):
	# an arrow pointing in at the middle of the plane x and y lie in
	bearing, tail, head, tip, shaft, wide = spec
	a = math.radians(bearing)
	out, aside = x * math.cos(a) + y * math.sin(a), np.abs(y * math.cos(a) - x * math.sin(a))
	lean = math.atan2(wide / 2, head - tip)
	point = np.minimum(head - out, (out - tip) * math.sin(lean) - aside * math.cos(lean))
	return cover(np.maximum(point, np.minimum(np.minimum(tail - out, out - head), shaft / 2 - aside)), texel)


def turret(layout, station, right, up):
	# places on the ball in the frame of its line of sight, stowed: inches
	# ahead, to the right and up from its middle
	ball = layout["ball"]
	a = math.radians(ball["stow"])
	ahead = ball["centre"] - station
	return np.stack([ahead * math.cos(a) - up * math.sin(a), right, ahead * math.sin(a) + up * math.cos(a)], -1)


def screws(rolls, plane, off):
	# round a circle about the line of sight
	return [(plane, off * math.cos(math.radians(r)), off * math.sin(math.radians(r))) for r in rolls]


def marked(layout, place, texel):
	# The turret's marks: how dark each place's seams are, how far its screws
	# cover it, and the lettering's ink
	cap = layout["cap"]
	ball = layout["ball"]
	dark = np.maximum(*(cover(SEAM / 2 - np.abs(place[..., 0] * way - cap["seam"]), texel) for way in (1, -1))) * 0.55
	head, ink = np.zeros(dark.shape), np.zeros(dark.shape)
	off = math.sqrt(ball["radius"] ** 2 - cap["screws"] ** 2)
	spots = screws(cap["around"], cap["screws"], off) + screws(cap["around"], -cap["screws"], off)
	for name in ("infrared", "laser"):
		window = layout[name]
		a, u = math.radians(window["across"]), math.radians(window["up"])
		axis = np.array([math.cos(u) * math.cos(a), math.cos(u) * math.sin(a), math.sin(u)])
		right, high = np.array([-math.sin(a), math.cos(a), 0]), np.array([-math.sin(u) * math.cos(a), -math.sin(u) * math.sin(a), math.cos(u)])
		x, y, near = place @ right, place @ high, place @ axis > 0
		away = np.hypot(x, y)
		# its cover's seam: round, but for a straight side toward the other window
		bearing, off = window["side"]
		past = x * math.cos(math.radians(bearing)) + y * math.sin(math.radians(bearing)) - off
		dark = np.maximum(dark, near * cover(SEAM / 2 - np.abs(np.maximum(away - window["seam"], past)), texel) * 0.45)
		for r in window["around"]:
			out = math.sqrt(ball["radius"] ** 2 - window["screws"] ** 2)
			spots.append(tuple(axis * out + right * window["screws"] * math.cos(math.radians(r)) + high * window["screws"] * math.sin(math.radians(r))))
		if name == "laser":
			spec = layout["aperture"]
			bearing = np.degrees(np.arctan2(y, x))
			for text, begins, ends in spec["words"]:
				drawn, tall = curved(text, spec["height"])
				ink = np.maximum(ink, near * sample(softened(drawn, DENSITY, texel), turn(bearing, begins) / (ends - begins), (away - spec["radius"] + spec["height"] / 2) / tall))
			ink = np.maximum(ink, near * arrow(spec["arrow"], x, y, texel))
	for spot in spots:
		head = np.maximum(head, cover(cap["size"] - np.linalg.norm(place - np.array(spot), axis=-1), texel))
	return dark, head, ink


def fastened(away, size, texel):
	# a flush screw's head seen from its middle outward: its ring's shadow and
	# its socket, each a share of black
	return np.maximum(cover(SEAM * 0.45 - np.abs(away - size), texel) * 0.7, cover(size * 0.42 - away, texel) * 0.75)


def coated(layout, finish, occlusion, inches, normal):
	# The finishes' own colours and shine, texel by texel, the coat's mottle
	# and grain over them and the dust and drips under what is painted and in
	# its corners. inches: each texel's place
	names = finishes(layout)
	table = np.stack([np.zeros(3)] + [linear(layout["finishes"][n]) for n in names])
	shine = np.stack([np.array([1.0, 0.0])] + [np.asarray(layout["surfaces"][n], float) for n in names])
	wear = layout["wear"]
	# the coat's mottle, over an inch or two, and its grain; bare metal's
	# handling marks are broader and stronger
	matte = shine[finish][..., 1] < 0.3
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (SPREAD * math.sqrt(1.25))
	grain = (noise(inches, 0.12, 8) - 0.5) / SPREAD
	out = table[finish] * np.where(matte, 1 + wear["mottle"] * mottle + wear["grain"] * grain, 1 + 0.06 * mottle)[..., None]
	painted = np.isin(finish, [names.index(n) + 1 for n in ("paint", "jet")])
	low = np.clip(-normal[..., 2], 0, 1)
	streak = noise(inches * np.array([0.25, 1, 1]), 0.7, 5)
	dirt = wear["dirt"] * (low * np.clip(streak * 2 - 0.7, 0, 1) + np.clip(0.6 - occlusion, 0, 0.6)) * painted
	return out + (linear([58, 56, 52]) - out) * dirt[..., None], shine[finish]


def finished(layout, finish, occlusion, out, sheen, bare):
	# The atlas's colour and its surface: the shade, roughness and metalness.
	# The engine dims the sky's light by the shade, so the colour carries none.
	# Texels no part covers take a coat, open to the sky, so smaller mip levels
	# bleed no black into the edges
	surface = np.concatenate([occlusion[..., None], sheen], -1)
	out[finish == 0], surface[finish == 0] = linear(layout["finishes"][bare]), [1, *layout["surfaces"][bare]]
	return np.clip(out, 0, 1), np.clip(surface, 0, 1)


def pylon(layout, finish, occlusion, where, normal, texel, lines, spots):
	# The cheek pylon's atlas, as colour() gives the pod's: the jet's grey, its
	# joints and panels (lines: each a run of places, metres) and their screws
	# (spots)
	inches = where / INCH
	out, sheen = coated(layout, finish, occlusion, inches, normal)
	skin = finish == finishes(layout).index("jet") + 1
	dark = np.zeros(finish.shape)
	for line in lines:
		for a, b in zip(line[:-1] / INCH, line[1:] / INCH):
			near = skin & (np.abs(inches - (a + b) / 2) < np.abs(b - a) / 2 + 0.2).all(-1)
			if near.any():
				p, way = inches[near] - a, b - a
				along = np.clip(p @ way / max(way @ way, 1e-12), 0, 1)
				dark[near] = np.maximum(dark[near], cover(SEAM / 2 - np.linalg.norm(p - along[:, None] * way, axis=-1), texel) * 0.55)
	size = layout["screws"]["size"]
	for spot in np.reshape(spots, (-1, 3)) / INCH:
		near = skin & (np.abs(inches - spot) < size + 0.1).all(-1)
		if near.any():
			dark[near] = np.maximum(dark[near], fastened(np.linalg.norm(inches[near] - spot, axis=-1), size, texel) * 0.7)
	out += (linear([16, 16, 17]) - out) * dark[..., None]
	return finished(layout, finish, occlusion, out, sheen, "jet")


def colour(layout, hand, centre, finish, occlusion, where, normal, part, texel):
	# The atlas's linear colour and its surface (shade, roughness, metalness,
	# each 0..1), texel by texel. hand: the side the duct is on (-1 left, 1
	# right); finish: each one's place in finishes(layout), from 1 (0 where no
	# face reaches); occlusion: ambient occlusion 0..1; where: its place
	# (Blender's axes, metres); normal: its surface's; part: PARTS' index;
	# texel: the atlas's usual texel on the model, inches
	wear = layout["wear"]
	station, right, up = places(where, centre)
	inches = where / INCH
	out, sheen = coated(layout, finish, occlusion, inches, normal)

	def over(mask, tint, amount, surface=None):
		# lay a colour over the masked texels, by its cover there, and its
		# roughness and metalness where they are not what it lies on's
		out[mask] = out[mask] + (tint - out[mask]) * amount[..., None]
		if surface is not None:
			sheen[mask] = sheen[mask] + (np.asarray(surface, float) - sheen[mask]) * amount[..., None]

	painted = finish == finishes(layout).index("paint") + 1
	black, ink = linear([16, 16, 17]), linear(layout["ink"])
	fade = 1 - wear["fade"] * noise(inches, 0.4, 3)
	silver, pale = linear([150, 150, 148]), linear([214, 210, 196])
	facing = (normal[..., 1] * -right + normal[..., 2] * up) / np.maximum(np.hypot(right, up), 1e-6)
	for name, way in (("body", hand), ("nose", 1)):
		skin = painted & (part == PARTS[name]) & (facing > 0.5)
		if not skin.any():
			continue
		s, r = station[skin], np.degrees(np.arctan2(up[skin], way * right[skin]))
		dark, line = np.zeros(s.shape), np.zeros(s.shape)
		for spec in layout["seams"][name]:
			dark = np.maximum(dark, cover(spec.get("wide", SEAM) / 2 - seam(spec, s, r), texel) * spec["depth"])
		if name == "body":
			for s0, s1, u0, u1 in layout["bars"]:
				x, y, across, round_ = boxed((s0, s1, u0, u1), s, r)
				line = np.maximum(line, np.minimum(cover(across - x, texel), cover(round_ - y, texel)))
			for shape in layout["stencils"]["shapes"]:
				line = np.maximum(line, filled(shape["polygon"], s, r, texel))
		else:   # the drain holes behind the turret
			for at, roll in layout["screws"]["pockets"]:
				y = np.radians(turn(r, roll)) * RADIUS
				dark = np.maximum(dark, cover(0.2 - np.hypot(s - at, y - np.clip(y, -0.12, 0.12)), texel) * 0.85)
		for marking in layout["stencils"][name]:
			here, u, v = reading(marking["box"], s, r, way)
			if here.any():
				line[here] = np.maximum(line[here], sample(softened(stencil(marking), DENSITY, texel), u, v))
		out[skin] = out[skin] + (black - out[skin]) * dark[..., None]
		over(skin, ink, line * 0.9 * fade[skin])
		for marking in layout.get("labels", {}).get(name, ()):   # what carries its own colours
			if "polygon" in marking:
				over(skin, linear(marking["tint"]), filled(marking["polygon"], s, r, texel) * 0.9 * fade[skin])
				continue
			here, u, v = reading(marking["box"], s, r, way)
			if here.any():
				spots = np.zeros(skin.shape, bool)
				spots[skin] = here
				drawn = shrunk(label(marking), texel)
				*tint, share = (sample(drawn[..., k], u, v) for k in range(4))
				over(spots, np.stack(tint, -1) / np.maximum(share, 1e-6)[..., None], share, LABEL)
		size = layout["screws"]["size"]
		for at, roll, *kind in layout["screws"][name]:
			away = np.hypot(s - at, np.radians(turn(r, roll)) * RADIUS)
			here = away < size + 0.1
			if not here.any():
				continue
			spots = np.zeros(skin.shape, bool)
			spots[skin] = here
			if kind == ["pale"]:
				over(spots, pale, cover(size - away[here], texel), layout["surfaces"]["cream"])
			else:
				over(spots, silver, cover(size - away[here], texel) * 0.35, [0.5, 0.3])
			over(spots, black, fastened(away[here], size, texel))
	# the turret's seams, screws and lettering
	ball = painted & (part == PARTS["ball"])
	if ball.any():
		place = turret(layout, station[ball], right[ball], up[ball])
		dark, head, line = marked(layout, place, texel)
		over(ball, black, dark)
		over(ball, silver, head * 0.6, [0.5, 0.3])
		over(ball, ink, line * 0.9)
	# the connectors, sockets and screws of the end plate
	end = painted & (normal[..., 0] < -0.9) & (part == PARTS["body"])
	if end.any():
		for y, z in layout["end"]["screws"]:
			away = np.hypot(up[end] - y, right[end] * hand - z)
			over(end, pale, cover(0.18 - away, texel), layout["surfaces"]["cream"])
			over(end, black, fastened(away, 0.18, texel))
	return finished(layout, finish, occlusion, out, sheen, "paint")


def filled(corners, station, up, texel):
	# how far each place lies inside a shape given by its corners' stations and
	# rolls
	middle = corners[0][1]
	x, y = station, np.radians(turn(up, middle)) * RADIUS
	points = [(s, math.radians(u - middle) * RADIUS) for s, u in corners]
	inside, away = np.zeros(x.shape, bool), np.full(x.shape, np.inf)
	for (a, b), (c, d) in zip(points, points[1:] + points[:1]):
		crosses = (b > y) != (d > y)
		inside ^= crosses & (x < a + (y - b) / (d - b if d != b else 1) * (c - a))
		t = np.clip(((x - a) * (c - a) + (y - b) * (d - b)) / max((c - a) ** 2 + (d - b) ** 2, 1e-12), 0, 1)
		away = np.minimum(away, np.hypot(x - a - t * (c - a), y - b - t * (d - b)))
	return cover(np.where(inside, away, -away), texel)
