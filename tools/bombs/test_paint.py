# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_paint.py
import math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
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
		"stencils": [], "wear": {"mottle": 0.0, "grain": 0.0, "fade": 0.0}, "bumps": {"size": 0.12, "depth": 0.015}}
	out.update(changes)
	return out


def painted(lay, s, r, where, normal, part=None):
	# the atlas's colour over the texels, the plain paint under every one, unshaded
	paint_colour = paint.linear(lay["finishes"]["paint"])
	albedo = np.broadcast_to(paint_colour, s.shape + (3,)).copy()
	shade = np.ones(s.shape)
	part = np.full(s.shape, paint.PARTS["body"]) if part is None else part
	return paint.colour(lay, 0.0, albedo, shade, where, normal, part, np.full(s.shape, 0.02), lambda station: np.full(np.shape(station), R))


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
		args = (np.ones(shape), where, normal, np.full(shape, paint.PARTS["body"]), np.full(shape, 0.02), lambda station: np.full(np.shape(station), R))
		out = paint.colour(self.lay(), 0.0, albedo, *args)[0]
		np.testing.assert_allclose(out[[0, 3]], np.broadcast_to(metal, (2, 3)), atol=1e-6)
		np.testing.assert_allclose(out[[1, 2]], np.broadcast_to(cream, (2, 3)), atol=1e-6)
		# a face looking another way there, the boss's side, stays plain
		side = np.broadcast_to([0.0, 0.0, 1.0], where.shape)
		np.testing.assert_allclose(paint.colour(self.lay(), 0.0, albedo, args[0], where, side, *args[3:])[0], np.broadcast_to(cream, (4, 3)), atol=1e-6)

	def test_the_domes_tip_wears_its_disc_and_button(self):
		cream = paint.linear(self.CREAM)
		offs = np.array([0.0, 0.4, 0.65, 0.9])
		where = np.stack([np.full(4, 4.9 * INCH), np.zeros(4), offs * INCH], -1)[None]
		normal = np.broadcast_to([1.0, 0.0, 0.0], where.shape)
		albedo = np.broadcast_to(cream, where.shape).copy()
		shape = where.shape[:-1]
		out = paint.colour(self.lay(), 0.0, albedo, np.ones(shape), where, normal, np.full(shape, paint.PARTS["body"]), np.full(shape, 0.02), lambda station: np.full(np.shape(station), R))[0]
		np.testing.assert_allclose(out[1], cream, atol=1e-6)   # the disc's face
		np.testing.assert_allclose(out[3], cream, atol=1e-6)   # the dome beyond it
		np.testing.assert_allclose(out[2], cream * 0.7, atol=1e-6)   # the line round it
		np.testing.assert_allclose(out[0], cream * 0.85, atol=1e-6)   # the button
		# the same places on the skirt, behind the dome's spring, stay plain
		where[..., 0] = 2.0 * INCH
		out = paint.colour(self.lay(), 0.0, albedo, np.ones(shape), where, normal, np.full(shape, paint.PARTS["body"]), np.full(shape, 0.02), lambda station: np.full(np.shape(station), R))[0]
		np.testing.assert_allclose(out, np.broadcast_to(cream, out.shape), atol=1e-6)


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
