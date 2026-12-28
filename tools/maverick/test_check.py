# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The facts' own rules (every guess in the ledger, no key twice, every cited size measured or exempt), the shapes
# convert.py writes out, and the launcher's paint.
#
# usage: python3 -I test_check.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
import convert  # noqa: E402
import launcher_paint as paint  # noqa: E402
from test_verify import guess_counts  # noqa: E402


def guessed(node, path=""):
	# the texts under a "guessed" key, which are guesses whatever their words
	if not isinstance(node, dict):
		return {}
	out = {f"{path}.guessed": 1} if "guessed" in node else {}
	for k, v in node.items():
		out.update(guessed(v, f"{path}.{k}" if path else k))
	return out


class Facts(unittest.TestCase):
	def test_every_guess_is_in_the_ledger(self):
		for name, facts in (("facts.json", check.FACTS), ("launcher.json", check.LAUNCHER)):
			with self.subTest(name=name):
				held = {**guessed(facts), **guess_counts(facts)}
				self.assertEqual(held, {k: n for k, (n, _) in check.GUESSES[name].items()})

	def test_no_key_repeats(self):
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		for name in ("facts.json", "launcher.json", "references.json"):
			json.loads((HERE / name).read_text(), object_pairs_hook=once)

	def test_every_source_named_is_in_the_manifest(self):
		held = {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}

		def named(node):
			if isinstance(node, dict):
				return ({node["source"]} if "source" in node else set()).union(*(named(v) for v in node.values()))
			return set()
		shared = {"milstd8591"}      # the lug's drawing, in ../racks/references.json
		self.assertEqual((named(check.FACTS) | named(check.LAUNCHER)) - held - shared, set())

	def test_a_new_cited_size_goes_unaccounted(self):
		rows = [{"fact": f"lau117.{k}"} for k in ("length", "width", "height", "spacing", "lug.width", "lug.height", "lug.eye", "lug.crossbar", "lug.blade")]
		self.assertEqual(check.unaccounted("lau117", rows), [])
		self.assertEqual(check.unaccounted("lau117", rows[1:]), ["lau117.length"])


class Shapes(unittest.TestCase):
	def test_the_shoes_section_never_crosses_itself(self):
		turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
		for top in np.arange(5.3, 7.48, 0.02):
			ring = convert.shoe(top)
			n = len(ring)
			self.assertLessEqual(max(y for _, y in ring), top + 1e-9)
			for i in range(n):
				for j in range(i + 2, n - (i == 0)):
					a, b, c, d = ring[i], ring[(i + 1) % n], ring[j], ring[(j + 1) % n]
					self.assertFalse(turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0, f"cut at {top:.2f}")

	def test_a_faired_line_keeps_its_knots_and_never_overshoots(self):
		knots = [[0, 0], [2, 3], [5, 3.5], [9, 3.5], [10, 1]]
		line = convert.faired(knots, 0.4)
		for k in knots:
			self.assertIn([float(v) for v in k], [[float(v) for v in p] for p in line])
		self.assertLessEqual(max(y for _, y in line), 3.5)
		rising = [y for x, y in line if x <= 5]
		self.assertEqual(rising, sorted(rising))
		self.assertEqual([p for p in line if 5 < p[0] < 9], [])

	def test_the_window_is_a_cap_of_a_ball(self):
		profile = convert.converted(check.FACTS)["layout"]["agm65e"]["profile"]
		cap = [p for p in profile if p[0] <= 1.79]
		ball = (3.6 ** 2 + 1.79 ** 2) / (2 * 1.79)
		for s, r in cap:
			self.assertAlmostEqual(math.hypot(ball - s, r), ball, 3)
		self.assertGreater(len(cap), 10)

	def test_a_skin_laid_on_the_body_never_cuts_below_its_flat_sides(self):
		_, ring = convert.decal([[40.0, -34, 34]], [[0, 6.0], [97.7, 6.0]])[0]
		outer = ring[: len(ring) // 2]
		inside = math.cos(math.pi / convert.FACETS)
		for (x0, y0), (x1, y1) in zip(outer, outer[1:]):
			self.assertGreater(math.hypot((x0 + x1) / 2, (y0 + y1) / 2), 6.0 * inside)


class Paint(unittest.TestCase):
	# a sheet of texels laid flat on one side of the launcher
	LAYOUT = {k: check.value(v) for k, v in check.LAUNCHER["layout"]["lau117"].items()}

	def sheet(self, side, stations, ups, finish, out=2.0):
		s, z = np.meshgrid(np.linspace(*stations, 240), np.linspace(*ups, 90))
		centre = (self.LAYOUT["gravity"][0], 0.0, self.LAYOUT["gravity"][1])
		where = np.stack([(centre[0] - s) * 0.0254, np.full(s.shape, -side * out * 0.0254), (z - centre[2]) * 0.0254], -1)
		normal = np.zeros(where.shape)
		normal[..., 1] = -side
		number = paint.finishes(self.LAYOUT).index(finish) + 1
		return s, z, paint.colour(self.LAYOUT, centre, np.full(s.shape, number), np.ones(s.shape), where, normal, 0.02)[0]

	def test_the_lettering_reads_the_same_way_round_on_both_sides(self):
		# EXTEND: from the port side read aft, from the starboard side forward, so one is the other turned end for end
		dark = {}
		for side in (-1, 1):
			_, _, colour = self.sheet(side, (100.75, 103.15), (4.1, 4.62), "housing")
			dark[side] = colour.mean(-1) < 0.07
			self.assertGreater(dark[side].mean(), 0.1)
		self.assertGreater((dark[-1] == dark[1][:, ::-1]).mean(), 0.95)
		self.assertLess((dark[-1] == dark[1]).mean(), 0.9)

	def test_the_small_print_is_on_the_port_side_alone(self):
		port, starboard = (self.sheet(side, (45.3, 47.1), (8.7, 9.9), "paint")[2].mean() for side in (-1, 1))
		self.assertGreater(port, starboard * 1.1)

	def test_sealant_lies_over_the_seams(self):
		s, _, colour = self.sheet(1, (98.5, 101.9), (9.0, 11.0), "paint")
		blue = colour[..., 2] / colour[..., 0]
		self.assertGreater(blue[np.abs(s - 100.2) < 0.2].mean(), blue[np.abs(s - 100.2) > 1.2].mean() + 0.05)


if __name__ == "__main__":
	unittest.main()
