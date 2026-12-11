# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for resect.py: photos' cameras solved one at a time against the
# build's landmarks, posed as each photo stands. A synthetic model: a box
# "airframe" with a flap hinged at its tail, its corners and the flap's tips
# as landmarks, photographed by known cameras.
#
# usage: python3 -I test_resect.py
import io, json, math, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import camera as cam  # noqa: E402
import model as mod  # noqa: E402
import resect  # noqa: E402
from photos import Features  # noqa: E402
from test_verify import JET, box, glb  # noqa: E402

SIZE = [3000, 2000]
CENTRE = np.array(SIZE, float) / 2
CORNERS = {f"{end}_{side}_{edge}": [x, y, z] for end, x in (("nose", 2.0), ("tail", -2.0)) for side, y in (("top", 0.4), ("bottom", -0.4))
	for edge, z in (("right", 0.5), ("left", -0.5))}
TIPS = {"flap_tip_right": [-2.8, 0.0, 1.5], "flap_tip_left": [-2.8, 0.0, -1.5]}
SIDE = cam.looking(np.array([6.0, 3.0, 8.0]), np.zeros(3), 2500.0)
FRONT = cam.looking(np.array([9.0, 2.0, -3.0]), np.zeros(3), 2500.0)
DROOPED = {"flap": 0.4}


def features_document(extra=None):
	landmarks = {n: {"at": p, "node": "fuselage"} for n, p in CORNERS.items()}
	landmarks.update({n: {"at": p, "node": "flap"} for n, p in TIPS.items()})
	landmarks["spare"] = {"at": [0.0, 0.4, 0.0], "node": "fuselage"}   # a landmark no photo marks
	document = {"landmarks": landmarks, "curves": {"spine": {"points": [[1.8, 0.4, 0.0], [-1.8, 0.4, 0.0]], "node": "fuselage"}}}
	for key, more in (extra or {}).items():
		document[key].update(more)
	return document


def build(root, extra=None):
	# The model, its points file and features in root: Features over them
	glb(root / "m.glb", [{"name": "fuselage", "mesh": box((-2, -0.4, -0.5), (2, 0.4, 0.5))},
		{"name": "flap", "translation": (-2, 0, 0), "mesh": box((-0.8, -0.04, -1.5), (0, 0.04, 1.5))}])
	(root / "m.json").write_text(json.dumps({"joints": {"flap": {"motion": "rotate", "axis": [0, 0, 1], "drive": "flap", "keys": [[0, 0], [1, math.pi / 2]]}}}))
	(root / "features.json").write_text(json.dumps(features_document(extra)))
	return Features(mod.Model(root / "m.glb"), mod.joints(json.loads((root / "m.json").read_text())), root / "features.json")


def marks(features, camera, drives, names=None):
	# Where each landmark, posed, falls in a photo by camera
	names = names or [*CORNERS, *TIPS]
	pixels = cam.project(camera, np.array([features.landmark(n, drives) for n in names]), CENTRE)[0]
	return {n: [float(v) for v in p] for n, p in zip(names, pixels)}


class ResectTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.features = build(Path(cls.folder.name))

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_marks_pair_with_the_builds_landmarks_posed_as_the_photo_stands(self):
		given = marks(self.features, SIDE, DROOPED)
		given = {"stray": [10.0, 20.0], **given}   # a mark no landmark names
		names, points, pixels, centre = resect.resect(self.features, {"marks": given, "pose": DROOPED}, SIZE)
		self.assertEqual(names, [*CORNERS, *TIPS])
		np.testing.assert_allclose(pixels, [given[n] for n in names])
		np.testing.assert_allclose(centre, [1500, 1000])
		np.testing.assert_allclose(points[:8], list(CORNERS.values()), atol=1e-12)
		# the flap's tips where the photo's pose turns them: 0.4 of a quarter
		# turn about the hinge at x -2
		turn = 0.4 * math.pi / 2
		for point, (x, y, z) in zip(points[8:], TIPS.values()):
			np.testing.assert_allclose(point, [-2 + (x + 2) * math.cos(turn), (x + 2) * math.sin(turn), z], atol=1e-9)

	def test_fewer_than_six_marks_with_landmarks_are_refused(self):
		given = marks(self.features, SIDE, {}, list(CORNERS)[:6])
		self.assertEqual(len(resect.resect(self.features, {"marks": given}, SIZE)[0]), 6)
		# five with landmarks and two that have none count five
		fewer = {n: given[n] for n in list(given)[:5]}
		fewer.update({"stray": [1.0, 2.0], "other": [3.0, 4.0]})
		with self.assertRaisesRegex(ValueError, r"^5 marks with landmarks, 6 needed$"):
			resect.resect(self.features, {"marks": fewer}, SIZE)
		with self.assertRaisesRegex(ValueError, r"^0 marks with landmarks, 6 needed$"):
			resect.resect(self.features, {}, SIZE)


