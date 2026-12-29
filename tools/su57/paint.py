# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Su-57's paint, worked out for each texel from the place it shows: the
# camouflage (pattern.json) and what is painted over it (marks.json) are drawn
# on one flat chart a side, and a texel reads the chart its surface faces. numpy
# and Pillow alone, so it can be looked at without Blender.
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import airframe as shape
import letters

HERE = Path(__file__).resolve().parent
PATTERN = json.loads((HERE / "pattern.json").read_text())["charts"]
MARKS = json.loads((HERE / "marks.json").read_text())["charts"]
SPEC = shape.FACTS["paint"]
COLOUR = {name: np.array(value) for name, value in SPEC["colours"]["value"].items()}
FINISH = {name: (np.array(colour), rough, metal) for name, (colour, rough, metal) in SPEC["finishes"]["value"].items()}

# What a chart's pixels name
PAINTS = ["light", "dark", "under", "cone", "panel", "pale", "strip", "red", "white", "black", "yellow", "stencil", "sealant"]
CHARTS = {   # the first corner (station, up the chart), the last, pixels a metre
	"above": ((-0.1, -7.1), (20.3, 7.1), 500), "below": ((-0.1, -7.1), (20.3, 7.1), 500),
	"port": ((-0.1, -1.6), (10.2, 1.7), 700), "starboard": ((-0.1, -1.6), (10.2, 1.7), 700),
	**{f"fin_{face}_{side}": ((14.0, 0.3), (18.2, 2.8), 700) for face in ("outer", "inner") for side in ("starboard", "port")},
}
LINE = 0.62      # how much of the light a joint's line takes
SEAM = 0.85      # and the open gap round a moving part


