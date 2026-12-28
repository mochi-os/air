# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The 250 kg HAMMER with its rocket tail, built from facts.json `layout.hammer`.
# Its fins turn on the controls, and the wings folded in its tail boxes swing
# out on the `open` drive. The shapes stores share are the Typhoon's
# (../typhoon/stores.py).
#
#   blender -b --factory-startup --python-exit-code 1 -P hammer.py -- OUT.glb OUT.json [--draft] [--whole] [--cache DIR] [--images DIR]
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "typhoon"))
import chart, stores  # noqa: E402
sys.path.append(str(HERE))
import thin  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())["layout"]["hammer"]
LENGTH, R = float(FACTS["length"]), FACTS["bomb"][0][1]
COLOURS = {"paint": (0.078, 0.083, 0.062), "fin": (0.078, 0.083, 0.062), "metal": (0.46, 0.46, 0.45), "strap": (0.30, 0.32, 0.33), "dark": (0.012, 0.012, 0.012), "wing": (0.066, 0.070, 0.054)}
SURFACES = {"paint": (0.6, 0), "fin": (0.6, 0), "metal": (0.32, 0.85), "strap": (0.5, 0), "dark": (0.85, 0), "wing": (0.5, 0)}
WHITE = (0.70, 0.71, 0.69)
ALONG = np.array([1.0, 0, 0])


def spoke(clock):
	# Out from the axis at a clock angle, and square to it round the body
	a = math.radians(clock)
	return np.array([0, math.sin(a), math.cos(a)]), np.array([0, math.cos(a), -math.sin(a)])


def run(line, a, b, step):
	radius = stores.smooth(*zip(*line))
	return [(float(s), float(radius(s))) for s in np.linspace(a, b, max(int(abs(b - a) / step), 1) + 1)]


def plate(m, node, name, clock, outline, near, far, finish, bevel=2.0):
	# A flat plate in a fin's plane: its outline (station, off the axis), between two distances square to that plane, its outer rim bevelled
	out, side = spoke(clock)
	q = np.array(outline, float)
	middle = q.mean(0)
	small = middle + (q - middle) * (1 - bevel / np.linalg.norm(q - middle, axis=1))[:, None]
	at = lambda points, w: np.array([ALONG * s + out * h + side * w for s, h in points])
	away = math.copysign(bevel * 0.6, far - near)
	rows = [at(q, near), at(q, far - away), at(small, far)]
	m.loft(node, name, rows, finish, closed=True, smooth=False)
	m.cap(node, name + ".near", rows[0], finish, rows[-1].mean(0))
	m.cap(node, name + ".far", rows[-1], finish, rows[0].mean(0))


def lug(m, name, s):
	# A 14 in lug: a round seat screwed into the body, and an eye standing along it
	foot, top = R - 6, FACTS["hook"] + 8
	m.post("body", name + ".seat", s, 0, [(foot, 27), (R + 3, 27), (R + 6, 24)], "metal", columns=24)
	arch = lambda reach, high: [(-reach, foot)] + [(-reach * math.cos(t), high - reach + reach * math.sin(t)) for t in np.linspace(0, math.pi, 13)] + [(reach, foot)]
	outer, inner = arch(22, top), arch(12, top - 10)
	ring = lambda line, w: [np.array([s + a, w, h]) for a, h in line]
	m.loft("body", name, [ring(outer, -7), ring(outer, 7), ring(inner, 7), ring(inner, -7), ring(outer, -7)], "metal", smooth=False, inside=m.place((s, 0, top - 16)))


