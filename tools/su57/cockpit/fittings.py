# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What is fixed to the cockpit's walls, sills, frames and floor: lamps on coiled cords, hoses, connectors, cable runs and
# their clips, brackets, bolts and rivets, and the parachute's box. The port sill's are cast from georgen-509-cockpit, the
# starboard lamp's form is the same photo's; the canopy bow's lock pockets are off zvezda-pilot-canopy-inside. The sills
# aft of the photos, what lies round the feet and behind the seat are guessed after the same practice.
# Millimetres. numpy only.
import numpy as np

from cockpit import kit
from cockpit.forms import SIDES, smooth, unit


# --- forms ------------------------------------------------------------------------
def faced(at, normal, up=(0, 0, 1.0)):
	# A face at a place, looking a given way
	normal, up = unit(normal), np.asarray(up, float)
	if abs(unit(up) @ normal) > 0.98:
		up = np.array([1.0, 0, 0])
	return kit.Face(at, np.cross(up, normal), np.cross(normal, np.cross(up, normal)))


def lathe(m, node, name, a, b, profile, finish, columns=18, smooth=False, top=None):
	# A round body along a line from a toward b: profile [(how far along, radius), ...], closed at both ends
	f = faced(a, np.asarray(b, float) - a)
	m.turned(node, name, f, 0, 0, [(r, o) for o, r in profile], finish, columns, top=top, smooth=smooth)
	m.cap(node, f"{name}.foot", f.ring(kit.circle(profile[0][1], columns), profile[0][0]), finish, f.at(0, 0, 1e4))
	return f


def spaced(line, step):
	# A smooth line through places, evenly spaced
	p = np.asarray(line, float)
	return smooth(p, max(int(np.linalg.norm(np.diff(p, axis=0), axis=1).sum() / step), 3), closed=False)


def ribbed(m, node, name, line, radius, finish="rubber", pitch=5.0, columns=12, deep=0.17):
	# A corrugated hose
	p = spaced(line, pitch / 4)
	m.tube(node, name, p, radius * np.where(np.arange(len(p)) % 4 < 2, 1.0, 1 - deep), finish, columns)


def cable(m, node, name, line, radius, finish, step=30.0, columns=9):
	m.tube(node, name, spaced(line, step), radius, finish, columns)


def coiled(m, node, name, line, radius, wire, pitch, finish="rubber", steps=13, columns=6):
	# A cord wound round a line, its turns `pitch` apart
	p = spaced(line, pitch / steps)
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	u = np.cross(way[0], np.eye(3)[np.argmin(np.abs(way[0]))])
	out = np.empty_like(p)
	for i in range(len(p)):
		u = unit(u - way[i] * (u @ way[i]))
		a = 2 * np.pi * i / steps
		out[i] = p[i] + radius * (np.cos(a) * u + np.sin(a) * np.cross(way[i], u))
	m.tube(node, name, out, wire, finish, columns)


