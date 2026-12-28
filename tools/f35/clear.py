# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Moves everything on the built jet at once, at settings drawn at random from a fixed seed that can come together, and names each pair of
# moving parts that stand in one another deeper than they do at rest: a pair can meet at some two settings where each swept alone meets nothing.
#
# usage: python3 -B clear.py MODEL.glb POINTS.json [COUNT]
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "ford"), os.path.join(HERE, "..", "verify")]
import numpy as np

import model as verify  # noqa: E402
import stacks  # noqa: E402

FAR = 0.0015        # m: parts that stand less than this in one another only touch
DEEPER = 0.002      # m past what they stand at rest
DEGREE = np.pi / 180
TRAVEL = {"slat": (0, 30), "trailing": (-25, 35), "aileron": (-25, 30), "rudder": (-30, 30), "stabilator": (-24, 24)}        # degrees (world aircraft/f35)


def through(a, b):
	# Where the edges of triangles a pass through triangles b, pairs of rows already matched, and how deep (../j20/clear.py)
	for i in range(3):
		p, d = a[:, i], a[:, (i + 1) % 3] - a[:, i]
		u, v = b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
		n = np.cross(u, v)
		slope = (n * d).sum(1)
		ok = np.abs(slope) > 1e-14
		t = np.where(ok, (n * (b[:, 0] - p)).sum(1) / np.where(ok, slope, 1), -1)
		q = p + d * t[:, None] - b[:, 0]
		uu, uv, vv, qu, qv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1), (q * u).sum(1), (q * v).sum(1)
		bottom = uu * vv - uv * uv
		bottom = np.where(np.abs(bottom) < 1e-20, 1e-20, bottom)
		s, r = (vv * qu - uv * qv) / bottom, (uu * qv - uv * qu) / bottom
		size = np.linalg.norm(n, axis=1)
		deep = np.minimum(t, 1 - t) * np.abs(slope) / np.where(size > 0, size, 1)        # how far the nearer end of the edge stands past the triangle's plane
		hit = ok & (t > 1e-6) & (t < 1 - 1e-6) & (s > 1e-6) & (r > 1e-6) & (s + r < 1 - 1e-6) & (deep > FAR)
		yield (p + d * t[:, None])[hit], deep[hit]


def meeting(a, b):
	# (where, how deep) two sets of triangles pass through one another, or None
	low, high = np.maximum(a.min((0, 1)), b.min((0, 1))), np.minimum(a.max((0, 1)), b.max((0, 1)))
	if (low > high).any():
		return None
	near = lambda c: c[((c.max(1) >= low) & (c.min(1) <= high)).all(1)]
	a, b = near(a), near(b)
	best = None
	for k in range(0, len(a), 400):
		x = a[k : k + 400]
		pair = np.ones((len(x), len(b)), bool)
		for axis in range(3):
			pair &= (x[..., axis].min(1)[:, None] <= b[..., axis].max(1)) & (x[..., axis].max(1)[:, None] >= b[..., axis].min(1))
		i, j = np.nonzero(pair)
		for first, second in ((x[i], b[j]), (b[j], x[i])) if len(i) else ():
			for where, deep in through(first, second):
				if len(deep) and (best is None or deep.max() > best[1]):
					best = where[deep.argmax()], float(deep.max())
	return best


def family(drive):
	# What moves as one, or is swept with its neighbours by its own checks
	if drive in ("gear.nose", "oleo.nose", "wheel.nose", "steering", "bar"):
		return "nose leg"
	if drive == "gear.doors":
		return "nose doors"
	return "main leg" if drive.split(".")[0] in ("gear", "oleo", "wheel") else drive.split(".")[0]


def drawn(chance, drives, timeline):
	# One setting of every drive, as they can stand together
	one = lambda: float(chance.choice([0, 1, chance.random(), chance.random()]))
	out = {d: one() for d in ("canopy", "hook", "probe", "receptacle", "gun", "fold", "nozzle", "bay.left", "bay.right") if d in drives}
	for drive in drives:
		low, high = TRAVEL.get(drive.split(".")[0], (0, 0))
		if high:
			out[drive] = (low + (high - low) * one()) * DEGREE
	if out.get("fold"):        # the ailerons are faired before the wings fold
		out["aileron.left"] = out["aileron.right"] = 0.0
	way, clock = ("up", "down")[int(chance.integers(2))], one()
	for name, (first, last) in timeline[way].items():
		gone = min(max((clock - first) / (last - first), 0), 1)
		out[f"gear.{name}"] = 1 - gone if way == "up" else gone
	if 0 < out.get("gear.main", 0) < 1:        # a weapon is let go only with the gear up and locked (engine.ts arm_sense), and loaded with it down
		out.update({d: 0.0 for d in ("bay.left", "bay.right") if d in drives})
	for side in ("nose", "left", "right"):
		out[f"oleo.{side}"] = 0.0
	if "lift.doors" in drives:
		out["lift.doors"] = one()
		out["lift.vane"], out["lift.nozzle"], out["lift.swing"] = (41.75 + 62.25 * one(), 95 * one(), 0.0) if out["lift.doors"] == 1 else (41.75, 0.0, 0.0)
		if out["lift.nozzle"] > 45:
			out["lift.swing"] = 24.5 * one() - 12.25
	return out


def main():
	glb, points = verify.Model(sys.argv[1]), json.load(open(sys.argv[2]))
	joints, count = points["joints"], int(sys.argv[3]) if len(sys.argv) > 3 else 60
	driven = {n: j["drive"] for n, j in joints.items() if j.get("drive") and j["motion"] in ("rotate", "slide", "show") and j["drive"] not in ("load", "reflectors")}
	drives, chance = set(driven.values()), np.random.default_rng(35)

	def stood(values):
		tris, nodes, _ = stacks.triangles(glb, verify.pose(joints, {**values, "stores": 1.0}))[:3]
		nodes = np.asarray(nodes)
		return {n: np.asarray(tris)[nodes == n] for n in driven if (nodes == n).any()}

	def met(values, least):
		at = stood(values)
		names = list(at)
		for i, a in enumerate(names):
			for b in names[i + 1 :]:
				if family(driven[a]) != family(driven[b]) and (hit := meeting(at[a], at[b])) and hit[1] > least.get((a, b), 0) + DEEPER:
					yield (a, b), hit

	rest = {pair: deep for pair, (_, deep) in met({}, {})}
	found = {}
	for number in range(count):
		values = drawn(chance, drives, points["motion"]["gear"])
		for pair, hit in met(values, rest):
			found.setdefault(pair, []).append((hit[1], hit[0], values))
	print(f"{len(driven)} moving parts at {count} settings: {len(found)} pairs meet that do not at rest ({len(rest)} do)")
	for (a, b), hits in sorted(found.items(), key=lambda kv: -max(h[0] for h in kv[1])):
		deep, where, values = max(hits, key=lambda h: h[0])
		told = {d: round(values.get(d, 0) / (DEGREE if d.split(".")[0] in TRAVEL else 1), 2) for d in (driven[a], driven[b])}
		print("  %-30s %-30s %6.1f mm at %d of the settings, the worst %s by %s" % (a, b, deep * 1000, len(hits), told, np.round(where, 2)))
	sys.exit(bool(found))


if __name__ == "__main__":
	main()
