# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Flat charts a surface's paint is drawn on, each in the coordinates its marks
# were measured in, and the noise its wear comes from. A texel of a model takes
# its colour from the chart at its own place on that surface. numpy and Pillow
# only, so a chart can be looked at without Blender. From the KC-30A's
# (../kc30a/paint.py), here in inches.
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FINE = 4   # subsamples across a chart's pixel


def encoded(c):
	c = np.clip(np.asarray(c, float), 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


DECODE = np.where(np.arange(256) / 255 <= 0.04045, np.arange(256) / 255 / 12.92, ((np.arange(256) / 255 + 0.055) / 1.055) ** 2.4).astype(np.float32)


class Chart:
	# A flat picture of a surface: its coordinates run from (u0, v0) to (u1,
	# v1), `pixel` inches across each, sRGB colour with the finish's roughness beside it
	def __init__(self, u0, u1, v0, v1, pixel, colour, rough):
		self.u0, self.v0, self.pixel = u0, v0, pixel
		self.width, self.height = int(math.ceil((u1 - u0) / pixel)) + 1, int(math.ceil((v1 - v0) / pixel)) + 1
		self.image = Image.new("RGB", (self.width, self.height), self.bytes(colour))
		self.rough = Image.new("L", (self.width, self.height), int(rough * 255))

	@staticmethod
	def bytes(colour):
		return tuple(int(round(float(v) * 255)) for v in encoded(colour))

	def stamp(self, box, draw, colour, alpha, rough):
		# Lays a colour through a mask drawn finely, a tile at a time: draw(d,
		# place) draws on a tile, place() taking chart points to it
		a0, b0 = (max(int((box[0] - self.u0) / self.pixel) - 2, 0), max(int((box[1] - self.v0) / self.pixel) - 2, 0))
		a1, b1 = (min(int((box[2] - self.u0) / self.pixel) + 3, self.width), min(int((box[3] - self.v0) / self.pixel) + 3, self.height))
		for y in range(b0, b1, 512):
			for x in range(a0, a1, 512):
				w, h = min(512, a1 - x), min(512, b1 - y)
				mask = Image.new("1", (w * FINE, h * FINE))
				place = lambda p, x=x, y=y: [tuple(q) for q in (((np.asarray(p, float) - [self.u0, self.v0]) / self.pixel - [x, y] + 0.5) * FINE - 0.5).tolist()]
				mask = draw(mask, place) or mask
				if not mask.getbbox():
					continue
				mask = mask.convert("L").reduce(FINE)
				if alpha < 1:
					mask = mask.point(lambda v: int(v * alpha + 0.5))
				self.lay(mask, (x, y), colour, rough)

	def lay(self, mask, at, colour, rough):
		self.image.paste(self.bytes(colour), at, mask)
		if rough is not None:
			self.rough.paste(int(rough * 255), at, mask)

	def fill(self, polygons, colour, alpha=1.0, rough=None):
		# Polygons filled even and odd, so one inside another is a hole
		every = np.vstack([np.asarray(p, float) for p in polygons])

		def draw(mask, place):
			for p in polygons:
				one = Image.new("1", mask.size)
				ImageDraw.Draw(one).polygon(place(p), fill=1)
				mask = ImageChops.logical_xor(mask, one)
			return mask

		self.stamp((*every.min(0), *every.max(0)), draw, colour, alpha, rough)

	def line(self, points, width, colour, alpha=1.0, rough=None, closed=False):
		# A band along a line through points, its corners joined
		p = np.asarray(points, float)
		if closed:
			p = np.vstack([p, p[:1]])

		def draw(mask, place):
			d = ImageDraw.Draw(mask)
			q = np.array(place(p))
			r = width / self.pixel * FINE / 2
			for a, b in zip(q[:-1], q[1:]):
				if max(a[0], b[0]) < -r or max(a[1], b[1]) < -r or min(a[0], b[0]) > mask.size[0] + r or min(a[1], b[1]) > mask.size[1] + r:
					continue
				along = (b - a) / max(np.linalg.norm(b - a), 1e-6)
				side = np.array([-along[1], along[0]]) * r
				d.polygon([tuple(v) for v in (a + side, b + side, b - side, a - side)], fill=1)
			for a in q[1:-1] if not closed else q:
				if r > 1 and -r < a[0] < mask.size[0] + r and -r < a[1] < mask.size[1] + r:
					d.ellipse([a[0] - r, a[1] - r, a[0] + r, a[1] + r], fill=1)

		# long lines a stretch at a time, so a slanting one touches only its own tiles
		if len(p) > 2 or np.ptp(p, 0).min() < 24:
			self.stamp((*(p.min(0) - width), *(p.max(0) + width)), draw, colour, alpha, rough)
		else:
			whole = p
			for t in np.arange(0, 1, 0.1):
				p = whole[0] + (whole[1] - whole[0]) * np.array([[t], [t + 0.1]])
				self.stamp((*(p.min(0) - width), *(p.max(0) + width)), draw, colour, alpha, rough)

	def sample(self, u, v, texel):
		# Colour (linear) and roughness at places on it, between its pixels, each
		# the mean over a texel's width
		x, y = (np.clip((np.asarray(q) - o) / self.pixel, 0, n - 1.001) for q, o, n in ((u, self.u0, self.width), (v, self.v0, self.height)))
		i, j = x.astype(np.int32), y.astype(np.int32)
		f, g = (x - i).astype(np.float32), (y - j).astype(np.float32)
		if not hasattr(self, "pixels"):
			soft = ImageFilter.BoxBlur(max(texel / self.pixel - 1, 0) / 2)
			self.pixels, self.roughs = np.asarray(self.image.filter(soft)), np.asarray(self.rough.filter(soft))
		out, rough = np.zeros((len(x), 3), np.float32), np.zeros(len(x), np.float32)
		for a, b, w in ((0, 0, (1 - f) * (1 - g)), (1, 0, f * (1 - g)), (0, 1, (1 - f) * g), (1, 1, f * g)):
			out += DECODE[self.pixels[j + b, i + a]] * w[:, None]
			rough += self.roughs[j + b, i + a] * w / 255
		return out, rough


def ellipse(u, v, a, b=None, count=48):
	t = np.arange(count) * 2 * math.pi / count
	return np.stack([u + a * np.cos(t), v + (b or a) * np.sin(t)], -1)


def box(u0, u1, v0, v1, radius=0.0):
	# A rectangle's outline, its corners rounded
	(u0, u1), (v0, v1) = sorted((u0, u1)), sorted((v0, v1))
	r = min(radius, (u1 - u0) / 2, (v1 - v0) / 2)
	if r <= 0:
		return np.array([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], float)
	t = np.linspace(0, math.pi / 2, 9)
	corner = [(u1 - r, v1 - r, 0), (u0 + r, v1 - r, 1), (u0 + r, v0 + r, 2), (u1 - r, v0 + r, 3)]
	return np.vstack([np.stack([u + r * np.cos(t + k * math.pi / 2), v + r * np.sin(t + k * math.pi / 2)], -1) for u, v, k in corner])


LATTICE = np.random.default_rng(30).random((64, 64, 64), np.float32)
# The noise's own axes, turned from the model's so no patch shows its grid
TURN = np.array([[0.36, 0.48, -0.8], [-0.8, 0.6, 0.0], [0.48, 0.64, 0.6]], np.float32)


def noise(p, scale, octaves=3):
	# Smooth noise in space, 0..1 with its middle at a half, `scale` a cell of its coarsest octave
	out = np.zeros(len(p), np.float32)
	q = (p @ TURN).astype(np.float32) / scale
	for k in range(octaves):
		i = np.floor(q)
		f = q - i
		f = f * f * (3 - 2 * f)
		i = i.astype(np.int32)
		for corner in range(8):
			o = np.array([corner & 1, corner >> 1 & 1, corner >> 2 & 1])
			w = np.prod(np.where(o, f, 1 - f), -1)
			out += LATTICE[tuple(((i + o) & 63).T)] * w * 0.5**k
		q = q @ TURN * 2 + 11.3
	return out / (2 - 0.5 ** (octaves - 1))


def step(x, a, b):
	t = np.clip((x - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def lettering(text, height, font, spacing=1.0):
	# A line of text as (outlines) is costly; as a mask instead: its picture (rows from the top) and width, `height` the capitals'
	size = 200
	face = ImageFont.truetype(str(font), size)
	top, bottom = face.getbbox("H")[1], face.getbbox("H")[3]
	widths = [face.getlength(c) * spacing for c in text]
	picture = Image.new("L", (int(sum(widths)) + 20, bottom - top + 100), 0)
	draw, x = ImageDraw.Draw(picture), 10
	for c, w in zip(text, widths):
		draw.text((x, 50 - top), c, fill=255, font=face)
		x += w
	return picture, height / (bottom - top)
