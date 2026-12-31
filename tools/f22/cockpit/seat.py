# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The in-service jet's ACES II from the pilot's own place: the headbox from three photos (facts.json layout.headbox), and from
# one of a seat out of the jet (layout.seat, dvids8630196) the one ejection handle between the thighs, the pan's front, the
# side plates, the fleece cushions and the shoulder straps. The museum's development jet, whose seat has a handle at each
# side, gives the orange-edged release alone. place.py sets it; what lies behind the pan's front is guessed, with the lap belts.
# Inches in, millimetres out. numpy only.
import numpy as np

from cockpit import chart
from cockpit import kit
from cockpit import place
from cockpit.forms import SIDES, Frame, across, smooth, strap, unit
from cockpit.hands import toward

I = kit.I
TRAVEL = 2.5      # the seat's motor, inches up and down
HALF, FRONT = 6.4, 2.0      # the back's half width, and its front
SEAT, LEAN, seated = place.SEAT, place.LEAN, place.seated


def solid(m, node, name, rings, finish, smooth=False):
	rings = np.asarray(rings, float)
	m.loft(node, name, rings, finish, closed=True, smooth=smooth)
	for k, other, tag in ((0, 1, "a"), (-1, -2, "b")):
		m.cap(node, f"{name}.{tag}", rings[k], finish, rings[other].mean(0) + (rings[other].mean(0) - rings[k].mean(0)))


def block(m, node, name, a, y, u, finish, bevel=0.15, copy=0):
	m.box(node, name, seated(sum(a) / 2, sum(y) / 2, sum(u) / 2), ((a[1] - a[0]) / 2, (y[1] - y[0]) / 2, (u[1] - u[0]) / 2), finish, axes=place.AXES, bevel=bevel, copy=copy)


def band(q, node, name, line, width, thick, finish):
	# Webbing lying across a side: a line of (aft, out, up), its width along the seat, its thickness off what it lies on
	p = np.asarray(line, float)
	run = np.gradient(p[:, 1:], axis=0)
	off = np.column_stack([-run[:, 1], run[:, 0]]) / np.linalg.norm(run, axis=1, keepdims=True) * thick
	solid(q, node, name, [[seated(a + e * width / 2, y + k * n[0], u + k * n[1]) for e, k in ((-1, 0), (1, 0), (1, 1), (-1, 1))] for (a, y, u), n in zip(p, off)], finish)


