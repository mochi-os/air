# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Fujian's paint: the flight deck, drawn from straight above with every line on it (deck()), and the colour, roughness, metalness and relief
# of any other point of her from its place, the way it faces and its finish (paint()). Every number is in facts.json, layout.paint. numpy only.
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE.parent, HERE) if str(p) not in sys.path]
from brush import Canvas, covered_at, eased, figure, mixed, noise, over, polygon, rectangle, ring, stroke, union  # noqa: E402

# How rough each finish is: a hull's paint catches a little of the sky, a deck's grit none
ROUGH = {"deck": 0.95, "deflector": 0.7, "grey": 0.6, "pale": 0.6, "white": 0.6, "red": 0.68, "yellow": 0.65, "orange": 0.6, "black": 0.55, "bore": 0.85, "dark": 0.85, "rubber": 0.9,
	"raft": 0.45, "steel": 0.42, "strut": 0.6, "pipe": 0.65, "louvre": 0.7, "slat": 0.75, "radar": 0.5, "track": 0.6, "plate": 0.6, "bronze": 0.4, "shade": 0.75, "pot": 0.7, "canvas": 0.9, "blue": 0.35}
RAFT = {"straps": (0.22, 0.34, 0.43, 0.51, 0.59, 0.67, 0.78), "width": 0.024, "seam": 0.018}   # a canister's straps as shares of its length, and how wide they and its seam are
METAL = {"steel": 0.75, "bronze": 0.8}
# Deck figures as strokes in a cell one wide and one and a half high
def _arc(x, y, across, up, first, last, steps=12):
	return [(x + across * math.cos(math.radians(first + (last - first) * i / steps)), y + up * math.sin(math.radians(first + (last - first) * i / steps))) for i in range(steps + 1)]


# The landing spots' figures by strokes, in a cell one wide and one and a half high, up from the foot
FIGURES = {"1": [[(0.28, 1.2), (0.55, 1.5), (0.55, 0)]], "2": [[*_arc(0.5, 1.04, 0.46, 0.46, 185, -38), (0.02, 0), (1, 0)]],
	"3": [_arc(0.48, 1.12, 0.42, 0.38, 165, -75), _arc(0.48, 0.39, 0.48, 0.39, 80, -165)],
	"4": [[(0.75, 0), (0.75, 1.5), (0, 0.45), (1, 0.45)]], "5": [[(0.92, 1.5), (0.14, 1.5), (0.08, 0.78), *_arc(0.47, 0.47, 0.49, 0.47, 128, -155)]]}


def course(points, radius, closed):
	# A line with its corners rounded: its points, and how far along each lies
	points = [np.array(p, float) for p in points]
	if closed:
		points = points[:-1]
	out = [] if closed else [points[0]]
	for i in range(0 if closed else 1, len(points) - (0 if closed else 1)):
		p, a, b = points[i], points[i - 1], points[(i + 1) % len(points)]
		a, b = (a - p) / np.hypot(*(a - p)), (b - p) / np.hypot(*(b - p))
		reach = radius / math.tan(math.acos(np.clip(a @ b, -1, 1)) / 2)
		middle = p + (a + b) / np.hypot(*(a + b)) * math.hypot(radius, reach)
		first, last = p + a * reach - middle, p + b * reach - middle
		for k in range(9):
			q = first + (last - first) * k / 8   # square corners only: a chord's points thrown out onto the arc
			out.append(middle + q / np.hypot(*q) * radius)
	if closed:
		out.append(out[0])
	else:
		out.append(points[-1])
	out = np.array(out)
	return out, np.r_[0, np.cumsum(np.hypot(*(out[1:] - out[:-1]).T))]


