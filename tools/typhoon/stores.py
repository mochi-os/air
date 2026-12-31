# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The shapes the Typhoon's stores share: bodies turned about their axis,
# prisms along them, fins, and the launchers' lugs. Millimetres in the
# store's own frame: s aft of its nose, y out to its right, z up toward its
# lugs; `clock` degrees from straight up, positive to the right. numpy only.
import json, math
from pathlib import Path

import numpy as np

import chart
import mesh

HERE = Path(__file__).resolve().parent
COLUMNS = 72
YELLOW, BROWN, BLACK = (0.80, 0.50, 0.015), (0.16, 0.072, 0.022), (0.018, 0.018, 0.02)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"


def facts(name):
	# A store's facts, each entry its value
	entries = json.loads((HERE / "facts.json").read_text())[name]
	return {k: v["value"] for k, v in entries.items() if isinstance(v, dict) and "value" in v}


def measured(name):
	# The sizes the distant stages stand in below, which claude/scripts/air/stagemeasure.py measures in the game into the installed
	# points file: carried over until it measures again. A build on another machine finds none, so its points file takes them
	# from the installed one as it is copied in
	assets = HERE.parent.parent / "web/src/assets"
	path = next((p for p in (assets / f"{name}-new.json", assets / f"{name}.json") if p.exists()), None)
	stages = json.loads(path.read_text()).get("stages") if path else None
	return {"stages": stages} if stages else {}


