# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every check in check.py passes on the built model and fails on one broken in the way it is there to catch: the model's own triangles and
# points file, each changed in memory. The build is not in git, so its path is given.
#
# usage: python3 -B test_check.py [MODEL.glb POINTS.json [CASE ...]]   (CASE: Facts, Whole, Broken, Mesh, Paint, Backs, or one test as Broken.test_regions; each may run by itself, at the same time as the others)
import collections
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]
import atlas  # noqa: E402
import build  # noqa: E402
import check  # noqa: E402
import model as verify  # noqa: E402
import numpy as np  # noqa: E402
import overlaps  # noqa: E402
import paint  # noqa: E402
import parted  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402
import shipcheck  # noqa: E402
from PIL import Image  # noqa: E402
from test_verify import guess_counts  # noqa: E402

MODEL, POINTS, PICTURES = None, None, None
check.LOOKS, check.HOLE = 12, 0.1   # fewer looks than check.py's own, some five times quicker: what is broken here is large


def blank(signs, texts):
	# the signs no text starts and ends on, facing the way they face
	bare = []
	for e in signs:
		corners, out = np.array(e["corners"]), np.array(e["out"], float)
		low, high, out = corners.min(0) - 0.1, corners.max(0) + 0.1, out / np.linalg.norm(out)
		for t in texts:
			foot, along, up = (np.array(t[n], float) for n in ("foot", "along", "up"))
			end = foot + along * t["pitch"] * len(t["text"]) + up * t["high"]
			if all(((low <= p) & (p <= high)).all() for p in (foot, end)) and np.cross(along, up) @ out > 0.9:
				break
		else:
			bare.append(e["name"])
	return bare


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

	def test_every_paint_has_a_colour_and_a_finish(self):
		layout = shape.load()
		worn = {p for m in shape.parts(layout) for p in m.paints}
		self.assertGreater(len(worn), 20)
		self.assertEqual(sorted(worn - set(layout["paint"]["colours"])), [], "worn, and without a colour")
		self.assertEqual(sorted(worn - set(paint.ROUGH) - set(atlas.PLAIN)), [], "worn, and without a finish")

	def test_every_paint_lies_with_one_family_on_its_sheet(self):
		worn = {p for m in shape.parts(shape.load()) for p in m.paints} - set(atlas.PLAIN)
		listed = [p for paints in atlas.FAMILIES for p in paints]
		self.assertEqual(sorted(worn - set(listed)), [], "worn, and in no family")
		self.assertEqual(sorted(p for p, k in collections.Counter(listed).items() if k > 1), [], "in two families")

	def test_no_face_is_dropped_for_want_of_a_limit(self):
		# her port side was left out of two builds: the hull's limits, one a face, were listed before the openings added faces to it
		mesh = shape.Mesh("hull", bend=16)
		mesh.strip(mesh.add([(0, 0, 0), (1, 0, 0), (2, 0, 0)]), mesh.add([(0, 1, 0), (1, 1, 0), (2, 1, 0)]), "red")
		shape.bent(mesh, shape.load()["hull"])
		with mock.patch.object(shape, "parts", lambda layout: [mesh]):
			self.assertEqual(len(atlas.gather(shape.load()).places), 4)
			mesh.face(mesh.add([(5, 0, 0), (6, 0, 0), (6, 1, 0)]), "grey")
			with self.assertRaises(ValueError):
				atlas.gather(shape.load())

	def test_a_twisted_plate_is_shaded_as_one(self):
		# her port walk's side was seen pleated in the viewer: a plate whose measured corners do not lie in one plane folded from corner to corner
		def plate(lift, **more):
			return {"name": "plate", "node": "", "paint": "grey", "caps": ["grey", "grey"], "rings": [[(0, 0, 0), (4, 0, 0), (4, 0, 3), (0, 0, 3)], [(0, 3, 0), (4, 3, 0), (4, 3, 3 + lift), (0, 3, 3)]], **more}
		made = shape.laid(plate(.3))
		self.assertGreater(sum(isinstance(p, shape.Eased) for p in made.paints), 8)
		edges = collections.Counter((a, b) for f in made.faces for a, b in zip(f, f[1:] + f[:1]))
		self.assertEqual([e for e in edges if edges[e] != edges.get(e[::-1], 0)], [], "an edge its neighbour does not share")
		worst = max(shape.warp([made.points[i] for i in f])[0] for f, p in zip(made.faces, made.paints) if isinstance(p, shape.Eased))
		self.assertLess(worst, shape.EASE)
		for flat in (plate(0), plate(3), plate(.3, folded=True)):   # flat, too steep to be a twist, and folded in the photos
			self.assertEqual(len(shape.laid(flat).faces), 6)
		# a fold of 1.7 degrees ran from corner to corner across the whole starboard wall of her after island, in plain sight
		def wall(size, lift):
			return {"name": "wall", "node": "", "paint": "grey", "caps": ["grey", "grey"], "rings": [[(0, 0, 0), (size, 0, 0), (size, 0, 3), (0, 0, 3)], [(0, size / 2, 0), (size, size / 2, 0), (size, size / 2, 3 + lift), (0, size / 2, 3)]]}
		for size, lift, cut in ((24, .32, True), (24, .05, False), (4, .05, False)):   # large and folded enough to show, too little to show, too small to show it
			made = shape.laid(wall(size, lift))
			self.assertEqual(any(isinstance(p, shape.Eased) for p in made.paints), cut, (size, lift, max(shape.warp([made.points[i] for i in f])[0] for f in made.faces if len(f) == 4)))

	def test_no_plate_folds_unlisted(self):
		# what is left folded stands behind her plating or under her overhangs, where no photo looks
		known = {"port_band": 1}
		layout = shape.load()
		left = collections.Counter()
		for e in layout["solids"] + [e for g in layout["groups"].values() for e in g.get("solids", [])]:
			mesh = shape.solid({"node": "", **e})
			if not mesh.bend and not e.get("folded"):
				for f in mesh.faces:
					fold, area, off = shape.warp([mesh.points[i] for i in f]) if len(f) == 4 else (0, 0, 0)
					left[e["name"]] += shape.shows(fold, area) and off >= shape.AWAY
		self.assertEqual({k: n for k, n in left.items() if n}, known)

	def test_no_ridge_along_her_bilge(self):
		# a jump of 0.1 m where her own bottom meets the bulb ran on aft as a ridge along forty metres of plating: from her side down to the flat of her
		# bottom each section only ever turns inward
		rows = [np.array(row, float) for row in shape.load()["hull"]["rows"]]
		rows = [r[np.argsort(r[:, 0])] for r in rows if r[0, 1] < 0]
		worst = 0
		for x in range(50, 104, 3):
			section = np.array([[np.interp(x, r[:, 0], r[:, k]) for k in (1, 2)] for r in rows if r[0, 0] <= x <= r[-1, 0]])
			section = section[section[:, 1] > 1]
			self.assertGreater(len(section), 30, x)
			lean = np.degrees(np.arctan2(*np.diff(section, axis=0).T))
			worst = max(worst, float(-np.diff(lean).min()))
		self.assertLess(worst, 4)

	def test_no_part_twice(self):
		made = shape.parts(shape.load())
		self.assertEqual([m.name for m in made if len(m.paints) != len(m.faces) or isinstance(m.bend, list) and len(m.bend) != len(m.faces)], [], "a face without its paint or its limit")
		names = [(getattr(m, "group", None), m.name) for m in made]
		self.assertEqual(sorted(str(n) for n, k in collections.Counter(names).items() if k > 1), [])

	def test_every_fire_sign_has_its_words(self):
		layout = shape.load()
		signs = [e for g in layout["groups"].values() for e in g.get("panels", []) if e["name"].startswith("fire_sign")]
		self.assertEqual(blank(signs, layout["paint"]["texts"]), [])
		self.assertEqual(len(blank(signs, [])), len(signs))
		self.assertGreater(len(signs), 3)

	def test_a_wall_hidden_but_for_a_strip_is_kept(self):
		# the funnel's wall was taken away whole: a deck covered the seven places looked at on it, and not the wedge beside them
		def soup(strip):
			plate = lambda x0, x1, y0, y1, z: [[(x0, y0, z), (x1, y0, z), (x1, y1, z)], [(x0, y0, z), (x1, y1, z), (x0, y1, z)]]
			beside = [[(3, -9, 0), (3, -9, 3), (3, 12, 3)], [(3, -9, 0), (3, 12, 3), (3, 12, 0)]]   # a wall at that end, seen from both sides, so that no low look runs in under the cover
			upright = lambda a, b: [[(*a, 0), (*b, 0), (*b, 3)], [(*a, 0), (*b, 3), (*a, 3)]]
			beside += upright((-9, -9), (-9, 12)) + upright((-9, -9), (3, -9)) + upright((-9, 12), (3, 12))
			beside += [t[::-1] for t in beside]
			away = [(40, 0, 0), (44, 0, 0), (40, 4, 0), (40, 0, 4)]   # a solid to one side, since something must face every way
			places = plate(-3, 3, 0, 3, 0) + plate(-9, 3 - strip, -9, 12, 0.15) + beside + [[away[i] for i in f] for f in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))]
			return SimpleNamespace(places=np.array(places, float), node=["hull"] * len(places), wears=["hull"] * len(places))
		some, whole = soup(0.3), soup(0.0)
		self.assertEqual(atlas.hidden(some)[:2].tolist(), [True, True], "a wall's other half stays with it")
		self.assertEqual(atlas.hidden(whole)[:2].tolist(), [False, False])
		with mock.patch.object(atlas, "BARE", (1e9, 0.02, 4)):
			self.assertEqual(atlas.hidden(some)[:2].tolist(), [True, True], "looked at in pieces it shows, without the look for holes")
			with mock.patch.object(atlas, "DOUBT", (1e9, 1, 1)):
				self.assertEqual(atlas.hidden(some)[:2].tolist(), [False, False], "the seven places see it already: the strip is no test")

	def test_a_strip_too_thin_for_the_points_looked_at_is_not_left_open(self):
		# the deck stands 2 cm out past her side at the bow, its underside was taken away as hidden, and from below one saw up into it through the slit
		def block(x, y, z):   # a closed box of twelve faces, turned outward, its underside's two first
			c = np.array([(i, j, k) for i in x for j in y for k in z], float)
			return [c[list(f)] for f in ((0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3))]
		def soup(past):
			places = np.array(block((-10, 10), (0, 0.9), (-8, 8)) + block((-10 + past, 10 - past), (-6, 0.4), (-8 + past, 8 - past)))
			made = SimpleNamespace(places=places, node=["hull"] * 24, wears=["hull"] * 24, paint=["grey"] * 24, source=["one"] * 24)
			made.normals = np.repeat(sheets.flats(made)[0][:, None], 3, 1)
			return made
		def built(past):
			made = soup(past)
			sheets.taken(made, atlas.hidden(made))
			atlas.trim(made, atlas.trimmed(made))
			under = (made.places[:, :, 1] == 0).all(1)
			return made, float(sheets.flats(made)[1][under].sum())
		self.assertTrue((sheets.flats(soup(0.025))[0][:2] == (0, -1, 0)).all(), "the first two faces are the underside")
		made, area = built(0.025)
		self.assertGreater(area, 2 * 0.025 * (20 + 16), "the strip that shows is there")
		self.assertLess(area, 0.6 * 20 * 16, "and the middle, which nothing sees, is not")
		self.assertEqual(len(atlas.bare(made.places, soup(0.025).places, np.arange(24))[0]), 0, "nothing taken away would have shown")
		self.assertEqual(built(0.0)[1], 0, "flush with the side none of it is kept")
		with mock.patch.object(atlas, "BARE", (1e9, 0.02, 4)):
			made, area = built(0.025)
			self.assertEqual(area, 0, "the points looked at see it already: the slit is no test")
		self.assertGreater(len(atlas.bare(made.places, soup(0.025).places, np.arange(24))[0]), 0, "and the look for holes sees it open")

	def test_no_window_hangs_past_its_wall(self):
		# the bridge's walls lean, and an upright window at the end of one stood 0.3 m out past its corner, its frame's back in sight
		def hanging(groups):
			found, judged = [], 0
			for name, group in groups.items():
				walls = [(np.array([a[i], a[(i + 1) % len(a)], b[(i + 1) % len(b)], b[i]], float)) for s in group["solids"] for a, b in zip(s["rings"], s["rings"][1:]) for i in range(len(a))]
				for p in group["panels"]:
					if p["paint"] != "window" or not p.get("frame"):
						continue
					corners, out, past = np.array(p["corners"], float), np.array(p["out"], float), []
					for w in walls:
						n = np.cross(w[2] - w[0], w[3] - w[1])
						n /= max(np.linalg.norm(n), 1e-9)
						if abs(n @ out) < 0.985 * np.linalg.norm(out) or abs((corners.mean(0) - w.mean(0)) @ n) > 0.12:
							continue
						along = np.roll(w, -1, 0) - w
						side = np.cross(along, n)
						side /= np.maximum(np.linalg.norm(side, axis=1), 1e-9)[:, None]
						side *= np.sign(((w - w.mean(0)) * side).sum(1))[:, None]
						if ((corners.mean(0) - w) * side).sum(1).max() < 0:   # the wall it lies on
							past.append(max(((c - w) * side).sum(1).max() for c in corners) + p["frame"][0])
					judged += bool(past)
					if past and min(past) > 0.01:
						found.append((name, p["name"], round(min(past), 2)))
			return found, judged
		groups = copy.deepcopy(check.L["groups"])
		found, judged = hanging(groups)
		self.assertEqual(found, [])
		self.assertGreater(judged, 30)
		upright = next(p for p in groups["island_forward"]["panels"] if p["name"] == "window_5")
		upright["corners"] = [[55.56, 27.678, 16.895], [55.221, 29.569, 16.903], [55.256, 29.569, 18.435], [55.594, 27.678, 18.428]]
		self.assertEqual(hanging(groups)[0], [("island_forward", "window_5", 0.29)], "as it was built before")

	def test_a_place_on_a_face_names_its_piece(self):
		whole = np.array([[(0, 0, 0), (8, 0, 1), (1, 6, 2)]], float)
		for times in (0, 1, 2, 3):
			cut = atlas.quarters(whole, times)
			weights, off = atlas.shares(cut.mean(1), np.repeat(whole, len(cut), 0))
			self.assertLess(off.max(), 1e-9)
			self.assertEqual(atlas.quarter(weights, times).tolist(), list(range(4**times)))

	def test_a_large_face_mostly_hidden_is_cut_down(self):
		# the hull's top lay whole under the flight deck for the strip of it beside the lifts, and showed through the deck from far off
		plate = lambda x0, x1, z0, z1, y: [[(x0, y, z0), (x1, y, z1), (x1, y, z0)], [(x0, y, z0), (x0, y, z1), (x1, y, z1)]]
		def soup(cover, node="hull", gap=0.1, shut=True):
			sides = [[(x, 0, a), (x, gap, a), (x, gap, b)] for x in (-8, 8) for a, b in ((-8, 8), (8, -8))] + [[(a, 0, z), (a, gap, z), (b, gap, z)] for z in (-8, 8) for a, b in ((-8, 8), (8, -8))]
			if shut:   # the walls round it whole, else half of each
				sides += [[(x, 0, a), (x, gap, b), (x, 0, b)] for x in (-8, 8) for a, b in ((-8, 8), (8, -8))] + [[(a, 0, z), (b, gap, z), (b, 0, z)] for z in (-8, 8) for a, b in ((-8, 8), (8, -8))]
			away = [(40, 0, 0), (44, 0, 0), (40, 4, 0), (40, 0, 4)]
			places = np.array(plate(-8, 8, -8, 8, 0) + plate(-9, cover, -9, 9, gap) + sides + [[away[i] for i in f] for f in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))], float)
			n = len(places)
			made = SimpleNamespace(places=places, node=[node] * 2 + ["hull"] * (n - 6) + [node] * 4, wears=["hull"] * n, paint=[str(i) for i in range(n)], source=["one"] * n)
			made.normals = np.repeat(sheets.flats(made)[0][:, None], 3, 1)
			return made
		area = lambda parts: float(np.linalg.norm(np.cross(parts[:, 1] - parts[:, 0], parts[:, 2] - parts[:, 0]), axis=1).sum() / 2)
		strip = soup(6)
		keep, parts, source = found = atlas.trimmed(strip)
		self.assertEqual(keep[:4].tolist(), [False, False, True, True], "the covered floor is cut, its cover left")
		self.assertGreater(area(parts), 2 * 16, "the strip that shows is all there")
		self.assertLess(area(parts), 0.5 * 16 * 16, "and little more")
		self.assertGreaterEqual(float(parts[..., 0].max()), 8 - 1e-9)
		before = len(strip.node)
		self.assertEqual(atlas.trim(strip, found), (2, len(parts)))
		self.assertEqual({len(strip.places), len(strip.normals), len(strip.node), len(strip.wears), len(strip.paint), len(strip.source)}, {before - 2 + len(parts)})
		self.assertTrue(np.allclose(strip.normals[-len(parts):], (0, 1, 0)), "a piece faces as its whole did")
		self.assertEqual(set(strip.paint[-len(parts):]), {"0", "1"}, "and wears its paint")
		self.assertTrue(atlas.trimmed(soup(-8.5))[0].all(), "a floor in the open is left whole")
		self.assertTrue(atlas.trimmed(soup(6, gap=0.3, shut=False))[0].all(), "one a level look sees in under its cover, too")
		self.assertTrue(atlas.trimmed(soup(6, "elevator_1"))[0][:2].all(), "a lift moves: the hull hides nothing of it")
		# a lift's underside, its middle closed in by the frame under it: every large piece of it touches one that shows
		under = np.array([(x, y, z) for x in (-12, 12) for z in (-7, 7) for y in (0, -1)], float)
		floor = plate(-13.4, 13.4, -8, 8, 0)
		walls = [[under[i] for i in f] for f in ((0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (1, 5, 7), (1, 7, 3))]
		places = np.array([[f[0], f[2], f[1]] for f in floor] + walls, float)
		lift = SimpleNamespace(places=places, node=["elevator_1"] * 12, wears=["gear"] * 12, paint=["grey"] * 12, source=["one"] * 12)
		lift.normals = np.repeat(sheets.flats(lift)[0][:, None], 3, 1)
		keep, parts, _ = atlas.trimmed(lift)
		self.assertEqual(keep.tolist(), [False] * 2 + [True] * 10)
		self.assertLess(area(parts), 0.6 * 26.8 * 16)
		self.assertGreater(area(parts), 26.8 * 16 - 24 * 14)

		# a place on the edge of a piece it keeps can round to look open: that piece is not laid a second time, one it left out is put back
		at = lambda x, z: (np.array([0]), np.array([(x, 0.0, z)]))
		alone = area(parts)
		for x, z, more in ((-13.2, -7.95, False), (0.5, -1.0, True)):
			with mock.patch.object(atlas, "bare", lambda *_: at(x, z)):
				_, again, source = atlas.trimmed(lift)
			middles = again.mean(1)
			held = [int((np.abs(atlas.shares(np.repeat(m[None], len(again), 0), again)[0] - 0.5) < 0.5).all(1).sum()) for m in middles]
			self.assertEqual(set(held), {1}, "no piece lies on another")
			self.assertEqual(area(again) > alone + 1e-6, more)

	def test_a_small_place_in_one_colour_is_passed_over(self):
		# two railings' corners in one plane show nothing; in two colours they flicker, and a large place does whatever its colour here
		square = lambda x, z, wide: [[(x, 1, z), (x + wide, 1, z + wide), (x + wide, 1, z)], [(x, 1, z), (x, 1, z + wide), (x + wide, 1, z + wide)]]
		colours = overlaps.Colours.__new__(overlaps.Colours)
		colours.sheets = {"rail": np.full((1, 1, 3), 0.6), "net": np.full((1, 1, 3), 0.62), "gear": np.array([[[0.6] * 3, [0.2] * 3]])}

		def alike(second, wide=0.05, across=0.25, gap=0.0):
			tris = np.array(square(0, 0, 0.05) + square(0, 0, wide), float)
			names = np.array(["rail"] * 2 + [second] * 2)
			points = np.array([(x, 1, z) for x in np.linspace(0.005, 0.045, 5) for z in np.linspace(0.005, 0.045, 5)])
			place = {"gap": gap, "size": wide, "points": points, "normal": np.array((0.0, 1, 0)), "behind": ("island", "rail", "same"), "front": ("island", second)}
			return overlaps.alike(place, tris, np.array(["island"] * 4), names, np.full((4, 3, 2), across), colours)
		self.assertTrue(alike("rail"))
		self.assertTrue(alike("net"))
		self.assertTrue(alike("gear"), "this end of the sheet is the rail's colour")
		self.assertFalse(alike("gear", across=0.75), "and this one is not")
		self.assertFalse(alike("rail", wide=0.2))
		self.assertTrue(alike("rail", gap=0.01), "one plain paint, whichever is in front")
		self.assertFalse(alike("net", gap=0.01))

	def test_fittings_in_one_plane_are_parted(self):
		def soup(second, height=1.0):
			def box(x0, x1, z0, z1, low, top):
				c = np.array([(x, y, z) for x in (x0, x1) for y in (low, top) for z in (z0, z1)], float)
				quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
				return [[c[q[i]] for i in f] for q in quads for f in ((0, 1, 2), (0, 2, 3))]
			made = SimpleNamespace(places=np.array(box(0, 2, 0, 1, 0, 1) + box(1.8, 2.6, 0.2, 0.6, 0.3, height)), node=["hull"] * 24, wears=["hull"] * 24, smooth=[2.0] * 24, nodes={"hull": (None, (0, 0, 0))})
			made.source, made.paint = ["floor"] * 12 + ["foot"] * 12, ["grey"] * 12 + [second] * 12
			return made
		for paint_, height, top in (("grey", 1.0, "behind"), ("red", 1.0, "before"), ("grey", 1.001, "before"), ("grey", 0.98, "alone")):
			made = soup(paint_, height)
			before, fought = made.places.copy(), parted.fighting(made)
			self.assertEqual(bool(fought), top != "alone", height)
			parted.part(made)
			self.assertEqual(parted.fighting(made), {})
			np.testing.assert_array_equal(made.places[:12], before[:12])   # the larger stays
			high = made.places[12:, :, 1].max() - 1
			self.assertTrue({"behind": -0.02 <= high <= -0.0015, "before": 0.0015 <= high <= 0.02, "alone": high == height - 1}[top], (paint_, height, high))
			self.assertEqual(made.places[12:, :, 1].min(), 0.3)   # and only the face that lay in its plane is moved

	def test_blocks_go_on_standing_on_what_carries_them(self):
		# two houses side by side on one deck, their feet over each other in its plane: one foot moved off the other lifted its walls 2 cm, and the sky showed under them
		def box(x0, x1, z0, z1, low, top):
			c = np.array([(x, y, z) for x in (x0, x1) for y in (low, top) for z in (z0, z1)], float)
			quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
			return [[c[q[i]] for i in f] for q in quads for f in ((0, 1, 2), (0, 2, 3))]
		names = ["deck", "house", "annex"]
		made = SimpleNamespace(places=np.array(box(0, 9, 0, 9, 0, 1) + box(2, 5, 2, 5, 1, 4) + box(4, 7, 3, 6, 1, 3)), node=["island"] * 36, wears=["island"] * 36, paint=["grey"] * 36, smooth=[2.0] * 36)
		made.source, made.nodes = [n for n in names for _ in range(12)], {"island": (None, (0, 0, 0))}
		made.normals = sheets.normals(made)
		build.settled(made)
		for name in names[1:]:
			mine = made.places[np.array(made.source) == name]
			self.assertGreaterEqual(len(mine), 8, name)
			self.assertEqual(mine[..., 1].min(), 1, name)

	def test_a_floor_seen_only_from_steeply_below_is_kept(self):
		# a gallery's underside between two deep walls: from 50 degrees below the level and higher, the walls hide it
		wall = lambda x: [[(x, -9, -2), (x, 0, -2), (x, 0, 2)], [(x, -9, -2), (x, 0, 2), (x, -9, 2)]]
		end = lambda z: [[(0, -9, z), (0, 0, z), (4, 0, z)], [(0, -9, z), (4, 0, z), (4, -9, z)]]
		floor = [[(0, 0, -2), (4, 0, -2), (4, 0, 2)], [(0, 0, -2), (4, 0, 2), (0, 0, 2)]]
		walls = wall(0) + wall(4) + end(-2) + end(2)
		places = np.array(floor + walls + [t[::-1] for t in walls], float)
		self.assertLess(np.cross(places[0, 1] - places[0, 0], places[0, 2] - places[0, 0])[1], 0, "the floor's underside faces down")
		soup = SimpleNamespace(places=places, node=["hull"] * len(places))
		asked, hiding = np.arange(2), np.arange(2, len(places))
		self.assertTrue(sheets.seen(soup, asked, hiding)[:2].all())
		with mock.patch.object(sheets, "directions", atlas.LEVEL):
			self.assertFalse(sheets.seen(soup, asked, hiding)[:2].any())
		steep = atlas.around()
		self.assertLess(steep[:, 1].min(), -0.99)
		np.testing.assert_allclose(np.linalg.norm(steep, axis=1), 1)

	def test_a_wall_never_built_lets_the_water_in(self):
		# the bow's wall ended 0.75 m short of the port gun recess's: a slot into her whole forward part, which every look passed, since each saw
		# the front of a wall inside through it
		parts = shape.parts(check.L)
		self.assertEqual([p.name for p in parts].count("port_step_wall"), 1)
		self.assertEqual([t for _, good, t in check.CHECKS["open"](None) if not good], [])
		with mock.patch.object(shape, "parts", lambda _: [p for p in parts if p.name != "port_step_wall"]):
			(_, good, text), = check.CHECKS["open"](None)
		self.assertFalse(good, text)

	def test_only_flat_relief_is_left_out(self):
		soup = SimpleNamespace(places=np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]] * 2, float), normals=np.array([[[0, 0, 1.0]] * 3] * 2), uv=np.zeros((2, 3, 2)), node=["ship"] * 2, wears=["hull", "island"], nodes={"ship": (None, (0, 0, 0))})
		with tempfile.TemporaryDirectory() as folder:
			def picture(name, lean):
				tones = np.full((16, 16, 3), (128, 128, 255), np.uint8)
				tones[:8, :, 0] += lean
				Image.fromarray(tones).save(f"{folder}/{name}.jpg", quality=96, subsampling=0)
				return f"{folder}/{name}.jpg"
			made = {n: [picture(f"{n}_{i}", 90 if i < 2 else lean) for i in range(3)] for n, lean in (("hull", 2), ("island", 30))}
			sheets.write(soup, made, f"{folder}/a.glb", "test", {}, "test")
			self.assertEqual(build.smoothed(f"{folder}/a.glb"), ["hull_normal"])
			raw = Path(f"{folder}/a.glb").read_bytes()
			size = int.from_bytes(raw[12:16], "little")
			document, data = json.loads(raw[20:20 + size]), raw[28 + size:]
			pictures = {m["name"]: {k: document["images"][document["textures"][t["index"]]["source"]] for k, t in (("", m["pbrMetallicRoughness"]["baseColorTexture"]), ("_surface", m["occlusionTexture"]), ("_normal", m.get("normalTexture"))) if t} for m in document["materials"]}
			self.assertEqual({n: sorted(v) for n, v in pictures.items()}, {"hull": ["", "_surface"], "island": ["", "_normal", "_surface"]})
			for sheet, slots in pictures.items():
				for i, kind in enumerate(("", "_surface", "_normal")[:len(slots)]):
					view = document["bufferViews"][slots[kind]["bufferView"]]
					self.assertEqual(slots[kind]["name"], sheet + kind)
					self.assertEqual(data[view["byteOffset"]:view["byteOffset"] + view["byteLength"]], Path(made[sheet][i]).read_bytes())

	def test_a_wall_shut_in_takes_the_shade_beside_it(self):
		# three plates in a row on one sheet, folded where they meet: one in the open, one that looks into her hollow hull, one in the shade of others
		square = lambda x: [[(x, 0), (x + 8, 0), (x + 8, 8)], [(x, 0), (x + 8, 8), (x, 8)]]
		soup = SimpleNamespace(uv=np.array(square(4) + square(12) + square(20), float) / 32, wears=["sides"] * 6, node=["hull"] * 6, island=np.zeros(6, int))
		sky, far = np.zeros((32, 32), np.uint8), np.zeros((32, 32), np.uint8)
		sky[:8, 4:12], sky[:8, 12:20], sky[:8, 20:28] = 250, 40, 30   # 12 m on, the hull's inside is open; without end, it is shut
		far[:8, 4:12], far[:8, 20:28] = 240, 5
		made = build.lifted(soup, {"sides": (32, 32)}, {"sides": sky}, {"sides": far}, np.ones(6, bool))["sides"]
		self.assertTrue((made[:8, 4:12] == 250).all())
		self.assertTrue((made[:8, 20:28] == 30).all())   # what little is seen of it stays dark
		self.assertEqual(made[:8, 12].tolist(), [250] * 8)
		self.assertGreaterEqual(made[:8, 12:20].min(), 30)
		still = build.lifted(soup, {"sides": (32, 32)}, {"sides": sky}, {"sides": far}, np.zeros(6, bool))["sides"]
		self.assertTrue((still[:8, 12:20] == 40).all())   # on a part that moves it may be uncovered

	def test_pieces_make_up_their_triangles(self):
		whole = np.array([[[0, 0, 0], [2, 0, 0], [0, 1, 0]], [[0, 0, 0], [0.2, 0, 0], [0, 0.1, 0]], [[0, 0, 5], [9, 0, 5], [0, 3, 5]]], float)
		parts, source = atlas.pieces(whole, 0.35, 8)
		area = lambda t: np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2] / 2
		self.assertTrue((area(parts) > 0).all())
		np.testing.assert_allclose(np.bincount(source, area(parts)), area(whole))
		self.assertEqual(np.bincount(source).tolist(), [49, 1, 64])

	def test_a_blank_square_holds_one_colour_and_paint_is_left_alone(self):
		size = build.BLOCK
		picture = np.random.default_rng(1).integers(0, 256, (size * 4, size * 4, 3), np.uint8)
		bare = np.ones(picture.shape[:2], bool)
		bare[: size + 3, : size + 5] = False   # an island over one square and into its neighbours
		held = picture.copy()
		made = build.blocked(sheets.filled)(picture.copy(), bare)
		self.assertTrue((made[~bare] == held[~bare]).all())
		square = lambda y, x: made[y * size : (y + 1) * size, x * size : (x + 1) * size].reshape(-1, 3)
		self.assertTrue(all((square(y, x) == square(y, x)[0]).all() for y in range(4) for x in range(4) if y > 1 or x > 1))
		self.assertFalse((square(1, 1) == square(1, 1)[0]).all())   # an island's edge lies in it
		plain = np.full_like(picture, 90)
		plain[bare] = 255
		self.assertTrue((np.abs(build.blocked(sheets.filled)(plain, bare).astype(int) - 90) <= 1).all())   # the blanks take the paint's colour


