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
R = 3.5


def skin(stations, rolls, radius=R):
	# texels on a cylinder: (station, roll) grids as Blender places (x forward,
	# y port, z up, metres) about a centre of gravity at station 0
	s, r = np.meshgrid(np.asarray(stations, float), np.asarray(rolls, float), indexing="ij")
	where = np.stack([-s * INCH, -radius * np.sin(np.radians(r)) * INCH, radius * np.cos(np.radians(r)) * INCH], -1)
	normal = np.stack([np.zeros_like(s), -np.sin(np.radians(r)), np.cos(np.radians(r))], -1)
	return s, r, where, normal


class PlacesTest(unittest.TestCase):
	def test_station_roll_and_distance(self):
		s, r, where, _ = skin([10.0], [0.0, 90.0, 180.0, 270.0])
		station, roll, off = paint.places(where, 0.0)
		np.testing.assert_allclose(station, 10.0)
		np.testing.assert_allclose(roll, [[0, 90, 180, 270]], atol=1e-9)
		np.testing.assert_allclose(off, R)


class BandTest(unittest.TestCase):
	def test_a_line_thinner_than_a_texel_covers_its_share(self):
		self.assertAlmostEqual(float(paint.band(np.array(0.0), 0.035, 0.07)), 0.5)
		self.assertAlmostEqual(float(paint.band(np.array(0.0), 0.2, 0.05)), 1.0)
		self.assertEqual(float(paint.band(np.array(1.0), 0.035, 0.07)), 0.0)


class SpreadTest(unittest.TestCase):
	def test_an_island_is_carried_on_round_it_and_never_over_another(self):
		# two islands four texels apart in an atlas of 24: each keeps its own
		# texels, the gap between goes to the nearer, and past `margin` texels
		# nothing is taken
		covered = np.zeros((24, 24), bool)
		covered[8:12, 3:8], covered[8:12, 12:15] = True, True
		source = paint.spread(covered, 5)
		own = np.arange(24 * 24).reshape(24, 24)
		np.testing.assert_array_equal(source[covered], own[covered])
		np.testing.assert_array_equal(source[9, 8:12] % 24, [7, 7, 12, 12])
		np.testing.assert_array_equal(source[9, 15:22] % 24, [14, 14, 14, 14, 14, 23, 23])   # -1 past the margin
		self.assertEqual((source[9, 20], source[2, 5], source[3, 5]), (-1, -1, 8 * 24 + 5))


class OnwardTest(unittest.TestCase):
	def test_a_place_runs_on_past_its_islands_edge(self):
		# an island whose places climb 0.5 a texel along and 0.25 up: the same
		# past its edges, corners included, and nothing beyond the margin
		y, x = np.mgrid[0:24, 0:24]
		skin = np.stack([0.5 * x, 0.25 * y, np.ones((24, 24))], -1)
		covered = np.zeros((24, 24), bool)
		covered[8:14, 6:14] = True
		source = paint.spread(covered, 4)
		out = paint.onward(np.where(covered[..., None], skin, 0), covered, source)
		np.testing.assert_allclose(out[source >= 0], skin[source >= 0])
		self.assertEqual(float(np.abs(out[source < 0]).max()), 0)

	def test_a_joint_at_the_sheets_cut_is_drawn_whole(self):
		# two pieces of the body cut at a joint, whose line is narrower than a
		# texel: read across each piece's last texel and on past the cut, the
		# line covers its own width, wherever the cut falls among the texels
		size, wide = 0.04, 0.035
		for shift in np.arange(0.05, 1, 0.1):
			covered = np.zeros((40, 40), bool)
			covered[10:20, 10:20] = True
			station = (np.arange(40) + 0.5 - 20 + shift) * size   # the cut at 0, the last texel's middle short of it
			where = np.zeros((40, 40, 3))
			where[..., 0] = station
			out = paint.onward(np.where(covered[..., None], where, 0), covered, paint.spread(covered, 8))[15, :, 0]
			line = paint.band(out[16:24], wide, size)
			self.assertAlmostEqual(float(line.sum() * size), wide, places=6)


