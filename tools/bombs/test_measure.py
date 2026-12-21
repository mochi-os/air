# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_measure.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import measure  # noqa: E402

DIAMETER, SPACING, LUG = 10.8, 14.0, 27.5


def radius(station):
	# a round's profile: the nose face 2.7 in off the axis, out to the case's
	# 5.4 by station 13.5, held to 45, in to 4.2 at 60
	if station < 13.5:
		return 2.7 + 0.2 * station
	if station < 45:
		return 5.4
	return 5.4 - 0.08 * (station - 45)


def photo(yaw=0.2, distance=40000.0, focal=400000.0, roll=0.0):
	# A round photographed through a pinhole, its axis level, turned `yaw`
	# radians out of the image plane (nose toward the camera), its station 30
	# `distance` inches in front of it; the image turned `roll` radians. The
	# outline is each ring's top and bottom (where a turn about the vertical
	# keeps them), sampled densely and read at every column
	c, s = math.cos(yaw), math.sin(yaw)

	def place(station, up):
		along = 30.0 - station
		x, y, z = along * c, up, distance - along * s
		u, v = focal * x / z, -focal * y / z
		return [2000 + u * math.cos(roll) - v * math.sin(roll), 1500 + u * math.sin(roll) + v * math.cos(roll)]

	stations = np.linspace(0, 62, 6200)
	outline = {}
	for edge, sign in (("top", 1), ("bottom", -1)):
		points = np.array([place(t, sign * radius(t)) for t in stations])
		order = np.argsort(points[:, 0])
		xs, ys = points[order, 0], points[order, 1]
		outline[edge] = {str(x): float(np.interp(x, xs, ys)) for x in range(int(xs.min()) + 1, int(xs.max()))}
	columns = lambda a, b: [int(place(a, 0)[0]), int(place(b, 0)[0])]
	parallel = sorted(columns(20, 40))
	entry = {"file": "synthetic", "marks": {"nose": place(0, radius(0)), "lug_forward": place(LUG, 5.4), "lug_aft": place(LUG + SPACING, 5.4),
		"joint": place(60, radius(60))}, "known": ["lug_forward", "lug_aft"], "axis": [sorted(columns(2, 58))], "parallel": parallel}
	return entry, outline, place


class MeasureTest(unittest.TestCase):
	def test_turned_through_a_long_lens(self):
		# 0.2 rad toward the camera: the lugs read short along, and the stations
		# still come out true from them, the radii from the diameter
		entry, outline, _ = photo()
		entry["level"] = True
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		self.assertAlmostEqual(result["marks"]["lug_forward"]["station"], LUG, delta=0.02)
		self.assertAlmostEqual(result["marks"]["joint"]["station"], 60, delta=0.05)
		self.assertAlmostEqual(result["scale"]["along"] / result["scale"]["across"], math.cos(0.2), delta=0.002)
		for edge in ("top", "bottom"):
			for station, r, _ in result["profile"][edge]:
				if 1 < station < 59:
					self.assertAlmostEqual(r, radius(station), delta=0.03, msg=f"{edge} at {station:.2f}")

	def test_close_and_turned(self):
		# a close camera: the widths shrink toward the far end, and the stations
		# follow the projective map rather than a constant scale
		entry, outline, _ = photo(yaw=0.4, distance=400.0, focal=4000.0)
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		self.assertAlmostEqual(result["marks"]["joint"]["station"], 60, delta=0.1)
		self.assertAlmostEqual(result["marks"]["nose"]["station"], 0, delta=0.01)
		# held level, the same photo reads the far stations wrong
		entry["level"] = True
		self.assertGreater(abs(measure.measure(entry, outline, DIAMETER, SPACING)["marks"]["joint"]["station"] - 60), 0.3)

	def test_one_edge_reads_the_profile(self):
		# a stretch where the bottom is lost still reads from the top, and the
		# parallel stretch's width from twice the top's distance off the axis
		entry, outline, place = photo()
		entry["level"] = True
		lost = sorted([int(place(5, 0)[0]), int(place(45, 0)[0])])
		entry["skip_bottom"] = [lost]
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		near = [r for s, r, _ in result["profile"]["top"] if 9.5 < s < 10.5]
		self.assertTrue(near)
		self.assertAlmostEqual(float(np.median(near)), radius(10), delta=0.03)
		self.assertFalse([s for s, _, x in result["profile"]["bottom"] if lost[0] < x < lost[1]])

	def test_the_image_turned(self):
		# the round lying across the frame at a slant reads the same
		entry, outline, _ = photo(roll=0.05)
		entry["level"] = True
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		self.assertAlmostEqual(result["marks"]["joint"]["station"], 60, delta=0.1)

	def test_square_with_no_known_marks(self):
		# a round lying across the line of sight with no marks a cited
		# distance apart: its stations take the scale across from the
		# diameter; turned, they read short by the turn's cosine
		entry, outline, _ = photo(yaw=0.0)
		del entry["known"]
		entry["level"] = True
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		self.assertAlmostEqual(result["marks"]["lug_forward"]["station"], LUG, delta=0.05)
		self.assertAlmostEqual(result["marks"]["joint"]["station"], 60, delta=0.1)
		entry, outline, _ = photo(yaw=0.2)
		del entry["known"]
		entry["level"] = True
		self.assertAlmostEqual(measure.measure(entry, outline, DIAMETER, SPACING)["marks"]["joint"]["station"], 60 * math.cos(0.2), delta=0.1)

	def test_its_own_spacing(self):
		# an entry whose known marks are not the lugs names its own cited
		# distance between them: the nose face and the joint, 60 in apart
		entry, outline, _ = photo()
		entry["level"] = True
		entry["known"] = ["nose", "joint"]
		entry["spacing"] = 60.0
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		self.assertAlmostEqual(result["marks"]["lug_forward"]["station"], LUG, delta=0.05)

	def test_stations_only(self):
		entry, outline, _ = photo()
		entry["profile"] = False
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		self.assertEqual(result["profile"], {})
		self.assertEqual(measure.medians([result]), [])

	def test_too_few_columns(self):
		entry, outline, _ = photo()
		entry["axis"] = [[0, 5]]
		with self.assertRaises(ValueError):
			measure.measure(entry, outline, DIAMETER, SPACING)


