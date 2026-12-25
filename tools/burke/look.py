# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the ship's geometry without Blender: shaded from any place, or its
# edges over a photo through that photo's solved camera.
#
# usage: python3 look.py OUT.png view AZIMUTH ELEVATION X Y Z METRES [WIDTH] [--only name,name] [--edges]
#        python3 look.py OUT.jpg photo NAME x0 y0 x1 y1 [WIDTH] [--only name,name] [--solid]
# --painted draws either with her paint (paint.py), a pixel at a time, the relief left out; over a photo it goes with --solid.
# AZIMUTH is the camera's bearing from the point looked at, 0 ahead and 90 to
# starboard; METRES the width shown.
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import parts  # noqa: E402

TONES = {"grey": (150, 158, 160), "deck": (84, 92, 98), "antifouling": (120, 52, 46), "dark": (28, 28, 30), "glass": (30, 40, 46), "panel": (178, 184, 184),
	"radome": (214, 216, 214), "raft": (136, 146, 148), "lid": (176, 172, 158), "rail": (170, 176, 178), "net": (126, 124, 114), "red": (170, 40, 30), "orange": (214, 84, 40), "ring": (220, 70, 36), "badge": (206, 190, 150),
	"white": (230, 230, 226), "lights": (226, 224, 190), "bronze": (150, 116, 60), "black": (24, 24, 24), "yellow": (214, 172, 40), "rubber": (30, 30, 30), "window": (44, 46, 52), "pot": (128, 137, 146), "brown": (78, 64, 58), "green": (100, 156, 114), "steel": (92, 96, 98), "canvas": (112, 108, 100), "boot": (34, 34, 36), "soot": (40, 40, 42)}


def fill(shape, points, close, triangles, colours, background):
	# A z-buffered picture; points in pixels, `close` larger the nearer (1 / depth
	# through a camera), not above 0 behind it
	h, w = shape
	picture, near = background.copy(), np.full((h, w), np.inf)
	index = np.full((h, w), -1, int)
	P = points[triangles]
	D = close[triangles]
	low, high = np.floor(P.min(1)).astype(int), np.ceil(P.max(1)).astype(int)
	seen = (high[:, 0] >= 0) & (high[:, 1] >= 0) & (low[:, 0] < w) & (low[:, 1] < h) & (D.min(1) > 0)
	for t in np.flatnonzero(seen):
		(ax, ay), (bx, by), (cx, cy) = P[t]
		size = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
		if abs(size) < 1e-9:
			continue
		x0, x1, y0, y1 = max(low[t, 0], 0), min(high[t, 0] + 1, w), max(low[t, 1], 0), min(high[t, 1] + 1, h)
		if x1 <= x0 or y1 <= y0:
			continue
		xs, ys = np.arange(x0, x1) + 0.5, (np.arange(y0, y1) + 0.5)[:, None]
		u = ((bx - xs) * (cy - ys) - (by - ys) * (cx - xs)) / size
		v = ((cx - xs) * (ay - ys) - (cy - ys) * (ax - xs)) / size
		z = u * D[t, 0] + v * D[t, 1] + (1 - u - v) * D[t, 2]
		mask = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (-z < near[y0:y1, x0:x1])
		near[y0:y1, x0:x1][mask] = -z[mask]
		index[y0:y1, x0:x1][mask] = t
	hit = index >= 0
	picture[hit] = colours[index[hit]]
	return picture, index, near


def gather(only=None):
	# Every node's triangles at rest: points, triangles, paints, node names
	points, triangles, paints, names = [], [], [], []
	first = 0
	for name, (mesh, *_rest) in parts.parts().items():
		if mesh is None or not mesh.faces or (only and not any(o in name for o in only)):
			continue
		p, t, q = mesh.triangles()
		points.append(p)
		triangles.append(t + first)
		paints += q
		names += [name] * len(t)
		first += len(p)
	return np.concatenate(points), np.concatenate(triangles), paints, names