class EdgedTest(unittest.TestCase):
	LAYOUT = {"profile": [[0, 0], [2, 3], [100, 3]], "dome": 1.5, "radome": {"end": 20},
		"bands": [[1.5, 6, "guidance"], [40.0, 42.0, "yellow"], [42.0, 44.0, "brown"]]}
	LOOKS = {"radome": (1, 1, 1), "guidance": (0, 1, 0), "paint": (0.5, 0.5, 0.5), "yellow": (1, 1, 0), "brown": (0.2, 0.1, 0)}

	def strip(self, start, size, count=60, part="body"):
		# a row of texels along the top of the body, each baked the colour of
		# the finish its middle lies on, before and after its edges are shared
		station = start + (np.arange(count) + 0.5) * size
		where = np.stack([(100 - station) * paint.INCH, np.zeros(count), np.full(count, 3 * paint.INCH)], -1)[None]
		baked = np.array([self.LOOKS["yellow" if 40 <= s <= 42 else "brown" if 42 < s <= 44 else "paint"] for s in station], float)[None]
		return baked, paint.edged(self.LAYOUT, 100, baked, self.LOOKS, where, np.full((1, count), paint.PARTS[part]), size)

	def test_where_the_paint_changes(self):
		# not at the dome's end, whose glass wears no paint, nor inside the
		# radome, which is one paint whatever the bands say of it
		self.assertEqual(paint.changes(self.LAYOUT), [(20, "radome", "paint"), (40.0, "paint", "yellow"), (42.0, "yellow", "brown"), (44.0, "brown", "paint")])
		self.assertEqual(paint.changes({"profile": [[0, 0], [100, 3]]}), [])

	def test_an_edge_lies_at_its_station_wherever_it_falls_among_the_texels(self):
		# the yellow band's length read back off the texels, as the blue it
		# lacks: exact for every place of the grid, where the baked texels
		# alone are up to a texel out
		out, raw = [], []
		for shift in np.arange(0, 0.07, 0.01):
			baked, shared = self.strip(39.0 - shift, 0.07, 42)   # as far as the yellow's end, before the brown
			ahead = lambda row: float(((row[0, :28, 2] - 0) / 0.5).sum() * 0.07) - (1.0 + shift)
			out.append(ahead(shared))
			raw.append(ahead(baked))
		np.testing.assert_allclose(out, 0, atol=1e-6)
		self.assertGreater(np.ptp(raw), 0.05)

	def test_a_band_narrower_than_a_texel_keeps_its_share(self):
		layout = {"profile": [[0, 0], [100, 3]], "bands": [[50.0, 50.04, "brown"]]}
		for shift in np.arange(0, 0.07, 0.01):
			station = 49.8 - shift + (np.arange(6) + 0.5) * 0.07
			where = np.stack([(100 - station) * paint.INCH, np.zeros(6), np.full(6, 3 * paint.INCH)], -1)[None]
			out = paint.edged(layout, 100, np.full((1, 6, 3), 0.5), self.LOOKS, where, np.full((1, 6), paint.PARTS["body"]), 0.07)
			self.assertAlmostEqual(float(((0.5 - out[..., 2]) / 0.5).sum() * 0.07), 0.04)

	def test_only_the_body_is_shared_and_only_where_an_edge_crosses(self):
		baked, shared = self.strip(39.0, 0.07)
		self.assertEqual(int(np.any(baked != shared, -1).sum()), 2)   # one texel at each edge in reach
		baked, shared = self.strip(39.0, 0.07, part="fittings")
		np.testing.assert_array_equal(baked, shared)


