# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests regions.py on made shapes, and that every check in defences.py passes on the built ship and fails on one broken in the way it is there to
# catch: the model's own triangles and ship file, each changed in memory. The build is not in git, so its path is given; without one only the
# made shapes are tested.
#
# usage: python3 -B test_defences.py [ford.glb ford.json]
import copy
import json
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]
import defences  # noqa: E402
import firing  # noqa: E402
import model as verify  # noqa: E402
import regions  # noqa: E402

MODEL, POINTS = None, None
SQUARE = [[0, 0], [10, 0], [10, 10], [0, 10]]


def size(outline):
	return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))) / 2


class Stand(unittest.TestCase):
	# A gun 2 m wide and 3 m tall on a deck 5 m up, beside a wall it stands 0.5 m into
	BODY = np.array([[[1, 5, 0], [0, 5, 1], [-1, 8, 0]], [[0, 8, -1], [0.7, 6, 0.7], [-0.7, 6, -0.7]]], float)

	def region(self, *prisms, pivot=(0, 5.4, 0), bearing=0, body=BODY):
		self.hers = [{"name": "hull", "holds": [], "prisms": [dict(zip(("outline", "bottom", "top"), p)) for p in prisms]}]
		return regions.stand(self.hers, "gun", list(pivot), bearing, body)["prisms"][0]

	def test_it_reaches_from_the_deck_under_it_to_its_top(self):
		deck = ([[-9, -9], [9, -9], [9, 9], [-9, 9]], 0, 5)
		found = self.region(deck)
		self.assertEqual((found["bottom"], found["top"]), (5, 8))
		self.assertAlmostEqual(np.ptp(np.array(found["outline"]), 0).max(), 2 * np.cos(np.pi / 8), places=2)
		self.assertEqual(self.hers[0]["prisms"][0]["outline"], deck[0])
		self.assertEqual(self.region()["bottom"], 5.4 - regions.FOOT)   # on a platform hung outside her

	def test_it_is_as_wide_as_its_body_across_its_bearing(self):
		# a barrel 5 m long points along the bearing, and adds nothing
		barrel = np.array([[[0, 7, 0], [5, 7, 0], [0, 7.1, 0]]], float)
		for bearing, body in ((0, barrel), (90, barrel[:, :, [2, 1, 0]] * np.array([1, 1, -1]))):
			for more in (0, 1):   # whatever number of corners it has
				found = self.region(bearing=bearing, body=np.concatenate([self.BODY] + [body] * (1 + 9 * more)))
				self.assertAlmostEqual(np.ptp(np.array(found["outline"]), 0).max(), 2 * np.cos(np.pi / 8), places=2)

	def test_a_large_one_is_no_wider_than_one_round_puts_out(self):
		found = self.region(body=self.BODY * np.array([4, 1, 4]))
		tall = found["top"] - found["bottom"]
		wide = np.ptp(np.array(found["outline"]), 0).max()
		self.assertGreater(np.pi * defences.LANE ** 2 * wide / (size(found["outline"]) * tall), 1.1 * defences.WRECKED)
		self.assertGreater(wide, 3)

	def test_her_side_gives_up_what_it_stands_in(self):
		wall = ([[0.5, -9], [9, -9], [9, 9], [0.5, 9]], 4, 7)
		found = self.region(wall)
		left = self.hers[0]["prisms"][0]["outline"]
		self.assertLess(size(left), 8.5 * 18)
		self.assertGreater(size(left), 8.5 * 18 - size(found["outline"]) / 2)
		with self.assertRaises(ValueError):   # wholly inside her
			self.region(([[-9, -9], [9, -9], [9, 9], [-9, 9]], 4, 7))


