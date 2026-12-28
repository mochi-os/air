# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the shape shaded, without Blender, in a second or two: through a solved photo's camera with the photo beside
# it, or from a place round the jet. For looking at a shape while it is made.
#
# usage: python3 -B look.py OUT.jpg VIEW [VIEW ...] [--width W] [--nodes a,b] [--without a,b] [--parts yes [--pose drive=value,...]]
#   --parts draws exterior.py's parts, posed, in place of airframe.py's bare surfaces
#   --paint yes wears them in the painter's colours, a pixel at a time, lit by --sun x,y,z (engine axes) and a sky
#   VIEW is PHOTO[:x0,y0,x1,y1], the box in the photo's pixels, its edges drawn over the photo in red;
#   or AZIMUTH,ELEVATION,DISTANCE,FS,WL,BL[,LENS]: degrees round from the nose to starboard, up, and inches
import json, math, os, sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import numpy as np
from PIL import Image

import camera, solve  # noqa: E402

COLOURS = {"skin": (150, 156, 160), "glass": (96, 90, 74), "windscreen": (96, 90, 74), "frame": (52, 53, 55), "wing": (160, 164, 168), "metal": (120, 114, 108), "dark": (40, 40, 42), 
	"paint": (150, 156, 160), "radome": (128, 132, 134), "seal": (44, 44, 46), "black": (40, 40, 42), "tail": (240, 240, 236), "flash": (240, 240, 236), "starboard": (40, 170, 90), "port": (190, 40, 36), "bare": (170, 160, 146), "gap": (70, 72, 74), "burnt": (112, 104, 98), "spinner": (176, 180, 184), "fan": (74, 74, 80), "gun": (96, 96, 98), "hose": (196, 196, 190), "red": (150, 30, 30), "copper": (150, 84, 52), "slipway": (128, 118, 108), "olive": (110, 108, 84), "lights": (226, 214, 150), "lens": (60, 62, 66), "lamp": (225, 225, 214), "nozzle": (86, 82, 78), "cockpit": (60, 62, 64), "white": (226, 226, 222), "tyre": (42, 42, 42), "steel": (150, 150, 152), "chrome": (200, 200, 204), "duct": (214, 212, 204),
	"gear": (222, 224, 222), "bay": (204, 206, 198), "oleo": (190, 194, 200), "wheel": (216, 218, 216), "brake": (88, 86, 84), "plate": (30, 30, 32), "launcher": (176, 180, 182), "rail": (92, 94, 96), "tank": (158, 162, 164), "tip": (60, 62, 66), "pod": (166, 170, 172), "window": (40, 60, 104), "cable": (36, 36, 38), "pipe": (120, 122, 118), "bronze": (150, 116, 62), "lamp": (244, 244, 232)}

SHEER = {"glass": 0.3, "windscreen": 0.3, "combiner": 0.18}     # how much of each the picture shows


def display(linear):
	return tuple(round(255 * min(1, max(0, v)) ** (1 / 2.2)) for v in linear[:3])


def frame(points):
	"""[FS, WL, BL] in inches to the engine's axes in metres."""
	p = np.asarray(points, float)
	return np.stack([solve.ORIGIN[0] - p[..., 0], p[..., 1] - solve.ORIGIN[1], p[..., 2]], -1) * solve.INCH


def triangles(grid, mirror=True):
	"""A grid of points (rows, columns, 3) as triangles wound outward, with its port half."""
	g = frame(grid)
	a, b, c, d = g[:-1, :-1], g[1:, :-1], g[1:, 1:], g[:-1, 1:]
	t = np.concatenate([np.stack([a, c, b], -2).reshape(-1, 3, 3), np.stack([a, d, c], -2).reshape(-1, 3, 3)])
	return np.concatenate([t, (t * [1, 1, -1])[:, ::-1]]) if mirror else t


