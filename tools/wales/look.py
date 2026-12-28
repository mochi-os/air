# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws the shape (shape.py) through a solved photo's camera, without Blender: its outline and creases over the photo, or the shape alone,
# shaded. Quick looks while the shape is worked on; the photo match (../verify/photos.py) is the check.
#
# usage: python3 -I look.py PHOTO OUT.jpg [--box X0,Y0,X1,Y1] [--width N] [--solid | --beside | --lines] [--only NAME,...] [--ticks N]
#        python3 -I look.py --from X,Y,Z --at X,Y,Z OUT.jpg [--field DEGREES] [--width N] [--only NAME,...]
# --from draws from a place in the contract frame instead of a photo's camera. --only draws the parts whose names begin so.
# the cameras and the photos are in references/research/plan, which git does not hold.
import hashlib
import os
import pickle
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its threads spin over small arrays: on a busy machine the shape takes ten times as long

import numpy
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "references/research/plan"), str(HERE.parent / "verify")]
import camera  # noqa: E402
import shape  # noqa: E402

NEAR = 0.5  # nothing nearer the camera than this is drawn
DECK, MIDDLE, START = 19.4, 9.45, 135.2  # the measuring frame of the cameras: metres aft, to starboard and above the deck
PAINT = {
	"grey": (176, 184, 190), "red": (120, 52, 46), "deck": (92, 94, 98), "dark": (40, 42, 46), "white": (232, 234, 236), "glass": (52, 84, 84), "radar": (44, 42, 56),
	"black": (14, 14, 16), "guide": (62, 28, 26), "rail": (166, 174, 180), "raft": (228, 226, 222), "dome": (236, 238, 238), "louvre": (120, 112, 104), "steel": (150, 150, 144), "pale": (196, 206, 204),
	"window": (24, 38, 42), "bronze": (96, 84, 66), "brass": (156, 132, 84), "tan": (176, 160, 140), "net": (150, 140, 112), "canister": (150, 146, 142), "warning": (222, 170, 40), "cap": (120, 124, 126), "mount": (146, 152, 156), "mint": (168, 204, 192), "shell": (214, 230, 224), "rust": (112, 82, 70), "signal": (176, 30, 34), "amber": (222, 150, 30), "wood": (124, 60, 44),
	"screen": (16, 16, 18), "casing": (124, 115, 106), "badge": (196, 190, 206), "slate": (110, 116, 128), "brown": (110, 92, 76), "drab": (78, 82, 54), "navy": (30, 38, 62), "orange": (214, 110, 40), "yellow": (222, 186, 50), "floor": (98, 98, 94),
}  # fmt: skip


def measured(points):
	points = numpy.asarray(points, float)
	return numpy.c_[START - points[:, 0], points[:, 2] + MIDDLE, points[:, 1] - DECK]


class Eye:
	# a photo's camera, or one standing at a place
	def __init__(self, name, width=1400):
		if isinstance(name, str):
			import view

			self.name, self.view = name, view
			Image.MAX_IMAGE_PIXELS = None
			self.picture = Image.open(view.photo(name))
			self.size = self.picture.size
			if name in view.FILE:
				c = numpy.array(view.at.C[name])
				self.turn, self.place = view.at.rot(c[1:4]), c[4:7]
			else:
				c = numpy.array(view.load(name)["camera"])
				self.turn = camera.rotation(c[1:4])
				self.place = -self.turn.T @ c[4:7]
		else:
			eye, at, field = name
			eye, at = (measured([p])[0] for p in (eye, at))
			ahead = (at - eye) / numpy.linalg.norm(at - eye)
			right = numpy.cross(ahead, (0, 0, 1))
			right /= numpy.linalg.norm(right)
			self.turn, self.place, self.view = numpy.stack([right, numpy.cross(ahead, right), ahead]), eye, None
			self.size, self.focal = (width, round(width * 0.625)), width / 2 / numpy.tan(numpy.radians(field) / 2)
			self.picture = Image.new("RGB", self.size, (150, 176, 200))

	def __call__(self, world):
		far = (world - self.place) @ self.turn[2]
		if self.view:
			with numpy.errstate(all="ignore"):
				return numpy.asarray(self.view.project(self.name, world))[:, :2], far
		seen = (world - self.place) @ self.turn.T
		with numpy.errstate(all="ignore"):
			return seen[:, :2] / seen[:, 2:] * self.focal + numpy.array(self.size) / 2, far


