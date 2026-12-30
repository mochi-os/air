# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests the atlases the F/A-18C's build keeps between runs (build.py --cache,
# ../cache.py). KeyTest builds drafts that only write the keys the jet's and
# the stores' bakes would be kept under (--keys), and holds each key to what
# it comes from: the paint's colours count in neither, a stencil and the nose
# in the jet's alone, the tanks in the stores' alone, a part of the airframe
# within the stores' reach in both, and so do the code that bakes each and
# the constants it bakes by. CacheTest builds the jet painted, four times: a
# build whose inputs are unchanged takes both atlases' UVs and bakes from the
# cache and makes the same model, byte for byte; a change to the paint alone
# bakes nothing again, one to the tanks the stores alone. Also that the model
# rests as built: the wing's flex morph weighted 0. About 20 minutes. And
# that a gear joint's keys read within their tolerance of its motion
# (ThinnedTest, without Blender: python3 -I test_build.py ThinnedTest), that
# the speedbrake's turn is solved about the right point (PivotTest), the
# occlusion's noise smoothed within each island (ShadeTest, likewise), each
# texel's size on the jet, the bake's margin's included (TexelTest, likewise),
# each door's seam shaded on every edge texel (CoveringTest, likewise), the
# V's walls behind the speedbrake (WalledTest, likewise), each face a cut
# leaves with a straight corner split from it (StraightTest, a small Blender
# run), the stores', the pilot's and the simple cockpit's paint on a few boxes,
# with no JPEG left behind (PaintedTest, likewise), and the simple cockpit
# held inside the skin (HeldTest, likewise), and what the gun's muzzle fairing
# is laid out and coloured by (MuzzleTest, without Blender).
#
# usage: systemd-run --user --scope --slice=probe.slice -p MemoryMax=6G -p MemorySwapMax=0 python3 -I test_build.py
import ast, json, math, os, re, signal, struct, subprocess, sys, tempfile, unittest, unittest.mock
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
sys.path.insert(0, str(HERE))
import burner  # noqa: E402
import finish  # noqa: E402


def gltf(glb):
	# The JSON chunk of a glTF binary
	length = struct.unpack("<I", glb[12:16])[0]
	return json.loads(glb[20 : 20 + length])


def changed(change):
	# A copy of the facts, changed in place by `change`
	facts = json.loads(json.dumps(FACTS))
	change(facts["layout"])
	return facts


class FairedTest(unittest.TestCase):
	# Knots moved within their slack to bend least (build.py faired()),
	# without Blender: python3 -I test_build.py FairedTest
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "faired"]
		import numpy
		space = {"np": numpy, "math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.faired = staticmethod(space["faired"])

	@staticmethod
	def bending(knots):
		# the sum of the squares of the slope's change at each inner knot
		import numpy
		x, y = numpy.array(knots, float).T
		s = numpy.diff(y) / numpy.diff(x)
		return float((numpy.diff(s) ** 2).sum())

	def test_a_zigzag_within_its_slack_comes_out_straight(self):
		# a straight line with every other knot 0.3 in off: with 0.4 in of
		# slack, the line again, each knot within its slack
		import numpy
		knots = [(float(x), 70.0 + 0.1 * x + (0.3 if k % 2 else -0.3) * (0 < k < 6)) for k, x in enumerate(range(0, 70, 10))]
		out = self.faired(knots, [0.0] + [0.4] * 5 + [0.0])
		numpy.testing.assert_allclose([y for _, y in out], [70.0 + 0.1 * x for x, _ in knots], atol=1e-3)
		self.assertTrue(all(abs(a[1] - b[1]) <= 0.4 + 1e-9 for a, b in zip(knots, out)))

	def test_held_knots_stay_and_a_step_past_the_slack_is_kept(self):
		# the ends held; a 2 in step with 0.3 in of slack eases but stays a
		# step, each knot no more than its slack off, and bends less than before
		knots = [(0.0, 0.0), (10.0, 0.0), (20.0, 0.0), (30.0, 2.0), (40.0, 2.0), (50.0, 2.0)]
		out = self.faired(knots, [0.0, 0.3, 0.3, 0.3, 0.3, 0.0])
		self.assertEqual((out[0], out[-1]), ((0.0, 0.0), (50.0, 2.0)))
		self.assertTrue(all(abs(a[1] - b[1]) <= 0.3 + 1e-9 for a, b in zip(knots, out)))
		self.assertGreater(out[3][1] - out[2][1], 1.3)
		self.assertLess(self.bending(out), self.bending(knots))

	def test_no_slack_leaves_the_knots_as_given(self):
		knots = [(0.0, 1.0), (5.0, 3.0), (12.0, 2.0)]
		self.assertEqual(self.faired(knots, [0.0, 0.0, 0.0]), knots)


class PressedTest(unittest.TestCase):
	# A BRU-32's sway brace pad slid down its screw onto a round store (build.py
	# pressed()): it meets the store's skin and goes no further, without
	# Blender: python3 -I test_build.py PressedTest
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "pressed"]
		space = {"math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.pressed = staticmethod(space["pressed"])

	def test_a_level_pad_meets_the_skin_at_its_inner_corner(self):
		# the store's skin is highest under the pad's corner nearest its axis
		r, top = 5.5, 8.33
		slide = self.pressed([(1.7, 7.0), (3.51, 7.0)], r, top)
		self.assertAlmostEqual(slide, top + r - math.sqrt(r * r - 1.7 * 1.7) - 7.0, places=9)

	def test_a_slanted_pad_touches_without_entering(self):
		# every point of the pad's edge, slid, is on or above the skin, and one
		# is on it
		r, top, edge = 5.5, 8.33, [(1.7, 7.08), (3.51, 7.51)]
		slide = self.pressed(edge, r, top)
		gaps = []
		for k in range(201):
			x = 1.7 + (3.51 - 1.7) * k / 200
			d = 7.08 + (7.51 - 7.08) * k / 200 + slide
			gaps.append(top + r - math.sqrt(r * r - x * x) - d)
		self.assertGreaterEqual(min(gaps), -1e-9)
		self.assertAlmostEqual(min(gaps), 0.0, places=6)

	def test_a_wider_store_closes_the_pad_less(self):
		edge = [(1.7, 7.08), (3.51, 7.51)]
		slides = [self.pressed(edge, d / 2, 8.33) for d in range(9, 31)]
		self.assertTrue(all(b <= a for a, b in zip(slides, slides[1:])))
		self.assertGreater(slides[0], slides[-1])

	def test_a_pad_beyond_the_store_or_already_on_it_stays(self):
		self.assertEqual(self.pressed([(6.0, 7.0), (7.0, 7.0)], 5.5, 8.33), 0.0)
		self.assertEqual(self.pressed([(1.0, 9.0), (2.0, 9.0)], 5.5, 8.33), 0.0)


class ThinnedTest(unittest.TestCase):
	# A gear joint's keys (build.py thinned(), sequenced()): read piecewise
	# linearly, every point of the motion they stand for within the
	# tolerance, the ends kept, and no more kept than the motion's bends need
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("thinned", "interp")]
		space = {}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.thinned, cls.interp = staticmethod(space["thinned"]), staticmethod(space["interp"])

	def test_a_straight_stretch_keeps_its_ends_alone(self):
		line = [(k / 100, 0.3 + 2 * k / 100) for k in range(101)]
		self.assertEqual(self.thinned(line, 1e-6), [line[0], line[-1]])

	def test_a_brace_breaking_from_straight_reads_within_the_tolerance(self):
		# a turn growing as the root of the travel from straight, as a side
		# brace's halves do just after the gear starts up
		curve = [(k / 480, math.sqrt(1 - k / 480)) for k in range(481)]
		kept = self.thinned(curve, 0.0005)
		self.assertEqual((kept[0], kept[-1]), (curve[0], curve[-1]))
		self.assertLessEqual(max(abs(self.interp(kept, x) - y) for x, y in curve), 0.0005)
		self.assertLess(len(kept), len(curve) / 4)
		# denser where it turns fastest: more keys in the last tenth than the first
		self.assertGreater(sum(x > 0.9 for x, _ in kept), sum(x < 0.1 for x, _ in kept))


class RowsBetweenTest(unittest.TestCase):
	# A casting's rows between its knots (build.py rows_between()): one at
	# every knot, so a neck between two even steps is built as deep as told
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("smooth", "rows_between")]
		space = {"math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.rows, cls.smooth = staticmethod(space["rows_between"]), staticmethod(space["smooth"])

	def test_a_neck_between_the_steps_is_kept(self):
		knots = [(0.0, 4.0, 1.0), (3.7, 2.0, 1.5), (4.4, 3.5, 2.0), (12.0, 3.0, 1.0)]
		rows = self.rows(knots, 7)   # even steps of 2 in
		for knot in knots:
			self.assertIn(list(knot), [[round(v, 9) for v in r] for r in rows])
		self.assertEqual([r[0] for r in rows], sorted(r[0] for r in rows))

	def test_the_steps_between_are_eased_and_none_crowds_a_knot(self):
		knots = [(0.0, 4.0), (3.7, 2.0), (12.0, 3.0)]
		rows = self.rows(knots, 7)
		self.assertEqual([round(r[0], 6) for r in rows], [0.0, 2.0, 3.7, 6.0, 8.0, 10.0, 12.0])
		for x, y in rows:
			self.assertAlmostEqual(y, self.smooth(knots, x))


class RootLiftTest(unittest.TestCase):
	# The inner wing's upper skin over its airfoil near the root (build.py
	# root_lift(), layout.wing root): through each line's lift at its chord
	# fraction, none at the leading and trailing edges, none outside the
	# root's reach, with no overshoot across the chord and no step along the
	# span where a line's points end
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("root_lift", "smooth", "between")]
		cls.space = {"math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)
		cls.lines = {"from": 40.0, "to": 132.0, "lines": [
			([(42.0, 0.2), (54.0, 0.18)], [(40.0, 5.5), (42.0, 7.0), (48.0, 5.4), (54.0, 3.2), (60.0, 1.9), (128.0, 0.2), (132.0, 0.0)]),
			([(46.0, 0.57), (128.0, 0.56)], [(46.0, 5.3), (54.0, 3.1), (60.0, 1.9), (128.0, 0.17), (132.0, 0.0)]),
			([(54.0, 0.71), (94.0, 0.70)], [(54.0, 1.45), (94.0, 0.5), (132.0, 0.0)])]}

	def lift(self, u, x):
		return self.space["root_lift"](self.lines, u, x)

	def test_it_runs_through_each_line_at_its_chord_fraction(self):
		self.assertAlmostEqual(self.lift(48.0, self.space["between"]([(42.0, 0.2), (54.0, 0.18)], 48.0)), 5.4, places=6)
		self.assertAlmostEqual(self.lift(54.0, self.space["between"]([(46.0, 0.57), (128.0, 0.56)], 54.0)), 3.1, places=6)
		self.assertAlmostEqual(self.lift(94.0, 0.70), 0.5, places=6)

	def test_none_at_the_edges_or_outside_the_root(self):
		for u in (40.0, 60.0, 100.0):
			self.assertEqual(self.lift(u, 0.0), 0.0)
			self.assertEqual(self.lift(u, 1.0), 0.0)
		self.assertEqual(self.lift(39.9, 0.4), 0.0)
		self.assertEqual(self.lift(132.0, 0.4), 0.0)

	def test_no_overshoot_across_the_chord(self):
		for u in (42.0, 50.0, 70.0, 120.0):
			highest = max(self.space["smooth"](lifts, u) for _, lifts in self.lines["lines"])
			self.assertLessEqual(max(self.lift(u, x / 200) for x in range(201)), highest + 1e-9)
			self.assertGreaterEqual(min(self.lift(u, x / 200) for x in range(201)), 0.0)

	def test_no_step_along_the_span(self):
		for x in (0.1, 0.25, 0.5, 0.7, 0.85):
			heights = [self.lift(40.0 + k * 0.1, x) for k in range(920)]
			self.assertLess(max(abs(b - a) for a, b in zip(heights, heights[1:])), 0.1, x)


class RootedTest(unittest.TestCase):
	# The root's lines read off the photos' points (build.py rooted()): each
	# point keyed on the span station whose upper skin, lifted along the
	# surface's up to the point's height, stands at its buttline. On a wing
	# with anhedral the up tilts outboard, so a point lifted 9 in stands about
	# a quarter inch outboard of its station
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("rooted", "smooth", "between")]
		cls.space = {"math": math, "INCH": 0.0254, "ORIGIN": {"station": 456, "waterline": 105}}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	class Point:
		def __init__(self, x, y, z):
			self.x, self.y, self.z = x, y, z

		def __add__(self, o):
			return RootedTest.Point(self.x + o.x, self.y + o.y, self.z + o.z)

		def __mul__(self, k):
			return RootedTest.Point(self.x * k, self.y * k, self.z * k)

	class Wing:
		# a right wing, chord falling outboard, swept, its section 6% thick,
		# its span falling 1 in 20
		def __init__(self):
			norm = math.hypot(0.05, 1.0)
			self.up = RootedTest.Point(0.0, -0.05 / norm, 1.0 / norm)

		def station(self, u):
			inch = 0.0254
			return RootedTest.Point(-u * 0.6 * inch, -u * inch, -0.05 * u * inch), 150.0 - 0.3 * u, 0.06

		def point(self, u, x, side=0.0):
			leading, chord, thickness = self.station(u)
			height = 0.06 * chord * math.sin(math.pi * x) * side
			return leading + RootedTest.Point(-x * chord * 0.0254, 0.0, 0.0) + self.up * (height * 0.0254)

	def placed(self, wing, u, x, lift):
		# the photo's point of a known station, chord fraction and lift
		p = wing.point(u, x, 1) + wing.up * (lift * 0.0254)
		return [456 - p.x / 0.0254, 105 + p.z / 0.0254, -p.y / 0.0254]

	def test_each_point_keys_on_the_station_its_lifted_skin_stands_at(self):
		wing = self.Wing()
		truth = {
			"front": [(42.0, 0.2, 7.0), (46.0, 0.19, 5.5), (52.0, 0.18, 3.5)],
			"spar": [(46.0, 0.57, 5.3), (51.0, 0.57, 3.4), (60.0, 0.565, 1.9), (90.0, 0.56, 0.8)],
			"hinge": [(54.5, 0.71, 1.45), (70.0, 0.705, 1.0), (94.0, 0.70, 0.5)],
		}
		aft = [(54.0, 0.25, 3.0), (56.0, 0.25, 2.6)]
		root = {key: [self.placed(wing, *k) for k in v] for key, v in truth.items()}
		root.update({"end": 132.0, "inboard": {"buttline": 40.0, "front": 5.5, "spar": 6.0}})
		self.space["LAYOUT"] = {"wing": {"root": root}, "lex": {"aft": {"points": [self.placed(wing, *k) for k in aft]}}}
		lines = self.space["rooted"](wing)["lines"]
		for (chords, lifts), key in zip(lines, ("front", "spar", "hinge")):
			for u, x, lift in truth[key]:
				# the photo's point stands outboard of its station
				self.assertGreater(abs(self.placed(wing, u, x, lift)[2] - u), 0.15)
				found = min(chords, key=lambda k: abs(k[0] - u))
				self.assertAlmostEqual(found[0], u, places=3, msg=(key, u))
				self.assertAlmostEqual(found[1], x, places=4, msg=(key, u))
				self.assertAlmostEqual(dict(lifts)[found[0]], lift, places=3, msg=(key, u))


class QuarterTest(unittest.TestCase):
	# The nacelles' upper outboard quarter's exponent along the stations
	# (build.py quarter()): the section's own before the fade, the shoulder's
	# full exponent between the fade and the fade-out, eased back to the
	# section's own through `out`, and without `out` only the end circle's
	# rounding takes it back
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("quarter", "ease")]
		cls.space = {"rounding": lambda station: 0.0}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	def exponent(self, shoulder, station, power=2.3):
		self.space["QUARTER"] = shoulder
		return self.space["quarter"](station, power)

	def test_the_shoulder_fades_in_holds_and_fades_out(self):
		shoulder = {"exponent": 7.0, "fade": [605, 635], "out": [660, 685]}
		self.assertAlmostEqual(self.exponent(shoulder, 600), 2.3)
		self.assertAlmostEqual(self.exponent(shoulder, 620), 2.3 + 4.7 / 2)
		self.assertAlmostEqual(self.exponent(shoulder, 650), 7.0)
		self.assertAlmostEqual(self.exponent(shoulder, 672.5), 2.3 + 4.7 / 2)
		self.assertAlmostEqual(self.exponent(shoulder, 690), 2.3)

	def test_without_a_fade_out_the_shoulder_holds_to_the_end(self):
		self.assertAlmostEqual(self.exponent({"exponent": 7.0, "fade": [605, 635]}, 690), 7.0)


class CorneredTest(unittest.TestCase):
	# The canopy pane's lower forward corner (build.py cornered()): a quarter
	# circle from the bow frame's aft edge at the sill
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "cornered"]
		cls.space = {"math": math, "BOW_FRAME": 1.5, "LAYOUT": {"canopy": {"band": {"corner": 2.0}, "sill": [[240.0, 137, 15]]}}}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	def test_the_corner_is_a_quarter_circle_onto_the_line(self):
		cornered = self.space["cornered"]
		self.assertAlmostEqual(cornered(241.5), 2.0)   # straight up the frame's edge
		self.assertAlmostEqual(cornered(241.0), 2.0)   # and over it
		self.assertAlmostEqual(cornered(242.5), 2 - math.sqrt(3))
		self.assertAlmostEqual(cornered(243.5), 0.0)
		self.assertAlmostEqual(cornered(300.0), 0.0)


