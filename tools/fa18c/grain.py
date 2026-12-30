# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The fine detail of the reference jet's paint (layout.paint.grain): its panel
# lines, rows of fasteners, chips and scuffs, read off its photos laid on the
# built skin through their solved cameras. What wear.py keeps is the paint's
# tone over a foot; this is what is finer than an inch or so. Only the skin
# inside layout.paint.grain skin is read, each piece off the one photo named
# for it. The markings, stencils and doors' seams the build draws itself are left
# out, and so are the fittings and the names (without). build.py lays it in place
# of the lines and fasteners it draws from layout.panels and layout.fasteners.
#
# usage: python3 -I grain.py JET.glb JET.json CAMERAS.json PHOTOS OUT.png INNER.png
#
# OUT.png: the right side above the left, one byte a pixel, SCALE pixels an
# inch, stations running right on both from grain box's first: 0 where no photo
# read it, else the log brightness against the paint round it, 128 at 0 and
# SPAN at 1 and 255.
# INNER.png: the fins' inner faces (grain inner), the right one's read from
# port, the same way, below that how far out the skin read stands, inches, and
# below that the left one's read from starboard (inner left).
import json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import finish  # noqa: E402
import wear  # noqa: E402

HERE = Path(__file__).resolve().parent
CLEAR = 0.6    # inches left out round an ink's edge, a stencil and a door's seam
FINER = 2      # reads an inch each way for each of the sheet's
MARK = 0.08    # the log brightness off the paint round it past which a read is a mark, not paint
SURE = 2.5     # how many times its noise a mark stands above to be kept whole
MOTTLE = 0.3   # how much of what does not is kept, blurred: the paint's own mottle
SQUARE = 0.35  # the least cosine between the skin and the way to the camera


def code(tone, known, span):
	# The sheet's bytes for a log brightness, 0 where it is not known
	return np.where(known, np.clip(np.rint(tone / span * 127 + 128), 1, 255), 0).astype(np.uint8)


def fine(light, known, scale, wide):
	# What stands out of a log brightness within `wide` inches: the marks
	# above the photo's own noise there as they are, the rest blurred and faint
	mean, some = wear.held(light, known, wide * scale)
	# held against the paint alone: a line in the mean left a light halo beside
	# it. A mark stands out within half an inch, and counts as the paint round it
	near, _ = wear.held(light, known, 0.5 * scale)
	paint = known & (np.abs(light - near) < MARK)
	clear, much = wear.held(light, paint, 0.5 * scale)
	mean, _ = wear.held(np.where(paint, light, np.where(much > 0.1, clear, near)), known, wide * scale)
	out = np.where(known, light - mean, 0.0)
	soft, _ = wear.held(out, known, 0.2 * scale)
	# the noise: how far the paint varies from pixel to pixel, the middle of
	# it over tiles 6 in wide, so a row of fasteners does not count as noise
	tile = max(8, int(6 * scale))
	noise = np.zeros(light.shape)
	rough = np.abs(out - soft)
	for y in range(0, light.shape[0], tile):
		for x in range(0, light.shape[1], tile):
			cell = (slice(y, y + tile), slice(x, x + tile))
			noise[cell] = np.median(rough[cell][known[cell]]) / 0.6745 if known[cell].sum() > 20 else 0.0
	noise = wear.blur(noise, tile / 2) / np.maximum(wear.blur((noise > 0).astype(float), tile / 2), 1e-3)
	# a mark lasts over its neighbours where noise does not
	power = np.sqrt(np.maximum(wear.held(out * out, known, 0.12 * scale)[0], 0))
	kept = np.clip((power / np.maximum(noise, 1e-4) - 1) / (SURE - 1), 0, 1)
	kept = kept * kept * (3 - 2 * kept)
	return kept * out + (1 - kept) * MOTTLE * soft, known & (some > 0.3)


