# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays photos flat on the J-20: the model seen square on, each pixel of it
# looked up in the photo through its solved camera, what another part hides from
# that camera left out. marks.json was read from these. After the J-15T's.
#
# usage: python3 -B flat.py OUT.jpg above|below|starboard|port|fin_outer_right|fin_inner_right|fin_outer_left|fin_inner_left u0 u1 v0 v1 MILLIMETRES PHOTO[,PHOTO] [--pose P] [--nodes a,b] [--grid 0.2] [--even 0|1] [--parts FILE]
import os
import pickle
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import camera  # noqa: E402
import look  # noqa: E402


def frame(chart):
	# A chart's own axes: where it is measured from, the ways along and up it, and the way it is looked at from (facts' frame)
	flat = {"above": ([1, 0, 0], [0, 0, 1], [0, 1, 0]), "below": ([1, 0, 0], [0, 0, 1], [0, -1, 0]), "starboard": ([1, 0, 0], [0, 1, 0], [0, 0, 1]), "port": ([1, 0, 0], [0, 1, 0], [0, 0, -1])}
	if chart in flat:
		return (np.zeros(3), *(np.array(v, float) for v in flat[chart]))
	import surfaces
	_, face, side = chart.split("_")
	panel, own = surfaces.fin()[2], np.array([1, 1, 1 if side == "right" else -1])
	return np.array([0, 0.33, 2.09]) * own, np.array([1.0, 0, 0]), panel.across * own, panel.normal * own * (1 if face == "outer" else -1)


def option(args, name, otherwise):
	if name not in args:
		return otherwise
	i = args.index(name)
	value = args[i + 1]
	del args[i:i + 2]
	return value


def blurred(z, reach):
	f = np.fft.rfft2(z)
	down, across = np.fft.fftfreq(z.shape[0])[:, None], np.fft.rfftfreq(z.shape[1])[None]
	return np.fft.irfft2(f * np.exp(-2 * (np.pi * reach) ** 2 * (down * down + across * across)), z.shape)


def surface(corner, colour, axes, box, texel):
	# The place on the model at each pixel, and whether there is one
	(o, u, v, w), (u0, u1, v0, v1) = axes, box
	size = round((u1 - u0) / texel), round((v1 - v0) / texel)

	def project(p):
		q = p - o
		return np.stack([(q @ u - u0) / texel, (v1 - q @ v) / texel], -1), 100 - q @ w

	look.draw(corner, colour, project, o + u * (u0 + u1) / 2 + v * (v0 + v1) / 2 + w * 100, size)
	which = look.draw.map
	t = corner[np.maximum(which, 0)]
	n = np.cross(t[:, :, 1] - t[:, :, 0], t[:, :, 2] - t[:, :, 0])
	x, y = np.meshgrid((np.arange(size[0]) + 0.5) * texel + u0, v1 - (np.arange(size[1]) + 0.5) * texel)
	p = o + x[..., None] * u + y[..., None] * v
	steep = n @ w
	deep = ((t[:, :, 0] - p) * n).sum(2) / np.where(np.abs(steep) < 1e-12, 1e-12, steep)
	reach = (t - p[:, :, None]) @ w
	return p + np.clip(deep, reach.min(2), reach.max(2))[..., None] * w, which >= 0


def sampled(image, uv, there):
	# The photo at those pixels, linear between them
	i, j = np.clip(uv[..., 1], 0, image.height - 2), np.clip(uv[..., 0], 0, image.width - 2)
	low = int(i[there].min()), int(j[there].min())
	z = np.asarray(image.crop((low[1], low[0], int(j[there].max()) + 2, int(i[there].max()) + 2)), np.float32)
	i, j = np.clip(i - low[0], 0, z.shape[0] - 2), np.clip(j - low[1], 0, z.shape[1] - 2)
	a, b = i.astype(int), j.astype(int)
	di, dj = (i - a)[..., None], (j - b)[..., None]
	return z[a, b] * (1 - di) * (1 - dj) + z[a, b + 1] * (1 - di) * dj + z[a + 1, b] * di * (1 - dj) + z[a + 1, b + 1] * di * dj


