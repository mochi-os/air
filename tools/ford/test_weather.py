# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for weather.py's rules, on the maps of a plain wall: a face 6 m wide
# and 6 m tall standing on the deck, facing starboard, each texel 5 cm.
#
# usage: python3 -I test_weather.py
import sys, unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import weather  # noqa: E402

DECK = 18.27
SIZE = 120


def wall(ao=None, base=DECK):
	# The maps of a wall at z 10, x 0-6, y base to base + 6, top row first
	rows, columns = np.mgrid[0:SIZE, 0:SIZE]
	x = columns / SIZE * 6.0
	y = base + 6.0 - rows / SIZE * 6.0
	position = np.stack([x, y, np.full_like(x, 10.0)], -1).astype(np.float32)
	normal = np.broadcast_to(np.array([0.0, 0.0, 1.0], np.float32), position.shape).copy()
	return {"position": position, "normal": normal, "ao": np.ones((SIZE, SIZE), np.float32) if ao is None else ao,
		"valid": np.ones((SIZE, SIZE), bool), "texel": np.float32(0.05)}


def facts(windows=()):
	return {"layout": {"deck": {"height": DECK, "outline": [[-50, -40], [50, -40], [50, 40], [-50, 40]], "thickness": 0.5},
		"hull": {"boot": 1.0},
		"island": {"panels": list(windows), "details": [], "prisms": []},
		"weathering": {"grey": [0.30, 0.32, 0.33], "groups": [GROUP]}}}


GROUP = {"material": "island", "plates": {"height": 1.8, "width": 3.0, "origin": DECK}, "frames": 0.6,
	"streaks": {"length": [1.0, 3.0], "share": 1.0, "rust": 0.5, "strength": 0.5}}


def at(maps, x, y):
	# the texel nearest (x, y) on the wall
	return int(round((DECK + 6.0 - y) / 6.0 * SIZE)), int(round(x / 6.0 * SIZE))


class Recorded(dict):
	# A dict that records the path of every key read from it or from the dicts in it
	def __init__(self, value, path, reads):
		super().__init__(value)
		self.path, self.reads = path, reads

	def __getitem__(self, key):
		return self.wrap(key, super().__getitem__(key))

	def get(self, key, default=None):
		return self.wrap(key, super().get(key, default))

	def wrap(self, key, value):
		self.reads.add(self.path + (key,))
		return Recorded(value, self.path + (key,), self.reads) if isinstance(value, dict) else value


