# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests under.py on the Ford's own layout, under a plain hull: a box with a
# flat bottom rising aft, so that every place on it is known.
#
# usage: python3 -I test_under.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import under  # noqa: E402

SPEC = json.loads((HERE / "facts.json").read_text())["layout"]["hull"]["underwater"]


def bottom(x, z):
	return -11.5 + max(0.0, -110 - x) * 0.2 if abs(z) < 20 else 0.0


def half(x, y):
	return 20.0 + (y + 9.7) * 0.5


class UnderTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		# every node's parts in one mesh, and the points each node holds
		points, cls.faces, cls.paints, cls.nodes, cls.hinges = [], [], [], {}, {}
		for name, (hinge, (own, faces, paints, smooth)) in under.fittings(SPEC, bottom, half).items():
			assert len(faces) == len(paints) == len(smooth)
			cls.nodes[name], cls.hinges[name] = np.array(own), hinge
			cls.faces += [tuple(i + len(points) for i in f) for f in faces]
			cls.paints += paints
			points += own
		cls.points = np.array(points)
		cls.joints = under.joints(SPEC)
		# the separate solids, by the points their faces share
		parent = list(range(len(points)))

		def find(i):
			while parent[i] != i:
				parent[i] = parent[parent[i]]
				i = parent[i]
			return i
		for f in cls.faces:
			for a in f[1:]:
				parent[find(a)] = find(f[0])
		cls.solids = {}
		for f, p in zip(cls.faces, cls.paints):
			cls.solids.setdefault(find(f[0]), []).append((f, p))

	def places(self, faces):
		return self.points[sorted({i for f, _ in faces for i in f})]

	def blades(self):
		# the bronze solids that are not a hub, with the screw each belongs to
		out = []
		for faces in self.solids.values():
			if faces[0][1] != "bronze":
				continue
			p = self.places(faces)
			for s in SPEC["screws"]["places"]:
				for side in (1, -1):
					r = np.hypot(p[:, 1] - s["y"], p[:, 2] - side * s["z"])
					if np.abs(p[:, 0] - s["x"]).max() < 4 and r.max() > 3 and r.max() < 3.5:
						out.append((s, side, p, r))
		return out

	def test_every_solid_is_closed_and_faces_out(self):
		self.assertTrue(np.isfinite(self.points).all())
		for faces in self.solids.values():
			edges = {}
			for f, _ in faces:
				for a, b in zip(f, f[1:] + f[:1]):
					edges[(a, b)] = edges.get((a, b), 0) + 1
			self.assertTrue(all(n == 1 and edges.get((b, a)) == 1 for (a, b), n in edges.items()))
			self.assertGreater(under.volume(self.points, [f for f, _ in faces]), 0)

	def test_four_screws_of_their_diameter(self):
		blades = self.blades()
		self.assertEqual(len(blades), 4 * SPEC["screws"]["blades"])
		for _, _, _, r in blades:
			self.assertAlmostEqual(r.max(), SPEC["screws"]["diameter"] / 2, delta=0.03)

	def test_screws_turn_outward(self):
		# seen from astern each starboard blade's tip lags a turn clockwise (its
		# angle behind its root's, anticlockwise), port's the other way
		for s, side, p, r in self.blades():
			angle = np.degrees(np.arctan2(p[:, 2] - side * s["z"], p[:, 1] - s["y"]))   # clockwise from up, seen from astern
			middle = lambda chosen: math.degrees(math.atan2(np.sin(np.radians(angle[chosen])).mean(), np.cos(np.radians(angle[chosen])).mean()))
			lag = (middle(r < 1.0) - middle(r > 3.1) + 180) % 360 - 180
			self.assertTrue(12 < side * lag < 30, (s, side, lag))

	def test_everything_hangs_from_the_hull(self):
		# the shafts, arms and rudder stocks all end inside it, and nothing
		# reaches below the keel
		self.assertGreater(self.points[:, 1].min(), -11.5)
		held = 0
		for faces in self.solids.values():
			p = self.places(faces)
			if faces[0][1] == "bronze" or p[:, 0].max() - p[:, 0].min() > 60:
				continue
			if any(y > bottom(x, z) + 0.1 for x, y, z in p):
				held += 1
		arms = sum(len(b) for b in SPEC["shafts"]["brackets"]) * 2 * 2
		self.assertGreaterEqual(held, arms + 4 + 2)   # and the four bossings and two stocks

	def test_port_mirrors_starboard(self):
		one = self.points[self.points[:, 2] > 0]
		other = self.points[self.points[:, 2] < 0] * (1, 1, -1)
		order = lambda p: p[np.lexsort(np.round(p, 6).T)]
		np.testing.assert_allclose(order(one), order(other), atol=1e-9)

	def test_rudders_behind_the_inner_screws(self):
		r, inner = SPEC["rudders"], SPEC["screws"]["places"][0]
		self.assertEqual(r["z"], inner["z"])
		p = [self.places(f) for f in self.solids.values() if f[0][1] == "antifouling"]
		blade = [q for q in p if np.ptp(q[:, 1]) > 8 and np.ptp(q[:, 0]) < 8]
		self.assertEqual(len(blade), 2)
		for q in blade:
			# its height at the stock, its top along the hull's underside
			self.assertAlmostEqual(bottom(r["x"], r["z"]) - r["gap"] - q[:, 1].min(), 8.84, places=2)
			top = q[q[:, 1] > q[:, 1].min() + 6]
			gaps = [bottom(x, z) - y for x, y, z in top]
			self.assertGreater(min(gaps), 0.05)
			self.assertLess(max(gaps), r["gap"] + 0.1)
			self.assertAlmostEqual(np.ptp(q[:, 0]), 6.7, delta=0.05)
			self.assertLess(q[:, 0].max(), inner["x"] - 1.0 - SPEC["screws"]["cap"])


	def turned(self, name, value):
		# A node's points with its joint at a value: about its hinge, by the right hand about its axis
		j, hinge = self.joints[name], np.array(self.hinges[name])
		angle, axis = np.interp(value, *np.array(j["keys"], float).T), np.array(j["axis"])
		p = self.nodes[name] - hinge
		return hinge + p * math.cos(angle) + np.cross(axis, p) * math.sin(angle) + np.outer(p @ axis, axis) * (1 - math.cos(angle))

	def test_each_moving_part_has_its_joint(self):
		self.assertEqual({n for n, h in self.hinges.items() if h}, set(self.joints))
		self.assertEqual(set(self.nodes) - set(self.joints), {"hull_underwater"})
		self.assertEqual(len(self.joints), 4 + 2)
		for j in self.joints.values():
			self.assertAlmostEqual(np.linalg.norm(j["axis"]), 1, places=5)
			self.assertGreater(j.get("rate", 0) or j.get("pace", 0), 0)

	def test_each_screw_turns_in_its_own_place(self):
		# with its shaft, which runs from the hub into the hull: a part turn moves no point off its circle round the shaft's line
		# (a fifth of a turn brings each blade where the next one was)
		for s in SPEC["screws"]["places"]:
			name = f"propeller_starboard_{'inner' if s['z'] < 10 else 'outer'}_turn"
			self.assertEqual(self.hinges[name], (s["x"], s["y"], s["z"]))
			p, q = self.nodes[name], self.turned(name, 0.2)
			self.assertGreater(np.ptp(p[:, 0]), 15)
			tips = lambda c: c[np.hypot(c[:, 1] - s["y"], c[:, 2] - s["z"]) > 3.19]
			self.assertGreater(len(tips(p)), 4)
			for one in tips(p):
				self.assertLess(np.linalg.norm(tips(q) - one, axis=1).min(), 1e-3)

	def test_rudders_turn_her_to_port_clear_of_the_hull(self):
		r = SPEC["rudders"]
		for side in ("port", "starboard"):
			name = f"rudder_{side}"
			p = self.nodes[name]
			blade = np.hypot(p[:, 0] - r["x"], np.abs(p[:, 2]) - r["z"]) > 0.6
			tail = p[:, 0] < p[:, 0].min() + 0.3
			self.assertLess((self.turned(name, r["travel"]) - p)[tail][:, 2].max(), -1.5)   # to port
			for degrees in np.linspace(-r["travel"], r["travel"], 29):
				gaps = [bottom(x, z) - y for x, y, z in self.turned(name, degrees)[blade]]
				self.assertGreater(min(gaps), under.SLIT - 0.005, degrees)


if __name__ == "__main__":
	unittest.main()
