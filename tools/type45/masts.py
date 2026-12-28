# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's bridge and foremast fittings: windows, radar shelves, yards, satcom
# domes, the electronic-support receivers, lamps, aerials and absorbing panels.
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

import ship as S
from kit import _slab, _studs, across, band, camera_ball, door, louvre, mushroom, pan_camera, put, torus, whip
from shape import Face, Mesh, UP, area, box, inset, lathe, loft, prism, rectangle, rounded, sweep, tube, unit

L = S.L
PORT = S.PORT
CENTRE = np.array([15.7, 0, 0])


def tuples(points):
	return [tuple(map(float, p)) for p in points]


def both(make):
	# A part made to starboard, and its mirror twin
	return make().both()


# --- the mast's faces --------------------------------------------------------

def level(y):
	# The mast's four starboard corners at a height: front, fore side, aft side, back
	rows = L["mast"]["levels"][::-1]
	k = max(i for i, r in enumerate(rows[:-1]) if r[0] <= max(y, rows[0][0]))
	a, b = rows[k], rows[k + 1]
	t = (y - a[0]) / (b[0] - a[0])
	return [np.array([p[0] + (q[0] - p[0]) * t, y, p[1] + (q[1] - p[1]) * t]) for p, q in zip(a[1:], b[1:])]


def facet(name, y):
	# One of the mast's faces round a height
	a, b = level(y + 0.6), level(y - 0.6)
	i, j = {"front": (0, 0), "fore": (0, 1), "side": (1, 2), "aft": (2, 3), "back": (3, 3)}[name]
	m = PORT if i == j else (1, 1, 1)
	corners = [a[i], a[j] * m, b[j] * m, b[i]]
	face = band(*corners)
	c = np.mean(corners, axis=0)
	return face if face.normal @ ((c - CENTRE) * (1, 0, 1)) > 0 else band(*corners[::-1])


def on(face, x=None, y=None, z=None):
	return face.flat(put(face, x=x, y=y, z=z))


# --- the mast -----------------------------------------------------------------

def receivers():
	# A frame of bolts round each receiver, its half-round hood, and on the slants the box under it
	q, mesh = L["receivers"], Mesh()
	low, high, wide = q["foot"], q["top"], q["wide"] / 2
	middle = (low + high) / 2

	def one(face, lower, along=0.0):
		# `along`: how far it stands from its face's middle, toward the bow
		face = Face(face.at(along, 0), face.normal, face.up)
		c = level(middle)
		v0, v1 = face.flat(put(face, y=low, z=face.origin[2]))[1], face.flat(put(face, y=high, z=face.origin[2]))[1]
		rim = rectangle(-wide, v0, wide, v1, 0.2, 3)
		w, h = (a / 2 for a in q["flange"])
		middle_ = (v0 + v1) / 2
		made = face.slab(rectangle(-w, middle_ - h, w, middle_ + h, 0.27, 4), 0.02, 0.01)
		made += face.slab(rim, 0.03, 0.0) + face.ring(inset(rim, 0.06), inset(rim, 0.14), 0.16, 0.0) + _studs(face, inset(rim, 0.03), 0.16, 0.014, 0.03)
		made += face.slab(inset(rim, 0.14), 0.05, 0.0)
		# the hood, open below
		half, top, foot = 0.17, v1 - 0.2, v1 - 0.95
		arc = [(half * math.cos(t), 0.12 + half * 1.35 * math.sin(t)) for t in np.linspace(0, math.pi, 9)]
		made += loft([[face.at(u, v, h) for u, h in [(half, 0.04)] + arc + [(-half, 0.04)]] for v in (top, (top + foot) / 2 + 0.05)], smooth=True)
		made += loft([[face.at(u * 0.9, v, 0.04 + (h - 0.04) * 0.86) for u, h in [(half, 0.04)] + arc + [(-half, 0.04)]] for v in ((top + foot) / 2 + 0.05, foot)], smooth=True, ends=("grey", "dark"))
		if lower:
			made += face.slab(rectangle(-0.26, v0 + 0.12, 0.26, v0 + 0.62, 0.03, 2), 0.34, 0.0)
		return made
	for name, lower in (("front", False), ("back", False)):
		mesh += one(facet(name, middle), lower)
	for name, lower in (("fore", True), ("side", False), ("aft", True)):
		mesh += one(facet(name, middle), lower, q["offset"][name]).both()
	# the row of eyes over them
	for name, places in q["eyes"].items():
		face, made = facet(name, q["stubs"]), Mesh()
		for u in places:
			made += tube(face.at(u, 0, -0.01), face.at(u, 0, 0.07), 0.013, segments=5) + tube(face.at(u, -0.07, 0.06), face.at(u, 0.0, 0.06), 0.011, segments=5)
		mesh += made.both() if name not in ("front", "back") else made
	return mesh