def cut(corners, far):
	# a triangle's part in front of the camera, its corners in order
	out = []
	for i in range(3):
		a, b, p, q = corners[i], corners[(i + 1) % 3], far[i], far[(i + 1) % 3]
		if p > NEAR:
			out.append(a)
		if (p > NEAR) != (q > NEAR):
			out.append(a + (b - a) * (NEAR * 1.0001 - p) / (q - p))
	return numpy.array(out)


def shaped():
	# the whole shape, kept beside the references until its facts or its code change
	key = hashlib.sha256()
	for path in [HERE / "facts.json", HERE / "shape.py", HERE / "arms.py", HERE.parent / "plating.py", *sorted((HERE.parent / "type45").glob("*.py"))]:
		key.update(path.read_bytes())
	kept = HERE / "references/research/shape.pickle"
	if kept.exists():
		with kept.open("rb") as file:
			if pickle.load(file) == key.hexdigest():
				return pickle.load(file)
	parts = shape.parts(shape.load())
	part = kept.with_suffix(".part")
	with part.open("wb") as file:
		pickle.dump(key.hexdigest(), file)
		pickle.dump(parts, file)
	part.replace(kept)
	return parts


def draw(name, box=None, width=1400, layout=None, culled=True, only=None, parts=None):
	# the photo's crop, the shape's shaded picture there and its depth, and which way the face at each pixel looks
	eye = Eye(name, width)
	box = box or (0, 0, *eye.size)
	scale = width / (box[2] - box[0])
	crop = eye.picture.crop(box).convert("RGB").resize((width, round((box[3] - box[1]) * scale)), Image.LANCZOS)
	W, H = crop.size
	depth, seen, shade, facing = numpy.full((H, W), numpy.inf), numpy.full((H, W), -1), numpy.zeros((H, W, 3), numpy.uint8), numpy.zeros((H, W, 3))

	def fill(spots, away, colour, normal, count):
		a, b, c = spots
		x0, y0 = numpy.maximum(numpy.floor(spots.min(0)), 0).astype(int)
		x1, y1 = numpy.minimum(numpy.ceil(spots.max(0)), (W - 1, H - 1)).astype(int)
		area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		if x1 < x0 or y1 < y0 or abs(area) < 1e-9 or (culled and area > 0):
			return
		X, Y = numpy.arange(x0, x1 + 1)[None], numpy.arange(y0, y1 + 1)[:, None]
		v = ((X - a[0]) * (c[1] - a[1]) - (Y - a[1]) * (c[0] - a[0])) / area
		w = ((b[0] - a[0]) * (Y - a[1]) - (b[1] - a[1]) * (X - a[0])) / area
		with numpy.errstate(divide="ignore", invalid="ignore"):
			z = 1 / ((1 - v - w) / away[0] + v / away[1] + w / away[2])
		window = (slice(y0, y1 + 1), slice(x0, x1 + 1))
		near = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6) & (z < depth[window])
		depth[window][near], seen[window][near], shade[window][near], facing[window][near] = z[near], count, colour, normal

	# lit from above and from the side the camera is on
	light = numpy.array([START - eye.place[0], 0, eye.place[1] - MIDDLE], float)
	light = light / numpy.linalg.norm(light) * 0.6 + numpy.array([0.2, 0.75, 0.1])
	meshes = parts or (shape.parts(layout) if layout else shaped())
	count = 0
	for mesh in meshes:
		count += 1
		if only and not mesh.name.startswith(tuple(only)):
			continue
		points = numpy.array(mesh.points, float)
		world = measured(points)
		flat, far = eye(world)
		flat = (flat - box[:2]) * scale
		if (far <= NEAR).all() or ((far > NEAR).all() and ((flat.max(0) < 0).any() or (flat.min(0) > (W, H)).any())):
			continue
		for face, paint in zip(mesh.faces, mesh.paints):
			if (far[face] > NEAR).all():
				low, high = flat[face].min(0), flat[face].max(0)
				if (high < 0).any() or low[0] > W or low[1] > H or (high - low).max() < 0.7:
					continue
			corners = points[face] - points[face].mean(0)
			after = numpy.roll(corners, -1, 0)
			normal = numpy.array([(corners[:, a] * after[:, b] - corners[:, b] * after[:, a]).sum() for a, b in ((1, 2), (2, 0), (0, 1))])
			normal /= numpy.linalg.norm(normal) + 1e-12
			colour = numpy.array(PAINT.get(paint, (200, 160, 60))) * (0.62 + 0.38 * float(normal @ light))
			for i, j, k in shape.triangles([mesh.points[p] for p in face]):
				t = [face[i], face[j], face[k]]
				if (far[t] <= NEAR).all():
					continue
				spots, away = flat[t], far[t]
				if (away <= NEAR).any():
					spots, away = eye(cut(world[t], away))
					spots = (spots - box[:2]) * scale
				for n in range(1, len(spots) - 1):
					fill(spots[[0, n, n + 1]], away[[0, n, n + 1]], colour, normal, count)
	return numpy.asarray(crop).copy(), shade, depth, seen, facing


