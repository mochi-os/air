# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-20's marks: its two-tone camouflage, pale borders, panel lines, fastener
# rows and lettering, read off photos laid flat on the skin (flat.py). Places are
# station aft, then height or side, metres (on a fin, along its plane from the
# foot); sizes in metres, line widths and fasteners in millimetres.
#
# The top is j20-port-above's, the flanks 63106's own (static-stbd-side,
# static-port), the port fin gear-transit-port, the starboard one takeoff-stbd-rear
# and fin-number, their inner faces port-above, the underside j20-plan-below and
# j20-underside-aft. Guessed: the starboard wing's outer edge of the dark patch
# ahead of the slat, which vapour hides; the port fin's inner face, the starboard's
# mirrored; the flap under the starboard fin, which the fin hides.
import json
import math
from pathlib import Path

import numpy as np

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())


def mark(kind, at, **more):
	return {"kind": kind, "at": [[round(float(x), 4), round(float(y), 4)] for x, y in at] if np.ndim(at) == 2 else at, **more}


def flipped(marks):
	# The same marks on the other side of the middle
	out = []
	for m in marks:
		at = [[x, -y] for x, y in m["at"]] if np.ndim(m["at"]) == 2 else [m["at"][0], -m["at"][1]]
		out.append({**m, "at": at, **({"lean": 180 - m["lean"]} if "lean" in m else {})})
	return out


def both(*marks):
	return [*marks, *flipped(marks)]


def fill(at, paint):
	return mark("fill", at, paint=paint)


def flowing(points, sharp=52, steps=6):
	# A closed outline through the points on a smooth curve (centripetal Catmull-Rom), straight into and out of each corner that turns more than `sharp` degrees
	p = np.array(points, float)
	n = len(p)
	ways = [p[(k + 1) % n] - p[k] for k in range(n)]
	turn = [abs(math.degrees(math.atan2(float(ways[k - 1][0] * ways[k][1] - ways[k - 1][1] * ways[k][0]), float(ways[k - 1] @ ways[k])))) for k in range(n)]
	out = []
	for k in range(n):
		b, c = p[k], p[(k + 1) % n]
		a = 2 * b - c if turn[k] > sharp else p[k - 1]
		d = 2 * c - b if turn[(k + 1) % n] > sharp else p[(k + 2) % n]
		t = np.cumsum([0, *(max(np.linalg.norm(v - u), 1e-6) ** 0.5 for u, v in ((a, b), (b, c), (c, d)))])
		for x in np.linspace(t[1], t[2], steps, endpoint=False):
			one, two, three = (((t[i + 1] - x) * u + (x - t[i]) * v) / (t[i + 1] - t[i]) for i, (u, v) in enumerate(((a, b), (b, c), (c, d))))
			four, five = ((t[2] - x) * one + (x - t[0]) * two) / (t[2] - t[0]), ((t[3] - x) * two + (x - t[1]) * three) / (t[3] - t[1])
			out.append(((t[2] - x) * four + (x - t[1]) * five) / (t[2] - t[1]))
	return out


def patch(at):      # one of the camouflage's
	return fill(flowing(at), "shade")


def seam(at, wide=5, dark=0.45, **more):
	return mark("joint", at, wide=wide, dark=dark, **more)


def gap(at, wide=11, dark=0.8, **more):      # round a door
	return mark("joint", at, wide=wide, dark=dark, **more)


def strips(at, wides, dark=0.86, closed=0):      # round a door, each side as wide as the photos show its dark filler, run on into the corners
	p = [np.array(q[:2], float) for q in at]
	out = []
	for k, wide in enumerate(wides):
		a, b = p[k], p[(k + 1) % len(p)]
		on = (b - a) / np.linalg.norm(b - a) * wide / 2000
		first, last = k == 0 and not closed, k == len(wides) - 1 and not closed
		out.append(gap([a if first else a - on, b if last else b + on], wide, dark))
	return out


def cut(door):
	# A main gear door's outline where its cut meets the skin, along the way it is cut (wells.py), its long sides at places
	# between their corners too: there it bows up to 30 mm off the line a chart draws from corner to corner
	from parts import skins
	from wells import SLANT, ground
	under, wall = ground(skins()[1], 51)
	run, out = np.linspace(-0.08, 0.08, 161), []
	for a, b in zip(np.array(door, float), np.roll(np.array(door, float), -1, 0)):
		for t in np.linspace(0, 1, 7)[:-1] if np.linalg.norm(b - a) > 0.3 else (0,):
			q = a + (b - a) * t + np.outer(run, SLANT)
			side, below = (np.abs([f(*p) for p in q]) for f in (lambda s, h, z: wall(s, h) - z, lambda s, h, z: under(s, z) - h))
			out.append(q[int((side * below / np.maximum(np.hypot(side, below), 1e-9)).argmin())])      # how far each stands off the skin
	return out


def screws(at, pitch=0.04, size=8, dark=0.26, **more):
	return mark("screws", at, pitch=pitch, size=size, dark=dark, **more)


def toothed(a, b, pitch=0.14, deep=0.06, wide=4, dark=0.36):
	# A joint in teeth from a to b
	a, b = np.array(a, float), np.array(b, float)
	along = b - a
	n = max(2, round(np.linalg.norm(along) / pitch) * 2)
	off = np.array([-along[1], along[0]]) / np.linalg.norm(along) * deep / 2
	return seam([a + along * k / n + off * (1 if k % 2 else -1) for k in range(n + 1)], wide, dark)


def meshed(outline, pitch=0.012, wide=3.5, dark=0.3):
	# An expanded metal mesh in an outline without hollows: rows of teeth, each a half tooth on from the last
	p = np.array(outline, float)
	q, out = np.roll(p, -1, 0), []
	for k, y in enumerate(np.arange(p[:, 1].min() + pitch / 2, p[:, 1].max(), pitch)):
		cut = (p[:, 1] <= y) != (q[:, 1] <= y)
		ends = (p[cut, 0] + (q[cut, 0] - p[cut, 0]) * (y - p[cut, 1]) / (q[cut, 1] - p[cut, 1]))
		low, high = ends.min() + 0.004, ends.max() - 0.004
		teeth = np.arange(math.ceil(low / pitch), math.floor(high / pitch) + 1)
		if len(teeth) > 1:
			out.append(seam([[x * pitch, y + pitch * 0.3 * (1 if (x + k) % 2 else -1)] for x in teeth], wide, dark))
	return out


def around(outline, off):
	# An outline without hollows, let out by `off` all round
	p = np.array(outline, float)
	way = np.roll(p, -1, 0) - p
	way /= np.linalg.norm(way, axis=1)[:, None]
	out = np.stack([way[:, 1], -way[:, 0]], -1)
	out *= np.sign(((p - p.mean(0)) * out).sum(1).sum())
	before, half = np.roll(out, 1, 0), np.roll(out, 1, 0) + out
	return (p + half * (off / (half * before).sum(1))[:, None]).tolist()


def box(x, y, long, high):
	return [[x - long / 2, y - high / 2], [x + long / 2, y - high / 2], [x + long / 2, y + high / 2], [x - long / 2, y + high / 2]]


def hexagon(x, y, long, high, point=0.35):
	a, b, c = long / 2, high / 2, max(long / 2 - high * point, 0.004)
	return [[x - a, y], [x - c, y + b], [x + c, y + b], [x + a, y], [x + c, y - b], [x - c, y - b]]