def rods():
	mesh = Mesh()
	lean = lambda t, up: np.array([math.cos(t) * math.cos(up), math.sin(up), math.sin(t) * math.cos(up)])
	y, long_, rise = L["rods"]["cap"]
	for name in ("fore", "aft"):
		face = facet(name, y)
		p, way = face.at(0, face.flat(put(face, y=y, z=face.origin[2]))[1], 0), lean(math.atan2(face.normal[2], face.normal[0]), math.radians(rise))
		mesh += tube(p - way * 0.03, p + way * long_, 0.022, 0.012, 7) + lathe(p, way, [(-0.02, 0.07), (0.06, 0.07), (0.1, 0.035)], 8)
	return mesh.both()


def bracket(root, tip):
	# A box out from the mast, narrowing: root and tip as (x, half breadth, foot, top)
	return loft([[(x, y, s * w) for y, s in ((lo, 1), (hi, 1), (hi, -1), (lo, -1))] for x, w, lo, hi in (root, tip)])


def shelves():
	q, mesh = L["shelves"], Mesh()
	mesh += bracket(q["radar"]["root"], q["radar"]["tip"]) + bracket(q["cone"]["root"], q["cone"]["tip"])
	x, (y0, y1, r0, r1) = q["cone"]["at"], q["cone"]["aerial"]
	top = q["cone"]["tip"][3]
	mesh += lathe((x, top, 0), UP, [(-0.01, 0.17), (0.04, 0.17), (0.05, 0.09), (y0 - top, 0.09)], 14, "dark")
	mesh += lathe((x, y0, 0), UP, [(-0.02, r0 + 0.02), (0.03, r0 + 0.02), (0.04, r0), (y1 - y0 - 0.04, r1), (y1 - y0, r1 - 0.05)], 22, "radome")
	# the lower radar's, out over the port bow
	d = q["lower"]
	loops = []
	for (a, b), foot in ((d["root"], d["foot"][0]), (d["tip"], d["foot"][1])):
		loops.append([(a[0], foot, a[1]), (a[0], d["top"], a[1]), (b[0], d["top"], b[1]), (b[0], foot, b[1])])
	mesh += loft(loops)
	# the satcom domes' shelves, one a side, and the stand on each

	def side_():
		e = q["dome"]
		x0, x1, z, lo, hi = e["tip"]
		a0, a1, za, la, ha = e["root"]
		made = loft([[(a0, la, za), (a0, ha, za), (a1, ha, za), (a1, la, za)], [(x0, lo, z), (x0, hi, z), (x1, hi, z), (x1, lo, z)]])
		x0, x1, z0, z1, top_ = e["stand"]
		base = [(x0, z0 - 0.35), (x1, z0 - 0.35), (x1 - 0.1, z1), (x0 + 0.05, z1)]
		made += loft([[(x, hi - 0.02, z) for x, z in base], [(x + (15.95 - x) * 0.12, top_, z + (5.5 - z) * 0.12) for x, z in base]])
		face = band((a1, la, za), (x1, lo, z), (x1, hi, z), (a1, ha, za))
		if face.normal[0] < 0:
			face = band((a1, ha, za), (x1, hi, z), (x1, lo, z), (a1, la, za))
		y, z_ = L["mastfaces"]["hailer"]
		made += horn(face, *on(face, y=y, z=z_))
		# the signal arm at the shelf's outer corner
		c = np.array([x0 + 0.05, hi - 0.12, z])
		made += tube(c, c + (-0.05, 0.05, 1.1), 0.035, segments=6) + tube(c + (-0.05, 0.02, 1.05), c + (-0.05, -0.12, 1.05), 0.03, segments=6, paint="dark")
		e = q["small"]
		x0, x1 = e["x"]
		face = facet("side", e["top"])
		z = put(face, x=x1, y=e["top"])[2]
		made += loft([[(x0, e["foot"], z - 0.03), (x0, e["top"], z - 0.03), (x1, e["top"], z - 0.03), (x1, e["foot"], z - 0.03)], [(x0 + 0.12, e["top"] - 0.06, z + e["out"]), (x0 + 0.12, e["top"], z + e["out"]), (x1, e["top"], z + e["out"]), (x1, e["top"] - 0.06, z + e["out"])]]).outward()
		x, out, r = e["dome"]
		made += lathe((x, e["top"], z + out), UP, [(-0.02, r * 0.6), (0.05, r * 0.6), (0.06, r), (0.11, r)] + [(0.11 + r * math.sin(t), r * math.cos(t)) for t in (0.5, 1.0)] + [(0.11 + r, 0)], 16, "white")
		e = q["twins"]
		x0, x1 = e["x"]
		(z, lo, hi), (za, la, ha) = e["tip"], e["root"]
		made += loft([[(x, y, z_) for x, y in ((x0, a), (x1, a), (x1, b), (x0, b))] for z_, a, b in ((za, la, ha), (z, lo, hi))])
		bar, r = z - 0.12, 0.03
		a, b = e["at"]
		made += tube((a, hi + 0.06, bar), (b, hi + 0.06, bar), r, segments=8) + box(((x0 + x1) / 2, hi + 0.03, bar), (0.3, 0.08, 0.14))
		y0, y1, r = e["aerials"]
		made += tube((a, hi + 0.03, bar), (a, y0 + 0.04, bar), 0.05, segments=8, paint="dark") + lathe((a, y0 + 0.03, bar), UP, [(0, r), (y1 - y0 - 0.06, r), (y1 - y0 - 0.02, r - 0.03), (y1 - y0, r - 0.09)], 18, "radome")
		made += tube((b, hi + 0.03, bar), (b, y0 + 0.02, bar), 0.05, segments=8) + lathe((b, y0, bar), UP, [(0, 0.2), (0.05, 0.2), (0.06, r - 0.01), (y1 - y0 - 0.12, r - 0.05), (y1 - y0 - 0.03, r - 0.09), (y1 - y0, 0.04)], 18, "grey")
		return made
	return mesh + both(side_)


