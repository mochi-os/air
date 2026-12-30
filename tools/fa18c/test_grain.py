# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The paint's fine detail read off the photos (grain.py), on a flat made-up side
# photographed by a made-up camera.
#
# usage: python3 -I test_grain.py
import contextlib, io, math, sys, unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import grain  # noqa: E402

SCALE = 8
BOX = [[100, 160], [80, 120]]
SKIN = [[105, 85], [155, 85], [155, 115], [105, 115]]


def quad(fore, aft, low, high, out):
	# Two faces upright at a buttline
	a, b, c, d = [fore, low, out], [aft, low, out], [aft, high, out], [fore, high, out]
	return [[a, b, c], [a, c, d]]


class FineTest(unittest.TestCase):
	# What stands out of the light within an inch or so
	def setUp(self):
		rng = np.random.default_rng(2)
		rows, columns = np.mgrid[0:240, 0:320]
		self.known = np.ones((240, 320), bool)
		self.light = rng.normal(0, 0.03, (240, 320)) + 0.4 * columns / 320   # the photo's noise, and light falling off across it
		self.light[:, 160:162] -= 0.4   # a panel line

	def test_a_line_stays_whole_and_the_light_and_the_noise_go(self):
		out, sure = grain.fine(self.light, self.known, SCALE, 1.2)
		self.assertTrue(sure[20:-20, 20:-20].all())
		self.assertLess(np.median(out[20:-20, 160:162]), -0.28)
		self.assertLess(abs(out[20:-20, 20:60].mean() - out[20:-20, 260:300].mean()), 0.005)
		self.assertLess(out[20:-20, 40:120].std(), 0.012)   # of 0.03

	def test_the_light_falling_off_round_a_corner_is_no_mark(self):
		# as steep as a mark is deep within two inches, and so not taken for marks
		self.light += np.minimum(0, 0.025 * (40 - np.arange(320)))
		out, _ = grain.fine(self.light, self.known, SCALE, 1.2)
		self.assertLess(abs(out[20:-20, 60:140].mean()), 0.01)
		self.assertLess(abs(out[20:-20, 34:50].mean()), 0.06)

	def test_what_is_not_known_marks_nothing_beside_it(self):
		self.known[:, 80:120] = False
		self.light[:, 80:120] = -3.0
		out, sure = grain.fine(self.light, self.known, SCALE, 1.2)
		self.assertFalse(sure[:, 80:120].any())
		self.assertLess(np.abs(out[20:-20, 70:80]).max(), 0.1)

	def test_the_sheets_bytes(self):
		got = grain.code(np.array([0.0, -1.0, 1.0, -5.0, 5.0, 0.5, 0.5]), np.array([1, 1, 1, 1, 1, 1, 0], bool), 1.0)
		self.assertEqual(got.tolist(), [128, 1, 255, 1, 255, 192, 0])


class DrawnTest(unittest.TestCase):
	# What the build draws itself is left out, on the side it draws it
	def setUp(self):
		self.stations, self.heights = np.meshgrid(100 + (np.arange(480) + 0.5) / SCALE, 120 - (np.arange(320) + 0.5) / SCALE)
		self.layout = {"stencils": {"warning": {"at": [112, 90], "size": [6, 4]}, "note": ""}, "paint": {"grain": {"without": [{"faces": ["left"], "at": [130, 115], "size": [4, 2]}]}},
			"markings": {"note": "", "code": {"kind": "word", "text": "L", "size": 12, "ink": [0.4, 0.4, 0.4], "places": [{"face": face, "at": [140, 105]} for face in ("right", "left")]},
				"letter": {"kind": "traced", "places": [{"face": "right", "at": [120, 105], "outlines": [[[[118, 102], [122, 102], [120, 108]]]]}]}}}
		self.jet = mock.Mock(has=lambda name: False)

	def at(self, sign, station, height):
		out = grain.drawn(self.jet, self.layout, sign, self.stations, self.heights)
		return bool(out[int((120 - height) * SCALE), int((station - 100) * SCALE)])

	def test_a_word_reads_left_to_right_on_either_side(self):
		# an L, its stem aft on the right side and forward on the left
		for sign, stem, end in ((1, 143, 137), (-1, 137, 143)):
			with self.subTest(sign):
				self.assertEqual([self.at(sign, stem, 108), self.at(sign, end, 100), self.at(sign, end, 108)], [True, True, False])

	def test_a_traced_marking_a_stencil_and_a_fitting(self):
		for what, sign, station, height, left_out in (("the letter", 1, 120, 104, True), ("beside its slope", 1, 118, 107, False), ("the other side", -1, 120, 104, False),
				("a stencil", 1, 112, 90, True), ("clear of it", 1, 112, 94, False), ("a fitting", -1, 130, 115, True), ("not on the right", 1, 130, 115, False)):
			with self.subTest(what):
				self.assertEqual(self.at(sign, station, height), left_out)

	def test_a_round_fitting_leaves_the_corners_of_its_box(self):
		self.layout["paint"]["grain"]["without"] = [{"faces": ["right"], "at": [130, 100], "size": [8, 8], "round": True}]
		self.assertEqual([self.at(1, *place) for place in ((130, 103.5), (133.5, 100), (133.5, 103.5))], [True, True, False])

	def test_another_face_leaves_out_only_what_is_named_on_it(self):
		self.layout["paint"]["grain"]["without"] = [{"faces": ["inner"], "at": [130, 100], "size": [4, 4]}, {"faces": ["left"], "at": [110, 100], "size": [4, 4]}]
		out = grain.drawn(self.jet, self.layout, -1, self.stations, self.heights, "inner")
		at = lambda station, height: bool(out[int((120 - height) * SCALE), int((station - 100) * SCALE)])
		self.assertEqual([at(130, 100), at(110, 100), at(137, 108)], [True, False, False])

	def test_the_radome_caps_joint(self):
		self.layout["paint"]["cap"] = {"station": 110.0, "waterline": 100.0, "lean": 0.1, "seam": {"width": 0.4}}
		self.assertEqual([self.at(1, *place) for place in ((110, 100), (109, 110), (110, 110), (112, 100))], [True, True, False, False])

	def test_a_doors_seam(self):
		self.jet = mock.Mock(has=lambda name: name == "speedbrake")
		with mock.patch.object(grain.check, "seams", lambda jet, name: [(np.array([125.0, 85.0, 20.0]), np.array([125.0, 95.0, 20.0]))]):
			self.assertTrue(self.at(1, 125.3, 90))
			self.assertFalse(self.at(1, 126.2, 90))
			self.assertFalse(self.at(-1, 125.3, 90))


