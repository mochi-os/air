# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The stores' paint (claude/plans/air-fa18c.md #9; layout.stores.paint),
# texel by texel in plain numpy, as the missiles' paint is: the airframe's
# lower grey under the baked shading, each part a shade of its own, the
# mottle and grain the missiles' paint is calibrated to (good but not perfect
# condition), and the joints and filler cap the photos show, with grime along
# the joints. build.py bakes what it reads and saves what it returns.
import importlib.util
import json
import math
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("missile_paint", HERE.parent / "missiles" / "paint.py")
missile = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(missile)
INCH = 0.0254


def along(where, frame):
	# A texel's place on its part: inches aft of the part's nose along its
	# axis, its turn about the axis in degrees from the part's up toward its
	# right, and its distance from the axis in inches (frame: nose, axis and
	# up as unit vectors, Blender's axes: x forward, y left, z up)
	d = where - np.asarray(frame["nose"])
	axis, up = np.asarray(frame["axis"], float), np.asarray(frame["up"], float)
	right = np.cross(up, axis)
	station = d @ axis / INCH
	across = d - np.outer(d @ axis, axis).reshape(d.shape)
	turn = np.degrees(np.arctan2(across @ right, across @ up))
	return station, turn, np.linalg.norm(across, axis=-1) / INCH


def sheeted(sheet, where, nose):
	# What a pylon's side wears, off a photo of a real one (layout.<kind>
	# sheet): the paint's share of the clean paint's light at each place, red,
	# green and blue. sheet: its `image` (255 is twice the clean paint's
	# light), `corner`, the inches [aft of the pylon's nose, above it] its top
	# left stands at, and `texel`, its pixels' size in inches. Both sides, the
	# edges and the bottom take what the side shows at their place
	image = sheet["image"]
	d = (where - np.asarray(nose)) / INCH
	across = np.clip((-d[..., 0] - sheet["corner"][0]) / sheet["texel"] - 0.5, 0, image.shape[1] - 1.001)
	down = np.clip((sheet["corner"][1] - d[..., 2]) / sheet["texel"] - 0.5, 0, image.shape[0] - 1.001)
	i, k = across.astype(int), down.astype(int)
	u, v = (across - i)[..., None], (down - k)[..., None]
	return ((image[k, i] * (1 - u) + image[k, i + 1] * u) * (1 - v) + (image[k + 1, i] * (1 - u) + image[k + 1, i + 1] * u) * v) * 2 / 255


def faced(sheet, where, frame):
	# What the outboard face of a wingtip rail wears, as sheeted() has it for a
	# pylon's side: inches aft of its nose along its axis, and as standing on
	# the jet above that axis (the rail lies on its side, its up inboard)
	d = (where - np.asarray(frame["nose"])) / INCH
	axis, up = np.asarray(frame["axis"], float), np.asarray(frame["up"], float)
	over = np.cross(up, axis)
	over = over * math.copysign(1, over[2])
	flat = np.stack([-(d @ axis), np.zeros(d.shape[:-1]), d @ over], -1) * INCH
	return sheeted(sheet, flat, np.zeros(3))


def unrolled(sheet, station, turn):
	# What a round part wears, off photos of a real one, as sheeted() has it
	# for a flat one: on a sheet of its skin unrolled (`round`), inches aft of
	# its nose across (along()), and down it once round from its belly over
	# its left side, its top and its right side, closing on itself
	image = sheet["image"]
	h = image.shape[0]
	across = np.clip(station / sheet["texel"] - 0.5, 0, image.shape[1] - 1.001)
	down = (turn + 180) / 360 * h - 0.5
	i, k = across.astype(int), np.floor(down).astype(int)
	u, v = (across - i)[..., None], (down - k)[..., None]
	above, below = image[k % h], image[(k + 1) % h]
	at = lambda row: np.take_along_axis(row, i[..., None, None], -2)[..., 0, :] * (1 - u) + np.take_along_axis(row, i[..., None, None] + 1, -2)[..., 0, :] * u
	return (at(above) * (1 - v) + at(below) * v) * 2 / 255


def lit(colour, share):
	# An sRGB colour, 0..1, at `share` of its light
	light = np.where(colour <= 0.04045, colour / 12.92, ((np.maximum(colour, 0) + 0.055) / 1.055) ** 2.4) * share
	return np.where(light <= 0.0031308, light * 12.92, 1.055 * np.maximum(light, 0) ** (1 / 2.4) - 0.055)


GROUND = 0.1    # the share of the occlusion the paint keeps, as the dirt lodged in corners
DEEP = 0.55     # an opening whose occlusion is under this is painted darker too: the engine draws no shadow of the jet on itself, and the sun lit a well's back as it does the skin
FLOOR = 0.3     # what the paint keeps at the back of the deepest


def depth(occlusion):
	# What the paint itself keeps of the ambient occlusion, a factor: the
	# surface map carries the rest, which shades the sky's light alone
	return (1 - GROUND * (1 - occlusion)) * np.clip(FLOOR + (1 - FLOOR) * occlusion / DEEP, 0, 1)


def colour(layout, grey, occlusion, where, part, frames, size):
	# The stores' atlas, sRGB 0..1. grey: the paint's sRGB colour (3);
	# occlusion: ambient occlusion 0..1; where: each texel's place (metres,
	# Blender's axes); part: the index of the part it lies on in frames, from
	# 1 (0: no part); frames: per part its kind ("tank", "pylon", ...) and
	# axis frame (along); size: each texel's width (inches)
	wear = layout.get("wear", {})
	inches = where / INCH
	shading = depth(occlusion)[..., None]
	out = np.asarray(grey, float) * shading
	# a part painted a colour of its own along its body (layout.<kind> body):
	# between its light ends (light: inches aft of its nose) and within
	# `inboard` inches of its axis toward its up (the wingtip LAU-7, dark,
	# beside its light cap, cone and adapter)
	# With `even`, the whole part, its body and its light ends, takes none of
	# the paint's mottle or grain
	even = np.zeros(part.shape)
	for index, frame in enumerate(frames, start=1):
		spec = layout.get(frame["kind"], {})
		mine = part == index
		if "body" not in spec or not mine.any():
			continue
		station, turn, radius = along(where[mine], frame)
		body = (station > spec["light"][0]) & (station < spec["light"][1]) & (radius * np.cos(np.radians(turn)) < spec["inboard"])
		cells = np.flatnonzero(mine.ravel())[body]
		flat = out.reshape(-1, 3)
		flat[cells] = np.asarray(spec["body"], float) / 255 * shading.reshape(-1, 1)[cells]
		if spec.get("even"):
			even[mine] = 1.0
	tone = 1 + wear.get("parts", 0.04) * missile.shade(part)
	# each scale of the noise as strong as the missiles' calibration where the
	# atlas resolves it, fading out as its features shrink to a texel (the
	# grain's 0.15 in, under the stores' half-inch texels, would only speckle)
	resolved = lambda scale: np.clip(scale / size - 1, 0, 1)
	mottle = (resolved(1.5) * (missile.noise(inches, 1.5, 11) - 0.5) + 0.5 * resolved(0.6) * (missile.noise(inches, 0.6, 17) - 0.5)) / (missile.SPREAD * math.sqrt(1.25))
	grain = resolved(0.15) * (missile.noise(inches, 0.15, 18) - 0.5) / missile.SPREAD
	out = out * (tone * (1 + (1 - even) * (wear.get("mottle", 0.03) * mottle + wear.get("grain", 0.012) * grain)))[..., None]
	# what the photos show on each kind of part (layout.<kind>): its sheet,
	# and a tank's filler cap, a coloured lid in a ring, and its nose
	line = layout.get("line", {"width": 0.06, "depth": 0.45})
	ink = np.zeros(part.shape)
	for index, frame in enumerate(frames, start=1):
		mine = part == index
		spec = layout.get(frame["kind"], {})
		if not mine.any() or not spec:
			continue
		station, turn, radius = along(where[mine], frame)
		if "sheet" in spec:
			share = unrolled(spec["sheet"], station, turn) if spec["sheet"].get("round") else sheeted(spec["sheet"], where[mine], frame["nose"])
			out[mine] = lit(out[mine], share)
		if "face" in spec:
			# off its photo on the half of it turned outboard, in place of the
			# body's plain colour there
			outboard = radius * np.cos(np.radians(turn)) < -spec["face"]["from"]
			worn = lit(np.asarray(grey, float) * shading[mine], faced(spec["face"], where[mine], frame))
			out[mine] = np.where(outboard[..., None], worn, out[mine])
		cap = spec.get("cap")
		if cap:
			# the distance on the skin from the cap's middle, along the axis
			# and round it: the lid in its colour, a ring round it
			d = np.hypot(station - cap["station"], np.radians((turn - cap["turn"] + 180) % 360 - 180) * radius)
			lid = np.clip((cap["diameter"] / 2 - d) / size[mine] + 0.5, 0, 1)
			ink[mine] = missile.band(d - cap["ring"] / 2, line["width"], size[mine])
			out[mine] = out[mine] + (np.asarray(cap["colour"]) / 255 * shading[mine] - out[mine]) * lid[..., None]
		nose = spec.get("nose", {}).get(frame.get("name"))
		if nose:
			# off its own photo, unrolled as the sheet: red how much of a texel
			# its black holds, green how much its cap's bare stuff
			shares = unrolled(nose["sheet"], station, turn) / 2
			for channel, tone in ((0, nose.get("colour")), (1, nose["tip"])):
				if tone:
					out[mine] = out[mine] + (np.asarray(tone) / 255 * shading[mine] - out[mine]) * shares[..., channel, None]
	out = out * (1 - line["depth"] * ink)[..., None]
	return np.clip(out, 0, 1)


# Whole-atlas steps (bleed(), soften(), texel_size()) run a band of rows at a
# time: a texel's result reads rows no further than the step's reach, so a
# band read with that many rows more each side gives its own rows exactly as
# the whole atlas would, and a 4096 atlas's step peaks at a band's memory
BAND = 256


def bands(height, reach, rows=None):
	# Per band of `rows` rows (BAND) of an atlas `height` rows high: the rows
	# it owns (start, stop) and the rows it reads (low, high), `reach` more
	# each side within the atlas
	rows = rows or BAND
	for start in range(0, height, rows):
		stop = min(start + rows, height)
		yield start, stop, max(0, start - reach), min(height, stop + reach)


def bleed(colour, covered, passes=8):
	# Each island's paint carried out into the atlas's texels no part covers,
	# a texel a pass, each taking the mean of its neighbours already painted.
	# The stores bake with no margin, so an island's edge texels stood beside
	# the grey gutter, which the texture's filtering and its smaller mipmap
	# levels blend into the edge: a dark wingtip rail, its faces a few
	# texels wide, would take a light rim, lighter the further off it is
	# seen. Returns the paint and which texels hold it. A band at a time
	# (bands()): a pass carries the paint a texel
	out, have = np.empty(np.shape(colour)), np.empty(np.shape(covered), bool)
	for start, stop, low, high in bands(len(covered), passes):
		part, held = bled(colour[low:high], covered[low:high], passes)
		out[start:stop], have[start:stop] = part[start - low:stop - low], held[start - low:stop - low]
	return out, have


def encoded(pixels):
	# An atlas's pixels (0 to 1, rows from its bottom, as Blender keeps them)
	# as 8-bit rows from its top, for an image file; a band at a time
	out, height = np.empty(np.shape(pixels), np.uint8), len(pixels)
	for start, stop, low, high in bands(height, 0):
		out[height - stop:height - start] = (pixels[start:stop][::-1] * 255 + 0.5).astype(np.uint8)
	return out


def bled(colour, covered, passes):
	# bleed() over one band
	out, have = np.array(colour, float), np.array(covered, bool)
	h, w = have.shape
	for _ in range(passes):
		total, count = np.zeros(out.shape), np.zeros((h, w))
		for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
			into = (slice(max(dy, 0), h + min(dy, 0)), slice(max(dx, 0), w + min(dx, 0)))
			source = (slice(max(-dy, 0), h + min(-dy, 0)), slice(max(-dx, 0), w + min(-dx, 0)))
			total[into] += np.where(have[source][..., None], out[source], 0.0)
			count[into] += have[source]
		fill = ~have & (count > 0)
		if not fill.any():
			break
		out[fill] = total[fill] / count[fill][..., None]
		have |= fill
	return out, have