class Chart:
	# One side's paint laid flat: `what`, a paint a pixel, and `line`, how dark the joints and fasteners over it are
	def __init__(self, name, seams=()):
		(self.left, self.low), (right, self.high), self.scale = CHARTS[name]
		size = round((right - self.left) * self.scale), round((self.high - self.low) * self.scale)
		self.name, self.lean = name, math.cos(shape.FIN["lean"]) if name.startswith("fin") else 1.0   # a fin's height stands for its slant
		self.turned = name in ("starboard", "fin_outer_starboard", "fin_inner_port")   # read from the other end: the nose lies to the right
		what, line = Image.new("L", size, 0), Image.new("L", size, 0)
		self.pen, self.scribe = ImageDraw.Draw(what), ImageDraw.Draw(line)
		self.pattern()
		self.marks(seams)
		self.what, self.line = np.asarray(what), np.asarray(line)

	def at(self, points):
		return [((x - self.left) * self.scale, (self.high - y) * self.scale) for x, y in points]

	def fill(self, points, paint):
		if len(points) > 2:
			self.pen.polygon(self.at(points), fill=PAINTS.index(paint))

	def stroke(self, points, wide, paint):
		self.pen.line(self.at(points), fill=PAINTS.index(paint), width=max(1, round(wide * self.scale)), joint="curve")

	def score(self, points, wide, dark):
		self.scribe.line(self.at(points), fill=round(255 * dark), width=max(1, round(wide * self.scale)), joint="curve")

	def pattern(self):
		chart, dark = PATTERN[self.name], "under" if self.name == "below" else "dark"
		if chart["traced"]:   # outlines filled by crossings: each turns over what it holds
			whole = np.zeros(self.pen.im.size[::-1], bool)
			for outline in chart["traced"]:
				q = np.array(self.at(outline))
				low, high = np.floor(q.min(0)).astype(int) - 1, np.ceil(q.max(0)).astype(int) + 2
				piece = Image.new("1", tuple((high - low).tolist()), 0)
				ImageDraw.Draw(piece).polygon([tuple(p) for p in (q - low).tolist()], fill=1)
				a, b = np.maximum(low, 0), np.minimum(high, whole.shape[::-1])
				whole[a[1]: b[1], a[0]: b[0]] ^= np.asarray(piece)[a[1] - low[1]: b[1] - low[1], a[0] - low[0]: b[0] - low[0]]
			self.pen.bitmap((0, 0), Image.fromarray(whole), fill=PAINTS.index(dark))
		for on, outline in chart["laid"]:
			self.fill(outline, dark if on else "light")
		joint = next(e["at"] for e in MARKS["port"]["lines"] if e.get("what") == "radome joint")
		if self.name in ("port", "starboard"):
			self.fill([(-1, 3), (joint[0][0], 3), *joint, (joint[-1][0], -3), (-1, -3)], "cone")
		elif self.name == "below":
			self.fill([(-1, 3), (1.885, 3), (1.885, -3), (-1, -3)], "cone")

	def marks(self, seams):
		chart = MARKS[self.name]
		sides = (1, -1) if chart.get("both") else (1,)
		if self.name in ("port", "starboard"):   # the sealant round the panes: the windscreen's ends at the sensor ball's mount
			panes = shape.FACTS["body"]["canopy"]
			for outline in (panes["windscreen"][2:], panes["glass"]):
				self.stroke(outline, 0.026, "sealant")
		for e in chart["patches"]:
			self.fill(e["at"], e["finish"])
		for m in sides:
			for e in chart["lines"]:
				points = [(x, y * m) for x, y in e["at"]]
				if e.get("strip"):
					self.stroke(points, e["wide"] / 1000, "strip")
				else:
					self.score(points, e.get("wide", 3) / 1000, LINE)
			for e in chart["rows"]:
				self.row([(x, y * m) for x, y in e["at"]], e["pitch"], e.get("size", 7) / 1000)
		for points, wide in seams:
			self.score(points, wide, SEAM)
		for e in chart["spots"]:
			getattr(self, e["kind"])(e)
		for e in chart["texts"]:
			self.text(e)

	def row(self, points, pitch, size):
		p = np.array(points, float)
		way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
		for t in np.linspace(0, way[-1], max(2, round(way[-1] / pitch) + 1)):
			(x, y), = self.at([(np.interp(t, way, p[:, 0]), np.interp(t, way, p[:, 1]))])
			r = size * self.scale / 2
			self.scribe.ellipse((x - r, y - r, x + r, y + r), fill=round(255 * 0.34))

	def round(self, at, radius, paint):
		(x, y), = self.at([at])
		r = radius * self.scale
		self.pen.ellipse((x - r, y - r * self.lean, x + r, y + r * self.lean), fill=PAINTS.index(paint))

	def disc(self, e):
		self.round(e["at"], e["size"], "pale")

	def star(self, e):
		# Red, edged white and then thinly red; a point up on a fin and forward on a wing
		(x, y), size, up = e["at"], e["size"], self.name.startswith("fin")
		for reach, paint in ((1.0, "red"), (0.965, "white"), (0.715, "red")):
			points = []
			for k in range(10):
				r = size * reach * (1.0 if k % 2 == 0 else 0.382)
				a = math.pi * k / 5
				points.append((x + r * math.sin(a), y + r * math.cos(a) * self.lean) if up else (x - r * math.cos(a), y + r * math.sin(a)))
			self.fill(points, paint)

	def cross(self, e):
		(x, y), size = e["at"], e["size"]
		for m in (1, -1):
			self.stroke([(x - size / 2, y - m * size * 0.2), (x + size / 2, y + m * size * 0.2)], 0.018, "stencil")
		self.stroke([(x - size * 0.6, y + size * 0.36), (x + size * 0.6, y + size * 0.36)], 0.006, "stencil")

	def radiation(self, e):
		(x, y), size = e["at"], e["size"]
		self.round(e["at"], size, "yellow")
		for k in range(3):
			a = math.pi * (0.5 + 2 * k / 3)
			ring = [(x + size * r * math.cos(a + t), y + size * r * math.sin(a + t)) for r, turns in ((0.88, (-0.5, -0.25, 0, 0.25, 0.5)), (0.3, (0.5, 0, -0.5))) for t in turns]
			self.fill(ring, "stencil")
		self.round(e["at"], size * 0.2, "stencil")

	def number(self, e):
		(x, y), high, long = e["at"], e["high"], e["long"]
		each = long * 0.455
		outlines = []
		for k, c in enumerate(e["text"]):
			left = -long / 2 + k * (long - each)
			points = [(left + a * each, (b - 0.5) * high) for a, b in letters.FIGURES[c]]
			outlines.append([(x - a if self.turned else x + a, y + b) for a, b in points])
		for points in outlines:
			self.stroke(points + points[:2], 0.036, "white")
		for points in outlines:
			self.fill(points, "red")

	def text(self, e):
		(x, y), high, paint = e["at"], e["high"], {"red": "stencil", "black": "black"}[e["colour"]]
		m = -1 if self.turned else 1
		if "frame" in e:
			w, h = np.array(e["frame"]) / 2
			corners = [(-w, -h), (w, -h), (w, h), (-w, h), (-w, -h)]
			for (a, b), (c, d) in zip(corners, corners[1:]):
				far = math.hypot(c - a, d - b)
				n = max(1, round(far / 0.045)) if e.get("dashed") else 1
				for k in range(n):
					s, t = k / n, (k + (0.72 if n > 1 else 1)) / n
					self.stroke([(x + a + (c - a) * s, y + (b + (d - b) * s) * self.lean), (x + a + (c - a) * t, y + (b + (d - b) * t) * self.lean)], 0.0045, paint)
		rows = e["lines"]
		for i, words in enumerate(rows):
			wide = e.get("long", min(letters.long(words) * high * 0.92, (e["frame"][0] * 0.94) if "frame" in e else 9))
			stretch = wide / (letters.long(words) * high)
			foot = y + ((len(rows) - 1) / 2 - i) * high * 1.45 * self.lean - high / 2
			for stroke in letters.lines(words):
				self.stroke([(x + m * (a * high * stretch - wide / 2), foot + b * high) for a, b in stroke], high * (0.17 if e.get("kind") == "title" else 0.15), paint)

	def read(self, x, y, blur):
		# At places on the chart: how much of each paint a texel takes, four reads `blur` metres across
		weights, dark = np.zeros((len(x), len(PAINTS)), np.float32), np.zeros(len(x), np.float32)
		rows = np.arange(len(x))
		for a in (-0.25, 0.25):
			for b in (-0.25, 0.25):
				i = np.clip(((self.high - y - b * blur) * self.scale).astype(np.int32), 0, self.what.shape[0] - 1)
				j = np.clip(((x + a * blur - self.left) * self.scale).astype(np.int32), 0, self.what.shape[1] - 1)
				weights[rows, self.what[i, j]] += 0.25
				dark += self.line[i, j] * np.float32(0.25 / 255)
		return weights, dark


