# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The clean-up (unseen.py, thin.py) on shapes made here, where what shows and
# what does not is known: boxes one inside another, a box with a side off, a
# part and its twin cut into other faces, copies that share a sheet.
#
# usage: blender -b --factory-startup --python-exit-code 1 -P test_clean.py
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import mesh  # noqa: E402
import sheets  # noqa: E402,F401  this folder's own, before the shared one takes its name
import thin  # noqa: E402
import unseen  # noqa: E402

CORNERS = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float)
SIDES = {"aft": (0, 1, 3, 2), "fore": (4, 6, 7, 5), "starboard": (0, 4, 5, 1), "port": (2, 3, 7, 6), "under": (0, 2, 6, 4), "over": (1, 5, 7, 3)}
SQUARE = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]


def box(part, half, at=(0, 0, 0), without=(), name="box", copy=0, other=False):
	# A box in triangles, its faces outward: other cuts each side along its other corners
	at, half = np.array(at, float), np.broadcast_to(half, 3)
	for side, (a, b, c, d) in SIDES.items():
		if side in without:
			continue
		q = [b, c, d, a] if other else [a, b, c, d]
		uv = SQUARE[1:] + SQUARE[:1] if other else SQUARE
		part.add(CORNERS[q] * half + at, [[0, 1, 2], [0, 2, 3]], "skin", [[uv[0], uv[1], uv[2]], [uv[0], uv[2], uv[3]]], f"{name}.{side}", copy, smooth=False)


def kept(parts, rig=None, **more):
	rig = rig or {name: (None, (0, 0, 0), None) for name in parts}
	return unseen.kept(parts, rig, lambda p: np.array(p, float), more.pop("sheds", []), tell=lambda *_, **__: None, poses=more.pop("poses", (({}, False),)), **more)


class UnseenTest(unittest.TestCase):
	def test_box_inside_another(self):
		part = mesh.Part()
		box(part, 1.0)
		box(part, 0.5, name="inner")
		keep = kept({"body": part})["body"]
		self.assertTrue(keep[:12].all(), "a face of the outer box gone")
		self.assertFalse(keep[12:].any(), "a face of the inner one kept")

	def test_seen_through_an_opening(self):
		# the box is open aft: what stands inside shows its aft face, and nothing of what the opening does not see
		part = mesh.Part()
		box(part, 1.0, without=["aft"])
		box(part, 0.5, name="inner")
		keep = kept({"body": part})["body"]
		self.assertTrue(keep[:10].all())
		self.assertTrue(keep[10:12].all(), "the face behind the opening gone")
		self.assertFalse(keep[12:14].any(), "the face away from it kept")

	def test_uncovered_by_what_moves(self):
		# a lid over the opening hides it, until it slides away
		part, lid = mesh.Part(), mesh.Part()
		box(part, 1.0, without=["aft"])
		box(part, 0.5, name="inner")
		box(lid, (0.02, 1.0, 1.0), (-1.02, 0, 0), name="lid")
		rig = {"body": (None, (0, 0, 0), None), "lid": ({"motion": "slide", "axis": [0.0, 1.0, 0.0], "drive": "lid", "keys": [[0.0, 0.0], [1.0, 3.0]]}, (0, 0, 0), None)}
		shut = kept({"body": part, "lid": lid}, rig)
		self.assertFalse(shut["body"][10:].any(), "the inner box kept behind the lid")
		both = kept({"body": part, "lid": lid}, rig, poses=(({}, False), ({"lid": 1.0}, False)))
		self.assertTrue(both["body"][10:12].all(), "the face the lid uncovers gone")
		with self.assertRaises(ValueError):
			kept({"body": part, "lid": lid}, rig, poses=(({"led": 1.0}, False),))

	def test_uncovered_by_what_is_shot_off(self):
		part, cap = mesh.Part(), mesh.Part()
		box(part, 1.0, without=["aft"])
		box(cap, (0.02, 1.0, 1.0), (-1.02, 0, 0), name="cap")
		rig = {"body": (None, (0, 0, 0), None), "cap": (None, (0, 0, 0), "body")}
		inside = faces_at(cap, "fore")
		self.assertFalse(kept({"body": part, "cap": cap}, rig, sheds=["cap"])["cap"][inside].any())
		self.assertTrue(kept({"body": part, "cap": cap}, rig, sheds=["cap"], poses=(({}, False), ({}, True)))["cap"][inside].all(), "the face of the break gone")

	def test_clear_hides_nothing(self):
		part = mesh.Part()
		box(part, 1.0)
		part.finishes = ["clear"] * 12
		box(part, 0.5, name="inner")
		self.assertTrue(kept({"body": part})["body"].all())

	def test_twins_keep_alike(self):
		# the same box either side, cut into other triangles: what is kept of one is kept of the other, and nothing else
		left, right = mesh.Part(), mesh.Part()
		box(left, 1.0, (0, 5, 0))
		box(right, 1.0, (0, -5, 0), other=True)
		keep = {"wing_left": np.zeros(12, bool), "wing_right": np.zeros(12, bool)}
		keep["wing_left"][faces_at(left, "port")] = True
		unseen.mirrored({"wing_left": left, "wing_right": right}, keep)
		want = np.zeros(12, bool)
		want[faces_at(right, "starboard")] = True
		self.assertEqual(keep["wing_right"].tolist(), want.tolist())
		self.assertEqual(int(keep["wing_left"].sum()), 2)

	def test_one_part_keeps_both_its_sides_alike(self):
		part = mesh.Part()
		box(part, 1.0)
		keep = {"body": np.zeros(12, bool)}
		keep["body"][faces_at(part, "port")] = True
		unseen.mirrored({"body": part}, keep)
		self.assertTrue(keep["body"][faces_at(part, "starboard")].all())
		self.assertEqual(int(keep["body"].sum()), 4)

	def test_the_sheet_of_a_copy_that_shows_stays(self):
		# two boxes painted from one sheet, the first hidden: its faces stay, or the other would wear a sheet with nothing on it
		part = mesh.Part()
		box(part, 0.5, name="one")
		box(part, 0.5, (5, 0, 0), name="one", copy=1, other=True)
		keep = {"body": np.arange(24) >= 12}
		unseen.painted({"body": part}, keep)
		self.assertTrue(keep["body"].all())


