# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Block 52+'s brake parachute housing: the fin base carried on aft of the
# rudder, a pod along each side, open at its end with the pack in it, the tail
# light on its ridge. It takes the place of the Block 52's two boxes. Numbers in
# facts.json under `parachute`; places as in exterior.py: FS, BL, WL, inches.
import json
from pathlib import Path

import numpy as np

import airframe

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["parachute"]
JOINS = FACTS["joins"]
SIDES = ((1, "right"), (-1, "left"))
FINISHES = {"pack": ((0.045, 0.050, 0.028), 0.9, 0), "pack_strap": ((0.13, 0.13, 0.055), 0.85, 0), "pack_flap": ((0.50, 0.16, 0.02), 0.8, 0), "pack_label": ((0.16, 0.18, 0.26), 0.8, 0)}
line = lambda rows: airframe.curved(np.array(rows, float))
HALF, TOP, LOW = (line(FACTS[k]) for k in ("half", "top", "bottom"))
HIGH_CORNER, LOW_CORNER = (line(FACTS["corner"][k]) for k in ("high", "low"))
ANGLES = np.radians(np.concatenate([np.linspace(-90, -68, 7), np.linspace(-66, -38, 12), np.linspace(-32, 32, 9), np.linspace(38, 66, 12), np.linspace(68, 90, 7)]))     # round each section from under it to its ridge, close at its corners


def shape(s, inset=0.0):
	"""The housing's own starboard half section: BL, WL from its underside round to its ridge."""
	b, t, u = float(HALF(s)) - inset, float(TOP(s)) - inset, float(LOW(s)) + inset
	out = [(0, u)]
	for r, turn, y in ((max(float(LOW_CORNER(s)) - inset, 0.1), (-90, 0), u), (max(float(HIGH_CORNER(s)) - inset, 0.1), (0, 90), t)):
		a = np.radians(np.linspace(*turn, 12))
		middle = (b - r, y + r if y == u else y - r)
		out += [(middle[0] + r * np.cos(q), middle[1] + r * np.sin(q)) for q in a]
	return np.array([*out, (0, t)])


def polar(section, middle=135.5):
	"""A half section at the angles all share, about one point."""
	p = np.asarray(section, float) - [0, middle]
	q, r = np.arctan2(p[:, 1], p[:, 0]), np.hypot(*p.T)
	out = []
	for a in ANGLES:     # the place on the outline that lies at each angle, on its straight runs too
		i = int(np.clip(np.searchsorted(q, a), 1, len(q) - 1))
		u, v = p[i - 1], p[i]
		d = np.array([np.cos(a), np.sin(a)])
		e = v - u
		k = d[0] * e[1] - d[1] * e[0]
		out.append(d * (u[0] * e[1] - u[1] * e[0]) / k if abs(k) > 1e-9 else d * r[i])
	return np.array(out) + [0, middle]


def ring(s, base):
	own = polar(shape(s))
	x = np.clip((s - JOINS[0]) / (JOINS[1] - JOINS[0]), 0, 1)
	k = x * x * (3 - 2 * x)
	if k < 1:
		half = base(s)
		own = polar(np.vstack([[0, half[0, 1]], half])) * (1 - k) + own * k
	return own


