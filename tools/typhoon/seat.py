# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Typhoon's ejection seat, a Martin-Baker Mk 16A, in a frame of its own: `aft` square to its back, `out` to starboard
# and `up` along its rails, millimetres from where a sitter's back meets the cushion. Its forms are read off the maker's
# own photo (mbSeatProduct, printed mirrored) and the sides in nine_3 and cHorseGuards; what stands behind it is guessed.
import numpy as np

import fittings
import kit

SIDES = ((1, "right"), (-1, "left"))


class Frame:
	def __init__(self, at, tilt, lean=0.0):      # tilt: nose down; lean: starboard side down
		a = np.radians(tilt)
		self.at_, self.aft, self.out, self.up = np.asarray(at, float), np.array([np.cos(a), 0, -np.sin(a)]), np.array([0, 1.0, 0]), np.array([np.sin(a), 0, np.cos(a)])
		b = np.radians(lean)
		self.out, self.up = self.out * np.cos(b) - self.up * np.sin(b), self.up * np.cos(b) + self.out * np.sin(b)

	def __call__(self, p):
		q = np.asarray(p, float)
		return self.at_ + q[..., :1] * self.aft + q[..., 1:2] * self.out + q[..., 2:3] * self.up

	def way(self, v):
		return np.asarray(v, float) @ np.array([self.aft, self.out, self.up])

	def face(self, middle, across, up):
		return kit.Face(self(middle), self.way(across), self.way(up))

	def back(self, p):
		return (np.asarray(p, float) - self.at_) @ np.array([self.aft, self.out, self.up]).T


def slab(m, f, node, name, outline, y0, y1, finish, bevel=2.0, edge=None):
	# A plate standing fore and aft: an outline of (aft, up) that bulges everywhere, between two places out
	low, high = sorted((y0, y1))
	face = f.face((0, low, 0), (-1, 0, 0), (0, 0, 1))
	q = np.array([(-a, u) for a, u in outline], float)
	m.solid(node, name, face, q, 0, high - low, finish, bevel, foot=True)


def across(m, f, node, name, sections, finish, ends=True, smooth=True, columns=None):
	# A body lofted across the seat: [(out, [(aft, up), ...]), ...], every outline of as many points
	rows = np.array([[(a, y, u) for a, u in q] for y, q in sections], float)
	m.loft(node, name, f(rows), finish, closed=True, smooth=smooth)
	if ends:
		m.cap(node, f"{name}.a", f(rows[0]), finish, f(rows[1]).mean(0), smooth=smooth)
		m.cap(node, f"{name}.b", f(rows[-1]), finish, f(rows[-2]).mean(0), smooth=smooth)


def cushion(m, f, node, name, middle, along, over, wide, long, thick, finish, round_=22.0, crown=0.35, rows=14, columns=18, taper=(1.0, 1.0), notch=None):
	# A stuffed pad lying on a plane: `along` its length, `over` the way it faces; taper: its width at its start and end
	along, over = np.asarray(along, float) / np.linalg.norm(along), np.asarray(over, float) / np.linalg.norm(over)
	side = np.cross(along, over)
	side *= np.sign(side[1]) or 1
	t, w = np.linspace(-1, 1, rows + 1), np.linspace(-1, 1, columns + 1)
	t, w = np.sign(t) * (1 - (1 - np.abs(t)) ** 1.6), np.sign(w) * (1 - (1 - np.abs(w)) ** 1.6)
	top = []
	for a in t:
		k = taper[0] + (taper[1] - taper[0]) * (a + 1) / 2
		row = []
		for b in w:
			edge = min((1 - abs(a)) * long / 2, (1 - abs(b)) * wide * k / 2) / round_
			lift = thick * (np.sqrt(max(0, 1 - (1 - min(edge, 1)) ** 2)) * (1 - crown) + crown * (1 - a * a) * (1 - b * b) * 1.0)
			row.append(np.asarray(middle, float) + along * a * long / 2 + side * b * wide * k / 2 + over * lift)
		top.append(row)
	m.loft(node, name, f(np.array(top)), finish, inside=f(np.asarray(middle, float) - over * 400))
	rim = [r for r in top[0]] + [r[-1] for r in top[1:]] + [r for r in top[-1][-2::-1]] + [r[0] for r in top[-2:0:-1]]
	low = [np.asarray(r) - over * thick * 0.5 for r in rim]
	m.loft(node, f"{name}.edge", f(np.array([rim, low])), finish, closed=True, smooth=False)


