# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125's cabin and cockpit as shapes (claude/plans/air-h125.md, Contract:
# the cockpit), from interior.json's measurements. build.py draws the plain
# cabin seen through the windows with it, cockpit.py the pilot's own. Each
# function returns a mesh.py piece in the aircraft's millimetres.
import json
import math
from pathlib import Path

import numpy as np

from cockpit.forms import shell
from mesh import box, circle, curve, loft, merge, mirrored, outward, painted, prism, rod, tube, turned, unit

MEASURED = json.loads((Path(__file__).resolve().parent / "interior.json").read_text())


def turns(line, count):
	# A line of points resampled evenly on a smooth curve
	return curve(np.asarray(line, float), count)


class Panel:
	# The instrument panel's own plane: x to starboard of the airframe's
	# middle, y up from the big display's top edge, z out toward the seats
	def __init__(self):
		p = MEASURED["panel"]
		lean = math.radians(p["lean"])
		self.corner, self.start = np.array(p["corner"], float), p["corner_x"]
		self.across = np.array((0, 1.0, 0))
		self.up = np.array((-math.sin(lean), 0, math.cos(lean)))
		self.out = np.array((math.cos(lean), 0, math.sin(lean)))
		self.frame = (self.across, self.up, self.out)

	def at(self, x, y, z=0.0):
		return self.corner + self.across * (x - self.start) + self.up * y + self.out * z

	def face(self, outline, thick, z=0.0):
		# A flat plate on the panel, `thick` deep, its front at `z`
		return outward(loft([[self.at(x, y, h) for x, y in outline] for h in (z - thick, z)]))

	def block(self, x0, y0, x1, y1, thick, z=0.0, bevel=0.0):
		return box(self.at((x0 + x1) / 2, (y0 + y1) / 2, z - thick / 2), (abs(x1 - x0), abs(y1 - y0), thick), self.frame, bevel)


PANEL = Panel()


def half_floor(x):
	edge = MEASURED["floor"]["edge"]
	return float(np.interp(x, [p[0] for p in edge], [p[1] for p in edge])) if x < edge[-1][0] else float(np.interp(x, [edge[-1][0], 1900], [edge[-1][1], MEASURED["floor"]["half"]]))


def floor(width):
	# The floor, and the sills from its edges out and down to the skin;
	# width(x, z) is how far out the skin stands
	f = MEASURED["floor"]
	z = f["height"]
	rings, sills = [], []
	for x in (*np.arange(400, 1100, 50), *np.arange(1100, 2661, 130), 2715, f["aft"]):
		y = min(half_floor(x), width(x, z) - 40)
		if x > 2700:      # behind the pan that the holds' doors open on
			y = min(y, width(x, z - 68) - 49)
		rings.append([(x, -y, z), (x, y, z), (x, y, z - 12), (x, -y, z - 12)])
		if x > 930:
			foot = max(width(x, z - 68) - 30, y + 3) if x < 2700 else y + 3
			sills.append([(x, y, z), (x, min(y + 26, foot), z - 4), (x, foot, z - 60), (x, y, z - 70)])
	sill = outward(loft(sills))
	return merge(painted(outward(loft(rings)), "carpet"), painted(sill, "cabin"), painted(mirrored(sill), "cabin"))


def panel_sheet():
	return painted(PANEL.face(MEASURED["panel"]["outline"], MEASURED["panel"]["thick"]), "cabin")


def hood(skin, count=44):
	# One closed wall, so that neither side is ever seen from its back
	edge, free, edge_, free_, outside, inside = shell(MEASURED, PANEL.at, skin, count)
	rows = [edge, edge * 0.65 + free * 0.35, edge * 0.3 + free * 0.7, free, free_, free_ * 0.5 + edge_ * 0.5, edge_, *outside, *inside[::-1]]
	return painted(outward(loft(np.array(rows).transpose(1, 0, 2))), "hood")


def feet():
	# How far out the panel's foot reaches, to port and to starboard
	line = MEASURED["panel"]["outline"]
	return -line[0][0], line[-1][0]


