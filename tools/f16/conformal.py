# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Block 52+'s conformal fuel tanks: a pair lying on the fuselage's shoulders
# from beside the canopy to ahead of the fin, each a node the loadout shows
# (conformal_left, conformal_right). The skin under them is whole. Numbers in
# facts.json under `conformal`; places as in exterior.py: FS, BL, WL, inches.
import json
from pathlib import Path

import numpy as np

import airframe
import surfaces

FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())["conformal"]
SIDES = ((1, "right"), (-1, "left"))
NOSE, TOE = FACTS["nose"], FACTS["toe"]
ROUND = 396.0     # aft of here the outline turns in to the toe
SUNK = 1.1        # how far the edge goes on into the skin


def turned(s):
	"""A station as the way round to the toe, so that a line drawn on it closes round and not to a point."""
	s = np.asarray(s, float)
	return np.where(s < ROUND, s, ROUND + (TOE[0] - ROUND) * np.arcsin(np.clip((s - ROUND) / (TOE[0] - ROUND), 0, 1)))


def line(rows, first, last):
	"""A smooth line through [station, value] rows from the nose's value to the toe's."""
	p = np.array([[NOSE[0], first], *rows, [TOE[0], last]], float)
	f = airframe.curved(np.column_stack([turned(p[:, 0]), p[:, 1]]))
	return lambda s: f(turned(s))


class Ground:
	"""The skin a tank lies on, seen from above: the built starboard body and wing."""

	def __init__(self, m):
		out = []
		for node in ("airframe", "wing_right"):
			part = m.part(node)
			v = np.asarray(part.vertices, float)
			t = np.array([[f[0], f[i], f[i + 1]] for f in part.faces for i in range(1, len(f) - 1)])
			t = v[t]
			out.append(t[(t[..., 0].max(1) > 172) & (t[..., 0].min(1) < 448) & (t[..., 1].max(1) > 10) & (t[..., 1].min(1) < 52) & (t[..., 2].max(1) > 96) & (t[..., 2].max(1) < 128)])
		self.t = np.concatenate(out)

	def __call__(self, s, b):
		"""The highest skin at each place, looking down."""
		a, u, v = self.t[:, 0], self.t[:, 1] - self.t[:, 0], self.t[:, 2] - self.t[:, 0]
		area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
		ok = np.abs(area) > 1e-9
		a, u, v, area = a[ok], u[ok], v[ok], area[ok]
		out = np.full(len(s), np.nan)
		for i, (x, y) in enumerate(zip(s, b)):
			p, q = x - a[:, 0], y - a[:, 1]
			j, k = (p * v[:, 1] - q * v[:, 0]) / area, (u[:, 0] * q - u[:, 1] * p) / area
			hit = (j >= -1e-6) & (k >= -1e-6) & (j + k <= 1 + 1e-6)
			if hit.any():
				out[i] = (a[hit, 2] + j[hit] * u[hit, 2] + k[hit] * v[hit, 2]).max()
		if np.isnan(out).any():
			raise ValueError(f"a tank's edge is off the skin at {[(round(float(x)), round(float(y), 1)) for x, y in zip(s[np.isnan(out)], b[np.isnan(out)])]}")
		return out


def stations():
	nose = NOSE[0] + (216.3 - NOSE[0]) * np.linspace(0.012, 1, 24) ** 1.25
	run = np.linspace(216.3, ROUND, 62)[1:]
	return np.concatenate([nose, run, ROUND + (TOE[0] - ROUND) * np.sin(np.linspace(0, np.pi / 2 - 0.035, 32))[1:]])


