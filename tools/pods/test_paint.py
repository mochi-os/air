# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The painter against the pod's own layout (facts.json), its mottle, grain,
# fading and dirt left out unless a test is about them.
#
# usage: python3 -I test_paint.py
import copy, json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paint  # noqa: E402

INCH = paint.INCH
TEXEL = 0.03


FACTS = paint.plain(json.loads((HERE / "facts.json").read_text())["layout"])
COAT = paint.linear(FACTS["finishes"]["paint"])


def layout(**changes):
	out = copy.deepcopy(FACTS)
	out["wear"] = {"mottle": 0.0, "grain": 0.0, "fade": 0.0, "dirt": 0.0}
	out.update(changes)
	return out


def bare(**changes):
	# nothing drawn on the skin but what a test puts there
	empty = {"nose": [], "body": []}
	return layout(**{"seams": empty, "bars": [], "stencils": {**empty, "shapes": []}, "screws": {**empty, "pockets": [], "size": 0.17}, **changes})


def skin(stations, rolls, way=1):
	# texels on the round skin, as Blender places them (x forward, y port, z
	# up, metres) with the pod's centre at station 0: places and normals.
	# rolls: degrees up from the middle of the right side (way 1) or the left
	s, r = np.meshgrid(np.asarray(stations, float), np.radians(np.asarray(rolls, float)), indexing="ij")
	normal = np.stack([np.zeros_like(s), -way * np.cos(r), np.sin(r)], -1)
	return np.stack([-s, -way * 8 * np.cos(r), 8 * np.sin(r)], -1) * INCH, normal


def painted(lay, where, normal, part="body", hand=-1, finish="paint", shade=1.0, texel=TEXEL):
	# both of paint.colour()'s: the texels' colour and their surface
	shape = where.shape[:-1]
	number = paint.finishes(lay).index(finish) + 1 if finish else 0
	return paint.colour(lay, hand, 0.0, np.full(shape, number), np.full(shape, shade), where, normal, np.full(shape, paint.PARTS[part]), texel)


def darkness(out):
	# how far each texel stands below the plain coat, as a share of it
	return 1 - out[..., 1] / COAT[1]


class Finish(unittest.TestCase):
	def test_every_finish_wears_its_colour_and_shine(self):
		lay = bare()
		where, normal = skin([40.0], [20.0], -1)
		for name in paint.finishes(lay):
			out, surface = painted(lay, where, normal, finish=name)
			metal = lay["surfaces"][name][1] >= 0.3   # handling marks
			np.testing.assert_allclose(out[0, 0], paint.linear(lay["finishes"][name]), rtol=0.2 if metal else 1e-9, err_msg=name)
			np.testing.assert_allclose(surface[0, 0], [1, *lay["surfaces"][name]], err_msg=name)

	def test_a_texel_no_face_reaches_takes_the_coat(self):
		where, normal = skin([40.0], [20.0], -1)
		out, surface = painted(bare(), where, normal, finish=None, shade=0.0)
		np.testing.assert_allclose(out[0, 0], COAT)
		np.testing.assert_allclose(surface[0, 0], [1, *FACTS["surfaces"]["paint"]])

	def test_the_shade_goes_into_the_surface_alone(self):
		where, normal = skin([40.0], [20.0], -1)
		lit, shut = (painted(bare(), where, normal, shade=s) for s in (1.0, 0.3))
		np.testing.assert_array_equal(lit[0], shut[0])
		self.assertAlmostEqual(shut[1][0, 0, 0], 0.3)

	def test_dirt_lies_under_the_pod_and_in_its_corners(self):
		lay = bare(wear={"mottle": 0, "grain": 0, "fade": 0, "dirt": 0.5})
		stations = np.arange(27, 60, 0.5)
		for roll, shade, dirty in ((90, 1.0, False), (-90, 1.0, True), (0, 1.0, False), (0, 0.1, True)):
			where, normal = skin(stations, [roll], -1)
			out, _ = painted(lay, where, normal, shade=shade)
			self.assertEqual(bool(np.abs(out - COAT).max() > 1e-3), dirty, (roll, shade))


