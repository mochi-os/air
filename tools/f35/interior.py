# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's cockpit as its pilot sees it, one for all three variants (interior.json): the display under its hood, the panels beside and
# below it, consoles, stick, throttle, pedals, seat, the canopy's bow and frame from inside, and the shell that closes it all round.
# In the measuring frame, inches. numpy only.
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import numpy as np

import airframe
import cockpit
import controls
from kit import Face, Pit, inset, rectangle, rounded
import forms
from hands import stick, throttle
import furnish
import hood as glare
from seat import seat
import surround
from solids import beam, box, hose, real, rings, triangles, tube, unit

F = json.load(open(os.path.join(HERE, "interior.json")))
X, Y, Z = np.eye(3)
RIGHT = -Y        # the pilot's
GONE = 50 / 0.0254        # how far a control that a variant lacks is taken away, as the F/A-18C's jettisoned canopy is
at = lambda pairs, v: np.interp(v, *np.array(pairs, float).T)
lean = lambda angle: [-np.sin(np.radians(angle)), 0, np.cos(np.radians(angle))]
SCREEN, SIDE, MIDDLE = (Face([F[k]["middle"][0], 0, F[k]["middle"][1]], RIGHT, lean(F[k]["lean"])) for k in ("display", "side", "middle"))
TOP = Face([0, 0, F["console"]["top"]], RIGHT, -X)        # a console's top: a place on it is (-y, -s)
_halves = {}


def reach(s, z):
	# How far out the hull's skin stands at a station and heights
	k = round(float(s), 1)
	if k not in _halves:
		h = airframe.hull(np.array([k]))[0]
		_halves[k] = h[h[:, 1].argmax() :]
	h = _halves[k]
	z = np.asarray(z, float)
	return np.where(z > h[-1, 2], 0.0, np.interp(z, np.maximum.accumulate(h[:, 2]), h[:, 1]))


def crown(s):
	reach(s, 0)
	return _halves[round(float(s), 1)][-1, 2]


def toward(t, place):
	# Faces turned to look toward a place (or toward one for each)
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	return np.where(((n * (np.asarray(place, float) - t.mean(1))).sum(1) < 0)[:, None, None], t[:, ::-1], t)


def away(t, place):
	return toward(t, place)[:, ::-1]


def both(m, node, t, finish):
	m.put(node, t, finish)
	m.put(node, (t * [1, -1, 1])[:, ::-1], finish)


def loft(m, node, rows, finish):
	m.put(node, rings(rows), finish)


def lay(m, face, rows, flat=False):
	# A panel's rows of controls and lettering. flat: a console, whose rows are placed by (s, y)
	for row in rows:
		r = {k: v for k, v in row.items() if k != "guess"}
		kind, name = r.pop("kind"), r.pop("name", None)
		if "at" in r:
			spot = r.pop("at")
			u, v = (-spot[1], -spot[0]) if flat else spot
		if kind == "text":
			m.text(r["words"], face, u, v, r["height"], turn=-r.get("turn", 0), out=0.09)
		elif kind == "mark":
			m.mark(r["lines"], face, r["height"], out=0.09)
		elif kind == "hazard":
			for outline in r["outlines"]:
				m.hazard("fixed", face, np.array(outline), 0.088, r["pitch"], r["lean"], share=r["share"], start=0.0)
		elif kind == "toggle":
			m.toggle(name, face.moved(0, 0, 0.08), u, v, **{k: tuple(v) if k == "points" else v for k, v in r.items() if k != "holds"}, throw=19.0)
		elif kind == "cage":
			m.cage(name, face.moved(0, 0, 0.08), u, v, r["wide"], r["long"], r["tall"], holds={"drive": f"cockpit.{name.removesuffix('_guard')}", "value": 0})
		elif kind == "guard":
			m.guard(name, face.moved(0, 0, 0.08), u, v, r["wide"], r["long"], r["tall"], holds={"drive": f"cockpit.{name.removesuffix('_guard')}", "value": 0})
		elif kind == "knob":
			m.knob(name, face.moved(0, 0, 0.08), u, v, **r)
		elif kind == "rocker":
			m.rocker(name, face.moved(0, 0, 0.1), u, v)
		elif kind == "key":
			gone, leaves = r.pop("gone", 0), r.pop("leaves", False)
			if leaves:        # a variant without it takes it away whole
				m.joint(f"{name}_gone", face.at(u, v), "slide", Z, [[0, 0], [1, GONE]], flown=True, rest=gone)
			m.key(name, face.moved(0, 0, 0.08), u, v, r["wide"], words=r["words"], height=r["height"], lit=r["lit"], **({"parent": f"{name}_gone"} if leaves else {}))
		elif kind == "lamp":
			m.lamp(name, face.moved(0, 0, 0.08), u, v, *r["size"], r["colour"])
		elif kind == "loop":
			m.loop(face.moved(0, 0, 0.08), u, v, r["wide"], r["tall"], r["turn"])
		else:
			getattr(controls, kind)(m, name, face, u, v, **r)


