# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every check in check.py passes on the built model and fails on one broken in
# the way it is there to catch: the model's own triangles and points file, each
# changed in memory. The build is not in git, so its path is given.
#
# usage: python3 -I test_check.py MODEL.glb POINTS.json
import collections, copy, json, math, os, re, sys, tempfile, unittest
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import atlas  # noqa: E402
import build  # noqa: E402
import check  # noqa: E402
import landmarks  # noqa: E402
import model as verify  # noqa: E402
import points  # noqa: E402
import shape  # noqa: E402
import ship  # noqa: E402
from test_verify import guess_counts  # noqa: E402

MODEL, POINTS = None, None
# Marks that only tie the cameras: rows of like things whose middles the facts
# give otherwise, and corners read again since from nearer photos
UNJUDGED = ("lids_", "louvre_", "funnel_after_fore", "waist_fore_inner", "hole_aft_1", "deckhouse_aft")


class Facts(unittest.TestCase):
	def test_every_guess_is_in_the_ledger(self):
		counts = guess_counts(check.FACTS)
		self.assertEqual(sorted(set(counts) - set(check.GUESSES)), [], "says it is guessed, and check.GUESSES has no entry for it")
		self.assertEqual(sorted(set(check.GUESSES) - set(counts)), [], "in check.GUESSES, and no longer says it is guessed")
		self.assertEqual({p: n for p, n in counts.items() if n != check.GUESSES[p][0]}, {}, "holds another number of guesses than its entry covers")

	def test_no_key_twice(self):
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(set(keys)), len(keys), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		json.loads((HERE / "facts.json").read_text(), object_pairs_hook=once)

	def test_every_picture_cited_is_in_the_manifest(self):
		listed = json.loads((HERE / "references.json").read_text())["references"]
		text = (HERE / "facts.json").read_text()
		cited = set(re.findall(r"(?:class|openday)-\d+", text))
		self.assertGreater(len(cited), 10)
		self.assertEqual(sorted(cited - {e["id"] for e in listed}), [])
		# the bare numbers of "openday-649, 982 and 1413", of either set
		known = {e["id"].split("-")[-1] for e in listed}
		more = {n for list_ in re.findall(r"(?:class|openday)-\d+((?:(?:, | and |, and )\d{2,4}(?!\d|\.\d))+)", text) for n in re.findall(r"\d+", list_)}
		self.assertEqual(sorted(more - known), [])
		photos = json.loads((HERE / "photos.json").read_text())["photos"]
		self.assertEqual([k for k, p in photos.items() if p["file"] not in {e["file"] for e in listed} and "made" not in p], [])

	def test_every_mark_has_a_landmark_or_a_reason(self):
		photos = json.loads((HERE / "photos.json").read_text())
		marked = {m for p in photos["photos"].values() for m in p["marks"]}
		self.assertEqual(sorted(marked - set(landmarks.landmarks()) - {m for m in marked if m.startswith(UNJUDGED)}), [])


