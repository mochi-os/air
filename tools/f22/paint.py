# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-22A's paint: 08-4169 of the 1st Fighter Wing as she flew in September 2026. Her patches, seams and markings are drawn
# on flat charts of the skin (drawing.py), inches, in the coordinates chart.py unrolls the photos in, so each was read straight
# off one: port from dvids9954806, starboard from dvids9954850, both from above in dvids9954838, below from dvids9954846
# (references/research/paint). Tones are shares of each other in those photos, linear (references/research/tones.py); their
# level is guessed at the greys the scheme is known by. numpy and Pillow only.
import re
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent)]
import aboard
import bays
import canopy
import chart as unrolled
import drawing
import exterior as X
import fittings
import gear
import stores

BASE, EDGE, MID, DEEP, NOSE = (0.196, 0.194, 0.187), (0.232, 0.232, 0.224), (0.158, 0.159, 0.158), (0.112, 0.114, 0.118), (0.128, 0.132, 0.137)
LIGHT, PALE, GREEN, WHITE = (0.285, 0.288, 0.282), (0.330, 0.332, 0.318), (0.330, 0.352, 0.292), (0.430, 0.432, 0.420)
LINE, HOLE, INK, GLOW = (0.055, 0.056, 0.059), (0.018, 0.018, 0.020), (0.030, 0.030, 0.033), (0.46, 0.44, 0.22)
FRAME = (0.150, 0.158, 0.166)
UNIT = 0.07                        # inches a chart's pixel
BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
# by finish: linear colour, and roughness with metalness. Glass has more: the share it stops, for viewers that draw one opacity, and its
# reflection face on against plain glass's, which fades to white at the rim (model.ts returned). Read by references/research/glass.py off dvids9954850 and dvids9954806: sky through both panes comes to
# (0.75, 0.51, 0.34) of the sky beside it, copper light off the coating among it at some (0.3, 0.16, 0.13)
# of the sky beside, 14 to 42 degrees off the glass's normal. Its colour is that light's; its level is guessed, as much as leaves the pane returning and letting
# through less than all the light (0.94 in red): the streaks read mirror a brighter part of the sky
COLOURS = {
	"paint": BASE, "glass": (0.72, 0.64, 0.50, 0.38, (3.25, 1.6, 1.3)), "gap": (0.040, 0.041, 0.044), "torn": (0.190, 0.182, 0.168), "nozzle": (0.150, 0.132, 0.116), "liner": (0.075, 0.066, 0.058), "duct": (0.50, 0.51, 0.51), "dark": (0.012, 0.012, 0.013),
	"bay": (0.62, 0.62, 0.59), "gear": (0.64, 0.64, 0.62), "oleo": (0.62, 0.62, 0.63), "tyre": (0.020, 0.020, 0.021), "wheel": (0.58, 0.58, 0.56), "steel": (0.34, 0.34, 0.35), "metal": (0.16, 0.145, 0.125),
	"cable": (0.017, 0.017, 0.018), "pipe": (0.36, 0.37, 0.34), "lamp": (0.42, 0.43, 0.42), "black": (0.024, 0.025, 0.027), "frame": (0.024, 0.025, 0.027), "cloth": (0.050, 0.055, 0.040), "label": (0.46, 0.44, 0.36), "bottle": (0.040, 0.220, 0.028),
	"suit": (0.092, 0.104, 0.058), "vest": (0.068, 0.076, 0.048), "glove": (0.120, 0.124, 0.090), "helmet": (0.20, 0.205, 0.21), "visor": (0.012, 0.013, 0.015), "mask": (0.034, 0.036, 0.036), "webbing": (0.110, 0.110, 0.080),
	"stripe": (0.60, 0.60, 0.57), "red": (0.170, 0.050, 0.046), "green": (0.045, 0.130, 0.075), "strip": GLOW, "burner": (0.012, 0.011, 0.010), "tank": (0.176, 0.182, 0.188), "pylon": (0.262, 0.264, 0.260),
}
SURFACES = {
	"paint": (0.50, 0.22), "glass": (0.05, 0), "gap": (0.75, 0), "torn": (0.62, 0.35), "nozzle": (0.46, 0.55), "liner": (0.60, 0.35), "duct": (0.42, 0), "dark": (0.80, 0), "bay": (0.52, 0), "gear": (0.36, 0.05), "oleo": (0.14, 0.9), "tyre": (0.88, 0),
	"wheel": (0.38, 0.1), "steel": (0.36, 0.7), "metal": (0.45, 0.6), "cable": (0.60, 0), "pipe": (0.42, 0.2), "lamp": (0.12, 0), "black": (0.62, 0), "frame": (0.74, 0), "cloth": (0.92, 0), "label": (0.55, 0), "bottle": (0.35, 0), "suit": (0.92, 0),
	"vest": (0.88, 0), "glove": (0.80, 0), "helmet": (0.32, 0), "visor": (0.07, 0), "mask": (0.70, 0), "webbing": (0.85, 0), "stripe": (0.45, 0), "red": (0.14, 0), "green": (0.14, 0), "strip": (0.40, 0), "burner": (0.80, 0), "tank": (0.48, 0.05), "pylon": (0.46, 0.05),
}
COLOURS["hud"], SURFACES["hud"] = (0.55, 0.60, 0.50, 0.16), (0.03, 0)      # the head-up display's pane, as the F-16's
for _name, (_colour, _surface) in aboard.finishes().items():
	COLOURS[_name], SURFACES[_name] = _colour, _surface
FLAT = {"glass": "glass", "hud": "hud", "lamp": "lamp", "red": "red", "green": "green", "strip": "lights", "burner": "burner"}     # each a material of its own in a plain colour, by the name the engine lights it by
SKINS = {"top": (0.0, 616.0, 104.0), "front": (0.0, 266.0, 62.0), "cowl": (226.0, 616.0, 112.0)}


# --- drawing ---------------------------------------------------------------------------------------
def sheet(u0, u1, v0, v1, colour=BASE):
	return drawing.Chart(u0, u1, v0, v1, UNIT, colour, SURFACES["paint"][0])


def patch(c, points, tone, alpha=1.0, soft=False):
	# A patch of another grey; soft: its outline a smooth curve through the points, as the sprayed clouds are
	p = np.asarray(points, float)
	if soft:
		n, t = len(p), np.linspace(0, 1, 8, endpoint=False)[:, None]
		a, b, d, e = (np.roll(p, k, 0) for k in (1, 0, -1, -2))
		p = np.concatenate([0.5 * (2 * b[i] + (d[i] - a[i]) * t + (2 * a[i] - 5 * b[i] + 4 * d[i] - e[i]) * t ** 2 + (3 * b[i] - a[i] - 3 * d[i] + e[i]) * t ** 3) for i in range(n)])
	if not soft:
		c.fill([p], tone, alpha)
		return
	middle = p.mean(0)
	for grow, share in ((1.018, 0.34), (1.0, 0.5), (0.982, 1.0)):     # its edge fades over an inch or so
		c.fill([middle + (p - middle) * grow], tone, alpha * share)


def seam(c, points, width=0.16, alpha=0.62, closed=False):
	c.line(points, width, LINE, alpha, closed=closed)
	c.line(points, width * 5, LINE, 0.07, closed=closed)              # the grime along it


def studs(c, points, pitch=1.7, radius=0.19, alpha=0.42, closed=False, off=0.0):
	# Fasteners in a row
	p = np.asarray(points, float)
	if closed:
		p = np.vstack([p, p[:1]])
	along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	n = max(int(along[-1] / pitch), 1)
	for d in (np.arange(n) + 0.5) * along[-1] / n:
		i = min(np.searchsorted(along, d, side="right") - 1, len(p) - 2)
		way = (p[i + 1] - p[i]) / max(along[i + 1] - along[i], 1e-9)
		c.fill([drawing.ellipse(*(p[i] + way * (d - along[i]) + np.array([-way[1], way[0]]) * off), radius, count=8)], LINE, alpha)


def insignia(c, u, v, radius, bar, star, light, dark):
	# The low visibility star and bars: angles in degrees on the chart; light and dark the disc's tone and the star's
	a = np.radians(bar)
	along, over = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
	at = lambda x, y: np.array([u, v]) + radius * (along * x + over * y)
	c.fill([[at(-1.85, -0.325), at(1.85, -0.325), at(1.85, 0.325), at(-1.85, 0.325)]], light)
	for side in (-1, 1):
		for y in (-0.155, 0.155):
			c.fill([[at(side * 0.92, y - 0.075), at(side * 1.75, y - 0.075), at(side * 1.75, y + 0.075), at(side * 0.92, y + 0.075)]], dark)
	c.fill([drawing.ellipse(u, v, radius, count=96)], light)
	k = np.radians(star) + np.arange(10) * np.pi / 5
	r = np.where(np.arange(10) % 2 == 0, 0.94, 0.94 * 0.382) * radius
	c.fill([np.stack([u + r * np.cos(k), v + r * np.sin(k)], -1)], dark)