# --- above -----------------------------------------------------------------------
SPINE = [      # the dark patch behind the canopy, out to the starboard canard
	[7.735, 2.06], [7.73, 1.725], [7.7, 1.5], [7.6, 1.3], [7.45, 1.1], [7.25, 0.825], [7.05, 0.725], [6.9, 0.625], [6.775, 0.475], [6.69, 0.325], [6.65, 0.125], [6.66, -0.075], [6.725, -0.2], [6.9, -0.26],
	[7.025, -0.35], [7.125, -0.475], [7.25, -0.56], [7.45, -0.6], [7.65, -0.59], [7.8, -0.54], [7.86, -0.45], [7.88, -0.3], [7.865, -0.15], [7.83, 0.0], [7.835, 0.125], [7.885, 0.21], [7.975, 0.23], [8.125, 0.2],
	[8.275, 0.15], [8.4, 0.06], [8.525, -0.1], [8.675, -0.325], [8.825, -0.54], [8.95, -0.725], [9.075, -0.875], [9.2, -0.94], [9.375, -0.96], [9.55, -0.925], [9.75, -0.885], [9.9, -0.885], [10.1, -0.91],
	[10.325, -0.96], [10.475, -1.025], [10.6, -1.11], [10.725, -1.175], [10.875, -1.205], [11.0, -1.21], [11.2, -1.175], [11.4, -1.1], [11.575, -1.0], [11.675, -0.875], [11.725, -0.7], [11.735, -0.5], [11.74, -0.325],
	[11.775, -0.2], [11.9, -0.1], [12.025, -0.01], [12.11, 0.1], [12.15, 0.25], [12.16, 0.4], [12.125, 0.6], [12.09, 0.75], [12.025, 0.95], [11.94, 1.125], [11.825, 1.26], [11.675, 1.39], [11.575, 1.46], [11.49, 1.485],
	[11.4, 1.45], [11.325, 1.35], [11.275, 1.225], [11.24, 1.05], [11.175, 0.875], [11.05, 0.7], [10.9, 0.55], [10.75, 0.435], [10.6, 0.37], [10.525, 0.385], [10.465, 0.49], [10.415, 0.675], [10.375, 0.875],
	[10.325, 1.05], [10.225, 1.19], [10.075, 1.3], [9.9, 1.425], [9.75, 1.575], [9.65, 1.725], [9.55, 1.875], [9.475, 2.0], [9.44, 2.06]]
WING = [      # the port wing's
	[11.3, -2.3], [11.5, -1.99], [11.625, -1.875], [11.8, -1.76], [12.0, -1.695], [12.35, -1.68], [12.55, -1.725], [12.75, -1.85], [12.875, -2.025], [12.975, -2.25], [13.05, -2.425], [13.175, -2.65], [13.3, -2.85],
	[13.5, -3.075], [13.75, -3.25], [13.95, -3.36], [14.15, -3.40], [14.35, -3.375], [14.6, -3.275], [14.8, -3.165], [15.0, -3.135], [15.25, -3.19], [15.5, -3.3], [15.75, -3.44], [15.95, -3.505], [16.1, -3.52],
	[16.25, -3.475], [16.36, -3.39], [16.4, -3.225], [16.375, -2.9], [16.325, -2.7], [16.26, -2.5], [16.2, -2.25], [16.2, -2.075], [16.275, -1.9], [16.425, -1.81], [16.65, -1.775], [16.85, -1.81], [17.05, -1.9],
	[17.25, -2.0], [17.425, -2.225], [17.525, -2.525], [17.675, -2.75], [17.825, -2.925], [18.025, -3.075], [18.25, -3.16], [18.7, -3.2], [18.7, -6.7], [16.0, -6.7], [11.3, -2.7]]
TAIL = [      # the after body's, out over the starboard wing
	[12.0, 2.2], [12.25, 1.95], [12.5, 1.7], [12.8, 1.45], [13.05, 1.3], [13.25, 1.25], [13.55, 1.215], [13.8, 1.15], [13.975, 1.05], [14.125, 0.875], [14.25, 0.65], [14.325, 0.4], [14.35, 0.1], [14.31, -0.15],
	[14.225, -0.45], [14.175, -0.7], [14.2, -0.9], [14.3, -1.075], [14.5, -1.25], [14.7, -1.33], [14.925, -1.35], [15.1, -1.31], [15.25, -1.225], [15.4, -1.025], [15.55, -0.8], [15.75, -0.575], [15.95, -0.375],
	[16.15, -0.225], [16.4, -0.125], [16.6, -0.05], [16.8, 0.075], [17.0, 0.135], [17.2, 0.11], [17.35, 0.0], [17.45, -0.15], [17.55, -0.325], [17.7, -0.45], [17.9, -0.525], [18.1, -0.525], [18.225, -0.475],
	[18.3, -0.2], [18.15, 0.35], [18.125, 0.65], [18.075, 0.95], [18.025, 1.25], [18.025, 1.55], [17.95, 1.75], [17.85, 1.95], [18.2, 2.1], [18.7, 2.2], [18.7, 2.85], [18.2, 2.9], [17.8, 3.05], [17.5, 3.29],
	[17.4, 3.4], [17.225, 3.6], [17.025, 3.8], [16.85, 4.0], [16.725, 4.2], [16.68, 4.4], [16.7, 4.625], [16.8, 4.75], [16.95, 4.875], [17.04, 5.05], [17.04, 5.275], [16.975, 5.475], [16.85, 5.61], [16.7, 5.66],
	[16.525, 5.64], [16.425, 5.55], [16.375, 5.35], [16.3, 5.15], [16.2, 5.0], [16.075, 4.875], [16.0, 4.725], [15.95, 4.5], [15.875, 4.275], [15.75, 4.1], [15.55, 3.99], [15.375, 3.925], [15.25, 3.8], [15.175, 3.6],
	[15.025, 3.45], [14.85, 3.335], [14.6, 3.32], [14.35, 3.35], [14.1, 3.42], [13.8, 3.6], [13.5, 3.85], [13.2, 3.7], [12.0, 2.65], [11.85, 2.4]]
RADOME = [[-0.1, -0.7], [1.745, -0.66], [1.928, -0.43], [1.872, -0.372], [1.99, -0.256], [1.92, -0.196], [2.0, -0.112], [1.88, 0.0], [2.0, 0.112], [1.92, 0.196], [1.99, 0.256], [1.872, 0.372], [1.928, 0.43], [1.745, 0.66], [-0.1, 0.7]]
RIM = [      # the wing's pale border, starboard: over the root's strake, the slat, the tip and along the flaps' edge
	[9.3, 2.0], [11.8, 2.02], [12.05, 2.2], [12.35, 2.45], [12.65, 2.675], [12.875, 2.83], [16.27, 5.76], [16.725, 6.17], [17.825, 6.2], [18.0, 5.1], [18.2, 4.0], [18.42, 2.75], [18.498, 2.447], [18.95, 2.447], [18.4, 6.8], [16.0, 6.8], [9.3, 2.9]]
UNDER = [      # the same below: from the strake's edge in to the wheel's bulge, across to the slat's end and along its rear edge
	[9.307, 1.955], [10.126, 1.995], [10.3, 2.041], [10.58, 2.143], [10.84, 2.264], [11.19, 2.277], [11.78, 2.264], [12.1, 2.215], [12.51, 2.51], [12.8, 2.74], [16.27, 5.75], [16.725, 6.17], [17.8, 6.2], [17.97, 5.1], [18.17, 4.0], [18.38, 2.75], [18.458, 2.447], [18.95, 2.447], [18.4, 6.8], [16.0, 6.8], [9.307, 2.9]]
EDGE = [[21.12, 1.94], [21.15, 1.97], [21.4, 2.2], [21.4, 2.6], [19.89, 2.6], [19.89, 2.43]]
BOOM = {      # the tail booms' ends, starboard: where the pale paint begins, and the dark panel round the outer edge with its strip on to the tip
	"above": ([[19.62, 2.6], [19.62, 2.43], [20.05, 2.02], [20.48, 1.52], [20.48, 1.2], [21.4, 1.2], [21.4, 2.6]], [[20.05, 2.27], [20.465, 2.15], [20.71, 2.21], [20.82, 2.212], [20.86, 2.16], *EDGE]),
	"below": ([[19.62, 2.6], [19.62, 2.43], [20.0, 2.2], [20.485, 1.645], [20.49, 1.2], [21.4, 1.2], [21.4, 2.6]], [[20.19, 2.255], [20.36, 2.215], [20.63, 2.25], [20.8, 2.235], [20.87, 2.15], *EDGE])}
PATCH = [[20.575, 1.4], [20.575, 1.82], [20.83, 1.93], [20.97, 1.8], [20.97, 1.4]]


