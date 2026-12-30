# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the shape shaded, without Blender: through a solved photo's camera with the photo and the shape's edges over it
# beside it, or from a place given round the jet. Seconds a picture, for looking at a shape while it is made.
#
# usage: python3 -B look.py OUT.jpg PHOTO|AZIMUTH,ELEVATION,DISTANCE,s,y,z[,LENS] [x0 y0 x1 y1] [--width W] [--sun] [--pose NODE=DEGREES,...]
#   the box is in the photo's pixels, distances in inches; azimuth 0 looks from ahead, 90 from port
import hashlib
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw

import airframe
import paint
import parts

Image.MAX_IMAGE_PIXELS = 100_000_000
SOLVED = os.path.join(HERE, "references", "research", *{"f35a": ("solve-2026-12-22", "all.json"), "f35c": ("solve-c-2026-12-23", "sixth.json"), "f35b": ("solve-b-2026-12-23", "fifth.json")}[airframe.JET])
COLOURS = {"fan": (44, 44, 48), "titanium": (165, 160, 152), "pipe": (130, 124, 116), "panel": (190, 190, 186), "skin": (150, 155, 160), "pod": (150, 155, 160), "sensor": (96, 78, 40), "radome": (138, 142, 146), "canopy": (74, 66, 54), "dark": (24, 24, 26), "nozzle": (96, 92, 90), "burner": (60, 56, 52), "duct": (92, 95, 98), "steel": (112, 110, 106), "reflector": (140, 145, 149), "placard": (205, 205, 200), "ceramic": (190, 184, 170), "lining": (120, 124, 128), "red": (190, 24, 22), "coat": (150, 155, 158), "store": (158, 162, 166), "white": (214, 214, 210), "rubber": (44, 44, 46), "hose": (30, 30, 32), "chrome": (176, 180, 186), "glass": (150, 170, 180), "interior": (40, 41, 43), "cord": (120, 108, 92), "cushion": (62, 66, 52), "suit": (92, 94, 74), "vest": (70, 74, 56), "helmet": (34, 35, 37), "visor": (22, 20, 18), "display": (12, 16, 22)}
GROUND = {"gear.main": 1, "gear.nose": 1, "gear.doors": 1, "oleo.left": parts.gear.M["layout"]["extension"] * 0.0254, "oleo.right": parts.gear.M["layout"]["extension"] * 0.0254, "oleo.nose": parts.gear.N["extension"] * 0.0254}


def made():
	# The jet's nodes, kept between runs while the scripts and facts stay the same; each jet's last alone, 40 MB
	key = hashlib.sha256(b"".join(open(os.path.join(HERE, n), "rb").read() for n in sorted(os.listdir(HERE)) if n.endswith(".py") and n not in ("look.py", "fit.py", "build.py") or n in ("facts.json", airframe.JET + ".json"))).hexdigest()[:20]
	folder = os.path.join(HERE, "references", "drafts", "cache")
	path = os.path.join(folder, f"{airframe.JET}-{key}.npz")
	if os.path.exists(path):
		with np.load(path) as f:
			out = {}
			for name in f.files:
				node, _, finish = name.split("/")
				out.setdefault(node, []).append((f[name], finish))
			return out
	out = parts.nodes()
	os.makedirs(folder, exist_ok=True)
	np.savez(path + ".part.npz", **{f"{node}/{i}/{finish}": t for node, items in out.items() for i, (t, finish) in enumerate(items)})
	os.replace(path + ".part.npz", path)
	for name in os.listdir(folder):
		if name.startswith(airframe.JET + "-") and ".part." not in name and name != os.path.basename(path):
			os.remove(os.path.join(folder, name))
	return out


def drawn(drives=None):
	# The jet's nodes, those left out that a `show` joint hides
	rig = parts.rig()
	return {n: items for n, items in made().items() if rig.joints.get(n, {}).get("motion") != "show" or (drives or {}).get(rig.joints[n]["drive"])}


def tint(finish):
	# A finish's colour on the screen; the cockpit's own (interior.json) from its paint
	return tuple(int(255 * paint.encoded(np.array(v)) + 0.5) for v in paint.interior.F["finishes"][finish[4:]][0]) if finish.startswith("pit_") else COLOURS[finish]


BARE = "--bare" in sys.argv        # leaves the canopy's glass out, to show what stands under it