class Helpers(unittest.TestCase):
	def test_rays(self):
		wall = np.array([[[5, 0, -1], [5, 2, -1], [5, 0, 3]]], float)
		self.assertEqual(check.struck(wall, [[0, 0.5, 0], [0, 0.5, 0], [6, 0.5, 0]], [[1, 0, 0], [-1, 0, 0], [1, 0, 0]]).tolist(), [True, False, False])
		self.assertTrue(check.shot(wall, [[0, 0.5, 0]], 0, 0))
		self.assertFalse(check.shot(wall, [[0, 0.5, 0]], 0, 45))
		self.assertFalse(check.shot(wall, [[0, 0.5, 0]], 180, 0))

	def test_the_cull_changes_no_answer(self):
		rng = np.random.default_rng(5)
		soup = rng.uniform(-20, 20, (300, 1, 3)) + rng.uniform(-3, 3, (300, 3, 3))
		for _ in range(150):
			p, b, e = rng.uniform(-6, 6, (3, 3)), rng.uniform(-180, 180), rng.uniform(-30, 80)
			self.assertEqual(check.shot(soup, p, b, e), bool(check.struck(soup, p, np.repeat(check.compass(b, e)[None], 3, 0)).any()))

	def test_distance(self):
		t = np.array([[[0, 0, 0], [4, 0, 0], [0, 0, 4]]], float)
		np.testing.assert_allclose(check.distance([[1, 3, 1], [-2, 0, 0], [4, 0, 4]], t), [3, 2, math.sqrt(8)])

	def test_a_thin_thing_between_two_elevations(self):
		# 5 mm of a wire, ten metres out, stands between the rays at 45.0 and 45.5 degrees
		y = 10 * math.tan(math.radians(45.25))
		cut, tried = np.array([[[10, y], [10, y + 0.005]]]), np.arange(50, 40, -0.5)
		hit = points.meets(cut, np.zeros((len(tried), 2)), tried)
		self.assertEqual(tried[hit].tolist(), [45.5, 45.0])
		self.assertFalse(points.meets(-cut, np.zeros((len(tried), 2)), tried).any())   # nor what lies behind

	def test_the_flares_facets_keep_to_its_curve(self):
		# what is laid on the curve would stand off plating whose facets sag inside it
		o, off = check.L["openings"], []
		for x, y in [q[:2] for name in (o["oval"], o["square"], [o["port"]], o["outlets"]["at"], o["outlets"]["holes"], o["scuppers"]) for q in name]:
			for u, v in ((0, 0), (-0.4, 0), (0.4, 0), (0, -0.3), (0, 0.3)):
				if ship.BOOTED < y + v < ship.KNUCKLE(x + u)[0]:
					q = np.array(ship.section(x + u)[ship.STRAKES :: -1])
					off.append(abs(np.interp(y + v, q[:, 0], q[:, 1]) - ship.flare(x + u, y + v)))
		self.assertGreater(len(off), 5)
		self.assertLess(max(off), 0.02)

	def test_the_plating_built_keeps_to_the_flare(self):
		# each face of her side below the knuckle, not only its corners, which lie on the curve wherever it is joined to
		mesh, off = ship.hull(), []
		at = np.array([list(p) for p in mesh.points])
		for face, paint in zip(mesh.faces, mesh.paints):
			q = at[list(face)]
			if paint != "grey" or q[:, 0].min() < -86 or q[:, 1].min() < ship.BOOTED - 1e-6 or any(p[1] > ship.KNUCKLE(p[0])[0] + 1e-6 for p in q):
				continue
			for p in [q.mean(0)] + [(q[k] + q[k - 2]) / 2 for k in range(len(q))]:
				if p[0] < ship.crease(p[1]) - 0.05:
					off.append((abs(abs(p[2]) - ship.flare(p[0], p[1])), *p.round(1).tolist()))
		self.assertGreater(len(off), 5000)
		self.assertLess(max(off)[0], 0.05, max(off))   # 0.037 by the knuckle at the bow, where the curve itself bends most

	def test_the_plate_round_the_stem(self):
		# it crosses the stem square, leaves the side's plating without a corner, and her half-breadth runs on over the weld
		for y in (8.6, 7.5, 6.0, 4.5, 3.0, 2.0, 1.3):
			q = ship.nose(y)
			self.assertAlmostEqual(q[0, 0], 0)
			self.assertGreater(np.interp(0.05, *q.T), 0.03)
			x = ship.crease(y)
			self.assertAlmostEqual(ship.flare(x + 0.001, y), ship.flare(x - 0.001, y), delta=0.003)
			turn = math.degrees(math.atan2(q[-1, 1] - q[-3, 1], q[-1, 0] - q[-3, 0]) - math.atan2(ship.flare(x - 0.3, y) - q[-1, 1], 0.3))
			self.assertLess(abs(turn), 2 if y > 4 else 7, y)
			self.assertEqual(ship.flare(ship.STEM(y) + 0.1, y), 0)

	def test_a_turned_part_faces_out(self):
		tube = [(0, 1), (2, 1), (2, 0.8), (0.5, 0.8), (0.5, 0)]
		made = shape.lathe((0, 0, 0), (0, 1, 0), tube, 12)
		p = np.array(made.points)
		for f in made.faces:
			q = p[list(f)]
			middle, way = q.mean(0), np.cross(q[1] - q[0], q[2] - q[1])
			if len(f) == 4 and abs(way[1]) < 1e-9:
				self.assertEqual((way * middle * (1, 0, 1)).sum() > 0, np.hypot(middle[0], middle[2]) > 0.9)
		self.assertRaises(ValueError, shape.lathe, (0, 0, 0), (0, 1, 0), [(1, 1), *tube[1:]], 12)

	def test_bearings(self):
		np.testing.assert_allclose(check.compass(90), [0, 0, -1], atol=1e-12)   # positive to port


class Stages(unittest.TestCase):
	def test_a_new_build_keeps_the_size_measured_on_the_last(self):
		with tempfile.TemporaryDirectory() as folder:
			built, plain = Path(folder, "built.json"), {"deck": {"height": 5}, "mounts": [{"name": "gun"}, {"name": "launcher"}]}
			points.written(plain, built)
			self.assertIsNone(points.carried(built, folder))   # nothing measured yet, and the build's file as it was
			self.assertEqual(json.loads(built.read_text()), plain)
			points.written({**plain, "stages": {"far": 90.5}}, Path(folder, "type055-new.json"))
			self.assertEqual(points.carried(built, folder), {"far": 90.5})
			self.assertEqual(json.loads(built.read_text()), {**plain, "stages": {"far": 90.5}})
			points.written({**plain, "stages": {"far": 70}}, Path(folder, "type055.json"))   # the released file is the one the game reads
			self.assertEqual(points.stages(folder), {"far": 70})
			points.carried(built, folder)
			self.assertEqual(json.loads(built.read_text())["stages"], {"far": 90.5})   # what a build already holds stands


class Far(unittest.TestCase):
	def test_what_lies_under_a_shut_lid_takes_its_colour(self):
		import far
		square = lambda x, y, size: [[x - size, y, -size], [x - size, y, size], [x + size, y, size], [x + size, y, -size]]
		# a lid, the pale top close under it, the deck beside it, and the lid's own dark underside
		parts = {"positions": np.array(square(0, 9, 0.5) + square(0, 8.85, 0.4) + square(3, 9, 0.5) + square(0, 8.97, 0.5), float),
			"triangles": np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7], [8, 9, 10], [8, 10, 11], [12, 14, 13], [12, 15, 14]]),
			"colours": np.repeat([[0.1, 0.1, 0.2], [0.8, 0.8, 0.8], [0.3, 0.3, 0.3], [0.0, 0.0, 0.0]], 4, axis=0)}
		box = ((-0.6, 3, -0.6), (0.6, 9.15, 0.6), 1, 9)
		self.assertEqual(far.shut(parts, [box]), [12])
		np.testing.assert_allclose(np.delete(parts["colours"], slice(8, 12), 0), np.tile([0.1, 0.1, 0.2], (12, 1)))
		np.testing.assert_allclose(parts["colours"][8:12], 0.3)
		with self.assertRaises(ValueError):
			far.shut(parts, [((-0.6, 3, -0.6), (0.6, 7, 0.6), 1, 5)])   # nothing lies where its lid should


