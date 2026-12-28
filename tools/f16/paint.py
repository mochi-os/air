# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16's paint. markings.json holds the darker grey's bounds and every seam,
# fastener row, stencil and insignia of each version, as read from photos laid
# flat on the skin, by the way each is looked at (left, right, top, below). Each
# region's are drawn once on a clear flat layer a view, and a texel of the model
# takes the layer its face looks out of, over its finish's own colour, then its
# wear. Inches throughout. numpy and Pillow only:
# python3 paint.py FOLDER [--plus] draws the layers as images.
import json, math, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chart  # noqa: E402
from cockpit import lining  # noqa: E402

FONTS = {
	"plain": "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf", "slanted": "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
	"serif": "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf",
}
# The paints, linear, from FED-STD-595C's measured colours (jaffer_fs595c, illuminant C to D65)
GREYS = {"36320": (0.258, 0.306, 0.345), "36375": (0.326, 0.367, 0.402), "35237": (0.191, 0.241, 0.261)}
# Each version's two greys, lighter and darker, and what its fin is marked in. Korea's are read against a US jet's FS 36270
# beside them (dvids10163268, references/research/korea-2026-12-24/paints.py). Pakistan's are guessed, no paint list being public: the darker is 0.61 of the lighter and bluer (paf10801above's port wing), which FS 35237 is of FS 36375;
# the fin's marks, 0.38 to 0.45 of it and bluer still (paf10904side16, paf10904top23)
COATS = {False: {"skin": GREYS["36375"], "coat": GREYS["36320"], "mark": (0.135, 0.155, 0.170)}, True: {"skin": GREYS["36375"], "coat": GREYS["35237"], "mark": (0.122, 0.150, 0.176)}}
DUCT = {False: (0.170, 0.150, 0.115), True: (0.220, 0.160, 0.085)}      # the lining inside the lip, beside the lip's paint in dvids2837581 and paf10904doors23
RADOME = {False: (0.160, 0.175, 0.185), True: (0.165, 0.160, 0.150)}      # against the nose beside it, dvids8806637 with two other jets, and paf10904climb23
TONES = {
	"seam": (0.026, 0.026, 0.028), "head": (0.028, 0.028, 0.030), "dark": (0.014, 0.014, 0.015), "ink": (0.034, 0.034, 0.036), "grey": (0.060, 0.066, 0.074), "figure": (0.072, 0.075, 0.080),
	"pale": (0.52, 0.54, 0.54), "white": (0.78, 0.79, 0.76), "tape": (0.265, 0.280, 0.285), "yellow": (0.62, 0.40, 0.03), "red": (0.35, 0.035, 0.035), "green": (0.012, 0.085, 0.045),
	"tan": (0.36, 0.24, 0.12), "chip": (0.24, 0.19, 0.13), "soot": (0.055, 0.050, 0.046), "patch": (0.30, 0.33, 0.34), "bare": (0.42, 0.40, 0.37),
}
MATT = 0.62
# Each region's layers: from, to, across from, to, and inches a pixel
FIELDS = {
	("body", "left"): (-12, 560, 58, 134, 0.06), ("body", "right"): (-12, 560, 58, 134, 0.06), ("body", "top"): (60, 548, -62, 62, 0.07), ("body", "below"): (-12, 548, -62, 62, 0.08),
	("fin", "left"): (342, 570, 122, 232, 0.06), ("fin", "right"): (342, 570, 122, 232, 0.06),
	("wing", "top"): (244, 416, -186, 186, 0.07), ("wing", "below"): (244, 416, -186, 186, 0.08),
	("tail", "top"): (448, 556, -114, 114, 0.07), ("tail", "below"): (448, 556, -114, 114, 0.08),
	("ventral", "left"): (384, 450, 44, 82, 0.08), ("ventral", "right"): (384, 450, 44, 82, 0.08),
	("conformal", "left"): (170, 448, 96, 130, 0.06), ("conformal", "right"): (170, 448, 96, 130, 0.06),
	("tank", "left"): (184, 406, 50, 92, 0.08), ("tank", "right"): (184, 406, 50, 92, 0.08),
	("pylon", "left"): (278, 416, 80, 104, 0.08), ("pylon", "right"): (278, 416, 80, 104, 0.08),
	("rail", "left"): (300, 420, 70, 108, 0.08), ("rail", "right"): (300, 420, 70, 108, 0.08),
}
WORN = {("body", "top"): 0.28, ("wing", "top"): 0.1575, ("body", "left"): 0.1225, ("body", "right"): 0.1225}      # how strong the chips are
MARKED = {"paint", "radome", "tank", "launcher"}      # the finishes marks lie on
PAINTED = MARKED | {"bay", "gear", "wheel", "duct", "pod"}
# Block figures as a pen's path in a box one high, its width beside it: the corners cut, after the services' stencil letters
CUT, WIDE = 0.13, 0.62
STROKES = {
	"0": (WIDE, [[(CUT, 0), (0, CUT), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, CUT), (1 - CUT, 0), (CUT, 0)]]),
	"1": (0.14, [[(0.5, 0), (0.5, 1)]]),
	"3": (WIDE, [[(0, 0.82), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, 0.60), (0.86, 0.52), (1, 0.44), (1, CUT), (1 - CUT, 0), (CUT, 0), (0, CUT), (0, 0.18)], [(0.35, 0.52), (0.86, 0.52)]]),
	"4": (WIDE + 0.03, [[(0.80, 0), (0.80, 1), (0.62, 1), (0, 0.36), (0, 0.27), (1.05, 0.27)]]),
	"5": (WIDE, [[(1, 1), (0, 1), (0, 0.57), (1 - CUT, 0.57), (1, 0.57 - CUT), (1, CUT), (1 - CUT, 0), (CUT, 0), (0, CUT), (0, 0.18)]]),
	"8": (WIDE, [[(CUT, 0), (0, CUT), (0, 0.42), (CUT, 0.52), (0, 0.62), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, 0.62), (1 - CUT, 0.52), (1, 0.42), (1, CUT), (1 - CUT, 0), (CUT, 0)], [(CUT, 0.52), (1 - CUT, 0.52)]]),
	"9": (WIDE, [[(1, 0.44), (CUT, 0.44), (0, 0.44 + CUT), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, CUT), (1 - CUT, 0), (CUT, 0), (0, CUT), (0, 0.16)]]),
	"A": (WIDE, [[(0, 0), (0, 0.80), (0.32, 1), (0.68, 1), (1, 0.80), (1, 0)], [(0, 0.38), (1, 0.38)]]),
	"F": (WIDE - 0.04, [[(0, 0), (0, 1), (1, 1)], [(0, 0.54), (0.8, 0.54)]]),
}
# Korea's, traced from 93-069's fin (dvids8806637): narrower, their corners cut deeper, the bars at the middle
SIDE, TOP, SLIM = 0.223, 0.134, 0.503
ROUND = [(SIDE, 0), (0, TOP), (0, 1 - TOP), (SIDE, 1), (1 - SIDE, 1), (1, 1 - TOP), (1, TOP), (1 - SIDE, 0), (SIDE, 0)]
SIX = [(1, 0.85), (1, 1 - TOP), (1 - SIDE, 1), (SIDE, 1), (0, 1 - TOP), (0, TOP), (SIDE, 0), (1 - SIDE, 0), (1, TOP), (1, 0.505 - TOP), (1 - SIDE, 0.505), (0, 0.505)]
KOREAN = {
	"0": (SLIM, [ROUND]), "O": (SLIM, [ROUND]), "6": (SLIM, [SIX]), "9": (SLIM, [[(1 - x, 1 - y) for x, y in SIX]]),
	"3": (SLIM, [[(0, 0.85), (0, 1 - TOP), (SIDE, 1), (1 - SIDE, 1), (1, 1 - TOP), (1, 0.62), (0.80, 0.505), (1, 0.38), (1, TOP), (1 - SIDE, 0), (SIDE, 0), (0, TOP), (0, 0.15)], [(0.45, 0.505), (0.80, 0.505)]]),
	"A": (SLIM, [[(0, 0), (0.36, 1), (0.64, 1), (1, 0)], [(0.10, 0.22), (0.90, 0.22)]]), "F": (SLIM, [[(0, 0), (0, 1), (1, 1)], [(0, 0.54), (0.72, 0.54)]]),
	"K": (SLIM, [[(0, 0), (0, 1)], [(1, 1), (0, 0.38)], [(0.34, 0.59), (1, 0)]]), "R": (SLIM, [[(0, 0), (0, 1), (1 - SIDE, 1), (1, 1 - TOP), (1, 0.44 + TOP), (1 - SIDE, 0.44), (0, 0.44)], [(0.50, 0.44), (1, 0)]]),
}
# The line that parts the two halves of Korea's roundel, from the middle out to a reader's right, in its radius (dvids8806637)
PARTING = [(0.16, 0.13), (0.40, 0.23), (0.64, 0.18), (0.86, 0.02), (0.99, -0.13)]


