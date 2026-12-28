# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ejection seat (Martin-Baker's Mk 16F) from the pilot's own place. Its headbox, tubes and side plates stand where the
# exterior's photos put them (../crew.py); the pan, the cushions, the harness, the firing loop and what is mounted round
# them are read off three cockpit photos and the maker's seat on show, their depths guessed. Millimetres. numpy only.
import numpy as np

import crew
from cockpit import kit
from cockpit.forms import SIDES, Frame, buckle, cushion, smooth, strap, unit
from cockpit.front import plate
from cockpit.hands import facing, toward

FINISHES = {"cockpit": "case", "black": "black", "cloth": "cloth", "webbing": "webbing", "strip": "yellow", "steel": "steel", "label": "label", "sensor": "screen", "cover": "cover", "mirror": "tin", "glass": "glass"}
RAIL = unit((0.330, 0, 0.944))      # the way it slides, along its back
PLAIN = Frame((0, 0, 0), 0.0)


class Shared:
	# The exterior's own cockpit parts (../crew.py) standing in this one, on a node of its own
	def __init__(self, model, node="fixed", skipped=()):
		self.model, self.node, self.skipped = model, node, tuple(skipped)

	def named(self, finish):
		return (lambda i, j: FINISHES[finish(i, j)]) if callable(finish) else FINISHES[finish]

	def loft(self, node, name, rings, finish, **how):
		if not name.startswith(self.skipped):
			self.model.loft(self.node, name, rings, self.named(finish), **how)

	def pair(self, node, name, rings, finish, inside=None, **how):
		if not name.startswith(self.skipped):
			self.model.pair(self.node, name, rings, self.named(finish), inside, **how)

	def cap(self, node, name, ring, finish, inside, **how):
		if not name.startswith(self.skipped):
			self.model.cap(self.node, name, ring, self.named(finish), inside, **how)

	def tube(self, node, name, line, radius, finish, **how):
		if not name.startswith(self.skipped):
			self.model.tube(self.node, name, line, radius, self.named(finish), **how)

	def box(self, node, name, middle, half, finish, **how):
		if not name.startswith(self.skipped):
			self.model.box(self.node, name, middle, half, self.named(finish), **how)


def pan(m, node):
	# The cushion in two halves over a black tub, narrow panels stepped up the back between them
	along, over = unit((-0.965, 0, 0.262)), unit((0.262, 0, 0.965))
	at = lambda s, y, up=0.0: np.array([s, y, 512 - (s - 3480) * 0.272 + up])      # its top's plane: high at the knees
	for side, word in SIDES:
		cushion(m, PLAIN, node, f"seat.cushion.{word}", at(3650, side * 104, -34), along, over, 178, 404, 40, "cushion", 34, 0.2, rows=22, columns=16, taper=(0.92, 1.06))
		m.tube(node, f"seat.seam.{word}", np.array([at(s, side * 15, 1 - 9 * ((s - 3655) / 196) ** 2) for s in np.linspace(3470, 3840, 18)]), 1.6, "cushion_dark", columns=6)
	m.box(node, "seat.pan.middle", at(3660, 0, -30), (190, 30, 14), "cushion_dark", axes=[along, (0, 1, 0), over], bevel=6)
	# the tub: its lip across the front, scooped for the legs, and its sides, pale where boots rub them
	front = toward((3440, 0, 470), (0, 1, 0), over, (-1, 0, 0.1))
	m.solid(node, "seat.lip", front, kit.rounded([(218, -120), (218, 26), (176, 34), (120, 16), (58, 30), (-58, 30), (-120, 16), (-176, 34), (-218, 26), (-218, -120)], 8), -14, 3, "black", 2.0, foot=True)
	for side, word in SIDES:
		outline = [(3436, 0, 300), (3428, 0, 520), (3452, 0, 596), (3476, 0, 612), (3520, 0, 566), (3860, 0, 496), (4010, 0, 640), (4120, 0, 930), (4300, 0, 930), (4010, 0, 250), (3900, 0, 214), (3560, 0, 230)]
		face = toward((0, side * 214, 0), (1, 0, 0), (0, 0, 1), (0, side, 0))
		q = np.array([face.of(np.array([s, side * 214, z]))[:2] for s, _, z in outline])
		m.solid(node, f"seat.side.{word}", face, q, -8, 8, "black", 2.0, foot=True)
		rail = np.array([(3452, side * 214, 600), (3476, side * 214, 616), (3520, side * 214, 570), (3690, side * 214, 535), (3860, side * 214, 500)], float)
		m.tube(node, f"seat.side.edge.{word}", rail, 3.4, "worn", columns=8)
		for i, s in enumerate((3500, 3580, 3660, 3740, 3820)):
			m.screw(node, f"seat.side.screw.{word}.{i}", toward((s, side * 205.6, 520 - (s - 3500) * 0.2), (1, 0, 0), (0, 0, 1), (0, -side, 0)), 0, 0, 3.4, "steel")


