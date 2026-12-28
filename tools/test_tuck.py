# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for tuck.py: python3 -B -m unittest test_tuck
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seams  # noqa: E402
import tuck  # noqa: E402

# A wall 10 m long and 4 m high in the plane x = 0, seen from +x, in two triangles
WALL = [[(0, 0, 0), (0, 0, -10), (0, 4, 0)], [(0, 4, 0), (0, 0, -10), (0, 4, -10)]]


def deck(near, far=-3.0, first=-1.0, last=-4.0, height=1.0):
	# A deck behind the wall that ends at x = near
	return [[(near, height, first), (near, height, last), (far, height, first)], [(near, height, last), (far, height, last), (far, height, first)]]


def places(*parts):
	return np.array([t for part in parts for t in part], float)


class Tuck(unittest.TestCase):
	def test_a_plate_that_ends_on_a_face_is_drawn_in(self):
		before = places(WALL, deck(0.0))
		self.assertEqual({(t, k) for _, t, k in tuck.ends(before).tolist()}, {(2, 0)})
		after = tuck.tucked(before, ["hull"] * 4)
		self.assertEqual(len(tuck.ends(after)), 0)
		np.testing.assert_array_equal(after[:2], before[:2])
		self.assertAlmostEqual(after[2:, :, 0].max(), -tuck.DEPTH)
		self.assertLessEqual(np.linalg.norm(after - before, axis=2).max(), tuck.DEPTH + 1e-9)

	def test_no_seam_opens(self):
		# the next deck plate along shares two corners with the first, and goes in with it
		before = places(WALL, deck(0.0), deck(0.0, first=-4.0, last=-7.0))
		after = tuck.tucked(before, ["hull"] * 6)
		self.assertEqual(len(tuck.ends(after)), 0)
		self.assertEqual(len(seams.gaps(after, np.zeros(6, int))), len(seams.gaps(before, np.zeros(6, int))))
		shared = lambda p: len(np.unique(p[2:].reshape(-1, 3), axis=0))
		self.assertEqual(shared(after), shared(before))

	def test_a_corner_of_the_skin_stays(self):
		# a plate from the wall's own corner: that corner holds the wall to what is beside it
		plate = [[(0, 0, 0), (0, 2, -6), (-3, 0, 0)]]
		after = tuck.tucked(places(WALL, plate), ["hull"] * 3)
		np.testing.assert_array_equal(after[2, 0], (0, 0, 0))
		self.assertAlmostEqual(after[2, 1, 0], -tuck.DEPTH)

	def test_what_does_not_end_on_the_face_is_left(self):
		for what, part in {"short of it": deck(-0.01), "through it": deck(0.5), "in front of it": deck(0.0, far=3.0), "past its end": deck(0.0, first=-11.0, last=-14.0), "along its edge": deck(0.0, height=4.0)}.items():
			with self.subTest(what):
				before = places(WALL, part)
				self.assertEqual(len(tuck.ends(before)), 0)
				np.testing.assert_array_equal(tuck.tucked(before, ["hull"] * 4), before)

	def test_parts_that_move_apart_do_not_share_a_corner(self):
		before = places(WALL, deck(0.0), deck(0.0))
		after = tuck.tucked(before, ["hull"] * 2 + ["door"] * 4)
		self.assertEqual(len(tuck.ends(after)), 0)


if __name__ == "__main__":
	unittest.main()
