# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the draft shaded, without Blender, in a second or two: through a solved photo's camera with the photo beside
# it and the shape's edges on it in red, or from a place round the aircraft. For looking at a shape while it is made.
#
# usage: python3 -I look.py OUT.jpg VIEW [VIEW ...] [--width W] [--only a,b] [--without a,b] [--pose drive=value,...]
#   VIEW is PHOTO[:x0,y0,x1,y1], the box in the photo's pixels; or AZIMUTH,ELEVATION,DISTANCE,FS,WL,BL[,LENS]:
#   degrees round from the nose to starboard, up, and inches
# --paint yes: each pixel painted as build.py paints its sheets, under a plain sky, and the photo left without edges; with
#   --clear yes, without the panes
import json, math, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import numpy as np
from PIL import Image

import camera  # noqa: E402

INCH = 0.0254
COLOURS = {"paint": (176, 182, 188), "glass": (70, 78, 84), "metal": (190, 188, 184), "rubber": (40, 40, 42), "propeller": (52, 52, 54), "dark": (24, 24, 26), "lamp": (240, 236, 214), "port": (200, 40, 40), "starboard": (40, 170, 80), "cockpit": (92, 84, 76), "seal": (30, 30, 32), "lens": (150, 170, 180), "strobe": (250, 250, 255), "white": (236, 236, 232), "exhaust": (120, 92, 74), "display": (30, 60, 90), "fabric": (120, 104, 88)}


def metres(p):
	p = np.asarray(p, float)
	return np.stack([145 - p[..., 0], p[..., 1] - 90, p[..., 2]], -1) * INCH