class OutlineTest(unittest.TestCase):
	# The lenses' outlines (build.py taper(), pill() and disc()), each a share
	# of the lens's width at a share of its length from its first end: the
	# LEX's square across its forward end, the corners eased, and narrowing to its aft share 85%
	# of the way aft before a rounded end, the strobes' full but for rounded
	# ends, the tail light's a circle; none narrower than a tenth, so no ring
	# of the plate collapses to a point
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("taper", "pill", "disc")]
		cls.space = {"math": math}
		found += [n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PILL"]
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	def test_the_lex_lens_is_square_forward_its_corners_eased_and_narrows_to_its_aft_share_before_its_rounded_end(self):
		taper = self.space["taper"]
		# cut across at most of its width, and the whole of it a 25th back
		self.assertAlmostEqual(taper(0.0, 0.55), 0.86)
		self.assertAlmostEqual(taper(0.04, 0.55), 1 - 0.45 * 0.04 / 0.85)
		self.assertAlmostEqual(taper(0.85, 0.55), 0.55)
		self.assertAlmostEqual(taper(0.425, 0.55), 0.775)
		self.assertTrue(0.1 < taper(0.95, 0.55) < 0.55)
		self.assertEqual(taper(1.0, 0.55), 0.1)
		shares = [taper(s / 100, 0.55) for s in range(101)]
		self.assertEqual(shares[:5], sorted(shares[:5]))
		self.assertEqual(shares[4:], sorted(shares[4:], reverse=True))

	def test_the_strobe_is_a_pill_and_the_tail_light_a_circle(self):
		pill, disc = self.space["pill"], self.space["disc"]
		self.assertEqual(pill(0.5), 1.0)
		# whole between its rounded ends, half its width a twentieth of the way
		# into one and nine tenths of it half way
		self.assertEqual(pill(self.space["PILL"]), 1.0)
		self.assertTrue(0.4 < pill(0.05 * self.space["PILL"]) < 0.6)
		self.assertTrue(0.85 < pill(0.5 * self.space["PILL"]) < 0.95)
		self.assertAlmostEqual(pill(0.1), pill(0.9))
		self.assertEqual(pill(0.0), 0.1)
		self.assertEqual(disc(0.5), 1.0)
		self.assertAlmostEqual(disc(0.25), math.sqrt(0.75))
		self.assertEqual(disc(1.0), 0.1)


class PanelTest(unittest.TestCase):
	# The pieces a surface's fixed part is built in, cut where its flaps'
	# ranges end (build.py Surface.panel(), without Blender)
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		surface = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Surface")
		cls.space = {"SEAM": 0.1, "merge": lambda pieces: pieces}
		exec(compile(ast.Module(body=[n for n in surface.body if getattr(n, "name", None) == "panel"], type_ignores=[]), "build.py", "exec"), cls.space)

	def pieces(self, spans, cuts):
		# each piece as its span and chord ranges
		class Recorded:
			piece = lambda self, spans, chord, steps: (spans, chord)
		return self.space["panel"](Recorded(), spans, cuts)

	def test_a_range_ending_a_hair_short_of_the_tip_runs_to_it(self):
		# the span's figure and the flaps': no slice 0.002 in thick at the full chord
		cuts = [((162.5, 224.5), 0.2, "front"), ((154.8, 224.5), 0.3, "back")]
		self.assertEqual(self.pieces((162.5, 224.502), cuts), [((162.5, 224.502), (0.2, 0.7))])
		cuts = [((10.002, 90), 0.2, "front")]
		self.assertEqual(self.pieces((10, 90), cuts), [((10, 90), (0.2, 1.0))])

	def test_a_range_within_the_part_cuts_it_where_it_ends(self):
		self.assertEqual(self.pieces((0, 100), [((20, 60), 0.3, "back")]), [((0, 20), (0.0, 1.0)), ((20, 60), (0.0, 0.7)), ((60, 100), (0.0, 1.0))])


class PivotTest(unittest.TestCase):
	# The point a turn aft toward up takes one point to another about (build.py
	# pivot(), the speedbrake's turn solved from its photographed corner)
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "pivot"]
		space = {"math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.pivot = staticmethod(space["pivot"])

	def test_the_turn_about_it_lands_on_the_point(self):
		for a, centre, angle in (((2.0, -0.2), (0.4, 0.1), math.radians(60)), ((1.5, 0.3), (-0.2, -0.5), math.radians(25))):
			v = (a[0] - centre[0], a[1] - centre[1])
			# aft (-x) toward up (+z): x' = x cos + z sin, z' = -x sin + z cos
			b = (centre[0] + v[0] * math.cos(angle) + v[1] * math.sin(angle), centre[1] - v[0] * math.sin(angle) + v[1] * math.cos(angle))
			found = self.pivot(a, b, angle)
			self.assertAlmostEqual(found[0], centre[0], places=9)
			self.assertAlmostEqual(found[1], centre[1], places=9)

	def test_the_sense_of_the_turn_picks_the_side(self):
		# the same two points turned the other way about a centre across the
		# chord: the turn aft toward up never finds that centre
		a, centre, angle = (2.0, 0.0), (1.0, 1.0), math.radians(40)
		v = (a[0] - centre[0], a[1] - centre[1])
		b = (centre[0] + v[0] * math.cos(-angle) + v[1] * math.sin(-angle), centre[1] - v[0] * math.sin(-angle) + v[1] * math.cos(-angle))
		found = self.pivot(a, b, angle)
		self.assertGreater(math.hypot(found[0] - centre[0], found[1] - centre[1]), 0.5)


class DuctTest(unittest.TestCase):
	# The inlets' ducts (build.py duct_ring(), faced(), bay_roof(), without
	# Blender): each duct raked as the lip at its mouth and square from its
	# first fitted section, running to the engine face's circle on the
	# engine's axis at X/D 6.5; the paint picks out the fan in its casing and
	# its hub alone, never the walls; and the main bay's roof stands under the
	# duct
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		wanted = ("value", "mouth", "mouth_ring", "engine_buttline", "smooth", "ease", "duct_run", "duct_start", "duct_ring", "duct_stations",
			"engine_face", "faced", "bay_roof", "enclosing", "softened", "first_exit", "ducted")
		constants = ("MOUTH_SIDES", "MOUTH_LIP", "MOUTH_END", "PLATE", "DUCT_NEAR", "DUCT_STEP", "HUB", "ORIGIN", "INCH")
		found = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in wanted)
			or (isinstance(n, ast.Assign) and any(getattr(t, "id", None) in constants for t in n.targets))]
		space = {"np": __import__("numpy"), "math": math, "FACTS": FACTS, "LAYOUT": FACTS["layout"], "finish": finish, "BAKED": 64}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		space["MOUTH"] = space["mouth"]()
		cls.space = space
		cls.np = space["np"]
		inlet = FACTS["layout"]["inlet"]
		cls.face = inlet["lip"]["top"][0] + inlet["duct"]["face"] * FACTS["engine"]["inlet"]["value"]

	def test_the_walls_the_light_hardly_reaches_are_picked_by_the_way_they_face(self):
		# ducted(): a face each side of each duct's wall, one on a fan and one
		# on the fuselage inside a duct, each on a patch of its own; one inside
		# the lip but ahead of its aftmost corner stays the skin's
		np, s, inch = self.np, self.space, 0.0254
		faces, wanted = [], []
		def face(name, station, side, angle, out, picked):
			run = np.array(s["duct_run"]())
			bl, wl, r = (np.interp(station, run[:, 0], run[:, k]) for k in (1, 2, 4))
			turn = np.array([math.cos(angle), math.sin(angle)])
			at = np.array([456 - station, side * (bl + r * turn[0]), wl - 105 + r * turn[1]])
			along = np.array([0, -side * turn[1], turn[0]])
			faces.append((name, np.array([at, at + [1, 0, 0], at + along * 0.5]) * inch, np.array([0, side * turn[0], turn[1]]) * (1 if out else -1)))
			wanted.append(picked)
		for name, side in (("inlet_left", 1), ("inlet_right", -1)):
			for station in (420, 450, 500, 555):
				for angle in (0.5, 2.5, 4.5):
					face(name, station, side, angle, False, True)
					face(name, station, side, angle, True, False)
			face(name, 413, side, 0.5, False, False)
		face("fan_left", 564, 1, 1.0, True, True)
		face("fuselage", 500, 1, 1.0, False, False)
		names = ["fan_left", "fuselage", "inlet_left", "inlet_right"]
		across = 8
		corner = np.array([[k % across, k // across] for k in range(len(faces))], float)
		mesh = {"corners": np.array([f[1] for f in faces], np.float32), "normals": np.repeat(np.array([f[2] for f in faces], np.float32)[:, None], 3, 1),
			"parts": np.array([names.index(f[0]) for f in faces]), "uvs": (corner[:, None] + np.array([[0.2, 0.2], [0.8, 0.2], [0.2, 0.8]])) / across}
		deep = s["ducted"](mesh, names)
		read = [bool(deep[int((b + 0.35) * 8), int((a + 0.35) * 8)]) for a, b in corner]
		self.assertEqual(read, wanted)

	def test_raked_at_the_mouth_and_square_behind(self):
		s = self.space
		start = s["duct_start"]()
		mouth = s["duct_ring"](start)
		self.assertGreater(max(p[0] for p in mouth) - min(p[0] for p in mouth), 3.0)
		for a, b in zip(mouth, s["mouth_ring"](s["PLATE"], s["MOUTH"]["wall"])):
			self.assertTrue(all(abs(x - y) < 1e-9 for x, y in zip(a, b)))
		first = s["duct_run"]()[0][0]
		for station in (first, first + 20.0):
			self.assertTrue(all(abs(p[0] - station) < 1e-9 for p in s["duct_ring"](station)))

	def test_its_lower_corner_rounds_into_the_ramp(self):
		# inside the lip the corner between its lower end and the ramp turns
		# through no more than a bend's worth at any point, further from the
		# corner itself the deeper; at the mouth the ring keeps it sharp
		s, np = self.space, self.np
		near, _ = s["duct_stations"]()

		def turn(station):
			ring = np.array(s["duct_ring"](station))[:, 1:]
			k = s["MOUTH_LIP"]
			away = [np.diff(ring[[i - 1, i, i + 1]], axis=0) for i in range(k - 6, k + 6)]
			return max(math.degrees(math.acos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))) for a, b in away)

		self.assertGreater(turn(s["duct_start"]()), 60)
		self.assertLess(turn(near[1]), 45)
		self.assertLess(turn(near[3]), 30)

	def test_the_lip_sweeps_aft_into_the_plate(self):
		# the front edge ahead of the lip's plane all round but for its lower
		# end, which stands aft of it by the traced sweep and comes back to it
		# on the plate's lower edge
		s = self.space
		plane = s["MOUTH"]["plane"]
		aft = [f - (plane[0] + plane[1] * w + plane[2] * b) for f, w, b in s["mouth_ring"](0, 0)]
		k, traced = s["MOUTH_LIP"], FACTS["layout"]["inlet"]["corner"]["back"]
		self.assertAlmostEqual(max(aft), max(v for _, v in traced), delta=0.05)
		self.assertAlmostEqual(aft[k], 0, places=9)
		self.assertAlmostEqual(max(map(abs, aft[:k - 8])), 0, delta=0.02)
		self.assertAlmostEqual(max(map(abs, aft[k + 1:])), 0, places=9)
		self.assertEqual(max(range(len(aft)), key=aft.__getitem__) in range(k - 6, k), True)

	def test_it_runs_to_the_engine_face(self):
		s = self.space
		near, deep = s["duct_stations"]()
		stations = [s["duct_start"]()] + near + deep
		self.assertTrue(all(b > a for a, b in zip(stations, stations[1:])))
		self.assertAlmostEqual(deep[-1], self.face, places=9)
		self.assertLessEqual(max(b - a for a, b in zip(deep, deep[1:])), s["DUCT_STEP"] + 1e-9)
		# its last ring the engine face's circle round the engine's axis, every other point as built
		radius = FACTS["engine"]["face"]["value"] / 2
		axis = (s["engine_buttline"](self.face), FACTS["layout"]["nozzle"]["waterline"])
		ring = s["duct_ring"](self.face, 2)
		self.assertEqual(len(ring), s["MOUTH_SIDES"] // 2)
		for station, wl, bl in ring:
			self.assertAlmostEqual(station, self.face, places=9)
			self.assertAlmostEqual(math.hypot(bl - axis[0], wl - axis[1]), radius, places=6)
		# turned inboard and up on its way there
		mouth = self.np.array(s["duct_ring"](stations[0]))
		self.assertLess(self.np.mean([p[2] for p in ring]), mouth[:, 2].mean() - 5.0)
		self.assertGreater(self.np.mean([p[1] for p in ring]), mouth[:, 1].mean() + 5.0)

	def test_its_floor_stands_where_the_photo_from_ahead_has_it(self):
		# dvids5135414: near WL 92 from FS 480 to FS 510, highest there, its
		# area growing all the way from the first section to the engine
		s, np = self.space, self.np
		floor = {station: min(p[1] for p in s["duct_ring"](station)) for station in range(450, 563, 4)}
		for station in range(482, 511, 4):
			self.assertAlmostEqual(floor[station], 91.5, delta=1.0)
		self.assertLess(max(floor.values()), 92.5)
		areas = []
		for station in range(448, 563, 6):
			ring = np.array(s["duct_ring"](station))[:, 1:]
			after = np.roll(ring, -1, 0)
			areas.append(abs(float((ring[:, 0] * after[:, 1] - after[:, 0] * ring[:, 1]).sum())) / 2)
		self.assertGreater(min(b - a for a, b in zip(areas, areas[1:])), -1.0)

	def test_the_paint_marks_the_engine_face_alone(self):
		s = self.space
		face, (bl, wl), radius, hub, length, depth = s["engine_face"]()
		disc = [(face + f, wl + r * math.cos(t), bl + r * math.sin(t)) for f in (0.3, depth) for r in (0.0, 6.0, radius) for t in (0.3, 2.0, 4.1)]
		nose = [(face - length * u, wl + hub * math.sqrt(1 - u * u) * math.cos(t), bl + hub * math.sqrt(1 - u * u) * math.sin(t)) for u in self.space["HUB"] + [0.0] for t in (0.5, 3.0)]
		near, deep = s["duct_stations"]()
		walls = [p for st in [s["duct_start"]()] + near + deep if st < face - length - 0.5 for p in s["duct_ring"](st, 2)]
		for side in (1, -1):
			on = self.np.array([(f, w, side * b) for f, w, b in disc + nose])
			off = self.np.array([(f, w, side * b) for f, w, b in walls] + [(420.0, 100.0, side * 12.0), (face + depth + 1.0, wl, side * bl), (face + 1.0, wl + radius + 1.0, side * bl)])
			self.assertTrue(s["faced"](on[:, 0], on[:, 1], on[:, 2]).all())
			self.assertFalse(s["faced"](off[:, 0], off[:, 1], off[:, 2]).any())
		# a grid of texels keeps its shape, each judged alone
		grid = self.np.array([[disc[0], (420.0, 100.0, 12.0)], [walls[0], disc[4]]], float)
		marked = s["faced"](grid[..., 0], grid[..., 1], grid[..., 2])
		self.assertEqual(marked.shape, (2, 2))
		self.np.testing.assert_array_equal(marked, [[True, False], [False, True]])

	def test_the_bay_roof_under_the_duct(self):
		s = self.space
		f0, f1, lo, hi = FACTS["layout"]["wells"]["main"][0]
		gap = FACTS["layout"]["wells"]["roof"][0]
		for station in self.np.linspace(f0, f1, 23):
			roof = s["bay_roof"](station)
			floor = min(w for _, w, b in s["duct_ring"](station, 2) if lo <= b <= hi)
			self.assertAlmostEqual(floor - roof, gap, places=9)

	def test_enclosing(self):
		square = self.np.array([(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)])
		enclosing = self.space["enclosing"]
		self.assertTrue(enclosing(square, (2.0, 2.0)))
		self.assertFalse(enclosing(square, (4.3, 2.0)))
		self.assertTrue(enclosing(square, (4.3, 2.0), 0.5))
		self.assertFalse(enclosing(square, (5.0, 5.0), 0.5))


class EngineTest(unittest.TestCase):
	# What stands in the engines (fans(), turbines(), layout.inlet fan,
	# layout.burner) and the pipe behind them (liners()), built alone: each
	# corner by its engine's axis, [station, radius, turn], the turn in degrees
	# clockwise from the top seen from behind; each face with its normal's
	# share forward and its places on the burner's sheet
	SCRIPT = """
def about(p, side):
	station, wl, bl = placed(p)
	up, out = wl - NOZZLE["waterline"], bl - side * engine_buttline(station)
	return [station, math.hypot(up, out), math.degrees(math.atan2(out, up)) % 360]

def read(name, side):
	o = NODES[name]
	mesh, layer = o.data, o.data.uv_layers.active
	return [{"corners": [about(mesh.vertices[v].co + HINGES[name], side) for v in p.vertices], "forward": p.normal.x, "places": [list(layer.data[l].uv) for l in p.loop_indices] if layer else None} for p in mesh.polygons]

NOZZLE_WAIST.append(699.5)
fans()
turbines()
rim = 690.0
vertices = [at(rim, w, b) for w, b in ((80, -50), (125, -50), (125, 50), (80, 50))]
found = liners(vertices, range(4), rim)
node("fuselage", mesh=(vertices, [f for f, _ in found]))
mesh = NODES["fuselage"].data
mesh.materials.clear()
for name in ("paint", "burner"):
	mesh.materials.append(material(name))
for polygon, (_, finish) in zip(mesh.polygons, found):
	polygon.material_index = ("paint", "burner").index(finish)
edges = {}
for f, _ in found:
	for a, b in zip(f, f[1:] + f[:1]):
		edges[tuple(sorted((a, b)))] = edges.get(tuple(sorted((a, b))), 0) + 1
for side in ("left", "right"):
	node(f"burner_{side}", mesh=boxes([[700, 100, -30], [701, 101, -29]]), paint="burner")
sheeted()
shader = material("burner").node_tree.nodes["Principled BSDF"].inputs
layer = mesh.uv_layers.active.data
pipe = [{"corners": [about(mesh.vertices[v].co, 1) for v in p.vertices], "places": [list(layer[l].uv) for l in p.loop_indices]} for p in mesh.polygons if p.material_index in lined(mesh) and mesh.vertices[p.vertices[0]].co.y < 0]
print("result " + json.dumps({"fans": {n: read(f"fan_{n}", s) for n, s in (("left", -1), ("right", 1))}, "turbines": {n: read(f"turbine_{n}", s) for n, s in (("left", -1), ("right", 1))},
	"open": sum(n != 2 for k, n in edges.items() if min(k) > 3), "pipe": pipe, "strength": shader["Emission Strength"].default_value, "images": [shader[k].links[0].from_node.image.name for k in ("Base Color", "Emission Color")],
	"glowing": sorted(o.name for o in glowing())}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)
		cls.burner, cls.fan = FACTS["layout"]["burner"], FACTS["layout"]["inlet"]["fan"]
		inlet = FACTS["layout"]["inlet"]
		cls.face = inlet["lip"]["top"][0] + inlet["duct"]["face"] * FACTS["engine"]["inlet"]["value"]

	@staticmethod
	def turns(faces, station, radius):
		# the turns of the faces' corners at a station and a radius, each once
		near = [c[2] for f in faces for c in f["corners"] if abs(c[0] - station) < 0.01 and abs(c[1] - radius) < 0.06]
		return sorted({round(t, 1) % 360 for t in near})

	def test_the_fans_vanes_and_blades(self):
		bore = FACTS["engine"]["face"]["value"] / 2
		vanes, blades = self.fan["vanes"], self.fan["blades"]
		for side in ("left", "right"):
			faces = self.result["fans"][side]
			trail = self.turns(faces, self.face + vanes["stations"][1], bore + 0.05)
			np.testing.assert_allclose(trail, [vanes["from"] + 20 * k for k in range(18)], atol=0.11)
			self.assertEqual(len(self.turns(faces, self.face + blades["stations"][0], bore)), blades["count"])

	def test_the_fans_blades_and_bullet_face_ahead(self):
		for side in ("left", "right"):
			faces = [f for f in self.result["fans"][side] if min(c[0] for c in f["corners"]) > self.face + 3.5 or max(c[0] for c in f["corners"]) < self.face - 0.01]
			self.assertGreater(len(faces), 2 * self.fan["blades"]["count"])
			self.assertGreater(min(f["forward"] for f in faces), 0)

	def test_the_turbines_blades(self):
		blades, casing = self.burner["turbine"]["blades"], self.burner["liner"][1]
		first, last = burner.BANDS["blade"]
		for side in ("left", "right"):
			faces = self.result["turbines"][side]
			self.assertEqual(len(self.turns(faces, blades["stations"][1], casing)), blades["count"])
			mine = [f for f in faces if max(c[0] for c in f["corners"]) < blades["stations"][1] + 0.01]
			self.assertEqual(len(mine), blades["count"])
			for f in mine:
				self.assertLess(f["forward"], 0)   # seen from behind
				for c, (u, v) in zip(f["corners"], f["places"]):
					self.assertTrue(first <= (1 - v) * burner.HEIGHT <= last)
					# lighter at the trailing edge: the blade's own width across the sheet
					self.assertEqual(u * burner.TILES % 1 > 0.5, abs(c[0] - blades["stations"][1]) < 0.01)

	def test_the_flameholder_stands_open(self):
		# no face at or behind it reaches over the gaps inside the inner ring and between the two, but the link and the braces
		holder, station = self.burner["holder"], self.burner["flameholder"]
		(i0, i1), (o0, _) = holder["inner"], holder["outer"]
		for side in ("left", "right"):
			near = [f for f in self.result["turbines"][side] if max(c[0] for c in f["corners"]) > station - 1]
			self.assertGreaterEqual(min(c[1] for f in near for c in f["corners"]), i0 - 0.01)
			across = [f for f in near if min(c[1] for c in f["corners"]) < i1 + 0.5 and max(c[1] for c in f["corners"]) > o0 - 0.6]
			self.assertEqual(len(across), 2 * holder["braces"]["count"] + 3)   # the link's gutter, its bottom and its two walls

	def test_the_tailpipe_is_closed_and_as_wide_as_the_facts(self):
		self.assertEqual(self.result["open"], 0)
		corners = np.array([c for f in self.result["pipe"] for c in f["corners"]])
		self.assertAlmostEqual(corners[:, 0].min(), self.burner["back"], places=3)
		front, casing = self.burner["liner"]
		np.testing.assert_allclose(corners[corners[:, 0] > front + 0.1][:, 1], FACTS["layout"]["petals"]["tailpipe"], atol=1e-3)
		np.testing.assert_allclose(corners[corners[:, 0] < front - 0.1][:, 1], casing, atol=1e-3)

	def test_the_pipe_draws_the_sheet_by_its_place(self):
		# down the liner's band by station; the walls across the pipe on the dark one
		first, last = burner.BANDS["liner"]
		front, back = 700, self.burner["back"]
		walls = 0
		for f in self.result["pipe"]:
			rows = [(1 - v) * burner.HEIGHT for _, v in f["places"]]
			if np.ptp([c[0] for c in f["corners"]]) < 1e-3:
				walls += 1
				self.assertTrue(all(burner.BANDS["dark"][0] <= r <= burner.BANDS["dark"][1] for r in rows))
				continue
			for c, r in zip(f["corners"], rows):
				self.assertAlmostEqual(r, first + (last - first) * (front - c[0]) / (front - back), delta=0.05)
			self.assertAlmostEqual(np.ptp([u for u, _ in f["places"]]), 10 / 60, places=3)   # ten degrees of a sixth of a turn
		self.assertEqual(walls, 36 + 1)

	def test_the_glow_waits_on_the_engine(self):
		self.assertEqual(self.result["strength"], 0)
		self.assertEqual(self.result["images"], ["burner", "burner_glow"])

	def test_the_parts_in_the_burners_finish_alone(self):
		self.assertEqual(self.result["glowing"], ["burner_left", "burner_right", "turbine_left", "turbine_right"])


class BurnerTest(unittest.TestCase):
	# The burner's sheet (burner.py), without Blender
	@classmethod
	def setUpClass(cls):
		cls.colour, cls.glow = burner.pictures(FACTS["layout"]["burner"], (700, FACTS["layout"]["burner"]["back"]))

	def band(self, sheet, name):
		first, last = burner.BANDS[name]
		half = burner.HEIGHT // len(sheet)
		return sheet[first // half : last // half].astype(float)

	def test_the_bands_do_not_touch(self):
		spans = sorted(burner.BANDS.values())
		self.assertTrue(all(b[0] - a[1] >= 8 for a, b in zip(spans, spans[1:])))
		self.assertLessEqual(spans[-1][1], burner.HEIGHT)

	def test_the_rings_glow_and_the_wall_behind_the_blades_does_not(self):
		light = {name: self.band(self.glow, name).mean() for name in burner.BANDS}
		self.assertGreater(light["ring"], light["blade"] + 80)   # of 255, encoded
		self.assertLess(light["dark"], light["blade"])

	def test_a_blade_shows_against_the_next(self):
		# its trailing edge lighter than its leading one, which the next blade's edge lies beside
		blade = self.band(self.colour, "blade").mean((0, 2)).reshape(burner.TILES, -1)
		self.assertTrue((blade[:, -8:-2].mean(1) > 1.4 * blade[:, 2:8].mean(1)).all())


class ShadeTest(unittest.TestCase):
	# The occlusion bake's noise smoothed within each island (finish.py
	# soften()), without Blender: python3 -I test_build.py ShadeTest
	@classmethod
	def setUpClass(cls):
		import sys
		sys.path.insert(0, str(HERE))
		cls.soften = staticmethod(finish.soften)

	def atlas(self, step=0.012):
		# two islands side by side on the atlas, 20 texels each, each a flat
		# patch of the jet a texel's step apart, the right one 2 m from the
		# left; a column of texels the bake left uncovered between them
		import numpy
		ys, xs = numpy.mgrid[0:20, 0:41].astype(float)
		where = numpy.stack([xs * step, ys * step, numpy.zeros_like(xs)], -1)
		where[:, 21:, 0] += 2.0
		covered = numpy.ones((20, 41), bool)
		covered[:, 20] = False
		return where, covered, numpy.full((20, 41), step)

	def test_it_stays_inside_an_island(self):
		import numpy
		where, covered, size = self.atlas()
		shade = numpy.where(numpy.arange(41)[None, :] < 20, 0.9, 0.3) * numpy.ones((20, 1))
		out = self.soften(shade, where, covered, size)
		numpy.testing.assert_allclose(out[:, :20], 0.9)
		numpy.testing.assert_allclose(out[:, 21:], 0.3)
		self.assertTrue((out[:, 20] == shade[:, 20]).all())   # uncovered texels as they were
		# and two islands touching on the atlas with no gap stay apart too
		covered[:, 20] = True
		where[:, 20, 0] += 2.0
		shade[:, 20] = 0.3
		out = self.soften(shade, where, covered, size)
		numpy.testing.assert_allclose(out[:, :20], 0.9)
		numpy.testing.assert_allclose(out[:, 20:], 0.3)

	def test_it_smooths_the_noise(self):
		import numpy
		where, covered, size = self.atlas()
		noise = numpy.random.default_rng(1).normal(0.0, 0.005, (20, 41))
		out = self.soften(0.7 + noise, where, covered, size)
		inner = (slice(3, 17), slice(3, 17))
		self.assertLess((out[inner] - 0.7).std(), 0.5 * noise[inner].std())

	def test_a_buried_texel_takes_its_neighbours(self):
		# a texel whose sample lay inside another part saw nothing: it takes
		# its island's shade, and darkens none of its neighbours
		import numpy
		where, covered, size = self.atlas()
		shade = numpy.full((20, 41), 0.8)
		shade[10, 10] = 0.0
		out = self.soften(shade, where, covered, size)
		self.assertAlmostEqual(out[10, 10], 0.8, places=6)
		numpy.testing.assert_allclose(out[8:13, 8:13], 0.8)

	def test_lent_texels_keep_their_cast_among_their_own_kind(self):
		# a strip's lent texels (finish.lent()) on the jet beside an island's
		# own, cast 0 along half its length (a crack that sees nothing) and 0.3
		# along the rest: the 0s are no buried samples, so they keep their 0
		# and blend only with the 0.3s where the two meet; the 0.3s keep their
		# 0.3 beside the island's 0.8, and the island's texels its 0.8; and two
		# strips lent 0.1 and 0.2 side by side meet each other
		import numpy
		where, covered, size = self.atlas()
		shade = numpy.full((20, 41), 0.8)
		lent = numpy.zeros((20, 41), bool)
		lent[:, 5] = lent[:, 30:32] = True
		shade[:10, 5], shade[10:, 5], shade[:, 30], shade[:, 31] = 0.0, 0.3, 0.1, 0.2
		out = self.soften(shade, where, covered, size, lent=lent)
		numpy.testing.assert_allclose(out[:8, 5], 0.0)
		self.assertLess(out[9, 5], 0.15)
		numpy.testing.assert_allclose(out[12:, 5], 0.3)
		self.assertTrue((out[:, 30] > 0.1 + 1e-6).all() and (out[:, 31] < 0.2 - 1e-6).all() and (out[:, 30:32] < 0.2).all())
		numpy.testing.assert_allclose(out[:, [3, 4, 6, 7, 29, 32]], 0.8)


class EngineRoundTest(unittest.TestCase):
	# Points round their own engine's axis and the bare ring ahead of its flaps
	# (build.py engine_polar(), ringed()), without Blender: python3 -I
	# test_build.py EngineRoundTest
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		names = ("engine_polar", "axis_run", "engine_buttline", "ringed", "value")
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
		assert len(found) == len(names)
		nozzle = FACTS["layout"]["nozzle"]
		cls.space = {"np": np, "math": math, "FACTS": FACTS, "LAYOUT": FACTS["layout"], "NOZZLE": nozzle, "AXES": [], "TAIL_END": nozzle["start"]}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)
		cls.start, cls.middle, cls.radius = nozzle["start"], nozzle["waterline"], nozzle["radius"][0]
		cls.ahead = FACTS["layout"]["paint"]["nozzle"]["ring"]["from"]

	def round_(self, station, turn, off, side=1):
		# a point `off` inches from its engine's axis, `turn` degrees outboard of its top
		axis = self.space["engine_buttline"](float(station))
		return np.array([station]), np.array([self.middle + off * math.cos(math.radians(turn))]), np.array([side * (axis + off * math.sin(math.radians(turn)))])

	def test_degrees_run_outboard_from_the_top_on_both_engines(self):
		for side in (1, -1):
			for turn in (-120.0, 0.0, 45.0, 90.0):
				found = self.space["engine_polar"](*self.round_(self.start - 3, turn, 10.0, side))
				self.assertAlmostEqual(float(found[0][0]), turn, places=2)
				self.assertEqual(float(found[1][0]), side)
				self.assertAlmostEqual(float(found[2][0]), 10.0, places=3)

	def test_the_ring_is_the_skin_from_its_joint_to_the_flaps(self):
		on = lambda station, off: bool(self.space["ringed"](*self.round_(station, 60.0, off))[0])
		self.assertTrue(on(self.ahead + 0.1, self.radius))
		self.assertFalse(on(self.ahead - 0.1, self.radius))
		self.assertTrue(on(self.start + 0.4, self.radius))
		self.assertFalse(on(self.start + 0.6, self.radius))
		# not the tail beside the engines
		self.assertTrue(on(self.start - 2, self.radius + 2.9))
		self.assertFalse(on(self.start - 2, self.radius + 3.1))


class TexelTest(unittest.TestCase):
	# Each texel's size on the jet (finish.py texel_size()), without Blender:
	# python3 -I test_build.py TexelTest
	@classmethod
	def setUpClass(cls):
		import sys
		sys.path.insert(0, str(HERE))
		cls.texel_size = staticmethod(finish.texel_size)

	def test_a_margin_repeating_its_edge_takes_the_usual_step(self):
		# an island 20 texels square a texel's step apart, its last three
		# columns the bake's margin, each repeating the island's edge: covered
		# (the margin carries the edge's normal too), at no step from it
		import numpy
		step = 0.012
		ys, xs = numpy.mgrid[0:20, 0:23].astype(float)
		where = numpy.stack([numpy.minimum(xs, 19) * step, ys * step, numpy.zeros_like(xs)], -1)
		covered = numpy.ones((20, 23), bool)
		size = self.texel_size(where, covered)
		self.assertTrue((size > 0).all(), "a texel of no size: a line reaching it shades it by 0/0")
		numpy.testing.assert_allclose(size[:, :20], step)
		# a margin that all but repeats the edge (the bake's float noise, here
		# 0.001 in): the edge's texels keep the island's step
		where[:, 20:, 0] = 19 * step + numpy.arange(1, 4) * 0.001 * 0.0254
		size = self.texel_size(where, covered)
		numpy.testing.assert_allclose(size[:, :20], step)

	def test_the_margin_takes_the_step_along_the_edge(self):
		# the margin's own texels, each repeating the edge texel beside it
		# across the edge (both its neighbours that way all but where it is),
		# stand a texel's step from the next along the edge: on a square
		# island that is their size, as it is the edge texel's
		import numpy
		step = 0.012
		ys, xs = numpy.mgrid[0:20, 0:23].astype(float)
		where = numpy.stack([numpy.minimum(xs, 19) * step, ys * step, numpy.zeros_like(xs)], -1)
		where[:, 20:, 0] += numpy.arange(1, 4) * 1e-6
		size = self.texel_size(where, numpy.ones((20, 23), bool))
		numpy.testing.assert_allclose(size, step)

	def test_a_margin_takes_the_size_of_the_texel_it_repeats(self):
		# an island longer across its edge than along it (a forward nose
		# door's, 1.07 in by 0.70): its margin repeats the edge texel's place
		# and takes its size, not its own step along the edge, so a seam
		# within the edge texel's reach shades the margin too
		import numpy
		across, along = 0.027, 0.018
		ys, xs = numpy.mgrid[0:20, 0:23].astype(float)
		where = numpy.stack([numpy.minimum(xs, 19) * across, ys * along, numpy.zeros_like(xs)], -1)
		size = self.texel_size(where, numpy.ones((20, 23), bool))
		numpy.testing.assert_allclose(size[:, :20], across)
		numpy.testing.assert_allclose(size[:, 20:], across)

	def test_islands_apart_on_the_atlas_keep_their_own_steps(self):
		# two islands side by side, one a texel's step of 0.012 m, the other
		# 2 m off with a step of 0.006: neither's size reaches across
		import numpy
		ys, xs = numpy.mgrid[0:10, 0:20].astype(float)
		where = numpy.stack([xs * 0.012, ys * 0.012, numpy.zeros_like(xs)], -1)
		where[:, 10:] = numpy.stack([2.0 + xs[:, 10:] * 0.006, ys[:, 10:] * 0.006, numpy.zeros_like(xs[:, 10:])], -1)
		size = self.texel_size(where, numpy.ones((10, 20), bool))
		numpy.testing.assert_allclose(size[:, :10], 0.012)
		numpy.testing.assert_allclose(size[:, 10:], 0.006)


class CoveringTest(unittest.TestCase):
	# The share of each texel a panel line covers (build.py covering()),
	# without Blender: python3 -I test_build.py CoveringTest
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "covering"]
		import numpy
		space = {"np": numpy, "math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.covering = staticmethod(space["covering"])

	def test_a_slanted_seam_draws_as_an_even_line(self):
		# the texels of a face whose edge, a seam, runs at a slant to their
		# rows, those past it filled from the ones beside them as the bake's
		# margin is, read between their centres as the game reads them: the
		# darkness across the seam, added up over its first four texels, stays
		# within a tenth of its mean all along
		import numpy
		rows = numpy.arange(90) + 0.5
		for angle in (3, 9, 22, 40):
			with self.subTest(angle):
				a = math.radians(angle)
				along, across = numpy.array([math.cos(a), math.sin(a)]), numpy.array([-math.sin(a), math.cos(a)])
				x, y = numpy.meshgrid(rows, rows)
				depth = (x - 9) * across[0] + (y - 9) * across[1]
				share = self.covering(numpy.full(depth.shape, numpy.inf), numpy.abs(depth), numpy.ones(depth.shape), 0.45)
				filled = depth > 0
				value = numpy.where(filled, share, 0.0)
				for _ in range(3):
					ring = [(numpy.roll(value, k, axis), numpy.roll(filled, k, axis)) for axis in (0, 1) for k in (-1, 1)]
					total, count_ = sum(v * f for v, f in ring), sum(f.astype(int) for _, f in ring)
					value = numpy.where(filled | (count_ == 0), value, total / numpy.maximum(count_, 1))
					filled = filled | (count_ > 0)
				p = 9 - 0.5 + numpy.linspace(8, 60, 400)[:, None, None] * along + numpy.linspace(0, 4, 41)[None, :, None] * across
				i = numpy.floor(p).astype(int)
				f = p - i
				read = lambda dx, dy: value[i[..., 1] + dy, i[..., 0] + dx]
				line = ((read(0, 0) * (1 - f[..., 0]) + read(1, 0) * f[..., 0]) * (1 - f[..., 1]) + (read(0, 1) * (1 - f[..., 0]) + read(1, 1) * f[..., 0]) * f[..., 1]).mean(1) * 4
				self.assertAlmostEqual(line.mean(), 0.9, delta=0.1)
				self.assertLess(line.std() / line.mean(), 0.1)

	def test_a_seam_shades_every_edge_texel(self):
		# texels 0.7 in wide, the line 0.4 in: along a seam, the island's edge
		# texel, its centre anywhere up to a texel inside, takes the line's
		# width over the texel's, whole to half a texel in and half of it a
		# texel in; the next texel takes the rest, none past a texel and a half
		import numpy
		inch = 0.0254
		texel, half = numpy.full(8, 0.7 * inch), 0.2 * inch
		depth = numpy.array([0.0, 0.1, 0.35, 0.5, 0.6, 0.69, 0.75, 1.1]) * inch
		share = self.covering(numpy.full(8, numpy.inf), depth, texel, half)
		numpy.testing.assert_allclose(share, 0.4 / 0.7 * numpy.clip(1.5 - depth / (0.7 * inch), 0, 1), atol=1e-9)
		self.assertTrue((share[:3] == share[0]).all() and share[-1] == 0, share)

	def test_a_traced_line_keeps_its_area(self):
		# off any seam, a texel takes the share of its width the line covers:
		# centred on it, the line's width over its own; half a texel off, the
		# half the line reaches; further, none
		import numpy
		inch = 0.0254
		texel, half = numpy.full(3, 0.7 * inch), 0.2 * inch
		share = self.covering(numpy.array([0.0, 0.35, 0.6]) * inch, numpy.full(3, numpy.inf), texel, half)
		numpy.testing.assert_allclose(share, [0.4 / 0.7, 0.2 / 0.7, 0.0], atol=1e-9)

	def test_fine_texels_draw_the_seam_at_its_width(self):
		# texels finer than the line: within half its width of a seam, whole;
		# past it, bare (the edge's rule adds nothing the area did not)
		import numpy
		inch = 0.0254
		texel, half = numpy.full(3, 0.1 * inch), 0.2 * inch
		share = self.covering(numpy.full(3, numpy.inf), numpy.array([0.05, 0.15, 0.3]) * inch, texel, half)
		numpy.testing.assert_allclose(share, [1.0, 1.0, 0.0], atol=1e-9)



class PanelsTest(unittest.TestCase):
	# The panel lines where the photos' own detail lies too (build.py panels()),
	# without Blender: python3 -I test_build.py PanelsTest
	def test_a_line_fades_where_a_photo_read_the_skin_and_a_seam_stays(self):
		sys.path.insert(0, str(HERE))
		from types import SimpleNamespace
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("covering", "strengths", "panels")]
		inch = 0.0254
		space = {"np": np, "math": math, "finish": finish, "INCH": inch, "ORIGIN": {"waterline": 0}, "LAYOUT": {"panels": {"width": 0.1, "shade": 0.6, "rings": [30], "lines": [None]}},
			"at": lambda station, height, out: SimpleNamespace(x=station * inch)}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		# a texel on a given line, one on a ring, one on a door's seam and one on none
		points = np.array([[10, 0, 0], [30, 0, 0], [20, 0, 0], [40, 0, 0]], float) * inch
		line = lambda x: (np.array([x, -5.0, 0]) * inch, np.array([x, 5.0, 0]) * inch)
		laid = lambda seen: space["panels"](points, np.full(4, 0.05 * inch), ([line(10)], [line(20)], [0, "door"]), seen)
		np.testing.assert_allclose(laid(0.0), [0.6, 0.6, 0.6, 1.0], atol=1e-6)
		np.testing.assert_allclose(laid(np.array([0.5, 0.5, 0.5, 0.5])), [0.8, 0.8, 0.6, 1.0], atol=1e-6)
		np.testing.assert_allclose(laid(np.ones(4)), [1.0, 1.0, 0.6, 1.0], atol=1e-6)

	def test_a_line_given_a_strength_is_drawn_that_faint_on_both_sides_and_the_others_whole(self):
		from types import SimpleNamespace
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("covering", "given_lines", "strengths", "panels")]
		inch = 0.0254
		up = lambda x, out: [[x, -5.0, out], [x, 5.0, out]]
		layout = {"width": 0.1, "shade": 0.6, "rings": [], "lines": [up(10, 0)], "mirrored": [up(20, 3)], "joints": [up(60, 0)],
			"cast": [{"name": "whole", "points": up(30, 3), "mirror": True}, {"name": "faint", "points": up(40, 3), "mirror": True, "strength": 0.5}, {"name": "one side", "points": up(50, 3), "strength": 0.25}]}
		space = {"np": np, "math": math, "finish": finish, "INCH": inch, "ORIGIN": {"waterline": 0}, "LAYOUT": {"panels": layout}, "at": lambda station, height, out: SimpleNamespace(x=station * inch)}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		lines = space["given_lines"]()
		segments = [tuple(np.array(q, float) * inch for q in line) for line in lines]
		places = [(10, 0), (20, 3), (20, -3), (30, 3), (30, -3), (40, 3), (40, -3), (50, 3), (60, 0)]
		points = np.array([[x, 0, out] for x, out in places], float) * inch
		laid = space["panels"](points, np.full(len(points), 0.05 * inch), (segments, [], list(range(len(lines)))))
		np.testing.assert_allclose(laid, [0.6, 0.6, 0.6, 0.6, 0.6, 0.8, 0.8, 0.9, 0.6], atol=1e-6)


class Vec:
	# Just enough of mathutils.Vector for build.py's turned() and blade(),
	# without Blender
	def __init__(self, v):
		import numpy
		self.v = numpy.asarray(v, float)

	x = property(lambda self: float(self.v[0]))
	y = property(lambda self: float(self.v[1]))
	z = property(lambda self: float(self.v[2]))
	length = property(lambda self: float((self.v ** 2).sum() ** 0.5))

	def __add__(self, o):
		return Vec(self.v + o.v)

	def __sub__(self, o):
		return Vec(self.v - o.v)

	def __mul__(self, k):
		return Vec(self.v * k)

	__rmul__ = __mul__

	def __truediv__(self, k):
		return Vec(self.v / k)

	def __neg__(self):
		return Vec(-self.v)

	def dot(self, o):
		return float(self.v @ o.v)

	def cross(self, o):
		import numpy
		return Vec(numpy.cross(self.v, o.v))

	def normalized(self):
		return Vec(self.v / self.length)

	def orthogonal(self):
		# any vector square to this one
		import numpy
		other = numpy.array([1.0, 0.0, 0.0]) if abs(self.v[0]) < 0.9 else numpy.array([0.0, 1.0, 0.0])
		return Vec(numpy.cross(self.v, other))


class FittingTest(unittest.TestCase):
	# The pitot-static tube's and AoA probe's shapes (build.py turned(),
	# blade(), with airfoil() and loft()), without Blender
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("turned", "blade", "airfoil", "half", "loft")]
		cls.space = {"math": math, "Vector": Vec, "INCH": 0.0254, "FACTS": FACTS}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	def test_a_turned_body_takes_its_profile(self):
		vertices, faces = self.space["turned"](Vec([0.0, 0.0, 0.0]), Vec([1.0, 0.0, 0.0]), [(0.0, 0.09), (4.5, 0.39), (9.4, 0.4)], sides=16)
		self.assertEqual(len(vertices), 48)
		for ring, (d, r) in zip(range(3), [(0.0, 0.09), (4.5, 0.39), (9.4, 0.4)]):
			points = [vertices[ring * 16 + i].v for i in range(16)]
			for p in points:
				self.assertAlmostEqual(p[0], d * 0.0254, places=9)
				self.assertAlmostEqual((p[1] ** 2 + p[2] ** 2) ** 0.5, r * 0.0254, places=9)
		self.assertEqual(len(faces), 2 * 16 + 2)   # quads between three rings, an n-gon over each end

	def test_a_blade_is_as_thick_as_asked_square_to_its_chord_and_span(self):
		i = 0.0254
		root = (Vec([0.0, 0.0, 0.0]), Vec([-4.4 * i, 0.0, 0.0]))
		foot = (Vec([2.8 * i, -2.0 * i, -3.2 * i]), Vec([-0.7 * i, -2.0 * i, -3.2 * i]))
		vertices, faces = self.space["blade"](root, foot, [0.5, 0.35])
		n = len(vertices) // 2
		for k, ((lead, trail), t) in enumerate(zip((root, foot), (0.5, 0.35))):
			ring = [p.v for p in vertices[k * n:(k + 1) * n]]
			chord = (trail - lead).normalized().v
			span = ((foot[0] + foot[1]) * 0.5 - (root[0] + root[1]) * 0.5).v
			across = Vec(chord).cross(Vec(span)).normalized().v
			offsets = [float((p - lead.v) @ across) for p in ring]
			self.assertAlmostEqual(max(offsets) - min(offsets), t * i, delta=0.005 * t * i)   # its thickness (the 65A table's thickest ordinate, 2.496 of 5)
			along = [float((p - lead.v) @ chord) for p in ring]
			self.assertAlmostEqual(min(along), 0.0, places=9)   # from its leading edge
			self.assertAlmostEqual(max(along), (trail - lead).length, places=9)   # to its trailing edge
			self.assertAlmostEqual(offsets[0], 0.0, places=9)   # round from a point on its leading edge

	def test_a_blade_has_one_ring_at_each_end(self):
		i = 0.0254
		vertices, faces = self.space["blade"]((Vec([0.0, 0.0, 0.0]), Vec([-4.0 * i, 0.0, 0.0])), (Vec([1.0 * i, 0.0, -3.0 * i]), Vec([-3.0 * i, 0.0, -3.0 * i])), [0.5, 0.5])
		self.assertEqual(len(vertices) % 2, 0)
		self.assertEqual(len(faces), len(vertices) // 2 + 2)


class MuzzleTest(unittest.TestCase):
	# The outlines the gun's fairing is laid out by (build.py eased(),
	# stepped(), inside()), a formation strip's panels (panes()) and the parts
	# with colours of their own (tints(), owned(), tinted()) beside the radome's
	# cap (capped()), without Blender
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("ease", "eased", "stepped", "inside", "panes", "tints", "owned", "tinted", "capped", "gun_rise", "gun_cover_outline", "clocked")]
		sys.path.insert(0, str(HERE))
		cls.space = {"math": math, "np": np, "INCH": 0.0254, "LAYOUT": FACTS["layout"], "ORIGIN": {"station": 456, "waterline": 105}, "finish": finish,
			"greys": lambda points, facing: np.full((len(points), 3), 0.5, np.float32),
			"skin": lambda station, theta, out=0.0: (20 * math.sin(theta) + (station - 129) / 10, 100 + 20 * math.cos(theta))}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	SQUARE = [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)]

	def test_a_corner_is_rounded_over_its_radius_and_no_further(self):
		ring = np.array(self.space["eased"](self.SQUARE, 0.5))
		self.assertAlmostEqual(min(np.hypot(*(ring - [4.0, 0.0]).T)), 0.5 * math.sqrt(2) / 4, places=6)   # the corner cut by its curve's middle
		for x, y in ((0.5, 0.0), (3.5, 0.0), (4.0, 0.5), (4.0, 2.5)):
			self.assertAlmostEqual(min(np.hypot(*(ring - [x, y]).T)), 0.0, places=6)   # which starts and ends on the sides
		# a side too short for both its corners' radii is shared between them
		small = np.array(self.space["eased"]([(0.0, 0.0), (0.6, 0.0), (0.6, 3.0), (0.0, 3.0)], 0.5))
		self.assertTrue((np.diff(small[:, 0][small[:, 1] < 1e-9]) > 0).all())

	def test_a_stepped_outline_has_a_corner_every_step_and_on_the_split(self):
		ring = np.array(self.space["stepped"](self.SQUARE, 0.4, 1.33))
		gaps = np.hypot(*(np.roll(ring, -1, 0) - ring).T)
		self.assertLess(gaps.max(), 0.4 * 1.3)
		self.assertGreater(gaps.min(), 0.4 * 0.2)
		self.assertEqual(int((ring[:, 0] == 1.33).sum()), 2)   # once each way across
		plain = np.array(self.space["stepped"](self.SQUARE, 0.4))
		self.assertEqual(int((plain[:, 0] == 1.33).sum()), 0)
		# no three corners of a side in one line: each side bows out, a hundredth at most
		for a, b, c in zip(plain, np.roll(plain, -1, 0), np.roll(plain, -2, 0)):
			self.assertGreater(abs((b - a)[0] * (c - b)[1] - (b - a)[1] * (c - b)[0]), 1e-6)
		self.assertGreaterEqual(plain.min(), -0.0101)
		self.assertLess(plain[:, 1].min(), 0.0)

	def test_a_point_inside_an_outline(self):
		inside = self.space["inside"]
		self.assertTrue(inside((1.0, 1.0), self.SQUARE))
		self.assertFalse(inside((5.0, 1.0), self.SQUARE))
		self.assertFalse(inside((-1.0, 1.0), self.SQUARE))
		notch = [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (2.0, 1.0), (0.0, 3.0)]
		self.assertFalse(inside((2.0, 2.0), notch))

	def test_the_plate_rises_to_its_aft_edge_and_the_skin_behind_comes_down_again(self):
		g, rise = FACTS["layout"]["gun"], self.space["gun_rise"]
		front, back, wide, end = g["outline"][0][0], *g["outline"][-1], g["cover"]
		self.assertAlmostEqual(rise(back, 0.0), g["rise"])
		self.assertAlmostEqual(rise(back + 1e-9, 0.0), g["rise"], places=6)   # level across the aft edge
		self.assertAlmostEqual(rise((front + back) / 2, 0.0), g["rise"] / 2)
		self.assertAlmostEqual(rise((back + end) / 2, 0.0), g["rise"] / 2)
		self.assertAlmostEqual(rise(back, wide / 2), g["rise"] * 0.75)
		for station, buttline in ((front - 3, 0.0), (front, 0.0), (back, wide), (back, -wide), (back + 1, wide + 1), (end, 0.0), (end + 5, 0.0)):
			self.assertEqual(rise(station, buttline), 0.0)

	def test_the_cover_behind_the_plate_stops_short_of_the_probe_s_door(self):
		# the door from the plate's aft edge back: the cover stops 0.06 in short
		# of its upper edge. A door further aft: and as far short of its front
		g, door, inside = FACTS["layout"]["gun"], FACTS["layout"]["probe"], self.space["inside"]
		(back, wide), end = g["outline"][-1], g["cover"]
		beside = lambda f: float(np.interp(f, *zip(*door["forward"]["upper"])))
		self.assertTrue(back <= door["opening"] < back + 0.1 and beside(back) < wide)   # the door's corner does lie behind the plate
		for front in (door["opening"], back + 2):
			with unittest.mock.patch.dict(door, opening=front):
				ring = [tuple(p) for p in self.space["gun_cover_outline"](0.06)]
			for f in np.arange(back, end, 0.5):
				self.assertTrue(inside((f + 0.01, beside(f + 0.01) - 0.07), ring))
				for b in np.arange(beside(f) - 0.05, wide, 0.5):
					self.assertEqual(inside((f + 0.01, b), ring), f + 0.01 < front - 0.06, (front, f, b))
				self.assertTrue(inside((f + 0.01, 0.01 - wide), ring))
			self.assertEqual((min(p[0] for p in ring), max(p[0] for p in ring)), (back, end))
			self.assertEqual(len(set(ring)), len(ring))   # no edge of no length
		self.assertTrue(inside((front - 0.07, wide - 0.01), ring))
		self.assertFalse(inside((front - 0.05, wide - 0.01), ring))
		# a door further aft than the cover leaves it whole
		with unittest.mock.patch.dict(door, opening=end + 1):
			self.assertEqual(len(self.space["gun_cover_outline"]()), 4)

	def test_an_edge_on_the_skin_lies_where_its_knots_put_it(self):
		skin, angle = self.space["skin"], self.space["clocked"]([[140.0, 6.0], [150.0, 9.0]])
		for station, buttline in ((140.0, 6.0), (145.0, 7.5), (150.0, 9.0), (130.0, 6.0), (160.0, 9.0)):
			self.assertAlmostEqual(skin(station, angle(station))[0], buttline, places=6)

	def test_a_strip_s_panels_fill_it_but_for_their_gaps(self):
		spans = self.space["panes"](35.5, 3, 0.65)
		self.assertEqual(len(spans), 3)
		self.assertAlmostEqual(spans[0][0], 0.0)
		self.assertAlmostEqual(spans[-1][1], 35.5)
		for (_, end), (start, _) in zip(spans, spans[1:]):
			self.assertAlmostEqual(start - end, 0.65)
		self.assertEqual(self.space["panes"](10.0, 1, 0.65), [(0.0, 10.0)])

	def test_a_part_s_own_colour_takes_the_greys_place_under_the_same_shade(self):
		names = ["fuselage", "gun_fairing", "antenna_seal_left"]
		entries = self.space["owned"](names)
		self.assertEqual(entries[0], -1)
		self.assertTrue(entries[1] >= 0 and entries[2] >= 0 and entries[1] != entries[2])
		# each point's paint 0.5 grey shaded to 0.4: a part's own colour is shaded alike
		points = np.array([[(456 - 127.5) * 0.0254, 0.0, 0.5]] * 3)
		colour = np.full((3, 3), 0.4, np.float32)
		self.space["tinted"](colour, points, np.tile([0.0, 0.0, 1.0], (3, 1)), entries)
		parts = FACTS["layout"]["paint"]["parts"]
		np.testing.assert_allclose(colour[0], 0.4)
		np.testing.assert_allclose(colour[1], np.array(parts["gun"]["colour"]) / 255 * 0.8, atol=1e-5)
		np.testing.assert_allclose(colour[2], np.array(parts["seal"]["colour"]) / 255 * 0.8, atol=1e-5)

	def test_the_radomes_cap_leaves_the_knob_on_its_tip_its_own_colour(self):
		cap, knob = FACTS["layout"]["paint"]["cap"], FACTS["layout"]["paint"]["parts"]["knob"]
		entries = self.space["owned"](["fuselage", "nose_tip", "fuselage", "nose_tip", "fuselage"])
		stations = [cap["station"] - 10, cap["station"] - 10, cap["station"], cap["station"], cap["station"] + 10]
		points = np.array([[(456 - s) * 0.0254, 0.0, (cap["waterline"] - 105) * 0.0254] for s in stations])
		colour = np.full((5, 3), 0.5, np.float32)
		self.space["capped"](colour, points, entries, np.full(5, 0.1 * 0.0254))
		self.space["tinted"](colour, points, np.tile([0.0, 0.0, 1.0], (5, 1)), entries)
		for got, want in zip(colour, (cap["colour"], knob["colour"], cap["seam"]["colour"], knob["colour"], [127.5] * 3)):
			np.testing.assert_allclose(got * 255, want, atol=0.1)

	def test_a_texel_the_caps_edge_crosses_takes_a_share_of_each_side(self):
		# across the sealant's aft edge, from the middle of a texel a quarter of
		# its width inside it to one as far outside
		cap = FACTS["layout"]["paint"]["cap"]
		edge = cap["station"] + cap["seam"]["width"] / 2
		points = np.array([[(456 - edge - off * 0.1) * 0.0254, 0.0, (cap["waterline"] - 105) * 0.0254] for off in (-0.6, -0.25, 0.25, 0.6)])
		colour = np.full((4, 3), 0.5, np.float32)
		self.space["capped"](colour, points, np.full(4, -1), np.full(4, 0.1 * 0.0254))
		for got, share in zip(colour, (1, 0.75, 0.25, 0)):
			np.testing.assert_allclose(got * 255, 127.5 * (1 - share) + np.array(cap["seam"]["colour"]) * share, atol=1.0)

	def test_the_soot_lies_in_the_gun_s_vents_alone_and_fades_aft(self):
		vent, to = FACTS["layout"]["gun"]["vent"], FACTS["layout"]["paint"]["parts"]["gun"]["soot"]["to"]
		stations = [vent["dark"] + 0.01, (vent["dark"] + to) / 2, to - 0.01, vent["dark"] + 0.01]
		buttlines = [5.9, 6.0, 6.3, 3.0]   # the last between the port and the vent
		points = np.array([[(456 - s) * 0.0254, side * b * 0.0254, 0.5] for side in (1, -1) for s, b in zip(stations, buttlines)])
		colour = np.full((8, 3), 0.5, np.float32)
		self.space["tinted"](colour, points, np.tile([0.0, 0.0, 1.0], (8, 1)), np.full(8, int(self.space["owned"](["gun_fairing"])[0])))
		clean, black = np.array(FACTS["layout"]["paint"]["parts"]["gun"]["colour"]) / 255, np.array(FACTS["layout"]["paint"]["gear"]["rubber"]) / 255
		for side in (colour[:4], colour[4:]):
			np.testing.assert_allclose(side[0], black, atol=0.01)
			np.testing.assert_allclose(side[1], (clean + black) / 2, atol=0.01)
			np.testing.assert_allclose(side[2], clean, atol=0.01)
			np.testing.assert_allclose(side[3], clean, atol=1e-5)


class ExitTest(unittest.TestCase):
	# How far rays from a section's centre reach in a superellipse (build.py
	# exit_distances()), without Blender: python3 -I test_build.py ExitTest.
	# A unit section whose outboard half (x > 0) has its own exponent above
	# the centre, as a nacelle's upper outboard quarter has (quarter()); a
	# superellipse of exponent n meets the diagonal at 2^(-1/n) along each axis
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "exit_distances"]
		import numpy
		space = {"np": numpy}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.exits = staticmethod(space["exit_distances"])

	def test_each_quarter_takes_its_own_exponent(self):
		diagonal = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
		directions = [(x / math.sqrt(2), y / math.sqrt(2)) for x, y in diagonal]
		got = self.exits((0.0, 0.0), ({"in": 1.0, "out": 1.0, "sign": 1}, 1.0, 1.0), {"in": 2.0, "out": (4.0, 2.0)}, (0.0, 0.0), directions, reach=2.0)
		want = [math.sqrt(2) * 2 ** (-1 / n) for n in (4.0, 2.0, 2.0, 2.0)]
		for g, w in zip(got, want):
			self.assertAlmostEqual(g, w, delta=2.0 / 960)

	def test_a_plain_exponent_in_and_out_is_as_before(self):
		directions = [(math.cos(t), math.sin(t)) for t in (0.3, 1.2, 2.5, 4.0)]
		plain = self.exits((0.0, 0.0), ({"in": 1.0, "out": 1.0, "sign": 1}, 1.0, 1.0), {"in": 2.3, "out": 2.3}, (0.0, 0.0), directions, reach=2.0)
		paired = self.exits((0.0, 0.0), ({"in": 1.0, "out": 1.0, "sign": 1}, 1.0, 1.0), {"in": 2.3, "out": (2.3, 2.3)}, (0.0, 0.0), directions, reach=2.0)
		self.assertEqual(plain, paired)

	def test_a_reach_lies_on_the_boundary_between_samples(self):
		# a circle of radius 10.06 sampled every 1/8 in (reach 120): each ray
		# reaches its rim, not the last sample inside it (10.0)
		directions = [(math.cos(t), math.sin(t)) for t in (0.0, 0.7, 1.9, 3.3, 5.1)]
		for r in self.exits((0.0, 0.0), (10.06, 10.06), 2.0, (0.0, 0.0), directions):
			self.assertAlmostEqual(r, 10.06, delta=0.002)

	def test_a_reach_grows_with_its_part_by_less_than_a_sample(self):
		# a superellipse growing by 0.01 in at a time, its exponent with it,
		# seen along a ray from off its centre (as the body's centre sees a
		# nacelle): every step moves the reach, none by a whole sample
		ray = [(math.sin(1.25), math.cos(1.25))]
		reaches = [self.exits((22.7, 105.4), (20.0 + k * 0.01, 18.0, 26.0), 3.9 + k * 0.002, (0.0, 103.0), ray)[0] for k in range(30)]
		steps = [b - a for a, b in zip(reaches, reaches[1:])]
		self.assertTrue(all(0.0 < s < 0.03 for s in steps), steps)


class WalledTest(unittest.TestCase):
	# The V's walls behind the speedbrake (build.py walled()), without
	# Blender: python3 -I test_build.py WalledTest. A half section from the
	# top's centreline: a level floor to x 2, a groove 2.5 in deep beside it,
	# and the nacelle's wall rising to its top at x 9
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "walled"]
		space = {"math": math}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		cls.walled = staticmethod(space["walled"])

	ring = [(0.0, 10.0), (1.0, 10.0), (2.0, 10.0), (2.2, 9.0), (2.5, 8.0), (3.0, 7.5), (3.5, 8.5), (4.0, 10.0), (5.0, 12.0), (6.0, 13.5), (7.0, 14.5), (8.0, 15.0), (9.0, 15.2), (10.0, 15.1)]

	def on(self, p, a, b):
		# p's offset off the line through a and b
		return ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.hypot(b[0] - a[0], b[1] - a[1])

	def test_the_walls_run_straight_from_the_floors_edge_to_the_top(self):
		out = self.walled(self.ring, (0.0, 0.0), 10.0, 1.0, 0.0)
		self.assertEqual(out[:3], self.ring[:3])   # the floor as it was
		self.assertEqual(out[10:], self.ring[10:])   # the top from where the wall touches it
		for k in range(3, 10):
			self.assertAlmostEqual(self.on(out[k], (2.0, 10.0), (7.0, 14.5)), 0.0, places=9)
			# each sample moved out along its own ray from the centre
			self.assertAlmostEqual(out[k][0] * self.ring[k][1] - out[k][1] * self.ring[k][0], 0.0, places=9)
			self.assertGreater(math.hypot(*out[k]), math.hypot(*self.ring[k]))

	def test_level_carries_the_floor_across_to_the_nacelle(self):
		out = self.walled(self.ring, (0.0, 0.0), 10.0, 1.0, 1.0)
		for k in range(3, 7):
			self.assertAlmostEqual(out[k][1], 10.0, places=9)
		self.assertEqual(out[7:], self.ring[7:])   # the nacelle's own side from the floor's height

	def test_weight_eases_it_in(self):
		self.assertEqual(self.walled(self.ring, (0.0, 0.0), 10.0, 0.0, 0.0), self.ring)
		full, half = self.walled(self.ring, (0.0, 0.0), 10.0, 1.0, 0.0), self.walled(self.ring, (0.0, 0.0), 10.0, 0.5, 0.0)
		for k in range(3, 10):
			self.assertAlmostEqual(half[k][0], (full[k][0] + self.ring[k][0]) / 2, places=9)
			self.assertAlmostEqual(half[k][1], (full[k][1] + self.ring[k][1]) / 2, places=9)

	def test_a_top_level_to_the_nacelle_is_left_alone(self):
		flat = [(x * 0.5, 10.0) for x in range(21)]
		self.assertEqual(self.walled(flat, (0.0, 0.0), 10.0, 1.0, 0.0), flat)


class GroovedTest(unittest.TestCase):
	# The groove between the nacelles (build.py grooved()), without Blender:
	# python3 -I test_build.py GroovedTest. A half section from the top
	# round to the keel, as union_ring() walks it: over the nacelle's top and
	# down its outer side from its centre (WL 100) to its lowest point at x 24
	# (WL 74), up its inner flank into a V with the body at x 12 (WL 84), and
	# along the body's bottom to the keel (WL 82); the belly's centreline at
	# WL 80
	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("grooved", "ease")]
		import numpy
		cls.space = {"np": numpy, "math": math, "LAYOUT": {"groove": {"fade": [440.0, 452.0, 619.0, 692.0]}},
			"nacelle_at": lambda station: (24.0, 100.0, 18.0, 20.0, 26.0), "belly": lambda station: 80.0}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), cls.space)

	def section(self):
		top = [(0.0, 125.0), (10.0, 124.0), (20.0, 120.0), (30.0, 115.0), (38.0, 108.0)]
		outer = [(24.0 + 18.0 * math.cos(math.pi / 2 * k / 12), 100.0 - 26.0 * math.sin(math.pi / 2 * k / 12)) for k in range(13)]   # to (24, 74)
		flank = [(24.0 - 12.0 * math.sin(math.pi / 2 * k / 10), 74.0 + 10.0 * (1 - math.cos(math.pi / 2 * k / 10))) for k in range(1, 11)]   # to (12, 84)
		bottom = [(12.0 - 1.2 * k, 84.0 - 0.2 * k) for k in range(1, 11)]   # to the keel (0, 82)
		return top + outer + flank + bottom

	def test_the_groove_runs_level_from_the_centreline_to_the_nacelles_lowest_point(self):
		ring = self.section()
		out = self.space["grooved"](500.0, ring, 0.05)
		low = [(x, y) for x, y in out if y < 100.0 and x <= 24.0]
		self.assertAlmostEqual(out[-1][1], 80.0, places=9)   # the keel on the centreline
		# monotone down to the nacelle's bottom, level at both ends, no fold
		xs = np.array([x for x, _ in low]); ys = np.array([y for _, y in low])
		order = np.argsort(xs); xs, ys = xs[order], ys[order]
		self.assertTrue((np.diff(ys) <= 1e-9).all())
		slopes = np.diff(ys) / np.maximum(np.diff(xs), 1e-9)
		self.assertLess(abs(slopes[0]), 0.1)
		self.assertLess(abs(slopes[-1]), 0.15)
		self.assertLess(float(np.abs(np.diff(slopes)).max()), 0.2)

	def test_the_outline_above_the_nacelles_centre_and_outboard_is_left_alone(self):
		ring = self.section()
		out = self.space["grooved"](500.0, ring, 0.05)
		for (x, y), (u, v) in zip(ring, out):
			if y >= 100.0 or x >= 24.0:
				self.assertEqual((x, y), (u, v))

	def test_it_eases_in_from_join(self):
		ring = self.section()
		self.assertEqual(self.space["grooved"](440.0, ring, 0.05), ring)
		full, half = self.space["grooved"](500.0, ring, 0.05), self.space["grooved"](446.0, ring, 0.05)
		for (x, y), (u, v), (a, b) in zip(ring, half, full):
			self.assertAlmostEqual(v, y + (b - y) * 0.5, places=9)


class StraightTest(unittest.TestCase):
	# A face with a straight corner (build.py mend(), in Blender): a cut's
	# point on an edge of a face the cut did not reach. Split into triangles as
	# the hidden-face cull splits it (a quad across its first corner's
	# diagonal), such a face can lay a triangle of no area along the edge;
	# mended first, none is, and every triangle stays inside the face's
	# outline, its area the face's
	SCRIPT = """
import bmesh, json, sys
from mathutils import Vector
exec(sys.argv[sys.argv.index("--") + 1])

def faces(corners, polygons, fix):
	bm = bmesh.new()
	vs = [bm.verts.new(Vector(c)) for c in corners]
	for p in polygons:
		bm.faces.new([vs[i] for i in p])
	made = list(mend(bm)) if fix else [0, 0]
	bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="FIXED")
	areas = sorted(f.calc_area() for f in bm.faces)
	bm.free()
	return made, areas

# the shoelace area of faces in the z = 0 plane
def area(corners, polygons):
	total = 0
	for p in polygons:
		c = [corners[i] for i in p]
		total += abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, c[1:] + c[:1]))) / 2
	return total