def boom(face):
	pale, dark = BOOM[face]
	return both(fill(pale, "edge"), fill(dark, "lens"), fill(PATCH, "aerial"))




def insignia(x, y, long, lean=0, wide=16, star=(1, 1)):
	return {"kind": "insignia", "at": [x, y], "long": long, "lean": lean, "wide": wide, "star": star, "paint": "star"}


def lid(height):
	# The groove round the canopy's lid, as a chart sees it: its distance out, or its height
	from parts import foot
	return gap(foot()[:, [0, 1 if height else 2]].tolist(), 9, 0.7)


def tip():      # the wing tip's formation strip
	f = FACTS["fittings"]["painted"]["wing"]
	a, b = (np.array([p[0], p[2]]) for p in f["line"])
	way = (b - a) / np.linalg.norm(b - a)
	across = np.array([-way[1], way[0]]) * f["half"]
	return [fill([a + across, b + across, b - across, a - across], "strip"), seam([a + across, b + across, b - across, a - across], 5, 0.5, closed=1)]


def above():
	out = [patch(SPINE), patch(WING), patch(TAIL), *both(fill([[19.04, 0.78], [18.63, 0.775], [18.5, 0.879], [18.63, 1.028], [18.437, 1.214], [18.41, 1.27], [19.04, 1.285]], "skirt")), *both(fill(RIM, "edge")), *boom("above"), fill(RADOME, "radome")]
	out += both(fill([[5.6, 1.62], [5.7, 1.70], [6.13, 1.08], [6.42, 1.12], [5.95, 1.82], [5.6, 1.82]], "edge"))      # the intake's upper lip
	out += [insignia(16.875, 3.785, 1.365, 90), insignia(16.89, -3.785, 1.365, 90), *both(*tip())]
	# the nose: its sight's window, the radome's fasteners, the panels ahead of the canopy
	out += [fill([[2.21, 0.0], [2.26, 0.062], [2.33, 0.0], [2.26, -0.062]], "aerial"), fill([[2.41, 0.062], [2.485, 0.0], [2.41, -0.062]], "black"), mark("stroke", [[2.365, 0.0], [2.415, 0.095], [2.52, 0.055], [2.56, 0.0], [2.52, -0.055], [2.415, -0.095]], closed=1, wide=7, paint="seam")]
	out += both(seam([[2.07, 0.036], [2.25, 0.164], [2.064, 0.332], [2.15, 0.436], [2.89, 0.532]]), screws([[2.03, 0.02], [2.12, 0.112], [2.03, 0.2], [2.08, 0.26], [1.98, 0.372], [2.03, 0.44], [1.86, 0.65]]), screws([[2.17, 0.47], [2.89, 0.565]], 0.05))
	out += [seam([[0.45, 0.0], [1.88, 0.0]], 4, 0.25), *both(seam([[0.62, 0.075], [1.86, 0.36]], 5, 0.3))]
	out += both(lid(False), mark("stroke", [[6.33, 0.08], [6.39, 0.14]], wide=8, paint="dark"), mark("stroke", [[6.33, 0.14], [6.39, 0.08]], wide=8, paint="dark"))
	# the spine
	out += [fill([[8.89, 0.0], [9.0, 0.11], [9.08, 0.11], [9.2, 0.0], [9.08, -0.1], [9.0, -0.1]], "pane"), fill([[13.77, 0.0], [13.86, 0.08], [13.95, 0.08], [14.04, 0.0], [13.95, -0.09], [13.87, -0.09]], "pane"), fill([[6.72, -0.13], [6.72, 0.12], [7.04, 0.12], [7.14, 0.0], [7.04, -0.13]], "pane"), seam([[6.93, 0.0], [7.0, 0.0]], 8, 0.6), fill([[7.32, -0.015], [7.4, 0.125], [7.54, 0.135], [7.645, -0.02], [7.54, -0.135], [7.42, -0.15]], "pane"), fill([[7.55, -0.2], [7.607, -0.135], [7.665, -0.2], [7.607, -0.265]], "pane"), fill([[7.565, 0.178], [7.625, 0.24], [7.685, 0.178], [7.625, 0.115]], "pane"), fill([[10.82, -1.45], [11.05, -1.45], [11.04, -1.73], [10.81, -1.73]], "grille")]
	row = lambda a, b, pitch=0.15, deep=0.09, wide=7, dark=0.5: toothed(a, b, pitch, deep, wide, dark)      # the back's, which stand out more than the flanks'
	out += [row([6.7, 0.0], [6.7, -0.6], 0.13, 0.05), row([7.17, 0.45], [7.17, -0.45], 0.13, 0.1), row([7.8, 1.9], [7.8, -1.9]), row([11.165, 0.42], [11.165, -1.9], 0.14, 0.07), row([12.47, 0.45], [12.47, -0.35])]
	out += [m for v in (0.38, 0.32, -0.35, -0.40) for m in (seam([[11.2, v], [13.5, v]], 5, 0.45),)] + both(screws([[11.2, 0.35], [13.5, 0.35]], 0.045), screws([[6.6, 0.5], [7.8, 0.52]], 0.05, 7, 0.18))
	out += [seam([[6.8, 0.5], [7.8, 0.5]], 4, 0.4), seam([[6.72, 0.16], [7.12, 0.16]], 4, 0.35), seam([[6.72, -0.13], [7.12, -0.13]], 4, 0.35), seam([[9.2, -0.47], [10.35, -0.40], [11.1, -0.36]], 5, 0.4), seam([[8.6, 0.54], [10.3, 0.43], [11.1, 0.39]], 5, 0.4)]
	out += [mark("stroke", [[u - w, v], [u + w, v]], wide=10, paint="dark") for u, v, w in ((7.95, -0.08, 0.025), (9.93, 0.05, 0.025), (11.36, -0.08, 0.025), (13.0, -0.02, 0.025))]
	out += both(seam([[8.3, 1.13], [8.44, 1.3], [9.25, 1.5], [9.3, 1.06], [8.45, 1.04]], closed=1), row([8.25, 1.35], [8.27, 1.85]), row([9.36, 0.95], [9.36, 1.75], 0.14, 0.08), row([9.97, 0.95], [9.97, 1.85], 0.14, 0.08), row([6.97, 1.1], [6.97, 1.75], 0.13, 0.06, 5, 0.4), seam([[7.0, 1.12], [11.15, 1.1]], 4, 0.3), seam([[7.0, 1.6], [7.75, 1.6]], 4, 0.35), seam([[10.75, 1.42], [11.1, 1.42], [11.2, 1.35]], 5, 0.5), seam([[12.0, 2.16], [12.32, 1.95]], 6, 0.6), screws([[7.05, 1.15], [11.1, 1.13]], 0.05, 7, 0.16), screws([[9.4, 1.88], [12.4, 1.86]], 0.05, 7, 0.16))
	out += [seam([[11.32, 0.035], [11.42, 0.2], [11.58, 0.2], [11.68, 0.035], [11.58, -0.13], [11.42, -0.13]], 4, 0.4, closed=1)]
	# the pale band of teeth across behind the main bay, and the pale bands aft from it either side of the middle and along each housing
	port = [[13.546, -1.045], [13.49, -0.975], [13.559, -0.894], [13.465, -0.822], [13.525, -0.752], [13.461, -0.679], [13.527, -0.61], [13.465, -0.544], [13.542, -0.484], [13.486, -0.421]]
	port_aft = [[13.634, -1.045], [13.578, -0.962], [13.646, -0.891], [13.571, -0.812], [13.64, -0.74], [13.578, -0.66], [13.646, -0.602], [13.59, -0.541], [13.659, -0.481], [13.602, -0.421]]
	fore = [*port, [13.549, -0.369], [13.549, -0.31], [13.499, -0.262], [13.571, -0.2], [13.502, -0.128], [13.575, -0.065], [13.527, -0.002], [13.575, 0.056], [13.506, 0.125], [13.577, 0.197], [13.505, 0.272], [13.54, 0.306], [13.484, 0.338], [13.546, 0.4], *([u, -v] for u, v in port[::-1])]      # starboard of 0.42 the photo is burnt out: as to port
	behind = [*port_aft, [13.64, -0.381], [13.665, -0.306], [13.615, -0.262], [13.687, -0.198], [13.617, -0.135], [13.687, -0.065], [13.64, 0.0], [13.687, 0.06], [13.617, 0.125], [13.687, 0.2], [13.617, 0.288], [13.637, 0.315], [13.637, 0.4], *([u, -v] for u, v in port_aft[::-1])]
	out += [fill([*fore, *behind[::-1]], "light"), *(seam(part, 6, 0.35) for part in (port_aft, behind[11:21], [[u, -v] for u, v in port_aft]))]
	out += [fill([[13.6, 0.315], [13.6, 0.4], [14.28, 0.4], [14.295, 0.355], [14.285, 0.315]], "light"), fill([[13.6, -0.306], [13.6, -0.385], [14.265, -0.385], [14.285, -0.345], [14.275, -0.306]], "light"), seam([[14.3, 0.3], [15.35, 0.295]], 5, 0.2), seam([[14.3, -0.345], [15.35, -0.35]], 5, 0.2), *both(fill([[13.6, 1.045], [13.6, 1.125], [14.29, 1.115], [14.26, 1.045]], "light"), seam([[13.6, 1.09], [14.27, 1.085], [14.75, 1.1]], 5, 0.5))]
	# the after body
	out += both(seam(hexagon(13.95, 1.35, 0.62, 0.42, 0.4), 4, 0.3, closed=1), row([14.24, 1.13], [14.24, 1.62], 0.15, 0.08), row([14.775, 0.37], [14.775, 1.62], 0.177, 0.1, 6, 0.4), seam([[16.2, 0.85], [16.46, 1.06], [16.22, 1.3]], 5, 0.4), seam([[16.75, 1.7], [17.2, 1.92]], 6, 0.6), seam(hexagon(15.55, 1.35, 0.4, 0.28, 0.6), 4, 0.35, closed=1), seam([[16.0, 0.36], [16.12, 0.56], [16.35, 0.37], [18.1, 0.37]], 5, 0.45), seam([[16.05, 0.3], [16.7, 0.3], [16.75, 0.2]], 4, 0.3), screws([[16.4, 0.4], [18.05, 0.4]], 0.045), seam(hexagon(16.27, 1.42, 0.62, 0.24, 0.5), 4, 0.3, closed=1), toothed([16.68, 0.05], [16.68, 0.3], 0.12, 0.05), toothed([17.63, 0.05], [17.63, 0.3], 0.12, 0.05), seam([[18.329, 1.164], [18.11, 0.969], [18.215, 0.845], [18.055, 0.745], [18.195, 0.636]], 4, 0.3), seam([[18.41, 1.27], [18.437, 1.214], [18.63, 1.028], [18.5, 0.879], [18.63, 0.775], [18.465, 0.645], [18.65, 0.5], [18.5, 0.355], [18.31, 0.35]], 4, 0.3), seam([[12.6, 1.78], [17.1, 1.68]], 4, 0.3), screws([[12.6, 1.82], [17.1, 1.72]], 0.05), screws([[13.4, 1.62], [16.3, 1.62]], 0.05, 7, 0.18))
	double = [[14.88, 0.08], [15.07, 0.25], [15.17, 0.25], [15.33, 0.1], [15.22, 0.0], [15.33, -0.1], [15.2, -0.21], [15.02, -0.2], [14.88, -0.08], [14.96, 0.0]]
	cross = lambda u, v, w: [mark("stroke", [[u - w, v - w], [u + w, v + w]], wide=9, paint="dark"), mark("stroke", [[u - w, v + w], [u + w, v - w]], wide=9, paint="dark")]
	out += [seam(double, 6, 0.4, closed=1), seam([[15.215, -0.005], [15.33, 0.095]], 18, 0.8), fill([[14.86, 0.003], [14.908, 0.056], [14.956, 0.003], [14.908, -0.05]], "patch"), *cross(14.92, 0.23, 0.04), fill([[14.375, -0.137], [14.444, -0.06], [14.537, -0.06], [14.61, -0.137], [14.531, -0.212], [14.444, -0.21]], "patch"), seam([[14.36, -0.14], [14.45, -0.04], [14.6, -0.04], [14.66, -0.14], [14.6, -0.24], [14.45, -0.24]], 5, 0.5, closed=1)]
	out += [seam([[15.28, -0.593], [15.35, -0.53], [15.293, -0.464], [15.35, -0.424]], 6, 0.5), seam([[15.35, -0.424], [15.74, -0.42], [15.817, -0.47], [15.73, -0.607], [15.64, -0.655], [15.357, -0.65], [15.28, -0.593]], 5, 0.3), seam([[15.3, -0.72], [15.5, -0.72]], 5, 0.4), seam([[16.07, 0.6], [16.4, 0.33], [16.85, 0.31]], 5, 0.45)]
	# the pale lids over the engines' fronts, and the frames round their louvres
	out += [fill([[16.19, 0.725], [16.19, 0.845], [16.37, 0.85], [16.385, 0.83], [16.385, 0.72]], "patch"), fill([[16.2, -0.547], [16.2, -0.643], [16.4, -0.643], [16.4, -0.547]], "patch"), seam([[16.06, 0.77], [16.18, 0.86], [16.36, 0.87], [16.46, 0.79], [16.36, 0.72], [16.1, 0.72]], 5, 0.5, closed=1), seam([[16.09, -0.605], [16.15, -0.69], [16.39, -0.69], [16.455, -0.6], [16.39, -0.515], [16.15, -0.515]], 5, 0.45, closed=1)]
	out += [seam([[16.93, 0.46], [16.985, 0.535], [17.25, 0.535], [17.31, 0.47], [17.31, 0.36]], 5, 0.5), seam([[16.93, -1.04], [16.985, -0.995], [17.24, -0.995], [17.285, -1.04], [17.285, -1.17], [17.24, -1.215], [16.985, -1.215], [16.93, -1.17]], 5, 0.5, closed=1)]
	corners = [[15.397, 0.328], [15.916, 0.337], [16.299, 0.013], [16.018, -0.333], [15.392, -0.377], [15.591, -0.215], [15.309, -0.003], [15.544, 0.175]]      # the auxiliary power unit's bare panel
	out += [fill(corners, "bare"), seam(corners, 5, 0.5, closed=1), *(mark("disc", [15.71, v], size=0.03, paint="black") for v in (-0.13, -0.09, -0.05, -0.01)), seam([[15.54, -0.155], [15.607, -0.07], [15.536, -0.005], [15.607, 0.065], [15.54, 0.135], [15.643, 0.214], [15.807, 0.214]], 6, 0.5), seam([[15.8, -0.235], [15.86, -0.21], [15.89, -0.165], [15.885, -0.13], [15.821, -0.07], [15.883, 0.007], [15.82, 0.075], [15.897, 0.135], [15.83, 0.207]], 6, 0.5), *cross(15.65, 0.26, 0.04), screws([[15.67, 0.2], [15.67, -0.16]], 0.036, 9, 0.4), screws([[15.75, 0.2], [15.75, -0.2]], 0.036, 9, 0.4)]
	# the wing: the sealant along the front of its skin behind the slat, nicked here and there; the slat's fasteners, the flaps' toothed border, the access panels
	lip = lambda y, back=0.0: [13.29 + 1.1542 * (y - 3.2) + back, y]
	out += both(fill([lip(2.77, -0.01), lip(5.745, -0.01), lip(5.745, 0.046), lip(2.77, 0.046)], "seal"), *(mark("stroke", [lip(y, -0.01), lip(y, 0.02)], wide=14, paint="dark") for y in (3.41, 3.98, 4.52, 4.61, 5.12, 5.38)))
	out += both(screws([[12.95, 2.76], [16.3, 5.66]], 0.05, 7, 0.2), seam([[13.05, 2.72], [16.4, 5.62], [16.95, 6.1]], 3, 0.25), toothed([17.86, 6.1], [18.42, 2.8], 0.17, 0.07, 4, 0.22), seam(hexagon(14.05, 3.18, 0.3, 0.2, 0.5), 4, 0.35, closed=1), seam(hexagon(16.35, 3.8, 0.34, 0.24, 0.8), 4, 0.25, closed=1), screws([[17.05, 6.1], [17.75, 3.1]], 0.06, 7, 0.2))
	out += both(seam(hexagon(15.67, 4.62, 0.34, 0.24, 0.5), 4, 0.25, closed=1), *(mark("stroke", [[u, v - 0.035], [u, v + 0.035]], wide=12, paint="dark") for u, v in ((13.76, 3.19), (14.01, 3.17), (15.29, 4.57), (15.57, 4.57))))
	out += both(*(mark("stroke", [[u, v - 0.035], [u, v + 0.035]], wide=5, paint="dark") for u, v in ((17.52, 3.45), (17.85, 3.53), (17.4, 5.59))), mark("disc", [17.2, 5.32], size=0.03, dark=0.4))
	out += both(seam([[19.85, 1.42], [18.9, 1.42], [18.77, 1.52], [18.9, 1.66], [19.9, 1.64]], 4, 0.3))
	for u, v in ((17.55, 5.62), (17.98, 3.53)):
		out += both(mark("stroke", [[u - 0.04, v - 0.04], [u + 0.04, v + 0.04]], wide=8, paint="dark"), mark("stroke", [[u - 0.04, v + 0.04], [u + 0.04, v - 0.04]], wide=8, paint="dark"))
	return out


