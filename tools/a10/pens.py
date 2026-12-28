# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the A-10's marks are drawn with: a clear flat layer for each way a part of the skin is looked at, and a pen that lays
# seams, fastener heads, stencils and insignia on it in the jet's own inches. From the F-16's paint.py. numpy and Pillow only.
import math, os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import chart

LETTERS = os.environ.get("FONTS", "/usr/share/fonts/truetype")      # a machine that builds may lack a face: send it the folder
FONTS = {k: f"{LETTERS}/{v}" for k, v in {"plain": "dejavu/DejaVuSansCondensed-Bold.ttf", "slanted": "liberation/LiberationSans-BoldItalic.ttf", "narrow": "liberation/LiberationSansNarrow-Bold.ttf"}.items()}
MATT = 0.62
# Block figures as a pen's path in a box one high, its width beside it: the corners cut, after the services' stencil letters
CUT, WIDE = 0.13, 0.62
STROKES = {
	"0": (WIDE, [[(CUT, 0), (0, CUT), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, CUT), (1 - CUT, 0), (CUT, 0)]]),
	"1": (0.14, [[(0.5, 0), (0.5, 1)]]),
	"3": (WIDE, [[(0, 0.82), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, 0.60), (0.86, 0.52), (1, 0.44), (1, CUT), (1 - CUT, 0), (CUT, 0), (0, CUT), (0, 0.18)], [(0.35, 0.52), (0.86, 0.52)]]),
	"4": (WIDE + 0.03, [[(0.80, 0), (0.80, 1), (0.62, 1), (0, 0.36), (0, 0.27), (1.05, 0.27)]]),
	"5": (WIDE, [[(1, 1), (0, 1), (0, 0.57), (1 - CUT, 0.57), (1, 0.57 - CUT), (1, CUT), (1 - CUT, 0), (CUT, 0), (0, CUT), (0, 0.18)]]),
	"6": (WIDE, [[(1, 0.84), (1, 1 - CUT), (1 - CUT, 1), (CUT, 1), (0, 1 - CUT), (0, CUT), (CUT, 0), (1 - CUT, 0), (1, CUT), (1, 0.56 - CUT), (1 - CUT, 0.56), (0, 0.56)]]),
	"7": (WIDE, [[(0, 1), (1, 1), (1, 0.86), (0.36, 0)]]),
	"8": (WIDE, [[(CUT, 0), (0, CUT), (0, 0.42), (CUT, 0.52), (0, 0.62), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, 0.62), (1 - CUT, 0.52), (1, 0.42), (1, CUT), (1 - CUT, 0), (CUT, 0)], [(CUT, 0.52), (1 - CUT, 0.52)]]),
	"9": (WIDE, [[(1, 0.44), (CUT, 0.44), (0, 0.44 + CUT), (0, 1 - CUT), (CUT, 1), (1 - CUT, 1), (1, 1 - CUT), (1, CUT), (1 - CUT, 0), (CUT, 0), (0, CUT), (0, 0.16)]]),
	"A": (WIDE, [[(0, 0), (0, 0.80), (0.32, 1), (0.68, 1), (1, 0.80), (1, 0)], [(0, 0.38), (1, 0.38)]]),
	"D": (0.50, [[(0, 0), (0, 1)], [(0, 1), (1 - CUT * 1.4, 1), (1, 1 - CUT), (1, CUT), (1 - CUT * 1.4, 0), (0, 0)]]),
	"M": (0.85, [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0.05, 0.94), (0.48, 0), (0.52, 0), (0.95, 0.94)]]),
	"F": (WIDE - 0.04, [[(0, 0), (0, 1), (1, 1)], [(0, 0.54), (0.8, 0.54)]]),
	"T": (WIDE, [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]]),
}