# a quad: a triangle with a cut's point on its edge from its third corner back
# to its first; a pentagon with two such points on that edge; a concave cap
# (a U whose left leg stands taller), its straight corner's furthest corner
# across the notch; and the keel's front cap (FS 589), a 0.5 by 1 in
# rectangle whose bottom edge carries points 0.0167 in apart, each one face;
# and a strip of triangles with one of no area along its edge, its longest
# side on the boundary (no turn of an edge can take it out), metres
I = 0.0254
quad = [(0, 0, 0), (0.05, 0.15, 0), (0.05, 0, 0), (0.015, 0, 0)]
pentagon = [(0, 0, 0), (0.05, 0.15, 0), (0.05, 0, 0), (0.033, 0, 0), (0.015, 0, 0)]
cap = [(x * 0.01, y * 0.01, 0) for x, y in ((0, 0), (2.5, 0), (3, 0), (3, 2), (2, 2), (2, 1), (1, 1), (1, 3), (0, 3))]
keel = [(b * I, 0, 0) for b in (-0.25, -0.1667, -0.15, -0.1, 0, 0.1, 0.15, 0.1667, 0.25)] + [(0.25 * I, I, 0), (-0.25 * I, I, 0)]
edge = ([(0, 0, 0), (0.004, 0, 0), (0.01, 0, 0), (0.01, 0.01, 0), (0, 0.01, 0)], [(2, 1, 0), (0, 1, 4), (1, 2, 3), (1, 3, 4)])
shapes = {name: (c, [list(range(len(c)))]) for name, c in (("quad", quad), ("pentagon", pentagon), ("cap", cap), ("keel", keel))}
shapes["edge"] = edge
print("result " + json.dumps({name: [faces(c, p, fix) for fix in (False, True)] + [area(c, p)] for name, (c, p) in shapes.items()}))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("straight", "mend")]
		source = "import bmesh, math\nINCH = 0.0254\n" + ast.unparse(ast.Module(body=found, type_ignores=[]))
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "straight.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", source], capture_output=True, text=True)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout + run.stderr)
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_a_straight_corner_lays_a_triangle_of_no_area_unless_mended(self):
		self.assertLess(self.result["quad"][0][1][0], 1e-12)   # the cull's split, unmended: a triangle of no area
		# and mended, none, the triangles' areas the face's: none folded outside
		# its outline (the cap's furthest corner lies across its notch)
		least = (0.001 * 0.0254) ** 2
		self.assertLess(self.result["edge"][0][1][0], least)
		for name in ("quad", "pentagon", "cap", "keel", "edge"):
			_, (made, fixed), whole = self.result[name]
			# a face split, or the edge's flat triangle dissolved
			self.assertGreater(made[0] if name == "edge" else made[1], 0, name)
			self.assertGreater(fixed[0], least, name)   # every triangle with its area
			self.assertAlmostEqual(sum(fixed) / whole, 1.0, places=6, msg=name)   # single precision