def writing(c, words, box, colour, mirrored, alpha=0.9, stretch=True):
	# A word filling a box (u0, u1, v0, v1), v up the page
	picture, _ = drawing.lettering(words, 100, BOLD)
	picture = picture.crop(picture.getbbox())
	u0, u1, v0, v1 = box
	mask = picture.resize((max(int((u1 - u0) / c.mm), 1), max(int((v1 - v0) / c.mm), 1)), drawing.Image.LANCZOS).transpose(drawing.Image.FLIP_TOP_BOTTOM)
	if mirrored:
		mask = mask.transpose(drawing.Image.FLIP_LEFT_RIGHT)
	c.image.paste(c.bytes(colour), (int((u0 - c.u0) / c.mm), int((v0 - c.v0) / c.mm)), mask.point(lambda x: int(x * alpha)))


def hole(c, points, tone=HOLE, rim=None):
	if rim is not None:
		c.line(points, 1.5, rim, 0.9, closed=True)
	c.fill([points], tone, rough=0.8)


def rounded(name, points):
	# Places in plan (station, distance out) laid round a skin's section: (station, distance round it)
	out = []
	for s, y in points:
		g = unrolled.section(name, np.array([float(np.clip(s, *SKINS[name][:2]))]))[0]
		v = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(g, axis=0), axis=1))])
		k = int(np.argmax(g[:, 2])) + 1
		out.append((s, float(np.interp(abs(y), g[:k, 2], v[:k]))))
	return np.array(out)


