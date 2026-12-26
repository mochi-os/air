# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A baked ambient occlusion made ready for its sheet: the black line round each
# fitting's foot taken out, and the bake's grain. Plain numpy. `shade`, `part`
# (0 where no face reaches) and `where` (each texel's place, metres) are a sheet's
# rows and columns; `texel` is the sheet's usual texel, metres.
import numpy as np


def cleaned(shade, where, part, texel, rays):
	return settled(unburied(shade, where, part, texel), where, part, texel, rays)


def unburied(shade, where, part, texel, black=0.04):
	# The occlusion without the black line round each fitting's foot: the skin
	# under one bakes black, and the texel its edge crosses half black, which
	# a face beside the foot reads. The outermost three of them take the shade
	# of the open skin next to them, on the same part and within three texels
	# of it (`texel` and `where` in metres); deeper ones no eye sees
	shade = shade.copy()

	ways = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))
	move = lambda a, way: np.roll(a, way, (0, 1))
	near = [(part > 0) & (move(part, way) == part) & (np.abs(move(where, way) - where).max(-1) < 3 * texel) for way in ways]   # its neighbour that way lies next to it on its part
	under = (part > 0) & (shade < black)
	left = under.copy()
	for way, by in zip(ways, near):
		left |= by & move(under, way)
	for _ in range(3):
		total, count = np.zeros(shade.shape), np.zeros(shade.shape, int)
		for way, by in zip(ways, near):
			good = left & by & ~move(left, way)
			total[good] += move(shade, way)[good]
			count += good
		found = count > 0
		shade[found] = total[found] / count[found]
		left &= ~found
	return shade


def settled(shade, where, part, texel, rays):
	# The occlusion without the bake's grain, which shows in the shade: each
	# texel takes the mean of those within two of it on its own part, the less
	# the further one's value lies from its own beside what so few rays can tell
	# apart, so that a shadow's edge stays
	dim = shade < 0.995
	for axis in (0, 1):
		dim = np.logical_or.reduce([np.roll(dim, step, axis) for step in range(-2, 3)])
	here = np.flatnonzero((part > 0) & dim)   # the open sky's own middle has no grain
	out, places, parts = shade.astype(np.float64).ravel(), where.reshape(-1, 3), part.ravel()
	steps = []
	for down in range(-2, 3):
		for across in range(-2, 3):
			if down or across:
				step = down * shade.shape[1] + across
				there = (here + step) % out.size
				steps.append((step, (parts[there] == parts[here]) & (np.abs(places[there] - places[here]).max(-1) < 3 * texel), (down**2 + across**2) / 4.5))
	for spread in (2.5, 1.5):
		mine = out[here]
		share = np.clip(mine, 0.03, 0.97)
		limit = 2 * spread**2 * share * (1 - share) / rays
		total, weight = mine.copy(), np.ones(len(here))
		for step, near, far in steps:
			there = (here + step) % out.size
			w = np.exp(-((out[there] - mine) ** 2) / limit - far) * near
			total += w * out[there]
			weight += w
		out[here] = total / weight
	return out.reshape(shade.shape)
