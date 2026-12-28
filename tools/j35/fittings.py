# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What stands on the skin: the nose's air data probes and brown wedges, the blades
# under it, the dome on the spine, the port shoulder's scoop, the wing tips' lamps and
# the static wicks. Each is settled on the built skin. Places in the facts' frame. numpy only.
import math

import numpy as np

import airframe as shape
import mesh
import surfaces
from shapes import Maker

F = shape.FACTS["fittings"]
AFT, UP, OUT = np.eye(3)
SIDES = {"left": -1, "right": 1}
SKIN = ("skin", "tip", "radome", "metal", "edge")


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


class Skin:
	# The skin's faces, for finding a place on them
	def __init__(self, part):
		from parts import back
		v = back(np.array(part.vertices))
		tri = np.array([(f[0], f[i], f[i + 1]) for f, wear in zip(part.faces, part.finishes) if wear in SKIN for i in range(1, len(f) - 1)])
		self.a, self.u, self.v = v[tri[:, 0]], v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]]
		stations = v[:, 0][tri]
		self.fore, self.aft = stations.min(1), stations.max(1)

	def cast(self, p, way):
		# Where a line from p along `way` first meets the skin, and the way out of it there
		p, way = np.asarray(p, float), unit(way)
		ends = sorted((p[0], p[0] + 3 * way[0]))
		near = np.flatnonzero((self.fore <= ends[1] + 1e-9) & (self.aft >= ends[0] - 1e-9))
		a_, u, v = self.a[near], self.u[near], self.v[near]
		h = np.cross(way, v)
		d = (u * h).sum(1)
		ok = np.abs(d) > 1e-14
		k = np.where(ok, 1 / np.where(ok, d, 1), 0)
		s = p - a_
		a = k * (s * h).sum(1)
		q = np.cross(s, u)
		b = k * (q @ way)
		t = k * (v * q).sum(1)
		t[~ok | (a < -1e-9) | (b < -1e-9) | (a + b > 1 + 1e-9) | (t < 1e-6)] = np.inf
		i = int(t.argmin())
		if not np.isfinite(t[i]):
			raise ValueError(f"no skin from {np.round(p, 3).tolist()} along {np.round(way, 2).tolist()}")
		n = unit(np.cross(u[i], v[i]))
		return p + way * t[i], -n * np.sign(n @ way)

	def down(self, s, z):
		return self.cast([s, 2.6, z], -UP)

	def up(self, s, z):
		return self.cast([s, -1.8, z], UP)

	def inward(self, s, h, far=2.2):
		return self.cast([s, h, far], -OUT)


def nose(part, skin):
	for sign in SIDES.values():
		make, f = Maker(part, sign), F["vane"]
		at, way = skin.inward(*f["at"])
		bend, tip = np.array(f["bend"]), np.array(f["tip"])
		make.turned("vane.plate", at - way * 0.004, way, [(0, 0.030), (0.006, 0.030), (0.008, 0.026)], "skin", 24, (False, True))
		d = unit(tip - bend)
		make.tube("vane.stem", [at - way * 0.01, at + (bend - at) * 0.55, bend + d * 0.004, bend + d * 0.022], [0.0125, 0.0105, 0.0095, 0.0088], "metal", 14)
		make.turned("vane.tube", bend + d * 0.015, d, [(0, 0.0088), (0.06, 0.0078), (0.10, 0.0052), (float(np.linalg.norm(tip - bend)) - 0.015, 0.0034)], "metal", 14)
		f = F["wedge"]
		foot = {k: skin.inward(*f[k]) for k in ("top", "front", "low", "bottom", "aft")}
		p = {k: v[0] - v[1] * 0.006 for k, v in foot.items()}
		way = unit(sum(v[1] for v in foot.values()))
		deep = f["deep"]
		lid = {"top": p["top"] + way * 0.008, "front": p["front"] + way * deep * 0.85, "low": p["low"] + way * deep, "bottom": p["bottom"] + way * deep, "aft": p["aft"] + way * 0.012}
		order = ("top", "front", "low", "bottom", "aft")
		make.rings("wedge", [[p[k] for k in order], [lid[k] for k in order]], "coated", smooth=False)
		mouth = [p["front"], p["low"], lid["low"], lid["front"]]           # its mouth, dark, a rim's width inside its fore face
		middle = np.mean(mouth, 0)
		look = np.cross(mouth[1] - mouth[0], mouth[3] - mouth[0])
		look = unit(look * np.sign(look @ (middle - np.mean([*p.values()], 0))))
		make.plate("wedge.mouth", [middle + (q - middle) * [0.80, 0.80, 0.80] + look * 0.0012 for q in mouth], look * 0.001, "dark")
	make = Maker(part)
	for (a, b), (c, d), deep in F["blades"]:
		root = [skin.up(s, 0.0)[0][1] for s in (a, b)]
		low = np.interp([c, d], [a, b], root) - deep
		w = lambda ring, half: [[s, h, z * half] for s, h, z in ring]
		rows = []
		for (s0, h0), (s1, h1), half in (((a, root[0] + 0.012), (b, root[1] + 0.012), 0.0075), ((c, low[0]), (d, low[1]), 0.0055)):
			at = lambda t, z: [s0 + (s1 - s0) * t, h0 + (h1 - h0) * t, half * z]
			rows.append([at(0, 0.25), at(0.22, 1), at(0.80, 1), at(1, 0.4), at(1, -0.4), at(0.80, -1), at(0.22, -1), at(0, -0.25)])
		make.rings("blade", rows, "skin", smooth=False)