class Seams(unittest.TestCase):
	def drawn(self, spec, stations, rolls):
		lay = bare(seams={"nose": [], "body": [spec]})
		where, normal = skin(stations, rolls, -1)
		return darkness(painted(lay, where, normal)[0])

	def test_a_ring_goes_right_round_unless_told_where(self):
		ring = {"ring": 40.0, "depth": 0.5}
		black = 0.5 * (1 - paint.linear([16, 16, 17])[1] / COAT[1])
		for limits, rolls in (({}, (0, 30, 60, 180, -90)), ({"beyond": 36.0}, (60, 180, -90)), ({"within": 34.0}, (0, 30))):
			dark = self.drawn({**ring, **limits}, [39.9, 40.0, 40.1], (0, 30, 60, 180, -90))
			np.testing.assert_allclose(dark[1], [black if r in rolls else 0 for r in (0, 30, 60, 180, -90)], atol=1e-6)
			np.testing.assert_allclose(dark[[0, 2]], 0, atol=1e-6)

	def test_a_box_is_drawn_round_its_edge_with_its_corners_round(self):
		box = {"box": [30.0, 40.0, -30.0, 30.0], "round": 2.0, "depth": 1.0}
		dark = self.drawn(box, [30.0, 35.0, 40.0], [-30.0, 0.0, 30.0]) > 0.5
		self.assertEqual(dark.tolist(), [[False, True, False], [True, False, True], [False, True, False]])

	def test_a_box_given_from_the_left_is_drawn_there(self):
		# on the nose section, whose rolls start from the pod's right
		lay = bare(seams={"body": [], "nose": [{"box": [5.0, 15.0, 10.0, 20.0], "round": 0.1, "depth": 1.0, "side": "left"}]})
		for way, seen in ((1, False), (-1, True)):
			where, normal = skin([10.0], [10.0, 20.0], way)
			np.testing.assert_array_equal(darkness(painted(lay, where, normal, "nose")[0]) > 0.5, [[seen, seen]])

	def test_a_line_runs_from_its_first_station_to_its_last(self):
		dark = self.drawn({"line": [40.0, 50.0, 20.0], "depth": 1.0}, [39.9, 40.0, 45.0, 50.0, 50.1], [20.0, 21.0]) > 0.5
		self.assertEqual(dark.tolist(), [[False, False], [True, False], [True, False], [True, False], [False, False]])


class Hands(unittest.TestCase):
	def test_the_bodys_marks_follow_the_duct_and_the_noses_do_not(self):
		for part, side in (("body", None), ("nose", 1)):
			lay = bare(screws={"nose": [[40.0, 20.0]], "body": [[40.0, 20.0]], "pockets": [], "size": 0.17})
			for hand in (-1, 1):
				for way in (-1, 1):
					where, normal = skin([40.0], [20.0], way)
					marked = darkness(painted(lay, where, normal, part, hand)[0])[0, 0] > 0.1
					self.assertEqual(marked, way == (side or hand), (part, hand, way))

	def test_lettering_is_upright_and_runs_aft_on_the_left_and_forward_on_the_right(self):
		# an L: its stem at the reader's left, its foot below
		letter = {"box": [40.0, 41.0, -4.0, 4.0], "text": ["L"], "large": True}
		for hand in (-1, 1):
			for near in (True, False):
				box = letter["box"] if near else [40.0, 41.0, 176.0, 184.0]
				lay = bare(stencils={"nose": [], "body": [{**letter, "box": box}], "shapes": []})
				stations, rolls = np.arange(40.0, 41.0, 0.02), np.arange(-4.0, 4.0, 0.1)
				way = hand if near else -hand
				where, normal = skin(stations, rolls, way)
				ink = darkness(painted(lay, where, normal, hand=hand, texel=0.02)[0]) > 0.3
				self.assertGreater(ink.sum(), 50, (hand, near))
				rows, columns = np.nonzero(ink.T)   # up, along
				self.assertLess(np.median(columns[rows > np.percentile(rows, 60)]) * -way, np.mean([columns.min(), columns.max()]) * -way, (hand, near))
				low, high = ink.T[rows.min() : rows.min() + 5].sum(), ink.T[rows.max() - 4 : rows.max() + 1].sum()
				self.assertGreater(low, 1.5 * high, (hand, near))

	def test_a_warning_has_its_frame_and_title(self):
		for marking in FACTS["stencils"]["nose"]:
			if not marking.get("frame"):
				continue
			ink = paint.stencil(marking)
			self.assertTrue((ink[0] == 1).all() and (ink[-1] == 1).all() and (ink[:, 0] == 1).all() and (ink[:, -1] == 1).all())
			bar = round(marking["head"] * ink.shape[0])
			self.assertGreater(ink[bar].mean(), 0.99, marking["title"])
			self.assertGreater(ink[10 : bar - 10, 10:-10].mean(), 0.05, marking["title"])
			self.assertGreater(ink[bar + 10 : -10, 10:-10].mean(), 0.03, marking["title"])

	def test_every_mark_lies_on_its_own_part(self):
		# seams, screws, warnings and bars within the skin they are drawn on
		joint, length = FACTS["joint"], 87
		for name, s0, s1 in (("nose", 0, joint["nose"]), ("body", joint["body"], length)):
			stations = []
			for spec in FACTS["seams"][name]:
				stations += spec["box"][:2] if "box" in spec else [spec["ring"]] if "ring" in spec else spec["line"][:2]
			stations += [s for m in FACTS["stencils"][name] for s in m["box"][:2]] + [s[0] for s in FACTS["screws"][name]]
			self.assertGreater(len(stations), 10)
			self.assertGreater(min(stations), s0, name)
			self.assertLess(max(stations), s1, name)

	def test_a_bar_and_a_shape_are_filled(self):
		lay = bare(bars=[[40.0, 41.0, -10.0, 10.0]], stencils={"nose": [], "body": [], "shapes": [{"polygon": [[50.0, 0.0], [52.0, 0.0], [51.0, 14.0]]}]})
		where, normal = skin([40.5, 41.2, 51.0, 50.2], [5.0, 12.0], -1)
		np.testing.assert_array_equal(darkness(painted(lay, where, normal)[0]) > 0.3, [[True, False], [False, False], [True, True], [False, False]])