class DrawTest(unittest.TestCase):
	def test_lettering_fills_its_box(self):
		ink, fill = paint.draw({"station": [0, 4], "arc": [0, 1], "text": ["AIM"], "stretch": True})
		self.assertEqual(ink.shape, (60, 240))
		self.assertGreater(ink.mean(), 0.1)
		self.assertEqual(fill.max(), 0)
		columns = np.nonzero(ink.max(0) > 0.5)[0]
		self.assertLess(columns[0], 5)
		self.assertGreater(columns[-1], 234)

	def test_lettering_read_upward_runs_round_the_body(self):
		ink, _ = paint.rotated({"station": [0, 0.4], "arc": [0, 2], "text": ["LIFT HERE"], "upward": True})
		self.assertEqual(ink.shape, (120, 24))
		rows = np.nonzero(ink.max(1) > 0.5)[0]
		self.assertGreater(rows[-1] - rows[0], 60)
		# up its middle the letters come one after another, not as one squeezed line
		column = ink[:, 12] > 0.5
		self.assertGreaterEqual(int((np.diff(column.astype(int)) == 1).sum()), 5)

	def test_lettering_read_downward_is_the_same_turned_half_round(self):
		marking = {"station": [0, 0.4], "arc": [0, 2], "text": ["PBX-AF"], "upward": True}
		upward, _ = paint.rotated(marking)
		downward, _ = paint.rotated(dict(marking, downward=True))
		np.testing.assert_array_equal(downward, upward[::-1, ::-1])
		self.assertGreater(np.abs(downward - upward).max(), 0.5)

	def test_inverted_lettering_is_the_same_turned_half_round(self):
		marking = {"station": [0, 4], "arc": [0, 1], "text": ["SAFE"], "stretch": True}
		upright, _ = paint.rotated(marking)
		inverted, _ = paint.rotated(dict(marking, inverted=True))
		np.testing.assert_array_equal(inverted, upright[::-1, ::-1])
		self.assertGreater(np.abs(inverted - upright).max(), 0.5)

	def test_a_label_is_filled_and_bordered(self):
		ink, fill = paint.draw({"station": [0, 2], "arc": [0, 1], "kind": "label", "line": 0.05})
		self.assertEqual(fill.min(), 1.0)
		self.assertEqual(ink[0].min(), 1.0)
		self.assertEqual(ink[30, 60], 0.0)


class StencilTest(unittest.TestCase):
	def draw(self, **more):
		return paint.draw(dict({"station": [0.0, 1.0], "arc": [0.0, 1.0], "text": ["O"], "stretch": True, "height": 1.0}, **more))[0]

	def test_a_bridge_breaks_a_closed_letter_top_and_bottom_and_leaves_its_sides(self):
		whole, broken = self.draw(), self.draw(stencil=0.12)
		n = whole.shape[1] // 2
		self.assertGreater(whole[3, n], 0.9)
		self.assertLess(broken[3, n], 0.1)
		self.assertLess(broken[-4, n], 0.1)
		self.assertGreater(broken[n, 4], 0.9)
		self.assertGreater(broken[n, -5], 0.9)

	def test_a_letter_of_plain_strokes_is_left_whole(self):
		np.testing.assert_array_equal(self.draw(text=["I"]), self.draw(text=["I"], stencil=0.12))


class ScrewTest(unittest.TestCase):
	def test_a_head_shows_its_own_colour_inside_a_dark_rim(self):
		row = {"station": 5.0, "count": 4, "radius": 0.4, "head": [200, 190, 160]}
		station = np.array([5.0, 5.35, 6.0])
		ink, colour, _, _ = paint.markings({"markings": {"screws": [row]}}, station, np.zeros(3), np.full(3, R), np.full(3, 0.02))
		np.testing.assert_allclose(colour[0], paint.linear([200, 190, 160]), rtol=0.1)
		np.testing.assert_allclose(colour[1], paint.linear([30, 30, 32]) * ink[1], rtol=0.01)
		self.assertAlmostEqual(float(ink[1]), 0.6, places=6)
		self.assertEqual(float(ink[2]), 0.0)


class SidesTest(unittest.TestCase):
	def test_each_side_reads_upright_with_the_lugs_up(self):
		marking = {"station": [10, 20], "arc": [-1, 1]}
		station = np.array([12.0])
		left, right = paint.sides(marking, station, np.array([270 + math.degrees(0.5 / R)]), np.array([R]))
		self.assertAlmostEqual(float(left[0][0]), 0.2)      # the left reads aft: its start forward
		self.assertAlmostEqual(float(left[1][0]), 0.25)     # half an inch up: a quarter down from the top
		left, right = paint.sides(marking, station, np.array([90 - math.degrees(0.5 / R)]), np.array([R]))
		self.assertAlmostEqual(float(right[0][0]), 0.8)     # the right reads forward: its start aft
		self.assertAlmostEqual(float(right[1][0]), 0.25)