class TidyTest(unittest.TestCase):
	# tidy() (build.py, in Blender) turns a closed island outward by the volume
	# it encloses, whichever way Blender's own turn guessed: here the guess
	# leaves every face as given, as it left the right LEX wholly inward. A
	# closed box given inward comes out outward; one given outward stays so;
	# an open box (one end missing) is left as given, having no inside to
	# judge by; all three far from the origin, as a part's faces lie
	SCRIPT = """
import bmesh as real, bpy, json, math, sys
from types import SimpleNamespace
from mathutils import Vector
exec(sys.argv[sys.argv.index("--") + 1])
bmesh = SimpleNamespace(new=real.new, ops=SimpleNamespace(remove_doubles=real.ops.remove_doubles, reverse_faces=real.ops.reverse_faces, recalc_face_normals=lambda bm, faces: None))

def box(x, inward, open_=False):
	lo, hi = (x, 0.0, 0.0), (x + 0.3, 0.05, 0.08)
	corners = [(a, b, c) for a in (lo[0], hi[0]) for b in (lo[1], hi[1]) for c in (lo[2], hi[2])]
	quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]   # outward
	quads = quads[1:] if open_ else quads
	return corners, [q[::-1] for q in quads] if inward else quads

def volume(data):
	total = 0.0
	for p in data.polygons:
		c = [Vector(data.vertices[i].co) for i in p.vertices]
		total += sum(c[0].dot(c[i].cross(c[i + 1])) for i in range(1, len(c) - 1)) / 6
	return total

out = {}
for name, (x, inward, open_) in {"inward": (40.0, True, False), "outward": (41.0, False, False), "open": (42.0, True, True)}.items():
	corners, faces = box(x, inward, open_)
	data = bpy.data.meshes.new(name)
	data.from_pydata(corners, [], faces)
	given = volume(data)
	tidy(data)
	out[name] = [given, volume(data)]
print("result " + json.dumps(out))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("tidy", "sealed", "enclosure")]
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "tidy.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", ast.unparse(ast.Module(body=found, type_ignores=[]))], capture_output=True, text=True, timeout=600)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_a_closed_island_given_inward_comes_out_outward(self):
		given, tidied = self.result["inward"]
		self.assertLess(given, 0)
		self.assertAlmostEqual(tidied / (0.3 * 0.05 * 0.08), 1.0, places=5)   # single precision

	def test_a_closed_island_given_outward_stays_outward(self):
		given, tidied = self.result["outward"]
		self.assertAlmostEqual(given, tidied, places=9)
		self.assertGreater(tidied, 0)

	def test_an_open_island_is_left_as_given(self):
		given, tidied = self.result["open"]
		self.assertAlmostEqual(given, tidied, places=9)


class DoubledTest(unittest.TestCase):
	# doubled() (build.py, in Blender) settles faces on the same corners, cut
	# into triangles as the cull cuts them, before the glTF exporter drops one
	# of each pair whichever way it faces; validated() fails the build on a
	# mesh the exporter would change. Two boxes merged across the face they
	# share lose the wall whole; a box whose end is capped twice, back to
	# back, keeps the outward cap; a fold off an edge goes whole; a face's copy
	# the same way round goes. Each comes out closed and turned outward
	SCRIPT = """
import bmesh, bpy, json, sys
from mathutils import Vector
exec(sys.argv[sys.argv.index("--") + 1])

QUADS = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]   # outward; 0 the low end, 1 the high

def corners(x0, x1):
	return [(a, b, c) for a in (x0, x1) for b in (0.0, 1.0) for c in (0.0, 1.0)]

def solid(faces):
	# faces as lists of corner coordinates, corners at one place shared, laid
	# as the build lays a part (bmesh refuses a face on another's corners)
	at = {}
	for f in faces:
		for c in f:
			at.setdefault(c, len(at))
	data = bpy.data.meshes.new("given")
	data.from_pydata(list(at), [], [[at[c] for c in f] for f in faces])
	bm = bmesh.new()
	bm.from_mesh(data)
	bpy.data.meshes.remove(data)
	bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="FIXED")
	return bm

def box(x0, x1):
	c = corners(x0, x1)
	return [[c[i] for i in q] for q in QUADS]

def measure(bm):
	volume = sum(f.verts[0].co.dot(f.verts[1].co.cross(f.verts[2].co)) for f in bm.faces) / 6
	return {"triangles": len(bm.faces), "open": sum(1 for e in bm.edges if len(e.link_faces) == 1),
		"crowded": sum(1 for e in bm.edges if len(e.link_faces) > 2), "volume": volume}

def exported(bm):
	# would the exporter's validate() change it, as built
	data = bpy.data.meshes.new("part")
	bm.to_mesh(data)
	obj = bpy.data.objects.new("part", data)
	bpy.context.scene.collection.objects.link(obj)
	try:
		validated()
		refused = False
	except SystemExit:
		refused = True
	bpy.data.objects.remove(obj)
	return refused

cap = box(0.0, 1.0)[1]
cases = {
	"wall": box(0.0, 1.0) + box(1.0, 2.0),
	# turned from the same corner, so the cull splits both on one diagonal, as
	# the doubled caps the build makes come out
	"cap": box(0.0, 1.0) + [cap[:1] + cap[:0:-1]],
	"fold": box(0.0, 1.0) + [[(0.0, 0.0, 1.0), (1.0, 0.0, 1.0), (0.5, 0.0, 2.0)], [(0.5, 0.0, 2.0), (1.0, 0.0, 1.0), (0.0, 0.0, 1.0)]],
	"copy": box(0.0, 1.0) + [box(0.0, 1.0)[3]],
}
out = {}
for name, faces in cases.items():
	bm = solid(faces)
	before, refused = measure(bm), exported(bm)
	removed = doubled(bm)
	out[name] = {"before": before, "refused": refused, "removed": removed, "after": measure(bm), "passed": not exported(bm)}
	bm.free()
print("result " + json.dumps(out))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("doubled", "validated")]
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "doubled.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", ast.unparse(ast.Module(body=found, type_ignores=[]))], capture_output=True, text=True, timeout=600)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_the_exporter_would_change_each_as_built(self):
		for name, r in self.result.items():
			self.assertTrue(r["refused"], name)
			self.assertGreater(r["before"]["crowded"], 0, name)

	def test_each_comes_out_closed_outward_and_as_the_exporter_takes_it(self):
		volumes = {"wall": 2.0, "cap": 1.0, "fold": 1.0, "copy": 1.0}
		for name, r in self.result.items():
			self.assertEqual(r["after"]["open"], 0, name)
			self.assertEqual(r["after"]["crowded"], 0, name)
			self.assertAlmostEqual(r["after"]["volume"], volumes[name], places=5, msg=name)
			self.assertTrue(r["passed"], name)

	def test_a_wall_between_merged_pieces_goes_whole(self):
		r = self.result["wall"]
		self.assertEqual(r["removed"], 4)
		self.assertEqual(r["after"]["triangles"], 20)

	def test_a_doubled_cap_keeps_one_face_and_a_fold_or_copy_none(self):
		self.assertEqual(self.result["cap"]["removed"], 2)
		self.assertEqual(self.result["fold"]["removed"], 2)
		self.assertEqual(self.result["copy"]["removed"], 2)
		for name in ("cap", "fold", "copy"):
			self.assertEqual(self.result[name]["after"]["triangles"], 12, name)


class DeepDoorTest(unittest.TestCase):
	# A deep door's inner face (cut(): ways_in(), drawn_in()): a skin bent
	# sharply between two close corners, laid deeper than the bend's radius,
	# turned one inner face over; and the inner face stands DRAWN in from the
	# outline's sides, but those along a seam with another panel
	SCRIPT = """
import bmesh, bpy, json, math, sys
from mathutils import Vector
INCH = 0.0254
exec(sys.argv[sys.argv.index("--") + 1])

def skin(rows):
	# strips a foot long (x) through rows of (y, z), inches, faces down
	bm = bmesh.new()
	lines = [[bm.verts.new(Vector((x, y, z)) * INCH) for x in (0.0, 12.0)] for y, z in rows]
	for (a, b), (c, d) in zip(lines, lines[1:]):
		bm.faces.new((a, c, b)); bm.faces.new((b, c, d))
	bm.normal_update()
	return bm

def over(bm, ways, depth):
	# the inner copies turned over
	count = 0
	for f in bm.faces:
		a, b, c = (v.co - ways[v] * depth for v in f.verts)
		count += (b - a).cross(c - a).dot(f.normal) <= 0
	return count

out = {}
bent = skin([(0, 0), (6, 0), (6.1, 0.1), (6.1, 6)])
plain = {v: v.normal.copy() for v in bent.verts}
out["before"], ways = over(bent, plain, 1.2 * INCH), ways_in(bent, 1.2 * INCH)
out["after"] = over(bent, ways, 1.2 * INCH)
thin = ways_in(bent, 0.01 * INCH)
out["thin"] = max((thin[v] - v.normal).length for v in bent.verts)
flat = skin([(0, 0), (6, 0), (12, 0)])
ways = ways_in(flat, 1.2 * INCH)
corner = lambda x, y: Vector((x, y, 0)) * INCH
drawn_in(flat, ways, [(corner(0, 0), corner(12, 0)), (corner(12, 0), corner(12, 12)), (corner(0, 12), corner(0, 0))], 1.2 * INCH)
inner = [(v.co - ways[v] * 1.2 * INCH) / INCH for v in flat.verts]
out["drawn"] = [[min(p[i] for p in inner), max(p[i] for p in inner)] for i in range(3)]
# and with points close by a corner, on its sides and within them
near = bmesh.new()
rows = [[near.verts.new(Vector((x, y, 0)) * INCH) for x in (0.0, 0.05, 0.15, 6.0, 12.0)] for y in (0.0, 0.04, 0.12, 6.0, 12.0)]
for low, high in zip(rows, rows[1:]):
	for k in range(4):
		near.faces.new((low[k], high[k], low[k + 1])); near.faces.new((low[k + 1], high[k], high[k + 1]))
near.normal_update()
ways = ways_in(near, 1.2 * INCH)
drawn_in(near, ways, [(corner(0, 0), corner(12, 0)), (corner(12, 0), corner(12, 12)), (corner(0, 12), corner(0, 0))], 1.2 * INCH)
out["near"] = over(near, ways, 1.2 * INCH)
# and on a skin that climbs 45 deg from the side
steep = skin([(0, 0), (3, 3), (6, 6)])
sloped = ways_in(steep, 1.2 * INCH)
drawn_in(steep, sloped, [(corner(0, 0), corner(12, 0))], 1.2 * INCH)
out["steep"] = sorted({round(-1.2 * sloped[v].dot(v.normal), 4) for v in steep.verts})
inner = [(v.co - ways[v] * 1.2 * INCH) / INCH for v in near.verts]
out["cornered"] = [min(p.x for p in inner), min(p.y for p in inner)]
out["seams"] = [seam_along([((1.0, 2.0), (5.0, 2.0))], *side) for side in (((5.0, 2.0), (1.0, 2.0)), ((1.0, 2.0), (1.0, 4.0)))]
print("result " + json.dumps(out))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("ways_in", "drawn_in", "seam_along") or isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("DRAWN", "ROOM")]
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "deep.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", ast.unparse(ast.Module(body=found, type_ignores=[]))], capture_output=True, text=True, timeout=600)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_no_inner_face_turns_over(self):
		self.assertGreater(self.result["before"], 0)
		self.assertEqual(self.result["after"], 0)

	def test_a_thin_panel_goes_in_along_its_normals(self):
		self.assertLess(self.result["thin"], 1e-6)

	def test_the_inner_face_stands_in_from_the_sides_but_a_seam(self):
		# in from both ends and the near side, out to the far side, its seam
		(x0, x1), (y0, y1), (z0, z1) = self.result["drawn"]
		for value, want in ((x0, 0.2), (x1, 11.8), (y0, 0.2), (y1, 12.0), (abs(z0), 1.2), (abs(z1), 1.2)):
			self.assertAlmostEqual(value, want, places=4)
		self.assertEqual(self.result["seams"], [True, False])

	def test_a_sloping_panel_is_drawn_in_along_its_skin(self):
		self.assertEqual(len(self.result["steep"]), 1)
		self.assertAlmostEqual(self.result["steep"][0], -1.2, places=3)

	def test_points_beside_a_corner_keep_their_order(self):
		self.assertEqual(self.result["near"], 0)
		for value in self.result["cornered"]:
			self.assertAlmostEqual(value, 0.2, places=4)


class BakingTest(unittest.TestCase):
	# The parts joined into one copy for Cycles to bake (build.py baking()):
	# two quads, each on its own half of a 32-texel atlas with a face
	# attribute of its own, one under a joint turned a quarter turn and moved,
	# as a posed part stands, beside a mesh left out
	SCRIPT = """
