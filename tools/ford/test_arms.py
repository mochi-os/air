# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests arms.py, the weapon mounts, at the sizes the Ford's layout gives them.
#
# usage: python3 -I test_arms.py
import json, math, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import arms  # noqa: E402
from test_mast import volume  # noqa: E402

WEAPONS = json.loads((HERE / "facts.json").read_text())["layout"]["weapons"]
CELLS = {"mk29": 8, "ram": 21, "phalanx": 1, "gun": 1}


def points(parts):
	# Every point of the parts' solids, and round each turned part its rings
	out = []
	for p in parts:
		if p["kind"] == "solid":
			out += [q for r in p["rings"] for q in r]
		elif p["kind"] in ("path", "sweep"):
			out += p["path"]
		elif p["kind"] == "pierced":
			o, u, v = (np.array(w) for w in p["face"])
			n = np.cross(u, v) * p["thickness"] / 2
			out += [list(o + u * a + v * b + n * s) for a, b in p["points"] for s in (-1, 1)]
		elif p["kind"] == "lathe" or "profile" in p and "axis" in p:
			c, n = np.array(p["centre"], float), np.array(p["axis"], float)
			n /= np.linalg.norm(n)
			u = np.cross(n, [1, 0, 0] if abs(n[0]) < 0.9 else [0, 1, 0])
			u /= np.linalg.norm(u)
			w = np.cross(n, u)
			out += [list(c + n * a + (u * math.cos(t) + w * math.sin(t)) * r) for a, r in p["profile"] for t in np.linspace(0, math.tau, 24, endpoint=False)]
	return np.array(out, float)


class ArmsTest(unittest.TestCase):
	def drawn(self):
		for name, kind in arms.KINDS.items():
			yield name, WEAPONS["kinds"][name], kind(WEAPONS["kinds"][name])

	def test_every_solid_encloses_something(self):
		for name, size, d in self.drawn():
			solids = [p for group in ("fixed", "train", "elevation") for p in d[group] if p["kind"] == "solid"]
			for p in solids:
				self.assertEqual(len({len(r) for r in p["rings"]}), 1)
				self.assertGreater(volume(p), 1e-8, (name, p["rings"][0][:2]))
				self.assertTrue(isinstance(p["smooth"], bool) and isinstance(p["closed"], bool), (name, p["rings"][0][:2]))   # Blender takes nothing else

	def test_muzzles_lead_their_mount(self):
		# as many as it has cells or guns, no two alike, each at or just ahead
		# of its foremost point, and the same either side for the launchers
		for name, size, d in self.drawn():
			m = np.array(d["muzzles"])
			self.assertEqual(len(m), CELLS[name], name)
			self.assertEqual(len({tuple(np.round(q, 3)) for q in m}), len(m), name)
			front = points(d["elevation"])[:, 0].max()
			self.assertTrue((np.abs(m[:, 0] - front) < 0.08).all(), (name, m[:, 0], front))
			if len(m) > 1:
				self.assertAlmostEqual(m[:, 2].mean(), 0.0, places=6)

	def test_turns_clear_of_what_is_bolted_down(self):
		# all that trains stands over the ring it turns on: nothing of it, or
		# of what it lays at rest, lower than that ring's top further out than the ring
		for name, size, d in self.drawn():
			fixed = points(d["fixed"])
			top, wide = fixed[:, 1].max(), np.hypot(fixed[:, 0], fixed[:, 2]).max()
			moving = points(d["train"] + d["elevation"])
			reach = np.hypot(moving[:, 0], moving[:, 2])
			self.assertGreater(moving[reach > wide + 0.02][:, 1].min(initial=1), 0.05, name)
			self.assertGreater(moving[:, 1].min(), 0.05, name)
			self.assertGreater(top, 0.1, name)

	def test_elevates_through_its_travel_above_its_foot(self):
		# laid as far as it goes either way, no part of it through the deck
		for name, size, d in self.drawn():
			p, (x, y, z) = points(d["elevation"]), d["trunnion"]
			for degrees in WEAPONS["travel"][name]["elevation"]:
				a = math.radians(degrees)
				u, v = p[:, 0] - x, p[:, 1] - y
				self.assertGreater((y + v * math.cos(a) + u * math.sin(a)).min(), 0.02, (name, degrees))

	def test_launcher_turns_and_lays_over_its_base(self):
		# the Mk 49's base is a square wider than its turntable: at no elevation does the guide, nor on any bearing an arm's foot, meet it
		d = arms.ram(WEAPONS["kinds"]["ram"])
		base, train, guide = points(d["fixed"]), points(d["train"]), points(d["elevation"])
		plate = WEAPONS["kinds"]["ram"]["middle"] - 1.87
		self.assertGreater(train[np.hypot(train[:, 0], train[:, 2]) > 1.1][:, 1].min(), plate + 0.05)
		self.assertLess(base[np.hypot(base[:, 0], base[:, 2]) < 1.1][:, 1].max(), plate + 0.02)
		x, y, z = d["trunnion"]
		arm = np.abs(train[(np.abs(train[:, 0]) > 0.2) & (train[:, 1] > plate + 0.1)][:, 2]).min()
		self.assertGreater(arm, np.abs(guide[:, 2]).max() - 0.02)
		low, high = WEAPONS["travel"]["ram"]["elevation"]
		for degrees in range(int(low), int(high) + 1):
			a = math.radians(degrees)
			self.assertGreater((y + (guide[:, 1] - y) * math.cos(a) + (guide[:, 0] - x) * math.sin(a)).min(), plate + 0.05, degrees)

	def test_magazine_swings_in_its_well(self):
		# the Phalanx's drum hangs below its trunnion and dips through the ring it turns on: at no elevation does any of it meet that ring or the yoke's floor
		size = WEAPONS["kinds"]["phalanx"]
		d = arms.phalanx(size)
		p, (x, y, z) = points(d["elevation"]), d["trunnion"]
		low, high = WEAPONS["travel"]["phalanx"]["elevation"]
		dips = 0
		for degrees in range(int(low), int(high) + 1):
			a = math.radians(degrees)
			u, v = p[:, 0] - x, p[:, 1] - y
			across, up = x + u * math.cos(a) - v * math.sin(a), y + v * math.cos(a) + u * math.sin(a)
			down = (up < 0.34) & (np.abs(across) < 1.2)
			dips += down.sum()
			self.assertLess(np.hypot(across, p[:, 2])[down].max(initial=0), size["well"] - 0.02, degrees)
		self.assertGreater(dips, 0)


if __name__ == "__main__":
	unittest.main()