def horn(face, u, v, radius=0.24, reach=0.42):
	# A round loud-hailer, dark within
	return lathe(face.at(u, v, 0), face.normal, [(-0.02, 0.09), (0.12, 0.09), (0.2, 0.13), (reach, radius), (reach + 0.01, radius - 0.03), (0.22, 0.09)], 22, ["grey", "grey", "grey", "grey", "dark", "black"])


def domes():
	q, mesh = L["domes"], Mesh()

	def turnip(d):
		x, z = d["at"]
		y, r = d["wide"]
		up, low = d["top"] - y, y - d["foot"]
		arc = [(y - d["foot"] + up * math.sin(t), r * math.cos(t) ** 0.82) for t in np.linspace(0, math.pi / 2, 12)]
		arc[-1] = (d["top"] - d["foot"], 0)
		body = [(0.0, d["base"]), (low * 0.45, d["base"] + (r - d["base"]) * 0.56), (low * 0.8, r * 0.985)]
		return lathe((x, d["foot"], z), UP, [(-0.14, d["base"] * 0.72), (0.0, d["base"] * 0.74)] + body + arc, 40, ["grey", "grey"] + ["satellite"] * 20)
	mesh += both(lambda: turnip(q["side"]) + lathe((q["side"]["at"][0], q["side"]["foot"], q["side"]["at"][1]), UP, [(-0.02, q["side"]["base"] + 0.02), (0.05, q["side"]["base"] + 0.03)], 40, "satellite"))
	d = q["aft"]
	# a ball to its seam, a cone under it, and the eight-sided base it stands on
	(x, z), r, seam = d["at"], d["radius"], d["seam"]
	middle = d["top"] - r
	ball = [(middle + r * math.sin(t), r * math.cos(t)) for t in np.linspace(math.asin((seam - middle) / r), math.pi / 2, 14)]
	ball[-1] = (d["top"], 0)
	mesh += lathe((x, 0, z), UP, [(d["foot"] - 0.05, d["base"] - 0.1), (d["foot"] - 0.05, d["base"] + 0.02), (d["foot"], d["base"] + 0.02), (d["foot"], d["base"]), (seam - 0.02, ball[0][1] + 0.012), (seam, ball[0][1] + 0.012)] + ball, 40, "satellite")
	low, half = d["stand"]
	mesh += lathe((x, 0, z), UP, [(low, 0), (low, half), (d["foot"] - 0.04, half), (d["foot"] - 0.04, 0)], 8, "satellite", smooth=False)
	mesh += lathe((x, 0, z), UP, [(low - 0.14, 0.42), (low + 0.02, 0.42)], 24, "dark")
	d = q["roof"]
	x, z = d["at"]
	r, high = d["radius"], d["top"] - d["foot"]
	arc = [(high - r + r * math.sin(t), r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 12)]
	arc[-1] = (high, 0)
	mesh += lathe((x, d["foot"], z), UP, [(-0.4, 0.52), (-0.02, 0.52), (-0.02, d["flange"]), (0.05, d["flange"]), (0.06, r)] + arc, 40, ["grey", "grey", "grey", "grey"] + ["radome"] * 14)
	d = q["sailor"]
	x, z = d["at"]
	r, high = d["radius"], d["top"] - d["foot"]
	arc = [(high - r + r * math.sin(t), r * math.cos(t)) for t in np.linspace(0, math.pi / 2, 10)]
	arc[-1] = (high, 0)
	mesh += lathe((x, d["foot"], z), UP, [(L["roof"]["top"] - d["foot"] - 0.02, 0.17), (L["roof"]["top"] - d["foot"] + 0.04, 0.17), (L["roof"]["top"] - d["foot"] + 0.05, 0.07), (-0.12, 0.07), (-0.1, 0.24), (0, r - 0.02), (0.04, r)] + arc, 30, ["grey"] * 5 + ["white"] * 14)
	return mesh