class Sheets(unittest.TestCase):
	def strip(self):
		# A strip 0.6 of a texel wide that runs from between two rows' middles into the next, on a sheet of 32
		soup = atlas.Soup()
		a, b, c, d = (np.array(p) / 32 for p in ((2, 5.6), (28, 6.6), (28, 7.2), (2, 6.2)))
		soup.uv, soup.wears, soup.island = np.array([[a, b, c], [a, c, d]]), ["hull", "hull"], np.array([0, 0])
		return soup

	def test_a_strip_thinner_than_a_texel(self):
		soup = self.strip()
		middle, index, twice = atlas.raster(soup, "hull", 32)
		w = np.random.default_rng(3).dirichlet([1, 1, 1], 400)
		x, y = np.concatenate([w @ uv for uv in soup.uv * 32]).astype(int).T
		self.assertTrue((middle[y, x] < 0).any())   # the middles alone leave some of it bare
		self.assertTrue((index[y, x] >= 0).all())
		self.assertEqual((np.flatnonzero((index >= 0).any(1)).tolist(), twice), ([5, 6, 7], 0))   # and nothing it does not touch

	def spiral(self, turns):
		# A ramp climbing round a post, its faces joined edge to edge, clear of the stations islands end at
		soup, step, count = atlas.Soup(), math.radians(20), round(turns * 18)
		at = lambda k, r: (10 + r * math.cos(k * step), 5 + 0.05 * k, r * math.sin(k * step))
		soup.places = np.array([t for k in range(count) for t in ((at(k, 1), at(k + 1, 1), at(k + 1, 2)), (at(k, 1), at(k + 1, 2), at(k, 2)))], float)
		n = len(soup.places)
		soup.node, soup.paint, soup.wears = ["house"] * n, ["grey"] * n, ["house"] * n
		return soup

	def test_a_piece_that_folds_over_itself_is_split(self):
		for turns, pieces in ((0.8, 1), (2.5, 3)):
			soup = self.spiral(turns)
			index, count = atlas.islands(soup)
			self.assertEqual((count, sorted(set(index.tolist()))), (pieces, list(range(pieces))))
			atlas.lay(soup, {"house": 256}, lambda *_: None)
			self.assertEqual(atlas.raster(soup, "house", 256)[2], 0)

	def test_places_claimed_twice_are_counted(self):
		soup, whole = self.spiral(2.5), atlas.unfolded
		atlas.unfolded = lambda soup, out, count, *_: (out, count)
		try:
			atlas.lay(soup, {"house": 256}, lambda *_: None)
		finally:
			atlas.unfolded = whole
		self.assertGreater(atlas.raster(soup, "house", 256)[2], 1000)

	def test_occlusion_lent_past_the_bake(self):
		soup = self.strip()
		middle, index, _ = atlas.raster(soup, "hull", 32)
		index = atlas.grown(index)
		baked = np.where(middle >= 0, 200, 0).astype(np.uint8)
		self.assertEqual(set(atlas.lent(soup, index, middle, baked)[index >= 0].tolist()), {200})


	def test_shade_lent_to_a_face_shut_in(self):
		# an open wall facing aft (-x) at x = 0, 0.4 m wide; a plate that runs on 5 mm aft of it, its inner side facing the wall's middle line; and the wall's own back
		z = np.arange(0, 0.4, 0.02) + 0.01
		wall = np.stack([np.zeros(20), np.zeros(20), z], 1)
		cells = build.merged([build.gathered(wall, np.tile((-1.0, 0, 0), (20, 1)), np.full(20, 200)), build.gathered(wall + (0, 0.02, 0), np.tile((-1.0, 0, 0), (20, 1)), np.full(20, 180))])
		self.assertEqual(cells[1].sum(), 40)
		ways = {"beside it": ((0.005, 0, 0.4), (0, 0, -1)), "level with it": ((0, 0.04, 0.2), (-1, 0, 0)), "behind it": ((0.006, 0, 0.2), (1, 0, 0)), "too far from it": ((0.0, 0.0, 0.46), (0, 0, -1))}
		light, found = build.borrowed(np.array([w for w, _ in ways.values()], float), np.array([n for _, n in ways.values()], float), cells)
		self.assertEqual(dict(zip(ways, found.tolist())), {"beside it": True, "level with it": True, "behind it": False, "too far from it": False})
		self.assertTrue(((light[:2] > 180) & (light[:2] < 200)).all(), light)

	def test_occlusion_settled_and_its_edges_kept(self):
		# two plates side by side, half of the first in shadow, as 48 rays a texel tell it
		soup, wide = atlas.Soup(), 96
		soup.island = np.array([0, 1])
		index = np.zeros((wide, wide), int)
		index[:, 64:], index[:4] = 1, -1
		true = np.where(np.arange(wide) < 32, 0.2, 0.75) * np.ones((wide, 1))
		true[:, 64:] = 0.45
		rough = np.round(np.random.default_rng(1).binomial(48, true) / 48 * 255).astype(np.uint8)
		even = atlas.settled(soup, index, rough, 48).astype(float)
		for name, columns in (("shadow", slice(2, 29)), ("light", slice(35, 62)), ("the next plate", slice(64, 94))):
			with self.subTest(name):
				self.assertLess(even[8:-2, columns].std(), rough[8:-2, columns].std() * 0.35)
				self.assertLess(abs(even[8:-2, columns].mean() - true[8, columns.start] * 255), 4)
		self.assertGreater((even[8:-2, 32] - even[8:-2, 31]).mean(), 110)   # of 140
		self.assertGreater((even[8:-2, 63] - even[8:-2, 64]).mean(), 70)   # of 76


