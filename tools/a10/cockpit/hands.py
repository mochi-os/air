# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the A-10C's hands and feet work: the stick, the throttles, the pedals, the pull handles, and the air ducts under the
# sills. The stick's collar, flange, lever and head are triangulated from commons-a10c-cockpit-2012 and dvids2968112, two of
# them a C, whose rays meet within 0.2 in. The museum's A-10A (commons-a10a-nmusaf-cockpit-3 and 4) puts the same parts 1.5
# to 2 in lower and a seventh larger; it also bends the seat's handles out of the shape dvids7348943 shows, where the C's
# photos keep it, so near the seat its cameras are not trusted. Only the white clamp and the boot, which no photo of a C
# shows, come from it, drawn in by that seventh; their form is off it and ipmsnl-eglin-cockpit-22 and 24. The throttles' slots and arms are off
# flickr-rocbolt-51490945117, the right grip's end face off dvidsv953583-t2903_7, the only view of it; the rest of both
# grips, which switch is which on them, the pedals' places and every travel are guessed. The ducts are cast on the walls
# from commons-a10a-nmusaf-cockpit-3 and 4, within an inch.
# Inches in, millimetres out. numpy only.
import numpy as np

from cockpit import kit
from cockpit import panels
from cockpit import shell
from cockpit.forms import SIDES, Frame, bar, body, button, castle, hat, oval, smooth, toward, unit

I = kit.I
ACROSS = (0, 1, 0)


def inches(points):
	return np.asarray(points, float) * I


# --- the stick -------------------------------------------------------------------------------------
PIVOT = np.array([237.0, 0.0, 97.5])
CLAMP, NECK, FLANGE = np.array([237.0, 0.0, 110.4]), np.array([238.25, -0.3, 116.45]), np.array([238.16, -0.35, 119.72])
WAY, STACK = unit(NECK - CLAMP), unit(FLANGE - NECK)      # the tube leans aft, what stands on it is all but upright
PITCH, ROLL = [[-1, -0.17], [0, 0.0], [1, 0.24]], [[-1, -0.2], [1, 0.2]]      # about 4.5 in ahead and 6.5 aft at the grip, 5.5 to a side
PLEATS = 5


def stick(m):
	def joints(tag, share):
		m.joint(f"stick{tag}_pitch", PIVOT * I, None, "rotate", (0, 1, 0), "cockpit.pitch", [[a, round(b * share, 5)] for a, b in PITCH])
		m.joint(f"stick{tag}_roll", PIVOT * I, f"stick{tag}_pitch", "rotate", (-1, 0, 0), "cockpit.roll", [[a, round(b * share, 5)] for a, b in ROLL])
		m.controls[f"stick{tag}_pitch"] = m.controls[f"stick{tag}_roll"] = {"flown": True}
		return f"stick{tag}_roll"
	node = joints("", 1.0)
	boot(m, joints)
	column(m, node)
	grip(m, node)


def boot(m, joints):
	# A black pleated cone on a plate let into the floor: each pleat leans with its own share of the stick's lean, over the one below
	at = np.array([237.1, 0.1, shell.FLOOR - 0.45])
	deck = toward(at * I, (0, 1, 0), (-1, 0, 0), (0, 0, 1))
	corner = lambda r, k: kit.rounded(inches([(r, -k), (r, k), (k, r), (-k, r), (-r, k), (-r, -k), (-k, -r), (k, -r)]), 3)
	m.solid("fixed", "stick.plate", deck, corner(3.75, 2.2), -1, 0.16 * I, "steel_dark", 0.8)
	for i, a in enumerate(np.radians(np.arange(0, 360, 45) + 22.5)):
		m.screw("fixed", f"stick.plate.screw.{i}", deck.moved(0, 0, 0.16 * I), np.cos(a) * 3.62 * I, np.sin(a) * 3.62 * I, 3.6, "steel")
	neck, foot = np.array([236.95, 0.05, 107.9]), at + [0, 0, 0.2]
	for k in range(PLEATS + 1):
		share = k / PLEATS
		own = "fixed" if k == 0 else joints(f"_boot_{k}", share)
		low, high = share - 0.13, min(share + 0.1, 1.0)
		rows = []
		for t, out in ((max(low, 0), -0.16), (max(low, 0), 0.02), (share - 0.02 if k else 0.02, 0.14), (high - 0.05, 0.04), (high, -0.28)):
			middle, r = foot + (neck - foot) * t, 3.1 + (0.95 - 3.1) * t ** 0.8 + out
			rows.append([middle + [np.cos(a) * r, np.sin(a) * r, 0] for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)])
		m.loft(own, f"stick.boot.{k}", inches(rows), "seal", closed=True, inside=inches((neck + foot) / 2), smooth=False)