class MarkingsTest(unittest.TestCase):
	layout = {"markings": {"seams": [40.0], "screws": [{"station": 39.5, "count": 12}],
		"stencils": [{"station": [10, 20], "arc": [-0.5, 0.5], "text": ["AIM-120C-7"], "stretch": True}]}}

	def test_the_stencil_is_on_both_sides_and_nowhere_else(self):
		stations = np.linspace(8, 22, 141)
		for roll, inside in ((270, True), (90, True), (0, False), (180, False)):
			s, r, where, _ = skin(stations, [roll])
			ink, *_ = paint.markings(self.layout, s.ravel(), r.ravel(), np.full(s.size, R), np.full(s.size, 0.05))
			within = (s.ravel() > 10.5) & (s.ravel() < 19.5)
			if inside:
				self.assertGreater(ink[within].max(), 0.8, roll)
			else:
				self.assertEqual(ink[within].max(), 0.0, roll)
			self.assertEqual(ink[(s.ravel() < 9.5) | (s.ravel() > 20.5)].max(), 0.0, roll)

	def test_spaced_letters_stand_apart_each_broken_down_its_own_middle(self):
		# 80 between two 8s: with no spacing the bold ones run together
		def runs(**given):
			ink, _ = paint.draw({"station": [0, 4], "arc": [0, 1], "text": ["888"], "stretch": True, "height": 1.0, "weight": 0.0, **given})
			held = ink.max(0) > 0.5
			edges = np.flatnonzero(np.diff(np.r_[0, held.astype(int), 0]))
			return edges.reshape(-1, 2)
		apart = runs(spacing=0.2)
		self.assertEqual(len(apart), 3)
		self.assertEqual(len(runs(spacing=0.0, weight=0.12)), 1)
		broken = runs(spacing=0.2, stencil=0.08)
		self.assertEqual(len(broken), 6)
		for (start, end), first, second in zip(apart, broken[::2], broken[1::2]):
			self.assertLess(abs((first[1] + second[0]) / 2 - (start + end) / 2), 0.06 * (end - start))

	def test_a_seam_rings_the_body_at_its_station(self):
		s, r, *_ = skin([40.0, 41.0], np.arange(0, 360, 7.0))
		ink, *_ = paint.markings(self.layout, s.ravel(), r.ravel(), np.full(s.size, R), np.full(s.size, 0.035))
		ink = ink.reshape(s.shape)
		self.assertGreater(ink[0].min(), 0.5)
		self.assertEqual(ink[1].max(), 0.0)

	def test_a_row_of_screws_has_its_count(self):
		s, r, *_ = skin([39.5], np.arange(0, 360, 0.5))
		ink, *_ = paint.markings(self.layout, s.ravel(), r.ravel(), np.full(s.size, R), np.full(s.size, 0.03))
		heads = np.diff((ink > 0.3).astype(int), append=int(ink[0] > 0.3))
		self.assertEqual(int((heads == 1).sum()), 12)


