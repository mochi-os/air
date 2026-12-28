# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The SR22's finishes: the plain materials, and the painted sheets, texel by texel from where each lies on the aircraft. The scheme is
# drawn once for each side as it is seen square on, [FS, WL], and laid across; wings, tailplane and wheel fairings are painted as they lie.
# The registration is not painted: it is the player's, drawn by the game on a face of its own.
import json, struct

import functools

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import airframe as A
import brush as B
import exterior

FACTS = exterior.FACTS
LINES = FACTS["lines"]
linear = lambda rgb: tuple(((v / 255 + 0.055) / 1.055) ** 2.4 if v > 10 else v / 255 / 12.92 for v in rgb)
BLANK = linear((190, 192, 194))
# colour (linear), roughness, metalness
PLAIN = {
	"glass": (linear((40, 46, 50)), 0.04, 0.0), "lens": (linear((205, 214, 220)), 0.05, 0.0), "seal": (linear((24, 24, 25)), 0.6, 0.0),
	"dark": (linear((14, 14, 15)), 0.9, 0.0), "metal": (linear((196, 194, 190)), 0.32, 0.5), "exhaust": (linear((112, 88, 72)), 0.55, 0.5),
	"rubber": (linear((30, 30, 31)), 0.85, 0.0), "lamp": (linear((236, 238, 240)), 0.2, 0.0),
	"port": (linear((190, 24, 24)), 0.2, 0.0), "starboard": (linear((16, 150, 70)), 0.2, 0.0), "flash": (linear((240, 242, 248)), 0.2, 0.0),
	"cockpit": (linear((84, 78, 72)), 0.9, 0.0), "fabric": (linear((58, 50, 46)), 0.8, 0.0), "display": (linear((8, 10, 14)), 0.15, 0.0),
}
SEEN = {"glass": 0.42, "lens": 0.22}   # how much of what lies behind each hides
FRAME, DOTS = (36.0, 354.0, 76.0, 168.0), 40   # what a side's picture covers, and its dots an inch before it is halved
SPUN = linear((214, 216, 218)), 0.16, 0.55   # the spinner's polished metal
GLOSS, BARE = 0.27, (linear((176, 172, 166)), 0.34, 0.5)   # paint's roughness; the ice panels' metal, no more than half metallic, as no sky is mirrored in it
LIVERY = FACTS["livery"]
TONE = {k: tuple(v) for k, v in LIVERY["colour"].items()}
flake = lambda tone, other=0: round(LIVERY["flake"].get(tone, 0) * 255) if tone in TONE else other   # how much of a paint is metal, of 255
SIDE = ("body", "door", "cover", "strap", "dorsal", "fin", "rudder", "nose", "inlet", "duct", "fairing", "bulge", "strake", "tab", "collar", "louvre", "tray")


def inches(p):
	return np.stack([145 - p[..., 0] / 0.0254, 90 + p[..., 1] / 0.0254, p[..., 2] / 0.0254], -1)


def ribbon(path, width):
	"""A stroke of one width along a path, square at its ends, mitred at its corners."""
	p = np.asarray(path, float)
	d = np.diff(p, axis=0)
	d /= np.linalg.norm(d, axis=1)[:, None]
	n = np.stack([-d[:, 1], d[:, 0]], 1)
	m = np.vstack([n[:1], n[:-1] + n[1:], n[-1:]])
	m /= np.maximum((m * np.vstack([n[:1], n])).sum(1), 0.35)[:, None]
	return np.vstack([p + m * width / 2, (p - m * width / 2)[::-1]])


def arc(x, y, a, b, start, end, count=22):
	t = np.radians(np.linspace(start, end, count))
	return np.stack([x + a * np.cos(t), y + b * np.sin(t)], 1).tolist()