class Store:
	# Parts by node, placed from the store's frame into Blender's (metres, x
	# forward, y to port, z up) with the origin at its centre of gravity
	def __init__(self, origin):
		self.origin, self.parts = origin, {}

	def place(self, p):
		p = np.asarray(p, float)
		return np.stack([self.origin - p[..., 0], -p[..., 1], p[..., 2]], -1) / 1000

	def store(self, places):
		# The way back: Blender's metres to the store's millimetres
		p = np.asarray(places, float) * 1000
		return np.stack([self.origin - p[..., 0], -p[..., 1], p[..., 2]], -1)

	def engine(self, p):
		# A place in the engine's frame: metres, x forward, y up, z right
		return [round(float(v), 5) + 0.0 for v in ((self.origin - p[0]) / 1000, p[2] / 1000, p[1] / 1000)]

	def part(self, node):
		return self.parts.setdefault(node, mesh.Part())

	def loft(self, node, name, rings, finish, **options):
		mesh.loft(self.part(node), name, self.place(rings), finish, **{"inside": None, **options})

	def cap(self, node, name, ring, finish, inside, **options):
		mesh.cap(self.part(node), name, self.place(ring), finish, self.place(np.asarray(inside, float)), **options)

	def turned(self, node, name, profile, finish, along=1, round_=1, inward=False, columns=COLUMNS, facing=None):
		# A skin turned about the axis through (station, radius) points. facing: 1 for a flat ring that faces aft, -1 forward: it holds
		# no volume to be turned out by, and rounding would choose
		which = {} if facing is None else {"facing": (-facing, 0, 0)}
		self.loft(node, name, [circle(s, r, columns) for s, r in profile], finish, along=along, round_=round_, closed=True, inward=inward, **which)

	def prism(self, node, name, sections, finish, ends=(True, True), smooth=False, round_=1):
		# A closed solid through sections of (y, z) points at stations: [(station
		# or a station a point, points)], its ends closed where asked
		rings = [np.stack([np.broadcast_to(np.asarray(s, float), len(q)), *np.asarray(q, float).T], -1) for s, q in sections]
		self.loft(node, name, rings, finish, closed=True, smooth=smooth, round_=round_)
		for ring, other, wanted, end in ((rings[0], rings[1], ends[0], "fore"), (rings[-1], rings[-2], ends[1], "aft")):
			if wanted:
				self.cap(node, f"{name}.{end}", ring, finish, other.mean(0))

	def box(self, node, name, s, y, z, finish, bevel=0.0):
		# A block between two stations, two sides and two heights, its long edges bevelled
		self.prism(node, name, [(s[0], section(y, z, bevel)), (s[1], section(y, z, bevel))], finish)

	def post(self, node, name, s, y, heights, finish, columns=20):
		# An upright round post through (height, radius) points, closed on top
		t = np.arange(columns) * 2 * math.pi / columns
		rings = [np.stack([s + r * np.cos(t), y + r * np.sin(t), np.full(columns, z)], -1) for z, r in heights]
		self.loft(node, name, rings, finish, closed=True)
		self.cap(node, name + ".top", rings[-1], finish, rings[0].mean(0))

	def fin(self, node, name, root, along, span, thick, plan, depths, finish):
		# A fin on a shaft: root, where its leading corner's foot stands; along
		# (its chord aft), span and thick, unit vectors; plan: (height, leading,
		# trailing) up its span; depths: (height, half thickness at its fullest),
		# the section six-sided, fullest over `full`, its share of the chord
		full, edge = (0.38, 0.62), 0.8
		rings = []
		for h in sorted({h for h, _, _ in plan} | {h for h, _ in depths}):
			lead, trail = (np.interp(h, [p[0] for p in plan], [p[k] for p in plan]) for k in (1, 2))
			half = np.interp(h, [d[0] for d in depths], [d[1] for d in depths])
			row = []
			for share, t in ((0, edge), (full[0], half), (full[1], half), (1, edge), (1, -edge), (full[1], -half), (full[0], -half), (0, -edge)):
				row.append(np.asarray(root) + np.asarray(along) * (lead + (trail - lead) * share) + np.asarray(span) * h + np.asarray(thick) * t)
			rings.append(row)
		self.loft(node, name, rings, finish, closed=True, smooth=False, round_=2)
		self.cap(node, name + ".tip", rings[-1], finish, np.mean(rings[0], 0))
		self.cap(node, name + ".root", rings[0], finish, np.mean(rings[-1], 0))

	def lugs(self, node, stations, finish="metal"):
		# The three hooks an AIM-120's rail and ejector launchers both take, their
		# sections the AIM-120's own (../missiles/facts.json layout.aim120c
		# fittings) round this body's radius: forward block with its T flange and
		# post, centre pair of inward-facing hangers, aft T shoe. stations: each
		# one's front edge
		inch = 25.4
		a, b, c = stations
		self.box(node, "lug_forward_stem", (a, a + 1.68 * inch), (-22, 22), (3.3 * inch, 3.74 * inch), finish)
		flange = np.array([[-1.075, 3.73], [1.075, 3.73], [1.075, 3.97], [0.645, 3.97], [0.645, 3.85], [-0.645, 3.85], [-0.645, 3.97], [-1.075, 3.97]]) * inch
		self.prism(node, "lug_forward_flange", [(a + 3, flange), (a + 46, flange)], finish)
		at = a + 1.25 * inch
		self.post(node, "lug_forward_post", at, 0, [(3.84 * inch, 6.4), (4.37 * inch, 6.4)], finish)
		self.post(node, "lug_forward_cap", at, 0, [(4.37 * inch, 6.4), (4.37 * inch, 10.2), (4.40 * inch, 10.9), (4.54 * inch, 10.9), (4.57 * inch, 10.2)], finish)
		for side in (1, -1):
			hanger = np.array([[2.445, 2.2], [2.445, 4.49], [2.385, 4.55], [1.655, 4.55], [1.655, 4.19], [1.955, 4.19], [1.955, 3.8], [1.655, 3.8], [1.655, 3.2], [1.955, 2.6]]) * inch * [side, 1]
			self.prism(node, f"lug_centre_{'right' if side > 0 else 'left'}", [(b, hanger), (b + 1.6 * inch, hanger)], finish)
		self.box(node, "lug_aft_stem", (c, c + 3.42 * inch), (-20.3, 20.3), (3.3 * inch, 3.89 * inch), finish)
		self.box(node, "lug_aft_flange", (c, c + 3.53 * inch), (-26.7, 26.7), (3.88 * inch, 4.1 * inch), finish, 1.3)