class Layer(chart.Chart):
	# A clear chart: its colours held as laid over black, with how solid each is
	def __init__(self, u0, u1, v0, v1, pixel, plus=False, worn=0.0):      # worn: how strong the chips along its panels' edges are
		super().__init__(u0, u1, v0, v1, pixel, (0, 0, 0), 0)
		self.tones, self.worn = TONES | COATS[plus], worn
		self.solid = Image.new("L", (self.width, self.height), 0)

	def lay(self, mask, at, colour, rough):
		super().lay(mask, at, colour, MATT if rough is None else rough)
		self.solid.paste(255, at, mask)

	def sample(self, u, v, texel):
		# Colour (linear), roughness and how solid, at places on it
		x, y = (np.asarray(u) - self.u0) / self.pixel, (np.asarray(v) - self.v0) / self.pixel
		inside = (x >= 0) & (y >= 0) & (x < self.width - 1.001) & (y < self.height - 1.001)
		x, y = np.where(inside, x, 0), np.where(inside, y, 0)
		i, j = x.astype(np.int32), y.astype(np.int32)
		f, g = (x - i).astype(np.float32), (y - j).astype(np.float32)
		if not hasattr(self, "pixels"):
			soft = ImageFilter.BoxBlur(max(texel / self.pixel - 1, 0) / 2)
			self.pixels, self.roughs = np.dstack([np.asarray(self.image.filter(soft)), np.asarray(self.solid.filter(soft))]), np.asarray(self.rough.filter(soft))
		out, rough = np.zeros((len(x), 4), np.float32), np.zeros(len(x), np.float32)
		for a, b, w in ((0, 0, (1 - f) * (1 - g)), (1, 0, f * (1 - g)), (0, 1, (1 - f) * g), (1, 1, f * g)):
			out += self.pixels[j + b, i + a] * w[:, None]
			rough += self.roughs[j + b, i + a] * w
		solid = np.where(inside, out[:, 3] / 255, 0)
		k = np.maximum(out[:, 3:], 1e-3) / 255
		coded = np.clip(out[:, :3] / k, 0, 255)
		low = coded.astype(np.int32)
		high = np.minimum(low + 1, 255)
		colour = chart.DECODE[low] + (chart.DECODE[high] - chart.DECODE[low]) * (coded - low)
		return colour, np.clip(rough / (255 * k[:, 0]), 0, 1), solid


def along(points, pitch, closed=False):
	# Places evenly along a line, near a pitch apart, and the way it runs at each
	p = np.asarray(points, float)
	if closed:
		p = np.vstack([p, p[:1]])
	run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	n = max(int(round(run[-1] / pitch)), 1)
	t = np.arange(n + (not closed)) * run[-1] / n
	at = np.stack([np.interp(t, run, p[:, k]) for k in (0, 1)], -1)
	k = np.clip(np.searchsorted(run, t, side="right") - 1, 0, len(p) - 2)
	way = (p[k + 1] - p[k]) / np.maximum(np.linalg.norm(p[k + 1] - p[k], axis=1), 1e-6)[:, None]
	return at, way