def shade(points, triangles, paints, sun, back=None):
	n = np.cross(points[triangles[:, 1]] - points[triangles[:, 0]], points[triangles[:, 2]] - points[triangles[:, 0]])
	n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
	light = 0.45 + 0.12 * n[:, 1] + 0.5 * np.maximum(0, n @ (np.asarray(sun, float) / np.linalg.norm(sun)))
	tone = np.array([TONES.get(p, (255, 0, 255)) for p in paints], float)
	colours = np.clip(tone * light[:, None], 0, 255)
	if back is not None:
		# a face seen from behind shows magenta
		colours[back(n)] = (255, 0, 200)
	return colours, n


def painted(index, pixels, close, points, triangles, paints, names, n, sun, texel, perspective):
	# The picture's pixels in her own paint, lit by the sun and the sky, as sRGB
	import paint
	hit = np.argwhere(index >= 0)
	t = index[hit[:, 0], hit[:, 1]]
	q = pixels[triangles[t]]
	x, y = hit[:, 1] + 0.5, hit[:, 0] + 0.5
	size = (q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 1, 1] - q[:, 0, 1]) * (q[:, 2, 0] - q[:, 0, 0])
	u = ((q[:, 1, 0] - x) * (q[:, 2, 1] - y) - (q[:, 1, 1] - y) * (q[:, 2, 0] - x)) / size
	v = ((q[:, 2, 0] - x) * (q[:, 0, 1] - y) - (q[:, 2, 1] - y) * (q[:, 0, 0] - x)) / size
	w = np.stack([u, v, 1 - u - v], 1)
	if perspective:
		w = w * close[triangles[t]]
		w = w / w.sum(1)[:, None]
	place = np.einsum("ti,tik->tk", w, points[triangles[t]])
	finishes, nodes = sorted(set(paints)), sorted(set(names))
	used = [f if f in paint.ROUGH else "grey" for f in finishes]
	finish, node = np.array([finishes.index(f) for f in paints])[t], np.array([nodes.index(m) for m in names])[t]
	colour = np.empty((len(t), 3))
	for a in range(0, len(t), 200000):
		b = slice(a, a + 200000)
		c = paint.paint(place[b], n[t[b]], finish[b], used, node[b], nodes, np.ones(len(t[b]), np.float32), np.full(len(t[b]), texel, np.float32), paint.SHIPS["stevens"])[0]
		plain = np.isin(finish[b], [i for i, f in enumerate(finishes) if f not in paint.ROUGH])
		c[plain] = np.stack([paint.TONE[f] for f in finishes])[finish[b]][plain]
		colour[b] = c
	light = 0.55 + 0.25 * n[t][:, 1] + 1.5 * np.maximum(0, n[t] @ (np.asarray(sun, float) / np.linalg.norm(sun)))
	colour = np.clip(colour * light[:, None], 0, 1)
	return hit, np.where(colour <= 0.0031308, colour * 12.92, 1.055 * np.power(np.maximum(colour, 1e-9), 1 / 2.4) - 0.055) * 255


