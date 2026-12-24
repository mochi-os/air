# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for faces.py on small models written here: a face's back seen only once a lid lifts, through a window, from the
# seat alone or on a store carried alone, and a plate laid too near the skin.
#
# usage: python3 -I test_faces.py (its rays cast by numpy; Blender is not needed)
import contextlib, importlib.util, io, json, sys, tempfile, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import faces  # noqa: E402

spec = importlib.util.spec_from_file_location("jet_test_pack", HERE / "test_pack.py")   # the ship's tests hold the plain name
writers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(writers)
square, writer, edited = writers.square, writers.writer, writers.edited


LEFT = ("braces.", "wheel.")   # drives no pose sets: a pylon's braces slide a few centimetres and a wheel turns in its place, baring nothing
REACH = faces.sides.REACH
POINTS = HERE.parents[1] / "web" / "src" / "assets" / "fa18c.json"


def quad(corners):
	a, b, c, d = np.array(corners, np.float32)
	return np.array([[a, b, c], [a, c, d]], np.float32)


def box(low, high, without=()):
	# A box's sides facing out, leaving out those named
	(x0, y0, z0), (x1, y1, z1) = low, high
	sides = {
		"top": [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)], "bottom": [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
		"front": [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], "back": [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
		"right": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], "left": [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)],
	}
	return np.concatenate([quad(c) for name, c in sides.items() if name not in without])


def model(parts, joints, clear=()):
	# The parts as faces.py reads a built model: (shown, joints, the see-through paints)
	paints = {paint: False for part in parts for _, paint in part["parts"]}

	def mark(gltf):
		for m in gltf["materials"]:
			m["doubleSided"] = True
			if m["name"] in clear:
				m["alphaMode"] = "BLEND"
	directory = tempfile.TemporaryDirectory()
	path = Path(directory.name) / "model.glb"
	path.write_bytes(edited(writer.glb(parts, paints), mark))
	shown = faces.verify.Model(str(path))
	return shown, faces.verify.joints({"joints": joints}), faces.stacks.paints(str(path)), directory, path


LID = {"lid": {"motion": "slide", "axis": [0, 1, 0], "drive": "canopy", "keys": [[0, 0], [1, 1.5]]}}


