# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A bomb's paint (claude/plans/air-ground.md, Model files): what each texel of
# its atlas shows, and the normal map of its coating's bumps, from the bakes
# build.py makes (the base colour, ambient occlusion, the texel's place and
# normal on the bomb and which part it is on) and the layout (facts.json
# layout.<bomb>): the coating's colour, mottle and bumps, the yellow bands, the
# stencilled nomenclature and lot number, light service wear, and on the
# proximity sensor's radome the disc at its tip and the screw heads in its
# bosses. Plain numpy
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
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INCH = 0.0254
DENSITY = 60   # pixels per inch a marking is drawn at before it is sampled
# the parts build.py tells apart (each object's pass index)
PARTS = {"body": 1, "fin": 2, "hung": 3, "collar": 4, "blade_1": 5, "blade_2": 6, "blade_3": 7, "blade_4": 8, "strut_1": 9, "strut_2": 10, "strut_3": 11, "strut_4": 12, "wing_1": 13, "wing_2": 14, "wing_3": 15, "wing_4": 16}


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


def draw(marking):
	# a marking's lettering drawn flat, upright as read, filling its box at
	# DENSITY: coverage 0..1. Each line fills its share of the box, drawn large
	# in Pillow's own font, made bold, cropped to its ink and fitted to its
	# place
	(s0, s1), (a0, a1) = marking["station"], marking["arc"]
	w, h = max(2, round((s1 - s0) * DENSITY)), max(2, round((a1 - a0) * DENSITY))
	ink = Image.new("L", (w, h), 0)
	lines = marking.get("text", [])
	rows = max(len(lines), 1)
	pitch = h / rows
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
		width = max(1, min(round(glyphs.width * height / glyphs.height), w))
		glyphs = glyphs.resize((width, height), Image.LANCZOS)
		ink.paste(255, (0, round(i * pitch + (pitch - height) / 2)), glyphs)
	return np.asarray(ink, float) / 255


def rotated(marking):
	# a marking whose lettering runs round the body (read upward), as the
	# missiles' (../missiles/paint.py): drawn across its box's height, then
	# turned a quarter so it runs up the arc, its first line forward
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


def bands(layout, station, size):
	# the yellow bands round the case: each band's coverage 0..1, edges drawn
	# within a texel
	out = np.zeros(station.shape)
	for band in layout.get("bands", []):
		s0, s1 = band["station"]
		out = np.maximum(out, np.minimum(cover(station - s0, size), cover(s1 - station, size)))
	return out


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


def colour(layout, centre, albedo, occlusion, where, normal, part, size, radius):
	# The atlas's linear colour, texel by texel. albedo: the materials' base
	# colours; occlusion: ambient occlusion 0..1; where: each texel's place
	# (Blender's axes, metres); normal: its surface's, in the same axes;
	# part: PARTS' index; size: each texel's width on the bomb (inches);
	# radius: the case's radius at a station (inches), so the case's skin is
	# told from what stands on it
	wear = layout.get("wear", {})
	station, roll, off = places(where, centre)
	inches = where / INCH
	out = albedo * (0.45 + 0.55 * occlusion[..., None])
	paint = linear(layout["finishes"]["paint"])
	painted = np.abs(albedo - paint).max(-1) < 0.02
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
		shaded = (0.45 + 0.55 * occlusion[skin])[..., None]
		yellow = bands(layout, station[skin], size[skin])
		here = out[skin]
		# a band keeps the coating's shading and mottle, in its own colour
		here = here + (here * (linear(layout["yellow"]) / paint) - here) * yellow[..., None]
		ink, tint = stencils(layout, station[skin], roll[skin], off[skin])
		fade = 1 - wear.get("fade", 0.15) * noise(inches[skin], 0.4, 3)
		here = here + (tint * shaded - here) * (ink * fade)[..., None]
		out[skin] = here
	# the sensor's radome: the flush disc at its dome's tip, a fine line round
	# it, and the button at the disc's centre
	sensor = layout.get("sensor")
	radome = np.abs(albedo - linear(layout["finishes"]["sensor"])).max(-1) < 0.02 if sensor else None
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
			metal = linear(layout["finishes"]["metal"]) * (0.45 + 0.55 * occlusion[face])[..., None]
			out[face] = out[face] + (metal - out[face]) * head[..., None]
	return np.clip(out, 0, 1)


# the line round the radome's tip disc, inches wide: a moulding's joint
DISC = 0.04


def height(layout, where, part, painted):
	# The coating's bumps, inches proud of its mean surface: two octaves of
	# noise at the sizes and depth the close-ups measure, on the coated texels
	bumps = layout["bumps"]
	inches = where / INCH
	h = (noise(inches, bumps["size"], 11) - 0.5) + bumps.get("fine", 0.4) * (noise(inches, bumps["size"] * 0.4, 12) - 0.5)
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
	out[~covered] = (0.0, 0.0, 1.0)
	return 0.5 + 0.5 * out