# The airframe's markings (layout.markings), drawn as each marking's ink over
# the paint, 0 to 1, at `scale` pixels per inch, from MIL-STD-2161C(AS)'s
# dimensioned figures: build.py lays each image on the skin at its place

# The modified vertical block letters (MIL-STD-2161C figure A-4(a)): six
# blocks high, strokes a block wide, 4.5 blocks across (A and M 5.5, W 6.5),
# a block between letters. Each letter as polygons in blocks, y up from the
# baseline; only the letters the markings use
BLOCKS = {
	"A": (5.5, [[(0, 0), (1, 0), (3.25, 6), (2.25, 6)], [(4.5, 0), (5.5, 0), (3.25, 6), (2.25, 6)], [(1, 1.5), (4.5, 1.5), (4.5, 2.5), (1, 2.5)]]),
	"N": (4.5, [[(0, 0), (1, 0), (1, 6), (0, 6)], [(3.5, 0), (4.5, 0), (4.5, 6), (3.5, 6)], [(0, 6), (1, 6), (4.5, 0), (3.5, 0)]]),
	"V": (4.5, [[(0, 6), (1, 6), (2.75, 0), (1.75, 0)], [(3.5, 6), (4.5, 6), (2.75, 0), (1.75, 0)]]),
	"Y": (4.5, [[(0, 6), (1, 6), (2.75, 3), (1.75, 3)], [(3.5, 6), (4.5, 6), (2.75, 3), (1.75, 3)], [(1.75, 0), (2.75, 0), (2.75, 3.2), (1.75, 3.2)]]),
}


def block_width(text):
	# A word's width in blocks: its letters and a block between each
	return sum(BLOCKS[c][0] for c in text) + (len(text) - 1)


def block_text(text, height, scale):
	# A word in block letters `height` inches high, as ink (H, W) 0..1 at
	# `scale` pixels per inch, its box exactly the word's
	from PIL import Image, ImageDraw
	block = height / 6 * scale
	w, h = int(round(block_width(text) * block)), int(round(height * scale))
	image = Image.new("L", (w, h), 0)
	draw = ImageDraw.Draw(image)
	x = 0.0
	for c in text:
		width, polygons = BLOCKS[c]
		for polygon in polygons:
			draw.polygon([((x + px) * block, h - py * block) for px, py in polygon], fill=255)
		x += width + 1
	return np.asarray(image, float) / 255


# The block letters the reference jet wears (BuNo 164718, VMFA-112): the same six
# blocks high and a block's stroke, but four blocks across (M six), corners cut.
# Traced from MARINES in dvids9820801, VMFA-112 in dvids9820808 and the nose
# number in dvids9820810, each corner cast onto the skin and its word's lean
# taken out. Each letter its width and its outlines, the first its edge and the
# rest its holes, in blocks, y up from the baseline. D, G, J, K, T and the P's
# bowl follow the intake warning's DANGER, JET and INTAKE and the ejection
# warning in dvids9820808 and dvids9820782 at 20 to 25 pixels a letter; the few
# letters only the ejection warning's small lines hold (B, H, L, O, Q, U, W, X, Y
# and &) are the same strokes in the shapes it shows
WORN = {
	"M": (6.05, [[(0, 0), (1, 0), (1, 3.5), (2.6, 0), (3.6, 0), (5.05, 3.5), (5.05, 0), (6.05, 0), (6.05, 6), (5, 6), (3.1, 1.7), (1.05, 6), (0, 6)]]),
	"A": (3.9, [[(0, 0), (1, 0), (1.25, 1.15), (2.65, 1.15), (2.9, 0), (3.9, 0), (2.42, 6), (1.48, 6)], [(1.95, 4.35), (2.45, 1.95), (1.45, 1.95)]]),
	"R": (4.05, [[(0, 0), (1, 0), (1, 2.5), (1.95, 2.5), (3, 0), (4.05, 0), (2.95, 2.55), (3.5, 2.7), (4.05, 3.45), (4.05, 5.05), (3.1, 6), (0, 6)], [(1, 5), (2.7, 5), (3.05, 4.65), (3.05, 3.8), (2.7, 3.45), (1, 3.45)]]),
	"I": (1, [[(0, 0), (1, 0), (1, 6), (0, 6)]]),
	"N": (4.05, [[(0, 0), (1, 0), (1, 4), (3.05, 0), (4.05, 0), (4.05, 6), (3.05, 6), (3.05, 2.2), (1.1, 6), (0, 6)]]),
	"E": (4.05, [[(0, 0), (4, 0), (4, 0.95), (1, 0.95), (1, 2.5), (2.5, 2.5), (2.5, 3.45), (1, 3.45), (1, 5.05), (4.05, 5.05), (4.05, 6), (0, 6)]]),
	"S": (4.05, [[(0.95, 6), (3.05, 6), (4.05, 5.05), (4.05, 4.25), (3.05, 4.25), (3.05, 4.75), (2.7, 5.1), (1.3, 5.1), (0.95, 4.8), (0.95, 4.2), (1.3, 3.85), (3.05, 3.75), (4.05, 2.8), (4.05, 1), (3.05, 0), (0.95, 0), (0, 1), (0, 1.7), (0.95, 1.7), (0.95, 1.3), (1.3, 0.95), (2.7, 0.95), (3.05, 1.3), (3.05, 2.45), (2.7, 2.85), (1.05, 2.95), (0, 3.95), (0, 5.05)]]),
	"V": (4, [[(0, 6), (1, 6), (2, 1.95), (3, 6), (4, 6), (2.5, 0), (1.5, 0)]]),
	"F": (4, [[(0, 0), (1, 0), (1, 2.5), (2.5, 2.5), (2.5, 3.45), (1, 3.45), (1, 5), (4, 5), (4, 6), (0, 6)]]),
	"-": (2, [[(0, 2.6), (2, 2.6), (2, 3.6), (0, 3.6)]]),
	"0": (4, [[(1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0), (0, 1), (0, 5)], [(1.35, 5), (2.65, 5), (3, 4.6), (3, 1.4), (2.65, 1), (1.35, 1), (1, 1.4), (1, 4.6)]]),
	"1": (1, [[(0, 0), (1, 0), (1, 6), (0, 6)]]),
	"2": (4.35, [[(0, 5.05), (1.2, 6), (3.65, 6), (4.35, 5.2), (4.35, 3.3), (3.4, 2.45), (1.4, 2.4), (1, 2.05), (1, 1), (4.3, 1), (4.3, 0), (0, 0), (0, 2.8), (1, 3.45), (3.05, 3.5), (3.35, 3.75), (3.35, 4.7), (3.05, 5), (1.4, 5), (1.05, 4.7), (1.05, 4.15), (0, 4.15)]]),
	"8": (4, [[(1, 6), (3, 6), (4, 5), (4, 3.7), (3.3, 3), (4, 2.3), (4, 1), (3, 0), (1, 0), (0, 1), (0, 2.3), (0.7, 3), (0, 3.7), (0, 5)], [(1.35, 5), (2.65, 5), (3, 4.65), (3, 3.85), (2.65, 3.5), (1.35, 3.5), (1, 3.85), (1, 4.65)], [(1.35, 2.5), (2.65, 2.5), (3, 2.15), (3, 1.35), (2.65, 1), (1.35, 1), (1, 1.35), (1, 2.15)]]),
	"C": (4, [[(1, 6), (3, 6), (4, 5), (4, 4.1), (3, 4.1), (3, 4.65), (2.65, 5), (1.35, 5), (1, 4.65), (1, 1.35), (1.35, 1), (2.65, 1), (3, 1.35), (3, 1.9), (4, 1.9), (4, 1), (3, 0), (1, 0), (0, 1), (0, 5)]]),
	"/": (2.9, [[(0, 0), (1, 0), (2.9, 6), (1.9, 6)]]),
	"4": (4.05, [[(2.5, 6), (3.5, 6), (3.5, 2.55), (4.05, 2.55), (4.05, 1.55), (3.5, 1.55), (3.5, 0), (2.5, 0), (2.5, 1.55), (0, 1.55), (0, 2.6)], [(2.5, 4.75), (2.5, 2.55), (1.25, 2.55)]]),
	"B": (4.05, [[(0, 0), (3.1, 0), (4.05, 0.95), (4.05, 2.4), (3.45, 3), (4.05, 3.6), (4.05, 5.05), (3.1, 6), (0, 6)], [(1, 5), (2.7, 5), (3.05, 4.65), (3.05, 3.8), (2.7, 3.45), (1, 3.45)], [(1, 2.5), (2.7, 2.5), (3.05, 2.15), (3.05, 1.35), (2.7, 1), (1, 1)]]),
	"D": (4.05, [[(0, 0), (3.05, 0), (4.05, 1), (4.05, 5), (3.05, 6), (0, 6)], [(1, 5), (2.65, 5), (3.05, 4.6), (3.05, 1.4), (2.65, 1), (1, 1)]]),
	"G": (4, [[(1, 6), (3, 6), (4, 5), (4, 4.1), (3, 4.1), (3, 4.65), (2.65, 5), (1.35, 5), (1, 4.65), (1, 1.35), (1.35, 1), (2.65, 1), (3, 1.35), (3, 2.2), (2.1, 2.2), (2.1, 3.1), (4, 3.1), (4, 1), (3, 0), (1, 0), (0, 1), (0, 5)]]),
	"H": (4.05, [[(0, 0), (1, 0), (1, 2.5), (3.05, 2.5), (3.05, 0), (4.05, 0), (4.05, 6), (3.05, 6), (3.05, 3.5), (1, 3.5), (1, 6), (0, 6)]]),
	"J": (3.8, [[(2.8, 6), (3.8, 6), (3.8, 1), (2.8, 0), (1, 0), (0, 1), (0, 1.9), (1, 1.9), (1, 1.35), (1.35, 1), (2.45, 1), (2.8, 1.35)]]),
	"K": (4.05, [[(0, 0), (1, 0), (1, 1.9), (1.6, 2.65), (2.95, 0), (4.05, 0), (2.3, 3.5), (4.05, 6), (2.9, 6), (1, 3.35), (1, 6), (0, 6)]]),
	"L": (4, [[(0, 0), (4, 0), (4, 1), (1, 1), (1, 6), (0, 6)]]),
	"O": (4, [[(1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0), (0, 1), (0, 5)], [(1.35, 5), (2.65, 5), (3, 4.6), (3, 1.4), (2.65, 1), (1.35, 1), (1, 1.4), (1, 4.6)]]),
	"P": (4.05, [[(0, 0), (1, 0), (1, 2.4), (3.05, 2.4), (4.05, 3.4), (4.05, 5), (3.05, 6), (0, 6)], [(1, 5), (2.7, 5), (3.05, 4.65), (3.05, 3.75), (2.7, 3.4), (1, 3.4)]]),
	"Q": (4, [[(1, 6), (3, 6), (4, 5), (4, 1.2), (3.6, 0.7), (4.2, 0), (3, 0), (2.8, 0.2), (2.6, 0), (1, 0), (0, 1), (0, 5)], [(1.35, 5), (2.65, 5), (3, 4.6), (3, 1.4), (2.65, 1), (1.35, 1), (1, 1.4), (1, 4.6)]]),
	"T": (3.9, [[(1.45, 0), (2.45, 0), (2.45, 5), (3.9, 5), (3.9, 6), (0, 6), (0, 5), (1.45, 5)]]),
	"U": (4.05, [[(0, 6), (1, 6), (1, 1.35), (1.35, 1), (2.7, 1), (3.05, 1.35), (3.05, 6), (4.05, 6), (4.05, 1), (3.05, 0), (1, 0), (0, 1)]]),
	"W": (6.05, [[(0, 6), (1, 6), (1.75, 1.9), (2.55, 5.4), (3.5, 5.4), (4.3, 1.9), (5.05, 6), (6.05, 6), (4.85, 0), (3.8, 0), (3.02, 3.4), (2.25, 0), (1.2, 0)]]),
	"X": (4.05, [[(0, 0), (1.1, 0), (2.02, 2.05), (2.95, 0), (4.05, 0), (2.6, 3.05), (4, 6), (2.9, 6), (2.02, 4.05), (1.15, 6), (0.05, 6), (1.45, 3.05)]]),
	"Y": (4.05, [[(1.52, 0), (2.52, 0), (2.52, 2.5), (4.05, 6), (2.95, 6), (2.02, 3.7), (1.1, 6), (0, 6), (1.52, 2.5)]]),
	"&": (4.3, [[(4.3, 0), (3.1, 0), (2.75, 0.4), (2.2, 0), (0.95, 0), (0, 0.9), (0, 2.1), (0.85, 3.1), (0.45, 3.8), (0.45, 5.1), (1.35, 6), (2.35, 6), (3.2, 5.1), (3.2, 4.1), (2.1, 3), (2.85, 1.9), (3.2, 2.5), (4.2, 2.5), (3.45, 1.15)], [(1.45, 4.9), (2.2, 4.9), (2.25, 4.4), (1.65, 3.7), (1.4, 4.2)], [(1.4, 2.3), (1, 1.7), (1.3, 1), (1.9, 1), (2.15, 1.25)]]),
	" ": (2.4, []),
}
# How far apart they stand, in blocks: between any two, and where a pair stands
# closer or wider
APART = 0.8
PAIRS = {"VM": 0.55, "FA": -0.45, "A-": 0.5, "MA": 0.6, "AR": 0.6}

