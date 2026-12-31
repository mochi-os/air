# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Where the cockpit stands in the jet: the skin, the glass's foot and the opening's edge round it (the exterior's own,
# ../canopy.py), the sill, the floor, the seat and the eye. Inches aft of the nose, out to starboard and up, as
# ../exterior.py has them. The sill's inner edge is cast from mit-slides p. 3; the seat's reference point is set by the
# headbox three outside photos see (../crew.py) and stands the design eye 31.5 in over it, a fighter's usual; the floor, the
# footwells and all behind the seat are guessed. numpy only.
import numpy as np

import airframe
import canopy
from cockpit import kit

I = kit.I
SKIN = canopy.Round()
EYE = np.array([158.6, 0.0, 49.8])      # 15 degrees over the nose, which is cited, clear of the control panel's top
SEAT, LEAN = np.array([163.0, 0.0, 18.3]), np.radians(13.0)
FLOOR = 8.0
FRONT, BACK = 112.0, 190.0      # the footwells' far end, and the bulkhead behind the seat
DECK = 37.6      # behind it, over the avionics
CONSOLE = 11.05      # the consoles' inboard faces
SILL = 29.0      # its inner edge's height
EDGE = ((104.0, 7.4), (108.0, 9.4), (113.0, 11.2), (120.0, 13.0), (128.0, 14.6), (135.3, 15.8), (140.1, 17.3), (143.0, 18.2), (145.9, 18.9), (150.0, 19.4), (158.0, 19.7), (170.0, 19.6), (180.0, 19.0), (190.0, 18.2), (200.0, 17.4), (214.0, 16.0))


def edge(s):
	# How far out the sill's inner edge stands
	return np.interp(s, *np.transpose(EDGE))


def rim(table, s, deep=0.0):
	# A canopy outline's place at stations, or `deep` under the skin there
	s = np.atleast_1d(np.asarray(s, float))
	return SKIN.at(s, np.interp(s, *np.transpose(table)), deep)


def foot(s, deep=0.0):
	return rim(canopy.GLASS, s, deep)


def opening(s, deep=0.0):
	return rim(canopy.FRAME, s, deep)


def under(s, y, deep=0.5):
	# The height `deep` under the skin or the glass at a station and a place out
	line, _ = SKIN.section(np.atleast_1d(float(s)))
	q = line[0]
	k = int(q[:, 0].argmax())
	return float(np.interp(abs(y), q[: k + 1, 0], q[: k + 1, 1])) - deep


STATIONS, HEIGHTS = np.arange(88.0, 236.0, 0.5), np.arange(-20.0, 64.0, 0.25)


def widths():
	# The jet's half width over a grid of stations and heights: its upper skin and the glass down to the chine, and the nose's underside below it; 0 clear of it
	out = np.zeros((len(STATIONS), len(HEIGHTS)))
	upper, _ = SKIN.section(STATIONS)
	for lines in (upper, airframe.Skin("front").half(STATIONS)):
		for i, line in enumerate(lines):
			for a, b in zip(line[:-1], line[1:]):      # an edge at a time, its widest kept
				low, high = sorted((a[1], b[1]))
				k = np.nonzero((HEIGHTS >= low) & (HEIGHTS <= high))[0]
				if len(k) and high > low:
					out[i, k] = np.maximum(out[i, k], a[0] + (b[0] - a[0]) * (HEIGHTS[k] - a[1]) / (b[1] - a[1]))
	return out


WIDTHS = widths()


def wide(s, w):
	# The jet's half width at stations and heights
	s, w = np.broadcast_arrays(np.asarray(s, float), np.asarray(w, float))
	i, k = np.clip((s - STATIONS[0]) / 0.5, 0, len(STATIONS) - 1.001), np.clip((w - HEIGHTS[0]) / 0.25, 0, len(HEIGHTS) - 1.001)
	a, b = i.astype(int), k.astype(int)
	return (WIDTHS[a, b] * (1 - i + a) + WIDTHS[a + 1, b] * (i - a)) * (1 - k + b) + (WIDTHS[a, b + 1] * (1 - i + a) + WIDTHS[a + 1, b + 1] * (i - a)) * (k - b)


def seated(a, y, u):
	# A place in the seat's own frame: aft square to its back, out, up along it
	return SEAT + [a * np.cos(LEAN) + u * np.sin(LEAN), y, u * np.cos(LEAN) - a * np.sin(LEAN)]


AXES = np.array([seated(1, 0, 0) - SEAT, [0, 1.0, 0], seated(0, 0, 1) - SEAT])
