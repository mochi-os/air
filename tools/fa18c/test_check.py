# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_check.py
import ast, copy, json, math, re, struct, subprocess, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import numpy as np  # noqa: E402

import check  # noqa: E402
from test_verify import box, glb, guess_counts  # noqa: E402


class StoresTest(unittest.TestCase):
	def test_a_station_names_its_twin(self):
		self.assertEqual(check.STATION.match("rail_2a").groups(), ("rail", "2", "a"))
		self.assertEqual(check.STATION.match("tank_7").groups(), ("tank", "7", ""))
		self.assertEqual(check.STATION.match("brace_8d").groups(), ("brace", "8", "d"))
		self.assertEqual(check.STATION.match("ejector_3").groups(), ("ejector", "3", ""))
		for name in ("flex_rail_left", "rail_tip", "wing_left", "gear_nose_door_left", "flex_pylon_2"):
			self.assertIsNone(check.STATION.match(name), name)

	def test_slope_at_the_tip(self):
		# a wing rising 0.02 in per inch out to its tip at BL 225: the slope at
		# the tip itself reads the same, not half of it
		buttlines = np.arange(40.0, 225.5, 0.5)
		rises = 0.02 * (buttlines - 40.0)
		self.assertAlmostEqual(check.slope_at(buttlines, rises, 225.0), 0.02, places=6)
		self.assertAlmostEqual(check.slope_at(buttlines, rises, 130.0), 0.02, places=6)


class EntriesTest(unittest.TestCase):
	def test_entries(self):
		facts = {"about": "x", "overall": {"length": {"value": 1, "source": "a"}, "span": {"spread": {"value": 2, "source": "a"}}},
			"sections": [{"station": 70, "source": "b"}, {"station": 85, "source": "b"}],
			"gravity": [{"aircraft": "HARV", "station": 454.3, "source": "c"}],
			"layout": {"about": "y", "wing": {"value": 113}, "gear": {"nose": 1}}}
		self.assertEqual(check.entries(facts), ["overall.length", "overall.span.spread", "sections@70", "sections@85", "gravity@HARV", "layout.wing", "layout.gear"])

	def test_every_fact_is_measured_or_exempt(self):
		# The fact ids check.py measures, read from its source: literal ids, and
		# the per-station families it builds with f-strings
		source = (HERE / "check.py").read_text()
		start = source.index("EXEMPT = {")
		source = source[:start] + source[source.index("\n}\n", start) + 3 :]
		# the first argument of result() calls, and any quoted dotted path (fact
		# ids carried in tuples); a bare word such as "canopy" is a node's name
		measured = set(re.findall(r'result\(\s*"([^"]+)"', source)) | set(re.findall(r'"([a-z0-9_]+(?:\.[a-z0-9_]+)+)"', source))
		for family, key in (("sections", "sections"), ("lex.sections", "lex")):
			if f'f"{family}@{{' in source or f"f\"{family}@{{" in source:
				rows = check.FACTS[key] if key == "sections" else check.FACTS["lex"]["sections"]
				measured |= {f"{family}@{r['station']}" for r in rows}
		for fact in check.entries(check.FACTS):
			self.assertTrue(fact in measured or fact in check.EXEMPT, f"{fact}: neither measured nor exempt")
		for fact in check.EXEMPT:
			self.assertIn(fact, check.entries(check.FACTS), f"{fact}: exempt but not in facts.json")
			self.assertNotIn(fact, measured, f"{fact}: both measured and exempt")

	def test_no_key_twice(self):
		# a key written twice in one object reads as its last alone, and hides
		# the first from the build and the check alike
		twice = []

		def pairs(items):
			keys = [k for k, _ in items]
			twice.extend(sorted({k for k in keys if keys.count(k) > 1}))
			return dict(items)

		json.loads((HERE / "facts.json").read_text(), object_pairs_hook=pairs)
		self.assertEqual(twice, [])

	def test_no_fact_is_a_guess(self):
		# A shape no source shows is asked about, never guessed: any facts.json
		# text saying it is guessed ("by eye", "estimated", "not measured", "unseen": verify's GUESS) is a guess, which check.GUESSES must count
		# (check.GUESSES), and a sign-off names a text that still says it
		counts = guess_counts(check.FACTS)
		unsigned = [f"{p}: says it is guessed (verify's GUESS words), no source measured it and check.GUESSES does not enter it with what was guessed and why" for p in sorted(set(counts) - set(check.GUESSES))]
		stale = [f"{p}: signed off in check.GUESSES but no longer says it is guessed" for p in sorted(set(check.GUESSES) - set(counts))]
		grown = [f"{p}: holds {counts[p]} guesses where the sign-off covers {check.GUESSES[p][0]}: enter the new one in check.GUESSES" for p in sorted(set(counts) & set(check.GUESSES)) if counts[p] != check.GUESSES[p][0]]
		self.assertFalse(unsigned + stale + grown, "\n" + "\n".join(unsigned + stale + grown))


class ResultTest(unittest.TestCase):
	# A row fails on a NaN wherever it stands, its measurement, its expected
	# value or its tolerance (one taken off the model), as it does off tolerance;
	# within tolerance it passes
	def test_a_nan_anywhere_fails(self):
		nan = float("nan")
		self.assertFalse(check.failed(check.result("x", "within", 1.0, 1.05, 0.1)))
		self.assertTrue(check.failed(check.result("x", "off", 1.0, 1.2, 0.1)))
		for expected, measured, tolerance in ((nan, 1.0, 0.1), (1.0, nan, 0.1), (1.0, 1.0, nan)):
			self.assertTrue(check.failed(check.result("x", "nan", expected, measured, tolerance)), (expected, measured, tolerance))


class SwingTest(unittest.TestCase):
	# swing()'s worst reading against check.BENT: a level bottom bends none,
	# a bump of 0.05 in passes, and one of 0.35 in, 12 in long, fails
	class Bottom:
		# a flat skin at WL 70 across BL -45 to 45, a cosine bump `height`
		# inches deep and 12 in long centred on FS 576 under every buttline
		def __init__(self, height):
			self.height = height

		def cut(self, names, point, normal):
			s = point[0]
			across = np.linspace(-45.0, 45.0, 91)
			wl = 70.0 - (self.height * 0.5 * (1 + math.cos(math.pi * (s - 576.0) / 6.0)) if abs(s - 576.0) < 6.0 else 0.0)
			q = np.stack([np.full_like(across, s), np.full_like(across, wl), across], 1)
			return np.stack([q[:-1], q[1:]], 1).reshape(-1, 3)

	def read(self, height):
		return check.swing(self.Bottom(height), np.arange(546.0, 607.0, 1.0), (16.0, 30.0))

	def test_a_level_bottom_bends_none(self):
		rms, worst = self.read(0.0)
		self.assertLess(worst, 1e-6)

	def test_a_twentieth_of_an_inch_passes_and_a_third_fails(self):
		self.assertLess(self.read(0.05)[1], check.BENT)
		self.assertGreater(self.read(0.35)[1], check.BENT)


class CrosswiseTest(unittest.TestCase):
	# crosswise()'s worst reading: a level belly bends none, a soft groove 3 in
	# deep across BL -24 to 24 stays under the row's 12 deg, a V 3 in deep
	# over 8 in across exceeds it
	class Belly:
		def __init__(self, profile):
			self.profile = profile

		def cut(self, names, point, normal):
			s = point[0]
			across = np.linspace(-45.0, 45.0, 361)
			q = np.stack([np.full_like(across, s), self.profile(across), across], 1)
			return np.stack([q[:-1], q[1:]], 1).reshape(-1, 3)

	def read(self, profile):
		return check.crosswise(self.Belly(profile), np.arange(500.0, 511.0, 2.0), 20.0)

	def test_a_level_belly_bends_none(self):
		rms, worst, _ = self.read(lambda b: np.full_like(b, 76.0))
		self.assertLess(worst, 1e-6)

	def test_a_soft_groove_passes_and_a_v_fails(self):
		def groove(b):
			u = np.clip(np.abs(b) / 24.0, 0, 1)
			return 77.0 - 3.0 * u * u * (3 - 2 * u)
		self.assertLess(self.read(groove)[1], 12.0)
		self.assertGreater(self.read(lambda b: 77.0 - 3.0 * np.clip(np.abs(b) / 4.0, 0, 1))[1], 12.0)

	def test_it_says_where(self):
		_, _, where = self.read(lambda b: 77.0 - 3.0 * np.clip(np.abs(b - 6.0) / 4.0, 0, 1))
		self.assertEqual(where[0] % 2, 0.0)
		self.assertLess(abs(where[1] - 6.0), 4.5)


class ProvenanceTest(unittest.TestCase):
	# Our model's scripts never open the old model or the vendor downloads (the
	# plan's Provenance check): no line of their code names them.
	OURS = ["build.py", "stages.py", "check.py", "outline.py", "views.py", "fetch.py", "render.py",
		"../verify/model.py", "../verify/camera.py", "../verify/photos.py", "../verify/cast.py", "../verify/crop.py", "../verify/view.py"]
	FORBIDDEN = re.compile(r"downloads|fa18c-far|stores\.glb|fa18c\.glb|pose\.json|far\.py")

	def test_our_scripts_never_name_the_old_files(self):
		for name in self.OURS:
			for number, line in enumerate((HERE / name).read_text().splitlines(), 1):
				code = line.split("#", 1)[0]
				self.assertIsNone(self.FORBIDDEN.search(code), f"{name}:{number}: {line.strip()}")

	def test_no_script_gives_two_functions_one_name(self):
		# the later of two silently takes every call meant for the first
		for path in sorted(HERE.glob("*.py")):
			tree = ast.parse(path.read_text())
			for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]:
				names = [n.name for n in scope.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
				self.assertEqual(sorted(n for n in set(names) if names.count(n) > 1), [], f"{path.name}, {getattr(scope, 'name', 'the module')}")

	def test_the_rule_bites(self):
		self.assertIsNotNone(self.FORBIDDEN.search('ORIGINAL = HERE.parents[1] / "downloads" / "x.glb"'))
		self.assertIsNone(self.FORBIDDEN.search("blender -b -P build.py -- OUT.glb OUT.json"))


class GeometryTest(unittest.TestCase):
	def test_loops_and_area(self):
		square = np.array([[[0, 0], [2, 0]], [[2, 2], [2, 0]], [[2, 2], [0, 2]], [[0, 0], [0, 2]]], float)
		(loop,) = check.loops(square)
		self.assertEqual(len(loop), 5)
		self.assertAlmostEqual(check.shoelace(loop), 4.0)

	def test_loops_from_a_segment_part_way_along(self):
		# a cut's segments come in no order: a loop whose first-listed segment
		# lies part way along an open chain, the rest listed back to front,
		# still chains whole, walking back from that segment as well as on
		chain = np.array([[[2, 0], [3, 0]], [[1, 0], [2, 0]], [[0, 0], [1, 0]], [[3, 0], [4, 0]]], float)
		(loop,) = check.loops(chain)
		self.assertEqual([tuple(p) for p in loop], [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)])

	def test_outside_reads_past_the_outermost_skin_not_a_surface_inside_it(self):
		# a canopy's arch over a skin inside it whose top rises just above a
		# part's waterline near the centreline (the skin under the canopy's
		# bow): the part, inside the arch, stands outside nothing; one past
		# the arch reads its distance past it, and one over the top its height
		# over the top
		def arc(radius, wl, degrees):
			points = [[236.0, wl + radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a))] for a in range(-degrees, degrees + 1, 5)]
			return [p for pair in zip(points, points[1:]) for p in pair]
		hull = np.array(arc(10.0, 150.0, 90) + arc(9.5, 149.5, 40))
		self.assertEqual(check.outside(hull, np.array([[236.0, 158.9, 2.8], [236.0, 158.9, -2.8]])), 0.0)
		self.assertAlmostEqual(check.outside(hull, np.array([[236.0, 158.9, 5.5]])), 5.5 - math.sqrt(100 - 8.9 ** 2), delta=0.05)
		self.assertAlmostEqual(check.outside(hull, np.array([[236.0, 160.5, 0.0]])), 0.5)

	def test_inverted_finds_a_closed_island_turned_inward(self):
		# a box turned out passes, the same box turned in is found with its
		# volume, and beside an outward one only the inward island counts,
		# far from the origin as a part's islands lie
		v, f = box((400, 100, 30), (410, 102, 33))
		out = np.asarray(v, float)[np.asarray(f)]
		inward = out[:, ::-1]
		self.assertEqual(check.inverted(out), [])
		(volume,) = check.inverted(inward)
		self.assertAlmostEqual(volume, -60.0, places=6)
		self.assertEqual(len(check.inverted(np.concatenate([out + [0, 0, 20], inward]))), 1)

	def test_inverted_judges_an_island_without_faces_touching_it_at_corners(self):
		# a thin closed slab turned out (the cabin scoop's door), with a broad
		# flap at each side touching it at one corner and sharing none of its
		# edges, facing each other: joined at the corners, the three enclose
		# -47 in3 wherever the volume is taken from; judged as the build's
		# islands are, the slab stands alone, turned out
		v, f = box((400, 100, 30), (410, 100.1, 33))
		slab = np.asarray(v, float)[np.asarray(f)]
		flaps = np.array([[[400, 100, 33], [400, 110, 33], [410, 110, 33]], [[400, 100, 30], [410, 110, 30], [400, 110, 30]]], float)
		self.assertEqual(check.inverted(np.concatenate([slab, flaps])), [])

	def test_inverted_leaves_an_island_pressed_flat_unjudged(self):
		# the simple cockpit's trim lays a large piece's corner past the wall
		# onto it: a box pressed to a millionth of an inch, turned in, has no
		# inside to turn; one a hundredth of an inch thick, as thin as the
		# cockpit's thinnest pieces, is still judged
		for thick, found in ((1e-6, 0), (0.01, 1)):
			v, f = box((400, 100, 30), (400.06, 100.025, 30 + thick))
			inward = np.asarray(v, float)[np.asarray(f)][:, ::-1]
			self.assertEqual(len(check.inverted(inward, thinnest=0.001)), found, thick)

	def test_inverted_leaves_an_open_shell_unjudged(self):
		# a box with one end left open turned in, as an inlet's skin and duct
		# or a well are open shells: its volume swings with the origin, so it
		# is not judged
		v, f = box((400, 100, 30), (410, 102, 33))
		inward = np.asarray(v, float)[np.asarray(f)][:, ::-1]
		ends = np.abs(inward[:, :, 0] - 400).max(axis=1) < 1e-9
		self.assertEqual(ends.sum(), 2)
		self.assertEqual(check.inverted(inward[~ends]), [])

	def test_leading_sweep(self):
		# an untapered wing's leading edge sweeps as its quarter chord does
		self.assertAlmostEqual(check.leading_sweep(30, 4, 1.0), 30)
		self.assertGreater(check.leading_sweep(20, 3.5, 0.35), 20)

	def test_jet_cuts_in_stations(self):
		with tempfile.TemporaryDirectory() as d:
			path = Path(d) / "m.glb"
			# a box from FS 400 to 500, WL 100 to 120, BL -10 to 10 (model frame: x = (456 - FS) in, y = WL - 105, z = BL)
			i = 0.0254
			glb(path, [{"name": "fuselage", "mesh": box(((456 - 500) * i, -5 * i, -10 * i), ((456 - 400) * i, 15 * i, 10 * i))}])
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			jet = check.Jet(path, Path(d) / "m.json")
			q = jet.cut(["fuselage"], [450, 100, 0], [1, 0, 0])
			np.testing.assert_allclose(q[:, 0], 450, atol=1e-6)
			self.assertAlmostEqual(q[:, 1].max() - q[:, 1].min(), 20, places=4)
			self.assertAlmostEqual(q[:, 2].max(), 10, places=4)
			with self.assertRaises(KeyError):
				jet.tris(["wing_inner_right"])
			# an empty selection is a missing part, reported, not a crash
			with self.assertRaises(KeyError):
				jet.tris([])

	def test_a_jet_short_of_parts_reports_every_group(self):
		# Every check run on a model of one box: each group either measures or
		# reports what it could not (a missing part, or nothing left to measure
		# in a cut or a selection), and the run as a whole never raises
		with tempfile.TemporaryDirectory() as d:
			path = Path(d) / "m.glb"
			i = 0.0254
			glb(path, [{"name": "fuselage", "mesh": box(((456 - 500) * i, -5 * i, -10 * i), ((456 - 400) * i, 15 * i, 10 * i))}])
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			jet = check.Jet(path, Path(d) / "m.json")
			rows = list(check.checks(jet))
			missing = [r for r in rows if "missing" in r]
			self.assertTrue(missing)
			for r in rows:
				self.assertTrue("missing" in r or {"expected", "measured", "tolerance"} <= set(r), r)
			# a draft carries no atlas: its paint goes unchecked rather than failing
			self.assertFalse([r for r in rows if r["fact"].startswith("paint") or r["fact"] == "layout.stencils"])

	def test_only_runs_the_groups_it_names(self):
		# --only (chosen()): the groups whose fact is named, exactly, and every
		# group without it
		self.assertTrue(check.chosen("layout.motion", []))
		self.assertTrue(check.chosen("layout.motion", ["layout.motion"]))
		self.assertTrue(check.chosen("layout", ["wing", "layout"]))
		self.assertFalse(check.chosen("layout.motion", ["layout"]))
		self.assertFalse(check.chosen("layout", ["layout.motion"]))
		with tempfile.TemporaryDirectory() as d:
			path = Path(d) / "m.glb"
			i = 0.0254
			glb(path, [{"name": "fuselage", "mesh": box(((456 - 500) * i, -5 * i, -10 * i), ((456 - 400) * i, 15 * i, 10 * i))}])
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			jet = check.Jet(path, Path(d) / "m.json")
			every, seen = list(check.checks(jet)), set()
			some = list(check.checks(jet, ["overall"], seen))
			# the one group's rows alone, the same as a whole run gives them
			self.assertTrue(some)
			self.assertEqual(some, [r for r in every if r["fact"].startswith("overall")])
			# every group is seen, run or not
			self.assertTrue({"overall", "layout.motion", "paint", "wing"} <= seen)
			# a name no group has fails the run, naming the groups
			run = subprocess.run([sys.executable, "-I", str(Path(check.__file__)), str(path), str(Path(d) / "m.json"), "--only", "overall,wings"], capture_output=True, text=True)
			self.assertNotEqual(run.returncode, 0)
			self.assertIn("--only wings: no group of that name", run.stderr)
			self.assertIn("layout.motion", run.stderr)


class UnoccludedTest(unittest.TestCase):
	# The ambient occlusion check.py casts as build.py's lend() does
	# (unoccluded()), at a point facing up: an open sky with a floor 200 in
	# below, lying on a floor, under a roof 40 in up, under the roof with a
	# round hole 40 in across overhead (half the cosine-weighted sky; 0.29
	# were the rays spread evenly over the hemisphere)
	@staticmethod
	def plane(z, big=1e4):
		return np.array([[[-big, -big, z], [big, -big, z], [big, big, z]], [[-big, -big, z], [big, big, z], [-big, big, z]]])

	def cast(self, tris):
		return float(check.unoccluded(tris, np.array([[0.0, 0.0, 0.0]]), np.array([[0.0, 0.0, 1.0]]))[0])

	def test_an_open_sky_is_unoccluded_and_a_roof_hides_it_all(self):
		self.assertEqual(self.cast(self.plane(-200.0)), 1.0)
		self.assertEqual(self.cast(self.plane(40.0)), 0.0)

	def test_a_point_on_a_face_is_not_shaded_by_that_face(self):
		self.assertEqual(self.cast(self.plane(0.0)), 1.0)

	def test_a_face_a_hair_over_the_point_does_not_shade_it(self):
		# a thousandth of an inch up, inside the tenth of a millimetre the
		# rays start off the face, as build.py's do
		self.assertEqual(self.cast(np.concatenate([self.plane(0.0), self.plane(0.001)])), 1.0)

	def test_a_hole_overhead_passes_its_share_of_the_cosine_weighted_sky(self):
		ring = [(40 * math.cos(2 * math.pi * k / 256), 40 * math.sin(2 * math.pi * k / 256)) for k in range(256)]
		quads = [((x0, y0, 40.0), (x1, y1, 40.0), (1e4 * x1, 1e4 * y1, 40.0), (1e4 * x0, 1e4 * y0, 40.0)) for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])]
		holed = np.array([t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))])
		self.assertAlmostEqual(self.cast(holed), 0.5, delta=0.04)


class AcrossTest(unittest.TestCase):
	# The points a narrow strip's light is judged at (check.across()), at a
	# triangle's middle from its longest edge to the side opposite
	def test_they_run_from_the_longest_edge_to_the_side_opposite_at_the_middle(self):
		# a sliver 6 long and 0.3 across, its far corner a third of the way
		# along: its middle (8/3 along) lies past that corner, so the far end
		# is on the side from the far corner to the long edge's end
		t = np.array([[0.0, 0.0, 0.0], [6.0, 0.0, 0.0], [2.0, 0.3, 0.0]])
		points = check.across(t)
		self.assertEqual(points.shape, (5, 3))
		np.testing.assert_allclose(points[:, 0], 8 / 3)
		np.testing.assert_allclose(points[0], [8 / 3, 0.0, 0.0], atol=1e-12)
		np.testing.assert_allclose(points[-1, 1], 0.25)
		np.testing.assert_allclose(np.diff(points[:, 1]), 0.25 / 4)

	def test_a_far_corner_past_the_middle_puts_the_far_end_on_the_side_from_the_start(self):
		t = np.array([[0.0, 0.0, 0.0], [6.0, 0.0, 0.0], [4.0, 0.3, 0.0]])
		points = check.across(t)
		np.testing.assert_allclose(points[:, 0], 10 / 3)
		np.testing.assert_allclose(points[-1], [10 / 3, 0.25, 0.0], atol=1e-12)


