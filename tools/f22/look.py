# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the shape shaded, without Blender: through a solved photo's camera with the photo and the shape's edges over it beside
# it, or from a place given round the jet. Seconds a picture, for looking at a shape while it is made.
#
# usage: python3 -B look.py OUT.jpg PHOTO|AZIMUTH,ELEVATION,DISTANCE,s,w,b[,LENS] [x0 y0 x1 y1] [--width W] [--only photo] [--model [drive=value ...]]
#   --model draws exterior.py's parts, their drives set, in place of parts.py's quick shape
#   the box is in the photo's pixels, distances in inches; azimuth 0 looks from ahead, 90 from port
import json, math, os, pickle, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "verify"))
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw

import camera
import parts

Image.MAX_IMAGE_PIXELS = 100_000_000
INCH = 0.0254
SOLVED = os.path.join(HERE, "photos.json")
PHOTOS = os.path.join(HERE, "references", "photos")
COLOURS = {"paint": (150, 155, 160), "gap": (60, 62, 66), "glass": (86, 74, 54), "liner": (80, 72, 64), "duct": (190, 192, 194), "skin": (150, 155, 160), "lip": (120, 124, 128), "canopy": (86, 74, 54), "dark": (24, 24, 26), "nozzle": (112, 104, 98), "bay": (236, 236, 230), "gear": (244, 244, 240), "oleo": (190, 196, 204), "tyre": (44, 44, 46), "wheel": (238, 238, 234), "steel": (150, 152, 156), "metal": (120, 112, 104), "cable": (28, 28, 30), "pipe": (176, 180, 176), "lamp": (250, 246, 210), "black": (40, 41, 43), "cloth": (62, 66, 56), "label": (200, 196, 180), "bottle": (70, 170, 60), "suit": (84, 92, 72), "vest": (74, 80, 64), "glove": (104, 106, 92), "helmet": (128, 132, 134), "visor": (30, 30, 34), "mask": (54, 56, 56), "webbing": (108, 108, 92), "stripe": (190, 40, 40), "red": (200, 30, 30), "green": (30, 170, 90), "strip": (206, 206, 120), "burner": (30, 28, 26), "tank": (150, 158, 168), "pylon": (190, 192, 192)}


def shape(given=None, fine=3.0):
	# Every face of the jet: corners in the working frame, and colours
	every = [(t, COLOURS[finish]) for items in parts.nodes(given, fine).values() for t, finish in items]
	return np.concatenate([t for t, _ in every]), np.concatenate([np.tile(np.array(c, float), (len(t), 1)) for t, c in every])


def _aboard():
	from cockpit import lining
	return {f"pit_{k}": c[:3] for k, c in lining.SEEN.items()} | {"hud": (150, 170, 150)}


COLOURS.update(_aboard())
SHAPES = ("aboard.py", *(f"cockpit/{f}" for f in ("front.py", "hands.py", "kit.py", "panels.json", "panels.py", "place.py", "seat.py", "shell.py")), "airframe.py", "bays.py", "canopy.py", "crew.py", "exterior.py", "fittings.py", "gear.py", "limbs.py", "mesh.py", "parts.py", "rig.py", "shape.json")


def assembled():
	# exterior.py's whole model, kept between runs until one of the files that shape it changes
	import exterior
	kept = os.path.join(HERE, "references", "research", "assembled.pickle")
	if os.path.exists(kept) and os.path.getmtime(kept) > max(os.path.getmtime(os.path.join(HERE, f)) for f in SHAPES):       # ours, written below
		with open(kept, "rb") as file:
			return pickle.load(file)
	made = exterior.assemble()
	if os.access(os.path.dirname(kept), os.W_OK):      # a build machine has no references, and may write none
		with open(f"{kept}.{os.getpid()}", "wb") as file:
			pickle.dump(made, file)
		os.replace(file.name, kept)
	return made


def model(drives):
	# The same of exterior.py's parts, posed
	import mesh
	import rig
	made = assembled()
	rested, joints = rig.rest(made.parts, made.joints)
	posed = rig.posed(rested, joints, drives)
	corner, colour = [], []
	for name, v in posed.items():
		made.parts[name].vertices = v
		t, finishes = mesh.triangles(made.parts[name])
		corner.append(t[..., [0, 2, 1]])
		colour.append(np.array([COLOURS.get(f, (170, 90, 170)) for f in finishes], float))
	return np.concatenate(corner), np.concatenate(colour)


