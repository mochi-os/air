# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests the stores' paint (finish.py) on texels laid out by hand: a tank's
# skin, its nose off its photo and its filler cap, on the side the photos show it.
#
# usage: python3 -I test_finish.py
import ast, json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import finish  # noqa: E402

INCH = 0.0254
LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
SPEC = {k: {x: y for x, y in v.items() if x not in ("sheet", "face")} if isinstance(v, dict) else v for k, v in LAYOUT["stores"]["paint"].items()}   # the plain paint, without the photos the pylons, the tanks and the wingtip rails wear
GREY = np.array(LAYOUT["paint"]["lower"]) / 255


def nosed(sheet):
	# a tank's nose's sheet with its image, as build.py passes it
	from PIL import Image
	with Image.open(HERE / sheet["file"]) as image:
		return dict(sheet, image=np.asarray(image.convert("RGB"), np.float32))


SPEC["tank"]["nose"] = {node: dict(nose, sheet=nosed(nose["sheet"])) for node, nose in SPEC["tank"]["nose"].items()}
# a tank flying forward along Blender's x, level: its nose at the origin, its
# axis aft (-x), its up z; Blender's y is the jet's left
TANK = {"name": "tank_3", "kind": "tank", "nose": [0.0, 0.0, 0.0], "axis": [-1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]}
RADIUS = 14.5


def skin(stations, turns):
	# points on the tank's skin (metres, Blender's axes) at stations aft of
	# its nose and turns from the top toward the jet's right
	s, t = np.meshgrid(np.asarray(stations, float), np.radians(np.asarray(turns, float)), indexing="ij")
	return np.stack([-s * INCH, -np.sin(t) * RADIUS * INCH, np.cos(t) * RADIUS * INCH], -1)


def paint(where, layout=SPEC, occlusion=1.0, part=1):
	shape = where.shape[:-1]
	return finish.colour(layout, GREY, np.full(shape, occlusion), where, np.full(shape, part), [TANK, dict(TANK, kind="pylon")], np.full(shape, 0.1))


def luminance(c):
	return c @ np.array([0.2126, 0.7152, 0.0722])


class AlongTest(unittest.TestCase):
	def test_stations_run_aft_and_turns_toward_the_right(self):
		where = skin([10.0, 50.0], [0.0, 90.0, -90.0])
		station, turn, radius = finish.along(where.reshape(-1, 3), TANK)
		np.testing.assert_allclose(station, [10, 10, 10, 50, 50, 50], atol=1e-6)
		np.testing.assert_allclose(turn, [0, 90, -90, 0, 90, -90], atol=1e-6)
		np.testing.assert_allclose(radius, RADIUS, atol=1e-6)

	def test_the_right_is_the_jets_right(self):
		# Blender's -y is the jet's right (starboard)
		station, turn, _ = finish.along(np.array([[-0.5, -0.3, 0.0]]), TANK)
		self.assertAlmostEqual(float(turn[0]), 90.0, 6)


class ColourTest(unittest.TestCase):
	def test_plain_paint_is_the_grey_under_its_shading_and_light_wear(self):
		where = skin(np.linspace(40, 80, 80), np.linspace(-150, -60, 60))
		out = paint(where, occlusion=0.5)
		shaded = GREY * finish.depth(0.5)
		ratio = luminance(out) / luminance(shaded)
		spread = np.abs(ratio - np.median(ratio))
		np.testing.assert_allclose(np.median(out.reshape(-1, 3), 0), shaded * (1 + SPEC["wear"]["parts"] * finish.missile.shade(1)), rtol=0.03)
		self.assertLess(np.percentile(spread, 95), 0.1)
		self.assertGreater(spread.max(), 0.005)   # not flat: the mottle and grain are there

	def test_noise_finer_than_two_texels_fades(self):
		# at the stores' half-inch texels the grain (0.15 in) is gone and the
		# finer mottle (0.6 in) mostly: what is left varies on the scale of inches
		where = skin(np.linspace(40, 80, 80), np.linspace(-150, -60, 60))
		shape = where.shape[:-1]
		coarse = finish.colour(SPEC, GREY, np.ones(shape), where, np.ones(shape, int), [TANK], np.full(shape, 0.5))
		fine = finish.colour(SPEC, GREY, np.ones(shape), where, np.ones(shape, int), [TANK], np.full(shape, 0.05))
		step = lambda c: np.median(np.abs(np.diff(luminance(c), axis=0)))   # neighbour to neighbour, 0.5 in apart
		self.assertLess(step(coarse), 0.5 * step(fine))

	def test_each_part_has_a_shade_of_its_own(self):
		where = skin(np.linspace(40, 80, 40), np.linspace(-150, -60, 30))
		one, two = (np.median(luminance(paint(where, part=p))) for p in (1, 2))
		self.assertGreater(abs(one - two) / one, 0.02)

	def test_the_filler_cap_is_on_the_tanks_right_in_its_colour(self):
		cap = SPEC["tank"]["cap"]
		lid = np.asarray(cap["colour"]) / 255 * finish.depth(0.0)   # unlit: the shading's floor
		for side, expect in ((1, True), (-1, False)):
			centre = paint(skin([cap["station"]], [side * cap["turn"]]), occlusion=0.0)[0, 0]
			if expect:
				np.testing.assert_allclose(centre, lid, atol=0.03)
			else:
				self.assertGreater(np.abs(centre - lid).max(), 0.05)
		# a ring round it, darker than the paint just outside
		r = cap["ring"] / 2
		ring = luminance(paint(skin([cap["station"] + r], [cap["turn"]])))[0, 0]
		outside = luminance(paint(skin([cap["station"] + r + 1.0], [cap["turn"]])))[0, 0]
		self.assertLess(ring, 0.8 * outside)

	def nose(self, name, station, turn):
		# a tank's paint at a place on its nose, sRGB
		where = skin([station], [turn])
		return finish.colour(SPEC, GREY, np.ones((1, 1)), where, np.ones((1, 1), int), [dict(TANK, name=name)], np.full((1, 1), 0.1))[0, 0]

	def test_each_tanks_nose_is_as_its_photo_shows(self):
		left, right = SPEC["tank"]["nose"]["tank_3"], SPEC["tank"]["nose"]["tank_7"]
		black, bare, dark = (np.array(c) / 255 for c in (left["colour"], left["tip"], right["tip"]))
		for what, name, station, turn, wanted in (("its outboard side's black", "tank_3", 15, -100, black), ("the same on its cap", "tank_3", 3, -100, black), ("its cap worn on top", "tank_3", 4, -20, bare),
				("the grey left at its joint", "tank_3", 8.5, -10, GREY), ("aft of the black's edge", "tank_3", 24, -100, GREY), ("and before it", "tank_3", 19.5, -115, black), ("aft of it all", "tank_3", 60, -100, GREY),
				("the right one's cap", "tank_7", 1.5, 90, dark), ("the grey behind it", "tank_7", 8, 90, GREY), ("its cap further back on top", "tank_7", 4, 30, dark), ("than low down", "tank_7", 4, 100, GREY),
				("the centre one's tip", "tank_5", 1.5, 90, GREY)):
			with self.subTest(what):
				np.testing.assert_allclose(self.nose(name, station, turn), wanted, atol=0.05)

	def test_a_noses_sheet_ends_in_the_grey(self):
		# a place past it reads its last column
		for node, nose in SPEC["tank"]["nose"].items():
			with self.subTest(node):
				self.assertEqual(nose["sheet"]["image"][:, -1].max(), 0)
				self.assertLessEqual(nose["sheet"]["image"][..., :2].sum(-1).max(), 256)

	def test_a_pylon_wears_nothing_of_a_tanks(self):
		on = luminance(paint(skin([15.0], np.linspace(-170, 170, 60)), part=2))
		beside = luminance(paint(skin([40.0], np.linspace(-170, 170, 60)), part=2))
		self.assertGreater(on.mean(), 0.95 * beside.mean())

	def test_the_wingtip_rails_body_is_dark_between_its_light_ends(self):
		# the LAU-7 (layout.stores.paint tip): its body the measured dark tone,
		# its cap and cone and the adapter inboard of it the stores' grey;
		# the light ends from the rail's own layout, as build.py passes them
		rail = LAYOUT["stores"]["rails"]["tip"]
		length = float(np.linalg.norm(np.subtract(rail["aft"], rail["front"])))
		spec = dict(SPEC, tip=dict(SPEC["tip"], light=[rail["cap"], length - rail["cone"]]))
		frame = {"kind": "tip", "nose": [0.0, 0.0, 0.0], "axis": [-1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]}
		def at(station, inboard):
			where = np.array([[[-station * INCH, 0.0, inboard * INCH]]])
			return finish.colour(spec, GREY, np.ones((1, 1)), where, np.ones((1, 1), int), [frame], np.full((1, 1), 0.1))[0, 0]
		body = np.asarray(SPEC["tip"]["body"]) / 255
		for station, inboard, dark in ((length / 2, -2.0, True), (40.0, 2.0, True), (rail["cap"] - 1.0, -2.0, False), (length - rail["cone"] + 1.0, -2.0, False), (length / 2, 4.0, False)):
			c = at(station, inboard)
			if dark:
				np.testing.assert_allclose(c, body, atol=0.03, err_msg=f"{station} in aft, {inboard} in inboard")
			else:
				np.testing.assert_allclose(c, GREY, atol=0.05, err_msg=f"{station} in aft, {inboard} in inboard")


class RailTest(unittest.TestCase):
	# The wingtip LAU-7 (layout.stores.paint tip): even, its body and its
	# light cap, cone and adapter alike free of the paint's mottle and grain
	rail = LAYOUT["stores"]["rails"]["tip"]
	length = float(np.linalg.norm(np.subtract(rail["aft"], rail["front"])))
	frame = {"kind": "tip", "nose": [0.0, 0.0, 0.0], "axis": [-1.0, 0.0, 0.0], "up": [0.0, 0.0, 1.0]}

	def paint(self, points, tip=None):
		spec = dict(SPEC, tip=dict(tip or SPEC["tip"], light=[self.rail["cap"], self.length - self.rail["cone"]]))
		shape = points.shape[:-1]
		return finish.colour(spec, GREY, np.ones(shape), points, np.ones(shape, int), [self.frame], np.full(shape, 0.1))

	def run_(self, stations, across, up):
		# points along a run of stations at one place on its section: `across`
		# toward the jet's right (Blender's -y), `up` along its up (z)
		n = len(stations)
		return np.stack([-np.asarray(stations) * INCH, np.full(n, -across * INCH), np.full(n, up * INCH)], -1)[None]

	def test_every_part_of_it_is_even(self):
		# the body's middle third, the cap ahead of its joint, the cone, and the
		# adapter inboard of the body (up past `inboard`)
		runs = {
			"body": self.run_(np.linspace(self.length / 3, 2 * self.length / 3, 200), 2.1, 0.0),
			"cap": self.run_(np.linspace(0.5, self.rail["cap"] - 0.5, 200), 1.0, 0.0),
			"cone": self.run_(np.linspace(self.length - self.rail["cone"] + 0.5, self.length - 0.5, 200), 0.5, 0.0),
			"adapter": self.run_(np.linspace(self.length / 3, 2 * self.length / 3, 200), 0.0, SPEC["tip"]["inboard"] + 1.0),
		}
		for name, points in runs.items():
			self.assertLess(np.ptp(luminance(self.paint(points))), 0.002, name)
			uneven = luminance(self.paint(points, dict(SPEC["tip"], even=False)))
			self.assertGreater(np.ptp(uneven), 0.004, name)