def column(m, node):
	"""The tube, straight up out of the boot to its white clamp and leaned aft over it, the lever that frees it if it jams ahead
	of it, and the rings and collar the grip stands on."""
	line = smooth(np.array([[236.95, 0.05, 106.2], [236.95, 0.03, 108.4], CLAMP - WAY * 0.2]), 10, closed=False)
	m.tube(node, "stick.tube.low", inches(line), 0.6 * I, "black", columns=28)
	m.tube(node, "stick.tube", inches([CLAMP - WAY * 0.5, CLAMP + WAY * 0.5, NECK - WAY * 0.1]), 0.77 * I, "black", columns=32)
	f = toward(CLAMP * I, ACROSS, np.cross(WAY, ACROSS), WAY)
	ring = lambda name, profile, finish, base=f, columns=36: m.turned(node, name, base, 0, 0, [(r * I, o * I) for r, o in profile], finish, columns, smooth=False)
	ring("stick.clamp.foot", [(0.6, -0.68), (0.88, -0.65), (0.9, -0.38)], "steel")
	ring("stick.clamp", [(0.74, -0.4), (1.06, -0.38), (1.12, -0.3), (1.12, 0.32), (1.06, 0.4), (0.76, 0.41)], "white")
	m.box(node, "stick.clamp.lug", f.at(0.22 * I, -1.2 * I, 0), inches([0.38, 0.26, 0.32]), "steel_dark", axes=[f.across, f.up, f.normal], bevel=2)
	m.tube(node, "stick.clamp.bolt", [f.at(-0.36 * I, -1.24 * I, 0), f.at(0.84 * I, -1.24 * I, 0)], 0.15 * I, "steel", columns=6)
	# the white band round the tube's head, higher behind, and the bolt through it
	low, high = NECK - WAY * 0.62, NECK + STACK * 0.3
	n = 40
	a = np.linspace(0, 2 * np.pi, n, endpoint=False)
	rows = []
	for middle, way, r in ((low, WAY, 0.78), (low, WAY, 0.86), (low + WAY * 0.1, WAY, 0.9), (NECK, unit(WAY + STACK), 0.92), (high - STACK * 0.06, STACK, 0.9), (high, STACK, 0.84)):
		aft = unit(np.cross(ACROSS, way))
		rows.append([middle + aft * np.cos(b) * r + np.cross(way, aft) * np.sin(b) * r for b in a])
	m.loft(node, "stick.neck.band", inches(rows), "white", closed=True, inside=NECK * I)
	m.turned(node, "stick.neck.bolt", toward((NECK + [0.32, 0.84, -0.3]) * I, (0, 0, 1), np.cross(ACROSS, (0, 0, 1)), ACROSS), 0, 0, [(0.15 * I, -1.5), (0.15 * I, 1.6), (0.11 * I, 2.4)], "steel", 16)
	c = toward(NECK * I, ACROSS, np.cross(STACK, ACROSS), STACK)
	ring("stick.neck.ring", [(0.84, 0.26), (0.86, 0.3), (0.86, 0.86), (0.82, 0.9)], "bronze", c)
	ring("stick.neck.lip", [(0.86, 0.84), (0.93, 0.88), (0.93, 1.02), (0.88, 1.08)], "russet", c)
	n = 72      # the knurled collar that holds the grip
	a = np.arange(n) * 2 * np.pi / n
	unitring = np.stack([np.cos(a), np.sin(a)], 1)
	knurl = lambda r, deep: unitring * (r - deep * (np.arange(n) % 2))[:, None] * I
	rows = [c.ring(knurl(r, k), o * I) for r, k, o in ((0.84, 0, 1.04), (0.9, 0, 1.1), (0.925, 0.03, 1.14), (0.925, 0.03, 1.76), (0.9, 0, 1.8), (0.88, 0, 1.96), (0.8, 0, 2.02))]
	m.loft(node, "stick.collar", np.array(rows), "russet", closed=True, inside=c.middle, smooth=False)
	ring("stick.neck.thread", [(0.8, 1.98), (0.84, 2.02), (0.8, 2.08), (0.84, 2.14), (0.8, 2.2), (0.84, 2.26), (0.83, 2.42)], "steel", c)
	ring("stick.neck.black", [(0.83, 2.38), (0.86, 2.42), (0.85, 3.3)], "grip", c)
	lever(m, node)


def lever(m, node):
	# A channel up the tube's front on two bolts, its yellow tip broad at the foot and drawn in beside the collar
	ahead = unit(np.cross(WAY, ACROSS))
	ahead *= -np.sign(ahead[0])
	on = lambda up, out: CLAMP + WAY * up + ahead * out
	own = m.control("stick_disconnect", on(1.6, 1.0) * I, "rotate", ACROSS, [[0, 0], [1, -0.32]], parent=node, positions=2, rest=0, grip=(inches([236.7, -0.2, 117.6]), 12))
	line = np.array([on(0.9, 0.86), on(1.9, 0.96), on(4.2, 1.04), on(5.7, 1.12)])
	bar(m, "stick.lever.strap", line, 0.78, 0.36, "black", ahead, own, 0.04)
	line = smooth(np.array([on(5.55, 1.2), [236.85, -0.05, 116.75], [236.8, -0.18, 117.6], [236.85, -0.3, 118.4], [236.9, -0.34, 119.0]]), 14, closed=False)
	bar(m, "stick.lever.tip", line, np.interp(np.linspace(0, 1, 14), [0, 0.25, 1], [0.86, 0.86, 0.36]), 0.12, "yellow", ahead, own, 0.03)
	for side in (1, -1):      # its two cheeks, and the bolts through them
		p = np.array([on(5.5, 1.55), on(6.3, 1.5), on(7.6, 1.24), on(7.6, 1.1), on(6.2, 1.0), on(5.5, 0.92)]) + [0, side * 0.4, 0]
		p[2:4, 1] -= side * 0.12
		kit.wall(m, own, f"stick.lever.cheek.{side}", inches(p), "yellow", inches(p.mean(0) + [0, side * 9, 0]), 1.6)
		for i, up in enumerate((4.1, 5.35)):
			g = toward(inches(on(up, 1.06) + [0, side * 0.38, 0]), WAY, ahead, (0, side, 0))
			m.turned(own, f"stick.lever.bolt.{side}.{i}", g, 0, 0, [(0.27 * I, -0.4), (0.27 * I, 1.0), (0.19 * I, 1.2), (0.19 * I, 2.2), (0.14 * I, 2.8)], "steel", 20, smooth=False)