def strap(m, f, node, name, line, wide, finish, over=None, thick=2.4):
	# A webbing band along a line of places, its flat side facing `over` (a way, or one a place)
	p = fittings.smooth(np.asarray(line, float), max(len(line) * 5, 8), closed=False)
	way = np.gradient(p, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	over = np.broadcast_to(np.asarray([-1.0, 0, 0] if over is None else over, float), p.shape) if np.ndim(over) != 2 else np.stack([np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(over)), np.asarray(over, float)[:, k]) for k in range(3)], 1)
	side = np.cross(way, over)
	side /= np.linalg.norm(side, axis=1, keepdims=True)
	face = np.cross(side, way)
	face *= np.sign((face * over).sum(1))[:, None]
	rows = np.stack([p + side * wide / 2 + face * thick / 2, p - side * wide / 2 + face * thick / 2, p - side * wide / 2 - face * thick / 2, p + side * wide / 2 - face * thick / 2], 1)
	m.loft(node, name, f(rows), finish, closed=True, smooth=False)
	m.cap(node, f"{name}.a", f(rows[0]), finish, f(p[1]))
	m.cap(node, f"{name}.b", f(rows[-1]), finish, f(p[-2]))
	return p


def buckle(m, f, node, name, at, along, over, wide=54, long=30):
	# A strap's black adjuster: a frame with its bar
	face = f.face(at, np.cross(along, over), along)
	m.frame(node, name, face, kit.rectangle(wide, long, 3), kit.rectangle(wide - 12, long - 14, 2), -2, 6, "black", -2, 1.0)
	m.solid(node, f"{name}.bar", face, kit.rectangle(wide - 8, 6), 0, 7.5, "black", 1.0)