def assemble():
	m = stores.Store(FACTS["gravity"])
	nose, bomb, tube = FACTS["nose"], FACTS["bomb"], FACTS["tube"]
	joint, (a, b) = FACTS["joint"], FACTS["clamp"]
	tip = [(float(s), float(r)) for s, r in nose[:3]]
	m.turned("body", "skin.nose", tip + run(nose, 20, 100, 8)[0:] + run(nose, 112, joint, 26), "paint", along=2, round_=2)
	m.cap("body", "skin.tip", stores.circle(*tip[0]), "paint", (200, 0, 0), smooth=True)
	last = nose[-1][1]
	m.turned("body", "skin.kit", [(float(s), last) for s in np.linspace(joint, a, 16)], "paint", along=2, round_=2)
	m.turned("body", "clamp", [(a, last), (a, last + 1.5), (a + 3, last + 2.5), (b - 6, last + 2.5), (b - 3, last + 1.5), (b, R)], "metal")
	m.turned("body", "skin.bomb", run(bomb, b, bomb[-1][0], 40), "paint", along=2, round_=2)
	end = tube[-1][0]
	big, small = bomb[-1], tube[0]
	m.turned("body", "skin.shoulder", [big, (big[0] + 6, big[1] - 3), (big[0] + 14, small[1] + 4), (big[0] + 20, small[1])], "paint")
	m.turned("body", "skin.tube", [(float(s), small[1]) for s in np.linspace(big[0] + 20, end, 18)], "paint", along=2, round_=2)
	reach, rim = LENGTH - end, 34.0     # the rounded end, and the motor's mouth in its middle
	dome = [(end + reach * math.sin(t), rim + (small[1] - rim) * math.cos(t)) for t in np.linspace(0, math.pi / 2, 14)]
	m.turned("body", "skin.dome", dome, "paint")
	m.turned("body", "mouth", [(LENGTH, rim), (LENGTH - 6, rim - 3), (LENGTH - 60, rim - 12)], "dark", inward=True)
	m.cap("body", "mouth.end", stores.circle(LENGTH - 60, rim - 12), "dark", (LENGTH - 400, 0, 0))

	for name, clock in FACTS["clocks"].items():
		out, side = spoke(clock)
		plan = [(h, lead, trail) for h, lead, trail in FACTS["strake"]["plan"]]
		m.fin("body", f"strake.{name}", np.zeros(3), ALONG, out, side, plan, [(plan[0][0], FACTS["strake"]["half"]), (plan[-1][0], FACTS["strake"]["half"] * 0.6)], "fin")
	box = FACTS["box"]
	half, thick, corners = box["half"], box["plate"], [np.array(c, float) for c in box["corners"]]
	for name, clock in FACTS["after"].items():     # two plates, and between them a floor and a wall behind, open outward and ahead for the wing to leave by
		for word, sign in (("one", 1), ("two", -1)):
			plate(m, "body", f"box.{name}.{word}", clock, corners, sign * (half - thick), sign * half, "fin")
		out, side = spoke(clock)
		lead, tip, far, root = corners
		floor = [lead + (tip - lead) * 0.10, root + (far - root) * 0.10]
		rows = [[ALONG * s + out * h + side * w for w in (-half + 1, half - 1)] for s, h in (floor[0], floor[1] - [8, 0], far - [8, 4], far - [1, 1])]
		m.loft("body", f"box.{name}.floor", rows, "dark", smooth=False, inside=m.place(ALONG * (root[0] + 300) + out * 60))
		rear = [[ALONG * s + out * h + side * w for w in (-half + 1, half - 1)] for s, h in (root + [1, 1], far + [0, -1])]
		m.loft("body", f"box.{name}.rear", rear, "fin", smooth=False, inside=m.place(ALONG * root[0] - ALONG * 300 + out * 160))
		m.loft("body", f"box.{name}.rear.inner", [[p - ALONG for p in row] for row in rear], "dark", smooth=False, inside=m.place(ALONG * root[0] + ALONG * 300 + out * 160))     # its other side, seen between the plates
	d = FACTS["conduit"]
	for sign in (1, -1):
		out, side = spoke(sign * d["clock"])
		under = stores.smooth(*zip(*bomb))
		rows = []
		for s, tall in [(d["run"][0], d["tall"])] + [(float(s), d["tall"]) for s in np.linspace(d["run"][0] + 30, d["run"][1] - 12, 16)] + [(d["run"][1], 1.0)]:
			r = float(under(s))
			rows.append([ALONG * s + out * h + side * w for h, w in ((r - 3, -d["half"]), (r + tall, -d["half"] + 2), (r + tall, d["half"] - 2), (r - 3, d["half"]))])
		word = "right" if sign > 0 else "left"
		m.loft("body", f"conduit.{word}", rows, "strap", closed=True, smooth=False)
		m.cap("body", f"conduit.{word}.fore", rows[0], "strap", np.mean(rows[1], 0))
		m.cap("body", f"conduit.{word}.aft", rows[-1], "strap", np.mean(rows[-2], 0))
		s, clock = d["head"]
		out, side = spoke(sign * clock)
		r = float(under(s))
		ring = lambda h, w: [ALONG * (s + w * math.cos(t)) + out * h + side * w * math.sin(t) for t in np.arange(16) * math.pi / 8]
		rows = [ring(r - 4, 17), ring(r + 7, 17), ring(r + 9, 14)]
		m.loft("body", f"plug.{word}", rows, "metal", closed=True)
		m.cap("body", f"plug.{word}.top", rows[-1], "metal", np.mean(rows[0], 0))
	s = sum(FACTS["clamp"]) / 2     # the ring's buckle
	m.box("body", "buckle", (s - 8, s + 8), (-34, 34), (last - 2, last + 10), "metal", 2)
	for name, s in zip(("lug.fore", "lug.aft"), FACTS["lugs"]):
		lug(m, name, s)
	return m


