# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The controls of the F-35's panels that there is one of (interior.json's rows; what repeats is kit.py's): the gear handle, the emergency
# jettison knob, the canopy's latch and crank, the standby display, the pedals' handle, the air outlet. Each on a face of the panel at
# (across, up), inches. numpy only.
import numpy as np

import forms
from forms import oval, piped
from kit import Face, circle, eased_edge, rectangle, rounded
from solids import rings, round_, unit

X, Y, Z = np.eye(3)


def gear(m, name, face, u, v, swing, reach, deep):
	# The gear handle, fitted to three photos at once (dvSim7797785 and dvFms2390272 raised, dvDem5529869 lowered; 0.1 in or so): an arm
	# out of a slot, its pivot `deep` behind the panel, carries a wheel of a grip on edge. A flat is cut across the wheel toward the pilot
	# and holds a D of a lens in a white frame, straight side inboard; its outboard cheek falls away below its middle; a notch is cut in
	# its rim and a bright release lever curls under it. Built raised; it opens lowered
	plate, (down, raised) = face.moved(u, v, 0.08), np.radians(swing)        # how far it leans below and above square to its panel
	half = 0.35        # half the arm's height
	low, high = -deep * np.tan(down) - half / np.cos(down) - 0.06, deep * np.tan(raised) + half / np.cos(raised) + 0.06
	hole = lambda w, e: rounded(np.array([(w, low - e), (w, high + e), (-w, high + e), (-w, low - e)]), min(w, 0.12) * 0.9, 4)
	m.frame("fixed", plate, hole(0.33, 0.14), hole(0.17, 0.0), -0.02, 0.055, "satin", -1.4, 0.02, "dark")
	m.flat("fixed", plate, hole(0.175, 0.0), -1.38, "dark")
	pivot = plate.at(0, 0, -deep)
	out, up = plate.normal * np.cos(raised) + plate.up * np.sin(raised), plate.up * np.cos(raised) - plate.normal * np.sin(raised)
	inboard = 0.3        # the wheel stands this far inboard of the arm's middle
	hub = pivot + out * reach + plate.across * inboard
	place = lambda x, a, b: hub + np.multiply.outer(x, plate.across) + np.multiply.outer(a, out) + np.multiply.outer(b, up)
	m.joint(name, pivot, "rotate", plate.across, [[0, 0], [1, -float(down + raised)]], grip=(hub, 0.9), positions=2, rest=1)
	at_ = np.concatenate([[1.0], np.linspace(reach - 2.2, reach - 0.3, forms.coarser(12, 6))])
	grow = np.clip((at_ - reach + 2.2) / 1.9, 0, 1) ** 2
	arm = [(oval(0.13 + 0.12 * g, 0.33 + 0.13 * g, 4.5, forms.coarser(28, 12)), a, 0.22 * g) for a, g in zip(at_, grow)]
	m.put(name, rings([pivot + out * a + np.multiply.outer(q[:, 0] + k, plate.across) + np.multiply.outer(q[:, 1], up) for q, a, k in arm]), "black")        # it spreads into the wheel
	radius, wide, facing, at, lean = 0.86, 0.48, np.radians(56), 0.65, np.tan(np.radians(12))        # the wheel's, half its width, the way its flat faces, how far from its middle, and how far it turns inboard to the pilot
	notch = np.radians(248)

	def line(x):        # the wheel's outline at a place across it: its round from one end of the flat to the other, the notch let in on the way
		ends = np.arccos(min((at - x * lean) / radius, 0.995))
		turn = np.concatenate([np.linspace(facing + ends, notch - np.radians(6), forms.coarser(30, 11)), notch + np.radians([-4.5, 4.5]), np.linspace(notch + np.radians(6), facing + 2 * np.pi - ends, forms.coarser(28, 10))])
		return np.stack([np.cos(turn), np.sin(turn)], 1) * (radius - 0.12 * (np.abs(turn - notch) < np.radians(5)))[:, None]
	level = np.array([out[2], up[2]])        # the way that is up in the cockpit, in the grip's own
	cheek = lambda q, x: x + np.clip(-0.08 - q @ level, 0, None) * 0.42 * (x < 0) * abs(x) / wide        # the outboard side falls away below
	rows = []
	for x, e in ((-wide, 0.13), (-wide + 0.02, 0.06), (-wide + 0.07, 0.015), (-wide + 0.13, 0.0), (0.0, 0.0), (wide - 0.13, 0.0), (wide - 0.07, 0.015), (wide - 0.02, 0.06), (wide, 0.13)):
		q = line(np.clip(x, 0.13 - wide, wide - 0.13))        # its rolled edges follow the line beside them
		q = q * (1 - e / np.linalg.norm(q, axis=1))[:, None]
		rows.append(place(cheek(q, x), q[:, 0], q[:, 1]))
	m.put(name, rings(rows), "black")
	side = Face(place(-wide, 0.0, 0.0), out, up)
	side = side if side.normal @ plate.across < 0 else Face(side.middle, -out, up)
	q = level * 0.42 - np.array([-level[1], level[0]]) * -0.3
	m.screw(name, Face(place(-wide, q[0], q[1]), side.across, side.up), 0, 0, 0.075, "screw", 0.02)
	# the lens in the flat
	n = out * np.cos(facing) + up * np.sin(facing)
	d = Face(hub + n * at, plate.across - n * lean, up * np.cos(facing) - out * np.sin(facing))
	arc = np.linspace(np.pi / 2, 0, forms.coarser(17, 8))[1:]

	def shape(right, long, wide):        # round from the top of the straight side to its outboard end, and nearly straight back below
		b = np.linspace(-np.pi / 2, 0, 5)
		low = np.stack([right - 0.07 + 0.07 * np.cos(b), -long + 0.07 + 0.07 * np.sin(b)], 1)
		curve = lambda a, p, way: (right - 0.07 - (wide - 0.07) * np.cos(a) ** (2 / p), way * long * np.sin(a) ** (2 / p))
		return np.concatenate([low, low[::-1] * [1, -1], [curve(a, 2.1, 1) for a in arc], [curve(a, 1.45, -1) for a in arc[-2::-1]]])
	outer, inner = shape(0.45, 0.56, 0.9), shape(0.3, 0.475, 0.68)
	m.frame(name, d, outer, inner, -0.12, 0.055, "white", 0.0, 0.025, lip=0.025)
	dome = [d.ring(inner * k, h) for k, h in ((1.0, 0.012), (0.93, 0.045), (0.75, 0.068), (0.45, 0.08), (0.12, 0.083))]
	m.band(name, dome, "lens", d.at(0, 0, -0.3))
	m.flat(name, d, inner, 0.01, "white")
	m.flat(name, d, inner * 0.12, 0.083, "lens")
	middle = (inner.max(0) + inner.min(0)) / 2
	lit = (inner - middle) * 0.94        # the lens's own outline, clear of its white border
	m.lamps[name] = {"at": d.at(*middle, 0.1), "normal": d.normal, "right": d.across, "up": d.up, "size": np.ptp(lit, axis=0), "outline": lit, "colour": "red", "joint": name}
	# the release lever under it: a curled strip from the arm's underside, a lip at its end
	bend = np.radians(np.linspace(199, 250, forms.coarser(18, 8)))
	r = np.interp(bend, np.radians([199, 212, 240, 250]), [0.98, 1.05, 1.07, 1.12])
	half = np.interp(bend, np.radians([199, 210, 250]), [0.12, 0.28, 0.31])
	rows = []
	for a, k, w in zip(bend, r, half):
		c = np.array([np.cos(a), np.sin(a)])
		rows.append(place(np.array([-w + 0.02, w - 0.02, w, w, w - 0.02, -w + 0.02, -w, -w]) - 0.05, *np.array([c * (k + e) for e in (-0.035, -0.035, -0.015, 0.015, 0.035, 0.035, 0.015, -0.015)]).T))
	m.put(name, rings(rows), "steel")