import bpy, json, math, sys
import numpy as np
from contextlib import contextmanager
exec(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
material = bpy.data.materials.new("paint")
material.use_nodes = True
nodes, links = material.node_tree.nodes, material.node_tree.links
image = bpy.data.images.new("atlas", 32, 32, alpha=False, float_buffer=True)
target = nodes.new("ShaderNodeTexImage")
target.image = image
nodes.active = target

def part(name, left, value, parent=None):
	mesh = bpy.data.meshes.new(name)
	mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
	layer = mesh.uv_layers.new(name="UVMap")
	for loop, uv in zip(layer.data, ((left, 0), (left + 0.5, 0), (left + 0.5, 1), (left, 1))):
		loop.uv = uv
	mesh.attributes.new("kind", "FLOAT", "FACE").data.foreach_set("value", [value])
	mesh.materials.append(material)
	o = bpy.data.objects.new(name, mesh)
	scene.collection.objects.link(o)
	o.parent = parent
	return o
joint = bpy.data.objects.new("joint", None)
scene.collection.objects.link(joint)
joint.location, joint.rotation_euler = (2, 3, 4), (0, 0, math.pi / 2)
a, b, other = part("a", 0.0, 0.25), part("b", 0.5, 0.75, joint), part("other", 0.0, 0.5)
bpy.context.view_layer.update()
placed = lambda o: [[round(c, 5) for c in o.matrix_world @ v.co] for v in o.data.vertices]
scene.render.engine = "CYCLES"
scene.cycles.samples, scene.cycles.device = 1, "CPU"
with baking([a, b]) as whole:
	inside = {"objects": sorted(o.name for o in scene.objects), "faces": len(whole.data.polygons),
		"vertices": sorted(placed(whole)), "expected": sorted(placed(a) + placed(b)),
		"uvs": sorted([round(c, 5) for c in loop.uv] for loop in whole.data.uv_layers["UVMap"].data),
		"kind": sorted(round(d.value, 5) for d in whole.data.attributes["kind"].data),
		"hidden": [a.hide_render, b.hide_render, other.hide_render],
		"selected": sorted(o.name for o in bpy.context.selected_objects) == [whole.name], "active": bpy.context.view_layer.objects.active == whole}
	# the attribute emitted by a node made after the copy, as bakes() does
	kind = nodes.new("ShaderNodeAttribute")
	kind.attribute_type, kind.attribute_name = "GEOMETRY", "kind"
	emission = nodes.new("ShaderNodeEmission")
	links.new(kind.outputs["Fac"], emission.inputs["Color"])
	links.new(emission.outputs["Emission"], nodes["Material Output"].inputs["Surface"])
	bpy.ops.object.bake(type="EMIT", use_clear=True, margin=0)
pixels = np.array(image.pixels[:]).reshape(32, 32, 4)
after = {"objects": sorted(o.name for o in scene.objects), "meshes": sorted(m.name for m in bpy.data.meshes),
	"hidden": [a.hide_render, b.hide_render, other.hide_render], "selected": sorted(o.name for o in bpy.context.selected_objects),
	"baked": [round(float(pixels[16, 8, 0]), 4), round(float(pixels[16, 24, 0]), 4)]}
print("result " + json.dumps({"inside": inside, "after": after}))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "baking"]
		source = ast.unparse(ast.Module(body=found, type_ignores=[]))
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "baking.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", source], capture_output=True, text=True, timeout=600)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_the_copy_holds_every_face_where_it_stands_with_its_uvs_and_attributes(self):
		inside = self.result["inside"]
		self.assertEqual(inside["faces"], 2)
		self.assertEqual(inside["vertices"], inside["expected"])
		self.assertEqual(inside["uvs"], sorted([[0, 0], [0.5, 0], [0.5, 1], [0, 1], [0.5, 0], [1, 0], [1, 1], [0.5, 1]]))
		self.assertEqual(inside["kind"], [0.25, 0.75])
		self.assertTrue(inside["selected"] and inside["active"])

	def test_the_parts_stand_hidden_from_the_render_while_the_copy_bakes(self):
		# coincident with the copy, they would shade it
		self.assertEqual(self.result["inside"]["hidden"], [True, True, False])

	def test_it_bakes_each_part_into_its_own_texels(self):
		self.assertEqual(self.result["after"]["baked"], [0.25, 0.75])

	def test_it_leaves_the_scene_as_it_found_it(self):
		after = self.result["after"]
		self.assertEqual(after["objects"], ["a", "b", "joint", "other"])
		self.assertEqual(after["meshes"], ["a", "b", "other"])
		self.assertEqual(after["hidden"], [False, False, False])
		self.assertEqual(after["selected"], ["a", "b"])


class OcclusionTest(unittest.TestCase):
	# The ambient occlusion cast at a lent texel (build.py occlusion()), at a
	# point facing up: under an open sky with a floor 5 m below; lying on a
	# floor; under a roof a metre up; under the roof with a round hole a metre
	# across straight overhead, which passes half the sky's cosine weight (a
	# hole of half-angle a passes sin² a: 0.29 spread evenly over the
	# hemisphere); and under the roof with a reach short of it
	SCRIPT = """
import json, math, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
exec(sys.argv[sys.argv.index("--") + 1])
big = 1000.0
plane = lambda z: BVHTree.FromPolygons([(-big, -big, z), (big, -big, z), (big, big, z), (-big, big, z)], [(0, 1, 2, 3)])
ring = [(math.cos(2 * math.pi * k / 256), math.sin(2 * math.pi * k / 256), 1.0) for k in range(256)]
holed = BVHTree.FromPolygons(ring + [(big * x, big * y, 1.0) for x, y, _ in ring], [(k, (k + 1) % 256, 256 + (k + 1) % 256, 256 + k) for k in range(256)])
point, up = np.array([[0.0, 0.0, 0.0]]), np.array([[0.0, 0.0, 1.0]])
cast = lambda tree, reach=1e4: float(occlusion(tree, point, up, reach)[0])
print("result " + json.dumps({"open": cast(plane(-5.0)), "floor": cast(plane(0.0)), "roof": cast(plane(1.0)), "hole": cast(holed), "reach": cast(plane(1.0), 0.5)}))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "occlusion"]
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "occlusion.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", ast.unparse(ast.Module(body=found, type_ignores=[]))], capture_output=True, text=True, timeout=600)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_an_open_sky_is_unoccluded_and_a_roof_hides_it_all(self):
		self.assertEqual(self.result["open"], 1.0)
		self.assertEqual(self.result["roof"], 0.0)

	def test_a_point_on_a_face_is_not_shaded_by_that_face(self):
		self.assertEqual(self.result["floor"], 1.0)

	def test_a_hole_overhead_passes_its_share_of_the_cosine_weighted_sky(self):
		self.assertAlmostEqual(self.result["hole"], 0.5, delta=0.03)

	def test_a_roof_beyond_the_reach_hides_nothing(self):
		self.assertEqual(self.result["reach"], 1.0)


class SeatTest(unittest.TestCase):
	# A cut panel's open edge put back on its plan outline (build.py seat()):
	# a unit square panel on the skin z = 0.1 y², a 4 by 4 grid of quads,
	# its corner at (0, 1) pulled 0.02 in along one side and the edge's
	# vertex at (0.5, 0) pulled 0.01 off it, as the cut's cleanup leaves
	# them, one at (1, 0.5) pulled 0.08 off, past the reach of 0.05, and an
	# inside vertex moved to 0.03 from the edge, which is no edge's own
	SCRIPT = """
import json, math, sys
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
exec(sys.argv[sys.argv.index("--") + 1])
z = lambda x, y: 0.1 * y * y
skin = bmesh.new()
n = 40
grid = [[skin.verts.new((-0.5 + 2 * i / n, -0.5 + 2 * j / n, z(-0.5 + 2 * i / n, -0.5 + 2 * j / n))) for j in range(n + 1)] for i in range(n + 1)]
for i in range(n):
	for j in range(n):
		skin.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
surface = BVHTree.FromBMesh(skin)
bm = bmesh.new()
verts = {(i, j): bm.verts.new((i / 4, j / 4, z(i / 4, j / 4))) for i in range(5) for j in range(5)}
for i in range(4):
	for j in range(4):
		bm.faces.new((verts[i, j], verts[i + 1, j], verts[i + 1, j + 1], verts[i, j + 1]))
verts[0, 4].co = Vector((0.0, 0.98, z(0.0, 0.98)))
verts[2, 0].co = Vector((0.5, 0.01, z(0.5, 0.01)))
verts[4, 2].co = Vector((0.92, 0.5, z(0.92, 0.5)))
verts[1, 1].co = Vector((0.25, 0.03, z(0.25, 0.03)))
moved = seat(bm, [(0, 0), (1, 0), (1, 1), (0, 1)], surface, Vector((0, 0, 1)), 0.05)
at = lambda k: list(verts[k].co)
print("result " + json.dumps({"moved": moved, "corner": at((0, 4)), "edge": at((2, 0)), "far": at((4, 2)), "inside": at((1, 1)), "other": at((4, 4))}))
"""

	@classmethod
	def setUpClass(cls):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "seat"]
		with tempfile.TemporaryDirectory() as d:
			script = Path(d) / "seat.py"
			script.write_text(cls.SCRIPT)
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(script), "--", ast.unparse(ast.Module(body=found, type_ignores=[]))], capture_output=True, text=True, timeout=600)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		cls.result = json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])

	def test_a_corner_pulled_in_goes_back_to_the_outline_s_corner_on_the_skin(self):
		for got, want in zip(self.result["corner"], (0.0, 1.0, 0.1)):
			self.assertAlmostEqual(got, want, places=6)

	def test_an_edge_s_vertex_pulled_off_goes_back_onto_the_edge_on_the_skin(self):
		for got, want in zip(self.result["edge"], (0.5, 0.0, 0.0)):
			self.assertAlmostEqual(got, want, places=6)

	def test_a_vertex_past_the_reach_and_one_inside_stay_where_they_are(self):
		for got, want in zip(self.result["far"], (0.92, 0.5, 0.025)):
			self.assertAlmostEqual(got, want, places=6)
		for got, want in zip(self.result["inside"], (0.25, 0.03, 0.1 * 0.03 * 0.03)):
			self.assertAlmostEqual(got, want, places=6)
		for got, want in zip(self.result["other"], (1.0, 1.0, 0.1)):
			self.assertAlmostEqual(got, want, places=6)
		self.assertEqual(self.result["moved"], 2)


# Runs all of build.py inside Blender but its last line, main(), and gives a
# script boxes to call its functions on; "result" and JSON is what comes back
LOADED = """
import ast, json, sys
__file__, FOLDER = sys.argv[sys.argv.index("--") + 1 :][:2]
body = ast.parse(open(__file__).read()).body
if ast.unparse(body[-1]) != "main()":
	raise SystemExit("build.py does not end by calling main()")
exec(compile(ast.Module(body=body[:-1], type_ignores=[]), __file__, "exec"))
SIDES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]

def boxes(*places):
	# boxes each from a low to a high corner, [FS, WL, BL], as one mesh
	vertices, faces = [], []
	for corners in places:
		faces += [tuple(len(vertices) + i for i in side) for side in SIDES]
		vertices += [at(*(corners[(i >> (2 - k)) & 1][k] for k in range(3))) for i in range(8)]
	return vertices, faces

def placed(p):
	# a point's FS, WL and BL
	return [456 - p[0] / INCH, 105 + p[2] / INCH, -p[1] / INCH]

bpy.ops.wm.read_factory_settings(use_empty=True)
"""


def loaded(script, change=None):
	# What `script` prints as its result after LOADED, the facts changed in
	# place by `change`
	with tempfile.TemporaryDirectory() as d:
		(Path(d) / "script.py").write_text(LOADED + script)
		(Path(d) / "facts.json").write_text(json.dumps(changed(change or (lambda layout: None))))
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(Path(d) / "script.py"), "--",
			str(HERE / "build.py"), d, "--facts", str(Path(d) / "facts.json")], capture_output=True, text=True, timeout=900)
	if run.returncode or "Traceback" in run.stdout + run.stderr:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return json.loads(re.search(r"^result (.*)$", run.stdout, re.M)[1])


class LaunchTest(unittest.TestCase):
	# The launch bar (launch_bar(), layout.gear legs nose bar) laid level,
	# its pivot at FS 300, WL 100 and its cross-head 25 in ahead: each face's
	# corners as inches back from the cross-head's axis, up and to starboard
	SCRIPT = """
bar = {"depth": [[1.0, 2.0], [24.0, 2.6]], "width": [[1.0, 1.8], [25.0, 3.0]], "flange": 0.35, "recess": {"from": 1.5, "to": 22.0, "deep": 0.55}, "head": [2.0, 4.0], "bore": 0.8,
	"tongue": [[1.6, 2.0, 1.2], [0.3, 3.4, 1.9], [-0.5, 3.4, 1.8]], "boss": {"at": 20.0, "diameter": 1.0, "out": 0.5}, "band": [4.0, 9.0], "under": 6.5, "root": [3.4, 3.2]}
vertices, faces, finishes = launch_bar(bar, Vector((300.0, 100.0)), Vector((-1.0, 0.0)), 25.0)
level = [(lambda f, w, b: [f - 275.0, w - 100.0, b])(*placed(v)) for v in vertices]
edges = {}
for f in faces:
	for a, b in zip(f, f[1:] + f[:1]):
		key = tuple(sorted((tuple(round(c, 5) for c in level[a]), tuple(round(c, 5) for c in level[b]))))
		edges[key] = edges.get(key, 0) + 1