def yard(q, aft=False):
	# One starboard yard: its box beam, the light truss under it, and what it carries
	root, tip = np.array([q["root"][0], 0, q["root"][1]]), np.array([q["tip"][0], 0, q["tip"][1]])
	way, long_ = unit(tip - root), float(np.linalg.norm(tip - root))
	across_ = np.cross(UP, way)
	at = lambda d, y, s=0.0: root + way * d + UP * y + across_ * s
	lo, hi = q["beam"]
	mesh, w, thin = Mesh(), 0.11, q["slim"]
	ring = lambda d, a, b, k: [at(d, a, k), at(d, b, k), at(d, b, -k), at(d, a, -k)]
	mesh += loft([ring(-0.45, lo, hi, w), ring(thin, lo + 0.02, hi, w)]) + loft([ring(thin - 0.05, hi - 0.16, hi - 0.01, 0.07), ring(long_, hi - 0.14, hi - 0.01, 0.06)])
	d0, d1, y = q["chord"]
	mesh += tube(at(d0, y), at(d1, y), 0.028, segments=7)
	for d in q["struts"]:
		mesh += tube(at(d + 0.03, lo + 0.03), at(d - 0.05, y), 0.022, segments=6)
	a, b = q["brace"]
	mesh += loft([ring(a + 0.12, lo - 0.02, lo + 0.05, 0.05), ring(b, y - 0.13, y - 0.02, 0.05)])
	# the feet on the mast's corner: the beam's gusset and the brace's block
	mesh += loft([ring(-0.55, lo - 0.45, hi + 0.06, 0.17), ring(0.28, lo + 0.03, hi + 0.03, 0.13)]) + loft([ring(-0.6, y - 0.42, y + 0.05, 0.14), ring(0.32, y - 0.2, y + 0.04, 0.11)])
	mesh += tube(at(0.1, lo - 0.05, 0.05), at(-0.5, y + 0.1, 0.05), 0.022, segments=6)

	def dish(d, top):
		c = at(d, hi)
		return lathe(c, UP, [(-0.01, 0.09), (0.03, 0.09), (0.04, 0.04), (top - hi - 0.13, 0.045), (top - hi - 0.02, 0.12), (top - hi, 0.28), (top - hi + 0.02, 0.28), (top - hi + 0.06, 0.17), (top - hi + 0.13, 0.11), (top - hi + 0.17, 0.02)], 20, ["grey"] * 5 + ["dark", "dark"] + ["radome"] * 3)
	mesh += dish(*q["mushroom"])
	d, y0, y1 = q["radome"]
	mesh += lathe(at(d, hi), UP, [(-0.01, 0.05), (0.04, 0.05), (0.05, 0.025), (y0 - hi - 0.36, 0.025), (y0 - hi - 0.35, 0.06), (y0 - hi - 0.32, 0.085), (max(y0, y1) - hi - 0.03, 0.085), (max(y0, y1) - hi, 0.04)], 14, ["grey"] * 4 + ["white"] * 4)
	d, y1 = q["whip"]
	mesh += whip(at(d, hi - 0.01, 0.1), at(d - 0.03, y1, 0.1), 0.018, 0.009, "white")
	if aft:
		d, y0 = q["drop"]
		mesh += whip(at(d, y), at(d, y0), 0.02, 0.01, "white")
		d, y0, y1 = q["loop"]
		c, r = at(d, (y0 + y1) / 2), 0.075
		pts = [c + way * u + UP * v for u, v in rounded([(-r, y0 - (y0 + y1) / 2), (r, y0 - (y0 + y1) / 2), (r, y1 - (y0 + y1) / 2), (-r, y1 - (y0 + y1) / 2)], r * 0.95, 3)]
		mesh += sweep(pts + [pts[0]], 0.014, 6) + box(c + way * -0.07, (0.12, 0.12, 0.08), [way, UP, across_])
	else:
		# the hanger, its cable duct and the arm that holds the wind gauge out
		d, foot = q["hanger"]
		mesh += tube(at(d - 0.03, foot), at(d - 0.13, lo + 0.05), 0.055, segments=4)
		mesh += sweep([at(d + 0.1, lo + 0.1), at(d + 0.12, lo - 0.2), at(d + 0.2, foot + 0.32), at(d + 0.34, foot + 0.17), at(d + 0.62, foot + 0.15)], 0.07, 6)
		end, y_ = q["arm"]
		mesh += loft([ring(d - 0.14, y_ - 0.03, y_ + 0.05, 0.08), ring(end, y_ - 0.03, y_ + 0.05, 0.08)])
		c = at(q["wind"], y_ + 0.04)
		mesh += box(c + UP * 0.08, (0.17, 0.18, 0.15), [way, UP, across_]) + tube(c + UP * 0.15, c + UP * 0.48, 0.03, segments=7, paint="radome")
		for k in range(4):
			t = math.pi / 2 * k + 0.4
			o = way * math.cos(t) + across_ * math.sin(t)
			mesh += sweep([c + UP * 0.46, c + UP * 0.5 + o * 0.1, c + UP * 0.62 + o * 0.1], 0.008, 5, "dark")
		mesh += tube(at(d - 0.75, lo + 0.03), at(d - 0.05, lo - 0.38), 0.025, segments=6)
	return mesh


