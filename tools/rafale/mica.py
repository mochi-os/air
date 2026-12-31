# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The MICA missile, a live round with its infrared or its radar nose, built
# from facts.json `layout.mica`. The shapes stores share are the Typhoon's
# (../typhoon/stores.py).
#
#   blender -b --factory-startup --python-exit-code 1 -P mica.py -- infrared|radar OUT.glb OUT.json [--draft] [--whole] [--cache DIR] [--images DIR]
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "typhoon"))
import stores  # noqa: E402
sys.path.append(str(HERE))
import thin  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())["layout"]["mica"]
LENGTH, R = 3100.0, 80.0
HALF = math.sqrt(0.5)
GRAVITY = 1600.0     # guessed: the motor fills the after half
SHOES = ((900.0, 960.0), (2380.0, 2450.0))     # guessed: what the launch rail holds
COLOURS = {"paint": (0.66, 0.67, 0.66), "fin": (0.62, 0.63, 0.62), "metal": (0.40, 0.39, 0.38), "window": (0.045, 0.045, 0.035), "radome": (0.76, 0.75, 0.70), "band": (0.17, 0.155, 0.10), "closure": (0.05, 0.045, 0.04), "vane": (0.16, 0.15, 0.145)}
SURFACES = {"paint": (0.45, 0), "fin": (0.45, 0), "metal": (0.32, 0.85), "window": (0.06, 0.1), "radome": (0.4, 0), "band": (0.55, 0), "closure": (0.8, 0), "vane": (0.6, 0.4)}
CLOCKS = {"upper_right": 45, "lower_right": 135, "lower_left": 225, "upper_left": 315}


def spoke(clock):
	# Out from the axis at a clock angle, and square to it round the body
	a = math.radians(clock)
	return np.array([0, math.sin(a), math.cos(a)]), np.array([0, math.cos(a), -math.sin(a)])


def bar(m, name, clock, sections, finish):
	# A strip lying along the body: sections of (station, foot, top, half its foot's width, half its top's)
	out, side = spoke(clock)
	rows = [[np.array([s, 0, 0]) + out * h + side * w for h, w in ((foot, -wide), (top, -narrow), (top, narrow), (foot, wide))] for s, foot, top, wide, narrow in sections]
	m.loft("body", name, rows, finish, closed=True, smooth=False)
	m.cap("body", name + ".fore", rows[0], finish, np.mean(rows[1], 0))
	m.cap("body", name + ".aft", rows[-1], finish, np.mean(rows[-2], 0))


def infrared(m):
	# A glass dome on a bare metal cone
	d = FACTS["infrared"]
	ball, rim = d["dome"], d["nose"][0]
	dome = [(s, math.sqrt(ball**2 - (ball - s) ** 2)) for s in np.linspace(0, 1, 10)[1:] ** 2 * (rim[0] - 3)]
	m.turned("body", "window", dome, "window")
	m.cap("body", "window.tip", stores.circle(*dome[0]), "window", (100, 0, 0), smooth=True)
	m.turned("body", "ring", [dome[-1], (rim[0] - 2, rim[1] - 0.6), tuple(rim)], "metal")
	radius = stores.smooth(*zip(*d["nose"]))
	run = lambda a, b, n: [(float(s), float(radius(s))) for s in np.linspace(a, b, n)]
	m.turned("body", "cone", run(rim[0], d["metal"], 22), "metal")
	m.turned("body", "skin.nose", run(d["metal"], 638, 26), "paint", along=2, round_=2)
	return d["strakes"], 82.5


def radar(m):
	# A white radome, its tip metal, on a grey ring
	d = FACTS["radar"]
	radius = stores.smooth(*zip(*d["nose"]))
	tip = [(s, math.sqrt(max(7.0**2 - (7.0 - s) ** 2, 0))) for s in (0.3, 1.2, 2.6, 4.0)]
	m.turned("body", "tip", tip, "metal")
	m.cap("body", "tip.end", stores.circle(*tip[0]), "metal", (50, 0, 0), smooth=True)
	m.turned("body", "radome", [tip[-1]] + [(float(s), float(radius(s))) for s in np.concatenate([np.linspace(8, 100, 14), np.linspace(115, 400, 20)])], "radome")
	a, b = d["band"]
	m.turned("body", "band", [(a, R), (b, R)], "band")
	m.turned("body", "skin.nose", [(float(s), R) for s in np.linspace(b, 638, 9)], "paint", along=2, round_=2)
	return d["strakes"], R


