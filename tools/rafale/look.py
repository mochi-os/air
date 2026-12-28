# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Looks at the gathered faces without Blender: from any side, or through a solved
# photo's camera beside and over the photo. numpy and Pillow only.
#   python3 look.py OUT.jpg photo ID [left top right bottom, in photo pixels] | python3 look.py OUT.jpg view AZIMUTH ELEVATION [s y z reach]
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import camera as C  # noqa: E402

Image.MAX_IMAGE_PIXELS = 90_000_000
SOLVED = HERE / "photos.json"
TINT = {"paint": (150, 156, 163), "radome": (128, 134, 142), "glass": (120, 96, 60), "nozzle": (62, 62, 66), "metal": (186, 176, 158), "aerial": (40, 42, 46), "duct": (30, 32, 36), "dark": (18, 18, 20), "gap": (60, 62, 66), "groove": (110, 114, 120), "strip": (206, 196, 90), "gear": (190, 192, 196), "steel": (150, 150, 154), "oleo": (210, 212, 216), "tyre": (34, 34, 36), "bay": (170, 172, 168), "cockpit": (46, 48, 50), "liner": (70, 66, 62), "petal": (54, 53, 53), "linkage": (90, 84, 76), "holder": (100, 84, 66), "rail": (176, 158, 116), "lamp": (240, 240, 230), "lamp_glass": (214, 218, 218), "lens": (166, 172, 178), "cable": (30, 30, 30), "pipe": (120, 120, 90), "wheel": (160, 160, 164), "hub": (120, 120, 124), "sensor": (40, 90, 70), "red": (190, 40, 36), "green": (40, 150, 70), "blue": (62, 122, 172), "black": (40, 41, 44), "cloth": (62, 62, 66), "webbing": (92, 88, 78), "label": (190, 48, 36), "cover": (66, 60, 56), "mirror": (170, 180, 190), "suit": (92, 98, 70), "vest": (66, 72, 52), "glove": (84, 88, 66), "helmet": (170, 172, 168), "visor": (30, 32, 36), "mask": (70, 74, 72), "stain": (104, 100, 94), "brass": (190, 160, 96), "verdant": (60, 130, 90), "primer": (172, 164, 146)}


def drawn(triangles, colours, project, size):
	# A z-buffered picture: project(points) -> (pixels, depth). Returns (colour, depth, which face)
	w, h = size
	image, deep, which = np.zeros((h, w, 3), np.uint8), np.full((h, w), np.inf), np.full((h, w), -1)
	q, d = project(triangles.reshape(-1, 3))
	q, d = q.reshape(-1, 3, 2), d.reshape(-1, 3)
	low, high = np.floor(q.min(1)).astype(int), np.ceil(q.max(1)).astype(int)
	keep = (d > 0).all(1) & (high[:, 0] >= 0) & (high[:, 1] >= 0) & (low[:, 0] < w) & (low[:, 1] < h)
	for k in np.flatnonzero(keep):
		(x0, y0), (x1, y1) = np.maximum(low[k], 0), np.minimum(high[k], [w - 1, h - 1])
		if x1 < x0 or y1 < y0:
			continue
		a, b, c = q[k]
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if abs(area) < 1e-9:
			continue
		x, y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
		u = ((b[0] - x) * (c[1] - y) - (b[1] - y) * (c[0] - x)) / area
		v = ((c[0] - x) * (a[1] - y) - (c[1] - y) * (a[0] - x)) / area
		t = 1 - u - v
		z = u * d[k, 0] + v * d[k, 1] + t * d[k, 2]
		view = deep[y0 : y1 + 1, x0 : x1 + 1]
		hit = (u >= -1e-6) & (v >= -1e-6) & (t >= -1e-6) & (z < view)
		view[hit] = z[hit]
		image[y0 : y1 + 1, x0 : x1 + 1][hit] = colours[k]
		which[y0 : y1 + 1, x0 : x1 + 1][hit] = k
	return image, deep, which


def faces(parts):
	import mesh
	out, paint = [], []
	for part in parts.values():
		t, f = mesh.triangles(part)
		out.append(t)
		paint += f
	return np.concatenate(out), paint


