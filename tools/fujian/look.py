# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the shape (shape.py) through a solved photo's camera, without Blender: its outline and creases over the photo, or the shape alone,
# shaded. Quick looks while the shape is worked on; the photo match (../verify/photos.py) is the check.
#
# usage: python3 -I look.py PHOTO OUT.jpg [--box X0,Y0,X1,Y1] [--width N] [--solid | --beside] [--pose JOINT=SHARE,...]
#        python3 -I look.py --from X,Y,Z --at X,Y,Z OUT.jpg [--field DEGREES] [--width N] [--pose JOINT=SHARE,...]
# --pose moves parts to a share of their travel, 0 at rest to 1. --from draws from a place in the contract frame instead of a photo's camera.
import json
import sys
from pathlib import Path

import numpy
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import camera  # noqa: E402
import shape  # noqa: E402

MARKS = HERE / "references/research/marks"
NEAR = 0.5  # nothing nearer the camera than this is drawn
SCALE = 0.992  # metres a unit of the marks files (references/research/ship.py)
LIGHT = numpy.array([0.35, 0.8, 0.45])
PAINT = {"grey": (176, 184, 190), "red": (120, 52, 46), "deck": (92, 94, 98), "dark": (40, 42, 46), "white": (232, 234, 236), "glass": (52, 84, 84), "radar": (150, 158, 164), "slat": (104, 88, 72), "louvre": (74, 76, 74), "black": (14, 14, 16), "rail": (166, 174, 180), "raft": (228, 216, 212), "net": (120, 124, 126), "rubber": (30, 30, 32), "pale": (182, 194, 186), "steel": (150, 150, 144), "deflector": (112, 130, 146), "strut": (62, 66, 74), "pipe": (150, 92, 58),
	"shade": (120, 126, 127), "pot": (128, 137, 146), "canvas": (128, 116, 107), "blue": (30, 70, 170)}


def photo(name):
	folder = "film" if name.startswith("film") else "photos"
	entries = json.loads((MARKS.parent / folder / "manifest.json").read_text())
	entries = entries if isinstance(entries, list) else next(v for v in entries.values() if isinstance(v, list))
	return MARKS.parent / folder / next(e["file"] for e in entries if e["id"] == name)


def project(lens, points, middle):
	# camera.project(), its lens distortion held level outside the picture, where the fitted term means nothing
	flat, far = camera.project(lens, points, middle)
	bend = lens[7] if len(lens) > 7 else 0.0
	if bend:
		straight, _ = camera.project(numpy.r_[lens[:7], 0.0], points, middle)
		out = (straight - middle) / lens[0]
		reach = (middle[0] ** 2 + middle[1] ** 2) / lens[0] ** 2 * 1.2
		flat = middle + lens[0] * out * (1 + bend * numpy.minimum((out**2).sum(-1), reach))[:, None]
	return flat, far


def cut(corners, far):
	# a triangle's part in front of the camera, its corners in order
	out = []
	for i in range(3):
		a, b = corners[i], corners[(i + 1) % 3]
		p, q = far[i], far[(i + 1) % 3]
		if p > NEAR:
			out.append(a)
		if (p > NEAR) != (q > NEAR):
			out.append(a + (b - a) * (NEAR * 1.0001 - p) / (q - p))
	return numpy.array(out)


def view(eye, at, field, width):
	# a camera standing at `eye` looking at `at` (contract frame), `field` degrees across, its picture 16 to 10
	eye, at = (numpy.array([p[0], p[1] - shape.load()["deck"]["height"], p[2]], float) / SCALE for p in (eye, at))
	ahead = (at - eye) / numpy.linalg.norm(at - eye)
	right = numpy.cross(ahead, (0, 1, 0))
	right /= numpy.linalg.norm(right)
	turn = numpy.stack([right, numpy.cross(ahead, right), ahead])
	return numpy.r_[width / 2 / numpy.tan(numpy.radians(field) / 2), camera.vector(turn), -turn @ eye], (width, round(width * 0.625))


