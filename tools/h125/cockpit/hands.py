# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the hands and feet work: both sticks, both collectives with their twist grips, both pairs of pedals. Their lines are
# ../interior.json's; what stands on their heads is fittings.json's. numpy only.
import numpy as np

from cockpit import front, kit
from cockpit.forms import sheet, oval, smooth, unit
from cockpit.kit import circle, rectangle, rounded
from cockpit.place import CABIN, FITTINGS, FLOOR

MOTION = {k: np.radians(v) for k, v in FITTINGS["motion"].items() if not isinstance(v, str)}
SIDES = {"": 1, "_left": -1}      # the pilot sits to starboard


def outline_solid(m, node, name, face, outline, low, high, finish, bevel, top=None):
	# As kit's, for an outline that only just fails to bulge: its cap fans from a middle that sees every edge
	return m.solid(node, name, face, outline, low, high, finish, bevel, top, smooth=False, middle=(0, 0))


# --- the stick ------------------------------------------------------------------
def stick(m, word, side):
	s, h = CABIN["stick"], FITTINGS["head"]
	k = np.array([1, side, 1], float)
	pivot = np.array([s["flange"][0], s["flange"][1], FLOOR - 30], float) * k
	fore, own = f"stick{word}_fore", f"stick{word}_side"
	m.control(fore, pivot, "rotate", (0, 1, 0), [[-1, -MOTION["stick"]], [1, MOTION["stick"]]], drive="cockpit.stick_fore", flown=True)
	m.control(own, pivot, "rotate", (-1, 0, 0), [[-1, -MOTION["side"]], [1, MOTION["side"]]], parent=fore, drive="cockpit.stick_side", flown=True)
	# its boot: the skirt lies on the floor, the bellows leans with the tube
	foot = np.array([s["flange"][0], s["flange"][1], FLOOR], float) * k
	f = kit.Face(foot, (0, 1, 0), (-1, 0, 0))
	r = s["radius"]
	m.turned("fixed", f"boot{word}.ring", f, 0, 0, [(r, -1), (r, 4), (r - 4, 6), (r - 14, 6)], "steel", 40, smooth=False)
	skirt = [(r - 13, 4), (r - 16, 13)]
	for i in range(3):
		a = r - 16 - i * 13
		skirt += [(a, 13 + i * 11), (a - 9, 20 + i * 11), (a - 11, 24 + i * 11)]
	m.turned("fixed", f"boot{word}.skirt", f, 0, 0, skirt, "boot", 40)
	upper = []
	for i in range(3):
		a = 47 - i * 9
		upper += [(a, 40 + i * 13), (a - 1, 47 + i * 13), (a - 9, 52 + i * 13)]
	m.turned(own, f"boot{word}.bellows", f, 0, 0, upper + [(18, 88), (16.5, 96)], "boot", 32)
	line = smooth(np.array(s["tube"], float) * k, 40, closed=False)
	m.tube(own, f"stick{word}.tube", line, s["thick"], "rubber", 18, ends=False)
	grip(m, word, side, own, line)


def checked(m, node, name, rows, along, round_, pitch=4.8, proud=1.5):
	# Rows of small pyramids standing on a loft's skin, over shares of its length and of the way round it
	count, columns = rows.shape[:2]
	centre = rows.mean(1)

	def at(i, j, out=0.0):
		a, b = int(min(i, count - 2)), int(np.floor(j)) % columns
		u, v = i - a, j - np.floor(j)
		p = (rows[a, b] * (1 - v) + rows[a, (b + 1) % columns] * v) * (1 - u) + (rows[a + 1, b] * (1 - v) + rows[a + 1, (b + 1) % columns] * v) * u
		way = p - (centre[a] * (1 - u) + centre[a + 1] * u)
		return p + unit(way) * out

	i0, i1, j0, j1 = along[0] * (count - 1), along[1] * (count - 1), round_[0] * columns, round_[1] * columns
	length = np.linalg.norm(np.diff(centre[int(i0) : int(i1) + 1], axis=0), axis=1).sum()
	width = np.linalg.norm(at((i0 + i1) / 2, j1) - at((i0 + i1) / 2, j0))
	tall, wide = int(round(length / pitch)), int(round(width / pitch))
	for r in range(tall):
		for k in range(wide):
			a, b, c, d = i0 + (i1 - i0) * (r + 0.04) / tall, i0 + (i1 - i0) * (r + 0.96) / tall, j0 + (j1 - j0) * (k + 0.04) / wide, j0 + (j1 - j0) * (k + 0.96) / wide
			ring = np.array([at(a, c, 0.1), at(a, d, 0.1), at(b, d, 0.1), at(b, c, 0.1)])
			top = at((a + b) / 2, (c + d) / 2, proud)
			m.cap(node, name, ring, "checked", at((a + b) / 2, (c + d) / 2, -5), middle=top, copy=int(r + k > 0))


