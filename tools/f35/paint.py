# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's paint, worked out for each texel from the place on the jet it shows. marks.json holds what the photos laid flat on the built
# shape show: tones (areas of tape, coating and glass) lie on a chart a side; joints and fastener rows are cast from their chart onto the
# shape and drawn on every chart that sees them; markings are laid square on the skin where they stand. A texel reads the chart it faces.
# numpy and Pillow alone.
#
# usage, for a look: python3 -B paint.py OUT.jpg CHART [u0 u1 v0 v1] [WIDTH]
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import airframe
import bays
import cockpit
import doors
import interior
import pod
import pylon

SPEC = airframe.FACTS["paint"]
MARKS = json.load(open(os.path.join(HERE, "marks.json")))
PAINTS = list(SPEC["paints"])      # a tone a chart's pixel can name; the first is the bare skin
TABLE = np.array([[*(np.array(SPEC["skin"]) * p[0] if not isinstance(p[0], list) else p[0]), p[1], p[2]] for p in SPEC["paints"].values()], np.float32)
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
CANT = math.radians(airframe.FACTS["paint"]["cant"])
OUT, UP = np.array([0, math.cos(CANT), -math.sin(CANT)]), np.array([0, math.sin(CANT), math.cos(CANT)])        # the port fin's outward face, and the way up it
FLIP = np.array([1, -1, 1])
X, Y, Z = np.eye(3)
TIP, FORE, AFT, TOP = {"f35a": (212, 445, 590, 120), "f35c": (262, 439, 602, 134), "f35b": (212, 445, 590, 120)}[airframe.JET]        # how far the charts reach: the wing's tip; the fin's front, rear and top
CHARTS = {   # across, up, toward the eye; its box (across, up), as drawn; pixels an inch
	"port": (X, Z, Y, (-2, 625, -46, 60), 14), "starboard": (-X, Z, -Y, (-625, 2, -46, 60), 14), "above": (X, -Y, Z, (-2, 625, -TIP, TIP), 12), "below": (X, Y, -Z, (-2, 625, -TIP, TIP), 12),
	"finleft": (X, UP, OUT, (FORE, AFT, 30, TOP), 18), "finright": (-X, UP * FLIP, OUT * FLIP, (-AFT, -FORE, 30, TOP), 18),
	"finleftin": (-X, UP, -OUT, (-AFT, -FORE, 30, TOP), 18), "finrightin": (X, UP * FLIP, -OUT * FLIP, (FORE, AFT, 30, TOP), 18),
}
TWIN = {"port": "starboard", "starboard": "port", "above": "above", "below": "below", "finleft": "finright", "finright": "finleft", "finleftin": "finrightin", "finrightin": "finleftin"}
CAST = ("skin", "radome", "canopy", "sensor")        # the finishes marks are cast on
FINS = ("fin", "rudder")
DEEP = 3        # pixels an inch of the charts' depths
# The jet's block letters: strokes in a unit box, corners cut
C_, D_ = 0.24, 0.16
LETTERS = {
	"0": [[(C_, 0), (1 - C_, 0), (1, D_), (1, 1 - D_), (1 - C_, 1), (C_, 1), (0, 1 - D_), (0, D_), (C_, 0)]], "1": [[(0.5, 0), (0.5, 1)]],
	"2": [[(0, 1 - D_), (C_, 1), (1 - C_, 1), (1, 1 - D_), (1, 0.62), (0, 0.24), (0, 0), (1, 0)]], "5": [[(1, 1), (0, 1), (0, 0.58), (1 - C_, 0.58), (1, 0.58 - D_), (1, D_), (1 - C_, 0), (C_, 0), (0, D_)]],
	"6": [[(1, 1 - D_), (1 - C_, 1), (C_, 1), (0, 1 - D_), (0, D_), (C_, 0), (1 - C_, 0), (1, D_), (1, 0.56 - D_), (1 - C_, 0.56), (0, 0.56)]],
	"A": [[(0, 0), (0, 1 - D_), (C_, 1), (1 - C_, 1), (1, 1 - D_), (1, 0)], [(0, 0.45), (1, 0.45)]], "B": [[(0, 0), (0, 1), (1 - C_, 1), (1, 1 - D_), (1, 0.52 + D_), (1 - C_, 0.52), (1, 0.52 - D_), (1, D_), (1 - C_, 0), (0, 0)], [(0, 0.52), (1 - C_, 0.52)]], "C": [[(1, 1 - D_), (1 - C_, 1), (C_, 1), (0, 1 - D_), (0, D_), (C_, 0), (1 - C_, 0), (1, D_)]],
	"D": [[(0, 0), (0, 1), (1 - C_, 1), (1, 1 - D_), (1, D_), (1 - C_, 0), (0, 0)]], "E": [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, 0.5), (0.8, 0.5)]], "F": [[(1, 1), (0, 1), (0, 0)], [(0, 0.5), (0.8, 0.5)]],
	"G": [[(1, 1 - D_), (1 - C_, 1), (C_, 1), (0, 1 - D_), (0, D_), (C_, 0), (1 - C_, 0), (1, D_), (1, 0.45), (0.55, 0.45)]], "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.5), (1, 0.5)]], "I": [[(0.5, 0), (0.5, 1)]],
	"J": [[(1, 1), (1, D_), (1 - C_, 0), (C_, 0), (0, D_)]], "K": [[(0, 0), (0, 1)], [(1, 1), (0, 0.45)], [(0.3, 0.6), (1, 0)]], "L": [[(0, 1), (0, 0), (1, 0)]], "M": [[(0, 0), (0, 1), (0.5, 0.5), (1, 1), (1, 0)]],
	"N": [[(0, 0), (0, 1), (1, 0), (1, 1)]], "P": [[(0, 0), (0, 1), (1 - C_, 1), (1, 1 - D_), (1, 0.45 + D_), (1 - C_, 0.45), (0, 0.45)]], "R": [[(0, 0), (0, 1), (1 - C_, 1), (1, 1 - D_), (1, 0.45 + D_), (1 - C_, 0.45), (0, 0.45)], [(0.5, 0.45), (1, 0)]],
	"S": [[(1, 1 - D_), (1 - C_, 1), (C_, 1), (0, 1 - D_), (0, 0.5 + D_), (C_, 0.5), (1 - C_, 0.5), (1, 0.5 - D_), (1, D_), (1 - C_, 0), (C_, 0), (0, D_)]], "T": [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]],
	"U": [[(0, 1), (0, D_), (C_, 0), (1 - C_, 0), (1, D_), (1, 1)]], "V": [[(0, 1), (0.5, 0), (1, 1)]], "W": [[(0, 1), (0.2, 0), (0.5, 0.6), (0.8, 0), (1, 1)]], "X": [[(0, 0), (1, 1)], [(0, 1), (1, 0)]], "Y": [[(0, 1), (0.5, 0.5), (1, 1)], [(0.5, 0.5), (0.5, 0)]],
	"7": [[(0, 1), (1, 1), (0.35, 0)]], "4": [[(0.78, 0), (0.78, 1), (0.6, 1), (0, 0.38), (0, 0.26), (1, 0.26)]], "3": [[(0, 1 - D_), (C_, 1), (1 - C_, 1), (1, 1 - D_), (1, 0.5 + D_), (1 - C_, 0.5), (1, 0.5 - D_), (1, D_), (1 - C_, 0), (C_, 0), (0, D_)], [(1 - C_, 0.5), (0.35, 0.5)]], "-": [[(0.1, 0.5), (0.9, 0.5)]], " ": [],
}
LETTERS["O"] = LETTERS["0"]


