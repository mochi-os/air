# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_paint.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
import paint  # noqa: E402

INCH = paint.INCH
R = 5.0


def skin(stations, rolls, radius=R):
	# texels on a cylinder: (station, roll) grids as Blender places them (x
	# forward, y port, z up, metres) about a centre of gravity at station 0
	s, r = np.meshgrid(np.asarray(stations, float), np.asarray(rolls, float), indexing="ij")
	where = np.stack([-s * INCH, -radius * np.sin(np.radians(r)) * INCH, radius * np.cos(np.radians(r)) * INCH], -1)
	normal = np.stack([np.zeros_like(s), -np.sin(np.radians(r)), np.cos(np.radians(r))], -1)
	return s, r, where, normal


def layout(**changes):
	out = {"finishes": {"paint": [200, 190, 165]}, "yellow": [255, 170, 7], "bands": [{"station": [0.0, 2.0]}, {"station": [4.0, 6.0]}],
		"stencils": [], "surfaces": {"paint": [0.8, 0], "sensor": [0.5, 0], "metal": [0.4, 0.6], "tape": [0.2, 1], "label": [0.6, 0]}, "wear": {"mottle": 0.0, "grain": 0.0, "fade": 0.0}, "bumps": {"size": 0.12, "depth": 0.015}}
	out.update(changes)
	return out


def painted(lay, s, r, where, normal, part=None):
	# the atlas's colour over the texels, the plain paint under every one
	paint_colour = paint.linear(lay["finishes"]["paint"])
	albedo = np.broadcast_to(paint_colour, s.shape + (3,)).copy()
	part = np.full(s.shape, paint.PARTS["body"]) if part is None else part
	return paint.colour(lay, 0.0, albedo, where, normal, part, np.full(s.shape, 0.02), lambda station: np.full(np.shape(station), R))[0]


class PlacesTest(unittest.TestCase):
	def test_station_roll_and_distance(self):
		s, r, where, _ = skin([10.0], [0.0, 90.0, 180.0, 270.0])
		station, roll, off = paint.places(where, 0.0)
		np.testing.assert_allclose(station, 10.0)
		np.testing.assert_allclose(roll, [[0, 90, 180, 270]], atol=1e-9)
		np.testing.assert_allclose(off, R)


class BandsTest(unittest.TestCase):
	def test_a_band_covers_its_stations_and_its_edges_within_a_texel(self):
		lay = layout()
		cover = paint.bands(lay, np.array([1.0, 3.0, 5.0, 4.0, 7.0]), np.full(5, 0.02))
		np.testing.assert_allclose(cover, [1, 0, 1, 0.5, 0])

	def test_the_skin_inside_a_band_is_yellow(self):
		s, r, where, normal = skin([1.0, 3.0], [270.0])
		out = painted(layout(), s, r, where, normal)
		yellow = paint.linear([255, 170, 7])
		np.testing.assert_allclose(out[0, 0], yellow, atol=1e-6)
		np.testing.assert_allclose(out[1, 0], paint.linear([200, 190, 165]), atol=1e-6)

	def test_the_nose_face_wears_the_first_band(self):
		# the case's flat front round the nose fitting, facing forward at station 0
		s = np.zeros((1, 1))
		where = np.array([[[0.0, 0.0, 2.3 * INCH]]])
		normal = np.array([[[1.0, 0.0, 0.0]]])
		out = painted(layout(), s, s, where, normal)
		np.testing.assert_allclose(out[0, 0], paint.linear([255, 170, 7]), atol=1e-6)
		# with no band from the face it keeps the coating
		out = painted(layout(bands=[{"station": [3.0, 5.0]}]), s, s, where, normal)
		np.testing.assert_allclose(out[0, 0], paint.linear([200, 190, 165]), atol=1e-6)

	def test_another_part_wears_no_band(self):
		s, r, where, normal = skin([1.0], [270.0])
		out = painted(layout(), s, r, where, normal, part=np.full(s.shape, paint.PARTS["fin"]))
		np.testing.assert_allclose(out[0, 0], paint.linear([200, 190, 165]), atol=1e-6)