def fit(m, base, both):
	"""base: the fin base's own half section at a station, which the housing takes over from."""
	end = FACTS["half"][-1][0]
	s = np.concatenate([np.linspace(JOINS[0] - 0.05, end - 0.8, 40), [end - 0.4, end - 0.12, end]])
	rows = np.array([np.column_stack([np.full(len(ANGLES), v), ring(v, base)]) for v in s])
	for i, inset in ((-1, 0.22), (-2, 0.07)):     # its edge rounded over
		rows[i, :, 1:] = polar(shape(end, inset))
	m.loft("airframe", "chute.skin", both(rows), "paint", closed=True)
	inner = [np.column_stack([np.full(len(ANGLES), end - back), polar(shape(end, inset))]) for back, inset in ((0, 0.22), (0.12, 0.42), (0.6, 0.5), (4.5, 0.5))]
	m.loft("airframe", "chute.well", both(np.array(inner)), "black", closed=True, inward=True)
	deep = end - FACTS["pack"]["depth"]
	edge = polar(shape(end, 0.45))
	def face(b, w):     # the bag bulges out between its edges, a shallow quilting on it
		k = min(1, np.hypot(b / 4.5, (w - 135.6) / 7.6))
		return deep - 0.9 + 1.6 * (1 - k ** 2.4) + 0.12 * np.sin(1.9 * b) * np.sin(1.3 * (w - 135.6)) * (1 - k)
	pack = []
	for k in (1.0, 0.92, 0.82, 0.7, 0.57, 0.43, 0.28, 0.14):
		q = edge.copy()
		q[:, 0] *= k
		q[:, 1] = 135.6 + (q[:, 1] - 135.6) * k
		pack.append(np.column_stack([[face(*o) for o in q], q]))
	pack = both(np.array(pack))
	m.loft("airframe", "chute.pack", np.concatenate([pack, pack[:, :1]], 1), "pack", facing=(1, 0, 0))
	m.cap("airframe", "chute.pack.middle", pack[-1], "pack", (deep - 10, 0, 135.6), smooth=True)
	def ribbon(name, points, wide, finish, proud=0.16):
		p = np.array(points, float)
		run = np.vstack([p[0] + (p[1] - p[0]) * t for t in np.linspace(0, 1, 7)]) if len(p) == 2 else p
		way = np.gradient(run, axis=0)
		way /= np.linalg.norm(way, axis=1, keepdims=True)
		out = np.column_stack([-way[:, 1], way[:, 0]]) * wide / 2
		m.loft("airframe", name, np.array([[(face(*q) + proud, *q) for q in (a - o, a - o / 2, a, a + o / 2, a + o)] for a, o in zip(run, out)]), finish, facing=(1, 0, 0))
	for side, word in SIDES:
		ribbon(f"chute.strap.{word}", [(side * 3.4, 142.2), (side * 2.3, 137.0), (side * 0.8, 133.0), (side * -1.4, 129.6)], 0.55, "pack_strap")
		ribbon(f"chute.strap.low.{word}", [(side * 3.9, 134.2), (side * 0.4, 131.6)], 0.45, "pack_strap", 0.2)
	ribbon("chute.label", [(0, 135.4), (0, 141.0)], 3.0, "pack_label", 0.24)
	m.loft("airframe", "chute.flap", np.array([[(face(b, 129.0) + 0.3, b, 129.0) for b in (-2.6, 0, 2.6)], [(face(b, 131.0) + 0.3, b, 131.0) for b in (-0.7, 0, 0.7)]]), "pack_flap", facing=(1, 0, 0), smooth=False)
	p = FACTS["pods"]
	r = p["radius"]
	k = np.linspace(0, 1, 11)
	run = np.concatenate([p["nose"][0] + (p["round"] + 6 - p["nose"][0]) * k ** 1.6, [545.0], p["end"] - r + r * np.sin(np.linspace(0, np.pi / 2 - 0.12, 8))])
	wide = np.concatenate([r * np.sin(k * np.pi / 2) ** 0.8, [r], r * np.cos(np.linspace(0, np.pi / 2 - 0.12, 8))])
	wide[0] = 0.12
	t = np.clip((run - p["nose"][0]) / (p["round"] + 6 - p["nose"][0]), 0, 1)
	b, w = (p["nose"][i + 1] + (p["middle"][i] - p["nose"][i + 1]) * t * (2 - t) for i in (0, 1))
	a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
	for side, word in SIDES:
		rings = np.array([np.column_stack([np.full(24, x), side * (y + g * np.cos(a)), z + g * np.sin(a)]) for x, y, z, g in zip(run, b, w, wide)])
		m.loft("airframe", f"chute.pod.{word}", rings, "paint", closed=True)
		m.cap("airframe", f"chute.pod.{word}.end", rings[-1], "paint", rings[-3].mean(0), smooth=True)
	c = FACTS["light"]
	r, z = c["radius"], c["waterline"]
	m.tube("airframe", "chute.light", [(c["from"], 0, float(TOP(c["from"])) - r * 0.6), (c["from"] + 4, 0, z - 0.55), (c["end"] - 3.0, 0, z), (c["end"] - 1.1, 0, z)], [r * 0.3, r * 0.9, r, r], "paint", columns=16)
	m.tube("airframe", "light.tail", [(c["end"] - 1.2, 0, z), (c["end"] - 0.5, 0, z), (c["end"] - 0.1, 0, z), (c["end"], 0, z)], [r * 0.94, r * 0.9, r * 0.6, r * 0.2], "tail_clear", columns=16)
