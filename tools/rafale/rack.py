# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The AT 730 triple rack, built from facts.json `layout.rack`: a keel the
# middle pylon stands on with an ejector in its lower edge, and a shoulder each
# side with another. The shapes stores share are the Typhoon's
# (../typhoon/stores.py). Millimetres: s aft of the keel's nose, y out to its
# right, z up from the keel's lower edge.
#
#   blender -b --factory-startup --python-exit-code 1 -P rack.py -- OUT.glb OUT.json [--draft] [--whole] [--cache DIR] [--images DIR]
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "typhoon"))
import chart, stores  # noqa: E402
sys.path.append(str(HERE))
import thin  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())["layout"]["rack"]
GREY = (0.232, 0.247, 0.268)     # the jet's own (paint.py)
COLOURS = {"paint": GREY, "bay": (0.020, 0.020, 0.021), "hook": (0.50, 0.33, 0.13), "bolt": (0.045, 0.15, 0.36), "steel": (0.42, 0.42, 0.42)}
SURFACES = {"paint": (0.62, 0), "bay": (0.8, 0), "hook": (0.42, 0.45), "bolt": (0.36, 0.2), "steel": (0.36, 0.7)}
WHITE, RED = (0.72, 0.73, 0.72), (0.42, 0.016, 0.014)
KEEL, SHOULDER = FACTS["keel"], FACTS["shoulder"]
HOOKS, APART = FACTS["hooks"], 355.6 / 2     # the lower ejector's middle, and half a 14 in pair
AFT, UP, OUT = SHOULDER["seat"]      # the shoulder's ejector from the lower one
curve = lambda pairs: stores.smooth(*zip(*pairs))


def corner(y, z, radius, start):
	# A quarter circle, its middle in from a corner
	return [(y + radius * math.cos(t), z + radius * math.sin(t)) for t in np.radians(start) + np.linspace(0, math.pi / 2, 5)]


def keel(m):
	# A blade as deep as the pylon's foot is high, wedged ahead under a sloping top, its rear edge pointed
	top, half = (lambda s: float(np.interp(s, *zip(*KEEL["top"])))), curve(KEEL["half"])
	back, long = KEEL["back"], KEEL["back"][0][1]
	fore = sorted({0, 12, 30, 60, 100, 144, 250, 320, 400, 480, 560, 640} | {float(s) for line in (KEEL["top"][1:-1], KEEL["relief"]) for s, _ in line})
	rings = []
	for s in fore + list(np.linspace(760, long - 280, 16)) + [long - 210, long - 140, long - 70, long]:
		tall, wide = max(top(s), 6.0), float(half(s))
		b, r = min(7.0, wide * 0.4, tall * 0.2), min(24.0, wide * 0.7, tall * 0.4) * float(np.interp(s, [560, 720], [1, 0.12]))
		low = float(np.interp(s, *zip(*KEEL["relief"])))     # its edge, notched over the lower bomb's strap
		side = [(wide - b, low), (wide, low + b), (wide, max(tall * 0.25, low + b + 1)), (wide, tall * 0.447), (wide, tall * 0.594), (wide, tall - r)] + corner(wide - r, tall - r, r, 0)[1:]
		ring = side + [(-y, z) for y, z in side[::-1]]
		aft = np.interp([z for _, z in ring], [z for z, _ in back], [v for _, v in back]) - long     # the rear edge's own line, taken up over the last stretch
		share = np.clip((s - (long - 280)) / 280, 0, 1)
		rings.append(np.array([[s + a * share, y, z] for (y, z), a in zip(ring, aft)]))
	m.loft("body", "keel", rings, "paint", closed=True, round_=2, along=2)
	m.cap("body", "keel.fore", rings[0], "paint", rings[-1].mean(0))
	m.cap("body", "keel.aft", rings[-1], "paint", rings[0].mean(0))
	a, b, down, thick = KEEL["foot"]     # the stay that hangs under its rear end
	outline = [(a, 30), (a, -down + 26), (a + 7, -down + 7), (a + 26, -down), (b - 26, -down), (b - 7, -down + 7), (b, -down + 26), (b, 30)]
	rings = [np.array([[s, w, z] for s, z in outline]) for w in (-thick, thick)]
	m.loft("body", "foot", rings, "paint", closed=True, smooth=False)
	for ring, other in (rings, rings[::-1]):
		m.cap("body", f"foot.{'left' if ring[0, 1] < 0 else 'right'}", ring, "paint", other.mean(0))
	middle = ((a + b) / 2 + 6, -down + 48)
	for w in (-thick - 0.6, thick + 0.6):
		m.cap("body", f"foot.hole.{'left' if w < 0 else 'right'}", [[middle[0] + 13 * math.cos(t), w, middle[1] + 13 * math.sin(t)] for t in np.arange(20) * math.pi / 10], "bay", (middle[0], 0, middle[1]))