class Layer(chart.Chart):
	# A clear chart: its colours held as laid over black, with how solid each is
	def __init__(self, u0, u1, v0, v1, pixel, tones, worn=0.0):      # tones: {name: linear colour}; worn: how strong the chips along its panels' edges are
		super().__init__(u0, u1, v0, v1, pixel, (0, 0, 0), 0)
		self.tones, self.worn = tones, worn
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
	def coat(self, polygon, tone="coat", soft=0.5, alpha=1.0):
		# A coat of paint inside a line, its edge sprayed soft
		c = self.c
		mask = Image.new("L", (c.width, c.height), 0)
		p = (self.at(polygon) - [c.u0, c.v0]) / c.pixel
		ImageDraw.Draw(mask).polygon([tuple(q) for q in p.tolist()], fill=255)
		c.lay(mask.filter(ImageFilter.GaussianBlur(soft / c.pixel)).point(lambda v: int(v * alpha)), (0, 0), self.c.tones[tone], MATT)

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
		# Paint gone from a panel's edges where hands and tools have been, to the primer and the metal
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

	def figures(self, words, at, height, wide, tone="ink", alpha=0.95, turn=0, pen=0.145, squash=1):
		# A serial in block figures, in strokes of an even width
		size, edge = 400, 0.2
		widths = [STROKES[c][0] if c == "1" else STROKES[c][0] + pen for c in words]
		grow = 1.0
		gap = (wide / height - sum(widths)) / max(len(words) - 1, 1)
		if gap < 0.6 * pen and len(words) > 1:      # narrow figures close up instead
			gap = 0.9 * pen
			grow = (wide / height - gap * (len(words) - 1)) / sum(widths)
		picture = Image.new("L", (int((wide / height + 2 * edge) * size), int((1 + 2 * edge) * size)), 0)
		d, x, r = ImageDraw.Draw(picture), edge, pen * size / 2
		for c, w in zip(words, widths):
			w *= grow
			for path in STROKES[c][1]:
				run = [((x + pen / 2 + p[0] * (w - pen)) * size if c != "1" else (x + w / 2) * size, (edge + pen / 2 + (1 - pen) * (1 - p[1])) * size) for p in path]
				d.line(run, fill=255, width=int(pen * size), joint="curve")
				for q in run[1:-1]:
					d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=255)
				if run[0] == run[-1]:      # a closed one has no ends
					q = run[0]
					d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=255)
					continue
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
	def star(self, middle, radius, tone="insignia", turn=0, squash=1, alpha=1.0):
		# The US insignia in one tone (MIL-STD-2161's low visibility form): the disc
		# and the bars' border laid, the star and the bars' middles left bare
		t = np.radians(90 + 36 * np.arange(10))
		points = np.stack([np.cos(t), np.sin(t)], -1) * np.where(np.arange(10) % 2, 0.381966, 1.0)[:, None] * radius
		rim, high = radius / 8, math.sin(math.radians(18)) * radius
		box = lambda a, c, b, d: [(a, b), (c, b), (c, d), (a, d)]
		low = high - radius / 2
		steps = [(box(-2 * radius - rim, 2 * radius + rim, low - rim, high + rim), 1), (box(-2 * radius, 2 * radius, low, high), 0)]
		third = (high - low) / 3
		steps += [(box(-2 * radius, 2 * radius, low + third, high - third), 1), (chart.ellipse(0, 0, radius + rim), 1), (points, 0)]
		self.stencil(steps, middle, tone, alpha, turn, squash)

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

	def rescue(self, points, words, height, tone="pale", alpha=0.8):
		self.c.line(self.at(points), 0.28, self.c.tones[tone], alpha, MATT, True)
		self.text("RESCUE", words, height, tone=tone, alpha=alpha)

	def triangle(self, corners, tone="pale", letters="skin", alpha=0.85):
		# The ejection seat's warning
		p = np.asarray(corners, float)
		self.c.fill([self.at(p)], self.c.tones[tone], alpha, MATT)
		wide, middle, tall = np.ptp(p[:, 0]), (p[:, 0].min() + p[:, 0].max()) / 2, np.ptp(p[:, 1])
		top = p[:, 1].max()
		self.text("DANGER", (middle, top + 0.09 * wide), 0.075 * wide, tone=tone, alpha=alpha)
		for k, one in enumerate(("EJECTION", "SEAT")):
			self.text(one, (middle, top - tall * (0.20 + 0.20 * k)), 0.085 * wide, tone=letters, alpha=0.8)

	def lead(self, stations, half, hook, tone="tape", width=1.1):
		# The marks that lead a tanker's boom to the receptacle: bars across, their
		# ends turned aft, joined along the middle
		for s, h in zip(stations, half):
			self.c.line(np.array([[s + hook, h - 1.6], [s, h], [s, -h], [s + hook, -h + 1.6]]), width, self.c.tones[tone], 0.9, MATT)
		self.c.line(np.array([[stations[0], 0], [stations[-1], 0]]), width, self.c.tones[tone], 0.9, MATT)
