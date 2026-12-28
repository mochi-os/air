# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How the outer wings bend under load, in exterior.py's frame (FS, BL, WL, inches): a rise growing with the square of the
# span outboard of the crank, straight in the load. No source gives it. Guessed for a thick straight wing (16% deep at its
# root) of nearly twice the F-16's span: 9 in at the tip at its 7.33 g. The middle wing and the gear pods stand still, and what
# hangs on the outer wing rides it as one stiff piece each. numpy only.
import numpy as np

import surfaces

ROOT, TIP = surfaces.Wing().crank, 345.0
LOADS = (-3.0, 7.33)
RISE = 9.0 / LOADS[1]     # at the tip, for each g


def bent(points, load=1.0):
	# Places on the wing, moved as it bends
	p = np.array(points, float)
	t = np.clip((np.abs(p[..., 1]) - ROOT) / (TIP - ROOT), 0, None)
	p[..., 2] += RISE * load * t * t
	return p


def riding(points, origin):
	# The turn about an axis at `origin`, and the slide, that best carry a stiff piece along with the
	# wing at 1 g: (axis, angle, direction, distance, the most any point is left behind)
	a, b, o = np.asarray(points, float), bent(points), np.asarray(origin, float)
	u, _, v = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
	turn = v.T @ np.diag([1, 1, np.sign(np.linalg.det(v.T @ u.T))]) @ u.T
	twist = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]]) / 2     # the axis by the turn's sine, which a small turn keeps
	angle = float(np.arcsin(np.clip(np.linalg.norm(twist), 0, 1)))
	axis = twist / np.linalg.norm(twist)
	move = b.mean(0) + turn @ (o - a.mean(0)) - o
	left = float(np.linalg.norm(a @ turn.T + (b.mean(0) - turn @ a.mean(0)) - b, axis=1).max())
	return axis, angle, move / np.linalg.norm(move), float(np.linalg.norm(move)), left


def carried(name, vertices, joints):
	# The vertices of everything below a joint
	below = {name}
	for n in joints:     # a joint's parent is always named before it
		if joints[n]["parent"] in below:
			below.add(n)
	return np.concatenate([vertices[n] for n in below if n in vertices and len(vertices[n])])


def fill(vertices, joints):
	# The rested model's `bend` joints given their axis, direction and keys [load, turn, slide]
	worst = {}
	for name, joint in joints.items():
		if joint.get("motion") == "bend":
			axis, angle, direction, distance, left = riding(carried(name, vertices, joints), joint["at"])
			joint |= {"axis": axis, "direction": direction, "drive": "load", "keys": [[v, v * angle, v * distance] for v in LOADS]}
			worst[name] = left * LOADS[1]
	return worst