def draw(corner, colour, project, eye, size, sun=(-0.3, 0.85, -0.35)):
	# The nearest face at each pixel, by points laid over each triangle about a pixel apart; faces shaded from either side
	w, h = size
	uv, depth = project(corner.reshape(-1, 3))
	uv, depth = uv.reshape(-1, 3, 2), depth.reshape(-1, 3)
	seen = (depth > 1).all(1) & (uv.max(1) > 0).all(1) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h)
	normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	area = np.linalg.norm(normal, axis=1)
	seen &= area > 1e-9
	normal = normal / np.maximum(area, 1e-9)[:, None]
	away = eye - corner.mean(1)
	normal *= np.sign((away * normal).sum(1))[:, None]
	head = ((away / np.linalg.norm(away, axis=1)[:, None]) * normal).sum(1).clip(0, 1)
	shade = (0.24 + 0.16 * (normal[:, 1] * 0.5 + 0.5) + 0.42 * np.clip(normal @ (np.array(sun) / np.linalg.norm(sun)), 0, 1) + 0.28 * head)[:, None] * colour
	edges = np.linalg.norm(uv - np.roll(uv, 1, 1), axis=2).max(1)
	steps = np.where(seen, np.clip(np.ceil(edges * 1.35), 1, 3000), 0).astype(int)
	near, which = np.full(w * h, np.inf), np.full(w * h, -1)
	for n in np.unique(steps[steps > 0]):
		rows = np.nonzero(steps == n)[0]
		i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
		keep = i + j < n
		a, b = (i[keep] + 1 / 3) / n, (j[keep] + 1 / 3) / n
		for some in np.array_split(rows, max(1, len(rows) * len(a) // 2000000)):
			weight = np.stack([1 - a - b, a, b], 1)
			at = np.einsum("pk,tkc->tpc", weight, uv[some]).reshape(-1, 2)
			far = (1 / np.einsum("pk,tk->tp", weight, 1 / depth[some])).reshape(-1)
			x, y = np.floor(at[:, 0]).astype(int), np.floor(at[:, 1]).astype(int)
			ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
			cell, far, owner = (y * w + x)[ok], far[ok], np.repeat(some, len(a))[ok]
			order = np.lexsort((far, cell))
			cell, far, owner = cell[order], far[order], owner[order]
			first = np.concatenate([[True], cell[1:] != cell[:-1]]) if len(cell) else np.zeros(0, bool)
			cell, far, owner = cell[first], far[first], owner[first]
			closer = far < near[cell]
			near[cell[closer]], which[cell[closer]] = far[closer], owner[closer]
	image = np.full((w * h, 3), (196, 208, 222), float)
	hit = which >= 0
	image[hit] = shade[which[hit]]
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w), which.reshape(h, w), near.reshape(h, w)


def path(view):
	at = os.path.join(PHOTOS, view + ".jpg")
	return at if os.path.exists(at) else os.path.join(PHOTOS, "..", "closeups", view + ".jpg")


def through(view):
	# A solved photo's camera: project(points) -> pixels, depths in inches; its eye, in the working frame; and the photo's size
	c = np.array(json.load(open(SOLVED))["photos"][view]["camera"])
	size = np.array(Image.open(path(view)).size)

	def project(p):
		uv, z = camera.project(c, np.asarray(p) * [-INCH, INCH, INCH], size / 2)
		return uv, z / INCH

	return project, camera.eye(c) * [-1, 1, 1] / INCH, size


def placed(view, width):
	# A camera at a place given round the jet
	azimuth, elevation, away, s, y, z, *lens = (float(v) for v in view.split(","))
	a, e, target = math.radians(azimuth), math.radians(elevation), np.array([s, y, z])
	eye = target + away * np.array([-math.cos(a) * math.cos(e), math.sin(e), -math.sin(a) * math.cos(e)])
	look = (target - eye) / away
	right = np.cross([0, 1, 0], look)          # the frame is left-handed
	right /= np.linalg.norm(right)
	up = np.cross(look, right)
	focal, size = width * (lens[0] if lens else 85) / 36, (width, width * 5 // 8)

	def project(p):
		d = p - eye
		deep = d @ look
		return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], 1), deep

	return project, eye, size


def beside(view, box, width, corner, colour, only=False):
	# The photo with the shape's rim (red) and folds (yellow) over it, and the shape beside it
	whole, eye, full = through(view)
	if not box:
		uv, _ = whole(corner.reshape(-1, 3))
		low, high = uv.min(0), uv.max(0)
		pad = (high - low) * 0.03
		box = [*np.maximum(low - pad, 0), *np.minimum(high + pad, full)]
	x0, y0, x1, y1 = box
	scale = width / (x1 - x0)
	size = (width, round((y1 - y0) * scale))
	picture, hit, *_ = draw(corner, colour, lambda p: ((whole(p)[0] - [x0, y0]) * scale, whole(p)[1]), eye, size)
	photo = Image.open(path(view)).convert("RGB")
	photo = np.asarray(photo.crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS), float)
	low, high = np.percentile(photo, (1, 99))
	photo = np.clip((photo - low) / (high - low), 0, 1) ** 0.7 * 255
	rim = hit & ~(np.roll(hit, 1, 0) & np.roll(hit, -1, 0) & np.roll(hit, 1, 1) & np.roll(hit, -1, 1))
	tone = np.asarray(picture.convert("L"), float)
	fold = np.zeros_like(hit)
	fold[1:] |= np.abs(np.diff(tone, axis=0)) > 16
	fold[:, 1:] |= np.abs(np.diff(tone, axis=1)) > 16
	photo[fold] = (255, 210, 40)
	photo[rim] = (255, 40, 40)
	photo = Image.fromarray(photo.astype(np.uint8))
	ImageDraw.Draw(photo).text((4, 4), view, fill=(255, 255, 0))
	if only:
		return photo
	both = Image.new("RGB", (2 * width + 6, size[1]))
	both.paste(photo, (0, 0))
	both.paste(picture, (width + 6, 0))
	return both


def main():
	words, args, width, only, drives = iter(sys.argv[1:]), [], 1000, False, None
	for a in words:
		if a == "--width":
			width = int(next(words))
		elif a == "--only":
			only = next(words) == "photo"
		elif a == "--model":
			drives = {}
		elif "=" in a:
			name, value = a.split("=")
			drives[name] = float(value)
		else:
			args.append(a)
	out, view, box = args[0], args[1], [float(v) for v in args[2:6]]
	corner, colour = shape() if drives is None else model(drives)
	if "," in view:
		project, eye, size = placed(view, width)
		draw(corner, colour, project, eye, size)[0].save(out, quality=90)
	else:
		beside(view, box, width, corner, colour, only).save(out, quality=90)


if __name__ == "__main__":
	main()