def head(q, node):
	# The headbox as dvids4414297, dvids7092310 and dvids8603289 show it, solved together (facts.json layout.headbox): a black
	# shell with a wavy top and two wedges the helmet lies between, the parachute's container and its cloth top, a riveted
	# box on a neck behind, and a side each an airspeed tube on a sprung arm and a pouch
	m = q.model
	mirrored = lambda half: np.array([*half, *[(-y, u) for y, u in half[::-1] if y]])
	outer = mirrored([(0, 38.35), (1.3, 38.1), (2.3, 37.6), (2.9, 37.65), (3.5, 38.1), (4.1, 38.1), (4.3, 37.75), (4.55, 28.0), (4.6, 26.2), (4.4, 25.9), (0, 25.9)][::-1])
	hollow = mirrored([(0, 37.55), (1.2, 37.4), (2.6, 36.85), (3.75, 36.3), (3.95, 28.2), (3.6, 27.6), (0, 27.6)][::-1])
	middle = np.array([0, 32.0])
	rim, lining = kit.star(outer - middle, hollow - middle)
	ring = lambda o, k, v: [seated(v, y, u) for y, u in o * k + middle]
	shell = [ring(rim, 1, 3.45), ring(rim, 1, 2.1), ring(rim, 0.985, 2.0), ring(lining, 1, 2.0), ring(lining, 0.985, 2.75)]
	q.loft(node, "seat.head", shell, "black", closed=True, smooth=False)
	q.cap(node, "seat.head.back", shell[0], "black", seated(0, 0, 32.0))
	q.cap(node, "seat.head.floor", shell[-1], "black", seated(6.0, 0, 32.0))      # sunk behind the rim, it looks forward
	for k, (y, u) in enumerate(((0, 37.95), (3.85, 37.6), (-3.85, 37.6), (4.2, 27.9), (-4.2, 27.9), (4.2, 27.05), (-4.2, 27.05))):
		q.tube(node, f"seat.head.screw.{k}", [seated(2.05, y, u), seated(1.93, y, u)], 0.17, "steel", columns=10)
	# the raised pad between them (dvids8630196): square below, its top drawn in and laid back
	outer = [(1.52, 26.7), (1.52, 34.9), (0.45, 36.6)]
	pad = lambda k, v, back: [seated(v + (back if u > 36 else 0), y * k, u if u < 27 or k == 1 else u - 0.08) for y, u in [*outer, *[(-y, u) for y, u in outer[::-1]]]]
	rows = [pad(1, 2.8, 0), pad(1, 1.72, 1.0), pad(0.96, 1.64, 1.0)]
	q.loft(node, "seat.head.pad", rows, "black", closed=True, smooth=False)
	face = lambda *k: np.array([rows[-1][i] for i in k])
	q.cap(node, "seat.head.pad.face", face(0, 1, 4, 5), "black", seated(4.0, 0, 31.0))
	q.cap(node, "seat.head.pad.brow", face(1, 2, 3, 4), "black", seated(4.0, 0, 33.0))
	for side, word in SIDES:
		y = lambda a, b: tuple(sorted((side * a, side * b)))
		block(q, node, f"seat.bracket.{word}", (1.5, 1.9), y(3.75, 4.6), (23.3, 26.6), "black", 0.08)      # the strap it stands on, down behind the back's cushion
		for k, u in enumerate((26.15, 25.25, 24.4)):
			q.tube(node, f"seat.bracket.bolt.{word}.{k}", [seated(1.55, side * 4.18, u), seated(1.4, side * 4.18, u)], 0.17, "steel", columns=10)
		wedge = np.array([(2.8, 1.5), (2.2, 1.5), (0.45, 3.6), (0.4, 3.85), (0.75, 4.1), (2.05, 4.15), (2.8, 3.8)])
		core = wedge.mean(0)
		slice_ = lambda k, low, high: [seated(core[0] + (a - core[0]) * k, side * (core[1] + (o - core[1]) * k), low + (high - low) * (o - 1.5) / 2.65) for a, o in wedge]
		solid(q, node, f"seat.wedge.{word}", [slice_(0.94, 27.55, 28.2), slice_(1, 27.7, 28.35), slice_(1, 35.75, 35.5), slice_(0.94, 35.9, 35.65)], "black")
		# the airspeed tube: an arm off the shell's shoulder, a spring along it, the tube down to its tee, the latch beside it
		q.tube(node, f"seat.arm.root.{word}", [seated(2.6, side * 4.2, 37.6), seated(2.8, side * 5.6, 37.5)], 0.32, "black", columns=14)
		coils = np.linspace(3.3, 5.9, 27)
		q.tube(node, f"seat.spring.{word}", [seated(v, side * 5.25, 37.55 - 0.07 * (v - 3.0)) for v in coils], [0.3 + 0.05 * (k % 2) for k in range(len(coils))], "black", columns=14)
		q.tube(node, f"seat.spring.cap.{word}", [seated(2.75, side * 5.25, 37.57), seated(3.35, side * 5.25, 37.53)], 0.36, "black", columns=14)
		q.tube(node, f"seat.pitot.{word}", [seated(3.6, side * 5.25, 37.4), seated(3.5, side * 5.3, 36.8), seated(3.4, side * 5.95, 31.2)], [0.24, 0.2, 0.2], "black", columns=12)
		q.tube(node, f"seat.pitot.tee.{word}", [seated(2.6, side * 5.8, 31.25), seated(4.0, side * 6.2, 31.0)], 0.36, "black", columns=18)
		q.tube(node, f"seat.pitot.mouth.{word}", [seated(2.62, side * 5.806, 31.246), seated(2.58, side * 5.794, 31.254)], 0.27, "dark", columns=18)
		q.tube(node, f"seat.latch.pivot.{word}", [seated(4.1, side * 4.0, 35.9), seated(4.1, side * 5.05, 35.9)], 0.2, "steel_dark", columns=10)
		solid(q, node, f"seat.latch.{word}", [[seated(a, side * o, u) for a, u in ((3.75, 36.6), (4.45, 36.4), (4.75, 34.4), (4.35, 33.6), (3.8, 34.2))] for o in (4.7, 4.9)], "black")
		q.tube(node, f"seat.latch.bolt.{word}", [seated(4.4, side * 4.85, 34.9), seated(4.4, side * 5.0, 34.9)], 0.17, "bronze", columns=10)
		band(q, node, f"seat.tab.{word}", [(6.3, side * v, u) for v, u in ((2.7, 39.6), (3.5, 39.1), (4.15, 38.2), (4.42, 37.0), (4.42, 34.3))], 1.0, side * 0.1, "webbing")
		for k, (v, u) in enumerate(((3.9, 29.4), (5.4, 31.0), (5.4, 36.4), (7.0, 36.4), (8.6, 36.4), (8.6, 33.6), (8.6, 31.0), (7.0, 31.0))):
			q.tube(node, f"seat.chute.rivet.{word}.{k}", [seated(v, side * 4.1, u), seated(v, side * 4.25, u)], 0.13, "steel_dark", columns=8)
		# the pouch beside it: cloth, a flap forward, the strap down it, its paper label to starboard and its lettering to port
		pouch = np.array([(0.25, 24.9), (0.15, 28.6), (0.9, 29.3), (4.8, 30.0), (9.6, 30.2), (9.75, 29.6), (9.4, 24.9)])
		solid(q, node, f"seat.pouch.{word}", [[seated(a, side * o, u) for a, u in (pouch - pouch.mean(0)) * k + pouch.mean(0)] for o, k in ((4.7, 0.97), (4.95, 1), (7.3, 1), (7.55, 0.97))], "pack")
		flap = np.array([(0.1, 26.2), (0.1, 28.7), (0.8, 29.5), (3.7, 29.9), (3.9, 29.4), (3.5, 26.6)])
		solid(q, node, f"seat.flap.{word}", [[seated(a, side * o, u) for a, u in (flap - flap.mean(0)) * k + flap.mean(0)] for o, k in ((7.4, 1), (7.8, 1), (7.92, 0.94))], "pad")
		solid(q, node, f"seat.pouch.strap.{word}", [[seated(a, side * o, u) for a, u in ((3.7, 30.5), (4.5, 30.7), (4.9, 30.2), (4.4, 26.6), (3.5, 26.4))] for o in (7.9, 8.05)], "black")
		q.tube(node, f"seat.pouch.bolt.{word}", [seated(4.2, side * 8.0, 30.3), seated(4.2, side * 8.2, 30.3)], [0.22, 0.16], "steel", columns=12)
		face = toward(seated(7.0, side * 7.56, 28.75) * I, (1, 0, 0), (0, 0, 1), (0, side, 0))
		if side > 0:
			m.solid(node, "seat.pouch.label", face, kit.rectangle(3.7 * I, 1.95 * I, 2), -0.3, 0.3, "card")
			for k, words in enumerate(("PARACHUTE ASSY-AIRCREW RECOVERY", "EJECTION SEAT", "PART NO", "CONTRACT NO", "SERIAL NO", "DATE PLACED IN SERVICE")):
				m.painted(words, face, (len(words) - 31) * 1.35, (0.76 - 0.3 * k) * I, 2.7, node, "ink", out=0.4)
			solid(q, node, "seat.lanyard", [[seated(v + d, o, u) for v, o in ((0.0, 6.3), (0.0, 7.9), (0.12, 7.9), (0.12, 6.3))] for d, u in ((0.5, 27.6), (0.05, 27.1), (0.0, 26.3), (0.0, 22.0), (0.1, 18.5))], "webbing")
		else:
			for k, words in enumerate(("CHUTE PACKING", "INSPECTION DATA")):
				m.painted(words, face, 0, (0.2 - 0.4 * k) * I, 5.2, node, "white", out=0.15)
		block(q, node, f"seat.beam.{word}", (FRONT + 0.3, FRONT + 1.5), y(6.2, 6.95), (4.0, 24.5), "seat", 0.12)
		block(q, node, f"seat.side.{word}", (FRONT + 0.5, 10.6), y(6.5, 7.5), (18.4, 24.6), "black", 0.2)
		block(q, node, f"seat.case.{word}", (FRONT + 1.4, 9.8), y(6.8, 8.3), (11.6, 17.8), "seat", 0.2)
		card = toward(seated(5.85, side * 7.52, 23.5) * I, unit((0.99, 0, -0.33)), (0, 0, 1), (0, side, 0))      # the maker's label under it
		m.solid(node, f"seat.placard.{word}", card, kit.rectangle(2.3 * I, 1.15 * I), -1.0, 0.3, "card")
		m.flat(node, f"seat.placard.stripe.{word}", card, kit.rectangle(2.3 * I, 0.36 * I) + [0, 0.395 * I], 0.45, "orange")
		m.painted("ACES II", card, 0, -0.2 * I, 0.34 * I, node, "ink", out=0.45)
		solid(q, node, f"seat.pouch.edge.{word}", [[seated(a, side * o, u) for a, u in ((9.2, 29.6), (9.38, 29.6), (9.12, 25.2), (8.94, 25.2))] for o in (7.5, 7.57)], "card")
		block(q, node, f"seat.frame.{word}", (1.7, 5.6), y(7.5, 8.3), (-3.0, 22.6), "seat", 0.15)
	# the parachute's container, its cloth top, and the neck to the box behind
	block(q, node, "seat.chute", (3.3, 9.2), (-4.15, 4.15), (25.0, 37.2), "black", 0.3)
	rows = []
	for v, wide, crown in ((2.6, 4.1, 38.2), (3.0, 4.3, 39.0), (3.8, 4.4, 39.6), (5.0, 4.35, 39.9), (6.6, 4.2, 39.8), (7.8, 4.0, 39.3), (8.7, 3.8, 38.5), (9.25, 3.6, 37.5)):
		a = np.radians(np.linspace(-90, 90, 17))
		cloth = [(wide * np.sign(np.sin(t)) * abs(np.sin(t)) ** 0.75, 36.9 + (crown - 36.9) * np.cos(t) ** 0.7) for t in a]
		rows.append([seated(v, o, u) for o, u in [(-wide * 0.98, 36.5), *cloth, (wide * 0.98, 36.5)]])
	solid(q, node, "seat.pack", rows, "pack", smooth=True)
	block(q, node, "seat.neck", (9.0, 14.9), (-2.4, 2.4), (30.0, 38.4), "black", 0.3)
	for side in (-1, 1):
		q.tube(node, f"seat.neck.stud.{side}", [seated(10.4, side * 1.05, 38.3), seated(10.4, side * 1.05, 39.0), seated(10.4, side * 1.05, 39.05), seated(10.4, side * 1.05, 39.3)], [0.16, 0.16, 0.3, 0.3], "steel", columns=10)
	q.tube(node, "seat.neck.bar", [seated(11.4, -2.6, 39.6), seated(11.4, 2.6, 39.6)], 0.14, "steel_dark", columns=10)
	corner = lambda fore, aft, half, u: [seated(a, o, u) for o, a in kit.rounded(np.array([(half, fore), (half, aft), (-half, aft), (-half, fore)]), 0.45)]
	solid(q, node, "seat.box", [corner(14.7, 17.1, 3.45, 33.8), corner(12.45, 16.3, 3.2, 38.95), corner(12.35, 16.4, 3.28, 39.0), corner(12.1, 16.2, 3.2, 39.9), corner(12.2, 16.05, 3.05, 40.3), corner(12.5, 15.75, 2.75, 40.5)], "black")
	for side, word in SIDES:
		for k, v in enumerate((12.9, 13.7, 14.5, 15.3, 16.0)):      # rivets along the cap, and down the side's edges
			q.tube(node, f"seat.box.rivet.{word}.{k}", [seated(v, side * 3.1, 39.5), seated(v, side * 3.34, 39.5)], 0.11, "steel_dark", columns=8)
		for k, u in enumerate((38.0, 36.6, 35.2, 34.3)):
			fore, half = np.interp(u, (33.8, 38.95), (14.7, 12.45)), np.interp(u, (33.8, 38.95), (3.45, 3.2))
			for tag, v in (("a", fore + 0.7), ("b", 16.2)):
				q.tube(node, f"seat.box.stud.{word}.{k}.{tag}", [seated(v, side * (half - 0.1), u), seated(v, side * (half + 0.1), u)], 0.11, "steel_dark", columns=8)
			for j, (o, d) in enumerate(((2.75, 0), (3.05, -0.45))):      # the holes in its face either side of the neck
				g = np.interp(u + d, (33.8, 38.95), (14.7, 12.45))
				q.tube(node, f"seat.box.hole.{word}.{k}.{j}", [seated(g + 0.05, side * o, u + d), seated(g - 0.03, side * o, u + d)], 0.13, "dark", columns=10)
	for side, word in SIDES:
		# the rails behind it, on the jet: as they lean in dvids4414297 and dvids7092310, as the seat does
		q.box("fixed", f"seat.post.{word}", seated(11.65, side * 8.4, 18.3), (1.3, 0.6, 20), "black", axes=place.AXES, bevel=0.12)
		q.box(node, f"seat.shoe.{word}", seated(11.0, side * 7.45, 24.3), (1.0, 0.45, 1.2), "black", axes=place.AXES, bevel=0.12)
	bottle = lambda u: seated(6.2, -(HALF + 1.4), u)
	q.tube(node, "seat.bottle", [bottle(u) for u in (0.5, 1.0, 1.7, 7.9, 8.5, 8.9)], [0.5, 1.0, 1.25, 1.25, 0.9, 0.4], "bottle", columns=14)
	block(q, node, "seat.shell", (1.7, 4.6), (-7.2, 7.2), (-4.0, 26.0), "seat", 0.3)


