# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Meteor missile, built from facts.json `meteor`: a live round as it is
# carried, its intakes closed.
#
#   blender -b --factory-startup --python-exit-code 1 -P meteor.py -- OUT.glb OUT.json [--draft | --whole] [--cache DIR] [--images DIR]
#
# --draft skips the paint; --whole paints every face, to hold the build to (same.py).
import math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chart  # noqa: E402
import stores  # noqa: E402
import unseen  # noqa: E402

FACTS = stores.facts("meteor")
R = FACTS["diameter"] / 2
HALF = math.sqrt(0.5)
COLOURS = {"paint": (0.31, 0.33, 0.34), "radome": (0.74, 0.74, 0.72), "fin": (0.33, 0.35, 0.36), "metal": (0.42, 0.41, 0.39), "blank": (0.50, 0.50, 0.50), "bore": (0.035, 0.033, 0.03)}
SURFACES = {"paint": (0.62, 0), "radome": (0.42, 0), "fin": (0.6, 0), "metal": (0.42, 0.7), "blank": (0.36, 0.75), "bore": (0.8, 0.1)}
PLATE = (0.085, 0.083, 0.08)
TUCK = 84.0     # mm under the axis: below the nozzle's 78, and above the skin's 89


def ease(x, a, b):
	t = min(max((x - a) / (b - a), 0), 1)
	return t * t * (3 - 2 * t)


def box(s, side):
	# The intake box's corners at a station: upper inner, upper outer, lower
	# outer, lower inner. Its inner wall stands clear of the body ahead of
	# `sinks` and inside it aft; its outer face draws in toward the tail
	d = FACTS["intake"]
	inner, upper, lower, _ = (np.array(c, float) for c in d["corners"])
	out = (upper - inner) / np.linalg.norm(upper - inner)
	draw = d["taper"] * max(s - d["tapers"], 0) / (d["end"] - d["tapers"])
	foot = (R + d["stands"]) - inner @ out if s < d["sinks"] else 0
	foot = foot * (1 - ease(s, d["sinks"] - 260, d["sinks"])) - 30 * ease(s, d["sinks"] - 120, d["sinks"])
	foot += 27 * ease(s, 3400, 3480)     # out again round the nozzle, inside the skin
	corners = [inner + out * foot, upper - out * draw, lower - out * draw, lower - upper + inner + out * foot]
	return np.array(corners) * [side, 1]


def assemble():
	m = stores.Store(FACTS["gravity"])
	end = FACTS["length"]
	radius = stores.smooth(*zip(*FACTS["nose"]))
	joint = FACTS["joints"][0]
	nose = [s for s in (0.3, 1, 2, 4, 7, 11, 17, 26, 38, 52, 70, 90, 112, 136, 162, 190, 222, 256, 292, 330, 370, 412, 455, 487, 550, joint)]
	m.turned("body", "radome", [(s, float(radius(s))) for s in nose], "radome", round_=2)
	m.cap("body", "radome.tip", stores.circle(0.3, float(radius(0.3))), "radome", (100, 0, 0), smooth=True)
	stations = np.unique(np.concatenate([np.linspace(joint, end - 4, 30), FACTS["joints"][1:]]))
	m.turned("body", "skin", [(s, R) for s in stations] + [(end, R - 3)], "paint", along=2, round_=2)
	bore = FACTS["nozzle"]
	m.turned("body", "rim", [(end, R - 3), (end, bore[0][1])], "metal", facing=1)
	m.turned("body", "bore", bore, "bore", inward=True)
	m.cap("body", "throat", stores.circle(*bore[-1]), "bore", (bore[-1][0] - 50, 0, 0))
	# the belly fairing, its front cut on a slant where it rises out of the body
	f = FACTS["fairing"]
	(a, b), (c, d) = f["side"], f["crease"]
	shape = np.array([(a, b), (c, d), (-c, d), (-a, b), (-a, b + 14), (a, b + 14)], float)
	drop = np.array([0, 24.0])
	low = np.vstack([shape[:4], [(-math.sqrt(R**2 - TUCK**2), -TUCK), (math.sqrt(R**2 - TUCK**2), -TUCK)]])     # its hidden top between the nozzle and the skin, inside its own sides
	m.prism("body", "fairing", [(f["start"] - 26, shape + drop), (f["start"], shape + drop * 0.79), (f["full"], shape), (3400, shape), (3480, low), (end - 40, low), (end - 4, low * [1, 0.97])], "paint", ends=(False, True), round_=1)
	# the intakes
	d = FACTS["intake"]
	for side, name in ((1, "right"), (-1, "left")):
		front, back = d["mouth"]
		cut = np.array([front, front, back, back], float)
		at = [back + 1, 1950, 2010, 2070, 2110, 2150, 2180, d["sinks"], 2480, d["tapers"], 3060, 3360, 3400, 3440, 3480, d["end"]]
		m.prism("body", f"intake_{name}", [(cut, box(front, side))] + [(s, box(s, side)) for s in at], "paint", ends=(False, True))
		ring = np.column_stack([cut, box(front, side)])
		m.cap("body", f"blank_{name}", ring, "blank", (2300, side * 90, -120))
		# the plate's own screw, and the wedge the box stands off the body on
		out = np.array([side * HALF, -HALF])
		across = np.array([side * HALF, HALF])
		middle = np.array([np.mean(box(front, side)[:, 0]), np.mean(box(front, side)[:, 1])])
		wedge = lambda s, half, low, high: (s, [out * low - across * (24 - half), out * high - across * (24 - half), out * high - across * (24 + half), out * low - across * (24 + half)])
		m.prism("body", f"wedge_{name}", [wedge(back + 26, 1.5, 70, R + d["stands"] + 4), wedge(back + 130, 22, 70, R + d["stands"] + 4), wedge(d["sinks"] - 40, 30, 70, R + 4)], "paint", ends=(True, False))
	m.lugs("body", FACTS["lugs"])
	at, wide, high = FACTS["connector"]
	foot = math.sqrt(R**2 - (wide + 9) ** 2) - 1     # in the skin all round, which falls away to the sides
	m.post("body", "connector", at, 0, [(foot, wide + 9), (R + 0.6, wide + 9), (R + 0.6, wide), (R + high - 1.5, wide - 1), (R + high, wide - 4)], "metal", columns=36)
	return m


