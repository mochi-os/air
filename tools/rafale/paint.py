# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Rafale EH's paint: BS 028 of 101 Squadron, its panel lines, rivets and
# markings drawn on flat charts of the skin (drawing.py) in the coordinates
# chart.py unrolls the photos in, so each was read straight off one. Port side
# and upper surfaces from ex-IN028a and ex-IN8468424, the belly and the wings'
# undersides from ex-FR113IW and ex-FR155. Starboard mirrors port but for what
# is written. Colours are shares of the roundel's white in ex-IN028a and
# ex-IN8468424, whose tone curves differ, so the grey stands between the two.
import math

import numpy as np

import airframe as A
import drawing
import exterior
import fittings
import gear

GREY = (0.232, 0.247, 0.268)
WHITE, RED, GREEN = (0.76, 0.75, 0.71), (0.60, 0.058, 0.042), (0.030, 0.052, 0.052)
BLACK, YELLOW, PALE, TAN, SIGN = (0.022, 0.022, 0.024), (0.66, 0.42, 0.085), (0.42, 0.43, 0.45), (0.385, 0.325, 0.275), (0.045, 0.045, 0.048)
LINE = (0.045, 0.046, 0.050)
BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
# by finish: linear colour (a fourth is the opacity of glass), and roughness with metalness
COLOURS = {
	"paint": GREY, "radome": (0.196, 0.203, 0.210), "glass": (0.46, 0.40, 0.32, 0.30), "nozzle": (0.040, 0.040, 0.043), "metal": (0.36, 0.33, 0.29), "aerial": (0.034, 0.032, 0.032),
	"duct": (0.20, 0.21, 0.225), "dark": (0.012, 0.012, 0.013), "gap": (0.055, 0.057, 0.062), "groove": (0.130, 0.138, 0.150), "strip": (0.62, 0.52, 0.20), "gear": (0.46, 0.48, 0.49),
	"steel": (0.42, 0.42, 0.42), "oleo": (0.62, 0.62, 0.62), "tyre": (0.018, 0.018, 0.019), "bay": (0.46, 0.47, 0.44), "cockpit": (0.035, 0.036, 0.039), "liner": (0.052, 0.047, 0.042),
	"petal": (0.036, 0.035, 0.035), "linkage": (0.100, 0.090, 0.078), "holder": (0.115, 0.092, 0.070), "rail": (0.41, 0.34, 0.23), "lamp": (0.80, 0.80, 0.76), "lamp_glass": (0.72, 0.75, 0.76, 0.24), "lens": (0.37, 0.40, 0.43), "cable": (0.016, 0.016, 0.017),
	"pipe": (0.155, 0.155, 0.095), "wheel": (0.36, 0.37, 0.38), "hub": (0.46, 0.47, 0.48), "sensor": (0.016, 0.026, 0.024), "red": (0.46, 0.022, 0.020), "green": (0.025, 0.27, 0.085), "blue": (0.055, 0.190, 0.400),
	"black": (0.024, 0.025, 0.027), "cloth": (0.040, 0.040, 0.043), "webbing": (0.085, 0.078, 0.062), "label": (0.50, 0.030, 0.022), "cover": (0.050, 0.043, 0.038), "mirror": (0.62, 0.64, 0.66),
	"suit": (0.092, 0.104, 0.058), "vest": (0.052, 0.060, 0.036), "glove": (0.080, 0.086, 0.055), "helmet": (0.40, 0.405, 0.395), "visor": (0.012, 0.013, 0.015), "mask": (0.060, 0.066, 0.062),
	"stain": (0.135, 0.132, 0.124), "primer": (0.40, 0.37, 0.31), "brass": (0.50, 0.38, 0.17), "verdant": (0.060, 0.230, 0.110),
}
SURFACES = {
	"paint": (0.62, 0), "radome": (0.66, 0), "glass": (0.06, 0), "nozzle": (0.52, 0.45), "metal": (0.44, 0.55), "aerial": (0.55, 0), "duct": (0.50, 0), "dark": (0.80, 0), "gap": (0.75, 0), "groove": (0.62, 0),
	"strip": (0.35, 0), "gear": (0.42, 0.12), "steel": (0.36, 0.7), "oleo": (0.16, 0.85), "tyre": (0.88, 0), "bay": (0.60, 0), "cockpit": (0.75, 0), "liner": (0.62, 0.35), "petal": (0.52, 0.5),
	"linkage": (0.50, 0.55), "holder": (0.60, 0.35), "rail": (0.48, 0.45), "lamp": (0.12, 0), "lamp_glass": (0.05, 0), "lens": (0.12, 0), "cable": (0.60, 0), "pipe": (0.45, 0.1), "wheel": (0.45, 0.3), "hub": (0.42, 0.3), "sensor": (0.10, 0), "red": (0.14, 0), "green": (0.14, 0), "blue": (0.36, 0),
	"black": (0.50, 0.05), "cloth": (0.92, 0), "webbing": (0.85, 0), "label": (0.55, 0), "cover": (0.88, 0), "mirror": (0.05, 0.95),
	"suit": (0.92, 0), "vest": (0.88, 0), "glove": (0.80, 0), "helmet": (0.32, 0), "visor": (0.07, 0), "mask": (0.70, 0),
	"stain": (0.52, 0.15), "primer": (0.60, 0), "brass": (0.36, 0.7), "verdant": (0.5, 0),
}
FLAT = ("glass", "lamp", "lamp_glass", "lens", "red", "green")     # materials of their own, a plain colour each
DUSTY = ("tyre", "bay", "wheel", "hub", "gear")

AXIS, RADIUS = A.curved(A.SHAPE["nozzle"]["axis"]), A.curved(A.SHAPE["nozzle"]["radius"])     # the engines' middles and their nozzles

# --- the charts ----------------------------------------------------------------
RINGS = {"spine": (lambda s: A.spine(s, 80), 4800, 14460), "fore": (A.fore, 1480, 6040), "up": (lambda s: A.aft(s)[0], 5200, 13620), "low": (lambda s: A.aft(s)[1], 5200, 13620)}
DEEP = {"spine": 760, "fore": 2100, "up": 1520, "low": 1760}


class Unrolled:
	# A stretch of skin unrolled as chart.py does it: how far along its section each place lies
	def __init__(self, name, step=10.0):
		make, self.first, self.last = RINGS[name]
		self.step, self.s = step, np.arange(self.first, self.last + step, step)
		ring = make(self.s)
		self.at = ring[:, :, 1:].astype(np.float32)
		self.v = np.concatenate([np.zeros((len(self.s), 1)), np.cumsum(np.linalg.norm(np.diff(ring, axis=1), axis=2), axis=1)], 1).astype(np.float32)

	def find(self, p):
		# (how far along, how far off it) for places (s, y, z); a station past its ends is far off
		out, far = np.zeros(len(p), np.float32), np.full(len(p), 1e6, np.float32)
		inside = np.flatnonzero((p[:, 0] >= self.first) & (p[:, 0] <= self.last))
		m = self.at.shape[1]
		for a in range(0, len(inside), 1 << 18):
			k = inside[a : a + (1 << 18)]
			q = np.stack([np.abs(p[k, 1]), p[k, 2]], -1).astype(np.float32)
			i = np.rint((p[k, 0] - self.first) / self.step).astype(np.int32)
			coarse = self.at[:, ::4]
			d = ((coarse[i] - q[:, None]) ** 2).sum(-1)
			near = np.minimum(d.argmin(1) * 4, m - 1)
			best, along = np.full(len(k), 1e12, np.float32), np.zeros(len(k), np.float32)
			for o in range(-5, 5):
				j = np.clip(near + o, 0, m - 2)
				u, w = self.at[i, j], self.at[i, j + 1]
				way = w - u
				t = np.clip(((q - u) * way).sum(-1) / np.maximum((way * way).sum(-1), 1e-9), 0, 1)
				gap = ((u + way * t[:, None] - q) ** 2).sum(-1)
				take = gap < best
				best[take] = gap[take]
				along[take] = (self.v[i, j] + (self.v[i, j + 1] - self.v[i, j]) * t)[take]
			out[k], far[k] = along, np.sqrt(best)
		return out, far


