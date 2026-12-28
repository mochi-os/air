# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every check in check.py passes on the built model and fails on one broken in
# the way it is there to catch: the model's own triangles and points file, each
# changed in memory. The build is not in git, so its path is given.
#
# usage: python3 -I test_check.py MODEL.glb POINTS.json
import contextlib, copy, importlib.util, json, math, os, re, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # its small sums run slower shared out

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import aft  # noqa: E402
import atlas  # noqa: E402
import build  # noqa: E402
import check  # noqa: E402
import fewer  # noqa: E402
import fore  # noqa: E402
import foredeck  # noqa: E402
import houses  # noqa: E402
import landmarks  # noqa: E402
import lost  # noqa: E402
import masts  # noqa: E402
import model as verify  # noqa: E402
import paint  # noqa: E402
import points  # noqa: E402
import shape  # noqa: E402
import ship  # noqa: E402
import thin  # noqa: E402
from test_verify import guess_counts  # noqa: E402

MODEL, POINTS, SURFACES = None, None, None
# Marks that only tie the cameras
UNJUDGED = ()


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
		listed = {e["id"]: e for e in json.loads((HERE / "references.json").read_text())["references"]}
		text = (HERE / "facts.json").read_text()
		cited = set(re.findall(r"class-\d+", text)) | {q["source"] for q in check.FACTS["overall"].values() if "source" in q}
		self.assertGreater(len(cited), 10)
		self.assertEqual(sorted(cited - set(listed)), [])
		# the bare numbers of "class-013, 016 and 022"
		more = {n for list_ in re.findall(r"class-\d+((?:(?:, | and |, and )\d{3}(?!\d|\.\d))+)", text) for n in re.findall(r"\d+", list_)}
		self.assertEqual(sorted(more - {i.split("-")[-1] for i in listed}), [])
		photos = json.loads((HERE / "photos.json").read_text())["photos"]
		self.assertEqual([k for k, p in photos.items() if k not in listed or p["file"] != listed[k]["file"] or p["use"] != listed[k]["use"]], [])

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

	def test_the_largest_piece(self):
		big = np.array([[[0, 0, 0], [4, 0, 0], [0, 0, 4]], [[4, 0, 0], [4, 0, 4], [0, 0, 4]]], float)
		small = np.array([[[9, 0, 0], [10, 0, 0], [9, 0, 1]]], float)
		np.testing.assert_array_equal(check.largest(np.concatenate([small, big])), big)

	def test_bearings(self):
		np.testing.assert_allclose(check.compass(90), [0, 0, -1], atol=1e-12)   # positive to port


class Outlines(unittest.TestCase):
	# Boxes as (x from, x to, z from, z to), cut level: their sides as segments
	def cut(self, *boxes):
		corners = lambda a, b, c, d: [(a, c), (b, c), (b, d), (a, d)]
		return np.array([[p, q] for box in boxes for p, q in zip(corners(*box), corners(*box)[1:] + corners(*box)[:1])], float)

	def test_each_side_is_her_own(self):
		(outline,) = points.outlines(self.cut((0, 10, -2, 2), (4, 6, -5, -2)), 0, 10)
		z = [z for _, z in outline]
		self.assertAlmostEqual(max(z), 2)
		self.assertAlmostEqual(min(z), -5)

	def test_a_side_with_a_hole_is_as_wide_as_the_other(self):
		side = np.array([[[0, 3], [10, 3]], [[0, -3], [4, -3]], [[5, -3], [10, -3]]], float)
		(outline,) = points.outlines(side, 0, 10)
		self.assertEqual({abs(z) for _, z in outline}, {3.0})
		self.assertEqual({x for x, _ in outline}, {0, 10})