class Turret(unittest.TestCase):
	def ball(self, ways):
		# texels on the stowed ball: ways in the frame of its line of sight
		# (ahead, right, up)
		ways = np.asarray(ways, float)
		ways = ways / np.linalg.norm(ways, axis=-1, keepdims=True)
		a = math.radians(FACTS["ball"]["stow"])
		ahead, right, up = ways[..., 0] * math.cos(a) + ways[..., 2] * math.sin(a), ways[..., 1], -ways[..., 0] * math.sin(a) + ways[..., 2] * math.cos(a)
		normal = np.stack([ahead, -right, up], -1)
		r = FACTS["ball"]["radius"]
		return (np.stack([-FACTS["ball"]["centre"] + r * ahead, -r * right, r * up], -1) * INCH)[None], normal[None]

	def test_the_frame_turns_with_the_stowed_ball(self):
		where, _ = self.ball([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 2, 3]])
		place = paint.turret(FACTS, *paint.places(where, 0.0))
		want = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], np.array([1, 2, 3]) / math.sqrt(14)]) * FACTS["ball"]["radius"]
		np.testing.assert_allclose(place[0], want, atol=1e-9)

	def test_the_caps_seams_and_screws(self):
		cap, r = FACTS["cap"], FACTS["ball"]["radius"]
		for way in (1, -1):
			off = math.sqrt(r * r - cap["seam"] ** 2)
			where, normal = self.ball([[way * cap["seam"], 0, off], [way * (cap["seam"] + 0.2), 0, off]])
			dark = darkness(painted(layout(), where, normal, "ball")[0])[0]
			self.assertGreater(dark[0], 0.3)
			self.assertLess(abs(dark[1]), 0.02)
			out = math.sqrt(r * r - cap["screws"] ** 2)
			for roll in cap["around"]:
				a = math.radians(roll)
				where, normal = self.ball([[way * cap["screws"], out * math.cos(a), out * math.sin(a)]])
				self.assertGreater(-darkness(painted(layout(), where, normal, "ball")[0])[0, 0], 0.3, roll)   # bright

	def test_each_windows_screws_ring_it(self):
		for name in ("laser", "infrared"):
			window = FACTS[name]
			a, u = math.radians(window["across"]), math.radians(window["up"])
			axis = np.array([math.cos(u) * math.cos(a), math.cos(u) * math.sin(a), math.sin(u)])
			side = np.cross([0, 0, 1], axis)
			side /= np.linalg.norm(side)
			high = np.cross(axis, side)
			reach = math.sqrt(FACTS["ball"]["radius"] ** 2 - window["screws"] ** 2)
			places = sorted(r % 360 for r in window["around"])
			between = [(a + b) / 2 for a, b in zip(places, places[1:]) if 10 < b - a < 45]   # clear of the heads that stand in pairs
			for rolls, want in ((places, True), (between, False)):
				self.assertGreater(len(rolls), 5)
				rolls = np.radians(rolls)
				where, normal = self.ball(axis * reach + window["screws"] * (np.cos(rolls)[:, None] * side + np.sin(rolls)[:, None] * high))
				np.testing.assert_array_equal(-darkness(painted(layout(), where, normal, "ball")[0])[0] > 0.3, want, f"{name} {want}")

	def test_each_windows_cover_ends_in_a_straight_side_toward_the_other(self):
		bare = layout(screws={"nose": [], "body": [], "pockets": [], "size": 0.17})
		ball = FACTS["ball"]["radius"]
		for name, other in (("laser", "infrared"), ("infrared", "laser")):
			window, (bearing, off) = FACTS[name], FACTS[name]["side"]
			a, u = math.radians(window["across"]), math.radians(window["up"])
			axis = np.array([math.cos(u) * math.cos(a), math.cos(u) * math.sin(a), math.sin(u)])
			right, high = np.array([-math.sin(a), math.cos(a), 0]), np.cross(axis, [-math.sin(a), math.cos(a), 0])

			def dark(x, y):
				x, y = np.broadcast_arrays(x, y)
				out = np.sqrt(ball ** 2 - x ** 2 - y ** 2)
				where, normal = self.ball(out[:, None] * axis + x[:, None] * right + y[:, None] * high)
				return darkness(painted(bare, where, normal, "ball", texel=0.01)[0])[0]
			t = math.radians(bearing)
			half = math.sqrt(window["seam"] ** 2 - off ** 2)   # how far either way its side runs to the round
			along = np.linspace(-0.93, 0.93, 40) * half
			side = lambda off: (off * math.cos(t) - along * math.sin(t), off * math.sin(t) + along * math.cos(t))
			self.assertGreater(dark(*side(off)).min(), 0.25, name)   # the line, all along
			self.assertLess(np.abs(dark(*side(off + 0.04))).max(), 0.05, name)   # and the strip between the two covers bare
			self.assertLess(np.abs(dark(*side(off - 0.04))).max(), 0.05, name)
			reach = math.degrees(math.acos(off / window["seam"]))
			round_ = np.radians(bearing + np.linspace(reach + 3, 360 - reach - 3, 90))
			on = dark(window["seam"] * np.cos(round_), window["seam"] * np.sin(round_)) > 0.25
			self.assertTrue(on.all(), f"{name}: {np.degrees(round_[~on])}")
			cut = np.radians(bearing + np.linspace(-0.6, 0.6, 20) * reach)   # nothing where the round would have run on
			self.assertLess(np.median(dark(window["seam"] * np.cos(cut), window["seam"] * np.sin(cut))), 0.05, name)   # the other's seam may cross it
			# it faces the other window
			b, v = math.radians(FACTS[other]["across"]), math.radians(FACTS[other]["up"])
			toward = np.array([math.cos(v) * math.cos(b), math.cos(v) * math.sin(b), math.sin(v)])
			self.assertLess(abs((math.degrees(math.atan2(toward @ high, toward @ right)) - bearing + 180) % 360 - 180), 8, name)

	def test_the_lettering_reads_toward_the_lasers_pane_and_the_arrow_points_at_it(self):
		spec, window = FACTS["aperture"], FACTS["laser"]
		a, u = math.radians(window["across"]), math.radians(window["up"])
		axis = np.array([math.cos(u) * math.cos(a), math.cos(u) * math.sin(a), math.sin(u)])
		right, high = np.array([-math.sin(a), math.cos(a), 0]), np.cross(axis, [-math.sin(a), math.cos(a), 0])
		lay = layout(screws={"nose": [], "body": [], "pockets": [], "size": 0.17})

		def inked(bearings, radius):
			# whether each bearing round the window is dark, so far from its middle
			rolls = np.radians(bearings)
			where, normal = self.ball(axis * math.sqrt(FACTS["ball"]["radius"] ** 2 - radius ** 2) + radius * (np.cos(rolls)[:, None] * right + np.sin(rolls)[:, None] * high))
			return darkness(painted(lay, where, normal, "ball", texel=0.01)[0])[0] > 0.4
		tops, feet = spec["radius"] - spec["height"] / 2, spec["radius"] + spec["height"] / 2
		for text, begins, ends in spec["words"]:   # each fills its place and nothing past it, up and down as well
			middle = inked(np.linspace(begins, ends, 200), spec["radius"])
			self.assertGreater(middle[:20].sum(), 1, text)
			self.assertGreater(middle[-20:].sum(), 1, text)
			beyond = np.sign(ends - begins)
			self.assertFalse(inked(np.linspace(begins - 3 * beyond, begins - 0.5 * beyond, 60), spec["radius"]).any(), text)
			self.assertFalse(inked(np.linspace(ends + 0.5 * beyond, ends + 3 * beyond, 60), spec["radius"]).any(), text)
			line = np.linspace(begins, ends, 200)
			for off, want in ((tops + 0.04, True), (feet - 0.04, True), (feet + 0.04, False)):
				self.assertEqual(inked(line, off).any(), want, (text, off))
		# the first letter an L: its upright first and its foot running on from it, so the drawing is not turned over
		word, begins, ends = spec["words"][0]
		self.assertEqual(word[0], "L")
		first = np.linspace(begins, begins + (ends - begins) / 6, 60)
		foot, top = np.flatnonzero(inked(first, feet - 0.03)), np.flatnonzero(inked(first, tops + 0.06))
		self.assertLess(abs(foot.min() - top.min()), 4)
		self.assertGreater(foot.max(), top.max() + 10)
		# bearings are given as seen from inside, so to whoever looks in at the pane they run clockwise; lettering
		# with its tops toward the middle runs the other way
		for _, begins, ends in spec["words"]:
			self.assertLess(ends, begins)
		bearing, tail, head, tip, shaft, wide = spec["arrow"]
		side = lambda off, radius: bearing + np.degrees(off / radius)
		for radius, across, want in ((tail - 0.03, shaft * 0.4, True), (tail + 0.04, 0, False), ((tail + head) / 2, shaft * 0.4, True), ((tail + head) / 2, wide * 0.4, False), (head - 0.02, wide * 0.4, True), (tip + 0.03, 0, True), (tip + 0.03, wide * 0.3, False), (tip - 0.04, 0, False)):
			self.assertEqual(inked(np.array([side(across, radius), side(-across, radius)]), radius).tolist(), [want] * 2, (radius, across))