def moving(m):
	# What turns: the four fins on their shafts, and the four wings on their pivots
	out = {}
	d = FACTS["fin"]
	foot = d["plan"][0][0]
	for name, clock in FACTS["clocks"].items():
		span, side = spoke(clock)
		node = f"fin_{name}"
		plan = [(h - foot, lead, trail) for h, lead, trail in d["plan"]]
		m.fin(node, node, span * foot, ALONG, span, side, plan, [(0, d["half"]), (plan[-1][0], d["half"] * 0.4)], "fin")
		shaft = ALONG * d["shaft"] + span * foot
		ring = lambda h, r: [shaft + span * h + r * (ALONG * math.cos(t) + side * math.sin(t)) for t in np.arange(16) * math.pi / 8]
		m.loft(node, node + ".shaft", [ring(-8, 24), ring(1, 22), ring(4, 12)], "fin", closed=True)
		out[node] = (shaft, span)
	d = FACTS["wing"]
	for name, clock in FACTS["after"].items():
		span, side = spoke(clock)
		node = f"wing_{name}"
		pivot = ALONG * d["pivot"][0] + span * d["pivot"][1]
		way = ALONG * math.cos(d["lies"]) + span * math.sin(d["lies"])     # along the folded wing, and across it
		over = np.cross(side, way)
		wide = d["chord"] / 2
		m.fin(node, node, pivot, -over, way, side, [(-24, -wide * 0.5, wide * 0.5), (-6, -wide * 0.8, wide * 0.8), (24, -wide, wide), (d["long"] - 4, -wide, wide), (d["long"], -wide + 4, wide - 4)], [(-24, d["half"]), (d["long"], d["half"] * 0.7)], "wing")
		out[node] = (pivot, -side)     # opening turns it out from the body
	return out