class Side:
	"""One side of the aircraft, drawn square on: its colour, and how much of it is flake."""
	def __init__(self, variant, sign, frame=FRAME, dots=(DOTS, DOTS)):
		self.variant, self.sign, self.frame, self.dots = variant, sign, frame, dots
		size = tuple(2 * round((b - a) * d / 2) for a, b, d in ((*frame[:2], dots[0]), (*frame[2:], dots[1])))
		self.colour, self.metal = Image.new("RGB", size, TONE["base"]), Image.new("L", size, flake("base"))
		self.pens = ImageDraw.Draw(self.colour), ImageDraw.Draw(self.metal)
		self.draw()
		# in linear light, halved
		table = np.array([linear((v, v, v))[0] for v in range(256)], np.float32)
		both = [np.asarray(self.metal, np.float32)[..., None] / 255]
		wide = np.asarray(self.colour)
		self.sheet = np.concatenate([sum(part[y::2, x::2] for y in (0, 1) for x in (0, 1)) / 4 for part in (table[wide], both[0])], -1).astype(np.float16)
		del self.colour, self.metal, self.pens

	def at(self, points):
		return [((s - self.frame[0]) * self.dots[0], (self.frame[3] - w) * self.dots[1]) for s, w in points]

	def fill(self, points, tone, metal=0):
		self.pens[0].polygon(self.at(points), fill=TONE.get(tone, tone))
		self.pens[1].polygon(self.at(points), fill=flake(tone, metal))

	def dot(self, s, w, radius, tone, metal=0):
		t = np.linspace(0, 2 * np.pi, 24, endpoint=False)
		self.fill(np.stack([s + radius * np.cos(t), w + radius * np.sin(t)], 1), tone, metal)

	def small(self, text, fore, foot, high, tone, lean=0.0, long=None, bold=False):
		"""A line in a plain face, `high` its capitals, reading from the nose to port and from the tail to starboard; `long` its run."""
		if self.dots[0] != self.dots[1]:   # no line of it is on the crown
			return
		font, stroke = ImageFont.load_default(round(high * DOTS / 0.72)), round(high * DOTS * 0.035) if bold else 0
		x0, y0, x1, y1 = font.getbbox(text, stroke_width=stroke)
		mask = Image.new("L", (x1 - x0, y1 - y0))
		ImageDraw.Draw(mask).text((-x0, -y0), text, fill=255, font=font, stroke_width=stroke)
		mask = mask.crop(mask.getbbox())
		if long:
			mask = mask.resize((round(long * DOTS), round(high * DOTS)), Image.Resampling.BICUBIC)
		high = mask.height / DOTS
		slack = round(abs(lean) * mask.height)
		wide = Image.new("L", (mask.width + slack + 4, mask.height + 4))
		wide.paste(mask, (2, 2))
		mask = wide.transform(wide.size, Image.Transform.AFFINE, (1, lean, -lean * wide.height, 0, 1, 0), Image.Resampling.BILINEAR)
		if self.sign > 0:
			mask = mask.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
		x, y = self.at([[fore, foot + high]])[0]
		self.colour.paste(TONE.get(tone, tone), (round(x), round(y)), mask)
		self.metal.paste(flake(tone), (round(x), round(y)), mask)

	def draw(self):
		sign, side = self.sign, "starboard" if self.sign > 0 else "port"
		s = np.arange(self.frame[0], self.frame[1] + 0.5, 0.5)
		run = lambda knots, i=1: A.curved(np.array(knots, float)[:, [0, i]])(s)
		split, band = run(LIVERY["split"]), run(LIVERY["band"])
		between = lambda q, low, high: np.concatenate([np.stack([q, high], 1), np.stack([q, low], 1)[::-1]])
		self.fill(between(s, split, np.full(len(s), 200.0)), "main")
		self.fill(between(s, split - band, split), "line")
		reach = np.array(LIVERY["under"], float)[[0, -1], 0]
		m = (s >= reach[0]) & (s <= reach[1])
		if m.sum() > 1:
			middle, deep = run(LIVERY["under"]), run(LIVERY["under"], 2)
			self.fill(between(s[m], (middle - deep / 2)[m], (middle + deep / 2)[m]), "line")
		for text, fore, foot, high, long, bold in LIVERY["fin"][self.variant][side]:
			self.small(text, fore, foot, high, "letter", long=long, bold=bold)
		for text, fore, foot, high, long, bold in LIVERY["name"][self.variant][side]:
			self.small(text, fore, foot, high, "letter", 0.2, long, bold)
		dark = (34, 34, 36)
		for seam in LINES["seams"] + (LINES["port"] if sign < 0 else []) + [LINES["foot"]]:
			self.fill(ribbon(seam, 0.11), dark)
		if sign > 0:
			s, w, a, b = LINES["cover"]
			ring = np.array(arc(s, w, a, b, 0, 360, 90))
			self.fill(ribbon(ring, 0.11), dark)
			for x, y in arc(s, w, a + 0.7, b + 0.7, 15, 345, 12):
				self.dot(x, y, 0.2, (150, 140, 120), 200)
		s, w = LINES["round"]["at"]
		r = LINES["round"]["radius"]
		self.fill(ribbon(arc(s, w, r, r, 0, 360, 60), 0.09), (70, 70, 72))
		for x, y in arc(s, w, r * 0.84, r * 0.84, 20, 335, LINES["round"]["screws"]):
			self.dot(x, y, 0.13, (90, 88, 84), 120)
		for s, w in LINES["heads"]:
			self.dot(s, w, 0.36, dark)
			self.dot(s, w, 0.26, (168, 164, 156), 210)
		for s, w in LINES["rivets"]:
			self.dot(s, w, 0.27, (206, 206, 204), 60)
		for text, s, w, high in LINES["words"]:
			self.small(text, s, w, high, dark)
		self.badge(*LIVERY["badge"])

	def badge(self, s0, s1, w0, w1):
		t = 0.28
		self.fill([[s0 + t, w0], [s1 - t, w0], [s1, w0 + t], [s1, w1 - t], [s1 - t, w1], [s0 + t, w1], [s0, w1 - t], [s0, w0 + t]], (18, 18, 20))
		s, w, white = (s0 + s1) / 2, w0 + (w1 - w0) * 0.6, (214, 214, 212)
		self.fill(ribbon(arc(s, w, 0.72, 0.78, 55 if self.sign < 0 else 125, 305 if self.sign < 0 else -125), 0.16), white)
		self.fill(ribbon([[s - 0.75, w + 0.75], [s + 0.75, w - 0.75]], 0.2), white)
		self.small("CIRRUS", s - 0.82, w0 + 0.32, 0.34, white)

	def over(self, s, w, normal, size):
		"""Colour and flake over each texel, the mean of nine places across it: read at its middle alone, a line's edge runs in steps."""
		# how far along and up the picture a texel reaches: less where the skin faces that way
		long, high = (size / 2 * np.sqrt(np.maximum(1 - normal[:, k] ** 2, 1e-4)) for k in (0, 1))
		return sum(self.read(s + i * long, w + j * high) for i in (-1, 0, 1) for j in (-1, 0, 1)) / 9

	def read(self, s, w):
		"""Colour (linear) and flake at each place, between the four dots round it."""
		high, wide = self.sheet.shape[:2]
		x = np.clip((s - self.frame[0]) * self.dots[0] / 2 - 0.5, 0, wide - 1.001).astype(np.float32)
		y = np.clip((self.frame[3] - w) * self.dots[1] / 2 - 0.5, 0, high - 1.001).astype(np.float32)
		i, j = y.astype(np.int32), x.astype(np.int32)
		v, u = (y - i)[:, None], (x - j)[:, None]
		c = self.sheet
		return ((c[i, j] * (1 - u) + c[i, j + 1] * u) * (1 - v) + (c[i + 1, j] * (1 - u) + c[i + 1, j + 1] * u) * v).astype(np.float32)