def banded(m, f, node, name, line, radius, pitch=11.0, columns=10):
	# A round loop striped yellow and black
	p = fittings.smooth(np.asarray(line, float), 400, closed=False)
	step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
	n = int(step[-1] / pitch)
	at = np.linspace(0, step[-1], n * 2 + 1)
	q = f(np.stack([np.interp(at, step, p[:, k]) for k in range(3)], 1))
	way = np.gradient(q, axis=0)
	way /= np.linalg.norm(way, axis=1, keepdims=True)
	u = np.cross(way[0], [0, 1.0, 0])
	if np.linalg.norm(u) < 0.2:
		u = np.cross(way[0], [1.0, 0, 0])
	rows = []
	a = np.linspace(0, 2 * np.pi, columns, endpoint=False)
	for c, w in zip(q, way):
		u = u - w * (u @ w)
		u /= np.linalg.norm(u)
		rows.append(c + radius * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * np.cross(w, u)))
	m.loft(node, name, np.array(rows), lambda i, j: "yellow" if (i // 2) % 2 else "black", closed=True)


def build(m, at, tilt, wide=470.0):
	f = Frame(at, tilt)
	half = wide / 2
	node = m.control("seat_bucket", f((0, 0, 0)), "slide", f.up, [[-1, -60], [0, 0], [1, 60]], positions=None, flown=True)
	# --- the pan: its sides, floor, and the two boxes ahead with the handle's gap between them
	front, low = -455.0, -165.0
	for side, word in SIDES:
		slab(m, f, node, f"seat.pan.{word}", [(70, low - 5), (96, 210), (34, 250), (-60, 98), (-190, 22), (front + 6, 4), (front, -20), (front, low), (front + 40, low - 5)], side * half, side * (half - 7), "carbon", 1.4)
		box = [(front - 6, -26), (front + 170, -30), (front + 170, low + 6), (front - 6, low + 2)]
		slab(m, f, node, f"seat.box.{word}", box, side * (half - 9), side * 62, "seat", 3.0)
		face = f.face((front - 6, side * (half / 2 + 26), (low - 26) / 2), (0, -1, 0), (0, 0, 1))
		m.solid(node, f"seat.lock.{word}", face, kit.rectangle(52, 42, 2), 0, 1.6, "black", 0.5)
		m.text("TURN", face, 0, 12, 5.0, node, out=1.8)
		m.text("TO", face, 0, 3, 5.0, node, out=1.8)
		m.text("LOCK", face, 0, -6, 5.0, node, out=1.8)
		for k, v in ((0, 50), (1, -44)):
			m.turned(node, f"seat.stud.{word}.{k}", face, side * 58, v, [(9, 0), (9, 5), (7, 7)], "metal", 14)
		for k, (u, v) in enumerate(((side * -36, 38), (side * -30, -50))):     # its locks' green discs
			m.turned(node, f"seat.disc.{word}.{k}", face, u, v, [(11, 0), (11, 2.6), (9.5, 3.2)], "green", 18)
			m.mark([kit.circle(6, 16)[:14], [(6, 0), (3, 1.5)]], face.moved(u, v), 3.0, node, out=3.4)
		for k in range(4):
			m.turned(node, f"seat.rivet.{word}.{k}", face, side * 8 + (k - 1.5) * 30, -62, [(2.6, 0), (2.6, 0.8), (1.6, 1.4)], "steel", 8)
	for side, word in SIDES:
		m.solid(node, f"seat.bar.{word}", f.face((front - 8, side * (half / 2 + 28), -16), (0, -1, 0), (0, 0, 1)), kit.rounded([(half / 2 - 34, -14), (half / 2 - 34, 10), (34 - half / 2, 10), (34 - half / 2, -14)], 5), 0, 12, "seat", 3.0)
	m.solid(node, "seat.bar.middle", f.face((front + 34, 0, -20), (0, -1, 0), (0, 0, 1)), kit.rounded([(64, -14), (64, 14), (-64, 14), (-64, -14)], 4), 0, 10, "seat", 2.0)
	cover = f.face((front + 30, 0, -100), (0, -1, 0), (0, 0, 1))      # the firing gear's clear cover, and what shows through it
	m.solid(node, "seat.cover", cover, kit.rounded([(44, -66), (44, 56), (-44, 56), (-44, -66)], 8), 0, 3, "clear", 1.0)
	for k, (u, v, w, h) in enumerate(((-22, 20, 22, 40), (20, 26, 26, 24), (14, -26, 40, 14), (-20, -34, 18, 22))):
		m.solid(node, f"seat.cover.gear.{k}", cover, kit.rectangle(w, h, 2) + [u, v], 2.8, 6.5, "steel" if k % 2 else "black", 1.0)
	m.box(node, "seat.floor", f((-185, 0, low + 10)), (255, half - 8, 8), "seat", np.array([f.aft, f.out, f.up]))
	m.box(node, "seat.bridge", f((front + 92, 0, low + 40)), (52, 64, 30), "seat", np.array([f.aft, f.out, f.up]), bevel=4)
	# --- the back's shell, winged at its sides
	shell = f.face((36, 0, 330), (0, -1, 0), (0, 0, 1))
	m.solid(node, "seat.shell", shell, kit.rounded([(178, -330), (172, 180), (150, 330), (-150, 330), (-172, 180), (-178, -330)], 18), 0, 22, "seat", 2.0, foot=True)
	for side, word in SIDES:
		slab(m, f, node, f"seat.wing.{word}", [(96, 150), (104, 470), (60, 520), (22, 470), (-6, 330), (-32, 210), (-20, 150)], side * (half - 4), side * (half - 30), "seat", 4.0)
		m.box(node, f"seat.web.{word}", f((58, side * (half - 45), 320)), (22, 38, 190), "seat", np.array([f.aft, f.out, f.up]), bevel=6)
	# --- cushions: the back's, and the two thigh pads round the handle's gap
	cushion(m, f, node, "seat.back", (14, 0, 300), (0, 0, 1), (-1, 0, 0), 318, 596, 34, "olive", taper=(1.06, 0.92), rows=20)
	cushion(m, f, node, "seat.seat", (-96, 0, -14), (-1, 0, 0.09), (0.09, 0, 1), 430, 214, 34, "olive", rows=12, columns=22)
	for side, word in SIDES:
		cushion(m, f, node, f"seat.thigh.{word}", (-318, side * 134, 8), (-1, 0, 0.17), (0.17, 0, 1), 164, 268, 40, "olive", taper=(1.0, 0.96), round_=26)
		m.box(node, f"seat.under.{word}", f((-322, side * 134, -12)), (130, 78, 18), "seat", np.array([f.way((-1, 0, 0.17)) / np.linalg.norm([1, 0.17]), f.out, f.way((0.17, 0, 1)) / np.linalg.norm([1, 0.17])]), bevel=6)
	# --- the handle between the thighs
	pull = m.control("seat_ejection", f((front + 92, 0, 10)), "slide", f.way((-0.35, 0, 1)), [[0, 0], [1, 45]], positions=2, parent=node, grip=(f((front + 76, 0, 120)), 30))
	m.box(pull, "seat.handle.foot", f((front + 94, 0, 4)), (16, 28, 24), "black", np.array([f.aft, f.out, f.up]), bevel=4)
	lean = lambda y, u: (front + 94 - 0.33 * (u - 20), y, u)
	banded(m, f, pull, "seat.handle", [lean(-15, 22), lean(-20, 70), lean(-34, 120), lean(-30, 152), lean(0, 168), lean(30, 152), lean(34, 120), lean(20, 70), lean(15, 22)], 7.5)
	# --- harness: shoulder straps down to the round buckle, lap straps, the arm lines
	for side, word in SIDES:
		line = [(12, side * 70, 655), (-6, side * 69, 634), (-24, side * 66, 600), (-34, side * 66, 480), (-38, side * 60, 360), (-46, side * 44, 250), (-56, side * 22, 176)]
		strap(m, f, node, f"seat.shoulder.{word}", line, 46, "webbing", over=[(-1, 0, 0.9), (-1, 0, 0.7), (-1, 0, 0.4), (-1, 0, 0.05), (-1, 0, 0.1), (-1, 0, 0.2), (-1, 0, 0.3)])
		strap(m, f, node, f"seat.shoulder.loop.{word}", [(20, side * 70, 672), (4, side * 70, 660), (-6, side * 70, 640), (-13, side * 69, 622)], 34, "strap", over=[(-1, 0, 1), (-1, 0, 0.9), (-1, 0, 0.7), (-1, 0, 0.5)], thick=7)
		strap(m, f, node, f"seat.shoulder.lower.{word}", [(-41, side * 66, 470), (-45, side * 60, 360), (-56, side * 42, 250)], 44, "black", over=[(-1, 0, 0.05), (-1, 0, 0.1), (-1, 0, 0.2)])
		buckle(m, f, node, f"seat.adjuster.{word}", (-43, side * 66, 466), (0, 0, 1), (-1, 0, 0))
		strap(m, f, node, f"seat.lap.{word}", [(40, side * 196, 34), (-30, side * 190, 66), (-74, side * 138, 84), (-86, side * 78, 112), (-78, side * 36, 136)], 46, "webbing", over=[(0, side * -1, 0.6), (-0.3, side * -0.5, 1), (-0.5, 0, 1), (-0.7, 0, 0.8), (-0.8, 0, 0.6)])
		buckle(m, f, node, f"seat.lap.adjuster.{word}", (-82, side * 132, 92), (0.1, side * 0.95, -0.3), (-0.5, 0, 0.9), 54, 34)
		strap(m, f, node, f"seat.arm.{word}", [(44, side * 206, 300), (-20, side * 198, 190), (-70, side * 176, 84), (-150, side * 156, 62), (-222, side * 188, 60), (-262, side * 219, 40), (-270, side * 229, -10), (-272, side * 230, -90)], 30, "strap", over=[(-0.5, side * -1, 0), (-0.6, side * -0.8, 0.2), (-0.4, side * -0.2, 1), (0, 0, 1), (0, 0, 1), (0, side * 0.7, 0.7), (0, side, 0.1), (0, side, 0)])
		strap(m, f, node, f"seat.crotch.{word}", [(-64, side * 24, 142), (-110, side * 40, 66), (-170, side * 46, 44), (-250, side * 40, 34), (front + 90, side * 42, 14)], 24, "webbing", over=[(-0.7, 0, 0.7), (-0.4, 0, 1), (0, 0, 1), (0.1, 0, 1), (0.1, 0, 1)])
		# the padded yoke under the shoulder straps, their pads behind the shoulders, and the steel lugs at their ends
		strap(m, f, node, f"seat.pad.{word}", [(-8, side * 66, 600), (-26, side * 72, 520), (-30, side * 70, 430)], 62, "olive", over=(-1, 0, 0.1), thick=9)
		strap(m, f, node, f"seat.yoke.{word}", [(-44, side * 40, 252), (-52, side * 40, 200), (-60, side * 42, 140), (-70, side * 34, 92)], 40, "olive", over=[(-1, 0, 0.2), (-1, 0, 0.3), (-1, 0, 0.4), (-0.8, 0, 0.7)], thick=10)
		lug = f.face((-58, side * 36, 226), (0, -1, side * 0.35), (0.12, side * 0.35, 1))
		m.solid(node, f"seat.lug.{word}", lug, kit.rounded([(9, -26), (27, 18), (27, 28), (-27, 28), (-27, 18), (-9, -26)], 4), -5, 3.4, "metal", 0.8, foot=True)
		m.box(node, f"seat.loop.{word}", f((-66, side * 172, 70)), (6, 24, 12), "metal", np.array([f.aft, f.out, f.up]), bevel=3)
	face = f.face((-66, 0, 150), (0, 1, 0), (-0.35, 0, -1))      # it reads to the sitter looking down
	m.turned(node, "seat.buckle", face, 0, 0, [(36, -14), (38, -4), (38, 8), (35, 13), (17, 14)], "black", 32, smooth=False)
	press = m.control("seat_harness", face.at(0, 0, 14), "rotate", face.normal, [[0, 0], [1, -0.7]], positions=2, parent=node, grip=(face.at(0, 0, 16), 20))
	m.turned(press, "seat.buckle.button", face, 0, 0, [(17, 12), (17, 16), (14, 18)], "black", 24, smooth=False)
	m.turned(press, "seat.buckle.pin", face, 0, 0, [(5, 17), (5, 19)], "bronze", 14)
	for k, (words, v) in enumerate((("PUSH BUTTON", 25), ("AND TURN", -22), ("TO RELEASE", -28.5))):
		m.text(words, face, 0, v, 3.6, node, out=14.2 if k == 0 else 13.4)
	# --- beside the thighs: the safety lever on the right, the arm lines' lever on the left
	outer = f.face((-250, half, 20), (-1, 0, 0), (0, 0, 1))
	m.solid(node, "seat.safety.box", outer, kit.rounded([(150, -60), (128, 66), (20, 74), (-70, 40), (-78, -60)], 8), 0, 26, "black", 3.0, foot=True)
	safe = m.control("seat_safety", outer.at(-20, 30, 13), "rotate", outer.normal, [[0, 0], [1, -0.9]], positions=2, rest=0, parent=node, grip=(outer.at(76, 86, 13), 22))
	m.solid(safe, "seat.safety.arm", outer, kit.rounded([(136, 70), (130, 96), (22, 104), (-22, 42), (-10, 20), (16, 40)], 6), 4, 24, "black", 2.0, foot=True)
	top = f.face((-336, half + 14, 121), (0, 1, 0), (-1, 0, 0.09))
	m.solid(safe, "seat.safety.label", top, kit.rectangle(22, 74, 2), -3, 1.0, "white", 0.4)
	for k in range(4):
		m.flat(safe, f"seat.safety.stripe.{k}", top, np.array([(-11, -30 + k * 15), (11, -22 + k * 15), (11, -14.5 + k * 15), (-11, -22.5 + k * 15)]), 1.1, "red")
	inner = f.face((-330, -half, 60), (-1, 0, 0), (0, 0, 1))     # its outside looks to port, so it is seen from both sides
	plate = kit.rounded([(150, -86), (150, 60), (112, 98), (0, 92), (-64, 10), (-96, -86)], 14)
	m.solid(node, "seat.plate", inner, plate, -8, 6, "seat", 1.5, foot=True)
	arm = m.control("seat_lines", inner.at(60, 84, 0), "rotate", inner.normal, [[0, 0], [1, 0.35], [2, 0.7]], positions=3, rest=0, parent=node, grip=(inner.at(10, 92, 22), 22))
	m.solid(arm, "seat.lines.arm", inner, kit.rounded([(86, 66), (84, 112), (20, 121), (-80, 79), (-88, 14), (-78, 2), (-24, 66)], 6), 8, 30, "black", 2.0, foot=True)
	strip = f.face((-300, -half + 19, 160), (0, 1, 0), (-1, 0, 0.42))
	m.hazard(arm, "seat.lines.stripe", strip, kit.rectangle(20, 92), 1.2, pitch=16)
	for k, letter in enumerate("AOB"):
		m.text(letter, strip, 0, 28 - 28 * k, 11.0, arm, out=1.5)
	# --- the head: the parachute's box with its pad, the bracket over it and the ribbed hoses down its sides
	head(m, f, node)
	guns(m, f, half)


def head(m, f, node):
	# The parachute's box and what it carries. Its side's places are the mean of four service jets' photos (dvids4112016, mod45152551,
	# flickr48390065017, dvids8904926) cast onto it, which agree within 12 mm; its forms are the maker's (mbSeatBanner, mbSeatProduct).
	low, high = 664.0, 1003.0
	wide = lambda u: 158 - 34 * (u - low) / 400
	rear = lambda u: 246 - (1053 - u) * 0.116      # its rear edge leans with the beams behind it
	rows = []
	for t in np.linspace(0, 1, 6):
		u = low + (high - low) * t
		w, front, rise = wide(u), 56 - 24 * t ** 3, 50 * t ** 2      # its top climbs toward the rear
		back = rear(u + rise)
		v = wide(u + rise)
		rows.append([(front, -w + 10, u), (front, w - 10, u), (front + 10, w, u), (back - 5, v, u + rise), (back, v - 5, u + rise), (back, -v + 5, u + rise), (back - 5, -v, u + rise), (front + 10, -w, u)])
	m.loft(node, "seat.head", f(np.array(rows)), "seat", closed=True, smooth=False)
	m.cap(node, "seat.head.top", f(np.array(rows[-1])), "seat", f((150, 0, low)))
	m.cap(node, "seat.head.foot", f(np.array(rows[0])), "seat", f((150, 0, high)))
	# behind it the beams that ride the rails, closed over, their tops cut away
	slab(m, f, node, "seat.head.beam", [(190, 676), (253, 676), (289, 982), (270, 1036), (238, 1044)], -104, 104, "seat", 3.0)
	back = f.face((271, 0, 830), (0, 1, 0), (0.1176, 0, 1))
	m.solid(node, "seat.head.lid", back, kit.rounded([(84, -140), (84, 140), (-84, 140), (-84, -140)], 14), -6, 7, "seat", 3.0)
	for k, (u, v) in enumerate(((74, -128), (74, 128), (-74, 128), (-74, -128), (74, 0), (-74, 0))):
		m.screw(node, f"seat.head.bolt.{k}", back.moved(0, 0, 7), u, v, 5.0, "steel", 2.4)
	# the head's pad: a slate cover drawn over the box's front, a cushion on it, and the parachute's risers down either side
	pad = f.face((56, 0, 838), (0, -1, 0), (0.03, 0, 1))
	m.solid(node, "seat.head.rest", pad, kit.rounded([(118, -160), (104, 150), (-104, 150), (-118, -160)], 16), -4, 14, "leather", 6)
	cushion(m, f, node, "seat.head.cushion", (42, 0, 818), (0.03, 0, 1), (-1, 0, 0.03), 92, 176, 30, "leather", 26, 0.25, 12, 12, (1.0, 0.94))
	for k, u in enumerate((980, 992)):
		m.box(node, f"seat.head.bar.{k}", f((44, 0, u)), (8, 60 - 20 * k, 5), "black", np.array([f.aft, f.out, f.up]), bevel=2)
	# the channel over it: two cheeks and the panel leaning back between them
	w = wide(high)
	slab(m, f, node, "seat.head.panel", [(50, 996), (56, 992), (114, 1068), (108, 1072)], -w, w, "seat", 1.0)
	m.tube(node, "seat.head.rod", f(np.array([(56, -w, 1048), (56, w, 1048)])), [6, 6], "steel_dark", columns=12)
	for side, word in SIDES:
		sign = -side      # +1 where the face's right runs aft
		lean = (0, -side * 34 / 400, 1)      # the box's side leans in with its height
		def on(a, u, out=0.0, turn=0.0):
			# A place on the box's side
			return f.face((a, side * (wide(u) + out), u), (sign, 0, 0), lean).moved(0, 0, 0, turn)
		cheek = [(46, 958), (166, 973), (157, 1030), (112, 1077), (54, 1055), (40, 1003)]
		slab(m, f, node, f"seat.cheek.{word}", cheek, side * (w - 4), side * (w + 6), "seat", 1.6)
		slab(m, f, node, f"seat.cheek.shelf.{word}", [(84, 1014), (158, 1022), (157, 1032), (84, 1024)], side * (w + 2), side * (w + 20), "seat", 1.5)
		slab(m, f, node, f"seat.cheek.post.{word}", [(78, 958), (90, 959), (104, 1068), (94, 1064)], side * (w + 2), side * (w + 16), "seat", 1.5)
		m.tube(node, f"seat.cheek.pin.{word}", f(np.array([(110, side * (w - 2), 1070), (110, side * (w - 2), 1090), (110, side * (w - 2), 1094)])), [5, 5, 2.5], "steel_dark", columns=10)
		for k, (a, u) in enumerate(((104, 968), (124, 971), (144, 974), (158, 984), (104, 1004), (150, 1010), (118, 1056), (66, 1046))):
			m.screw(node, f"seat.cheek.screw.{word}.{k}", f.face((a, side * (w + 6), u), (sign, 0, 0), (0, 0, 1)), 0, 0, 3.6, "steel_dark", 1.4)
		# rivets along the box's top and rear edges and down the beams
		for k, a in enumerate((178, 206, 232)):
			m.screw(node, f"seat.head.rivet.{word}.{k}", on(a, 1003 + 50 * (a - 32) / 214 - 12), 0, 0, 3.2, "steel_dark", 1.2)
		for k, u in enumerate(np.linspace(1010, 700, 8)):
			m.screw(node, f"seat.head.rivet.{word}.{k + 3}", on(rear(u) - 11, u), 0, 0, 3.2, "steel_dark", 1.2)
		for k, u in enumerate(np.linspace(1004, 700, 9)):
			m.screw(node, f"seat.beam.rivet.{word}.{k}", f.face((rear(u) + 26, side * 104, u), (sign, 0, 0), (0, 0, 1)), 0, 0, 3.2, "steel_dark", 1.2)
		# the seat's number, and the warning, tall and narrow, leaning with the rear edge
		slope = -side * 6.6
		m.text("TYF052", on(190, 951, 0, slope), 0, 0, 17.0, node, out=1.0)
		plate = on(220, 884, 0, slope)
		m.solid(node, f"seat.danger.{word}", plate, kit.rounded(kit.rectangle(35, 110), 3), -4, 1.4, "red", 0.4)
		m.hazard(node, f"seat.danger.bars.{word}", plate.moved(7.5, -5), kit.rectangle(15, 76), 1.7, pitch=17, lean=-52)
		for k, letter in enumerate("DANGER"):
			m.text(letter, plate, -9.5, 45 - 16.4 * k, 11.5, node, out=1.7)
		for k, letters in enumerate(("DO", "NOT", "PULL")):
			m.text(letters, plate, 8, 49 - 6.6 * k, 4.4, node, out=1.7)
		m.text("HANDLE", plate, 0, -50.5, 5.2, node, out=1.7)
		# the raised box ahead of the number and the grey link that runs forward from it to the tube
		m.solid(node, f"seat.head.box.{word}", on(130, 918, 0, slope), kit.rounded(kit.rectangle(52, 44), 5), -5, 26, "black", 7.0)
		for k, piece in enumerate(([(108, 938), (56, 926), (34, 902), (50, 897), (98, 914)], [(84, 911), (54, 903), (60, 858), (80, 872)])):
			m.solid(node, f"seat.head.link.{word}.{k}", on(76, 916, 12), kit.rounded([((a - 76) * sign, u - 916) for a, u in piece], 3), -3, 3, "steel_dark", 0.8, foot=True)
		# the release unit low on its side: a cast block with a smaller one on it, its bolt, its pipe and the bare lever over a plate
		block = on(84, 806)
		m.solid(node, f"seat.unit.{word}", block, kit.rounded(kit.rectangle(58, 92), 4), -8, 34, "black", 4.0)
		m.solid(node, f"seat.unit.cap.{word}", block.moved(0, 14, 34), kit.rounded(kit.rectangle(34, 40), 3), -2, 12, "seat", 2.5)
		m.tube(node, f"seat.unit.bolt.{word}", f(np.array([(84, side * (wide(852) + 16), 846), (84, side * (wide(852) + 16), 862), (84, side * (wide(852) + 16), 862.5), (84, side * (wide(852) + 16), 874)])), [10, 10, 6, 6], "steel", columns=6)
		m.tube(node, f"seat.unit.pipe.{word}", f(fittings.smooth(np.array([(98, side * (wide(850) + 22), 838), (100, side * (wide(850) + 22), 868), (84, side * (wide(850) + 22), 892), (58, side * (wide(850) + 18), 900), (36, side * (wide(850) + 8), 892)], float), 22, closed=False)), 6.0, "black", columns=10)
		cover = [(122, 690), (206, 694), (212, 800), (196, 842), (124, 852)]
		m.solid(node, f"seat.cover.{word}", on(168, 770), kit.rounded([((a - 168) * sign, u - 770) for a, u in (cover if sign > 0 else cover[::-1])], 5), -6, 9, "seat", 2.0)
		m.tube(node, f"seat.lever.{word}", f(np.array([(200, side * (wide(845) + 12), 836), (160, side * (wide(845) + 17), 849), (116, side * (wide(845) + 17), 864)])), [3.4, 3.4, 3.4], "steel", columns=8)
		for k, (a, u) in enumerate(((194, 852), (166, 866), (140, 874))):
			m.box(node, f"seat.lever.lug.{word}.{k}", f((a, side * (wide(845) + 12), u)), (4, 8, 13), "steel", np.array([f.aft, f.out, f.up]), bevel=1.5)
		for k, u in enumerate((800, 768)):
			m.flat(node, f"seat.cover.arrow.{word}.{k}", on(158, u, 9.6), np.array([(-8, 10), (8, 10), (0, -10)]), 0.4, "white")
		m.turned(node, f"seat.ring.{word}", on(186, 716, 9), 0, 0, [(10.5, -2), (10.5, 4), (9, 5.5)], "steel", 20, top="dark")
		# the speed probes: a dark tube down each side of the pad, then the grey hose that carries on out over the shoulder and down
		tube = [(16, side * 128, 1002), (18, side * 128, 940), (18.2, side * 128, 938), (17, side * 128, 905)]
		m.tube(node, f"seat.probe.{word}", f(np.array(tube)), [13, 13, 11, 11], "black", columns=18)
		m.tube(node, f"seat.probe.collar.{word}", f(np.array([(16, side * 128, 990), (16, side * 128, 976)])), [14.5, 14.5], "steel_dark", columns=18)
		m.box(node, f"seat.probe.clamp.{word}", f((34, side * (w - 8), 962)), (18, 10, 13), "black", np.array([f.aft, f.out, f.up]), bevel=3)
		line = [(17, side * 128, 912), (11, side * 128, 870), (2, side * 128, 812), (-6, side * 131, 762), (4, side * 150, 726), (45, side * 190, 702), (95, side * 226, 686), (138, side * 243, 656), (160, side * 247, 620), (159, side * 247, 580), (157, side * 247, 548)]
		p = fittings.smooth(np.array(line, float), 110, closed=False)
		m.tube(node, f"seat.hose.{word}", f(p), 14.5 + 0.35 * (np.arange(110) % 2), "hose", columns=14)
		m.tube(node, f"seat.hose.foot.{word}", f(np.array([(157, side * 247, 552), (156, side * 247, 508)])), [16.5, 16.5], "black", columns=14)
		strap(m, f, node, f"seat.riser.{word}", [(62, side * 74, 998), (36, side * 74, 992), (26, side * 73, 940), (22, side * 71, 850), (22, side * 66, 745), (15, side * 46, 692), (8, side * 25, 660), (6, side * 23, 586)], 44, "webbing", over=[(-0.4, 0, 1), (-1, 0, 0.4), (-1, 0, 0), (-1, 0, 0), (-1, 0, 0), (-1, 0, 0), (-1, 0, 0), (-1, 0, 0)])
		# a cartridge lying fore and aft at the shoulder, its bright end forward
		m.tube(node, f"seat.canister.{word}", f(np.array([(236, side * 206, 636), (92, side * 206, 636), (88, side * 206, 636), (78, side * 206, 636)])), [30, 30, 27, 27], "black", columns=26)
		m.turned(node, f"seat.canister.end.{word}", f.face((78, side * 206, 636), (0, -1, 0), (0, 0, 1)), 0, 0, [(25, -1), (25, 3), (22, 5)], "tin", 26)
		m.box(node, f"seat.shoulder.block.{word}", f((150, side * 150, 600)), (60, 44, 60), "seat", np.array([f.aft, f.out, f.up]), bevel=6)
	strap(m, f, node, "seat.riser.cross", [(6, -64, 664), (1, -32, 656), (0, 0, 654), (1, 32, 656), (6, 64, 664)], 26, "tan", over=(-1, 0, 0))
	m.tube(node, "seat.shoulder.cord", f(np.array([(-26.5, -48, 606), (-30, 0, 604), (-26.5, 48, 606)])), [3, 3, 3], "white", columns=8)
	m.box(node, "seat.neck", f((150, 0, 632)), (90, 130, 34), "seat", np.array([f.aft, f.out, f.up]), bevel=8)


def guns(m, f, half):
	# Behind the seat, on the aircraft: the twin tubes it rides up, their crossbeams, and the rails
	for side, word in SIDES:
		m.tube("fixed", f"seat.gun.{word}", f(np.array([(196, side * 104, -170), (196, side * 104, 500), (196, side * 104, 506), (196, side * 104, 640)])), [44, 44, 38, 38], "seat", columns=26)
		m.tube("fixed", f"seat.gun.cap.{word}", f(np.array([(196, side * 104, 640), (196, side * 104, 668), (196, side * 104, 672), (196, side * 104, 690)])), [46, 46, 24, 24], "black", columns=22)
		m.tube("fixed", f"seat.pipe.{word}", f(np.array([(150, side * 182, -60), (152, side * 182, 380), (156, side * 176, 470)])), [17, 17, 17], "steel", columns=16)
		m.box("fixed", f"seat.rail.{word}", f((262, side * 62, 220)), (14, 12, 430), "metal", np.array([f.aft, f.out, f.up]), bevel=2)
		for k, u in enumerate((-60, 210, 470)):
			m.box("fixed", f"seat.clamp.{word}.{k}", f((206, side * 104, u)), (58, 54, 16), "seat", np.array([f.aft, f.out, f.up]), bevel=5)
	for k, u in enumerate((-120, 60, 330, 560)):
		m.box("fixed", f"seat.beam.{k}", f((224, 0, u)), (26, 150, 22), "seat", np.array([f.aft, f.out, f.up]), bevel=5)
