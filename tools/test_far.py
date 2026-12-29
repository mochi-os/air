#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Tests for far.py: which shapes a store is drawn in at a distance, and what its check of one against the model refuses."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import far  # noqa: E402

GREY = 0.3


def box(low, high):
	"""A closed box's twelve triangles, facing out."""
	low, high = np.array(low, float), np.array(high, float)
	out = []
	for axis in range(3):
		u, v = np.eye(3)[(axis + 1) % 3] * (high - low), np.eye(3)[(axis + 2) % 3] * (high - low)
		for base, one, two in ((low, v, u), (low + np.eye(3)[axis] * (high - low), u, v)):
			out += [[base, base + one, base + one + two], [base, base + one + two, base + two]]
	return np.array(out)


BODY, FIN = box((0, -.15, -.15), (2, .15, .15)), box((1.6, .15, -.01), (2, .45, .01))


def painted(*parts, shade=GREY):
	tris = np.concatenate(parts)
	return tris, np.full((len(tris), 3, 3), shade)


class Shapes(unittest.TestCase):
	def test_a_store_that_never_opens_has_one(self):
		self.assertEqual(far.shapes("gbu38", {"joints": {"hung": {"drive": "hung"}}, "points": {}}), {"gbu38": {}})

	def test_one_that_opens_has_two(self):
		self.assertEqual(far.shapes("gbu12", {"joints": {"wing_1": {"drive": "open"}, "hung": {"drive": "hung"}}, "points": {}}), {"gbu12": {}, "gbu12_open": {"open": 1}})
		self.assertEqual(sorted(far.shapes("lau61", {"points": {"tubes": []}})), ["lau61", "lau61_open"])

	def test_a_pod_is_loaded_with_its_rocket_in_every_tube(self):
		tris, colours = far.loaded_with(painted(FIN), [{"place": [1, 2, 3]}, {"place": [0, 0, -1]}])
		self.assertTrue(np.allclose(tris, np.concatenate([FIN + [1, 2, 3], FIN + [0, 0, -1]])))
		self.assertEqual(colours.shape, tris.shape)
		self.assertEqual([far.ROCKET["lau131"], far.ROCKET["lau131-apkws"]], ["hydra70", "apkws"])     # one launcher, by what it is loaded with

	def test_a_pods_rocket_is_found_finished_or_still_being_made(self):
		with tempfile.TemporaryDirectory() as folder:
			pod, made, finished = (Path(folder) / name for name in ("lau131-new.glb", "apkws-new.glb", "apkws.glb"))
			made.touch()
			self.assertEqual(far.rocket_of("lau131-apkws", pod), made)
			finished.touch()
			self.assertEqual(far.rocket_of("lau131-apkws", str(pod)), finished)

	def test_a_rocket_in_its_tube_is_cut_where_its_outline_and_paint_turn(self):
		turns = np.arange(37) * np.pi / 18
		rim = lambda place, size: np.stack([np.full(37, place), size * np.cos(turns), size * np.sin(turns)], 1)
		tris, colours = [], []
		for start, end, here, there, shade in ((0, 0, 0, .035, .1), (0, 1, .035, .035, .4), (1, 1.1, .035, .035, .8), (1.1, 1.2, .035, .01, .2), (1.2, 1.2, .01, 0, .6)):
			a, b = rim(start, here), rim(end, there)
			tris += [np.stack([a[:-1], a[1:], b[1:]], 1), np.stack([a[:-1], b[1:], b[:-1]], 1)]
			colours += [np.full((72, 3, 3), shade)]
		made, worn = far.turned(np.concatenate(tris), np.concatenate(colours), 3)
		self.assertTrue(far.solid(made))
		self.assertTrue(np.allclose(np.unique(np.round(made[..., 0], 3)), [0, 1, 1.1, 1.2], atol=.004))
		middles = made.mean(1)
		for low, high, shade in ((.1, .9, .4), (1.02, 1.08, .8), (1.12, 1.18, .2)):
			self.assertTrue(np.allclose(worn[(middles[:, 0] > low) & (middles[:, 0] < high)], shade, atol=.01), shade)
		for end, shade in ((0, .1), (1.2, .6)):     # what is seen from behind, and from ahead
			self.assertLess(np.abs(worn[(np.abs(made[..., 0] - end) < 1e-6).all(1)] - shade).max(), .1, end)     # with the rim's own beside it

	def test_a_rocket_has_its_open_one_alone(self):
		self.assertEqual(far.shapes("zuni", {"joints": {"fin_1": {"drive": "open"}, "seal": {"drive": "hung"}}, "points": {}}), {"zuni": {"open": 1}})

	def test_an_open_shape_has_its_store_s_budget(self):
		self.assertEqual(far.budget("bsu86_open"), far.BUDGET["bsu86"])
		self.assertEqual(far.budget("gbu12_open"), far.TRIANGLES)
		self.assertEqual(far.budget("lau61_open"), far.BUDGET["lau61_open"])     # but where it has its own

	def test_a_small_store_is_flooded_on_a_finer_grid(self):
		self.assertEqual(far.grid(BODY), .0075)     # 0.3 m across, on 40 cells
		self.assertEqual(far.grid(box((0, 0, 0), (2, 1, 1))), far.GRID)
		self.assertEqual([far.flood(kind, BODY) for kind in ("gbu12_open", "lau61_open")], [.0075, far.FLOOD["lau61"]])     # and one with thin parts on its own


