# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-35's throttle and side stick (interior.json `throttle`, `stick`): smooth mouldings with their thumb hats, each hat of the kind the
# photos show. The stick's head and its four hats are read off dvFms2390272 and dvDem5993318, its dome off dvDem5529921; the throttle's
# wedge, its nose button and its thumb hat off dvDem5529921 and dvDem5993323. The controls the hands hide are guessed. numpy only.
import json, os

import numpy as np

import cockpit
from forms import capsule, coarser, eased, joined, moulded, onto, outlined, oval, piped, shared, smooth
from kit import Face, ball, rectangle, rounded
from solids import rings, unit

X, Y, Z = np.eye(3)
RIGHT = -Y
F = json.load(open(os.path.join(cockpit.airframe.HERE, "interior.json")))


def moving(m, name, node, f, ways, grip):
	# The joints a thumb works: it tips two ways (name_longitudinal, name_lateral), one way, or is pressed
	if ways == "cross":
		a, b = f"{name}_longitudinal", f"{name}_lateral"
		m.joint(a, f.middle, "rotate", f.across, [[-1, -0.2], [0, 0], [1, 0.2]], parent=node, momentary=True)
		m.joint(b, f.middle, "rotate", f.up, [[-1, -0.2], [0, 0], [1, 0.2]], parent=a, grip=grip, momentary=True)
		return b
	if ways == "press":
		m.joint(name, f.middle, "slide", f.normal, [[0, 0], [1, -0.06]], parent=node, grip=grip, momentary=True)
	else:
		m.joint(name, f.middle, "rotate", f.across if ways == "along" else f.up, [[-1, -0.22], [0, 0], [1, 0.22]], parent=node, grip=grip, momentary=True)
	return name