class Parted(unittest.TestCase):
	def test_a_box_across_one_side(self):
		for outline in (SQUARE, SQUARE[::-1]):
			for box in ([[4, -1], [6, -1], [6, 2], [4, 2]], [[4, 2], [6, 2], [6, -1], [4, -1]]):
				rest, piece = regions.parted(outline, box)
				self.assertAlmostEqual(size(rest), 96)
				self.assertAlmostEqual(size(piece), 4)

	def test_a_box_over_a_corner(self):
		rest, piece = regions.parted(SQUARE, [[-1, -1], [2, -1], [2, 3], [-1, 3]])
		self.assertAlmostEqual(size(rest), 94)
		self.assertAlmostEqual(size(piece), 6)

	def test_a_box_clear_of_it(self):
		self.assertEqual(regions.parted(SQUARE, [[20, 20], [22, 20], [22, 22], [20, 22]])[1], None)
		self.assertEqual(regions.without(SQUARE, [[20, 20], [22, 20], [22, 22], [20, 22]]), [SQUARE])

	def test_a_box_across_two_arms(self):
		# a side with two arms, each 1 wide and 4 long, and a box that lies over both, takes their ends, or cuts them through and leaves the ends
		arms = [[0, 0], [10, 0], [10, 5], [7, 5], [7, 9], [6, 9], [6, 5], [4, 5], [4, 9], [3, 9], [3, 5], [0, 5]]
		for outline in (arms, arms[::-1]):
			for low, high, sizes in ((7, 12, [54]), (6, 8, [1, 1, 52]), (4, 8, [1, 1, 44])):
				left = regions.without(outline, [[2, low], [8, low], [8, high], [2, high]])
				self.assertEqual([round(v, 6) for v in sorted(map(size, left))], sizes)
				self.assertFalse(any(regions.firing.inside(o, x, (low + min(high, 9)) / 2) for o in left for x in (3.5, 5, 6.5)))

	def test_a_half(self):
		o = [[0, -3], [10, -3], [10, 5], [0, 5]]
		self.assertAlmostEqual(size(regions.half(o, 1)), 50)
		self.assertAlmostEqual(size(regions.half(o, -1)), 30)
		self.assertIsNone(regions.half([[0, 1], [10, 1], [10, 5]], -1))


class Held(unittest.TestCase):
	LINES = [[-40, 30.0], [-20, 5.0], [0, 20.0], [15, 4.0, 60.0], [30, 3.0]]

	def test_a_cutout_raises_the_lines_it_takes_in_and_stands_one_at_each_end(self):
		found = firing.held(self.LINES, [{"from": -23, "to": 17, "least": 17}])
		self.assertEqual(found, [[-40, 30.0], [-23, 17.0], [-20, 17.0], [0, 20.0], [15, 17.0, 60.0], [17, 17.0, 60.0], [30, 3.0]])

	def test_without_one_they_stay(self):
		self.assertEqual(firing.held(self.LINES, []), self.LINES)
		self.assertEqual(self.LINES[1], [-20, 5.0])

	def test_the_ship_file_the_game_reads_holds_hers(self):
		path = HERE.parents[1] / "web/src/assets/ford.json"
		if not path.exists():
			self.skipTest("the ship file is not beside the tools")
		clear = {m["name"]: m["clear"] for m in json.loads(path.read_text())["mounts"]}
		cutouts = {m["name"]: m["cutouts"] for m in defences.L["weapons"]["mounts"] if "cutouts" in m}
		self.assertIn("launcher_port_aft", cutouts)
		for name, spared in cutouts.items():
			self.assertEqual(firing.held(clear[name], spared), clear[name])


class Faces(unittest.TestCase):
	def test_looks_away_from_the_island(self):
		corners = [np.array(q, float) for q in ((5, 0, -1), (5, 0, 1), (4, 2, 1), (4, 2, -1))]
		for turned in (corners, [corners[k] for k in (1, 0, 3, 2)]):
			centre, normal, width, height = regions.looking(turned, (0, 1, 0))
			self.assertGreater(normal[0], 0.8)
			self.assertGreater(normal[1], 0.4)
			self.assertAlmostEqual(width, 2)
			self.assertAlmostEqual(height, 5**0.5)
			np.testing.assert_allclose(centre, (4.5, 1, 0))


class Facts(unittest.TestCase):
	def test_the_hulls_rows_meet_and_part_none(self):
		# her rows fill her from the keel to the flight deck along her whole length, none over another
		rows = defences.L["regions"]["hull"]
		for x in np.arange(-162, 166, 1.7):
			for y in np.arange(-11.9, 18.2, 0.37):
				self.assertEqual(sum(x0 < x < x1 and y0 < y < y1 for _, x0, x1, y0, y1, _ in rows), 1, (x, y))

	def test_her_landing_aids_stand_on_the_mast(self):
		# their region begins where the mast's ends and takes in the whole antenna, its disc's rim and the pole's boxes with it
		mast = defences.L["island"]["mast"]["masthead"]
		found, = regions.aids(defences.L)
		pole, head = found["prisms"]
		self.assertEqual(found["holds"], ["aids"])
		self.assertEqual((pole["bottom"], pole["top"]), (mast["foot"], head["bottom"]))
		self.assertGreater(head["top"], mast["top"] + mast["drum"]["disc"])
		for k in range(16):
			x, z = mast["drum"]["x"] + mast["drum"]["plate"] * np.cos(k * np.pi / 8), mast["drum"]["z"] + mast["drum"]["plate"] * np.sin(k * np.pi / 8)
			self.assertTrue(regions.firing.inside(head["outline"], x, z), (x, z))
		self.assertEqual(regions.aids({"island": {}}), [])

	def test_every_bound_is_a_level(self):
		levels = defences.L["regions"]["levels"]
		for name, _, _, y0, y1, _ in defences.L["regions"]["hull"]:
			self.assertIn(y0, levels, name)
			self.assertIn(y1, levels, name)


