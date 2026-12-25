# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burke's mast: a lozenge tower raked aft with a leg each side, two
# yards, the arms ahead of it that carry radars, and the pole at its head. Its
# lines are facts.json's layout.mast; what stands on it is read from
# hii-04e58458fc (ahead), hii-6bac3543df (abeam), hii-62d82fd1b5 (port quarter)
# and dvids10128910 (astern). Heights are above the band, as ship.py's.
import math

import numpy as np

from shape import Face, Mesh, UP, between, box, dome, lathe, loft, prism, rail, rectangle, sweep, tube, turn, unit
import ship
from ship import L

M = L["mast"]
YARDS = M["yards"]


def beam(a, b, wide, deep, paint="grey", up=UP):
	# A square bar: `deep` the way `up` points, `wide` across it
	a, b = np.asarray(a, float), np.asarray(b, float)
	along = unit(b - a)
	across = unit(np.cross(along, up if abs(along @ np.asarray(up, float)) < 0.98 else (1, 0, 0)))
	return box((a + b) / 2, (np.linalg.norm(b - a), deep, wide), [along, np.cross(across, along), across], paint)


def section(y):
	# The tower at a height: its ridge ahead, its ridge astern, half its width
	return [float(np.interp(y, [r[0] for r in M["tower"]], [r[k] for r in M["tower"]])) for k in (1, 2, 3)]


def leg(y):
	(y0, x0, z0), (y1, x1, z1) = M["legs"]
	t = (y - y0) / (y1 - y0)
	return np.array([x0 + (x1 - x0) * t, y, z0 + (z1 - z0) * t])


