# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's paint, worked out for each texel from the place it shows: 1518's
# panel lines, fastener rows and markings (marks.json, read off the photos
# flat.py lays on the skin) are drawn on one flat chart a side, and a texel
# reads the chart its surface faces. numpy and Pillow alone, so it can be
# looked at without Blender. The method is the Su-57's.
#
# usage, for a look: python3 -B paint.py OUT.jpg CHART [u0 u1 v0 v1] [WIDTH]
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "facts.json").read_text())["paint"]
MARKS = json.loads((HERE / "marks.json").read_text())["charts"]
COLOUR = {name: np.array(value, np.float32) for name, value in SPEC["colours"]["value"].items()}
FINISH = {name: (np.array(colour, np.float32), rough, metal) for name, (colour, rough, metal) in SPEC["finishes"]["value"].items()}
FONTS = {"plain": ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0), "chinese": ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2)}

# What a chart's pixels name, and the place of each on the jet: station aft, then height or side, metres (frame.py)
PAINTS = list(COLOUR)
CHARTS = {   # the first corner, the last, pixels a metre
	"above": ((-0.1, -7.6), (22.0, 7.6), 480), "below": ((-0.1, -7.6), (22.0, 7.6), 480),
	"port": ((-0.1, -1.4), (22.0, 1.75), 700), "starboard": ((-0.1, -1.4), (22.0, 1.75), 700),
	"ventral": ((16.2, -1.7), (18.6, -0.4), 800),      # all four faces of the fins below
	**{f"tip_{side}": ((13.8, -0.2), (17.8, 0.3), 1200) for side in ("starboard", "port")},      # the wing tips' launchers
	**{f"pylon_{place}_{side}": ((s, -0.65), (s + 3.2, 0.12), 1200) for place, s in (("inner", 11.85), ("outer", 12.7)) for side in ("starboard", "port")},      # and the pylons with theirs, by the way a face looks
	"plain": ((0, 0), (1, 1), 4),
	**{f"fin_{face}_{side}": ((14.6, -0.1), (19.5, 3.2), 800) for face in ("outer", "inner") for side in ("starboard", "port")},
}
LINE = 0.55      # how much of the light a joint's line takes


class Chart:
	# One side laid flat: `what`, a paint a pixel, and `line`, how dark the joints and fasteners over it are
	def __init__(self, name, surface="skin"):
		(self.left, self.low), (right, self.high), self.scale = CHARTS[name]
		self.size = round((right - self.left) * self.scale), round((self.high - self.low) * self.scale)
		self.name, self.turned = name, name in ("below", "fin_inner_port") or name.endswith("starboard") and name != "fin_inner_starboard"      # seen with the nose to the right
		what, line = Image.new("L", self.size, 0), Image.new("L", self.size, 0)
		self.pen, self.scribe = ImageDraw.Draw(what), ImageDraw.Draw(line)
		for chart in (*MARKS.get(name, {}).get("like", ()), name):
			for e in MARKS.get(chart, {}).get("marks", ()):
				if e.get("on", surface) != surface:      # the engines' metal and the skin beside them read one chart
					continue
				for turn in (1, -1) if e.get("both") else (1,):
					getattr(self, e["kind"])(e, turn)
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


NAME = f"U{max(map(len, CHARTS))}"      # room for the longest chart's name: numpy cuts one short without a word


def facing(p, n, node):
	# Which chart each place reads: places and normals are (station, height, side)
	side = np.where(p[:, 2] >= 0, "starboard", "port")
	out = np.where(n[:, 1] >= 0, "above", "below").astype(NAME)
	if node.startswith("rudder") or node == "body":
		tall = (p[:, 0] > 14.6) & (p[:, 1] > 0.24) & (np.abs(p[:, 2]) > 1.75) & (np.abs(n[:, 1]) < 0.6)
		outward = n[:, 2] * np.sign(p[:, 2]) >= 0
		fin = np.char.add(np.where(outward, "fin_outer_", "fin_inner_"), side)
		out = np.where(tall, fin, out).astype(NAME)
		if node == "body":
			out = np.where((p[:, 0] > 16.3) & (p[:, 1] < -0.56) & (np.abs(p[:, 2]) > 2.18) & (np.abs(p[:, 2]) < 2.35) & (np.abs(n[:, 1]) < 0.6) & (np.abs(n[:, 2]) > 0.6), "ventral", out).astype(NAME)
	kind, across = node.split("_")[0], np.where(n[:, 2] >= 0, "starboard", "port")
	if kind in ("pylon", "launcher"):
		place = {"4": "inner", "9": "inner", "3": "outer", "10": "outer"}.get(node.split("_")[1])
		return np.where((np.abs(n[:, 2]) > 0.6) & (place is not None), np.char.add(f"pylon_{place}_", across), "plain").astype(NAME)
	if kind in ("ejector", "rack"):
		return np.full(len(p), "plain", NAME)
	if kind == "wing":
		rail = (np.abs(p[:, 2]) > SPEC["rail"]["value"]) & (np.abs(n[:, 2]) > 0.55)
		out = np.where(rail, np.where(across == side, np.char.add("tip_", side), "plain"), out).astype(NAME)
	if kind in ("wing", "flap", "aileron", "canard", "stabilator", "tailplane", "rudder"):
		return out
	# the nose's and hump's sides, and the strake's root ahead of the canard, read their side's chart though they lean well up
	lean = np.where((n[:, 1] > 0) & (np.where(p[:, 0] < 8.6, p[:, 1] < 1.0, (p[:, 1] > 0.38) & (p[:, 0] < 10.2)) & (np.abs(p[:, 2]) > 0.2)), 0.93, 0.72)
	steep = np.abs(n[:, 1]) < lean
	flank = steep & (n[:, 2] * np.sign(p[:, 2]) > 0) & ~np.char.startswith(out, "fin") & (out != "ventral")
	# the walls inside the intake that face outboard stand well in from the marked ones: they wear none
	within = (node == "body") & (p[:, 0] > 8.6) & (p[:, 0] < 12.4) & (p[:, 1] < -0.1) & (np.abs(p[:, 2]) > 0.6) & (np.abs(p[:, 2]) < 1.1)
	return np.where(flank, np.where(within, "plain", side), out).astype(NAME)


