# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every check in check.py passes on the built model and fails on one broken in
# the way it is there to catch: the model's own triangles and points file, each
# changed in memory. The build is not in git, so its path is given.
#
# usage: python3 -B test_check.py MODEL.glb POINTS.json
import copy
import json
import math
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]
import check  # noqa: E402
import model as verify  # noqa: E402
import shipcheck  # noqa: E402
from test_verify import guess_counts  # noqa: E402

MODEL, POINTS, PICTURES = None, None, None


class Facts(unittest.TestCase):
	def test_every_guess_is_in_the_ledger(self):
		counts = guess_counts(check.FACTS)
		self.assertEqual(sorted(set(counts) - set(check.GUESSES)), [], "says it is guessed, and check.GUESSES has no entry for it")
		self.assertEqual(sorted(set(check.GUESSES) - set(counts)), [], "in check.GUESSES, and no longer says it is guessed")
		self.assertEqual({p: n for p, n in counts.items() if n != check.GUESSES[p][0]}, {}, "holds another number of guesses than its entry covers")

	def test_no_key_twice(self):
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(set(keys)), len(keys), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		json.loads((HERE / "facts.json").read_text(), object_pairs_hook=once)


class Stages(unittest.TestCase):
	def test_a_new_build_keeps_the_size_measured_on_the_last(self):
		import points
		plain = {"deck": {"height": 5}, "mounts": [{"name": "gun"}]}
		with tempfile.TemporaryDirectory() as folder:
			built = Path(folder, "built.json")
			read = lambda: json.loads(built.read_text())
			points.write(plain, built)
			self.assertIsNone(points.carried(built, folder))   # nothing measured yet
			self.assertEqual(read(), plain)
			points.write({**plain, "stages": {"far": 7.5}}, Path(folder, "burke-new.json"))
			points.carried(built, folder)
			self.assertEqual(read(), {**plain, "stages": {"far": 7.5}})
			points.write({**plain, "stages": {"far": 6}}, Path(folder, "burke.json"))   # the released file is the one the game reads
			self.assertEqual(points.carried(built, folder), {"far": 6})
			self.assertEqual(read()["stages"], {"far": 7.5})   # what a build already holds stands


