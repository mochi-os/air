# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A missile's paint (claude/plans/air-fa18c.md #9): what each texel of its
# atlas shows, from the bakes build.py makes (the base colour, ambient
# occlusion, the texel's place on the missile and which part it is on) and the
# layout's markings (facts.json layout.<missile>.markings): the section joints
# and their screws, the stencils, placards and symbols, the access covers and
# ports, and light service wear (layout.wear): each section's own shade, a
# mottle and a fine grain in the paint, grime, handling smudges round the
# lifting points, scuffs, worn edges on the wings and fins, faded stencils. Plain numpy and Pillow, so it runs and is
# tested outside Blender.
#
# Places are in the missile's own terms: stations (inches aft of the nose),
# rolls (degrees from the top toward the missile's right) and, for markings,
# the arc round the surface from a side's middle (inches, + toward the top).
# A marking given for the left side is painted on the right too, mirrored: its
# lettering upright with the lugs up on both sides, reading aft on the left and
# forward on the right, as the photos show it.
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INCH = 0.0254
DENSITY = 60   # pixels per inch a marking is drawn at before it is sampled
BROKEN = set("ABCDGOPQRS034689")   # the characters a stencil's bridges cross
# the parts build.py tells apart (each object's pass index)
PARTS = {"body": 1, "fin": 2, "fittings": 3, "metal": 4}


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


def shade(index, seed=0.31):
	# a section's own shade, -1..1, the same each build: the golden ratio's
	# steps keep neighbours apart
	return ((index * 0.6180339887 + seed) % 1) * 2 - 1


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


def spread(covered, margin):
	# Which texel each of an atlas takes its bakes from: its own where a face
	# reaches, for `margin` texels round an island the nearest of the island's,
	# and further out none (-1). Blender lays its own margin part by part, over
	# the faces of the parts baked before
	size = len(covered)
	source = np.where(covered, np.arange(size * size).reshape(size, size), -1)
	for _ in range(margin):
		wide = np.pad(source, 1, constant_values=-1)
		for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
			source = np.where(source < 0, wide[1 + dy : 1 + dy + size, 1 + dx : 1 + dx + size], source)
	return source


def onward(where, covered, source):
	# Each texel's place (`where`), and round an island (spread()'s source) the
	# place the skin would have had there, run straight on by the island's last
	# step: a joint's line or a band's edge lying where the atlas cuts the skin
	# is then painted whole on both sides of the cut
	size, out = len(covered), where.copy()
	out[source < 0] = 0
	y, x = np.nonzero((source >= 0) & ~covered)
	at = np.divmod(source[y, x], size)
	out[y, x] = where[at]
	for step, back in ((y - at[0], (at[0] - np.sign(y - at[0]), at[1])), (x - at[1], (at[0], at[1] - np.sign(x - at[1])))):
		inside = tuple(np.clip(b, 0, size - 1) for b in back)
		on = covered[inside] & (step != 0)
		out[y[on], x[on]] += (where[at] - where[inside])[on] * np.abs(step[on, None])
	return out


def changes(layout):
	# Where the body's paint changes along it, as build.py gives each ring its
	# paint: (station, the finish ahead of it, the finish behind)
	end = layout["radome"]["end"] if "radome" in layout else -math.inf
	at = lambda s: "radome" if s <= end else next((paint for a, b, paint in layout.get("bands", []) if a <= s <= b), "paint")
	ends = {s for a, b, _ in layout.get("bands", []) for s in (a, b)} | ({end} if "radome" in layout else set())
	first, last = max(layout["profile"][0][0], layout.get("dome", -math.inf)), layout["profile"][-1][0]
	sides = [(s, at(s - 1e-3), at(s + 1e-3)) for s in sorted(ends) if first < s < last]
	return [change for change in sides if change[1] != change[2]]