class OverlayTest(unittest.TestCase):
	# overlay(): the photo, 1600 wide, with the build's curves (green) and
	# landmarks (cyan) drawn through the camera and each mark (red) joined to
	# its landmark; what lies behind the camera is not drawn
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.root = Path(cls.folder.name)
		cls.features = build(cls.root)
		cls.image = Image.new("L", SIZE)
		cls.eye, cls.forward = cam.eye(SIDE), cam.rotation(SIDE[1:4])[2]

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def drawn(self, features, entry, name):
		path = self.root / f"{name}.jpg"
		resect.overlay(path, self.image, SIDE, CENTRE, features, entry.get("pose", {}), entry)
		with Image.open(path) as drawn:
			return np.asarray(drawn.convert("RGB")).astype(int)

	@staticmethod
	def colour(out, kind):
		# The pixels of one drawing colour, read through the JPEG's halved
		# colour (a 1 px green line comes out about 132, 205, 134 on black)
		r, g, b = out[..., 0], out[..., 1], out[..., 2]
		return {"red": (r > 120) & (r > g + 60) & (r > b + 50), "green": (g > 150) & (g > r + 40) & (g > b + 40),
			"cyan": (g > 140) & (b > 140) & (r < np.minimum(g, b) - 50)}[kind]

	def near(self, mask, pixel, radius=3):
		x, y = (int(round(v)) for v in pixel)
		return bool(mask[max(0, y - radius):y + radius + 1, max(0, x - radius):x + radius + 1].any())

	def test_the_photo_is_drawn_1600_wide(self):
		out = self.drawn(self.features, {}, "plain")
		self.assertEqual(out.shape, (round(2000 * 1600 / 3000), 1600, 3))

	def test_curves_landmarks_and_marks_are_drawn_where_the_camera_sees_them(self):
		scale = 1600 / SIZE[0]
		entry = {"marks": {**marks(self.features, SIDE, DROOPED, ["nose_top_right"]), "flap_tip_right": [1500.0, 1700.0]}, "pose": DROOPED}
		out = self.drawn(self.features, entry, "drawn")
		green, cyan, red = (self.colour(out, k) for k in ("green", "cyan", "red"))
		spine = cam.project(SIDE, np.array(self.features.curve("spine")), CENTRE)[0]
		along = (3 * spine[0] + spine[1]) / 4   # clear of the spare landmark at its middle
		self.assertTrue(self.near(green, along * scale))
		landmark = cam.project(SIDE, self.features.landmark("tail_bottom_left")[None], CENTRE)[0][0]
		self.assertTrue(self.near(cyan, landmark * scale))
		# a mark's cross, and the line from it to its landmark where the pose puts it
		self.assertTrue(self.near(red, np.array([1500.0, 1700.0]) * scale))
		tip = cam.project(SIDE, self.features.landmark("flap_tip_right", DROOPED)[None], CENTRE)[0][0]
		self.assertTrue(self.near(red, (np.array([1500.0, 1700.0]) + tip) / 2 * scale))
		self.assertFalse(self.near(red, along * scale))

	def test_what_lies_behind_the_camera_is_not_drawn(self):
		# a curve from in front of the camera to behind it, and a landmark
		# behind it whose turned-about projection lands inside the photo
		side = np.cross(self.forward, [0, 1, 0])
		behind = self.eye - 3 * self.forward + 0.4 * side
		ahead = self.eye + 8 * self.forward - 0.6 * side
		for name, points, expect in (("ahead", [list(ahead), list(ahead + 0.5 * side)], True), ("crossing", [list(ahead), list(behind)], False)):
			root = self.root / name
			root.mkdir(exist_ok=True)
			features = build(root, {"curves": {"spine": {"points": points}}, "landmarks": {"spare": {"at": points[-1]}}})
			features.landmarks = {"spare": features.landmarks["spare"]}
			out = self.drawn(features, {}, name)
			self.assertEqual(bool(self.colour(out, "green").any()), expect, name)
			self.assertEqual(bool(self.colour(out, "cyan").any()), expect, name)
		pixel, depth = cam.project(SIDE, behind[None], CENTRE)
		self.assertLess(depth[0], 0)
		self.assertTrue(((pixel[0] > 0) & (pixel[0] < SIZE)).all())
		# nor a mark's join to a landmark behind the camera: its projection,
		# turned about through the photo's centre, would draw a red line
		# across the photo to it (the mark's own cross is still drawn)
		root = self.root / "join"
		root.mkdir(exist_ok=True)
		features = build(root, {"landmarks": {"spare": {"at": list(behind)}}})
		features.landmarks = {"spare": features.landmarks["spare"]}
		features.curves = {}
		mark = np.array([200.0, 1800.0])
		path = root / "o.jpg"
		resect.overlay(path, Image.new("L", SIZE), SIDE, CENTRE, features, {}, {"marks": {"spare": list(mark)}})
		with Image.open(path) as drawn:
			out = np.asarray(drawn.convert("RGB")).astype(int)
		red = self.colour(out, "red")
		scale = 1600 / SIZE[0]
		self.assertTrue(self.near(red, mark * scale))
		self.assertFalse(self.near(red, (mark + pixel[0]) / 2 * scale))


