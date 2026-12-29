# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Paints the stores: each finish's colour and shine with its unevenness, and what is lettered and stuck on it, drawn on a chart
# of each side of the store: stations along it, and up it the distance round its largest girth from its top. numpy and Pillow only.
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path[:0] = [str(Path(__file__).resolve().parent)]
import cluster  # noqa: E402
import dispenser  # noqa: E402
import finishes  # noqa: E402
import forms  # noqa: E402
import jammer  # noqa: E402
import launcher  # noqa: E402
import pens  # noqa: E402  the airframe's
import probe  # noqa: E402
import rack  # noqa: E402
import tank  # noqa: E402
import triple  # noqa: E402
from cockpit import chart  # noqa: E402

LETTERS = {"stencil": pens.FONTS["plain"], "label": pens.FONTS["narrow"]}
BRIDGED = set("0468ABDOPQR9")      # what a stencil needs bridges in
PIXEL = 0.0125      # inches, of a chart
TONES = {k: tuple(finishes.linear(c) for c in v) for k, v in {
	"seam": (38, 34, 26), "head": (44, 40, 31), "ink": (30, 29, 25), "black": (22, 22, 21), "white": (205, 206, 200), "paper": (216, 217, 213),
	"yellow": (233, 170, 28), "tape": (240, 178, 12), "print": (92, 94, 98), "steel": (150, 150, 146), "chip": (140, 138, 128), "red": (150, 34, 26), "film": (74, 74, 70), "crimson": (146, 28, 58), "tan": (176, 140, 84), "pen": (52, 48, 40),
}.items()}


def stencilled(text, height, spacing=1.12):
	# A line of stencil letters as a mask, its picture and the inches one of its pixels stands for
	size = 160
	face = ImageFont.truetype(LETTERS["stencil"], size)
	top, bottom = face.getbbox("H")[1], face.getbbox("H")[3]
	widths = [face.getlength(c) * spacing for c in text]
	picture = Image.new("L", (int(sum(widths)) + 20, bottom - top + 80), 0)
	d, x = ImageDraw.Draw(picture), 10
	for c, w in zip(text, widths):
		d.text((x, 40 - top), c, fill=255, font=face)
		if c in BRIDGED:
			middle = x + face.getlength(c) * (0.53 if c != "4" else 0.42)
			d.rectangle([middle - size * 0.045, 0, middle + size * 0.045, picture.height], fill=0)
		x += w
	return picture, height / (bottom - top)


def blocks(w=0.67, p=0.165, c=0.17, i=0.10, low=0.40, high=0.57, stub=0.27):
	# Square cut figures as dvids722246 has them, a height of 1: {figure: (width, what is filled, what is cleared from it)}; w
	# wide, in strokes p broad, their corners cut by c outside and i inside, a bar from low to high
	ring = lambda a, b, d, e, k: [(a + k, d), (b - k, d), (b, d + k), (b, e - k), (b - k, e), (a + k, e), (a, e - k), (a, d + k)]
	return {
		"0": (w, [ring(0, w, 0, 1, c)], [ring(p, w - p, p, 1 - p, i)]),
		"5": (w, [[(0, 1 - p), (w, 1 - p), (w, 1), (0, 1)], [(0, low), (p, low), (p, 1), (0, 1)], [
			(0, high), (w - c, high), (w, high - c), (w, c), (w - c, 0), (c, 0), (0, c), (0, stub), (p, stub), (p, p + i), (p + i, p), (w - p - i, p), (w - p, p + i),
			(w - p, low - i), (w - p - i, low), (0, low)]], []),
		"6": (w, [ring(0, w, 0, 1, c)], [ring(p, w - p, p, low, i), [
			(p, high), (p, 1 - p - i), (p + i, 1 - p), (w - p - i, 1 - p), (w - p, 1 - p - i), (w - p, 1 - stub), (w + 1, 1 - stub), (w + 1, high - c - 1), (w, high - c), (w - c, high)]]),
		"-": (w / 2, [[(0, low), (w / 2, low), (w / 2, high), (0, high)]], []),
		"A": (w, [[(0, 0), (p * 1.05, 0), (w / 2, 0.75), (w - p * 1.05, 0), (w, 0), (w / 2 + p / 2, 1), (w / 2 - p / 2, 1)], [(0.1, 0.17), (w - 0.1, 0.17), (w - 0.1, 0.17 + p), (0.1, 0.17 + p)]], []),
	}


def blocked(text, height, gap=0.13):
	# A line of them as `stencilled` gives one
	size, x, figures = 400, 0.1, blocks()
	picture = Image.new("L", (int(size * (sum(figures[k][0] + gap for k in text) + 0.2)), int(size * 1.2)), 0)
	d = ImageDraw.Draw(picture)
	for k in text:
		wide, filled, cleared = figures[k]
		for run, tone in [(q, 255) for q in filled] + [(q, 0) for q in cleared]:
			d.polygon([((x + min(u, wide)) * size, (1.1 - v) * size) for u, v in run], fill=tone)
		x += wide + gap
	return picture, height / size


class Side:
	# One side of a store: marks at a station and so many degrees round from its top, lettering the way a man beside it reads it
	def __init__(self, low, high, girth, port, tones=TONES, pixel=PIXEL):
		self.round = girth * math.pi / 180      # inches a degree
		self.layer = pens.Layer(low, high, -181 * self.round, 1 * self.round, pixel, tones)
		self.pen = pens.Pen(self.layer, "left" if port else "right")
		self.port = port

	def at(self, station, degrees):
		return (station, -degrees * self.round)

	def box(self, stations, degrees, tone, alpha=1.0, radius=0.0):
		(a, b), (c, d) = stations, degrees
		self.pen.fill(chart.box(a, b, -d * self.round, -c * self.round, radius), tone, alpha)

	def stencil(self, text, stations, degrees, height, tone="ink", alpha=0.85, drawn=stencilled):
		# Lettered between two stations, its middle at a height round the side
		picture, scale = drawn(text, height)
		left, _, right, _ = picture.getbbox()
		k = (stations[1] - stations[0]) / ((right - left) * scale)
		self.pen.mask(picture, self.at(sum(stations) / 2, degrees), picture.width * scale * k, picture.height * scale, tone, alpha)

	def words(self, text, station, degrees, height, wide=None, tone="black", alpha=0.95, turn=0):
		self.pen.text(text, self.at(station, degrees), height, wide, tone, alpha, turn, "narrow")

	def printed(self, stations, degrees, rows, tone="print", alpha=0.75, seed=1):
		# Lines of print too small to read
		rng = np.random.default_rng(seed)
		(a, b), (c, d) = stations, degrees
		for v in np.linspace(c, d, rows):
			x = a
			while x < b - 0.12:
				long = min(rng.uniform(0.15, 0.6), b - x)
				self.pen.line([self.at(x, v), self.at(x + long, v)], 0.075, tone, alpha)
				x += long + 0.1


class Wall(Side):
	# One side of a rack, looked at square: marks at a station and a height
	def __init__(self, low, high, foot, top, port, tones=TONES):
		self.layer = pens.Layer(low, high, foot, top, PIXEL, tones)
		self.pen = pens.Pen(self.layer, "left" if port else "right")
		self.port = port

	def at(self, station, level):
		return (station, level)

	def box(self, stations, levels, tone, alpha=1.0, radius=0.0):
		self.pen.fill(chart.box(*stations, *sorted(levels), radius), tone, alpha)