class Joins(unittest.TestCase):
	def test_her_sides_leave_no_slit(self):
		# Where two pieces of her side meet along a line, both turn at the same places on it: one that runs straight
		# past a corner of the other leaves a slit a few millimetres wide, which shows the sky
		mesh, once = ship.sides(), {}
		at = np.round(np.array(mesh.points, float), 6)
		for f in mesh.faces:
			for a, b in zip(f, f[1:] + f[:1]):
				k = tuple(sorted((tuple(at[a]), tuple(at[b]))))
				once[k] = k not in once
		free = np.array([k for k, v in once.items() if v])
		top = np.array([(x, *ship.edge(x)) for x in sum(ship.stations(), [])])
		hull = np.concatenate([np.stack([t[:-1], t[1:]], 1) for t in (top, top * (1, 1, -1))])
		for name, height in (("the hull's edge", lambda x: ship.KNUCKLE(x)[0]), ("the bulwark's foot", lambda x: ship.S["bulwark"]["foot"]), ("the hangar's roof", lambda x: ship.L["after"]["roof"])):
			wide, on = [], lambda e: all(abs(y - height(x)) < 1e-5 for x, y, _ in e)
			for i in np.nonzero([on(e) for e in free])[0]:
				others = np.concatenate([np.delete(free, i, 0), hull])
				a, d = others[:, 0], others[:, 1] - others[:, 0]
				q = free[i, 0] + (free[i, 1] - free[i, 0]) * np.linspace(0, 1, 21)[:, None, None]
				along = np.clip(((q - a) * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
				gap = np.linalg.norm(a + d * along[..., None] - q, axis=2).min(1)
				if gap.max() < 0.05:   # what meets nothing has no join to judge
					wide.append((round(gap.max() * 1000, 2), q[gap.argmax(), 0].round(2).tolist()))
			with self.subTest(name):
				self.assertGreater(sum(map(on, once)), 20)   # those both pieces share, corner for corner, too
				self.assertEqual([w for w in sorted(wide)[::-1] if w[0] > 1], [], "millimetres, and where")

	def test_the_breakwater_shows_no_fold(self):
		# Each length of it is one flat plate: with a corner out of the others' plane, light and shade part along its diagonal
		mesh = foredeck.breakwater()
		at = np.array(mesh.points, float)
		way = [shape.unit(np.cross(at[f[1]] - at[f[0]], at[f[2]] - at[f[0]])) for f in mesh.faces[:6]]
		turned = [round(math.degrees(math.acos(min(1, a @ b))), 2) for a, b in zip(way[::2], way[1::2])]
		self.assertLess(max(turned), 0.2, turned)

	def test_no_fitting_stands_in_anothers_place(self):
		# One thing read in two photos and entered in two lists is built twice, a hand's breadth apart. Each fitting is
		# made under a mark its mirrored twin keeps, and no two of a kind share the box that holds them
		said, within = [], []

		def marked(kind, make):
			def made(*given, **named):
				if within:
					return make(*given, **named)
				within.append(kind)
				try:
					mesh = make(*given, **named)
				finally:
					within.pop()
				said.append((kind.strip("_"), [v for v in given if isinstance(v, (str, int, float))]))
				return shape.Mesh().add(mesh.points, mesh.faces, [f"{p}#{len(said) - 1}" for p in mesh.paints], list(mesh.smooth))
			return made

		boxes = []
		with contextlib.ExitStack() as held:
			for module in (masts, houses, foredeck, fore, aft):
				for name in ("louvre", "door", "framed", "ladder", "lamp", "locker", "camera_ball", "pan_camera", "whip", "mushroom"):
					if hasattr(module, name):
						held.enter_context(mock.patch.object(module, name, marked(name, getattr(module, name))))
			for kinds in {id(m.KINDS): m.KINDS for m in (houses, aft)}.values():
				held.enter_context(mock.patch.dict(kinds, {k: marked(k, v) for k, v in kinds.items()}))
			for module in (masts, houses, foredeck, fore, aft):
				mesh = module.fixed()
				at, faces = np.array(mesh.points, float), {}
				for f, p in zip(mesh.faces, mesh.paints):
					if "#" in p:
						faces.setdefault(int(p.split("#")[1]), []).append(at[list(f)])
				for n, corners in faces.items():
					z = np.array([c[:, 2].mean() for c in corners])
					for side in (1, -1) if np.abs(z).min() > 0.25 else (0,):
						c = [c for c, w in zip(corners, z) if w * side >= 0]
						if c:
							boxes.append((n, np.concatenate(c).min(0) - 0.02, np.concatenate(c).max(0) + 0.02))
		self.assertGreater(len(boxes), 250)
		twice = []
		for i, (n, low, high) in enumerate(boxes):
			for m, floor, top in boxes[i + 1 :]:
				shared = np.minimum(high, top) - np.maximum(low, floor)
				if n != m and said[n][0] == said[m][0] and (shared > 0).all() and shared.prod() > 0.15 * min((high - low).prod(), (top - floor).prod()):
					twice.append((said[n], said[m], ((np.maximum(low, floor) + np.minimum(high, top)) / 2).round(2).tolist()))
		self.assertEqual(twice, [])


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

	def test_occlusion_lent_past_the_bake(self):
		soup = self.strip()
		middle, index, _ = atlas.raster(soup, "hull", 32)
		index = atlas.grown(index)
		baked = np.where(middle >= 0, 200, 0).astype(np.uint8)
		self.assertEqual(set(atlas.lent(soup, index, middle, baked)[index >= 0].tolist()), {200})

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

	def test_paint_drawn_small_keeps_its_colour(self):
		# a black plate alone on a sheet of 256, drawn at a sixteenth: no grey comes in from the bare sheet round it
		soup = atlas.Soup()
		a, b, c, d = (np.array(p) / 256 for p in ((70, 70), (190, 70), (190, 190), (70, 190)))
		soup.uv, soup.wears, soup.island = np.array([[a, b, c], [a, c, d]]), ["hull", "hull"], np.array([0, 0])
		soup.places = np.array([[[0, 2, 0], [1, 2, 0], [1, 1, 0]], [[0, 2, 0], [1, 1, 0], [0, 1, 0]]], float)
		soup.normals = np.tile([0.0, 0, 1], (2, 3, 1))
		soup.node, soup.paint = ["fittings"] * 2, ["black"] * 2
		colour = build.painted(soup, "hull", 256, 100.0, None, np.ones(1))[0].astype(float)
		small = colour.reshape(16, 16, 16, 16, 3).mean((1, 3))
		self.assertLess(np.abs(small[4:12, 4:12] - colour[100:160, 100:160].mean((0, 1))).max(), 6)

	def test_dust_fades_over_a_dome(self):
		# from upright to level at one place, a degree at a time: no line where the dust begins
		lean = np.radians(np.arange(91))
		normal = np.stack([np.cos(lean), np.sin(lean), 0 * lean], 1)
		n = len(lean)
		colour = paint.paint(np.tile([[3.0, 20.0, 1.0]], (n, 1)), normal, np.zeros(n, int), ["satellite"], np.zeros(n, int), ["fittings"], np.ones(n, np.float32), np.full(n, 0.01))[0].mean(1)
		self.assertGreater(1 - colour[-1] / colour[0], 0.02)   # the top is dusty
		self.assertLess(np.abs(np.diff(colour)).max() / colour[0], 0.01)

	def test_which_sides_shade_as_a_curve(self):
		of = lambda outline: sum(shape.arcs(outline))
		self.assertEqual(of(shape.rectangle(-1, -1, 1, 1, 0.3, 4)), 20)
		self.assertEqual(of(shape.ellipse(1, 1, 24)), 24)
		self.assertEqual(of(shape.rectangle(-1, -1, 1, 1)), 0)
		self.assertEqual(of(shape.ellipse(1, 1, 8)), 0)   # an octagon is one
		self.assertEqual(of([(-2, 3), (-3, 0), (-3, -3), (3, -3), (3, 0), (2, 3)]), 0)   # and so is a house's front
		plate = shape.Face((0, 0, 0), (1, 0, 0)).slab(shape.rectangle(-1, -1, 1, 1, 0.3, 4))
		self.assertEqual(plate.smooth, [True] * 20 + [False] * 2)


class Broken(unittest.TestCase):
	# Each case: the check, what to break, and the words of the rows that must then fail
	def setUp(self):
		self.ship = check.Ship(MODEL, copy.deepcopy(POINTS), SURFACES)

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

	def test_a_joint_left_out(self):
		del self.ship.points["joints"]["hangar_leaf_2"]
		self.breaks("nodes", "joints named")

	def test_a_hinge_moved(self):
		for group in ("mounts", "directors"):
			with self.subTest(group):
				self.setUp()
				self.ship.points[group][0]["trunnion"][1] += 0.05
				self.breaks("nodes", f"{self.ship.points[group][0]['name']}: hinges")

	def test_a_joint_off_its_rest(self):
		self.ship.points["joints"]["radar_search_turn"]["keys"] = [[0, 0.5], [1, 6.5]]
		self.breaks("nodes", "keys rest")

	def test_a_face_flush_over_another(self):
		# a patch laid over the largest face of her decks: 5 mm over it, and then in its own plane
		model = self.ship.model
		i = model.nodes[model.index["decks"]]["mesh"]
		faces = np.concatenate([t for t, _ in model.meshes[i]])
		size = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
		face, way = faces[np.argmax(size[:, 1])], shape.unit(size[np.argmax(size[:, 1])])
		for height, fails in ((0.005, False), (0.0, True)):
			with self.subTest(height):
				self.ship.model = copy.copy(model)
				patch = (face.mean(0) + (face - face.mean(0)) * 0.5 + way * height)[None]
				self.ship.model.meshes = [m + [(patch, "deck")] if k == i else m for k, m in enumerate(model.meshes)]
				self.ship.model.uvs = [u + [None] if k == i else u for k, u in enumerate(model.uvs)]
				self.assertEqual(bool(self.failing("flush")), fails)

	def test_a_face_laid_twice(self):
		# one of her house's own faces again, its corners named from another one
		model = self.ship.model
		i = model.nodes[model.index["house"]]["mesh"]
		faces = np.concatenate([t for t, _ in model.meshes[i]])
		size = np.linalg.norm(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), axis=1) / 2
		face = faces[np.argmin(np.abs(size - 0.05))]
		self.ship.model = copy.copy(model)
		self.ship.model.meshes = [m + [(np.roll(face, 1, 0)[None], "grey")] if k == i else m for k, m in enumerate(model.meshes)]
		self.ship.model.uvs = [u + [None] if k == i else u for k, u in enumerate(model.uvs)]
		self.breaks("flush", "laid twice")

	def test_a_corner_part_way_along_an_edge(self):
		# faces of her house cut in two across the middle of a side, the plate beside each left whole
		faces, cut, left = self.ship.parts["house"], {}, set()
		beside = {(faces[t, k].tobytes(), faces[t, (k + 1) % 3].tobytes()): t for t in range(len(faces)) for k in range(3)}
		long = np.linalg.norm(faces - np.roll(faces, -1, 1), axis=2)
		for t, k in np.argwhere(long > 0.3).tolist():
			a, b, c = np.roll(faces[t], -k, 0)
			other = beside.get((b.tobytes(), a.tobytes()))
			if other is None or t in cut or t in left or other in cut:
				continue
			cut[t] = [(a, (a + b) / 2, c), ((a + b) / 2, b, c)]
			left.add(other)
			if len(cut) > check.SEAMS:
				break
		self.assertGreater(len(cut), check.SEAMS)
		self.ship.parts["house"] = np.concatenate([np.delete(faces, list(cut), 0), *map(np.array, cut.values())])
		self.breaks("seams", "corner to corner")

	def test_a_plate_that_ends_on_a_face(self):
		# plates stood behind her house's largest faces, a side of each across the middle of its face
		faces = self.ship.parts["house"]
		way = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
		plates = []
		for t in np.argsort(-np.linalg.norm(way, axis=1), kind="stable")[:40]:
			middle, normal = faces[t].mean(0), way[t] / np.linalg.norm(way[t])
			a, b = middle + (faces[t, 0] - middle) / 2, middle + (faces[t, 1] - middle) / 2
			plates.append((a, b, middle - 0.3 * normal))
		self.assertGreater(sum(np.linalg.norm(p[0] - p[1]) for p in plates), 2 * check.ENDS)
		self.ship.parts["house"] = np.concatenate([faces, np.array(plates, faces.dtype)])
		self.breaks("ends", "end behind the faces")

	def test_a_hidden_part_that_is_not_there(self):
		self.ship.points["hidden"] = ["lids", "cap"]
		self.breaks("nodes", "what the game hides")

	def test_a_hidden_part_left_out(self):
		self.ship.points["hidden"] = ["lids"]
		self.breaks("nodes", "what the game hides")

	def test_a_radar_off_its_middle(self):
		next(r for r in self.ship.points["radars"] if r["name"] == "radar_search")["centre"][0] += 0.2
		self.breaks("nodes", "turns about its own middle")

	def test_a_metal_that_strays(self):
		for name, picture in self.ship.surfaces.items():
			spoilt = np.random.default_rng(4).integers(-8, 9, picture.shape[:2])
			self.ship.surfaces = {**self.ship.surfaces, name: np.dstack([picture[..., :2], np.clip(picture[..., 2] + spoilt, 0, 255)])}
		self.breaks("paint", "one metalness")

	def test_a_size(self):
		for node, axis, words in (("propeller_starboard_turn", 1, "draught"), ("gun_elevation", 0, "gun's muzzle"), ("radar_search_turn", 1, "search radar's top"), ("house", 1, "mast's corners"), ("radar_sampson_turn", 1, "Sampson's ball, top")):
			with self.subTest(words):
				self.setUp()
				self.move(node, np.eye(3)[axis] * (0.3 if node in ("propeller_starboard_turn", "radar_search_turn") else 0.15))
				self.breaks("sizes", words)

	def test_a_longer_hull(self):
		self.move("hull", (0.8, 0, 0), lambda t: (t[..., 0] > 60).all(1))
		self.breaks("sizes", "length overall")

	def test_a_bow_unlike_the_photos(self):
		dome = lambda t: (t[..., 0].min(1) > 60) & (t[..., 1].max(1) < -3.4)
		for photo, shift in (("class-037", (0.3, 0, 0)), ("class-040", (-0.4, 0, 0)), ("class-043", (0, -0.4, 0))):
			with self.subTest(photo):
				self.setUp()
				self.move("hull", shift, dome)
				self.breaks("bow", f"outline in {photo}")
		self.setUp()
		self.ship.parts["hull"] = np.where(dome(self.ship.parts["hull"])[:, None, None], self.ship.parts["hull"] * (1, 1, 1.4), self.ship.parts["hull"])
		self.breaks("bow", "outline in class-038")

	def test_a_dome_stuck_on(self):
		self.ship.parts["appendages"] = np.concatenate([self.ship.parts["appendages"], self.ship.parts["hull"][self.ship.parts["hull"][..., 1].max(1) < -6]])
		self.breaks("bow", "one skin")

	def test_a_wider_ship(self):
		for node in ("hull", "house"):
			self.ship.parts[node] = self.ship.parts[node] * (1, 1, 1.03)
		self.breaks("sizes", "beam")

	def test_a_wider_dome(self):
		self.ship.parts["radar_sampson_turn"] = self.ship.parts["radar_sampson_turn"] * (1, 1, 1.05)
		self.breaks("sizes", "Sampson's ball, breadth")

	def test_decks(self):
		for name, low, high in (("flight deck", 6.2, 6.9), ("foredeck", 8.0, 8.8)):
			with self.subTest(name):
				self.setUp()
				for node in ("decks", "house"):
					self.move(node, (0, 0.2, 0), lambda t: ((t[..., 1] > low) & (t[..., 1] < high)).all(1))
				self.breaks("sizes", name)

	def test_a_mount_moved(self):
		for name in ("cannon", "machine_gun"):
			with self.subTest(name):
				self.setUp()
				next(m for m in self.ship.points["mounts"] if m["name"] == name + "_port")["pivot"][2] += 0.1
				self.breaks("sizes", f"{name} port")

	def test_a_landmark_off_the_plating(self):
		found, parts = landmarks.landmarks(), dict(self.ship.parts)
		self.assertEqual(landmarks.lost(parts, found), [])
		parts["house"] = parts["house"] - (0, 0.4, 0)
		self.assertIn("box_top_fore_starboard", [n for n, _ in landmarks.lost(parts, found)])

	def test_a_deck_that_floods_lower(self):
		self.ship.points["hull"]["tight"][3][1] -= 0.1
		self.breaks("sizes", "keeps water out")

	def test_a_waterline(self):
		self.ship.points["hull"]["waterline"]["half"][8][1] += 0.1
		self.breaks("sizes", "waterline")

	def test_a_cell_lost(self):
		for k, words in ((0, "after cells"), (-1, "forward cells")):
			with self.subTest(words):
				self.setUp()
				self.ship.points["cells"].pop(k)
				self.breaks("sizes", words)

	def test_a_muzzle_inside_its_barrel(self):
		self.only("gun")
		self.ship.points["mounts"][0]["muzzles"][0][0] -= 0.4
		self.breaks("muzzles", "barrels' ends")

	def test_a_muzzle_off_its_barrel(self):
		self.only("machine_gun_port")
		self.ship.points["mounts"][0]["muzzles"][0][1] += 0.3
		self.breaks("muzzles", "barrels' ends")

	def test_an_elevation_turning_the_wrong_way(self):
		self.only("cannon_starboard")
		joint = self.ship.points["joints"]["cannon_starboard_elevation"]
		joint["axis"] = [-a for a in joint["axis"]]
		self.breaks("muzzles", "follow the joints")

	def test_a_locker_a_mount_turns_into(self):
		# the lockers behind the Phalanxes brought 0.3 m nearer them
		self.only("cannon_port")
		self.ship.points.update(directors=[], radars=[])
		self.assertEqual(self.failing("turns"), [])
		self.move("fittings", (0, 0, -0.3), lambda t: ((np.abs(t[..., 0] + 7) < 0.96) & (t[..., 1] < 11.31) & (t[..., 1] > 9) & (t[..., 2] > -7.7) & (t[..., 2] < -7.0)).all(1))
		self.breaks("turns", "cannon_port: turns clear")

	def test_a_barrel_laid_through_the_rail(self):
		self.only("machine_gun_port")
		self.ship.points.update(directors=[], radars=[])
		self.assertEqual(self.failing("turns"), [])
		self.ship.points["mounts"][0]["clear"] = [[b, -15] for b, _ in self.ship.points["mounts"][0]["clear"]]
		self.breaks("turns", "machine_gun_port: turns clear")

	def test_a_mount_tilting_into_its_own_ring(self):
		# the ring the Phalanx turns on stood 0.09 m higher: the magazine and its belt swing down into it
		self.only("cannon_port")
		self.ship.points.update(directors=[], radars=[])
		self.assertEqual(self.failing("turns"), [])
		self.move("cannon_port_train", (0, 0.09, 0), lambda t: ((t[..., 1] < 11.14) & (np.hypot(t[..., 0] + 7, t[..., 2] + 8.9) < 0.87)).all(1))
		self.breaks("turns", "cannon_port: tilts clear")

	def test_a_line_free_from_the_muzzle_alone(self):
		# the line the 30 mm gun had before its barrel was held clear too: free ahead of the muzzle, the barrel through the rail
		self.only("machine_gun_port")
		self.ship.points["directors"] = []
		self.ship.points["mounts"][0]["clear"] = [[65, -15.0]]
		self.breaks("clear", "free along every line")

	def test_a_line_of_fire_through_the_ship(self):
		self.only("gun")
		self.ship.points["directors"] = []
		m = self.ship.points["mounts"][0]
		m["clear"] = [[180 if b == 150 else b, e] for b, e in m["clear"] if b >= 140] + [[0, -5.0]]
		self.breaks("clear", "free along every line")

	def test_a_line_of_fire_held_too_high(self):
		self.only("gun")
		self.ship.points["directors"] = []
		m = self.ship.points["mounts"][0]
		m["clear"] = [[b, 25.0] for b, _ in m["clear"] if 60 <= b <= 100]
		self.breaks("clear", "held higher")

	def test_a_director_blinded(self):
		self.ship.points["mounts"] = []
		d = self.ship.points["directors"][0]
		d["clear"] = [[180, 0.0]]
		self.breaks("clear", "free along every line")

	def test_a_cell_off_its_lid(self):
		for pattern in ("sylver", "ceptor", "sylver_vent"):
			with self.subTest(pattern):
				self.setUp()
				next(c for c in self.ship.points["cells"] + self.ship.points["vents"] if c["pattern"] == pattern)["position"][1] += 0.1
				self.breaks("cells", f"{pattern}: each on its lid")

	def test_two_cells_together(self):
		for pattern in ("sylver", "ceptor"):
			with self.subTest(pattern):
				self.setUp()
				a, b = [c for c in self.ship.points["cells"] if c["pattern"] == pattern][:2]
				b["position"] = [a["position"][0] + 0.2, *a["position"][1:]]
				self.breaks("cells", f"{pattern}: no two together")

	def test_a_cell_shut_under_its_lid(self):
		# a plate across one of them, by turns just under its lid and a metre short of its foot; then a wall gone
		decks = self.ship.parts["decks"]
		for pattern, short in (("sylver", 4.0), ("ceptor", 1.6), ("sylver_vent", 4.0)):
			c = next(c for c in self.ship.points["cells"] + self.ship.points["vents"] if c["pattern"] == pattern)
			p, way = np.array(c["position"]), np.array(c.get("direction", (0, 1, 0)))
			for down in (0.1, short):
				with self.subTest(pattern, down=down):
					at = p - way * down
					self.ship.parts["decks"] = np.concatenate([decks, [[at + (-0.2, 0, -0.1), at + (0, 0, 0.2), at + (0.2, 0, -0.1)]]])
					self.breaks("cells", f"{pattern}: open to its foot")
			self.ship.parts["decks"] = decks
			with self.subTest(pattern, wall="gone"):
				fittings = self.ship.parts["fittings"]
				inside = (np.abs(fittings.mean(1) - p) < (1.3, 9, 0.5)).all(1) & (fittings[..., 1].min(1) < p[1] - 1.5) & (fittings[..., 0].mean(1) > p[0])
				self.assertTrue(inside.any())
				self.ship.parts["fittings"] = fittings[~inside]
				self.breaks("cells", f"{pattern}: walled")
				self.ship.parts["fittings"] = fittings

	def test_a_copied_lid_out_of_place(self):
		for pattern in ("sylver", "ceptor", "sylver_vent"):
			with self.subTest(pattern):
				self.setUp()
				self.ship.points["lids"][pattern]["middle"][1] += 0.1
				self.breaks("cells", f"{pattern}: the copy")

	def test_a_lid_opening_into_the_ship(self):
		house = self.ship.parts["house"]
		for pattern, height in (("sylver", 0.4), ("sylver_vent", 0.12)):   # (a Sea Ceptor's cover has no hinge)
			with self.subTest(pattern):
				c = next(c for c in self.ship.points["cells"] + self.ship.points["vents"] if c["pattern"] == pattern)
				wall = np.array(c["position"]) + (0, height, 0)
				self.ship.parts["house"] = np.concatenate([house, [[wall + (-3, 0, -2), wall + (3, 0, -2), wall + (0, 0, 4)]]])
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
		self.ship.points["hull"]["screws"]["lateral"] = [-4.1, 4.1]
		self.breaks("below", "as far out as the points file's screws")

	def test_a_shaft_that_swings(self):
		# its axis to three decimals, which puts the shaft's far end 11 mm out
		j = self.ship.points["joints"]["propeller_port_turn"]
		j["axis"] = [round(v, 3) for v in j["axis"]]
		self.breaks("below", "propeller_port_turn: its shaft lies on its axis")

	def test_a_propeller_rate_with_a_sign(self):
		self.ship.points["joints"]["propeller_port_turn"]["rate"] *= -1
		self.breaks("below", "propeller_port_turn: a rate")

	def test_a_rudder_turning_the_wrong_way(self):
		self.ship.points["joints"]["rudder_port"]["axis"] = [0, 1, 0]
		self.breaks("below", "rudder_port: turned the way")

	def test_a_fin_turning_the_wrong_way(self):
		j = self.ship.points["joints"]["stabiliser_middle_port"]
		j["axis"] = [-a for a in j["axis"]]
		self.breaks("below", "stabiliser_middle_port: turned the way")

	def test_a_fin_adrift(self):
		self.move("stabiliser_middle_starboard", (0, -0.4, 0.4))
		self.breaks("below", "stabiliser_middle_starboard: hangs close")

	def test_a_rudder_without_a_pace(self):
		del self.ship.points["joints"]["rudder_starboard"]["pace"]
		self.breaks("below", "rudder_starboard: a pace")

	def test_a_bracket_off_its_shaft(self):
		self.move("appendages", (0, 0, 0.1), lambda t: (np.abs(t[..., 0].mean(1) + 51.4) < 1.2) & (t[..., 2].mean(1) > 0))
		self.breaks("below", "propeller_starboard_turn: its shaft in the middle of its brackets")

	def test_a_decoy_tube_off_its_launcher(self):
		for t in next(t for t in self.ship.points["launchers"] if t["name"] == "decoy_port")["tubes"]:
			t["position"][1] += 0.5
		self.breaks("cells", "decoy_port: tubes")

	def test_a_decoy_firing_into_the_ship(self):
		for t in next(t for t in self.ship.points["launchers"] if t["name"] == "decoy_starboard")["tubes"]:
			t["direction"][2] *= -1
		self.breaks("cells", "decoy_starboard: tubes")

	def test_a_floating_decoy_tube_unnamed(self):
		next(t for t in self.ship.points["launchers"] if t["name"] == "float_port")["tubes"].pop()
		self.breaks("cells", "float_port: tubes")

	def test_a_floating_decoy_dropped_on_deck(self):
		for t in next(t for t in self.ship.points["launchers"] if t["name"] == "float_starboard")["tubes"]:
			t["direction"][2] *= -1
		self.breaks("cells", "float_starboard: tubes")

	def test_a_hangar_door_left_down(self):
		j = self.ship.points["joints"]["hangar_door"]
		j["keys"] = [[k, v * 0.5] for k, v in j["keys"]]
		self.breaks("hangar", "its opening free")

	def test_a_region_upside_down(self):
		p = self.ship.points["regions"][2]["prisms"][0]
		p["bottom"], p["top"] = p["top"], p["bottom"]
		self.breaks("regions", "top over its bottom")

	def test_a_hangar_door_folding_outward(self):
		for n in check.LEAVES:
			j = self.ship.points["joints"][n]
			j["keys"] = [[k, v * 0.4] for k, v in j["keys"]]
		self.breaks("hangar", "its opening free")

	def test_a_hangar_door_meeting_its_roof(self):
		y = check.L["hangar"]["ceiling"]
		roof = lambda t: (t[..., 0] < -44).any(1) & (np.abs(t[..., 1] - y) < 0.1).all(1)
		self.assertTrue(roof(self.ship.parts["house"]).any())
		self.move("house", (0, -0.45, 0), roof)
		self.breaks("hangar", "folds clear")

	def test_a_region_in_the_open_air(self):
		p = next(r for r in self.ship.points["regions"] if r["name"] == "engine_after")["prisms"][-1]
		p["outline"] = [[x, z + 2 * (z > 0)] for x, z in p["outline"]]   # one side alone, as a side read off the other's would be
		self.breaks("regions", "no region over")

	def test_regions_crossing(self):
		p = next(p for r in self.ship.points["regions"] for p in r["prisms"] if p["top"] - p["bottom"] > 1.5)
		p["outline"] = [[x - 6, z] for x, z in p["outline"]]   # the bow's, moved aft into the gun's
		self.breaks("regions", "regions apart")

	def test_a_region_lost(self):
		i = next(i for i, r in enumerate(self.ship.points["regions"]) if "hangar" in r["holds"])
		self.ship.points["regions"].pop(i)
		found = self.failing("regions")
		self.assertIn("her plating within them", found)
		self.assertIn("everything held, and once", found)

	def test_a_thing_held_by_two(self):
		regions = self.ship.points["regions"]
		regions[0]["holds"].append(next(r for r in regions[1:] if r["holds"])["holds"][0])
		self.breaks("regions", "held, and once")

	def test_a_thing_outside_its_region(self):
		self.ship.points["mounts"][0]["pivot"][0] += 15
		self.breaks("regions", "inside the region")

	def test_a_radar_sharing_its_region(self):
		r = next(r for r in self.ship.points["regions"] if any(h.startswith("director_") for h in r["holds"]))
		r["holds"].append("steering")
		self.breaks("regions", "alone in its region")


class Mesh(unittest.TestCase):
	def setUp(self):
		self.model = copy.copy(MODEL)
		self.model.meshes, self.model.normals = copy.deepcopy(MODEL.meshes), copy.deepcopy(MODEL.normals)
		self.model.uvs = copy.deepcopy(MODEL.uvs)
		self.ship = check.Ship(self.model, POINTS)

	def rows(self):
		return [what for what, good, _ in check.check_mesh(self.ship) if not good]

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

	def test_bows_shaded_by_their_facets(self):
		# a patch of plating forward to starboard takes a normal turned 12 degrees fore and aft
		i, turn = self.model.index["hull"], math.radians(12)
		for k, (t, m) in enumerate(self.model.meshes[i]):
			middle, n = t.mean(1), self.model.normals[i][k]
			near = (np.abs(middle - [70, 7, 2.6]) < [1, 1, 1.5]).all(1) & (n[:, 0, 2] > 0.5)
			n[near] = n[near] @ np.array([[math.cos(turn), 0, -math.sin(turn)], [0, 1, 0], [math.sin(turn), 0, math.cos(turn)]])
			self.turned = getattr(self, "turned", 0) + int(near.sum())
		self.assertGreater(self.turned, 20)
		self.assertIn("bows shade as they curve", self.rows())

	def test_a_dome_shaded_by_its_facets(self):
		i, turned = self.model.index["hull"], 0
		for k, (t, _) in enumerate(self.model.meshes[i]):
			face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
			near = (np.abs(t.mean(1) - [62, -4.4, 0.3]) < [1, 0.6, 0.4]).all(1)
			self.model.normals[i][k][near] = (face / np.maximum(np.linalg.norm(face, axis=1), 1e-14)[:, None])[near][:, None]
			turned += int(near.sum())
		self.assertGreater(turned, 20)
		self.assertIn("her dome shades as it curves", [what for what, good, _ in check.check_bow(self.ship) if not good])

	def test_a_place_off_its_sheet(self):
		k = next(k for k, (_, m) in enumerate(self.model.meshes[0]) if m in check.SHEETS)
		self.model.uvs[0][k][0, 0, 0] = 1.2
		self.assertIn("sheets' places within them", self.rows())


def box(low, high):
	# Its twelve faces, wound outward
	c = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])], float)
	return np.array([c[[q[0], q[i], q[i + 1]]] for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)) for i in (1, 2)])


