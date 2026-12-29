# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The facts' own rules (every guess in the ledger, no key twice, every source in the manifest, every cited size measured or
# exempt) and the shapes convert.py writes out.
#
# usage: python3 -I test_check.py
import json, math, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
import convert  # noqa: E402
from test_verify import guess_counts  # noqa: E402

LAYOUT = check.missiles.FACTS["layout"]["agm84d"]
ZERO = 9.63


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
		self.assertEqual({**guess_counts(check.FACTS), **guessed(check.FACTS)}, {k: n for k, (n, _) in check.GUESSES.items()})

	def test_no_key_repeats(self):
		def once(pairs):
			keys = [k for k, _ in pairs]
			self.assertEqual(len(keys), len(set(keys)), [k for k in keys if keys.count(k) > 1])
			return dict(pairs)
		for name in ("facts.json", "references.json"):
			json.loads((HERE / name).read_text(), object_pairs_hook=once)

	def test_every_source_and_photo_named_is_in_the_manifest(self):
		held = {r["id"] for r in json.loads((HERE / "references.json").read_text())["references"]}

		def texts(node):
			if isinstance(node, dict):
				return [t for v in node.values() for t in texts(v)]
			if isinstance(node, list):
				return [t for v in node for t in texts(v)]
			return [node] if isinstance(node, str) else []

		def sources(node):
			if isinstance(node, dict):
				return ({node["source"]} if "source" in node else set()).union(*(sources(v) for v in node.values()))
			return set()
		photos = {word.strip(",.:;()") for t in texts(check.FACTS) for word in t.split() if word.startswith("dvids")}
		self.assertGreaterEqual(len(photos), 4)
		self.assertEqual((photos | sources(check.FACTS)) - held, set())

	def test_no_serial_number_is_a_real_rounds(self):
		# what each round's own label is lettered with after SERNO, or alone as five or six figures starting with a nought
		words = [w for s in check.value(check.FACTS["layout"]["agm84d"]["markings"])["stencils"] for t in s.get("text", []) for w in t.split()]
		self.assertEqual({w for w in words if w.isdigit() and w.startswith("0")}, {"041877", "018845"})

	def test_a_new_cited_size_goes_unaccounted(self):
		rows = [{"fact": k} for k in ("length", "diameter", "span")]
		self.assertEqual(check.unaccounted("agm84d", rows), [])
		self.assertEqual(check.unaccounted("agm84d", rows[1:]), ["length"])