WHEEL = {"top": 40, "aft": 36, "low": 20, "fore": 30}      # how wide the filler round the wheel's door is, millimetres


# --- below -----------------------------------------------------------------------
def below():
	bays, wells = FACTS["bays"]["main"], FACTS["wells"]
	out = both(seam([[12.93, 2.76], [16.29, 5.69], [16.25, 5.74]], 4, 0.35)); out += boom("below") + both(fill([[19.2, 1.485], [19.9, 1.485], [19.9, 1.2], [19.2, 1.2]], "shade"), fill([[19.6, 2.1], [19.65, 2.135], [19.71, 2.08], [19.65, 2.03]], "dark")); out += both(fill(UNDER, "edge"), fill([[5.6, 1.62], [5.72, 1.72], [6.07, 1.10], [6.645, 0.369], [6.9, 0.304], [7.1, 0.243], [6.292, 1.283], [5.98, 1.75], [5.6, 1.8]], "edge"), insignia(16.86, 3.77, 1.365, 90), *tip())
	out += [fill([[-0.1, -0.7], [1.53, -0.6], [1.57, -0.35], [1.46, -0.22], [1.55, -0.1], [1.47, 0.0], [1.55, 0.1], [1.46, 0.22], [1.57, 0.35], [1.53, 0.6], [-0.1, 0.7]], "radome")]
	out += [fill(hexagon(3.92, 0.0, 0.34, 0.2, 0.6), "aerial"), fill(hexagon(3.35, 0.0, 0.13, 0.1, 0.6), "aerial"), fill(hexagon(3.59, 0.0, 0.06, 0.05, 0.6), "aerial"), fill(hexagon(4.32, 0.0, 0.13, 0.1, 0.6), "aerial"), fill([[6.76, 1.0], [6.86, 1.1], [7.0, 1.1], [7.07, 0.98], [6.96, 0.88], [6.83, 0.89]], "aerial"), fill(hexagon(7.6, -0.62, 0.15, 0.11, 0.6), "aerial")]
	# the main bay's doors: hairlines on 63106, and a pale line either side of the one down the middle (j20-63106-static-stbd-front-low, -static-port-front)
	ahead, behind = bays["front"][0][0], bays["aft"][0][0]
	out += both(*strips(bays["front"], [9] * (len(bays["front"]) - 1), 0.6), *strips(bays["aft"], [12] * (len(bays["aft"]) - 1), 0.6), gap([bays["front"][-1], bays["aft"][-1]], 9, 0.55), seam([[bays["front"][2][0], 0.388], [bays["aft"][2][0], 0.388]], 6, 0.5), mark("stroke", [[ahead + 0.03, 0.017], [behind - 0.03, 0.017]], wide=14, paint="light"))
	out += [gap([[ahead, 0.0], [behind, 0.0]], 8, 0.6)]
	out += [gap(wells["nose"]["outline"], closed=1), gap(wells["slot"]["outline"], 8, 0.6, closed=1)]
	leg = cut(wells["leg"]["outline"])
	out += both(*strips([[p[0], p[2]] for p in leg], [30] * len(leg), 0.8, 1))
	for edge, wide in WHEEL.items():
		out += both(*strips([[p[0], p[2]] for p in wells["wheel"][edge]], [wide] * (len(wells["wheel"][edge]) - 1), 0.8))
	# the engines' bays: their front joint, toothed ones across, hatches, drains
	out += both(seam([[14.17, 0.05], [14.17, 1.2]], 5, 0.5), seam([[14.2, 0.05], [14.2, 1.2]], 4, 0.4), screws([[14.13, 0.05], [14.13, 1.2]], 0.035), screws([[14.24, 0.05], [14.24, 1.2]], 0.035), toothed([16.53, 0.27], [16.53, 1.18]), toothed([17.55, 0.27], [17.55, 1.15]), toothed([13.52, 0.05], [13.52, 0.95], dark=0.22), screws([[13.6, 1.2], [16.45, 1.2]], 0.045), seam([[12.9, 0.65], [14.15, 0.65]], 4, 0.35), seam([[14.25, 0.275], [16.5, 0.275], [16.5, 0.3]], 5, 0.4), screws([[14.25, 0.25], [16.5, 0.25]], 0.045), seam(hexagon(17.27, 0.8, 0.55, 0.31, 0.4), 4, 0.42, closed=1), seam(hexagon(14.5, 1.03, 0.36, 0.24, 0.5), 4, 0.3, closed=1), fill(hexagon(15.45, 0.73, 0.27, 0.15, 0.3), "grille"), seam(hexagon(18.4, 1.12, 0.3, 0.22, 0.6), 4, 0.35, closed=1), seam(hexagon(16.17, 0.7, 0.24, 0.17, 0.6), 4, 0.25, closed=1))
	out += [fill(box(u, v, 0.05, 0.05), "dark") for u, v in ((15.185, 0.415), (15.175, -0.975), (16.28, 0.8), (16.31, -0.86), (16.68, -0.72), (16.7, 0.62))]
	# the wing's roots and booms, the wing's access hatches
	strip = [[13.37, 1.844], [16.736, 1.844], [17.561, 2.283], [17.75, 2.372], [17.863, 2.374]], [[13.864, 1.625], [14.645, 1.633], [14.67, 1.647], [16.616, 1.647], [17.663, 2.164]]      # along the root, then out to the fairing: its outer edge and its inner
	out += both(*[seam(edge, 5, 0.45) for edge in strip], *[seam(cut, 5, 0.45) for cut in ([[13.864, 1.625], [14.107, 1.844]], [[15.253, 1.647], [15.471, 1.844]], [[16.845, 1.764], [16.736, 1.844]], [[17.656, 2.171], [17.561, 2.283]])],
		screws([[14.75, 1.667], [16.6, 1.667], [17.62, 2.17]], 0.055, 7, 0.3), screws([[13.72, 1.822], [16.72, 1.822], [17.53, 2.25]], 0.11, 7, 0.3))
	hatch = [[17.402, 1.582], [18.47, 1.582], [18.536, 1.647], [18.245, 1.884], [17.3, 1.72]]      # under the boom
	out += both(seam(hatch, 4, 0.35, closed=1), screws([[17.34, 1.705], [18.23, 1.86], [18.5, 1.647]], 0.055, 7, 0.25), seam([[15.9, 1.553], [15.954, 1.618], [16.39, 1.625], [16.456, 1.553]], 4, 0.3), screws([[15.97, 1.602], [16.38, 1.607]], 0.045, 7, 0.3))
	grille, pad = hexagon(16.19, 2.02, 0.22, 0.2, 0.9), [[14.107, 2.055], [14.107, 2.08], [14.19, 2.055], [14.19, 2.08], [14.28, 2.055], [14.28, 2.08]]
	out += both(seam(grille, 4, 0.35, closed=1), *[mark("disc", at, size=0.022, dark=0.5) for at in pad], mark("disc", [16.274, 2.127], size=0.03, dark=0.7),
		*[mark("stroke", [[u, v], [u + 0.07, v]], wide=14, paint="stencil") for u, v in ((13.32, 1.92), (14.71, 1.749), (14.72, 1.927), (16.3, 1.738), (16.32, 1.92), (17.13, 2.007), (17.08, 2.138), (17.85, 1.753), (17.82, 1.909))])
	out += both(screws([[12.9, 2.72], [16.4, 5.72]], 0.05, 7, 0.2), screws([[17.1, 6.1], [17.75, 3.2]], 0.06, 7, 0.2), screws([[15.0, 1.9], [15.0, 4.6]], 0.06, 7, 0.14), mark("disc", [15.2, 3.755], size=0.07, paint="black"))
	# the fingers that close the hinge under the wing, beside each fairing and across it, and the edge ahead of the hinge elsewhere
	turn = lambda y, back: [17.915 + (y - 2.47) * (17.105 - 17.915) / (6.505 - 2.47) + back, y]
	for first, last, parted, inner, outer in ((2.475, 3.355, 17.836, 2.745, 3.085), (4.9, 5.4, 17.385, 4.975, 5.25)):
		out += both(*(seam([turn(a, 0.036), turn(b, 0.046)], 9, 0.8) for a, b in ((first, inner), (outer, last))), *(seam([turn(y, -0.05), turn(y, 0.036)], 5, 0.5) for y in np.arange(first + 0.02, last, 0.0535) if not inner < y < outer),
			*(seam([[parted + 0.006, y], [parted + 0.075, y]], 5, 0.25) for y in np.arange(inner + 0.03, outer - 0.02, 0.05)), seam([turn(last, -0.06), turn(last, 0.046)], 5, 0.5))
	out += both(*(seam([turn(a, back), turn(b, back)], 4, 0.4) for a, b in ((3.36, 4.87), (5.41, 6.47)) for back in (-0.062, 0.014)))
	out += [mark("disc", [13.9, 3.2], size=0.04, paint="black")]
	for u, v, half in ((13.95, 3.24, 0.04), (14.13, 3.16, 0.06), (14.36, 3.27, 0.07), (14.55, 3.13, 0.025), (14.67, 3.18, 0.045), (14.96, 3.24, 0.04), (15.13, 3.18, 0.045), (15.25, 3.25, 0.045), (15.38, 3.17, 0.06), (15.245, 3.675, 0.12),
		(15.48, 4.65, 0.06), (15.66, 4.56, 0.06), (15.88, 4.67, 0.07), (16.07, 4.53, 0.025), (16.2, 4.58, 0.045), (16.48, 4.645, 0.045), (16.66, 4.58, 0.045), (16.78, 4.65, 0.05), (16.91, 4.58, 0.055),
		(13.96, -3.14, 0.07), (14.36, -3.13, 0.08), (14.55, -3.27, 0.025), (14.66, -3.23, 0.045), (14.95, -3.15, 0.045), (15.25, -3.15, 0.055), (15.4, -3.28, 0.12), (15.25, -3.82, 0.1),
		(15.49, -4.54, 0.07), (15.9, -4.53, 0.075), (16.08, -4.67, 0.025), (16.5, -4.56, 0.045), (16.65, -4.62, 0.03), (16.78, -4.55, 0.055)):      # two lines of lettering each, by the hatches, slanting one way on both wings
		for off in (-0.012, 0.012):
			out += [mark("stroke", [[u - half * 0.77 - off * 0.64, v - half * 0.64 + off * 0.77], [u + half * 0.77 - off * 0.64, v + half * 0.64 + off * 0.77]], wide=11, paint="stencil")]
	out += [*both(seam([[1.75, 0.0], [1.82, 0.15], [1.74, 0.3], [1.85, 0.5]], 4, 0.4), screws([[2.5, 0.42], [4.45, 0.45]], 0.05, 7, 0.2), seam([[2.95, 0.25], [2.95, 0.5]], 4, 0.3), toothed([8.75, 1.15], [8.75, 1.4], 0.1, 0.05), seam([[7.9, 1.2], [12.4, 1.2]], 3, 0.25))]
	return out