def beside(x, z, path):
	# How far along a course each place lies, and how far off it, outward (away from the middle of its points) positive
	points, along = path
	near, s, off = np.full(len(x), np.inf), np.zeros(len(x)), np.zeros(len(x))
	inside = points.mean(0)
	for a, b, first in zip(points, points[1:], along):
		way = b - a
		long = float(np.hypot(*way))
		if long < 1e-9:
			continue
		way = way / long
		t = np.clip((x - a[0]) * way[0] + (z - a[1]) * way[1], 0, long)
		d = np.hypot(x - a[0] - t * way[0], z - a[1] - t * way[1])
		side = (z - a[1]) * way[0] - (x - a[0]) * way[1]
		if (inside[1] - a[1]) * way[0] - (inside[0] - a[0]) * way[1] > 0:
			side = -side
		better = d < near
		near, s, off = np.where(better, d, near), np.where(better, first + t, s), np.where(better, np.copysign(d, side), off)
	return s, off


def banded(c, path, off, wide, tone, dash=None):
	# A band `wide` along a course, its middle `off` outside it; dash: period and length, as many whole ones as fit
	points, along = path
	reach = abs(off) + wide
	box = tuple((points[:, i].min() - reach, points[:, i].max() + reach) for i in (0, 1))

	def shape(x, z):
		s, o = beside(x, z, path)
		out = np.abs(o - off) - wide / 2
		if dash:
			period, on = dash
			step = along[-1] / max(1, round(along[-1] / period))
			d = s % step
			on = on * step / period
			out = np.maximum(out, np.where(d < on, -np.minimum(d, on - d), np.minimum(d - on, step - d)))
		return out
	c.paint(box, shape, tone)


def words(c, at, way, text, high, tone, amount=1.0):
	# Small figures in a row from `at` along `way`, standing up to its left
	(x0, z0), (a, b) = at, way
	pitch, wide = high * 0.78, high * 0.56
	reach = pitch * len(text) + high
	for k, digit in enumerate(text):
		c.paint(((x0 - reach, x0 + reach), (z0 - reach, z0 + reach)), lambda x, z: figure((x - x0) * a + (z - z0) * b, (x - x0) * b - (z - z0) * a, digit, k * pitch, -high / 2, wide, high, high * 0.17), tone, amount)


def colours(layout):
	tone = {k: np.array(v, np.float32) for k, v in layout["paint"]["colours"].items() if k != "note"}
	return {**tone, "bore": tone["black"]}   # a launcher's tubes, a finish by itself for build.py to shade open


# --- the flight deck ----------------------------------------------------------