# --- wear -------------------------------------------------------------------------
def noise(p, seed):
	# Smooth noise from -1 to 1 on a lattice a metre across
	q = np.floor(p).astype(np.int64)
	f = (p - q).astype(np.float32)
	f = f * f * (3 - 2 * f)
	out = np.zeros(len(p), np.float32)
	for c in range(8):
		o = np.array([c & 1, c >> 1 & 1, c >> 2 & 1])
		h = ((q + o) * np.array([73856093, 19349663, 83492791])).sum(1) + seed * 1000003
		h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
		h = ((h ^ (h >> 16)) & 0xFFFF).astype(np.float32) / 32767.5 - 1
		w = np.where(o, f, 1 - f).prod(1)
		out += h * w.astype(np.float32)
	return out


def encoded(c):
	# Linear light to sRGB, 0 to 1
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - 0.055)


def facing(p, n, node):
	# Which chart each place reads. The nose and the flanks ahead of the wing are read from the side, a fin from its own faces, the rest from above and below
	leaning = (n[:, 2] > -0.75) & (p[:, 2] > 0.32) & (p[:, 0] > 13)   # the fins' beams' flanks lean under a little: the top's paint runs down them to the foot
	out = np.where((n[:, 2] >= 0) | leaning, "above", "below").astype("U20")
	side = np.where(p[:, 1] >= 0, "starboard", "port")
	if node.startswith("fin"):
		name = "starboard" if node.endswith("right") else "port"
		return np.where(n[:, 1] * (1 if name == "starboard" else -1) >= 0, f"fin_outer_{name}", f"fin_inner_{name}").astype("U20")
	if node.split("_")[0] in ("wing", "flap", "flaperon", "aileron", "extension", "tailplane"):
		return out
	s, up, away = p[:, 0], n[:, 2], n[:, 1] * np.sign(p[:, 1])
	flank = np.where(up >= 0, (s < 6.5) | (s < 8.7) & (up < 0.62) & (np.abs(p[:, 1]) < 1.35), (up > -0.6) & (s < 9.9) & (away > 0) | (up > -0.9) & (s > 9.35) & (s < 9.9) & (np.abs(p[:, 1]) > 1.7))   # the last: the foot of the intake's stripe
	return np.where(flank, side, out).astype("U20")


