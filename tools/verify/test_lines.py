# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for lines.py: panel lines marked in solved photos, cast onto the model
# at rest. A synthetic model: a slab of skin with its top at WL 105, and a flap
# hinged on its edge, posed down in the photos; cameras above it.
import sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import camera as cam  # noqa: E402
import lines  # noqa: E402
import model as mod  # noqa: E402
from test_verify import JET, box, glb  # noqa: E402

SIZE = [2000, 1500]
CENTRE = np.array(SIZE, float) / 2


class LinesTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.path = Path(cls.folder.name) / "model.glb"
		# the skin: the top face at y 0 (WL 105), x -1..1, z -1..1 (metres);
		# the flap hinged along its edge at x 1 about z, its top face level
		# with the skin's at rest
		glb(cls.path, [
			{"name": "skin", "mesh": box((-1, -0.2, -1), (1, 0, 1))},
			{"name": "flap", "translation": (1.0, 0, 0), "mesh": box((0, -0.05, -0.5), (0.5, 0, 0.5))},
		])
		cls.model = mod.Model(str(cls.path))
		cls.points = {"joints": {"flap": {"motion": "rotate", "axis": [0, 0, 1], "drive": "flap", "keys": [[-1, -1], [1, 1]]}}}
		cls.catalogue = {"frame": JET, "photos": {"above": {"file": "above.jpg"}, "aside": {"file": "aside.jpg"}}}
		cls.cameras = [
			{"photo": "above", "size": SIZE, "camera": list(cam.looking(np.array([0.5, 6.0, 0.3]), np.array([0.5, 0, 0]), 1500.0)), "pose": {"flap": 0.4}},
			{"photo": "aside", "size": SIZE, "camera": list(cam.looking(np.array([-2.0, 5.0, 2.5]), np.array([0.3, 0, 0]), 1500.0)), "pose": {"flap": 0.4}},
		]
		cls.frame = mod.Frame(JET)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def pixels(self, photo, places, posed=True):
		# where model-frame places on the skin, or on the flap given in its own
		# frame and posed as the photo has it, fall in the photo
		entry = {c["photo"]: c for c in self.cameras}[photo]
		return [list(map(float, p)) for p in cam.project(np.array(entry["camera"]), np.asarray(places, float), CENTRE)[0]]

	def flap(self, local, photo="above"):
		# a place on the flap (its own frame) where the photo sees it, posed
		entry = {c["photo"]: c for c in self.cameras}[photo]
		posed = mod.pose(mod.joints(self.points), entry["pose"])
		i = [n["name"] for n in self.model.nodes].index("flap")
		world = self.model.worlds(posed)[i]
		return (world[:3, :3] @ np.asarray(local, float).T).T + world[:3, 3]

	def run_marks(self, marks):
		return lines.run(self.catalogue, self.model, self.points, self.cameras, {"lines": marks})[0]["lines"]

	def test_a_line_marked_on_a_posed_part_lands_where_the_part_rests(self):
		local = [[0.1, 0, 0.0], [0.4, 0, 0.2]]
		marked = self.pixels("above", self.flap(local))
		got = self.run_marks([{"name": "flap_line", "photo": "above", "pixels": marked}])[0]
		rest = self.frame.source(np.asarray(local, float) + [1.0, 0, 0])   # the flap rests with its node at x 1
		np.testing.assert_allclose(got["points"][0], rest[0], atol=0.02)
		np.testing.assert_allclose(got["points"][-1], rest[1], atol=0.02)
		self.assertEqual(got["nodes"], ["flap"])
		self.assertEqual(got["missed"], 0)

	def test_a_second_view_measures_its_own_mark_against_the_first(self):
		a, b = [-0.5, 0, 0.3], [0.5, 0, 0.3]
		same = self.run_marks([{"name": "skin_line", "photo": "above", "pixels": self.pixels("above", [a, b]),
			"also": [{"photo": "aside", "pixels": self.pixels("aside", [a, b])}]}])[0]
		self.assertLess(same["also"][0]["largest"], 0.05)
		# the second view marking a line an inch aside reads an inch
		inch = 0.0254
		aside = self.run_marks([{"name": "skin_line", "photo": "above", "pixels": self.pixels("above", [a, b]),
			"also": [{"photo": "aside", "pixels": self.pixels("aside", [[a[0], 0, a[2] + inch], [b[0], 0, b[2] + inch]])}]}])[0]
		self.assertAlmostEqual(aside["also"][0]["median"], 1.0, delta=0.05)

	def test_a_mirror_twins_mark_is_carried_back_across_the_mirror(self):
		a, b = [-0.5, 0, 0.3], [0.5, 0, 0.3]
		twin = [[a[0], 0, -a[2]], [b[0], 0, -b[2]]]
		got = self.run_marks([{"name": "skin_line_right", "photo": "above", "pixels": self.pixels("above", [a, b]), "mirror": True,
			"also": [{"photo": "aside", "pixels": self.pixels("aside", twin), "mirrored": True}]}])[0]
		self.assertTrue(got["mirror"])
		self.assertLess(got["also"][0]["largest"], 0.05)
		# taken as the line itself, the twin lies the whole span between them away
		plain = self.run_marks([{"name": "skin_line_right", "photo": "above", "pixels": self.pixels("above", [a, b]),
			"also": [{"photo": "aside", "pixels": self.pixels("aside", twin)}]}])[0]
		self.assertGreater(plain["also"][0]["median"], 20)

	def test_samples_off_the_model_are_missed_and_a_step_onto_another_surface_is_a_jump(self):
		# from the skin's top out past its edge into empty air
		off = self.run_marks([{"name": "off", "photo": "above", "pixels": self.pixels("above", [[0.0, 0, 0.5], [0.0, 0, 1.6]])}])[0]
		self.assertGreater(off["missed"], 0)
		self.assertTrue(all(abs(p[2]) <= 1 / 0.0254 + 0.01 for p in off["points"]))
		# along the skin and on over the flap's edge, posed down below it: the
		# samples drop from the skin to the flap a few inches lower
		points = [np.array([0.0, 105, 0]), np.array([1.0, 105, 0]), np.array([2.0, 100, 0]), np.array([3.0, 100, 0])]
		kept, jumps = lines.kept(points, [0, 3])
		self.assertEqual([i for i, _ in jumps], [2])
		self.assertAlmostEqual(jumps[0][1], round(float(np.hypot(1, 5)), 2))
		self.assertEqual([list(p) for p in (kept[0], kept[-1])], [list(points[0]), list(points[3])])

	def test_kept_holds_every_marked_pixel_and_a_point_every_spacing(self):
		points = [np.array([0.25 * i, 105.0, 0]) for i in range(41)]   # ten inches, a sample every quarter inch
		kept, jumps = lines.kept(points, [0, 13, 40], spacing=2.0)
		xs = [p[0] for p in kept]
		self.assertIn(13 * 0.25, xs)
		self.assertEqual((xs[0], xs[-1]), (0.0, 10.0))
		self.assertTrue(all(b - a <= 2.0 + 1e-9 for a, b in zip(xs, xs[1:])))
		self.assertLess(len(kept), 10)
		self.assertEqual(jumps, [])

	def test_a_view_draws_only_what_its_photo_sees(self):
		s = lines.Sight(self.catalogue, self.model, self.points, self.cameras, "above")
		top = self.frame.source(np.array([[-0.5, 0, 0.0], [0.5, 0, 0.0]]))
		under = self.frame.source(np.array([[-0.5, -0.2, 0.0], [0.5, -0.2, 0.0]]))
		self.assertEqual(len(lines.visible(s, list(top))), 1)
		self.assertEqual(lines.visible(s, list(under)), [])


if __name__ == "__main__":
	unittest.main()
