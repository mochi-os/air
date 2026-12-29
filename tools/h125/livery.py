# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The H125's colours (layout.json livery), the SR22's scheme laid along this
# aircraft's own lines: red above one split line, white below it, a dark band
# hanging under the split and a thinner line under that. And the clear faces
# over the boom's sides that the engine letters with the player's registration
# (web/src/game/lettering.ts).
import numpy as np


def monotone(knots):
	# A curve through [station, value] knots that never overshoots them
	# (Fritsch and Carlson), level past its ends: gives its value and slope
	x, y = np.array(knots, float).T
	h = np.diff(x)
	d = np.diff(y) / h
	m = np.zeros(len(x))
	for k in range(1, len(x) - 1):
		if d[k - 1] * d[k] > 0:
			a, b = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
			m[k] = (a + b) / (a / d[k - 1] + b / d[k])

	def at(where):
		w = np.clip(where, x[0], x[-1])
		k = np.clip(np.searchsorted(x, w, "right") - 1, 0, len(h) - 1)
		t = (w - x[k]) / h[k]
		value = y[k] * (1 + 2 * t) * (1 - t) ** 2 + h[k] * m[k] * t * (1 - t) ** 2 + y[k + 1] * t * t * (3 - 2 * t) + h[k] * m[k + 1] * t * t * (t - 1)
		slope = 6 * t * (1 - t) * d[k] + m[k] * (1 - t) * (1 - 3 * t) + m[k + 1] * t * (3 * t - 2)
		return value, np.where(w == where, slope, 0)
	return at


class Livery:
	def __init__(self, l):
		self.split, self.band, self.under, self.gap = monotone(l["split"]), monotone(l["band"]), monotone(l["under"]), l["gap"]

	def shares(self, station, height, across, up, texel):
		# How much of each texel is red, and how much dark. `across` and `up`:
		# its normal's parts along the stations and the heights; `texel` in mm
		split, slope = self.split(station)
		# a millimetre down the skin crosses less than one down the side view
		# where the skin lies flat, so an edge is as sharp on the roof as abeam
		length = np.sqrt(1 + slope**2)
		steep = np.sqrt(np.clip(1 - ((up - slope * across) / length) ** 2, 0.02, 1)) * length
		below = (split - height) / steep
		band, under = self.band(station)[0], self.under(station)[0]
		cover = lambda distance: np.clip(0.5 - distance / np.maximum(texel, 1e-3), 0, 1)
		red, low = cover(below), self.gap + band
		# what lies above each line's foot less what lies above its head, so
		# the two and the white add up to the texel, and no white shows between
		dark = cover(below - band) - red + cover(below - low - under) - cover(below - low)
		return red.astype(np.float32), dark.astype(np.float32)


def registration(model, l):
	# The clear faces: a copy of the boom's skin on each side, a little off it,
	# cut to a level patch. Their texture's places are in capitals' heights
	# from the lettering's middle, the first along the line as it is read (aft
	# to port, forward to starboard), the second up. Metres, the engine's axes
	(station, height), tall = l["at"], l["height"]
	bounds = np.array([station - l["long"] * tall / 2, station + l["long"] * tall / 2, height - l["high"] * tall / 2, height + l["high"] * tall / 2])
	places, normals = [], []
	for i, _, corners, turned, _ in model.pieces:
		if model.document["nodes"][i]["name"] == "airframe":
			places.append((corners + model.place[i]).reshape(-1, 3, 3).astype(float))
			normals.append(turned.reshape(-1, 3, 3).astype(float))
	places, normals = np.concatenate(places), np.concatenate(normals)
	across, up = 3320 - places[:, :, 0] * 1000, 1500 + places[:, :, 1] * 1000
	out = []
	for side in (-1, 1):
		facing = (normals[:, :, 2].mean(1) * side > 0.1) & (places[:, :, 2].mean(1) * side > 0)
		near = (across.max(1) > bounds[0]) & (across.min(1) < bounds[1]) & (up.max(1) > bounds[2]) & (up.min(1) < bounds[3])
		for t in np.flatnonzero(facing & near):
			ring = [np.r_[across[t, k], up[t, k], places[t, k], normals[t, k]] for k in range(3)]
			for axis, sign, edge in ((0, 1, bounds[0]), (0, -1, bounds[1]), (1, 1, bounds[2]), (1, -1, bounds[3])):
				cut = []
				for a, b in zip(ring, ring[1:] + ring[:1]):
					p, q = sign * (a[axis] - edge), sign * (b[axis] - edge)
					if p >= 0:
						cut.append(a)
					if p * q < 0:
						cut.append(a + (b - a) * p / (p - q))
				ring = cut
			for k in range(1, len(ring) - 1):
				for c in (ring[0], ring[k], ring[k + 1]):
					n = c[5:8] / np.linalg.norm(c[5:8])
					out.append(np.r_[c[2:5] + n * l["off"] / 1000, n, -side * (c[0] - station) / tall, (c[1] - height) / tall])
	if not out:
		raise ValueError("no skin under the registration")
	out = np.array(out, np.float32)
	return out[:, :3].copy(), out[:, 3:6].copy(), out[:, 6:].copy()
