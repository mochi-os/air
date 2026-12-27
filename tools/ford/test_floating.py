# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests floating.py on boxes placed by hand.
#
# usage: python3 -I test_floating.py
import sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import floating  # noqa: E402


def box(low, high):
	# A box's twelve triangles
	c = np.array([[(low, high)[i >> k & 1][k] for k in range(3)] for i in range(8)], float)
	quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
	return np.array([c[list(t)] for a, b, d, e in quads for t in ((a, b, d), (a, d, e))])


HULL = box([-50, -5, -10], [50, 10, 10])


class FloatingTest(unittest.TestCase):
	def names(self, **parts):
		return sorted(n for f in floating.floating({"hull": HULL, **parts})[0] for n in f["nodes"])

	def test_standing_on_the_hull(self):
		self.assertEqual(self.names(sunk=box([0, 9.9, 0], [1, 12, 1]), flush=box([5, 10, 0], [6, 12, 1]), near=box([9, 10.01, 0], [10, 12, 1])), [])

	def test_above_the_hull(self):
		found, count = floating.floating({"hull": HULL, "mount": box([0, 10.1, 0], [1, 12, 1])})
		self.assertEqual((len(found), count), (1, 2))
		self.assertAlmostEqual(found[0]["off"], 0.1, places=6)
		np.testing.assert_allclose(found[0]["high"], [1, 12, 1])

	def test_carried_by_what_floats(self):
		# a rail on a platform on nothing: one group of both; a post under it holds them
		platform, rail = box([20, 12, 0], [24, 12.2, 4]), box([20, 12.2, 0], [20.1, 13.2, 4])
		self.assertEqual(self.names(platform=platform, rail=rail), ["platform", "rail"])
		self.assertEqual(self.names(platform=platform, rail=rail, post=box([22, 9.5, 2], [22.2, 12.1, 2.2])), [])

	def test_crossing_with_no_corner_near(self):
		# a long bar through the middle of a wide plate, corners of neither by the other
		self.assertEqual(self.names(plate=box([0, 10, -8], [0.2, 30, 8]), bar=box([-20, 20, -0.1], [20, 20.2, 0.1])), [])

	def test_sheet_laid_proud_of_a_wall(self):
		# a single face up to its standoff off the wall it lies on, not further
		sheet = lambda y: np.array([[[0, y, 0], [0, y, 1], [1, y, 1]], [[0, y, 0], [1, y, 1], [1, y, 0]]], float)
		self.assertEqual(self.names(near=sheet(10.08), far=sheet(10.2)), ["far"])

	def test_pieces_of_one_node(self):
		# a node of two boxes, one on the hull, the other not
		self.assertEqual(self.names(fittings=np.concatenate([box([0, 9.9, 0], [1, 12, 1]), box([4, 11, 0], [5, 12, 1])])), ["fittings"])


if __name__ == "__main__":
	unittest.main()