def writing(c, words, u, v, height, colour, font=BOLD, alpha=0.9, mirrored=False, upward=False, narrow=1.0, turn=0.0):
	# A line of lettering about its middle: mirrored where the chart is seen from behind, upward where it grows up the page
	picture, scale = drawing.lettering(words, height, font)
	wide, high = picture.width * scale * narrow, picture.height * scale
	mask = picture.resize((max(int(wide / c.mm), 1), max(int(high / c.mm), 1)), drawing.Image.LANCZOS)
	if turn:
		mask = mask.rotate(turn, drawing.Image.BICUBIC, expand=True)
	for flip, way in ((mirrored, drawing.Image.FLIP_LEFT_RIGHT), (upward, drawing.Image.FLIP_TOP_BOTTOM)):
		if flip:
			mask = mask.transpose(way)
	mask = mask.point(lambda x: int(x * alpha))
	c.image.paste(c.bytes(colour), (int((u - c.u0) / c.mm - mask.width / 2), int((v - c.v0) / c.mm - mask.height / 2)), mask)


def seam(c, points, width=4.2, alpha=0.72, closed=False, rivets=0.0, side=1, pitch=46.0):
	# A panel's edge, with a row of fasteners `rivets` to one side of it
	c.line(points, width, LINE, alpha, closed=closed)
	c.line(points, width * 4, LINE, 0.10, closed=closed)     # the grime along it
	if rivets:
		studs(c, points, rivets * side, pitch, closed)


def studs(c, points, off=0.0, pitch=46.0, closed=False, radius=3.4, colour=LINE, alpha=0.42):
	# Fasteners in a row, `off` to the side of a line
	p = np.asarray(points, float)
	if closed:
		p = np.vstack([p, p[:1]])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	n = max(int(along[-1] / pitch), 1)
	for d in (np.arange(n) + 0.5) * along[-1] / n:
		i = min(np.searchsorted(along, d, side="right") - 1, len(p) - 2)
		way = (p[i + 1] - p[i]) / max(along[i + 1] - along[i], 1e-9)
		at = p[i] + way * (d - along[i]) + np.array([-way[1], way[0]]) * off
		c.fill([drawing.ellipse(*at, radius, count=10)], colour, alpha)


def strip(c, where):
	# A formation light's frame, ten bolts a side round it (ex-FR118GLc, ex-FR24a, ex-IN028a)
	long, wide, radius = fittings.A.FACTS["layout"]["strips"]["frame"]
	seam(c, fittings.strip_line(where, long, wide, radius), 3.4, 0.65, closed=True)
	studs(c, fittings.strip_line(where, long - 20, wide - 17, radius - 8), 0, 33, closed=True)


def roundel(c, u, v, radius, wide=1.0):
	for share, colour in ((1.0, RED), (0.692, WHITE), (0.318, GREEN)):
		c.fill([drawing.ellipse(u, v, radius * share * wide, radius * share, 96)], colour, rough=0.5)


def oval(u0, u1, v0, v1):
	return drawing.box(u0, u1, v0, v1, min(u1 - u0, v1 - v0) * 0.46)


def warning(c, corners, inner):
	# The seat's and the hook's red triangles, white edged
	c.fill([corners], WHITE, 0.92)
	c.fill([inner], (0.33, 0.022, 0.026), 0.95)


def carried(outline, name, step=30.0):
	# A door's outline in plan laid on an unrolled stretch: its corners joined there
	skin = Unrolled(name)
	q = np.asarray(outline, float)
	line = np.vstack([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / step)), endpoint=False)[:, None] for a, b in zip(q, np.roll(q, -1, 0))])
	out = []
	for s, y in line:
		i = int(np.clip(round((s - skin.first) / skin.step), 0, len(skin.s) - 1))
		ring, v = skin.at[i], skin.v[i]
		low = np.arange(len(v)) >= int(np.argmax(ring[:, 0]))     # below the widest place, where y falls to the middle
		out.append((s, float(np.interp(-abs(y), -ring[low, 0], v[low]))))
	return np.array(out)


# White spots over the skin, each about 20 mm: (s, v) read off the unrolled photos
SPOTS = {
	"up": [(5753, 222), (6085, 354), (6967, 505), (7747, 417), (7972, 582), (8269, 555), (9016, 849), (7945, 1077), (7291, 1162), (6720, 1220), (7678, 52), (7926, 135), (9038, 157), (9340, 198), (9686, 258), (9470, 472), (9200, 1000), (8805, 1302), (10107, 247), (10599, 244), (10585, 648), (12187, 497), (9967, 992), (12203, 1033), (12530, 1030)],
	"fore": [(3311, 158), (2536, 638), (3358, 641), (2471, 893), (4304, 688), (4519, 966), (4960, 998), (5123, 998), (5354, 801), (5845, 906)],
	"low": [(5726, 188), (6140, 208), (6908, 137), (7576, 100), (6419, 449), (7029, 434), (9960, 340), (9960, 500), (9512, 1504), (9360, 1620), (9972, 1580), (10668, 1500), (7588, 1632), (7480, 1508), (6168, 1560)],
	"spine": [(6575, 460), (7630, 268), (9430, 320)],
	"fin": [(12598, 1958), (13053, 2307), (13336, 2137), (11389, 1140), (13945, 2985), (14590, 3205)],
}