def housing():
	# Behind the panel, the dark box that shuts the back
	port, starboard = (y - 22 for y in feet())
	low = PANEL.at(0, -229)[2]
	return painted(box((800, (starboard - port) / 2, (low + 1560) / 2), (120, starboard + port, 1560 - low), bevel=20), "hood")


def bar(width, fine=False):
	# The bar across under the panel and the open trays either side of it
	b, t = MEASURED["bar"], MEASURED["tray"]
	out = [painted(box((b["station"], 0, b["height"]), (b["wide"], 2 * min(b["half"], width(b["station"], b["height"]) - 25), b["deep"]), bevel=6), "cabin")]
	for side in (-1, 1):
		rings = []
		for x in np.linspace(b["station"] - 10, 600, 9):
			inner = feet()[side > 0] - 8
			reach = max(width(x, t["height"]) - 30, inner + 8)
			high = t["rim"] + (b["station"] - x) * 0.12
			rings.append([(x, side * inner, t["height"]), (x, side * (reach - 14), t["height"]), (x, side * reach, high), (x, side * (reach + 4), high), (x, side * (reach - 8), t["height"] - 8), (x, side * inner, t["height"] - 8)])
		out.append(painted(outward(loft(rings)), "hood"))
	return merge(*out)


def console():
	c = MEASURED["console"]
	wide = c["starboard"] - c["port"]
	side = [(x, z) for x, z in c["side"]]
	frame = ((1, 0, 0), (0, 0, 1), (0, -1, 0))
	ahead = c["front"]      # the wider box it stands against
	return painted(merge(outward(prism(side, wide, (0, (c["starboard"] + c["port"]) / 2, 0), frame)), outward(prism(ahead["outline"], 2 * ahead["half"], (0, 0, 0), frame))), "cabin")


def pedestal():
	# The outline, seen from the side, of the box the pilot's collective turns in: its front an arc about the lever's hinge
	c = MEASURED["collective"]
	b, x, z = c["box"], *c["foot"]
	turn = np.radians(np.arange(186, 77, -9))
	front = [(x + b["radius"] * math.cos(t), z + b["radius"] * math.sin(t)) for t in turn]
	return np.array([(front[0][0], MEASURED["floor"]["height"]), *front, *b["back"]], float)


def boot(middle, radius, height, steps=5, sides=20):
	# A round rubber boot on its flange
	profile = [(radius, 0), (radius, 6), (radius * 0.8, 10)]
	for k in range(steps):
		r = radius * (0.78 - 0.5 * k / steps)
		profile += [(r, 10 + (height - 10) * (k + 0.2) / steps), (r * 0.86, 10 + (height - 10) * (k + 0.9) / steps)]
	return painted(turned(profile, middle, (0, 0, 1), sides), "rubber")


def stick(side, sides=12):
	s = MEASURED["stick"]
	line = turns([(x, y, z) for x, y, z in s["tube"]], 26)
	foot, head = line[-1], np.array(s["head"], float)
	grip = turns([foot + (-6, 0, -14), foot + (8, 0, 12), (foot + head) / 2 + (4, 0, 0), head + (-6, 0, -14)], 9)
	out = merge(boot((s["flange"][0], s["flange"][1], MEASURED["floor"]["height"]), s["radius"], 92), painted(tube(line, s["thick"], sides), "rubber"),
		painted(tube(grip, [17, 21, 21, 19, 18, 18, 20, 24, 26], sides), "rubber"), painted(box(head + (-4, 0, 16), (74, 62, 56), ((1, 0, 0.35), (0, 1, 0), (-0.35, 0, 1)), bevel=14), "rubber"))
	return out if side > 0 else mirrored(out)


