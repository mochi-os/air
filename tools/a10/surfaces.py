# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The A-10's wing, tailplane and fins as functions and grids of points, in inches of FS, WL and BL (airframe.py). The
# numbers are facts.json's `wing`, `fin` and `tailplane`. The wing stands as in level flight, which is its rest.
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())

# NACA 64A010's thickness (Selig's table, naca64a010.dat), as shares of the chord; the tail's 64A013 takes its form at 1.3
THICKNESS = np.array([(0, 0), (0.0005, 0.002677), (0.001, 0.003766), (0.002, 0.005282), (0.0035, 0.006901), (0.005, 0.008149), (0.0075, 0.009803), (0.01, 0.011167), (0.02, 0.015294), (0.03, 0.01842), (0.05, 0.02331),
	(0.07, 0.027203), (0.1, 0.032014), (0.14, 0.037073), (0.2, 0.042737), (0.25, 0.046079), (0.3, 0.048369), (0.35, 0.049681), (0.4, 0.049954), (0.45, 0.048931), (0.5, 0.046834), (0.55, 0.043868),
	(0.6, 0.04021), (0.65, 0.035967), (0.7, 0.031242), (0.75, 0.026205), (0.8, 0.021023), (0.85, 0.01583), (0.9, 0.010633), (0.95, 0.005404), (1, 0)])
EDGE = 0.0012  # a trailing edge's half thickness, share of the chord


def four(x, thick):
	"""NACA's four-digit half thickness, closed at the trailing edge but for its own thin edge; a share of the chord."""
	x = np.clip(x, 0, 1)
	return np.maximum(5 * thick * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4), EDGE * x)


def mean(x, high=0.06, at=0.7):
	"""The four-digit mean line of the wing's 67-series sections, 6% high at 70% of the chord: its height and its slope."""
	x = np.clip(x, 0, 1)
	fore, aft = high / at**2, high / (1 - at) ** 2
	return np.where(x < at, fore * (2 * at * x - x * x), aft * (1 - 2 * at + 2 * at * x - x * x)), np.where(x < at, fore, aft) * 2 * (at - x)


class Wing:
	"""The starboard wing out to where the tip begins to curve: x a share of the chord, at a buttline of the cited plan."""

	def __init__(self, facts=None):
		w = facts or FACTS["wing"]
		self.root, self.tip, self.crank, self.half = (w[k]["value"] for k in ("root", "tip", "crank", "span"))
		self.half /= 2
		self.spar, self.dihedral, self.incidence = w["spar"]["value"], np.radians(w["dihedral"]["value"]), np.radians(w["incidence"]["value"])     # incidence at the crank and the tip
		self.height, self.thick = w["height"]["value"], w["thickness"]["value"]

	def out(self, b):
		"""How far a buttline lies out along the outer panel, 0 inboard of the crank."""
		return np.clip((np.asarray(b, float) - self.crank) / (self.half - self.crank), 0, None)

	def chord(self, b):
		return self.root + (self.tip - self.root) * self.out(b)

	def edge(self, b, share):
		"""The station of a share of the chord, seen from above."""
		return self.spar + (share - 0.58) * self.chord(b)

	def level(self, b):
		"""The chord line's waterline at the 58% line."""
		return self.height + np.maximum(np.asarray(b, float) - self.crank, 0) * np.tan(self.dihedral)

	def point(self, x, b, side):
		"""side: 1 the upper skin, -1 the lower, 0 the mean line. (..., 3) as FS, WL, BL, each section standing in its own fore and aft plane."""
		x, b = np.broadcast_arrays(np.asarray(x, float), np.asarray(b, float))
		c, k = self.chord(b), self.out(b)
		thick = self.thick[0] + (self.thick[1] - self.thick[0]) * k
		high, slope = mean(x)
		t = side * four(x, thick) / np.hypot(1, slope)
		along, up = (x - t * slope - 0.58) * c, (high + t) * c
		turn = self.incidence[0] + (self.incidence[1] - self.incidence[0]) * k     # nose up is positive
		return np.stack([self.spar + along * np.cos(turn) + up * np.sin(turn), self.level(b) - along * np.sin(turn) + up * np.cos(turn), b], -1)

	def grid(self, b, x):
		"""Round the section from the trailing edge under the leading edge to the trailing edge over it: (stations, columns, 3)."""
		b, x = np.asarray(b, float)[:, None], np.asarray(x, float)
		return np.concatenate([self.point(x[::-1], b, -1), self.point(x[1:], b, 1)], 1)

	def skin(self, s, b, side):
		"""The waterline of one skin at a station and buttline."""
		s, b = np.broadcast_arrays(np.asarray(s, float), np.asarray(b, float))
		x = (s - self.spar) / self.chord(b) + 0.58
		for _ in range(8):
			p = self.point(x, b, side)
			x = np.clip(x + (s - p[..., 0]) / self.chord(b), 0, 1)
		return self.point(x, b, side)[..., 1]


class Plate:
	"""A flat tail or fin of one section, 64A013: its corners along a line running out from a root."""

	def __init__(self, facts):
		self.fore, self.aft = (np.array(facts[k]["value"], float) for k in ("fore", "aft"))     # [along, FS] pairs
		self.place, self.run = np.array(facts["place"]["value"], float), np.array(facts["run"]["value"], float)     # [WL, BL] where along is 0, and the way it runs out
		self.incidence = np.radians(facts.get("incidence", {"value": 0})["value"])

	def point(self, x, s, side):
		x, s = np.broadcast_arrays(np.asarray(x, float), np.asarray(s, float))
		a, b = np.interp(s, *self.fore.T), np.interp(s, *self.aft.T)
		t = side * np.maximum(np.interp(np.sqrt(np.clip(x, 0, 1)), np.sqrt(THICKNESS[:, 0]), THICKNESS[:, 1]) * 1.3, EDGE * np.clip(x, 0, 1)) * (b - a)
		along = (x - 0.4) * (b - a)
		up = t * np.cos(self.incidence) - along * np.sin(self.incidence)
		run = self.run / np.linalg.norm(self.run)
		return np.stack([a + 0.4 * (b - a) + along * np.cos(self.incidence) + t * np.sin(self.incidence), self.place[0] + s * run[0] + up * run[1], self.place[1] + s * run[1] - up * run[0]], -1)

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
	out = {"wing": (triangles(wing.grid(np.concatenate([np.linspace(0, wing.crank, 6), np.linspace(wing.crank + 2, 326, 20)]), spread(30))), "wing")}
	for name in ("fin", "tailplane"):
		p = Plate(FACTS[name])
		out[name] = (triangles(p.grid(np.linspace(*p.fore[[0, -1], 0], 12), spread(20, True))), "wing")
	return out