def sections(m):
	"""The starboard tank's sections, from its foot out and over to its inner edge, both edges sunk in the skin."""
	ground = Ground(m)
	s = stations()
	foot, inner = line(FACTS["foot"], NOSE[1], TOE[1])(s), line(FACTS["inner"], NOSE[1], TOE[1])(s)
	low, high = ground(s, foot), ground(s, inner)
	end = float(ground(np.array([TOE[0]]), np.array([TOE[1]]))[0])
	wall = line(FACTS["wall"], NOSE[1], TOE[1])(s)
	top = line(FACTS["crest"], NOSE[2], end)(s)
	bend = airframe.curved(np.array(FACTS["bend"]["rows"]))(s)
	turn = airframe.curved(np.array(FACTS["round"]))(s)
	crest = inner + (np.maximum(wall, foot - 1) - inner) * airframe.curved(np.array(FACTS["across"]))(s)
	top = np.maximum(top, np.maximum(low, high) + 0.05)
	middle = low + 0.56 * (top - low)
	rows = []
	for i in range(len(s)):
		up = np.linspace(0, 1, 9)
		face = np.column_stack([wall[i] - (wall[i] - foot[i]) * (1 - up) ** 2, low[i] + (middle[i] - low[i]) * up])
		a = np.linspace(0, np.pi / 2, 15)[1:]
		over = np.column_stack([crest[i] + (wall[i] - crest[i]) * np.cos(a) ** (2 / turn[i]), middle[i] + (top[i] - middle[i]) * np.sin(a) ** (2 / turn[i])])
		x = np.linspace(0, 1, 13)[1:]
		down = np.column_stack([crest[i] + (inner[i] - crest[i]) * x, top[i] + (high[i] - top[i]) * (np.hypot(x, bend[i]) - bend[i]) / (np.hypot(1, bend[i]) - bend[i])])
		ring = np.vstack([face, over, down])
		sink = SUNK * np.clip((s[i] - NOSE[0]) / 6, 0.15, 1)
		first, last = ring[0] + [-0.35 * sink, -sink], ring[-1] + [0, -sink]
		rows.append(np.column_stack([np.full(len(ring) + 2, s[i]), np.vstack([first, ring, last])]))
	return np.array(rows)


def outlet(m, node, rings):
	"""The hood on the starboard tank: a wedge rising aft off its skin, dark behind."""
	f = FACTS["outlet"]
	i = np.abs(rings[:, 0, 0] - f["foot"][0][0] - 3).argsort()[:8]
	near = rings[np.sort(i)][:, 16:]
	def skin(s, b):
		by = [np.interp(b, r[::-1, 1], r[::-1, 2]) for r in near]
		return float(np.interp(s, near[:, 0, 0], by))
	k = np.linspace(0, 1, 9)
	foot = [np.array(f["foot"][0]) * (1 - q) + np.array(f["foot"][1]) * q for q in k]
	foot = np.array([[s, b, skin(s, b) - 0.15] for s, b in foot])
	top = np.array(f["top"][0]) * (1 - k[:, None]) + np.array(f["top"][1]) * k[:, None]
	drop = 0.55 * np.maximum(0, 1 - np.minimum(k, 1 - k) / 0.1)      # its corners rounded
	top[:, 2] -= drop
	base = np.array([[s, b, skin(s, b) - 0.15] for s, b, _ in top])
	lip = top + [0.0, 0, -0.18] - (top - top.mean(0)) * 0.03
	rise = np.linspace(0, 1, 7)[:, None, None]
	bow = np.sin(np.pi * rise) * np.array([0, 0, 0.25])
	m.loft(node, "conformal.outlet.face", foot * (1 - rise) + top * rise + bow, "paint", facing=(-1, 0, 1))
	m.loft(node, "conformal.outlet.lip", np.array([top, lip]), "paint", facing=(1, 0, 0), smooth=False)
	back = lip + [-0.6, 0, 0]      # the mouth's back, its top under the face as that falls away forward
	back[:, 2] -= 0.6 * np.maximum(0, (top - foot)[:, 2] / (top - foot)[:, 0])
	m.loft(node, "conformal.outlet.mouth", np.array([back, base + [-0.6, 0, 0]]), "black", facing=(1, 0, 0), smooth=False)
	m.loft(node, "conformal.outlet.roof", np.array([lip, back]), "black", facing=(0, 0, -1), smooth=False)
	for e, out in ((0, -1), (-1, 1)):
		edge = (foot * (1 - rise) + top * rise + bow)[:, e]
		down = np.array([[s, b, min(z, skin(s, b) - 0.15)] for s, b, z in edge])
		m.loft(node, f"conformal.outlet.side.{e}", np.array([edge, down]), "paint", facing=(0, out, 0), smooth=False)
		m.loft(node, f"conformal.outlet.inside.{e}", np.array([edge, down]) - [0, out * 0.05, 0.02], "black", facing=(0, -out, 0), smooth=False)      # its inner face, seen aft of the mouth


def fit(m):
	rings = sections(m)
	for side, word in SIDES:
		node = m.joint(f"conformal_{word}", (NOSE[0], 0, 0), None, "show", None, "stores", [[0.0, 0.0], [1.0, 1.0]])
		r = rings * [1, side, 1]
		m.loft(node, f"conformal.{word}", r, "paint", inside=(300, side * 30, 108))
		for k, tag in ((0, "nose"), (-1, "toe")):
			m.cap(node, f"conformal.{tag}.{word}", r[k], "paint", r[k + 1 if k == 0 else -2].mean(0))
		if side > 0:
			outlet(m, node, rings)