def outline(points):
	# An outline of (out, up) or (ahead, up) places, millimetres, turned the way kit's are
	p = np.asarray(points, float) * I
	area = np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
	return p if area > 0 else p[::-1]


def standing(m, node, name, points, y, finish, edge, bevel=0.08):
	# A plate standing fore and aft, an outline of (aft, up) between two places out, both its faces' edges broken
	p = outline([(-a, u) for a, u in points])
	low, high = sorted(y)
	inner, frame = kit.inset(p, bevel * I), Frame(SEAT * I, np.degrees(LEAN))
	rows = [frame(np.column_stack([-q[:, 0], np.full(len(q), v * I), q[:, 1]])) for q, v in ((inner, low), (p, low + bevel), (p, high - bevel), (inner, high))]
	m.loft(node, name, np.array(rows), edge, closed=True, smooth=False)
	middle = [r.mean(0) for r in rows]
	m.cap(node, f"{name}.a", rows[0], finish, middle[3])
	m.cap(node, f"{name}.b", rows[-1], finish, middle[0])


def pressed(m, node, name, face, points, deep, round_, finish):
	# A box pressed out of sheet, its face's edge rounded over: an outline of (out, up) on the face, inches
	p = outline(points)
	turns = np.radians([0, 22, 45, 68, 90])
	rows = [face.ring(p, -deep * I)] + [face.ring(kit.inset(p, round_ * I * (1 - np.cos(t))) if t else p, -round_ * I * (1 - np.sin(t))) for t in turns]
	m.loft(node, name, np.array(rows), finish, closed=True, inside=face.at(*p.mean(0), -deep * I / 2))
	m.cap(node, f"{name}.top", rows[-1], finish, face.at(*p.mean(0), -1000), smooth=True)