print("result " + json.dumps({"faces": [[level[i] for i in f] for f in faces], "finishes": finishes, "odd": sum(n % 2 for n in edges.values()),
	"hanging": [dangle(bar, math.radians(s)) for s in (10, 0, -10, -45)]}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)
		cls.faces = [np.array(f) for f in cls.result["faces"]]
		cls.corners = np.concatenate(cls.faces)

	def across(self, station):
		# the bar's outline cut across at a station, [up, starboard]: where its long edges pass it
		out = []
		for f in self.faces:
			for a, b in zip(f, np.roll(f, -1, 0)):
				if (a[0] - station) * (b[0] - station) < 0:
					out.append((a + (b - a) * (station - a[0]) / (b[0] - a[0]))[1:])
		return np.unique(np.round(out, 6), axis=0)

	def test_it_is_closed(self):
		self.assertEqual(self.result["odd"], 0)

	def test_its_sides_are_recessed_between_its_flanges_and_it_tapers(self):
		for station in (3.0, 15.0):
			cut = self.across(station)
			half, wide = np.interp(station, [1, 24], [1.0, 1.3]), np.interp(station, [1, 25], [0.9, 1.5])
			np.testing.assert_allclose(cut.max(0), [half, wide], atol=0.01)
			np.testing.assert_allclose(cut.min(0), [-half, -wide], atol=0.01)
			web = cut[np.abs(cut[:, 0]) < half - 0.35 - 0.05]
			np.testing.assert_allclose([web[:, 1].min(), web[:, 1].max()], [0.55 - wide, wide - 0.55], atol=0.01)
		solid = self.across(23.0)
		self.assertAlmostEqual(np.abs(solid[:, 1]).min(), float(np.interp(23, [1, 25], [0.9, 1.5])), 2)   # past the recess, none

	def test_its_band_is_black_and_starts_later_underneath(self):
		black = [f for f, finish in zip(self.faces, self.result["finishes"]) if finish == "rubber"]
		under = [f for f in black if (f[:, 1] < -0.9).all()]
		sides = [f for f in black if not (f[:, 1] < -0.9).all()]
		np.testing.assert_allclose([min(f[:, 0].min() for f in sides), max(f[:, 0].max() for f in sides)], [4.0, 9.0], atol=1e-3)
		np.testing.assert_allclose([min(f[:, 0].min() for f in under), max(f[:, 0].max() for f in under)], [6.5, 9.0], atol=1e-3)
		# and nothing else is black there or white in it
		plain = [f for f, finish in zip(self.faces, self.result["finishes"]) if finish is None]
		self.assertFalse([f for f in plain if f[:, 0].min() > 6.4 and f[:, 0].max() < 9.1])

	def test_its_head_is_bored_through_and_a_tongue_stands_ahead(self):
		ends = self.corners[np.abs(np.abs(self.corners[:, 2]) - 2.0) < 1e-3]
		reach = np.hypot(ends[:, 0], ends[:, 1])
		np.testing.assert_allclose([reach.min(), reach.max()], [0.4, 1.0], atol=1e-3)
		self.assertAlmostEqual(self.corners[:, 0].min(), -1.6, 3)
		front = self.corners[self.corners[:, 0] < -1.5]
		np.testing.assert_allclose(np.ptp(front[:, 1:], axis=0), [1.2, 2.0], atol=1e-3)

	def test_a_pin_stands_out_of_either_side(self):
		wide = float(np.interp(20, [1, 25], [0.9, 1.5]))
		pins = self.corners[(np.abs(self.corners[:, 0] - 20) < 0.51) & (np.abs(self.corners[:, 2]) > wide + 0.1)]
		np.testing.assert_allclose([pins[:, 2].min(), pins[:, 2].max()], [-wide - 0.5, wide + 0.5], atol=1e-3)

	def test_what_hangs_lowest_is_the_round_or_the_tongue(self):
		raised, level, down, steep = self.result["hanging"]
		self.assertEqual([raised, level], [1.0, 1.0])   # the cross-head's round
		self.assertAlmostEqual(down, max(1.0, 1.6 * math.sin(math.radians(10)) + 0.6 * math.cos(math.radians(10))), 6)
		self.assertAlmostEqual(steep, (1.6 + 0.6) * math.sqrt(0.5), 6)   # the tongue's lower front corner


class VentTest(unittest.TestCase):
	# The belly's vent (vent(), layout.vent) in a belly sloping up to
	# starboard: its corners as [FS, WL, BL] and which way its faces look
	SCRIPT = """
outline = [[304.0, 4.5], [304.0, 6.1], [310.8, 6.1], [311.6, 5.3], [310.8, 4.5]]
LAYOUT["vent"] = {"outline": outline, "depth": 1.5}
plane = [at(f, 87.0 + 0.1 * b, b) for f, b in ((290, -20), (330, -20), (330, 20), (290, 20))]
built = lambda names: BVHTree.FromPolygons(plane, [(0, 1, 2, 3)])
vent()
mesh, hinge = NODES["vent_belly"].data, HINGES["vent_belly"]
print("result " + json.dumps({"corners": [placed(v.co + hinge) for v in mesh.vertices], "faces": [[list(p.vertices), [p.normal.x, p.normal.y, p.normal.z], mesh.materials[p.material_index].name] for p in mesh.polygons],
	"opening": OPENINGS["vent"], "asked": outline}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)
		cls.corners = np.array(cls.result["corners"])

	def test_the_skin_is_opened_from_below_where_the_photos_have_it(self):
		self.assertEqual(self.result["opening"], {"below": True, "pieces": [self.result["asked"]]})

	def test_its_walls_stand_just_outside_the_cut_from_the_skin_to_its_roof(self):
		over = self.corners[:, 1] - (87 + 0.1 * self.corners[:, 2])
		foot = over < 0.75
		np.testing.assert_allclose(over[foot], 0.01, atol=1e-3)
		np.testing.assert_allclose(over[~foot], 1.51, atol=1e-3)
		asked = np.array(self.result["asked"])
		for k in (0, 1):
			plan = self.corners[:, (0, 2)[k]]
			for end in (np.min, np.max):
				away = abs(end(plan) - end(asked[:, k]))
				self.assertTrue(0.01 < away <= 0.041, away)
		self.assertGreater(np.ptp(self.corners[:, 0]), np.ptp(asked[:, 0]))

	def test_its_faces_look_into_it_and_are_black(self):
		middle = self.corners.mean(0)
		roofs = 0
		for f, normal, name in self.result["faces"]:
			away = self.corners[f].mean(0) - middle
			# Blender's x runs forward, y to port, z up
			self.assertLess(np.dot([-away[0], -away[2], away[1]], normal), 0)
			roofs += normal[2] < -0.9
			self.assertEqual(name.split(".")[0], "rubber")
		self.assertEqual(roofs, 1)


class BlisterTest(unittest.TestCase):
	# A fairing on the skin (blister()) round a section leaning in the angle it is
	# measured by, so a turn one way covers more of the skin than the other, and a
	# plate laid flush on a face (flush()) by rows of its own; [FS, WL, BL]
	SCRIPT = """
forebody()
nose = [[s, *raw(s)] for s in np.arange(61.6, 110, 0.4).tolist()]
radius = lambda theta: 20 + 6 * math.sin(theta)
def on_skin(station, theta, off=0.0):
	r = radius(theta) + off
	return at(station, 100 + r * math.sin(theta), r * math.cos(theta))
surface_angle = lambda station, waterline, side: 0.0
pointed, round_ = (blister(200, 100, 1, 30, 8, 0.5, power=power) for power in (3, None))
blunt = blister(200, 100, 1, 30, 8, 0.5, power=3, aft=8)
plane = [at(f, 90, b) for f, b in ((190, -30), (210, -30), (210, 30), (190, 30))]
tree = BVHTree.FromPolygons(plane, [(0, 1, 2, 3)])
rows = [0.0, 0.05, 0.2, 0.6, 0.9, 1.0]
plate = flush(tree, [(196, 90, 5), (206, 90, 5)], 1, 4, UP, proud=0.03, across_steps=2, outline=lambda t: 1 - t / 2, close=rows)
even = flush(tree, [(196, 90, 5), (206, 90, 5)], -1, 4, UP, steps=4)
print("result " + json.dumps({**{key: [placed(v) for v in m[0]] for key, m in (("pointed", pointed), ("blunt", blunt), ("round", round_), ("plate", plate), ("even", even))}, "raw": nose}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)

	def test_it_is_as_wide_and_as_long_as_asked_on_a_section_that_changes_across_it(self):
		foot = lambda theta: np.array([200, 100 + (20 + 6 * math.sin(theta)) * math.sin(theta), (20 + 6 * math.sin(theta)) * math.cos(theta)])
		for what, length in (("pointed", 29.67), ("round", 29.1)):
			with self.subTest(what):
				points = np.array(self.result[what])
				self.assertAlmostEqual(np.ptp(points[:, 0]), length, delta=0.02)
				middle = points[np.abs(points[:, 0] - 200) < 0.01]
				reach = [np.linalg.norm(p - foot(0)) for p in (middle[middle[:, 1].argmax()], middle[middle[:, 1].argmin()])]
				np.testing.assert_allclose(reach, [4.0, 4.0], atol=0.02)

	def test_an_aft_power_of_its_own_blunts_its_aft_end_alone(self):
		pointed, blunt = (np.array(self.result[what]).reshape(13, -1, 3) for what in ("pointed", "blunt"))
		np.testing.assert_allclose(blunt[:7], pointed[:7], atol=1e-6)
		wide = [np.ptp(ring[:, 1]) for ring in blunt]
		for ring, across in zip(blunt[7:], wide[7:]):
			u = (ring[0, 0] - 200) / 15
			self.assertAlmostEqual(across / wide[6], 1 - u ** 8, delta=0.02)
		self.assertGreater(wide[10], 1.8 * np.ptp(pointed[10][:, 1]))

	def test_a_plate_lies_on_its_face_and_takes_the_rows_it_is_given(self):
		plate = np.array(self.result["plate"])
		stations = np.unique(np.round(plate[:, 0], 3))
		np.testing.assert_allclose(stations, 196 + 10 * np.array([0.0, 0.05, 0.2, 0.6, 0.9, 1.0]), atol=1e-3)
		np.testing.assert_allclose(np.unique(np.round(plate[:, 1], 3)), [89.97, 90.05], atol=1e-3)
		for share in (0.0, 0.6, 1.0):
			row = plate[np.abs(plate[:, 0] - 196 - 10 * share) < 1e-3]
			self.assertAlmostEqual(np.ptp(row[:, 2]), 4 * (1 - share / 2), 3)
		even = np.array(self.result["even"])
		np.testing.assert_allclose(np.unique(np.round(even[:, 0], 3)), [196, 198.5, 201, 203.5, 206], atol=1e-3)
		self.assertLess(even[:, 2].max(), 0)

	def test_the_radome_is_round_and_never_hollow_from_its_tip_to_the_cited_section(self):
		station, keel, height, width = np.array(self.result["raw"]).T
		ahead = station < 92
		np.testing.assert_allclose(height[ahead], 2 * width[ahead], rtol=1e-6)
		# past the blunt tip neither outline turns outward again, nor steps
		# where the cited section takes over at FS 92
		for what, radius in (("height", height / 2), ("width", width)):
			with self.subTest(what):
				grows = np.diff(radius) / np.diff(station)
				self.assertGreater(grows.min(), 0)
				turns = np.diff(grows)[station[1:-1] > 68]
				self.assertLess(turns.max(), 0.01)
				self.assertGreater(turns.min(), -0.02)


class NoseTest(unittest.TestCase):
	# The blade under the nose and its foot (nose_blade()) on a keel climbing
	# going aft, and what stands in the probe's trough (probe_lock()); [FS, WL, BL]
	SCRIPT = """
keel = lambda station: 88.0 + 0.1 * (station - 160.0)
spec = {"from": 164.0, "to": 170.0, "bottom": [164.5, 169.5, 80.0], "thickness": 0.4, "corner": 0.5, "edge": [0.8, 0.1],
	"foot": {"stations": [163.0, 164.0, 170.0, 171.0], "deep": 0.3, "half": 0.8, "bevel": 0.2}}
trough = BVHTree.FromPolygons([at(f, 117 + 0.5 * (b - 8), b) for f in (140, 160) for b in (6, 11)], [(0, 1, 3, 2)])   # rising outboard
lock = {"bracket": {"stations": [147, 151], "buttlines": [8, 9], "waterlines": [119]}, "drum": {"at": [150, 119.5, 9], "diameter": 1.2, "length": 2.0},
	"block": {"stations": [146, 147], "buttlines": [8, 10], "waterlines": [118, 119]}}
def solid(mesh):
	return {"points": [placed(v) for v in mesh[0]], "finishes": sorted({f or "" for f in mesh[2]}) if len(mesh) > 2 else [],
		"volume": sum(mesh[0][f[0]].dot(mesh[0][f[k]].cross(mesh[0][f[k + 1]])) for f in mesh[1] for k in range(1, len(f) - 1)) / 6 / INCH ** 3}
print("result " + json.dumps({"blade": [solid(m) for m in nose_blade(spec, keel)], "lock": [solid(m) for m in probe_lock(lock, trough)]}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)
		cls.blade, cls.foot = (np.array(m["points"]) for m in cls.result["blade"])

	def test_the_blade_tapers_to_its_bottom_edge_with_its_corners_round(self):
		at_ = lambda waterline: self.blade[np.abs(self.blade[:, 1] - waterline) < 1e-3]
		self.assertAlmostEqual(self.blade[:, 1].min(), 80.0, 3)
		self.assertAlmostEqual(self.blade[:, 1].max(), 89.7, 3)   # an inch inside the skin
		bottom, square = at_(80.0), at_(80.5)
		np.testing.assert_allclose([bottom[:, 0].min(), bottom[:, 0].max()], [165.0, 169.0], atol=1e-3)
		share = 0.5 / 8.7
		np.testing.assert_allclose([square[:, 0].min(), square[:, 0].max()], [164.5 - 0.5 * share, 169.5 + 0.5 * share], atol=1e-3)

	def test_the_blade_is_thinned_in_from_both_edges(self):
		ring = self.blade[np.abs(self.blade[:, 1] - 80.5) < 1e-3]
		ends = [ring[:, 0].min(), ring[:, 0].max()]
		for station, wide in ((ends[0], 0.1), (ends[0] + 0.8, 0.4), (ends[1] - 0.8, 0.4), (ends[1], 0.1)):
			self.assertAlmostEqual(np.ptp(ring[np.abs(ring[:, 0] - station) < 1e-3][:, 2]), wide, 3)

	def test_its_foot_eases_out_of_the_skin_at_either_end(self):
		for station, deep in ((163.0, 0.02), (164.0, 0.3), (170.0, 0.3), (171.0, 0.02)):
			ring = self.foot[np.abs(self.foot[:, 0] - station) < 1e-3]
			skin = 88.0 + 0.1 * (station - 160.0)
			np.testing.assert_allclose([skin - ring[:, 1].min(), ring[:, 1].max() - skin, np.ptp(ring[:, 2])], [deep, 0.4, 1.6], atol=1e-3)
			self.assertAlmostEqual(np.ptp(ring[np.abs(ring[:, 1] - ring[:, 1].min()) < 1e-3][:, 2]), 1.2, 3)

	def test_the_probes_lock_stands_where_it_is_given_in_its_finishes(self):
		wanted = (("red", [147, 117.05, 8], [151, 119, 9]), ("red", [149.4, 118.9, 8], [150.6, 120.1, 10]), ("white", [146, 118, 8], [147, 119, 10]))
		self.assertEqual(len(self.result["lock"]), len(wanted))
		for piece, (finish_, low, high) in zip(self.result["lock"], wanted):
			with self.subTest(finish=finish_, low=low):
				points = np.array(piece["points"])
				self.assertEqual(piece["finishes"], [finish_])
				np.testing.assert_allclose([points.min(0), points.max(0)], [low, high], atol=0.02 if finish_ == "red" and low[1] > 118 else 0.001)
		# the bracket's foot follows the sloping floor, just over it
		bracket = np.array(self.result["lock"][0]["points"])
		foot = bracket[bracket[:, 1] < 118.9]
		self.assertEqual(len(foot), 4)
		np.testing.assert_allclose(foot[:, 1], 117.05 + 0.5 * (foot[:, 2] - 8), atol=0.001)

	def test_every_piece_faces_out(self):
		for piece in self.result["blade"] + self.result["lock"]:
			self.assertGreater(piece["volume"], 0.5)


class PodTest(unittest.TestCase):
	# A pod whose two faces differ (faced_pod()) and what lies on each face of
	# a fin (fin_covers()), on an upright fin an inch thick 90 in out on
	# either side; [FS, WL, BL]
	SCRIPT = """
def fin_(side):
	return lambda station, waterline, face, out=0.0: at(station, waterline, side * 90 + face * (0.5 + out))
section = [[-1, 0.5], [0, 1], [1, 0.5]]
shape = {"rake": 0.8, "skew": 0.5, "dome": 640, "faces": {
	"outboard": {"section": section, "rows": [[620, 188, 190, 0.2], [625, 186, 192, 2.0], [640, 186, 192, 2.0], [650, 186, 192, 2.0]]},
	"inboard": {"section": section, "rows": [[616, 189, 191, 0.4], [618, 187, 193, 1.0], [650, 187, 193, 1.0]]}}}
out = {}
for side in (1, -1):
	pod = faced_pod(shape, fin_(side), outboard_face(fin_(side), side))
	volume = sum(pod[0][f[0]].dot(pod[0][f[k]].cross(pod[0][f[k + 1]])) for f in pod[1] for k in range(1, len(f) - 1))
	out[str(side)] = {"pod": [placed(v) for v in pod[0]], "bare": [placed(pod[0][i]) for f, finish in zip(pod[1], pod[2]) if finish == "dome" for i in f], "volume": volume,
		"covers": [[placed(v) for v in piece[0]] for piece in fin_covers(LAYOUT["pods"], fin_(side), side)],
		"upper": [placed(v) for v in aerial_pod(sided(LAYOUT["pods"]["list"][0], side_name(side)), fin_(side))[0]], "same": sided(shape | {"aft": 650}, side_name(side))["aft"]}
print("result " + json.dumps(out))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = {}
		for side, found in loaded(cls.SCRIPT).items():
			def off(points):
				# [FS, WL, inches off the outboard face, inches off the inboard one]
				p = np.array(points)
				out = p[:, 2] * int(side) - 90
				return np.c_[p[:, :2], out - 0.5, -0.5 - out]
			cls.result[side] = {"pod": off(found["pod"]), "bare": off(found["bare"]), "volume": found["volume"], "covers": [off(c) for c in found["covers"]], "upper": off(found["upper"]), "same": found["same"]}

	def test_the_upper_pods_end_is_its_own_fins(self):
		aft = FACTS["layout"]["pods"]["list"][0]["aft"]
		self.assertGreater(aft["left"], aft["right"] + 1)
		for side, name in (("-1", "left"), ("1", "right")):
			self.assertAlmostEqual(self.result[side]["upper"][:, 0].max(), aft[name], 3)
			self.assertEqual(self.result[side]["same"], 650)

	def test_the_stubs_stand_by_the_inboard_face_of_the_fins_that_have_them(self):
		for side, name in (("-1", "left"), ("1", "right")):
			for stub in FACTS["layout"]["pods"]["stubs"]:
				with self.subTest(side=name, foot=stub["foot"]):
					near = [c for c in self.result[side]["covers"] if abs(c[:, 0].min() - stub["foot"][0]) < 0.01 and abs(c[:, 0].max() - stub["top"][1]) < 0.01]
					self.assertEqual(len(near), int(name in stub["sides"]))
					for c in near:
						np.testing.assert_allclose([c[:, 1].min(), c[:, 1].max(), c[:, 3].min(), c[:, 3].max()], [stub["foot"][2], stub["top"][2], *stub["out"]], atol=1e-3)

	def test_each_face_takes_its_own_rows(self):
		for side, found in self.result.items():
			with self.subTest(side):
				pod = found["pod"]
				self.assertGreater(found["volume"], 0)
				at_ = lambda station, face: pod[(np.abs(pod[:, 0] - station) < 1e-3) & (pod[:, face] > pod[:, 5 - face])]
				for station, face, low, high, proud in ((620, 2, 188, 190, 0.2), (625, 2, 186, 192, 2.0), (616, 3, 189, 191, 0.4), (618, 3, 187, 193, 1.0), (625, 3, 187, 193, 1.0)):
					own = at_(station, face)
					np.testing.assert_allclose([own[:, 1].min(), own[:, 1].max(), own[:, face].max()], [low, high, proud - 0.03], atol=1e-3)
				# ahead of its own first row the outboard face lies in the fin
				self.assertLess(at_(618, 2)[:, 2].max(), 0)

	def test_its_end_is_raked_and_askew_and_its_radome_bare(self):
		for side, found in self.result.items():
			with self.subTest(side):
				pod, bare = found["pod"], found["bare"]
				end = pod[pod[:, 0] > 645]
				# the top 0.8 in aft of the bottom, the inboard edge half an inch aft of the outboard one for each inch
				np.testing.assert_allclose(end[:, 0], 650 + 0.4 * np.where(end[:, 2] > -0.5, end[:, 1] - 189, end[:, 1] - 190) / 3 + 0.5 * np.where(end[:, 2] > -0.5, -end[:, 2], end[:, 3]), atol=1e-3)
				self.assertEqual(len(end), 6)
				self.assertAlmostEqual(bare[:, 0].min(), 640, 3)
				self.assertAlmostEqual(bare[:, 0].max(), end[:, 0].max(), 3)

	def test_each_faces_covers_lie_on_it(self):
		pods = FACTS["layout"]["pods"]
		rows = lambda r: (r[0][0], r[-1][0], min(q[1] for q in r), max(q[2] for q in r))
		cover = lambda c: (*c["stations"], *c["waterlines"])
		wanted = [(2, pods["cover"]["outboard"]["height"], cover(pods["cover"]["outboard"])), (3, pods["cover"]["inboard"]["height"], cover(pods["cover"]["inboard"])),
			(3, max(r[3] for r in pods["conduit"]["rows"]), rows(pods["conduit"]["rows"])),
			(2, pods["base"]["height"], rows(pods["base"]["rows"])), (3, pods["base"]["height"], rows(pods["base"]["inboard"]))]
		for side, found in self.result.items():
			for face, height, box in wanted:
				with self.subTest(side=side, box=box):
					near = [c for c in found["covers"] if np.abs(np.array([c[:, 0].min(), c[:, 0].max(), c[:, 1].min(), c[:, 1].max()]) - box).max() < 0.01]
					self.assertEqual(len(near), 1)
					self.assertAlmostEqual(near[0][:, face].max(), height, 3)
					self.assertLessEqual(near[0][:, 5 - face].max(), 0)

	def test_the_inboard_covers_front_is_blunt_where_the_outboard_ones_comes_to_a_point(self):
		for side, found in self.result.items():
			for name, share in (("outboard", 0.12), ("inboard", 0.6)):
				with self.subTest(side=side, face=name):
					c = FACTS["layout"]["pods"]["cover"][name]
					front = next(p for p in found["covers"] if abs(p[:, 0].min() - c["stations"][0]) < 0.01 and abs(p[:, 0].max() - c["stations"][1]) < 0.01)
					front = front[front[:, 0] < c["stations"][0] + 0.01]
					self.assertAlmostEqual(np.ptp(front[:, 1]), share * (c["waterlines"][1] - c["waterlines"][0]), 3)


class RampTest(unittest.TestCase):
	# The front end of the nose drag brace's door, turned up behind the long
	# door (ramp(), layout.gear legs nose actuator door), on a belly at WL 87:
	# every corner as [FS, WL, BL]
	SCRIPT = """
door = {"front": [282.0, 3.0], "bend": 287.0, "half": 3.6, "notch": [[2.92, 283.2], [1.9, 283.5]], "wall": [0.65, 1.1]}
vertices, faces, finishes = ramp(door, lambda station, buttline, over: at(station, 87.0 + over, buttline))
print("result " + json.dumps({"faces": [[placed(vertices[i]) for i in f] for f in faces], "finishes": finishes, "rise": [rising(door, s) for s in (287.0, 286.5, 286.0001, 285.9999, 284.0, 282.0)]}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)
		cls.faces = [np.array(f) for f in cls.result["faces"]]
		cls.under = [f for f, name in zip(cls.faces, cls.result["finishes"]) if name is None]

	def test_it_rises_smoothly_from_the_skin_to_its_front_edge(self):
		start, half, before, after, middle, front = self.result["rise"]
		self.assertEqual([start, round(front, 9)], [0.0, 3.0])
		self.assertAlmostEqual(before, after, 3)
		self.assertAlmostEqual((front - middle) / 2.0, 3.0 / 4.5, 9)   # straight past the first inch
		self.assertAlmostEqual(half, before / 4, 3)

	def test_its_painted_face_looks_down_and_lies_on_that_rise(self):
		self.assertEqual(len(self.under), 21)
		for f in self.under:
			# (the stations run aft, against x)
			self.assertGreater(np.cross(f[1] - f[0], f[2] - f[0])[1], 0)
			for fs, wl, bl in f:
				self.assertAlmostEqual(wl, 87.02 + float(np.interp(fs, [282, 286, 286.5, 286.98], [3.0, 1 / 3, 1 / 12, 0.0])), 2)
				self.assertLessEqual(abs(bl), 3.55 + 1e-6)

	def test_it_is_notched_for_the_rod_and_its_mouth_for_the_rods_end(self):
		for behind, front, count, half in ((283.2, 282.0, 2, 2.92), (283.5, 283.2, 4, 1.9)):
			faces = [f for f in self.under if f[:, 0].max() < behind + 0.01 and f[:, 0].min() > front - 0.01]
			self.assertEqual(len(faces), count)
			self.assertAlmostEqual(min(np.abs(f[:, 2]).min() for f in faces), half, 5)

	def test_each_piece_is_closed(self):
		edges = {}
		for f in self.faces:
			for a, b in zip(f, np.roll(f, -1, 0)):
				key = tuple(sorted((tuple(np.round(a, 5)), tuple(np.round(b, 5)))))
				edges[key] = edges.get(key, 0) + 1
		self.assertEqual({n for n in edges.values()}, {2})

	def test_its_walls_run_out_to_its_front(self):
		white = np.concatenate([f for f, name in zip(self.faces, self.result["finishes"]) if name == "white"])
		wall = white[np.abs(np.abs(white[:, 2]) - 2.95) < 0.09]
		over = lambda fs: float(wall[np.abs(wall[:, 0] - fs) < 0.03][:, 1].max()) - 87.02
		self.assertAlmostEqual(over(286.98), 0.1 + 0.1 + 1.0 * 4.98 / 5, 2)
		self.assertAlmostEqual(over(282.0), 3.0 + 0.1 + 0.1, 2)


class SlottedTest(unittest.TestCase):
	# The dark paint in the LEX's root slot (slotted(), layout.lex slot), both
	# sides alike: a cut wall down through the LEX at its outboard side, the
	# inlet's top under its aft half, and under its front half the inlet's
	# lip, an upright skin with the duct's floor far below
	SCRIPT = """
slot = LAYOUT["lex"]["slot"]
slot.update({"front": [400.0, 127.0, 27.0], "aft": [440.0, 127.0, 27.0], "width": 3.0, "walls": 17.0, "floor": 25.0})
places = [[fs, wl, 28.5, 0] for fs in range(400, 441) for wl in np.arange(90.0, 127.0, 0.5)]   # the cut wall, and the lip's under it
places += [[fs, 105.0, bl, 1] for fs in range(420, 441) for bl in np.arange(25.6, 28.4, 0.2)]   # the inlet's top
places += [[fs, 80.0, bl, 1] for fs in range(400, 441) for bl in np.arange(25.6, 28.4, 0.2)]   # the duct's floor
places += [[fs, wl, -bl, up] for fs, wl, bl, up in places]
points = np.array([[*at(fs, wl, bl)] for fs, wl, bl, _ in places])
normals = np.array([[0, 0, 1] if up else [0, 1, 0] for *_, up in places], float)
wall = slotted(points, np.full(len(points), 0.1 * INCH), normals)
print("result " + json.dumps([[*place, bool(on)] for place, on in zip(places, wall)]))
"""

	@classmethod
	def setUpClass(cls):
		cls.places = loaded(cls.SCRIPT)

	def dark(self, up, stations, low=0, high=200):
		return {on for fs, wl, _, faces, on in self.places if faces == up and stations[0] <= fs <= stations[1] and low <= wl <= high}

	def test_its_walls_are_dark_to_the_lexs_underside_and_no_lower(self):
		for stations in ((401, 418), (421, 439)):
			with self.subTest(stations):
				self.assertEqual(self.dark(0, stations, 110.5), {True})
				self.assertEqual(self.dark(0, stations, 0, 109.5), {False})

	def test_the_inlets_top_under_it_is_dark_and_the_ducts_floor_is_not(self):
		self.assertEqual(self.dark(1, (421, 439), 104, 106), {True})
		self.assertEqual(self.dark(1, (400, 440), 79, 81), {False})


class TeardropTest(unittest.TestCase):
	# The shoulder antennas' fairings (teardrop(), layout.antennas shoulder), on
	# a flat skin at WL 150: what the skin covers is not built
	SCRIPT = """
from mathutils.bvhtree import BVHTree
skin = BVHTree.FromPolygons([at(300, 150, -40), at(300, 150, 40), at(400, 150, 40), at(400, 150, -40)], [(3, 2, 1, 0)])
spec = LAYOUT["antennas"]["shoulder"]
(vertices, faces), _ = teardrop(skin, spec, 1)
print("result " + json.dumps({"points": [placed(v) for v in vertices], "faces": faces, "proud": spec["proud"]}))
"""

	@classmethod
	def setUpClass(cls):
		result = loaded(cls.SCRIPT)
		cls.points, cls.faces, cls.proud = np.array(result["points"]), result["faces"], result["proud"]

	def test_nothing_lies_flat_under_the_skin(self):
		self.assertGreater(len(self.faces), 100)
		width = [np.ptp(self.points[f][:, 2]) for f in self.faces if len(f) == 4 and self.points[f][:, 1].max() < 150]
		self.assertLess(max(width, default=0), 0.5)

	def test_no_face_across_its_ends(self):
		# each comes down to a line under the skin, where a face has no area
		for face in self.faces:
			self.assertGreater(np.ptp(self.points[face][:, 0]), 0.1)

	def test_it_stands_as_proud_as_given(self):
		self.assertAlmostEqual(self.points[:, 1].max(), 150 + self.proud - 0.05, 2)


class PadTest(unittest.TestCase):
	# What stands on the main forward inner door's inner face (padded(),
	# layout.gear doors inner forward pad), on a flat belly at WL 78
	SCRIPT = """
from mathutils.bvhtree import BVHTree
belly = BVHTree.FromPolygons([at(400, 78, -80), at(400, 78, 80), at(560, 78, 80), at(560, 78, -80)], [(0, 1, 2, 3)])
spec = LAYOUT["gear"]["doors"]["inner"]["forward"]
out = {}
for side in (-1, 1):
	vertices, faces, finishes = padded(belly, spec["pad"], spec["outline"], side)
	out[side] = {"points": [placed(v) for v in vertices], "faces": faces, "finishes": finishes}
print("result " + json.dumps({"sides": out, "spec": spec}))
"""

	@classmethod
	def setUpClass(cls):
		result = loaded(cls.SCRIPT)
		cls.spec, cls.pad = result["spec"], result["spec"]["pad"]
		cls.left, cls.right = result["sides"]["-1"], result["sides"]["1"]
		cls.points = np.array(cls.right["points"])

	def test_every_piece_is_closed_and_the_left_is_the_rights_mirror(self):
		edges = {}
		for f in self.right["faces"]:
			for a, b in zip(f, f[1:] + f[:1]):
				edges[a, b] = edges.get((a, b), 0) + 1
		self.assertEqual({n for n in edges.values()}, {1})
		self.assertTrue(all((b, a) in edges for a, b in edges))
		np.testing.assert_allclose(np.array(self.left["points"]) * [1, 1, -1], self.points, atol=1e-4)

	def latch(self):
		# which of its points stand on the latch, dark as its walls are
		(s0, s1), (q0, q1) = self.pad["latch"]["stations"], self.pad["latch"]["across"]
		return (self.points[:, 0] >= s0 - 0.01) & (self.points[:, 0] <= s1 + 0.01) & (self.points[:, 2] >= q0 - 0.01) & (self.points[:, 2] <= q1 + 0.01)

	def dark(self, latch):
		return self.points[sorted({i for f, name in zip(self.right["faces"], self.right["finishes"]) if name == "rubber" for i in f if self.latch()[i] == latch})]

	def test_its_dark_walls_stand_along_the_doors_front_and_outboard_edges(self):
		self.assertEqual(set(self.right["finishes"]), {None, "rubber"})
		red = self.dark(False)
		np.testing.assert_allclose([red[:, 1].min(), red[:, 1].max()], [78 + self.pad["base"], 78 + self.pad["depth"]], atol=1e-3)
		(f0, b0), (f1, b1), (f2, b2) = self.spec["outline"][:3]
		front = np.abs(red[:, 0] - np.interp(red[:, 2], [b0, b1], [f0, f1]))
		outboard = np.abs(red[:, 2] - np.interp(red[:, 0], [f1, f2], [b1, b2]))
		self.assertLess(np.minimum(front, outboard).max(), 0.01)
		self.assertGreater((front < 0.01).sum(), 8)
		self.assertGreater((outboard < 0.01).sum(), 8)

	def test_its_middle_is_sunk_inside_its_border(self):
		inside = self.points[(np.abs(self.points[:, 0] - 465) < 4) & (np.abs(self.points[:, 2] - 25.5) < 3)]
		self.assertAlmostEqual(inside[:, 1].max(), 78 + self.pad["depth"] - self.pad["sunk"], 3)

	def test_it_ends_ahead_of_what_swings_past_behind_it(self):
		# the leg's casting comes within 1.1 in of the skin over FS 476-480, BL 15-21 (sweep.py)
		near = self.points[(self.points[:, 2] > 15) & (self.points[:, 2] < 20.6) & (self.points[:, 0] > 475) & (self.points[:, 0] < 483)]
		self.assertEqual(len(near[near[:, 1] > 78 + self.pad["base"] + 0.01]), 0)

	def test_its_latch_stands_deepest_and_dark(self):
		latch, spec = self.dark(True), self.pad["latch"]
		np.testing.assert_allclose([latch[:, 0].min(), latch[:, 0].max(), latch[:, 2].min(), latch[:, 2].max(), latch[:, 1].max()], spec["stations"] + spec["across"] + [78 + spec["depth"][1]], atol=1e-3)
		self.assertAlmostEqual(self.points[:, 1].max(), latch[:, 1].max(), 6)


class YokeTest(unittest.TestCase):
	# The end fitting of the nose drag brace's rod (yoke()): a pin at the
	# origin, the rod running aft from it, sections as inches aft, to
	# starboard and up
	SCRIPT = """
vertices, faces = yoke(Vector((0, 0, 0)), FORWARD, PORT, UP, [(5.75, 1.7), [5.1, 1.95], [3.9, 1.6], (3.3, 1.5)], 1.6)   # lists as the facts give them
print("result " + json.dumps({"points": [[-v.x / INCH, -v.y / INCH, v.z / INCH] for v in vertices], "faces": faces}))
"""

	@classmethod
	def setUpClass(cls):
		result = loaded(cls.SCRIPT)
		cls.points, cls.faces = np.array(result["points"]), result["faces"]

	def section(self, back):
		q = self.points[np.abs(self.points[:, 0] - back) < 1e-3]
		self.assertEqual(len(q), 24)
		return q[:, 1:]

	def test_it_leaves_the_rod_round_and_as_broad(self):
		np.testing.assert_allclose(np.linalg.norm(self.section(5.75), axis=1), 1.7, atol=1e-3)

	def test_it_is_square_where_its_cheeks_part(self):
		q = np.abs(self.section(3.3))
		np.testing.assert_allclose(q.max(0), [1.6, 1.5], atol=1e-3)
		self.assertGreater(np.min(np.linalg.norm(q / [1.6, 1.5], axis=1)[np.abs(q[:, 0] - q[:, 1]) < 0.3]), 1.25)   # a round one's corners stand 1.0

	def test_its_height_swells_and_closes_as_its_profile_says(self):
		backs = np.unique(np.round(self.points[:, 0], 4))
		self.assertEqual(len(backs), 9)
		high = [np.abs(self.section(b)[:, 1]).max() for b in backs]
		self.assertAlmostEqual(float(np.interp(5.1, backs, high)), 1.95, 1)
		self.assertAlmostEqual(float(np.interp(3.9, backs, high)), 1.6, 1)
		peak = int(np.argmax(high))
		self.assertTrue((np.diff(high[:peak + 1]) > 0).all() and (np.diff(high[peak:]) < 0).all())   # one swell, no waves

	def test_it_faces_outward(self):
		for f in self.faces:
			q = self.points[f]
			n = np.cross(q[1] - q[0], q[2] - q[0])
			away = q.mean(0) - [q[:, 0].mean(), 0, 0] if np.ptp(q[:, 0]) > 1e-3 else np.array([q[0, 0] - 4.5, 0, 0])
			self.assertGreater(float(n @ away), 0)


class HuddledTest(unittest.TestCase):
	# A cut's points fallen beside a corner of the skin (huddled()): a strip
	# of three quads with one 0.012 in past a corner of theirs, folding a
	# sliver over; the same with a second beside the first; and a ring of
	# points 0.02 in apart round a tip, which stays
	SCRIPT = """
def built_of(corners, polygons):
	bm = bmesh.new()
	vs = [bm.verts.new(Vector(c) * INCH) for c in corners]
	for p in polygons:
		bm.faces.new([vs[i] for i in p])
	return bm
flat = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (1.01, 1.007, 0), (2, 0, 0), (2, 1, 0)]
strip = built_of(flat, [(0, 1, 2, 3), (2, 4, 6), (1, 5, 4), (1, 4, 2), (5, 6, 4)])
pair = built_of(flat + [(1.004, 1.001, 0)], [(0, 1, 7, 2, 3), (2, 7, 4, 6), (1, 5, 4), (1, 4, 7), (5, 6, 4)])
sides = 12
circle = lambda r, z: [(r * math.cos(2 * math.pi * k / sides), r * math.sin(2 * math.pi * k / sides), z) for k in range(sides)]
tip = built_of(circle(0.02 / (2 * math.sin(math.pi / sides)), 0) + circle(1, 1), [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)])
def turned_over(bm):
	bm.normal_update()
	return sum(f.normal.z < 0 for f in bm.faces if f.calc_area() > 1e-12)