# The serial number's rounded figures: the lines a stroke's middle follows, in
# sixths of the height, a stroke STROKE of one wide; and how far apart they
# stand, in the same, where a pair stands closer than one. Read off dvids9820808
# laid flat on the skin, where they correlate with it best (2026-12-25)
STROKE = 1.0
FIGURES = {
	"1": (1.0, [[(0.5, 0.5), (0.5, 5.5)]]),
	"4": (4.25, [[(3.15, 0.5), (3.15, 5.5), (0.5, 1.95), (3.75, 1.95)]]),
	"6": (4.2, [[(3.65, 4.6), (3.2, 5.2), (2.5, 5.5), (1.7, 5.5), (1.0, 5.1), (0.55, 4.2), (0.5, 3.3), (0.5, 1.7), (0.85, 0.9), (1.5, 0.5), (2.6, 0.5), (3.3, 0.85), (3.7, 1.5), (3.65, 2.2), (3.2, 2.75), (2.5, 2.95), (1.6, 2.9), (0.8, 2.5)]]),
	"7": (4.35, [[(0.5, 5.5), (3.6, 5.5), (3.85, 5.1), (0.8, 0.5)]]),
	"8": (4.3, [[(2.15, 3.2), (1.2, 3.3), (0.7, 3.9), (0.7, 4.7), (1.2, 5.35), (2.15, 5.5), (3.1, 5.35), (3.6, 4.7), (3.6, 3.9), (3.1, 3.3), (2.15, 3.2), (1.1, 3.0), (0.5, 2.3), (0.5, 1.4), (1.1, 0.7), (2.15, 0.5), (3.2, 0.7), (3.8, 1.4), (3.8, 2.3), (3.2, 3.0), (2.15, 3.2)]]),
}
BESIDE = {"64": 0.55, "47": 0.3, "71": 0.5}


def leaned(points, lean, high):
	# Points leaned to the side as they rise (a share of the height), kept right of 0
	return [(x + lean * y + max(0.0, -lean * high), y) for x, y in points]


def word(text, height, scale, lean=0.0):
	# A word in the reference jet's block letters (WORN) `height` inches high, its
	# letters leaning `lean` inches across an inch up, as ink (H, W) 0..1 at
	# `scale` pixels per inch, its box exactly the word's
	from PIL import Image, ImageDraw
	block, times = height / 6 * scale, 4
	places, x = [], 0.0
	for k, c in enumerate(text):
		if k:
			x += PAIRS.get(text[k - 1:k + 1], APART)
		places.append(x)
		x += WORN[c][0]
	w, h = int(round((x + abs(lean) * 6) * block)), int(round(height * scale))
	image = Image.new("L", (w * times, h * times), 0)
	draw = ImageDraw.Draw(image)
	for c, at in zip(text, places):
		for k, outline in enumerate(WORN[c][1]):
			draw.polygon([(px * block * times, (h - py * block) * times) for px, py in leaned([(at + a, b) for a, b in outline], lean, 6)], fill=0 if k else 255)
	return np.asarray(image.resize((w, h), Image.BOX), float) / 255


def number(text, height, scale):
	# A number in the serial number's rounded figures (FIGURES), as word()
	from PIL import Image, ImageDraw
	block, times = height / 6 * scale, 4
	gaps = [BESIDE.get(a + b, 1.0) for a, b in zip(text, text[1:])] + [0.0]
	wide = sum(FIGURES[c][0] for c in text) + sum(gaps)
	w, h = int(round(wide * block)), int(round(height * scale))
	image = Image.new("L", (w * times, h * times), 0)
	draw = ImageDraw.Draw(image)
	half, x = STROKE / 2 * block * times, 0.0
	for c, gap in zip(text, gaps):
		for line in FIGURES[c][1]:
			points = [((x + a) * block * times, (h - b * block) * times) for a, b in line]
			draw.line(points, fill=255, width=max(1, round(2 * half)))
			for a, b in points:
				draw.ellipse([a - half, b - half, a + half, b + half], fill=255)
		x += FIGURES[c][0] + gap
	return np.asarray(image.resize((w, h), Image.BOX), float) / 255


def star(diameter, scale, line=None):
	# A five-pointed star, a point up, its points on a circle `diameter` inches
	# across: solid, or an outline `line` inches wide. Ink (H, W), the box the
	# circle's
	from PIL import Image, ImageDraw
	times, size = 4, int(round(diameter * scale))
	image = Image.new("L", (size * times, size * times), 0)
	draw = ImageDraw.Draw(image)
	r = size * times / 2
	small = math.sin(math.radians(18)) / math.sin(math.radians(126))
	outline = lambda radius: [(r + (radius if k % 2 == 0 else radius * small) * math.cos(math.radians(90 + 36 * k)), r - (radius if k % 2 == 0 else radius * small) * math.sin(math.radians(90 + 36 * k))) for k in range(10)]
	draw.polygon(outline(r), fill=255)
	if line:
		# the edges stand this far from the middle for each unit of radius
		draw.polygon(outline(r - line * scale * times / math.sin(math.radians(18))), fill=0)
	return np.asarray(image.resize((size, size), Image.BOX), float) / 255


def insignia(diameter, scale):
	# The national star insignia in the tactical paint scheme (MIL-STD-2161C
	# figure A-1): the circle `diameter` inches across in the contrasting grey
	# with the star inside it left in the paint, the five points on the
	# circle; each bar a radius long past the circle, half a radius high, its
	# top in line with the top of the star's arms, the paint inside it split by
	# a stripe a sixth of a radius high; and an
	# eighth-radius outline round circle and bars alike (the reference jet's
	# disc is 13.0 by 13.4 in round a star 12.2 in across its points). Ink
	# (H, W) 0..1, the box the marking fills: 2.125 diameters across and 1.125 high
	from PIL import Image, ImageDraw
	r = diameter / 2 * scale
	outline, inner, stripe = r / 8, r / 2, r / 6
	w, h = int(round(2 * (2 * r + outline))), int(round(2 * (r + outline)))
	image = Image.new("L", (w, h), 0)
	draw = ImageDraw.Draw(image)
	cx, cy = w / 2, h / 2
	bar, middle = inner / 2 + outline, cy + inner / 2 - r * math.sin(math.radians(18))
	draw.rectangle([cx - 2 * r - outline, middle - bar, cx + 2 * r + outline, middle + bar], fill=255)
	for side in (-1, 1):
		a, b = sorted((cx + side * r * 0.9, cx + side * (2 * r)))
		draw.rectangle([a, middle - inner / 2, b, middle + inner / 2], fill=0)
		draw.rectangle([a, middle - stripe / 2, b, middle + stripe / 2], fill=255)
	draw.ellipse([cx - r - outline, cy - r - outline, cx + r + outline, cy + r + outline], fill=255)
	small = r * math.sin(math.radians(18)) / math.sin(math.radians(126))
	points = []
	for k in range(10):
		a = math.radians(90 + 36 * k)
		rr = r if k % 2 == 0 else small
		points.append((cx + rr * math.cos(a), cy - rr * math.sin(a)))
	draw.polygon(points, fill=0)
	return np.asarray(image, float) / 255


def traced(outlines, words, flat, scale, margin=0.25):
	# A marking traced from the photos: its shapes, each an edge and the holes in
	# it, and the words on it, their corners turned by `flat` (points (N, 2) ->
	# inches (N, 2) right and up of the marking's middle, seen from outside), as
	# ink (H, W) 0..1 at `scale` pixels per inch, the box as wide either side of
	# the middle and `margin` clear of the drawing. A word stands on the line
	# between two points (from, to), its letters (WORN) `height` inches high and
	# drawn out to fill it, in the paint, or `inked`
	from PIL import Image, ImageDraw
	shapes = [(flat(np.array(ring, float)), 0 if k else 255) for shape in outlines for k, ring in enumerate(shape)]
	for spec in words:
		start, end = flat(np.array([spec["from"], spec["to"]], float))
		places, x = [], 0.0
		for k, c in enumerate(spec["text"]):
			if k:
				x += PAIRS.get(spec["text"][k - 1:k + 1], APART)
			places.append(x)
			x += WORN[c][0]
		along, rise = (end - start) / x, np.array([start[1] - end[1], end[0] - start[0]]) / np.linalg.norm(end - start) * spec["height"] / 6
		ink = 255 if spec.get("inked") else 0
		for c, at in zip(spec["text"], places):
			for k, outline in enumerate(WORN[c][1]):
				shapes.append((start + np.array([(at + a) * along + b * rise for a, b in outline]), 255 - ink if k else ink))
	half = np.abs(np.concatenate([ring for ring, _ in shapes])).max(0) + margin
	times = 4
	w, h = (int(round(2 * v * scale)) for v in half)
	image = Image.new("L", (w * times, h * times), 0)
	draw = ImageDraw.Draw(image)
	for ring, fill in shapes:
		draw.polygon([((x + half[0]) * scale * times, (half[1] - y) * scale * times) for x, y in ring], fill=fill)
	return np.asarray(image.resize((w, h), Image.BOX), float) / 255


def placard(lines, size, scale):
	# A block of the contrasting grey `size` (length, height) inches with its
	# lines of lettering in the paint (BEWARE OF BLAST, MIL-STD-2161C figure
	# A-8; DANGER ARRESTING HOOK in the hook's T, figure A-14). Ink (H, W)
	from PIL import Image, ImageDraw, ImageFont
	w, h = int(round(size[0] * scale)), int(round(size[1] * scale))
	image = Image.new("L", (w, h), 255)
	draw = ImageDraw.Draw(image)
	height = h / (len(lines) + 1)
	font = ImageFont.load_default(size=max(6, int(height)))
	for i, text in enumerate(lines):
		draw.text((w / 2, height * (i + 1)), text, fill=0, font=font, anchor="mm")
	return np.asarray(image, float) / 255


def hook_tee(scale, bar=(20.0, 7.0), stem=(7.0, 7.0), arrow=True):
	# The arresting hook marking: a T, its top `bar` (across, high) inches,
	# its stem `stem` (wide, below the top) at the top's middle, DANGER /
	# ARRESTING HOOK in the top and, with `arrow`, an arrow down the stem, the
	# lettering and arrow in the paint. MIL-STD-2161C figure A-14's are the
	# defaults (a 20 x 7 in top, a 7 in stem to 14 in, a 2 in arrow); the
	# photos read the jets' far smaller. Ink (H, W)
	from PIL import Image, ImageDraw, ImageFont
	w, top, h = int(round(bar[0] * scale)), bar[1] * scale, int(round((bar[1] + stem[1]) * scale))
	image = Image.new("L", (w, h), 0)
	draw = ImageDraw.Draw(image)
	draw.rectangle([0, 0, w, top], fill=255)
	draw.rectangle([w / 2 - stem[0] / 2 * scale, 0, w / 2 + stem[0] / 2 * scale, h], fill=255)
	# the lettering two lines in the top, each 2/7 of its height (A-14's 2 in in 7)
	font = ImageFont.load_default(size=max(6, int(round(top * 2 / 7))))
	draw.text((w / 2, top * 2.0 / 7), "DANGER", fill=0, font=font, anchor="mm")
	draw.text((w / 2, top * 4.6 / 7), "ARRESTING HOOK", fill=0, font=font, anchor="mm")
	if arrow:
		x = w / 2
		draw.polygon([(x - 1.0 * scale, top + 1.5 * scale), (x + 1.0 * scale, top + 1.5 * scale), (x, top + 3.5 * scale)], fill=0)
	return np.asarray(image, float) / 255


