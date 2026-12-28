# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays a solved photo on the shape and unrolls it, so panel lines, windows and
# fittings read straight off in the shape's own places. numpy and Pillow only.
#   python3 chart.py OUT.jpg SHEET PHOTO left|right U0 U1 V0 V1 MM_PER_PIXEL [GRID] [gamma]
# Sheets, u aft and v across, millimetres: spine, fore, up, low, cowl (v along
# the section from its first point: the middle line, the canopy's foot, the
# spine's foot, the wing's or chine's edge, the intake's inner top), wingtop,
# wingunder (v out), fin (v up), canard (v out)
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import airframe as A  # noqa: E402
import camera as C  # noqa: E402

Image.MAX_IMAGE_PIXELS = 90_000_000
SOLVED = HERE / "photos.json"
RINGS = {"spine": lambda s: A.spine(s, 80), "fore": A.fore, "up": lambda s: A.aft(s)[0], "low": lambda s: A.aft(s)[1], "cowl": A.cowl}


def places(sheet, u, v):
	# The shape's points at a grid of (u, v): (v, u, 3), nan outside it
	if sheet in RINGS:
		rings = RINGS[sheet](u)
		out = np.full((len(v), len(u), 3), np.nan)
		for i, ring in enumerate(rings):
			step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
			keep = v <= step[-1]
			for k in range(3):
				out[keep, i, k] = np.interp(v[keep], step, ring[:, k])
		return out
	s, w = np.meshgrid(u, v)
	if sheet == "fin":
		share = (s - A.FIN_LEADING(w)) / (A.FIN_TRAILING(w) - A.FIN_LEADING(w))
		p = A.fin(w, np.clip(share, 0, 1), 1)
	elif sheet == "canard":
		a, b = (np.interp(w, np.array(A._canard[k])[:, 0], np.array(A._canard[k])[:, 1]) for k in ("leading", "trailing"))
		share = (s - a) / (b - a)
		p = A.canard(w, np.clip(share, 0, 1), 1)
	else:
		a, b = A.LEADING(w)[..., 0], A.TRAILING(w)[..., 0]
		share = (s - a) / (b - a)
		p = A.wing(w, np.clip(share, 0, 1), 1 if sheet == "wingtop" else -1)
	p[(share < 0) | (share > 1)] = np.nan
	return p


def photograph(name):
	entry = next(e for e in json.loads((HERE / "references.json").read_text())["references"] if e["id"] == name)
	return np.asarray(Image.open(HERE / "references" / entry["file"]).convert("RGB")), np.array(json.loads(SOLVED.read_text())["photos"][name]["camera"])


def chart(sheet, name, side, box, scale):
	u, v = np.arange(box[0], box[1], scale), np.arange(box[2], box[3], scale)
	p = places(sheet, u, v) * [1, 1 if side == "right" else -1, 1]
	picture, camera = photograph(name)
	h, w = picture.shape[:2]
	flat = np.nan_to_num(p.reshape(-1, 3))
	q, d = C.project(camera, np.stack([-flat[:, 0], flat[:, 2], flat[:, 1]], 1) / 1000, (w / 2, h / 2))
	x, y = q[:, 0] - 0.5, q[:, 1] - 0.5
	ok = (x >= 0) & (y >= 0) & (x < w - 1) & (y < h - 1) & np.isfinite(p.reshape(-1, 3)).all(1) & (d > 0)
	i, j = np.clip(x.astype(int), 0, w - 2), np.clip(y.astype(int), 0, h - 2)
	a, b = (x - i)[:, None], (y - j)[:, None]
	c = (picture[j, i] * (1 - a) + picture[j, i + 1] * a) * (1 - b) + (picture[j + 1, i] * (1 - a) + picture[j + 1, i + 1] * a) * b
	c[~ok] = (90, 40, 90)
	return Image.fromarray(c.reshape(len(v), len(u), 3).astype(np.uint8))


def ruled(image, box, scale, grid):
	d = ImageDraw.Draw(image)
	for axis, (a, b) in enumerate((box[:2], box[2:])):
		for k in np.arange(np.ceil(a / grid) * grid, b, grid):
			at = (k - a) / scale
			d.line([(at, 0), (at, image.height)] if axis == 0 else [(0, at), (image.width, at)], fill=(255, 80, 80) if k % (5 * grid) == 0 else (90, 190, 200))
			d.text((at + 2, 1) if axis == 0 else (1, at + 1), f"{k:.0f}", fill=(255, 255, 0))
	return image


if __name__ == "__main__":
	out, sheet, name, side = sys.argv[1:5]
	*box, scale = map(float, sys.argv[5:10])
	image = chart(sheet, name, side, box, scale)
	if len(sys.argv) > 11:
		image = image.point(lambda v: min(255, int((v / 255) ** float(sys.argv[11]) * 255)))
	if sheet == "fin":     # up is up
		image = image.transpose(Image.FLIP_TOP_BOTTOM)
		box = [box[0], box[1], box[2], box[3]]
	if len(sys.argv) > 10 and float(sys.argv[10]):
		if sheet == "fin":
			image = ruled(image.transpose(Image.FLIP_TOP_BOTTOM), box, scale, float(sys.argv[10]))
		else:
			image = ruled(image, box, scale, float(sys.argv[10]))
	image.save(out, quality=90)
	print(out, image.size)