def back(m, node):
	# The back's cushion: narrow panels one over another between two padded sides, and the straps lying on it
	low, high = np.array([3893.0, 0, 520]), np.array([4092.0, 0, 1012])
	way, over = unit(high - low), unit((-0.928, 0, 0.373))
	at = lambda t, y, out=0.0: low + (high - low) * t + np.array([0, y, 0]) + over * out
	cushion(m, PLAIN, node, "seat.back.pad", at(0.5, 0, 6), way, over, 320, 520, 22, "cushion", 26, 0.2, rows=20, columns=18)
	for k in range(7):
		cushion(m, PLAIN, node, f"seat.back.panel.{k}", at(0.10 + k * 0.128, 0, 20), way, over, 150 - 4 * k, 60, 13, "cushion", 13, 0.25, rows=8, columns=12)
	for side, word in SIDES:
		cushion(m, PLAIN, node, f"seat.back.side.{word}", at(0.5, side * 122, 18), way, over, 62, 470, 18, "cushion_dark", 18, 0.25, rows=16, columns=8)
		line = [at(1.1, side * 62, 2), at(1.0, side * 66, 36), at(0.8, side * 74, 41), at(0.55, side * 84, 42), at(0.3, side * 96, 42), at(0.12, side * 110, 40)]
		strap(m, PLAIN, node, f"seat.shoulder.{word}", line, 46, "webbing", over=over, thick=2.8)
		buckle(m, PLAIN, node, f"seat.shoulder.buckle.{word}", at(0.34, side * 94, 45), way, over, 60, 40)


def harness(m, node):
	# The crotch strap up to the round release, and the lap straps thrown back over the pan's sides
	along, over = unit((-0.965, 0, 0.262)), unit((0.262, 0, 0.965))
	at = lambda s, y, up=0.0: np.array([s, y, 512 - (s - 3480) * 0.272 + up])
	line = [at(3540, 4, -6), at(3560, 6, 16), at(3610, 10, 20), at(3680, 16, 18), at(3730, 22, 20)]
	strap(m, PLAIN, node, "seat.crotch", line, 44, "webbing", over=over, thick=3.0)
	for side in (-1, 1):
		strap(m, PLAIN, node, f"seat.crotch.stitch.{side}", [p + over * 1.9 + [0, side * 12, 0] for p in line[1:]], 1.4, "stitch", over=over, thick=0.8)
	release = facing(at(3757, 27, 22), over)
	m.solid(node, "seat.release.plate", release, kit.rounded([(30, -20), (24, 58), (-24, 58), (-30, -20)], 10), -7, 0, "steel_dark", 1.5, foot=True)
	m.turned(node, "seat.release", release, 0, -4, [(39, -2), (40, 2), (40, 13), (37, 16)], "rose", 40)
	m.solid(node, "seat.release.bar", release, kit.rounded([(13, -46), (17, 0), (14, 38), (-14, 38), (-17, 0), (-13, -46)], 6), 14, 20, "black", 2.0)
	m.turned(node, "seat.release.hub", release, 0, -4, [(9, 19), (9, 22), (7, 23)], "steel_dark", 20)
	for i, (a, b) in enumerate((((-7, 16), (-1, 26)), ((-1, 16), (5, 26)), ((5, 16), (9, 23)))):
		m.flat(node, f"seat.release.mark.{i}", release, np.array([(a[0] - 1.4, a[1]), (a[0] + 1.4, a[1]), (b[0] + 1.4, b[1]), (b[0] - 1.4, b[1])], float), 20.2, "white")
	for side, word in SIDES:
		line = [at(3870, side * 190, -8), at(3800, side * 196, 34), at(3742, side * 210, 60), at(3712, side * 230, 56), at(3694, side * 246, 34), at(3686, side * 254, 2)]
		strap(m, PLAIN, node, f"seat.lap.{word}", line, 44, "webbing", over=[over, unit((0.2, side * 0.3, 1)), unit((0.1, side * 0.6, 1)), unit((-0.2, side * 1.0, 0.6)), unit((-0.2, side * 1.0, 0.2))], thick=3.0)
		buckle(m, PLAIN, node, f"seat.lap.buckle.{word}", at(3762, side * 204, 58), unit((-0.8, side * 0.12, 0.45)), unit((0.3, side * 0.2, 1)), 62, 44)


