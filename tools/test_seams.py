# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_seams.py
import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import seams  # noqa: E402

area = lambda t: np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])


class SealedTest(unittest.TestCase):
	def plates(self, off=0.0):
		# two triangles over a side ten metres long, and under it a row of narrower ones whose corners lie along it, `off` below; tilted, so that nothing falls on round numbers
		stops = [0, 1.7, 3.1, 6.4, 9.2, 10]
		flat = [[(0, 0, 0), (10, 0, 0), (4, 3, 0)], [(10, 0, 0), (12, 3, 0), (4, 3, 0)]]
		flat += [[(a, -off if a else 0, 0), (5, -2, 0), (b, -off if b < 10 else 0, 0)] for a, b in zip(stops, stops[1:])]
		turn = np.linalg.qr(np.array([[1, 2, 3], [0.3, 1, -2], [2, 0.1, 1.0]]))[0]
		return np.array(flat, float) @ turn.T * np.sign(np.linalg.det(turn)) + [130.2, 7.1, -18.4]

	def test_every_corner_along_a_side_ends_one(self):
		plates = self.plates()
		self.assertEqual({k: len(v) for k, v in seams.meets(plates, np.zeros(7)).items()}, {(0, 0): 4})
		uv = plates @ np.array([[0.1, 0.02], [0.03, 0.2], [0.01, 0.05]]) + 0.3   # spread evenly, as paint is
		places, (carried,), source = seams.sealed(plates, np.zeros(7), [uv])
		self.assertEqual(seams.meets(places, np.zeros(len(places))), {})
		self.assertEqual(np.bincount(source).tolist(), [5, 1, 1, 1, 1, 1, 1])
		np.testing.assert_allclose(carried, places @ np.array([[0.1, 0.02], [0.03, 0.2], [0.01, 0.05]]) + 0.3, atol=1e-9)
		for t in range(7):   # each keeps its outside and its size
			np.testing.assert_allclose(area(places[source == t]).sum(0), area(plates[t:t + 1])[0], atol=1e-9)
			self.assertTrue((area(places[source == t]) @ area(plates[t:t + 1])[0] > 0).all())
		corners = {tuple(p) for p in plates.reshape(-1, 3)}
		self.assertTrue(all(tuple(p) in corners for p in places.reshape(-1, 3)))   # the neighbour's own corners to the last bit

	def test_a_triangle_met_on_all_its_sides(self):
		whole = np.array([[(0, 0, 0), (4, 0, 0), (0, 4, 0)]], float)
		round_ = [[(0, 0, 0), (1, -1, 0), (3, 0, 0)], [(4, 0, 0), (3, 3, 0), (1, 3, 0)], [(0, 4, 0), (-1, 1, 0), (0, 2, 0)], [(0, 2, 0), (-1, 1, 0), (0, 0.5, 0)]]
		places, _, source = seams.sealed(np.concatenate([whole, np.array(round_, float)]), np.zeros(5))
		self.assertEqual((source == 0).sum(), 5)
		self.assertAlmostEqual(area(places[source == 0])[:, 2].sum(), 16)
		self.assertEqual(seams.meets(places, np.zeros(len(places))), {})

	def test_a_corner_by_a_thin_end_cuts_one_side(self):
		# 20 cm from the end of a strip 70 m long and 5 cm wide, a corner on its lower side stands a seventh of a millimetre from its upper one
		strip = [[(70, 0, 0), (0, 0, 0.05), (0, 0, 0)], [(69.8, 0, 0), (0, -2, 0), (70, 0, 0)], [(0, 0, 0), (0, -2, 0), (69.8, 0, 0)], [(70, 0, 0), (70, 0, 3), (0, 0, 0.05)]]
		places, _, source = seams.sealed(np.array(strip, float), np.zeros(4))
		self.assertEqual(np.bincount(source).tolist(), [2, 1, 1, 1])   # the tip cut off is thinner than the slack, and shares both corners of its upper side with the plate above
		self.assertEqual(seams.gaps(places, np.zeros(len(places))), {})
		self.assertAlmostEqual(np.linalg.norm(area(places), axis=1).sum(), np.linalg.norm(area(np.array(strip, float)), axis=1).sum(), places=1)

	def test_corners_a_hair_apart_are_made_one(self):
		plates = self.plates()
		plates[4] += [0.0001, 0.0001, 0]
		places, _, source = seams.sealed(plates, np.zeros(7))
		self.assertEqual(seams.meets(places, np.zeros(len(places))), {})
		self.assertEqual(len(np.unique(places.reshape(-1, 3), axis=0)), len(np.unique(self.plates().round(6).reshape(-1, 3), axis=0)))
		self.assertEqual((source == 0).sum(), 5)

	def test_a_sliver_stays_unless_it_has_no_width(self):
		for wide, pieces in ((1e-6, [2, 0, 1, 1]), (1e-4, [1, 1, 1, 1])):
			sliver = [[(0, 0, 0), (4, 0, 0), (2, 3, 0)], [(4, 0, 0), (0, 0, 0), (1, -wide, 0)], [(0, 0, 0), (2, -3, 0), (1, -wide, 0)], [(1, -wide, 0), (2, -3, 0), (4, 0, 0)]]
			places, _, source = seams.sealed(np.array(sliver, float), np.zeros(4))
			self.assertEqual(np.bincount(source, minlength=4).tolist(), pieces)
			self.assertEqual(seams.gaps(places, np.zeros(len(places))), {})

	def test_a_sliver_no_cut_can_close_is_filled(self):
		# a plate whose end leans out 2 mm over 1 mm, and a corner half a millimetre from it, 0.29 mm out from its long side: cut there, its end piece turns over
		one, out, end, lean = (0, 0, 0), (0.0004, -0.00029, 0), (1.3, 0, 0), (-0.002, 0.001, 0)
		plates = np.array([[one, end, lean], [out, (0.6, -1, 0), end]], float)
		uv = plates @ np.array([[0.1, 0.02], [0.03, 0.2], [0.01, 0.05]])
		places, (carried,), source = seams.sealed(plates, np.zeros(2), [uv])
		self.assertEqual(source.tolist(), [0, 1, 0])
		self.assertEqual({tuple(p) for p in places[2]}, {one, out, end})
		self.assertGreater(area(places)[2, 2], 0)
		np.testing.assert_allclose(carried[2], places[2] @ np.array([[0.1, 0.02], [0.03, 0.2], [0.01, 0.05]]), atol=1e-4)
		self.assertEqual(seams.gaps(places, np.zeros(3)), {})

	def test_only_an_open_side_is_a_gap(self):
		whole = [[(0, 0, 0), (4, 0, 0), (2, 3, 0)], [(4, 0, 0), (0, 0, 0), (2, -3, 0)]]
		on = [[(1, 0, 0), (1, 0, 2), (1, 1, 2)]]   # a plate standing with one corner on the side the two share
		self.assertEqual(len(seams.meets(np.array(whole + on, float), np.zeros(3))), 2)
		self.assertEqual(seams.gaps(np.array(whole + on, float), np.zeros(3)), {})
		split = [[(0, 0, 0), (2, -3, 0), (1, 0, 0)], [(1, 0, 0), (2, -3, 0), (4, 0, 0)]]
		wall = [[(4, 0, 0), (0, 0, 0), (2, 0, 3)]]   # it has the whole side, and the plate below it still ends at a corner
		back = [[(4, 0, 0), (0, 0, 0), (2, 3, 0)]]   # as has a sheet's other face
		for beside in ([], wall, back):
			self.assertIn((0, 0), seams.gaps(np.array(whole[:1] + split + beside, float), np.zeros(3 + len(beside))))

	def test_parts_apart_or_moving_are_left_alone(self):
		for plates, group in ((self.plates(0.0005), np.zeros(7)), (self.plates(), np.array([0, 0, 1, 1, 1, 1, 1])), (self.plates(), np.array(["hull"] * 2 + ["gun"] * 5))):
			places, _, source = seams.sealed(plates, group)
			np.testing.assert_array_equal(places, plates)
			np.testing.assert_array_equal(source, np.arange(7))


if __name__ == "__main__":
	unittest.main()