def grip(m, node):
	"""The F-16's grip as the C carries it, leaned ahead and to port with its face turned to the pilot's right hand: a chipped
	flange, a plain round hand, and the head's sloping face with its button and three hats."""
	f = Frame(FLANGE * I, -14.0, 7.0, 14.0)
	rest = toward(FLANGE * I, ACROSS, np.cross(STACK, ACROSS), STACK)
	disc = smooth(inches([(1.42, 0), (1.3, 0.85), (0.78, 1.36), (0, 1.52), (-0.78, 1.36), (-1.3, 0.85), (-1.42, 0), (-1.28, -0.85), (-0.72, -1.3), (0, -1.42), (0.72, -1.3), (1.28, -0.85)]), 56)
	rows = [rest.ring(disc * k, o * I) for k, o in ((0.62, -0.14), (0.9, -0.1), (0.985, 0.0), (1.0, 0.12), (0.985, 0.24), (0.94, 0.3), (0.55, 0.36))]
	m.loft(node, "stick.flange", np.array(rows), "grip", closed=True, inside=rest.at(0, 0, 0.1 * I))
	m.cap(node, "stick.flange.top", rows[-1], "grip", rest.at(0, 0, -900))
	m.cap(node, "stick.flange.foot", rows[0], "grip", rest.at(0, 0, 900))
	#          ahead(-)/aft, up, half across, half deep
	hand = [(0.0, 0.26, 1.0, 1.02), (0.0, 0.5, 0.86, 0.88), (0.0, 1.0, 0.81, 0.83), (0.0, 1.9, 0.8, 0.83), (-0.02, 2.9, 0.78, 0.84), (-0.1, 3.8, 0.74, 0.88), (-0.22, 4.6, 0.76, 0.94), (-0.32, 5.1, 0.8, 0.96)]
	body(m, f, node, "stick.grip", [((a * I, 0, u * I), ACROSS, (1, 0, -0.03 * k), oval(w * I, d * I, 2.3, 36)) for k, (a, u, w, d) in enumerate(hand)], "grip", rows=40)
	# the head, its face's middle halfway between the four things on it
	face = inches([236.62, -1.5, 125.42])
	out = unit(np.array([0.747, 0.2, 0.63]))
	right = unit(np.array([-0.26, 0.966, 0.0]) - out * (np.array([-0.26, 0.966, 0.0]) @ out))
	up = np.cross(out, right)
	k_ = lambda v: f.back(f.at_ + v)
	centre, out, right, up = f.back(face), k_(out), k_(right), k_(up)
	outline = smooth(inches([(1.2, -0.1), (1.24, 0.45), (0.98, 0.9), (0.3, 1.02), (-0.55, 0.98), (-1.06, 0.76), (-1.24, 0.25), (-1.2, -0.5), (-0.94, -0.98), (-0.4, -1.3), (0.32, -1.32), (0.86, -0.88)]), 48)
	rows = [(centre - out * d * I + up * e * I, right, up, outline * k) for d, k, e in ((0, 0.86, 0), (0.1, 0.965, 0), (0.28, 1.0, 0), (0.85, 1.0, 0), (1.25, 0.92, -0.03), (1.55, 0.76, -0.08), (1.75, 0.48, -0.12))]
	body(m, f, node, "stick.head", rows, "grip")
	top = toward(f(centre), f.way(right), f.way(up), f.way(out)).moved(0, 0, 0.3)
	button(m, "weapon_release", top, -0.72 * I, 0.42 * I, node, 0.2 * I, 0.3 * I, "red")
	trim(m, top, 0.56 * I, 0.36 * I, node)
	hat(m, "display_management", top, -0.72 * I, -0.46 * I, node, 6.0, 9)
	castle(m, "target_management", top, 0.44 * I, -0.72 * I, node, 7.6, 7.0)
	aside = toward(f(centre + right * 1.16 * I - up * 0.3 * I - out * 0.55 * I), f.way(out), f.way(up), f.way(right))
	button(m, "master_mode", aside, 0, 0, node, 0.12 * I, 0.42 * I, "steel")
	low = toward(f(inches((-0.3, -0.72, 4.3))), f.way(unit((0.5, 0.85, 0))), f.way((0, 0, 1)), f.way((-0.85, -0.5, 0)))
	castle(m, "countermeasures", low, 0, 0, node, 6.8, 6.5)
	# the trigger: a flat grey blade, curled at its foot, on a black boss out of the head's front
	at = lambda a, u: np.array([a, 0, u])
	boss = [(at(-0.9, 4.9), 0.55, 0.5), (at(-1.5, 4.85), 0.52, 0.45), (at(-1.95, 4.78), 0.48, 0.38)]
	body(m, f, node, "stick.boss", [(inches(c), ACROSS, (0.12, 0, 1), oval(w * I, d * I, 3.2, 28)) for c, w, d in boss], "grip", foot=False)
	trigger = m.control("trigger", f(inches(at(-1.6, 5.1))), "rotate", f.way((0, 1, 0)), [[0, 0], [1, 0.07], [2, 0.14]], parent=node, positions=3, springs=[1, 2], rest=0, grip=(f(inches(at(-2.1, 4.5))), 11))
	line = smooth(np.array([at(-1.92, 5.1), at(-2.06, 4.82), at(-2.1, 4.46), at(-2.03, 4.14), at(-2.15, 3.94)]), 16, closed=False)
	bar(m, "stick.trigger", f(inches(line)) / I, np.interp(np.linspace(0, 1, 16), [0, 0.2, 1], [0.54, 0.7, 0.62]), 0.13, "steel", f.way((-1, 0, 0.05)), trigger, 0.03)
	steer = toward(f(inches((-0.84, 0, 0.9))), f.way((0, 1, 0)), f.way((0, 0, 1)), f.way((-1, 0, 0)))
	button(m, "nosewheel_steering", steer, 0, 0, node, 0.18 * I, 0.3 * I, "steel")


def trim(m, face, u, v, node):
	# The trim: a silver button turned in rings, on a black disc lettered round its edge
	f = face.moved(u, v)
	m.turned(node, "hat.trim.seat", f, 0, 0, [(0.66 * I, -1), (0.66 * I, 1.4), (0.62 * I, 1.8)], "black", 40, smooth=False)
	for words, middle, way in (("NOSE DOWN", 90.0, -1), ("NOSE UP", 270.0, 1)):
		step = 11.5
		for i, letter in enumerate(words):
			a = middle + way * (i - (len(words) - 1) / 2) * step
			if letter != " ":
				m.text(letter, f, np.cos(np.radians(a)) * 0.59 * I, np.sin(np.radians(a)) * 0.59 * I, 0.08 * I, node, turn=(90 - a) if way < 0 else (270 - a), out=1.95)
	m.control("trim_vertical", f.at(0, 0, 1), "rotate", f.across, [[-1, 0.16], [0, 0], [1, -0.16]], parent=node, momentary=True, grip=(f.at(0, 0, 0.3 * I), 0.5 * I))
	m.control("trim_lateral", f.at(0, 0, 1), "rotate", f.up, [[-1, -0.16], [0, 0], [1, 0.16]], parent="trim_vertical", momentary=True)
	rows = [(0.28, 0.04), (0.28, 0.14), (0.52, 0.16)]
	for k in range(6):
		r = 0.52 - 0.079 * k
		rows += [(r, 0.24 + 0.022 * k), (r - 0.046, 0.27 + 0.022 * k), (r - 0.064, 0.245 + 0.022 * k)]
	m.turned("trim_lateral", "hat.trim", f, 0, 0, [(r * I, o * I) for r, o in rows], "steel", 40, smooth=False)


# --- the throttles -----------------------------------------------------------------------------------
DEEP, SWEEP = 6.2, 2.25      # how far under their plate they turn, and from IDLE to MAX along it, inches
IDLE, MIDDLE = 6.3, 7.425      # where they stand on it