def tower():
	mesh, flat = Mesh(), 0.07
	loops = []
	for y, fore, aft, half in M["tower"]:
		middle = (fore + aft) / 2
		loops.append([(fore, y, flat), (middle + flat, y, half), (middle - flat, y, half), (aft, y, flat), (aft, y, -flat), (middle - flat, y, -half), (middle + flat, y, -half), (fore, y, -flat)])
	mesh += loft(loops)
	# each leg a blade, its broad face square to the quarter as the after arrays' face is, on a shoe at the house's step
	(y0, *_), (y1, *_) = M["legs"]
	(_, wide, deep), (_, wide1, deep1) = M["leg"]
	pair, shoe = Mesh(), M["shoe"]
	along = np.array([ship.HOUSE["back"][2], 0, ship.HOUSE["back"][0]]) / math.hypot(ship.HOUSE["back"][0], ship.HOUSE["back"][2])
	across = np.array([-along[2], 0, along[0]])
	def blade(y, w=None, d=None):
		t = (y - y0) / (y1 - y0)
		w, d = w or wide + (wide1 - wide) * t, d or deep + (deep1 - deep) * t
		return [leg(y) + along * u * w / 2 + across * v * d / 2 for u, v in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
	low, high, flare = shoe["heights"]
	pair += loft([blade(high - 0.02, shoe["wide"] - 0.10), blade(flare), blade(y1)]).outward()
	pair += loft([blade(low, shoe["wide"], shoe["deep"]), blade(high, shoe["wide"], shoe["deep"])]).outward()
	pair += loft([blade(y0 - 0.05, shoe["wide"] - 0.24, shoe["deep"] - 0.12), blade(low + 0.02, shoe["wide"] - 0.24, shoe["deep"] - 0.12)]).outward()
	# plating between the tower and its legs, under the lower yard
	low, high = M["web"]
	loops = []
	for y in (low, high):
		fore, aft, half = section(y)
		q = leg(y)
		loops.append([((fore + aft) / 2 + 0.3, y, half - 0.25), (q[0] + 0.25, y, q[2]), (q[0] - 0.25, y, q[2]), ((fore + aft) / 2 - 0.3, y, half - 0.25)])
	pair += loft(loops).outward()
	pair += box(leg(low) - (0, 0.05, 0.25), (0.95, 0.10, 1.05))
	mesh += pair.both()
	# rungs up her starboard side
	for y in np.arange(18.6, 33.0, 0.38):
		fore, aft, half = section(y)
		at = np.array([(fore + aft) / 2 + 0.28, y, half - 0.18])
		mesh += sweep([at, at + (0.10, 0, 0.17), at + (-0.25, 0, 0.30), at + (-0.40, 0, 0.12)], 0.018, 5, "steel")
	return mesh


def frame(x, y, near, far, foot, step=1.05, lean=0.22):
	# The pipework hung under a yard, ladder rungs at its inner end
	mesh = Mesh()
	mesh += tube((x, foot, near + lean), (x, foot, far - lean), 0.035, segments=6)
	count = max(2, round((far - near) / step))
	for k in range(count + 1):
		z = near + (far - near) * k / count
		s = 1 if k % 2 == 0 else -1
		mesh += tube((x, y, z), (x, foot, z + s * lean if 0 < k < count else (near + lean if k == 0 else far - lean)), 0.035, segments=6)
	for k in (1, 2, 3):
		v = y + (foot - y) * k / 4
		mesh += tube((x, v, near + lean * k / 4), (x, v, near + 0.75), 0.028, segments=6)
	return mesh


def yard(name):
	d = YARDS[name]
	x, y, deep = d["x"], d["height"], d["deep"]
	half = Mesh()
	half += beam((x, y, 0.0), (x, y, d["tip"] - 0.5), 0.34, deep)
	half += loft([[(x + u, y + v, z) for u, v in ((0.17, deep / 2), (0.17, low), (-0.17, low), (-0.17, deep / 2))] for z, low in ((d["tip"] - 0.51, -deep / 2), (d["tip"], deep / 2 - 0.12))])
	a, b = (np.array(p) for p in d["brace"])
	half += beam(a, b, 0.22, 0.22)
	# the V between brace and yard
	t = (d["node"] - a[2]) / (b[2] - a[2])
	node = a + (b - a) * t
	for s in (-1, 1):
		reach = (y - deep / 2 - node[1]) * (0.95 if s < 0 else 0.35)
		half += beam(node, (x, y - deep / 2, node[2] + s * reach), 0.15, 0.15)
	half += box(node + (0, 0.06, 0), (0.05, 0.42, 0.75))
	near, far, foot = d["frame"]
	for side in (0.15, -0.15):
		half += frame(x + side, y, near, far, foot)
	return half.both()


RAKE = 0.17   # the whips lean aft, as hii-62d82fd1b5 and hii-6bac3543df show them


def whip(x, y, z, top, radius=0.035, paint="grey"):
	return tube((x, y, z), (x - RAKE * (top - y), top, z), radius, radius * 0.45, 8, paint)


def aerials():
	# What stands on the yards, port and starboard each its own
	mesh = Mesh()
	x, y = YARDS["upper"]["x"], YARDS["upper"]["height"] + YARDS["upper"]["deep"] / 2
	mesh += whip(x, y, -6.63, 36.95, 0.055)
	for a in (0, 90, 180, 270):
		t = math.radians(a)
		mesh += tube((x - 0.36, 36.6, -6.63), (x - 0.34 + 0.2 * math.cos(t), 36.45, -6.63 + 0.2 * math.sin(t)), 0.012, segments=5)
	mesh += lathe((x, 0, -5.3), UP, [(y, 0.07), (34.78, 0.07), (34.78, 0.24), (35.26, 0.36), (35.28, 0.29), (36.05, 0.12), (36.17, 0.05), (36.19, 0)], 10, "grey", smooth=False)
	mesh += whip(x, y, -4.4, 35.55, 0.022)
	mesh += whip(x, y, -3.3, 35.35, 0.05)
	mesh += whip(x, y, 6.82, 36.86, 0.055)
	mesh += lathe((x, 0, 5.9), UP, [(y, 0.05), (34.75, 0.05), (34.75, 0.27), (34.80, 0.31), (34.98, 0.27), (34.98, 0.17), (35.28, 0.17), (35.40, 0.11), (35.44, 0)], 20, "grey")
	mesh += lathe((x, 0, 7.31), UP, [(y, 0.06), (34.80, 0.06), (34.84, 0.20), (35.02, 0.24), (35.08, 0.13), (35.10, 0)], 16, "grey")
	mesh += lathe((x, 0, 3.52), UP, [(y, 0.03), (34.62, 0.03), (34.62, 0.075), (35.0, 0.075), (35.05, 0)], 10, "grey")
	mesh += whip(x, y, 4.7, 35.2, 0.022)
	x, y = YARDS["lower"]["x"], YARDS["lower"]["height"] + YARDS["lower"]["deep"] / 2
	for s in (1, -1):
		z = 8.75 * s
		mesh += tube((x, y, z), (x, 30.96, z), 0.03, segments=8, paint="steel")
		mesh += box((x, 29.80, z), (0.16, 0.62, 0.16), paint="steel")
		for u, v in ((1, 0), (-1, 0), (0, 1), (0, -1)):
			for k in (29.62, 30.02):
				mesh += box((x + 0.27 * u, k, z + 0.27 * v), (0.03 if u else 0.22, 0.30, 0.03 if v else 0.22), paint="steel")
				mesh += tube((x, k, z), (x + 0.27 * u, k, z + 0.27 * v), 0.014, segments=5, paint="steel")
		mesh += lathe((x, 0, 9.55 * s), UP, [(y, 0.05), (y + 0.10, 0.05), (y + 0.10, 0.09), (y + 0.25, 0.09), (y + 0.30, 0)], 10, "dark")
	mesh += lathe((x, 0, -7.03), UP, [(y, 0.13), (29.98, 0.13), (30.02, 0.18), (30.12, 0.18), (30.12, 0.08), (30.25, 0)], 14, "steel")
	mesh += whip(x, y, -6.53, 32.83, 0.05)
	mesh += whip(x, y, -5.4, 30.6, 0.02)
	mesh += lathe((x, 0, -3.72), UP, [(y, 0.04), (29.42, 0.04), (29.42, 0.07), (29.72, 0.07), (29.76, 0)], 10, "grey")
	mesh += whip(x, y, 4.0, 30.7, 0.02)
	mesh += lathe((x, 0, 5.23), UP, [(y, 0.03), (30.40, 0.03), (30.40, 0.17), (30.46, 0.18), (30.56, 0.12), (30.60, 0)], 14, "grey")
	mesh += whip(x, y, 5.4, 29.95, 0.03)
	# the lamps on leaning posts either side of the tower
	for s in (1, -1):
		foot, head = np.array([x + 0.4, 29.3, 2.35 * s]), np.array([x + 0.5, 30.55, 2.0 * s])
		mesh += tube(foot, head, 0.05, segments=8)
		mesh += box(head + (0, 0.12, 0), (0.42, 0.26, 0.18), paint="steel")
	return mesh


def platforms():
	# The walks: their plates and what is under them; and their rails
	mesh, rails = Mesh(), Mesh()
	bars = dict(bars=(0.5, 1.0), spacing=1.25, radius=0.02, paint="rail", post=0.026)
	# at the upper yard, long fore and aft
	walk = [(17.21, 1.05), (16.45, 1.83), (12.5, 1.83), (11.69, 1.1)]
	ring = walk + [(x, -z) for x, z in walk[::-1]]
	y = 33.50
	mesh += prism(ring, y - 0.12, y, ends=("grey", "deck"))
	mesh += prism([(x * 0.62 + 14.6 * 0.38, z * 0.6) for x, z in ring], y - 0.48, y - 0.11, ring)
	rails += rail([(x, y, z) for x, z in ring], 1.22, closed=True, **bars)
	for s in (1, -1):
		mesh += beam((16.6, y - 0.2, 0.9 * s), (15.6, 31.9, 0.4 * s), 0.13, 0.13)
		mesh += beam((12.6, y - 0.2, 0.9 * s), (14.1, 31.9, 0.3 * s), 0.13, 0.13)
	# at the lower yard, across it
	y = 29.27
	for s in (1, -1):
		walk = [(16.9, 0.85 * s), (15.4, 2.4 * s), (13.75, 2.4 * s), (13.75, 0.3 * s)]
		mesh += prism(walk, y - 0.10, y, ends=("grey", "deck"))
		mesh += prism([(16.0, 0.8 * s), (15.2, 1.45 * s), (14.3, 1.45 * s), (14.3, 0.4 * s)], y - 0.72, y - 0.09, [(16.6, 0.85 * s), (15.35, 2.3 * s), (13.9, 2.3 * s), (13.9, 0.4 * s)])
		rails += rail([(16.9, y, 0.85 * s), (15.4, y, 2.4 * s), (15.0, y, 3.35 * s)], 1.0, **bars)
		rails += rail([(13.75, y, 0.3 * s), (13.75, y, 2.4 * s), (14.1, y, 3.35 * s)], 1.0, **bars)
	# at its foot, a wing each side of the mast house's roof
	p = M["foot"]
	y = p["height"]
	for s in (1, -1):
		wing = [(x, z * s) for x, z in p["outline"]]
		mesh += prism(wing, y - p["deep"], y, ends=("grey", "deck"))
		mesh += beam((21.9, y - 0.15, 2.05 * s), (21.9, y - 0.95, 1.5 * s), 0.09, 0.09) + beam((19.2, y - 0.15, 2.05 * s), (19.2, y - 0.95, 1.5 * s), 0.09, 0.09)
		rails += rail([(x, y, z - 0.06 * s) for x, z in wing[:3]] + [(18.65, y, 1.5 * s)], 0.97, **bars)
	# halfway down, the navigation radar's to starboard and a wing to port
	p = M["platform"]
	y = p["height"]
	star, port, aft = p["outline"], p["port"], p["aft"]
	for outline, deep in ((star, 0.30), (port, 0.36), (aft, 0.36)):
		mesh += prism(outline, y - deep, y, ends=("grey", "deck"))
	rails += rail([(x, y, z) for x, z in star[:5]], 1.0, **bars)
	rails += rail([(x, y, z) for x, z in (port[0], port[1])], 1.0, **bars)
	rails += rail([(x, y, z) for x, z in (port[2], port[3])], 1.0, **bars)
	for z in (0.62, -0.62):   # as far aft as the legs, no further
		rails += rail([(15.5, y, z), (14.2, y, z)], 1.0, **bars)
	mesh += beam((20.2, y - 0.3, 2.4), (18.75, 21.25, 0.35), 0.17, 0.17)
	mesh += beam((19.0, y - 0.3, 2.9), (17.2, 20.8, 0.8), 0.17, 0.17)
	mesh += beam((17.0, y - 0.35, -3.35), (17.75, 21.0, -0.75), 0.17, 0.17)
	mesh += beam((12.95, y - 0.35, 0), (16.9, 21.1, 0), 0.17, 0.17)
	mesh += frame(16.6, y - 0.36, 2.0, 3.35, 22.45, 0.7).mirrored()
	mesh += frame(0, y - 0.36, 0.2, 1.9, 22.2, 0.8).moved(turn(UP, 90), (12.7, 0, 0.5))
	for x, z in p["domes"]:
		mesh += lathe((x, 0, z), UP, [(y, 0.17), (y + 0.10, 0.17), (y + 0.10, 0.08), (23.82, 0.08), (23.82, 0.36), (23.87, 0.36), (24.45, 0.25), (24.50, 0.22), (24.51, 0)], 24, ["steel"] * 3 + ["grey"] * 5)
	return mesh, rails


def arms():
	# The two that reach ahead: the horizon radar's, and a radome's under it
	mesh, rails = Mesh(), Mesh()
	for name, a in M["arms"].items():
		back = section(a["top"])[0] - 0.5
		w, top, low = a["half"], a["top"], a["top"] - a["deep"]
		mesh += loft([[(a["fore"], top, -w), (a["fore"], top, w), (back, top, w * 0.95), (back, top, -w * 0.95)][::-1], [(a["fore"] - 0.12, low, -w + 0.06), (a["fore"] - 0.12, low, w - 0.06), (back, low, w * 0.9), (back, low, -w * 0.9)][::-1]], ends=("deck", "grey"))
		x, y = a["foot"]
		z = w - 0.18
		size = 0.24 if name == "radar" else 0.16
		head = lambda t, s: np.array([x + (a["fore"] - 0.35 - x) * t, y + (low + 0.02 - y) * t, z * s])
		for s in (1, -1):
			mesh += beam(head(0, s), head(1, s), size, size)
			mesh += beam(head(0.08, s), head(0.52, -s), size * 0.7, size * 0.7)
			mesh += beam(head(0.52, s), head(0.97, -s), size * 0.7, size * 0.7)
		mesh += beam(head(0.98, 1), head(0.98, -1), size, size)
		mesh += beam(head(0.02, 1), head(0.02, -1), size, size)
	a = M["arms"]["radar"]
	for s in (1, -1):
		rails += rail([(18.75, a["top"], s * a["half"]), (16.8, a["top"], s * a["half"])], 1.0, bars=(0.5, 1.0), spacing=0.95, radius=0.02, post=0.026)
	# the horizon radar's pedestal
	w = a["half"]
	mesh += loft([[(20.72, 29.0, -w), (18.9, 29.0, -w), (18.9, 29.0, w), (20.72, 29.0, w)], [(20.4, 30.36, -w * 0.93), (19.15, 30.36, -w * 0.93), (19.15, 30.36, w * 0.93), (20.4, 30.36, w * 0.93)]])
	# the radome on the lower arm
	y = M["arms"]["radome"]["top"]
	mesh += lathe((20.12, 0, 0), UP, [(y - 0.02, 0.62), (y + 0.10, 0.62), (y + 0.10, 0.32), (26.74, 0.32), (26.74, 0.50), (27.30, 0.50), (27.41, 0.46), (27.47, 0.36), (27.49, 0)], 32, ["grey"] * 3 + ["grey"] * 5)
	for z in (0.7, -0.7):
		mesh += frame(0, 0, 0.25, 2.9, -0.95, 1.1).moved(turn(UP, 90), (17.4, y - 0.30, z)) if z > 0 else Mesh()
	return mesh, rails


def head():
	mesh = Mesh()
	# the boxes at the four corners, each looking out over its own quarter and a little up
	for x, z, y, way in ((16.55, 1.42, 35.44, -45), (16.55, -1.42, 35.44, 45), (12.75, -1.42, 35.42, 135), (12.75, 1.42, 35.42, -135)):
		axes = turn(UP, way) @ turn((0, 0, 1.0), 12)
		mesh += box((x, y, z), (0.42, 0.74, 1.18), axes.T, "grey")
		face = Face((x, y, z) + axes[:, 0] * 0.21, axes[:, 0], axes[:, 1])
		mesh += face.slab(rectangle(-0.55, -0.33, 0.55, 0.33, 0.02), 0.012, 0.02, "panel", "grey")
		mesh += tube((x, y, z), (14.6 + (x - 14.6) * 0.35, 35.7, z * 0.35), 0.10, segments=8)
	# the box ahead on its own stand
	mesh += box((17.0, 35.05, 0), (0.45, 0.86, 0.80))
	mesh += loft([[(17.15, 33.4, -0.30), (16.7, 33.4, -0.30), (16.7, 33.4, 0.30), (17.15, 33.4, 0.30)], [(17.12, 34.65, -0.14), (16.75, 34.65, -0.14), (16.75, 34.65, 0.14), (17.12, 34.65, 0.14)]])
	mesh += box((17.28, 33.25, 0), (0.22, 0.24, 0.52), paint="steel")
	# the round walk over them, its ribbed rim and the drum under it
	r = M["ring"]
	c, (y0, y1), radius = (r["middle"], 0, 0), r["heights"], r["radius"]
	mesh += lathe(c, UP, [(y0 - 0.42, 0.95), (y0 - 0.38, 1.35), (y0 - 0.02, 1.72), (y0, 1.75), (y0, radius), (y1 - 0.05, radius), (y1 - 0.05, radius - 0.06), (y1 - 0.08, radius - 0.06), (y1 - 0.08, 0)], 48, ["grey"] * 7 + ["deck"], smooth=False)
	for k in range(48):
		a = 2 * math.pi * k / 48
		w = np.array([math.cos(a), 0, math.sin(a)])
		mesh += box(np.array(c) + w * (radius + 0.012) + UP * ((y0 + y1) / 2 - 0.02), (0.03, y1 - y0 - 0.06, 0.035), [w, UP, np.cross(w, UP)])
	x, radius, foot, top = M["dome"]
	arc = [(top - radius + radius * math.sin(t), radius * math.cos(t)) for t in np.linspace(0, math.pi / 2, 10)]
	arc[-1] = (top, 0)
	mesh += lathe((x, 0, 0), UP, [(foot - 0.1, radius + 0.04), (foot + 0.05, radius + 0.04), (foot + 0.05, radius)] + arc, 36, ["grey"] * 2 + ["grey"] * 10)
	# the pole and what it carries: a drum, the navigation beacon's lantern, a flat aerial, a whip
	a, b = (np.array([q[0], q[1], 0.0]) for q in M["pole"])
	mesh += beam(a, b, 0.34, 0.34, up=(1, 0, 0))
	mesh += tube((13.55, 36.6, -0.55), (13.35, 37.75, -0.55), 0.06, segments=8)
	at = lambda y: a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])
	mesh += lathe((at(38.6), 0, 0), UP, [(38.32, 0.30), (38.32, 0.64), (38.36, 0.66), (38.84, 0.57), (38.86, 0.30)], 28, "grey")
	mesh += lathe((b[0], 0, 0), UP, [(39.62, 0), (39.62, 0.27), (39.68, 0.31), (40.10, 0.40), (40.10, 0.59), (40.84, 0.68), (41.36, 0.61), (41.40, 0.30), (41.44, 0.25), (41.95, 0.20), (42.02, 0.24)], 32, ["steel"] * 3 + ["grey"] + ["grey"] * 4 + ["steel"] * 2)
	mesh += lathe((b[0], 0, 0), UP, [(41.98, 0.18), (42.10, 0.62), (42.14, 0.645), (42.24, 0.45), (42.29, 0.2), (42.30, 0)], 32, ["steel", "steel"] + ["grey"] * 3)
	mesh += sweep([(b[0], 41.75, 0), (b[0] + 0.65, 41.75, 0), (b[0] + 0.70, 41.85, 0), (b[0] + 0.70, 42.9, 0)], 0.03, 6, "steel")
	mesh += tube((b[0] + 0.70, 42.85, 0), (b[0] + 0.70, 43.6, 0), 0.012, 0.005, 6, "steel")
	# a leaning post at the walk's starboard bow
	mesh += tube((16.1, 36.5, 0.95), (15.85, 38.3, 1.33), 0.14, 0.12, 10)
	mesh += lathe((15.85, 38.30, 1.33), UP, [(0, 0.22), (0.04, 0.22), (0.04, 0.03), (0.25, 0.03)], 12)
	return mesh