def curved(points, closed=False, each=10):
	# A smooth line through points (centripetal Catmull-Rom)
	p = np.asarray(points, float)
	if len(p) < 3:
		return p
	q = np.vstack([p[-1:], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
	out = []
	for a, b, c, d in zip(q[:-3], q[1:-2], q[2:-1], q[3:]):
		t = np.cumsum([0, *(max(np.linalg.norm(y - x), 1e-6) ** 0.5 for x, y in ((a, b), (b, c), (c, d)))])
		u = np.linspace(t[1], t[2], each, endpoint=False)[:, None]
		one, two, three = ((t[k + 1] - u) / (t[k + 1] - t[k]) * x + (u - t[k]) / (t[k + 1] - t[k]) * y for k, (x, y) in enumerate(((a, b), (b, c), (c, d))))
		four, five = (t[2] - u) / (t[2] - t[0]) * one + (u - t[0]) / (t[2] - t[0]) * two, (t[3] - u) / (t[3] - t[1]) * two + (u - t[1]) / (t[3] - t[1]) * three
		out.append((t[2] - u) / (t[2] - t[1]) * four + (u - t[1]) / (t[2] - t[1]) * five)
	return np.vstack([*out, q[-2:-1]]) if not closed else np.vstack(out)


def turned(points, turn):
	c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
	return np.asarray(points, float) @ np.array([[c, s], [-s, c]])


class Pen:
	# Draws a group's marks on a layer. view: how lettering lies on it; side: -1
	# draws the group reflected across the middle
	def __init__(self, layer, view, side=1):
		self.c, self.view, self.side = layer, view, side
		self.hand = -1 if view == "right" else 1          # which way a reader's right runs along the stations
		self.up = -1 if view == "below" else 1            # which way a reader's up runs across them

	def at(self, points):
		p = np.asarray(points, float)
		return p * [1, self.side] if self.view in ("top", "below") else p

	def off(self, middle, points, turn=0, squash=1):
		# Places given to a reader's right and up from a middle, the sign turned
		# anticlockwise; squash: how much of its height shows where the skin slopes away
		return self.at(middle) + turned(points, turn * self.side) * [self.hand, self.up * squash]

	def draw(self, mark):
		kind = next(iter(mark))
		getattr(self, kind)(mark[kind], **{k: v for k, v in mark.items() if k not in (kind, "guess")})

	# --- the coats, and what is drawn by its own places ---
	def coat(self, polygon, tone="coat", soft=0.5):
		# A coat of paint inside a line, its edge sprayed soft
		c = self.c
		mask = Image.new("L", (c.width, c.height), 0)
		p = (self.at(polygon) - [c.u0, c.v0]) / c.pixel
		ImageDraw.Draw(mask).polygon([tuple(q) for q in p.tolist()], fill=255)
		c.lay(mask.filter(ImageFilter.GaussianBlur(soft / c.pixel)), (0, 0), self.c.tones[tone], MATT)

	def line(self, points, width=0.13, tone="seam", alpha=0.62, smooth=False, closed=False):
		p = self.at(points)
		self.c.line(curved(p, closed) if smooth else p, width, self.c.tones[tone], alpha, 0.75, closed)

	def dots(self, points, pitch=1.15, size=0.30, tone="head", alpha=0.58, smooth=False, closed=False):
		p = self.at(points)
		self.heads(along(curved(p, closed) if smooth else p, pitch, closed)[0], size, tone, alpha, laid=True)

	def heads(self, points, size=0.3, tone="head", alpha=0.6, laid=False):
		# Fastener heads, each at its own place
		at, r = points if laid else self.at(points), size / 2 / self.c.pixel * chart.FINE

		def draw(mask, place):
			d = ImageDraw.Draw(mask)
			for x, y in place(at):
				if -r < x < mask.size[0] + r and -r < y < mask.size[1] + r:
					d.ellipse([x - r, y - r, x + r, y + r], fill=1)
		self.c.stamp((*(at.min(0) - size), *(at.max(0) + size)), draw, self.c.tones[tone], alpha, 0.55)

	def seam(self, points, pitch=1.15, both=True, inset=0.45, width=0.13, alpha=0.62, smooth=False):
		# A joint between two skins, a row of heads either side
		self.line(points, width, "seam", alpha, smooth)
		p = curved(self.at(points)) if smooth else self.at(points)
		at, way = along(p, pitch)
		side = np.stack([-way[:, 1], way[:, 0]], -1) * inset
		for s in (1, -1) if both else (1,):
			self.heads(at + side * s, 0.28, alpha=0.55, laid=True)

	def panel(self, corners, radius=0.0, width=0.13, alpha=0.62, pitch=1.15, inset=0.42, heads=True):
		(a, b), (c, d) = self.at(corners)
		(a, c), (b, d) = sorted((a, c)), sorted((b, d))
		self.c.line(chart.box(a, c, b, d, radius), width, self.c.tones["seam"], alpha, 0.75, True)
		self.chipped(chart.box(a, c, b, d, radius))
		if heads:      # they stand inside the seam
			at, _ = along(chart.box(a + inset, c - inset, b + inset, d - inset, max(radius - inset, 0)), pitch, True)
			self.heads(at, 0.28, alpha=0.55, laid=True)

	def hatch(self, points, width=0.13, alpha=0.62, pitch=1.15, inset=0.42, heads=True):
		# A panel of any outline, its heads inside
		p = self.at(points)
		self.c.line(p, width, self.c.tones["seam"], alpha, 0.75, True)
		self.chipped(p)
		if not heads:
			return
		area = np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
		at, way = along(p, pitch, True)
		self.heads(at + np.stack([-way[:, 1], way[:, 0]], -1) * inset * np.sign(area), 0.28, alpha=0.55, laid=True)

	def chipped(self, points):
		# Paint gone from a panel's edges where hands and tools have been, to the primer and the metal (dvids297264)
		if self.c.worn <= 0:
			return
		at, way = along(points, 0.9, True)
		rng = np.random.default_rng(int(abs(at[:, 0].sum() * 91 + at[:, 1].sum() * 173)) % (1 << 31))
		patchy = np.convolve(np.tile(rng.random(len(at)), 3), np.ones(5) / 5, "same")[len(at) : 2 * len(at)]
		for k in np.flatnonzero(patchy > 0.66):
			long, off = rng.uniform(0.2, 1.3), np.array([-way[k, 1], way[k, 0]]) * rng.normal(0, 0.07)
			self.c.line(np.array([at[k] + off, at[k] + off + way[k] * long]), rng.uniform(0.05, 0.13), self.c.tones["chip"], self.c.worn * rng.uniform(0.4, 1), 0.6)

	def port(self, middle, size, pitch=1.0):
		# An oval access plate: its seam and the heads inside
		a, b = size
		self.c.line(chart.ellipse(*self.at(middle), a, b), 0.10, self.c.tones["seam"], 0.55, 0.75, True)
		self.heads(along(chart.ellipse(*self.at(middle), max(a - 0.42, 0.2), max(b - 0.42, 0.2)), pitch, True)[0], 0.28, alpha=0.55, laid=True)

	def fill(self, polygon, tone="seam", alpha=1.0, smooth=False):
		p = self.at(polygon)
		self.c.fill([curved(p, True) if smooth else p], self.c.tones[tone], alpha, MATT)

	def disc(self, middle, radius, tone="seam", alpha=0.8, squash=1):
		self.c.fill([chart.ellipse(*self.at(middle), radius, radius * squash)], self.c.tones[tone], alpha, MATT)

	def ring(self, middle, radius, width=0.12, tone="seam", alpha=0.6, squash=1):
		self.c.line(chart.ellipse(*self.at(middle), radius, radius * squash), width, self.c.tones[tone], alpha, 0.75, True)

	def strokes(self, paths, at, width=0.2, tone="ink", alpha=0.8, turn=0, smooth=False):
		# A hand's strokes, each through places to a reader's right and up from its middle
		for path in paths:
			self.c.line(self.off(at, curved(path) if smooth else path, turn), width, self.c.tones[tone], alpha, MATT)

	def stencil(self, steps, at, tone, alpha=1.0, turn=0, squash=1):
		# Polygons laid (1) and taken away again (0) by turns, then painted at once
		laid = [(self.off(at, p, turn, squash), k) for p, k in steps]
		every = np.vstack([p for p, _ in laid])

		def draw(mask, place):
			d = ImageDraw.Draw(mask)
			for p, k in laid:
				d.polygon(place(p), fill=k)
		self.c.stamp((*every.min(0), *every.max(0)), draw, self.c.tones[tone], alpha, MATT)

	# --- lettering ---
	def mask(self, picture, middle, wide, high, tone, alpha, turn=0, squash=1):
		# A picture of lettering laid with its middle at a place, a reader's way up
		c = self.c
		m = picture.resize((max(int(round(wide / c.pixel)), 1), max(int(round(high / c.pixel)), 1)), Image.LANCZOS)
		if turn:
			m = m.rotate(turn * self.side, Image.BICUBIC, expand=True)
		if squash != 1:
			m = m.resize((m.width, max(int(round(m.height * squash)), 1)), Image.LANCZOS)
		if self.hand < 0:
			m = m.transpose(Image.FLIP_LEFT_RIGHT)
		if self.up > 0:
			m = m.transpose(Image.FLIP_TOP_BOTTOM)
		m = m.point(lambda v: int(v * alpha))
		u, v = self.at(middle)
		c.lay(m, (int(round((u - c.u0) / c.pixel - m.width / 2)), int(round((v - c.v0) / c.pixel - m.height / 2))), self.c.tones[tone], MATT)

	def text(self, words, at, height, wide=None, tone="ink", alpha=0.8, turn=0, font="plain", squash=1):
		picture, scale = chart.lettering(words, height, FONTS[font])
		box = picture.getbbox()
		k = wide / ((box[2] - box[0]) * scale) if wide else 1
		self.mask(picture, at, picture.width * scale * k, picture.height * scale, tone, alpha, turn, squash)

	def figures(self, words, at, height, wide, tone="ink", alpha=0.95, turn=0, pen=0.145, squash=1, style=None):
		# A serial in block figures, in strokes of an even width
		letters = STROKES | (KOREAN if style == "korea" else {})
		size, edge = 400, 0.2
		widths = [letters[c][0] if c == "1" else letters[c][0] + pen for c in words]
		grow = 1.0
		gap = (wide / height - sum(widths)) / max(len(words) - 1, 1)
		if gap < 0.6 * pen and len(words) > 1:      # narrow figures close up instead
			gap = 0.9 * pen
			grow = (wide / height - gap * (len(words) - 1)) / sum(widths)
		picture = Image.new("L", (int((wide / height + 2 * edge) * size), int((1 + 2 * edge) * size)), 0)
		d, x, r = ImageDraw.Draw(picture), edge, pen * size / 2
		for c, w in zip(words, widths):
			w *= grow
			for path in letters[c][1]:
				run = [((x + pen / 2 + p[0] * (w - pen)) * size if c != "1" else (x + w / 2) * size, (edge + pen / 2 + (1 - pen) * (1 - p[1])) * size) for p in path]
				d.line(run, fill=255, width=int(pen * size), joint="curve")
				for q in run[1:-1]:
					d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=255)
				for q, n in ((run[0], run[1]), (run[-1], run[-2])):      # square ends, half a pen past
					way = np.subtract(q, n) / max(np.linalg.norm(np.subtract(q, n)), 1e-6)
					d.line([q, tuple(np.add(q, way * r))], fill=255, width=int(pen * size))
			x += w + gap
		self.mask(picture, at, wide + 2 * edge * height, height * (1 + 2 * edge), tone, alpha, turn, squash)

	def lines(self, words, at, height, tone="ink", alpha=0.7, step=1.75, turn=0):
		for k, one in enumerate(words):
			self.text(one, self.back(self.off(at, [0, ((len(words) - 1) / 2 - k) * step * height], turn)), height, tone=tone, alpha=alpha, turn=turn)

	def back(self, place):
		return np.asarray(place) * [1, self.side] if self.view in ("top", "below") else place

	# --- signs ---
	def taegeuk(self, middle, radius, tone="mark", turn=0, squash=1, alpha=1.0):
		# Korea's roundel in one tone: the disc parted by a thin line left bare, and three bars each side
		r = radius
		line = curved([(-x * r, -y * r) for x, y in PARTING[::-1]] + [(0, 0)] + [(x * r, y * r) for x, y in PARTING])
		way = np.gradient(line, axis=0)
		side = np.stack([-way[:, 1], way[:, 0]], -1) / np.linalg.norm(way, axis=1)[:, None] * 0.022 * r
		bars = [([(s * 1.12 * r, y * r - 0.08 * r), (s * 2.13 * r, y * r - 0.08 * r), (s * 2.13 * r, y * r + 0.08 * r), (s * 1.12 * r, y * r + 0.08 * r)], 1) for s in (-1, 1) for y in (0.32, 0, -0.32)]
		self.stencil([*bars, (chart.ellipse(0, 0, r, count=96), 1), (np.vstack([line + side, (line - side)[::-1]]), 0)], middle, tone, alpha, turn, squash)

	def roundel(self, middle, radius, inner):
		self.disc(middle, radius, "green", 1.0)
		self.disc(middle, inner, "white", 1.0)

	def flag(self, corners, hoist, tone="mark"):
		# Pakistan's flag in grey and white: the hoist's stripe, crescent and star
		(a, top), (b, low) = np.asarray(corners, float)
		self.fill([[a, top], [b, top], [b, low], [a, low]], tone, 1.0)
		self.fill([[a, top], [hoist, top], [hoist, low], [a, low]], "white", 1.0)
		x, y = (hoist + b) / 2 - 0.5, (top + low) / 2 - 0.1
		moon, bite = chart.ellipse(x, y, 3.58, count=96), chart.ellipse(x + 0.99, y + 0.59, 3.23, count=96)
		t = np.radians(42 + 36 * np.arange(10))
		points = np.stack([np.cos(t), np.sin(t)], -1) * np.where(np.arange(10) % 2, 0.45, 1.1)[:, None] + [x + 2.15, y + 2.0]

		def draw(mask, place):
			d = ImageDraw.Draw(mask)
			d.polygon(place(moon), fill=1)
			d.polygon(place(bite), fill=0)
			d.polygon(place(points), fill=1)
		self.c.stamp((x - 4, y - 4, x + 4, y + 4), draw, self.c.tones["white"], 1.0, MATT)

	def rescue(self, points, words, height, wide=None, tone="pale", alpha=0.8):
		self.c.line(self.at(points), 0.28, self.c.tones[tone], alpha, MATT, True)
		self.text("RESCUE", words, height, wide, tone, alpha)

	def triangle(self, corners, tone="pale", letters="skin", alpha=0.85, over="DANGER"):
		# The ejection seat's warning, a word over it or none
		p = np.asarray(corners, float)
		self.c.fill([self.at(p)], self.c.tones[tone], alpha, MATT)
		wide, middle, tall = np.ptp(p[:, 0]), (p[:, 0].min() + p[:, 0].max()) / 2, np.ptp(p[:, 1])
		top = p[:, 1].max()
		if over:
			self.text(over, (middle, top + 0.09 * wide), 0.075 * wide, tone=tone, alpha=alpha)
		for k, one in enumerate(("EJECTION", "SEAT")):
			self.text(one, (middle, top - tall * (0.20 + 0.20 * k)), 0.085 * wide, tone=letters, alpha=0.8)

	def lead(self, stations, half, hook, tone="tape", width=1.1):
		# The marks that lead a tanker's boom to the receptacle: bars across, their
		# ends turned aft, joined along the middle
		for s, h, k in zip(stations, half, hook if isinstance(hook, list) else [hook] * len(stations)):
			self.c.line(np.array([[s + k, h - 1.6], [s, h], [s, -h], [s + k, -h + 1.6]] if k else [[s, h], [s, -h]]), width, self.c.tones[tone], 0.9, MATT)
		self.c.line(np.array([[stations[0], 0], [stations[-1], 0]]), width, self.c.tones[tone], 0.9, MATT)


CORE = ("turbine", "rotor", "strut", "flange", "holder")      # what stands in the tailpipe
PIPE = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["aft"]["tailpipe"]
BODY = {"body", "radome", "fore", "pane", "plate", "intake", "duct", "housing", "shelf", "brake", "swelling", "glove", "gun", "blister", "chin", "vent", "scoop", "mast", "wedge", "slicer", "blade", "outlet", "light", "slot", "strip", "spine", "vane"}
REGIONS = {k: "body" for k in BODY} | {k: "wing" for k in ("box", "tip", "slat", "flaperon", "horn")} | {k: "fin" for k in ("fin", "rudder", "fairing", "chute")} | {"stabilator": "tail", "ventral": "ventral", "conformal": "conformal"}


def region(island):
	# Which region of the skin an island is, or None for one that bears no marks
	head = island.split(".")[0]
	if head in ("tank_5", "pylon_5"):     # no photo reads a mark on them
		return None
	for word in ("tank", "pylon", "rail"):
		if head.startswith(word + "_"):
			return word
	return REGIONS.get(head)


def layers(plus, wanted=None):
	# {(region, view): Layer} of a version's marks, those wanted
	document, out = json.loads((HERE / "markings.json").read_text()), {}
	for group in document["groups"]:
		if group.get("version", "both") not in ("both", "pakistan" if plus else "korea"):
			continue
		for view in group["view"]:
			key = (group["region"], view)
			if wanted is not None and key not in wanted:
				continue
			if key not in out:
				out[key] = Layer(*FIELDS[key], plus, WORN.get(key, 0))
			for side in (1, -1) if group.get("mirror") else (1,):
				pen = Pen(out[key], view, side)
				for mark in group["marks"]:
					pen.draw(mark)
	return out


def viewed(p, n, regions):
	# Which way each place's skin is looked at. The body's sides are read square on
	# as far aft as the canopy's fairing, where they stand steep, and from above
	# behind it, where they slope
	port = np.where(np.abs(n[:, 1]) > 0.05, n[:, 1] < 0, p[:, 1] < 0)
	out = np.where(port, "left", "right").astype("<U5")
	flat = np.isin(regions, ("wing", "tail"))
	out[flat] = np.where(n[flat, 2] > 0, "top", "below")
	body = regions == "body"
	out[body & (n[:, 2] > np.where(p[:, 0] < 224, 0.80, 0.22)) & (p[:, 2] > 95.5)] = "top"
	out[body & (n[:, 2] < -0.70)] = "below"
	tank = regions == "conformal"
	out[tank] = np.where(p[tank, 1] < 0, "left", "right")
	return out


class Paint:
	# The colour and surface of places on the model: origin, the model's in the
	# working frame; finishes: {name: (linear colour, roughness, metalness)}
	def __init__(self, origin, finishes, plus=False):
		coats = {"paint": (COATS[plus]["skin"], MATT, 0), "radome": (RADOME[plus], 0.52, 0), "duct": (DUCT[plus], 0.55, 0), "tank": (GREYS["36375"], MATT, 0), "launcher": (GREYS["36375"], MATT, 0)}
		self.origin, self.finishes, self.plus, self.sheet, self.layers = np.asarray(origin, float), finishes | coats, plus, None, {}

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing):
		p = np.stack([-where[:, 0], -where[:, 1], where[:, 2]], -1) / 0.0254 + self.origin
		n = np.stack([-facing[:, 0], -facing[:, 1], facing[:, 2]], -1).astype(np.float32)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours = np.array([self.finishes[k][0][:3] for k in names], np.float32)
		surfaces = np.array([self.finishes[k][1:] for k in names], np.float32)
		base, surface = colours[finish], surfaces[finish].copy()
		if all(names[k].startswith(("pit_", "crew_")) for k in np.unique(finish)):
			return self.furnished(p, base, surface, np.array(names)[finish])
		is_ = lambda *which: np.isin(finish, [names.index(k) for k in which if k in names])
		regions = np.array([region(i) or "" for i in islands])[island]
		if sheet != self.sheet:
			self.sheet, self.layers = sheet, layers(self.plus, {k for k in FIELDS if k[0] in set(filter(None, (region(i) for i in islands)))})
		base[is_("radome") & (p[:, 0] > 200)] = TONES["patch"]      # the aerial's cover on the spine, pale on both (dvids4300957, paf10801above)
		skin, views = is_(*MARKED) | (is_("bare") & (regions == "body") & (p[:, 0] > 505)), viewed(p, n, regions)
		for (place, view), layer in self.layers.items():
			k = np.flatnonzero(skin & (regions == place) & (views == view))
			if not len(k):
				continue
			colour, rough, solid = layer.sample(p[k, 0], p[k, 2] if view in ("left", "right") else p[k, 1], texel / 25.4)
			base[k] += (colour - base[k]) * solid[:, None]
			surface[k, 0] += (rough - surface[k, 0]) * solid
		base, surface = self.weathered(p, n, base, surface, regions, np.array([i.split(".")[0] for i in islands])[island], is_)
		return np.clip(base, 0, 1), np.clip(surface, 0.05, 1)

	def weathered(self, p, n, base, surface, regions, heads, is_):
		# Each finish's unevenness in service: a mottle, streaks the air drew aft, touched-up patches, and the dirt and soot where the photos show them
		s, y, z = p.T
		large, small, grain = chart.noise(p, 16, 3) - 0.5, chart.noise(p, 3.4, 3) - 0.5, chart.noise(p, 0.28, 2) - 0.5
		streak = chart.noise(p * [0.09, 1, 1], 1.8, 3) - 0.5
		painted, skin = is_(*PAINTED), is_(*MARKED)
		shade = np.where(painted, 1 + 0.13 * large + 0.09 * small + 0.04 * grain, 1 + 0.22 * large + 0.20 * small + 0.10 * grain)
		shade = np.where(skin, shade + (0.12 + 0.20 * np.clip(n[:, 2] * 1.6, 0, 1) * (regions == "body") * chart.step(s, 230, 290)) * streak, shade)
		base = base * shade[:, None].astype(np.float32)
		surface[:, 0] += 0.10 * small + 0.06 * large
		wipe = lambda weight, tone, k: base.__iadd__((np.asarray(tone, np.float32) - base) * (np.clip(weight, 0, 1) * k)[:, None])
		body, below, above = skin & (regions == "body"), np.clip(-n[:, 2], 0, 1), np.clip(n[:, 2], 0, 1)
		# touched-up paint: patches a shade fresher or paler, their edges plain (dvids4300957, dvids9883734)
		patch = chart.noise(p + 40, 9, 2)
		wipe(skin * chart.step(patch, 0.60, 0.62) * (0.4 + small), base.mean(0) * 0.8, 0.10)
		# the belly behind the wheel wells, oiled and browned (dvids9357477, dvids8702274)
		wipe(body * chart.step(below, 0.30, 0.8) * chart.step(s, 340, 380) * np.clip(0.45 + 0.5 * small + 2.0 * streak, 0, 1), (0.085, 0.078, 0.066), 0.28 if self.plus else 0.45)
		wipe(body * chart.step(below, 0.35, 0.8) * chart.step(s, 440, 452) * np.exp(-((y / 3.0) ** 2)), (0.05, 0.047, 0.042), 0.6)
		# the gun's smoke behind its port, and the vents'
		wipe(body * (y < 0) * (s > 176) * np.exp(-np.maximum(s - 186, 0) / 26) * np.exp(-(((z - 105.5) / 3.2) ** 2)) * (0.65 + streak), TONES["soot"], 0.45)
		wipe(body * (y < 0) * (s > 262) * np.exp(-np.maximum(s - 262, 0) / 14) * np.exp(-(((z - 105.5) / 2.2) ** 2)) * (0.6 + streak), TONES["soot"], 0.35)
		# the vents' soot either side of the fin, and rust-brown stains outboard of it (dvids297264)
		wipe(body * (n[:, 2] > 0.2) * chart.step(s, 456, 466) * chart.step(-s, -497, -486) * np.exp(-(((np.abs(y) - 18) / 9) ** 2)) * np.clip(0.45 + 2.2 * streak + small, 0, 1), (0.085, 0.070, 0.056), 0.50)
		wipe(body * (n[:, 2] > 0.2) * np.exp(-(((s - 404) / 6) ** 2) - (((np.abs(y) - 35.5) / 4) ** 2)) * np.clip(0.4 + 2.5 * streak, 0, 1), TONES["tan"], 0.28)
		# the hot end browns the skin ahead of the bare ring (dvids7594415)
		wipe(body * chart.step(s, 455, 512) * chart.step(np.hypot(y, z - 100) - 14, 0, 4) * np.clip(0.40 + 2.0 * streak + 0.4 * small, 0, 1), (0.090, 0.082, 0.070), 0.18 if self.plus else 0.30)
		# grime under the fin and at the rudder's foot (dvids297264, dvids2377210)
		if (regions == "fin").any():
			fin = skin * (regions == "fin")
			foot, down = fin * (heads == "fairing"), chart.noise(np.stack([s, 0 * y, z * 0.12], -1), 1.7, 3) - 0.5
			wipe(foot * np.exp(-np.maximum(z - 126, 0) / 3.0) * chart.step(s, 430, 480) * (0.8 + streak + down), TONES["soot"], 0.75)
			wipe(foot * chart.step(s, 462, 505) * np.clip(0.50 + 2.4 * down + 0.8 * small, 0, 1), (0.085, 0.078, 0.064), 0.55 if not self.plus else 0.35)
			wipe(foot * np.exp(-np.abs(s - 444.3) / 0.9) * (0.7 + 2 * down), TONES["soot"], 0.45)
			hinge = 499.3 + (z - 147) * 0.655
			wipe(fin * chart.step(s - hinge, -0.5, 1.5) * np.exp(-np.maximum(z - 147, 0) / 3.2) * (z > 146.6) * (0.75 + streak), (0.062, 0.056, 0.048), 0.65)
			wipe(fin * np.exp(-np.abs(s - hinge) / 1.0) * (z > 146) * (0.7 + 1.5 * small), (0.10, 0.09, 0.075), 0.35)
			if not self.plus:
				wipe(fin * chart.step(s, 516, 519) * (z < 146) * (0.6 + 2 * small), (0.07, 0.064, 0.056), 0.45)
		# wings and tailplanes: oil and rubber drawn aft from the hinges
		flat = np.isin(regions, ("wing", "tail"))
		if flat.any():
			hinge = np.where(regions == "wing", 379.7 + (np.abs(y) - 53) * 0.158, 1e6)
			wipe(skin * flat * (s > hinge) * np.exp(-np.maximum(s - hinge, 0) / 9) * np.clip(2.6 * chart.noise(np.stack([s * 0.05, y, 0 * y], -1), 2.4, 2) - 1.25, 0, 1), TONES["soot"], 0.55)
			wipe(skin * flat * np.exp(-np.abs(s - hinge) / 0.8), TONES["soot"], 0.30)
		# the radome's rain-worn tip
		wipe(is_("radome") * chart.step(-s, -14, 2) * (0.5 + small), (0.07, 0.068, 0.064), 0.5)
		hot = np.isin(heads, ("petal", "lip", "throat", "liner", "nozzle", *CORE))
		if hot.any():
			self.heated(p, n, base, surface, heads, large, small, grain)
		ring = is_("bare") & (heads == "housing")
		wipe(ring * np.clip(0.30 + 1.3 * large + 1.2 * small + streak, 0, 1), (0.13, 0.12, 0.105), 0.28)
		wipe(ring * (np.exp(-np.abs(s - 514.4) / 0.5) + np.exp(-np.abs(s - 525.5) / 0.7)), TONES["soot"], 0.6)
		tyre = is_("tyre")
		if tyre.any():
			wipe(tyre * np.clip(0.35 + 1.4 * small, 0, 1), (0.075, 0.070, 0.060), 0.6)
		wheel = is_("wheel", "brake", "gear", "bay")
		if wheel.any():      # hydraulic oil and brake dust
			wipe(wheel * np.clip(1.8 * small + 0.6 * large + 0.12, 0, 1), (0.16, 0.13, 0.09), 0.45)
		return base, surface

	def furnished(self, p, base, surface, worn):
		# The cockpit and the pilot as seen from outside: cloth its weave and its folds, painted metal its scuffs and dust
		large, small, grain = chart.noise(p, 5, 3) - 0.5, chart.noise(p, 1.1, 3) - 0.5, chart.noise(p, 0.09, 1) - 0.5
		woven = np.isin(worn, (*(f"pit_{k}" for k in lining.WOVEN), "crew_suit", "crew_vest", "crew_harness", "crew_glove"))
		thread = np.sin(p[:, 0] * 48) * np.sin((p[:, 1] + p[:, 2]) * 48)
		shade = np.where(woven, 1 + 0.35 * large + 0.45 * small + 0.10 * thread, 1 + 0.16 * large + 0.18 * small + 0.12 * grain)
		base = base * shade[:, None].astype(np.float32)
		scuffed = ~woven & ~np.isin(worn, ("pit_dark", "pit_screen", "pit_lens", "pit_dial", "crew_visor", "crew_helmet"))
		base += (np.array([0.16, 0.155, 0.145], np.float32) - base) * (scuffed * chart.step(small, 0.17, 0.30) * 0.30)[:, None].astype(np.float32)
		surface[:, 0] += 0.12 * small
		return np.clip(base, 0, 1), np.clip(surface, 0.03, 1)

	def heated(self, p, n, base, surface, heads, large, small, grain):
		# The nozzle: dark leaves outside, the linkages' grey between their ends, and inside the flaps' tan ceramic, black
		# where they overlap and toward the throat (dvids297264, dvids5539364)
		s, r = p[:, 0], p[:, 1:] - [0, 1] * np.stack([0 * p[:, 0], 99.7 + (p[:, 0] - 526) * 0.0214], -1)
		around = np.degrees(np.arctan2(r[:, 1], r[:, 0]))
		turn = ((around - 90) / 24) % 1 * 2 - 1      # -1 to 1 across a leaf, whose edges meet at the top
		half = ((around - 90) / 24 + 0.5) % 1 * 2 - 1      # and across an inner flap, half a step round
		inward = (n[:, 1:] * r).sum(1) < 0
		streak = chart.noise(np.stack([s * 0.07, around * 0.34, 0 * s], -1), 0.8, 3) - 0.5
		def lay(where, tone, rough, metal, mottle):
			base[where] = np.asarray(tone, np.float32) * np.clip(mottle, 0.2, 2)[where, None]
			surface[where] = np.stack([np.clip(rough + 0.15 * small, 0.2, 1), np.full(len(s), metal)], -1)[where]
		leaf = (heads == "petal") & ~inward
		width = np.interp(s, [526, 540, 549.3, 551.3], [1, 1, 0.62, 0.56])
		lay(heads == "petal", (0.050, 0.048, 0.046), 0.58, 0.35, 1 + 0.5 * large + 0.6 * streak + 0.2 * small)
		edge = leaf * np.exp(-np.clip(width - np.abs(turn), 0, 2) / 0.035)
		base += (np.array([0.13, 0.125, 0.115], np.float32) - base) * (edge * (0.55 + streak))[:, None].clip(0, 1).astype(np.float32)
		worn = leaf * chart.step(s, 546, 551) * np.clip(0.4 + 2 * small, 0, 1)
		base += (np.array([0.11, 0.098, 0.082], np.float32) - base) * worn[:, None].astype(np.float32) * 0.5
		lip = heads == "lip"
		lay(lip & ~inward, (0.135, 0.130, 0.122), 0.5, 0.6, 1 + 0.6 * small + 0.4 * streak)
		blocks = lip & ~inward & (np.abs(np.abs(half) - 0.22) < 0.09) & (s > 547.5) & (s < 551.5)
		base[blocks] *= 0.35
		rows = lip & ~inward & ((np.abs(s - 547.2) < 0.18) | (np.abs(s - 551.9) < 0.18))
		base[rows] *= 0.45
		tan = lip & inward
		lay(tan, (0.215, 0.165, 0.108), 0.85, 0.0, 1 + 0.55 * streak + 0.35 * small + 0.07 * np.sin(s * 7.5))
		deep = np.clip((553 - s) / 17, 0, 1)      # 0 at the lip, 1 at the throat
		burnt = tan * np.clip(chart.step(np.abs(half) + 0.9 * streak, 0.95 - 0.5 * deep, 1.05 - 0.35 * deep) + 0.55 * deep ** 2, 0, 1)
		base += (np.array([0.016, 0.015, 0.014], np.float32) - base) * (burnt * 0.92)[:, None].astype(np.float32)
		# ahead of the lip 15 flaps and 15 seals of dark metal, then the liner's ceramic, sand at its rim and sooted in a
		# band and toward the flame, and past the flameholder the turbine
		pipe, throat = PIPE, heads == "throat"
		lay(throat, (0.037, 0.032, 0.026), 0.6, 0.3, 1 + 0.9 * streak + 0.5 * small + 0.4 * large)
		strip = np.abs((around / 12 + 0.5) % 1 - 0.5) * 12 * np.pi / 180 * np.hypot(r[:, 0], r[:, 1])      # inches from the nearest edge between them
		base += (np.array([0.006, 0.006, 0.006], np.float32) - base) * (throat * np.clip(np.exp(-strip / 0.12) + chart.step(-s, -523.2, -522.0), 0, 1) * 0.85)[:, None].astype(np.float32)
		lined = heads == "liner"
		if lined.any():
			at, tones = [row[0] for row in pipe["tones"]], np.array([row[1] for row in pipe["tones"]])
			lay(lined, (1, 1, 1), 0.85, 0.0, 1 + 0.35 * streak + 0.25 * small + 0.25 * large)
			base[lined] *= np.stack([np.interp(s[lined], at, tones[:, k]) for k in range(3)], -1).astype(np.float32)
			lips = np.array(pipe["liner"]["lips"])
			past = s[:, None] - lips[None]
			past = np.where(past > 0, past, 99).min(1)      # how far aft of the last step
			base[lined] *= (1 - 0.55 * np.exp(-past / 0.22))[lined, None].astype(np.float32)
			flute = np.abs((around / 12) % 1 - 0.5) * 2 > 0.55
			base[lined & flute & (s > pipe["liner"]["rim"] - 1.1)] *= 0.62
		for head, tone, rough, metal in (("turbine", (0.045, 0.038, 0.031), 0.6, 0.5), ("rotor", (0.085, 0.068, 0.052), 0.5, 0.5), ("strut", (0.21, 0.19, 0.165), 0.45, 0.6), ("flange", (0.27, 0.25, 0.225), 0.4, 0.8), ("holder", (0.055, 0.047, 0.039), 0.6, 0.4)):
			lay(heads == head, tone, rough, metal, 1 + 0.6 * streak + 0.4 * small)


if __name__ == "__main__":
	for (place, view), layer in layers("--plus" in sys.argv).items():
		mixed = np.asarray(layer.image).astype(float) + np.array(layer.bytes(layer.tones["skin"])) * (1 - np.asarray(layer.solid)[..., None] / 255.0)
		picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8))
		if view != "below":
			picture = picture.transpose(Image.FLIP_TOP_BOTTOM)
		if view == "right":
			picture = picture.transpose(Image.FLIP_LEFT_RIGHT)
		picture.save(Path(sys.argv[1]) / f"{place}-{view}.png")
		print(place, view, picture.size)