def throttles(m):
	f = panels.face(panels.FACTS["quadrant"])
	ahead = f.up
	pivot = f.at(-0.95 * I, MIDDLE * I, -DEEP * I)
	turn = lambda v: float(np.arctan2(v - MIDDLE, DEEP))
	keys = [[-0.1, round(turn(5.75) - turn(IDLE), 5)], [0.0, 0.0], [1.0, round(turn(IDLE + SWEEP) - turn(IDLE), 5)]]
	quadrant(m, f)
	lean, c, s = turn(IDLE), np.cos(turn(IDLE)), np.sin(turn(IDLE))
	# a place on a throttle standing at IDLE: ahead of its own middle line, up it from the pivot, and BL
	own = lambda a, r, b: np.array([pivot[0] / I, 0, pivot[2] / I]) + ahead * (a * c + r * s) + f.normal * (r * c - a * s) + np.array([0, b, 0])
	for side, word in ((1, "right"), (-1, "left")):
		m.joint(f"throttle_{word}", pivot, None, "rotate", (0, -1, 0), f"cockpit.throttle_{word}", keys)
		m.controls[f"throttle_{word}"] = {"flown": True}
	line = np.array([own(0, DEEP - 0.8, -14.45), own(0, 8.0, -14.45), own(0, 9.4, -14.75), own(0, 10.4, -15.7)])
	bar(m, "throttle.arm.right", smooth(line, 18, closed=False), 1.0, 0.2, "black", (0, 1, 0), "throttle_right", 0.04)
	line = np.array([own(0, DEEP - 0.8, -15.6), own(0, 7.2, -15.6), own(0, 7.95, -16.2), own(0, 8.3, -17.4), own(0, 8.8, -18.4), own(0, 10.2, -18.7)])
	over = np.array([(0, 1, 0), (0, 1, 0), (0, 0.6, 0.8), (0, 0.1, 1), (0, 0.7, 0.7), (0, 1, 0)], float)
	line = smooth(line, 30, closed=False)
	bar(m, "throttle.arm.left", line, 0.95, 0.2, "black", np.stack([np.interp(np.linspace(0, 1, 30), np.linspace(0, 1, 6), over[:, k]) for k in range(3)], 1), "throttle_left", 0.04)
	right(m, "throttle_right", own, ahead, f)
	left(m, "throttle_left", own, ahead, f)
	flaps(m, f)


def quadrant(m, f):
	# Two slots between three thin walls bowed to the levers' own arc, and the friction wheel at the plate's inboard edge
	v = np.linspace(5.1, 9.05, 25)
	crest = 0.42 * (1 - ((v - 7.08) / 2.0) ** 2) + 0.03
	for i, u in enumerate((-2.2, -1.1, 0.22)):
		low, high = f.at(u * I, v * I, -1.0), f.at(u * I, v * I, crest * I)
		away = f.across * 0.035 * I
		m.loft("fixed", f"throttle.wall.{i}", np.array([low - away, high - away, high + away, low + away]), "worn", inside=f.at(u * I, 7 * I, -4), smooth=False)
	for i, (a, b) in enumerate(((-2.16, -1.14), (-1.06, 0.18))):
		m.flat("fixed", f"throttle.slot.{i}", f, inches([(a, 5.12), (b, 5.12), (b, 9.03), (a, 9.03)]), 0.35, "dark")
	g = toward(f.at(2.62 * I, 6.65 * I, -1.2 * I), f.up, f.normal, f.across)
	wheel = m.control("throttle_friction", g.middle, "rotate", g.normal, [[0, -0.9], [1, 0.9]], smooth=True, rest=0.5, grip=(g.at(0, 1.55 * I), 14))
	n = 120
	a = np.arange(n) * 2 * np.pi / n
	way = np.stack([np.cos(a), np.sin(a)], 1) * I
	rim = way * (1.6 - 0.07 * (np.arange(n) % 4 >= 2))[:, None]
	rows = [g.ring(way * 1.45, -0.17 * I), g.ring(rim, -0.13 * I), g.ring(rim, 0.13 * I), g.ring(way * 1.45, 0.17 * I)]
	m.loft(wheel, "throttle.friction", np.array(rows), "black", closed=True, smooth=False)
	for k, other in ((0, 100), (-1, -100)):
		m.cap(wheel, f"throttle.friction.{k}", rows[k], "black", g.at(0, 0, other))
	m.flat("fixed", "throttle.friction.slot", f, inches([(2.4, 5.45), (2.84, 5.45), (2.84, 7.85), (2.4, 7.85)]), 0.3, "dark")


def flaps(m, f):
	# The flaps' lever, outboard of the throttles: a grey block that runs over a black sector standing out of the plate's edge,
	# UP ahead, DN aft. Its place is off flickr-rocbolt-51490945117 and commons-a10a-nmusaf-cockpit-3, the sector off
	# ipmsnl-eglin-cockpit-5, where the block is lost, within 0.3 in; the detents' angles and where their words lie are guessed.
	out, v, deep, r, turn = -2.3, 6.2, -0.5, 1.3, 0.54
	side = kit.Face(f.at(out * I, v * I, deep * I), f.up, f.normal)      # looks to starboard, ahead to its right
	a = np.linspace(0, np.pi, 41)
	m.solid("fixed", "flaps.sector", side, np.stack([np.cos(a), np.sin(a)], 1) * r * I, -0.56 * I, 0, "black", 0.4, foot=True)
	middle = side.at(0, 0, -0.4 * I)
	node = m.control("flaps", middle, "rotate", f.across, [[0, -turn], [1, 0], [2, turn]], positions=3, rest=0, grip=(side.at(0, 1.62 * I, -0.42 * I), 11))
	m.box(node, "flaps.arm", side.at(0, 1.25 * I, -0.42 * I), inches([0.2, 0.2, 0.05]), "black", axes=[side.across, side.up, side.normal])
	top = kit.Face(side.at(0, (r + 0.05) * I, -0.42 * I), f.across, f.up)
	m.solid(node, "flaps.block", top, kit.rectangle(0.46 * I, 0.62 * I, 2), 0, 0.44 * I, "knob", 1.0, foot=True)
	for k, word in ((-turn, "UP"), (0, "MVR"), (turn, "DN")):
		c, w = np.cos(k), -np.sin(k)
		m.text(word, kit.Face(side.at(w * (r + 0.005) * I, c * (r + 0.005) * I, -0.1 * I), f.across, f.up * c - f.normal * w), 0, 0, 0.075 * I)


