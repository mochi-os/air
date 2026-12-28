# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's engine nacelle, starboard, as rings of points (FS, WL, BL): round everywhere, on a middle line that comes
# in nose up and turns up again at the exhausts, each ring square to a tilt of its own. The numbers are facts.json's
# `nacelle`. From the front: the lip, the cowl, the fan's exhaust ring round the bare inner pipe, and inside them the
# inlet's duct, the spinner and the fan.
import json, math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())["nacelle"]


def smooth(points):
	from airframe import curved
	return curved(points)


class Nacelle:
	def __init__(self, facts=None):
		f = facts or FACTS
		self.facts, self.middle = f, f["middle"]["value"]
		self.line, self.tilt, self.cowl = (smooth(f[k]["at"]) for k in ("line", "tilt", "cowl"))
		self.duct, self.fan, self.pipe = (smooth(f[k]["at"]) for k in ("duct", "exhaust", "pipe"))

	def around(self, s, r, count=72, tilt=None):
		"""One ring: its middle on the middle line at a station, square to the line's tilt there. (count, 3) from the top, outboard first."""
		a = np.linspace(0, 2 * math.pi, count, endpoint=False)
		t = math.radians(float(self.tilt(s)) if tilt is None else tilt)
		up = r * np.cos(a)
		return np.stack([s - up * math.sin(t), float(self.line(s)) + up * math.cos(t), self.middle + r * np.sin(a)], -1)

	def rings(self, stations, radius, count=72):
		return np.stack([self.around(s, float(radius(s)), count) for s in stations])

	def lip(self, count=72, steps=12):
		"""The rounded front edge from the cowl round to the duct: an ellipse on each side of the foremost ring."""
		e = self.facts["lip"]
		s0, r0 = e["front"], e["radius"]
		out = []
		for v in np.linspace(math.pi / 2, 0, steps):      # the outer side: from where it meets the cowl to the front
			s = s0 + e["outer"][0] * (1 - math.cos(v))
			out.append((s, r0 + e["outer"][1] * math.sin(v)))
		for v in np.linspace(0, math.pi / 2, steps)[1:]:
			s = s0 + e["inner"][0] * (1 - math.cos(v))
			out.append((s, r0 - e["inner"][1] * math.sin(v)))
		return np.stack([self.around(s, r, count) for s, r in out])


def fit(m):
	"""Both nacelles: a rounded lip on the cowl, the duct down to the fan, and the inner pipe in the fan's exhaust ring."""
	n = Nacelle()
	f = n.facts
	e, lip = f["ends"], f["lip"]
	order = [0, 2, 1]
	hub = lambda s: np.array([s, n.middle, float(n.line(s))])
	start = lip["front"] + lip["outer"][0]
	inner = lip["front"] + lip["inner"][0]
	rows = {
		"cowl.lip": (n.lip()[..., order], "paint", False), "cowl": (n.rings(np.linspace(start, e["cowl"], 44), n.cowl)[..., order], "paint", False),
		"cowl.duct": (n.rings(np.linspace(inner, e["fan"], 14), n.duct)[..., order], "duct", True),
		"cowl.exhaust": (n.rings(np.linspace(e["cowl"] - 34, e["cowl"], 14), n.fan)[..., order], "dark", True),
		"pipe": (n.rings(np.linspace(e["cowl"] - 34, e["pipe"], 16), n.pipe)[..., order], "bare", False),
		"pipe.in": (n.rings(np.linspace(e["pipe"] - 24, e["pipe"], 10), lambda s: float(n.pipe(s)) - 0.5)[..., order], "burnt", True),
	}
	for side, word in ((1, "right"), (-1, "left")):
		k = np.array([1, side, 1])
		node = m.joint(f"nacelle_{word}", (570, side * n.middle, float(n.line(570))))
		for name, (grid, finish, inward) in rows.items():
			if name == "cowl.lip":      # it turns back on itself, so it is wound by where its middle lies
				ring = grid.mean(1).mean(0)
				m.loft(node, f"{name}.{word}", grid * k, finish, closed=True)
				continue
			m.loft(node, f"{name}.{word}", grid * k, finish, closed=True, inward=inward)
		m.loft(node, f"cowl.end.{word}", np.stack([rows["cowl"][0][-1], rows["cowl.exhaust"][0][-1]]) * k, "paint", closed=True, facing=(1, 0, 0), smooth=False)
		m.loft(node, f"pipe.end.{word}", np.stack([rows["pipe"][0][-1], rows["pipe.in"][0][-1]]) * k, "bare", closed=True, facing=(1, 0, 0), smooth=False)
		m.loft(node, f"exhaust.back.{word}", np.stack([rows["cowl.exhaust"][0][0], rows["pipe"][0][0]]) * k, "dark", closed=True, facing=(1, 0, 0), smooth=False)
		m.cap(node, f"pipe.back.{word}", rows["pipe.in"][0][0] * k, "dark", (hub(e["pipe"] - 40)) * k)
	carried = pylon(m, n)
	for side, word in ((1, "right"), (-1, "left")):
		k = np.array([1, side, 1])
		node = f"nacelle_{word}"
		m.loft(node, f"nacelle.pylon.{word}", carried * k, "paint", closed=True, round_=2)
	fans(m, n)
	core(m, n)