class WeatherTest(unittest.TestCase):
	def test_reads_only_its_inputs(self):
		# what the rules read is what a build keys its cached atlases on: each
		# group's kind of fittings, with every part of the island, lettering,
		# sponsons, deck and hull it can read
		window = {"plane": "z=10", "x": [1.0, 2.0], "y": [DECK + 3.0, DECK + 3.5]}
		layout = facts([window])["layout"]
		layout["island"].update({"domes": [{"centre": [3, DECK + 5], "profile": [[DECK + 4, 1.0], [DECK + 5, 1.2]]}],
			"panels": [window], "details": [{"kind": "box", "centre": [1, DECK + 2, 10], "size": [1, 1, 1]}],
			"prisms": [{"outline": [[0, 9], [6, 9], [6, 11], [0, 11]], "top": DECK + 6}]})
		layout["lettering"] = {"cells": {}, "plates": []}
		layout["sponsons"] = [{"outline": [[0, 9], [6, 9], [6, 11], [0, 11]], "bottom": DECK + 1}]
		for material in ("island", "domes", "hull"):
			reads = set()
			group = dict(GROUP, material=material)
			weather.weather(wall(), group, Recorded({"layout": dict(layout, weathering={"grey": [0.3, 0.32, 0.33], "groups": [group]})}, (), reads))
			for path in reads:
				self.assertTrue(any(path[:len(q)] == q or q[:len(path)] == path for q in weather.INPUTS), (material, path))
				# its own group it is given: another group's spec never reaches it
				self.assertNotEqual(path[:3], ("layout", "weathering", "groups"), (material, path))
		self.assertEqual(sorted(weather.inputs({"layout": {"deck": {"height": 1}, "hull": {"boot": 2, "sections": []}}}).items())[:2],
			[("layout/deck", {"height": 1}), ("layout/hull/boot", 2)])

	def test_seams_are_darker_and_grooved(self):
		maps = wall()
		colour, height, _ = weather.weather(maps, GROUP, facts())
		# along the seam between the first two rows of plates, against the rows of
		# texels 15 cm either side of it, which average the plates' tones out
		seam = at(maps, 0, DECK + 1.8)[0]
		either = (colour[seam - 3].mean() + colour[seam + 3].mean()) / 2
		self.assertLess(colour[seam].mean(), either * 0.97)
		self.assertLess(height[seam].mean(), (height[seam - 3].mean() + height[seam + 3].mean()) / 2 - 0.1)

	def test_plates_differ_in_tone(self):
		colour, *_ = weather.weather(wall(), dict(GROUP, touchups=0.0), facts())   # no touch-ups, whose patches step too
		# across each upright seam the grey steps from one plate's tone to the
		# next's: texels 5 cm either side, down the plate's height, in the rows
		# above the grime's 2.5 m (the mottling barely changes over 10 cm)
		steps = []
		for (low, high), seams in (((2.6, 3.4), (1.5, 4.5)), ((3.8, 5.2), (3.0,))):
			r0, r1 = at(None, 0, DECK + high)[0], at(None, 0, DECK + low)[0]
			for x in seams:
				left, right = at(None, x - 0.05, 0)[1], at(None, x + 0.05, 0)[1]
				a, b = colour[r0:r1, left].mean(), colour[r0:r1, right].mean()
				steps.append(abs(a - b) / ((a + b) / 2))
		self.assertGreater(max(steps), 0.008)

	def test_touchups_patch_some_plates(self):
		plain, *_ = weather.weather(wall(), dict(GROUP, touchups=0.0), facts())
		patched, *_ = weather.weather(wall(), dict(GROUP, touchups=0.5), facts())
		changed = np.abs(patched - plain).sum(-1) > 1e-6
		self.assertGreater(changed.mean(), 0.05)
		self.assertLess(changed.mean(), 0.6)

	def test_streaks_run_down_from_a_sill_only(self):
		window = {"name": "w", "plane": "z=10", "x": [2.0, 4.0], "y": [DECK + 4.5, DECK + 5.5]}
		plain, *_ = weather.weather(wall(), GROUP, facts())
		streaked, *_ = weather.weather(wall(), GROUP, facts([window]))
		change = np.abs(streaked - plain).sum(-1)
		rows, columns = np.nonzero(change > 1e-6)
		self.assertTrue(len(rows))
		x = columns / SIZE * 6.0
		y = DECK + 6.0 - rows / SIZE * 6.0
		self.assertLessEqual(y.max(), DECK + 4.5 + 0.06)              # nothing above the sill
		self.assertGreaterEqual(x.min(), 2.0 - 0.3)                   # nor beside the window
		self.assertLessEqual(x.max(), 4.0 + 0.3)
		self.assertLess(streaked[change > 1e-6].sum(), plain[change > 1e-6].sum())   # darker where they run

	def test_occlusion_in_the_surface_map_not_the_paint(self):
		ao = np.ones((SIZE, SIZE), np.float32)
		ao[:, : SIZE // 2] = 0.3
		open_sky, *_ = weather.weather(wall(), GROUP, facts())
		colour, _, surface = weather.weather(wall(ao), GROUP, facts())
		half = SIZE // 2 - 4
		self.assertAlmostEqual(surface[:, :half, 0].mean(), 0.3, delta=0.01)
		self.assertAlmostEqual(surface[:, -half:, 0].mean(), 1.0, delta=0.01)
		# the paint there is no darker than its lodged dirt leaves it
		self.assertAlmostEqual(colour[:, :half].mean() / open_sky[:, :half].mean(), 1 - 0.7 * weather.LODGED, delta=0.005)
		np.testing.assert_allclose(colour[:, -half:], open_sky[:, -half:])

	def test_occlusion_settled(self):
		# the bake's ripple goes, a shadow's edge stays, and a stranger packed
		# beside a face lends it nothing
		rng = np.random.default_rng(1)
		ao = np.full((SIZE, SIZE), 0.8, np.float32)
		ao[:, SIZE // 2 :] = 0.2
		noisy = ao + rng.normal(0, 0.05, ao.shape).astype(np.float32)
		maps = wall()
		args = maps["position"], maps["normal"], maps["valid"], float(maps["texel"]), 32
		calm = weather.settled(noisy, *args)
		inner = np.s_[4:-4, 4 : SIZE // 2 - 4]
		self.assertLess(calm[inner].std(), noisy[inner].std() * 0.45)
		self.assertAlmostEqual(calm[:, SIZE // 2 - 1].mean(), 0.8, delta=0.03)
		self.assertAlmostEqual(calm[:, SIZE // 2].mean(), 0.2, delta=0.03)
		turned = maps["normal"].copy()
		turned[:, SIZE // 2 :] = (1.0, 0.0, 0.0)
		near = np.where(np.arange(SIZE) < SIZE // 2, 0.80, 0.75).astype(np.float32)[None].repeat(SIZE, 0)
		self.assertTrue(np.allclose(weather.settled(near, args[0], turned, *args[2:]), near, atol=1e-6))
		self.assertFalse(np.allclose(weather.settled(near, *args), near, atol=1e-3))

	def test_roughness_by_finish(self):
		window = {"name": "w", "plane": "z=10", "x": [2.0, 4.0], "y": [DECK + 4.5, DECK + 5.5]}
		colour, _, clean = weather.weather(wall(), GROUP, facts())
		self.assertAlmostEqual(clean[..., 1].mean(), weather.ROUGH, delta=0.03)
		self.assertTrue((clean[..., 2] == 0).all())
		streaked, _, worn = weather.weather(wall(), GROUP, facts([window]))
		run = np.abs(streaked - colour).sum(-1) > 0.05
		self.assertTrue(run.any())
		self.assertGreater(worn[run][:, 1].mean(), clean[run][:, 1].mean() + 0.02)   # dirt and rust rougher than the paint
		maps = wall()
		maps["normal"][:] = (0.0, 1.0, 0.0)
		self.assertAlmostEqual(weather.weather(maps, GROUP, facts())[2][..., 1].mean(), weather.GRIT, delta=0.01)
		own = weather.weather(wall(), dict(GROUP, rough=0.4, metal=0.75), facts())[2]
		self.assertAlmostEqual(own[..., 1].mean(), 0.4, delta=0.03)
		self.assertTrue(np.allclose(own[..., 2], 0.75))

	def test_no_line_across_a_dome(self):
		# a ball's paint changes smoothly from its side to its top: no row of
		# texels steps from the next as a surface called level from a set angle does
		maps = wall()
		lean = np.linspace(0, np.pi / 2, SIZE)[::-1, None].repeat(SIZE, 1)
		maps["normal"] = np.stack([np.zeros_like(lean), np.sin(lean), np.cos(lean)], -1).astype(np.float32)
		maps["position"][:] = (3.0, DECK + 4.0, 10.0)
		colour, _, surface = weather.weather(maps, dict(GROUP, touchups=0.0, plates={"height": 1000.0, "width": 1000.0, "origin": 0.0}), facts())
		rows = colour.mean((1, 2))
		self.assertLess(rows.min(), rows.max() * 0.85)   # the top is walked on
		self.assertLess(np.abs(np.diff(rows)).max(), 0.03 * rows.mean())
		self.assertLess(np.abs(np.diff(surface[..., 1].mean(1))).max(), 0.05)

	def test_grime_toward_the_deck(self):
		colour, *_ = weather.weather(wall(), GROUP, facts())
		low = colour[at(None, 0, DECK + 0.4)[0] - 2 : at(None, 0, DECK + 0.4)[0] + 2].mean()
		high = colour[at(None, 0, DECK + 4.0)[0] - 2 : at(None, 0, DECK + 4.0)[0] + 2].mean()
		self.assertLess(low, high * 0.96)

	def test_walking_surfaces_darker(self):
		maps = wall()
		up = maps["normal"].copy()
		up[:] = (0.0, 1.0, 0.0)
		maps_up = dict(maps, normal=up)
		upright, *_ = weather.weather(maps, GROUP, facts())
		floor, *_ = weather.weather(maps_up, GROUP, facts())
		self.assertLess(floor.mean(), upright.mean() * 0.9)

	def test_the_same_every_time(self):
		a = weather.weather(wall(), GROUP, facts())
		b = weather.weather(wall(), GROUP, facts())
		self.assertTrue(np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]))

	def test_measured_runs_where_the_photos_put_them(self):
		# a run drawn as measured: below its top for its length, nothing above
		# or beside it, whatever the lot says of the fittings' streaks
		run = {"top": [3.0, DECK + 5.0, 10.05], "length": 1.5, "width": 0.1}
		plain, *_ = weather.weather(wall(), GROUP, facts())
		ran, *_ = weather.weather(wall(), dict(GROUP, runs=[run]), facts())
		change = np.abs(ran - plain).sum(-1) > 1e-6
		rows, columns = np.nonzero(change)
		x, y = columns / SIZE * 6.0, DECK + 6.0 - rows / SIZE * 6.0
		self.assertGreater(change.sum(), 20)
		self.assertLessEqual(y.max(), DECK + 5.0 + 0.05)
		self.assertGreaterEqual(y.min(), DECK + 5.0 - 1.5 - 0.05)
		self.assertLess(np.abs(x - 3.0).max(), 0.16)
		self.assertLess(ran[change].sum(), plain[change].sum())

	def test_heavier_runs_rust_deeper(self):
		# a run's weight above 1 rusts past what a weight of 1 can (the group's
		# streak strength caps a weight of 1), as the wells' photographed rust
		# needs
		run = {"top": [3.0, DECK + 5.0, 10.05], "length": 1.5, "width": 0.1}
		plain, *_ = weather.weather(wall(), GROUP, facts())
		light, *_ = weather.weather(wall(), dict(GROUP, runs=[run]), facts())
		heavy, *_ = weather.weather(wall(), dict(GROUP, runs=[dict(run, weight=2.2)]), facts())
		change = np.abs(light - plain).sum(-1) > 1e-6
		self.assertLess(heavy[change].sum(), light[change].sum())
		redder = lambda c: (c[..., 0] - c[..., 2])[change].mean()
		self.assertGreater(redder(heavy), redder(light))
		# not capped at a run's full weight of 1: heavier still at its core
		heavier, *_ = weather.weather(wall(), dict(GROUP, runs=[dict(run, weight=3.0)]), facts())
		core = np.unravel_index(np.argmax(np.abs(heavy - plain).sum(-1)), plain.shape[:2])
		self.assertGreater(heavier[core][0] - heavier[core][2], heavy[core][0] - heavy[core][2] + 1e-4)

	def test_regions_scale_each_faces_streaks(self):
		# a region with no streaks leaves the window's runs out of it; one with
		# heavier streaks darkens them further
		window = {"name": "w", "plane": "z=10", "x": [2.0, 4.0], "y": [DECK + 4.5, DECK + 5.5]}
		plain, *_ = weather.weather(wall(), GROUP, facts())
		streaked, *_ = weather.weather(wall(), GROUP, facts([window]))
		box = [[0.0, DECK, 9.0], [3.0, DECK + 6.0, 11.0]]
		clean, *_ = weather.weather(wall(), dict(GROUP, regions=[{"box": box, "streaks": 0.0}]), facts([window]))
		heavy, *_ = weather.weather(wall(), dict(GROUP, regions=[{"box": box, "streaks": 2.0}]), facts([window]))
		left = np.s_[:, : int(3.0 / 6.0 * SIZE) - 1]
		self.assertGreater(np.abs(streaked[left] - plain[left]).sum(), 0)
		self.assertTrue(np.allclose(clean[left], plain[left]))
		self.assertLess(heavy[left].sum(), streaked[left].sum())
		right = np.s_[:, int(3.0 / 6.0 * SIZE) + 1 :]
		self.assertTrue(np.allclose(clean[right], streaked[right]))

	def test_a_group_wears_its_own_paint(self):
		white = [0.7, 0.7, 0.68]
		grey, *_ = weather.weather(wall(), GROUP, facts())
		own, *_ = weather.weather(wall(), dict(GROUP, grey=white), facts())
		ratio = own.mean(axis=(0, 1)) / grey.mean(axis=(0, 1))
		np.testing.assert_allclose(ratio, np.array(white) / [0.30, 0.32, 0.33], rtol=0.03)
		maps = wall()
		maps["valid"][:10] = False
		outside, *_ = weather.weather(maps, dict(GROUP, grey=white), facts())
		self.assertTrue(np.allclose(outside[:10], white))

	def test_no_walking_surfaces_where_the_group_has_none(self):
		maps = wall()
		maps["normal"][:] = (0.0, 1.0, 0.0)
		walked, *_ = weather.weather(maps, GROUP, facts())
		kept, *_ = weather.weather(maps, dict(GROUP, walk=False), facts())
		self.assertGreater(kept.mean(), walked.mean() / 0.85)

	def test_sources_at_the_lamps_and_the_radomes_seams(self):
		# the island's streaks start at the lamps round its numbers too; the
		# radomes' round each one where it is widest
		cell = {"size": [2.0, 2.0], "shapes": [{"polygon": [[0.5, 0.5], [1.5, 0.5], [1.5, 1.5], [0.5, 1.5]]}],
			"lamps": {"spacing": 0.5, "offset": 0.1, "diameter": 0.16, "depth": 0.15}}
		f = facts()
		f["layout"]["island"]["prisms"] = [{"outline": [[0, 0], [6, 0], [6, 10], [0, 10]], "bottom": DECK, "top": DECK + 6}]
		f["layout"]["lettering"] = {"cells": {"square": cell}, "plates": [{"on": "island", "cell": "square", "plane": "z=10", "x": [2, 4], "y": [DECK + 1, DECK + 3]}]}
		lamps = [s for s in weather.fittings(f, "island") if abs(s[0][2] - 10.03) < 1e-6]
		self.assertEqual(len(lamps), 10)
		f["layout"]["island"]["domes"] = [{"centre": [3, 5], "profile": [[DECK + 6, 1.0], [DECK + 7, 1.5], [DECK + 8, 0.0]]}]
		seams = weather.fittings(f, "domes")
		self.assertEqual(len(seams), int(2 * np.pi * 1.5 / 0.8))
		for (x, y, z), _ in seams:
			self.assertAlmostEqual(y, DECK + 7)
			self.assertAlmostEqual(np.hypot(x - 3, z - 5), 1.52)

	def test_a_deck_of_its_own_non_skid(self):
		# walking surfaces inside a deck's box take its colour, not the grey's
		# darker non-skid; those outside it and the walls keep the grey
		maps = wall()
		maps["normal"][:] = (0.0, 1.0, 0.0)
		tan = [0.30, 0.25, 0.20]
		deck = {"box": [[0.0, DECK, 9.0], [3.0, DECK + 6.0, 11.0]], "colour": tan}
		plain, *_ = weather.weather(maps, GROUP, facts())
		decked, *_ = weather.weather(maps, dict(GROUP, decks=[deck]), facts())
		left, right = np.s_[:, : int(3.0 / 6.0 * SIZE) - 1], np.s_[:, int(3.0 / 6.0 * SIZE) + 1 :]
		ratio = decked[left].mean(axis=(0, 1)) / plain[left].mean(axis=(0, 1))
		np.testing.assert_allclose(ratio, np.array(tan) / (np.array([0.30, 0.32, 0.33]) * 0.80), rtol=0.05)
		self.assertTrue(np.allclose(decked[right], plain[right]))
		upright, *_ = weather.weather(wall(), dict(GROUP, decks=[deck]), facts())
		self.assertTrue(np.allclose(upright, weather.weather(wall(), GROUP, facts())[0]))

	def test_a_dirty_deck(self):
		# the deck's dirt: its tone wandering as asked, darker patches over
		# about their share of it, a grain in its relief; the walls beside it as they were
		maps = wall()
		maps["normal"][:] = (0.0, 1.0, 0.0)
		box = [[0.0, DECK, 9.0], [3.0, DECK + 6.0, 11.0]]
		tan = [0.30, 0.25, 0.20]
		clean = {"box": box, "colour": tan}
		dirty = dict(clean, dirt={"mottle": [[2.0, 0.12]], "patches": {"scale": 0.7, "share": 0.08, "darkening": 0.4}, "grain": 0.08})
		a, ha, _ = weather.weather(maps, dict(GROUP, touchups=0.0, decks=[clean]), facts())
		b, hb, _ = weather.weather(maps, dict(GROUP, touchups=0.0, decks=[dirty]), facts())
		left, right = np.s_[:, : int(3.0 / 6.0 * SIZE) - 1], np.s_[:, int(3.0 / 6.0 * SIZE) + 1 :]
		spread = lambda c: np.std(c[left].mean(-1)) / c[left].mean()
		self.assertGreater(spread(b), spread(a) + 0.08)
		ratio = b[left].mean(-1) / a[left].mean(-1)
		self.assertTrue(0.02 < (ratio < 0.8).mean() < 0.2)   # the patches, about their share
		self.assertGreater(np.std(hb[left]), np.std(ha[left]) * 1.5)   # the grain
		self.assertTrue(np.allclose(a[right], b[right]) and np.allclose(ha[right], hb[right]))

	def test_deck_seams_lighter(self):
		# a deck's plates' seams lighter than the non-skid between them, along
		# and across at their spacing from their origin, the rest as it was
		rows, columns = np.mgrid[0:SIZE, 0:SIZE]
		position = np.stack([columns / SIZE * 6.0, np.full((SIZE, SIZE), DECK), rows / SIZE * 6.0], -1).astype(np.float32)
		maps = {"position": position, "normal": np.broadcast_to(np.array([0.0, 1.0, 0.0], np.float32), position.shape).copy(),
			"ao": np.ones((SIZE, SIZE), np.float32), "valid": np.ones((SIZE, SIZE), bool), "texel": np.float32(0.05)}
		box = [[-1.0, DECK - 0.1, -1.0], [7.0, DECK + 0.1, 7.0]]
		plain = {"box": box, "colour": [0.30, 0.25, 0.20], "dirt": {}}
		seamed = dict(plain, dirt={"seams": {"along": 2.0, "across": 1.5, "width": 0.05, "lift": 0.2, "origin": [0.5, 0.25]}})
		a, *_ = weather.weather(maps, dict(GROUP, touchups=0.0, decks=[plain]), facts())
		b, *_ = weather.weather(maps, dict(GROUP, touchups=0.0, decks=[seamed]), facts())
		ratio = b.mean(-1) / a.mean(-1)
		cell = lambda x, z: (int(round(z / 6.0 * SIZE)), int(round(x / 6.0 * SIZE)))
		self.assertGreater(ratio[cell(2.5, 1.0)], 1.15)    # on a seam fore and aft of the plates (x 0.5, 2.5, 4.5)
		self.assertGreater(ratio[cell(1.5, 3.25)], 1.15)   # and athwart (z 0.25, 1.75, 3.25, 4.75)
		self.assertAlmostEqual(float(ratio[cell(1.5, 1.0)]), 1.0, places=5)   # between them
		self.assertLess((ratio > 1.01).mean(), 0.15)

	def test_wear_by_zone(self):
		# the group's level where no zone says, each zone over the earlier, a
		# box's edges blended over its `soft`, a facing taking only its faces
		group = dict(GROUP, level=0.3, zones=[{"level": 1.0, "box": [[0, 0, 0], [10, 10, 10]], "soft": 2.0},
			{"level": 0.0, "box": [[-50, -50, -50], [50, 50, 50]], "facing": "up"},
			{"level": 0.8, "box": [[-50, -50, -50], [50, 50, 50]], "facing": "under"}])
		p = np.array([[5, 5, 5], [30, 5, 5], [10, 5, 5], [5, 5, 5], [5, 5, 5], [20, 5, 5], [20, 5, 5]], float)
		n = np.array([[0, 0, 1], [0, 0, 1], [0, 0, 1], [0, 1, 0], [0, -1, 0], [0, 0.6, 0.8], [0, -0.6, 0.8]], float)
		level = weather.wear_level(p, n, group)
		self.assertAlmostEqual(level[0], 1.0)    # deep in the box
		self.assertAlmostEqual(level[1], 0.3)    # outside it
		self.assertAlmostEqual(level[2], 0.65)   # on its face, halfway
		self.assertAlmostEqual(level[3], 0.0)    # facing up, the later zone over the box's
		self.assertAlmostEqual(level[4], 0.8)    # facing down
		self.assertAlmostEqual(level[5], 0.3)    # sloping up or down, neither
		self.assertAlmostEqual(level[6], 0.3)

	def spread(self, colour, scale):
		# the log luminance's spread against its own mean over `scale` metres
		lum = np.log(colour @ [0.2126, 0.7152, 0.0722])
		r = max(1, int(scale / 0.05 / 2))
		mean = lum.copy()
		for axis in (0, 1):
			pad = [(0, 0), (0, 0)]
			pad[axis] = (r + 1, r)
			c = np.cumsum(np.pad(mean, pad, mode="edge"), axis=axis)
			mean = (np.take(c, np.arange(2 * r + 1, c.shape[axis]), axis=axis) - np.take(c, np.arange(0, c.shape[axis] - 2 * r - 1), axis=axis)) / (2 * r + 1)
		return float((lum - mean).std())

	def worn(self, wear, level, maps=None, **extra):
		colour, *_ = weather.weather(maps or wall(), dict(GROUP, touchups=0.0, level=level, wear=wear, **extra), facts())
		return colour

	def test_the_worn_wall_blotchier(self):
		# the paint's tone wanders the more the more worn, nothing at no wear,
		# its blotches longer up the wall than across it
		wear = {"blotches": [[1.0, 0.05, 2.0], [0.35, 0.03, 3.0]]}
		plain, *_ = weather.weather(wall(), dict(GROUP, touchups=0.0), facts())
		clean, half, full = (self.worn(wear, level) for level in (0.0, 0.5, 1.0))
		np.testing.assert_allclose(clean, plain)
		# the spread the wear adds (the plates' own adds to it in quadrature),
		# growing with the level squared
		s0, s5, s1 = (self.spread(c, 1.0) for c in (clean, half, full))
		ratio = (s1 ** 2 - s0 ** 2) / (s5 ** 2 - s0 ** 2)
		self.assertGreater(s5, s0 * 1.2)
		self.assertGreater(ratio, 2.5)
		self.assertLess(ratio, 6.0)
		shade = np.log(full[..., 1] / plain[..., 1])
		up = np.abs(shade[5:] - shade[:-5]).mean()
		across = np.abs(shade[:, 5:] - shade[:, :-5]).mean()
		self.assertLess(up, across * 0.8)

	def test_grime_patches_darker_and_browner(self):
		wear = {"patches": {"scale": 0.8, "share": 0.15, "tint": [0.7, 0.68, 0.6], "stretch": 3.0}}
		plain, worn = self.worn(wear, 0.0), self.worn(wear, 1.0)
		ratio = worn / plain
		# long up and down the wall
		shade = np.log(ratio[..., 1])
		self.assertLess(np.abs(shade[5:] - shade[:-5]).mean(), np.abs(shade[:, 5:] - shade[:, :-5]).mean() * 0.7)
		patched = ratio[..., 1] < 0.97
		self.assertGreater(patched.mean(), 0.02)
		self.assertLess(patched.mean(), 0.4)
		self.assertLess(ratio[..., 2][patched].mean(), ratio[..., 0][patched].mean())   # browner
		self.assertGreater(ratio[..., 1][patched].min(), 0.67)   # no darker than the tint
		np.testing.assert_allclose(self.worn(wear, 0.0), weather.weather(wall(), dict(GROUP, touchups=0.0), facts())[0])

	def test_weeps_run_down_the_walls(self):
		spec = {"spacing": 0.6, "height": 2.0, "share": 0.5, "length": [1.0, 3.0], "width": [0.08, 0.15], "rust": 0.5}
		maps = wall()
		p, n = maps["position"].reshape(-1, 3).astype(float), maps["normal"].reshape(-1, 3).astype(float)
		rust, dirt = weather.weeps(p, n, np.ones(len(p)), spec, 7)
		total = np.maximum(rust, dirt).reshape(SIZE, SIZE)
		self.assertGreater((total > 0.05).mean(), 0.02)
		self.assertLess((total > 0.05).mean(), 0.5)
		self.assertGreater(rust.max(), 0.3)   # some rust,
		self.assertGreater(dirt.max(), 0.3)   # some dirty water,
		self.assertLessEqual(total.max(), 1.0)   # none above its top, where it would be stronger than at it
		# long up and down, narrow across
		self.assertLess(np.abs(total[2:] - total[:-2]).mean(), np.abs(total[:, 2:] - total[:, :-2]).mean() * 0.5)
		# none where nothing is worn, nor on a level face
		self.assertEqual(max(a.max() for a in weather.weeps(p, n, np.zeros(len(p)), spec, 7)), 0.0)
		level = np.tile([0.0, 1.0, 0.0], (len(p), 1))
		self.assertEqual(max(a.max() for a in weather.weeps(p, level, np.ones(len(p)), spec, 7)), 0.0)
		# and as many as the wear says
		some = np.maximum(*weather.weeps(p, n, np.full(len(p), 0.3), spec, 7))
		self.assertLess((some > 0.05).mean(), (total > 0.05).mean() * 0.6)

	def test_weeps_on_the_worn_wall(self):
		# the wall's own weeps, darker and some rust-red, none unworn
		wear = {"weeps": {"spacing": 0.6, "height": 2.0, "share": 0.5, "length": [1.0, 3.0], "width": [0.08, 0.15], "rust": 0.5}}
		plain, worn = self.worn(wear, 0.0), self.worn(wear, 1.0)
		ratio = worn / plain
		self.assertGreater((ratio[..., 1] < 0.95).mean(), 0.01)
		self.assertGreater((ratio[..., 0] / ratio[..., 2]).max(), 1.2)   # rust
		np.testing.assert_allclose(plain, weather.weather(wall(), dict(GROUP, touchups=0.0), facts())[0])

	def test_scum_line_above_the_boot_top(self):
		# a band above the boot top (1 m) darker and greener, none below it or
		# well above
		wear = {"scum": {"height": 0.8, "tint": [0.8, 0.85, 0.7]}}
		maps = wall(base=0.0)
		plain, worn = self.worn(wear, 0.0, wall(base=0.0)), self.worn(wear, 1.0, maps)
		ratio = worn / plain
		row = lambda y: int(round((6.0 - y) / 6.0 * SIZE))
		self.assertLess(ratio[row(1.1), :, 1].mean(), 0.9)
		self.assertGreater(ratio[row(1.1), :, 1].mean(), ratio[row(1.1), :, 0].mean())   # greener
		self.assertAlmostEqual(float(ratio[row(2.5)].mean()), 1.0, places=6)
		self.assertAlmostEqual(float(ratio[row(0.5)].mean()), 1.0, places=6)

	def test_scuffs_through_dark_paint(self):
		# dark paint scuffed lighter in long marks fore and aft, none unworn
		wear = {"scuffs": {"scale": 0.6, "share": 0.1, "lift": [0.05, 0.05, 0.05]}}
		plain, worn = (self.worn(wear, level, grey=[0.02, 0.02, 0.02]) for level in (0.0, 1.0))
		lift = (worn - plain)[..., 1]
		scuffed = lift > 0.005
		self.assertGreater(scuffed.mean(), 0.02)
		self.assertLess(scuffed.mean(), 0.3)
		self.assertLessEqual(lift.max(), 0.05 + 1e-6)
		self.assertLess(np.abs(lift[:, 3:] - lift[:, :-3]).mean(), np.abs(lift[3:] - lift[:-3]).mean() * 0.7)
		np.testing.assert_allclose(plain, weather.weather(wall(), dict(GROUP, touchups=0.0, grey=[0.02, 0.02, 0.02]), facts())[0])

	def test_the_ship_wears_as_photographed(self):
		# the facts' wear on flat walls in each zone, by the photos' own measure
		# (references/research/weather/scripts/measure.py: the log luminance
		# against its gaussian mean over 2 m and 0.5 m, robust): the hull's
		# lower walls at the low end of the 2022-2025 broadsides' 5.4-7.3% and
		# 2.2-3.8%, every other zone cleaner, the island's top and the mast the
		# cleanest
		import copy, json
		real = json.loads((Path(weather.HERE) / "facts.json").read_text())
		groups = {g["material"]: g for g in real["layout"]["weathering"]["groups"]}
		# the photographed wear is the facts' at a condition of 1; the ship
		# shows its condition's share of it (good but not perfect, the user)
		photographed = copy.deepcopy(real)
		photographed["layout"]["weathering"]["condition"] = 1.0

		def measured(material, x0, x1, y0, y1, z, scale, facts=photographed):
			step = 0.05
			X, Y = np.meshgrid(np.arange(x0, x1, step), np.arange(y1, y0, -step))
			p = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z)], 1)
			n = np.tile([0.0, 0.0, np.sign(z)], (len(p), 1))
			colour, *_ = weather.texels(p, n, np.ones(len(p)), step, groups[material], facts, [])
			lum = np.log(colour @ [0.2126, 0.7152, 0.0722]).reshape(X.shape)
			sigma = scale / step / 2
			r = int(3 * sigma)
			k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
			k /= k.sum()
			mean = lum
			for axis in (0, 1):
				pad = [(0, 0), (0, 0)]
				pad[axis] = (r, r)
				b = np.pad(mean, pad, mode="reflect")
				mean = sum(k[j] * np.take(b, np.arange(j, j + mean.shape[axis]), axis=axis) for j in range(len(k)))
			res = (lum - mean).ravel()
			return 1.4826 * np.median(np.abs(res - np.median(res)))
		low = measured("hull", -30, 0, 1.5, 5.5, -20, 2.0)
		self.assertGreater(low, 0.050)
		self.assertLess(low, 0.073)
		fine = measured("hull", -30, 0, 1.5, 5.5, -20, 0.5)
		self.assertGreater(fine, 0.018)
		self.assertLess(fine, 0.038)
		flare = measured("hull", -30, 0, 9, 14, -20, 2.0)
		base = measured("island", -90, -82, 19.5, 23, 30, 2.0)
		middle = measured("island", -90, -82, 27, 33, 30, 2.0)
		top = measured("island", -90, -82, 36, 40, 30, 2.0)
		mast = measured("island", -92, -88, 42, 46, 30, 2.0)
		self.assertLess(flare, low * 0.6)
		self.assertLess(base, low)
		self.assertLess(middle, base)
		self.assertLess(top, middle)
		self.assertLess(top, 0.02)
		self.assertLess(mast, top * 1.05)
		condition = real["layout"]["weathering"]["condition"]
		self.assertLess(condition, 1.0)
		shown = measured("hull", -30, 0, 1.5, 5.5, -20, 2.0, real)
		self.assertGreater(shown, low * (condition - 0.15))
		self.assertLess(shown, low * (condition + 0.1))

	def test_condition_cleans_the_dirt_not_the_paint(self):
		# at a condition of 0 a worn, streaked wall is the clean wall: its
		# plates' tones and touch-ups as they were, no wear, streaks or grime;
		# half way, about half the darkening
		wear = {"blotches": [[1.0, 0.05, 2.0]], "patches": {"scale": 0.8, "share": 0.15, "tint": [0.7, 0.68, 0.6], "stretch": 3.0},
			"weeps": {"spacing": 0.5, "height": 3.0, "share": 0.5, "length": [1.0, 3.0], "width": [0.05, 0.15], "rust": 0.5}}
		def colour(group, condition):
			f = facts()
			f["layout"]["weathering"]["condition"] = condition
			return weather.weather(wall(), group, f)[0]
		dirty, clean = dict(GROUP, level=1.0, wear=wear), dict(GROUP, level=0.0, streaks=dict(GROUP["streaks"], strength=0.0))
		np.testing.assert_allclose(colour(dirty, 0.0), colour(clean, 0.0), atol=1e-6)
		lum = lambda c: np.log(c @ [0.2126, 0.7152, 0.0722])
		base = lum(colour(clean, 0.0))
		# the mean change in log luminance, the blotches lightening as much as darkening
		full, half = (np.abs(lum(colour(dirty, c)) - base).mean() for c in (1.0, 0.5))
		self.assertGreater(full, 0.02)
		self.assertGreater(half, full * 0.35)
		self.assertLess(half, full * 0.65)
		# the grime toward the deck goes with it, the paint high up as it was
		low, high = np.s_[at(None, 0, DECK + 0.8)[0] :], np.s_[: at(None, 0, DECK + 3.0)[0]]
		self.assertLess(colour(clean, 1.0)[low].mean(), colour(clean, 0.0)[low].mean() * 0.99)
		np.testing.assert_allclose(colour(clean, 1.0)[high], colour(clean, 0.0)[high], atol=1e-6)
		# and a deck's own dirt: at 0 the deck its clean colour
		maps = wall()
		maps["normal"][:] = (0.0, 1.0, 0.0)
		box = {"box": [[0.0, DECK, 9.0], [3.0, DECK + 6.0, 11.0]], "colour": [0.30, 0.25, 0.20]}
		dirt = {"mottle": [[2.0, 0.12]], "patches": {"scale": 0.7, "share": 0.08, "darkening": 0.4}}
		def deck(d, condition):
			f = facts()
			f["layout"]["weathering"]["condition"] = condition
			return weather.weather(maps, dict(GROUP, touchups=0.0, decks=[d]), f)[0]
		np.testing.assert_allclose(deck(dict(box, dirt=dirt), 0.0), deck(box, 0.0), atol=1e-6)
		self.assertFalse(np.allclose(deck(dict(box, dirt=dirt), 1.0), deck(box, 1.0)))

	def test_aft_sponson_decks_lightly_marked(self):
		# the aft sponsons' tops: their darkest marks (the darkest 1%) within
		# 10% of their middle tone (the user, 2026-11-12: reduce the darker
		# marks; they were 15-19% darker)
		import json
		real = json.loads((Path(weather.HERE) / "facts.json").read_text())
		hull = next(g for g in real["layout"]["weathering"]["groups"] if g["material"] == "hull")
		for deck in hull["decks"]:
			(x0, y0, z0), (x1, y1, z1) = deck["box"]
			X, Z = np.meshgrid(np.arange(x0 + 0.5, x1 - 0.5, 0.05), np.arange(z0 + 0.5, z1 - 0.5, 0.05))
			p = np.stack([X.ravel(), np.full(X.size, (y0 + y1) / 2), Z.ravel()], 1)
			colour, *_ = weather.texels(p, np.tile([0.0, 1.0, 0.0], (len(p), 1)), np.ones(len(p)), 0.05, hull, real, [])
			lum = colour @ [0.2126, 0.7152, 0.0722]
			self.assertGreater(np.percentile(lum, 1), 0.9 * np.median(lum), deck["name"])

	def test_transom_rust_where_photographed(self):
		# the facts' runs down the lower transom (x -163.4, facing aft) at the
		# photographed z -13.95, -12.55 and -15.2: rust down each, none between
		import json
		real = json.loads((Path(weather.HERE) / "facts.json").read_text())
		hull = next(g for g in real["layout"]["weathering"]["groups"] if g["material"] == "hull")
		step = 0.05
		Z, Y = np.meshgrid(np.arange(-16.0, -11.0, step), np.arange(6.5, 1.0, -step))
		p = np.stack([np.full(Z.size, -163.4), Y.ravel(), Z.ravel()], 1)
		n = np.tile([-1.0, 0.0, 0.0], (len(p), 1))
		rust, _ = weather.streaks(p, n, [], hull.get("streaks", {}), 1, hull["runs"])
		rust = rust.reshape(Z.shape)
		column = lambda z: int(round((z + 16.0) / step))
		for z in (-13.95, -12.55, -15.2):
			self.assertGreater(rust[:, column(z)].max(), 0.3, z)
		self.assertEqual(rust[:, column(-13.25)].max(), 0.0)
		self.assertEqual(rust[:, column(-11.5)].max(), 0.0)

	def test_well_rust_where_photographed(self):
		# the facts' runs down the starboard well 2's sill face (z 20.4805,
		# facing out) from the comb at the photographed x 3.46, 9.87 and 17.82,
		# weighted past 1: rust down each, none between them
		import json
		real = json.loads((Path(weather.HERE) / "facts.json").read_text())
		hull = next(g for g in real["layout"]["weathering"]["groups"] if g["material"] == "hull")
		step = 0.02   # finer than the drips a run breaks into
		X, Y = np.meshgrid(np.arange(2.0, 20.0, step), np.arange(7.85, 5.0, -step))
		p = np.stack([X.ravel(), Y.ravel(), np.full(X.size, 20.4805)], 1)
		n = np.tile([0.0, 0.0, 1.0], (len(p), 1))
		rust, _ = weather.streaks(p, n, [], hull.get("streaks", {}), 1, hull["runs"])
		rust = rust.reshape(X.shape)
		column = lambda x: int(round((x - 2.0) / step))
		for x in (3.46, 9.87, 17.82):
			self.assertGreater(rust[:, column(x) - 2:column(x) + 3].max(), 1.0, x)   # over the run's own width
		self.assertEqual(rust[:, column(12.3)].max(), 0.0)

	def test_stains_rust_every_face_in_their_box(self):
		# rust over every face in its box, a wall's and a floor's alike (a run
		# follows walls only), its edge blended over `soft`, nothing beyond it
		stain = {"box": [[2.0, DECK + 2.0, 9.0], [4.0, DECK + 4.0, 11.0]], "soft": 0.2, "rust": 2.0}
		p, n = [], []
		for normal in ([0.0, 0.0, 1.0], [0.0, 1.0, 0.0]):
			X, Y = np.meshgrid(np.arange(0.0, 6.0, 0.05), np.arange(DECK, DECK + 6.0, 0.05))
			p.append(np.stack([X.ravel(), Y.ravel(), np.full(X.size, 10.0)], 1))
			n.append(np.tile(normal, (X.size, 1)))
		p, n = np.concatenate(p), np.concatenate(n)
		rust = weather.stains(p, [stain], 1)
		middle = (np.abs(p[:, 0] - 3.0) < 0.5) & (np.abs(p[:, 1] - (DECK + 3.0)) < 0.5)
		for facing in (n[:, 2] > 0.5, n[:, 1] > 0.5):
			self.assertGreater(rust[middle & facing].mean(), 1.0)
		beyond = (p[:, 0] < 2.0 - 0.1) | (p[:, 0] > 4.0 + 0.1) | (p[:, 1] < DECK + 2.0 - 0.1) | (p[:, 1] > DECK + 4.0 + 0.1)
		self.assertEqual(rust[beyond].max(), 0.0)
		edge = np.abs(p[:, 0] - 2.0) < 0.03
		self.assertLess(rust[edge & middle.__or__(np.abs(p[:, 1] - (DECK + 3.0)) < 0.5)].max(), 2.0 * 0.6)
		# and through the colour: the wall redder in the box, unchanged beyond
		plain, *_ = weather.weather(wall(), GROUP, facts())
		stained, *_ = weather.weather(wall(), dict(GROUP, stains=[stain]), facts())
		redness = lambda c: c[..., 0] - c[..., 2]
		r, c = at(None, 3.0, DECK + 3.0)
		self.assertGreater((redness(stained) - redness(plain))[r - 5 : r + 5, c - 5 : c + 5].mean(), 0.02)
		r, c = at(None, 5.5, DECK + 3.0)
		np.testing.assert_array_equal(stained[r - 2 : r + 2, c - 2 : c + 2], plain[r - 2 : r + 2, c - 2 : c + 2])

	def test_chock_throats_rusted_where_photographed(self):
		# the facts' stains in the side chocks' throats, on the plating's
		# throat walls and the chocks' lips at the slot's foot (dvids9688116),
		# and none at the bullnose
		import json
		real = json.loads((Path(weather.HERE) / "facts.json").read_text())
		groups = {g["material"]: g for g in real["layout"]["weathering"]["groups"]}
		normal, up = np.array([0.603, -0.797, 0.0]), np.array([0.797, 0.603, 0.0])
		for z in (-2.2, 2.2):
			centre = np.array([163.75, 13.9, z])
			wall = centre - normal * 0.5 - up * 0.14   # the throat's floor, halfway in
			lip = centre - up * 0.2 + normal * 0.05   # the lip's foot at the slot
			patch = np.stack(np.meshgrid(*[np.linspace(-0.05, 0.05, 5)] * 3), -1).reshape(-1, 3)
			# at least the mottle's floor (a quarter of the weight) everywhere in it
			for points, group in ((wall + patch, "hull"), (lip + patch, "chocks")):
				self.assertGreater(weather.stains(points, groups[group]["stains"], 1).min(), 0.4, (z, group))
		bullnose = np.array([[163.37, 13.4, 0.0]])
		for group in ("hull", "chocks"):
			self.assertEqual(weather.stains(bullnose, groups[group]["stains"], 1)[0], 0.0)

	def test_lots_a_seed_apart_unrelated(self):
		# the hash's values for keys one step apart in any place, the seed last
		# above all, uncorrelated
		k = np.arange(20000)
		for a, b in ((weather.hashed(k, 3, 90), weather.hashed(k, 3, 96)), (weather.hashed(k, 7), weather.hashed(k, 8)),
				(weather.hashed(k, 1, 2), weather.hashed(k + 1, 1, 2))):
			self.assertLess(abs(np.corrcoef(a, b)[0, 1]), 0.03)
			self.assertLess(abs(a.mean() - 0.5), 0.01)

	def test_texels_outside_the_atlas_are_the_grey(self):
		maps = wall()
		maps["valid"][:10] = False
		colour, height, _ = weather.weather(maps, GROUP, facts())
		self.assertTrue(np.allclose(colour[:10], [0.30, 0.32, 0.33]))
		self.assertTrue(np.allclose(height[:10], 0.5))


if __name__ == "__main__":
	unittest.main()