def grip(m, word, side, own, tube):
	# The moulded grip, from the heel the tube runs into up to the neck under its head, then the head
	h = FITTINGS["head"]
	k = np.array([1, side, 1], float)
	middle = np.array(h["middle"], float) * k
	a = np.radians(h["lean"])
	face = kit.Face(middle, (0, 1, 0), (-np.sin(a), 0, np.cos(a)))      # it looks aft and up at the pilot's eye
	y = middle[1]
	c = lambda x, z, over=0.0: (x, y + over * side, z)
	aft, starboard = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
	sections = [
		(c(1138, 1333), unit((0, 1, 0)), unit((0.02, 0, -1)), oval(20, 20, 2.0, 28)),
		(c(1158, 1336), unit((0, 1, 0)), unit((0.12, 0, -1)), oval(20.5, 20.5, 2.1, 28)),
		(c(1181, 1340), unit((0, 1, 0)), unit((0.4, 0, -1)), oval(21, 23, 2.3, 28)),
		(c(1199, 1351), unit((0, 1, 0)), unit((1, 0, -0.65)), oval(20.5, 26, 2.4, 28)),
		(c(1205, 1368), unit((0, 1, 0)), unit((1, 0, 0.12)), oval(20, 25, 2.5, 28)),
		(c(1201, 1392), unit((0, 1, 0)), unit((1, 0, -0.10)), oval(19.5, 24, 2.5, 28)),
		(c(1196, 1416), unit((0, 1, 0)), unit((1, 0, -0.16)), oval(20.5, 24.5, 2.5, 28)),
		(c(1193, 1438), unit((0, 1, 0)), unit((1, 0, -0.2)), oval(24, 27, 2.7, 28)),
		(c(1190, 1456), unit((0, 1, 0)), unit((1, 0, -0.3)), oval(27, 27, 3.0, 28)),
	]
	rows = np.array([np.asarray(p) + q[:, :1] * u + q[:, 1:2] * v for p, u, v, q in sections])
	rows = np.stack([smooth(rows[:, j], 30, closed=False) for j in range(rows.shape[1])], 1)
	m.loft(own, f"stick{word}.grip", rows, "grip", closed=True)
	m.cap(own, f"stick{word}.grip.foot", rows[0], "grip", rows[1].mean(0), smooth=True)
	m.cap(own, f"stick{word}.grip.top", rows[-1], "grip", rows[-2].mean(0), smooth=True)
	checked(m, own, f"stick{word}.checked", rows, (0.34, 0.9), (0.0, 0.24))
	# the sleeve that clamps it to the tube, a thin ring at its end
	m.tube(own, f"stick{word}.sleeve", [[np.interp(x, tube[-16:, 0], tube[-16:, k]) for k in range(3)] for x in (1092, 1093, 1101, 1102, 1112, 1126, 1139)], [16.4, 18.4, 18.4, 21.2, 21.4, 21.5, 21.6], "knob", 26)
	# the head: a deep moulding, its face carrying the buttons
	outline = rounded(np.array(h["outline"], float), 3.0, 2)
	deep = 44.0
	back = kit.inset(rounded(np.array([(-23, 21), (-29, 10), (-28, -14), (-20, -22), (17, -22), (25, -14), (28, -2), (27, 12), (18, 21)], float), 6, 3), 4)
	outline_solid(m, own, f"stick{word}.head", face, outline, -26, 0, "grip", 1.6)
	low = face.ring(kit.inset(np.array([(-31, -24), (31, -24), (31, 21), (-31, 21)], float), 1.0), -26)
	rear = [face.ring(rectangle(58 * j, 43 * j, 9 * j, 3) + [0, -1.5], z) for j, z in ((1.0, -20), (1.0, -34), (0.9, -deep + 3), (0.72, -deep))]
	m.loft(own, f"stick{word}.head.back", np.array(rear), "grip", closed=True)
	m.cap(own, f"stick{word}.head.back.end", rear[-1], "grip", face.middle)
	m.cap(own, f"stick{word}.head.back.front", rear[0], "grip", np.mean(rear[1], 0))
	hat_u, hat_v = h["hat"]
	m.turned(own, f"stick{word}.lobe", face, hat_u, hat_v, [(11.5, -24), (11.5, 1), (10.6, 2.4), (9.0, 2.4)], "grip", 26, smooth=False)
	m.solid(own, f"stick{word}.lobe.web", face, rectangle(16, 19) + [hat_u + 8, hat_v], -22, 0.4, "grip", 0.6)
	hat(m, f"stick{word}_hat", face.moved(hat_u, hat_v, 2.0), own)
	for name, (u, v) in zip(("trim", "talk"), h["round"]):
		cone(m, f"stick{word}_{name}", face.moved(u, v), own)
	for name, (u, v), r in zip(("release", "cargo"), h["red"], (5.0, 4.8)):
		f = face.moved(u, v)
		m.turned(own, f"stick{word}.{name}.collar", f, 0, 0, [(9.2, -1), (9.2, 3.4), (8.2, 4.4), (6.4, 4.4), (6.0, 1.0)], "black", 26, top="dark", smooth=False)
		m.control(f"stick{word}_{name}", f.middle, "slide", f.normal, [[0, 0], [1, -1.6]], parent=own, momentary=True, grip=(f.at(0, 0, 5), 6))
		m.turned(f"stick{word}_{name}", f"button.stick{word}_{name}", f, 0, 0, [(r, 1), (r, 5.2), (r - 0.5, 6.0), (r - 1.6, 6.0), (r - 2.2, 5.5)], "red", 24, smooth=False)
	# the red catch over the hook's release
	g = f"stick{word}_guard"
	hinge = face.at(0, 21, 3)
	m.control(g, hinge, "rotate", -face.across, [[0, 0], [1, float(np.radians(110))]], parent=own, positions=2, rest=0, grip=(face.at(0, -12, 7), 6))
	side_ = [(22, 1.0), (22.5, 5), (14, 6.6), (0, 7.2), (-16, 6.0), (-21, 3.2), (-21, 1.4), (0, 4.8), (14, 4.6)]
	rows = np.array([[face.at(x, v, z) for v, z in side_] for x in (-5.2, 5.2)])
	m.loft(g, f"stick{word}.catch", rows, "red", closed=True, smooth=False)
	for x, ring in zip((-5.2, 5.2), rows):
		m.cap(g, f"stick{word}.catch.{int(x > 0)}", ring, "red", face.at(0, 0, 4), middle=face.at(x, 8, 5.6))
	m.tube(own, f"stick{word}.catch.pin", [face.at(-9, 21, 3), face.at(9, 21, 3)], 2.0, "steel", 10)
	m.flat(g, f"stick{word}.catch.plate", kit.Face(face.at(0, 14.4, 6.75), face.across, face.up * 14 + face.normal * -0.9), rectangle(9.2, 4.4), 0.0, "black")
	m.text("SPARE", kit.Face(face.at(0, 14.4, 6.8), face.across, face.up), 0, 0, 1.9, node=g)
	# down the grip's side: two plates, a trim switch and the hoist's button under the thumb
	q = kit.Face(np.array([1214, y - 14 * side, 1418], float), unit((0.62, 0.78 * side, 0)) * side, (-0.16, 0, 1))
	plates = q.moved(0, 0, 6.0)
	m.solid(own, f"stick{word}.panel", q, rounded([(-11, -26), (10, -26), (12, 0), (11, 22), (-12, 22), (-13, 0)], 4), -8, 6.0, "grip", 1.6)
	for i, words in enumerate(("COM 1", "HOIST")):
		m.solid(own, f"stick{word}.plate.{i}", plates, rectangle(16, 5, 0.8) + [0, 17 - i * 7], 0, 0.7, "black", 0.2)
		m.text(words, plates, 0, 17 - i * 7, 2.2, node=own, out=0.85)
	hat(m, f"stick{word}_mirror", plates.moved(-1, -2), own, 5.2, 12)
	n = plates.moved(0.5, -17)
	m.turned(own, f"stick{word}.winch.collar", n, 0, 0, [(7, -1), (7, 1.2), (5.8, 2.0), (4.8, 2.0), (4.6, 0.6)], "steel", 20, top="dark", smooth=False)
	m.control(f"stick{word}_winch", n.middle, "slide", n.normal, [[0, 0], [1, -1.4]], parent=own, momentary=True, grip=(n.at(0, 0, 3), 5))
	m.turned(f"stick{word}_winch", f"button.stick{word}_winch", n, 0, 0, [(4.2, 0), (4.2, 3.6), (3.2, 4.2)], "black", 18)