def draw(corner, colour, project, eye, size, sun=(0.35, 0.8, 0.5), faces=False):
	"""The nearest face at each pixel, by points laid over each triangle about a pixel apart; a face seen from behind is purple."""
	w, h = size
	uv, depth = project(corner.reshape(-1, 3))
	uv, depth = uv.reshape(-1, 3, 2), depth.reshape(-1, 3)
	normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
	area = np.linalg.norm(normal, axis=1)
	seen = (depth > 0.1).all(1) & (uv.max(1) > 0).all(1) & (uv[:, :, 0].min(1) < w) & (uv[:, :, 1].min(1) < h) & (area > 1e-12)
	normal = normal / np.maximum(area, 1e-12)[:, None]
	away = eye - corner.mean(1)
	facing = (away * normal).sum(1) > 0
	light = np.clip(normal @ (np.array(sun) / np.linalg.norm(sun)), 0, 1)
	head = ((away / np.linalg.norm(away, axis=1)[:, None]) * normal).sum(1).clip(0, 1)
	shade = (0.22 + 0.14 * (normal[:, 1] * 0.5 + 0.5) + 0.4 * light + 0.36 * head)[:, None] * colour
	shade[~facing] = (190, 60, 190)
	# samples along each triangle's longest edge, and across from it to the corner opposite
	side = np.linalg.norm(np.roll(uv, -2, 1) - np.roll(uv, -1, 1), axis=2)  # opposite each corner
	apex, rows = side.argmax(1), np.arange(len(uv))
	long, (u, v) = side[rows, apex], (uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0])
	high = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / np.maximum(long, 1e-9)
	sizes = np.unique(np.round(1.19 ** np.arange(49)).astype(int))  # a few numbers of them, each rounded up to the next
	along, across = (np.minimum(np.searchsorted(sizes, np.ceil(e * 1.35)), len(sizes) - 1) for e in (long, high))
	kind = np.where(seen, apex + 3 * (along + 64 * across), -1)
	near, which = np.full(w * h, np.inf), np.full(w * h, -1)
	order = np.argsort(kind, kind="stable")
	kinds, starts = np.unique(kind[order], return_index=True)
	for k, rows in zip(kinds, np.split(order, starts[1:])):
		if k < 0:
			continue
		n, m = sizes[k // 3 % 64], sizes[k // 3 // 64]
		s, t = (g.ravel() for g in np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(m) + 0.5) / m, indexing="ij"))
		weight = np.empty((n * m, 3))
		weight[:, k % 3], weight[:, (k % 3 + 1) % 3], weight[:, (k % 3 + 2) % 3] = t, (1 - t) * (1 - s), (1 - t) * s
		a = s
		for some in np.array_split(rows, max(1, len(rows) * len(a) // 2000000)):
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
	if faces:
		return which.reshape(h, w), near.reshape(h, w)
	image = np.full((w * h, 3), (196, 208, 222), float)
	hit = which >= 0
	image[hit] = shade[which[hit]]
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w), near.reshape(h, w)


def seeing(nodes, project, eye, size):
	"""draw(), with what stands behind the glass showing through it."""
	clear = {k: v for k, v in nodes.items() if v[1] in SHEER}
	picture, hit, near = draw(*soup({k: v for k, v in nodes.items() if k not in clear}), project, eye, size)
	out = np.array(picture, float)
	for finish, solid in SHEER.items():
		some = {k: v for k, v in clear.items() if v[1] == finish}
		if some:
			corner, colour = soup(some)
			middle = corner.mean(1)
			facing = ((eye - middle) * np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])).sum(1) > 0
			if not facing.any():
				continue
			over, cover, far = draw(corner[facing], colour[facing], project, eye, size)
			mix = cover & (far < near)
			out[mix] += (np.array(over, float)[mix] - out[mix]) * solid
			if finish == "glass":
				near, hit = np.where(mix & ~hit, far, near), hit | cover
	return Image.fromarray(out.astype(np.uint8)), hit, near