def body(kind, port):
	# The dispenser's side
	marks = cluster.LAYOUT["marks"]
	s = Side(4.4, 76.6, 7.8, port)
	a, b = marks["band"]
	s.box((a, b), (-1, 181), "yellow")
	joint = cluster.LAYOUT["joint"]
	s.pen.line([s.at(joint, -1), s.at(joint, 181)], 0.085, "seam", 0.9)
	pockets, cuts = cluster.LAYOUT["pockets"], cluster.LAYOUT["cuts"]
	for at in pockets["ports"]:
		if (at > 0) == port:
			v = s.at(pockets["station"], abs(at))
			s.pen.fill(chart.ellipse(*v, 0.42, 0.27), "seam", 0.95)
			s.pen.fill(chart.ellipse(v[0] - 0.08, v[1], 0.17, 0.17), "steel", 0.8)
	for at in cuts["ports"]:
		if (at > 0) == port or at == 180:
			low, high = cuts["from"], cuts["to"]
			u, v = s.at(low, abs(at))
			s.pen.fill([(low, v - 0.30), (high, v - 0.05), (high, v + 0.05), (low, v + 0.30)], "black", 0.95)
			s.pen.line([s.at(4.6, abs(at)), (joint, v)], 0.05, "seam", 0.7)
	for round_, first, last, pitch in marks["rows"]:
		at = np.arange(first, last, pitch)
		s.pen.heads([s.at(x, round_) for x in at], 0.24, "head", 0.72)
		s.pen.heads([(x + 0.05, -round_ * s.round - 0.07) for x in at], 0.12, "chip", 0.3)
	station, high, low = marks["gravity"]
	for c, d in ((high, high + 13), (low - 13, low)):
		s.box((station - 0.16, station + 0.16), (c, d), "yellow")
	s.words("CG", station, (high + low) / 2, 0.75, 1.0, "yellow")
	words = WORDS[kind]
	if port:
		for k, text in enumerate(words["black"]):
			s.stencil(text, (18.7, 18.7 + 0.462 * len(text)), 33.5 + 5.55 * k, 0.5, "ink", 0.78)
		s.stencil(words["white"][0], (9.9, 15.2), 63, 0.95, "white", 0.92)
		s.stencil(words["white"][1], (18.6, 24.6), 75, 0.85, "white", 0.92)
		for stations in ((41.0, 45.0), (46.2, 50.2)):
			s.box(stations, (8, 36), "paper")
			s.printed((stations[0] + 0.3, stations[1] - 0.3), (15, 33.5), 6, seed=int(stations[0]))
		s.box((43.2, 47.3), (42, 50), "paper")
		s.words("CAUTION", 45.25, 43.8, 0.24, 1.3)
		s.printed((43.5, 47.0), (46, 48.4), 2, seed=5)
	else:
		s.box((9.0, 13.0), (48.2, 51.6), "paper")
		s.words("FUZE SAFING PIN", 11.1, 49.9, 0.26, 2.7)
		s.pen.line([s.at(9.36, 49.9), s.at(9.12, 49.9)], 0.05, "black")
		s.pen.fill([s.at(9.1, 49.9), s.at(9.24, 49.2), s.at(9.24, 50.6)], "black")
		s.pen.disc(s.at(6.9, 67), 0.33, "seam")
		s.pen.disc(s.at(6.9, 67), 0.25, "red", 1.0)
		s.box((8.7, 12.8), (30.0, 38.2), "paper")
		for k, text in enumerate(("OPTION LANYARD", "EXTRACTION SETS", "FUZE IN PROXIMITY OPTION")):
			s.words(text, 10.75, 31.8 + 2.35 * k, 0.21, 0.145 * len(text))
		s.box((43.2, 47.3), (50, 58), "paper")
		s.words("CAUTION", 45.25, 51.8, 0.24, 1.3)
		s.printed((43.5, 47.0), (54, 56.4), 2, seed=5)
		for n, stations in enumerate(((25.6, 28.2), (31.0, 33.6), (59.5, 62.5), (64.0, 66.2), (68.0, 71.0))):
			s.box(stations, (24.5, 30.5), "paper")
			s.printed((stations[0] + 0.2, stations[1] - 0.2), (26, 29), 3, seed=20 + n)
	return s.layer


def tail(kind, port):
	s = Side(76.3, 92.6, 7.8, port)
	if cluster.guided(kind):
		if port:
			s.stencil("06/24", (78.2, 80.6), 75.0, 0.62, "ink", 0.7)
			s.box((77.75, 81.65), (77.6, 87.0), "paper", 1.0, 0.25)
			s.words("WARRANTED", 79.7, 80.3, 0.46, 3.2)
			s.words("ITEM UNTIL", 79.7, 84.6, 0.46, 2.9)
			s.box((83.85, 87.0), (79.0, 98.0), "tape", 1.0, 0.1)
			s.box((83.92, 86.93), (79.6, 85.4), "black")
			s.words("WARNING", 85.42, 82.6, 0.52, 2.4, "tape")
			s.words("EXPLOSIVE DEVICE", 85.42, 89.0, 0.30, 1.9)
			s.words("DO NOT GRAB OR HOLD", 85.42, 94.2, 0.30, 2.4)
			for k, text in enumerate(("SERIAL NO 8640C", "PART NO P23646", "LOT 6-10761")):
				s.words(text, 79.6, 114.3 + 3.2 * k, 0.24, 0.17 * len(text), "pen", 0.8)
		s.box((77.6, 82.2), (93.4, 111.4), "tape", 1.0, 0.1)
		s.box((77.68, 82.12), (94.0, 100.0), "black")
		s.words("WARNING", 79.9, 97.0, 0.6, 3.1, "tape")
		for k, text in enumerate(("SPRING LOADED FINS", "WILL SNAP OUT WHEN", "LANYARD IS PULLED")):
			s.words(text, 79.9, 102.4 + 3.1 * k, 0.29, 0.135 * len(text))
	else:
		s.box((77.55, 80.4), (69.6, 110.4), "tape")
		s.box((79.45, 80.32), (70.2, 109.8), "black")
		s.words("WARNING", 79.88, 90, 0.52, 4.0, "tape", 1.0, -90 if port else 90)
		for k, text in enumerate(("SPRING LOADED FINS WILL", "SNAP OUT WHEN STRAP", "IS RELEASED")):
			s.words(text, 79.08 - 0.45 * k, 90, 0.26, 0.17 * len(text), "black", 0.95, -90 if port else 90)
	return s.layer


