# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Lays solved photos flat on the A-10's skin as one of paint.py's layers has it, with a grid in the jet's own inches, to read
# panel lines, lettering and wear off. What the jet itself hides in a photo stays blank.
#
# usage: python3 -B laid.py OUT.jpg SCALE STEP REGION:VIEW:u0,u1,v0,v1:PHOTO[,PHOTO...] [...]
#   OUT ending in / is a folder, given a picture a job. SCALE: drawn dots an inch; STEP: inches between grid lines. One row a job, one tile a photo. u: FS; v: WL for the views
#   left and right, BL for top and below. Each tile stands as a reader sees it: the right side with the nose to the right
#   POSE=drive=value,... in the environment poses the jet as its photos stand
import os, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import camera, look, match, solve  # noqa: E402
import paint  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
FAR = 1e5      # so far off that the view is square on


class Jet:
	"""The parts posed, as triangles in the engine's frame, with each one's region."""

	def __init__(self, pose=""):
		import exterior, rig
		m = exterior.assemble()
		rested, joints = rig.rest(m.parts, m.joints)
		drives = {k: float(v) for k, v in (one.split("=") for one in pose.split(",") if one)}
		corner, region = [], []
		for node, v in rig.posed(rested, joints, drives).items():
			part, v = m.parts[node], np.asarray(v, float)
			if not part.faces:
				continue
			rows, where = [], []
			for face, island, finish in zip(part.faces, part.islands, part.finishes):
				place = paint.region(island) if finish in paint.MARKED else None
				rows += [(face[0], face[i], face[i + 1]) for i in range(1, len(face) - 1)]
				where += [place or ""] * (len(face) - 2)
			corner.append(v[np.array(rows)][..., [0, 2, 1]])
			region += where
		self.inches = np.concatenate(corner)
		self.corner = look.frame(self.inches.reshape(-1, 3)).reshape(-1, 3, 3)
		region = paint.settled(np.array(region, "<U16"), self.inches[:, :, 2].mean(1))
		side = np.where(self.inches[:, :, 2].mean(1) > 0, "_right", "_left")
		self.region = np.array([r + s if r in paint.SIDED else r for r, s in zip(region, side)])

	def laid(self, region, view, box, scale):
		"""The skin's place at each dot of a flat layer: (rows, columns, 3) in the engine's frame, not a number where there is none."""
		u0, u1, v0, v1 = box
		size = int(round((u1 - u0) * scale)), int(round((v1 - v0) * scale))
		axis, sign = {"left": (2, -1), "right": (2, 1), "top": (1, 1), "below": (1, -1)}[view]
		across = 1 if axis == 2 else 2
		some = np.nonzero(self.region == region)[0]
		towards = np.zeros(3)
		towards[axis] = sign

		def project(p):
			q = np.stack([solve.ORIGIN[0] - p[:, 0] / solve.INCH, p[:, 1] / solve.INCH + solve.ORIGIN[1], p[:, 2] / solve.INCH], -1)
			return np.stack([(q[:, 0] - u0) * scale, (q[:, across] - v0) * scale], -1), FAR - sign * q[:, axis]
		which, near = look.draw(self.corner[some], np.zeros((len(some), 3)), project, towards * FAR, size, faces=True)
		rows, columns = np.mgrid[0 : size[1], 0 : size[0]]
		q = np.empty((size[1], size[0], 3))
		q[..., 0], q[..., across], q[..., axis] = u0 + (columns + 0.5) / scale, v0 + (rows + 0.5) / scale, (FAR - near) * sign
		corner = self.corner[some][np.maximum(which, 0)]
		facing = np.cross(corner[..., 1, :] - corner[..., 0, :], corner[..., 2, :] - corner[..., 0, :])
		facing /= np.maximum(np.linalg.norm(facing, axis=-1, keepdims=True), 1e-12)
		out = look.frame(q)
		out[which < 0] = np.nan
		return out, facing

	def seen(self, place, facing, photo, slack=1.6):
		"""The photo's colour at each place, blank where the jet stands in the way or the skin turns from the camera."""
		photo = match.named(photo)
		image = Image.open(match.REFERENCES / match.FILES[photo]).convert("RGB")
		held, middle = match.CAMERAS[photo]
		out = np.full((*place.shape[:2], 3), 235, np.uint8)
		k = np.nonzero(np.isfinite(place[..., 0]).ravel())[0]
		p, n = place.reshape(-1, 3)[k], facing.reshape(-1, 3)[k]
		uv, deep = camera.project(held, p, middle)
		away = camera.eye(held) - p
		on = (deep > 0) & (uv > 1).all(1) & (uv[:, 0] < image.width - 2) & (uv[:, 1] < image.height - 2) & ((away * n).sum(1) > 0.04 * np.linalg.norm(away, axis=1))
		if not on.any():
			return out
		k, uv, deep = k[on], uv[on], deep[on]
		low, high = uv.min(0) - 4, uv.max(0) + 4
		shrink = min(1.0, 1500 / (high - low).max())
		size = tuple(int(v) for v in np.ceil((high - low) * shrink))

		def project(q):
			at, far = camera.project(held, q, middle)
			return (at - low) * shrink, far
		_, near = look.draw(self.corner, np.zeros((len(self.corner), 3)), project, camera.eye(held), size, faces=True)
		cell = np.clip(((uv - low) * shrink).astype(int), 0, np.array(size) - 1)
		clear = deep < near[cell[:, 1], cell[:, 0]] + slack * solve.INCH
		k, uv = k[clear], uv[clear]
		box = [int(v) for v in (max(low[0], 0), max(low[1], 0), min(high[0], image.width), min(high[1], image.height))]
		pixels = np.asarray(image.crop(box), np.float32)
		x, y = (uv - box[:2] - 0.5).T
		x, y = np.clip(x, 0, pixels.shape[1] - 1.01), np.clip(y, 0, pixels.shape[0] - 1.01)
		i, j = x.astype(int), y.astype(int)
		f, g = (x - i)[:, None], (y - j)[:, None]
		colour = (pixels[j, i] * (1 - f) + pixels[j, i + 1] * f) * (1 - g) + (pixels[j + 1, i] * (1 - f) + pixels[j + 1, i + 1] * f) * g
		out.reshape(-1, 3)[k] = colour.clip(0, 255).astype(np.uint8)
		return out