def collective(which, sides=12):
	c = MEASURED["collective"]
	y = c["across"][which]
	foot = np.array((c["foot"][0], y, c["foot"][1]))
	aft, fore = (np.array((x, y, z)) for x, z in c["grip"])
	head = np.array((c["head"][0], y + sum(c["span"]) / 2, c["head"][1]))
	way = unit(fore - aft)
	up = np.cross((0, 1, 0), way) * -1
	up = up if up[2] > 0 else -up
	low = MEASURED["floor"]["height"]
	out = [painted(tube([foot, aft], 13, sides), "rubber"), painted(tube([aft, fore], 23, sides), "rubber"), painted(turned([(27, 0), (27, 16)], aft - way * 8, way, sides), "rubber"),
		painted(box(head, (52, c["span"][1] - c["span"][0], 58), (way, (0, 1, 0), up), bevel=10), "rubber")]
	if which == 0:
		a, b = c["box"]["across"]
		out.append(painted(outward(prism(pedestal(), b - a, (0, (a + b) / 2, 0), ((1, 0, 0), (0, 0, 1), (0, -1, 0)))), "cabin"))
	else:
		shape = [(1522, low), (1765, low), (1765, low + 14), (1661, low + 66), (1590, low + 34), (1522, low + 10)]
		out.append(painted(outward(prism(shape, 150, (0, y, 0), ((1, 0, 0), (0, 0, 1), (0, -1, 0)))), "rubber"))
	return merge(*out)


def pedals(side, sides=10):
	p = MEASURED["pedal"]
	out = []
	for k, y in enumerate(p["across"]):
		foot, top = np.array((p["pin"][0], y, p["pin"][1] + 14)), np.array((p["bar"][0], y, p["bar"][1]))
		way = 1 if k else -1
		out.append(painted(tube(turns([foot + (0, 0, 52), (foot + top) / 2 + (-4, 0, 30), top + (0, way * 4, 0), top + (0, way * 50, 6), top + (4, way * 130, 8)], 14), 13, sides), "rubber"))
		out.append(painted(rod(foot, foot + (-6, 0, 56), 15, 14, sides), "metal"))
		out.append(painted(box(foot + (0, 0, -10), (74, 44, 12), bevel=4), "rubber"))
	piece = merge(*out)
	return piece if side > 0 else mirrored(piece)


def cushion(upper, under, half, edges, count):
	# A cushion between its side view's two lines, each of `edges` a share of
	# its half width and how far its top and its bottom are drawn in there
	upper, under = (turns([(x, 0, z) for x, z in line], count) for line in (upper, under))
	thick = np.maximum((upper - under)[:, 2], 0)
	rings = []
	for share, top, low in edges:
		over, below = upper.copy(), under.copy()
		over[:, 2] -= np.minimum(top, thick * 0.45)
		below[:, 2] += np.minimum(low, thick * 0.35)
		rings.append(np.vstack([over, below[::-1]]) + (0, share * half, 0))
	return painted(outward(loft(rings)), "seat")