def shoulder(m, side, word):
	# A fairing swept out from the keel, thin along its leading edge, that deepens into the ejector's body and lifts at the rear
	d = SHOULDER
	outer, high, low, ridge, floor, hollow = (curve(d[k]) for k in ("outer", "high", "low", "ridge", "floor", "hollow"))
	first, last = d["outer"][0][0], d["outer"][-1][0]
	rings = []
	seam = d["seam"]
	for s in [first, first + 12, first + 28] + list(np.linspace(first + 50, seam - 40, 13)) + [seam - 15, seam] + list(np.linspace(seam + 50, last - 60, 18)) + [last - 30, last - 10, last]:
		y, t, b, tt, bb = (float(f(s)) for f in (outer, high, low, ridge, floor))
		r = min(20.0, (t - b) / 2 * 0.95, (y - 30) * 0.45)
		way = np.array([0.25, 0.5, 0.75])
		ease = way * way * (3 - 2 * way)
		deep = ease + (way ** 4 - ease) * float(hollow(s))     # hollowed, it holds its height out to a rib under the outer side
		under = [(30, bb)] + [(30 + (y - r - 30) * w, bb + (b - bb) * e) for w, e in zip(way, deep)]
		over = [(30 + (y - r - 30) * w, tt + (t - tt) * e) for w, e in zip(way, ease)][::-1] + [(30, tt)]
		ring = under + corner(y - r, b + r, r, -90) + [(y, b + r + (t - b - 2 * r) * 0.5)] + corner(y - r, t - r, r, 0) + over
		rings.append(np.array([[s, side * v, z] for v, z in ring]))
	m.loft("body", f"shoulder.{word}", rings, "paint", closed=True, round_=2, along=2)
	m.cap("body", f"shoulder.{word}.fore", rings[0], "paint", rings[-1].mean(0))
	m.cap("body", f"shoulder.{word}.aft", rings[-1], "paint", rings[-2].mean(0))
	for k, s in enumerate(d["covers"]):     # the covers over what bolts it to the pylon, and those bolts
		a, b, base, wide = -s[1] / 2, s[1] / 2, 440.0, d["cover"]["wide"]
		tall = d["cover"]["tall"]
		profile = [(a, base), (a + 6, base + 22), (a + 26, tall - 8), (a + 48, tall), (b - 48, tall), (b - 26, tall - 8), (b - 6, base + 22), (b, base)]
		for part, (u, v) in enumerate(((a, 8), (11, b))):     # parted by the strap's gap
			cut = [(min(max(x, u), v), z) for x, z in profile]
			lift = lambda x: float(np.interp(x, *zip(*profile)))
			cut = [(x, min(z, lift(x))) for x, z in cut]
			rows = [np.array([[s[0] + x, side * w, base + (z - base) * k_] for x, z in cut]) for w, k_ in ((43.5, 1), (wide - 16, 1), (wide - 4, 0.86), (wide, 0.5), (wide, 0))]
			m.loft("body", f"cover.{word}.{k}.{part}", rows, "paint", inside=m.place((s[0], side * 60, base - 200)), smooth=False)
			m.cap("body", f"cover.{word}.{k}.{part}.inner", rows[0], "paint", np.mean([row.mean(0) for row in rows], 0))     # seen once the rack has dropped from its pylon
			for end, x in (("fore", 0), ("aft", -1)):
				edge = np.array([row[x] for row in rows] + [[rows[-1][x][0], side * 43.5, base]])
				if np.ptp(edge[:, 2]) > 3:
					m.cap("body", f"cover.{word}.{k}.{part}.{end}", edge, "paint", np.mean([row.mean(0) for row in rows], 0))
		for off in (-0.21, 0.21):
			c = np.array([s[0] + off * s[1], 0, d["bolts"]])
			ring = lambda w, r, n=16: np.array([c + [r * math.cos(t), side * w, r * math.sin(t)] for t in np.arange(n) * 2 * math.pi / n])
			rows = [ring(36, 13), ring(45, 13), ring(47, 11)]
			name = f"bolt.{word}.{k}.{'fore' if off < 0 else 'aft'}"
			m.loft("body", name, rows, "bolt", closed=True)
			m.cap("body", name + ".head", rows[-1], "bolt", c)
			m.cap("body", name + ".foot", rows[0], "bolt", rows[-1].mean(0))