class Skin:
	# A round body's paint on a flat chart: stations across, and round it from
	# straight up, positive to its right, as an arc of its full radius
	def __init__(self, length, radius, colour, rough):
		self.radius, self.colour = radius, colour
		self.chart = chart.Chart(0, length, -math.pi * radius, math.pi * radius, 0.8, colour, rough)

	def arc(self, clock):
		return math.radians(clock) * self.radius

	def sample(self, p, texel):
		return self.chart.sample(p[:, 0], np.arctan2(p[:, 1], p[:, 2]) * self.radius, texel)

	def band(self, a, b, colour, rough=0.55):
		self.chart.fill([chart.box(a, b, -math.pi * self.radius, math.pi * self.radius)], colour, rough=rough)

	def seam(self, s, width=1.6, alpha=0.75):
		self.chart.line([(s, -math.pi * self.radius), (s, math.pi * self.radius)], width, BLACK, alpha)

	def screw(self, s, clock, radius, colour=None):
		v = self.arc(clock)
		self.chart.fill([chart.ellipse(s, v, radius)], colour or self.colour, rough=0.5)
		self.chart.line(chart.ellipse(s, v, radius, count=20), 0.9, BLACK, 0.7, closed=True)

	def triangle(self, s, clock, half, tall):
		# A yellow warning triangle, its point toward the lugs, about its middle
		side, v = (1 if clock > 0 else -1), self.arc(clock)
		for grow, colour in ((1.6, BLACK), (0, YELLOW)):
			self.chart.fill([[(s - half - grow, v + side * (tall / 2 + grow)), (s + half + grow, v + side * (tall / 2 + grow)), (s, v - side * (tall / 2 + grow * 1.6))]], colour, rough=0.5)
		self.chart.fill([chart.ellipse(s, v + side * tall * 0.12, tall * 0.13)], BLACK, 0.8)

	def text(self, words, s, clock, height, alpha=0.85, colour=BLACK):
		# A line of lettering about its middle, upright with the lugs up: read
		# from the nose aft on the left side, from the tail forward on the right
		picture, scale = chart.lettering(words, height, FONT)
		wide, high = picture.width * scale, picture.height * scale
		c, middle = self.chart, self.arc(clock)
		mask = picture.resize((max(int(wide / c.mm), 1), max(int(high / c.mm), 1)), chart.Image.LANCZOS)
		mask = mask.transpose(chart.Image.FLIP_LEFT_RIGHT if clock > 0 else chart.Image.FLIP_TOP_BOTTOM).point(lambda v: int(v * alpha))
		c.image.paste(c.bytes(colour), (int((s - wide / 2 - c.u0) / c.mm), int((middle - high / 2 - c.v0) / c.mm)), mask)

	def index(self, s, clock, long=16, gap=9):
		# The mark two sections line up on: one bar to a pair
		side = 1 if clock > 0 else -1
		for k, a, b in ((0, 0, long), (-0.5, -long, 0), (0.5, -long, 0)):
			v = self.arc(clock) + side * k * gap
			self.chart.fill([chart.box(s + a, s + b, v - 1.4, v + 1.4)], BLACK, 0.85)


def weathered(p, base, surface, painted, dirt=0.0):
	# A paint's unevenness in service, on every finish `painted` marks
	mottle, grain = chart.noise(p, 160, 4) - 0.5, chart.noise(p, 9, 2) - 0.5
	dirt = dirt + 0.05 * np.clip(chart.noise(p * [0.35, 1, 1], 60, 3) - 0.55, 0, 1) * 4
	base = base * np.where(painted, 1 + 0.09 * mottle + 0.035 * grain - dirt, 1 + 0.25 * mottle + 0.12 * grain)[:, None]
	surface = surface.copy()
	surface[:, 0] += 0.10 * mottle + 0.06 * dirt
	return np.clip(base, 0, 1), np.clip(surface, 0.05, 1)