def shaded(triangles, paint, toward, up=(0.0, 0.0, 1.0)):
	n = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
	n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
	light = 0.42 + 0.30 * np.clip(n @ np.asarray(up), -0.6, 1) + 0.40 * np.abs(n @ toward) ** 1.5
	return np.clip(np.array([TINT.get(p, (150, 150, 150)) for p in paint]) * light[:, None], 0, 255).astype(np.uint8)


def view(parts, azimuth, elevation, about=(7600, 0, 600), reach=8600, size=(1600, 900)):
	# From a bearing: 0 dead ahead, 90 from starboard, 180 astern
	t, paint = faces(parts)
	a, e = np.radians([azimuth, elevation])
	eye = np.array([-np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
	right = np.cross([0, 0, 1.0], eye) if abs(elevation) < 89 else np.array([1.0, 0, 0])
	right = -right / np.linalg.norm(right) * -1
	up = np.cross(eye, right)
	k = size[0] / 2 / reach
	project = lambda p: (np.stack([size[0] / 2 + (p - about) @ right * k, size[1] / 2 - (p - about) @ up * k], 1), 1e6 - (p - about) @ eye)
	image, deep, _ = drawn(t, shaded(t, paint, eye), project, size)
	image[~np.isfinite(deep)] = (236, 238, 240)
	return Image.fromarray(image)


def photo(parts, name, box=None, width=1500, joints=None):
	# The photo, the model through its camera, and the model's outline over the photo
	entry = next(e for e in json.loads((HERE / "references.json").read_text())["references"] if e["id"] == name)
	im = Image.open(next(p for p in (HERE / "references" / entry["file"], HERE / entry["file"]) if p.exists())).convert("RGB")
	W, H = im.size
	camera = np.array(json.loads(SOLVED.read_text())["photos"][name]["camera"])
	t, paint = faces(parts)
	metres = lambda p: np.stack([-p[:, 0], p[:, 2], p[:, 1]], 1) / 1000
	if box is None:
		q, _ = C.project(camera, metres(t.reshape(-1, 3)), (W / 2, H / 2))
		a, b = q.min(0), q.max(0)
		pad = 0.03 * (b - a).max()
		box = (max(0, a[0] - pad), max(0, a[1] - pad), min(W, b[0] + pad), min(H, b[1] + pad))
	x0, y0, x1, y1 = box
	k = width / (x1 - x0)
	size = (width, int((y1 - y0) * k))
	im = im.crop(tuple(int(v) for v in box)).resize(size, Image.LANCZOS)

	def project(p):
		q, d = C.project(camera, metres(p), (W / 2, H / 2))
		return (q - [x0, y0]) * k, d

	eye = C.eye(camera)
	eye = np.array([-eye[0], eye[2], eye[1]]) * 1000 - [7600, 0, 600]
	image, deep, which = drawn(t, shaded(t, paint, eye / np.linalg.norm(eye)), project, size)
	inside = np.isfinite(deep)
	edge = np.zeros_like(inside)
	step = np.where(inside, deep, 1e3)
	for axis in (0, 1):
		jump = np.abs(np.diff(step, axis=axis)) > 0.12
		if axis:
			edge[:, 1:] |= jump
		else:
			edge[1:] |= jump
	over = np.array(im)
	over[edge] = (255, 40, 40)
	image[~inside] = np.array(im)[~inside] // 2 + 110
	return Image.fromarray(image), Image.fromarray(over)


if __name__ == "__main__":
	import exterior
	parts = exterior.assemble().parts
	if sys.argv[2] == "photo":
		a, b = photo(parts, sys.argv[3], tuple(map(float, sys.argv[4:8])) if len(sys.argv) > 7 else None)
		out = Image.new("RGB", (a.width, a.height + b.height + 6))
		out.paste(b, (0, 0))
		out.paste(a, (0, b.height + 6))
	else:
		v = list(map(float, sys.argv[3:]))
		out = view(parts, v[0], v[1], *((v[2:5], v[5]) if len(v) > 5 else ()))
	out.save(sys.argv[1], quality=90)