class MainTest(unittest.TestCase):
	# main(): each named photo's camera solved from its marks and written in
	# photos.py's --cameras form
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.root = Path(cls.folder.name)
		cls.features = build(cls.root)
		(cls.root / "references").mkdir()
		for name in ("side", "front"):
			Image.new("L", SIZE).save(cls.root / "references" / f"{name}.png")

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def catalogue(self, photos, name="catalogue.json"):
		(self.root / name).write_text(json.dumps({"frame": JET, "photos": photos}))
		return self.root / name

	def photos(self, side_marks=None):
		return {"side": {"file": "side.png", "marks": side_marks or marks(self.features, SIDE, DROOPED), "pose": DROOPED},
			"front": {"file": "front.png", "marks": marks(self.features, FRONT, {})}}

	def run_main(self, catalogue, *args):
		out = self.root / "cameras.json"
		out.unlink(missing_ok=True)
		argv, stdout = sys.argv, sys.stdout
		sys.argv = ["resect.py", str(catalogue), str(self.root / "m.glb"), str(self.root / "m.json"), str(self.root / "features.json"), str(out), *args]
		sys.stdout = io.StringIO()
		try:
			resect.main()
			return sys.stdout.getvalue(), json.loads(out.read_text())
		finally:
			sys.argv, sys.stdout = argv, stdout

	def test_solves_each_named_photo_in_the_order_given(self):
		printed, out = self.run_main(self.catalogue(self.photos()), "front", "side")
		self.assertEqual([e["photo"] for e in out], ["front", "side"])
		frame = mod.Frame(JET)
		for entry, truth, pose in zip(out, (FRONT, SIDE), ({}, DROOPED)):
			self.assertEqual((entry["file"], entry["size"], entry["pose"]), (f"{entry['photo']}.png", SIZE, pose))
			self.assertEqual(len(entry["camera"]), 8)
			np.testing.assert_allclose(cam.eye(np.array(entry["camera"])), cam.eye(truth), atol=1e-4)
			self.assertAlmostEqual(entry["camera"][0], 2500.0, delta=0.05)
			self.assertEqual(entry["rms"], 0.0)
			self.assertEqual(entry["field"], round(math.degrees(2 * math.atan(1500 / entry["camera"][0])), 2))
		self.assertAlmostEqual(out[1]["field"], math.degrees(2 * math.atan(1500 / 2500)), places=1)
		where = ", ".join(f"{v:.0f}" for v in frame.source(cam.eye(SIDE)))
		self.assertIn(f"side: 10 marks, rms 0.0 px, field {math.degrees(2 * math.atan(1500 / 2500)):.1f} deg, camera at {where} (station waterline buttline)\n", printed)

	def test_a_photo_posed_otherwise_than_its_marks_misses(self):
		# the side photo's marks taken with the flap drooped, catalogued at rest
		photos = self.photos()
		del photos["side"]["pose"]
		_, out = self.run_main(self.catalogue(photos), "side")
		self.assertGreater(out[0]["rms"], 5)

	def test_each_marks_miss_is_listed_worst_first(self):
		# one mark 30 px off where its landmark falls
		given = marks(self.features, SIDE, DROOPED)
		given["tail_top_left"] = [given["tail_top_left"][0] + 30, given["tail_top_left"][1]]
		printed, out = self.run_main(self.catalogue(self.photos(given)), "side")
		listed = [line.split() for line in printed.splitlines() if line.startswith("  ")]
		self.assertEqual(len(listed), 10)
		self.assertEqual(listed[0][0], "tail_top_left")
		misses = [float(line[1]) for line in listed]
		self.assertEqual(misses, sorted(misses, reverse=True))
		self.assertGreater(misses[0], 10)
		self.assertGreater(out[0]["rms"], 3)

	def test_distortion_is_solved_only_when_asked(self):
		# marks taken through a lens with k1 -0.3
		lens = SIDE.copy()
		lens[7] = -0.3
		photos = self.photos(marks(self.features, lens, DROOPED))
		self.assertGreater(np.abs(np.array(list(photos["side"]["marks"].values())) - list(marks(self.features, SIDE, DROOPED).values())).max(), 5)
		_, solved = self.run_main(self.catalogue(photos), "side", "--distortion")
		self.assertAlmostEqual(solved[0]["camera"][7], -0.3, delta=1e-3)
		self.assertLess(solved[0]["rms"], 0.1)
		_, plain = self.run_main(self.catalogue(photos), "side")
		self.assertEqual(plain[0]["camera"][7], 0.0)
		self.assertGreater(plain[0]["rms"], 0.5)

	def test_photos_are_read_from_the_references_folder_given(self):
		# a catalogue in a folder with no references beside it
		elsewhere = self.root / "elsewhere"
		(elsewhere / "catalogue").mkdir(parents=True, exist_ok=True)
		catalogue = elsewhere / "catalogue" / "catalogue.json"
		catalogue.write_text(json.dumps({"frame": JET, "photos": self.photos()}))
		with self.assertRaises(FileNotFoundError):
			self.run_main(catalogue, "side")
		_, out = self.run_main(catalogue, "side", "--references", str(self.root / "references"))
		self.assertEqual(out[0]["rms"], 0.0)

	def test_overlays_are_written_for_each_photo_when_asked(self):
		overlays = self.root / "overlays"
		self.run_main(self.catalogue(self.photos()), "side")
		self.assertFalse(overlays.exists())
		self.run_main(self.catalogue(self.photos()), "--overlays", str(overlays), "side", "front")
		self.assertEqual(sorted(p.name for p in overlays.iterdir()), ["front.jpg", "side.jpg"])
		with Image.open(overlays / "side.jpg") as drawn:
			self.assertEqual(drawn.size, (1600, round(2000 * 1600 / 3000)))

	def test_a_photo_with_too_few_marks_stops_the_run(self):
		photos = self.photos()
		photos["front"]["marks"] = dict(list(photos["front"]["marks"].items())[:4])
		with self.assertRaisesRegex(ValueError, r"^4 marks with landmarks, 6 needed$"):
			self.run_main(self.catalogue(photos), "front", "side")


if __name__ == "__main__":
	unittest.main()