# --- the front ----------------------------------------------------------------------------
def display(m):
	# One screen in two halves behind a black frame, a dark seam between them
	w, h = F["display"]["lit"]
	m.frame("fixed", SCREEN, rectangle(w + 1.6, h + 1.35, 0.35), rectangle(w, h, 0.05, 3), -0.5, 0.34, "black", -0.02, 0.1)
	for name, side in (("left", -1), ("right", 1)):
		a, b = sorted((side * w / 2, side * 0.035))
		m.flat("fixed", SCREEN, [(a, -h / 2), (b, -h / 2), (b, h / 2), (a, h / 2)], 0.0, "screen")
		m.screens[f"display_{name}"] = [SCREEN.at(u, v) for u, v in ((a, h / 2), (b, h / 2), (b, -h / 2), (a, -h / 2))]
	m.flat("fixed", SCREEN, rectangle(0.07, h), 0.004, "dark")
	m.solid_through("fixed", SCREEN, rectangle(w + 1.3, h + 1.0), -0.4, -4.0, "dark")


def sides(m):
	# The grey blocks beside the display, the black panels on them and their controls
	d = F["side"]
	for sign in (-1, 1):
		m.solid_through("fixed", SIDE, np.array(d["outline"]) * [sign, 1], 0.0, -0.3, "grey", 0.07)        # grey in front, their flanks black (dvFms2390272, dvDem5529869)
		m.solid_through("fixed", SIDE, np.array(d["flank"]) * [sign, 1], -0.32, -d["deep"], "black")
		edging(m, d["bar"], sign)
	for plate in d["plates"].values():
		m.solid("fixed", SIDE, rounded(plate, 0.09), -0.02, 0.08, "black", 0.02)
	for u, v in d["screws"]:
		m.screw("fixed", SIDE.moved(0, 0, 0.08), u, v)
	lay(m, SIDE, d["left"])
	lay(m, SIDE, d["right"])


def edging(m, b, sign):
	# The grey edge down a side panel's inner side: a thin strip set back beside the panel's upper half, a block at its middle whose face
	# slopes, and a wider strip from there past the console into the foot well. The black flank beside it steps in along a pale chamfer
	# that runs forward from the block. Each place [to the pilot's right, up, how wide] on the panel's face
	mirror = np.array([1, -sign, 1.0])        # built to port, then set on its side
	seat = lambda u, v, out: SIDE.at(u, v, out) * [1, -1, 1]
	back = np.array([-0.45, 0, -0.1])

	def strip(places):
		rows = []
		for p, wide in places:
			e = min(0.05, wide / 5)
			rows.append([p + q for q in (Y * e, Y * (wide - e), Y * wide + back * 0.12, Y * wide + back, back, back * 0.12)])
		m.put("fixed", rings(np.array(rows) * mirror), "grey")
	strip([(seat(u, v, -b["back"]), w) for u, v, w in b["upper"]])
	(u, v, w), (u1, v1, w1) = b["head"], b["sill"]
	strip([(seat(u + 0.1, v + 0.12, -b["back"]), w - 0.2), (seat(u, v, -0.12), w), (seat(u1, v1, -0.08), w1), (seat(u1 + 0.05, v1 - 0.12, -0.3), w1 - 0.1)])
	strip([(seat(u, v, -0.1), w) for u, v, w in b["lower"]] + [(np.array(p), w) for *p, w in b["foot"]])
	m.put("fixed", rings(np.array([[seat(u + e, v, h) for e, h in ((0, -0.3), (0.18, -0.3), (0.18, 0.02), (0, 0.02))] for u, v in b["strip"]]) * mirror), "grey")
	a, z = seat(b["head"][0] + 0.5, b["head"][1] + 0.1, -0.5), np.array(b["seam"], float)
	m.put("fixed", beam(a * mirror, z * mirror, Z, [(0, 0.16, 0.1), (1, 0.1, 0.1)], 0.02), "grey")
	m.put("fixed", box(np.array([108.6, 10.02, 17.75]) * mirror, X, Z, (5.2, 0.5, 0.1), 0.0), "dark")        # the dark joint over the leg panel


