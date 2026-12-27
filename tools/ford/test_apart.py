# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""usage: PYTHONPATH=.:.. python3 -B test_apart.py"""
import itertools, sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apart


def box(low, high):
	low, high = np.array(low, float), np.array(high, float)
	places = np.array([[(low, high)[b][k] for k, b in enumerate(bits)] for bits in itertools.product((0, 1), repeat=3)])
	faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
	return places, np.array([t for a, b, c, d in faces for t in ((a, b, c), (a, c, d))])


def run(*boxes, paints=None, still=()):
	places, triangles, start = [], [], 0
	for b in boxes:
		p, t = box(*b)
		places.append(p)
		triangles.append(t + start)
		start += len(p)
	triangles = np.concatenate(triangles)
	piece = apart.pieces(start, np.concatenate([triangles[:, :2], triangles[:, 1:]]))
	paint = np.repeat(np.array(paints or ["grey"] * len(boxes)), 12)
	moves, short = apart.apart(np.concatenate(places), triangles, piece, paint, np.isin(np.arange(start) // 8, still))
	return moves.reshape(-1, 8, 3), short


class ApartTest(unittest.TestCase):
	big, small = ([0, 0, 0], [10, 1, 2]), ([4, 0.5, 1], [4.2, 1, 3])   # tops level at y 1

	def test_boxes_face_out(self):
		p, t = box([0, 0, 0], [1, 2, 3])
		self.assertAlmostEqual(np.einsum("ij,ij->i", p[t[:, 0]], np.cross(p[t[:, 1]], p[t[:, 2]])).sum() / 6, 6)

	def test_the_smaller_goes_in(self):
		for order in (1, -1):
			moves, short = run(*(self.big, self.small)[::order])
			large, little = moves[::order]
			self.assertEqual(short, [])
			self.assertFalse(large.any())
			self.assertFalse(little[[0, 1, 4, 5]].any())   # its foot stays
			np.testing.assert_allclose(little[[2, 3, 6, 7]], [[0, -apart.LEAST, 0]] * 4)

	def test_by_what_its_size_needs(self):
		moves, _ = run(self.big, ([4, 0.5, 1], [5, 1, 3]))   # a metre square
		self.assertAlmostEqual(moves[1].min(), -1.25 * apart.needed(1.0), delta=2e-4)

	def test_another_paint_stands_out(self):
		moves, _ = run(self.big, self.small, paints=["grey", "amber"])
		self.assertAlmostEqual(moves[1].max(), apart.LEAST)
		self.assertEqual(moves[1].min(), 0)

	def test_a_thin_one_goes_whole(self):
		moves, _ = run(self.big, ([4, 0.998, 1], [4.2, 1, 3]))
		np.testing.assert_allclose(moves[1], [[0, -apart.LEAST, 0]] * 8)

	def test_three_deep(self):
		moves, _ = run(self.big, ([4, 0.5, 1], [4.3, 1, 3]), ([4.1, 0.6, 0.5], [4.2, 1, 1.5]))
		self.assertAlmostEqual(moves[2].min(), 2 * moves[1].min())

	def test_left_alone(self):
		for other in (([4, 0.5, 2], [4.2, 1, 3]),   # side by side, touching
				([4, 0.5, 1], [4.2, 0.99, 3]),   # a centimetre under
				([4, 1, 1], [4.2, 2, 3])):   # on it: facing, not alike
			moves, _ = run(self.big, other)
			self.assertFalse(moves.any(), other)

	def test_the_still(self):
		moves, short = run(self.big, self.small, still=[1])
		self.assertFalse(moves[1].any())
		self.assertLess(moves[0].min(), 0)
		moves, short = run(self.big, self.small, still=[0, 1])
		self.assertFalse(moves.any())
		self.assertEqual(len(short), 1)

	def test_turned_any_way(self):
		# the same found whichever way they lie
		rng = np.random.default_rng(3)
		a, ta = box(*self.big)
		b, tb = box(*self.small)
		places, triangles = np.concatenate([a, b]), np.concatenate([ta, tb + 8])
		piece = np.repeat([0, 8], 8)
		for _ in range(60):
			turn = np.linalg.qr(rng.normal(size=(3, 3)))[0]
			turn *= np.sign(np.linalg.det(turn))
			moves, _ = apart.apart(((places @ turn.T) + rng.uniform(-150, 150, 3)).astype(np.float32), triangles, piece, np.zeros(24, int), np.zeros(16, bool))
			np.testing.assert_allclose(moves[8:].min(0), (np.array([[0, -apart.LEAST, 0]]) @ turn.T).clip(max=0)[0], atol=1e-5)
			self.assertFalse(moves[:8].any())


if __name__ == "__main__":
	unittest.main()
