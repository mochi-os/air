# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for check.py: every facts.json entry is measured or exempt, and the
# entries it must account for are found; and every guess is in its ledger.
#
# usage: python3 -I test_check.py
import ast, math, re, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
from test_verify import guess_counts  # noqa: E402


class EntriesTest(unittest.TestCase):
	def test_entries(self):
		facts = {"about": "x", "overall": {"length": {"values": [{"value": 1, "source": "a"}], "use": "u"}, "beam": {"deck": {"value": 2, "source": "a"}}},
			"layout": {"about": "y", "notes": {"deck": "z"}, "deck": {"height": 1}, "markings": [{"name": "m"}]}}
		self.assertEqual(check.entries(facts), ["overall.length", "overall.beam.deck", "layout.deck", "layout.markings"])

	def test_every_fact_is_measured_or_exempt(self):
		# The fact ids check.py measures: the first argument of each result()
		source = (HERE / "check.py").read_text()
		start = source.index("EXEMPT = {")
		source = source[:start] + source[source.index("\n}\n", start) + 3 :]
		measured = set(re.findall(r'result\(\s*"([^"]+)"', source))
		for fact in check.entries(check.FACTS):
			self.assertTrue(fact in measured or fact in check.EXEMPT, f"{fact}: neither measured nor exempt")
		for fact in check.EXEMPT:
			self.assertIn(fact, check.entries(check.FACTS), f"{fact}: exempt but not in facts.json")
			self.assertNotIn(fact, measured, f"{fact}: both measured and exempt")

	def test_every_guess_is_in_the_ledger(self):
		counts = guess_counts(check.FACTS)
		self.assertEqual(sorted(set(counts) - set(check.GUESSES)), [], "says it is guessed, and check.GUESSES has no entry for it")
		self.assertEqual(sorted(set(check.GUESSES) - set(counts)), [], "in check.GUESSES, and no longer says it is guessed")
		self.assertEqual({p: n for p, n in counts.items() if n != check.GUESSES[p][0]}, {}, "holds another number of guesses than its entry covers")

	def test_every_paint_is_one_the_build_knows(self):
		# a part naming another stops the build at that part, long after it
		# started
		tree = ast.parse((HERE / "build.py").read_text())
		colours = next(n.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "COLOURS")
		known, found = {k.value for k in colours.keys}, []

		def walk(o, path):
			if isinstance(o, dict):
				if "kind" in o:
					found.extend((path, o[k]) for k in ("paint", "face", "back") if isinstance(o.get(k), str))
				for k, v in o.items():
					walk(v, f"{path}.{k}")
			elif isinstance(o, list):
				for i, v in enumerate(o):
					walk(v, f"{path}[{i}]")
		walk(check.FACTS["layout"], "layout")
		self.assertGreater(len(found), 100)
		self.assertEqual([(p, c) for p, c in found if c not in known], [])

	def test_unworn(self):
		groups = [{"material": "hull"}, {"material": "rails", "from": "rail"}, {"material": "boot", "from": "boot"}, {"material": "panels", "from": "panel"}]
		self.assertEqual(check.unworn(groups, {"rails": ["sponsons"], "boot": ["hull"], "glass": ["bridge"], "panel": ["hatches"]}), [])
		self.assertEqual(check.unworn(groups, {"rail": ["frames"], "panel": ["hatches", "doors"]}), [("panel", "doors"), ("rail", "frames")])

	def test_area(self):
		self.assertEqual(check.area([[0, 0], [4, 0], [4, 3], [0, 3]]), 12)
		self.assertEqual(check.area([[0, 0], [0, 3], [4, 3], [4, 0]]), 12)

	def test_round_down(self):
		# a deck 10 m wide folding down over two plates, 0.5 m over 2.5 and 0.7
		# over the next 1.0: the deck laid on them passes, a flat one, one that
		# misses the lower fold and one with a hole in it do not
		line = lambda x: 18.0 - (0.0 if x > 3.5 else (3.5 - x) * 0.2 if x > 1.0 else 0.5 + (1.0 - x) * 0.7)
		plates = [[[x, line(x), z] for x, z in ((a, -5), (b, -5), (b, 5), (a, 5))] for a, b in ((0, 1.0), (1.0, 3.5))]
		def deck(height, knots=(0, 1.0, 3.5, 10.0)):
			tris = []
			for a, b in zip(knots, knots[1:]):
				ya, yb = height(a), height(b)
				tris += [[[a, ya, -5], [b, yb, -5], [b, yb, 5]], [[a, ya, -5], [b, yb, 5], [a, ya, 5]]]
			return np.array(tris, float)
		self.assertLess(check.rounding_miss(deck(line), plates), 1e-6)
		self.assertGreater(check.rounding_miss(deck(lambda x: 18.0), plates), 1.0)
		self.assertGreater(check.rounding_miss(deck(line, (0, 3.5, 10.0)), plates), 0.2)   # one plate from the edge to the level deck
		self.assertEqual(check.rounding_miss(deck(line)[1:], plates), np.inf)

	def test_folded(self):
		# which plan points the facts' round-down covers
		deck = check.FACTS["layout"]["deck"]
		points = deck["round"]["points"]
		knuckle, lip = points["bend"], points["apex"]
		middle = [(knuckle[0] + lip[0]) / 2 + 0.3, (knuckle[2] + lip[2]) / 2 + 2]
		self.assertEqual(check.folded(deck, [middle, [0, 0], [lip[0] - 1, lip[2]]]).tolist(), [True, False, False])
		self.assertFalse(check.folded({"round": None}, [middle]).any())

	def test_hits(self):
		# a 10 m triangle on the plane y = 1, met from above and below, within
		# reach only, never by a ray along it; its middle is far from every corner
		tri = np.array([[[0, 1, 0], [10, 1, 0], [0, 1, 10]]], float)
		self.assertTrue(check.hits(tri, [2, 3, 2], [0, -1, 0], 2.5))
		self.assertTrue(check.hits(tri, [2, -1, 2], [0, 1, 0], 2.5))
		self.assertFalse(check.hits(tri, [2, 3, 2], [0, -1, 0], 1.5))
		self.assertFalse(check.hits(tri, [8, 3, 8], [0, -1, 0], 5))
		self.assertFalse(check.hits(tri, [-1, 1, 2], [1, 0, 0], 5))
		self.assertFalse(check.hits(tri, [2, 3, 2], [0, 1, 0], 5))
		# a sloping one (y = x), whose box the rays below overlap: short of it,
		# and pointing away from it
		slope = np.array([[[0, 0, 0], [10, 10, 0], [0, 0, 10]]], float)
		self.assertTrue(check.hits(slope, [2, 6, 2], [0, -1, 0], 5))
		self.assertFalse(check.hits(slope, [2, 6, 2], [0, -1, 0], 3))
		self.assertFalse(check.hits(slope, [2, 6, 2], [0, 1, 0], 5))

	def test_inside(self):
		# an L: its notch is outside, whichever way round the outline runs
		ell = [[0, 0], [4, 0], [4, 1], [1, 1], [1, 4], [0, 4]]
		for outline in (ell, ell[::-1]):
			self.assertTrue(check.inside(outline, 0.5, 3))
			self.assertTrue(check.inside(outline, 3, 0.5))
			self.assertFalse(check.inside(outline, 3, 3))
			self.assertFalse(check.inside(outline, -1, 0.5))


if __name__ == "__main__":
	unittest.main()