def fins(m):
	# The four, each its own node on its shaft: {node: (where its shaft leaves the body, its axis)}
	d, out = FACTS["fins"], {}
	plan, depths = [tuple(p) for p in d["upper"]], [tuple(p) for p in d["depths"]]
	for level in ("upper", "lower"):
		for side, name in ((1, "right"), (-1, "left")):
			if level == "upper":
				span, along, foot = np.array([0, side * HALF, HALF]), np.array([1.0, 0, 0]), np.array([d["root"], side * HALF * (R + d["gap"]), HALF * (R + d["gap"])])
			else:   # on the intake box's outer face, square to it
				a, b = (np.array([s, *box(s, side)[1:3].mean(0)]) for s in (d["root"], FACTS["intake"]["end"]))
				along = (b - a) / np.linalg.norm(b - a)
				span = np.array([0, side * HALF, -HALF])
				span = span - along * (span @ along)
				span /= np.linalg.norm(span)
				foot = a + span * d["gap"]
			thick = np.cross(along, span)
			node = f"fin_{level}_{name}"
			m.fin(node, node, foot, along, span, thick, plan, depths, "fin")
			shaft = foot + along * (d["shaft"] - d["root"])
			ring = lambda h: [shaft + span * h + 9 * (along * math.cos(t) + thick * math.sin(t)) for t in np.arange(16) * math.pi / 8]
			m.loft(node, node + ".shaft", [ring(-d["gap"] - 6), ring(3)], "metal", closed=True)
			out[node] = (shaft - span * d["gap"], span)
	return out