def ejector(m, name, s, y, z):
	# What an ejector shows underneath: its bay, the two hooks, the two pistons' feet
	flat = lambda a, b, h, up: [[s + a, y - h, z + up], [s + b, y - h, z + up], [s + b, y + h, z + up], [s + a, y + h, z + up]]
	for k, side in ((0, -1), (1, 1)):
		at = side * APART
		m.cap("body", f"bay.{name}.{k}", flat(at - 34, at + 34, 17, -1.0), "bay", (s, y, z + 60))
		m.box("body", f"hook.{name}.{k}", (s + at - 9, s + at + 24), (y - 8, y + 8), (z - 13, z + 2), "hook", 3)
		at = side * 70
		rows = [np.array([[s + at + r * math.cos(t), y + r * math.sin(t), h] for t in np.arange(20) * math.pi / 10]) for r, h in ((21, z + 4), (21, z - 5), (18, z - 8))]
		m.loft("body", f"piston.{name}.{k}", rows, "steel", closed=True)
		m.cap("body", f"piston.{name}.{k}.foot", rows[-1], "steel", rows[0].mean(0))


def assemble():
	m = stores.Store(FACTS["gravity"][0])
	keel(m)
	ejector(m, "lower", HOOKS, 0, 0)
	for k, (s, long) in enumerate(SHOULDER["covers"]):     # the tongues those bolts hold, which stand up inside the pylon and show once the rack has left it
		m.box("body", f"tongue.{k}", (s - long * 0.36, s + long * 0.36), (-37, 37), (440, SHOULDER["bolts"] + 28), "paint", 8)
	for side, word in ((1, "right"), (-1, "left")):
		shoulder(m, side, word)
		ejector(m, word, HOOKS + AFT, side * OUT, float(curve(SHOULDER["low"])(HOOKS + AFT)))
	return m


