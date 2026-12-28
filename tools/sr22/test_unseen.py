# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces a head in a seat is found to see, and which keep the light off those.
# A few seconds of Blender.
#
# usage: python3 -I test_unseen.py
import sys, unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402

import unseen  # noqa: E402


def plate(at, size, axis, side):
	"""A square across an axis, facing the way of `side` along it, in 32 faces."""
	line = np.linspace(-size / 2, size / 2, 5)
	out = []
	for a, b in zip(line, line[1:]):
		for c, d in zip(line, line[1:]):
			corner = [np.insert(np.array(v, float), axis, 0.0) for v in ((a, c), (b, c), (b, d), (a, d))]
			out += [corner[:3], [corner[0], corner[2], corner[3]]]
	out = np.array(out) + np.array(at, float)
	turned = np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0])[:, axis] * side < 0
	out[turned] = out[turned][:, ::-1]
	return out


class Unseen(unittest.TestCase):
	def test_shade(self):
		# a floor under the head; a lid over it that faces up, so that nothing sees it, but which alone keeps the light off; and a face under the floor
		parts = {"floor": plate((0, 0, 0), 1, 1, 1), "lid": plate((0, 2, 0), 1, 1, 1), "under": plate((0, -1, 0), 1, 1, -1)}
		places, name = np.concatenate(list(parts.values())), np.concatenate([[k] * len(v) for k, v in parts.items()])
		eye = [[145 - x / 0.0254, 90 + y / 0.0254, z / 0.0254] for x, y, z in ((0, 1, 0), (0.2, 1, 0.1))]
		for beside, lid in ((None, 0.0), (np.zeros((0, 3, 3)), 1.0)):
			seen = unseen.seats(places, places, eye, None, beside, 20000)
			self.assertEqual({k: float(seen[name == k].mean()) for k in parts}, {"floor": 1.0, "lid": lid, "under": 0.0})


if __name__ == "__main__":
	unittest.main()
