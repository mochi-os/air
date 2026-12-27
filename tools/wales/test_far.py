# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The distant model's colours: usage: python3 -B test_far.py
import inspect
import io
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import far


def picture(texels):
	held = io.BytesIO()
	Image.fromarray(texels).save(held, "PNG")
	return held.getvalue()


class Colours(unittest.TestCase):
	def test_a_lift_takes_its_whole_paint_not_its_borders(self):
		# a sheet black but for a white border a 16th of its width, on a square lift of two triangles
		sheet = np.zeros((512, 512, 3), np.uint8)
		sheet[:32] = sheet[-32:] = sheet[:, :32] = sheet[:, -32:] = 255
		paint = far.fujian.ford.Paint({}, picture(sheet))
		uv, triangles = np.array([[0.01, 0.01], [0.99, 0.01], [0.99, 0.99], [0.01, 0.99]]), np.array([[0, 1, 2], [0, 2, 3]])
		self.assertGreater(paint.colour(uv)[0].min(), 0.99, "at its corners it is white")
		self.assertLess(np.abs(far.fujian.ford.spread(paint, uv, triangles)[:, :3] - (1 - (14 / 16) ** 2)).max(), 0.06)

	def test_whole_paints_are_asked_for(self):
		self.assertEqual(inspect.getsource(far.main).count("whole=True"), 1, "the far model is coloured by the corners")

	def test_the_occlusion_goes_beside_the_colours_not_into_them(self):
		# white all over, its left half shut off from the sky: the engine takes that off the sky's light alone (engine.ts ship_occlude)
		shade = np.full((64, 64, 3), 255, np.uint8)
		shade[:, :32] = 51
		uv = np.array([[0.1, 0.1], [0.4, 0.1], [0.1, 0.9], [0.6, 0.1], [0.9, 0.1], [0.9, 0.9]])
		paint, triangles = far.ford.Paint({}, picture(np.full((64, 64, 3), 255, np.uint8)), picture(shade)), np.array([[0, 1, 2], [3, 4, 5]])
		for made in (paint.colour(uv)[0], far.ford.spread(paint, uv, triangles)):
			np.testing.assert_allclose(made, [[1, 1, 1, 0.2]] * 3 + [[1, 1, 1, 1]] * 3, atol=1e-6)
		np.testing.assert_allclose(far.ford.Paint({}, None).colour(uv)[0], [[1, 1, 1, 1]] * 6)   # a paint without a sheet stands open

	def test_a_sheet_read_at_half_its_size_keeps_its_light(self):
		sheet = np.random.default_rng(1).integers(0, 256, (64, 128, 3)).astype(np.uint8)
		light = far.fujian.ford.linear(sheet / 255)
		made = far.fujian.ford.linear(np.asarray(Image.open(io.BytesIO(far.halved(picture(sheet), 64))), float) / 255)
		self.assertEqual(made.shape, (32, 64, 3))
		self.assertLess(np.abs(made - light.reshape(32, 2, 64, 2, 3).mean((1, 3))).max(), 0.005)

	def test_a_small_sheet_and_one_with_holes_are_read_as_they_are(self):
		for texels, wide in ((np.zeros((64, 64, 3), np.uint8), 64), (np.zeros((64, 64, 4), np.uint8), 32)):
			held = picture(texels)
			self.assertIs(far.halved(held, wide), held)


if __name__ == "__main__":
	unittest.main()
