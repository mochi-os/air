# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's paint, worked out for each texel from the place it shows: the
# camouflage, panel lines, fastener rows and markings of 63106 (marks.py, read off the
# photos flat.py lays on the skin) are drawn on one flat chart a side, and a
# texel reads the chart its surface faces. numpy and Pillow alone, so it can
# be looked at without Blender. The method is the J-15T's and the J-35's.
#
# usage, for a look: python3 -B paint.py OUT.jpg CHART [u0 u1 v0 v1] [WIDTH]
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aft  # noqa: E402
import airframe  # noqa: E402
import marks  # noqa: E402
import stores  # noqa: E402
import surfaces  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
SPEC, MIDDLE = FACTS["paint"], FACTS["nozzle"]["middle"]
COLOUR = {name: np.array(value, np.float32) for name, value in SPEC["colours"]["value"].items()}
FINISH = {name: (np.array(colour, np.float32), rough, metal) for name, (colour, rough, metal) in SPEC["finishes"]["value"].items()}
FONTS = {"plain": ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0), "chinese": ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2)}

# What a chart's pixels name, and the place of each on the jet: station aft, then height or side, metres (frame.py)
PAINTS = list(COLOUR)
CHARTS = {   # the first corner, the last, pixels a metre
	"above": ((-0.1, -6.7), (21.4, 6.7), 500), "below": ((-0.1, -6.7), (21.4, 6.7), 500),
	"port": ((-0.1, -1.25), (21.4, 1.6), 800), "starboard": ((-0.1, -1.25), (21.4, 1.6), 800),
	**{f"canard_{face}": ((6.4, -4.1), (9.8, 4.1), 700) for face in ("above", "below")},
	**{f"fin_{face}_{side}": ((16.9, -0.2), (21.0, 2.6), 1000) for face in ("outer", "inner") for side in ("right", "left")},
	"hull": ((4.3, -1.0), (7.6, 0.6), 800),
	"ventral": ((17.5, -1.0), (20.4, 0.2), 500),
}
TURNED = ("below", "starboard", "canard_below", "fin_outer_right", "fin_inner_left")      # charts whose nose is to the right as the eye sees them: lettering lies mirrored on them


def digit(c, w, h, s):
	# A numeral `w` wide, `h` high and `s` thick as solid shapes and the holes in them (255, 0), read off j20-63106-fin-number: its outer corners cut off, its counters square
	cut = 0.62 * s
	if c == "1":
		return [([((w - s) / 2, 0), ((w - s) / 2, h), ((w + s) / 2, h), ((w + s) / 2, 0)], 255)]
	box = lambda a, b, d, e: [(a, b), (d, b), (d, e), (a, e)]
	body = [(cut, 0), (w - cut, 0), (w, cut), (w, h - cut), (w - cut, h), (cut, h), (0, h - cut), (0, cut)]
	middle = 0.54 * h      # the lower bowl's top
	if c == "0":
		return [(body, 255), (box(s, s, w - s, h - s), 0)]
	if c == "6":
		return [(body, 255), (box(s, s, w - s, middle - s), 0), (box(s, middle, w - s, h - s), 0), ([(w - s, middle), (w - cut, middle), (w, middle - cut), (w + 0.02, middle - cut), (w + 0.02, 0.735 * h), (w - s, 0.735 * h)], 0)]
	if c == "3":
		waist, nick = 0.51 * h, 0.4 * s
		return [(body, 255), (box(s, s, w - s, waist - s / 2), 0), (box(s, waist + s / 2, w - s, h - s), 0), (box(-0.02, 0.3 * h, s, 0.7 * h), 0), (box(s - 0.001, waist - s / 2, 0.38 * w, waist + s / 2), 0), ([(w, waist - nick * 1.5), (w - nick, waist), (w, waist + nick * 1.5), (w + 0.02, waist)], 0)]
	raise ValueError(c)


LINE = 0.55      # how much of the light a joint's line takes


