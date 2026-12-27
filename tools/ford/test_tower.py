#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Tests of tower.py on the Ford's own island: python3 test_tower.py"""
import copy, json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tower  # noqa: E402
from test_mast import faces, volume, within  # noqa: E402

ISLAND = json.loads((HERE / "facts.json").read_text())["layout"]["island"]
TOWER = ISLAND["tower"]


def off(q, face):
	# How far a point stands from a flat face given by its corners
	corners = [np.array(p, float) for p in face]
	best = math.inf
	for b, c in zip(corners[1:], corners[2:]):
		a, u, v, w = corners[0], b - corners[0], c - corners[0], np.array(q, float) - corners[0]
		grid = [[u @ u, u @ v], [u @ v, v @ v]]
		if np.linalg.det(grid) > 1e-9:
			s, t = np.linalg.solve(grid, [w @ u, w @ v])
			if s >= 0 and t >= 0 and s + t <= 1:
				best = min(best, np.linalg.norm(w - u * s - v * t))
		for p, r in ((a, b), (b, c), (c, a)):
			d = r - p
			t = min(1, max(0, (np.array(q) - p) @ d / max(d @ d, 1e-12)))
			best = min(best, np.linalg.norm(np.array(q) - p - d * t))
	return best


class TowerTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.body, cls.fittings = tower.parts(TOWER)
		cls.plating = [f for p in cls.body if p["kind"] == "solid" for f in faces(p)]
		cls.decks = [(d["top"], d["outline"]) for d in TOWER["decks"]] + [(b["rings"][0][0], b["rings"][0][1]) for b in TOWER["blocks"]] + [(v["floor"], v["glass"] + v["back"]) for v in TOWER["levels"]]

	def carried(self, q, reach):
		return min(off(q, f) for f in self.plating) < reach

	def test_every_solid_encloses_something(self):
		solids = [p for p in self.body + self.fittings if p["kind"] == "solid"]
		self.assertGreater(len(solids), 1000)
		for p in solids:
			self.assertEqual(len({len(r) for r in p["rings"]}), 1)
			self.assertGreater(volume(p), 1e-6, p["rings"][0][:2])

	def test_glass_leans_out_and_stands_in_its_wall(self):
		# every pane wider at its head than its foot is out from the island's
		# middle by its level's lean, between the sill and the roof, half way
		# into its wall
		panes = [p for p in self.fittings if p["kind"] == "pane"]
		self.assertEqual(len(panes), len(tower.windows(TOWER)))
		for p in panes:
			foot, head = (np.mean(p["corners"][k:k + 2], axis=0) for k in (0, 2))
			v = next(v for v in TOWER["levels"] if v["sill"] < foot[1] < head[1] < v["roof"])
			out = np.array([p["outward"][0], p["outward"][2]]) / math.hypot(p["outward"][0], p["outward"][2])
			self.assertAlmostEqual(float((head - foot)[[0, 2]] @ out) / (head - foot)[1], v["lean"], delta=0.01)
			self.assertLess(p["outward"][1], 0)   # it looks down
			for q in p["corners"]:
				self.assertTrue(self.carried(q, 0.09), q)

	def test_every_run_faces_out_of_its_room(self):
		# a wing's inner side too, which faces back past the island's middle
		for v in TOWER["levels"]:
			room = [list(p) for p in v["glass"] + v["back"]]
			for a, b, n in zip(v["glass"], v["glass"][1:], tower.outward([np.array(p, float) for p in v["glass"]], TOWER["middle"])):
				middle = (np.array(a) + b) / 2
				self.assertEqual([within(middle + n * s, room) for s in (0.1, -0.1)], [False, True], (v["name"], a))

	def test_chairs_stand_inside_their_rooms(self):
		for v in TOWER["levels"]:
			room = tower.outset(v["glass"], -tower.WALL, TOWER["middle"]) + [list(p) for p in v["back"]]
			for c in v.get("chairs", []):
				for p in tower.chair(c[0], v["floor"], c[1], c[2])[1:]:
					for q in (q for r in p["rings"] for q in r):
						self.assertTrue(within((q[0], q[2]), [list(r) for r in room]), (v["name"], c))

	def test_a_run_without_mullions_has_no_pane(self):
		t = copy.deepcopy(TOWER)
		v = next(v for v in t["levels"] if [] in v["mullions"])
		many = len(tower.windows(t))
		v["mullions"][v["mullions"].index([])] = None
		self.assertEqual(many - len(tower.windows(t)), 1)

	def test_rain_runs_off_every_sill(self):
		for w in tower.windows(TOWER):
			a, b, c, d = w["corners"]
			self.assertAlmostEqual(a[1], b[1])
			self.assertGreater(min(c[1], d[1]), a[1] + 0.5)

	def test_railings_and_chains_stand_on_their_decks(self):
		# (the starboard lookout's on the low curb round it)
		for r in TOWER["railings"] + TOWER["chains"]:
			floors = [o for top, o in self.decks if abs(top - r["deck"]) < 0.12]
			for x, z in r["path"]:
				self.assertTrue(any(within((x, z), o, 0.16) for o in floors), (x, r["deck"], z))

	def test_bulwarks_stand_on_the_edge_of_a_deck(self):
		for w in TOWER["walls"]:
			floors = [o for top, o in self.decks if w["bottom"] - 0.1 < top < w["bottom"] + 1.2]
			for x, z in w["line"]:
				self.assertTrue(any(within((x, z), o, 0.16) for o in floors), (w["name"], x, z))

	def test_what_hangs_on_a_wall_touches_it(self):
		# the radar faces' frames, the shelves and the litters' hooks
		for a in TOWER["arrays"]:
			for q in a["frame"]:
				self.assertTrue(self.carried(q, 0.1), (a["name"], q))
		for kind in ("shelves", "litters"):
			for b in TOWER[kind]:
				self.assertTrue(self.carried(b.get("at") or b["foot"], 0.05), (kind, b))


if __name__ == "__main__":
	unittest.main()