# The right grip's end, off its one view: (ahead, up) from its middle, a corner ahead at its top, a round back
END = [(1.45, 1.12), (0.75, 1.32), (-0.1, 1.28), (-0.85, 0.95), (-1.32, 0.35), (-1.48, -0.4), (-1.36, -1.1), (-0.95, -1.6), (-0.1, -1.75), (0.75, -1.65), (1.25, -1.3), (1.42, -0.6), (1.5, 0.3)]


def right(m, node, own, ahead, f):
	# The F-15E's: a drum across the cockpit, its flat brown end turned in and up at the pilot, two ribbed tan switches and a black hat on it
	middle = own(0.0, 11.1, -15.0)
	tip = np.radians(24)
	normal = np.array([0, np.cos(tip), np.sin(tip)])
	face = toward(middle * I, (-1, 0, 0.0), (0, -np.sin(tip), np.cos(tip)), normal)
	face = face if face.up[2] > 0 else kit.Face(face.middle, -face.across, -face.up)
	q = kit.rounded(inches(END), [4, 0, 0, 0, 0, 0, 0, 0, 0, 0, 5, 0, 0], 4)
	q = smooth(q, 64)
	corner = np.array([1.45, 1.12]) * I
	lines = []
	for deep, k, drop in ((0.0, 0.95, 0), (0.07, 1.0, 0), (0.3, 1.0, 0), (0.34, 0.975, 0), (0.95, 0.965, 0.0), (1.0, 0.93, 0), (1.12, 0.93, 0), (1.17, 0.955, 0), (1.7, 0.9, 0.03), (2.1, 0.8, 0.05), (2.3, 0.6, 0.06)):
		p = face.ring(q * k, 0) + np.array([0, -deep, -drop]) * I
		lines.append(p)
	finish = lambda i, j: "steel" if i < 1 else "grip"
	for i, (a, b, how) in enumerate(((0, 1, "steel"), (1, 10, "grip"))):
		m.loft(node, f"throttle.right.{i}", np.array(lines[a:b + 1]), how, closed=True, inside=lines[5].mean(0), smooth=i == 1)
	m.cap(node, "throttle.right.end", lines[0], "worn", lines[5].mean(0))
	m.cap(node, "throttle.right.back", lines[-1], "grip", lines[5].mean(0), smooth=True)
	for i, (u, v) in enumerate(((1.18, 0.95), (1.28, 0.2), (-0.85, 0.42), (-1.1, -0.95), (0.85, -1.4), (-0.35, -0.1))):
		m.screw(node, f"throttle.right.screw.{i}", face, u * I, v * I, (0.1 if i < 5 else 0.07) * I, "screw" if i < 5 else "bronze")
	hat(m, "coolie", face, 0.02 * I, 0.55 * I, node, 7.0, 10)
	a = np.radians(np.linspace(-150, 60, 22))
	ring = np.concatenate([np.stack([np.cos(a), np.sin(a)], 1) * 0.5, np.stack([np.cos(a[::-1]), np.sin(a[::-1])], 1) * 0.47]) * I + inches([0.02, 0.55])
	for i in range(len(a) - 1):
		m.flat(node, f"throttle.right.arc.{i}", face, ring[[i, i + 1, -2 - i, -1 - i]], 0.3, "steel")
	for name, u, v, turn, springs in (("boat", 0.2, -0.55, 14, None), ("speedbrake", -0.52, -0.98, 14, [2])):
		g = face.moved(u * I, v * I, turn=turn)
		key = m.control(f"throttle_{name}", g.middle, "slide", g.across, [[0, -3.5], [1, 0], [2, 3.5]], parent=node, positions=3, rest=1, grip=(g.at(0, 0, 7), 10), **({"springs": springs} if springs else {}))
		m.solid(node, f"throttle.{name}.slot", g, kit.rectangle(1.05 * I, 0.42 * I, 2), -0.3, 0.4, "dark", 0.1)
		m.solid(key, f"throttle.{name}", g, kit.rectangle(0.68 * I, 0.56 * I, 2), 0.6, 5.0, "tan", 0.8, foot=True)
		for k in range(4):
			m.solid(key, f"throttle.{name}.rib.{k}", g, kit.rectangle(2.4, 0.54 * I, 0.5) + [(k - 1.5) * 4.2, 0], 4.8, 7.2, "tan", 0.7)
	castle(m, "microphone", face, 0.88 * I, -0.72 * I, node, 7.0, 6.5)
	# ahead, under the fingers: the slew control and the china hat
	fore = toward(middle * I + (np.array([-1.42, -0.75, -0.15])) * I, (0, 1, 0), (0, 0, 1), (-1, 0, 0))
	m.turned(node, "throttle.slew.seat", fore, 0, 0, [(0.36 * I, -2), (0.36 * I, 1.2), (0.3 * I, 2.0)], "black", 22)
	m.control("slew_vertical", fore.at(0, 0, 1), "rotate", fore.across, [[-1, 0.18], [0, 0], [1, -0.18]], parent=node, momentary=True, grip=(fore.at(0, 0, 10), 8))
	m.control("slew_lateral", fore.at(0, 0, 1), "rotate", fore.up, [[-1, -0.18], [0, 0], [1, 0.18]], parent="slew_vertical", momentary=True)
	m.turned("slew_lateral", "throttle.slew", fore, 0, 0, [(0.12 * I, 1), (0.12 * I, 4.0), (0.27 * I, 5.0), (0.28 * I, 6.8), (0.2 * I, 6.4)], "grip", 22)
	china = toward(middle * I + np.array([-1.36, -1.55, -0.2]) * I, (0, 1, 0), (0, 0, 1), (-1, 0, 0))
	key = m.control("throttle_china", china.middle, "slide", china.up, [[-1, -3.0], [0, 0], [1, 3.0]], parent=node, momentary=True, grip=(china.at(0, 0, 5), 8))
	m.solid(key, "throttle.china", china, kit.rectangle(0.5 * I, 0.62 * I, 3), -2, 6, "tan", 1.4)