def fore(side):
	c = drawing.Chart(1480, 6040, 0, 2100, 1.0, GREY, 0.62)
	seam(c, [(1496, 0), (1500, 262), (1538, 750), (1540, 2100)], 5.5, 0.55)
	seam(c, [(2050, 262), (2090, 760), (2129, 1260), (2136, 1500)], rivets=16)
	sill = [(2418, 257), (2490, 215), (2575, 184), (2838, 158), (3363, 138), *((s, float(exterior.HEM(s))) for s in range(3500, 5201, 100))]
	seam(c, sill, 4.6)
	studs(c, sill, 30, 60)
	seam(c, [(3311, 262), (3312, 520), (3306, 900)], 3.2, 0.4, rivets=14)
	seam(c, [(3679, 150), (3672, 380), (3652, 630), (3640, 980)], 3.4, 0.45, rivets=14)
	seam(c, [(3744, 131), (3722, 60), (3705, 0)], 4.5)
	seam(c, [(4348, 341), (4344, 560), (4335, 760), (4320, 1300)], 3.4, 0.45, rivets=14)
	seam(c, [(4873, 110), (4855, 525), (4808, 1103), (4790, 1500)], 3.8, 0.55, rivets=14)
	seam(c, drawing.box(3700, 3810, 170, 255, 14), 3.0, 0.5, closed=True)
	seam(c, drawing.box(2190, 2290, 330, 460, 12), 3.0, 0.45, closed=True)
	studs(c, [(3390, 300), (4320, 350), (4860, 470)], 0, 48)
	studs(c, [(2150, 300), (2240, 1200)], 0, 60, alpha=0.3)
	for outline in (gear.NOSE_DOOR, gear.NOSE_SIDE):
		half = [(s, max(y, 0)) for s, y in outline] if outline is gear.NOSE_DOOR else outline
		q = carried(half, "fore")
		seam(c, q, 6.0, 0.8, closed=True)
	seam(c, [(1802, 56), (1802, 177), (1820, 233), (1900, 245), (1960, 255), (2059, 270), (2066, 243), (2071, 200), (2077, 155), (2081, 112), (2084, 61), (2086, 0)])     # the panel the camera and the infrared ball stand on (ex-FR627, ex-FR118IS, ex-FR118GLc, ex-FR24a)
	seam(c, [(1729, 56), (2083, 52)], 3.4, 0.6)     # its joint between the two
	frame = drawing.box(3350, 3472, 430, 528, 24)     # the side window's frame, and the light strip's
	c.fill([frame], PALE, 0.55)
	c.line(frame, 5, LINE, 0.7, closed=True)
	c.line(drawing.box(3363, 3431, 446, 506, 4), 5, PALE, 0.9, closed=True)
	strip(c, "fore")
	seam(c, [(2590, 1072), (2866, 1060), (2872, 1178), (2596, 1176)], 3.2, 0.45, closed=True)
	if side > 0:     # the door and the plate under the light strip (ex-FR4FLb, ex-INcockpit)
		seam(c, [(2539, 868), (2539, 768), (2546, 746), (2562, 730), (2758, 697), (2772, 706), (2776, 726), (2769, 846), (2756, 858), (2560, 880)], 3.4, 0.55, closed=True)
		c.line([(2562, 726), (2756, 694)], 7, BLACK, 0.75)
		seam(c, [(2990, 918), (3050, 916), (3068, 934), (3064, 972), (3032, 1018), (2992, 992), (2984, 960)], 3.0, 0.4, closed=True)
	else:     # the plate under the probe's place, and the handle (ex-FR30GE, ex-FR118GLc)
		seam(c, drawing.box(2436, 2620, 284, 684, 16), 3.0, 0.4, closed=True)
		seam(c, drawing.box(3104, 3208, 838, 908, 8), 3.0, 0.45, closed=True)
	seam(c, [(4889, 650), (4896, 640), (5226, 632), (5226, 796), (4897, 790), (4889, 780)], 3.0, 0.45, closed=True)     # round the black aerial
	seam(c, drawing.box(5102, 5196, 886, 976, 14), 3.0, 0.45, closed=True)
	seam(c, [(5030, 806), (5022, 1110)], 3.2, 0.4)
	studs(c, [(4862, 806), (5020, 814), (5252, 790), (5640, 778), (5820, 782)], 0, 44)
	for a, b, d, e in ((2148, 2162, 310, 407), (3113, 3124, 846, 919), (3940, 3951, 656, 788), (4224, 4235, 761, 853)):
		c.fill([drawing.box(a, b, d, e, 4)], SIGN, 0.85)
	for u, v, r in ((3962, 244, 14), (4261, 231, 16), (4401, 730, 12), (4553, 709, 15), (2640, 1115, 9), (2690, 1112, 9)):
		c.fill([drawing.ellipse(u, v, r)], SIGN, 0.8)
	warning(c, [(3896, 441), (4135, 473), (4020, 714)], [(3946, 478), (4085, 495), (4020, 628)])
	over = lambda words, u, v, way, height, colour, alpha: writing(c, words, u, v, height, colour, mirrored=side > 0, alpha=alpha, turn=math.degrees(math.atan2(-way[1], -side * way[0])))
	level = np.array([239, 32]) * -side
	over("DANGER", 4015, 473, level, 17, PALE, 0.8)
	over("DANGER", *((3970, 566) if side < 0 else (4066, 578)), (124, 273) if side < 0 else (-115, 241), 17, PALE, 0.8)
	over("DANGER", *((4066, 578) if side < 0 else (3970, 566)), (115, -241) if side < 0 else (-124, -273), 17, PALE, 0.8)
	over("EJECTION", 4015, 506, level, 15, WHITE, 0.9)
	over("SEATS", 4017, 530, level, 15, WHITE, 0.9)
	for q, share in (([(4369, 185), (4805, 178), (4813, 368), (4600, 330), (4369, 290)], 0.10), ([(4892, 445), (5215, 433), (5215, 570), (4892, 578)], 0.09), ([(2195, 657), (2365, 690), (2365, 830), (2200, 770)], 0.12)):
		c.fill([q], PALE, share * 2)     # where the skin is rubbed pale
	dots(c, "fore")
	return c


def upper():
	c = drawing.Chart(5200, 13620, 0, 1520, 1.0, GREY, 0.62)
	hem = [(s, float(exterior.HEM(s))) for s in range(5200, 5941, 50)]
	seam(c, hem, 4.6)
	studs(c, hem, 30, 60)
	join = [(5900, 1250), (6400, 1232), (6676, 1214), (7225, 1187), (7505, 1170), (7857, 1096), (8214, 1055), (8846, 1022), (9340, 1008), (9945, 1005), (10242, 1003), (10654, 956), (11038, 934), (11478, 950)] + [(s, exterior.seam(s)) for s in (11620, 11787, 11944, 12100, 12300, 12500, 12640, 12838)]     # the last of it the dispensers' seam
	seam(c, join, 5.0, 0.75)
	studs(c, [q for q in join if q[0] < 11700], -16)
	for q in ([(7222, 1187), (7232, 1330), (7247, 1467)], [(8222, 1069), (8219, 1247), (8250, 1370), (8282, 1461)], [(9348, 1014), (9321, 1165), (9340, 1384)], [(10626, 970), (10629, 1244)], [(s, exterior.seam(s) + v) for s, v in ((11787, 0), (11800, 90), (11812, 228))], [(s, exterior.seam(s) + v) for s, v in ((12838, 0), (12846, 90), (12840, 252))]):
		seam(c, q, 4.2, 0.7)
	for q in ((7610, 7885, 245, 442), (8150, 8406, 404, 580), (8882, 9195, 733, 849), (9277, 9478, 830, 940), (9362, 9566, 327, 472), (9750, 9942, 816, 937)):
		seam(c, oval(*q), 3.4, 0.6, closed=True)
	seam(c, drawing.box(9838, 10159, 1052, 1258, 80), 5.0, 0.6, closed=True)
	for s in (6680, 7860, 8680, 9860, 10620, 11480, 12420, 13240):
		studs(c, [(s, 20), (s, 900)], 0, 52, alpha=0.24)
	studs(c, [(6700, 700), (8300, 620), (13500, 560)], 0, 58, alpha=0.20)
	studs(c, [(s, exterior.seam(s) - 14) for s in (11800, 12100, 12400, 12830)], 0, 40, alpha=0.4)
	warning(c, [(12169, 852), (12269, 857), (12221, 943)], [(12192, 865), (12246, 868), (12221, 918)])
	roundel(c, 6813, 917, 244)
	strip(c, "aft")
	for q in ([(5560, 330), (5900, 300), (5930, 420), (5600, 470)], [(5980, 330), (6300, 340), (6290, 440), (5990, 440)], [(5350, 520), (5900, 540), (5890, 610), (5370, 600)]):
		c.fill([q], PALE, 0.16)
	dots(c, "up")
	return c


def over_shoulder(points):
	# A line on the lower chart in two: aft of the shoulder's end that chart starts from another corner, so one line on the skin steps sideways there
	fore, aft = A.aft(np.array([A.SHOULDER, A.SHOULDER + 0.01]))[1][:, :, 1:]
	along = lambda ring: np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ring, axis=0), axis=1))])
	middle = len(fore) // 2
	near = np.linalg.norm(aft - fore[middle], axis=1).argmin()
	u, way = aft[near - 1], aft[near + 1] - aft[near - 1]
	step = along(aft)[near - 1] + (fore[middle] - u) @ way / np.linalg.norm(way) - along(fore)[middle]
	p = np.asarray(points, float)
	flat = p - np.where(p[:, :1] > A.SHOULDER, [[0, step]], [[0, 0]])
	k = int(np.searchsorted(p[:, 0], A.SHOULDER))
	a, b = flat[k - 1], flat[k]
	at = a + (b - a) * (A.SHOULDER - a[0]) / (b[0] - a[0])
	return np.vstack([p[:k], at]), np.vstack([at + [0, step], p[k:]])