def middle(m):
	# The pedestal between the knees: the brightness panel hung under the display, the grey case, its panels, and the column to the floor
	d = F["middle"]
	m.solid_through("fixed", MIDDLE, d["bright"], 0.08, -2.4, "black", 0.05)
	m.solid_through("fixed", MIDDLE, rounded(d["case"], 0.12), 0.0, -d["deep"], "grey", 0.08)
	for name in ("lower", "blank"):
		m.solid("fixed", MIDDLE, rounded(d[name], 0.1), -0.02, 0.08, "black", 0.02)
	m.solid("fixed", MIDDLE, rounded(d["vent"], 0.12), -0.02, 0.08, "satin", 0.02)
	for u, v in d["screws"]:
		m.screw("fixed", MIDDLE.moved(0, 0, 0.08 if v > -14 or -0.6 < u < 1.8 else 0.0), u, v, 0.1)
	lay(m, MIDDLE, d["rows"])
	m.put("fixed", box([d["middle"][0] - 0.4, -0.05, 8.5], X, Y, (6.0, 5.0, 14.0), 0.3), "black")


def hood(m):
	glare.hood(m, F["hood"], SCREEN, F["display"]["lit"])


# --- beside and below ---------------------------------------------------------------------
def slotted(m, face, outer, slot, high, finish, deep):
	# A plate with a slot through it, dark below
	m.frame("fixed", face, outer, slot, -0.02, high, finish, -deep, 0.02, "dark")
	m.flat("fixed", face, slot, -deep, "dark")


def plated(s0, s1, y0, y1):
	# A console's rectangle by station and buttline, as an outline on its top
	return rectangle(y1 - y0, s1 - s0, 0.12) + [-(y0 + y1) / 2, -(s0 + s1) / 2]


def walled(s):
	# How far out the wall under a sill stands at a station (or at each of some)
	one = lambda k: max(float(reach(k, float(at(cockpit.C["frame"], k)))) - float(at(F["shell"]["sill"], k)), 0.6)
	return np.array([one(k) for k in s]) if np.ndim(s) else one(s)


def consoles(m):
	d = F["console"]
	for side, sign in (("left", 1), ("right", -1)):
		c = d[side]
		turned = lambda box_: plated(*box_) * [sign, 1]
		plate = turned(c["plate"])
		if side == "left":
			m.solid("fixed", TOP, turned(c["strip"]), -0.02, 0.05, "grey", 0.02)
			a, b, y0, y1 = c["strip"]
			m.solid("fixed", TOP, plated(a + 0.22, b - 0.22, y0 + 0.12, y1 - 0.12), 0.0, 0.08, "black", 0.015)
			s0, s1, y0, y1 = c["slot"]
			slotted(m, TOP, plate, plated(s0, s1, y0, y1), 0.08, "grey", 2.2)
			m.frame("fixed", TOP.moved(0, 0, 0.08), plated(s0 - 0.75, s1 + 0.75, y0 - 0.6, y1 + 0.6), plated(s0 - 0.12, s1 + 0.12, y0 - 0.12, y1 + 0.12), -0.02, 0.07, "grey", -0.02, 0.03)        # the raised frame round it
			for y in (y0 + 0.02, y1 - 0.02):        # the slot's brush seals
				m.solid("fixed", TOP, plated(s0 + 0.1, s1 - 0.1, y - 0.16 if y < (y0 + y1) / 2 else y, y if y < (y0 + y1) / 2 else y + 0.16), 0.0, 0.12, "rubber", 0.02)
		else:
			m.solid("fixed", TOP, plate, -0.02, 0.08, "grey", 0.02)
			w = turned(c["well"])
			m.solid("fixed", TOP, w, -0.02, 0.05, "black", 0.02)
			m.frame("fixed", TOP, inset(w, 0.45), inset(w, 0.55), 0.0, 0.07, "dark", 0.0)
			b = turned(c["front"]["plate"])        # the black plate ahead of the stick, its bright screw (dvFms2390272)
			m.solid("fixed", TOP.moved(0, 0, 0.08), rounded(b[[0, 3, 6, 9]] if len(b) == 12 else b, 0.45), -0.02, 0.06, "black", 0.02)
			s_, y_ = c["front"]["screw"]
			m.screw("fixed", TOP.moved(0, 0, 0.14), y_, -s_, 0.2, "steel")
		m.solid("fixed", TOP, turned(c["aft"]), -0.02, 0.08, "black", 0.02)
		for s, y in c["screws"]:
			m.screw("fixed", TOP.moved(0, 0, 0.08), -y * sign, -s)
		rows = [dict(r, at=[r["at"][0], r["at"][1] * sign, *r["at"][2:]]) for r in c["rows"]]
		lay(m, TOP, [{k: v for k, v in r.items() if k != "flat"} for r in rows], flat=True)
	surround.rests(m, F["surround"]["rest"], d["top"] - 0.05)
	surround.looms(m, walled, d["top"])
	m.region = "stowage"
	furnish.sills(m, F["furnish"]["sills"], walled, lambda s: float(at(cockpit.C["frame"], s)), lambda s: float(at(F["shell"]["sill"], s)), lambda face, u, v, radius: surround.port(m, "fixed", face, u, v, radius))
	furnish.walls(m, F["furnish"]["walls"], walled)
	furnish.consoles(m, F["furnish"]["consoles"], TOP, plated)
	surround.boxes(m, behind, np.radians(cockpit.K["seat"]["lean"]))