def edged(layout, centre, values, looks, where, part, size):
	# The body's finishes shared out where one ends along it (changes()): a
	# texel (`size` inches along the body) an edge crosses takes of each
	# finish's look (its colour, or its roughness and metalness) the share of it
	# that finish covers. As baked it wears the one its middle lies on, so an
	# edge stood up to a texel off itself from one piece of the atlas to the next
	ends = changes(layout)
	if not ends:
		return values
	station, _, _ = places(where, centre)
	here = np.zeros(station.shape, bool)
	for s, _, _ in ends:
		here |= np.abs(station - s) < size / 2
	here &= part == PARTS["body"]
	near, far, out = station[here] - size / 2, station[here] + size / 2, values.copy()
	out[here] = 0
	for start, end, finish in zip([-math.inf] + [s for s, _, _ in ends], [s for s, _, _ in ends] + [math.inf], [ends[0][1]] + [behind for _, _, behind in ends]):
		out[here] += (np.clip(np.minimum(far, end) - np.maximum(near, start), 0, None) / size)[:, None] * np.asarray(looks[finish], float)
	return out


def band(distance, width, size):
	# the share of a texel (`size` inches across) a line `width` wide covers,
	# its middle `distance` from the texel's: lines thinner than a texel fade
	# rather than break into dots
	half = width / 2
	low = np.maximum(distance - size / 2, -half)
	high = np.minimum(distance + size / 2, half)
	return np.clip((high - low) / np.maximum(size, 1e-9), 0, 1)