def fitting(m, node, name, face):
	# A strap's quick release, after the two at the ends of the shoulder straps: a plate between two lugs, a roller, two
	# cheeks drawing in to a foot, and the orange tab between them. The face looks at the pilot's front, its top at the strap
	j = lambda *p: np.array(p) * I
	for s in (-1, 1):
		m.tube(node, f"{name}.lug.{s}", [face.at(s * 1.0 * I, 1.6 * I, 4), face.at(s * 1.3 * I, 1.6 * I, 4)], 0.2 * I, "metal", columns=12)
		m.solid(node, f"{name}.cheek.{s}", face, outline([(s * u, v) for u, v in ((1.0, 0.7), (1.28, 0.7), (1.28, -0.5), (0.78, -1.3), (0.48, -1.2), (1.0, -0.42))]), 0, 6.5, "steel", 1.0)
	m.solid(node, f"{name}.plate", face, j((-1.12, 0.5), (1.12, 0.5), (1.28, 1.38), (-1.28, 1.38)), 0, 6, "steel", 1.2)
	m.tube(node, f"{name}.roller", [face.at(-1.02 * I, 0.12 * I, 6), face.at(1.02 * I, 0.12 * I, 6)], 0.27 * I, "metal", columns=16)
	m.solid(node, f"{name}.foot", face, j((-0.62, -1.9), (0.62, -1.9), (0.62, -1.55), (0.8, -1.22), (-0.8, -1.22), (-0.62, -1.55)), 0, 6, "steel", 1.0)
	m.solid(node, f"{name}.tab", face, j((-0.3, -1.0), (0.3, -1.0), (0.56, -0.72), (0.56, -0.3), (-0.56, -0.3), (-0.56, -0.72)), 0, 4, "orange", 0.8)


FLEECE = ((0.9, 1.25), (-2.0, 1.05), (-5.0, 0.8), (-8.0, 0.58), (-10.4, 0.4), (-11.6, 0.18), (-12.5, -0.28), (-13.0, -0.95), (-13.05, -1.5), (-12.75, -2.0), (-12.2, -2.2))      # the cushion's top and its roll over the front, aft and up


def settle(y, a):
	# How far the cushion's face lies in from its thigh rolls: the hollow between them, and its outer edges rounded over
	y = np.abs(y)
	hollow = np.interp(y, [0, 1.9, 2.55, 3.1, 3.9], [0.72, 0.78, 1.25, 0.4, 0.0]) * np.clip((-a - 5.5) / 5.0, 0, 1)
	return hollow + 1.2 * (1 - np.sqrt(np.clip(1 - (np.maximum(y - 8.1, 0) / 1.22) ** 2, 0, 1)))


def top(y, a):
	# The cushion's height at a place out and aft
	return np.interp(-a, [-p[0] for p in FLEECE[:7]], [p[1] for p in FLEECE[:7]]) - settle(y, a)