class BuriedTest(unittest.TestCase):
	# A flush lens's outer face under the skin it stands on (check.buried()),
	# on models of boxes: a lens plate on the right at BL 50-50.2 and a
	# carrier reaching out to BL 50 (the lens clear of it) or to BL 51 over
	# the lens's upper half (that half under its skin)
	def jet(self, d, reach):
		i = 0.0254
		model = lambda lo, hi: box(((456 - hi[0]) * i, (lo[1] - 105) * i, lo[2] * i), ((456 - lo[0]) * i, (hi[1] - 105) * i, hi[2] * i))
		glb(Path(d) / "m.glb", [{"name": "lex_right", "mesh": model(reach[0], reach[1])},
			{"name": "lamp_position_lex_right", "mesh": model((383.0, 116.6, 50.0), (385.0, 118.6, 50.2))}])
		(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
		return check.Jet(Path(d) / "m.glb", Path(d) / "m.json")

	def share(self, reach):
		with tempfile.TemporaryDirectory() as d:
			return check.buried(self.jet(d, reach), "lamp_position_lex_right", "lex_right", np.array([0.0, 0.0, 1.0]))

	def test_a_lens_on_its_face_is_whole(self):
		self.assertEqual(self.share(((370.0, 110.0, 0.0), (400.0, 125.0, 50.0))), 0.0)

	def test_a_lens_half_under_the_skin_reads_half(self):
		self.assertAlmostEqual(self.share(((370.0, 117.6, 0.0), (400.0, 125.0, 51.0))), 0.5, places=6)

	def test_the_edge_of_a_lens_on_a_slope_that_flares_below_it_is_not_its_face(self):
		# the skin falls 2 in for each inch out, then runs out level a tenth
		# of an inch below the lens: the wall along the lens's lower edge looks out onto it
		prism = lambda section, f0, f1: box_section(f0, f1, lambda station: section[::-1])
		out = np.array([1, 2]) / math.sqrt(5)   # up and out of the slope
		on = lambda w: np.array([w, 50 + (118 - w) / 2])
		with tempfile.TemporaryDirectory() as d:
			glb(Path(d) / "m.glb", [{"name": "lex_right", "mesh": prism([on(120), on(116), (116, 60), (110, 60), (110, 40), (120, 40)], 370, 400)},
				{"name": "lamp_position_lex_right", "mesh": prism([on(118) - out * 0.01, on(118) + out * 0.05, on(116.1) + out * 0.05, on(116.1) - out * 0.01], 383, 385)}])
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			jet = check.Jet(Path(d) / "m.glb", Path(d) / "m.json")
			self.assertEqual(check.buried(jet, "lamp_position_lex_right", "lex_right", np.array([0.0, 0.0, 1.0])), 0.0)


class LegTest(unittest.TestCase):
	# The main legs' crossings signed off (check.afoot(), check.overhead())
	def test_the_feet_cross_from_their_own_starts(self):
		casting = frozenset(("gear_left_casting", "gear_door_inner_left"))
		spool = frozenset(("gear_door_inner_right", "gear_right_spool"))
		self.assertEqual(check.afoot(casting, [3.9, 4.1, 7.6], 4.2).tolist(), [False, True, True])
		self.assertEqual(check.afoot(spool, [3.2, 3.4, 4.1], 4.2).tolist(), [False, True, True])

	def test_only_the_foots_own_parts_and_door_may_cross(self):
		for side in ("left", "right"):
			self.assertEqual({p for p in check.FOOTED if f"gear_{side}_spool" in p}, {frozenset((f"gear_{side}_spool", f"gear_door_inner_{side}"))})
		self.assertNotIn(frozenset(("gear_left_strut", "gear_door_inner_left")), check.FOOTED)

	def test_a_leg_counts_under_its_bays_roof_only(self):
		ring = [(s, w, b) for s, top in ((460.0, 86.0), (530.0, 92.0)) for w, b in ((74.0, 3.0), (top, 10.0), (top, 30.0), (top + 5.0, 41.0))]
		tops = {"left": check.roofs(np.array(ring) * [1, 1, -1]), "right": check.roofs(np.array(ring))}
		self.assertEqual([v.tolist() for v in tops["left"]], [[460.0, 530.0], [86.0, 92.0]])
		hits = np.array([(495.0, 88.6, -20.0), (495.0, 88.8, -20.0), (460.0, 85.8, -20.0), (530.0, 87.0, -33.0)])
		for other in ("inlet_left", "well_main_left"):
			self.assertEqual(check.overhead(("gear_left_strut", other), hits, tops).tolist(), [False, True, True, False])
		for pair in (("gear_left_strut", "fuselage"), ("gear_left_strut", "inlet_right"), ("gear_right_wheel", "well_main_left"), ("gear_left_strut", "gear_left_brace")):
			self.assertFalse(check.overhead(pair, hits, tops).any(), pair)

	def test_a_fast_turn_reads_looser_off_the_legs_share(self):
		rows = [[0, 0.0], [0.65, 13.0], [0.8, 16.0], [0.9, 76.0], [1.0, 66.0]]
		slack = 2 * math.degrees(0.0005) / 120.0
		for up, pace in ((0.65, 20.0), (0.8, 600.0), (0.9, 600.0), (1.0, 100.0)):
			self.assertAlmostEqual(check.paced(rows, up, 120.0), pace * slack, 6)
		self.assertLess(check.paced(rows, 0.8, 120.0), 0.3)

	def test_a_leg_in_the_duct_is_open_only_ahead(self):
		# a bay's hull open at its front: what stands in it over the roof
		# passes, for a main leg's part alone, and nothing past a side of it
		(a, b), (c, d), (e, f) = (400.0, 560.0), (70.0, 105.0), (-45.0, 0.0)
		quad = lambda p, q, r, s: [(p, q, r), (p, r, s)]
		hull = np.array(quad((a, c, e), (b, c, e), (b, c, f), (a, c, f)) + quad((a, d, e), (b, d, e), (b, d, f), (a, d, f)) +
			quad((a, c, e), (b, c, e), (b, d, e), (a, d, e)) + quad((a, c, f), (b, c, f), (b, d, f), (a, d, f)) + quad((b, c, e), (b, c, f), (b, d, f), (b, d, e)))
		tops = {side: (np.array([440.0, 540.0]), np.array([90.0, 90.0])) for side in ("left", "right")}
		points = np.array([(500.0, 96.0, -20.0), (500.0, 85.0, -20.0), (500.0, 106.0, -20.0), (500.0, 96.0, -46.0), (500.0, 96.0, 1.0)])
		self.assertFalse(check.enclosed(points, hull).any())
		self.assertEqual(check.ducted("gear_left_wheel", points, hull, tops).tolist(), [True, False, False, False, False])
		self.assertFalse(check.ducted("gear_nose_strut", points, hull, tops).any())
		self.assertEqual(check.ducted("gear_left_wheel", points[:0], hull, tops).tolist(), [])


class CastEdgeTest(unittest.TestCase):
	# A closed door's free edge against the photos' casts (check.cast_edge):
	# a flat door from FS 233 to 280, hinged at BL 6, its free edge at BL
	# -8.25, or tapering in to -6.8 at its aft end as the old door did, cut
	# across at a station as two corners only, the edge's ends, as a door
	# whose edge runs along the skin's grid is
	CAST = {"a": [[234.4, -8.33], [275.5, -8.31]], "b": [[241.1, -7.81], [278.9, -8.07]]}

	def section(self, aft=-8.25):
		def cut(fs):
			if not 233.0 <= fs <= 280.0:
				return np.zeros((0, 3))
			return np.array([[fs, 87.0, -8.25 + (aft + 8.25) * (fs - 233.0) / 47.0], [fs, 87.0, 6.0]])
		return cut

	def test_reads_the_free_edge_at_each_cast(self):
		rows = check.cast_edge(self.section(), self.CAST)
		self.assertEqual([(p, fs) for p, fs, _, _ in rows], [("a", 234.4), ("a", 275.5), ("b", 241.1), ("b", 278.9)])
		for _, _, want, got in rows:
			self.assertAlmostEqual(got, -8.25, places=6)
			self.assertLess(abs(got - want), 0.5)

	def test_a_tapered_edge_misses_the_aft_casts(self):
		rows = {(p, fs): got - want for p, fs, want, got in check.cast_edge(self.section(aft=-6.79), self.CAST)}
		self.assertGreater(rows[("b", 278.9)], 0.5)
		self.assertGreater(rows[("a", 275.5)], 0.5)

	def test_a_station_the_door_does_not_reach_is_an_error(self):
		with self.assertRaises(KeyError):
			check.cast_edge(self.section(), {"a": [[300.0, -8.3]]})


class HingedTest(unittest.TestCase):
	# Each hinged surface's seam (check.hinged(), build.py hinges()): a panel
	# FS 500-520 and two surfaces behind it side by side, FS 520-530, the
	# first outboard (BL 80-100) and the second inboard (BL 60-80), each
	# lying against the panel's aft face and against each other at BL 80;
	# WL 110-112, on both sides
	FAMILY = [("panel", ("first", "second"))]

	def jet(self, folder, second=(520.0, 530.0), aft=0.0):
		# the panel and surfaces as a jet in `folder`, `aft` inches further aft
		nodes = []
		for side, sign in (("left", -1), ("right", 1)):
			ends = lambda a, b: (min(sign * a, sign * b), max(sign * a, sign * b))
			for name, (f0, f1), (b0, b1) in (("panel", (500, 520), (60, 100)), ("first", (520, 530), (80, 100)), ("second", second, (60, 80))):
				lo, hi = ends(b0, b1)
				nodes.append({"name": f"{name}_{side}", "mesh": box_mesh([f0 + aft, 110, lo], [f1 + aft, 112, hi])})
		path, points = Path(folder) / "m.glb", Path(folder) / "m.json"
		glb(path, nodes)
		points.write_text(json.dumps({"joints": {}, "points": {}}))
		return check.Jet(path, points)

	def seams(self, second=(520.0, 530.0)):
		with tempfile.TemporaryDirectory() as d:
			return check.hinged(self.jet(d, second), self.FAMILY)

	def test_each_draws_its_edge_with_the_panel_and_the_first_the_edge_they_share(self):
		# the first: round its face on the panel's (top, bottom and outer end;
		# the inner corner lies between two faces lying on parts) and round
		# its face on the second's; the second: round its face on the panel's
		# alone, the edge the two share drawn once, by the first
		seams = self.seams()
		for side, sign in (("left", -1), ("right", 1)):
			first, ups = seams[f"first_{side}"]
			second, _ = seams[f"second_{side}"]
			self.assertEqual((len(first), len(second)), (6, 3), side)
			on_panel = lambda s: np.allclose(s[:, 0], 520.0)
			on_second = lambda s: np.allclose(s[:, 2], sign * 80.0)
			self.assertTrue(all(on_panel(s) or on_second(s) for s in first), first)
			self.assertEqual(sum(on_second(s) for s in first), 3)
			self.assertTrue(all(on_panel(s) and not on_second(s) for s in second), second)
			# each with its open face's normal: up along the top, down along the bottom
			for s, up in zip(first, ups):
				if np.allclose(s[:, 1], 112.0):
					np.testing.assert_allclose(up, [0.0, 1.0, 0.0], atol=1e-6)
				if np.allclose(s[:, 1], 110.0):
					np.testing.assert_allclose(up, [0.0, -1.0, 0.0], atol=1e-6)

	def test_a_surface_standing_off_its_panel_is_refused(self):
		# the second a tenth of an inch aft of the panel lies only on the first,
		# whose seam that is: none of its own to draw
		with self.assertRaisesRegex(ValueError, "second_left lies against none"):
			self.seams(second=(520.1, 530.1))

	def test_the_tones_step_across_a_seam_as_the_build_lays_them(self):
		# the panels' tones check.py reads the paint over (laid()) step across
		# the first's seam as finish.tones() steps them across the seams
		# hinged() finds, keyed by each surface's name: the panel's top 2 in
		# ahead of it and the first's 2 in behind it apart, the skin 30 in
		# off both at 1, the photos' wear aside. Far aft of the jet (FS 1200-1230), where no line
		# layout.panels gives reaches
		finish = check.finishing()
		wear = check.FACTS["layout"]["weathering"]
		points = np.array([[1218.0, 112.0, -90.0], [1222.0, 112.0, -90.0], [1260.0, 112.0, -90.0]])
		normals = np.tile([0.0, 1.0, 0.0], (3, 1))
		with tempfile.TemporaryDirectory() as d, mock.patch.object(check, "HINGED", self.FAMILY), mock.patch.object(check, "shown", lambda points, normals: np.ones(len(points))):
			jet = self.jet(d, aft=700.0)
			tone = check.laid(jet, points, normals)
			seams = check.hinged(jet)
		segments = np.concatenate([s for s, _ in seams.values()])
		keys = np.concatenate([np.full(len(s), finish.named(n)) for n, (s, _) in seams.items()])
		blender = lambda v: np.stack([-v[..., 0], -v[..., 2], v[..., 1]], -1)
		want = finish.tones(blender(points), blender(normals), blender(segments), finish.joined(segments, keys), wear["tone"], wear["reach"])
		np.testing.assert_allclose(tone, want, atol=1e-9)
		self.assertGreater(abs(tone[0] - tone[1]), 0.001, tone)
		self.assertAlmostEqual(tone[2], 1.0, places=9)

	def test_the_dirt_along_a_seam_as_the_build_lays_it(self):
		# points half an inch from the first's seam along it: the tones there
		# by the dirt finish.grimed() lodges, which comes and goes by where on
		# the jet it lies, in the build's own inches (x forward, y port and z
		# up from the engine's origin)
		finish, wear = check.finishing(), check.FACTS["layout"]["weathering"]
		points = np.stack([np.full(40, 1219.5), np.full(40, 112.0), np.linspace(-99, -81, 40)], -1)
		normals = np.tile([0.0, 1.0, 0.0], (40, 1))
		with tempfile.TemporaryDirectory() as d, mock.patch.object(check, "HINGED", self.FAMILY), mock.patch.object(check, "shown", lambda points, normals: np.ones(len(points))):
			jet = self.jet(d, aft=700.0)
			dirty = check.laid(jet, points, normals)
			with mock.patch.object(finish, "grimed", lambda points, segments, spec: np.ones(len(points))):
				clean = check.laid(jet, points, normals)
			segments = np.concatenate([q for q, _ in check.hinged(jet).values()])
		inches = lambda v: np.stack([456 - v[..., 0], -v[..., 2], v[..., 1] - 105], -1)
		np.testing.assert_allclose(dirty / clean, finish.grimed(inches(points), inches(segments), wear["seams"]), atol=1e-9)
		self.assertGreater(np.ptp(dirty / clean), 0.01)


class PlacesTest(unittest.TestCase):
	# The measures the wheels' faces and the gear's fittings are judged by:
	# how far the worst place the facts give stands from what is built
	FACE = {"flange": 0.6, "wall": 7.4, "recess": 1.0, "holes": {"count": 5, "size": [1.6, 2.4], "radius": 5.0},
		"rim": [[8.1, 0.1]], "bolts": {"count": 5, "radius": 3.0, "diameter": 0.5, "stud": [0.2, 0.6]}, "valves": {"count": 2, "radius": 6.5, "diameter": 0.6, "height": 0.4}, "plate": {"radius": 2.6, "lobe": 0.4, "thickness": 0.2}, "cap": [[2.0, 0.6], [1.0, 1.1]]}

	def built(self, turn=0.0, **changes):
		# the corners a wheel with this face has, its first spoke `turn` degrees round
		places, _ = check.wheel_face(dict(self.FACE, **changes), 4.0, 9.0)
		out = []
		for points, reach in places:
			for p in points:
				p = np.asarray(p, float)
				out += [p] if not reach else [p + reach * np.array([math.cos(a), math.sin(a), 0]) for a in np.arange(0, 2 * math.pi, math.pi / 8)]
		c, n = math.cos(math.radians(turn)), math.sin(math.radians(turn))
		return np.array(out) @ np.array([[c, n, 0], [-n, c, 0], [0, 0, 1]])

	def test_the_worst_place_is_measured(self):
		built = [[0, 0, 0], [5, 0, 0]]
		self.assertAlmostEqual(check.astray(built, [[0, 0, 0], [5, 0, 0.3]]), 0.3)
		# a round's rim alone built: its middle stands the reach off it
		rim = [[2 * math.cos(a), 2 * math.sin(a), 0] for a in np.arange(0, 2 * math.pi, math.pi / 8)]
		self.assertAlmostEqual(check.astray(rim, [[0, 0, 0]], 2.0), 0.0)
		self.assertAlmostEqual(check.astray(rim, [[0, 0, 0]], 1.8), 0.2)
		# standing its own width to one side, its nearest corner still the reach off
		self.assertGreater(check.astray(np.add(rim, [4, 0, 0]), [[0, 0, 0]], 2.0), 1.0)
		with self.assertRaises(KeyError):
			check.astray([], [[0, 0, 0]])

	def test_a_place_inside_metal_is_not_judged(self):
		# in the middle of a block no view reaches it; outside it, or with the
		# block's top off, one does
		block = (lambda v, f: v[f])(*box((0.0, 0.0, 0.0), (4.0, 2.0, 2.0)))
		self.assertTrue(check.covered([2.0, 1.0, 1.0], block))
		self.assertFalse(check.covered([2.0, 3.0, 1.0], block))
		self.assertFalse(check.covered([2.0, 1.0, 1.0], block[(block[:, :, 1] < 2).any(1)]))

	def test_places_no_view_reaches_are_left_out(self):
		# what is built has corners at three places of five: one of the others
		# lies inside the block round it, the last in the open. The covered one
		# is left out, the open one is the miss; a place covered but on its
		# metal is kept
		block = (lambda v, f: v[f])(*box((0.0, 0.0, 0.0), (4.0, 2.0, 2.0)))
		built, places = [[6.0, 0.0, 0.0], [7.0, 0.0, 0.0], [1.0, 1.0, 1.0]], [[6.0, 0.0, 0.0], [7.0, 0.0, 0.0], [1.0, 1.0, 1.05], [3.0, 1.0, 1.0], [8.5, 0.0, 0.0]]
		np.testing.assert_allclose(check.judged(built, places, block), [places[0], places[1], places[2], places[4]])
		self.assertAlmostEqual(check.mislaid(built, places, block), 1.5)
		self.assertAlmostEqual(check.mislaid(built, places[:4], block), 0.05)
		# with most of them covered there is nothing left to judge by
		with self.assertRaises(KeyError):
			check.mislaid(built, [places[0], [3.0, 1.0, 1.0], [2.5, 1.0, 1.0]], block)

	def test_a_wheel_is_judged_at_the_turn_that_fits_it(self):
		places, caps = check.wheel_face(self.FACE, 4.0, 9.0)
		self.assertAlmostEqual(check.dialled(self.built(), places, 5), 0.0, places=6)
		self.assertAlmostEqual(check.dialled(self.built(turn=31.0), places, 5), 0.0, places=6)
		# the caps apart, each its rim's radius and how far out along the axis
		np.testing.assert_allclose(caps, [(1.0, 4.0 * 0.7 - 1.0 + 0.6), (0.5, 4.0 * 0.7 - 1.0 + 1.1)])

	def test_a_dished_web_carries_its_holes_nuts_and_valves(self):
		dish = {"dish": [[4.0, 0.2], [6.0, 0.6], [7.4, 0.9]]}
		self.assertEqual([check.dished(self.FACE, 5.0), check.dished({**self.FACE, **dish}, self.FACE["cap"][0][0] / 2)], [0.0, 0.0])
		np.testing.assert_allclose([check.dished({**self.FACE, **dish}, r) for r in (4.0, 5.0, 7.4, 9.0)], [0.2, 0.4, 0.9, 0.9])
		places, _ = check.wheel_face({**self.FACE, **dish}, 4.0, 9.0)
		self.assertAlmostEqual(check.dialled(self.built(**dish), places, 5), 0.0, places=6)
		self.assertGreater(check.dialled(self.built(), places, 5), 0.3)

	def test_a_face_built_otherwise_is_seen(self):
		places, _ = check.wheel_face(self.FACE, 4.0, 9.0)
		for what, change in {"the flange": {"flange": 0.9}, "the wall": {"wall": 7.8}, "the web's depth": {"recess": 1.3}, "the holes' width": {"holes": {"count": 5, "size": [2.2, 2.4], "radius": 5.0}},
			"the holes' height": {"holes": {"count": 5, "size": [1.6, 3.0], "radius": 5.0}}, "the holes' place": {"holes": {"count": 5, "size": [1.6, 2.4], "radius": 5.4}},
			"the bolts' ring": {"bolts": {"count": 5, "radius": 3.4, "diameter": 0.5, "stud": [0.2, 0.6]}}, "the bolts": {"bolts": {"count": 5, "radius": 3.0, "diameter": 1.1, "stud": [0.2, 0.6]}},
			"their studs": {"bolts": {"count": 5, "radius": 3.0, "diameter": 0.5, "stud": [0.2, 1.0]}}, "the rim's wall": {"rim": [[8.1, -0.3]]}, "its rings": {"rim": [[7.8, 0.1]]},
			"the valves": {"valves": {"count": 2, "radius": 6.5, "diameter": 0.6, "height": 0.8}}, "their place": {"valves": {"count": 2, "radius": 6.9, "diameter": 0.6, "height": 0.4}},
			"the plate": {"plate": {"radius": 3.0, "lobe": 0.4, "thickness": 0.2}}, "its lobes": {"plate": {"radius": 2.6, "lobe": 0.8, "thickness": 0.2}},
			"its thickness": {"plate": {"radius": 2.6, "lobe": 0.4, "thickness": 0.5}}}.items():
			with self.subTest(what):
				self.assertGreater(check.dialled(self.built(**change), places, 5), 0.15)

	def test_a_pod_on_a_leaning_fin_measures_its_own_height(self):
		# 3 in up the fin's plane and 2 in proud of each face, on a fin leaning out 20 degrees
		cant = math.radians(20)
		up, out = np.array([0, 1.0, math.tan(cant)]), np.array([0, -math.sin(cant), math.cos(cant)])
		ring = np.array([up * (1.5 * math.sin(a)) + out * (2.0 * math.cos(a)) for a in np.radians(np.arange(0, 360, 5))]) + [640, 200, 65]
		self.assertGreater(np.ptp(ring[:, 1]), 3.2)
		self.assertAlmostEqual(check.tall(ring, cant), 3.0, places=2)
		self.assertAlmostEqual(check.tall(ring * [1, 1, -1], cant), 3.0, places=2)


class RootTest(unittest.TestCase):
	# The wing root's rows (check.py root(), layout.wing root and layout.lex
	# aft): the skin's top over a station and buttline is the highest surface
	# there (skin_top()), and a section's thickness is read off its lower half,
	# so the root's upper skin standing above its airfoil leaves the cited
	# thickness as it is (thickness())
	@staticmethod
	def plate(waterline, fs=(400, 500), bl=(40, 60)):
		a, b, c, d = [fs[0], waterline, bl[0]], [fs[1], waterline, bl[0]], [fs[1], waterline, bl[1]], [fs[0], waterline, bl[1]]
		return np.array([[a, b, c], [a, c, d]], float)

	def test_the_skin_top_is_the_highest_surface_over_the_point(self):
		both = np.concatenate([self.plate(110.0), self.plate(115.0)])
		self.assertAlmostEqual(check.skin_top(both, 450.0, 50.0), 115.0)
		self.assertAlmostEqual(check.skin_top(self.plate(110.0), 450.0, 50.0), 110.0)

	def test_a_sloping_skin_reads_its_height_at_the_point(self):
		sloped = np.array([[[400, 100, 40], [500, 120, 40], [500, 120, 60]], [[400, 100, 40], [500, 120, 60], [400, 100, 60]]], float)
		self.assertAlmostEqual(check.skin_top(sloped, 425.0, 50.0), 105.0)

	def test_no_skin_over_the_point_reads_none(self):
		self.assertIsNone(check.skin_top(self.plate(110.0), 450.0, 70.0))

	@staticmethod
	def section(bump=0.0):
		# a symmetric 5% section of 100 in chord at WL 100 (its thickest at 0.4,
		# a NACA 65A's), optionally a bump on its upper skin around 0.3
		xs = np.linspace(0, 1, 201)
		half = np.where(xs <= 0.4, 2.5 * np.sin(np.pi / 2 * xs / 0.4), 2.5 * np.cos(np.pi / 2 * (xs - 0.4) / 0.6))
		upper = half + bump * np.exp(-((xs - 0.3) / 0.1) ** 2)
		q = np.concatenate([np.stack([400 + 100 * xs, 100 + upper, np.full_like(xs, 56.9)], 1), np.stack([400 + 100 * xs, 100 - half, np.full_like(xs, 56.9)], 1)])
		return q

	def test_a_symmetric_section_reads_its_thickness_and_where(self):
		share, where = check.thickness(self.section())
		self.assertAlmostEqual(share, 0.05, places=3)
		self.assertAlmostEqual(where, 0.4, delta=0.02)

	def test_an_upper_skin_standing_above_the_airfoil_leaves_the_thickness_as_cited(self):
		share, _ = check.thickness(self.section(bump=3.0))
		self.assertAlmostEqual(share, 0.05, places=3)


class PanelLinesTest(unittest.TestCase):
	# Every panel line layout.panels gives against the skin (check.panel_lines()):
	# those cast by hand and mirrored, and those marked in the photos (cast)
	# with the mirror images of those marked "mirror", each keyed as build.py
	# given_lines() counts them, so a row names the line the paint would
	# refuse; on a plate of skin at WL 120
	plate = np.array([[[590, 120, -60], [710, 120, -60], [710, 120, 60]], [[590, 120, -60], [710, 120, 60], [590, 120, 60]]], float)
	panels = {"lines": [[[610, 120, 10], [620, 120, 10]]], "mirrored": [[[630, 120, 20], [640, 120, 20]]],
		"cast": [{"name": "on", "points": [[650, 120, 30], [660, 120, 30]], "mirror": True},
			{"name": "off", "points": [[670, 122, 40], [680, 122, 40]], "mirror": False}],
		"joints": [[[690, 120, -10], [690, 120, 10]]]}

	def rows(self, panels, plate=None):
		return {r["what"].split(" (")[0]: r for r in check.panel_lines(self.plate if plate is None else plate, panels)}

	def test_a_marked_line_off_the_skin_fails_under_the_key_the_build_gives_it(self):
		# 0 the hand-cast line, 1 and 2 the mirrored one's two sides, 3 and 4
		# the marked ones, 5 the first's mirror image, 6 the joint
		rows = self.rows(self.panels)
		self.assertEqual(sorted(rows), [f"panel line {k}" for k in range(7)])
		self.assertTrue(check.failed(rows["panel line 4"]))
		self.assertAlmostEqual(rows["panel line 4"]["measured"], 2.0, places=6)
		self.assertFalse(any(check.failed(rows[f"panel line {k}"]) for k in (0, 1, 2, 3, 5, 6)))

	def test_its_key_is_the_one_build_py_counts(self):
		tree = ast.parse((HERE / "build.py").read_text())
		found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "given_lines"]
		space = {"LAYOUT": {"panels": self.panels}}
		exec(compile(ast.Module(body=found, type_ignores=[]), "build.py", "exec"), space)
		built = [[list(map(float, q)) for q in line] for line in space["given_lines"]()]
		checked = [[list(map(float, q)) for q in line] for line in check.given_lines(self.panels)]
		self.assertEqual(built, checked)
		self.assertEqual(built[4], [[670, 122, 40], [680, 122, 40]])
		self.assertEqual(built[5], [[650, 120, -30], [660, 120, -30]])
		self.assertEqual(built[6], [[690, 120, -10], [690, 120, 10]])

	def test_a_marked_lines_mirror_image_is_checked_on_its_own_side(self):
		# on a plate on the right side only, the mirror image of a line marked
		# on the right has no skin under it
		right = self.plate.copy()
		right[..., 2] = np.where(right[..., 2] < 0, 1.0, right[..., 2])
		with self.assertRaises(KeyError):
			self.rows({"lines": [], "mirrored": [], "cast": [{"name": "on", "points": [[650, 120, 30], [660, 120, 30]], "mirror": True}]}, right)
		self.assertEqual(sorted(self.rows({"lines": [], "mirrored": [], "cast": [{"name": "on", "points": [[650, 120, 30], [660, 120, 30]], "mirror": False}]}, right)), ["panel line 0"])

	def test_a_line_with_no_skin_near_it_is_missing(self):
		with self.assertRaises(KeyError):
			list(check.panel_lines(self.plate, {"lines": [], "mirrored": [], "cast": [{"name": "far", "points": [[900, 120, 0], [910, 120, 0]]}]}))


class DashesTest(unittest.TestCase):
	# A panel line drawn in the short stretch a marking hides of the photos'
	# own (check.dashes()): how dark it reads there
	def line(self, bare, contrast, long=60):
		seen, read = np.ones(long), np.full(long, np.nan)
		seen[bare], read[bare] = 0.0, contrast
		return seen, read

	def test_a_short_stretch_the_photos_miss_reads_as_dark_as_it_is_drawn(self):
		np.testing.assert_allclose(check.dashes(*self.line(slice(20, 24), [0.9, 0.5, 0.6, 0.55]), 0.5), [0.575])

	def test_each_stretch_of_a_line_is_read_on_its_own(self):
		seen, read = self.line(slice(20, 24), 0.55)
		seen[40:42], read[40:42] = 0.0, 0.85
		np.testing.assert_allclose(check.dashes(seen, read, 0.5), [0.55, 0.85])

	def test_a_long_stretch_and_one_at_a_lines_end_are_drawn_lines(self):
		for bare in (slice(20, 33), slice(0, 4), slice(56, 60)):
			with self.subTest(bare):
				self.assertEqual(check.dashes(*self.line(bare, 0.55), 0.5), [])

	def test_a_long_stretch_under_a_marking_is_read(self):
		# the hinge line across the star and its bar, 28 in of its 60
		seen, read = self.line(slice(20, 48), 0.55)
		under = np.zeros(60, bool)
		under[22:48] = True
		np.testing.assert_allclose(check.dashes(seen, read, 0.5, under), [0.55])
		under[24:48] = False
		self.assertEqual(check.dashes(seen, read, 0.5, under), [])

	def test_a_point_lies_beneath_a_marking_inside_its_box_and_on_its_side(self):
		laid = [{"centre": np.array([100.0, 110.0, 18.0]), "across": np.array([-0.6, 0.8, 0.0]), "up": np.array([0.8, 0.6, 0.0]), "normal": np.array([0.0, 0.0, 1.0]), "ink": np.ones((4 * check.MARKING, 10 * check.MARKING))}]
		at = lambda across, up, out: laid[0]["centre"] + across * laid[0]["across"] + up * laid[0]["up"] + out * laid[0]["normal"]
		points = np.array([at(4.8, 0, 0), at(5.2, 0, 0), at(0, 1.8, 0), at(0, 2.2, 0), at(0, 0, -2), at(0, 0, -36)])
		self.assertEqual(check.beneath(points, laid).tolist(), [True, False, True, False, True, False])

	def test_a_line_the_photos_mostly_miss_is_a_drawn_line(self):
		seen, read = self.line(slice(0, 60), 0.55)
		seen[[10, 11, 12, 16, 17, 18]] = 1.0
		self.assertEqual(check.dashes(seen, read, 0.5), [])

	def test_a_stretch_no_photo_reads_clearly_beside_is_left_out(self):
		seen, read = self.line(slice(20, 24), 0.55)
		seen[16:20] = 0.4
		self.assertEqual(check.dashes(seen, read, 0.5), [])


def rewrite(path, change):
	# rewrite a GLB's JSON chunk through change(document), its binary as it was
	data = Path(path).read_bytes()
	length = int.from_bytes(data[12:16], "little")
	document, rest = json.loads(data[20:20 + length]), data[20 + length:]
	change(document)
	text = json.dumps(document).encode()
	text += b" " * (-len(text) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 20 + len(text) + len(rest)) + struct.pack("<II", len(text), 0x4E4F534A) + text + rest)


class GlassTest(unittest.TestCase):
	# The glass (check.glass()), on a model of boxes: the fixed windscreen in
	# its gold, the canopy's glass and its frame's paint, each glass carrying
	# its pane's measured transmission and marked see-through, the
	# windscreen's reflection its measured colour; then each broken in turn
	G = check.FACTS["layout"]["glass"]

	def results(self, broken=None):
		parts = {"windscreen": ("windscreen", box((1, 0, -0.3), (2, 0.5, 0.3))), "canopy": ("glass", box((-1, 0, -0.3), (1, 0.5, 0.3)))}
		face = 2 * self.G["index"] / (self.G["index"] ** 2 + 1)
		colours = {name: tuple(c * face for c in self.G[name]) for name in ("glass", "windscreen")}
		index = {"glass": self.G["index"], "windscreen": self.G["index"]}
		blend = {"glass", "windscreen"}
		frame = {"canopy": "paint", "windscreen": "paint"}
		specular = {"windscreen": tuple(self.G["reflection"])}
		if broken:
			broken(parts, colours, blend, frame, specular, index)
		with tempfile.TemporaryDirectory() as d:
			path = Path(d) / "m.glb"
			glb(path, [{"name": n, "mesh": m, "material": f} for n, (f, m) in parts.items()], colours)

			def change(document):
				names = [m["name"] for m in document["materials"]]
				for m in document["materials"]:
					if m["name"] in blend:
						m["alphaMode"] = "BLEND"
					if m["name"] in specular:
						m.setdefault("extensions", {})["KHR_materials_specular"] = {"specularColorFactor": list(specular[m["name"]])}
					if m["name"] in index:
						m.setdefault("extensions", {})["KHR_materials_ior"] = {"ior": index[m["name"]]}
				for node in document["nodes"]:
					if node["name"] in frame:
						primitive = document["meshes"][node["mesh"]]["primitives"][0]
						document["meshes"][node["mesh"]]["primitives"].append({**primitive, "material": names.index(frame[node["name"]])})
			rewrite(path, change)
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			rows = list(check.glass(check.Jet(path, Path(d) / "m.json")))
		return [r["what"] for r in rows if check.failed(r)], len(rows)

	def test_glass_built_to_the_photos_passes(self):
		self.assertEqual(self.results(), ([], 10))

	def test_a_windscreen_off_its_measured_tint_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			colours["windscreen"] = colours["glass"]
		self.assertEqual(self.results(broken)[0], ["windscreen's base colour off its face-on transmission, linear"])

	def test_a_pane_at_its_measured_colour_unscaled_by_the_physics_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			colours["glass"] = tuple(self.G["glass"])
		self.assertEqual(self.results(broken)[0], ["glass's base colour off its face-on transmission, linear"])

	def test_a_pane_without_its_index_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			del index["windscreen"]
		self.assertEqual(self.results(broken)[0], ["windscreen's refractive index (IOR)"])

	def test_glass_drawn_opaque_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			blend.discard("glass")
		self.assertEqual(self.results(broken)[0], ["glass marked see-through (OPAQUE)"])

	def test_a_windscreen_in_the_canopy_glass_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			parts["windscreen"] = ("glass", parts["windscreen"][1])
		failed = self.results(broken)[0]
		self.assertIn("windscreen wearing paint, windscreen (it wears glass, paint)", failed)

	def test_a_windscreen_all_glass_with_no_strap_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			del frame["windscreen"]
		self.assertEqual(self.results(broken)[0], ["windscreen wearing paint, windscreen (it wears windscreen)"])

	def test_a_windscreen_reflecting_uncoloured_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			del specular["windscreen"]
		self.assertEqual(self.results(broken)[0], ["windscreen's reflection colour off its measured reflection, linear"])

	def test_a_canopy_reflecting_the_windscreen_gold_fails(self):
		def broken(parts, colours, blend, frame, specular, index):
			specular["glass"] = specular["windscreen"]
		self.assertEqual(self.results(broken)[0], ["glass's reflection colour off its measured reflection, linear"])