def pylon(m, n):
	"""The fairing that carries a nacelle on the body: an aerofoil at each buttline, hollow above where it runs up onto the nacelle."""
	p = n.facts["pylon"]
	line = {k: smooth(np.column_stack([p["across"], p[k]])) for k in ("front", "rear", "upper", "lower", "edge")}
	x = np.concatenate([0.1 * (1 - np.cos(np.linspace(0, np.pi / 2, 9))), np.linspace(0.1, 1, 26)[1:]])
	swell = np.where(x < 0.1, np.sqrt(np.clip(1 - (1 - x / 0.1) ** 2, 0, 1)), 1.0)
	fall = np.clip((x - 0.45) / 0.55, 0, 1)
	fall = fall * fall * (2.2 - 1.2 * fall)
	first = p["across"][0]
	run = np.linspace(first, 35, 200)                                      # its columns evenly along the crest, which climbs steeply at the nacelle
	far = np.concatenate([[0], np.cumsum(np.hypot(np.diff(run), np.diff(line["upper"](run))))])
	share = ((np.interp(np.linspace(0, far[-1], 34), far, run) - first) / (35 - first))[:, None]

	def lay(which, lift):
		"""One face, body to nacelle: its outer end just inside the cowl's own skin at its own height, so nothing of it shows in the duct or the exhaust."""
		end = np.full(len(x), 32.0)
		for _ in range(12):
			b = first + share * (end - first)
			at = {k: line[k](b) for k in line}
			mid = (at["upper"] + at["lower"]) / 2
			z = mid + (at[which] - mid) * swell * (1 - fall) + (at["edge"] - mid) * fall + lift * x
			s = at["front"] + (at["rear"] - at["front"]) * x
			r, off = n.cowl(s[-1]), z[-1] - n.line(s[-1])
			end = 0.5 * end + 0.5 * (n.middle - np.sqrt(np.maximum(r * r - off * off, 60.0)) + 2.4 - 2.1 * x)
		return np.stack([s, b, z], -1)

	return np.concatenate([lay("lower", -0.05)[:, ::-1], lay("upper", 0.05)[:, 1:]], 1)


