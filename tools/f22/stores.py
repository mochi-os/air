# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the F-22A hangs under each wing for a long flight: a pylon and a 600 gallon tank, hidden until the loadout shows them.
# The tank's outline was fitted to dvids8645673, dvids8645681 and dvids6979830 together, within 0.3 in (8 mm); the pylon's was
# read off the first two on its own plane, which agree within an inch; its thickness and the wedges by the wing are from the
# third (facts.json layout.stores). The sway braces, the rack and the aft post are drawn from the same three by eye.
import numpy as np

import exterior as X

SHOW = [[0.0, 0.0], [1.0, 1.0]]
OUT = 123.4                                  # how far out both hang
NOSE, RISE = np.array([267.9, 0.0, -31.1]), 0.0494          # the tank's nose, and how its axis climbs going aft
PROFILE = np.array([(0, 0.0), (0.25, 0.42), (1.2, 0.95), (4.8, 2.1), (12, 4.65), (21.7, 7.6), (38.5, 11.3), (57.8, 14.0), (79.5, 15.5), (104, 16.1), (132, 16.2), (159, 16.2), (185, 15.7), (210, 13.6), (227, 11.0), (240.2, 8.4), (241.1, 7.9), (241.4, 7.2)])
ROUND = X.A.curved(PROFILE, 1)
COVERS, BANDS = (90.0, 105.4, 130.5, 155.4, 175.0), (112.6, 148.0)          # access covers and the lifting straps' marks, inches aft of its nose
HALF = 2.6                                   # half the pylon's thickness
LEAD = np.array([(363.6, -9.8), (372.1, -4.8), (380.6, -0.4), (388.4, 3.8), (396.0, 7.9)])
FOOT = np.array([(363.6, -9.9), (380.5, -8.9), (382.6, -7.2), (392, -6.5), (405.5, -5.7), (412.5, -5.4), (415.5, -6.5), (421.5, -6.8), (436, -6.1), (448, -5.3), (455, -4.4), (461, -3.4), (473, -2.2), (485, -1.7), (495, -1.7), (501, -3.0), (505.4, -3.0)])
TAIL = np.array([(500.6, 7.9), (500.7, 3.9), (501.7, 1.3), (505.4, -0.2)])


def axis(x):
	return NOSE + np.multiply.outer(np.asarray(x, float), np.array([1.0, 0.0, RISE]) / np.hypot(1, RISE))


def girth(x):
	# The tank's radius at a distance aft of its nose
	return ROUND(np.asarray(x, float))


def tank(m, node, side):
	x = np.unique(np.concatenate([[0.02, 0.1, 0.25, 0.6, 1.2, 2.4], np.arange(4, 60, 3.5), np.arange(60, 240, 5.0), [240.2, 240.7, 241.1, 241.4]]))
	a = np.linspace(0, 2 * np.pi, 72, endpoint=False)
	lean = np.array([-RISE, 0, 1.0]) / np.hypot(1, RISE)
	at = axis(x) + [0, side * OUT, 0]
	rings = at[:, None] + girth(x)[:, None, None] * (np.sin(a)[:, None] * np.array([0, 1.0, 0]) + np.cos(a)[:, None] * lean)
	m.loft(node, f"{node}.skin", rings, "tank", closed=True, round_=2, along=2)
	m.cap(node, f"{node}.end", rings[-1], "tank", at[-2])
	m.cap(node, f"{node}.tip", rings[0], "tank", at[3])
	top = lambda s: float(NOSE[2] + (s - NOSE[0]) * RISE + girth((s - NOSE[0])))
	# what the pylon's aft end holds it by: a post in a dark fairing, and a low strake behind that
	rows = [[(s, side * OUT + w, z) for s, w in ((a_, -h), (b_, -h * 0.7), (b_, h * 0.7), (a_, h))] for a_, b_, h, z in ((494.5, 505.0, 2.3, top(500) - 1.2), (495.5, 504.2, 1.7, top(500) + 2.2), (497.5, 503.2, 1.1, -3.6))]
	m.solid(node, f"{node}.post", rows, "black", smooth=False)
	m.box(node, f"{node}.strake", (506.0, side * OUT, top(506.0) + 0.1), (3.2, 0.7, 0.8), "tank", bevel=0.3)


