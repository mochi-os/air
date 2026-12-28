# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which triangles a head in a seat sees, and which keep the light off those (unseen.py runs it).
#
# usage: blender -b --factory-startup --python-use-system-env --python-exit-code 1 -P unseen_seat.py -- IN.npz OUT.npy
import sys

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

source, target = sys.argv[sys.argv.index("--") + 1 :][:2]
given = np.load(source)
solid, asked, eyes = given["solid"], given["asked"], given["eyes"]
tree = BVHTree.FromPolygons(solid.reshape(-1, 3).tolist(), np.arange(len(solid) * 3).reshape(-1, 3).tolist(), all_triangles=True)
normal = np.cross(asked[:, 1] - asked[:, 0], asked[:, 2] - asked[:, 0])
normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-15)[:, None]
weights = np.array([[1, 1, 1], [8, 1, 1], [1, 8, 1], [1, 1, 8]], float)
weights /= weights.sum(1)[:, None]
points = np.einsum("wi,tik->twk", weights, asked) + normal[:, None] * 2e-4
out = np.zeros(len(asked), bool)
for eye in eyes:
	facing = np.flatnonzero(~out & (((eye - asked[:, 0]) * normal).sum(1) > 0))
	for i in facing.tolist():
		for p in points[i]:
			way = eye - p
			far = float(np.linalg.norm(way))
			if tree.ray_cast(Vector(p), Vector(way / far), far)[0] is None:
				out[i] = True
				break

# The light: a line from a face that shows to the open air has to stop where it stopped with every face there, whichever side of
# them it meets, so a face that alone stands in its way is kept too.
if "beside" in given:
	assert solid.shape == asked.shape, "the faces asked about are the ones in the way"
	random = np.random.default_rng(22)
	lit, count = np.concatenate([given["beside"], asked[out]]), int(given["count"])
	side = np.cross(lit[:, 1] - lit[:, 0], lit[:, 2] - lit[:, 0])
	size = np.linalg.norm(side, axis=1)
	side /= np.maximum(size, 1e-15)[:, None]
	for turn in range(12):
		kept = np.flatnonzero(out)
		rest = BVHTree.FromPolygons(asked[kept].reshape(-1, 3).tolist(), np.arange(len(kept) * 3).reshape(-1, 3).tolist(), all_triangles=True)
		own = random.choice(len(lit), count, p=size / size.sum())
		a, b = random.random((2, count))
		a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
		at = lit[own, 0] + a[:, None] * (lit[own, 1] - lit[own, 0]) + b[:, None] * (lit[own, 2] - lit[own, 0]) + side[own] * 2e-4
		way = random.normal(size=(count, 3))
		way = way / np.linalg.norm(way, axis=1)[:, None] + side[own]   # as much of it as the face takes from each direction
		way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
		new = 0
		for p, w in zip(at.tolist(), way.tolist()):
			p, w = Vector(p), Vector(w)
			if rest.ray_cast(p, w)[0] is None:
				i = tree.ray_cast(p, w)[2]
				if i is not None and not out[i]:
					out[i] = True
					new += 1
		print(f"unseen: {new} more keep the light out", flush=True)
		if new < 3 and turn > 2:
			break
np.save(target, out)