def hat(m, name, f, parent, radius=9.0, tall=11.0):
	# A round four-way switch on two joints: a dished cap over a cone
	m.control(f"{name}_vertical", f.middle, "rotate", f.across, [[-1, 0.2], [0, 0], [1, -0.2]], parent=parent, momentary=True, grip=(f.at(0, 0, tall), radius))
	m.control(f"{name}_lateral", f.middle, "rotate", f.up, [[-1, -0.2], [0, 0], [1, 0.2]], parent=f"{name}_vertical", momentary=True, grip=(f.at(radius * 0.8, 0, tall * 0.8), radius * 0.45))      # taken by its rim, to starboard
	own = f"{name}_lateral"
	r = radius
	m.turned(own, f"hat.{name}", f, 0, 0, [(r * 0.62, -1), (r * 0.52, tall * 0.45), (r * 0.9, tall * 0.62), (r * 0.94, tall * 0.8), (r * 0.8, tall * 0.9), (r * 0.66, tall * 0.8), (r * 0.42, tall * 0.8), (r * 0.36, tall * 1.02), (r * 0.16, tall * 1.02), (r * 0.12, tall * 0.9)], "black", 28, top="dark")


def cone(m, name, f, parent, radius=7.2):
	# A round push switch, ribbed in rings, in a flat collar
	m.turned(parent, f"cone.{name}.collar", f, 0, 0, [(radius + 1.4, -1), (radius + 1.4, 1.4), (radius + 0.6, 2.0), (radius - 0.4, 2.0), (radius - 0.6, 0.4)], "black", 28, smooth=False)
	m.control(name, f.middle, "slide", f.normal, [[0, 0], [1, -1.6]], parent=parent, momentary=True, grip=(f.at(0, 0, 4), radius))
	steps = [(radius - 0.9, 0), (radius - 0.9, 3.2)]
	for k in range(4):
		steps += [(radius - 1.6 - k * 1.3, 3.6 + k * 0.25), (radius - 2.0 - k * 1.3, 3.0 + k * 0.25)]
	m.turned(name, f"cone.{name}", f, 0, 0, steps, "black", 28, smooth=False)


