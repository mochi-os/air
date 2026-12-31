# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The AGM-88C HARM, a live round, built from agm88.json. Nothing in it is one
# aircraft's own: its launcher belongs to the aircraft. It steers with the four
# wings at its middle. The shapes stores share are the Typhoon's
# (../typhoon/stores.py).
#
#   blender -b --factory-startup --python-exit-code 1 -P agm88.py -- OUT.glb OUT.json [--draft] [--cache DIR] [--images DIR]
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "typhoon"))
import chart  # noqa: E402
import stores  # noqa: E402

FACTS = json.loads((HERE / "agm88.json").read_text())
INCH = 25.4
LENGTH, R, GRAVITY = FACTS["length"] * INCH, FACTS["radius"] * INCH, FACTS["gravity"]["at"] * INCH
RED = (0.40, 0.018, 0.015)
COLOURS = {"paint": (0.71, 0.71, 0.69), "fin": (0.67, 0.67, 0.655), "metal": (0.42, 0.41, 0.40), "bolt": (0.30, 0.29, 0.28), "closure": (0.018, 0.02, 0.026)}
SURFACES = {"paint": (0.42, 0), "fin": (0.46, 0), "metal": (0.38, 0.8), "bolt": (0.42, 0.7), "closure": (0.55, 0)}
CLOCKS = {"upper_right": 45, "lower_right": 135, "lower_left": 225, "upper_left": 315}


def spoke(clock):
	# Out from the axis at a clock angle, and square to it round the body
	a = math.radians(clock)
	return np.array([0, math.sin(a), math.cos(a)]), np.array([0, math.cos(a), -math.sin(a)])


def ring(at, axis, one, other, r, columns=16):
	# A circle about an axis through a place
	t = np.arange(columns) * 2 * math.pi / columns
	return at + r * (np.cos(t)[:, None] * one + np.sin(t)[:, None] * other)


