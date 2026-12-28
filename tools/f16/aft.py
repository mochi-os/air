# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16C behind FS 495: the shelf each side of the engine housing with its
# split speedbrake, and the F100's nozzle, as grids of points in the jet's own
# frame (FS, WL, BL; inches). The numbers are facts.json's `aft`. numpy only.
import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
AFT = json.loads((HERE / "facts.json").read_text())["aft"]
SHELF, NOZZLE = AFT["shelf"], AFT["nozzle"]
COUNT = NOZZLE["petals"]
PITCH = 2 * math.pi / COUNT


def ramp(rows, s):
	r = np.asarray(rows, float)
	return np.interp(s, r[:, 0], r[:, 1])


# --- the shelves --------------------------------------------------------------
def level(which, s, columns=10):
	"""A row across the starboard shelf at a station: `top`, `middle` (the line the speedbrake's halves part on) or `bottom`, from the inner edge out: (columns, 3)."""
	stations = sorted(SHELF[which], key=float)
	share = np.linspace(0, 1, columns)
	rows = []
	for key in stations:
		r = np.array(SHELF[which][key], float)
		b = r[0, 0] + (r[-1, 0] - r[0, 0]) * share
		rows.append(np.stack([b, np.interp(b, r[:, 0], r[:, 1])], -1))
	at = np.array([float(k) for k in stations])
	k = int(np.clip(np.searchsorted(at, s, side="right") - 1, 0, len(at) - 2))
	t = (s - at[k]) / (at[k + 1] - at[k])
	r = rows[k] * (1 - t) + rows[k + 1] * t
	return np.column_stack([np.full(columns, float(s)), r[:, 1], r[:, 0]])


def slab(over, under, stations, columns=10):
	"""A closed loft between two of the shelf's levels: (stations, 2 x columns, 3), out along the bottom and back in along the top."""
	return np.stack([np.concatenate([level(under, s, columns), level(over, s, columns)[::-1]]) for s in stations])


def shelf():
	return slab("top", "bottom", np.linspace(SHELF["front"], SHELF["hinge"] - SHELF["gap"], 4))


def brake(which):
	"""The upper or lower half of the starboard speedbrake, shut."""
	s = np.linspace(SHELF["hinge"], SHELF["aft"], 6)
	return slab("top", "middle", s) if which == "upper" else slab("middle", "bottom", s)


# --- the nozzle ---------------------------------------------------------------
def middle(s):
	(a, low), (b, high) = NOZZLE["axis"]
	return low + (high - low) * (np.asarray(s, float) - a) / (b - a)


def ring(s, r, angles):
	"""Points round the nozzle's axis at a station; an angle runs from starboard up."""
	s, r, a = np.broadcast_arrays(np.asarray(s, float), np.asarray(r, float), np.asarray(angles, float))
	return np.stack([s, middle(s) + r * np.sin(a), r * np.cos(a)], -1)


def turn(k):
	"""The middle of an outer flap: the first from the top going to starboard, an edge between two at the top."""
	return math.pi / 2 - PITCH * (k + 0.5)


def outer(k, columns=7):
	"""A flap of the outer row: its face and its back, (stations, columns, 3)."""
	s = np.unique(np.concatenate([np.linspace(NOZZLE["fore"], NOZZLE["aft"], 9), [540, 549.3]]))
	face = np.stack([ring(v, ramp(NOZZLE["radius"], v), turn(k) + np.linspace(-0.5, 0.5, columns) * PITCH * ramp(NOZZLE["width"], v)) for v in s])
	back = np.stack([ring(v, ramp(NOZZLE["radius"], v) - 0.35, turn(k) + np.linspace(-0.5, 0.5, columns) * PITCH * ramp(NOZZLE["width"], v)) for v in s])
	return face, back


def inner(k, columns=7):
	"""A divergent flap with half a seal each side, between two outer flaps: its inside and its back."""
	a = turn(k) - PITCH / 2 + np.linspace(-0.5, 0.5, columns) * PITCH
	s = np.array([r[0] for r in NOZZLE["inner"]])
	inside = np.stack([ring(v, ramp(NOZZLE["inner"], v), a) for v in s])
	s = np.linspace(NOZZLE["lip"][0][0], NOZZLE["exit"], 5)
	back = np.stack([ring(v, ramp(NOZZLE["lip"], v), a) for v in s])
	return inside, back


def throat():
	a = turn(0) + PITCH * np.arange(6 * COUNT + 1) / 6      # its sides are the inner flaps' own, so that the two meet edge to edge
	return np.stack([ring(s, r, a) for s, r in NOZZLE["throat"]])


def shapes(triangles):
	"""Everything as triangles for look.py."""
	out = {"shelf": (triangles(shelf()), "skin"), "brake": (np.concatenate([triangles(brake("upper")), triangles(brake("lower"))]), "wing")}
	flaps = [triangles(outer(k)[0], mirror=False) for k in range(COUNT)]
	lips = [triangles(inner(k)[1], mirror=False) for k in range(COUNT)]
	insides = [triangles(inner(k)[0][:, ::-1], mirror=False) for k in range(COUNT)]
	out["flaps"] = (np.concatenate(flaps), "metal")
	out["lips"] = (np.concatenate(lips), "dark")
	out["insides"] = (np.concatenate([*insides, triangles(throat()[:, ::-1], mirror=False)]), "tank")
	return out