class TraceTest(unittest.TestCase):
	def test_edges_to_a_fraction_of_a_pixel(self):
		# a light body between rows 40.5 and 80.5 on a dark ground, its top
		# edge's step spread over two rows
		pixels = np.full((120, 60, 3), 0.1)
		pixels[41:81] = 0.8
		pixels[40] = 0.1 + 0.7 * 0.5
		box = [100, 200, 160, 320]
		edges = {"top": {"guide": [[100, 238], [159, 238]], "reach": 8}, "bottom": {"guide": [[100, 282], [159, 282]], "reach": 8}}
		rows = measure.trace(pixels, box, edges)
		self.assertEqual(len(rows["top"]), 60)
		for y in list(rows["top"].values())[5:-5]:
			self.assertAlmostEqual(y, 200 + 40.0, delta=0.15)
		for y in list(rows["bottom"].values())[5:-5]:
			self.assertAlmostEqual(y, 200 + 80.5, delta=0.15)

	def test_sense_picks_the_step(self):
		# two steps within reach: a dark stripe above the body; "rise" takes the
		# stripe's lower edge (dark above, light below), not its upper one
		pixels = np.full((80, 20, 3), 0.8)
		pixels[30:36] = 0.1
		box = [0, 0, 20, 80]
		rows = measure.trace(pixels, box, {"top": {"guide": [[0, 33], [19, 33]], "reach": 8, "sense": "rise"}})
		self.assertAlmostEqual(rows["top"][10], 35.5, delta=0.2)
		rows = measure.trace(pixels, box, {"top": {"guide": [[0, 33], [19, 33]], "reach": 8, "sense": "fall"}})
		self.assertAlmostEqual(rows["top"][10], 29.5, delta=0.2)


class BandsTest(unittest.TestCase):
	def test_crossings(self):
		# grey paint with yellow bands over columns 20-40 and 60-80 (each
		# boundary column half and half), read along a row inside the body
		pixels = np.full((40, 100, 3), 0.6)
		yellow = np.array([0.85, 0.7, 0.1])
		for a, b in ((20, 40), (60, 80)):
			pixels[:, a + 1:b] = yellow
			pixels[:, a] = pixels[:, b] = (yellow + 0.6) / 2
		top = {x: 5.0 for x in range(100)}
		found = measure.bands(pixels, [0, 0, 100, 40], top, [2, 97], 10)
		self.assertEqual(len(found), 4)
		for got, want in zip(found, [20, 40, 60, 80]):
			self.assertAlmostEqual(got, want, delta=0.3)

	def test_turn_read_back(self):
		# rings 150 px across seen turned: each edge read below the top moves
		# along by sqrt(2 i R - i^2) times the turn's sine
		sine, radius_px, edges = 0.2, 150.0, [100.0, 170.0, 240.0]
		crossings = {str(i): [x - sine * math.sqrt(2 * i * radius_px - i * i) for x in edges] for i in (3, 5, 8, 12, 16, 20)}
		found, got = measure.edged(crossings, lambda x: radius_px)
		self.assertAlmostEqual(got, sine, places=6)
		for f, e in zip(found, edges):
			self.assertAlmostEqual(f, e, places=4)

	def test_turn_needs_two_insets(self):
		with self.assertRaises(ValueError):
			measure.edged({"3": [1.0, 2.0], "5": [1.0]}, lambda x: 100.0)


