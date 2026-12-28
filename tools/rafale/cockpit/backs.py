# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which of the cockpit's pieces the pilot first meets from behind: the game draws no face from its back, so a wall turned
# the wrong way, or a cap that spills past its outline, lets the view through. Looks all round from places over the head's
# travel, and fails on a piece that fills more of one view than two sheets back to back do where their edges meet the eye.
#
# usage: python3 -B cockpit/backs.py [HEAD...]     (which of sight.py's places, all without)
import collections
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import check  # noqa: E402
from cockpit import build, look, sight  # noqa: E402

WIDE, HIGH, ACROSS = 480, 360, 78.0     # pixels, and degrees
LONGEST = 120.0     # mm: longer faces are cut, since one that passes the eye is left out whole
MOST = 80     # pixels


def triangles(m):
	places, owner = [], []
	for node, part in m.parts.items():
		v = np.asarray(part.vertices, float)
		for k, f in enumerate(part.faces):
			if "glass" not in part.finishes[k] and "pane" not in part.finishes[k]:
				places += [(v[f[0]], v[f[i]], v[f[i + 1]]) for i in range(1, len(f) - 1)]
				owner += [(node, part.islands[k])] * (len(f) - 2)
	names = sorted(set(owner))
	number = {name: i for i, name in enumerate(names)}
	p, own = np.array(places), np.array([number[name] for name in owner])
	while True:
		edge = np.linalg.norm(p - np.roll(p, -1, 1), axis=2)
		long = edge.max(1) > LONGEST
		if not long.any():
			return p, own, names
		k, q, r = edge[long].argmax(1), p[long], np.arange(long.sum())
		a, b, c = q[r, k], q[r, (k + 1) % 3], q[r, (k + 2) % 3]
		middle = (a + b) / 2
		p = np.concatenate([p[~long], np.stack([a, middle, c], 1), np.stack([middle, b, c], 1)])
		own = np.concatenate([own[~long], own[long], own[long]])


def main():
	p, own, names = triangles(build.model())
	normal, focal = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), WIDE / 2 / np.tan(np.radians(ACROSS / 2))
	worst = {}
	for head in [sight.HEADS[int(i)] for i in sys.argv[1:]] or sight.HEADS:
		eye = np.asarray(look.EYE, float) + head
		front = ((eye - p.mean(1)) * normal).sum(1) > 0
		for yaw, pitch in sight.VIEWS:
			y, e = np.radians([yaw, pitch])
			ahead, right = np.array([-np.cos(e) * np.cos(y), np.cos(e) * np.sin(y), np.sin(e)]), np.array([np.sin(y), np.cos(y), 0.0])
			up = np.cross(right, ahead)
			up *= np.sign(up[2])
			away = (p - eye) @ ahead
			some = np.flatnonzero((away > 15).all(1))
			q = np.stack([WIDE / 2 + (p[some] - eye) @ right / away[some] * focal, HIGH / 2 - (p[some] - eye) @ up / away[some] * focal], 2)
			which = check.nearest(q.astype(np.float32), (-1 / away[some]).astype(np.float32), WIDE, HIGH)
			met = some[which[which >= 0]]
			for k, count in zip(*np.unique(own[met[~front[met]]], return_counts=True)):
				worst[k] = max(worst.get(k, (0,)), (int(count), head, yaw, pitch, p[met[(own[met] == k) & ~front[met]]].mean((0, 1)).round().astype(int).tolist()))
	found = collections.OrderedDict(sorted(worst.items(), key=lambda each: -each[1][0]))
	for k, (count, head, yaw, pitch, at) in list(found.items())[:12]:
		print(f"{names[k][1]} on {names[k][0]}: {count} pixels from behind, head at {head}, looking {yaw} round and {pitch} up, about {at}")
	bad = sum(v[0] > MOST for v in found.values())
	print("ok" if not bad else f"FAILED: {bad} pieces seen from behind")
	sys.exit(bool(bad))


if __name__ == "__main__":
	main()