def view(azimuth, elevation, centre, metres, width=1400, only=None, height=None, sun=(0.5, 0.9, 0.7), back=True, distance=None, paint=False):
	a, e = math.radians(azimuth), math.radians(elevation)
	out = np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
	right = np.cross((0, 1, 0), out)
	right = right / np.linalg.norm(right) if np.linalg.norm(right) > 1e-6 else np.array([0, 0, -1.0])
	up = np.cross(out, right)
	points, triangles, paints, names = gather(only)
	d = points - np.asarray(centre, float)
	height = height or int(width * 0.62)
	k = width / metres
	pixels = np.stack([width / 2 + d @ right * k, height / 2 - d @ up * k], 1)
	depth = 1000 - d @ out
	colours, n = shade(points, triangles, paints, sun, (lambda n: n @ out < -1e-6) if back else None)
	picture, index, near = fill((height, width), pixels, 2000 - depth, triangles, colours, np.full((height, width, 3), 235.0))
	if back:
		# what shows its back, by node: how many pixels, and where most of them are
		wrong, count = np.unique(index[(index >= 0)], return_counts=True)
		turned = n[wrong] @ out < -1e-6
		for t, c in () if paint else sorted(zip(wrong[turned], count[turned]), key=lambda q: -q[1])[:12]:
			print(f"  behind: {names[t]} {paints[t]} {c} px at", *(points[triangles[t]].mean(0) - (0, parts.LIFT, 0)).round(2), "corners", *(tuple(float(v) for v in (p - (0, parts.LIFT, 0)).round(2)) for p in points[triangles[t]]))
	if paint:
		hit, tone = painted(index, pixels, 2000 - depth, points, triangles, paints, names, n, sun, 1 / k, False)
		picture[hit[:, 0], hit[:, 1]] = tone
	return Image.fromarray(picture.astype(np.uint8))


def over(name, box, width=1600, only=None, solid=False, paint=False):
	# The photos' cameras were solved in heights above her black band (references/research/marking)
	marking = HERE / "references" / "research" / "marking"
	sys.path[:0] = [str(marking), str(HERE.parent / "verify")]
	import lay
	solved = json.loads((marking / "solved.json").read_text())
	x0, y0, x1, y1 = box
	k = width / (x1 - x0)
	im = ImageOps.exif_transpose(Image.open(next((HERE / "references" / "photos").glob(name + ".*")))).convert("RGB").crop(box)
	im = im.resize((width, round((y1 - y0) * k)), Image.LANCZOS)
	points, triangles, paints, names = gather(only)
	low = points - (0, parts.LIFT, 0)
	r = lay.solve.look(np.array(solved["cameras"][name]), low, solved["sizes"][name])
	pixels, depths = (np.asarray(r[0], float).reshape(-1, 2) - (x0, y0)) * k, np.asarray(r[1], float)
	colours, n = shade(points, triangles, paints, (0.5, 0.9, 0.7))
	picture, index, near = fill((im.size[1], im.size[0]), pixels, np.where(depths > 0.05, 1 / np.maximum(depths, 0.05), -1), triangles, colours, np.asarray(im, float))
	if solid:
		if paint:
			hit, tone = painted(index, pixels, 1 / np.maximum(depths, 0.05), points, triangles, paints, names, n, (0.5, 0.9, 0.7), 0.03, True)
			picture[hit[:, 0], hit[:, 1]] = tone
		return Image.fromarray(picture.astype(np.uint8))
	# an edge wherever the face drawn turns or changes paint or part
	key = np.array([hash((round(a, 1), round(b, 1), round(c, 1), p, q)) for (a, b, c), p, q in zip(n, paints, names)])
	held = np.where(index >= 0, key[index], 0)
	edge = np.zeros(held.shape, bool)
	edge[:, 1:] |= held[:, 1:] != held[:, :-1]
	edge[1:, :] |= held[1:, :] != held[:-1, :]
	out = np.asarray(im).copy()
	out[edge] = (255, 30, 30)
	return Image.fromarray(out)


if __name__ == "__main__":
	words = sys.argv[1:]
	only = None
	if "--only" in words:
		i = words.index("--only")
		only = words[i + 1].split(",")
		del words[i:i + 2]
	solid = "--solid" in words
	paint = "--painted" in words
	words = [w for w in words if w not in ("--solid", "--painted")]
	out = str(Path(words[0]).resolve())
	if words[1] == "view":
		q = [float(v) for v in words[2:]]
		view(q[0], q[1], q[2:5], q[5], int(q[6]) if len(q) > 6 else 1400, only, paint=paint).save(out)
	else:
		q = [int(v) for v in words[3:]]
		over(words[2], tuple(q[:4]), q[4] if len(q) > 4 else 1600, only, solid, paint).save(out)