def lens(yaw=0.25, distance=420.0, focal=10000.0):
	# photo()'s camera, close through a lens of known focal length, and the
	# near halves of two rings (stations 16 and 42) and a trace of the top
	# outline over stations 50-58 seen through it
	entry, outline, place = photo(yaw=yaw, distance=distance, focal=focal)
	c, s = math.cos(yaw), math.sin(yaw)

	def point(station, up, side):
		# side: toward the camera, square to the axis
		along = 30.0 - station
		x, y, z = along * c - side * s, up, distance - along * s - side * c
		return [2000 + focal * x / z, 1500 - focal * y / z]

	rings = {}
	for name, station in (("front", 16.0), ("back", 42.0)):
		rings[name] = [point(station, radius(station) * math.sin(a), radius(station) * math.cos(a)) for a in np.linspace(-1.45, 1.45, 60)]
		entry["marks"][name] = {"guide": []}
	outline["rings"] = rings
	outline["traces"] = {"top": [place(t, radius(t)) for t in np.linspace(50, 58, 40)]}
	entry.update(focal=focal, principal=[2000, 1500], traces={"top": {}})
	return entry, outline


class LensTest(unittest.TestCase):
	def test_the_rings_read_the_turn_and_the_lens_the_diameter(self):
		# the rings' near halves bulge by the turn: the turn at the photo's
		# centre comes back, the stations hold, and the diameter is read across
		# by the lens alone, not taken from the cited one
		entry, outline = lens()
		result = measure.measure(entry, outline, 99.0, SPACING)
		for name, turn in result["turns"].items():
			self.assertAlmostEqual(turn, math.degrees(0.25), delta=0.3, msg=name)
		self.assertAlmostEqual(result["diameter"], DIAMETER, delta=0.05)
		self.assertAlmostEqual(result["marks"]["joint"]["station"], 60, delta=0.1)
		self.assertAlmostEqual(result["marks"]["front"]["station"], 16, delta=0.1)
		self.assertAlmostEqual(result["marks"]["back"]["station"], 42, delta=0.1)

	def test_a_trace_reads_stations_and_distances(self):
		entry, outline = lens()
		result = measure.measure(entry, outline, DIAMETER, SPACING)
		rows = result["traces"]["top"]
		self.assertEqual(len(rows), 40)
		for (station, off), want in zip(rows, np.linspace(50, 58, 40)):
			self.assertAlmostEqual(station, want, delta=0.1)
			self.assertAlmostEqual(off, radius(want), delta=0.05)

	def test_a_level_reading_of_the_same_photo_misses(self):
		# without the lens the close photo's far stations read wrong
		entry, outline = lens()
		del entry["focal"]
		entry["level"] = True
		self.assertGreater(abs(measure.measure(entry, outline, DIAMETER, SPACING)["marks"]["joint"]["station"] - 60), 0.3)