class BandedTest(unittest.TestCase):
	# The metal either side of the canopy's bow (check.banded()), on a tunnel
	# of upright walls and a level roof: the windscreen's glass, its strap,
	# the canopy's frame and its glass, whose lower forward corners are
	# rounded; then each edge moved in turn
	C = check.FACTS["layout"]["canopy"]
	BOW = C["bow"]["station"]

	def rows(self, clear=None, met=None, joined=None, glass=None, radius=None, one=None, ahead=None, lean=0.0):
		band, sill = self.C["band"], self.C["sill"][0][1]
		clear = self.BOW - band["across"]["windscreen"] if clear is None else clear
		met, joined = self.BOW if met is None else met, self.BOW if joined is None else joined
		glass = self.BOW + band["across"]["canopy"] if glass is None else glass
		radii = {-1: band["corner"] if radius is None else radius, 1: band["corner"] if radius is None or one else radius}

		def tunnel(start, end, foot=lambda sign: [(0.0, 0.0), (1.0, 0.0)]):
			tris = [[[start, 160, -15], [end, 160, -15], [end, 160, 15]], [[start, 160, -15], [end, 160, 15], [start, 160, 15]]]
			for sign in (-1, 1):
				line = [(start + u * (end - start) if u <= 1 else start + u, sill + 1 + rise) for u, rise in foot(sign)]
				for (a, low), (b, high) in zip(line, line[1:]):
					tris += [[[a, low, 15 * sign], [b, high, 15 * sign], [b, 160, 15 * sign]], [[a, low, 15 * sign], [b, 160, 15 * sign], [a, 160, 15 * sign]]]
			tris = np.array(tris, float)
			tris[..., 0] += lean * (160 - tris[..., 1])   # the bow leaning aft going down
			return tris

		def corner(sign):
			r = radii[sign]
			return [(r * u / (250 - glass), r - math.sqrt(r * r - (r * (1 - u)) ** 2)) for u in np.linspace(0, 1, 6)] + [(1.0, 0.0)] if r else [(0.0, 0.0), (0.2, 0.0), (1.0, 0.0)]
		return list(check.banded(tunnel(clear if ahead is None else ahead, met), tunnel(225, clear), tunnel(joined, glass), tunnel(glass, 250, corner), self.C))

	def failed(self, **edges):
		return [r["what"] for r in self.rows(**edges) if check.failed(r)]

	def test_the_photos_band_passes(self):
		self.assertEqual(self.failed(), [])
		self.assertEqual(len(self.rows()), 17)

	def test_a_fitting_on_the_bow_must_stand_on_its_frames_metal(self):
		# a frame's metal 1.5 in wide under a level roof at WL 160, its glass aft of it (check.mounted()): every fitting's
		# feet on the metal pass; each moved aft onto the glass fails by its own name, and a foot hanging under the metal
		flat = lambda start, end: np.array([[[start, 160, -15], [end, 160, -15], [end, 160, 15]], [[start, 160, -15], [end, 160, 15], [start, 160, 15]]], float)
		metal, glass = flat(238, 239.5), flat(239.5, 250)
		def rows(aft=(), low=()):
			at = lambda name, bl, down=0.02: [240.5 if name in aft else 239.0, 160 - (0.4 if name in low else down), bl]
			c = {"lights": {"mount": at("lights", 5, 0.2)}, "chart": {"mount": at("chart", -6, 0.2)}, "handholds": {"lugs": [at("lug", -8, 1.05), at("other", -12, 1.05)]},
				"mirrors": {"mounts": [at("centre", 0), at("left", -13), at("right", 13)], "links": [[[-2, at("link", -2)], [2, at("link", 2)]], [[0, at("arm", -13)]], [[0, at("arm", 13)]]]}}
			return list(check.mounted(metal, glass, c))
		hung = "fittings on the bow nearer the glass than the frame's metal"
		self.assertEqual([r["what"] for r in rows() if check.failed(r)], [])
		for name, said in (("lights", "the lights' box"), ("chart", "the chart light"), ("centre", "the centre mirror"), ("link", "the centre mirror"), ("arm", "the left mirror, the right mirror"), ("left", "the left mirror"), ("right", "the right mirror"),
				("lug", "the left hand-hold, the right hand-hold"), ("other", "the left hand-hold, the right hand-hold")):
			self.assertEqual(next(r["what"] for r in rows(aft=(name,)) if check.failed(r)), f"{hung}: {said}", name)
		self.assertEqual([r["what"] for r in rows(low=("link",)) if check.failed(r)], ["the bow's fittings' feet off the frame's metal, the most"])

	def test_a_leaning_bows_metal_is_measured_square_to_it(self):
		# half an inch of station to each inch of height: 1.118 times as far along the station as square across it
		wide = lambda width: width * math.hypot(1, 0.5)
		across = self.C["band"]["across"]
		found = {r["what"]: r["measured"] for r in self.rows(clear=self.BOW - wide(across["windscreen"]), glass=self.BOW + wide(across["canopy"]), lean=0.5)}
		for part, width in (("the windscreen's strap", across["windscreen"]), ("the canopy's bow frame", across["canopy"])):
			for place in self.PLACES[1:]:
				self.assertAlmostEqual(found[f"{part} {place}, its width"], width, 3)

	def test_a_strap_too_narrow_fails_wherever_it_is_read(self):
		self.assertEqual([w for w in self.failed(clear=self.BOW - 2.0)], [f"the windscreen's strap {p}, its width" for p in self.PLACES])

	def test_a_strap_that_starts_off_the_glass_fails_wherever_it_is_read(self):
		self.assertEqual(self.failed(ahead=self.BOW - 2.0), [f"the windscreen's strap {p}, its width" for p in self.PLACES])

	def test_a_frame_twice_as_wide_fails(self):
		found = self.failed(glass=self.BOW + 3.0)
		self.assertEqual([w for w in found if "frame" in w], [f"the canopy's bow frame {p}, its width" for p in self.PLACES])

	def test_a_gap_at_the_joint_fails(self):
		self.assertEqual([w for w in self.failed(joined=self.BOW + 0.3, glass=self.BOW + 1.8)], [f"the canopy's bow frame off the windscreen's strap {p}" for p in self.PLACES])

	def test_a_square_corner_fails_on_its_own_side(self):
		self.assertEqual(self.failed(radius=0.0, one=True), ["the canopy pane's lower forward corner, left: its lower edge there above its line aft of it"])

	def test_a_windscreen_with_no_strap_fails(self):
		nothing = np.zeros((0, 3, 3))
		rows = list(check.banded(nothing, nothing, nothing, nothing, self.C))
		self.assertTrue(all(check.failed(r) for r in rows) and len(rows) == 17)
	PLACES = ["on the centreline", "at WL 146.0, left", "at WL 146.0, right", "at WL 153.0, left", "at WL 153.0, right"]


class LayeredTest(unittest.TestCase):
	# How much of a part's faces lies on others of it, in one plane and facing
	# the same way (check.layered()): 4 in squares over each other, apart by
	# less and by more than 0.004 in, turned over, and side by side
	def square(self, at=(0.0, 0.0, 0.0), size=4.0, turned=False):
		a, b, c, d = (np.array(at) + p for p in ([0, 0, 0], [size, 0, 0], [size, size, 0], [0, size, 0]))
		faces = np.array([[a, b, c], [a, c, d]])
		return faces[:, ::-1] if turned else faces

	def lying(self, *squares):
		return check.layered(np.concatenate(squares))

	def test_both_faces_of_a_pair_lie_on_each_other_over_what_they_share(self):
		self.assertAlmostEqual(self.lying(self.square(), self.square()), 32.0, delta=0.01)
		self.assertAlmostEqual(self.lying(self.square(), self.square((3.0, 0.0, 0.0))), 8.0, delta=1.5)
		self.assertAlmostEqual(self.lying(self.square(), self.square((1.0, 1.0, 0.0), 1.0)), 2.0, delta=0.7)

	def test_a_long_face_starting_far_off_is_found_under_a_small_one(self):
		many = [self.square((30.0 + 2 * k, 10.0, 0.0), 1.0) for k in range(20)]
		self.assertAlmostEqual(self.lying(self.square(size=100.0), self.square((60.0, 60.0, 0.0), 0.5)), 0.25, delta=0.01)
		self.assertEqual(self.lying(*many), 0.0)

	def test_faces_looking_straight_fore_or_aft_are_found_too(self):
		# all their corners at one station, or two a hair apart, each over more than its own diagonal's half
		for apart in (0.0, 0.003):
			self.assertAlmostEqual(self.lying(*(np.roll(self.square((0.0, 0.0, at)), 1, axis=2) for at in (0.0, apart))), 32.0, delta=0.01)
			self.assertAlmostEqual(self.lying(*(np.roll(self.square((3.0 * bool(at), 0.0, at * apart)), 1, axis=2) for at in (0, 1))), 8.0, delta=1.5)

	def test_faces_apart_turned_over_or_side_by_side_do_not(self):
		self.assertAlmostEqual(self.lying(self.square(), self.square((0.0, 0.0, 0.003))), 32.0, delta=0.01)
		self.assertEqual(self.lying(self.square(), self.square((0.0, 0.0, 0.005))), 0.0)
		# leaning, so that their boxes meet however near they lie
		lean = np.array([[1, 0, 0], [0, 0.8, 0.6], [0, -0.6, 0.8]])
		self.assertAlmostEqual(self.lying(self.square() @ lean, self.square((0.0, 0.0, 0.003)) @ lean), 32.0, delta=0.01)
		self.assertEqual(self.lying(self.square() @ lean, self.square((0.0, 0.0, 0.005)) @ lean), 0.0)
		self.assertEqual(self.lying(self.square(), self.square(turned=True)), 0.0)
		self.assertEqual(self.lying(self.square(), self.square((4.0, 0.0, 0.0))), 0.0)

	def test_no_faces_or_none_of_any_area_answer_nothing(self):
		self.assertEqual(check.layered(np.zeros((0, 3, 3))), 0.0)
		self.assertEqual(check.layered(np.zeros((2, 3, 3))), 0.0)


class TailTest(unittest.TestCase):
	# The sights through the tail of the canopy's glass (check.tailed()), on a
	# canopy of slabs: a pane whose tail stands over the station looked from,
	# its hood close behind it and the shelf's lining close under it, past its
	# tip and past its sides; then the lining stopped short of the tip, and
	# taken away
	def results(self, end=323.0, lining="cockpit_canopy", wide=9.0):
		station = check.TAILED[0]

		def slab(front, back, low, high, wide):
			# a box between two stations and two waterlines, `wide` inches either side of the centreline
			return box(((456 - back) * 0.0254, (low - 105) * 0.0254, -wide * 0.0254), ((456 - front) * 0.0254, (high - 105) * 0.0254, wide * 0.0254))

		nodes = [{"name": "canopy", "mesh": slab(station - 10, station + 4, 154.0, 154.1, 6.0), "material": "glass"},
			{"name": "hood", "mesh": slab(station + 4, station + 8, 150.0, 154.1, 9.0), "material": "paint"},
			{"name": "lining", "mesh": slab(station - 16, end, 153.5, 153.6, wide), "material": "paint"},
			{"name": "cockpit_canopy", "mesh": slab(station - 16, station - 15, 153.5, 153.6, 9.0), "material": "paint"}]
		with tempfile.TemporaryDirectory() as d:
			path = Path(d) / "m.glb"
			glb(path, nodes, {"glass": (1.0, 1.0, 1.0)})

			def change(document):
				meshes = {node["name"]: document["meshes"][node["mesh"]] for node in document["nodes"] if "mesh" in node}
				meshes["canopy"]["primitives"] += meshes["hood"]["primitives"]
				if lining:
					meshes[lining]["primitives"] += meshes["lining"]["primitives"]
			rewrite(path, change)
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			return check.tailed(check.Jet(path, Path(d) / "m.json"))

	def test_a_lining_past_the_glass_stops_every_look(self):
		missed, looks = self.results()
		self.assertEqual(missed, 0)
		self.assertGreater(looks, 1000)

	def test_a_lining_short_of_the_glass_lets_the_sky_through(self):
		self.assertGreater(self.results(end=check.TAILED[0] + 2)[0], 0)

	def test_the_canopys_own_metal_stops_a_look_too(self):
		self.assertEqual(self.results(lining="canopy")[0], 0)

	def test_a_lining_no_wider_than_the_glass_lets_the_sky_through_at_its_sides(self):
		self.assertGreater(self.results(wide=6.0)[0], 0)

	def test_no_lining_lets_the_sky_through(self):
		missed, looks = self.results(lining=None)
		self.assertGreater(missed, looks / 2)


class LiningTest(unittest.TestCase):
	# The skin's inside (check.lining()), on a model of boxes: the paint
	# double-sided carrying the cockpit's black, linear, as its lining, a
	# flexing wing carrying the exporter's names for its shape keys; then each
	# broken in turn
	def results(self, broken=None):
		c = np.asarray(check.FACTS["layout"]["panel"]["finishes"]["colours"]["black"], float) / 255
		black = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
		with tempfile.TemporaryDirectory() as d:
			path = Path(d) / "m.glb"
			glb(path, [{"name": "body", "mesh": box((0, 0, 0), (1, 1, 1))}, {"name": "wing", "mesh": box((0, 0, 1), (1, 0.1, 3))}])

			def change(document):
				paint = next(m for m in document["materials"] if m["name"] == "paint")
				paint["doubleSided"] = True
				paint["extras"] = {"lining": [float(v) for v in black]}
				document["meshes"][document["nodes"][1]["mesh"]]["extras"] = {"targetNames": ["flex"]}
				if broken:
					broken(document, paint)
			rewrite(path, change)
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			rows = list(check.lining(check.Jet(path, Path(d) / "m.json")))
		return [r["what"].split(":")[0] for r in rows if check.failed(r)], len(rows)

	def test_a_lined_paint_passes(self):
		self.assertEqual(self.results(), ([], 3))

	def test_paint_without_its_lining_fails(self):
		def broken(document, paint):
			del paint["extras"]
		self.assertEqual(self.results(broken)[0], ["paint's lining off the cockpit's black, linear"])

	def test_a_lining_in_its_display_colour_fails(self):
		def broken(document, paint):
			paint["extras"]["lining"] = [v / 255 for v in check.FACTS["layout"]["panel"]["finishes"]["colours"]["black"]]
		self.assertEqual(self.results(broken)[0], ["paint's lining off the cockpit's black, linear"])

	def test_single_sided_paint_fails(self):
		def broken(document, paint):
			paint["doubleSided"] = False
		self.assertEqual(self.results(broken)[0], ["paint double-sided, so its lining draws"])

	def test_a_stray_custom_property_fails(self):
		def broken(document, paint):
			document["nodes"][0]["extras"] = {"part": "body"}
		self.assertEqual(self.results(broken)[0], ["extras on anything but the paint's lining"])

	def test_a_mesh_property_beside_its_shape_key_names_fails(self):
		def broken(document, paint):
			document["meshes"][document["nodes"][1]["mesh"]]["extras"]["part"] = "wing"
		self.assertEqual(self.results(broken)[0], ["extras on anything but the paint's lining"])

	def test_a_second_property_on_the_paint_fails(self):
		def broken(document, paint):
			paint["extras"]["part"] = "paint"
		self.assertEqual(self.results(broken)[0], ["extras on anything but the paint's lining"])


class LensesTest(unittest.TestCase):
	# The lamps' lenses (check.lenses()), on models of boxes built to
	# layout.lights lenses: each wearing its glass's finish in its measured
	# colour, the LEX lenses full width over their forward 60% and narrowed to
	# their aft share behind, the strobes, the tail light and the fold lights
	# their measured sizes; then each broken in turn
	L = check.FACTS["layout"]["lights"]["lenses"]

	def lens(self, at, length, up, across):
		# a box about [FS, WL, BL], its length along the station, its height up
		# and its width across, in source inches
		i, (f, w, b) = 0.0254, at
		return box(((456 - f - length / 2) * i, (w - up / 2 - 105) * i, (b - across / 2) * i), ((456 - f + length / 2) * i, (w + up / 2 - 105) * i, (b + across / 2) * i))

	def tapered(self, at, length, width, aft, rise=0.1):
		# the LEX lens: full width over its forward 60%, its aft share behind,
		# its lower edge there `rise` over the forward part's
		f, w, b = at
		front = self.lens((f - length / 2 + 0.3 * length, w, b), 0.6 * length, width, 0.2)
		back = self.lens((f + 0.3 * length, w - width / 2 + rise + width * aft / 2, b), 0.4 * length, width * aft, 0.2)
		return np.concatenate([front[0], back[0]]), np.concatenate([front[1], back[1] + len(front[0])])

	def results(self, broken=None):
		L, points = self.L, check.FACTS["layout"]["lights"]["points"]
		parts = {}
		for side, sign in (("left", -1), ("right", 1)):
			f, w, b = points[f"position_lex_{side}"]["at"]
			parts[f"lamp_position_lex_{side}"] = self.tapered((f, w, b), L["lex"]["length"], L["lex"]["width"], L["lex"]["aft"])
			f, w, b = points[f"strobe_{side}"]["at"]
			parts[f"lamp_strobe_{side}"] = self.lens((f, w, b), L["strobe"]["length"], L["strobe"]["width"], 0.2)
			# the fin's face it stands proud of
			parts[f"fin_{side}"] = self.lens((f, w, sign * (abs(b) + 0.1 - L["strobe"]["proud"] - 0.5)), 30.0, 20.0, 1.0)
			f, w, b = points[f"position_fold_{side}"]["at"]
			parts[f"lamp_position_fold_{side}"] = self.lens((f, w, b), L["fold"]["width"], L["fold"]["width"], L["fold"]["width"])
		parts["lamp_position_tail"] = self.lens(points["position_tail"]["at"], 0.2, L["tail"]["diameter"], L["tail"]["diameter"])
		finishes = dict(check.LENSES, fin_left="paint", fin_right="paint")
		colours = {name: tuple(np.where(np.asarray(c) / 255 <= 0.04045, np.asarray(c) / 255 / 12.92, ((np.asarray(c) / 255 + 0.055) / 1.055) ** 2.4)) for name, c in L["colours"].items()}
		if broken:
			broken(parts, finishes, colours)
		with tempfile.TemporaryDirectory() as d:
			glb(Path(d) / "m.glb", [{"name": n, "mesh": m, "material": finishes[n]} for n, m in parts.items()], colours)
			(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
			rows = list(check.lenses(check.Jet(Path(d) / "m.glb", Path(d) / "m.json")))
		return [r["what"] for r in rows if check.failed(r)], len(rows)

	def test_lenses_built_to_the_photos_pass(self):
		failed, count = self.results()
		self.assertEqual(failed, [])
		self.assertEqual(count, 4 + 7 + 2 * 6 + 2 + 2 + 2)

	def test_a_strobe_flush_with_its_fin_fails(self):
		def broken(parts, finishes, colours):
			vertices, faces = parts["fin_right"]
			parts["fin_right"] = vertices + np.array([0.0, 0.0, 0.5 * 0.0254]), faces
		self.assertEqual(self.results(broken)[0], ["strobe_right lens's height off its fin"])

	def test_a_lens_in_the_strips_finish_fails(self):
		def broken(parts, finishes, colours):
			finishes["lamp_position_lex_right"] = "lights"
		self.assertEqual(self.results(broken)[0], ["lamp_position_lex_right wearing starboard (it wears lights)"])

	def test_a_finish_off_the_photos_colour_fails(self):
		def broken(parts, finishes, colours):
			colours["starboard"] = colours["port"]
		self.assertEqual(self.results(broken)[0], ["starboard lenses' base colour off the photos', linear"])

	def test_a_strobe_too_short_fails(self):
		def broken(parts, finishes, colours):
			f, w, b = check.FACTS["layout"]["lights"]["points"]["strobe_left"]["at"]
			parts["lamp_strobe_left"] = self.lens((f, w, b), 7.0, self.L["strobe"]["width"], 0.2)
		self.assertEqual(self.results(broken)[0], ["strobe_left lens's length"])

	def test_a_lex_lens_not_narrowing_aft_fails(self):
		def broken(parts, finishes, colours):
			f, w, b = check.FACTS["layout"]["lights"]["points"]["position_lex_left"]["at"]
			parts["lamp_position_lex_left"] = self.lens((f, w, b), self.L["lex"]["length"], self.L["lex"]["width"], 0.2)
		self.assertEqual(self.results(broken)[0], ["position_lex_left lens's width near its aft end (5/6 of the way aft)"])

	def test_a_lex_lens_narrowing_about_its_middle_fails(self):
		# as it was built, its lower edge climbing as it narrows
		def broken(parts, finishes, colours):
			lex = self.L["lex"]
			parts["lamp_position_lex_right"] = self.tapered(check.FACTS["layout"]["lights"]["points"]["position_lex_right"]["at"], lex["length"], lex["width"], lex["aft"], lex["width"] * (1 - lex["aft"]) / 2)
		self.assertEqual(self.results(broken)[0], ["position_lex_right lens's lower edge's fall from its forward end to near its aft"])

	def test_a_tail_lens_too_small_and_a_fold_lens_too_wide_fail(self):
		def broken(parts, finishes, colours):
			points = check.FACTS["layout"]["lights"]["points"]
			parts["lamp_position_tail"] = self.lens(points["position_tail"]["at"], 0.2, 1.0, 1.0)
			parts["lamp_position_fold_right"] = self.lens(points["position_fold_right"]["at"], 1.2, 1.2, 2.0)
		self.assertEqual(self.results(broken)[0], ["position_fold_right lens across", "tail light's lens up", "tail light's lens across"])

	def test_a_lens_not_built_is_missing(self):
		def broken(parts, finishes, colours):
			del parts["lamp_strobe_right"]
		with self.assertRaises(KeyError):
			self.results(broken)


class SlotTest(unittest.TestCase):
	# A slot cut down through a surface (check.slot_open()), on triangles in
	# [FS, WL, BL] inches: a top at WL 127 from BL 10 to 50 over FS 400-460,
	# with or without the strip BL 24.3-27.3, FS 405-450 taken out, and a floor
	# at WL 110 beneath it
	ends = np.array([[408.7, 127.0, 25.8], [446.7, 127.0, 25.8]])

	def quad(self, f0, f1, b0, b1, wl):
		a, b, c, d = [[f0, wl, b0], [f1, wl, b0], [f1, wl, b1], [f0, wl, b1]]
		return [[a, b, c], [a, c, d]]

	def surface(self, cut):
		tris = self.quad(400, 460, 10, 50, 110.0)
		if cut:
			for f0, f1, b0, b1 in ((400, 460, 10, 24.3), (400, 460, 27.3, 50), (400, 405, 24.3, 27.3), (450, 460, 24.3, 27.3)):
				tris += self.quad(f0, f1, b0, b1, 127.0)
		else:
			tris += self.quad(400, 460, 10, 50, 127.0)
		return np.array(tris, float)

	def test_an_open_slot_drops_to_its_floor_and_leaves_the_top_beside_it(self):
		drop, beside = check.slot_open(self.surface(True), self.ends, 1)
		self.assertAlmostEqual(drop, 17.0, places=6)
		self.assertAlmostEqual(beside, 0.0, places=6)

	def test_an_uncut_top_does_not_drop(self):
		drop, beside = check.slot_open(self.surface(False), self.ends, 1)
		self.assertAlmostEqual(drop, 0.0, places=6)
		self.assertAlmostEqual(beside, 0.0, places=6)

	def test_a_top_cut_away_beside_the_slot_reads_how_far_it_falls(self):
		drop, beside = check.slot_open(self.quad_only_floor(), self.ends, 1)
		self.assertEqual(drop, 17.0)
		self.assertAlmostEqual(beside, 17.0, places=6)

	def quad_only_floor(self):
		return np.array(self.quad(400, 460, 10, 50, 110.0), float)


class GapTest(unittest.TestCase):
	# The gap the long nose door leaves behind it (check.gap(), beside_gap(),
	# lid()), in a belly WL 86 + BL squared / 100, half an inch higher aft of it
	def setUp(self):
		(self.f0, self.b0), (self.f1, self.b1), (self.bend, _), _ = check.gap()

	@staticmethod
	def belly(fs, bl, aft):
		return [fs, 86 + bl * bl / 100 + (0.5 if aft else 0), bl]

	def jet(self, over=None, short=0.0):
		# the skin to the gap's two edges, in strips across it; `over` lays
		# another skin that far above, `short` stops it that short of the bend
		tris = []
		for lift in [0.0] + ([over] if over else []):
			for b in np.arange(-12, 12, 0.25):
				front = lambda bl: self.f0 + (self.f1 - self.f0) * (bl - self.b0) / (self.b1 - self.b0)
				for ends, aft in ((lambda bl: (front(bl) - 20, front(bl)), False), (lambda bl: (self.bend + short, self.bend + 20), True)):
					p, q, r, s = [np.add(self.belly(ends(bl)[k], bl, aft), [0, lift, 0]) for bl in (b, b + 0.25) for k in (0, 1)]
					tris += [[p, q, r], [q, s, r]]
		tris = check.FRAME.model(np.array(tris, float).reshape(-1, 3)).reshape(-1, 3, 3)
		half = len(tris) // 2
		return types.SimpleNamespace(opened=lambda: tris[:half], plugs=lambda names: tris[half:])

	def test_its_front_is_the_doors_edge_and_its_back_the_bend(self):
		gear = check.FACTS["layout"]["gear"]
		self.assertEqual([[self.f0, self.b0], [self.f1, self.b1]], [gear["doors"]["long"]["free"][1], gear["doors"]["long"]["hinge"][1]])
		self.assertEqual([p[0] for p in check.gap()[2:]], [gear["legs"]["nose"]["actuator"]["door"]["bend"]] * 2)

	def test_the_lid_joins_the_two_edges_at_the_skins_height(self):
		out = check.FRAME.source(check.lid(self.jet()).reshape(-1, 3))
		front = self.f0 + (self.f1 - self.f0) * (out[:, 2] - self.b0) / (self.b1 - self.b0)
		ahead = np.abs(out[:, 0] - front) < 1e-6
		self.assertTrue((ahead | (np.abs(out[:, 0] - self.bend) < 1e-6)).all())
		np.testing.assert_allclose(out[:, 1], 86 + out[:, 2] ** 2 / 100 + np.where(ahead, 0, 0.5), atol=0.02)
		np.testing.assert_allclose([out[:, 2].min(), out[:, 2].max()], sorted([self.b0, self.b1]), atol=1e-6)
		# whole: as large as the gap's plan
		a, b, c = (check.FRAME.source(check.lid(self.jet()).reshape(-1, 3)).reshape(-1, 3, 3)[:, k][:, [0, 2]] for k in range(3))
		area = np.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]).sum() / 2
		self.assertAlmostEqual(area, abs(self.b1 - self.b0) * (self.bend - (self.f0 + self.f1) / 2), 3)

	def test_the_lid_lies_on_the_lowest_skin(self):
		np.testing.assert_allclose(check.lid(self.jet(over=3.0)), check.lid(self.jet()), atol=1e-9)

	def test_a_skin_stopping_short_of_the_gap_is_said(self):
		with self.assertRaisesRegex(KeyError, "beside the gap behind the long nose door"):
			check.lid(self.jet(short=1.0))

	def test_points_on_its_two_edges_are_beside_it_and_no_others(self):
		middle, inside = (self.f0 + self.f1) / 2, (self.b0 + self.b1) / 2
		points = [[middle, 87, inside], [self.bend, 87, inside], [self.bend, 87, self.b1], [self.f1, 87, self.b1], [middle - 1, 87, inside], [(middle + self.bend) / 2, 87, inside], [self.bend + 1, 87, inside],
			[self.bend, 87, max(self.b0, self.b1) + 1], [self.bend, 87, min(self.b0, self.b1) - 1], [self.bend, 120, inside]]
		self.assertEqual(check.beside_gap(points).tolist(), [True] * 4 + [False] * 6)


class AloftTest(unittest.TestCase):
	# How far a plate laid on a skin stands off it (check.aloft()), on models
	# of boxes: a skin out to BL 50 and a plate on it from BL 50 to `top`
	def stands(self, top):
		with tempfile.TemporaryDirectory() as d:
			jet = BuriedTest().jet(d, ((370.0, 110.0, 0.0), (400.0, 125.0, 50.0)))
			i = 0.0254
			plate = box(((456 - 385.0) * i, (116.6 - 105) * i, 50.0 * i), ((456 - 383.0) * i, (118.6 - 105) * i, top * i))
			v, f = plate
			return check.aloft(np.asarray(v)[np.asarray(f)], jet.tris(["lex_right"]))

	def test_a_plate_laid_on_the_skin_stands_its_thickness_off(self):
		self.assertAlmostEqual(self.stands(50.06), 0.06, places=4)

	def test_a_plate_standing_off_reads_how_far(self):
		self.assertAlmostEqual(self.stands(50.6), 0.6, places=4)

	def test_no_plate_reads_nothing(self):
		with tempfile.TemporaryDirectory() as d:
			jet = BuriedTest().jet(d, ((370.0, 110.0, 0.0), (400.0, 125.0, 50.0)))
			self.assertTrue(math.isnan(check.aloft(np.zeros((0, 3, 3)), jet.tris(["lex_right"]))))