def horizon():
	# The horizon radar: two faces back to back, louvres down its ends. It turns
	h = M["horizon"]
	(w0, w1), (d0, d1), tall = h["width"], h["deep"], h["tall"]
	ring = lambda y, w, d: [(u, y, v) for u, v in ((d / 2, w / 2), (d / 2, -w / 2), (-d / 2, -w / 2), (-d / 2, w / 2))]
	mesh = loft([ring(0.06, w0, d0), ring(tall, w1, d1)])
	lean = math.degrees(math.atan2((d0 - d1) / 2, tall))
	for s in (1, -1):
		face = Face((s * (d0 + d1) / 4, tall / 2 + 0.03, 0), turn(UP, 0 if s > 0 else 180) @ turn((0, 0, 1.0), lean) @ (1, 0, 0), UP)
		mesh += face.slab(rectangle(-w1 / 2 + 0.06, -tall / 2 + 0.10, w1 / 2 - 0.06, tall / 2 - 0.10, 0.03), 0.025, 0.02, "panel", "grey")
		for k in range(9):
			y = 0.16 + k * 0.19
			t = y / tall
			z, d = (w0 + (w1 - w0) * t) / 2, d0 + (d1 - d0) * t
			mesh += loft([[(u, y - 0.01, s * (z - 0.02)), (u, y + 0.10, s * (z - 0.02)), (u, y + 0.02, s * (z + 0.07)), (u, y - 0.01, s * (z + 0.07))] for u in (-d / 2 + 0.05, d / 2 - 0.05)])
	mesh += lathe((0, -0.14, 0), UP, [(0, 0.42), (0.21, 0.42)], 28, "steel")
	return mesh