def jettison(m, name, face, u, v, radius, tall, points):
	# The emergency jettison knob: a low white ring, softly scalloped, wider at its foot, a pale label on its striped floor (dvFms2390272,
	# dvDem5529869)
	f = face.moved(u, v, 0.08)
	m.joint(name, f.middle, "rotate", f.normal, [[i, float(np.radians(p))] for i, p in enumerate(points)], grip=(f.at(0, 0, tall * 0.7), radius), positions=len(points), rest=0)
	ribs = 14
	n = ribs * forms.coarser(8, 4)
	a = np.arange(n) * 2 * np.pi / n
	way, hollow = np.stack([np.cos(a), np.sin(a)], 1), np.clip(0.5 - 0.75 * np.cos(a * ribs), 0, 1)
	hole, floor, r, t = radius * 0.6, 0.12, radius, tall
	ring = lambda size, deep, high: f.ring(way * (size - deep * hollow)[:, None], high)
	m.band(name, [ring(r, 0.0, 0.0), ring(r * 1.01, 0.01, 0.04), ring(r, 0.035, 0.1), ring(r * 0.97, 0.05, t * 0.4), ring(r * 0.93, 0.05, t * 0.72), ring(r * 0.88, 0.035, t * 0.9), ring(r * 0.81, 0.015, t * 0.985), ring(r * 0.75, 0.0, t), ring(hole * 1.1, 0.0, t * 0.985), ring(hole * 1.03, 0.0, t * 0.93)], "white", f.at(0, 0, t / 2))
	m.band(name, [ring(hole * 1.03, 0.0, t * 0.93), ring(hole, 0.0, t * 0.82), ring(hole, 0.0, floor)], "white", f.at(0, 0, t * 0.6), True)
	m.hazard(name, f, circle(hole * 1.005, 32), floor, 0.2, -52.0, share=0.6)
	m.solid(name, f, rounded(rectangle(0.4, 0.17) + [0, 0.13], 0.03), floor, floor + 0.025, "white", 0.01)


