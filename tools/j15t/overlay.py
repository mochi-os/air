# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the shape over a photo through its solved camera: the parts' outlines
# on the photo, and beside it the shape shaded. Seconds a try, no Blender.
#
# usage: python3 -B overlay.py OUT.jpg PHOTO [x0 y0 x1 y1] [--width W] [--fresh]
import glob, os, pickle, sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import airframe  # noqa: E402
import camera as C  # noqa: E402
from frame import Match, level  # noqa: E402

PHOTOS = os.path.join(HERE, "references", "exterior", "photos")
CACHE = os.path.join(HERE, "references", "body.pickle")
# Each photo's canard and tailplane angles, (starboard, port), degrees, trailing edge down (references/research/shape-2026-12-21/panels.py)
POSES = {"06-above-port": ((-3.7, -5.3), (-1.4, 2.3)), "06-planform-top": ((-11.1, -11.4), (3.2, 3.4)), "06-top-rear": ((-7.9, -8.6), (4.3, 1.7)), "1518-below-official": ((4.2, 2.4), (3.1, 5.6)), "1518-below-rear-stbd": ((3.6, 3.6), (0.9, -2.3)), "below-gear-down": ((3.6, 3.4), (3, 3))}


def skin(fresh):
	if fresh or not os.path.exists(CACHE):
		pickle.dump(airframe.body(), open(CACHE, "wb"))
	return pickle.load(open(CACHE, "rb"))


def draw(match, photo, pieces, box, width):
	path = glob.glob(os.path.join(PHOTOS, photo + ".*"))[0]
	image = Image.open(path)
	size = image.size
	x0, y0, x1, y1 = box or (0, 0, *size)
	scale = width / (x1 - x0)
	crop = image.crop((x0, y0, x1, y1)).convert("RGB").resize((width, round((y1 - y0) * scale)), Image.LANCZOS)
	eye = level(C.eye(match.cameras[photo]))
	faces = []
	for number, (name, (grid, closed)) in enumerate(pieces.items()):
		uv, _ = match.project(photo, grid.reshape(-1, 3), size)
		uv = ((uv - [x0, y0]) * scale).reshape(*grid.shape[:2], 2)
		g, q = (np.concatenate([grid, grid[:, :1]], 1), np.concatenate([uv, uv[:, :1]], 1)) if closed else (grid, uv)
		a, b, c, d = g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]
		normal = np.cross(c - a, d - b)
		middle = (a + b + c + d) / 4
		far = np.linalg.norm(middle - eye, axis=-1)
		view = (middle - eye) / far[..., None]
		length = np.maximum(np.linalg.norm(normal, axis=-1), 1e-12)
		normal = normal / length[..., None]
		normal = np.where((normal * view).sum(-1)[..., None] > 0, -normal, normal)
		shade = 0.35 + 0.65 * np.clip(normal @ (np.array([-0.45, 0.8, 0.4]) / 1.0), 0, 1)
		corners = np.stack([q[:-1, :-1], q[1:, :-1], q[1:, 1:], q[:-1, 1:]], 2)
		for i, j in np.ndindex(far.shape):
			faces.append((far[i, j], number, shade[i, j], corners[i, j]))
	faces.sort(key=lambda f: -f[0])
	marks, lit = Image.new("L", crop.size, 0), Image.new("RGB", crop.size, (150, 180, 215))
	one, two = ImageDraw.Draw(marks), ImageDraw.Draw(lit)
	for _, number, shade, p in faces:
		points = [tuple(v) for v in p]
		one.polygon(points, fill=number + 1, outline=number + 1)
		two.polygon(points, fill=(int(235 * shade), int(235 * shade), int(240 * shade)), outline=(int(225 * shade), int(225 * shade), int(230 * shade)))
	m = np.asarray(marks).astype(int)
	edge = np.zeros(m.shape, bool)
	edge[:, 1:] |= m[:, 1:] != m[:, :-1]
	edge[1:] |= m[1:] != m[:-1]
	over = np.asarray(crop).copy()
	over[edge] = [255, 0, 80]
	return Image.fromarray(over), lit


def main():
	words = sys.argv[1:]
	fresh = "--fresh" in words
	words = [w for w in words if w != "--fresh"]
	width = 1400
	if "--width" in words:
		at = words.index("--width")
		width = int(words[at + 1])
		del words[at : at + 2]
	out, photo, box = words[0], words[1], tuple(float(v) for v in words[2:6]) or None
	canard, tailplane = POSES.get(photo, ((0, 0), (0, 0)))
	over, lit = draw(Match(), photo, airframe.pieces(canard, tailplane, skin(fresh)), box, width)
	beside = over.width < over.height * 1.2
	sheet = Image.new("RGB", (over.width * 2, over.height) if beside else (over.width, over.height * 2))
	sheet.paste(over, (0, 0))
	sheet.paste(lit, (over.width, 0) if beside else (0, over.height))
	sheet.save(out, quality=90)


if __name__ == "__main__":
	main()