def lower(side):
	c = drawing.Chart(5200, 13620, 0, 1760, 1.0, GREY, 0.62)
	if side > 0:     # round the gun (ex-INcockpit, ex-FR130, ex-FR4FLb)
		edge = [(5876, 38), (6011, 52), (6187, 77), (6332, 106), (6577, 150), (6776, 181), (6900, 197), (7015, 209), (7138, 207)]
		seam(c, [(6325, 257), (6151, 229), (6004, 201), (5863, 167), (5760, 131), (5743, 116), (5742, 52), (5762, 37)] + edge, 3.8, 0.62)
		studs(c, [(6310, 243), (6151, 217), (6004, 188), (5870, 156), (5764, 122)], 0, 36)
		studs(c, [(5764, 48), (5876, 50), (6011, 64), (6187, 89), (6332, 118), (6577, 162), (6764, 192)], 0, 36)
		seam(c, [(7143, 201), (7200, 199), (7461, 198), (7620, 214), (7784, 249)], 3.6, 0.55)
		seam(c, [(5735, 120), (5735, 560)], 3.4, 0.5, rivets=14)
		seam(c, [(6325, 257), (6334, 338), (6342, 356), (6362, 366), (6512, 388), (6622, 400), (6764, 420), (6812, 424), (6824, 414), (6826, 396)], 3.4, 0.6, rivets=-13)
		seam(c, [(6776, 181), (6790, 206)], 3.4, 0.6)
		seam(c, [(6830, 224), (7060, 246), (7086, 256), (7096, 280), (7096, 450), (7086, 474), (7060, 482), (6868, 446), (6842, 424), (6828, 396)], 3.6, 0.6)
		c.line([(6882, 453), (7052, 484)], 8, BLACK, 0.8)
	else:
		seam(c, [(6450, 95), (6590, 118), (6780, 155), (6980, 178), (7138, 186)], 3.6, 0.5)
		seam(c, [(7142, 125), (7300, 143), (7671, 128), (8400, 120)], 3.6, 0.5)
	for outline in (     # the flank's doors, the same on both sides (ex-FR4FLb; ex-FR4IRa, ex-FR30SJ, ex-FR4GH)
		[(6534, 512), (6546, 496), (6572, 490), (6600, 492), (6855, 546), (6885, 560), (6900, 585), (6903, 636), (6886, 660), (6842, 668), (6623, 636), (6577, 610), (6540, 584), (6531, 560)],
		[(7016, 616), (7026, 598), (7048, 591), (7145, 594), (7184, 581), (7403, 587), (7430, 598), (7442, 623), (7442, 750), (7430, 768), (7405, 774), (7190, 768), (7145, 784), (7048, 780), (7020, 764), (7012, 740)],
		[(7205, 262), (7222, 243), (7250, 238), (7371, 240), (7395, 258), (7408, 285), (7424, 430), (7418, 455), (7396, 467), (7281, 469), (7252, 458), (7235, 436), (7203, 290)],
		[(7502, 270), (7526, 252), (7694, 275), (7726, 288), (7745, 307), (7775, 417), (7768, 444), (7739, 458), (7571, 458), (7532, 444), (7513, 417), (7496, 305)],
	):
		seam(c, outline, 3.6, 0.6, closed=True)
	c.line([(7571, 465), (7732, 462)], 6, BLACK, 0.7)
	seam(c, [(6472, 389), (6464, 600), (6457, 804)], 3.4, 0.5, rivets=13)
	for at, r in (((6985, 760), 21), ((7636, 700), 14)):
		c.fill([drawing.ellipse(*at, r)], BLACK, 0.9)
	c.fill([drawing.ellipse(6985, 760, 12)], PALE, 0.9)
	seam(c, [(6488, 14), (6454, 112)], 3.4, 0.55, rivets=12)
	for a, b in (((6588, 58), (6568, 122)), ((6836, 86), (6817, 157))):     # drains under the strake
		c.line([a, b], 8, BLACK, 0.85)
	for s in (() if side > 0 else (5963,)) + (7480, 8820, 9660, 10570, 11700, 12770):
		for line in ([[(s, 20), (s + 4, 560)], [(s + 4, 1420), (s, 1740)]] if 7490 < s < 9570 else [[(s, 20), (s + 6, 800), (s, 1740)]]):     # not over the wheels' doors
			seam(c, line, 3.6, 0.42 if s < 10000 else 0.6, rivets=14)
	for part in over_shoulder([(10270, 480), (10950, 440), (11600, 360), (12800, 300), (13620, 290)]):
		seam(c, part, 4.6, 0.7, rivets=16)
	for part in over_shoulder([(10270, 240), (10270, 480), (10278, 940), (11700, 942), (13620, 930)]):
		seam(c, part, 4.2, 0.6, rivets=16)
	for part in over_shoulder([(10300, 1240), (13500, 1130)]):
		studs(c, part, 0, 52, alpha=0.3)
	seam(c, drawing.box(9870, 10060, 120, 320, 10), 3.2, 0.5, closed=True)
	for outline in (gear.BODY_DOOR, gear.LEG_DOOR):
		seam(c, carried(outline, "low"), 6.0, 0.8, closed=True)
	dots(c, "low")
	return c


def spine(side):
	c = drawing.Chart(4800, 14460, 0, 760, 1.0, GREY, 0.62)
	c.fill([[(11092, 170), (11200, 160), (11530, 170), (12420, 182), (12436, 300), (12432, 402), (11100, 410)]], TAN, rough=0.42)
	for q in ([(11534, 168), (11538, 405)], [(11748, 172), (11752, 404)], [(12418, 182), (12436, 300), (12432, 402)], [(11092, 170), (11100, 410)]):
		seam(c, q, 4.0, 0.6)
	c.line(drawing.ellipse(12092, 308, 23), 5, BLACK, 0.7, closed=True)
	c.line(drawing.ellipse(12720, 312, 54), 9, PALE, 0.75, closed=True)
	seam(c, [(13226, 60), (13232, 112), (13270, 350), (13250, 420), (13236, 470)], 6.0, 0.8)
	seam(c, [(14162, 0), (14160, 480)], 4.0, 0.6, rivets=16)
	for v in (226, 238, 250):     # a worn placard
		c.line([(14040, v), (14092, v)], 4, (0.12, 0.095, 0.06), 0.55)
	seam(c, [(6045, 0), (6050, 300), (6046, 545), (6040, 760)], 8.0, 0.8)
	seam(c, [(6130, 40), (6128, 325), (6150, 460), (6225, 478), (6500, 442), (6700, 412), (6780, 395)], 3.4, 0.55)
	seam(c, [(6300, 520), (7000, 470), (7500, 425), (8000, 412), (8625, 425), (9300, 432), (9640, 425), (10260, 424), (11092, 428)], 4.2, 0.7)
	for q in ([(7850, 416), (7880, 370)], [(8636, 422), (8670, 375)], [(9540, 425), (9566, 392)], [(10250, 424), (10276, 400)]):
		seam(c, q, 4.0, 0.7)
	studs(c, [(6525, 378), (6900, 366), (7500, 352), (8200, 345), (9300, 368), (9560, 372)], 0, 55, radius=5.5, alpha=0.6)
	for s in (6742, 6782, 7870, 7907, 8662, 8700):
		studs(c, [(s, 15), (s, 350)], 0, 42, radius=4.6, alpha=0.5)
	seam(c, [(9634, 0), (9640, 180), (9660, 192), (10250, 192)], 3.6, 0.55)
	seam(c, [(10252, 0), (10250, 192), (10256, 425)], 3.8, 0.6)
	studs(c, [(9680, 205), (10240, 205)], 0, 50)
	studs(c, [(6150, 60), (6146, 330), (6165, 446)], 14, 46)
	for s, share in ((6060, 1), (13000, 1)):
		studs(c, [(s + 8, 20), (s + 8, 700 if s < 7000 else 400)], 0, 50, alpha=0.4)
	# the canopy's marks: the rescue arrow along its foot, the handle's hatched ring, the placard under it (ex-IN028a, both sides alike)
	a, b = np.array([5392.0, 650.0]), np.array([5768.0, 584.0])
	along = (b - a) / np.linalg.norm(b - a)
	over = np.array([-along[1], along[0]])
	q = lambda d, h: a + along * d + over * h
	long = np.linalg.norm(b - a)
	c.fill([[q(0, -25), q(long - 72, -25), q(long - 72, -40), q(long, 0), q(long - 72, 40), q(long - 72, 25), q(0, 25)]], YELLOW, 0.95)
	writing(c, "RESCUE", *(a + along * 152), 33, BLACK, mirrored=side > 0, turn=math.degrees(math.atan2(-along[1], along[0])) * (1 if side < 0 else -1), narrow=1.0)
	ring = [(5872, 440), (5880, 366), (5930, 338), (5982, 360), (5990, 430), (5956, 486), (5904, 484)]
	inner = [(5930 + (u - 5930) * 0.52, 412 + (v - 412) * 0.52) for u, v in ring]
	c.fill([ring, inner], YELLOW, 0.95)
	for t in np.linspace(0, 2 * np.pi, 15)[:-1]:
		c.line([(5930 + 30 * np.cos(t), 412 + 34 * np.sin(t)), (5930 + 76 * np.cos(t + 0.35), 412 + 84 * np.sin(t + 0.35))], 9, SIGN, 0.95)
	c.line(ring, 4, SIGN, 0.9, closed=True)
	c.fill([[(5802, 520), (6022, 500), (6026, 578), (5806, 606)]], SIGN, 0.95)
	for i, (words, share) in enumerate((("TO FREE PILOT", 0.8), ("1 JETTISON CANOPY", 1), ("2 RELEASE BELTS", 0.9), ("3 PULL PILOT OUT", 0.95))):
		writing(c, words, 5912, 530 + i * 18.5, 10.5, YELLOW, mirrored=side > 0, turn=6.0 if side < 0 else -6.0)
	dots(c, "spine")
	return c