class MatchedTest(unittest.TestCase):
	# matched(): whence a strip too narrow for the bake takes its paint. On the jet a face 10 in by 4 at height 0, along its far
	# edge a wall 0.2 in high, and on that wall's top a ledge 0.2 in deep; on the sheet, at a texel an inch, the face at (2, 2),
	# the wall's strip at (20, 5) and the ledge's at (20, 9), 0.2 texels wide
	places = np.array([[0, 0, 0], [10, 0, 0], [10, 4, 0], [0, 4, 0], [10, 4, 0.2], [0, 4, 0.2], [10, 4.2, 0.2], [0, 4.2, 0.2]], float)
	quads = [((0, 1, 2, 3), ((2, 2), (12, 2), (12, 6), (2, 6))), ((3, 2, 4, 5), ((20, 5), (30, 5), (30, 5.2), (20, 5.2))), ((5, 4, 6, 7), ((20, 9), (30, 9), (30, 9.2), (20, 9.2)))]

	def found(self, kinds=(1, 1, 1), painted=((2, 12, 2, 6),), quads=None):
		corners, uvs, each = [], [], []
		for (ids, uv), kind in zip(quads or self.quads, kinds):
			for fan in ((0, 1, 2), (0, 2, 3)):
				corners.append([ids[i] for i in fan])
				uvs.append([uv[i] for i in fan])
				each.append(kind)
		covered = np.zeros((14, 34), bool)
		for x0, x1, y0, y1 in painted:
			covered[y0:y1, x0:x1] = True
		rows, columns, *source = finish.matched(np.array(uvs, float), self.places[np.array(corners)], np.array(corners), np.array(each), covered)
		return {(int(r), int(c)): (int(a), int(b)) for r, c, a, b in zip(rows, columns, *source)}

	def test_a_mesh_parts_into_its_uv_islands(self):
		# two triangles meeting at one UV are one island; a third on the same corners at another UV is its own
		uvs = np.array([[[0, 0], [4, 0], [4, 4]], [[0, 0], [4, 4], [0, 4]], [[9, 0], [13, 4], [9, 4]]], float)
		islands = finish.parted(uvs, np.array([[0, 1, 2], [0, 2, 3], [0, 2, 3]]))
		self.assertEqual((islands[0] == islands[1], islands[0] == islands[2], sorted(set(islands))), (True, False, [0, 1]))

	def test_a_strip_takes_the_paint_at_the_edge_it_borders_and_a_strip_beyond_it_the_same(self):
		found = self.found()
		for low in (4, 5, 8, 9):   # the rows within 0.75 of a texel of each strip
			for x in range(20, 30):
				self.assertEqual(found[low, x], (5, x - 18), (low, x))   # the face's last row, at the same place along it
		self.assertTrue(set(found.values()) <= {(y, x) for y in range(2, 6) for x in range(2, 12)}, "a texel copies one no face is painted on")

	def test_a_strip_takes_no_paint_from_a_face_of_another_finish_nor_from_one_unpainted(self):
		self.assertEqual({r for r, _ in self.found(kinds=(1, 1, 2))}, {4, 5})   # the ledge is another's
		self.assertEqual(self.found(kinds=(1, 2, 2)), {})
		self.assertEqual(self.found(painted=()), {})

	def test_a_strip_beside_two_faces_takes_each_texel_from_the_nearer(self):
		# the same strip with a face on its far side too, 10 in by 4 up from its top: its two rows' texels lie on it at its
		# two edges' height or between, and go to the face whose edge is nearer
		self.addCleanup(setattr, type(self), "places", self.places)
		type(self).places = np.r_[self.places[:6], [[10, 4, 4.2], [0, 4, 4.2]]]
		up = ((5, 4, 6, 7), ((2, 9), (12, 9), (12, 13), (2, 13)))
		found = self.found(painted=((2, 12, 2, 6), (2, 12, 9, 13)), quads=[*self.quads[:2], up])
		self.assertEqual({found[4, x][0] for x in range(20, 30)}, {5})   # under the strip's foot: the face below
		self.assertEqual({found[5, x][0] for x in range(20, 30)}, {9})   # past its top: the one above

	def test_a_face_the_bake_painted_is_left_alone(self):
		self.assertEqual({r for r, _ in self.found()}, {4, 5, 8, 9})


class LentTest(unittest.TestCase):
	# The airframe atlas's UV islands too narrow to hold a texel centre
	# (finish.closest(), bare(), lent()), on an 8 by 8 atlas whose bottom two
	# rows the bake reached
	strip = np.array([[[2.2, 3.55], [5.8, 3.55], [5.8, 3.9]]])   # 0.35 texels tall, between the centres' rows
	places = np.array([[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.1, 0.0]]])
	normals = np.array([[0.0, 0.0, 1.0]])

	def baked(self):
		normal = np.zeros((8, 8, 3))
		normal[:2] = [0.5, 1.0, 0.5]   # (0, 1, 0) encoded: the bake reached them
		where = np.zeros((8, 8, 3))
		where[:2, :, 0] = np.arange(8) / 7.0
		where[:2, :, 2] = -1.0
		shade = np.zeros((8, 8))
		shade[:2] = np.linspace(0.2, 0.9, 8)
		return {"normal": normal, "where": where, "shade": shade, "nozzle": np.zeros((8, 8), bool), "finish": np.zeros((8, 8), np.int8)}

	own = {"finish": np.array([0]), "nozzle": np.array([0])}

	def shaded(self, places, normals, island, triangle):
		# build.py lend()'s cast stood in for: a shade of each point's height
		# on the jet, its island and its triangle, kept with what it was asked
		self.asked = (places.copy(), normals.copy(), island.copy(), triangle.copy())
		return 0.1 + 0.5 * places[:, 2] + 0.01 * island + 0.001 * triangle

	def test_the_nearest_point_inside_and_beyond_a_triangle(self):
		t = np.array([[0.0, 0.0], [4.0, 0.0], [0.0, 4.0]])
		weights, distance = finish.closest(t, np.array([[1.0, 1.0], [5.0, 0.0], [-1.0, 2.0]]))
		np.testing.assert_allclose(distance, [0.0, 1.0, 1.0])
		np.testing.assert_allclose(weights @ t, [[1.0, 1.0], [4.0, 0.0], [0.0, 2.0]])

	def test_a_strip_between_the_centres_is_bare_and_a_wider_one_is_not(self):
		self.assertTrue(finish.bare(self.strip))
		self.assertFalse(finish.bare(np.array([[[2.2, 2.2], [5.8, 2.2], [5.8, 4.2]]])))   # 0.74 texels across on the mean

	def test_the_texels_beside_a_bare_strip_take_its_place_and_the_shade_cast_there(self):
		baked = self.baked()
		before = {k: v.copy() for k, v in baked.items()}
		lent = finish.lent([(self.strip, self.places, self.normals, self.own)], baked, self.shaded)
		changed = np.any(baked["normal"] != before["normal"], axis=-1)
		count = int(lent.sum())
		# the texels whose centres lie within 0.75 of the strip, and only they:
		# row 3 (centres 3.5) all along it, row 4 only where its top edge rises;
		# and it answers which texels it lent
		ys, xs = np.mgrid[0:8, 0:8]
		near = (finish.closest(self.strip[0], np.c_[xs.ravel() + 0.5, ys.ravel() + 0.5])[1] <= 0.75).reshape(8, 8)
		np.testing.assert_array_equal(lent, changed)
		np.testing.assert_array_equal(changed, near)
		self.assertTrue(changed[3, 2:6].all() and changed[4, 4:6].all() and not changed[4, 2])
		self.assertFalse(changed[:3].any() or changed[5:].any())
		# each lent its nearest point on the strip, mapped onto the strip's place on the jet, and the strip's normal
		for row, column in zip(*np.nonzero(changed)):
			weights, _ = finish.closest(self.strip[0], np.array([[column + 0.5, row + 0.5]]))
			np.testing.assert_allclose(baked["where"][row, column], weights[0] @ self.places[0])
			np.testing.assert_allclose(baked["normal"][row, column] * 2 - 1, [0.0, 0.0, 1.0])
		# and the shade cast at five points across the strip, facing its way, its island and triangle named
		places, normals, island, triangle = self.asked
		self.assertEqual(len(places), 5 * count)
		np.testing.assert_allclose(places[:, 2], 0.0)
		np.testing.assert_allclose(normals, np.tile([0.0, 0.0, 1.0], (5 * count, 1)))
		np.testing.assert_array_equal(island, 0)
		np.testing.assert_array_equal(triangle, 0)
		np.testing.assert_allclose(baked["shade"][changed], 0.1)

	def test_a_strip_packed_with_no_width_takes_the_mean_across_its_width(self):
		# its corners on one line in the atlas, its far corner a unit above its
		# near ones on the jet: a texel along it a share s of the way takes
		# the shade cast across the triangle there, from the near edge to the
		# far, a mean height of (1 - s) / 2, not the height at whichever edge
		# lay nearest its centre
		flat = np.array([[[2.2, 3.7], [5.8, 3.7], [2.2, 3.7]]])
		places = np.array([[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]])
		baked = self.baked()
		self.assertGreater(int(finish.lent([(flat, places, self.normals, self.own)], baked, self.shaded).sum()), 0)
		rows, columns = np.nonzero(np.abs(np.linalg.norm(baked["normal"] * 2 - 1, axis=-1) - 1) < 0.1)
		lent = rows >= 2
		along = np.clip((columns[lent] + 0.5 - 2.2) / 3.6, 0, 1)
		np.testing.assert_allclose(baked["shade"][rows[lent], columns[lent]], 0.1 + 0.5 * (1 - along) / 2, atol=1e-9)

	def test_points_across_a_triangle_run_from_its_longest_edge_to_the_side_opposite(self):
		# a right triangle, its longest edge the hypotenuse from (0, 0) to (4, 2):
		# the point halfway along it, and level with it the right angle's corner
		t = np.array([[0.0, 0.0], [4.0, 2.0], [4.0, 0.0]])
		weights = finish.across(t, np.array([[0.5, 0.5, 0.0]]), count=3)
		uv = weights[0] @ t
		np.testing.assert_allclose(uv[0], [2.0, 1.0])
		np.testing.assert_allclose(np.sum(weights, axis=-1), 1.0)
		# the far point on the side opposite, level with the first along the hypotenuse
		hyp = (t[1] - t[0]) / np.linalg.norm(t[1] - t[0])
		self.assertAlmostEqual((uv[2] - t[0]) @ hyp, (uv[0] - t[0]) @ hyp)
		self.assertTrue(np.isclose(uv[2][1], 0.0) or np.isclose(uv[2][0], 4.0))
		np.testing.assert_allclose(uv[1], (uv[0] + uv[2]) / 2)

	def test_a_narrow_strip_is_bare_though_it_holds_a_centre(self):
		# the strip moved down onto the centres' row 3.5: a closed door's crack
		# held a centre here and there, and between them drew the door's paint
		self.assertTrue(finish.bare(self.strip - [0.0, 0.3]))
		# a strip of two triangles 0.35 texels tall, its shared side inside it
		self.assertTrue(finish.bare(np.array([[[0.0, 3.4], [6.0, 3.4], [6.0, 3.75]], [[0.0, 3.4], [6.0, 3.75], [0.0, 3.75]]])))

	def test_a_wide_island_holding_a_centre_is_not_bare(self):
		self.assertFalse(finish.bare(np.array([[[1.0, 1.0], [5.0, 1.0], [5.0, 5.0]], [[1.0, 1.0], [5.0, 5.0], [1.0, 5.0]]])))
		# 0.6 texels tall over a row of centres: its outline the four sides
		# alone, not the side its two triangles share
		self.assertFalse(finish.bare(np.array([[[0.0, 3.2], [6.0, 3.2], [6.0, 3.8]], [[0.0, 3.2], [6.0, 3.8], [0.0, 3.8]]])))

	def test_a_strip_keeps_its_own_finish_and_nozzle_mark(self):
		# the bake's texels round it another finish and mark (a door's white
		# inside): the strip's texels keep their own
		baked = self.baked()
		baked["finish"][:] = 3
		before = {k: v.copy() for k, v in baked.items()}
		own = {"finish": np.array([5]), "nozzle": np.array([1])}
		finish.lent([(self.strip, self.places, self.normals, own)], baked, self.shaded)
		changed = np.any(baked["normal"] != before["normal"], axis=-1)
		self.assertTrue(changed.any())
		self.assertTrue((baked["finish"][changed] == 5).all())
		self.assertTrue(baked["nozzle"][changed].all())

	# A face 1.8 texels tall at column 2 and narrowing to a point 36 texels on,
	# a metre a texel, under an atlas 8 by 40 whose bake drew its first 14
	# columns, the face's own places in them
	taper = np.array([[[2.0, 3.1], [2.0, 4.9], [38.0, 3.1]]])

	def tapered(self):
		rows, columns = np.mgrid[0:8, 0:40]
		where = np.stack([columns + 0.5, rows + 0.5, np.zeros((8, 40))], -1)
		normal = np.full((8, 40, 3), 0.5)
		normal[:, :14, 2] = 1.0
		return {"normal": normal, "where": np.where(columns[..., None] < 14, where, 0.0), "shade": np.full((8, 40), 0.5), "nozzle": np.zeros((8, 40), bool), "finish": np.zeros((8, 40), np.int8)}

	def flat(self, triangles):
		# the places the atlas's points lie at, a metre a texel
		return np.concatenate([triangles, np.zeros(triangles.shape[:2] + (1,))], -1)

	def test_a_face_narrowing_past_the_bakes_reach_is_tapering(self):
		stub = np.array([[[2.0, 3.1], [2.0, 4.9], [13.0, 3.1]]])   # its point where the bake drew
		both = np.concatenate([self.taper, stub])
		self.assertEqual(finish.tapering(both, self.flat(both), self.tapered()).tolist(), [True, False])

	def test_a_face_undrawn_between_its_ends_is_tapering(self):
		# the bake's margin under its point again, its own places in it
		baked = self.tapered()
		baked["normal"][:, 32:, 2] = 1.0
		baked["where"][:, 32:, 0], baked["where"][:, 32:, 1] = np.arange(32, 40) + 0.5, np.arange(8)[:, None] + 0.5
		self.assertTrue(finish.tapering(self.taper, self.flat(self.taper), baked)[0])

	def test_a_texel_never_baked_is_none_at_the_frames_origin_either(self):
		# an unbaked texel's place reads as the origin: a face whose point lies
		# there, 8 m from where the bake stopped, still lacks it
		baked = self.tapered()
		baked["normal"][:, :30, 2] = 1.0
		origin = np.array([38.0, 3.1, 0.0])
		rows, columns = np.mgrid[0:8, 0:30]
		baked["where"][:, :30] = np.stack([columns + 0.5, rows + 0.5, np.zeros((8, 30))], -1) - origin
		self.assertTrue(finish.tapering(self.taper, self.flat(self.taper) - origin, baked)[0])

	def test_a_neighbours_margin_under_a_faces_point_is_not_its_own(self):
		baked = self.tapered()
		baked["normal"][:, 14:, 2] = 1.0
		baked["where"][:, 14:] = [500.0, 0.0, 0.0]
		self.assertTrue(finish.tapering(self.taper, self.flat(self.taper), baked)[0])
		filled = finish.lent([(self.taper, self.flat(self.taper), self.normals, {"finish": np.array([2]), "nozzle": np.array([0])})], baked, self.shaded, undrawn=[None])
		self.assertTrue(filled[3, 14:38].all())
		self.assertTrue((baked["finish"][3, 14:38] == 2).all())

	# A rail of two faces under a texel tall, all of it drawn from row 3, over
	# an atlas whose bake reached every texel, each its own place but row 3's
	# from column 10 on, sampled a fifth of a texel below the rail
	rail = np.array([[[2.0, 3.3], [20.0, 3.3], [20.0, 3.9]], [[2.0, 3.3], [20.0, 3.9], [2.0, 3.9]]])

	def sampled(self):
		rows, columns = np.mgrid[0:8, 0:40]
		where = np.stack([columns + 0.5, rows + 0.5, np.zeros((8, 40))], -1)
		where[3, 10:, 1] = 3.1
		normal = np.full((8, 40, 3), 0.5)
		normal[..., 2] = 1.0
		return {"normal": normal, "where": where, "shade": np.where(where[..., 1] == 3.1, 0.36, 1.0), "nozzle": np.zeros((8, 40), bool), "finish": np.zeros((8, 40), np.int8)}

	def under(self, *spots):
		# the atlas's texels under the glass (build.py shadowed())
		out = np.zeros((8, 40), bool)
		for spot in spots:
			out[spot] = True
		return out

	def test_a_sample_under_the_glass_is_the_glasss(self):
		# whatever of the face lies along the glass: a side, a corner or none
		places = self.flat(self.rail)
		glass = self.under((3, slice(10, 40)))
		self.assertEqual(finish.tapering(self.rail, places, self.sampled(), glass).tolist(), [True, True])
		baked = self.sampled()
		filled = finish.lent([(self.rail[:1], places[:1], self.normals, {"finish": np.array([2]), "nozzle": np.array([0])})], baked, self.shaded, undrawn=[glass])
		self.assertTrue(filled[3, 10:20].all())
		self.assertFalse(filled[3, :10].any())
		self.assertTrue((baked["shade"][3, 10:20] != 0.36).all())
		np.testing.assert_allclose(baked["where"][3, 10:20, 1], 3.5, atol=0.05)

	def test_a_sample_on_more_paint_is_left(self):
		# off the glass the same sample lies on the next face's paint
		places = self.flat(self.rail)
		self.assertEqual(finish.tapering(self.rail, places, self.sampled()).tolist(), [False, False])
		self.assertEqual(finish.tapering(self.rail, places, self.sampled(), self.under((5, 12))).tolist(), [False, False])

	def test_only_the_face_drawing_the_texel_under_the_glass_is_taken(self):
		two = np.concatenate([self.rail[:1], self.rail[:1] + [18.0, 0.0]])
		baked = self.sampled()
		self.assertEqual(finish.tapering(two, self.flat(two), baked, self.under((3, 30))).tolist(), [False, True])
		self.assertEqual(finish.tapering(two, self.flat(two), baked, self.under((3, 10))).tolist(), [True, False])

	def test_a_tapering_face_is_lent_only_what_the_bake_did_not_draw(self):
		baked = self.tapered()
		before = {k: v.copy() for k, v in baked.items()}
		filled = finish.lent([(self.taper, self.flat(self.taper), self.normals, {"finish": np.array([2]), "nozzle": np.array([0])})], baked, self.shaded, undrawn=[None])
		self.assertFalse(filled[:, :14].any())
		for k, v in before.items():
			np.testing.assert_array_equal(baked[k][:, :14], v[:, :14])
		# its row to the end of it, each texel at its own place on the face
		self.assertTrue(filled[3, 14:38].all())
		np.testing.assert_allclose(baked["where"][3, 14:30, 0], np.arange(14, 30) + 0.5, atol=0.05)
		self.assertTrue((baked["finish"][3, 14:38] == 2).all())
		self.assertFalse(finish.tapering(self.taper, self.flat(self.taper), baked)[0])

	def test_each_texel_is_shaded_on_its_own_island_and_triangle(self):
		# a second island of two triangles, a strip at the atlas's top, its
		# second triangle over the right part, too far from the first for a
		# texel to lie within reach of both: each texel's shade asked with its
		# own island and triangle
		top = np.array([[[0.2, 7.55], [2.8, 7.55], [2.8, 7.9]], [[5.2, 7.55], [7.8, 7.55], [7.8, 7.9]]])
		places = np.array([[[0.0, 0.0, 2.0], [1.0, 0.0, 2.0], [1.0, 0.1, 2.0]], [[1.0, 0.0, 2.0], [2.0, 0.0, 2.0], [2.0, 0.1, 2.0]]])
		own = {"finish": np.array([0, 0]), "nozzle": np.array([0, 0])}
		baked = self.baked()
		finish.lent([(self.strip, self.places, self.normals, self.own), (top, places, np.array([[0.0, 0.0, 1.0]] * 2), own)], baked, self.shaded)
		_, _, island, triangle = self.asked
		rows, columns = np.nonzero(np.abs(np.linalg.norm(baked["normal"] * 2 - 1, axis=-1) - 1) < 0.1)
		upper = rows >= 7
		self.assertTrue(upper.any() and (~upper).any())
		shade = baked["shade"][rows, columns] - 0.1 - 0.5 * baked["where"][rows, columns, 2]
		lent = rows >= 2
		np.testing.assert_allclose(shade[lent & ~upper], 0.0, atol=1e-9)
		np.testing.assert_allclose(shade[upper], np.where(columns[upper] >= 4, 0.011, 0.010), atol=1e-9)
		self.assertEqual(sorted(set(zip(island.tolist(), triangle.tolist()))), [(0, 0), (1, 0), (1, 1)])


