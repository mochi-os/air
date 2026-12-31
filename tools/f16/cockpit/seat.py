# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The ACES II seat from the pilot's own place. Its frame, headbox and rails are the exterior's (../pit.py); the cushion,
# the harness lying open on it, the handle and the arming lever are read off flickr4542377490 and flickr4133245772, their
# depths guessed. FS, BL, WL, inches. numpy only.
import numpy as np

import pit
from cockpit import chart
from cockpit import kit
from cockpit import panels
from cockpit.forms import SIDES, Frame, buckle, cushion, smooth, strap, unit
from cockpit.front import Shared
from cockpit.hands import crest, toward

I = kit.I
# The cushion on the pan, inches: ahead along it from the pan's middle and out. One pad with a notch for the ejection handle, as flickr4542377490 and
# flickr4133245772 have it; its height, its roll and its folds are guessed
CUSHION = {"outline": kit.rounded([(-1.6, -8.5), (13.4, -8.5), (13.4, -3.25), (9.1, -3.25), (9.1, 3.25), (13.4, 3.25), (13.4, 8.5), (-1.6, 8.5)], [1.0, 1.7, 1.1, 0.9, 0.9, 1.1, 1.7, 1.0], 10), "crown": 1.75, "roll": 0.85}
LIFT = 24.0      # the pan rises this much toward the knees, degrees: its front at FS 122, WL 110 in both photos
TRAVEL = 2.5      # the seat's motor, inches up and down its rails; the switch that runs it is the console's (panels.json seat_adjust)


def rim(places):
	# How far each (ahead, out) lies in from the cushion's edge, inches
	a = CUSHION["outline"]
	b = np.roll(a, -1, 0) - a
	p = np.asarray(places, float).reshape(-1, 1, 2)
	t = np.clip(((p - a) * b).sum(2) / np.maximum((b * b).sum(1), 1e-12), 0, 1)
	return np.linalg.norm(p - a - t[..., None] * b, axis=2).min(1).reshape(np.shape(places)[:-1])


def top(ahead, y, folds=True):
	# How high the cushion's top stands over the pan there, inches: rolled over at its edge, hollowed where the pilot sits, creased athwart
	ahead, y = np.broadcast_arrays(np.asarray(ahead, float), np.asarray(y, float))
	places = np.stack([ahead, y], -1)
	d = np.clip(rim(places) / CUSHION["roll"], 0, 1)
	high = CUSHION["crown"] - CUSHION["roll"] * (1 - np.sqrt(1 - (1 - d) ** 2)) - 0.28 * np.exp(-(((ahead - 3.0) / 4.0) ** 2) - (y / 5.0) ** 2)
	if folds:
		q = np.stack([ahead / 1.15, y / 4.2, 0 * y], -1).reshape(-1, 3)
		high = high + np.clip(d * 1.4, 0, 1) * (0.26 * (chart.noise(q + 11, 1.0, 2) - 0.5) + 0.10 * (chart.noise(q * 2.3 + 40, 1.0, 1) - 0.5)).reshape(ahead.shape)
	return high