class StencilTest(unittest.TestCase):
	MARKING = {"station": [10.0, 14.0], "arc": [-3.0, 1.0], "upward": True, "sides": ["left"], "colour": [52, 50, 54], "height": 0.72,
		"text": ["FIRST LINE OF FOUR", "", "", ""]}

	def test_upward_lettering_runs_up_the_arc_and_stacks_aft(self):
		ink = paint.rotated(self.MARKING)
		# rows down the arc (4 in), columns along the stations (4 in)
		self.assertEqual(ink.shape, (4 * paint.DENSITY, 4 * paint.DENSITY))
		inked = ink > 0.5
		columns = np.nonzero(inked.any(0))[0]
		rows = np.nonzero(inked.any(1))[0]
		# the one line in the first quarter of the stations, the forward one
		self.assertLess(columns.max(), ink.shape[1] / 4)
		# and running most of the arc's length
		self.assertGreater(rows.max() - rows.min(), 0.8 * ink.shape[0])

	def test_upward_lettering_reads_up_the_side(self):
		# a line starts at its box's start: a short one, read up the side,
		# lies low on it (the drawing's bottom rows), never high
		ink = paint.rotated(dict(self.MARKING, text=["II", "", "", ""]))
		rows = np.nonzero((ink > 0.5).any(1))[0]
		self.assertGreater(rows.min(), 0.8 * ink.shape[0])

	def test_a_left_marking_paints_the_left_side_alone(self):
		lay = layout(stencils=[dict(self.MARKING, text=["MMMM", "MMMM", "MMMM", "MMMM"])], bands=[])
		s, r, where, normal = skin(np.linspace(10.2, 13.8, 10), [270.0 - math.degrees(1.0 / R), 90.0 + math.degrees(1.0 / R)])
		out = painted(lay, s, r, where, normal)
		coat = paint.linear([200, 190, 165])
		self.assertTrue(np.any(np.abs(out[:, 0] - coat).max(-1) > 0.1), "nothing lettered on the left")
		np.testing.assert_allclose(out[:, 1], np.broadcast_to(coat, out[:, 1].shape), atol=1e-6)


class SensorTest(unittest.TestCase):
	# the proximity sensor's radome: a skirt 2.4 in round ahead of the nose
	# face, its dome ahead of that
	SENSOR = {"skirt": 2.4, "dome": [2.5, 5.0], "disc": [0.65, 0.13], "collar": 0.7, "bosses": {"count": 4, "length": 0.6, "width": 0.6, "height": 0.2, "screw": 0.1, "pocket": [0.3, 0.2]}}
	CREAM = [202, 204, 178]
	METAL = [140, 128, 108]

	def lay(self):
		return layout(sensor=self.SENSOR, finishes={"paint": [200, 190, 165], "sensor": self.CREAM, "metal": self.METAL})

	def test_each_boss_wears_its_screws_head_on_its_front(self):
		# a boss's pocket's back stands 1.1 in ahead of the nose face, its
		# middle 2.5 in off the axis, the first an eighth of a turn from the top
		cream, metal = paint.linear(self.CREAM), paint.linear(self.METAL)
		eighth = math.sqrt(0.5)
		# (inches to the right, inches up): the screw's middle, its edge's outside, the same on the top boss's place (none there), and on the next boss
		spots = [(2.5 * eighth, 2.5 * eighth), (2.5 * eighth + 0.2, 2.5 * eighth), (0.0, 2.5), (2.5 * eighth, -2.5 * eighth)]
		where = np.array([[1.1 * INCH, -right * INCH, up * INCH] for right, up in spots])[None]
		normal = np.broadcast_to([1.0, 0.0, 0.0], where.shape)
		albedo = np.broadcast_to(cream, where.shape).copy()
		shape = where.shape[:-1]
		args = (where, normal, np.full(shape, paint.PARTS["body"]), np.full(shape, 0.02), lambda station: np.full(np.shape(station), R))
		out, shine = (layer[0] for layer in paint.colour(self.lay(), 0.0, albedo, *args))
		np.testing.assert_allclose(shine, [[0.4, 0.6], [0.5, 0], [0.5, 0], [0.4, 0.6]], atol=1e-6)   # the screws shine as metal, the radome as itself
		np.testing.assert_allclose(out[[0, 3]], np.broadcast_to(metal, (2, 3)), atol=1e-6)
		np.testing.assert_allclose(out[[1, 2]], np.broadcast_to(cream, (2, 3)), atol=1e-6)
		# a face looking another way there, the boss's side, stays plain
		side = np.broadcast_to([0.0, 0.0, 1.0], where.shape)
		np.testing.assert_allclose(paint.colour(self.lay(), 0.0, albedo, where, side, *args[2:])[0][0], np.broadcast_to(cream, (4, 3)), atol=1e-6)

	def test_the_domes_tip_wears_its_disc_and_button(self):
		cream = paint.linear(self.CREAM)
		offs = np.array([0.0, 0.4, 0.65, 0.9])
		where = np.stack([np.full(4, 4.9 * INCH), np.zeros(4), offs * INCH], -1)[None]
		normal = np.broadcast_to([1.0, 0.0, 0.0], where.shape)
		albedo = np.broadcast_to(cream, where.shape).copy()
		shape = where.shape[:-1]
		out = paint.colour(self.lay(), 0.0, albedo, where, normal, np.full(shape, paint.PARTS["body"]), np.full(shape, 0.02), lambda station: np.full(np.shape(station), R))[0][0]
		np.testing.assert_allclose(out[1], cream, atol=1e-6)   # the disc's face
		np.testing.assert_allclose(out[3], cream, atol=1e-6)   # the dome beyond it
		np.testing.assert_allclose(out[2], cream * 0.7, atol=1e-6)   # the line round it
		np.testing.assert_allclose(out[0], cream * 0.85, atol=1e-6)   # the button
		# the same places on the skirt, behind the dome's spring, stay plain
		where[..., 0] = 2.0 * INCH
		out = paint.colour(self.lay(), 0.0, albedo, where, normal, np.full(shape, paint.PARTS["body"]), np.full(shape, 0.02), lambda station: np.full(np.shape(station), R))[0][0]
		np.testing.assert_allclose(out, np.broadcast_to(cream, out.shape), atol=1e-6)


