# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# far.py's check on a far model broken in each way it is there to catch, and on
# the unbroken one, which passes.
#
# usage: python3 -B test_far.py PLAIN.glb MODEL.glb POINTS.json DROGUE.glb [TEST ...]
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import far  # noqa: E402

FILES = []
WAYS = {"airframe": [(131, 20), (311, -30)], "drogue": [(41, -20), (200, 5)]}     # from ahead and above one side, from behind and below the other


def turned(places, angle, at=0):
	# About the axis along the body: by an angle, of what stands at so far along it
	c, s = np.cos(angle), np.sin(angle)
	return places @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]])


class FarTest(unittest.TestCase):
	def broken(self, side, change, *expected):
		# With change() made to the parts, each a (corners, normals, places on the sheet), the check finds what is expected and names no other side
		made = far.read(FILES[0])
		before = {k: [v.copy() for v in value] for k, value in made.items()}
		made = {k: tuple(v) for k, v in change({k: list(v) for k, v in made.items()}).items()}
		if expected:
			self.assertFalse(before.keys() == made.keys() and all(np.array_equal(a, b) for k in made for a, b in zip(before[k], made[k])), "nothing was broken")
		wrong = far.held(made, *FILES[1:], ways=WAYS[side], sides=(side,))
		self.assertEqual({what for _, what in wrong} & set(expected), set(expected), wrong)
		if not expected:
			self.assertEqual(wrong, [])

	def test_as_built(self):
		for side in WAYS:
			with self.subTest(side):
				self.broken(side, lambda parts: parts)

	def test_fin_missing(self):
		def change(parts):
			for key, value in parts.items():
				if key[0] == "airframe":
					keep = ~((value[0][..., 1].min(1) > 4) & (value[0][..., 0].max(1) < -20))
					parts[key] = [v[keep] for v in value]
			return parts
		self.broken("airframe", change, "another finish")

	def test_boom_out_of_its_frame(self):
		# as it stands on the aircraft, and not from its own hinge
		glb = far.same.Glb(FILES[1])

		def change(parts):
			for key, value in parts.items():
				if key[0] in far.RIDES:
					value[0] = value[0] + far.placed(glb, far.RIDES[key[0]])
			return parts
		self.broken("airframe", change, "another finish")

	def test_wings_unbent(self):
		# the shape at rest, its wingtips lower
		glb = far.same.Glb(FILES[1])
		joints = far.json.loads(Path(FILES[2]).read_text())["joints"]

		def change(parts):
			places, ways, flat, node, finish = far.stood(glb, joints, {})
			mine = [far.part(glb, n) == "airframe" for n in node]
			for key in [k for k in parts if k[0] == "airframe"]:
				some = np.array(mine) & (finish == key[1])
				parts[key] = [places[some], ways[some], flat[some]]
			return parts
		self.broken("airframe", change, "moved")

	def test_nose_dented(self):
		# 10 cm in, over 6 m of the skin
		def change(parts):
			for key, value in parts.items():
				if key[0] == "airframe":
					ahead = np.clip((value[0][..., :1] - 18) / 2, 0, 1)
					value[0] = value[0] * [1, 1, 1] - np.concatenate([0 * ahead, 0.1 * ahead * np.sign(value[0][..., 1:])], -1)
			return parts
		self.broken("airframe", change, "moved")

	def test_paint_astray(self):
		# a skin's places on its sheet a tenth of it along
		def change(parts):
			parts["airframe", "paint"][2] = (parts["airframe", "paint"][2] + [0.1, 0]) % 1
			return parts
		self.broken("airframe", change, "another colour")

	def test_shaded_flat(self):
		# each corner facing as the far side does
		def change(parts):
			parts["airframe", "paint"][1] = -parts["airframe", "paint"][1]
			return parts
		self.broken("airframe", change, "shaded otherwise")

	def test_inside_out(self):
		def change(parts):
			return {k: [v[:, ::-1] for v in value] for k, value in parts.items()}
		self.broken("drogue", change, "moved")

	def test_ribs_turned(self):
		# half a rib's space round
		def change(parts):
			for key, value in parts.items():
				if key == ("drogue", "drogue"):
					value[0], value[1] = turned(value[0], 0.09), turned(value[1], 0.09)
			return parts
		self.broken("drogue", change, "moved")

	def test_canopy_missing(self):
		self.broken("drogue", lambda parts: {k: v for k, v in parts.items() if k != ("drogue", "canopy")}, "another finish")

	def test_part_too_many(self):
		# a plate that the near model has not
		def change(parts):
			plate = np.array([[[0, 2, 0], [0, 2, 1], [1, 2, 0]], [[0, 2, 0], [1, 2, 0], [0, 2, 1]]], float) * 3 + [0, 4, 0]
			value = parts["airframe", "gear"]
			parts["airframe", "gear"] = [np.concatenate([value[0], plate]), np.concatenate([value[1], np.broadcast_to([0.0, 1, 0], plate.shape)]), np.concatenate([value[2], np.zeros((2, 3, 2))])]
			return parts
		self.broken("airframe", change, "shows only after")


if __name__ == "__main__":
	sys.path.append(str(HERE.parent))
	FILES[:] = sys.argv[1:5]
	unittest.main(argv=[sys.argv[0], *sys.argv[5:]], verbosity=2)
