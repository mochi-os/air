# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 reach.py [NAME,NAME ...]: can the pointer work every control? A click works one when the straight line from the eye
# to the middle of its grip meets nothing but itself and what a hand reaches round (build.AROUND), at one of six leans of the
# head at least: the game's own test's rule, here before Blender builds anything, each part in the way by its name. numpy only.
# Does anything come through the glare shield? And can every screen, dial and lamp be read? One lean of the head has to see nearly all of it, and the eye at rest most of
# each one that stands ahead of it, as the photos taken from the seat do.
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
from cockpit import build  # noqa: E402
from cockpit import front  # noqa: E402
from cockpit import panels  # noqa: E402
from cockpit import shell  # noqa: E402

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

	def about(self, eye, places):
		# The triangles that could stand between an eye and any of a few places close together
		middle = places.mean(0)
		way, wide = middle - eye, np.linalg.norm(places - middle, axis=1).max()
		way = way / np.linalg.norm(way)
		c = self.middle - eye
		return np.nonzero(np.linalg.norm(c - (c @ way)[:, None] * way, axis=1) < self.reach + wide + 1)[0]

	def meets(self, eye, target, own, among=None):
		# What stands between, and how far short of the target, millimetres
		if among is not None:
			whole = self.where, self.joints, self.names, self.clear, self.middle, self.reach
			self.where, self.joints, self.names, self.clear, self.middle, self.reach = (v[among] for v in whole)
			try:
				return self.meets(eye, target, own)
			finally:
				self.where, self.joints, self.names, self.clear, self.middle, self.reach = whole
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
		if j["motion"] == "rotate" and own.get("rest") is not None:
			a, b = np.array(j["keys"], float).T
			at = j["at"] + turned(j["axis"], np.interp(own["rest"], a, b)) @ (at - j["at"])
		met = []
		for lean in LEANS:
			met.append(sight.meets(shell.EYE + lean, at, name))
			if not met[-1]:
				break
		else:
			out[name] = min(met, key=lambda q: (len(q), sum(q.values())))
	return out


LOOKS = np.vstack([LEANS, [[0, 0, -60], [0, 130, 20], [0, -130, 20]]])      # for reading, the rest of the head's travel too (sight.py's)
LEANT, RESTING, AHEAD = 0.9, 0.6, 236.0
WORKED = ("stick.", "hat.", "throttle.")      # what may stand in the way: what the hands hold
# the shares of a face that a lean and the eye at rest have to see; faces ahead of this station are held to the second, inches