# --- the flanks ------------------------------------------------------------------
def flank(right):
	bays, wells = FACTS["bays"]["side"], FACTS["wells"]
	leg = cut(wells["leg"]["outline"])
	screen, aerial = [[6.106, -0.006], [6.282, 0.182], [6.476, 0.164], [6.585, -0.046], [6.449, -0.232], [6.203, -0.206]], [[7.001, -0.062], [7.122, 0.132], [7.356, 0.129], [7.473, -0.075], [7.368, -0.272], [7.123, -0.268]]
	frame = [[6.028, 0.005], [6.266, 0.213], [6.527, 0.196], [6.653, -0.039], [6.494, -0.258], [6.167, -0.236]]      # the joint round the mesh and its row of screws
	band = [[3.219, 0.137], [3.225, 0.178], [3.853, 0.227], [3.86, 0.187]]      # what both formation strips lie in
	out = [fill([[-0.1, -1.2], [1.45, -0.6], [1.56, -0.44], [1.51, -0.37], [1.645, -0.28], [1.613, -0.195], [1.77, 0.07], [1.745, 0.145], [1.96, 0.46], [1.92, 0.49], [2.02, 0.59], [2.02, 0.8], [-0.1, 0.8]], "radome")]
	out += [fill([[5.4, 0.42], [5.4, -0.80], [6.385, -0.80], [6.345, -0.69], [6.27, -0.46], [6.186, -0.235], [6.087, -0.004], [5.996, 0.305], [5.9, 0.42]], "edge"), screws([[5.871, 0.207], [5.929, -0.016], [5.978, -0.132]], 0.042, 7, 0.2), screws([[6.045, 0.069], [6.046, -0.146]], 0.042, 7, 0.2), screws([[5.99, -0.193], [6.17, -0.217]], 0.045, 7, 0.2)]      # the intake's side lip
	out += [fill(screen, "window"), fill(aerial, "aerial")]
	out += [seam(frame, 5, 0.45, closed=1), seam(around(aerial, 0.005), 4, 0.35, closed=1), fill(band, "shade")]
	out += [seam([[5.851, 0.218], [6.026, 0.22], [6.266, 0.213]], 4, 0.35), seam([[6.527, 0.196], [6.608, 0.193], [6.657, 0.277], [7.05, 0.3], [7.09, 0.172], [7.73, 0.158]], 4, 0.35), seam([[5.987, -0.205], [6.2, -0.236], [6.75, -0.28], [7.76, -0.31]], 4, 0.4), screws([[6.66, 0.0], [6.55, -0.21]], 0.04, 7, 0.25)]
	out += meshed(screen)
	out += [fill([screen[0], [6.142, 0.032], [6.135, -0.066]], "aerial"), mark("stroke", screen, closed=1, wide=8, paint="aerial"), mark("stroke", aerial, closed=1, wide=6, paint="white")]      # the pale sealant round each
	pale = [[2.1275, -0.15], [2.152, -0.1145], [2.635, -0.1845], [2.66, -0.23], [2.635, -0.2685], [2.18, -0.2125]]
	pair = [[4.245, -0.167], [4.30, -0.0865], [4.392, -0.083], [4.441, -0.16], [4.413, -0.23], [4.4375, -0.29], [4.392, -0.37], [4.2975, -0.3735], [4.245, -0.30], [4.273, -0.23]]
	out += [fill(pale, "aerial"), seam(pale, 5, 0.4, closed=1), fill(pair, "aerial"), seam(pair, 5, 0.4, closed=1), screws(around(pale, 0.026), 0.096, 8, 0.3, closed=1)]
	out += [screws([[4.213, -0.167], [4.285, -0.058], [4.407, -0.055], [4.473, -0.158], [4.447, -0.23], [4.47, -0.29], [4.408, -0.4], [4.283, -0.402], [4.213, -0.302], [4.241, -0.233]], 0.052, 8, 0.3, closed=1)]
	# the nose's panels under the chine, then over it
	out += [seam([[1.88, 0.1375], [1.92, 0.085], [1.8125, -0.0725], [1.7775, -0.195], [1.7775, -0.2825], [1.725, -0.37]], 4, 0.3), screws([[1.80, 0.12], [1.83, 0.06], [1.68, -0.195], [1.71, -0.28], [1.6, -0.42]], 0.04, 7, 0.3), screws([[1.93, 0.13], [1.96, 0.07], [1.86, -0.09], [1.82, -0.2], [1.82, -0.3]], 0.04, 7, 0.3), screws([[2.46, 0.12], [2.46, -0.16]], 0.05), screws([[1.97, 0.16], [2.96, 0.235]], 0.045)]
	hatch = [[2.97, 0.225], [3.03, 0.057], [4.49, 0.043], [4.65, -0.2475], [4.525, -0.4575], [3.04, -0.4645], [2.96, -0.33]]
	out += [seam(hatch, 5, 0.45), screws([[3.06, 0.03], [4.46, 0.018]], 0.045), screws([[4.46, 0.018], [4.6, -0.2475], [4.49, -0.43]], 0.045), screws([[3.07, -0.435], [4.49, -0.43]], 0.045), screws([[3.0, 0.2], [3.04, 0.085], [4.5, 0.07], [4.69, -0.25]], 0.045), seam([[4.7175, 0.323], [4.53, 0.033]], 4, 0.4)]
	out += [seam([[3.14, 0.1375], [3.22, 0.2145], [3.91, 0.26], [3.86, 0.162]], 5, 0.5, closed=1), seam([[2.845, -0.125], [3.02, -0.1075], [3.055, -0.195], [3.0, -0.3175], [2.9, -0.3175]], 4, 0.4, closed=1), screws([[2.83, -0.1], [3.03, -0.08], [3.08, -0.195], [3.02, -0.345], [2.88, -0.345]], 0.04)]
	out += [mark("stroke", [[2.07, -0.25], [2.15, -0.325]], wide=7, paint="dark"), mark("stroke", [[2.07, -0.325], [2.15, -0.25]], wide=7, paint="dark"), seam([[2.6, -0.545], [5.8, -0.64]], 4, 0.25), screws([[2.6, -0.52], [4.9, -0.6]], 0.05, 7, 0.18)]
	out += [seam([[1.92, 0.155], [2.19, 0.53], [2.3, 0.545], [3.0, 0.585], [3.15, 0.47], [3.18, 0.38], [3.14, 0.26]], 5, 0.42), screws([[1.97, 0.18], [2.2, 0.5], [2.98, 0.555], [3.11, 0.46]], 0.045), seam([[3.15, 0.47], [3.587, 0.495], [3.615, 0.47], [3.57, 0.38], [3.61, 0.288]], 4, 0.4), seam([[3.615, 0.47], [4.44, 0.53], [4.51, 0.43], [4.46, 0.35]], 5, 0.4), screws([[2.02, 0.59], [1.98, 0.48], [1.8, 0.17]], 0.045)]
	out += [seam([[5.54, 0.84], [5.594, 0.75], [5.56, 0.575], [5.49, 0.52]], 4, 0.4), screws([[5.52, 0.84], [6.17, 0.855]], 0.045), screws([[5.57, 0.8], [5.62, 0.75], [5.59, 0.575]], 0.045)]
	out += [mark("stroke", [[4.578, 0.705], [4.795, 0.71], [4.71, 0.575]], closed=1, wide=9, paint="white"), fill([[4.66, 0.665], [4.725, 0.667], [4.725, 0.69], [4.768, 0.655], [4.735, 0.63], [4.705, 0.605], [4.672, 0.628], [4.625, 0.655]], "white")]
	drop = [[6.458, -0.49], [6.526, -0.45], [6.652, -0.409], [6.804, -0.40], [6.948, -0.449], [7.049, -0.535], [6.984, -0.593], [6.894, -0.638], [6.769, -0.634], [6.634, -0.589], [6.526, -0.53]]      # round the drop-shaped housing
	out += [seam(flowing(drop, 60), 4, 0.35, closed=1), screws([[6.5, -0.49], [6.66, -0.425], [6.8, -0.418], [6.93, -0.46]], 0.045, 7, 0.3), screws([[6.53, -0.515], [6.64, -0.57], [6.77, -0.615], [6.89, -0.62]], 0.045, 7, 0.3)]
	out += [screws(around(panel, 0.028), 0.045, 7, 0.24, closed=1) for panel in (screen, aerial)]
	if not right:
		arrow = [[7.328, -0.663], [7.432, -0.631], [7.432, -0.644], [7.641, -0.645], [7.641, -0.697], [7.436, -0.694], [7.436, -0.703]]
		out += [mark("stroke", arrow, closed=1, wide=9, paint="white"), *(fill(box(7.495 + 0.022 * k, -0.67, 0.014, 0.02), "white") for k in range(4)), seam([[7.164, -0.5285], [7.294, -0.5285], [7.344, -0.62], [7.299, -0.717], [7.164, -0.717], [7.115, -0.611]], 3, 0.25, closed=1), seam(hexagon(7.546, -0.514, 0.18, 0.148, 0.5), 3, 0.25, closed=1)]
		out += [mark("disc", [4.08, -0.4855], size=0.098, paint="dark"), mark("disc", [4.497, -0.496], size=0.098, paint="dark")]
	out += [lid(True)]
	# the housing: the side bay's door and its covers, the wheel's door, the star
	door = [[p[0], p[1]] for p in bays["outline"]]
	out += strips(door, [36, 25, 15, 28, 34, 32], 0.7, 1) + [s for cover in bays["covers"] for s in strips(cover, [28, 16, 28, 16], 0.7, 1)]
	for cover in bays["covers"]:      # their lower halves, on the housing itself
		a, b = min(cover, key=lambda p: p[0]), max(cover, key=lambda p: p[0])
		out += [gap([a[:2], [a[0] + 0.033, a[1] - 0.060], [b[0] - 0.036, b[1] - 0.060], b[:2]], 18, 0.7)]
	out += [s for edge, wide in WHEEL.items() for s in strips(wells["wheel"][edge], [wide * 0.8] * (len(wells["wheel"][edge]) - 1), 0.7)] + strips(leg, [24] * len(leg), 0.7, 1)
	out += [seam([[11.07, -0.28], [11.13, -0.28]], 4, 0.3), seam([[6.35, -0.62], [7.8, -0.72], [11.2, -0.8]], 4, 0.22), screws([[7.55, 0.05], [7.7, -0.24], [7.86, -0.6]], 0.05, 7, 0.2), screws([[8.0, 0.0], [10.9, -0.07]], 0.06, 7, 0.16)]
	out += [seam([[13.9, -0.2], [13.9, -0.98]], 4, 0.35), toothed([14.9, -0.25], [14.9, -0.98], dark=0.3), screws([[13.95, -0.3], [16.0, -0.393]], 0.05, 7, 0.2), insignia(16.776, -0.535, 1.342, 0, star=(1.075, 0.945)), toothed([17.6, -0.3], [17.6, -0.8], dark=0.3)]
	return out