def left(m, node, own, ahead, f):
	# The A-10A's: a rounded block of dark rubber, a groove round it, its button and small finger's switch ahead
	middle = own(0.0, 10.9, -17.45)
	rows = []
	for deep, w, d in ((0.0, 0.72, 0.72), (0.12, 0.93, 0.93), (0.35, 1.0, 1.0), (1.1, 1.02, 1.02), (1.14, 0.96, 0.96), (1.26, 0.96, 0.96), (1.3, 1.02, 1.02), (2.0, 0.98, 0.98), (2.35, 0.85, 0.85), (2.5, 0.6, 0.6)):
		rows.append((middle * I - np.array([0, deep, 0.02 * deep]) * I, (-1, 0, 0), (0, 0, 1), oval(1.12 * I * w, 1.5 * I * d, 2.9, 44)))
	p = np.array([c + q[:, :1] * np.asarray(a, float) + q[:, 1:2] * np.asarray(b, float) for c, a, b, q in rows])
	m.loft(node, "throttle.left", p, "rubber", closed=True)
	m.cap(node, "throttle.left.end", p[0], "rubber", p[4].mean(0), smooth=True)
	m.cap(node, "throttle.left.back", p[-1], "rubber", p[4].mean(0), smooth=True)
	fore = toward(middle * I + np.array([-1.13, -0.75, 0.75]) * I, (0, 1, 0), (0, 0, 1), (-1, 0, 0))
	button(m, "throttle_button", fore, 0, 0, node, 0.24 * I, 0.3 * I, "red")
	low = toward(middle * I + np.array([-1.13, -1.75, -0.3]) * I, (0, 1, 0), (0, 0, 1), (-1, 0, 0))
	key = m.control("throttle_pinky", low.middle, "slide", low.up, [[0, -3.5], [1, 0], [2, 3.5]], parent=node, positions=3, rest=1, grip=(low.at(0, 0, 5), 8))
	m.solid(key, "throttle.pinky", low, kit.rectangle(0.46 * I, 0.6 * I, 2), -2, 6, "tan", 1.2)


# --- the pedals ---------------------------------------------------------------------------------------
def pedals(m):
	"""Grey cast pads with a rounded top and five ribs, a lip under the foot, hung from the wells' roofs: ipmsnl-eglin-cockpit-12
	and 24 show their form; their place and travel are guessed from the wells' room."""
	s, b, w = 212.8, 7.3, 107.2
	m.joint("pedal_adjust", inches([s, 0, w]), None, "slide", (1, 0, 0), "cockpit.pedal_adjust", [[-1, -3.0 * I], [0, 0], [1, 3.0 * I]])
	m.controls["pedal_adjust"] = {"flown": True}
	outline = kit.rounded(inches([(2.35, -2.3), (2.3, 1.5), (1.45, 2.5), (-1.45, 2.5), (-2.3, 1.5), (-2.35, -2.3)]), [8, 20, 24, 24, 20, 8], 5)
	for side, word in SIDES:
		f = Frame(inches([s, side * b, w]), -22.0)
		node, toe = f"pedal_{word}", f"pedal_{word}_brake"
		m.joint(node, f((0, 0, 0)), "pedal_adjust", "slide", (-1, 0, 0), "cockpit.rudder", [[-1, -2.0 * I * side], [1, 2.0 * I * side]])
		m.joint(toe, f(inches((0, 0, -2.3))), node, "rotate", (0, -1, 0), f"cockpit.brake_{word}", [[0, 0], [1, 0.3]])
		m.controls[node] = m.controls[toe] = {"flown": True}
		face = toward(f((0, 0, 0)), ACROSS, f.way((0, 0, 1)), f.way((1, 0, 0)))
		m.solid(toe, f"pedal.{word}", face, outline, -0.3 * I, 0, "frame", 2.0, foot=True)
		for k in range(5):
			m.solid(toe, f"pedal.{word}.rib.{k}", face, kit.rectangle((3.5 - 0.42 * max(k - 2, 0)) * I, 0.13 * I, 1.2) + [0, (0.45 + 0.38 * k) * I], -0.4, 0.12 * I, "frame", 0.9)
		m.solid(toe, f"pedal.{word}.badge", face, kit.rounded(inches([(0.62, -0.95), (0.5, -0.1), (-0.5, -0.1), (-0.62, -0.95), (0, -1.25)]), 5), -0.4, 1.4, "frame", 0.7)
		for k in (0, 1):      # the stepped lip the sole stands on
			m.solid(node, f"pedal.{word}.lip.{k}", face, kit.rectangle(4.75 * I, 0.22 * I, 1.5) + [0, (-2.42 - 0.24 * k) * I], -0.4 * I, (0.7 + 0.45 * k) * I, "frame", 1.4, foot=True)
		for way in (1, -1):      # its cheeks, and the arms up to the shaft in the roof
			line = [f(inches(p)) / I for p in ((-0.1, way * 2.5, -2.5), (-0.55, way * 2.5, 0.3), (-1.4, way * 2.45, 3.2), (-2.6, way * 2.3, 8.4))]
			bar(m, f"pedal.{word}.arm.{way}", line, [1.5, 1.3, 1.0, 0.9], 0.2, "frame", ACROSS, node, 0.03)
		m.tube(node, f"pedal.{word}.shaft", [f(inches((-2.6, -2.8, 8.3))), f(inches((-2.6, 2.8, 8.3)))], 0.42 * I, "steel", columns=20)
		m.tube(node, f"pedal.{word}.rod", [f(inches((-0.5, 0, 0.4))), f(inches((-5.5, 0, 1.6)))], 0.26 * I, "steel", columns=14)


# --- the pull handles ------------------------------------------------------------------------------------
def straps(m):
	# Down the pedestal's two sides: the gear's other way of being let down, a white button in its head, and the pedals' adjuster
	f = panels.face(panels.FACTS["pedestal"])
	for name, u, words, finish in (("gear_auxiliary", -3.24, "AUX LG EXT", "case"), ("pedal_adjust_handle", 3.24, "PEDAL ADJ", "case")):
		g = f.moved(u * I, 2.05 * I, 0)
		node = m.control(name, g.middle, "slide", f.normal, [[0, 0], [1, (3.0 if u < 0 else 1.2) * I]], positions=2, rest=0, grip=(g.at(0, 0, 0.9 * I), 1.5 * I))
		line = smooth(np.array([(2.0, -0.1), (2.02, 0.6), (1.7, 0.92), (0.9, 0.98), (-0.9, 0.98), (-1.7, 0.92), (-2.02, 0.6), (-2.0, -0.1)]), 34, closed=False)
		p = np.array([g.at(0, v * I, o * I) / I for v, o in line])
		way = np.gradient(line, axis=0)
		over = np.array([f.up * -b + f.normal * a for a, b in way / np.linalg.norm(way, axis=1, keepdims=True)]) * -1
		bar(m, f"strap.{name}", p, 0.5, 0.2, "steel", over, node, 0.04)
		top = g.moved(0, 0, 1.085 * I)
		m.solid(node, f"strap.{name}.band", top, kit.rectangle(0.42 * I, 2.5 * I, 2), -0.3, 0.7, finish, 0.3)
		letters = [c for c in words]
		for i, c in enumerate(letters):
			if c != " ":
				m.text(c, top, 0, (len(letters) / 2 - 0.5 - i) * 0.225 * I, 0.15 * I, node, out=0.85)
		if u < 0:
			m.solid(node, f"strap.{name}.head", top, kit.rectangle(0.5 * I, 0.5 * I, 2) + [0, 1.62 * I], -3, 2.0, "steel", 0.8, foot=True)
			button(m, "gear_auxiliary_button", top.moved(0, 1.62 * I, 2.0), 0, 0, node, 0.14 * I, 0.12 * I, "white", collar=False)