# the serial numbers are made up, and the CBU-105's white ones
WORDS = {
	"cbu87": {"black": ("PART NO. 8563690-34", "DISPENSER AND BOMB ACFT: CBU-87B/B", "NSN 1325-01-165-7892", "LOT: AJK87K105-007", "WEIGHT: 950 LB", "SERIAL NO: 907415 FSCM 18894"), "white": ("9962H05", "AJ87007")},
	"cbu97": {"black": ("PART NUMBER 1234100-35", "DISPENSER AND BOMB, AIRCRAFT", "CBU-97B/B", "NSN 1325-01-394-0129", "LOT: AVR97A012-001", "WEIGHT: 920 LB", "SERIAL NO: 0972113107 MFG CAGE 18894"), "white": ("C042A-097", "PF00317")},
	"cbu103": {"black": ("PART NO. 8563690-34", "DISPENSER AND BOMB ACFT: CBU-103B/B", "NSN 1325-01-445-4310", "LOT: AJK92B017-012", "WEIGHT: 934 LB", "SERIAL NO: 004117 FSCM 18894"), "white": ("C038B-064", "AJ92012")},
	"cbu105": {"black": ("PART NUMBER 1234100-39", "DISPENSER AND BOMB, AIRCRAFT", "CBU-105B/B", "NSN 1325-01-456-4828/EA89", "LOT: AVR04A012-001", "WEIGHT: 947 LB", "SERIAL NO: 9471206835 MFG CAGE 18894"), "white": ("C987B-346", "PF90271")},
}
MARKED = {"case": body, "casting": tail, "rib": tail}      # the rib runs under the labels


def beam(kind, port):
	# A rack's beam and its fairings, off the drawing: the joint behind the nose, the sleeve's edge, its hand hole and its slot
	d = rack.D
	x, y = (lambda *v: [float(rack.station(q)) for q in v]), (lambda *v: [float(rack.level(q)) for q in v])
	s = Wall(0, 67.5, -10, 0.2, port)
	path = lambda points: [(float(rack.station(a)), float(rack.level(b))) for a, b in points]
	joint, aft, foot = d["joint"], d["front"], d["adapter"]
	s.pen.line(path([(joint, 145), (joint, 612)]), 0.07, "seam", 0.95)
	s.pen.line(path([(aft, 145), (aft, 226), (1262, 230), (1250, 240), (1250, 262), (1262, 268), (aft, 270), (aft, 545), (1278, foot), (joint, foot)]), 0.06, "seam", 0.9)
	a, c, high, low = d["pocket"]
	s.box(x(a, c), y(high, low), "black", 0.95, 0.55)
	s.pen.line(path([(a + 6, 197), (c - 6, 197)]), 0.05, "head", 0.9)
	s.pen.fill(path([(1130, 252), (1150, 238), (1165, 240), (1190, 238), (1210, 252), (1192, 268), (1150, 268)]), "seam", 0.95)
	for at in (1010, 1040):
		for level in (166, 196, 226):
			s.pen.disc(path([(at, level)])[0], 0.05, "head")
	s.stencil(SERIAL[kind], x(700, 925), y(248)[0], 1.55, "ink", 0.85)
	s.printed(x(1335, 1385), y(430, 470), 4, "ink", 0.6, 3)
	s.printed(x(2620, 2700), y(420, 480), 5, "ink", 0.6, 4)
	s.printed(x(3190, 3260), y(338, 352), 2, "ink", 0.6, 11)
	return s.layer


def units(kind, port):
	# The ejector units' own print, on the lower one's sides and on a shoulder's as the same view sees it
	x, y = (lambda *v: [float(rack.station(q)) for q in v]), (lambda *v: [float(rack.level(q)) for q in v])
	s = Wall(20, 47, -16.2, 0.2, port)
	s.printed(x(1530, 1640), y(690, 722), 4, "ink", 0.65, 6)
	s.printed(x(2300, 2400), y(690, 735), 5, "ink", 0.65, 7)
	s.printed(x(1540, 1620), y(190, 215), 3, "ink", 0.65, 8)
	s.printed(x(2310, 2400), y(195, 225), 4, "ink", 0.65, 9)
	s.printed(x(1862, 1957), y(277, 297), 3, "black", 0.8, 10)
	return s.layer


SERIAL = {"ter9a": "2736"}      # guessed: a rack's own number, as those of dvids1969626 and dvids1969627 are stencilled
NUMBERS = {"left": "538", "right": "721"}      # made up, where dvids8174612 shows a launcher's own
SCRIBED = {"fairing": "beam", "beam": "beam", "tail": "beam", "unit": "units"}


def flat(kind, under):
	# The twin launcher from below or above, as whoever looks at that side sees it: stations across, port up the sheet
	q, s = launcher.P, Wall(-0.5, 91.5, -12.4, 12.4, under)
	half, (low, high) = q["adapter"]["half"], q["adapter"]["bevel"]
	first, last, a, b = q["adapter"]["from"], q["adapter"]["to"], q["rail"], q["end"]
	outer = 11.8 - q["band"]
	for way in (-1, 1):
		# the launchers' own joints: behind the nose, along the rail, beside the adapter
		s.pen.line([(a, way * 6.5), (a, way * 11.9)], 0.07, "seam", 0.9)
		s.pen.line([(a, way * outer), (b, way * outer)], 0.05, "seam", 0.9)
		s.pen.line([(first, way * half), (last, way * half)], 0.16, "seam", 0.95)
		s.pen.line([(q["step"][0] - 9, way * 6.6), (q["step"][0] - 9, way * outer)], 0.04, "seam", 0.6)
		word = NUMBERS["left" if way > 0 else "right"]
		if under:
			s.stencil(word, q["stencil"], way * 8.4, 2.3, "black", 0.8)
			s.box(q["label"], (way * 7.6, way * 9.3), "paper", 0.55, 0.05)
			s.printed((q["label"][0] + 0.3, q["label"][1] - 0.3), sorted((way * 7.9, way * 9.0)), 5, "ink", 0.5, 4 + way)
			s.box(q["dark"], (way * 8.4, way * 9.6), "ink", 0.8, 0.05)
			s.pen.line([(12.2, way * 7.1), (13.4, way * 7.1)], 0.05, "ink", 0.6)
		else:
			s.box((45.3, 49.7), (way * 7.6, way * 9.0), "paper", 0.5, 0.05)
			s.printed((45.6, 49.4), sorted((way * 7.8, way * 8.8)), 4, "ink", 0.5, 8 + way)
	if under:
		for x in (low, high, high + 2.8):
			s.pen.line([(x, -half), (x, half)], 0.06, "seam", 0.9)
		s.printed((30.0, 32.6), (-1.5, 1.2), 5, "ink", 0.6, 12)
		s.printed((79.8, 81.6), (-1.2, 1.2), 4, "ink", 0.6, 13)
		s.printed((52.0, 54.4), (-5.0, -3.9), 3, "ink", 0.5, 14)
	return s.layer