# --- the canards and the fins ---------------------------------------------------------
CANARD = [[7.2, 2.0], [7.22, 2.1], [8.78, 3.56], [9.25, 3.57], [9.0, 2.0]]      # inside the pale border


def bordered(field, reach, paint):
	return [fill([[reach[0], reach[2]], [reach[1], reach[2]], [reach[1], reach[3]], [reach[0], reach[3]]], "edge"), fill(field, paint)]


def canard(face):
	out = []
	right = [[7.78, 1.9], [7.76, 2.1], [7.8, 2.25], [7.9, 2.43], [8.02, 2.56], [8.16, 2.65], [8.4, 2.74], [8.55, 2.82], [8.68, 2.93], [8.76, 3.07], [8.85, 3.22], [8.95, 3.34], [9.07, 3.4], [9.23, 3.43], [9.0, 1.9]]
	left = [[7.24, -2.24], [7.32, -2.215], [7.5, -2.225], [7.7, -2.3], [7.85, -2.4], [7.97, -2.53], [8.1, -2.65], [8.25, -2.72], [8.38, -2.73], [8.5, -2.65], [8.6, -2.48], [8.7, -2.33], [8.82, -2.24], [9.0, -2.185], [9.25, -3.5], [8.78, -3.52]]
	for side in (1, -1):
		field = [[u, v * side] for u, v in CANARD]
		out += [fill([[6.4, 1.5 * side], [9.8, 1.5 * side], [9.8, 4.1 * side], [6.4, 4.1 * side]], "edge"), fill(field, "skin")]
		if face == "above":
			out += [patch(right if side > 0 else left)]
		out += [toothed([9.08, 2.05 * side], [9.32, 3.5 * side], 0.17, 0.06, 4, 0.22), seam([[7.4, 2.4 * side], [8.85, 2.4 * side]], 3, 0.2), screws([[7.3, 2.12 * side], [8.8, 3.52 * side]], 0.05, 7, 0.16), seam([[8.6, 3.68 * side], [9.5, 3.68 * side]], 4, 0.35)]
	return out