def pad(m, g, node, at):
	# The cushion: its top as a net over the outline, its side below, and the welt sewn round it
	line = CUSHION["outline"]

	def spans(x):
		# Where a cut athwart at x crosses the edge
		a, b = line[:, 0] - x, np.roll(line[:, 0], -1) - x
		k = np.nonzero((a < 0) != (b < 0))[0]
		return np.sort(line[k, 1] + (np.roll(line[:, 1], -1) - line[:, 1])[k] * a[k] / (a[k] - b[k]))
	ease = lambda n: 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))
	notch = line[np.abs(line[:, 1]) < 3.0][:, 0].min()
	back, front = line[:, 0].min() + 0.004, line[:, 0].max() - 0.004
	edge = np.abs(line[np.abs(line[:, 0] - notch) < 0.01][:, 1]).max()
	mix = lambda a, b, t: a + (b - a) * t
	one = np.concatenate([back + 1.3 * (1 - np.cos(np.linspace(0, np.pi / 2, 9))), np.linspace(back + 1.3, notch - 0.9, 26)[1:], notch - 0.9 * (1 - np.sin(np.linspace(0, np.pi / 2, 8)))[1:]])
	rows = []
	for x in one:
		low, high = spans(x)[[0, -1]]
		y = np.concatenate([mix(low, -edge, ease(17)), np.linspace(-edge, edge, 19)[1:-1], mix(edge, high, ease(17))])
		rows.append([at(x, b, h) for b, h in zip(y, top(np.full(len(y), x), y))])
	m.loft(node, "seat.cushion", g(np.array(rows)), "cushion", inside=g(at(4, 0, -20)))
	two = np.concatenate([[notch], notch + 0.9 * (1 - np.cos(np.linspace(0, np.pi / 2, 9)))[1:], np.linspace(notch + 0.9, front - 1.3, 9)[1:], front - 1.3 * (1 - np.sin(np.linspace(0, np.pi / 2, 11)))[1:]])
	for side, word in SIDES:
		rows = []
		for i, x in enumerate(two):
			cut = spans(x + (0.002 if i == 0 else 0))
			y = mix(edge if i == 0 else cut[2], cut[3], ease(17)) if len(cut) == 4 else np.linspace(edge, cut[-1], 17)
			rows.append([at(x, side * b, h) for b, h in zip(y, top(np.full(len(y), x), side * y))])
		m.loft(node, f"seat.cushion.{word}", g(np.array(rows)), "cushion", inside=g(at(11, side * 6, -20)))
	round_ = smooth(np.column_stack([line, 0 * line[:, 0]]), 220)[:, :2]
	way = np.roll(round_, -1, 0) - np.roll(round_, 1, 0)
	out = np.stack([way[:, 1], -way[:, 0]], 1) / np.linalg.norm(way, axis=1, keepdims=True)
	out *= np.sign((out * (round_ - [5.0, 0])).sum())
	low = CUSHION["crown"] - CUSHION["roll"]
	m.loft(node, "seat.cushion.side", g(np.array([[at(x + o * n[0], y + o * n[1], h) for (x, y), n in zip(round_, out)] for o, h in ((0.0, low), (0.07, low - 0.25), (0.08, low - 0.6), (0.0, low - 1.0), (-0.1, -0.45))])), "cushion", closed=True, round_=4)
	seam = [at(x - 0.2 * n[0], y - 0.2 * n[1], float(top(x - 0.2 * n[0], y - 0.2 * n[1], False)) + 0.03) for (x, y), n in zip(round_, out)]
	m.tube(node, "seat.cushion.welt", g(np.array(seam + seam[:1])), 2.3, "cushion_dark", columns=8, ends=False)