def _within(outline, p):
	odd = np.zeros(len(p), bool)
	for a, b in zip(outline, np.roll(outline, -1, 0)):
		with np.errstate(divide="ignore", invalid="ignore"):
			odd ^= ((a[1] > p[:, 1]) != (b[1] > p[:, 1])) & (p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
	return odd


def faces_read(m):
	# Each screen's, dial's and lamp's places to be seen, evenly over it
	k = np.linspace(-0.96, 0.96, 9)
	ports = {row[1] for spec in panels.FACTS.values() if isinstance(spec, dict) for row in spec.get("parts", []) if row[0] == "port"}      # the round ones
	shaped = {row[1]: np.asarray(row[3], float) for spec in panels.FACTS.values() if isinstance(spec, dict) for row in spec.get("parts", []) if row[0] == "glazed"}      # those with a window of their own shape
	for name, q in m.screens.items():
		q = np.asarray(q, float)
		if q.shape == (4, 3) and name in shaped:
			w = shaped[name]
			low, high = w.min(0), w.max(0)
			w = w.mean(0) + (w - w.mean(0)) * 0.94
			at = np.array([(low + (high - low) * [a, 1 - b]) for a in (k + 1) / 2 for b in (k + 1) / 2])
			a, b = (at[_within(w, at)] - low).T / (high - low)[:, None]
			yield name, np.array([(q[0] * (1 - x) + q[1] * x) * y + (q[3] * (1 - x) + q[2] * x) * (1 - y) for x, y in zip(a, b)]), None
		elif q.shape == (4, 3):
			u, v = (k + 1) / 2, (k + 1) / 2
			yield name, np.array([(q[0] * (1 - a) + q[1] * a) * (1 - b) + (q[3] * (1 - a) + q[2] * a) * b for a in u for b in v if name not in ports or np.hypot(2 * a - 1, 2 * b - 1) < 0.97]), None
	for name, lamp in m.lamps.items():
		(wide, tall), at = lamp["size"], np.asarray(lamp["at"], float)
		yield name, np.array([at + np.asarray(lamp["right"], float) * a * wide / 2 + np.asarray(lamp["up"], float) * b * tall / 2 for a in k[::2] for b in k[::2]]), lamp.get("joint")
	for name, d in m.dials.items():
		up, out = np.asarray(d["up"], float), np.asarray(d["normal"], float)
		yield name, np.array([np.asarray(d["centre"], float) + (up * a + np.cross(up, out) * b) * d["radius"] for a in k for b in k if a * a + b * b < 0.95]), d.get("joint")


def unread(m, only=()):
	# Each screen, dial or lamp that is hidden: the share seen from the eye at rest and from the best lean, and what hides it at rest
	sight, out = Sight(m), {}
	for name, places, own in faces_read(m):
		if only and name not in only:
			continue
		shares, by = [], {}
		for i, lean in enumerate(LOOKS):
			among = sight.about(shell.EYE + lean, places)
			met = [{k: z for k, z in sight.meets(shell.EYE + lean, p, own or "", among).items() if not str(k).startswith(WORKED)} for p in places]
			shares.append(sum(not q for q in met) / len(met))
			if not i:
				for q in met:
					for part in q:
						by[part] = by.get(part, 0) + 1
			if shares[0] >= RESTING and max(shares) >= LEANT:
				break
		if max(shares) < LEANT or shares[0] < RESTING and places[:, 0].mean() < AHEAD * 25.4:
			out[name] = (round(shares[0], 2), round(max(shares), 2), dict(sorted(by.items(), key=lambda q: -q[1])[:4]))
	return out


def through(m):
	"""Each part that stands on both sides of the glare shield's top, and how far out of it, inches."""
	where, _, names = faces(m)
	k = np.linspace(0, 1, 7)
	mix = np.array([[1 - a - b, a, b] for a in k for b in k if a + b < 1.001])
	p = (mix @ where) / 25.4
	x, y, z = p[..., 0], np.abs(p[..., 1]), p[..., 2]
	over = z - np.interp(y, *front.HOOD.T)
	held = (x > front.CREST + 0.6) & (x < front.LIP - 0.2) & (y > front.HOOD[0, 0] + 0.2) & (y < front.HOOD[-1, 0] - 0.15) & (over > -3.0)
	out = {}
	for n in np.unique(names):
		if n.startswith(("hood.", "shield.")):      # the shield itself
			continue
		q = names == n
		d = over[q][held[q]]
		if len(d) and d.max() > 0.05 and d.min() < -0.05:
			out[n] = round(float(d.max()), 2)
	return out


if __name__ == "__main__":
	m, only = build.model(), set(sys.argv[1].split(",")) if len(sys.argv) > 1 else ()
	found, hidden = lost(m, only), unread(m, only)
	for name, met in found.items():
		print(f"{name}: {met}")
	print(len(found), "out of reach")
	for name, (rest, best, by) in hidden.items():
		print(f"{name}: {rest:.0%} seen from the eye at rest, {best:.0%} from the best lean; hidden by { {str(k): v for k, v in by.items()} }")
	print(len(hidden), "hard to read")
	up = through(m)
	for name, high in up.items():
		print(f"{name}: {high} in over the glare shield's top")
	print(len(up), "through the shield")
	sys.exit(bool(found or hidden or up))