def skin(tris, sign, stations, heights):
	# The skin nearest a viewer square to the side at each place of a grid
	# (stations along its columns, heights down its rows), and its normal
	out, normal = np.full((len(heights), len(stations)), np.nan), np.zeros((len(heights), len(stations), 3), np.float32)
	deep = np.full(out.shape, -np.inf)
	step, drop = stations[1] - stations[0], heights[1] - heights[0]
	for t in tris:
		x, y = (t[:, 0] - stations[0]) / step, (t[:, 1] - heights[0]) / drop
		x0, x1 = max(0, int(np.ceil(x.min()))), min(out.shape[1] - 1, int(np.floor(x.max())))
		y0, y1 = max(0, int(np.ceil(y.min()))), min(out.shape[0] - 1, int(np.floor(y.max())))
		area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
		if x1 < x0 or y1 < y0 or abs(area) < 1e-9:
			continue
		px, py = np.meshgrid(np.arange(x0, x1 + 1) - x[0], np.arange(y0, y1 + 1) - y[0])
		b = (px * (y[2] - y[0]) - py * (x[2] - x[0])) / area
		c = (py * (x[1] - x[0]) - px * (y[1] - y[0])) / area
		inside = (b >= -1e-6) & (c >= -1e-6) & (b + c <= 1 + 1e-6)
		if not inside.any():
			continue
		z = t[0, 2] + b * (t[1, 2] - t[0, 2]) + c * (t[2, 2] - t[0, 2])
		window = (slice(y0, y1 + 1), slice(x0, x1 + 1))
		inside &= z * sign > deep[window]
		deep[window][inside], out[window][inside] = (z * sign)[inside], z[inside]
		n = np.cross(t[1] - t[0], t[2] - t[0])
		normal[window][inside] = n * np.sign(n[2] * sign) / max(np.linalg.norm(n), 1e-12)
	return out, normal


def drawn(jet, layout, sign, stations, heights, face=None):
	# Whether each place lies on or beside what the build draws there itself
	# but its lines and fasteners, a fitting, or a name it does not carry. face:
	# the side's own, or another the facts name, with only what they leave out of it
	out, own = np.zeros(stations.shape, bool), "right" if sign > 0 else "left"
	face = face or own
	scale = 1 / abs(stations[0, 1] - stations[0, 0])

	def box(at, length, height, clear=CLEAR, round=False):
		x, y = (stations - at[0]) / (length / 2 + clear), (heights - at[1]) / (height / 2 + clear)
		out[(np.hypot(x, y) if round else np.maximum(np.abs(x), np.abs(y))) < 1] = True

	for spec in layout["markings"].values():
		if not isinstance(spec, dict) or "places" not in spec:
			continue
		for place in spec["places"]:
			if place["face"] != face:
				continue
			if spec["kind"] == "traced":
				ink = np.zeros(stations.shape, bool)
				for shape in place["outlines"]:
					for ring in shape:
						ink |= finish.within(ring, stations, heights)
			else:
				# the marking's own ink where its place puts it, read left to
				# right from outside: aft to the right on the right side
				drawn_ink = check.marking_ink(spec, aft=sign > 0)
				tall, wide = np.array(drawn_ink.shape) / check.MARKING
				along = (place["at"][0] - stations) * sign
				turn = np.radians(place.get("turn", 0.0))
				up = heights - place["at"][1]
				u, v = along * np.cos(turn) + up * np.sin(turn), up * np.cos(turn) - along * np.sin(turn)
				if place.get("mirror"):
					u = -u
				i, j = ((tall / 2 - v) * check.MARKING).astype(int), ((u + wide / 2) * check.MARKING).astype(int)
				on = (i >= 0) & (i < drawn_ink.shape[0]) & (j >= 0) & (j < drawn_ink.shape[1])
				ink = np.zeros(stations.shape, bool)
				ink[on] = drawn_ink[i[on], j[on]] > 0.5
			out |= wear.blur(ink.astype(float), CLEAR * scale / 2) > 0.03
	if face != own:
		for name in layout["paint"]["grain"]["without"]:
			if face in name["faces"]:
				box(name["at"], *name["size"], clear=0.0, round=name.get("round", False))
		return out
	band = layout["markings"].get("band")
	if band:
		(low, high), (fore, aft) = band["waterlines"], band["stations"]
		out |= (heights > low - CLEAR) & (heights < high + CLEAR) & (stations > fore) & (stations < aft)
	for spec in layout["stencils"].values():
		if isinstance(spec, dict):
			box(spec["at"], *spec["size"])
	for name in layout["paint"]["grain"]["without"]:
		if face in name["faces"]:
			box(name["at"], *name["size"], clear=0.0, round=name.get("round", False))
	# the radome cap's joint, whose sealant the build paints
	cap = layout["paint"].get("cap")
	if cap:
		out |= np.abs(finish.ahead(cap, stations, heights)) < cap["seam"]["width"] / 2 + CLEAR / 2
	for name, _ in check.FLUSH:
		if not jet.has(name):
			continue
		for a, b in check.seams(jet, name):
			if (a[2] + b[2]) * sign < 0:
				continue
			low, high = np.minimum(a, b)[:2] - CLEAR, np.maximum(a, b)[:2] + CLEAR
			near = (stations > low[0]) & (stations < high[0]) & (heights > low[1]) & (heights < high[1])
			along = b[:2] - a[:2]
			t = np.clip(((stations[near] - a[0]) * along[0] + (heights[near] - a[1]) * along[1]) / max(float(along @ along), 1e-9), 0, 1)
			out[near] |= np.hypot(stations[near] - a[0] - t * along[0], heights[near] - a[1] - t * along[1]) < CLEAR
	return out


