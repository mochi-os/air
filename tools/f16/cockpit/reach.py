# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 reach.py [NAME,NAME ...]: can the pointer work every control? A click works one when the straight line from the eye
# to the middle of its grip meets nothing but itself and what a hand reaches round (build.AROUND), at one of six leans of the
# head at least: falcon.test.ts's rule, here before Blender builds anything, each part in the way by its name. numpy only.
# Does anything come through the glare shield? And can every screen, dial and lamp be read? One lean of the head has to see nearly all of it, and the eye at rest most of
# each one that stands ahead of it, as the photos taken from the seat do. And does the seat ride its rails to both ends without striking anything?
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
LEANT, RESTING, AHEAD = 0.95, 0.6, 122.0
WORKED = ("stick.", "hat.", "handle.canopy")      # what may stand in the way: the stick, and the canopy's handle, which covers the dispenser's counters in flickr4133245772 too
# the shares of a face that a lean and the eye at rest have to see; faces ahead of this station are held to the second, inches


def faces_read(m):
	# Each screen's, dial's and lamp's places to be seen, evenly over it
	k = np.linspace(-0.96, 0.96, 9)
	ports = {row[1] for spec in panels.FACTS.values() if isinstance(spec, dict) for row in spec.get("parts", []) if row[0] == "port"}      # the round ones
	for name, q in m.screens.items():
		q = np.asarray(q, float)
		if q.shape == (4, 3):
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
			met = [{k: z for k, z in sight.meets(shell.EYE + lean, p, own or "").items() if not str(k).startswith(WORKED)} for p in places]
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
	"""Each part that stands on both sides of the glare shield's top or its leaning sides, and how far out of it, inches: seen from ahead under the raised canopy."""
	where, _, names = faces(m)
	k = np.linspace(0, 1, 7)
	mix = np.array([[1 - a - b, a, b] for a in k for b in k if a + b < 1.001])
	first, last = front.SHIELD["slot"][0][0], front.REAR
	v = np.linspace(first, last, 60)
	rows = [front.section(x) for x in v]
	b, h = np.linspace(0, 14, 141), np.linspace(112, 127, 151)
	top = np.array([np.interp(b, q[:, 0], q[:, 1], right=-99) for q in rows])
	wide = np.array([np.interp(h, q[::-1, 1], q[::-1, 0], left=99, right=-99) for q in rows])
	low = np.array([q[-1, 1] for q in rows]) + 0.4      # over its foot, where the ledge and the footwell meet it
	slot = np.array([front.slot(x) for x in v])
	p = (mix @ where) / 25.4
	x, y, z = p[..., 0], np.abs(p[..., 1]), p[..., 2]
	i = np.clip(np.searchsorted(v, x), 1, len(v) - 1)
	t = np.clip((x - v[i - 1]) / (v[i] - v[i - 1]), 0, 1)      # the shield narrows and drops between two stations, so each point is held to the section at its own

	def at(rows, across):
		j = np.clip(across.astype(int), 0, rows.shape[1] - 2)
		s = np.clip(across - j, 0, 1)
		return (1 - t) * ((1 - s) * rows[i - 1, j] + s * rows[i - 1, j + 1]) + t * ((1 - s) * rows[i, j] + s * rows[i, j + 1])

	over = np.minimum(z - at(top, y * 10), y - at(wide, (z - 112) * 10))      # out of it is over its top and past its side at once
	held = (x > first) & (x < last) & (y > (1 - t) * slot[i - 1] + t * slot[i] + 0.1) & (z > (1 - t) * low[i - 1] + t * low[i])
	out = {}
	for n in np.unique(names):
		if n.startswith(("hood.", "hud.")):      # the shield itself and what stands on it
			continue
		q = names == n
		d = over[q][held[q]]
		if len(d) and d.max() > 0.05 and d.min() < -0.05:
			out[n] = round(float(d.max()), 2)
	return out


def followed(corners, names, sides, own, travel):
	# What corners meet as they go along the last axis by up to `travel` either way, inches: {(corner's part, face's part): how far it went}
	out, order = {}, np.argsort(corners[:, 0])
	p, names = corners[order], names[order]
	low, high = sides.min(1), sides.max(1)
	first, last = np.searchsorted(p[:, 0], low[:, 0]), np.searchsorted(p[:, 0], high[:, 0])
	near = (last > first) & (low[:, 1] < p[:, 1].max()) & (high[:, 1] > p[:, 1].min()) & (low[:, 2] < p[:, 2].max() + travel) & (high[:, 2] > p[:, 2].min() - travel)
	for t in np.nonzero(near)[0]:
		k = np.arange(first[t], last[t])
		k = k[(p[k, 1] > low[t, 1]) & (p[k, 1] < high[t, 1])]
		a, b, c = sides[t]
		u, v, r = b - a, c - a, p[k] - a
		area = u[0] * v[1] - u[1] * v[0]
		if not len(k) or abs(area) < 1e-9:
			continue
		s, z = (r[:, 0] * v[1] - r[:, 1] * v[0]) / area, (u[0] * r[:, 1] - u[1] * r[:, 0]) / area
		far = s * u[2] + z * v[2] - r[:, 2]
		for i in np.nonzero((s >= 0) & (z >= 0) & (s + z <= 1) & (np.abs(far) <= travel))[0]:
			key = (str(names[k[i]]), str(own[t]))
			out[key] = min(out.get(key, travel), abs(float(far[i])))
	return out


def struck(m):
	"""What the seat strikes on its way up or down its rails, and how far from the middle of its travel, inches."""
	where, joints, names = faces(m)
	seat = np.array([j == "seat_bucket" or m.joints.get(j, {}).get("parent") == "seat_bucket" for j in joints])
	way = np.asarray(m.joints["seat_bucket"]["axis"], float) / np.linalg.norm(m.joints["seat_bucket"]["axis"])
	where = where / 25.4 @ np.array([[0, 1.0, 0], np.cross(way, [0, 1.0, 0]), way]).T
	travel = m.joints["seat_bucket"]["keys"][-1][1] / 25.4
	out = followed(where[seat].reshape(-1, 3), np.repeat(names[seat], 3), where[~seat], names[~seat], travel)
	for (a, b), far in followed(where[~seat].reshape(-1, 3), np.repeat(names[~seat], 3), where[seat], names[seat], travel).items():
		out[b, a] = min(out.get((b, a), travel), far)
	return dict(sorted(out.items(), key=lambda q: q[1]))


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
	met = struck(m)
	for (one, other), far in met.items():
		print(f"{one} strikes {other} with the seat {far:.2f} in from its middle")
	print(len(met), "struck by the seat")
	sys.exit(bool(found or hidden or up or met))