class Paint:
	# The round's colours by place: its body's chart, the bands and joints on
	# the boxes, and light handling wear
	def __init__(self, m):
		self.m = m
		k = self.skin = stores.Skin(FACTS["length"], R, COLOURS["paint"], SURFACES["paint"][0])
		for colour, a, b in FACTS["bands"]:
			k.band(a, b, stores.YELLOW if colour == "yellow" else stores.BROWN)
		for s in FACTS["joints"][1:]:
			k.seam(s)
		for a, b, low, high in FACTS["plates"]:
			for side in (1, -1):
				k.chart.fill([chart.box(a, b, side * k.arc(low), side * k.arc(high), 3)], PLATE, rough=0.45)
				for s in np.linspace(a + 9, b - 9, 5):
					for clock in (low + 4, high - 4):
						k.screw(s, side * clock, 2.6, (0.45, 0.45, 0.44))
		for s, count in ((629, 14), (1100, 12), (1160, 12), (1330, 10), (1505, 12), (1860, 10), (2150, 8), (2751, 8), (3314, 12), (3452, 16), (3560, 16)):
			for i in range(count):
				clock = (i + 0.5) * 360 / count - 180
				if abs(clock) < 118:
					k.screw(s, clock, 3.2)
		for side in (1, -1):
			for a, b in ((1005, 1035), (1212, 1236)):   # small access covers low on each side
				k.chart.line(chart.box(a, b, side * k.arc(80), side * k.arc(88), 4), 1.2, stores.BLACK, 0.8, closed=True)
			for front in FACTS["lugs"]:   # the earth marks under each hook
				s = front + 24
				k.chart.fill([chart.box(s - 1.6, s + 1.6, side * k.arc(24), side * k.arc(31))], stores.BLACK, 0.85)
				for clock, half in ((31, 13), (35.5, 8.5), (40, 4.5)):
					k.chart.fill([chart.box(s - half, s + half, side * k.arc(clock), side * k.arc(clock + 2.4))], stores.BLACK, 0.85)
			for s, clock in ((688, 139), (840, 141), (1160, 128), (688, 38), (840, 38)):   # the seeker's hazard triangles
				k.triangle(s, side * clock, 15, 21)
			k.text("G.M. METEOR", 760, side * 161, 11)
			k.text("SER. NO. 0122925", 780, side * 173, 11)
			k.chart.line(chart.ellipse(680, side * k.arc(166), 17, 25), 1.4, stores.BLACK, 0.8, closed=True)
			k.text("-51C", 680, side * 162, 8)
			k.text("71C", 680, side * 171, 8)
			k.text("OVERALL MISSILE", 2262, side * 106, 9)
			v = side * k.arc(96)   # the centre of gravity's mark above it
			k.chart.line(chart.ellipse(2262, v, 6.5), 1.6, stores.BLACK, 0.85, closed=True)
			for a, b in ((2250, 2256), (2268, 2274)):
				k.chart.line([(a, v), (b, v)], 1.6, stores.BLACK, 0.85)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		which = np.array([0 if n.startswith("skin") else 1 if n.startswith(("intake", "fairing", "wedge")) else 2 if n.startswith("fin_") else 3 if n.startswith("radome") else 4 for n in islands])[island]
		skin = which == 0
		base[skin], surface[skin, 0] = self.skin.sample(p[skin], texel)
		q = p[which == 1]
		colour, over = base[which == 1], lambda a, b: np.clip((np.minimum(q[:, 0] - a, b - q[:, 0]) + texel / 2) / texel, 0, 1)[:, None]
		for name, a, b in FACTS["bands"]:
			if name == "brown":
				colour += (np.array(stores.BROWN, np.float32) - colour) * over(a, b)
		for s in (2200, 2690, 2728, 3191):   # joints across the boxes
			colour *= 1 - 0.7 * over(s - 0.9, s + 0.9)
		for s in np.arange(1290, 3640, 118):   # and the screws along their edges and the fairing's
			height = np.abs(np.abs(q[:, 1]) * HALF - q[:, 2] * HALF - 98)
			near = np.hypot(q[:, 0] - s, height)
			colour *= 1 - 0.55 * np.clip((texel - np.abs(near - 3)) / texel, 0, 1)[:, None]
		base[which == 1] = colour
		return stores.weathered(p, base, surface, which < 4, 0.05 * chart.step(p[:, 0], 3000, 3650))


def points(m):
	d, at = FACTS["intake"], m.engine
	reach, tips = stores.reached(m)
	lug = lambda k, long, half, top: [at((FACTS["lugs"][k], half, top)), at((FACTS["lugs"][k] + long, -half, top))]
	return {
		"length": FACTS["length"] / 1000,
		"diameter": FACTS["diameter"] / 1000,
		"nose": at((0, 0, 0)),
		"exit": at((FACTS["length"], 0, 0)),
		"gravity": [0.0, 0.0, 0.0],
		"mount": at((FACTS["lugs"][0], 0, R)),
		"lugs": [at((s, 0, R)) for s in FACTS["lugs"]],
		"hangers": {"about": "each hook's front right and rear left top corners", "forward": lug(0, 46, 27.3, 100.8), "centre": lug(1, 40.6, 62.1, 115.6), "aft": lug(2, 89.7, 26.7, 104.1)},
		"intakes": {"about": "x of the mouths and of the boxes' ends, and the right box's corners between them as (y, z); the left is its mirror", "stations": [round((m.origin - s) / 1000, 5) for s in (d["mouth"][0], d["end"])], "corners": [[round(float(v) / 1000, 5) for v in (z, y)] for y, z in box(2400, 1)]},
		"fins": {"shaft": round((m.origin - FACTS["fins"]["shaft"]) / 1000, 5), "tips": tips},
		"reach": reach,
	}


if __name__ == "__main__":
	whole = "--whole" in sys.argv or "--draft" in sys.argv
	sys.argv = [a for a in sys.argv if a != "--whole"]
	stores.build("meteor", assemble, fins, COLOURS, SURFACES, Paint, points, share=lambda island, finish: 0.5 if finish == "bore" else 1.4 if island.startswith(("lug", "blank")) else 1, thin=None if whole else unseen.bared)
