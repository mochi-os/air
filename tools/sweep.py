# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every moving part of a ship through its whole travel, as the model viewer's Motion button drives it (web/src/game/cycle.ts, ship()), and what
# each meets on the way that it does not meet at rest, after what it meets at rest already. shipcheck.py's `clear` keeps a gun's line of fire free, not its body or its tail.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P sweep.py -- MODEL.glb POINTS.json OUT.json [TRAINS [ELEVATIONS]]
#
# Prints each pair that meets at rest, then each that meets anew: in how many poses, by how many triangles at most, how far from the joint's own axis at most
# beside how far at rest, and where; OUT.json holds every pose. The pairs that meet farther out than at rest, or only once moving, come first: they are what to look
# at, one mount's own two halves among them (its tilting part through its turning one). A part that slides, a lift, has no axis to measure from: what it meets is
# listed next, all of it to be looked at. The others turn within what they touch at rest, a mount on its ring, and are no fault by themselves.
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent / "verify"))
import model as verify  # noqa: E402

HELD = 5   # degrees a `clear` line holds to either side of its bearing, as ship() has it
GROWN = 0.05   # metres farther from its axis than at rest a pair must meet to be listed first
STEEP = 1.0   # the most degrees a mount rises for each it trains: every gun's pace in ship() is below it, and a lower line only tries more poses


def ends(joint):
	return joint["keys"][0][0], joint["keys"][-1][0]


def held(mount, bearing):
	# The lowest and the highest a mount is held at a bearing, in degrees from rest: a line of `clear` is [bearing, lowest] or [bearing, lowest, highest]
	low, high = -math.inf, math.inf
	for at, floor, *top in mount.get("clear", ()):
		off = max(0, abs((bearing - at + 180) % 360 - 180) - HELD) * STEEP
		low = max(low, floor - mount.get("laid", 0) - off)
		if top:
			high = min(high, top[0] - mount.get("laid", 0) + off)
	return low, high


def values(points, train, elevation, door, turn):
	# Each joint's drive: every mount at that share of its train and of its elevation, every door and lift at that share of its keys, each radar and propeller turned
	joints, out = points["joints"], {}
	for m in points.get("mounts", []) + points.get("directors", []):
		low, high = ends(joints[m["train"]])
		out[m["train"]] = low + (high - low) * train
		low, high = ends(joints[m["elevation"]])
		floor, top = held(m, m["heading"] + out[m["train"]])
		out[m["elevation"]] = min(high, top, max(low + (high - low) * elevation, floor))
	for r in points.get("radars", []):
		if r["turn"]:
			out[r["turn"]] = turn % 1
	follows = {n: re.match(r"follows (\w+)", j.get("drive", "")) for n, j in joints.items()}
	for n, j in joints.items():
		if n not in out and j.get("drive", "").startswith("turns made"):   # a propeller
			out[n] = turn % 1
	for n, j in joints.items():
		if n not in out and not follows[n]:
			low, high = ends(j)
			out[n] = low + (high - low) * (elevation if j.get("drive", "").startswith("degrees") else door)
	for n, leader in follows.items():
		if n not in out:
			out[n] = verify.lookup(joints[leader[1]]["keys"], out[leader[1]])
	return out