def loop(m, node):
	# The firing loop on the pan's front between the knees, black and yellow, its red flag under it
	foot = np.array([3512.0, 0, 524])
	rise = unit((-0.24, 0, 0.97))
	m.box(node, "seat.loop.block", foot + [6, 0, -16], (30, 44, 20), "case", bevel=5)
	pull = m.control("eject", foot, "slide", rise, [[0, 0], [1, 55]], parent=node, positions=2, rest=0, grip=(foot + rise * 60, 36))
	f = toward(foot, (0, 1, 0), rise, (1, 0, 0.2))
	line = smooth(np.array([(-17, -6), (-22, 18), (-38, 42), (-44, 62), (-34, 78), (0, 84), (34, 78), (44, 62), (38, 42), (22, 18), (17, -6)], float), 58, closed=False)
	places = f.at(line[:, 0], line[:, 1], 6 * np.sin(np.linspace(0, np.pi, len(line))))
	step = 4
	for k in range(0, len(places) - 1, step):      # wound in two colours
		m.tube(pull, f"seat.loop.{k // step}", places[k : k + step + 1], 7.6, "yellow" if (k // step) % 2 else "black", columns=14)
	# the red cloth that covers it, thrown forward in two folds
	for word, line, over in (("port", [(3536, -40, 548), (3518, -44, 584), (3500, -34, 606), (3494, -10, 610), (3500, 8, 598)], [(0.4, -0.9, 0.2), (0.2, -0.8, 0.5), (0.1, -0.5, 0.9), (0.2, 0.2, 1), (0.3, 0.6, 0.8)]), ("starboard", [(3530, -6, 566), (3516, 0, 590), (3508, 18, 600), (3508, 38, 588), (3512, 48, 562)], [(0.7, -0.4, 0.5), (0.4, -0.4, 0.9), (0.3, 0.2, 1), (0.3, 0.7, 0.7), (0.3, 0.9, 0.2)])):
		strap(m, PLAIN, node, f"seat.loop.flag.{word}", [np.array(p, float) for p in line], 30, "flag", over=[unit(np.array(o, float)) for o in over], thick=1.4)

def fittings(m, node):
	# The safety lever and the handles down the pan's sides, the anti-g connection, hose and lanyard to port
	hinge = np.array([3560.0, 231, 612])
	lever = m.control("seat_safety", hinge, "rotate", (0, 1, 0), [[0, 0], [1, 1.1]], parent=node, positions=2, rest=0, grip=((3536, 232, 646), 22))
	face = toward((3538, 236, 644), unit((-0.62, 0, 0.78)), unit((0.78, 0, 0.62)), (0, -1, 0))
	face = facing((3540, 233, 645), (0.55, -0.45, 0.70))
	m.solid(lever, "seat.safe", face, kit.rounded([(15, -20), (15, 20), (6, 27), (-8, 27), (-15, 18), (-15, -18), (-8, -27), (6, -27)], 3), -16, 3, "black", 1.6, foot=True)
	m.solid(lever, "seat.safe.face", face, kit.rounded([(3, -17), (3, 17), (-3, 22), (-11, 16), (-11, -14), (-5, -20)], 2), 2.5, 4.2, "orange", 0.5)
	m.solid(lever, "seat.safe.tag", face, kit.rectangle(8, 38, 1.5) + [10, 0], 2.5, 4.2, "orange", 0.5)
	m.painted("SAFE", face.moved(10, 0, 0, 90), 0, 0, 5.4, lever, out=4.35)
	m.tube(lever, "seat.safe.arm", np.array([hinge + [0, -4, 0], [3550, 230, 628], [3542, 232, 642]], float), 6, "steel_dark", columns=12)
	m.turned(node, "seat.safe.boss", toward(hinge + [0, -10, 0], (1, 0, 0), (0, 0, 1), (0, -1, 0)), 0, 0, [(13, -14), (13, 2), (10, 5)], "black", 20)
	button = toward((3599, 212, 540), (1, 0, 0), (0, 0, 1), (0, -1, 0.6))
	m.turned(node, "seat.knob", button, 0, 0, [(3, -4), (3, 8), (6.5, 9), (6.5, 15), (4, 17)], "yellow", 18)
	for side, word, words in ((-1, "left", "EGRESS"), (1, "right", "MANUAL OVERRIDE")):
		a, b = np.array([3556.0, side * 222, 600]), np.array([3668.0, side * 226, 512])
		bar = toward((a + b) / 2, unit(b - a), np.cross(unit(b - a), (0, side, 0)), (0.25, -side * 0.75, 0.6))
		long = np.linalg.norm(b - a) / 2
		m.solid(node, f"seat.handle.{word}", bar, kit.rectangle(2 * long, 17, 4), -9, 3, "black", 2.0, foot=True)
		m.solid(node, f"seat.handle.label.{word}", bar, kit.rectangle(2 * long - 18, 12, 1.5), 2.5, 4.0, "yellow", 0.4)
		sign = 1 if bar.across[0] * -side > 0 else -1
		m.painted(words, bar if sign > 0 else bar.moved(0, 0, 0, 180), 0, 0, 7.0 if len(words) < 8 else 5.0, node, out=4.15)
	unit_ = np.array([3884.0, -242, 540])      # the anti-g and oxygen connection
	m.box(node, "seat.service", unit_, (64, 20, 34), "teal", bevel=5)
	m.box(node, "seat.service.plate", unit_ + [-6, 22, 8], (44, 3, 18), "steel", bevel=1)
	for i, x in enumerate((-34, 0, 30)):
		m.turned(node, f"seat.service.port.{i}", facing(unit_ + [x, 0, 34], (0, 0, 1)), 0, 0, [(13, -2), (13, 8), (10, 10), (8, 4)], "steel_dark", 20)
	hose = smooth(np.array([(3852, -242, 574), (3826, -246, 640), (3850, -240, 716), (3930, -236, 760), (4040, -240, 742), (4150, -252, 660), (4210, -262, 560)], float), 90, closed=False)
	ripple = 10.5 + 0.5 * np.cos(np.arange(90) * np.pi)
	m.tube(node, "seat.hose", hose, ripple, "hose", columns=16)
	m.tube(node, "seat.hose.end", hose[:7] * [1, 1, 1], 13.5, "steel_dark", columns=18)
	line = smooth(np.array([(3716, -232, 548), (3752, -236, 566), (3790, -238, 556), (3830, -240, 566)], float), 30, closed=False)
	m.tube(node, "seat.lanyard", line, 6 + 1.0 * np.cos(np.arange(30) * 2.1), "pink", columns=12)


def head(m, node):
	# What the photos from behind show on the exterior's headbox: rivets round its lid, its label, the pad's points
	side = Shared(m, node, ("seat.pan", "seat.cushion", "seat.lining", "seat.handle", "seat.side", "seat.label"))
	crew.seat(side)
	lid = kit.Face((4575, 0, 1277), (0, 1, 0), unit((-0.89, 0, 0.445)))
	lid = lid if lid.normal[2] > 0 else kit.Face(lid.middle, -lid.across, lid.up)
	m.solid(node, "seat.box.lid", lid, kit.rounded([(46, -64), (46, 40), (-46, 40), (-46, -64)], 12), -2, 3.5, "black", 1.5)
	for i, (u, v) in enumerate([(x, 62) for x in (-120, -80, -40, 0, 40, 80, 120)] + [(x, y) for x in (-128, 128) for y in (30, -10, -50)] + [(x, y) for x in (-62, 62) for y in (40, 0, -40)]):
		m.turned(node, f"seat.box.rivet.{i}", lid, u, v, [(4.4, -1), (4.4, 1.2), (3.0, 2.6)], "steel", 10)
	for s_, word in SIDES:
		label = toward((4478, s_ * 150.8, 1238), unit((-1, 0, 0.42)) * -s_, (0, 0, 1), (0, s_, 0))
		m.solid(node, f"seat.label.{word}", label, kit.rectangle(76, 104, 2), -1, 0.8, "label", 0.2)
		m.painted("DANGER", label.moved(0, 36), 0, 0, 14, node, "yellow", out=0.95)
		m.hazard(node, f"seat.label.stripe.{word}", label, kit.rectangle(62, 24) + [0, 8], 0.95, pitch=13)
		for k in range(4):
			m.painted("EJECTION SEAT" if k % 2 else "EXPLOSIVE", label.moved(0, -14 - 9 * k), 0, 0, 5, node, "yellow", out=0.95)


def build(m):
	node = m.control("seat_bucket", (3900, 0, 500), "slide", RAIL, [[-1, -55], [0, 0], [1, 55]], positions=None, flown=True)
	head(m, node)
	pan(m, node)
	back(m, node)
	harness(m, node)
	loop(m, node)
	fittings(m, node)
	# the rails it slides on, down the bulkhead behind it, and the floor's plate under it
	for side, word in SIDES:
		a, b = np.array([4070.0, side * 172, 214]), np.array([4392.0, side * 172, 1136])
		m.box("fixed", f"seat.rail.{word}", (a + b) / 2 + [46, 0, 0], (np.linalg.norm(b - a) / 2, 15, 12), "steel_dark", axes=[unit(b - a), (0, 1, 0), np.cross(unit(b - a), (0, 1, 0))], bevel=3)