def navigation():
	# The navigation radar's bar, on its gearbox. The bar turns
	n = M["navigation"]
	half = n["bar"] / 2
	ring = lambda z, k: [(u, v, z) for u, v in ((0.11 * k, 0.03), (0.09 * k, 0.15 * k), (-0.10 * k, 0.17 * k), (-0.13 * k, 0.03))]
	mesh = loft([ring(-half, 0.8), ring(-half + 0.08, 1), ring(half - 0.08, 1), ring(half, 0.8)], "grey")
	mesh += lathe((0, -0.12, 0), UP, [(0, 0.10), (0.18, 0.10)], 16, "steel")
	x, y, z = n["pivot"]
	stand = between((x - 0.22, y - 0.62, z - 0.27), (x + 0.22, y - 0.12, z + 0.27))
	stand += between((x - 0.26, y - 0.30, z - 0.30), (x + 0.26, y - 0.24, z + 0.30))
	foot = M["platform"]["height"]
	for u, v in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
		stand += tube((x + 0.32 * u, foot, z + 0.32 * v), (x + 0.16 * u, y - 0.58, z + 0.18 * v), 0.045, segments=8)
	stand += between((x - 0.30, foot, z - 1.2), (x + 0.25, foot + 0.75, z - 0.7), "steel")
	return mesh, stand


def mast():
	# {name: (mesh, pivot)}: the mast, its rails, and the two radars that turn
	fixed = tower()
	for part in (yard("upper"), yard("lower"), aerials(), head()):
		fixed += part
	rails = Mesh()
	for part, line in (platforms(), arms()):
		fixed += part
		rails += line
	bar, stand = navigation()
	fixed += stand
	place = lambda key: np.array(M[key]["pivot"], float)
	return {"mast": (fixed, None), "railings": (rails, None), "radar_horizon_turn": (horizon().moved(by=place("horizon")), place("horizon")), "radar_navigation_turn": (bar.moved(by=place("navigation")), place("navigation"))}