class Painted:
	"""The parts with what the painter needs of each triangle: where it stands at rest, its finish and its island."""

	def __init__(self, pose, sun, keep=lambda node: True):
		import build, exterior, paint, rig
		m = exterior.assemble()
		rested, joints = rig.rest(m.parts, m.joints)
		drives = {k: float(v) for k, v in (one.split("=") for one in pose.split(",") if one)}
		self.names, self.islands, here, rest, finish, island, laid = sorted(build.FINISHES), [], [], [], [], [], {}
		for node, v in rig.posed(rested, joints, drives).items():
			part = m.parts[node]
			if not part.faces or not keep(node):
				continue
			rows, f, k = [], [], []
			for face, one, which in zip(part.faces, part.finishes, part.islands):
				for i in range(1, len(face) - 1):
					rows.append((face[0], face[i], face[i + 1]))
					f.append(self.names.index(one))
					k.append(laid.setdefault(which, len(laid)))
			here.append(np.asarray(v, float)[np.array(rows)][..., [0, 2, 1]])
			rest.append(np.asarray(rested[node], float)[np.array(rows)])
			finish += f
			island += k
		self.corner = frame(np.concatenate(here).reshape(-1, 3)).reshape(-1, 3, 3)
		self.rest = build.blender(np.concatenate(rest).reshape(-1, 3)).reshape(-1, 3, 3)
		self.finish, self.island, self.islands = np.array(finish), np.array(island), list(laid)
		self.painter, self.sun = paint.Paint(build.ORIGIN, build.FINISHES), np.array(sun, float) / np.linalg.norm(sun)
		self.sheer = np.isin(self.finish, [self.names.index(n) for n in SHEER])

	def picture(self, project, eye, size, fine=2):
		big = (size[0] * fine, size[1] * fine)
		wide = lambda p: (lambda uv, deep: (uv * fine, deep))(*project(p))
		out, blank = np.full((big[0] * big[1], 3), (0.42, 0.55, 0.78)), np.full((len(self.corner), 3), 200.0)
		solid = np.nonzero(~self.sheer)[0]
		which, near = draw(self.corner[solid], blank[solid], wide, eye, big, faces=True)
		hit = np.nonzero(which.ravel() >= 0)[0]
		if len(hit):
			out[hit] = self.lit(solid[which.ravel()[hit]], hit, wide, eye, big)
		for k, name in enumerate(self.names):
			some = np.nonzero(self.finish == k)[0] if name in SHEER else []
			if len(some):
				middle = self.corner[some].mean(1)
				some = some[((eye - middle) * np.cross(self.corner[some, 1] - self.corner[some, 0], self.corner[some, 2] - self.corner[some, 0])).sum(1) > 0]
			if len(some):
				over, far = draw(self.corner[some], blank[some], wide, eye, big, faces=True)
				at = np.nonzero((over.ravel() >= 0) & (far.ravel() < near.ravel()))[0]
				if len(at):
					out[at] += (self.lit(some[over.ravel()[at]], at, wide, eye, big) - out[at]) * SHEER[name]
		small = out.reshape(size[1], fine, size[0], fine, 3).mean((1, 3))
		return Image.fromarray(np.clip(255 * np.clip(small, 0, 1) ** (1 / 2.2), 0, 255).astype(np.uint8)), near.reshape(big[1], big[0])[::fine, ::fine]

	def lit(self, face, cell, project, eye, size):
		"""Each pixel's light, from its face, by where in it the pixel's middle falls."""
		uv, deep = project(self.corner[face].reshape(-1, 3))
		uv, deep = uv.reshape(-1, 3, 2), deep.reshape(-1, 3)
		at = np.stack([cell % size[0] + 0.5, cell // size[0] + 0.5], -1)
		cross = lambda a, b: a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
		whole = cross(uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0])
		b = cross(at - uv[:, 0], uv[:, 2] - uv[:, 0]) / np.where(np.abs(whole) < 1e-9, 1e-9, whole)
		c = cross(uv[:, 1] - uv[:, 0], at - uv[:, 0]) / np.where(np.abs(whole) < 1e-9, 1e-9, whole)
		w = np.clip(np.stack([1 - b - c, b, c], -1), 0, 1) / deep
		w /= w.sum(1, keepdims=True)
		where, place = np.einsum("nk,nkc->nc", w, self.rest[face]), np.einsum("nk,nkc->nc", w, self.corner[face])
		facing = np.cross(self.rest[face, 1] - self.rest[face, 0], self.rest[face, 2] - self.rest[face, 0])
		texel = 1000 * float(np.median(deep.mean(1))) / float(np.median(np.linalg.norm(project(place + [0, 0.01, 0])[0] - project(place)[0], axis=1) / 0.01 * deep.mean(1)) + 1e-9)
		colour, surface = np.empty((len(face), 3)), np.empty((len(face), 2))
		for a in range(0, len(face), 1 << 20):
			k = slice(a, a + (1 << 20))
			colour[k], surface[k] = self.painter(where[k], self.finish[face[k]], self.names, self.island[face[k]], self.islands, texel, "all", facing[k])
		n = np.cross(self.corner[face, 1] - self.corner[face, 0], self.corner[face, 2] - self.corner[face, 0])
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
		view = eye - place
		view /= np.linalg.norm(view, axis=1, keepdims=True)
		half = view + self.sun
		half /= np.linalg.norm(half, axis=1, keepdims=True)
		sky = (0.30 + 0.34 * (n[:, 1] * 0.5 + 0.5))[:, None] * np.array([0.82, 0.95, 1.22]) + np.clip(-n[:, 1], 0, 1)[:, None] * np.array([0.16, 0.14, 0.11])
		sun = (np.clip(n @ self.sun, 0, 1) * 1.75)[:, None] * np.array([1.08, 1.0, 0.86])
		tight = 2 / np.clip(surface[:, 0], 0.08, 1) ** 4
		gloss = np.clip((n * half).sum(1), 0, 1) ** tight * (tight + 8) / 25 * 0.04 * (n @ self.sun > 0)
		out = colour * (sky + sun) + gloss[:, None] * 1.6 + 0.03 * (1 - np.clip((n * view).sum(1), 0, 1))[:, None] ** 3
		out[(n * view).sum(1) < 0] = (0.5, 0.03, 0.5)
		return out


def soup(nodes):
	return np.concatenate([t for t, _ in nodes.values()]), np.concatenate([np.tile(np.array(COLOURS.get(c, (200, 120, 60)), float), (len(t), 1)) for t, c in nodes.values()])


def through(nodes, photo, box, width):
	"""The photo with the shape's edges drawn on it, beside the shape."""
	import match
	photo = match.named(photo)
	image = Image.open(match.REFERENCES / match.FILES[photo]).convert("RGB")
	seen, middle = match.CAMERAS[photo]
	x0, y0, x1, y1 = box or (0, 0, *image.size)
	scale = width / (x1 - x0)
	size = (width, round((y1 - y0) * scale))

	def project(p):
		uv, deep = camera.project(seen, p, middle)
		return (uv - [x0, y0]) * scale, deep

	if isinstance(nodes, Painted):
		picture, near = nodes.picture(project, camera.eye(seen), size)
		hit = np.isfinite(near)
	else:
		picture, hit, near = seeing(nodes, project, camera.eye(seen), size)
	beside = image.crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS)
	near = np.where(np.isfinite(near), near, near[np.isfinite(near)].max() + 5)
	edge = np.zeros_like(hit)
	jump = 0.12
	edge[1:] |= np.abs(np.diff(near, axis=0)) > jump
	edge[:, 1:] |= np.abs(np.diff(near, axis=1)) > jump
	mixed = np.array(beside)
	mixed[edge] = (255, 40, 40)
	both = Image.new("RGB", (2 * width + 6, size[1]))
	both.paste(Image.fromarray(mixed), (0, 0))
	both.paste(picture, (width + 6, 0))
	return both


