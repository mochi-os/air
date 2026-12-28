# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's ACES II seat. Its side is read off dvids7348943, an A-10's seat drawn out of 80-0152, scaled and turned to the
# jet's stations by the five flight photos that see its headbox and rails (../references/research/cockpit-solve/seatmap.py;
# within an inch); its front off dvids7348941; the yellow handles, the arming flag and the chute's handle off
# commons-a10c-cockpit-2012 and commons-a10a-nmusaf-cockpit-4. Widths across are by eye against the consoles' edges, and
# the harness's lie and what stands under the pan are guessed. FS, BL, WL, inches. numpy only.
import numpy as np

from cockpit import chart
from cockpit import kit
from cockpit.forms import SIDES, Frame, bar, buckle, cushion, smooth, strap, toward, unit

I = kit.I
PLAIN = Frame((0, 0, 0), 0.0)
LEAN = np.array([0.2470, 0, 0.9690])      # up the rails: 14.3 degrees off the seat's side photo, dvids7348943; 12 off four outside photos, which put their front edge within an inch of this one
TRAVEL = 2.5      # the seat's motor, inches up and down: a guess
RAIL = lambda w: 261.4 + (w - 97.7) * LEAN[0] / LEAN[2]      # the seat's back edge, and the rails' front one


def side(m, node, name, outline, low, high, finish, bevel=1.5, radius=0.0):
	# A plate standing fore and aft between two BLs: its outline as (FS, WL)
	low, high = sorted((low, high))
	q = np.array([(-s, w) for s, w in outline], float) * I
	if radius:
		q = kit.rounded(q, np.asarray(radius, float) * I)
	middle = q.mean(0)
	d = np.roll(q, -1, 0) - q
	turn = d[:, 0] * (middle - q)[:, 1] - d[:, 1] * (middle - q)[:, 0]
	if turn.min() * turn.max() < 0:
		raise ValueError(f"{name}: its middle does not see the whole of its outline")
	face = PLAIN.face((0, low * I, 0), (-1, 0, 0), (0, 0, 1))
	m.solid(node, name, face, q, 0, (high - low) * I, finish, bevel, foot=True)


def outer(place, sign):
	# A face on a side of the seat, looking outboard: (FS, BL, WL)
	return toward(np.asarray(place, float) * I, (1, 0, 0), (0, 0, 1), (0, sign, 0))