def assemble(kind):
	m = stores.Store(GRAVITY)
	(fore, aft), wide = {"infrared": infrared, "radar": radar}[kind](m)
	rim = FACTS["rim"]
	m.turned("body", "step", [(638, wide), (640, R)], "paint")
	m.turned("body", "skin", [(float(s), R) for s in np.linspace(640, rim - 6, 40)] + [(rim, R - 2)], "paint", along=2, round_=2)
	m.turned("body", "rim", [(rim, R - 2), (rim, 71)], "metal", facing=1)     # flat, so it is told that it faces aft
	m.turned("body", "bell", [(rim, 71), (rim - 25, 66), (rim - 70, 52), (rim - 110, 40)], "closure", inward=True)
	m.cap("body", "throat", stores.circle(rim - 110, 40), "closure", (rim - 300, 0, 0))
	for clock in (0, 90, 180, 270):     # the vanes that turn the jet, and the strakes beside the seeker
		bar(m, f"vane.{clock}", clock, [(rim - 62, 24, 56, 3, 3), (rim - 40, 24, 62, 5, 4), (rim - 8, 26, 68, 2, 2)], "vane")
		inside = wide - 1.5
		bar(m, f"strake.{clock}", clock, [(fore, inside, wide + 1, 4.5, 1.5), (fore + 16, inside, wide + 14, 4.5, 2), (aft - 5, inside, wide + 14, 4.5, 2), (aft, inside, wide + 13, 4.5, 2)], "fin")
	first, full, end = FACTS["conduit"]
	last = FACTS["wing"]["plan"][0][2]
	for name, clock in CLOCKS.items():
		bar(m, f"conduit.{name}", clock, [(first, R - 4, R + 1, 13, 10), (first + 14, R - 4, R + 7, 13, 10), (full, R - 4, R + 13, 13, 10.5), (end, R - 4, R + 13, 13, 10.5), (end + 60, R - 4, R + 6, 13, 9), (last - 12, R - 4, R + 6, 13, 9), (last, R - 4, R + 2, 12, 9)], "paint")
		out, side = spoke(clock)
		plan = [(h - R, lead, trail) for h, lead, trail in FACTS["wing"]["plan"]]
		m.fin("body", f"wing.{name}", out * R, np.array([1.0, 0, 0]), out, side, plan, [(0, 5), (81, 2.2)], "fin")
	for fore, aft in SHOES:     # a foot and the tongue the rail's slot takes
		bar(m, f"shoe.{fore:.0f}", 0, [(fore, R - 5, R + 6, 19, 18), (aft, R - 5, R + 6, 19, 18)], "metal")
		bar(m, f"shoe.{fore:.0f}.tongue", 0, [(fore + 4, R + 5, R + 18, 6.5, 6.5), (aft - 4, R + 5, R + 18, 6.5, 6.5)], "metal")
	a, b = FACTS["cone"]
	for word, clock in (("right", 90), ("left", 270)):
		out, side = spoke(clock)
		ring = lambda s, r: [np.array([s, 0, 0]) + out * (R + 7 + r * math.cos(t)) + side * r * math.sin(t) for t in np.arange(16) * math.pi / 8]
		rows = [ring(s, r) for s, r in ((a, 2.5), (a + 4, 5), (a + 45, 9.5), (b - 20, 13), (b, 13))]
		m.loft("body", f"cone.{word}", rows, "paint", closed=True)
		m.cap("body", f"cone.{word}.fore", rows[0], "paint", np.mean(rows[-1], 0))
		m.cap("body", f"cone.{word}.aft", rows[-1], "paint", np.mean(rows[0], 0))
		bar(m, f"cone.{word}.plate", clock, [(a + 40, R - 3, R + 2.5, 24, 23), (b + 2, R - 3, R + 2.5, 24, 23)], "paint")
	return m


