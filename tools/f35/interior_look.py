# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the cockpit (interior.py) shaded and lettered, without Blender: from the pilot's eye, or through a solved cockpit photo with the
# shape's edges laid over the photo beside it.
#
# usage: python3 -B interior_look.py OUT.jpg [VIEW ...] [--width W] [--drive NAME=VALUE,...] [--gain G] [--without REGION,...]
#   VIEW: YAW,PITCH,LENS[,aft,port,up] (degrees right and up of ahead, the lens in mm, the eye moved by inches), or PHOTO[:x0,y0,x1,y1] in its pixels
#   --without: leaves out regions that stand between a photo's camera and what it is to be compared with (seat, canopy, stick, ...)
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw

import interior
import look
from solids import turning

SOLVED = os.path.join(HERE, "references", "research", "cockpit-2026-12-23")
PLAIN = {"screen": [0.004, 0.005, 0.007], "lens": [0.16, 0.16, 0.15], "glassy": [0.01, 0.01, 0.012]}
encoded = lambda c: np.where(np.asarray(c) < 0.0031, 12.92 * np.asarray(c), 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - 0.055)
GLYPHS = json.load(open(os.path.join(HERE, "..", "..", "web", "src", "assets", "ms33558.json")))


def poses(m, drives):
	# {joint: its matrix} with drives {name: value}, a control not named at its rest
	out = {}

	def matrix(name):
		if name in (None, "fixed"):
			return np.eye(4)
		if name in out:
			return out[name]
		j = m.joints[name]
		value = drives.get(j["drive"].removeprefix("cockpit."), j["how"].get("rest", 0))
		amount, own = np.interp(value, *np.array(j["keys"], float).T), np.eye(4)
		if j["motion"] == "slide":
			own[:3, 3] = j["axis"] * amount
		else:
			own[:3, :3] = turning(j["axis"], amount)
			own[:3, 3] = j["place"] - own[:3, :3] @ j["place"]
		out[name] = matrix(j["parent"]) @ own
		return out[name]
	return {n: matrix(n) for n in ["fixed", *m.joints]}


def photographed(name):
	k = json.load(open(os.path.join(SOLVED, "cameras.json")))["cameras"][name]
	g = json.load(open(os.path.join(SOLVED, "register.json")))
	c, s = np.cos(g["lean"]), np.sin(g["lean"])
	R, e, middle = np.array(k["turn"]), np.array(k["eye"]), np.array(k["middle"])

	def project(q):
		a, b = g["s"] - q[..., 0], q[..., 2] - g["z"]
		p = (np.stack([a * c - b * s, q[..., 1], a * s + b * c], -1) - e) @ R.T
		return middle + k["focal"] * np.stack([p[..., 0], -p[..., 1]], -1) / p[..., 2:], p[..., 2]
	eye = np.array([g["s"] - (e[0] * c + e[2] * s), e[1], g["z"] - e[0] * s + e[2] * c])
	return project, eye


def seated(view, width):
	yaw, pitch, lens, *off = (float(v) for v in view.split(","))
	eye = np.array(interior.F["eye"]["at"]) + (off or [0, 0, 0])
	a, b = np.radians(yaw), np.radians(pitch)
	ahead = np.array([-np.cos(a) * np.cos(b), -np.sin(a) * np.cos(b), np.sin(b)])
	right = np.array([np.sin(a), -np.cos(a), 0])
	up = np.cross(ahead, right)
	up = up if up[2] > 0 or abs(pitch) > 80 else -up
	focal, size = width * lens / 36, (width, width * 3 // 4)

	def project(p):
		d = p - eye
		deep = d @ ahead
		return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], -1), deep
	return project, eye, size


def lettered(picture, m, matrix, project, eye, scale, near):
	draw = ImageDraw.Draw(picture)
	for l in m.legends:
		M = matrix[l["joint"] or "fixed"]
		put = lambda p: p @ M[:3, :3].T + M[:3, 3]
		high = l["height"]
		lines = []
		if l["text"]:
			pen = 0.0
			for c in l["text"].upper():
				g = GLYPHS["glyphs"].get(c)
				lines += [[(pen + x, y - 0.5) for x, y in s] for s in g["strokes"]] if g else []
				pen += (g["width"] if g else 0.5) + 0.24
			lines = [[(x - (pen - 0.24) / 2, y) for x, y in s] for s in lines]
		else:
			lines = [s.tolist() if hasattr(s, "tolist") else s for s in l["strokes"]]
		normal = M[:3, :3] @ np.cross(l["up"], l["right"])
		if normal @ (eye - put(l["at"])) < 0:
			continue
		for s in lines:
			q = put(l["at"] + high * (np.array(s, float) @ np.stack([l["right"], l["up"]])))
			uv, deep = project(q)
			if (deep < 1).any():
				continue
			x, y = (uv[0]).astype(int)
			if not (0 <= x < picture.width and 0 <= y < picture.height) or near[y, x] < deep[0] - 0.25:
				continue
			draw.line([tuple(p) for p in uv], fill=(16, 16, 16) if l.get("group") == "stencil" else (214, 220, 214), width=max(1, round(high * 0.13 * scale / deep.mean())))


