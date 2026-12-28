# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The painter against the rack's own layout (facts.json), its mottle, grain,
# dirt and chips left out unless a test is about them. Texels are laid out as
# someone looking at a face sees it, worked out here from the way they look.
#
# usage: python3 -I test_paint.py
import copy, json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paint  # noqa: E402

INCH = paint.INCH
CENTRE = (-0.5, 0.0, -3.07)
CANT = math.radians(5)
TEXEL = 0.03
UP, AHEAD = np.array([0.0, 0, 1]), np.array([1.0, 0, 0])
QUIET = {"mottle": 0.0, "grain": 0.0, "grime": 0.0, "chips": 0.0}
L = {"text": ["L"]}   # a letter whose stem and foot tell its way up and round


def plain(entry):
	if isinstance(entry, dict):
		return plain(entry["value"]) if "value" in entry else {k: plain(v) for k, v in entry.items() if not isinstance(v, str)}
	return [plain(v) for v in entry] if isinstance(entry, list) else entry


LAYOUTS = json.loads((HERE / "facts.json").read_text())["layout"]
FACTS, SMART = (plain(paint.kind(LAYOUTS, name)) for name in ("bru33", "bru55"))


def layout(**changes):
	out = copy.deepcopy(FACTS)
	out["wear"] = dict(QUIET)
	out.update(changes)
	return out


def metres(place):
	return (np.asarray(place, float) - CENTRE) * INCH


def plate(side, v, d, p=0.0):
	# texels on a face parallel to a unit's outer plate (side 1 port, -1
	# starboard), as someone facing it sees them: rows down it from `d`,
	# columns to their right from `v`, `p` out from it. Places and normals
	out, up = FACTS["unit"]["corner"]
	normal = np.array([0, side * math.cos(CANT), math.sin(CANT)])   # its foot outboard, so it looks up a little
	down = np.array([0, side * math.sin(CANT), -math.cos(CANT)])
	right = np.cross(-normal, UP)
	right /= np.linalg.norm(right)
	d, v = np.meshgrid(np.atleast_1d(d), np.atleast_1d(v), indexing="ij")
	where = np.array([0, side * out, up]) + v[..., None] * right + d[..., None] * down + p * normal
	return metres(where), np.broadcast_to(normal, where.shape).copy()


def level(x, y, z=0.0, way=1):
	# texels on a level face `z` over the crown, facing up (or, way -1, down):
	# rows along x, columns along y
	x, y = np.meshgrid(np.atleast_1d(x), np.atleast_1d(y), indexing="ij")
	return metres(np.stack([x, y, np.broadcast_to(z, x.shape)], -1)), np.broadcast_to([0.0, 0, way], x.shape + (3,)).copy()


def laid(lay, finish, where, normal, shade=1.0, texel=TEXEL):
	# both of paint.colour()'s: the texels' colour and their surface
	shape = where.shape[:-1]
	number = paint.finishes(lay).index(finish) + 1 if finish else 0
	return paint.colour(lay, CENTRE, CANT, np.full(shape, number), np.full(shape, shade), where, normal, texel)


def painted(*texels, **options):
	return laid(*texels, **options)[0]


def tone(name):
	return paint.linear(FACTS["finishes"][name])


def light(out):
	return out.mean(-1)