def tube(kind, port):
	# The flare dispenser's side: its labels, its door's seam, the rivets of its strengthened plate and its number
	q, door = dispenser.D["marks"], dispenser.D["door"]
	s = Side(5.9, 94.2, dispenser.RADIUS, port)
	low, high, pitch, rows = q["rivets"]
	for degrees in rows:
		s.pen.heads([s.at(x, degrees) for x in np.arange(low, high, pitch)], 0.2, "head", 0.6)
	(a, b), (c, e) = (door["from"], door["to"]), door["round"]
	outline = chart.box(a, b, -e * s.round, -c * s.round, 0.9)
	s.pen.line([*outline, outline[0]], 0.07, "seam", 0.9)
	inner = np.concatenate([[(x, v) for x in np.arange(a + 0.9, b - 0.5, 1.45) for v in (c + 2.6, e - 2.6)], [(x, v) for v in np.arange(c + 10, e - 6, 11.5) for x in (a + 0.32, b - 0.32)]])
	s.pen.heads([s.at(x, v) for x, v in inner], 0.17, "head", 0.6)

	def label(name):
		(x, y), (u, v) = q[name]
		s.box((x, y), (u, v), "paper", 1.0, 0.12)
		return (x + y) / 2, (u + v) / 2, y - x, v - u
	x, u, long, tall = label("warning")
	(a, b), (c, e) = q["warning"]
	edge = chart.box(a + 0.1, b - 0.1, -(e - 0.8) * s.round, -(c + 0.8) * s.round, 0.1)
	s.pen.line([*edge, edge[0]], 0.05, "crimson", 0.9)
	s.printed((a + 0.4, b - 0.4), (c + 3.5, c + 12), 6, "crimson", 0.75, 21)
	k = 1 if port else -1      # which way the reader's right lies: an arrow stands there
	s.words("WARNING", x - 0.35 * k, e - 5, 0.62, 3.0, "crimson")
	s.pen.line([s.at(x + k * 1.75, e - 7.5), s.at(x + k * 2.2, e - 2.8)], 0.08, "crimson")
	s.pen.fill([s.at(x + k * 2.32, e - 1.8), s.at(x + k * 1.98, e - 3.2), s.at(x + k * 2.38, e - 3.8)], "crimson")
	for name, turn in (("locked", 0), ("locked_below", 180)):
		x, u, long, tall = label(name)
		up = 1 if turn == 0 else -1
		s.box((x - long / 2 + 0.14, x + long / 2 - 0.14), (u - 1.2 * up - 1.7, u - 1.2 * up + 1.7), "crimson")
		s.words("LOCKED", x, u - 1.2 * up, 0.3, 1.4, "white", 0.95, turn)
		s.printed((x - long / 2 + 0.25, x + long / 2 - 0.25), sorted((u + 2.4 * up, u + 3.8 * up)), 2, "crimson", 0.7, 22)
	(a, b), (c, e) = q["loaded"]
	for i, (x0, x1) in enumerate(((a, (a + b) / 2 - 0.1), ((a + b) / 2 + 0.1, b))):
		s.box((x0, x1), (c, e), "paper", 1.0, 0.1)
		x = (x0 + x1) / 2
		s.box((x0 + 0.12, x1 - 0.12), (c + 1, c + 5.4), "crimson")
		s.words("LOADED", x, c + 3.2, 0.26, 1.35, "white")
		s.pen.fill([s.at(x + dx, c + 7 + dv) for dx, dv in ((0.15, 0), (-0.35, 4.2), (-0.02, 3.9), (-0.2, 7.2), (0.38, 2.9), (0.05, 3.1))], "crimson")
	for name, seed in (("aft", 31), ("fore", 32)):
		(a, b), (c, e) = q[name]
		s.box((a, b), (c, e), "paper", 0.96, 0.15)
		s.printed((a + 0.5, b - 0.5), (c + 5, e - 3), 7, "ink", 0.7, seed)
	stations, degrees, height = q["number"]
	s.stencil("056-A", stations, degrees, height, "black", 0.92, blocked)
	return s.layer


def case(kind, port):
	# The flare's case, lettered along one side
	q = dispenser.F["marks"]
	s = Side(-0.1, 36.1, dispenser.ROUND, port)
	if port:
		for k, text in enumerate(q["lines"]):
			long = 0.72 * q["height"] * len(text)
			s.stencil(text, (q["from"], q["from"] + long), 72 + 17 * k, q["height"], "ink", 0.85)
	at = dispenser.F["case"]["bright"]
	s.pen.line([s.at(at, -1), s.at(at, 181)], 0.05, "seam", 0.6)
	return s.layer


def round_side(kind, port):
	# A jammer pod's tube on one side: its joints, its number and its warnings
	q, x = jammer.P["marks"], lambda *v: [float(jammer.x(s)) for s in v]
	s = Side(0, jammer.LENGTH + 0.2, jammer.R + 0.1, port)
	for at in x(*q["joints"]):
		s.pen.line([s.at(at, -1), s.at(at, 181)], 0.06, "seam", 0.85)
	for low, high in jammer.P["bands"]:
		# a clamp's buckle: two slots beside its bolt, and the gap its ends leave
		a, b = x(low, high)
		for at in (0.36, 0.72):
			s.box((a + (b - a) * at - 0.13, a + (b - a) * at + 0.13), (100, 109), "black", 0.9, 0.12)
		s.box((a, b), (87.2, 88.4), "black", 0.85)
	for text, low, high, degrees, height, bold in q["letters"]:
		s.stencil(text, x(low, high), degrees, height, "black" if bold else "ink", 0.93 if bold else 0.8)
	for low, high, over, under, rows in q["prints"]:
		s.printed(x(low, high), (over, under), rows, "ink", 0.5, int(low * 10))
	station, degrees, radius = q["static"]      # the mark for parts a spark can harm
	middle = s.at(float(x(station)[0]), degrees)
	s.pen.ring(middle, radius, 0.14, "ink", 0.8)
	s.pen.line([(middle[0] - radius * 0.7, middle[1] - radius * 0.7), (middle[0] + radius * 0.7, middle[1] + radius * 0.7)], 0.14, "ink", 0.8)
	return s.layer


def tank_side(kind, port):
	# A drop tank on one side: its joints, the seam along its port side, where to lift it and its number
	q = tank.P["marks"]
	s = Side(-0.5, tank.LENGTH + 0.5, tank.R, port, pixel=0.03)
	for a, b in q["rings"]:
		s.box((a, b), (-1, 181), "film", 0.22)
		for at in (a, b):
			s.pen.line([s.at(at, -1), s.at(at, 181)], 0.14, "seam", 0.62)
	for at in q["welds"]:
		s.pen.line([s.at(at, -1), s.at(at, 181)], 0.16, "film", 0.4)
	for at in (tank.P["body"]["joints"][0], tank.P["body"]["joints"][-1]):
		s.pen.line([s.at(at, -1), s.at(at, 181)], 0.11, "seam", 0.6)
	if port:
		q_ = q["seam"]
		for t in q_["round"]:
			s.pen.line([s.at(q_["from"], t), s.at(q_["to"], t)], 0.13, "seam", 0.55)
		a, b, t = q_["nose"]
		s.pen.line([s.at(a, t), s.at(b, t)], 0.12, "film", 0.4)
		a, b, t, u = q_["tail"]
		s.pen.line([s.at(a, t), s.at(b, u)], 0.13, "seam", 0.4)
		text, a, b, t, height = q["number"]
		s.stencil(text, (a, b), t, height, "ink", 0.72)
	lift = q["lift"]
	near, far, over = lift["port" if port else "starboard"]
	for at in lift["at"]:
		s.box((at - lift["wide"] / 2, at + lift["wide"] / 2), (near, far), "black", 0.93, 0.05)
		words = lift["words"] if port else [(-b, -a) for a, b in lift["words"]][::-1]
		for text, (a, b) in zip(("LIFT", "HERE") if port else ("HERE", "LIFT"), words):
			for k, letter in enumerate(text if port else text[::-1]):      # spaced wide, each its own width; the starboard side reads forward
				s.words(letter, at + a + 0.5 + k * (b - a - 1.0) / (len(text) - 1), over, lift["height"], None, "ink", 0.85)
	for at, t in q["plugs"]:
		s.pen.disc(s.at(at, t), 0.24, "seam", 0.8)
	for along, t in q["pads"]:
		at, w = tank.MIDDLE + along, 2.3
		d = w / s.round
		s.pen.line([s.at(at + u * w, t + v * d) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))], 0.09, "film", 0.5)
	return s.layer


