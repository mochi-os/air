# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon's paint. markings.json holds every seam, fastener row, stencil
# and insignia as read from photos laid flat on the skin, by the way each is
# looked at (left, right, top, below). Each region's are drawn once on a clear
# flat layer a view, and a texel of the model takes the layers its face looks
# out of, over its finish's own colour, then its wear. numpy and Pillow only:
# python3 paint.py FOLDER draws the layers as images.
import json, math, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import airframe  # noqa: E402
import chart  # noqa: E402
import gear  # noqa: E402

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"
SKIN = (0.305, 0.315, 0.293)     # the grey of the jet, linear, against the known greys of the missiles beside it in dvids8904926
# Every mark's tone, linear: the roundels' and flash's, the fin cap's and the serial's as shares of the skin beside them
# in dvids5605044, dvids9117878, dvids7636974 and flickr52055024731
TONES = {
	"seam": (0.050, 0.050, 0.050), "head": (0.045, 0.045, 0.045), "dark": (0.014, 0.014, 0.015), "ink": (0.075, 0.075, 0.075), "grey": (0.107, 0.109, 0.105),
	"worn": (0.150, 0.145, 0.120), "pale": (0.47, 0.47, 0.42), "cream": (0.52, 0.47, 0.30), "white": (0.80, 0.80, 0.76), "tan": (0.20, 0.195, 0.150), "cap": (0.125, 0.127, 0.095),
	"blue": (0.42, 0.56, 0.62), "pink": (0.60, 0.26, 0.24), "red": (0.44, 0.030, 0.024), "yellow": (0.62, 0.45, 0.045),
}
MATT = 0.62
# Each region's layers: station from, to, across from, to, millimetres a pixel
FIELDS = {
	("body", "left"): (0, 14750, -1250, 1000, 1.5), ("body", "right"): (0, 14750, -1250, 1000, 1.5), ("body", "below"): (1900, 13750, -1100, 1100, 2.0), ("body", "top"): (2000, 13750, -1100, 1100, 2.0),
	("lip", "top"): (4700, 5100, -850, 850, 1.0),
	("fin", "left"): (11900, 16000, 50, 2900, 1.5), ("fin", "right"): (11900, 16000, 50, 2900, 1.5),
	("wing", "top"): (6000, 13000, -5300, 5300, 2.0), ("wing", "below"): (6000, 13000, -5300, 5300, 2.0),
	("jack", "below"): (9300, 12700, -2250, 2250, 2.0),
	("canard", "top"): (2300, 4500, -2200, 2200, 2.0),
	("pod_left", "left"): (10750, 13200, -1200, -450, 1.5), ("pod_right", "right"): (10750, 13200, -1200, -450, 1.5),
	("nozzle", "round"): (13280, 14190, -1570, 1570, 1.0), ("chute", "aft"): (-140, 140, -530, -90, 0.5),
	("pylon_inner", "left"): (5980, 9120, -1290, -650, 1.5), ("pylon_inner", "right"): (5980, 9120, -1290, -650, 1.5),
	("pylon_centre", "left"): (8440, 10910, -1490, -1190, 1.5), ("pylon_centre", "right"): (8440, 10910, -1490, -1190, 1.5),
	("pylon", "left"): (9000, 13000, -1200, -500, 2.0), ("pylon", "right"): (9000, 13000, -1200, -500, 2.0),
}
TURN = 8.7     # millimetres a degree on the chart that lays the engines' casings out flat, by the clock from straight up toward outboard
MARKED = {"paint", "radome", "pod", "cone", "door", "ramp"}      # the finishes marks lie on
PAINTED = MARKED | {"bay", "gear", "wheel", "hub", "duct", "panel", "liner", "groove", "cove"}
STROKES = {     # figures drawn as a pen's path in a box one high, its width beside it: the squadron's rounded ones
	"3": (0.62, [("arc", 0.305, 0.745, 0.225, 0.255, 155, -90), ("arc", 0.31, 0.27, 0.2375, 0.27, 90, -155)]),
	"4": (0.66, [("line", (0.47, 0.0), (0.47, 1.0), (0.0725, 0.30), (0.5875, 0.30))]),
	"Z": (0.62, [("line", (0.0725, 1.0), (0.5475, 1.0), (0.0725, 0.0), (0.5475, 0.0))]),
	"K": (0.64, [("line", (0.0725, 0.0), (0.0725, 1.0)), ("line", (0.55, 1.0), (0.0725, 0.40)), ("line", (0.24, 0.61), (0.5675, 0.0))]),
}