class Coat(unittest.TestCase):
	def test_colours_go_to_linear_and_back(self):
		np.testing.assert_allclose(paint.encoded(paint.linear([0, 5, 128, 255])), np.array([0, 5, 128, 255]) / 255, atol=1e-9)
		self.assertAlmostEqual(float(paint.linear(128)), 0.21586, places=4)

	def test_a_place_on_either_unit_is_read_in_the_units_own_terms(self):
		for side in (1, -1):
			where, _ = plate(side, [-6.0, 7.5], [0.0, 5.5], 0.4)
			v, d, p = paint.plated(FACTS, CANT, *paint.places(where, CENTRE))
			np.testing.assert_allclose(v, [[-6, 7.5]] * 2, atol=1e-9)
			np.testing.assert_allclose(d, [[0, 0], [5.5, 5.5]], atol=1e-9)
			np.testing.assert_allclose(p, 0.4, atol=1e-9)

	def test_every_finish_wears_its_colour(self):
		where, normal = level(5.0, 3.0, -3.4, -1)
		for rack, name in [(FACTS, name) for name in paint.finishes(FACTS)] + [(SMART, name) for name in paint.finishes(SMART)]:
			lay = {**copy.deepcopy(rack), "wear": dict(QUIET)}
			got = painted(lay, name, where, normal)[0, 0]
			if name == "data":   # lined
				continue
			np.testing.assert_allclose(got, paint.linear(rack["finishes"][name]), rtol=0.2 if lay["surfaces"][name][1] else 1e-9, err_msg=name)   # the bare metals' handling marks

	def test_a_texel_no_face_reaches_takes_the_paint(self):
		where, normal = level(5.0, 3.0)
		out, surface = laid(layout(), None, where, normal, 0.0)
		np.testing.assert_allclose(out[0, 0], tone("paint"))
		np.testing.assert_allclose(surface[0, 0], [1, *FACTS["surfaces"]["paint"]])

	def test_the_surface_holds_the_shade_and_each_finishes_shine(self):
		# and the colour holds none of the shade, which the engine takes from
		# the surface
		lay = layout()
		where, normal = level(5.0, 3.0, -3.4, -1)
		for name in paint.finishes(lay):
			lit, shut = (laid(lay, name, where, normal, shade) for shade in (1.0, 0.3))
			np.testing.assert_array_equal(lit[0], shut[0], name)
			np.testing.assert_allclose(shut[1][0, 0], [0.3, *lay["surfaces"][name]], err_msg=name)

	def test_the_mottle_and_the_grain_are_as_strong_as_they_say(self):
		where, normal = level(np.linspace(-12, 12, 200), np.linspace(-6, 6, 200), -3.4, -1)
		for name, spread in (("mottle", 0.03), ("grain", 0.03)):
			out = painted(layout(wear={**QUIET, name: spread}), "paint", where, normal)[..., 0] / tone("paint")[0]
			self.assertAlmostEqual(out.std(), spread * (math.hypot(1, 0.7) if name == "mottle" else 1), delta=spread * 0.4, msg=name)
			self.assertAlmostEqual(out.mean(), 1.0, delta=0.02, msg=name)


class Placards(unittest.TestCase):
	def look(self, side, lay, box, n=80, p=0.0, finish="placard"):
		# how light each texel of a box (v, d, v, d) of the plate is
		a, b, c, e = box
		where, normal = plate(side, np.linspace(a, c, n + 2)[1:-1], np.linspace(b, e, n + 2)[1:-1], p)
		return light(painted(lay, finish, where, normal, texel=0.015))

	def test_they_read_as_the_plate_is_faced_on_both_units(self):
		box = [3.4, 3.6, 4.4, 4.6]
		lay = layout(placards=[{"outline": [[3.3, 3.5], [4.5, 3.5], [4.5, 4.7], [3.3, 4.7]], "marks": [{**L, "box": box}]}])
		for side in (1, -1):
			drawn = self.look(side, lay, box) > 0.3
			columns = np.nonzero(drawn.any(0))[0]
			self.assertGreater(drawn[15:60, columns.min() + 1 : columns.min() + 6].mean(), 0.9, side)   # the stem at the left
			self.assertEqual(drawn[12:50, columns.min() + 25 :].sum(), 0, side)
			self.assertGreater(drawn[62:67, columns.min() : columns.max()].mean(), 0.8, side)   # the foot along the bottom

	def test_each_one_shows_white_marks_on_black(self):
		for placard in FACTS["placards"]:
			lay = layout(placards=[placard], fan={**FACTS["fan"], "radius": [0.0, 1e-6]})
			if "outline" in placard:
				v, d = zip(*placard["outline"])
				box = [min(v), min(d), max(v), max(d)]
			else:
				(v, d), r = placard["centre"], placard["radius"]
				box = [v - r, d - r, v + r, d + r]
			for side in (1, -1):
				seen = self.look(side, lay, box, finish="paint")
				self.assertGreater((seen < 0.05).mean(), 0.2, placard)
				self.assertTrue(0.04 < (seen > 0.45).mean() < 0.6, (placard, (seen > 0.45).mean()))

	def test_none_shows_but_on_the_outer_plate(self):
		lay = layout()
		box = [-6.9, 3.3, 8.3, 6.1]
		self.assertGreater((self.look(1, lay, box, finish="paint") < 0.1).mean(), 0.03)
		for how in ({"p": -0.32}, {"p": 0.3}, {"finish": "metal"}):   # the plate's back, a fitting on it, and bare metal
			finish = how.get("finish", "paint")
			seen = self.look(1, lay, box, **{"finish": finish, **how})
			np.testing.assert_allclose(seen, light(tone(finish)), rtol=0.25 if finish == "metal" else 1e-9, err_msg=str(how))

	def test_the_arrows_point_down(self):
		arrows = [m["arrow"] for placard in FACTS["placards"] for m in placard["marks"] if "arrow" in m]
		self.assertEqual(len(arrows), 2)
		for a, b, c, e in arrows:
			wide = (self.look(1, layout(), [a, b, c, e], 100) > 0.3).mean(1)
			broadest = int(np.argmax(wide))
			self.assertGreater(broadest, 50)
			self.assertGreater(wide[broadest], 1.4 * wide[30])
			self.assertLess(wide[-3], 0.25)

	def test_the_locks_fan_is_white_with_two_black_bars(self):
		fan = FACTS["fan"]
		(v, d), radius = fan["centre"], sum(fan["radius"]) / 2
		lay = layout(placards=[])
		edges = [fan["from"]] + [a for bar in fan["dark"] for a in bar] + [fan["to"]]
		middles = [((a + b) / 2, ("white", "black")[i % 2]) for i, (a, b) in enumerate(zip(edges, edges[1:]))]
		self.assertEqual(len(middles), 5)
		for angle, want in [(edges[0] - 8, "paint")] + middles + [(edges[-1] + 8, "paint")]:
			turn = math.radians(angle)
			seen = light(painted(lay, "paint", *plate(-1, [v + radius * math.cos(turn)], [d - radius * math.sin(turn)])))[0, 0]
			self.assertEqual("black" if seen < 0.1 else "white" if seen > 0.42 else "paint", want, f"{angle}: {seen}")