def inches(p):
	# The engine's places (or directions, shift 0) in the measuring frame
	return np.stack([airframe.FACTS["layout"]["origin"]["s"] - p[..., 0] / 0.0254, -p[..., 2] / 0.0254, p[..., 1] / 0.0254], -1)


def buffer(uv, near, size):
	# The nearest thing at each pixel: uv (n, 3, 2), near (n, 3), more is nearer
	w, h = size
	out = np.full(w * h, -np.inf, np.float32)
	steps = np.clip(np.ceil(np.linalg.norm(uv - np.roll(uv, 1, 1), axis=2).max(1) * 1.35), 1, 3000).astype(int)
	for n in np.unique(steps):
		rows = np.nonzero(steps == n)[0]
		i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
		keep = i + j < n
		a, b = (i[keep] + 1 / 3) / n, (j[keep] + 1 / 3) / n
		weight = np.stack([1 - a - b, a, b], 1)
		for some in np.array_split(rows, max(1, len(rows) * len(a) // 1000000)):
			at = np.einsum("pk,tkc->tpc", weight, uv[some]).reshape(-1, 2)
			far = np.einsum("pk,tk->tp", weight, near[some]).reshape(-1)
			x, y = np.floor(at[:, 0]).astype(int), np.floor(at[:, 1]).astype(int)
			ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
			np.maximum.at(out, (y * w + x)[ok], far[ok].astype(np.float32))
	return out.reshape(h, w)


class Chart:
	def __init__(self, name, corners):
		self.name = name
		self.across, self.up, self.out, (self.left, self.right, self.low, self.high), self.scale = CHARTS[name]
		self.size = round((self.right - self.left) * self.scale), round((self.high - self.low) * self.scale)
		self.deep = buffer(np.stack([(corners @ self.across - self.left) * DEEP, (self.high - corners @ self.up) * DEEP], -1), corners @ self.out, (round((self.right - self.left) * DEEP), round((self.high - self.low) * DEEP)))
		self.what, self.line = Image.new("L", self.size, 0), Image.new("L", self.size, 0)
		self.pen, self.scribe = ImageDraw.Draw(self.what), ImageDraw.Draw(self.line)

	def flat(self, p):
		return np.stack([p @ self.across, p @ self.up], -1)

	def pixel(self, uv):
		return [((u - self.left) * self.scale, (self.high - v) * self.scale) for u, v in uv]

	def depth(self, uv):
		# How near the skin stands at places on the chart; nan where nothing does
		j, i = np.floor((uv[..., 0] - self.left) * DEEP).astype(int), np.floor((self.high - uv[..., 1]) * DEEP).astype(int)
		inside = (i >= 0) & (j >= 0) & (i < self.deep.shape[0]) & (j < self.deep.shape[1])
		d = np.where(inside, self.deep[np.clip(i, 0, self.deep.shape[0] - 1), np.clip(j, 0, self.deep.shape[1] - 1)], np.nan)
		return np.where(np.isfinite(d), d, np.nan)

	def lift(self, uv):
		# Places on the chart lifted onto the skin
		uv = np.asarray(uv, float)
		return uv[..., :1] * self.across + uv[..., 1:] * self.up + self.depth(uv)[..., None] * self.out

	def seen(self, p, slack=1.5):
		return self.depth(self.flat(p)) < (p @ self.out) + slack

	def finish(self):
		self.what, self.line = np.asarray(self.what), np.asarray(self.line)


def places(chart, at):
	# A mark's points as its chart is drawn: across is the station, whichever way the chart runs; `above` gives y to port
	way = np.array([1 if CHARTS[chart][0][0] > 0 else -1, -1 if chart == "above" else 1])
	return np.asarray(at, float) * way


def spaced(uv, step):
	# Points along a line, no further apart than a step
	uv = np.asarray(uv, float)
	out = [uv[:1]]
	for a, b in zip(uv, uv[1:]):
		n = max(1, math.ceil(np.linalg.norm(b - a) / step))
		out.append(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
	return np.concatenate(out)


# --- markings laid on the skin ----------------------------------------------------
FINE = 28        # pixels an inch of a marking's sheet


def lettered(rows, high, stroke=None, wide=0.68, gap=0.34, lead=0.55, plain=False):
	# Rows of words in the jet's block letters, or in plain type where they are small: a sheet and its size in inches
	if plain:
		big = 72
		font = ImageFont.truetype(FONT, round(big / 0.72))
		cells = [font.getbbox(r) for r in rows]
		size = max(c[2] - c[0] for c in cells) + 8, round(big * (len(rows) + lead * (len(rows) - 1))) + 8
		sheet = Image.new("L", size, 0)
		for k, (words, c) in enumerate(zip(rows, cells)):
			ImageDraw.Draw(sheet).text(((size[0] - c[2] + c[0]) / 2 - c[0], 4 + k * big * (1 + lead) - c[1]), words, fill=255, font=font)
		return sheet, (size[0] * high / big, size[1] * high / big)
	stroke = stroke or high * 0.16
	pitch, k = high * (wide + gap), FINE * 3
	long = [sum(high * ((0.5 if c == " " else 0.18 if c in "I1" else wide) + gap) for c in r) - high * gap for r in rows]
	size = max(long) + 0.2, high * (len(rows) + lead * (len(rows) - 1)) + 0.2
	sheet = Image.new("L", (round(size[0] * k), round(size[1] * k)), 0)
	pen, w = ImageDraw.Draw(sheet), max(1, round(stroke * k))
	for n, words in enumerate(rows):
		x, top = (size[0] - long[n]) / 2, 0.1 + n * high * (1 + lead)
		for c in words:
			cell = high * (0.5 if c == " " else 0.18 if c in "I1" else wide)
			for line in LETTERS[c]:
				at = [((x + stroke / 2 + u * (cell - stroke)) * k, (top + stroke / 2 + (1 - v) * (high - stroke)) * k) for u, v in line]
				if line[0] == line[-1]:
					at.append(at[1])
				else:        # square ends
					for i, j in ((0, 1), (-1, -2)):
						(a, b), (c_, d) = at[i], at[j]
						r = math.hypot(a - c_, b - d)
						at[i] = (a + (a - c_) / r * w * 0.5, b + (b - d) / r * w * 0.5)
				pen.line(at, fill=255, width=w, joint="curve")
			x += cell + high * gap
	return sheet.resize((max(1, sheet.width // 3), max(1, sheet.height // 3)), Image.LANCZOS), size


def star(long):
	# The star and bars in one tone, as the jet wears it: what is blue is painted, what is white is left as skin
	r = long / 4.25
	k = FINE * 2
	size = long + 0.2, 2.25 * r + 0.2
	sheet = Image.new("L", (round(size[0] * k), round(size[1] * k)), 0)
	pen = ImageDraw.Draw(sheet)
	at = lambda u, v: ((size[0] / 2 + u * r) * k, (size[1] / 2 - v * r) * k)
	box = lambda u0, v0, u1, v1, f: pen.rectangle([*at(u0, v1), *at(u1, v0)], fill=f)
	for s in (-1, 1):
		a, b = sorted((s * 0.9, s * 2.125))
		box(a, -0.316, b, 0.434, 255)
		a, b = sorted((s * 0.9, s * 2.0))
		box(a, -0.191, b, 0.309, 0)
		box(a, 0.017, b, 0.101, 255)
	pen.ellipse([*at(-1.125, 1.125), *at(1.125, -1.125)], fill=255)
	pen.polygon([at(m * math.cos(math.pi * (0.5 + i / 5)), m * math.sin(math.pi * (0.5 + i / 5))) for i, m in enumerate((1, 0.382) * 5)], fill=0)
	return sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS), size


def shaped(e):
	# A marking's sheets by paint, and their size: [(sheet, paint)], (across, up)
	kind = e["kind"]
	if kind == "text":
		sheet, size = lettered(e["rows"], e["high"], e.get("stroke"), e.get("wide", 0.68), e.get("gap", 0.34), e.get("lead", 0.55), e.get("plain", False))
		return [(sheet, e.get("paint", "stencil"))], size
	if kind == "star":
		sheet, size = star(e["long"])
		return [(sheet, e.get("paint", "stencil"))], size
	if kind == "stamp":        # a crest, traced from a photo as a picture of one tone
		sheet = Image.open(os.path.join(HERE, "stamps", e["file"])).convert("L")
		return [(sheet.filter(ImageFilter.GaussianBlur(0.6)), e.get("paint", "stencil"))], (e["wide"], e["wide"] * sheet.height / sheet.width)
	size = e["size"] if isinstance(e["size"], list) else [e["size"]] * 2
	k = FINE * 2
	sheet = Image.new("L", (round((size[0] + 0.2) * k), round((size[1] + 0.2) * k)), 0)
	pen, w = ImageDraw.Draw(sheet), round(e.get("line", 0) * k)
	at = lambda u, v: ((0.1 + size[0] * (u + 0.5)) * k, (0.1 + size[1] * (0.5 - v)) * k)
	shapes = {"disc": None, "half": [(math.cos(a) / 2, math.sin(a)-0.5) for a in np.linspace(0, math.pi, 14)], "box": [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)], "triangle": [(-0.5, 0.5), (0.5, 0.5), (0, -0.5)], "diamond": [(-0.5, 0), (0, 0.5), (0.5, 0), (0, -0.5)], "hex": [(-0.5, 0), (-0.25, 0.5), (0.25, 0.5), (0.5, 0), (0.25, -0.5), (-0.25, -0.5)]}
	if kind == "disc":
		pen.ellipse([*at(-0.5, 0.5), *at(0.5, -0.5)], fill=0 if w else 255, outline=255, width=max(w, 1))
	elif w:
		p = [at(u, v) for u, v in shapes[kind]]
		pen.line(p + p[:2], fill=255, width=w, joint="curve")
	else:
		pen.polygon([at(u, v) for u, v in shapes[kind]], fill=255)
	return [(sheet.resize((sheet.width // 2, sheet.height // 2), Image.LANCZOS), e.get("paint", "stencil"))], (size[0] + 0.2, size[1] + 0.2)


class Mark:
	# One marking on the skin: its middle, the ways across and up it, its reach and sheets
	def __init__(self, e, chart, at, lean):
		uv = places(chart.name, at)
		sheets, self.size = shaped(e)
		reach = max(min(self.size) / 2, 1.0)
		ring = uv + np.array([[0, 0]] + [[reach * math.cos(a), reach * math.sin(a)] for a in np.arange(0, 2 * math.pi, math.pi / 6)])
		p = chart.lift(ring)
		p = p[np.isfinite(p).all(1)]
		if len(p) < 4:
			raise SystemExit(f"a marking lies off the skin: {chart.name} {at} {e}")
		near = np.median(p @ chart.out)
		p = p[np.abs(p @ chart.out - near) < 3 + reach]
		normal = np.linalg.svd(p - p.mean(0))[2][2]
		normal *= np.sign(normal @ chart.out)
		a = math.radians(lean)
		up = -math.sin(a) * chart.across + math.cos(a) * chart.up
		self.up = up - (up @ normal) * normal
		self.up /= np.linalg.norm(self.up)
		across = math.cos(a) * chart.across + math.sin(a) * chart.up
		across = across - (across @ normal) * normal - (across @ self.up) * self.up
		self.across, self.normal, self.middle = across / np.linalg.norm(across), normal, chart.lift(uv)
		if not np.isfinite(self.middle).all():
			self.middle = p.mean(0)
		self.radius = math.hypot(*self.size) / 2
		self.sheets = [(np.asarray(s, np.float32) / 255, PAINTS.index(paint)) for s, paint in sheets]
		self.over = e.get("over", False)

	def lay(self, p, n, colour):
		near = np.flatnonzero((np.abs(p[:, 0] - self.middle[0]) < self.radius) & (np.abs(p[:, 1] - self.middle[1]) < self.radius + 1))
		if not len(near):
			return
		d = p[near] - self.middle
		u, v, away = d @ self.across, d @ self.up, d @ self.normal
		ok = (np.abs(u) < self.size[0] / 2) & (np.abs(v) < self.size[1] / 2) & (np.abs(away) < 1.5 + self.radius * 0.5) & (n[near] @ self.normal > 0.35)
		near, u, v = near[ok], u[ok], v[ok]
		for sheet, paint in self.sheets:
			h, w = sheet.shape
			x, y = np.clip((u / self.size[0] + 0.5) * w - 0.5, 0, w - 1.001), np.clip((0.5 - v / self.size[1]) * h - 0.5, 0, h - 1.001)
			j, i = x.astype(int), y.astype(int)
			a, b = x - j, y - i
			cover = (sheet[i, j] * (1 - a) * (1 - b) + sheet[i, np.minimum(j + 1, w - 1)] * a * (1 - b) + sheet[np.minimum(i + 1, h - 1), j] * (1 - a) * b + sheet[np.minimum(i + 1, h - 1), np.minimum(j + 1, w - 1)] * a * b)[:, None].astype(np.float32)
			colour[near] = colour[near] * (1 - cover) + TABLE[paint] * cover


# --- wear -------------------------------------------------------------------------
def noise(p, seed):
	# Smooth noise from -1 to 1 on a lattice a unit across
	q = np.floor(p).astype(np.int64)
	f = (p - q).astype(np.float32)
	f = f * f * (3 - 2 * f)
	out = np.zeros(len(p), np.float32)
	for c in range(8):
		o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
		h = ((q + o) * np.array([73856093, 19349663, 83492791])).sum(1) + seed * 1000003
		h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
		h = ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 32767.5 - 1
		out += h * np.where(o, f, 1 - f).prod(1).astype(np.float32)
	return out


def encoded(c):
	# Linear light to sRGB, 0 to 1
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)


class Paint:
	def __init__(self, corners, fins):
		# corners: every painted triangle at rest, measuring frame, to cast the marks on; fins: which are the fins' own, which nothing hides on their charts
		self.charts = {name: Chart(name, corners[fins] if name.startswith("fin") else corners) for name in CHARTS}
		self.marks = []
		for name, entries in MARKS["charts"].items():
			for e in entries:
				if airframe.JET not in e.get("only", airframe.JET):        # one jet's own
					continue
				for twin in (False, True) if e.get("both") else (False,):
					self.mark(e, name, twin)
		for name, line in cockpit.edges().items():
			for side in (1, -1):
				self.ruled(line * [1, side, 1], {"dark": 0.7, "wide": 0.3} if name == "frame" else {"dark": 0.55, "wide": 0.5})
		for door, line in bays.OUTLINE.items():
			line = np.array(line, float)
			for side in (1, -1):
				self.joint({"at": ((line if door in (*bays.AFT, *bays.WHOLE) else np.concatenate([line, line[:1]])) * [1, side]).tolist(), "wide": 0.22, "dark": 0.75}, "below", False)
		for door, chart in (("fan_door", "above"), ("auxiliary", "above"), ("exhaust", "below"), ("tail", "below"), ("roll", "below")) if airframe.FACTS.get("lift") else ():        # the B's: a pair meets on the middle
			line = np.array(airframe.FACTS["lift"][door]["outline"], float)
			for side in (1, -1):
				self.joint({"at": ((line if door == "fan_door" else np.concatenate([line, line[:1]])) * [1, side]).tolist(), "wide": 0.22, "dark": 0.75}, chart, False)
			if door == "exhaust":        # sealing tape round each of the pair
				for side in (1, -1):
					pen, tape = self.charts[chart], doors.shrunk(line, 1.0)
					pen.pen.line(pen.pixel(places(chart, np.concatenate([tape, tape[:1]]) * [1, side])), fill=PAINTS.index("tape"), width=round(1.3 * pen.scale), joint="curve")
		for chart in self.charts.values():
			chart.finish()

	def mark(self, e, name, twin):
		chart, at = self.charts[TWIN[name] if twin else name], np.array(e["at"], float)
		if twin and TWIN[name] == name:        # over the centreline on the same chart
			at = at * [1, -1]
		if e["kind"] == "tone":
			chart.pen.polygon(chart.pixel(places(chart.name, at)), fill=PAINTS.index(e["paint"]))
			edge = chart.lift(spaced(places(chart.name, np.concatenate([at, at[:1]])), 0.5))
			leap = np.linalg.norm(np.diff(edge, axis=0), axis=1).max()        # an edge that leaps lies half on what stands behind
			if leap < 4 and not e.get("alone"):        # and on whichever other chart sees the whole of it
				for other in self.charts.values():
					if other is not chart and other.seen(edge).all():
						other.pen.polygon(other.pixel(other.flat(edge)), fill=PAINTS.index(e["paint"]))
		elif e["kind"] == "band":        # a strip of tape, `wide` across
			chart.pen.line(chart.pixel(places(chart.name, at)), fill=PAINTS.index(e["paint"]), width=max(1, round(e["wide"] * chart.scale)), joint="curve")
		elif e["kind"] in ("joint", "screws"):
			(self.joint if e["kind"] == "joint" else self.screws)({**e, "at": at.tolist()}, chart.name, twin)
		else:
			lean = e.get("lean", 0)
			if twin:
				lean = 180 + lean if TWIN[name] == name and e.get("turned", True) else -lean
			for spot in at.reshape(-1, 2):
				self.marks.append(Mark(e, chart, spot, lean))

	def cast(self, e, name):
		at = e["at"] + e["at"][:1] if e.get("closed") else e["at"]
		return self.charts[name].lift(spaced(places(name, at), 0.4))

	def joint(self, e, name, twin):
		# A joint's line, drawn on every chart that sees it, as wide on the skin whichever way the chart looks at it
		self.ruled(self.cast(e, name), e)

	def ruled(self, p, e):
		for chart in self.charts.values():
			uv = chart.flat(p)
			ok = np.isfinite(p).all(1) & chart.seen(np.nan_to_num(p))
			for k in range(len(p) - 1):
				if ok[k] and ok[k + 1] and np.linalg.norm(p[k + 1] - p[k]) < 2.5:
					chart.scribe.line(chart.pixel(uv[k : k + 2]), fill=round(255 * e.get("dark", 0.5)), width=max(1, round(e.get("wide", 0.14) * chart.scale)))

	def screws(self, e, name, twin):
		p = self.cast(e, name)
		p = p[np.isfinite(p).all(1)]
		if len(p) < 2:
			return
		way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
		p = np.stack([np.interp(np.arange(0.5, way[-1], e.get("pitch", 1.6)), way, p[:, k]) for k in range(3)], 1)
		for chart in self.charts.values():
			r = max(e.get("size", 0.3) / 2 * chart.scale, 0.8)
			for (x, y), ok in zip(chart.pixel(chart.flat(p)), chart.seen(p)):
				if ok:
					chart.scribe.ellipse((x - r, y - r, x + r, y + r), fill=round(255 * e.get("dark", 0.3)))

	def skin(self, p, n, fin, texel):
		# Colour, roughness, metalness and relief (metres) at places of the skin (inches). fin: which are the fins'; texel: inches
		names = list(self.charts)
		face = np.stack([n @ self.charts[k].out for k in names], 1)
		face[:, [k.startswith("fin") for k in names]] += np.where(fin, 0, -9)[:, None]
		face[:, [not k.startswith("fin") for k in names]] += np.where(fin, -9, 0)[:, None]
		which = face.argmax(1)
		colour, dark = np.zeros((len(p), 5), np.float32), np.zeros(len(p), np.float32)
		for k in np.unique(which):
			chart, at = self.charts[names[k]], np.flatnonzero(which == k)
			seen, uv = chart.seen(p[at], 2.0), chart.flat(p[at])
			for a in (-0.25, 0.25):
				for b in (-0.25, 0.25):
					j = np.clip(((uv[:, 0] + a * texel[at] - chart.left) * chart.scale).astype(np.int32), 0, chart.size[0] - 1)
					i = np.clip(((chart.high - uv[:, 1] - b * texel[at]) * chart.scale).astype(np.int32), 0, chart.size[1] - 1)
					colour[at] += TABLE[np.where(seen, chart.what[i, j], 0)] * 0.25
					dark[at] += np.where(seen, chart.line[i, j], 0) * np.float32(0.25 / 255)
		for mark in self.marks:
			mark.lay(p, n, colour)
		w = SPEC["wear"]
		cloud = noise(p / 23, 1) * 0.6 + noise(p / 6.4, 2) * 0.4
		streak = noise(p / [36, 2.6, 2.6], 3)
		tone = 1 + w["cloud"] * cloud + w["streak"] * np.minimum(streak, 0.3) + w["grain"] * noise(p * 4.8, 4)
		return colour[:, :3] * (tone * (1 - dark))[:, None], np.clip(colour[:, 3] + 0.05 * cloud + 0.15 * dark, 0.05, 1), colour[:, 4], -0.0003 * dark


def fitting(p, finish):
	# The same for a plain finish, by its kind: colour, roughness, metalness
	base, rough, metal = interior.F["finishes"][finish[4:]] if finish.startswith("pit_") else SPEC["finishes"][finish]        # the cockpit's own
	cloud, fine = noise(p / 4.3, 5), noise(p / 0.7, 6)
	tone, sheen = 1 + 0.06 * cloud + 0.04 * fine, rough + 0.05 * cloud
	if finish in ("nozzle", "ceramic", "burner"):        # heat's stains run along the jet pipe
		turn = np.arctan2(p[:, 2] - airframe.FACTS["nozzle"]["axis"], p[:, 1])
		tone = tone + 0.22 * noise(np.stack([p[:, 0] / 18, turn * 5, turn * 0], -1), 7) + 0.1 * noise(np.stack([p[:, 0] / 7, turn * 17, turn * 0], -1), 8)
	elif finish == "white":        # grime where fluid and hands have been
		tone = tone - 0.10 * np.clip(noise(p / 9, 9) + 0.2, 0, 1)
	elif finish in ("cushion", "suit", "vest"):
		tone = tone + 0.10 * noise(p * [2, 2, 9], 10)
	elif finish == "store":        # the pylon's joints and fasteners
		tone = tone * (1 - 0.6 * pylon.lines(p))
	elif finish == "pod":
		tone = tone * pod.shade(p)
	return np.array(base, np.float32) * np.maximum(tone, 0.2)[:, None], np.clip(sheen, 0.05, 1), np.full(len(p), metal, np.float32)


def main():
	import look
	out, name, *rest = sys.argv[1:]
	made = look.made()
	mine = [(t, node.startswith(FINS)) for node, items in made.items() for t, f in items if f in CAST]
	coat = Paint(np.concatenate([t for t, _ in mine]), np.concatenate([np.full(len(t), fin) for t, fin in mine]))
	chart = coat.charts[name]
	box = [float(v) for v in rest[:4]] or [chart.left, chart.right, chart.low, chart.high]
	if chart.across[0] < 0 and rest:
		box[0], box[1] = -box[1], -box[0]
	width = int(rest[4]) if len(rest) > 4 else 1500
	k = width / (box[1] - box[0])
	x, y = np.meshgrid(box[0] + (np.arange(width) + 0.5) / k, box[3] - (np.arange(round((box[3] - box[2]) * k)) + 0.5) / k)
	p = chart.lift(np.stack([x, y], -1))
	hit = np.isfinite(p).all(-1)
	g = np.cross(np.gradient(np.nan_to_num(p), axis=1), np.gradient(np.nan_to_num(p), axis=0))
	n = g / np.maximum(np.linalg.norm(g, axis=-1), 1e-9)[..., None]
	n *= np.sign(n @ chart.out)[..., None]
	colour = coat.skin(p[hit], n[hit], np.full(int(hit.sum()), name.startswith("fin")), np.full(int(hit.sum()), 1 / k))[0]
	image = np.zeros((*hit.shape, 3))
	image[~hit] = (0.02, 0.03, 0.08)
	image[hit] = colour * 1.9
	Image.fromarray((encoded(image) * 255).astype(np.uint8)).save(out, quality=92)
	print(out, image.shape)


if __name__ == "__main__":
	main()