def made(**parts):
	# A soup of some nodes' faces, all of one paint: {node: (faces, parent, hinge)}
	soup = atlas.Soup()
	soup.nodes = {n: (parent, hinge) for n, (_, parent, hinge) in parts.items()}
	soup.places = np.concatenate([p for p, _, _ in parts.values()])
	soup.node = [n for n, (p, _, _) in parts.items() for _ in p]
	soup.paint, soup.wears, soup.smooth = (["grey"] * len(soup.node), ["house"] * len(soup.node), [False] * len(soup.node))
	flat = atlas.flats(soup)[0]
	soup.normals, soup.level = np.repeat(flat[:, None], 3, 1), list(flat)
	return soup


class Distant(unittest.TestCase):
	def far(self):
		spec = importlib.util.spec_from_file_location("type45_far", HERE / "far.py")
		far = importlib.util.module_from_spec(spec)
		with mock.patch.object(sys, "path", sys.path[:]):
			spec.loader.exec_module(far)
		return far

	def test_no_cell_is_drawn_inside(self):
		# what lies down her launch cells goes, all of it, and nothing else but what closes under a lid
		ship = check.Ship(MODEL, copy.deepcopy(POINTS), SURFACES)
		faces = np.concatenate([ship.parts[n] for n in ("fittings", "lids", "caps")])
		parts = {"positions": faces.reshape(-1, 3), "triangles": np.arange(3 * len(faces)).reshape(-1, 3)}
		left = self.far().shut(parts, ship.points)
		left = left["positions"][left["triangles"]]
		deep = lambda t: sum((((np.abs(t.mean(1) - c["position"]))[:, [0, 2]] < 1.3).all(1) & (t[..., 1].min(1) < c["position"][1] - 2) & (t[..., 1].max(1) < c["position"][1] + 0.1)).sum() for c in ship.points["cells"] + ship.points["vents"])
		self.assertGreater(deep(faces), 1000)
		self.assertEqual(deep(left), 0)
		self.assertEqual(len(left[left[..., 1].max(1) > 0]) > 0.9 * len(faces), True)
		# and with the lids gone, which the simplifier takes, no line from above falls past the sheets beneath
		far, points_ = self.far(), copy.deepcopy(ship.points)
		bare = ship.parts["fittings"]
		left = far.shut({"positions": bare.reshape(-1, 3), "triangles": np.arange(3 * len(bare)).reshape(-1, 3)}, points_)
		left = left["positions"][left["triangles"]]
		self.assertEqual(far.fallen(left, points_), [])
		self.assertEqual(len(far.fallen(left[:-8], points_)), len(points_["cells"] + points_["vents"]))

	def test_the_size_measured_in_the_game(self):
		far = self.far()
		with tempfile.TemporaryDirectory() as folder:
			far.SHIPPED = Path(folder) / "type45.json"
			plain = far.pixel()   # no file yet, then one not measured
			new = Path(folder) / "type45-new.json"
			new.write_text("{}")
			self.assertEqual(far.pixel(), plain)
			new.write_text(json.dumps({"stages": {"far": 7.0}}))
			self.assertAlmostEqual(far.pixel(), plain * far.ford.LIMIT / 7.0)
			far.SHIPPED.write_text(json.dumps({"stages": {"far": 5.0}}))
			self.assertAlmostEqual(far.pixel(), plain * far.ford.LIMIT / 5.0)