GLYPHS = {     # BS 028's own narrow letters as strokes, a unit high (ex-IN028a)
	"B": [[(0, 0), (0, 1)], [(0, 1), (0.30, 1), (0.42, 0.95), (0.47, 0.84), (0.46, 0.66), (0.40, 0.56), (0.28, 0.52), (0, 0.52)], [(0.28, 0.52), (0.44, 0.46), (0.51, 0.34), (0.50, 0.14), (0.42, 0.04), (0.30, 0), (0, 0)]],
	"S": [[(0.48, 0.80), (0.45, 0.92), (0.36, 0.99), (0.24, 1.0), (0.10, 0.96), (0.03, 0.84), (0.03, 0.70), (0.10, 0.58), (0.38, 0.44), (0.47, 0.32), (0.48, 0.17), (0.40, 0.04), (0.26, 0), (0.12, 0.02), (0.03, 0.10), (0, 0.22)]],
	"0": [[(0.25, 0), (0.11, 0.05), (0.02, 0.20), (0, 0.50), (0.02, 0.80), (0.11, 0.95), (0.25, 1), (0.39, 0.95), (0.48, 0.80), (0.50, 0.50), (0.48, 0.20), (0.39, 0.05), (0.25, 0)]],
	"2": [[(0.02, 0.74), (0.04, 0.88), (0.13, 0.98), (0.26, 1), (0.40, 0.95), (0.47, 0.82), (0.45, 0.66), (0.34, 0.46), (0, 0), (0.50, 0)]],
	"8": [[(0.25, 0.53), (0.11, 0.58), (0.05, 0.68), (0.05, 0.84), (0.12, 0.96), (0.25, 1), (0.38, 0.96), (0.45, 0.84), (0.45, 0.68), (0.39, 0.58), (0.25, 0.53), (0.09, 0.47), (0.01, 0.34), (0.01, 0.17), (0.09, 0.04), (0.25, 0), (0.41, 0.04), (0.49, 0.17), (0.49, 0.34), (0.41, 0.47), (0.25, 0.53)]],
}


def fin(side):
	c = drawing.Chart(10350, 15150, 650, 3420, 1.0, GREY, 0.62)
	seam(c, [(11073, 860), (11080, 1000), (11092, 1210)], 4.4, 0.7, rivets=14)
	seam(c, [(11447, 855), (11462, 1050), (11490, 1420)], 4.6, 0.75, rivets=14)
	edge = [(11471, 1112), (12598, 1950), (13806, 2843)]
	seam(c, edge, 3.8, 0.62, rivets=13)
	strip(c, "fin")
	studs(c, edge, -13, 46)
	seam(c, [(12729, 2040), (12644, 2186)], 3.8, 0.6)
	seam(c, [(12433, 1854), (12356, 1991)], 3.8, 0.6)
	seam(c, [(13520, 2855), (15020, 2868)], 5.0, 0.75, rivets=14, side=-1)
	c.line([(13586, 851), (14150, 1860), (14700, 2850)], 3.0, LINE, 0.28)
	studs(c, [(13250, 870), (14420, 2820)], 34, 60, alpha=0.22)
	for q in ([(11900, 900), (13350, 2520)], [(12500, 880), (13900, 2820)]):
		studs(c, q, 0, 64, alpha=0.15)
	for u, v in ((13648, 1778), (14215, 2738)):     # the rudder's hinge fittings
		c.line(drawing.ellipse(u, v, 24), 3.5, LINE, 0.6, closed=True)
		c.fill([drawing.ellipse(u, v, 9)], LINE, 0.6)
	flag = lambda a, b, colour: c.fill([[(a, 1660), (b, 1657), (b + 6, 1976), (a + 6, 1979)]], colour, rough=0.5)
	for a, b, colour in ((12949, 13102, GREEN), (13102, 13206, WHITE), (13206, 13352, RED)):
		flag(a, b, colour)
	high, x = 150.0, 13319.0
	words = "BS 028" if side < 0 else "820 SB"     # read forward from the tail on the starboard side
	for k, letter in enumerate(words):
		if letter == " ":
			x += 62
			continue
		for line in GLYPHS[letter]:
			p = np.array(line)
			u = p[:, 0] if side < 0 else 0.5 - p[:, 0]
			c.line(np.stack([x + u * high, 2269 + p[:, 1] * high], -1), 19, BLACK, 0.95)
			for end in p[[0, -1]]:
				uu = end[0] if side < 0 else 0.5 - end[0]
				c.fill([drawing.ellipse(x + uu * high, 2269 + end[1] * high, 9.5, count=16)], BLACK, 0.95)
		x += high * 0.5 + 34
	writing(c, "RAFALE", 14644, 2733, 60, (0.52, 0.53, 0.55), mirrored=side > 0, upward=True, narrow=0.92, alpha=0.9)
	# the box across its top
	for s in (13700, 14330, 14676, 14720, 15010):
		studs(c, [(s, 2885), (s, 3130)], 0, 42, alpha=0.45)
	seam(c, drawing.box(14460, 14588, 2956, 3117, 6), 3.0, 0.5, closed=True)     # the plate its dome stands on
	c.fill([[(14728, 3100), (14726, 3134), (14778, 3135), (14778, 3151), (15019, 3155), (15019, 3107)]], (0.105, 0.110, 0.118), 0.85)     # the louvres near its top, and the strap behind them (ex-IN8468424)
	for k in range(7):
		c.line([(14732, 3105 + 7 * k), (15016, 3111 + 7 * k)] if k < 4 else [(14782, 3106 + 7 * k), (15016, 3111 + 7 * k)], 2.4, GREY, 0.75)
	c.fill([[(15037, 3108), (15037, 3166), (15060, 3167), (15060, 3108)]], (0.105, 0.110, 0.118), 0.8)
	studs(c, [(13720, 2880), (15000, 2885)], 0, 44, alpha=0.4)
	dots(c, "fin")
	return c