class Broken(unittest.TestCase):
	# Each case: the check, what to break, and the words of the rows that must then fail
	def setUp(self):
		self.ship = check.ship(MODEL, copy.deepcopy(POINTS))
		self.points = self.ship.points

	def only(self, kind, *names):
		self.points[kind] = [m for m in self.points[kind] if m["name"] in names]

	def move(self, node, by, where=None):
		t = self.ship.parts[node] = self.ship.parts[node].copy()
		mine = slice(None) if where is None else where(t)
		self.assertTrue(where is None or mine.any(), "nothing there to move")
		t[mine] += by
		self.ship.whole = np.concatenate(list(self.ship.parts.values()))

	def breaks(self, name, words):
		found = [what for what, good, _ in check.CHECKS[name](self.ship) if not good]
		self.assertTrue([w for w in found if words in w], f"{words!r} not among {found}")

	def edits(self, name, *cases):
		for edit, words in cases:
			with self.subTest(f"{edit.__name__}: {words}"):
				self.setUp()
				edit(self.points)
				self.breaks(name, words)

	def moves(self, name, *cases):
		for node, by, where, words in cases:
			with self.subTest(f"{node}: {words}"):
				self.setUp()
				self.move(node, by, where)
				self.breaks(name, words)

	def test_names_and_hinges(self):
		def lost(p): del p["joints"]["hangar_door_port"]
		def moved(p): p["mounts"][0]["trunnion"][1] += 0.05
		def dish(p): p["directors"][1]["trunnion"][0] += 0.05
		def unrested(p): p["joints"]["radar_horizon_turn"]["keys"] = [[0, 0.5], [1, 6.5]]
		def astray(p): p["radars"][0]["centre"][0] += 0.2
		self.edits("nodes", (lost, "joints named"), (moved, "gun: hinges where"), (dish, "director_middle: hinges where"), (unrested, "keys rest"), (astray, "turns about its own middle"))

	def test_sizes(self):
		self.moves("sizes", ("hull", (0.8, 0, 0), lambda t: (t[..., 0] > 74).all(1), "length"), ("hull", (0, 0, 0.8), lambda t: (t[..., 2] > 9.7).all(1), "beam"), ("hull", (0, -0.5, 0), lambda t: (t[..., 1] < -8).all(1), "draught"),
			("hull", (0, 0.4, 0), None, "waterline read off"), ("director_aft_elevation", (0, 0, 0.5), lambda t: (t[..., 2] > 0.8).all(1), "director_aft: its dish"), ("cannon_aft_elevation", (0, 1, 0), None, "close-in gun's height"))

	def test_sizes_in_the_points(self):
		def screws(p): p["hull"]["screws"]["diameter"] = 4.0
		def shallow(p): p["hull"]["draught"] = 6.0
		def narrow(p): p["hull"]["waterline"]["half"] = [[x, h * 0.9] for x, h in p["hull"]["waterline"]["half"]]
		def swamped(p): p["hull"]["tight"][8][1] -= 0.3
		def short(p): p["cells"] = [c for c in p["cells"] if c["position"][0] < -38]
		def thin(p): p["cells"] = [c for c in p["cells"] if c["position"][2] < 1]
		def low(p): p["arrays"][0]["height"] -= 0.4
		def slim(p): p["arrays"][3]["width"] -= 0.4
		self.edits("sizes", (screws, "her screws"), (shallow, "draught in the points"), (narrow, "beam at the waterline"), (swamped, "kept tight"), (short, "modules' length"), (thin, "modules' breadth"), (low, "radar_forward_port: its height"), (slim, "radar_aft_starboard: its breadth"))

	def test_marks(self):
		import paint
		def lost(node, where, words):
			# the first of the marks sheet's faces there gone back to the sheet every ship shares
			self.setUp()
			real = check.verify.Model.parts
			def parts(posed=None, materials=None):
				out = real(MODEL, posed, materials)
				gone = np.flatnonzero(where(out[node]))
				self.assertTrue(len(gone), "no such face")
				return {**out, node: np.delete(out[node], gone[0], 0)}
			self.ship.model = copy.copy(MODEL)
			self.ship.model.parts = parts
			with self.subTest(words):
				self.breaks("marks", words)
		def under(ink, along, up, step, side):
			# the one face that lies under a point of a number's paint, 5 mm or more inside its edges
			u, v = (g.ravel() for g in np.meshgrid(np.arange(*along, step), np.arange(*up, step)))
			inked = np.flatnonzero(ink(u, v) < 0)

			def where(t):
				mine = (t[..., 2].mean(1) > 0) == side
				ahead = np.roll(t, -1, 1)[..., :2] - t[..., :2]
				long = np.maximum(np.linalg.norm(ahead, axis=2), 1e-9)
				for k in inked[len(inked) // 2:]:
					to = np.array((u[k], v[k] + paint.BAND)) - t[..., :2]
					off = (ahead[..., 0] * to[..., 1] - ahead[..., 1] * to[..., 0]) / long
					held = mine & ((off.min(1) > 0.005) | (off.max(1) < -0.005))
					if held.sum() == 1:
						return held
				return np.zeros(len(t), bool)
			return where
		number, quarter = (lambda ship, side: lambda u, v: paint.number(u, v, side, paint.SHIPS[ship]["number"])[1]), (lambda ship, side: lambda u, v: paint.quarter(u, v, side, paint.SHIPS[ship]["number"]))
		lost("hull", under(number("lucas", True), (58, 72), (3, 10), 0.04, True), "lucas: her bow number to starboard: whole")
		lost("hull", under(number("stevens", False), (58, 72), (3, 10), 0.04, False), "stevens: her bow number to port: whole")
		lost("hull", under(quarter("stevens", True), (-79, -72), (1, 5), 0.02, True), "stevens: her quarter's number to starboard: whole")
		lost("hull", lambda t: (t[..., 0].max(1) < -76.4) & (np.ptp(t[..., 2], 1) > 4), "lucas: her name: whole")
		lost("fittings", lambda t: (t[..., 2].mean(1) < 0) & (np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 0.05), "stevens: her badge to port: whole")
		self.setUp()
		self.ship.model = copy.copy(MODEL)
		self.ship.model.parts = lambda posed=None, materials=None: {n: t for n, t in check.verify.Model.parts(MODEL, posed, materials).items() if n != "gun_train"}
		self.breaks("marks", "marks sheet on the hull")
		real = paint.transom
		with mock.patch.object(paint, "transom", lambda k, y, z, *rest: real(k[np.abs(z[k]) < 2.7], y, z, *rest)):
			self.setUp()
			self.breaks("marks", "denton: her name: painted whole")
		with mock.patch.object(paint, "within", lambda name, x, y: (x > 62.5) if name == "number" else (x > -75)):
			self.setUp()
			self.breaks("marks", "bow number to port: painted whole")
			self.breaks("marks", "quarter's number to port: painted whole")
		for key, box, words in (("number", [[62.5, 67.7], [4.95, 7.95], [-9, 9]], "number to port inside"), ("quarter", [[-75.6, -74.05], [2.5, 3.05], [-9, 9]], "quarter's number to starboard inside"), ("name", [[-90, -76], [1.2, 1.9], [-2.4, 3.4]], "lucas: her name inside")):
			self.setUp()
			with self.subTest(words), mock.patch.dict(paint.P["marked"], {key: box}):
				self.breaks("marks", words)

	def test_landmarks(self):
		self.moves("landmarks", ("mast", (0, 0.5, 0), None, "corners on the ship"), ("stacks", (0.45, 0, 0), None, "corners on the ship"))
		self.setUp()
		for node in ("hull", "deck", "deckhouse", "stacks", "fittings"):
			self.move(node, (0.2, 0.15, 0))
		self.breaks("landmarks", "most of them")
		for side in (-1, 1):
			self.moves("landmarks", ("hull", (0, 0, side * 0.25), lambda t: (t[..., 0].min(1) > 50) & (t[..., 2].mean(1) * side > 0) & (t[..., 1].min(1) > 2), "the bow's plating"))

	def test_dome(self):
		low = lambda t: (t[..., 0].min(1) > 50) & (t[..., 1].max(1) < -0.8)
		self.moves("dome", ("hull", (0.35, 0, 0), low, "her stem"), ("hull", (0, 0.35, 0), low, "the dome's tail"))
		for side in (1, -1):
			self.moves("dome", ("hull", (0, 0, 0.35 * side), low, "the sonar dome's breadth"))
			self.moves("dome", ("hull", (0, 0, 0.4 * side), lambda t: low(t) & (t[..., 2].mean(1) * side > 0) & (t[..., 1].min(1) > -6.4), "the skin round the dome"))

	def test_below(self):
		def turned(p): p["joints"]["propeller_port_turn"]["keys"][1][1] *= -1
		def changed(p): j = p["joints"]; j["propeller_port_turn"], j["propeller_starboard_turn"] = j["propeller_starboard_turn"], j["propeller_port_turn"]
		def signed(p): p["joints"]["propeller_port_turn"]["rate"] *= -1
		def wide(p): p["hull"]["screws"]["lateral"] = [-4.5, 4.5]
		def wrong(p): p["joints"]["rudder_port"]["axis"] = [0, 1, 0]
		def slow(p): del p["joints"]["rudder_starboard"]["pace"]
		self.edits("below", (turned, "propeller_port_turn: going ahead, its blades drive"), (changed, "outward over the top"), (signed, "propeller_port_turn: a rate"), (wide, "as far out as the points file's screws"), (wrong, "rudder_port: turned the way"), (slow, "rudder_starboard: a pace"))
		after = lambda t: (t[..., 0].max(1) < -60) & (t[..., 1].max(1) < -0.3) & (t[..., 1].min(1) > -4)
		self.moves("below", ("hull", (0, 0.6, 0), after, "her plating aft"), ("hull", (-0.4, 0, 0), lambda t: t[..., 0].max(1) < -77, "stern flap"), ("rudder_starboard", (0, 0, 0.3), None, "rudder_starboard: hangs close"),
			("rudder_port", (0, 0.05, 0), None, "rudder_port: hangs close"), ("rudder_port", (0.3, 0, 0), None, "rudder_port: its corners"))
		# the blades mirrored, as if the wrong ones had been fitted
		name = "propeller_starboard_turn"
		self.setUp()
		self.ship.parts[name] = (self.ship.place[name] + (self.ship.parts[name] - self.ship.place[name]) * (1, 1, -1))[:, ::-1]
		self.breaks("below", f"{name}: going ahead, its blades drive")
		self.setUp()
		self.ship.place[name] = self.ship.place[name] + (3, 0, 0)
		self.breaks("below", f"{name}: where the photos put it")

	def test_filled(self):
		region = lambda p, name: next(r for r in p["regions"] if r["name"] == name)
		def across(p):   # the stern's deepest layer under water, outlined out to her full breadth
			for q in region(p, "stern")["prisms"]:
				if q["bottom"] < -1.5:
					q["outline"] = [[x, z * 2] for x, z in q["outline"]]
		def lost(p): region(p, "operations")["prisms"] = []
		self.edits("filled", (across, "stern: holds as much under water"), (lost, "all her regions hold"))

	def test_bow(self):
		wet = lambda t, x: (t[..., 0] > x) & (t[..., 1] < -0.6)
		def apart(t): t[(t[..., 0].min(1) > 56) & (t[..., 1].max(1) < -6.8)] += (0.3, 0, 0)   # a dome of its own, pushed into the hull
		def creased(t): t[..., 2] = np.where(wet(t, 58) & (t[..., 1] > -7.5) & (t[..., 1] < -7), t[..., 2] * 1.8, t[..., 2])
		def cornered(t): t[..., 1] = np.where(wet(t, 66.8), np.round(t[..., 1] / 0.6) * 0.6, t[..., 1])
		def fat(t): t[t[..., 1] < 0] *= (1, 1, 1.15)
		for change, words in ((apart, "one closed skin"), (creased, "no crease"), (cornered, "bulb round"), (fat, "displaces")):
			with self.subTest(words):
				self.setUp()
				t = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
				change(t)
				self.assertTrue((t != self.ship.model.parts()["hull"]).any(), "nothing there to change")
				self.breaks("bow", words)

	def test_gear(self):
		def lost(p): p["cells"].pop()
		def off(p): p["cells"][5]["position"][1] += 0.1
		def again(p): p["cells"][5]["number"] = p["cells"][6]["number"]
		def lapped(p): p["cells"][5]["position"] = (np.array(p["cells"][6]["position"]) + (0.1, 0, 0.1)).tolist()
		def middle(p): p["lids"]["cell"]["middle"][0] -= 0.6
		def shown(p): p["hidden"] = []
		def swung(p):
			for c in p["cells"] + p["vents"]:
				c["open"] = 190
		def tube(p): p["launchers"][0]["tubes"][0]["position"][1] += 1
		def decoy(p): next(t for t in p["launchers"] if t["name"] == "decoys_starboard")["tubes"][0]["position"][2] += 2
		def ajar(p): p["joints"]["hangar_door_starboard"]["keys"][-1][1] = 0.5
		def deck(p): p["deck"]["height"][0][1] += 0.1
		def rim(p): p["deck"]["outline"][3][1] += 0.5
		def lamp(p): p["lights"]["masthead"]["positions"][0][0] += 6
		def swapped(p): p["lights"]["side_port"]["colour"] = "green"
		self.edits("gear", (lost, "her cells"), (off, "each cell on its lid"), (again, "numbered once"), (lapped, "no two lids overlap"), (middle, "cell's lid: its middle"), (shown, "lids hidden"), (swung, "cell's lid: open"), (swung, "vent's lid: open"), (tube, "torpedo_port: tubes"), (decoy, "decoys_starboard: tubes"),
			(ajar, "hangar_door_starboard: folds"), (deck, "flight deck's height"), (rim, "flight deck's outline"), (lamp, "masthead lights"), (swapped, "right way round"))

	def test_gear_on_the_model(self):
		x, y, z = self.points["cells"][0]["position"]
		self.ship.parts["deck"] = np.concatenate([self.ship.parts["deck"], [[(x - 1, y - 0.2, z - 1), (x + 1, y - 0.2, z - 1), (x, y - 0.2, z + 2)]]])
		self.breaks("gear", "open under its lid")
		self.moves("gear", ("hangar_door_port", (0, -1.2, 0), None, "hangar_door_port: shuts"))
		self.setUp()
		self.ship.parts["deckhouse"] = np.concatenate([self.ship.parts["deckhouse"], [[(-54, 0, 0), (-54, 0, 30), (-54, 30, 0)]]])
		self.breaks("gear", "hangar_door_starboard: an opening")

	def test_muzzles(self):
		self.only("mounts", "gun")
		self.only("directors")
		self.points["mounts"][0]["muzzles"][0][0] -= 0.4
		self.breaks("muzzles", "barrels' ends")
		self.setUp()
		self.only("mounts", "machine_gun_port")
		self.only("directors")
		joint = self.points["joints"]["machine_gun_port_elevation"]
		joint["axis"] = [-a for a in joint["axis"]]
		self.breaks("muzzles", "follow the joints")

	def test_lines_of_fire(self):
		self.only("mounts", "gun")
		self.only("directors")
		self.points["mounts"][0]["clear"] += [[-170, 5.0]]
		self.breaks("clear", "gun: free along every line")
		self.setUp()
		self.only("mounts")
		self.only("directors", "director_aft")
		m = self.points["directors"][0]
		m["clear"] = [[b, 45.0] for b, _ in m["clear"] if 100 <= b <= 160]
		self.breaks("clear", "director_aft: no line held higher")

	def test_arrays(self):
		name = "radar_aft_port"
		self.only("arrays", name)
		a = self.points["arrays"][0]
		a["centre"] = (np.array(a["centre"]) + np.array(a["normal"]) * 0.1).tolist()
		self.breaks("arrays", "on its face")
		for key, value, words in (("clear", [[0, 5.0]], "sees along"), ("height", a["height"] + 1, "as large as")):
			with self.subTest(words):
				self.setUp()
				self.only("arrays", name)
				self.points["arrays"][0][key] = value
				self.breaks("arrays", words)

	def test_regions(self):
		named = lambda p, name: next(r for r in p["regions"] if r["name"] == name)
		def crossing(p):
			q = named(p, "cells_forward")["prisms"][2]
			q["outline"] = [[x + 6, z] for x, z in q["outline"]]
		def lost(p): p["regions"] = [r for r in p["regions"] if r["name"] != "hangar"]
		def twice(p): p["regions"][0]["holds"].append("cells_aft")
		def outside(p): p["mounts"][0]["pivot"][0] += 15
		def dish(p): p["directors"][0]["pivot"][1] -= 4
		def shared(p): named(p, "radar_horizon")["holds"].append("steering")
		def copied(p): p["regions"][1]["name"] = p["regions"][0]["name"]
		def lodged(p):   # a machine gun back in the engine room's
			p["regions"] = [r for r in p["regions"] if r["name"] != "machine_gun_port"]
			named(p, "engine_forward")["holds"].append("machine_gun_port")
		def upright(p):   # her foremost slabs as one, outlined where the lowest of them is
			bow = named(p, "bow")["prisms"]
			high = [q for q in bow if q["bottom"] > 3]
			low = min(high, key=lambda q: q["bottom"])
			low["top"] = max(q["top"] for q in high)
			named(p, "bow")["prisms"] = [q for q in bow if q not in high or q is low]
		self.edits("regions", (upright, "stands out past them"), (lodged, "a region to itself"), (crossing, "regions apart"), (lost, "her plating within them"), (lost, "held, and once"), (twice, "held, and once"), (outside, "inside the region"), (dish, "inside the region"), (shared, "alone in its region"), (copied, "named once"))

	def test_plates_that_do_not_meet_corner_to_corner(self):
		# large plates cut in two from half way along a side, their neighbours there left whole
		t = self.ship.parts["hull"]
		large = np.argsort(-np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1))[:200]
		one, two, across = t[large].swapaxes(0, 1)
		half = (one + two) / 2
		self.ship.parts = {**self.ship.parts, "hull": np.concatenate([np.delete(t, large, 0), np.stack([one, half, across], 1), np.stack([half, two, across], 1)])}
		self.breaks("seams", "corner to corner")