def draw(corner, colour, project, eye, size, sun=(0.35, 0.8, 0.5)):
	"""The nearest face at each pixel, by points laid over each triangle about a pixel apart; a face seen from behind is purple."""
	w, h = size
	uv, depth = project(corner.reshape(-1, 3))
	uv, depth = uv.reshape(-1, 3, 2), depth.reshape(-1, 3)
	normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	area = np.linalg.norm(normal, axis=1)
	seen = (depth > 0.1).all(1) & (uv[:, :, 0].max(1) > 0) & (uv[:, :, 1].max(1) > 0) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h) & (area > 1e-12)
	normal = normal / np.maximum(area, 1e-12)[:, None]
	away = eye - corner.mean(1)
	facing = (away * normal).sum(1) > 0
	light = np.clip(normal @ (np.array(sun) / np.linalg.norm(sun)), 0, 1)
	head = ((away / np.linalg.norm(away, axis=1)[:, None]) * normal).sum(1).clip(0, 1)
	shade = (0.3 + 0.12 * (normal[:, 1] * 0.5 + 0.5) + 0.4 * light + 0.36 * head)[:, None] * colour
	shade[~facing] = (190, 60, 190)
	edges = np.linalg.norm(uv - np.roll(uv, 1, 1), axis=2).max(1)
	steps = np.where(seen, np.clip(np.ceil(edges * 1.35), 1, 3000), 0).astype(int)
	near, which = np.full(w * h, np.inf), np.full(w * h, -1)
	depth = np.where(facing[:, None], depth, depth * 1.0001)   # of a sheet's two faces, the one that faces the eye
	for n in np.unique(steps[steps > 0]):
		rows = np.nonzero(steps == n)[0]
		i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
		keep = i + j < n
		a, b = (i[keep] + 1 / 3) / n, (j[keep] + 1 / 3) / n
		weight = np.stack([1 - a - b, a, b], 1)
		for some in np.array_split(rows, max(1, len(rows) * len(a) // 2000000)):
			at = np.einsum("pk,tkc->tpc", weight, uv[some]).reshape(-1, 2)
			far = (1 / np.einsum("pk,tk->tp", weight, 1 / depth[some])).reshape(-1)
			x, y = np.floor(at[:, 0]).astype(int), np.floor(at[:, 1]).astype(int)
			ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
			cell, far, owner = (y * w + x)[ok], far[ok], np.repeat(some, len(a))[ok]
			closer = far < near[cell]
			cell, far, owner = cell[closer], far[closer], owner[closer]
			order = np.argsort(-far, kind="stable")   # the nearest is written last and stays
			near[cell[order]], which[cell[order]] = far[order], owner[order]
	image = np.full((w * h, 3), (196, 208, 222), float)
	hit = which >= 0
	image[hit] = shade[which[hit]]
	if PAINT:
		PAINT.update(which=which.reshape(h, w), uv=uv, depth=depth, eye=eye)
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w), near.reshape(h, w)


PAINT = {}   # with --paint: the build's soup, posed, and the brush


def painted(sun=(0.35, 0.8, 0.5)):
	"""The last picture drawn, each pixel given its paint, a sun and the sky it mirrors; the panes over what lies behind are left out."""
	import paint
	import brush as B
	which, uv, depth, eye, soup = (PAINT[k] for k in ("which", "uv", "depth", "eye", "soup"))
	h, w = which.shape
	y, x = np.nonzero(which >= 0)
	t = which[y, x]
	a, b, c = (uv[t, i] for i in range(3))
	area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
	area = np.where(np.abs(area) < 1e-9, 1e-9, area)
	u = ((x + 0.5 - a[:, 0]) * (c[:, 1] - a[:, 1]) - (y + 0.5 - a[:, 1]) * (c[:, 0] - a[:, 0])) / area
	v = ((b[:, 0] - a[:, 0]) * (y + 0.5 - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x + 0.5 - a[:, 0])) / area
	weight = np.clip(np.stack([1 - u - v, u, v], 1), 0, 1) / depth[t]
	weight /= weight.sum(1)[:, None]
	place = np.einsum("ti,tik->tk", weight, soup.places[t])
	still = np.einsum("ti,tik->tk", weight, soup.normals[t])
	now = np.einsum("ti,tik->tk", weight, PAINT["normals"][t])
	at = np.einsum("ti,tik->tk", weight, PAINT["places"][t])
	still, now = (n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None] for n in (still, now))
	away = eye - at
	far = np.linalg.norm(away, axis=1)
	away /= far[:, None]
	span = np.linalg.norm(PAINT["places"][t, 1] - PAINT["places"][t, 0], axis=1) / np.maximum(np.linalg.norm(b - a, axis=1), 1e-6)
	colour, rough, metal = np.zeros((len(t), 3), np.float32), np.zeros(len(t), np.float32), np.zeros(len(t), np.float32)
	finish = np.array(soup.paint)[t]
	for name in np.unique(finish):
		m = np.flatnonzero(finish == name)
		if name in ("paint", "white", "propeller"):
			colour[m], rough[m], metal[m], _ = PAINT["brush"](None, None, t[m], place[m], still[m], None, np.clip(span[m], 0.001, 0.02))
		else:
			colour[m], rough[m], metal[m] = paint.PLAIN[name]
	sun = np.array(sun) / np.linalg.norm(sun)

	def sky(d, blur):
		up = d[:, 1]
		s = np.clip(0.5 + up / np.maximum(blur * 2, 0.06), 0, 1)[:, None]
		high = np.array([0.55, 0.68, 0.9]) + (np.array([0.22, 0.38, 0.75]) - np.array([0.55, 0.68, 0.9])) * np.clip(up, 0, 1)[:, None]
		return np.array([0.24, 0.23, 0.21]) * (1 - s) + high * s
	facing = np.clip((now * away).sum(1), 0.02, 1)
	mirror = 2 * facing[:, None] * now - away
	base = 0.04 + (colour - 0.04) * metal[:, None]
	shine = base + (np.maximum(1 - rough[:, None], base) - base) * (1 - facing[:, None]) ** 5
	lobe = np.clip(mirror @ sun, 0, 1) ** (2 / np.maximum(rough, 0.05) ** 4) * 0.3 / np.maximum(rough, 0.05) ** 2
	light = colour * (1 - metal[:, None]) * (1.9 * np.clip(now @ sun, 0, 1)[:, None] + 0.75 * sky(now, 1.0)) + shine * (sky(mirror, rough) * 0.95 + lobe[:, None])
	image = np.tile(np.array([0.52, 0.6, 0.72]), (h, w, 1))
	image[y, x] = light * 0.85
	return Image.fromarray((B.encoded(image) * 255).astype(np.uint8))


def through(soup, photo, box, width):
	"""The photo with the shape's edges drawn on it, beside the shape."""
	files = {e["id"]: e["file"] for e in json.loads((HERE / "references.json").read_text())["references"] if e.get("file")}
	image = Image.open(HERE / "references" / files[photo]).convert("RGB")
	c = json.loads((HERE / "photos.json").read_text())["cameras"][photo]
	seen, middle = np.array(c["camera"]), c["centre"]
	x0, y0, x1, y1 = box or (0, 0, *image.size)
	scale = width / (x1 - x0)
	size = (width, round((y1 - y0) * scale))

	def project(p):
		uv, deep = camera.project(seen, p, middle)
		return (uv - [x0, y0]) * scale, deep

	picture, hit, near = draw(*soup, project, camera.eye(seen), size)
	if PAINT:
		picture = painted()
	beside = image.crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS)
	near = np.where(np.isfinite(near), near, near[np.isfinite(near)].max() + 5)
	edge = np.zeros_like(hit)
	if not PAINT:
		edge[1:] |= np.abs(np.diff(near, axis=0)) > 0.1
		edge[:, 1:] |= np.abs(np.diff(near, axis=1)) > 0.1
	mixed = np.array(beside)
	mixed[edge] = (255, 40, 40)
	both = Image.new("RGB", (2 * width + 6, size[1]))
	both.paste(Image.fromarray(mixed), (0, 0))
	both.paste(picture, (width + 6, 0))
	return both


