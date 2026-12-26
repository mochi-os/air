# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_shading.py
import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shading  # noqa: E402


class UnburiedTest(unittest.TestCase):
	def test_the_skin_beside_a_fittings_foot_keeps_its_shade(self):
		# a skin 40 texels wide, black from the 20th where a fitting stands on it; under it on the sheet another part's paler island, and right of it a far part of the same
		texel = 0.001
		row, column = np.mgrid[0:30, 0:60]
		where = np.stack([column * texel, row * texel, np.zeros(row.shape)], -1)
		where[:, 40:] += 1.0
		part, shade = np.ones(row.shape, int), np.full(row.shape, 0.6)
		shade[:20, 19], shade[:20, 20:40], shade[:20, 40:] = 0.3, 0.0, 0.9
		part[20:], shade[20:] = 2, 0.95
		shade[5, 5] = 0.3   # a crease of its own, no fitting near it
		out = shading.unburied(shade, where, part, texel)
		np.testing.assert_allclose(out[:20, 19:22], 0.6, atol=1e-9)
		np.testing.assert_array_equal(out[:20, 23:40], 0.0)
		self.assertEqual(out[5, 5], 0.3)
		np.testing.assert_array_equal(out[20:], shade[20:])
		np.testing.assert_array_equal(out[:20, 40:], 0.9)


class SettledTest(unittest.TestCase):
	def test_the_grain_goes_and_a_shadows_edge_stays(self):
		# a skin 0.8 light and 0.3 dark past the 30th column, both speckled as 32 rays leave them, a far part of it at the 60th and another part under the 40th row, clean
		texel, rays = 0.001, 32
		row, column = np.mgrid[0:60, 0:90]
		where = np.stack([column * texel, row * texel, np.zeros(row.shape)], -1)
		where[:, 60:] += 1.0
		part, clean = np.ones(row.shape, int), np.where(column < 30, 0.8, 0.3)
		clean[:, 60:], clean[40:], part[40:] = 0.36, 0.86, 2
		shade = clean + np.random.default_rng(1).normal(0, 1, row.shape) * np.sqrt(clean * (1 - clean) / rays) * 0.5 * ((column < 60) & (row < 40))
		out = shading.settled(shade, where, part, texel, rays)
		off = out - clean
		for some in (np.s_[2:38, 2:28], np.s_[2:38, 32:58]):
			self.assertLess(off[some].std(), 0.4 * (shade - clean)[some].std())
		self.assertLess(np.abs(off[:40, 28:32].mean(0)).max(), 0.02)
		np.testing.assert_allclose(out[40:], 0.86, atol=1e-9)
		np.testing.assert_allclose(out[:40, 60:], 0.36, atol=1e-9)
		self.assertLess(abs(off[:40, :60].mean()), 0.003)
		light = np.minimum(0.985 + (shade - clean), 1.0)   # nearly open sky, whose grain is cut off at 1
		self.assertLess(shading.settled(light, where, part, texel, rays)[2:38, 2:28].max(), 0.995)


if __name__ == "__main__":
	unittest.main()