class Clean(unittest.TestCase):
	# The clean-up: what goes, what stays, and that a loss is noticed

	def test_a_pose_turns_a_part_about_its_hinge(self):
		soup = made(hull=(box((-1, -1, -1), (1, 0, 1)), None, (0, 0, 0)), gun_train=(box((2, 0, -1), (4, 1, 1)), "hull", (3, 0, 0)), gun_elevation=(box((3, 1, -0.1), (6, 1.2, 0.1)), "gun_train", (3, 1, 0)))
		joints = {"gun_train": {"motion": "rotate", "axis": [0, 1, 0], "keys": [[-150, -2.6], [150, 2.6]]}, "gun_elevation": {"motion": "rotate", "axis": [0, 0, 1], "keys": [[0, 0], [90, math.pi / 2]]}}
		out, node = thin.posed(soup, (90, 1.0, 0, ()), joints), np.array(soup.node)
		np.testing.assert_allclose(out[node == "hull"], soup.places[node == "hull"])
		# the barrel first lifted to stand on its hinge, then turned with the mount
		np.testing.assert_allclose(out[node == "gun_elevation"].reshape(-1, 3).max(0), (3.1, 4, 0.2), atol=1e-9)
		np.testing.assert_allclose(out[node == "gun_train"].reshape(-1, 3).min(0), (2, 0, -1), atol=1e-9)

	@unittest.skipUnless(shutil.which("blender"), "Blender measures")
	def test_a_wire_keeps_its_shape(self):
		# five-sided wires bending as her guard rails do: the simplifier alone moves them further than they may go
		faces, ways = [], []
		for n in range(12):
			turns = [2 * math.pi * j / 5 + 0.3 + 0.1 * n for j in range(5)]
			out = np.array([(0, math.cos(a), math.sin(a)) for a in turns])
			rings = [np.array((x, 3.0 * n, x * x / (2 * (300 + n)))) + 0.011 * out for x in 0.45 * np.arange(7)]
			for p, q in zip(rings, rings[1:]):
				for j in range(5):
					i = (j + 1) % 5
					faces += [(p[j], q[j], q[i]), (p[j], q[i], p[i])]
					ways += [(out[j], out[j], out[i]), (out[j], out[i], out[i])]
		faces, quiet = np.array(faces), {"tell": lambda *_, **__: None}
		soup = made(fittings=(faces, None, (0, 0, 0)))
		soup.paint, soup.normals = ["rail"] * len(faces), np.array(ways)
		self.assertEqual(fewer.joined(soup).max(), 11)
		whole = lambda s: fewer.strayed(faces, s.places, np.zeros(len(faces), int), np.zeros(len(s.node), int))[0]
		allowed = thin.FINE["rail"] * thin.WORST
		with mock.patch.object(thin, "WORST", 1e9):
			self.assertGreater(whole(thin.thinner(copy.deepcopy(soup), **quiet)), 1.1 * allowed)
		self.assertLessEqual(whole(thin.thinner(copy.deepcopy(soup), **quiet)), allowed)

	@unittest.skipUnless(shutil.which("blender"), "Blender measures")
	def test_fewer_triangles_for_the_same_shape(self):
		block = [q for q in box((0, 0, 0), (4, 1, 4))]   # cut along a grid, as the ship's large parts are
		for axis, stations in ((0, (1, 2, 3)), (2, (1, 2, 3))):
			for station in stations:
				block = [p for q in block for p in atlas.cut(q, axis, station)]
		block = np.array(block)
		tube = np.array([[[0, math.cos(a), math.sin(a)], [2, math.cos(a), math.sin(a)], [2, math.cos(b), math.sin(b)]] for a, b in ((k * math.pi / 8, (k + 1) * math.pi / 8) for k in range(16))]) + (0, 5, 0)
		soup = made(house=(np.concatenate([block, tube]), None, (0, 0, 0)))
		soup.paint = ["dark" if q[:, 1].min() == 1 and q[:, 0].max() <= 2 else "grey" for q in soup.places]
		out = thin.thinner(copy.deepcopy(soup), tell=lambda *_, **__: None)
		level = atlas.places_high(out) <= 1
		self.assertGreater(len(block), 90)
		self.assertLess(level.sum(), 24)
		self.assertEqual((~level).sum(), 16)   # each side of the tube stands out further than the shape may move
		self.assertEqual(len(out.node), len(out.level))
		size = lambda s, paint_: atlas.flats(s)[1][np.array(s.paint) == paint_].sum()
		for name in ("dark", "grey"):
			self.assertAlmostEqual(size(out, name), size(soup, name), 4)

	@unittest.skipUnless(shutil.which("blender"), "Blender looks")
	def test_what_never_shows_goes(self):
		# a box in a closed one; one under a cap that comes off, and a lid under another; and a plate a gun covers at rest
		soup = made(hull=(np.concatenate([box((-3, -3, -3), (3, 0, 3)), box((-1, -2, -1), (1, -1, 1)), box((5, 0, -0.5), (6, 1, 0.5)), box((9, -1, -0.5), (12, 0, 0.5))]), None, (0, 0, 0)),
			caps=(np.concatenate([box((4.9, -0.1, -0.6), (6.1, 1.1, 0.6)), box((14, 0, -0.5), (15, 1, 0.5))]), "hull", (0, 0, 0)), lids=(box((14.2, 0.2, -0.2), (14.8, 0.6, 0.2)), "hull", (0, 0, 0)), gun_train=(box((9, 0, -0.5), (12, 1, 0.5)), "hull", (9, 0, 0)))
		soup.places[24:36][soup.places[24:36] == 0] = 0.01   # (clear of the cap's foot)
		keep, lines = thin.seen(soup, tell=lambda *_, **__: None), np.array(soup.node)
		self.assertEqual((keep[:12].all(), keep[12:24].any(), keep[24:36].all(), keep[np.isin(lines, ("caps", "lids"))].all(), keep[lines == "gun_train"].sum() >= 10), (True, False, True, True, True))
		self.assertTrue(keep[36:48].all())

	@unittest.skipUnless(shutil.which("blender"), "Blender looks")
	def test_her_own_length_is_not_the_open_air(self):
		# a box at one end of a hollow as long as she is
		soup = made(hull=(np.concatenate([box((-75, 0, -9), (75, 9, 9)), box((-74, 4, -1), (-73, 6, 1))]), None, (0, 0, 0)))
		keep = thin.seen(soup, tell=lambda *_, **__: None)
		self.assertEqual((keep[:12].all(), keep[12:].any()), (True, False))

	@unittest.skipUnless(shutil.which("blender"), "Blender looks")
	def test_a_loss_is_noticed(self):
		rail = box((-5, 4, -2), (5, 4.03, -1.97))
		sheet = np.array([[[-4, 3, 0], [-1, 3, 0], [-1, 5, 0]], [[-4, 3, 0], [-1, 5, 0], [-4, 5, 0]]], float)   # seen from both its sides
		open_ = lambda t: t[t[:, :, 1].min(1) < t[:, :, 1].max()]   # a box without its lid
		pot, plate = open_(box((8.005, 0.3, 0.005), (9.995, 1, 1.995)))[:, ::-1], box((8.005, 0.6, 0.005), (9.995, 0.7, 1.995))
		plate = plate[plate[:, :, 1].max(1) < 0.65]   # it faces down across the pot: the game does not draw it from above
		floor = pot[:, :, 1].max(1) < 0.35
		hawse = np.concatenate([open_(box((8, 0, 0), (10, 1, 2))), plate, pot[~floor], pot[floor]])
		ship = np.concatenate([box((-5, 0, -2), (5, 3, 2)), rail, box((-1, 1, 1.99), (-0.5, 1.5, 2.05)), hawse, sheet, sheet[:, ::-1]])
		back = 36 + len(hawse) - 2
		turned = ship.copy()
		turned[7] = turned[7][::-1]
		for name, after, some in (("a hair off", ship + 0.001, False), ("no rail", np.delete(ship, range(12, 24), 0), True), ("no plate", np.delete(ship, range(24, 36), 0), True), ("a face turned over", turned, True), ("a sheet with one side", ship[:-2], True), ("its sides the other way about", np.concatenate([ship[:-4], sheet[:, ::-1], sheet]), False), ("no back to the hawse, behind a plate", np.delete(ship, (back, back + 1), 0), True)):
			with self.subTest(name):
				self.assertEqual(bool(lost.gathered(lost.compared(ship, after, 12))), some)

	@unittest.skipUnless(shutil.which("blender"), "Blender looks")
	def test_a_slit_is_noticed(self):
		# her waist's deck once stopped 30 mm short of the block behind it, all across her
		body = box((-5, 0, -2), (5, 3, 2))
		floor = body[body[:, :, 1].min(1) < 2.9]   # what is under the lid
		lid = lambda gap: np.array([[[a, 3, -2], [a, 3, 2], [b, 3, 2]] for a, b in ((-5, 0), (gap, 5))] + [[[a, 3, -2], [b, 3, 2], [b, 3, -2]] for a, b in ((-5, 0), (gap, 5))], float)
		for gap, some in ((0, False), (0.03, True)):
			with self.subTest(gap):
				ship = np.concatenate([floor, lid(gap)])
				gone, through = lost.looked(ship, ship, 12)
				self.assertEqual((len(lost.gathered(gone)), bool(lost.gathered(through[:, :3]))), (0, some))


class Whole(unittest.TestCase):
	def test_the_ship_passes_every_check_the_others_break(self):
		for name in ("nodes", "mesh", "sizes", "bow", "muzzles", "turns", "cells", "below", "hangar", "regions", "flush", "seams", "ends", "paint"):
			with self.subTest(name):
				self.assertEqual([(w, t) for w, good, t in check.CHECKS[name](check.Ship(MODEL, copy.deepcopy(POINTS), SURFACES)) if not good], [])


if __name__ == "__main__":
	given = sys.argv[1:3]
	if len(given) == 2:
		MODEL, POINTS, SURFACES = verify.Model(given[0]), json.loads(Path(given[1]).read_text()), check.surfaces(given[0])
	else:
		print("no model given: only the facts and the helpers are tested")
	suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case) for case in ((Facts, Helpers, Outlines, Joins, Sheets, Clean, Whole, Broken, Mesh, Distant) if MODEL else (Facts, Helpers, Outlines, Joins, Sheets, Clean)))
	sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