def pads(m, node):
	# The cushions: black fleece over ribbed cloth on the pan, two thigh rolls with a hollow between, and a pad up the back
	f = Frame(SEAT * I, np.degrees(LEAN))

	def laid(name, line, under, finish, columns, lumps, ribs=0.0):
		p = smooth(line, 30 if not ribs else 49, closed=False)
		way = np.gradient(p, axis=0)
		off = np.column_stack([-way[:, 1], way[:, 0]]) / np.linalg.norm(way, axis=1, keepdims=True)      # into the pad: square to its top, and to the middle of its roll over the front, where that would fold it
		if not ribs:
			middle = np.array([-10.6, -1.4]) - p
			off = np.where(p[:, :1] < -10.6, middle / np.linalg.norm(middle, axis=1, keepdims=True), off)
		if ribs:
			p = p + off * (ribs * (np.arange(len(p)) % 2))[:, None]
		sections = []
		for y in columns:
			q = p + (np.outer(np.minimum(settle(y, np.full(len(p), -12.0)), 1.0), [1.0, 0.0]) if ribs else off * settle(y, p[:, 0])[:, None])
			if lumps:
				q = q - off * lumps * (chart.noise(np.column_stack([q[:, 0], np.full(len(q), y), q[:, 1]]) + 7, 1.1, 2) - 0.5)[:, None]
			sections.append((y * I, np.vstack([q, under]) * I))
		across(m, f, node, name, sections, finish)

	columns = np.concatenate([-np.array([9.3, 9.2, 8.95, 8.5, 8.0, 7.2, 6.2, 5.2, 4.3, 3.7, 3.2, 2.85, 2.55, 2.25, 1.8, 1.0]), [0], np.array([1.0, 1.8, 2.25, 2.55, 2.85, 3.2, 3.7, 4.3, 5.2, 6.2, 7.2, 8.0, 8.5, 8.95, 9.2, 9.3])])
	laid("seat.cushion", FLEECE, [(-10.6, -2.6), (-5.0, -2.2), (0.9, -1.8)], "fleece", columns, 0.22)
	laid("seat.cushion.cloth", ((-10.4, -1.5), (-12.0, -1.65), (-12.95, -2.1), (-13.3, -2.8), (-13.2, -3.5), (-12.6, -4.0), (-10.8, -4.1)), [(-8.8, -4.0), (-8.8, -1.6)], "pack", columns, 0.0, 0.055)
	# the back's: narrower toward the shoulders, its corners rounded, a seam across it
	line = smooth(((-0.7, 0.4), (-1.0, 3.0), (-1.15, 6.0), (-1.2, 9.0), (-1.1, 13.0), (-0.95, 17.0), (-0.85, 20.0), (-0.7, 22.0), (-0.35, 22.8), (0.3, 23.1), (1.1, 22.8), (1.6, 22.0)), 44, closed=False)
	half = lambda u: np.interp(u, [7.0, 18.8, 21.6, 22.3, 22.8, 23.1], [8.5, 8.0, 7.65, 7.4, 6.95, 6.3])
	rows = []
	for t in np.concatenate([-1 + (1 - np.cos(np.linspace(0, np.pi, 27))), []]):
		edge = 1.3 * (1 - np.sqrt(np.clip(1 - (max(abs(t) - 0.86, 0) / 0.141) ** 2, 0, 1)))
		a = line[:, 0] + edge * (line[:, 0] < 0.6) + 0.22 * np.exp(-((line[:, 1] - 16.2) / 0.28) ** 2)
		a = a - 0.2 * (chart.noise(np.column_stack([line[:, 0], t * half(line[:, 1]), line[:, 1]]) + 31, 1.3, 2) - 0.5)
		q = np.vstack([np.column_stack([np.minimum(a, 1.6), t * half(line[:, 1]), line[:, 1]]), [(1.6, t * 8.5, 10.0), (1.6, t * 8.5, 0.4)]])
		rows.append(q * I)
	rows = f(np.array(rows))
	m.loft(node, "seat.back", rows, "fleece", closed=True)
	m.cap(node, "seat.back.a", rows[0], "fleece", rows[1].mean(0), smooth=True)
	m.cap(node, "seat.back.b", rows[-1], "fleece", rows[-2].mean(0), smooth=True)
	for n, word in SIDES:      # its teal binding, and what shows of the webbing under the headbox's corners
		m.tube(node, f"seat.back.binding.{word}", f(np.array([(0.55, n * (half(u) + 0.02), u) for u in np.linspace(3.0, 22.4, 22)]) * I), 0.09 * I, "teal", columns=6)
		face = kit.Face(f(np.array([0.0, 0, 0])), (0, -1, 0), f.way((0, 0, 1)))
		m.solid(node, f"seat.tie.{word}", face, outline([(-n * y, u) for y, u in ((5.5, 24.35), (7.5, 23.5), (7.6, 22.6), (5.5, 23.3))]), -4, 1.2, "teal", 0.4, foot=True)
		m.solid(node, f"seat.tie.label.{word}", face, outline([(-n * y, u) for y, u in ((4.7, 24.25), (5.55, 24.4), (5.55, 23.3), (4.7, 23.3))]), -4, 1.6, "card", 0.4, foot=True)


def side(m, q, node, n, word):
	# The bucket's side: a black plate standing up ahead of the thighs, a riveted box down its front edge, and the braided cords tied through its tip
	f = Frame(SEAT * I, np.degrees(LEAN))
	standing(m, node, f"seat.plate.{word}", [(-19.95, -12.2), (-19.8, -8.0), (-18.95, -4.6), (-18.95, -1.0), (-18.7, -0.3), (-18.2, 0.08), (-17.5, 0.08), (-15.6, -0.3), (-9.0, -0.2), (-6.2, 1.2), (-4.2, 3.8), (-1.5, 4.7), (2.3, 5.2), (2.3, -7.0), (-13.5, -10.2)], (n * 9.85, n * 10.25), "seat", "seat_edge")
	standing(m, node, f"seat.plate.box.{word}", [(-20.1, -12.3), (-19.95, -8.0), (-19.1, -4.7), (-18.2, -4.35), (-17.7, -5.2), (-17.7, -11.4)], (n * 9.55, n * 10.45), "seat", "seat_edge", 0.1)
	front = kit.Face(f(np.array([-20.0, n * 10.0, -8.6]) * I), (0, -1, 0), f.way(unit((0.03, 0, 1))))
	for k, v in enumerate((0.45, -0.45)):
		m.turned(node, f"seat.plate.rivet.{word}.{k}", front, 0, v * I, [(4.0, -3), (4.0, 0.9), (2.6, 1.8)], "metal", 12)
	for k, (a, u) in enumerate(((-17.2, -1.0), (-14.6, -1.2), (-10.0, -1.1), (-6.0, -0.2), (-2.6, 3.4))):
		for tag, y, way in (("in", 9.85, -n), ("out", 10.25, n)):
			m.turned(node, f"seat.plate.stud.{word}.{k}.{tag}", toward(f(np.array([a, n * y, u]) * I), (1, 0, 0), (0, 0, 1), (0, way, 0)), 0, 0, [(3.4, -0.2), (3.4, 0.9), (2.2, 1.7)], "steel_dark", 10)
	# a cord each side, knotted through the plate's tip: one end down inside the thigh, a loop outside it
	cord = lambda name, line, radius=0.14: m.tube(node, f"seat.cord.{word}.{name}", f(smooth(np.array([(a, n * y, u) for a, y, u in line]) * I, max(10, 5 * len(line)), closed=False)), radius * I, "cord", columns=8)
	cord("knot", [(-18.1, 9.45, -1.2), (-17.6, 9.5, -0.95), (-17.25, 9.55, -1.35), (-17.55, 9.6, -1.75), (-18.05, 9.55, -1.5)], 0.17)
	cord("through", [(-17.6, 9.5, -1.35), (-17.6, 10.6, -1.35)], 0.17)
	cord("inside", [(-17.9, 9.42, -1.5), (-17.2, 9.36, -3.2), (-16.4, 9.32, -5.5), (-15.7, 9.3, -8.5), (-15.4, 9.3, -11.2)])
	if n < 0:
		cord("inside.second", [(-17.5, 9.42, -1.6), (-16.7, 9.36, -3.4), (-15.9, 9.32, -5.6), (-15.65, 9.3, -7.4)])
		cord("whipping", [(-15.95, 9.31, -7.2), (-15.75, 9.3, -8.3)], 0.22)
	cord("outside", [(-17.7, 10.62, -1.3), (-18.3, 10.64, -2.4), (-18.6, 10.64, -5.0), (-18.3, 10.62, -6.9), (-17.9, 10.62, -5.2), (-17.5, 10.62, -2.4), (-17.4, 10.6, -1.35)], 0.13)