class LauncherTest(unittest.TestCase):
	# The cheek station's LAU-116 (layout.stores.lau116): its block, on the
	# cheek station's node (layout.nacelle cheek), and its hooks, the store; on
	# models of pieces, each a section carried along the stations, the face on
	# its leaning plane (check.cheek_face())
	def hooks(self, move=0.0):
		# the forward and centre hooks inside the nacelle, clear of the box,
		# the forward one's middle at the facts' station, moved by `move` FS in
		station = check.FACTS["layout"]["stores"]["lau116"]["hooks"]["forward"]["station"] + move
		return [box_section(station - 1.5, station + 1.5, lambda st: [(76.0, 37.0), (76.0, 39.0), (79.0, 39.0), (79.0, 37.0)]),
			box_section(513.5, 516.5, lambda st: [(76.0, 37.0), (76.0, 39.0), (79.0, 39.0), (79.0, 37.0)])]

	def jet(self, d, block, stored):
		# a fuselage, the right cheek box over its length on the station's node,
		# its face on its plane up to its top, stepped under the facts' line (at
		# the line where the fairing over it is set in from its corner), with
		# the pieces of `block` on the node, and station 6's LAU-116 store the
		# pieces of `stored`, shown with the stores
		box_ = check.FACTS["layout"]["nacelle"]["cheek"]
		front, edge, low = box_["front"], box_["edge"], box_["bottom"][0][1]
		middle = (front + check.FACTS["layout"]["stores"]["lau116"]["fairing"]["top"][-1][0]) / 2
		face = check.cheek_face
		cheek = []
		for s0, s1, top in ((front, 535.0, float(np.interp(middle, *zip(*box_["top"])))), (535.0, 556.0, 86.2), (556.0, edge, 84.0)):
			cheek.append(box_section(s0, s1, lambda st, top=top: [(low, 39.0), (low, face(st, low)), (low + 2.0, face(st, low + 2.0)), (top, face(st, top)), (top, 39.0)]))
		glb(Path(d) / "m.glb", [{"name": "fuselage", "mesh": box_mesh((400, 70, -38), (600, 100, 38))},
			{"name": "fairing_cheek_right", "mesh": merged(cheek + list(block))}, {"name": "ejector_6", "mesh": merged(list(stored))}])
		(Path(d) / "m.json").write_text(json.dumps({"joints": {"ejector_6": {"motion": "show", "drive": "stores", "keys": [[0, 0], [1, 1]]}}, "points": {}}))
		return check.Jet(Path(d) / "m.glb", Path(d) / "m.json")

	def block(self, move=(0.0, 0.0, 0.0)):
		# the LAU-116's block, the fairing over it and the ramp ahead of it as
		# the facts give them, in steps, moved by [FS, WL, BL]: the ramp's
		# pieces drawn in off the face, each top a point at its knot's height on
		# the crest's buttline; the face's from its front's crest, on the face's
		# plane up to the box's top's height and upright above it; its last inch
		# the box's bottom, as the build eases it into the box's; over the box,
		# set in from the box's top corner
		lau, box_ = check.FACTS["layout"]["stores"]["lau116"], check.FACTS["layout"]["nacelle"]["cheek"]
		fairing, ramp = lau["fairing"], lau["fairing"]["ramp"]["top"]
		front, back = (lau["front_top"][0] + lau["front_bottom"][0]) / 2, box_["front"]
		bottom, m = lau["front_bottom"][1], np.array(move)
		knee = float(np.interp(back, *zip(*box_["top"])))
		face = lambda st, w: check.cheek_face(st - m[0], w - m[1]) + m[2]
		crest = lau["crest"][2] + m[2]
		pieces = []
		cuts = [ramp[0][0]] + [(a[0] + b[0]) / 2 for a, b in zip(ramp[1:], ramp[2:])] + [front]
		for (s0, s1), (_, top) in zip(zip(cuts, cuts[1:]), ramp[1:]):
			pieces.append(box_section(s0 + m[0], s1 + m[0], lambda st, top=top: [(bottom + m[1], 40.9), (bottom + m[1], crest), (top + m[1], crest), (top + m[1] - 0.5, 40.9)]))

		def upright(low, top):
			return lambda st: [(low + m[1], 40.9), (low + m[1], face(st, low + m[1])), (low + m[1] + 2.0, face(st, low + m[1] + 2.0)), (knee + m[1], face(st, knee + m[1])),
				(top + m[1], face(st, knee + m[1]) - 0.3), (top + m[1], 41.5)]

		level = [k for k in fairing["top"] if k[0] < back]
		cuts = [front, front + 1.0] + [(a[0] + b[0]) / 2 for a, b in zip(level, level[1:])] + [back - 1.0]
		for (s0, s1), top in zip(zip(cuts, cuts[1:]), [lau["crest"][1]] + [k[1] for k in level]):
			pieces.append(box_section(s0 + m[0], s1 + m[0], upright(bottom, top)))
		pieces.append(box_section(back - 1.0 + m[0], back + m[0], upright(box_["bottom"][0][1], level[-1][1])))
		over = [k for k in fairing["top"] if k[0] > back][:-1]
		cuts = [back] + [(a[0] + b[0]) / 2 for a, b in zip(over, over[1:])] + [fairing["top"][-1][0] - 0.5]
		for (s0, s1), (_, top) in zip(zip(cuts, cuts[1:]), over):
			corner = lambda st: float(np.interp(st - m[0], *zip(*box_["top"])))
			pieces.append(box_section(s0 + m[0], s1 + m[0], lambda st, top=top: [(corner(st) - 0.5 + m[1], 41.0), (corner(st) - 0.5 + m[1], face(st, corner(st) + m[1]) - fairing["inset"]),
				(top + m[1], face(st, corner(st) + m[1]) - fairing["inset"]), (top + m[1], 41.0)]))
		return pieces

	def rows(self, jet, fact, words):
		return [r for r in check.checks(jet, [fact]) if words in r["what"]]

	def test_nothing_stands_outside_the_cheek_box(self):
		with tempfile.TemporaryDirectory() as d:
			# the 44 in launcher the photos replaced, a store: through the box's
			# face, most where the face leans in furthest, under its top
			jet = self.jet(d, [], [box_mesh((500.0, 76.0, 40.0), (538.0, 93.0, 46.6))])
			(row,) = self.rows(jet, "layout.nacelle", "outside the cheek box's outboard face")
			self.assertTrue(check.failed(row), row)
			station, w = (float(v) for v in re.search(r"FS ([0-9.]+), WL ([0-9.]+)", row["what"]).groups())
			self.assertAlmostEqual(row["measured"], 46.6 - float(check.cheek_face(station, w)), places=2)
		with tempfile.TemporaryDirectory() as d:
			# the block the photos show on the box's node, the hooks inside the nacelle
			(row,) = self.rows(self.jet(d, self.block(), self.hooks()), "layout.nacelle", "outside the cheek box's outboard face")
			self.assertFalse(check.failed(row), row)
			self.assertEqual(row["measured"], 0.0)

	def test_the_launchers_corners_meet_the_marks(self):
		with tempfile.TemporaryDirectory() as d:
			rows = self.rows(self.jet(d, self.block(), self.hooks()), "layout.stores", "LAU-116")
			self.assertEqual(len(rows), 23, rows)
			self.assertFalse([r for r in rows if check.failed(r)], rows)
		# each fitting moved past the marks' spread fails, and says where; and
		# moved off the box's face or bottom, so does its joint with the box
		for move, words in (((1.0, 0.0, 0.0), "front edge against"), ((0.0, 0.3, 0.0), "fairing's top at"), ((0.0, 0.3, 0.0), "crest, 0.05"),
				((0.0, 0.0, 0.5), "crest, its buttline"), ((0.0, 0.3, 0.0), "ramp's top"), ((1.0, 0.0, 0.0), "ramp's front"), ((0.0, -0.3, 0.0), "bottom against front_bottom"),
				((0.0, 0.0, 0.5), "face against the hole"), ((0.0, 0.0, 0.5), "face against front_top"), ((0.0, 0.0, 0.1), "face 0.5 in ahead of its aft end against the cheek box's"),
				((0.0, -0.2, 0.0), "bottom 0.5 in ahead of its aft end against the cheek box's"), ((0.0, 0.0, 0.5), "set in"), ((3.0, 0.0, 0.0), "aft end on the box's top")):
			with tempfile.TemporaryDirectory() as d:
				rows = self.rows(self.jet(d, self.block(move), self.hooks()), "layout.stores", "LAU-116")
				self.assertTrue([r for r in rows if check.failed(r) and words in r["what"]], (move, rows))
		with tempfile.TemporaryDirectory() as d:
			rows = self.rows(self.jet(d, self.block(), self.hooks(1.0)), "layout.stores", "LAU-116")
			self.assertTrue([r for r in rows if check.failed(r) and "forward hook" in r["what"]], rows)

	def test_the_block_is_the_airframes(self):
		# the block built as the store, shown only with a round: the clean jet
		# has none, and every corner fails
		with tempfile.TemporaryDirectory() as d:
			rows = self.rows(self.jet(d, [], self.block() + self.hooks()), "layout.stores", "LAU-116")
			self.assertEqual(len(rows), 23, rows)
			# all but the box's own corner, which stands as it does under the
			# fairing, and the forward hook, the store's
			self.assertTrue(all(check.failed(r) for r in rows if "set in" not in r["what"] and "hook" not in r["what"]), [r for r in rows if not check.failed(r)])
			self.assertFalse([r for r in rows if "hook" in r["what"] and check.failed(r)], rows)


def box_mesh(lo, hi):
	# a box between [FS, WL, BL] corners, in the model frame
	i = 0.0254
	return box(((456 - hi[0]) * i, (lo[1] - 105) * i, lo[2] * i), ((456 - lo[0]) * i, (hi[1] - 105) * i, hi[2] * i))


def box_section(s0, s1, section):
	# a closed piece between two stations, its section at each a convex
	# polygon of [WL, BL] (section(station)), in the model frame
	i = 0.0254
	ends = [[((456 - st) * i, (w - 105) * i, b * i) for w, b in section(st)] for st in (s0, s1)]
	n = len(ends[0])
	v = np.array(ends[0] + ends[1], float)
	f = [(0, k, k + 1) for k in range(1, n - 1)] + [(n, n + k + 1, n + k) for k in range(1, n - 1)]
	f += [t for k in range(n) for t in ((k, (k + 1) % n, n + (k + 1) % n), (k, n + (k + 1) % n, n + k))]
	return v, np.array(f)


def merged(pieces):
	# meshes as one
	if not pieces:
		return np.zeros((0, 3)), np.zeros((0, 3), int)
	return np.concatenate([v for v, _ in pieces]), np.concatenate([f + sum(len(v) for v, _ in pieces[:k]) for k, (_, f) in enumerate(pieces)])


def tube(start=420.0, end=500.0, centre=(100.0, -30.0), radius=10.0, sides=16, rings=9, capped=True, gap=None, turned=False):
	# A duct in the model frame: a round tube along the stations from `start`
	# to `end` round (WL, BL) `centre`, `rings` rings, closed at its end by a
	# fan, its faces turned in to its axis (`turned`: out); `gap`: (first
	# ring, last ring, sides) whose faces are left out, a hole. Its UVs: u the
	# share of the way along, v round it
	i = 0.0254
	stations = np.linspace(start, end, rings)
	turns = 2 * math.pi * np.arange(sides) / sides
	v = [((456 - st) * i, (centre[0] + radius * math.cos(t) - 105) * i, (centre[1] + radius * math.sin(t)) * i) for st in stations for t in turns]
	uv = [((st - start) / (end - start), k / sides) for st in stations for k in range(sides)]
	f = []
	for r in range(rings - 1):
		for k in range(sides):
			if gap and gap[0] <= r < gap[1] and k < gap[2]:
				continue
			a, b = r * sides + k, r * sides + (k + 1) % sides
			f += [(a, b, b + sides), (a, b + sides, a + sides)]
	if capped:
		v.append(((456 - end) * i, (centre[0] - 105) * i, centre[1] * i))
		uv.append((1.0, 0.5))
		last = (rings - 1) * sides
		f += [(len(v) - 1, last + k, last + (k + 1) % sides) for k in range(sides)]
	f = np.array(f)
	return np.array(v, float), (f[:, ::-1] if turned else f), np.array(uv, float)


