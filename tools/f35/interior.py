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
from kit import Face, Pit, circle, inset, rectangle, rounded
from solids import beam, box, hose, quads, real, rings, round_, triangles, tube, unit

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


# --- controls that the kit has no word for -------------------------------------------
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
			m.hazard("fixed", face, np.array(r["outline"]), 0.088, 0.42)
		elif kind == "toggle":
			m.toggle(name, face.moved(0, 0, 0.08), u, v, **{k: tuple(v) if k == "points" else v for k, v in r.items() if k != "holds"}, throw=19.0)
		elif kind == "cage":
			m.cage(name, face.moved(0, 0, 0.08), u, v, r["wide"], r["long"], r["tall"], holds={"drive": f"cockpit.{name.removesuffix('_guard')}", "value": 0})
		elif kind == "guard":
			m.guard(name, face.moved(0, 0, 0.08), u, v, r["wide"], r["long"], r["tall"], holds={"drive": f"cockpit.{name.removesuffix('_guard')}", "value": 0})
		elif kind == "knob":
			striped = r.pop("striped", False)
			f = m.knob(name, face.moved(0, 0, 0.08), u, v, **r)
			if striped:        # a yellow and black cap
				m.hazard(name, f, circle(r["radius"] * 0.7, 20), r["tall"] + 0.005, 0.5)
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
			globals()[f"make_{kind}"](m, name, face, u, v, **r)


def make_gear(m, name, face, u, v, travel):
	# The gear handle: a wheel-shaped wedge on an arm that slides down its slot
	f = face.moved(u, v, 0.08)
	m.flat("fixed", f, rounded([(0.09, -travel - 0.3), (0.09, 0.3), (-0.09, 0.3), (-0.09, -travel - 0.3)], 0.08), 0.004, "dark")
	m.joint(name, f.middle, "rotate", f.across, [[0, 0], [1, -0.5]], grip=(f.at(0, -0.5, 1.5), 0.55), positions=2, rest=1)
	pivot = f.moved(0, -travel / 2, 0)
	m.joints[name]["place"] = pivot.at(0, 0, -2.2)        # its arm turns about a pivot well behind the panel
	m.put(name, tube(f.at(0, 0, -0.6), f.at(0, 0, 1.0), 0.13, n=10), "metal")
	s = Face(f.at(0, 0, 1.0), f.up, f.normal)
	side = float(np.sign(s.normal @ f.across))
	m.solid_through(name, s, rounded([(-0.52, -0.02), (0.5, -0.08), (0.62, 0.2), (0.42, 0.72), (0.05, 0.86), (-0.4, 0.62), (-0.6, 0.24)], 0.12), -0.2 * side, 0.2 * side, "white", 0.06)
	for k in (-1, 1):
		m.solid_through(name, s, rounded([(-0.36, 0.1), (0.36, 0.08), (0.3, 0.52), (0.02, 0.62), (-0.3, 0.44)], 0.08), k * 0.2 * side, k * 0.215 * side, "lens")
	m.lamps["gear_handle"] = {"at": f.at(0, 0, 1.86), "normal": f.normal, "right": f.across, "up": f.up, "size": [0.4, 0.8], "colour": "red", "joint": name}


def make_latch(m, name, face, u, v):
	# A black lever down the panel's inner edge, a red tab at its foot and a bright catch at its head
	f = face.moved(u, v, 0.08)
	m.solid("fixed", f, rounded(rectangle(0.62, 1.0) + [0.0, 1.35], 0.12), 0, 0.55, "steel", 0.05)
	m.turned("fixed", f, 0, 1.35, [(0.2, 0.5), (0.2, 0.75), (0.13, 0.8)], "metal", 14)
	m.joint(name, f.at(0, 1.35, 0.5), "rotate", f.across, [[0, 0], [1, 0.7]], grip=(f.at(0, -0.6, 0.9), 0.7), positions=2, rest=0)
	rows = []
	for along, wide, out, deep in ((1.5, 0.34, 0.7, 0.24), (0.9, 0.42, 0.85, 0.3), (0.0, 0.5, 0.95, 0.34), (-0.9, 0.56, 0.9, 0.36), (-1.4, 0.4, 0.8, 0.3)):
		rows.append([f.at(x, along, out + y) for x, y in rounded(rectangle(wide, deep), 0.09)])
	loft(m, name, rows, "grip")
	m.solid(name, f, rounded([(0.24, -2.1), (0.24, -1.2), (-0.24, -1.2), (-0.24, -2.1)], 0.1), 0.6, 0.92, "red", 0.05)