class BleedTest(unittest.TestCase):
	# The stores' atlas's gutters (finish.bleed()): an island's paint carried
	# out a texel a pass into the texels no part covers
	def test_the_paint_runs_out_a_texel_a_pass_and_leaves_the_island_as_it_was(self):
		colour = np.full((16, 16, 3), 0.7)
		covered = np.zeros((16, 16), bool)
		covered[6:10, 6:8] = True
		colour[covered] = [0.2, 0.25, 0.3]
		given = colour.copy()
		out, painted = finish.bleed(colour, covered, passes=3)
		ys, xs = np.mgrid[0:16, 0:16]
		steps = np.maximum(np.maximum(6 - ys, ys - 9), 0) + np.maximum(np.maximum(6 - xs, xs - 7), 0)
		np.testing.assert_array_equal(painted, steps <= 3)
		np.testing.assert_allclose(out[painted], np.tile([0.2, 0.25, 0.3], (int(painted.sum()), 1)))
		np.testing.assert_allclose(out[~painted], 0.7)
		np.testing.assert_array_equal(colour, given)

	def test_two_islands_meet_between_them_each_with_its_own_paint(self):
		colour = np.zeros((4, 10, 3))
		covered = np.zeros((4, 10), bool)
		covered[:, 0] = covered[:, 9] = True
		colour[:, 0], colour[:, 9] = 0.2, 0.8
		out, painted = finish.bleed(colour, covered, passes=8)
		self.assertTrue(painted.all())
		np.testing.assert_allclose(out[:, 1:5, 0], 0.2)
		np.testing.assert_allclose(out[:, 5:9, 0], 0.8)

	def test_a_band_of_rows_at_a_time_gives_what_the_whole_atlas_at_once_does(self):
		# finish.bands(): the bleed, the smoothing (lent texels among them, a
		# size for the whole atlas and one per texel), the texel sizes and the
		# 8-bit rows a few rows at a time, the same to the bit as in one band
		# (each step between texels its own, so the atlas's usual step counts
		# every pair of them)
		rng = np.random.default_rng(3)
		j = np.mgrid[0:37, 0:21][0].astype(float)
		where = np.stack([np.cumsum(rng.uniform(0.008, 0.012, (37, 21)), 1), np.cumsum(rng.uniform(0.010, 0.014, (37, 21)), 0), 0.002 * np.cos(j / 4.0)], -1)
		where[19:, :, 1] += 3.0
		covered = rng.uniform(size=(37, 21)) > 0.15
		covered[17:20] = False
		lent = covered & (rng.uniform(size=(37, 21)) > 0.8)
		shade, colour = rng.uniform(0.0, 1.0, (37, 21)), rng.uniform(0.0, 1.0, (37, 21, 3))
		def every():
			size = finish.texel_size(where, covered)
			return (*finish.bleed(colour, covered, passes=6), size, finish.soften(shade, where, covered, size, sigma=1.5, reach=3),
				finish.soften(shade, where, covered, 0.011, sigma=1.0, reach=2, lent=lent), finish.encoded(colour))
		whole = every()
		band = finish.BAND
		try:
			finish.BAND = 4
			for a, b in zip(every(), whole):
				np.testing.assert_array_equal(a, b)
		finally:
			finish.BAND = band



class NamesTest(unittest.TestCase):
	def test_no_name_is_defined_twice(self):
		# in any of these tools' files: the second silently takes the first's
		# place wherever it is called
		for path in sorted(Path(__file__).resolve().parent.glob("*.py")):
			tree = ast.parse(path.read_text())
			for where in [tree, *(n for n in tree.body if isinstance(n, ast.ClassDef))]:
				names = [n.name for n in where.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
				self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [], path.name)


class ShadedTest(unittest.TestCase):
	# The occlusion's bake down an open duct (shaded()): a sheet of texels
	# 0.01 apart, its right half down a duct, where three in ten found the sky
	# once (0.155), black the rest; the left lit, but for one sample lost
	# inside another part
	def setUp(self):
		rng = np.random.default_rng(8)
		k, j = np.meshgrid(np.arange(80), np.arange(60))
		self.where = np.stack([k * 0.01, j * 0.01, 0.0 * j], -1)
		self.deep = k >= 40
		self.covered = np.ones(self.deep.shape, bool)
		self.lost = (np.array([30]), np.array([20]))
		self.shade = np.where(self.deep, np.where(rng.random(self.deep.shape) < 0.3, 0.155, 0.0), 0.8)
		self.shade[self.lost] = 0.0

	def test_its_black_counts_and_the_speckle_goes(self):
		out = finish.shaded(self.shade, self.where, self.covered, 0.01, None, self.deep)
		inner = out[5:-5, 45:75]
		self.assertAlmostEqual(float(inner.mean()), 0.3 * 0.155, delta=0.006)
		self.assertLess(float(np.ptp(np.percentile(inner, [5, 95]))), 0.045)
		speckled = finish.soften(self.shade, self.where, self.covered, 0.01)[5:-5, 45:75]
		self.assertGreater(float(np.ptp(np.percentile(speckled, [1, 95]))), 0.15)

	def test_the_skin_beside_it_is_softened_as_before(self):
		out = finish.shaded(self.shade, self.where, self.covered, 0.01, None, self.deep)
		before = finish.soften(self.shade, self.where, self.covered, 0.01)
		np.testing.assert_array_equal(out[:, :40], before[:, :40])
		self.assertAlmostEqual(float(out[self.lost][0]), 0.8, places=6)
		np.testing.assert_array_equal(finish.shaded(self.shade, self.where, self.covered, 0.01, None, self.deep & False), before)

	def test_a_duct_s_texel_the_bake_missed_stays_missed(self):
		self.covered[30, 60] = False
		self.shade[30, 60] = 0.9
		self.assertEqual(finish.shaded(self.shade, self.where, self.covered, 0.01, None, self.deep)[30, 60], finish.soften(self.shade, self.where, self.covered, 0.01)[30, 60])


