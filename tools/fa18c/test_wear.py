# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The wear read off the photos (wear.py), on a flat made-up side whose wear is
# known.
#
# usage: python3 -I test_wear.py
import json, sys, tempfile, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wear  # noqa: E402

BOX, SCALE = [[100, 200], [80, 140]], 2


class SideTest(unittest.TestCase):
	# A side 100 by 60 in, 20 in out: a dark smear at FS 130, WL 100, a letter
	# at FS 160, WL 120, a panel line at FS 180, and the light falling off along it
	@classmethod
	def setUpClass(cls):
		cls.layout = {"markings": {"code": {"kind": "star", "size": 12, "places": [{"face": "right", "at": [160, 120]}]}, "unit": ""}, "stencils": {},
			"panels": {"lines": [], "mirrored": [[[180, 80, 20], [180, 140, 20]]], "cast": []},
			"paint": {"wear": {"scale": SCALE, "box": BOX, "facing": 0.4, "reach": 0.5, "photos": ["one", "two"], "without": [{"faces": ["right"], "at": [115, 125], "size": [10, 4]}],
				"skin": [{"faces": ["right"], "points": [[90, 70], [210, 70], [210, 136], [90, 136]]}, {"faces": ["left"], "points": [[90, 70], [210, 70], [210, 160], [90, 160]]}]}}}
		cls.folder = Path(tempfile.mkdtemp())
		rows, columns = np.mgrid[0:240, 0:400]
		cls.stations, cls.heights = 100 + (columns + 0.5) / 4, 140 - (rows + 0.5) / 4
		smear = 1 - 0.2 * np.exp(-(((cls.stations - 130) / 2) ** 2 + ((cls.heights - 100) / 2) ** 2))
		cls.grey = 0.5 * smear * (1 - 0.3 * (cls.stations - 100) / 100)
		cls.grey[(np.abs(cls.stations - 160) < 6) & (np.abs(cls.heights - 120) < 6)] *= 0.4   # the letter
		cls.grey[(np.abs(cls.stations - 115) < 5) & (np.abs(cls.heights - 125) < 2)] *= 0.4   # the name
		cls.grey[np.abs(cls.stations - 180) < 0.3] *= 0.4
		cls.grey[cls.heights > 137] *= 0.3   # another part's shadow, along the top
		# the side upright to WL 110, over it leaning back 30 deg, its light half as much again
		cls.leaning = cls.heights > 110
		cls.grey *= np.where(cls.leaning, 1.5, 1.0)
		(cls.folder / "chart.json").write_text(json.dumps({"origin": [100.125, 139.875, 20], "right": [0.25, 0, 0], "down": [0, -0.25, 0], "size": [400, 240], "scale": 4}))
		np.save(cls.folder / "place.npy", np.stack([cls.stations, cls.heights, 20 - np.where(cls.leaning, (cls.heights - 110) * np.tan(np.radians(30)), 0)], -1).astype(np.float32))
		noise = np.random.default_rng(3)
		for name, start, facing in (("one", 0, 0.9), ("two", 0, 0.6), ("skipped", 0, 1.0)):
			grey = cls.grey * (1 + noise.normal(0, 0.01, cls.grey.shape)) * (1 if name != "skipped" else noise.uniform(0.5, 1.5, cls.grey.shape))
			face = np.full(grey.shape, facing)
			face[:, 380:] = 0.2   # turning away past FS 195
			np.savez(cls.folder / f"{name}.npz", grey=grey.astype(np.float16), facing=face.astype(np.float16), reach=np.ones(grey.shape, np.float16), origin=np.array([start, 0]))
		cls.wear, cls.out, cls.sure, cls.alike = wear.side(cls.folder, cls.layout, 1)

	def at(self, sheet, station, height):
		return float(sheet[int((140 - height) * SCALE), int((station - 100) * SCALE)])

	def test_a_smear_keeps_its_place_and_its_depth(self):
		self.assertAlmostEqual(self.at(self.wear, 130, 100), np.log(0.8), delta=0.05)
		self.assertLess(abs(self.at(self.wear, 145, 95)), 0.02)

	def test_the_light_falling_off_along_the_side_is_no_wear(self):
		clean = self.wear[60:100, 100:180]
		self.assertLess(abs(clean.mean()), 0.01)

	def test_the_light_turning_with_the_skin_is_no_wear(self):
		# either side of the bend at WL 110, clear of its corner
		for height in (105, 107, 113, 115):
			with self.subTest(height):
				self.assertLess(abs(self.at(self.wear, 145, height)), 0.03)

	def test_only_the_skin_named_is_read(self):
		# the shadow along the top, outside this side's skin, and nothing it
		# casts on the paint beside it
		self.assertLess(self.at(self.sure, 140, 139), 0.3)
		self.assertLess(abs(self.at(self.wear, 140, 134)), 0.03)

	def test_what_the_build_draws_and_the_names_leave_nothing(self):
		for what, station, height in (("letter", 160, 120), ("letter's edge", 155, 116), ("name", 115, 125), ("panel line", 180, 100)):
			with self.subTest(what):
				self.assertLess(abs(self.at(self.wear, station, height)), 0.03)

	def test_where_the_detail_is_read_only_what_is_broader_stays(self):
		# grain.py holds its marks against the paint within `wide`, so a mark
		# as fine as that must not be laid here too
		spec = {"scale": 8, "wide": 1.2}
		fine, broad = np.zeros((120, 200)), np.zeros((120, 200))
		fine[60:62, 100:102], broad[40:80, 80:120] = -0.3, -0.3
		known = np.full((480, 800), 128, np.uint8)
		self.assertLess(abs(wear.broad(fine, known, SCALE, spec)[60, 100]), 0.05)
		self.assertLess(wear.broad(broad, known, SCALE, spec)[60, 100], -0.27)
		known[:, 560:] = 0   # and where it is not, the wear is whole
		fine[60:62, 160:162] = -0.3
		self.assertAlmostEqual(wear.broad(fine, known, SCALE, spec)[60, 160], -0.3, delta=0.01)

	def test_how_far_out_and_how_well_known(self):
		self.assertAlmostEqual(self.at(self.out, 130, 100), 20, delta=0.01)
		self.assertGreater(self.at(self.sure, 130, 100), 0.95)
		self.assertLess(self.at(self.sure, 199, 100), 0.05)   # the skin turned from every photo

	def test_two_photos_of_one_smear_agree(self):
		self.assertEqual(list(self.alike), ["one two"])
		self.assertGreater(self.alike["one two"][1], 0.5)

	def test_the_photo_that_sees_the_skin_best_is_the_one_read(self):
		# a second photo, square on but coarse, that saw no smear, beside the
		# first at twice its detail
		folder = Path(tempfile.mkdtemp())
		for name in ("chart.json", "place.npy"):
			(folder / name).write_bytes((self.folder / name).read_bytes())
		sheet = lambda value: np.full(self.grey.shape, value, np.float16)
		np.savez(folder / "one.npz", grey=self.grey.astype(np.float16), facing=sheet(0.9), reach=sheet(2.0), origin=np.array([0, 0]))
		np.savez(folder / "two.npz", grey=np.where(np.hypot(self.stations - 130, self.heights - 100) < 12, 0.5, self.grey).astype(np.float16), facing=sheet(0.9), reach=sheet(1.0), origin=np.array([0, 0]))
		self.assertAlmostEqual(self.at(wear.side(folder, self.layout, 1)[0], 130, 100), self.at(self.wear, 130, 100), delta=0.02)

	def test_red_holds_the_factor(self):
		for factor in (0.75, 0.9, 1.0, 1.2):
			self.assertAlmostEqual(float(wear.level(wear.red(factor))), factor, delta=0.003)


if __name__ == "__main__":
	unittest.main()