LENGTH, LEVEL = 40.0, 0.6   # the crown's own pictures: each one's run along the body, and how level the skin is that takes them


@functools.cache
def crown(i):
	"""What the picture of one length of the body's crown covers: drawn square on, a line's edge there is stretched into steps."""
	fore = FRAME[0] + i * LENGTH
	top = [A.AXIS + A.section_whole(float(s))[-1] if s < A.FIN["fairing"]["from"] else float(A.crest(s)) for s in np.clip(np.arange(fore, fore + LENGTH + 1, 4.0), 60, 296)]
	return fore, fore + LENGTH, float(min(top)) - 9, float(max(top)) + 0.5


def panels(p, normal, texel):
	"""How much of each texel of the wings and tail an ice panel covers, and the sealant along its edge."""
	w, t, ice = FACTS["wing"], FACTS["tailplane"], LINES["ice"]
	b = np.abs(p[:, 2])
	out, edge = np.zeros(len(p), np.float32), np.zeros(len(p), np.float32)
	low = normal[:, 1] < 0
	for which, lead in (("wing", np.where(b < 129.8, np.interp(b, *np.array(w["leading"], float)[:, :2].T), np.interp(b, *np.array(w["leading outboard"], float).T))), ("tail", np.interp(b, *np.array(t["leading"], float).T))):
		f = ice[which]
		mine = p[:, 0] < 230 if which == "wing" else p[:, 0] > 280
		back = p[:, 0] - lead - np.where(low, f["below"], f["above"])
		for a, z in zip(f["span"][::2], f["span"][1::2]):
			d = np.where(mine, np.maximum(back, np.maximum(a - b, b - z)), 99)
			out = np.maximum(out, B.covered_at(d, texel))
			edge = np.maximum(edge, B.covered_at(np.abs(d - 0.07) - 0.08, texel))
	return out, edge


DECAL = 90   # dots an inch of the maker's plate