# --- the collective --------------------------------------------------------------
def collective(m, word, which):
	c = CABIN["collective"]
	y = c["across"][which]
	foot, aft, fore = (np.array((p[0], y, p[1]), float) for p in (c["foot"], *c["grip"]))
	pivot = foot + (0, 0, 20)
	own = f"collective{word}"
	m.control(own, pivot, "rotate", (0, 1, 0), [[0, 0], [1, MOTION["collective"]]], drive="cockpit.collective", flown=True)
	way = unit(fore - aft)
	f = kit.Face(aft, (0, 1, 0), way)      # looked down on from the seat, forward at its top
	long = np.linalg.norm(fore - aft)
	m.tube(own, f"lever{word}", smooth(np.array([foot, foot * 0.6 + aft * 0.4 + (0, 0, 6), aft - way * 24, aft]), 14, closed=False), 13, "rubber", 16)
	along = kit.Face(aft, (0, 1, 0), np.cross(way, (0, 1, 0)))      # a face square to the lever, its out along it
	if along.normal @ way < 0:
		along = kit.Face(aft, (0, -1, 0), along.up)
	for s in (-1, 1):      # the screws that hold the grip's spindle in the tube
		m.turned(own, f"lever{word}.screw.{s}", kit.Face(aft - way * 34 + np.array([0, s * 13, 0]), way, np.cross((0, s, 0), way)), 0, 0, [(3.4, -1), (3.4, 1.4), (1.6, 2.4)], "steel", 10)
	if not which:      # a fluted sleeve over its foot, down to the flange that rides on the box's front
		a, b = (np.array((x, y, z), float) for x, z in FITTINGS["housing"]["sleeve"])
		k = kit.Face(a, (0, 1, 0), np.cross(unit(b - a), (0, 1, 0)))
		k = k if k.normal @ (b - a) > 0 else kit.Face(a, (0, -1, 0), k.up)
		t, reach = np.arange(64) * 2 * np.pi / 64, np.linalg.norm(b - a)
		rib = np.clip(np.cos(8 * t) * 2 + 0.6, 0, 1)
		rows = [k.ring(np.stack([np.cos(t), np.sin(t)], 1) * (r - d * (1 - rib))[:, None], z) for z, r, d in ((4, 23, 0), (14, 22.5, 0), (18, 22, 2.4), (reach - 10, 18.5, 2.2), (reach - 6, 18.3, 0), (reach, 17, 0), (reach + 0.5, 12, 0))]
		m.loft(own, "lever.sleeve", np.array(rows), "rubber", closed=True, smooth=False)
		m.turned(own, "lever.flange", k, 0, 0, [(20, -9), (28, -8), (29, -5), (29, 2), (26, 4), (22, 5)], "rubber", 32)
	m.turned(own, f"lever{word}.collar", along, 0, 0, [(16, -22), (26, -20), (27, -17), (27, -2), (25.5, 0)], "rubber", 32, smooth=False)
	# the twist grip: seven long hollows round it
	twist = f"twist{word}"
	m.control(twist, aft, "rotate", way, [[0, 0], [1, -MOTION["twist"]]], parent=own, drive="cockpit.twist", smooth=True, rest=0, grip=(f.at(0, long * 0.5, 23), 24))
	n = 84
	a = np.arange(n) * 2 * np.pi / n
	hollow = np.clip(np.cos(7 * a) * 2.2 - 0.9, 0, 1)
	ring = lambda r, z, d: along.ring(np.stack([np.cos(a), np.sin(a)], 1) * (r - d * hollow)[:, None], z)
	rows = [ring(23.6, -1, 0), ring(24.2, 3, 0), ring(24.2, 12, 0), ring(24, 17, 0.4), ring(24, 22, 3.0), ring(24, long * 0.5, 3.4), ring(24, long - 26, 3.0), ring(24, long - 20, 0.4), ring(24, long - 6, 0), ring(23, long - 4, 0)]
	m.loft(twist, f"twist{word}.grip", np.array(rows), "grip", closed=True, inside=along.at(0, 0, long / 2))
	m.cap(twist, f"twist{word}.end", rows[-1], "grip", aft)
	# its marks, read from the seat, beside the index line on the switch box: letter by letter round it
	def on(degrees, back):
		out = np.cross((0, 1, 0), way) * np.cos(np.radians(degrees)) + np.array([0, np.sin(np.radians(degrees)), 0])
		return kit.Face(aft + way * (long - back) + out * 24.2, np.cross(way, out), way)
	for words, first in (("IDLE", 3.0), ("FLIGHT", 46.0)):
		for i, letter in enumerate(words):
			m.text(letter, on(first + i * 6.6, 9.5), 0, 0, 3.0, node=twist)
	for degrees, tall, finish in ((30, 8, "white"), (35, 6, "red"), (39.5, 6, "red")):
		m.flat(twist, f"twist{word}.mark.{degrees}", on(degrees, 8 + tall / 2), rectangle(0.8, tall), 0.05, finish)
	head(m, word, which, own, fore, way, y)