class Broken(unittest.TestCase):
	# Each case: the check, what to break, and the words of the rows that must then fail
	def setUp(self):
		self.ship = check.ship(MODEL, copy.deepcopy(POINTS))
		self.points = self.ship.points

	def failing(self, name):
		return [what for what, good, _ in check.CHECKS[name](self.ship) if not good]

	def only(self, *names):
		self.points["mounts"] = [m for m in self.points["mounts"] if m["name"] in names]

	def move(self, node, by, where=None):
		t = self.ship.parts[node] = self.ship.parts[node].copy()
		mine = slice(None) if where is None else where(t)
		self.assertTrue(where is None or mine.any(), "nothing there to move")
		t[mine] += by
		self.ship.whole = np.concatenate(list(self.ship.parts.values()))

	def add(self, triangle):
		self.ship.parts["hull"] = np.concatenate([self.ship.parts["hull"], [triangle]])
		self.ship.whole = np.concatenate([self.ship.whole, [triangle]])

	def breaks(self, name, words):
		found = self.failing(name)
		self.assertTrue([w for w in found if words in w], f"{words!r} not among {found}")

	def each(self, name, cases):
		for edit, words in cases:
			with self.subTest(f"{edit.__name__}: {words}"):
				self.setUp()
				edit(self.points)
				self.breaks(name, words)

	def test_names_and_hinges(self):
		def lost(p): del p["joints"]["elevator_1"]
		def moved(p): p["mounts"][0]["trunnion"][1] += 0.05
		def unrested(p): p["joints"]["radar_long"]["keys"] = [[0, 0.5], [1, 6.5]]
		def astray(p): p["radars"][0]["centre"][0] += 0.2
		self.each("nodes", ((lost, "joints named"), (moved, "hinges where"), (unrested, "keys rest"), (astray, "turns about its own middle")))

	def test_what_moves_under_water(self):
		def backwards(p): p["joints"]["propeller_port_turn"]["keys"][1][1] *= -1
		def inward(p): p["joints"].update(propeller_port_turn=p["joints"]["propeller_starboard_turn"], propeller_starboard_turn=p["joints"]["propeller_port_turn"])
		def signed(p): p["joints"]["propeller_port_turn"]["rate"] *= -1
		def narrow(p): p["hull"]["screws"]["diameter"] -= 0.1
		def aside(p): p["hull"]["screws"]["lateral"] = [9.0]
		def rudder(p): p["joints"]["rudder_port"]["axis"] = [0, 1, 0]
		def fin(p): p["joints"]["stabiliser_aft_port"]["axis"] = p["joints"]["stabiliser_aft_starboard"]["axis"]
		def still(p): del p["joints"]["rudder_starboard"]["pace"]
		self.each("below", ((backwards, "propeller_port_turn: going ahead"), (inward, "outward over the top"), (signed, "propeller_port_turn: a rate"), (narrow, "propeller_port_turn: as wide"),
			(aside, "propeller_starboard_turn: as wide"), (rudder, "rudder_port: turned the way"), (fin, "stabiliser_aft_port: turned the way"), (still, "rudder_starboard: a pace")))

	def test_a_propeller_of_the_other_hand(self):
		hinge, t = self.ship.place["propeller_starboard_turn"], self.ship.parts["propeller_starboard_turn"]
		self.ship.parts["propeller_starboard_turn"] = (hinge + (t - hinge) * (1, 1, -1))[:, ::-1]
		self.breaks("below", "propeller_starboard_turn: going ahead")

	def test_a_propeller_in_its_bracket(self):
		self.move("propeller_port_turn", (2.6, 0, 0))
		self.breaks("below", "propeller_port_turn: its blades go round through nothing")

	def test_a_fin_off_its_slot(self):
		self.move("stabiliser_forward_starboard", (0, -0.3, 0.95))
		self.breaks("below", "stabiliser_forward_starboard: hangs close")

	def test_a_rudder_into_its_horn(self):
		self.move("rudder_starboard", (0.3, 0, 0))
		self.breaks("below", "rudder_starboard: goes through nothing")

	def test_sizes(self):
		def fore(t): return (t[..., 0] > 100).all(1)
		def tower(t): return (t[..., 1] > 40).all(1)
		for node, by, where, words in (("hull", (-2, 0, 0), fore, "the deck's corners"), ("hull", (0, 0.1, 0), None, "the deck lies level"), ("hull", (0, 0.1, 0), None, "keel"), ("hull", (0, 0.4, 0), None, "waterline"), ("hull", (0, 0.1, 0), None, "ramp's height"), ("island", (0.2, 0, 0), None, "the islands' corners")):
			with self.subTest(words):
				self.setUp()
				self.move(node, by, where)
				self.breaks("sizes", words)

	def test_a_longer_and_a_wider_deck(self):
		self.move("hull", (-2, 0, 0), lambda t: (t[..., 0] < -100).all(1) & (np.abs(t[..., 1] - check.D) < 0.05).all(1))
		self.breaks("sizes", "front to after edge")
		self.setUp()
		self.ship.parts["hull"] = self.ship.parts["hull"] * (1, 1, 1.02)
		self.breaks("sizes", "port edge to starboard")

	def test_a_groove_under_her_transom(self):
		# a build whose quarter walls closed 0.3 m behind the transom's face left one along each lower corner, which no check then saw
		def strip(side): return lambda t: (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 0] < 0) & (t[..., 0] < -136.3).all(1) & (t[..., 1].min(1) < 7.13) & (t[..., 1].min(1) > 6.8) & (t[..., 2] * side > 17.5).all(1)
		for side, words in ((-1, "to port"), (1, "to starboard")):
			with self.subTest(words):
				self.setUp()
				self.move("hull", (0.3, 0, 0), strip(side))
				self.breaks("corners", words)

	def test_a_line_up_the_corners_of_her_after_face(self):
		# a wall ending 2 cm short of the face, a face standing 2 cm out past the wall, and a strip leaning under its foot: each showed as a dark line that a look from dead astern passed
		def facing(way, side=0): return lambda t: (lambda n: (n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None] @ (np.array(way) / np.linalg.norm(way)) > 0.999) & (t[..., 0] < -130).all(1) & ((t[..., 2] * side > 15).all(1) if side else True))(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))
		for side, words in ((-1, "corner to port"), (1, "corner to starboard")):
			for name, by, faces in (("short", (0.02, 0, 0), facing((-1, -0.2226, 0.7907 * side), side)), ("proud", (-0.02, 0, 0), facing((-1, -0.235, 0)))):
				with self.subTest(f"{name}, {words}"):
					self.setUp()
					self.move("hull", by, faces)
					self.breaks("edges", words)
		for side, words in ((-1, "lower edge to port"), (1, "lower edge to starboard")):
			with self.subTest(words):
				self.setUp()
				t = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
				strip = facing((-1, -0.235, 0), side)(t) & (t[..., 1] < 7.16).all(1)
				t[strip] += (np.array([0.02, 0, 0]) * (t[strip][..., 1:2] > 7.14)).astype(t.dtype)
				self.ship.whole = np.concatenate(list(self.ship.parts.values()))
				self.breaks("edges", words)

	def test_plates_that_do_not_meet_corner_to_corner(self):
		# large plates cut in two from half way along a side, their neighbours there left whole
		t = self.ship.parts["hull"]
		large = np.argsort(-np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1))[:200]
		one, two, across = t[large].swapaxes(0, 1)
		half = (one + two) / 2
		self.ship.parts["hull"] = np.concatenate([np.delete(t, large, 0), np.stack([one, half, across], 1), np.stack([half, two, across], 1)])
		self.breaks("seams", "corner to corner")

	def test_a_plate_that_ends_on_a_face(self):
		# plates stood behind her hull's largest faces, a side of each across the middle of its face
		faces = self.ship.parts["hull"]
		way = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
		plates = []
		for t in np.argsort(-np.linalg.norm(way, axis=1), kind="stable")[:60]:
			middle, normal = faces[t].mean(0), way[t] / np.linalg.norm(way[t])
			plates.append((middle + (faces[t, 0] - middle) / 2, middle + (faces[t, 1] - middle) / 2, middle - 0.3 * normal))
		self.assertGreater(sum(np.linalg.norm(p[0] - p[1]) for p in plates), 2 * check.ENDS)
		self.ship.parts["hull"] = np.concatenate([faces, np.array(plates, faces.dtype)])
		self.breaks("ends", "end behind the faces")

	def test_gear(self):
		def flatter(p): p["ramp"]["profile"] = [[x, h * 0.97, s] for x, h, s in p["ramp"]["profile"]]
		def slope(p): p["ramp"]["profile"][20][2] += 0.05
		def crest(p): p["ramp"]["crest"] -= 5
		def lane(p): p["takeoff"]["line"][0][1] += 1
		def start(p): p["takeoff"]["starts"][1]["lip"] += 1
		def spot(p): p["spots"][1]["centre"][1] = -36
		def notch(p): p["elevators"][0]["outline"][0][0] += 0.05
		def parked(p): p["parking"]["z"] = 34
		def solid(p): p["island"]["prisms"][0]["outline"][0] = [a + 0.3 for a in p["island"]["prisms"][0]["outline"][0]]
		def flood(p): p["lights"]["flood"]["positions"] = [[x + 0.8, y, z] for x, y, z in p["lights"]["flood"]["positions"]]
		def dark(p): p["lights"]["masthead"]["positions"] = []
		def edge(p): p["lights"]["edge"]["positions"][0][2] -= 1
		def runway(p): p["lights"]["runway"]["positions"][0][1] += 0.1
		def rolling(p): p["rolling"]["lights"][0]["position"][1] += 0.1
		def indicator(p): p["indicators"][0]["position"][2] -= 1
		self.each("gear", ((flatter, "where its curve says"), (slope, "slopes are its heights'"), (crest, "steepest at its crest"), (lane, "takeoff lane"), (start, "start's run"), (spot, "spot_2: on the deck"), (notch, "closes its notch"), (parked, "parking place"),
			(solid, "islands' solids"), (flood, "flood lights"), (dark, "masthead lights"), (edge, "edge lights"), (runway, "runway lights"), (rolling, "rolling landing's row"), (indicator, "indicators")))

	def test_gear_on_the_model(self):
		self.move("elevator_1", (0, 0.05, 0))
		self.breaks("gear", "elevator_1: closes its notch")
		x, z = self.points["spots"][0]["centre"]
		for place, words in (((x, z), "spot_1: on the deck"), ((20, -9.45), "the takeoff lane is clear")):
			with self.subTest(words):
				self.setUp()
				self.add([(place[0] - 1, check.D + 0.5, place[1] - 1), (place[0] + 1, check.D + 0.5, place[1] - 1), (place[0], check.D + 0.5, place[1] + 1)])
				self.breaks("gear", words)

	def test_moves(self):
		self.points["mounts"] = []
		self.move("elevator_1", (0.1, 0, 0))
		self.breaks("moves", "elevator_1: goes down its well")
		# a rail where the radome swings to laid right back, and a locker's side where the arms' corners pass
		for ahead, up, wide, words in ((-2.1, (1.2, 1.7), 0.4, "what tilts"), (-1.0, (0.2, 0.6), 0.5, "what turns")):
			with self.subTest(words):
				self.setUp()
				self.points["elevators"] = []
				self.only("cannon_bow_port")
				x, y, z = self.points["mounts"][0]["pivot"]
				self.add([(x + ahead, y + up[0], z - wide), (x + ahead, y + up[0], z + wide), (x + ahead, y + up[1], z)])
				self.breaks("moves", words)

	def test_muzzles(self):
		self.only("cannon_bow_port")
		self.points["mounts"][0]["muzzles"][0][0] -= 0.4
		self.breaks("muzzles", "barrels' ends")
		self.setUp()
		self.only("cannon_quarter_port")
		joint = self.points["joints"]["cannon_quarter_port_elevation"]
		joint["axis"] = [-a for a in joint["axis"]]
		self.breaks("muzzles", "follow the joints")

	def test_lines_of_fire(self):
		self.only("cannon_bow_port")
		m = self.points["mounts"][0]
		held = max(range(len(m["clear"])), key=lambda i: m["clear"][i][1])
		m["clear"][held][1] = m["travel"]["elevation"][0]
		self.breaks("clear", "free along every line")
		self.setUp()
		self.only("cannon_bow_port")
		m = self.points["mounts"][0]
		m["clear"] = [[b, 60.0] for b, _ in m["clear"]]
		self.breaks("clear", "held higher")

	def test_regions(self):
		def crossing(p):
			q = next(q for r in p["regions"] if any("fuel" in h for h in r["holds"]) for q in r["prisms"])
			q["outline"] = [[x + 6, z] for x, z in q["outline"]]
		def lost(p): p["regions"] = [r for r in p["regions"] if not any("hangar" in h for h in r["holds"])]
		def twice(p): p["regions"][0]["holds"].append("cannon_bow_port")
		def outside(p): p["mounts"][0]["pivot"][0] += 25
		def copied(p): p["regions"][1]["name"] = p["regions"][0]["name"]
		self.each("regions", ((crossing, "regions apart"), (lost, "her plating within them"), (lost, "held, and once"), (twice, "held, and once"), (outside, "inside the region"), (copied, "named once")))

	def test_halves(self):
		def swapped(p):
			r = next(r for r in p["regions"] if r["name"] == "fuel_port")
			r["prisms"][0]["outline"] = [[x, -z] for x, z in r["prisms"][0]["outline"]]
		def missing(p): p["regions"] = [r for r in p["regions"] if r["name"] != "magazine_starboard"]
		self.each("halves", ((swapped, "its own side"), (missing, "alike below")))

	def test_manned(self):
		facts, hull = check.L["machine_guns"], self.ship.parts["hull"]

		def keep(where):   # her hull but for the triangles there
			self.setUp()
			held = self.ship.parts["hull"]
			gone = where(held.mean(1))
			self.assertGreater(gone.sum(), 0)
			self.ship.parts["hull"] = held[~gone]
		for g in facts["stands"]:
			foot, along, muzzle = (np.array(g[k], float) for k in ("foot", "along", "muzzle"))
			with self.subTest(g["name"]):
				keep(lambda m: np.linalg.norm(m - (muzzle - along * 0.03), axis=1) < 0.12)   # its muzzle sawn off
				self.breaks("manned", g["name"] + ": as long")
				self.setUp()   # floating a hand's breadth over its sill
				hull = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
				near = (np.linalg.norm(hull.mean(1) - foot, axis=1) < 0.4) & (np.abs(hull[..., 1] - foot[1]).max(1) < 0.02)
				self.assertGreater(near.sum(), 0)
				hull[near, :, 1] -= 0.1
				self.breaks("manned", g["name"] + ": stands")
				self.setUp()   # a net drawn across before it
				at = muzzle + along * 5
				self.add([at + (-1, -1, -1), at + (1, -1, 1), at + (0, 1.5, 0)] if abs(along[0]) < 0.5 else [at + (0, -1, -1), at + (0, -1, 1), at + (0, 1.5, 0)])
				self.breaks("manned", g["name"] + ": nothing about")
		for n in facts["notches"]:
			with self.subTest(n["name"]):
				self.setUp()   # its notch only painted on: the plate whole
				(a, b), h = np.array(n["top"], float), np.array((0, 0.0, 0))
				across = np.cross(b - a, (0, 1, 0)) / np.linalg.norm(b - a) * 0.1
				self.add([a - across + h, a + across + h, b + across + h])
				self.add([a - across + h, b + across + h, b - across + h])
				self.breaks("manned", n["name"] + ": the plate")
		self.setUp()   # a walk's floor where it was modelled before
		hull = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
		x, y, z = facts["floors"][2]
		hull[(np.abs(hull[..., 1] - y).max(1) < 0.01), :, 1] -= 0.55
		self.breaks("manned", "the walks' floors")
		self.setUp()   # the hull's own top bare along the stern, .4 m over the walk
		x, z, h = 135.2 - 273.2, -9.45, check.D - 1.0
		self.add([(x, h, z + 5), (x - 1.1, h, z + 10), (x, h, z + 10)])
		self.breaks("manned", "the floor round the stern")

	def test_a_gun_held_by_the_bow(self):
		def region(p): return next(r for r in p["regions"] if r["name"] == "cannon_bow_port")
		def shared(p):
			p["regions"].remove(region(p))
			next(r for r in p["regions"] if r["name"] == "forecastle")["holds"].append("cannon_bow_port")
		def low(p): region(p)["prisms"][0]["top"] -= 1
		def wide(p):
			x, _, z = p["mounts"][0]["pivot"]
			region(p)["prisms"][0]["outline"] = [[x + 1.5 * (a - x), z + 1.5 * (b - z)] for a, b in region(p)["prisms"][0]["outline"]]
		self.each("guns", ((shared, "alone in its region"), (low, "takes in its body"), (wide, "takes in its body")))

	def test_the_island_a_little_aft(self):
		self.move("island", (-0.5, 0, 0))
		self.breaks("photos", "lie on her")
		self.setUp()
		self.move("hull", (0, 0, 0.3))
		self.breaks("photos", "closely")

	def test_water_let_in_too_low_or_not_all_along_her(self):
		self.ship.points["hull"]["tight"][0][1] = 5.59   # a closed pocket's sill
		self.breaks("sizes", "keeps water out")
		self.setUp()
		self.ship.points["hull"]["tight"][1][0] = 100
		self.breaks("sizes", "all along her")

	def test_a_thinner_bulb(self):
		t = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
		mine = (t[:, :, 0].min(1) > 100) & (t[:, :, 1].max(1) < -1.5)
		self.assertGreater(mine.sum(), 500, "no bulb there")
		t[mine] *= (1, 1, 0.8)
		self.breaks("photos", "underside's outline")

	def test_a_bow_too_narrow(self):
		# half a metre a side, 60 to 90 m aft: the view from ahead alone sees her breadth there
		t = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
		mine = (t[:, :, 0].min(1) > 40) & (t[:, :, 0].max(1) < 80) & (t[:, :, 1].min(1) > 3)
		self.assertGreater(mine.sum(), 300, "no side there")
		t[mine] *= (1, 1, 0.975)
		self.breaks("photos", "her bow's outline")

	def test_a_bulb_with_corners(self):
		t = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
		mine = t[:, :, 0] > 123
		self.assertGreater(mine.sum(), 1500, "no bulb there")
		t[..., 1][mine] = np.round(t[..., 1][mine] / 0.8) * 0.8
		self.breaks("photos", "bulb round")

	def test_a_dome_too_small(self):
		at = np.array(json.loads((HERE / "photos.json").read_text())["points"]["hull_forward_dome_port"]["at"])
		t = self.ship.parts["island"] = self.ship.parts["island"].copy()
		mine = np.linalg.norm(t.mean(1) - at, axis=1) < 1.55
		self.assertTrue(mine.any(), "no dome there")
		t[mine] = at + (t[mine] - at) * 0.6
		self.ship.whole = np.concatenate(list(self.ship.parts.values()))
		self.breaks("photos", "lie on her")

	def test_a_known_miss_that_fits(self):
		# she has none left: one of her points called a miss is one that fits
		photos = json.loads((HERE / "photos.json").read_text())
		points = [q for q in photos["points"].values() if "stand" not in q]
		points[int(check.distance([q["at"] for q in points], self.ship.whole).argmin())]["known"] = "a reason that no longer holds"
		with tempfile.TemporaryDirectory() as folder:
			(Path(folder) / "photos.json").write_text(json.dumps(photos))
			here, check.HERE = check.HERE, Path(folder)
			try:
				self.breaks("photos", "still miss")
			finally:
				check.HERE = here