def placed_(t, node, pose, drives, rig):
	# A node's places with its joints set
	part, _, side = node.rpartition("_")
	if drives and part == "nozzle_petal" and "nozzle_third" in rig.joints:        # the B's ride on its turning pipe
		return rig.moved(t, "nozzle_third", drives, rest=True)
	t = airframe.turned(t, node, pose[node]) if node in pose else rig.moved(t, node, drives, rest=True) if drives and node in rig.joints else t
	return airframe.turned(t, "wing_" + side, airframe.creased()[2] * drives["fold"]) if part in (*airframe.FOLDS, "pylon") and drives.get("fold") else t


def shape(pose=None, drives=None):
	# Every face of the jet: corners in the measuring frame, and colours. pose: {moving part: degrees}; drives: {drive of the gear, doors or hook: value}
	pose, drives, rig = pose or {}, drives or {}, parts.rig() if drives else None
	put = lambda t, node: placed_(t, node, pose, drives, rig)
	every = [(put(t, node), tint(finish)) for node, items in drawn(drives).items() for t, finish in items if not (BARE and finish == "canopy")]
	return np.concatenate([t for t, _ in every]), np.concatenate([np.tile(np.array(c, float), (len(t), 1)) for t, c in every])


def draw(corner, colour, project, eye, size, sun=(-0.3, 0.35, 0.85), light=None, coat=None):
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
	shade = (0.24 + 0.16 * (normal[:, 2] * 0.5 + 0.5) + 0.42 * np.clip(normal @ (np.array(sun) / np.linalg.norm(sun)), 0, 1) + 0.28 * head)[:, None] * colour
	if light:
		shade = light(normal) * colour / 150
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
	if coat:        # each pixel by its own place on its face: coat(faces, weights, normals) -> sRGB
		at = np.flatnonzero(hit)
		face = which[at]
		q = np.stack([at % w + 0.5, at // w + 0.5], 1)
		a, b, c = (uv[face, k] for k in range(3))
		twice = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
		twice = np.where(np.abs(twice) < 1e-9, 1e-9, twice)
		v = ((q[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (q[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / twice
		u = ((b[:, 0] - a[:, 0]) * (q[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (q[:, 0] - a[:, 0])) / twice
		weight = np.clip(np.stack([1 - v - u, v, u], 1), 0, 1) / depth[face]
		image[at] = coat(face, weight / weight.sum(1)[:, None], normal[face], near[at])
	return Image.fromarray(np.clip(image, 0, 255).reshape(h, w, 3).astype(np.uint8)), hit.reshape(h, w)


def coated(pose, drives, scale, sun=(-0.35, 0.35, 0.8), power=(0.9, 1.6)):
	# The jet and a coat for draw(): its faces lit by sky and sun in linear light and painted as the build paints them. scale(depth) -> pixels an inch
	import paint
	rig, items = parts.rig(), [(node, finish, t) for node, some in drawn(drives).items() for t, finish in some]
	put = lambda t, node: placed_(t, node, pose, drives, rig)
	solid, panes = [i for i in items if i[1] != "canopy"], [i for i in items if i[1] == "canopy"]
	rest, finish = np.concatenate([t for _, _, t in solid]), np.concatenate([np.full(len(t), k) for k, (_, _, t) in enumerate(solid)])
	fins = np.array([n.startswith(paint.FINS) for n, _, _ in solid])
	cast = [(t, n.startswith(paint.FINS)) for n, f, t in items if f in paint.CAST]
	brush = paint.Paint(np.concatenate([t for t, _ in cast]), np.concatenate([np.full(len(t), v) for t, v in cast]))
	flat = -np.cross(rest[:, 1] - rest[:, 0], rest[:, 2] - rest[:, 0])        # the frame is left-handed; faces run outward
	flat = flat / np.maximum(np.linalg.norm(flat, axis=1), 1e-9)[:, None]
	toward = np.array(sun) / np.linalg.norm(sun)
	side = np.sign((np.cross(rest[:1000, 1] - rest[:1000, 0], rest[:1000, 2] - rest[:1000, 0]) * (rest[:1000].mean(1) - rest[:1000].mean((0, 1)))).sum())
	flat = flat if side < 0 else -flat

	def coat(face, weight, normal, near):
		p, colour = np.einsum("nk,nkc->nc", weight, rest[face]), np.zeros((len(face), 3), np.float32)
		for k in np.unique(finish[face]):
			at, name = np.flatnonzero(finish[face] == k), solid[k][1]
			if name in ("skin", "radome"):
				colour[at] = brush.skin(p[at], flat[face[at]], np.full(len(at), fins[k]), 1 / scale(near[at]))[0]
			else:
				name = {"glass": "lights", "sensor": "sensor_glass", "visor": "visor_glass", "display": "screen"}.get(name, name)
				colour[at] = paint.fitting(p[at], name)[0]
		light = power[0] * (0.62 + 0.38 * normal[:, 2]) + power[1] * np.clip(normal @ toward, 0, 1)
		return paint.encoded(colour * light[:, None]) * 255

	return np.concatenate([put(t, n) for n, _, t in solid]), np.concatenate([put(t, n) for n, _, t in panes]), coat


def paned(picture, hit, pane, project, eye, size):
	# The canopy's glass over a picture: what is behind it through one wall or two, and a little of the sky off it
	import paint
	_, over = draw(pane, np.full((len(pane), 3), 150.0), project, eye, size)
	tint = np.array(paint.SPEC["glass"]["tint"])
	image = (np.asarray(picture, float) / 255) ** 2.2
	image[over] = image[over] * np.where(hit[over][:, None], tint, tint**2) + 0.02
	return Image.fromarray((np.clip(image, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))


def through(view):
	# A solved photo's camera: project(points) -> pixels, depths; and its eye, in the measuring frame
	d = json.load(open(SOLVED))
	k = d["photos"].index(view)
	R, t, f, c = np.array(d["R"][k]), np.array(d["t"][k]), d["f"][k], np.array(d["centre"][k])

	def project(p):
		q = (p * [-1, 1, 1]) @ R.T + t
		return f * q[:, :2] / q[:, 2:] + c, q[:, 2]

	return project, (-R.T @ t) * [-1, 1, 1], c * 2


def placed(view, width):
	# A camera at a place given round the jet
	azimuth, elevation, away, s, y, z, *lens = (float(v) for v in view.split(","))
	a, e, target = math.radians(azimuth), math.radians(elevation), np.array([s, y, z])
	eye = target + away * np.array([-math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)])
	look = (target - eye) / away
	right = np.cross([0, 0, 1], look)          # the frame is left-handed
	right /= np.linalg.norm(right)
	up = np.cross(look, right)
	focal, size = width * (lens[0] if lens else 85) / 36, (width, width * 5 // 8)

	def project(p):
		d = p - eye
		deep = d @ look
		return np.stack([size[0] / 2 + focal * (d @ right) / deep, size[1] / 2 - focal * (d @ up) / deep], 1), deep

	return project, eye, size


def main():
	words, args, width, fitted, coating, pose, drives = iter(sys.argv[1:]), [], 1000, False, False, {}, {}
	for a in words:
		if a == "--width":
			width = int(next(words))
		elif a == "--sun":        # light the shape as the photo is lit: the sun and sky that best explain its brightness
			fitted = True
		elif a == "--pose":        # moving parts turned: flaperon_left=20,rudder_right=-10
			pose = {k: float(v) for k, v in (w.split("=") for w in next(words).split(","))}
		elif a == "--bare":
			pass
		elif a == "--paint":        # painted as the build paints it, the photo as it is beside it; no edges
			coating = True
		elif a == "--drive":        # the gear, doors and hook: gear.main=1,bay.left=1; `ground` stands the jet on its wheels
			drives = {k: float(v) for w in next(words).split(",") for k, v in ([w.split("=")] if "=" in w else GROUND.items())}
		else:
			args.append(a)
	out, view, box = args[0], args[1], [float(v) for v in args[2:6]]
	corner, colour = shape(pose, drives)
	if "," in view:
		project, eye, size = placed(view, width)
		if coating:
			focal = size[0] * (float(view.split(",")[6]) if view.count(",") > 5 else 85) / 36
			solid, pane, coat = coated(pose, drives, lambda near: focal / near)
			picture, hit = draw(solid, np.full((len(solid), 3), 150.0), project, eye, size, coat=coat)
			paned(picture, hit, pane, project, eye, size).save(out, quality=92)
			return
		draw(corner, colour, project, eye, size)[0].save(out, quality=90)
		return
	whole, eye, full = through(view)
	if not box:
		uv, _ = whole(corner.reshape(-1, 3))
		low, high = uv.min(0), uv.max(0)
		pad = (high - low) * 0.03
		box = [*np.maximum(low - pad, 0), *np.minimum(high + pad, full)]
	x0, y0, x1, y1 = box
	scale = width / (x1 - x0)
	size = (width, round((y1 - y0) * scale))
	view_of = lambda p: ((whole(p)[0] - [x0, y0]) * scale, whole(p)[1])
	if coating:
		focal = json.load(open(SOLVED))
		focal = focal["f"][focal["photos"].index(view)] * scale
		solid, pane, coat = coated(pose, drives, lambda near: focal / near)
		picture, hit = draw(solid, np.full((len(solid), 3), 150.0), view_of, eye, size, coat=coat)
		beside = Image.open(os.path.join(HERE, "references", "photos", view + ".jpg")).convert("RGB").crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS)
		both = Image.new("RGB", (2 * width + 6, size[1]) if size[1] > width * 0.7 else (width, 2 * size[1] + 6))
		both.paste(beside, (0, 0))
		both.paste(paned(picture, hit, pane, view_of, eye, size), (width + 6, 0) if size[1] > width * 0.7 else (0, size[1] + 6))
		both.save(out, quality=92)
		return
	picture, hit = draw(corner, colour, view_of, eye, size)
	photo = Image.open(os.path.join(HERE, "references", "photos", view + ".jpg")).convert("RGB")
	beside = np.asarray(photo.crop((round(x0), round(y0), round(x1), round(y1))).resize(size, Image.LANCZOS), float)
	if fitted:
		view_of = lambda p: ((whole(p)[0] - [x0, y0]) * scale, whole(p)[1])
		facing, seen = draw(corner, np.full_like(colour, 150), view_of, eye, size, light=lambda n: (n + 1) * 100)
		n, bright = np.asarray(facing, float) / 100 - 1, beside.mean(2)
		use = seen & (np.arange(seen.size).reshape(seen.shape) % 7 == 0)
		n, bright = n[use], (bright[use] / 255) ** 2.2
		best = None
		for turn in np.linspace(0, 2 * np.pi, 36, endpoint=False):        # the sun's direction by trying, its strength and the sky's by least squares
			for up in np.radians(np.arange(-20, 86, 7.0)):
				toward = np.array([np.cos(turn) * np.cos(up), np.sin(turn) * np.cos(up), np.sin(up)])
				a = np.stack([np.ones(len(n)), n[:, 2], np.clip(n @ toward, 0, 1)], 1)
				keep = np.ones(len(n), bool)
				for _ in range(3):
					x = np.linalg.lstsq(a[keep], bright[keep], rcond=None)[0]
					left = np.abs(a @ x - bright)
					keep = left < np.quantile(left, 0.8)
				if x[2] > 0 and (best is None or left[keep].mean() < best[0]):
					best = left[keep].mean(), toward, x
		_, toward, x = best
		print(f"sun toward {np.round(toward, 2)}, strengths {np.round(x, 2)}, left {best[0]:.3f}")
		picture, hit = draw(corner, colour, view_of, eye, size, light=lambda n: (np.clip(x[0] + x[1] * n[:, 2] + x[2] * np.clip(n @ toward, 0, 1), 0.002, 1)[:, None] ** (1 / 2.2)) * 255)
	low, high = np.percentile(beside, (1, 99))
	beside = np.clip((beside - low) / (high - low), 0, 1) ** 0.7 * 255
	rim = hit & ~(np.roll(hit, 1, 0) & np.roll(hit, -1, 0) & np.roll(hit, 1, 1) & np.roll(hit, -1, 1))
	tone = np.asarray(picture.convert("L"), float)
	fold = np.zeros_like(hit)
	fold[1:] |= np.abs(np.diff(tone, axis=0)) > 16
	fold[:, 1:] |= np.abs(np.diff(tone, axis=1)) > 16
	beside[fold] = (255, 210, 40)
	beside[rim] = (255, 40, 40)
	both = Image.new("RGB", (2 * width + 6, size[1]))
	both.paste(Image.fromarray(beside.astype(np.uint8)), (0, 0))
	both.paste(picture, (width + 6, 0))
	ImageDraw.Draw(both).text((4, 4), view, fill=(255, 255, 0))
	both.save(out, quality=90)


if __name__ == "__main__":
	main()