class Lines(unittest.TestCase):
	def letters(self, lay, n=80, z=0.0, way=1, finish="paint"):
		# the nose's lettering as someone ahead of the rack looks down on it,
		# their own up aft: rows from its top, columns to their right
		right = np.cross(-UP, -AHEAD)
		self.assertEqual(right.tolist(), [0, 1, 0])
		(x0, x1), (y0, y1) = lay["lettering"]["x"], lay["lettering"]["y"]
		where, normal = level(np.linspace(x0, x1, n + 2)[1:-1], np.linspace(y0, y1, n + 2)[1:-1], z, way)
		return light(painted(lay, finish, where, normal)) < 0.8 * light(tone(finish))

	def test_the_noses_lettering_reads_from_ahead(self):
		lay = layout()
		lay["lettering"]["text"] = ["L"]
		dark = self.letters(lay)
		columns = np.nonzero(dark.any(0))[0]
		stem = dark[12:60].mean(0)
		self.assertGreater(stem[columns.min() : columns.min() + 12].max(), 0.9)
		self.assertEqual(dark[12:50, columns.min() + 25 :].sum(), 0)
		self.assertGreater(dark[62:70, columns.min() + 4 : columns.max() - 2].mean(), 0.6)
		self.assertLess(columns.max(), 80)

	def test_the_lettering_is_on_the_noses_top_alone(self):
		lay = layout()
		self.assertTrue(0.1 < self.letters(lay).mean() < 0.5, self.letters(lay).mean())
		self.assertFalse(self.letters(lay, z=-3.0, way=-1).any())
		self.assertLess(self.letters(lay, finish="lug").mean(), 0.01)

	def test_the_fairings_joints_run_on_both_sides(self):
		lay = layout()
		plain_ = light(tone("paint"))
		for line in lay["joints"]:
			for (a, b), (c, e) in zip(line, line[1:]):
				middle = np.array([(a + c) / 2, (b + e) / 2])
				off = np.array([-(e - b), c - a]) / math.hypot(c - a, e - b)
				for side in (1, -1):
					seen = [light(painted(lay, "paint", *level(x, side * y, -0.5, way)))[0, 0] / plain_ for (x, y), way in ((middle, 1), (middle + off * 0.15, 1), (middle - off * 0.15, 1), (middle, -1))]
					self.assertLess(seen[0], 0.7, (line, side))
					np.testing.assert_allclose(seen[1:], 1, err_msg=f"{line} {side}")

	def test_a_joint_runs_along_each_units_top(self):
		lay = layout()
		out, up = lay["unit"]["corner"]
		seam = lay["seam"]
		for side in (1, -1):
			across = out - np.array([seam["across"] - 0.1, seam["across"], seam["across"] + 0.1]) * math.cos(CANT)
			rise = up - (out - across) * math.tan(CANT)
			seen = [light(painted(lay, "paint", *level(4.0, side * y, z)))[0, 0] / light(tone("paint")) for y, z in zip(across, rise)]
			np.testing.assert_allclose([seen[0], seen[2]], 1)
			self.assertLess(seen[1], 0.6, side)
			past = light(painted(lay, "paint", *level(seam["half"] + 0.3, side * across[1], rise[1])))[0, 0]
			self.assertAlmostEqual(past / light(tone("paint")), 1)

	def test_the_data_plates_carry_lines(self):
		where, normal = level(np.linspace(-3, 3, 200), np.linspace(11.2, 13, 200), 0.02)
		dark = light(painted(layout(), "data", where, normal)) < 0.6 * light(tone("data"))
		self.assertTrue(0.1 < dark.mean() < 0.45, dark.mean())
		self.assertEqual((light(painted(layout(), "lug", where, normal)) < 0.6 * light(tone("lug"))).sum(), 0)

	def test_how_far_a_place_lies_from_a_line_and_an_outline(self):
		np.testing.assert_allclose(paint.beside(np.array([[1.0, 1.0], [5.0, 0.0], [3.0, 1.0]]), [(0, 0), (3, 0), (3, 4)]), [1, 2, 0])
		square = [(0, 0), (4, 0), (4, 4), (0, 4)]
		np.testing.assert_allclose(paint.edged(square, np.array([2.0, 0.5, 5.0]), np.array([2.0, 2.0, 2.0])), [2, 0.5, 1])