def main():
	words, args, width, gain, drives, without = iter(sys.argv[1:]), [], 1200, 1.7, {}, ()
	for a in words:
		if a == "--width":
			width = int(next(words))
		elif a == "--gain":
			gain = float(next(words))
		elif a == "--without":        # regions to leave out: what stands between a photo's camera and the panels
			without = tuple(next(words).split(","))
		elif a == "--drive":
			drives = {k: float(v) for k, v in (w.split("=") for w in next(words).split(","))}
		else:
			args.append(a)
	m = interior.assemble()
	finishes = {**{k: v[0] for k, v in interior.F["finishes"].items() if k != "about"}, **PLAIN}
	matrix = poses(m, drives)
	corners, colours = [], []
	for node, items in m.nodes.items():
		M = matrix[node]
		for (t, finish), region in zip(items, m.regions[node]):
			if region in without:
				continue
			corners.append(t @ M[:3, :3].T + M[:3, 3])
			colours.append(np.tile(encoded(np.minimum(np.array(finishes[finish]) * gain, 1)) * 255, (len(t), 1)))
	corner, colour = np.concatenate(corners), np.concatenate(colours)
	for k, view in enumerate(args[1:]):
		photo, _, box = view.partition(":")
		beside = None
		if photo[0].isalpha():
			whole, eye = photographed(photo)
			picture = Image.open(os.path.join(HERE, "references", "photos", f"dc-{photo}.jpg")).convert("RGB")
			x0, y0, x1, y1 = (float(v) for v in box.split(",")) if box else (0, 0, *picture.size)
			scale = width / (x1 - x0)
			size = width, round((y1 - y0) * scale)
			project = lambda p: ((whole(p)[0] - [x0, y0]) * scale, whole(p)[1])
			beside = np.asarray(picture.crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS), float)
			focal = json.load(open(os.path.join(SOLVED, "cameras.json")))["cameras"][photo]["focal"] * scale
		else:
			project, eye, size = seated(view, width)
			focal = width * float(view.split(",")[2]) / 36
		drawn, hit = look.draw(corner, colour, project, eye, size, sun=(0.3, 0.3, 0.9))
		near = np.full(size[::-1], np.inf)
		uv, deep = project(corner.mean(1))        # a coarse depth, to hide lettering behind things
		near = depths(corner, project, size)
		if beside is not None:
			low, high = np.percentile(beside, (1, 99))
			beside = np.clip((beside - low) / (high - low), 0, 1) ** 0.6 * 255
			tone, fold = np.asarray(drawn.convert("L"), float), np.zeros(hit.shape, bool)
			fold[1:] |= np.abs(np.diff(tone, axis=0)) > 14
			fold[:, 1:] |= np.abs(np.diff(tone, axis=1)) > 14
			beside[fold] = (255, 210, 40)
			lettered(drawn, m, matrix, project, eye, focal, near)
			both = Image.new("RGB", (2 * width + 6, size[1]))
			both.paste(Image.fromarray(beside.astype(np.uint8)), (0, 0))
			both.paste(drawn, (width + 6, 0))
			drawn = both
		else:
			lettered(drawn, m, matrix, project, eye, focal, near)
		name, ending = os.path.splitext(args[0])
		drawn.save(args[0] if len(args) == 2 else f"{name}{k}{ending}", quality=91)


def depths(corner, project, size):
	# The nearest depth at each pixel, by the corners' faces sampled coarsely
	w, h = size
	near = np.full(w * h, np.inf)
	uv, deep = project(corner.reshape(-1, 3))
	uv, deep = uv.reshape(-1, 3, 2), deep.reshape(-1, 3)
	keep = (deep > 1).all(1) & (uv.max(1) > 0).all(1) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h)
	uv, deep = uv[keep], deep[keep]
	n = np.clip(np.ceil(np.linalg.norm(uv - np.roll(uv, 1, 1), axis=2).max(1)), 1, 2500).astype(int)
	for c in np.unique(n):
		rows = np.flatnonzero(n == c)
		i, j = np.meshgrid(np.arange(c), np.arange(c), indexing="ij")
		on = i + j < c
		a, b = (i[on] + 1 / 3) / c, (j[on] + 1 / 3) / c
		weight = np.stack([1 - a - b, a, b], 1)
		for some in np.array_split(rows, max(1, len(rows) * len(a) // 2000000)):
			at = np.einsum("pk,tkc->tpc", weight, uv[some]).reshape(-1, 2)
			far = (1 / np.einsum("pk,tk->tp", weight, 1 / deep[some])).reshape(-1)
			x, y = np.floor(at[:, 0]).astype(int), np.floor(at[:, 1]).astype(int)
			ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
			np.minimum.at(near, (y * w + x)[ok], far[ok])
	return near.reshape(h, w)


if __name__ == "__main__":
	main()
