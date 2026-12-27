# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests edge.py, the antenna house on the starboard deck edge, on the Ford's
# own layout.
#
# usage: python3 -I test_edge.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge  # noqa: E402
from test_mast import volume, within  # noqa: E402

LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
SPEC, DECK = LAYOUT["antenna_house"], LAYOUT["deck"]["height"]


class EdgeTest(unittest.TestCase):
	def test_every_solid_encloses_something(self):
		solids = [p for p in edge.antenna_house(SPEC, DECK) if p["kind"] == "solid"]
		self.assertGreater(len(solids), 8)
		for p in solids:
			self.assertEqual(len({len(r) for r in p["rings"]}), 1)
			self.assertGreater(volume(p), 1e-5, p["rings"][0][:2])

	def test_rounded_keeps_its_sides(self):
		# a square's corners rounded: its sides where they were, its corners
		# `radius` round, one given its own left sharp
		square = [[0, 0, 0], [4, 0], [4, 3], [0, 3]]
		out = np.array(edge.rounded(square, 0.5))
		np.testing.assert_allclose([out.min(0), out.max(0)], [[0, 0], [4, 3]], atol=1e-9)
		self.assertIn([0, 0], out.tolist())
		centre = np.array([3.5, 0.5])
		near = out[(out[:, 0] > 3.5 - 1e-9) & (out[:, 1] < 0.5 + 1e-9)]
		np.testing.assert_allclose(np.linalg.norm(near - centre, axis=1), 0.5, atol=1e-9)
		with self.assertRaises(AssertionError):
			edge.rounded([[0, 0], [1, 0], [1, 1], [0, 1]], 0.8)

	def test_all_stands_on_the_platform(self):
		p = SPEC["platform"]
		for key in ("drum", "dome"):
			self.assertTrue(within(SPEC[key]["centre"], p["outline"]), key)
		x, y, z = SPEC["whip"]["foot"]
		self.assertTrue(within((x, z), p["outline"]))
		for x, z in p["railing"]:
			self.assertTrue(within((x, z), p["outline"]), (x, z))
		self.assertAlmostEqual(p["top"] - p["thickness"], SPEC["house"]["top"], places=6)   # it lies on the house's roof

	def test_brackets_are_pierced(self):
		b = SPEC["brackets"]
		plates = [p for p in edge.brackets(b, 37.6, 22.65) if p["kind"] == "pierced"]
		self.assertEqual(len(plates), 2)
		for p in plates:
			for q in p["holes"][0]:
				self.assertTrue(within(q, p["points"]), q)

	def test_wall_shows_its_slots(self):
		w = SPEC["wall"]
		face = edge.wall(w, DECK)[0]
		self.assertEqual(len(face["holes"]), len(w["slots"]))
		for hole, (a, b) in zip(face["holes"], w["slots"]):
			h = np.array(hole)
			np.testing.assert_allclose([h[:, 0].min(), h[:, 0].max(), h[:, 1].min(), h[:, 1].max()], [a, b, *w["slot"]], atol=1e-9)


if __name__ == "__main__":
	unittest.main()