# --- the body -------------------------------------------------------------------------------------
def top(side):
	c = sheet(*SKINS["top"][:2], 0, SKINS["top"][2])
	port = side < 0
	# the radome, its saw edge, and the strips behind it
	patch(c, [(0, 0), (58.5, 0), (54.5, 7), (57.5, 13.5), (53.5, 20.5), (51, 27), (0, 27)], NOSE)
	patch(c, [(58.5, 0), (62, 0), (69, 11), (58, 27), (51, 27), (53.5, 20.5), (57.5, 13.5), (54.5, 7)], LIGHT, 0.75)
	patch(c, [(55, 26.5), (75, 27.5), (98, 31), (112, 42), (100, 42), (60, 31)], EDGE, 0.8)
	patch(c, [(68, 0), (76, 0), (87, 17), (75, 17)], PALE, 0.35)
	for q in ([(69, 17), (106, 19)], [(62, 25), (100, 30)], [(69, 17), (62, 26)], [(85, 17), (85, 28)], [(107, 20), (100, 31)]):
		studs(c, q, radius=0.23, alpha=0.55)
	seam(c, [(69, 17.6), (107, 19.6), (100, 31), (62, 26)], 0.12, 0.35, closed=True)
	hole(c, [(86.9, 0), (88.7, 1.5), (90.5, 0)], INK, EDGE)
	# round the cockpit
	patch(c, [(104, 24), (128, 36), (150, 41), (180, 39), (205, 33), (214, 30), (214, 52), (190, 60), (140, 60), (110, 42)], MID, 0.55 if port else 0.25)
	patch(c, canopy.whole(canopy.FRAME), FRAME)
	for q in (canopy.FRAME, canopy.GLASS):
		seam(c, q, 0.22, 0.75)
	for q in canopy.JOINTS:
		seam(c, q, 0.3, 0.9)
	if not port:
		seam(c, [(150.5, 31), (152.5, 32.8), (171.5, 32), (174, 30.6)], 0.24, 0.7)
	for q in ([(100, 35), (128, 50), (160, 58)], [(178, 37), (172.5, 51), (198, 48.5), (230, 41.5)], [(190, 35.6), (212, 30)]):
		seam(c, q, 0.12, 0.35)
	c.fill([[(198, 37.5), (206.5, 36), (202.5, 43.5)]], INK if port else MID, 0.7)
	c.line([(198, 37.5), (206.5, 36), (202.5, 43.5)], 0.25, INK, 0.8, closed=True)
	# the back's broad tones, under everything read off closer: the engines' cover a shade down, the spine darker ahead of the receptacle
	patch(c, [(463, 10), (580, 10), (580, 50), (464, 50), (461.5, 46), (464, 42), (461.5, 38), (464, 34), (461.5, 30), (464, 26), (461.5, 22), (464, 18), (461.5, 14)], MID, 0.8)
	if port:
		patch(c, [(222, 0), (343, 0), (343, 15), (318, 18), (300, 15), (290, 29), (262, 33), (236, 24)], DEEP, 0.75)
		patch(c, [(262, 33), (292, 33), (300, 41), (345, 41), (378, 40), (380, 48), (400, 48), (414, 57), (409, 67), (416, 76), (380, 76), (330, 75), (318, 66), (290, 58), (264, 57)], DEEP, 0.8)
		patch(c, [(262, 60), (282, 63), (300, 69), (322, 68), (330, 76), (268, 81), (257.5, 70)], BASE)
		patch(c, [(362, 18), (376, 15), (380, 20), (376, 26), (380, 33), (376, 42), (366, 40), (360, 30)], LIGHT, 0.7)
		patch(c, [(404, 12), (418, 13), (421, 22), (415, 30), (408, 28), (404, 20)], LIGHT, 0.8)
		patch(c, [(455, 14), (474, 13), (478, 24), (472, 34), (458, 32), (452, 22)], MID)
		patch(c, [(412, 45), (520, 45), (560, 60), (530, 78), (479, 62), (470, 52.5), (425, 52.5)], DEEP, 0.5)
	else:
		patch(c, [(222, 0), (343, 0), (343, 16), (353, 17), (364, 34), (349, 36), (306, 36), (292, 32), (262, 34), (238, 30)], MID)
		patch(c, [(353, 17), (376, 14.5), (410, 13), (412, 46), (395, 49), (366, 46), (349, 36), (364, 34)], LIGHT, 0.9)
		patch(c, [(412, 10), (463, 10), (461.5, 14), (464, 18), (461.5, 22), (464, 26), (461.5, 30), (464, 34), (461.5, 38), (464, 42), (461.5, 46), (464, 50), (455, 49), (447, 43), (437, 37.5), (425, 41), (414, 47), (416, 34), (412, 24)], LIGHT)
		patch(c, [(436, 0), (466, 0), (464, 10), (430, 10)], EDGE)
		patch(c, [(262, 60), (290, 64), (322, 66), (330, 76), (320, 83), (264, 84), (257.5, 70)], EDGE)
		patch(c, [(362, 52), (416, 52), (408, 76), (362, 74)], DEEP, 0.55)
		patch(c, [(434, 52), (455, 53), (470, 50.5), (505, 51), (520, 56), (556, 63), (550, 80), (454, 76)], DEEP, 0.85)
		patch(c, [(332, 59), (362, 59), (365, 65), (362, 70.5), (332, 70.5)], EDGE)
	# the inlet's shoulder, its boundary layer's way out and the flap
	patch(c, [(192, 56), (216, 55), (224, 43.5), (250, 36.5), (260.5, 36.5), (264, 41), (261, 45.5), (263.5, 50.5), (261, 55.5), (266, 59.5), (257, 72), (241, 88), (226, 93), (205, 82), (188, 62)], EDGE)
	patch(c, [(192, 57), (214, 74), (238, 88), (226, 93), (205, 82), (188, 62)], PALE, 0.45)
	hole(c, [(218.5, 53.8), (224.5, 44.3), (237.2, 41.5), (231, 50.6)], (0.038, 0.036, 0.034) if port else (0.090, 0.088, 0.078), EDGE)
	# the hoop behind the canopy, darker where its sides turn under, and the seal between them
	patch(c, [(228, 7), (240, 8), (236, 17), (231.5, 23.5), (226, 26.5), (215, 26.5), (218.5, 18.5), (223, 11)], BASE, 0.5)
	patch(c, [(219, 19), (222.5, 13), (227, 10.5), (229.5, 13.5), (227.5, 18.5), (221, 21)], DEEP, 0.45, soft=True)
	seam(c, [(242, 0), (240, 8), (235.5, 17), (231, 23.5), (226, 26.5)], 0.2, 0.55)
	c.line([(s + 0.45, v) for s, v in canopy.FRAME[-5:]], 0.7, INK, 0.75)
	c.fill([[(212.6, 27.6), (216.4, 26.2), (216, 28), (213, 29.4)]], INK, 0.8)
	if port:
		patch(c, [(213.5, 29.2), (222, 26), (226, 25), (233, 28.3), (222, 29.2)], LIGHT, 0.8)
	else:
		patch(c, [(217, 27.6), (243, 26.6), (241, 28.6), (230, 29.4), (217, 28.8)], DEEP, 0.6)
		patch(c, [(240, 36.5), (242, 31), (257, 28.6), (260, 31.5), (256, 33.5), (257, 36), (250, 38), (241, 38.5)], LIGHT, 0.8)
		patch(c, [(241, 37), (249, 35.6), (250, 37.6), (241.5, 39)], MID, 0.9)
	for q in ([(178, 38), (173.5, 50)], [(181.5, 37), (183, 50)], [(174, 50), (200, 47), (225, 42), (250, 37), (262, 34)], [(207.6, 33), (207.6, 45)], [(208.9, 33), (208.9, 45)], [(190, 34.4), (206.5, 32.6)], [(211, 30.6), (232.5, 29.6), (262, 27)], [(234.4, 30.5), (235.2, 39)], [(236.9, 30), (237, 39)]):
		studs(c, q, radius=0.25, alpha=0.62)
	hole(c, fittings.FLAP, (0.030, 0.028, 0.026), EDGE)
	c.fill([drawing.ellipse(261.5, 65.3, 1.5)], INK, 0.8)
	# the panel behind it, the grille beside the spine, the hatch over the duct
	panel = [(262, 37), (291, 34), (293.5, 39.5), (290.5, 44.5), (294, 50), (292, 53.5), (267, 59.3), (262, 55), (264, 50.5), (261, 45.5), (264, 41)]
	patch(c, panel, MID if port else BASE)
	seam(c, panel, 0.2, 0.6, closed=True)
	studs(c, [(262, 36), (291, 33)])
	studs(c, [(266, 58.2), (292, 52.5)])
	studs(c, [(293, 34), (296, 53)])
	grille = [(268.5, 16), (270.5, 14.7), (285, 13), (287.5, 16), (285.3, 19.5), (288, 23), (285.3, 26.5), (287.5, 30), (270, 31.7), (266.3, 30), (269, 26.5), (266, 23), (269, 19.5)]
	patch(c, grille, (0.075, 0.073, 0.064) if port else PALE)
	c.line(grille, 0.5, PALE, 0.7, closed=True)
	seam(c, [(266, 59.5), (257.5, 70), (268, 81.5), (316, 79), (320.5, 70), (337, 52.4), (293, 54)], 0.16, 0.45, closed=True)
	studs(c, [(263, 60), (263, 76)])
	studs(c, [(268, 80), (316, 77.6)])
	studs(c, [(318, 78), (412, 76.4)])
	hole(c, [(272.6, 0), (276, 3.2), (279.4, 0)], INK, EDGE)
	if port:
		patch(c, [(275, 59), (290, 54), (315, 52), (335, 53), (376, 52), (378, 62), (370, 75), (335, 75), (316, 70), (300, 69), (284, 68)], DEEP, soft=True)
		patch(c, [(293.5, 38), (301, 32), (310, 26.5), (306.5, 33.5), (303.5, 40.5), (296.5, 38.5)], PALE, 0.75)
		patch(c, [(306, 42.5), (313, 31), (320, 29.5), (332.5, 31), (328, 38.5), (318, 40)], PALE)
		patch(c, [(295, 45), (299, 40), (303, 41), (300, 47.5)], PALE, 0.6)
		patch(c, [(349, 43.5), (375, 40.5), (377, 43.5), (372, 50.5), (351, 50.5)], DEEP)
		patch(c, [(378, 51), (400, 50), (395, 54.5), (384, 54.5)], INK, 0.85)
		patch(c, [(394, 45), (398.5, 41.5), (405.5, 41.5), (410, 47.5), (403.5, 53.5), (396, 53.5)], EDGE)
		patch(c, [(405, 61), (410, 61), (408, 66.5)], PALE)
		patch(c, [(371.5, 66.3), (376, 66.3), (382, 74.5), (379.5, 74.5)], PALE)
		patch(c, [(338, 80), (343, 79), (356, 88), (345, 89)], PALE)
		patch(c, [(393, 12.3), (403.5, 12.3), (403, 16.4), (396, 16.4)], PALE)
		door = [(379.7, 63), (386, 54.7), (396, 54.7), (402.6, 63), (396, 72.5), (386, 72.5)]
		patch(c, door, EDGE)
		c.line(door, 0.42, INK, 0.9, closed=True)
		door = [(416.2, 66.5), (422.7, 59), (430, 59), (437, 66.3), (430, 74.3), (422, 74.3)]
		patch(c, door, GREEN)
		c.line(door, 0.36, INK, 0.85, closed=True)
		hole(c, [(421.8, 67.2), (426.3, 62.2), (430.8, 67.2), (426.3, 72.2)])
		patch(c, [(424, 53), (470, 53), (478.5, 62), (470, 76), (431, 76), (437, 66.3), (430, 59), (421, 58.5)], GREEN, 0.9)       # all of it as two photos show it: the third has its inner half in shadow
		patch(c, [(417.5, 17), (422, 14.2), (428.7, 19.7), (424, 25.7), (418, 22.5)], PALE)
		c.fill([drawing.ellipse(441.5, 16.5, 15.2, 16.2)], DEEP, 0.95)
		patch(c, [(441, 6), (445, 2), (449.5, 6)], INK, 0.75)
		patch(c, [(472, 26.2), (477, 22), (481.5, 26), (476.5, 28.8)], PALE)
		c.line([(476.5, 31.3), (483, 26)], 1.2, INK, 0.8)
		patch(c, [(410, 48), (436, 47.5), (432, 53), (410, 53)], EDGE)
		studs(c, [(378, 52.6), (516, 53.5)], 2.3)
	else:
		patch(c, [(298, 52), (306, 42), (313, 37), (331, 36), (346, 37), (356, 42), (362, 51), (364, 58), (330, 58.5), (310, 58)], DEEP, 0.95)
		patch(c, [(289, 33), (298, 29), (305.5, 33), (299, 40)], PALE, 0.7)
		patch(c, [(278, 52), (290, 53), (330, 54), (326, 62), (300, 65), (286, 63)], DEEP, 0.9, soft=True)
		patch(c, [(322, 76), (333, 75.5), (350, 91), (318, 90)], DEEP, 0.7)
		patch(c, [(245, 84), (257, 84), (253, 89), (247, 90)], PALE)
		patch(c, [(267, 83), (272, 82), (275, 89), (266, 89)], PALE)
		seam(c, fittings.GUN, 0.22, 0.75, closed=True)
		seam(c, [(330, 59.5), (412, 59)], 0.14, 0.5)
		seam(c, [(361, 70.6), (364, 72), (411, 72)], 0.14, 0.5)
		studs(c, [(364, 60.2), (410, 60)])
		studs(c, [(366, 71), (410, 71)])
		door = [(413.6, 63.2), (421, 54.6), (430, 54.6), (437.4, 63.2), (431, 72.8), (420.5, 72.8)]
		seam(c, [(408, 73), (413, 60), (416, 51.7), (434, 52), (454, 75)], 0.14, 0.5)
		patch(c, door, (0.070, 0.071, 0.066))
		patch(c, [(477, 57), (481, 52), (493, 52), (497, 54), (491.5, 61), (480, 61)], WHITE)
		patch(c, [(413, 48), (425, 41), (437, 37.5), (447, 43), (455, 49), (463, 51), (463, 62), (440, 53), (413, 55)], MID, 0.8)
	# the receptacle's guides, white and black, and the slipway's doors
	patch(c, [(343.6, 0), (376.5, 0), (378.6, 8.7), (343.6, 18)], WHITE)
	patch(c, [(343.6, 6.4), (343.6, 11.6), (377, 5.8), (376.2, 3.9)], INK)
	for s, v in ((348.4, 5.0), (360.2, 3.0), (368.4, 2.6)):
		patch(c, [(s, 0), (s + 2.0, 0), (s + 2.0, v), (s, v)], INK)
	patch(c, [(398.5, 7.5), (405, 0), (416.4, 0), (416.4, 12.6), (401, 7)], WHITE)
	patch(c, [(376.5, 0), (373.5, 0), (379, 8.2), (397.5, 8.2), (403, 0)], MID)
	seam(c, fittings.RECEPTACLE, 0.24, 0.8)
	lines = [[(s + d, v) for d, v in fittings.ZIGZAG] for s in fittings.LOUVRES]
	patch(c, [*lines[0], *lines[-1][::-1]], MID if port else BASE)
	c.line(lines[0], 1.1, PALE, 0.35)
	for q in lines:
		seam(c, q, 0.26, 0.85)
	for k in (0, -1):
		seam(c, [q[k] for q in lines], 0.2, 0.7)
	patch(c, [(418.5, 0), (423.5, 5.6), (430, 5.2), (435, 0)], WHITE)
	# the spine's vent, and the pale strip behind it
	patch(c, [(470, 4.5), (470.5, 11.9), (515, 11.9), (548, 9.6), (578, 7.6), (590, 3), (592, 0), (480, 0)], GREEN)
	hole(c, [(465.6, 0), (467, 3.4), (469.8, 5.7), (483, 5.3), (487.6, 0)])
	# the wing root's joint, and the engine's cover
	seam(c, [(385, 77.4), (416, 77), (455, 76.3), (488, 78), (490.5, 76), (526, 79)], 0.22, 0.6)
	studs(c, [(340, 77), (353, 91)])
	patch(c, [(336, 77.5), (372, 77), (384, 78), (371, 94), (352, 94)], EDGE)
	seam(c, [(340, 78), (353, 91)], 0.14, 0.4)
	seam(c, [(386.5, 77.3), (371.3, 92.8)], 0.42, 0.95)
	for q in ([(470, 89.8), (483.5, 82.5), (526, 84)], [(440, 91), (470, 91.3)]):
		seam(c, q, 0.12, 0.35)
	patch(c, [(577.5, 21), (589, 4.5), (616, 3), (616, 38), (592, 37)], EDGE, 0.9)
	seam(c, [(607, 3.5), (589, 4.5), (577.5, 21), (592, 37), (608, 38)], 0.24, 0.75)
	seam(c, [(608.4, 0), (608.2, 14), (609, 22)], 0.2, 0.55)
	for s, v in ((502, 19), (506.5, 17.5)):
		patch(c, [(s - 0.8, v - 1.8), (s + 0.5, v - 1.6), (s + 0.9, v + 1.7), (s - 0.2, v + 1.4)], PALE, 0.8)
	return c