def hat(m, name, node, face, u, v, radius, tall, ways="cross", finish="knob", form="castle"):
	# A control under a finger, in its well: a rolled lip round a dark dish. form: castle, a dished cap with four raised pads; ridged, an
	# upright barrel of a pad with fine ribs across it; cone, a wide foot rising to a rounded point (all three dvFms2390272); rocker, a bar
	# with a grip at either end; button, domed; stalk, the castle's cap on a thin post (dvDem5529921, dvDem5993323); dome, a shallow round button
	f = face.moved(u, v)
	r, t = radius, tall
	fine = coarser(36, 12)
	if form == "stalk":        # no well: it stands on its own foot
		m.turned(node, f, 0, 0, [(r * 0.62, -0.1), (r * 0.62, 0.025), (r * 0.58, 0.045), (r * 0.42, 0.05)], "steel", fine)
	elif form == "dome":
		pass        # its cup is built with the face it stands in
	elif form == "button":
		m.turned(node, f, 0, 0, [(r * 1.42, -0.12), (r * 1.42, 0.0), (r * 1.36, 0.045), (r * 1.24, 0.055), (r * 1.15, 0.03), (r * 1.12, -0.02)], finish if finish == "steel" else "rubber", fine)
	elif form != "rocker":
		ring = lambda k, out: f.ring(oval(k * r * (0.86 if form == "ridged" else 1), k * r, 2.0, fine), out)
		m.band(node, [ring(1.46, -0.14), ring(1.46, 0.0), ring(1.42, 0.07), ring(1.35, 0.1), ring(1.27, 0.095), ring(1.21, 0.06)], "grip", f.at(0, 0, -0.1))
		m.band(node, [ring(1.21, 0.06), ring(1.12, 0.02), ring(0.9, 0.01)], "dark", f.at(0, 0, 0.3), True)
		m.flat(node, f, oval(0.92 * r * (0.86 if form == "ridged" else 1), 0.92 * r, 2.0, fine), 0.01, "dark")
	on = moving(m, name, node, f, ways, (f.at(0, 0, t), max(r * 1.1, 0.2)))
	if form == "button":
		m.turned(on, f, 0, 0, [(r, -0.05), (r, t * 0.68), (r * 0.98, t * 0.8), (r * 0.9, t * 0.92), (r * 0.72, t * 0.98), (r * 0.4, t * 1.01), (r * 0.1, t * 1.02)], finish, fine)
	elif form == "dome":
		m.turned(on, f, 0, 0, [(r, -0.04)] + [(r * np.cos(e), t * np.sin(e)) for e in np.linspace(0, np.pi / 2 - 0.04, coarser(12, 6))], finish, fine)
	elif form == "cone":
		m.turned(on, f, 0, 0, [(r * 0.96, 0.02), (r, t * 0.12), (r, t * 0.24), (r * 0.95, t * 0.32), (r * 0.84, t * 0.37), (r * 0.8, t * 0.4), (r * 0.68, t * 0.52), (r * 0.55, t * 0.64), (r * 0.46, t * 0.72), (r * 0.42, t * 0.75)] + ball(r * 0.36, t - r * 0.38, r * 0.38, 7), finish, fine)
	elif form == "rocker":
		m.solid(node, f, rounded(rectangle(r * 2.2, r * 4.2), r * 0.5, 5), -0.5, 0.04, "rubber", 0.03)
		s = Face(f.middle, f.up, f.normal)
		sign = float(np.sign(s.normal @ f.across))
		x = np.linspace(-1, 1, coarser(29, 9))
		rise = t * (0.55 + 0.4 * np.abs(x) ** 2) - 0.02 * (np.cos(x * np.pi * 7) > 0.35) * (np.abs(x) > 0.35)        # hollowed, its ends ribbed
		m.solid_through(on, s, [(-r * 1.8, -0.05), *np.stack([x * r * 1.8, rise], 1), (r * 1.8, -0.05)], -r * 0.85 * sign, r * 0.85 * sign, finish, 0.012)
	elif form == "ridged":
		w, h = r * 0.66, r
		at = np.linspace(-1, 1, 10 * coarser(6, 3) + 1)
		crest = t * (0.8 + 0.2 * (1 - at**2)) - 0.024 * (0.5 - 0.5 * np.cos((at + 1) * 10 * np.pi)) ** 0.7        # ten fine ribs over a rounded top
		half = np.maximum(1 - np.abs(at) ** 5, 0) ** 0.5 * 0.35 + 0.65
		side = np.array([-1, -1, -0.93, -0.72, 0, 0.72, 0.93, 1, 1])
		fall = np.array([1, 0.2, 0.06, 0.01, 0, 0.01, 0.06, 0.2, 1])
		m.put(on, rings([f.at(side * w * k, y * h, np.maximum(c - fall * (c - 0.02), 0.02)) for y, c, k in zip(at, crest, half)]), finish)
	else:
		foot = [(r * 0.36, 0.0), (r * 0.36, t * 0.56), (r * 0.62, t * 0.6), (r * 0.93, t * 0.62)] if form == "stalk" else [(r * 0.62, 0.0), (r * 0.62, t * 0.36), (r * 0.8, t * 0.46), (r * 0.96, t * 0.56)]
		m.turned(on, f, 0, 0, [*foot, (r, t * 0.64), (r, t * 0.8), (r * 0.97, t * 0.87), (r * 0.9, t * 0.9), (r * 0.6, t * 0.86), (r * 0.3, t * 0.8), (r * 0.1, t * 0.78)], finish, fine)
		for k in range(4):        # its pads, high at the rim and falling in to the dish
			side = np.array([(0.985, 0.7), (0.985, 0.93), (0.965, 0.985), (0.92, 1.02), (0.87, 1.025), (0.7, 0.975), (0.55, 0.915), (0.48, 0.88), (0.45, 0.83), (0.45, 0.7)])
			b = np.linspace(-32, 32, coarser(9, 5))
			row = lambda a, low: f.ring(np.outer(side[:, 0], [np.cos(np.radians(a) + np.pi / 2 * k), np.sin(np.radians(a) + np.pi / 2 * k)]) * r, 0) + np.outer(0.7 + (side[:, 1] - 0.7) * low, f.normal) * t
			m.put(on, rings([row(-35.5, 0.55), row(-34.5, 0.86), *(row(a, 1) for a in b), row(34.5, 0.86), row(35.5, 0.55)]), finish)
	return on