class Layer(chart.Chart):
	# A clear chart: its colours held as laid over black, with how solid each is
	def __init__(self, u0, u1, v0, v1, mm):
		super().__init__(u0, u1, v0, v1, mm, (0, 0, 0), 0)
		self.solid = Image.new("L", (self.width, self.height), 0)
		self.over = None     # the line over which the cap goes round the edges too

	def lay(self, mask, at, colour, rough):
		super().lay(mask, at, colour, MATT if rough is None else rough)
		self.solid.paste(255, at, mask)

	def sample(self, u, v, texel):
		# Colour (linear), roughness and how solid, at places on it
		x, y = (np.asarray(u) - self.u0) / self.mm, (np.asarray(v) - self.v0) / self.mm
		inside = (x >= 0) & (y >= 0) & (x < self.width - 1.001) & (y < self.height - 1.001)
		x, y = np.where(inside, x, 0), np.where(inside, y, 0)
		i, j = x.astype(np.int32), y.astype(np.int32)
		f, g = (x - i).astype(np.float32), (y - j).astype(np.float32)
		if not hasattr(self, "pixels"):
			soft = chart.ImageFilter.BoxBlur(max(texel / self.mm - 1, 0) / 2)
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

	def off(self, middle, points):
		# Places given to a reader's right and up from a middle
		return self.at(middle) + np.asarray(points, float) * [self.hand, self.up]

	def draw(self, mark):
		kind = next(iter(mark))
		getattr(self, kind)(mark[kind], **{k: v for k, v in mark.items() if k not in (kind, "guess")})

	def line(self, points, width=4, tone="seam", alpha=0.62, smooth=False, closed=False):
		p = self.at(points)
		self.c.line(curved(p, closed) if smooth else p, width, TONES[tone], alpha, 0.75, closed)

	def dots(self, points, pitch=45, size=8, tone="head", alpha=0.42, stagger=0, smooth=False, closed=False):
		# A row of fastener heads; stagger: how far they stand to either side of it by turns
		p = self.at(points)
		at, way = along(curved(p, closed) if smooth else p, pitch, closed)
		if stagger:
			at = at + np.stack([-way[:, 1], way[:, 0]], -1) * stagger * np.where(np.arange(len(at)) % 2, 1, -1)[:, None]
		self.heads(at, size, tone, alpha, laid=True)

	def heads(self, points, size=8, tone="head", alpha=0.5, laid=False):
		# Fastener heads, each at its own place
		at, r = points if laid else self.at(points), size / 2 / self.c.mm * chart.FINE

		def draw(mask, place):
			d = ImageDraw.Draw(mask)
			for x, y in place(at):
				if -r < x < mask.size[0] + r and -r < y < mask.size[1] + r:
					d.ellipse([x - r, y - r, x + r, y + r], fill=1)
		self.c.stamp((*(at.min(0) - size), *(at.max(0) + size)), draw, TONES[tone], alpha, 0.55)

	def dashes(self, points, on, off, width, tone="ink", alpha=0.75):
		(a, b), long = self.at(points), np.linalg.norm(np.subtract(*points))
		way = (b - a) / long
		for t in np.arange(0, long - on / 2, on + off):
			self.c.line([a + way * t, a + way * min(t + on, long)], width, TONES[tone], alpha, MATT)

	def fill(self, polygon, tone="seam", alpha=1.0, smooth=False):
		p = self.at(polygon)
		self.c.fill([curved(p, True) if smooth else p], TONES[tone], alpha, MATT)

	def disc(self, middle, radius, tone="seam", alpha=0.8):
		self.c.fill([chart.ellipse(*self.at(middle), radius)], TONES[tone], alpha, MATT)

	def ring(self, middle, radius, width=4, tone="seam", alpha=0.6):
		self.c.line(chart.ellipse(*self.at(middle), radius), width, TONES[tone], alpha, 0.75, True)

	def panel(self, corners, radius=0, width=3, alpha=0.5, dotted=False):
		(a, b), (c, d) = self.at(corners)
		self.c.line(chart.box(a, c, b, d, radius), width, TONES["seam"], alpha, 0.75, True)
		b, d = min(b, d), max(b, d)
		if dotted:      # the heads stand inside the seam
			at, _ = along(chart.box(a + 16, c - 16, b + 16, d - 16, max(radius - 16, 0)), 42, True)
			self.c.fill([chart.ellipse(*q, 4, count=10) for q in at], TONES["head"], 0.42, 0.55)

	# --- lettering ---
	def mask(self, picture, middle, wide, high, tone, alpha, turn=0):
		# A picture of lettering laid with its middle at a place, a reader's way up
		c = self.c
		m = picture.resize((max(int(round(wide / c.mm)), 1), max(int(round(high / c.mm)), 1)), Image.LANCZOS)
		if turn:
			m = m.rotate(turn * self.side, Image.BICUBIC, expand=True)
		if self.hand < 0:
			m = m.transpose(Image.FLIP_LEFT_RIGHT)
		if self.up > 0:
			m = m.transpose(Image.FLIP_TOP_BOTTOM)
		m = m.point(lambda v: int(v * alpha))
		u, v = self.at(middle)
		x, y = int(round((u - c.u0) / c.mm - m.width / 2)), int(round((v - c.v0) / c.mm - m.height / 2))
		c.lay(m, (x, y), TONES[tone], MATT)

	def text(self, words, at, height, wide=None, span=None, tone="ink", alpha=0.8, turn=0):
		# wide: the large figures' width; span: the width to set other lettering to
		if wide:
			return self.figures(words, at, height, wide, tone, alpha, turn)
		picture, scale = chart.lettering(words, height, FONT)
		self.mask(picture, at, span or picture.width * scale, picture.height * scale, tone, alpha, turn)

	def figures(self, words, at, height, wide, tone, alpha, turn):
		# The large serial and code, in strokes of an even width
		size, pen = 400, 0.145
		widths = [STROKES[c][0] for c in words]
		gap = (wide / height - sum(widths)) / max(len(words) - 1, 1)
		edge = 0.2
		picture = Image.new("L", (int((wide / height + 2 * edge) * size), int((1 + 2 * edge) * size)), 0)
		d, x = ImageDraw.Draw(picture), edge
		inset = lambda p: ((x + p[0]) * size, (edge + pen / 2 + (1 - pen) * (1 - p[1])) * size)
		for c, w in zip(words, widths):
			for how, *rest in STROKES[c][1]:
				if how == "arc":
					u, v, a, b, first, last = rest
					t = np.radians(np.linspace(first, last if last < first else last - 360, 40))
					path = [inset((u + a * math.cos(k), v + b * math.sin(k))) for k in t]
				else:
					path = [inset(p) for p in rest]
				d.line(path, fill=255, width=int(pen * size), joint="curve")
				r = pen * size / 2
				for q in path if how == "line" else (path[0], path[-1]):
					d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=255)
			x += w + gap
		self.mask(picture, at, wide + 2 * edge * height, height * (1 + 2 * edge), tone, alpha, turn)

	def lines(self, words, at, height, tone="ink", alpha=0.72):
		step = height * 1.75
		for k, one in enumerate(words):
			middle = self.off(at, [0, (len(words) - 1) / 2 * step - k * step]) * ([1, self.side] if self.view in ("top", "below") else [1, 1])
			self.text(one, middle, height * (1.3 if k == 0 else 1), tone="red" if k == 0 else tone, alpha=alpha)

	def keep_aft(self, points, alpha=0.75):
		(a, b) = np.asarray(points, float)
		self.text("KEEP AFT OF THIS LINE", (a + b) / 2, 21, alpha=alpha, turn=-90)

	def strokes(self, paths, at, width=2.5, tone="ink", alpha=0.75):
		# A small sign's lines, each through places to a reader's right and up from its middle
		for path in paths:
			self.c.line(self.off(at, path), width, TONES[tone], alpha, MATT)

	# --- signs ---
	def roundel(self, middle, radius):
		self.disc(middle, radius, "blue", 1.0)
		self.disc(middle, radius * 0.47, "pink", 1.0)

	def flash(self, red, blue):
		self.fill(red, "pink", 1.0)
		self.fill(blue, "blue", 1.0)

	def triangle(self, middle, size, tone="yellow"):
		# A yellow warning of radio waves: a mast in a triangle, waves either side
		h, w = size, size * 0.60
		for grow, colour in ((0.045, "dark"), (0.0, tone)):
			g = grow * size
			self.c.fill([self.off(middle, [(-w - g * 1.7, -h / 2 - g), (w + g * 1.7, -h / 2 - g), (0, h / 2 + g * 2)])], TONES[colour], 1.0, 0.5)
		low = -0.36 * size
		self.c.line(self.off(middle, [(0, low), (0, -0.06 * size)]), size * 0.05, TONES["dark"], 0.9, 0.5)
		self.c.fill([chart.ellipse(*self.off(middle, [(0, -0.05 * size)])[0], size * 0.045)], TONES["dark"], 0.9, 0.5)
		for r in (0.14, 0.23):
			for first in (-50, 130):
				t = np.radians(np.linspace(first, first + 100, 12))
				self.c.line(self.off(middle, np.stack([np.cos(t), np.sin(t)], -1) * r * size + [0, -0.05 * size]), size * 0.035, TONES["dark"], 0.9, 0.5)

	def triangle_down(self, middle, size, tone="red"):
		w, h = size * 0.56, size * 0.76
		self.c.line(self.off(middle, [(-w, h / 2), (w, h / 2), (0, -h / 2)]), size * 0.05, TONES[tone], 0.75, 0.6, True)
		self.text("DANGER", self.off(middle, [0, h * 0.27]), size * 0.12, tone=tone, alpha=0.75)

	def ejector(self, corners):
		# A white triangle, a red one in it, DANGER along each side: what throws a store off is charged behind it
		p = self.at(corners)
		middle = p.mean(0)
		self.c.fill([p], TONES["white"], 0.92, 0.55)
		self.c.fill([middle + (p - middle) * 0.43], TONES["pink"], 0.95, 0.55)
		wide = np.ptp(p[:, 0])
		for a, b, turn in ((0, 1, 0), (1, 2, 61), (0, 2, -61)):
			self.text("DANGER", ((p[a] + p[b]) / 2 - middle) * 0.72 + middle, wide * 0.085, span=wide * 0.40, alpha=0.8, turn=turn if p[0, 0] * self.hand < p[1, 0] * self.hand else -turn)

	def rescue_triangle(self, middle, size):
		w, h = size * 0.5, size * 0.88
		for grow, tone in ((0.07 * size, "pale"), (0, "red")):
			self.c.fill([self.off(middle, [(-w - grow * 1.7, h / 2 + grow), (w + grow * 1.7, h / 2 + grow), (0, -h / 2 - grow * 2)])], TONES[tone], 0.9, 0.55)
		for words, k in (("EXPLOSIVE", 0.34), ("CANOPY", 0.18), ("AND", 0.02), ("SEAT", -0.14)):
			self.text(words, self.off(middle, [0, h * k]), size * 0.095, tone="white")

	def rescue_arrow(self, points):
		self.c.line(self.at(points), 8, TONES["yellow"], 0.9, 0.55, True)
		self.text("RESCUE", np.mean(np.asarray(points, float)[1:], 0), 40, tone="yellow", alpha=0.95)

	def placard(self, corners, lines, heights, tone="yellow"):
		(a, b), (c, d) = np.asarray(corners, float)
		self.c.line(self.at(chart.box(a, c, b, d, 4)), 7, TONES[tone], 0.85, 0.55, True)
		for k, (one, height) in enumerate(zip(lines, heights)):
			self.text(one, ((a + c) / 2, d + (b - d) * (0.36 if k == 0 else 0.76)), height, tone=tone, alpha=0.9)

	def fire_access(self, middle):
		self.c.line(self.at(chart.box(middle[0] - 76, middle[0] + 76, middle[1] - 77, middle[1] + 77, 24)), 5, TONES["red"], 0.7, 0.6, True)
		self.disc(middle, 38, "red", 0.75)
		self.text("BREAK", self.off(middle, [0, 2]), 12, tone="ink", alpha=0.75)
		self.text("IN", self.off(middle, [0, -15]), 12, tone="ink", alpha=0.75)
		self.text("FIRE ACCESS", self.off(middle, [0, 59]), 11)
		self.text("DOOR", self.off(middle, [0, 45]), 10)
		self.ring(middle, 38, 3, "seam", 0.7)

	def earth(self, middle, size):
		self.c.line(self.off(middle, [(0, size / 2), (0, -size * 0.05)]), 5, TONES["ink"], 0.85, MATT)
		for k, half in enumerate((0.34, 0.22, 0.10)):
			self.c.line(self.off(middle, [(-half * size, -size * (0.05 + 0.17 * k)), (half * size, -size * (0.05 + 0.17 * k))]), 5, TONES["ink"], 0.85, MATT)

	def fuel(self, middle, size):
		t = np.linspace(0, 2 * math.pi, 9)[:-1] + math.pi / 8
		ring = self.off(middle, np.stack([np.cos(t), np.sin(t)], -1) * size * 0.52)
		for a, b in zip(ring, np.roll(ring, -1, 0)):
			self.c.line([a + (b - a) * 0.15, b - (b - a) * 0.15], 3.5, TONES["ink"], 0.8, MATT)
		for k, one in enumerate(("LIGHT", "TEST", "HERE")):
			self.text(one, self.off(middle, [0, size * (0.22 - 0.22 * k)]), size * 0.14)

	def cap(self, points):
		# The fin's darker top, from a line up
		a, b = np.asarray(points, float)
		self.fill([a, b, [16000, b[1] - 10], [16000, 2900], [14600, 2900], [14600, a[1] + 5]], "cap", 0.94)
		self.c.over = (a, b)

	def tan(self, polygon, joints):
		p = np.asarray(polygon, float)
		self.fill(p, "tan", 0.92)
		self.line(p, 4, alpha=0.6, closed=True)
		for s in joints:
			k = (s - p[0, 0]) / (p[1, 0] - p[0, 0])
			self.line([p[0] + (p[1] - p[0]) * k, p[3] + (p[2] - p[3]) * k], 9, alpha=0.8)

	# --- openings drawn, not cut ---
	def slats(self, corners, count):
		(a, top), (b, low) = np.asarray(corners, float)
		for s in np.linspace(a, b, count):
			drop = (s - a) / (b - a) * 8
			self.c.line([(s - 9, top - drop), (s, (top + low) / 2 - drop), (s + 4, low - drop)], 8, TONES["dark"], 0.75, 0.8)
			self.c.line([(s + 2, top - 4 - drop), (s + 10, (top + low) / 2 - drop), (s + 13, low - drop)], 6, TONES["pale"], 0.35, 0.5)

	def slits(self, corners, count):
		# A small vent of leaning slits, each with a bright lip behind it
		(a, top), (b, low) = np.asarray(corners, float)
		for s in np.linspace(a, b, count):
			self.c.line([(s + 5, top), (s - 5, low)], 5, TONES["dark"], 0.55, 0.8)
			self.c.line([(s + 11, top - 2), (s + 1, low + 2)], 3, TONES["pale"], 0.35, 0.55)

	def grille(self, corners):
		(a, b), (c, d) = self.at(corners)
		b, d = sorted((b, d))
		self.c.fill([chart.box(a, c, b, d, 6)], TONES["dark"], 0.9, 0.8)
		for s in np.arange(a + 9, c - 4, 14):
			self.c.line([(s, b + 4), (s, d - 4)], 5, TONES["worn"], 0.7, 0.6)

	def mesh(self, corners, pitch=13, size=6):
		# A plate drilled full of small holes
		(a, b), (c, d) = self.at(corners)
		b, d = sorted((b, d))
		rows = np.arange(b, d + 1, pitch * 0.87)
		places = [(s, v) for k, v in enumerate(rows) for s in np.arange(a + (k % 2) * pitch / 2, c + 1, pitch)]
		r = size / 2 / self.c.mm * chart.FINE

		def draw(mask, place):
			one = ImageDraw.Draw(mask)
			for x, y in place(places):
				if -r < x < mask.size[0] + r and -r < y < mask.size[1] + r:
					one.ellipse([x - r, y - r, x + r, y + r], fill=1)
		self.c.stamp((a - size, b - size, c + size, d + size), draw, TONES["dark"], 0.85, 0.8)


