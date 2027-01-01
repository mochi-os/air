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

	def test_faces_read_one_another_only_where_far_apart_on_the_part(self):
		# squares ten texels across, each at (x, y) on the sheet and z off it on the part
		def square(x, y, z):
			flat = [[(x, y), (x + 10, y), (x + 10, y + 10)], [(x, y), (x + 10, y + 10), (x, y + 10)]]
			return flat, [[(*corner, z) for corner in t] for t in flat]
		for squares, expected in (
			(((0, 0, 0), (10, 0, 0), (0, 10, 0)), [set(), set(), set()]),   # a flat sheet
			(((0, 0, 0), (3, 3, 20)), [{1}, {0}]),                          # one over another
			(((0, 0, 0), (3, 3, 2)), [set(), set()]),                       # over it, and near it on the part
			(((0, 0, 0), (10.4, 0, 20)), [{1}, {0}]),                       # beside it, where a lookup at the edge takes in both
			(((0, 0, 0), (13, 0, 20)), [set(), set()]),                     # clear of it
		):
			with self.subTest(squares):
				self.assertEqual(islands.astray(*zip(*(square(*s) for s in squares)), 1.0), expected)

	def test_a_sliver_is_read_along_its_whole_length(self):
		flat = [[[(0, 0), (900, 0), (900, 0.4)]], [[(880, 1), (890, 1), (890, 3)]]]
		self.assertEqual(islands.astray(flat, [[[(*c, z) for c in t] for t in face] for face, z in zip(flat, (0, 30))], 1.0), [{1}, {0}])

	def test_only_a_texel_covered_twice_counts_as_folded(self):
		# a rail's two lips 20 texels apart, one laid on the other; then a step's tread and the next one down, side by side
		def strip(x, z):
			a, b, c, d = (x, 0), (x + 4, 0), (x + 4, 30), (x, 30)
			flat = [[a, b, c], [a, c, d]]
			return flat, [[(*corner, z) for corner in triangle] for triangle in flat]

		for second, twice in ((strip(0, 20), 120), (strip(2, 20), 60), (strip(4, 20), 0), (strip(0, 3), 0)):
			with self.subTest(twice=twice):
				self.assertEqual(islands.folded(*zip(strip(0, 0), second), 1.0), twice)


	def test_a_place_that_wears_anothers_paint_is_found_on_a_built_model(self):
		# rectangles of 10 texels by 7, a texel `scale` centimetres, each at x on the sheet and z texels up the model
		def area(*some):
			places, corners = [], []
			for x, z, scale in some:
				for three in (((0, 0), (10, 0), (10, 7)), ((0, 0), (10, 7), (0, 7))):
					corners.append([((x + a) / 64, b / 64) for a, b in three])
					places.append([((x + a) * scale / 100, b * scale / 100, z / 100) for a, b in three])
			return islands.doubled(places, corners, 64) * 1e4
		self.assertEqual(area((0, 0, 1), (10, 20, 1)), 0)                   # side by side
		self.assertAlmostEqual(area((0, 0, 1), (4, 20, 1)), 2 * 6 * 7)       # one over another, both wearing what they share
		self.assertEqual(area((0, 0, 1), (4, 3, 1)), 0)                      # near it on the model
		self.assertEqual(area((0, 0, 1), (0, 6.5, 1.25)), 0)                # as near, by the coarser one's texel
		self.assertAlmostEqual(area((0, 0, 1), (0, 5, 1), (0, 10, 1)), 2 * 70)   # the first and the last of three
		self.assertEqual(islands.doubled([[(0, 0, 0)] * 3], [[(0, 0)] * 3], 64), 0)   # no texel at all


if __name__ == "__main__":
	unittest.main()