def painted(path, nodes, image):
	# A glTF binary of nodes {"name", "mesh": (vertices, faces[, uvs])}, every
	# mesh in the paint material, whose base colour is the image (H, W, 0..255)
	import io
	from PIL import Image
	blob, views, accessors, meshes = bytearray(), [], [], []

	def view(data):
		while len(blob) % 4:
			blob.append(0)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)})
		blob.extend(data)
		return len(views) - 1

	for n in nodes:
		v, f = n["mesh"][:2]
		attributes = {}
		for key, data, width in (("POSITION", np.asarray(v, np.float32), "VEC3"), ("TEXCOORD_0", None if len(n["mesh"]) < 3 else np.asarray(n["mesh"][2], np.float32), "VEC2")):
			if data is not None:
				accessors.append({"bufferView": view(data.tobytes()), "componentType": 5126, "count": len(data), "type": width})
				attributes[key] = len(accessors) - 1
		indices = np.asarray(f, np.uint32).ravel()
		accessors.append({"bufferView": view(indices.tobytes()), "componentType": 5125, "count": int(indices.size), "type": "SCALAR"})
		meshes.append({"primitives": [{"attributes": attributes, "indices": len(accessors) - 1, "material": 0}]})
	png = io.BytesIO()
	Image.fromarray(np.asarray(image, np.uint8)).save(png, "PNG")
	picture = view(png.getvalue())
	while len(blob) % 4:
		blob.append(0)
	document = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
		"nodes": [{"name": n["name"], "mesh": k} for k, n in enumerate(nodes)], "meshes": meshes, "accessors": accessors, "bufferViews": views,
		"buffers": [{"byteLength": len(blob)}], "materials": [{"name": "paint", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
		"textures": [{"source": 0}], "images": [{"bufferView": picture, "mimeType": "image/png"}]}
	text = json.dumps(document).encode()
	text += b" " * (-len(text) % 4)
	body = len(text).to_bytes(4, "little") + b"JSON" + text + len(blob).to_bytes(4, "little") + b"BIN\0" + bytes(blob)
	Path(path).write_bytes(b"glTF" + (2).to_bytes(4, "little") + (12 + len(body)).to_bytes(4, "little") + body)


class SpeckleTest(unittest.TestCase):
	# The paint round a duct (speckle()): a tube round the left duct's axis from
	# FS 460 to 545, its sheet's rows along it and its columns round it
	def tube(self, stop=545):
		run = np.array(check.FACTS["layout"]["inlet"]["duct"]["sections"], float)
		def at(station, turn):
			middle = [np.interp(station, run[:, 0], run[:, k]) for k in (2, 1)]
			return [station, middle[0] + 10 * math.cos(turn), -middle[1] + 10 * math.sin(turn)], [turn / (2 * math.pi), (station - 460) / 85]
		tris, uvs = [], []
		for station in range(460, stop, 5):
			for k in range(24):
				a, b, c, d = (at(station + s, (k + t) * math.pi / 12) for s, t in ((0, 0), (5, 0), (5, 1), (0, 1)))
				for f in ((a, b, c), (a, c, d)):
					tris.append([p for p, _ in f])
					uvs.append([q for _, q in f])
		return np.array(tris), np.array(uvs)

	def test_a_speckled_stretch_stands_out_and_an_even_fade_does_not(self):
		even = np.repeat(np.linspace(0.3, 0.16, 128)[:, None], 128, 1).astype(np.float32)
		self.assertLess(check.speckle(*self.tube(), even)[0], 0.03)
		rng = np.random.default_rng(4)
		spotted = even.copy()
		rows = slice(int(128 * 42 / 85), int(128 * 50 / 85))   # FS 502 to 510
		spotted[rows] = np.where(rng.random(spotted[rows].shape) < 0.5, 0.15, 0.3)
		spread, station = check.speckle(*self.tube(), spotted)
		self.assertGreater(spread, 0.12)
		self.assertEqual(station, 502)

	def test_a_duct_with_walls_missing_is_not_passed(self):
		even = np.full((128, 128), 0.2, np.float32)
		with self.assertRaises(ValueError):
			check.speckle(*self.tube(stop=500), even)


class DuctTest(unittest.TestCase):
	# The inlet ducts' checks (layout.inlet): what a sight line ends on
	# (head_on()), rays from a duct's axis meeting its own faces first
	# (strays()) and the paint where rays from an eye meet its walls (shades());
	# on a model of a round tube along the stations, closed by a fan
	def jet(self, d, *nodes):
		path = Path(d) / "m.glb"
		painted(path, [{"name": "inlet_left", "mesh": nodes[0]}] + list(nodes[1:]), np.array([[255, 128, 0]] * 2, np.uint8))
		(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
		return check.Jet(path, Path(d) / "m.json")

	def test_head_on(self):
		with tempfile.TemporaryDirectory() as d:
			jet = self.jet(d, tube())
			tris = jet.tris(["inlet_left"])
			start = check.FRAME.model(np.array([[400.0, 100.0, -30.0]]))[0]
			# down the axis it meets the end across it, the end's station
			station, across = check.head_on(tris, start, check.FRAME.axes @ np.array([1.0, 0.0, 0.0]))
			self.assertAlmostEqual(station, 500.0, places=3)
			self.assertTrue(across)
			# at a slant it meets a wall, which lies along the axis
			slant = check.FRAME.axes @ np.array([1.0, 0.0, 0.25])
			station, across = check.head_on(tris, start, slant / np.linalg.norm(slant))
			self.assertLess(station, 500.0)
			self.assertFalse(across)
			self.assertIsNone(check.head_on(tris, start, check.FRAME.axes @ np.array([-1.0, 0.0, 0.0])))

	def test_strays(self):
		stations = [440.0, 460.0, 480.0]
		with tempfile.TemporaryDirectory() as d:
			self.assertEqual(check.strays(self.jet(d, tube()), "inlet_left", stations), 0)
		# a part standing in the duct, a hole in its walls, a station past its end
		with tempfile.TemporaryDirectory() as d:
			i = 0.0254
			strut = box(((456 - 475) * i, (92 - 105) * i, -34 * i), ((456 - 470) * i, (112 - 105) * i, -30 * i))
			self.assertGreater(check.strays(self.jet(d, tube(), {"name": "fuselage", "mesh": strut}), "inlet_left", stations), 0)
		with tempfile.TemporaryDirectory() as d:
			self.assertGreater(check.strays(self.jet(d, tube(gap=(3, 5, 6))), "inlet_left", stations), 0)
		with tempfile.TemporaryDirectory() as d:
			self.assertEqual(check.strays(self.jet(d, tube()), "inlet_left", stations + [520.0], count=12), 12)
		# its faces turned out, met from behind: every ray
		with tempfile.TemporaryDirectory() as d:
			self.assertEqual(check.strays(self.jet(d, tube(turned=True)), "inlet_left", stations, count=12), 36)

	def test_strays_beyond(self):
		# what stands at the duct's end counts as its own, but only when named
		stations = [440.0, 460.0, 480.0]
		i = 0.0254
		stage = {"name": "fan_left", "mesh": box(((456 - 495) * i, (84 - 105) * i, -46 * i), ((456 - 490) * i, (116 - 105) * i, -14 * i))}
		with tempfile.TemporaryDirectory() as d:
			jet = self.jet(d, tube(), stage)
			self.assertGreater(check.strays(jet, "inlet_left", stations), 0)
			self.assertEqual(check.strays(jet, "inlet_left", stations, beyond=("fan_left",)), 0)

	def test_what_the_game_leaves_undrawn(self):
		self.assertEqual(check.undrawn(["fuselage", "gear_door_inner_left", "gear_left_strut", "gear_nose_strut", "well_main_left"]), ("gear_left_strut", "gear_nose_strut"))

	def test_strays_without(self):
		i = 0.0254
		leg = {"name": "gear_left_strut", "mesh": box(((456 - 475) * i, (88 - 105) * i, -34 * i), ((456 - 465) * i, (104 - 105) * i, -26 * i))}
		with tempfile.TemporaryDirectory() as d:
			jet = self.jet(d, tube(), leg)
			self.assertGreater(check.strays(jet, "inlet_left", [440.0, 460.0]), 0)
			self.assertEqual(check.strays(jet, "inlet_left", [440.0, 460.0], without=("gear_left_strut",)), 0)

	def test_overlap(self):
		# a leg up through the floor (WL 90) by 6 in; one lying under it; one
		# beside the duct, higher than its floor
		i = 0.0254
		leg = lambda low, high, bl=-30: {"name": "gear_left_strut", "mesh": box(((456 - 462) * i, (low - 105) * i, (bl - 2) * i), ((456 - 458) * i, (high - 105) * i, (bl + 2) * i))}
		beside = dict(leg(80, 110, -50), name="gear_left_wheel")
		for parts, over in (([leg(80, 96)], 6.0), ([leg(80, 89)], 0.0), ([beside], 0.0), ([leg(80, 96), beside], 6.0)):
			with tempfile.TemporaryDirectory() as d:
				self.assertAlmostEqual(check.overlap(self.jet(d, tube(), *parts), "inlet_left", [p["name"] for p in parts], np.arange(440.0, 480.0, 4.0)), over, places=2)

	def test_glimpsed(self):
		# a fan at the end of a right duct, a sill across it hiding the fan's
		# lower part, seen by a camera turned every way: the sill's edge where
		# the camera's own arithmetic puts it, then a sill an inch higher
		i = 0.0254
		b = lambda name, f0, f1, w0, w1, b0, b1: {"name": name, "mesh": box(((456 - f1) * i, (w0 - 105) * i, b0 * i), ((456 - f0) * i, (w1 - 105) * i, b1 * i))}
		eye, focal, middle = np.array([380.0, 101.0, 31.0]), 2000.0, [500.0, 400.0]
		az, el, roll = 1.5, -2.0, 25.0
		def seen(p):
			# turned one axis at a time: about up, about right, about ahead
			d, r, u = p[0] - eye[0], -(p[2] - eye[2]), p[1] - eye[1]
			a, e, t = np.radians([az, el, roll])
			d, r = d * math.cos(a) - r * math.sin(a), r * math.cos(a) + d * math.sin(a)
			d, u = d * math.cos(e) + u * math.sin(e), u * math.cos(e) - d * math.sin(e)
			r, u = r * math.cos(t) + u * math.sin(t), u * math.cos(t) - r * math.sin(t)
			return [middle[0] + focal * r / d, middle[1] - focal * u / d]
		face, radius = 499.0, 9.0
		at = seen([face, 100.0, 30.0])
		view = {"eye": eye.tolist(), "turn": [az, el, roll], "focal": focal, "middle": middle, "ring": [*at, focal * radius / (face - eye[0])], "floor": [seen([470.0, 96.0, bl]) for bl in (27.0, 30.0, 33.0)]}
		def look(top, *parts, fan=85):
			with tempfile.TemporaryDirectory() as d:
				path = Path(d) / "m.glb"
				painted(path, [dict(b("inlet_right", 465, 470, 85, top, 15, 45)), b("fan_right", 499, 505, fan, 115, 15, 45), *parts], np.array([[255, 128, 0]] * 2, np.uint8))
				(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
				return check.glimpsed(check.Jet(path, Path(d) / "m.json"), view, face, (100.0, 30.0), radius)
		share, off = look(96.0)
		self.assertLess(max(map(abs, off)), 0.1)
		self.assertTrue(0.6 < share < 0.95, share)
		higher, raised = look(97.0)
		self.assertLess(higher, share)
		for o in raised:
			self.assertAlmostEqual(o, -1.0 * (face - eye[0]) / (470 - eye[0]) / math.cos(math.radians(roll)), delta=0.1)
		# a fan that ends above the photo's edge of itself, nothing hiding it, is
		# not the floor's miss; a floor over that fan's foot is
		self.assertLess(max(map(abs, look(90.0, fan=97)[1])), 0.1)
		self.assertLess(max(look(99.0, fan=97)[1]), -0.5)
		# a stowed leg in the way is not drawn; a door, or no sight of the fan at all, counts
		self.assertEqual(look(96.0, b("gear_right_strut", 440, 445, 90, 110, 20, 40))[0], share)
		blocked, none = look(96.0, b("gear_door_inner_right", 440, 445, 80, 120, 10, 50))
		self.assertEqual(blocked, 0.0)
		self.assertEqual(none, [-math.inf] * 3)

	def test_shades(self):
		# the atlas a gradient along the tube, light at its mouth: the walls
		# met deeper read darker, and a ray another part stops is left out
		with tempfile.TemporaryDirectory() as d:
			image = np.array([np.linspace(1.0, 0.0, 64)] * 4)
			jet = self.jet(d, tube())
			eye = np.array([380.0, 100.0, -30.0])
			aims = [np.array([420.0, 100.0 + w, -30.0 + b]) for w in (-6.0, 0.0, 6.0) for b in (-6.0, 6.0)] + [np.array([420.0, 100.0, -30.0])]
			values, points = check.shades(jet, image, "inlet_left", [eye], aims, lambda p: p[0] < 499.0)
			self.assertEqual(len(values), 6)   # down the axis it meets the end, left out
			np.testing.assert_allclose(values, 1.0 - (points[:, 0] - 420.0) / 80.0, atol=0.03)
			blocker = box(((456 - 410) * 0.0254, -10 * 0.0254, -40 * 0.0254), ((456 - 405) * 0.0254, 0.0, -20 * 0.0254))
			blocked, _ = check.shades(self.jet(d, tube(), {"name": "fuselage", "mesh": blocker}), image, "inlet_left", [eye], aims, lambda p: p[0] < 499.0)
			self.assertLess(len(blocked), len(values))


class WorksTest(unittest.TestCase):
	# What a tailpipe shows from behind (works(), axial(), spokes()), on a
	# model of flat pieces at the facts' own places: rings, and a spoke for
	# each bar, plate, strut and blade
	B = check.FACTS["layout"]["burner"]

	@staticmethod
	def point(station, radius, turn):
		# a corner by the left engine's axis, in the model frame
		engine = check.FACTS["engine"]
		axis = check.value(engine["buttline"]) * 12 - (station - check.value(check.FACTS["reference"]["station"])) * math.tan(math.radians(check.value(engine["angle"])))
		a = math.radians(turn)
		return check.FRAME.model(np.array([[station, check.FACTS["layout"]["nozzle"]["waterline"] + radius * math.cos(a), -axis + radius * math.sin(a)]]))[0]

	def ring(self, station, r0, r1, sides=72):
		v = [self.point(station, r, 360 * k / sides) for r in (r0, r1) for k in range(sides)]
		return np.array(v), np.array([t for k in range(sides) for t in ((k, (k + 1) % sides, sides + k), ((k + 1) % sides, sides + (k + 1) % sides, sides + k))])

	def spoke(self, station, inner, outer, count, ahead=0.5):
		v = [self.point(*p) for k in range(count) for p in ((station, inner, 360 / count * k), (station, outer, 360 / count * k), (station - ahead, inner, 360 / count * (k + 0.02)))]
		return np.array(v), np.arange(3 * count).reshape(-1, 3)

	def rows(self, d, blades=None, lid=False):
		b, h, t = self.B, self.B["holder"], self.B["turbine"]
		casing = b["liner"][1]
		tip = self.ring(t["cone"][2], 0.0, 1.0)
		pieces = [self.ring(b["flameholder"], *h["outer"]), self.ring(h["aft"], *h["inner"]), tip, self.spoke(h["bars"]["station"], h["bars"]["reach"], casing, h["bars"]["count"]),
			self.spoke(h["lobes"]["station"], h["outer"][1], h["lobes"]["radius"], h["lobes"]["count"]), self.spoke(t["blades"]["stations"][1], t["blades"]["radius"], casing, blades or t["blades"]["count"]),
			self.spoke(t["frame"]["stations"][0], t["cone"][0], casing, t["frame"]["struts"])]
		if lid:
			pieces.append(self.ring(b["flameholder"], 0.0, h["outer"][0]))
		path = Path(d) / "m.glb"
		painted(path, [{"name": "turbine_left", "mesh": merged(pieces)}, {"name": "fuselage", "mesh": self.ring(b["back"], 0.0, casing)}], np.array([[255, 128, 0]] * 2, np.uint8))
		(Path(d) / "m.json").write_text(json.dumps({"joints": {}, "points": {}}))
		return {r["what"]: r for r in check.works(check.Jet(path, Path(d) / "m.json"), "left")}

	def bad(self, **change):
		with tempfile.TemporaryDirectory() as d:
			return [k for k, r in self.rows(d, **change).items() if check.failed(r)]

	def test_the_parts_at_their_places_pass(self):
		self.assertEqual(self.bad(), [])

	def test_a_blade_short_fails(self):
		self.assertEqual(self.bad(blades=self.B["turbine"]["blades"]["count"] - 1), ["left engine's turbine blades"])

	def test_a_lid_over_the_flameholder_fails(self):
		found = self.bad(lid=True)
		self.assertEqual(sum("share of rays" in k for k in found), 2)

	def test_spokes(self):
		self.assertEqual(check.spokes([0.1, 0.2, 90, 180.1, 180.3, 270, 359.9]), 4)   # the first and the last one group across the top
		self.assertEqual(check.spokes([]), 0)

	def test_axial(self):
		station, off, turn = check.axial(check.FRAME.source(np.array([self.point(650.0, 9.0, t) for t in (0.0, 90.0, 225.0)])))
		np.testing.assert_allclose(station, 650.0, atol=1e-6)
		np.testing.assert_allclose(off, 9.0, atol=1e-6)
		np.testing.assert_allclose(turn[1:], [90, 225], atol=1e-6)
		self.assertLess(min(turn[0], 360 - turn[0]), 1e-6)


def triangles(lo, hi):
	# a closed box's triangles in source coordinates (FS, WL, BL)
	v, f = box(lo, hi)
	return v[f]


class ShapeTest(unittest.TestCase):
	HULL = triangles((400, 100, -10), (500, 120, 10))

	def test_hidden_finds_a_part_inside_another_that_moves_with_it(self):
		# a box inside the fuselage, both in the jet's rigid frame, is hidden
		# whole; on a joint of its own (a gear leg), it is not judged against
		# the fuselage at all
		with tempfile.TemporaryDirectory() as d:
			path, points = Path(d) / "m.glb", Path(d) / "m.json"
			i = 0.0254
			glb(path, [{"name": "fuselage", "mesh": box(((456 - 500) * i, -5 * i, -10 * i), ((456 - 400) * i, 15 * i, 10 * i))},
				{"name": "gear", "mesh": box(((456 - 460) * i, 0, -2 * i), ((456 - 440) * i, 5 * i, 2 * i))}])
			points.write_text(json.dumps({"joints": {}, "points": {}}))
			self.assertEqual(check.hidden(path, points)["gear"][0], 12)
			points.write_text(json.dumps({"joints": {"gear": {"motion": "rotate"}}, "points": {}}))
			self.assertEqual(check.hidden(path, points), {})

	def test_a_wall_left_inside_a_wing_or_a_fin_is_found_on_that_panel_alone(self):
		# each panel two boxes end to end merged into one skin, the wall between them left in one panel at a time
		first, second = triangles((400, 100, -10), (450, 120, 10)), triangles((450, 100, -10), (500, 120, 10))
		between = lambda t: (t[:, :, 0] == 450).all(1)
		whole = np.concatenate([first[~between(first)], second[~between(second)]])
		walled = np.concatenate([whole, first[between(first)]])
		self.assertEqual((check.crowded(whole), check.crowded(walled)), (0, 4))
		panels = [f"{panel}_{side}" for panel in ("wing_inner", "wing_outer", "fin") for side in ("left", "right")]
		for worst in [None, *panels]:
			jet = types.SimpleNamespace(points=lambda names: (walled if names == [worst] else whole).reshape(-1, 3))
			rows = {row["what"].split()[2]: not check.failed(row) for row in check.walls(jet)}
			self.assertEqual(rows, {name: name != worst for name in panels})

	def test_enclosed(self):
		inside = np.array([[450, 110, 0], [401, 101, 9.5]], float)
		self.assertTrue(check.enclosed(inside, self.HULL).all())
		# just outside each face in turn
		outside = np.array([[399, 110, 0], [501, 110, 0], [450, 99, 0], [450, 121, 0], [450, 110, -11], [450, 110, 11]], float)
		self.assertFalse(check.enclosed(outside, self.HULL).any())
		# a point under a lid with nothing beneath it
		lid = triangles((400, 120, -10), (500, 121, 10))
		self.assertFalse(check.enclosed(np.array([[450, 110, 0]], float), lid).any())
		# inside walls open below: every way but down meets the hull
		open_below = np.delete(self.HULL, [4, 5], axis=0)
		self.assertFalse(check.enclosed(np.array([[450, 110, 0]], float), open_below).any())
		# inside a tube open at its ends: along it nothing at all is met
		tube = np.delete(self.HULL, [6, 7, 10, 11], axis=0)
		self.assertFalse(check.enclosed(np.array([[450, 110, 0]], float), tube).any())

	def test_crossed(self):
		# inside by its crossings' parity along the oblique rays, even beside a face's edge
		self.assertTrue(check.crossed(np.array([450.0, 110.0, 0.0]), self.HULL))
		self.assertTrue(check.crossed(np.array([400.01, 100.01, -9.99]), self.HULL))
		self.assertFalse(check.crossed(np.array([450.0, 125.0, 0.0]), self.HULL))
		self.assertFalse(check.crossed(np.array([399.0, 110.0, 0.0]), self.HULL))
		# with a hole in the top (FS 440-460, BL -5 to 5) two rays pass through
		# it: from 3 in above, they read inside and the other five outside; from
		# 3 in under, they read outside and the other five inside
		fs, bl = (400, 440, 460, 500), (-10, -5, 5, 10)
		top = np.array([[f, 120.0, b] for f in fs for b in bl])
		cells = [(a, b) for a in range(3) for b in range(3) if (a, b) != (1, 1)]
		lid = [top[list(t)] for a, b in cells for t in ((a * 4 + b, a * 4 + b + 1, (a + 1) * 4 + b + 1), (a * 4 + b, (a + 1) * 4 + b + 1, (a + 1) * 4 + b))]
		holed = np.array([t for t in self.HULL if not np.allclose(t[:, 1], 120)] + lid)
		self.assertFalse(check.crossed(np.array([442.44, 123.0, -4.55]), holed))
		self.assertTrue(check.crossed(np.array([447.12, 117.0, -2.76]), holed))

	def test_rim_and_the_closed_skin(self):
		# a box with a square hole in its top (FS 440-460, BL -5 to 5) and a
		# door flush over it (the speedbrake, as cut() lays it): the checks' fuselage is
		# closed by the door's outer face moved back in, and the door's rim
		# meets the hole's edge; moved an inch aft, it misses by an inch
		i = 0.0254
		x = lambda fs: (456 - fs) * i
		fs, bl = (400, 440, 460, 500), (-10, -5, 5, 10)
		top = np.array([[x(f), 15 * i, b * i] for f in fs for b in bl])
		cells = [(a, b) for a in range(3) for b in range(3) if (a, b) != (1, 1)]
		faces = [t for a, b in cells for t in ((a * 4 + b, a * 4 + b + 1, (a + 1) * 4 + b + 1), (a * 4 + b, (a + 1) * 4 + b + 1, (a + 1) * 4 + b))]
		v, f = box((x(500), -5 * i, -10 * i), (x(400), 15 * i, 10 * i))
		keep = [t for t in f if not all(abs(v[k][1] - 15 * i) < 1e-9 for k in t)]
		shell = (np.concatenate([v, top]), np.array([list(t) for t in keep] + [[len(v) + k for k in t] for t in faces]))
		with tempfile.TemporaryDirectory() as d:
			path, points = Path(d) / "m.glb", Path(d) / "m.json"
			for shift, want in ((0.0, 0.0), (1.0, 1.0)):
				# as cut() makes a door: its outer face, the same triangles under it turned in, and its edges
				corners = [(440 + shift, -5), (460 + shift, -5), (460 + shift, 5), (440 + shift, 5)]
				dv = np.array([[x(f), 15.0 * i, b * i] for f, b in corners] + [[x(f), 14.9 * i, b * i] for f, b in corners])
				df = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6)] + [t for k in range(4) for t in ((k, (k + 1) % 4, 4 + (k + 1) % 4), (k, 4 + (k + 1) % 4, 4 + k))]
				door = (dv, np.array(df))
				glb(path, [{"name": "fuselage", "mesh": shell}, {"name": "speedbrake", "mesh": door}])
				points.write_text(json.dumps({"joints": {}, "points": {}}))
				jet = check.Jet(path, points)
				self.assertAlmostEqual(check.rim(jet, "speedbrake"), want, places=3)
			# the probe's forward door, standing 0.3 in off the skin over what
			# its shell stands proud: level with the cover behind the gun's
			# fairing round it (a frame 5 in wide, that much off the skin too),
			# or 0.3 in off the hole where the cover lies on the skin
			for high, want in ((0.3, 0.0), (0.0, 0.3)):
				up = 15.3 + check.PROUD["probe_door_forward"]
				dv = np.array([[x(f), u * i, b * i] for u in (up, up - 0.25) for f, b in ((440, -5), (460, -5), (460, 5), (440, 5))])
				frame = np.array([[x(f), (15 + high) * i, b * i] for f in (435, 440, 460, 465) for b in (-9, -5, 5, 9)])
				glb(path, [{"name": "fuselage", "mesh": shell}, {"name": "gun_cover", "mesh": (frame, np.array(faces))}, {"name": "gun_fairing", "mesh": (frame + [5.0, 0.0, 0.0], np.array(faces))}, {"name": "probe_door_forward", "mesh": (dv, np.array(df))}])
				self.assertAlmostEqual(check.rim(check.Jet(path, points), "probe_door_forward"), want, places=3)
			# the same door cut as two panels abutting at FS 450, each with its
			# own corners, the second's seam split at BL 0 (as door() cuts a
			# door's convex pieces one by one, each subdivided its own way):
			# where they meet is no edge of the door's, so its rim still meets
			# the hole's
			def panel(ring):
				n = len(ring)
				pv = np.array([[x(f), 15.0 * i, b * i] for f, b in ring] + [[x(f), 14.9 * i, b * i] for f, b in ring])
				outer = [(0, k, k + 1) for k in range(1, n - 1)]
				inner = [(n, n + k + 1, n + k) for k in range(1, n - 1)]
				walls = [t for k in range(n) for t in ((k, (k + 1) % n, n + (k + 1) % n), (k, n + (k + 1) % n, n + k))]
				return pv, outer + inner + walls
			(va, fa), (vb, fb) = panel([(440, -5), (450, -5), (450, 5), (440, 5)]), panel([(450, 0), (450, -5), (460, -5), (460, 5), (450, 5)])
			halves = (np.concatenate([va, vb]), np.array(fa + [tuple(k + len(va) for k in t) for t in fb]))
			glb(path, [{"name": "fuselage", "mesh": shell}, {"name": "speedbrake", "mesh": halves}])
			jet = check.Jet(path, points)
			self.assertAlmostEqual(check.rim(jet, "speedbrake"), 0.0, places=3)
			# a second door cut from the same skin: overlapping the first by
			# 5 in, they lie on each other; abutting it, they do not, though
			# a sliver of its faces 0.01 in wide runs along the edge they share
			# (as the cut leaves them)
			def plate(stations):
				n = len(stations)
				# the probe's door standing its PROUD off the skin
				pv = np.array([[x(f), h * i, b * i] for h in (15.0 + check.PROUD["probe_door"], 14.9) for f in stations for b in (-5, 5)])
				outer = [t for k in range(n - 1) for t in ((2 * k, 2 * k + 2, 2 * k + 3), (2 * k, 2 * k + 3, 2 * k + 1))]
				inner = [(a + 2 * n, c + 2 * n, b + 2 * n) for a, b, c in outer]
				ring = [2 * k for k in range(n)] + [2 * k + 1 for k in reversed(range(n))]
				sides = [t for a, b in zip(ring, ring[1:] + ring[:1]) for t in ((a, b, b + 2 * n), (a, b + 2 * n, a + 2 * n))]
				return pv, np.array(outer + inner + sides)

			for stations, want in (((455, 465), True), ((460, 460.01, 470), False)):
				glb(path, [{"name": "fuselage", "mesh": shell}, {"name": "speedbrake", "mesh": door}, {"name": "probe_door", "mesh": plate(stations)}])
				jet = check.Jet(path, points)
				self.assertEqual(check.stacked(jet, ["speedbrake", "probe_door"]) > 0, want, stations)
			glb(path, [{"name": "fuselage", "mesh": shell}, {"name": "speedbrake", "mesh": door}])
			jet = check.Jet(path, points)
			self.assertEqual(len(jet.opened()) + 2, len(jet.tris(["fuselage"])))
			closed = check.heights(jet.points(["fuselage"]).reshape(-1, 3, 3), np.array([449.0, 451.0]), np.array([-1.0, 1.0]))
			np.testing.assert_allclose(closed, 120.0, atol=1e-6)

	def test_a_doors_outer_face_is_found_whole(self):
		# a door 0.7 in deep whose inner face is drawn in 0.2 in, so its edges
		# slope, its outer face bent 15 degrees and cut into slivers 0.05 in
		# wide along its rim, a small bracket in it turned the same way: the
		# outer face is all of it and nothing else, for a door facing up as for
		# one facing down
		i = 0.0254
		slope = math.tan(math.radians(15))
		level = lambda f: 15.0 - max(0.0, f - 450) * slope
		across = lambda reach, deep: np.array([[(456 - f) * i, (level(f) - deep) * i, b * i] for f in (440 + reach, 450, 460 - reach) for b in (-5 + reach, 5 - reach)])
		rim = [0, 2, 4, 5, 3, 1]
		round_ = lambda a, b: [t for k, m in zip(rim, rim[1:] + rim[:1]) for t in ((a + k, a + m, b + m), (a + k, b + m, b + k))]
		face = [(0, 1, 3), (0, 3, 2), (2, 3, 5), (2, 5, 4)]
		bracket = np.array([[(456 - 445) * i, 14.6 * i, 0], [(456 - 446) * i, 14.6 * i, 0], [(456 - 445) * i, 14.6 * i, i]])
		v = np.concatenate([across(0.0, 0.0), across(0.05, 0.0), across(0.2, 0.7), bracket])
		outer = [tuple(6 + k for k in t) for t in face] + round_(6, 0)
		walls = round_(0, 12)
		f = np.array(outer + walls + [tuple(12 + k for k in t) for t in face] + [(18, 19, 20)])
		with tempfile.TemporaryDirectory() as d:
			path, points = Path(d) / "m.glb", Path(d) / "m.json"
			points.write_text(json.dumps({"joints": {}, "points": {}}))
			for name, turn in (("speedbrake", 1), ("gear_door_inner_left", -1)):
				# its faces turned out: the outer face to the door's side, the
				# inner away from it, the walls from its middle
				w = v * [1, turn, 1]
				t = w[f]
				out = np.concatenate([np.tile([0, turn, 0], (len(outer), 1)), (t.mean(1) - w.mean(0))[len(outer):len(outer) + len(walls)] * [1, 0, 1], np.tile([0, -turn, 0], (len(face), 1)), [[0, turn, 0]]])
				away = np.einsum("ij,ij->i", np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), out) > 0
				glb(path, [{"name": name, "mesh": (w, np.where(away[:, None], f, f[:, ::-1]))}])
				got = check.Jet(path, points).faces(name)
				self.assertEqual(len(got), len(outer), name)
				area = np.linalg.norm(np.cross(got[:, 1] - got[:, 0], got[:, 2] - got[:, 0]), axis=1).sum() / 2 / i ** 2
				self.assertAlmostEqual(area, 100 + 100 / math.cos(math.radians(15)), places=2)

	def test_outline_normals_are_the_doors_face(self):
		# a door flush in a hole in a box's top, as cut() lays it, its edges'
		# walls slivers 0.1 in deep: each outline point's normal is its outer
		# face's, up, though the triangle whose centre lies nearest is most
		# often a wall's, square to it (the seam's paint was read along those)
		i = 0.0254
		x = lambda fs: (456 - fs) * i
		fs, bl = (400, 440, 460, 500), (-10, -5, 5, 10)
		top = np.array([[x(f), 15 * i, b * i] for f in fs for b in bl])
		cells = [(a, b) for a in range(3) for b in range(3) if (a, b) != (1, 1)]
		faces = [t for a, b in cells for t in ((a * 4 + b, a * 4 + b + 1, (a + 1) * 4 + b + 1), (a * 4 + b, (a + 1) * 4 + b + 1, (a + 1) * 4 + b))]
		v, f = box((x(500), -5 * i, -10 * i), (x(400), 15 * i, 10 * i))
		keep = [t for t in f if not all(abs(v[k][1] - 15 * i) < 1e-9 for k in t)]
		shell = (np.concatenate([v, top]), np.array([list(t) for t in keep] + [[len(v) + k for k in t] for t in faces]))
		corners = [(440, -5), (460, -5), (460, 5), (440, 5)]
		dv = np.array([[x(f), 15.0 * i, b * i] for f, b in corners] + [[x(f), 14.9 * i, b * i] for f, b in corners])
		df = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6)] + [t for k in range(4) for t in ((k, (k + 1) % 4, 4 + (k + 1) % 4), (k, 4 + (k + 1) % 4, 4 + k))]
		with tempfile.TemporaryDirectory() as d:
			path, points = Path(d) / "m.glb", Path(d) / "m.json"
			glb(path, [{"name": "fuselage", "mesh": shell}, {"name": "speedbrake", "mesh": (dv, np.array(df))}])
			points.write_text(json.dumps({"joints": {}, "points": {}}))
			jet = check.Jet(path, points)
			line, ups = check.outline(jet, "speedbrake", normals=True)
			self.assertEqual(len(line), len(ups))
			np.testing.assert_allclose(ups, np.tile([0.0, 1.0, 0.0], (len(ups), 1)), atol=1e-6)
			np.testing.assert_allclose(check.outline(jet, "speedbrake"), line)
			tris = check.FRAME.source(jet.tris(["speedbrake"]).reshape(-1, 3)).reshape(-1, 3, 3)
			nearest = [np.argmin(np.linalg.norm(tris.mean(1) - q, axis=1)) for q in check.FRAME.source(line)]
			sideways = np.abs(check.outward(tris[nearest])[:, 1]) < 0.1
			self.assertGreater(sideways.mean(), 0.5)

	def test_depths(self):
		# a door as cut() makes it, here standing 0.15 in over the skin, its
		# inner face 0.1 under, each edge split at the skin, the band above in
		# the paint and the band below white: its white faces lie the 0.15 in
		# under its outer face, at their shallowest, and its painted ones that
		# far at their deepest; an edge white all the way up reaches the outer face
		i = 0.0254
		x = lambda fs: (456 - fs) * i
		ring = [(440, -5), (460, -5), (460, 5), (440, 5)]
		level = lambda wl: np.array([[x(f), wl * i, b * i] for f, b in ring])
		outer, skin, inner = level(15.15), level(15.0), level(14.9)
		face = np.array([outer[[0, 1, 2]], outer[[0, 2, 3]]])
		bands = lambda hi, lo: np.array([t for k in range(4) for t in ((hi[k], hi[(k + 1) % 4], lo[(k + 1) % 4]), (hi[k], lo[(k + 1) % 4], lo[k]))])
		back = np.array([inner[[0, 2, 1]], inner[[0, 3, 2]]])

		class Model:
			def __init__(self, finishes):
				self.finishes = finishes

			def parts(self, posed=None, materials=None):
				return {"door": np.concatenate([self.finishes[m] for m in materials])}

		class Jet:
			joints = {}

			def __init__(self, finishes):
				self.model = Model(finishes)

			def faces(self, name):
				return face

		split = Jet({"paint": np.concatenate([face, bands(outer, skin)]), "white": np.concatenate([bands(skin, inner), back])})
		self.assertAlmostEqual(float(check.depths(split, "door", "white").min()), 0.15, places=4)
		self.assertAlmostEqual(float(check.depths(split, "door", "paint").max()), 0.15, places=4)
		whole = Jet({"paint": face, "white": np.concatenate([bands(outer, inner), back])})
		self.assertAlmostEqual(float(check.depths(whole, "door", "white").min()), 0.0, places=4)
		self.assertAlmostEqual(float(check.depths(whole, "door", "paint").max()), 0.0, places=4)
		# a door with no faces in a finish cannot be measured
		with self.assertRaises(KeyError):
			check.depths(Jet({"paint": face, "white": np.zeros((0, 3, 3))}), "door", "white")

	def test_seam(self):
		# a plate lying 0.15 in over the box's top all along: one stays on top
		lid = triangles((420, 120.1, -8), (480, 120.15, 8))
		self.assertEqual(check.seam(lid, self.HULL, np.concatenate([lid, self.HULL]), "above"), 0.0)
		# a plate tilted 0.1 in over its 60 in, crossing the top halfway: it stands on top over one half and under
		# the other, all of it within half an inch, a ragged line
		tilt = triangles((420, 119.95, -8), (480, 120.0, 8))
		tilt[..., 1] += (tilt[..., 0] - 450) * 0.1 / 60
		ragged = check.seam(tilt, self.HULL, np.concatenate([tilt, self.HULL]), "above")
		self.assertGreater(ragged, 100)
		# the same, seen from below, where the box's own bottom hides it
		self.assertEqual(check.seam(tilt, self.HULL, np.concatenate([tilt, self.HULL]), "below"), 0.0)
		# the same under a cover: hidden, so no seam
		cover = triangles((410, 125, -12), (490, 126, 12))
		self.assertEqual(check.seam(tilt, self.HULL, np.concatenate([tilt, self.HULL, cover]), "above"), 0.0)
		# plates crossing the top off the grid's lines, steeply (45 deg) and less so (22 deg): clean lines, no
		# seam, though cells either side of each, within half an inch, have each on top
		for slope in (1.0, 0.4):
			steep = triangles((420, 119.9, -8), (480, 120.0, 8))
			steep[..., 1] += (steep[..., 0] - 450.2) * slope
			self.assertEqual(check.seam(steep, self.HULL, np.concatenate([steep, self.HULL]), "above"), 0.0, slope)
		# from outboard: the same tilted plate on the box's starboard side
		side = triangles((420, 102, 9.95), (480, 118, 10.0))
		side[..., 2] += (side[..., 0] - 450) * 0.1 / 60
		self.assertGreater(check.seam(side, self.HULL, np.concatenate([side, self.HULL]), "outboard"), 100)

	def test_bends(self):
		stations = np.arange(200.0, 400.0, 1.0)
		free = np.ones(len(stations), bool)
		rows = lambda line: np.stack([line, line, line])

		def creases(found):
			return [(stations[i], round(c, 2)) for _, i, _, c in found if abs(c) > 0.1]

		# a smooth curve, however tight, is no crease
		curve = rows(0.004 * (stations - 300) ** 2)
		found = check.bends(curve, 1.5, free)
		self.assertTrue(found)
		self.assertEqual(creases(found), [])
		self.assertGreater(max(abs(b) for _, _, b, _ in found), 1.5)
		# a kink is: the slope turning by 0.1 at FS 300 (5.7 deg), read at five-sixths of that (the 3 in average)
		kink = rows(np.where(stations < 300, 0.0, 0.1 * (stations - 300)))
		found = creases(check.bends(kink, 1.5, free))
		self.assertTrue(found)
		self.assertTrue(all(abs(s - 300) <= 2 for s, _ in found))
		self.assertAlmostEqual(max(abs(c) for _, c in found), math.degrees(math.atan(0.1)) * 5 / 6, delta=0.3)
		# not where the skin has a real edge, nor across a jump between surfaces, nor on a face turned away
		edge = free & ~((stations >= 290) & (stations <= 310))
		self.assertEqual(creases(check.bends(kink, 1.5, edge)), [])
		jump = kink + rows(np.where(stations < 297, 0.0, 1.0))
		self.assertEqual([s for s, _ in creases(check.bends(jump, 1.5, free)) if abs(s - 300) < 8], [])
		# unless no step is an edge: a cliff then reads as a sharp bend
		cliff = rows(np.where(stations < 300, 0.0, -6.0))
		self.assertEqual(creases(check.bends(cliff, 1.5, free)), [])
		self.assertGreater(max(abs(c) for _, c in creases(check.bends(cliff, 1.5, free, jump=None))), 30)
		steep = np.stack([kink[0], kink[0] + 1.2, kink[0] + 2.4])
		self.assertEqual(creases(check.bends(steep, 1.5, free)), [])
		# a mask per line: left out on the line whose mask holds the edge, read on the others
		wide = np.stack([kink[0]] * 4)
		masks = np.stack([free, edge, free, free])
		found = check.bends(wide, 1.5, masks)
		self.assertTrue(any(j == 2 and abs(c) > 0.1 for j, _, _, c in found))
		self.assertFalse(any(j == 1 and abs(stations[i] - 300) < 8 and abs(c) > 0.1 for j, i, _, c in check.bends(np.stack([kink[0]] * 3), 1.5, np.stack([free, edge, free]))))

	def test_arch(self):
		# a half circle cut in n edges turns 180/n deg at each corner: a
		# polygon's corners show, in whatever order the cut gives its points,
		# while a fine arc's own curve does not, however tight
		def section(n, radius=9.0):
			a = np.linspace(-math.pi / 2, math.pi / 2, n + 1)
			return np.stack([np.full_like(a, 240.0), 150 + radius * np.cos(a), radius * np.sin(a)], axis=1)

		order = np.random.default_rng(1).permutation(17)
		self.assertGreater(check.arch(section(16)[order]), 8)
		self.assertGreater(check.arch(section(32)), 4)
		self.assertLess(check.arch(section(512)), 0.1)
		self.assertLess(check.arch(section(512, 3.0)), 0.1)
		# a point cut twice (a face's diagonal) counts once
		twice = section(16)
		self.assertAlmostEqual(check.arch(np.concatenate([twice, twice + [0, 0.001, 0]])), check.arch(twice), places=6)
		# the cut through a strip of thin twisted faces: the column edges'
		# crossings on the arc every 0.23 in, and between each pair the
		# diagonal's, 0.006 in off it. It turns 7 deg from one edge to the
		# next, but stands nowhere off the arc a seat could see
		a = np.linspace(-math.pi / 2, math.pi / 2, 124)
		along = np.ravel(np.stack([a[:-1], a[:-1] + np.diff(a) * 0.14 / 0.23], axis=1))
		radius = np.ravel(np.stack([np.full(123, 9.0), np.full(123, 9.006)], axis=1))
		strip = np.stack([np.full_like(along, 240.0), 150 + radius * np.cos(along), radius * np.sin(along)], axis=1)
		runs = np.diff(strip[:, 1:], axis=0)
		self.assertGreater(np.degrees(np.abs(np.diff(np.unwrap(np.arctan2(runs[:, 1], runs[:, 0]))))).max(), 5)
		self.assertLess(check.arch(strip), 1)
		# a point standing 0.2 in off a fine arch's top turns it sharply
		bump = section(512)
		bump[256, 1] += 0.2
		self.assertGreater(check.arch(bump), 30)
		# a sill turning out square at each foot lies beyond the spread
		lipped = np.concatenate([section(512), [[240.0, 150.0, -10.5], [240.0, 150.0, 10.5]]])
		self.assertAlmostEqual(check.arch(lipped), check.arch(section(512)), places=6)
		# too few points, or too short a run, to turn
		self.assertEqual(check.arch(section(16)[:2]), math.inf)
		self.assertEqual(check.arch(section(16, 0.1)), math.inf)

	def test_apart(self):
		# boxes half an inch apart stand half an inch apart; touching or
		# crossing, not at all; a corner off an edge by its diagonal
		tris = lambda lo, hi: (lambda v, f: v[f])(*box(lo, hi))
		one = tris((0.0, 0.0, 0.0), (10.0, 2.0, 2.0))
		self.assertAlmostEqual(check.apart(one, tris((0.0, 2.5, 0.0), (10.0, 4.0, 2.0))), 0.5, places=6)
		self.assertAlmostEqual(check.apart(one, tris((0.0, 2.0, 0.0), (10.0, 4.0, 2.0))), 0.0, places=6)
		self.assertAlmostEqual(check.apart(one, tris((2.0, 1.0, 1.0), (8.0, 4.0, 3.0))), 0.0, places=6)
		self.assertAlmostEqual(check.apart(one, tris((11.0, 3.0, 0.0), (12.0, 4.0, 2.0))), math.sqrt(2), places=6)
		self.assertEqual(check.apart(one, tris((50.0, 0.0, 0.0), (60.0, 2.0, 2.0))), float("inf"))
		# a long part whose face passes close while all its corners lie far off
		long = tris((-100.0, -1.0, -1.0), (100.0, 0.0, 1.0))
		self.assertAlmostEqual(check.apart(tris((0.0, 0.5, 0.0), (1.0, 1.5, 0.5)), long), 0.5, places=6)
		# further apart than the search's reach, with a sliver of one reaching
		# toward the other: the box's own corners, whose faces lie beyond the
		# reach, are still the nearest
		sliver = np.array([[[11.0, 0.0, 1.0], [11.9, 2.6, 1.0], [11.5, 0.0, 1.0]]])
		self.assertAlmostEqual(check.apart(np.concatenate([one, sliver]), tris((0.0, 4.5, 0.0), (10.0, 6.0, 2.0))), 2.5, places=6)

	def test_through(self):
		# two boxes crossing: their faces cross where an edge of either passes
		# through a face of the other; boxes touching face to face, lying
		# apart, or one wholly inside the other (no face crossing) do not
		tris = lambda lo, hi: (lambda v, f: v[f])(*box(lo, hi))
		one = tris((0.0, 0.0, 0.0), (10.0, 2.0, 2.0))
		hits = check.through(one, tris((4.0, 1.5, -1.0), (6.0, 4.0, 3.0)))
		self.assertTrue(len(hits))
		self.assertTrue(((hits[:, 1] >= 1.5 - 1e-9) & (hits[:, 1] <= 2.0 + 1e-9)).all())
		self.assertEqual(len(check.through(one, tris((0.0, 2.0, 0.0), (10.0, 4.0, 2.0)))), 0)
		self.assertEqual(len(check.through(one, tris((0.0, 2.0, 0.5), (5.0, 4.0, 1.5)))), 0)
		self.assertEqual(len(check.through(one, tris((0.0, 2.5, 0.0), (10.0, 4.0, 2.0)))), 0)
		self.assertEqual(len(check.through(one, tris((2.0, 0.5, 0.5), (8.0, 1.5, 1.5)))), 0)
		# a thin plate standing through the box's middle: none of its corners
		# inside the box, its faces crossed by the box's long edges
		self.assertTrue(len(check.through(one, tris((4.9, -1.0, -1.0), (5.1, 3.0, 3.0)))))

	def test_shrunk(self):
		# a box pulled in is the box with each face stepped in by the seam,
		# every copy of a corner alike; a plate grazing it by less than the
		# seam then clears it, one deeper does not
		tris = lambda lo, hi: (lambda v, f: v[f])(*box(lo, hi))
		one = tris((0.0, 0.0, 0.0), (10.0, 2.0, 2.0))
		self.assertTrue(np.allclose(check.shrunk(one, 0.1), tris((0.1, 0.1, 0.1), (9.9, 1.9, 1.9))))
		graze = tris((2.0, 1.95, 0.5), (8.0, 3.0, 1.5))
		self.assertTrue(len(check.through(one, graze)))
		self.assertEqual(len(check.through(check.shrunk(graze, 0.1), one)), 0)
		deep = tris((2.0, 1.5, 0.5), (8.0, 3.0, 1.5))
		self.assertTrue(len(check.through(check.shrunk(deep, 0.1), one)))

	def test_a_corner_along_an_edge_two_parts_share_is_not_thrown_down_it(self):
		# three planes meeting along one line, their normals leaning along it by
		# thousandths, as a loft's do: no one move steps in from all three, and
		# the corner part way along it goes a seam or two, not feet
		line = [np.array([10.0 * k, 0.0, 0.0]) for k in range(3)]
		tris = []
		for turn, lean in ((0, 0.003), (100, -0.003), (200, 0.003)):
			away = np.array([0.0, math.cos(math.radians(turn)), math.sin(math.radians(turn))])
			off = np.cross([1.0, 0, 0], away)
			far = [p + 5 * away + 5 * lean * k * off for k, p in enumerate(line)]
			for k in (0, 1):
				tris += [[line[k], line[k + 1], far[k]], [line[k + 1], far[k + 1], far[k]]]
		tris = np.array(tris)
		moved = np.linalg.norm(check.shrunk(tris, 0.1) - tris, axis=2)
		self.assertLess(moved[np.linalg.norm(tris - line[1], axis=2) < 1e-9].max(), 0.3)

	def test_boundary(self):
		# a shell's edge: the corners on sides one triangle alone has; a closed
		# box has none, the same box with its top's two triangles gone has its
		# top's four corners
		v, f = box((0.0, 0.0, 0.0), (1.0, 2.0, 3.0))
		self.assertEqual(len(check.boundary(v[f])), 0)
		top = [k for k, t in enumerate(f) if np.allclose(v[t][:, 1], 2.0)]
		self.assertEqual(len(top), 2)
		rim = check.boundary(v[np.delete(f, top, axis=0)])
		self.assertEqual(len(rim), 4)
		np.testing.assert_allclose(rim[:, 1], 2.0)

	def _jet(self, d, nodes, joints):
		path = Path(d) / "m.glb"
		glb(path, nodes)
		(Path(d) / "m.json").write_text(json.dumps({"joints": joints, "points": {}}))
		return check.Jet(path, Path(d) / "m.json")

	def test_pinned(self):
		# a pin carried by two members turning alike about one hinge stays put
		# between them; one turning about a hinge beside it, or keyed along
		# another curve to the same end, drifts away mid-stroke
		turn = lambda keys, drive="d": {"motion": "rotate", "axis": [0, 0, 1], "drive": drive, "keys": keys}
		bar = box((0.0, -0.05, -0.05), (1.0, 0.05, 0.05))
		with tempfile.TemporaryDirectory() as d:
			jet = self._jet(d, [{"name": "a", "mesh": bar}, {"name": "b", "mesh": bar}, {"name": "c", "translation": (0.1, 0, 0), "mesh": bar},
				{"name": "e", "mesh": bar}], {"a": turn([[0, 0], [1, 1.5]]), "b": turn([[0, 0], [1, 1.5]]), "c": turn([[0, 0], [1, 1.5]]), "e": turn([[0, 0], [0.5, 1.0], [1, 1.5]])})
			pin = np.array([1.0, 0.0, 0.0])
			self.assertAlmostEqual(check.pinned(jet, pin, ["a", "b"], lambda x: {"d": x}), 0.0, places=6)
			self.assertGreater(check.pinned(jet, pin, ["a", "c"], lambda x: {"d": x}), 1.0)
			self.assertGreater(check.pinned(jet, pin, ["a", "e"], lambda x: {"d": x}), 1.0)

	def test_clearance_sweeps_each_drive(self):
		# a mechanism's sweep (clearance(), SWEPT): a bar swinging on the probe
		# drive, still over the stroke's first 0.3, passes through a post
		# beside it mid-stroke; two parts riding the bar together overlap where
		# they stand, which its sweep leaves to the static checks; a door riding
		# the bar closes into the skin while it rests, its seat the wells
		# check's, where a part of any other name crossing the skin then is a
		# clash; a drive moving no part reports it missing
		turn = lambda drive: {"motion": "rotate", "axis": [0, 0, 1], "drive": drive, "keys": [[0, 0], [0.3, 0], [1, 1.5]]}
		with tempfile.TemporaryDirectory() as d:
			nodes = [{"name": "arm", "mesh": box((0.0, -0.05, -0.05), (1.0, 0.05, 0.05)), "children": [1, 2, 3, 4]},
				{"name": "cap", "mesh": box((0.8, -0.04, -0.04), (0.95, 0.04, 0.04))},
				{"name": "rib", "mesh": box((0.85, -0.06, -0.02), (0.9, 0.06, 0.02))},
				{"name": "probe_door", "mesh": box((0.3, -0.12, -0.04), (0.5, -0.06, 0.04))},
				{"name": "probe_fin", "mesh": box((0.3, -0.12, 0.2), (0.5, -0.06, 0.3))},
				{"name": "post", "mesh": box((0.45, 0.45, -0.1), (0.55, 0.55, 0.1))},
				{"name": "fuselage", "mesh": box((0.35, -0.3, -0.5), (0.45, -0.1, 0.5))}]
			jet = self._jet(d, nodes, {"arm": turn("probe")})
			rows = list(check.clearance(jet, "probe", 21))
			clash = [r for r in rows if r["what"].startswith("arm through post")]
			self.assertEqual(len(clash), 1)
			self.assertTrue(check.failed(clash[0]))
			self.assertLess(clash[0]["measured"], 21)
			self.assertFalse([r for r in rows if "cap" in r["what"] and "rib" in r["what"]])
			self.assertFalse([r for r in rows if r["what"].startswith("probe_door through")])
			fin = [r for r in rows if r["what"].startswith("probe_fin through fuselage")]
			self.assertEqual(len(fin), 1)
			self.assertIn("probe 0.0-0.3 ", fin[0]["what"])
			pairs = [r for r in rows if r["what"].startswith("pairs of parts crossing as the probe moves")]
			self.assertEqual(pairs[0]["measured"], 2)
			with self.assertRaises(KeyError):
				list(check.clearance(jet, "fold", 21))

	def test_a_joint_made_later_in_the_sweep_keeps_its_seat(self):
		# an arm whose end comes to rest in a socket at the stroke's end, clear
		# of it at the start: a clash, unless the pair is a joint made there
		# (MADE); and one made there is still seen crossing it elsewhere
		turn = {"motion": "rotate", "axis": [0, 0, 1], "drive": "probe", "keys": [[0, 0], [0.3, 0], [1, 1.5]]}
		socket, pair = box((0.95, -0.02, -0.02), (1.1, 0.02, 0.02)), ("arm", "socket")
		block = box((0.45, 0.45, -0.1), (0.55, 0.55, 0.1))
		both = (np.concatenate([socket[0], block[0]]), np.concatenate([socket[1], np.asarray(block[1]) + len(socket[0])]))

		def clashes(mesh, joined, made):
			with tempfile.TemporaryDirectory() as d:
				jet = self._jet(d, [{"name": "arm", "mesh": box((0.0, -0.05, -0.05), (1.0, 0.05, 0.05))}, {"name": "socket", "mesh": mesh}], {"arm": turn})
				with mock.patch.object(check, "JOINED", check.JOINED + joined), mock.patch.dict(check.MADE, made):
					return [r for r in check.clearance(jet, "probe", 21) if r["what"].startswith("arm through socket")]
		self.assertEqual(len(clashes(socket, [], {})), 1)
		self.assertEqual(len(clashes(socket, [pair], {})), 1)
		self.assertEqual(clashes(socket, [pair], {frozenset(pair): 0.0}), [])
		self.assertEqual(len(clashes(both, [pair], {frozenset(pair): 0.0})), 1)

	def test_what_a_door_carries(self):
		# a latch on the door is its own; a part beside it, or under the latch, is not
		cube = box((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
		with tempfile.TemporaryDirectory() as d:
			jet = self._jet(d, [{"name": "door", "mesh": cube, "children": [1]}, {"name": "latch", "mesh": cube, "children": [2]}, {"name": "pin", "mesh": cube}, {"name": "leg", "mesh": cube}], {})
			self.assertEqual(check.carried(jet.model, ["door", "missing"]), {"latch"})

	def test_vertical(self):
		# a vertical line through a box crosses its top and bottom; beside it, nothing
		tris = (lambda v, f: v[f])(*box((0.0, 1.0, 0.0), (10.0, 3.0, 2.0)))
		self.assertEqual(sorted(set(np.round(check.vertical(tris, 4.3, 0.7), 9))), [1.0, 3.0])
		self.assertEqual(len(check.vertical(tris, 12.0, 0.7)), 0)

	def test_each_store_part_hangs_from_its_carrier(self):
		self.assertEqual(check.carrier("rail_9"), "wing_outer_right")
		self.assertEqual(check.carrier("rail_2a"), "rack_2")
		self.assertEqual(check.carrier("launcher_8b"), "rack_8")
		self.assertEqual(check.carrier("tank_7"), "pylon_7")
		self.assertEqual(check.carrier("tank_5"), "pylon_5")
		self.assertEqual(check.carrier("pylon_5"), "fuselage")
		self.assertEqual(check.carrier("pylon_3"), "wing_inner_left")
		self.assertEqual(check.carrier("ejector_6"), "fuselage")
		# a wing pylon's BRU-32 hangs in its pylon, its sway brace pads from it
		self.assertEqual(check.carrier("ejector_8"), "pylon_8")
		self.assertEqual(check.carrier("ejector_3"), "pylon_3")
		self.assertEqual(check.carrier("ejector_5"), "pylon_5")
		self.assertEqual(check.carrier("brace_2c"), "ejector_2")
		self.assertEqual(check.carrier("brace_5a"), "ejector_5")

	def test_seated_over_a_hole_in_the_skin(self):
		# the skin a fin's root encloses is not built (hidden.py): a foot over
		# the hole stands in it and is passed over, not read against the floor
		# seen through it; the feet beside the hole are read as ever
		tris = lambda lo, hi: (lambda v, f: v[f])(*box(lo, hi))
		tiles = []
		for s0 in range(0, 100, 10):
			for b0 in range(-48, 52, 4):
				if 40 <= s0 < 60 and 36 <= b0 < 44:
					continue   # the hole under the fin, FS 40-60, BL 36-44
				c = np.array([[s0, 100.0, b0], [s0 + 10, 100.0, b0], [s0 + 10, 100.0, b0 + 4], [s0, 100.0, b0 + 4]])
				tiles += [c[[0, 1, 2]], c[[0, 2, 3]]]
		floor = tris((0.0, 89.0, -50.0), (100.0, 90.0, 50.0))
		skin = np.concatenate([np.array(tiles), floor])
		stations = np.arange(10.0, 90.0, 5.0)
		self.assertTrue(check.holed(skin, 50.0, 38.0))
		self.assertFalse(check.holed(skin, 30.0, 38.0))
		self.assertAlmostEqual(check.seated(tris((5.0, 99.5, 38.0), (95.0, 160.0, 42.0)), skin, stations), -0.5, places=6)
		# a fin lifted off the skin is still seen to stand off it
		self.assertAlmostEqual(check.seated(tris((5.0, 102.0, 38.0), (95.0, 160.0, 42.0)), skin, stations), 2.0, places=6)
		# a step in the skin's own shape is no hole
		step = np.concatenate([np.array(tiles), tris((40.0, 89.0, 36.0), (60.0, 99.0, 44.0))])
		self.assertFalse(check.holed(step, 50.0, 40.0))
		# a hole between a deck and a nacelle's shoulder 5 in under it,
		# falling away 5.5 in/in with an inch of it seen from above (the skin
		# beside the fin's root fairing at FS 597), is a hole
		shoulder = []
		for s0 in range(0, 100, 10):
			for b0 in np.arange(30.0, 43.25, 0.25):
				if 40 <= s0 < 60 and 37.5 <= b0 < 42.25:
					continue
				drop = lambda b: 125.2 - 0.25 * (b - 30.0) if b <= 37.5 else 118.1 - 5.5 * (b - 42.25)
				c = np.array([[s0, drop(b0), b0], [s0 + 10, drop(b0), b0], [s0 + 10, drop(b0 + 0.25), b0 + 0.25], [s0, drop(b0 + 0.25), b0 + 0.25]])
				shoulder += [c[[0, 1, 2]], c[[0, 2, 3]]]
		shoulder = np.concatenate([np.array(shoulder), tris((0.0, 79.0, -50.0), (100.0, 80.0, 43.25))])
		self.assertTrue(check.holed(shoulder, 50.0, 38.0))
		self.assertFalse(check.holed(shoulder, 30.0, 38.0))

	def test_proud(self):
		# A face turned aft stands proud of what lies behind it by its step: a
		# block on the skin ended square stands its height; one ending over a
		# lower block behind it, the difference; the part of a face inside
		# what lies behind it, nothing. Source coordinates mirror the model's
		# frame, so the boxes' faces are wound as the jet's read there
		mirrored = lambda lo, hi: (lambda v, f: v[f][:, ::-1])(*box(lo, hi))
		skin = mirrored((0.0, 90.0, -50.0), (100.0, 100.0, 50.0))
		np.testing.assert_allclose(check.standing(np.array([[50.0, 101.0, 0.0], [50.0, 99.0, 0.0]]), skin), [1.0, -1.0])
		block = mirrored((10.0, 100.0, 30.0), (50.0, 103.0, 40.0))
		self.assertAlmostEqual(check.proud(block, np.concatenate([skin, block])), 3.0, places=6)
		lower = mirrored((50.0, 100.0, 30.0), (80.0, 102.75, 40.0))
		self.assertAlmostEqual(check.proud(block, np.concatenate([skin, block, lower])), 0.25, places=6)
		sunk = mirrored((10.0, 97.0, 30.0), (50.0, 100.3, 40.0))
		self.assertAlmostEqual(check.proud(sunk, np.concatenate([skin, sunk])), 0.3, places=6)
		# nothing turned aft, nothing proud
		self.assertEqual(check.proud(block[:2], skin), 0.0)
		# and a ramp drawing in at 50 deg off aft is no face turned aft
		v = np.array([[10.0, 100.0, 30.0], [50.0, 100.0, 30.0], [52.5, 103.0, 30.0], [10.0, 103.0, 30.0]])
		v = np.concatenate([v, v + [0.0, 0.0, 10.0]])
		f = np.array([(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)])
		ramp = v[f][:, ::-1]
		self.assertEqual(check.proud(ramp, np.concatenate([skin, ramp])), 0.0)

	def test_outward(self):
		# out of the jet as it reads in source coordinates: a box's faces
		# wound as the jet's (mirrored), its top face up and its aft face aft
		v, f = box((0.0, 90.0, -10.0), (100.0, 100.0, 10.0))
		tris = v[f][:, ::-1]
		n = check.outward(tris)
		top = tris.mean(1)[:, 1] > 99.9
		aft = tris.mean(1)[:, 0] > 99.9
		np.testing.assert_allclose(n[top], np.tile([0.0, 1.0, 0.0], (top.sum(), 1)), atol=1e-12)
		np.testing.assert_allclose(n[aft], np.tile([1.0, 0.0, 0.0], (aft.sum(), 1)), atol=1e-12)

	def test_folds(self):
		# the angle between neighbouring faces' normals: none on a flat sheet,
		# the turn of a hinge, the sharpest of several, and nothing between
		# faces that share only a corner
		flat = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[1, 0, 0], [1, 1, 0], [0, 1, 0]]], float)
		self.assertAlmostEqual(check.folds(flat), 0.0, places=6)
		for angle in (30.0, 100.0):
			a = math.radians(angle)
			bent = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [0, 1, 0], [-math.cos(a), 0, math.sin(a)]]], float)
			self.assertAlmostEqual(check.folds(bent), angle, places=6)
		three = np.concatenate([flat, np.array([[[1, 0, 0], [2, 0, 1], [1, 1, 0]]], float)])
		self.assertAlmostEqual(check.folds(three), 45.0, places=6)
		apart = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 0, 0], [0, 0, 1], [-1, 0, 0]]], float)
		self.assertAlmostEqual(check.folds(apart), 0.0, places=6)
		# a sliver beside a face, turned whichever way its rounding left it, has no fold
		sliver = np.concatenate([flat, np.array([[[1, 0, 0], [0, 1, 0], [0.5, 0.5, 0.0005]]], float)])
		self.assertAlmostEqual(check.folds(sliver), 0.0, places=6)

	def test_hard(self):
		# a strip bent 60 deg along one 0.1 m edge, metres: shaded sharp (each
		# face its own normals) that edge is a hard line; shaded smooth, or with
		# its faces' normals parted at one end alone (a crease that dies out in
		# smooth skin), or bent less than asked, it is none
		def bent(angle):
			a = math.radians(angle)
			tris = 0.1 * np.array([[[0, 0, 0], [0, 1, 0], [-1, 0, 0]], [[0, 0, 0], [math.cos(a), 0, math.sin(a)], [0, 1, 0]]], float)
			return tris, np.array([[0.0, 0.0, 1.0], [-math.sin(a), 0.0, math.cos(a)]])

		tris, faces = bent(60.0)
		sharp = np.array([[faces[0]] * 3, [faces[1]] * 3])
		length, sharpest, where = check.hard(tris, sharp)
		self.assertAlmostEqual(length, 0.1, places=9)
		self.assertAlmostEqual(sharpest, 60.0, places=4)
		np.testing.assert_allclose(where, [0, 0.05, 0], atol=1e-9)
		mean = faces.mean(0) / np.linalg.norm(faces.mean(0))
		self.assertEqual(check.hard(tris, np.array([[mean, mean, faces[0]], [mean, faces[1], mean]])), (0.0, 0.0, None))
		self.assertEqual(check.hard(tris, np.array([[mean, faces[0], faces[0]], [mean, faces[1], faces[1]]])), (0.0, 0.0, None))
		self.assertEqual(check.hard(tris, np.array([[faces[0], mean, faces[0]], [faces[1], faces[1], mean]])), (0.0, 0.0, None))
		tris, faces = bent(15.0)
		sharp = np.array([[faces[0]] * 3, [faces[1]] * 3])
		self.assertEqual(check.hard(tris, sharp), (0.0, 0.0, None))
		self.assertAlmostEqual(check.hard(tris, sharp, 10.0)[0], 0.1, places=9)

	def test_averted(self):
		# two triangles a side of a square of 2 in, one corner of the second
		# shaded as if it looked down
		I = check.FRAME.unit
		tris = np.array([[[0, 0, 0], [2, 0, 0], [2, 2, 0]], [[0, 0, 0], [2, 2, 0], [0, 2, 0]]], float) * I
		normals = np.tile([0.0, 0.0, 1.0], (2, 3, 1))
		self.assertEqual(check.averted(tris, normals), (0, None))
		normals[1, 2] = [0.0, 0.6, -0.8]
		count, where = check.averted(tris, normals)
		self.assertEqual(count, 1)
		np.testing.assert_allclose(where / I, [2 / 3, 4 / 3, 0])
		normals[1, 2] = [0.0, 0.8, 0.6]   # 53 degrees off
		self.assertEqual(check.averted(tris, normals)[0], 0)
		self.assertEqual(check.averted(tris, normals, over=50.0)[0], 1)
		normals[1, 2] = [0.0, 0.6, -0.8]
		self.assertEqual(check.averted(tris, normals, least=2.1)[0], 0)   # each is 2 sq in

	def test_poking(self):
		skin = np.array([[[-3.0, 1.0], [0.0, 0.0]], [[0.0, 0.0], [3.0, 1.0]]])   # a belly's V, (buttline, waterline)
		self.assertAlmostEqual(check.poking(np.array([[1.5, 0.6], [-1.5, 0.8]]), skin), -0.1)
		self.assertAlmostEqual(check.poking(np.array([[1.5, 0.6], [-1.5, 0.2]]), skin), 0.3)
		self.assertIsNone(check.poking(np.array([[5.0, 0.0]]), skin))

	def test_shading(self):
		# a sheet in the model frame (metres) shading as exported: flat with
		# its own normals, nothing; a hinge shaded smooth (one normal at each
		# shared corner, the mean of its faces') turns, and each corner's normal
		# stands half the turn off its face; shaded sharp (each face its own
		# normals) it turns nothing; a triangle of no area (a cut's point on an
		# edge, split across) is counted, and its corners' noise judged in none
		up = np.array([0.0, 0.0, 1.0])
		flat = 0.1 * np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[1, 0, 0], [1, 1, 0], [0, 1, 0]]], float)
		self.assertEqual(check.shading(flat, np.tile(up, (2, 3, 1))), (0, 0.0, 0, 0.0, None))
		a = math.radians(60.0)
		bent = 0.1 * np.array([[[0, 0, 0], [0, 1, 0], [-1, 0, 0]], [[0, 0, 0], [math.cos(a), 0, math.sin(a)], [0, 1, 0]]], float)
		faces = np.array([up, [-math.sin(a), 0.0, math.cos(a)]])
		mean = faces.mean(0) / np.linalg.norm(faces.mean(0))
		smooth = np.array([[mean, mean, faces[0]], [mean, faces[1], mean]])
		flat_, off, worst, turn, where = check.shading(bent, smooth)
		self.assertEqual(flat_, 0)
		self.assertAlmostEqual(off, 30.0, places=4)
		self.assertAlmostEqual(turn, 60.0, places=4)
		sharp = np.array([[faces[0]] * 3, [faces[1]] * 3])
		flat_, off, worst, turn, where = check.shading(bent, sharp)
		self.assertAlmostEqual(off, 0.0, places=4)
		self.assertEqual((turn, where), (0.0, None))
		# a cut's point on the shared edge, its face split along the edge: no
		# area, its own normal noise, its corners' normals pointing anywhere
		cut = np.concatenate([flat, 0.1 * np.array([[[1, 0, 0], [0.4, 0.6, 0], [0, 1, 0]]], float)])
		noise = np.concatenate([np.tile(up, (2, 3, 1)), np.array([[[1.0, 0, 0], [0, 1.0, 0], [0, -1.0, 0]]])])
		flat_, off, worst, turn, where = check.shading(cut, noise)
		self.assertEqual((flat_, off, turn), (1, 0.0, 0.0))
		# but its normals bending a real neighbour's corner are seen
		noise[0, 1] = [1.0, 0, 0]
		self.assertAlmostEqual(check.shading(cut, noise)[1], 90.0, places=4)

	def test_lip(self):
		# the least a ring stands outside another round an axis, over the
		# angles asked: two circles 0.2 apart, a dent in the outer one's
		# reach, a dent outside the angles asked, and no angle with both
		circle = lambda r, turns: np.c_[r * np.cos(np.radians(turns)), r * np.sin(np.radians(turns))]
		turns = np.arange(-180.0, 180.0, 0.5)
		self.assertAlmostEqual(check.lip(circle(18.0, turns), circle(17.8, turns), range(-60, 96, 2)), 0.2, places=6)
		dent = circle(18.0, turns)
		dent[np.abs(turns - 40.0) < 2] *= 17.7 / 18.0
		self.assertAlmostEqual(check.lip(dent, circle(17.8, turns), range(-60, 96, 2)), -0.1, places=6)
		dent = circle(18.0, turns)
		dent[np.abs(turns - 150.0) < 2] *= 17.7 / 18.0
		self.assertAlmostEqual(check.lip(dent, circle(17.8, turns), range(-60, 96, 2)), 0.2, places=6)
		self.assertTrue(np.isnan(check.lip(circle(18.0, np.arange(100.0, 120.0)), circle(17.8, turns), range(-60, 96, 2))))

	def test_seated(self):
		tris = lambda lo, hi: (lambda v, f: v[f])(*box(lo, hi))
		skin = tris((0.0, 90.0, -50.0), (100.0, 100.0, 50.0))   # its top at WL 100
		stations = np.arange(10.0, 90.0, 5.0)
		# a fin 2 in above the skin stands 2 in off it; one sunk half an inch, not at all
		self.assertAlmostEqual(check.seated(tris((5.0, 102.0, 38.0), (95.0, 160.0, 42.0)), skin, stations), 2.0, places=6)
		self.assertAlmostEqual(check.seated(tris((5.0, 99.5, 38.0), (95.0, 160.0, 42.0)), skin, stations), -0.5, places=6)
		# a foot that floats over part of its length is judged there
		lifted = np.concatenate([tris((5.0, 99.5, 38.0), (50.0, 160.0, 42.0)), tris((50.0, 103.0, 38.0), (95.0, 160.0, 42.0))])
		self.assertAlmostEqual(check.seated(lifted, skin, stations), 3.0, places=6)
		# one face of the foot lifted (the deck falls away outboard) is judged on that face
		v, f = box((5.0, 99.5, 38.0), (95.0, 160.0, 42.0))
		v[(v[:, 1] < 100) & (v[:, 2] > 40)] += [0.0, 2.5, 0.0]
		self.assertAlmostEqual(check.seated(v[f], skin, stations), 2.0, places=6)
		# and so is the inboard face
		v, f = box((5.0, 99.5, 38.0), (95.0, 160.0, 42.0))
		v[(v[:, 1] < 100) & (v[:, 2] < 40)] += [0.0, 2.5, 0.0]
		self.assertAlmostEqual(check.seated(v[f], skin, stations), 2.0, places=6)
		# a flat foot floating over a deck that falls outboard is judged where the deck lies lowest under it
		top = lambda bl: 101.0 - (bl - 38.0)   # WL 101 under the inboard face, 97 under the outboard
		corners = np.array([[0.0, top(30.0), 30.0], [100.0, top(30.0), 30.0], [100.0, top(48.0), 48.0], [0.0, top(48.0), 48.0]])
		falling = corners[np.array([(0, 1, 2), (0, 2, 3)])]
		self.assertAlmostEqual(check.seated(tris((5.0, 102.0, 38.0), (95.0, 160.0, 42.0)), falling, stations), 5.0, places=3)
		# every corner within a tenth of an inch of the lowest counts: tilted 0.1 in up outboard, the foot's
		# lowest corner on the outboard side is where the cut meets its closing face, not its outboard edge
		v, f = box((5.0, 102.0, 38.0), (95.0, 160.0, 42.0))
		v[(v[:, 1] < 103) & (v[:, 2] > 40)] += [0.0, 0.1, 0.0]
		self.assertAlmostEqual(check.seated(v[f], falling, np.arange(55.0, 90.0, 5.0)), 5.1, places=3)
		# a part high above its foot (a canted fin's tip) is not its foot
		tip = tris((5.0, 150.0, 60.0), (95.0, 160.0, 64.0))
		self.assertAlmostEqual(check.seated(np.concatenate([tris((5.0, 99.5, 38.0), (95.0, 104.0, 42.0)), tip]), skin, stations), -0.5, places=6)
		# a face slanting down into the skin (a canted fin's foot) is judged at its foot, not partway up
		slant = np.array([[0.0, 99.5, 36.0], [0.0, 99.5, 36.4], [0.0, 110.0, 40.0], [0.0, 110.0, 39.6]])
		v = np.concatenate([slant, slant + [100.0, 0.0, 0.0]])
		f = np.array([(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)])
		self.assertAlmostEqual(check.seated(v[f], skin, stations), -0.5, places=6)
		# a canted fin on a root piece reaching into a deck that falls outboard: the
		# closing faces between them lie lower than the inboard foot at the
		# fin's middle, over deck lower still, and are not its foot
		def prism(outline):
			# an outline in (WL, BL) carried from FS 0 to 100, closed at both ends
			ring = np.array([[0.0, wl, bl] for wl, bl in outline])
			v = np.concatenate([ring, ring + [100.0, 0.0, 0.0]])
			n = len(ring)
			f = [(0, i, i + 1) for i in range(1, n - 1)] + [(n, n + i + 1, n + i) for i in range(1, n - 1)]
			f += [(i, (i + 1) % n, n + (i + 1) % n) for i in range(n)] + [(i, n + (i + 1) % n, n + i) for i in range(n)]
			return v[np.array(f)]
		lean = np.array([math.cos(math.radians(20)), math.sin(math.radians(20))])
		inner, outer = np.array([125.0, 35.8]), np.array([123.2, 40.8])
		deck = lambda bl: 124.8 - 0.55 * (bl - 35.54)
		fin = prism([inner, outer, outer + 30 * lean, inner + 30 * lean])
		piece = prism([inner, outer, outer - 1.4 * lean, inner - 0.75 * lean])
		sloped = prism([(deck(30.0), 30.0), (deck(48.0), 48.0), (90.0, 48.0), (90.0, 30.0)])
		self.assertLess(check.seated(np.concatenate([fin, piece]), sloped, stations), 0.0)
		# and the fin alone, its root above that deck, stands off it
		self.assertGreater(check.seated(fin, sloped, stations), 0.5)
		# a mid-plane given as a point and its normal reads as the one fitted to the part's own points
		block = tris((5.0, 102.0, 38.0), (95.0, 160.0, 42.0))
		self.assertAlmostEqual(check.seated(block, skin, stations, (np.array([50.0, 130.0, 40.0]), np.array([0.0, 0.0, 2.0]))), check.seated(block, skin, stations), places=6)
		# and a plane off the part's middle puts its whole foot on one side, where a lifted face's foot is missed
		v, f = box((5.0, 99.5, 38.0), (95.0, 160.0, 42.0))
		v[(v[:, 1] < 100) & (v[:, 2] > 40)] += [0.0, 2.5, 0.0]
		self.assertAlmostEqual(check.seated(v[f], skin, stations, (np.array([50.0, 130.0, 40.0]), np.array([0.0, 0.0, 1.0]))), 2.0, places=6)
		self.assertAlmostEqual(check.seated(v[f], skin, stations, (np.array([50.0, 130.0, 37.0]), np.array([0.0, 0.0, 1.0]))), -0.5, places=6)
		# no station cutting the part measures nothing
		self.assertTrue(np.isnan(check.seated(tris((5.0, 102.0, 38.0), (95.0, 160.0, 42.0)), skin, np.array([200.0]))))

	def test_waves(self):
		stations = np.arange(200.0, 400.0, 1.0)
		free = np.ones(len(stations), bool)
		line = lambda h: np.stack([h])
		heights = lambda found: [(f[1], f[2], round(f[3], 2)) for f in found]
		# a line narrowing steadily, or curving, or widest once, has no wave
		self.assertEqual(check.waves(line(20 - 0.05 * (stations - 200)), stations, free), [])
		self.assertEqual(check.waves(line(0.0004 * (stations - 300) ** 2), stations, free), [])
		self.assertEqual(check.waves(line(-0.0004 * (stations - 300) ** 2), stations, free), [])
		# a 0.4 in dip then hump on a narrowing line is: one dip and one hump, each about 0.4 deep or high
		bump = 0.2 * np.sin((stations - 300) * math.pi / 20) * (np.abs(stations - 300) <= 40)
		found = check.waves(line(20 - 0.005 * (stations - 200) - bump), stations, free)
		self.assertEqual(sorted(s for _, _, s, _ in found), [-1, 1])
		self.assertTrue(all(0.3 < h < 0.45 for _, _, _, h in found), heights(found))
		self.assertTrue(all(270 <= st <= 330 for _, st, _, _ in found), heights(found))
		# one within noise is not, on a level line
		self.assertEqual(check.waves(line(20 - bump / 10), stations, free), [])
		self.assertTrue(check.waves(line(20 - bump / 2), stations, free))
		# nor one whose turns lie further apart than twice the span
		long = 0.2 * np.cos((stations - 300) * math.pi / 60)   # turns at FS 240, 300 and 360
		self.assertEqual(check.waves(line(long), stations, free, span=40.0), [])
		self.assertTrue(check.waves(line(long), stations, free, span=80.0))
		# nor across the skin's edges, a line's gaps, or a step between surfaces
		wave = 20 - bump
		self.assertTrue(check.waves(line(wave), stations, free))
		self.assertEqual(check.waves(line(wave), stations, free & ~((stations > 285) & (stations < 315))), [])
		gap = wave.copy(); gap[(stations > 285) & (stations < 315)] = np.nan
		self.assertEqual(check.waves(line(gap), stations, free), [])
		step = wave + np.where(stations < 300, 0.0, 3.0)
		self.assertEqual(check.waves(line(step), stations, free), [])
		# nor on a face steeper than 0.7 across the lines (1.5 in apart), which the
		# view across it measures; on a gentler one, it is
		steep = np.stack([wave, wave + 3.0, wave + 6.0])
		gentle = np.stack([wave, wave + 0.6, wave + 1.2])
		self.assertEqual(check.waves(steep, stations, free, step=1.5), [])
		self.assertTrue(check.waves(gentle, stations, free, step=1.5))
		self.assertTrue(check.waves(steep, stations, free))

	def test_surface_distance(self):
		triangle = np.array([[[0, 0, 0], [4, 0, 0], [0, 4, 0]]], float)
		points = np.array([[1, 1, 2], [1, 1, -0.5], [2, -3, 0], [6, 0, 0], [-1, -1, 1]], float)
		got = check.surface_distance(points, triangle)
		# over the face: to the plane; past an edge: to the edge; past a corner: to the corner
		for value, want in zip(got, [2.0, 0.5, 3.0, 2.0, math.sqrt(3)]):
			self.assertAlmostEqual(value, want)
		# the nearest of several, and a degenerate triangle is no surface: a point on one measures to the skin
		two = np.concatenate([triangle, triangle + [0, 0, 1]])
		self.assertAlmostEqual(check.surface_distance(np.array([[1, 1, 2.0]]), two)[0], 1.0)
		flat = np.concatenate([triangle + [0, 0, 1], np.zeros((1, 3, 3))])
		self.assertAlmostEqual(check.surface_distance(np.zeros((1, 3)), flat)[0], 1.0)

	def test_polygons(self):
		square = np.array([[0, 0], [2, 0], [2, 2], [0, 2]], float)
		self.assertTrue(check.inside_polygon(np.array([1.0, 1.0]), square))
		self.assertFalse(check.inside_polygon(np.array([2.5, 1.0]), square))
		segments = np.stack([square, np.roll(square, -1, axis=0)], 1)
		self.assertAlmostEqual(check.segment_distance(np.array([2.5, 1.0]), segments), 0.5)
		self.assertAlmostEqual(check.segment_distance(np.array([3.0, 3.0]), segments), math.sqrt(2))
		# the same outline as segments in any order, some reversed
		jumbled = segments[[2, 0, 3, 1]].copy()
		jumbled[1] = jumbled[1][::-1]
		self.assertTrue(check.inside_segments(np.array([1.0, 1.0]), jumbled))
		self.assertFalse(check.inside_segments(np.array([2.5, 1.0]), jumbled))
		self.assertFalse(check.inside_segments(np.array([1.0, -0.5]), jumbled))

	def test_a_measurement_of_nothing_fails(self):
		self.assertTrue(check.failed(check.result("x", "y", 1.0, float("nan"), 0.5)))
		self.assertTrue(check.failed(check.result("x", "y", 1.0, float("inf"), 0.5)))
		self.assertFalse(check.failed(check.result("x", "y", 1.0, 1.2, 0.5)))

	def test_coverage(self):
		# texels whose centre two triangles both hold count 2; a texel on a
		# shared edge counts for neither, so a mesh's own seams never read as overlap
		quad = np.array([[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]], [[0.1, 0.1], [0.9, 0.9], [0.1, 0.9]]])
		count = check.coverage(quad, 10)
		self.assertEqual(int((count >= 2).sum()), 0)
		self.assertEqual(int((count == 1).sum()), 64 - 8)   # the 8 x 8 texels inside, less the diagonal's 8
		folded = np.concatenate([quad, quad[:1]])
		self.assertEqual(int((count >= 2).sum()) + int((check.coverage(folded, 10) >= 2).sum()), 28)

	def test_sample(self):
		# read between texels, the image's first row at v = 0 (glTF's v runs down)
		image = np.array([[0.0, 1.0], [0.5, 0.5]])
		got = check.sample(image, np.array([[0.25, 0.25], [0.75, 0.25], [0.25, 0.75], [0.5, 0.25]]))
		for value, want in zip(got, [0.0, 1.0, 0.5, 0.5]):
			self.assertAlmostEqual(value, want)

	def test_hits(self):
		tris = np.array([[[0, 0, 0], [4, 0, 0], [0, 4, 0]], [[0, 0, -2], [4, 0, -2], [0, 4, -2]]], float)
		k, bary = check.hits(tris, np.array([[1.0, 2.0, 5.0], [9.0, 9.0, 5.0]]), np.array([0.0, 0.0, -1.0]))
		self.assertEqual(list(k), [0, -1])   # the nearer of the two; a miss is -1
		self.assertAlmostEqual(bary[0, 0], 0.25)
		self.assertAlmostEqual(bary[0, 1], 0.5)

	def test_atlas(self):
		# the paint material's base colour image, as brightness; none on a model without one
		import io
		from PIL import Image
		with tempfile.TemporaryDirectory() as folder:
			plain = Path(folder) / "plain.glb"
			v, f = box((0, 0, 0), (1, 1, 1))
			glb(plain, [{"name": "fuselage", "mesh": (v, f)}])
			self.assertIsNone(check.atlas(plain))
			png = io.BytesIO()
			Image.fromarray(np.array([[0, 255], [128, 64]], np.uint8)).save(png, "PNG")
			png = png.getvalue() + b"\0" * (-len(png.getvalue()) % 4)
			document = {"asset": {"version": "2.0"}, "materials": [{"name": "glass"}, {"name": "paint", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
				"textures": [{"source": 0}], "images": [{"bufferView": 0, "mimeType": "image/png"}],
				"bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(png)}], "buffers": [{"byteLength": len(png)}]}
			text = json.dumps(document).encode()
			text += b" " * (-len(text) % 4)
			body = len(text).to_bytes(4, "little") + b"JSON" + text + len(png).to_bytes(4, "little") + b"BIN\0" + png
			painted = Path(folder) / "painted.glb"
			painted.write_bytes(b"glTF" + (2).to_bytes(4, "little") + (12 + len(body)).to_bytes(4, "little") + body)
			got = check.atlas(painted)
			self.assertEqual(got.shape, (2, 2))
			self.assertAlmostEqual(got[0, 1], 1.0)
			self.assertAlmostEqual(got[1, 0], 128 / 255)

	def test_mirrored(self):
		left = np.array([[400, 100, -20], [420, 110, -10]], float)
		self.assertAlmostEqual(check.mirrored(left, left * [1, 1, -1]), 0)
		# the same part on the same side is no mirror image
		self.assertAlmostEqual(check.mirrored(left, left), 30)
		self.assertAlmostEqual(check.mirrored(left, left * [1, 1, -1] + [0, 0.4, 0]), 0.4)

	def test_the_fins_pods_go_uncompared_only_while_the_facts_give_the_sides_apart(self):
		apart = any(isinstance(end, dict) for pod in check.FACTS["layout"]["pods"]["list"] for end in pod.values() if not isinstance(end, dict) or {"left", "right"} <= set(end))
		self.assertEqual("pod_left" in check.ONE_SIDED, apart)


class HookTest(unittest.TestCase):
	# the hook's castings' checks (check.py hook()) and its mechanisms' sweeps
	def _jet(self, d, nodes, joints, motion=None):
		path = Path(d) / "m.glb"
		glb(path, nodes)
		(Path(d) / "m.json").write_text(json.dumps({"joints": joints, "points": {}, "motion": motion or {}}))
		return check.Jet(path, Path(d) / "m.json")

	def test_held_is_the_largest_loop_round_the_line(self):
		# a square round the line and a smaller one beside it: the square, its area
		square = lambda x0, y0, x1, y1: np.array([[[x0, y0, 0], [x1, y0, 0]], [[x1, y0, 0], [x1, y1, 0]], [[x1, y1, 0], [x0, y1, 0]], [[x0, y1, 0], [x0, y0, 0]]], float)
		segments = np.concatenate([square(-1, -2, 1, 2), square(3, -1, 4, 1)])
		outline, area = check.held(segments, np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 1.0, 0]))
		self.assertAlmostEqual(area, 8.0)
		self.assertAlmostEqual(outline[:, 0].max(), 1.0)
		self.assertIsNone(check.held(square(3, -1, 4, 1), np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 1.0, 0])))

	def test_corners(self):
		# a hexagon cut through its sides' middles has six corners however many
		# points lie along them; a round head's twelve sides have twelve
		hexagon = [(math.cos(math.pi / 3 * k), math.sin(math.pi / 3 * k)) for k in range(6)]
		along = [p for a, b in zip(hexagon, hexagon[1:] + hexagon[:1]) for p in (a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))]
		self.assertEqual(check.corners(along[3:] + along[:3] + [along[3]]), 6)
		self.assertEqual(check.corners([(math.cos(math.pi / 6 * k), math.sin(math.pi / 6 * k)) for k in range(12)]), 12)

	def test_a_flare_changes_gently_and_a_step_does_not(self):
		# a round bar flaring over 3 in into a wider one, cast as one loft, and
		# the same two bars butted: along the line the flare's equivalent
		# radius grows by under FLARE an inch, the butted pair's jumps
		i = 0.0254

		def lofted(stations):
			rings = [[(s * i, r * math.sin(2 * math.pi * k / 24) * i, r * math.cos(2 * math.pi * k / 24) * i) for k in range(24)] for s, r in stations]
			v = np.array([p for ring in rings for p in ring])
			f = [(a * 24 + k, a * 24 + (k + 1) % 24, (a + 1) * 24 + (k + 1) % 24) for a in range(len(rings) - 1) for k in range(24)]
			f += [(a * 24 + k, (a + 1) * 24 + (k + 1) % 24, (a + 1) * 24 + k) for a in range(len(rings) - 1) for k in range(24)]
			f += [(0, k + 1, k) for k in range(1, 23)] + [((len(rings) - 1) * 24, (len(rings) - 1) * 24 + k, (len(rings) - 1) * 24 + k + 1) for k in range(1, 23)]
			return v, np.array(f)

		ease = lambda t: min(1.0, max(0.0, t)) ** 2 * (3 - 2 * min(1.0, max(0.0, t)))
		smooth = lofted([(s, 1.2 + 0.7 * ease((s - 4.0) / 3.0)) for s in np.arange(0.0, 10.01, 0.25)])
		thin, wide = lofted([(0.0, 1.2), (6.0, 1.2)]), lofted([(6.0, 1.9), (10.0, 1.9)])
		butted = (np.concatenate([thin[0], wide[0]]), np.concatenate([thin[1], wide[1] + len(thin[0])]))
		# model x is forward: the line runs aft, stations increasing
		stations = np.arange(1.0, 9.0, 0.1)
		for mesh, gentle in ((smooth, True), (butted, False)):
			with tempfile.TemporaryDirectory() as d:
				jet = self._jet(d, [{"name": "hook", "mesh": mesh}], {})
				slope = check.steepest(jet, ["hook"], np.array([456.0, 105.0, 0.0]), np.array([-1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0]), stations)
				self.assertEqual(slope < check.FLARE, gentle, slope)

	def test_area_within(self):
		# a triangle's area counts where its middle lies along the line
		tri = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[5, 0, 0], [7, 0, 0], [5, 2, 0]]], float)
		self.assertAlmostEqual(check.area_within(tri, np.zeros(3), np.array([1.0, 0, 0]), -1, 2), 0.5)
		self.assertAlmostEqual(check.area_within(tri, np.zeros(3), np.array([1.0, 0, 0]), 2, 9), 2.0)

	def test_the_swing_is_swept_down_from_stop_to_stop(self):
		# a hook swinging sideways on a pivot (drive swing) and lowered about
		# its pin (drive hook): stowed, a swing would carry its end through a
		# post beside it; held down (HELD), as only the wire swings it, its
		# sweep runs from one stop to the other (STROKES, the points file's
		# travel each way) and clears the post; the hook's own sweep starts
		# stowed
		bar = box((0.0, -0.03, -0.03), (1.0, 0.03, 0.03))
		nodes = [{"name": "pivot", "mesh": None, "children": [1]}, {"name": "arm", "mesh": bar}, {"name": "post", "mesh": box((0.75, -0.05, 0.25), (0.85, 0.05, 0.35))}]
		joints = {"pivot": {"motion": "rotate", "axis": [0, 1, 0], "drive": "swing", "keys": [[-math.pi, -math.pi], [math.pi, math.pi]]},
			"arm": {"motion": "rotate", "axis": [0, 0, 1], "drive": "hook", "keys": [[0, 0], [1, -1.0472]]}}
		with tempfile.TemporaryDirectory() as d:
			jet = self._jet(d, nodes, joints, {"swing": 20.0})
			rows = list(check.clearance(jet, "swing", 21))
			self.assertFalse([r for r in rows if r["what"].startswith("arm through post")], rows)
			held = check.HELD
			try:
				check.HELD = {}
				rows = list(check.clearance(jet, "swing", 21))
			finally:
				check.HELD = held
			clash = [r for r in rows if r["what"].startswith("arm through post")]
			self.assertEqual(len(clash), 1)
			self.assertIn("swing -0.349-", clash[0]["what"])   # toward its stop
			self.assertTrue(check.failed(clash[0]))
			rows = list(check.clearance(jet, "hook", 21))
			self.assertFalse([r for r in rows if r["what"].startswith("arm through post")])
			np.testing.assert_allclose(check.STROKES["swing"](jet, 3), [-math.radians(20), 0, math.radians(20)])
			self.assertEqual(check.STROKES["hook"](jet, 3)[0], 0.0)
		self.assertIn("hook", check.SWEPT)
		self.assertIn("swing", check.SWEPT)