class PlatesTest(unittest.TestCase):
	# markings on faces off the skin: a cover plate under the body, and the blade of a fin
	def grid(self, across, up, middle, size=81):
		a, b = np.meshgrid(np.linspace(-2, 2, size), np.linspace(-2, 2, size), indexing="ij")
		return middle + a[..., None] * across + b[..., None] * up

	def drawn(self, marking, inches, normal, part):
		flat = inches.reshape(-1, 3)
		found = list(paint.plates({"markings": {"plates": [marking]}}, 50.0, flat, np.broadcast_to(np.asarray(normal, float), flat.shape), np.full(len(flat), part)))
		ink = np.zeros(len(flat))
		for here, cover, *_ in found:
			ink[here] = np.maximum(ink[here], cover)
		return ink.reshape(inches.shape[:2])

	def test_a_fitting_is_lettered_where_its_box_lies_and_read_from_outside(self):
		# an L under the body at station 40, its top forward: read from below, its stem lies to the reader's left
		marking = {"on": "fittings", "rolls": [180], "station": [39, 41], "across": [-0.5, 0.5], "text": ["L"], "stretch": True, "up": "forward"}
		inches = self.grid(np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([10.0, 0, -3.0]))
		ink = self.drawn(marking, inches, (0, 0, -1), paint.PARTS["fittings"])
		inside = (np.abs(inches[..., 0] - 10) < 1.02) & (np.abs(inches[..., 1]) < 0.52)
		self.assertGreater(ink.max(), 0.8)
		self.assertEqual(ink[~inside].max(), 0)
		# looking up at it with forward at the top, port is on the right: the stem, and the foot aft
		forward = inches[..., 0] > 10.2
		self.assertGreater(ink[forward & (inches[..., 1] < -0.2)].max(), 0.8)
		self.assertEqual(ink[forward & (inches[..., 1] > 0.2)].max(), 0)
		self.assertGreater(ink[(inches[..., 0] < 9.3) & (inches[..., 1] > 0.2)].max(), 0.8)
		# nothing on the face turned the other way, nor on the skin
		self.assertEqual(self.drawn(marking, inches, (0, 0, 1), paint.PARTS["fittings"]).max(), 0)
		self.assertEqual(self.drawn(marking, inches, (0, 0, -1), paint.PARTS["fin"]).max(), 0)

	def test_a_fin_is_lettered_on_both_faces_its_top_at_the_tip(self):
		marking = {"on": "fins", "rolls": [90], "station": [39, 41], "across": [5, 6], "text": ["L"], "stretch": True}
		inches = self.grid(np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([10.0, -5.5, 0]))   # the fin at the right, level
		for side, stem in ((1, 1), (-1, -1)):
			ink = self.drawn(marking, inches, (0, 0, side), paint.PARTS["fin"])
			tip = inches[..., 1] < -5.6
			self.assertGreater(ink[tip].max(), 0.8, side)
			# the stem stands to the left of a reader whose up is the tip: aft on one face, forward on the other
			self.assertGreater(ink[tip & ((inches[..., 0] - 10) * stem > 0.4)].max() + ink[tip & ((inches[..., 0] - 10) * stem < -0.4)].max(), 0.8)
			self.assertEqual(min(ink[tip & (inches[..., 0] > 10.4)].max(), ink[tip & (inches[..., 0] < 9.6)].max()), 0)


class TurnTest(unittest.TestCase):
	def test_a_turned_plate_climbs_from_the_axis_as_it_runs_aft_on_both_faces(self):
		# a bar 4 in by 0.4 about (station 10, 6 in out) of a fin standing up
		station, off = np.meshgrid(np.arange(6.0, 14.0, 0.1), np.arange(3.6, 9.0, 0.1), indexing="ij")
		for face in (1, -1):
			inches = np.stack([-station, np.zeros(station.shape), off], -1)
			normal = np.broadcast_to(np.array([0.0, -face, 0.0]), inches.shape)
			mark = {"on": "fins", "rolls": [0], "station": [8.0, 12.0], "across": [5.8, 6.2], "kind": "disc", "turn": 30, "opacity": 1.0}
			got = list(paint.plates({"markings": {"plates": [mark]}}, 0.0, inches, normal, np.full(station.shape, paint.PARTS["fin"])))
			self.assertEqual(len(got), 1)
			here, ink = got[0][0], got[0][1]
			s, r = station[here][ink > 0.5] - 10, off[here][ink > 0.5] - 6
			self.assertAlmostEqual(math.degrees(math.atan2(2 * (s * r).mean(), (s * s).mean() - (r * r).mean()) / 2), 30, delta=1)


