# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ASRAAM missile, built from facts.json `asraam`: a live round on its rail.
#
#   blender -b --factory-startup --python-exit-code 1 -P asraam.py -- OUT.glb OUT.json [--draft | --whole] [--cache DIR] [--images DIR]
#
# --draft skips the paint; --whole paints every face, to hold the build to (same.py).
import math, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chart  # noqa: E402
import mesh  # noqa: E402
import stores  # noqa: E402
import unseen  # noqa: E402

FACTS = stores.facts("asraam")
R = FACTS["diameter"] / 2
HALF = math.sqrt(0.5)
COLOURS = {"paint": (0.60, 0.61, 0.60), "fin": (0.58, 0.59, 0.58), "metal": (0.45, 0.44, 0.42), "window": (0.03, 0.032, 0.035), "closure": (0.10, 0.032, 0.018), "rim": (0.045, 0.045, 0.05), "lens": (0.10, 0.10, 0.13)}
SURFACES = {"paint": (0.5, 0), "fin": (0.5, 0), "metal": (0.35, 0.75), "window": (0.08, 0.1), "closure": (0.75, 0), "rim": (0.45, 0), "lens": (0.08, 0.1)}


def assemble():
	m = stores.Store(FACTS["gravity"])
	w = FACTS["window"]
	# the window's dome, a part of a sphere through its rim
	ball = (w["radius"] ** 2 + w["end"] ** 2) / (2 * w["end"])
	dome = [(s, math.sqrt(max(ball**2 - (ball - s) ** 2, 0))) for s in np.linspace(0, 1, 9)[1:] ** 2 * w["end"]]
	m.turned("body", "window", dome, "window")
	m.cap("body", "window.tip", stores.circle(*dome[0]), "window", (100, 0, 0), smooth=True)
	first = FACTS["nose"][0]
	m.turned("body", "ring", [dome[-1], (w["end"], w["radius"] + 1.8), (first[0] - 1, first[1] - 0.4), tuple(first)], "metal")
	radius = stores.smooth(*zip(*FACTS["nose"]))
	(taper, _), (end, small) = FACTS["tail"]
	nose = [float(s) for s in np.concatenate([np.linspace(first[0], 60, 6), np.linspace(75, FACTS["nose"][-1][0], 22)])]
	m.turned("body", "skin", [(s, float(radius(s))) for s in nose] + [(s, R) for s in np.linspace(FACTS["nose"][-1][0], taper, 24)[1:]] + [(end, small)], "paint", along=2, round_=2)
	(a, wide), (b, deep) = FACTS["nozzle"]
	m.turned("body", "rim", [(end, small), (end, wide)], "metal", facing=1)
	m.turned("body", "lip", [(a, wide), (b, deep)], "metal", inward=True)
	m.cap("body", "closure", stores.circle(b, deep), "closure", (b - 50, 0, 0))
	for side, word in ((1, "right"), (-1, "left")):
		for k, spec in enumerate(FACTS["fuze"]):
			sight(m, f"fuze.{word}.{k}", side, *spec)
	inch = 25.4
	for k, (fore, aft) in enumerate(FACTS["hangers"]):   # a stem and the wider cap a rail holds
		m.box("body", f"hanger_{k}_stem", (fore, aft), (-20.3, 20.3), (3.05 * inch, 3.2 * inch + 9), "metal")
		m.box("body", f"hanger_{k}_cap", (fore, aft), (-26.7, 26.7), (3.2 * inch + 8, 3.2 * inch + 14), "metal", 1.0)
	mesh.sew(m.parts["body"], 2e-5, same=1e-6)     # the skin where the windows were cut from it; their rims stand in it on purpose
	return m