def make_standby(m, name, face, u, v, size, screen, lift):
	# The standby display: a box proud of its panel, its screen, two keys under it and a knob at its corner
	f = face.moved(u, v, 0.08)
	top, low = 0.36, -size[1] / 2
	s = f.moved(0, top)
	outer, inner = rectangle(*size, 0.1), rectangle(*screen, 0.1) + [0, top]
	m.frame("fixed", f, outer, inner, -0.02, lift + 0.16, "black", 0.09, 0.03)
	m.flat("fixed", s, rectangle(screen[0] + 0.02, screen[1] + 0.02), 0.1, "screen")
	m.screens[name] = [s.at(x * screen[0] / 2, y * screen[1] / 2, 0.1) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	g = f.moved(0, 0, lift + 0.16)
	for k, x in enumerate((-0.5, 0.36)):
		m.key(f"{name}_button_{k + 1}", g, x, low + 0.42, 0.56, 0.3, proud=0.1)
	m.knob(f"{name}_knob", g, 1.28, low + 0.42, 0.21, 0.4, flutes=6)
	for x in (-1, 1):
		m.screw("fixed", g, x * (size[0] / 2 - 0.16), size[1] / 2 - 0.16, 0.07)


def make_pedal(m, name, face, u, v):
	# The pedals' adjustment: a knob on a stem in a slot, its name on a plate above
	f = face.moved(u, v)
	m.solid("fixed", f, rounded(rectangle(1.06, 0.5) + [0.02, 1.62], 0.2), 0, 0.05, "black", 0.01)
	m.text("PEDAL ADJ", f, 0.02, 1.62, 0.11, out=0.06)
	m.solid("fixed", f, rounded(rectangle(0.9, 2.3), 0.12), 0, 0.05, "black", 0.012)
	m.flat("fixed", f, rounded(rectangle(0.2, 1.7), 0.09), 0.056, "dark")
	m.joint(name, f.middle, "slide", f.up, [[-1, -0.55], [0, 0], [1, 0.55]], grip=(f.at(0, 0, 0.75), 0.3), positions=None, momentary=True)
	m.turned(name, f, 0, 0, [(0.09, -0.1), (0.09, 0.5)], "metal", 10)
	m.turned(name, f, 0, 0, [(0.13, 0.45), (0.24, 0.52), (0.26, 0.8), (0.2, 0.92), (0.1, 0.95)], "knob", 16)
	for y in (-0.98, 0.98):
		m.screw("fixed", f.moved(0, 0, 0.05), 0, y, 0.09)


def make_vent(m, name, face, u, v, radius):
	# An air outlet: a ring in the pedestal's foot, a ball in it with a slotted mouth
	f = face.moved(u, v, 0.08)
	m.turned("fixed", f, 0, 0, [(radius * 1.12, -0.05), (radius * 1.12, 0.1), (radius * 1.02, 0.3), (radius * 0.9, 0.32), (radius * 0.86, 0.12)], "black", 32)
	m.joint(name, f.at(0, 0, -0.2), "rotate", f.normal, [[0, -0.8], [1, 0.8]], grip=(f.at(0, 0, 0.35), radius * 0.8), smooth=True, rest=0.5)
	m.turned(name, f, 0, 0, [(radius * 0.86, 0.0), (radius * 0.84, 0.2), (radius * 0.72, 0.36), (radius * 0.6, 0.4)], "knob", 32)
	m.flat(name, f, circle(radius * 0.6, 32), 0.402, "dark")
	m.solid(name, f, rectangle(0.09, radius * 1.18, 0.03), 0.38, 0.52, "knob", 0.02)


def make_crank(m, name, face, u, v):
	# The crank on the console's inboard side: a disc standing on edge, an arm across it and its bright tip
	o = np.array([-v, -u, 0.0]) + Z * 18.0        # placed by (s, y); its height is the hub's
	m.put("fixed", round_(o + Y * 0.5, -Y, [(0, 2.2), (0.35, 2.3), (0.55, 2.2), (0.6, 1.1), (0.8, 1.0)], 40), "black")
	m.joint(name, o, "rotate", -Y, [[0, 0], [1, 2 * np.pi]], grip=(o + [1.1, -1.4, 1.8], 0.42), smooth=True, rest=0.0)
	hub = o - Y * 0.3
	m.put(name, round_(hub, -Y, [(0, 0.42), (0.35, 0.42), (0.45, 0.34)], 18), "steel")
	tip = hub + [1.1, -0.2, 1.85]
	m.put(name, beam(hub - Y * 0.2, tip, Y, [(0, 0.3, 0.6), (1, 0.28, 0.42)], 0.08), "black")
	m.put(name, round_(tip + Y * 0.15, -Y, [(0, 0.2), (0.4, 0.24), (1.0, 0.26), (1.1, 0.2)], 16), "metal")


def hat(m, name, node, face, u, v, radius, tall, ways="cross", finish="knob", ribs=0):
	# A thumb hat on a grip: it tips two ways (its joints name_longitudinal, name_lateral), one way, or is pressed
	f = face.moved(u, v)
	m.turned(node, f, 0, 0, [(radius * 1.35, -0.08), (radius * 1.35, 0.02), (radius * 1.15, 0.05)], "rubber", 20)
	grip = f.at(0, 0, tall), radius * 1.1
	if ways == "cross":
		a, b = f"{name}_longitudinal", f"{name}_lateral"
		m.joint(a, f.middle, "rotate", f.across, [[-1, -0.2], [0, 0], [1, 0.2]], parent=node, momentary=True)
		m.joint(b, f.middle, "rotate", f.up, [[-1, -0.2], [0, 0], [1, 0.2]], parent=a, grip=grip, momentary=True)
		mover = b
	elif ways == "press":
		m.joint(name, f.middle, "slide", f.normal, [[0, 0], [1, -0.06]], parent=node, grip=grip, momentary=True)
		mover = name
	else:
		m.joint(name, f.middle, "rotate", f.across if ways == "along" else f.up, [[-1, -0.22], [0, 0], [1, 0.22]], parent=node, grip=grip, momentary=True)
		mover = name
	m.turned(mover, f, 0, 0, [(radius * 0.6, 0), (radius * 0.6, tall * 0.4), (radius, tall * 0.6), (radius, tall * 0.92), (radius * 0.8, tall), (radius * 0.4, tall * 0.94)], finish, 18)
	for k in range(ribs):
		m.solid(mover, f, rectangle(radius * 1.3, 0.05) + [0, (k - (ribs - 1) / 2) * radius * 0.5], tall * 0.9, tall + 0.04, finish)
	return mover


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
		m.solid_through("fixed", SIDE, np.array(d["outline"]) * [sign, 1], -0.3, -d["deep"], "black")
	for plate in d["plates"].values():
		m.solid("fixed", SIDE, rounded(plate, 0.09), -0.02, 0.08, "black", 0.02)
	for u, v in d["screws"]:
		m.screw("fixed", SIDE.moved(0, 0, 0.08), u, v)
	lay(m, SIDE, d["left"])
	lay(m, SIDE, d["right"])


def middle(m):
	# The pedestal between the knees: the brightness panel hung under the display, the grey case, its panels, and the column to the floor
	d = F["middle"]
	m.solid_through("fixed", MIDDLE, d["bright"], 0.08, -2.4, "black", 0.05)
	m.solid_through("fixed", MIDDLE, rounded(d["case"], 0.12), 0.0, -d["deep"], "grey", 0.08)
	for name in ("lower", "blank"):
		m.solid("fixed", MIDDLE, rounded(d[name], 0.1), -0.02, 0.08, "black", 0.02)
	m.solid("fixed", MIDDLE, rounded(d["vent"], 0.16), -0.02, 0.08, "grey", 0.02)
	for u, v in d["screws"]:
		m.screw("fixed", MIDDLE.moved(0, 0, 0.08 if v > -14 or -0.6 < u < 1.8 else 0.0), u, v, 0.1)
	lay(m, MIDDLE, d["rows"])
	m.put("fixed", box([d["middle"][0] - 0.4, -0.05, 8.5], X, Y, (6.0, 5.0, 14.0), 0.3), "black")


def hood(m):
	# The glare shield: a faceted box ahead, the shell over the display with its rolled rim, its seam, fasteners, slots and the camera's dome
	d = F["hood"]
	clear = d["clear"]

	def drawn(row):        # a section, kept inside the canopy
		s, line = row
		q = np.array(line, float)
		q[:, 1] = np.minimum(q[:, 1], crown(s) - clear)
		q[:, 0] = np.minimum(q[:, 0], np.maximum(reach(s, q[:, 1]) - clear, 0))
		return s, q

	def filled(rows, count):        # sections between sections, straight
		out = []
		for (s0, a), (s1, b) in zip(rows, rows[1:]):
			for t in np.linspace(0, 1, count, endpoint=False):
				out.append(drawn((s0 + (s1 - s0) * t, a + (b - a) * t)))
		return out + [drawn(rows[-1])]

	def grid(rows):
		return np.array([[[s, y, z] for y, z in q] for s, q in rows])

	for key, count in (("box", 5), ("shell", 4)):
		rows = filled([(s, np.array(q, float)) for s, q in d[key]], count)
		g = grid(rows)
		if key == "shell":        # its rear edge falls back as it comes down
			g[-1, :, 0] += at(d["rim"]["sweep"], g[-1, :, 2])
		t = away(triangles(g), [104.0, 0, 22.0])
		both(m, "fixed", t, "hood")
		face = g[0]        # its front end, closed
		fan = np.stack([np.broadcast_to([face[0, 0], 0, face[-1, 2]], face[1:].shape), face[1:], face[:-1]], 1)
		both(m, "fixed", toward(real(fan), [0, 0, 28]), "hood")
		last = g[-1]
	# the rim: rolled under, then in to the display's frame
	e = d["rim"]
	upper = last[:4]
	q = inset(np.concatenate([upper, (upper * [1, -1, 1])[::-1]])[:, 1:], 0)[: len(upper)]
	middle_ = np.array([0, 31.0])
	draw = lambda by: np.stack([upper[:, 1] - np.sign(upper[:, 1]) * np.minimum(by, upper[:, 1]), upper[:, 2] - by * np.array([1, 1, 0.7, 0.0])], 1)
	rows = [upper]
	for angle in np.radians((30, 60, 90)):
		o = draw(e["round"] * (1 - np.cos(angle)))
		rows.append(np.column_stack([upper[:, 0] + e["round"] * np.sin(angle), o]))
	o = draw(e["thick"])
	rows += [np.column_stack([upper[:, 0] + e["round"] * 0.8, o]), np.column_stack([upper[:, 0], draw(e["thick"] + 0.12)])]
	w, h = F["display"]["lit"][0] / 2 + 0.8, F["display"]["lit"][1] / 2 + 0.67
	back = np.array([SCREEN.at(*p, 0.05) for p in ((0, h), (w - 0.7, h), (w, h - 0.8), (w, 0.4))]) * [1, -1, 1]
	rows.append(back)
	g = np.array(rows)
	lip, inside = triangles(g[:5]), triangles(g[4:])
	core, places = (g[0] + g[5]) / 2, np.linspace(0, len(g[0]) - 1, 60)        # the middle of its thickness
	core = np.stack([np.interp(places, np.arange(len(core)), core[:, k]) for k in range(3)], 1)
	both(m, "fixed", away(lip, core[np.linalg.norm(lip.mean(1)[:, None] - core, axis=2).argmin(1)]), "hood")
	both(m, "fixed", toward(inside, [111.0, 0, 33.0]), "black")
	# from the rim's foot down to the panels: the shell's own edge, thick
	low = last[3:]
	skirt = np.stack([low, low + [0.0, -0.45, -0.2]])
	both(m, "fixed", toward(triangles(skirt), [150, 0, 30]), "hood")
	# fasteners along the seam and the rim, two cooling slots on each side of the box, the camera's dome
	shell_ = lambda s, k, t: self_place(d["shell"], s, k, t, drawn)
	for k, t in ((1, 0.5), (2, 0.15), (2, 0.85), (4, 0.5), (5, 0.3)):
		for s in (d["shell"][0][0] + 0.9, d["shell"][-1][0] - 1.0):
			p, n = shell_(s, k, t)
			for sign in (1, -1):
				m.put("fixed", round_(p * [1, sign, 1], n * [1, sign, 1], [(-0.05, 0.15), (0.015, 0.15), (0.03, 0.1)], 10), "screw")
	for t in (0.45, 0.62):
		a, n = self_place(d["box"], d["box"][0][0] + 2.9, 1, t, drawn)
		b, _ = self_place(d["box"], d["box"][0][0] + 10.4, 1, t, drawn)
		for sign in (1, -1):
			m.put("fixed", beam((a + n * 0.0) * [1, sign, 1], (b + n * 0.0) * [1, sign, 1], (n * [1, sign, 1]), [(0, 0.03, 0.16), (1, 0.03, 0.16)], 0.01), "dark")
	c = d["camera"]        # the lens and the tab beside it, on the box's slope
	(s, y, z), r = c["at"], c["radius"]
	rise = np.array([[k[0], k[1][0][1]] for k in d["box"]])
	slope = float(np.polyfit(*rise.T, 1)[0])
	up, ground = unit([-slope, 0, 1.0]), float(at(rise, s))
	m.put("fixed", round_([s, y, ground - 0.1], up, [(0, r * 1.2), (0.12, r * 1.2), (0.16, r * 1.08), (0.45, r * 1.05), (0.75, r * 0.85)], 28), "hood")
	m.put("fixed", round_(np.array([s, y, ground + 0.35]) + [-0.2, 0, 0], unit([-0.75, 0, 0.65]), [(0, r * 0.95), (0.42, r * 0.95), (0.52, r * 0.84)], 28), "hood")
	m.put("fixed", round_(np.array([s, y, ground + 0.35]) + 0.5 * unit([-0.75, 0, 0.65]) + [-0.2, 0, 0], unit([-0.75, 0, 0.65]), [(0, r * 0.8), (0.04, r * 0.74), (0.1, r * 0.5), (0.13, r * 0.2)], 28), "glassy")
	s, y, z = c["tab"]
	ground = float(at(rise, s))
	tab = Face([s, y, ground], RIGHT, unit([0.93, 0, 0.36]))        # a tongue leaning back off the hood, its end round
	line = np.concatenate([[[0.95, -0.3], [0.95, 1.9]], [[0.95 * np.cos(a), 1.9 + 0.95 * np.sin(a)] for a in np.linspace(0, np.pi, 13)[1:-1]], [[-0.95, 1.9], [-0.95, -0.3]]])
	m.solid_through("fixed", tab, line[::-1], 0.0, 0.3, "hood", 0.06)


def self_place(rows, s, k, t, drawn):
	# A place on the hood's facet between points k and k + 1 of its section at a station, and the way out of it
	def point(s, k, t):
		i = int(np.clip(np.searchsorted([r[0] for r in rows], s) - 1, 0, len(rows) - 2))
		u = (s - rows[i][0]) / (rows[i + 1][0] - rows[i][0])
		q = drawn((s, np.array(rows[i][1], float) * (1 - u) + np.array(rows[i + 1][1], float) * u))[1]
		y, z = q[k] * (1 - t) + q[k + 1] * t
		return np.array([s, y, z])
	p = point(s, k, t)
	n = unit(np.cross(point(s + 0.2, k, t) - p, point(s, k, min(t + 0.1, 1)) - point(s, k, t - 0.1)))
	return p, n if n @ (p - [s, 0, 24]) > 0 else -n


# --- beside and below ---------------------------------------------------------------------
def slotted(m, face, outer, slot, high, finish, deep):
	# A plate with a slot through it, dark below
	m.frame("fixed", face, outer, slot, -0.02, high, finish, -deep, 0.02, "dark")
	m.flat("fixed", face, slot, -deep, "dark")


def plated(s0, s1, y0, y1):
	# A console's rectangle by station and buttline, as an outline on its top
	return rectangle(y1 - y0, s1 - s0, 0.12) + [-(y0 + y1) / 2, -(s0 + s1) / 2]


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
			for y in (y0 + 0.02, y1 - 0.02):        # the slot's brush seals
				m.solid("fixed", TOP, plated(s0 + 0.1, s1 - 0.1, y - 0.16 if y < (y0 + y1) / 2 else y, y if y < (y0 + y1) / 2 else y + 0.16), 0.0, 0.12, "rubber", 0.02)
		else:
			m.solid("fixed", TOP, plate, -0.02, 0.08, "grey", 0.02)
			w = turned(c["well"])
			m.solid("fixed", TOP, w, -0.02, 0.05, "black", 0.02)
			m.frame("fixed", TOP, inset(w, 0.45), inset(w, 0.55), 0.0, 0.07, "dark", 0.0)
		m.solid("fixed", TOP, turned(c["aft"]), -0.02, 0.08, "black", 0.02)
		for s, y in c["screws"]:
			m.screw("fixed", TOP.moved(0, 0, 0.08), -y * sign, -s)
		rows = [dict(r, at=[r["at"][0], r["at"][1] * sign, *r["at"][2:]]) for r in c["rows"]]
		lay(m, TOP, [{k: v for k, v in r.items() if k != "flat"} for r in rows], flat=True)
		# an arm's rest along the console's outer edge, quilted black
		y = 19.0 * sign
		loft(m, "fixed", [[[c["aft"][1] + s, y + w * q, d["top"] - 0.1 + h * p] for q, p in ((-1, 0), (-1, 0.7), (-0.8, 1), (0.8, 1), (1, 0.7), (1, 0))] for s, w, h in ((-21.9, 0.9, 1.1), (-21.3, 1.15, 1.5), (-11.5, 1.2, 1.9), (-1.5, 1.15, 1.7), (-0.5, 0.9, 1.2))], "leather")


def throttle(m):
	d = F["throttle"]
	s, y, z = d["front"]
	full = d["stroke"]
	m.joint("throttle", [d["stem"][0], d["stem"][1], z], "slide", -X, [[0, 0], [d["military"], full * 0.68], [1, full]], grip=(np.array([s + 2.4, y + 1.2, z + 0.2]), 1.9), flown=True)
	# the stem up from the slot, then a flat wedge under the palm: its nose at the thumb, its outer side falling away under the fingers
	m.put("throttle", beam([d["stem"][0] + 0.1, d["stem"][1], F["console"]["top"] - 2.0], [s + 3.0, d["stem"][1] - 0.3, z - 0.9], X, [(0, 1.7, 0.6), (0.6, 1.8, 0.62), (1, 2.6, 1.0)], 0.2), "grip")
	rows = []
	for off, inner, outer, low, high, drop in ((0.0, -0.42, 0.42, -0.42, 0.42, 0.0), (0.1, -0.56, 0.58, -0.55, 0.56, 0.02), (0.7, -0.7, 0.9, -0.72, 0.72, 0.08), (1.6, -0.78, 1.7, -0.95, 0.95, 0.3), (2.8, -0.75, 2.5, -1.05, 1.1, 0.55), (4.0, -0.6, 2.8, -1.0, 1.05, 0.75), (5.0, -0.35, 2.6, -0.85, 0.8, 0.8), (5.5, 0.1, 2.0, -0.55, 0.4, 0.7)):
		a, b = y + inner, y + outer
		c, e = z + low, z + high
		cut = min(0.35, (b - a) * 0.28)
		rows.append([[s + off, *p] for p in ((a + cut, e), (b - cut * 1.6, e - drop), (b, e - drop - cut * 1.4), (b - cut * 0.4, c + cut - drop * 0.6), (b - cut * 1.4, c - drop * 0.6), (a + cut, c), (a, c + cut), (a, e - cut))])
	loft(m, "throttle", rows, "grip")
	nose = Face([s, y, z], RIGHT, Z)        # its nose looks forward, but is worked from behind: the thumb's round control on it
	front = Face([s, y, z], Y, Z)
	hat(m, "throttle_cage", "throttle", front, 0, 0.02, 0.3, 0.26, "press", "steel")
	up = Face([s + 1.7, y - 0.02, z + 0.93], RIGHT, unit([-1, 0, 0.12]))
	hat(m, "throttle_designator", "throttle", up, 0, 0, 0.36, 0.5, "cross", "knob")
	hat(m, "throttle_dispense", "throttle", Face([s + 1.0, y - 0.72, z + 0.1], -X, Z), 0, 0, 0.24, 0.3, "across", "knob")
	hat(m, "throttle_communication", "throttle", Face([s + 2.1, y - 0.77, z + 0.05], -X, Z), 0, 0, 0.28, 0.34, "cross", "knob")
	fingers = Face([s + 2.6, y + 2.42, z - 0.2], X, unit([0, -0.35, 1.0]))
	hat(m, "throttle_speedbrake", "throttle", fingers, -0.8, 0, 0.26, 0.26, "along", "knob", 2)
	hat(m, "throttle_elevation", "throttle", fingers, 0.2, 0, 0.26, 0.26, "along", "knob", 2)
	m.put("throttle", beam([s + 3.6, y + 2.5, z - 1.0], [s + 5.3, y + 2.0, z - 0.75], Y, [(0, 0.5, 0.35), (0.5, 0.8, 0.5), (1, 0.5, 0.35)], 0.12), "red")


def stick(m):
	d = F["stick"]
	b, h = np.array([*d["base"], F["console"]["top"]], float), np.array(d["head"], float)
	half = float(np.arcsin(d["travel"] / 2 / np.linalg.norm(h - b)))
	m.joint("stick_pitch", b, "rotate", Y, [[-1, -half], [1, half]], flown=True)
	m.joint("stick_roll", b, "rotate", X, [[-1, -half], [1, half]], parent="stick_pitch", flown=True)
	node = "stick_roll"
	# its foot: a ring on the console, a moulded boot
	m.turned("fixed", Face(b, RIGHT, -X), 0, 0, [(2.35, 0.0), (2.35, 0.16), (2.2, 0.24), (2.05, 0.24)], "steel", 40)
	along = unit(h - b)
	place = lambda t, side=0.0, fore=0.0: b + along * t + RIGHT * side + unit(np.cross(RIGHT, along)) * fore
	ahead = unit(np.cross(RIGHT, along))
	ahead = ahead if ahead[0] < 0 else -ahead
	place = lambda t, side=0.0, fore=0.0: b + along * t + RIGHT * side + ahead * fore

	def ring(t, wide, deep, n=20, fore=0.0, side=0.0, square=2.4):
		a = np.linspace(0, 2 * np.pi, n, endpoint=False)
		c, e = np.cos(a), np.sin(a)
		return [place(t, side + np.sign(x) * abs(x) ** (2 / square) * wide, fore + np.sign(y) * abs(y) ** (2 / square) * deep) for x, y in zip(c, e)]

	flat = [[b[0] + 2.0 * np.sin(a), b[1] - 2.0 * np.cos(a), b[2] + 0.2] for a in np.linspace(0, 2 * np.pi, 20, endpoint=False)]
	loft(m, node, [flat, ring(0.75, 1.7, 1.7), ring(1.0, 1.75, 1.75), ring(1.2, 1.5, 1.5), ring(1.45, 1.55, 1.55), ring(1.65, 1.25, 1.25), ring(1.9, 1.05, 1.05)], "rubber")
	# the grip, held in the fist: waisted, its front ribbed for the fingers, a shelf for the hand's heel
	loft(m, node, [ring(1.6, 1.0, 1.05), ring(2.0, 1.25, 1.35, side=0.12), ring(2.25, 1.3, 1.4, side=0.15), ring(2.6, 0.92, 1.05), ring(3.4, 0.84, 1.0, fore=0.05), ring(4.2, 0.9, 1.08, fore=0.08), ring(5.0, 0.86, 1.02, fore=0.06), ring(5.8, 0.9, 1.0, fore=0.02), ring(6.5, 1.0, 1.0)], "grip")
	# the head: a broad flat face toward the pilot's thumb, a smooth dome ahead of it
	back = unit(-ahead * 0.74 + along * 0.67)
	f = Face(h - back * -0.35, RIGHT, unit(np.cross(back, RIGHT)) * np.sign(np.cross(back, RIGHT) @ along))
	line = rounded([(-1.95, -0.05), (-1.4, 0.85), (-0.3, 1.25), (1.15, 1.2), (1.75, 0.65), (1.6, -0.35), (1.0, -1.35), (0.3, -1.75), (-0.45, -1.6), (-1.35, -0.95)], 0.4, 4)
	rows = []
	for out, share, down in ((0.0, 0.92, 0.0), (-0.08, 0.99, 0.0), (-0.35, 1.0, 0.0), (-1.0, 0.97, 0.02), (-1.6, 0.86, 0.06), (-2.1, 0.66, 0.1), (-2.4, 0.38, 0.14), (-2.48, 0.1, 0.16)):
		rows.append(f.ring(line * share + [0, down], out))
	loft(m, node, rows, "grip")
	m.solid(node, f, inset(line, 0.32), -0.02, 0.05, "knob", 0.03)
	g = f.moved(0, 0, 0.05)
	hat(m, "stick_release", node, g, -1.22, 0.02, 0.24, 0.26, "press", "red")
	hat(m, "stick_trim", node, g, -0.35, 0.68, 0.32, 0.46, "cross", "knob", 3)
	hat(m, "stick_sensor", node, g, 0.85, 0.55, 0.36, 0.4, "cross", "knob")
	hat(m, "stick_weapon", node, g, 0.15, -0.6, 0.38, 0.4, "cross", "knob")
	right = Face(f.at(1.72, 0.2, -0.7), f.normal * -1, f.up)
	right = right if right.normal @ RIGHT > 0 else Face(right.middle, -right.across, right.up)
	hat(m, "stick_event", node, right, 0, 0, 0.2, 0.22, "press", "knob")
	hat(m, "stick_undesignate", node, right, 0.1, -0.85, 0.2, 0.22, "press", "steel")
	# the red trigger under the head's front, and the red paddle below it
	t0 = place(5.6, 0.0, 1.0)
	m.joint("stick_trigger", place(6.0, 0, 0.9), "rotate", RIGHT, [[0, 0], [1, 0.07], [2, 0.14]], parent=node, grip=(place(5.2, 0, 1.5), 0.5), momentary=True)
	m.put("stick_trigger", rings([[place(t, x * 0.34, o + e * 0.13) for x, e in ((-1, -1), (-1, 0.5), (-0.6, 1), (0.6, 1), (1, 0.5), (1, -1))] for t, o in ((6.1, 0.95), (5.8, 1.3), (5.4, 1.42), (5.0, 1.42), (4.7, 1.6), (4.55, 1.75))]), "red")
	m.joint("stick_paddle", place(2.6, 0, 1.2), "rotate", RIGHT, [[0, 0], [1, 0.2]], parent=node, grip=(place(3.6, 0.0, 1.6), 0.5), momentary=True)
	m.put("stick_paddle", rings([[place(t, x * w, o + e * 0.1) for x, e in ((-1, -1), (-1, 0.5), (-0.7, 1), (0.7, 1), (1, 0.5), (1, -1))] for t, o, w in ((2.55, 1.15, 0.4), (2.9, 1.5, 0.5), (3.5, 1.66, 0.55), (4.0, 1.7, 0.45))]), "red")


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
		m.solid(tip, f, rounded(rectangle(4.2, 7.0) + [0, 3.1], 0.5), -0.5, 0.0, "black", 0.08)
		m.solid_through(tip, f, rounded(rectangle(4.2, 7.0) + [0, 3.1], 0.5), -0.5, -0.55, "black")
		for k in range(7):        # its treads
			m.solid(tip, f, rectangle(3.6, 0.32, 0.08) + [0, 0.5 + k * 0.85], 0.0, 0.14, "rubber", 0.04)
		m.solid(tip, f, rounded(rectangle(4.6, 0.5) + [0, -0.55], 0.15), -0.6, 0.5, "steel", 0.08)
		for x in (-2.3, 2.3):        # cheeks that keep the boot on
			m.solid(tip, f, rounded(rectangle(0.22, 4.4) + [x, 1.7], 0.1), -0.55, 0.75, "black", 0.04)
		m.put(node, beam(foot + [-0.8, 0, 0.6], foot + [-4.5, 0, 8.5], Y, [(0, 1.3, 1.0), (1, 1.6, 1.2)], 0.2), "steel")
		m.put(node, tube(foot + [-0.2, -2.0, -0.05], foot + [-0.2, 2.0, -0.05], 0.42, n=14), "steel")
	m.put("fixed", tube([s - 4.6, -8.8, z + 7.2], [s - 4.6, 8.8, z + 7.2], 0.7, n=14), "steel")
	for sign in (1, -1):        # the floor's heel boards and the rails the pedals ride
		m.put("fixed", box([s + 8.0, sign * 5.7, 5.0], X, Y, (15.0, 4.8, 0.5), 0.1), "dark")
		m.put("fixed", box([s + 1.0, sign * 5.7, 5.35], X, Y, (12.0, 0.8, 0.5), 0.1), "black")


# --- the seat, and what closes the cockpit ------------------------------------------------
def seat(m):
	b, d = cockpit.K["seat"], F["seat"]
	slope = b["lean"]
	face = lambda z, ahead=0.0: b["foot"][0] + (z - b["foot"][1]) * slope - ahead
	up = unit([slope, 0, 1.0])
	fs, fz = d["front"]
	m.joint("seat_bucket", [face(14), 0, 14.0], "slide", up, [[-1, -1.5], [1, 1.5]], flown=True, drive="cockpit.seat")
	node = "seat_bucket"
	# the pan: its deep sides, its rolled front, the kit the pilot sits on and its cushion
	for sign in (1, -1):
		side = Face([0, 8.6 * sign, 0], X, Z)
		q = rounded([(fs + 0.4, 9.0), (fs - 0.1, fz - 1.5), (fs + 1.2, fz - 0.3), (fs + 6, fz - 1.6), (face(18, 1.5), 17.6), (face(24, 1.0), 24.0), (face(24, -2.5), 24.0), (face(8, -3.0), 8.0)], 0.6)
		m.solid_through(node, side, q, 0.0 if side.normal[1] * sign > 0 else 0.0, 0.9 * np.sign(side.normal[1] * sign), "black", 0.12)
	m.put(node, rings([[[s_, y, z_] for y in (-8.7, 8.7) for z_ in (zz if y < 0 else zz[::-1])] for s_, zz in ((fs, (9.0, fz - 2.0)), (fs + 0.25, (8.5, fz - 1.2)), (fs + 1.2, (8.0, fz - 0.7)), (fs + 3.0, (7.5, fz - 1.2)), (face(9), (6.5, 9.0)))]), "black")
	cushion, soft = [], ((fs + 0.5, fz - 1.2, 7.4, 0.5), (fs + 1.1, fz - 0.35, 8.1, 1.0), (fs + 3.2, fz - 0.9, 8.3, 1.3), (fs + 8.0, fz - 3.4, 8.3, 1.4), (fs + 13.0, fz - 5.4, 8.2, 1.4), (face(12.0, 0.6), 12.4, 8.0, 1.0))
	for s_, z_, w, puff in soft:
		cushion.append([[s_, y * w, z_ - 0.9 + puff * p] for y, p in ((-1, 0), (-1, 0.62), (-0.93, 0.92), (-0.55, 1.02), (-0.2, 0.86), (0.2, 0.86), (0.55, 1.02), (0.93, 0.92), (1, 0.62), (1, 0))])
	loft(m, node, cushion, "leather")
	# the back: its shell, a quilted pad in panels, the harness over it
	m.put(node, beam([face(9) + 2.6, 0, 9], [face(41) + 2.6, 0, 41], Y, [(0, 18.6, 4.6), (0.5, 19.6, 5.0), (0.85, 19.0, 5.6), (1, 16, 5.6)], 1.0), "black")
	for z0, z1, w in ((11.5, 17.6, 14.2), (17.9, 24.4, 14.8), (24.7, 32.2, 14.6)):
		rows = []
		for t, puff in ((0, 0.25), (0.08, 0.75), (0.5, 1.05), (0.92, 0.75), (1, 0.25)):
			z_ = z0 + (z1 - z0) * t
			rows.append([[face(z_, 0.2 + puff * p), y * w / 2, z_] for y, p in ((-1, -0.6), (-1, 0.3), (-0.9, 0.85), (-0.45, 1), (0.45, 1), (0.9, 0.85), (1, 0.3), (1, -0.6))])
		loft(m, node, rows, "leather")
	strap = lambda places, w=1.75: [m.put(node, beam(a, c, Y, [(-0.02, w, 0.12), (1.02, w, 0.12)], 0.03), "strap") for a, c in zip(places, places[1:])]
	for y in (-3.4, 3.4):        # shoulder straps hung over the pad; lap straps across the cushion's sides
		strap([[face(33.0, 0.3), y * 0.8, 33.0], [face(29, 1.7), y, 29.0], [face(23, 1.9), y * 1.1, 23.0], [face(19, 1.9), y * 1.15, 19.0]])
		m.put(node, box([face(18.6, 2.0), y * 1.15, 18.4], Y, up, (1.9, 1.3, 0.3), 0.08), "steel")
		side = np.sign(y)
		lap = [[s_, side * w, float(np.interp(s_, [r[0] for r in soft], [r[1] - 0.9 + 1.04 * r[3] for r in soft])) + 0.08] for s_, w in ((face(12.5, 1.6), 8.0), (face(12.5, 4.6), 6.6), (face(12.5, 7.6), 4.9))]
		strap(lap, 1.7)
		fall = unit(np.subtract(lap[1], lap[2]))
		m.put(node, box(np.array(lap[2]) + [0, 0, 0.1], fall, unit(np.cross(Z, fall)), (1.7, 1.1, 0.26), 0.07), "steel")
	# the headbox (facts.json cockpit.seat.box): the broad mesh pad, its leather sides, the carbon hood over it and the horns beside
	rows = [[[s_, -w, l], [s_, w, l], [s_, w, t - 1.2], [s_, w - 1.4, t], [s_, 1.4 - w, t], [s_, -w, t - 1.2]] for s_, w, l, t in b["box"]]
	loft(m, node, rows, "leather")
	s0, w0, l0, t0 = b["box"][0]
	s1, w1, l1, t1 = b["box"][1]
	pad = Face([s0 - 0.12, 0, (l0 + t0) / 2], RIGHT, unit([0.1, 0, 1]))
	m.solid(node, pad, rounded([(-w0 * 0.92, -(t0 - l0) / 2 + 0.5), (w0 * 0.92, -(t0 - l0) / 2 + 0.5), (w0 * 0.94, (t0 - l0) / 2 - 1.8), (w0 * 0.68, (t0 - l0) / 2 - 0.4), (-w0 * 0.68, (t0 - l0) / 2 - 0.4), (-w0 * 0.94, (t0 - l0) / 2 - 1.8)], 0.6), -0.3, 0.3, "mesh", 0.18)
	m.put(node, box([sum(b["pad"][:2]) / 2, 0, b["pad"][2] - 1.6], X, Y, (b["pad"][1] - b["pad"][0], 6.0, 3.2), 0.5), "carbon")
	for sign in (1, -1):
		m.put(node, tube([145.3, 8.75 * sign, 44.4], [147.4, 8.9 * sign, 48.6], 0.2, n=12, bevel=0.05), "steel")        # the horns, read off dvids-9735654 and 9744861
		m.put(node, beam([face(4) + 5.5, 9.4 * sign, 4], [face(41) + 5.5, 9.4 * sign, 41], X, [(0, 6, 1.0), (1, 5, 1.0)], 0.2), "black")
		m.put(node, tube([face(12) + 4.0, 10.4 * sign, 12], [face(40) + 4.5, 10.4 * sign, 40], 0.95, n=16, bevel=0.15), "steel")
		m.put(node, tube([face(22) + 4.1, 10.4 * sign, 22], [face(27) + 4.2, 10.4 * sign, 27], 1.3, n=16, bevel=0.15), "black")
	# the ejection handle: a stiff loop of black and yellow cord standing from the pan's front
	ls, lw = d["loop"]
	base = np.array([ls, 0, fz - 0.6])
	m.joint("seat_ejection", base, "slide", Z, [[0, 0], [1, 1.0]], parent=node, grip=(base + [-0.2, 0, 2.2], 1.5), positions=2)
	a = np.linspace(0, np.pi, 25)
	path = np.stack([base[0] - 0.4 * np.sin(a), np.cos(a) * lw * (1 + 0.12 * np.sin(2 * a) * 0), base[2] + 0.2 + np.sin(a) * 2.5], 1)
	for k in range(24):
		q = path[k : k + 2]
		m.put("seat_ejection", tube(q[0], q[1], 0.33, n=10), ("yellow", "black")[k // 2 % 2])
	for sign in (1, -1):
		m.put(node, round_(base + [0, lw * sign, -0.5], Z, [(0, 0.55), (0.7, 0.55), (0.85, 0.42)], 16), "steel")
	# its safety lever and height switch on the pan's right edge, clear of the console beside it
	edge = Face([fs + 4.4, -8.95, fz - 1.17], RIGHT, [-1, 0, 0.27])
	m.solid(node, edge, rounded(rectangle(1.25, 4.7), 0.2), -0.4, 0.5, "black", 0.06)
	pivot = edge.at(0, 0.75, 0.45)
	m.joint("seat_safety", pivot, "rotate", edge.across, [[0, -0.5], [1, 0.5]], parent=node, grip=(edge.at(0, 0.75, 1.2), 0.55), positions=2, rest=1)
	m.put("seat_safety", beam(pivot, edge.at(0, 0.75, 1.6), RIGHT, [(-0.05, 0.4, 0.2), (0.4, 0.45, 0.2), (0.6, 0.75, 0.3), (1, 0.7, 0.26)], 0.06), "yellow")
	m.text("ARMED", edge, 0, 1.95, 0.16, node, out=0.51, group="placard")
	m.text("SAFE", edge, 0, -0.35, 0.16, node, out=0.51, group="placard")
	m.joint("seat_height", edge.at(0, -1.5, 0.5), "rotate", edge.across, [[-1, -0.35], [0, 0], [1, 0.35]], parent=node, grip=(edge.at(0, -1.5, 1.0), 0.35), momentary=True)
	m.turned("seat_height", edge, 0, -1.5, [(0.1, 0.45), (0.09, 0.8), (0.15, 1.15), (0.12, 1.25)], "metal", 12)
	m.text("UP", edge, 0, -0.95, 0.14, node, out=0.51, group="placard")
	m.text("DN", edge, 0, -2.1, 0.14, node, out=0.51, group="placard")
	for sign in (1, -1):        # what the back of the headbox wears: its warning, on either side
		side = Face([149.3, 9.0 * sign, 42.3], unit([1, 0, 1]) * (1 if sign < 0 else -1), [-1, 0, 1])        # leaning forward, as dvids-9735654 shows it
		side = side if side.normal[1] * sign > 0 else Face(side.middle, -side.across, side.up)
		m.solid(node, side, rounded(rectangle(1.9, 5.6), 0.12), -0.05, 0.02, "red")
		m.hazard(node, side, rectangle(0.62, 3.2) + [0.4, -0.2], 0.026, 0.9)
		m.text("DANGER", side, -0.42, -0.1, 0.42, node, turn=-90, group="placard", out=0.03)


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
	for t in (0.18, 0.3, 0.7, 0.82):        # fasteners along the bow's inner face
		k = int(t * len(rows))
		p, n = (rows[k, 4] + rows[k, 5]) / 2, unit(np.array([0, -rows[k, 4, 1], 27 - rows[k, 4, 2]]))
		m.put(node, round_(p, n, [(-0.05, 0.16), (0.02, 0.16), (0.05, 0.1)], 10), "screw")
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
	for k in range(4, len(g) - 2, 5):        # its clips, a row of fasteners
		p = g[k, 2]
		n = unit(np.cross(g[k + 1, 2] - p, g[k, 3] - g[k, 1]))
		n = n if n[1] < 0 else -n
		both(m, node, round_(p, n, [(-0.05, 0.15), (0.02, 0.15), (0.045, 0.1)], 10), "screw")


def shell(m):
	# The sills, the walls under them, the consoles' tops, the floor, the deck behind and the ends: nothing of the airframe's inside is seen past them
	d, c = F["shell"], cockpit.C
	s = np.unique(np.concatenate([np.arange(69.0, 181, 3.0), [90.0, 112.0, 113.0, 146.0]]))
	rows = []
	for k in s:
		z = float(at(c["frame"], min(k, 178)))
		y = float(reach(k, z))
		sill = max(y - float(at(d["sill"], k)), 0.6)
		shelf = min(float(at(d["shelf"], k)), z - 0.6)
		inner = min(sill - 0.1, float(at(d["inner"], k)))
		floor = min(max(float(at(d["floor"], k)), 0), shelf)
		rows.append([[k, float(reach(k, z - 0.12)) - 0.05, z - 0.12], [k, y - 0.15, z - 0.05], [k, max(y - 0.5, 0.7), z + 0.0], [k, sill + 0.25, z - 0.02], [k, sill, z - 0.25], [k, sill, shelf], [k, inner, shelf], [k, inner, floor], [k, 0.0, floor]])
	g = np.array(rows)
	look = np.array([[1, 1, 1.0]])
	for a, b, finish in ((0, 4, "black"), (4, 5, "black"), (5, 6, "grey"), (6, 7, "black"), (7, 8, "dark")):
		t = triangles(g[:, a : b + 1])
		n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		middle_ = t.mean(1)
		way = np.stack([np.zeros(len(t)), -middle_[:, 1] * 0.35 - 0.01, 60 - middle_[:, 2]], 1)
		t = np.where(((n * way).sum(1) < 0)[:, None, None], t[:, ::-1], t)
		under = middle_[:, 0] < F["side"]["middle"][0] + (F["side"]["middle"][1] - 17) * np.tan(np.radians(F["side"]["lean"])) if finish == "grey" else np.zeros(len(t), bool)        # ahead of the side panels, in the dark under the display (dvFms2390272)
		both(m, "fixed", t[~under], finish)
		if under.any():
			both(m, "fixed", t[under], "black")
	for ring, place in ((g[0, 1:], [130, 0, 40.0]), (g[-1, 1:], [100, 0, 40.0])):
		q = np.concatenate([ring, [[ring[0, 0], 0, ring[0, 2]]]])
		f = np.stack([np.broadcast_to([ring[0, 0], 0, ring[0, 2]], q[1:].shape), q[1:], q[:-1]], 1)
		both(m, "fixed", toward(real(f), place), "dark")
	m.put("fixed", cockpit.bulkhead(), "black")
	# behind the seat: the rails' bulkhead, leaning with them, from wall to wall
	b = cockpit.K["seat"]
	face = lambda z: b["foot"][0] + (z - b["foot"][1]) * b["lean"] + 9.0
	z = np.array([4.0, 18.0, 30.0, 34.0])
	line = np.stack([face(z), np.full(4, 0.0), z], 1)
	wide = np.array([12.0, 19.0, 19.5, 19.0])
	g = np.stack([line - Y * wide[:, None], line + Y * wide[:, None]], 1)
	m.put("fixed", toward(triangles(g), [100, 0, 30]), "dark")


def assemble():
	m = Pit()
	for make in (display, sides, middle, hood, consoles, throttle, stick, pedals, seat, canopy, shell):
		m.region = make.__name__
		make(m)
	return m


if __name__ == "__main__":
	m = assemble()
	print(sum(len(t) for some in m.nodes.values() for t, _ in some), "triangles,", len(m.joints), "joints,", len(m.legends), "legends,", len(m.grips), "grips")
	print(sorted(m.joints))
