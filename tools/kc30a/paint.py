# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The KC-30A's paint. Each surface's marks (markings.json) and joints (the
# CAD's lines) are drawn once on a flat chart in the coordinates they were
# measured in, and a texel of the model takes its colour from the chart at its
# own place on that surface. numpy and Pillow only, so the charts can be looked
# at without Blender: python3 paint.py FOLDER writes them as images.
import json, math, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import airframe as shape  # noqa: E402
import boom  # noqa: E402
import tail  # noqa: E402

RADIUS = shape.RADIUS
WAIST = RADIUS * math.pi / 2   # from the crown round to the middle height
KEEL = RADIUS * math.pi
COWL, POD = 1400.0, 430.0   # the radii the cowl's and the pod's charts are rolled out at
FINE = 4   # subsamples across a chart's pixel


def encoded(c):
	c = np.clip(np.asarray(c, float), 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


DECODE = np.where(np.arange(256) / 255 <= 0.04045, np.arange(256) / 255 / 12.92, ((np.arange(256) / 255 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def past(p):
	# Which places in the working frame lie outside the winglet's foot, which stands further out at its nose than at its trailing edge
	(s0, y0, _), (s1, y1, _) = shape.WINGLET["root"]
	return np.abs(p[:, 1]) > np.interp(p[:, 0], [s0, s1], [y0, y1])


class Chart:
	# A flat picture of a surface: its coordinates run from (u0, v0) to (u1,
	# v1), `mm` a pixel, sRGB colour with the finish's roughness beside it
	def __init__(self, u0, u1, v0, v1, mm, colour, rough):
		self.u0, self.v0, self.mm = u0, v0, mm
		self.width, self.height = int(math.ceil((u1 - u0) / mm)) + 1, int(math.ceil((v1 - v0) / mm)) + 1
		self.image = Image.new("RGB", (self.width, self.height), self.bytes(colour))
		self.rough = Image.new("L", (self.width, self.height), int(rough * 255))

	@staticmethod
	def bytes(colour):
		return tuple(int(round(float(v) * 255)) for v in encoded(colour))

	def stamp(self, box, draw, colour, alpha, rough):
		# Lays a colour through a mask drawn finely, a tile at a time: draw(d,
		# place) draws on a tile, place() taking chart points to it
		a0, b0 = (max(int((box[0] - self.u0) / self.mm) - 2, 0), max(int((box[1] - self.v0) / self.mm) - 2, 0))
		a1, b1 = (min(int((box[2] - self.u0) / self.mm) + 3, self.width), min(int((box[3] - self.v0) / self.mm) + 3, self.height))
		for y in range(b0, b1, 512):
			for x in range(a0, a1, 512):
				w, h = min(512, a1 - x), min(512, b1 - y)
				mask = Image.new("1", (w * FINE, h * FINE))
				place = lambda p, x=x, y=y: [tuple(q) for q in (((np.asarray(p, float) - [self.u0, self.v0]) / self.mm - [x, y] + 0.5) * FINE - 0.5).tolist()]
				mask = draw(mask, place) or mask
				if not mask.getbbox():
					continue
				mask = mask.convert("L").reduce(FINE)
				if alpha < 1:
					mask = mask.point(lambda v: int(v * alpha + 0.5))
				self.image.paste(self.bytes(colour), (x, y), mask)
				if rough is not None:
					self.rough.paste(int(rough * 255), (x, y), mask)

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
			r = width / self.mm * FINE / 2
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
		if len(p) > 2 or np.ptp(p, 0).min() < 600:
			self.stamp((*(p.min(0) - width), *(p.max(0) + width)), draw, colour, alpha, rough)
		else:
			whole = p
			for t in np.arange(0, 1, 0.1):
				p = whole[0] + (whole[1] - whole[0]) * np.array([[t], [t + 0.1]])
				self.stamp((*(p.min(0) - width), *(p.max(0) + width)), draw, colour, alpha, rough)

	def dots(self, places, radius, colour, alpha=1.0):
		# Round marks, a row or a field of them at once
		p = np.asarray(places, float)

		def draw(mask, place):
			d, r = ImageDraw.Draw(mask), radius / self.mm * FINE
			for x, y in place(p):
				d.ellipse([x - r, y - r, x + r, y + r], fill=1)

		self.stamp((*(p.min(0) - radius), *(p.max(0) + radius)), draw, colour, alpha, None)

	def sample(self, u, v, texel):
		# Colour (linear) and roughness at places on it, between its pixels, each
		# the mean over a texel's width
		x, y = (np.clip((np.asarray(q) - o) / self.mm, 0, n - 1.001) for q, o, n in ((u, self.u0, self.width), (v, self.v0, self.height)))
		i, j = x.astype(np.int32), y.astype(np.int32)
		f, g = (x - i).astype(np.float32), (y - j).astype(np.float32)
		if not hasattr(self, "pixels"):
			soft = ImageFilter.BoxBlur(max(texel / self.mm - 1, 0) / 2)
			self.pixels, self.roughs = np.asarray(self.image.filter(soft)), np.asarray(self.rough.filter(soft))
		out, rough = np.zeros((len(x), 3), np.float32), np.zeros(len(x), np.float32)
		for a, b, w in ((0, 0, (1 - f) * (1 - g)), (1, 0, f * (1 - g)), (0, 1, (1 - f) * g), (1, 1, f * g)):
			out += DECODE[self.pixels[j + b, i + a]] * w[:, None]
			rough += self.roughs[j + b, i + a] * w / 255
		return out, rough


# The boom's stencils, each letter's strokes in a box one wide and one tall
LETTERS = {
	"0": [[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]], "3": [[(0, 1), (1, 1), (1, 0), (0, 0)], [(0.2, 0.5), (1, 0.5)]], "9": [[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0.5), (1, 0.5)]],
	"A": [[(0, 0), (0, 0.7), (0.5, 1), (1, 0.7), (1, 0)], [(0, 0.4), (1, 0.4)]], "B": [[(0, 0), (0, 1), (0.8, 1), (0.9, 0.75), (0.8, 0.5), (1, 0.25), (0.9, 0), (0, 0)], [(0, 0.5), (0.8, 0.5)]],
	"C": [[(1, 1), (0, 1), (0, 0), (1, 0)]], "R": [[(0, 0), (0, 1), (1, 1), (1, 0.5), (0, 0.5)], [(0.4, 0.5), (1, 0)]],
}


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


def chain(lines):
	# A CAD part's separate lines joined end to end into one outline
	left = [np.asarray(q, float) for q in lines]
	out = left.pop(0)
	while left:
		ends = [(np.linalg.norm(out[-1] - q[k]), i, k) for i, q in enumerate(left) for k in (0, -1)]
		_, i, k = min(ends)
		q = left.pop(i)
		out = np.vstack([out, q if k == 0 else q[::-1]])
	return out


# How far the skin's widest place stands from the CAD's side view: a height on
# the fuselage's side as the way up its skin (g)
_roll = np.linspace(0.02, math.pi - 0.02, 1400)


def way(s, z):
	# The way up the skin from the middle height at a station and height
	s, z = np.atleast_1d(np.asarray(s, float)), np.atleast_1d(np.asarray(z, float))
	out = []
	for a, b in zip(s, z):
		q = shape.fuselage(np.full(_roll.shape, a), _roll)[:, 2]
		out.append(WAIST - RADIUS * float(np.interp(-b, -q, _roll)))
	return np.array(out)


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


# Each finish's roughness and metalness, none fully metallic: the viewer has no sky for it to reflect
SURFACE = {
	"skin": (0.56, 0), "radome": (0.5, 0), "lip": (0.32, 0.6), "bare": (0.34, 0.55), "duct": (0.6, 0), "lining": (0.5, 0), "rub": (0.6, 0), "dark": (0.85, 0), "nozzle": (0.42, 0.5), "blade": (0.38, 0.45),
	"spinner": (0.45, 0), "boom": (0.55, 0), "rudder": (0.6, 0), "aerial": (0.6, 0), "tunnel": (0.8, 0), "dome": (0.5, 0), "lamp": (0.15, 0),
	"hub": (0.4, 0.4), "propeller": (0.5, 0), "lens": (0.08, 0), "white": (0.5, 0), "amber": (0.2, 0), "primer": (0.6, 0), "strip": (0.35, 0),
	"leg": (0.42, 0.25), "chrome": (0.14, 0.9), "tyre": (0.88, 0), "rim": (0.42, 0), "cap": (0.38, 0.55), "brake": (0.5, 0), "hose": (0.55, 0), "link": (0.5, 0.2), "door": (0.55, 0), "well": (0.6, 0), "cove": (0.65, 0), "seal_black": (0.8, 0),
	"strap": (0.8, 0), "fold": (0.85, 0), "strake": (0.55, 0), "pole": (0.4, 0), "steel": (0.35, 0.5), "seal": (0.6, 0), "torn": (0.6, 0.2),
}
# The finishes that read their colour from a chart, where place() knows one
CHARTED = ("skin", "radome", "boom", "pole", "strake", "white", "bare", "lining", "lip")
# The letters of the trim scale, each its strokes across and up a cell
STROKES = {
	"O": [[(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]], "G": [[(1, 1), (0, 1), (0, 0), (1, 0), (1, 0.5), (0.55, 0.5)]], "N": [[(0, 0), (0, 1), (1, 0), (1, 1)]],
	"D": [[(0, 0), (0, 1), (0.75, 1), (1, 0.75), (1, 0.25), (0.75, 0), (0, 0)]], "S": [[(1, 1), (0, 1), (0, 0.5), (1, 0.5), (1, 0), (0, 0)]],
	"E": [[(1, 1), (0, 1), (0, 0), (1, 0)], [(0, 0.5), (0.8, 0.5)]], "T": [[(0, 1), (1, 1)], [(0.5, 1), (0.5, 0)]],
}
ROUND = 300.0   # the radius the pylon's top is rolled out at, about a line 250 under its crest
# The boom's chart: its underside, its port and starboard sides and its back, side by side, each this far along v
UNDER, PORT, STARBOARD, BACK = 0.0, 1300.0, 2600.0, 3900.0


def marked(name):
	# A measured mark's value from markings.json
	return json.loads((HERE / "markings.json").read_text())[name]["value"]


class Paint:
	def __init__(self, colours, panes=(), mouths={}, share=lambda island, finish: 1.0, doors={}):
		marks = json.loads((HERE / "markings.json").read_text())
		self.marks = {k: v["value"] for k, v in marks.items() if isinstance(v, dict) and "value" in v}
		self.traced = {k: v["value"] for k, v in marks["traced"].items()}
		self.cad = json.loads((HERE / "cad.json").read_text())
		self.tone = {k: np.array(v) for k, v in self.marks["tones"].items()}
		self.colours = {k: np.array(v, float) for k, v in colours.items()}
		self.skin, self.matte = self.colours["skin"], 0.56
		self.charts = {}
		self.laid = {}   # the skin each chart has coloured, square millimetres
		self.mouths = mouths   # each pod's hose tunnel where it meets the skin: stations, and turns from straight down
		self.doors = doors   # the gear's, closed: on the belly as (N, 3), port and starboard, and under the port wing as (station, out)
		self.panes = panes   # the flight deck's glass, each an outline (N, 3)
		self.inverse = self.rolled()
		self.share = share   # how dense an island's paint is, of its sheet's own

	def chart(self, name):
		if name not in self.charts:
			self.charts[name] = getattr(self, "draw_" + name.split(".")[0])(*name.split(".")[1:])
		return self.charts[name]

	# --- the fuselage: u the station, v round the skin from the crown, port positive
	def draw_fuselage(self):
		c = self.body = Chart(-20, 57420, -KEEL - 420, KEEL + 420, 5.0, self.skin, self.matte)
		m, tone = self.marks, self.tone
		sides = {"port": lambda p: np.asarray(p, float) * [1, -1] + [0, WAIST], "starboard": lambda p: np.asarray(p, float) * [1, 1] + [0, -WAIST]}

		def belly(polygons, colour, alpha=1.0, rough=None, line=None):   # both ends of the chart, which meet along the keel
			for turn in (1, -1):
				q = [np.stack([np.asarray(p, float)[:, 0], turn * KEEL - np.asarray(p, float)[:, 1]], -1) for p in polygons]
				if line:
					for p in q:
						c.line(p, line, colour, alpha, rough)
				else:
					c.fill(q, colour, alpha, rough)

		def seam(points, width=13, alpha=0.5):
			c.line(points, width, tone["line"], alpha)

		# the radome, a shade darker, and its joint
		c.fill([[(-20, -KEEL - 420), (1310, -KEEL - 420), (1310, KEEL + 420), (-20, KEEL + 420)]], self.colours["radome"], 1.0, 0.5)
		seam([(1310, -KEEL - 400), (1310, KEEL + 400)], 16, 0.7)
		for s in m["seams"]["around"]:
			seam([(s, -KEEL - 400), (s, KEEL + 400)])
		for place in sides.values():
			for line in m["seams"]["along"]:
				seam(place(line))
			c.line(place(m["seams"]["pale"]), 10, self.skin * 1.5, 0.5)
		# the wing fairing's black seal, both sides, its lines from the CAD's side view
		for name in ("fairing_front", "fairing_aft"):
			line = shape.LINES[name]
			line = line[:: max(len(line) // 60, 1)]
			line = line[np.abs(line[:, 1]) < 2815]
			g = way(line[:, 0], line[:, 1])
			for place in sides.values():
				c.line(place(np.stack([line[:, 0], g], -1)), 26, tone["black"], 0.85)
		for side, place in sides.items():
			self.side(c, side, place)
		for pane in self.panes:   # its black seal
			pane = np.asarray(pane, float)
			c.line(np.stack([pane[:, 0], self.round_(pane)], -1), 76, tone["black"], 0.95, 0.5, closed=True)
		self.belly(c, belly)
		self.crown(c)
		return c

	def side(self, c, side, place):
		m, tone = self.marks, self.tone
		fill = lambda polygons, *a, **k: c.fill([place(p) for p in polygons], *a, **k)
		line = lambda points, *a, **k: c.line(place(points), *a, **k)
		seam = lambda points, width=13, alpha=0.5, **k: line(points, width, tone["line"], alpha, **k)
		# doors: a darker band round each, a pale line over its top, the sill's
		# scuff plate, its window, its handle and the drip gutter over it
		doors = m["doors"]
		for name in ("door_1", "door_2", "door_3", "door_4"):
			spec = doors[name]
			if name == "door_3":
				f = shape.LAYOUT["door_3"]["value"]
				edge = box(f["fore"], f["aft"], float(way(32700, f["bottom"])[0]), float(way(32700, f["top"])[0]), 130)
			else:
				q = chain(self.cad["parts"][name]["lines"])
				q = q[:: max(len(q) // 90, 1)]
				edge = np.stack([q[:, 0], way(q[:, 0], q[:, 1])], -1)
			middle, reach = (edge.min(0) + edge.max(0)) / 2, np.ptp(edge, 0) / 2
			outer = middle + (edge - middle) * (1 + doors["band"] / reach)
			fill([outer, edge], self.skin * 0.72, 0.7)
			line(edge, 14, tone["black"], 0.75, closed=True)
			top = outer[outer[:, 1] > outer[:, 1].max() - 60]
			line(top[np.argsort(top[:, 0])], 14, tone["white"], 0.6)
			low = edge[:, 1].min()
			fill([box(edge[:, 0].min() + 60, edge[:, 0].max() - 60, low - 150, low - 60)], tone["beige"], 0.75)
			s, g = spec["window"]
			fill([ellipse(s, g, doors["radius"] + 26), ellipse(s, g, doors["radius"])], tone["white"], 0.8)
			fill([ellipse(s, g, doors["radius"])], tone["glass"], 1.0, 0.1)
			fill([box(s - 60, s + 60, g - 330, g - 300)], tone["line"], 0.45)
			line(spec["gutter"], 26, tone["ink"], 0.8)
		# cabin windows
		w = m["windows"]
		run = lambda q: [q[0] + q[2] * k for k in range(q[1] + 1)]
		blank = w["fore_blank"][side] + w["aft_blank"]
		every = sorted({*run(w["fore"]), 13122, *w["fore_blank"][side], *w["second"], *run(w["middle"]), *run(w["aft"])})
		every = [s for s in every if not 32150 < s < 33330 and (s in blank or all(abs(s - b) > 100 for b in blank))]
		for s in every:
			ring, glass = (box(s - q[0] / 2, s + q[0] / 2, w["g"] - q[1] / 2, w["g"] + q[1] / 2, q[0] * 0.47) for q in (w["ring"], w["glass"]))
			if s in blank:
				line(ring, 12, tone["line"], 0.45, closed=True)
				fill([glass], self.skin * 0.9, 0.5)
			else:
				fill([ring, glass], tone["white"], 0.9)
				fill([glass], tone["glass"], 1.0, 0.1)
				line(glass, 9, tone["black"], 0.6, closed=True)
		# formation strips: pale panels in dark borders
		form = m["formation"]
		border = form["border"]
		for s0, s1 in form["fore"]["groups"]:
			for low, high in (form["fore"]["upper"], form["fore"]["lower"]):
				self.strips(fill, [[(s0, low), (s1, low), (s1, high), (s0, high)]], border)
		s0_, s1_ = form["aft"]["groups"][0][0], form["aft"]["groups"][-1][1]
		for s0, s1 in form["aft"]["groups"]:
			for low, high, back in (form["aft"]["upper"], form["aft"]["lower"]):
				drop = lambda s: (back - low) * (s - s0_) / (s1_ - s0_)
				self.strips(fill, [[(s0, low + drop(s0)), (s1, low + drop(s1)), (s1, high + drop(s1)), (s0, high + drop(s0))]], border)
		seam([(7600, form["fore"]["line"]), (10660, form["fore"]["line"])], 10)
		for s, g in m["static"][side]:
			fill([ellipse(s, g, m["static"]["outer"]), ellipse(s, g, m["static"]["inner"])], tone["black"], 0.9)
			fill([ellipse(s, g, 22)], tone["black"], 0.9)
		for s, g in m["lamps"]["side"]:
			fill([ellipse(s, g, m["lamps"]["radius"])], tone["glass"] if side == "starboard" else tone["strip"] * 0.6, 0.9, 0.3)
		# the joint round the body behind the tailplane's plate, and its trim scale ahead of the opening
		s, low, high = self.marks["tail"]["joint"]
		seam([(s, float(way(s, z)[0])) for z in np.linspace(low, high, 12)])
		scale = self.marks["tail"]["scale"]
		on = lambda p: np.stack([np.asarray(p, float)[:, 0], way(*np.asarray(p, float).T)], -1)
		fill([on(scale["strip"])], tone["white"], 0.55)
		high, turn = scale["high"], 1 if side == "port" else -1
		for (s, z), words in ((scale["zero"], "O"), (scale["set"], "GND SET")):
			wide = 0.62 * high
			for k, letter in enumerate(words):
				middle = s + turn * (k - (len(words) - 1) / 2) * wide * 1.3
				for stroke in STROKES.get(letter, ()):
					line(on([(middle + turn * (x - 0.5) * wide, z + (y - 0.5) * high) for x, y in stroke]), 9, tone["ink"], 0.85)
			line(on([(s + (len(words) * 0.65 * wide + 12), z), (scale["tick"], z)]), 9, tone["ink"], 0.85)
		# the refuelling panel
		fuel = m["fuel"]
		line(box(*fuel["box"], fuel["radius"]), 13, tone["line"], 0.75, closed=True)
		for s, g in fuel["ports"]:
			line(ellipse(s, g, fuel["port_radius"]), 14, tone["line"], 0.8, closed=True)
			fill([ellipse(s, g, fuel["port_radius"] * 0.55)], tone["line"], 0.35)
			fill([box(s - 90, s + 90, g + 150, g + 168)], tone["ink"], 0.45)
		a = m["marks"]
		line(a["foot"], 40, tone["ink"], 0.85)
		s, g, size = a["vent"]
		fill([box(s - size / 2, s + size / 2, g - size / 2, g + size / 2)], tone["black"], 0.9)
		if side == "port":
			for s, h in a["drains"]:
				fill([ellipse(s, h - (KEEL - WAIST), 28)], tone["black"], 0.9)
				line([(s + 20, h - (KEEL - WAIST)), (s + 900, h - (KEEL - WAIST) - 60)], 26, tone["black"], 0.10)
			fill([box(10296, 10624, -640, -444)], self.skin * 0.8, 0.6)
			line(box(10296, 10624, -640, -444, 20), 11, tone["line"], 0.6, closed=True)
			c.fill([place(p) for p in self.traced["flag"]], tone["title"] * 0.9)
			title = [[(m["title"]["mirror"] - s, g + m["title"]["drop"]) for s, g in p] for p in self.traced["title"]]
			self.cargo(None, None, None)
		else:
			title = self.traced["title"]
			self.cargo(fill, line, seam)
		c.fill([place(p) for p in title], tone["title"])
		at, outer = m["roundels"][side], m["roundels"]["outer"]
		self.roundel(lambda polygons, *a, **k: c.fill([place(np.asarray(p) + at) for p in polygons], *a, **k), outer)

	def strips(self, fill, polygons, border):
		# A formation light: its pale panel, in two, inside a dark frame
		for p in polygons:
			p = np.asarray(p, float)
			fill([p], self.tone["black"], 0.85)
			(a, b, c, d) = p
			for t0, t1 in ((0.0, 0.5), (0.5, 1.0)):
				q = np.array([a + (b - a) * t0, a + (b - a) * t1, d + (c - d) * t1, d + (c - d) * t0])
				along, up = np.array([border, 0.0]), np.array([0.0, border])
				fill([q + np.array([along + up, up - along, -along - up, along - up])], self.tone["strip"], 1.0, 0.35)

	def cargo(self, fill, line, seam):
		if fill is None:
			return
		m, tone = self.marks["cargo"], self.tone
		for name in ("fore", "aft"):
			spec = m[name]
			s0, s1, low, high = spec["box"]
			line(box(s0, s1, low, high, spec["radius"]), 16, tone["black"], 0.75, closed=True)
			a, b = spec["hinge"]
			line([(s0 + 40, a), (s1 - 40, a)], 12, tone["line"], 0.6)
			for k in range(1, 10):
				s = s0 + (s1 - s0) * k / 10
				line([(s, a), (s, b)], 12, tone["line"], 0.6)
			p, q, g0, g1 = spec["handle"]
			line(box(p, q, g0, g1, 40), 12, tone["line"], 0.7, closed=True)
			fill([box(p + 60, q - 60, (g0 + g1) / 2 - 45, (g0 + g1) / 2 + 45, 30)], tone["line"], 0.7)
			self.stencil(fill, *spec["stencil"], 5)
		s0, s1, h0, h1 = m["bulk"]
		up = lambda h: abs(h) - (KEEL - WAIST)
		line(box(s0, s1, up(h0), up(h1), 90), 14, tone["black"], 0.75, closed=True)
		for s in (s0, s1):
			for h in (h0, h1):
				d, e = (60 if s == s0 else -60), (60 if up(h) == min(up(h0), up(h1)) else -60)
				line([(s + d, up(h)), (s, up(h)), (s, up(h) + e)], 20, tone["red"], 0.85)
		self.stencil(fill, s0 + 200, s1 - 250, (up(h0) + up(h1)) / 2 - 90, (up(h0) + up(h1)) / 2 + 60, 3)

	def stencil(self, fill, s0, s1, low, high, rows):
		# Small print, too fine to read at a texel's size: rows of broken bars
		step = (high - low) / rows
		for k in range(rows):
			g = low + step * (k + 0.5)
			s = s0
			n = k * 7 + 3
			while s < s1 - 40:
				n = (n * 29 + 11) % 97
				w = min(50 + n * 1.4, s1 - s)
				fill([box(s, s + w, g - step * 0.22, g + step * 0.22)], self.tone["ink"], 0.55)
				s += w + 32

	def roundel(self, fill, outer, facing=1, turn=0.0):
		# A ring with a kangaroo in it: facing 1 looks toward -u; turned about its middle, degrees
		inner = self.marks["roundels"]["inner"]
		fill([ellipse(0, 0, outer, count=120), ellipse(0, 0, outer * inner, count=120)], self.tone["ink"])
		p = np.array(self.traced["roo"]) * outer * [facing, 1]
		a = math.radians(turn)
		fill([p @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])], self.tone["ink"])

	def belly(self, c, lay):
		m, tone = self.marks, self.tone
		# the stripe the receiver's pilot lines up on, broken by what stands on it
		stripe = m["stripe"]
		at = stripe["at"][0]
		for s0, s1 in [*stripe["gaps"], [stripe["at"][1], None]]:
			lay([box(at, s0, -stripe["black"], stripe["black"])], tone["black"])
			lay([box(at, s0, -stripe["yellow"], stripe["yellow"])], tone["yellow"])
			at = s1
		for s, h in m["lamps"]["belly"]:
			a, b = m["lamps"]["belly_size"]
			lay([box(s - a / 2, s + a / 2, h - b / 2, h + b / 2, 18)], tone["line"])
			lay([box(s - a / 2 + 12, s + a / 2 - 12, h - b / 2 + 12, h + b / 2 - 12, 12)], tone["white"], 1.0, 0.25)
		slots = m["slots"]
		for s0, s1, h0, h1 in slots["red"]:
			lay([box(s0, s1, h0, h1, 50)], self.skin * 0.8)
			for k in range(2):
				s = s0 + (s1 - s0) * (0.3 + 0.4 * k)
				lay([box(s - 90, s + 90, h0 + 14, h1 - 14, 30)], tone["red"], 1.0, 0.25)
		border = m["formation"]["border"]
		for low, high in m["formation"]["belly"]["rows"]:
			for s0, s1 in m["formation"]["belly"]["groups"]:
				self.strips(lambda p, *a, **k: lay(p, *a, **k), [[(s0, low), (s1, low), (s1, high), (s0, high)]], border)
		for inlet in slots["inlets"]:   # flush inlets, a ramp widening aft into the dark
			(s, h), base, half = inlet["tip"], inlet["base"], inlet["half"]
			t = np.linspace(0, 1, 12)
			wide = half * (0.12 + 0.88 * t**1.7)
			run = s + (base - s) * t
			shapes = np.vstack([np.stack([run, h + wide], -1), np.stack([run[::-1], h - wide[::-1]], -1)])
			lay([shapes], tone["line"], 0.55)
			cut = run > s + (base - s) * 0.62
			lay([np.vstack([np.stack([run[cut], h + wide[cut] * 0.9], -1), np.stack([run[cut][::-1], h - wide[cut][::-1] * 0.9], -1)])], tone["black"], 0.9)
		for s0, s1, h0, h1 in slots["dark"]:
			lay([box(s0, s1, h0, h1, 20)], tone["black"], 0.85)
			if h1 - h0 > 200:
				for k in range(1, 5):
					h = h0 + (h1 - h0) * k / 5
					lay([[(s0 + 15, h), (s1 - 15, h)]], self.skin, 0.8, line=14)
		for s, h, r in slots["holes"]:
			lay([ellipse(s, h, r)], tone["black"], 0.9)
		aft = m["aft"]   # over the stowed boom: what its back closes into, the access door behind, the tail's drain
		s0, s1, half = aft["door"]
		outline = box(s0, s1, -half, half, aft["radius"])
		lay([np.vstack([outline, outline[:1]])], tone["black"], 0.55, line=14)
		for s0, s1, h0, h1 in aft["gaps"]:
			for side in (1, -1):
				lay([box(s0, s1, *sorted((side * h0, side * h1)), 12)], tone["black"], 0.9)
		for s0, s1, half in aft["pockets"]:
			lay([box(s0, s1, -half, half, 30)], tone["black"], 0.95)
		s, r = aft["cable"]
		lay([ellipse(s, 0, r)], tone["black"], 0.95)
		s, h, long, wide = aft["drain"]
		lay([ellipse(s, h, long / 2, wide / 2)], tone["black"], 0.9)
		# the gear's doors, along the lines they are cut by, and the panel between the main ones
		gear = m["gear"]
		for line in self.doors.get("belly", ()):
			around = self.round_(line)
			lay([np.stack([line[:, 0], np.where(line[:, 1] < 0, -1, 1) * KEEL - around], -1)], tone["black"], 0.8, line=16)
		s0, s1, half = gear["centre"]
		lay([np.vstack([box(s0, s1, -half, half, 60), box(s0, s1, -half, half, 60)[:1]])], tone["line"], 0.6, line=15)
		lay([[(gear["split"], -half), (gear["split"], half)]], tone["line"], 0.6, line=15)
		for s in gear["across"]:
			lay([[(s, -2600), (s, 2600)]], tone["line"], 0.5, line=13)
		digits, doors = self.marks["digits"], self.marks["nose_doors"]
		turn = np.linspace(math.pi, math.pi * 0.7, 300)   # the skin there, its own length against the chart's
		q = shape.fuselage(np.full(turn.shape, float(doors["middle"])), turn)
		run = np.append(0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1)))
		hinge = float(np.interp(shape.LAYOUT["gear"]["doors"]["nose"]["value"]["half"], q[:, 1], run))
		for side in (1, -1):   # on the nose gear's aft doors, upright as they hang: the number, a darker patch, its small print
			on = lambda along, down, side=side: np.stack([np.asarray(along, float), side * np.maximum(np.interp(hinge - np.asarray(down, float), run, (math.pi - turn) * RADIUS), 12)], -1)
			number = [[np.asarray(p, float) - [digits["width"] / 2 - (k - 1) * digits["pitch"], digits["height"] / 2] for p in digits[name]] for k, name in enumerate("005")]
			for one in number:
				lay([on(doors["middle"] + side * p[:, 0], doors["down"] - p[:, 1]) for p in one], tone["ink"], 0.9)
			patch = np.array(doors["patch"], float)
			lay([on(patch[:, 0], patch[:, 1])], self.skin * doors["shade"], 0.9)
			s, down, a, b = doors["dash"]
			lay([on([s - a, s + a, s + a, s - a], [down - b, down - b, down + b, down + b])], tone["black"], 0.85)
			s, first, second, high = doors["text"]
			for line in ([(-48, high), (-48, 0), (-12, high), (-12, 0)], [(12, 0), (48, 0), (48, high), (12, high), (12, 0)]):
				lay([on([s + side * x for x, _ in line], [first + high / 2 - (high - y) for _, y in line])], self.skin * 1.1, 0.5, line=7)
			lay([on([s - 50, s + 50, s + 50, s - 50], [second - 14, second - 14, second + 14, second + 14])], self.skin, 0.25)
		# stains drawn aft from the drains and the doors
		for s, h, long in ((31300, 700, 2600), (31300, -650, 2200), (24990, 320, 1500), (42500, 300, 1800), (30500, 120, 2000)):
			for k, wide in enumerate((190, 110, 50)):
				lay([[(s, h - wide * 0.3), (s, h + wide * 0.3), (s + long * (1 - 0.18 * k), h + wide), (s + long * (1 - 0.18 * k), h - wide)]], tone["line"], 0.05)

	def crown(self, c):
		# The receptacle's marks for a boom's operator, white
		m, tone = self.marks["crown"], self.tone
		fade = tone["white"] * 0.85
		for arc in m["arcs"]:
			p = np.array(arc, float)
			# smooth between its hooks
			run = shape.curved(np.stack([np.arange(1, len(p) - 1), p[1:-1, 0]], -1)), shape.curved(np.stack([np.arange(1, len(p) - 1), p[1:-1, 1]], -1))
			t = np.linspace(1, len(p) - 2, 50)
			c.line(np.vstack([p[:1], np.stack([run[0](t), run[1](t)], -1), p[-1:]]), m["arc"], fade)
		s0, s1, half = m["bar"]
		c.fill([[(s0, -half), (s1, -half * 0.82), (s1, half * 0.82), (s0, half)]], fade)
		c.fill([m["slipway"]], self.skin * 1.5, 0.75)
		c.fill([m["border"]], fade)
		c.fill([m["hole"]], np.array([0.055, 0.050, 0.045]))
		c.line(m["hole"], 14, tone["black"], 0.7, closed=True)
		for s in (3930, 4060):
			c.line([(s, -270), (s, 270)], 12, tone["black"], 0.35)
		d, digits = m["digits"], self.marks["digits"]
		for at, name in zip(d["across"], "005"):
			polygons = [np.stack([d["at"][0] + np.asarray(p, float)[:, 1] / digits["height"] * (d["at"][1] - d["at"][0]), at + (np.asarray(p, float)[:, 0] / digits["width"] - 0.5) * d["width"]], -1) for p in digits[name]]
			c.fill(polygons, fade)
		for side in (1, -1):
			for line in m["lines"]:
				c.line(np.array(line, float) * [1, side], 12, tone["line"], 0.5)
		# the flight deck's wipers' parking and the row of panel joints behind it
		c.line([(4760, -1500), (4760, 1500)], 13, tone["line"], 0.5)

	# --- the wings: u out from the middle, v the station
	def draw_wing(self, side, face):
		c = Chart(2200, 28900, 18900, 38500, 6.0, self.skin, self.matte)
		m, tone, lines = self.marks["wing"], self.tone, shape.LINES
		across = lambda name: lines[name][:, ::-1]   # the CAD's plan runs (s, y)

		def ending(name):
			# a line that runs out at the trailing edge, carried on to where ours stands
			p = across(name)
			p = p[np.argsort(p[:, 1])]
			return np.vstack([p, [p[-1, 0], float(shape.WING_AFT(p[-1, 0]))]]) if p[-1, 1] < shape.WING_AFT(p[-1, 0]) else p

		seam = lambda p, width=14, alpha=0.55, **k: c.line(p, width, tone["line"], alpha, **k)
		out = np.linspace(2300, shape.TIP, 90)
		fore = shape.WING_FORE(out)
		# the slats' bare leading edge
		edge = m["edge"] * (1.0 if face == "upper" else 0.7)
		cut = (out > 3500) & ((out < m["slats"][0][0]) | (out > m["slats"][1][0]))
		for part_ in (out < 9000, out >= 9000):
			q = cut & part_
			c.fill([np.vstack([np.stack([out[q], fore[q] - 60], -1), np.stack([out[q][::-1], fore[q][::-1] + edge], -1)])], np.array([0.50, 0.50, 0.50]), 0.85, 0.34)
		# the joints between the slats run across their own line, not along the airflow
		def joint(y, back, to, width):
			off = np.linspace(-20, to, 6)
			seam(np.stack([y - back * off, shape.WING_FORE(y - back * off) + off], -1), width, 0.65)

		# control surfaces, both faces
		kink = m["kink"]   # the open gap between the inner and the outer flap
		mouth = float(shape.WING_AFT(kink["at"])) - 1200
		c.fill([box(kink["at"] - kink["half"], kink["at"] + kink["half"], mouth, mouth + 1330)], tone["black"], 0.9)
		seam(across("aileron"), 18 if face == "upper" else 34, 0.8)
		for name in ("flap_end", "aileron_inner", "aileron_outer"):
			seam(ending(name), 22, 0.8)
		hinge = shape.table(across("aileron")[np.argsort(across("aileron")[:, 0])])
		y = m["ailerons"]
		seam([(y, float(hinge(y))), (y - 60, float(shape.WING_AFT(y)))], 20, 0.8)
		if face == "upper":
			slat = across("slat")
			slat = slat[np.argsort(slat[:, 0])]
			seam(slat, 16, 0.6)
			back = shape.table(slat)
			for y, inward in m["slats"]:
				joint(y, inward, float(back(y) - shape.WING_FORE(y)) / (1 + 0.1 * inward), 18)
			front = across("spoiler_front")
			front = front[np.argsort(front[:, 0])]
			ahead, inner, outer = shape.table(front), across("flap_inner"), across("flap_outer")
			inner = inner[np.argsort(inner[:, 0])]
			y = np.unique(np.append(inner[inner[:, 0] < kink["at"] - kink["half"], 0], kink["at"] - kink["half"]))
			inner = np.stack([y, np.interp(y, *inner.T)], -1)
			for a, b in m["hinges"]:   # the spoilers' front edges, and the skin's joint in line with them by the root
				y = np.linspace(a, b, 40)
				seam(np.stack([y, ahead(y)], -1), 14, 0.4)
			outer = outer[np.argsort(outer[:, 0])]
			outer = np.vstack([[kink["at"] + kink["half"], outer[0, 1]], outer])
			behind = lambda y: float(np.interp(y, inner[:, 0], inner[:, 1]) if y < kink["at"] else np.interp(y, *outer.T))
			# the shroud's joint, the flaps' pale noses under it, and the dark notches beside those
			for line in (inner, outer):
				seam(line, 14, 0.5)
			for a, b in m["strips"]:
				y = np.linspace(a, b, 24)
				wide = 92 * (1 - 0.55 * shape.ease(y, 11200, 12300))
				near = np.array([behind(v) for v in y]) + 14
				c.fill([np.vstack([np.stack([y, near], -1), np.stack([y, near + wide], -1)[::-1]])], self.skin * 1.55, 0.7, 0.45)
			for y in m["notches"]:
				c.fill([ellipse(y, behind(y) + 62, 62, 46)], tone["black"], 0.55)
			joints = {a for a, _ in m["spoilers"]} & {b for _, b in m["spoilers"]}
			for a, b in m["spoilers"]:
				for y in (a, b):   # one from the next runs square to their hinges, so its front end stands further out
					front = y + m["lean"] * (y in joints)
					seam([(front, float(ahead(front))), (y, behind(y))], 16, 0.65)
				seam([(a, behind(a)), (b, behind(b))], 12, 0.6)
			# the walkway's edges along the spars
			for line in (m["front"], m["rear"], [m["front"][-1], m["rear"][-1]]):
				c.line(line, 36, tone["title"] * 1.6, 0.85)
			spec = self.marks["roundels"]["wing"]["upper"]
			for k, y in enumerate(np.arange(4200, 27800, 1500)):   # rows of small fuel and jacking fittings
				s = np.interp(y, *np.array(m["front"], float).T) * 0.5 + np.interp(y, *np.array(m["rear"], float).T) * 0.5
				c.fill([ellipse(y, s, 34)], tone["line"], 0.35)
		else:
			below = self.marks["below"]
			front = lambda y: float(np.interp(y, *np.array(m["front"], float).T))
			rear = lambda y: float(np.interp(y, *np.array(m["rear"], float).T))
			seam(np.array(m["front"], float), 13, 0.5)
			seam(np.array(m["front"], float) + [0, 330], 11, 0.3)
			aft = lambda rows: np.array([(y, float(shape.WING_AFT(y)) + d) for y, d in rows])
			rear_ = np.array([(y, rear(y) + 420) for y in np.linspace(19700, 28000, 12)])
			seam(rear_, 12, 0.4)
			line = np.array(below["flap"], float)   # the flaps' joint, broken by the gap between them
			for run in (line[line[:, 0] < kink["at"]], line[line[:, 0] > kink["at"]]):
				c.line(aft(run), 34, tone["black"], 0.75)
			# the main gear's doors in the wing and the panels beside them
			for line in self.doors.get("wing", ()):
				c.line(line[:, ::-1], 18, tone["black"], 0.8)
			for line in below["panels"]:
				seam(aft(line), 14, 0.55)
			for y, d, a, b in below["dark"]:
				c.fill([ellipse(y, float(shape.WING_AFT(y)) + d, a, b)], tone["black"], 0.75)
			for y, d in below["covers"]:
				c.line(ellipse(y, float(shape.WING_AFT(y)) + d, 215, 235), 9, tone["line"], 0.4, closed=True)
			# the slats' tracks and the slot behind their noses
			for y in below["tracks"]:
				t = np.linspace(0, math.pi / 2, 10)
				seam(np.stack([y - 290 + 290 * np.sin(t), shape.WING_FORE(y - 290 + 290 * np.sin(t)) + 40 + 260 * (1 - np.cos(t))], -1), 16, 0.6)
			for a, b in below["slot"]:
				y = np.linspace(a, b, 8)
				c.line(np.stack([y, shape.WING_FORE(y) + 70], -1), 24, tone["black"], 0.8)
			# the black seal round each flap track fairing
			for number, y in shape.TRACKS.items():
				s, half = shape.seated(number)
				for k in (1, -1):
					c.line(np.stack([y + k * (half + 6), s], -1), 24, tone["black"], 0.7)
			for y, inward in m["slats"]:
				joint(y, inward, 0.089 * float(shape.WING_AFT(y) - shape.WING_FORE(y)), 14)
			for y in np.arange(6900, 24800, 820):   # the tanks' covers, faint
				s = front(y) * 0.48 + rear(y) * 0.52
				a = math.atan(0.52)
				q = ellipse(0, 0, 250, 150)
				c.line(q @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + [y, s], 10, tone["line"], 0.22, closed=True)
			for y in below["stripes"]:   # either side of the pod, black, white, black
				s0, s1 = front(y) + 30, float(shape.WING_AFT(y)) + 40
				c.fill([box(y - below["half"], y + below["half"], s0, s1)], tone["black"])
				c.fill([box(y - below["white"], y + below["white"], s0, s1)], tone["white"])
			c.fill([[(below["bar"][0], below["bar"][2]), (below["bar"][1] - 60, below["bar"][2]), (below["bar"][1], below["bar"][3]), (below["bar"][1] - 70, below["bar"][3])]], tone["line"], 0.75)
			for y, s, a, b in below["holes"]:
				c.fill([ellipse(y, s, a, b)], tone["black"], 0.85)
			for y0, y1, s0, s1 in below["strips"]:
				c.fill([box(y0, y1, s0, s1)], tone["black"], 0.85)
				c.fill([box(y0 + 22, y1 - 22, s0 + 22, s1 - 22)], tone["strip"], 1.0, 0.35)
			spec = self.marks["roundels"]["wing"]["lower"]
		# the tip's glazed nose: clear over a dull metal bay, a black seal across
		# its outer end, the coloured lamp by that and the strobe inboard of it
		lights, fore = self.marks["lights"], lambda y: float(shape.WING_FORE(y))
		high = lambda y, s: float(shape.under(y, s)) if face == "lower" else float(shape.wing(y, max((s - fore(y)) / (float(shape.WING_AFT(y)) - fore(y)), 0.0), 1)[2])
		corners = [(y, fore(y) + aft) for y, aft in lights[face]]
		outer, end = np.array(corners[-1]), np.array([lights["seal"], fore(lights["seal"])])
		past = end + (end - outer) * 0.6   # beyond the leading edge, where no skin is
		y = np.linspace(lights["seal"], lights["from"], 9)
		c.fill([[*corners, past, *((v, fore(v) - 90) for v in y), (lights["from"], fore(lights["from"]))]], tone["bay"], 1.0, 0.08)
		c.line([(lights["from"], fore(lights["from"]) - 40), (lights["from"], fore(lights["from"])), *corners], 14, tone["black"], 0.85)

		def round_(y, radius):   # what of the skin stands within `radius` of a place just inside the leading edge there, the same on both faces
			s, z, ring = fore(y) + 14, float(shape.FORE_HEIGHT(y)), []
			for t in np.linspace(0, 2 * math.pi, 40, endpoint=False):
				r = radius
				for _ in range(12):
					at = y + r * math.cos(t), s + r * math.sin(t)
					off = high(*at) - z if at[1] > fore(at[0]) else 0.0
					r = 0.5 * r + 0.5 * math.sqrt(max(radius ** 2 - off ** 2, 0.0))
				ring.append((y + r * math.cos(t), s + r * math.sin(t)))
			return ring

		c.fill([round_(lights["strobe"], 32)], np.array((0.62, 0.64, 0.66)), 1.0, 0.08)
		c.fill([round_(lights["lamp"], 34)], np.array((0.55, 0.012, 0.012) if side == "left" else (0.012, 0.30, 0.13)), 1.0, 0.08)
		c.line([past, outer], 42, tone["black"], 1.0)
		at = np.array([spec["y"][0 if side == "left" else 1], spec["s"]])
		self.roundel(lambda polygons, *a, **q: c.fill([np.asarray(p) + at for p in polygons], *a, **q), spec["outer"], facing=-1, turn=270)   # forward, its feet inboard
		return c

	# --- a flap track's fairing: u the station, v the height
	def draw_track(self, number):
		spec, line, y = self.marks["tracks"], shape.track(int(number)), shape.TRACKS[int(number)]
		own, last, edge, tone = spec[number], line[-1, 0], float(shape.WING_AFT(y)), self.tone
		low, high = line[:, 1].min() - 60, float(shape.AFT_HEIGHT(y)) + 300
		c = Chart(line[0, 0] - 40, last + 40, low, high, 4.0, self.skin, self.matte)
		seam = lambda p, width=11, alpha=0.5: c.line(p, width, tone["line"], alpha)
		top, keel = own["nose"]
		h = np.linspace(high, low, 12)
		seam(np.stack([top + (keel - top) * np.linspace(0, 1, 12) ** 2, h], -1), 12, 0.5)   # round its nose
		fore, aft = edge - 15, last - spec["ahead"]
		seam([(fore, high), (fore, low)], 14, 0.4)
		seam([(aft, high), (aft, low)], 11, 0.45)
		seam([(fore, own["strip"][0]), (aft, own["strip"][1])], 11, 0.6)
		s, z = own["slot"]
		fall = (own["strip"][1] - own["strip"][0]) / (aft - fore)
		c.line([(s - 24, z - 24 * fall), (s + 24, z + 24 * fall)], 14, tone["black"], 0.85)
		if "fitting" in own:
			s, z = own["fitting"]
			c.line(ellipse(s, z, 48, 48), 8, tone["line"], 0.45, closed=True)
			c.fill([ellipse(s, z, 13, 13)], tone["line"], 0.6)
		return c

	# --- a winglet: u up it from its foot, v the station
	def draw_winglet(self, face):
		c = Chart(-120, 1950, 36100, 39200, 6.0, self.skin, self.matte)
		root, tip = (shape.WINGLET[k] for k in ("root", "tip"))
		edge = np.array([[0, root[0][0]], [1843, tip[0][0]]], float)
		c.fill([np.vstack([edge - [0, 60], edge[::-1] + [0, 110]])], np.array([0.50, 0.50, 0.50]), 0.85, 0.34)
		c.line([(6, 36100), (6, 39200)], 13, self.tone["line"], 0.45)
		if face == "lower":
			for u0, u1, s0, s1 in self.marks["winglet"]["strips"]:
				c.fill([box(u0, u1, s0, s1)], self.tone["black"], 0.85)
				c.fill([box(u0 + 20, u1 - 20, s0 + 20, s1 - 20)], self.tone["strip"], 1.0, 0.35)
		return c

	def draw_tail(self, face):
		c = Chart(200, 9750, 49300, 58400, 7.0, self.skin, self.matte)
		m, tone = self.marks["tail"], self.tone
		out = np.linspace(1350, 9000, 40)
		fore = shape.TAILPLANE_FORE(out)
		c.fill([np.vstack([np.stack([out, fore - 60], -1), np.stack([out[::-1], fore[::-1] + m["edge"]], -1)])], np.array([0.50, 0.50, 0.50]), 0.85, 0.34)
		if face == "lower":   # the riveted strip along its foot, where it meets the plate
			s = np.linspace(50960, 53580, 60)
			y = np.full(s.shape, 1300.0)
			for _ in range(30):
				z = np.array([shape.tailplane(a, float(np.clip((b - shape.TAILPLANE_FORE(shape.tail_drawn(a))) / (shape.TAILPLANE_AFT(shape.tail_drawn(a)) - shape.TAILPLANE_FORE(shape.tail_drawn(a))), 0, 1)), -1)[2] for a, b in zip(y, s)])
				y = tail.body(s, z) - tail.sunk(s)
			foot = np.stack([shape.tail_drawn(y), s], -1)
			c.line(foot + [m["strip"] / 2, 0], m["strip"], tone["beige"], 0.75, 0.5)
			run = np.append(0, np.cumsum(np.linalg.norm(np.diff(foot, axis=0), axis=1)))
			at = np.arange(20, run[-1], 34.0)
			c.dots(np.stack([np.interp(at, run, foot[:, 0]) + m["strip"] / 2, np.interp(at, run, s)], -1), 5, tone["line"], 0.6)
		for y in (3900, 6400):
			s = float(shape.TAILPLANE_FORE(y))
			c.line([(y, s), (y - 50, s + 520)], 13, tone["line"], 0.45)
		c.line([(1100, 51800), (9000, 56550)], 12, tone["line"], 0.3)
		return c

	# --- the plate at the tailplane's root, and the recess it slides over: u the station, v the height
	def draw_plate(self):
		c = Chart(50540, 53720, 780, 2540, 4.0, self.skin, self.matte)
		m, tone = self.marks["tail"], self.tone
		c.fill(m["nose"], tone["white"], 0.45, 0.4)
		edge, slits = tail.rounded(tail.SPEC["plate"], 4), m["slits"]
		for k in range(slits["count"]):
			s = slits["from"] + slits["pitch"] * k
			low, high = tail.across(edge, s)
			end = float(np.interp(s, *np.array(slits["low"], float).T))
			c.line([(s - 4, low), (s + 0.05 * (end - low), end)], 9, tone["line"], 0.8)
			if s <= slits["high"][-1][0]:
				c.line([(s, high), (s - 6, high - float(np.interp(s, *np.array(slits["high"], float).T)))], 9, tone["line"], 0.7)
		return c

	def draw_recess(self):
		c = Chart(50540, 53400, 440, 2500, 5.0, self.colours["bare"], 0.3)
		m, tone = self.marks["tail"], self.tone
		c.line(tail.rounded(tail.SPEC["opening"], 3), 2 * m["border"], tone["beige"], 0.8, 0.5, closed=True)
		for a, b in m["scratches"]:
			c.line([a, b], 9, tone["white"], 0.6)
		return c

	# --- the fin: u the station, v the height
	def draw_fin(self, side):
		c = Chart(44700, 59000, 2300, 11700, 4.0, self.skin, self.matte)
		m, tone = self.marks["fin"], self.tone
		c.line(m["ahead"], 13, tone["line"], 0.5)
		for rung in m["rungs"]:
			c.line(rung, 13, tone["line"], 0.5)
		c.line([(46900, 2960), (50000, 5400), (55700, 11300)], 11, tone["line"], 0.3)
		for z in (5000, 7700, 10100):
			c.line([(float(shape.FIN_FORE(z)) + 900, z), (float(np.interp(z, *np.array(m["hinge"], float).T[::-1])), z)], 11, tone["line"], 0.25)
		for a, b in m["strips"]:
			a, b = np.array(a, float), np.array(b, float)
			n = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a) * m["width"] / 2
			c.fill([[a - n, b - n, b + n, a + n]], tone["black"], 0.85)
			i = (b - a) / np.linalg.norm(b - a) * 14
			c.fill([[a - n * 0.55 + i, b - n * 0.55 - i, b + n * 0.55 - i, a + n * 0.55 + i]], tone["strip"], 1.0, 0.35)
		c.fill(self.traced["badge"], tone["ink"])
		serial = [np.asarray(p, float) for p in self.traced["serial"]]
		if side == "right":   # it reads from its other end
			every = np.vstack(serial)
			serial = [np.stack([every[:, 0].min() + every[:, 0].max() - p[:, 0], p[:, 1]], -1) for p in serial]
		c.fill(serial, tone["ink"])
		return c

	# --- a cowl: u the station, v round from its crown, outboard positive
	def draw_cowl(self):
		c = Chart(17900, 22700, -COWL * math.pi - 40, COWL * math.pi + 40, 4.0, self.skin, self.matte)
		m, tone = self.marks["cowl"], self.tone
		c.line([(m["joints"][0], -4500), (m["joints"][0], 4500)], 13, tone["line"], 0.75)   # the one behind it is the reverser's own edge
		c.line([(m["joints"][1] + 32, -4500), (m["joints"][1] + 32, 4500)], 9, tone["line"], 0.4)
		c.line([(m["joints"][0], 4390), (22600, 4390)], 13, tone["line"], 0.6)
		c.line([(m["joints"][0], -4390), (22600, -4390)], 13, tone["line"], 0.6)
		turn = np.linspace(-math.pi, math.pi, 145)
		c.line(np.stack([shape.nacelle(0.0667, turn)[:, 0] + 5, COWL * turn], -1), 12, tone["white"], 0.5)   # its paint's edge at the bare lip
		for side in (1, -1):
			c.line([(21130, 20 + side * 350), (22460, 20 + side * 350)], 9, tone["line"], 0.5)   # the door beside the pylon, along its ledge
			place = lambda p: np.asarray(p, float) * [1, side]
			s, low, high, wide = m["strap"]
			c.line(place([(s, low), (s, high)]), wide, tone["black"], 0.95)
			s, w, r = m["step"]
			c.line(place(ellipse(s, w, r)), 18, tone["ink"], 0.9, closed=True)
			c.line(place([(s - r * 0.6, w + r * 0.6), (s + r * 0.6, w - r * 0.6)]), 18, tone["ink"], 0.9)
			s, w, long, wide = m["hoist"]
			c.fill([place([(s - long / 2, w), (s - long * 0.33, w - wide / 2), (s - long * 0.2, w - wide * 0.2), (s + long / 2, w - wide / 2), (s + long / 2, w + wide / 2), (s - long * 0.2, w + wide * 0.2), (s - long * 0.33, w + wide / 2)])], tone["ink"], 0.9)
			for s, w, long, wide in m["text"]:
				c.fill([place(box(s - long / 2, s + long / 2, w - wide / 2, w + wide / 2))], tone["ink"], 0.45)
			c.line(place(box(*m["panel"], 40)), 11, tone["line"], 0.5, closed=True)
			s, w, long, wide = m["white"]
			c.fill([place(ellipse(s, w, long / 2, wide / 2))], tone["white"], 0.6)
			# the latches' cover under it, half on each side of the keel
			keel = COWL * math.pi
			s0, s1, half = m["latch"]
			c.line(place([(s0, keel + 40), (s0, keel - half)]), 13, tone["line"], 0.75)   # its sides are the reverser's own edges
			s, long, wide = m["slot"]
			c.fill([place(box(s - long / 2, s + long / 2, keel - wide / 2, keel + 40))], tone["black"], 0.95)
		return c

	# --- a pylon, from its side: u the station, v the height
	def draw_inlet(self):
		# an inlet's lining, u the station, v round from its crown: its pale strips, the bolts at the cowl's joint and the holes ahead of them
		c, tone = Chart(18250, 19800, -COWL * math.pi - 40, COWL * math.pi + 40, 3.0, self.colours["lining"], SURFACE["lining"][0]), self.tone
		spec = json.loads((HERE / "facts.json").read_text())["layout"]["engine"]["inlet"]["value"]
		joint, around = spec["flange"][0], np.linspace(-math.pi, math.pi, spec["bolts"], endpoint=False) * COWL
		many = np.arange(-math.pi * COWL, math.pi * COWL, 21.0)
		for s in (joint - 72, joint - 56):
			c.dots(np.stack([np.full(many.shape, s), many + (s % 2) * 10], -1), 5, tone["white"], 0.4)
		c.line([(joint, -4500), (joint, 4500)], 6, tone["line"], 0.6)
		c.dots(np.stack([np.full(around.shape, joint + 22), around], -1), 11, tone["white"], 0.75)
		for turn in spec["strips"]:
			v, half = COWL * math.radians(turn), spec["strip"] / 2 * COWL / 1170
			c.fill([box(18200, joint - 14, v - half, v + half)], np.array([0.33, 0.34, 0.31]), 1.0, 0.5)
		return c

	def draw_lip(self):
		# the bare lip's joints
		c = Chart(17900, 18420, -COWL * math.pi - 40, COWL * math.pi + 40, 3.0, self.colours["lip"], SURFACE["lip"][0])
		spec = json.loads((HERE / "facts.json").read_text())["layout"]["engine"]["inlet"]["value"]
		for turn in spec["lip_joints"]:
			v = COWL * math.radians(turn)
			c.line([(17850, v), (18450, v)], 7, self.tone["line"], 0.45)
		return c

	def draw_pylon(self):
		c = Chart(20400, 29800, -2500, 1200, 5.0, self.skin, self.matte)
		self.pylon_side(c, lambda p: p)
		return c

	def pylon_side(self, c, to):
		# A side's paint, each place on it (s, z) taken to the chart by to()
		m, tone = self.marks["pylon"], self.tone
		floor, chine = (np.array(shape.LAYOUT["engine"]["pylon"]["value"][k], float) for k in ("floor", "chine"))
		floor, chine = (np.stack([s, shape.curved(rows)(s)], -1) for rows in (floor, chine) for s in [np.unique(np.concatenate([rows[:, 0], np.arange(24360, 29700, 60.0)]))])   # as the build has them
		share = lambda k: self.skin * np.array(m[k])
		c.fill([to(m["panel"])], share("panel_share"))
		for s, z, long, tall in m["ovals"]:
			c.fill([to(ellipse(s, z, long, tall))], share("oval_share"))
			c.line(to(ellipse(s, z, long, tall)), 9, tone["line"], 0.5, closed=True)
		# below its corner: the lower fairing, then the bare strip that runs up to the wing
		low = floor + [0, -80]
		fore, aft = chine[chine[:, 0] <= 26040], chine[chine[:, 0] >= 26040]
		c.fill([to(np.vstack([fore, low[low[:, 0] <= 26040][::-1]]))], share("fairing_share"))
		c.fill([to(np.vstack([aft, low[low[:, 0] >= 26040][::-1]]))], share("strip_share"))
		# soot climbing its sides from the heat shield under it, darkest over the core's nozzle and at the shield's end
		s = np.linspace(24300, 26650, 48)
		z = np.interp(s, *floor.T)
		climb = np.interp(s, [24300, 25200, 25900, 26200, 26650], [150, 90, 190, 150, 40])
		for k in range(14):
			c.fill([to(np.vstack([np.stack([s, z - 80], -1), np.stack([s, z + 14 + climb * k / 13], -1)[::-1]]))], np.array([0.045, 0.034, 0.026]), 0.9 if k == 0 else 0.066)
		fairing = shape.LAYOUT["engine"]["pylon"]["value"]["fairing"]
		c.fill([to(np.vstack([np.array(fairing["top"], float), np.array(fairing["bottom"], float)[::-1]]))], share("fairing_share"))
		for line in m["seams"]:
			c.line(to(line), 11, tone["line"], 0.5)
		c.line(to(chine[chine[:, 0] <= 26040]), 10, tone["line"], 0.5)
		for s0, s1, z0, z1, count in m["dashes"]:
			for t in np.linspace(0, 1, count):
				s, z = s0 + (s1 - s0) * t, z0 + (z1 - z0) * t
				c.line(to([(s - 16, z), (s + 16, z)]), 10, tone["white"], 0.7)

	# --- the pylon over the cowl, bare metal on top: u the station, v round it from its crest, outboard positive
	def draw_hump(self):
		c = Chart(19500, 23900, -ROUND * 2.9, ROUND * 2.9, 2.5, self.skin, self.matte)
		m, tone, bare = self.marks["hump"], self.tone, self.colours["bare"]

		def to(side):
			def lay(p):
				p = np.asarray(p, float)
				whole = [p[0]]
				for q0, q1 in zip(p[:-1], p[1:]):   # a straight edge on the side bends on the chart
					whole += [q0 + (q1 - q0) * k for k in np.linspace(0, 1, 2 + int(np.linalg.norm(q1 - q0) / 60))[1:]]
				s, z = np.array(whole).T
				return np.stack([s, side * ROUND * np.arctan2(shape.pylon_out(s, z), z - shape.pylon(s)[0] + 250)], -1)

			return lay

		edges = []
		for side in (1, -1):
			self.pylon_side(c, to(side))
			edges.append(to(side)(m["edge"]))
		c.fill([np.vstack([edges[0], edges[1][::-1]])], bare, 1.0, SURFACE["bare"][0])
		c.fill([box(19400, m["edge"][0][0], -ROUND * 3, ROUND * 3)], bare, 1.0, SURFACE["bare"][0])
		for e in edges:
			c.line(e, 11, tone["line"], 0.6)
		for s in m["rows"]:   # rivets round it and along it
			c.dots([(s, v) for v in np.arange(-ROUND * 1.8, ROUND * 1.8, 42)], 6, tone["white"], 0.45)
		for v in m["runs"]:
			for q in (v, -v):
				c.dots([(s, q) for s in np.arange(m["along"][0], m["along"][1], 48)], 6, tone["white"], 0.4)
		for s0, s1, a, b in m["patches"]:   # painted covers on its outboard shoulder
			c.fill([box(s0, s1, a, b, 95)], self.skin * 1.25, 1.0, self.matte)
		for s0, s1, a, b in m["louvres"]:
			c.fill([box(s0, s1, a, b, 20)], tone["white"], 0.9, self.matte)
			for s in np.arange(s0 + 14, s1 - 6, 27):
				c.line([(s, a + 12), (s, b - 12)], 9, tone["line"], 0.45)
		for s0, s1, a, b in m["grids"]:
			c.fill([box(s0, s1, a, b, 12)], tone["black"], 0.85)
			for s in np.arange(s0 + 30, s1 - 10, 36):
				c.line([(s, a), (s, b)], 7, tone["white"], 0.35)
		return c

	# --- the flange it stands on: u the station, v out from its middle
	def draw_flange(self):
		c = Chart(19450, 22450, -340, 340, 2.5, self.colours["bare"], SURFACE["bare"][0])
		ends = np.array(shape.LAYOUT["engine"]["nose"]["value"]["flange"], float)
		for side in (1, -1):
			for inset in (18, 44):
				c.dots([(s, side * (float(np.interp(s, *ends.T)) - inset)) for s in np.arange(19560, 22380, 42)], 6, self.tone["white"], 0.4)
		for s in (19553, 19580):
			c.dots([(s, v) for v in np.arange(-225, 226, 42)], 6, self.tone["white"], 0.4)
		return c

	# --- a pod: u along it, v round from up, outboard positive
	def draw_pod(self, side):
		c = Chart(0, 6300, -POD * math.pi - 30, POD * math.pi + 30, 2.5, self.skin, self.matte)
		m, tone, bare = self.marks["pod"], self.tone, (self.colours["bare"], 1.0, SURFACE["bare"][0])
		# bare from the joint ahead of its signals aft, and round the tunnel's mouth, riveted
		c.fill([box(m["tail"], 6300, -POD * math.pi - 30, POD * math.pi + 30)], *bare)
		c.line([(m["tail"], -1400), (m["tail"], 1400)], 9, tone["line"], 0.6)
		c.dots([(m["tail"] + 28, v) for v in np.arange(-1340, 1341, 34)], 5, tone["white"], 0.4)
		for face in (1, -1):
			c.dots([(a, face * (POD * math.pi - 22)) for a in np.arange(m["tail"] + 60, 6160, 34)], 5, tone["white"], 0.4)
			if side in self.mouths:
				a, turn = (np.asarray(q)[::25] for q in self.mouths[side])
				lip = np.stack([a, face * POD * (math.pi - turn)], -1)
				c.line(lip, 76, *bare)
				c.dots([(a, v - face * 20) for a, v in lip[2:-2:2]], 6, tone["line"], 0.8)
		for a in (560, 1700, 2560, 3600):   # its sections' joints
			c.line([(a, -1400), (a, 1400)], 8, tone["line"], 0.45)
		(a0, a1, w, half), outline = m["slot"], np.array(shape.LAYOUT["pod"]["tail_outline"]["value"], float)
		c.fill([[(a0, -w), (a0 + 25, -w - half / 2), (a1, -w - half / 4), (a1, -w + half / 4), (a0 + 25, -w + half / 2)]], tone["black"], 0.9)   # the opening under the pylon's foot, inboard
		signals, (top, low) = shape.LAYOUT["pod"]["signals"]["value"], (shape.curved(outline[:, [0, k]]) for k in (1, 2))
		for face in (1, -1):   # the outboard flank, then the inboard
			place = lambda p: np.asarray(p, float) * [1, face]
			reads = face if side == "left" else -face   # seen from there, the nose is to the left (1) or the right
			for a in m["rings"]:
				c.fill([place(box(a - m["ring"] / 2, a + m["ring"] / 2, m["from"], POD * math.pi + 30))], self.skin * 0.42, 0.85)
			c.line(place([(1300, 1130), (3300, 1130)]), 8, tone["line"], 0.45)
			for a in m["digits"]:   # the station's number over a ring
				w = m["from"] - 84
				c.line(place([(a + reads * x, w + y) for x, y in ((-24, -30), (-10, -43), (11, -43), (24, -27), (19, -10), (-24, 43), (25, 43))]), 12, self.skin * 0.42, 0.9)
			for a, w in m["triangles"]:
				c.fill([place([(a - 60, w), (a + 50, w - 40), (a + 50, w + 40)])], self.skin * 0.3, 0.85)
			for a, w, long, wide in m["text"]:
				for k in range(int(long // 45)):
					c.fill([place(box(a - long / 2 + 45 * k, a - long / 2 + 45 * k + 28, w - wide / 2, w + wide / 2))], tone["ink"], 0.5)
			plate = signals["frame"]   # the plate the signals' recess is cut behind
			turn = lambda a, h: POD * math.acos((h - (top(a) + low(a)) / 2) / ((top(a) - low(a)) / 2))
			rim = [turn(a, h) for a, h in zip(plate["at"], (plate["fore"][1], plate["aft"][1]))], [turn(a, h) for a, h in zip(plate["at"], (plate["fore"][0], plate["aft"][0]))]
			(a0, a1), ((v0, v1), (w0, w1)) = plate["at"], rim
			c.line(place([(a1, v1), (a0 + 22, v0 - 8), (a0 + 5, v0 + 14), (a0, v0 + 45), (a0, w0 - 45), (a0 + 5, w0 - 14), (a0 + 22, w0 + 6), (a1, w1)]), 9, tone["line"], 0.75, closed=True)
			s = m["stripe"]
			edge = POD * math.pi
			c.fill([place(box(s["from"], m["tail"], edge - s["half"], edge + 30))], self.skin * s["share"])
			c.fill([place(box(s["from"], m["tail"], edge - s["white"], edge + 30))], tone["white"])
		return c

	# --- the boom: u along it in its own frame, v across a face at a time (UNDER on)
	def draw_mast(self):
		m, tone, paint = self.marks["boom"], self.tone, self.colours["boom"]
		c = Chart(-11700, 60, -500, 4500, 3.0, paint, SURFACE["boom"][0])
		sides = ((PORT, m["port"]), (STARBOARD, m["starboard"]))
		for across, own in sides:
			lift = lambda p, across=across: np.asarray(p, float) + [0, across]
			for a, low, high in m["seams"]:
				c.line(lift([(a, low), (a, high)]), 7, tone["line"], 0.45)
				for b in np.arange(low + 30, high, 62):
					c.fill([lift(ellipse(a + 22, b, 7, count=10))], tone["line"], 0.4)
			for a, b in own["dashes"]:
				c.line(lift([(a - 26, b), (a + 26, b)]), 10, tone["black"], 0.8)
			for a, b, long in own["bars"]:
				c.line(lift([(a - long / 2, b), (a + long / 2, b)]), 9, tone["black"], 0.7)
			for a, b in own["covers"]:
				c.line(lift(box(a - 145, a + 145, b - 108, b + 108, 90)), 8, tone["line"], 0.55, closed=True)
				c.line(lift([(a - 24, b), (a + 24, b)]), 10, tone["black"], 0.8)
			for a0, a1, b0, b1 in own["panels"]:
				c.line(lift(box(a0, a1, b0, b1, 25)), 9, tone["line"], 0.6, closed=True)
			for a, b in own["slots"]:
				c.fill([lift([(a - 14, b - 34), (a + 10, b - 34), (a + 20, b + 34), (a - 4, b + 34)])], tone["black"], 0.9)
			a, b = own["triangle"]
			c.fill([lift([(a - 34, b - 26), (a + 34, b - 26), (a, b + 34)])], tone["black"], 0.6)
		for a, half, solid in m["under"]["seams"]:
			c.line([(a, UNDER - half), (a, UNDER + half)], 9 if solid else 5, tone["black"], 0.85 if solid else 0.4)
		for a, y in m["under"]["screws"]:
			c.fill([ellipse(a, UNDER + y, 13, count=16)], tone["black"], 0.55)
			c.fill([ellipse(a, UNDER + y, 7, count=12)], paint, 1.0)
		for a, y in m["under"]["holes"]:
			c.fill([ellipse(a, UNDER + y, 8, count=12)], tone["black"], 0.9)
		for text, a in m["under"]["stencils"]:
			wide, tall = 13.0, 19.0   # a letter, read from starboard to port with its head toward the root
			for k, letter in enumerate(text):
				y = UNDER + (k - (len(text) - 1) / 2) * wide * 1.25
				for stroke in LETTERS[letter]:
					c.line([(a - (v - 0.5) * tall, y + (u - 0.5) * wide) for u, v in stroke], 3.6, tone["black"], 0.9)
		return c

	def draw_strake(self):
		# the holes, in alternate rows: u along the boom, v from the inner edge over 80 mm
		spec, c = boom.SPEC["strakes"], Chart(*boom.SPEC["strakes"]["at"], 0, 80, 1.5, self.colours["strake"], SURFACE["strake"][0])
		for row in range(4):
			for a in np.arange(c.u0 + 30 + (row % 2) * spec["pitch"] / 2, spec["at"][1] - 20, spec["pitch"]):
				c.fill([ellipse(a, 10 + 20 * row, spec["hole"] / 2, count=12)], self.tone["black"], 0.95)
		for a, _, solid in self.marks["boom"]["under"]["seams"]:
			if solid:
				c.line([(a, 0), (a, 80)], 6, self.tone["black"], 0.8)
		return c

	def draw_pole(self):
		# the tube's marks for how far it is out: u from the red's start, v up from its middle
		c = Chart(-3000, 1950, -140, 140, 2.0, self.colours["pole"], SURFACE["pole"][0])
		m, tone = boom.SPEC["bands"], {k: np.array(v) for k, v in self.marks["boom"]["bands"].items()}
		low, high = -m["drop"] - m["half"], -m["drop"] + m["half"]
		band = lambda a0, a1, colour: c.fill([box(a0, a1, low, high)], tone[colour])

		def chevrons(span, count, colour, inward):
			pitch = (span[1] - span[0]) / count
			wide, lean = pitch * 0.5, m["half"] * 0.8
			for k in range(count):
				a, f = (span[0] + 4 + k * pitch, 1) if inward else (span[1] - 4 - k * pitch, -1)
				edge = [(a, 0), (a + f * lean, 1), (a + f * (lean + wide), 1), (a + f * wide, 0), (a + f * (lean + wide), -1), (a + f * lean, -1)]
				c.fill([[(min(max(u, span[0]), span[1]), -m["drop"] + v * m["half"]) for u, v in edge]], tone[colour])

		band(m["chevrons_in"][0], m["lime_in"][1], "lime")
		band(m["guide_in"][0], m["guide_out"][1], "green")
		band(*m["lime_out"], "lime")
		band(*m["chevrons_out"], "lime")
		band(*m["red"], "red")
		chevrons(m["chevrons_in"], 3, "dark", True)
		chevrons(m["guide_in"], 4, "lime", True)
		chevrons(m["guide_out"], 4, "lime", False)
		chevrons(m["chevrons_out"], 4, "dark", False)
		a = m["diamond"]
		c.fill([[(a - 46, -m["drop"]), (a, high), (a + 46, -m["drop"]), (a, low)]], tone["lime"])
		# the shell behind the nozzle: white, its two halves' joint and screws
		start, end = boom.SPEC["fairing"]["seam"]
		c.fill([box(start - 26, 1950, -140, 140)], self.colours["white"], 1.0, 0.45)
		line = [(a, boom.SPEC["fairing"]["profile"][0][2] + (45 - 4) * float(shape.ease(a, start, end))) for a in np.linspace(start, end, 12)]
		c.line(line, 5, self.tone["black"], 0.9)
		for a, b in line[1:-1:2]:
			for d in (-34, 34):
				c.fill([ellipse(a, b + d, 6, count=12)], self.tone["black"], 0.6)
		return c

	# --- where a place on the model lies on its chart
	def rolled(self):
		# The roll round the skin at each station and angle seen from the section's middle
		self.stations = np.arange(0, 57500, 50.0)
		self.angles = np.linspace(0, math.pi, 541)
		a = np.linspace(0, math.pi, 1081)
		s = np.minimum(self.stations, shape.END)
		self.middle = (shape.CROWN(s) + shape.KEEL(s)) / 2
		out = np.zeros((len(self.stations), len(self.angles)), np.float32)
		for k, v in enumerate(s):
			q = shape.fuselage(np.full(a.shape, max(v, 1.0)), a)
			turn = np.maximum.accumulate(np.arctan2(np.abs(q[:, 1]), q[:, 2] - self.middle[k]))
			out[k] = np.interp(self.angles, turn, a)
		return out

	def round_(self, p):
		# The way round the fuselage's skin from the crown, port positive
		s = np.clip(p[:, 0] / 50.0, 0, len(self.stations) - 1.001)
		i = s.astype(int)
		f = s - i
		middle = self.middle[i] * (1 - f) + self.middle[i + 1] * f
		turn = np.arctan2(np.abs(p[:, 1]), p[:, 2] - middle) / (math.pi / 540)
		j = np.minimum(turn.astype(int), 539)
		g = turn - j
		t = self.inverse
		roll = (t[i, j] * (1 - g) + t[i, j + 1] * g) * (1 - f) + (t[i + 1, j] * (1 - g) + t[i + 1, j + 1] * g) * f
		return np.where(p[:, 1] < 0, -1, 1) * roll * RADIUS

	def place(self, island, p, pods):
		# The chart an island's texels read and where on it, or None for plain
		# paint: p (N, 3) in the working frame; pods: each side's Pod
		name = island.split(".")[0]
		side = "left" if name.endswith("_left") else "right"
		if name in ("tip", "nose", "body", "latch"):
			return "fuselage", p[:, 0], self.round_(p)
		if name == "fin" and ".tip" not in island:
			return ("fin.left" if island.endswith(".0") == self.fin_port else "fin.right"), p[:, 0], p[:, 2]
		if name.startswith("wing_") and ".tip" not in island:
			face = "upper" if island.endswith(".0") else "lower"
			if past(p)[0]:
				(_, y, z), (_, b, e) = (np.mean(shape.WINGLET[k], 0) for k in ("root", "tip"))
				up = np.array([b - y, e - z]) / math.hypot(b - y, e - z)
				return f"winglet.{face}", (np.abs(p[:, 1]) - y) * up[0] + (p[:, 2] - z) * up[1], p[:, 0]
			return f"wing.{side}.{face}", np.abs(p[:, 1]), p[:, 0]
		if name.startswith("track_") and island.split(".")[1].isdigit():   # its body, not its end or what trails from it
			return f"track.{name.split('_')[1]}", p[:, 0], p[:, 2]
		if name == "apron_left":
			return "plate", p[:, 0], p[:, 2]
		if name.startswith("well_recess") and ".rim" not in island:
			return "recess", p[:, 0], p[:, 2]
		if name.startswith("tailplane_") and ".tip" not in island:
			return f"tail.{'upper' if island.endswith('.0') else 'lower'}", shape.tail_drawn(np.abs(p[:, 1])), p[:, 0]
		if name.startswith("inlet_") and ".back" not in island:
			return "inlet", p[:, 0], COWL * np.arctan2(np.abs(p[:, 1]) - shape.ENGINE["y"], p[:, 2] - shape.ENGINE["z"])
		if name.startswith("cowl_"):
			return "cowl", p[:, 0], COWL * np.arctan2(np.abs(p[:, 1]) - shape.ENGINE["y"], p[:, 2] - shape.ENGINE["z"])
		if name.startswith("hump_"):
			out = np.abs(p[:, 1]) - shape.PYLON
			if ".flange" in island:
				return "flange", p[:, 0], out
			return "hump", p[:, 0], ROUND * np.arctan2(out, p[:, 2] - shape.pylon(p[:, 0])[0] + 250)
		if name.startswith("pylon_"):
			return "pylon", p[:, 0], p[:, 2]
		if name.startswith("pod_") and ("skin" in island or "shoulder" in island or "blister" in island):
			body = pods[side]
			q = p * [1, 1 if body.port else -1, 1] - body.origin
			a, o, u = q @ body.along, q @ body.out, q @ body.up
			z, _ = body.circle(a)
			return f"pod.{side}", a, POD * np.arctan2(o, u - z)
		if name == "boom":
			return self.place_boom(island.split(".")[1], boom.own(p))
		return None

	def place_boom(self, piece, q):
		a, y, b = q[:, 0], q[:, 1], q[:, 2]
		if piece == "mast":
			low, high = boom.BOTTOM(a), boom.TOP(a)
			under = b < (low + high) / 2
			flat = np.where(under, boom.FLAT["bottom"](a), boom.FLAT["top"](a))
			middle = np.abs(y) < flat * 0.6 + boom.HALF(a) * 0.4
			return "mast", a, np.where(middle, np.where(under, UNDER + y, BACK + y), np.where(y > 0, PORT, STARBOARD) + b)
		if piece in ("tube", "fairing"):
			return "pole", a - boom.SPEC["tube"]["red"], b - boom.SPEC["tube"]["centre"]
		if piece == "strake":
			half, wide = shape.curved(boom.SPEC["strakes"]["half"])(a), shape.curved(boom.SPEC["strakes"]["wide"])(a)
			return "strake", a, (np.abs(y) - half + wide) / wide * 80
		return None

	def unlaid(self):
		# The charts drawn that no part wears, or only a corner of one: the wrong
		# parts' names in place() leave a whole surface plain
		kinds = {name[5:] for name in dir(self) if name.startswith("draw_")} - {name.split(".")[0] for name in self.laid}
		return sorted(kinds) + sorted(name for name, area in self.laid.items() if area < 0.05 * self.chart(name).width * self.chart(name).height * self.chart(name).mm ** 2)

	fin_port = True

	def colours_of(self, p, finish, names, island, islands, texel, pods):
		# The linear colour, roughness and metalness of texels: p (N, 3) their
		# places in the working frame, finish and island indices into names and
		# islands, texel their size. The sky each sees is the surface map's, not the paint's
		colour = np.array([self.colours[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACE[n] for n in names], np.float32)[finish]
		skin, charted = (np.isin(finish, [names.index(n) for n in some if n in names]) for some in (("skin", "radome", "boom", "strake"), CHARTED))
		order = np.argsort(island, kind="stable")
		bounds = np.searchsorted(island[order], np.arange(len(islands) + 1))
		for k, name in enumerate(islands):
			at = order[bounds[k] : bounds[k + 1]]
			at = at[charted[at]]
			if not len(at):
				continue
			beyond = past(p[at]) & name.startswith("wing_")   # a winglet has a chart of its own
			for part in (at[beyond], at[~beyond]):
				found = self.place(name, p[part].astype(float), pods) if len(part) else None
				if found:
					chart, u, v = found
					colour[part], surface[part, 0] = self.chart(chart).sample(u, v, texel / self.share(name, names[finish[part[0]]]))
					self.laid[chart] = self.laid.get(chart, 0) + len(part) * (texel / self.share(name, names[finish[part[0]]])) ** 2
					if chart == "cowl" and "lip" in names:   # its bare lip
						own = finish[part] == names.index("lip")
						if own.any():
							colour[part[own]], surface[part[own], 0] = self.chart("lip").sample(u[own], v[own], texel / self.share(name, "lip"))
							self.laid["lip"] = self.laid.get("lip", 0) + int(own.sum()) * (texel / self.share(name, "lip")) ** 2
					if chart.startswith(("hump", "pod")):   # as metallic as it is polished: its paint is not
						(dull, none), (bright, full) = SURFACE["skin"], SURFACE["bare"]
						surface[part, 1] = full * np.clip((dull - surface[part, 0]) / (dull - bright), 0, 1)
		if "torn" in names:   # what a break lays open: sheets bent and drawn out across it, dull in the dark of what they held
			at = np.flatnonzero(finish == names.index("torn"))
			q = p[at].astype(np.float32)
			bright = noise(q * np.array([1, 0.22, 0.22], np.float32), 60.0) ** 4 * (0.25 + 1.5 * step(noise(q, 330.0, 2), 0.35, 0.75))
			colour[at] = colour[at] * (0.45 + 0.9 * noise(q, 240.0))[:, None] + np.array([0.35, 0.35, 0.34], np.float32) * bright[:, None]
			surface[at, 1] *= np.clip(3 * bright, 0, 1)
		for a in range(0, len(p), 1 << 20):   # light wear: patches, streaks drawn out along the airflow, grain
			b = slice(a, a + (1 << 20))
			q = p[b].astype(np.float32)
			patch, streak, grain = noise(q, 900.0), noise(q * np.array([0.08, 1, 1], np.float32), 70.0), noise(q, 24.0, 2)
			strength = np.where(skin[b], 1.0, 0.6)
			colour[b] *= (1 + strength * (0.10 * (patch - 0.5) + 0.10 * (streak - 0.5) + 0.05 * (grain - 0.5)))[:, None]
			surface[b, 0] += 0.10 * (streak - 0.5) + 0.08 * (patch - 0.5)
		return colour, np.clip(surface, 0, 1)


if __name__ == "__main__":
	folder = Path(sys.argv[1])
	paint = Paint({"skin": (0.30, 0.32, 0.34), "radome": (0.27, 0.29, 0.31), "boom": (0.28, 0.30, 0.32), "strake": (0.28, 0.30, 0.32), "pole": (0.42, 0.42, 0.40), "white": (0.60, 0.60, 0.58), "bare": (0.40, 0.37, 0.34)})
	for name in ("fuselage", "wing.left.upper", "wing.left.lower", "wing.right.upper", "wing.right.lower", "winglet.lower", "track.1", "track.2", "track.3", "track.4", "tail.upper", "fin.left", "fin.right", "cowl", "pylon", "hump", "flange", "pod.left", "mast", "strake", "pole"):
		paint.chart(name).image.save(folder / f"{name}.png", compress_level=1)
		print(name, paint.chart(name).image.size)