def evened(z, there, reach, local=2.5):
	# Its slow shading taken out and its detail brought up
	grey = z.mean(2)
	grey[~there] = grey[there].mean() if there.any() else 0
	low = blurred(grey, reach)
	spread = np.sqrt(np.maximum(blurred((grey - low) ** 2, reach), 1))
	return np.clip(118 + (z - low[..., None]) * np.minimum(local * 20 / (spread[..., None] + 4), 9), 0, 255)


def laid(corner, photo, p, there):
	# The photo at places of the model: (colours, whether the camera sees each)
	Image.MAX_IMAGE_PIXELS = None
	image = Image.open(os.path.join(HERE, "references", look.FILES[photo])).convert("RGB")
	seen = np.array(look.SOLVED["cameras"][photo])
	flip = np.array([-1, 1, 1])
	uv, deep = camera.project(seen, p.reshape(-1, 3) * flip, (image.width / 2, image.height / 2))
	uv, deep = uv.reshape(*there.shape, 2), deep.reshape(there.shape)
	ok = there & (uv > 2).all(-1) & (uv < [image.width - 3, image.height - 3]).all(-1)
	if not ok.any():
		return None, ok
	low, high = uv[ok].min(0) - 4, uv[ok].max(0) + 4                                # what stands in front of it, from the same camera
	scale = min(1.0, 1400 / (high - low).max())
	size = tuple(np.ceil((high - low) * scale).astype(int))

	def project(q):
		at, far = camera.project(seen, q * flip, (image.width / 2, image.height / 2))
		return (at - low) * scale, far

	look.draw(corner, np.zeros((len(corner), 3)), project, camera.eye(seen) * flip, size)
	cell = np.clip(((uv - low) * scale).astype(int), 0, np.array(size) - 1)
	near = look.draw.near[cell[..., 1], cell[..., 0]]
	ok &= deep < near + 0.06
	return sampled(image, uv, ok), ok


def main():
	args = sys.argv[1:]
	pose = ",".join(look.STANCES.get(w, w) for w in option(args, "--pose", "ground").split(","))
	pose = {k: float(v) for k, v in (x.split("=") for x in pose.split(",") if "=" in x)}
	grid, only, even = float(option(args, "--grid", 0.2)), tuple(x for x in option(args, "--nodes", "").split(",") if x), option(args, "--even", "1") == "1"
	kept = option(args, "--parts", os.path.join(HERE, "references", "parts.pickle"))
	out, chart, u0, u1, v0, v1, texel, photos = args
	box, texel = tuple(map(float, (u0, u1, v0, v1))), float(texel) / 1000
	nodes, rig = pickle.load(open(kept, "rb"))
	corner, colour = look.soup({k: p for k, p in nodes.items() if p.faces}, rig, pose)
	own = look.soup({k: p for k, p in nodes.items() if p.faces and (k.startswith(only) if only else True)}, rig, pose)
	p, there = surface(*own, frame(chart), box, texel)
	rows = []
	for photo in photos.split(","):
		z, ok = laid(corner, photo, p, there)
		if z is None:
			print(photo, "sees none of it")
			continue
		if even:
			z = evened(z, ok, 0.12 / texel)
		z[~ok] = (70, 30, 70)
		row = Image.fromarray(np.clip(z, 0, 255).astype(np.uint8))
		pen = ImageDraw.Draw(row)
		for k in np.arange(np.ceil(box[0] / grid) * grid, box[1], grid):
			pen.line(((k - box[0]) / texel, 0, (k - box[0]) / texel, 9), fill=(255, 0, 0))
			pen.text(((k - box[0]) / texel + 2, 9), f"{k:.1f}", fill=(255, 255, 0))
		for k in np.arange(np.ceil(box[2] / grid) * grid, box[3], grid):
			pen.line((0, (box[3] - k) / texel, 9, (box[3] - k) / texel), fill=(255, 0, 0))
			pen.text((11, (box[3] - k) / texel - 6), f"{k:.1f}", fill=(255, 255, 0))
		pen.text((60, 30), photo, fill=(255, 255, 0))
		rows.append(row)
		print(photo, f"sees {ok.sum() / max(there.sum(), 1):.0%}")
	whole = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)))
	for k, row in enumerate(rows):
		whole.paste(row, (0, k * row.height))
	whole.save(out, quality=92)


if __name__ == "__main__":
	main()