class GrainedTest(unittest.TestCase):
	# The photos' detail laid on skin 20 in out either side of FS 0-40, WL 0-20:
	# the right read from FS 10 to 30 with a dark mark at 20, the left not at all
	near = {"box": [[0, 40], [0, 20]], "scale": 4}
	spec = {"box": [[0, 40], [0, 20]], "scale": 8, "span": 1.0, "near": 2.5, "amount": 1.0}

	def setUp(self):
		self.sheet = np.full((160, 160, 3), 20, np.uint8)
		self.grain = np.zeros((320, 320), np.uint8)
		self.grain[:160, 80:240] = 128
		self.grain[:160, 156:164] = 64

	def lay(self, place, normal, **spec):
		factor, seen = finish.grained([place], [normal], self.grain, dict(self.spec, **spec), self.sheet, self.near)
		return float(factor[0]), float(seen[0])

	def test_a_mark_lies_where_a_photo_read_it_and_nothing_where_none_did(self):
		dark = math.exp(-64 / 127)
		for what, place, normal, factor, seen in (("the mark", [20, 10, 20], [0, 0, 1], dark, 1), ("the paint beside it", [15, 10, 20], [0, 0, 1], 1, 1),
				("skin no photo read", [5, 10, 20], [0, 0, 1], 1, 0), ("a wing's edge before it", [20, 10, 25], [0, 0, 1], 1, 0),
				("skin facing up", [20, 10, 20], [0, 1, 0], 1, 0), ("over the box", [20, 25, 20], [0, 0, 1], 1, 0)):
			with self.subTest(what):
				got = self.lay(place, normal)
				self.assertAlmostEqual(got[0], factor, delta=0.01)
				self.assertAlmostEqual(got[1], seen, delta=0.01)

	def test_a_side_no_photo_read_takes_the_others_and_its_own_first(self):
		self.assertAlmostEqual(self.lay([20, 10, -20], [0, 0, -1])[0], math.exp(-64 / 127), delta=0.01)
		self.grain[160:, 120:200] = 160
		self.assertAlmostEqual(self.lay([20, 10, -20], [0, 0, -1])[0], math.exp(32 / 127), delta=0.01)
		self.assertAlmostEqual(self.lay([20, 10, 20], [0, 0, 1])[0], math.exp(-64 / 127), delta=0.01)

	def test_an_edge_of_what_was_read_is_no_mark(self):
		# a pixel not read holds 0, which between it and its neighbour must not count
		for station in np.arange(9.9, 10.3, 0.05):
			with self.subTest(station):
				self.assertAlmostEqual(self.lay([station, 10, 20], [0, 0, 1])[0], 1, delta=0.01)

	def test_the_amount_scales_it(self):
		self.assertAlmostEqual(self.lay([20, 10, 20], [0, 0, 1], amount=0.5)[0], math.exp(-32 / 127), delta=0.01)

	def test_it_comes_in_from_the_edge_of_the_skin_read(self):
		# a piece of skin from FS 10 to 30: nothing at its edge, half known an
		# inch in, whole two inches in; two pieces side by side meet unbroken
		piece = lambda s0, s1: {"face": "right", "points": [[s0, 0], [s1, 0], [s1, 20], [s0, 20]]}
		self.grain[:160, 80:240] = 64
		dark = 64 / 127
		for what, station, share in (("at the edge", 10.3, 0.06), ("an inch in", 11, 0.5), ("two inches in", 12.5, 1), ("the middle", 20, 1)):
			with self.subTest(what):
				factor, seen = self.lay([station, 10, 20], [0, 0, 1], edge=2.0, skin=[piece(10, 30)])
				self.assertAlmostEqual(seen, share, delta=0.09)
				self.assertAlmostEqual(factor, math.exp(-dark * seen), delta=0.01)
		self.assertLess(self.lay([20, 10, 20], [0, 0, 1], edge=2.0, skin=[piece(10, 20), piece(20, 30)])[1], 0.2)
		self.assertAlmostEqual(self.lay([20, 10, 20], [0, 0, 1], edge=2.0, skin=[piece(10, 24), piece(16, 30)])[1], 1, delta=0.01)

	def test_the_fins_inner_faces_wear_their_own_sheet_alike_on_both(self):
		# an inner face 10 in out over FS 20-30, a dark mark at 25, looking inboard
		inner = np.zeros((80, 80), np.uint8)
		inner[:40], inner[:40, 36:44], inner[40:] = 128, 64, 10
		spec = dict(self.spec, inner={"box": [[20, 30], [10, 15]], "scale": 8, "near": 1.5})
		dark = math.exp(-64 / 127)
		for what, place, normal, factor, seen in (("the right fin's mark", [25, 12, 10], [0, 0, -1], dark, 1), ("the left's", [25, 12, -10], [0, 0, 1], dark, 1),
				("beside it", [22, 12, 10], [0, 0, -1], 1, 1), ("its outer face", [25, 12, 10], [0, 0, 1], 1, 0), ("what stands 2 in off it", [25, 12, 12], [0, 0, -1], 1, 0),
				("off the sheet", [35, 12, 10], [0, 0, -1], 1, 0)):
			with self.subTest(what):
				got = finish.grained([place], [normal], self.grain, spec, self.sheet, self.near, inner)
				self.assertAlmostEqual(float(got[0][0]), factor, delta=0.01)
				self.assertAlmostEqual(float(got[1][0]), seen, delta=0.01)

	def test_the_left_fin_wears_its_own_sheet_where_a_photo_reads_it(self):
		# the right's dark at FS 25, the left's own read aft of FS 24 alone, dark at 28
		inner = np.zeros((120, 80), np.uint8)
		inner[:40], inner[:40, 36:44], inner[40:80] = 128, 64, 10
		inner[80:, 32:], inner[80:, 60:68] = 128, 64
		spec = dict(self.spec, inner={"box": [[20, 30], [10, 15]], "scale": 8, "near": 1.5, "left": {"parts": ["fin_left"]}})
		dark = math.exp(-64 / 127)
		for what, place, normal, factor, seen in (("the right's mark on the right", [25, 12, 10], [0, 0, -1], dark, 1), ("not on the left", [25, 12, -10], [0, 0, 1], 1, 1),
				("the left's own", [28, 12, -10], [0, 0, 1], dark, 1), ("not on the right", [28, 12, 10], [0, 0, -1], 1, 1), ("where no photo reads the left", [21, 12, -10], [0, 0, 1], 1, 1),
				("its outer face", [28, 12, -10], [0, 0, -1], 1, 0)):
			with self.subTest(what):
				got = finish.grained([place], [normal], self.grain, spec, self.sheet, self.near, inner)
				self.assertAlmostEqual(float(got[0][0]), factor, delta=0.01)
				self.assertAlmostEqual(float(got[1][0]), seen, delta=0.01)

	def test_the_fins_inner_faces_wear_their_sheet_down_to_its_foot(self):
		# the sheet dark in its upper half alone and in a bar near its foot,
		# under which no photo read it; its skin read above WL 11
		inner = np.zeros((80, 80), np.uint8)
		inner[:20], inner[20:36], inner[30:34], inner[40:] = 64, 128, 64, 10
		piece = {"face": "inner", "points": [[20, 11], [30, 11], [30, 15], [20, 15]]}
		for what, own, height, factor, seen in (("its upper half", {}, 13.5, math.exp(-64 / 127), 1), ("its lower half", {}, 12, 1, 1), ("the bar near its foot", {}, 11, math.exp(-64 / 127), 1), ("under what was read", {}, 10.2, 1, 0),
				("in the skin read", {"edge": 0.5, "skin": [piece]}, 12, 1, 1), ("under the skin read", {"edge": 0.5, "skin": [piece]}, 10.4, 1, 0)):
			with self.subTest(what):
				spec = dict(self.spec, inner={"box": [[20, 30], [10, 15]], "scale": 8, "near": 1.5, **own})
				got = finish.grained([[25, height, 10]], [[0, 0, -1]], self.grain, spec, self.sheet, self.near, inner)
				self.assertAlmostEqual(float(got[0][0]), factor, delta=0.01)
				self.assertAlmostEqual(float(got[1][0]), seen, delta=0.01)