def wing(top):
	c = drawing.Chart(6950, 12850, 1450, 5250, 1.0, GREY, 0.62)
	if top:
		root = [(7217, 1645), (7724, 1652), (8412, 1681), (8811, 1677), (9246, 1652), (9897, 1630), (10622, 1630), (11129, 1630), (11491, 1609), (11835, 1592)]
		seam(c, root, 5.0, 0.8, rivets=17)
		seam(c, [(7232, 1500), (7240, 1560), (7247, 1619), (7250, 1645)], 4.2, 0.7)     # the body's line over the wing's nose
		studs(c, root, -17, 46)
		roundel(c, 11357, 4406, 226)
		for u, v in ((9499, 1808), (9669, 2350), (9492, 2160)):
			c.line(drawing.ellipse(u, v, 30, 17), 3, LINE, 0.5, closed=True)
		spots = [(9093, 2485), (9637, 2750), (10622, 2875), (10180, 3354), (10586, 3818), (11147, 3873), (11230, 3293), (11552, 2786)]
		c.fill([drawing.ellipse(11038, 4825, 46, 24)], SIGN, 0.8)
	else:
		for u, v, a, b in ((8420, 2062, 14, 14), (8836, 2064, 45, 55), (9100, 2060, 26, 42), (10725, 2062, 17, 17), (11752, 2060, 20, 20), (9832, 3072, 20, 20), (9832, 3154, 15, 15), (9832, 3232, 20, 20), (10170, 3152, 42, 55), (11036, 3152, 14, 14), (11182, 3152, 24, 36), (10292, 3552, 20, 24), (10800, 3548, 32, 36), (10800, 4008, 22, 22), (10800, 4152, 20, 20)):
			c.fill([drawing.box(u - a, u + a, v - b, v + b, min(a, b) * (0.25 if a > 40 else 0.95))], (0.50, 0.50, 0.47), 0.9, rough=0.4)
			c.line(drawing.box(u - a - 4, u + a + 4, v - b - 4, v + b + 4, 8), 3, LINE, 0.55, closed=True)
		for v in (1836, 2462, 3010, 4262, 4792):
			c.fill([drawing.ellipse(11748, v, 22, 13)], SIGN, 0.7)
		seam(c, oval(9270, 9520, 1980, 2160), 3.2, 0.45, closed=True)
		roundel(c, 11357, 4406, 226)
		spots = [(8300, 2560), (9500, 2700), (10500, 2460), (11300, 3000)]
	aft = [(8213, 2188), (8739, 2659), (9173, 3057), (9372, 3239), (10006, 3818), (10622, 4398), (10912, 4651)]
	studs(c, aft, 26, 44, alpha=0.34)
	for y in (2200, 2720, 3340, 3980, 4600):     # the ribs' and spars' fasteners, faint under the paint
		a = float(A.LEADING(np.array(y))[0]) + 480
		studs(c, [(a, y), (11700, y)], 0, 56, alpha=0.17)
	for share in (0.25, 0.5, 0.75):
		studs(c, [(float(A.LEADING(np.array(1700.0))[0]) + 480 + share * (11700 - float(A.LEADING(np.array(1700.0))[0]) - 480), 1700), (float(A.LEADING(np.array(4700.0))[0]) + 400 + share * (11700 - float(A.LEADING(np.array(4700.0))[0]) - 400), 4700)], 0, 56, alpha=0.14)
	studs(c, [(11760, 1650), (11770, 4860)], 0, 44, alpha=0.4)
	studs(c, [(11900, 1700), (11905, 4820)], 0, 52, alpha=0.28)
	for v in ((2040, 2690), (2760, 3560), (3900, 4820)):
		studs(c, [(12300, v[0]), (12250, v[1])], 0, 60, alpha=0.18)
	c.line([(11802, 1640), (11812, 2722), (11826, 4868)], 16 if top else 8, LINE, 0.72)     # the gap over the elevons' hinge
	for u, v in spots:
		c.fill([drawing.ellipse(u, v, 9)], WHITE, 0.8)
	return c


def dots(c, name):
	for u, v in SPOTS[name]:
		c.fill([drawing.ellipse(u, v, 10)], WHITE, 0.85)


