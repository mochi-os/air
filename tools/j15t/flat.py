# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays photos flat on the J-15T: the model seen square on, each pixel of it
# looked up in the photo through its solved camera, contrast evened out. What
# marks.json holds was read from these. It does not know what hides a place from
# the camera: a part in front of one is drawn over it.
#
# usage: python3 -B flat.py OUT.jpg above|below|starboard|port s0 s1 v0 v1 MILLIMETRES PHOTO[,PHOTO] [--pose drive=value,...] [--nodes a,b] [--grid 0.2] [--local 2.5]
import glob
import os
import pickle
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import look  # noqa: E402
from frame import Match  # noqa: E402

SIDES = {"below": (1, -1), "above": (1, 1), "starboard": (2, 1), "port": (2, -1)}      # the axis looked along, and from which end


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


def surface(corner, colour, side, box, texel):
	# The place on the model at each pixel, and whether there is one
	(u0, u1, v0, v1), (axis, end) = box, side
	up = 2 if axis == 1 else 1
	size = round((u1 - u0) / texel), round((v1 - v0) / texel)

	def project(p):
		return np.stack([(p[..., 0] - u0) / texel, (v1 - p[..., up]) / texel], -1), 100 - end * p[..., axis]

	eye = np.zeros(3)
	eye[[0, up, axis]] = (u0 + u1) / 2, (v0 + v1) / 2, end * 100
	look.draw(corner, colour, project, eye, size)
	which = look.draw.map
	t = corner[np.maximum(which, 0)]
	n = np.cross(t[:, :, 1] - t[:, :, 0], t[:, :, 2] - t[:, :, 0])
	x, y = np.meshgrid((np.arange(size[0]) + 0.5) * texel + u0, v1 - (np.arange(size[1]) + 0.5) * texel)
	steep = np.where(np.abs(n[..., axis]) < 1e-12, 1e-12, n[..., axis])
	depth = t[:, :, 0, axis] - (n[..., 0] * (x - t[:, :, 0, 0]) + n[..., up] * (y - t[:, :, 0, up])) / steep
	p = np.zeros((*x.shape, 3))
	p[..., 0], p[..., up], p[..., axis] = x, y, np.clip(depth, t[..., axis].min(2), t[..., axis].max(2))
	return p, which >= 0


def lifted(image, uv, there, reach, local):
	# The photo at those pixels, its slow shading taken out and its detail brought up
	i, j = np.clip(uv[..., 1], 0, image.height - 2), np.clip(uv[..., 0], 0, image.width - 2)
	a, b, z = i.astype(int), j.astype(int), np.asarray(image, np.float32)
	di, dj = (i - a)[..., None], (j - b)[..., None]
	z = z[a, b] * (1 - di) * (1 - dj) + z[a, b + 1] * (1 - di) * dj + z[a + 1, b] * di * (1 - dj) + z[a + 1, b + 1] * di * dj
	grey = z.mean(2)
	grey[~there] = grey[there].mean() if there.any() else 0
	low = blurred(grey, reach)
	spread = np.sqrt(np.maximum(blurred((grey - low) ** 2, reach), 1))
	z = np.clip(118 + (z - low[..., None]) * np.minimum(local * 20 / (spread[..., None] + 4), 9), 0, 255)
	z[~there] = (70, 30, 70)
	return Image.fromarray(z.astype(np.uint8))


def main():
	args = sys.argv[1:]
	pose = {k: float(v) for k, v in (x.split("=") for x in option(args, "--pose", "").split(",") if x)}
	grid, only, local = float(option(args, "--grid", 0.2)), tuple(x for x in option(args, "--nodes", "").split(",") if x), float(option(args, "--local", 2.5))
	out, chart, *numbers, photos = args
	u0, u1, v0, v1, texel = map(float, numbers)
	texel /= 1000
	nodes, rig = pickle.load(open(os.path.join(HERE, "references", "parts.pickle"), "rb"))
	nodes = {k: p for k, p in nodes.items() if p.faces and (k.startswith(only) if only else not k.startswith(("pylon", "launcher", "rack", "cockpit", "pilot")))}
	corner, colour = look.soup(nodes, rig, pose)
	near = (corner[:, :, 0].max(1) > u0 - 0.1) & (corner[:, :, 0].min(1) < u1 + 0.1)
	p, there = surface(corner[near], colour[near], SIDES[chart], (u0, u1, v0, v1), texel)
	match, rows = Match(), []
	Image.MAX_IMAGE_PIXELS = None
	for photo in photos.split(","):
		image = Image.open(glob.glob(os.path.join(HERE, "references", "exterior", "photos", photo + ".*"))[0]).convert("RGB")
		uv, _ = match.project(photo, p.reshape(-1, 3), image.size)
		row = lifted(image, uv.reshape(*there.shape, 2), there, 0.12 / texel, local)
		pen = ImageDraw.Draw(row)
		for k in np.arange(np.ceil(u0 / grid) * grid, u1, grid):
			pen.line(((k - u0) / texel, 0, (k - u0) / texel, 9), fill=(255, 0, 0))
			pen.text(((k - u0) / texel + 2, 9), f"{k:.1f}", fill=(255, 0, 0))
		for k in np.arange(np.ceil(v0 / grid) * grid, v1, grid):
			pen.line((0, (v1 - k) / texel, 9, (v1 - k) / texel), fill=(255, 0, 0))
			pen.text((11, (v1 - k) / texel - 6), f"{k:.1f}", fill=(255, 0, 0))
		pen.text((60, 30), photo, fill=(255, 255, 0))
		rows.append(row)
	whole = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)))
	for k, row in enumerate(rows):
		whole.paste(row, (0, k * row.height))
	whole.save(out, quality=92)


if __name__ == "__main__":
	main()