class Paint:
	# Two charts of a side, stations across and heights up it: the keel's, and what the shoulder's outer face shows; each drawn for either side, so that its lettering reads
	def __init__(self, m):
		self.m, self.charts = m, {}
		for side in (1, -1):
			k = chart.Chart(-10, KEEL["back"][0][1] + 80, -170, 490, 0.8, GREY, SURFACES["paint"][0])
			self.unit(k, HOOKS, 0)
			for s in FACTS["seams"]["keel"]:
				k.line([(s, 4), (s, 235)], 1.4, stores.BLACK, 0.55)
			for a, b, c, d in FACTS["seams"]["panels"]:
				k.line(chart.box(a, b, c, d, 14), 1.4, stores.BLACK, 0.55, closed=True)
			k.line(FACTS["seams"]["nose"], 1.4, stores.BLACK, 0.55)
			self.charts["keel", side] = k
			k = chart.Chart(SHOULDER["outer"][0][0] - 10, SHOULDER["outer"][-1][0] + 10, 200, 500, 0.8, GREY, SURFACES["paint"][0])
			low = float(curve(SHOULDER["low"])(HOOKS + AFT))
			self.unit(k, HOOKS + AFT, low)
			k.line([(SHOULDER["seam"], 200), (SHOULDER["seam"], 500)], 1.6, stores.BLACK, 0.65)
			a, b, c, d = FACTS["plate"]
			k.line(chart.box(a, b, c, d, 10), 2.2, WHITE, 0.9, closed=True)
			self.words(k, side, "AT 730", (a + b) / 2, (c + d) / 2, 20)
			self.charts["shoulder", side] = k
		k = self.top = chart.Chart(SHOULDER["outer"][0][0] - 10, SHOULDER["outer"][-1][0] + 10, 0, OUT + 80, 0.8, GREY, SURFACES["paint"][0])     # and the shoulder's top from above, distances out from the middle across it
		k.line([(SHOULDER["seam"], 0), (SHOULDER["seam"], OUT + 80)], 1.6, stores.BLACK, 0.65)
		k.line(FACTS["seams"]["lid"], 1.4, stores.BLACK, 0.55, closed=True)
		for s, y in FACTS["seams"]["latches"]:
			k.fill([chart.box(s - 13, s + 13, y - 5, y + 5, 4)], stores.BLACK, 0.7)

	def words(self, k, side, text, s, z, height):
		picture, scale = chart.lettering(text, height, stores.FONT)
		wide, high = picture.width * scale, picture.height * scale
		mask = picture.resize((max(int(wide / k.mm), 1), max(int(high / k.mm), 1)), chart.Image.LANCZOS).transpose(chart.Image.FLIP_TOP_BOTTOM)     # the chart's heights run down its picture
		if side > 0:     # seen from the right the nose points right
			mask = mask.transpose(chart.Image.FLIP_LEFT_RIGHT)
		k.image.paste(k.bytes(WHITE), (int((s - wide / 2 - k.u0) / k.mm), int((z - high / 2 - k.v0) / k.mm)), mask)

	def unit(self, k, s, z):
		# An ejector's side, about its middle on the lower edge: notches for the hooks and pistons, holes, screws, and the release's red and white shield
		for at, half, tall in ((-APART, 17, 42), (APART, 17, 42), (-70, 10, 22), (70, 10, 22)):
			k.fill([[(s + at - half, z - 6), (s + at + half, z - 6), (s + at + half * 0.45, z + tall * 0.8), (s + at, z + tall), (s + at - half * 0.45, z + tall * 0.8)]], COLOURS["bay"], rough=0.8)
		for a, h, r in ((-90, 117, 10), (-48, 74, 7), (62, 72, 8), (-14, 58, 5)):
			k.fill([chart.ellipse(s + a, z + h, r)], COLOURS["bay"], rough=0.8)
		for a, h in ((-192, 70), (-255, 24), (195, 82), (258, 32)):
			k.fill([chart.ellipse(s + a, z + h, 13)], WHITE, 0.9, rough=0.45)
			k.fill([chart.ellipse(s + a, z + h, 6)], COLOURS["bay"], rough=0.7)
		shield = [(s + 14, z + 92), (s + 50, z + 92), (s + 48, z + 58), (s + 32, z + 34), (s + 16, z + 58)]
		k.fill([shield], WHITE, 0.9)
		k.fill([[(s + 14, z + 92), (s + 30, z + 92), (s + 30, z + 38), (s + 16, z + 58)]], RED, 0.95)
		k.line(shield, 1.6, stores.BLACK, 0.7, closed=True)
		for i in range(4):
			k.line([(s + 16, z + 102 + i * 9), (s + 48, z + 102 + i * 9)], 2.0, stores.BLACK, 0.5)
		for a in (-APART - 8, APART + 8):
			k.line([(s + a, z + 46), (s + a, z + 90)], 1.2, stores.BLACK, 0.5)

	def __call__(self, places, finish, names, island, islands, texel, sheet):
		p = self.m.store(places)
		base = np.array([COLOURS[n] for n in names], np.float32)[finish]
		surface = np.array([SURFACES[n] for n in names], np.float32)[finish]
		worn = np.array([n == "paint" for n in names])[finish]
		of = lambda word: np.array([n.startswith(word + ".") for n in islands])[island]
		half, outer = curve(KEEL["half"]), curve(SHOULDER["outer"])
		for word, flank in (("keel", np.abs(p[:, 1]) > half(p[:, 0]) - 1.0), ("shoulder", np.abs(p[:, 1]) > outer(p[:, 0]) - 6.0)):     # the loft runs straight between its rings, up to 4 inside the curve
			for side in (1, -1):
				own = worn & of(word) & flank & (p[:, 1] * side > 0)
				if own.any():
					base[own], surface[own, 0] = self.charts[word, side].sample(p[own, 0], p[own, 2], texel)
		high, low = curve(SHOULDER["high"]), curve(SHOULDER["low"])
		own = worn & of("shoulder") & (np.abs(p[:, 1]) <= outer(p[:, 0]) - 6.0) & (p[:, 2] > (high(p[:, 0]) + low(p[:, 0])) / 2)
		if own.any():
			base[own], surface[own, 0] = self.top.sample(p[own, 0], np.abs(p[own, 1]), texel)
		return stores.weathered(p, base, surface, worn)


def points(m):
	at = m.engine
	hook, top = FACTS["hook"], KEEL["top"][-1][1]
	places = {"centre": (HOOKS, 0, hook), "right": (HOOKS + AFT, OUT, UP + hook), "left": (HOOKS + AFT, -OUT, UP + hook)}
	reach, _ = stores.reached(m)
	return {
		"length": round(max(v for _, v in KEEL["back"]) / 1000, 4), "nose": at((0, 0, 0)), "tail": at((KEEL["back"][0][1], 0, 0)),
		"gravity": at(FACTS["gravity"]), "mount": at((FACTS["mount"], 0, top)),
		"seats": {name: {"top": at(place), "forward": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0]} for name, place in places.items()},
		"reach": reach,
	}


def main():
	arguments = sys.argv[sys.argv.index("--") + 1 :]
	kept = "--whole" in arguments     # every triangle, to compare with
	sys.argv = sys.argv[: sys.argv.index("--") + 1] + [a for a in arguments if a != "--whole"]
	fewer = None if kept or "--draft" in arguments else lambda parts: thin.thinned(parts, within=thin.NEAR)
	stores.build("at730", assemble, lambda m: {}, COLOURS, SURFACES, Paint, points, share=lambda island, finish: 0.5 if finish == "bay" else 1, thin=fewer)


if __name__ == "__main__":
	main()