class Marks(unittest.TestCase):
	def painted(self, marks):
		# Points all over both places, painted
		import paint
		(x0, x1), (y0, y1) = check.L["marked"]["bow"]
		(a0, a1), (z0, z1) = check.L["marked"]["deck"]
		r = np.random.default_rng(5)
		bow, deck = np.stack([r.uniform(x0, x1, 6000), r.uniform(y0, y1, 6000), np.repeat([5.0, -5.0], 3000)], 1), np.stack([r.uniform(a0, a1, 6000), np.full(6000, check.L["decks"]["flight"]), r.uniform(z0, z1, 6000)], 1)
		place = np.concatenate([bow, deck])
		normal = np.concatenate([np.repeat([[0, 0, 1.0], [0, 0, -1.0]], 3000, 0), np.repeat([[0, 1.0, 0]], 6000, 0)])
		kind = np.repeat([0, 1], 6000)
		return paint.paint(place, normal, kind, ["grey", "deck"], kind, ["hull", "decks"], np.ones(12000, np.float32), np.full(12000, 0.006, np.float32), marks)

	def test_one_ship_differs_from_another_in_colour_alone(self):
		import paint
		made = {name: self.painted(marks) for name, marks in {**paint.SHIPS, "none": None}.items()}
		self.assertGreater(len(made), 2)
		for name, (colour, *rest) in made.items():
			for kept, bare in zip(rest, made["none"][1:]):
				self.assertTrue((kept == bare).all(), name)
			for other, (theirs, *_) in made.items():
				differ = (colour != theirs).any(1)
				self.assertTrue(other == name or (differ[:3000].any() and differ[3000:6000].any() and differ[6000:].any()), (name, other))

	def test_the_deck_from_the_hangar_to_the_stern(self):
		# its floor, the doors' foot and the deck in one call: a slot is dark on both sides of the doors
		import paint
		r, m = np.random.default_rng(6), check.L["marks"]["tracks"]
		x = np.concatenate([r.uniform(-89, -50, 8000), np.linspace(m["ends"][0] + 1, -50, 400)])
		z = np.concatenate([r.uniform(-8, 8, 8000), np.zeros(400)])
		sweep = np.linspace(0, 9, 1801)
		for k in range(8000, 8400):
			z[k] = sweep[paint.off_track(np.full(1801, x[k]), sweep).argmin()]
		n = len(x)
		colour, *_ = paint.paint(np.stack([x, np.full(n, check.L["decks"]["flight"]), z], 1), np.repeat([[0, 1.0, 0]], n, 0), np.zeros(n, int), ["deck"], np.zeros(n, int), ["decks"], np.ones(n, np.float32), np.full(n, 0.006, np.float32), paint.SHIPS["zhuhai"])
		light = colour.mean(1)
		for part in (x[8000:] < -63, x[8000:] > -61):
			self.assertTrue(part.any())
			self.assertLess(np.median(light[8000:][part]), 0.4 * np.median(light[:8000]))

	def test_a_number_has_cut_corners_and_a_swept_shadow(self):
		import paint
		n = paint.SHIPS["zhuhai"]["bow"]
		(_, one, side), (_, left, _), _ = n["figures"]
		head, foot = n["y"]
		across, up = check.L["number"]["shadow"]
		# half way along the slant from the 1's upper right corner, over that slant, and past its foot; the 8's cut corner, just inside where it would be unrounded, and its opening
		x = np.array([side + across * 0.5 + 0.01, side + across * 0.5 + 0.04, one + across * 0.5 - 0.04, one + 0.3, left + 0.02, left + 0.94])
		y = np.array([head + up * 0.5 - 0.01, head + up * 0.5 + 0.04, foot + up * 0.5 - 0.04, foot + 1, head - 0.38, foot + 0.6])
		white, shadow = paint.number(x, y, np.ones(6), n)
		self.assertEqual((white < 0).tolist(), [False, False, False, True, False, False])
		self.assertEqual((shadow < 0).tolist()[:4], [True, False, False, True])
		for name, loops in check.L["number"]["figures"].items():
			for k, loop in enumerate(np.array(o) for o in loops):
				a, b = loop, np.roll(loop, -1, 0)
				self.assertEqual((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum() > 0, k == 0, name)
				lean = np.degrees(np.arctan2(*(b - a).T)) / 45   # every side upright, level or half way between
				self.assertLess(np.abs(lean - np.round(lean)).max(), 0.03, name)

	def test_a_leaning_number_leans_forward_on_both_bows(self):
		import paint
		x = np.arange(70, 79, 0.01)
		for name, lean in (("dongguan", 0.13), ("zhuhai", 0)):
			n = paint.SHIPS[name]["bow"]
			head, foot = n["y"]
			for side in (1.0, -1.0):
				middle = []
				for y in (foot + 0.2, head - 0.2):
					# the 1's own middle: the aftmost ink to starboard, the foremost to port
					ink = x[paint.number(x, np.full(len(x), y), np.full(len(x), side), n)[0] < 0]
					one = ink[ink < ink[0] + 0.6] if side > 0 else ink[ink > ink[-1] - 0.6]
					self.assertLess(np.ptp(one), 0.56)
					middle.append(one.mean())
				self.assertAlmostEqual(middle[1] - middle[0], lean * (head - foot - 0.4), delta=0.02, msg=(name, side))

	def test_every_mark_inside_its_place(self):
		import paint
		for name, marks in paint.SHIPS.items():
			(x0, x1), (y0, y1) = check.L["marked"]["bow"]
			across, down = check.L["number"]["shadow"]
			corners = np.array([(x, y) for _, *ends in marks["bow"]["figures"] for x in ends for y in marks["bow"]["y"]])
			corners = np.concatenate([corners, corners + (across, down)])
			lean = marks["bow"].get("lean", 0) * (corners[:, 1] - sum(marks["bow"]["y"]) / 2)
			for x in (corners[:, 0] + lean, 2 * marks["bow"]["middle"] - corners[:, 0] + lean):
				self.assertTrue((x > x0).all() and (x < x1).all(), name)
			self.assertTrue((corners[:, 1] > y0).all() and (corners[:, 1] < y1).all(), name)
			(a0, a1), (z0, z1) = check.L["marked"]["deck"]
			top, foot = check.L["marks"]["digits"]["x"]
			self.assertTrue(a0 < foot < top < a1 and all(z0 < a < b < z1 for _, a, b in marks["deck"]), name)


class Broken(unittest.TestCase):
	# Each case: the check, what to break, and the words of the rows that must then fail
	def setUp(self):
		self.ship = check.ship(MODEL, copy.deepcopy(POINTS))

	def failing(self, name):
		return [what for what, good, _ in check.CHECKS[name](self.ship) if not good]

	def only(self, *mounts):
		self.ship.points["mounts"] = [m for m in self.ship.points["mounts"] if m["name"] in mounts]

	def move(self, node, by, where=None):
		t = self.ship.parts[node] = self.ship.parts[node].copy()
		t[slice(None) if where is None else where(t)] += by
		self.ship.whole = np.concatenate(list(self.ship.parts.values()))

	def breaks(self, name, words, clean=()):
		# the row fails now, and did not before: `clean` is what the unbroken ship fails, which is nothing
		found = self.failing(name)
		self.assertTrue([w for w in found if words in w], f"{words!r} not among {found}")

	def test_a_port_off_the_plating(self):
		x, y = check.L["openings"]["square"][0][:2]
		self.move("fittings", (0, 0, 0.3), lambda t: (np.linalg.norm(t[..., :2] - (x, y), axis=2) < 0.6).all(1) & (t[..., 2] > 0).all(1))
		self.breaks("side", "lies on the plating")

	def test_a_port_lost(self):
		x, y = check.L["openings"]["oval"][0][:2]
		self.move("fittings", (0, 3, 0), lambda t: (np.linalg.norm(t[..., :2] - (x, y), axis=2) < 0.8).all(1) & (t[..., 2] < 0).all(1))
		self.breaks("side", "is there")

	def test_plates_that_do_not_meet_corner_to_corner(self):
		# large plates cut in two from half way along a side, their neighbours there left whole
		t = self.ship.parts["hull"]
		large = np.argsort(-np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1))[:200]
		one, two, across = t[large].swapaxes(0, 1)
		half = (one + two) / 2
		self.ship.parts["hull"] = np.concatenate([np.delete(t, large, 0), np.stack([one, half, across], 1), np.stack([half, two, across], 1)])
		self.breaks("seams", "corner to corner")

	def test_a_joint_left_out(self):
		del self.ship.points["joints"]["boat_port"]
		self.breaks("nodes", "joints named")

	def test_a_hinge_moved(self):
		self.ship.points["mounts"][0]["trunnion"][1] += 0.05
		self.breaks("nodes", "gun: hinges")

	def test_a_joint_off_its_rest(self):
		self.ship.points["joints"]["radar_mast_turn"]["keys"] = [[0, 0.5], [1, 6.5]]
		self.breaks("nodes", "keys rest")

	def test_a_radar_off_its_middle(self):
		self.ship.points["radars"][0]["centre"][0] += 0.2
		self.breaks("nodes", "turns about its own middle")

	def test_a_size(self):
		for node, axis, words in (("hull", 1, "keel"), ("gun_elevation", 0, "gun's muzzle"), ("gun_train", 1, "gun house, top"), ("cannon_elevation", 0, "cannon's muzzles"), ("launcher_elevation", 0, "launcher's box"), ("house", 1, "mast's corners")):
			with self.subTest(words):
				self.setUp()
				self.move(node, np.eye(3)[axis] * 0.15)
				self.breaks("sizes", words)

	def test_a_flight_deck_off_its_height(self):
		for p in self.ship.points["deck"]["height"]:
			p[1] += 0.05
		self.breaks("sizes", "lands on: its height")

	def test_a_flight_deck_too_wide(self):
		for p in self.ship.points["deck"]["outline"]:
			p[1] *= 1.03
		self.breaks("sizes", "lands on: its outline")

	def test_a_flight_deck_too_long(self):
		for p in self.ship.points["deck"]["outline"][8:10]:
			p[0] -= 0.4
		self.breaks("sizes", "lands on: its outline")

	def test_a_flight_deck_too_small(self):
		for p in self.ship.points["deck"]["outline"]:
			p[1] *= 0.97
		self.breaks("sizes", "lands on: its outline")

	def test_a_longer_hull(self):
		self.move("hull", (0.4, 0, 0), lambda t: (t[..., 0] > 80).all(1))
		self.breaks("sizes", "length overall")

	def test_a_wider_hull(self):
		self.ship.parts["hull"] = self.ship.parts["hull"] * (1, 1, 1.01)
		self.breaks("sizes", "beam")

	def test_decks(self):
		for name, low, high in (("waist", 7.5, 8.7), ("flight", 5.3, 6.1)):
			with self.subTest(name):
				self.setUp()
				for node in ("decks", "house"):
					self.move(node, (0, 0.2, 0), lambda t: ((t[..., 1] > low) & (t[..., 1] < high)).all(1))
				self.breaks("sizes", f"{name} deck")

	def test_a_knuckle_and_a_gunwale(self):
		for words in ("knuckle on", "gunwale on"):
			with self.subTest(words):
				self.setUp()
				self.move("hull", (0, 0.35, 0), lambda t: (t[..., 0] > 40).all(1))
				self.breaks("sizes", words)

	def test_a_landmark_off_the_plating(self):
		found, parts = landmarks.landmarks(), dict(self.ship.parts)
		self.assertEqual(landmarks.lost(parts, found), [])
		parts["house"] = parts["house"] + (0, 0.4, 0)
		self.assertIn("bridge_corner_top_starboard", [n for n, _ in landmarks.lost(parts, found)])

	def test_the_stem_anchor_lost(self):
		found, parts = landmarks.landmarks(), dict(self.ship.parts)
		t = parts["fittings"]
		parts["fittings"] = t[~((t[..., 0] > 81.7) & (t[..., 1] < 4.95) & (t[..., 1] > 3.5)).all(1)]
		gone = [n for n, _ in landmarks.lost(parts, found)]
		self.assertEqual([n for n in gone if not n.startswith("stem_anchor_")], [])
		self.assertTrue({"stem_anchor_head_starboard", "stem_anchor_foot_port", "stem_anchor_chin"} <= set(gone), gone)

	def test_the_port_anchor_lost(self):
		# as the first builds had her: nothing on the port bow
		found, parts = landmarks.landmarks(), dict(self.ship.parts)
		t = parts["fittings"]
		parts["fittings"] = t[~((np.abs(t[..., 0] - 81.2) < 1.9) & (t[..., 1] < 6.6) & (t[..., 1] > 2.5) & (t[..., 2] < -0.9)).all(1)]
		gone = [n for n, _ in landmarks.lost(parts, found)]
		self.assertEqual([n for n in gone if not n.startswith("port_")], [])
		self.assertTrue({"port_anchor_tip_fore", "port_anchor_tip_aft", "port_anchor_crown", "port_bolster_ring_head"} <= set(gone), gone)

	def test_the_port_lid_lost(self):
		x, y = check.L["openings"]["port"][:2]
		self.move("fittings", (0, 3, 0), lambda t: (np.linalg.norm(t[..., :2] - (x, y), axis=2) < 0.6).all(1) & (t[..., 2] < 0).all(1))
		self.breaks("side", "is there")

	def test_a_waterline(self):
		self.ship.points["hull"]["waterline"]["half"][8][1] += 0.1
		self.breaks("sizes", "waterline")

	def test_water_kept_out_too_high(self):
		for pair in self.ship.points["hull"]["tight"][:2]:
			pair[1] += 1
		self.breaks("sizes", "tight up to")

	def test_a_cell_lost(self):
		self.ship.points["cells"].pop()
		self.breaks("sizes", "after cells")

	def test_a_muzzle_inside_its_barrel(self):
		self.only("gun")
		self.ship.points["mounts"][0]["muzzles"][0][0] -= 0.4
		self.breaks("muzzles", "ahead of its muzzle")

	def test_a_muzzle_a_little_off_its_barrel(self):
		self.only("gun")
		self.ship.points["mounts"][0]["muzzles"][0][1] += 0.16
		self.breaks("muzzles", "barrels' metal")

	def test_a_muzzle_off_its_barrel(self):
		self.only("decoy_aft_port")
		self.ship.points["mounts"][0]["muzzles"][3][1] += 0.3
		self.breaks("muzzles", "barrels' metal")

	def test_an_elevation_turning_the_wrong_way(self):
		self.only("launcher")
		joint = self.ship.points["joints"]["launcher_elevation"]
		joint["axis"] = [-a for a in joint["axis"]]
		self.breaks("muzzles", "follow the joints")

	def test_a_line_of_fire_through_the_ship(self):
		self.only("gun")
		m = self.ship.points["mounts"][0]
		m["clear"] = [[180 if b == 150 else b, e] for b, e in m["clear"] if b >= 140] + [[0, -5.0]]
		self.breaks("clear", "free along every line")

	def test_a_line_of_fire_held_too_high(self):
		self.only("gun")
		m = self.ship.points["mounts"][0]
		m["clear"] = [[b, 25.0] for b, _ in m["clear"] if 60 <= b <= 100]
		self.breaks("clear", "held higher")

	def test_an_array(self):
		a = self.ship.points["arrays"][0]
		a["centre"] = (np.array(a["centre"]) + np.array(a["normal"]) * 0.1).tolist()
		self.breaks("arrays", "on its face")

	def test_an_array_facing_the_mast(self):
		self.ship.points["arrays"] = self.ship.points["arrays"][:1]
		a = self.ship.points["arrays"][0]
		a["clear"] = [[180, 5.0]]
		self.breaks("arrays", "sees along")

	def test_an_array_too_large(self):
		self.ship.points["arrays"] = self.ship.points["arrays"][:1]
		self.ship.points["arrays"][0]["height"] += 1
		self.breaks("arrays", "as large as")

	def test_a_radar_without_its_rate(self):
		self.ship.points["arrays"] = self.ship.points["arrays"][:1]
		del self.ship.points["radars"][0]["rate"]
		self.breaks("arrays", "turns a minute")

	def test_a_radar_in_degrees_a_second(self):
		self.ship.points["arrays"] = self.ship.points["arrays"][:1]
		for part in (self.ship.points["radars"][0], self.ship.points["joints"]["radar_mast_turn"]):
			part["rate"] *= 6
		self.breaks("arrays", "turns a minute")

	def test_a_cell_off_its_lid(self):
		self.ship.points["cells"][5]["position"][1] += 0.1
		self.breaks("cells", "on their lids")

	def test_two_cells_together(self):
		a, b = self.ship.points["cells"][:2]
		b["position"] = [a["position"][0] + 0.3, *a["position"][1:]]
		self.breaks("cells", "overlap")

	def test_a_well_covered_over(self):
		x, y, z = self.ship.points["cells"][3]["position"]
		self.ship.parts["fittings"] = np.concatenate([self.ship.parts["fittings"], [[(x - 0.3, y - 0.12, z + 0.3), (x + 0.3, y - 0.12, z + 0.3), (x, y - 0.12, z - 0.4)]]])
		self.breaks("cells", "are open")

	def test_a_copied_lid_out_of_place(self):
		self.ship.points["lids"]["strike"]["middle"][0] += 0.1
		self.breaks("cells", "the copied lid")

	def test_nothing_hidden(self):
		self.ship.points["hidden"] = []
		self.breaks("cells", "what the game hides")

	def test_a_joint_hidden(self):
		self.ship.points["joints"]["lids"] = {}
		self.breaks("cells", "what the game hides")

	def test_a_mark_off_its_sheet(self):
		self.assertEqual(self.failing("marks"), [])
		model = self.ship.model = copy.copy(self.ship.model)
		model.meshes = [list(m) for m in model.meshes]
		for node, words in (("decks", "on the flight deck"), ("hull", "on the port bow")):
			k = next(n["mesh"] for n in model.nodes if n["name"] == node)
			j = next(j for j, (_, m) in enumerate(model.meshes[k]) if m == "marks")
			t = model.meshes[k][j][0]
			size = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) * (1 if node == "decks" else t[..., 2].mean(1) < 0)
			model.meshes[k][j] = (np.delete(t, int(np.argmax(size)), 0), "marks")
			self.breaks("marks", words)

	def test_a_lid_opening_into_the_ship(self):
		c = self.ship.points["cells"][0]
		wall = np.array(c["position"]) + (0, 0.7, 0)
		self.ship.parts["house"] = np.concatenate([self.ship.parts["house"], [[wall + (-3, 0, -2), wall + (3, 0, -2), wall + (0, 0, 4)]]])
		self.breaks("cells", "swing clear")

	def test_a_propeller_turning_backwards(self):
		self.ship.points["joints"]["propeller_port_turn"]["keys"][1][1] *= -1
		self.breaks("below", "propeller_port_turn: going ahead, its blades drive the water aft")

	def test_a_propeller_of_the_other_hand(self):
		# the blades mirrored, as if the wrong ones had been fitted
		hinge, t = self.ship.place["propeller_starboard_turn"], self.ship.parts["propeller_starboard_turn"]
		self.ship.parts["propeller_starboard_turn"] = (hinge + (t - hinge) * (1, 1, -1))[:, ::-1]
		self.breaks("below", "propeller_starboard_turn: going ahead, its blades drive the water aft")

	def test_propellers_changed_over(self):
		j = self.ship.points["joints"]
		j["propeller_port_turn"], j["propeller_starboard_turn"] = j["propeller_starboard_turn"], j["propeller_port_turn"]
		self.breaks("below", "outward over the top")

	def test_a_propeller_off_its_shaft(self):
		self.ship.points["hull"]["screws"]["lateral"] = [4.5]
		self.breaks("below", "as far out as the points file's screws")

	def test_a_propeller_axis_written_coarsely(self):
		j = self.ship.points["joints"]["propeller_port_turn"]
		j["axis"] = [round(a, 3) for a in j["axis"]]
		self.breaks("below", "propeller_port_turn: its shaft runs true")

	def test_a_propeller_rate_with_a_sign(self):
		self.ship.points["joints"]["propeller_port_turn"]["rate"] *= -1
		self.breaks("below", "propeller_port_turn: a rate")

	def test_a_rudder_turning_the_wrong_way(self):
		self.ship.points["joints"]["rudder_port"]["axis"] = [0, 1, 0]
		self.breaks("below", "rudder_port: turned the way")

	def test_a_fin_turning_the_wrong_way(self):
		j = self.ship.points["joints"]
		j["stabiliser_aft_port"]["axis"] = [-a for a in j["stabiliser_aft_port"]["axis"]]
		self.breaks("below", "stabiliser_aft_port: turned the way")

	def test_a_fin_adrift(self):
		self.move("stabiliser_forward_starboard", (0, -0.4, 0.4))
		self.breaks("below", "stabiliser_forward_starboard: hangs close")

	def test_a_rudder_without_a_pace(self):
		del self.ship.points["joints"]["rudder_starboard"]["pace"]
		self.breaks("below", "rudder_starboard: a pace")

	def test_regions_crossing(self):
		p = next(p for r in self.ship.points["regions"] for p in r["prisms"] if p["top"] - p["bottom"] > 1.5)
		p["outline"] = [[x - 6, z] for x, z in p["outline"]]
		self.breaks("regions", "regions apart")

	def test_a_region_lost(self):
		i = next(i for i, r in enumerate(self.ship.points["regions"]) if "hangar" in r["holds"])
		self.ship.points["regions"].pop(i)
		found = self.failing("regions")
		self.assertIn("her plating within them", found)
		self.assertIn("everything held, and once", found)

	def test_a_bow_out_of_its_region(self):
		for p in next(r for r in self.ship.points["regions"] if r["name"] == "bow")["prisms"]:
			p["outline"] = [[min(x, 88.25), z] for x, z in p["outline"]]
		self.breaks("regions", "reach her bow")

	def test_a_thing_held_by_two(self):
		regions = self.ship.points["regions"]
		regions[0]["holds"].append(next(r for r in regions[1:] if r["holds"])["holds"][0])
		self.breaks("regions", "held, and once")

	def test_a_thing_outside_its_region(self):
		self.ship.points["mounts"][0]["pivot"][0] += 15
		self.breaks("regions", "inside the region")

	def test_a_radar_sharing_its_region(self):
		r = next(r for r in self.ship.points["regions"] if any(h.startswith("array_") for h in r["holds"]))
		r["holds"].append("steering")
		self.breaks("regions", "alone in its region")