def blister(part, skin):
	# Under the starboard side: a flat-topped rise whose two ends are windows
	f = F["blister"]
	foot, flat = ([(a, c), (b, c), (b, d), (a, d)] for a, b, c, d in (f["foot"], f["flat"]))
	under = lambda s, z, deep: [s, float(skin.up(s, z)[0][1]) - deep, z]
	Maker(part).rings("blister", [[under(*p, -0.01) for p in foot], [under(*p, f["deep"]) for p in flat]], lambda i, j: "coated" if j % 2 else "skin", (False, True), smooth=False)


def root(part, skin):
	# The small wedge over each wing's root
	f = F["root"]
	a, b, z = f["at"]
	for sign in SIDES.values():
		on = lambda s, y, h: [s, float(skin.down(s, y)[0][1]) + h, y]
		w, h = f["half"], f["high"]
		Maker(part, sign).rings("wedge", [[on(s, z - w, -0.01), on(s, z - w * k, up), on(s, z + w * k, up), on(s, z + w, -0.01)] for s, k, up in ((a, 0.9, 0.003), (b - 0.045, 0.82, h), (b, 0.82, h))], "skin", smooth=False)


def crest(part, skin):
	# The low wedge on the nose's crown, just ahead of the canopy: a face sloping up from the front, a short flat top, and a steeper one aft
	f = F["crest"]
	w = f["half"]
	on = lambda s, z, h: [s, float(skin.down(s, z)[0][1]) + h, z]
	Maker(part).rings("crest", [[on(s, -w, -0.01), on(s, -w * k, up), on(s, w * k, up), on(s, w, -0.01)] for s, k, up in zip(f["at"], (0.88, 0.45, 0.45, 0.88), (0.002, f["high"], f["high"] - 0.002, 0.002))], "skin", smooth=False)


def duct(part):
	# The air duct along each fin's foot, inboard: a housing from its raked mouth to its outlet, and the tail behind that
	f, panel = F["duct"], surfaces.fin()[4]
	n = panel.normal
	middle = lambda s, h: np.array([s, h, panel.middle[2] - (n[0] * (s - panel.middle[0]) + n[1] * (h - panel.middle[1])) / n[2]])
	at = f["outlet"]["at"]
	names = ("outer", "top", "low", "bottom")
	mouth, outlet = [np.array(f["mouth"][k], float) for k in names], [np.array([at, *f["outlet"][k]], float) for k in names]

	def opened(corners):
		# An opening's corners as five, the last between the bottom's and the fin's, and the housing's own, a lip outside them and inside the fin
		o, t, i, b = corners
		hole = np.array([o, t, i, b, (b * 2 + o) / 3])
		c = np.mean(corners, 0)
		return hole, [p + unit(p - c) * f["lip"] for p in (t, i, b)]

	(fore, lips), (back, rims) = opened(mouth), opened(outlet)
	first = np.array([middle(mouth[0][0] + 0.012, mouth[0][1] + 0.008), *lips, middle(mouth[3][0] + 0.012, mouth[3][1] - 0.008)])
	last = np.array([middle(at, 0.56), *rims, middle(at, 0.262)])
	end = f["tail"]
	for sign in SIDES.values():
		make = Maker(part, sign)
		make.rings("duct", [first + (last - first) * t for t in np.linspace(0, 1, 15)], "skin", (False, False), smooth=False)
		for name, rim, hole, far, way in (("mouth", first, fore, back, 1), ("outlet", last, back, fore, -1)):
			run = (far.mean(0) - hole.mean(0)) / abs(far.mean(0)[0] - hole.mean(0)[0])
			deep = [hole, hole + run * 0.02, hole + run * f["deep"]]
			grid = np.array([rim, *deep])
			mesh.loft(part, make.name(f"duct.{name}"), make.place(grid), lambda i, j: "skin" if i == 0 else "dark", closed=True, inside=make.place(hole.mean(0) - AFT * way * 0.03), inward=True, smooth=False)
			make.plate(f"duct.{name}.back", deep[-1], AFT * 0.002, "dark")
		slab = np.array([last[0], back[0] + n * 0.012, back[3] + n * 0.012, last[4]])      # what stands between the outlet and the fin runs out into it
		gone = np.array([middle(end, 0.50), middle(end, 0.47) - n * 0.008, middle(end, 0.34) - n * 0.008, middle(end, 0.30)])
		make.rings("duct.tail", [slab + (gone - slab) * t for t in np.linspace(0, 1, 7)], "skin", (True, False), smooth=False)