# --- the whole ------------------------------------------------------------------
class Painter:
	# paint(): what blend.py's Dress asks: places in Blender's metres to colour and (roughness, metalness)
	def __init__(self, model):
		self.model = model     # build.py's Frame
		self.skins = {k: Unrolled(k) for k in RINGS}
		both = lambda make: {1: make(1), -1: make(-1)}
		one = lambda c: {1: c, -1: c}
		self.body = {"spine": both(spine), "fore": both(fore), "up": one(upper()), "low": both(lower)}
		self.fins, self.top, self.under = both(fin), wing(True), wing(False)

	def paint(self, where, finish, names, island, islands, texel, sheet):
		out, sheen = np.empty((len(where), 3), np.float32), np.empty((len(where), 2), np.float32)
		for a in range(0, len(where), 1 << 20):
			k = slice(a, a + (1 << 20))
			out[k], sheen[k] = self.piece(self.model.working(where[k]), finish[k], names, island[k], islands, texel)
		return out, sheen

	def piece(self, p, finish, names, island, islands, texel):
		colour = np.array([COLOURS[n][:3] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		painted = finish == names.index("paint")
		if painted.any():
			colour[painted], surface[painted, 0] = self.skin(p[painted], island[painted], islands, texel)
		if "nozzle" in names:
			self.dotted(p, colour, finish == names.index("nozzle"), texel)
		self.aboard(p, colour, finish, names, texel)
		return self.worn(p, colour, surface, finish, names)

	def aboard(self, p, colour, finish, names, texel):
		# The cockpit's painted details: the seat's DANGER label, the pilot's pouches, zip and folds, the cover's stitching
		at = lambda n: np.flatnonzero(finish == names.index(n)) if n in names else np.zeros(0, int)
		soft = lambda distance, half: np.clip((half - distance) / max(texel, 1.0) + 0.5, 0, 1)
		k = at("label")
		if len(k):     # its middle striped yellow and black, white words either side (ck-m194-Rafale-MB-mk-16f-seat_04)
			q = p[k][:, [0, 2]] - [4453, 1225]
			along, across = q @ [0.517, 0.856], q @ [0.856, -0.517]
			stripe = ((along * 0.72 + across * 0.72) % 17 < 8.5) & (np.abs(along) < 30)
			colour[k[np.abs(along) < 30]] = (0.012, 0.012, 0.012)
			colour[k[stripe]] = (0.62, 0.42, 0.03)
			words = (np.abs(np.abs(along) - 44) < 6) & (np.abs(across) < 15) & (drawing.noise(p[k], 5, 1) > 0.42)
			colour[k[words]] = (0.62, 0.60, 0.56)
		k = at("vest")
		if len(k):
			q = p[k]
			line = np.minimum(np.abs(q[:, 1]), 99)
			for y in (-88, 88):     # two pouches a side, their flaps' edges
				for z, deep in ((800, 52), (905, 38)):
					a, b = np.abs(q[:, 1] - y) - 44, np.abs(q[:, 2] - z) - deep
					line = np.minimum(line, np.abs(np.maximum(a, b)))
					line = np.where(np.abs(q[:, 1] - y) < 44, np.minimum(line, np.abs(q[:, 2] - z - deep * 0.45)), line)
			share = soft(line, 2.2) * (q[:, 0] < 3985)
			colour[k] *= (1 - 0.62 * share)[:, None]
		for n in ("suit", "vest", "glove"):     # folds and sun-worn cloth
			k = at(n)
			if len(k):
				fold = drawing.noise(p[k] * [1, 0.7, 1.5], 46, 3) - 0.5
				colour[k] *= (1 + 0.62 * fold)[:, None]
		k = at("cover")
		if len(k):
			q = p[k]
			rib = np.abs(q[:, 0:1] - np.array([4981, 5123, 5248, 5355, 5444, 5533, 5620, 5710]) + 13).min(1)
			colour[k] *= (1 - 0.5 * soft(rib, 1.6) + 0.24 * (drawing.noise(q, 90, 3) - 0.5))[:, None]

	def dotted(self, p, colour, k, texel):
		# The pale rivets round each outer petal: three rows along it, joined across both ends (ex-FR4GX, ex-IN8468424, ex-IN028a)
		k = np.flatnonzero(k & (p[:, 0] > 13660) & (p[:, 0] < 14010))
		if not len(k):
			return
		centre, size = AXIS(p[k, 0]), RADIUS(p[k, 0])
		y, z = np.abs(p[k, 1]) - centre[:, 0], p[k, 2] - centre[:, 1]
		reach = np.hypot(y, z)
		one = 2 * np.pi / exterior.PETALS
		turn = (np.arctan2(y, z) + one / 2) % one - one / 2
		across, along = turn * size, p[k, 0]
		rows = np.array([-84.0, 0.0, 84.0])
		row = np.abs(across[:, None] - rows).argmin(1)
		off = np.hypot(across - rows[row], (along - 13700 + 14) % 28 - 14)
		off[(along < 13690) | (along > 13985)] = 99
		front = np.hypot((across + 14) % 28 - 14, np.minimum(np.abs(along - 13696), np.abs(along - 13984)))
		front[np.abs(across) > 90] = 99
		share = np.clip((4.4 - np.minimum(off, front)) / max(texel, 1.0) + 0.5, 0, 1) * (reach > size - 26) * 0.62
		colour[k] = colour[k] * (1 - share[:, None]) + np.array([0.46, 0.45, 0.42]) * share[:, None]

	def carried(self, p, texel, big, slim, side):
		# What a tank's or pylon's grey wears: (how much darker, how much lighter) at places on it (ex-IN8468424, ex-FR30SJ)
		import carriage
		dark = np.zeros(len(p), np.float32)
		soft = lambda distance, half: np.clip((half - distance) / max(texel, 1.0) + 0.5, 0, 1).astype(np.float32)
		def on(k, distance, half, deep):
			dark[k] = np.maximum(dark[k], deep * soft(distance, half))
		def round_(u, v, r):
			return np.abs(np.hypot(u, v) - r)
		def pill(u, v, a, b, r):     # how far outside a rounded box
			return np.hypot(np.maximum(np.abs(u) - a + r, 0), np.maximum(np.abs(v) - b + r, 0)) + np.minimum(np.maximum(np.abs(u) - a, np.abs(v) - b) + r, 0) - r
		for tank, k, y, rings, ovals in ((carriage.BIG, big, carriage.INNER, ((6290, 0.12), (8575, 0.62), (9490, 0.25), (10340, 0.45), (10710, 0.30), (11660, 0.30)), (7190, 9760)), (carriage.SLIM, slim, 0.0, ((6300, 0.35), (7200, 0.30), (7750, 0.22), (8760, 0.35), (9570, 0.35), (9980, 0.30)), (7507, 8440))):
			if not len(k):
				continue
			radius, middle = carriage.shaped(tank)
			s, out = p[k, 0], p[k, 1] - (y * np.sign(p[k, 1]) if y else 0)
			up = p[k, 2] - middle(s)
			r = np.maximum(radius(s), 1)
			clock = np.arctan2(np.abs(out), -up)     # from the bottom, either side
			for at, deep in rings:
				on(k, np.abs(s - at), 2.0, deep)
			for at in ovals:     # an oval cover in its ring of screws
				u, v = s - at, (clock - np.pi / 2) * r
				rim = pill(u, v, 92, 66, 62)
				on(k, np.abs(rim), 1.8, 0.45)
				turn = np.arctan2(v, u) * 28 / (2 * np.pi)
				on(k, np.hypot(rim - 17, (turn - np.rint(turn)) * 2 * np.pi / 28 * np.hypot(u, v)), 3.4, 0.55)
				on(k, round_(u, v, 150), 2.2, 0.14)
			u, v = s - 7590, (clock - 1.33) * r     # the filler's cap
			if y:
				on(k, round_(u, v, 55), 4.0, 0.42)
				on(k, np.hypot(u, v), 16, 0.6)
				on(k, np.minimum(np.where(np.abs(u) < 80, np.abs(v), 99), np.where(np.abs(v) < 80, np.abs(u), 99)), 1.5, 0.3)
			else:     # the ring under the tail
				u, v = s - 9275, clock * r
				on(k, round_(u, v, 98), 8, 0.93)
				on(k, np.hypot(u, v), 60, 0.72)
				on(k, np.hypot(u, v), 22, 0.93)
			for at in ((8608, 10145) if y else (7085, 8660)):     # the dark pads a trolley's cradle bears on
				on(k, np.maximum(np.abs(s - at) - 26, (np.abs(clock - 0.67) - 0.31) * r), 0.0, 0.62)
			on(k, np.abs(clock - np.pi / 2) * r, 1.0, 0.10)     # the seam along each side
		for y, k, shift in ((carriage.INNER, side[0], 0.0), (0.0, side[1], carriage.LUGS["centre"][0] - carriage.LUGS["inner"][0])):
			if not len(k):
				continue
			s, z = p[k, 0] - shift, p[k, 2] - (0 if y else -370)
			on(k, np.abs(pill(s - 8350, z + 213, 224, 66, 52)), 1.6, 0.50)
			for at in (8190, 8318, 8461):
				on(k, pill(s - at, z + 240, 7, 25, 3), 1.0, 0.45)
			edge = np.interp(z, [-320, -250, -170, -98], [8590, 8580, 8540, 8455])
			on(k, np.where((z < -96), np.abs(s - edge), 99), 1.6, 0.40)
			for a, b, r, deep in ((8347, -102, 13, 0.55), (8570, -102, 17, 0.90), (8245, -126, 6, 0.6), (8170, -118, 5, 0.6), (8130, -80, 5, 0.5), (8640, -278, 6, 0.6), (9090, -230, 7, 0.6), (9205, -245, 6, 0.5), (8040, -296, 6, 0.6), (8250, -300, 6, 0.6)):
				on(k, np.hypot(s - a, z - b), r, deep)
			on(k, round_(s - 8084, z + 92, 22), 2.0, 0.4)
			on(k, pill(s - 9197, z + 198, 32, 7, 6), 0.0, 0.9)
			on(k, np.abs(s - 10240), 1.4, 0.3)
			rows = np.minimum(np.abs(z + 66), np.abs(z + 306))
			on(k, np.hypot(rows, (s / 74 - np.rint(s / 74)) * 74), 2.6, 0.4)
		return dark

	def skin(self, p, island, islands, texel):
		kind = np.array([1 if n.startswith(("fin", "rudder", "block")) else 2 if n.startswith(("wing", "slat", "elevon")) else 3 if n.startswith(("canard", "rail", "jack")) else 4 if n.startswith(("tank", "pylon", "launcher", "ejector")) else 0 for n in islands])[island]
		colour, rough = np.tile(np.array(GREY, np.float32), (len(p), 1)), np.full(len(p), SURFACES["paint"][0], np.float32)

		def lay(k, c, u, v):
			if len(k):
				inside = (u > c.u0 + 2) & (u < c.u0 + (c.width - 3) * c.mm) & (v > c.v0) & (v < c.v0 + (c.height - 3) * c.mm)
				colour[k[inside]], rough[k[inside]] = c.sample(u[inside], v[inside], texel)

		k = np.flatnonzero(kind == 1)
		for side in (1, -1):
			j = k[p[k, 1] * side > 0]
			lay(j, self.fins[side], p[j, 0], p[j, 2])
		k = np.flatnonzero(kind == 2)
		if len(k):
			y = np.abs(p[k, 1])
			lead, tail = A.LEADING(y)[..., 0], A.TRAILING(y)[..., 0]
			share = np.clip((p[k, 0] - lead) / (tail - lead), 0, 1)
			middle = (A.wing(y, share, 1)[..., 2] + A.wing(y, share, -1)[..., 2]) / 2
			over = p[k, 2] > middle
			lay(k[over], self.top, p[k[over], 0], y[over])
			lay(k[~over], self.under, p[k[~over], 0], y[~over])
		if (kind == 4).any():
			whose = lambda *names: np.flatnonzero(np.array([n.startswith(names) for n in islands])[island])
			dark = self.carried(p, texel, whose("tank.big"), whose("tank.slim"), (whose("pylon.inner"), whose("pylon.centre")))
			colour *= (1 - dark)[:, None]
		k = np.flatnonzero(kind == 0)
		if len(k):
			best, name = np.full(len(k), 26.0, np.float32), np.full(len(k), -1)
			along = np.zeros(len(k), np.float32)
			for i, skin in enumerate(self.skins.values()):
				v, far = skin.find(p[k])
				take = far < best - 0.5
				best[take], name[take], along[take] = far[take], i, v[take]
			for i, charts in enumerate(self.body.values()):
				for side in (1, -1):
					j = (name == i) & (p[k, 1] * side >= 0)
					lay(k[j], charts[side], p[k[j], 0], along[j])
			self.shut(p, k, colour, texel)
		return colour, rough

	def shut(self, p, k, colour, texel):
		# The canopy's joint: dark along its front and rear edges and its foot, either side of the gap (ex-IN028a, ex-FR130)
		k = k[(p[k, 0] > 3480) & (p[k, 0] < 6040) & (p[k, 2] > 700)]
		if not len(k):
			return
		v = np.linspace(0, 800, 161)
		away = np.full(len(k), 99.0)
		y, z = np.abs(p[k, 1]), p[k, 2]
		for edge, gap in ((exterior.ARCH, 2.5), (exterior.SEAM, 2.0)):
			line = edge(v) + gap
			q = exterior.on_spine(line, np.minimum(v, exterior.foot(line)))
			turn = np.arctan2(q[:, 1], q[:, 2] - 640)
			order = np.argsort(turn)
			here = np.arctan2(y, z - 640)
			away = np.minimum(away, np.where(here < turn.max() + 0.02, np.abs(p[k, 0] - np.interp(here, turn[order], line[order])), 99))
		s = np.arange(3520.0, 6012.0, 10)
		q = exterior.hem(s)
		off = np.hypot(y - np.interp(p[k, 0], s, q[:, 1]), z - np.interp(p[k, 0], s, q[:, 2]))
		away = np.minimum(away, np.where((p[k, 0] > 3742) & (p[k, 0] < 5980), off, 99))
		colour[k] *= (1 - 0.72 * np.clip((4.5 - away) / max(texel, 1.0) + 0.5, 0, 1))[:, None]

	def worn(self, p, colour, surface, finish, names):
		# Service: paint uneven and streaked aft, dust in the wheel bays, soot round the engines
		fresh = np.isin(finish, [names.index(n) for n in ("paint", "radome", "groove", "strip") if n in names])
		mottle, grain = drawing.noise(p, 420, 4) - 0.5, drawing.noise(p, 11, 2) - 0.5
		streak = drawing.noise(p * [0.10, 1, 1], 55, 3) - 0.5
		tone = np.where(fresh, 1 + 0.10 * mottle + 0.030 * grain + 0.07 * streak, 1 + 0.22 * mottle + 0.14 * grain)
		sooty = drawing.step(p[:, 0], 12300, 13700) * fresh * (np.abs(p[:, 1]) < 1300) * (p[:, 2] < 700)
		tone = tone * (1 - 0.16 * sooty * (0.7 + streak))
		under = fresh & (p[:, 2] < -150) & (np.abs(p[:, 1]) < 1400) & (p[:, 0] > 5000)
		tone = tone * np.where(under, 0.955 + 0.10 * streak, 1)
		out = colour * tone[:, None]
		for n, share in (("tyre", 0.16), ("bay", 0.10), ("wheel", 0.14), ("hub", 0.10), ("gear", 0.06)):
			if n in names:
				k = finish == names.index(n)
				if k.any():
					dirt = np.clip(drawing.noise(p[k], 70, 3) * 1.6 - 0.45, 0, 1) * share
					out[k] = out[k] * (1 - dirt[:, None]) + np.array([0.10, 0.088, 0.070]) * dirt[:, None]
		k = finish == names.index("duct") if "duct" in names else np.zeros(len(p), bool)
		if k.any():     # the intakes darken inward
			out[k] *= (1 - 0.72 * drawing.step(p[k, 0], 5250, 7000))[:, None]
		surface = surface.copy()
		surface[:, 0] += 0.08 * mottle + 0.04 * grain
		return np.clip(out, 0, 1), np.clip(surface, 0.04, 1)


def dressed(model, small=False):
	# What each face wears, and how fine: two sheets for the skin, one for everything else (blend.py)
	import blend
	painter = Painter(model)
	WINGS = ("wing", "slat", "elevon", "canard", "rail", "rudder")
	SKIN = ("paint", "radome", "groove", "strip")
	STORES = ("pylon", "launcher", "ejector", "tank")     # what comes and goes: it shades nothing but itself

	def sheet(part, island, finish):
		if finish in FLAT:
			return finish
		if part.startswith(STORES):
			return "tank" if island.startswith("tank.") else "stores"
		if finish not in SKIN:
			return "fitting"
		return "wing" if part.startswith(WINGS) or island.startswith(("fin", "block")) else "paint"

	def share(island, finish):
		return {"duct": 0.35, "bay": 0.55, "liner": 0.35, "gap": 0.4, "dark": 0.35, "cockpit": 0.8, "groove": 0.5}.get(finish, 1.0)

	gone = {n: (np.eye(3), np.array([0, 1000.0, 0])) for n in model.model.parts if n.startswith(STORES)}
	down = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 0.5}
	return blend.Dress("rafale", {n: size // (4 if small else 1) for n, size in (("paint", 8192), ("wing", 8192), ("fitting", 4096), ("tank", 4096), ("stores", 4096))}, sheet, share, COLOURS, SURFACES, painter.paint, poses={None: gone, "fitting": {**model.moved(down), **gone}, "tank": {}, "stores": {n: v for n, v in gone.items() if n.startswith(("tank", "launcher"))}})     # a pylon stays when what hangs on it goes


if __name__ == "__main__":     # a look at the charts without Blender: OUT.jpg
	import sys
	from PIL import Image
	rows = [spine(-1).image, fore(-1).image, upper().image, lower(-1).image, fin(-1).image.transpose(Image.FLIP_TOP_BOTTOM), wing(True).image, wing(False).image]
	out = Image.new("RGB", (max(r.width for r in rows) // 3, sum(r.height // 3 + 6 for r in rows)))
	y = 0
	for r in rows:
		out.paste(r.resize((r.width // 3, r.height // 3), Image.LANCZOS), (0, y))
		y += r.height // 3 + 6
	out.save(sys.argv[1], quality=90)
	print(out.size)