def region(island):
	# Which region of the skin an island is, or None for one that bears no marks
	head = island.split(".")[0]
	if head in ("pit", "throat"):
		return None
	if head == "lip":
		return "lip"
	if head in ("wing", "slat", "flaperon"):
		return "wing"
	if head in ("fin", "rudder"):
		return "fin"
	if head == "canard":
		return "canard" if "boss" not in island else "body"
	if head == "pod":
		return next((f"pod_{side}" for side in ("left", "right") if side in island.split(".")), None)
	if head in ("shingle", "band", "casing", "collar"):
		return "nozzle"
	if head == "parachute_door":
		return "chute"
	if head == "pylon":
		return {"next": "pylon", "inner": "pylon_inner", "centre": "pylon_centre"}.get(island.split(".")[1])
	if head == "jack":
		return "jack" if "inner" in island else None
	if head.startswith(("tank", "rail")) or head in ("chaff", "track"):
		return None
	return "body"


def shut():
	# The seams round the wheels' doors, along the edges the build cuts them by, as dark and as wide as commons37c4f91293 and dvids5605044 show them
	seams = (("body", [gear.BODY_FRONT, gear.BODY_REAR], 9, 1.0, True), ("body", [[gear.BODY_FRONT[0], gear.BODY_REAR[0]]], 8, 0.7, True), ("body", [gear.SEAM], 7, 0.9, True), ("wing", [gear.SEAM, gear.LEG_FRONT[:-1], gear.LEG_REAR[:-1]], 7, 0.9, True), ("body", [gear.NOSE_DOOR[3:5], gear.NOSE_DOOR[5:7]], 11, 1.0, False), ("body", [gear.NOSE_DOOR[-1:] + gear.NOSE_DOOR[:4], gear.NOSE_DOOR[4:6]], 8, 0.85, False))
	return [{"region": place, "view": ["below"], "mirror": mirror, "marks": [{"line": [list(p) for p in line], "width": width, "alpha": alpha} for line in lines]} for place, lines, width, alpha, mirror in seams]