def draw(name, box=None, width=1400, layout=None, culled=True, pose=None):
	# the photo's crop, the shape's shaded picture there and its depth, and which face each pixel sees
	layout = layout or shape.load()
	Image.MAX_IMAGE_PIXELS = None
	if isinstance(name, str):
		picture = Image.open(photo(name)).convert("RGB")
		lens = numpy.array(json.loads((MARKS / "all-solved.json").read_text())["cameras"][name])
	else:
		lens, size = view(*name, width)
		picture = Image.new("RGB", size, (150, 176, 200))
	size = picture.size
	box = box or (0, 0, *size)
	scale = width / (box[2] - box[0])
	crop = picture.crop(box).resize((width, round((box[3] - box[1]) * scale)), Image.LANCZOS)
	W, H = crop.size
	depth, seen, shade, facing = numpy.full((H, W), numpy.inf), numpy.full((H, W), -1), numpy.zeros((H, W, 3), numpy.uint8), numpy.zeros((H, W, 3))
	count = 0

	def paint_in(spots, away, colour, normal, count):
		a, b, c = spots
		x0, y0 = numpy.maximum(numpy.floor(spots.min(0)), 0).astype(int)
		x1, y1 = numpy.minimum(numpy.ceil(spots.max(0)), (W - 1, H - 1)).astype(int)
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if x1 < x0 or y1 < y0 or abs(area) < 1e-9 or (culled and area > 0):
			return
		X, Y = numpy.meshgrid(numpy.arange(x0, x1 + 1), numpy.arange(y0, y1 + 1))
		v = ((X - a[0]) * (c[1] - a[1]) - (Y - a[1]) * (c[0] - a[0])) / area
		w = ((b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0])) / area
		inside = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6)
		with numpy.errstate(divide="ignore", invalid="ignore"):
			z = 1 / ((1 - v - w) / away[0] + v / away[1] + w / away[2])
			near = inside & (z < depth[y0 : y1 + 1, x0 : x1 + 1])
		window = (slice(y0, y1 + 1), slice(x0, x1 + 1))
		depth[window][near] = z[near]
		seen[window][near] = count
		shade[window][near] = colour
		facing[window][near] = normal

	middle = numpy.array([size[0] / 2, size[1] / 2])
	for mesh in shape.posed(shape.parts(layout), layout, pose or {}):
		points = numpy.array(mesh.points, float)
		world = numpy.c_[points[:, 0] / SCALE, (points[:, 1] - layout["deck"]["height"]) / SCALE, points[:, 2] / SCALE]
		flat, far = project(lens, world, middle)
		flat = (flat - box[:2]) * scale
		if (far <= NEAR).all() or ((far > NEAR).all() and ((flat.max(0) < 0).any() or (flat.min(0) > (W, H)).any())):
			count += len(mesh.faces)
			continue
		# faces too small to matter, or all to one side of the picture, are passed over before the slow part
		for face, paint in zip(mesh.faces, mesh.paints):
			count += 1
			spots = flat[face]
			whole = (far[face] > NEAR).all()
			if whole:
				low, high = spots.min(0), spots.max(0)
				if (high < 0).any() or low[0] > W or low[1] > H or (high - low).max() < 0.7:
					continue
				after = numpy.roll(spots, -1, 0)
				if culled and (spots[:, 0] * after[:, 1] - after[:, 0] * spots[:, 1]).sum() > 0:
					continue
			corners = points[face]
			corners = corners - corners.mean(0)
			after = numpy.roll(corners, -1, 0)
			normal = numpy.array([(corners[:, a] * after[:, b] - corners[:, b] * after[:, a]).sum() for a, b in ((1, 2), (2, 0), (0, 1))])
			normal /= numpy.linalg.norm(normal) + 1e-12
			colour = numpy.array(PAINT.get(paint, (200, 160, 60))) * (0.62 + 0.38 * float(normal @ LIGHT))
			for i, j, k in shape.triangles([mesh.points[p] for p in face]):
				t = [face[i], face[j], face[k]]
				if (far[t] <= NEAR).all():
					continue
				if (far[t] <= NEAR).any():
					pieces = cut(world[t], far[t])
					spots, away = project(lens, pieces, middle)
					spots = (spots - box[:2]) * scale
				else:
					spots, away = flat[t], far[t]
				for n in range(1, len(spots) - 1):
					paint_in(spots[[0, n, n + 1]], away[[0, n, n + 1]], colour, normal, count)
	return numpy.asarray(crop).copy(), shade, depth, seen, facing


def main():
	args = sys.argv[1:]
	box, width, pose, name = None, 1400, {}, None
	if "--pose" in args:
		i = args.index("--pose")
		pose = {k: float(v) for k, v in (p.split("=") for p in args[i + 1].split(","))}
		del args[i : i + 2]
	if "--from" in args:
		field = float(args.pop(args.index("--field") + 1)) if "--field" in args else 40.0
		ends = [tuple(float(v) for v in args[args.index(k) + 1].split(",")) for k in ("--from", "--at")]
		for k in ("--from", "--at"):
			i = args.index(k)
			del args[i : i + 2]
		args = [a for a in args if a != "--field"]
		name = (*ends, field)
		args = ["", *args, "--solid"]
	if "--box" in args:
		i = args.index("--box")
		box = tuple(int(v) for v in args[i + 1].split(","))
		del args[i : i + 2]
	if "--width" in args:
		i = args.index("--width")
		width = int(args[i + 1])
		del args[i : i + 2]
	image, shade, depth, seen, facing = draw(name or args[0], box, width, pose=pose)
	if "--beside" in args:
		drawn = image.copy()
		drawn[seen >= 0] = shade[seen >= 0]
		image = numpy.concatenate([image, drawn], 0 if image.shape[1] > 1.4 * image.shape[0] else 1)
	elif "--solid" in args:
		image[seen >= 0] = shade[seen >= 0]
	else:
		# the outline in magenta, creases and paint edges in green
		drawn = seen >= 0
		edge = numpy.zeros_like(drawn)
		step = numpy.zeros_like(drawn)
		for axis in (0, 1):
			a, b = [slice(None)] * 2, [slice(None)] * 2
			a[axis], b[axis] = slice(1, None), slice(None, -1)
			a, b = tuple(a), tuple(b)
			with numpy.errstate(invalid="ignore"):
				edge[a] |= (drawn[a] != drawn[b]) | (numpy.abs(depth[a] - depth[b]) > 0.01 * numpy.minimum(depth[a], depth[b]))
			step[a] |= drawn[a] & drawn[b] & ((facing[a] * facing[b]).sum(-1) < 0.97)
		image[step] = (0, 220, 60)
		image[edge] = (255, 0, 255)
	Image.fromarray(image).save(args[1], quality=90)


if __name__ == "__main__":
	main()