def head(m, word, which, own, fore, way, y):
	# The switch box across the lever's end
	lo, hi = CABIN["collective"]["span"]
	wide, tall, deep = hi - lo, 40.0, 46.0
	f = kit.Face(fore + way * (tall / 2 - 4) + np.array([0, (lo + hi) / 2, 0]), (0, 1, 0), way).moved(0, 0, 22)
	q = rounded([(-wide / 2, -tall / 2), (wide / 2, -tall / 2), (wide / 2, tall / 2), (-wide / 2 + 46, tall / 2), (-wide / 2, tall / 2 - 7)], 4)
	m.solid(own, f"box{word}", f, q, -deep, 0, "grip", 1.8, foot=True)
	at = lambda from_port, v: (from_port - wide / 2, v)
	m.flat(own, f"box{word}.index", f, rectangle(1.6, 7) + at(68, -tall / 2 + 5.5), 0.12, "yellow")
	# YAW: the servo's test button
	g = f.moved(*at(14.8, -5))
	m.turned(own, f"yaw{word}.nut", g, 0, 0, [(6.4, -0.5), (6.4, 1.2), (5.2, 2.2), (4.2, 2.2), (4.0, 0.6)], "black", 6, smooth=False)
	m.control(f"yaw_servo{word}", g.middle, "slide", g.normal, [[0, 0], [1, -1.4]], parent=own, momentary=True, grip=(g.at(0, 0, 3), 5.5))
	m.turned(f"yaw_servo{word}", f"button.yaw{word}", g, 0, 0, [(3.4, 0), (3.4, 3.2), (2.4, 3.8)], "knob", 16)
	m.text("YAW", f, *at(13.4, 5.6), 4.0, node=own)
	# HYD: a switch in a red guard with its striped lid
	g = f.moved(*at(36, 0.5))
	toggle(m, f"hydraulics{word}", g.moved(0, 1, 3), own, (-1, 1), 1, 17, 4.0, "black")
	guard = f"hydraulics_guard{word}"
	m.control(guard, g.at(0, 19, 6), "rotate", -g.across, [[0, 0], [1, float(np.radians(80))]], parent=own, positions=2, rest=0, grip=(g.at(0, 17, 12), 7), holds={"drive": f"cockpit.hydraulics{word}", "value": 1})
	m.frame(own, f"hydraulics{word}.frame", g, rectangle(24, 37, 1.6), rectangle(17.5, 25, 1.0), -0.6, 5.0, "red", 0.2, 0.8)
	m.flat(own, f"hydraulics{word}.floor", g, rectangle(18, 25.4, 1.0), 0.25, "black")
	m.box(guard, f"hydraulics{word}.lid", g.at(0, 15.5, 11), (11.5, 3.6, 6), "red", np.array([g.across, g.up, g.normal]), 0.8)
	lid = kit.Face(g.at(0, 15.5, 17.06), g.across, g.up)
	for j in range(5):
		u = -9 + j * 4.4
		m.flat(guard, f"hydraulics{word}.stripe.{j}", lid, np.array([(u, -3), (u + 2, -3), (u + 4, 3), (u + 2, 3)]) - [1, 0], 0.02, "white")
	m.solid(own, f"hydraulics{word}.plate", g.moved(0, -15.6, 5.0), rectangle(12, 4.6, 0.6), 0, 0.5, "black", 0.1)
	m.text("HYD", g, 0, -15.6, 2.8, node=own, out=5.65)
	# the taxi and landing lights: a switch each, and a four-way for the landing light's beam
	toggle(m, f"taxi_light{word}", f.moved(*at(58.5, 5)), own, (-1, 1), 0, 13, 3.0, "black")
	m.text("ON", f, *at(58, 14.2), 2.2, node=own)
	m.text("OFF", f, *at(58, -3.6), 2.2, node=own)
	m.text("TAXI LT", f, *at(70.5, 14.2), 2.2, node=own)
	hat(m, f"landing_light{word}", f.moved(*at(74, -3)), own, 9.2, 8)
	toggle(m, f"landing_light_switch{word}", f.moved(*at(98.5, 7)), own, (-1, 1), 0, 13, 3.0, "black")
	m.text("ON", f, *at(98, 15.4), 2.2, node=own)
	m.text("OFF", f, *at(98, -0.2), 2.2, node=own)
	m.text("LDG", f, *at(98, -6.0), 2.4, node=own)
	m.text("LT", f, *at(98, -10.0), 2.4, node=own)
	front.lines(m, [[at(92.5, 17.6), at(92.5, -13), at(103.5, -13)]], f, 0.4, node=own)
	# the emergency floats' or hoist's striped knob on the corner
	g = f.moved(*at(114, -2))
	name = f"emergency{word}"
	m.control(name, g.middle, "slide", g.normal, [[0, 0], [1, -2]], parent=own, momentary=True, grip=(g.at(0, 0, 6), 7.5))
	m.turned(name, f"button.{name}", g, 0, 0, [(7.6, 0), (7.6, 7), (6.8, 8)], "black", 28, smooth=False)
	m.hazard(name, f"button.{name}.stripe", g, circle(6.7, 24), 8.05, 7.4, 20)