def laid(m, node, middle, ways, field, low, high, cell, finish):
	# A moulding given in its own ways, stood in the cockpit
	t = moulded(field, low, high, cell)
	t = t @ np.asarray(ways, float) + middle
	m.put(node, t if np.linalg.det(np.asarray(ways, float)) > 0 else t[:, ::-1], finish)


# --- the throttle ------------------------------------------------------------------------------
def grip(d):
	# The throttle's body as fields of places aft, outboard and up of its button's middle: all of it, and the part under the palm alone
	n1, n2 = unit(np.array(d["button"][1])), unit(np.array(d["slope"][1]))
	o1, o2 = (np.array(d[k][0]) @ n for k, n in (("button", n1), ("slope", n2)))
	head, neck = (smooth(np.array(d[k], float), 90, True) for k in ("head", "neck"))
	plan = rounded(d["palm"]["plan"], 0.55, 8)
	side = np.vstack([smooth(np.array(d["side"][:7], float), 40), d["side"][7:]])        # smooth round its nose, square past the faces that cut it
	line = lambda keys, x: eased(keys, x)[:, 0]

	def palm(p):
		a, b, c = p.T
		f = np.full(len(p), -np.inf)
		for place, way in d["palm"]["faces"]:        # flat faces, as the wedge's are, their edges eased for the hand
			way = unit(np.array(way, float))
			g = p @ way - np.array(place) @ way
			f = g if np.isinf(f).all() else shared(f, g, 0.1)
		return shared(shared(f, outlined(a, b, plan), 0.24), (line(d["palm"]["sole"], b) - c) * 0.88, 0.45)

	def wedge(p):
		a, b, c = p.T
		f = shared(p @ n1 - o1, outlined(a, c, side), 0.06)
		f = shared(f, p @ n2 - o2, 0.05)        # the ridge, as sharp as both photos show it
		f = shared(f, outlined(a, b, head), 0.06 + 0.4 * np.clip((-0.05 - b) / 0.4, 0, 1))        # rounded over toward the thumb
		beneath = shared((c - line(d["under"], a)) / 1.15, -outlined(a, b, neck), 0.25)        # the room the forefinger lies in
		return shared(f, -beneath, 0.07)
	return lambda p: joined(wedge(p), palm(p), 0.4), palm


