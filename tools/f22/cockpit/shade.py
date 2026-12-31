# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The baked shade made fit to be seen in the dark. A footwell's wall sees a hundredth of the sky, which 48 lines a
# texel meet once or not at all, and a sheet's 255 steps hold in two or three: the game, which opens the shade up and
# takes the cockpit at some thirty times its light, showed the one as speckle and would show the other as bands. calm()
# takes each texel's shade over as many of its face's others as its depth asks, and split() gives the colour what the
# surface sheet's steps cannot hold. Needs no Blender.
import numpy as np

NOISE = 0.08     # the scatter left, as a share of the shade
STEP = 0.2     # of the difference between neighbours, passed a turn
TURNS = (1, 3, 8, 20, 50, 120)     # after which a texel may stop
TURNED = 0.8     # the cosine between two neighbours' faces under which no shade passes
LEAST = 6 / 255     # the surface sheet's darkest
EASED = 0.7     # the power the game takes the shade to by day (web/src/game/adaptation.ts SHADE)
DEEP = (0.08, 0.2)     # shades over which the colour stops making up for the steps


def halved(covered, *layers):
	# The layers at half their texels, each from a covered one of its four, and which have one
	size = covered.shape[0] // 2
	have, out = np.zeros((size, size), bool), [np.zeros((size, size) + a.shape[2:], a.dtype) for a in layers]
	for i, j in ((0, 0), (1, 1), (0, 1), (1, 0)):
		take = covered[i::2, j::2] & ~have
		for a, b in zip(out, layers):
			a[take] = b[i::2, j::2][take]
		have |= take
	return have, out


def links(shade, covered, where, island, facing, samples):
	# Whether shade passes between each texel and the next, along the rows and up the columns: on one island, on faces
	# that look the same way and lie together, and not where the shade steps by more than the bake's own scatter
	total, count = np.zeros_like(shade), np.zeros_like(shade)
	held = np.pad(np.where(covered, shade, 0), 1)
	have = np.pad(covered, 1).astype(np.float32)
	n = shade.shape[0]
	for i in range(3):
		for j in range(3):
			total += held[i:i + n, j:j + n]
			count += have[i:i + n, j:j + n]
	mean = total / np.maximum(count, 1)
	out = []
	for axis in (1, 0):
		a, b = (slice(None), slice(None, -1)), (slice(None), slice(1, None))
		if axis == 0:
			a, b = a[::-1], b[::-1]
		apart = np.linalg.norm(where[a] - where[b], axis=-1)
		joined = covered[a] & covered[b] & (island[a] == island[b])
		usual = np.median(apart[joined]) if joined.any() else 0
		alike = (facing[a].astype(np.float32) * facing[b]).sum(-1) > TURNED * 127 * 127
		middle = (mean[a] + mean[b]) / 2
		scatter = np.sqrt(np.maximum(middle * (1 - middle), 0.002) / samples / 3)     # the two means share six texels of nine
		out.append(joined & alike & (apart < 4 * usual) & (np.abs(mean[a] - mean[b]) < 4 * scatter))
	return out


def calm(shade, covered, where, island, facing, samples=48):
	# The shade with its scatter brought down to NOISE of itself, each texel's over as wide a patch as its own depth
	# asks: some ten texels across in the darkest corners, one or none in the open
	along, up = (k.astype(np.float32) for k in links(shade, covered, where, island, facing, samples))
	now, out, most, done = shade.astype(np.float32).copy(), shade.astype(np.float32).copy(), 1.0, 0
	for turns in TURNS:
		for _ in range(turns - done):
			row, column = STEP * along * (now[:, 1:] - now[:, :-1]), STEP * up * (now[1:] - now[:-1])
			now[:, :-1] += row
			now[:, 1:] -= row
			now[:-1] += column
			now[1:] -= column
		done, over = turns, 1 + 8 * np.pi * STEP * turns     # how many texels' worth of lines each now holds
		deep = np.clip(now, 0.002, 0.999)
		asked = (1 - deep) / (samples * deep * NOISE ** 2)
		share = np.clip(np.log(asked / most) / np.log(over / most), 0, 1)
		out += (now - out) * share
		most = over
	return np.where(covered, out, shade)


def filled(shade, covered, steps=3):
	# The uncovered texels beside an island given its edge's shade, since a finer sheet reads between the two
	shade, have = shade.copy(), covered.copy()
	for _ in range(steps):
		before, had = shade.copy(), have.copy()
		for to, of in (((slice(1, None), slice(None)), (slice(None, -1), slice(None))), ((slice(None, -1), slice(None)), (slice(1, None), slice(None))), ((slice(None), slice(1, None)), (slice(None), slice(None, -1))), ((slice(None), slice(None, -1)), (slice(None), slice(1, None)))):
			take = ~have[to] & had[of]
			shade[to][take] = before[of][take]
			have[to][take] = True
	return shade


def split(shade, rows, columns, size):
	# What the surface sheet, at half the texels, holds of each texel's shade, in 255ths, and what its colour is to be
	# multiplied by so that under the sky the two together are as dark as the shade asks
	lifted, place, half = np.sqrt(shade ** 2 + LEAST ** 2), (rows // 2) * (size // 2) + columns // 2, (size // 2) ** 2
	count = np.maximum(np.bincount(place, minlength=half), 1)
	held = np.round(np.minimum(np.bincount(place, lifted, minlength=half) / count, 1) * 255)[place]
	rest = (np.maximum(shade, 0.0005) * 255 / np.maximum(held, 1)) ** EASED
	open_ = np.clip((shade - DEEP[0]) / (DEEP[1] - DEEP[0]), 0, 1)
	return held.astype(np.uint8), (rest + (1 - rest) * open_ * open_ * (3 - 2 * open_)).astype(np.float32)