@functools.cache
def decal():
	"""The propeller maker's plate, as it reads from the tip's side with the leading edge up: colours in linear light, and what it covers."""
	_, _, long, wide = LINES["blade"]["oval"]
	size = round(2 * long * DECAL), round(2 * wide * DECAL)
	image, mask = Image.new("RGB", size, (168, 134, 58)), Image.new("L", size)
	pen = ImageDraw.Draw(image)
	w, h = size
	pen.polygon([(0, h * 0.86), (0, h * 0.62), (w, h * 0.14), (w, h * 0.38)], fill=(204, 30, 36))
	small = ImageFont.load_default(round(h * 0.07))
	pen.text((w * 0.5, h * 0.19), "BUILT ON HONOR", font=small, anchor="mm", fill=(58, 46, 24))
	pen.text((w * 0.53, h * 0.72), "HARTZELL PROPELLER INC.", font=small, anchor="mm", fill=(58, 46, 24))
	pen.text((w * 0.53, h * 0.81), "PIQUA, OHIO U.S.A.", font=small, anchor="mm", fill=(58, 46, 24))
	name = ImageFont.load_default(round(h * 0.3))
	word = Image.new("L", (w, h))
	ImageDraw.Draw(word).text((w / 2, h / 2), "HARTZELL", font=name, anchor="mm", fill=255, stroke_width=round(h * 0.012))
	box = word.getbbox()
	word = word.crop(box).resize((round(w * 0.86), round(h * 0.25)), Image.Resampling.BICUBIC).rotate(4, Image.Resampling.BICUBIC, expand=True)
	spot = (w - word.width) // 2, round(h * 0.485) - word.height // 2
	image.paste((40, 30, 26), (spot[0] + 2, spot[1] + 3), word)
	image.paste((240, 238, 232), spot, word)
	rim = 0.085 * h
	for inset, tone in ((0, (232, 230, 224)), (rim, None)):
		ring = Image.new("L", size, 0)
		ImageDraw.Draw(ring).ellipse((inset, inset, w - 1 - inset, h - 1 - inset), fill=255)
		if tone:
			mask, whole = ring, Image.new("RGB", size, tone)
		else:
			whole.paste(image, (0, 0), ring)
	table = np.array([linear((v, v, v))[0] for v in range(256)], np.float32)
	return table[np.asarray(whole)], np.asarray(mask, np.float32) / 255


PLACARD, REACH = 60, 4.5   # dots an inch of the wing's placards, and how far each reaches from its middle, inches


@functools.cache
def placard(kind):
	"""The wing's fuel cap or ice fluid filler with its placard, as one standing ahead of the wing reads it: aft is up. Colours in linear
	light, and what it covers."""
	n = round(2 * REACH * PLACARD)
	image, cover = Image.new("RGB", (n, n), TONE["base"]), Image.new("L", (n, n))
	pens = ImageDraw.Draw(image), ImageDraw.Draw(cover)

	def disc(radius, tone):
		for pen, fill in zip(pens, (tone, 255)):
			pen.ellipse([n / 2 - radius * PLACARD, n / 2 - radius * PLACARD, n / 2 + radius * PLACARD, n / 2 + radius * PLACARD], fill=fill)

	def word(text, high, tone, up, turn=None, bold=0):
		"""A line `high` its capitals, its middle `up` from the fitting's, or round it at that radius, a letter at a time, from `turn` degrees."""
		font = ImageFont.load_default(round(high * PLACARD / 0.72))
		letters = [text] if turn is None else list(text)
		wide = sum(font.getlength(c) for c in letters) / PLACARD
		at = -wide / 2
		for c in letters:
			run = font.getlength(c) / PLACARD
			one = Image.new("L", (round(run * PLACARD) + 8, round(high * 2.4 * PLACARD)))
			ImageDraw.Draw(one).text((one.width / 2, one.height / 2), c, font=font, anchor="mm", fill=255, stroke_width=bold)
			t = 0.0 if turn is None else np.radians(turn) + (at + run / 2) / up
			if t:
				one = one.rotate(-np.degrees(t), Image.Resampling.BICUBIC, expand=True)
			spot = round(n / 2 + up * np.sin(t) * PLACARD - one.width / 2), round(n / 2 - up * np.cos(t) * PLACARD - one.height / 2)
			image.paste(tone, spot, one)
			cover.paste(255, spot, one)
			at += run

	if kind == "cap":
		blue = (30, 26, 150)
		for radius, tone in ((2.78, blue), (2.70, (236, 236, 234)), (1.46, blue)):
			disc(radius, tone)
		word("AVGAS MIN GRADE 100LL", 0.2, blue, 2.05, 0)
		for text, up in (("46.0 US GALLONS", -1.72), ("(174.1 LITERS)", -2.02), ("TOTAL USABLE CAPACITY", -2.32)):
			word(text, 0.14, blue, up)
	else:
		for radius, tone in ((1.57, (232, 112, 44)), (1.14, (236, 236, 234)), (0.53, (26, 26, 28)), (0.33, (150, 152, 150))):
			disc(radius, tone)
		for turn in (60, 180, 300):
			word("NO FUEL", 0.22, (240, 240, 238), 1.36, turn, 1)
		for text, high, up in (("TOTAL USABLE CAPACITY", 0.24, 2.08), ("4.0 US GALLONS (15.1 LITERS)", 0.24, 2.55), ("USE ONLY AL-5 (DTD-406B) FLUID", 0.24, 3.02), ("TKS ICE PROTECTION FLUID", 0.34, 3.56)):
			word(text, high, (34, 34, 36), up, None, 1)
	table = np.array([linear((v, v, v))[0] for v in range(256)], np.float32)
	return table[np.asarray(image)], np.asarray(cover, np.float32) / 255


