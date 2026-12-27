# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# overlay.py ID x0,y0,x1,y1 ZOOM OUT.jpg [sections]: draws airframe.py's shapes over a photo through its solved camera:
# the named lines yellow, sections blue each half metre, the shape's own outline red, and the points solved from the
# photos as white crosses. The cameras are photos.json's.
import json, os, sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
sys.dont_write_bytecode = True
import airframe, camera  # noqa: E402

SOLVED = json.load(open(os.path.join(HERE, "photos.json")))
PHOTOS = {e["id"]: e for e in json.load(open(os.path.join(HERE, "references.json")))["references"]}


def seen(name, points, size):
	p = np.asarray(points, float)
	q, _ = camera.project(np.array(SOLVED["cameras"][name]), p.reshape(-1, 3), (size[0] / 2, size[1] / 2))
	return q.reshape(p.shape[:-1] + (2,))


def shapes():
	# The nose and the body behind the mouth: stations, grid and lines of each
	out = []
	for table, first, last in (("nose", 0.02, 7.2), ("cowl", 5.6, 18.4)):
		body = airframe.Body(table)
		stations = np.unique(np.round(np.concatenate([np.arange(first, 1, 0.04), np.arange(max(first, 1), last + 0.01, 0.1), [last]]), 3))
		grid = airframe.frame(body.grid(stations))
		if table == "cowl":   # ahead of the mouth's plane there is no skin
			grid = grid.copy()
			grid[airframe.ahead(grid * [-1, 1, 1])] = np.nan
		out.append((stations, grid, [airframe.frame(np.array([[s, *body.corners(s)[k, [1, 0]]] for s in stations])) for k in range(len(body.names))]))
	return out


def main():
	name, box, zoom, out = sys.argv[1:5]
	x0, y0, x1, y1 = map(int, box.split(","))
	zoom = float(zoom)
	assert (x1 - x0) * (y1 - y0) * zoom * zoom < 6e6, "the crop is too large"
	image = Image.open(os.path.join(HERE, "references", PHOTOS[name]["file"])).convert("RGB")
	size = image.size
	crop = image.crop((x0, y0, x1, y1)).resize((int((x1 - x0) * zoom), int((y1 - y0) * zoom)), 3)
	draw = ImageDraw.Draw(crop)
	place = lambda q: [tuple(p) for p in (np.asarray(q) - [x0, y0]) * zoom]
	every = shapes()
	for (stations, grid, lines), flip in ((e, f) for e in every for f in (1, -1)):
		mirror = np.array([1, 1, flip])
		q = seen(name, grid * mirror, size)
		if "sections" in sys.argv:
			for i, s in enumerate(stations):
				if abs(s * 2 - round(s * 2)) < 1e-6:
					draw.line(place(q[i][np.isfinite(q[i]).all(-1)]), fill=(60, 120, 255), width=1)
		for line in lines:
			draw.line(place(seen(name, line * mirror, size)), fill=(255, 220, 0), width=1)
	# the outline: the edge of everything the skin covers
	cover = Image.new("L", crop.size, 0)
	fill = ImageDraw.Draw(cover)
	for (_, grid, _), flip in ((e, f) for e in every for f in (1, -1)):
		q = (seen(name, grid * [1, 1, flip], size) - [x0, y0]) * zoom
		whole = np.isfinite(q).all(-1)
		for i, j in np.argwhere(whole[:-1, :-1] & whole[1:, :-1] & whole[1:, 1:] & whole[:-1, 1:]):
			fill.polygon([tuple(q[i, j]), tuple(q[i + 1, j]), tuple(q[i + 1, j + 1]), tuple(q[i, j + 1])], fill=255)
	m = np.asarray(cover) > 0
	rim = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
	a = np.asarray(crop).copy()
	a[rim] = [255, 0, 0]
	crop = Image.fromarray(a)
	draw = ImageDraw.Draw(crop)
	for n, p in SOLVED["points"].items():
		(x, y), = place(seen(name, [p], size))
		draw.line((x - 3, y, x + 3, y), fill=(255, 255, 255))
		draw.line((x, y - 3, x, y + 3), fill=(255, 255, 255))
	crop.save(out, quality=90)


if __name__ == "__main__":
	main()