def lamp_stack(foot, paint):
	# Two lenses one over the other between dark plates
	p = [(0, 0.1), (0.035, 0.1), (0.04, 0.085), (0.2, 0.085), (0.21, 0.1), (0.25, 0.1), (0.26, 0.085), (0.42, 0.085), (0.43, 0.1), (0.46, 0.1), (0.5, 0.06), (0.54, 0.06)]
	tones = ["dark", "dark", paint, "dark", "dark", "dark", paint, "dark", "dark", "dark", "dark", "dark"]
	return lathe(foot, UP, p, 14, tones)


def lamps():
	mesh = Mesh()
	for x, y, reach, paint in L["lamps"]["mast"]:
		face = facet("side", y)
		wall = put(face, x=x, y=y - 0.12)
		tip = wall + (-(0.0 if reach < 1 else 0.6), 0, reach)
		mesh += loft([[p + (0, -0.03, 0), p + (0, 0.03, 0), p + (0.06, 0.03, 0), p + (0.06, -0.03, 0)] for p in (wall - (0, 0, 0.05), tip)])
		mesh += box(tip + (0, 0.04, 0), (0.26, 0.025, 0.24)) + lamp_stack(tip + (0, 0.05, 0), paint)
		mesh += sweep([tip + (0.05, 0.08, -0.1), tip + (0.12, -0.14, -0.3), wall + (0.15, -0.1, 0.12), wall + (0.18, 0.18, 0.06)], 0.014, 5, "dark")
	return mesh.both()


def tiles():
	# The absorbing panels: their joints stand a little proud of the plating
	q, mesh = L["tiles"], Mesh()
	for y0, y1, z0, z1, wide, high in q["front"]:
		face = facet("front", (y0 + y1) / 2)
		edge_ = lambda y, s: s * (level(y)[0][2] - 0.02)
		z_ = lambda y, k: (max(z0, edge_(y, -1)) if k == 0 else min(z1, edge_(y, 1)))
		corner = lambda y, k: on(face, y=y, z=z_(y, k))
		c = [corner(y0, 0), corner(y0, 1), corner(y1, 1), corner(y1, 0)]
		mesh += panels(face, c, wide, high)
	y0, y1, x, narrow, wide, high = q["side"]
	face = facet("fore", (y0 + y1) / 2)
	at = lambda y, i, in_: on(face, y=y, x=level(y)[i][0] + in_)
	made = panels(face, [at(y0, 0, -0.02), at(y0, 1, 0.02), at(y1, 1, 0.02), at(y1, 0, -0.02)], narrow, high)
	face = facet("side", (y0 + y1) / 2)
	made += panels(face, [on(face, y=y0, x=level(y0)[1][0] - 0.02), on(face, y=y0, x=x), on(face, y=y1, x=x), on(face, y=y1, x=level(y1)[1][0] - 0.02)], wide, high)
	return mesh + made.mirrored()


def panels(face, corners, wide, high):
	c = [np.array(p, float) for p in corners]
	at = lambda s, t: (c[0] * (1 - s) + c[1] * s) * (1 - t) + (c[3] * (1 - s) + c[2] * s) * t
	mesh = face.slab(c if area(c) > 0 else c[::-1], 0.048, 0.01, "tile")   # (nearer the plating, it would flicker through from afar)
	for k in range(wide + 1):
		a, b = at(k / wide, 0), at(k / wide, 1)
		mesh += strap(face, a, b)
	for k in range(high + 1):
		mesh += strap(face, at(0, k / high), at(1, k / high), proud=0.055)   # under those it crosses: level with them, each crossing tore
	return mesh