def deep_side(kind, port):
	# What hangs under a jammer pod's tube, looked at square: its panels' seams, the hinge between box and canoe, the strips its
	# cradle takes it by, each with its arrow, and the prints on its panels
	q, x = jammer.P["marks"], lambda *v: [float(jammer.x(s)) for s in v]
	s = Wall(0, jammer.LENGTH + 0.2, -16, -2, port)
	box, canoe, aft = jammer.P["box"], jammer.P["box"]["canoe"], jammer.P["canoe"]
	first, last, long, step = q["hinge"]
	line, k = [], 0
	for a in np.arange(first, last, long):
		z = box["foot"] + (step if k % 2 else -step)
		line += [(float(jammer.x(max(a + 0.35, first))), z), (float(jammer.x(min(a + long - 0.35, last))), z)]
		k += 1
	s.pen.line(line, 0.07, "seam", 0.9)
	for at, top, foot in q["seams"]:
		s.pen.line([(float(jammer.x(at)), top), (float(jammer.x(at)), foot)], 0.06, "seam", 0.85)
	for at, top, high in q["arrows"]:
		at = float(jammer.x(at))
		s.words("CRADLE", at, top, 0.24, 1.0, "ink", 0.85)
		s.words("AREA", at, top - 0.36, 0.24, 0.75, "ink", 0.85)
		tip = top - 0.75
		s.pen.fill([(at, tip), (at + 0.62, tip - high * 0.55), (at + 0.3, tip - high * 0.55), (at + 0.3, tip - high), (at - 0.3, tip - high), (at - 0.3, tip - high * 0.55), (at - 0.62, tip - high * 0.55)], "black", 0.9)
	for at, z in q["panels"]:
		at = float(jammer.x(at))
		s.words("ACCESS PANEL", at, z, 0.27, 2.1, "ink", 0.6)
		s.words("TORQUE FASTENERS", at, z - 0.42, 0.2, 2.0, "ink", 0.5)
		s.words("23-25 IN LBS", at, z - 0.76, 0.2, 1.3, "ink", 0.5)
	for at, z, wide, high, lean in q["slots"]:
		at = float(jammer.x(at))
		s.pen.line([(at - lean / 2, z - high / 2), (at + lean / 2, z + high / 2)], wide, "black", 0.95)
	return s.layer


def back(kind):
	# A triple launcher's rail as whoever looks at its back sees it: stations across, the round's right up the sheet
	r, marks = triple.R, triple.LAYOUT["marks"]
	s = Wall(-0.5, 94, -3.2, 3.2, True)
	for x in (r["joint"], r["groove"], r["tail"]):
		s.pen.line([(x, -3), (x, 3)], 0.07 if x == r["groove"] else 0.045, "seam", 0.85)
	for x, word in marks["words"]:
		s.words(word, x, 0, marks["height"], None, "black", 0.85, -90)
	return s.layer


def plate(kind, port):
	# The side of its electronics box: a plate and its print
	a, b, low, high = triple.LAYOUT["marks"]["plate"]
	s = Wall(50, 78.5, -10.5, 0.2, port)
	s.box((a - 0.12, b + 0.12), (low - 0.12, high + 0.12), "ink", 0.7, 0.12)
	s.box((a, b), (low, high), "paper", 0.75, 0.08)
	s.printed((a + 0.3, b - 0.3), (low + 0.35, high - 0.3), 5, "ink", 0.75, 21)
	for x in (62.4, 71.8):
		s.printed((x, x + 1.6), (-2.4, -1.9), 2, "ink", 0.5, 22)
	return s.layer


class Paint:
	# The colour and surface of places on a cluster bomb; origin: the station its datum lies at
	def __init__(self, kind, origin):
		self.kind, self.origin, self.layers = kind, origin, {}

	def mark(self, p, n, words, texel, colour, surface):
		# What is lettered on a cluster bomb
		degrees = np.degrees(np.arctan2(-p[:, 1], p[:, 2]))      # to port
		for word, drawn in MARKED.items():
			for port in (True, False):
				k = np.flatnonzero((words == word) & ((degrees > 0) == port))
				if not len(k):
					continue
				if (word, port) not in self.layers:
					self.layers[word, port] = drawn(self.kind, port)
				self.lay(self.layers[word, port], k, p[k, 0], -np.abs(degrees[k]) * 7.8 * math.pi / 180, texel, colour, surface)

	@staticmethod
	def lay(layer, k, u, v, texel, colour, surface):
		tint, rough, solid = layer.sample(u, v, texel / 25.4)
		colour[k] += (tint - colour[k]) * solid[:, None]
		surface[k, 0] += (rough - surface[k, 0]) * solid
		surface[k, 1] *= 1 - solid

	def __call__(self, where, finish, names, island, islands, texel, sheet, facing):
		p = np.stack([-where[:, 0], -where[:, 1], where[:, 2]], -1) / forms.INCH + [self.origin, 0, 0]
		n = np.stack([-facing[:, 0], -facing[:, 1], facing[:, 2]], -1).astype(float)
		n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
		colours, surfaces = np.array([finishes.COLOURS[k] for k in names]), np.array([finishes.SURFACES[k] for k in names])
		colour, surface = colours[finish].copy(), surfaces[finish].copy()
		is_ = lambda *which: np.isin(finish, [names.index(k) for k in which if k in names])
		self.uneven(p, n, colour, surface, is_)
		words = np.array([i.split(".")[0] for i in islands])[island]
		self.mark(p, n, words, texel, colour, surface)
		return np.clip(colour, 0, 1), np.clip(surface, 0.05, 1)

	def uneven(self, p, n, colour, surface, is_):
		# A mottle on the paint with streaks along it, the casting's sand, and the film of the plated parts, which wanders in hue
		large, small, grain = chart.noise(p + 5, 11, 3) - 0.5, chart.noise(p + 9, 2.2, 3) - 0.5, chart.noise(p, 0.16, 2) - 0.5
		streak = chart.noise(p * [0.12, 1, 1], 1.1, 3) - 0.5
		olive, cast, film, metal = is_("olive", "cap"), is_("cast"), is_("chromate", "gold"), is_("steel", "screw", "lug", "brass", "bracket", "rim")
		shade = np.ones(len(p)) + 0.05 * grain
		shade += np.where(olive, 0.16 * large + 0.10 * small + 0.12 * streak, 0)
		shade += np.where(cast, 0.18 * large + 0.34 * small + 0.30 * grain, 0)
		shade += np.where(film, 0.22 * small + 0.20 * large, 0) + np.where(metal, 0.22 * small + 0.12 * grain, 0)
		colour *= np.maximum(shade, 0.2)[:, None]
		hue = np.where(film, np.clip(large * 1.6 + small * 0.8, -0.5, 0.5), 0)[:, None]
		colour *= 1 + hue * np.array([0.35, -0.12, -0.25])
		surface[:, 0] += np.where(cast, 0.22 * small, 0.10 * small + 0.06 * large)


