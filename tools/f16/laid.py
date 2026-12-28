# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays a photo flat on part of the F-16's shape through its solved camera, with a
# grid in the jet's own inches, to read panel lines and hinges off.
# usage: python3 -B laid.py PHOTO SURFACE SIDE u0 u1 v0 v1 SCALE OUT.jpg [STEP]
#   SURFACE: wing_top, wing_bottom, tail_top, tail_bottom (u FS, v BL), fin (u FS, v WL; SIDE is the face), side (u FS, v WL on the
#   body's skin), top, bottom (u FS, v BL on the body's skin); SIDE left or right
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import airframe, camera, match, solve, surfaces  # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def skin(s):
	"""The half section at a station, body and glass, from the keel round: (columns, 2) BL, WL."""
	b = airframe.BODY
	if s < b["step"]:
		return airframe.Skin("nose").half(float(s), 8, 6)
	return airframe.Skin("body" if s < b["aft"] else "housing").half(float(s), 8, 6)


def places(surface, u, v):
	"""(FS, WL, BL) of each grid place on the starboard side."""
	out = np.empty((len(v), len(u), 3))
	if surface.startswith("wing"):
		w = surfaces.Wing()
		for j, b in enumerate(v):
			first, chord = (float(q) for q in w.chord(b)[:2]) if False else (None, None)
			line = w.point(np.linspace(0, 1, 60), np.full(60, float(b)), 1 if surface.endswith("top") else -1)
			out[j, :, 0], out[j, :, 2] = u, b
			out[j, :, 1] = np.interp(u, line[:, 0], line[:, 1])
	elif surface.startswith("tail"):
		p = surfaces.Plate("tailplane")
		up, across = p.place["run"]
		for j, b in enumerate(v):
			out[j, :, 0], out[j, :, 2], out[j, :, 1] = u, b, p.place["from"][0] + (b - p.place["at"]) * up / across
	elif surface == "fin":
		for j, w in enumerate(v):
			out[j, :, 0], out[j, :, 1], out[j, :, 2] = u, w, 1.5
	else:
		for i, s in enumerate(u):
			h = skin(s)
			wide = h[:, 0].argmax()
			if surface == "side":
				order = np.argsort(h[:, 1], kind="stable")
				out[:, i, 0], out[:, i, 1], out[:, i, 2] = s, v, np.interp(v, h[order, 1], h[order, 0])
			else:
				part = h[wide:][::-1] if surface == "top" else h[: wide + 1]
				out[:, i, 0], out[:, i, 2], out[:, i, 1] = s, v, np.interp(v, part[:, 0], part[:, 1])
	return out


def main():
	photo, surface, side, *numbers, out = sys.argv[1:10] if len(sys.argv) < 11 else sys.argv[1:10]
	u0, u1, v0, v1, scale = (float(n) for n in numbers)
	step = float(sys.argv[10]) if len(sys.argv) > 10 else 10
	photo = match.named(photo)
	c, middle = match.CAMERAS[photo]
	u, v = np.arange(u0, u1, 1 / scale), np.arange(v0, v1, 1 / scale)
	coarse_u, coarse_v = np.linspace(u0, u1, 90), np.linspace(v0, v1, 60)
	p = places(surface, coarse_u, coarse_v)
	p[..., 2] *= -1 if side == "left" else 1
	q = camera.project(c, np.stack([solve.ORIGIN[0] - p[..., 0], p[..., 1] - solve.ORIGIN[1], p[..., 2]], -1).reshape(-1, 3) * solve.INCH, middle)[0].reshape(len(coarse_v), len(coarse_u), 2)
	grid = []
	for k in (0, 1):
		rows = np.stack([np.interp(u, coarse_u, r) for r in q[..., k]])
		grid.append(np.stack([np.interp(v, coarse_v, r) for r in rows.T], 1))
	x, y = grid
	image = Image.open(HERE / "references" / match.FILES[photo]).convert("RGB")
	x0, y0 = max(int(x.min()) - 2, 0), max(int(y.min()) - 2, 0)
	image = np.asarray(image.crop((x0, y0, min(int(x.max()) + 3, image.width), min(int(y.max()) + 3, image.height))), np.float32)
	i, j = np.clip(y - y0, 0, image.shape[0] - 2), np.clip(x - x0, 0, image.shape[1] - 2)
	a, b = i.astype(int), j.astype(int)
	f, g = (i - a)[..., None], (j - b)[..., None]
	flat = (image[a, b] * (1 - f) + image[a + 1, b] * f) * (1 - g) + (image[a, b + 1] * (1 - f) + image[a + 1, b + 1] * f) * g
	upward = surface in ("side", "fin")
	flat = flat[::-1] if upward else flat
	low, high = np.percentile(flat, (1, 99))
	picture = Image.fromarray(np.clip((flat - low) / max(high - low, 1) * 255, 0, 255).astype(np.uint8))
	draw = ImageDraw.Draw(picture)
	for t in np.arange(np.ceil(u0 / step) * step, u1, step):
		at = (t - u0) * scale
		draw.line([(at, 0), (at, 8)], fill="yellow"), draw.line([(at, picture.height - 8), (at, picture.height)], fill="yellow"), draw.text((at + 2, 8), f"{t:g}", fill="yellow")
	for t in np.arange(np.ceil(v0 / step) * step, v1, step):
		at = (v1 - t) * scale if upward else (t - v0) * scale
		draw.line([(0, at), (8, at)], fill="cyan"), draw.line([(picture.width - 8, at), (picture.width, at)], fill="cyan"), draw.text((10, at - 5), f"{t:g}", fill="cyan")
	picture.save(out, quality=90)
	print(photo, picture.size, "photo pixels an inch", round(float(np.hypot(x[0, -1] - x[0, 0], y[0, -1] - y[0, 0]) / (u1 - u0)), 1))


if __name__ == "__main__":
	main()
