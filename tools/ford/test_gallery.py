# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests gallery.py on the Ford's own layout, her deck's edge read from her
# outline.
#
# usage: python3 -I test_gallery.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gallery  # noqa: E402
from test_mast import volume, within  # noqa: E402

LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
SPEC, DECK = LAYOUT["gallery"], LAYOUT["deck"]


def edge(side, x0, x1):
	# The deck's outermost edge on a side between two stations, running forward
	s, ring = gallery.sign(side), DECK["outline"]

	def out(x):
		zs = [a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]) for a, b in zip(ring, ring[1:] + ring[:1]) if min(a[0], b[0]) <= x <= max(a[0], b[0]) and a[0] != b[0]]
		return max(zs, key=lambda z: z * s)
	xs = [x0] + sorted(p[0] for p in ring if x0 < p[0] < x1 and abs(out(p[0]) - p[1]) < 1e-6) + [x1]
	return [[x, out(x)] for x in xs]


def points_of(p):
	# A part's corners in the ship's frame, or a run's points
	if p["kind"] == "prism":
		return [[q[0], y, q[1]] for q in p["outline"] for y in (p["bottom"], p["top"])]
	if p["kind"] == "solid":
		return [q for r in p["rings"] for q in r]
	if p["kind"] == "pierced":
		return [[p["origin"][0] + p["across"][0] * u, y, p["origin"][1] + p["across"][1] * u] for u, y in p["points"]]
	return p.get("path", [])