def sight(m, name, side, s, clock, half, high):
	# One of the fuze's windows: a hole in the skin, a dark ring down into it and a glass a little domed
	arc = lambda v: np.arctan2(v[:, 1], v[:, 2]) * R
	middle = side * math.radians(clock)
	at = np.array([s, R * math.sin(middle), R * math.cos(middle)])
	t = np.arange(40) * math.pi / 20

	def ring(share, up):     # its outline drawn in by a share, so far over the skin
		a = middle + high * share * np.sin(t) / R
		return np.stack([s + half * share * np.cos(t), (R + up) * np.sin(a), (R + up) * np.cos(a)], -1)

	mesh.cut(m.part("body"), np.stack([s + half * np.cos(t), middle * R + high * np.sin(t)], -1), lambda v: np.stack([m.store(v)[:, 0], arc(m.store(v))], -1), lambda finish, normal, c: finish == "paint" and np.linalg.norm((m.store(c) - at)[1:]) < 40)
	m.loft("body", name + ".rim", [ring(1.0, 0.1), ring(0.94, -0.5), ring(0.90, -3.0)], "rim", closed=True, inward=True)
	domed = [ring(0.90 * math.sin(a), -3.0 + 1.6 * math.cos(a)) for a in np.linspace(math.pi / 2, 0.25, 6)]
	m.loft("body", name + ".glass", domed, "lens", closed=True)
	m.cap("body", name + ".glass.middle", domed[-1], "lens", at * [1, 0.8, 0.8], smooth=True)


def fins(m):
	d, out = FACTS["fins"], {}
	plan, depths = [tuple(p) for p in d["plan"]], [tuple(p) for p in d["depths"]]
	along = np.array([1.0, 0, 0])
	for level, up in (("upper", 1), ("lower", -1)):
		for name, side in (("right", 1), ("left", -1)):
			span = np.array([0, side * HALF, up * HALF])
			thick = np.cross(along, span)
			node = f"fin_{level}_{name}"
			foot = along * d["root"] + span * (R + d["gap"])
			m.fin(node, node, foot, along, span, thick, plan, depths, "fin")
			shaft = foot + along * (d["shaft"] - d["root"])
			ring = lambda h, r: [shaft + span * h + r * (along * math.cos(t) + thick * math.sin(t)) for t in np.arange(16) * math.pi / 8]
			m.loft(node, node + ".shaft", [ring(-d["gap"] - 5, 15), ring(-1, 13), ring(2, 9)], "fin", closed=True)
			out[node] = (shaft - span * d["gap"], span)
	return out


def scuffs():
	# Handling's dark scuffs as a picture of the light each takes, on the skin's own chart (stations, then the arc round it)
	mm, tall = 1.5, int(2 * math.pi * R / 1.5) + 1
	clear = np.ones((tall, int(FACTS["length"] / mm) + 1), np.float32)
	for side, word in ((1, "right"), (-1, "left")):
		for share, outline in FACTS["scuffs"][word]:
			one = Image.new("L", clear.shape[::-1])
			ImageDraw.Draw(one).polygon([(s / mm, (side * math.radians(clock) + math.pi) * R / mm) for s, clock in outline], fill=255)
			clear *= 1 - share * np.asarray(one.filter(ImageFilter.GaussianBlur(2.2)), np.float32) / 255
	return 1 - clear, mm


def scuffed(p, picture):
	# How much of the light they take at places on the skin: their edges broken up, the paint between rubbed clean in streaks and specks
	taken, mm = picture
	stray = [(chart.noise(p + shift, 26, 4) - 0.5) * far for shift, far in ((0, 30), (400, 16))]
	at = [np.clip(v / mm, 0, n - 1).astype(np.int32) for v, n in ((p[:, 0] + stray[0], taken.shape[1]), ((np.arctan2(p[:, 1], p[:, 2]) + math.pi) * R + stray[1], taken.shape[0]))]
	streaks, specks = chart.noise(p * [0.15, 1, 1], 4, 2) - 0.5, chart.noise(p, 7, 3) - 0.5
	return np.clip(taken[at[1], at[0]] * (1.05 + 1.2 * streaks + 1.3 * specks), 0, 0.55)