class SmoothTest(unittest.TestCase):
	# lines 0.056 in wide on texels of 0.07 in: along the body's side, and on a slant over a fin's face
	def body(self, smooth, phase):
		s, r, _, _ = skin(np.arange(0, 6, 0.07), 270 + np.degrees(np.arange(-1, 1, 0.07) / R))
		line = {"station": [0, 6], "arc": [phase - 0.028, phase + 0.028], "kind": "label", "line": 0, "sides": ["left"]}
		cover = paint.markings({"markings": {"stencils": [line], "smooth": smooth}}, s, r, np.full(s.shape, R), np.full(s.shape, 0.07))[2]
		return cover.sum(1)[5:-5]

	def fin(self, smooth):
		x, z = np.meshgrid(np.arange(0.5, 5.5, 0.07), np.arange(8, 12, 0.07), indexing="ij")
		inches = np.stack([-x, np.zeros_like(x), z], -1)
		normal = np.zeros(x.shape + (3,))
		normal[..., 1] = -1
		plate = {"on": "fins", "rolls": [0], "station": [0, 6], "across": [9.972, 10.028], "kind": "label", "line": 0, "turn": 20}
		cover = np.zeros(x.shape)
		for here, _, _, fill, _ in paint.plates({"markings": {"plates": [plate], "smooth": smooth}}, 0.0, inches, normal, np.full(x.shape, paint.PARTS["fin"]), np.full(x.shape, 0.07)):
			cover[here] = np.maximum(cover[here], fill)
		return cover

	def test_a_line_finer_than_a_texel_is_unbroken_and_covers_its_share(self):
		cover = self.fin(True).sum(1)[8:-8]
		self.assertGreater(cover.min(), 0.6)
		self.assertAlmostEqual(cover.mean() * 0.07 * math.cos(math.radians(20)), 0.056, delta=0.002)
		self.assertEqual(self.fin(False).sum(1)[8:-8].min(), 0)   # each place read at its middle alone, it breaks

	def test_a_line_on_the_body_keeps_its_share_wherever_it_falls_among_the_texels(self):
		phases = np.arange(0, 0.07, 0.01)
		covers = np.array([self.body(True, phase).mean() for phase in phases])
		self.assertGreater(covers.min(), 0.5)
		self.assertAlmostEqual(covers.mean() * 0.07, 0.056, delta=0.002)
		self.assertEqual(min(self.body(False, phase).max() for phase in phases), 0)

	def test_nothing_is_averaged_unless_asked_for(self):
		image = np.random.default_rng(1).random((9, 12))
		u, v = np.meshgrid((np.arange(12) + 0.5) / 12, (np.arange(9) + 0.5) / 9)
		np.testing.assert_allclose(paint.sample(image, u, v), image)
		np.testing.assert_allclose(paint.sample(np.ones((40, 40)), np.array([0.5, 0.0, -0.03]), np.array([0.5, 0.5, 0.5]), 5 / 60), [1, 0.5, 0.26], atol=0.06)


class EdgesTest(unittest.TestCase):
	outline = [[133.0, 3.5], [133.3, 4.6], [137.7, 9.15], [145.05, 9.15], [144.9, 3.5]]

	def test_the_leading_edge_and_tip_wear_and_the_root_does_not(self):
		d = paint.edges(self.outline, np.array([135.5, 141.0, 139.0, 139.0]), np.array([6.875, 9.15, 6.0, 3.5]))
		self.assertAlmostEqual(float(d[0]), 0.0, 6)   # on the leading edge
		self.assertAlmostEqual(float(d[1]), 0.0, 6)   # on the tip
		self.assertGreater(float(d[2]), 1.0)           # the middle of the fin
		self.assertGreater(float(d[3]), 1.0)           # the root's middle, against the body


