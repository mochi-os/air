# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_islands.py
import math, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import islands  # noqa: E402


class IslandsTest(unittest.TestCase):
	def test_a_right_angled_triangle_keeps_its_three_corners(self):
		# one of a GBU-12's straps, which Blender's outline makes a line of
		strap = [(0.9494118690490723, 0.9690234661102295), (0.9494118690490723, 0.9625388979911804), (0.9553577899932861, 0.9625388383865356)]
		self.assertEqual(sorted(islands.outline(strap)), sorted(strap))
		width, _, _ = islands.narrowest(strap)
		self.assertAlmostEqual(width, 0.0059459 * 0.0064846 / math.hypot(0.0059459, 0.0064846), 6)   # its height on its longest side

	def test_the_narrowest_way_across_a_strip_lying_aslant(self):
		turn = math.radians(33)
		along, across = (math.cos(turn), math.sin(turn)), (-math.sin(turn), math.cos(turn))
		strip = [(a * along[0] + b * across[0], a * along[1] + b * across[1]) for a in (0, 1, 2.5, 7) for b in (3.0, 3.1, 3.2)]
		width, way, start = islands.narrowest(strip)
		self.assertAlmostEqual(width, 0.2)
		self.assertAlmostEqual(abs(way[0] * across[0] + way[1] * across[1]), 1)
		self.assertAlmostEqual(start, min(way[0] * x + way[1] * y for x, y in strip))
		self.assertEqual(len(islands.outline(strip)), 4)

	def test_points_in_a_line_have_no_width(self):
		self.assertAlmostEqual(islands.narrowest([(0, 0), (1, 2), (3, 6)])[0], 0)
		self.assertEqual(islands.narrowest([(4, 5), (4, 5)])[0], 0)


if __name__ == "__main__":
	unittest.main()