def around(soup, numbers, width):
	azimuth, elevation, away, *target = numbers[:6]
	a, e, target = math.radians(azimuth), math.radians(elevation), metres(target)
	eye = target + away * INCH * np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
	look = (target - eye) / np.linalg.norm(target - eye)
	right = np.cross(look, [0, 1, 0]) if abs(look[1]) < 0.999 else np.array([0, 0, 1.0])
	right /= np.linalg.norm(right)
	up = np.cross(right, look)
	focal, size = width * (numbers[6] if len(numbers) > 6 else 85) / 36, (width, width * 5 // 8)

	def project(p):
		d = p - eye
		deep = d @ look
		return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], 1), deep

	picture = draw(*soup, project, eye, size)[0]
	return painted() if PAINT else picture


def gathered(build, variant, folder):
	"""The build's shape, kept in a folder between pictures while nothing that makes it changes."""
	made = lambda: build.gather(variant)
	if not folder:
		return made()
	import pickle
	import sheets
	facts = {k: v for k, v in json.loads((HERE / "facts.json").read_text()).items() if k not in ("livery", "lines")}
	key = sheets.digest(*((HERE / f).read_bytes() for f in ("airframe.py", "exterior.py", "build.py")), (HERE.parent / "sheets.py").read_bytes(), facts, variant)
	file = Path(folder) / f"shape-{variant}.pickle"
	if file.exists():
		was, kept = pickle.loads(file.read_bytes())
		if was == key:
			return kept
	kept = made()
	file.parent.mkdir(parents=True, exist_ok=True)
	file.with_suffix(f".{os.getpid()}").write_bytes(pickle.dumps((key, kept)))
	file.with_suffix(f".{os.getpid()}").replace(file)
	return kept


def main():
	args, options, words = [], {}, iter(sys.argv[1:])
	for a in words:
		if a.startswith("--"):
			options[a[2:]] = next(words)
		else:
			args.append(a)
	import exterior
	pose = {k: float(v) for k, v in (one.split("=") for one in options.get("pose", "").split(",") if one)}
	corners, colours, plain = [], [], options.get("paint") is None
	if not plain:
		sys.path.append(str(HERE.parent))
		import build, paint
		variant = options.get("variant", "sr22t")
		m, own = gathered(build, variant, options.get("cache"))
		turned, node = exterior.posed(m, pose), np.array(own.node)
		places, normals = own.places.copy(), own.normals.copy()
		for name, matrix in turned.items():
			k = node == name
			places[k], normals[k] = places[k] @ matrix[:3, :3].T + matrix[:3, 3], normals[k] @ matrix[:3, :3].T
		if options.get("clear"):   # without the panes, to see what is behind them
			places[np.isin(own.paint, ("glass", "lens"))] = 0
		PAINT.update(soup=own, places=places, normals=normals, brush=paint.brush(own, variant))
	for name, finish, triangles in exterior.soup(pose, options.get("variant", "sr22t")) if plain else []:
		if "only" in options and not name.startswith(tuple(options["only"].split(","))):
			continue
		if "without" in options and name.startswith(tuple(options["without"].split(","))):
			continue
		corners.append(triangles)
		colours.append(np.tile(np.array(COLOURS.get(finish, (200, 120, 60)), float), (len(triangles), 1)))
	soup = (np.concatenate(corners), np.concatenate(colours)) if plain else (PAINT["places"], np.full((len(PAINT["places"]), 3), 128.0))
	width, views = int(options.get("width", 900)), []
	for view in args[1:]:
		name, _, box = view.partition(":")
		views.append(around(soup, [float(v) for v in name.split(",")], width) if name.count(",") >= 5 else through(soup, name, [float(v) for v in box.split(",")] if box else None, width))
	sheet = Image.new("RGB", (max(v.width for v in views), sum(v.height + 4 for v in views)), "white")
	y = 0
	for v in views:
		sheet.paste(v, (0, y))
		y += v.height + 4
	sheet.save(args[0], quality=90)
	print(len(soup[0]), "triangles")


if __name__ == "__main__":
	main()