def placed(p, at, texel, kind):
	"""The placard's colour at each point of the wing's upper skin, each averaged over its texel, and what it covers."""
	sheet, cover = placard(kind)
	s, c = LINES[at]
	colour, share = np.zeros((len(p), 3), np.float32), np.zeros(len(p), np.float32)
	shift = (np.arange(4) + 0.5) / 4 - 0.5
	for u in shift:
		for v in shift:
			x = ((c * np.sign(p[:, 2]) - p[:, 2] + u * texel + REACH) * PLACARD).astype(int)
			y = ((s - p[:, 0] + v * texel + REACH) * PLACARD).astype(int)
			m = (x >= 0) & (x < len(cover)) & (y >= 0) & (y < len(cover))
			k = cover[y[m], x[m]]
			colour[m] += sheet[y[m], x[m]] * k[:, None]
			share[m] += k
	return colour / np.maximum(share, 1e-6)[:, None], share / 16


@functools.cache
def stencil():
	"""NO STEP, cropped to its letters."""
	font = ImageFont.load_default(120)
	x0, y0, x1, y1 = font.getbbox("NO STEP", stroke_width=3)
	mask = Image.new("L", (x1 - x0, y1 - y0))
	ImageDraw.Draw(mask).text((-x0, -y0), "NO STEP", fill=255, font=font, stroke_width=3)
	return np.asarray(mask.crop(mask.getbbox()), np.float32) / 255


def stepped(p, texel):
	"""What NO STEP covers at each point of the wing's top: each line [FS, BL, FS, BL] by its foot from its inboard end, read from behind the
	wing on either side."""
	mask, share = stencil(), np.zeros(len(p), np.float32)
	high, wide = mask.shape
	for s0, b0, s1, b1 in LINES["step"]:
		for sign in (1, -1):
			a, b = (np.array(v, float) for v in ((s0, b0), (s1, b1)))
			a, b = (a, b) if sign > 0 else (b * [1, -1], a * [1, -1])   # from left to right for someone looking forward
			along_, scale = (b - a) / np.linalg.norm(b - a), wide / np.linalg.norm(b - a)
			up = np.array([-along_[1], along_[0]])   # forward of the line
			d = p[:, [0, 2]] - a
			for u in (-0.25, 0.25):
				for v in (-0.25, 0.25):
					x, y = ((d @ along_ + u * texel) * scale).astype(int), (high - (d @ up + v * texel) * scale).astype(int)
					m = (x >= 0) & (x < wide) & (y >= 0) & (y < high) & (d @ along_ > 0)
					share[m] += mask[y[m], x[m]] / 4
	return share


def plated(out, back, texel):
	"""The maker's plate at each point, inches out along the blade and back from its middle: its colour, averaged over the texel, and
	what it covers. It reads from the root out, its foot toward the trailing edge."""
	picture, cover = decal()
	_, _, long, half = LINES["blade"]["oval"]
	high, broad = cover.shape
	colour, share = np.zeros((len(out), 3), np.float32), np.zeros(len(out), np.float32)
	shift = (np.arange(6) + 0.5) / 6 - 0.5
	for u in shift:
		for v in shift:
			x = np.floor((out + u * texel + long) / (2 * long) * broad).astype(int)
			y = np.floor((back + v * texel + half) / (2 * half) * high).astype(int)
			m = (x >= 0) & (x < broad) & (y >= 0) & (y < high)
			k = cover[y[m], x[m]]
			colour[m] += picture[y[m], x[m]] * k[:, None]
			share[m] += k
	return colour / np.maximum(share, 1e-6)[:, None], share / len(shift) ** 2