def pan(m, q, node):
	# The pan's front as dvids8630196 shows it: a pressed hump under each thigh with a strap over it, the lettered plate
	# between them, and the works under a bolted strip
	f = Frame(SEAT * I, np.degrees(LEAN))
	face = lambda a: kit.Face(f(np.array([a, 0, 0]) * I), (0, -1, 0), f.way((0, 0, 1)))      # looks forward: its across runs to port
	fore = face(-14.7)
	for n, word in SIDES:
		pressed(m, node, f"seat.hump.{word}", fore, [(-n * y, u) for y, u in ((9.05, -4.4), (8.85, -3.9), (4.3, -3.95), (3.92, -4.25), (3.85, -4.9), (3.88, -5.75), (3.4, -6.05), (3.15, -6.8), (8.9, -6.45), (9.05, -6.1))], 4.0, 0.3, "seat")
		strap(m, f, node, f"seat.hump.strap.{word}", np.array([(-11.0, n * 6.26, -3.86), (-13.6, n * 6.26, -3.86), (-14.5, n * 6.26, -3.9), (-14.76, n * 6.26, -4.3), (-14.78, n * 6.26, -5.4), (-14.78, n * 6.26, -6.66)]) * I, 1.85 * I, "webbing_pale", over=np.array([(0, 0, 1), (0, 0, 1), (-0.5, 0, 0.85), (-0.98, 0, 0.17), (-1, 0, 0), (-1, 0, 0)]), thick=2.2)
		for k, y in enumerate((5.8, 6.72)):
			m.turned(node, f"seat.hump.stud.{word}.{k}", fore, -n * y * I, -6.0 * I, [(0.24 * I, 1), (0.24 * I, 4.6), (0.19 * I, 6.4), (0.07 * I, 7.2)], "bronze", 16)
	# the lettered plate, sloping down and forward between the humps; the pilot reads it from above
	slope = np.radians(60)
	low = np.array([-14.72, -6.85])
	card = kit.Face(f(np.array([low[0], 0, low[1]]) * I), (0, 1, 0), f.way((-np.cos(slope), 0, -np.sin(slope))))
	m.solid(node, "seat.card", card, outline([(-3.5, 0.0), (3.5, 0.0), (3.95, -3.7), (-3.95, -3.7)]), -0.5 * I, 0, "seat", 0.8)
	hole = kit.rounded(outline([(-3.05, -2.05), (-1.3, -2.05), (-1.3, -2.85), (-3.05, -2.85)]), 0.38 * I, 6)
	m.flat(node, "seat.card.hole", card, hole, 0.25, "dark")
	m.frame(node, "seat.card.hole.rim", card, kit.inset(hole, -1.6), hole, 0, 0.9, "seat")
	white = lambda words, y, v, height: m.painted(words, card, y * I, v * I, height * I, node, "white", out=0.2)
	white("DEPLOYMENT", 1.72, -1.34, 0.25)
	white("FWD - AUTOMATIC", 1.45, -1.86, 0.16)
	white("AFT - MANUAL", 1.6, -2.14, 0.16)
	white("RADIO BEACON", -2.1, -0.55, 0.25)
	white("MAN", -3.3, -0.98, 0.16)
	white("AUTO", -1.05, -0.98, 0.16)
	arrow = lambda name, y0, y1, v, both: [m.flat(node, f"seat.card.{name}.{k}", card, outline(p), 0.2, "white") for k, p in enumerate([[(y0, v - 0.035), (y1 - 0.24, v - 0.035), (y1 - 0.24, v + 0.035), (y0, v + 0.035)], [(y1 - 0.26, v - 0.1), (y1, v), (y1 - 0.26, v + 0.1)], *([[(y0 + 0.26, v - 0.1), (y0, v), (y0 + 0.26, v + 0.1)]] if both else [])])]
	arrow("arrow", 0.75, 2.45, -0.98, False)
	arrow("arrows", -2.75, -1.55, -0.98, True)
	# the strip under them, on five bolts, and the works: a spring and a sector to starboard, a rod to port
	block(q, node, "seat.strip", (-15.05, -14.5), (-7.75, 7.75), (-7.8, -7.35), "seat", 0.05)
	block(q, node, "seat.ledge", (-14.85, -12.3), (-9.8, 9.8), (-7.4, -6.9), "seat", 0.05)
	block(q, node, "seat.card.back", (-13.05, -11.0), (-4.2, 4.2), (-4.5, -3.72), "seat", 0.05)
	strip = face(-15.05)
	for k, y in enumerate((6.88, 5.02, -1.29, -4.98, -6.86)):
		m.solid(node, f"seat.strip.lug.{k}", strip, outline([(-y - 0.75, -7.6), (-y + 0.75, -7.6), (-y + 0.42, -8.1), (-y - 0.42, -8.1)]), -6, 0, "seat", 1.0)
		m.turned(node, f"seat.strip.washer.{k}", strip, -y * I, -7.72 * I, [(0.27 * I, -1), (0.27 * I, 1.6)], "metal", 16)
		m.turned(node, f"seat.strip.bolt.{k}", strip, -y * I, -7.72 * I, [(0.17 * I, 0), (0.17 * I, 5.0), (0.13 * I, 6.0)], "bronze", 14)
	block(q, node, "seat.front", (-14.4, -13.9), (-9.5, 9.5), (-10.6, -7.0), "seat", 0.05)
	works = face(-14.4)
	m.turned(node, "seat.sector", works, -1.95 * I, -9.75 * I, [(1.45 * I, -1), (1.45 * I, 5), (1.4 * I, 6)], "black", 36)
	m.turned(node, "seat.sector.boss", works, -1.95 * I, -9.75 * I, [(0.62 * I, 5), (0.62 * I, 10), (0.5 * I, 11)], "seat", 24)
	m.turned(node, "seat.sector.bolt", works, -1.95 * I, -9.75 * I, [(0.36 * I, 10), (0.36 * I, 13), (0.22 * I, 13.2), (0.22 * I, 17)], "metal", 20)
	line = np.linspace([-14.75, 7.6, -9.25], [-14.75, 2.4, -8.1], 61)
	m.tube(node, "seat.spring", f(line * I), [(0.21 if k % 2 else 0.15) * I for k in range(61)], "steel", columns=12)
	for tag, y, u in (("a", 8.2, -9.38), ("b", 1.85, -7.98)):
		m.tube(node, f"seat.spring.end.{tag}", f(np.array([(-14.75, y, u), (-14.75, y + (-0.7 if tag == "a" else 0.7), u + (0.155 if tag == "a" else -0.155))]) * I), 0.23 * I, "metal", columns=12)
	m.tube(node, "seat.rod", f(np.array([(-14.7, -0.4, -9.6), (-14.7, -8.0, -9.45)]) * I), 0.14 * I, "seat", columns=10)