class TipsTest(unittest.TestCase):
	# A wing's two marked corners photographed by a known camera, their marks
	# drawn where the corners would be raised: the fit finds the raise, as a
	# shift of the whole surface or as a turn about its root
	SPAN = (54.5, 224.5)

	def setUp(self):
		import camera as cam
		import photos as ph
		import tips
		self.cam, self.tips = cam, tips
		self.dir = tempfile.TemporaryDirectory()
		root = Path(self.dir.name)
		i = 0.0254
		at = lambda fs, wl, bl: [(456 - fs) * i, (wl - 105) * i, bl * i]
		self.corners = {"wingtip_trailing_right": at(556, 104, 224.5), "fold_trailing_right": at(560, 107, 160)}
		# an aileron hinged at FS 540 on the tip's trailing corner, the fixed wing's leading corner ahead
		hinge = np.array(at(540, 105, 0))
		self.leading = at(500, 105, 224.5)
		self.joints = {"aileron_right": {"motion": "rotate", "axis": [0, 0, 1], "drive": "aileron.right", "keys": [[0, 0], [1, 1]]}}
		glb(root / "m.glb", [{"name": "wing_right", "mesh": box(at(560, 103, 54.5), at(480, 108, 224.5))},
			{"name": "aileron_right", "translation": tuple(hinge), "mesh": box(np.array(at(560, 104, 180)) - hinge, np.array(at(540, 106, 224.5)) - hinge)}])
		landmarks = {n: {"at": p, "node": "wing_right"} for n, p in self.corners.items()}
		(root / "f.json").write_text(json.dumps({"landmarks": landmarks}))
		landmarks = {"wingtip_leading_right": {"at": self.leading, "node": "wing_right"}, "wingtip_trailing_right": {"at": self.corners["wingtip_trailing_right"], "node": "aileron_right"}}
		(root / "hinged.json").write_text(json.dumps({"landmarks": landmarks}))
		self.root = root
		self.camera = cam.looking(np.array(at(500, 250, 400)), np.array(at(540, 105, 150)), 3000.0)
		self.size = (3000, 2000)
		self.frame = {"names": ["station", "waterline", "buttline"], "unit": i, "origin": [456, 105, 0], "axes": [[-1, 0, 0], [0, 1, 0], [0, 0, 1]], "mirror": "buttline"}
		model = check.verify.Model(root / "m.glb")
		self.features = ph.Features(model, {}, root / "f.json")
		self.model = model

	def tearDown(self):
		self.dir.cleanup()

	def marks(self, raise_, turned):
		# where the corners stand raised `raise_` inches at the tip, in the photo
		marks = {}
		for name, p in self.corners.items():
			share = (abs(p[2]) / 0.0254 - self.SPAN[0]) / (self.SPAN[1] - self.SPAN[0]) if turned else 1.0
			point = np.array(p) + np.array([0, 0.0254, 0]) * raise_ * share
			marks[name] = list(self.cam.project(self.camera, point[None], np.array(self.size, float) / 2)[0][0])
		return marks

	def fit(self, raise_, turned, rotate, **more):
		# the fit over one photo, or more photos given as {id: raise}
		raises = {"p": raise_, **more.pop("photos", {})}
		catalogue = {"frame": self.frame, "photos": {k: {"marks": self.marks(r, turned)} for k, r in raises.items()}}
		cameras = [{"photo": k, "size": list(self.size), "camera": list(self.camera)} for k in raises]
		tips = self.tips.Tips(catalogue, cameras, self.model, {}, self.features)
		kind = {"marks": list(self.corners), "span": self.SPAN}
		return tips.fit(kind, neutral=True, rotate=rotate, **more)

	def test_a_photo_left_out(self):
		both = self.fit(5.0, False, False, photos={"q": 1.0})[0]
		self.assertGreater(both, 1.5)
		self.assertLess(both, 4.5)
		self.assertAlmostEqual(self.fit(5.0, False, False, photos={"q": 1.0}, leave="q")[0], 5.0, places=3)

	def test_a_raised_surface(self):
		offset, _, misses = self.fit(5.0, False, False)
		self.assertAlmostEqual(offset, 5.0, places=3)
		self.assertLess(max(m[3] for m in misses), 0.01)

	def test_a_turned_surface(self):
		offset, _, misses = self.fit(5.0, True, True)
		self.assertAlmostEqual(offset, 5.0, places=3)
		self.assertLess(max(m[3] for m in misses), 0.01)
		# fitted as a shift, a turn leaves the fold and the tip apart
		offset, _, misses = self.fit(5.0, True, False)
		self.assertGreater(max(m[3] for m in misses), 0.3)

	def test_a_deflection_is_fitted_beside_the_raise(self):
		import photos as ph
		features = ph.Features(self.model, self.joints, self.root / "hinged.json")
		marks = {}
		for name in ("wingtip_leading_right", "wingtip_trailing_right"):
			point = features.landmark(name, {"aileron.right": 0.2}) + np.array([0, 0.0254, 0]) * 3.0
			marks[name] = list(self.cam.project(self.camera, point[None], np.array(self.size, float) / 2)[0][0])
		catalogue = {"frame": self.frame, "photos": {"p": {"marks": marks}}}
		tips = self.tips.Tips(catalogue, [{"photo": "p", "size": list(self.size), "camera": list(self.camera)}], self.model, self.joints, features)
		kind = {"marks": ["wingtip_leading_right", "wingtip_trailing_right"], "span": self.SPAN}
		offset, deflections, _ = tips.fit(kind)
		self.assertAlmostEqual(offset, 3.0, places=2)
		self.assertAlmostEqual(deflections[("p", "aileron.right")], 0.2, places=3)
		# held neutral, the deflection has nowhere to go but the raise
		offset, deflections, misses = tips.fit(kind, neutral=True)
		self.assertEqual(deflections, {})
		self.assertGreater(max(m[3] for m in misses), 0.3)

	def test_the_spans_come_from_the_facts(self):
		k = self.tips.kinds()
		self.assertEqual(k["wing"]["span"][0], check.FACTS["layout"]["wing"]["buttline"])
		self.assertAlmostEqual(k["stabilator"]["span"][1] - k["stabilator"]["span"][0], check.value(check.FACTS["stabilator"]["exposed"]) * 6)