def build(name, assemble, fins, colours, surfaces, paint, points, sheet=2048, share=None, reach=0.25, thin=None):
	# A store's command line: -- OUT.glb OUT.json [--draft] [--cache DIR] [--images DIR]. thin(parts) gives
	# {node: (its part in fewer faces, each corner's normal, or None for one left as it was)}, laid as they are
	import sys

	import bpy
	import blend

	arguments, options = sys.argv[sys.argv.index("--") + 1 :], {}
	for option in ("--cache", "--images"):
		if option in arguments:
			i = arguments.index(option)
			options[option] = Path(arguments[i + 1])
			del arguments[i : i + 2]
	draft = "--draft" in arguments
	arguments = [a for a in arguments if a != "--draft"]
	bpy.ops.wm.read_factory_settings(use_empty=True)
	m = assemble()
	turns = fins(m)
	rig = {node: (m.place(at), None) for node, (at, _) in turns.items()}
	dress = blend.Dress(name, {"paint": sheet}, lambda part, island, finish: "paint", share or (lambda island, finish: 1), colours, surfaces, paint(m), reach=reach)
	cut = thin(m.parts) if thin else {}
	parts = {n: cut[n][0] if n in cut else p for n, p in m.parts.items()}
	blend.export(parts, rig, arguments[0], dress, draft, options.get("--cache"), images=options.get("--images"), normals={n: way for n, (_, way) in cut.items() if way is not None})
	document = {"frame": {"origin": {"station": m.origin, "about": "on the axis at the centre of gravity; stations are millimetres aft of the nose's tip"}}, "joints": {n: joint(engine(axis)) for n, (_, axis) in sorted(turns.items())}, "points": points(m), **measured(name)}
	Path(arguments[1]).write_text(json.dumps(document, indent="\t") + "\n")


def reached(m):
	# How far the store stands off its axis, and each fin's furthest corner, for a launcher to fit round
	places = np.vstack([m.store(np.array(p.vertices)) for p in m.parts.values()])
	tips = {}
	for node, part in sorted(m.parts.items()):
		if node.startswith("fin_"):
			q = m.store(np.array(part.vertices))
			tips[node] = m.engine(q[np.hypot(q[:, 1], q[:, 2]).argmax()])
	return {"up": round(float(places[:, 2].max()) / 1000, 5), "down": round(float(places[:, 2].min()) / 1000, 5), "side": round(float(np.abs(places[:, 1]).max()) / 1000, 5)}, tips


def circle(s, r, columns=COLUMNS):
	t = (np.arange(columns) + 0.5) * 2 * math.pi / columns
	return np.stack([np.full(columns, float(s)), r * np.sin(t), r * np.cos(t)], -1)


def section(y, z, bevel=0.0):
	(a, b), (c, d) = y, z
	if not bevel:
		return [(a, c), (b, c), (b, d), (a, d)]
	return [(a, c), (b, c), (b, d - bevel), (b - bevel, d), (a + bevel, d), (a, d - bevel)]


def smooth(stations, radii):
	# Radii between measured ones on a monotone cubic (Fritsch-Carlson)
	x, y = np.asarray(stations, float), np.asarray(radii, float)
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	m = np.concatenate([[d[0]], np.where(d[:-1] * d[1:] > 0, 3 * (h[:-1] + h[1:]) / ((2 * h[1:] + h[:-1]) / np.where(d[:-1] == 0, 1, d[:-1]) + (h[1:] + 2 * h[:-1]) / np.where(d[1:] == 0, 1, d[1:])), 0), [d[-1]]])

	def at(s):
		s = np.clip(np.asarray(s, float), x[0], x[-1])
		i = np.clip(np.searchsorted(x, s, side="right") - 1, 0, len(h) - 1)
		t = (s - x[i]) / h[i]
		return y[i] * (1 + 2 * t) * (1 - t) ** 2 + h[i] * m[i] * t * (1 - t) ** 2 + y[i + 1] * t * t * (3 - 2 * t) + h[i] * m[i + 1] * t * t * (t - 1)

	return at


def joint(axis, drive="control"):
	# A fin's turn in the points file, as the F/A-18C's missiles have theirs: axis in the engine's frame
	turn = round(math.pi, 5)
	return {"motion": "rotate", "axis": [round(float(v), 5) + 0.0 for v in axis], "drive": drive, "keys": [[-turn, -turn], [turn, turn]]}


def engine(v):
	# A direction from the store's frame to the engine's (x forward, y up, z right)
	return [-v[0], v[2], v[1]]