class Mesh(unittest.TestCase):
	def setUp(self):
		self.model = copy.copy(MODEL)
		self.model.meshes, self.model.normals, self.model.uvs = copy.deepcopy(MODEL.meshes), copy.deepcopy(MODEL.normals), copy.deepcopy(MODEL.uvs)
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

	def test_a_net_without_its_cord(self):
		where = [(i, k) for i, mesh in enumerate(self.model.meshes) for k, (_, m) in enumerate(mesh) if m == "net"]
		self.assertTrue(where, "no net")
		bad = lambda: [what for what, good, _ in check.CHECKS["nets"](self.ship) if not good]
		self.assertEqual(bad(), [])
		i, k = where[0]
		self.model.uvs[i][k] = self.model.uvs[i][k] * 1.5
		self.assertEqual(bad(), ["nets drawn as nets"])
		self.model.uvs[i][k] = None
		self.assertEqual(bad(), ["nets drawn as nets"])

	def test_a_place_off_its_sheet(self):
		k = next(k for k, (_, m) in enumerate(self.model.meshes[0]) if m in check.SHEETS)
		self.model.uvs[0][k][0, 0, 0] = 1.2
		self.assertIn("sheets' places within them", self.rows())


	def test_a_hull_shaded_face_by_face(self):
		bad = lambda: [what for what, good, _ in check.CHECKS["shaded"](self.ship) if not good]
		self.assertEqual(bad(), [])
		for mesh, normals in zip(self.model.meshes, self.model.normals):
			for (t, material), n in zip(mesh, normals):
				if material == "hull":
					flat = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
					n[:] = (flat / np.maximum(np.linalg.norm(flat, axis=1), 1e-12)[:, None])[:, None]
		self.assertEqual(bad(), ["her hull shaded as one curve under the water"])