def solid(low, high):
	# a closed box's triangles (N, 3, 3)
	vertices, faces = box(low, high)
	return vertices[faces]


class OpenTest(unittest.TestCase):
	# Whether anything outside sees a face (open_to()): inside a shut box, and
	# in the same box with its lid off
	def test_a_face_shut_in_is_seen_by_no_one(self):
		walls = solid((-5, -5, -5), (5, 5, 5))
		lid = (walls[..., 1] > 4.9).all(1)
		self.assertEqual(int(lid.sum()), 2)
		floor, up = np.array([[0.0, -4.0, 0.0]]), np.array([[0.0, 1.0, 0.0]])
		self.assertFalse(check.open_to(walls, floor, up)[0])
		self.assertTrue(check.open_to(walls[~lid], floor, up)[0])
		# the same point facing down sees only the floor under it, lid or none
		self.assertFalse(check.open_to(walls[~lid], floor, -up)[0])
		self.assertTrue(check.open_to(walls, np.array([[0.0, 5.0, 0.0]]), up)[0])   # and on its outside, everything

	def test_no_faces_no_answer(self):
		self.assertEqual(len(check.open_to(solid((-5, -5, -5), (5, 5, 5)), np.zeros((0, 3)), np.zeros((0, 3)))), 0)

	def test_a_wall_far_off_hides_a_face_as_one_beside_it_does(self):
		# past the three inches the first cast looks within
		walls = solid((-50, -50, -50), (50, 50, 50))
		self.assertFalse(check.open_to(walls, np.zeros((1, 3)), np.array([[0.0, 1.0, 0.0]]))[0])


class PanelsTest(unittest.TestCase):
	def test_a_strip_s_panels_and_the_gaps_between_them(self):
		bars = [solid((x, 0, 0), (x + 8, 1.7, 0.1)) for x in (0, 8.65, 17.3)]
		along = np.array([1.0, 0.0, 0.0])
		count, gaps = check.panels_along(np.concatenate(bars), along)
		self.assertEqual(count, 3)
		np.testing.assert_allclose(gaps, [0.65, 0.65])
		self.assertEqual(check.panels_along(bars[1], along), (1, []))
		# a short triangle within a long one ends no panel
		nested = np.array([[[a, 0, 0], [b, 0, 0], [a, 1, 0]] for a, b in ((0, 8), (1, 2), (5, 6))], float)
		self.assertEqual(check.panels_along(nested, along), (1, []))
		self.assertEqual(check.panels_along(np.concatenate(bars), np.array([0.0, 1.0, 0.0])), (1, []))


class MuzzleTest(unittest.TestCase):
	# The gun's muzzle fairing (gun_fairing()) laid out from its facts on a level
	# skin, a quarter inch at a time, and each fault it is there to find
	SKIN = 120.0

	@staticmethod
	def field(height, stations, across, reach=lambda f: 1.0):
		# a surface of heights over [FS, BL], its triangles: at each station
		# across its reach there
		f, b = np.meshgrid(stations, across, indexing="ij")
		b = b * reach(f)
		p = np.stack([f, height(f, b), b], -1)
		q = [p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]]
		return np.stack([np.stack([q[0], q[1], q[2]], -2), np.stack([q[0], q[2], q[3]], -2)], 2).reshape(-1, 3, 3)

	def rows(self, rise=None, port=True, vent=1.0, shift=0.0):
		g = check.FACTS["layout"]["gun"]
		half = np.array(g["outline"], float)
		rise = g["rise"] if rise is None else rise
		front, back, wide = half[0, 0], half[-1, 0], half[-1, 1]

		def plate(f, b):
			f = f - shift
			reach = np.interp(f, half[:, 0], half[:, 1])
			top = self.SKIN + rise * (f - front) / (back - front) * np.clip(1 - (b / np.maximum(reach, 1e-6)) ** 2, 0, 1)
			for ring, depth, ramp in ((np.array(g["port"]["outline"]), g["port"]["depth"][1] if port else 0.0, False), (np.array(g["vent"]["outline"]), g["vent"]["depth"] * vent * 0.866, True), (np.array(g["vent"]["outline"]) * [1, -1], g["vent"]["depth"] * vent * 0.866, True)):
				within = np.zeros(f.shape, bool)
				for (x0, y0), (x1, y1) in zip(ring, np.roll(ring, -1, 0)):
					cross = (y0 > b) != (y1 > b)
					with np.errstate(divide="ignore", invalid="ignore"):
						within ^= cross & (f < x0 + (b - y0) * (x1 - x0) / (y1 - y0))
				top = top - within * depth * (np.clip((ring[:, 0].max() - f) / 2, 0, 1) if ramp else 1)
			return top
		level = lambda f, b: np.full(f.shape, self.SKIN)
		cover = lambda f, b: self.SKIN + rise * np.clip((g["cover"] - f) / (g["cover"] - back), 0, 1)
		parts = {"gun_fairing": self.field(plate, np.union1d(np.linspace(front, back, 41), half[:, 0]) + shift, np.linspace(-1, 1, 57), lambda f: np.interp(f - shift, half[:, 0], half[:, 1])),
			"gun_cover": self.field(cover, np.linspace(back, g["cover"], 9), np.linspace(-wide, wide, 17)),
			"fuselage": np.concatenate([self.field(level, np.linspace(a, b, 9), np.linspace(-15, 15, 5)) for a, b in ((100, front), (g["cover"], 150))])}
		jet = mock.Mock(points=lambda names: np.concatenate([parts[n] for n in names]).reshape(-1, 3))
		return {r["what"]: r for r in check.gun_fairing(jet)}

	def wrong(self, **fault):
		return sorted(what for what, r in self.rows(**fault).items() if check.failed(r))

	def test_the_fairing_as_its_facts_have_it_passes(self):
		self.assertEqual(self.wrong(), [])
		self.assertGreater(len(self.rows()), 18)

	def test_each_fault_is_found(self):
		self.assertEqual(self.wrong(port=False), ["muzzle fairing's port"])
		self.assertTrue(any("rise off the skin" in w for w in self.wrong(rise=0.0)))
		shallow = self.wrong(vent=0.4)
		self.assertEqual([w for w in shallow if "vent" not in w], [])
		self.assertEqual(len([w for w in shallow if "vent, its depth" in w]), 2)
		moved = self.wrong(shift=0.8)
		self.assertIn("muzzle fairing's front", moved)
		self.assertIn("muzzle fairing's port, its front", moved)


class HumpTest(unittest.TestCase):
	# A fairing 2.8 in high and 4.9 wide on a round skin's shoulder, the skin
	# under it cut away, read back (hump())
	RADIUS = 30.0

	def read(self, proud=2.8, width=4.9, crest=346.0):
		spec = dict(check.FACTS["layout"]["antennas"]["shoulder"])
		turn = math.asin(14.2 / self.RADIUS)
		round_ = lambda off, across: (100 + (self.RADIUS + off) * math.cos(turn + across / self.RADIUS), (self.RADIUS + off) * math.sin(turn + across / self.RADIUS))

		def sheet(off, stations, across):
			p = np.array([[(s, *round_(off(s, a), a)) for a in across] for s in stations])
			q = [p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]]
			return np.concatenate([np.stack([q[0], q[1], q[2]], 2), np.stack([q[0], q[2], q[3]], 2)]).reshape(-1, 3, 3)
		flat, stations = lambda s, a: 0.0, np.arange(336, 361, 1.0)
		skin = np.concatenate([sheet(flat, stations, np.linspace(-14, -2.4, 12)), sheet(flat, stations, np.linspace(2.4, 12, 12))])
		raised = lambda s, a: proud * max(0.0, 1 - abs(s - crest) / 9) * (1 - abs(a) / (width / 2))
		return check.hump(skin, sheet(raised, np.arange(340, 355.5, 0.5), np.linspace(-width / 2, width / 2, 9)), 1, spec)

	def test_a_fairing_s_crest_height_and_width_square_to_a_leaning_skin(self):
		station, height, width = self.read()
		self.assertAlmostEqual(station, 346.0, delta=0.5)
		self.assertAlmostEqual(height, 2.8, delta=0.15)
		self.assertAlmostEqual(width, 4.9, delta=0.15)
		self.assertAlmostEqual(self.read(proud=1.5)[1], 1.5, delta=0.15)
		self.assertAlmostEqual(self.read(width=3.5)[2], 3.5, delta=0.15)
		self.assertAlmostEqual(self.read(crest=350.0)[0], 350.0, delta=0.5)


class OwnedTest(unittest.TestCase):
	# The parts with colours of their own read off the atlas (own_colours()): one
	# face a part, each on a patch of its own
	def rows(self, paint):
		parts = check.FACTS["layout"]["paint"]["parts"]
		names = [n for spec in parts.values() if isinstance(spec, dict) for n in spec["names"]]
		sheet = np.zeros((64, 64 * len(names), 3), np.float32)
		wide = 1 / len(names)
		tris, uvs = {}, {}
		for i, name in enumerate(names):
			key = next(k for k, spec in parts.items() if isinstance(spec, dict) and name in spec["names"])
			sheet[:, 64 * i:64 * (i + 1)] = np.array(paint(key, name), np.float32) / 255
			# eight strips side by side, each two faces, over the middle of its patch,
			# an inch each on a part whose end is stained, most of them there
			start, step = (parts[key]["stain"]["from"] - 2, 1) if "stain" in parts[key] else (126, 1 / 8)
			corner = lambda a, b: ([start + a * step, 121, b], [(i + 0.1 + 0.1 * a) * wide, 0.1 + 0.8 * b])
			faces = [[corner(a, 0), corner(a + 1, 0), corner(a, 1)] for a in range(8)] + [[corner(a + 1, 0), corner(a + 1, 1), corner(a, 1)] for a in range(8)]
			tris[name], uvs[name] = [[c[0] for c in f] for f in faces], [[c[1] for c in f] for f in faces]
			if key == "gun":
				# and a face on a vent's ramp, black where its soot starts
				sheet[60:, 64 * i:64 * (i + 1)] = np.array(paint("soot", name), np.float32) / 255
				dark = check.FACTS["layout"]["gun"]["vent"]["dark"]
				tris[name].append([[dark, 121, 5.5], [dark + 0.6, 121, 5.5], [dark, 121, 6.5]])
				uvs[name].append([[(i + 0.2) * wide, 0.96], [(i + 0.8) * wide, 0.96], [(i + 0.2) * wide, 0.98]])
		jet = mock.Mock(path="jet.glb", textured=lambda materials, names: (np.array(tris[names[0]], float), np.array(uvs[names[0]], float)))
		with mock.patch.object(check, "atlas", lambda path, colour=False: sheet):
			return [r for r in check.own_colours(jet)]

	def stained(self, stain, clean):
		# a patch of the cream fairings, `stain` at its forward end fading into `clean`
		spec = check.FACTS["layout"]["paint"]["parts"]["cream"]["stain"]
		station = spec["from"] - 2 + ((np.arange(64) + 0.5) / 64 - 0.1) * 10
		fade = np.clip((spec["to"] - station) / (spec["to"] - spec["from"]), 0, 1)[None, :, None]
		return np.tile(np.array(clean, float) * (1 - fade) + np.array(stain, float) * fade, (64, 1, 1))

	def test_a_stained_end_and_the_paint_past_it_are_each_read_by_themselves(self):
		parts = check.FACTS["layout"]["paint"]["parts"]
		stain, clean = np.array(parts["cream"]["stain"]["colour"], float), np.array(parts["cream"]["colour"], float)
		for front, back, wrong in ((stain, clean, []), (stain - 20, clean, ["stain at its start, its lightness"]), (clean, clean, ["stain at its start, its lightness"]),
			(stain, clean - 20, ["paint, its lightness"]), (stain * 0.95, clean * 0.95, [])):
			rows = self.rows(lambda key, name: self.stained(front, back) if key == "cream" else parts["gun" if key == "soot" else key]["colour"])
			self.assertEqual([r["what"].split("'s ")[1] for r in rows if r["what"].startswith("fairing_upper_left") and check.failed(r)], wrong, (front, back))

	def test_each_part_in_its_own_colour_passes_and_in_the_jet_s_grey_does_not(self):
		facts = check.FACTS["layout"]["paint"]
		cream = facts["parts"]["cream"]
		right = lambda key, name: facts["gear"]["rubber"] if key == "soot" else self.stained(cream["stain"]["colour"], cream["colour"]) if key == "cream" else facts["parts"][key]["colour"]
		rows = self.rows(right)
		self.assertEqual([r["what"] for r in rows if check.failed(r) and "worn through" not in r["what"]], [])   # a whole coat shows no patches
		self.assertEqual(len([r for r in rows if check.failed(r)]), 2)
		grey = [r["what"] for r in self.rows(lambda key, name: facts["upper"]) if check.failed(r)]
		for name in ("gun_fairing", "antenna_shoulder_left", "antenna_shoulder_right"):
			self.assertIn(f"{name}'s paint, red over blue, the middle one", grey)
		self.assertIn("gun_fairing's soot at its start against its clean metal", grey)
		self.assertTrue(any("antenna_seal_left" in w for w in grey))

	def test_the_share_worn_through_is_read_under_the_jet_s_weathering(self):
		facts = check.FACTS["layout"]["paint"]["parts"]
		worn = facts["shoulder"]["worn"]
		for dim in (1.0, 0.8):
			for share, passes in ((worn["share"], True), (worn["share"] - 0.15, False), (worn["share"] + 0.15, False)):
				def paint(key, name):
					# the paler coat across a share of the patch its faces cover
					sheet = np.tile(np.array(facts[key]["colour"] if key != "soot" else [40, 40, 40], float) * dim, (64, 64, 1))
					if key == "shoulder":
						sheet[:, :round(64 * (0.1 + 0.8 * share))] = np.array(worn["colour"], float) * dim
					return sheet if key != "soot" else sheet[:4]
				rows = {r["what"]: r for r in self.rows(paint) if "worn through" in r["what"]}
				self.assertEqual(len(rows), 2)
				for r in rows.values():
					self.assertEqual(not check.failed(r), passes, (dim, share, r["measured"]))