def assemble():
	m = stores.Store(GRAVITY)
	stations, radii = np.array(FACTS["profile"]).T * INCH
	radius = stores.smooth(np.concatenate([[4.0], stations]), np.concatenate([[2.6], radii]))
	tip = [(0.4, 0.9), (1.6, 1.9), (4.0, 2.6)]
	m.cap("body", "skin.tip", stores.circle(*tip[0]), "paint", (300, 0, 0), smooth=True)
	fore = np.concatenate([np.linspace(4, 330, 40)[1:], np.linspace(330, stations[-1], 24)[1:]])
	m.turned("body", "skin.nose", tip + [(float(s), float(radius(s))) for s in fore], "paint", along=2, round_=2)
	tail = FACTS["tail"]
	bend, end, lip = tail["from"] * INCH, tail["radius"] * INCH, tail["lip"] * INCH
	m.turned("body", "skin", [(float(s), R) for s in np.linspace(stations[-1], bend, 44)], "paint", along=2, round_=2)
	m.turned("body", "skin.tail", [(float(s), float(np.interp(s, [bend, LENGTH], [R, end]))) for s in np.linspace(bend, LENGTH - 1.5, 10)] + [(LENGTH, end - 1.5)], "paint", along=2, round_=2)
	m.turned("body", "rim", [(LENGTH, end - 1.5), (LENGTH, end - lip)], "paint", facing=1)
	deep = LENGTH - tail["deep"] * INCH
	m.turned("body", "bell", [(LENGTH, end - lip), (deep, end - lip)], "closure", inward=True)
	m.cap("body", "cover", stores.circle(deep, end - lip), "closure", (deep - 300, 0, 0))
	along = np.array([1.0, 0, 0])
	hub = FACTS["wing"]["hub"] * INCH
	for name, clock in CLOCKS.items():     # the fixed fins, and the plate each wing's shaft comes out of
		out, side = spoke(clock)
		plan, half = np.array(FACTS["fin"]["plan"]) * INCH, np.array(FACTS["fin"]["half"]) * INCH
		foot = plan[0, 0]
		m.fin("body", f"tail.{name}", out * foot, along, out, side, plan - [foot, 0, 0], half - [foot, 0], "fin")
		rows = [[np.array([s, 0, 0]) + out * h + side * w for s, w in ((hub - 30, -16), (hub + 24, -16), (hub + 24, 16), (hub - 30, 16))] for h in (R - 4, R + 1.6)]
		m.loft("body", f"plate.{name}", rows, "paint", closed=True, smooth=False)
		m.cap("body", f"plate.{name}.face", rows[1], "paint", np.mean(rows[0], 0))
		for s, w in ((-24, -11), (-24, 11), (18, -11), (18, 11)):
			at = along * (hub + s) + side * w + out * (R + 1.2)
			q = [ring(at + out * h, out, along, side, r, 10) for h, r in ((0, 3.4), (1.4, 3.2))]
			m.loft("body", f"plate.{name}.bolt", q, "bolt", closed=True)
			m.cap("body", f"plate.{name}.bolt.head", q[1], "bolt", np.mean(q[0], 0))
	h = FACTS["hangers"]
	a, b, top = h["forward"][0] * INCH, h["forward"][1] * INCH, R + h["high"][0] * INCH     # a stem and the flange that runs inside the launcher's shoe
	m.box("body", "hanger.forward.stem", (a, b), (-h["stem"] * INCH, h["stem"] * INCH), (R - 5, top - 7), "paint")
	m.box("body", "hanger.forward.flange", (a, b), (-h["half"][0] * INCH, h["half"][0] * INCH), (top - 7.5, top), "paint", 1.5)
	saddle(m, h)
	post = h["umbilical"]     # what the launcher's cable plugs into
	rows = [[(s, y, z) for s, y in ((a, -w), (b, -w), (b, w), (a, w))] for z, (a, b), w in ((R - 4, np.array(post["at"]) * INCH, post["half"] * INCH), (R + post["high"] * INCH, np.array(post["top"]) * INCH, post["half"] * INCH * 0.8))]
	m.loft("body", "umbilical", np.array(rows, float), "paint", closed=True, smooth=False)
	m.cap("body", "umbilical.top", np.array(rows[1], float), "paint", np.mean(rows[0], 0))
	strip = h["strip"]     # the cover over the cable that passes the motor
	a, b, wide, top = strip["from"] * INCH, strip["to"] * INCH, strip["half"] * INCH, R + strip["high"] * INCH
	low, full = stores.section((-wide, wide), (R - 3, R + 1), 1), stores.section((-wide, wide), (R - 3, top), 2.5)
	m.prism("body", "strip", [(a, low), (a + 14, full), (b - 14, full), (b, low)], "paint")
	return m


def saddle(m, h):
	"""The aft hanger: a wide foot on the skin either side, drawn in to a waist and out again to a flange, whose lips
	close over the launcher's track from outside."""
	(a, b), f = np.array(h["aft"]) * INCH, h["saddle"]
	inner, lip, flange, foot, wide, top = f["inner"] * INCH, f["lip"] * INCH, f["flange"] * INCH, f["foot"] * INCH, h["half"][1] * INCH, R + h["high"][1] * INCH
	skin = lambda y: math.sqrt(R**2 - y**2) - 3
	up = top - flange
	for name, k in (("right", 1), ("left", -1)):
		rows = []
		for t, grow, out in ((0, foot, 5), (0.12, foot * 0.6, 1), (0.35, foot * 0.2, -4), (0.62, -1.5, -7), (0.9, -1.0, -6)):
			rows.append([(s, k * y, skin(y) + (up - skin(y)) * t) for s, y in ((a - grow, inner), (b + grow, inner), (b + grow, wide + out), (a - grow, wide + out))])
		for z, trim in ((up, 0), (top - 1.5, 0), (top, 1.5)):
			rows.append([(s, k * y, z) for s, y in ((a + trim, inner), (b - trim, inner), (b - trim, wide - trim), (a + trim, wide - trim))])
		rows = np.array(rows, float)
		m.loft("body", f"hanger.aft.{name}", rows, "paint", closed=True, smooth=False)
		m.cap("body", f"hanger.aft.{name}.top", rows[-1], "paint", rows[0].mean(0))
		m.box("body", f"hanger.aft.{name}.lip", (a + 1.5, b - 1.5), sorted((k * lip, k * (inner + 2))), (top - 14, top - 0.2), "paint", 1)