class SideTest(unittest.TestCase):
	# A side 20 in out photographed from 10 m off it, 10 pixels an inch: a line at
	# FS 125, a fastener at FS 135, WL 105, and a scoop before the skin at FS 145
	@classmethod
	def setUpClass(cls):
		away = 10.0
		eye = grain.check.FRAME.model(np.array([[130.0, 100.0, 20.0]]))[0] + [0, 0, away]
		# looking to port, forward to its right: a half turn about the station axis
		cls.cameras = {"one": {"photo": "one", "size": [600, 400], "camera": [10 / 0.0254 * away, math.pi, 0, 0, -eye[0], eye[1], eye[2]]}}
		x, y = np.meshgrid(np.arange(600), np.arange(400))
		stations, heights = 130 - (x - 300) / 10, 100 - (y - 200) / 10
		cls.photo = 120 * (1 + 0.3 * (stations - 130) / 30) * (1 + np.random.default_rng(4).normal(0, 0.01, x.shape))
		cls.photo[np.abs(stations - 125) < 0.16] *= 0.5
		cls.photo[np.hypot(stations - 135, heights - 105) < 0.25] *= 0.4
		cls.photo[(np.abs(stations - 145) < 2) & (np.abs(heights - 95) < 2)] = 10
		cls.layout = {"markings": {}, "stencils": {}, "paint": {"grain": {"scale": SCALE, "box": BOX, "span": 1.0, "wide": 1.2, "without": [{"faces": ["right"], "at": [145, 95], "size": [6, 6]}],
			"skin": [{"photo": "one", "face": "right", "points": SKIN}, {"photo": "none", "face": "left", "points": SKIN}]}}}
		cls.tris = np.array(quad(90, 170, 70, 130, 20) + quad(90, 170, 70, 130, 5) + quad(90, 170, 70, 130, -20), float)
		cls.sheet = cls.read(cls.tris)

	@classmethod
	def read(cls, tris):
		with contextlib.redirect_stdout(io.StringIO()):
			return grain.side(mock.Mock(has=lambda name: False), tris, cls.layout, 1, cls.cameras, lambda name: cls.photo)

	def at(self, sheet, station, height):
		return int(sheet[int((120 - height) * SCALE), int((station - 100) * SCALE)])

	def test_a_line_and_a_fastener_lie_where_the_photo_has_them(self):
		self.assertEqual(self.sheet.shape, (320, 480))
		for what, station, height in (("line", 125, 110), ("line's foot", 125, 90), ("fastener", 135, 105)):
			with self.subTest(what):
				self.assertLess(self.at(self.sheet, station, height), 128 - 45)
		for station, height in ((115, 100), (124, 110), (126, 90), (135, 107), (150, 110)):   # a line's own dark must not lighten what is beside it
			with self.subTest((station, height)):
				self.assertLess(abs(self.at(self.sheet, station, height) - 128), 4)

	def test_only_the_skin_named_and_not_a_fitting_is_read(self):
		self.assertEqual([self.at(self.sheet, *place) for place in ((103, 100), (130, 118), (157, 100), (145, 95))], [0, 0, 0, 0])

	def test_the_fins_inner_sheet_holds_its_detail_over_where_it_stands(self):
		# the right fin's inner face 5 in out, read from port of it
		away, layout = 10.0, {"markings": {}, "stencils": {}, "paint": {"grain": dict(self.layout["paint"]["grain"], without=[],
			inner={"box": [[110, 150], [85, 115]], "scale": SCALE, "parts": ["fin_right"]}, skin=[{"photo": "one", "face": "inner", "points": SKIN}])}}
		eye = grain.check.FRAME.model(np.array([[130.0, 100.0, 5.0]]))[0] - [0, 0, away]
		cameras = {"one": {"photo": "one", "size": [600, 400], "camera": [10 / 0.0254 * away, 0, 0, math.pi, eye[0], eye[1], -eye[2]]}}
		tris = np.array(quad(90, 170, 70, 130, 5), float)[:, ::-1]
		x, y = np.meshgrid(np.arange(600), np.arange(400))
		photo = 120.0 * (1 + np.random.default_rng(4).normal(0, 0.01, x.shape))
		photo[np.abs(x - 250) < 1.6] *= 0.5   # a line at FS 125, forward to its left
		jet = mock.Mock(has=lambda name: False, textured=lambda names: (tris, None))
		with contextlib.redirect_stdout(io.StringIO()):
			sheet = grain.inner(jet, layout, cameras, lambda name: photo)
		self.assertEqual(sheet.shape, (2 * 30 * SCALE, 40 * SCALE))
		self.assertEqual(set(np.unique(sheet[30 * SCALE:])), {5})
		at = lambda station, height: int(sheet[int((115 - height) * SCALE), int((station - 110) * SCALE)])
		self.assertLess(at(125, 100), 128 - 45)
		self.assertLess(abs(at(135, 100) - 128), 6)

	def test_the_left_fins_inner_face_is_read_from_starboard_below_the_rights(self):
		# the left fin's 5 in out, seen from starboard of it, a line at FS 135 on
		# it, and a plain piece forward of what the photo reads of it
		away = 10.0
		eye = grain.check.FRAME.model(np.array([[130.0, 100.0, -5.0]]))[0] + [0, 0, away]
		cameras = {"one": {"photo": "one", "size": [600, 400], "camera": [10 / 0.0254 * away, math.pi, 0, 0, -eye[0], eye[1], eye[2]]}}
		x, y = np.meshgrid(np.arange(600), np.arange(400))
		photo = 120.0 * (1 + np.random.default_rng(4).normal(0, 0.01, x.shape))
		photo[np.abs(x - 250) < 1.6] *= 0.5   # at FS 135, forward to its right
		read = [[122, 90], [148, 90], [148, 112], [122, 112]]
		inner = {"box": [[110, 150], [85, 115]], "scale": SCALE, "parts": ["fin_right"], "left": {"parts": ["fin_left"], "square": 0.2, "skin": [
			{"photo": "one", "face": "inner", "points": read}, {"plain": True, "face": "inner", "points": [[112, 90], [124, 90], [124, 112], [112, 112]]}]}}
		sides = {"fin_right": np.array(quad(90, 170, 70, 130, 5), float), "fin_left": np.array(quad(90, 170, 70, 130, -5), float)}
		jet = mock.Mock(has=lambda name: False, textured=lambda names: (sides[names[0]], None))
		for what, square, line in (("square on", 0.2, True), ("further round than its limit", 1.1, False)):
			with self.subTest(what):
				inner["left"]["square"] = square
				layout = {"markings": {}, "stencils": {}, "paint": {"grain": dict(self.layout["paint"]["grain"], without=[], inner=inner, skin=[])}}
				with contextlib.redirect_stdout(io.StringIO()):
					sheet = grain.inner(jet, layout, cameras, lambda name: photo)
				self.assertEqual(sheet.shape, (3 * 30 * SCALE, 40 * SCALE))
				at = lambda station, height: int(sheet[2 * 30 * SCALE + int((115 - height) * SCALE), int((station - 110) * SCALE)])
				self.assertEqual(at(135, 100) in range(1, 128 - 45), line)
				self.assertEqual([at(115, 100), at(145, 87)], [128, 0], "the plain piece, and off both")

	def test_skin_seen_edge_on_is_not_read(self):
		# leaning back 75 degrees from the camera
		a = quad(90, 170, 70, 130, 20)
		leaning = np.array(a, float)
		leaning[..., 2] += (100 - leaning[..., 1]) * math.tan(math.radians(75))
		self.assertGreater((self.sheet > 0).mean(), 0.5)
		self.assertEqual((self.read(leaning) > 0).sum(), 0)

	def test_the_skin_nearest_the_viewer_is_the_one_read(self):
		stations, heights = np.arange(100, 160, 0.5), np.arange(119, 81, -0.5)
		for sign, out in ((1, 20), (-1, -20)):
			with self.subTest(sign):
				got, normal = grain.skin(self.tris, sign, stations, heights)
				np.testing.assert_allclose(got, out)
				np.testing.assert_allclose(normal[..., 2], sign)


if __name__ == "__main__":
	unittest.main()