found = {"tip": len(huddled(tip)), "strip": [round(e.calc_length() / INCH, 4) for e in huddled(strip)], "before": turned_over(strip), "pair": [len(huddled(pair)), turned_over(pair)]}
bmesh.ops.collapse(strip, edges=huddled(strip), uvs=False)
bmesh.ops.collapse(pair, edges=huddled(pair), uvs=False)
found.update(drawn=[len(pair.verts), turned_over(pair)], after=turned_over(strip), corners=len(strip.verts), area=sum(f.calc_area() for f in strip.faces) / INCH ** 2)
print("result " + json.dumps(found))
"""

	def test_only_the_stray_points_are_drawn_in(self):
		result = loaded(self.SCRIPT)
		self.assertEqual(result["pair"], [2, 1])
		self.assertEqual(result["drawn"], [6, 0])
		self.assertEqual(result["strip"], [0.0122])
		self.assertEqual(result["tip"], 0)
		self.assertEqual([result["before"], result["after"]], [1, 0])
		self.assertEqual(result["corners"], 6)
		self.assertAlmostEqual(result["area"], 2.0, 1)


class BalanceTest(unittest.TestCase):
	# Where a store part balances (balance()): the middle of its surface, each
	# face counted by its area, however finely it is cut
	def test_a_finely_cut_end_weighs_no_more_than_a_plain_one(self):
		at = loaded('''
corners = [Vector((x, y, z)) for x in (0, 4) for y in (0, 1) for z in (0, 1)]
sides = [[0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5], [4, 5, 7, 6]]
centre = len(corners)
fan = [[0, 1, centre], [1, 3, centre], [3, 2, centre], [2, 0, centre]]
print("result " + json.dumps([list(balance(corners, sides + [[0, 1, 3, 2]])), list(balance(corners + [Vector((0, 0.5, 0.5))], sides + fan)), list(balance(corners, sides))]))
''')
		for whole in at[:2]:
			for got, want in zip(whole, (2, 0.5, 0.5)):
				self.assertAlmostEqual(got, want, places=5)
		self.assertAlmostEqual(at[2][0], (16 * 2 + 1 * 4) / 17, places=5)        # one end open: its middle moves toward the other


class LouvreTest(unittest.TestCase):
	# The cheek's louvre (louvred()) cut in a block behind the cheek's face:
	# each side's mesh closed, and what a ray in from outboard meets along the
	# opening's middle, as inches in from the face
	SCRIPT = """
import bmesh
from mathutils.bvhtree import BVHTree
out = {}
for side in (1, -1):
	block = outward(loft([[fwb([st, w, cheek_face(st, w) + deep], side) for w, deep in ((80.0, -3.0), (90.0, -3.0), (90.0, 0.0), (80.0, 0.0))] for st in (528.0, 548.0)]))
	mesh = louvred(block, side)
	b = bmesh.new()
	points = [b.verts.new(v) for v in mesh[0]]
	for f in mesh[1]:
		b.faces.new([points[i] for i in f])
	tree = BVHTree.FromPolygons(*mesh[:2])
	row = []
	for k in range(400):
		st = 530.0 + 0.04 * k
		start, end = fwb([st, 84.0, 60.0], side), fwb([st, 84.0, 0.0], side)
		hit = tree.ray_cast(start, (end - start).normalized())
		row.append([round(st, 2), round(cheek_face(st, 84.0) - 60.0 + hit[3] / INCH, 3)])
	out[side] = {"row": row, "open": sum(not e.is_manifold for e in b.edges)}
print("result " + json.dumps(out))
"""

	def test_ten_vanes_stand_in_a_closed_opening(self):
		vent = json.loads((HERE / "facts.json").read_text())["layout"]["nacelle"]["cheek"]["louvre"]
		for side, seen in loaded(self.SCRIPT).items():
			with self.subTest(side=side):
				self.assertEqual(seen["open"], 0)
				st, deep = np.array(seen["row"]).T
				floor = np.abs(deep - vent["depth"]) < 0.01
				self.assertEqual(int((np.diff(floor.astype(int)) == 1).sum()), vent["count"])
				np.testing.assert_allclose([st[deep > 0.03].min(), st[deep > 0.03].max()], vent["stations"], atol=0.05)
				self.assertAlmostEqual(float(floor[(st > vent["stations"][0]) & (st < vent["stations"][1])].mean()), 0.45, delta=0.05)


class PylonTest(unittest.TestCase):
	# A wing pylon's plan (pylon_half()) at heights on its nose, above its
	# shelf and at its tail, and its mesh closed and faced out
	SCRIPT = """
import bmesh
py = LAYOUT["stores"]["pylon"]
plan, front, back = py["plan"], [tuple(p) for p in py["front"]], [tuple(p) for p in py["back"]]
half = lambda s, w: round(pylon_half(plan, front, back, py["width"], s, w), 3)
lead = lambda w: interp([(b, a) for a, b in front], w)
trail = lambda w: interp(sorted((b, a) for a, b in back), w)
mesh = pylon_mesh(1, py["nose"], py["tail"], front, back, py["bottom"], py["width"], plan, top=lambda s: 107.0)
b = bmesh.new()
points = [b.verts.new(v) for v in mesh[0]]
for f in mesh[1]:
	b.faces.new([points[i] for i in f])
print("result " + json.dumps({"nose": [[half(lead(w), w), half((lead(w) + plan["seam"]) / 2, w), half(plan["seam"], w)] for w in (85.0, 91.0, 95.0)],
	"bow": [[half(lead(w), w), half(lead(w) + plan["round"], w)] for w in (100.0, 104.0)], "tail": [[half(plan["crease"], w), half(trail(w), w)] for w in (90.0, 100.0)],
	"open": sum(not e.is_manifold for e in b.edges), "volume": b.calc_volume(signed=True) / INCH ** 3}))
"""

	def test_the_nose_is_a_wedge_the_bow_round_and_the_tail_blunt(self):
		result = loaded(self.SCRIPT)
		for row in result["nose"]:
			np.testing.assert_allclose(row, [0.85, 1.925, 3.0], atol=0.01)
		for row in result["bow"]:
			np.testing.assert_allclose(row, [0.0, 3.0], atol=0.01)
		for row in result["tail"]:
			np.testing.assert_allclose(row, [3.0, 1.5], atol=0.01)
		self.assertEqual(result["open"], 0)
		self.assertGreater(result["volume"], 5000)


class WheelTest(unittest.TestCase):
	# A wheel's outer face (tyre(), layout.gear tyres face), its axle at the
	# origin and its face to starboard: every corner as inches ahead, up and out
	SCRIPT = """
face = {"flange": 0.5, "rim": [[8.4, 0.1], [8.0, 0.0]], "recess": 0.2, "web": 0.5, "wall": 7.0, "holes": {"count": 6, "radius": 5.0, "size": [1.6, 2.0], "depth": 1.5},
	"bolts": {"count": 12, "radius": 6.2, "diameter": 1.2, "stud": [0.4, 0.7]}, "valves": {"count": 2, "radius": 3.4, "diameter": 0.5, "height": 0.45},
	"plate": {"radius": 3.0, "lobe": 0.8, "tip": 0.3, "thickness": 0.2}, "cap": [[4.0, 1.0, None], [2.0, 0.9, "rubber"], [1.6, 1.0, "white"]], "round": 24,
	"screws": {"count": 4, "radius": 0.6, "diameter": 0.2}, "slip": {"arc": [-20, 40], "radii": [8.0, 8.5]}}
def corners(mesh):
	return [[[v.x / INCH, v.z / INCH, -v.y / INCH] for v in (mesh[0][i] for i in f)] for f in mesh[1]]
wheel = tyre(Vector((0, 0, 0)), -PORT, 15.0, 10.0, 0.6, "hub", sides=48, face=face)
leaning = tyre(Vector((0, 0, 0)), -PORT, 15.0, 10.0, 0.6, "hub", sides=48, face=face, stance=(UP, -FORWARD))   # built a quarter turn from how it stands
dished = tyre(Vector((0, 0, 0)), -PORT, 15.0, 10.0, 0.6, "hub", sides=48, face={**face, "recess": 1.2, "dish": [[3.5, 0.1], [5.0, 0.5], [7.0, 1.0]]})
alone = drum(Vector((0, 0, 0)), -PORT, UP, [(4.0, 1.0, "hub"), (3.0, 0.6, "rubber"), (1.0, 1.4, "white")], 16)
print("result " + json.dumps({"dished": corners(dished), "wheel": corners(wheel), "finishes": wheel[2], "drum": corners(alone), "drummed": alone[2], "leaning": [f for f, name in zip(corners(leaning), leaning[2]) if name == "slip"]}))
"""
	PLANE = 5 * 0.7   # the bead's, out from the tyre's middle

	@classmethod
	def setUpClass(cls):
		result = loaded(cls.SCRIPT)
		cls.wheel, cls.finishes = [np.array(f) for f in result["wheel"]], np.array([f or "" for f in result["finishes"]])
		cls.leaning = np.concatenate([np.array(f) for f in result["leaning"]])
		cls.dished = [np.array(f) for f in result["dished"]]
		cls.drum, cls.drummed = [np.array(f) for f in result["drum"]], result["drummed"]

	@staticmethod
	def facing(f):
		middle = f.mean(0)
		return sum(np.cross(a - middle, b - middle) for a, b in zip(f, np.roll(f, -1, 0)))

	def test_a_drum_steps_out_and_in_in_its_finishes(self):
		seen = {}
		for f, name in zip(self.drum, self.drummed):
			r, z = np.hypot(f[:, 0], f[:, 1]), f[:, 2]
			seen.setdefault(name, set()).update((round(a, 2), round(b, 2)) for a, b in zip(r, z))
		self.assertEqual(seen["hub"], {(2.0, 0.0), (2.0, 1.0), (1.5, 1.0)})
		self.assertEqual(seen["rubber"], {(1.5, 1.0), (1.5, 0.6), (0.5, 0.6)})
		self.assertEqual(seen["white"], {(0.5, 0.6), (0.5, 1.4)})
		# a corner of it towards where it was told
		first = max(np.concatenate(self.drum), key=lambda p: p[1])
		np.testing.assert_allclose(first[:2], [0, 2], atol=1e-3)

	def test_a_drum_faces_outward(self):
		# its ends out along its axis, its sides away from it, but a recess's towards it
		for f in self.drum:
			n, middle = self.facing(f), f.mean(0)
			if np.ptp(f[:, 2]) < 1e-6:
				self.assertGreater(n[2], 0)
			else:
				recess = abs(np.hypot(f[0, 0], f[0, 1]) - 1.5) < 1e-3
				self.assertGreater((n[:2] @ middle[:2]) * (-1 if recess else 1), 0)

	def test_the_slip_mark_has_its_finish_over_its_arc_of_the_wall(self):
		slip = np.concatenate([f for f, name in zip(self.wheel, self.finishes) if name == "slip"])
		turns, r = np.degrees(np.arctan2(slip[:, 1], slip[:, 0])), np.hypot(slip[:, 0], slip[:, 1])
		np.testing.assert_allclose([turns.min(), turns.max()], [-20, 40], atol=4)   # a facet is 7.5 degrees
		np.testing.assert_allclose([r.min(), r.max()], [8.0, 8.5], atol=1e-3)
		self.assertEqual(int((self.finishes == "slip").sum()), 2 * 8)

	def test_the_slip_mark_stands_as_the_jet_does(self):
		# a wheel built a quarter turn back, ahead pointing up
		turns = np.degrees(np.arctan2(self.leaning[:, 1], self.leaning[:, 0]))
		np.testing.assert_allclose([turns.min(), turns.max()], [70, 130], atol=4)

	def test_the_rims_wall_goes_down_by_its_rings(self):
		corners = np.concatenate(self.wheel)
		corners = corners[corners[:, 2] > 3.0]
		r = np.hypot(corners[:, 0], corners[:, 1])
		for radius, out in ((9.0, 0.3), (8.5, 0.3), (8.4, 0.1), (8.0, 0.0), (7.0, -0.2)):
			at = corners[np.abs(r - radius) < 1e-3][:, 2] - self.PLANE
			self.assertLess(np.abs(at - out).min(), 1e-3, radius)

	def test_the_holes_are_round(self):
		# the web's edge round one hole, steps of 20 degrees at most, and the
		# web whole round it: its faces' area the ring's less the holes'
		corners = np.concatenate(self.wheel)
		corners = corners[np.abs(corners[:, 2] - (self.PLANE - 0.2)) < 1e-3]
		out = np.array([math.cos(math.radians(15)), math.sin(math.radians(15))])   # the first spoke stands at 45
		x, y = (corners[:, :2] - 5.0 * out) @ np.array([-out[1], out[0]]), (corners[:, :2] - 5.0 * out) @ out
		edge = np.abs((x / 0.8) ** 2 + (y / 1.0) ** 2 - 1) < 1e-3
		turns = np.unique(np.round(np.degrees(np.arctan2(y[edge], x[edge])), 2))
		self.assertGreater(len(turns), 17)
		self.assertLess(np.diff(np.append(turns, turns[0] + 360)).max(), 20.1)
		# (the plate's own back lies on the web, facing in)
		web = [self.facing(f)[2] / 2 for f in self.wheel if np.abs(f[:, 2] - (self.PLANE - 0.2)).max() < 1e-3]
		self.assertEqual(sum(a < 0 for a in web), 1)
		self.assertAlmostEqual(sum(a for a in web if a > 0), 24 * math.sin(math.pi / 24) * (49 - 4) - 6 * math.pi * 0.8 * 1.0, delta=0.6)

	def test_a_dished_web_rises_from_its_boss_to_the_wall(self):
		# its holes' edges, the valves on it and its edge at the wall all ride
		# the dish, 1.2 in in at the boss and 0.2 at the wall
		foot = self.PLANE - 1.2
		rise = lambda r: np.interp(r, [2.0, 3.5, 5.0, 7.0], [0.0, 0.1, 0.5, 1.0])
		corners = np.concatenate(self.dished)
		out = np.array([math.cos(math.radians(15)), math.sin(math.radians(15))])
		x, y = (corners[:, :2] - 5.0 * out) @ np.array([-out[1], out[0]]), (corners[:, :2] - 5.0 * out) @ out
		edge = corners[(np.abs((x / 0.8) ** 2 + (y / 1.0) ** 2 - 1) < 1e-3) & (corners[:, 2] > foot - 1.0)]
		up = edge[:, 2] - foot - rise(np.hypot(edge[:, 0], edge[:, 1]))
		for face in (0.0, -0.5):   # the web's front, and its back half an inch behind it
			own = np.abs(up - face) < 0.2
			self.assertGreater(own.sum(), 17)
			np.testing.assert_allclose(up[own], face, atol=1e-3)
		r = np.hypot(corners[:, 0], corners[:, 1])
		self.assertLess(np.abs(corners[np.abs(r - 7.0) < 1e-3][:, 2] - foot - 1.0).min(), 1e-3)
		valve = corners[(np.abs(r - 3.4) < 0.26) & (np.abs(corners[:, 2] - foot - rise(3.4) - 0.45) < 0.02)]
		self.assertGreater(len(valve), 10)

	def test_the_plate_runs_straight_between_its_lobes(self):
		top = self.PLANE - 0.2 + 0.2
		plate = [f for f, name in zip(self.wheel, self.finishes) if name == "hub" and len(f) > 20 and abs(f[:, 2] - top).max() < 1e-3]
		self.assertEqual(len(plate), 1)
		f = plate[0][:, :2]
		r = np.hypot(*f.T)
		np.testing.assert_allclose([r.min(), r.max()], [2.2, 3.0], atol=0.02)
		self.assertEqual(int((r > 2.999).sum()), 3)
		# convex all round, its longest sides the straight ones
		a, b = np.roll(f, -1, 0) - f, np.roll(f, -2, 0) - np.roll(f, -1, 0)
		turn = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
		self.assertTrue((turn * np.sign(turn.sum()) > -1e-4).all())

	def test_the_nuts_and_their_studs_are_dark(self):
		out = [(f, name) for f, name in zip(self.wheel, self.finishes) if f[:, 2].max() > self.PLANE - 0.1 and (np.abs(np.hypot(f[:, 0], f[:, 1]) - 6.2) < 0.61).all()]
		self.assertEqual({round(float(f[:, 2].max() - self.PLANE + 0.2), 2) for f, _ in out}, {0.35, 0.7})
		self.assertEqual({name for _, name in out}, {"rubber"})

	def test_nuts_studs_valves_and_screws_stand_in_their_places(self):
		corners = np.concatenate(self.wheel)
		web = self.PLANE - 0.2
		for out, ring, count, radius in ((0.7, 6.2, 12, 0.2), (0.45, 3.4, 2, 0.25), (1.04, 0.6, 4, 0.1)):
			at = corners[(np.abs(corners[:, 2] - web - out) < 1e-3)]
			r = np.hypot(at[:, 0], at[:, 1])
			at, r = at[np.abs(r - ring) < radius + 1e-3], r[np.abs(r - ring) < radius + 1e-3]
			turns = np.sort(np.degrees(np.arctan2(at[:, 1], at[:, 0])) % 360)
			groups = int((np.append(np.diff(turns), turns[0] + 360 - turns[-1]) > 2 * 57.3 * radius / ring * 0.8).sum())
			self.assertEqual(groups, count, ring)
			self.assertAlmostEqual(r.max(), ring + radius, 3)   # a corner straight out


class PaintedTest(unittest.TestCase):
	# The atlases laid beside the jet's own (paint_stores(), paint_pilot(),
	# Simple.paint()) and packed(), which packs each one's image, run on a few
	# boxes at 128 texels a side: a tank an inch under its pylon, and the
	# simple cockpit and the pilot as boxes 6 in across, each in a finish of
	# its own. Each face's texels, read back off the packed JPEG at its own
	# UVs, hold what the face wears; and no JPEG is left on disk
	WORN = {"cockpit_panels": ["black", "yellow", "red", "green"], "cockpit_canopy": ["metal", "yellow"], "pilot": ["suit", "helmet", "visor"]}
	SCRIPT = """
import tempfile
WORN = """ + json.dumps(WORN) + """
folder = Path(tempfile.mkdtemp(dir=FOLDER))
tempfile.tempdir = str(folder)

# packed() alone: eight rows red at the top, the rest blue
pixels = np.zeros((32, 16, 3), np.uint8)
pixels[:8], pixels[8:] = (200, 0, 0), (0, 0, 200)
image = packed(pixels, "flag")
back = np.rint(texels(image)[..., :3] * 255).astype(int).tolist()
flag = {"name": image.name, "size": list(image.size), "held": image.packed_file is not None, "file": Path(bpy.path.abspath(image.filepath)).exists(), "low": back[2][8], "high": back[-3][8]}

node("fuselage", mesh=boxes([[300, 80, -20], [320, 100, 20]]))
node("pylon_5", mesh=boxes([[400, 60, -4], [420, 70, 4]]), paint="stores")
node("tank_5", mesh=boxes([[400, 45, -4], [420, 59, 4]]), paint="stores")
detailed.FACTS = FACTS
OWN["cockpit"] = detailed.assembled(None, lay=False).material("cockpit")
OWN["pilot"] = OWN["cockpit"].copy()
OWN["pilot"].name = "pilot"
for name, station in (("cockpit_panels", 250), ("cockpit_canopy", 290), ("pilot", 330)):
	node(name, mesh=boxes(*[[[station, 120 + 12 * k, 0], [station + 6, 126 + 12 * k, 6]] for k in range(len(WORN[name]))]), paint="pilot" if name == "pilot" else "cockpit",
		uvs=[detailed.swatch(f) for f in WORN[name] for _ in SIDES])
STITCHES.append(("zip", [at(333, 119, 6), at(333, 127, 6)]))   # up the middle of the suit's starboard face
STORES = LAYOUT["stores"]   # as stores() has it
stored, parts = painted_parts()
paint_stores(stored, store_key(stored, parts))
paint_pilot(pilot_key())
Simple.paint(Simple.key())