class FacesTest(unittest.TestCase):
	def found(self, parts, joints, clear=(), stores=(), poses=None):
		shown, posed, paints, directory, _ = model(parts, joints, clear)
		with directory:
			return faces.backs(shown, posed, {n for n, (_, through) in paints.items() if through}, stores, **({"poses": poses} if poses else {}))

	def case(self, *others):
		# A box open at the top, its lid a plate over it
		return [{"name": "case", "parts": [(box((0, 0, 0), (1, 1, 1), ("top",)), "white")]},
			{"name": "lid", "parts": [(box((-0.01, 1, -0.01), (1.01, 1.05, 1.01)), "red")]}, *others]

	def test_a_back_is_seen_in_the_pose_that_bares_it(self):
		self.assertEqual(self.found(self.case(), LID, poses={"rest": {}}), {})
		self.assertEqual(set(self.found(self.case(), LID, poses={"rest": {}, "open": {"canopy": 1}})), {"case"})
		found = self.found(self.case(), LID)   # the poses' own, whose parked jet stands open
		count, size, pose = found["case"]["white"]
		self.assertEqual(pose, "travelling")   # the first in which the canopy, and here the lid, stirs
		self.assertEqual((set(found), set(found["case"])), ({"case"}, {"white"}))
		self.assertGreaterEqual(count, 8)
		self.assertLessEqual(size, 5.0)

	def test_a_back_is_seen_through_a_window(self):
		glazed = [{"name": "case", "parts": [(box((0, 0, 0), (1, 1, 1), ("top",)), "white"), (square(0, 1), "glass")]}]
		self.assertEqual(set(self.found(glazed, {}, ("glass",), poses={"rest": {}})), {"case"})
		self.assertEqual(self.found(glazed, {}, poses={"rest": {}}), {})   # and not through a plate

	def test_first_person_leaves_the_simple_cockpit_out(self):
		plug = {"name": "cockpit", "parts": [(box((-0.01, 1, -0.01), (1.01, 1.05, 1.01)), "red")]}
		self.assertEqual(set(self.found([self.case()[0], plug], {}, poses={"rest": {}})), {"case"})
		plug["name"] = "cover"
		self.assertEqual(self.found([self.case()[0], plug], {}, poses={"rest": {}}), {})

	def test_a_back_is_seen_by_an_eye_inside_the_jet(self):
		# a shut hull whose bulkhead faces away from the eye, and one the bulkhead's twin hides
		wall = {"name": "bulkhead", "parts": [(quad([(3, 0, 0), (3, 1, 0), (3, 1, 1), (3, 0, 1)]), "red")]}
		hull = {"name": "hull", "parts": [(box((0, 0, 0), (4, 1, 1))[:, ::-1], "white"), (box((-0.01, -0.01, -0.01), (4.01, 1.01, 1.01)), "paint")]}
		eye, rest = [(1, 0.5, 0.5)], {"rest": {}}

		def found(parts, eyes):
			shown, posed, _, directory, _ = model(parts, {})
			with directory:
				return faces.backs(shown, posed, set(), poses=rest, eyes=eyes)
		self.assertEqual(found([hull, wall], ()), {})   # nothing gets out of the hull
		self.assertEqual({n: set(p) for n, p in found([hull, wall], np.array(eye)).items()}, {"bulkhead": {"red"}})
		self.assertEqual(found([hull, wall], np.array([(3.5, 0.5, 0.5)])), {})   # before its front
		screen = {"name": "screen", "parts": [(box((2, -0.005, -0.005), (2.5, 1.005, 1.005)), "red")]}
		self.assertEqual(found([hull, wall, screen], np.array(eye)), {})   # and none past what stands between
		seat = {"name": "pilot", "parts": [(box((2, -0.005, -0.005), (2.5, 1.005, 1.005)), "red")]}
		self.assertEqual(set(found([hull, wall, seat], np.array(eye))), {"bulkhead"})   # but what first person leaves out
		self.assertEqual(faces.sides.REACH, REACH)

	def test_a_store_is_tried_alone(self):
		tank = {"name": "tank", "parts": [(box((0, 0, 0), (1, 1, 1), ("top",)), "white")]}
		pylon = {"name": "pylon", "parts": [(box((-0.01, 1, -0.01), (1.01, 1.4, 1.01)), "red")]}
		self.assertEqual(self.found([tank, pylon], {}, poses={"rest": {}}), {})
		self.assertEqual(set(self.found([tank, pylon], {}, stores=("tank", "missing"), poses={"rest": {}})), {"tank"})

	def test_it_answers_as_the_ships_check_does(self):
		# a case with a gap, one with a floor laid under its open bottom facing down, and a loose sheet
		parts = self.case({"name": "tray", "parts": [(box((3, 0, 0), (4, 1, 1), ("top", "left")), "white")]}, {"name": "sheet", "parts": [(square(6), "red"), (square(6, 1), "glass")]},
			{"name": "deck", "parts": [(square(8), "white"), (quad([(8, 0, 0), (9, 0, 0), (9, 0, 1), (8, 0, 1)]), "red")]})
		shown, posed, _, directory, _ = model(parts, LID, ("glass",))
		with directory:
			tris, nodes, names = faces.stacks.triangles(shown, faces.verify.pose(posed, {"canopy": 0.5}))
			ours = sorted(i for places in faces.seen(tris, nodes, names, {"glass"}).values() for i in places)
			ship, _ = faces.sides.failing(tris, names, {"white": (False, False), "red": (False, False), "glass": (False, True)})
		self.assertEqual(ours, sorted(i for i, _, _ in ship))
		self.assertEqual({str(nodes[i]) for i in ours}, {"case", "tray", "sheet"})   # the deck's two faces cover each other's backs
		self.assertEqual(set(faces.seen(tris, nodes, names, {"glass"}, {("case", "white"), ("tray", "white")})), {("sheet", "red")})

	def test_every_pose_drives_what_the_points_file_has(self):
		document = json.loads(POINTS.read_text())
		drives = {d for j in document["joints"].values() for d in [j.get("drive")] + [m["drive"] for m in j.get("morphs", {}).values()] if d}
		posed = {d for pose in faces.POSES.values() for d in pose} | {f"gear.{name}" for name in document["motion"]["gear"]["up"]} - {"gear"}
		self.assertEqual(posed - {"gear"} - drives, set())   # nothing misspelt
		self.assertEqual({d for d in drives - posed if not d.startswith(LEFT)}, set())   # and nothing left out

	def test_a_plate_too_near_the_skin_is_found_and_written(self):
		plate = quad([(0.2, 0.0002, 0.2), (0.2, 0.0002, 0.7), (0.7, 0.0002, 0.7), (0.7, 0.0002, 0.2)])
		parts = [{"name": "skin", "parts": [(box((0, -0.1, 0), (0.9, 0, 0.9)), "white")]}, {"name": "placard", "parts": [(plate, "red")]}]
		shown, posed, paints, directory, path = model(parts, {})
		with directory:
			places = faces.near(shown, posed, paints)
			self.assertEqual([(p["behind"][0], p["front"][0]) for p in places], [("skin", "placard")])
			self.assertAlmostEqual(places[0]["gap"], 0.0002, 5)
			self.assertEqual((places[0]["view"], round(places[0]["size"], 9), round(places[0]["needed"], 9)), ("outside", 0.5, round(faces.stacks.needed(0.5), 9)))
			self.assertAlmostEqual(faces.BEHIND, 0.06, 3)   # sought no deeper than a place two metres across needs
			points, out = Path(directory.name) / "model.json", Path(directory.name) / "faces.json"
			points.write_text(json.dumps({"joints": {}}))
			argv, sys.argv = sys.argv, ["blender", "--", str(path), str(points), str(out)]
			try:
				with contextlib.redirect_stdout(io.StringIO()) as said:
					faces.main()
			finally:
				sys.argv = argv
			written = json.loads(out.read_text())
			self.assertEqual((set(written["backs"]), len(written["stacks"])), (set(), 1))   # its back lies on the skin
			self.assertIn("NEAR skin/white 0.20 mm behind placard/red", said.getvalue())

	def places(self, gap, across=0.2, eye=None, over=(), turned=False):
		# What near() finds of a placard `across` metres wide, `gap` over a skin, with other parts beside them
		plate = quad([(0, gap, 0), (0, gap, across), (across, gap, across), (across, gap, 0)])
		skin = quad([(-0.1, 0, -0.1), (-0.1, 0, 0.3), (0.3, 0, 0.3), (0.3, 0, -0.1)])
		shown, posed, paints, directory, _ = model([{"name": "skin", "parts": [(skin[:, ::-1] if turned else skin, "white")]}, {"name": "placard", "parts": [(plate, "red")]}, *over], {})
		with directory:
			return [(p["behind"][0], p["front"][0], p["view"]) for p in faces.near(shown, posed, paints, eye, poses=("rest",))]

	def test_a_faces_points_lie_in_it_and_close_together(self):
		for corners in ([(0, 0, 0), (0.3, 0, 0), (0.1, 0.2, 0)], [(0.3, 0, 0), (0, 0.001, 0), (0.9, 0.001, 0)]):   # the second a sliver, its longest side its second
			t = np.array(corners, float)
			points = faces.spread(t)
			weights = np.linalg.solve(np.vstack([t.T[:2], np.ones(3)]), np.vstack([points.T[:2], np.ones(len(points))]))
			self.assertGreater(weights.min(), 0)
			inside = np.random.default_rng(1).dirichlet((1, 1, 1), 200) @ t
			self.assertLess(np.linalg.norm(inside[:, None] - points[None], axis=2).min(axis=1).max(), 1.2 * faces.SPACING)
			self.assertLess(len(points), 4 * faces.area(t[None]) / faces.SPACING ** 2 + 0.9 / faces.SPACING + 5)

	def test_a_plate_needs_a_gap_by_its_size_and_its_range(self):
		self.assertEqual(self.places(0.002), [])   # far enough off for a place 20 cm across
		self.assertEqual(self.places(0.0002), [("skin", "placard", "outside")])
		self.assertEqual(self.places(0.0002, across=0.08), [])   # and near enough for one of 8 cm, too small to be seen from as far...
		self.assertEqual(self.places(0.0002, across=0.08, eye=(0, 8, 0)), [("skin", "placard", "the seat")])   # ...but not from the seat, 8 m from it, with its near plane 5 cm off
		self.assertEqual(self.places(0.0002, across=0.08, eye=(0, 3, 0)), [])   # nearer, the buffer's steps are finer
		self.assertEqual(self.places(0.0002, across=0.08, eye=(0, -8, 0)), [])   # nor does the eye see it from behind
		lid = {"name": "lid", "parts": [(box((-0.1, 1, -0.1), (0.3, 1.1, 0.3)), "white")]}
		self.assertEqual(self.places(0.0002, eye=(0, 8, 0), over=[lid]), [])   # or through what covers it
		pilot = {"name": "pilot", "parts": [(box((-0.1, 1, -0.1), (0.3, 1.1, 0.3)), "white")]}
		self.assertEqual(self.places(0.0002, eye=(0, 8, 0), over=[pilot]), [("skin", "placard", "the seat")])   # but what first person leaves out
		self.assertEqual(self.places(0.0002, turned=True), [])   # nor is a back a face to fight with
		self.assertEqual(len(self.places(0)), 1)   # in one plane, told once


if __name__ == "__main__":
	unittest.main()
