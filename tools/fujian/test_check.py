# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Every check in check.py passes on the built model and fails on one broken in the way it is there to catch: the model's own triangles and
# points file, each changed in memory. The build is not in git, so its path is given.
#
# usage: python3 -B test_check.py MODEL.glb POINTS.json
import collections
import copy
import functools
import json
import math
import sys
import tempfile
import types
import unittest
import unittest.mock
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]
import build  # noqa: E402
import check  # noqa: E402
import firing  # noqa: E402
import model as verify  # noqa: E402
import paint  # noqa: E402
import shape  # noqa: E402
import sheets  # noqa: E402
import shipcheck  # noqa: E402
import thin  # noqa: E402
from test_verify import guess_counts  # noqa: E402

MODEL, POINTS, PICTURES = None, None, None


@functools.cache
def platforms():
	# her sides, their fittings and her weapons, before any opening is cut: a fraction of the time the whole ship takes
	layout = shape.load()
	return [shape.solid(entry) for entry in layout["solids"]] + [m for name in layout["groups"] for m in shape.group(layout["groups"][name])] + shape.weapons(layout)


def standing(meshes, mounts):
	# the walls that cut into a mount's fixed base, between its floor and 0.4 m over it: (mount, wall, the wall's reach from its middle, the base's)
	def cut(mesh, middle, height):
		# how near and how far from the middle the mesh's section at a height comes
		near, far = math.inf, 0.0
		if not min(p[1] for p in mesh.points) < height < max(p[1] for p in mesh.points):
			return near, far
		for face in mesh.faces:
			corners = [mesh.points[i] for i in face]
			ends = [[p[i] + (q[i] - p[i]) * (height - p[1]) / (q[1] - p[1]) - m for i, m in zip((0, 2), middle)] for p, q in zip(corners, corners[1:] + corners[:1]) if (p[1] > height) != (q[1] > height)]
			for (a, b), (c, d) in zip(ends[::2], ends[1::2]):
				size = (c - a) ** 2 + (d - b) ** 2
				t = min(1, max(0, -(a * (c - a) + b * (d - b)) / size)) if size else 0
				near, far = min(near, math.hypot(a + t * (c - a), b + t * (d - b))), max(far, math.hypot(a, b), math.hypot(c, d))
		return near, far
	found, low, high = [], *(np.array([f(np.array(m.points)[:, (0, 2)], axis=0) for m in meshes]) for f in (np.min, np.max))
	for mount in mounts:
		x, floor, z = mount["place"]
		own = [m for m in meshes if m.name in (f"{mount['name']}_fixed", f"plinth_{mount['name']}")]
		assert own, mount["name"]
		near = ((low < np.array([x, z]) + 2) & (high > np.array([x, z]) - 2)).all(1)
		beside = [meshes[i] for i in np.flatnonzero(near) if mount["name"] not in meshes[i].name]
		for height in (floor - 0.053, floor + 0.047, floor + 0.123, floor + 0.247, floor + 0.387):
			reach = max(cut(m, (x, z), height)[1] for m in own)
			found += [(mount["name"], m.name, round(near, 3), round(reach, 3)) for m in beside for near in [cut(m, (x, z), height)[0]] if near < reach]
	return found


class Facts(unittest.TestCase):
	maxDiff = None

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


	def test_no_part_twice(self):
		names = [m.name for m in shape.parts(shape.load())]
		self.assertEqual(sorted(n for n, k in collections.Counter(names).items() if k > 1), [])

	def test_no_weapon_stands_through_a_wall(self):
		mounts = shape.load()["mounts"]
		self.assertEqual(standing(platforms(), mounts), [])
		self.assertEqual(len(mounts), 14)

	def test_a_weapon_too_near_its_wall_is_found(self):
		mounts = shape.load()["mounts"]
		mount = next(m for m in mounts if m["name"] == "decoy_island_after_starboard")
		mount["place"][2] += 0.4
		meshes = [copy.deepcopy(m) if mount["name"] in m.name else m for m in platforms()]
		for mesh in meshes:
			if mount["name"] in mesh.name:
				mesh.points = [(x, y, z + 0.4) for x, y, z in mesh.points]
		self.assertEqual({name for name, *_ in standing(meshes, mounts)}, {mount["name"]})