def toggle(m, name, f, parent, points, rest, tall, radius, finish):
	# A small lever switch on a moving part
	m.turned(parent, f"nut.{name}", f, 0, 0, [(radius * 1.9, -0.5), (radius * 1.9, 1.2), (radius * 1.5, 1.8), (radius * 1.2, 1.8)], "black", 6, smooth=False)
	m.control(name, f.at(0, 0, 1), "rotate", -f.across, [[i, float(np.radians(p * 17))] for i, p in enumerate(points)], parent=parent, positions=len(points), rest=rest, grip=(f.at(0, 0, tall * 0.8), max(radius * 1.8, 5)))
	m.turned(name, f"toggle.{name}", f, 0, 0, [(radius * 0.6, 0.5), (radius * 0.7, tall * 0.4), (radius, tall * 0.85), (radius * 0.6, tall)], finish, 14)


def housing(m, x, z, low):
	# The box the pilot's lever turns in: its front an arc about the hinge, steel, with the band that closes the slot
	# under the lever; crackled cover over the rest, a wing each side, the locking tab, a plug
	h = {**FITTINGS["housing"], **CABIN["collective"]["box"]}
	y0, y1 = h["across"]
	round_ = lambda degrees, r: (x + r * np.cos(np.radians(degrees)), z + r * np.sin(np.radians(degrees)))
	r = h["radius"]
	profile = np.array([(h["back"][-1][0], low), *[round_(d, r) for d in range(186, 77, -9)], *h["back"]], float)
	profile[0] = (round_(186, r)[0], low)
	rows = np.array([[(a, y, b) for a, b in q] for y, q in ((y0, kit.inset(profile, 2)), (y0 + 2, profile), (y1 - 2, profile), (y1, kit.inset(profile, 2)))])
	m.loft("fixed", "pedestal", rows, "crackle", closed=True, smooth=False)
	for j in (0, 3):
		sheet(m, "fixed", f"pedestal.{j}", rows[j], (0, 1 if j else -1, 0), "crackle")
	flat = profile[-len(h["back"])]
	arc = lambda turns, d: [round_(t, r + d) for t in turns]
	def strip(name, line, a, b, out, finish):
		line = np.array(line, float)
		up = np.stack([-np.gradient(line[:, 1]), np.gradient(line[:, 0])], 1)
		up /= np.linalg.norm(up, axis=1)[:, None]
		foot = line - up * out
		m.loft("fixed", name, np.array([[(p[0], y, p[1]) for p in q] for y, q in ((a, foot), (a, line), (b, line), (b, foot))]), finish, inside=(x, (a + b) / 2, z), smooth=False)
		for w, q in (("a", 0), ("b", -1)):
			ring = np.array([(p[0], y, p[1]) for y, p in ((a, foot[q]), (a, line[q]), (b, line[q]), (b, foot[q]))])
			m.cap("fixed", f"{name}.{w}", ring, finish, (x, (a + b) / 2, z + 40))
	strip("pedestal.plate", [*arc(range(180, 77, -6), 1.4), (h["plate"], flat[1] + 1.6)], y0 - 0.5, y1 + 0.5, 1.6, "worn_steel")
	middle = h["slot"]
	strip("pedestal.band", arc(range(178, 92, -6), 2.4), middle - 15, middle + 15, 1.6, "rubber")
	f = kit.Face((h["plate"] - 13, middle + 2, flat[1] + 1.4), (0, 1, 0), (-1, 0, 0))
	m.solid("fixed", "pedestal.block", f, rounded(rectangle(38, 23), 4), 0, 3.4, "steel", 0.8)
	for s in (-1, 1):
		m.turned("fixed", f"pedestal.rivet.{s}", f, s * 11, 1, [(2.6, 3.2), (2.6, 4.0), (1.4, 4.8)], "metal", 12)
	# the wings, bolted down
	for s, a, b in ((-1, *h["wings"][0]), (1, *h["wings"][1])):
		g = kit.Face((h["wing"][0], (a + b) / 2, low), (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"pedestal.wing.{s}", g, rectangle(b - a, h["wing"][1], 7), 0, h["wing"][2], "black", 5.0)
		for k, v in enumerate((22, -36)):
			m.turned("fixed", f"pedestal.bolt.{s}.{k}", g, s * -5, v, [(6, h["wing"][2] - 0.4), (6, h["wing"][2] + 1.2), (4.4, h["wing"][2] + 2.8), (2, h["wing"][2] + 3)], "steel", 14)
		for u in (-14, 0, 14):
			m.turned("fixed", f"pedestal.screw.{s}.{u}", g, u, h["wing"][1] / 2 - 7, [(3.4, h["wing"][2] - 1), (3.4, h["wing"][2] + 0.8), (1.6, h["wing"][2] + 1.6)], "steel", 10)
	# the tab that locks the lever down, over its post, and the plug in the cover's back
	u, v = np.array(h["tab"], float)
	t = kit.Face((u, v, h["high"] + 6), (0, 1, 0), (-1, 0, 0.12))
	q = [(-12.5, 14), *[(12.5 * np.cos(a), -3 + 12.5 * np.sin(a)) for a in np.radians(np.linspace(180, 360, 13))], (12.5, 14)]
	inner = [(5.4 * np.cos(a), -3 + 5.4 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 24, endpoint=False)]
	o, i = kit.star(np.array(q) + [0, 3], np.array(inner) + [0, 3])
	m.frame("fixed", "pedestal.tab", t.moved(0, -3), o, i, 0, 3.0, "steel", 0, 0.4)
	m.turned("fixed", "pedestal.post", t.moved(0, -3), 0, 0, [(10, -16), (10, -0.1)], "black", 24, top="dark")
	a, b = np.array(h["back"][2], float), np.array(h["back"][3], float)
	k = kit.Face((*((a + b) / 2)[:1], h["plug"], ((a + b) / 2)[1]), (0, 1, 0), (a[0] - b[0], 0, a[1] - b[1]))
	m.turned("fixed", "pedestal.plug", k, 0, 0, [(17, -1), (17, 2.4), (15.6, 3.4), (14.2, 3.0), (13.6, 1.8)], "black", 32)
	# the lever's wiring, in ribbed hose down to a grommet in the floor
	line = smooth(np.array(h["hose"], float), 90, closed=False)
	m.tube("fixed", "hose", line, np.where(np.arange(90) % 2, 5.6, 4.5), "rubber", 10)
	g = kit.Face((*h["hose"][-1][:2], low), (0, 1, 0), (-1, 0, 0))
	m.turned("fixed", "hose.grommet", g, 0, 0, [(19, 0), (19, 2.4), (16, 4), (8, 4.6)], "rubber", 28)
	# a lashing ring in its cup in the floor behind
	g = kit.Face((h["ring"][0], h["ring"][1], low), (0, 1, 0), (-1, 0, 0))
	m.flat("fixed", "lashing.cup", g, rectangle(42, 32, 3), 0.7, "dark")
	m.solid("fixed", "lashing.bar", g, rectangle(8, 30, 2) + [-11, 0], 0.6, 5, "steel", 1.2)
	turn = np.linspace(0, 2 * np.pi, 25)
	m.tube("fixed", "lashing.ring", [g.at(5 + 11 * np.cos(q), 11 * np.sin(q), 4.4) for q in turn], 2.4, "steel", 10, ends=False)


def bases(m):
	# What the levers come out of: the pilot's box between the seats, the port one's boot
	c = CABIN["collective"]
	low = FLOOR
	housing(m, c["foot"][0], c["foot"][1], low)
	y = c["across"][1]
	shape = np.array([(1522, low), (1765, low), (1765, low + 14), (1661, low + 66), (1590, low + 40), (1522, low + 12)], float)
	rows = np.array([[(x, y + s * w, z) for x, z in shape] for s, w in ((-1, 75), (-0.86, 75), (0.86, 75), (1, 75))])
	for j in (0, 3):
		rows[j][:, 2] = low + (rows[j][:, 2] - low) * 0.6
	m.loft("fixed", "boot.collective_left", rows, "boot", closed=True, smooth=False)
	for j, other in ((0, 1), (3, 2)):
		m.cap("fixed", f"boot.collective_left.{j}", rows[j], "boot", rows[other].mean(0))


# --- the pedals ------------------------------------------------------------------
def pedals(m, word, side):
	p = CABIN["pedal"]
	k = np.array([1, side, 1], float)
	for j, y in enumerate(p["across"]):
		outer = j == 1
		right = outer == (side > 0)
		name = f"pedal_{'right' if right else 'left'}{'_copilot' if side < 0 else ''}"
		pin, top = np.array((p["pin"][0], y, p["pin"][1] + 20), float), np.array((p["bar"][0], y, p["bar"][1]), float)
		way = 1 if outer else -1
		m.control(name, (pin - (0, 0, 40)) * k, "rotate", (0, -1, 0), [[-1, -MOTION["pedal"] * (1 if right else -1)], [1, MOTION["pedal"] * (1 if right else -1)]] if right else [[-1, MOTION["pedal"]], [1, -MOTION["pedal"]]], drive="cockpit.pedals", flown=True)
		long = 150 if outer else 128
		neck = pin + (-4, 0, 50)
		line = smooth(np.array([neck, neck * 0.62 + top * 0.38 + (-1, 0, 4), neck * 0.25 + top * 0.75 + (0, 0, 2), top + (0, way * 3, -12), top + (0, way * 16, -1), top + (0, way * 40, 0), top + (2, way * long, 0)]) * k, 34, closed=False)
		run = np.linspace(0, 1, len(line))
		m.tube(name, f"{name}.bar", line, np.interp(run, [0, 0.12, 0.22, 0.36, 1], [13.5, 17, 17.5, 13.5, 13.5]), "rubber", 16)
		end = kit.Face(line[-1], (1, 0, 0), (0, 0, 1))
		out = way * side
		m.turned(name, f"{name}.disc", kit.Face(line[-1], (-out, 0, 0), (0, 0, 1)), 0, 0, [(13, -4), (27, -2.4), (28, -0.6), (27, 1.4), (14, 2.4)], "rubber", 28)
		m.tube(name, f"{name}.collar", [(pin + (0, 0, -16)) * k, (neck + (0, 0, 4)) * k], [17, 15.5], "metal", 18)
		m.turned(name, f"{name}.pin", kit.Face((pin + (17, 0, 4)) * k, (0, 1, 0), (0, 0, 1)), 0, 0, [(7.5, -4), (7.5, 5), (6, 6), (4, 6), (3.6, 4)], "metal", 18, smooth=False)
		# the plate its foot slides through, two rails over the floor
		f = kit.Face(np.array((pin[0], y, FLOOR), float) * k, (0, 1, 0), (-1, 0, 0))
		m.solid("fixed", f"{name}.plate", f, rectangle(66, 92, 4), 0, 3, "black", 0.8)
		for s in (-1, 1):
			m.box("fixed", f"{name}.rail.{s}", f.at(s * 25, 2, 9), (6, 42, 8), "rubber", np.array([f.across, f.up, f.normal]), 1.5)


def build(m):
	for word, side in SIDES.items():
		stick(m, word, side)
		pedals(m, word, side)
	for which, word in enumerate(("", "_left")):
		collective(m, word, which)
	bases(m)