def pedals(m):
	d = F["pedals"]
	s, y, z = d["at"]
	m.joint("pedal_adjust", [s, 0, z], "slide", X, [[0, 0], [1, d["adjust"]]], flown=True)
	lean_ = np.radians(28)
	for name, sign in (("left", 1), ("right", -1)):
		node, tip = f"pedal_{name}", f"pedal_{name}_brake"
		foot = np.array([s, y * sign, z - 1.6])
		m.joint(node, foot, "slide", X * (1 if sign > 0 else -1), [[-1, -d["stroke"]], [1, d["stroke"]]], parent="pedal_adjust", flown=True, drive="cockpit.rudder")
		m.joint(tip, foot, "rotate", Y, [[0, 0], [1, -0.35]], parent=node, flown=True, drive=f"cockpit.brake_{name}")
		f = Face(foot, RIGHT, unit([-np.sin(lean_), 0, np.cos(lean_)]))
		m.solid(tip, f, rounded(rectangle(4.2, 7.0) + [0, 3.1], 0.5, 6), -0.5, 0.0, "black", 0.05)
		m.frame(tip, f, rounded(rectangle(4.1, 6.9) + [0, 3.1], 0.45, 6), rounded(rectangle(3.8, 6.6) + [0, 3.1], 0.36, 6), -0.02, 0.09, "black", 0.0, 0.03, lip=0.03)        # a rim round the plate
		for k in range(7):        # its treads
			m.solid(tip, f, rectangle(3.4, 0.34, 0.12) + [0, 0.5 + k * 0.85], 0.0, 0.16, "rubber", 0.035)
		m.solid(tip, f, rounded(rectangle(4.6, 0.5) + [0, -0.55], 0.15, 5), -0.6, 0.5, "steel", 0.05)
		for x in (-2.3, 2.3):        # cheeks that keep the boot on
			m.solid(tip, f, rounded(rectangle(0.22, 4.4) + [x, 1.7], 0.1, 5), -0.55, 0.75, "black", 0.035)
		n = forms.coarser(28, 12)
		line = forms.smooth([(-1.15, 0.2), (-2.3, 2.2), (-4.2, 5.4), (-4.75, 7.2), (-4.6, 8.8)], forms.coarser(16, 7))        # the arm it hangs by, behind the plate and up to the bar
		way = np.gradient(line, axis=0)
		way /= np.linalg.norm(way, axis=1)[:, None]
		wide_ = np.linspace(0.62, 0.85, len(line))
		m.put(node, rings([foot + np.array([a, 0, b]) + np.multiply.outer(q[:, 0], Y) + np.multiply.outer(q[:, 1], [w[1], 0, -w[0]]) for (a, b), w, k in zip(line, way, wide_) for q in [forms.oval(k, 0.42, 3.2, n)]]), "steel")
		m.put(node, tube(foot + [-0.2, -2.0, -0.05], foot + [-0.2, 2.0, -0.05], 0.42, n=24), "steel")
	m.put("fixed", tube([s - 4.6, -8.8, z + 7.2], [s - 4.6, 8.8, z + 7.2], 0.7, n=forms.coarser(30, 12)), "steel")
	surround.well(m, s, float(at(F["shell"]["floor"], 96)))
	furnish.well(m, F["furnish"]["well"], float(at(F["shell"]["floor"], 96)))