def handle(m, node):
	# The one ejection handle, between the thighs: a yellow loop with a bar up its middle, on a black foot with two legs to its hinge
	f = Frame(SEAT * I, np.degrees(LEAN))
	at = lambda y, u, a=-14.25: f(np.array([a, y, u]) * I)
	pull = m.control("eject", at(0, -2.9), "slide", f.way((0, 0, 1)), [[0, 0], [1, 2.2 * I]], parent=node, positions=2, rest=0, grip=(at(0, 0.2), 2.1 * I))
	loop = [(0.72, -3.02), (1.62, -1.95), (2.08, -0.65), (2.08, 0.75), (1.75, 1.6), (0.95, 1.86)]
	line = smooth(np.array([*loop, (0, 1.9), *[(-y, u) for y, u in loop[::-1]]]), 72, closed=False)
	m.tube(pull, "seat.handle", np.array([at(y, u) for y, u in line]), 0.255 * I, "yellow", columns=14)
	m.tube(pull, "seat.handle.bar", np.array([at(0, u) for u in (-2.7, 1.75)]), 0.23 * I, "yellow", columns=14)
	fore = kit.Face(at(0, 0), (0, -1, 0), f.way((0, 0, 1)))
	m.solid(pull, "seat.handle.foot", fore, outline([(0.62, -2.48), (-0.62, -2.48), (-1.02, -3.08), (-0.34, -3.82), (0.34, -3.82), (1.02, -3.08)]), -0.16 * I, 0.16 * I, "black", 1.0, foot=True)
	for k, (y, u) in enumerate(((0.32, -2.82), (-0.32, -2.82), (0.18, -3.02), (-0.18, -3.02))):
		m.turned(pull, f"seat.handle.foot.pin.{k}", fore, y * I, u * I, [(1.6, 0.15 * I), (1.6, 0.16 * I + 0.5)], "dark", 8)
	for s in (-1, 1):
		m.solid(pull, f"seat.handle.leg.{s}", fore, outline([(s * 0.1, -3.78), (s * 0.34, -3.78), (s * 0.62, -5.6), (s * 0.38, -5.6)]), -0.1 * I, 0.1 * I, "black", 0.8, foot=True)
		m.solid(pull, f"seat.handle.ear.{s}", fore, outline([(s * 0.38, -5.45), (s * 0.66, -5.45), (s * 0.66, -6.15), (s * 0.38, -6.15)]), -0.22 * I, 0.22 * I, "black", 0.8, foot=True)
		m.tube(node, f"seat.hinge.bush.{s}", np.array([at(s * 0.2, -5.9, -14.3), at(s * 0.34, -5.9, -14.3)]), 0.21 * I, "bronze", columns=14)
		m.tube(node, f"seat.hinge.bolt.{s}", np.array([at(s * 0.67, -5.9, -14.3), at(s * 0.82, -5.9, -14.3)]), 0.17 * I, "metal", columns=6)
	m.solid(node, "seat.hinge", fore, outline([(-0.18, -5.5), (0.18, -5.5), (0.18, -6.85), (-0.18, -6.85)]), -0.5 * I, 0.3 * I, "steel_dark", 1.0, foot=True)