class FollowTest(unittest.TestCase):
	def slant(self):
		# a light body below the line y = 20 + 0.5 x, its edge spread over the
		# pixel it crosses (a pixel's value lies at its index, as sample() reads)
		ys, xs = np.mgrid[0:80, 0:80]
		light = np.clip(ys - (20 + 0.5 * xs) + 0.5, 0, 1)
		return np.repeat((0.1 + 0.7 * light)[..., None], 3, -1)

	def test_an_edge_in_any_direction(self):
		pixels = self.slant()
		found = measure.follow(pixels, [100, 200, 180, 280], {"guide": [[110, 227], [170, 257]], "reach": 6})
		self.assertGreater(len(found), 50)
		# each point's miss square to the edge: unbiased, every one within a fifth of a pixel
		found = np.array(found)
		miss = ((found[:, 1] - 200) - (20 + 0.5 * (found[:, 0] - 100))) / math.sqrt(1.25)
		self.assertLess(abs(float(miss.mean())), 0.03)
		self.assertLess(float(np.abs(miss).max()), 0.2)

	def test_the_sense_reads_along_the_guides_right(self):
		# a dark stripe over rows 30-35 of a light ground: going left to right
		# the normal looks down, so "rise" (brightening along it) is the
		# stripe's lower edge; drawn right to left it looks up, the upper edge
		pixels = np.full((80, 40, 3), 0.8)
		pixels[30:36] = 0.1
		lower = measure.follow(pixels, [0, 0, 40, 80], {"guide": [[5, 33], [35, 33]], "reach": 8, "sense": "rise"})
		upper = measure.follow(pixels, [0, 0, 40, 80], {"guide": [[35, 33], [5, 33]], "reach": 8, "sense": "rise"})
		self.assertAlmostEqual(float(np.median([y for _, y in lower])), 35.5, delta=0.3)
		self.assertAlmostEqual(float(np.median([y for _, y in upper])), 29.5, delta=0.3)
		fall = measure.follow(pixels, [0, 0, 40, 80], {"guide": [[5, 33], [35, 33]], "reach": 8, "sense": "fall"})
		self.assertAlmostEqual(float(np.median([y for _, y in fall])), 29.5, delta=0.3)


class LineTest(unittest.TestCase):
	def test_a_line_through_points_drops_the_stray(self):
		t = np.linspace(0, 50, 30)
		points = np.stack([10 + t * 0.8, 5 + t * 0.6], 1)
		points[12] += [-6, 8]
		centre, direction, rms = measure.line(points)
		self.assertAlmostEqual(abs(float(direction @ [0.8, 0.6])), 1.0, places=6)
		self.assertLess(rms, 1e-6)
		off = centre - [10, 5]
		self.assertAlmostEqual(float(off[0] * 0.6 - off[1] * 0.8), 0.0, places=6)

	def test_two_lines_meet(self):
		first = (np.array([0.0, 0.0]), np.array([1.0, 1.0]) / math.sqrt(2))
		second = (np.array([10.0, 0.0]), np.array([0.0, 1.0]))
		np.testing.assert_allclose(measure.meet(first, second), [10, 10])


class ArcTest(unittest.TestCase):
	def test_a_rings_near_half(self):
		# x = 300 + 0.05 (y - 200) - 12 sqrt(1 - ((y - 200) / 50)^2), its ends
		# on the outline's top (150) and bottom (250)
		y = np.linspace(152, 248, 50)
		x = 300 + 0.05 * (y - 200) - 12 * np.sqrt(1 - ((y - 200) / 50) ** 2)
		top = {k: 150.0 for k in range(250, 350)}
		bottom = {k: 250.0 for k in range(250, 350)}
		centre, bulge, half = measure.arc(np.stack([x, y], 1), top, bottom)
		np.testing.assert_allclose(centre, [300, 200], atol=1e-6)
		self.assertAlmostEqual(bulge, 12, places=6)
		self.assertAlmostEqual(half, 50, places=6)