class Paint:
	def __init__(self):
		self.charts = {}

	def chart(self, name, surface="skin"):
		if (name, surface) not in self.charts:
			self.charts[name, surface] = Chart(name, surface)
		return self.charts[name, surface]

	def skin(self, p, n, node, finish, texel):
		# (colour, roughness and metalness) at places of the painted skin, or of a painted part whose own colour lies under the marks
		colour, dark, bare = np.empty((len(p), 3), np.float32), np.empty(len(p), np.float32), np.empty(len(p), np.float32)
		which = facing(p, n, node)
		table = np.stack([COLOUR[name] for name in PAINTS])
		if finish != "skin":
			table[0] = FINISH[finish][0]
		metal = np.array([name in SPEC["bare"]["value"] for name in PAINTS], np.float32)
		for name in np.unique(which):
			at = np.flatnonzero(which == name)
			weights, dark[at] = self.chart(str(name)).read(p[at, 0], p[at, 2] if name in ("above", "below") else p[at, 1], texel)
			colour[at], bare[at] = weights @ table, weights @ metal
		wear = SPEC["wear"]["value"]
		cloud = noise(p * 1.7, 1) * 0.6 + noise(p * 6.1, 2) * 0.4
		streak = noise(p * [1.1, 14, 14], 3)
		under = np.clip(-n[:, 1], 0, 1) * np.clip((p[:, 0] - 9) / 6, 0, 1)
		tone = 1 + wear["cloud"] * cloud + (wear["streak"] + wear["under"] * under) * np.minimum(streak, 0.3) + wear["grain"] * noise(p * 190, 4)
		colour *= (tone * (1 - dark))[:, None].astype(np.float32)
		rough = np.clip(wear["rough"] + 0.04 * cloud + 0.2 * dark - wear["polish"] * bare, 0, 1)
		return colour, np.stack([rough, wear["metal"] * bare], -1).astype(np.float32)

	def marked(self, p, n, node, finish, texel):
		# A plain finish with the marks its charts hold for it: the seams and fittings of the engines' bare skin, the hook's warning
		colour, surface = self.fitting(p, finish)
		which = facing(p, n, node)
		table = np.stack([COLOUR[name] for name in PAINTS])
		for name in np.unique(which):
			at = np.flatnonzero(which == name)
			weights, dark = self.chart(str(name), finish).read(p[at, 0], p[at, 2] if name in ("above", "below") else p[at, 1], texel)
			colour[at] = (colour[at] * weights[:, :1] + weights[:, 1:] @ table[1:]) * (1 - dark)[:, None]
		return colour, surface

	def fitting(self, p, finish):
		# The same for one of the plain finishes, by its kind
		base, rough, metal = FINISH[finish]
		cloud, fine = noise(p * 9, 5), noise(p * 55, 6)
		tone, sheen = 1 + 0.07 * cloud + 0.05 * fine, rough + 0.05 * cloud
		colour = np.broadcast_to(base, (len(p), 3)).astype(np.float32)
		if finish in ("metal", "petal", "flap", "lining"):      # heat's stains run along the engine's skin, blue-grey to bronze
			turn = np.arctan2(p[:, 1] + 0.44, np.abs(p[:, 2]) - 1.257)
			run = noise(np.stack([p[:, 0] * 2.2, turn * 5, np.sign(p[:, 2]) * 7.5], -1), 7) * 0.6 + noise(np.stack([p[:, 0] * 5, turn * 17, np.sign(p[:, 2]) * 3.5], -1), 8) * 0.4
			cold = base * np.float32([0.80, 0.90, 1.08])
			mix = np.clip(0.5 + 0.9 * run, 0, 1)[:, None]
			colour = (colour * mix + cold * (1 - mix)).astype(np.float32)
			sheen = sheen + 0.08 * run
		elif finish == "rubber":
			tone = tone + 0.25 * np.maximum(cloud, 0)
		return colour * tone[:, None].astype(np.float32), np.stack([np.clip(sheen, 0.05, 1), np.full(len(p), metal)], -1).astype(np.float32)


def main():
	import sys
	out, name, *rest = sys.argv[1:]
	chart = Chart(*name.split(":"))      # starboard, or starboard:metal
	table = encoded(np.stack([COLOUR[n] for n in PAINTS]))
	image = table[chart.what] * (1 - chart.line[..., None] / 255.0)
	box = [float(v) for v in rest[:4]] or [chart.left, chart.left + chart.size[0] / chart.scale, chart.low, chart.high]
	(a, c), (b, d) = chart.at([(box[0], box[3]), (box[1], box[2])])
	picture = Image.fromarray((image[max(int(c), 0) : int(d), max(int(a), 0) : int(b)] * 255).astype(np.uint8))
	width = int(rest[4]) if len(rest) > 4 else 1500
	picture.resize((width, round(picture.height * width / picture.width)), Image.LANCZOS).save(out, quality=90)


if __name__ == "__main__":
	main()