class Judged(unittest.TestCase):
	def judged(self, tris, colours, name="bomb"):
		return far.judge("bomb", {name: (tris, colours)}, {"bomb": painted(BODY, FIN)})

	def test_passes_the_model_itself(self):
		self.assertEqual(self.judged(*painted(BODY, FIN)), [])

	def test_refuses_one_without_a_fin(self):
		self.assertRegex("".join(self.judged(*painted(BODY))), "of its outline from")

	def test_refuses_one_with_a_part_too_many(self):
		self.assertRegex("".join(self.judged(*painted(BODY, FIN, box((.2, .15, -.01), (.6, .45, .01))))), "of its outline from")

	def test_refuses_a_piece_inside_out_and_an_open_one(self):
		for fin in (FIN[:, ::-1], FIN[2:]):
			self.assertRegex("".join(self.judged(*painted(BODY, fin))), "not closed, or a piece of it inside out")

	def test_lets_an_edge_stand_a_cell_out(self):
		self.assertEqual(self.judged(*painted(BODY, box((1.6, .15, -.015), (2, .45, .015)))), [])

	def test_refuses_another_colour_on_one_side_alone(self):
		tris, colours = painted(BODY, FIN)
		colours[(tris[..., 2] <= -.149).all(1)] = GREY + 2 * far.SHADE
		self.assertRegex("".join(self.judged(tris, colours)), "its colour from")

	def test_sees_no_colour_but_the_nearest_face_s(self):
		core, dark = painted(box((.2, -.1, -.1), (1.8, .1, .1)), shade=0.0)
		tris, colours = painted(BODY, FIN)
		self.assertEqual(self.judged(np.concatenate([tris, core]), np.concatenate([colours, dark])), [])

	def test_counts_a_thin_rim_s_colour_by_its_width(self):
		rims = [box((1.99, *low), (2.001, *high)) for low, high in (((.147, -.15), (.15, .15)), ((-.15, -.15), (-.147, .15)), ((-.147, .147), (.147, .15)), ((-.147, -.15), (.147, -.147)))]
		model = tuple(np.concatenate(pair) for pair in zip(painted(BODY), painted(*rims, shade=0.0)))
		self.assertEqual(far.judge("bomb", {"bomb": painted(BODY)}, {"bomb": model}), [])     # 4% of its end, though every pixel it crosses holds some

	def test_refuses_too_many_triangles_and_none(self):
		many = np.repeat(np.concatenate([BODY, FIN]), 40, 0)
		self.assertRegex("".join(self.judged(many, np.full((len(many), 3, 3), GREY))), "960 triangles")
		self.assertRegex("".join(self.judged(np.zeros((0, 3, 3)), np.zeros((0, 3, 3)))), "0 triangles")

	def test_refuses_a_shape_missing_or_under_another_name(self):
		self.assertEqual(len(self.judged(*painted(BODY, FIN), name="bom")), 1)


if __name__ == "__main__":
	unittest.main()