class Shapes(unittest.TestCase):
	def test_stations_run_from_the_nose(self):
		self.assertEqual(LAYOUT["profile"][0], [0.0, 0.0])
		self.assertAlmostEqual(LAYOUT["profile"][-1][0], 151.52, 6)
		self.assertEqual([round(s, 6) for s in LAYOUT["lugs"]], [58.77, 88.77])
		self.assertAlmostEqual(LAYOUT["mount"], sum(LAYOUT["lugs"]) / 2, 6)

	def test_the_radome_swells_evenly_into_the_body(self):
		line = [(s, r) for s, r in LAYOUT["profile"] if s <= 23.3 - ZERO + 1e-6]
		self.assertGreater(len(line), 12)
		self.assertEqual([r for _, r in line], sorted(r for _, r in line))
		self.assertEqual(line[-1][1], 6.75)

	def test_the_belly_fairing_stands_on_the_skin_and_swells_to_its_middle(self):
		rings = convert.bulge({"flange": 0.06, "edge": 43, "bulge": [[118.5, 1.06, 36.5]]}, 6.75)
		(station, ring), = rings
		outer = ring[: len(ring) // 2]
		reach = [math.hypot(*p) for p in outer]
		self.assertEqual(station, 118.5)
		self.assertAlmostEqual(max(reach), 7.81, 6)
		self.assertEqual(reach.index(max(reach)), len(reach) // 2)
		self.assertAlmostEqual(reach[0], 6.81, 6)
		self.assertLess(max(math.hypot(*p) for p in ring[len(ring) // 2 :]), 6.75)   # its inside lies under the skin
		self.assertLess(outer[len(outer) // 2][1], 0)                                # on the belly

	def test_a_ridges_foot_lies_inside_the_skin(self):
		made, = convert.fitting({"name": "x", "paint": "paint", "ridge": [[50.0, 2.5, 1.7, 7.2]]}, [[0, 6.75], [150, 6.75]], 6.75)
		(_, ring), = made["loft"]
		self.assertAlmostEqual(max(y for _, y in ring), 7.2, 6)
		foot = min(math.hypot(x, y) for x, y in ring if abs(abs(x) - 2.5) < 1e-9)
		self.assertLess(foot, 6.6)

	def test_every_part_is_moved_to_the_noses_zero(self):
		def stations(spec):
			out = [row[0] for key in ("loft", "ridge", "decal", "bulge") for row in spec.get(key, [])]
			out += [row[0] for key in ("flank", "middle") for row in spec["housing"][key]] + spec["housing"]["window"] if "housing" in spec else []
			out += spec.get("stations", []) + spec.get("heads", []) + ([spec["post"]["centre"]] if "post" in spec else [])
			return out
		raw = {p["name"]: p for p in convert.value(check.FACTS["layout"]["agm84d"]["fittings"])}
		for name, part in raw.items():
			moved = convert.shifted(part, ZERO)
			self.assertGreater(len(stations(part)), 0, name)
			for was, now in zip(stations(part), stations(moved), strict=True):
				self.assertAlmostEqual(was - now, ZERO, 9, name)

	def test_the_altimeters_housing_steps_down_to_a_window_at_the_bottom_of_its_well(self):
		spec = {"name": "x", "paint": "paint", "housing": {"flank": [[50, 6.7], [52, 7.4], [56, 7.4], [57, 7.0], [59, 7.0], [60, 6.7]], "middle": [[53, 7.4], [55, 6.9], [57.5, 6.9], [57.6, 7.0]], "edge": 35, "reach": 24, "bevel": 0.1, "window": [54.5, 57.4]}}
		plate, glass = convert.fitting(spec, None, 6.75)
		self.assertEqual((plate["paint"], glass["paint"]), ("paint", "window"))
		self.assertEqual({len(ring) for _, ring in plate["loft"]}, {len(plate["loft"][0][1])})
		def across(loft, at):
			# how far off the axis it stands at each angle from the middle of the belly, at one of its stations
			ring = next(ring for s, ring in loft if abs(s - at) < 1e-9)
			return sorted((round(math.degrees(math.atan2(x, -y)), 6), round(math.hypot(x, y), 6)) for x, y in ring[: len(ring) // 2])
		def middle(loft, at):
			return [r for t, r in across(loft, at) if abs(t) < 24.1]
		def flank(loft, at):
			return [(abs(t), r) for t, r in across(loft, at) if abs(t) > 24.1]
		self.assertEqual({r for _, r in across(plate["loft"], 52)[1:-1]}, {7.4})
		self.assertEqual(set(middle(plate["loft"], 55)), {6.9})
		self.assertEqual({r for t, r in flank(plate["loft"], 55) if t < 34}, {7.4})   # the well has sides
		self.assertEqual(set(middle(plate["loft"], 57.6)), {7.0})
		fall = [middle(plate["loft"], 53 + k / 4)[0] for k in range(9)]
		self.assertEqual(fall, sorted(fall, reverse=True))
		self.assertAlmostEqual(fall[4], 7.15, 6)
		self.assertGreater(fall[3] - fall[4], 2 * (fall[0] - fall[1]))   # rounded over at its top and its foot
		for at, high in ((52, 7.4), (59, 7.0)):   # its sides lean in by the same slope all along
			(foot, low), (crest, top) = sorted(flank(plate["loft"], at), reverse=True)[0], max((t, r) for t, r in flank(plate["loft"], at) if r == high)
			self.assertAlmostEqual((top - low) / (foot - crest), 0.1, 5)
			self.assertAlmostEqual(foot, 35, 5)
		self.assertEqual([glass["loft"][0][0], glass["loft"][-1][0]], [54.5, 57.4])
		for at in (54.5, 55, 57.4):   # the glass just over the well's floor and inside its sides
			for t, r in across(glass["loft"], at):
				self.assertLess(abs(t), 24)
				self.assertAlmostEqual(r - (6.9 if at >= 55 else 7.15 + 0.25 * math.cos(math.pi * 0.75)), 0.02, 5)

	def test_the_glove_carries_the_wings_leading_edge_down_to_the_skin(self):
		(s0, r0), (s1, r1) = LAYOUT["wings"]["outline"][:2]
		glove, clamp = [part["loft"] for part in LAYOUT["wings"]["parts"]]
		top = lambda ring: max(y for _, y in ring)
		edge = [(s, top(ring)) for s, ring in glove if top(ring) < 9.5]
		self.assertGreater(len(edge), 3)
		for s, height in edge:
			self.assertAlmostEqual(height, r0 + (s - s0) * (r1 - r0) / (s1 - s0), delta=0.2)
		self.assertGreater(top(glove[-1][1]) - top(clamp[0][1]), 1.0)   # the clamp behind it stands lower
		self.assertTrue(0 < clamp[0][0] - glove[-1][0] < 0.1)

	def test_the_wing_lies_inside_what_it_is_latched_into(self):
		wing = LAYOUT["wings"]
		(s0, r0), (s1, r1) = wing["outline"][:2]
		section, tip = wing["section"], wing["outline"][1][1]
		for loft in (part["loft"] for part in wing["parts"]):
			for station, ring in loft:
				side = [(x, y) for x, y in ring if x > 0]
				(top, high), (crease, low) = side[1], side[2]
				for k in range(9):
					y = low + (high - low) * k / 8
					behind = station - (s0 + (y - r0) * (s1 - s0) / (r1 - r0))
					if behind <= 0:
						continue
					out, run = (y - r0) / (tip - r0), min(behind / section["run"], 1)
					thick = lambda end: section[end] + (section["tip"][end] - section[end]) * out
					half = (thick("leading") + (thick("full") - thick("leading")) * run) / 2
					self.assertGreater(crease + (top - crease) * k / 8, half, f"{station:.2f} in aft of the nose, {y:.2f} in off the axis")

	def test_a_screws_head_lies_on_the_face_it_holds(self):
		face = ((1.0, 7.0), (2.0, 6.0))
		right, left = convert.fasteners({"name": "x", "face": "x", "heads": [50.0], "share": 0.25, "radius": 0.2, "proud": 0.05, "paint": "metal"}, lambda s: face)
		self.assertEqual({k for k in right}, {"loft", "paint"})
		lies = lambda x, y: (x + y - 8.0) / math.sqrt(2)   # how far off the face
		for station, ring in right["loft"]:
			self.assertAlmostEqual(max(lies(*p) for p in ring), 0.05, 9)
			self.assertLess(min(lies(*p) for p in ring), 0)
			middle = [sum(c) / 2 for c in zip(*ring[:2])]
			self.assertAlmostEqual(middle[0] - middle[1], (1.25 - 6.75), 9)
			self.assertAlmostEqual(math.hypot(math.dist(*ring[:2]) / 2, station - 50.0), 0.2, 9)   # round
		self.assertEqual([[[-x, y] for x, y in reversed(ring)] for _, ring in right["loft"]], [ring for _, ring in left["loft"]])

	def test_the_spines_shoulders_are_rounded_over(self):
		spec = {"name": "x", "paint": "paint", "ridge": [[50.0, 2.5, 1.7, 7.2]], "shoulder": [0.5, 0.3]}
		made, = convert.fitting(spec, [[0, 6.75], [150, 6.75]], 6.75)
		(_, ring), = made["loft"]
		side = [p for p in ring if p[0] > 0][:4]
		self.assertEqual([round(v, 6) for v in side[0] + side[-1]], [1.2, 7.2, 1.7, 6.9])
		for (x0, y0), (x1, y1), (x2, y2) in zip(side, side[1:], side[2:]):
			self.assertGreater((x1 - x0) * (y1 - y2) - (x2 - x1) * (y0 - y1), 0)   # it only ever turns down
		self.assertNotIn("shoulder", made)

	def test_a_sprayed_boxs_corners_leave_a_gap_in_each_side(self):
		made = convert.bracket({"station": [10.0, 14.0], "arc": [1.0, 3.0], "bracket": 0.2, "gap": 0.4, "fill": [0, 0, 0], "sides": ["left"]})
		covered = lambda s, a: any(m["station"][0] <= s <= m["station"][1] and m["arc"][0] <= a <= m["arc"][1] for m in made)
		for corner in ((10.05, 1.05), (13.95, 1.05), (10.05, 2.95), (13.95, 2.95), (11.0, 1.1), (10.1, 1.5)):
			self.assertTrue(covered(*corner), corner)
		for middle in ((12.0, 1.1), (12.0, 2.9), (10.1, 2.0), (13.9, 2.0), (12.0, 2.0)):
			self.assertFalse(covered(*middle), middle)

	def test_a_marking_given_down_from_the_sides_middle_lies_below_it(self):
		made, = convert.around({"station": [1, 2], "down": [10, 20], "sides": ["left"]}, 6.75)
		low, high = made["arc"]
		self.assertAlmostEqual(low, -math.radians(20) * 6.75, 9)
		self.assertAlmostEqual(high, -math.radians(10) * 6.75, 9)


if __name__ == "__main__":
	unittest.main()