class DetailedTest(unittest.TestCase):
	# The photos' detail in the paint against the sheet it came from
	# (detailed_paint()): two upright sides 20 in out and two fins' inner
	# faces 10 in out, marks at random on them
	def rows(self, painted, inner=None):
		rng = np.random.default_rng(6)
		marks = np.where(rng.random((400, 800)) < 0.04, -0.5, 0.0)   # quarter inches
		tone = lambda at: marks[(at[:, 1] * 4).astype(int) % 400, (at[:, 0] * 4).astype(int) % 800]
		def side(out):
			a, b, c, d = [100, 90, out], [148, 90, out], [148, 126, out], [100, 126, out]
			return [[a, b, c], [a, c, d]]
		skin = {None: side(20) + side(-20), "fin_right": side(10), "fin_left": side(-10)}
		def textured(names=None):
			# (the fins' places in the atlas lie a thousand on)
			tris = np.array(skin[names and names[0]], float)
			return tris, tris[..., :2] + (1000 if names else 0)
		facts = copy.deepcopy(check.FACTS)
		grain = facts["layout"]["paint"]["grain"]
		grain["box"] = grain["inner"]["box"] = [[100, 148], [90, 126]]
		grain["inner"]["parts"] = ["fin_right"]
		def paint(image, uv):
			fin = uv[0, 0] > 900
			uv = uv - 1000 * fin
			return 0.6 * (1 + 0.002 * (uv[:, 0] - 100)) * np.exp((inner if fin and inner else painted)(tone, uv) + noise(uv))
		noise = lambda at: rng.normal(0, 0.02, len(at))
		# the atlas's places are the stations and heights themselves
		with mock.patch.object(check, "FACTS", facts), mock.patch.object(check, "photographed", lambda at, normal: (np.exp(tone(at)), np.ones(len(at)))), \
				mock.patch.object(check, "sample", paint):
			return list(check.detailed_paint(mock.Mock(textured=textured), None))

	def test_the_detail_laid_passes(self):
		rows = self.rows(lambda tone, at: tone(at))
		self.assertEqual(len(rows), 12)
		self.assertEqual([r["what"] for r in rows if check.failed(r)], [])

	def test_the_detail_left_off_the_fins_inner_faces_fails_there_alone(self):
		wrong = [r["what"] for r in self.rows(lambda tone, at: tone(at), lambda tone, at: 0 * at[:, 0]) if check.failed(r)]
		self.assertEqual(len(wrong), 4)
		self.assertTrue(all("fin's inner face" in what for what in wrong), wrong)

	def test_the_detail_left_out_or_moved_or_faint_does_not(self):
		for what, painted, wrong in (("left out", lambda tone, at: 0 * at[:, 0], 8), ("moved an inch", lambda tone, at: tone(at + [1.0, 0]), 8),
				("two inches up", lambda tone, at: tone(at + [0, 2.0]), 12), ("a third as strong", lambda tone, at: tone(at) / 3, 4)):
			with self.subTest(what):
				self.assertEqual(len([r for r in self.rows(painted) if check.failed(r)]), wrong)


class TracedCornersTest(unittest.TestCase):
	# Where a traced marking and its words reach on the skin
	def test_a_words_letters_stand_on_its_feet_whichever_way_it_reads(self):
		place = {"face": "right", "outlines": [[[[10, 5], [12, 5], [11, 6]]]], "words": []}
		np.testing.assert_allclose(check.traced_corners(place), [[10, 5], [12, 5], [11, 6]])
		# forward along the right side and aft along the left its letters stand
		# up; down the right side their tops lie forward, up the left side forward too
		for face, start, end, tops in (("right", [24, 5], [20, 5], [[24, 6], [20, 6]]), ("left", [20, 5], [24, 5], [[20, 6], [24, 6]]),
				("right", [20, 9], [20, 5], [[19, 9], [19, 5]]), ("left", [20, 5], [20, 9], [[19, 5], [19, 9]])):
			with self.subTest(face=face, start=start, end=end):
				corners = check.traced_corners({"face": face, "outlines": [], "words": [{"from": start, "to": end, "height": 1.0}]})
				np.testing.assert_allclose(corners, [start, end, *tops])


class FootingsTest(unittest.TestCase):
	# How far a part's foot stands over a floor (check.footings()): a floor
	# rising 0.5 in to each inch outboard from WL 117 at BL 8, under it another
	# at WL 100, and a box's corners at BL 8 and 9
	FLOOR = np.array([[[140, 116, 6], [160, 116, 6], [140, 121, 16]], [[160, 116, 6], [160, 121, 16], [140, 121, 16]], [[100, 100, -50], [200, 100, -50], [150, 100, 100]]], float)

	def test_each_corner_is_read_off_the_floor_straight_under_it(self):
		points = [[147, 117.05, 8], [147, 119, 8], [147, 117.4, 9], [147, 119, 9]]
		np.testing.assert_allclose(check.footings(points, [(147, 8), (147, 9)], 119, self.FLOOR), (0.05, -0.1), atol=1e-9)

	def test_a_place_with_no_corner_or_no_floor_measures_nothing(self):
		self.assertTrue(np.isnan(check.footings([[147, 118, 8], [300, 118, 8]], [(147, 9), (300, 8)], 119, self.FLOOR)).all())


class FootedTest(unittest.TestCase):
	# The foot of the plate on a fin's root (check.footed()): a fin leaning
	# out, 0.4 in of buttline to each inch of height from BL 40 at WL 120, and
	# a plate from WL 126 down to WL 119.5
	FIN = np.array([[600, 119.6, 39.84], [600, 130, 44], [600, 119.6, 37], [600, 130, 41]], float)

	def foot(self, off, buttline):
		plate = np.array([[600, 126, 42.5], [600, 120, 40 + off], [600, 120, 40 + off], [600, 119.5, 40 + off]], float)
		return check.footed(plate, self.FIN, buttline, 0.1)

	def test_it_belongs_on_the_photos_line_where_that_stands_clear_of_the_fin(self):
		np.testing.assert_allclose(self.foot(1.2, 41.0), (41.0, 41.2))

	def test_it_belongs_just_off_the_fins_face_where_the_line_runs_inside_it(self):
		np.testing.assert_allclose(self.foot(0.15, 39.0), (40.1, 40.15))

	def test_a_plate_whose_foot_runs_inside_the_fin_reads_the_fins(self):
		np.testing.assert_allclose(self.foot(-0.5, 39.0), (40.1, 39.84))

	def test_a_height_the_section_does_not_reach_has_no_outermost(self):
		self.assertEqual(check.outermost(self.FIN, 140.0), -math.inf)


class StoodTest(unittest.TestCase):
	# Points on a fin leaning out, read back as heights of its middle plane and
	# how far they stand off either face
	def test_a_point_off_either_face_is_read_in_the_fins_own_frame(self):
		cant = math.radians(20)
		for side in (1, -1):
			up, out = np.array([math.cos(cant), side * math.sin(cant)]), np.array([-math.sin(cant), side * math.cos(cant)])
			foot = np.array([100.0, side * 30.0])
			place = lambda h, off: np.r_[600.0, foot + up * h + out * off]
			ring = [place(h, off) for h, off in ((0, 1.0), (50, 0.0), (50, -1.0), (0, -1.4))]   # thinning going up, each face its own way
			fin = np.array([[a, b] for a, b in zip(ring, np.roll(ring, -1, 0))])
			read = check.stood(fin, cant, side)
			for h, off in ((20.0, 2.0), (20.0, -1.5), (30.0, 0.6)):
				outboard, inboard = 1.0 - 0.02 * h, -1.4 + 0.008 * h
				with self.subTest(side=side, h=h, off=off):
					level = 100.0 + h * math.cos(cant) - (outboard + inboard) / 2 * math.sin(cant)   # its middle plane's there
					got = read(place(h, off), level)
					np.testing.assert_allclose(got, [level, off - outboard, inboard - off], atol=0.01)
			self.assertTrue(np.isnan(read(place(20, 1.0), 400.0)).all(), "over the fin's tip")


class FineMarkingTest(unittest.TestCase):
	# A marking of lines too fine to hold a point clear of both their edges
	# (markings_drawn(), a vent's bars): 0.2 in bars on an upright skin 20 in
	# out, in an atlas of 0.117 in texels
	BARS = [[125 + 0.45 * k, 105, 125.2 + 0.45 * k, 108] for k in range(-4, 5)]

	def rows(self, shade, skin=(100, 148, 126), drawn=None):
		from PIL import Image, ImageDraw
		size, fine = (410, 308), 8
		sheet = Image.new("L", (size[0] * fine, size[1] * fine), 0)
		for a, b, c, d in self.BARS:
			ImageDraw.Draw(sheet).rectangle([(a - 100) / 48 * size[0] * fine, (126 - d) / 36 * size[1] * fine, (c - 100) / 48 * size[0] * fine - 1, (126 - b) / 36 * size[1] * fine - 1], fill=255)
		image = 0.6 * (1 - (1 - shade) * np.asarray(sheet, float).reshape(size[1], fine, size[0], fine).mean((1, 3)) / 255)
		front, aft, top = skin
		corner = [[front, 90, 20], [aft, 90, 20], [aft, top, 20], [front, top, 20]]
		tris = np.array([[corner[0], corner[1], corner[2]], [corner[0], corner[2], corner[3]]], float)
		facts = copy.deepcopy(check.FACTS)
		outlines = drawn or [[[[a, b], [c, b], [c, d], [a, d]]] for a, b, c, d in self.BARS]
		facts["layout"]["markings"] = {"bars": {"kind": "traced", "ink": [0.78] * 3, "depth": 1.0, "places": [{"face": "right", "at": [125.1, 106.5], "outlines": outlines}]}}
		with mock.patch.object(check, "FACTS", facts):
			return list(check.markings_drawn(mock.Mock(textured=lambda: (tris, np.stack([(tris[..., 0] - 100) / 48, (126 - tris[..., 1]) / 36], -1))), image))

	def test_bars_as_drawn_pass(self):
		rows = self.rows(0.78)
		self.assertEqual([r["what"] for r in rows if check.failed(r)], [])
		self.assertEqual(len([r for r in rows if "fine lines" in r["what"]]), 2)

	def test_on_a_blade_no_wider_than_they_are(self):
		# the skin ends round the ink, most of the margin off it
		rows = self.rows(0.78, (123, 127.3, 108.3))
		self.assertEqual([r["what"] for r in rows if check.failed(r)], [])

	def test_bars_out_of_their_places_do_not(self):
		outlines = [[[[a, b], [c, b], [c, d], [a, d]]] for a, b, c, d in self.BARS]
		bars = self.BARS
		for along in (0.1, 0.225):
			with self.subTest(along):
				self.BARS = [[a + along, b, c + along, d] for a, b, c, d in bars]
				self.assertIn(" the paint among its fine lines", [r["what"].split(":")[1].split(" against")[0] for r in self.rows(0.78, drawn=outlines) if check.failed(r)])

	def test_ink_off_the_skin_is_not_measured(self):
		with self.assertRaises(ValueError):
			self.rows(0.78, (124.8, 125.4, 126))

	def test_bars_too_faint_or_too_dark_do_not(self):
		for shade in (0.95, 0.6):
			with self.subTest(shade):
				self.assertEqual([r["what"].split(",")[0] for r in self.rows(shade) if check.failed(r)], ["bars on the right: its fine lines' ink against the paint round them"])


class BladeMarkingTest(unittest.TestCase):
	# The small marks of a thin blade's two sides (markings_drawn()): the same
	# fine lettering at one place on each, 0.4 in apart through the blade, and
	# a drain's port half an inch over, 0.117 in to a texel, the faces wound as
	# the jet's are in the source's axes, a mirror
	SIZE = (410, 308)   # a side's half of the atlas
	LINES = [[121 + 0.3 * k, 104, 121.1 + 0.3 * k, 104.8] for k in range(8)]
	PORT = [[126.72, 104.0], [126.8, 104.14], [127.0, 104.19], [127.2, 104.12], [127.28, 103.96], [127.2, 103.84], [127.0, 103.8], [126.8, 103.86]]

	def rows(self, lines=0.53, port=0.19, moved=0.0, keys=("blade_paint", "port")):
		from PIL import Image, ImageDraw
		(width, height), fine = self.SIZE, 8
		at = lambda a, b: ((a - 100) / 48 * width * fine, (126 - b) / 36 * height * fine)
		side = np.ones((height, width))
		for shade, outlines in ((lines, [[[a, b], [c, b], [c, d], [a, d]] for a, b, c, d in self.LINES]), (port, [[[a + moved, b] for a, b in self.PORT]])):
			sheet = Image.new("L", (width * fine, height * fine), 0)
			for outline in outlines:
				ImageDraw.Draw(sheet).polygon([at(*p) for p in outline], fill=255)
			side *= 1 - (1 - shade) * np.asarray(sheet, float).reshape(height, fine, width, fine).mean((1, 3)) / 255
		corner = np.array([[100, 90, 0.2], [148, 90, 0.2], [148, 126, 0.2], [100, 126, 0.2]])
		right = np.array([corner[[2, 1, 0]], corner[[3, 2, 0]]])
		tris = np.concatenate([right, right[:, ::-1] * [1, 1, -1]])
		uvs = np.stack([(tris[..., 0] - 100) / 96, (126 - tris[..., 1]) / 36], -1)
		uvs[2:, :, 0] += 0.5
		facts = copy.deepcopy(check.FACTS)
		facts["layout"]["markings"] = {key: {"kind": "traced", "ink": [ink] * 3, "depth": 0.5, "places": [{"face": face, "at": place, "outlines": outlines} for face in ("right", "left")]} for key, ink, place, outlines in (
			("blade_paint", 0.53, [122.1, 104.4], [[[[a, b], [c, b], [c, d], [a, d]]] for a, b, c, d in self.LINES]), ("port", 0.19, [127.0, 104.0], [[self.PORT]])) if key in keys}
		with mock.patch.object(check, "FACTS", facts):
			return list(check.markings_drawn(mock.Mock(textured=lambda: (tris, uvs)), 0.6 * np.concatenate([side, side], 1)))

	def wrong(self, **drawn):
		return sorted({(r["what"].split(" on ")[0], "ink" if "fitted" in r["what"] else "place") for r in self.rows(**drawn) if check.failed(r)})

	def test_each_side_reads_its_own(self):
		for keys in (["blade_paint"], ["port"], ["blade_paint", "port"]):
			with self.subTest(keys):
				rows = self.rows(**{"lines": 1.0} if keys == ["port"] else {"port": 1.0} if keys == ["blade_paint"] else {}, keys=keys)
				self.assertEqual([(r["what"], round(r["measured"], 2)) for r in rows if check.failed(r)], [])
				self.assertEqual(sorted(r["what"].split(":")[0] for r in rows), sorted(2 * [f"{key} on the {side}" for key in keys for side in ("right", "left")]))
				for r in rows:
					if "fitted" in r["what"]:
						self.assertAlmostEqual(r["measured"], r["expected"], delta=0.1)

	def test_one_of_another_darkness_is_found(self):
		self.assertEqual(self.wrong(lines=0.75), [("blade_paint", "ink")])
		self.assertEqual(self.wrong(port=0.5), [("port", "ink")])

	def test_a_spot_out_of_its_place_is_found(self):
		self.assertEqual(self.wrong(moved=0.4), [("port", "ink"), ("port", "place")])


class StackedMarkingTest(unittest.TestCase):
	# Markings laid over one another at one place (markings_drawn()): scuffs
	# and dark slots over a mesh, and wear of the paint's own brightness but
	# another hue, on an upright skin 20 in out shaded darker aft, 0.117 in to
	# a texel
	INKS = {"mesh": ([0.63] * 3, [118, 100, 130, 110]), "scuffs": ([0.6, 0.8, 1.0], [117, 103, 133, 108]), "slots": ([0.3] * 3, [121, 108, 128, 109]), "worn": ([1.05, 0.99, 0.81], [116, 104, 126, 113])}
	SIZE = (410, 308)

	def rows(self, change=lambda inks: None):
		drawn = copy.deepcopy(self.INKS)
		change(drawn)
		station, waterline = 100 + (np.arange(self.SIZE[0]) + 0.5) / self.SIZE[0] * 48, 126 - (np.arange(self.SIZE[1]) + 0.5) / self.SIZE[1] * 36
		colour = np.repeat((0.7 - 0.2 * (station - 100) / 48)[None, :, None], self.SIZE[1], 0) * [0.9, 1.0, 1.1]
		for ink, (a, b, c, d) in drawn.values():
			colour[((waterline > b) & (waterline < d))[:, None] & ((station > a) & (station < c))[None]] *= ink
		corner = [[100, 90, 20], [148, 90, 20], [148, 126, 20], [100, 126, 20]]
		tris = np.array([[corner[0], corner[1], corner[2]], [corner[0], corner[2], corner[3]]], float)
		facts = copy.deepcopy(check.FACTS)
		facts["layout"]["markings"] = {key: {"kind": "traced", "ink": ink, "places": [{"face": "right", "at": [(a + c) / 2, (b + d) / 2], "outlines": [[[[a, b], [c, b], [c, d], [a, d]]]]}]} for key, (ink, (a, b, c, d)) in self.INKS.items()}
		with mock.patch.object(check, "FACTS", facts):
			return list(check.markings_drawn(mock.Mock(textured=lambda: (tris, np.stack([(tris[..., 0] - 100) / 48, (126 - tris[..., 1]) / 36], -1))), colour @ [0.299, 0.587, 0.114], lambda: colour))

	def wrong(self, change):
		return {r["what"].split(" on ")[0] for r in self.rows(change) if check.failed(r)}

	def test_each_reads_its_own_ink_whatever_lies_over_or_under_it(self):
		rows = self.rows()
		self.assertEqual([(r["what"], r["measured"]) for r in rows if check.failed(r)], [])
		self.assertEqual({r["what"].split(" on ")[0] for r in rows}, set(self.INKS))
		for r in rows:
			if "its ink against" in r["what"]:
				self.assertAlmostEqual(r["measured"], r["expected"], delta=0.03)

	def test_one_not_drawn_or_too_dark_is_found(self):
		for key in self.INKS:
			with self.subTest(key):
				self.assertIn(key, self.wrong(lambda inks: inks.pop(key)))
		self.assertIn("scuffs", self.wrong(lambda inks: inks.update(scuffs=([0.6] * 3, inks["scuffs"][1]))))

	def test_wear_of_no_other_hue_is_found(self):
		self.assertEqual(self.wrong(lambda inks: inks.update(worn=([0.987] * 3, inks["worn"][1]))), {"worn"})


class ChippedBandTest(unittest.TestCase):
	# Marks painted colours of their own (markings_drawn()): a star on the
	# fins' band, chipped through its foot, and a dark hole in the paint clear
	# of the band, on an upright skin 60 in out, 0.117 in to a texel
	SIZE = (410, 308)
	BAND = [22, 72, 146]
	MARKS = {"star": ([205, 213, 220], [118, 199, 123, 203]), "chips": ([150, 157, 164], [116, 198.6, 121, 200]), "hole": ([22, 22, 24], [130, 190, 133, 192])}

	def rows(self, change=lambda marks: None, inner=False):
		# inner: the left fin's inner face, which the band leaves bare
		drawn = copy.deepcopy(self.MARKS)
		change(drawn)
		station, waterline = 100 + (np.arange(self.SIZE[0]) + 0.5) / self.SIZE[0] * 48, 216 - (np.arange(self.SIZE[1]) + 0.5) / self.SIZE[1] * 36
		colour = np.full((self.SIZE[1], self.SIZE[0], 3), [0.54, 0.58, 0.62])
		if not inner:
			colour[(waterline > 197.7) & (waterline < 203.9)] = np.array(self.BAND) / 255
		for own, (a, b, c, d) in drawn.values():
			colour[((waterline > b) & (waterline < d))[:, None] & ((station > a) & (station < c))[None]] = np.array(own) / 255
		corner = [[100, 180, 60], [148, 180, 60], [148, 216, 60], [100, 216, 60]]
		tris = np.array([[corner[0], corner[1], corner[2]], [corner[0], corner[2], corner[3]]], float) * [1, 1, -1 if inner else 1]
		facts = copy.deepcopy(check.FACTS)
		facts["layout"]["markings"] = {key: {"kind": "traced", "colour": own, "places": [{"face": "right", **({"from": -30} if inner else {}), "at": [(a + c) / 2, (b + d) / 2], "outlines": [[[[a, b], [c, b], [c, d], [a, d]]]]}]} for key, (own, (a, b, c, d)) in self.MARKS.items()}
		facts["layout"]["markings"]["band"] = {"waterlines": [197.7, 203.9], "colour": self.BAND}
		with mock.patch.object(check, "FACTS", facts), mock.patch.dict(check.MARGINS, {"star": 0.4}):
			return list(check.markings_drawn(mock.Mock(textured=lambda: (tris, np.stack([(tris[..., 0] - 100) / 48, (216 - tris[..., 1]) / 36], -1))), colour @ [0.299, 0.587, 0.114], lambda: colour))

	def test_each_reads_its_own_colour_against_what_it_lies_on(self):
		rows = self.rows()
		self.assertEqual([(r["what"], r["measured"]) for r in rows if check.failed(r)], [])
		self.assertEqual({r["what"].split(" on ")[0] for r in rows}, set(self.MARKS))

	def test_a_fins_inner_face_has_no_band(self):
		rows = self.rows(inner=True)
		self.assertEqual([(r["what"], r["measured"]) for r in rows if check.failed(r)], [])
		self.assertEqual({r["what"].split(" on ")[0] for r in rows}, set(self.MARKS))

	def test_one_not_drawn_or_of_another_colour_is_found(self):
		for key, other in (("star", [150, 157, 164]), ("chips", [205, 213, 220]), ("hole", [70, 70, 70])):
			for word, change in (("missing", lambda marks: marks.pop(key)), ("recoloured", lambda marks: marks.update({key: (other, marks[key][1])}))):
				with self.subTest(key, change=word):
					self.assertIn(key, {r["what"].split(" on ")[0] for r in self.rows(change) if check.failed(r)})


class PaintTest(unittest.TestCase):
	def test_a_texel_takes_its_longer_step_as_the_build_does(self):
		# a face stretched along one of the atlas's axes: build.py texel_size()
		# takes a texel's largest step to a neighbour, and draws its heads by it
		face = np.array([[0.0, 0.0, 0.0], [4.4, 0.0, 0.0], [0.0, 3.5, 0.0]])
		uv = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0]]) / 4096
		self.assertAlmostEqual(check.texel_of(face, uv, 4096), 0.44)
		square = np.array([[0.0, 0.0, 0.0], [3.5, 0.0, 0.0], [0.0, 3.5, 0.0]])
		self.assertAlmostEqual(check.texel_of(square, uv, 4096), 0.35)

	def test_a_head_reads_the_photos_shade_on_fine_texels_and_fades_on_coarse(self):
		# drawn as the build draws it: on texels far finer than the head it
		# reads its own shade against the paint between heads, and lighter as
		# the texel grows past it
		fine, usual, coarse = (check.drawn(t, 0.92, 0.14, 0.71) for t in (0.04, 0.35, 0.6))
		self.assertAlmostEqual(fine, 0.71, delta=0.02)
		self.assertTrue(fine < usual < coarse < 1.0)
		self.assertAlmostEqual(usual, 0.939, delta=0.01)                  # each texel darkened by the share of it a head covers
		# heads closer than a texel run together into a line: no dots stand
		# out against the paint between them
		self.assertGreater(check.drawn(0.35, 0.2, 0.14, 0.71), 0.99)
		self.assertEqual(check.drawn(0.35, 0.92, 0.14, 1.0), 1.0)        # undrawn heads read the paint

	def test_a_row_reads_its_own_heads_phase_across_the_texels(self):
		# a face whose texels are 0.35 in: heads on the texels' corners read
		# the four round each at a share's tenth, on their centres the one
		# under each at half; the paint between them 1; heads at random
		# phases read as drawn() has them
		size, t = 4096, 0.35
		face = np.array([[0.0, 0.0, 0.0], [t * 100, 0.0, 0.0], [0.0, t * 100, 0.0]])
		uv = np.array([[0.0, 0.0], [100.0, 0.0], [0.0, 100.0]]) / size
		corners = np.array([[10 * t, 10 * t, 0.0], [16 * t, 10 * t, 0.0], [22 * t, 10 * t, 0.0]])
		centres = corners + [0.5 * t, 0.5 * t, 0.0]
		share = lambda gap: np.clip((0.14 - gap) / t + 0.5, 0, 1) * (0.28 / t) ** 2
		np.testing.assert_allclose(check.phased(face, uv, size, corners, corners, 0.14, 0.71), 1 - 0.29 * share(t / math.sqrt(2)))
		np.testing.assert_allclose(check.phased(face, uv, size, centres, centres, 0.14, 0.71), 1 - 0.29 * share(0.0))
		self.assertAlmostEqual(check.phased(face, uv, size, corners, corners, 0.14, 0.71)[0], 0.964, delta=0.002)
		np.testing.assert_allclose(check.phased(face, uv, size, corners[:2] + [3 * t, 0.0, 0.0], corners, 0.14, 0.71), 1.0)
		np.testing.assert_allclose(check.phased(face, uv, size, corners, np.zeros((0, 3)), 0.14, 0.71), 1.0)   # undrawn
		rng = np.random.default_rng(0)
		heads, middles = [], []
		for _ in range(300):
			o, a = 30 * t + rng.random(2) * t, rng.random() * math.pi
			d = np.array([math.cos(a), math.sin(a), 0.0])
			row = np.array([o[0], o[1], 0.0]) + np.arange(-3, 4)[:, None] * 0.92 * d
			heads.append(check.phased(face, uv, size, row[3:4], row, 0.14, 0.71)[0])
			middles.append(check.phased(face, uv, size, row[3:4] + 0.46 * d, row, 0.14, 0.71)[0])
		self.assertAlmostEqual(np.median(heads) / np.median(middles), check.drawn(t, 0.92, 0.14, 0.71), delta=0.005)

	def test_a_fasteners_read_by_a_proud_edge_is_refused_and_one_on_a_curve_kept(self):
		# a sheet of skin with a frame 0.6 in proud of it from x 0.3 on, as
		# the canopy's frame over the sill: a read 0.3 in from its edge on
		# the skin, or on the frame, is refused; one 1.3 in off is kept
		def sheet(x0, x1, z, n=8):
			xs, ys = np.linspace(x0, x1, n + 1), np.linspace(-3, 3, n + 1)
			out = []
			for i in range(n):
				for j in range(n):
					a, b, c, d = ([xs[i], ys[j], z], [xs[i + 1], ys[j], z], [xs[i + 1], ys[j + 1], z], [xs[i], ys[j + 1], z])
					out += [[a, b, c], [a, c, d]]
			return np.array(out, float)
		skin = sheet(-3.0, 3.0, 0.0)
		up, along = np.array([0.0, 0.0, 1.0]), np.array([0.0, 1.0, 0.0])
		framed = np.concatenate([skin, sheet(0.3, 3.0, 0.6)])
		near = np.ones(len(framed), bool)
		self.assertTrue(check.stepped(np.zeros(3), up, along, framed, near))
		self.assertTrue(check.stepped(np.array([0.6, 0.0, 0.6]), up, along, framed, near))
		self.assertFalse(check.stepped(np.array([-1.0, 0.0, 0.0]), up, along, framed, near))
		self.assertFalse(check.stepped(np.zeros(3), up, along, skin, np.ones(len(skin), bool)))
		# a hole in the skin within reach (glass, an opening) counts as an edge
		holed = skin[~((skin.mean(1)[:, 0] > 0.4) & (skin.mean(1)[:, 0] < 1.2) & (np.abs(skin.mean(1)[:, 1]) < 1.0))]
		self.assertTrue(check.stepped(np.zeros(3), up, along, holed, np.ones(len(holed), bool)))
		# a fillet curving 0.27 in over the reach (rows 45 and 50), and a
		# 2 in radius whose nearest face leans 5 deg off it, keep their reads
		angles = np.linspace(-1.2, 1.2, 25)
		ring = np.c_[2 * np.sin(angles), 2 * np.cos(angles) - 2]
		corner = lambda i, y: [ring[i, 0], y, ring[i, 1]]
		curved = np.array([t for i in range(len(ring) - 1) for t in ([corner(i, -3), corner(i + 1, -3), corner(i + 1, 3)], [corner(i, -3), corner(i + 1, 3), corner(i, 3)])], float)
		leaning = np.array([math.sin(math.radians(5)), 0.0, math.cos(math.radians(5))])
		self.assertFalse(check.stepped(np.zeros(3), leaning, along, curved, np.ones(len(curved), bool)))

	def test_eroded_keeps_only_what_holds_all_round(self):
		mask = np.zeros((20, 20), bool)
		mask[5:15, 5:15] = True
		out = check.eroded(mask, 2)
		self.assertEqual(int(out.sum()), 36)                            # 10 x 10 less 2 each side
		self.assertEqual(out[7, 7], 1.0)
		self.assertEqual(out[6, 6], 0.0)
		self.assertEqual(int(check.eroded(np.ones((6, 6), bool), 1).sum()), 16)   # the image's edge holds nothing beyond
		holed = np.ones((9, 9), bool)
		holed[4, 4] = False
		self.assertEqual([check.eroded(holed, 1)[y, x] for y, x in ((3, 3), (3, 5), (5, 3), (5, 5))], [0.0] * 4)   # a square reach: the hole's corner neighbours go too


if __name__ == "__main__":
	unittest.main()