class Paint:
	encoded = staticmethod(encoded)

	def __init__(self, seams):
		self.seams, self.charts = seams, {}

	def chart(self, name):
		if name not in self.charts:
			self.charts[name] = Chart(name, self.seams.get(name, ()))
		return self.charts[name]

	def skin(self, p, n, node, texel):
		# (colour, roughness and metalness) at places of the painted skin
		colour, dark = np.empty((len(p), 3), np.float32), np.empty(len(p), np.float32)
		which = facing(p, n, node)
		table = np.stack([COLOUR[name] for name in PAINTS]).astype(np.float32)
		for name in np.unique(which):
			at = np.flatnonzero(which == name)
			up = p[at, 1] if name in ("above", "below") else p[at, 2]
			weights, dark[at] = self.chart(str(name)).read(p[at, 0], up, texel)
			colour[at] = weights @ table
		wear = SPEC["wear"]["value"]
		cloud = noise(p * 1.7, 1) * 0.6 + noise(p * 6.1, 2) * 0.4
		streak = noise(p * [1.1, 14, 14], 3)
		under = np.clip(-n[:, 2], 0, 1) * np.clip((p[:, 0] - 6) / 6, 0, 1)
		tone = 1 + wear["cloud"] * cloud + (wear["streak"] + wear["under"] * under) * np.minimum(streak, 0.3) + wear["grain"] * noise(p * 190, 4)
		colour *= (tone * (1 - dark))[:, None].astype(np.float32)
		surface = np.stack([np.clip(wear["rough"] + 0.04 * cloud + 0.2 * dark, 0, 1), np.zeros(len(p))], -1).astype(np.float32)
		return colour, surface

	def fitting(self, p, finish):
		# The same for one of the plain finishes, by its kind
		base, rough, metal = FINISH[finish]
		cloud, fine = noise(p * 9, 5), noise(p * 55, 6)
		tone, sheen = 1 + 0.07 * cloud + 0.05 * fine, rough + 0.05 * cloud
		colour = np.broadcast_to(base, (len(p), 3)).astype(np.float32)
		if finish.startswith("nozzle"):   # heat's stains run along the petals, blue-grey to bronze
			y = np.abs(p[:, 1])
			turn = np.arctan2(p[:, 2], y - 1.5) if len(p) else y
			run = noise(np.stack([p[:, 0] * 2.2, turn * 9, np.sign(p[:, 1]) * 7.5], -1), 7) * 0.6 + noise(np.stack([p[:, 0] * 5, turn * 31, y * 0], -1), 8) * 0.4
			cold = np.array([0.082, 0.090, 0.092]) if finish == "nozzle" else base * [0.62, 0.68, 0.8]
			mix = np.clip(0.5 + 0.9 * run, 0, 1)[:, None]
			colour = (colour * mix + cold * (1 - mix)).astype(np.float32)
			sheen = sheen + 0.12 * run
		elif finish == "grid":   # the grids over the ducts' outlets: a fine weave, and the pale studs that hold it
			beside = p[:, 0] < 9.9
			a = np.where(beside, 8.358 * p[:, 0] + 4.868 * p[:, 2] - 78.915, 10.2 * p[:, 0] - 0.112)   # rows leaning as 52-port-aminov and p-below-bay show them
			b = np.where(beside, 1.837 * p[:, 0] - 9.919 * p[:, 2] - 19.399, 10 * np.abs(p[:, 1]) + p[:, 0] - 0.23)
			off = np.hypot((a - np.round(a)) * 0.105, (b - np.round(b)) * 0.1)
			stud = np.clip((0.017 - off) / 0.006, 0, 1) * (np.abs(p[:, 1]) > 0.8)
			weave = 0.78 + 0.22 * np.cos(2 * math.pi * p[:, 0] / 0.036) * np.cos(2 * math.pi * (p[:, 1] - p[:, 2]) / 0.036)
			colour = (colour * weave[:, None] * (1 - stud[:, None]) + np.array([0.46, 0.43, 0.36]) * stud[:, None]).astype(np.float32)
		elif finish == "burner":
			tone = tone + 0.25 * noise(p * [3, 20, 20], 9)
		elif finish == "tyre":
			tone = tone + 0.25 * np.maximum(cloud, 0)
		return colour * tone[:, None].astype(np.float32), np.stack([np.clip(sheen, 0.05, 1), np.full(len(p), metal)], -1).astype(np.float32)
