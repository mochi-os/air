# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""The MS33558C tracer's steps on glyphs drawn here with known centrelines, and the face it wrote."""
import json, math, sys, unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ms33558 as M  # noqa: E402

FACE = Path(__file__).resolve().parent.parent / "web/src/assets/ms33558.json"
HALF = 6.0


def ink(lines, size=(120, 120), half=HALF, joints="mitre"):
	"""A mask of the lines drawn at the half width: round ends, and square (mitred) or round joints"""
	im = Image.new("L", size, 0); d = ImageDraw.Draw(im)
	for p in lines:
		d.line([tuple(v) for v in p], fill=255, width=int(2 * half))
		for v in (p[0], p[-1]):
			d.ellipse([v[0] - half, v[1] - half, v[0] + half, v[1] + half], fill=255)
		for v in p[1:-1]:
			if joints == "mitre":
				d.rectangle([v[0] - half, v[1] - half, v[0] + half, v[1] + half], fill=255)
			else:
				d.ellipse([v[0] - half, v[1] - half, v[0] + half, v[1] + half], fill=255)
	return np.array(im) > 127


def trace(mask, height):
	paths = [[(x, y) for y, x in p] for p in M.skeleton(mask, height)]
	return M.strokes(paths, mask, HALF)


def nearest(strokes, point):
	return min(float(np.linalg.norm(np.asarray(v) - point)) for p in strokes for v in p)


class Tracing(unittest.TestCase):
	def test_a_t_splits_into_three_strokes_whose_free_ends_reach_the_ink_less_a_half_width(self):
		mask = ink([[(20, 20), (100, 20)], [(60, 20), (60, 100)]])
		out = trace(mask, 80)
		self.assertEqual(len(out), 3)
		for end in ((20, 20), (100, 20), (60, 100)):
			self.assertLess(nearest(out, np.array(end)), 1.5, end)
		self.assertLess(nearest(out, np.array((60, 20))), 2.0, "the junction")

	def test_a_right_angle_the_skeleton_rounds_is_put_back_at_its_strokes_meeting(self):
		mask = ink([[(30, 20), (30, 100), (100, 100)]])
		out = trace(mask, 80)
		self.assertEqual(len(out), 1)
		corner = min(out[0], key=lambda v: np.linalg.norm(v - (30, 100)))
		self.assertLess(float(np.linalg.norm(corner - (30, 100))), 1.5)

	def test_a_stub_at_an_acute_junction_carries_its_strokes_to_the_corner(self):
		# an N's top-left: an upright and a diagonal leaving the same top end
		mask = ink([[(30, 100), (30, 20), (90, 100)]], joints="round")
		out = trace(mask, 80)
		self.assertLess(nearest(out, np.array((30, 20))), 2.0)
		self.assertTrue(all(M.length(p) > 40 for p in out), [M.length(p) for p in out])


class Drawing(unittest.TestCase):
	def test_a_right_angle_is_mitred_square(self):
		cover = M.draw([[(30, 20), (30, 90), (90, 90)]], HALF, (120, 120), scale=4)
		self.assertGreater(cover[95, 25], 0.9, "the outer corner's square")
		self.assertGreater(cover[90, 30], 0.9)

	def test_an_acute_angle_past_the_limit_is_rounded(self):
		# 30 deg between the strokes: the mitre would reach 1 / sin 15 deg = 3.9 half widths out
		a = math.radians(15)
		v = np.array([60.0, 90.0]); up = np.array([0.0, -1.0])
		left = v + 60 * np.array([-math.sin(a), -math.cos(a)]); right = v + 60 * np.array([math.sin(a), -math.cos(a)])
		cover = M.draw([[tuple(left), tuple(v), tuple(right)]], HALF, (120, 120), scale=4)
		tip = v - up * HALF * 2.5   # beyond the round cap, inside a mitre
		self.assertLess(cover[int(round(tip[1])), int(round(tip[0]))], 0.1)
		self.assertGreater(cover[int(round(v[1] + HALF - 1)), int(round(v[0]))], 0.9, "the round join's own edge")


class Fitting(unittest.TestCase):
	def test_a_stroke_started_off_its_ink_is_moved_onto_it(self):
		mask = M.draw([[(30, 30), (90, 80)]], HALF, (120, 120)) > 0.5
		start = [np.array([(33.0, 27.0), (87.0, 84.0)])]
		out, _ = M.fit(start, HALF, mask.astype(float))
		self.assertLess(float(np.linalg.norm(out[0][0] - (30, 30))), 0.75)
		self.assertLess(float(np.linalg.norm(out[0][1] - (90, 80))), 0.75)

	def test_a_spur_the_ink_does_not_need_is_pruned_and_a_stroke_it_needs_is_kept(self):
		mask = M.draw([[(20, 60), (100, 60)], [(60, 60), (60, 72)]], HALF, (120, 120)).astype(float)
		spur = np.array([(60.0, 60.0), (60.0, 55.0)])   # inside the bar's own width
		strokes = [np.array([(20.0, 60.0), (100.0, 60.0)]), np.array([(60.0, 60.0), (60.0, 72.0)]), spur]
		best = M.cost(strokes, HALF, mask)
		out, _ = M.prune(strokes, HALF, mask, best)
		self.assertEqual(len(out), 2)
		self.assertTrue(any(abs(M.length(p) - 12) < 1.5 for p in out), "the stub the ink draws stays")


class Face(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.face = json.loads(FACE.read_text())

	def test_it_holds_every_letter_and_numeral_and_the_legends_other_characters(self):
		want = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") | set("-/↑↓ ")
		self.assertEqual(set(self.face["glyphs"]), want)
		designed = {c for c, g in self.face["glyphs"].items() if g.get("designed")}
		self.assertEqual(designed, set("-/↑↓"))

	def test_its_stroke_is_one_width_between_the_sheets_note_and_mil_m_18012b_s_letters(self):
		self.assertTrue(0.125 <= self.face["stroke"] <= 0.17, self.face["stroke"])

	def test_each_traced_glyph_draws_its_ink_closely(self):
		for c, g in self.face["glyphs"].items():
			if g.get("designed") or c == " ": continue
			f = g["fit"]
			self.assertLess(f["shape"]["missed"], 0.05, c)
			self.assertLess(f["shape"]["spilled"], 0.06, c)
			self.assertTrue(0.8 < f["weight"] < 1.25, (c, f["weight"]))   # the sheet's own spread of ink weight
			self.assertLess(max(f["missed"], f["spilled"]), 0.12, c)

	def test_each_glyph_lies_in_its_box_and_advances_a_stroke_past_its_ink(self):
		s = self.face["stroke"]
		for c, g in self.face["glyphs"].items():
			self.assertAlmostEqual(g["advance"], g["width"] + (s if c != " " else g["advance"] - g["width"]), 4, c)
			for p in g["strokes"]:
				for x, y in p:
					self.assertTrue(-0.02 <= x - s / 2 and x + s / 2 <= g["width"] + 0.02, (c, x))
					self.assertTrue(-0.12 <= y - s / 2 and y + s / 2 <= 1.03, (c, y))   # Q's tail below the baseline

	def test_the_space_is_a_letter_wide(self):
		widths = sorted(g["width"] for c, g in self.face["glyphs"].items() if c.isalpha() and c not in "IMW")
		self.assertAlmostEqual(self.face["glyphs"][" "]["advance"], widths[len(widths) // 2], delta=0.05)


if __name__ == "__main__":
	unittest.main()