def fins(m):
	along, out = np.array([1.0, 0, 0]), {}
	plan, half = np.array(FACTS["wing"]["plan"]) * INCH, np.array(FACTS["wing"]["half"]) * INCH
	foot, hub = plan[0, 0], along * FACTS["wing"]["hub"] * INCH
	for name, clock in CLOCKS.items():
		span, thick = spoke(clock)
		node = f"fin_{name}"
		m.fin(node, node, span * foot, along, span, thick, plan - [foot, 0, 0], half - [foot, 0], "fin")
		shaft = hub + span * foot
		m.loft(node, node + ".shaft", [ring(shaft + span * h, span, along, thick, r) for h, r in ((-14, 14), (-1, 14), (4, 12.5), (20, 8))], "fin", closed=True)
		out[node] = (shaft, span)
	return out


class Paint:
	def __init__(self, m):
		self.m = m
		k = self.skin = stores.Skin(LENGTH, R, COLOURS["paint"], SURFACES["paint"][0])
		at = {n: [v * INCH for v in pair] for n, pair in FACTS["bands"].items()}
		k.band(*at["yellow"], stores.YELLOW)
		k.band(*at["brown"], stores.BROWN)
		k.band(*at["red"], RED)
		for s in FACTS["seams"]:
			k.seam(s * INCH, 1.1, 0.6)
		for s, count in FACTS["screws"].items():
			for i in range(count):
				k.screw(float(s) * INCH, (i + 0.5) * 360 / count - 180, 5.2, (0.26, 0.26, 0.25))
		self.bracket()
		for side in (1, -1):
			for words, s, clock, high in (
				("NO HOLD", 69.4, 108, 12), ("TDD", 69.0, 126, 12),
				("GUIDANCE SECTION", 18.5, 78, 9), ("WGU-2B/B", 18.5, 86, 9),
				("WARHEAD SECTION", 40.0, 76, 9), ("WAU-7/B", 40.0, 84, 9), ("FUZE  FMU-111/B", 40.0, 92, 7),
				("CONTROL SECTION", 59.0, 74, 9), ("WCU-2/B", 59.0, 82, 9),
				("ROCKET MOTOR", 104.5, 62, 9), ("WARRANTED ITEM", 104.5, 45, 24),
			):
				k.text(words, s * INCH, side * clock, high)
			self.around("PBXC-116", 31.35, side * 92, 15, stores.YELLOW)
			self.label(86.9, side * 86)
			self.label(118.75, side * 86)
			self.plate(84.6, side * 90, 2.7, 60)
			self.plate(144.6, side * 88, 1.0, 34)
			v, s = k.arc(side * 78), 9.2 * INCH     # the square bracket on the nose
			for a, b, c, d in ((s - 1.3, s + 1.3, -34, 34), (s - 12, s + 1.3, 31.4, 34), (s - 12, s + 1.3, -34, -31.4)):
				k.chart.fill([chart.box(a, b, v + c, v + d)], stores.BLACK, 0.85)

	def bracket(self):
		# Red round what the fuze's windows look out through, under the body: a line along each side, joined ahead, a short tick aft
		b, k = FACTS["bracket"], self.skin
		a, c, wide, low = b["from"] * INCH, b["to"] * INCH, b["wide"] * INCH, math.pi * R
		for side in (1, -1):
			v = k.arc(side * b["clock"])
			for p, q, r, s in ((a, c, v, v + side * wide), (a, a + wide, v, side * low), (c - wide, c, v, v + side * 26)):
				k.chart.fill([chart.box(p, q, min(r, s), max(r, s))], RED, rough=0.5)

	def around(self, words, s, clock, height, colour):
		# A line of lettering round the body, its foot aft on the left side: read from below upward
		picture, scale = chart.lettering(words, height, stores.FONT)
		c, middle = self.skin.chart, self.skin.arc(clock)
		mask = picture.resize((max(int(picture.width * scale / c.mm), 1), max(int(picture.height * scale / c.mm), 1)), chart.Image.LANCZOS).transpose(chart.Image.ROTATE_90)
		mask = mask.transpose(chart.Image.FLIP_LEFT_RIGHT if clock > 0 else chart.Image.FLIP_TOP_BOTTOM)
		c.image.paste(c.bytes(colour), (int((s * INCH - c.u0) / c.mm) - mask.width // 2, int((middle - c.v0) / c.mm) - mask.height // 2), mask)

	def plate(self, s, clock, wide, tall):
		# A printed label: grey paper with lines too small to read
		c, v, half = self.skin.chart, self.skin.arc(clock), wide * INCH / 2
		s *= INCH
		c.fill([chart.box(s - half, s + half, v - tall / 2, v + tall / 2)], (0.50, 0.51, 0.51), rough=0.5)
		for i in range(int(tall / 5) - 1):
			share = 0.9 if i % 4 else 0.55
			c.line([(s - half * 0.9, v - tall / 2 + 5 * (i + 1)), (s - half * 0.9 + 2 * half * 0.9 * share, v - tall / 2 + 5 * (i + 1))], 1.5, stores.BLACK, 0.5)

	def label(self, s, clock):
		# The quartered mark a camera follows, black and white on a grey label
		c, v, s, r = self.skin.chart, self.skin.arc(clock), s * INCH, 15.0
		c.fill([chart.box(s - 19, s + 19, v - 30, v + 30)], (0.52, 0.53, 0.53), rough=0.5)
		c.fill([chart.ellipse(s, v, r)], (0.72, 0.72, 0.70), rough=0.5)
		for turn in (0, math.pi):
			t = turn + np.linspace(0, math.pi / 2, 12)
			c.fill([[(s, v)] + [(s + r * math.cos(a), v + r * math.sin(a)) for a in t]], stores.BLACK, rough=0.5)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		skin = np.array([n.startswith("skin") for n in islands])[island]
		base[skin], surface[skin, 0] = self.skin.sample(p[skin], texel)
		painted = np.array([n in ("paint", "fin") for n in names])[finish]
		return stores.weathered(p, base, surface, painted)


def points(m):
	at, h = m.engine, FACTS["hangers"]
	reach, tips = stores.reached(m)
	top = dict(zip(("forward", "aft"), (R + v * INCH for v in h["high"])))
	return {
		"length": round(LENGTH / 1000, 5), "diameter": 2 * R / 1000,
		"nose": at((0, 0, 0)), "exit": at((LENGTH, 0, 0)), "gravity": [0.0, 0.0, 0.0],
		"mount": at((h["forward"][0] * INCH, 0, R)),
		"lugs": [at((h[n][0] * INCH, 0, R)) for n in top],
		"hangers": {"about": "each hanger's front right and rear left top corners", **{n: [at((h[n][0] * INCH, w * INCH, z)), at((h[n][1] * INCH, -w * INCH, z))] for (n, z), w in zip(top.items(), h["half"])}},
		"fins": {"shaft": round((GRAVITY - FACTS["wing"]["hub"] * INCH) / 1000, 5), "tips": tips},
		"reach": reach,
	}


if __name__ == "__main__":
	stores.build("agm88", assemble, fins, COLOURS, SURFACES, Paint, points, share=lambda island, finish: 1.5 if island.startswith(("hanger", "plate", "umbilical")) else 1)