def engines():
	# The seams and rows round the engines (cast on their axis from mod45166135's original, dvids7636974, dvids7636971 and commons37c4f91293)
	at = lambda s, a: [float(s), float((a + 180) % 360 - 180) * TURN]
	marks, line = [], lambda *points, **how: marks.append({"line": [at(*p) for p in points], **how})
	row = lambda a, b, pitch=22, **how: marks.append({"dots": [at(*a), at(*b)], "pitch": pitch, "size": 6, "alpha": 0.5, **how})
	front = lambda a: 13386 if a <= 52.5 else 13374
	for a in range(-27, 91, 9):     # the plates painted as the skin, each stepping up as it leaves the frame, a screw at its front
		up = np.sign(a) if a else 1
		line((13573, a), (13440, a), (13400, a - up), (front(a), a - up), width=3, alpha=0.75)
		if a < 90:
			marks.append({"disc": at(front(a + 4.5) + 14, a + 4.5), "radius": 4, "tone": "head", "alpha": 0.6})
	line((13386, -27), (13386, 52.5), (13374, 52.6), (13374, 90), width=3, alpha=0.7)
	for side in (1, -1):
		for a in (41.7, 64.5, 72.3, 79.8, 88.5, 95.5):     # the bare panels' rivets, along and round, and the split between them
			row((13652, a * side), (14076, a * side))
		line((13640, 91 * side), (14088, 91 * side), width=2.5, alpha=0.8)
	for s in (13788, 13941):
		row((s, -88), (s, 88))
	for a, b in ((-180, 0), (0, 179.9)):
		line((14120, a), (14120, b), width=2, alpha=0.45)
	for a in (150, 165, 177, 186, 201, 210):     # the belly's last band
		line((13291, a), (13566, a), width=2.5, alpha=0.55)
	for s in (13306, 13506):
		for a, b in ((150, 179.9), (180.1, 212)):
			row((s, a), (s, b), 26, size=5, alpha=0.4)
	line((13392, 189), (13392, 199), (13470, 199), (13470, 189), closed=True, width=2.5, alpha=0.6)
	words = [{"text": "DANGER", "at": [0, -417], "height": 11, "span": 68, "tone": "red", "alpha": 0.45}, {"text": "BRAKE CHUTE", "at": [0, -432], "height": 9, "span": 75, "alpha": 0.7}]
	return [{"region": "nozzle", "view": ["round"], "marks": marks}, {"region": "chute", "view": ["aft"], "marks": words}]


