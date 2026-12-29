# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125's skin as numbers (claude/plans/air-h125.md, Contract): the body,
# one smooth shape fitted to the photos' outlines, and the engine cowling
# standing on it, joined by a fillet. shape.json holds the fitted numbers;
# build.py lofts its rings from here, and the photo fit measures the same
# functions, so what was fitted is what is built.
#
# Millimetres in the aircraft's own frame: X aft from the datum, Y to
# starboard, Z up from the ground.
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def cubic(f):
	# The four weights of a uniform cubic B-spline at f through its span
	return (1 - f) ** 3 / 6, (3 * f ** 3 - 6 * f ** 2 + 4) / 6, (-3 * f ** 3 + 3 * f ** 2 + 3 * f + 1) / 6, f ** 3 / 6


class Body:
	# At each station a section of two half superellipses (top, bottom, half
	# width, the height of the widest place, how square above and below), with
	# a smooth offset over it by station and by angle round it. Stations run
	# on a square root over the nose, where the section grows fastest.
	NUMBERS = ("top", "bottom", "half", "middle", "upper", "lower")

	def __init__(self, shape):
		self.step, self.start, self.bend = shape["step"], shape["start"], shape["bend"]
		self.numbers = np.array([shape["numbers"][name] for name in self.NUMBERS])
		self.offset = np.array(shape["offset"])
		self.rows, self.columns = self.offset.shape

	def along(self, station):
		x = np.maximum(np.asarray(station, float) - self.start, 0)
		return np.where(x < self.bend, 2 * np.sqrt(x * self.bend), self.bend + x)

	def basis(self, station):
		w = np.atleast_1d(self.along(station)) / self.step
		i = np.clip(np.floor(w).astype(int), 0, self.rows - 4)
		out = np.zeros((len(w), self.rows))
		for k, b in enumerate(cubic(w - i)):
			out[np.arange(len(w)), i + k] = b
		return out

	def around(self, angle):
		# The offset's columns, evenly from straight down to straight up, the
		# same both sides and level across the middle
		turn = 180 / (self.columns - 3)
		e = (np.degrees(np.arcsin(np.clip(np.sin(angle), -1, 1))) + 90) / turn
		i = np.clip(np.floor(e).astype(int), 0, self.columns - 4)
		out = np.zeros((len(e), self.columns))
		for k, b in enumerate(cubic(e - i)):
			out[np.arange(len(e)), i + k] = b
		out[:, 2] += out[:, 0]
		out[:, -3] += out[:, -1]
		out[:, [0, -1]] = 0
		return out

	def outline(self, station, angle):
		# y and z at each (station, angle) pair, the angle from starboard, up positive
		b = self.basis(station)
		top, bottom, half, middle, upper, lower = (b @ self.numbers.T).T
		c, s = np.cos(angle), np.sin(angle)
		n = np.where(s >= 0, upper, lower)
		height = np.where(s >= 0, top - middle, middle - bottom)
		y = half * np.sign(c) * np.abs(c) ** (2 / n)
		z = middle + height * np.sign(s) * np.abs(s) ** (2 / n)
		d = ((b @ self.offset) * self.around(angle)).sum(1)
		v = np.stack([y / half, 2 * (z - middle) / (top - bottom)], 1)
		v /= np.maximum(np.linalg.norm(v, axis=1), 1e-6)[:, None]
		return y + d * v[:, 0], z + d * v[:, 1]


def rounded(distances, radius):
	# The larger of several distances, their corner rounded to `radius`: inside a
	# box's corner this is the distance to a round edge
	d = np.stack(distances)
	return np.minimum(d.max(0), -radius) + np.sqrt((np.maximum(d + radius, 0) ** 2).sum(0))


def joined(a, b, radius):
	# The smaller of two distances, the crease between them filled to `radius`
	h = np.maximum(radius - np.abs(a - b), 0) / radius
	return np.minimum(a, b) - h * h * radius / 4