class Sweep:
	def __init__(self, model, points):
		self.model, self.points, self.joints = model, points, points["joints"]
		names, rest = [n["name"] for n in model.nodes], model.worlds()
		tried = [model.worlds(self.pose(*p)) for p in ((0.13, 0.37, 0.41, 0.3), (0.71, 0.83, 0.77, 0.8))]
		self.moving = {names[i] for i in rest if any(not np.allclose(rest[i], w[i], atol=1e-7) for w in tried)}
		self.still = {n: self.solid(t) for n, t in model.parts().items() if n not in self.moving}
		parent = {c: i for i, n in enumerate(model.nodes) for c in n["children"]}
		self.hinge = {}   # the joint each moving node turns or slides by: its own, or the nearest above it
		for i, n in enumerate(names):
			at = i
			while at is not None and names[at] not in self.joints:
				at = parent.get(at)
			self.hinge[n] = at
		self.base, self.rest, self.found = {}, {}, {}
		for a, b, hits, mine, _, worlds in self.meet({}):
			self.base[a, b] = set(hits)
			self.rest[a, b] = self.note(a, hits, mine, worlds)

	def pose(self, *shares):
		v = values(self.points, *shares)
		return {n: (j["motion"], np.array(j.get("axis", (0, 0, 0)), float), verify.lookup(j["keys"], v[n])) for n, j in self.joints.items() if "keys" in j}

	@staticmethod
	def solid(t):
		return BVHTree.FromPolygons(t.reshape(-1, 3).tolist(), [(i, i + 1, i + 2) for i in range(0, 3 * len(t), 3)]), t, t.min((0, 1)), t.max((0, 1))

	def meet(self, pose):
		# Every pair of parts with crossing triangles in a pose
		own, worlds = {n: self.solid(t) for n, t in self.model.parts(pose).items() if n in self.moving}, self.model.worlds(pose)
		keys = sorted(own)
		for i, n in enumerate(keys):
			tree, mine, low, high = own[n]
			for o, (other, theirs, floor, top) in [*self.still.items(), *((k, own[k]) for k in keys[i + 1:])]:
				if (low <= top).all() and (floor <= high).all():
					hits = tree.overlap(other)
					if hits:
						yield n, o, hits, mine, theirs, worlds

	def note(self, name, hits, mine, worlds):
		# How many of a part's triangles meet something, and the one farthest from the axis it turns or slides by
		world = worlds[self.hinge[name]]
		axis = world[:3, :3] @ np.array(self.joints[self.model.nodes[self.hinge[name]]["name"]].get("axis", (0, 1, 0)), float)
		axis /= np.linalg.norm(axis)
		middle = mine[sorted({a for a, _ in hits})].mean(1)
		arm = middle - world[:3, 3]
		off = np.linalg.norm(arm - np.outer(arm @ axis, axis), axis=1)
		k = int(off.argmax())
		return {"triangles": len(middle), "off": round(float(off[k]), 3), "at": [round(float(c), 2) for c in middle[k]]}

	def slides(self, name):
		# Whether a part moves by a joint that slides
		return name in self.moving and self.joints[self.model.nodes[self.hinge[name]]["name"]]["motion"] != "rotate"

	def step(self, *shares):
		for n, o, hits, mine, theirs, worlds in self.meet(self.pose(*shares)):
			new = [h for h in hits if h not in self.base.get((n, o), ())]
			if not new:
				continue
			self.found.setdefault((n, o), []).append({"shares": [round(s, 3) for s in shares], **self.note(n, new, mine, worlds)})


def main(model, points, out, trains=76, elevations=9):
	sweep, started, k = Sweep(verify.Model(model), json.loads(Path(points).read_text())), time.time(), 0
	trains, elevations = int(trains), int(elevations)
	if not sweep.moving:
		sys.exit("nothing moves: are these the model's own points?")
	print(f"{len(sweep.moving)} nodes move, {len(sweep.still)} parts stand still; at rest {len(sweep.base)} pairs already meet:")
	for (a, b), r in sorted(sweep.rest.items(), key=lambda e: -e[1]["off"]):
		print(f"at rest {a} | {b}: {r['triangles']} triangles, {r['off']:.2f} m from its axis at {r['at']}")
	for i in range(trains):
		for j in range(elevations):
			sweep.step(i / (trains - 1), j / (elevations - 1), k / (trains * elevations - 1), k * 7 / 360)
			k += 1
	print(f"{k} poses, {time.time() - started:.0f} s")
	Path(out).write_text(json.dumps({"rest": [{"part": a, "other": b, **r} for (a, b), r in sweep.rest.items()], "found": [{"part": a, "other": b, "poses": f} for (a, b), f in sweep.found.items()]}))
	grown = {pair: max(p["off"] for p in f) - sweep.rest[pair]["off"] if pair in sweep.rest else math.inf for pair, f in sweep.found.items()}
	kind = {(a, b): "FARTHER" if g > GROWN else "SLIDES" if sweep.slides(a) or sweep.slides(b) else "within" for (a, b), g in grown.items()}
	farther, slides = (sum(k == word for k in kind.values()) for word in ("FARTHER", "SLIDES"))
	print(f"{farther} pairs meet farther out than at rest, or only once moving; {slides} as one of them slides; {len(kind) - farther - slides} within what they touch at rest")
	for (a, b), f in sorted(sweep.found.items(), key=lambda e: (("FARTHER", "SLIDES", "within").index(kind[e[0]]), -max(p["off"] for p in e[1]))):
		w = max(f, key=lambda p: p["off"])
		still = f"{sweep.rest[a, b]['off']:.2f} m at rest" if (a, b) in sweep.rest else "clear at rest"
		print(f"{kind[a, b]} {a} | {b}: {len(f)} poses, at most {max(p['triangles'] for p in f)} triangles, {w['off']:.2f} m from its axis at {w['at']}, {still} (train, elevation, door, turn {w['shares']})")


if __name__ == "__main__":
	main(*sys.argv[sys.argv.index("--") + 1:])
