# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays a solved photo on the shape and unrolls it, so panel lines, the canopy's edges and fittings read straight off in the
# shape's own places. numpy and Pillow only; after the Rafale's.
#   python3 -B chart.py OUT.jpg SHEET PHOTO left|right U0 U1 V0 V1 INCHES_PER_PIXEL [GRID] [GAMMA] [--both]
# Sheets, station across and v down, inches: top, front, cowl (v along the section from the centreline), wingtop, wingunder,
# tailtop, tailunder (v the buttline), finout, finin (v the waterline, up the page). --both: the other side above it, mirrored
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw

import airframe as air
import look

Image.MAX_IMAGE_PIXELS = 100_000_000
PANELS = {"wingtop": ("wing", 1), "wingunder": ("wing", -1), "tailtop": ("tailplane", 1), "tailunder": ("tailplane", -1), "finout": ("fin", 1), "finin": ("fin", -1)}


def section(sheet, s):
	# The starboard half section at stations from the centreline out: (stations, columns, 3), station, waterline, buttline
	g = air.Skin(sheet).grid(s)
	return g[:, ::-1] if sheet == "top" else g


def places(sheet, u, v):
	# The shape's points at a grid of (u, v): (v, u, 3), nan outside it
	out = np.full((len(v), len(u), 3), np.nan)
	if sheet not in PANELS:
		for i, ring in enumerate(section(sheet, u)):
			step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
			keep = v <= step[-1]
			for k in range(3):
				out[keep, i, k] = np.interp(v[keep], step, ring[:, k])
		return out
	name, face = PANELS[sheet]
	panel = air.Panel(name)
	for j, w in enumerate(v):
		if not panel.breaks[0] <= w <= panel.breaks[-1]:
			continue
		ring = panel.ring(w, 40)
		half = ring[:40] if face > 0 else ring[40:][::-1]
		keep = (u >= half[0, 0]) & (u <= half[-1, 0])
		lean = np.interp(u[keep], half[:, 0], half[:, 1])
		out[j, keep] = np.stack([u[keep], np.full(keep.sum(), w), lean] if panel.upright else [u[keep], lean, np.full(keep.sum(), w)], -1)
	return out


def chart(sheet, name, side, box, scale):
	u, v = np.arange(box[0], box[1], scale), np.arange(box[2], box[3], scale)
	p = places(sheet, u, v) * [1, 1, 1 if side == "right" else -1]
	picture = np.asarray(Image.open(look.path(name)).convert("RGB"))
	h, w = picture.shape[:2]
	project, _, _ = look.through(name)
	q, d = project(np.nan_to_num(p.reshape(-1, 3)))
	x, y = q[:, 0] - 0.5, q[:, 1] - 0.5
	ok = (x >= 0) & (y >= 0) & (x < w - 1) & (y < h - 1) & np.isfinite(p.reshape(-1, 3)).all(1) & (d > 0)
	i, j = np.clip(x.astype(int), 0, w - 2), np.clip(y.astype(int), 0, h - 2)
	a, b = (x - i)[:, None], (y - j)[:, None]
	c = (picture[j, i] * (1 - a) + picture[j, i + 1] * a) * (1 - b) + (picture[j + 1, i] * (1 - a) + picture[j + 1, i + 1] * a) * b
	c[~ok] = (90, 40, 90)
	return Image.fromarray(c.reshape(len(v), len(u), 3).astype(np.uint8))


def ruled(image, box, scale, grid, upward):
	d = ImageDraw.Draw(image)
	for k in np.arange(np.ceil(box[0] / grid) * grid, box[1], grid):
		at = (k - box[0]) / scale
		d.line([(at, 0), (at, image.height)], fill=(255, 80, 80) if k % (5 * grid) == 0 else (90, 190, 200))
		d.text((at + 2, 1), f"{k:g}", fill=(255, 255, 0))
	for k in np.arange(np.ceil(box[2] / grid) * grid, box[3], grid):
		at = (k - box[2]) / scale
		at = image.height - at if upward else at
		d.line([(0, at), (image.width, at)], fill=(255, 80, 80) if k % (5 * grid) == 0 else (90, 190, 200))
		d.text((1, at + 1), f"{k:g}", fill=(255, 255, 0))
	return image


def main():
	args = [a for a in sys.argv[1:] if a != "--both"]
	out, sheet, name, side = args[:4]
	*box, scale = map(float, args[4:9])
	grid, gamma = (float(args[k]) if len(args) > k else other for k, other in ((9, 0), (10, 1)))
	made = []
	for which in (side, {"left": "right", "right": "left"}[side])[: 2 if "--both" in sys.argv else 1]:
		image = chart(sheet, name, which, box, scale)
		if gamma != 1:
			image = image.point(lambda v: min(255, int((v / 255) ** gamma * 255)))
		if sheet.startswith("fin"):
			image = image.transpose(Image.FLIP_TOP_BOTTOM)
		made.append(ruled(image, box, scale, grid, sheet.startswith("fin")) if grid else image)
	if len(made) > 1:
		both = Image.new("RGB", (made[0].width, made[0].height * 2))
		both.paste(made[1].transpose(Image.FLIP_TOP_BOTTOM) if not grid else made[1], (0, 0))
		both.paste(made[0], (0, made[0].height))
		made = [both]
	made[0].save(out, quality=90)
	print(out, made[0].size)


if __name__ == "__main__":
	main()
