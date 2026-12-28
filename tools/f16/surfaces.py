# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The F-16C's wing, tails and fins as functions and grids of points, in inches of FS, WL and BL (airframe.py). The
# numbers are facts.json's `surfaces`. The wing stands as on a parked jet, which is its rest.
import json, math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())

# NACA 64A010's thickness (Selig's table, naca64a010.dat), as shares of the chord; the wing's 64A204 takes its form at 0.4
THICKNESS = np.array([(0, 0), (0.0005, 0.002677), (0.001, 0.003766), (0.002, 0.005282), (0.0035, 0.006901), (0.005, 0.008149), (0.0075, 0.009803), (0.01, 0.011167), (0.02, 0.015294), (0.03, 0.01842), (0.05, 0.02331),
	(0.07, 0.027203), (0.1, 0.032014), (0.14, 0.037073), (0.2, 0.042737), (0.25, 0.046079), (0.3, 0.048369), (0.35, 0.049681), (0.4, 0.049954), (0.45, 0.048931), (0.5, 0.046834), (0.55, 0.043868),
	(0.6, 0.04021), (0.65, 0.035967), (0.7, 0.031242), (0.75, 0.026205), (0.8, 0.021023), (0.85, 0.01583), (0.9, 0.010633), (0.95, 0.005404), (1, 0)])
EDGE = 0.0008  # a trailing edge's half thickness, share of the chord


def camber(x, lift, a=0.8):
	"""NACA's mean line for a load level back to a, then falling to nothing at the trailing edge (Abbott and von Doenhoff)."""
	x = np.clip(np.asarray(x, float), 1e-6, 1 - 1e-6)
	g = -1 / (1 - a) * (a * a * (0.5 * math.log(a) - 0.25) + 0.25)
	h = 1 / (1 - a) * (0.5 * (1 - a) ** 2 * math.log(1 - a) - 0.25 * (1 - a) ** 2) + g
	gap = np.where(np.abs(a - x) < 1e-6, 1e-6, a - x)
	inner = 1 / (1 - a) * (0.5 * gap**2 * np.log(np.abs(gap)) - 0.5 * (1 - x) ** 2 * np.log(1 - x) + 0.25 * (1 - x) ** 2 - 0.25 * gap**2)
	return lift / (2 * math.pi * (a + 1)) * (inner - x * np.log(x) + g - h * x)


def half(x):
	"""The wing's half thickness, a share of the chord."""
	return np.maximum(np.interp(np.sqrt(np.clip(x, 0, 1)), np.sqrt(THICKNESS[:, 0]), THICKNESS[:, 1]) * 0.4, EDGE * np.clip(x, 0, 1))


def line(points, at):
	p = np.asarray(points, float)
	return np.interp(at, p[:, 0], p[:, 1]) if len(p) > 2 else p[0, 1] + (np.asarray(at, float) - p[0, 0]) * (p[1, 1] - p[0, 1]) / (p[1, 0] - p[0, 0])


class Wing:
	"""The wing on one side: x a share of the chord, at a buttline."""

	def __init__(self):
		w = FACTS["surfaces"]["wing"]
		self.leading, self.trailing, self.height, self.twist, self.root = w["leading"], w["trailing"], w["height"], w["twist"], w["root"]
		self.lift = 0.2

	def chord(self, b):
		return line(self.trailing, b) - line(self.leading, b)

	def point(self, x, b, side):
		"""side: 1 the upper skin, -1 the lower, 0 the mean line. (..., 3) as FS, WL, BL."""
		x, b = np.broadcast_arrays(np.asarray(x, float), np.asarray(b, float))
		c = self.chord(b)
		up = camber(x, self.lift) * c + side * half(x) * c
		turn = np.radians(line(self.twist, b))
		return np.stack([line(self.leading, b) + x * c * np.cos(turn) + up * np.sin(-turn), line(self.height, b) + x * c * np.sin(turn) + up * np.cos(turn), b], -1)

	def raised(self, p):
		"""The upper skin's points (FS, WL, BL) lifted by the strip over the wing's root."""
		inner, outer = self.root["run"]
		top, share = np.array(self.root["top"], float), np.linspace(0, 1, 200)
		own = self.point(share, inner, 1)
		rise = np.maximum(top[:, 1] - np.interp(top[:, 0], own[:, 0], own[:, 1]), 0)
		s, last, end = p[..., 0], top[-1, 0], float(line(self.trailing, inner))
		up = np.interp(s, top[:, 0], rise, left=0) * np.clip((end - s) / (end - last), 0, 1)
		out = p.copy()
		out[..., 1] += up * np.clip((outer - p[..., 2]) / (outer - inner), 0, 1.1)
		return out

	def grid(self, b, x):
		"""Round the section from the trailing edge under the leading edge to the trailing edge over it: (stations, columns, 3)."""
		b, x = np.asarray(b, float)[:, None], np.asarray(x, float)
		return np.concatenate([self.point(x[::-1], b, -1), self.point(x[1:], b, 1)], 1)


class Plate:
	"""A tail or fin between two root and two tip corners, biconvex: corners [FS, along] at the root and tip."""

	def __init__(self, name):
		p = FACTS["surfaces"][name]
		self.leading, self.trailing, self.thickness = p["leading"], p["trailing"], p["thickness"]
		self.span = p["span"]
		self.rise = p.get("rise", [[0, 0], [1, 0]])  # how much further in along the span the trailing edge's corner stands than the leading one's
		self.place = p["place"]  # [WL, BL] of the plane at a point along the span, and the way it runs out

	def point(self, x, s, side):
		x, s = np.broadcast_arrays(np.asarray(x, float), np.asarray(s, float))
		rise = line(self.rise, s)
		a, b = line(self.leading, s), line(self.trailing, s + rise)
		t = line(self.thickness, s) / 100 * (b - a) * 2 * x * (1 - x) + 0.04
		up, out = self.place["run"]
		at, wl, bl = self.place["at"], *self.place["from"]
		along = s + rise * x - at
		return np.stack([a + (b - a) * x, wl + along * up + side * t * out, bl + along * out - side * t * up], -1)

	def grid(self, s, x):
		s, x = np.asarray(s, float)[:, None], np.asarray(x, float)
		return np.concatenate([self.point(x[::-1], s, -1), self.point(x[1:], s, 1)], 1)


def spread(n, both=False):
	"""Shares along a chord, closer at the leading edge (and at the trailing one)."""
	t = np.linspace(0, 1, n)
	return (1 - np.cos(np.pi * t)) / 2 if both else t**1.8


def shapes(triangles):
	"""Every surface as triangles for look.py."""
	wing = Wing()
	w = triangles(wing.grid(np.linspace(38, 180, 20), spread(24)))
	out = {"wing": (w, "wing")}
	for name, n in (("tailplane", 14), ("fin", 14), ("ventral", 8)):
		p = Plate(name)
		at = np.unique(np.concatenate([np.linspace(a, b, n) for a, b in zip(p.span, p.span[1:])]))
		g = p.grid(at if p.span[-1] > p.span[0] else at[::-1], spread(14, True))
		out[name] = (triangles(g[::-1] if name == "ventral" else g, mirror=name != "fin"), "wing")
	return out