class Chart:
	# One side laid flat: `what`, a paint a pixel, and `line`, how dark the joints and fasteners over it are
	def __init__(self, name):
		(self.left, self.low), (right, self.high), self.scale = CHARTS[name]
		self.size = round((right - self.left) * self.scale), round((self.high - self.low) * self.scale)
		self.name, self.turned = name, name in TURNED
		what, line = Image.new("L", self.size, 0), Image.new("L", self.size, 0)
		self.pen, self.scribe = ImageDraw.Draw(what), ImageDraw.Draw(line)
		for e in marks.CHARTS[name]():
			getattr(self, e["kind"])(e)
		self.what, self.line = np.asarray(what), np.asarray(line)

	def at(self, points, turn=1):
		return [((x - self.left) * self.scale, (self.high - y * turn) * self.scale) for x, y in points]

	def wide(self, metres):
		return max(1, round(metres * self.scale))

	# the kinds of mark -----------------------------------------------------------
	def fill(self, e, turn=1):
		self.pen.polygon(self.at(e["at"], turn), fill=PAINTS.index(e["paint"]))

	def stroke(self, e, turn=1):      # a painted line, `wide` in millimetres
		points = e["at"] + e["at"][:2] if e.get("closed") else e["at"]
		self.pen.line(self.at(points, turn), fill=PAINTS.index(e["paint"]), width=self.wide(e["wide"] / 1000), joint="curve")

	def joint(self, e, turn=1):       # a panel's edge
		points = e["at"] + e["at"][:1] if e.get("closed") else e["at"]
		self.scribe.line(self.at(points, turn), fill=round(255 * e.get("dark", LINE)), width=self.wide(e.get("wide", 3) / 1000), joint="curve")

	def screws(self, e, turn=1):      # a row of fastener heads
		p = np.array(e["at"] + e["at"][:1] if e.get("closed") else e["at"], float)
		way = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
		r = max(e.get("size", 7) / 2000 * self.scale, 0.7)
		for t in np.linspace(0, way[-1], max(2, round(way[-1] / e.get("pitch", 0.04)) + 1)):
			(x, y), = self.at([(np.interp(t, way, p[:, 0]), np.interp(t, way, p[:, 1]))], turn)
			self.scribe.ellipse((x - r, y - r, x + r, y + r), fill=round(255 * e.get("dark", 0.3)))

	def disc(self, e, turn=1):
		(x, y), = self.at([e["at"]], turn)
		r = e["size"] / 2 * self.scale
		if "paint" in e:
			self.pen.ellipse((x - r, y - r, x + r, y + r), fill=PAINTS.index(e["paint"]))
		if e.get("dark", 0 if "paint" in e else LINE):
			self.scribe.ellipse((x - r, y - r, x + r, y + r), outline=round(255 * e.get("dark", LINE)), width=self.wide(e.get("wide", 3) / 1000))

	def radiation(self, e, turn=1):
		(x, y), size, paint = e["at"], e["size"] / 2, e.get("paint", "stencil")
		for k in range(3):
			a = math.pi * (0.5 + 2 * k / 3)
			ring = [(x + size * r * math.cos(a + t), y + size * r * math.sin(a + t)) for r, turns in ((1, (-0.5, -0.25, 0, 0.25, 0.5)), (0.3, (0.5, 0, -0.5))) for t in turns]
			self.pen.polygon(self.at(ring, turn), fill=PAINTS.index(paint))
		self.disc({"at": e["at"], "size": size * 0.36, "paint": paint}, turn)

	def warning(self, e, turn=1):      # a triangle, point up, in an edge of another colour
		(x, y), size = e["at"], e["size"]
		for reach, paint in ((1.0, e.get("edge", "black")), (0.66, e["paint"])):
			self.pen.polygon(self.at([(x + size / 2 * reach * a, y + size * 0.866 * reach * (b - 1 / 3)) for a, b in ((-1, 0), (1, 0), (0, 1))], turn), fill=PAINTS.index(paint))

	def text(self, e, turn=1):
		# Rows of words, `high` metres tall a row's capitals (or its characters), the middle of all at `at`, `long` metres if the longest was measured, leaning `lean` degrees
		big = 96
		file, index = FONTS["chinese" if any(ord(c) > 0x2E00 for words in e["rows"] for c in words) else "plain"]
		font = ImageFont.truetype(file, big, index=index)
		rows = []
		for words in e["rows"]:
			box = font.getbbox(words)
			cell = Image.new("L", (box[2] - box[0] + 4, box[3] - box[1] + 4), 0)
			ImageDraw.Draw(cell).text((2 - box[0], 2 - box[1]), words, fill=255, font=font)
			rows.append(cell)
		gap = round(e.get("gap", 0.45) * big * 0.72)
		sheet = Image.new("L", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), 0)
		y = 0
		for r in rows:
			sheet.paste(r, (0 if e.get("left") else (sheet.width - r.width) // 2, y))
			y += r.height + gap
		k = e["high"] * self.scale / rows[0].height
		size = max(1, round(e["long"] * self.scale if "long" in e else sheet.width * k)), max(1, round(sheet.height * k))
		sheet = sheet.resize(size, Image.LANCZOS)
		self.lay(sheet, e, turn)

	def glyphs(self, e, turn=1):      # the jet's own numbers: straight strokes with their corners cut off, `wide` a character (a 1 stands in the middle of `one`), `stroke` thick, `space` between two, their tops `slant` aft of their feet for each metre up, on either side of the jet
		k, words = 4 * self.scale, e["rows"][0]
		wide = [e.get("one", e["stroke"]) if c == "1" else e["wide"] for c in words]
		slant = e.get("slant", 0) * (-1 if self.turned else 1)
		size = round((sum(wide) + e["space"] * (len(words) - 1) + abs(slant) * e["high"]) * k), round(e["high"] * k)
		sheet, begin = Image.new("L", size, 0), max(0, -slant) * e["high"]
		pen = ImageDraw.Draw(sheet)
		for c, broad in zip(words, wide):
			for shape, ink in digit(c, broad, e["high"], e["stroke"]):
				pen.polygon([((begin + x + slant * y) * k, (e["high"] - y) * k) for x, y in shape], fill=ink)
			begin += broad + e["space"]
		self.lay(sheet.resize((size[0] // 4, size[1] // 4), Image.LANCZOS), e, turn)

	def insignia(self, e, turn=1):      # the star and bars in outline, `long` over all, its top `lean` degrees round to the left from up; `star`: how much wider and higher the star stands than its bars ask
		(x, y), r, a = e["at"], e["long"] / 5.06, math.radians(e.get("lean", 0))
		at = lambda line: [(x + r * (u * math.cos(a) - v * math.sin(a)), y + r * (u * math.sin(a) + v * math.cos(a))) for u, v in line]
		wide, high = e.get("star", (1, 1))
		star = [(m * wide * math.cos(math.pi * (0.5 + k / 5)), m * high * math.sin(math.pi * (0.5 + k / 5))) for k, m in enumerate((1, 0.382) * 5)]
		for side in (1, -1):
			self.stroke({"at": at([(side * u, v) for u, v in ((2.53, 0.30), (1.24, 0.30), (0.64, -0.10), (0.72, -0.30), (2.53, -0.30))]), "closed": 1, "wide": e["wide"], "paint": e["paint"]}, turn)
			self.stroke({"at": at([(side * 0.18, 0.02), (side * 0.09, 0.27)]), "wide": e["wide"] * 0.8, "paint": e["paint"]}, turn)
		self.stroke({"at": at(star), "closed": 1, "wide": e["wide"], "paint": e["paint"]}, turn)
		for line in ([(-0.10, 0.27), (0.03, 0.27)], [(-0.17, -0.13), (0.17, -0.13)]):
			self.stroke({"at": at(line), "wide": e["wide"] * 0.8, "paint": e["paint"]}, turn)

	def lay(self, sheet, e, turn):      # a sheet of lettering onto the chart
		if "outline" in e:      # its edges alone, that many millimetres wide
			wide = 2 * max(1, round(e["outline"] / 2000 * self.scale)) + 1
			solid = ImageOps.expand(sheet.point(lambda v: 255 * (v > 110)), wide)
			sheet = ImageChops.subtract(solid.filter(ImageFilter.MaxFilter(wide)), solid.filter(ImageFilter.MinFilter(wide)))
		if self.turned:
			sheet = sheet.transpose(Image.FLIP_LEFT_RIGHT)
		sheet = sheet.rotate(e.get("lean", 0), expand=True, resample=Image.BICUBIC)
		(x, y), = self.at([e["at"]], turn)
		self.pen.bitmap((round(x - sheet.width / 2), round(y - sheet.height / 2)), sheet.point(lambda v: 255 * (v > 110)).convert("1"), fill=PAINTS.index(e["paint"]))

	def outline(self, e, turn=1):      # a shape traced from a photo: polygons, each `fill` or `cut` out again to the skin, or drawn as a line
		for part in e["parts"]:
			if "wide" in part:
				self.stroke({**part, "paint": part.get("paint", e["paint"])}, turn)
			else:
				self.fill({**part, "paint": part.get("paint", e["paint"])}, turn)

	def read(self, x, y, blur):
		# At places on the chart: how much of each paint a texel takes, and how dark its lines are: four reads `blur` metres across
		weights, dark = np.zeros((len(x), len(PAINTS)), np.float32), np.zeros(len(x), np.float32)
		rows = np.arange(len(x))
		for a in (-0.25, 0.25):
			for b in (-0.25, 0.25):
				i = np.clip(((self.high - y - b * blur) * self.scale).astype(np.int32), 0, self.size[1] - 1)
				j = np.clip(((x + a * blur - self.left) * self.scale).astype(np.int32), 0, self.size[0] - 1)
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


PLANE = surfaces.fin()[2]
FOOT = np.array([0.0, 0.33, 2.09])


def facing(p, n, node):
	# Which chart each place reads, and where on it: places and normals are (station, height, side)
	side, sign = np.where(p[:, 2] >= 0, "starboard", "port"), np.where(p[:, 2] >= 0, 1, -1)
	out, u, v = np.where(n[:, 1] >= 0, "above", "below").astype("U20"), p[:, 0].copy(), p[:, 2].copy()
	kind = node.split("_")[0]
	if kind == "canard":
		return np.char.add("canard_", out), u, v
	own = p * np.stack([np.ones(len(p)), np.ones(len(p)), sign], 1)
	off = (own - PLANE.middle) @ PLANE.normal
	tall = np.full(len(p), kind == "fin")
	if node == "body":      # the fins' fixed stubs, and the fins under the tail
		along = (own - FOOT) @ PLANE.across
		tall = (p[:, 0] > 17.0) & (np.abs(off) < np.where(p[:, 0] < 18.5, 0.065, 0.045)) & (along > -0.02) & ((n[:, 1] < 0.85) | (along > 0.1))      # and not the fairing round their feet
		out[(p[:, 0] > 17.6) & (own[:, 2] > 2.0) & (p[:, 1] < -0.06) & (np.abs(n[:, 1]) < 0.6)] = "ventral"
	if tall.any():
		outward = (n * np.stack([np.ones(len(p)), np.ones(len(p)), sign], 1)) @ PLANE.normal >= 0
		name = np.char.add(np.where(outward, "fin_outer_", "fin_inner_"), np.where(sign > 0, "right", "left"))
		out[tall], v[tall] = name[tall], ((own - FOOT) @ PLANE.across)[tall]
	if kind in ("fin", "flap", "aileron"):
		return out, u, v
	flank = (np.abs(n[:, 1]) < 0.72) & (n[:, 2] * sign > 0) & ((out == "above") | (out == "below")) & (own[:, 2] < 2.62)
	flank &= ~((p[:, 0] > 4.8) & (p[:, 0] < 7.7) & (own[:, 2] < 0.4) & (p[:, 1] < -0.6))      # the nose leg's door lies whole on the chart from below
	flank &= ~((node == "body") & (p[:, 0] > 16.5) & (n[:, 1] > 0) & (p[:, 1] > 0.15))      # the valleys between the engines, the shelves and the fins, which the side views do not see into
	flank &= ~((node == "body") & (p[:, 0] > 9.3) & (p[:, 0] < 11.15) & (own[:, 2] > 1.93) & (p[:, 1] > 0.12) & (n[:, 1] < 0))      # under the wing root's strake, ahead of the wheel's door
	boom = (node == "body") & (p[:, 0] > 17.8) & (own[:, 2] > 2.27) & (own[:, 2] < 2.5) & (p[:, 1] > -0.092) & (p[:, 1] < 0.24) & (np.abs(n[:, 1]) < 0.72)      # the tail boom's steep faces: each wears what the level one beside it does
	flank, out[boom] = flank & ~boom, np.where(n[boom, 1] >= 0, "above", "below")
	out[flank], v[flank] = side[flank], p[flank, 1]
	if node == "body":      # the hull inside the intake's mouth, which the cowl hides from the side; and ahead of the lips, which wear a pale band that is theirs alone
		mouth = (p[:, 0] > 5.3) & (p[:, 0] < 7.5)
		hull = mouth & airframe.ahead(own - [0.004, 0, 0])
		out[flank & mouth & (own[:, 2] < 0.9) | flank & hull & (p[:, 1] < 0.425)] = "hull"
	return out, u, v


class Paint:
	def __init__(self):
		self.charts = {}

	def chart(self, name):
		if name not in self.charts:
			self.charts[name] = Chart(name)
		return self.charts[name]

	def skin(self, p, n, node, finish, texel):
		# (colour, roughness and metalness, how deep its lines lie from 0 to 1) at places of the painted skin, or of a painted part whose own colour lies under the marks
		colour, dark, bare = np.empty((len(p), 3), np.float32), np.empty(len(p), np.float32), np.empty(len(p), np.float32)
		which, u, v = facing(p, n, node)
		table = np.stack([COLOUR[name] for name in PAINTS])
		if finish != "skin":
			table[0] = FINISH[finish][0]
		sheen = SPEC["sheen"]["value"]
		metal = np.array([sheen["metal"] * (name in sheen["paints"]) for name in PAINTS], np.float32)
		if finish not in ("skin", "frame"):
			metal[0] = 0
		table = table / (1 - metal[:, None])      # COLOUR is what a paint scatters: the metal's share mirrors instead
		for name in np.unique(which):
			at = np.flatnonzero(which == name)
			weights, dark[at] = self.chart(str(name)).read(u[at], v[at], texel)
			colour[at], bare[at] = weights @ table, weights @ metal
		wear = SPEC["wear"]["value"]
		cloud = noise(p * 1.7, 1) * 0.6 + noise(p * 6.1, 2) * 0.4
		streak = noise(p * [1.1, 14, 14], 3)
		under = np.clip(-n[:, 1], 0, 1) * np.clip((p[:, 0] - 9) / 6, 0, 1)
		tone = 1 + wear["cloud"] * cloud + (wear["streak"] + wear["under"] * under) * np.minimum(streak, 0.3) + wear["grain"] * noise(p * 190, 4)
		colour *= (tone * (1 - dark))[:, None].astype(np.float32)
		rough = np.clip(wear["rough"] + 0.04 * cloud + 0.2 * dark, 0, 1)
		return colour, np.stack([rough, bare * (1 - dark)], -1).astype(np.float32), dark

	def tank(self, p, texel):
		# How much of each texel the joints, panel and caps of a drop tank's skin cover: every tank the same part
		s, out = stores.STORES, np.zeros(len(p), np.float32)
		t, drawn = s["tank"], s["tank"]["marks"]
		cover = lambda away, half: np.clip((half - away) / texel + 0.5, 0, 1)
		for which in ("inner", "outer"):
			for sign in (-1, 1):
				along, z = p[:, 0] - s[which]["nose"], p[:, 2] - s[which]["out"] * sign
				up = p[:, 1] - stores.spine(along)
				radius = np.hypot(up, z)
				at = np.flatnonzero((along > 0.3) & (along < t["profile"][-1][0]) & (np.abs(radius - stores.round_(along)) < 0.012))
				a, r, angle = along[at], radius[at], np.degrees(np.arctan2(up[at], z[at]))
				arc = lambda to: np.radians(np.abs((angle - to + 180) % 360 - 180)) * r
				shade = np.max([cover(np.abs(a - j), 0.004) for j in drawn["joints"]], 0)
				(fore, aft), (low, high) = drawn["panel"]["along"], drawn["panel"]["angle"]
				inside = (a > fore - 0.003) & (a < aft + 0.003) & (angle > low - 0.5) & (angle < high + 0.5)
				shade = np.maximum(shade, 0.8 * inside * np.max([cover(np.abs(a - fore), 0.0025), cover(np.abs(a - aft), 0.0025), cover(arc(low), 0.0025), cover(arc(high), 0.0025)], 0))
				c = drawn["cap"]
				ring = np.hypot(a - c["along"], arc(c["angle"]))
				shade = np.maximum(shade, 0.8 * cover(np.abs(ring - c["radius"]), 0.003))
				for u, v, long, wide in drawn["slots"]:
					shade = np.maximum(shade, cover(np.maximum(np.abs(a - u) - long, arc(v) - wide), 0.0))
				out[at] = shade
		return out

	def nozzle(self, p, finish, colour, tone, cloud, texel):
		# An engine's exhaust: four rivets on each outer petal, the ring's plates and their screws, and the soot inside, thick ahead of the tips
		s, turn, away = aft.about(p)      # as aft.round_: from the top, going outboard
		z = FACTS["nozzle"]
		cover = lambda off, half: np.clip((half - off) / texel + 0.5, 0, 1)
		part = lambda count, by=0.0: (turn * count / (2 * np.pi) - by + 0.5) % 1 - 0.5      # how far round from the middle of its plate, in plates
		arc = 2 * np.pi / 18 * away
		if finish == "petal":
			off = np.min([np.hypot(s - at, (part(18) - a) * arc) for at in (19.38, 19.55) for a in (-0.24, 0.24)], 0)
			colour = colour + (np.float32([0.42, 0.42, 0.40]) - colour) * cover(off, 0.0055)[:, None]
			colour = np.where((np.abs(part(18)) > 0.42)[:, None], colour / FINISH["petal"][0] * np.float32([0.2, 0.193, 0.182]), colour).astype(np.float32)      # the smooth strips between them, paler
		elif finish == "seal":
			edge = (0.5 - np.abs(part(18))) * arc
			screw = np.min([np.hypot(s - at, (part(18) - a) * arc) for at in (19.02, 19.17) for a in (-0.3, 0.3)], 0)
			tone = tone * (1 - 0.6 * cover(edge, 0.002)) * (1 - 0.55 * cover(screw, 0.006))
		else:
			line = np.array(aft.hinges())
			own = np.interp(s, line[:, 0], line[:, 1])
			k, b = part(18), part(18, 0.5)      # in petals, from a petal's middle and from the middle of the strip beside it
			ragged = np.clip(0.5 + 2.2 * noise(np.stack([s * 45, turn * 16, np.sign(p[:, 2]) * 5.5], -1), 9), 0, 1)      # soot the strips' edges wore into the petals
			light, dark = np.zeros(len(p), np.float32), np.zeros(len(p), np.float32)

			def bar(at, half, off, wide):      # an edge across a petal or along it
				return cover(np.abs(s - at), half) * cover(np.abs(off) * arc, wide)

			outer = away > (own + np.interp(s, [z["hinge"][0], z["tip"]], [z["hinge"][1], z["open"]])) / 2
			strip = np.abs(b) < np.where(outer, 0.22, 0.28)
			# the outer petals' inner faces, grey, sooty beside the strips; the inner petals nearly black
			beside = np.clip(1 - np.abs(np.abs(b) - 0.27) / 0.05, 0, 1) * ~strip
			faces = 0.68 * (1 - 0.8 * np.clip(2 * beside, 0, 1) * ragged) * (1 - 0.6 * np.clip((z["inner_tip"] - 0.02 - s) / 0.05, 0, 1))
			wear = np.clip((np.abs(b) - 0.08) / 0.1, 0, 1) * strip
			sooty = 0.18 * (1 + 0.45 * wear * (ragged - 0.35)) * np.where(strip, 1.15, 0.9)
			# a petal's slots in pairs and the bars at its ends; a strip's tongue, its hinge bar and the bracket before it
			for at in (19.415, 19.335):
				dark = np.maximum(dark, bar(at, 0.009, k, 0.018))
				light = np.maximum(light, bar(at - 0.0105, 0.0015, k, 0.018))
			light = np.maximum.reduce([light, bar(19.265, 0.0015, k, 0.02), bar(19.55, 0.0015, k, 0.03), cover(np.abs(s - line[2, 0]), 0.0045), bar(19.205, 0.003, b, 0.032), bar(19.19, 0.002, b, 0.032)])
			tongue = np.abs(b) * arc - np.interp(s, [19.29, 19.44], [0.016, 0.003])
			light = np.maximum(light, 0.45 * cover(np.abs(tongue), 0.0012) * ((s > 19.29) & (s < 19.44)))
			dark = np.maximum.reduce([dark, bar(19.36, 0.003, b, 0.012), bar(19.445, 0.003, b, 0.004)])
			light = np.maximum(light, 0.8 * cover(np.abs(np.hypot(s - 19.175, b * arc) - 0.026), 0.0015) * (s < 19.175))
			rivet = np.min([np.hypot(s - at, (part(18, by) - a) * arc) for at, by, a in ((19.12, 0.5, -0.2), (19.12, 0.5, 0.2), (19.05, 0.0, 0.0), (19.05, 0.5, 0.0))], 0)
			light = np.maximum(light, 0.5 * cover(rivet, 0.004))
			dark = np.maximum(dark, 0.7 * cover((0.28 - np.abs(b)) * arc * np.where(strip, 1, -1), 0.0015))
			# their outer faces: ribs across, pale over black
			back = (away - own > np.where(strip, 0.0125, 0.004)) & (s > z["root"][0] - 0.006)      # and not the pipe's own end
			rib = np.clip(0.5 + 1.6 * np.cos(2 * np.pi * s / 0.024), 0, 1)
			bare = np.where(back, 0.12 + 0.75 * rib, np.where(dark > light, sooty * (1 - 0.85 * dark), sooty + (1.1 - sooty) * light))
			tone = tone * np.where(outer, faces, bare) * (1 - 0.2 * np.maximum(cloud, 0))
			grey = colour.mean(-1, keepdims=True) * np.float32([0.96, 0.99, 1.06])
			colour = np.where(outer[:, None], colour * 0.35 + grey * 0.65, grey).astype(np.float32)
		return colour, tone

	def fitting(self, p, finish, texel):
		# The same for one of the plain finishes, by its kind
		base, rough, metal = FINISH[finish]
		cloud, fine = noise(p * 9, 5), noise(p * 55, 6)
		tone, sheen, lines = 1 + 0.07 * cloud + 0.05 * fine, rough + 0.05 * cloud, 0
		colour = np.broadcast_to(base, (len(p), 3)).astype(np.float32)
		if finish in ("metal", "petal"):      # heat's stains run along the engine's skin, blue-grey to bronze
			turn = np.arctan2(p[:, 1] - MIDDLE[0], np.abs(p[:, 2]) - MIDDLE[1])
			run = noise(np.stack([p[:, 0] * 2.2, turn * 5, np.sign(p[:, 2]) * 7.5], -1), 7) * 0.6 + noise(np.stack([p[:, 0] * 5, turn * 17, np.sign(p[:, 2]) * 3.5], -1), 8) * 0.4
			cold = base * np.float32([0.80, 0.90, 1.08])
			mix = np.clip(0.5 + 0.9 * run, 0, 1)[:, None]
			colour = (colour * mix + cold * (1 - mix)).astype(np.float32)
			sheen = sheen + 0.08 * run
		if finish in ("petal", "petal_inner", "seal"):
			colour, tone = self.nozzle(p, finish, colour, tone, cloud, texel)
		elif finish == "tyre":
			tone = tone + 0.25 * np.maximum(cloud, 0)
		elif finish in ("cloth", "leather", "suit", "vest", "webbing", "cover"):      # cloth creases and fades unevenly
			tone = tone + 0.16 * cloud + 0.08 * fine
		elif finish == "store":
			lines = LINE * self.tank(p, texel)
			tone = tone * (1 - lines)
		return colour * tone[:, None].astype(np.float32), np.stack([np.clip(sheen, 0.05, 1), np.full(len(p), metal)], -1).astype(np.float32), lines


def main():
	out, name, *rest = sys.argv[1:]
	chart = Chart(name)
	table = encoded(np.stack([COLOUR[n] for n in PAINTS]))
	image = table[chart.what] * (1 - chart.line[..., None] / 255.0)
	box = [float(v) for v in rest[:4]] or [chart.left, chart.left + chart.size[0] / chart.scale, chart.low, chart.high]
	(a, c), (b, d) = chart.at([(box[0], box[3]), (box[1], box[2])])
	picture = Image.fromarray((image[max(int(c), 0) : int(d), max(int(a), 0) : int(b)] * 255).astype(np.uint8))
	width = int(rest[4]) if len(rest) > 4 else 1500
	picture.resize((width, round(picture.height * width / picture.width)), Image.LANCZOS).save(out, quality=90)


if __name__ == "__main__":
	main()