def ruled(picture, box, view, scale, step, title, gain=1.0):
	"""The laid photo as a reader sees it, its grid over it and numbered along two edges."""
	u0, u1, v0, v1 = box
	back = view == "right"
	image = Image.fromarray(picture).point(lambda v: min(255, int(v * gain)))
	if back:
		image = image.transpose(Image.FLIP_LEFT_RIGHT)
	if view != "below":
		image = image.transpose(Image.FLIP_TOP_BOTTOM)
	whole = Image.new("RGB", (image.width + 34, image.height + 26), "white")
	whole.paste(image, (34, 13))
	d = ImageDraw.Draw(whole, "RGBA")
	for u in np.arange(np.ceil(u0 / step) * step, u1 + 1e-6, step):
		x = 34 + ((u1 - u) if back else (u - u0)) * scale
		d.line([x, 13, x, 13 + image.height], fill=(255, 60, 30, 70))
		d.text((x - 9, 13 + image.height), f"{u:g}", fill=(0, 0, 0))
	for v in np.arange(np.ceil(v0 / step) * step, v1 + 1e-6, step):
		y = 13 + ((v - v0) if view == "below" else (v1 - v)) * scale
		d.line([34, y, 34 + image.width, y], fill=(255, 60, 30, 70))
		d.text((2, y - 6), f"{v:g}", fill=(0, 0, 0))
	d.text((40, 0), title, fill=(0, 0, 0))
	return whole


def main():
	out, scale, step = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
	jet, rows = Jet(os.environ.get("POSE", "")), []
	for index, job in enumerate(sys.argv[4:]):
		region, view, box, photos = job.split(":")
		box = [float(v) for v in box.split(",")]
		place, facing = jet.laid(region, view, box, scale)
		tiles = [ruled(jet.seen(place, facing, photo), box, view, scale, step, f"{region} {view} {photo}", float(os.environ.get("GAIN", 1))) for photo in photos.split(",")]
		row = Image.new("RGB", (sum(t.width for t in tiles), max(t.height for t in tiles)), "white")
		x = 0
		for t in tiles:
			row.paste(t, (x, 0))
			x += t.width
		if out.endswith("/"):
			row.save(f"{out}{index:02d}-{region}-{view}.jpg", quality=92)
			print(index, region, view, row.size, flush=True)
		rows.append(row)
	if out.endswith("/"):
		return
	sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), "white")
	y = 0
	for r in rows:
		sheet.paste(r, (0, y))
		y += r.height
	sheet.save(out, quality=92)
	print(sheet.size)


if __name__ == "__main__":
	main()