def throttle(m):
	d = F["throttle"]
	middle = np.array(d["front"], float)
	s, y, z = middle
	full, stem = d["stroke"], d["stem"]
	node = "throttle"
	m.joint(node, [stem[0], stem[1], z], "slide", -X, [[0, 0], [d["military"], full * 0.68], [1, full]], grip=(middle + [1.8, 0.8, -1.9], 1.9), flown=True)
	whole, palm = grip(d)
	laid(m, node, middle, (X, Y, Z), lambda p: shared(whole(p), -1.1 - p[:, 2], 0.01), (-0.6, -1.0, -1.2), (2.7, 0.9, 0.6), 0.04, "grip")        # the wedge finely, the rest coarser, one running on inside the other
	laid(m, node, middle, (X, Y, Z), lambda p: shared(whole(p), p[:, 2] + 0.9, 0.01), (-0.9, -1.6, -4.7), (4.6, 3.3, -0.8), 0.07, "grip")

	low = F["console"]["top"] - 1.8 - z

	def neck(p):        # the stem, up out of the slot in the console into the palm's sole
		a, b, c = p.T
		t = np.clip((c - low - 1.8) / 1.9, 0, 1)
		q = np.stack([a - (stem[0] - s), b - (stem[1] - y) + 0.35 * t**2], 1) / np.stack([0.75 + 0.2 * t**2, 0.32 + 0.25 * t**3], 1)
		return ((np.abs(q) ** 3).sum(1) ** (1 / 3) - 1) * 0.35
	laid(m, node, middle, (X, Y, Z), lambda p: shared(shared(neck(p), p[:, 2] + 3.8, 0.05), low - p[:, 2], 0.05), (1.6, 1.2, low - 0.2), (4.4, 3.2, -3.7), 0.1, "grip")

	lift = d["lift"]
	outline = rounded(lift["plan"], 0.3, 6)
	at, out, half, thin = lift["leg"]

	def red(p):        # the lift under the heel of the hand: a broad plate round the palm's outer edge, its leg down into the slot
		a, b, c = p.T
		plate = shared(shared(palm(p) - 0.11, outlined(a, b, outline), 0.16), lift["low"] - c, 0.16)
		t = np.clip((c + 5.2) / 1.6, 0, 1) ** 2
		leg = shared(shared(np.abs(a - at - 0.32 * t) - half, np.abs(b - out - 0.3 * t) - thin, 0.08), shared(c + 3.6, low - c, 0.05), 0.05)
		return joined(plate, leg, 0.3)
	laid(m, node, middle, (X, Y, Z), red, (0.8, 1.6, low - 0.15), (4.3, 3.4, -2.2), 0.05, "red")

	n = unit(np.array(d["button"][1], float))
	up = unit(np.array(d["slope"][0], float))
	face = Face(middle, unit(np.cross(up, n)), unit(np.cross(n, np.cross(up, n))))        # its button's
	face = face if face.normal @ n > 0 else Face(face.middle, -face.across, face.up)
	m.turned(node, face, 0, 0, [(0.33, -0.05), (0.33, 0.02), (0.322, 0.04), (0.305, 0.048), (0.262, 0.05), (0.247, 0.04), (0.24, 0.01), (0.232, -0.04)], "black", 44)
	m.flat(node, face, oval(0.236, 0.236, 2.0, 44), 0.004, "dark")
	hat(m, "throttle_cage", node, face, 0, 0, 0.19, 0.12, "press", "screw", "dome")

	def on(start, way, up):        # a face on the grip where a line meets it
		p, n = onto(whole, start, way)
		across = unit(np.cross(n, unit(up)))
		f = Face(middle + p, across, unit(np.cross(across, n)))
		return f if f.normal @ n > 0 else Face(f.middle, -across, f.up)
	hat(m, "throttle_designator", node, on((1.7, -1.17, 0.68), (-0.58, 0.52, -0.64), -X), 0, 0, 0.3, 0.5, "cross", "knob", "stalk")
	hat(m, "throttle_dispense", node, on((0.62, -3, -0.55), (0, 1, 0), Z), 0, 0, 0.2, 0.24, "across", "knob", "ridged")
	hat(m, "throttle_communication", node, on((1.55, -3, -0.95), (0, 1, 0), Z), 0, 0, 0.22, 0.26, "cross", "knob", "castle")
	hat(m, "throttle_speedbrake", node, on((1.3, -3, -1.8), (0, 1, 0), Z), 0, 0, 0.17, 0.2, "along", "knob", "rocker")        # (guessed: under the thumb, as the F/A-18C's, and where the pilot sees it)
	hat(m, "throttle_elevation", node, on((0.35, 1.95, 0), (0, 0, -1), Y), 0, 0, 0.2, 0.3, "along", "knob", "stalk")
	for a, c in ((0.55, -2.35), (2.1, -2.35), (3.0, -2.45)):        # the screws that close its halves
		m.screw(node, on((a, -3, c), (0, 1, 0), Z), 0, 0, 0.11, "screw")


