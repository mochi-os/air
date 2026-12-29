# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A rotor's own frame, and the disc the eye makes of its blades turning fast.
# numpy only: the build (rotor.py) and the painter (paint.py) both use it.
import math

import numpy as np


def unit(v):
	v = np.asarray(v, float)
	return v / np.linalg.norm(v)


class Frame:
	# A rotor's frame: its hub, the way its shaft points, and where blade 1
	# rests. `place` takes (out, back, up) of a blade at a turn to the
	# aircraft's frame; turning is clockwise seen from the shaft's end
	def __init__(self, hub, axis, first, sense=1):
		self.hub, self.axis, self.sense = np.array(hub, float), unit(axis), sense
		first = np.asarray(first, float)
		self.first = unit(first - self.axis * (first @ self.axis))
		self.back = np.cross(self.axis, self.first)

	def directions(self, turn):
		c, s = math.cos(turn), math.sin(turn)
		out = self.first * c - self.back * s * self.sense
		return out, np.cross(self.axis, out) * self.sense, self.axis

	def place(self, piece, turn=0.0):
		out, back, up = self.directions(turn)
		vertices = [tuple(self.hub + out * v[0] + back * v[1] + up * v[2]) for v in piece[0]]
		if self.sense < 0:
			return vertices, [tuple(reversed(f)) for f in piece[1]], *piece[2:]
		return vertices, *piece[1:]

	def at(self, point, turn=0.0):
		out, back, up = self.directions(turn)
		return self.hub + out * point[0] + back * point[1] + up * point[2]


def disc(frame, count, profile, hinge=None):
	# What the eye makes of `count` blades turning fast: rings of points about the
	# hub, and at each how much of the circle the blades cover. `profile` is a
	# blade's [radius, chord, pitch in degrees, finish] by radius. Gives the
	# points, the way the disc bends for a tenth of a radian of coning past
	# `hinge`, the faces, and each point's cover and finish
	p = profile
	radii = np.array([v[0] for v in p], float)
	cover = np.array([count * v[1] * math.cos(math.radians(v[2])) / (2 * math.pi * v[0]) for v in p])
	turns = np.linspace(0, 2 * math.pi, 97)[:-1]
	ways = np.array([frame.directions(t)[0] for t in turns])
	points = (radii[:, None, None] * ways[None]).reshape(-1, 3)
	bent = np.repeat(np.maximum(radii - (hinge if hinge is not None else radii[-1]), 0) * 0.1, len(turns))[:, None] * frame.axis
	i, j = (v.ravel() for v in np.meshgrid(np.arange(len(radii) - 1), np.arange(len(turns)), indexing="ij"))
	n, k = len(turns), (j + 1) % len(turns)
	faces = np.concatenate([np.stack([i * n + j, (i + 1) * n + j, (i + 1) * n + k], 1), np.stack([i * n + j, (i + 1) * n + k, i * n + k], 1)])
	corner = points[faces]
	if (np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]) @ frame.axis).mean() < 0:
		faces = faces[:, ::-1]   # looking up the shaft
	return points, bent, faces, np.repeat(cover, n), np.repeat([v[3] for v in p], n)


def main_disc(l):
	# The main rotor's: its sleeves, then the blades' necks and their full chord
	lean = math.radians(l["tilt"])
	frame = Frame(l["hub"], (-math.sin(lean), 0, math.cos(lean)), (1, 0, 0))
	b = l["blade"]
	sleeve = np.array([(r, 2 * half) for r, _, half, _ in l["sleeve"]["flange"]]).T
	at = sorted({*sleeve[0], 720, 800, *b["step"], *np.linspace(1250, b["radius"] - 40, 12), b["radius"]})
	wide = lambda r: np.interp(r, sleeve[0], sleeve[1]) if r <= sleeve[0][-1] else np.interp(r, [sleeve[0][-1], b["step"][0], b["step"][1]], [2 * b["neck"]["half"][0], 2 * b["neck"]["half"][1], b["chord"]])
	return frame, disc(frame, 3, [(r, wide(r), np.interp(r, *b["twist"]), "rotor") for r in at], 205)


def tail_disc(l):
	# The tail rotor's: its grips, then the blades, and their yellow tips apart
	frame = Frame(l["hub"], (0, 1, 0), l["first"], sense=-1)
	p = np.array(l["planform"], float)
	near = [(l["grip"]["at"] - l["grip"]["size"][0] / 2, l["grip"]["size"][1], 0, "metal"), (p[0][0], l["grip"]["size"][1], 0, "metal")]
	wide = lambda r: np.interp(r, p[:, 0], p[:, 2] - p[:, 1])
	at = sorted({*np.linspace(p[0][0] + 2, p[-1][0], 14), *p[1:, 0], l["band"] - 1, l["band"]})
	return frame, disc(frame, 2, near + [(r, wide(r), np.interp(r, *l["twist"]), "yellow" if r >= l["band"] else "composite") for r in at])