class SurfaceTest(unittest.TestCase):
	# The surface map (paint.surface()): occlusion, roughness, metalness
	LAYOUT = {"surface": {"finishes": {"paint": [0.55, 0.0]}, "bare": [0.4, 0.95], "mottle": 0.03},
		"fins": {"outline": [[0.0, 3.5], [6.0, 9.5], [10.0, 9.5], [10.0, 3.5]]}, "wear": {"edge": 0.3, "edges": 1.0}}

	def fin(self):
		# a fin's face, a texel each 0.05 in, and which of them lie by its edges
		station, off = np.meshgrid(np.arange(0.0, 10.0, 0.05), np.arange(3.55, 9.5, 0.05), indexing="ij")
		on = off < 3.5 + np.minimum(station, 6.0)
		where = np.stack([-station * INCH, np.zeros(station.shape), off * INCH], -1)[on][None]
		return where, paint.edges(self.LAYOUT["fins"]["outline"], station, off)[on][None]

	def test_the_occlusion_is_carried_in_its_red_as_it_was_baked(self):
		where, _ = self.fin()
		shade = np.linspace(0, 1, where.shape[1])[None]
		out = paint.surface(self.LAYOUT, 0.0, np.full(shade.shape + (2,), 0.5), shade, where, np.full(shade.shape, paint.PARTS["body"]))
		np.testing.assert_allclose(out[..., 0], shade)

	def test_each_finish_keeps_its_own_roughness_and_metalness(self):
		_, _, where, _ = skin(np.arange(0, 40, 0.2), np.arange(0, 360, 5))
		shape = where.shape[:2]
		finish = np.zeros(shape + (2,))
		finish[:100], finish[100:] = (0.55, 0.0), (0.3, 0.8)
		out = paint.surface(self.LAYOUT, 0.0, finish, np.ones(shape), where, np.full(shape, paint.PARTS["body"]))
		self.assertAlmostEqual(float(out[:100, :, 1].mean()), 0.55, delta=0.01)
		self.assertAlmostEqual(float(out[100:, :, 1].mean()), 0.3, delta=0.01)
		np.testing.assert_allclose(out[:100, :, 2], 0.0)
		np.testing.assert_allclose(out[100:, :, 2], 0.8)

	def test_the_paint_is_unevenly_rough_by_its_mottle(self):
		_, _, where, _ = skin(np.arange(0, 40, 0.2), np.arange(0, 360, 5))
		shape = where.shape[:2]
		spread = lambda amount: float(paint.surface(dict(self.LAYOUT, surface=dict(self.LAYOUT["surface"], mottle=amount)), 0.0, np.full(shape + (2,), 0.5), np.ones(shape), where, np.full(shape, paint.PARTS["body"]))[..., 1].std())
		self.assertAlmostEqual(spread(0.0), 0.0, places=9)
		self.assertAlmostEqual(spread(0.03), 0.03, delta=0.01)

	def test_a_fins_worn_edges_show_the_metal_and_its_middle_and_the_body_do_not(self):
		where, gap = self.fin()
		finish = np.broadcast_to([0.55, 0.0], gap.shape + (2,))
		metal = lambda part: paint.surface(self.LAYOUT, 0.0, finish, np.ones(gap.shape), where, np.full(gap.shape, paint.PARTS[part]))[..., 2]
		on = metal("fin")
		self.assertGreater(float(on[gap < 0.1].mean()), 0.2)
		self.assertAlmostEqual(float(on[gap > 0.4].max()), 0.0)
		self.assertAlmostEqual(float(metal("body").max()), 0.0)