def walkway(size, line, spacing, scale, falling=True):
	# A walkway square: its outline `line` inches wide round a box `size`
	# (across, high) inches, and three stripes as wide at 45 deg inside it,
	# the middle one through its centre and the others `spacing` inches
	# either side, square to them. With `falling` the stripes run from the
	# top left to the bottom right as read (on the left LEX seen from above,
	# forward up: from forward outboard to aft inboard). Ink (H, W)
	w, h = int(round(size[0] * scale)), int(round(size[1] * scale))
	y, x = np.mgrid[0:h, 0:w].astype(float) + 0.5
	u, v = (x - w / 2) / scale, (y - h / 2) / scale
	across = (u - v if falling else u + v) / math.sqrt(2)   # inches square to the stripes
	half = line / 2
	ink = np.zeros((h, w))
	for k in (-1, 0, 1):
		ink[np.abs(across - k * spacing) <= half] = 1
	border = (np.minimum(x, w - x) <= line * scale) | (np.minimum(y, h - y) <= line * scale)
	ink[border] = 1
	return ink


# The airframe's atlas (build.py paint()): its UV islands too narrow to hold a
# texel centre of their own, to which the bake writes nothing, given texels of
# their own here


def closest(triangle, points):
	# The nearest point of a triangle (3, 2) to each point (N, 2): its
	# barycentric weights on the triangle's corners (N, 3), and the distance (N)
	a, b, c = np.asarray(triangle, float)
	points = np.asarray(points, float)
	weights, distance = np.zeros((len(points), 3)), np.full(len(points), np.inf)
	for i, j in ((0, 1), (1, 2), (2, 0)):
		p, q = (a, b, c)[i], (a, b, c)[j]
		edge = q - p
		length = edge @ edge
		s = np.clip(((points - p) @ edge) / length, 0, 1) if length > 0 else np.zeros(len(points))
		d = np.linalg.norm(points - (p + s[:, None] * edge), axis=1)
		better = d < distance
		distance[better] = d[better]
		w = np.zeros((better.sum(), 3))
		w[:, i], w[:, j] = 1 - s[better], s[better]
		weights[better] = w
	v0, v1, v2 = b - a, c - a, points - a
	den = v0[0] * v1[1] - v1[0] * v0[1]
	if abs(den) > 1e-18:
		v = (v2[:, 0] * v1[1] - v1[0] * v2[:, 1]) / den
		w = (v0[0] * v2[:, 1] - v2[:, 0] * v0[1]) / den
		inside = (v >= 0) & (w >= 0) & (v + w <= 1)
		weights[inside] = np.c_[1 - v - w, v, w][inside]
		distance[inside] = 0.0
	return weights, distance


def bare(triangles):
	# Whether a UV island, its triangles (K, 3, 2) in the atlas's pixels, is
	# too narrow for the bake: narrower than half a texel on the mean (twice
	# its area over its outline's length), or holding no texel centre (pixel
	# x + 0.5, y + 0.5). A closed door's crack strip at 4096, 0.14 texels
	# across, held a centre here and there, and between them drew the door's
	# own paint, which the bake's margin carries into the gap round its island
	triangles = np.asarray(triangles, float)
	a, b = triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
	area = 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()
	uses = {}
	for t in triangles:
		for i in range(3):
			edge = tuple(sorted((tuple(np.round(t[i], 4)), tuple(np.round(t[(i + 1) % 3], 4)))))
			uses[edge] = uses.get(edge, 0) + 1
	outline = sum(math.dist(*edge) for edge, n in uses.items() if n == 1)
	if outline > 0 and 2 * area / outline < 0.5:
		return True
	for t in triangles:
		(x0, y0), (x1, y1) = np.floor(t.min(0)).astype(int), np.ceil(t.max(0)).astype(int)
		xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
		if (closest(t, np.c_[xs.ravel(), ys.ravel()])[1] == 0).any():
			return False
	return True


def across(triangle, weights, count=5):
	# Points across a narrow triangle (UVs (3, 2)) at each of the points
	# `weights` (N, 3, barycentric): its longest edge's point level with it
	# along that edge, the opposite side's, and `count` in all evenly between,
	# as barycentric weights (N, count, 3). A strip packed with no width
	# keeps its width on the jet: its corners lie on one line in the atlas,
	# and the nearest point to a texel fell on either long edge, its outer
	# corner seeing half the sky below the jet or its inner corner none
	t = np.asarray(triangle, float)
	a, b = max(((0, 1), (1, 2), (2, 0)), key=lambda e: np.sum((t[e[1]] - t[e[0]]) ** 2))
	c = 3 - a - b
	ab = t[b] - t[a]
	length = ab @ ab
	weights = np.asarray(weights, float)
	if length <= 1e-18:
		return np.repeat(weights[:, None], count, axis=1)
	along = np.clip((weights @ t - t[a]) @ ab / length, 0, 1)
	level = float(np.clip((t[c] - t[a]) @ ab / length, 0, 1))
	near, far = np.zeros((len(along), 3)), np.zeros((len(along), 3))
	near[:, a], near[:, b] = 1 - along, along
	low = along <= level
	# a far corner level with the near end (packed onto it, a strip with no
	# width) puts the whole edge between them at that end: its far point the
	# far corner
	s = np.where(low, along / level if level > 1e-12 else 1.0, (along - level) / max(1 - level, 1e-12))
	far[low, a], far[low, c] = 1 - s[low], s[low]
	far[~low, c], far[~low, b] = 1 - s[~low], s[~low]
	f = np.linspace(0, 1, count)[None, :, None]
	return near[:, None] * (1 - f) + far[:, None] * f


STRAY = 12.0   # texels off a face's own place at which a texel's baked place is another's: past the bake's margin and a texel's own width


def stray(baked, rows, columns, places, texel, under=None):
	# Which texels hold nothing of the places (N, 3) a face puts there: no
	# unit normal, never baked, or a baked place over STRAY texels (each
	# `texel` metres) off, a neighbouring island's margin; or one sampled
	# under the glass beside it (under, (H, W) booleans, build.py shadowed()).
	# The bake samples a face under a texel wide where the texel's middle
	# falls, a few texels off it: under the glass, which takes near two
	# thirds of its light, it drew the face as a dark sliver by the canopy's
	# glass, a face touching the glass at a corner as well as one along it
	normal = baked["normal"][rows, columns].astype(np.float64) * 2 - 1
	where = baked["where"][rows, columns]
	out = (np.abs(np.linalg.norm(normal, axis=-1) - 1) > 0.1) | (np.linalg.norm(where - places, axis=-1) > STRAY * texel)
	if under is not None:
		out |= under[rows, columns]
	return out


def spacing(triangles, places):
	# The metres a texel covers on each triangle (UVs (K, 3, 2) in the atlas's
	# pixels, places (K, 3, 3)), along its longest side in the atlas
	flat = np.linalg.norm(np.roll(triangles, -1, axis=1) - triangles, axis=-1)
	side = np.linalg.norm(np.roll(places, -1, axis=1) - places, axis=-1)
	k = (np.arange(len(flat)), flat.argmax(1))
	return side[k] / np.maximum(flat[k], 1e-9)