class Paint:
	def __init__(self, m):
		self.m, self.scuffs = m, scuffs()
		k = self.skin = stores.Skin(FACTS["length"], R, COLOURS["paint"], SURFACES["paint"][0])
		for colour, a, b in FACTS["bands"]:
			k.band(a, b, stores.YELLOW if colour == "yellow" else stores.BROWN)
		for s, width in zip(FACTS["joints"], (0.9, 1.1, 2.2, 1.4, 1.0)):
			k.seam(s, width)
		for s, count in ((470, 8), (1150, 0), (2546, 0), (2576, 8), (2648, 8), (2670, 8)):
			for i in range(count):
				k.screw(s, (i + 0.5) * 360 / count - 180, 3.4)
		for side in (1, -1):
			for s, clock, r in ((490, 79.5, 4), (558, 80, 4), (768, 87, 4), (788, 87, 4), (932, 89, 4.5), (932, 80, 3.6), (1552, 93, 9)):
				k.screw(s, side * clock, r)
			for s, clock in ((518, 118), (516, 128)):
				k.chart.fill([chart.ellipse(s, side * k.arc(clock), 2)], stores.BLACK, 0.6)
			k.index(452, side * 95)
			k.index(1132, side * 89, 18, 13)
			k.index(2556, side * 90)
			k.triangle(524, side * 99, 20, 28)
			for words, s, clock, high in (("G.M.F.L. K118A2", 652, 82, 11), ("SER. No. 11613", 644, 92, 11), ("1410-99-818-8539", 660, 102, 11), ("MOTOR", 1212, 86, 8), ("ARM   STATUS", 1212, 104, 8), ("RKT MTR GM K123 A1", 2264, 61, 14), ("1337-99-562-4224", 2218, 79, 10), ("ASR 2593", 2204, 104, 13), ("NEW FILL DATE 10/00", 2216, 122, 8), ("508500", 2362, 105, 10), ("BATCH 005/00", 2374, 118, 8), ("52 kg MAX", 2468, 121, 7)):
				k.text(words, s, side * clock, high)
			k.chart.line([(2340, side * k.arc(124)), (2412, side * k.arc(124))], 1.8, stores.BLACK, 0.8)
			k.chart.line(chart.ellipse(1212, side * k.arc(95), 7), 1.8, stores.BLACK, 0.8, closed=True)
			k.chart.fill([chart.ellipse(1212, side * k.arc(95), 4)], (0.12, 0.13, 0.15), 0.9)
			k.chart.line(chart.ellipse(2098, side * k.arc(73), 27, 25), 2.6, stores.BLACK, 0.85, closed=True)
			k.text("-51C", 2098, side * 67, 12)
			k.text("71C", 2098, side * 79, 12)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		skin = np.array([n.startswith("skin") for n in islands])[island]
		base[skin], surface[skin, 0] = self.skin.sample(p[skin], texel)
		painted = np.array([n in ("paint", "fin") for n in names])[finish]
		color, sheen = stores.weathered(p, base, surface, painted, np.where(skin, scuffed(p, self.scuffs), 0))
		window = np.array([n in ("window", "lens") for n in names])[finish]
		color[window], sheen[window] = base[window], surface[window]
		return color, sheen


def points(m):
	at = m.engine
	reach, tips = stores.reached(m)
	return {
		"length": FACTS["length"] / 1000,
		"diameter": FACTS["diameter"] / 1000,
		"nose": at((0, 0, 0)),
		"exit": at((FACTS["length"], 0, 0)),
		"gravity": [0.0, 0.0, 0.0],
		"mount": at((FACTS["hangers"][0][0], 0, R)),
		"lugs": [at((a, 0, R)) for a, _ in FACTS["hangers"]],
		"hangers": {"about": "each hanger's front right and rear left top corners", **{n: [at((a, 26.7, 95.3)), at((b, -26.7, 95.3))] for n, (a, b) in zip(("forward", "centre", "aft"), FACTS["hangers"])}},
		"fins": {"shaft": round((m.origin - FACTS["fins"]["shaft"]) / 1000, 5), "tips": tips},
		"reach": reach,
	}


if __name__ == "__main__":
	whole = "--whole" in sys.argv or "--draft" in sys.argv
	sys.argv = [a for a in sys.argv if a != "--whole"]
	stores.build("asraam", assemble, fins, COLOURS, SURFACES, Paint, points, share=lambda island, finish: 1.6 if island.startswith(("hanger", "window", "ring", "fuze")) else 1, thin=None if whole else unseen.bared)