def around(nodes, numbers, width):
	azimuth, elevation, away, *target = numbers[:6]
	a, e, target = math.radians(azimuth), math.radians(elevation), frame(target)
	eye = target + away * solve.INCH * np.array([math.cos(a) * math.cos(e), math.sin(e), math.sin(a) * math.cos(e)])
	look = (target - eye) / np.linalg.norm(target - eye)
	right = np.cross(look, [0, 1, 0]) if abs(look[1]) < 0.999 else np.array([0, 0, 1.0])
	right /= np.linalg.norm(right)
	up = np.cross(right, look)
	focal, size = width * (numbers[6] if len(numbers) > 6 else 85) / 36, (width, width * 5 // 8)

	def project(p):
		d = p - eye
		deep = d @ look
		return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], 1), deep

	return nodes.picture(project, eye, size)[0] if isinstance(nodes, Painted) else seeing(nodes, project, eye, size)[0]


def built(pose):
	"""The parts of exterior.py, posed: `drive=value,...`, by node and finish."""
	import cabin, crew, exterior, rig
	COLOURS.update({k: display(v[0]) for k, v in (cabin.FINISHES | crew.FINISHES).items()})
	m = exterior.assemble()
	rested, joints = rig.rest(m.parts, m.joints)
	drives = {k: float(v) for k, v in (one.split("=") for one in pose.split(",") if one)}
	out = {}
	for node, v in rig.posed(rested, joints, drives).items():
		part, some = m.parts[node], {}
		for f, finish in zip(part.faces, part.finishes):
			some.setdefault(finish, []).extend((f[0], f[i], f[i + 1]) for i in range(1, len(f) - 1))
		for finish, those in some.items():
			out[f"{node}/{finish}"] = frame(np.asarray(v)[np.array(those)].reshape(-1, 3)[:, [0, 2, 1]]).reshape(-1, 3, 3), finish
	return out


def main():
	args, options, words = [], {}, iter(sys.argv[1:])
	for a in words:
		if a.startswith("--"):
			options[a[2:]] = next(words)
		else:
			args.append(a)
	listed = lambda name: tuple(options[name].split(","))
	if "paint" in options:
		nodes = Painted(options.get("pose", ""), [float(v) for v in options.get("sun", "0.35,0.8,0.5").split(",")], lambda n: ("nodes" not in options or n.startswith(listed("nodes"))) and ("without" not in options or not n.startswith(listed("without"))))
	elif "parts" in options:
		nodes = built(options.get("pose", ""))
	else:
		import airframe
		nodes = airframe.shapes(triangles)
	if "nodes" in options and "paint" not in options:
		nodes = {k: v for k, v in nodes.items() if k.startswith(tuple(options["nodes"].split(",")))}
	if "without" in options and "paint" not in options:
		nodes = {k: v for k, v in nodes.items() if not k.startswith(tuple(options["without"].split(",")))}
	width, views = int(options.get("width", 900)), []
	for view in args[1:]:
		name, _, box = view.partition(":")
		if name.count(",") >= 5:
			views.append(around(nodes, [float(v) for v in name.split(",")], width))
		else:
			views.append(through(nodes, name, [float(v) for v in box.split(",")] if box else None, width))
	sheet = Image.new("RGB", (max(v.width for v in views), sum(v.height + 4 for v in views)), "white")
	y = 0
	for v in views:
		sheet.paste(v, (0, y))
		y += v.height + 4
	sheet.save(args[0], quality=90)


if __name__ == "__main__":
	main()