# --- the seat, and what closes the cockpit ------------------------------------------------
def canopy(m):
	# What the canopy carries round the pilot: the bow, its handles, and the frame's inner side. It swings with the exterior's canopy
	c, b = cockpit.C, cockpit.C["bow"]
	place = [c["hinge"]["place"][0], 0, c["hinge"]["place"][1]]
	m.joint("canopy_gone", place, "slide", Z, [[0, 0], [1, GONE]], flown=True)
	m.joint("canopy_frame", place, "rotate", Y, [[0, 0], [1, -np.radians(c["hinge"]["open"])]], parent="canopy_gone", flown=True, drive="cockpit.canopy")
	node = "canopy_frame"
	rows = cockpit.bow(low=b["foot"] - 0.6)
	m.put(node, rings(rows), "black")
	h = F["bow"]
	top, foot = np.array(h["handle"], float)
	for sign in (1, -1):
		inner = lambda z: float(reach(b["station"], z)) - 2.4
		s_ = b["station"] + float(at(b["lean"], top[2])) + 0.4
		path = np.array([[s_, inner(top[2] + 0.6), top[2] + 0.6], [top[0] - 0.7, top[1] + 0.05, top[2] + 0.5], [*top[:2], top[2] - 0.35], (top + foot) / 2, [*foot[:2], foot[2] + 0.35], [foot[0] - 0.7, foot[1] + 0.1, foot[2] - 0.5], [s_ + 1.2, inner(foot[2] - 0.6), foot[2] - 0.6]])
		m.put(node, hose(path * [1, sign, 1], h["radius"], 12, 5), "black")
	surround.bow(m, node, rows)
	surround.feet(m, node, F["surround"]["feet"])
	# the frame's inner side, from the sill to the glass, and its lip along the glass
	s = np.unique(np.concatenate([np.arange(76.0, 181, 2.0), [101.6, 110.3, 114.9]]))
	rows = []
	for k in s:
		z0, z1 = float(at(c["frame"], k)), float(at(c["glass"], k))
		if z1 > crown(k) - 1.6:
			continue
		z = np.array([z0, z0 + 0.1, (z0 + z1) / 2, z1 + 0.1, z1 + 0.35, z1 + 0.35])
		in_ = np.array([0.25, 1.1, 1.15, 1.05, 0.8, 0.12])
		rows.append(np.stack([np.full(6, k), np.maximum(reach(k, z) - in_, 0.2), z], 1))
	g = np.array(rows)
	both(m, node, toward(triangles(g), g.mean((0, 1)) * [1, 0, 1] + [0, 0, 10]), "black")
	middle_ = lambda q: np.array([np.interp(q, g[:, 2, 0], (g[:, 1, k] + g[:, 3, k]) / 2) for k in range(3)])

	def facing(q):
		n = unit(np.cross(middle_(q + 1) - middle_(q - 1), [np.interp(q, g[:, 2, 0], g[:, 3, k] - g[:, 1, k]) for k in range(3)]))
		return n if n[1] < 0 else -n
	surround.rail(m, node, middle_, facing)
	s = g[4:, 0, 0]        # the seal along the glass
	seal = np.stack([[np.interp(q, g[:, 4, 0], g[:, 4, k]) for k in range(3)] for q in s])
	both(m, node, rings([[p + [0, a, b] for a, b in ((-0.16, -0.2), (0.12, -0.2), (0.2, 0.0), (0.12, 0.2), (-0.16, 0.16), (-0.24, 0.0))] for p in seal]), "hose")


def behind(z):
	# The station of the bulkhead behind the seat at a height: it leans as the seat's rails do
	b = cockpit.K["seat"]
	return b["corner"][0] + 10.8 / np.cos(np.radians(b["lean"])) + (z - b["corner"][1]) * np.tan(np.radians(b["lean"]))