def front(side):
	c = sheet(*SKINS["front"][:2], 0, SKINS["front"][2])
	patch(c, [(0, 0), (50, 0), (54, 5), (50, 11), (55, 17), (51, 24), (56, 31), (0, 31)], NOSE)
	patch(c, [(50, 0), (62, 0), (70, 10), (56, 31), (51, 24), (55, 17), (50, 11), (54, 5)], EDGE)
	patch(c, [(66, 9), (82, 9), (92, 27), (110, 38), (100, 40), (80, 33), (60, 28)], EDGE, 0.8)
	patch(c, [(97, 24), (107, 22), (110, 38), (95, 37)], PALE, 0.5)
	patch(c, [(112, 0), (172, 0), (178, 8), (112, 9)], MID, 0.5)
	hole(c, [(74.3, 14.6), (79.6, 14.6), (83.2, 20), (77.9, 20)], INK, PALE)
	hole(c, [(103.7, 33), (106.5, 31.8), (109.2, 33.3), (106.5, 34.7)], INK, EDGE)
	line = [(104, 23.5), (108, 28), (111, 37), (150, 42), (186, 46.5)]
	seam(c, line, 0.15, 0.5)
	studs(c, line, off=-0.9)
	seam(c, [(103, 8.6), (172, 8.6)], 0.15, 0.5)
	studs(c, [(104, 9.6), (172, 9.6)])
	seam(c, [(103, 8.6), (109, 19), (104, 23.5)], 0.15, 0.5)
	for s, a, b in ((132, 10, 39), (134.5, 10, 39.5), (154.5, 10, 42), (157, 10, 42.5)):
		studs(c, [(s, a), (s, b)], 2.6, alpha=0.3)
	patch(c, [(129.6, 40.3), (157.5, 45), (153.5, 51.5), (132, 47)], EDGE)
	studs(c, [(56, 30), (100, 41), (150, 51)], alpha=0.25)
	nose = np.array(gear.NOSE_DOOR)
	seam(c, nose, 0.26, 0.85, closed=False)
	c.line([(0, 0), (178, 0)], 0.1, LINE, 0.12)
	patch(c, [(184, 13), (188, 20), (214, 19), (246, 13)], MID, 0.4)
	for s, v, r in ((108.5, 28.2, 0.5), (145, 5, 0.6), (163, 24, 0.5), (92, 12, 0.5)):
		c.fill([drawing.ellipse(s, v, r)], INK, 0.7)
	return c


def cowl(side):
	c = sheet(*SKINS["cowl"][:2], 0, SKINS["cowl"][2])
	port = side < 0
	patch(c, [(226, 44), (266, 46), (277, 53), (282, 58), (277, 64), (282, 70), (276, 78), (280, 86), (268, 98), (240, 96), (226, 91)], EDGE, 0.8)
	patch(c, [(226, 24), (247, 16), (262, 36), (247, 47), (232, 44)], MID, 0.5)
	patch(c, [(278, 55.5), (408, 55.5), (411, 62), (408, 72), (411, 84), (280, 84), (275, 70)], MID if port else BASE)
	patch(c, [(278, 87), (440, 86), (440, 105), (330, 105)], MID, 0.45)
	patch(c, [(440, 6), (560, 0), (616, 0), (616, 40), (520, 44), (466, 42), (446, 42), (436, 30)], MID)       # browner and darker behind the bay, between the engines
	patch(c, [(505, 0), (536, 0), (548, 20), (520, 44), (505, 30)], DEEP, 0.55)
	patch(c, [(560, 4), (590, 0), (606, 24), (578, 40), (566, 26)], DEEP, 0.4)
	patch(c, [(436, 48), (447, 43), (465, 43), (478, 66), (449, 66.5)], LIGHT, 0.85)                           # the wheel's doors, lighter than all round them
	patch(c, [(449, 68), (480, 68), (486, 90), (470, 106), (444, 106), (436, 86)], LIGHT, 0.6)
	patch(c, [(428, 52), (440, 52), (447, 66), (438, 84), (426, 84)], MID)
	patch(c, [(486, 82), (560, 82), (556, 104), (500, 104)], EDGE, 0.55)
	# the bays' doors
	for q in (bays.INNER, bays.OUTER):
		seam(c, rounded("cowl", q), 0.26, 0.85, closed=True)
	seam(c, rounded("cowl", [(266.0, 39.5), (427.0, 39.5)]), 0.16, 0.5)              # the strip along the outer leaf's hinge
	for q in (bays.LOWER, bays.UPPER):
		seam(c, q, 0.24, 0.8, closed=True)
	for q in ([(280, 54.4), (408, 54.4)], [(280, 85), (408, 85)]):
		seam(c, q, 0.13, 0.45)
		studs(c, q, off=0.9)
	for q in (gear.LEG_DOOR, gear.OUTER_DOOR):
		seam(c, q, 0.26, 0.85, closed=True)
	# the small panels with sawn edges between the bay and the wheel
	for q in ([(410, 52), (425, 50.8), (428.5, 56), (424.5, 60), (412.5, 62), (409.5, 57)], [(428.5, 53), (440, 52.8), (437, 60), (440, 68), (428, 69), (425.5, 62)], [(410, 73), (425, 72), (428.5, 77), (425, 84), (411, 84.5), (413, 78)], [(428, 70.5), (440, 70), (437.5, 77), (430, 84), (425.5, 78)], [(420, 90.5), (437, 90.5), (440, 95), (436.5, 100), (440, 106), (421, 106), (418, 101), (421, 96)]):
		patch(c, q, EDGE if q[0][1] < 60 else MID, 0.6)
		seam(c, q, 0.2, 0.65, closed=True)
	for q in ([(447, 42.6), (466, 42.6), (479, 66.5), (485, 69)], [(486, 81.5), (612, 82)], [(520, 45), (614, 42)], [(466, 42.6), (512, 40), (520, 45), (516, 58), (484, 66)], [(540, 0), (552, 11), (614, 11)], [(384, 88), (371, 104)], [(384, 88), (437, 87)], [(500, 0), (510, 24), (498, 40)]):
		seam(c, q, 0.14, 0.45)
	studs(c, [(488, 80.5), (610, 81)], 2.2)
	studs(c, [(524, 46), (612, 43)], 2.2)
	studs(c, [(446, 41.5), (512, 39)], 2.2)
	for q in ([(440, 24.6), (450.4, 12.8), (464.4, 28), (453.2, 41.6)], [(466.4, 22.2), (474.4, 12), (484, 23), (475, 33.8)], [(484.6, 20), (492.4, 10), (501.6, 21), (493, 31.4)]):
		patch(c, q, LIGHT, 0.75)                                                                               # the wide pale frames round the three openings
	for q, tone in (([(445.3, 24.5), (450.6, 18.8), (459, 28.2), (453, 36.2)], (0.024, 0.024, 0.026)), ([(471, 22.3), (474.6, 17.9), (479.2, 23), (474.8, 28.2)], (0.040, 0.040, 0.043)), ([(489, 20.2), (492.4, 15.6), (497.2, 21), (493, 26.3)], DEEP)):
		hole(c, q, tone, EDGE)
	hole(c, [(474.8, 0), (471, 4.2), (467, 0)], DEEP, EDGE)
	hexagon = [(488, 43), (493, 38.5), (500, 39.5), (504, 43.5), (499, 49), (491, 48.5)]
	if port:
		hole(c, [(253, 23), (255.6, 20.5), (258.2, 23), (255.6, 26)], INK, EDGE)
		seam(c, [(492, 60), (500, 58.5), (507, 64), (503, 71), (494, 71)], 0.18, 0.6, closed=True)
		c.fill([drawing.ellipse(319.5, 91.5, 2.0, 1.4)], INK, 0.85)
	else:
		patch(c, hexagon, DEEP, 0.8)
	seam(c, hexagon, 0.18, 0.6, closed=True)
	insignia(c, 518.5, 63.5, 5.6, 0.0, 90.0, DEEP, BASE)
	for s, v in ((586, 21.5), (586.5, 33.5)):
		c.fill([drawing.ellipse(s, v, 3.2, 0.8)], PALE, 0.8)
	for q in ([(474, 40), (480, 35), (485, 39), (479, 44)], [(560, 48), (566, 45), (568, 50), (562, 53)], [(595, 35), (600, 33), (602, 38), (597, 40)]):
		patch(c, q, PALE, 0.75)
	for s in (284, 300, 318, 334, 352):                                                                         # small squares along the side bay's upper seam
		patch(c, [(s, 50), (s + 3.5, 49.4), (s + 4.5, 52.6), (s + 1, 53.4)], PALE, 0.45)
	patch(c, [(476, 54), (486, 52), (482, 60)], PALE, 0.6)
	patch(c, [(484, 80), (492, 74), (495, 80)], PALE, 0.6)
	patch(c, [(456, 62), (463, 61), (464, 65), (458, 65.5)], INK, 0.55)
	return c


