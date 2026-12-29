# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The painter against the rockets' and the pods' own layouts (facts.json),
# their mottle, grain, fading and stains left out unless a test is about them.
#
# usage: python3 -I test_paint.py
import copy, json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import layout as plan  # noqa: E402
import paint  # noqa: E402

INCH = paint.INCH
TEXEL = 0.02


TABLE = json.loads((HERE / "facts.json").read_text())
FACTS = {kind: plan.of(TABLE, kind) for kind in TABLE["layout"]}


PODS = [kind for kind in FACTS if "tubes" in FACTS[kind]]
# how far off the axis each kind's stencils lie, inches
RADII = {"hydra70": 1.375, "apkws": 1.375, "lau61": 8.0, "lau131": 5.06, "lau68": 5.06, "zuni": 2.53, "lau10": 6.95}

# where each stretch of a rocket's skin that is lettered ends, inches aft of
# its tip, and its finish
STRETCHES = {
	"hydra70": [(2.4, "fuze"), (3.11, "groove"), (13.31, "paint"), (1000, "white")],
	"apkws": [(2.4, "fuze"), (3.11, "groove"), (13.31, "paint"), (14.48, "chrome"), (29.0, "section"), (1000, "white")],
	"zuni": [(18.2, "paint"), (1000, "white")],
}


def layout(kind, **changes):
	out = copy.deepcopy(FACTS[kind])
	out["wear"] = {"mottle": 0.0, "grain": 0.0, "fade": 0.0, "seal": 0.0, "stain": 0.0, "speckle": 0.0}
	out.update(changes)
	return out


def skin(stations, rolls, radius):
	# texels on a cylinder about the axis, as Blender places them (x forward,
	# y port, z up, metres) with the model's centre at station 0: places and
	# normals
	s, r = np.meshgrid(np.asarray(stations, float), np.radians(np.asarray(rolls, float)), indexing="ij")
	normal = np.stack([np.zeros_like(s), -np.sin(r), np.cos(r)], -1)
	return np.stack([-s, -radius * np.sin(r), radius * np.cos(r)], -1) * INCH, normal


def face(station, across, up, way):
	# texels on a flat face across the axis, facing forward (way 1) or aft (-1)
	a, u = np.meshgrid(np.asarray(across, float), np.asarray(up, float), indexing="ij")
	return np.stack([np.full_like(a, -station), -a, u], -1) * INCH, np.broadcast_to([float(way), 0.0, 0.0], a.shape + (3,)).copy()


def laid(lay, finish, where, normal, part="body", shade=1.0, texel=TEXEL):
	# both of paint.colour()'s: the texels' colour and their surface
	shape = where.shape[:-1]
	number = paint.finishes(lay).index(finish) + 1 if finish else 0
	return paint.colour(lay, 0.0, np.full(shape, number), np.full(shape, shade), where, normal, np.full(shape, paint.PARTS[part]), texel)


def painted(*texels, **options):
	return laid(*texels, **options)[0]


def ink(out, plain_):
	# how far each texel stands from the plain paint
	return np.abs(out - plain_).max(-1)


L = {"text": ["L"], "colour": [0, 0, 0], "height": 1.0}   # a letter whose stem and foot tell its way up and round