class Mesh(unittest.TestCase):
	def setUp(self):
		self.model = copy.copy(MODEL)
		self.model.meshes, self.model.normals, self.model.uvs = (copy.deepcopy(v) for v in (MODEL.meshes, MODEL.normals, MODEL.uvs))
		self.ship = check.ship(self.model, POINTS)

	def rows(self):
		return [what for what, good, _ in check.CHECKS["mesh"](self.ship) if not good]

	def test_a_finish_the_engine_does_not_know(self):
		t, _ = self.model.meshes[0][0]
		self.model.meshes[0][0] = (t, "purple")
		self.assertIn("materials", self.rows())

	def test_a_triangle_without_area(self):
		self.model.meshes[0][0][0][0][1] = self.model.meshes[0][0][0][0][0]
		self.assertIn("no triangle without area", self.rows())

	def test_normals_turned_over(self):
		self.model.normals[0][0][:200] *= -1
		self.assertIn("normals on their faces' own side", self.rows())

	def test_a_place_off_its_sheet(self):
		k = next(k for k, (_, m) in enumerate(self.model.meshes[0]) if m in check.SHEETS)
		self.model.uvs[0][k][0, 0, 0] = 1.2
		self.assertIn("sheets' places within them", self.rows())


def quad(*corners):
	a, b, c, d = corners
	return [[a, b, c], [a, c, d]]