def deck(layout, box, size):
	# The deck's paint from straight above, linear, on a sheet `size` texels across and down
	p, tone = layout["paint"], colours(layout)
	lines, landing = p["lines"], layout["landing"]
	c = Canvas(box, size, tone["deck"])
	number = lambda m: m["name"].rsplit("_", 1)[-1]

	# the landing area: s runs up its line from the ramp, t out from it to starboard
	a, b = np.array(landing["line"], float)
	way = (b - a) / np.hypot(*(b - a))
	at = lambda s, t: a + way * s + np.array([-way[1], way[0]]) * t
	far, stripes = lines["landing"]["far"], layout["stripes"]
	middle = lambda pair: (pair[0] + pair[1]) / 2
	wide = lambda pair: pair[1] - pair[0]
	near = -8.0
	for side in (-1, 1):
		c.line(at(near, side * middle(stripes["red"])), at(far, side * middle(stripes["red"])), wide(stripes["red"]), tone["line_red"], 0.95)
		for name in ("inner", "outer"):
			c.line(at(near, side * middle(stripes[name])), at(far, side * middle(stripes[name])), wide(stripes[name]), tone["line"])
		gap = (stripes["inner"][1], stripes["outer"][0])
		period, first, on = lines["landing"]["rung"]
		c.dashes(at(0, side * middle(gap)), at(far, side * middle(gap)), wide(gap) + 0.06, tone["line"], period, first, on)
	c.line(at(near, 0), at(far, 0), stripes["centreline"], tone["line"])
	period, first, on = lines["landing"]["yellow"]
	c.dashes(at(0, 0), at(far, 0), stripes["centreline"], tone["line_yellow"], period, first, on)
	# the white band along the ramp's edge
	edge = lines["landing"]["ramp"]
	c.paint(((edge[0], edge[1]), box[1]), lambda x, z: np.maximum(rectangle(x, z, edge[0], edge[1], -99, 99), np.abs((z - a[1]) * way[0] - (x - a[0]) * way[1]) - stripes["red"][0]), tone["line"])

	# red and white lanes and foul lines, a leg at a time
	for m in layout["markings"]:
		legs = lines["dashes"].get(m["name"])
		if not legs:
			continue
		stroke_ = m["strokes"][0]
		for (p0, p1), (period, first, on) in zip(zip(stroke_, stroke_[1:]), legs):
			if m["kind"] == "red_white":
				c.line(p0, p1, lines["lane"], tone["lane_red"], ends=lines["lane"] / 2)
				c.dashes(p0, p1, lines["lane"], tone["line"], period, first, on)
			else:
				c.dashes(p0, p1, lines["lane"] * 1.3, tone["lane_red"], period, first, on, 0.85)

	# boxes, bars, parking marks, spots
	kinds = {"yellow_box": (lines["box_yellow"], "yellow"), "white_line": (lines["white_line"], "line"), "white_number": (lines["number"], "line"), "parking": (lines["parking"], "yellow"),
		"landing_spot": (lines["spot"]["bar"], "yellow")}
	for m in layout["markings"]:
		if m["kind"] in kinds:
			width, paint_ = kinds[m["kind"]]
			for s in m["strokes"]:
				for p0, p1 in zip(s, s[1:]):
					c.line(p0, p1, width, tone[paint_], ends=width / 2 if len(s) > 2 else 0)
		elif m["kind"] == "parking_dotted":
			width, period, on = lines["parking_dotted"]
			for s in m["strokes"]:
				for p0, p1 in zip(s, s[1:]):
					c.dashes(p0, p1, width, tone["yellow"] * 0.9, period, 0.0, on, 0.8)
		elif m["kind"] == "yellow_dashed":
			width, period, on = lines["hatch"]
			for s in m["strokes"]:
				for p0, p1 in zip(s, s[1:]):
					c.dashes(p0, p1, width, tone["line_yellow"], period, 0.1, on)
		if m["kind"] == "landing_spot":
			spot, (x, z) = lines["spot"], m["middle"]
			radius, thick, long = spot["ring"]
			reach, eighth = radius + thick, math.pi / 4
			c.paint(((x - reach, x + reach), (z - reach, z + reach)), lambda u, v: np.maximum(np.abs(np.hypot(u - x, v - z) - radius) - thick / 2, np.abs((np.arctan2(v - z, u - x) + eighth / 2) % eighth - eighth / 2) * radius - long / 2), tone["yellow"])
			radius, thick = spot["disc"]
			c.paint(((x - 2, x + 2), (z - 2, z + 2)), lambda u, v: ring(u, v, x, z, radius, radius - thick), tone["yellow"])
			across, high, thick = spot["figure"]
			# read looking forward: up is ahead, and starboard to the right
			put = lambda q: (x + (q[1] / 1.5 - 0.5) * (high - thick), z + (q[0] - 0.5) * (across - thick))
			for s in FIGURES[number(m)]:
				for p0, p1 in zip(s, s[1:]):
					c.paint(((x - 1.2, x + 1.2), (z - 1.2, z + 1.2)), lambda u, v: stroke(u, v, put(p0), put(p1), thick), tone["yellow"])
		if m["kind"] == "white_box":
			# a white line inside a black and yellow one
			path, border = course(m["strokes"][0], lines["box_border"]["radius"], True), lines["box_border"]
			banded(c, path, -border["inside"], lines["box"], tone["line"])
			middle_ = -border["inside"] + lines["box"] / 2 + border["gap"] + border["wide"] / 2
			banded(c, path, middle_, border["wide"], tone["black"] * 1.6)
			banded(c, path, middle_, border["wide"], tone["yellow"], border["dash"])
		# what a parking mark carries: the bars where a wheel stops, the arrowheads, its small white figures
		for p0, p1 in m.get("bars", ()):
			c.line(p0, p1, lines["parking"], tone["yellow"])
		for tip, back in m.get("arrows", ()):
			(x0, z0), (x1, z1) = tip, back
			long = math.hypot(x1 - x0, z1 - z0)
			u = ((x1 - x0) / long, (z1 - z0) / long)
			head = [(x0, z0), (x1 - u[1] * 0.26, z1 + u[0] * 0.26), (x1 + u[1] * 0.26, z1 - u[0] * 0.26)]
			c.paint(((x0 - 2, x0 + 2), (z0 - 2, z0 + 2)), lambda x, z: polygon(x, z, head), tone["yellow"])
		for at_, way_, text in m.get("words", ()):
			words(c, at_, way_, text, lines["words"], tone["line"], 0.9)
	# the small white names beside what is let into the deck: too fine to read, a run of figures each
	for x, z, across, along in p["names"]:
		c.paint(((x - 1, x + 1), (z - 1, z + 1)), lambda u, v: np.maximum(rectangle(u, v, x - along / 2, x + along / 2, z - across / 2, z + across / 2), np.where((v - z + across / 2) % 0.16 < 0.12, -1, 0.04)), tone["line"], 0.75)
	for m in layout["markings"]:
		if m["kind"] == "black_pad":
			q = np.array(m["strokes"][0][:4])
			c.paint(tuple(zip(q.min(0), q.max(0))), lambda x, z: polygon(x, z, q), tone["rubber"] * 1.4)

	# the angled deck's front edge rolls over, and the side's grey begins short of the turn, over the lines that run to it
	front = lines["front"]
	c.line(*front["line"], front["wide"] * 2, tone["grey"])

	# the lifts: a black and yellow border on the deck round each, guide lines and a cross on it
	e = p["elevator"]
	for lift in layout["elevators"]:
		(x0, z0), _, (x1, z1), _ = lift["outline"]
		w, half = e["border"], e["border"] / 2
		path = course([(x0 - half, z1), (x0 - half, z0 - half), (x1 + half, z0 - half), (x1 + half, z1)], e["corner"], False)
		banded(c, path, 0, w, tone["black"] * 1.6)
		banded(c, path, 0, w * 0.94, tone["line_yellow"], (e["pitch"], e["pitch"] / 2))
		middle_, period, on = (x0 + x1) / 2, *e["dash"]
		for off, first, last in e["guides"]:
			c.dashes((middle_ + off, z0 + first), (middle_ + off, z0 + last), e["wide"], tone["line"], period, 0, on, 0.85)
		off, along, half = e["cross"]
		c.line((middle_ + off - half, z0 + along), (middle_ + off + half, z0 + along), 0.24, tone["yellow"])
		along, first, last = e["bar"]
		c.dashes((middle_ + first, z0 + along), (middle_ + last, z0 + along), e["wide"], tone["line"], period, 0, on, 0.85)
		c.line((x0, z1 - 0.1), (x1, z1 - 0.1), 0.18, tone["line"])
		for p0, p1 in (((x0, z0), (x1, z0)), ((x0, z0), (x0, z1)), ((x1, z0), (x1, z1))):
			c.line(p0, p1, 0.05, tone["black"])   # the joint

	# the tie-downs: a cup's dark rim with its bar across it
	t, keep = p["tiedown"], []
	(bx0, bx1), (bz0, bz1) = box
	clear = [((min(q[0] for q in d["deflector"]["hinge"]) - d["deflector"]["depth"] - 0.6, max(q[0] for q in d["deflector"]["hinge"]) + 0.6), (min(q[1] for q in d["deflector"]["hinge"]) - 0.6, max(q[1] for q in d["deflector"]["hinge"]) + 0.6)) for d in layout["catapults"]]
	for half in (0, 0.5):
		for i in range(int(bx0 / t["pitch"]) - 1, int(bx1 / t["pitch"]) + 2):
			for k in range(int(bz0 / t["pitch"]) - 1, int(bz1 / t["pitch"]) + 2):
				x, z = t["at"][0] + (i + half) * t["pitch"], t["at"][1] + (k + half) * t["pitch"]
				if any(u[0] < x < u[1] and v[0] < z < v[1] for u, v in clear):
					continue
				if any(abs((z - f[1]) * (g[0] - f[0]) - (x - f[0]) * (g[1] - f[1])) / math.dist(f, g) < 0.75 and f[0] - 1 < x < g[0] + 1 for f, g in (d["track"] for d in layout["catapults"])):
					continue
				keep.append((x, z))
	for x, z in keep:
		around = ((x - 0.2, x + 0.2), (z - 0.2, z + 0.2))
		c.paint(around, lambda u, v: ring(u, v, x, z, t["radius"], -1), tone["dark"], 0.5)
		c.paint(around, lambda u, v: ring(u, v, x, z, t["radius"] * 0.5, -1), tone["steel"] * 1.3, 0.6)

	# the catapults' tracks over all of it: pale plates, the slot, the cross plate at battery, the panels' groove
	track = p["track"]
	for d in layout["catapults"]:
		f, g = np.array(d["track"], float)
		u = (g - f) / np.hypot(*(g - f))
		c.line(f, g, track["half"] * 2 + 0.06, tone["dark"], 0.8)
		c.line(f, g, track["half"] * 2 - 0.02, tone["track"])
		long = float(np.hypot(*(g - f)))
		for s in np.arange(3.6, long, 3.6):
			c.line(f + u * s - np.array([-u[1], u[0]]) * track["half"], f + u * s + np.array([-u[1], u[0]]) * track["half"], 0.03, tone["dark"], 0.35)
		start = np.array(d["battery"], float)
		c.line(start + u * track["plate"][0], start + u * track["plate"][1], track["half"] * 2, tone["plate"])
		for s in (track["plate"][0], (track["plate"][0] + track["plate"][1]) / 2, track["plate"][1]):
			c.line(start + u * s - np.array([-u[1], u[0]]) * track["half"], start + u * s + np.array([-u[1], u[0]]) * track["half"], 0.05, tone["black"], 0.8)
		c.line(f + u * track["shuttle"], g - u * track["shuttle"], track["slot"], tone["black"], 0.95)
		h0, h1 = d["deflector"]["hinge"]
		x0, x1, z0, z1 = h0[0] - d["deflector"]["depth"] - 0.4, h0[0] + 0.35, min(h0[1], h1[1]) - 0.4, max(h0[1], h1[1]) + 0.4
		for p0, p1 in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1)), ((x0, z1), (x0, z0))):
			c.line(p0, p1, 0.06, tone["black"], 0.7)

	# her wear: broad patches, tyres' rubber down the landing area and along the tracks, grit
	x, z = np.meshgrid((np.arange(size[0]) + 0.5) / c.across + c.x0, (np.arange(size[1]) + 0.5) / c.down + c.z0)
	for start in range(0, size[1], 128):
		rows = slice(start, min(size[1], start + 128))
		u, v = x[rows].ravel(), z[rows].ravel()
		q = np.stack([u, np.zeros_like(u), v], -1).astype(np.float32)
		s, t_ = (u - a[0]) * way[0] + (v - a[1]) * way[1], (v - a[1]) * way[0] - (u - a[0]) * way[1]
		here = c.colour[rows].reshape(-1, 3)
		speck = mixed(np.floor(u / 0.04), np.zeros_like(u), np.floor(v / 0.04), 5) * 2 - 1
		tone_ = 1 + 0.045 * noise(q, (9, 1, 5), 6) + 0.04 * noise(q, 1.3, 7) + 0.045 * speck
		along = np.stack([s, np.zeros_like(s), t_], -1).astype(np.float32)
		tyres = np.exp(-(((np.abs(t_) - 2.4) / 1.5) ** 2)) + 0.5 * np.exp(-((t_ / 0.9) ** 2))
		dark = 0.3 * tyres * eased(noise(along, (14, 1, 0.22), 10), -0.1, 0.9) * eased(s, 20, 45) * (1 - eased(s, 95, 150))
		here = over(here, np.asarray(tone["rubber"]), np.clip(dark, 0, 1).astype(np.float32)) * tone_[:, None].astype(np.float32)
		c.colour[rows] = here.reshape(c.colour[rows].shape)
	return c