def bent(m, node, name, line, side, wide, thick, finish):
	# A strip of sheet metal folded along a line of places, `side` the way across it; wide: one, or one a place
	p, side = np.asarray(line, float), unit(side)
	way = np.diff(p, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	n = np.cross(way, side)
	n /= np.linalg.norm(n, axis=1, keepdims=True)
	over = np.vstack([n[:1], n[:-1] + n[1:], n[-1:]])
	over /= np.maximum((over * np.vstack([n[:1], n[1:], n[-1:]])).sum(1), 0.3)[:, None]
	w = np.broadcast_to(np.asarray(wide, float), len(p))[:, None] / 2
	rows = np.stack([p + side * w + over * thick / 2, p - side * w + over * thick / 2, p - side * w - over * thick / 2, p + side * w - over * thick / 2], 1)
	m.loft(node, name, rows, finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", rows[0], finish, rows[1].mean(0))
	m.cap(node, f"{name}.b", rows[-1], finish, rows[-2].mean(0))


def bolt(m, node, name, face, u=0.0, v=0.0, radius=5.0, tall=3.4, finish="screw"):
	# A hexagon's head on its washer
	f = face.moved(u, v, 0, kit.hash_(name) % 60)
	m.turned(node, f"{name}.washer", f, 0, 0, [(radius * 1.45, -0.3), (radius * 1.45, 0.9)], finish, 14, smooth=False)
	m.solid(node, name, f, kit.circle(radius, 6), 0.7, 0.9 + tall, finish, 0.7)


def rivets(m, node, name, places, normals, radius=2.5, finish="wall"):
	# A row of domed heads
	for k, (p, n) in enumerate(zip(np.asarray(places, float), np.broadcast_to(np.asarray(normals, float), np.shape(places)))):
		m.turned(node, f"{name}.{k}", faced(p, n), 0, 0, [(radius, -0.3), (radius * 0.72, 0.9)], finish, 8)


def clip(m, node, name, at, way, radius, wall, finish="metal"):
	# A band round a cable and its tab, screwed down toward `wall`, a way
	at, way, wall = np.asarray(at, float), unit(way), np.asarray(wall, float)
	wall = unit(wall - way * (wall @ way))
	lathe(m, node, name, at - way * 4, at + way * 4, [(0, radius + 0.2), (0, radius + 1.1), (8, radius + 1.1), (8, radius + 0.2)], "rubber", 14)
	side = np.cross(way, wall)
	foot = at + wall * radius
	bent(m, node, f"{name}.tab", [foot + side * (radius * 0.4), foot + side * (radius + 13)], way, 8, 1.4, finish)
	m.screw(node, f"{name}.screw", faced(foot + side * (radius + 8) - wall * 0.7, -wall, way), 0, 0, 2.6)


def connector(m, node, name, a, b, radius):
	# A plug and its socket on a cable: a clamp with a screw, a knurled nut, the dark shell and the second nut
	a, b = np.asarray(a, float), np.asarray(b, float)
	way, long = unit(b - a), np.linalg.norm(b - a)
	at = lambda t: a + way * long * t
	lathe(m, node, f"{name}.boot", a - way * 16, a, [(0, radius * 0.5), (17, radius * 0.62)], "rubber", 12)
	lathe(m, node, f"{name}.clamp", at(0.0), b, [(0, radius * 0.8), (0, radius * 0.95), (long * 0.1, radius * 0.95), (long * 0.1, radius * 0.7), (long * 0.16, radius * 0.7)], "metal", 16)
	up = unit(np.cross(way, (0, 0, 1.0)))
	for s in (1, -1):
		m.box(node, f"{name}.ear.{s}", at(0.05) + np.array([0, 0, s * (radius + 1.5)]), (long * 0.045, 3.2, 3.0), "metal", np.array([way, up, np.cross(way, up)]), bevel=1.0)
	for k, (s, e, r, finish) in enumerate(((0.15, 0.42, 1.0, "metal"), (0.42, 0.72, 1.12, "steel_dark"), (0.72, 0.95, 1.05, "metal"))):
		n = 48 if finish == "metal" else 20
		f = faced(at(s), way)
		grip = 1 - (0.045 * (np.arange(n) % 2) if finish == "metal" else 0)      # its knurling
		ring = lambda k, o: f.ring(kit.circle(radius * r * k, n) * (np.ones(n) * grip)[:, None], o)
		span = long * (e - s)
		rows = [ring(0.9, 0), ring(1.0, 1.0), ring(1.0, span - 1.0), ring(0.9, span)]
		m.loft(node, f"{name}.nut.{k}", np.array(rows), finish, closed=True, smooth=False)
		m.cap(node, f"{name}.nut.{k}.a", rows[0], finish, at(1.5))
		m.cap(node, f"{name}.nut.{k}.b", rows[-1], finish, at(-1.0))


def stitches(m, node, name, line, normal, finish="thread", dash=4.2, gap=2.4, wide=0.9, up=0.25):
	# A row of stitches along a line of places lying on a cloth
	p, n = np.asarray(line, float), unit(normal)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	at = lambda t: np.array([np.interp(t, step, p[:, k]) for k in range(3)]).T
	for k, t in enumerate(np.arange(gap / 2, step[-1] - dash, dash + gap)):
		a, b = at(t) + n * up, at(t + dash) + n * up
		side = unit(np.cross(n, b - a)) * wide / 2
		m.cap(node, f"{name}.{k}", np.array([a - side, b - side, b + side, a + side]), finish, a - n * 100)


# --- the lamps on the sills ----------------------------------------------------------
def lamps(m):
	# Port: a barrel on a clamp, its ribbed end turned to dim it, a coiled cord looping up behind it. Starboard: a squarer body.
	base, tip = np.array([3936.0, -505, 793]), np.array([3954.0, -440, 784])
	way = unit(tip - base)
	lathe(m, "fixed", "fitting.lamp.left", base - way * 9, tip, [(0, 8), (2, 12.4), (31, 12.4), (31.6, 11.9), (32.4, 11.9), (33, 12.6), (47, 12.6), (49, 13.2)], "lamp", 28, smooth=True)
	dimmer(m, "left", base + way * 40, way, 14.6, 22)
	up = unit(np.cross(way, np.cross((0, 0, 1.0), way)))
	for s in (1, -1):      # the clamp's two cheeks, over the barrel to the wall
		side = unit(np.cross(way, up)) * s * 9.5
		bent(m, "fixed", f"fitting.lamp.cheek.left.{s}", [base + side + up * 6 + way * 20, base + side + up * 17 + way * 12, base + side * 0.8 + up * 20 - way * 6], np.cross(way, up), 4.0, 14, "lamp")
	pivot = base + up * 16 + way * 10
	side = unit(np.cross(way, up))
	lathe(m, "fixed", "fitting.lamp.pivot.left", pivot - side * 13, pivot + side * 13, [(0, 5.5), (1.5, 6.5), (24.5, 6.5), (26, 5.5)], "lamp", 18)
	m.screw("fixed", "fitting.lamp.pivot.screw.left", faced(pivot + side * 13, side), 0, 0, 4.2, "metal", 1.6)
	lathe(m, "fixed", "fitting.lamp.post.left", pivot - way * 8, pivot - way * 30, [(0, 6), (6, 7.5), (22, 7.5), (22, 11), (30, 11)], "lamp", 18)
	bolt(m, "fixed", "fitting.lamp.bolt.left", faced(pivot - way * 12 + up * 7, up), 0, 0, 4.0)
	cord = [(3916, -503, 812), (3914, -500, 822), (3908, -493, 840), (3902, -484, 847), (3902, -476, 836), (3912, -472, 805), (3922, -470, 778)]
	coiled(m, "fixed", "fitting.lamp.cord.left", cord, 6.2, 2.3, 5.2)
	lathe(m, "fixed", "fitting.lamp.tie.left", (3915, -502, 816), (3912, -498, 828), [(0, 9.2), (6, 9.2)], "webbing", 18)
	# the gusset under it, up from the sill's tread
	kit.wall(m, "fixed", "fitting.lamp.gusset", [(3957, -486, 727), (3931, -462, 727), (3936, -472, 752), (3950, -486, 752)], "wall", (4200, 200, 800), 2.2)
	# starboard: a box with round corners, clamped over its middle; where its twin stands
	base, tip = base * [1, -1, 1], tip * [1, -1, 1]
	way = unit(tip - base)
	f = faced(base - way * 10, way)
	m.solid("fixed", "fitting.lamp.right", f, kit.rectangle(31, 27, 8, 4), 0, 52, "lamp", 2.5, foot=True)
	for k, o in enumerate((18, 34)):      # the seams of the band the clamp holds
		m.solid("fixed", f"fitting.lamp.band.right.{k}", f, kit.rectangle(31.8, 27.8, 8.2, 4), o, o + 1.0, "wall", 0.3, foot=True)
	dimmer(m, "right", base + way * 42, way, 14.6, 20)
	up = unit(np.cross(way, np.cross((0, 0, 1.0), way)))
	pivot = base + up * 20 + way * 14
	side = unit(np.cross(way, up))
	lathe(m, "fixed", "fitting.lamp.pivot.right", pivot - side * 13, pivot + side * 13, [(0, 9), (1.2, 10), (8, 10), (8, 7.5), (18, 7.5), (18, 10), (24.8, 10), (26, 9)], "lamp", 22)
	m.turned("fixed", "fitting.lamp.bush.right", faced(pivot + side * 13, side), 0, 0, [(6, -0.5), (6, 1.2), (4, 1.2), (3.6, 0.2)], "metal", 18, top="dark", smooth=False)
	lathe(m, "fixed", "fitting.lamp.post.right", pivot - way * 6, pivot - way * 32, [(0, 6), (6, 8), (15, 8), (15, 11), (25, 11), (25, 8), (32, 8)], "lamp", 20)
	bolt(m, "fixed", "fitting.lamp.bolt.right", faced(pivot - way * 18 + up * 10.5, up), 0, 0, 3.8)
	cord = [(3918, 503, 806), (3908, 497, 826), (3900, 486, 836), (3898, 474, 830), (3906, 464, 812), (3918, 458, 798)]
	coiled(m, "fixed", "fitting.lamp.cord.right", cord, 6.0, 2.4, 5.6, "hose")


def dimmer(m, word, at, way, radius, tall):
	# The lamp's ribbed end: a ring of flutes round a sunk face, lettered; its words are guessed
	f = faced(at, way)
	n = 72
	grip = 1 - 0.06 * (np.arange(n) % 4 >= 2)
	rows = [f.ring(kit.circle(radius * 0.94, n), 0), f.ring(kit.circle(radius, n) * grip[:, None], 1.5), f.ring(kit.circle(radius, n) * grip[:, None], tall - 2), f.ring(kit.circle(radius * 0.9, n), tall), f.ring(kit.circle(radius * 0.8, n), tall), f.ring(kit.circle(radius * 0.78, n), tall - 1.5)]
	m.loft("fixed", f"fitting.lamp.dimmer.{word}", np.array(rows), "black", closed=True, inside=f.at(0, 0, tall / 2), smooth=False)
	m.cap("fixed", f"fitting.lamp.dimmer.face.{word}", rows[-1], "black", f.at(0, 0, -1000))
	m.cap("fixed", f"fitting.lamp.dimmer.foot.{word}", rows[0], "black", f.at(0, 0, 1000))
	from cockpit import panels
	panels.rows(m, f, "fixed", 0, 0, "ЯРЧЕ\nКРАСН", 3.6, out=tall - 1.3)


# --- the port sill's connector and hose, and their like to starboard ----------------------
def runs(m, half):
	# half(station, height): how far out the wall stands there
	for side, word in SIDES:
		out = lambda s, z, off: np.array([s, side * (float(half(s, z)) - off), z])
		hose = [out(s, z, off) for s, z, off in ((4064, 764, 9), (4030, 768, 9), (3990, 768, 9), (3950, 766, 9), (3905, 762, 9), (3866, 752, 9))]
		ribbed(m, "fixed", f"fitting.hose.{word}", hose, 6.0, pitch=4.6)
		a, b = out(4013, 743, 13), out(3943, 743, 14)
		connector(m, "fixed", f"fitting.connector.{word}", a, b, 8.6)
		lead = [a - unit(b - a) * 12, a - unit(b - a) * 24, out(4058, 744, 11), out(4082, 740, 8)]
		cable(m, "fixed", f"fitting.lead.{word}", lead, 4.0, "rubber", 7, 10)
		cable(m, "fixed", f"fitting.lead.fore.{word}", [b, b + unit(b - a) * 14, out(3905, 742, 12), out(3862, 742, 12)], 4.0, "tan", 7, 10)
		# the plate that holds the plug: a D with the hole it passes through, folded to the tread
		f = faced(out(3979, 746, 16), (1.0, 0, 0))
		m.solid("fixed", f"fitting.plate.{word}", f, kit.rounded([(16, -20), (16, 12), (6, 24), (-10, 24), (-16, 14), (-16, -20)], 7), -1.2, 1.2, "wall", 0.4, foot=True)
		for k, s in enumerate((4024, 3962)):
			clip(m, "fixed", f"fitting.clip.{word}.{k}", out(s, 768, 9), (1, 0, 0), 6.0, (0, side, 0.2))


def studs(m, wall):
	# Bolts through the sill's tread, spaced as on the exhibit's, and the cable run clipped under its inner edge.
	# wall(station, strip, share across it) -> (a place on it, the way it looks), starboard
	for side, word in SIDES:
		q = np.array([1, side, 1])
		for k, s in enumerate((4074, 4156, 4238, 4320, 4402, 4484, 4566, 4648)):
			p, n = wall(s, 2, 0.62)
			bolt(m, "fixed", f"fitting.stud.{word}.{k}", faced(p * q, n * q), 0, 0, 4.6, 3.0, "wall")
		run = [wall(s, 4, 0.10) for s in np.linspace(4170 if side < 0 else 4478, 4730, 15)]
		line = [(p + n * 8) * q for p, n in run]
		cable(m, "fixed", f"fitting.cable.{word}", line, 5.4, "rubber", 25, 10)
		cable(m, "fixed", f"fitting.cable.thin.{word}", [(p + n * 6) * q - [0, 0, 11] for p, n in run], 3.0, "hose", 25, 8)
		for k, i in enumerate((1, 4, 7, 10, 13)):
			clip(m, "fixed", f"fitting.cable.clip.{word}.{k}", line[i], np.subtract(line[i + 1], line[i]), 5.4, run[i][1] * q * -1)


def covers(m, wall):
	# What closes the walls over the consoles: screwed covers with their lettered plates, a socket for the helmet's lead, and a
	# stiffener between; the exhibit shows plain screwed plate there, their places and words are guessed
	for side, word, items in ((-1, "left", ((4190, 150, "ЩИТОК\nПРЕДОХР"), (4392, 120, None), (4560, 130, "БОРТ\nСЕТЬ"))), (1, "right", ((4540, 130, "РАЗЪЕМ\nНСЦ"),))):
		q = np.array([1, side, 1])
		for k, (s, long, words) in enumerate(items):
			p, n = wall(s, 4, 0.58)
			f = faced(p * q, n * q)
			name = f"fitting.cover.{word}.{k}"
			m.solid("fixed", name, f, kit.rectangle(long, 52, 6), -0.6, 1.8, "wall", 0.6)
			for u in (-long / 2 + 7, 0, long / 2 - 7):
				for v in (-20, 20):
					m.screw("fixed", f"{name}.screw.{u}.{v}", f.moved(0, 0, 1.8), u, v, 2.8)
			if words:
				m.solid("fixed", f"{name}.plate", f, kit.rectangle(44, 15, 1.5) + [-long * 0.18, 0], 1.5, 2.6, "black", 0.3)
				from cockpit import panels
				panels.rows(m, f, "fixed", -long * 0.18, 0, words, 3.6, out=2.8)
			if words is None or side > 0:      # a round socket under its cap, on a chain
				u = long * 0.24
				m.turned("fixed", f"{name}.socket", f, u, 0, [(17, 1.0), (17, 4), (14, 5), (14, 10), (11, 10.6), (10.4, 5)], "metal", 28, top="dark", smooth=False)
				for a in (45, 135, 225, 315):
					m.screw("fixed", f"{name}.socket.screw.{a}", f.moved(0, 0, 4), u + 15.6 * np.cos(np.radians(a)), 15.6 * np.sin(np.radians(a)), 1.7)
				m.turned("fixed", f"{name}.cap", f, u - 34, -6, [(13, 1.6), (13, 7), (11.6, 8.4)], "black", 26, smooth=False)
				chain = [f.at(u - 13, 0, 6), f.at(u - 17, -10, 6), f.at(u - 22, -8, 7)]
				cable(m, "fixed", f"{name}.chain", chain, 0.9, "metal", 3, 6)
		for k, s in enumerate((4100, 4300, 4470, 4650) if side < 0 else (4468, 4636)):
			line = [(p + n * 2.4) * q for p, n in (wall(s, 4, x) for x in (0.22, 0.6, 0.98))]
			bent(m, "fixed", f"fitting.stiffener.{word}.{k}", line, (1.0, 0, 0), 16, 5, "wall")
			spots = [((p + n * 5) * q + [o, 0, 0], n * q) for x in (0.3, 0.45, 0.6, 0.75, 0.9) for p, n in (wall(s, 4, x),) for o in (-5, 5)]
			rivets(m, "fixed", f"fitting.stiffener.rivet.{word}.{k}", [p for p, _ in spots], [n for _, n in spots], 1.9)


def boxes(m):
	# The black units let into the consoles aft: the exhibit's starboard one is dark, split in two by an upright line, with white
	# marks and a small square key at its left. Its doors, latches and slots, and the whole of the port one, are guessed
	from cockpit import panels
	f = panels.face(panels.FACTS["starboard_console"])
	for k, (a, b) in enumerate(((29, 94), (-43, 26))):
		name = f"fitting.unit.right.{k}"
		door = kit.rounded([(b, -406), (b, -286), (a, -286), (a, -406)], 3)
		m.solid("fixed", name, f, door, 2.0, 6.5, "black", 1.0)
		m.tube("fixed", f"{name}.hinge", [f.at(a + 2, -407, 5), f.at(b - 2, -407, 5)], 2.6, "steel_dark", columns=10)
		u = (a + b) / 2
		for r in range(6):
			m.flat("fixed", f"{name}.slot.{r}", f, kit.rectangle(46, 2.2, 1) + [u, -386 + 7 * r], 6.6, "dark")
		m.turned("fixed", f"{name}.latch", f, u, -298, [(7.5, 6), (7.5, 8), (6.2, 9.4)], "steel", 24, smooth=False)
		m.solid("fixed", f"{name}.latch.bar", f, kit.rectangle(11, 2.6, 1) + [u, -298], 9, 11.4, "steel_dark", 0.6)
		for x in (a + 5, b - 5):
			m.screw("fixed", f"{name}.screw.{x}", f.moved(0, 0, 6.5), x, -291, 2.2)
	m.solid("fixed", "fitting.unit.right.button", f, kit.rectangle(13, 13, 1.5) + [80, -326], 6, 9, "dark", 1.0)
	m.mark([[(0, -4), (0, 4)], [(-3, 14), (3, 14)]], f.moved(86, -308, 6.6), 3.4)
	panels.rows(m, f, "fixed", 61, -346, "РЕГ", 3.2, out=6.7)
	panels.rows(m, f, "fixed", -8, -336, "НОСИТЕЛЬ", 3.2, out=6.7)
	f = panels.face(panels.FACTS["port_console"])
	lid = kit.rounded([(38, -396), (38, -274), (-106, -274), (-106, -396)], 5)
	m.solid("fixed", "fitting.unit.left", f, lid, 2.0, 7.5, "black", 1.4)
	for k, x in enumerate((-88, -34, 20)):
		m.tube("fixed", f"fitting.unit.left.hinge.{k}", [f.at(x - 13, -398, 5), f.at(x + 13, -398, 5)], 3.0, "steel_dark", columns=10)
	for k in range(4):
		m.solid("fixed", f"fitting.unit.left.rib.{k}", f, kit.rectangle(118, 5, 2) + [-34, -384 + 17 * k], 7, 9.6, "black", 1.0)
	for k, x in enumerate((-90, 22)):
		m.turned("fixed", f"fitting.unit.left.latch.{k}", f, x, -290, [(8.5, 7), (8.5, 9), (7, 10.6)], "steel", 24, smooth=False)
		m.solid("fixed", f"fitting.unit.left.latch.bar.{k}", f, kit.rectangle(12.5, 2.8, 1) + [x, -290], 10, 12.6, "steel_dark", 0.6)
	panels.rows(m, f, "fixed", -34, -294, "БОРТОВАЯ ДОКУМЕНТАЦИЯ", 3.4, out=7.8)
	# before it, as a flight film shows the port console aft of the throttle: four square keys side by side in a black frame, two
	# red covers in a row ahead of them and a small lettered plate beside those. Their places are read by eye, the words guessed
	frame = f.moved(-4, -122)
	m.solid("fixed", "fitting.keys.frame", frame, kit.rounded([(46, -12), (46, 12), (-46, 12), (-46, -12)], 2.5), -0.5, 5.0, "black", 1.0)
	for k in range(4):
		at = frame.moved(-33 + 22 * k, 0, 5.0)
		m.solid("fixed", f"fitting.keys.{k}", at, kit.rectangle(18, 17, 1.5), -0.5, 3.4, "key", 1.2)
		m.frame("fixed", f"fitting.keys.rim.{k}", at, kit.rectangle(14.5, 13.5, 1), kit.rectangle(10.5, 9.5, 0.8), 3.2, 4.0, "worn")
		m.flat("fixed", f"fitting.keys.face.{k}", at, kit.rectangle(10.6, 9.6, 0.8), 3.45, "dark")
		m.flat("fixed", f"fitting.keys.dot.{k}", at, kit.circle(1.1, 10), 3.6, "white")
	for k, v in enumerate((-86, -50)):
		at = f.moved(-52, v)
		m.solid("fixed", f"fitting.cover.red.base.{k}", at, kit.rectangle(27, 31, 2), -0.5, 2.0, "black", 0.6)
		m.solid("fixed", f"fitting.cover.red.{k}", at, kit.rectangle(20, 26, 2), 1.6, 15, "red", 2.4)
		for x in (-11.6, 11.6):
			m.solid("fixed", f"fitting.cover.red.ear.{k}.{x}", at, kit.rectangle(2.2, 6.5, 0.6) + [x, 10], 1.8, 9, "metal", 0.4)
		m.tube("fixed", f"fitting.cover.red.pin.{k}", [at.at(-13, 10, 6.4), at.at(13, 10, 6.4)], 1.3, "steel", columns=8)
	plate = f.moved(2, -62)
	m.solid("fixed", "fitting.plate.words", plate, kit.rounded([(32, -34), (32, 30), (-32, 30), (-32, -34)], 3), -0.5, 1.8, "panel", 0.5)
	for u, v in ((27, -29), (27, 25), (-27, 25), (-27, -29)):
		m.screw("fixed", f"fitting.plate.words.screw.{u}.{v}", plate.moved(0, 0, 1.8), u, v, 2.3)
	m.solid("fixed", "fitting.plate.words.block", plate, kit.rectangle(15, 13, 1.5) + [-14, -14], 1.6, 8, "black", 1.2)
	for u, v, words in ((-13, 12, "КОНТР\nЛАМП"), (13, 12, "РЕЗЕРВ\nПИТ"), (12, -14, "СНЯТ")):
		panels.rows(m, plate, "fixed", u, v, words, 2.8, out=2.0)
	m.mark([[(-27, 1), (27, 1)], [(0, 1), (0, 24)]], plate.moved(0, 0, 1.95), 1.0)


# --- the parachute's box ----------------------------------------------------------------
def parachute(m):
	# Its lettered face runs along the sill's edge: a yellow button at the barrel's end lets it go, one sunk in the flared tube
	# streams it. Its four corners and both buttons are cast on that face
	f = kit.Face((3867, -441, 755), (-0.918, 0.397, 0), (0, 0, 1.0))
	aft = -f.across
	m.solid("fixed", "fitting.box", f, kit.rounded([(18, -26), (18, 27), (-14, 27), (-18, 23), (-18, -26)], 2.5), -40, 0, "panel", 1.8, foot=True)
	for u, v in ((14.5, -22.5), (14.5, 23.5), (-14.5, -22.5)):
		m.screw("fixed", f"fitting.box.screw.{u}.{v}", f, u, v, 1.7, "panel", 0.5)
	arrow = [[(-0.42, 0), (0.35, 0.5), (0.35, -0.5), (-0.42, 0)]]
	for words, v in (("СБРОС", 17.5), ("ВЫПУСК", -17.0)):
		m.text(words, f, 3.4, v, 4.0)
		m.mark(arrow, f.moved(-14.2, v), 4.0)
	m.text("ТП", f, 0, 1.5, 5.6)
	# the barrel over it, running on forward under the shield, and its yellow button
	barrel = kit.Face(f.at(-19, 20, -13), f.normal, f.up)
	barrel = barrel if barrel.normal @ aft > 0 else kit.Face(barrel.middle, -barrel.across, barrel.up)
	m.solid("fixed", "fitting.box.barrel", barrel, kit.rounded([(10, -12), (10, 4), (6, 11), (-6, 11), (-10, 4), (-10, -12)], 5), -86, 2, "panel", 1.5, foot=True)
	m.solid("fixed", "fitting.box.saddle", barrel, kit.rounded([(12, -12), (12, 6), (7, 13), (-7, 13), (-12, 6), (-12, -12)], 5), -48, -26, "panel", 1.0, foot=True)
	m.turned("fixed", "fitting.box.bezel", barrel, 0, 0.5, [(8.4, 1.5), (8.4, 3.0), (7.2, 3.0), (7.0, 1.0)], "panel_light", 24, top="dark", smooth=False)
	m.control("parachute_release", barrel.at(0, 0.5, 2), "slide", barrel.normal, [[0, 0], [1, -1.6]], momentary=True, grip=(barrel.at(0, 0.5, 4), 7.0))
	m.turned("parachute_release", "button.parachute_release", barrel, 0, 0.5, [(6.6, 0.5), (6.6, 3.4), (5.6, 4.2)], "yellow", 24)
	# the tube: flared, looking aft, its button deep inside it
	tube = barrel.moved(-3, -36, 0)
	m.loft("fixed", "fitting.box.tube", np.array([tube.ring(kit.circle(r, 28), o) for r, o in ((10.5, -4), (10.5, 3), (12.0, 4), (12.0, 9), (11.0, 11), (11.4, 17), (13.2, 24), (13.6, 26), (12.4, 26), (10.6, 18), (9.8, 6))]), "panel", closed=True, inside=tube.at(0, 0, -200), smooth=False)
	m.cap("fixed", "fitting.box.tube.floor", tube.ring(kit.circle(9.8, 28), 6), "dark", tube.at(0, 0, -200))
	m.turned("fixed", "fitting.box.tube.collar", tube, 0, 0, [(8.0, 6), (8.0, 9), (7.0, 9.6), (6.2, 9.6), (6.0, 7)], "black", 24, top="dark", smooth=False)
	m.control("parachute_deploy", tube.at(0, 0, 7), "slide", tube.normal, [[0, 0], [1, -1.6]], momentary=True, grip=(tube.at(0, 0, 11), 8.0))
	m.turned("parachute_deploy", "button.parachute_deploy", tube, 0, 0, [(5.4, 6.2), (5.4, 11), (4.4, 12)], "panel_light", 20)
	# its leg, folded over the sill's edge and screwed to the band below
	foot = f.at(13, -26, -2)
	bent(m, "fixed", "fitting.box.leg", [foot + [0, 0, 6], foot, foot + f.normal * 6 + [0, 0, -5], foot + f.normal * 5 + [0, 0, -30]], f.across, [15, 15, 15, 11], 2.0, "panel")
	m.screw("fixed", "fitting.box.leg.screw", faced(foot + f.normal * 6.1 + [0, 0, -20], f.normal), 0, 0, 3.4)


# --- the arch and the canopy's frame ----------------------------------------------------
def tabs(m, web, eye):
	# On the windscreen's arch: two rows of rivets between its screws, and two folded tabs with a hole where 509 has them.
	# web(share up it, share across it) -> (a place on it, the way it looks), starboard
	for side, word in SIDES:
		q = np.array([1, side, 1])
		for row, k in enumerate((0.13, 0.62)):
			t = np.linspace(0.05, 0.96, 34)
			spots = [web(x, k) for x in t]
			rivets(m, "fixed", f"fitting.arch.rivet.{word}.{row}", [p * q for p, _ in spots], [n * q for _, n in spots], 1.9)
		p, n = web(0.70, 0.3)
		p, n = p * q, n * q
		ahead = unit(np.array([1.0, 0, 0]) - n * n[0])
		along = np.cross(n, ahead)
		bent(m, "fixed", f"fitting.arch.tab.{word}", [p - ahead * 12 + n * 0.8, p + n * 0.8, p + ahead * 4 + n * 4, p + ahead * 8 + n * 17], along, 17, 1.6, "wall")
		m.flat("fixed", f"fitting.arch.tab.hole.{word}", faced(p + ahead * 6.0 + n * 10 - unit(np.cross(along, ahead * 4 + n * 13)) * 0.0, n * 0.3 - ahead, along), kit.circle(2.6, 12), 1.4, "dark")
		m.screw("fixed", f"fitting.arch.tab.screw.{word}", faced(p - ahead * 6 + n * 1.6, n, along), 0, 0, 2.6)


def pockets(m, node, web):
	# The canopy bow's lock recesses, black and round-ended, five either side, with the hook each takes; the bow's rivets
	for side, word in SIDES:
		q = np.array([1, side, 1])
		for k, x in enumerate((0.10, 0.27, 0.44, 0.61, 0.78)):
			(p, n), (up, _) = web(x, 0.45), web(x + 0.02, 0.45)
			f = faced(p * q, n * q, (up - p) * q)
			outer, inner = kit.rectangle(20, 44, 9, 5), kit.rectangle(15.5, 39.5, 7, 5)
			m.frame(node, f"fitting.pocket.{word}.{k}", f, outer, inner, -0.8, 1.3, "wall", 0.25, 0.5, "dark")
			m.flat(node, f"fitting.pocket.floor.{word}.{k}", f, kit.rectangle(16, 40, 7, 5), 0.35, "dark")
			m.solid(node, f"fitting.pocket.hook.{word}.{k}", f, kit.rounded([(3.4, -13), (3.4, 10), (-3.4, 13), (-3.4, -13)], 2), 0.3, 2.6, "steel_dark", 0.8)
		for row, k in enumerate((0.24, 0.66)):
			spots = [web(x, k) for x in np.linspace(0.03, 0.95, 30)]
			rivets(m, node, f"fitting.bow.rivet.{word}.{row}", [p * q for p, _ in spots], [n * q for _, n in spots], 1.9)


def beside(m):
	# The shelves aft of the consoles, beside the seat: a screwed cover either side, slots by its foot, a capped socket and a
	# conduit along the wall. No photo sees them clear of dust covers; guessed
	from cockpit import panels
	for side, word, words in ((-1, "left", "НАЗЕМНОЕ\nПИТАНИЕ"), (1, "right", "НАДДУВ\nКАБИНЫ")):
		f = faced((4590, side * 358, 578.7), unit((0, -side * 2.0, 3.0)), unit((0, side * 3.0, 2.0)))
		name = f"fitting.beside.{word}"
		m.solid("fixed", name, f, kit.rectangle(214, 128, 6), -0.6, 1.8, "wall", 0.6)
		for u in (-99, -33, 33, 99):
			for v in (-56, 56):
				m.screw("fixed", f"{name}.screw.{u}.{v}", f.moved(0, 0, 1.8), u, v, 2.8)
		way = side * (1 if (f.across[0] > 0) == (side > 0) else -1)      # toward the nose
		m.solid("fixed", f"{name}.lid", f, kit.rectangle(86, 74, 8) + [-way * 44, 4], 1.6, 7, "panel", 1.6)
		for k in range(5):
			m.solid("fixed", f"{name}.rib.{k}", f, kit.rectangle(60, 3.4, 1.5) + [-way * 44, -16 + 9 * k], 6.8, 8.6, "panel", 0.8)
		m.turned("fixed", f"{name}.latch", f, -way * 44, 32, [(6.5, 6.5), (6.5, 8.6), (5.4, 9.8)], "steel", 22, smooth=False)
		m.solid("fixed", f"{name}.latch.bar", f, kit.rectangle(9.5, 2.4, 0.8) + [-way * 44, 32], 9.4, 11.6, "steel_dark", 0.5)
		m.solid("fixed", f"{name}.plate", f, kit.rectangle(44, 16, 1.5) + [way * 52, 34], 1.5, 2.6, "black", 0.3)
		panels.rows(m, f, "fixed", way * 52, 34, words, 3.6, out=2.8)
		m.turned("fixed", f"{name}.socket", f, way * 52, -6, [(21, 1.0), (21, 4), (18, 5), (18, 12), (16.6, 13.4), (4, 13.8)], "metal", 32, smooth=False)
		m.solid("fixed", f"{name}.socket.bar", f, kit.rectangle(26, 5, 2) + [way * 52, -6], 13, 18, "steel_dark", 1.0)
		for a in (45, 135, 225, 315):
			m.screw("fixed", f"{name}.socket.screw.{a}", f.moved(0, 0, 4), way * 52 + 19.4 * np.cos(np.radians(a)), -6 + 19.4 * np.sin(np.radians(a)), 1.6)
		line = [f.at(u, 76, 8) for u in np.linspace(-150, 150, 9)]
		cable(m, "fixed", f"{name}.conduit", line, 6.0, "rubber", 12, 10)
		cable(m, "fixed", f"{name}.conduit.thin", [p + f.normal * 1.0 - f.up * 10 for p in line], 3.4, "hose", 12, 8)
		for k in (1, 4, 7):
			clip(m, "fixed", f"{name}.conduit.clip.{k}", line[k], line[k + 1] - line[k], 6.0, f.normal * -1)


def gusset(m, node, bow, rail):
	# The strap riveted over the joint of the canopy's bow and its side rail; guessed
	for side, word in SIDES:
		q = np.array([1, side, 1])
		shares = np.linspace(0.1, 0.93, 9)
		grid = [[web(x, k) for web, x in ((bow, 0.022), (bow, 0.002), (rail, 0.004), (rail, 0.045))] for k in shares]
		p, n = np.array([[(p + n * 1.8) * q for p, n in row] for row in grid]), np.array([[n * q for _, n in row] for row in grid])
		m.loft(node, f"fitting.gusset.{word}", p, "wall", inside=p[4, 1] - n[4, 1] * 300, smooth=False)
		rim = lambda a: np.concatenate([a[0], a[1:, -1], a[-1, -2::-1], a[-2:0:-1, 0]])
		m.loft(node, f"fitting.gusset.edge.{word}", np.array([rim(p), rim(p - n * 3.5)]), "wall", closed=True, smooth=False)
		spots = [(p[k, j] * (1 - o) + p[k, j + 1] * o, n[k, j]) for k in (1, 3, 5, 7) for j, o in ((0, 0.3), (2, 0.7))]
		rivets(m, node, f"fitting.gusset.rivet.{word}", [a for a, _ in spots], [b for _, b in spots], 2.2)


def hood(m, node, side_, inside):
	# The canopy's sides and hood: a row of rivets along the glass, three frames across the hood, a hose with a tee along one
	# side_(share along, share up) and inside(station, turn's share) -> (a place, the way it looks), starboard
	for side, word in SIDES:
		q = np.array([1, side, 1])
		spots = [side_(x, 0.5) for x in np.linspace(0.05, 0.97, 24)]
		rivets(m, node, f"fitting.side.rivet.{word}", [p * q for p, _ in spots], [n * q for _, n in spots], 2.0)
		for k, s in enumerate((5080, 5200, 5330)):
			ring = [inside(s, t) for t in np.linspace(0.0, 1.0, 13)]
			line = [(p + n * 5) * q for p, n in ring]
			way = np.array([1.0, 0, 0])
			bent(m, node, f"fitting.hood.frame.{word}.{k}", line, way, 26, 10, "wall")
			spots = [((p + n * 10.2) * q + way * o, n * q) for p, n in ring[1:-1] for o in (-8, 8)]
			rivets(m, node, f"fitting.hood.rivet.{word}.{k}", [p for p, _ in spots], [n for _, n in spots], 2.0)
		line = [(p + n * 16) * q for p, n in (inside(s, 0.8) for s in np.linspace(5070, 5380, 9))]
		ribbed(m, node, f"fitting.hood.hose.{word}", line, 7.0, pitch=10.0, columns=9)


# --- behind the seat and round the feet ----------------------------------------------------
def bulkhead(m, lean, step):
	# Stiffeners up the bulkhead with their rivets, a box of electrics with its plugs, and the hoses and looms that rise by the
	# seat's rails; all guessed
	n = unit((-1.0, 0, 0.262))
	at = lambda y, z, off=0.0: np.array([lean(z), y, z]) + n * off
	for side, word in SIDES:
		for k, y in enumerate((205, 300, 395)):
			top = 930 - 22 * k
			bent(m, "fixed", f"fitting.bulkhead.stiffener.{word}.{k}", [at(side * y, step + 6, 5), at(side * y, top, 5)], (0, 1.0, 0), 22, 10, "wall")
			spots = [at(side * y + o, z, 10.2) for z in np.arange(step + 30, top - 10, 44) for o in (-7, 7)]
			rivets(m, "fixed", f"fitting.bulkhead.rivet.{word}.{k}", spots, n, 2.2)
		bent(m, "fixed", f"fitting.bulkhead.beam.{word}", [at(side * 170, 716, 11), at(side * 455, 716, 11)], (0, 0, 1.0), 34, 8, "wall")
		for k, (y, r, finish) in enumerate(((172, 7.5, "rubber"), (228, 5.0, "hose"), (240, 4.0, "rubber"), (251, 4.0, "tan"))):
			line = [at(side * y, z, 14 + r) for z in (step + 12, 600, 700, 800, 900)] + [at(side * (y - 14), 958, 22 + r)]
			cable(m, "fixed", f"fitting.bulkhead.loom.{word}.{k}", line, r, finish)
		for k, z in enumerate((580, 680, 780, 880)):
			m.box("fixed", f"fitting.bulkhead.strap.{word}.{k}", at(side * 239, z, 19), (6.5, 22, 5), "steel_dark", np.array([n, (0, 1.0, 0), np.cross(n, (0, 1.0, 0))]), bevel=2)
	f = faced(at(-348, 812, 11), n)
	m.solid("fixed", "fitting.bulkhead.box", f, kit.rectangle(74, 112, 4), -4, 42, "black", 3.0)
	for u, v in ((-30, 49), (30, 49), (-30, -49), (30, -49)):
		m.screw("fixed", f"fitting.bulkhead.box.screw.{u}.{v}", f.moved(0, 0, 42), u, v, 3.0)
	for k, v in enumerate((-24, 18)):
		p = f.at(0, v, 42)
		connector(m, "fixed", f"fitting.bulkhead.plug.{k}", p + n * 46, p, 11)
		cable(m, "fixed", f"fitting.bulkhead.lead.{k}", [p + n * 58, p + n * 70 + [0, 6, -14], at(-316 + 12 * k, 712, 60), at(-322 + 12 * k, 620, 34), at(-322 + 12 * k, step + 8, 26)], 5.0, "rubber", 14, 10)
	f = faced(at(352, 822, 11), n)      # starboard, a bottle's valve and its pipe
	lathe(m, "fixed", "fitting.bulkhead.bottle", at(352, 740, 46), at(352, 900, 46), [(0, 16), (6, 27), (14, 31), (118, 31), (130, 26), (138, 12), (150, 12)], "wall", 26, smooth=True)
	for z in (770, 836):
		lathe(m, "fixed", f"fitting.bulkhead.band.{z}", at(352, z, 46), at(352, z + 20, 46), [(0, 31.4), (0, 32.6), (12, 32.6), (12, 31.4)], "metal", 26)
	cable(m, "fixed", "fitting.bulkhead.pipe", [at(352, 884, 46), at(352, 908, 46), at(334, 924, 44), at(290, 926, 30), at(262, 900, 22), at(262, 560, 18)], 4.2, "metal", 14, 10)


def footwell(m, floor):
	# Round the feet: channels up its sides, looms and a pipe along them on clips, heel plates and strips on the floor, and the
	# beam the pedals' adjuster runs on. 509 shows members, conduits and plates there, too dark to place; these are guessed
	for side, word in SIDES:
		inboard = (0, -side, 0.0)
		for k, s in enumerate((3140, 3280, 3420, 3560, 3700)):
			bent(m, "fixed", f"fitting.footwell.channel.{word}.{k}", [(s, side * 295, floor + 2), (s, side * 295, 690)], (1.0, 0, 0), 24, 10, "wall")
			rivets(m, "fixed", f"fitting.footwell.rivet.{word}.{k}", [(s + o, side * 289.8, z) for z in np.arange(floor + 30, 680, 52) for o in (-7.5, 7.5)], inboard, 2.2)
		for k, (z, r, finish) in enumerate(((602, 6.5, "rubber"), (584, 4.2, "hose"), (570, 4.2, "rubber"), (352, 5.0, "wall"))):
			line = [(3060, side * 283, z), (3300, side * 282, z + 2), (3560, side * 283, z - 1), (3778, side * 282, z)]
			cable(m, "fixed", f"fitting.footwell.loom.{word}.{k}", line, r, finish, 60)
		for k, s in enumerate((3210, 3350, 3490, 3630)):
			m.box("fixed", f"fitting.footwell.strap.{word}.{k}", (s, side * 284, 585), (7, 5.5, 27), "steel_dark", bevel=1.5)
		f = kit.Face((3690, side * 150, floor), (0, 1.0, 0), (-1.0, 0, 0))      # where the heels rest
		m.solid("fixed", f"fitting.footwell.heel.{word}", f, kit.rectangle(150, 250, 12), -0.5, 3.0, "floor", 1.0)
		for k in range(9):
			m.solid("fixed", f"fitting.footwell.tread.{word}.{k}", f, kit.rectangle(128, 7, 3) + [0, -100 + 25 * k], 2.5, 5.2, "floor", 1.2)
		for u in (-67, 67):
			for v in (-114, 0, 114):
				m.screw("fixed", f"fitting.footwell.heel.screw.{word}.{u}.{v}", f.moved(0, 0, 3), u, v, 3.0)
		for k, s in enumerate((3840, 3980, 4120, 4260)):      # strips on the floor beside the seat's pan, and their screws
			m.box("fixed", f"fitting.floor.strip.{word}.{k}", (s, side * 262, floor + 2), (7, 66, 3), "floor", bevel=1.5)
			for y in (212, 312):
				m.screw("fixed", f"fitting.floor.screw.{word}.{k}.{y}", faced((s, side * y, floor + 5), (0, 0, 1.0)), 0, 0, 3.0)
		cable(m, "fixed", f"fitting.floor.pipe.{word}", [(3790, side * 300, floor + 60), (3960, side * 306, floor + 40), (4300, side * 306, floor + 40), (4418, side * 306, floor + 46)], 6.0, "wall", 40, 10)
	m.box("fixed", "fitting.footwell.beam", (3520, 0, 640), (18, 292, 14), "steel_dark", bevel=4)
	for y in (-240, -60, 60, 240):
		bolt(m, "fixed", f"fitting.footwell.beam.bolt.{y}", faced((3538, y, 640), (1.0, 0, 0)), 0, 0, 5.5)


def under(m):
	# Beneath the displays: the cables that leave them, the rails they slide on with their stops, and a strut either side. 509 shows
	# frames, straps and black cables there, too dark to place; these are guessed
	for side, word in SIDES:
		for k, (y, r, finish) in enumerate(((104, 6.5, "rubber"), (132, 4.5, "rubber"), (150, 5.5, "hose"), (206, 7.0, "rubber"), (228, 4.0, "tan"))):
			line = [(3632 - 6 * k, side * y, 700), (3634 - 5 * k, side * (y + 3), 640 - 9 * k), (3590 - 4 * k, side * (y + 14), 598 - 8 * k), (3500, side * (y + 10), 612 - 6 * k), (3380, side * (y + 4), 640), (3240, side * y, 668)]
			cable(m, "fixed", f"fitting.display.cable.{word}.{k}", line, r, finish, 22, 9)
			lathe(m, "fixed", f"fitting.display.plug.{word}.{k}", np.array(line[0]) + [0, 0, 6], np.array(line[0]) - [0, 0, 32], [(0, r + 3.5), (12, r + 3.5), (13, r + 5), (22, r + 5), (23, r + 2), (36, r + 0.6)], "metal", 16)
		for k, y in enumerate((60, 262)):
			bent(m, "fixed", f"fitting.display.rail.{word}.{k}", [(3694, side * y, 652), (3560, side * y, 652), (3300, side * y, 676)], (0, 1.0, 0), 22, 9, "steel_dark")
			for s in (3680, 3600, 3520):
				bolt(m, "fixed", f"fitting.display.rail.bolt.{word}.{k}.{s}", faced((s, side * y, 647.5), (0, 0, -1.0)), 0, 0, 4.2, 3.0)
		cable(m, "fixed", f"fitting.display.strut.{word}", [(3676, side * 268, 646), (3600, side * 274, 560), (3524, side * 280, 474)], 7, "wall", 40, 12)


def shade(m, line, node="fixed"):
	# The shield's edge: a corded binding all along it, and at its middle the spring and hook that hold the head-up unit's cover.
	# line: the edge, starboard, from the middle out
	for side, word in SIDES:
		p = np.asarray(line, float) * [1, side, 1]
		ribbed(m, node, f"fitting.binding.{word}", p + [2.0, 0, 0.5], 4.2, "hide", 5.0, 7, 0.14)
	for side, word in SIDES:
		a, b = np.array([3700.0, side * 122, 1004]), np.array([3610.0, side * 124, 1012])
		coiled(m, node, f"fitting.spring.{word}", [a, (a + b) / 2, b], 4.6, 0.9, 3.4, "metal", 9, 5)
		for k, p in enumerate((a, b)):
			bolt(m, node, f"fitting.spring.bolt.{word}.{k}", faced(p - [0, 0, 5], (0, 0, 1.0)), 0, 0, 4.4, 9.0, "steel")
		cable(m, node, f"fitting.head.cable.{word}", [(3500, side * 116, 980), (3560, side * 121, 976), (3640, side * 120, 966), (3700, side * 117, 958), (3752, side * 110, 968)], 4.4, "rubber", 12, 9)
		for k, s in enumerate((3545, 3690)):
			clip(m, node, f"fitting.head.clip.{word}.{k}", (s, side * 120.5, 977 if k == 0 else 959), (1, 0, -0.1), 4.4, (0, -side, 0))


def edges(m):
	# The consoles' inner edges: a lower lip along each and the round stand-offs their plates are screwed to (509, starboard)
	from cockpit import panels
	for name, sign, first, last in (("starboard_console", -1, -410, -55), ("port_console", 1, -410, 60)):
		f = panels.face(panels.FACTS[name])
		u = -47.0 if sign < 0 else 47.0
		way = lambda v: [f.at(u, v, -13), f.at(u + sign * 5, v, -13.5), f.at(u + sign * 13, v, -9), f.at(u + sign * 15, v, -22)]
		a, b = np.array(way(first)), np.array(way(last))
		rows = np.array([a, b])
		m.loft("fixed", f"fitting.edge.{name}", rows, "panel", inside=f.at(u, 0, -400), smooth=False)
		m.loft("fixed", f"fitting.edge.under.{name}", rows - f.normal * 1.6, "panel", inside=f.at(u, 0, 400), smooth=False)
		for k, v in enumerate(np.arange(first + 24, last, 96)):
			m.turned("fixed", f"fitting.edge.standoff.{name}.{k}", f, u + sign * 7.5, v, [(5.6, -14), (5.6, -1.5), (4.6, 0)], "screw", 18, smooth=False)
			m.flat("fixed", f"fitting.edge.slot.{name}.{k}", f.moved(u + sign * 7.5, v, 0, kit.hash_(f"{name}{k}") % 180), kit.rectangle(7, 1.0), 0.1, "black")


def shelf(m):
	# The lower deck beside the throttle: its seams and paired screws, off 509
	f = kit.Face((3860, -382, 587), (0, 0.8, -0.6), (-1.0, 0, 0))
	f = f if f.normal[2] > 0 else kit.Face(f.middle, -f.across, f.up)
	for k, p in enumerate(((3921, -406, 605), (3915, -396, 597), (3906, -374, 581), (3904, -359, 570), (3921, -424, 618), (3800, -406, 605), (3800, -374, 581))):
		u, v, _ = f.of(p)
		m.screw("fixed", f"fitting.shelf.screw.{k}", f, u, v, 3.4)
	# a black catch on the console's inner side, below the panel's foot
	kit.wall(m, "fixed", "fitting.catch.plate", [(3764, -322, 550), (3764, -322, 592), (3808, -322, 592), (3808, -322, 550)], "panel", (3780, 0, 700), 6)
	m.box("fixed", "fitting.catch", (3789, -304, 580), (15, 11, 9), "black", np.array([unit((1, 0, -0.35)), (0, 1.0, 0), unit((0.35, 0, 1))]), bevel=3)
	m.tube("fixed", "fitting.catch.stem", [(3789, -323, 570), (3789, -306, 578)], 5, "steel_dark", columns=12)
	for k, (a, b) in enumerate((((3910, -434, 626), (3910, -330, 548)), ((3934, -386, 590), (3700, -386, 590)))):
		a, b = f.of(a)[:2], f.of(b)[:2]
		n = np.array([a[1] - b[1], b[0] - a[0]]) / np.linalg.norm(b - a) * 0.5
		m.flat("fixed", f"fitting.shelf.seam.{k}", f, np.array([a - n, b - n, b + n, a + n]), 0.25, "dark")