def faces_at(part, side):
	return np.array([k for k, island in enumerate(part.islands) if island.endswith(f".{side}")])


class ThinTest(unittest.TestCase):
	def sheet(self, wave):
		# A sheet of 24 by 24 squares, flat or in waves, metres
		part, n = mesh.Part(), 25
		u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n), indexing="ij")
		places = np.stack([u, v, wave * np.sin(u * 12)], -1).reshape(-1, 3)
		faces = [[i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1] for i in range(n - 1) for j in range(n - 1)]
		part.add(places, faces, "skin", [[tuple(places[i, :2]) for i in f] for f in faces], "sheet")
		return part

	def least(self, part):
		out, _ = thin.thinned({"sheet": part}, tell=lambda *_, **__: None)["sheet"]
		return np.array(out.vertices)[np.array(out.faces)]

	def test_flat_sheet_needs_few(self):
		# of its 1,152 triangles what its rim needs, whose 96 corners stay to meet what is beside it
		got = self.least(self.sheet(0.0))
		self.assertLess(len(got), 100)
		self.assertAlmostEqual(float(np.linalg.norm(np.cross(got[:, 1] - got[:, 0], got[:, 2] - got[:, 0]), axis=1).sum() / 2), 1.0, 5)

	def test_two_that_meet_go_on_meeting(self):
		# two flat sheets either side of a crooked line: made simpler, they still share every corner along it
		n = 25
		line = 0.004 * np.sin(np.arange(n) * 2.1)
		parts = {}
		for name, side in (("near", -1), ("far", 1)):
			part = mesh.Part()
			u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n), indexing="ij")
			places = np.stack([u, side * v + line[:, None] * (1 - v), np.zeros_like(u)], -1).reshape(-1, 3)
			faces = [[i * n + j, (i + 1) * n + j, (i + 1) * n + j + 1, i * n + j + 1][::side] for i in range(n - 1) for j in range(n - 1)]
			part.add(places, faces, "skin", [[tuple(places[i, :2]) for i in f] for f in faces], "sheet")
			parts[name] = part
		made = thin.thinned(parts, tell=lambda *_, **__: None)
		along = [{tuple(v) for v in np.round(np.array(out.vertices), 5).tolist() if abs(v[1]) < 0.005} for out, _ in made.values()]
		self.assertEqual(len(along[0]), n)
		self.assertEqual(along[0], along[1])
		self.assertLess(len(made["near"][0].faces), 400)

	def test_waves_stay(self):
		got = self.least(self.sheet(0.05))
		self.assertGreater(len(got), 60)
		self.assertLess(np.abs(got[..., 2] - np.interp(got[..., 0], np.linspace(0, 1, 25), 0.05 * np.sin(np.linspace(0, 1, 25) * 12))).max(), 3 * thin.OFF)


if __name__ == "__main__":
	if not unittest.main(argv=["test_clean.py"], exit=False).result.wasSuccessful():
		raise SystemExit(1)