class TailTest(unittest.TestCase):
	SILVER, GREY, BLACK = [176, 172, 164], [159, 162, 168], [40, 40, 40]

	def shown(self, radius=R, **tail):
		# the fin's cone, painted grey, from 0 to 8 in aft and all round
		lay = layout(tail=tail, fin={"cone": [[0.0, R], [8.0, R]]})
		s, r, where, normal = skin(np.linspace(0, 8, 401), np.linspace(0, 358, 180), radius)
		albedo = np.broadcast_to(paint.linear(self.GREY), s.shape + (3,)).copy()
		out, self.shine = paint.colour(lay, 0.0, albedo, where, normal, np.full(s.shape, paint.PARTS["fin"]), np.full(s.shape, 0.02), lambda station: np.full(np.shape(station), R))
		return s, r, out

	def near(self, out, colour):
		return np.abs(out - paint.linear(colour)).max(-1) < 0.01

	def test_the_tape_rings_the_cone_and_nothing_else(self):
		s, _, out = self.shown(tape={"station": [3.0, 5.0], "colour": self.SILVER})
		self.assertTrue(self.near(out, self.SILVER)[(s > 3.05) & (s < 4.95)].all())
		self.assertTrue(self.near(out, self.GREY)[(s < 2.95) | (s > 5.05)].all())
		# and shines as foil there alone
		np.testing.assert_allclose(self.shine[(s > 3.05) & (s < 4.95)], [[0.2, 1]] * int(((s > 3.05) & (s < 4.95)).sum()), atol=1e-6)
		np.testing.assert_allclose(self.shine[(s < 2.95) | (s > 5.05)], [[0.8, 0]] * int(((s < 2.95) | (s > 5.05)).sum()), atol=1e-6)

	def test_the_lettering_is_on_the_side_it_names(self):
		_, r, out = self.shown(stencils=[{"station": [1.0, 7.0], "arc": [-2.0, 2.0], "sides": ["left"], "colour": self.BLACK, "text": ["FIN ASSEMBLY"]}])
		inked = out.max(-1) < paint.linear(self.GREY).min() * 0.6
		self.assertGreater(int(inked[(r > 240) & (r < 300)].sum()), 50)
		self.assertEqual(int(inked[r < 180].sum()), 0)

	def dark(self, out):
		return out.max(-1) < paint.linear(self.GREY).min() * 0.6

	def test_a_ring_and_a_seam_are_lines_where_they_lie(self):
		s, r, out = self.shown(rings=[{"station": 2.0, "width": 0.08}], seams=[{"roll": 90, "station": [4.0, 6.0]}])
		dark = self.dark(out)
		self.assertTrue(dark[np.abs(s - 2.0) < 0.02].all())
		self.assertTrue(dark[(r == 90) & (s > 4.1) & (s < 5.9)].all())
		self.assertFalse(dark[(np.abs(s - 2.0) > 0.06) & ((r != 90) | (s < 3.9) | (s > 6.1))].any())

	def test_a_cover_is_outlined_on_its_side_alone(self):
		s, r, out = self.shown(covers=[{"station": [3.0, 5.0], "arc": [-1.0, 1.0], "sides": ["right"]}])
		dark = self.dark(out)
		self.assertTrue(dark[(np.abs(s - 3.0) < 0.02) & (r > 82) & (r < 98)].all())
		self.assertFalse(dark[(s > 3.1) & (s < 4.9) & (r > 82) & (r < 98)].any())
		self.assertFalse(dark[(r < 70) | (r > 110)].any())

	def test_a_label_fills_its_box_on_its_side_alone(self):
		s, r, out = self.shown(label={"station": [3.0, 5.0], "arc": [-1.0, 1.0], "sides": ["right"], "colour": [230, 230, 230]})
		white = self.near(out, [230, 230, 230])
		self.assertTrue(white[(s > 3.05) & (s < 4.95) & (r > 80) & (r < 100)].all())
		self.assertFalse(white[(s < 2.95) | (s > 5.05) | (r < 77) | (r > 103)].any())
		np.testing.assert_allclose(self.shine[white & (s > 3.05) & (s < 4.95) & (r > 80) & (r < 100)][:, 0], 0.6, atol=1e-6)

	def test_turned_lettering_is_upside_down(self):
		marking = {"station": [0.0, 4.0], "arc": [0.0, 1.0], "text": ["LOT 7"]}
		np.testing.assert_array_equal(paint.rotated(dict(marking, turned=True)), paint.rotated(marking)[::-1, ::-1])
		self.assertGreater(float(np.abs(paint.rotated(dict(marking, turned=True)) - paint.rotated(marking)).max()), 0.5)

	def test_a_screw_is_dark_in_its_washer(self):
		lay = {"finishes": {"paint": [200, 190, 165], "cable": [70, 70, 66]}}
		s, r, where, normal = skin(np.linspace(0, 8, 401), np.linspace(0, 359, 360))
		out, _ = paint.tail(dict(lay, tail={"holes": [{"station": 4.0, "rolls": [90], "radius": 0.15, "washer": 0.3}]}), np.full(s.shape + (3,), 0.5), np.full(s.shape + (2,), 0.5), s, r, np.full(s.shape, R), np.full(s.shape, 0.02))
		away = np.hypot(s - 4.0, np.radians(r - 90) * R)
		np.testing.assert_allclose(out[away < 0.12], np.broadcast_to(paint.linear([70, 70, 66]) * 0.1, (int((away < 0.12).sum()), 3)), atol=1e-6)
		ring = (away > 0.18) & (away < 0.27)
		np.testing.assert_allclose(out[ring], np.broadcast_to(paint.linear([70, 70, 66]), (int(ring.sum()), 3)), atol=1e-6)
		np.testing.assert_allclose(out[away > 0.33], 0.5)

	def test_what_stands_off_the_cone_wears_none(self):
		_, _, out = self.shown(radius=R + 0.5, tape={"station": [3.0, 5.0], "colour": self.SILVER})
		self.assertTrue(self.near(out, self.GREY).all())