class Clean(unittest.TestCase):
	# The clean-up (thin.py)
	def test_a_pose_turns_each_part_about_its_own_hinge(self):
		import thin
		plate = quad((2, 0, -1), (6, 0, -1), (6, 0, 1), (2, 0, 1))
		nodes = {"gun_train": (None, (1, 0, 0)), "gun_elevation": ("gun_train", (2, 0, 0)), "hangar_door_port": (None, (0, 5, 0))}
		joints = {"gun_train": {"motion": "rotate", "axis": [0, 1, 0], "keys": [[-90, -2], [90, 2]]}, "gun_elevation": {"motion": "rotate", "axis": [0, 0, 1], "keys": [[0, 0], [90, math.pi / 2]]},
			"hangar_door_port": {"motion": "scale", "axis": [1, 1, 0], "keys": [[0, 1.0], [1, 0.0]]}}
		soup = SimpleNamespace(places=np.array(plate * 3, float), node=[n for n in nodes for _ in range(2)], nodes=nodes)
		train, elevation, door = np.split(thin.posed(soup, (90, 1.0, 0.5, ()), joints), 3)
		reach = lambda t: [t.reshape(-1, 3).min(0).round(6).tolist(), t.reshape(-1, 3).max(0).round(6).tolist()]
		self.assertEqual(reach(train), [[0, 0, -5], [2, 0, -1]])
		self.assertEqual(reach(elevation), [[0, 0, -1], [2, 4, -1]])   # the barrel lifted on its own hinge, then turned with the mount
		self.assertEqual(reach(door), [[1, 2.5, -1], [3, 2.5, 1]])

	def test_a_face_seen_past_anothers_back_stays(self):
		import sheets
		import thin
		wall, plate = quad((0, 0, 0), (0, 4, 0), (0, 4, 4), (0, 0, 4)), np.array(quad((0.3, -30, -30), (0.3, -30, 34), (0.3, 34, 34), (0.3, 34, -30)), float)
		lump = [t for a in range(3) for s in (0, 2) for t in quad(*(np.roll((s, *c), a) + (100, 0, 0) for c in ((0, 0), (0, 2), (2, 2), (2, 0))[:: 1 if s == 0 else -1]))]   # something clear of both that faces every way
		way = lambda t: np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		wall = np.array(wall, float)
		wall = wall if way(wall)[0, 0] > 0 else wall[:, ::-1]
		for towards, stays in ((-1, True), (1, False)):
			soup = sheets.Soup()
			soup.places = np.concatenate([wall, plate if way(plate)[0, 0] * towards > 0 else plate[:, ::-1], np.array(lump, float)])
			count = len(soup.places)
			soup.node, soup.paint, soup.wears, soup.smooth = ["hull"] * count, ["grey"] * count, ["hull"] * count, [2.0] * count
			with self.subTest(f"the plate faces {towards}"):
				self.assertEqual(len(thin.fronted(soup, np.arange(count) < 2)) == 2, stays)


