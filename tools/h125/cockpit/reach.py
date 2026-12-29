# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 reach.py [NAME,NAME ...]: can the pointer work every control? A click works one when the straight line from the eye
# to the middle of its grip meets nothing but itself and what a hand reaches round (build.AROUND), at one of six leans of the
# head at least: the engine's rule (cockpit.ts sight()), here before Blender builds anything, each part in the way by its name. numpy only.
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
from cockpit import build  # noqa: E402
from cockpit.place import EYE  # noqa: E402

LEANS = np.array([[0, 0, 0], [-120, 0, -20], [-50, -140, 0], [-50, 140, 0], [-140, -120, -60], [-140, 120, -60]], float)      # aft, starboard, up, millimetres
NEAR = 3.0      # how close to the grip a line has arrived, as cockpit.ts has it


def turned(axis, angle):
	x = np.asarray(axis, float) / np.linalg.norm(axis)
	k = np.array([[0, -x[2], x[1]], [x[2], 0, -x[0]], [-x[1], x[0], 0]])
	return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


def faces(m):
	# Every triangle, the joint it rides on and its part's name
	where, joints, names = [], [], []
	for node, part in m.parts.items():
		v = np.asarray(part.vertices, float)
		for face, island in zip(part.faces, part.islands):
			for k in range(1, len(face) - 1):
				where.append(v[[face[0], face[k], face[k + 1]]])
				joints.append(node)
				names.append(str(island))
	return np.array(where), np.array(joints), np.array(names)


class Sight:
	def __init__(self, m):
		self.where, self.joints, self.names = faces(m)
		self.clear = np.array([str(j).startswith(build.AROUND) for j in self.joints])
		self.middle = self.where.mean(1)
		self.reach = np.linalg.norm(self.where - self.middle[:, None], axis=2).max(1) + 0.01

	def meets(self, eye, target, own):
		# What stands between, and how far short of the target, millimetres
		way = target - eye
		far = np.linalg.norm(way)
		way = way / far
		c = self.middle - eye
		s = c @ way
		k = np.nonzero(((c * c).sum(1) - s * s < self.reach ** 2) & (s > -self.reach) & (s < far + self.reach) & ~self.clear & (self.joints != own))[0]
		a, b, d = self.where[k, 0], self.where[k, 1] - self.where[k, 0], self.where[k, 2] - self.where[k, 0]
		h = np.cross(way, d)
		e = (b * h).sum(1)
		e = np.where(np.abs(e) > 1e-9, e, np.inf)
		p = eye - a
		u = (p * h).sum(1) / e
		r = np.cross(p, b)
		v = r @ way / e
		t = (d * r).sum(1) / e
		hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < far - NEAR)
		out = {}
		for i, z in zip(k[hit], t[hit]):
			out[self.names[i]] = max(out.get(self.names[i], 0), round(float(far - z), 1))
		return out


def lost(m, only=()):
	# Each control no lean reaches, with what stands in the way of the lean that comes nearest
	sight, out = Sight(m), {}
	for name, (middle, _) in sorted(m.grips.items()):
		if only and name not in only or f"{name}_guard" in m.joints:
			continue
		j, own, at = m.joints[name], m.controls[name], np.asarray(middle, float)
		if j["motion"] == "rotate" and own.get("rest") is not None and name not in m.mounts:
			a, b = np.array(j["keys"], float).T
			at = j["at"] + turned(j["axis"], np.interp(own["rest"], a, b)) @ (at - j["at"])
		met = []
		for lean in LEANS:
			met.append(sight.meets(EYE + lean, at, name))
			if not met[-1]:
				break
		else:
			out[name] = min(met, key=lambda q: (len(q), sum(q.values())))
	return out


if __name__ == "__main__":
	found = lost(build.model(), set(sys.argv[1].split(",")) if len(sys.argv) > 1 else ())
	for name, met in found.items():
		print(f"{name}: {met}")
	print(len(found), "out of reach")
	sys.exit(bool(found))