def seat(side, slide=0.0):
	# A crew seat: a cushion and a high shell on two legs over rails, moved
	# `slide` forward along them
	s = MEASURED["seat"]
	pan = cushion(s["cushion"], s["under"], s["cushion_half"], [(-1, 22, 12), (-0.97, 8, 5), (-0.84, 2, 0), (-0.5, 10, 0), (0, 14, 0), (0.5, 10, 0), (0.84, 2, 0), (0.97, 8, 5), (1, 22, 12)], 14)
	face = np.array([(x, 0, z) for x, z in s["back"]])
	way = np.gradient(face, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	aft = np.stack([way[:, 2], np.zeros(len(way)), -way[:, 0]], 1)
	n = 26
	rows = turns(np.hstack([face, aft, np.array(s["half"], float)[:, None], np.array(s["deep"], float)[:, None]]), n)
	pad, shell = [], []
	for r in rows:
		p, a, w, d = r[:3], unit(r[3:6]), r[6], r[7]
		pad.append([p + a * q * d + (0, y * w, 0) for y, q in ((-1, 0.62), (-0.99, 0.2), (-0.86, 0), (-0.45, 0.16), (0, 0.2), (0.45, 0.16), (0.86, 0), (0.99, 0.2), (1, 0.62), (0.6, 0.66), (-0.6, 0.66))])
		shell.append([p + a * q * d + (0, y * w, 0) for y, q in ((-1.02, 0.6), (-0.6, 0.64), (0.6, 0.64), (1.02, 0.6), (1.0, 0.86), (0.7, 1.0), (0, 1.04), (-0.7, 1.0), (-1.0, 0.86))])
	out = [pan, painted(outward(loft(pad)), "seat"), painted(outward(loft(shell)), "shell")]
	outline = [(x, z) for x, z in s["leg"]]
	rails = []
	z = MEASURED["floor"]["height"]
	for y in s["rails"]:
		y -= s["across"]
		out.append(painted(outward(prism(outline, 9, (0, y, 0), ((1, 0, 0), (0, 0, 1), (0, -1, 0)))), "cabin"))
		rails.append(painted(box(((s["rail"][0] + s["rail"][1]) / 2, y, z + 8), (s["rail"][1] - s["rail"][0], 30, 14), bevel=3), "metal"))
	out.append(painted(box((1905, 0, 1290), (16, 302, 330), ((1, 0, -0.27), (0, 1, 0), (0.27, 0, 1)), bevel=4), "cabin"))
	moved, fixed = merge(*out), merge(*rails)
	piece = merge(([(x - slide, y, z) for x, y, z in moved[0]], *moved[1:]), fixed)
	return [(x, y + side * s["across"], z) for x, y, z in piece[0]], piece[1], piece[2]


def bench():
	# Four single seats across the back on one frame
	b = MEASURED["bench"]
	fore, aft = np.array([(x, 0, z) for x, z in b["back"]], float), np.array([(x, 0, z) for x, z in b["aft"]], float)
	wide = np.array(b["width"], float)
	rows = turns(np.hstack([fore, aft, wide[:, None]]), 24)
	one = [cushion(b["cushion"], b["under"], b["half"], [(-1, 24, 10), (-0.96, 8, 4), (-0.79, 0, 0), (-0.4, 8, 0), (0.4, 8, 0), (0.79, 0, 0), (0.96, 8, 4), (1, 24, 10)], 14)]
	back = []
	for r in rows:
		f, a, w = r[:3], r[3:6], r[6]
		d = a - f
		back.append([f + d * q + (0, y * w, 0) for y, q in ((-1, 0.6), (-0.98, 0.15), (-0.84, 0), (-0.4, 0.14), (0.4, 0.14), (0.84, 0), (0.98, 0.15), (1, 0.6), (0.9, 1), (-0.9, 1))])
	one.append(painted(outward(loft(back)), "seat"))
	one = merge(*one)
	out = [([(x, y + m, z) for x, y, z in one[0]], one[1], one[2]) for m in b["across"]]
	out.append(painted(box((2480, 0, 1118), (560, 1540, 34), ((1, 0, -0.17), (0, 1, 0), (0.17, 0, 1)), bevel=8), "cabin"))
	foot, head, high = b["leg"]
	for y in (-672, -224, 224, 672):
		out.append(painted(tube([(foot, y, MEASURED["floor"]["height"]), (head, y, high)], 11, 8), "cabin"))
	return merge(*out)


def roof_panel():
	# The ceiling's panel, its lamps, and the fuel and rotor brake levers
	r = MEASURED["roof"]
	out = [painted(outward(prism([(x, z) for x, z in r["side"]], 2 * r["fore"], (0, 0, 0), ((1, 0, 0), (0, 0, 1), (0, -1, 0)))), "hood")]
	for x, y, z in r["lamps"]:
		for s in (-1, 1):
			out.append(painted(turned([(20, 0), (22, -14), (17, -20), (17, -44), (14, -44)], (x, s * y, z), (0, 0, 1), 14), "hood"))
	for k, (x0, y0, z0, x1, y1, z1) in enumerate(r["levers"]):
		a, b = np.array((x0, y0, z0), float), np.array((x1, y1, z1), float)
		way = unit(b - a)
		up = np.cross(way, (0, 1, 0))
		out.append(painted(box((a + b) / 2, (np.linalg.norm(b - a) + 20, 16, 26), (way, (0, 1, 0), up), bevel=5), "danger" if k == 0 else "hood"))
	out.append(painted(rod((1440, -56, 2124), (1440, 66, 2124), 17, sides=12), "hood"))
	return merge(*out)


def boxes():
	b = MEASURED["box"]
	z = MEASURED["floor"]["height"]
	out = []
	for t in b["tubs"].values():      # open boxes: up the outside, over the rim and down inside
		rim, foot = np.array(t["rim"], float), np.array(t["foot"], float)
		inner, well = (q + (q.mean(0) - q) / np.linalg.norm(q.mean(0) - q, axis=1)[:, None] * 8 for q in (rim, foot))      # leaning as its outside does
		rings = [np.column_stack([q, np.full(len(q), h)]) for q, h in ((foot, z), (rim, t["high"]), (inner, t["high"]), (well, z + 8))]
		out.append(painted(outward(loft(rings)), "hood"))
	s = b["socket"]
	out.append(painted(outward(prism(s["side"], s["across"][1] - s["across"][0], (0, sum(s["across"]) / 2, 0), ((1, 0, 0), (0, 0, 1), (0, -1, 0)))), "cabin"))
	for x, y in b["knobs"]:
		out.append(painted(turned([(20, 0), (17, 6), (17, 24), (24, 26), (24, 34), (18, 36)], (x, y, z), (0, 0, 1), 16), "hood"))
	return merge(*out)


def screens():
	# The displays as plain dark faces a little proud of the panel, each moved to its place on it
	unit_ = MEASURED["panel"]["units"]
	put = lambda name, x, y, z=0.0: PANEL.at(x + unit_[name][0], y + unit_[name][1], z)
	block = lambda name, x0, y0, x1, y1, *how: PANEL.block(x0 + unit_[name][0], y0 + unit_[name][1], x1 + unit_[name][0], y1 + unit_[name][1], *how)
	out = [block("display", 84, -186, 377, 0, 22, 14, 4), block("navigator", -108, -207, 51, -140, 18, 10, 3)]
	glass = [block("display", 100, -170, 359, -12, 3, 16), block("navigator", -92, -200, 30, -147, 3, 12), block("engine", -93, -18, 17, 66, 3, 6), block("engine", -93, -115, 17, -31, 3, 6)]
	glass.append(turned([(36, 0), (36, 3)], put("standby", -170, 3.5, 11), PANEL.out, 24))
	glass.append(turned([(27, 0), (27, 3)], put("rotor", 169.5, 53.5, 5), PANEL.out, 24))
	out += [block("engine", -109, -138, 54, 90, 8, 4, 2), block("light", -101, 92, 62, 126, 8, 4, 2), block("starter", 62, 2, 130, 56, 8, 4, 2), block("rotor", 134, 10, 206, 99, 8, 4, 2), block("warning", 214, 10, 360, 70, 8, 4, 2)]
	out.append(turned([(40, -4), (40, 10), (36, 12)], put("standby", -170, 3.5), PANEL.out, 24))
	knobs = [turned([(9, 0), (9, 16), (8, 18)], put(name, x, y, 14), PANEL.out, 12) for name, x, y in (("display", 91, -162), ("display", 370, -160), ("light", -52, 107), ("light", -10, 107), ("standby", -204, -29))]
	return merge(painted(merge(*out, *knobs), "hood"), painted(merge(*glass), "display"))


def headlining(ring, depth):
	# The ceiling at a station, `depth` inside the skin's own ring there, flush with the trim round the doors
	way = np.gradient(ring, axis=0)
	n = np.stack([np.zeros(len(ring)), way[:, 2], -way[:, 1]], 1)
	n /= np.linalg.norm(n, axis=1)[:, None]
	n *= np.sign(n[len(n) // 2, 2]) or 1
	return ring - n * depth


def wall(ring, centre):
	# The rear wall, from the skin's own ring there
	w = MEASURED["wall"]
	middle = np.array((w["station"], 0, centre))
	edge = middle + (ring - middle) * w["share"]
	return painted(outward(loft([edge, edge + (8, 0, 0)])), "cabin")