class ClothTest(unittest.TestCase):
	SPEC = {"rounds": [30.0], "hem": 1.0, "stitch": 0.25, "shade": 0.2, "thread": 0.4, "uneven": 0.0}

	def shown(self, part="ballute", **changes):
		# a drum of cloth 20 in round its axis, from 20 to 40 in aft
		lay = layout(cloth={**self.SPEC, **changes})
		lay["finishes"]["cloth"], lay["surfaces"]["cloth"] = [236, 233, 224], [0.85, 0]
		s, r, where, normal = skin(np.linspace(20, 40, 401), np.linspace(0, 359.5, 720), 20.0)
		albedo = np.broadcast_to(paint.linear([236, 233, 224]), s.shape + (3,)).copy()
		out = paint.colour(lay, 0.0, albedo, where, normal, np.full(s.shape, paint.PARTS[part]), np.full(s.shape, 0.05), lambda station: np.full(np.shape(station), R))[0]
		return s, r, (out / albedo).mean(-1)

	def test_its_seams_run_down_it_each_eighth_and_round_it_where_named(self):
		s, r, share = self.shown()
		away = np.minimum(np.radians(np.abs((r + 22.5) % 45 - 22.5)) * 20.0, np.abs(s - 30.0))
		np.testing.assert_allclose(share[away < 0.3], 0.8, atol=1e-6)
		np.testing.assert_allclose(share[away > 0.7], 1.0, atol=1e-6)
		self.assertLess(share[np.abs(away - 0.5) < 0.05].max(), 0.65)

	def test_no_other_part_is_sewn(self):
		np.testing.assert_allclose(self.shown(part="fin")[2], 1.0, atol=1e-6)

	def test_the_cloth_between_its_seams_is_a_little_uneven(self):
		s, r, share = self.shown(uneven=0.03)
		plain = share[(np.radians(np.abs((r + 22.5) % 45 - 22.5)) * 20.0 > 0.8) & (np.abs(s - 30.0) > 0.8)]
		self.assertGreater(plain.std(), 0.002)
		self.assertLess(np.abs(plain - 1).max(), 0.031)