class Paint:
	def __init__(self, m):
		self.m = m
		k = self.skin = stores.Skin(LENGTH, R, COLOURS["paint"], SURFACES["paint"][0])
		for s in FACTS["seams"]:
			k.seam(s, 1.6, 0.6)
		for s, clock in FACTS["screws"]:
			for side in (1, -1):
				k.screw(s, side * clock, 4.5, (0.12, 0.13, 0.12))
		a, b, low, high = FACTS["sticker"]
		s, clock, r = FACTS["disc"]
		for side in (1, -1):
			v = sorted((k.arc(side * low), k.arc(side * high)))
			k.chart.fill([chart.box(a, b, v[0], v[1], 4)], WHITE, rough=0.5)
			for i in range(5):
				at = v[0] + (v[1] - v[0]) * (0.18 + 0.15 * i)
				k.chart.fill([chart.box(a + 9, b - (9 if i % 2 else 26), at, at + 4)], stores.BLACK, 0.8)
			k.chart.fill([chart.ellipse(s, k.arc(side * clock), r)], WHITE, 0.9, rough=0.5)
			k.chart.line(chart.ellipse(s, k.arc(side * clock), r * 0.62), 2.5, stores.BLACK, 0.8, closed=True)
			c = FACTS["label"]
			k.chart.fill([chart.box(c[0] - 24, c[0] + 24, k.arc(side * c[1]) - 26, k.arc(side * c[1]) + 26, 3)], WHITE, 0.85, rough=0.5)
			for i in range(4):
				k.chart.fill([chart.box(c[0] - 18, c[0] + 18 - 9 * (i % 2), k.arc(side * c[1]) - 18 + 10 * i, k.arc(side * c[1]) - 15 + 10 * i)], stores.BLACK, 0.7)
		words = ("BOMBE 250 KG", "CORPS MK 82", "AASM 250", "LOT 03/11", "330 KG", "FUSEE ARRIERE")
		for i, at in enumerate(FACTS["lines"]):     # lettering that runs round the body, clear of the conduit
			for side in (1, -1):
				self.round(at, side * 46, words[i % 6], 15)
				self.round(at, side * 128, words[(i + 3) % 6], 15)

	def round(self, s, clock, words, height):
		# A line of lettering about its middle, running round the body
		picture, scale = chart.lettering(words, height, stores.FONT)
		wide, high = picture.width * scale, picture.height * scale
		c, middle = self.skin.chart, self.skin.arc(clock)
		mask = picture.resize((max(int(wide / c.mm), 1), max(int(high / c.mm), 1)), chart.Image.LANCZOS)
		mask = mask.transpose(chart.Image.ROTATE_90 if clock > 0 else chart.Image.ROTATE_270).transpose(chart.Image.FLIP_LEFT_RIGHT)
		c.image.paste(c.bytes(WHITE), (int((s - high / 2 - c.u0) / c.mm), int((middle - wide / 2 - c.v0) / c.mm)), mask)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		skin = np.array([n.startswith("skin") for n in islands])[island]
		base[skin], surface[skin, 0] = self.skin.sample(p[skin], texel)
		painted = np.array([n in ("paint", "fin", "wing", "strap") for n in names])[finish]
		return stores.weathered(p, base, surface, painted)


def points(m):
	at = m.engine
	reach, tips = stores.reached(m)
	d = FACTS["wing"]
	return {
		"length": LENGTH / 1000, "diameter": round(2 * R / 1000, 4),
		"nose": at((0, 0, 0)), "exit": at((LENGTH, 0, 0)), "gravity": [0.0, 0.0, 0.0],
		"mount": at((sum(FACTS["lugs"]) / 2, 0, FACTS["hook"])),
		"lugs": [at((s, 0, FACTS["hook"])) for s in FACTS["lugs"]],
		"fins": {"shaft": round((m.origin - FACTS["fin"]["shaft"]) / 1000, 5), "tips": tips},
		"span": round(2 * (d["pivot"][1] + d["long"] * math.sin(d["lies"] + d["swing"])) / 1000, 4),
		"reach": reach,
	}


def main():
	arguments = sys.argv[sys.argv.index("--") + 1 :]
	kept = "--whole" in arguments     # every triangle, to compare with
	arguments = [a for a in arguments if a != "--whole"]
	sys.argv = sys.argv[: sys.argv.index("--") + 1] + arguments
	fewer = None if kept or "--draft" in arguments else lambda parts: thin.thinned(parts, within=thin.NEAR)
	stores.build("hammer", assemble, moving, COLOURS, SURFACES, Paint, points, share=lambda island, finish: 0.4 if finish == "dark" else 1.5 if island.startswith(("lug", "plug", "conduit")) else 1, thin=fewer)
	out = Path([a for a in arguments if a.endswith(".json")][0])     # the wings answer the drive that opens them, not the controls
	document = json.loads(out.read_text())
	for node in document["joints"]:
		if node.startswith("wing_"):
			document["joints"][node].update(drive="open", keys=[[0, 0], [1, FACTS["wing"]["swing"]]])
	out.write_text(json.dumps(document, indent="\t") + "\n")


if __name__ == "__main__":
	main()