# --- everything else ------------------------------------------------------------

def draught(layout, x, y):
	# The draught figures, every 0.2 m, at the bow, amidships and the stern, on both sides. Their height is measured upright, so they are
	# taller along a plate that leans, as at the launch on her bulb (photos-1296)
	d = layout["paint"]["draught"]
	(wide, high), gap, width = d["size"], d["gap"], d["stroke"]
	out = np.full(len(x), np.inf)
	for name in ("bow", "middle", "stern"):
		at, first, last = d[name]
		for n in range(first, last + 1, 2):
			foot = n / 10 - d["zero"]
			mine = np.flatnonzero((np.abs(x - at) < 0.25) & (y > foot - 0.05) & (y < foot + high + 0.05))
			if len(mine):
				digits = f"{n}"
				takes = [width if k == "1" else wide for k in digits]
				left = -(sum(takes) + gap * (len(digits) - 1)) / 2
				for k, take in zip(digits, takes):
					out[mine] = np.minimum(out[mine], figure(x[mine] - at, y[mine], k, left + take - wide, foot, wide, high, width))
					left += take + gap
	return out


def paint(layout, place, normal, finish, names, node, nodes, sky, texel):
	# The colour (linear), the roughness, the metalness and the relief (metres) at each point. finish and node index names and nodes; sky is the
	# share of it the point sees; texel the metres each covers
	p, tone = layout["paint"], colours(layout)
	x, y, z = place.T.astype(np.float32)
	place = place.astype(np.float32)
	up = normal[:, 1] > 0.75
	colour = np.stack([tone[n] for n in names])[finish].astype(np.float32)
	rough = np.array([ROUGH[n] for n in names], np.float32)[finish]
	metal = np.array([METAL.get(n, 0.0) for n in names], np.float32)[finish]
	relief = np.zeros(len(x), np.float32)
	is_ = lambda *which: np.isin(finish, [i for i, n in enumerate(names) if n in which])
	on = lambda test: np.isin(node, [i for i, n in enumerate(nodes) if test(n)])

	# every paint a little uneven: broad patches, and where water has run
	broad, fine = noise(place, 2.2, 1), noise(place, 0.35, 2)
	runs = noise(place, (0.22, 3.5, 0.22), 3)
	uneven = 1 + 0.018 * broad + 0.014 * fine + np.where(up, 0, 0.02 * runs)
	metalwork = is_("grey", "white", "pale", "raft", "radar")
	floor = is_("deck")
	speck = mixed(np.floor(place[:, 0] / 0.03), np.floor(place[:, 1] / 0.03), np.floor(place[:, 2] / 0.03), 5) * 2 - 1
	uneven = np.where(floor, 1 + 0.05 * broad + 0.05 * fine + 0.05 * speck, uneven)
	relief[floor] = 0.00025 * speck[floor]
	colour *= uneven[:, None]

	# louvres: slats a hand apart, dark between
	k = np.flatnonzero(is_("louvre", "slat"))
	if len(k):
		slat = np.abs(((y[k] / 0.11) % 1) - 0.5)
		gap = eased(slat, 0.2, 0.42) * np.clip(0.06 / texel[k], 0, 1)
		colour[k] = over(colour[k], tone["dark"], 0.75 * gap)
		relief[k] -= 0.01 * gap

	# the life rafts' canisters: straps round each, the seam between its halves, a red mark on the end (film-j7-island-pier-1, photos-744)
	k = np.flatnonzero(is_("raft"))
	if len(k):
		for e in (e for g in layout["groups"].values() for e in g["fittings"] if e["paint"] == "raft"):
			long, foot, way = e["profile"][-1][0], np.array(e["foot"], np.float32), np.array(e["axis"], np.float32)
			from_foot = place[k] - foot
			t = from_foot @ way
			mine = np.flatnonzero((t > -0.05) & (t < long + 0.05) & (np.linalg.norm(from_foot - t[:, None] * way, axis=1) < 0.6))
			if not len(mine):
				continue
			i, t, rise = k[mine], t[mine], from_foot[mine][:, 1]
			strap = np.min([np.abs(t - u * long) for u in RAFT["straps"]], 0) - RAFT["width"] / 2
			colour[i] = over(colour[i], tone["strap"], 0.85 * covered_at(np.minimum(strap, np.abs(rise - 0.02) - RAFT["seam"] / 2), texel[i]))
			end = np.abs(normal[i] @ way) > 0.8
			across = np.linalg.norm(np.cross(from_foot[mine], way)[:, 1:2], axis=1)
			colour[i[end]] = over(colour[i[end]], tone["line_red"], covered_at(np.maximum(across[end] - 0.045, np.abs(rise[end] + 0.07) - 0.045), texel[i[end]]))

	side = np.abs(normal[:, 1]) < 0.6
	ship = on(lambda n: n == "hull")
	hull = ship & (np.abs(normal[:, 1] + 0.15) < 0.75) & is_("grey", "red")   # the bow's flare leans out by up to 55 degrees
	i = np.flatnonzero(hull)
	if len(i):
		# plates welded edge to edge, each a hair off its neighbours' shade, and dished between the frames behind it
		length, height = 11.0, 2.75
		row = np.floor((y[i] + 0.3) / height)
		along = x[i] / length + np.where(row % 2 == 0, 0.0, 0.5)
		plate = mixed(np.floor(along), row, np.sign(z[i]), 11) * 2 - 1
		colour[i] *= (1 + 0.012 * plate)[:, None]
		seam = np.minimum(np.abs(along - np.round(along)) * length, np.abs((y[i] + 0.3) / height - np.round((y[i] + 0.3) / height)) * height)
		bead = covered_at(seam - 0.01, texel[i])
		colour[i] *= (1 + 0.05 * bead)[:, None]   # her seams stand a shade lighter in photos-758
		relief[i] += 0.0012 * bead - 0.0011 * np.abs(np.sin(math.pi * x[i] / 0.8)) * np.abs(np.sin(math.pi * y[i] / 0.85))

	# the boot: faded and streaked where the sea washes it, weed at the water, scum below (photos-744 and 758)
	k = np.flatnonzero(ship & is_("red") & side)
	if len(k):
		q = place[k]
		long = noise(q * (1, 1, 0), (9, 0.05, 9), 12)
		wash = eased(y[k], -0.75, -0.35) * (1 - eased(y[k], 0.5 + 0.12 * noise(q, 6.0, 13), 0.85)) * (0.45 + 0.4 * long)
		colour[k] = over(colour[k], np.array([0.24, 0.13, 0.12], np.float32), np.clip(0.7 * wash, 0, 1))
		salt = np.exp(-(((y[k] - 0.12 - 0.05 * noise(q * (1, 0, 1), 3.0, 14)) / 0.05) ** 2)) * eased(noise(q, (2.5, 0.05, 2.5), 15), -0.1, 0.6)
		colour[k] = over(colour[k], tone["salt"], 0.22 * salt)
		deep = 1 - eased(y[k], -0.9, -0.2)
		colour[k] = over(colour[k], tone["scum"], np.clip(deep * (0.3 + 0.2 * noise(q, 1.6, 19)), 0, 1))
	k = np.flatnonzero(ship & is_("red") & ~side)
	colour[k] = over(colour[k], tone["scum"], np.clip(0.3 + 0.2 * noise(place[k], 1.6, 19), 0, 1))

	# the hull number, white with its shadow, on both bows; the draught figures
	n = p["number"]
	u = np.where(z > 0, x, 2 * n["middle"] - x)
	k = np.flatnonzero(hull & (u > 127.4) & (u < 136.8) & (y > 6.2) & (y < 13.4))
	if len(k):
		drawn = lambda a, b: np.maximum(union(*(polygon(a, b, o) for o in n["outline"])), -union(*(polygon(a, b, h) for h in n["holes"])))
		colour[k] = over(colour[k], tone["black"], covered_at(drawn(u[k] - n["shadow"][0], y[k] - n["shadow"][1]), texel[k]))
		colour[k] = over(colour[k], tone["white"] * (1 + 0.02 * fine[k, None]), covered_at(drawn(u[k], y[k]), texel[k]))
	marks = [p["draught"][q][0] for q in ("bow", "middle", "stern")]
	k = np.flatnonzero(hull & (np.min([np.abs(x - m) for m in marks], 0) < 0.25) & (y > -10) & (y < 5))
	if len(k):
		# read from outside on either side: the stations run the other way to port
		near = np.array(marks)[np.argmin([np.abs(x[k] - m) for m in marks], 0)]
		cover = covered_at(draught(layout, near + (x[k] - near) * np.sign(z[k]), y[k]), texel[k])
		colour[k] = over(colour[k], tone["black"], cover * (y[k] > layout["hull"]["boot"]))
		colour[k] = over(colour[k], tone["white"], cover * (y[k] <= layout["hull"]["boot"]))

	# the landing line carried over the ramp
	a, b = np.array(layout["landing"]["line"], float)
	way = (b - a) / np.hypot(*(b - a))
	k = np.flatnonzero(ship & (x < layout["landing"]["ramp"] + 0.05) & (y > 15.5) & is_("pale", "white", "grey"))
	if len(k):
		off = np.abs((z[k] - a[1]) * way[0] - (x[k] - a[0]) * way[1]) - p["stern"]["line"] / 2
		colour[k] = over(colour[k], tone["line_yellow"], covered_at(off, texel[k]))

	# the deflectors' edges, striped red and white as they stand up (photos-159); the control station's rim black and yellow
	slant = np.floor((x + z) / 0.36) % 2 == 0
	k = np.flatnonzero(on(lambda q: q.startswith("catapult_") and q.endswith("_deflector")) & (np.abs(normal[:, 1]) < 0.5) & (y > layout["deck"]["height"] - 0.3) & is_("deflector", "grey", "deck", "white"))
	colour[k] = np.where(slant[k, None], tone["line_red"], tone["white"])
	k = np.flatnonzero(on(lambda q: q == "catapult_console_bow") & (np.abs(normal[:, 1]) < 0.4) & (y > layout["deck"]["height"] - 0.16) & is_("grey", "pale", "white", "yellow"))
	colour[k] = np.where(slant[k, None], tone["line_yellow"], tone["black"])

	# steel handled and worn: brighter along its length, and a little rust in the hollows
	k = np.flatnonzero(is_("steel"))
	colour[k] *= (1 + 0.1 * noise(place[k], 0.08, 23) + 0.06 * noise(place[k], (0.5, 0.02, 0.02), 24))[:, None]

	# grime gathers where the sky is shut out; rain leaves its dust on what faces up
	shut = np.clip(1 - sky, 0, 1) ** 2
	grime = metalwork * shut * (0.09 + 0.05 * noise(place, 0.5, 20))
	colour = over(colour, np.array([0.10, 0.095, 0.085], np.float32), np.clip(grime, 0, 1).astype(np.float32))
	flat = metalwork & up & ~hull
	colour[flat] = over(colour[flat], np.array([0.30, 0.29, 0.26], np.float32), (0.10 + 0.07 * noise(place[flat], 0.6, 21)).astype(np.float32))
	dim = is_("black", "bore", "dark", "rubber")
	colour[dim] *= (1 + 0.12 * broad + 0.1 * fine)[dim, None]
	rough = np.clip(rough + 0.05 * fine + 0.1 * shut, 0.2, 1)
	return np.clip(colour, 0, 1), rough, metal, relief