class Tail(unittest.TestCase):
	def test_the_end_plates_screws_are_on_the_ducts_side(self):
		up, across = FACTS["end"]["screws"][0]
		for hand in (-1, 1):
			where = np.array([[[-87.0, -hand * across, up], [-87.0, hand * across, up]]]) * INCH
			normal = np.broadcast_to([-1.0, 0.0, 0.0], where.shape)
			out, _ = painted(layout(), where, normal, hand=hand)
			self.assertEqual((np.abs(out - COAT).max(-1) > 0.02).tolist(), [[True, False]])

	def test_a_kind_wears_its_own_coat_over_the_shared_one(self):
		lay = {"finishes": {"paint": [1, 1, 1], "pale": [2, 2, 2]}, "ink": 3, "coats": {"own": {"finishes": {"paint": [9, 9, 9]}, "labels": {"nose": []}, "about": "its"}}}
		self.assertEqual(paint.worn(lay, "own"), {"finishes": {"paint": [9, 9, 9], "pale": [2, 2, 2]}, "ink": 3, "labels": {"nose": []}, "about": "its"})
		self.assertEqual(paint.worn(lay, "other"), {"finishes": {"paint": [1, 1, 1], "pale": [2, 2, 2]}, "ink": 3})
		british = paint.worn(FACTS, "litening-british")
		self.assertEqual(paint.finishes(british), paint.finishes(FACTS))   # the build numbers them alike
		self.assertLess(paint.linear(british["finishes"]["paint"]).sum(), 0.5 * COAT.sum())
		self.assertEqual([*british["stencils"]["nose"], *british["stencils"]["body"], *british["stencils"]["shapes"]], [])

	def test_a_labels_layers_lie_one_over_another_in_their_colours(self):
		sheet = {"box": [0.0, 4.0, -7.0, 7.0], "ground": [255, 255, 255], "round": 0.3, "layers": [
			{"band": [0.2, 0.2, 3.8, 1.0], "tint": [255, 0, 0]}, {"polygon": [[1, 0.3], [1.6, 0.3], [1.6, 0.9], [1, 0.9]], "tint": [0, 0, 255]},
			{"polygon": [[0.2, 1.2], [1.2, 1.2], [1.2, 1.8], [0.2, 1.8]], "width": 0.08, "tint": [0, 0, 255]}, {"burst": [3.2, 1.5, 0.3], "tint": [0, 0, 255]},
			{"text": "II", "at": [1.5, 1.2, 2.5, 1.8], "middle": True, "tint": [0, 0, 255]}]}
		drawn = paint.label(sheet)
		tall = math.radians(14) * 8
		look = lambda x, y: drawn[round(y * paint.DENSITY), round(x * paint.DENSITY)].round(3).tolist()
		self.assertEqual(drawn.shape[:2], (round(tall * paint.DENSITY), round(4 * paint.DENSITY)))
		for place, want in (((0.5, 0.5), [1, 0, 0, 1]), ((1.3, 0.6), [0, 0, 1, 1]), ((0.7, 1.5), [1, 1, 1, 1]), ((0.2, 1.5), [0, 0, 1, 1]), ((3.2, 1.5), [0, 0, 1, 1]), ((2.8, 1.5), [1, 1, 1, 1]), ((0.01, 0.01), [0, 0, 0, 0])):
			self.assertEqual(look(*place), want, place)
		ink = drawn[round(1.5 * paint.DENSITY), round(1.5 * paint.DENSITY) : round(2.5 * paint.DENSITY), 0] < 0.5   # the lettering, in its box's middle
		self.assertGreater(ink.sum(), 4)
		self.assertAlmostEqual(np.nonzero(ink)[0].mean() / len(ink), 0.5, delta=0.06)

	def test_a_label_is_read_upright_from_outside_on_either_side(self):
		# its upper half one colour, and what the reader sees at its right another
		layers = [{"band": [0, 0, 4, 1], "tint": [255, 0, 0]}, {"band": [3, 1, 4, 2], "tint": [0, 0, 255]}]
		for near, (u0, u1) in ((True, (-7.16, 7.16)), (False, (172.84, 187.16))):
			lay = bare(labels={"body": [{"box": [40.0, 44.0, u0, u1], "ground": [255, 255, 255], "round": 0.0, "layers": layers}]})
			stations = np.array([40.5, 43.5, 45.0])
			where, normal = skin(stations, [-4.0, 4.0], -1 if near else 1)
			out, surface = painted(lay, where, normal, hand=-1)
			right = 1 if near else 0   # a reader on the pod's left has aft at the right, one on its right ahead
			self.assertEqual(out[right, 0].round(2).tolist(), [0, 0, 1], near)
			self.assertEqual(out[1 - right, 0].round(2).tolist(), [1, 1, 1], near)
			self.assertEqual(out[:2, 1].round(2).tolist(), [[1, 0, 0]] * 2, near)
			np.testing.assert_allclose(out[2], [COAT] * 2)
			np.testing.assert_allclose(surface[:2, :, 1:], np.broadcast_to(paint.LABEL, (2, 2, 2)), atol=1e-6)

	def test_every_label_lies_on_its_own_part_with_its_layers_inside_it(self):
		joint, counted = FACTS["joint"], 0
		for kind, coat in FACTS["coats"].items():
			for name, s0, s1 in (("nose", 0, joint["nose"]), ("body", joint["body"], 87)):
				for marking in coat["labels"][name]:
					counted += 1
					if "polygon" in marking:
						stations = [p[0] for p in marking["polygon"]]
					else:
						stations = marking["box"][:2]
						wide, tall = stations[1] - stations[0], math.radians(marking["box"][3] - marking["box"][2]) * paint.RADIUS
						for layer in marking["layers"]:
							places = [layer["at"][:2], layer["at"][2:]] if "at" in layer else [layer["band"][:2], layer["band"][2:]] if "band" in layer else layer.get("polygon") or [layer.get("triangle", layer.get("burst"))[:2]]
							for x, y in places:
								self.assertTrue(0 <= x <= wide + 0.01 and 0 <= y <= tall + 0.01, (kind, name, layer))
					self.assertTrue(s0 < min(stations) and max(stations) < s1, (kind, name, stations))
		self.assertGreater(counted, 5)

	def test_a_band_painted_alone_is_the_same(self):
		# the build paints the atlas a band of rows at a time
		where, normal = skin(np.arange(26, 33, 0.2), np.arange(-40, 40, 2.0), -1)
		whole = painted(FACTS, where, normal)[0]
		for rows in (slice(0, 11), slice(11, 35)):
			np.testing.assert_array_equal(painted(FACTS, where[rows], normal[rows])[0], whole[rows])
		british = paint.worn(FACTS, "litening-british")
		where, normal = skin(np.arange(10, 22, 0.1), np.arange(-10, 12, 1.0), 1)
		whole = painted(british, where, normal, part="nose")[0]
		self.assertGreater((whole.max(-1) > 0.5).mean(), 0.2)   # its labels
		for rows in (slice(0, 50), slice(50, 120)):
			np.testing.assert_array_equal(painted(british, where[rows], normal[rows], part="nose")[0], whole[rows])