class Rack(Paint):
	# A rack: its paint soiled and chipped, its bare parts greasy
	def mark(self, p, n, words, texel, colour, surface):
		for word, layer in SCRIBED.items():
			for port in (True, False):
				k = np.flatnonzero((words == word) & ((n[:, 1] < -0.2) if port else (n[:, 1] > 0.2)))
				if not len(k):
					continue
				if (layer, port) not in self.layers:
					self.layers[layer, port] = {"beam": beam, "units": units}[layer](self.kind, port)
				self.lay(self.layers[layer, port], k, p[k, 0], p[k, 2], texel, colour, surface)

	def uneven(self, p, n, colour, surface, is_):
		large, small, grain = chart.noise(p + 5, 9, 3) - 0.5, chart.noise(p + 9, 1.8, 3) - 0.5, chart.noise(p, 0.16, 2) - 0.5
		streak = chart.noise(p * [0.14, 1, 1], 0.9, 3) - 0.5
		painted, body, bare = is_("rack", "unit"), is_("unit"), is_("bright", "thread", "plug", "hose", "steel", "lug")
		shade = np.ones(len(p)) + 0.04 * grain
		shade += np.where(painted, 0.14 * large + 0.10 * small + 0.14 * streak, 0) + np.where(bare, 0.3 * small + 0.2 * grain, 0) + np.where(is_("arm"), 0.35 * small, 0)
		# oil and handling dirt, heaviest on what faces down and on the units
		film = np.clip((chart.noise(p * [0.35, 1, 1] + 31, 2.4, 3) - 0.52) * 4, 0, 1) * np.where(body, 1, 0.45) * (0.7 + 0.3 * np.clip(-n[:, 2], 0, 1)) * painted
		colour *= np.maximum(shade, 0.2)[:, None] * (1 - 0.45 * film[:, None] * np.array([0.92, 1.0, 1.12]))
		# paint gone in chips, to a darker primer
		chip = np.clip((chart.noise(p + 71, 0.42, 2) - 0.80) * 14, 0, 1) * np.clip((chart.noise(p + 13, 5.0, 2) - 0.42) * 5, 0, 1) * painted
		chip += np.clip((chart.noise(p + 47, 0.30, 2) - 0.74) * 12, 0, 1) * is_("arm") * 0.6
		chip = np.clip(chip, 0, 1)
		colour += (np.array([finishes.linear(v) for v in (134, 130, 118)]) - colour) * chip[:, None] * 0.75
		surface[:, 0] += 0.10 * small + 0.06 * large - 0.12 * film - 0.12 * chip
		surface[:, 1] += np.where(painted, 0.5 * chip, 0)


class Launcher(Rack):
	# The twin launcher: its broad sides lettered, its rail's black film rubbed through along the lips
	def mark(self, p, n, words, texel, colour, surface):
		q = launcher.hung(p, back=True)
		for under in (True, False):
			k = np.flatnonzero(np.isin(words, ("launcher", "adapter")) & ((n[:, 2] < -0.5) if under else (n[:, 2] > 0.5)))
			if not len(k):
				continue
			if under not in self.layers:
				self.layers[under] = flat(self.kind, under)
			self.lay(self.layers[under], k, q[k, 0], -q[k, 1], texel, colour, surface)

	def lips(self, p):
		return np.abs(launcher.hung(p, back=True)[:, 1]) > 11.45

	def uneven(self, p, n, colour, surface, is_):
		large, small, grain = chart.noise(p + 5, 9, 3) - 0.5, chart.noise(p + 9, 1.8, 3) - 0.5, chart.noise(p, 0.16, 2) - 0.5
		streak = chart.noise(p * [0.10, 1, 1], 0.9, 3) - 0.5
		painted, black, bare = is_("pale"), is_("rail"), is_("steel", "brass", "lug")
		shade = np.ones(len(p)) + 0.04 * grain + np.where(painted, 0.10 * large + 0.08 * small + 0.12 * streak, 0) + np.where(bare, 0.3 * small + 0.2 * grain, 0)
		# grime carried aft, heaviest under and along the adapter
		film = np.clip((chart.noise(p * [0.16, 1, 1] + 31, 2.2, 3) - 0.50) * 3.2, 0, 1) * np.where(n[:, 2] < -0.3, 0.8, 0.4) * painted
		colour *= np.maximum(shade, 0.2)[:, None] * (1 - 0.42 * film[:, None] * np.array([0.90, 1.0, 1.14]))
		chip = np.clip((chart.noise(p + 71, 0.42, 2) - 0.81) * 14, 0, 1) * np.clip((chart.noise(p + 13, 5.0, 2) - 0.44) * 5, 0, 1) * painted * 0.8
		colour += (np.array([finishes.linear(v) for v in (134, 130, 118)]) - colour) * chip[:, None] * 0.75
		# the hangers have rubbed the lips bright in long streaks
		lip = self.lips(p)
		rubbed = np.clip((chart.noise(p * [0.12, 1.6, 1.6] + 3, 0.7, 3) - 0.56) * 5, 0, 1) * lip * black
		colour += (np.array([finishes.linear(v) for v in (118, 118, 116)]) - colour) * rubbed[:, None] * 0.55
		surface[:, 0] += 0.10 * small + 0.06 * large - 0.10 * film - 0.10 * chip - 0.08 * rubbed
		surface[:, 1] += np.where(painted, 0.5 * chip, 0) + 0.3 * rubbed


class Triple(Launcher):
	# The triple Maverick launcher: lettered on its rails' backs, its bars rubbed by the rounds' shoes
	@staticmethod
	def held(p):
		# How far across its own rail and out from its round's axis each place is, and which way that rail lies
		out, up, across = np.zeros(len(p)), np.zeros((len(p), 3)), np.zeros(len(p))
		for side in triple.SIDES:
			rail = triple.Rail(side)
			k = (np.abs(p[:, 1]) < 5) if side == "centre" else p[:, 1] * rail.axis[1] > 5 * abs(rail.axis[1])
			across[k], out[k], up[k] = (p[k] - rail.axis) @ rail.right, (p[k] - rail.axis) @ rail.up, rail.up
		return across, out, up

	def lips(self, p):
		return self.held(p)[1] < triple.R["bars"]["up"][0] + 0.12

	def mark(self, p, n, words, texel, colour, surface):
		across, _, up = self.held(p)
		k = np.flatnonzero((words == "rail") & ((n * up).sum(1) > 0.6))
		if len(k):
			if "back" not in self.layers:
				self.layers["back"] = back(self.kind)
			self.lay(self.layers["back"], k, p[k, 0], across[k], texel, colour, surface)
		for port in (True, False):
			k = np.flatnonzero((words == "box") & ((n[:, 1] < -0.6) if port else (n[:, 1] > 0.6)))
			if not len(k):
				continue
			if port not in self.layers:
				self.layers[port] = plate(self.kind, port)
			self.lay(self.layers[port], k, p[k, 0], p[k, 2], texel, colour, surface)


