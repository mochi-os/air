# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Draws a store without Blender, from any side or through a photo's solved camera, a drive at any share of its travel.
# For judging places and forms; numpy and Pillow only.
import numpy as np

import finishes
import forms  # noqa: F401  the cockpit's kit's path
from cockpit import look


def turn(axis, angle):
	x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
	return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


def posed(m, drives):
	# Each part's vertices with every joint it rides on at its drive's value; a part hidden there is left out
	out = {}
	for node, part in m.parts.items():
		v, name, shown = np.asarray(part.vertices, float), node, True
		while name in m.joints:
			joint = m.joints[name]
			if joint.get("drive"):
				keys = np.array(joint["keys"], float)
				at = np.interp(drives.get(joint["drive"], 0.0), keys[:, 0], keys[:, 1])
				if joint["motion"] == "show":
					shown = shown and at >= 0.5
				elif joint["motion"] == "scale":
					v = joint["at"] + (v - joint["at"]) * at
				elif joint["motion"] == "slide":      # its keys are metres
					v = v + joint["axis"] * at / forms.INCH
				else:
					v = joint["at"] + (v - joint["at"]) @ turn(joint["axis"], at).T
			name = joint["parent"]
		if shown:
			out[node] = v
	return out


def triangles(m, drives={}):
	where, paint = [], []
	for node, v in posed(m, drives).items():
		part = m.parts[node]
		for face, finish in zip(part.faces, part.finishes):
			for k in range(1, len(face) - 1):
				where.append(v[[face[0], face[k], face[k + 1]]])
				paint.append(finishes.seen(finish))
	return np.array(where), np.array(paint, float)


def from_side(azimuth, elevation, distance, middle, size, wide=30.0):
	# A camera round a place: azimuth 0 looks at the store's port side, 90 from ahead, 180 at its starboard side, 270 from astern
	a, e = np.radians([azimuth, elevation])
	out = np.array([-np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
	eye = np.asarray(middle, float) + out * distance
	right = np.cross(-out, [0, 0, 1.0])
	right = right / np.linalg.norm(right) if np.linalg.norm(right) > 1e-6 else np.array([1.0, 0, 0])
	return camera(eye, right, np.cross(right, -out), size[0] / 2 / np.tan(np.radians(wide) / 2), size), eye


def camera(eye, right, up, focal, size, middle=None):
	ahead, middle = np.cross(up, right), middle or (size[0] / 2, size[1] / 2)

	def see(q):
		d = q - eye
		z = d @ ahead
		k = np.maximum(z, 1e-6)
		return np.stack([middle[0] + focal * (d @ right) / k, middle[1] - focal * (d @ up) / k], -1), z
	return see


def picture(m, see, eye, size, drives={}, sun=(-0.3, -0.5, 1.0), back=(150, 172, 200)):
	where, paint = triangles(m, drives)
	return look.draw(where * 25.4, paint, lambda q: (lambda p: (p[0], p[1] * 25.4))(see(q / 25.4)), size, sun, np.asarray(eye) * 25.4, back)