def plug(m, name, face, u, v, radius):
	# A pale round plug in a cut-out, a bright boss at its middle, two orange wires away behind it (dvFms2390272 alone, so its use is unknown)
	f = face.moved(u, v)
	n = forms.coarser(40, 16)
	m.turned("fixed", f, 0, 0, [(radius * 1.3, -0.02), (radius * 1.3, 0.03), (radius * 1.27, 0.055), (radius * 1.2, 0.06), (radius * 1.17, 0.03), (radius * 1.17, 0.0)], "satin", n)
	m.flat("fixed", f, circle(radius * 1.17, n), 0.012, "dark")
	m.turned("fixed", f, 0, 0, [(radius, 0.0), (radius, 0.24)] + eased_edge(radius, 0.33, 0.07) + [(radius * 0.62, 0.335), (radius * 0.57, 0.3), (radius * 0.55, 0.28), (radius * 0.4, 0.28)], "cream", n)
	m.turned("fixed", f, 0, 0, [(radius * 0.42, 0.2)] + eased_edge(radius * 0.42, 0.48, 0.06) + [(radius * 0.28, 0.485), (radius * 0.25, 0.44), (radius * 0.05, 0.42)], "metal", n)
	for x in (-0.35, 0.05):
		piped(m, "fixed", [f.at(x * radius, -radius * 0.75, 0.3), f.at((x - 0.1) * radius, -radius * 1.15, 0.42), f.at((x - 0.4) * radius, -radius * 1.6, 0.26), f.at((x - 0.9) * radius, -radius * 1.9, -0.25)], 0.05, "orange", 8)


def latch(m, name, face, u, v):
	# The canopy's latch down the panel's inner edge (dvFms2390272): a pale hooked catch under a bright strap, and from under the hook a black
	# lever of two bars side by side, a bright strip between them, down to a red tab at its foot (lmMissionFig16)
	f = face.moved(u, v, 0.08)
	m.solid("fixed", f, rounded(rectangle(0.58, 0.09) + [0.02, 2.02], 0.03), 0.0, 0.42, "metal", 0.025)        # the strap
	m.solid("fixed", f, rounded(rectangle(0.42, 0.42) + [0.05, 1.78], 0.05), 0.0, 0.34, "pale", 0.03)
	hook = rounded(np.array([(1.62, 0.02), (1.62, 0.58), (1.54, 0.7), (1.36, 0.74), (1.24, 0.7), (1.2, 0.56), (0.72, 0.5), (0.72, 0.02)]), 0.06)        # up the panel and out of it
	s = Face(f.at(0, 0), f.up, f.normal)
	sign = float(np.sign(s.normal @ f.across))
	m.solid_through("fixed", s, hook, -0.38 * sign, 0.38 * sign, "pale", 0.035)
	for x in (-0.24, 0.24):        # the lugs it turns between
		m.solid_through("fixed", s, rounded(np.array([(0.78, 0.0), (0.78, 0.62), (0.42, 0.62), (0.3, 0.0)]), 0.12), *sorted(((x - 0.05) * sign, (x + 0.05) * sign)), "steel", 0.015)
	m.joint(name, f.at(0, 0.58, 0.4), "rotate", f.across, [[0, 0], [1, 0.7]], grip=(f.at(0, -0.8, 0.62), 0.7), positions=2, rest=0)
	piped(m, name, [f.at(-0.33, 0.58, 0.4), f.at(0.33, 0.58, 0.4)], 0.07, "metal", 12)
	count = forms.coarser(24, 9)

	def bar(keys, finish):        # a bar down the panel: places [up, middle across, how wide, how far out, how deep]
		k = forms.eased(sorted(keys), np.linspace(keys[-1][0], keys[0][0], count))
		up = np.linspace(keys[-1][0], keys[0][0], count)
		rows = [(b, c, w, out, deep, 0.0) for b, (c, w, out, deep) in zip(up, k)]
		rows = [(rows[0][0] - a, *rows[0][1:5], b) for a, b in ((0.07, 0.09), (0.05, 0.04), (0.02, 0.01))] + rows + [(rows[-1][0] + a, *rows[-1][1:5], b) for a, b in ((0.02, 0.01), (0.05, 0.04), (0.07, 0.09))]        # its ends rounded over
		m.put(name, rings([[f.at(x + c, b, out + y) for x, y in oval(w / 2 - e, deep / 2 - e, 3.6, forms.coarser(24, 12))] for b, c, w, out, deep, e in rows]), finish)
	bar([(0.72, -0.15, 0.24, 0.42, 0.3), (0.4, -0.2, 0.36, 0.5, 0.4), (-0.1, -0.24, 0.46, 0.56, 0.46), (-1.3, -0.23, 0.45, 0.56, 0.46), (-1.95, -0.2, 0.36, 0.5, 0.36)], "satin")
	bar([(0.6, 0.14, 0.24, 0.42, 0.28), (0.2, 0.2, 0.36, 0.5, 0.36), (-1.3, 0.2, 0.36, 0.5, 0.38), (-1.85, 0.18, 0.3, 0.46, 0.3)], "satin")
	m.solid(name, f, rounded(rectangle(0.045, 1.35) + [0.005, -0.62], 0.02), 0.5, 0.735, "metal", 0.01)        # the bright strip between
	m.solid(name, f, rounded([(0.3, -2.2), (0.3, -1.78), (-0.32, -1.78), (-0.32, -2.2)], 0.12), 0.32, 0.66, "red", 0.05)