class ColourTest(unittest.TestCase):
	layout = {"markings": {"seams": [40.0]}, "lugs": [30.0], "wings": {"outline": [[60, 3.5], [66, 9.5], [70, 9.5], [70, 3.5]]},
		"wear": {"sections": 0.04, "mottle": 0.03, "grain": 0.012, "seams": 0.08, "smudges": 0.06, "scuffs": 0.06, "edges": 0.5, "edge": 0.3, "fade": 0.2, "bare": [150, 152, 156]}}

	def test_plain_paint_stays_in_good_condition(self):
		s, r, where, normal = skin(np.linspace(0, 100, 200), np.arange(0, 360, 5.0))
		albedo = np.full(s.shape + (3,), 0.15)
		out = paint.colour(self.layout, 0.0, albedo, np.ones(s.shape), where, normal, np.full(s.shape, paint.PARTS["body"]), np.full(s.shape, 0.05))
		change = (out[..., 1] / 0.15 - 1)[np.abs(s - 40) > 0.3]   # off the seam, which is a marking
		self.assertLess(np.percentile(np.abs(change), 95), 0.10)   # the photos' paint: 90% of it within -5..+4.4%
		self.assertLess(np.abs(change).max(), 0.22)   # rare peaks, where a crest of the mottle meets a scuff
		self.assertLess(np.abs(change).mean(), 0.05)
		self.assertGreater(np.abs(change).max(), 0.01)   # worn at all

	def body(self, layout, stations, rolls):
		# the body's paint over a (station, roll) grid, as a share of the plain paint
		s, r, where, normal = skin(stations, rolls)
		out = paint.colour(dict(layout, wear=self.layout["wear"]), 0.0, np.full(s.shape + (3,), 0.15), np.ones(s.shape), where, normal,
			np.full(s.shape, paint.PARTS["body"]), np.full(s.shape, 0.03))
		return out[..., 1] / 0.15

	def test_each_section_has_a_shade_of_its_own(self):
		layout = {"markings": {"seams": [40.0, 80.0]}}
		means = [self.body(layout, np.linspace(a, a + 25, 60), np.arange(0, 360, 4.0)).mean() for a in (8, 48, 88)]
		self.assertGreater(max(means) - min(means), 0.02)
		self.assertLess(max(abs(m - 1) for m in means), 0.05)

	def test_the_paint_is_mottled_and_grained_as_the_photos_measure(self):
		# along the body, the cylinder's own shading aside: spread over half an
		# inch to six inches about 2.5%, and finer than half an inch about 1%
		step = 0.03
		rows = self.body({}, np.arange(10, 130, step), np.arange(5, 360, 37.0)).T
		def running(a, inches):
			k = int(round(inches / step))
			return np.array([np.convolve(r, np.ones(k) / k, mode="valid") for r in a]), k
		wide, k6 = running(rows, 6.0)
		half, k5 = running(rows, 0.5)
		cut = (k6 - k5) // 2
		coarse = half[:, cut : cut + wide.shape[1]] / wide - 1
		fine = rows[:, (k5 - 1) // 2 : (k5 - 1) // 2 + half.shape[1]] / half - 1
		self.assertTrue(0.018 < coarse.std() < 0.032, coarse.std())
		self.assertTrue(0.006 < fine.std() < 0.016, fine.std())

	def test_hands_leave_smudges_round_the_lifting_points(self):
		# the smudges alone: the same texels painted with them and without,
		# within two inches of the lifting point (clear of its lettering) and
		# ten inches on
		layout = {"markings": {"stencils": [{"station": [50, 52], "arc": [-0.2, 0.2], "text": ["LIFT HERE"], "stretch": True}]}}
		ring = np.arange(270 - 25, 270 + 25, 1.0)
		def smudged(stations):
			s, r, where, normal = skin(stations, ring)
			out = [paint.colour(dict(layout, wear=dict(self.layout["wear"], smudges=smudges)), 0.0, np.full(s.shape + (3,), 0.15), np.ones(s.shape), where, normal,
				np.full(s.shape, paint.PARTS["body"]), np.full(s.shape, 0.03))[..., 1] for smudges in (0.06, 0.0)]
			return out[0] / out[1] - 1
		near = smudged(np.concatenate([np.linspace(49, 49.8, 20), np.linspace(52.2, 53, 20)]))
		far = smudged(np.concatenate([np.linspace(59, 59.8, 20), np.linspace(62.2, 63, 20)]))
		self.assertLess(near.mean(), -0.008)
		self.assertGreater(near.min(), -0.07)   # faint
		self.assertEqual(np.abs(far).max(), 0.0)

	def test_grime_gathers_by_the_joints(self):
		s, r, where, normal = skin(np.concatenate([np.linspace(40.1, 40.6, 30), np.linspace(45, 55, 30)]), np.arange(0, 360, 3.0))
		out = paint.colour({"markings": {"seams": [40.0]}, "wear": self.layout["wear"]}, 0.0, np.full(s.shape + (3,), 0.15), np.ones(s.shape), where, normal,
			np.full(s.shape, paint.PARTS["body"]), np.full(s.shape, 0.05))[..., 1]
		self.assertLess(out[:30].mean(), out[30:].mean() * 0.98)

	def test_the_wings_wear_lighter_at_their_edges_only(self):
		# the wear is patchy: along the leading edge some of it is worn, an
		# inch and more inside every edge none of it
		def wing(station, span):
			# the wear alone: the same texels painted with the edges' wear and without
			roll = np.full(station.shape, 45.0)
			where = np.stack([-station * INCH, -span * np.sin(np.radians(roll)) * INCH, span * np.cos(np.radians(roll)) * INCH], -1)
			n = station.shape
			out = [paint.colour(dict(self.layout, wear=dict(self.layout["wear"], edges=edges)), 0.0, np.full(n + (3,), 0.15), np.ones(n), where,
				np.tile([0.0, 0.7071, 0.7071], n + (1,)), np.full(n, paint.PARTS["fin"]), np.full(n, 0.05))[:, 1] for edges in (0.5, 0.0)]
			return out[0] - out[1]
		t = np.linspace(0.05, 0.95, 400)
		edge = wing(60 + 6 * t, 3.5 + 6 * t)
		self.assertGreater(edge.max(), 0.02)
		self.assertGreater((edge > 0).mean(), 0.05)
		inner = wing(np.repeat(np.linspace(66.5, 68.5, 20), 20), np.tile(np.linspace(4.5, 8.5, 20), 20))
		self.assertLessEqual(inner.max(), 0.0)

if __name__ == "__main__":
	unittest.main()