class Skin:
	# The body with its cowling. Each ring is the outline seen from a centre
	# inside it: `ring` finds the surface along rays at the angles asked for.
	STATIONS = 900
	TURNS = 720

	def __init__(self, shape=None):
		shape = shape or json.loads((HERE / "shape.json").read_text())
		self.body, self.cowling, self.end = Body(shape["body"]), shape["cowling"], shape["body"]["end"]
		w = np.linspace(self.body.along(self.body.start + 2), self.body.along(self.end), self.STATIONS)
		self.stations = np.where(w < 2 * self.body.bend, self.body.start + w * w / (4 * self.body.bend), self.body.start + w - self.body.bend)
		angle = np.linspace(-np.pi, np.pi, self.TURNS + 1)
		self.angles = angle
		table = []
		fine = np.linspace(-np.pi, np.pi, 4 * self.TURNS + 1)
		for x in self.stations:
			y, z = self.body.outline(np.full(len(fine), x), fine)
			z = z - self.centre(x)
			t = np.unwrap(np.arctan2(z, y))
			order = np.argsort(t)
			table.append(np.interp(angle, t[order], np.hypot(y, z)[order], period=2 * np.pi))
		self.table = np.array(table)
		# local swellings the smooth body is too stiff to follow, the same both sides
		for b in shape.get("bumps", ()):
			turn = np.degrees(np.arctan2(np.sin(angle), np.abs(np.cos(angle))))
			self.table += b["height"] * np.exp(-((self.stations - b["station"]) / b["along"]) ** 2)[:, None] * np.exp(-((turn - b["angle"]) / b["around"]) ** 2)
		self.slope = np.gradient(self.table, angle, axis=1) / self.table
		self.lean = np.gradient(self.table, self.stations, axis=0)

	def centre(self, station):
		return np.interp(station, [128, 500, 1000, 1700, 2400, 4800, 5600, 7500, 10700], [1127, 1180, 1300, 1420, 1500, 1500, 1530, 1575, 1700])

	def read(self, table, station, angle):
		i = np.clip(np.searchsorted(self.stations, station) - 1, 0, len(self.stations) - 2)
		f = np.clip((station - self.stations[i]) / (self.stations[i + 1] - self.stations[i]), 0, 1)
		t = (np.mod(angle + np.pi, 2 * np.pi)) / (2 * np.pi) * self.TURNS
		j = np.minimum(np.floor(t).astype(int), self.TURNS - 1)
		g = t - j
		return (1 - f) * ((1 - g) * table[i, j] + g * table[i, j + 1]) + f * ((1 - g) * table[i + 1, j] + g * table[i + 1, j + 1])

	def to_body(self, station, y, z):
		# The distance out of the body, near enough close to its skin
		z = z - self.centre(station)
		t, r = np.arctan2(z, y), np.hypot(y, z)
		flat = np.sqrt(1 + self.read(self.slope, station, t) ** 2 + self.read(self.lean, station, t) ** 2)
		return (r - self.read(self.table, station, t)) / flat

	def to_cowling(self, station, y, z):
		# The distance out of the cowling's box: a leaning front, a gently
		# crowned top, sides that draw in upward, a back that leans aft downward
		c = self.cowling
		lean = np.radians(c["front"]["lean"])
		front = -(station - c["front"]["station"]) * np.sin(lean) + (z - c["front"]["height"]) * np.cos(lean)
		top = z - np.interp(station, *np.transpose(c["top"])) + c["crown"] * (y / 300) ** 2
		half = np.interp(station, *np.transpose(c["half"])) - c["draft"] * (z - 2340)
		side = np.sqrt(y * y + 25) - half
		# its lean aft eases off below the last height measured (Z 2285)
		depth = c["back"]["reach"] * np.tanh(np.maximum(c["back"]["height"] - z, 0) / c["back"]["reach"])
		back = station - c["back"]["station"] - c["back"]["lean"] * depth ** 2 / 100
		walls = rounded([side, back], c["back"]["radius"])
		walls = rounded([walls, front], c["front"]["radius"])
		# it ends inside the body: carried on down, its sides would stand out below
		return np.maximum(rounded([walls, top], c["radius"]), c["floor"] - z)

	def distance(self, station, y, z):
		return joined(self.to_body(station, y, z), self.to_cowling(station, y, z), self.cowling["fillet"])

	def ring(self, station, angles, cowling=True):
		# The skin's points at each angle from the station's centre
		x = np.broadcast_to(np.asarray(station, float), np.shape(angles)).copy()
		middle, c, s = self.centre(x), np.cos(angles), np.sin(angles)
		near = self.read(self.table, x, angles)
		if cowling:
			low, high = near * 0.98, near + 900
			for _ in range(40):
				r = (low + high) / 2
				out = self.distance(x, r * c, middle + r * s) > 0
				high, low = np.where(out, r, high), np.where(out, low, r)
			near = (low + high) / 2
		return np.stack([x, near * c, middle + near * s], -1)