def build(m):
	node = m.control("seat_bucket", pit.SEAT * I, "slide", (np.sin(pit.LEAN), 0, np.cos(pit.LEAN)), [[-1, -TRAVEL * I], [0, 0], [1, TRAVEL * I]], positions=None, flown=True)
	pit.seat(Shared(m, ("seat.cushion", "seat.handle", "seat.back"), node))
	seated = lambda a, y, u: pit.seated(a, y, u) * I
	g = Frame((pit.SEAT + [0, 0, 0.9]) * I, 0.0)      # level: aft, out, up, millimetres; the seat's motor at its middle
	a = np.radians(LIFT)
	fore, over = np.array([-np.cos(a), 0, np.sin(a)]), np.array([np.sin(a), 0, np.cos(a)])
	at = lambda ahead, y, height: fore * ahead * I + np.array([0, y * I, 0]) + over * height * I
	pad(m, g, node, at)
	# --- the pan under it: a tub with its front lip, and the plate the handle comes out of. Its sides cap the exterior's own (../pit.py seat.pan),
	# one strip 1.2 in wide with them, as wide against the harness lock's plate as flickr4542377490 has it
	for side, word in SIDES:
		outline = [(4.5, -7.5), (4.5, 1.22), (1.6, 1.22), (-12.4, crest(-12.4)), (-13.0, 7.9), (-12.0, -7.5)]
		wide = 9.1 if side < 0 else 8.85      # the stick's hand rest stands over the starboard one as the seat rides up
		face = g.face((0, min(side * 7.88, side * wide) * I, 0), (-1, 0, 0), (0, 0, 1))
		m.solid(node, f"seat.tub.{word}", face, np.array([(-x * I, z * I) for x, z in outline])[::-1], 0, (wide - 7.88) * I, "frame", 2.0, foot=True)
		for k, x in enumerate((-11.4, -7.6, -3.0, 1.2)):
			inner = toward(g((x * I, side * 7.88 * I, (crest(x) - 0.5) * I)), (1, 0, 0), (0, 0, 1), (0, -side, 0))
			m.turned(node, f"seat.tub.rivet.{word}.{k}", inner, 0, 0, [(3.4, -0.2), (3.4, 0.9), (2.2, 1.7)], "steel", 10)
	# the shoulder harness's lock on the port side's top, its slot and its words: flickr4542377490
	ahead = unit(np.array([-1.0, 0, np.tan(pit.LEAN)]))
	plate = toward(g(np.array([-3.4, -8.49, crest(-3.4)]) * I), ahead, (0, -1, 0), (0, 0, 1))
	m.solid(node, "seat.lock", plate, kit.rectangle(4.4 * I, 0.44 * I, 1.5), -0.6, 0.7, "black", 0.3)
	m.flat(node, "seat.lock.slot", plate, kit.rectangle(2.2 * I, 0.11 * I, 1.2) + [0.1 * I, 0.11 * I], 0.8, "dark")
	m.box(node, "seat.lock.knob", plate.at(1.02 * I, 0.11 * I, 3.0), np.array([0.13 * I, 1.3, 3.2]), "steel", axes=np.array([plate.across, plate.up, plate.normal]), bevel=0.5)
	for words, u, v, high in (("UNLOCKED", -1.62, 0.09, 0.105), ("LOCKED", 1.72, 0.09, 0.105), ("SHOULDER HARNESS", 0.05, -0.1, 0.13)):
		m.painted(words, plate, u * I, v * I, high * I, node, finish="white", out=0.85)
	front = toward(g(at(13.3, 0, -2.6)), (0, 1, 0), over, (-1, 0, 0.1))
	m.solid(node, "seat.lip", front, kit.rectangle(17.0 * I, 5.0 * I, 8), -10, 4, "frame", 2.0, foot=True)
	well = toward(g(at(11.0, 0, 0.1)), (0, 1, 0), fore, over)
	m.solid(node, "seat.well", well, kit.rectangle(6.3 * I, 4.8 * I, 5), -8, 0, "frame", 1.5, foot=True)
	for u, v in ((-1.6, -1.8), (1.6, -1.8), (-1.6, 1.8), (1.6, 1.8)):
		m.screw(node, f"seat.well.screw.{u}.{v}", well, u * I, v * I, 3.4)
	# --- the ejection handle: a yellow loop standing between the thighs, its label across the top
	foot = g(at(12.4, 0, 0.1))
	rise = unit(np.array([-0.10, 0, 0.99]))
	pull = m.control("eject", foot, "slide", rise, [[0, 0], [1, 2.2 * I]], parent=node, positions=2, rest=0, grip=(foot + rise * 2.6 * I, 1.5 * I))
	loop = toward(foot, (0, 1, 0), rise, (1, 0, 0))
	line = smooth(np.array([(0.55, 0.0), (0.75, 0.5), (1.35, 1.0), (1.9, 1.8), (2.15, 2.9), (1.85, 3.65), (1.0, 3.86), (0, 3.9), (-1.0, 3.86), (-1.85, 3.65), (-2.15, 2.9), (-1.9, 1.8), (-1.35, 1.0), (-0.75, 0.5), (-0.55, 0.0)]) * I, 60, closed=False)
	m.tube(pull, "seat.handle", loop.at(line[:, 0], line[:, 1]), 0.29 * I, "yellow", columns=16)
	m.box(pull, "seat.handle.neck", loop.at(0, 0.0, 0), np.array([0.42, 0.75, 0.55]) * I, "metal", bevel=4)
	label = toward(loop.at(0, 3.92 * I, 0.31 * I), (0, 1, 0), rise, (1, 0, 0.3))
	m.solid(pull, "seat.handle.label", label, kit.rectangle(4.1 * I, 0.62 * I, 3), -3, 1.4, "yellow", 0.6, foot=True)
	for side, word in SIDES:
		m.hazard(pull, f"seat.handle.stripe.{word}", label, kit.rectangle(0.62 * I, 0.56 * I) + [side * 1.72 * I, 0], 1.5, pitch=8.0)
	m.painted("PULL TO EJECT", label, 0, 0, 0.27 * I, pull, out=1.55)
	# --- the ejection lever beside the pan's port edge, its label toward the pilot: on flickr4542377490's lines of sight, 2.8 in over the
	# panel beside it, which it clears with the seat at the bottom of its rails. flickr4133245772 has another seat's, at another angle. The
	# photo's leans 14 degrees outboard: 5 leaves room for the gear handle's wheel as the seat rides up past it
	# Up and forward it locks the seat, as both photos have it; armed it lies back and down along the bucket's side, its words underneath
	# (ejectionsite.com/acesiitech.htm): how far down is a guess, and so is the hinge's slant, which lays it outside the bucket's side
	flag = panels.face(panels.FACTS["gear"]).moved(4.33 * I, -2.89 * I, 2.8 * I, -5.0)
	lever = m.control("ejection_arm", flag.at(0, -1.5 * I, -2), "rotate", flag.across * np.cos(0.3) + flag.normal * np.sin(0.3), [[0, 0], [1, 2.53]], parent=node, positions=2, rest=0, grip=(flag.at(0, 0, 5), 20))
	body = flag.moved(0, 0.3 * I)
	m.solid(lever, "seat.arm", body, kit.rectangle(1.02 * I, 3.5 * I, 7), -5, 3, "frame", 1.2, foot=True)
	m.solid(lever, "seat.arm.flag", flag, kit.rectangle(0.83 * I, 2.14 * I, 3), 2.5, 4.4, "yellow", 0.4)
	m.flat(lever, "seat.arm.strip", flag, kit.rectangle(0.25 * I, 2.1 * I), 4.5, "black")
	for side, word in SIDES:
		for k in range(8):      # a row of black diamonds either side of the words
			m.flat(lever, f"seat.arm.diamond.{word}.{k}", flag, np.array([(0, -1.0), (1.0, 0), (0, 1.0), (-1.0, 0)]) * 1.6 + [side * 0.27 * I, (k - 3.5) * 0.26 * I], 4.5, "black")
	m.painted("EJECTION CONTROLS LOCKED", flag.moved(0, 0, 0, -90), 0, 0, 0.108 * I, lever, finish="white", out=4.6)
	foot = flag.at(0, -1.5 * I, -2)
	m.tube(node, "seat.arm.lug", [foot, [foot[0], -8.9 * I, foot[2]]], 5.5, "metal", columns=14)
	# --- the harness: lap belts lying open over the thighs, the shoulder straps down the back
	for side, word in SIDES:
		lies = lambda x, y, lift=0.13: at(x, side * y, float(np.max(top(np.full(7, x), side * (y + np.linspace(-0.8, 0.8, 7))))) + lift)      # on the highest of the cloth under its width
		run = [(1.0, 7.0), (2.5, 6.75), (4.0, 6.3), (5.7, 5.95), (7.5, 5.7), (9.4, 5.55), (11.0, 5.5), (12.2, 5.55)]
		line = [at(-1.9, side * 7.9, 0.2), at(-0.7, side * 7.55, 1.55)] + [lies(x, y) for x, y in run] + [at(12.95, side * 5.58, 1.83), at(13.48, side * 5.62, 1.25), at(13.62, side * 5.65, 0.2)]
		strap(m, g, node, f"seat.lap.{word}", line, 1.75 * I, "webbing", over=over, thick=2.6, sewn=((118, 158), (-120, -72)))
		buckle(m, g, node, f"seat.lap.buckle.{word}", lies(6.6, 5.82, 0.16), unit(lies(7.4, 5.7) - lies(5.8, 5.94)), over, 60, 38)
		straps = [pit.seated(x, side * y, u) * I for x, y, u in ((1.4, 2.6, 27.4), (-0.3, 2.9, 25.6), (-0.75, 3.6, 21.0), (-0.8, 4.3, 14.0), (-0.75, 4.6, 8.0), (-0.9, 4.2, 4.5))]
		back = Frame((0, 0, 0), 0.0)
		strap(m, back, node, f"seat.shoulder.{word}", straps, 1.75 * I, "webbing", over=(-np.cos(pit.LEAN), 0, np.sin(pit.LEAN)), thick=2.6, sewn=((14, 60), (-70, -24)))
		buckle(m, back, node, f"seat.shoulder.buckle.{word}", straps[4] + np.array([-4, 0, 2]), unit(straps[3] - straps[4]), (-np.cos(pit.LEAN), 0, np.sin(pit.LEAN)), 58, 38)
	f = Frame(pit.SEAT * I, np.degrees(pit.LEAN))
	cushion(m, f, node, "seat.back", (0.9 * I, 0, 13.0 * I), (0, 0, 1), (-1, 0, 0), 13.4 * I, 24.0 * I, 1.5 * I, "cushion", 34, 0.24, rows=18, columns=16)
	for k, u in enumerate((6.0, 11.5, 17.0)):
		m.tube(node, f"seat.back.fold.{k}", f(np.array([(-0.42 * I - 6 * (1 - (y / 6.2) ** 2), y * I, u * I) for y in np.linspace(-5.9, 5.9, 15)])), 2.0, "cushion_dark", columns=8)