def fins(m):
	along, out = np.array([1.0, 0, 0]), {}
	plan = [(h - 83.0, lead, trail) for h, lead, trail in FACTS["fin"]["plan"]]
	for name, clock in CLOCKS.items():
		span, thick = spoke(clock)
		node = f"fin_{name}"
		m.fin(node, node, span * 83.0, along, span, thick, plan, [(0, 7), (80, 4), (158, 1.6)], "fin")
		shaft = along * 2840.0 + span * 83.0
		ring = lambda h, r: [shaft + span * h + r * (along * math.cos(t) + thick * math.sin(t)) for t in np.arange(16) * math.pi / 8]
		m.loft(node, node + ".shaft", [ring(-9, 17), ring(-1, 15), ring(3, 10)], "fin", closed=True)
		out[node] = (shaft - span * 3, span)
	return out


class Paint:
	def __init__(self, m, kind):
		self.m = m
		k = self.skin = stores.Skin(LENGTH, R, COLOURS["paint"], SURFACES["paint"][0])
		k.band(*FACTS["ring"], stores.BLACK)
		k.band(*FACTS["line"], stores.BLACK)
		k.band(*FACTS["yellow"], stores.YELLOW)
		k.band(*FACTS["black"], stores.BLACK)
		for s in FACTS["seams"]:
			k.band(s - 6, s + 6, (0.36, 0.37, 0.37), 0.4)
			k.seam(s - 6, 1.2)
			k.seam(s + 6, 1.2)
		for s in (2700, 3060):
			k.seam(s, 0.9, 0.5)
		for s, clock in FACTS["screws"]:
			for side in (1, -1):
				for low in (clock, 180 - clock) if abs(clock - 90) > 4 else (clock,):
					k.screw(s, side * low, 4.2)
		for s, count in ((668, 12), (930, 8), (952, 8), (1042, 8)):
			for i in range(count):
				k.screw(s, (i + 0.5) * 360 / count - 180, 2.4)
		name = {"infrared": "MICA IR", "radar": "MICA EM"}[kind]
		for side in (1, -1):
			k.text(name, 2040, side * 88, 22)
			for words, s, clock, high in (("LOT 07/04", 1010, 82, 8), ("112 KG", 1010, 96, 8), ("PROPULSEUR", 1320, 92, 9), ("SECURITE", 1470, 92, 8), ("Z1", 565, 100, 9)):
				k.text(words, s, side * clock, high)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		skin = np.array([n.startswith("skin") for n in islands])[island]
		base[skin], surface[skin, 0] = self.skin.sample(p[skin], texel)
		painted = np.array([n in ("paint", "fin", "radome") for n in names])[finish]
		color, sheen = stores.weathered(p, base, surface, painted)
		window = np.array([n == "window" for n in names])[finish]
		color[window], sheen[window] = base[window], surface[window]
		return color, sheen


def points(m):
	at = m.engine
	reach, tips = stores.reached(m)
	return {
		"length": LENGTH / 1000, "diameter": 2 * R / 1000,
		"nose": at((0, 0, 0)), "exit": at((LENGTH, 0, 0)), "gravity": [0.0, 0.0, 0.0],
		"mount": at((SHOES[0][0], 0, R)),
		"lugs": [at((a, 0, R)) for a, _ in SHOES],
		"hangers": {"about": "each shoe's front right and rear left top corners", **{n: [at((a, 6.5, R + 18)), at((b, -6.5, R + 18))] for n, (a, b) in zip(("forward", "aft"), SHOES)}},
		"fins": {"shaft": round((m.origin - 2840) / 1000, 5), "tips": tips},
		"reach": reach,
	}


def main():
	arguments = sys.argv[sys.argv.index("--") + 1 :]
	kind, whole = arguments[0], "--whole" in arguments     # every triangle kept, to compare with
	sys.argv = sys.argv[: sys.argv.index("--") + 1] + [a for a in arguments[1:] if a != "--whole"]
	fewer = None if whole or "--draft" in arguments else lambda parts: thin.thinned(parts, within=thin.NEAR)
	stores.build(f"mica-{kind}", lambda: assemble(kind), fins, COLOURS, SURFACES, lambda m: Paint(m, kind), points, share=lambda island, finish: 1.6 if island.startswith(("window", "cone", "tip", "strake")) else 1, thin=fewer)


if __name__ == "__main__":
	main()