def seen(image, entry, places):
	# A photo's brightness (sRGB, 0-255) at places of the skin [FS, WL, BL],
	# between its pixels, NaN out of its frame, and the cosine between a
	# normal there and the way to the camera, as a function of the normals
	import camera
	solved = np.array(entry["camera"], float)
	pixels, deep = camera.project(solved, check.FRAME.model(places), np.array(entry["size"]) / 2)
	x, y = pixels.T
	inside = (deep > 0) & (x >= 0) & (y >= 0) & (x < image.shape[1] - 1) & (y < image.shape[0] - 1)
	i, j = np.floor(x[inside]).astype(int), np.floor(y[inside]).astype(int)
	u, v = x[inside] - i, y[inside] - j
	out = np.full(len(places), np.nan)
	out[inside] = (image[j, i] * (1 - u) + image[j, i + 1] * u) * (1 - v) + (image[j + 1, i] * (1 - u) + image[j + 1, i + 1] * u) * v
	eye = check.FRAME.source((-camera.rotation(solved[1:4]).T @ solved[4:7])[None])[0]
	way = eye - places
	way /= np.linalg.norm(way, axis=1)[:, None]
	return out, lambda normals: np.einsum("nk,nk->n", way, normals)


def side(jet, tris, layout, sign, cameras, open_photo, face=None):
	# One side's sheet, a piece of skin at a time; or, named, another face's
	# seen from that side (grain inner)
	spec = layout["paint"]["grain"]
	if face:
		spec = {**spec, **spec[face]}
		if sign > 0:   # the left fin's inner face, seen from starboard
			spec = {**spec, **spec["left"]}
	scale, ((s0, s1), (w0, w1)) = spec["scale"], spec["box"]
	wide, tall = int((s1 - s0) * scale), int((w1 - w0) * scale)
	tone, known = np.zeros((tall, wide)), np.zeros((tall, wide), bool)
	face = face or ("right" if sign > 0 else "left")
	for piece in spec["skin"]:
		if piece["face"] != face:
			continue
		corners = np.array(piece["points"], float)
		(f0, h0), (f1, h1) = np.maximum(corners.min(0) - 4, (s0, w0)), np.minimum(corners.max(0) + 4, (s1, w1))
		c0, c1, r0, r1 = int((f0 - s0) * scale), int((f1 - s0) * scale), int((w1 - h1) * scale), int((w1 - h0) * scale)
		if piece.get("plain"):
			stations, heights = np.meshgrid(s0 + (np.arange(c0, c1) + 0.5) / scale, w1 - (np.arange(r0, r1) + 0.5) / scale)
			known[r0:r1, c0:c1] |= finish.within(corners, stations, heights)
			continue
		many = scale * FINER
		stations, heights = s0 + (np.arange(c0 * FINER, c1 * FINER) + 0.5) / many, w1 - (np.arange(r0 * FINER, r1 * FINER) + 0.5) / many
		reach = (tris[..., 0].max(1) > f0) & (tris[..., 0].min(1) < f1) & (tris[..., 1].max(1) > h0) & (tris[..., 1].min(1) < h1)
		out, normal = skin(tris[reach], sign, stations, heights)
		grid = np.stack([*np.meshgrid(stations, heights), out], -1).reshape(-1, 3)
		on = np.isfinite(grid[:, 2])
		entry = cameras[piece["photo"]]
		light, square = np.full(len(grid), np.nan), np.zeros(len(grid))
		light[on], facing = seen(open_photo(piece["photo"]), entry, grid[on])
		square[on] = facing(normal.reshape(-1, 3)[on])
		light = light.reshape(out.shape)
		# the reads under each of the sheet's pixels, their mean
		light = light.reshape(r1 - r0, FINER, c1 - c0, FINER).mean((1, 3))
		square = square.reshape(out.shape).reshape(r1 - r0, FINER, c1 - c0, FINER).min((1, 3))
		stations, heights = np.meshgrid(s0 + (np.arange(c0, c1) + 0.5) / scale, w1 - (np.arange(r0, r1) + 0.5) / scale)
		here = np.isfinite(light) & (square > spec.get("square", SQUARE)) & finish.within(corners, stations, heights) & ~drawn(jet, layout, sign, stations, heights, face)
		value, sure = fine(np.log(np.maximum(np.nan_to_num(light, nan=1.0), 2.0)), here, scale, spec["wide"])
		window = (slice(r0, r1), slice(c0, c1))
		sure &= ~known[window]
		tone[window][sure], known[window][sure] = value[sure], True
		print(f"{face}, {piece['photo']}: {sure.sum() / scale ** 2 / 144:.0f} sq ft read, its spread {value[sure].std():.3f}")
	return code(tone, known, spec["span"])