def strap(face, a, b, wide=0.035, proud=0.06):
	d = unit(np.append(b - a, 0))[:2] * wide / 2
	n = np.array([-d[1], d[0]])
	return face.slab([a - n, b - n, b + n, a + n], proud, -0.02, "mesh")


def mast_faces():
	q, mesh = L["mastfaces"], Mesh()
	x0, y0, x1, y1 = q["louvre"]
	face = facet("side", (y0 + y1) / 2)
	a, b = on(face, x=x0, y=y0), on(face, x=x1, y=y1)
	plate_ = rectangle(min(a[0], b[0]), a[1], max(a[0], b[0]), b[1])
	mesh += face.slab(inset(plate_, -0.05), 0.02, 0.01) + louvre(face, plate_, 0.055, ("pot", "mesh"))
	z0, y0, z1, y1 = q["door"]
	face = facet("front", (y0 + y1) / 2)
	a, b = on(face, y=y0, z=z0), on(face, y=y1, z=z1)
	mesh += door(face, rectangle(min(a[0], b[0]), a[1], max(a[0], b[0]), b[1]), sign=True)
	# on its after face: the plate over the way in and its hatch, the round lamps, a pipe's end and a cover
	b = q["back"]
	z0, y0, z1, y1 = b["plate"]
	face = facet("back", (y0 + y1) / 2)
	at = lambda face, z, y: on(face, y=y, z=z)
	c, d = at(face, z0, y0), at(face, z1, y1)
	plate_ = rectangle(min(c[0], d[0]), c[1], max(c[0], d[0]), d[1], 0.16, 4)
	mesh += face.ring(plate_, inset(plate_, 0.03), 0.012, 0.004)
	z, y, wide, high = b["hatch"]
	u, v = at(face, z, y)
	oval = [(u + wide * math.cos(t), v + high * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 28, endpoint=False)]
	mesh += face.ring(oval, inset(oval, 0.035), 0.05, 0.004) + face.slab(inset(oval, 0.045), 0.03, 0.004)
	for w in (-0.1, 0.1):
		mesh += tube(face.at(u - 0.17, v + w, 0.03), face.at(u - 0.17, v + w, 0.09), 0.018, segments=6) + tube(face.at(u - 0.25, v + w, 0.08), face.at(u - 0.09, v + w, 0.08), 0.014, segments=6)
	for z, y in b["lamps"]:
		face = facet("back", y)
		mesh += lathe(face.at(*at(face, z, y), 0), face.normal, [(-0.01, 0.12), (0.06, 0.12), (0.065, 0.09), (0.05, 0.088), (0.075, 0.05), (0.08, 0)], 18, ["grey", "grey", "grey", "red", "red"])
	z, y = b["pipe"]
	face = facet("back", y)
	mesh += lathe(face.at(*at(face, z, y), 0), face.normal, [(-0.01, 0.12), (0.07, 0.12), (0.07, 0.095), (0.01, 0.09), (0.01, 0)], 18, ["grey", "grey", "dark", "dark"])
	z, y, r = b["cover"]
	face = facet("back", y)
	mesh += lathe(face.at(*at(face, z, y), 0), face.normal, [(-0.01, r), (0.018, r), (0.02, r - 0.02), (0.02, 0)], 24, "black")
	# the weld seams round the mast
	for y in q["seams"]:
		c = S.octagon([y] + [[p[0], p[2]] for p in level(y)])
		c = [np.array(p) for p in c]
		m = CENTRE + UP * y
		mesh += sweep([p + (p - m) * 0.0007 for p in c + c[:1]], 0.014, 4)
	return mesh


# --- the bridge ---------------------------------------------------------------

def walls():
	# The bridge house's five faces with windows, each from its sill to its head: (face, corners, panes)
	h = L["bridge"]["house"]
	(y0, *a), (y1, *b) = h["sill"], h["head"]
	low, high = [np.array([x, y0, z]) for x, z in a], [np.array([x, y1, z]) for x, z in b]
	out = [([low[0] * PORT, low[0], high[0], high[0] * PORT], 3, False), ([low[0], low[1], high[1], high[0]], 2, True), ([low[1], low[2], high[2], high[1]], 1, True)]
	return out