class Sheets(unittest.TestCase):
	def test_a_strip_thinner_than_a_texel_is_painted_and_lit_all_over(self):
		# 0.6 of a texel wide, running from between two rows' middles into the next, on a sheet 32 texels across
		soup = sheets.Soup()
		a, b, c, d = (np.array(p) / 32 for p in ((2, 5.6), (28, 6.6), (28, 7.2), (2, 6.2)))
		soup.uv, soup.wears, soup.island = np.array([[a, b, c], [a, c, d]]), ["hull", "hull"], np.array([0, 0])
		soup.places, soup.normals = np.zeros((2, 3, 3)), np.tile([0.0, 1, 0], (2, 3, 1))
		baked = np.where(sheets.raster(soup, "hull", (32, 32))[0] >= 0, 200, 0).astype(np.uint8)   # the bake leaves what no middle lies on black
		white = lambda y, x, t, where, normal, light, texel: (np.ones((len(t), 3)), np.ones(len(t)), np.zeros(len(t)), np.zeros(len(t)))
		colour, surface, _ = sheets.painted(soup, "hull", (32, 32), np.ones(2), baked, white, (0, 0, 0))
		x, y = np.concatenate([np.random.default_rng(3).dirichlet([1, 1, 1], 400) @ uv for uv in soup.uv * 32]).astype(int).T
		self.assertTrue((baked[y, x] == 0).any())   # the middles alone leave some of it bare
		self.assertEqual(set(colour[y, x].ravel().tolist()), {255})
		self.assertEqual(set(surface[y // 2, x // 2, 0].tolist()), {200})

	def test_a_dark_paint_does_not_ripple_beside_the_blank(self):
		# an island of her bottom's red with slanting edges, on a sheet whose blank is her grey, through JPEG as the build writes it
		soup = sheets.Soup()
		a, b, c = (np.array(p) / 64 for p in ((9, 7), (55, 21), (23, 57)))
		soup.uv, soup.wears, soup.island = np.array([[a, b, c]]), ["hull"], np.array([0])
		soup.places, soup.normals = np.zeros((1, 3, 3)), np.tile([0.0, 1, 0], (1, 3, 1))
		red = lambda y, x, t, where, normal, light, texel: (np.tile([0.17, 0.035, 0.03], (len(t), 1)), np.full(len(t), 0.7), np.zeros(len(t)), np.zeros(len(t)))
		mine, moved = sheets.raster(soup, "hull", (64, 64))[0] >= 0, {}
		for fill in (True, False):
			with tempfile.TemporaryDirectory() as folder:
				made = sheets.pictures(soup, {"hull": (64, 64)}, np.ones(1), None, {"hull": lambda: red}, (0.42, 0.45, 0.45), folder, fill=fill)
				tones = np.asarray(Image.open(made["hull"][0])).astype(int)[mine]
			moved[fill] = np.abs(tones - np.median(tones, 0)).max()
		self.assertLessEqual(moved[True], 1)
		self.assertGreater(moved[False], 5)

	def test_a_metal_painted_as_one_value_is_written_as_one(self):
		# her bronze over the whole of a sheet, its roughness and shading uneven from texel to texel as hers are, at the build's quality and at 90
		soup, bronze, random = sheets.Soup(), paint.METAL["bronze"], np.random.default_rng(5)
		soup.uv, soup.wears, soup.island = np.array([[(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 1), (0, 1)]], float), ["hull", "hull"], np.array([0, 0])
		soup.places, soup.normals = np.zeros((2, 3, 3)), np.tile([0.0, 1, 0], (2, 3, 1))
		sky = {"hull": random.normal(200, 24, (128, 128)).clip(0, 255).astype(np.uint8)}
		rough = random.normal(paint.ROUGH["bronze"], 0.08, (128, 128))
		metal = lambda y, x, t, where, normal, light, texel: (np.full((len(t), 3), 0.4), rough[y, x], np.full(len(t), bronze), np.zeros(len(t)))
		off = {}
		for quality in (build.QUALITY, (93, 90, 94)):
			with tempfile.TemporaryDirectory() as folder:
				made = sheets.pictures(soup, {"hull": (128, 128)}, np.ones(2), sky, {"hull": lambda: metal}, (0.42, 0.45, 0.45), folder, quality=quality, fill=True)
				off[quality[1]] = np.abs(np.asarray(Image.open(made["hull"][1])).astype(int)[..., 2] - round(bronze * 255)).max()
		self.assertLessEqual(off[build.QUALITY[1]], 5)
		self.assertGreater(off[90], 10)


	def test_paint_families_are_packed_apart(self):
		# the same boxes by turns of two paints: packed together, one's colour runs into the other's drawn an eighth as large; packed by family, not
		boxes, share, families = np.tile([[9.0, 5.0], [4.0, 7.0], [2.0, 3.0]], (200, 1)), np.ones(600), np.arange(600) % 2
		worst = {}
		for group in (None, families):
			at, turned, scale = sheets.place(boxes, share, 512, group)
			need = np.ceil(boxes * scale).astype(int)
			need[turned] = need[turned][:, ::-1]
			island = np.full((512, 512), -1)
			for k, ((x, y), (wide, high)) in enumerate(zip(at.tolist(), need.tolist())):
				island[y:y + high, x:x + wide] = k
			tones = np.array([(123, 52, 49), (171, 178, 177)], np.uint8)
			picture = np.where((island >= 0)[..., None], tones[families[island]], 0).astype(np.uint8)
			picture = sheets.filled(picture, island < 0)
			off, size, _ = shipcheck.bled(island, picture)
			worst[group is None] = size[off > 40].sum() / size.sum()
		self.assertEqual(worst[False], 0)
		self.assertGreater(worst[True], 0.05)


class Room(unittest.TestCase):
	# How far a mount may train and tilt among what stands about it (../firing.py): a barrel of two metres, a metre up, over a small body
	mount = {"name": "gun", "pivot": [0, 0, 0], "trunnion": [0, 1, 0], "axis": [0, 0, 1], "heading": 0, "travel": {"train": [-150, 150], "elevation": [-10, 60]}, "tilt": 0}
	lines = [[b, -10.0] for b in range(-150, 151, 5)]

	@staticmethod
	def box(low, high):
		x, y, z = zip(low, high)
		c = np.array([(x[i], y[j], z[k]) for i in (0, 1) for j in (0, 1) for k in (0, 1)], float)
		return c[[(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]]

	def cleared(self, *stands):
		pieces = [self.box((-0.3, 0, -0.3), (0.3, 0.8, 0.3)), self.box((-0.4, 0.9, -0.1), (2, 1.1, 0.1)), *(self.box(*s) for s in stands), self.box((-9, -3, -9), (9, -2, 9))]
		owner = np.repeat(np.arange(len(pieces)), 12)
		return firing.cleared([(self.mount, owner == 0, owner == 1, self.lines)], np.concatenate(pieces))[0]

	def test_nothing_about(self):
		self.assertEqual(self.cleared(), (self.lines, [-150, 150]))

	def test_a_wall_beside_and_a_roof_over(self):
		found, train = self.cleared(((-4, 0, -1.6), (4, 1.3, -1.5)), ((-4, 2, 0.5), (4, 2.1, 4)))   # the wall to port, the roof to starboard
		at = {b: v for b, *v in found}
		self.assertEqual(train, [-150, 150])
		self.assertEqual(at[0], [-10.0])
		self.assertTrue(15 < at[90][0] < 18 and len(at[90]) == 1, at[90])   # over the wall's head: 0.3 m up at 1.5 m out, by the barrel's lower side, 0.1 m under its middle: 15.1 degrees
		self.assertTrue(-10 == at[-90][0] and 22 < at[-90][1] < 28, at[-90])   # a metre over the trunnion, 2 m out, by its upper side

	def test_a_post_the_body_meets(self):
		found, train = self.cleared(((-0.05, 0, -0.45), (0.05, 0.7, -0.35)))   # inside the reach of the body's corners, not of its faces
		self.assertTrue(-45 < train[0] < 0 < train[1] < 45, train)
		self.assertEqual({b for b, *_ in found}, set(range(5 * math.ceil(train[0] / 5), math.floor(train[1]) + 1, 5)))

	def test_a_ring_its_corners_pass_over(self):
		# it stands sunk a little in a plate, and its foot's corners reach a rim of the plate only as it turns: no bar to turning
		stand, rim = ((-0.25, -0.1, -0.25), (0.25, 0.01, 0.25)), ((0.31, -0.1, -0.2), (0.45, 0.01, 0.2))
		self.assertEqual(self.cleared(stand, rim), (self.lines, [-150, 150]))
		self.assertNotEqual(self.cleared(stand, (rim[0], (0.45, 0.2, 0.2)))[1], [-150, 150])   # one that stands up is

	def test_a_line_only_the_barrel_holds_up(self):
		# no shot meets the wall beside the muzzle, but the barrel does: the check must not call its line held too high
		wall, barrel = self.box((-4, 0, -1.6), (4, 1.3, -1.5)), self.box((-0.4, 0.9, -0.1), (2, 1.1, 0.1))
		turned = np.stack([barrel[..., 2], barrel[..., 1], -barrel[..., 0]], -1)
		self.assertTrue(shipcheck.touching(turned, wall))
		self.assertTrue(shipcheck.touching(wall, turned))
		self.assertFalse(shipcheck.touching(turned + (0, 0.5, 0), wall))


class Broken(unittest.TestCase):
	# Each case: the check, what to break, and the words of the rows that must then fail
	def setUp(self):
		self.ship = check.ship(MODEL, copy.deepcopy(POINTS))
		self.points = self.ship.points

	def failing(self, name):
		return [what for what, good, _ in check.CHECKS[name](self.ship) if not good]

	def only(self, kind, *names):
		self.points[kind] = [m for m in self.points[kind] if m["name"] in names]

	def move(self, node, by, where=None):
		t = self.ship.parts[node] = self.ship.parts[node].copy()
		mine = slice(None) if where is None else where(t)
		self.assertTrue(where is None or mine.any(), "nothing there to move")
		t[mine] += by
		self.ship.whole = np.concatenate(list(self.ship.parts.values()))

	def breaks(self, name, words):
		found = self.failing(name)
		self.assertTrue([w for w in found if words in w], f"{words!r} not among {found}")

	def test_names_and_hinges(self):
		def lost(p): del p["joints"]["barricade_port"]
		def moved(p): p["mounts"][0]["trunnion"][1] += 0.05
		def unrested(p): p["joints"]["radar_roof_turn"]["keys"] = [[0, 0.5], [1, 6.5]]
		def astray(p): p["radars"][0]["centre"][0] += 0.2
		for edit, words in ((lost, "joints named"), (moved, "hinges where"), (unrested, "keys rest"), (astray, "turns about its own middle")):
			with self.subTest(words):
				self.setUp()
				edit(self.points)
				self.breaks("nodes", words)

	def test_sizes(self):
		bow, high = lambda t: (t[..., 0] > 100) & (np.abs(t[..., 1] - check.D) < 0.05), lambda t: (t[..., 1] > 40).all(1)   # corners, since the deck is cut into few triangles
		for node, by, where, words in (("hull", (2, 0, 0), bow, "the deck's corners"), ("hull", (0, 0.1, 0), None, "the deck lies level"), ("hull", (0, 0.1, 0), None, "keel"), ("hull", (0, 0.4, 0), None, "waterline"), ("island", (0.2, 0, 0), None, "the island's corners"), ("island", (0, 13, 0), high, "mast's head")):
			with self.subTest(words):
				self.setUp()
				self.move(node, by, where)
				self.breaks("sizes", words)

	def test_what_moves_under_water(self):
		def reverse(name): self.points["joints"][name]["keys"] = [[k, -v] for k, v in self.points["joints"][name]["keys"]]
		def edit(name, key, value): self.points["joints"][name][key] = value
		def mirrored():   # the other side's screw, driven as this side's is
			t = self.ship.parts["propeller_port_inner_turn"]
			self.ship.parts["propeller_port_inner_turn"] = ((t - self.ship.place["propeller_port_inner_turn"]) * (1, 1, -1) + self.ship.place["propeller_port_inner_turn"])[:, ::-1]
		def narrower(): self.points["hull"]["screws"]["diameter"] -= 0.2
		screw, rudder = "propeller_starboard_outer_turn", "rudder_port"
		for change, words in ((lambda: reverse(screw), "drive the water aft"), (mirrored, "drive the water aft"), (lambda: reverse(screw), "outward over the top"), (lambda: edit(screw, "rate", -160), "a rate"), (narrower, "as wide and as far out"),
			(lambda: self.move(screw, (0, 0.1, 0)), "about its own middle"), (lambda: self.move(screw, (0, 0, 0.1)), "about its own middle"), (lambda: reverse(rudder), "tail goes to port"), (lambda: edit(rudder, "pace", 0), "a pace"),
			(lambda: self.move(rudder, (0, 0.3, 0)), "clear of her"), (lambda: self.move(rudder, (0, -0.5, 0)), "clear of her"), (lambda: edit(rudder, "axis", [0, -0.98, 0.2]), "clear of her"),
			(lambda: edit(screw, "axis", [round(v, 3) for v in self.points["joints"][screw]["axis"]]), "runs true")):
			with self.subTest(words):
				self.setUp()
				change()
				self.breaks("below", words)

	def test_a_region_round_open_water(self):
		def wide(r): r["prisms"][:] = [{**p, "outline": [[x, z * 1.1] for x, z in p["outline"]]} for p in r["prisms"]]
		def short(r): del r["prisms"][0:3]
		for name, change in (("steering", wide), ("bow", wide), ("magazine", short)):
			with self.subTest(name, change=change.__name__):
				self.setUp()
				change(next(r for r in self.points["regions"] if r["name"] == name))
				self.breaks("filled", f"{name}: holds as much")

	def test_a_shuttle_beside_its_slot(self):
		joint = self.points["joints"]["catapult_1_shuttle"]
		joint["axis"] = [round(v, 3) for v in joint["axis"]]
		self.breaks("gear", "catapult_1: its shuttle keeps to its slot")

	def test_a_light_inside_the_deck(self):
		self.points["lights"]["outline"]["positions"][13][2] += 2.7
		self.breaks("gear", "outline lights clear of the deck")

	def test_a_longer_and_a_wider_deck(self):
		self.move("hull", (2, 0, 0), lambda t: (t[..., 0] > 100) & (np.abs(t[..., 1] - check.D) < 0.05))
		self.breaks("sizes", "bow to round-down")
		self.setUp()
		self.ship.parts["hull"] = self.ship.parts["hull"] * (1, 1, 1.02)
		self.breaks("sizes", "port edge to starboard")

	def test_how_high_she_keeps_water_out(self):
		def short(line): del line[20:]
		def high(line): line[:] = [[x, y + 0.6 if y < 8.5 else y] for x, y in line]
		def low(line): line[:] = [[x, y - 0.6 if y < 8.5 else y] for x, y in line]
		for change, words in ((short, "whole length"), (high, "hangar_after"), (low, "hangar_forward")):
			with self.subTest(words):
				self.setUp()
				change(self.points["hull"]["tight"])
				self.breaks("tight", words)

	def test_plates_that_do_not_meet_corner_to_corner(self):
		# large plates cut in two from half way along a side, their neighbours there left whole: in her hull, and in a part that moves
		def halved(name, count):
			t = self.ship.parts[name]
			large = np.argsort(-np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1))[:count]
			one, two, across = t[large].swapaxes(0, 1)
			half = (one + two) / 2
			self.ship.parts[name] = np.concatenate([np.delete(t, large, 0), np.stack([one, half, across], 1), np.stack([half, two, across], 1)])
		for name in ("hull", max(self.ship.joints, key=lambda n: len(self.ship.parts.get(n, ())))):
			with self.subTest(name):
				self.setUp()
				halved(name, 200)
				self.breaks("seams", "corner to corner")

	def test_the_bow(self):
		def apart(t): t[(t[..., 0].min(1) > 130) & (t[..., 1].max(1) < -2.5)] += (0.3, 0, 0)   # a bulb of its own, pushed into the hull
		def creased(t): t[(t[..., 0] > 135) & (t[..., 1] < 0)] *= (1, 1, 1.6)
		def cornered(t): t[..., 1] = np.where(t[..., 0] > 145, np.round(t[..., 1] / 0.8) * 0.8, t[..., 1])
		def fat(t): t[t[..., 1] < 0] *= (1, 1, 1.15)
		def thin(t): t[(t[..., 0] > 125) & (t[..., 1] < -1.7)] *= (1, 1, 0.5)
		for change, name, words in ((apart, "bow", "one closed skin"), (creased, "bow", "no crease"), (cornered, "bow", "bulb round"), (fat, "bow", "displaces"), (thin, "photos", "lie on her")):
			with self.subTest(words):
				self.setUp()
				t = self.ship.parts["hull"] = self.ship.parts["hull"].copy()
				change(t)
				self.assertTrue((t != self.ship.model.parts()["hull"]).any(), "nothing there to change")
				self.ship.whole = np.concatenate(list(self.ship.parts.values()))
				self.breaks(name, words)

	def test_the_hull_creased_under_water(self):
		# the shading the build before it was found on: a limit of 14 degrees, which her bilge's and her bulb's steps pass
		model = self.ship.model = copy.copy(MODEL)
		model.normals = [list(n) for n in MODEL.normals]
		places = [(i, k) for i, mesh in enumerate(model.meshes) for k, (_, material) in enumerate(mesh) if material == "hull"]
		faces = np.concatenate([model.meshes[i][k][0] for i, k in places])
		made = sheets.normals(types.SimpleNamespace(places=faces, nodes=["hull"], node=["hull"] * len(faces), smooth=[math.cos(math.radians(14))] * len(faces)))
		for i, k in places:
			model.normals[i][k], made = made[:len(model.meshes[i][k][0])], made[len(model.meshes[i][k][0]):]
		self.breaks("bow", "one curve under the water")

	def test_gear(self):
		def seat(p): p["catapults"][0]["shuttle"][1] += 0.05
		def aside(p): p["catapults"][1]["heading"] += 0.3
		def hinge(p): p["catapults"][2]["deflector"]["x"] += 0.2
		def wire(p): p["landing"]["wires"][2]["ends"][0][0] += 0.3
		def notch(p): p["elevators"][0]["outline"][0][0] += 0.02
		def down(p): p["joints"]["elevator_2"]["keys"][-1][1] -= 1
		def lens(p): p["lens"]["position"][1] += 0.8
		def lamp(p): p["lights"]["flood"]["positions"][3][0] += 0.6
		def unlit(p): p["lights"]["flood"]["positions"] = []
		def sunk(p): p["lights"]["flood"]["wash"][0]["from"][1] = check.D - 0.03
		def aimed(p): p["lights"]["flood"]["wash"][1]["aim"][2] = -60
		def behind(p): p["lights"]["flood"]["wash"][0]["aim"][0] = -90
		def none(p): del p["lights"]["flood"]["wash"]
		def narrow(p): [w.pop("spread") for w in p["lights"]["flood"]["wash"]]
		def row(p): p["lights"]["edge"]["positions"][0][0] -= 30
		def parked(p): p["parking"]["z"] = 33
		def solid(p): p["island"]["prisms"][0]["outline"][0][0] += 1.5
		for edit, words in ((seat, "bar's seat"), (aside, "runs down its track"), (hinge, "deflector's hinge"), (wire, "wire leaves its sheave"), (notch, "closes its notch"), (down, "goes down to the hangar"), (lens, "aid's lamps on the model"), (lamp, "flood lights"), (unlit, "flood lights"), (sunk, "deck's own light"), (aimed, "deck's own light"), (behind, "deck's own light"), (none, "deck's own light"), (narrow, "all but a corner"), (row, "edge lights"), (parked, "parking place"), (solid, "island's solids")):
			with self.subTest(words):
				self.setUp()
				edit(self.points)
				self.breaks("gear", words)

	def test_gear_on_the_model(self):
		self.move("catapult_1_deflector", (0, 0.04, 0))
		self.breaks("gear", "lies flush")
		self.setUp()
		d = self.points["catapults"][0]["deflector"]
		x, z = d["x"] - d["depth"] / 2, d["z"]
		self.ship.parts["hull"] = np.concatenate([self.ship.parts["hull"], [[(x - 2, check.D, z - 2), (x + 2, check.D, z - 2), (x, check.D, z + 3)]]])
		self.breaks("gear", "not decked over")
		self.setUp()
		x, z = np.mean(self.points["elevators"][0]["outline"], 0)
		self.ship.parts["hull"] = np.concatenate([self.ship.parts["hull"], [[(x - 1, 13, z), (x + 1, 13, z), (x, 13, z + 1)]]])   # a shelf under its middle
		self.breaks("gear", "elevator_1: passes through nothing")
		self.setUp()
		self.only("mounts", "launcher_bow_port")   # a bar behind its box, met only as that comes down with the muzzles nearly at their highest
		x, y, z = self.ship.place["launcher_bow_port_elevation"]
		(ahead, _, side), low = shipcheck.compass(self.points["mounts"][0]["heading"]), self.ship.place["launcher_bow_port_train"][1]
		bar = [(x - 0.55 * ahead + k * side, low + h, z - 0.55 * side - k * ahead) for k, h in ((-0.8, 0.3), (0.8, 0.3), (0.0, 0.25))]
		self.ship.parts["launcher_bow_port_train"] = np.concatenate([self.ship.parts["launcher_bow_port_train"], [bar]])
		self.breaks("gear", "hq10: what lifts meets")
		self.setUp()
		x, y, z = self.points["lens"]["position"]
		self.ship.whole = np.concatenate([self.ship.whole, [[(x - 9, y - 4, z - 6), (x - 9, y - 4, z + 6), (x - 9, y + 9, z)]]])
		self.breaks("gear", "seen from the approach")

	def test_muzzles(self):
		self.only("mounts", "cannon_bow_port")
		self.points["mounts"][0]["muzzles"][0][0] -= 0.4
		self.breaks("muzzles", "barrels' ends")
		self.setUp()
		self.only("mounts", "launcher_bow_port")   # its tubes are open: only a ray along their wall meets them
		for muzzle in self.points["mounts"][0]["muzzles"]:
			muzzle[2] += 0.4
		self.breaks("muzzles", "barrels' ends")
		self.setUp()
		self.only("mounts", "launcher_quarter_port")
		joint = self.points["joints"]["launcher_quarter_port_elevation"]
		joint["axis"] = [-a for a in joint["axis"]]
		self.breaks("muzzles", "follow the joints")

	def test_a_launchers_covers(self):
		name = "launcher_quarter_starboard"
		m = next(m for m in self.points["mounts"] if m["name"] == name)
		way, mouths = shipcheck.compass(m["heading"]), np.array(m["muzzles"], float)
		def on(t, k): return np.linalg.norm((t - mouths[k]).mean(1) - ((t - mouths[k]).mean(1) @ way)[:, None] * way, axis=1) < 0.13
		def lid(k, depth):   # a plate across a tube, as far in from its cover's crown
			side, up, at = np.cross(way, (0, 1, 0)), np.array([0, 1.0, 0]), mouths[k] - way * depth
			return np.array([[at - side - up, at + side - up, at + up * 2]]) * 1.0
		def bare(parts): parts[f"{name}_covers"] = parts[f"{name}_covers"][~on(parts[f"{name}_covers"], 7)]
		def one(parts): parts[f"{name}_covers"] = np.concatenate([parts[f"{name}_covers"], lid(3, 0.03)])
		def shut(parts): parts[f"{name}_elevation"] = np.concatenate([parts[f"{name}_elevation"], lid(3, 0.065)])
		def endless(parts): parts[f"{name}_elevation"] = parts[f"{name}_elevation"][~(on(parts[f"{name}_elevation"], 5) & (((parts[f"{name}_elevation"] - mouths[5]) @ way).max(1) < -0.4))]
		for change, words in ((bare, "a cover to each tube"), (one, "clear of the next"), (shut, "open behind it"), (endless, "open behind it")):
			with self.subTest(change.__name__):
				self.setUp()
				before = {k: len(t) for k, t in self.ship.parts.items()}
				change(self.ship.parts)
				self.assertNotEqual(before, {k: len(t) for k, t in self.ship.parts.items()}, "nothing was changed")
				self.breaks("covers", words)
		self.setUp()
		for m in self.points["mounts"]:
			m.pop("covers", None)
		self.breaks("covers", "ride what lifts")

	def test_lines_of_fire(self):
		self.only("mounts", "cannon_bow_port")
		self.points["mounts"][0]["clear"] += [[-90, 0.0]]
		self.breaks("clear", "free along every line")
		self.setUp()
		self.only("mounts", "cannon_bow_port")
		m = self.points["mounts"][0]
		m["clear"] = [[b, 40.0] for b, *_ in m["clear"] if 30 <= b <= 90]
		self.breaks("clear", "held higher")

	def test_arrays(self):
		self.only("arrays", "array_large_forward_port")
		a = self.points["arrays"][0]
		a["centre"] = (np.array(a["centre"]) + np.array(a["normal"]) * 0.1).tolist()
		self.breaks("arrays", "on its face")
		for key, value, words in (("clear", [[150, 5.0]], "sees along"), ("height", a["height"] + 1, "as large as"), ("clear", [[b, max(e, 40.0)] for b, e in a["clear"]], "sees level ahead")):
			with self.subTest(words):
				self.setUp()
				self.only("arrays", "array_large_forward_port")
				self.points["arrays"][0][key] = value
				self.breaks("arrays", words)
		self.setUp()
		self.only("arrays", "array_large_forward_port")   # a plate before the whole of it, where a rope or a pole would leave most of it seeing
		a = self.points["arrays"][0]
		c, n = np.array(a["centre"]), np.array(a["normal"])
		side = np.cross((0, 1, 0), n)
		side, up = side / np.linalg.norm(side) * 4, np.cross(n, side / np.linalg.norm(side)) * 4
		for wide, blocked in ((0.02, False), (1, True)):
			self.setUp()
			self.only("arrays", "array_large_forward_port")
			at = c + n * 2
			plate = [[at - side * wide - up, at + side * wide - up, at + side * wide + up], [at - side * wide - up, at + side * wide + up, at - side * wide + up]]
			self.ship.whole = np.concatenate([self.ship.whole, plate])
			self.assertEqual(any("sees along" in w for w in self.failing("arrays")), blocked)

	def test_regions(self):
		def crossing(p):
			q = next(q for r in p["regions"] if r["name"] == "fuel" for q in r["prisms"])
			q["outline"] = [[x + 6, z] for x, z in q["outline"]]
		def lost(p): p["regions"] = [r for r in p["regions"] if r["name"] != "hangar"]
		def twice(p): p["regions"][0]["holds"].append("cannon_bow_port")
		def outside(p): p["mounts"][0]["pivot"][0] += 15
		def shared(p): next(r for r in p["regions"] if r["name"].startswith("array_"))["holds"].append("steering")
		def copied(p): p["regions"][1]["name"] = p["regions"][0]["name"]
		for edit, words in ((crossing, "regions apart"), (lost, "her plating within them"), (lost, "held, and once"), (twice, "held, and once"), (outside, "inside the region"), (shared, "alone in its region"), (copied, "named once")):
			with self.subTest(f"{edit.__name__}: {words}"):
				self.setUp()
				edit(self.points)
				self.breaks("regions", words)

	def test_a_weapon_in_a_region_of_hers(self):
		def held(p, name="launcher_bow_port", by="catapults_bow"):
			p["regions"].remove(next(r for r in p["regions"] if r["name"] == name))
			next(r for r in p["regions"] if r["name"] == by)["holds"].append(name)
		def alone(p): held(p, "cannon_bow_port", "forecastle")   # which holds nothing else, but is far larger than the gun
		def aside(p):
			q = next(r for r in p["regions"] if r["name"] == "launcher_quarter_starboard")["prisms"][0]
			q["outline"] = [[x + 1.2, z] for x, z in q["outline"]]
		def wide(p):
			q = next(r for r in p["regions"] if r["name"] == "decoy_waist_after_port")["prisms"][0]
			q["bottom"] -= 12
		for edit, words in ((held, "alone in its region"), (alone, "its turning body"), (aside, "its turning body"), (wide, "its turning body")):
			with self.subTest(edit.__name__):
				self.setUp()
				edit(self.points)
				self.breaks("weapons", words)

	def test_the_island_a_little_aft(self):
		self.move("island", (-0.5, 0, 0))
		self.breaks("photos", "lie on her")
		self.setUp()
		self.move("hull", (0, 0, 0.3))
		self.breaks("photos", "closely")

	def test_a_dome_too_small(self):
		at = np.array(json.loads((HERE / "photos.json").read_text())["points"]["dome_aft_port_centre"]["at"])
		inside = lambda t: np.linalg.norm(t.mean(1) - at, axis=1) < 1.3
		t = self.ship.parts["island"]
		mine = inside(t)
		self.assertTrue(mine.any(), "no dome there")
		t = self.ship.parts["island"] = t.copy()
		t[mine] = at + (t[mine] - at) * 0.6
		self.ship.whole = np.concatenate(list(self.ship.parts.values()))
		self.breaks("photos", "lie on her")

	def test_a_known_miss_that_fits(self):
		at = json.loads((HERE / "photos.json").read_text())["points"]["whip_1_top_port"]["at"]
		self.ship.whole = np.concatenate([self.ship.whole, np.array([[at, np.add(at, (0.1, 0, 0)), np.add(at, (0, 0.1, 0))]])])
		self.breaks("photos", "still miss")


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

	def test_a_place_off_its_sheet(self):
		k = next(k for k, (_, m) in enumerate(self.model.meshes[0]) if m in check.SHEETS)
		self.model.uvs[0][k][0, 0, 0] = 1.2
		self.assertIn("sheets' places within them", self.rows())


def quad(*corners):
	a, b, c, d = corners
	return [[a, b, c], [a, c, d]]


def block(low, high):
	# A box's twelve triangles, each facing out
	out = []
	for a in range(3):
		b, c = (a + 1) % 3, (a + 2) % 3
		for s in (0, 1):
			ring = np.zeros((4, 3))
			ring[:, a], ring[:, b], ring[:, c] = (low, high)[s][a], [(low, high)[u][b] for u in (0, 1, 1, 0)], [(low, high)[v][c] for v in (0, 0, 1, 1)]
			out += quad(*(ring if s else ring[::-1]))
	return np.array(out, float)


class Holes(unittest.TestCase):
	# Walls seen from their backs (check.backs)
	def found(self, triangles):
		return [what for what, good, _ in check.check_backs(types.SimpleNamespace(model=types.SimpleNamespace(meshes=[[(triangles, "hull")]]))) if not good]

	def test_a_slot_in_a_hollow_body(self):
		# 12 m long, 5 by 4, blocks about it to make up a ship's count of faces: whole; without one side; and with that side 50 mm short of its roof over 3 m
		whole = np.concatenate([block((14 + k % 10, 0, k // 10), (14.5 + k % 10, 0.5, k // 10 + 0.5)) for k in range(100)] + [block((0, 0, 0), (12, 4, 5))])
		side = (whole[..., 2] == 5).all(1) & (whole[..., 0] <= 12).all(1)
		self.assertEqual(side.sum(), 2)
		self.assertEqual(self.found(whole), [])
		self.assertEqual(self.found(whole[~side]), ["no wall seen from its back"])
		short = quad((0, 0, 5), (3, 0, 5), (3, 3.95, 5), (0, 3.95, 5)) + quad((3, 0, 5), (12, 0, 5), (12, 4, 5), (3, 4, 5))
		self.assertEqual(self.found(np.concatenate([whole[~side], np.array(short, float)])), ["no wall seen from its back"])
		self.assertEqual(self.found(whole[-12:]), ["no wall seen from its back"])   # next to nothing looked at is no pass


class Clean(unittest.TestCase):
	# The clean-up (thin.py)
	def test_a_pose_moves_each_part_as_its_joint_does(self):
		plate = quad((2, 0, -1), (6, 0, -1), (6, 0, 1), (2, 0, 1))
		nodes = {"gun_train": (None, (1, 0, 0)), "gun_elevation": ("gun_train", (2, 0, 0)), "flap": (None, (2, 0, 0)), "flap_foot": (None, (0, 0, 0))}
		joints = {"gun_train": {"motion": "rotate", "axis": [0, 1, 0], "keys": [[-90, -math.pi / 2], [90, math.pi / 2]]},
			"gun_elevation": {"motion": "rotate", "axis": [0, 0, 1], "keys": [[-10, -0.2], [90, math.pi / 2]]},
			"flap": {"motion": "rotate", "axis": [0, 0, 1], "keys": [[0, 0], [4, 0], [8, math.pi / 2]]},
			"flap_foot": {"motion": "slide", "axis": [0, 1, 0], "keys": [[0, 0], [math.pi / 2, 3]], "follows": "flap"}}
		soup = types.SimpleNamespace(places=np.array(plate * 4, float), node=[n for n in nodes for _ in range(2)], nodes=nodes)
		reach = lambda t: [(t.reshape(-1, 3).min(0).round(4) + 0.0).tolist(), (t.reshape(-1, 3).max(0).round(4) + 0.0).tolist()]
		train, elevation, flap, foot = map(reach, np.split(thin.posed(soup, (140, 1.0, 1.0), joints), 4))
		self.assertEqual(train, [[0, 0, -5], [2, 0, -1]])   # no further round than its stop
		self.assertEqual(elevation, [[0, 0, -1], [2, 4, -1]])   # the barrel lifted on its own hinge, then turned with the mount
		self.assertEqual(flap, [[2, 0, -1], [2, 4, 1]])
		self.assertEqual(foot, [[2, 3, -1], [6, 3, 1]])   # as far as what it follows has gone
		half = np.split(thin.posed(soup, (0, None, 0.5), joints), 4)
		self.assertTrue(all(np.allclose(t, plate) for t in half))   # every mount at rest, and the flap not yet begun

	def test_a_face_seen_past_anothers_back_stays(self):
		wall, plate = quad((0, 0, 0), (0, 4, 0), (0, 4, 4), (0, 0, 4)), np.array(quad((0.3, -30, -30), (0.3, -30, 34), (0.3, 34, 34), (0.3, 34, -30)), float)
		lump = [t for a in range(3) for s in (0, 2) for t in quad(*(np.roll((s, *c), a) + (100, 0, 0) for c in ((0, 0), (0, 2), (2, 2), (2, 0))[:: 1 if s == 0 else -1]))]   # something clear of both that faces every way
		way = lambda t: np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
		wall = np.array(wall, float)
		wall = wall if way(wall)[0, 0] > 0 else wall[:, ::-1]
		for towards, stays in ((-1, True), (1, False)):
			soup = sheets.Soup()
			soup.places = np.concatenate([wall, plate if way(plate)[0, 0] * towards > 0 else plate[:, ::-1], np.array(lump, float)])
			count = len(soup.places)
			soup.node, soup.paint, soup.wears, soup.smooth = ["hull"] * count, ["grey"] * count, ["hull"] * count, [2.0] * count
			with self.subTest(f"the plate faces {towards}"):
				self.assertEqual(len(thin.fronted(soup, np.arange(count) < 2)) == 2, stays)

	def test_a_face_given_up_that_shows_through_a_gap_comes_back(self):
		# the floor of a box 2 m square, under a lid in two halves a hand's breadth apart, or whole; it stands out past the sides, so that no line slips in at the corner
		def facing(ring, way):
			made = np.array(quad(*ring), float)
			return made if np.cross(made[0, 1] - made[0, 0], made[0, 2] - made[0, 0]) @ way > 0 else made[:, ::-1]
		floor = facing(((0, 0, 0), (2, 0, 0), (2, 0, 2), (0, 0, 2)), (0, 1, 0))
		sides = [facing(((x, 0, 0), (x, 0, 2), (x, 0.3, 2), (x, 0.3, 0)), (x - 1, 0, 0)) for x in (0, 2)] + [facing(((0, 0, z), (2, 0, z), (2, 0.3, z), (0, 0.3, z)), (0, 0, z - 1)) for z in (0, 2)]
		for halves, back in (((-0.1, 0.96), (1.04, 2.1)), True), (((-0.1, 2.1),), False):
			lid = [facing(((a, 0.3, -0.1), (b, 0.3, -0.1), (b, 0.3, 2.1), (a, 0.3, 2.1)), (0, 1, 0)) for a, b in halves]
			places = np.concatenate([floor, *sides, *lid])
			soup, count = types.SimpleNamespace(places=places, node=["hull"] * len(places), nodes={"hull": (None, (0, 0, 0))}), len(places)
			with self.subTest(halves=halves), unittest.mock.patch.object(thin, "POSES", ((0, None, 0.0),)):
				again = thin.missed(soup, np.arange(count) >= 2, np.ones(count, bool), {})
				self.assertEqual(again.tolist(), [back] * 2 + [False] * (count - 2))

	def test_a_face_that_shows_only_in_a_strip_along_its_edge_stays(self):
		# a floor 8 m by 5 under a block that ends 20 mm short of it along one side, or reaches as far past it
		floor = quad((0, 0, 0), (0, 0, 5), (8, 0, 5), (8, 0, 0))
		way = np.cross(np.subtract(floor[0][1], floor[0][0]), np.subtract(floor[0][2], floor[0][0]))
		floor = np.array(floor if way[1] > 0 else [t[::-1] for t in floor], float)
		for past, stays in ((-0.02, True), (0.02, False)):
			low, high = (-1, 0, -1), (9, 1, 5 + past)
			block = []
			for a in range(3):
				b, c = (a + 1) % 3, (a + 2) % 3
				for s in (0, 1):
					ring = []
					for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
						at = [0.0, 0.0, 0.0]
						at[a], at[b], at[c] = (low, high)[s][a], (low, high)[u][b], (low, high)[v][c]
						ring.append(tuple(at))
					block += quad(*ring)
			places = np.concatenate([floor, np.array(block, float)])
			with self.subTest(f"the block ends {past} m past the floor"):
				self.assertEqual(bool(thin.edged(places, np.arange(len(places)) < 2, np.ones(len(places), bool))[:2].any()), stays)


class Paint(unittest.TestCase):
	def test_another_paint_close_round_the_hulls_islands(self):
		# all that lies between them white, as another island's paint would be, packed that close
		picture = PICTURES["hull"].copy()
		picture[shipcheck.patches(MODEL, "hull", picture.shape[1::-1])[0] < 0] = 255
		found = [what for what, good, _ in shipcheck.check_bleed(check.ship(MODEL, POINTS), {"hull": picture}, {"hull": check.BLED["hull"]}) if not good]
		self.assertEqual(found, ["hull: its paints keep apart drawn small"])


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
	names = sys.argv[3:] or (["Facts", "Sheets", "Room", "Holes", "Clean", "Whole", "Broken", "Mesh", "Paint"] if MODEL else ["Facts", "Sheets", "Room", "Holes", "Clean"])   # or only the cases, or tests, named after the model
	suite = unittest.defaultTestLoader.loadTestsFromNames(names, sys.modules[__name__])
	sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