class Broken(unittest.TestCase):
	# Each case: the check, what to break, and the words of the rows that must then fail
	def setUp(self):
		self.ship = defences.ship(MODEL, copy.deepcopy(POINTS))
		self.points = self.ship.points

	def named(self, name):
		return next(r for r in self.points["regions"] if r["name"] == name)

	def breaks(self, name, words):
		found = [what for what, good, _ in defences.CHECKS[name](self.ship) if not good]
		self.assertTrue([w for w in found if words in w], f"{words!r} not among {found}")

	def edits(self, name, *cases):
		for edit, words in cases:
			with self.subTest(f"{edit.__name__}: {words}"):
				self.setUp()
				edit(self.points)
				self.breaks(name, words)

	def test_names_and_hinges(self):
		def lost(p): del p["joints"]["cannon_aft_train"]
		def moved(p): p["mounts"][0]["trunnion"][1] += 0.05
		def unrested(p): p["joints"]["cannon_aft_train"]["keys"] = [[0, 0.5], [1, 6.5]]
		self.edits("nodes", (lost, "joints named"), (moved, "hinges where"), (unrested, "keys rest"))

	def test_what_turns_under_water(self):
		def lost(s): del s.below["rudder_port"]
		def backward(s): s.below["propeller_port_inner_turn"]["keys"][1][1] *= -1
		def still(s): s.below["propeller_starboard_outer_turn"]["rate"] = 0
		def aside(s): s.place["propeller_starboard_outer_turn"] = s.place["propeller_starboard_outer_turn"] + (0, 0, 0.1)
		def narrow(s): s.points["hull"]["screws"]["diameter"] = 6.2
		def wrong(s): s.below["rudder_starboard"]["axis"] = [0, 1, 0]
		def low(s): s.place["rudder_port"] = s.place["rudder_port"] - (0, 1.5, 0)
		self.assertFalse([what for what, good, _ in defences.CHECKS["below"](self.ship) if not good])
		for edit, words in ((lost, "has its joint"), (backward, "drive the water aft"), (backward, "outward over the top"), (still, "at a rate"), (aside, "as far out"), (narrow, "as wide"), (wrong, "to port"), (low, "close under")):
			with self.subTest(f"{edit.__name__}: {words}"):
				self.setUp()
				edit(self.ship)
				self.breaks("below", words)

	def test_muzzles(self):
		self.points["mounts"] = [m for m in self.points["mounts"] if m["name"] == "gun_port"]
		self.points["mounts"][0]["muzzles"][0][0] -= 0.4
		self.breaks("muzzles", "barrels' ends")
		self.setUp()
		self.points["mounts"] = [m for m in self.points["mounts"] if m["name"] == "gun_port"]
		joint = self.points["joints"]["gun_port_elevation"]
		joint["axis"] = [-a for a in joint["axis"]]
		self.breaks("muzzles", "follow the joints")

	def test_lines_of_fire(self):
		self.points["mounts"] = [m for m in self.points["mounts"] if m["name"] == "cannon_aft"]
		m = self.points["mounts"][0]
		m["clear"] += [[0, 5.0]]
		self.breaks("clear", "free along every line")
		self.setUp()
		self.points["mounts"] = [m for m in self.points["mounts"] if m["name"] == "cannon_aft"]
		m = self.points["mounts"][0]
		m["clear"] = [[b, 45.0] for b, _ in m["clear"] if 150 <= b <= 180]
		self.breaks("clear", "no line held higher")
		self.setUp()
		self.points["mounts"] = [m for m in self.points["mounts"] if m["name"] == "launcher_port_aft"]
		self.ship = defences.ship(MODEL, self.points)
		self.ship.held = {}   # the cutout over the parked F-35C, read as a line of her own
		self.breaks("clear", "no line held higher")

	def test_arrays(self):
		def only(p): p["arrays"] = [a for a in p["arrays"] if a["name"] == "array_large_forward"]
		def off(p): only(p); a = p["arrays"][0]; a["centre"] = (np.array(a["centre"]) + np.array(a["normal"]) * 0.1).tolist()
		def tall(p): only(p); p["arrays"][0]["height"] += 2   # past the bolts round it, which lie in its plane 0.6 m out
		def blind(p): only(p); p["arrays"][0]["clear"] = [[0, -60.0]]
		self.edits("arrays", (off, "on its face"), (tall, "as large as"), (blind, "sees along"))

	def test_regions(self):
		def crossing(p): self.named("hangar")["prisms"][2]["bottom"] -= 3
		def lost(p): p["regions"] = [r for r in p["regions"] if r["name"] != "hangar"]
		def twice(p): p["regions"][0]["holds"].append("cannon_aft")
		def outside(p): p["mounts"][0]["pivot"][0] += 60
		def shared(p): self.named("array_large_port")["holds"].append("steering")
		def copied(p): p["regions"][1]["name"] = p["regions"][0]["name"]
		def wordless(p): self.named("arresting")["holds"].remove("arresting")
		def blind(p): p["regions"] = [r for r in p["regions"] if r["name"] != "aids"]
		def sunk(p): self.named("aids")["prisms"][0]["bottom"] -= 1
		self.edits("regions", (crossing, "regions apart"), (lost, "her plating within them"), (lost, "held, and once"), (twice, "held, and once"), (outside, "inside the region"), (shared, "alone in its region"), (copied, "named once"), (wordless, "held, and once"), (blind, "held, and once"), (sunk, "regions apart"))

	def test_each_mount_alone(self):
		def shared(p): self.named("gun_port")["holds"].append("cannon_aft")
		def hers(p): p["regions"].remove(self.named("cannon_port")); self.named("hangar")["holds"].append("cannon_port")
		def large(p): self.named("launcher_port_aft")["prisms"][0]["bottom"] -= 12
		self.assertFalse([what for what, good, _ in defences.CHECKS["apart"](self.ship) if not good])
		self.edits("apart", (shared, "gun_port:"), (hers, "cannon_port:"), (large, "launcher_port_aft:"))

	def test_tight(self):
		def short(p): p["hull"]["tight"] = p["hull"]["tight"][:-2]
		def crossed(p): p["hull"]["tight"][3][0] = p["hull"]["tight"][6][0]
		def low(p): p["hull"]["tight"] = [[x, y - 4] for x, y in p["hull"]["tight"]]
		def high(p): p["hull"]["tight"] = [[x, 16.5] for x, _ in p["hull"]["tight"]]
		self.edits("tight", (short, "whole length"), (crossed, "whole length"), (low, "whole length"), (high, "elevator 1"), (high, "elevator 3"))
		self.setUp()
		for n in ("hull", "wells", "hull_blisters"):   # the plating to starboard, and what lies on it there
			part = self.ship.parts[n]
			self.ship.parts[n] = part[~((part[..., 1].mean(1) > 3) & (part[..., 2].mean(1) > 5))]
		self.breaks("tight", "elevator 1")
		self.breaks("tight", "elevator 2")

	def test_afloat(self):
		def shallow(p):
			for r in p["regions"]:
				for q in r["prisms"]:
					q["bottom"] = max(q["bottom"], min(q["top"], -10))
		def lame(p): self.named("fuel_port")["prisms"] = self.named("fuel_port")["prisms"][3:]
		self.edits("afloat", (shallow, "displaces"), (lame, "halves alike"))


	def test_bow(self):
		# a hole in the skin, a corner pushed in on the bulb, and a hull that floats too deep
		def broken(change, words):
			with self.subTest(words):
				self.setUp()
				hull = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
				change(hull)
				self.breaks("bow", words)
		at = lambda hull: int(np.argmin(np.linalg.norm(hull.mean(1) - [159, -5, 2.4], axis=1)))
		def torn(hull): hull[at(hull)] = hull[at(hull)][0]
		def dented(hull):
			corner = hull[at(hull)][0].copy()
			hull[np.linalg.norm(hull - corner, axis=2) < 1e-4] = corner - [0, 0, 0.3]
		def deep(hull): hull[..., 1] -= 1.5
		broken(torn, "one closed skin")
		broken(dented, "bulb round")
		broken(deep, "displaces")


class Whole(unittest.TestCase):
	def test_the_ship_passes_every_check_the_others_break(self):
		for name in defences.CHECKS:
			with self.subTest(name):
				self.assertEqual([(w, t) for w, good, t in defences.CHECKS[name](defences.ship(MODEL, copy.deepcopy(POINTS))) if not good], [])


if __name__ == "__main__":
	given = sys.argv[1:3]
	if len(given) == 2:
		MODEL, POINTS = verify.Model(given[0]), json.loads(Path(given[1]).read_text())
	else:
		print("no model given: only the made shapes and the facts are tested")
	suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case) for case in (Stand, Parted, Held, Faces, Facts, *((Whole, Broken) if MODEL else ())))
	sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