# --- surfaces ------------------------------------------------------------------------------------
class Sheet:
	# A wing's, tail's or fin's middle surface at many places at once
	def __init__(self, surface):
		self.lines = surface.panel.line

	def middle(self, along, station):
		front, back, middle, _, twist = (np.asarray(f(along), float) for f in self.lines)
		x = np.clip((station - front) / np.maximum(back - front, 1e-6), 0, 1)
		return middle - np.tan(np.radians(twist)) * (x - 0.5) * (back - front)


def band(line, near, far, a, b, step=8.0):
	# A strip along an edge: line(along) -> station, from `near` to `far` aft of it, between two places along
	y = X.steps(a, b, step)
	return [(float(line(v)) + near, v) for v in y] + [(float(line(v)) + far, v) for v in y[::-1]]


def wing(side, upper):
	c = sheet(332, 626, 58, 270)
	port, lead, back = side < 0, X.WING.front, X.WING.back
	if upper:
		patch(c, [(392, 77), (526, 77), (548, 96), (560, 130), (540, 100), (470, 101), (424, 90)], EDGE, 0.7)
		if port:
			patch(c, [(409, 105), (414, 96), (425, 92), (437, 92.5), (450, 99), (462, 101), (478, 99), (490, 92.5), (512, 91.5), (523, 97), (531, 108), (541, 116), (543, 122), (540, 135), (535.5, 144), (533, 150), (529, 158), (528, 166), (532, 175), (538, 182), (545, 187), (549, 196), (550, 210), (547, 225), (540, 238), (528, 243), (515, 243), (505, 238), (490, 222), (475, 207), (470, 197), (466, 185), (460, 175), (450, 168), (440, 163), (430, 157), (425, 148), (422, 136), (420, 125), (415, 115)], DEEP, soft=True)
		else:
			patch(c, [(424, 138), (433, 133), (445, 132), (455, 128), (464, 123), (475, 122), (488, 126), (500, 128), (512, 127), (525, 125.5), (533, 125), (535, 135), (535, 160), (532, 175), (537, 186), (541, 196), (538, 211), (533, 226), (525, 236), (515, 238), (505, 234), (495, 223), (482, 208), (472, 196), (466, 181), (462, 169), (455, 160), (440, 153), (430, 147)], DEEP, soft=True)
			patch(c, [(401, 83), (412, 79.5), (440, 83), (475, 78), (500, 75), (520, 77), (532, 84), (535.5, 92), (528, 99), (512, 102), (497, 100), (480, 96), (462, 97), (445, 101), (435, 107), (428, 110), (420, 106), (411, 96)], DEEP, 0.8, soft=True)
		patch(c, [(386, 80), (397.5, 91), (385, 107), (373, 92.5)], PALE)
		seam(c, [(386.5, 77.3), (371.3, 92.5)], 0.42, 0.95)
		seam(c, [(371.3, 92.5), (384, 107.5)], 0.2, 0.6)
		for q in ([(388, 77.3), (416, 77), (488, 78), (490.5, 76), (560, 79)], [(400, 92), (470, 91.8), (483.5, 82.6), (560, 84)]):
			seam(c, q, 0.18, 0.5)
		if port:
			insignia(c, 501.4, 203.6, 11.3, 48.0, 138.4, PALE, DEEP)
		lamp = [(518, 249.5), (526, 244), (538, 251.5), (529.5, 257)]
		c.line(lamp, 0.2, LINE, 0.45, closed=True)
	else:
		if port:
			patch(c, [(403, 107), (440, 106), (482, 106), (540, 105), (550, 118), (548, 135), (540, 168), (528, 173), (514, 188), (500, 196), (470, 198), (457, 182), (430, 151), (410, 131), (398, 118)], MID, 0.95, soft=True)
			for q in ([(411, 109.5), (416.5, 113), (415.5, 118.5), (410.5, 115)], [(468, 114), (475, 113.5), (477, 118), (469, 119)], [(434, 124), (440, 119.5), (441.5, 124), (436, 126.5)], [(445, 172), (450, 166), (463, 167), (469, 173.5), (460, 181), (447, 179)]):
				patch(c, q, EDGE)
			hole(c, [(508.2, 137), (511, 134), (514, 137), (511, 140)], INK)
		else:
			patch(c, [(400, 98), (440, 96), (490, 97), (545, 98), (556, 112), (547, 132), (522, 158), (507, 174), (480, 175), (450, 173), (435, 156), (410, 135), (388, 109)], MID, 0.95, soft=True)
			insignia(c, 501.2, 202.0, 11.0, 48.0, 138.4, DEEP, BASE)
		for y, stations in ((127.0, (445, 463, 497)), (175.0, (489, 512))):     # where the pylons go
			for s in stations:
				c.fill([drawing.ellipse(s, y, 6.5, 2.6)], DEEP, 0.65)
				c.fill([drawing.ellipse(s, y, 2.0, 0.9)], INK, 0.5)
		patch(c, [(505, 268), (512, 256), (530, 262), (556, 240), (580, 230), (575, 240), (547, 268)], DEEP, 0.6)          # the tip's edges, and the aileron to starboard
		if not port:
			patch(c, [(524, 172), (548, 170), (592, 176), (578, 232), (552, 240), (536, 246), (516, 236), (524, 206)], DEEP, 0.4)
		well = [gear.laid("cowl", *q)[:2] for q in gear.OUTER_DOOR]
		seam(c, well, 0.26, 0.85, closed=True)
		for q in ([(420, 74.5), (437, 74.5), (440, 80), (437, 85), (440, 91.5), (421, 91.5), (418, 86), (421, 80)],):
			seam(c, q, 0.2, 0.65, closed=True)
		for q in ([(386, 74), (370, 92), (384, 107)], [(386, 74), (420, 74)], [(384, 107), (398, 92), (386, 78)], [(400, 91.5), (420, 91.5)], [(488, 80), (560, 80)], [(476, 97), (488, 80)]):
			seam(c, q, 0.17, 0.5)
		patch(c, [(542, 76), (577, 74), (590, 84), (585, 106), (560, 112), (546, 100)], DEEP, 0.55, soft=True)
		for q in ([(541, 169), (537, 178), (532, 196), (524, 209), (518, 204), (529, 184), (536, 169)],):
			patch(c, q, DEEP, 0.7)
		patch(c, [(518, 250), (526, 244.5), (537, 251), (528, 256.5)], DEEP, 0.7)
		for q in ([(577, 171), (590, 171), (588.5, 184), (577, 185)], [(560, 228), (570, 226), (575, 230), (566, 240), (554, 239)]):
			patch(c, q, INK, 0.55, soft=True)
	# strips along the edges, both faces alike but for their tones
	strips = ((0, 4.6, MID), (4.6, 19.2, EDGE), (19.8, 26, EDGE)) if upper else ((0, 4.0, EDGE), (4.0, 11.0, DEEP), (11.0, 19.2, MID if port else DEEP))
	for a, b, tone in strips:
		patch(c, band(lead, a, b, 96 if b < 19.5 else 108, 268), tone, 0.85)
	seam(c, [(X.LEADING(v), v) for v in (97, 268)], 0.36, 0.85)
	fine = [(float(lead(v)) + 24.0, v) for v in (110, 246)]
	seam(c, fine, 0.1, 0.3)
	studs(c, [(float(lead(v)) + 22.0, v) for v in (100, 250)], 2.4, 0.16, 0.24)
	for a, b, tone in ((-9.5, 1, EDGE), (-22, -9.5, MID)):
		patch(c, band(back, a, b, 108, X.AILERON_OUT), tone, 0.8 if upper else 0.45)
	patch(c, [(X.FLAPERON(v) + a, v) for a, v in ((0, 98), (0, 176.8), (9, 176.8), (9, 98))], EDGE, 0.7)
	seam(c, [(X.FLAPERON(v), v) for v in (80, 176.8)], 0.4, 0.8)
	seam(c, [(X.AILERON(v), v) for v in (176.8, 231.3)], 0.4, 0.8)
	for v in (X.SPLIT, X.AILERON_OUT):
		c.line([(X.AILERON(v) - 2, v), (float(back(v)), v)], 0.5, INK, 0.7)
	patch(c, [(498, 258), (548, 258), (543, 268), (498, 268)], EDGE, 0.7)
	for share in (0.36, 0.62):          # faint rows over the ribs and spars
		studs(c, [(float(lead(v)) * (1 - share) + float(back(v)) * share, v) for v in (100, 256)], 2.6, 0.15, 0.13)
	for y in (112, 146, 177, 206, 232):
		studs(c, [(float(lead(y)) + 26, y), (X.FLAPERON(y) - 3 if y < 177 else X.AILERON(y) - 3, y)], 2.6, 0.15, 0.11)
	if upper:
		c.fill([[(533, 228.6), (534.8, 228.8), (541.6, 208.4), (539.8, 207.9)]], GLOW)
	return c


