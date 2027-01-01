# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checker's own parts, the atlas's search, and the facts it reads. That each
# of a pod's sizes put wrong fails its own rows is test_build.py's, on models
# Blender builds so.
#
# usage: python3 -I test_check.py
import json, math, re, sys, unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import check  # noqa: E402
from test_verify import guess_counts  # noqa: E402


class PartsTest(unittest.TestCase):
	def test_a_ray_finds_the_nearest_face_from_either_side_and_nothing_behind_it(self):
		wall = lambda x: [[x, -1, -1], [x, 1, -1], [x, 0, 1]]
		tris = np.array([wall(3.0), wall(2.0)])
		for each in (tris, tris[:, ::-1]):
			np.testing.assert_allclose(check.shot([(0, 0, 0), (0, 5, 0), (2.5, 0, 0), (4, 0, 0)], [(1, 0, 0)] * 4, each), [2, math.inf, 0.5, math.inf])

	def test_degrees_between_two_directions(self):
		self.assertAlmostEqual(check.between_ways((1, 0, 0), (0, 2, 0)), 90)
		self.assertAlmostEqual(check.between_ways((1, 0, 0), (1, 1e-4, 0)), math.degrees(1e-4), places=9)   # where a cosine reads none
		self.assertAlmostEqual(check.between_ways((1, 0, 0), (-1, 0, 0)), 180)

	def test_a_window_looks_across_and_up(self):
		np.testing.assert_allclose(check.looks({"across": 90, "up": 0}), (0, 0, 1), atol=1e-12)
		np.testing.assert_allclose(check.looks({"across": 0, "up": 30}), (math.cos(math.pi / 6), 0.5, 0), atol=1e-12)

	def test_nothing_measured_is_a_failure(self):
		row = {"expected": 1.0, "tolerance": 0.1}
		self.assertEqual([check.failed({**row, "measured": m}) for m in (1.05, 1.2, math.nan, math.inf)], [False, True, True, True])


class FactsTest(unittest.TestCase):
	def test_every_fact_is_measured_or_exempt(self):
		cited = check.leaves(check.FACTS["litening"], "litening")
		rows = [{"fact": name} for name in cited if name not in check.EXEMPT]
		self.assertEqual(check.unaccounted(rows), [])
		self.assertEqual(check.unaccounted(rows[1:]), [rows[0]["fact"]])

	def test_every_exemption_names_a_fact(self):
		self.assertEqual(set(check.EXEMPT) - set(check.leaves(check.FACTS["litening"], "litening")), set())

	def test_every_guess_is_in_the_ledger(self):
		# any facts.json text saying it guesses is in check.GUESSES with what
		# was guessed and why, and every entry there names a text that still
		# says it, with as many guesses as it holds
		self.assertEqual(guess_counts(check.FACTS), {path: count for path, (count, _) in check.GUESSES.items()})

	def test_every_source_is_in_the_manifest(self):
		# each source an entry names, and each photo its text does, is a
		# reference fetch.py can bring back
		text = (HERE / "facts.json").read_text()
		cited = set(re.findall(r'"source": "([^"]+)"', text)) - {"photo match", "layout"} | set(re.findall(r"\b(?:dvids|commons-)\w+", text))
		self.assertGreater(len(cited), 8)
		self.assertEqual(cited - {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}, set())

	def test_no_key_repeats(self):
		# the second of two keys alike shadows the first silently
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		json.loads((HERE / "facts.json").read_text(), object_pairs_hook=once)


class AtlasTest(unittest.TestCase):
	# Flat squares of a model an inch across each, laid in a 64-texel atlas

	def square(self, x0, y0, x1, y1, at=0.0):
		# two triangles with their corners' places (metres) and texels
		corners = [((x, y), (at + (x - x0) * 0.001, (y - y0) * 0.001, 0.0)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
		return [[corners[i] for i in triangle] for triangle in ((0, 1, 2), (0, 2, 3))]

	def faults(self, *squares, glass=()):
		meshes, uvs = [], []
		for faces, material in [([f for s in squares for f in s], "paint")] + [(s, "glass") for s in glass]:
			meshes.append((np.array([[c[1] for c in face] for face in faces], float), material))
			uvs.append(np.array([[c[0] for c in face] for face in faces], float) / 64)
		rows = []
		sheet = SimpleNamespace(model=SimpleNamespace(meshes=[meshes], uvs=[uvs]), result=lambda fact, what, expected, measured, *rest: rows.append(measured))
		check.atlas(sheet, 64)
		return tuple(rows)   # faces reading another's paint, texels crossed, cm2 wearing another place's

	def test_islands_standing_clear_pass(self):
		self.assertEqual(self.faults(self.square(10, 10, 20, 20), self.square(25, 10, 35, 20, 1.0)), (0, 0, 0))

	def test_islands_side_by_side_fail(self):
		faces, crossed, twice = self.faults(self.square(10, 10, 20.2, 20), self.square(20.4, 10, 30, 20, 1.0))
		self.assertGreater(faces, 0)
		self.assertEqual((crossed, twice), (0, 0))

	def test_islands_one_over_the_other_fail(self):
		faces, crossed, twice = self.faults(self.square(10, 10, 20, 20), self.square(15, 10, 25, 20, 1.0))
		self.assertGreater(faces, 0)
		self.assertEqual(crossed, 50)
		self.assertGreater(twice, 0.5)

	def test_an_island_lying_over_itself_fails(self):
		# the sheet runs out to 30 and folds back over what it has laid, its last square standing up off the model
		back = [[((30, 10), (0.02, 0.0, 0.0)), ((20, 10), (0.02, 0.0, 0.01)), ((20, 20), (0.02, 0.01, 0.01))], [((30, 10), (0.02, 0.0, 0.0)), ((20, 20), (0.02, 0.01, 0.01)), ((30, 20), (0.02, 0.01, 0.0))]]
		faces, crossed, twice = self.faults(self.square(10, 10, 30, 20), back)
		self.assertEqual((faces, crossed), (0, 0))
		self.assertGreater(twice, 0.5)

	def test_faces_joined_on_the_model_and_the_atlas_are_one_island(self):
		self.assertEqual(self.faults(self.square(10, 10, 20.2, 20), self.square(20.2, 10, 30, 20, 0.0102)), (0, 0, 0))

	def test_an_island_holding_no_texels_middle_fails(self):
		self.assertEqual(self.faults(self.square(10, 10, 20, 20), self.square(40.6, 40, 40.9, 60, 1.0))[0], 2)

	def test_a_pane_wears_no_paint_and_may_lie_anywhere(self):
		self.assertEqual(self.faults(self.square(10, 10, 20, 20), glass=[self.square(15, 10, 25, 20, 1.0)]), (0, 0, 0))


if __name__ == "__main__":
	unittest.main()