class OutlineTest(unittest.TestCase):
	def test_a_place_lies_inside_an_outline_or_not(self):
		corner = [[0, 0], [10, 0], [10, 4], [4, 4], [4, 10], [0, 10]]   # an L
		stations, heights = np.array([2, 8, 8, 2, -1, 11]), np.array([8, 2, 8, 2, 5, 2])
		self.assertEqual(finish.within(corner, stations, heights).tolist(), [True, True, False, True, False, False])

	def test_the_radome_caps_joint_leans_forward_going_up(self):
		cap = {"station": 70.0, "waterline": 100.0, "lean": 0.1}
		self.assertAlmostEqual(finish.ahead(cap, 70.0, 100.0), 0.0)
		self.assertAlmostEqual(finish.ahead(cap, 69.5, 105.0), 0.0)
		self.assertAlmostEqual(finish.ahead(cap, 65.0, 100.0), 5.0)

	def test_how_deep_a_place_lies_in_the_skin_read(self):
		spec = {"box": [[0, 20], [0, 10]], "skin": [{"face": "right", "points": [[2, 2], [18, 2], [18, 8], [2, 8]]}]}
		deep = finish.depths(spec, ["right", "left"])
		self.assertEqual(deep.shape, (2 * 10 * finish.PITCH, 20 * finish.PITCH))
		at = lambda station, height: float(deep[int((10 - height) * finish.PITCH), int(station * finish.PITCH)])
		for (station, height), want in (((10, 5), 3), ((3, 5), 1), ((10, 7.5), 0.5), ((1, 5), 0)):
			self.assertAlmostEqual(at(station, height), want, delta=0.3)
		self.assertEqual(float(deep[len(deep) // 2:].max()), 0)   # the left's, no piece of which is named


class MarkingTest(unittest.TestCase):
	# The markings drawn to MIL-STD-2161C's dimensions, at 10 pixels an inch
	scale = 10

	def test_the_insignia_is_its_circle_and_outline_high_its_bars_a_radius_past(self):
		ink = finish.insignia(12, self.scale)
		h, w = ink.shape
		self.assertEqual(h, 135)                               # the 12 in circle, an eighth-radius outline round it
		self.assertEqual(w, 255)                               # bars a radius long and the same outline
		cy, cx = h / 2, w // 2
		self.assertLess(ink[int(cy), cx], 0.5)                  # the star, in the paint
		a = math.radians(126)                                   # between two of the star's points
		self.assertGreater(ink[round(cy - 54 * math.sin(a)), round(cx + 54 * math.cos(a))], 0.5)   # the circle
		self.assertGreater(ink[4, cx], 0.5)                     # its outline over the star's top point
		self.assertLess(ink[2, 2], 0.5)                         # past the bar's outline at a corner

	def test_the_insignias_bars_stand_level_with_the_stars_arms(self):
		ink = finish.insignia(12, self.scale)
		cy, bar = ink.shape[0] / 2, 17                          # a column across the left bar
		arms = cy - 60 * math.sin(math.radians(18))             # the top of the star's arms
		self.assertGreater(ink[int(arms - 4), bar], 0.5)        # the bar's outline over them
		self.assertLess(ink[int(arms + 5), bar], 0.5)           # its inside under them, in the paint
		self.assertGreater(ink[int(arms + 15), bar], 0.5)       # the stripe along its middle
		self.assertLess(ink[int(arms + 25), bar], 0.5)
		self.assertGreater(ink[int(arms + 34), bar], 0.5)       # the outline under it
		self.assertLess(ink[int(arms + 40), bar], 0.5)          # and past it the paint

	def test_block_letters_are_six_blocks_high_with_a_block_between(self):
		ink = finish.block_text("NAVY", 12, self.scale)
		self.assertEqual(ink.shape, (120, round((4.5 + 5.5 + 4.5 + 4.5 + 3) * 20)))
		block = 20
		self.assertGreater(ink[60, block // 2], 0.5)                  # N's left stem
		self.assertLess(ink[60, round(4.5 * block + block / 2)], 0.5)  # the gap after N
		self.assertGreater(ink[119, round(5.5 * block + 0.5 * block)], 0.5)   # A's left foot

	def drawing(self, outlines, words, flat):
		# traced() read at a place, inches right and up of the marking's middle
		ink = finish.traced(outlines, words, flat, self.scale)
		return ink, lambda x, y: ink[int(ink.shape[0] / 2 - y * self.scale), int(ink.shape[1] / 2 + x * self.scale)]

	def test_a_traced_marking_has_its_holes_and_its_words(self):
		# a box 20 by 10 in with a hole, an I in the paint on the box and an
		# inked one in the hole
		box = [[[0, 0], [20, 0], [20, 10], [0, 10]], [[2, 2], [8, 2], [8, 8], [2, 8]]]
		words = [{"text": "I", "from": [12, 3], "to": [13, 3], "height": 4}, {"text": "I", "from": [4, 3], "to": [5, 3], "height": 4, "inked": True}]
		ink, at = self.drawing([box], words, lambda p: p - [10, 5])
		self.assertEqual(ink.shape, (105, 205))                 # and a quarter inch clear of it
		for what, x, y, inked in (("the box", -9, -4, True), ("the hole", -4, 0, False), ("its I", -5.5, 0, True), ("over that I", -5.5, 2.5, False),
				("the box's I", 2.5, 0, False), ("over it", 2.5, 2.5, True), ("under it", 2.5, -2.5, True), ("clear of the box", -10.1, 0, False)):
			with self.subTest(what):
				self.assertEqual(at(x, y) > 0.5, inked)

	def test_a_words_letters_fill_the_line_between_its_points(self):
		# two strokes and the gap between them, 1, 0.8 and 1 blocks of 2.8
		box = [[[0, 0], [28, 0], [28, 6], [0, 6]]]
		_, at = self.drawing([box], [{"text": "II", "from": [0, 0], "to": [28, 0], "height": 6}], lambda p: p - [14, 3])
		self.assertEqual([at(x - 14, 0) > 0.5 for x in (5, 9, 11, 14, 17, 19, 23, 27)], [False, False, True, True, True, False, False, False])

	def test_a_word_on_the_right_side_reads_from_aft_forward(self):
		# stations run right to left there: an L, its stem aft and its foot forward
		box = [[[100, 50], [120, 50], [120, 60], [100, 60]]]
		_, at = self.drawing([box], [{"text": "L", "from": [114, 52], "to": [106, 52], "height": 6}], lambda p: (p - [110, 55]) * [-1, 1])
		self.assertLess(at(-3, 2), 0.5)       # the stem, at the left
		self.assertGreater(at(3, 2), 0.5)     # nothing over the foot's end
		self.assertLess(at(3, -2.6), 0.5)     # the foot, along the bottom
		self.assertGreater(at(3, -3.4), 0.5)  # which stands on the line

	def test_cells_find_every_point_near_a_segment_and_none_far(self):
		rng = np.random.default_rng(5)
		points = rng.uniform(-2, 2, (20000, 3))
		cells = finish.Cells(points, 0.1)
		a, b, reach = np.array([-1.0, 0.2, 0.3]), np.array([0.7, -0.4, 0.1]), 0.15
		d = b - a
		t = np.clip((points - a) @ d / (d @ d), 0, 1)
		gap = np.linalg.norm(points - (a + t[:, None] * d), axis=1)
		found = set(cells.near(a, b, reach).tolist())
		self.assertTrue(set(np.flatnonzero(gap < reach).tolist()) <= found)   # none missed
		self.assertLess(len(found), len(points) / 10)                         # and few read
		self.assertEqual(len(cells.near(np.array([5.0, 5, 5]), np.array([6.0, 6, 6]), 0.1)), 0)

	def test_the_hook_marking_is_a_t_20_by_14_inches(self):
		ink = finish.hook_tee(self.scale)
		self.assertEqual(ink.shape, (140, 200))
		self.assertGreater(ink[134, 100], 0.5)     # the stem's foot
		self.assertLess(ink[134, 10], 0.5)         # beside the stem, under the top
		self.assertGreater(ink[60, 10], 0.5)       # the top's corner

	def test_the_hook_marking_takes_the_photos_sizes(self):
		ink = finish.hook_tee(self.scale, bar=(10.3, 3.0), stem=(2.9, 2.9), arrow=False)
		self.assertEqual(ink.shape, (59, 103))
		self.assertGreater(ink[55, 51], 0.5)       # the stem's foot
		self.assertLess(ink[55, 30], 0.5)          # beside the stem, under the top
		self.assertGreater(ink[28, 2], 0.5)        # the top's corner
		self.assertGreater(ink[35:58, 40:63].mean(), 0.9)   # no arrow in the stem

	def test_a_walkway_is_its_outline_and_three_stripes_falling_to_the_right(self):
		ink = finish.walkway((7.7, 9.1), 1.0, 2.1, self.scale)
		h, w = ink.shape
		self.assertEqual((h, w), (91, 77))
		self.assertGreater(ink[2, 38], 0.5)        # the outline's top
		self.assertGreater(ink[45, 2], 0.5)        # its side
		self.assertGreater(ink[45, 38], 0.5)       # the middle stripe through the centre
		# the stripes run from the top left to the bottom right: on the line
		# from the centre down to the right, ink; down to the left, a gap
		self.assertGreater(ink[45 + 20, 38 + 20], 0.5)
		self.assertLess(ink[45 + 7, 38 - 7], 0.5)
		self.assertGreater(ink[45 + int(2.1 * 10 / math.sqrt(2)), 38 - int(2.1 * 10 / math.sqrt(2))], 0.5)   # the next stripe, 2.1 in off
		rising = finish.walkway((7.7, 9.1), 1.0, 2.1, self.scale, falling=False)
		self.assertLess(np.abs(rising - ink[:, ::-1]).mean(), 0.02)        # the other way, the mirror

	def test_a_placard_is_its_box_in_the_grey_with_its_lettering_in_the_paint(self):
		ink = finish.placard(["BEWARE", "OF BLAST"], (8, 4.5), self.scale)
		self.assertEqual(ink.shape, (45, 80))
		self.assertGreater(ink[1, 1], 0.5)
		self.assertLess(ink.min(), 0.5)            # some lettering


def sheet(step=0.25, size=20.0):
	# a flat skin in the x-y plane, points `step` apart
	xs = np.arange(0, size, step)
	x, y = np.meshgrid(xs, xs)
	return np.stack([x.ravel(), y.ravel(), np.zeros(x.size)], 1)


WEAR = {"tone": 0.012, "mottle": 0.005, "grime": {"amount": 0.06, "from": 540, "full": 650, "facing": -0.3}, "exhaust": {"amount": 0.06, "from": 640, "full": 685}}


class WeatheringTest(unittest.TestCase):
	def test_the_paint_steps_across_a_line_and_holds_its_step(self):
		p = sheet(0.25, 60.0)
		up = np.tile([0.0, 0.0, 1.0], (len(p), 1))
		line = np.array([[[30.0, -1, 0], [30.0, 61, 0]]])
		t = finish.tones(p, up, line, [0], 0.012, 24.0)
		middle = np.abs(p[:, 1] - 30) < 10
		near, far = middle & (np.abs(p[:, 0] - 30) > 0.5) & (np.abs(p[:, 0] - 30) < 11), middle & (np.abs(p[:, 0] - 30) > 25)
		left, right = t[near & (p[:, 0] < 30)], t[near & (p[:, 0] > 30)]
		self.assertTrue(np.allclose(left, left[0]) and np.allclose(right, right[0]))     # each side even within half the reach
		self.assertGreater(abs(left[0] - right[0]), 1e-4)
		self.assertAlmostEqual(left[0] - 1, -(right[0] - 1))                               # half the step up, half down
		self.assertAlmostEqual(abs(left[0] - right[0]), abs(float(finish.draw([0], 0.37)[0])) * 0.012 * np.sqrt(2))   # two panels' tones apart
		self.assertTrue(np.allclose(t[far], 1.0))                                          # gone beyond the reach

	def test_each_point_takes_its_nearest_segment_of_each_line(self):
		# three bent lines crossing over a curved skin, against every segment
		# measured from every point in turn
		rng, reach = np.random.default_rng(3), 10.0
		p = np.c_[rng.uniform(0, 60, 3000), rng.uniform(0, 40, 3000), np.zeros(3000)]
		p[:, 2] = 0.01 * (p[:, 0] - 30) ** 2
		normal = np.c_[-0.02 * (p[:, 0] - 30), np.zeros(3000), np.ones(3000)]
		normal /= np.linalg.norm(normal, axis=1)[:, None]
		segments, lines = [], []
		for k, (start, way) in enumerate((([5.0, 5.0], [2.0, 0.4]), ([30.0, 2.0], [0.2, 1.5]), ([50.0, 38.0], [-1.6, -0.7]))):
			at = [np.array(start) + np.array(way) * i + [math.sin(i + k), math.cos(2 * i)] for i in range(18)]
			corners = [np.array([x, y, 0.01 * (x - 30) ** 2]) for x, y in at]
			segments += [[a, b] for a, b in zip(corners, corners[1:])]
			lines += [k] * 17
		segments = np.array(segments)
		wanted = np.ones(len(p))
		for k, step in enumerate(0.012 * math.sqrt(2) * finish.draw(np.arange(3), 0.37)):
			own = finish.oriented(segments[17 * k:17 * k + 17])
			seen = np.unique(np.round(own.reshape(-1, 3), 6), axis=0, return_counts=True)
			free = {tuple(e) for e, c in zip(*seen) if c == 1}
			best, side, past = np.full(len(p), np.inf), np.zeros(len(p)), np.zeros(len(p))
			for a, b in own:
				along, length = (b - a) / np.linalg.norm(b - a), np.linalg.norm(b - a)
				raw = (p - a) @ along
				gap = np.linalg.norm(p - a - np.clip(raw, 0, length)[:, None] * along, axis=1)
				closer = gap < best
				beyond = np.where(raw < 0, -raw * (tuple(np.round(a, 6)) in free), np.where(raw > length, (raw - length) * (tuple(np.round(b, 6)) in free), 0))
				best, past = np.where(closer, gap, best), np.where(closer, beyond, past)
				side = np.where(closer, (np.cross(along, p - a) * normal).sum(1), side)
			wanted += step / 2 * np.clip(side / np.maximum(past, 0.01), -1, 1) * (1 - finish.smoothstep(best, reach / 2, reach)) * (1 - finish.smoothstep(past, 0.0, reach / 2))
		self.assertGreater(int((np.abs(wanted - 1) > 1e-4).sum()), 1000)
		np.testing.assert_allclose(finish.tones(p, normal, segments, lines, 0.012, reach), wanted, atol=1e-12)
		np.testing.assert_allclose(finish.tones(p, normal, segments, lines, 0.012, reach, chunk=7), wanted, atol=1e-12)

	def test_a_line_s_steps_spread_as_two_panels_tones_differ(self):
		steps = finish.draw(np.arange(4000), 0.37) * 0.012 * np.sqrt(2)
		self.assertAlmostEqual(float(np.std(steps)) / np.sqrt(2), 0.012, delta=0.001)
		self.assertTrue((finish.draw(np.arange(4000), 0.37) == finish.draw(np.arange(4000), 0.37)).all())   # the same each build

	def test_past_a_line_s_end_its_step_eases_out(self):
		p = sheet(0.25, 60.0)
		up = np.tile([0.0, 0.0, 1.0], (len(p), 1))
		line = np.array([[[30.0, -1, 0], [30.0, 30, 0]]])       # ends half way up the sheet
		t = finish.tones(p, up, line, [0], 0.012, 24.0)
		across = lambda y: abs(float(t[(np.abs(p[:, 1] - y) < 0.2) & (np.abs(p[:, 0] - 28) < 0.2)].mean() - t[(np.abs(p[:, 1] - y) < 0.2) & (np.abs(p[:, 0] - 32) < 0.2)].mean()))
		self.assertGreater(across(20), 1e-4)
		self.assertLess(across(34), across(20))                   # spreading past the end
		self.assertLess(across(43), 0.05 * across(20))            # and gone by half the reach
		# nothing jumps beyond the end: neighbouring points a quarter inch apart
		beyond = (p[:, 1] > 31) & (np.abs(p[:, 0] - 30) < 2)
		row = lambda y: t[(np.abs(p[:, 1] - y) < 0.1) & (np.abs(p[:, 0] - 30) < 2)]
		self.assertLess(float(np.abs(np.diff(row(33.0))).max()), 0.25 * across(20))
		self.assertTrue(beyond.any())

	def test_a_line_at_one_station_turns_one_way_whatever_its_last_digits(self):
		# a frame's joint, its corners all at FS 300 but for a millionth or so,
		# up one side of the jet: built and read back it runs the same way, and
		# its step lies the same way round
		rng = np.random.default_rng(3)
		corners = np.array([[300.0, 80.0 + 4 * i, 30.0 - i] for i in range(6)])
		for _ in range(20):
			noisy = corners + np.c_[rng.uniform(-3e-6, 3e-6, 6), np.zeros((6, 2))]
			segments = np.array([[a, b] if rng.random() < 0.5 else [b, a] for a, b in zip(noisy, noisy[1:])])[rng.permutation(5)]
			turned = finish.oriented(segments)
			self.assertTrue((turned[:, 1, 1] > turned[:, 0, 1]).all())

	def test_a_coat_wears_through_in_patches_over_its_share(self):
		x, y = np.meshgrid(np.arange(0, 120, 0.4), np.arange(0, 120, 0.4))
		places = np.stack([x.ravel(), y.ravel(), 0.31 * x.ravel() + 0.17 * y.ravel()], -1)   # across the noise's own lattice, as a skin lies
		for share in (0.1, 0.25, 0.5):
			worn = finish.patches(places, 2.2, share)
			self.assertTrue(worn.min() >= 0 and worn.max() <= 1)
			self.assertAlmostEqual(float((worn > 0.5).mean()), share, delta=0.05)
		self.assertLess(float(np.corrcoef(finish.patches(places, 2.2, 0.25), finish.patches(places, 2.2, 0.25, 192))[0, 1]), 0.2)   # each seed a scatter of its own
		worn = finish.patches(places, 2.2, 0.25).reshape(x.shape)
		self.assertLess(float(((worn > 0.1) & (worn < 0.9)).mean()), 0.25)   # their edges sharp: most of it one coat or the other
		self.assertGreater(float((np.abs(np.diff(worn, axis=1)) < 0.2).mean()), 0.8)   # in patches, not grains

	def test_a_door_s_closed_outline_is_one_line(self):
		square = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], float)
		segments = np.array([[square[i], square[(i + 1) % 4]] for i in range(4)] + [[[20, 0, 0], [30, 0, 0]]])
		joins = finish.joined(segments)
		self.assertEqual(len(set(joins[:4].tolist())), 1)
		self.assertNotEqual(joins[4], joins[0])
		p = sheet(0.25, 20.0)
		up = np.tile([0.0, 0.0, 1.0], (len(p), 1))
		t = finish.tones(p, up, segments[:4], joins[:4], 0.012, 24.0)
		inside = (p[:, 0] > 1) & (p[:, 0] < 9) & (p[:, 1] > 1) & (p[:, 1] < 9)
		outside = (p[:, 0] > 11) & (p[:, 0] < 15) & (p[:, 1] > 3) & (p[:, 1] < 7)
		self.assertTrue(np.allclose(t[inside], t[inside][0]))     # the door one tone
		self.assertGreater(abs(float(t[inside][0] - t[outside].mean())), 1e-4)

	def test_a_door_s_edges_any_way_round_step_its_inside_alike(self):
		# a door's outline comes as mesh edges, each its own way round: its
		# inside one tone whatever their directions, stepped by half its draw,
		# the outside the other half, the same way whichever way the edges came
		# (the loop turned by its frame alone: anticlockwise about +z here, so
		# up seen from +z and down seen from -z)
		square = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], float)
		given = np.array([[square[i], square[(i + 1) % 4]] for i in range(4)])
		mixed = given.copy()
		mixed[[1, 3]] = mixed[[1, 3], ::-1]
		p = sheet(0.25, 20.0)
		inside = (p[:, 0] > 1) & (p[:, 0] < 9) & (p[:, 1] > 1) & (p[:, 1] < 9)
		outside = (p[:, 0] > 11) & (p[:, 0] < 15) & (p[:, 1] > 3) & (p[:, 1] < 7)
		key = 7 if finish.draw([7], 0.37)[0] > 0 else 8
		step = float(finish.draw([key], 0.37)[0]) * 0.012 * np.sqrt(2)
		for normal in (1.0, -1.0):
			up = np.tile([0.0, 0.0, normal], (len(p), 1))
			for segments in (given, mixed, given[:, ::-1]):
				t = finish.tones(p, up, segments, [key] * 4, 0.012, 24.0)
				self.assertTrue(np.allclose(t[inside], t[inside][0]))          # one tone inside
				self.assertAlmostEqual(float(t[inside][0]), 1 + normal * step / 2)   # half the step
				self.assertTrue(np.allclose(t[outside], 1 - normal * step / 2))     # the other half outside

	def test_a_line_turns_alike_whatever_order_its_segments_come_in(self):
		# a line whose turn its first segment decides: a door's outline with a
		# seam running on from one corner (met three times, as where the nose
		# doors' outlines meet) to a free end; the build and check.py hand its
		# segments over in their own orders, each its own way round, and the
		# tones must not hang on either
		square = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], float)
		given = np.array([[square[i], square[(i + 1) % 4]] for i in range(4)] + [[[10, 10, 0], [16, 14, 0]], [[16, 14, 0], [18, 19, 0]]])
		p = sheet(0.25, 20.0)
		up = np.tile([0.0, 0.0, 1.0], (len(p), 1))
		first = finish.tones(p, up, given, [5] * len(given), 0.012, 24.0)
		self.assertGreater(float(np.ptp(first)), 1e-4)
		rng = np.random.default_rng(3)
		for _ in range(8):
			segments = given[rng.permutation(len(given))]
			flip = rng.random(len(segments)) < 0.5
			segments[flip] = segments[flip][:, ::-1]
			np.testing.assert_allclose(finish.tones(p, up, segments, [5] * len(given), 0.012, 24.0), first)

	def test_a_line_and_its_mirror_image_draw_unrelated_steps(self):
		# keys a fixed count apart (a line and its mirror image after every
		# mirrored line) drew nearly the same step from a multiplicative hash
		d = finish.draw(np.arange(4000), 0.37)
		for apart in (1, 12, 433, 1000):
			self.assertLess(abs(float(np.corrcoef(d[:-apart], d[apart:])[0, 1])), 0.06)
		self.assertGreater(finish.named("gear_nose_door_left"), 999999)
		self.assertEqual(finish.named("gear_nose_door_left"), finish.named("gear_nose_door_left"))
		self.assertNotEqual(finish.named("gear_nose_door_left"), finish.named("gear_nose_door_right"))

	def test_grime_lies_under_the_aft_fuselage_only(self):
		p = sheet(0.5, 40.0)
		tone = np.full(len(p), 1.01)
		up = np.full(len(p), -1.0)
		forward = finish.weathering(p, np.full(len(p), 400.0), up, tone, dict(WEAR, mottle=0.0))
		aft = finish.weathering(p, np.full(len(p), 660.0), up, tone, dict(WEAR, mottle=0.0, exhaust=dict(WEAR["exhaust"], amount=0.0)))
		upper = finish.weathering(p, np.full(len(p), 660.0), -up, tone, dict(WEAR, mottle=0.0, exhaust=dict(WEAR["exhaust"], amount=0.0)))
		self.assertTrue(np.allclose(forward, tone))                       # nothing ahead of the grime's start
		self.assertLess(float(np.min(aft / tone)), 1 - 0.5 * WEAR["grime"]["amount"])   # streaks under the aft fuselage
		self.assertGreater(float(np.mean(aft / tone)), 1 - WEAR["grime"]["amount"])     # but not all of it dark
		self.assertTrue(np.allclose(upper, tone))                         # none on skin facing up

	def test_the_exhaust_stains_darker_towards_the_nozzles(self):
		p = sheet(0.5, 20.0)
		up = np.ones(len(p))
		w = dict(WEAR, mottle=0.0)
		means = [float(np.mean(finish.weathering(p, np.full(len(p), s), up, np.ones(len(p)), w))) for s in (600.0, 660.0, 690.0)]
		self.assertEqual(means[0], 1.0)
		self.assertLess(means[2], means[1])
		self.assertLess(means[1], 1.0)
		self.assertGreater(means[2], 1 - WEAR["exhaust"]["amount"])

	def test_a_clean_surface_takes_neither_grime_nor_staining(self):
		# skin facing down at the nozzles, where both lie: stained (the
		# default) darker than the mottle alone; clean (stained 0) the mottle
		# alone, as at a station neither reaches; half stained between
		p = sheet(0.5, 20.0)
		down = -np.ones(len(p))
		tone = np.ones(len(p))
		w = dict(WEAR, mottle=0.0)
		at = np.full(len(p), 690.0)
		stained = finish.weathering(p, at, down, tone, w)
		clean = finish.weathering(p, at, down, tone, w, np.zeros(len(p)))
		half = finish.weathering(p, at, down, tone, w, np.full(len(p), 0.5))
		self.assertLess(float(stained.mean()), 1 - 0.5 * WEAR["exhaust"]["amount"])
		np.testing.assert_allclose(clean, 1.0)
		self.assertTrue((half >= stained - 1e-12).all() and (half <= clean + 1e-12).all())
		np.testing.assert_allclose(finish.weathering(p, at, down, tone, w, 1.0), stained)