def dome(part, skin):
	# The low dome on the spine, a half ellipse across at each station
	line, half = np.array(F["dome"]["line"]), F["dome"]["half"]
	high = line[:, 1].max()
	rings = []
	for s in np.linspace(line[0, 0] + 0.004, line[-1, 0] - 0.004, 17):
		h = float(np.interp(s, *line.T))
		w = half * math.sqrt(max(h / high, 0.02))
		ring = []
		for v in np.linspace(0, math.pi, 15):
			z = w * math.cos(v)
			ring.append([s, float(skin.down(s, z)[0][1]) - 0.003 + (h + 0.003) * math.sin(v) ** 0.8, z])
		rings.append(ring + [[s, float(skin.down(s, z)[0][1]) - 0.012, z] for z in np.linspace(-w, w, 7)[1:-1]])
	Maker(part).rings("dome", rings, "skin")


def scoop(part, skin):
	# The raked scoop on the port shoulder: a mouth of four corners, its upper lip ahead of its foot, and a body whose four
	# lines run from them down into the skin at one place aft
	make, f = Maker(part, -1), F["scoop"]
	names = ("inner", "top", "side", "outer")
	down = lambda p: np.array([p[0], skin.down(p[0], -p[2])[0][1], p[2]])
	lines = [(np.array(f[k], float), shape.curved(f[k], 1), shape.curved(f[k], 2)) for k in names]

	def ring(t, inside=0.0):
		out = []
		for k, (line, side, over) in enumerate(lines):
			s = line[0, 0] + (line[-1, 0] - line[0, 0]) * t
			q = down([s, 0, float(side(s)) + f["lip"][k][0] * inside])
			q[1] += max(float(over(s)), 0) - f["lip"][k][1] * inside + (0.0015 if k in (1, 2) else -0.004)
			out.append(q)
		return np.array(out + [down(q) - [0, 0.012, 0] for q in (out[3], out[0])])

	make.rings("scoop", [ring(t) for t in np.linspace(0, 1, 19)], "skin", (False, True), smooth=True)
	inner = lambda t, k: ring(t, 1).mean(0) + (ring(t, 1) - ring(t, 1).mean(0)) * k
	throat = np.array([ring(0), ring(0.002, 1), inner(0.10, 0.88), inner(0.22, 0.60)])
	from mesh import loft
	loft(part, "scoop.throat.l", make.place(throat[:, [*range(6), 0]]), lambda i, j: "skin" if i == 0 else "dark", inside=make.place(throat[0].mean(0) - AFT * 0.05), inward=True, smooth=False)
	make.plate("scoop.back", throat[-1], AFT * 0.002, "dark")


def tips(out):
	# The wing tips' lamps above and below, and the wicks on the wings' and tailplanes' aft corners
	f, w = F["lamps"], F["wicks"]
	for side, sign in SIDES.items():
		make = Maker(out[f"wing_{side}"], sign)
		s, y = f["at"]
		m, h = (float(v) for v in surfaces.height(s, y))
		a, b = f["half"]
		for way, high in ((1, f["up"]), (-1, f["down"])):
			foot = np.array([s, m + way * h * 0.7, y])
			plate = [[a * 1.3 * math.cos(v), 0, b * 1.3 * math.sin(v)] for v in np.linspace(0, 2 * math.pi, 7)[:-1]]
			make.rings("lamp.plate", [[foot + p for p in plate], [foot + np.array(p) * 0.9 + UP * way * 0.010 for p in plate]], "skin", smooth=False)
			turn = np.linspace(0, 2 * math.pi, 20, endpoint=False)
			make.rings("lamp", [[foot + [a * k * math.cos(v), way * (0.008 + (high - 0.008) * u), b * k * math.sin(v)] for v in turn] for u, k in ((0, 1), (0.35, 0.95), (0.7, 0.74), (0.92, 0.42), (1, 0.12))], "starboard" if sign > 0 else "port")
		wick(make, *w["wing"], surfaces.height(w["wing"][0] - 0.05, w["wing"][1])[0])
		s, y, long_ = w["tail"]
		wick(Maker(out[f"stabilator_{side}"], sign), s, y, long_, 0.02)


def wick(make, s, y, long_, h):
	make.tube("wick", [[s - 0.03, float(h), y], [s + 0.01, float(h), y], [s + long_, float(h) - 0.002, y]], [0.0032, 0.0032, 0.0020], "black", 8)


def add(out):
	skin = Skin(out["body"])
	nose(out["body"], skin)
	blister(out["body"], skin)
	root(out["body"], skin)
	crest(out["body"], skin)
	duct(out["body"])
	dome(out["body"], skin)
	scoop(out["body"], skin)
	tips(out)