class Plain(unittest.TestCase):
	def tone(self, lay, name):
		return paint.linear(lay["finishes"][name])

	def test_station_roll_and_distance(self):
		where, _ = skin([10.0], [0.0, 90.0, 180.0, 270.0], 5.0)
		station, roll, off = paint.places(where, 3.0)
		np.testing.assert_allclose(station, 13.0)
		np.testing.assert_allclose(roll, [[0, 90, 180, 270]], atol=1e-9)
		np.testing.assert_allclose(off, 5.0)

	def test_colours_go_to_linear_and_back(self):
		np.testing.assert_allclose(paint.encoded(paint.linear([0, 5, 128, 255])), np.array([0, 5, 128, 255]) / 255, atol=1e-9)
		self.assertAlmostEqual(float(paint.linear(128)), 0.21586, places=4)

	def test_every_finish_wears_its_colour(self):
		for kind in FACTS:
			lay = layout(kind, plates=[])   # none over the place looked at
			for name in paint.finishes(lay):
				where, normal = skin([lay["faces"]["front"] if name == "bore" else 29.0], [100.0], 1.0)   # a tube's at its mouth
				within = 0.12 if lay["surfaces"][name][1] else 1e-9   # the bare metals' handling marks
				np.testing.assert_allclose(painted(lay, name, where, normal, "seal")[0, 0], self.tone(lay, name), rtol=within, err_msg=f"{kind} {name}")

	def test_a_texel_no_face_reaches_takes_the_coat(self):
		lay = layout("lau61")
		where, normal = skin([29.0], [100.0], 8.0)
		out, surface = laid(lay, None, where, normal, shade=0.0)
		np.testing.assert_allclose(out[0, 0], self.tone(lay, "paint"))
		np.testing.assert_allclose(surface[0, 0], [1, *lay["surfaces"]["paint"]])

	def test_the_surface_holds_the_shade_and_each_finishes_shine(self):
		# and the colour holds none of the shade, which the engine takes from
		# the surface
		for kind in FACTS:
			lay = layout(kind)
			where, normal = skin([29.0], [100.0], 1.0)
			for name in paint.finishes(lay):
				lit, shut = (laid(lay, name, where, normal, "seal", shade=shade) for shade in (1.0, 0.3))
				np.testing.assert_array_equal(lit[0], shut[0], f"{kind} {name}")
				np.testing.assert_allclose(shut[1][0, 0], [1.0 if name == "bore" else 0.3, *lay["surfaces"][name]], err_msg=f"{kind} {name}")

	def test_a_tube_darkens_from_either_mouth(self):
		lay = layout("lau61")
		front, aft, bore = lay["faces"]["front"], lay["faces"]["aft"], lay["tubes"]["bore"]
		where, normal = skin([front - 0.2, front, front + bore, front + 2 * bore, 29.0, aft - bore, aft], [100.0], 1.0)
		share = painted(lay, "bore", where, normal)[:, 0, 0] / self.tone(lay, "bore")[0]
		# a cylinder's wall sees the sky through its end over (z^2 + 2) / 2 sqrt(z^2 + 4) - z / 2 of its view, z radii in
		one, two = (paint.DEEP + (1 - paint.DEEP) * seen / 0.5 for seen in (3 / (2 * math.sqrt(5)) - 0.5, 6 / (2 * math.sqrt(8)) - 1))
		np.testing.assert_allclose(share, [1, 1, one, two, paint.DEEP, one, 1], atol=2e-3)


class Rocket(Plain):
	def test_the_bands_and_their_edges(self):
		for kind, other in (("hydra70", "fuze"), ("zuni", "graphite")):
			lay = layout(kind)
			for key, finish, tint in (("yellow", "paint", "yellowed"), ("band", "white", "brown")):
				s0, s1 = lay[key]
				where, normal = skin([s0 - 0.1, s0, s0 + 0.1, s1 - 0.1, s1 + 0.1], [200.0], 1.3)
				out = painted(lay, finish, where, normal)[:, 0]
				under, over = self.tone(lay, finish), paint.linear(lay[tint])
				for got, want in zip(out, (under, (under + over) / 2, over, over, under)):
					np.testing.assert_allclose(got, want, atol=1e-9, err_msg=f"{kind} {key}")
				# another finish at the same stations keeps its own
				np.testing.assert_allclose(painted(lay, other, where, normal)[2, 0], self.tone(lay, other), atol=1e-9)

	def test_the_foils_three_holes(self):
		lay = layout("hydra70")
		foil = lay["seal"]
		rolls = np.radians(np.arange(0, 360, 1.0))
		where = np.stack([np.full_like(rolls, -55.0), -foil["ring"] * np.sin(rolls), foil["ring"] * np.cos(rolls)], -1)[None] * INCH
		aft = np.broadcast_to([-1.0, 0.0, 0.0], where.shape)
		dark = painted(lay, "foil", where, aft, "seal")[0].max(-1) < 0.05
		self.assertEqual(int((dark & ~np.roll(dark, 1)).sum()), 3)
		# each on a land between two of the mouth's lobes
		lands = [(lay["mouth"]["roll"] + 120 * k) % 360 for k in range(3)]
		self.assertTrue(dark[lands].all(), np.flatnonzero(dark))
		self.assertEqual(120 % (360 / lay["mouth"]["lobes"]), 0)
		self.assertFalse((painted(lay, "foil", where, -aft, "seal")[0].max(-1) < 0.05).any(), "holes on the foil's inner face")
		shine = laid(lay, "foil", where, aft, "seal")[1][0]
		self.assertLess(shine[dark, 2].max(), 0.2)   # a hole does not shine as the foil does
		np.testing.assert_allclose(shine[~dark, 2].max(), lay["surfaces"]["foil"][1])