class Dispenser(Rack):
	# The flare dispenser, soiled and rubbed to its primer low on its sides, and the flare by itself
	SIDES = {"suu25": (tube, ("skin", "strengthened"), dispenser.RADIUS), "luu2": (case, ("case",), dispenser.ROUND)}

	def mark(self, p, n, words, texel, colour, surface):
		drawn, worn, girth = self.SIDES[self.kind]
		degrees = np.degrees(np.arctan2(-p[:, 1], p[:, 2]))      # to port
		for port in (True, False):
			k = np.flatnonzero(np.isin(words, worn) & ((degrees > 0) == port))
			if not len(k):
				continue
			if port not in self.layers:
				self.layers[port] = drawn(self.kind, port)
			self.lay(self.layers[port], k, p[k, 0], -np.abs(degrees[k]) * girth * math.pi / 180, texel, colour, surface)

	def uneven(self, p, n, colour, surface, is_):
		if self.kind == "suu25":
			super().uneven(p, n, colour, surface, is_)
			# scraped along the ground crew's trolley, down to a tan primer
			(a, b), (c, d) = dispenser.D["marks"]["chips"]
			round_ = np.degrees(np.arctan2(np.abs(p[:, 1]), p[:, 2]))
			near = np.clip((p[:, 0] - a) / 4, 0, 1) * np.clip((b - p[:, 0]) / 4, 0, 1) * np.clip((round_ - c) / 8, 0, 1) * np.clip((d - round_) / 8, 0, 1)
			chip = np.clip((chart.noise(p * [0.55, 1, 1] + 17, 1.1, 3) - 0.60 + 0.06 * near) * 16, 0, 1) * near * is_("rack")
			colour += (np.array(TONES["tan"]) - colour) * chip[:, None] * 0.9
			# soot the flares' charges throw back over the after ring
			soot = np.clip((p[:, 0] - 90) / 6, 0, 1) * (0.25 + 0.5 * chart.noise(p + 3, 2.0, 3)) * is_("cast", "rack")
			colour *= 1 - 0.5 * soot[:, None]
			olive = is_("olive")
			colour *= (1 + np.where(olive, 0.3 * (chart.noise(p + 5, 3, 3) - 0.5), 0))[:, None]
			return
		small, grain, streak = chart.noise(p + 9, 1.4, 3) - 0.5, chart.noise(p, 0.12, 2) - 0.5, chart.noise(p * [0.08, 1, 1], 0.5, 3) - 0.5
		metal, cloth = is_("foil", "bore"), is_("nylon")
		shade = 1 + 0.04 * grain + np.where(metal, 0.10 * small + 0.10 * streak, 0) + np.where(cloth, 0.06 * small, 0)
		colour *= np.maximum(shade, 0.2)[:, None]
		surface[:, 0] += np.where(metal, 0.14 * small + 0.08 * streak, 0.04 * small)


class Jammer(Rack):
	# A jammer pod: its grey handled and soiled, its covers over its aerials glossy black
	SIDES = {"round": (round_side, ("tube", "door", "band")), "deep": (deep_side, ("box", "canoe", "aft"))}

	def mark(self, p, n, words, texel, colour, surface):
		degrees = np.degrees(np.arctan2(-p[:, 1], p[:, 2]))      # to port
		for word, (drawn, worn) in self.SIDES.items():
			for port in (True, False):
				k = np.flatnonzero(np.isin(words, worn) & ((degrees > 0) == port) & ((word == "round") | (np.abs(n[:, 1]) > 0.12)))
				if not len(k):
					continue
				if (word, port) not in self.layers:
					self.layers[word, port] = drawn(self.kind, port)
				v = -np.abs(degrees[k]) * (jammer.R + 0.1) * math.pi / 180 if word == "round" else p[k, 2]
				self.lay(self.layers[word, port], k, p[k, 0], v, texel, colour, surface)

	def uneven(self, p, n, colour, surface, is_):
		large, small, grain = chart.noise(p + 5, 11, 3) - 0.5, chart.noise(p + 9, 1.8, 3) - 0.5, chart.noise(p, 0.16, 2) - 0.5
		streak = chart.noise(p * [0.10, 1, 1], 0.9, 3) - 0.5
		painted, cover, bare = is_("pod", "shade"), is_("radome"), is_("bright", "steel", "lug", "chromate", "plug")
		shade = np.ones(len(p)) + 0.04 * grain + np.where(painted, 0.10 * large + 0.08 * small + 0.10 * streak, 0) + np.where(bare, 0.22 * small + 0.16 * grain, 0) + np.where(cover, 0.18 * large, 0)
		# what hands and straps leave, along its joints and where it lies in its cradle
		film = np.clip((chart.noise(p * [0.4, 1, 1] + 31, 2.6, 3) - 0.50) * 3.4, 0, 1) * np.where(n[:, 2] < -0.3, 0.75, 0.45) * painted
		colour *= np.maximum(shade, 0.2)[:, None] * (1 - 0.36 * film[:, None] * np.array([0.92, 1.0, 1.12]))
		chip = np.clip((chart.noise(p + 71, 0.42, 2) - 0.82) * 14, 0, 1) * np.clip((chart.noise(p + 13, 5.0, 2) - 0.46) * 5, 0, 1) * painted * 0.8
		colour += (np.array([finishes.linear(v) for v in (172, 174, 170)]) - colour) * chip[:, None] * 0.7
		surface[:, 0] += 0.08 * small + 0.05 * large - 0.10 * film - 0.10 * chip + np.where(cover, 0.10 * large + 0.05 * grain, 0)
		surface[:, 1] += np.where(painted, 0.5 * chip, 0)


class Tank(Rack):
	# A drop tank: the aircraft's grey, stained by fuel and rain and scuffed where it lies on its trolley
	def mark(self, p, n, words, texel, colour, surface):
		q = tank.hung(p, back=True)
		degrees = np.degrees(np.arctan2(-q[:, 1], q[:, 2]))      # to port
		for port in (True, False):
			k = np.flatnonzero(np.isin(words, ("nose", "fore", "middle", "aft", "tail")) & ((degrees > 0) == port))
			if not len(k):
				continue
			if port not in self.layers:
				self.layers[port] = tank_side(self.kind, port)
			self.lay(self.layers[port], k, q[k, 0], -np.abs(degrees[k]) * tank.R * math.pi / 180, texel, colour, surface)

	def uneven(self, p, n, colour, surface, is_):
		large, small, grain = chart.noise(p + 5, 16, 3) - 0.5, chart.noise(p + 9, 2.4, 3) - 0.5, chart.noise(p, 0.3, 2) - 0.5
		streak = chart.noise(p * [0.07, 1, 1], 1.0, 3) - 0.5
		painted, bare = is_("rack"), is_("bright", "steel", "lug")
		q = tank.hung(p, back=True)
		degrees = np.degrees(np.arctan2(-q[:, 1], q[:, 2]))
		shade = np.ones(len(p)) + 0.03 * grain + np.where(painted, 0.10 * large + 0.05 * small + 0.07 * streak, 0) + np.where(bare, 0.25 * small + 0.15 * grain, 0)
		# grime carried aft along its underside, and what has run down round the filler, the lugs and the joints
		low = np.clip(-n[:, 2] * 1.4 + 0.1, 0, 1)
		film = np.clip((chart.noise(p * [0.10, 1, 1] + 31, 2.6, 3) - 0.50) * 3.0, 0, 1) * (0.25 + 0.6 * low) * painted
		for a, b in tank.P["marks"]["rings"]:
			film += np.clip(1 - np.abs(q[:, 0] - (a + b) / 2) / 2.4, 0, 1) * np.clip((chart.noise(p + 17, 1.5, 3) - 0.40) * 3, 0, 1) * 0.35 * painted
		for a, b, c, d in tank.P["marks"]["scuffs"]:
			away = np.hypot((q[:, 0] - (a + b) / 2) / ((b - a) / 2), (degrees - (c + d) / 2) / ((d - c) / 2))
			film += np.clip(1.25 - away, 0, 1) * np.clip((chart.noise(q * [0.25, 1, 1] + 3, 0.8, 3) - 0.35) * 4, 0, 1) * 0.6 * painted
		film = np.clip(film, 0, 1)
		colour *= np.maximum(shade, 0.2)[:, None] * (1 - 0.34 * film[:, None] * np.array([0.90, 1.0, 1.14]))
		chip = np.clip((chart.noise(p + 71, 0.42, 2) - 0.83) * 14, 0, 1) * np.clip((chart.noise(p + 13, 6.0, 2) - 0.48) * 5, 0, 1) * painted * 0.7
		colour += (np.array([finishes.linear(v) for v in (134, 130, 118)]) - colour) * chip[:, None] * 0.7
		surface[:, 0] += 0.06 * small + 0.05 * large - 0.10 * film - 0.08 * chip
		surface[:, 1] += np.where(painted, 0.4 * chip, 0)


