# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Whether the clean-up (thin.py) took anything that shows: the shape as it was before it and the built model, seen
# from all round in several poses by lines a few centimetres apart (../type45/lost.py, which Blender runs).
#
# usage: python3 -B lost.py MODEL.glb [POSE ...]     # the poses' numbers in thin.POSES: the first three, if none is given
#        python3 -B lost.py whole [POSE ...]         # before anything is taken out: where a line passes a face's back,
#                                                    # which the game does not draw, and how far on it meets anything
import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(p) for p in (HERE, HERE.parent, HERE.parent / "verify")]
import atlas  # noqa: E402
import model as verify  # noqa: E402
import points  # noqa: E402
import thin  # noqa: E402

given = importlib.util.spec_from_file_location("looking", HERE.parent / "type45" / "lost.py")
looking = importlib.util.module_from_spec(given)
given.loader.exec_module(looking)


def standing(soup, pose, joints):
	# Her nets are sheets, and each one's two sides are cut along different diagonals, which fewer.apart does not pair: held apart
	# here, or a line slips between them
	at, net = thin.posed(soup, pose, joints), np.asarray(soup.node) == "nets"
	way = np.cross(at[net, 1] - at[net, 0], at[net, 2] - at[net, 0])
	at[net] += (1e-3 * way / np.maximum(np.linalg.norm(way, axis=1), 1e-12)[:, None])[:, None]
	return at[~np.isin(soup.node, thin.COPIED + pose[3])]


def holder(places, node, middle):
	# The part whose surface lies nearest a place, by the planes of the faces round it
	near = np.flatnonzero(((places.min(1) < np.array(middle) + 0.15) & (places.max(1) > np.array(middle) - 0.15)).all(1))
	if not len(near):
		return "nothing"
	way = np.cross(places[near, 1] - places[near, 0], places[near, 2] - places[near, 0])
	off = np.abs(((middle - places[near, 0]) * way).sum(1)) / np.maximum(np.linalg.norm(way, axis=1), 1e-12)
	return node[near[off.argmin()]]


def backs(whole, poses, joints):
	for pose in poses:
		at = standing(whole, pose, joints)
		through = looking.looked(at, at, folder=os.environ.get("BURKE_SCRATCH"))[1]
		print(f"turned {pose[0]} degrees, the hangar {pose[2]:.0%} open: {len(through)} lines pass a back", flush=True)
		for count, middle in looking.gathered(through[:, :3])[:60]:
			near = through[np.linalg.norm(through[:, :3] - middle, axis=1) < 1.0]
			gaps = near[:, 3]
			print(f"  {count:6d} lines round {middle}: {np.mean(gaps == 0) if len(gaps) else 0:.0%} to nothing, the rest {np.median(gaps[gaps > 0]) if (gaps > 0).any() else 0:.2f} m on")


def main():
	whole, joints, failed = atlas.gather(), points.joints(points.mounts()), 0
	poses = [thin.POSES[int(n)] for n in sys.argv[2:] or (0, 1, 2)]
	if sys.argv[1] == "whole":
		return backs(whole, poses, joints)
	parts = verify.Model(sys.argv[1]).parts()
	built = SimpleNamespace(places=np.concatenate(list(parts.values())), node=[n for n, t in parts.items() for _ in t], nodes=whole.nodes)
	for pose in poses:
		both = [standing(s, pose, joints) for s in (whole, built)]
		lumps = looking.gathered(looking.compared(*both, folder=os.environ.get("BURKE_SCRATCH")))
		failed += len(lumps)
		print(f"{'FAIL' if lumps else 'ok  '} turned {pose[0]} degrees, the hangar {pose[2]:.0%} open: {len(lumps)} places lost, {lumps[:12]}", flush=True)
		at, node = thin.posed(whole, pose, joints), np.asarray(whole.node)
		held = [(holder(at, node, middle), count, middle) for count, middle in lumps]
		for name in sorted({h[0] for h in held}, key=lambda n: -sum(h[1] for h in held if h[0] == n)):
			mine = [h[1:] for h in held if h[0] == name]
			print(f"  {name}: {len(mine)} places, {sum(m[0] for m in mine)} lines, {mine[:6]}", flush=True)
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