class WearTest(unittest.TestCase):
	# the wear's sheets on a cylinder 28 in long, and what they do to its paint
	def lay(self, **wear):
		return layout(profile=[[0.0, R], [28.0, R]], bands=[], wear={"mottle": 0.0, "grain": 0.0, "fade": 0.0, "specks": [0, 0, 0]} | wear)

	def sheets(self, **wear):
		return paint.weathered(self.lay(**wear), lambda station: np.full(np.shape(station), R), 28.0)

	def shown(self, stations, rolls, **changes):
		lay = self.lay(**changes)
		s, r, where, normal = skin(stations, rolls)
		return s, r, painted(lay, s, r, where, normal) / paint.linear(lay["finishes"]["paint"]), paint.height(lay, where, np.ones(s.shape), np.ones(s.shape, bool), 0.0, lambda station: np.full(np.shape(station), R))

	def test_the_specks_thicken_downward_and_thin_behind_the_ring(self):
		# against as many all round, since the same clusters lie in both
		some, even, ringed = (self.sheets(**how)["specks"] > 0.3 for how in ({"specks": [4, 30, 90]}, {"specks": [90, 90, 90]}, {"specks": [90, 90, 90], "ring": [14.0, 15.0]}))
		h, w = some.shape
		share = lambda sheet, middle: np.mean(np.roll(sheet, h // 8 - round(middle / 360 * h), 0)[: h // 4])   # the quarter turn about a roll
		top, side, low = (share(some, middle) / share(even, middle) for middle in (0, 90, 180))
		self.assertGreater(side, 2 * top)
		self.assertGreater(low, 1.5 * side)
		behind, ahead = slice(w * 15 // 28, w), slice(0, w // 2 - 15)
		self.assertLess(np.mean(ringed[:, behind]) / np.mean(even[:, behind]), 0.3)
		self.assertGreater(np.mean(ringed[:, ahead]) / np.mean(even[:, ahead]), 0.8)

	def test_a_rubbed_patch_is_pale_and_level_where_it_lies(self):
		s, r, out, rise = self.shown(np.linspace(8, 22, 141), np.linspace(230, 310, 141), patches=[[15.0, 270.0, 4.0, 4.0]])
		away = np.hypot(s - 15, np.radians(r - 270) * R)
		self.assertGreater(float(np.median(out[away < 1].mean(-1))), 1.08)
		self.assertAlmostEqual(float(np.median(out[away > 4].mean(-1))), 1.0, 2)
		self.assertLess(float(rise[away < 1].std()), 0.4 * float(rise[away > 4].std()))

	def test_the_ring_is_white_between_its_edges(self):
		s, _, out, _ = self.shown(np.linspace(16, 26, 201), np.linspace(0, 350, 36), ring=[20.0, 21.5])
		self.assertGreater(float(out[(s > 20.2) & (s < 21.0)].mean()), 1.25)
		np.testing.assert_allclose(out[(s < 19.8) | (s > 22.4)], 1.0, atol=1e-6)

	def test_a_band_is_rubbed_through_along_its_top(self):
		lay = self.lay(rubbed=0.0) | {"bands": [{"station": [4.0, 10.0]}]}
		s, r, where, normal = skin(np.linspace(4.5, 9.5, 60), np.linspace(-178, 180, 180))
		out = painted(lay, s, r, where, normal)
		yellow = (out[..., 0] + out[..., 1]) / 2 - out[..., 2] > 0.3
		self.assertLess(yellow[np.abs(r) < 8].mean(), 0.75)
		self.assertTrue(yellow[np.abs(r) > 60].all())

	def test_the_stain_and_the_scrapes_darken(self):
		_, _, clean, _ = self.shown(np.linspace(8, 22, 141), np.linspace(60, 120, 121))
		_, _, stained, _ = self.shown(np.linspace(8, 22, 141), np.linspace(60, 120, 121), stain=0.5)
		np.testing.assert_allclose(clean, 1.0, atol=1e-6)
		self.assertLess(float(stained.mean()), 0.9)
		s, r, scraped, rise = self.shown(np.linspace(8, 22, 141), np.linspace(-80, 80, 161), scrapes=[[15.0, 30, 70]])
		on = (np.abs(s - 15) < 0.3) & (r > 42) & (r < 58)
		self.assertLess(float(scraped[on].mean()), 0.7)
		np.testing.assert_allclose(scraped[(np.abs(s - 15) > 1.6) | (r < 10)], 1.0, atol=1e-6)


class LetteringTest(unittest.TestCase):
	KIT, INK = [155, 163, 170], [30, 30, 32]

	def test_lines_cut_from_one_set_of_stencils_are_squeezed_alike(self):
		marking = {"station": [0.0, 2.0], "arc": [0.0, 1.0], "text": ["MMMMMMMMMMMM", "MMM"]}
		wide = lambda ink: np.ptp(np.nonzero((ink > 0.5).any(0))[0])
		free, even = paint.draw(marking), paint.draw(dict(marking, even=True))
		half = free.shape[0] // 2
		self.assertEqual(wide(free[:half]), wide(even[:half]))
		self.assertAlmostEqual(wide(even[half:]) / wide(even[:half]), 0.25, 1)   # three letters of twelve
		self.assertGreater(wide(free[half:]), 1.3 * wide(even[half:]))

	def test_a_code_has_its_two_solid_edges(self):
		code = paint.draw({"station": [0.0, 1.0], "arc": [0.0, 1.0], "code": 12}) > 0.5
		cell = code.shape[0] // 12
		self.assertTrue(code[:, : cell - 1].all() and code[-cell + 1 :].all())
		self.assertTrue(0.3 < code[: -cell, cell:].mean() < 0.7)

	def plate(self, side, **marking):
		# a flat plate standing out at roll 45, its face on `side` (+1 facing the way roll grows)
		turn = math.radians(45)
		outward, turning = np.array([0, -math.sin(turn), math.cos(turn)]), np.array([0, -math.cos(turn), -math.sin(turn)])
		s, reach = np.meshgrid(np.linspace(0, 10, 201), np.linspace(4, 9, 101), indexing="ij")
		inches = np.stack([-s, 0 * s, 0 * s], -1) + reach[..., None] * outward + 0.1 * side * turning
		here = np.ones(s.shape + (3,))
		lay = {"plates": [{"rolls": [45], "station": [2.0, 8.0], "reach": [5.0, 8.0], "colour": self.INK} | marking]}
		return s, reach, paint.plated(lay, here, inches, np.broadcast_to(turning * side, inches.shape), s)[..., 0] < 0.5

	def test_a_plate_is_lettered_on_the_face_it_names_upright(self):
		# an L: its stem at the reading's left, its foot toward the plate's root
		for side in (1, -1):
			s, reach, ink = self.plate(side, text=["L"], sides=[side])
			self.assertTrue(ink.any())
			self.assertTrue(((s > 2) & (s < 8) & (reach > 5) & (reach < 8))[ink].all())
			tall = ink & (reach > 7)
			foot = ink & (reach < 5.7)
			left = s[tall].mean() - s[foot].mean()   # with the tip up, the face toward growing roll has the nose on its right
			self.assertGreater(left * side, 0.2)
			self.assertFalse(self.plate(-side, text=["L"], sides=[side])[2].any())

	def test_a_filled_marking_covers_its_box(self):
		s, reach, ink = self.plate(1, filled=True, sides=[1], station=[3.02, 4.02], reach=[6.02, 7.02])
		box = (s > 3.02) & (s < 4.02) & (reach > 6.02) & (reach < 7.02)
		self.assertTrue(ink[box].all())
		self.assertFalse(ink[~box].any())

	def test_a_group_of_a_kit_wears_its_own_lettering(self):
		lay = layout(bands=[], finishes={"paint": [200, 190, 165], "kit": self.KIT}, surfaces={"paint": [0.8, 0], "kit": [0.6, 0]},
			groups=[{"profile": [[-20.0, 4.0], [-10.0, 4.0]], "stencils": [{"station": [-16.0, -13.0], "arc": [-1.5, 1.5], "sides": ["left"], "colour": self.INK, "text": ["MMMM", "MMMM"]}]}])
		s, r, where, normal = skin(np.linspace(-20, -10, 201), np.linspace(0, 358, 180), 4.0)
		albedo = np.broadcast_to(paint.linear(self.KIT), s.shape + (3,)).copy()
		out = paint.colour(lay, 0.0, albedo, where, normal, np.full(s.shape, paint.PARTS["body"]), np.full(s.shape, 0.02), lambda station: np.full(np.shape(station), R))[0]
		inked = out.max(-1) < 0.5 * paint.linear(self.KIT).min()
		box = (s > -16.01) & (s < -12.99) & (r > 247) & (r < 293)
		self.assertGreater(inked[box].mean(), 0.15)
		self.assertFalse(inked[~box].any())


class HandledTest(unittest.TestCase):
	def test_only_the_flat_paints_show_handling_and_only_darker(self):
		lay = layout(bands=[], handled=1.0, finishes={"paint": [200, 190, 165], "kit": [155, 163, 170], "metal": [140, 128, 108]}, surfaces={"paint": [0.8, 0], "kit": [0.6, 0], "metal": [0.4, 0.6]})
		s, r, where, normal = skin(np.linspace(0, 20, 200), np.linspace(0, 358, 180), 4.0)
		show = lambda name, **changes: paint.colour(lay | changes, 0.0, np.broadcast_to(paint.linear(lay["finishes"][name]), s.shape + (3,)).copy(), where, normal, np.full(s.shape, paint.PARTS["fin"]), np.full(s.shape, 0.02),
			lambda station: np.full(np.shape(station), R))[0] / paint.linear(lay["finishes"][name])
		np.testing.assert_allclose(show("metal"), 1.0, atol=1e-6)
		kit = show("kit")
		self.assertTrue(0.8 < kit.mean() < 0.99)
		self.assertLess(kit.max(), 1.12)
		self.assertGreater(show("kit", handled=0.0).mean(), 0.99)


class ShineTest(unittest.TestCase):
	LAY = {"finishes": {"paint": [200, 190, 165], "metal": [140, 128, 108], "collar": [28, 24, 18], "closure": [28, 24, 18]},
		"surfaces": {"paint": [0.8, 0], "metal": [0.4, 0.6], "collar": [0.6, 0], "closure": [0.6, 0]}}

	def test_each_texel_shines_as_the_finish_of_its_colour(self):
		names = ["metal", "paint", "closure", "metal"]
		albedo = np.array([[paint.linear(self.LAY["finishes"][n]) for n in names]]).astype(np.float32)   # as the bake keeps them
		np.testing.assert_allclose(paint.surfaced(self.LAY, albedo)[0], [self.LAY["surfaces"][n] for n in names])

	def test_a_marking_of_bars_lines_or_six_sides_is_drawn_so(self):
		box = {"station": [0, 2], "arc": [0, 1]}
		bars = paint.draw({**box, "code": 40, "bars": True, "seed": 3})
		self.assertTrue((bars == bars[:1]).all())   # each bar its box's whole height
		self.assertGreater(bars.mean(), 0.3)
		square = paint.draw({**box, "code": 40, "seed": 3})
		self.assertFalse((square == square[:1]).all())
		sign = paint.draw({"station": [0, 2], "arc": [0, 2], "filled": True, "point": 0.5})
		self.assertEqual((sign[60, 2], sign[60, 117], sign[5, 5], sign[115, 5], sign[5, 60], sign[115, 60]), (1, 1, 0, 0, 1, 1))
		self.assertTrue((paint.draw({**box, "filled": True}) == 1).all())
		oval = paint.draw({**box, "oval": True, "stroke": 0.1})
		self.assertGreater(min(oval[1:4, 60].min(), oval[30, 1:5].min()), 0.9)
		self.assertEqual((oval[30, 60], oval[2, 2]), (0, 0))
		line = paint.draw({**box, "strokes": [[[0, 0.5], [1, 0.5]]], "stroke": 0.1})
		self.assertEqual((line[30, 60], line[10, 60], line[50, 60]), (1, 0, 0))

	def test_a_strap_nearly_the_cases_colour_is_no_coating(self):
		# the GBU-54's: bare steel a shade off its thermal coating
		lay = {"finishes": {"paint": [150, 150, 145], "strap": [150, 150, 148], "band": [150, 150, 145], "red": [150, 20, 20]}}
		albedo = np.array([paint.linear(lay["finishes"][n]) for n in ("paint", "strap", "band", "red")]).astype(np.float32)
		self.assertEqual(paint.told(lay, albedo, "paint").tolist(), [True, False, True, False])
		self.assertEqual(paint.told(lay, albedo, "strap").tolist(), [False, True, False, False])
		self.assertFalse(paint.told(lay, paint.linear([190, 190, 190]), "paint"))

	def test_two_finishes_of_one_colour_must_shine_alike(self):
		lay = dict(self.LAY, surfaces=dict(self.LAY["surfaces"], closure=[0.3, 0]))
		with self.assertRaisesRegex(ValueError, "closure"):
			paint.surfaced(lay, np.zeros((1, 1, 3)))

	def test_every_kind_gives_each_finish_a_shine_and_no_two_of_a_colour_differ(self):
		facts = json.loads((HERE / "facts.json").read_text())
		for name in facts["layout"]:
			whole = check.kind(facts["layout"], name)
			own = whole.get("surfaces", {}).get("value", {})
			with self.subTest(kind=name):
				paint.surfaced({"finishes": whole["finishes"]["value"], "surfaces": {**facts["surfaces"]["value"], **own}}, np.zeros((1, 1, 3)))

	def test_no_finish_is_wholly_metallic(self):
		# The engine gives a store nothing to mirror (model.ts SHEEN): metal
		# shows by the part of it that is not metallic, or draws black
		facts = json.loads((HERE / "facts.json").read_text())
		tables = {"every kind": facts["surfaces"], **{name: entry["surfaces"] for name, entry in facts["layout"].items() if "surfaces" in entry}}
		for kind, table in tables.items():
			for finish, (_, metal) in table["value"].items():
				with self.subTest(kind=kind, finish=finish):
					self.assertLessEqual(metal, 0.6)


class BumpsTest(unittest.TestCase):
	def test_only_the_coating_is_bumpy(self):
		s, r, where, normal = skin(np.linspace(0, 1, 40), np.linspace(0, 20, 40))
		coated = np.zeros(s.shape, bool)
		coated[:20] = True
		h = paint.height(layout(), where, np.zeros(s.shape), coated)
		self.assertEqual(float(np.abs(h[20:]).max()), 0.0)
		self.assertGreater(float(h[:20].std()), 0.003)
		self.assertLess(float(h[:20].std()), 0.03)


if __name__ == "__main__":
	unittest.main()
