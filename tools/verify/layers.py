# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.

# A row any model's check can take: how much of its paint lies on its own.
import math

import numpy as np

import model as verify


def layers(glb, near=0.0002):
	# The area over which faces lie on others turned the same way, within
	# `near` metres of them: two such fight for depth, and each bakes the
	# other's shade black
	tris = verify.Model(str(glb)).triangles()
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	area = np.linalg.norm(normal, axis=1) / 2
	tris, normal, area = (a[area > 1e-9] for a in (tris, normal, area))
	normal = normal / (2 * area[:, None])
	low, high = tris.min(1), tris.max(1)
	order = np.argsort(low[:, 0])
	lying = 0.0
	for start in range(0, len(order), 400):
		some = order[start : start + 400]
		others = np.where((high[:, 0] + near >= low[some, 0].min()) & (low[:, 0] - near <= high[some, 0].max()))[0]
		alike = (some[:, None] < others[None]) & (normal[some] @ normal[others].T > 0.998)
		alike &= ((low[some][:, None] < high[others] + near) & (high[some][:, None] > low[others] - near)).all(2)
		one, two = np.where(alike)
		one, two = some[one], others[two]
		# both over the first one's plane, along its first edge, across it and off it
		along = tris[one, 1] - tris[one, 0]
		along /= np.maximum(np.linalg.norm(along, axis=1), 1e-12)[:, None]
		axes = np.stack([along, np.cross(normal[one], along), normal[one]], 1)
		first, second = (np.einsum("nij,nkj->nik", tris[which] - tris[one, :1], axes) for which in (one, two))
		apart = (second[..., 2].min(1) > near) | (second[..., 2].max(1) < -near)
		for corners in (first, second):   # or but for a sliver of a rounding's width, along some edge's normal
			for i in range(3):
				edge = corners[:, (i + 1) % 3, :2] - corners[:, i, :2]
				out = np.stack([edge[:, 1], -edge[:, 0]], 1) / np.maximum(np.linalg.norm(edge, axis=1), 1e-12)[:, None]
				a, b = np.einsum("nij,nj->ni", first[..., :2], out), np.einsum("nij,nj->ni", second[..., :2], out)
				apart |= np.minimum(a.max(1) - b.min(1), b.max(1) - a.min(1)) < 5e-5
		lying += sum(shared(a, b, near) for a, b in zip(first[~apart].tolist(), second[~apart].tolist()))
	return [{"fact": "layers", "what": "the faces lying on another, their area", "expected": 0, "measured": round(lying * 1e4, 3) if len(tris) else math.nan, "tolerance": 0.2, "unit": "cm2"}]


def shared(first, second, near):
	# The area of a triangle's own plane over which another lies within `near`
	# of it, the first wound anticlockwise: the second (each corner's place on
	# that plane and its height off it) cut along each of the first's edges
	# in turn, then where it stands too high and too low
	left = second
	sides = [lambda p, a=first[i], b=first[(i + 1) % 3]: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) for i in range(3)]
	for inside in (*sides, lambda p: near - p[2], lambda p: near + p[2]):
		kept = []
		for a, b in zip(left[-1:] + left[:-1], left):
			s, t = inside(a), inside(b)
			if (s > 0) != (t > 0):
				kept.append([u + (v - u) * s / (s - t) for u, v in zip(a, b)])
			if t > 0:
				kept.append(b)
		left = kept
	return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(left[-1:] + left[:-1], left))) / 2