def layers(wanted=None):
	# {(region, view): Layer} of the marks, those wanted
	document, out = json.loads((HERE / "markings.json").read_text()), {}
	for group in document["groups"] + shut() + engines():
		where = {"wing_left": "wing", "wing_right": "wing"}.get(group["region"], group["region"])
		for view in group["view"]:
			key = (where, view)
			if wanted is not None and key not in wanted:
				continue
			if key not in out:
				out[key] = Layer(*FIELDS[key])
			for side in (1, -1) if group.get("mirror") else (1,):
				pen = Pen(out[key], view, side)
				for mark in group["marks"]:
					pen.draw(mark)
	return out


VIEWS = {"left": np.array([0, -1, 0]), "right": np.array([0, 1, 0]), "top": np.array([0, 0, 1]), "below": np.array([0, 0, -1]), "aft": np.array([1, 0, 0])}


class Paint:
	# The colour and surface of places on the model: origin, the model's in the
	# working frame; finishes: {name: (linear colour, roughness, metalness)}
	def __init__(self, origin, finishes):
		self.origin, self.finishes, self.sheet, self.layers = np.asarray(origin, float), finishes, None, {}

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing):
		p = np.stack([-where[:, 0], -where[:, 1], where[:, 2]], -1) * 1000 + self.origin
		n = np.stack([-facing[:, 0], -facing[:, 1], facing[:, 2]], -1).astype(np.float32)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours = np.array([self.finishes[k][0][:3] for k in names], np.float32)
		surfaces = np.array([self.finishes[k][1:] for k in names], np.float32)
		base, surface = colours[finish], surfaces[finish].copy()
		is_ = lambda *which: np.isin(finish, [names.index(k) for k in which if k in names])
		regions = np.array([region(i) or "" for i in islands])[island]
		base, surface = self.weathered(p, n, base, surface, regions, is_)
		if sheet != self.sheet:
			self.sheet, self.layers = sheet, layers({k for k in FIELDS if k[0] in set(filter(None, (region(i) for i in islands)))})
		skin = is_(*MARKED)
		station, reach, clock = airframe.about(p)
		turned = np.degrees(clock)
		around = (regions == "body") & (p[:, 0] > 13285) & (reach < 575) & (((turned > -36) & (turned < 84)) | (np.abs(turned) > 145))     # the skin's own end, as far as its plates' marks run
		holes = is_("perforated")
		if holes.any():     # the plates pierced all over, by where they stand
			b = np.radians(turned[holes]) * reach[holes] / 6.93
			a = station[holes] / 8 + (np.floor(b) % 2) / 2
			off = np.hypot((a - np.floor(a) - 0.5) * 8, (b - np.floor(b) - 0.5) * 6.93)
			base[holes] *= (1 - 0.9 * np.clip((2.1 - off) / max(texel, 0.3) + 0.5, 0, 1))[:, None].astype(np.float32)
		for (place, view), layer in self.layers.items():
			if view == "round":
				k = np.flatnonzero((skin | is_("metal", "ring")) & ((regions == place) | around))
				if len(k):
					side = np.where(p[k, 1] < 0, -1.0, 1.0)
					away = p[k] * np.stack([np.ones(len(k)), side, np.ones(len(k))], -1) - airframe.engine(1)(station[k])
					face = (n[k] * away * np.stack([np.zeros(len(k)), side, np.ones(len(k))], -1)).sum(1) / np.maximum(reach[k], 1.0)
					self.wear(base, surface, p, k, layer.sample(station[k], turned[k] * TURN, texel), face)
				continue
			face = n @ VIEWS[view].astype(np.float32)
			if layer.over is not None:     # the fin's top goes round its edges, which neither side sees
				a, b = layer.over
				face = np.where((face > -0.12) & (p[:, 2] > a[1] + (b[1] - a[1]) * (p[:, 0] - a[0]) / (b[0] - a[0]) + 6), 1, face)
			take = skin & ((regions == place) | (place == "body") & (view != "top") & (regions == "lip")) & (face > 0.12)     # an intake lip's outside is the body's, its inside its own
			if place == "body" and view in ("left", "right"):      # what faces across a gap from the other side is not that side's skin, nor is a trough's far wall
				take &= p[:, 1] * VIEWS[view][1] > -30
				take[np.flatnonzero(take)[airframe.troughed(p[take])]] = False
			k = np.flatnonzero(take)
			if not len(k):
				continue
			along, across = (p[k, 1], p[k, 2]) if view == "aft" else (p[k, 0], p[k, 2] if view in ("left", "right") else p[k, 1])
			self.wear(base, surface, p, k, layer.sample(along, across, texel), face[k])
		return np.clip(base, 0, 1), np.clip(surface, 0.05, 1)

	def wear(self, base, surface, p, k, sampled, face):
		# A layer's marks over some of the places, where they face the way it is seen
		colour, rough, solid = sampled
		solid = solid * chart.step(face, 0.12, 0.3)
		base[k] += (colour * (0.93 + 0.14 * chart.noise(p[k], 40, 3)[:, None]) - base[k]) * solid[:, None]
		surface[k, 0] += (rough - surface[k, 0]) * solid

	def weathered(self, p, n, base, surface, regions, is_):
		# Each finish's unevenness in service: a mottle, streaks the air drew aft, and the dirt and soot where the photos show them
		s, y, z = p.T
		large, small, grain = chart.noise(p, 420, 3) - 0.5, chart.noise(p, 90, 3) - 0.5, chart.noise(p, 7, 2) - 0.5
		streak = chart.noise(p * [0.09, 1, 1], 46, 3) - 0.5
		painted, skin = is_(*PAINTED), is_(*MARKED)
		shade = np.where(painted, 1 + 0.10 * large + 0.07 * small + 0.035 * grain, 1 + 0.22 * large + 0.20 * small + 0.10 * grain)
		shade = np.where(skin, shade + 0.10 * streak, shade)
		base = base * shade[:, None].astype(np.float32)
		surface[:, 0] += 0.10 * small + 0.06 * large
		wipe = lambda weight, tone, k: base.__iadd__((np.asarray(tone, np.float32) - base) * (np.clip(weight, 0, 1) * k)[:, None])
		body, below = skin & np.isin(regions, ("body", "nozzle")), np.clip(-n[:, 2], 0, 1)
		# the belly between and behind the wheel bays, oiled and browned (dvids5605044)
		wipe(body * chart.step(below, 0.35, 0.8) * chart.step(s, 8600, 9800) * (1 - 0.55 * chart.step(s, 12000, 13300)) * np.clip(0.45 + 1.5 * small + 1.6 * streak, 0, 1), (0.155, 0.145, 0.112), 0.55)
		# beside the hook, and the belly's last band, greyer than the skin ahead of it (mod45166135)
		wipe(body * chart.step(below, 0.35, 0.8) * chart.step(s, 11900, 12200) * np.exp(-(y / 60) ** 2) * (0.7 + streak), (0.09, 0.082, 0.065), 0.45)
		wipe(body * chart.step(below, 0.35, 0.8) * (s > 13291) * (np.abs(y) < 760), (0.235, 0.245, 0.215), 0.55)
		# the port outlet's soot, over and behind it (dvids8904926)
		wipe(body * (y < 0) * np.exp(-(((s - 8560) / 240) ** 2 + ((z + 250) / 70) ** 2)) * (0.6 + streak), (0.07, 0.065, 0.055), 0.6)
		# grime under the walked-on strip and along the fuselage's sides
		wipe(body * np.exp(-((z - 258) / 16) ** 2) * chart.step(s, 4180, 4230) * (1 - chart.step(s, 5240, 5300)), (0.16, 0.155, 0.13), 0.35)
		# the fin's hinge line weeps aft over the rudder
		if (regions == "fin").any():
			hinge = 13694 + (z - 168) * (15291 - 13694) / 2232
			back = s - hinge
			runs = np.clip(chart.noise(np.stack([back * 0.02, z + back * 0.12, 0 * z], -1), 34, 2) * 2.4 - 1.25, 0, 1)
			wipe(skin * (regions == "fin") * (back > 0) * runs * np.exp(-np.maximum(back, 0) / 330) * (1 - 0.7 * chart.step(z, 700, 1300)), (0.085, 0.078, 0.062), 0.7)
			wipe(skin * (regions == "fin") * np.exp(-np.abs(back) / 26), (0.12, 0.105, 0.08), 0.35)
		# wings: hands and boots darken the skin behind the slats and along the root (dvids9514730)
		if (regions == "wing").any():
			behind = np.abs(y) - (1742 + (s - 7665) * 0.856)
			wipe(skin * (regions == "wing") * np.exp(-((behind + 40) / 90) ** 2) * np.clip(0.1 + 2.2 * small, 0, 1), (0.14, 0.13, 0.105), 0.5)
			wipe(skin * (regions == "wing") * chart.step(n[:, 2], 0.5, 0.9) * np.clip(large * 1.6 + 0.1, 0, 1), (0.21, 0.205, 0.175), 0.45)
		# hot metal goes straw, then blue, toward the nozzles' end
		hot = is_("metal", "flap", "petal", "burnt", "ring")
		if hot.any():
			heat = np.clip(chart.step(s, 13500, 14300) + 0.8 * small, 0, 1)
			tint = np.stack([1.08 - 0.12 * heat, 1.0 - 0.02 * heat, 0.93 + 0.12 * heat], -1)
			base[hot] = (base * tint)[hot]
		root = is_("flap")     # and their roots, in the collar's shade, sooted
		if root.any():
			wipe(root * np.exp(-np.maximum(s - 14175, 0) / 55) * (0.8 + streak), (0.035, 0.032, 0.028), 0.75)
		# worn metal and rubber: dust on what faces up and round the tread
		tyre = is_("tyre")
		if tyre.any():
			wipe(tyre * np.clip(0.35 + 1.4 * small, 0, 1), (0.075, 0.070, 0.060), 0.6)
		return base, surface


if __name__ == "__main__":
	for (place, view), layer in layers().items():
		mixed = np.asarray(layer.image).astype(float) + np.array(layer.bytes(SKIN)) * (1 - np.asarray(layer.solid)[..., None] / 255.0)
		picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8))
		if view != "below":
			picture = picture.transpose(Image.FLIP_TOP_BOTTOM)
		if view == "right":
			picture = picture.transpose(Image.FLIP_LEFT_RIGHT)
		picture.save(Path(sys.argv[1]) / f"{place}-{view}.png")
		print(place, view, picture.size)