class GalleryTest(unittest.TestCase):
	def test_every_solid_encloses_something(self):
		solids = [p for p in gallery.parts(SPEC, DECK["height"], edge) if p["kind"] == "solid"]
		for e in SPEC["elevators"]:
			solids += [p for p in gallery.elevator(e, SPEC, DECK["height"], edge)[0] if p["kind"] == "solid"]
		self.assertGreater(len(solids), 300)
		for p in solids:
			self.assertEqual(len({len(r) for r in p["rings"]}), 1)
			self.assertGreater(volume(p), 1e-6, p["rings"][0][:2])

	def test_moved_keeps_its_distance_round_a_corner(self):
		line = [[0, 0], [10, 0], [15, 5]]
		for side, s in (("starboard", 1), ("port", -1)):
			out = gallery.moved(line, side, 1.0)
			for (a, b), (c, d) in zip(zip(line, line[1:]), zip(out, out[1:])):
				way = gallery.outboard(gallery.direction(a, b), side)
				for p in (c, d):
					self.assertAlmostEqual((p[0] - a[0]) * way[0] + (p[1] - a[1]) * way[1], 1.0)
			self.assertEqual(np.sign(out[0][1]), s)

	def test_runs_lie_outboard_of_the_edge(self):
		# each catwalk's outer edge further out than the deck's all along
		for r in SPEC["runs"]:
			if r.get("inner"):
				continue
			s, outer = gallery.sign(r["side"]), r["outer"]
			for x in np.linspace(outer[0][0] + 0.05, outer[-1][0] - 0.05, 20):
				z = np.interp(x, [p[0] for p in outer], [p[1] for p in outer])
				self.assertGreater(s * z, s * edge(r["side"], x, x + 0.01)[0][1] + 0.3, (r["name"], x))

	def test_rafts_lie_on_their_shelves(self):
		# every canister on a shelf falling outboard under it, touching it and not
		# in it, no two in one place
		spec = SPEC["rafts"]
		r = spec["radius"]
		for group in spec["groups"]:
			parts = gallery.rafts(group, spec)
			cans = [p for p in parts if p.get("paint") == "raft" and p["kind"] == "turned"]
			self.assertEqual(len(cans), group["count"] * len(spec["tiers"]))
			shelves = [p for p in parts if p["kind"] == "solid" and p.get("paint") == "grey" and len(p["rings"][0]) == 6]
			self.assertEqual(len(shelves), len(cans))
			for can in cans:
				# the shelf's top face, from its inboard edge to its outer one: how far
				# off the canister's middle it lies
				x, y, z = can["centre"]
				gaps = []
				for shelf in shelves:
					inner, outer = [np.mean([ring[k] for ring in shelf["rings"]], axis=0) for k in (0, 1)]
					along = (outer - inner) / np.linalg.norm(outer - inner)
					w = np.array([x, y, z]) - inner
					gaps.append(float(np.linalg.norm(w - along * (w @ along))) if w[1] > 0 else 9.0)
				self.assertAlmostEqual(min(gaps), r + 0.004, places=2)
			if group["count"] > 1:
				pitch = math.dist(group["from"], group["to"]) / (group["count"] - 1)
				self.assertGreater(pitch, spec["length"] - 0.05, group)

	def test_knee_is_holed_where_there_is_room(self):
		wide = gallery.knee([0, 0], [0, 1], 1.6, 17.0, 0.35, 0.95)
		slim = gallery.knee([0, 0], [0, 1], 0.6, 17.0, 0.35, 0.95)
		self.assertEqual((len(wide["holes"]), len(slim["holes"])), (1, 0))
		for q in wide["holes"][0]:
			self.assertTrue(within(q, wide["points"]))

	def test_nets_hinge_where_told(self):
		# a net whose hinge falls along its line follows it, its frame closed
		# round it and its outer edge as far over it as its rise
		n = SPEC["net"]
		line = [[0, 10], [10, 10]]
		rods, nets = gallery.frames(line, "starboard", n, gallery.hinged(line, [17.0, 16.0]), 0.4)
		self.assertGreater(len(nets), 2)
		for net in nets:
			for inner, outer in ((0, 1), (3, 2)):
				a, b = net["corners"][inner], net["corners"][outer]
				self.assertAlmostEqual(a[1], 17.0 - a[0] / 10 + 0.4 * 0.06 / n["width"], places=6)
				self.assertAlmostEqual(b[1], 17.0 - b[0] / 10 + 0.4, places=6)
				self.assertAlmostEqual(b[2] - a[2], n["width"] - 0.06, places=6)

	def test_corner_nets_meet_the_next(self):
		# round each corner the rod's points as many as the edge's, its nets
		# sharing their arms
		for c in SPEC["corners"]:
			rods, nets = gallery.corner(c, SPEC["net"])
			self.assertEqual(len(c["inner"]), len(c["outer"]))
			self.assertEqual(len(nets), len(c["outer"]) - 1)
			for a, b in zip(nets, nets[1:]):
				self.assertEqual(a["corners"][3], b["corners"][0])
				self.assertEqual(a["corners"][2], b["corners"][1])
			for k in c["arms"]:
				self.assertLess(k, len(c["outer"]))

	def test_elevator_edge_stays_on_it(self):
		# the flaps, frames and ramp each elevator carries within its own ends
		for e in SPEC["elevators"]:
			parts, nets = gallery.elevator(e, SPEC, DECK["height"], edge)
			x0, x1 = e["x"]
			for p in parts:
				for q in ([q for r in p["rings"] for q in r] if p["kind"] == "solid" else p.get("path", [])):
					self.assertTrue(x0 - 0.1 <= q[0] <= x1 + 0.1, (e["number"], q))
			self.assertTrue(nets)

	def test_bastion_hangs_from_its_floor(self):
		# its brackets and beams meet the floor's underside, the plate round its
		# edge runs along the edge, and nothing but its rail and ladder rises
		# above the lip
		for b in SPEC["bastions"]:
			parts, floor = gallery.bastion(b, SPEC), b["floor"]
			for f in b["faces"]:
				for point, low in f:
					self.assertLess(min(math.dist(point, q) for q in b["plan"]), 1e-6, b["name"])
					self.assertLess(low, floor - gallery.PLATE)
			for k in b["brackets"]:
				self.assertTrue(floor - gallery.PLATE - 1e-6 <= max(q[1] for q in k["outline"]) < floor, b["name"])
			for p in parts:
				if p["kind"] == "solid":
					self.assertLessEqual(max(q[1] for r in p["rings"] for q in r), floor + 0.031, b["name"])

	def test_cheek_is_notched_for_the_gun(self):
		# each notch cut where its share of the way round the bend says, a
		# flange on each level of its top end to end, its foot rising outboard
		for c in SPEC["cheeks"]:
			parts = gallery.cheek(c)
			line = [c["from"], c["bend"], c["to"]]
			first, length = math.dist(*line[:2]), math.dist(*line[:2]) + math.dist(*line[1:])
			way = lambda q: math.dist([q[0], q[2]], c["from"]) if math.dist([q[0], q[2]], c["from"]) <= first else first + math.dist([q[0], q[2]], c["bend"])
			points = [q for p in parts if p["kind"] == "pierced" for q in points_of(p)]
			self.assertAlmostEqual(max(q[1] for q in points), c["top"])
			low = sorted(way(q) / length for q in points if abs(q[1] - (c["top"] - c["notch"]["depth"])) < 1e-6)
			np.testing.assert_allclose(low, [u for cut in c["notch"]["share"] for u in cut], atol=1e-6, err_msg=c["name"])
			foot = sorted((way(q), q[1]) for q in points if q[1] < 17.7)
			np.testing.assert_allclose([foot[0][1], foot[-1][1]], c["foot"])
			flanges = [p for p in parts if p["kind"] == "solid" and max(q[1] for q in points_of(p)) > c["top"] - 0.5]
			self.assertEqual(len(flanges), 2 * len(c["notch"]["share"]) + 2)
			spans = sorted((min(map(way, points_of(f))), max(map(way, points_of(f)))) for f in flanges)
			for (_, end), (start, _) in zip(spans, spans[1:]):
				self.assertLess(start, end + 0.05)
			self.assertGreater(spans[-1][1], length - 0.05)

	def test_nose_rounds_the_edge(self):
		# its top at the deck, its foot its height below, its middle the
		# furthest out, round a corner too
		lines = {"straight": [[0, -10], [10, -10]], "corner": [[0, -10], [10, -10], [14, -7]]}
		for line in lines.values():
			(bar,) = gallery.nose({"side": "port", "line": line, "height": 0.34, "out": 0.14}, 19.2, edge)
			first = bar["rings"][0]
			self.assertAlmostEqual(max(q[1] for q in first), 19.2, delta=0.005)
			self.assertAlmostEqual(min(q[1] for q in first), 19.2 - 0.34, delta=0.005)
			far = min(first, key=lambda q: q[2])
			self.assertAlmostEqual(far[2], -10.14)
			self.assertAlmostEqual(far[1], 19.2 - 0.17, delta=0.005)
			self.assertGreater(volume(bar), 0)

	def test_strung_net_has_single_arms(self):
		n = {**SPEC["net"], "pitch": 1.8, "width": 1.6}
		parts, nets = gallery.strung([[0, 10], [18, 10]], "starboard", n, lambda p: 17.0, 0.5)
		self.assertEqual(len(nets), 10)
		rods = [p["path"] for p in parts if p["kind"] == "path" and len(p["path"]) > 2]
		self.assertEqual([len(r) for r in rods], [11, 11])
		self.assertEqual(len(parts) - len(rods), 11)
		self.assertAlmostEqual(max(q[2] for r in rods for q in r), 11.6)
		self.assertAlmostEqual(max(q[1] for r in rods for q in r), 17.5)

	def test_bulwark_posts_stand_where_told(self):
		w = {**SPEC["bulwark"], "sill": SPEC["sill"], "top": 18.5, "at": [[2.0, 10.3], [9.0, 9.8]]}
		plate, lip, *posts = gallery.bulwark([[0, 10], [10, 10]], "starboard", 17.0, w)
		self.assertAlmostEqual(max(q[1] for q in points_of(plate)), 18.5)
		self.assertEqual(len(posts), 2)
		for post, x in zip(posts, (2.0, 9.0)):
			xs = [q[0] for q in points_of(post)]
			self.assertAlmostEqual((min(xs) + max(xs)) / 2, x)

	def test_lamps_hang_outside_the_sill(self):
		# the post's web `out` from the line, its holes evenly up it inside its
		# edges, its foot reaching in under the line, its head over the rail
		s = SPEC["lamps"]
		web, *rest = gallery.lamp([10.0, 38.0], [1.0, 0.0], [0.0, 1.0], 17.0, s)
		middles = [np.mean([q[1] for q in h]) for h in web["holes"]]
		self.assertEqual(len(middles), 4)
		np.testing.assert_allclose(np.diff(middles), s["pitch"])
		self.assertTrue(all(17.0 - s["foot"] < q[1] < 17.0 + s["top"] and abs(q[0]) < s["width"] / 2 for h in web["holes"] for q in h))
		points = np.array([q for p in rest for q in points_of(p)])
		self.assertLess(points[:, 2].min(), 38.0)
		self.assertAlmostEqual(points[points[:, 1] < 17.0 + s["top"]][:, 2].max(), 38.0 + s["out"], delta=0.02)
		self.assertGreater(points[:, 1].max(), 17.0 + SPEC["railing"]["height"])
		self.assertEqual(gallery.lamp([10.0, 38.0], [1.0, 0.0], [0.0, 1.0], 17.0, s, 0)[0]["holes"], [])

	def test_chutes_lean_over_their_catwalk(self):
		# each row's boxes evenly along it, each one's lowest corner the
		# furthest outboard, and the posts under them from their floor up
		for c in SPEC["chutes"]:
			parts = gallery.chutes(c)
			boxes = [np.array(points_of(p)) for p in parts if p["paint"] == "white"]
			self.assertEqual(len(boxes), c["count"])
			d = np.array(gallery.direction(c["from"], c["to"]))
			along = [b[:, [0, 2]] @ d for b in boxes]
			np.testing.assert_allclose([np.ptp(s) for s in along], c["width"])
			self.assertAlmostEqual(max(s.max() for s in along) - min(s.min() for s in along), math.dist(c["from"], c["to"]))
			self.assertGreater(min(b.min() - a.max() for a, b in zip(along, along[1:])), 0.05)
			outer = boxes[0][(boxes[0][:, [0, 2]] @ np.array(gallery.outboard(d, c["side"]))).argmax()]
			self.assertAlmostEqual(outer[1], c["section"][0][1])
			posts = [np.array(points_of(p)) for p in parts if p["paint"] == gallery.GREY]
			self.assertEqual(len(posts), c["count"])
			for p in posts:
				self.assertLess(p[:, 1].min(), c["foot"])
				self.assertGreater(p[:, 1].max(), c["section"][1][1])

	def test_pintles_stand_on_a_floor(self):
		# each on a gallery floor or a sponson's deck, its barrel outboard
		decks = [(s["outline"], s["top"]) for s in LAYOUT["sponsons"]] + [(p["outline"], p["top"]) for p in gallery.parts(SPEC, DECK["height"], edge) if p["kind"] == "prism"]
		for p in SPEC["pintles"]:
			x, y, z = p["at"]
			under = [top for ring, top in decks if within([x, z], ring)]
			self.assertTrue(any(abs(top - y) < 0.06 for top in under), (p["at"], under))
			self.assertGreaterEqual(p["toward"][1] * z, 0)

	def test_chains_hang_between_their_posts(self):
		line = [[0.0, 0.0], [4.0, 0.0], [4.0, 3.0]]
		parts = gallery.chained(line, 10.0, 1.1, 1.0, chains=3, sag=0.16)
		posts, chains = [p for p in parts if p["kind"] != "sweep"], [p for p in parts if p["kind"] == "sweep"]
		self.assertEqual(len(posts), 8)
		self.assertEqual(len(chains), 7 * 3)
		for c in chains:
			(x0, y0, z0), (x1, y1, z1) = c["path"][0], c["path"][-1]
			self.assertAlmostEqual(y0, y1)
			self.assertAlmostEqual(y0 - min(q[1] for q in c["path"]), 0.16)
			self.assertAlmostEqual(math.dist((x0, z0), (x1, z1)), 1.0)
			self.assertGreater(min(q[1] for q in c["path"]), 10.0)
			self.assertLess(y0, 11.1)

	def test_chassis_lies_under_its_elevator(self):
		# nothing of it over the platform's underside; its edge plate and its
		# arms down to their depths; along the ship only the arms' feet past
		# the platform's own ends, clear of the well's, their ropes past the
		# platform; and each arm's nuts in two rows
		for e in LAYOUT["elevators"]:
			parts = gallery.chassis(e, DECK["height"])
			c, arm, top = e["chassis"], e["chassis"]["arm"], DECK["height"] - e["thickness"]
			ring = np.array(e["outline"])
			points = np.array([q for p in parts for q in points_of(p)])
			ropes = [p for p in parts if p["kind"] == "cylinder" and p.get("paint") == "dark"]
			self.assertLessEqual(max(q[1] for p in parts if p not in ropes for q in points_of(p)), top + 1e-6)
			self.assertGreater(points[:, 0].min(), ring[:, 0].min() - arm["past"] - 0.12)
			self.assertLess(points[:, 0].max(), ring[:, 0].max() + arm["past"] + 0.12)
			lows = {round(min(q[1] for q in points_of(p)), 6) for p in parts if points_of(p)}
			for depth in (c["edge"], arm["foot"], *(g["foot"] for g in c["girders"] if "arm" not in g)):
				self.assertIn(round(DECK["height"] - depth, 6), lows)
			nuts = [p for p in parts if p["kind"] == "turned"]
			self.assertEqual(len(nuts), 2 * 2 * arm["nuts"] * sum(1 for g in c["girders"] if "arm" in g))
			well = e["well"]["ends"]
			z0, z1 = abs(ring[0][1]), abs(ring[2][1])
			ends = lambda z: [well[k][0] + (well[k][1] - well[k][0]) * (abs(z) - z0) / (z1 - z0) for k in ("aft", "forward")]
			for x, y, z in points[points[:, 1] < DECK["height"] - c["girders"][0]["foot"] - 0.05]:
				aft, forward = ends(z)
				self.assertTrue(aft + 0.01 < x < forward - 0.01, (e["number"], x, y, z, aft, forward))
			self.assertEqual(len(ropes), len(nuts))


if __name__ == "__main__":
	unittest.main()