def draw(marking):
	# a marking drawn flat, upright as read, filling its box at DENSITY:
	# coverage 0..1 of its ink, and of its fill where it is a label
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	w, h = max(2, round((s1 - s0) * DENSITY)), max(2, round((a1 - a0) * DENSITY))
	kind = marking.get("kind", "text")
	ink = Image.new("L", (w, h), 0)
	fill = Image.new("L", (w, h), 0)
	d = ImageDraw.Draw(ink)
	if kind in ("label", "box"):
		if kind == "label":
			ImageDraw.Draw(fill).rectangle((0, 0, w - 1, h - 1), fill=255)
		line = round(marking.get("line", 0.04) * DENSITY)
		if line:
			d.rectangle((0, 0, w - 1, h - 1), outline=255, width=line)
	if kind in ("disc", "port"):
		d.ellipse((0, 0, w - 1, h - 1), fill=255)
		if kind == "port":
			ring = max(1, round(0.05 * DENSITY))
			d.ellipse((ring, ring, w - 1 - ring, h - 1 - ring), fill=96)
	if kind == "centre":
		# the centre of gravity's symbol: a ring, its upper left and lower right quarters filled
		d.pieslice((0, 0, w - 1, h - 1), 180, 270, fill=255)
		d.pieslice((0, 0, w - 1, h - 1), 0, 90, fill=255)
		d.ellipse((0, 0, w - 1, h - 1), outline=255, width=max(1, round(0.04 * DENSITY)))
	lines = marking.get("text", [])
	if lines:
		# each line fills its share of the box: drawn large in Pillow's own
		# font, made bold, cropped to its ink and fitted to its place
		inset = round(marking.get("inset", 0.0) * DENSITY)
		rows = len(lines)
		pitch = (h - 2 * inset) / rows
		for i, text in enumerate(lines):
			if not text.strip():
				continue
			size = 96
			font = ImageFont.load_default(size=size)
			box = d.textbbox((0, 0), text, font=font, stroke_width=round(size * marking.get("weight", 0.06)))
			apart = marking.get("spacing", 0.0) * size   # `spacing` of the letters' size more between each two
			glyphs = Image.new("L", (box[2] - box[0] + 4 + round(apart * (len(text) - 1)), box[3] - box[1] + 4), 0)
			for k, piece in enumerate(text if apart else [text]):
				ImageDraw.Draw(glyphs).text((2 - box[0] + (d.textlength(text[:k], font=font) if k else 0) + k * apart, 2 - box[1]), piece, font=font, fill=255,
					stroke_width=round(size * marking.get("weight", 0.06)), stroke_fill=255)
			if marking.get("stencil"):
				# sprayed through a stencil: its bridges, `stencil` of the letters'
				# size wide, leave a break down the middle of each closed letter
				bridge = marking["stencil"] * size / 2
				for k, character in enumerate(text):
					if character in BROKEN:
						ends = [d.textlength(text[:k + n], font=font) + 2 - box[0] for n in (0, 1)]
						middle = sum(ends) / 2 + k * apart
						ImageDraw.Draw(glyphs).rectangle((round(middle - bridge), 0, round(middle + bridge), glyphs.height), fill=0)
			glyphs = glyphs.crop(glyphs.getbbox() or (0, 0, 1, 1))
			height = max(1, round(pitch * marking.get("height", 0.78)))
			width = round(glyphs.width * height / glyphs.height)
			if marking.get("stretch"):
				width = w - 2 * inset
			width = max(1, min(width, w - 2 * inset))
			glyphs = glyphs.resize((width, height), Image.LANCZOS)
			x = inset + (0 if marking.get("align", "left") == "left" else (w - 2 * inset - width) // 2)
			y = round(inset + i * pitch + (pitch - height) / 2)
			ink.paste(255, (x, y), glyphs)
	return np.asarray(ink, float) / 255, np.asarray(fill, float) / 255


def rotated(marking):
	# a marking whose lettering runs round the body (read upward, or downward
	# where it says so too): drawn across its box's height, then turned a
	# quarter so it runs up the arc, or down it
	if not marking.get("upward") and not marking.get("inverted"):
		return draw(marking)
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	if marking.get("inverted"):   # upright with the lugs down, as crews read it on a stand
		return tuple(np.rot90(image, 2) for image in draw(marking))
	turned = dict(marking, station=[0, a1 - a0], arc=[0, s1 - s0], upward=False)
	ink, fill = draw(turned)
	way = -1 if marking.get("downward") else 1
	return np.rot90(ink, way), np.rot90(fill, way)


def averaged(image, texel):
	# a marking's drawing with each place the average over a texel's width
	# (inches) round it, and the margin of pixels that adds on every side
	margin = max(0, round((texel * DENSITY - 1) / 2))
	wide = 2 * margin + 1
	for axis in (0, 1) if margin else ():
		total = np.cumsum(np.pad(image, [(wide, wide - 1) if k == axis else (0, 0) for k in (0, 1)]), axis)
		image = (np.take(total, range(wide, total.shape[axis]), axis) - np.take(total, range(total.shape[axis] - wide), axis)) / wide
	return image, margin


def sample(image, u, v, texel=0.0):
	# bilinear sample of a marking's drawing at (u across, v down), 0..1;
	# outside it, nothing. Over a texel's width (inches) where one is given: a
	# line finer than a texel then fades rather than break into dashes, and a
	# letter's edges are smooth
	h, w = image.shape
	x, y = u * w - 0.5, v * h - 0.5
	inside = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
	if texel:
		image, margin = averaged(image, texel)
		x, y = x + margin, y + margin
		h, w = image.shape
		inside = (x >= -0.5) & (x <= w - 0.5) & (y >= -0.5) & (y <= h - 0.5)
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


def markings(layout, station, roll, radius, size):
	# the body's markings over the texels on its skin: (darkening ink 0..1,
	# its colour, a label's fill 0..1, its colour). Seams and screws are ink
	# too, darker or lighter by their kind
	n = station.shape
	ink = np.zeros(n)
	ink_colour = np.zeros(n + (3,))
	fill = np.zeros(n)
	fill_colour = np.zeros(n + (3,))
	m = layout.get("markings", {})
	black = linear(m.get("ink", [30, 30, 32]))

	def lay(cover, colour, into, tint):
		# a coat over what is there, by its coverage
		into[...] = into + cover * (1 - into)
		tint[...] = tint + (colour - tint) * cover[..., None]

	for seam in m.get("seams", []):
		lay(band(station - seam, m.get("seam", 0.035), size) * 0.75, black, ink, ink_colour)
	for row in m.get("screws", []):
		pitch = 360 / row["count"]
		turn = np.radians(((roll - row.get("phase", 0) + pitch / 2) % pitch) - pitch / 2) * radius
		d = np.hypot(station - row["station"], turn)
		r = row.get("radius", 0.11)
		lay(np.clip((r - d) / np.maximum(size, 0.02) + 0.5, 0, 1) * 0.6, black, ink, ink_colour)
		if "head" in row:   # a head of its own colour inside its dark rim
			lay(np.clip((0.75 * r - d) / np.maximum(size, 0.02) + 0.5, 0, 1) * 0.9, linear(row["head"]), ink, ink_colour)
	for ring in m.get("windows", []):
		pitch = 360 / ring["count"]
		turn = np.radians(((roll - ring.get("phase", 0) + pitch / 2) % pitch) - pitch / 2) * radius
		d = np.hypot(station - ring["station"], turn)
		lay(np.clip((ring["radius"] - d) / np.maximum(size, 0.02) + 0.5, 0, 1) * 0.85, linear(ring.get("colour", [20, 22, 26])), ink, ink_colour)
	texel = float(np.median(size)) if m.get("smooth") and np.size(size) else 0.0
	for marking in m.get("stencils", []):
		drawn, filled = rotated(marking)
		colour = linear(marking.get("colour", m.get("ink", [30, 30, 32])))
		label = linear(marking.get("fill", [225, 226, 222]))
		opacity = marking.get("opacity", 0.9)
		for u, v in sides(marking, station, roll, radius):
			if filled.any():
				lay(sample(filled, u, v, texel), label, fill, fill_colour)
			lay(sample(drawn, u, v, texel) * opacity, colour, ink, ink_colour)
	return ink, ink_colour, fill, fill_colour


# the ways a plate's marking can stand, in Blender's axes: along the missile, or out from it
UP = {"forward": (1, 0, 0), "aft": (-1, 0, 0)}


def plates(layout, centre, inches, normal, part, size=0.0):
	# The markings on flat faces off the body's skin (layout.markings.plates):
	# for each, the texels it covers, its ink and colour, a label's fill and
	# colour. `on` names the part (fins, or the fittings), `rolls` where it
	# stands round the body, `station` and `across` its box. One on the
	# fittings is seen from outside, `across` inches to the roll's clockwise
	# side, its lettering's top `up`; one on a fin is seen square to the fin,
	# `across` its distance off the axis, its top at the tip, on both faces.
	# `turn` tilts one about its box's middle: degrees its lettering climbs
	# away from the axis as it runs aft, so that it lies along a swept edge on
	# either face
	black = layout.get("markings", {}).get("ink", [30, 30, 32])
	texel = float(np.median(size)) if layout.get("markings", {}).get("smooth") else 0.0
	for marking in layout.get("markings", {}).get("plates", []):
		(s0, s1), (a0, a1) = marking["station"], marking["across"]
		fin = marking["on"] == "fins"
		for roll in marking["rolls"]:
			a = math.radians(roll)
			radial, clockwise = np.array((0, -math.sin(a), math.cos(a))), np.array((0, -math.cos(a), -math.sin(a)))
			for face in ((1, -1) if fin else (1,)):
				facing = clockwise * face if fin else radial
				up = radial if fin else np.array(UP[marking.get("up", "forward")], float)
				right = np.cross(up, facing)
				along = abs(right[0]) > 0.5   # its lettering runs along the missile
				wide, tall = (s1 - s0, a1 - a0) if along else (a1 - a0, s1 - s0)
				middle = np.array((centre - (s0 + s1) / 2, 0, 0)) + (radial if fin else clockwise) * (a0 + a1) / 2
				here = (part == PARTS["fin" if fin else "fittings"]) & (inches @ radial > 0) & (normal @ facing > 0.8)
				if fin:
					here &= np.abs(inches @ clockwise) < 1
				if not here.any():
					continue
				d = inches[here] - middle
				across, above = d @ right, d @ up
				if marking.get("turn"):
					t = math.radians(marking["turn"]) * (1 if right[0] < 0 else -1)
					across, above = across * math.cos(t) + above * math.sin(t), above * math.cos(t) - across * math.sin(t)
				u, v = across / wide + 0.5, 0.5 - above / tall
				ink, fill = draw(dict(marking, station=[0, wide], arc=[0, tall]))
				yield (here, sample(ink, u, v, texel) * marking.get("opacity", 0.9), linear(marking.get("colour", black)),
					sample(fill, u, v, texel), linear(marking.get("fill", [225, 226, 222])))


def edges(outline, station, span):
	# a fin's planform outline (station, span off the axis) from its root's
	# leading corner round to its root's trailing one: each texel's distance
	# (inches) to its leading edge and tip, the edges the air and the handling
	# wear; the root, against the body, is left out
	pts = np.asarray(outline, float)
	last = max(i for i, (_, r) in enumerate(pts) if r >= 0.95 * pts[:, 1].max())   # the tip's trailing corner
	exposed = list(zip(pts[: last], pts[1 : last + 1]))
	best = np.full(station.shape, np.inf)
	for (s0, r0), (s1, r1) in exposed:
		ds, dr = s1 - s0, r1 - r0
		t = np.clip(((station - s0) * ds + (span - r0) * dr) / max(ds * ds + dr * dr, 1e-12), 0, 1)
		best = np.minimum(best, np.hypot(station - (s0 + t * ds), span - (r0 + t * dr)))
	return best


def worn(layout, station, off, inches, part):
	# How far each texel of the wings and fins is worn toward the bare metal
	# under its paint, 0..1: at their leading edges and tips, in patches
	wear = layout.get("wear", {})
	distance = np.full(station.shape, np.inf)
	for kind in ("canards", "wings", "fins"):
		spec = layout.get(kind)
		if spec:
			distance = np.minimum(distance, edges(spec["outline"], station, off))
	out = np.clip(1 - distance / wear.get("edge", 0.3), 0, 1) * np.clip((noise(inches, 0.25, 5) - 0.35) / 0.3, 0, 1)
	return out * (part == PARTS["fin"]) * wear.get("edges", 0.5)


def surface(layout, centre, finish, occlusion, where, part):
	# The atlas's surface map, 0..1, as glTF packs it: the ambient occlusion in
	# red, the roughness in green, the metalness in blue. finish: each texel's
	# (roughness, metalness) before any wear, its material's of layout.surface
	# finishes. The paint's own unevenness stirs its roughness by layout.surface
	# mottle, and the worn edges show the metal under it, layout.surface bare
	given = layout["surface"]
	station, _, off = places(where, centre)
	inches = where / INCH
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (SPREAD * math.sqrt(1.25))
	rough = finish[..., 0] + given.get("mottle", 0.03) * mottle
	metal = finish[..., 1]
	share = worn(layout, station, off, inches, part)
	bare = given.get("bare", [0.45, 0.9])
	return np.clip(np.stack([occlusion, rough + (bare[0] - rough) * share, metal + (bare[1] - metal) * share], -1), 0, 1)


def colour(layout, centre, albedo, occlusion, where, normal, part, size):
	# The atlas's linear colour, texel by texel. albedo: the materials' base
	# colours; occlusion: ambient occlusion 0..1; where: each texel's place
	# (Blender's axes, metres); normal: its surface's, in the same axes;
	# part: PARTS' index; size: each texel's width on the missile (inches)
	wear = layout.get("wear", {})
	station, roll, off = places(where, centre)
	inches = where / INCH
	out = albedo * (0.45 + 0.55 * occlusion[..., None])
	body = part == PARTS["body"]
	# the paint itself: each section a shade of its own (built and painted
	# apart), a mottle over half an inch to a few inches and a fine grain,
	# each as spread as the photos measure it
	seams = sorted(layout.get("markings", {}).get("seams", []))
	tone = 1 + wear.get("sections", 0.04) * shade(np.searchsorted(seams, station)) * body
	mottle = (noise(inches, 1.5, 1) - 0.5 + 0.5 * (noise(inches, 0.6, 7) - 0.5)) / (SPREAD * math.sqrt(1.25))
	grain = (noise(inches, 0.15, 8) - 0.5) / SPREAD
	out = out * (tone * (1 + wear.get("mottle", 0.03) * mottle + wear.get("grain", 0.012) * grain))[..., None]
	# grime: deeper by the section joints and round the fittings on top,
	# where hands and the launcher are
	near = np.zeros(station.shape)
	for seam in layout.get("markings", {}).get("seams", []):
		near = np.maximum(near, np.clip(1 - np.abs(station - seam) / 0.8, 0, 1))
	lugs = layout.get("lugs", [])
	top = np.clip(1 - np.abs(((roll + 180) % 360) - 180) / 50, 0, 1)
	for lug in lugs:
		near = np.maximum(near, top * np.clip(1 - np.abs(station - lug) / 4.0, 0, 1))
	grime = wear.get("seams", 0.08) * near * noise(inches, 0.6, 2)
	# handling smudges: faint darker patches round the lifting points
	# (layout.markings' LIFT HERE stencils), where the crews' hands go
	for marking in layout.get("markings", {}).get("stencils", []):
		if "LIFT HERE" not in " ".join(marking.get("text", [])):
			continue
		(s0, s1), (a0, a1) = marking["station"], marking["arc"]
		for u, v in sides(marking, station, roll, off):
			d = np.hypot((u - 0.5) * (s1 - s0), (v - 0.5) * (a1 - a0))
			patch = np.clip((noise(inches, 0.8, 6) - 0.45) / 0.2, 0, 1)
			grime = grime + wear.get("smudges", 0.06) * np.clip(1 - d / 3.0, 0, 1) * patch * body
	out = out * np.clip(1 - grime, 0.6, 1.2)[..., None]
	# the markings on the body's skin (not its ends): ink over a label's fill over the paint
	radial = np.stack([np.zeros_like(roll), -np.sin(np.radians(roll)), np.cos(np.radians(roll))], -1)
	skin = body & (np.einsum("...i,...i->...", normal, radial) > 0.5)
	if skin.any():
		ink, ink_colour, fill, fill_colour = markings(layout, station[skin], roll[skin], off[skin], size[skin])
		fade = 1 - wear.get("fade", 0.2) * noise(inches[skin], 0.4, 3)
		shaded = (0.45 + 0.55 * occlusion[skin])[..., None]
		painted = out[skin]
		painted = painted + (fill_colour * shaded - painted) * fill[..., None]
		painted = painted + (ink_colour * shaded - painted) * (ink * fade)[..., None]
		out[skin] = painted
	for here, ink, ink_colour, fill, fill_colour in plates(layout, centre, inches, normal, part, size):
		shaded = (0.45 + 0.55 * occlusion[here])[:, None]
		painted = out[here]
		painted = painted + (fill_colour * shaded - painted) * fill[:, None]
		out[here] = painted + (ink_colour * shaded - painted) * ink[:, None]
	# scuffs: short light streaks along the body, where hands and slings
	# rub, more on its lower half
	streak = noise(inches * np.array([0.12, 1, 1]), 0.5, 4)
	lower = np.clip(0.4 + 0.6 * (np.abs(((roll + 180) % 360) - 180) / 180), 0, 1)
	scuff = np.clip((streak - 0.78) / 0.12, 0, 1) * lower * body * wear.get("scuffs", 0.06)
	out = out * (1 + scuff)[..., None]
	# the wings and fins: paint worn at their leading edges and tips, toward
	# the bare metal under it, in patches
	fins = part == PARTS["fin"]
	if fins.any():
		share = worn(layout, station, off, inches, part)
		bare = linear(wear.get("bare", [150, 152, 156])) * (0.45 + 0.55 * occlusion[..., None])
		out = out + (bare - out) * share[..., None]
	return np.clip(out, 0, 1)