def pylon(m, node, side):
	wing = lambda s, y: float(X.WING.at(y, s, -1)[2]) + 0.35
	s = np.unique(np.concatenate([np.linspace(363.9, 372, 7), np.arange(374, 505, 2.5), FOOT[1:, 0], TAIL[:, 0]]))
	low = np.interp(s, *FOOT.T)
	rows, up = [], np.linspace(0, 1, 13)
	for a, b in zip(s, low):
		face = lambda z: (a - np.interp(z, LEAD[:, 1], LEAD[:, 0])) / 5.5          # how far behind the leading edge, as a share of its rounding
		ahead, behind = np.interp(a, *LEAD.T), np.interp(a, *TAIL.T) if a > TAIL[0, 0] else 99.0
		ring = []
		for way in (1, -1):
			y = side * OUT + way * HALF
			high = min(wing(a, abs(y)), ahead, behind)
			z = b + (max(high, b + 0.02) - b) * up
			out = HALF * np.sqrt(1 - (1 - np.clip(face(z), 0, 1)) ** 2)
			line = np.column_stack([np.full(len(z), a), side * OUT + way * out, z])
			ring.append(line if way > 0 else line[::-1])
		rows.append(np.vstack(ring))
	rows = np.array(rows)
	m.loft(node, f"{node}.body", rows, "pylon", closed=True, round_=2)
	m.cap(node, f"{node}.front", rows[0], "pylon", rows[3].mean(0))
	m.cap(node, f"{node}.back", rows[-1], "pylon", rows[-4].mean(0))
	for k, way in enumerate((1, -1)):
		y = side * OUT + way * HALF
		# a wedge where it meets the wing, thickest near its front
		wedge = []
		for a, h, d in ((421.0, 0.3, 0.05), (425, 1.1, 0.5), (432, 2.0, 0.9), (440, 2.7, 1.1), (460, 2.2, 0.9), (480, 1.5, 0.6), (499, 0.6, 0.25)):
			t = wing(a, abs(y))
			wedge.append([(a, y - way * 0.3, t), (a, y + way * d, t), (a, y + way * d * 0.8, t - 0.6), (a, y - way * 0.05, t - 0.4 - h), (a, y - way * 0.3, t - 0.4 - h)])
		m.solid(node, f"{node}.wedge", wedge, "pylon", copy=k, smooth=False)
		# two blisters over the sway braces' screws, and three round ports between
		for i, (a, z) in enumerate(((388.4, -3.8), (408.7, -2.9))):
			t, c = np.linspace(-1, 1, 13), np.linspace(-np.pi / 2, np.pi / 2, 11)
			shape = np.sqrt(np.clip(1 - np.abs(t) ** 2.4, 0, 1))
			dome = np.array([[(a + 4.2 * u, y - way * 0.15 + way * 1.35 * r * np.cos(v), z + 0.08 * u + 1.05 * r * np.sin(v)) for v in c] for u, r in zip(t, np.maximum(shape, 0.02))])
			m.loft(node, f"{node}.blister", dome, "pylon", inside=(a, side * OUT, z), copy=2 * k + i)
		for i, (a, z) in enumerate(((396.3, -3.45), (398.6, -4.05), (400.8, -3.3))):
			q = np.linspace(0, 2 * np.pi, 16, endpoint=False)
			m.cap(node, f"{node}.port", np.column_stack([a + 0.8 * np.cos(q), np.full(16, y + way * 0.03), z + 0.8 * np.sin(q)]), "black", (a, side * OUT, z), copy=3 * k + i)
		# the sway braces' arms and their pads on the tank
		for i, a in enumerate((386.8, 409.6)):
			x = a - NOSE[0]
			rest = lambda w: float(NOSE[2] + x * RISE + np.sqrt(girth(x) ** 2 - w ** 2))
			far = side * OUT + way * 5.2
			m.tube(node, f"{node}.arm", [(a, side * OUT + way * 0.8, -7.3), (a, side * OUT + way * 3.6, -7.2), (a, far, rest(5.2) + 1.2)], (0.8, 0.75, 0.5), "dark", columns=12, copy=2 * k + i)
			m.box(node, f"{node}.pad", (a, far, rest(5.2) + 0.4), (1.1, 0.7, 0.45), "metal", axes=((1, 0, 0), (0, 0.947, -way * 0.321), (0, way * 0.321, 0.947)), copy=2 * k + i)
	m.box(node, f"{node}.rack", (398.2, side * OUT, -7.6), (15.2, 1.5, 2.0), "black")
	m.box(node, f"{node}.hook", (502.0, side * OUT, -3.4), (2.6, 1.0, 1.0), "black")


def fit(m):
	for side, word in X.SIDES:
		home = m.joint(f"flex_pylon_{word}", (440.0, side * OUT, 7.4), f"wing_outer_{word}", "bend")
		for name, make in (("pylon", pylon), ("tank", tank)):
			node = m.joint(f"{name}_{word}", (440.0, side * OUT, 7.4 if name == "pylon" else -22.6), home, "show", (0, 0, 1), "stores", SHOW, built=1.0)
			make(m, node, side)
