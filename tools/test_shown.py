# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Which faces are found to see the open air: both sides of a sheet whose two faces lie back to back, and nothing in a closed box.
# A few seconds of Blender.
#
# usage: python3 -I test_shown.py
import sys, unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import numpy as np  # noqa: E402

import shown  # noqa: E402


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


class Shown(unittest.TestCase):
	def test_sides(self):
		parts = {"above": plate((0, 0, 0), 1, 1, 1), "below": plate((0, 0, 0), 1, 1, -1), "shut above": plate((5, 0, 0), 0.5, 1, 1), "shut below": plate((5, 0, 0), 0.5, 1, -1)}
		for axis in range(3):
			for side in (-1, 1):
				parts[f"box {axis} {side}"] = plate(np.array((5, 0, 0), float) + np.eye(3)[axis] * side / 2, 1, axis, side)
		places, name = np.concatenate(list(parts.values())), np.concatenate([[k] * len(v) for k, v in parts.items()])
		every = np.ones(len(name), bool)
		seen = shown.looked(places, every, every)
		share = {k: float(seen[name == k].mean()) for k in parts}
		self.assertEqual(share, {k: float(not k.startswith("shut")) for k in parts})

	def test_rim(self):
		# beside the one face that shows: its fellow on the same plane is kept, the wall that turns away from it is not, nor is a face apart
		square = lambda o, a, b: [[o, o + a, o + a + b], [o, o + a + b, o + b]]
		o, x, y, z = np.zeros(3), *np.eye(3)
		places = np.array(square(o, x, y) + square(o, z, x) + square(o + 5 * x, x, y))
		seen = np.arange(len(places)) == 0
		self.assertEqual(shown.ringed(places, seen).tolist(), [True, True, False, False, False, False])


if __name__ == "__main__":
	unittest.main()