def read(name):
	# each face's normal and its texels over its middle half: [FS, WL, BL, red, green, blue]
	o = NODES[name]
	tree = o.material_slots[0].material.node_tree
	image = tree.nodes["Principled BSDF"].inputs["Base Color"].links[0].from_node.image
	sheet = texels(image)[..., :3] * 255
	rough = tree.nodes["Principled BSDF"].inputs["Roughness"].links
	light = texels(rough[0].from_node.inputs[0].links[0].from_node.image)[..., 0] if rough else np.ones(sheet.shape[:2])   # its surface map's occlusion
	layer = o.data.uv_layers.active.data
	faces = []
	for f in o.data.polygons:
		uvs = [np.array(layer[i].uv) for i in f.loop_indices]
		corners = [np.array(o.data.vertices[i].co) for i in f.vertices]
		found = []
		for u in np.linspace(0.25, 0.75, 9):
			for v in np.linspace(0.25, 0.75, 9):
				shares = ((1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v)
				x, y = sum(s * q for s, q in zip(shares, uvs)) * len(sheet)
				found.append([round(float(value), 2) for value in [*placed(sum(s * q for s, q in zip(shares, corners))), *sheet[int(y), int(x)], light[int(y * len(light) / len(sheet)), int(x * len(light) / len(sheet))]]])
		faces.append({"normal": [-f.normal.x, f.normal.z, -f.normal.y], "texels": found})
	return {"image": image.name, "size": list(image.size), "held": image.packed_file is not None, "textures": sum(n.type == "TEX_IMAGE" for n in tree.nodes), "layers": len(o.data.uv_layers),
		"attributes": [n for n in ("finish", "part") if n in o.data.attributes], "darkest": float(sheet.max(2).min()), "faces": faces}

print("result " + json.dumps({"flag": flag, "left": sorted(str(p.relative_to(folder)) for p in folder.rglob("*")), "parts": {name: read(name) for name in ("pylon_5", "tank_5", *WORN)}}))
"""

	@classmethod
	def setUpClass(cls):
		def small(layout):
			for paint in (layout["stores"]["paint"], layout["pilot"]["paint"], layout["cockpit"]["paint"]):
				paint["atlas"] = 128
			layout["pilot"]["paint"]["surface"] = 64
			layout["fasteners"] = {}   # their lines are cast on the whole jet's skin
			layout["stores"]["paint"]["markings"] = []   # on the right wing's tank, which is not here
			del layout["stores"]["paint"]["tank"]["nose"]   # black over more of a tank than the box is long
		cls.result = loaded(cls.SCRIPT, small)
		cls.parts = cls.result["parts"]
		cls.finishes = FACTS["layout"]["panel"]["finishes"]["colours"]

	def tone(self, name, facing, light=False):
		# the mean of a store part's texels on the face looking that way ([FS, WL, BL]): its paint's, or its occlusion's (light)
		face = next(f for f in self.parts[name]["faces"] if np.dot(f["normal"], facing) > 0.9)
		return float(np.mean([t[6] if light else t[3:6] for t in face["texels"]]))

	def test_an_image_is_packed_upright_and_its_file_goes(self):
		flag = self.result["flag"]
		self.assertEqual((flag["name"], flag["size"], flag["held"], flag["file"]), ("flag", [16, 32], True, False))
		self.assertLess(np.abs(np.subtract(flag["low"], (0, 0, 200))).max(), 6)   # the image's first row is its top, Blender's its bottom
		self.assertLess(np.abs(np.subtract(flag["high"], (200, 0, 0))).max(), 6)

	def test_no_atlas_leaves_a_file(self):
		self.assertEqual(self.result["left"], [])

	def test_each_atlas_is_its_parts_one_texture_packed(self):
		# but the pilot's and the stores', which have their surface maps beside them
		for name, image in (("pylon_5", "stores"), ("tank_5", "stores"), ("cockpit_panels", "cockpit"), ("cockpit_canopy", "cockpit"), ("pilot", "pilot")):
			with self.subTest(name):
				part = self.parts[name]
				self.assertEqual((part["image"].split(".")[0], part["size"], part["held"], part["textures"], part["layers"], part["attributes"]), (image, [128, 128], True, 2 if image in ("pilot", "stores") else 1, 1, []))
				self.assertGreater(part["darkest"], 10)   # no texel left black between the islands

	def test_the_stores_wear_the_lower_grey(self):
		grey = np.mean(FACTS["layout"]["paint"]["lower"])
		for name, facing in (("pylon_5", (0, 0, 1)), ("tank_5", (0, 0, 1)), ("tank_5", (0, -1, 0))):
			with self.subTest(name, facing=facing):
				self.assertLess(abs(self.tone(name, facing) / grey - 1), 0.12)

	def test_a_tank_lies_in_its_pylons_shade_and_the_pylon_not_in_the_tanks(self):
		# a loadout may show the pylon bare
		self.assertLess(self.tone("tank_5", (0, 1, 0), light=True), 0.75 * self.tone("tank_5", (0, -1, 0), light=True))
		self.assertGreater(self.tone("pylon_5", (0, -1, 0), light=True), 0.95 * self.tone("pylon_5", (0, 0, 1), light=True))
		import sys
		sys.path.insert(0, str(HERE))
		# the shade in the surface map, and of it in the paint only what finish.depth() keeps of a gap this narrow
		kept = [float(finish.depth(np.array([self.tone("tank_5", facing, light=True)]))[0]) for facing in ((0, 1, 0), (0, -1, 0))]
		self.assertAlmostEqual(self.tone("tank_5", (0, 1, 0)) / self.tone("tank_5", (0, -1, 0)), kept[0] / kept[1], delta=0.12)

	def test_each_face_wears_its_finish(self):
		for name, worn in self.WORN.items():
			for face in self.parts[name]["faces"]:
				found = np.array(face["texels"])
				finish = worn[int((found[:, 1].mean() - 120) // 12)]
				colour = np.median(found[:, 3:6], axis=0)
				with self.subTest(name, finish=finish, normal=face["normal"]):
					nearest = min(worn, key=lambda f: np.abs(colour - self.finishes[f]).sum())
					self.assertEqual(nearest, finish)
					self.assertLess(np.abs(colour - self.finishes[finish]).max(), 30)

	def test_a_zip_darkens_the_suit_along_its_line(self):
		face = next(f for f in self.parts["pilot"]["faces"] if f["normal"][2] > 0.9 and f["texels"][0][1] < 126)
		found = np.array(face["texels"])
		line = np.abs(found[:, 0] - 333) < 0.05
		self.assertEqual(int(line.sum()), 9)
		clear = np.abs(found[:, 0] - 333) > 1.0
		self.assertLess(found[line, 3:6].mean(), 0.75 * found[clear, 3:6].mean())


class ShadowedTest(unittest.TestCase):
	# The atlas's texels the bake sampled under a part's glass (build.py
	# shadowed()), on a metre of paint beside a metre of glass, the part moved
	# 5 m along: a texel on the paint, one on the glass, one a millimetre past
	# the edge between them, one off the part, one on the glass the bake never
	# reached, and one on the paint a millimetre short of the edge
	SCRIPT = """
def part(name, *worn):
	mesh = bpy.data.meshes.new(name)
	mesh.from_pydata([(x, y, 0) for x in range(len(worn) + 1) for y in (0, 1)], [], [(2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1) for k in range(len(worn))])
	for k, material in enumerate(worn):
		mesh.materials.append(bpy.data.materials.get(material) or bpy.data.materials.new(material))
		mesh.polygons[k].material_index = k
	o = bpy.data.objects.new(name, mesh)
	bpy.context.scene.collection.objects.link(o)
	o.location = (5, 0, 0)
	return o

parts = part("pane", "paint", "glass"), part("plain", "paint", "paint")
bpy.context.view_layer.update()
where = np.array([[(5.5, 0.5, 0), (6.5, 0.5, 0), (6.001, 0.5, 0), (9, 0.5, 0), (6.5, 0.5, 0), (5.999, 0.5, 0)]], np.float32)
normal = np.array([[(0.5, 0.5, 1)] * 4 + [(0, 0, 0), (0.5, 0.5, 1)]], np.float32)
found = [shadowed({"where": where, "normal": normal}, o) for o in parts]
print("result " + json.dumps([None if f is None else f.tolist() for f in found]))
"""

	def test_the_texels_sampled_on_the_glass_are_found(self):
		pane, plain = loaded(self.SCRIPT)
		self.assertEqual(pane, [[False, True, True, False, False, False]])
		self.assertIsNone(plain)


class HeldTest(unittest.TestCase):
	# The simple cockpit held inside the skin (build.py cockpit()'s held()),
	# laid from a few boxes in place of the detailed cockpit's pieces: walls
	# of skin 20 in either side of the centreline, and above WL 150 a second,
	# the fuselage's under the canopy's edge, 18 in out. A wide piece is taken
	# in to the line vertex by vertex, a small one moved in whole; the fixed
	# ones stay `clear` inside the first skin out, and what the canopy carries
	# goes to `within` of the outermost
	SCRIPT = """
def walls(low, high, *out):
	# skin from FS 240 to 300 between two waterlines, at each buttline out and its mirror's
	vertices, faces = [], []
	for buttline in [side * b for b in out for side in (-1, 1)]:
		faces.append(tuple(len(vertices) + k for k in range(4)))
		vertices += [at(*p, buttline) for p in ((240, low), (300, low), (300, high), (240, high))]
	return vertices, faces

node("fuselage", mesh=(lambda a, b: (a[0] + b[0], a[1] + [tuple(len(a[0]) + i for i in f) for f in b[1]]))(walls(130, 150, 20), walls(150, 154, 18)))
node("canopy", mesh=walls(150, 170, 20))
node("windscreen", mesh=boxes([[200, 150, -1], [202, 152, 1]]))
fixed = """ + json.dumps({"wide": [[250, 135, 10], [262, 136, 22]], "small": [[250, 140, 19], [251, 141, 20.5]], "port": [[255, 140, -20.5], [256, 141, -19]],
		"inner": [[250, 145, 5], [251, 146, 6]], "under": [[270, 151, 10], [282, 152, 19]]}) + """
carried = """ + json.dumps({"frame": [[250, 156, 10], [262, 157, 22]], "edge": [[270, 151, 10], [282, 152, 22]], "mirror": [[250, 160, -21], [251, 161, -19.5]]}) + """

rod, tube = {"rod": [[260, 129, -1], [270, 131, 1]]}, {"tube": [[268, 128, -2], [280, 132, 2]]}

def laid(places):
	vertices, faces = boxes(*places.values())
	return {"cockpit": (vertices, faces, ["black"] * len(faces))}

empty = detailed.assembled

def assembled(layout):
	# no pieces, and the canopy's actuator's two joints as the detailed cockpit keys them
	c = empty(layout, lay=False)
	c.joint("actuator_swing", at(260, 130, 0), "rotate", PORT, "cockpit.canopy", [[0, 0], [1, 0.5]], flown=True)
	c.joint("actuator_slide", at(260, 130, 0), "slide", AFT, "cockpit.canopy", [[0, 0], [1, 0.1]], parent="actuator_swing", flown=True)
	return c

detailed.assembled = assembled
detailed.simple = lambda c, smallest: {"fixed": laid(fixed), "canopy": laid(carried), "actuator_swing": laid(rod), "actuator_slide": laid(tube)}
cockpit()

def spans(name, places):
	# each box's extent as built, found by its FS and WL
	out = {}
	points = np.array([placed(v.co) for v in NODES[name].data.vertices])
	for key, (low, high) in places.items():
		own = points[((points[:, :2] > np.array(low[:2]) - 0.01) & (points[:, :2] < np.array(high[:2]) + 0.01)).all(1)]
		out[key] = {"count": len(own), "out": sorted({round(float(b), 3) for b in own[:, 2]})}
	return out

actuators = {name: {"parent": NODES[name].parent.name, "hinge": [round(v, 3) for v in placed(HINGES[name])], "joint": JOINTS[name], "faces": len(NODES[name].data.polygons),
	"out": sorted({round(float(placed(v.co + HINGES[name])[2]), 3) for v in NODES[name].data.vertices})} for name in ACTUATOR}
print("result " + json.dumps({**spans("cockpit_panels", fixed), **spans("cockpit_canopy", carried), "actuators": actuators, "axes": [exported(PORT), exported(AFT)]}))
"""

	@classmethod
	def setUpClass(cls):
		cls.result = loaded(cls.SCRIPT)
		cls.clear, cls.within = (FACTS["layout"]["cockpit"][k] for k in ("clear", "within"))

	def held(self, name, *out):
		self.assertEqual(self.result[name]["count"], 8)
		self.assertEqual(len(self.result[name]["out"]), len(out), self.result[name])
		for got, want in zip(self.result[name]["out"], out):
			self.assertAlmostEqual(got, want, places=2)

	def test_the_canopys_actuator_keeps_its_joints_on_the_canopys_drive(self):
		rod, tube = (self.result["actuators"][n] for n in ("canopy_actuator", "canopy_actuator_tube"))
		self.assertEqual([rod["parent"], tube["parent"]], ["cockpit", "canopy_actuator"])
		for part, motion, axis, keys, out in ((rod, "rotate", self.result["axes"][0], [[0, 0], [1, 0.5]], [-1, 1]), (tube, "slide", self.result["axes"][1], [[0, 0], [1, 0.1]], [-2, 2])):
			self.assertEqual(part["joint"], {"motion": motion, "axis": axis, "drive": "canopy", "keys": keys})
			self.assertEqual(part["hinge"], [260, 130, 0])
			self.assertEqual((part["faces"], part["out"]), (6, out))

	def test_a_wide_piece_is_trimmed_clear_of_the_skin(self):
		self.held("wide", 10, 20 - self.clear)

	def test_a_small_piece_moves_in_whole(self):
		self.held("small", 18.5 - self.clear, 20 - self.clear)
		self.held("port", self.clear - 20, self.clear - 18.5)

	def test_a_piece_inside_stays(self):
		self.held("inner", 5, 6)

	def test_a_fixed_piece_stops_at_the_first_skin(self):
		self.held("under", 10, 18 - self.clear)

	def test_what_the_canopy_carries_goes_out_to_just_inside_its_own_skin(self):
		self.held("frame", 10, 20 - self.within)
		self.held("edge", 10, 20 - self.within)
		self.held("mirror", self.within - 20, self.within - 18.5)


def primed(layout):
	# the rivets over the defog panel wider and in a finish of their own, and a line of the arch's stencil
	layout["panel"]["finishes"]["colours"]["primer"] = [120, 130, 90]
	layout["details"]["rivets"]["defog"].update(diameter=0.3, finish="primer")
	layout["details"]["stencils"]["arch"]["columns"][0]["lines"][1] = "SER NO 0382"


class KeyTest(unittest.TestCase):
	# Each case a draft build writing its keys (build.py --keys): a changed
	# facts file, or a copy of build.py beside it with its code changed, or
	# one importing a copy of cockpit.py with its code changed (the third
	# entry, the edit to cockpit.py)
	CASES = {
		"base": (None, None),
		"colour": (lambda l: l["paint"].update(upper=[90, 93, 104]), None),
		"stencil": (lambda l: l["stencils"]["warning"].update(at=[310.4, 134.0]), None),
		"tanks": (lambda l: l["stores"]["tank"]["profile"][17].__setitem__(1, 14.42), None),
		"pitot": (lambda l: l["pitot"].update(tube=0.9), None),
		"near": (lambda l: l["antennas"]["ventral"][2].__setitem__(1, 75.3), None),   # the blade under the nose, within the centreline tank's reach
		"bakes": (None, ("	nozzle = kind == 1\n", "	nozzle = kind == 1   # changed\n")),
		"opened": (None, ('OPENED = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 1.0, "speedbrake": 1.0, "probe": 1.0}', 'OPENED = {"gear.doors": 1.0, "gear.nose": 1.0, "gear.main": 0.9, "speedbrake": 1.0, "probe": 1.0}')),
		"finish": (lambda l: l["paint"]["gear"].update(white=[150, 150, 152]), None),
		"glass": (lambda l: l["glass"].update(glass=[1.0, 0.9, 0.8]), None),
		"atlas": (None, ("\nATLAS = 8192   #", "\nATLAS = 4096   #")),
		"baked": (None, ("\nBAKED = 4096   #", "\nBAKED = 2048   #")),
		"store_bakes": (None, ("	occlusion = np.ones((size, size), np.float32)\n", "	occlusion = np.ones((size, size), np.float32)   # changed\n")),
		"reach": (None, ("STORE_REACH = 12.0\n", "STORE_REACH = 12.5\n")),
		"store_atlas": (lambda l: l["stores"]["paint"].update(atlas=512), None),
		"strip": (None, ("STRIP = 0.03   #", "STRIP = 0.04   #")),
		"density": (None, ("STENCIL_DENSITY = 1.5   #", "STENCIL_DENSITY = 1.2   #")),
		"open_reach": (None, ("OPEN_REACH = 24.0   #", "OPEN_REACH = 25.0   #")),
		"bake_margin": (None, ("\nMARGIN = 6   #", "\nMARGIN = 7   #")),
		"pilot": (lambda l: l["pilot"]["gear"]["mask"].update(radius=1.9), None),   # under the canopy, out of the stores' reach
		"margin": (None, ("STENCIL_MARGIN = 1.5    #", "STENCIL_MARGIN = 2.0    #")),
		"nozzles": (None, ("			NOZZLE_PARTS.append(petal)\n", "			NOZZLE_PARTS.append(petal) if k else None\n")),
		"engine": (lambda l: l["burner"]["turbine"]["blades"].update(count=82), None),   # up the tailpipes, in the burner's finish
		"baking": (None, ("		mesh.transform(o.matrix_world)\n", "		mesh.transform(o.matrix_world)   # changed\n")),
		"headrest": (lambda l: l["panel"]["seat"]["headbox"]["headrest"].update(finish="cushion"), None),   # its faces the same, their finish another
		"visor": (None, ("		finishes += [finish] * len(fs)\n", '		finishes += [("cushion" if finish == "visor" else finish)] * len(fs)\n')),   # a finish none of its neighbours wears, so its seams and faces stay as they were
		"rivets": (primed, None),   # details.py's fittings too small for the simple cockpit, in a finish of their own, and a stencil's lettering
		"placard": (lambda l: l["details"]["placards"]["equipment"].update(depth=0.03), None),   # one of its plates the simple cockpit carries
		"texels": (None, None, ("	out = np.empty(len(image.pixels), np.float32)\n", "	out = np.empty(len(image.pixels), np.float32)   # changed\n")),   # cockpit.py's, which the banded bakes read through
	}

	made = set()   # the copies written beside build.py and not yet removed

	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		previous = signal.signal(signal.SIGTERM, cls.ended)
		try:
			with ThreadPoolExecutor(3) as pool:
				cls.keys = dict(zip(cls.CASES, pool.map(cls.keyed, cls.CASES)))
		finally:
			signal.signal(signal.SIGTERM, previous)

	@classmethod
	def ended(cls, number, frame):
		# a run stopped by its time limit (timeout's SIGTERM) runs no finally,
		# and the builds' threads are still waiting on Blender: remove the
		# copies here, then end as the signal would have
		for path in list(cls.made):
			path.unlink(missing_ok=True)
		signal.signal(number, signal.SIG_DFL)
		os.kill(os.getpid(), number)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	@classmethod
	def keyed(cls, name):
		change, edit, *inner = cls.CASES[name]
		where = Path(cls.folder.name) / name
		where.mkdir()
		script = HERE / "build.py"
		made = []
		if edit or inner:
			# beside the original, so it finds the facts, the references and the shared modules as it does
			source = script.read_text()
			if edit:
				old, new = edit
				if source.count(old) != 1:
					raise RuntimeError(f"{name}: the line to change is not in build.py once")
				source = source.replace(old, new)
			if inner:
				# a changed cockpit.py beside it under a name of its own, imported in its place
				old, new = inner[0]
				detailed = (HERE / "cockpit.py").read_text()
				if detailed.count(old) != 1:
					raise RuntimeError(f"{name}: the line to change is not in cockpit.py once")
				module = f"keys_{os.getpid()}_{name}"
				line = "import cockpit as detailed"
				if source.count(line) != 1:
					raise RuntimeError(f"{name}: build.py does not import cockpit.py once")
				source = source.replace(line, f"import {module} as detailed")
				made.append((HERE / f"{module}.py", detailed.replace(old, new)))
			script = HERE / f".keys-{os.getpid()}-{name}.py"
			made.append((script, source))
		options = ["--facts", str(where / "facts.json")] if change else []
		if change:
			(where / "facts.json").write_text(json.dumps(changed(change)))
		try:
			# every check passed before the copies are written, and each goes however the build ends
			for path, text in made:
				cls.made.add(path)
				path.write_text(text)
			# no bytecode cached for the changed cockpit.py
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--",
				str(where / "fa18c.glb"), str(where / "fa18c.json"), "--draft", "--keys", str(where / "keys.json"), *options], capture_output=True, text=True,
				env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
		finally:
			for path, _ in made:
				path.unlink(missing_ok=True)
				cls.made.discard(path)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		return json.loads((where / "keys.json").read_text())

	def moved(self, name, groups=("paint", "stores")):
		# which keys the case changes from the base's
		return {group: self.keys[name][group] != self.keys["base"][group] for group in groups}

	def test_the_paints_colours_bake_nowhere(self):
		self.assertEqual(self.moved("colour"), {"paint": False, "stores": False})

	def test_a_stencil_bakes_the_jet_alone(self):
		self.assertEqual(self.moved("stencil"), {"paint": True, "stores": False})

	def test_the_gears_finishes_bake_nowhere(self):
		self.assertEqual(self.moved("finish"), {"paint": False, "stores": False})

	def test_the_glass_bakes_the_jet_alone(self):
		# the occlusion's rays pass through the canopy to the cockpit under it
		self.assertEqual(self.moved("glass"), {"paint": True, "stores": False})

	def test_the_open_pose_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("opened"), {"paint": True, "stores": False})

	def test_the_open_parts_reach_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("open_reach"), {"paint": True, "stores": False})

	def test_the_bakes_margin_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("bake_margin"), {"paint": True, "stores": False})

	def test_the_pilot_under_the_canopy_bakes_the_jet_alone(self):
		# the bake's rays meet the simple cockpit and the pilot through the
		# canopy: the walls round the opening shade by what stands in it
		self.assertEqual(self.moved("pilot"), {"paint": True, "stores": False})

	def test_the_tanks_bake_the_stores_alone(self):
		self.assertEqual(self.moved("tanks"), {"paint": False, "stores": True})

	def test_the_nose_out_of_the_stores_reach_bakes_the_jet_alone(self):
		self.assertEqual(self.moved("pitot"), {"paint": True, "stores": False})

	def test_the_airframe_within_the_stores_reach_bakes_both(self):
		self.assertEqual(self.moved("near"), {"paint": True, "stores": True})

	def test_the_code_that_bakes_the_jet_counts_in_its_key_alone(self):
		self.assertEqual(self.moved("bakes"), {"paint": True, "stores": False})

	def test_the_atlas_size_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("atlas"), {"paint": True, "stores": False})

	def test_the_bakes_size_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("baked"), {"paint": True, "stores": False})

	def test_the_code_that_bakes_the_stores_counts_in_their_key_alone(self):
		self.assertEqual(self.moved("store_bakes"), {"paint": False, "stores": True})

	def test_the_stores_reach_counts_in_their_key_alone(self):
		self.assertEqual(self.moved("reach"), {"paint": False, "stores": True})

	def test_the_stores_atlas_size_counts_in_their_key_alone(self):
		self.assertEqual(self.moved("store_atlas"), {"paint": False, "stores": True})

	def test_the_atlas_strip_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("strip"), {"paint": True, "stores": False})

	def test_the_stencils_density_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("density"), {"paint": True, "stores": False})

	def test_the_stencils_margin_counts_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("margin"), {"paint": True, "stores": False})

	def test_the_nozzles_flaps_count_in_the_jets_key_alone(self):
		self.assertEqual(self.moved("nozzles"), {"paint": True, "stores": False})

	def test_what_stands_in_the_tailpipes_counts_in_the_jets_key_alone(self):
		# no texel of the atlas is theirs, but they shade the skin round them
		self.assertEqual(self.moved("engine"), {"paint": True, "stores": False})

	def test_the_joined_copy_both_bake_on_counts_in_both_keys(self):
		self.assertEqual(self.moved("baking"), {"paint": True, "stores": True})

	def test_a_seat_parts_finish_bakes_the_simple_cockpit_alone(self):
		# the simple cockpit's bakes hold each texel's finish: a part given
		# another, its faces the same, bakes again
		self.assertEqual(self.moved("headrest", ("paint", "stores", "pilot", "simple")), {"paint": False, "stores": False, "pilot": False, "simple": True})

	def test_a_fitting_the_simple_cockpit_leaves_out_bakes_nowhere(self):
		# its finish, new to the swatches, moves every swatch after it, not what the simple cockpit's faces or the pilot's wear
		self.assertEqual(self.moved("rivets", ("paint", "stores", "pilot", "simple")), {"paint": False, "stores": False, "pilot": False, "simple": False})

	def test_a_fitting_the_simple_cockpit_carries_bakes_it(self):
		self.assertEqual(self.moved("placard", ("stores", "simple")), {"stores": False, "simple": True})

	def test_the_pilots_finishes_bake_the_pilot_alone(self):
		self.assertEqual(self.moved("visor", ("paint", "stores", "pilot", "simple")), {"paint": False, "stores": False, "pilot": True, "simple": False})

	def test_the_cockpits_reading_of_a_band_counts_in_the_jets_and_the_simple_cockpits_keys(self):
		# both bake their bands through cockpit.py's banded(), which reads each band with its texels(); the
		# stores and the pilot bake whole images, read with build.py's own
		self.assertEqual(self.moved("texels", ("paint", "stores", "pilot", "simple")), {"paint": True, "stores": False, "pilot": False, "simple": True})


class EndedTest(unittest.TestCase):
	# KeyTest stopped by its time limit while a build runs: its copy of
	# build.py goes, and the run ends as the signal ends it
	CHILD = """
import sys, time
sys.path.insert(0, sys.argv[1])
import test_build
test_build.KeyTest.CASES = {"bakes": test_build.KeyTest.CASES["bakes"]}
def run(*arguments, **options):
	print("running", flush=True)
	time.sleep(60)
test_build.subprocess.run = run
test_build.KeyTest.setUpClass()
"""

	def test_a_stopped_run_removes_its_copies(self):
		child = subprocess.Popen(["python3", "-I", "-c", self.CHILD, str(HERE)], stdout=subprocess.PIPE, text=True)
		copy = HERE / f".keys-{child.pid}-bakes.py"
		try:
			self.assertEqual(child.stdout.readline().strip(), "running")
			self.assertTrue(copy.exists())
			child.send_signal(signal.SIGTERM)
			self.assertEqual(child.wait(timeout=30), -signal.SIGTERM)
			self.assertFalse(copy.exists())
		finally:
			child.kill()
			child.wait()
			child.stdout.close()
			copy.unlink(missing_ok=True)


class CacheTest(unittest.TestCase):
	# The painted build over a cache, its sheets a quarter of their size across
	# and its bakes a ray a texel: what the cache gives back does not depend on
	# either, and at full size its four builds took hours. The stores' sheet and
	# the pilot's, whose sizes the facts give, are a quarter too, and the gap
	# between the pilot's islands with them, or they do not fit: a build takes
	# 2 GB so, and over 10 with those two at their own
	CHANGES = [("\nATLAS = 8192", "\nATLAS = 2048"), ("\nBAKED = 4096", "\nBAKED = 1024"), ("\nSTENCIL_TEXEL = 0.1 ", "\nSTENCIL_TEXEL = 9.0 ")]
	SMALL = """
import re
path, changes = {path!r}, {changes!r}
source = open(path).read()
for old, new in changes:
	assert source.count(old) == 1, old
	source = source.replace(old, new)
source, count = re.subn(r"cycles\\.samples = (\\d+|spec\\[.samples.\\])", "cycles.samples = 1", source)
assert count
exec(compile(source, path, "exec"), {{"__name__": "__main__", "__file__": path}})
"""

	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.cache = Path(cls.folder.name) / "cache"

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def build(self, name, facts=FACTS):
		where = Path(self.folder.name) / name
		where.mkdir()
		small = json.loads(json.dumps(facts))
		small["layout"]["stores"]["paint"]["atlas"] //= 4
		small["layout"]["pilot"]["paint"]["atlas"] //= 4
		small["layout"]["pilot"]["paint"]["margin"] /= 4
		small["layout"]["pilot"]["paint"]["surface"] //= 4
		(where / "facts.json").write_text(json.dumps(small))
		options = ["--cache", str(self.cache), "--facts", str(where / "facts.json")]
		script = where / "small.py"
		script.write_text(self.SMALL.format(path=str(HERE / "build.py"), changes=self.CHANGES))
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--",
			str(where / "fa18c.glb"), str(where / "fa18c.json"), *options], capture_output=True, text=True)
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		said = dict(re.findall(r"^bakes (\w+): (baked|from the cache)", run.stdout, re.M))
		return (where / "fa18c.glb").read_bytes(), {group: way == "baked" for group, way in said.items()}

	def test_cached_atlases(self):
		first, baked = self.build("first")
		self.assertEqual(baked, {"paint": True, "stores": True, "pilot": True, "simple": True})
		# the wing rests unbent: its flex morph weighted 0 (Blender 5 weights a new shape key 1)
		flexed = {m["name"]: m["weights"] for m in gltf(first)["meshes"] if "weights" in m}
		self.assertIn("wing_outer_left", flexed)
		self.assertEqual({name: w for name, w in flexed.items() if any(w)}, {})
		# again: every group from the cache, the same model
		again, baked = self.build("again")
		self.assertEqual(baked, {"paint": False, "stores": False, "pilot": False, "simple": False})
		self.assertEqual(again, first)
		# the upper grey lighter: the paint alone
		painted = json.loads(json.dumps(FACTS))
		painted["layout"]["paint"]["upper"] = [90, 93, 104]
		model, baked = self.build("painted", painted)
		self.assertEqual(baked, {"paint": False, "stores": False, "pilot": False, "simple": False})
		self.assertNotEqual(model, first)
		# the wing tanks a tenth of an inch fatter: the stores alone
		tanks = json.loads(json.dumps(FACTS))
		tanks["layout"]["stores"]["tank"]["profile"][7][1] += 0.1
		model, baked = self.build("tanks", tanks)
		self.assertEqual(baked, {"paint": False, "stores": True, "pilot": False, "simple": False})
		self.assertNotEqual(model, first)


if __name__ == "__main__":
	unittest.main()