def build(m):
	node = m.control("seat_bucket", SEAT * I, "slide", (np.sin(LEAN), 0, np.cos(LEAN)), [[-1, -TRAVEL * I], [0, 0], [1, TRAVEL * I]], flown=True)
	q = kit.Inches(m)
	f = Frame(SEAT * I, np.degrees(LEAN))
	head(q, node)
	for n, word in SIDES:
		side(m, q, node, n, word)
	pads(m, node)
	pan(m, q, node)
	handle(m, node)
	block(q, node, "seat.pan", (-12.4, 2.0), (-9.8, 9.8), (-7.0, -3.9), "seat")
	# the arming lever: a black box on the port plate, its top flat with a tab standing on it, as dvids8630196 sees it from ahead. The
	# rest is guessed after the A-10's (../../a10/cockpit/seat.py): up, a flag shows the pilot SAFE; down and aft, armed, it lies along
	# the box, its words under it
	block(q, node, "seat.arm.box", (-15.0, -12.2), (-10.4, -9.38), (-1.2, 1.65), "seat", 0.12)
	hinge, back = np.array([-14.82, -9.89, 1.87]), np.radians(25.0)
	flag = kit.Face(f((hinge + 1.27 * np.array([-np.sin(back), 0, np.cos(back)])) * I), (0, 1, 0), f.way((-np.sin(back), 0, np.cos(back))))
	lever = m.control("ejection_arm", f(hinge * I), "rotate", flag.across, [[0, 0], [1, round(np.pi / 2 + back, 4)]], parent=node, positions=2, rest=0, grip=(flag.at(0, 0, 0), 24))
	m.solid(lever, "seat.arm", flag, kit.rectangle(0.8 * I, 2.4 * I, 4), -3, 3, "metal", 1.0, foot=True)
	m.solid(lever, "seat.arm.back", kit.Face(flag.middle, -flag.across, flag.up), kit.rectangle(0.72 * I, 2.3 * I, 3), 2.5, 3.6, "black", 0.4)
	m.solid(lever, "seat.arm.flag", flag, kit.rectangle(0.72 * I, 2.3 * I, 2), 2.5, 4.2, "yellow", 0.4)
	for s in (-1, 1):
		m.hazard(lever, f"seat.arm.stripe.{s}", flag, kit.rectangle(0.17 * I, 2.25 * I) + [s * 0.265 * I, 0], 4.3, pitch=9.0)
		block(q, node, f"seat.arm.lug.{s}", (-15.0, -14.64), tuple(sorted((-9.89 + s * 0.42, -9.89 + s * 0.51))), (1.55, 2.0), "seat", 0.03)
	m.painted("SAFE", flag.moved(0, 0, 0, -90), 0, 0, 0.24 * I, lever, out=4.35)
	m.box(lever, "seat.arm.tab", flag.at(0, 1.1 * I, -3 - 0.09 * I), np.array([0.15 * I, 0.04 * I, 0.11 * I]), "metal", axes=np.array([flag.across, flag.up, flag.normal]), bevel=0.4)
	m.tube(node, "seat.arm.pin", np.array([f((hinge + [0, s * 0.46, 0]) * I) for s in (-1, 1)]), 0.1 * I, "metal", columns=14)
	# the orange-edged handle on the starboard one: it frees the parachute by hand
	g = toward(np.array([161.6, 9.7, 24.6]) * I, unit((0.93, 0, 0.36)), (0, -1, 0), (-0.3, 0, 1))
	free = m.control("chute_manual", g.middle, "slide", (0, 0, 1), [[0, 0], [1, 50]], parent=node, positions=2, rest=0, grip=(g.at(0, 0, 0.5 * I), 24))
	outer, hole = kit.star(kit.rounded(np.array([(2.1, -0.75), (2.1, 0.75), (-2.1, 0.75), (-2.1, -0.75)]) * I, 9), kit.rounded(np.array([(1.45, -0.3), (1.45, 0.3), (-1.45, 0.3), (-1.45, -0.3)]) * I, 5))
	m.frame(free, "seat.release", g, outer, hole, -0.1 * I, 0.3 * I, "orange", -0.1 * I, 2.0, "steel")
	m.painted("EMERGENCY RELEASE", g, 0, 0.52 * I, 0.19 * I, free, out=0.3 * I + 0.1)
	for x in (-1, 1):
		m.box(node, f"seat.release.post.{x}", g.at(x * 1.7 * I, 0, -0.95 * I), np.array([0.25, 0.3, 0.95]) * I, "steel_dark", bevel=2)
	# the harness: the shoulder straps hanging down the back's cushion from the slot under the headbox, the lap belts lying open on the pan's
	for n, word in SIDES:
		drop = 0.0 if n > 0 else 0.5
		y = n * (1.4 if n > 0 else 1.46)
		strap(m, f, node, f"seat.shoulder.{word}", np.array([(1.5, n * 0.98, 23.5), (0.5, n * 1.1, 23.75), (-0.5, y, 23.55), (-1.1, y, 22.7), (-1.25, y, 21.0), (-1.35, y, 19.3 - drop)]) * I, 1.8 * I, "webbing", over=np.array([(0, 0, 1), (-0.2, 0, 1), (-0.7, 0, 0.7), (-0.98, 0, 0.2), (-1, 0, 0), (-1, 0, 0)]), thick=2.6)
		strap(m, f, node, f"seat.shoulder.end.{word}", np.array([(-1.42, y, 19.75 - drop), (-1.46, y, 19.3 - drop), (-1.42, y, 18.85 - drop)]) * I, 1.72 * I, "teal", over=(-1, 0, 0), thick=3.4)
		fitting(m, node, f"seat.shoulder.fitting.{word}", kit.Face(f(np.array([-1.42, y, 17.55 - drop]) * I), (0, -1, 0), f.way(unit((0.03, 0, 1)))))
		places = [(0.6, 8.75, 3.2), (-0.9, 8.4, 1.9), (-2.4, 7.7, None), (-4.6, 6.9, None), (-6.8, 6.35, None), (-7.6, 6.2, None)]
		lap = np.array([(a, n * o, top(o, a) + 0.14 if u is None else u) for a, o, u in places])
		strap(m, f, node, f"seat.lap.{word}", lap * I, 1.8 * I, "webbing", over=(0, 0, 1), thick=2.6)
		along = unit(lap[-2] - lap[-1])
		middle = lap[-1] - along * 1.55
		fitting(m, node, f"seat.lap.fitting.{word}", kit.Face(f(np.array([middle[0], middle[1], top(abs(middle[1]), middle[0]) + 0.2]) * I), f.way(np.cross(along, (0, 0, 1))), f.way(along)))