def brake(m):
	# The emergency brake: a grey bar with a striped label, on an arm out of the plate ahead of the auxiliary lights
	f = panels.face(panels.FACTS["auxiliary_lights"])
	root, hand = np.array([232.2, -20.3, 115.0]), np.array([235.7, -19.7, 115.75])
	way = unit(hand - root)
	node = m.control("brake_emergency", root * I, "slide", way, [[0, 0], [1, 1.6 * I]], positions=2, rest=0, grip=(hand * I, 1.1 * I))
	m.tube("fixed", "brake.housing", inches([root - way * 1.2 + [0, 0, -0.4], root - way * 0.2, root + way * 0.7]), 0.42 * I, "case", columns=20)
	m.box("fixed", "brake.foot", inches(root + [0.1, 0, -0.75]), inches([0.75, 0.45, 0.7]), "case", bevel=3)
	m.tube(node, "brake.arm", inches([root - way * 0.4, hand - way * 0.2]), 0.2 * I, "steel_dark", columns=16)
	along = unit(np.array([0.72, 0.68, -0.12]))
	up = unit(np.array([0.35, -0.1, 0.93]))
	face = toward(hand * I, along, np.cross(up, along), up)
	m.solid(node, "brake.bar", face, kit.rounded(inches([(1.28, -0.34), (1.28, 0.34), (-1.28, 0.34), (-1.28, -0.34)]), 7), -0.34 * I, 0.3 * I, "case", 3.0, foot=True)
	low = face.moved(0, 0, 0.3 * I)
	for k in (1, -1):
		m.hazard(node, f"brake.stripe.{k}", low, kit.rectangle(2.2 * I, 0.13 * I) + [0, k * 0.185 * I], 0.15, pitch=8.0)
	m.solid(node, "brake.label", low, kit.rectangle(2.2 * I, 0.23 * I, 0.6), -0.2, 0.25, "black", 0.1)
	m.text("EMER BRAKE", low if low.across[1] > 0 else low.moved(turn=180), 0, 0, 0.14 * I, node, out=0.4)


def receiver(m):
	# The refuelling door's lever: a grey tongue on a black arm out of its slot beside the fuel panel, forward is shut
	f = panels.face(panels.FACTS["receptacle_door"])
	u, v = 2.38, 0.2
	turn = 0.5
	foot = f.at(u * I, v * I, -1.4 * I)
	node = m.control("receiver_door", foot, "rotate", f.across, [[0, 0], [1, 2 * turn]], positions=2, rest=0, grip=(f.at(u * I, (v + 0.75) * I, 1.5 * I), 14))
	c, s = np.cos(turn), np.sin(turn)
	on = lambda a, r: f.at(u * I, (v + a * c + r * s) * I, (-1.4 + r * c - a * s) * I) / I
	bar(m, "receiver.arm", [on(0, 0.7), on(0, 2.2), on(0.05, 2.9)], 0.5, 0.16, "black", f.across, node, 0.03)
	line = np.array([on(a, r) for a, r in ((0.62, 2.95), (0.45, 2.98), (0.1, 3.0), (-0.5, 2.98), (-1.05, 2.9), (-1.4, 2.8))])
	bar(m, "receiver.tongue", line, [0.55, 0.88, 0.96, 0.78, 0.56, 0.3], [0.3, 0.46, 0.5, 0.42, 0.32, 0.2], "knob", unit(on(0, 3) - on(0, 2)), node, 0.09)


def jettison(m):
	# The canopy's jettison: a black handle curving outboard from its red root over the striped plate
	f = panels.face(panels.FACTS["jettison_plate"])
	at = lambda u, v, o: f.at(u * I, v * I, o * I)
	node = m.control("canopy_jettison", at(-0.95, 3.1, 0.4), "slide", f.normal, [[0, 0], [1, 2.0 * I]], positions=2, rest=0, grip=(at(1.2, 3.05, 1.35), 1.3 * I))
	m.tube(node, "jettison.stem", [at(-0.95, 3.1, 0.2), at(-0.95, 3.1, 0.8)], 0.3 * I, "red", columns=20)
	line = smooth(np.array([at(-0.95, 3.1, 0.62), at(-0.72, 3.1, 1.12), at(0.1, 3.08, 1.32), at(1.3, 3.04, 1.36), at(2.4, 2.98, 1.26), at(2.95, 2.94, 1.1)]), 30, closed=False)
	m.tube(node, "jettison.handle", line, np.interp(np.linspace(0, 1, 30), [0, 0.12, 0.3, 0.9, 1], [0.3, 0.32, 0.4, 0.4, 0.3]) * I, "black", columns=24)
	top = f.moved(1.15 * I, 3.045 * I, 1.755 * I)
	m.solid(node, "jettison.band", top, kit.rectangle(2.5 * I, 0.36 * I, 2), -2.2, 0.35, "black", 0.3)
	m.text("CANOPY JETTISON", top, 0, 0, 0.17 * I, node, out=0.5)


def disengage(m):
	# A yellow ball on a bent grey lever along the starboard console's outer edge, what frees the canopy from its actuator (its name guessed)
	foot = np.array([249.4, 21.4, 113.2])
	node = m.control("canopy_disengage", foot * I, "rotate", (0, 1, 0), [[0, 0], [1, 0.7]], positions=2, rest=0, grip=(inches([244.6, 21.3, 114.1]), 12))
	bar(m, "disengage.lever", smooth(np.array([foot + [0.5, 0, -0.3], foot + [-0.6, 0, 0.75], [247.6, 21.4, 114.45], [245.0, 21.3, 114.15]]), 14, closed=False), np.interp(np.linspace(0, 1, 14), [0, 0.4, 1], [0.6, 0.55, 0.36]), 0.2, "plate", (0, 1, 0), node, 0.04)
	ball = [(np.sin(a) * 0.36 * I, -np.cos(a) * 0.36 * I) for a in np.linspace(0.3, np.pi - 0.02, 12)]
	m.turned(node, "disengage.ball", toward(inches([244.7, 21.3, 114.12]), (0, 1, 0), (0, 0, 1), (-1, 0, 0)), 0, 0, ball, "yellow", 22)
	m.box("fixed", "disengage.lug", inches(foot + [0.1, 0.28, -0.5]), inches([0.55, 0.12, 0.6]), "plate", bevel=2)
	m.tube("fixed", "disengage.pin", inches([foot + [0, -0.3, 0], foot + [0, 0.4, 0]]), 0.17 * I, "steel", columns=14)