def fans(m, n):
	"""The spinner and fan, which turn, and the vanes behind that do not."""
	f = n.facts["fan"]
	front, hub, count = f["front"], f["hub"], f["blades"]
	outer = float(n.duct(front)) - 0.25
	middle = np.array([front, n.middle, float(n.line(front))])
	ahead = np.array([front - 20, n.middle, float(n.line(front - 20))]) - middle
	way = -ahead / np.linalg.norm(ahead)             # aft along the shaft
	up = np.cross(way, [0, 1.0, 0])
	up *= np.sign(up[2])
	across = np.cross(way, up)
	a = np.linspace(0, 2 * np.pi, 40, endpoint=False)
	turned = lambda d, r, t: middle + np.asarray(d, float)[..., None] * way + np.asarray(r, float)[..., None] * (np.cos(t)[..., None] * up + np.sin(t)[..., None] * across)
	spinner = np.array(f["spinner"]["at"], float)
	r = np.linspace(hub - 0.4, outer, 8)
	k = (r - r[0]) / (r[-1] - r[0])
	twist, chord = np.radians(np.interp(k, [0, 1], f["turn"])), np.interp(k, [0, 1], f["chord"])
	t = np.linspace(-0.5, 0.5, 7)
	thick = 0.045 * chord[:, None] * np.sqrt(np.clip(1 - (2 * t) ** 2, 0, 1)) + 0.02
	bow = 0.07 * chord[:, None] * (1 - (2 * t) ** 2)
	for side, word in ((1, "right"), (-1, "left")):
		mirror = np.array([1, side, 1])
		node = m.joint(f"fan_{word}", middle * mirror, f"nacelle_{word}", "rotate", way * mirror, f"fan.{word}", [[-np.pi, -np.pi], [np.pi, np.pi]])
		m.loft(node, f"spinner.{word}", np.array([turned(s - front, q, a) for s, q in spinner]) * mirror, "spinner", closed=True)
		m.cap(node, f"spinner.tip.{word}", turned(spinner[0, 0] - front, spinner[0, 1], a) * mirror, "spinner", middle * mirror)
		for i in range(count):
			at = 2 * np.pi * i / count
			faces = []
			for sign in (1, -1):
				d = t * chord[:, None] * np.cos(twist)[:, None] - (bow + sign * thick / 2) * np.sin(twist)[:, None]
				e = t * chord[:, None] * np.sin(twist)[:, None] + (bow + sign * thick / 2) * np.cos(twist)[:, None]
				faces.append(np.stack([turned(d[j] + 2.6, r[j], at + e[j] / r[j]) for j in range(len(r))]))
			ring = np.concatenate([faces[0], faces[1][:, ::-1]], 1)
			m.loft(node, f"fan.blade.{word}", ring * mirror, "fan", closed=True, copy=i)
		# a dark wall far behind, with straight vanes before it
		still = f"nacelle_{word}"
		wall = turned(9.5, outer + 0.4, a)
		m.cap(still, f"fan.back.{word}", wall * mirror, "dark", turned(30, 0.0, a[:1])[0] * mirror)


def core(m, n):
	"""What shows down the inner pipe: a plug on struts before a dark wall."""
	e = n.facts["ends"]
	hub = lambda s: np.array([s, n.middle, float(n.line(s))])
	line = [(e["pipe"] - 22, 5.2), (e["pipe"] - 17, 4.9), (e["pipe"] - 12, 3.4), (e["pipe"] - 9.5, 1.6), (e["pipe"] - 9, 0.2)]
	a = np.linspace(0, 2 * np.pi, 28, endpoint=False)
	for side, word in ((1, "right"), (-1, "left")):
		k = np.array([1, side, 1])
		rows = np.array([hub(s) + r * np.column_stack([np.zeros(28), np.sin(a), np.cos(a)]) for s, r in line])
		m.loft(f"nacelle_{word}", f"plug.{word}", rows * k, "burnt", closed=True, inside=rows[0].mean(0) * k)
		m.cap(f"nacelle_{word}", f"plug.tip.{word}", rows[-1] * k, "burnt", rows[0].mean(0) * k)
		for i in range(6):
			t = 2 * np.pi * (i + 0.5) / 6
			out = np.array([0, np.sin(t), np.cos(t)])
			m.box(f"nacelle_{word}", f"plug.strut.{word}", (hub(e["pipe"] - 19.5) + out * 8.6) * k, (4.0, 0.35, 2.2), "burnt", axes=[out * k, np.cross(out, [1, 0, 0]) * k, [1, 0, 0]], copy=i)


def shapes(triangles):
	n = Nacelle()
	e = n.facts["ends"]
	return {
		"nacelle_lip": (triangles(n.lip()[:, list(range(72)) + [0]]), "skin"),
		"nacelle": (triangles(n.rings(np.linspace(n.facts["lip"]["front"] + n.facts["lip"]["outer"][0], e["cowl"], 40), n.cowl)[:, list(range(72)) + [0]][:, ::-1]), "skin"),
		"nacelle_pipe": (triangles(n.rings(np.linspace(e["cowl"] - 30, e["pipe"], 12), n.pipe)[:, list(range(72)) + [0]][:, ::-1]), "bare"),
	}
