# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# What the jet hides from its targeting pod: its faces laid on a sphere of directions about the place the pod looks
# from, a degree to a cell. numpy only.
import numpy as np

STEP = 5     # degrees of bearing between the lines of the points file's table
GAP = 3      # degrees of clear sky between two hidden stretches too little to tell of
TILES = (1, 2, 4, 8, 16, 32, 64, 128, 256)     # how finely a face is laid out, by the angle it spans


def sphere(tris, eye):
	"""tris: (n, 3, 3), any length, forward, up and right; the cells [elevation + 90, bearing] some face covers."""
	t = np.asarray(tris, float) - eye
	near = np.linalg.norm(t, axis=2)
	edge = np.linalg.norm(np.roll(t, -1, axis=1) - t, axis=2).max(1)
	span = np.degrees(edge / np.maximum(near.min(1) - edge * 0.5, near.max() * 1e-3))
	grid = np.zeros((180, 360), bool)
	for finer, tile in zip((0, *TILES), TILES):
		pick = t[(span > finer * 0.6) & ((span <= tile * 0.6) | (tile == TILES[-1]))]
		if not len(pick):
			continue
		i, j = np.meshgrid(np.arange(tile + 1), np.arange(tile + 1))
		inside = i + j <= tile
		a, b = i[inside] / tile, j[inside] / tile
		weights = np.stack([1 - a - b, a, b])
		for some in np.array_split(pick, max(1, len(pick) * len(a) // 2000000)):
			q = np.einsum("nkc,kw->nwc", some, weights).reshape(-1, 3)
			up = np.degrees(np.arcsin(np.clip(q[:, 1] / np.linalg.norm(q, axis=1), -1, 1)))
			grid[np.clip((up + 90).astype(int), 0, 179), np.floor(np.degrees(np.arctan2(q[:, 2], q[:, 0]))).astype(int) % 360] = True
	return grid


def table(tris, eye):
	"""For each bearing off the nose, to the right in STEPs all the way round, the stretches of elevation hidden there: [[from, to], ...]."""
	grid, out = sphere(tris, eye), []
	for bearing in range(0, 360, STEP):
		most = grid[:, [(bearing + k) % 360 for k in range(-(STEP // 2), STEP // 2 + 1)]].sum(1) > STEP // 2
		spans = []
		for cell in np.flatnonzero(most):
			if spans and cell - 90 - spans[-1][1] <= GAP:
				spans[-1][1] = int(cell) - 89
			else:
				spans.append([int(cell) - 90, int(cell) - 89])
		out.append([s for s in spans if s[1] - s[0] > 1])
	return out