def fin(side, outer):
	c = sheet(500, 676, 8, 134, BASE if not outer else MID)
	lead, back = X.FIN.front, X.FIN.back
	for a, b, tone in ((0, 6.5, EDGE), (6.5, 9.5, MID), (9.5, 12.5, EDGE if outer else BASE)):
		patch(c, band(lead, a, b, 10, 131), tone, 0.9)
	patch(c, band(back, -15, 1, 28, 131), EDGE if outer else MID, 0.75)
	patch(c, [(555, 121.5), (620, 121.5), (620, 132), (560, 132)], EDGE if outer else MID, 0.8)
	if outer:
		cloud = [(535, 30), (539, 48), (547, 70), (557, 88), (565, 98.5), (573, 104.5), (580, 104.5), (586, 99), (592, 88), (598, 77), (606, 64), (616, 49), (624, 34), (628, 25), (618, 20), (560, 19.5), (540, 21)]
		patch(c, cloud, (0.062, 0.064, 0.070), soft=True)
		patch(c, band(X.RUDDER, -9, -1, 28, 131), EDGE, 0.4)
		tone = (0.118, 0.122, 0.128)
		if side < 0:
			for u in (552.6, 573.2):
				c.fill([[(u, 69.8), (u + 16.6, 69.8), (u + 16.6, 65.6), (u + 4.4, 65.6), (u + 4.4, 60.4), (u + 10.6, 60.4), (u + 10.6, 56.4), (u + 4.4, 56.4), (u + 4.4, 46.8), (u, 46.8)]], tone)
			writing(c, "AF", (557.4, 565.6, 36.8, 42.8), tone, False)
			writing(c, "08", (557.4, 565.6, 29.4, 35.2), tone, False)
			writing(c, "169", (567.4, 588.0, 29.4, 42.8), tone, False)
			c.fill([drawing.box(561, 567.2, 21, 23.7)], INK, 0.8)
		else:
			for u in (571.0, 591.4):
				c.fill([[(u, 67.2), (u - 16.6, 67.2), (u - 16.6, 63.2), (u - 4.4, 63.2), (u - 4.4, 58.6), (u - 10.6, 58.6), (u - 10.6, 54.8), (u - 4.4, 54.8), (u - 4.4, 46), (u, 46)]], tone)
			writing(c, "AF", (579.8, 588.0, 37.0, 42.6), tone, True)
			writing(c, "08", (579.8, 588.0, 30.4, 35.8), tone, True)
			writing(c, "169", (557.4, 578.4, 30.4, 42.6), tone, True)
		t = np.linspace(0, 1, 14)
		for flip in (-1, 1):          # the wing's badge, two curved feathers over a small shield
			q = np.stack([580.6 + flip * (0.8 + 4.9 * np.sin(np.pi * t * 0.62)), 78.0 + 11.6 * t], -1)
			r = np.stack([580.6 + flip * (0.4 + 2.0 * np.sin(np.pi * t * 0.62) + 0.6 * t), 80.6 + 8.6 * t], -1)
			c.fill([np.vstack([q, r[::-1]])], tone)
		c.fill([[(579.4, 83.8), (581.8, 83.8), (581.6, 81.6), (580.6, 80.4), (579.6, 81.6)]], tone)
	elif side < 0:
		patch(c, [(545, 45), (549, 57), (559, 67), (564, 78), (567, 90), (574, 95.5), (582, 95.5), (587, 88), (588, 76), (594, 66), (600, 56), (602, 45), (597, 37), (585, 33), (565, 32), (550, 33)], DEEP, soft=True)
	else:
		patch(c, [(551, 45), (555, 53), (562, 60), (564, 70), (564, 82), (568, 92), (575, 97.5), (584, 97.5), (590, 90), (591, 78), (595, 66), (600, 55), (600, 48), (594, 42), (580, 37), (565, 36), (555, 39)], DEEP, soft=True)
	seam(c, [(X.RUDDER(z), z) for z in (X.RUDDER_FOOT, 131)], 0.36, 0.8)
	seam(c, [(X.RUDDER(X.RUDDER_FOOT), X.RUDDER_FOOT), (float(back(X.RUDDER_FOOT)), X.RUDDER_FOOT)], 0.4, 0.85)
	seam(c, [(float(lead(z)) + 9.5, z) for z in (24, 121)], 0.12, 0.4)
	studs(c, [(float(lead(z)) + 11.0, z) for z in (24, 120)], 2.2, 0.15, 0.25)
	studs(c, [(X.RUDDER(z) - 3.0, z) for z in (30, 126)], 2.2, 0.15, 0.25)
	if not outer:
		foot = X.RUDDER_FOOT
		patch(c, [(X.RUDDER(foot) - 13, foot - 15), (X.RUDDER(foot) - 17, foot - 1), (X.RUDDER(foot) - 6, foot + 5), (X.RUDDER(foot) + 5, foot - 3), (X.RUDDER(foot) + 4, foot - 15)], DEEP, 0.4, soft=True)
		patch(c, [(X.RUDDER(foot), foot), (float(back(foot)), foot), (float(back(8)), 8), (X.RUDDER(foot) + 3, 8)], (0.186, 0.194, 0.172))
	seam(c, [(530, 26.5), (620, 25.0)], 0.12, 0.3)
	return c


def tail(side, upper):
	c = sheet(586, 744, 72, 178)
	lead, back = X.TAIL.front, X.TAIL.back
	if upper:
		patch(c, band(lead, 0, 7, 74, 176), EDGE, 0.8)
		patch(c, band(lead, 7, 13, 82, 158), MID, 0.4)
		cloud = [(625, 91), (640, 84.5), (660, 81), (690, 81), (703, 84), (712, 97), (717, 111), (717, 124), (711, 136), (700, 141.5), (688, 143), (675, 140), (666, 133), (655, 124), (645, 114), (632, 102)]
		patch(c, cloud, DEEP, soft=True)
		patch(c, [(700, 80), (714, 79), (742, 112), (742, 124), (722, 166), (713, 164), (731, 113)], EDGE, 0.85)
		patch(c, [(672, 161), (716, 161), (726, 176), (680, 176)], EDGE, 0.85)
		c.line([(675, 100), (703, 101.2)], 1.0, PALE, 0.4)
	else:
		patch(c, band(lead, 0, 4.2, 74, 176), EDGE, 0.8)
		patch(c, band(lead, 4.2, 15, 74, 170), DEEP, 0.6)
		patch(c, [(702, 76), (714, 78), (742, 112), (742, 124), (722, 176), (674, 176), (680, 162), (714, 162), (730, 113)], DEEP, 0.65)
		patch(c, [(657, 142), (724, 142), (719, 160), (676, 160)], MID, 0.45)
	inner = [(612, 83), (703, 80), (729, 112), (714, 160), (680, 160)]
	seam(c, inner, 0.11, 0.28, closed=True)
	c.line([(668, 146.4), (675, 146.6)], 0.8, INK, 0.6)
	c.line([(700, 145.6), (720, 145.4)], 0.5, INK, 0.5)
	studs(c, [(float(lead(v)) + 14.5, v) for v in (82, 158)], 2.2, 0.15, 0.22)
	return c


def stern(side, upper):
	# The booms and what is left of the engines' skin behind 600: station and distance out
	c = sheet(596, 716, 0, 100)
	if upper:
		patch(c, [(596, 0), (609, 0), (609, 40), (596, 40)], EDGE, 0.5)
		patch(c, [(600, 46), (690, 46), (712, 76), (640, 84), (600, 60)], BASE)
		patch(c, [(664, 45), (686, 45), (712, 76), (700, 80)], EDGE, 0.8)
	else:
		patch(c, [(596, 0), (716, 0), (716, 100), (596, 100)], MID, 0.5)
		patch(c, [(664, 45), (686, 45), (712, 76), (700, 80)], EDGE, 0.6)
	for q in ([(604, 47), (668, 47)], [(612, 62), (690, 72)]):
		seam(c, q, 0.13, 0.4)
		studs(c, q, 2.2, off=0.9)
	seam(c, [(640, 45), (652, 82)], 0.13, 0.35)
	return c