class BorderingTest(unittest.TestCase):
	# A hinged surface's seam (finish.bordering()): a box of quads, its four
	# sides round faces 0 (top) and 1 (bottom), faces 2-5; corners 0-3 the
	# top's, 4-7 the bottom's
	BOX = [[0, 1, 2, 3], [7, 6, 5, 4], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]

	def test_a_wall_lying_on_the_panel_is_ringed_by_its_four_edges(self):
		# the side 2 against the panel, the rest in the open: the seam is the
		# side's outline, where it meets the top, the bottom and both ends
		lying = [0, 0, 1, 0, 0, 0]
		self.assertEqual(sorted(finish.bordering(self.BOX, lying)), [(0, 1), (0, 4), (1, 5), (4, 5)])

	def test_two_faces_lying_on_the_panel_share_no_seam(self):
		# the side and an end both against it: the edge between them lies
		# inside the cut, and the seam runs round the two
		lying = [0, 0, 1, 1, 0, 0]
		self.assertEqual(sorted(finish.bordering(self.BOX, lying)), [(0, 1), (0, 4), (1, 2), (2, 6), (4, 5), (5, 6)])

	def test_a_face_on_a_part_that_draws_its_own_seam_borders_nothing(self):
		# the end lying on a surface whose own seam it is: only the side on the
		# panel draws, and not along the end
		lying = [0, 0, 1, -1, 0, 0]
		self.assertEqual(sorted(finish.bordering(self.BOX, lying)), [(0, 1), (0, 4), (4, 5)])

	def test_a_surface_lying_on_nothing_has_no_seam(self):
		self.assertEqual(finish.bordering(self.BOX, [0] * 6), [])

	def test_settled_lays_a_seam_out_alike_however_it_came(self):
		# the same three segments in another order, two of them turned and a
		# corner a thousandth of an inch off: the same segments, each from its
		# lesser end, in order; one of no length dropped
		a, b, c, d = [500.0, 110.0, -60.0], [520.0, 110.5, -60.0], [520.0, 110.5, -80.0], [500.0, 110.0, -80.0]
		first = np.array([[a, b], [b, c], [c, d], [d, d]])
		second = np.array([[c, d], [np.add(c, 0.001), b], [b, a]])
		one, kept = finish.settled(first)
		two, order = finish.settled(second)
		np.testing.assert_allclose(one, two)
		self.assertEqual(kept.tolist(), [2, 0, 1])
		self.assertEqual(order.tolist(), [0, 2, 1])
		self.assertTrue(all(tuple(s[0]) < tuple(s[1]) for s in one))

	def test_an_open_edge_is_no_seam(self):
		# the top removed: its edges, each on one face now, draw nothing,
		# though the side under them lies on the panel
		faces = self.BOX[1:]
		lying = [0, 1, 0, 0, 0]
		self.assertEqual(sorted(finish.bordering(faces, lying)), [(0, 4), (1, 5), (4, 5)])


class SheetTest(unittest.TestCase):
	# The fine sheet's texels placed on the faces that cover them (laid()) and
	# the coarse maps read at them (between())
	def quilt(self, across=12):
		# a square of triangles, turned 23 degrees, every third wound the other way
		line = np.linspace(-0.3, 0.3, across + 1)
		grid = np.stack(np.meshgrid(line, line), -1) @ np.array([[0.92, -0.39], [0.39, 0.92]]) + 0.5
		out = np.array([t for i in range(across) for j in range(across) for t in ((grid[i, j], grid[i, j + 1], grid[i + 1, j + 1]), (grid[i, j], grid[i + 1, j + 1], grid[i + 1, j]))])
		out[::3] = out[::3][:, ::-1]
		return out

	def test_a_texel_takes_the_place_its_centre_has_on_the_face_over_it(self):
		faces, size = self.quilt(), 256
		row, column, face, share = finish.laid(faces, size, 0, size)
		place = np.einsum("nk,nkj->nj", share, faces[face]) * size - 0.5
		off = np.hypot(place[:, 0] - column, place[:, 1] - row)
		edges = finish_edges(faces, size, row, column)
		self.assertLess(float(off[edges > 1].max()), 1e-3)
		self.assertLess(float(off.max()), 0.75)   # one an edge only crosses takes the edge's nearest point

	def test_every_texel_whose_centre_is_covered_is_painted_once(self):
		faces, size = self.quilt(), 256
		row, column, _, _ = finish.laid(faces, size, 0, size)
		self.assertEqual(len(np.unique(row * size + column)), len(row))
		y, x = np.mgrid[0:size, 0:size]
		inside = finish_edges(faces, size, y.ravel(), x.ravel()) > 0
		found = np.zeros(size * size, bool)
		found[row * size + column] = True
		self.assertTrue(found[inside].all())
		self.assertLess(int(found.sum()) - int(inside.sum()), 4 * 160 * 1.5)   # and past it only the texels its rim crosses

	def test_bands_of_rows_give_what_the_whole_sheet_does(self):
		faces, size = self.quilt(), 256
		whole = finish.laid(faces, size, 0, size)
		parts = [finish.laid(faces, size, k, min(k + 50, size)) for k in range(0, size, 50)]
		for k in range(4):
			np.testing.assert_array_equal(np.concatenate([p[k] for p in parts]), whole[k])

	def test_a_strip_thinner_than_a_texel_is_painted_its_whole_length(self):
		_, column, _, _ = finish.laid(np.array([[[0.1, 0.1], [0.9, 0.5], [0.9, 0.5005]]]), 256, 0, 256)
		self.assertGreaterEqual(len(np.unique(column)), int(0.8 * 256))

	def test_a_coarse_map_is_read_between_its_texels(self):
		slope = np.add.outer(np.arange(8.0), 10 * np.arange(8.0))
		rows, columns = np.array([5, 6, 9]), np.array([4, 7, 8])
		np.testing.assert_allclose(finish.between(slope, rows, columns, 2), (rows + 0.5) / 2 - 0.5 + 10 * ((columns + 0.5) / 2 - 0.5), rtol=1e-6)
		np.testing.assert_allclose(finish.between(np.stack([slope, -slope], -1), rows, columns, 2)[:, 1], -finish.between(slope, rows, columns, 2), rtol=1e-6)


def finish_edges(faces, size, row, column):
	# How far inside the quilt's square each texel's centre lies, in texels
	# (negative: outside)
	p = (np.stack([column, row], -1) + 0.5) / size - 0.5
	back = p @ np.array([[0.92, -0.39], [0.39, 0.92]]).T / (0.92 ** 2 + 0.39 ** 2)
	return (0.3 - np.abs(back).max(-1)) * size