def value(args, name, kind, default=None):
	if name not in args:
		return default
	i = args.index(name)
	got = kind(args[i + 1])
	del args[i : i + 2]
	return got


def main():
	args = sys.argv[1:]
	numbers = lambda text: tuple(float(v) for v in text.split(","))  # noqa: E731
	box = value(args, "--box", lambda t: tuple(int(float(v)) for v in t.split(",")))
	width, ticks, field = value(args, "--width", int, 1400), value(args, "--ticks", int), value(args, "--field", float, 40.0)
	only, start, end = value(args, "--only", lambda t: t.split(",")), value(args, "--from", numbers), value(args, "--at", numbers)
	name = (start, end, field) if start else args.pop(0)
	image, shade, depth, seen, facing = draw(name, box, width, only=only)
	drawn = seen >= 0
	if start or "--solid" in args:
		image[drawn] = shade[drawn]
	elif "--beside" in args:
		copy = image.copy()
		copy[drawn] = shade[drawn]
		image = numpy.concatenate([image, copy], 0 if image.shape[1] > 1.4 * image.shape[0] else 1)
	else:
		# the outline in magenta, creases in green
		edge, step = numpy.zeros_like(drawn), numpy.zeros_like(drawn)
		for axis in (0, 1):
			a, b = [slice(None)] * 2, [slice(None)] * 2
			a[axis], b[axis] = slice(1, None), slice(None, -1)
			a, b = tuple(a), tuple(b)
			with numpy.errstate(invalid="ignore"):
				edge[a] |= (drawn[a] != drawn[b]) | (numpy.abs(depth[a] - depth[b]) > 0.004 * numpy.minimum(depth[a], depth[b]))
			step[a] |= drawn[a] & drawn[b] & ((facing[a] * facing[b]).sum(-1) < 0.97)
		image[step] = (0, 220, 60)
		image[edge] = (255, 0, 255)
	image = Image.fromarray(image)
	if ticks:
		pen, scale = ImageDraw.Draw(image), width / ((box[2] - box[0]) if box else image.width)
		x0, y0 = box[:2] if box else (0, 0)
		for v in range(int(x0 // ticks + 1) * ticks, int(x0 + image.width / scale), ticks):
			pen.text(((v - x0) * scale, 0), str(v), fill=(255, 255, 0))
			pen.line(((v - x0) * scale, 0, (v - x0) * scale, 6), fill=(255, 255, 0))
		for v in range(int(y0 // ticks + 1) * ticks, int(y0 + image.height / scale), ticks):
			pen.text((0, (v - y0) * scale), str(v), fill=(255, 255, 0))
	image.save(args[0], quality=90)


if __name__ == "__main__":
	main()