# --- the stick ---------------------------------------------------------------------------------
def stick(m):
	d = F["stick"]
	b, h = np.array([*d["base"], F["console"]["top"]], float), np.array(d["head"], float)
	half = float(np.arcsin(d["travel"] / 2 / np.linalg.norm(h - b)))
	m.joint("stick_pitch", b, "rotate", Y, [[-1, -half], [1, half]], flown=True)
	m.joint("stick_roll", b, "rotate", X, [[-1, -half], [1, half]], parent="stick_pitch", flown=True)
	node = "stick_roll"
	along = unit(h - b)
	ahead = unit(np.cross(RIGHT, along))
	ahead = ahead if ahead[0] < 0 else -ahead
	side_ = np.cross(ahead, along)
	ways = np.array([side_ * np.sign(side_ @ RIGHT), ahead, along])
	place = lambda t, side=0.0, fore=0.0: b + np.array([side, fore, t]) @ ways
	foot = Face(b, RIGHT, -X)
	m.turned("fixed", foot, 0, 0, [(2.5, 0.0), (2.5, 0.12), (2.38, 0.2), (2.12, 0.2), (2.02, 0.1)], "steel", 56)
	for k in range(8):
		a = np.pi / 4 * k + 0.2
		m.screw("fixed", foot.moved(0, 0, 0.2), 2.25 * np.cos(a), 2.25 * np.sin(a), 0.11, "steel")
	# the boot: a rubber bellows from the ring to the grip's foot
	keys = [(0.05, 2.05), (0.22, 1.98), (0.34, 1.74), (0.46, 1.86), (0.6, 1.78), (0.72, 1.5), (0.84, 1.6), (0.98, 1.52), (1.1, 1.26), (1.22, 1.34), (1.36, 1.26), (1.5, 1.05), (1.9, 1.0)]
	turn = np.linspace(0, 2 * np.pi, 48, endpoint=False)
	rows = []
	for t, r in zip(np.linspace(0.05, 1.9, 38), eased(keys, np.linspace(0.05, 1.9, 38))[:, 0]):
		stand = place(t)
		w = np.clip(t / 0.8, 0, 1)        # it starts square to the console and ends square to the grip
		level = np.array([b[0], b[1], b[2] + t])
		c = level * (1 - w) + stand * w
		u, v = unit(RIGHT * (1 - w) + ways[0] * w), unit(-X * (1 - w) + ahead * w)
		rows.append(c + r * (np.cos(turn)[:, None] * u + np.sin(turn)[:, None] * v))
	m.put(node, rings(rows), "rubber")

	back = unit(-ahead * 0.74 + along * 0.67)        # the head's face looks up at the pilot
	up = unit(along - (along @ back) * back)
	face = Face(h + back * 0.35, RIGHT, up)
	mid, inn = np.array([(face.middle - b) @ w for w in ways]), np.array([[q @ w for w in ways] for q in (face.across, face.up, face.normal)])
	line = smooth(np.array(d["face"], float), 72, True)
	spots = {k: np.array(v, float) for k, v in d["hats"].items()}

	def body(p):        # right, ahead and along from its foot
		a, f, t = p.T
		w, deep, fore = eased(d["grip"], t).T
		dent = 0.055 * np.cos((t - 2.95) / 0.86 * 2 * np.pi) * np.clip((t - 2.6) / 0.3, 0, 1) * np.clip((6.0 - t) / 0.5, 0, 1) * np.clip((f - fore) / deep, 0, 1)
		q = np.stack([a / w, (f - fore) / (deep + dent)], 1)
		grip = ((np.abs(q) ** 2.5).sum(1) ** 0.4 - 1) * np.minimum(w, deep)
		grip = shared(shared(grip, t - 7.4, 0.3), 1.55 - t, 0.06)
		e = (p - mid) @ inn.T        # across, up and out of the face
		deep_ = np.clip((-e[:, 2] - 0.35) / 2.0, 0, 0.995)
		shrink = 1.5 * (1 - np.sqrt(1 - deep_**2)) + np.maximum(-e[:, 2] - 2.34, 0) * 3
		lean = np.clip(-e[:, 2], 0, 2.4)
		head = shared(outlined(e[:, 0], e[:, 1] - 0.05 * lean, line) + shrink, e[:, 2], 0.24)
		spine = capsule(e, (0.0, -0.7, -0.45), (0.0, -2.5, -1.35), 0.45, 0.8)        # the ridge from the lowest hat down into the grip
		return joined(joined(head, spine, 0.35), grip, 0.7)
	laid(m, node, b, ways, body, (-2.6, -2.9, 1.4), (2.7, 4.3, 9.4), 0.095, "grip")
	def seat(name):        # on the head as it stands there, square to it
		p, n = onto(body, mid + np.array([*spots[name], 0.8]) @ inn, -inn[2])
		n = n @ ways
		across = unit(face.across - n * (face.across @ n))
		up = np.cross(n, across)
		return Face(b + p @ ways + n * 0.02, across, up * np.sign(up @ face.up))
	hat(m, "stick_release", node, seat("release"), 0, 0, 0.23, 0.24, "press", "red", "button")
	hat(m, "stick_trim", node, seat("trim"), 0, 0, 0.32, 0.42, "cross", "knob", "ridged")
	hat(m, "stick_sensor", node, seat("sensor"), 0, 0, 0.38, 0.52, "cross", "knob", "cone")
	hat(m, "stick_weapon", node, seat("weapon"), 0, 0, 0.34, 0.4, "cross", "knob", "castle")
	for name, up_, low, finish, r in (("stick_event", 0.3, -0.7, "knob", 0.2), ("stick_undesignate", -0.35, -1.05, "steel", 0.18)):        # on the head's right cheek
		q = mid + np.array([3.4, up_, low]) @ inn
		p, n = onto(body, q, -inn[0])
		n = n @ ways
		across = unit(np.cross(n, face.up))
		f = Face(b + p @ ways, across, unit(np.cross(across, n)))
		hat(m, name, node, f if f.normal @ n > 0 else Face(f.middle, -across, f.up), 0, 0, r, 0.22, "press", finish, "button")
	# the seam between the button's side of the head and the hats' (dvFms2390272), a dark line let into the face
	seam = []
	for a_, b_ in smooth(np.array(d["seam"], float), coarser(30, 10)):
		p, _ = onto(body, mid + np.array([a_, b_, 0.8]) @ inn, -inn[2])
		seam.append(b + p @ ways)
	piped(m, node, np.array(seam), 0.022, "dark", 6, len(seam))
	# the red trigger under the head's front, and the red paddle below it
	m.joint("stick_trigger", place(6.0, 0, 0.9), "rotate", RIGHT, [[0, 0], [1, 0.07], [2, 0.14]], parent=node, grip=(place(5.2, 0, 1.6), 0.5), momentary=True)
	path = smooth([(6.15, 0.9), (5.8, 1.42), (5.35, 1.6), (4.95, 1.62), (4.6, 1.8), (4.42, 2.0)], coarser(30, 12))
	section = oval(1.0, 1.0, 3.0, coarser(32, 12))
	wide = np.interp(np.linspace(0, 1, len(path)), (0, 0.06, 0.14, 0.8, 0.92, 1), (0.13, 0.26, 0.33, 0.3, 0.24, 0.12))
	way = np.gradient(path, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	thin = lambda path: 0.35 + 0.65 * np.clip(np.minimum(np.arange(len(path)), np.arange(len(path))[::-1]) / 2.5, 0, 1) ** 0.5        # its ends thinned to a rounded edge
	m.put("stick_trigger", rings([[place(t - w[1] * e * 0.13, x * k, o + w[0] * e * 0.13) for x, e in section * [1, h]] for (t, o), w, k, h in zip(path, way, wide, thin(path))]), "red")
	m.joint("stick_paddle", place(2.6, 0, 1.2), "rotate", RIGHT, [[0, 0], [1, 0.2]], parent=node, grip=(place(3.6, 0.0, 1.8), 0.5), momentary=True)
	path = smooth([(2.45, 1.05), (2.7, 1.5), (3.15, 1.78), (3.7, 1.86), (4.15, 1.78)], coarser(28, 12))
	way = np.gradient(path, axis=0)
	way /= np.linalg.norm(way, axis=1)[:, None]
	wide = np.interp(np.linspace(0, 1, len(path)), (0, 0.06, 0.3, 0.85, 0.95, 1), (0.26, 0.4, 0.55, 0.58, 0.45, 0.28))
	m.put("stick_paddle", rings([[place(t - w[1] * e * 0.1, x * k, o + w[0] * e * 0.1) for x, e in section * [1, h]] for (t, o), w, k, h in zip(path, way, wide, thin(path))]), "red")