def inner(jet, layout, cameras, open_photo):
	# The fins' inner faces: the right one's, seen from port, where it stands,
	# and the left one's, seen from starboard
	spec = {**layout["paint"]["grain"], **layout["paint"]["grain"]["inner"]}
	tris = jet.textured(names=spec["parts"])[0]
	tone = side(jet, tris, layout, -1, cameras, open_photo, "inner")
	scale, ((s0, s1), (w0, w1)) = spec["scale"], spec["box"]
	out, _ = skin(tris, -1, s0 + (np.arange(int((s1 - s0) * scale)) + 0.5) / scale, w1 - (np.arange(int((w1 - w0) * scale)) + 0.5) / scale)
	sheets = [tone, np.where(np.isfinite(out), np.clip(np.rint(np.nan_to_num(out)), 1, 255), 0).astype(np.uint8)]
	if "left" in spec:
		sheets.append(side(jet, jet.textured(names=spec["left"]["parts"])[0], layout, 1, cameras, open_photo, "inner"))
	return np.concatenate(sheets)


def main():
	from PIL import Image
	Image.MAX_IMAGE_PIXELS = None
	sys.path.insert(0, str(HERE.parent / "verify"))
	jet = check.Jet(sys.argv[1], sys.argv[2])
	cameras = {c["photo"]: c for c in json.loads(Path(sys.argv[3]).read_text())}
	photos, open_ = Path(sys.argv[4]), {}

	def open_photo(name):
		if name not in open_:
			open_.clear()
			open_[name] = np.asarray(Image.open(next(photos.glob(f"*{name}*.jpg"))).convert("RGB"), np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
		return open_[name]

	layout = json.loads((HERE / "facts.json").read_text())["layout"]
	tris = jet.textured()[0]
	sheets = [side(jet, tris, layout, sign, cameras, open_photo) for sign in (1, -1)]
	Image.fromarray(np.concatenate(sheets)).save(sys.argv[5], optimize=True)
	Image.fromarray(inner(jet, layout, cameras, open_photo)).save(sys.argv[6], optimize=True)


if __name__ == "__main__":
	main()