# --- the whole ------------------------------------------------------------------------------------
class Unrolled:
	# A skin unrolled as chart.py does it: how far round its section each place lies, and how far off the skin
	def __init__(self, name):
		self.first, self.last, _ = SKINS[name]
		self.s = np.arange(self.first, self.last + 0.5)
		ring = unrolled.section(name, np.clip(self.s, self.first + 0.01, self.last))
		self.at = ring[:, :, [2, 1]].astype(np.float32)
		self.v = np.concatenate([np.zeros((len(self.s), 1)), np.cumsum(np.linalg.norm(np.diff(self.at, axis=1), axis=2), axis=1)], 1).astype(np.float32)

	def find(self, p):
		out, far = np.zeros(len(p), np.float32), np.full(len(p), 1e6, np.float32)
		inside = np.flatnonzero((p[:, 0] >= self.first) & (p[:, 0] <= self.last))
		m = self.at.shape[1]
		for a in range(0, len(inside), 1 << 17):
			k = inside[a : a + (1 << 17)]
			q = np.stack([np.abs(p[k, 1]), p[k, 2]], -1).astype(np.float32)
			t = (p[k, 0] - self.first).astype(np.float32)
			i = np.clip(t.astype(np.int32), 0, len(self.s) - 2)
			t = (t - i)[:, None]
			row = lambda j: self.at[i, j] * (1 - t) + self.at[i + 1, j] * t
			step = max(m // 24, 1)
			coarse = np.arange(0, m, step)
			d = np.stack([((row(j) - q) ** 2).sum(-1) for j in coarse], 1)
			near = coarse[d.argmin(1)]
			best, along = np.full(len(k), 1e12, np.float32), np.zeros(len(k), np.float32)
			for o in range(-step - 1, step + 1):
				j = np.clip(near + o, 0, m - 2)
				u, w = row(j), row(j + 1)
				way = w - u
				x = np.clip(((q - u) * way).sum(-1) / np.maximum((way * way).sum(-1), 1e-9), 0, 1)
				gap = ((u + way * x[:, None] - q) ** 2).sum(-1)
				take = gap < best
				best[take] = gap[take]
				v = [self.v[i, n] * (1 - t[:, 0]) + self.v[i + 1, n] * t[:, 0] for n in (j, j + 1)]
				along[take] = (v[0] + (v[1] - v[0]) * x)[take]
			out[k], far[k] = along, np.sqrt(best)
		return out, far


class Painter:
	# paint(): what blend.py's Dress asks: places in Blender's metres to colour and (roughness, metalness)
	MAKERS = {"top": lambda s, _: top(s), "front": lambda s, _: front(s), "cowl": lambda s, _: cowl(s), "wing": wing, "fin": fin, "tail": tail, "stern": stern}

	def __init__(self, model):
		self.model = model     # build.py's Frame
		self.skins = {k: Unrolled(k) for k in SKINS}
		self.made = {}
		self.flat = {"wing": Sheet(X.WING), "fin": Sheet(X.FIN), "tail": Sheet(X.TAIL)}

	def chart(self, name, side, face=True):
		# Drawn when first asked for, and let go when another part of the jet is painted
		key = name, side, face
		if key not in self.made:
			keep = ("wing", "tail", "fin") if name in ("wing", "tail", "fin") else ("top", "front", "cowl", "stern")
			self.made = {k: v for k, v in self.made.items() if k[0] in keep}
			self.made[key] = self.MAKERS[name](side, face)
		return self.made[key]

	def paint(self, where, finish, names, island, islands, texel, sheet):
		out, sheen = np.empty((len(where), 3), np.float32), np.empty((len(where), 2), np.float32)
		for a in range(0, len(where), 1 << 19):
			k = slice(a, a + (1 << 19))
			out[k], sheen[k] = self.piece(self.model.working(where[k]), finish[k], names, island[k], islands, texel / 25.4)
		return out, sheen

	def piece(self, p, finish, names, island, islands, texel):
		colour = np.array([COLOURS[n][:3] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		painted = np.flatnonzero(finish == names.index("paint")) if "paint" in names else np.zeros(0, int)
		if len(painted):
			colour[painted] = self.skin(p[painted], island[painted], islands, texel)
		self.aboard(p, colour, finish, names, texel)
		self.hung(p, colour, finish, names)
		return self.worn(p, colour, surface, finish, names)

	def skin(self, p, island, islands, texel):
		KINDS = (("fin", "rudder"), ("wing", "leading", "flaperon", "aileron"), ("tailplane",), ("boom", "skirt"), ("bulge",), ("beam", "keel"), ("lip", "diverter"))
		kind = np.array([next((i + 1 for i, k in enumerate(KINDS) if n.startswith(k)), 0) for n in islands])[island]
		colour = np.tile(np.array(BASE, np.float32), (len(p), 1))

		def lay(k, c, u, v):
			if len(k):
				inside = (u > c.u0) & (u < c.u0 + (c.width - 2) * c.mm) & (v >= c.v0) & (v < c.v0 + (c.height - 2) * c.mm)
				colour[k[inside]] = c.sample(u[inside], v[inside], texel)[0]

		for side in (1, -1):
			mine = p[:, 1] * side >= 0
			y = np.abs(p[:, 1])
			for number, name in ((1, "fin"), (2, "wing"), (3, "tail")):
				k = np.flatnonzero((kind == number) & mine)
				if len(k):
					along, off = (p[k, 2], y[k]) if name == "fin" else (y[k], p[k, 2])
					over = off > self.flat[name].middle(along, p[k, 0])
					for face in (True, False):
						j = over == face
						if j.any():
							lay(k[j], self.chart(name, side, face), p[k[j], 0], along[j])
			k = np.flatnonzero((kind == 5) & mine)
			if len(k):
				lay(k, self.chart("wing", side, False), p[k, 0], y[k])
			for i in np.unique(island[(kind == 4) & mine]):
				k = np.flatnonzero((island == i) & mine)
				lay(k, self.chart("stern", side, not islands[i].startswith(("boom.low", "skirt.cowl"))), p[k, 0], y[k])
		colour[kind == 6] = np.array(BASE) * 1.03
		colour[kind == 7] = EDGE
		k = np.flatnonzero(kind == 0)
		if len(k):
			best, name, along = np.full(len(k), 1.2, np.float32), np.full(len(k), -1), np.zeros(len(k), np.float32)
			for i, skin in enumerate(self.skins.values()):
				v, far = skin.find(p[k])
				take = far < best - 0.01
				best[take], name[take], along[take] = far[take], i, v[take]
			for i, sheet_ in enumerate(self.skins):
				for side in (1, -1):
					j = np.flatnonzero((name == i) & (p[k, 1] * side >= 0))
					if len(j):
						lay(k[j], self.chart(sheet_, side), p[k[j], 0], along[j])
		return colour

	def aboard(self, p, colour, finish, names, texel):
		# Stripes on the receptacle's guides, folds in the pilot's clothes, streaks on the nozzles
		at = lambda n: np.flatnonzero(finish == names.index(n)) if n in names else np.zeros(0, int)
		k = at("stripe")
		if len(k):
			colour[k[(p[k, 0] + 0.6 * np.abs(p[k, 1])) % 4.4 < 2.2]] = (0.42, 0.030, 0.026)
		for n in ("suit", "vest", "glove"):
			k = at(n)
			if len(k):
				colour[k] *= (1 + 0.62 * (drawing.noise(p[k] * [1, 0.7, 1.5], 1.8, 3) - 0.5))[:, None]
		k = at("nozzle")
		if len(k):
			streak = drawing.noise(p[k] * [0.12, 1, 1], 1.6, 3) - 0.5
			band_ = drawing.noise(p[k] * [1, 0.05, 0.05], 5.0, 2) - 0.5
			q = p[k]
			row = np.abs((q[:, 0] - 612) % 16 - 8) < 0.11
			# the flaps' after half is another, greyer coat, met along a wavering dark line (dvids9954850, dvids9954806)
			line = 634.5 + 1.5 * np.sin(q[:, 1] * 0.72 + 0.9) + 0.8 * np.sin(q[:, 1] * 1.63)
			after = drawing.step(q[:, 0] - line, -0.12, 0.12)[:, None]
			colour[k] = colour[k] * (1 - after) + np.array([0.176, 0.174, 0.158]) * after
			colour[k] *= (1 + 0.5 * streak + 0.35 * band_ - 0.45 * row)[:, None]
			colour[k] *= (1 - 0.7 * np.exp(-((q[:, 0] - line) / 0.42) ** 2))[:, None]
			colour[k] *= (1 - 0.22 * drawing.step(q[:, 0], 640, 664))[:, None]

	def hung(self, p, colour, finish, names):
		# The tanks' joints, access covers and lifting bands, and the pylons' panels: read off dvids8645681 and dvids8645673
		if "tank" in names:
			k = np.flatnonzero(finish == names.index("tank"))
			x = (p[k, 0] - stores.NOSE[0]) + (p[k, 2] - stores.NOSE[2]) * stores.RISE
			up = p[k, 2] - stores.NOSE[2] - x * stores.RISE
			out = np.abs(p[k, 1]) - stores.OUT
			round_ = np.degrees(np.arctan2(up, np.abs(out)))
			shade = lambda where, tone, share: colour.__setitem__(k[where], colour[k[where]] * (1 - share) + np.array(tone) * share)
			for a in (21.7, 100.5, 186.0):
				shade(np.abs(x - a) < 0.09, LINE, 0.6)
			shade((np.abs(round_ - 47) < 0.35) & (x > 21.7) & (x < 100.5), LINE, 0.4)
			arc = np.radians(round_) * stores.girth(x)
			for a in stores.COVERS:
				u, v = x - a, np.sign(arc) * np.maximum(np.abs(arc) - 2.0, 0)          # an oval: two half rounds and what lies between
				r = np.hypot(u, v)
				shade(np.abs(r - 2.75) < 0.07, LINE, 0.7)
				line = np.where(np.abs(arc) < 2.0, arc, np.sign(arc) * (2.0 + 3.2 * np.arctan2(np.abs(v), np.abs(u))))
				shade((np.abs(r - 3.25) < 0.17) & (np.abs((line + 50) % 0.95 - 0.475) < 0.17), INK, 0.65)
			for a in stores.BANDS:
				shade((np.abs(x - a) < 0.55) & (round_ < 0) & (round_ > -78), INK, 0.8)
			shade((np.abs(round_ + 23) < 0.35) & (x > stores.BANDS[0]) & (x < stores.BANDS[1]), INK, 0.6)
		if "pylon" in names:
			k = np.flatnonzero(finish == names.index("pylon"))
			s, z = p[k, 0], p[k, 2]
			lines = [((420.2, -0.1), (428.2, -0.1), (428.0, -4.3), (420.0, -4.3), (420.2, -0.1)), ((422.5, -4.9), (429.5, -4.8)), ((412.5, 1.9), (418, 1.9)), ((380.6, -0.4), (385.7, -1.9), (380.4, -8.8)), ((474.2, 4.6), (474.1, 2.8))]
			for q in lines:
				for a, b in zip(q, q[1:]):
					a, way = np.array(a), np.subtract(b, a)
					t = np.clip(((s - a[0]) * way[0] + (z - a[1]) * way[1]) / (way @ way), 0, 1)
					j = k[np.hypot(s - a[0] - way[0] * t, z - a[1] - way[1] * t) < 0.1]
					colour[j] = colour[j] * 0.45 + np.array(LINE) * 0.55
			for a, b, r in ((421.5, -1.4, 0.35), (421.5, -2.9, 0.35), (427.0, -1.2, 0.35), (427.0, -2.7, 0.35)):
				colour[k[np.hypot(s - a, z - b) < r]] = PALE
			colour[k[(np.abs(s - 415.3) < 2.4) & (np.abs(z - 3.4) < 0.5)]] = INK

	def worn(self, p, colour, surface, finish, names):
		# Service: the coat uneven and rubbed, soot behind the engines, dust in the wells
		has = lambda n: finish == names.index(n) if n in names else np.zeros(len(p), bool)
		fresh = has("paint")
		mottle, grain = drawing.noise(p, 16.0, 4) - 0.5, drawing.noise(p, 0.42, 2) - 0.5
		streak = drawing.noise(p * [0.10, 1, 1], 2.2, 3) - 0.5
		tone = np.where(fresh, 1 + 0.16 * mottle + 0.035 * grain + 0.09 * streak, 1 + 0.16 * mottle + 0.10 * grain)
		rubbed = np.clip(drawing.noise(p * [0.5, 1, 1], 7.0, 4) * 3.4 - 2.05, 0, 1) * fresh
		tone = tone * (1 + 0.16 * rubbed)
		sooty = drawing.step(p[:, 0], 560, 640) * fresh * (np.abs(p[:, 1]) < 60) * (p[:, 2] < 32)
		out = colour * (tone * (1 - 0.14 * sooty * (0.8 + streak)))[:, None]
		for n, share in (("tyre", 0.16), ("bay", 0.10), ("wheel", 0.12), ("gear", 0.06)):
			k = has(n)
			if k.any():
				dirt = np.clip(drawing.noise(p[k], 2.8, 3) * 1.6 - 0.45, 0, 1) * share
				out[k] = out[k] * (1 - dirt[:, None]) + np.array([0.10, 0.088, 0.070]) * dirt[:, None]
		k = has("duct")
		if k.any():     # the ducts darken inward
			out[k] *= (1 - 0.86 * drawing.step(p[k, 0], 226, 330))[:, None]
		surface = surface.copy()
		k = has("frame")
		if k.any():     # the canopy's frame and handles, a foot from the pilot's eye: a pebbled coat, faded in patches and rubbed pale by gloves and helmets (how far is by eye, after the cockpit's own black)
			q = p[k]
			pebble, patch = drawing.noise(q, 0.10, 2) - 0.5, drawing.noise(q + 31, 3.4, 3) - 0.5
			scuff = np.clip((drawing.noise(q * [0.3, 1, 1] + 7, 0.55, 3) - 0.60) * 6, 0, 1) * np.clip((drawing.noise(q + 53, 4.6, 2) - 0.42) * 4, 0, 1)
			out[k] *= (1 + 0.45 * pebble + 0.55 * patch)[:, None]
			out[k] += (np.array([0.085, 0.082, 0.076]) - out[k]) * (0.4 * scuff)[:, None]
			surface[k, 0] += 0.16 * pebble - 0.12 * scuff
		surface[:, 0] += 0.10 * mottle + 0.04 * grain - 0.05 * rubbed
		return np.clip(out, 0, 1), np.clip(surface, 0.04, 1)


def dressed(model, small=False):
	# What each face wears, and how fine: two sheets for the skin, one for the bays and gear, one for the cockpit, and one for the
	# canopy's inside, which the pilot sees beside the cockpit's walls and the game lights as it does them (raptor.ts lining) (blend.py)
	import blend
	painter = Painter(model)
	SURFACE = ("wing", "flap_leading", "flaperon", "aileron", "tailplane", "rudder")

	def sheet_(part, island, finish):
		if finish in FLAT:
			return FLAT[finish]
		if part in ("cockpit", "pilot"):
			return "cockpit"
		if part.startswith(("tank_", "pylon_")):
			return "stores"
		if finish != "paint":
			return "lining" if part.startswith("canopy") else "fitting"
		return "wing" if part.startswith(SURFACE) or island.startswith("fin") else "paint"

	def share(island, finish):
		if finish == "paint" and re.search(r"\.edge\.\d+$|\.rim\.\d+\.\d+$", island):      # the doors' own edges and the bays' rims, long and narrow and out of sight
			return 0.3
		return {"duct": 0.30, "bay": 0.60, "liner": 0.35, "gap": 0.35, "dark": 0.30, "nozzle": 0.9, "frame": 2.2}.get(finish, 1.0)

	open_ = {"gear.nose": 1.0, "gear.main": 1.0, "gear.doors": 1.0, "canopy": 0.0} | {f"bay.{k}.{w}": 1.0 for k in ("main", "side") for w in ("left", "right")} | {"receptacle": 1.0, "gun": 1.0}
	away = {n: (np.eye(3), np.array([0, 0, -1000.0])) for n in model.vertices if n.startswith(("tank_", "pylon_"))}     # the clean jet takes no shade from what it seldom carries
	# a wing's outer half off, so that the ends it leaves are lit as they are seen
	parted = {n: (np.eye(3), np.array([0, 0, 1000.0])) for n in model.vertices if n.startswith(("wing_outer_", "flap_leading_outer_", "flaperon_outer_", "aileron_"))}
	sizes = (("paint", 8192), ("wing", 8192), ("fitting", 8192), ("cockpit", 4096), ("lining", 4096), ("stores", 4096))
	return blend.Dress("f22", {n: size // (4 if small else 1) for n, size in sizes}, sheet_, share, COLOURS, SURFACES, painter.paint, poses={None: away, "fitting": model.moved(open_) | away | parted, "stores": model.moved({"stores": 1.0}), "lining": away | {"pilot": (np.eye(3), np.array([0, 0, 1000.0]))}}, reaches={"lining": 1.6}, cuts={"lining": 0.4})     # the lining as its own pilot sees it, whose body is not drawn, and its shade from as far off as the cockpit's (cockpit/build.py)


if __name__ == "__main__":     # a look at the charts without Blender: OUT.jpg NAME SIDE [FACE]
	name, side = sys.argv[2], int(sys.argv[3])
	image = Painter.MAKERS[name](side, sys.argv[4:] != ["0"]).image
	if name == "fin":
		image = image.transpose(drawing.Image.FLIP_TOP_BOTTOM)
	image.thumbnail((1700, 1700))
	image.save(sys.argv[1], quality=90)
	print(image.size)