# --- the air ducts under the sills ---------------------------------------------------------------------------
def ducts(m):
	"""To each side a louvred outlet, its valve and the black hose that feeds it, up under the canopy's sill: the outlet stands
	further ahead to starboard, on a run of tube wrapped in grey cloth."""
	for side, word, box in ((1, "right", 243.6), (-1, "left", 250.2)):
		at = lambda s, b, w: np.array([s, side * b, w])
		b, w = 18.1, 118.35
		# the outlet: a deep square mouth turned aft, in and down at the pilot, five vanes in it
		out = unit(np.array([0.5, -side * 0.8, -0.1]))
		f = toward(inches(at(box, b, w)), np.cross((0, 0, 1), out), (0, 0, 1), out)
		wide, tall = 3.3 * I, 3.9 * I
		m.frame("fixed", f"duct.outlet.{word}", f, kit.rectangle(wide, tall, 3), kit.rectangle(wide - 6, tall - 6, 2), -1.1 * I, 0, "black", -0.9 * I, 1.2, "dark")
		m.flat("fixed", f"duct.outlet.floor.{word}", f, kit.rectangle(wide - 5, tall - 5), -0.9 * I, "dark")
		m.flat("fixed", f"duct.outlet.back.{word}", kit.Face(f.middle, -f.across, f.up), kit.rectangle(wide, tall, 3), 1.1 * I, "black")
		for k in range(5):
			m.box("fixed", f"duct.vane.{word}.{k}", f.at((k - 2) * 0.53 * I, 0.55 * I, -0.35 * I), np.array([0.7, 1.1 * I, 0.42 * I]), "black", axes=[f.across, f.up, f.normal])
		for k in (0.75, -0.75):
			m.box("fixed", f"duct.bar.{word}.{k}", f.at(0, (0.55 + k * 1.5) * I, -0.12 * I), np.array([wide / 2 - 3, 1.3, 0.1 * I]), "black", axes=[f.across, f.up, f.normal])
		m.box("fixed", f"duct.bracket.{word}", inches(at(box, b + 0.55, w + 2.15)), inches([1.35, 0.5, 0.28]), "steel_dark", bevel=2)
		start = box + 1.2
		valve = 253.4 if side > 0 else 254.4
		line = smooth(np.array([at(start, b + 0.45, 118.85), at(start + 1.6, b + 0.55, 118.95), at(valve - 1.0, 18.65, 118.95), at(valve + 1.6, 18.65, 118.85), at(valve + 4.0, 18.6, 118.1), at(valve + 6.8, 18.9, 116.2), at(valve + 9.2, 19.6, 113.6), at(valve + 10.4, 19.9, 110.6)]), 60, closed=False)
		run = np.linspace(0, 1, 60)
		r = np.interp(line[:, 0], [start, start + 1.4, valve + 1.6, valve + 2.6, valve + 4.6, valve + 7.5], [0.8, 0.86, 0.9, 1.05, 1.4, 1.35])
		m.tube("fixed", f"duct.hose.{word}", inches(line), r * I, "seal", columns=26)
		place = lambda s: np.array([np.interp(s, line[:, 0], line[:, k]) for k in range(3)])
		def sleeve(name, a, c, wider, finish, columns=26):
			s = np.linspace(a, c, 7)
			p = np.array([place(x) for x in s])
			ends = np.interp(np.linspace(0, 1, 7), [0, 0.12, 0.88, 1], [-0.06, 0, 0, -0.06])
			m.tube("fixed", f"duct.{name}.{word}", inches(p), (np.interp(s, line[:, 0], r) + wider + ends) * I, finish, columns=columns, smooth=False)
		sleeve("valve", valve - 1.15, valve + 1.0, 0.24, "black")
		sleeve("valve.band.fore", valve - 1.3, valve - 1.0, 0.32, "steel_dark")
		sleeve("valve.band.aft", valve + 0.85, valve + 1.2, 0.32, "steel_dark")
		if side > 0:
			sleeve("wrap", start + 2.0, start + 5.4, 0.12, "quilt")
			sleeve("strap", start + 5.4, valve - 1.6, 0.07, "steel_dark")
		sleeve("tape", valve + 1.7, valve + 2.1, 0.1, "bronze")
		# its knob: under it to starboard, on its inner side to port
		p = place(valve)
		way = np.array([0, -0.25, -1.0]) if side > 0 else np.array([0, 0.97, -0.24])
		g = toward(inches(p + way * 1.05), (1, 0, 0), np.cross(way, (1, 0, 0)), way)
		knob = m.control(f"air_{word}", g.middle, "rotate", g.normal, [[0, 0], [1, 1.5]], smooth=True, rest=0.5, grip=(g.at(0, 0, 0.7 * I), 0.6 * I))
		m.turned("fixed", f"duct.knob.neck.{word}", g, 0, 0, [(0.4 * I, -0.2 * I), (0.4 * I, 0.25 * I)], "black", 22)
		m.turned(knob, f"duct.knob.{word}", g, 0, 0, [(0.5 * I, 0.2 * I), (0.5 * I, 0.62 * I)], "ivory", 26, smooth=False)
		m.turned(knob, f"duct.knob.cap.{word}", g, 0, 0, [(0.47 * I, 0.6 * I), (0.47 * I, 1.1 * I), (0.36 * I, 1.2 * I)] if side > 0 else [(0.44 * I, 0.6 * I), (0.42 * I, 0.7 * I), (0.3 * I, 0.74 * I)], "black" if side > 0 else "ivory", 26, smooth=False)


def build(m):
	stick(m)
	throttles(m)
	pedals(m)
	straps(m)
	brake(m)
	receiver(m)
	jettison(m)
	disengage(m)
	ducts(m)