def bridge():
	q, mesh = L["windows"], Mesh()
	for corners, count, twin in walls():
		face = band(*corners)
		if face.normal @ (np.mean(corners, axis=0) - (22, 14, 0)) < 0:
			face = band(*corners[::-1])
		c = [np.array(face.flat(p)) for p in corners]
		made = Mesh()
		cut = lambda s, t: (c[0] * (1 - s) + c[1] * s) * (1 - t) + (c[3] * (1 - s) + c[2] * s) * t
		wide = float(np.linalg.norm(c[1] - c[0]))
		post = q["post"] / wide
		each = (1 - post * count) / count
		for k in range(count):
			s0 = post / 2 + k * (each + post)
			made += window(face, [cut(s, t) for s, t in ((s0, 0.02), (s0 + each, 0.02), (s0 + each, 0.98), (s0, 0.98))])
			# the case the blind rolls into, over the pane
			a, b = cut(s0 - post * 0.2, 1.13), cut(s0 + each + post * 0.2, 1.13)
			made += tube(face.at(*a, 0.11), face.at(*b, 0.11), 0.075, segments=8)
			for p in (a, b):
				made += face.slab(rectangle(p[0] - 0.03, p[1] - 0.12, p[0] + 0.03, p[1] + 0.1), 0.2, 0.0)
		mesh += made.both() if twin else made
	return mesh + roof() + slab() + after_wall().both()


def after_wall():
	# In the bridge's slanting after wall: a window like the rest, and the door to the wing with a light in it
	h, q = L["bridge"]["house"], L["windows"]["after"]
	(y0, *a), (y1, *b) = h["sill"], h["head"]
	foot, top, back = np.array([a[-1][0], y0, a[-1][1]]), np.array([b[-1][0], y1, b[-1][1]]), np.array([h["back"][0], y0, h["back"][1]])
	along = unit(back - foot)
	out = unit(np.cross(along, top - foot))
	face = Face(foot, out if out[0] < 0 else -out)
	spot = lambda s, y: face.flat(put(face, y=y, z=foot[2] + along[2] * s + (y - y0) * (top - foot)[2] / (y1 - y0)))
	pane = [np.array(spot(*p)) for p in q["pane"]]
	mesh = window(face, pane)
	high = max(p[1] for p in pane) + 0.13
	ends = sorted(p[0] for p in pane)
	mesh += tube(face.at(ends[0] - 0.05, high, 0.11), face.at(ends[-1] + 0.05, high, 0.11), 0.075, segments=8)
	for u in (ends[0], ends[-1]):
		mesh += face.slab(rectangle(u - 0.03, high - 0.12, u + 0.03, high + 0.1), 0.2, 0.0)
	s0, s1, low, top_ = q["door"]
	c, d = spot(s0, low), spot(s1, top_)
	u0, u1 = sorted((c[0], d[0]))
	mesh += door(face, rectangle(u0, c[1], u1, d[1]))
	s0, s1, low, top_ = q["light"]
	c, d = spot(s0, low), spot(s1, top_)
	u0, u1 = sorted((c[0], d[0]))
	light = rounded([(u0, c[1]), (u1, c[1]), (u1, d[1]), (u0, d[1])], 0.06, 3)
	return mesh + face.ring(light, inset(light, 0.03), 0.055, 0.0) + face.slab(inset(light, 0.03), 0.045, 0.0, "glass", "dark")


def window(face, corners):
	c = corners if area(corners) > 0 else corners[::-1]
	outer, inner = rounded(inset(c, -0.05), 0.1, 3), rounded(inset(c, 0.02), 0.07, 3)
	mesh = face.ring(outer, inner, 0.035, 0.01) + face.slab(inner, 0.02, 0.0, "glass", "dark")
	u, v = sum(p[0] for p in c) / 4, max(p[1] for p in c)
	mesh += _slab(face, u, v - 0.03, 0.12, 0.07, 0.07) + tube(face.at(u, v - 0.06, 0.05), face.at(u + 0.16, v - 0.62, 0.035), 0.012, segments=5, paint="black") + tube(face.at(u + 0.1, v - 0.5, 0.03), face.at(u + 0.22, v - 0.95, 0.03), 0.014, segments=5, paint="black")
	return mesh