class Paint(unittest.TestCase):
	def test_another_paint_packed_close(self):
		# all that lies between them white, as another island's paint would be, packed that close
		picture = PICTURES["hull"].copy()
		picture[shipcheck.patches(MODEL, "hull", picture.shape[1::-1])[0] < 0] = 255
		found = [what for what, good, _ in shipcheck.check_bleed(check.ship(MODEL, POINTS), {"hull": picture}, {"hull": check.BLED["hull"]}) if not good]
		self.assertEqual(found, ["hull: its paints keep apart drawn small"])


class Whole(unittest.TestCase):
	def test_the_ship_passes_every_check_the_others_break(self):
		for name in check.CHECKS:
			with self.subTest(name):
				self.assertEqual([(w, t) for w, good, t in check.CHECKS[name](check.ship(MODEL, copy.deepcopy(POINTS), PICTURES)) if not good], [])


if __name__ == "__main__":
	given = sys.argv[1:3]
	if len(given) == 2:
		MODEL, POINTS, PICTURES = verify.Model(given[0]), json.loads(Path(given[1]).read_text()), shipcheck.pictures(given[0])
	else:
		print("no model given: only the facts are tested")
	suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case) for case in ((Facts, Stages, Clean, Whole, Broken, Mesh, Paint) if MODEL else (Facts, Stages, Clean)))
	sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
