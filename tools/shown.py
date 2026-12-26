# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which triangles of a model show to the open air: those some line of sight reaches past the rest of it. A build leaves out what never
# does, however the model can stand: it asks once for each pose, of what has not shown yet.
#
# numpy; Blender traces it (occlude.py).
import math
from types import SimpleNamespace

import numpy as np

import fewer
import sheets

FAR, SAMPLES = 60.0, 96   # metres looked past, and lines a texel: more than 255 of them would round one that shows to none
CELLS = ((0.012, 3), (0.05, 4), (0.2, 7), (9.0, 14))   # texels across for a face whose longest side is under so many metres


def cells(places):
	"""Each triangle's own patch of one square sheet, and the sheet's size."""
	length = np.linalg.norm(places - np.roll(places, 1, 1), axis=2).max(1)
	across = np.full(len(places), CELLS[-1][1])
	for most, count in CELLS[::-1]:
		across[length < most] = count
	size = 64 * math.ceil(1.05 * math.sqrt((across**2).sum()) / 64)
	uv, x, y, row = np.zeros((len(places), 3, 2)), 0, 0, 0
	for n in sorted(set(across.tolist()), reverse=True):   # in rows, the largest first
		mine = np.flatnonzero(across == n)
		a, b = size // n, 0
		first = math.ceil(y / 1)
		k = np.arange(len(mine))
		at = np.stack([k % a * n, first + k // a * n], 1)
		y = first + (len(mine) + a - 1) // a * n
		uv[mine] = at[:, None] + np.array([[0.02, 0.02], [n * 1.7, 0.02], [0.02, n * 1.7]]).clip(0, n - 0.02)   # over most of the patch, inside it
	if y > size:
		size = 64 * math.ceil(y / 64)
	return uv / size, across, size


def looked(places, asked, solid, folder=None, far=FAR, samples=SAMPLES):
	"""Which of the triangles asked about see the open air past those that are solid."""
	use = np.flatnonzero(solid | asked)
	p = fewer.apart(places[use])
	normal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-15)[:, None]
	mine = asked[use]
	uv = np.zeros((len(use), 3, 2))
	uv[mine], across, size = cells(p[mine])
	small = SimpleNamespace(places=p, normals=np.repeat(normal[:, None], 3, 1), uv=uv, wears=np.where(mine, "look", "").tolist())
	light = sheets.occlusion(small, {"look": (size, size)}, np.zeros(len(use), bool), far, samples, folder)[1]()["look"]
	# a patch's brightest texel
	at = np.floor(uv[mine][:, 0] * size + 0.001).astype(int)
	best = np.zeros(len(at), np.uint8)
	for n in set(across.tolist()):
		some = np.flatnonzero(across == n)
		for i in range(n):
			for j in range(n):
				best[some] = np.maximum(best[some], light[np.minimum(at[some, 1] + j, size - 1), np.minimum(at[some, 0] + i, size - 1)])
	out = np.zeros(len(places), bool)
	out[use[mine]] = best > 0
	return out


def ringed(places, seen):
	"""The faces seen, and those that meet one and face much as it does: what the lines stepped over at the rim of an opening."""
	_, corner = np.unique(np.round(places.reshape(-1, 3) * 1e5).astype(np.int64), axis=0, return_inverse=True)
	corner, own = corner.reshape(-1), np.repeat(np.arange(len(seen)), 3)
	way = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])
	way /= np.maximum(np.linalg.norm(way, axis=1), 1e-15)[:, None]
	mine, other = np.flatnonzero(seen[own]), np.flatnonzero(~seen[own])
	mine = mine[np.argsort(corner[mine], kind="stable")]
	first, last = (np.searchsorted(corner[mine], corner[other], side) for side in ("left", "right"))
	out = seen.copy()
	for k in range(int((last - first).max(initial=0))):   # each of the seen faces at a corner in turn
		some = first + k < last
		i, j = own[other[some]], own[mine[first[some] + k]]
		out[i[(way[i] * way[j]).sum(1) > 0.5]] = True
	return out