def fleece(m, node, name, places, finish, seed):
	# A sheepskin over a grid of places, its nap thrown up a little everywhere
	p = np.asarray(places, float) * I
	du, dv = np.gradient(p, axis=0), np.gradient(p, axis=1)
	n = np.cross(du, dv)
	n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
	nap = chart.noise(p.reshape(-1, 3) + seed, 15.0, 2).reshape(p.shape[:2])
	m.loft(node, name, p + n * ((nap - 0.5) * 7.0)[..., None] * np.sign(n[len(n) // 2, n.shape[1] // 2] @ np.array([-1.0, 0, 1.0])), finish, inside=p.mean((0, 1)) + np.array([60.0, 0, -60.0]))


def eased(e):
	# How far a pad's edge has turned away, e from 0 at its rim to 1 where it lies flat
	return 1 - np.sqrt(np.clip(1 - (1 - np.clip(e, 0, 1)) ** 2, 0, 1))


def pads(m, node):
	profile = smooth(np.array([(258.6, 0, 109.9), (257.1, 0, 112.0), (257.4, 0, 117.2), (257.8, 0, 122.6), (257.2, 0, 126.3), (258.7, 0, 131.9), (260.1, 0, 133.7)], float), 34, closed=False)
	y = 6.95 * np.sign(np.linspace(-1, 1, 27)) * (1 - (1 - np.abs(np.linspace(-1, 1, 27))) ** 1.5)
	t = np.linspace(0, 1, len(profile))
	back = np.array([[(p[0] + 2.0 * eased((6.95 - abs(b)) / 1.5) + 0.5 * eased(min(k, 1 - k) / 0.07), b, p[2]) for b in y] for p, k in zip(profile, t)])
	fleece(m, node, "seat.back", back, "fleece", 5.0)
	m.loft(node, "seat.back.rear", (back + [0.32, 0, 0]) * I, "black", facing=(1, 0, 0), smooth=False)      # what the outside sees of it past the beams
	m.loft(node, "seat.back.rear.front", (back + [0.26, 0, 0]) * I, "black", facing=(-1, 0, 0), smooth=False)      # and from abeam, past the fleece's edge
	y = 8.2 * np.sign(np.linspace(-1, 1, 33)) * (1 - (1 - np.abs(np.linspace(-1, 1, 33))) ** 1.4)
	fore = 240.2 - 4.3 * np.clip((np.abs(y) - 2.2) / 1.6, 0, 1) ** 2 * (3 - 2 * np.clip((np.abs(y) - 2.2) / 1.6, 0, 1))      # cut back in the middle, clear of the stick
	run = np.linspace(0, 1, 30)
	run = 1 - (1 - run) ** 1.25
	pan = []
	for k in run:
		s = 258.4 + (fore - 258.4) * k
		edge = np.minimum((8.2 - np.abs(y)) / 1.1, (s - fore) / 1.4)
		hollow = 0.35 * np.exp(-(((s - 251.0) / 5.0) ** 2)) * np.exp(-((y / 5.0) ** 2))
		pan.append(np.stack([s, y, 110.55 - hollow - 1.55 * eased(edge)], 1))
	fleece(m, node, "seat.pad", np.array(pan), "fleece", 60.0)


def sides(m, node):
	for sign, word in SIDES:
		at = lambda s, b, w: (s, sign * b, w)
		# the beam up the back, its rollers on the rail, its rivets
		beam = [(270.0, 131.6), (262.6, 134.0), (261.9, 125.1), (261.3, 120.7), (259.8, 117.9), (259.3, 114.0), (259.9, 110.2), (257.9, 97.9), (261.3, 97.7)]
		side(m, node, f"seat.beam.{word}", beam, sign * 7.2, sign * 8.85, "seat", 2.2, 0.35)
		for i, (s, w) in enumerate(((267.0, 121.2), (263.4, 107.6))):
			f = outer(at(s, 8.85, w), sign)
			m.turned(node, f"seat.roller.{word}.{i}", f, 0, 0, [(1.15 * I, -0.5), (1.15 * I, 2), (1.0 * I, 3), (1.0 * I, 13), (0.86 * I, 14.5)], "black", 28)
			m.turned(node, f"seat.roller.hub.{word}.{i}", f, 0, 0, [(0.55 * I, 14.4), (0.55 * I, 15.4), (0.4 * I, 16.4)], "metal", 20)
		for i, k in enumerate(np.linspace(0.04, 0.96, 15)):
			w = 99.5 + 31.0 * k
			m.turned(node, f"seat.beam.rivet.{word}.{i}", outer(at(RAIL(w) - 0.55, 8.85, w), sign), 0, 0, [(2.7, -0.4), (2.5, 0.6), (1.5, 1.1)], "seat", 8)
		for i, (s, w, r) in enumerate(((264.9, 113.6, 0.42), (262.9, 116.9, 0.24), (262.6, 102.4, 0.36))):
			f = outer(at(s, 8.85, w), sign)
			m.turned(node, f"seat.beam.hole.{word}.{i}", f, 0, 0, [((r + 0.1) * I, -0.3), ((r + 0.08) * I, 0.7), (r * I, 0.8), (r * I, 0.3)], "seat", 18, top="dark")
		# the maker's triangle, red with white in it
		f = outer(at(265.3, 8.9, 126.6), sign)
		tip = np.array([(-1.15, 0.95), (0, -1.05), (1.15, 0.95)]) * I
		tip = tip[::-1]      # anticlockwise
		m.flat(node, f"seat.triangle.{word}", f, tip, 0.35, "red")
		m.flat(node, f"seat.triangle.inner.{word}", f, tip * 0.62 + [0, 0.12 * I], 0.55, "white")
		m.painted("DANGER", f, 0, 0.42 * I, 0.17 * I, node, "red", 0.75)
		m.painted("81-0981", outer(at(266.2, 8.85, 129.6), sign).moved(turn=sign * 14), 0, 0, 0.72 * I, node, "black", 0.35, 0.14)
		# the pan's side, four beads pressed in it, a flange along its top
		pan = [(259.6, 110.0), (242.2, 110.0), (241.2, 100.9), (244.6, 99.0), (258.4, 97.4)]
		side(m, node, f"seat.pan.{word}", pan, sign * 8.55, sign * 8.95, "seat", 1.0)
		for i, k in enumerate(np.linspace(0, 1, 4)):
			f = outer(at(257.0 - 9.6 * k, 8.95, 103.3 - 1.0 * k), sign)
			lean = kit.Face(f.middle, f.across, f.up).moved(turn=-9.0 * np.sign(f.across[0]))
			rows = [lean.ring(kit.rectangle((1.45 - d) * I, (4.0 - d) * I, (0.7 - d / 2) * I, 5), o) for d, o in ((0, -0.4), (0.12, 1.6), (0.42, 3.0), (0.9, 3.4))]
			m.loft(node, f"seat.bead.{word}.{i}", np.array(rows), "seat", closed=True, inside=lean.at(0, 0, -40))
			m.cap(node, f"seat.bead.top.{word}.{i}", rows[-1], "seat", lean.at(0, 0, -40), smooth=True)
		bar(m, f"seat.flange.{word}", [at(259.4, 9.1, 109.95), at(245.4, 9.1, 109.95)], 0.95, 0.12, "seat", (0, 0, 1), node, 0.03)
		for i, s in enumerate(np.linspace(246.2, 258.6, 11)):
			m.turned(node, f"seat.pan.rivet.{word}.{i}", outer(at(s, 8.95, 108.7), sign), 0, 0, [(2.7, -0.4), (2.5, 0.6), (1.5, 1.1)], "seat", 8)
		# the guard ahead of the knee, which carries the handle: a hollow box, its strut down to the floor's side
		guard = [(246.0, 110.2), (243.9, 110.25), (236.75, 110.2), (236.4, 108.3), (237.3, 106.9), (241.5, 101.1), (242.3, 99.8), (243.5, 98.6), (244.3, 99.5), (245.3, 108.6)]
		side(m, node, f"seat.guard.{word}", guard, sign * 8.95, sign * 10.05, "seat", 2.0, 0.25)
		side(m, node, f"seat.guard.strut.{word}", [(237.0, 107.6), (236.4, 108.4), (234.15, 100.3), (235.75, 100.7)], sign * 9.0, sign * 10.0, "seat", 1.2)
		side(m, node, f"seat.guard.foot.{word}", [(241.4, 101.9), (235.75, 101.05), (234.15, 100.35), (234.25, 99.3), (235.2, 99.05), (242.0, 100.2)], sign * 9.0, sign * 10.0, "seat", 1.2)
		for i, (s, w) in enumerate(((239.9, 109.75), (237.3, 108.2), (239.8, 104.3), (241.8, 101.9), (243.3, 100.6), (243.1, 104.7), (245.7, 109.5))):
			m.turned(node, f"seat.guard.bolt.{word}.{i}", outer(at(s, 10.05, w), sign), 0, 0, [(4.0, -0.4), (3.8, 1.2), (2.2, 2.0)], "steel", 10)
			m.turned(node, f"seat.guard.bolt.in.{word}.{i}", outer(at(s, 8.95, w), -sign), 0, 0, [(4.0, -0.4), (3.8, 1.2), (2.2, 2.0)], "steel", 10)
		# a lead from the sequencer down the beam and along the pan
		line = smooth(np.array([at(262.8, 9.25, 130.4), at(261.2, 9.6, 126.5), at(263.4, 9.4, 121.6), at(262.6, 9.3, 115.0), at(260.6, 9.3, 111.4), at(256.0, 9.25, 107.6), at(249.4, 9.2, 106.9), at(246.9, 9.2, 103.4), at(248.0, 9.1, 98.9)]) * I, 70, closed=False)
		m.tube(node, f"seat.lead.{word}", line, 0.19 * I, "black", columns=10)
		for i, k in enumerate((12, 28, 44, 58)):
			m.box(node, f"seat.lead.clip.{word}.{i}", line[k] + np.array([0, -sign * 1.5, 0]), np.array([0.3, 0.17, 0.3]) * I, "steel", bevel=1)


def frame(m, node):
	# What stands between the sides: the back's plate, the survival kit's tub, its front with its labels
	back = [(269.8, 131.4), (263.3, 133.6), (262.6, 125.1), (261.9, 120.7), (260.5, 117.9), (260.0, 114.0), (260.5, 110.2), (259.6, 98.2), (261.2, 98.0)]
	side(m, node, "seat.back.plate", back, -7.2, 7.2, "seat", 0)
	tub = [(259.4, 109.2), (238.4, 109.2), (238.2, 106.9), (241.4, 105.8), (241.6, 99.7), (258.0, 98.2)]
	side(m, node, "seat.tub", tub, -8.55, 8.55, "seat", 1.5)
	f = toward(np.array([238.15, 0, 108.0]) * I, (0, 1, 0), (0.09, 0, 1), (-1, 0, 0))
	for i, (u, wide, words) in enumerate(((-4.4, 2.6, ("RADIO", "BEACON")), (0.3, 3.0, ("KIT", "DEPLOYMENT")), (4.6, 2.4, ("AUTO", "MANUAL")))):
		m.solid(node, f"seat.kit.label.{i}", f, kit.rectangle(wide * I, 1.35 * I, 2) + [u * I, 0], -0.3, 1.4, "black", 0.5)
		for k, word in enumerate(words):
			m.painted(word, f, u * I, (0.32 - 0.55 * k) * I, 0.28 * I, node, "white", 1.55)
	f = toward(np.array([241.45, 0, 102.6]) * I, (0, 1, 0), (0.03, 0, 1), (-1, 0, 0))
	for i, u in enumerate(np.linspace(-6.2, 6.2, 6)):
		rows = [f.ring(kit.rectangle((1.5 - d) * I, (4.2 - d) * I, (0.72 - d / 2) * I, 5) + [u * I, 0], o) for d, o in ((0, -0.4), (0.12, 1.6), (0.42, 3.0), (0.9, 3.4))]
		m.loft(node, f"seat.tub.bead.{i}", np.array(rows), "seat", closed=True, inside=f.at(u * I, 0, -40))
		m.cap(node, f"seat.tub.bead.top.{i}", rows[-1], "seat", f.at(u * I, 0, -40), smooth=True)
	for i, u in enumerate(np.linspace(-7.8, 7.8, 9)):
		m.turned(node, f"seat.tub.rivet.{i}", f, u * I, 2.75 * I, [(2.7, -0.4), (2.5, 0.6), (1.5, 1.1)], "seat", 8)


def head(m, node):
	# The parachute's black box over the beams, its cloth top, the grey arms either side of the headrest and their pitots
	low = [(270.6, 131.9), (272.0, 137.0), (263.6, 137.3), (262.9, 134.3)]
	side(m, node, "seat.box", low, -6.6, 6.6, "black", 2.0, 0.2)
	top = [(272.0, 137.1), (270.4, 143.6), (266.2, 145.5), (263.7, 142.2), (263.6, 137.3)]
	side(m, node, "seat.box.top", top, -6.2, 6.2, "pack", 9.0, 0.9)
	cushion(m, PLAIN, node, "seat.headrest", np.array([262.3, 0, 140.2]) * I, (0.05, 0, 1), (-1, 0, 0.05), 10.4 * I, 9.0 * I, 3.0 * I, "leather", 30, 0.2, rows=14, columns=20, back=True)
	for sign, word in SIDES:
		at = lambda s, b, w: (s, sign * b, w)
		arm = [(263.5, 133.2), (264.3, 144.7), (263.7, 145.2), (262.6, 145.0), (261.6, 133.4)]
		side(m, node, f"seat.arm.{word}", arm, sign * 6.25, sign * 6.65, "seat", 1.2, 0.3)
		bar(m, f"seat.arm.lip.{word}", [at(261.65, 6.05, 134.0), at(262.15, 6.05, 139.5), at(262.6, 6.05, 144.8)], 0.75, 0.14, "seat", (-1, 0, 0.05), node, 0.03)
		m.box(node, f"seat.arm.cap.{word}", np.array(at(261.65, 5.5, 145.0)) * I, np.array([2.45, 1.1, 0.16]) * I, "seat", bevel=1)      # the plate over the headrest's corner
		m.tube(node, f"seat.pitot.{word}", np.array([at(263.4, 6.45, 144.6), at(263.5, 6.45, 145.5)]) * I, 0.2 * I, "steel", columns=14)
		m.turned(node, f"seat.pitot.head.{word}", toward(np.array(at(263.5, 6.45, 145.4)) * I, (1, 0, 0), (0, 1, 0), (0, 0, 1)), 0, 0, [(0.2 * I, 0), (0.42 * I, 2.0), (0.42 * I, 5.0), (0.3 * I, 6.5)], "steel", 18)
		face = outer(at(268.2, 6.6, 134.75), sign)
		for i, (s, w) in enumerate([(263.9 + 1.05 * k, 136.75 - 0.02 * k) for k in range(9)] + [(263.7 + 1.08 * k, 133.95 - 0.19 * k) for k in range(9)]):
			m.turned(node, f"seat.box.rivet.{word}.{i}", outer(at(s, 6.6, w), sign), 0, 0, [(2.4, -0.3), (2.2, 0.6), (1.3, 1.0)], "black", 8)
		tilt = face.moved(turn=9.0 * np.sign(face.across[0]))
		m.solid(node, f"seat.placard.{word}", tilt, kit.rectangle(4.9 * I, 1.6 * I, 2), -0.3, 0.8, "white", 0.3)
		for i, words in enumerate(("PARACHUTE PACKING", "INSPECTION DATA")):
			m.painted(words, tilt, 0, (0.42 - 0.3 * i) * I, 0.2 * I, node, "black", 0.95, 0.14)
		for i in range(3):
			m.flat(node, f"seat.placard.line.{word}.{i}", tilt, kit.rectangle(4.4 * I, 0.5) + [0, -(0.18 + 0.2 * i) * I], 0.95, "black")
		line = np.array([at(262.9, 3.6, 143.4), at(264.0, 3.6, 145.0), at(266.2, 3.6, 146.0), at(269.0, 3.6, 145.1), at(270.6, 3.6, 143.7), at(271.6, 3.6, 141.0), at(272.3, 3.6, 137.6)]) * I
		over = np.array([(-1, 0, 0.4), (-0.6, 0, 0.8), (0, 0, 1), (0.35, 0, 0.94), (0.7, 0, 0.7), (0.95, 0, 0.3), (1, 0, 0)], float)
		strap(m, PLAIN, node, f"seat.box.strap.{word}", line, 1.1 * I, "green_webbing", over=over, thick=2.2)


def harness(m, node):
	for sign, word in SIDES:
		at = lambda s, b, w: np.array([s, sign * b, w]) * I
		line = [at(262.9, 2.5, 135.6), at(260.2, 2.6, 134.6), at(258.2, 2.8, 131.6), at(256.8, 3.2, 126.3), at(257.3, 3.7, 122.4), at(256.9, 4.1, 117.3), at(256.6, 4.4, 113.0), at(254.8, 4.7, 111.25), at(251.6, 5.0, 110.95)]
		over = np.array([(-0.4, 0, 1), (-0.7, 0, 0.7), (-1, 0, 0.2), (-1, 0, 0), (-1, 0, 0), (-1, 0, 0), (-0.95, 0, 0.3), (-0.4, 0, 0.9), (0, 0, 1)], float)
		strap(m, PLAIN, node, f"seat.shoulder.{word}", line, 1.75 * I, "green_webbing", over=over, thick=2.6)
		buckle(m, PLAIN, node, f"seat.shoulder.buckle.{word}", at(256.55, 3.98, 119.0), (0.05, -0.02 * sign, 1), (-1, 0, 0.05), 56, 36)
		f = toward(at(251.0, 5.05, 111.05), (0, 1, 0), (-1, 0, 0), (0, 0, 1))
		m.solid(node, f"seat.shoulder.fitting.{word}", f, kit.rectangle(1.9 * I, 1.7 * I, 5), -3, 7, "metal", 2.0, foot=True)
		m.solid(node, f"seat.shoulder.latch.{word}", f, kit.rectangle(1.1 * I, 0.8 * I, 4) + [0, 3], 6.8, 11, "steel_dark", 1.4)
		line = [at(257.4, 8.3, 110.3), at(256.2, 7.7, 111.0), at(252.6, 6.9, 111.1), at(248.6, 5.4, 111.2), at(245.8, 3.7, 111.3), at(244.2, 2.0, 111.45)]
		strap(m, PLAIN, node, f"seat.lap.{word}", line, 1.75 * I, "green_webbing", over=(0, 0, 1), thick=2.6)
		way = unit(np.array([-1.6, -sign * 1.7, 0]))
		buckle(m, PLAIN, node, f"seat.lap.buckle.{word}", at(247.6, 4.8, 111.4), way, (0, 0, 1), 56, 34)
	f = toward(np.array([243.9, 0.9, 111.6]) * I, (0.4, 1, 0), (-1, 0.4, 0), (0, 0, 1))
	m.solid(node, "seat.lap.clasp", f, kit.rounded(np.array([(1.5, -1.1), (1.5, 1.1), (-1.5, 1.1), (-1.5, -1.1)]) * I, 9), -4, 6, "metal", 2.4, foot=True)
	m.solid(node, "seat.lap.clasp.lever", f, kit.rectangle(1.6 * I, 1.3 * I, 6), 5.8, 9.5, "steel", 1.6)


def handles(m, node):
	lift = LEAN
	for sign, word in SIDES:
		at = lambda s, b, w: np.array([s, sign * b, w]) * I
		# the yellow loop, thick and rounded, a black plate filling it, PULL TO EJECT along its top
		pull = m.control(f"eject_{word}", at(240, 9.5, 111), "slide", lift, [[0, 0], [1, 2.0 * I]], parent=node, positions=2, rest=0, grip=(at(240, 9.5, 114.4), 1.7 * I))
		band = np.array([(237.3, 110.0, 0.75), (237.3, 111.4, 0.65), (237.25, 112.6, 0.6), (237.45, 113.5, 0.65), (238.15, 114.2, 0.88), (239.6, 114.32, 1.0), (241.0, 113.95, 1.0), (241.9, 113.45, 0.95), (242.5, 112.8, 0.8), (242.85, 111.8, 0.85), (242.95, 110.0, 1.2)])
		loop = smooth(band, 52, closed=False)
		line = np.stack([loop[:, 0], np.full(len(loop), sign * 9.5), loop[:, 1]], 1)
		bar(m, f"seat.handle.{word}", line, loop[:, 2], 0.9, "yellow", (0, sign, 0), pull, 0.16)
		bar(m, f"seat.handle.foot.{word}", [(237.4, sign * 9.62, 110.75), (243.0, sign * 9.62, 110.75)], 1.1, 0.5, "yellow", (0, sign, 0), pull, 0.12)
		side(m, pull, f"seat.handle.plate.{word}", [(237.35, 109.9), (237.3, 113.0), (238.2, 114.0), (239.7, 114.2), (241.0, 113.9), (242.2, 113.1), (242.7, 111.8), (242.9, 109.9)], sign * 9.18, sign * 9.32, "black", 0)
		slope = np.radians(19)
		for way in (1, -1):      # white on black slashes, up the slope of its top
			f = toward(at(241.0, 9.5, 113.95) + np.array([0, way * 0.45 * I, 0]), (-way * np.cos(slope), 0, way * np.sin(slope)), (np.sin(slope), 0, np.cos(slope)), (0, way, 0))
			for k in (-0.8, 0.0, 0.8):
				m.flat(pull, f"seat.handle.slash.{word}.{way}.{k}", f, np.array([(k - 0.24, -0.3), (k + 0.06, -0.3), (k + 0.24, 0.3), (k - 0.06, 0.3)]) * I, 0.2, "black")
			m.flat(pull, f"seat.handle.words.{word}.{way}", f, kit.rectangle(1.82 * I, 0.25 * I), 0.3, "black")
			m.text("PULL TO EJECT", f, 0, 0, 0.17 * I, pull, out=0.45)
	# the arming flag to port: up it locks the handles, as they stand on the ground; down, aft, they are armed
	at = lambda s, w: np.array([s, -9.5, w]) * I
	foot = at(245.2, 110.6)
	arm = m.control("ejection_arm", foot, "rotate", (0, 1, 0), [[0, 0], [1, 1.35]], parent=node, positions=2, rest=1, grip=(at(245.2, 112.8), 22))
	f = toward(at(245.2, 112.5), (0, 0, 1), (1, 0, 0), (0, 1, 0))
	m.solid(arm, "seat.flag", f, kit.rectangle(3.3 * I, 1.05 * I, 5), -3, 3, "yellow", 1.2, foot=True)
	for way in (1, -1):
		g = toward(at(245.2, 112.5) + np.array([0, way * 3.0, 0]), (0, 0, 1), (1, 0, 0), (0, way, 0))
		for k in (-1, 1):
			m.hazard(arm, f"seat.flag.stripe.{way}.{k}", g, kit.rectangle(3.1 * I, 0.2 * I) + [0, k * 0.37 * I], 0.15, pitch=9.0)
		m.painted("CONTROLS LOCKED" if way > 0 else "EJECTION", g, 0, 0, 0.24 * I, arm, "black", 0.2)
	m.tube(arm, "seat.flag.pin", [foot + [0, -8, 0], foot + [0, 8, 0]], 5.0, "steel", columns=16)
	m.box(node, "seat.flag.lug", at(245.2, 110.35), np.array([0.5, 0.34, 0.28]) * I, "seat", bevel=2)
	# the shoulder harness's lever aft of it, a black ball on a stem in its slot
	foot = at(251.0, 109.9)
	m.box(node, "seat.lock.plate", at(251.2, 110.06), np.array([1.9, 0.5, 0.08]) * I, "seat", bevel=1)
	m.box(node, "seat.lock.slot", at(251.2, 110.15), np.array([1.4, 0.13, 0.02]) * I, "dark")
	lock = m.control("shoulder_harness", foot + [0, 0, -1.6 * I], "rotate", (0, -1, 0), [[0, 0], [1, 0.42]], parent=node, positions=2, rest=0, grip=(foot + np.array([0.5, 0, 2.2]) * I, 14))
	m.tube(lock, "seat.lock.stem", [foot + np.array([0, 0, -0.4]) * I, foot + np.array([0.5, 0, 2.0]) * I], 3.0, "steel", columns=12)
	ball = [(np.sin(a) * 0.44 * I, -np.cos(a) * 0.44 * I) for a in np.linspace(0.35, np.pi - 0.02, 10)]
	m.turned(lock, "seat.lock.ball", toward(foot + np.array([0.55, 0, 2.2]) * I, (0, 1, 0), (-1, 0, 0.2), (0.2, 0, 1)), 0, 0, ball, "black", 20)
	# the chute's own handle to starboard: a metal frame with two windows, a yellow band along its top
	at = lambda s, w: np.array([s, 9.4, w]) * I
	pull = m.control("chute_manual", at(251.5, 111.0), "slide", (0, 0, 1), [[0, 0], [1, 2.4 * I]], parent=node, positions=2, rest=0, grip=(at(251.5, 112.6), 1.5 * I))
	for name, line, wide in (("top", [(249.2, 112.75), (253.9, 112.75)], 0.7), ("low", [(249.0, 110.45), (254.1, 110.45)], 0.5), ("fore", [(249.2, 110.3), (249.2, 112.9)], 0.42), ("middle", [(251.55, 110.3), (251.55, 112.8)], 0.42), ("aft", [(253.9, 110.3), (253.9, 112.9)], 0.42)):
		bar(m, f"seat.chute.{name}", [(s, 9.4, w) for s, w in line], wide, 0.8, "tan", (0, 1, 0), pull, 0.08)
	f = toward(at(251.55, 113.12), (-1, 0, 0), (0, -1, 0), (0, 0, 1))
	m.solid(pull, "seat.chute.band", f, kit.rectangle(4.6 * I, 0.95 * I, 3), -1, 1.2, "yellow", 0.5, foot=True)
	for k in (-1, 1):
		m.hazard(pull, f"seat.chute.stripe.{k}", f, kit.rectangle(4.5 * I, 0.17 * I) + [0, k * 0.36 * I], 1.35, pitch=9.0)
	m.painted("EMERGENCY MANUAL CHUTE", f, 0, 0, 0.24 * I, pull, "black", 1.35)


def rails(m):
	for sign, word in SIDES:
		line = lambda off, low, high: [(RAIL(w) + off, sign * 8.4, w) for w in (low, high)]
		bar(m, f"rail.{word}", line(1.15, 93.5, 142.4), 1.9, 0.5, "steel_dark", (0, sign, 0))
		for i, off in enumerate((0.3, 2.0)):
			bar(m, f"rail.flange.{word}.{i}", line(off, 93.5, 142.4), 0.28, 1.5, "steel_dark", (0, sign, 0), "fixed", 0.04)
		for i, w in enumerate((98.0, 108.0, 118.0)):
			m.box("fixed", f"rail.bracket.{word}.{i}", np.array([RAIL(w) + 2.6, sign * 8.4, w]) * I, np.array([0.7, 1.15, 0.8]) * I, "wall", bevel=3)


def build(m):
	node = m.control("seat_bucket", np.array([252.0, 0, 104.0]) * I, "slide", LEAN, [[-1, -TRAVEL * I], [0, 0], [1, TRAVEL * I]], flown=True)
	sides(m, node)
	frame(m, node)
	pads(m, node)
	head(m, node)
	harness(m, node)
	handles(m, node)
	rails(m)