def roof():
	q, mesh = L["roof"], Mesh()
	top = q["top"]
	x0, x1, z0, z1, high = q["plinth"]
	# the directors' plinths, their outer edges on the roof's
	h = L["bridge"]["house"]["roof"][1:]
	plan = [(x1, z0), (h[1][0] - 0.05, h[1][1] - 0.06), (h[2][0] + 1.9, h[2][1] - 0.07), (h[2][0] + 1.9, z0)]
	mesh += prism(plan if area(plan) > 0 else plan[::-1], top - 0.02, high).both()
	for x, z in q["mushrooms"]:
		mesh += lathe((x, top, z), UP, [(-0.02, 0.1), (0.04, 0.1), (0.05, 0.045), (0.42, 0.05), (0.46, 0.14), (0.55, 0.3), (0.58, 0.31), (0.63, 0.29), (0.72, 0.2), (0.77, 0.05)], 24, ["grey"] * 5 + ["radome"] * 5)
	for x, z in q["cones"]:
		mesh += lathe((x, top, z), UP, [(-0.02, 0.06), (0.12, 0.06), (0.13, 0.17), (0.22, 0.17), (0.34, 0.06), (0.45, 0.02)], 16, "white")
	x, z = q["camera"]
	mesh += lathe((x, top, z), UP, [(-0.02, 0.26), (0.05, 0.26), (0.2, 0.12), (0.22, 0.09), (0.5, 0.09)], 14) + box((x, top + 0.62, z), (0.2, 0.26, 0.3)) + tube((x - 0.02, top + 0.76, z - 0.02), (x + 0.24, top + 0.8, z), 0.09, segments=10) + camera_ball((x, top + 0.92, z), 0.13)
	x, z, y = q["post"]
	mesh += tube((x, top - 0.02, z), (x, y, z), 0.05, segments=8)
	for x, z, y in q["whips"]:
		mesh += whip((x, top, z), (x, y, z), 0.025, 0.01, "white" if z < 0 else "dark")
	for x, z in q["lamps"]:
		mesh += lathe((x, top, z), UP, [(-0.02, 0.05), (0.03, 0.05), (0.04, 0.025), (0.2, 0.025), (0.21, 0.05), (0.33, 0.05), (0.36, 0.02)], 10, ["grey"] * 4 + ["lights"] * 3)
	return mesh


def slab():
	# On the wings' outside: the low rail along the foot, the plated wing ends and
	# the frames under the overhang
	s, mesh = L["bridge"]["slab"], Mesh()
	foot, top = S.slab()
	path = [S.lerp(a, b, 0.17) for a, b in zip(foot, top)]
	mesh += sweep([p * PORT for p in path[::-1]] + path, 0.03, 6)
	# the cover plates over each wing's end, and the bolted one across its fore corner
	made = Mesh()
	for i, t0, t1, k0, rows in ((2, 0.02, 0.96, 0.24, ((0.06, 0.3), (0.42, 0.38))), (1, 0.03, 0.97, 0.02, ((0.07, 0.24),))):
		a, b, a1, b1 = foot[i], foot[i + 1], top[i], top[i + 1]
		face = band(a, b, b1, a1)
		if face.normal[2] < 0:
			face = band(a1, b1, b, a)
		at = lambda t, k: face.flat(S.lerp(S.lerp(a, b, t), S.lerp(a1, b1, t), k))
		quad = [at(t0, k0), at(t1, k0), at(t1, 1.0), at(t0, 1.0)]
		quad = quad if area(quad) > 0 else quad[::-1]
		made += face.slab(quad, 0.02, 0.0)
		for by, apart in rows:
			made += _studs(face, inset(quad, by), apart, 0.016, 0.02)
	made += _studs(face, [at(0.5, k) for k in (0.1, 0.9)], 0.24, 0.016, 0.02, False)
	# the frames under the wing, across her and along
	low = s["low"]
	for x in np.arange(17.4, 24.2, 0.75):
		z1 = float(np.interp(x, *zip(*[(p[0], p[2]) for p in foot[:0:-1]])))
		made += box((x, low - 0.06, (4.2 + z1 - 0.12) / 2), (0.03, 0.16, z1 - 0.12 - 4.2))
	for z in (6.4, 7.5):
		made += box((20.7, low - 0.07, z), (6.6, 0.14, 0.04))
	# the flat stanchion from its after corner to the bulwark
	x, z, wide, thick = L["bridge"]["post"]
	high = L["side"]["bulwark"]["top"]
	foot, head = np.array([x, high - 0.02, S.wall(x, high) - 0.12]), np.array([x, low + 0.02, z])
	way = unit(head - foot)
	made += box((foot + head) / 2, (wide, float(np.linalg.norm(head - foot)), thick), [np.array([1.0, 0, 0]), way, np.cross((1.0, 0, 0), way)])
	made += box(foot + (0, 0.03, 0), (0.34, 0.05, 0.16)) + box(head - (0, 0.05, 0), (0.34, 0.05, 0.16))
	return mesh + made.both()


def fixed():
	mesh = Mesh()
	for make in (receivers, rods, shelves, domes, lamps, tiles, mast_faces, bridge):
		mesh += make()
	return mesh + yard(L["yards"]["fore"]).both() + yard(L["yards"]["aft"], True).both()