class Paint(unittest.TestCase):
	def test_another_paint_close_round_the_hulls_islands(self):
		# all that lies between them white, as another island's paint would be, packed that close
		picture = PICTURES["hull"].copy()
		picture[shipcheck.patches(MODEL, "hull", picture.shape[1::-1])[0] < 0] = 255
		found = [what for what, good, _ in shipcheck.check_bleed(check.ship(MODEL, POINTS), {"hull": picture}, {"hull": check.BLED["hull"]}) if not good]
		self.assertEqual(found, ["hull: its paints keep apart drawn small"])


class Backs(unittest.TestCase):
	def test_a_wall_facing_in(self):
		ship = check.ship(copy.copy(MODEL), POINTS)
		ship.model.meshes, turned = copy.deepcopy(MODEL.meshes), 0
		for mesh in ship.model.meshes:
			for t, material in mesh:
				n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
				wall = (np.linalg.norm(n, axis=1) > 4) & (np.abs(n[:, 1]) < np.abs(n[:, 2])) & (t[..., 1].min(1) > check.D + 1) if material == "island" else np.zeros(len(t), bool)
				t[wall], turned = t[wall][:, ::-1], turned + int(wall.sum())
		self.assertGreater(turned, 3)
		self.assertEqual([w for w, good, _ in check.CHECKS["backs"](ship) if not good], ["no wall seen from its back"])

	def test_a_floor_missing_where_only_a_steep_look_sees_it(self):
		# a deep box beside her, 4 m square and 9 m high, its walls drawn from both sides and its floor left out: its roof's back shows from
		# steeply below alone
		x, y, z = (-2, 2), (5, 14), (58, 62)
		quad = lambda a, b, c, d: [[a, b, c], [a, c, d]]
		walls = [t for k in x for t in quad((k, y[0], z[0]), (k, y[1], z[0]), (k, y[1], z[1]), (k, y[0], z[1]))]
		walls += [t for k in z for t in quad((x[0], y[0], k), (x[0], y[1], k), (x[1], y[1], k), (x[1], y[0], k))]
		roof = quad((x[0], y[1], z[0]), (x[0], y[1], z[1]), (x[1], y[1], z[1]), (x[1], y[1], z[0]))
		self.assertGreater(np.cross(np.subtract(roof[0][1], roof[0][0]), np.subtract(roof[0][2], roof[0][0]))[1], 0, "the roof faces up")
		ship = check.ship(copy.copy(MODEL), POINTS)
		ship.model.meshes = [*MODEL.meshes, [(np.array(walls + [t[::-1] for t in walls] + roof, float), "sides")]]
		self.assertEqual([w for w, good, _ in check.CHECKS["backs"](ship) if not good], ["no wall seen from its back"])
		with mock.patch.object(check, "looks", lambda: atlas.LEVEL()[::12]):
			self.assertEqual([w for w, good, _ in check.CHECKS["backs"](ship) if not good], [])


class Whole(unittest.TestCase):
	def test_the_ship_passes_every_check_the_others_break(self):
		for name in check.CHECKS:
			with self.subTest(name):
				self.assertEqual([(w, t) for w, good, t in check.CHECKS[name](check.ship(MODEL, copy.deepcopy(POINTS), PICTURES)) if not good], [])


if __name__ == "__main__":
	given = sys.argv[1:3]
	if len(given) == 2:
		MODEL, POINTS, PICTURES = verify.Model(given[0]), json.loads(Path(given[1]).read_text()), shipcheck.pictures(given[0])
	else:
		print("no model given: only the facts are tested")
	names = sys.argv[3:] or (["Facts", "Whole", "Broken", "Mesh", "Paint", "Backs"] if MODEL else ["Facts"])   # a class, or one test of it as Broken.test_regions
	suite = unittest.defaultTestLoader.loadTestsFromNames(names, sys.modules[__name__])
	sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