class Pylon(unittest.TestCase):
	# a flat piece of the pylon's side, 6 in square about the origin, facing up
	def setUp(self):
		x, y = np.meshgrid(np.arange(-3, 3, TEXEL), np.arange(-3, 3, TEXEL), indexing="ij")
		self.where = np.stack([x, y, 0 * x], -1) * INCH
		self.away = lambda px, py: np.hypot(x - px, y - py)
		self.along, self.across = x, y
		self.coat = paint.linear(FACTS["finishes"]["jet"])

	def painted(self, lines=(), spots=(), finish="jet"):
		lay = layout()
		shape = self.along.shape
		normal = np.zeros((*shape, 3))
		normal[..., 2] = 1
		number = paint.finishes(lay).index(finish) + 1 if finish else 0
		return paint.pylon(lay, np.full(shape, number), np.ones(shape), self.where, normal, TEXEL, [np.array(line) * INCH for line in lines], np.array(spots, float) * INCH)

	def test_it_wears_the_jets_grey(self):
		for finish in ("jet", None):
			colour, surface = self.painted(finish=finish)
			self.assertLess(np.abs(colour - self.coat).max(), 1e-9)
			self.assertEqual(surface[0, 0].tolist(), [1, *FACTS["surfaces"]["jet"]])

	def test_a_joint_is_drawn_along_its_line_and_no_further(self):
		colour, _ = self.painted(lines=[[(-2, 0, 0), (0, 0, 0), (0, 2, 0)]])
		dark = 1 - colour[..., 1] / self.coat[1]
		on = ((np.abs(self.across) < 0.01) & (self.along > -2) & (self.along < 0)) | ((np.abs(self.along) < 0.01) & (self.across > 0) & (self.across < 2))
		off = np.minimum(np.hypot(self.along - np.clip(self.along, -2, 0), self.across), np.hypot(self.along, self.across - np.clip(self.across, 0, 2))) > 0.06
		self.assertGreater(dark[on].min(), 0.4)
		self.assertLess(np.abs(dark[off]).max(), 1e-9)

	def test_a_screw_is_drawn_round_its_place(self):
		size = FACTS["screws"]["size"]
		colour, _ = self.painted(spots=[(1, -1, 0)])
		dark, away = 1 - colour[..., 1] / self.coat[1], self.away(1, -1)
		self.assertGreater(dark[np.abs(away - size) < 0.01].min(), 0.2)
		self.assertGreater(dark[away < 0.03].min(), 0.4)
		self.assertLess(np.abs(dark[away > size + 0.06]).max(), 1e-9)

	def test_nothing_is_drawn_on_its_fittings(self):
		plain, _ = self.painted(finish="metal")
		drawn, _ = self.painted(finish="metal", lines=[[(-2, 0, 0), (2, 0, 0)]], spots=[(1, -1, 0)])
		self.assertTrue(np.array_equal(plain, drawn))


if __name__ == "__main__":
	unittest.main()
