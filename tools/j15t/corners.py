# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Corners of a photographed jet to a fraction of a pixel: each edge that meets at a
# corner is given roughly, by two points read off a crop; the line is fitted to the
# strongest change of brightness across it, and the corner is where two lines meet.
#
#   python3 -I corners.py PHOTO EDGES.json OUT.json [SHEET.jpg]
#
# EDGES.json: {"edges": {name: [x0, y0, x1, y1] or {"line": [...], "reach": px}},
#   "corners": {name: [edge, edge]}, "points": {name: [x, y]}}
import json, sys

import numpy as np
from PIL import Image, ImageDraw


def luminance(path):
	return np.asarray(Image.open(path).convert("L"), float)


def sample(image, x, y):
	h, w = image.shape
	x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
	i, j = x.astype(int), y.astype(int)
	a, b = x - i, y - j
	return (image[j, i] * (1 - a) + image[j, i + 1] * a) * (1 - b) + (image[j + 1, i] * (1 - a) + image[j + 1, i + 1] * a) * b


def fit(image, line, reach=8, trim=0.06):
	# The straight edge near a rough one: (point, direction, rms px, share of the length that agrees)
	a, b = np.array(line[:2], float), np.array(line[2:], float)
	length = np.linalg.norm(b - a)
	d = (b - a) / length
	n = np.array([-d[1], d[0]])
	along = np.linspace(trim, 1 - trim, max(12, int(length / 2))) * length
	across = np.arange(-reach - 2, reach + 2.01, 0.5)
	p = a + along[:, None, None] * d + across[None, :, None] * n
	v = sample(image, p[..., 0], p[..., 1])
	# along the edge first, against noise, then the slope across it over two pixels
	kernel = np.ones(5) / 5
	v = np.apply_along_axis(lambda c: np.convolve(np.pad(c, 2, mode="edge"), kernel, "valid"), 0, v)
	slope = np.abs(v[:, 4:] - v[:, :-4])
	middle = across[2:-2]
	weight = slope * np.exp(-(middle / reach) ** 2)
	best = weight.argmax(1)
	strength = slope[np.arange(len(best)), best]
	at = middle[best].copy()
	for i, k in enumerate(best):
		if 0 < k < len(middle) - 1:
			l, c, r = slope[i, k - 1], slope[i, k], slope[i, k + 1]
			bend = l - 2 * c + r
			if bend < 0:
				at[i] += 0.5 * 0.5 * (l - r) / bend
	good = strength > max(3.0, 0.35 * np.median(strength))
	best_count, keep = -1, None
	random = np.random.default_rng(1)
	index = np.flatnonzero(good)
	if len(index) < 6:
		return None
	for _ in range(300):
		i, j = random.choice(index, 2, replace=False)
		if abs(along[i] - along[j]) < length / 5:
			continue
		m = (at[j] - at[i]) / (along[j] - along[i])
		inside = good & (np.abs(at - at[i] - m * (along - along[i])) < 0.8)
		if inside.sum() > best_count:
			best_count, keep = inside.sum(), inside
	m, c = np.polyfit(along[keep], at[keep], 1)
	rms = float(np.sqrt(np.mean((at[keep] - m * along[keep] - c) ** 2)))
	point = a + c * n
	direction = d + m * n
	return point, direction / np.linalg.norm(direction), rms, float(keep.mean())


def meet(first, second):
	A = np.stack([first[1], -second[1]], 1)
	s = np.linalg.solve(A, second[0] - first[0])
	return first[0] + s[0] * first[1]


def main():
	photo, edges, out = sys.argv[1:4]
	image = luminance(photo)
	job = json.load(open(edges))
	lines = {}
	for name, e in job["edges"].items():
		line, reach = (e, 8) if isinstance(e, list) else (e["line"], e.get("reach", 8))
		lines[name] = fit(image, line, reach)
		if lines[name] is None:
			print(f"{name:32s} no edge")
		else:
			print(f"{name:32s} rms {lines[name][2]:.2f} px, {100 * lines[name][3]:.0f}% agree")
	marks = {name: [round(float(v), 2) for v in p] for name, p in job.get("points", {}).items()}
	for name, (a, b) in job.get("corners", {}).items():
		if lines[a] and lines[b]:
			marks[name] = [round(float(v), 2) for v in meet(lines[a], lines[b])]
	json.dump(marks, open(out, "w"), indent=1)
	if len(sys.argv) > 4:
		picture = Image.open(photo).convert("RGB")
		scale = 3 if picture.width < 1200 else 2 if picture.width < 2400 else 1
		picture = picture.resize((picture.width * scale, picture.height * scale), Image.LANCZOS)
		draw = ImageDraw.Draw(picture)
		for name, l in lines.items():
			if l:
				e = job["edges"][name]
				e = e if isinstance(e, list) else e["line"]
				reach = np.hypot(e[2] - e[0], e[3] - e[1])
				p, q = (l[0]) * scale, (l[0] + l[1] * reach) * scale
				draw.line([*p, *q], fill=(255, 0, 0), width=1)
		for name, (x, y) in marks.items():
			x, y = x * scale, y * scale
			draw.line([x - 9, y, x - 2, y], fill=(255, 255, 0)); draw.line([x + 2, y, x + 9, y], fill=(255, 255, 0))
			draw.line([x, y - 9, x, y - 2], fill=(255, 255, 0)); draw.line([x, y + 2, x, y + 9], fill=(255, 255, 0))
			draw.text((x + 5, y + 5), name, fill=(255, 255, 0))
		picture.save(sys.argv[4], quality=92)


if __name__ == "__main__":
	main()