class PlanformTest(unittest.TestCase):
	def test_an_x_tails_fins_seen_turned(self):
		# a pair of opposite fins at 45 and 225 deg roll, seen with the round
		# turned 0.3 rad: their tips 7.55 in off the axis, trailing edges at
		# 84.15, leading edges from (71.8, 2.53) to (76.8, 7.55)
		k, turn = 20.0, 0.3

		def pixel(fin, station, d):
			roll = math.radians(45 if fin == "upper" else 225)
			return [station * k * math.cos(turn) + d * math.sin(roll) * math.sin(turn) * k, 500 - d * math.cos(roll) * k]

		def run(a, b):
			return lambda fin: [pixel(fin, a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for f in np.linspace(0, 1, 12)]

		edges = {"tip": run((75, 7.55), (86, 7.55)), "leading": run((71.8, 2.53), (77.8, 8.55)), "trailing": run((84.15, 1.0), (84.15, 8.5))}
		traced = {f"{fin}_{edge}": draw(fin) for fin in ("upper", "lower") for edge, draw in edges.items()}
		frame = lambda p: (float(p[0]), 500 - float(p[1]))
		out = measure.planform({"opposite": ["upper", "lower"], "fins": ["upper", "lower"]}, traced, frame, lambda u: u / (k * math.cos(turn)), 7.55)
		self.assertAlmostEqual(out["axis"]["trailing"]["station"], 84.15, delta=0.01)
		self.assertAlmostEqual(out["axis"]["leading"]["station"], 76.8, delta=0.02)
		for fin in ("upper", "lower"):
			self.assertAlmostEqual(out[fin]["tip"]["trailing"], 84.15, delta=0.01)
			self.assertAlmostEqual(out[fin]["tip"]["leading"], 76.8, delta=0.02)
			self.assertAlmostEqual(out[fin]["leading"]["angle"], math.degrees(math.atan(6 / 6.02)), delta=0.05)
			self.assertAlmostEqual(out[fin]["trailing"]["angle"], 0.0, delta=0.05)
			self.assertAlmostEqual(out[fin]["trailing"]["station"], 84.15, delta=0.01)


class StippleTest(unittest.TestCase):
	def test_spread_and_length_of_a_known_grain(self):
		# white noise blurred by 3 pixels at 0.01 in a pixel: its
		# autocorrelation is a Gaussian of 3 sqrt(2) pixels, falling to 0.1 at
		# 2 sqrt(ln 10) times the blur, 0.091 in; the spread is relative, so a
		# brighter patch reads the same
		rng = np.random.default_rng(3)
		grain = measure.smooth(rng.normal(size=(260, 260)), 3.0)
		lum = 0.5 * (1 + 0.05 * grain / grain.std())
		spread, lengths = measure.stipple(lum, 0.01)
		self.assertAlmostEqual(spread, 0.05, delta=0.006)
		for length in lengths:
			self.assertAlmostEqual(length, 0.01 * 3.0 * 2 * math.sqrt(math.log(10)), delta=0.015)
		self.assertAlmostEqual(measure.stipple(2 * lum, 0.01)[0], spread, places=9)

	def test_the_bumps_spread_grows_with_their_depth(self):
		shallow = measure.stipple(measure.bumped(0.12, 0.003, 0.0085, 160), 0.0085)[0]
		deep = measure.stipple(measure.bumped(0.12, 0.006, 0.0085, 160), 0.0085)[0]
		self.assertAlmostEqual(deep / shallow, 2.0, delta=0.15)



class DomeTest(unittest.TestCase):
	def test_a_sphere_read_back_from_its_silhouette(self):
		angles = np.radians(np.linspace(100, 180, 40))
		rows = np.stack([0.9 + 2.4 * np.cos(angles), 2.4 * np.sin(angles)], 1)
		centre, radius, rms = measure.dome(rows)
		self.assertAlmostEqual(centre, 0.9, 6)
		self.assertAlmostEqual(radius, 2.4, 6)
		self.assertAlmostEqual(rms, 0.0, 6)


class CatalogueTest(unittest.TestCase):
	# What the catalogue's own traces read (photos.json, outlines.json): every
	# trace marked a dome, and the MXU-735 plug's head on the cart's round,
	# which the model wore before its DSU-33 and the measurer is still held to
	PLUG = 4.38   # the MXU-735's cited width, inches (FLIS: references.json nsn1325012144314)

	@classmethod
	def setUpClass(cls):
		catalogue = json.loads((HERE / "photos.json").read_text())["photos"]
		outlines = json.loads((HERE / "outlines.json").read_text())
		facts = json.loads((HERE / "facts.json").read_text())
		spec = facts["blu111"]
		cls.domes = {}
		for name, entry in catalogue.items():
			marked = [part for part, trace in entry.get("traces", {}).items() if trace.get("dome")]
			if marked:
				result = measure.measure(entry, outlines[name], spec["diameter"]["value"], spec["lugs"]["spacing"]["value"], spec["span"]["value"])
				cls.domes.update({(name, part): np.array(result["traces"][part]) for part in marked})
		cls.plug = cls.domes[("dvids2900903-cart", "plug")]
		cls.centre, cls.radius, cls.rms = measure.dome(cls.plug)

	def test_every_domes_trace_runs_over_its_tip(self):
		# a silhouette traced over a round head crosses the axis at its tip:
		# one that stops short of it has followed something inside the outline
		for (name, part), rows in self.domes.items():
			with self.subTest(photo=name, trace=part):
				self.assertLess(rows[:, 1].min(), 0.1)

	def test_every_domes_trace_lies_on_one_sphere(self):
		for (name, part), rows in self.domes.items():
			with self.subTest(photo=name, trace=part):
				self.assertLess(measure.dome(rows)[2], 0.08)

	def test_the_plugs_head_meets_the_face_at_its_cited_width(self):
		self.assertAlmostEqual(2 * math.sqrt(self.radius ** 2 - self.centre ** 2), self.PLUG, delta=0.1)


if __name__ == "__main__":
	unittest.main()
