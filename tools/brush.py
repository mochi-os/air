# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What a painter in numpy draws with: noise fixed to its place, flat shapes as distances, seven-stroke figures, and the share of a texel a shape
# covers. Used by the Fujian's paint; first written for the Type 055 (type055/paint.py).
import math

import numpy as np

def mixed(a, b, c, seed):
	# A number in 0..1 for each whole-numbered place, the same every run
	h = (a.astype(np.int64) * 73856093 ^ b.astype(np.int64) * 19349663 ^ c.astype(np.int64) * 83492791 ^ seed * 2654435761).astype(np.uint64)
	h = (h ^ (h >> np.uint64(15))) * np.uint64(0x2545F4914F6CDD1D)
	h = (h ^ (h >> np.uint64(27))) * np.uint64(0x9E3779B97F4A7C15)
	return ((h >> np.uint64(40)).astype(np.float32)) / np.float32(1 << 24)


def noise(p, step, seed):
	# Smooth noise, -1..1, changing over `step` metres (one number, or one an axis)
	q = p / np.asarray(step, np.float32)
	whole = np.floor(q)
	part = (q - whole).astype(np.float32)
	part = part * part * (3 - 2 * part)
	whole = whole.astype(np.int64)
	total = np.zeros(len(p), np.float32)
	for i in (0, 1):
		for j in (0, 1):
			for k in (0, 1):
				weight = (part[:, 0] if i else 1 - part[:, 0]) * (part[:, 1] if j else 1 - part[:, 1]) * (part[:, 2] if k else 1 - part[:, 2])
				total += weight * mixed(whole[:, 0] + i, whole[:, 1] + j, whole[:, 2] + k, seed)
	return total * 2 - 1


def eased(x, low, high):
	t = np.clip((x - low) / (high - low), 0, 1)
	return t * t * (3 - 2 * t)


def rectangle(x, y, x0, x1, y0, y1):
	return np.maximum(np.maximum(min(x0, x1) - x, x - max(x0, x1)), np.maximum(min(y0, y1) - y, y - max(y0, y1)))


def ring(x, y, cx, cy, outer, inner):
	r = np.hypot(x - cx, y - cy)
	return np.maximum(r - outer, inner - r)


def stroke(x, y, a, b, width):
	a, b = np.asarray(a, float), np.asarray(b, float)
	way = b - a
	t = np.clip(((x - a[0]) * way[0] + (y - a[1]) * way[1]) / max(float(way @ way), 1e-12), 0, 1)
	return np.hypot(x - a[0] - t * way[0], y - a[1] - t * way[1]) - width / 2


def polygon(x, y, corners):
	corners = np.asarray(corners, float)
	near, inside = np.full(len(x), np.inf), np.zeros(len(x), bool)
	for a, b in zip(corners, np.roll(corners, -1, 0)):
		near = np.minimum(near, stroke(x, y, a, b, 0))
		over = (a[1] > y) != (b[1] > y)
		with np.errstate(divide="ignore", invalid="ignore"):
			inside ^= over & (x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0])
	return np.where(inside, -near, near)


def union(*shapes):
	out = shapes[0]
	for s in shapes[1:]:
		out = np.minimum(out, s)
	return out


# The figures by strokes, in a cell one wide and one high, up from the foot
_BOX = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgecd", "7": "abc", "8": "abcdefg", "9": "abfgcd"}
_BARS = {"a": ((0, 1), (1, 1)), "b": ((1, 1), (1, 0.5)), "c": ((1, 0.5), (1, 0)), "d": ((0, 0), (1, 0)), "e": ((0, 0.5), (0, 0)), "f": ((0, 1), (0, 0.5)), "g": ((0, 0.5), (1, 0.5))}


def figure(x, y, digit, left, foot, wide, high, width):
	half = width / 2
	at = lambda p: (left + half + p[0] * (wide - width), foot + half + p[1] * (high - width))
	return union(*(stroke(x, y, at(_BARS[k][0]), at(_BARS[k][1]), width) for k in _BOX[digit]))


def covered_at(distance, texel):
	return np.clip(0.5 - distance / texel, 0, 1).astype(np.float32)


def over(colour, tone, amount):
	return colour + (tone - colour) * amount[:, None]


def encoded(v):
	# Linear light as sRGB, 0..1
	v = np.clip(v, 0, 1)
	return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(np.maximum(v, 1e-9), 1 / 2.4) - 0.055)


class Canvas:
	# A flat sheet painted from above in metres: `box` is what it covers, ((x0, x1), (z0, z1)), `size` its texels across and down
	def __init__(self, box, size, base):
		(self.x0, x1), (self.z0, z1) = box
		self.size, self.across, self.down = size, size[0] / (x1 - self.x0), size[1] / (z1 - self.z0)
		self.colour = np.empty((size[1], size[0], 3), np.float32)
		self.colour[:] = base

	def window(self, box):
		# The rows and columns that hold `box` and a texel round it, and each one's place
		(x0, x1), (z0, z1) = box
		i0, i1 = max(0, int((x0 - self.x0) * self.across) - 2), min(self.size[0], int((x1 - self.x0) * self.across) + 3)
		j0, j1 = max(0, int((z0 - self.z0) * self.down) - 2), min(self.size[1], int((z1 - self.z0) * self.down) + 3)
		if i0 >= i1 or j0 >= j1:
			return None
		x, z = np.meshgrid((np.arange(i0, i1) + 0.5) / self.across + self.x0, (np.arange(j0, j1) + 0.5) / self.down + self.z0)
		return slice(j0, j1), slice(i0, i1), x, z

	def paint(self, box, shape, tone, amount=1.0):
		# Lays a colour where shape(x, z), its distance out from an edge in metres, is negative; amount a share or a function of the place
		found = self.window(box)
		if found is None:
			return
		rows, columns, x, z = found
		cover = covered_at(shape(x.ravel(), z.ravel()), 1 / min(self.across, self.down)).reshape(x.shape)
		cover = cover * (amount(x, z) if callable(amount) else amount)
		here = self.colour[rows, columns]
		here += (np.asarray(tone, np.float32) - here) * cover[..., None]

	def line(self, a, b, width, tone, amount=1.0, ends=0.0):
		# A straight painted line with square ends, carried on past them by `ends`
		a, b = np.asarray(a, float), np.asarray(b, float)
		long = float(np.hypot(*(b - a)))
		if long < 1e-6:
			return
		way = (b - a) / long
		reach = width / 2 + abs(ends)
		box = ((min(a[0], b[0]) - reach, max(a[0], b[0]) + reach), (min(a[1], b[1]) - reach, max(a[1], b[1]) + reach))

		def shape(x, z):
			along, off = (x - a[0]) * way[0] + (z - a[1]) * way[1], (z - a[1]) * way[0] - (x - a[0]) * way[1]
			return np.maximum(np.abs(off) - width / 2, np.maximum(-ends - along, along - long - ends))
		self.paint(box, shape, tone, amount)

	def dashes(self, a, b, width, tone, period, start, on, amount=1.0):
		# Dashes `on` long every `period` from `start` along the line from a to b
		a, b = np.asarray(a, float), np.asarray(b, float)
		long = float(np.hypot(*(b - a)))
		way = (b - a) / max(long, 1e-9)
		first = start - math.ceil(start / period) * period
		for k in range(int(long / period) + 3):
			s, e = max(0.0, first + k * period), min(long, first + k * period + on)
			if e - s > 0.02:
				self.line(a + way * s, a + way * e, width, tone, amount)