FIELD = [[17.62, 0.25], [17.72, 0.35], [19.4, 2.03], [19.41, 2.045], [20.39, 2.03], [19.28, 0.08], [19.2, -0.3], [16.8, -0.3], [17.1, 0.1]]
INNER = [
	[18.60, 0.663], [18.84, 0.741], [19.06, 0.867], [19.23, 1.055], [19.33, 1.244], [19.375, 1.432], [19.52, 1.574], [19.70, 1.621], [19.83, 1.527], [19.87, 1.40], [19.83, 1.244], [19.67, 1.07], [19.52, 0.898], [19.36, 0.663],
	[19.32, 0.459], [19.25, 0.27], [19.08, 0.16], [18.86, 0.113], [18.73, 0.19], [18.57, 0.30], [18.45, 0.41], [18.406, 0.52], [18.46, 0.60]]
LEFT = [
	[18.03, 0.456], [18.05, 0.531], [18.11, 0.606], [18.2, 0.681], [18.29, 0.735], [18.35, 0.816], [18.395, 0.921], [18.47, 1.011], [18.59, 1.077], [18.74, 1.146], [18.89, 1.206], [19.01, 1.266], [19.13, 1.356], [19.235, 1.476],
	[19.34, 1.596], [19.4, 1.701], [19.445, 1.791], [19.505, 1.833], [19.595, 1.851], [19.685, 1.827], [19.745, 1.776], [19.769, 1.716], [19.736, 1.626], [19.67, 1.566], [19.61, 1.506], [19.616, 1.431], [19.655, 1.341],
	[19.685, 1.251], [19.685, 1.146], [19.64, 1.071], [19.55, 1.011], [19.43, 0.951], [19.34, 0.891], [19.286, 0.831], [19.25, 0.726], [19.235, 0.621], [19.25, 0.501], [19.2, 0.34], [19.1, 0.276], [18.98, 0.261], [18.85, 0.29],
	[18.75, 0.345], [18.62, 0.405], [18.4, 0.415], [18.2, 0.38], [18.11, 0.37], [18.05, 0.40]]