class LetteringTest(unittest.TestCase):
	# The reference jet's lettering (word(), number(), star())
	def test_marines_is_as_long_as_the_photos_measure_it(self):
		ink = finish.word("MARINES", 10.0, 20)
		self.assertEqual(ink.shape[0], 200)
		self.assertAlmostEqual(ink.shape[1] / 20, 52.5, delta=0.6)   # FS 605.2 to 552.7

	def test_a_words_uprights_are_a_block_wide_and_its_letters_stand_apart(self):
		row = finish.word("II", 12.0, 10)[60] > 0.5
		runs = np.diff(np.flatnonzero(np.diff(np.r_[0, row.astype(int), 0])))
		np.testing.assert_allclose(runs, [20, 16, 20], atol=1)

	def test_a_lean_carries_the_top_and_leaves_the_foot(self):
		for lean in (-0.3, 0.3):
			ink = finish.word("I", 12.0, 10, lean) > 0.5
			middle = lambda k: float(np.flatnonzero(ink[k]).mean())
			self.assertAlmostEqual(middle(5) - middle(-6), lean * 110, delta=3)

	def test_letters_with_holes_keep_them(self):
		for letter, at in (("A", (0.6, 0.5)), ("0", (0.5, 0.5)), ("4", (0.45, 0.48)), ("8", (0.3, 0.5)), ("R", (0.3, 0.45))):
			ink = finish.word(letter, 12.0, 20)
			self.assertLess(float(ink[int(at[0] * ink.shape[0]), int(at[1] * ink.shape[1])]), 0.1, letter)

	def test_the_serial_number_is_as_long_as_the_photos_measure_it(self):
		ink = finish.number("164718", 3.85, 40)
		self.assertAlmostEqual(ink.shape[1] / 40, 14.4, delta=0.15)
		# a stroke as wide as theirs: the first figure's
		self.assertAlmostEqual(float((ink[ink.shape[0] // 2, :40] > 0.5).sum()) / 40, 0.64, delta=0.05)
		# and its figures fill it from end to end, a gap between each two
		ink = finish.number("164718", 6, 20).max(0) > 0.5
		self.assertTrue(ink[:3].any() and ink[-3:].any())
		self.assertEqual(int((np.diff(np.r_[0, ink.astype(int), 0]) == 1).sum()), 6)

	def test_a_stars_point_is_up_and_an_outlined_one_is_hollow(self):
		full, hollow = finish.star(10.0, 20), finish.star(10.0, 20, 0.7)
		self.assertGreater(full[8, 100], 0.5)
		self.assertLess(full[-8, 100], 0.5)
		self.assertGreater(full[100, 100], 0.9)
		self.assertLess(hollow[100, 100], 0.1)
		# its line's width across the lower edge between the two feet
		column = hollow[100:, 100] > 0.5
		self.assertAlmostEqual(column.sum() / 20 * math.cos(math.radians(36)), 0.7, delta=0.1)


class NozzleTest(unittest.TestCase):
	# The nozzles' bare metal (layout.paint.nozzle): the flaps outside and in,
	# the ring ahead of them and the brackets at the exit, on a nozzle of 12
	# flaps from FS 690 to 713.3, its throat at 702 and its tabs at 707.7
	RUNS = (690.0, 713.3, 702.0, 707.7, -0.25)

	def setUp(self):
		self.spec = json.loads(Path(__file__).with_name("facts.json").read_text())["layout"]["paint"]["nozzle"]
		self.still = dict(self.spec, streaks={"amount": 0.0, "flap": 0.0, "ripple": 0.0}, ring=dict(self.spec["ring"], spread=0.0, soot=0.0))

	def flaps(self, spec, station, turn, side=1, facing=1.0, aft=0.0, out=17.0):
		station, turn = np.broadcast_arrays(np.asarray(station, float), np.asarray(turn, float))
		one = np.ones(station.shape)
		return finish.flaps(spec, 12, self.RUNS, (station, turn, side * one, out * one), facing * one, aft * one)

	def ring(self, spec, station, turn, side=1):
		station, turn = np.broadcast_arrays(np.asarray(station, float), np.asarray(turn, float))
		return finish.fairing(spec, 690.0, station, turn, side * np.ones(station.shape), 17.5)

	def dark(self, tone, turn):
		# the middles of the dark runs along a line of texels
		held = np.diff(np.r_[0, (tone < 0.55 * tone.max()).astype(int), 0])
		return [turn[(a + b - 1) // 2] for a, b in zip(np.flatnonzero(held == 1), np.flatnonzero(held == -1))]

	def test_a_seam_stands_between_every_two_flaps(self):
		turn = np.arange(-179, 180, 0.05)
		found = self.dark(self.flaps(self.still, 700.0, turn)[:, 0], turn)
		np.testing.assert_allclose(found, np.arange(-165, 180, 30), atol=0.2)

	def test_the_tabs_seams_step_round_anticlockwise_from_behind_on_both_engines(self):
		# degrees run outboard: clockwise from behind on the right, anticlockwise on the left
		turn = np.arange(-20, 40, 0.05)
		for side, stepped in ((1, 7.5), (-1, 22.5)):
			found = self.dark(self.flaps(self.still, 710.0, turn, side)[:, 0], turn)
			self.assertTrue(any(abs(t - stepped) < 0.3 for t in found), (side, found))
			self.assertFalse(any(abs(t - 15) < 0.3 for t in found), (side, found))

	def test_the_shade_lies_clockwise_of_each_seam_from_behind(self):
		for side in (1, -1):
			clockwise, other = (self.flaps(self.still, [700.0], 15 + side * t, side)[0, 0] for t in (2.0, -2.0))
			self.assertLess(clockwise, 0.9 * other)

	def test_the_joint_with_the_ring_is_dark_on_both_sides_and_the_metal_past_it_is_not(self):
		for tone in (self.flaps(self.still, [690.0, 692.0], 5.0), self.ring(self.still, [690.0, 688.0], 5.0)):
			self.assertLess(tone[0, 0], 0.4 * tone[1, 0])

	def test_the_lining_is_sooty_by_its_seams_and_its_throat(self):
		middle, seam, throat = self.flaps(self.still, [709.0, 709.0, 702.2], [5.0, 14.5, 5.0], facing=-1.0, out=12.0)[:, 0]
		self.assertLess(seam, 0.6 * middle)
		self.assertLess(throat, 0.6 * middle)
		# dark ahead of the throat
		np.testing.assert_allclose(self.flaps(self.still, [700.0], 5.0, facing=-1.0)[0], np.array(self.spec["deep"]) / 255, atol=1e-6)

	def test_four_slots_stand_down_each_linings_middle(self):
		station, turn = np.meshgrid(np.arange(702.0, 713.3, 0.05), np.arange(-7, 7, 0.05), indexing="ij")
		hole = np.abs(self.flaps(self.still, station.ravel(), turn.ravel(), facing=-1.0, out=12.0) - np.array(self.spec["deep"]) / 255).max(1).reshape(station.shape) < 1e-6
		rows = np.diff(np.r_[0, hole.any(1).astype(int), 0])
		starts = np.flatnonzero(rows == 1)
		self.assertEqual(len(starts), 3)
		counts = [int((np.diff(np.r_[0, hole[k + 1].astype(int), 0]) == 1).sum()) for k in starts]
		self.assertEqual(counts, [2, 1, 1])   # from the throat to the exit

	def test_brackets_stand_light_on_the_exits_dark_ring(self):
		turn = np.arange(-15, 15, 0.05)
		light = self.flaps(self.still, 713.3, turn, facing=0.0, aft=1.0, out=15.0)[:, 0] > 0.3
		self.assertEqual(int((np.diff(np.r_[0, light.astype(int), 0]) == 1).sum()), 3)

	def test_the_ring_is_thirty_six_panels_each_its_own_tone(self):
		turn = np.arange(-179, 179, 0.05)
		found = self.dark(self.ring(self.still, 686.0, turn)[:, 0], turn)
		np.testing.assert_allclose(found, np.arange(-170, 180, 10), atol=0.2)
		tones = self.ring(dict(self.spec, ring=dict(self.spec["ring"], soot=0.0)), 686.0, np.arange(-175, 180, 10))[:, 0]
		self.assertGreater(len(set(tones.round(4))), 30)

	def test_soot_streaks_the_rings_lower_half_alone(self):
		turn = np.arange(-180, 180, 0.25)
		share = self.ring(self.spec, 686.0, turn)[:, 0] / self.ring(dict(self.spec, ring=dict(self.spec["ring"], soot=0.0)), 686.0, turn)[:, 0]
		low = np.abs(turn) > 130
		self.assertLess(share[low].min(), 0.6)
		self.assertGreater(share[np.abs(turn) < 75].min(), 0.999)

	def test_the_metals_tone_is_even_but_for_its_streaks_and_ripples(self):
		station, turn = (x.ravel() for x in np.meshgrid(np.arange(694, 706, 0.25), np.arange(-9, 9, 0.5), indexing="ij"))
		still = self.flaps(self.still, station, turn)[:, 0]
		for own in ("amount", "ripple"):
			tone = self.flaps(dict(self.still, streaks=dict(self.still["streaks"], **{own: self.spec["streaks"][own]})), station, turn)[:, 0]
			spread = (tone / still).std()
			self.assertGreater(spread, 0.4 * self.spec["streaks"][own], own)
			self.assertLess(spread, 0.06, own)


class DepthTest(unittest.TestCase):
	def test_open_skin_keeps_its_paint_and_a_wells_back_goes_dark(self):
		self.assertAlmostEqual(float(finish.depth(np.array(1.0))), 1.0)
		self.assertGreater(float(finish.depth(np.array(0.7))), 0.95)
		self.assertAlmostEqual(float(finish.depth(np.array(0.0))), finish.FLOOR * (1 - finish.GROUND))
		self.assertTrue((np.diff(finish.depth(np.linspace(0, 1, 50))) > 0).all())


class SheetedTest(unittest.TestCase):
	# A pylon's side wearing its photo (finish.sheeted(), lit()): a sheet of
	# 40 by 10 pixels of 0.5 in, its top left 1 in ahead of the pylon's nose
	# and 4 in over it, clean but for a dark spot 9-11 in aft of the nose and
	# 1-2 in over it, and a red one at 14-16 in, 0-1 in under it
	@classmethod
	def setUpClass(cls):
		image = np.full((10, 40, 3), 127.5, np.float32)
		image[4:6, 20:24] = 25.5
		image[8:10, 30:34] = [127.5, 63.75, 63.75]
		cls.sheet = {"image": image, "corner": [-1.0, 4.0], "texel": 0.5}

	def shares(self, *places):
		# at [aft of the nose, above it, to the left] in inches, the nose away
		# from the origin
		nose = np.array([3.0, -2.0, 1.0])
		return finish.sheeted(self.sheet, nose + np.array([[-aft, left, over] for aft, over, left in places], float) * INCH, nose)

	def test_each_place_wears_what_the_photo_shows_there(self):
		out = self.shares((10, 1.5, 3), (15, -0.5, 3), (5, 1.5, 3), (10, 3.5, 3))
		np.testing.assert_allclose(out, [[0.2] * 3, [1, 0.5, 0.5], [1] * 3, [1] * 3], atol=1e-5)

	def test_both_sides_and_the_bottom_wear_the_same(self):
		np.testing.assert_allclose(self.shares((10, 1.5, -3), (10, 1.5, 0)), [[0.2] * 3] * 2, atol=1e-5)

	def test_past_the_sheets_edges_its_edge_carries_on(self):
		np.testing.assert_allclose(self.shares((15, -9, 3), (-30, 30, 3), (99, 1.5, 3)), [[1, 0.5, 0.5], [1] * 3, [1] * 3], atol=1e-5)

	def test_a_share_is_of_the_paints_light_not_of_its_number(self):
		# half the light of sRGB 0.6 is sRGB 0.4357, not 0.3; black stays black
		np.testing.assert_allclose(finish.lit(np.array([0.6, 0.02, 0.0]), 0.5), [0.4357, 0.01, 0.0], atol=2e-4)
		np.testing.assert_allclose(finish.lit(np.array([0.6]), 1.0), [0.6], atol=1e-6)

	def test_only_the_kind_with_a_sheet_wears_it(self):
		where = np.stack(np.meshgrid(np.arange(9.3, 10.7, 0.1), np.arange(1.3, 1.7, 0.1), indexing="ij"), -1)
		where = np.stack([-where[..., 0], np.full(where.shape[:-1], 3.0), where[..., 1]], -1) * INCH
		spec = dict(SPEC, pylon={"sheet": self.sheet})
		mean = {kind: luminance(finish.colour(spec, GREY, np.ones(where.shape[:-1]), where, np.ones(where.shape[:-1], int), [dict(TANK, kind=kind)], np.full(where.shape[:-1], 0.1))).mean() for kind in ("pylon", "rack")}
		self.assertAlmostEqual(mean["pylon"] / mean["rack"], luminance(finish.lit(GREY, 0.2)) / luminance(GREY), delta=0.03)

	def test_a_round_parts_sheet_is_unrolled_from_its_belly(self):
		# 60 in by the round, 8 pixels of 45 degrees: dark 20-22 in aft of the
		# nose on its right side (turns 45 to 90), red on its left (-90 to -45)
		image = np.full((8, 60, 3), 127.5, np.float32)
		image[5, 20:22], image[2, 20:22] = 25.5, [127.5, 63.75, 63.75]
		sheet = {"image": image, "texel": 1.0, "round": True}
		at = lambda *places: finish.unrolled(sheet, *np.array(places, float).T)
		np.testing.assert_allclose(at((21, 67.5), (21, -67.5), (21, 22.5), (10, 67.5)), [[0.2] * 3, [1, 0.5, 0.5], [1] * 3, [1] * 3], atol=1e-5)
		# it closes on itself under the belly, and past its ends they carry on
		image[0], image[7] = 100.0, 50.0
		np.testing.assert_allclose(at((21, -180), (21, 180), (-9, 157.5), (99, 157.5)), np.array([[75] * 3, [75] * 3, [50] * 3, [50] * 3]) / 127.5, atol=1e-5)
		# a tank wears it by its place round the tank's own axis
		spec = dict(SPEC, tank={"sheet": sheet})
		where = skin(np.linspace(20.8, 21.2, 20), np.linspace(66, 69, 20))
		self.assertAlmostEqual(np.median(luminance(paint(where, spec))) / np.median(luminance(paint(where, dict(SPEC, tank={"joints": []})))), luminance(finish.lit(GREY, 0.2)) / luminance(GREY), delta=0.03)

	def test_a_wingtip_rails_face_wears_its_photo_on_either_wing(self):
		# a rail lying on its side, its up inboard, on a wing's end: the dark
		# spot 9-11 in aft of its nose and 1-2 in over its axis as it stands
		# on the jet, whichever wing it is on, and tilted with its axis
		for name, up in (("left", [0.0, -1.0, 0.0]), ("right", [0.0, 1.0, 0.0])):
			axis = np.array([-math.cos(0.1), 0.0, math.sin(0.1)])   # its nose 5.7 degrees down
			frame = {"nose": [1.0, 2.0, 3.0], "axis": axis, "up": up}
			over = np.array([math.sin(0.1), 0.0, math.cos(0.1)])
			at = lambda *places: finish.faced(self.sheet, np.array(frame["nose"]) + np.array([a * axis + b * over - 1.5 * np.array(up) for a, b in places]) * INCH, frame)
			with self.subTest(name):
				np.testing.assert_allclose(at((10, 1.5), (15, -0.5), (10, -1.5), (5, 1.5)), [[0.2] * 3, [1, 0.5, 0.5], [1] * 3, [1] * 3], atol=1e-5)
				# the half of it turned outboard takes the photo's paint, from
				# `from` inches out, over whatever it wore; its other half none
				spec = dict(SPEC, tip={"face": dict(self.sheet, **{"from": 0.5})})
				where = np.array([[frame["nose"] + (a * axis + b * over + out * np.array(up)) * INCH for a in np.arange(9.4, 10.6, 0.1)] for b in np.arange(1.2, 1.8, 0.1) for out in (-1.5, -0.2, 1.5)], float)
				out = luminance(finish.colour(spec, GREY, np.ones(where.shape[:-1]), where, np.ones(where.shape[:-1], int), [dict(frame, name="rail", kind="tip")], np.full(where.shape[:-1], 0.1)))
				shares = [np.median(out[k::3]) / luminance(GREY) for k in range(3)]
				np.testing.assert_allclose(shares, [luminance(finish.lit(GREY, 0.2)) / luminance(GREY), 1.0, 1.0], atol=0.12)

	def test_the_rails_sheet_covers_it(self):
		# from the end of its cap to its cone, and its body's whole height
		from PIL import Image
		tip = LAYOUT["stores"]["rails"]["tip"]
		face = LAYOUT["stores"]["paint"]["tip"]["face"]
		with Image.open(HERE / face["file"]) as image:
			wide, high = image.size
		long = float(np.linalg.norm(np.subtract(tip["aft"], tip["front"])))
		self.assertLessEqual(face["corner"][0], tip["cap"])
		self.assertGreaterEqual(face["corner"][0] + wide * face["texel"], long - tip["cone"])
		self.assertGreaterEqual(face["corner"][1], 2.9)
		self.assertLessEqual(face["corner"][1] - high * face["texel"], -2.9)

	def test_the_tanks_sheet_covers_it(self):
		# from its nose to its tail, a texel no coarser round it than along it,
		# the paint clean (half of 255) under the pylon and where the star is
		# painted, and marked on both sides
		from PIL import Image
		sheet, tank = LAYOUT["stores"]["paint"]["tank"]["sheet"], LAYOUT["stores"]["tank"]
		with Image.open(HERE / sheet["file"]) as image:
			shares = np.asarray(image.convert("L"), float) / 127.5
		self.assertAlmostEqual(shares.shape[1] * sheet["texel"], float(np.linalg.norm(np.subtract(tank["tail"], tank["nose"]))), delta=0.5)
		self.assertLessEqual(2 * math.pi * RADIUS / shares.shape[0], sheet["texel"] * 1.05)
		at = lambda stations, turns: finish.unrolled({"image": np.repeat(shares[..., None] * 127.5, 3, -1).astype(np.float32), "texel": sheet["texel"]}, *(np.array(a, float).ravel() for a in np.meshgrid(stations, turns)))[..., 0]
		star = LAYOUT["stores"]["paint"]["markings"][0]
		for stations, turns in ((np.arange(90, 120, 1), np.arange(-8, 9, 4)), (star["station"] + np.arange(-5, 6), star["turn"] + np.arange(-15, 16, 5))):
			np.testing.assert_allclose(at(stations, turns), 1.0, atol=0.02)
		for side in (1, -1):
			marked = at(np.arange(60, 170, 0.5), side * np.arange(35, 135, 1))
			self.assertAlmostEqual(np.median(marked), 1.0, delta=0.05)
			self.assertGreater(np.percentile(marked, 98) - np.percentile(marked, 2), 0.15)
		# the tail cone's joint: a line, a darker band aft of it and a screw in that every 45 degrees
		around = np.arange(-180, 180, 1)
		line, band, ahead, aft = (np.median(at([station], around)) for station in (180.75, 181.4, 179.0, 183.5))
		self.assertLess(line, 0.4)
		self.assertTrue(0.45 < band < 0.75, band)
		self.assertGreater(min(ahead, aft), 0.95)
		screws = at([181.45], np.arange(21, 381, 45))
		self.assertLess(screws.max(), 0.8 * band)

	def test_the_tanks_profile_runs_smooth(self):
		# no corner between its rounded ends for the outline to show: each two of its lines within 4 degrees
		s, r = np.array(LAYOUT["stores"]["tank"]["profile"], float).T
		slopes = np.degrees(np.arctan(np.diff(r) / np.diff(s)))
		body = (s[1:-1] >= 5) & (s[1:-1] <= 184)
		self.assertLess(np.abs(np.diff(slopes))[body].max(), 4.0)
		self.assertGreater(slopes[0], 70)    # its tip and its end blunt
		self.assertLess(slopes[-1], -70)

	def test_the_pylons_sheets_cover_them(self):
		# each sheet's file reaches from its pylon's nose to its tail and from
		# its bottom to the wing over it
		from PIL import Image
		stores = LAYOUT["stores"]
		pylon, middle = stores["pylon"], stores["centreline"]
		for kind, long, tall in (("pylon", pylon["tail"][0] - pylon["nose"][0], pylon["back"][0][1] - pylon["nose"][1]), ("centreline", middle["back"] - 359.4, 6.0)):
			sheet = stores["paint"][kind]["sheet"]
			wide, high = Image.open(HERE / sheet["file"]).size
			with self.subTest(kind):
				self.assertLessEqual(sheet["corner"][0], 0.0)
				self.assertGreaterEqual(sheet["corner"][0] + wide * sheet["texel"], long - 0.5)
				self.assertGreaterEqual(sheet["corner"][1], tall)
				self.assertLessEqual(sheet["corner"][1] - high * sheet["texel"], 0.0)


class WornTest(unittest.TestCase):
	# The photos' wear laid on the skin (finish.worn()): a sheet 100 by 60 in
	# a side, all of its right read 20 in out but the last 20 in along it, of
	# its left the first half only; a dark spot at FS 130, WL 100 on the
	# right, and one at FS 170 on the left where nothing was read
	SPEC = {"box": [[100, 200], [80, 140]], "scale": 2, "span": 0.35, "near": 2.5, "amount": 1.0, "fill": {"streak": 0.0, "wide": 1.5, "long": 20, "drift": 0.0, "slow": 14}}

	@classmethod
	def setUpClass(cls):
		cls.sheet = np.zeros((240, 200, 3), np.uint8)
		cls.sheet[..., 0], cls.sheet[..., 1] = 128, 20
		cls.sheet[:120, :160, 2], cls.sheet[120:, :100, 2] = 255, 255
		cls.sheet[74:86, 54:66, 0] = 55       # right: FS 127-133, WL 97-103
		cls.sheet[120:, 0:100, 0] = 146       # left: a little lighter

	def factor(self, place, normal=(0, 0, 1), **change):
		return float(finish.worn(np.array([place], float), np.array([normal], float), self.sheet, dict(self.SPEC, **change))[0])

	def test_the_skin_the_photos_read_wears_what_they_show(self):
		self.assertAlmostEqual(self.factor((130, 100, 20)), np.exp(-73 / 127 * 0.35), places=3)
		self.assertAlmostEqual(self.factor((115, 100, 20)), 1, places=3)
		self.assertAlmostEqual(self.factor((130, 100, -20), (0, 0, -1)), np.exp(18 / 127 * 0.35), places=3)

	def test_a_side_not_read_takes_the_others_at_its_mirror_image(self):
		self.sheet[74:86, 134:146, 0] = 55   # right: FS 167-173, which the left's photos never saw
		self.addCleanup(self.sheet.__setitem__, (slice(74, 86), slice(134, 146), 0), 128)
		self.assertAlmostEqual(self.factor((170, 100, -20), (0, 0, -1)), np.exp(-73 / 127 * 0.35), places=3)

	def test_skin_behind_or_turned_from_what_was_read_does_not_wear_it(self):
		for what, place, normal in (("a fin behind it", (130, 100, 40), (0, 0, 1)), ("its top", (130, 100, 20), (0, 1, 0)), ("an inner wall", (130, 100, 20), (0, 0, -1))):
			with self.subTest(what):
				self.assertAlmostEqual(self.factor(place, normal), 1, places=3)

	def top(self, **fill):
		# the wear on a level top 120 in square, which no photo of a side reads
		stations, across = np.meshgrid(np.arange(300, 420, 0.5), np.arange(-60, 60, 0.5))
		places = np.stack([stations.ravel(), np.full(stations.size, 110.0), across.ravel()], -1)
		return np.log(finish.worn(places, np.tile([0.0, 1.0, 0.0], (len(places), 1)), self.sheet, dict(self.SPEC, fill=dict(self.SPEC["fill"], **fill)))).reshape(stations.shape)

	def test_skin_never_seen_wears_faint_streaks_along_the_stations(self):
		out = self.top(streak=0.02)
		self.assertAlmostEqual(float(out.std()), 0.02, delta=0.005)
		along, over = (np.corrcoef(a.ravel(), b.ravel())[0, 1] for a, b in ((out[:, :-6], out[:, 6:]), (out[:-6], out[6:])))   # 3 in apart
		self.assertGreater(along, 0.6)
		self.assertLess(over, 0.2)

	def test_a_slow_drift_lies_under_the_streaks(self):
		out = self.top(drift=0.02)
		self.assertAlmostEqual(float(out.std()), 0.02, delta=0.008)
		self.assertGreater(np.corrcoef(out[:-6].ravel(), out[6:].ravel())[0, 1], 0.8)

	def test_the_same_skin_wears_the_same_whatever_is_painted_with_it(self):
		places = np.stack([np.linspace(300, 420, 2500), np.full(2500, 110.0), np.linspace(-60, 60, 2500)], -1).astype(np.float32)
		spec = dict(self.SPEC["fill"], streak=0.02, drift=0.01)
		np.testing.assert_array_equal(finish.streaked(places, spec)[2000:], finish.streaked(places[2000:], spec))


class GrimedTest(unittest.TestCase):
	# The dirt lodged along a seam (finish.grimed()): a sheet 60 in square,
	# a line across it at station 30
	SEAM = np.array([[[30.0, 0, 0], [30.0, 60, 0]]])
	SPEC = {"amount": 0.2, "reach": 2.0}

	def setUp(self):
		self.points = sheet(0.25, 60.0)
		self.out = finish.grimed(self.points, self.SEAM, self.SPEC)
		self.off = np.abs(self.points[:, 0] - 30)

	def test_dirt_lies_along_the_line_and_none_past_its_reach(self):
		self.assertTrue((self.out[self.off >= 2.0] == 1).all())
		self.assertGreaterEqual(float(self.out.min()), 0.8)
		along = np.stack([np.arange(0, 6000, 0.5), np.zeros(12000), np.zeros(12000)], -1)   # half of `amount`, on a long line's mean
		self.assertAlmostEqual(float(finish.grimed(along, np.array([[[0.0, 0, 0], [6000.0, 0, 0]]]), self.SPEC).mean()), 0.9, delta=0.01)

	def test_it_fades_away_from_the_line(self):
		means = [float(self.out[(self.off >= a) & (self.off < a + 0.5)].mean()) for a in (0.0, 0.5, 1.0, 1.5)]
		self.assertEqual(means, sorted(means))
		self.assertGreater(means[-1], 0.985)

	def test_it_comes_and_goes_along_the_line(self):
		self.assertGreater(float(self.out[self.off < 0.2].std()), 0.03)

	def test_no_line_leaves_the_paint_clean(self):
		self.assertTrue((finish.grimed(self.points, np.zeros((0, 2, 3)), self.SPEC) == 1).all())


if __name__ == "__main__":
	unittest.main()