class Stencils(Plain):
	def box(self, marking, kind, side, n=60):
		# a grid over a marking's box on a side: (texels' places, normals), its
		# rows from the box's top and columns as read
		radius = RADII[kind]
		(s0, s1), (a0, a1) = marking["station"], marking["arc"]
		s = np.linspace(s0, s1, n + 2)[1:-1]
		arc = np.degrees(np.linspace(a1, a0, n + 2)[1:-1] / radius)
		where, normal = skin(s if side == "left" else s[::-1], 270 + arc if side == "left" else 90 - arc, radius)
		return where.swapaxes(0, 1), normal.swapaxes(0, 1)

	def test_every_stencil_shows_on_its_sides_alone(self):
		for kind in FACTS:
			for marking in FACTS[kind]["stencils"]:
				lay = layout(kind, stencils=[marking], lines=[])
				finish = next(name for end, name in STRETCHES.get(kind, [(1000, "paint")]) if marking["station"][1] < end)
				tone, tint = self.tone(lay, finish), paint.linear(marking["colour"])
				for side in ("left", "right"):
					where, normal = self.box(marking, kind, side, 160)
					share = float((ink(painted(lay, finish, where, normal), tone) > 0.5 * np.abs(tint - tone).max()).mean())
					if side in marking.get("sides", ("left", "right")):
						self.assertGreater(share, 0.04, f"{kind} {marking} on the {side}")
						self.assertLess(share, 0.85 if "shape" in marking else 0.5, f"{kind} {marking} on the {side}")
					else:
						self.assertEqual(share, 0.0, f"{kind} {marking} on the {side}")

	def read(self, side, finish="paint", part="body", inward=False, **changes):
		# the L laid on the pod's side, as a reader there sees it
		marking = {"station": [30.0, 32.0], "arc": [-1.0, 1.0], **L, **changes}
		lay = layout("lau61", stencils=[marking])
		where, normal = self.box(marking, "lau61", side)
		dark = ink(painted(lay, finish, where, -normal if inward else normal, part), self.tone(lay, finish)) > 0.05
		return dark

	def test_it_reads_aft_on_the_left_and_forward_on_the_right(self):
		for side in ("left", "right"):
			dark = self.read(side)
			rows, columns = np.nonzero(dark)
			self.assertEqual((rows.min(), columns.min()), (0, 0), side)   # its stem to the top, at the reader's left
			self.assertGreater(dark[:, :5].mean(), 0.8, side)
			self.assertGreater(dark[-4:, : columns.max()].mean(), 0.8, side)   # its foot along the bottom
			self.assertEqual(dark[:40, 25:].sum(), 0, side)

	def test_one_marked_aft_reads_aft_on_both_sides(self):
		# lettering a rocket carries all round it: from the right it stands on
		# its head, as the left's would seen from there
		self.assertTrue((self.read("left", aft=True) == self.read("left")).all())
		self.assertGreater((self.read("right", aft=True) == self.read("right")[::-1, ::-1]).mean(), 0.98)

	def test_one_round_the_body_keeps_its_top_toward_the_nose(self):
		for side in ("left", "right"):
			dark = self.read(side, upward=True)
			# rows from the line's start (up the left side, down the right),
			# columns from the nose aft
			along = dark[::-1] if side == "left" else dark[:, ::-1]
			self.assertGreater(along[:5].mean(), 0.8, side)   # the stem across the line's start
			self.assertGreater(along[:30, -4:].mean(), 0.8, side)   # the foot along the line's aft edge
			self.assertEqual(along[25:, :40].sum(), 0, side)

	def test_a_shape_stands_as_it_is_drawn(self):
		# an arrow's head at its box's upper left, as its reader on each side
		# sees it
		for side in ("left", "right"):
			dark = self.read(side, shape=[[[0, 0], [1, 0], [0, 1]]])
			self.assertTrue(dark[:20, :20].all(), side)
			self.assertFalse(dark[-20:, -20:].any(), side)
			self.assertAlmostEqual(dark.mean(), 0.5, delta=0.05)

	def test_only_the_bodys_coated_skin_takes_it(self):
		self.assertTrue(self.read("left").any())
		self.assertFalse(self.read("left", part="seal").any())
		self.assertFalse(self.read("left", inward=True).any())
		self.assertFalse(self.read("left", finish="box").any())
		# nor what stands on the pod's skin
		marking = {"station": [30.0, 32.0], "arc": [-1.0, 1.0], **L}
		lay = layout("lau61", stencils=[marking])
		where, normal = skin(np.linspace(30.05, 31.9, 40), np.linspace(264, 276, 40), 8.2)
		self.assertEqual(ink(painted(lay, "paint", where, normal), self.tone(lay, "paint")).max(), 0)
		# the skin wherever the layout says it stands over the ring
		lay = layout("lau131", stencils=[marking])
		for radius, any_ in ((5.06, True), (5.13, False)):
			where, normal = skin(np.linspace(30.05, 31.9, 40), np.linspace(262, 278, 40), radius)
			self.assertEqual(bool(ink(painted(lay, "paint", where, normal), self.tone(lay, "paint")).max() > 0.05), any_, radius)

	def test_a_printers_pitch_gives_every_letter_one_cell(self):
		wide = paint.lettered(["MMMMMMMM", "I I I I"], 800, 200, fixed=True)
		loose = paint.lettered(["MMMMMMMM", "I I I I"], 800, 200)
		for k in range(0, 8, 2):
			cell = wide[100:, k * 100 : (k + 1) * 100]
			middle = (cell.sum(0) * np.arange(100)).sum() / cell.sum()
			self.assertAlmostEqual(middle, 50, delta=4)
			if k < 6:
				self.assertEqual(wide[100:, (k + 1) * 100 : (k + 2) * 100].sum(), 0)
		self.assertLess(loose[100:].any(0).nonzero()[0].max(), 500)

	def test_a_filled_line_runs_its_boxs_width(self):
		filled, loose = (paint.lettered(["LAUNCHER", "NSN"], 800, 100, filled=way).astype(bool) for way in (True, False))
		for half in (slice(0, 50), slice(50, 100)):
			self.assertGreater(np.ptp(filled[half].any(0).nonzero()[0]), 790)
			self.assertLess(np.ptp(loose[half].any(0).nonzero()[0]), 400)
		np.testing.assert_array_equal(filled.any(1), loose.any(1))   # as tall either way
		drawn = paint.plate([{"box": [0.1, 0.1, 0.9, 0.4], "text": ["NSN"], "filled": True}], 12.0, 2.5)
		across = drawn.any(0).nonzero()[0] / drawn.shape[1]
		np.testing.assert_allclose([across.min(), across.max()], [0.1, 0.9], atol=0.01)

	def test_a_stencil_marked_fixed_keeps_the_pitch(self):
		marking = {"station": [0.0, 8.0], "arc": [0.0, 1.0], "text": ["MMMMMMMM", "I"], "height": 0.8}
		for fixed, first in ((True, 20), (False, 0)):
			drawn = paint.stencil({**marking, "fixed": fixed})
			columns = drawn[drawn.shape[0] // 2 :].any(0).nonzero()[0]
			self.assertAlmostEqual(columns.min(), first, delta=6)   # an I stands in the middle of its cell, 60 across

	def test_the_weight_thickens_the_strokes(self):
		thin, thick = (paint.lettered(["LAUNCHER"], 800, 100, weight=w, middle=True) for w in (0.0, 0.05))
		self.assertGreater((thick > 0.5).mean(), 1.2 * (thin > 0.5).mean())

	def test_the_middle_and_the_left(self):
		left, middle = (paint.lettered(["II"], 400, 40, middle=m).any(0).nonzero()[0] for m in (False, True))
		self.assertEqual(left.min(), 0)
		self.assertAlmostEqual((middle.min() + middle.max()) / 2, 200, delta=2)

	def test_fading_lightens_it(self):
		marking = {"station": [30.0, 32.0], "arc": [-1.0, 1.0], **L}
		lay = layout("lau61", stencils=[marking])
		where, normal = self.box(marking, "lau61", "left")
		fresh = ink(painted(lay, "paint", where, normal), self.tone(lay, "paint"))
		lay["wear"]["fade"] = 0.5
		faded = ink(painted(lay, "paint", where, normal), self.tone(lay, "paint"))
		self.assertLess(faded[fresh > 0.1].mean(), 0.9 * fresh[fresh > 0.1].mean())


class Lines(Plain):
	# the lines round the covers in the APKWS's section: one drawn alone, 4 in
	# long and 30 degrees either side of the left
	def drawn(self, stations, rolls, finish="section", **changes):
		line = {"station": [18.0, 22.0], "roll": [270], "half": 30, "corner": 0.0, "width": 0.05, "colour": [0, 0, 0], **changes}
		lay = layout("apkws", stencils=[], lines=[line])
		return ink(painted(lay, finish, *skin(stations, rolls, 1.375), texel=0.005), self.tone(lay, finish)) > 0.5 * self.tone(lay, finish).max()

	def test_it_runs_round_its_cover_alone(self):
		self.assertTrue(self.drawn([18.0, 22.0], np.linspace(241, 299, 60)).all())   # its two ends
		self.assertTrue(self.drawn(np.linspace(18, 22, 60), [240, 300]).all())   # its two sides
		self.assertFalse(self.drawn(np.linspace(18.1, 21.9, 30), np.linspace(243, 297, 30)).any())   # not its middle
		self.assertFalse(self.drawn(np.linspace(17, 23, 30), [60, 90, 180, 235, 305]).any())
		self.assertFalse(self.drawn([17.9, 22.1], np.linspace(241, 299, 60)).any())

	def test_one_across_the_top_joins_up(self):
		self.assertTrue(self.drawn([18.0], [350, 0, 10], roll=[0]).all())
		self.assertEqual(self.drawn(np.linspace(17, 23, 7), [330, 30], roll=[0]).sum(), 10)

	def test_its_corners_are_rounded(self):
		edge = 270 + 30 - math.degrees(0.05 / 1.375)
		self.assertTrue(self.drawn([18.0], [edge])[0, 0])
		self.assertFalse(self.drawn([18.0], [edge], corner=0.4)[0, 0])
		bend = 0.4 * (1 - math.sqrt(0.5))   # the middle of the corner's turn
		self.assertTrue(self.drawn([18.0 + bend], [300 - math.degrees(bend / 1.375)], corner=0.4)[0, 0])

	def test_a_dashed_one_is_drawn_and_left_by_turns(self):
		side = self.drawn(np.linspace(18.02, 21.98, 400), [300], dash=[0.3, 0.1])[:, 0]
		self.assertAlmostEqual(side.mean(), 0.75, delta=0.04)
		self.assertAlmostEqual(np.count_nonzero(np.diff(side.astype(int)) == 1), 9, delta=1)

	def test_the_section_alone_takes_it(self):
		for finish in ("white", "worn", "metal"):
			self.assertFalse(self.drawn([18.0, 22.0], [270], finish=finish).any(), finish)


class Plates(Plain):
	def spot(self, name, radius=8.0, n=120, spread=0.0, kind="lau61"):
		plate = FACTS[kind]["plates"][name] if isinstance(name, int) else next(p for p in FACTS[kind]["plates"] if p["name"] == name)
		(s0, s1), (r0, r1) = plate["station"], plate["roll"]
		wide = math.degrees(spread / 8.0)
		where, normal = skin(np.linspace(s0 - spread, s1 + spread, n + 2)[1:-1], np.linspace(r1 + wide, r0 - wide, n + 2)[1:-1], radius)
		return where.swapaxes(0, 1), normal.swapaxes(0, 1)   # rows down, columns aft, as it is read

	def test_each_plate_is_lettered_on_its_own_colour(self):
		for kind in (kind for kind in PODS if "plates" in FACTS[kind]):
			lay = layout(kind)
			tone = self.tone(lay, "decal")
			for i, plate in enumerate(lay["plates"]):
				where, normal = self.spot(i, RADII[kind] + 0.03, kind=kind)
				dark = ink(painted(lay, "decal", where, normal), tone) > 0.12
				self.assertGreater(dark.mean(), 0.02, f"{kind} {plate['name']}")
				# on both halves of it round the body, one across the top line too
				self.assertGreater(min(half.sum() for half in np.array_split(dark, 2)), 0, f"{kind} {plate['name']}")
				self.assertLess(dark.mean(), 0.5, f"{kind} {plate['name']}")
				np.testing.assert_allclose(painted(lay, "decal", where, normal)[~dark].max(0), tone, atol=1e-9)

	def test_a_plate_reads_as_it_is_drawn(self):
		lay = layout("lau61")
		lay["lettering"]["data"] = [{"box": [0.0, 0.0, 1.0, 1.0], "text": ["L"]}]
		where, normal = self.spot("data", 8.03)
		dark = ink(painted(lay, "decal", where, normal), self.tone(lay, "decal")) > 0.3
		rows, columns = np.nonzero(dark)
		self.assertLess(columns.min(), 3)
		self.assertGreater(dark[20:90, :12].mean(), 0.8)
		self.assertEqual(dark[20:80, 40:].sum(), 0)

	def test_one_on_the_right_reads_forward(self):
		# each of the LAU-68's names, seen by someone facing it: rows from its
		# upper edge, columns from their left, aft on the right side
		lay = layout("lau68", plates=[{**plate, "corner": 0.0} for plate in FACTS["lau68"]["plates"]])
		lay["lettering"]["name"] = [{"box": [0.0, 0.0, 1.0, 1.0], "text": ["L"]}]
		read = []
		for i, right in ((0, True), (1, False)):
			where, normal = self.spot(i, 5.09, kind="lau68")
			dark = ink(painted(lay, "decal", where, normal), self.tone(lay, "decal")) > 0.12
			dark = dark[::-1, ::-1] if right else dark
			rows, columns = np.nonzero(dark)
			self.assertLess(columns.min(), 3)
			self.assertGreater(dark[20:90, :2].mean(), 0.8)   # its stem, a plate this long
			self.assertEqual(dark[20:80, 40:].sum(), 0)
			read.append(dark)
		self.assertLess((read[0] != read[1]).mean(), 0.02)

	def test_a_rounded_corner_shows_the_coat(self):
		# under a label and just outside its corner, but for one with none
		(s0, s1), (r0, r1) = FACTS["lau68"]["plates"][0]["station"], FACTS["lau68"]["plates"][0]["roll"]
		where, normal = skin([s0 + 0.1, (s0 + s1) / 2, s1 - 0.1], [r0 + 1, r1 - 1], 5.06)
		for corner, seen in ((0.7, [True, False, True]), (0.0, [False, False, False])):
			lay = layout("lau68", stencils=[], lines=[])
			lay["plates"] = [{**lay["plates"][0], "corner": corner}]
			coat = ink(painted(lay, "paint", where, normal), self.tone(lay, "paint")).max(1)
			self.assertEqual([bool(c < 1e-9) for c in coat], seen, corner)

	def test_a_dark_line_runs_round_the_lau68s_panel(self):
		lay = layout("lau68", stencils=[], plates=[])
		tone, (s0, s1), (r0, r1) = self.tone(lay, "paint"), *(lay["panel"][k] for k in ("station", "roll"))
		middle, half = (s0 + s1) / 2, (r0 + r1) / 2
		shade = lambda s, r: float(ink(painted(lay, "paint", *skin([s], [r], 5.06)), tone).max())
		off = math.degrees(0.05 / 5.06)
		for s, r in ((s0 - 0.05, half), (s1 + 0.05, half), (middle, r0 - off), (middle, r1 + off)):
			self.assertGreater(shade(s, r), 0.1)
		for s, r in ((s0 - 0.3, half), (s1 + 0.3, half), (middle, r0 - 6 * off), (middle, r1 + 6 * off), (middle, half)):
			self.assertLess(shade(s, r), 1e-9)

	def test_the_skin_under_a_plate_wears_its_colour(self):
		lay = layout("lau61")
		where, normal = self.spot("data")
		out, surface = laid(lay, "paint", where, normal)
		np.testing.assert_allclose(out, np.broadcast_to(self.tone(lay, "decal"), where.shape), atol=1e-9)
		np.testing.assert_allclose(surface[..., 1:], np.broadcast_to(lay["surfaces"]["decal"], where.shape[:-1] + (2,)))

	def test_a_dark_seal_runs_round_it_and_ends(self):
		lay = layout("lau61", stencils=[])
		lay["wear"]["seal"] = 0.35
		tone = self.tone(lay, "paint")
		(s0, s1), (r0, r1) = lay["plates"][1]["station"], lay["plates"][1]["roll"]
		at = lambda s, r: (painted(lay, "paint", *skin([s], [r], 8.0))[0, 0] / tone).max()
		# its outer edge wanders, a quarter to three quarters of an inch off
		along = np.linspace(r0 + 2, r1 - 2, 200)
		dark = lambda off: float((painted(lay, "paint", *skin([s1 + off], along, 8.0))[0, :, 0] / tone[0] < 0.9).mean())
		self.assertEqual(dark(0.2), 1.0)
		self.assertTrue(0.2 < dark(0.5) < 0.8, dark(0.5))
		self.assertLess(dark(0.68), 0.15)
		for s, r in ((s0 - 0.1, 285), (s1 + 0.1, 285), (46.5, r0 - 0.7), (46.5, r1 + 0.7)):
			self.assertAlmostEqual(at(s, r), 0.65, delta=0.02)
		for s, r in ((s0 - 1.0, 285), (s1 + 1.0, 285), (46.5, r0 - 7)):
			self.assertAlmostEqual(at(s, r), 1.0, places=9)

	def test_rust_stains_the_plates_alone(self):
		lay = layout("lau61", stencils=[])
		lay["lettering"] = {k: [] for k in lay["lettering"]}
		lay["wear"]["stain"] = 0.7
		where, normal = self.spot("warning", 8.03)
		out, surface = laid(lay, "decal", where, normal)
		stained = ink(out, self.tone(lay, "decal"))
		self.assertGreater(surface[stained > 0.2, 1].min(), surface[stained < 0.01, 1].max() + 0.05)   # rust is dull
		self.assertGreater(stained.max(), 0.2)
		self.assertLess(np.median(stained), 0.15)
		where, normal = skin(np.linspace(20, 25, 40), np.linspace(270, 300, 40), 8.0)
		self.assertEqual(ink(painted(lay, "paint", where, normal), self.tone(lay, "paint")).max(), 0)


class Bulkheads(Plain):
	def read(self, side, mark, spread=0.6, station=None, finish=None, n=80, lay=None):
		# a square round a mark, as someone facing the bulkhead sees it: rows
		# from its top, columns from their left (the pod's right, from ahead)
		lay = lay or layout("lau61")
		finish = finish or {"front": "dark", "aft": "pale"}[side]
		a, u = mark["place"]
		across = np.linspace(a - spread, a + spread, n)
		where, normal = face(lay["faces"][side] if station is None else station, across if side == "aft" else across[::-1], np.linspace(u + spread, u - spread, n), 1 if side == "front" else -1)
		out = painted(lay, finish, where, normal, texel=0.015)
		return ink(out, self.tone(lay, finish)).swapaxes(0, 1)

	def test_every_mark_shows_on_its_own_bulkhead(self):
		# on whichever of its fittings it stands
		for kind, side, finish in (("lau61", "front", "dark"), ("lau61", "aft", "pale"), ("lau131", "aft", "pale"), ("lau68", "aft", "pale"), ("lau10", "front", "label"), ("lau10", "aft", "red"), ("lau10", "aft", "pale")):
			for mark in FACTS[kind]["marks"][side]:
				lay, name = layout(kind), f"{kind} {side} {mark} on {finish}"
				lay["marks"][side] = [mark]
				lay[side]["holes"] = []
				lay["surfaces"][finish] = [0.5, 0]   # bare metal's handling marks are not lettering
				self.assertGreater((self.read(side, mark, lay=lay, finish=finish) > 0.1).sum(), 10, name)
				self.assertEqual(self.read(side, mark, lay=lay, finish=finish, station=30.0).max(), 0, f"{name} half way along")
				lay["marks"][side] = []
				self.assertEqual(self.read(side, mark, lay=lay, finish=finish).max(), 0, f"{name} left out")

	def test_a_word_in_lines_stands_letter_over_letter(self):
		lay = layout("lau10")
		mark = {"place": [2.0, 1.0], "size": [0.5, 1.0], "text": ["I", " "]}
		lay["marks"]["front"], lay["front"]["holes"] = [mark], []
		dark = self.read("front", mark, spread=0.5, lay=lay) > 0.1
		self.assertGreater(dark[5:35].any(1).mean(), 0.9)
		self.assertEqual(dark[42:].sum(), 0)

	def test_every_tube_has_its_number_beside_it(self):
		tubes, marks = FACTS["lau61"]["tubes"], [m for m in FACTS["lau61"]["marks"]["front"] if m.get("text", "").isdigit()]
		self.assertEqual(sorted(int(m["text"]) for m in marks), list(range(1, sum(tubes["rows"]) + 1)))
		place = {int(m["text"]): m["place"] for m in marks}
		for i, row in enumerate(tubes["numbers"]):
			up = ((len(tubes["rows"]) - 1) / 2 - i) * tubes["pitch"] * 3**0.5 / 2
			for k, number in enumerate(row):
				across = ((len(row) - 1) / 2 - k) * tubes["pitch"]
				away = np.hypot(place[number][0] - across, place[number][1] - up)
				self.assertGreater(away, tubes["mouth"], f"{number} in its own tube")
				self.assertLess(away, tubes["mouth"] + 0.3, f"{number} away from its tube")

	def test_the_letters_face_who_reads_them(self):
		for side in ("front", "aft"):
			lay = layout("lau61")
			mark = {"place": [2.0, 1.0], "size": [1.0, 1.0], "text": "L"}
			lay["marks"][side] = [mark]
			lay[side]["holes"] = []
			dark = self.read(side, mark, spread=0.5, lay=lay) > 0.1
			columns = np.nonzero(dark.any(0))[0]
			stem = dark[10:60].mean(0)
			self.assertGreater(stem[columns.min() : columns.min() + 6].max(), 0.9, side)
			self.assertEqual(dark[10:60, columns.min() + 22 :].sum(), 0, side)
			self.assertGreater(dark[-10:-4, columns.min() : columns.max()].mean(), 0.8, side)

	def test_a_turned_word_leans_to_its_readers_left(self):
		# an I laid a quarter turn to the left lies level, its foot to the right
		for side in ("front", "aft"):
			lay = layout("lau61")
			lay[side]["holes"] = []
			upright, turned = ({"place": [2.0, 1.0], "size": [1.0, 1.0], "text": "L", **({"turn": t} if t else {})} for t in (0, 90))
			dark = []
			for mark in (upright, turned):
				lay["marks"][side] = [mark]
				dark.append(self.read(side, mark, spread=0.5, lay=lay) > 0.1)
			self.assertGreater((np.rot90(dark[0]) == dark[1]).mean(), 0.97, side)
			self.assertLess((np.rot90(dark[0], -1) == dark[1]).mean(), 0.9, side)

	def test_the_small_holes(self):
		for kind, side in ((kind, side) for kind in PODS for side in ("front", "aft")):
			lay = layout(kind)
			for a, u in lay[side]["holes"]:
				where, normal = face(lay["faces"][side], [a, a + 0.2], [u], 1 if side == "front" else -1)
				out = painted(lay, {"front": "dark", "aft": "pale"}[side], where, normal)[:, 0].max(-1)
				self.assertLess(out[0], 0.005)
				self.assertGreater(out[1], 0.01)

	def test_dirt_specks_the_aft_one_alone(self):
		lay = layout("lau61")
		lay["wear"]["speckle"] = 0.55
		lay["marks"] = {"front": [], "aft": [], "tag": ""}
		for side, finish in (("aft", "pale"), ("front", "dark"), ("aft", "paint")):
			lay[side]["holes"] = []
			specks = self.read(side, {"place": [0, 0]}, 6.0, finish=finish, n=200, lay=lay) / self.tone(lay, finish).max()
			if finish == "pale":
				self.assertGreater(specks.max(), 0.3)
				self.assertLess(specks.max(), 0.56)
				self.assertTrue(0.02 < (specks > 0.1).mean() < 0.3, (specks > 0.1).mean())
			else:
				self.assertEqual(specks.max(), 0)

	def test_the_makers_tag_reads_up_from_its_lower_end(self):
		lay = layout("lau61", tag={"corners": [[1.0, 3.0], [1.4, 3.0], [1.4, 1.0], [1.0, 1.0]]})
		lay["marks"]["tag"] = "L"
		across, up = np.linspace(1.4, 1.0, 82)[1:-1], np.linspace(1.0, 3.0, 402)[1:-1]
		where, normal = face(lay["faces"]["aft"], across, up, -1)
		dark = painted(lay, "metal", where, normal, texel=0.01).max(-1) < 0.2
		self.assertTrue(dark.any())
		# along the tag from its lower end; across it from the letters' foot to
		# their top, which lies to the left of a line read upward
		sides, along = np.nonzero(dark)
		self.assertLess(along.min(), 40)
		self.assertGreater(dark[20:60, along.min() : along.min() + 8].mean(), 0.5)
		foot, top = dark[:, along.min() + 15 : along.max()].mean(1)[16:28].max(), dark[:, along.min() + 15 : along.max()].mean(1)[50:].max()
		self.assertGreater(foot, 0.9)
		self.assertEqual(top, 0)


class Coating(Plain):
	def test_the_mottle_is_as_strong_as_it_says(self):
		lay = layout("lau61", stencils=[], plates=[])
		lay["wear"]["mottle"] = 0.045
		where, normal = skin(np.linspace(2, 26, 160), np.linspace(120, 260, 160), 8.0)
		out = painted(lay, "paint", where, normal)[..., 0] / self.tone(lay, "paint")[0]
		self.assertAlmostEqual(out.std(), 0.045, delta=0.012)
		self.assertAlmostEqual(out.mean(), 1.0, delta=0.02)

	def test_the_bumps_are_as_deep_as_they_say_on_the_coat_alone(self):
		lay = layout("lau61")
		where, _ = skin(np.linspace(2, 26, 300), np.linspace(120, 260, 300), 8.0)
		coat = np.ones(where.shape[:2], bool)
		coat[:, :100] = False
		rise = paint.height(lay, where, coat)
		self.assertEqual(np.abs(rise[~coat]).max(), 0)
		self.assertAlmostEqual(rise[coat].std(), lay["bumps"]["depth"], delta=0.3 * lay["bumps"]["depth"])

	def patch(self, slope, axis):
		# a flat square of texels 0.02 in across, rising `slope` along an axis
		n = 24
		v, u = np.mgrid[0:n, 0:n] * TEXEL
		where = np.stack([u, v, np.zeros_like(u)], -1) * INCH
		return where, (u if axis == 1 else v) * slope, np.ones((n, n), bool)

	def test_a_slope_leans_the_normal_against_its_rise(self):
		for axis, channel in ((1, 0), (0, 1)):
			where, rise, covered = self.patch(0.5, axis)
			out = 2 * paint.normals(rise, where, covered, TEXEL) - 1
			want = np.zeros(3)
			want[channel], want[2] = -0.5 / math.hypot(1, 0.5), 1 / math.hypot(1, 0.5)
			np.testing.assert_allclose(out[8, 8], want, atol=1e-9)

	def test_no_slope_is_read_across_two_islands(self):
		where, rise, covered = self.patch(0.0, 1)
		where[:, 12:] += 5 * INCH   # the next island's face lies elsewhere
		rise[:, 12:] = 0.1
		out = paint.normals(rise, where, covered, TEXEL)
		np.testing.assert_allclose(out, np.broadcast_to([0.5, 0.5, 1.0], out.shape), atol=1e-9)

	def test_an_uncovered_texel_lies_flat(self):
		where, rise, covered = self.patch(0.5, 1)
		covered[5, 5] = False
		np.testing.assert_allclose(paint.normals(rise, where, covered, TEXEL)[5, 5], [0.5, 0.5, 1.0])

	def test_a_drawing_finer_than_the_texels_fades_evenly(self):
		lines = np.tile([1.0, 0.0, 0.0, 0.0], (200, 100))   # strokes a pixel wide, one in four
		soft = paint.softened(lines, 200, 0.05)   # ten pixels a texel
		self.assertEqual(soft.shape, (40, 80))
		self.assertLess(np.ptp(soft), 0.35)
		self.assertAlmostEqual(soft.mean(), 0.25, delta=0.02)
		self.assertIs(paint.softened(lines, 60, 0.02), lines)


# the finish tests are Plain's; the classes sharing its helper leave them out
for shared in (Rocket, Stencils, Plates, Bulkheads, Coating):
	for name in [n for n in dir(Plain) if n.startswith("test_")]:
		setattr(shared, name, None)


if __name__ == "__main__":
	unittest.main()