def tapering(triangles, places, baked, under=None):
	# Which triangles (UVs (K, 3, 2) in the atlas's pixels, places (K, 3, 3)
	# on the jet) the bake left part of undrawn: a face narrowing to a point
	# over many texels holds no texel centre once it is narrower than the
	# rows or columns are apart, and the bake's margin reaches a few texels
	# past the last it holds; from there on it drew the fill, a thin line of
	# the jet's grey down a white strut; and those it sampled under the glass
	# (under, stray()). Judged each half texel along the sides
	h, w = baked["shade"].shape[:2]
	triangles, places = np.asarray(triangles, float), np.asarray(places, float)
	out, texel = np.zeros(len(triangles), bool), spacing(triangles, places)
	steps = np.ceil(np.linalg.norm(np.roll(triangles, -1, axis=1) - triangles, axis=-1).max(1) * 2).astype(int) + 1
	size = 2 ** np.ceil(np.log2(steps)).astype(int)
	for n in np.unique(size):
		for pick in np.array_split(np.flatnonzero(size == n), (size == n).sum() * n // 300000 + 1):
			f = np.linspace(0, 1, n + 1)[None, None, :, None]
			point, place = (v[pick][:, :, None] * (1 - f) + np.roll(v[pick], -1, axis=1)[:, :, None] * f for v in (triangles, places))
			columns, rows = (np.clip(point[..., i].astype(int), 0, top - 1) for i, top in ((0, w), (1, h)))
			off = stray(baked, rows.ravel(), columns.ravel(), place.reshape(-1, 3), np.repeat(texel[pick], 3 * (n + 1)), under)
			out[pick] = off.reshape(len(pick), -1).any(1)
	return out


def lent(islands, baked, shaded, reach=0.75, count=5, undrawn=None):
	# Each texel within `reach` texels of a bare island's triangle (islands:
	# [(UVs (K, 3, 2) in the atlas's pixels, x along a row and y up from the
	# bottom row as the bakes' rows run, places (K, 3, 3) on the jet, unit
	# normals (K, 3), own: {bake: (K,)} what the triangle itself is, its
	# finish and its nozzle mark)]) takes the triangle's own place at its
	# nearest point, its normal and what it is, and the mean of the shade cast
	# at `count` points across the triangle there (across(); shaded(places
	# (M, 3), normals (M, 3), islands (M,), triangles (M,)) -> (M,), each
	# point's island and triangle by index). Borrowed from the
	# texel the bake reached nearest, a strip in a crack took the light of
	# the open skin beside it: a closed door's edges, square to its face and
	# a twentieth of an inch across, read as bright as the door, a light
	# line round it where the crack is dark. The packing leaves four texels
	# between islands, so a texel this near a bare island is no other's own;
	# the bake's margin may have dilated a neighbour into it. With `undrawn`
	# (each island's texels under the glass, or None for a part with none), only the texels
	# that hold nothing of the triangle (stray()): a tapering face's
	# (tapering()), whose wide end the bake drew. Changes baked's
	# arrays in place; returns which texels it filled, (H, W) booleans
	h, w = baked["shade"].shape[:2]
	rows, columns, places, normals, owns, which, triangles, spread = [], [], [], [], {}, [], [], []
	for i, (uvs, xyz, ns, own) in enumerate(islands):
		for k, (t, p, n) in enumerate(zip(np.asarray(uvs, float), np.asarray(xyz, float), np.asarray(ns, float))):
			(x0, y0), (x1, y1) = np.floor(t.min(0) - reach).astype(int), np.ceil(t.max(0) + reach).astype(int)
			xs, ys = np.meshgrid(np.arange(max(x0, 0), min(x1, w - 1) + 1), np.arange(max(y0, 0), min(y1, h - 1) + 1))
			xs, ys = xs.ravel(), ys.ravel()
			weights, distance = closest(t, np.c_[xs + 0.5, ys + 0.5])
			pick = distance <= reach
			if undrawn is not None:
				pick &= stray(baked, ys, xs, weights @ p, spacing(t[None], p[None])[0], undrawn[i])
			rows.append(ys[pick])
			columns.append(xs[pick])
			places.append(weights[pick] @ p)
			spread.append(across(t, weights[pick], count) @ p)
			normals.append(np.repeat(n[None], pick.sum(), axis=0))
			which.append(np.full(pick.sum(), i))
			triangles.append(np.full(pick.sum(), k))
			for key, values in own.items():
				owns.setdefault(key, []).append(np.repeat(np.asarray(values)[k], pick.sum()))
	filled = np.zeros((h, w), bool)
	if not rows:
		return filled
	rows, columns, places, normals = np.concatenate(rows), np.concatenate(columns), np.concatenate(places), np.concatenate(normals)
	if not len(rows):
		return filled
	owns = {key: np.concatenate(values) for key, values in owns.items()}
	repeat = lambda a: np.repeat(a, count, axis=0)
	cast = shaded(np.concatenate(spread).reshape(-1, 3), repeat(normals), repeat(np.concatenate(which)), repeat(np.concatenate(triangles)))
	baked["shade"][rows, columns] = cast.reshape(-1, count).mean(1)
	for key, values in owns.items():
		baked[key][rows, columns] = values.astype(baked[key].dtype)
	baked["where"][rows, columns] = places
	baked["normal"][rows, columns] = (normals + 1) / 2
	filled[rows, columns] = True
	return filled


def parted(triangles, corners):
	# Which UV island each of a mesh's triangles lies in (T,), numbered from
	# nought: joined across the corners they share at one UV. triangles: their
	# UVs (T, 3, 2) in the atlas's pixels; corners: their corners on the mesh
	# (T, 3), by index
	index, parent = {}, []

	def find(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	roots = []
	for places, points in zip(np.round(np.asarray(triangles, float) * 64).astype(int).tolist(), np.asarray(corners).tolist()):
		own = []
		for (u, v), point in zip(places, points):
			key = (point, u, v)
			if key not in index:
				index[key] = len(parent)
				parent.append(len(parent))
			own.append(find(index[key]))
		for other in own[1:]:
			parent[find(other)] = find(own[0])
		roots.append(own[0])
	return np.unique([find(r) for r in roots], return_inverse=True)[1]


def matched(triangles, places, corners, kinds, covered, reach=0.75):
	# Where each texel of a mesh's UV islands too narrow for the bake (bare())
	# takes its paint: from the face its own borders on the jet, at the point
	# nearest it. The bake writes such a strip no texel, and it drew the gutter
	# or whichever island lay beside it on the sheet: the pylons' edges stood
	# 41 of 255 off the faces they join at the median. triangles: the mesh's
	# UVs (T, 3, 2) in the atlas's pixels, y up as the bakes' rows run; places
	# (T, 3, 3) on the jet; corners (T, 3) on the mesh, by index; kinds (T,)
	# what each is of: a face takes no paint across an edge from another's;
	# covered (H, W): what the bake painted. A strip among strips takes what
	# the one nearer a painted face took. Returns the texels' rows and columns
	# and those each copies, (N,) four times, none where no face it borders is
	# painted
	h, w = covered.shape
	triangles, places, kinds = np.asarray(triangles, float), np.asarray(places, float), np.asarray(kinds)
	islands = parted(triangles, corners)
	order = np.argsort(islands, kind="stable")
	members = np.split(order, np.flatnonzero(np.diff(islands[order])) + 1) if len(order) else []
	waiting = [m for m in members if bare(triangles[m])]
	ready = np.ones(len(triangles), bool)
	for m in waiting:
		ready[m] = False
	sides = {}
	for k, t in enumerate(np.asarray(corners).tolist()):
		for i in range(3):
			sides.setdefault(tuple(sorted((t[i], t[(i + 1) % 3]))), []).append(k)
	took = {}   # each strip's texels painted so far: whence
	while waiting:
		left, done = [], []
		for m in waiting:
			beside = sorted({o for k in m for i in range(3) for o in sides[tuple(sorted((int(corners[k][i]), int(corners[k][(i + 1) % 3]))))] if ready[o] and kinds[o] == kinds[k]})
			if not beside:
				left.append(m)
				continue
			done.append(m)
			own = {}
			for k in m:
				t = triangles[k]
				(x0, y0), (x1, y1) = np.floor(t.min(0) - reach).astype(int), np.ceil(t.max(0) + reach).astype(int)
				xs, ys = np.meshgrid(np.arange(max(x0, 0), min(x1, w - 1) + 1), np.arange(max(y0, 0), min(y1, h - 1) + 1))
				xs, ys = xs.ravel(), ys.ravel()
				weights, distance = closest(t, np.c_[xs + 0.5, ys + 0.5])
				for x, y, share, off in zip(xs, ys, weights, distance):
					if off <= reach and (y, x) not in took and ((y, x) not in own or off < own[y, x][0]):
						own[y, x] = (off, share @ places[k])
			if not own:
				continue
			points = np.array([p for _, p in own.values()])
			best, at = np.full(len(points), np.inf), np.zeros((len(points), 2))
			middle = np.zeros((len(points), 2))
			for o in beside:
				a, b, c = places[o]
				along = b - a
				normal = np.cross(along, c - a)
				if not np.linalg.norm(normal) > 0:
					continue
				along, normal = along / np.linalg.norm(along), normal / np.linalg.norm(normal)
				flat = np.stack([along, np.cross(normal, along)], 1)
				share, off = closest((places[o] - a) @ flat, (points - a) @ flat)
				off = np.hypot(off, (points - a) @ normal)
				nearer = off < best
				best[nearer], at[nearer], middle[nearer] = off[nearer], (share @ triangles[o])[nearer], triangles[o].mean(0)
			for texel, near, inward in zip(own, at, middle):
				# the texel under that point, or the nearest painted one in from
				# the face's edge toward its middle
				run = float(np.linalg.norm(inward - near))
				for step in np.arange(0.0, max(run, 0.5), 0.5):
					x, y = np.floor(near + (inward - near) * (step / run if run > 0 else 0.0)).astype(int)
					if 0 <= x < w and 0 <= y < h and (covered[y, x] or (y, x) in took):
						took[texel] = took.get((y, x), (y, x))
						break
		if not done:
			break
		for m in done:
			ready[m] = True
		waiting = left
	if not took:
		return tuple(np.zeros(0, np.int64) for _ in range(4))
	to, source = np.array(list(took)), np.array(list(took.values()))
	return to[:, 0], to[:, 1], source[:, 0], source[:, 1]


def laid(corners, size, first, last, block=400000):
	# The texels of rows `first` to `last` (not included) of a sheet `size`
	# across that a mesh covers. corners: each triangle's corners on the sheet
	# (T, 3, 2), 0 to 1 from its bottom left. Returns each texel's row and
	# column, the triangle on it and its share of each corner (N, 3), for a
	# texel whose centre a triangle covers or, where none does, which a
	# triangle's edge crosses: a strip narrower than a texel, and a face that
	# narrows to a point, are painted their whole length
	taken = np.full((last - first, size), -1, np.int32)
	shares = np.zeros((last - first, size, 3), np.float32)
	place = np.asarray(corners, float) * size - 0.5   # a whole number is a texel's centre
	low, high = place[:, :, 1].min(1), place[:, :, 1].max(1)
	near = np.flatnonzero((high >= first - 1) & (low <= last))
	for part in range(0, len(near), block):
		own = near[part:part + block]
		p = place[own]
		top, bottom = np.maximum(np.ceil(low[own]), first).astype(np.int64), np.minimum(np.floor(high[own]), last - 1).astype(np.int64)
		rows = np.maximum(bottom - top + 1, 0)
		k = np.repeat(np.arange(len(own)), rows)
		y = (top[k] + np.arange(len(k)) - np.repeat(np.cumsum(rows) - rows, rows)).astype(float)
		a, b, c = p[:, 0], p[:, 1], p[:, 2]
		area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
		turn = np.where(area < 0, -1.0, 1.0)
		# the stretch of each row inside all three edges
		start, stop = np.full(len(k), -np.inf), np.full(len(k), np.inf)
		for i, j in ((0, 1), (1, 2), (2, 0)):
			from_, to = p[:, i][k], p[:, j][k]
			slope = (to[:, 1] - from_[:, 1]) * turn[k]
			reach = (to[:, 0] - from_[:, 0]) * turn[k] * (y - from_[:, 1])
			with np.errstate(divide="ignore", invalid="ignore"):
				at = from_[:, 0] + reach / slope
			stop = np.where(slope > 1e-12, np.minimum(stop, at), stop)
			start = np.where(slope < -1e-12, np.maximum(start, at), start)
		sound = np.isfinite(start) & np.isfinite(stop) & (np.abs(area[k]) > 1e-9)
		x0 = np.clip(np.ceil(np.where(sound, start, 0) - 1e-6), 0, size - 1).astype(np.int64)
		x1 = np.clip(np.floor(np.where(sound, stop, -1) + 1e-6), -1, size - 1).astype(np.int64)
		wide = np.where(sound, np.maximum(x1 - x0 + 1, 0), 0)
		n = np.repeat(np.arange(len(k)), wide)
		x = x0[n] + np.arange(len(n)) - np.repeat(np.cumsum(wide) - wide, wide)
		t, yy = k[n], y[n]
		one = ((b[t, 0] - x) * (c[t, 1] - yy) - (b[t, 1] - yy) * (c[t, 0] - x)) / area[t]
		two = ((c[t, 0] - x) * (a[t, 1] - yy) - (c[t, 1] - yy) * (a[t, 0] - x)) / area[t]
		row = yy.astype(np.int64) - first
		taken[row, x] = own[t]
		shares[row, x] = np.stack([one, two, 1 - one - two], -1)
	# the edges, half a texel a step, into what is still bare
	for part in range(0, len(near), block):
		own = near[part:part + block]
		p = place[own]
		for i, j in ((0, 1), (1, 2), (2, 0)):
			steps = np.maximum(np.ceil(np.linalg.norm(p[:, j] - p[:, i], axis=1) * 2), 1).astype(np.int64) + 1
			t = np.repeat(np.arange(len(own)), steps)
			along = (np.arange(len(t)) - np.repeat(np.cumsum(steps) - steps, steps)) / (steps[t] - 1)
			q = p[t, i] + along[:, None] * (p[t, j] - p[t, i])
			x, row = np.floor(q[:, 0] + 0.5).astype(np.int64), np.floor(q[:, 1] + 0.5).astype(np.int64) - first
			ok = (row >= 0) & (row < last - first) & (x >= 0) & (x < size)
			t, along, x, row = t[ok], along[ok], x[ok], row[ok]
			bare = taken[row, x] < 0
			t, along, x, row = t[bare], along[bare], x[bare], row[bare]
			share = np.zeros((len(t), 3), np.float32)
			share[:, i], share[:, j] = 1 - along, along
			taken[row, x], shares[row, x] = own[t], share
	row, column = np.nonzero(taken >= 0)
	return row + first, column, taken[row, column], shares[row, column]


def between(image, rows, columns, scale):
	# An image (H, W) or (H, W, C) read between its texels at the centres of
	# those of a sheet `scale` times as fine
	h, w = image.shape[:2]
	y, x = np.clip((rows + 0.5) / scale - 0.5, 0, h - 1), np.clip((columns + 0.5) / scale - 0.5, 0, w - 1)
	y0, x0 = np.minimum(y.astype(np.int64), h - 2), np.minimum(x.astype(np.int64), w - 2)
	fy, fx = (y - y0).astype(np.float32), (x - x0).astype(np.float32)
	if image.ndim == 3:
		fy, fx = fy[:, None], fx[:, None]
	return (image[y0, x0] * (1 - fx) + image[y0, x0 + 1] * fx) * (1 - fy) + (image[y0 + 1, x0] * (1 - fx) + image[y0 + 1, x0 + 1] * fx) * fy


class Cells:
	# Points (N, 3) indexed by the cube of side `size` (metres) each lies in,
	# so what lies near a short segment or a fastener's head is read from a
	# few cubes rather than a slab of the whole jet: thousands of traced
	# segments, each read against every texel in its stations' slab, ran to
	# billions of distances
	def __init__(self, points, size):
		self.size = size
		cell = np.floor(points / size).astype(np.int64)
		self.low = cell.min(0)
		cell -= self.low
		self.span = cell.max(0) + 1
		key = (cell[:, 0] * self.span[1] + cell[:, 1]) * self.span[2] + cell[:, 2]
		self.order = np.argsort(key, kind="stable")
		self.keys = key[self.order]
		# the cubes that hold any: where each one's points start in that
		# order, past the last where they end, and its middle
		first = np.flatnonzero(np.concatenate([[True], self.keys[1:] != self.keys[:-1]]))
		self.starts = np.concatenate([first, [len(key)]])
		self.middles = (cell[self.order[first]] + self.low + 0.5) * size

	def near(self, a, b, reach):
		# indices of the points in every cube within `reach` of the box round a and b
		lo = np.floor((np.minimum(a, b) - reach) / self.size).astype(np.int64) - self.low
		hi = np.floor((np.maximum(a, b) + reach) / self.size).astype(np.int64) - self.low
		lo, hi = np.maximum(lo, 0), np.minimum(hi, self.span - 1)
		if (hi < lo).any():
			return np.zeros(0, np.int64)
		out = []
		for i in range(lo[0], hi[0] + 1):
			for j in range(lo[1], hi[1] + 1):
				first = (i * self.span[1] + j) * self.span[2]
				start = np.searchsorted(self.keys, first + lo[2])
				end = np.searchsorted(self.keys, first + hi[2], side="right")
				if end > start:
					out.append(self.order[start:end])
		return np.concatenate(out) if out else np.zeros(0, np.int64)


def joined(segments, keys=None):
	# The line each segment (M, 2, 3) belongs to: segments sharing an end
	# joined, as a line's corners are laid one after another and a door's
	# outline closes on itself. Returns one index a segment, its line's: the
	# least of its segments' `keys` (M integers, default each its own index),
	# so a line keyed by where it was given (layout.panels) keeps its key
	# however many segments laying it on the skin made
	segments = np.asarray(segments, float)
	parent = list(range(len(segments)))

	def root(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i
	first = {}
	for i, ends in enumerate(segments):
		for end in ends:
			key = tuple(np.round(end, 6))
			if key in first:
				a, b = root(i), root(first[key])
				parent[max(a, b)] = min(a, b)
			else:
				first[key] = i
	roots = np.array([root(i) for i in range(len(segments))])
	if keys is None:
		return roots
	keys = np.asarray(keys)
	least = {}
	for r, k in zip(roots, keys):
		least[r] = min(least.get(r, k), k)
	return np.array([least[r] for r in roots])


def named(name):
	# The key a door's or a hinged surface's seam steps the panels' tones by
	# (tones(), draw()): its name's, past every line layout.panels gives, so
	# the build and check.py key it alike however its outline's segments were
	# laid
	return 1000000 + zlib.crc32(name.encode()) % 1000000


def bordering(faces, lying):
	# A hinged surface's seam as the edges of its faces (each a list of
	# corner indices) that two faces share, one lying against the part the
	# seam is drawn on (lying 1: the cut's wall, an end, on the panel the
	# surface was cut from) and the other in the open (0); a face lying
	# against a part whose own seam this is (-1) borders nothing here. Each
	# edge as its corners' indices, the lower first, in the order met
	owners = {}
	for k, face in enumerate(faces):
		for i in range(len(face)):
			edge = tuple(sorted((face[i], face[(i + 1) % len(face)])))
			owners.setdefault(edge, []).append(k)
	return [edge for edge, ks in owners.items() if len(ks) == 2 and sorted(lying[k] for k in ks) == [0, 1]]


def settled(segments, grid=0.01):
	# Segments (M, 2, 3), source inches, laid out alike however they came: a
	# hinged surface's seam comes from Blender's mesh in the build and from
	# the exported triangles in check.py, each with its corners and edges in
	# its own order, and the panels' tones run a line from its first segment
	# (oriented()) and join lines by their ends (joined()). Each end on a
	# grid of `grid`, each segment from its lesser end, those of no length
	# dropped, in order of their ends; and the index each came from
	s = np.round(np.asarray(segments, float).reshape(-1, 2, 3) / grid) * grid
	swap = np.array([tuple(a) > tuple(b) for a, b in s], bool)
	s[swap] = s[swap][:, ::-1]
	keep = [i for i in range(len(s)) if np.abs(s[i, 0] - s[i, 1]).max() > grid / 2]
	order = np.array(sorted(keep, key=lambda i: tuple(s[i].reshape(-1))), int)
	return s[order] if len(order) else s[:0], order


SLANT = (1.0, 0.618, 0.382)   # which of a line's ends is the lesser (oriented())


def oriented(segments):
	# A joined line's segments (M, 2, 3) turned to run one way along it, the
	# first by its ends from its lesser end and each one after it to follow
	# on from its neighbour; a
	# closed line (no free end) then runs so its area's largest component is
	# positive, a rule its frame alone decides, so the build and check.py
	# turn it alike however its edges came (by the skin's normals round it,
	# the build counted a well's walls and the doors' insides and turned the
	# right nose door the other way). A door's outline came as the mesh's
	# edges, each its own way round, and its tone flipped from one edge to
	# the next round the door. The segments are first laid out alike however
	# they came, each from its lesser end and in the order of their ends, so
	# a line whose turn its first segment decides (one with a free end, or
	# doors' outlines meeting three at a corner) turns alike in the build and
	# check.py, which hand its edges over each in its own order. The lesser
	# end is the one lesser along SLANT, a direction no line runs square to:
	# by the first coordinate alone a frame's joint, all at one station, turned
	# on its last digits, one way in the build and the other in check.py
	segments = np.array(segments, float)
	ends = [tuple(np.round(e, 6)) for e in segments.reshape(-1, 3)]
	reach = lambda end: end[0] * SLANT[0] + end[1] * SLANT[1] + end[2] * SLANT[2]
	for i in range(len(segments)):
		if reach(ends[2 * i]) > reach(ends[2 * i + 1]):
			segments[i] = segments[i][::-1]
			ends[2 * i], ends[2 * i + 1] = ends[2 * i + 1], ends[2 * i]
	order = sorted(range(len(segments)), key=lambda i: (reach(ends[2 * i]), reach(ends[2 * i + 1])))
	segments = segments[order] if len(order) else segments
	ends = [e for i in order for e in (ends[2 * i], ends[2 * i + 1])]
	touching = {}
	for i in range(len(segments)):
		for j in (0, 1):
			touching.setdefault(ends[2 * i + j], []).append((i, j))
	done = np.zeros(len(segments), bool)
	for first in range(len(segments)):
		if done[first]:
			continue
		done[first] = True
		queue = [first]
		while queue:
			i = queue.pop()
			for j in (0, 1):
				for k, side in touching[ends[2 * i + j]]:
					if done[k]:
						continue
					# a neighbour at this segment's end starts there; at its start, ends there
					if side == j:
						segments[k] = segments[k][::-1]
						ends[2 * k], ends[2 * k + 1] = ends[2 * k + 1], ends[2 * k]
					done[k] = True
					queue.append(k)
	counts = {}
	for e in ends:
		counts[e] = counts.get(e, 0) + 1
	if len(segments) > 2 and all(c % 2 == 0 for c in counts.values()):
		area = np.cross(segments[:, 0] - segments[0, 0], segments[:, 1] - segments[0, 0]).sum(0) / 2
		if area[np.argmax(np.abs(area))] < 0:
			segments = segments[:, ::-1]
	return segments


def mixed(values):
	# splitmix64's finaliser on uint64s: every output bit hangs on every input
	# bit, so keys a fixed distance apart draw unrelated numbers
	z = np.asarray(values, np.uint64)
	with np.errstate(over="ignore"):
		z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
		z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
	return z ^ (z >> np.uint64(31))


def draw(keys, seed):
	# a draw from the normal distribution for each integer key, the same each
	# build. A multiplicative hash's draws ran in step for keys a fixed
	# distance apart: each panel line's mirror image, a fixed count of
	# segments after it, stepped the paint by nearly the same amount, and the
	# tones read the same on both sides
	with np.errstate(over="ignore"):
		h = mixed(np.asarray(keys, np.int64).astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15) + np.uint64(int(seed * 1e6)))
	u = ((h >> np.uint64(11)).astype(np.float64) + 0.5) / 2.0 ** 53
	v = ((mixed(h) >> np.uint64(11)).astype(np.float64) + 0.5) / 2.0 ** 53
	return np.sqrt(-2 * np.log(u)) * np.cos(2 * math.pi * v)


def nearest(cells, segments, reach):
	# Which of the points (cells, Cells) can have which segment (M, 2, 3) of a
	# line as their nearest within `reach`: a list, one a segment, of [first,
	# last) runs of the points' order (cells.order), and with them each run's
	# place among the line's own points, whose count comes first. A cube's
	# points lie within half its diagonal of its middle, so only a segment as
	# near the middle as the nearest, less a diagonal, can be nearest to one
	half = cells.size * math.sqrt(3) / 2 + 1e-6
	ends = segments.reshape(-1, 3)
	close = np.flatnonzero(((cells.middles > ends.min(0) - reach - half) & (cells.middles < ends.max(0) + reach + half)).all(1))
	runs, count = [[] for _ in segments], 0
	a, d = segments[:, 0], segments[:, 1] - segments[:, 0]
	square = np.maximum((d * d).sum(1), 1e-18)
	for part in range(0, len(close), 4096):
		cubes = close[part:part + 4096]
		q = cells.middles[cubes][:, None] - a
		t = np.clip((q * d).sum(2) / square, 0, 1)
		gap = np.linalg.norm(q - t[..., None] * d, axis=2)
		least = gap.min(1)
		kept = least < reach + half
		sizes = cells.starts[cubes + 1] - cells.starts[cubes]
		places = count + np.cumsum(sizes * kept) - sizes * kept
		count += int((sizes * kept).sum())
		cube, segment = np.nonzero((gap <= least[:, None] + 2 * half) & kept[:, None])
		for m in np.unique(segment):
			c = cube[segment == m]
			runs[m].append((cells.starts[cubes[c]], sizes[c], places[c]))
	return count, [tuple(np.concatenate(x) for x in zip(*r)) if r else None for r in runs]


def spans(starts, sizes):
	# The indices of runs laid end to end: each from its start, as many as its size
	at = np.repeat(starts - np.concatenate([[0], np.cumsum(sizes)[:-1]]), sizes)
	return at + np.arange(len(at))


def tones(points, normals, segments, lines, spread, reach, seed=0.37, chunk=200000):
	# The panels' tones, a factor about 1 at each point of the skin (N, 3,
	# inches, any frame; normals (N, 3), its skin's): the paint steps across
	# each panel line (segments (M, 2, 3), lines (M) the line each is part
	# of, joined()) by as much as two panels' tones differ, a normal spread
	# of `spread` each (the step's spread `spread` times root 2), half the
	# step up on one side and half down on the other. The step holds out to
	# half `reach` either side and eases away by `reach`; past a line's free
	# end it spreads across as wide as the point lies beyond the end, and
	# eases away by half `reach`. The lines the photos traced seldom close a
	# panel: walled off by them, one panel held nine tenths of the skin
	points, normals = np.asarray(points, float), np.asarray(normals, float)
	segments, lines = np.asarray(segments, float), np.asarray(lines)
	out = np.ones(len(points))
	if not len(segments):
		return out
	# each point is measured against the few segments that can be its nearest
	# (nearest()): against every one of its line's, a door's outline of
	# hundreds each read against every texel within `reach` took 17 minutes
	cells = Cells(points, reach / 12)
	names, which = np.unique(lines, return_inverse=True)
	steps = spread * math.sqrt(2) * draw(names, seed)
	for k in range(len(names)):
		seg = oriented(segments[which == k])
		ends, counts = np.unique(np.round(seg.reshape(-1, 3), 6), axis=0, return_counts=True)
		free = {tuple(e) for e, c in zip(ends, counts) if c == 1}
		loose = np.array([[tuple(np.round(a, 6)) in free, tuple(np.round(b, 6)) in free] for a, b in seg])
		count, runs = nearest(cells, seg, reach)
		pick, best = np.zeros(count, np.int64), np.full(count, np.inf)
		off, beyond = np.zeros(count), np.zeros(count)
		for (a, b), (open_a, open_b), run in zip(seg, loose, runs):
			d = b - a
			length = float(np.linalg.norm(d))
			if length < 1e-9 or run is None:
				continue
			along = d / length
			starts, sizes, places = run
			theirs, mine = cells.order[spans(starts, sizes)], spans(places, sizes)
			for part in range(0, len(mine), chunk):
				index, own = theirs[part:part + chunk], mine[part:part + chunk]
				q = points[index] - a
				raw = q[:, 0] * along[0] + q[:, 1] * along[1] + q[:, 2] * along[2]
				t = np.clip(raw, 0.0, length)
				gap = np.linalg.norm(q - t[:, None] * along, axis=1)
				closer = gap < best[own]
				index, own, raw = index[closer], own[closer], raw[closer]
				pick[own], best[own] = index, gap[closer]
				off[own] = np.einsum("ij,ij->i", np.cross(along, q[closer]), normals[index])
				beyond[own] = np.where(raw < 0, -raw if open_a else 0.0, np.where(raw > length, raw - length if open_b else 0.0, 0.0))
		side = np.clip(off / np.maximum(beyond, 0.01), -1.0, 1.0)
		hold = (1 - smoothstep(best, reach / 2, reach)) * (1 - smoothstep(beyond, 0.0, reach / 2))
		out[pick] += steps[k] / 2 * side * hold
	return out


def grimed(points, segments, spec):
	# The dirt lodged along the panel lines and seams, a factor a point (points
	# (N, 3), inches; segments (M, 2, 3)): `amount` at the line, none past
	# `reach` from it, coming and going along it
	gap = np.full(len(points), np.inf)
	cells = Cells(points, spec["reach"])
	for a, b in np.asarray(segments, float):
		pick = cells.near(a, b, spec["reach"])
		if not len(pick):
			continue
		q, d = points[pick], b - a
		t = np.clip(((q - a) @ d) / max(float(d @ d), 1e-12), 0, 1)
		gap[pick] = np.minimum(gap[pick], np.linalg.norm(q - (a + t[:, None] * d), axis=1))
	out = np.ones(len(points))
	near = np.flatnonzero(gap < spec["reach"])
	if len(near):
		lodged = np.clip(0.5 + (missile.noise(np.asarray(points[near], float), 5.0, 73) - 0.5) / missile.SPREAD * 0.35, 0, 1)
		out[near] -= spec["amount"] * (1 - smoothstep(gap[near], 0, spec["reach"])) * lodged
	return out


def smoothstep(x, a, b):
	t = np.clip((x - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def weathering(inches, station, up, tone, wear, stained=1.0):
	# The light weathering every skin is laid over (plan #8 Weathering), a
	# factor on the paint a point: the panels' tones (tone, tones()); a fine
	# mottle; grime in streaks along the stations under the aft fuselage,
	# from wear.grime from to full (FS), on skin facing down past its
	# facing; and the exhaust's staining, darker towards the nozzles, from
	# wear.exhaust from to full. inches: each point in inches (any frame,
	# for the noise); station: its FS; up: its normal's upward part;
	# stained: 1 where the grime and staining may lie, 0 on the flying
	# surfaces (wear.clean), which the photos show clean
	g, e = wear["grime"], wear["exhaust"]
	mottle = (missile.noise(inches, 4.0, 23) - 0.5) / missile.SPREAD
	streak = missile.noise(inches * np.array([0.08, 1.0, 1.0]), 1.5, 29)   # features about 19 in along the stations and 1.5 in across
	under = smoothstep(-up, -g["facing"], -g["facing"] + 0.3)
	grime = g["amount"] * smoothstep(station, g["from"], g["full"]) * under * np.clip((streak - 0.35) / 0.4, 0, 1) * stained
	exhaust = e["amount"] * smoothstep(station, e["from"], e["full"]) * (0.6 + 0.4 * streak) * stained
	return tone * (1 + wear["mottle"] * mottle) * (1 - grime) * (1 - exhaust)


def line(off, wide, dark):
	# A line `wide` across at no distance, `dark` of the tone beside it, its
	# edges as soft as a third of it: a factor. off: distances either side
	return 1 - (1 - dark) * (1 - smoothstep(np.abs(off), wide / 3, wide * 2 / 3))


def flaps(spec, count, runs, place, facing, aft):
	# The colour (N, 3) of points on a nozzle's flaps (layout.paint.nozzle
	# spec; count: flaps a nozzle). runs: the outer flaps' start and exit, the
	# throat and the stepped tabs' station, FS; and how far round the tabs
	# step, a share of a flap, clockwise seen from behind. place: each point's FS, degrees round its
	# engine's axis from the top, + outboard, its side (1 or -1) and its
	# distance from the axis, inches; facing: how far it faces out from the
	# axis; aft: how far aft. Outside, bare metal, streaked along each flap and
	# rippled across it, each flap a tone of its own, dark in the seams and
	# shaded beside them where the next flap stands over it; inside, the
	# divergent flaps, sooty along their seams and towards the throat, their
	# slots down the middle; the convergent flaps and the duct beyond, dark;
	# and the exit's ring of brackets
	start, exit_, throat, tabs, jog = runs
	station, turn, side, out = place
	metal, dark = (np.array(spec[k], np.float32) / 255 for k in ("outer", "deep"))
	outside = facing >= -0.3
	divergent = (station >= throat) & ~outside
	width = 360 / count
	shifted = turn / width + 0.5 - np.where(outside & (station > tabs), jog * side, 0.0)
	across, flap = shifted % 1, np.floor(shifted).astype(int) % count
	inch = np.radians(width) * out                      # a flap's width there
	s = spec["streaks"]
	flat = np.stack([station * 0.12, turn * 0.35, side * 50.0], -1)
	own = draw(flap + 100 * (side > 0), 0.61) * s["flap"]
	tone = 1 + (missile.noise(flat, 1.0, 41) - 0.5) / missile.SPREAD * s["amount"] + own
	# outside: ripples across the flap, the seams, and the joint at the start
	ripple = (missile.noise(np.stack([station * 1.1, turn * 0.06, side * 50.0 + flap * 9.0], -1), 1.0, 43) - 0.5) / missile.SPREAD * s["ripple"]
	wide, black, reach, shaded = spec["seams"]
	near = np.where(side > 0, across, 1 - across) * inch   # from the seam whose flap stands over this one
	seam = line(np.minimum(across, 1 - across) * inch, wide, black) * (1 - (1 - shaded) * (1 - smoothstep(near, 0.0, reach)))
	joint = line(station - start, *spec["joint"])
	skin = metal * (np.clip(tone + ripple, 0.5, 1.5) * seam * joint)[:, None]
	# inside: how far from the exit (0) to the throat (1), and the soot
	lining = spec["lining"]
	along = (exit_ - station) / (exit_ - throat)
	edge, sooty = lining["seams"]
	deep, black = lining["throat"]
	soot = (sooty + (1 - sooty) * smoothstep(np.minimum(across, 1 - across), 0.0, edge)) * (black + (1 - black) * smoothstep(1 - along, 0.0, deep))
	inside = np.array(spec["inner"], np.float32) / 255 * (np.clip(tone, 0.5, 1.5) * soot)[:, None]
	long, high = lining["slot"]
	for where, off in lining["slots"]:
		hole = (np.abs((across - 0.5) * inch - off) < long / 2) & (np.abs(along - where) * (exit_ - throat) < high / 2)
		inside[hole] = dark
	colour = np.where(outside[:, None], skin, np.where(divergent[:, None], inside, dark))
	# the exit's ring, which looks aft: brackets standing light on the dark
	b = spec["brackets"]
	light = np.abs(across * b["count"] % 1 - 0.5) * inch / b["count"] < b["wide"] / 2
	return np.where((aft > 0.7)[:, None], np.where(light[:, None], np.array(b["colour"], np.float32) / 255, dark), colour).astype(np.float32)


def fairing(spec, start, station, turn, side, radius):
	# The colour (N, 3) of the ring of bare panels round a nozzle, ahead of its
	# flaps (layout.paint.nozzle ring): each panel a tone of its own, soot
	# streaking aft from the seams between them on its lower half, a line at
	# its front edge. place as flaps(); radius: the ring's, inches
	r = spec["ring"]
	width = 360 / r["panels"]
	panel, across = np.floor(turn / width).astype(int) % r["panels"], turn / width % 1
	inch = np.radians(width) * radius
	seam = line(np.minimum(across, 1 - across) * inch, *r["seam"])
	flat = np.stack([station * 0.03, turn * 0.7, side * 50.0 + 7], -1)
	under = smoothstep(-np.cos(np.radians(turn)), -0.2, 0.5)
	soot = r["soot"] * under * np.clip((missile.noise(flat, 1.0, 47) - 0.5) / 0.2, 0, 1)
	tone = 1 + draw(panel + 100 * (side > 0), 0.37) * r["spread"]
	front = line(station - r["from"], *r["seam"])
	return (np.array(r["colour"], np.float32) / 255 * (tone * seam * front * (1 - soot) * line(station - start, *spec["joint"]))[:, None]).astype(np.float32)


def streaked(places, spec):
	# The wear of skin no photo reads, a log brightness a point (places: FS, WL
	# and BL, inches): faint streaks along the stations, as the air and the
	# rain draw them, `wide` inches across and `long` along, over a slow drift
	# (spec fill: `streak` and `drift`, each a spread). A million points at a
	# time: the noise's octaves over all of them at once took gigabytes
	out = np.zeros(len(places), np.float32)
	for start in range(0, len(places), 1000000):
		p = places[start:start + 1000000].astype(np.float64)
		fine = missile.noise(p * np.array([spec["wide"] / spec["long"], 1.0, 1.0]), spec["wide"], 67)
		slow = missile.noise(p * np.array([0.4, 1.0, 1.0]), spec["slow"], 71)
		out[start:start + 1000000] = (spec["streak"] * (fine - 0.5) + spec["drift"] * (slow - 0.5)) / missile.SPREAD
	return out


def patches(places, size, share, seed=73):
	# Where a coat has worn through in patches, 0 to 1 a point (places, inches):
	# about `share` of a wide surface, in ragged blots about `size` inches
	# across. A part a few blots long holds more or less than its share: `seed`
	# picks a scatter that lies on it right
	blots = (missile.noise(places, size, seed) - 0.5) + 0.35 * (missile.noise(places, size / 4, seed + 6) - 0.5)
	spread = missile.SPREAD * math.sqrt(1 + 0.35 ** 2)
	return np.clip((blots / spread - level(share)) * 5 + 0.5, 0, 1).astype(np.float32)


def level(share):
	# How many spreads above its mean a normal draw is met or passed by `share`
	# of the time
	low, high = -6.0, 6.0
	for _ in range(40):
		middle = (low + high) / 2
		if 0.5 * math.erfc(middle / math.sqrt(2)) > share:
			low = middle
		else:
			high = middle
	return (low + high) / 2


def between_sides(values, spec, side, station, height, sides=2):
	# A sheet of the jet's two sides, the right (side 0) above the left (1), or
	# of so many faces one above the other, read between the pixels of one
	# side's share at stations and heights, inches
	half = len(values) // sides
	(s0, _), (_, w1) = spec["box"]
	x = np.clip((station - s0) * spec["scale"] - 0.5, 0, values.shape[1] - 1.001)
	y = np.clip((w1 - height) * spec["scale"] - 0.5, 0, half - 1.001)
	i, j = x.astype(int), y.astype(int)
	u, v = (x - i).astype(np.float32), (y - j).astype(np.float32)
	j = j + side * half
	return (values[j, i] * (1 - u) + values[j, i + 1] * u) * (1 - v) + (values[j + 1, i] * (1 - u) + values[j + 1, i + 1] * u) * v


def facing_side(places, normals, sheet, spec, near):
	# How far each point of the skin is what the photos of its side read
	# (wear.py's sheet and its spec), 0 to 1, on the right (0) and the left (1):
	# skin facing their way, within `near` inches of where the sheet's green
	# says the skin they read stands, not the fin's behind it nor a wing's edge
	# before it. The left's faces and places are the right's mirrored
	(s0, s1), (w0, w1) = spec["box"]
	scale, half = spec["scale"], len(sheet) // 2
	left = (places[:, 2] < 0).astype(int)
	facing = smoothstep(normals[:, 2] * np.where(left, -1, 1), 0.25, 0.55)
	facing = facing * ((places[:, 0] > s0) & (places[:, 0] < s1) & (places[:, 1] > w0) & (places[:, 1] < w1))
	column = np.clip(((places[:, 0] - s0) * scale).astype(int), 0, sheet.shape[1] - 1)
	row = np.clip(((w1 - places[:, 1]) * scale).astype(int), 0, half - 1)
	return left, [facing * (np.abs(sheet[row + side * half, column, 1].astype(np.float32) - np.abs(places[:, 2])) < near) for side in (0, 1)]


def worn(places, normals, sheet, spec):
	# The paint's wear as the reference jet's photos show it (wear.py's sheet:
	# red the log brightness either side of 128, SPAN at its ends; green how
	# far out the skin read stands; blue how well it is known; the right side
	# above the left), a brightness factor a point. places: FS, WL and BL,
	# inches; normals: the skin's, along the same three. A point takes its own
	# side's wear where the photos read that very skin (facing_side()); where
	# none did, the other side's at its mirror image; and where neither was
	# seen, as on the top, the wings and the belly, the faint streaks such skin
	# shows (streaked(), spec fill)
	places, normals = np.asarray(places, np.float32), np.asarray(normals, np.float32)
	tone = (sheet[..., 0].astype(np.float32) - 128) / 127 * spec["span"]
	sure = sheet[..., 2].astype(np.float32) / 255
	left, seen = facing_side(places, normals, sheet, spec, spec["near"])
	out = streaked(places, spec["fill"])
	for side in (1 - left, left):
		known = between_sides(sure, spec, side, places[:, 0], places[:, 1]) * np.where(side, seen[1], seen[0])
		out = out * (1 - known) + between_sides(tone, spec, side, places[:, 0], places[:, 1]) * known
	return np.exp(spec["amount"] * out).astype(np.float32)


def ahead(cap, station, waterline):
	# How far ahead of the radome cap's joint (layout.paint cap) places stand,
	# inches along the stations: the joint leans forward going up, `lean` in
	# an inch, square to the nosecone's drooped axis
	return cap["station"] - cap["lean"] * (waterline - cap["waterline"]) - station


def within(points, stations, heights):
	# Whether each place lies inside an outline [FS, WL]
	inside, points = np.zeros(stations.shape, bool), np.array(points, float)
	for (s0, w0), (s1, w1) in zip(points, np.roll(points, -1, 0)):
		across = (heights < w0) != (heights < w1)
		inside ^= across & (stations < s0 + (heights - w0) * (s1 - s0) / (w1 - w0 if w1 != w0 else 1.0))
	return inside


DEPTHS = {}
PITCH = 2   # depths()'s pixels an inch


def depths(spec, faces):
	# How deep each place of a sheet's box lies inside the pieces of skin read
	# for it (layout.paint.grain skin), inches from the nearest piece's edge, 0
	# outside them all: a sheet a face named, one above the other, PITCH pixels
	# an inch
	key = json.dumps([spec["skin"], spec["box"], faces])
	if key not in DEPTHS:
		(s0, s1), (w0, w1) = spec["box"]
		x, y = np.meshgrid(s0 + (np.arange(int((s1 - s0) * PITCH)) + 0.5) / PITCH, w1 - (np.arange(int((w1 - w0) * PITCH)) + 0.5) / PITCH)
		out = []
		for face in faces:
			deep = np.zeros(x.shape)
			for piece in spec["skin"]:
				if piece["face"] != face:
					continue
				points, least = np.array(piece["points"], float), np.full(x.shape, np.inf)
				for a, b in zip(points, np.roll(points, -1, 0)):
					run = b - a
					t = np.clip(((x - a[0]) * run[0] + (y - a[1]) * run[1]) / max(float(run @ run), 1e-9), 0, 1)
					least = np.minimum(least, np.hypot(x - a[0] - t * run[0], y - a[1] - t * run[1]))
				deep = np.maximum(deep, np.where(within(points, x, y), least, 0))
			out.append(deep.astype(np.float32))
		DEPTHS[key] = np.concatenate(out)
	return DEPTHS[key]


def read_detail(grain, spec, faces, side, places):
	# A detail sheet (grain.py) at places on one of the faces it holds: the log
	# brightness, and how far a photo read it, 0 to 1. Whole wherever its
	# pixels all know, and gone where half of them do not; and coming in over
	# `edge` inches from the edge of the skin read, where the traced lines give way
	(s0, s1), (w0, w1) = spec["box"]
	inside = (places[:, 0] > s0) & (places[:, 0] < s1) & (places[:, 1] > w0) & (places[:, 1] < w1)
	tone = np.where(grain > 0, (grain.astype(np.float32) - 128) / 127 * spec["span"], 0)
	some = between_sides((grain > 0).astype(np.float32), spec, side, places[:, 0], places[:, 1], len(faces)) * inside
	read = between_sides(tone, spec, side, places[:, 0], places[:, 1], len(faces)) / np.maximum(some, 1e-3)
	share = smoothstep(some, 0.5, 1.0)
	if spec.get("edge"):
		deep = between_sides(depths(spec, faces), {"box": spec["box"], "scale": PITCH}, side, places[:, 0], places[:, 1], len(faces))
		share = share * smoothstep(deep, 0.0, spec["edge"])
	return read, share


def grained(places, normals, grain, spec, sheet, wear, inner=None):
	# The photos' fine detail at points of the skin (grain.py's sheet and its
	# spec, layout.paint.grain; places and normals as worn()'s, and its sheet
	# and spec, which say where the skin read stands): a brightness factor a
	# point, 1 where no photo read it, and how far one did, 0 to 1. A point
	# takes its own side's, else the other's at its mirror image. inner: the
	# sheet of the fins' inner faces, the detail above and how far out the skin
	# read stands below, inches (spec inner), laid on both, and below that the
	# left one's own (inner left), laid on it wherever a photo reads it
	places, normals = np.asarray(places, np.float32), np.asarray(normals, np.float32)
	left, seen = facing_side(places, normals, sheet, wear, spec["near"])
	out, sure = np.zeros(len(places), np.float32), np.zeros(len(places), np.float32)
	for side in (1 - left, left):
		read, share = read_detail(grain, spec, ["right", "left"], side, places)
		share = share * np.where(side, seen[1], seen[0])
		out, sure = out * (1 - share) + read * share, sure * (1 - share) + share
	if inner is not None:
		own = {**spec, **spec["inner"]}
		tone, stands, port = (np.split(inner, 3) if "left" in own else (*np.split(inner, 2), None))
		read, share = read_detail(tone, own, ["inner"], 0, places)
		if port is not None:
			# the left fin's own where a photo reads it
			mark, much = read_detail(port, {**own, **own["left"]}, ["inner"], 0, places)
			much = much * left
			read, share = (read * share * (1 - much) + mark * much) / np.maximum(share * (1 - much) + much, 1e-6), share * (1 - much) + much
		(s0, _), (_, w1) = own["box"]
		column = np.clip(((places[:, 0] - s0) * own["scale"]).astype(int), 0, stands.shape[1] - 1)
		row = np.clip(((w1 - places[:, 1]) * own["scale"]).astype(int), 0, len(stands) - 1)
		inward = smoothstep(-normals[:, 2] * np.where(left, -1, 1), 0.25, 0.55)
		share = share * inward * (np.abs(stands[row, column].astype(np.float32) - np.abs(places[:, 2])) < own["near"])
		out, sure = out * (1 - share) + read * share, sure * (1 - share) + share
	return np.exp(spec["amount"] * out).astype(np.float32), sure.astype(np.float32)


def soften(shade, where, covered, size, sigma=1.0, reach=2, buried=0.02, lent=None):
	# The occlusion bake's noise smoothed within each island: 48 samples a
	# texel leave 0.4-0.5% of noise from texel to texel, blotches 0.47 in
	# across up close. Each covered texel takes a Gaussian mean (`sigma`
	# texels, out to `reach`) of the neighbours the bake reached that lie on
	# the jet within half as far again as their step across the atlas (across
	# an island's edge the next texel lies elsewhere on the jet) and are not
	# buried: a texel whose sample lay inside another part saw nothing, and
	# its black ran along the fin fairing's edges in a sawtooth. A buried
	# texel takes its unburied neighbours' shade; one with none keeps its own.
	# The texels lent a strip too narrow for the bake (`lent`, finish.lent())
	# hold the shade cast there and are never buried, and they and the bake's
	# own are each smoothed among their own kind only: a closed door's edge
	# in its crack casts no light at all, and read as buried it took the
	# light of the door's face, whose margin the packing had laid beside it,
	# 0.5 where its cast was 0. A band at a time (bands()), in float64 however
	# the arrays are given: a texel reads `reach` rows each side
	out = np.empty(shade.shape)
	for start, stop, low, high in bands(len(shade), reach):
		part = softened(np.asarray(shade[low:high], float), np.asarray(where[low:high], float), covered[low:high], size[low:high] if np.ndim(size) else size, sigma, reach, buried, None if lent is None else lent[low:high])
		out[start:stop] = part[start - low:stop - low]
	return out


def softened(shade, where, covered, size, sigma, reach, buried, lent):
	# soften() over one band
	h, w = shade.shape
	lent = np.zeros((h, w), bool) if lent is None else lent
	keep = covered & ((shade >= buried) | lent)
	padded = lambda a, v: np.pad(a, [(reach, reach), (reach, reach)] + [(0, 0)] * (a.ndim - 2), constant_values=v)
	shade_, where_, keep_, lent_ = padded(shade, 0.0), padded(where, 1e9), padded(keep, False), padded(lent, False)
	total, weight = np.zeros((h, w)), np.zeros((h, w))
	for dy in range(-reach, reach + 1):
		for dx in range(-reach, reach + 1):
			if dx * dx + dy * dy > reach * reach:
				continue
			k = math.exp(-(dx * dx + dy * dy) / (2 * sigma * sigma))
			cut = (slice(reach + dy, reach + dy + h), slice(reach + dx, reach + dx + w))
			near = np.linalg.norm(where_[cut] - where, axis=-1) <= 1.5 * math.hypot(dx, dy) * size
			m = keep_[cut] & near & covered & (lent_[cut] == lent)
			total += np.where(m, k * shade_[cut], 0.0)
			weight += np.where(m, k, 0.0)
	return np.where(covered & (weight > 0), total / np.maximum(weight, 1e-12), shade)


def shaded(shade, where, covered, size, lent, deep):
	# soften() over the atlas, the texels down an open duct (`deep`) apart from
	# the rest: a sample or none of the bake's 48 finds the sky from there, so
	# black is the light they get, not a sample lost inside another part. Left
	# out as buried, the black ones took the shade of the few that found the
	# sky, and those with none near stayed black among them: a speckle of 0
	# and 0.16 down the inlets. They are smoothed over a wider patch among
	# themselves, black and all
	out = soften(shade, where, covered, size, lent=lent)
	deep = deep & covered
	if deep.any():
		out[deep] = soften(shade, where, deep, size, sigma=2.0, reach=4, buried=0.0)[deep]
	return out


def texel_size(where, covered):
	# Each texel's size on the jet (metres): the largest step to a neighbour
	# across the atlas on the same island (one no more than three times the
	# atlas's usual step away), else the usual step. A texel the bake's margin
	# filled repeats its neighbour's place across the island's edge, or all but
	# repeats it, while along the edge it stands a texel's step from the next:
	# the nearer neighbour, taken as the size, made the edge's texels and the
	# margin's 0 to 0.001 in where the rest were 0.7, so a panel line beside
	# them shaded none (a door's seam, which runs along an island's edge) or
	# shaded them by 0/0 and they painted black. A band at a time (bands()),
	# in float64 however `where` is given, after the usual step over the
	# whole atlas: a texel reads a step and six carries, 7 rows each side
	height, found = len(covered), []
	for start, stop, low, high in bands(height, 0):
		place = np.asarray(where[start:stop + 1], float)   # the band and the row after it
		rows, last = stop - start, len(place) - 1
		for a, b, ok in ((place[:rows, 1:], place[:rows, :-1], covered[start:stop, 1:] & covered[start:stop, :-1]),
				(place[1:], place[:last], covered[start + 1:start + 1 + last] & covered[start:start + last])):
			d = np.linalg.norm(a - b, axis=-1)
			found.append(d[ok & (d > 0)])
	usual = np.median(np.concatenate(found))
	del found
	out = np.empty(where.shape[:2])
	for start, stop, low, high in bands(height, 8):
		out[start:stop] = sized(np.asarray(where[low:high], float), covered[low:high], usual)[start - low:stop - low]
	return out


def sized(where, covered, usual):
	# texel_size() over one band, the usual step given
	steps = []
	for a, b, ok in ((where[:, 1:], where[:, :-1], covered[:, 1:] & covered[:, :-1]), (where[1:], where[:-1], covered[1:] & covered[:-1])):
		d = np.linalg.norm(a - b, axis=-1)
		steps.append(np.where(ok & (d > 0), d, np.nan))
	size = np.full(where.shape[:2], -np.inf)
	for axis, d in enumerate(steps):
		d = np.where(d < 3 * usual, d, -np.inf)
		for pad in (((0, 0), (1, 0)), ((0, 0), (0, 1))) if axis == 0 else (((1, 0), (0, 0)), ((0, 1), (0, 0))):
			size = np.maximum(size, np.pad(d, pad, constant_values=-np.inf))
	size = np.where(size > 0, size, usual)
	# and the margin's texels the size of the texel each repeats: their own
	# steps run only along the edge, so on an island longer across its edge
	# than along it (a forward nose door's, 1.07 in across and 0.70 along) a
	# seam within the edge texel's reach lay beyond the margin's, which kept
	# the door's grey a texel past the seam's, and the seam read no darker
	# than the door. Carried across as many texels as the bake's margin
	# reaches (6)
	for _ in range(6):
		for a, b in (((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(1, None), slice(None)), (slice(None, -1), slice(None)))):
			same = covered[a] & covered[b] & (np.linalg.norm(where[a] - where[b], axis=-1) < 0.01 * usual)
			larger = np.where(same, np.maximum(size[a], size[b]), 0.0)
			size[a] = np.maximum(size[a], larger)
			size[b] = np.maximum(size[b], larger)
	return size