def standby(m, name, face, u, v, size, screen, lift):
	# The standby display: a box proud of its panel, its screen, two keys under it and a knob at its corner
	f = face.moved(u, v, 0.08)
	top, low = 0.36, -size[1] / 2
	s = f.moved(0, top)
	outer, inner = rectangle(*size, 0.14, 4), rectangle(*screen, 0.1, 4) + [0, top]
	m.frame("fixed", f, outer, inner, -0.02, lift + 0.16, "black", 0.09, 0.04)
	m.flat("fixed", s, rectangle(screen[0] + 0.02, screen[1] + 0.02), 0.1, "screen")
	m.screens[name] = [s.at(x * screen[0] / 2, y * screen[1] / 2, 0.1) for x, y in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
	g = f.moved(0, 0, lift + 0.16)
	for k, x in enumerate((-0.5, 0.36)):
		m.key(f"{name}_button_{k + 1}", g, x, low + 0.42, 0.56, 0.3, proud=0.1, finish="fitting")
	m.knob(f"{name}_knob", g, 1.28, low + 0.42, 0.21, 0.4, flutes=8)
	for x in (-1, 1):
		m.screw("fixed", g, x * (size[0] / 2 - 0.16), size[1] / 2 - 0.16, 0.07)


def pedal(m, name, face, u, v):
	# The pedals' adjustment: a long grey handle down a slotted plate, its name on another above (dvFms2390272); how it moves is a guess
	f = face.moved(u, v)
	m.solid("fixed", f, rounded(rectangle(1.06, 0.5) + [0.02, 1.62], 0.2), 0, 0.05, "black", 0.01)
	m.text("PEDAL ADJ", f, 0.02, 1.62, 0.11, out=0.06)
	m.solid("fixed", f, rounded(rectangle(0.9, 2.7) + [0, -0.12], 0.12), 0, 0.05, "black", 0.012)
	m.flat("fixed", f, rounded(rectangle(0.2, 2.1) + [0, -0.12], 0.09), 0.056, "dark")
	m.joint(name, f.middle, "slide", f.up, [[-1, -0.18], [0, 0], [1, 0.18]], grip=(f.at(0, 0, 0.6), 0.4), positions=None, momentary=True)
	for b in (0.55, -0.75):        # the posts it stands on
		m.turned(name, f, 0, b, [(0.09, -0.1), (0.09, 0.42)], "metal", 12)
	at = np.linspace(-1.2, 1.02, forms.coarser(30, 12))
	k = forms.eased([(-1.2, 0.17, 0.34, 0.1), (-1.08, 0.25, 0.4, 0.19), (-0.6, 0.27, 0.46, 0.22), (0.4, 0.23, 0.5, 0.2), (0.86, 0.18, 0.47, 0.16), (1.02, 0.09, 0.43, 0.07)], at)
	m.put(name, rings([[f.at(x, b, out + y) for x, y in oval(w, deep, 2.8, forms.coarser(26, 12))] for b, (w, out, deep) in zip(at, k)]), "hose")
	for y in (-1.33, 1.09):
		m.screw("fixed", f.moved(0, 0, 0.05), 0.3, y, 0.075)


def vent(m, name, face, u, v, radius):
	# An air outlet: a thick rolled ring in the pedestal's foot, a ball in it with a vane across its mouth
	f = face.moved(u, v, 0.08)
	n, r = forms.coarser(48, 16), radius
	m.turned("fixed", f, 0, 0, [(r * 1.12, -0.05), (r * 1.13, 0.08), (r * 1.11, 0.2), (r * 1.06, 0.29), (r * 0.99, 0.34), (r * 0.93, 0.35), (r * 0.885, 0.33), (r * 0.867, 0.28), (r * 0.862, 0.1)], "satin", n)
	m.joint(name, f.at(0, 0, -0.2), "rotate", f.normal, [[0, -0.8], [1, 0.8]], grip=(f.at(0, 0, 0.35), r * 0.8), smooth=True, rest=0.5)
	m.band(name, [f.ring(circle(k * r, n), o) for k, o in ((0.858, 0.02), (0.858, 0.27), (0.845, 0.315), (0.82, 0.33), (0.79, 0.32), (0.775, 0.29))], "satin", f.at(0, 0, 0.1))
	m.band(name, [f.ring(circle(k * r, n), o) for k, o in ((0.775, 0.29), (0.75, 0.15), (0.68, -0.12))], "dark", f.at(0, 0, 0.2), True)
	m.flat(name, f, circle(0.69 * r, n), -0.12, "dark")
	line = np.array([(-0.045, -0.77), (0.045, -0.77), (0.075, -0.2), (0.07, 0.2), (0.045, 0.77), (-0.045, 0.77), (-0.02, 0.0)]) * [1, r]
	m.solid(name, f.moved(0, 0, 0, -8), rounded(line, 0.03), -0.12, 0.24, "knob", 0.025)


def crank(m, name, face, u, v, height):
	# The crank on the console's inboard side: a rimmed disc on edge, and across it a round black arm that ends in a bright slotted cap
	# (dvDem5993323)
	o = np.array([-v, -u, height])        # its hub, placed by (s, y)
	n = forms.coarser(56, 20)
	m.put("fixed", round_(o + Y * 0.5, -Y, [(0, 2.16), (0.06, 2.24), (0.3, 2.3), (0.44, 2.29), (0.52, 2.23), (0.54, 2.14), (0.5, 2.06), (0.44, 2.0), (0.44, 1.2), (0.5, 1.12), (0.74, 1.08), (0.8, 1.0)], n), "satin")
	arm = unit(np.array([0.5, 0.0, 0.87]))
	m.joint(name, o, "rotate", -Y, [[0, 0], [1, 2 * np.pi]], grip=(o + arm * 2.4 - Y * 0.75, 0.5), smooth=True, rest=0.0)
	hub = o - Y * 0.3
	m.put(name, round_(hub, -Y, [(0, 0.46), (0.3, 0.46), (0.4, 0.44), (0.46, 0.38), (0.48, 0.2)], forms.coarser(28, 12)), "steel")
	foot, tip = hub - Y * 0.32 - arm * 0.3, hub - Y * 0.55 + arm * 2.35
	way = unit(tip - foot)
	long = float(np.linalg.norm(tip - foot))
	m.put(name, round_(foot, way, [(0, 0.18), (0.05, 0.26), (0.5, 0.29), (long - 0.4, 0.255), (long - 0.09, 0.24), (long, 0.23)], forms.coarser(26, 12)), "satin")
	x, y = unit(np.cross(way, X)), unit(np.cross(np.cross(way, X), way))
	flats = rounded(circle(0.29, 8), 0.07, 4)        # the cap, eight flats round it
	m.put(name, rings([foot + way * (long + a) + np.multiply.outer(flats[:, 0] * k, x) + np.multiply.outer(flats[:, 1] * k, y) for a, k in ((-0.06, 0.8), (-0.045, 0.95), (-0.02, 1.0), (0.17, 1.0), (0.21, 0.985), (0.235, 0.94), (0.245, 0.86))]), "metal")
	cap = Face(foot + way * (long + 0.243), x, y)
	cap = cap if cap.normal @ way > 0 else Face(cap.middle, -cap.across, cap.up)
	m.flat(name, cap, rectangle(0.36, 0.05), 0.005, "dark")