def shell(m):
	# The sills, the walls under them, the consoles' tops, the floor, the deck behind and the ends: nothing of the airframe's inside is seen past them
	d, c = F["shell"], cockpit.C
	cut = F["surround"]["rest"]["recess"]        # the starboard shelf is open here for the arm's rest
	# Close enough together, and at each corner of the lines they follow, that what lies on a sill or on its wall, each by the same lines, does not sink into them
	corners = [k for line in (c["frame"], d["sill"]) for k, _ in line if 69 < k < 180]
	s = np.unique(np.concatenate([np.arange(69.0, 100, 3.0), np.arange(99.0, 150, 0.75), np.arange(150.0, 181, 3.0), [90.0], corners, cut[:2]]).round(4))
	rows = []
	for k in s:
		z = float(at(c["frame"], min(k, 178)))
		y = float(reach(k, z))
		sill = max(y - float(at(d["sill"], k)), 0.6)
		shelf = min(float(at(d["shelf"], k)), z - 0.6)
		inner = min(sill - 0.1, float(at(d["inner"], k)))
		floor = min(max(float(at(d["floor"], k)), 0), shelf)
		rows.append([[k, float(reach(k, z - 0.12)) - 0.05, z - 0.12], [k, y - 0.15, z - 0.05], [k, max(y - 0.5, 0.7), z + 0.0], [k, sill + 0.25, z - 0.02], [k, sill, z - 0.25], [k, sill, shelf], [k, inner, shelf], [k, inner, floor], [k, 0.0, floor]])
	g, d_top = np.array(rows), float(at(d["shelf"], cut[0]))
	for a, b, finish in ((0, 4, "black"), (4, 5, "black"), (5, 6, "grey"), (6, 7, "black"), (7, 8, "dark")):
		t = triangles(g[:, a : b + 1])
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		middle_ = t.mean(1)
		way = np.stack([np.zeros(len(t)), -middle_[:, 1] * 0.35 - 0.01, 60 - middle_[:, 2]], 1)
		t = np.where(((n * way).sum(1) < 0)[:, None, None], t[:, ::-1], t)
		under = middle_[:, 0] < F["side"]["middle"][0] + (F["side"]["middle"][1] - 17) * np.tan(np.radians(F["side"]["lean"])) if finish == "grey" else np.zeros(len(t), bool)        # ahead of the side panels, in the dark under the display (dvFms2390272)
		over = finish == "grey"
		middle_ = t.mean(1)
		gone = over & (middle_[:, 0] > cut[0]) & (middle_[:, 0] < cut[1])
		both(m, "fixed", t[~under & ~gone], finish)
		if over:
			m.put("fixed", t[gone], finish)
			for a_, b_ in ((min(float(at(d["inner"], cut[0])), cut[2]), cut[2]), (cut[3], float(max(walled(cut[0]), walled(cut[1]))))):        # what is left either side of the opening
				q = np.array([[cut[0], -a_, d_top], [cut[1], -a_, d_top], [cut[1], -b_, d_top], [cut[0], -b_, d_top]])
				m.put("fixed", toward(np.array([q[[0, 1, 2]], q[[0, 2, 3]]]), [128, 0, 60]), finish)
		if under.any():
			both(m, "fixed", t[under], "black")
	for ring, place in ((g[0, 1:], [130, 0, 40.0]), (g[-1, 1:], [100, 0, 40.0])):
		q = np.concatenate([ring, [[ring[0, 0], 0, ring[0, 2]]]])
		f = np.stack([np.broadcast_to([ring[0, 0], 0, ring[0, 2]], q[1:].shape), q[1:], q[:-1]], 1)
		both(m, "fixed", toward(real(f), place), "dark")
	m.put("fixed", cockpit.bulkhead(), "black")
	# behind the seat: the rails' bulkhead, leaning with them, from wall to wall
	face = behind
	z = np.array([4.0, 18.0, 30.0, 34.0])
	line = np.stack([face(z), np.full(4, 0.0), z], 1)
	wide = np.array([12.0, 19.0, 19.5, 19.0])
	g = np.stack([line - Y * wide[:, None], line + Y * wide[:, None]], 1)
	m.put("fixed", toward(triangles(g), [100, 0, 30]), "black")


def assemble(detail=1.0):
	# detail: how finely its soft and moulded forms are cut
	m, forms.DETAIL = Pit(), detail
	for make in (display, sides, middle, hood, consoles, throttle, stick, pedals, seat, canopy, shell):
		m.region = make.__name__
		make(m)
	return m


if __name__ == "__main__":
	m = assemble()
	print(sum(len(t) for some in m.nodes.values() for t, _ in some), "triangles,", len(m.joints), "joints,", len(m.legends), "legends,", len(m.grips), "grips")
	print(sorted(m.joints))