class Wear(unittest.TestCase):
	def changed(self, wear, finish, where, normal, shade=1.0):
		lay = layout(wear={**QUIET, **wear}, joints=[[[90, 0], [91, 0]]], placards=[], fan={**FACTS["fan"], "radius": [0.0, 1e-6]})
		lay["lettering"]["x"] = [90, 91]
		before = painted({**lay, "wear": QUIET}, finish, where, normal, shade)
		return painted(lay, finish, where, normal, shade) / before

	def test_dirt_is_dull_and_bare_metal_is_not(self):
		where, normal = level(np.linspace(-12, 12, 150), np.linspace(-6, 6, 150), -3.4, -1)
		plain_ = FACTS["surfaces"]["paint"][0]
		for wear, way in (({"grime": 0.3}, 1), ({"chips": 0.55}, -1)):
			lay = layout(wear={**QUIET, **wear})
			rough = way * (laid(lay, "paint", where, normal)[1][..., 1] - plain_)
			self.assertGreater(rough.max(), 0.03, wear)
			self.assertGreater(rough.min(), -1e-9, wear)

	def test_dirt_lies_low_and_in_the_corners(self):
		x, y = np.linspace(-12, 12, 150), np.linspace(-6, 6, 150)
		top, belly = (1 - self.changed({"grime": 0.3}, "paint", *level(x, y, z, way)).mean() for z, way in ((0.0, 1), (-3.4, -1)))
		corner = 1 - self.changed({"grime": 0.3}, "paint", *level(x, y, 0.0), 0.2).mean()
		self.assertLess(abs(top), 1e-9)
		self.assertGreater(belly, 0.02)
		self.assertGreater(corner, 0.02)
		self.assertAlmostEqual(np.abs(self.changed({"grime": 0.3}, "steel", *level(x, y, -3.4, -1)) - 1).max(), 0)

	def test_the_paint_chips_along_its_edges(self):
		along = np.linspace(-11, 11, 400)
		edge, middle = ((self.changed({"chips": 0.55}, "paint", *plate(1, along, d)) > 1.05).any(-1).mean() for d in (np.linspace(0.02, 0.2, 20), np.linspace(2.0, 2.6, 20)))
		self.assertGreater(edge, 0.05)
		self.assertLess(edge, 0.6)
		self.assertLess(middle, 0.3 * edge)
		across = np.linspace(-3, 3, 200)
		tip, crown = ((self.changed({"chips": 0.55}, "paint", *level(x, across, -0.5)) > 1.05).any(-1).mean() for x in (np.linspace(34, 35, 30), np.linspace(20, 24, 60)))
		self.assertGreater(tip, 1.5 * crown)
		steel = max(np.abs(self.changed({"chips": 0.55}, "steel", *plate(1, along, d)) - 1).max() for d in np.linspace(0.02, 0.2, 20))   # where the paint did chip
		self.assertAlmostEqual(steel, 0)


if __name__ == "__main__":
	unittest.main()