def blades(p, normal, texel, turn, count):
	"""A blade's finish from how far out it lies and how far behind the leading edge: black, its bands and the maker's plate on the
	face that looks ahead, the de-icing boot, and bare metal along the leading edge."""
	f, k = LINES["blade"], A.blade_shape(count)
	f = {**f, **(f["four"] if count == 4 else {})}
	_, up, side = A.about(p).T
	r, across = up * np.cos(turn) + side * np.sin(turn), side * np.cos(turn) - up * np.sin(turn)
	lead, twist = A.curved(k[:, [0, 1]])(r), np.radians(A.curved(k[:, [0, 3]])(r))
	back = lead - across / np.cos(twist)
	ahead = (normal[:, 0] > 0).astype(np.float32)
	colour = np.tile(np.array(linear((30, 30, 32)), np.float32), (len(p), 1))
	reach, wide = f["boot"]
	boot = np.maximum(r - reach, back - wide)
	colour = B.over(colour, np.array(linear((22, 22, 23)), np.float32), B.covered_at(boot, texel))
	colour = B.over(colour, np.array(linear((13, 13, 14)), np.float32), B.covered_at(np.abs(boot) - 0.03, texel))
	for low, high in f["bands"]:
		colour = B.over(colour, np.array(linear((214, 216, 216)), np.float32), B.covered_at(np.maximum(low - r, r - high), texel) * ahead)
	at, middle, long, half = f["oval"]
	near = np.flatnonzero((np.abs(r - at) < long + 0.2) & (np.abs(back - middle) < half + 0.2) & (ahead > 0))
	plate, share = plated(r[near] - at, back[near] - middle, np.broadcast_to(texel, r.shape)[near])
	colour[near] = B.over(colour[near], plate, share)
	bare = B.covered_at(np.maximum(f["edge"][0] - r, back - f["edge"][1]), texel)
	colour = B.over(colour, np.array(linear((150, 142, 122)), np.float32), bare)
	return colour, 0.45 - 0.08 * bare, 0.8 * bare


def along(x, y, line, width):
	"""How far a point lies outside a stroke along a line."""
	return np.min([B.stroke(x, y, a, b, width) for a, b in zip(line[:-1], line[1:])], 0)


def fittings(lines, s, w, out, size):
	"""A wheel fairing's joints and fittings: how much of each texel is bare metal, and how much a dark edge. out: how far
	outboard of its own middle, where its two sides differ."""
	outer, other = (np.ones(len(s), bool),) * 2 if out is None else (out > 0, out < 0)
	bare, edge = np.zeros(len(s)), np.zeros(len(s))

	def disc(at, radius, on, rim=0.06):
		d = np.hypot(s - at[0], w - at[1])
		return B.covered_at(d - radius, size) * on, B.covered_at(np.abs(d - radius) - rim, size) * on

	hinge = np.array(lines["hinge"], float)
	bar = along(s, w, hinge, 0.11)
	bare = np.maximum(bare, B.covered_at(bar, size) * outer)
	for d, on in ((along(s, w, lines["door"], 0.04), outer), (np.abs(bar) - 0.03, outer), (along(s, w, A.through(lines["seam"], 6), 0.04), other)):
		edge = np.maximum(edge, B.covered_at(d, size) * on)
	rounds = [(lines["latch"][:2], lines["latch"][2], outer)] + [(at, 0.13, other) for at in lines["screws"]]
	if "jack" in lines:
		rounds.append((lines["jack"][:2], lines["jack"][2], outer))
	for at, radius, on in rounds:
		inside, rim = disc(at, radius, on)
		bare, edge = np.maximum(bare, inside), np.maximum(edge * (1 - inside), rim)
	for one in ([lines["hole"]] if "hole" in lines else []) + ([[*lines["jack"][:2], 0.11]] if "jack" in lines else []):
		edge = np.maximum(edge, disc(one[:2], one[2], outer)[0])
	return bare, edge