class Mesh(unittest.TestCase):
	def setUp(self):
		self.model = copy.copy(MODEL)
		self.model.meshes, self.model.normals = copy.deepcopy(MODEL.meshes), copy.deepcopy(MODEL.normals)
		self.model.uvs = copy.deepcopy(MODEL.uvs)
		self.ship = check.ship(self.model, POINTS)

	def rows(self):
		return [what for what, good, _ in check.CHECKS["mesh"](self.ship) if not good]

	def test_a_finish_the_engine_does_not_know(self):
		t, _ = self.model.meshes[0][0]
		self.model.meshes[0][0] = (t, "purple")
		self.assertIn("materials", self.rows())

	def test_a_triangle_without_area(self):
		self.model.meshes[0][0][0][0][1] = self.model.meshes[0][0][0][0][0]
		self.assertIn("no triangle without area", self.rows())

	def test_normals_turned_over(self):
		self.model.normals[0][0][:200] *= -1
		self.assertIn("normals on their faces' own side", self.rows())

	def test_a_face_joined_to_the_wrong_corner(self):
		shaded = lambda: [what for what, good, _ in check.CHECKS["shading"](self.ship) if not good]
		self.assertEqual(shaded(), [])
		k = next(n["mesh"] for n in self.model.nodes if n["name"] == "hull")
		t = next(t for t, m in self.model.meshes[k] if m == "hull")
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		j = int(np.argmax(np.linalg.norm(face, axis=1)))
		# as far out as the face is high: it leans over by 45 degrees
		t[j][0] = t[j][0] + face[j] / np.linalg.norm(t[j][2] - t[j][1])
		self.assertEqual(shaded(), ["each face lies the way it is shaded"])

	def test_a_face_turned_inside_out(self):
		turned = lambda: [what for what, good, _ in check.CHECKS["turned"](self.ship) if not good]
		self.assertEqual(turned(), [])
		k = next(n["mesh"] for n in self.model.nodes if n["name"] == "house")
		t = next(t for t, m in self.model.meshes[k] if m == "house")
		j = int(np.argmax(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)))
		t[j] = t[j][::-1].copy()
		self.assertEqual(turned(), ["faces that meet are turned alike"])

	def test_a_face_turned_inside_out_in_a_flat_wall(self):
		# one whose neighbours all lie in its own plane
		k = next(n["mesh"] for n in self.model.nodes if n["name"] == "decks")
		t = next(t for t, m in self.model.meshes[k] if m == "deck")
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		size = np.linalg.norm(face, axis=1)
		corners = np.round(t * 2e3).astype(int).tolist()
		beside = collections.defaultdict(set)
		for j, corner in enumerate(corners):
			for a, b in ((0, 1), (1, 2), (2, 0)):
				beside[frozenset((tuple(corner[a]), tuple(corner[b])))].add(j)
		near = collections.defaultdict(set)
		for faces in beside.values():
			for j in faces if len(faces) == 2 else ():
				near[j] |= faces - {j}
		j = next(j for j in np.argsort(-size) if len(near[j]) == 3 and all(face[j] @ face[i] > 0.9999 * size[j] * size[i] and size[i] > 0.01 for i in near[j]))
		t[j] = t[j][::-1].copy()
		self.assertEqual([what for what, good, _ in check.CHECKS["turned"](self.ship) if not good], ["faces that meet are turned alike"])

	def test_a_place_off_its_sheet(self):
		k = next(k for k, (_, m) in enumerate(self.model.meshes[0]) if m in check.SHEETS)
		self.model.uvs[0][k][0, 0, 0] = 1.2
		self.assertIn("sheets' places within them", self.rows())


class Whole(unittest.TestCase):
	def test_the_ship_passes_every_check_the_others_break(self):
		for name in ("nodes", "mesh", "shading", "turned", "sizes", "muzzles", "arrays", "cells", "regions", "below"):
			with self.subTest(name):
				self.assertEqual([(w, t) for w, good, t in check.CHECKS[name](check.ship(MODEL, copy.deepcopy(POINTS))) if not good], [])


if __name__ == "__main__":
	given = sys.argv[1:3]
	if len(given) == 2:
		MODEL, POINTS = verify.Model(given[0]), json.loads(Path(given[1]).read_text())
	else:
		print("no model given: only the facts, the helpers, the sheets and the marks' paint are tested")
	suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case) for case in ((Facts, Helpers, Sheets, Marks, Whole, Broken, Mesh) if MODEL else (Facts, Helpers, Sheets, Marks)))
	sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
