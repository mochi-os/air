# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests stern.py on the Ford's own layout, under a plain hull: a transom as
# wide at every height, and the deck's underside level over it.
#
# usage: python3 -I test_stern.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stern  # noqa: E402
from test_mast import volume, within  # noqa: E402

LAYOUT = json.loads((HERE / "facts.json").read_text())["layout"]
SPEC = LAYOUT["transom"]
AFT = -163.2   # the hull's own transom, near enough
UNDER = 17.0


def half(y, side):
	return 17.0


def points(p):
	# Every point a part gives, whatever its kind
	if p["kind"] == "solid":
		return [q for r in p["rings"] for q in r]
	if p["kind"] in ("path", "sweep", "railing"):
		return p["path"]
	if p["kind"] == "prism":
		return [[x, y, z] for x, z in p["outline"] for y in (p["bottom"], p["top"])]
	return []


class SternTest(unittest.TestCase):
	def test_every_solid_encloses_something(self):
		parts = stern.parts(SPEC, half, AFT, lambda z: -166.0, lambda x, z: UNDER)
		solids = [p for p in parts if p["kind"] == "solid"]
		self.assertGreater(len(solids), 100)
		for p in solids:
			self.assertEqual(len({len(r) for r in p["rings"]}), 1)
			self.assertGreater(volume(p), 1e-5, p["rings"][0][:2])

	def test_counter_rakes_from_the_transom_to_the_edge(self):
		# on the hull's own transom at its foot, out to the walkway's edge at
		# its top, never coming back in on the way up
		r = SPEC["rake"]
		for z in (-15.0, -5.0, 1.0, 8.0):
			line = [stern.raked(r, y, z, AFT) for y in np.linspace(0, r["top"], 30)]
			self.assertEqual(line[0], AFT)
			self.assertAlmostEqual(line[-1], stern.line(r["edge"], z))
			self.assertTrue((np.diff(line) <= 1e-9).all(), z)
		rings = stern.counter(r, half, AFT)["rings"]
		self.assertEqual([rings[0][0][1], rings[-1][0][1]], [r["foot"], r["top"]])
		self.assertEqual([rings[-1][0][2], rings[-1][r["columns"]][2]], [-17.0, 17.0])

	def test_platform_carries_its_chocks_and_bollards(self):
		# each stands on the platform, its throat fore and aft for a line out
		# over the stern, and the two shelves' knees reach the platform's edge
		p, r = SPEC["platform"], SPEC["rake"]
		(xa, za), (xb, zb) = p["aft"]
		deck = [[xa, za], [xb, zb], [stern.line(r["edge"], zb), zb], [stern.line(r["edge"], za), za]]
		chocks = stern.closed_chock(-168.9, r["top"], p["chocks"][0])
		for c in chocks:
			self.assertEqual(len(c["holes"]), 1)
			middle = np.mean(c["holes"][0], axis=0)
			self.assertAlmostEqual(middle[0], 0.0, places=6)
			self.assertTrue(within(middle, c["points"]))
		self.assertAlmostEqual(min(q[1] for q in chocks[0]["points"]), r["top"] - 0.02)
		for z in p["chocks"]:
			self.assertTrue(within([xa + (xb - xa) * (z - za) / (zb - za) + 0.12, z], deck), z)
		for z in p["bollards"]:
			self.assertTrue(within([xa + (xb - xa) * (z - za) / (zb - za) + 1.0, z], deck), z)

	def test_fenders_hang_clear_in_front_of_their_frames(self):
		f = SPEC["frames"]
		for g in f["groups"]:
			x, y, z0, z1 = g["fender"]
			self.assertLess(x + f["fender"]["radius"], f["x"] - 0.05)   # clear of the channels
			self.assertLess(g["boom"]["z"][0], z0)      # its boom as long as it is
			self.assertGreater(g["boom"]["z"][1], z1)
			self.assertGreater(g["boom"]["y"], y + f["fender"]["radius"])
			self.assertTrue(all(z0 < z < z1 for z in g["boom"]["hooks"]))

	def test_gun_deck_holds_its_mount(self):
		# the after Phalanx on the plinth, clear inside the bulwark round it
		mount = next(m for m in LAYOUT["weapons"]["mounts"] if m["name"] == "cannon_aft")
		g = SPEC["gun_deck"]
		top = max(q[1] for q in g["plinth"][0])
		plinth = [[[a, b, stern.quarter(g["plane"], a, b) if c is None else c] for a, b, c in r] for r in g["plinth"]]
		x, y, z = mount["foot"]
		self.assertAlmostEqual(y - mount["pedestal"], top, delta=0.06)   # its ring stands on it, sunk a little in
		outline = [[q[0], q[2]] for q in (plinth[0][4], plinth[0][3], plinth[-1][3], plinth[-1][4])]
		self.assertTrue(within((x, z), outline))
		for side in g["body"]:
			self.assertAlmostEqual(max(q[1] for q in side), g["floor"])

	def test_gun_deck_on_the_quarter(self):
		# its outer side on the hull's quarter's own plane: the plane through
		# the quarter's section at the transom, and every corner given on it
		g, section = SPEC["gun_deck"], LAYOUT["hull"]["quarters"]["starboard"][0]
		for y, z in section["points"]:
			self.assertAlmostEqual(stern.quarter(g["plane"], section["x"], y), z, delta=0.01, msg=y)
		solids = [p for p in stern.gun_deck(g) if p["kind"] == "solid"]
		for p in solids[:3]:   # the body, the plinth and the bulwark, none standing past it
			past = [q[2] - stern.quarter(g["plane"], q[0], q[1]) for r in p["rings"] for q in r]
			self.assertAlmostEqual(max(past), 0.0, places=6)

	def test_chute_is_slotted(self):
		# down the middle of each chute its plate, then four slots with bars
		# between them, ending in one more bar and the apron past it; two webs
		# beneath, none under a slot's middle
		for c in SPEC["chutes"]:
			head, foot = np.array(c["head"]), np.array(c["foot"])
			length = np.linalg.norm(foot - head)
			way = (foot - head) / length
			across = np.cross(way, [0, 1, 0])
			spans, webs = [], 0
			for p in stern.chute(c):
				q = np.array([r for ring in p["rings"] for r in ring]) - head
				along, wide = q @ way, q @ across
				if wide.min() < -0.01 and wide.max() > 0.01:
					spans.append((along.min(), along.max()))
				elif along.max() - along.min() > length - 0.05 and abs(q[:, 1]).max() > c["web"] - 0.05:
					webs += 1
			self.assertEqual(webs, 2)
			steps = np.linspace(0, length, 2000)
			gap = np.array([not any(a <= s <= b for a, b in spans) for s in steps])
			self.assertEqual(int((np.diff(gap.astype(int)) == 1).sum()), c["slots"], c["side"])
			self.assertFalse(gap[0] or gap[-1])

	def test_knees_reach_the_overhang(self):
		# each bracket from the face out to near the deck's edge, its head on
		# the underside all along, a sloping one's too
		slope = lambda x, z: UNDER + 0.1 * (x + 164.35)
		parts = stern.knees(SPEC["knees"], SPEC["face"], lambda z: -166.0, slope)
		self.assertEqual(len(parts), 2 * len(SPEC["knees"]["at"]))
		for plate, (z, foot) in zip(parts[::2], SPEC["knees"]["at"]):
			ring = np.array(plate["rings"][0])
			self.assertAlmostEqual(ring[:, 0].min(), -166.0 + SPEC["knees"]["short"])
			self.assertAlmostEqual(ring[:, 1].min(), foot)
			for x, y, _ in ring[3:-1]:
				self.assertAlmostEqual(y, slope(x, z) + 0.01)

	def test_bay_fittings_stand_in_the_bay(self):
		# all that stands in the bay between its floor and its ceiling, aft of
		# its back wall
		room = SPEC["opening"]["room"]
		top = max(y for z, y in room)
		for p in stern.bay(SPEC["bay"], SPEC["floor"]):
			for q in points(p):
				self.assertGreater(q[1], SPEC["floor"] - 0.02)
				self.assertLess(q[1], top + 0.02)
				self.assertLess(q[0], SPEC["opening"]["back"] + 0.05)


if __name__ == "__main__":
	unittest.main()