def brush(soup, variant):
	names = sorted(set(soup.patch))
	patch = np.array([names.index(n) for n in soup.patch])
	head = [n.split(".")[0] for n in names]
	white = np.array([f == "white" for f in soup.paint])
	plain = list(PLAIN)
	flatly = np.array([plain.index(f) if f in PLAIN else -1 for f in soup.paint])
	finish = [np.array([PLAIN[f][i] for f in plain], np.float32) for i in range(3)]
	kind = np.array([1 if h in SIDE else 2 if n.startswith("pant.main") else 3 if n.startswith("pant.nose") else 4 if h == "blade" and n[6:].isdigit() else 5 if n == "spinner" else 0 for n, h in zip(names, head)])
	finned = np.array([h == "fin" for h in head])
	flat = np.array([h in ("wing", "tip", "tailplane") for h in head])
	above = np.array([h == "wing" for h in head])
	sides = {}   # drawn when first asked for: the wings' sheet never does
	tone = {k: np.array(linear(v), np.float32) for k, v in TONE.items()}
	fin = np.array(FACTS["fin"]["leading"], float)
	count = max([int(n[6:]) for n, k in zip(names, kind) if k == 4], default=1)
	chin = FACTS["nose"]["chin"]
	frame = A.through(chin["flange"], 4)
	split = LINES["seams"][1][0]   # where the side picture takes the split over
	faced = np.array([h in ("nose", "inlet") for h in head])
	joints = A.through(chin["joint"]["line"], 4), frame, frame * [1, -1]
	inner = float(A.flown([157.0, 58.0, FACTS["gear"]["main"]["middle"]])[2])   # the main fairings' own middle

	def lay(y, x, t, where, normal, sky, texel):
		p, n = inches(where), len(t)
		size = np.broadcast_to(np.asarray(texel, np.float32) / 0.0254, (n,))
		what, k = patch[t], kind[patch[t]]
		colour = np.tile(tone["base"], (n, 1))
		metal = np.full(n, flake("base") / 255, np.float32)
		rough = np.full(n, GLOSS, np.float32)
		for sign in (1, -1):
			m = np.flatnonzero((k == 1) & ((p[:, 2] >= 0) == (sign > 0)))
			if not len(m):
				continue
			if sign not in sides:
				sides[sign] = Side(variant, sign)
			got = sides[sign].over(p[m, 0], p[m, 1], normal[m], size[m])
			length = np.where(normal[m, 1] > LEVEL, (p[m, 0] - FRAME[0]) // LENGTH, -1).astype(int)
			for i in np.unique(length[length >= 0]):
				frame = crown(int(i))
				if (sign, i) not in sides:
					sides[sign, i] = Side(variant, sign, frame, (DOTS, 6 * DOTS))
				q = np.flatnonzero((length == i) & (p[m, 1] > frame[2] + 0.1) & (p[m, 1] < frame[3] - 0.1))
				got[q] = sides[sign, i].over(p[m[q], 0], p[m[q], 1], normal[m[q]], size[m[q]])
			colour[m], metal[m] = got[:, :3], got[:, 3]
		for code, which in ((2, "main"), (3, "nose")):
			m = np.flatnonzero(k == code)
			if len(m):
				for shape in LIVERY["fairing"][which]:
					colour[m] = B.over(colour[m], tone["line"], B.covered_at(B.polygon(p[m, 0], p[m, 1], shape), size[m]))
		for i in np.unique(what[k == 4]):
			m = np.flatnonzero(what == i)
			colour[m], rough[m], metal[m] = blades(p[m], normal[m], size[m], 2 * np.pi * (int(names[i][6:]) - 1) / count, count)
		m = k == 5
		colour[m], rough[m], metal[m] = SPUN
		bare, edge = np.zeros(n, np.float32), np.zeros(n, np.float32)
		m = np.flatnonzero((k == 1) & (p[:, 0] < 82) & (p[:, 1] < 95) & (np.abs(p[:, 2]) < 7) & (normal[:, 1] < 0.1))
		if len(m):   # the lower cowl's joint, and the window's frame let into it
			edge[m] = B.covered_at(np.min([along(p[m, 0], p[m, 2], line, 0.1) for line in joints], 0), size[m])
		m = np.flatnonzero(faced[what] & (p[:, 0] < split[0]))
		edge[m] = np.maximum(edge[m], B.covered_at(np.abs(p[m, 1] - split[1]) - 0.05, size[m]))   # the halves' split, across the front
		m = np.flatnonzero(flat[what])
		if len(m):
			bare[m], edge[m] = panels(p[m], normal[m], size[m])
		m = np.flatnonzero(finned[what])
		if len(m):
			f = LINES["ice"]["fin"]
			d = np.maximum(p[m, 0] - np.interp(p[m, 1], *fin.T) - f["deep"], np.maximum(f["span"][0] - p[m, 1], p[m, 1] - f["span"][1]))
			bare[m], edge[m] = B.covered_at(d, size[m]), B.covered_at(np.abs(d - 0.07) - 0.08, size[m])
		for code, which in ((2, "main"), (3, "nose")):
			m = np.flatnonzero(k == code)
			if len(m):
				bare[m], edge[m] = fittings(LINES["fairing"][which], p[m, 0], p[m, 1], np.abs(p[m, 2]) - inner if code == 2 else None, size[m])
		m = np.flatnonzero(above[what])
		if len(m):
			q, b, up = p[m, 0], np.abs(p[m, 2]), normal[m, 1] > 0
			ring = np.full(len(m), 99.0)
			for s, c, long, wide in LINES["covers"]:
				far = np.hypot(np.maximum(np.abs(b - c) - (long - wide), 0), q - s)
				ring = np.minimum(ring, np.where(up, 99, np.abs(far - wide)))
			edge[m] = np.maximum(edge[m], 0.75 * B.covered_at(ring - 0.05, size[m]))
		b = np.abs(p[:, 2])
		m = np.flatnonzero((normal[:, 1] > 0.5) & (p[:, 0] > 134) & (p[:, 0] < 190) & (b > 25) & (b < 38) & (above[what] | (k == 1)))
		if len(m):   # the walkway: a rough grey, a pale edge round it
			d = B.polygon(p[m, 0], b[m], LINES["walkway"])
			colour[m] = B.over(colour[m], colour[m] * 0.78, B.covered_at(d, size[m]))
			colour[m] = B.over(colour[m], tone["base"], B.covered_at(np.abs(d) - 0.07, size[m]))
			rough[m] += (0.85 - rough[m]) * B.covered_at(d, size[m])
			metal[m] *= 1 - B.covered_at(d, size[m])
		m = np.flatnonzero((normal[:, 1] > 0.5) & (p[:, 0] > 185) & (p[:, 0] < 194) & (b > 24) & (b < 43) & (k != 1))
		if len(m):
			share = stepped(p[m], size[m])
			colour[m] = B.over(colour[m], np.array(linear((34, 34, 36)), np.float32), share)
			metal[m] *= 1 - share
		for at in ("cap", "filler"):
			m = np.flatnonzero(above[what] & (normal[:, 1] > 0.5) & (np.maximum(np.abs(p[:, 0] - LINES[at][0]), np.abs(b - LINES[at][1])) < REACH))
			if len(m):
				got, share = placed(p[m], at, size[m], at)
				colour[m] = B.over(colour[m], got, share)
				metal[m] *= 1 - share
		colour = B.over(colour, np.array(BARE[0], np.float32), bare)
		rough += (BARE[1] - rough) * bare
		metal += (BARE[2] - metal) * bare
		colour = B.over(colour, np.array(linear((30, 30, 32)), np.float32), edge)
		metal *= 1 - edge
		rough += (0.6 - rough) * edge
		m = white[t]
		colour[m], metal[m], rough[m] = linear((232, 232, 228)), 0, 0.4
		m = flatly[t] >= 0
		colour[m], rough[m], metal[m] = (v[flatly[t[m]]] for v in finish)
		return colour.astype(np.float32), rough, metal, np.zeros(n, np.float32)
	return lay


def glaze(path, lettering, disc):
	"""What sheets.write has no word for: the panes made see-through, the registration's faces, which stay unseen until the game letters
	them (web/src/game/lettering.ts), and the disc the turning propeller is seen as. Neither is part of the shape: the bake would take
	them for a shade over the skin."""
	raw = path.read_bytes()
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20:20 + size]), bytearray(raw[28 + size:])
	points, faces, normals, places = lettering
	tone, rough, metal = (*linear(TONE["line"]), 0.0), GLOSS, 0.0
	document["materials"].append({"name": "registration", "alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorFactor": [round(v, 4) for v in tone], "metallicFactor": metal, "roughnessFactor": rough}})

	def accessor(array, kind, component, target, **bounds):
		data.extend(b"\0" * (-len(data) % 4))
		document["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": array.nbytes, "target": target})
		data.extend(array.tobytes())
		document["accessors"].append({"bufferView": len(document["bufferViews"]) - 1, "componentType": component, "count": len(array), "type": kind, **bounds})
		return len(document["accessors"]) - 1
	at = exterior.metres(points).astype(np.float32)
	attributes = {"POSITION": accessor(at, "VEC3", 5126, 34962, min=at.min(0).tolist(), max=at.max(0).tolist()),
		"NORMAL": accessor((normals * [-1, 1, 1]).astype(np.float32), "VEC3", 5126, 34962), "TEXCOORD_0": accessor(places.astype(np.float32), "VEC2", 5126, 34962)}
	document["meshes"].append({"name": "registration", "primitives": [{"attributes": attributes, "indices": accessor(faces.astype(np.uint32).reshape(-1), "SCALAR", 5125, 34963), "material": len(document["materials"]) - 1}]})
	document["nodes"].append({"name": "registration", "mesh": len(document["meshes"]) - 1})
	next(n for n in document["nodes"] if n["name"] == "airframe").setdefault("children", []).append(len(document["nodes"]) - 1)
	points, faces, normals, colours = disc
	document["materials"].append({"name": "propeller_disc", "alphaMode": "BLEND", "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.6}})
	at = (exterior.metres(points) - exterior.metres(exterior.A.DISC)).astype(np.float32)   # about the joint's own place
	attributes = {"POSITION": accessor(at, "VEC3", 5126, 34962, min=at.min(0).tolist(), max=at.max(0).tolist()),
		"NORMAL": accessor(normals.astype(np.float32), "VEC3", 5126, 34962), "COLOR_0": accessor(colours.astype(np.float32), "VEC4", 5126, 34962)}
	document["meshes"].append({"name": "propeller_disc", "primitives": [{"attributes": attributes, "indices": accessor(faces.astype(np.uint32).reshape(-1), "SCALAR", 5125, 34963), "material": len(document["materials"]) - 1}]})
	next(n for n in document["nodes"] if n["name"] == "propeller_disc")["mesh"] = len(document["meshes"]) - 1
	for m in document["materials"]:
		if m["name"] in SEEN:
			m["alphaMode"] = "BLEND"
			m["pbrMetallicRoughness"]["baseColorFactor"][3] = SEEN[m["name"]]
	data.extend(b"\0" * (-len(data) % 4))
	document["buffers"][0]["byteLength"] = len(data)
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)
