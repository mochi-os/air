#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Tests of mast.py on the Ford's own mast: python3 test_mast.py"""
import copy, json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mast  # noqa: E402

ISLAND = json.loads((HERE / "facts.json").read_text())["layout"]["island"]
MAST = ISLAND["mast"]


def faces(p):
	# A lofted solid's faces as lists of points
	rings = [np.array(r) for r in p["rings"]]
	n, count = len(rings[0]), len(rings)
	out = [[rings[i][k], rings[i][(k + 1) % n], rings[(i + 1) % count][(k + 1) % n], rings[(i + 1) % count][k]] for i in range(count if p["closed"] else count - 1) for k in range(n)]
	return out if p["closed"] else out + [list(rings[0])[::-1], list(rings[-1])]


def volume(p):
	total, o = 0.0, np.array(p["rings"][0][0])
	for f in faces(p):
		for b, c in zip(f[1:], f[2:]):
			total += float(np.dot(f[0] - o, np.cross(b - o, c - o))) / 6
	return abs(total)


def within(q, outline, slack=0.0):
	# A plan point inside an outline, or no further than `slack` from its edge
	x, z = q
	inside = False
	for (ax, az), (bx, bz) in zip(outline, outline[1:] + outline[:1]):
		if (az > z) != (bz > z) and x < ax + (z - az) / (bz - az) * (bx - ax):
			inside = not inside
		d = np.array([bx - ax, bz - az])
		t = min(1, max(0, float(np.dot([x - ax, z - az], d) / d.dot(d))))
		if math.dist((x, z), (ax + d[0] * t, az + d[1] * t)) <= slack:
			return True
	return inside


class MastTest(unittest.TestCase):
	def test_every_solid_encloses_something(self):
		solids = [p for p in mast.parts(MAST) if p["kind"] == "solid"]
		self.assertGreater(len(solids), 100)
		for p in solids:
			self.assertEqual(len({len(r) for r in p["rings"]}), 1)
			self.assertGreater(volume(p), 1e-5, p["rings"][0][:2])

	def test_house_is_open_beneath(self):
		# nothing but its rim's lower edge, the girders and the yard cross the
		# opening's level under the house
		shell, band = mast.house(MAST)[:2]
		foot = MAST["house"]["foot"]
		self.assertTrue(band["closed"])
		self.assertGreater(min(q[1] for q in shell["rings"][-1]), foot + 0.3)
		# its walls flat (twisted, one folded in to port and out to starboard) and
		# about 8 cm thick all the way up it: drawn upright inside walls that lean in, the recess came
		# out through them
		top, outer, _, ceiling = (np.array(r) for r in shell["rings"])
		for k in range(8):
			a, b, c, d = outer[k], outer[(k + 1) % 8], top[k], top[(k + 1) % 8]
			normal = np.cross(b - a, c - a)
			normal /= np.linalg.norm(normal) * np.sign(normal @ (outer.mean(0) - a))   # inward
			self.assertAlmostEqual(normal @ (d - a), 0, delta=0.005, msg=k)
			for q in (ceiling[k], ceiling[(k + 1) % 8]):
				self.assertTrue(0.07 < normal @ (q - a) < 0.085, (k, normal @ (q - a)))

	def test_house_leans_in_and_is_the_same_either_side(self):
		foot, top = (np.array(mast.corners(MAST["house"], end, [0, 0])) for end in ("foot", "top"))
		self.assertTrue((np.hypot(*top.T) < np.hypot(*foot.T)).all())
		for c in (foot, top):
			self.assertTrue(np.allclose(c[::-1] * [1, -1], c))

	def test_struts_run_from_yard_to_trunk(self):
		for y in MAST["yards"]:
			for (z0, y0), (z1, y1) in y["strut"]:
				depth = np.interp(z0, [q[0] for q in y["foot"]], [q[1] for q in y["foot"]])
				self.assertGreater(y0, depth - 0.01)   # its head inside the girder
				_, (port, starboard) = mast.trunk_at(MAST, y1)
				self.assertTrue(port < z1 < starboard)

	def test_yards_carry_what_stands_on_them(self):
		# each antenna, radar, horn and pole on a deck's or the gaff's top, or the house's or the island's roof
		decks = [(y["top"], o) for y in MAST["yards"] for o in y["deck"]] + [(p["top"], p["outline"]) for p in MAST["platforms"]]
		decks += [(b[0][0][1], [[q[0], q[2]] for q in (b[0][0], b[0][1], b[1][1], b[1][0])]) for b in MAST["solids"]]
		g = MAST["gaff"]
		decks.append((g["top"], [[g["x"][0], g["z"][0]], [g["x"][1], g["z"][0]], [g["x"][1], g["z"][1]], [g["x"][0], g["z"][1]]]))
		decks.append((MAST["house"]["top"], mast.corners(MAST["house"], "top", MAST["axis"])))
		decks += [(p["top"], p["outline"]) for p in ISLAND["prisms"] if not isinstance(p["top"], list) and not p["name"].startswith(("mast", "gaff"))]
		for kind in ("clusters", "radars", "poles", "mushrooms", "arrays"):
			for x, y, z, *_ in MAST[kind]:
				self.assertTrue(any(abs(top - y) < 0.05 and within((x, z), o, 0.45) for top, o in decks), (kind, x, y, z))

	def test_railings_stand_on_their_decks(self):
		for y in MAST["yards"]:
			outlines = y["deck"] + [p["outline"] for p in MAST["platforms"] if abs(p["top"] - y["top"]) < 0.01]
			for path in y["rail"]:
				for x, z in path:
					self.assertTrue(any(within((x, z), o, 0.12) for o in outlines), (y["name"], x, z))

	def test_ribs_as_many_as_asked(self):
		m = copy.deepcopy(MAST)
		many = len(mast.ring(m, m["rings"][0]))
		m["rings"][0]["ribs"] -= 10
		self.assertEqual(many - len(mast.ring(m, m["rings"][0])), 10)

	def test_flood_aims_where_told(self):
		for hooded in (False, True):
			out = mast.flood([0, 10, 0], [1, 0, 0], hooded)
			lens = [p for p in out if p.get("paint") in ("lights", "blue")]
			self.assertEqual(len(lens), 1)
			self.assertTrue(np.allclose(lens[0]["axis"], [1, 0, 0]))
			visor = [p for p in out if p["kind"] == "solid"]
			self.assertEqual(len(visor), int(hooded))
			if hooded:   # over its glass, reaching out furthest at its top
				ring = max((r for r in visor[0]["rings"]), key=lambda r: r[2][1])
				self.assertGreater(ring[2][1], 10.1)
				self.assertEqual(ring[2][0], max(r[2][0] for r in visor[0]["rings"]))

	def test_flood_reaches_what_carries_it(self):
		# told where, an arm runs there from the light; not told, none does
		wall = [-0.6, 9.8, 0.1]
		near = lambda out: min((np.abs(np.subtract(q, wall)).max() for p in out for q in [p.get("base", [99] * 3), p.get("end", [99] * 3)]), default=99)
		self.assertGreater(near(mast.flood([0, 10, 0], [1, 0, 0])), 0.2)
		self.assertLess(near(mast.flood([0, 10, 0], [1, 0, 0], to=wall)), 0.1)


if __name__ == "__main__":
	unittest.main()