class Probe(Rack):
	# The refuelling probe: new paint, hardly soiled, a polished dome, and the dark patch on the tube behind its nozzle
	def mark(self, p, n, words, texel, colour, surface):
		surface[words == "dome", 0] = 0.09
		bare = np.isin(words, ("nozzle", "band"))      # its steel stands darker than the paint: dvids9707462
		colour[bare] *= 0.5
		surface[bare, 0] = 0.28 + 0.4 * (surface[bare, 0] - 0.4)
		q = p - probe.ELBOW
		along = q @ probe.AHEAD
		side, up = probe.across(probe.AHEAD)
		degrees = np.degrees(np.arctan2(q @ up, q @ side))
		(a, b), (c, d) = probe.P["nozzle"]["patch"]["along"], probe.P["nozzle"]["patch"]["turn"]
		away = np.maximum(np.abs(along - (a + b) / 2) / ((b - a) / 2), np.abs(degrees - (c + d) / 2 + (along - (a + b) / 2) * 6) / ((d - c) / 2))
		on = np.clip((1 - away) * 12, 0, 1) * np.isin(words, ("arm", "elbow", "collar"))
		colour += (np.array([finishes.linear(v) for v in (92, 95, 97)]) - colour) * 0.75 * on[:, None]
		surface[:, 0] -= 0.12 * on

	def uneven(self, p, n, colour, surface, is_):
		large, small, grain = chart.noise(p + 5, 12, 3) - 0.5, chart.noise(p + 9, 2.0, 3) - 0.5, chart.noise(p, 0.2, 2) - 0.5
		painted, bare = is_("rack"), is_("bright", "steel", "brass", "screw")
		shade = np.ones(len(p)) + 0.03 * grain + np.where(painted, 0.07 * large + 0.05 * small, 0) + np.where(bare, 0.22 * small + 0.16 * grain, 0)
		film = np.clip((chart.noise(p + 31, 2.4, 3) - 0.56) * 3.5, 0, 1) * painted      # hands and hoses
		colour *= np.maximum(shade, 0.2)[:, None] * (1 - 0.16 * film[:, None] * np.array([0.92, 1.0, 1.12]))
		surface[:, 0] += 0.06 * small + 0.04 * large - 0.08 * film


def painter(kind):
	return Probe if kind in probe.KINDS else Triple if kind in triple.KINDS else Tank if kind in tank.KINDS else Jammer if kind in jammer.KINDS else Rack if kind in rack.KINDS else Launcher if kind in launcher.KINDS else Dispenser if kind in dispenser.KINDS else Paint


if __name__ == "__main__":
	folder = Path(sys.argv[1])
	for kind in [k for k in sys.argv[2:] or rack.KINDS if k in rack.KINDS]:
		for word, drawn in {"beam": beam, "units": units}.items():
			for port in (True, False):
				layer = drawn(kind, port)
				solid = np.asarray(layer.solid)[..., None] / 255.0
				mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen("rack")) * (1 - solid)
				picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
				(picture if port else picture.transpose(Image.FLIP_LEFT_RIGHT)).save(folder / f"{kind}-{word}-{'port' if port else 'starboard'}.png")
	for kind in [k for k in sys.argv[2:] or jammer.KINDS if k in jammer.KINDS]:
		for word, (drawn, _) in Jammer.SIDES.items():
			for port in (True, False):
				layer = drawn(kind, port)
				solid = np.asarray(layer.solid)[..., None] / 255.0
				mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen("pod")) * (1 - solid)
				picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
				(picture if port else picture.transpose(Image.FLIP_LEFT_RIGHT)).save(folder / f"{kind}-{word}-{'port' if port else 'starboard'}.png")
	for kind in [k for k in sys.argv[2:] or tank.KINDS if k in tank.KINDS]:
		for port in (True, False):
			layer = tank_side(kind, port)
			solid = np.asarray(layer.solid)[..., None] / 255.0
			mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen("rack")) * (1 - solid)
			picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
			(picture if port else picture.transpose(Image.FLIP_LEFT_RIGHT)).save(folder / f"{kind}-{'port' if port else 'starboard'}.png")
	for kind in [k for k in sys.argv[2:] or triple.KINDS if k in triple.KINDS]:
		for word, layer in {"back": back(kind), "port": plate(kind, True), "starboard": plate(kind, False)}.items():
			solid = np.asarray(layer.solid)[..., None] / 255.0
			mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen("pale")) * (1 - solid)
			picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
			(picture if word != "starboard" else picture.transpose(Image.FLIP_LEFT_RIGHT)).save(folder / f"{kind}-{word}.png")
	for kind in [k for k in sys.argv[2:] or launcher.KINDS if k in launcher.KINDS]:
		for word, under in (("under", True), ("over", False)):
			layer = flat(kind, under)
			solid = np.asarray(layer.solid)[..., None] / 255.0
			mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen("pale")) * (1 - solid)
			Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM).save(folder / f"{kind}-{word}.png")
	for kind in [k for k in sys.argv[2:] or dispenser.KINDS if k in dispenser.KINDS]:
		for port in (True, False):
			layer = Dispenser.SIDES[kind][0](kind, port)
			solid = np.asarray(layer.solid)[..., None] / 255.0
			mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen("rack" if kind == "suu25" else "foil")) * (1 - solid)
			picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
			(picture if port else picture.transpose(Image.FLIP_LEFT_RIGHT)).save(folder / f"{kind}-{'port' if port else 'starboard'}.png")
	for kind in [k for k in sys.argv[2:] or cluster.KINDS if k in cluster.KINDS]:
		for word, drawn in MARKED.items():
			for port in (True, False):
				layer = drawn(kind, port)
				ground = "olive" if word == "case" or not cluster.guided(kind) else "cast"
				solid = np.asarray(layer.solid)[..., None] / 255.0
				mixed = np.asarray(layer.image).astype(float) + np.array(finishes.seen(ground)) * (1 - solid)
				picture = Image.fromarray(mixed.clip(0, 255).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
				(picture if port else picture.transpose(Image.FLIP_LEFT_RIGHT)).save(folder / f"{kind}-{word}-{'port' if port else 'starboard'}.png")