RIGHT = [
	[18.16, 0.50], [18.21, 0.61], [18.35, 0.735], [18.49, 0.892], [18.67, 1.128], [18.89, 1.30], [19.14, 1.44], [19.33, 1.567], [19.45, 1.62], [19.58, 1.583], [19.66, 1.489], [19.64, 1.363], [19.55, 1.253], [19.41, 1.175],
	[19.31, 1.08], [19.265, 0.955], [19.26, 0.80], [19.29, 0.64], [19.31, 0.5], [19.27, 0.39], [19.1, 0.33], [18.95, 0.335], [18.8, 0.375], [18.65, 0.41], [18.5, 0.42], [18.36, 0.395], [18.27, 0.39], [18.195, 0.415], [18.163, 0.455]]


def fin(face, side):
	out = bordered(FIELD, (16.8, 21.1, -0.3, 2.7), "skin") + [fill([[16.8, -0.3], [18.5, -0.3], [18.4, 0.02], [17.62, 0.33], [17.4, 0.45], [16.8, 0.0]], "skin")]
	out += [fill(flowing(INNER if face == "inner" else RIGHT if side == "right" else LEFT), "blob")]
	if face == "outer":
		line = np.array([[18.785, 1.335], [19.41, 1.96]])
		across = np.array([1, -1]) / math.sqrt(2)
		cut = line[0] + (line[1] - line[0]) * 0.505
		way = (line[1] - line[0]) / np.linalg.norm(line[1] - line[0])
		strip = lambda a, b, half: [a + across * half, b + across * half, b - across * half, a - across * half]
		out += [fill(strip(line[0] - way * 0.02, line[1] + way * 0.02, 0.034), "dark"), fill(strip(line[0], cut - way * 0.008, 0.023), "strip"), fill(strip(cut + way * 0.008, line[1], 0.023), "strip")]
		out += [{"kind": "glyphs", "rows": ["63106"], "at": [18.772, 0.468], "high": 0.305, "wide": 0.172, "one": 0.107, "stroke": 0.046, "space": 0.05, "slant": 0.09, "paint": "edge"}]
	# along the leading edge: the paint's joint, a strip held by screws between two bands, and the riveted patch at the lower corner
	run = lambda off, a, b: [[off + a, a], [off + b, b]]
	stretches = [(0.355, 1.28), (1.985, 2.03)] if face == "outer" else [(0.355, 2.03)]      # the lamps stand in it
	out += [seam(run(17.40, 0.35, 2.03), 4, 0.35), seam(run(17.31, 0.43, 2.02), 3, 0.18), seam(run(17.60, 0.32, 1.95), 3, 0.25), *(seam(run(off, a, b), 4, 0.35) for off in (17.44, 17.495) for a, b in stretches)]
	out += [mark("disc", [17.802, 0.351], size=0.011, dark=0.45), screws([[17.832, 0.379], [18.66, 1.195]], 0.29, 11, 0.45), seam([[17.955, 0.597], [17.998, 0.556]], 3, 0.25), seam([[18.028, 0.525], [18.068, 0.48]], 3, 0.25)]
	out += [seam([[17.588, 0.492], [17.738, 0.432]], 3, 0.25), screws([[17.607, 0.47], [17.72, 0.424]], 0.0407, 9, 0.4), screws([[17.554, 0.43], [17.682, 0.389]], 0.0448, 9, 0.4)]
	out += [mark("stroke", [[18.113, 0.505], [19.34, 0.484]], wide=2.5, paint="seam")] if face == "outer" else [seam([[17.85, 0.6], [18.05, 0.55], [18.22, 0.546]], 4, 0.3), seam([[19.3, 0.526], [19.62, 0.52]], 4, 0.3)]
	out += [seam([[19.4, 2.05], [20.42, 2.05]], 4, 0.3), seam([[20.36, 2.0], [19.3, 0.1]], 4, 0.25), screws([[18.2, 0.17], [19.6, 0.17]], 0.05, 7, 0.22)]
	return out


def ventral():      # the fins under the tail, pale all over: the joint inside their edges, filled a little darker
	inside = [[17.86, 0.12], [18.665, -0.765], [19.6, -0.765], [20.085, 0.12]]
	return [seam(inside, 42, 0.13), seam(inside, 4, 0.2)]


CHARTS = {"above": above, "below": below, "starboard": lambda: flank(True), "port": lambda: flank(False), "canard_above": lambda: canard("above"), "canard_below": lambda: canard("below"), "hull": lambda: [seam([[5.87, 0.327], [5.51, 0.306], [5.19, 0.287], [5.1, 0.172], [5.25, 0.072], [5.72, -0.129], [6.22, -0.358]], 4, 0.2)], "ventral": ventral, **{f"fin_{face}_{side}": (lambda face=face, side=side: fin(face, side)) for face in ("outer", "inner") for side in ("right", "left")}}
