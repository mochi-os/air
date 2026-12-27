# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for sew.py on a small model: a long plate meets two shorter ones along its edge, on another part that never moves and on a joint.
#
# usage: python3 -I test_sew.py
import sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pack  # noqa: E402
import sew  # noqa: E402
from test_pack import JOINTS, glb, square  # noqa: E402

LONG = np.array([[[0, 0, 0], [2, 0, 1], [2, 0, 0]], [[0, 0, 0], [0, 0, 1], [2, 0, 1]]], np.float32)   # two metres by one, facing up


def ship(beside):
	# The long plate and, along its far side, two square ones: on a part that never moves, or on one that rides the lift
	plates = np.concatenate([square(0, 0, 1), square(1, 0, 1)])
	return glb([{"name": "hull", "parts": [(LONG, "grey"), (square(6), "red")]},
		{"name": beside, "parts": [(plates - np.float32([0, 0, 5]), "grey")], "translation": [0, 0, 5]}])


def parts(data):
	gltf, binary = pack.read(data)
	return {(n["name"], k): (pack.accessor(gltf, binary, p["attributes"]["POSITION"]), pack.accessor(gltf, binary, p["attributes"]["NORMAL"]),
		pack.accessor(gltf, binary, p["attributes"]["TEXCOORD_0"]), pack.accessor(gltf, binary, p["indices"]).reshape(-1, 3)) for n in gltf["nodes"] for k, p in enumerate(gltf["meshes"][n["mesh"]]["primitives"])}


class SewTest(unittest.TestCase):
	def test_an_edge_takes_the_corner_along_it_and_all_else_stays(self):
		data = ship("island")
		self.assertEqual(len(sew.opened(data, JOINTS)), 1)
		out, more = sew.sewn(data, JOINTS)
		self.assertEqual((more, len(sew.opened(out, JOINTS))), (1, 0))
		before, after = parts(data), parts(out)
		for name in (("hull", 1), ("island", 0)):   # to the last bit
			for a, b in zip(before[name], after[name]):
				self.assertEqual((a.dtype, a.tobytes()), (b.dtype, b.tobytes()))
		places, normals, uvs, index = after["hull", 0]
		self.assertIn([1, 0, 1], places.tolist())
		np.testing.assert_allclose(uvs, places[:, [0, 2]] * 0.1, atol=1e-7)   # the paint where it lay
		np.testing.assert_allclose(normals, np.tile([0, 1, 0], (len(places), 1)), atol=1e-7)
		area = np.cross(places[index[:, 1]] - places[index[:, 0]], places[index[:, 2]] - places[index[:, 0]])
		self.assertTrue((area[:, 1] > 0).all())
		self.assertAlmostEqual(float(area.sum(0)[1]) / 2, 2.0, places=6)
		strip = lambda d: {k: v for k, v in pack.read(d)[0].items() if k not in ("accessors", "bufferViews", "buffers", "meshes")}
		self.assertEqual({k: v for k, v in strip(out).items() if k != "images"}, {k: v for k, v in strip(data).items() if k != "images"})

	def test_a_long_plate_is_cut_into_lengths(self):
		# A strip 30 m by one across the axis's middle, and one of 8 m, which needs no cut: nothing reaches farther than a length, paint and
		# facing stay, and the pieces of a triangle add up to it
		strip = np.array([[[-11, 0, 0], [19, 0, 1], [19, 0, 0]], [[-11, 0, 0], [-11, 0, 1], [19, 0, 1]], [[0, 0, 2], [8, 0, 3], [8, 0, 2]]], float)
		uvs = strip[:, :, [0, 2]] * 0.1
		places, (paint,), source = sew.shortened(strip, (uvs,))
		self.assertLessEqual(np.ptp(places, axis=1).max(), sew.LENGTH + 2 * sew.BESIDE)
		self.assertEqual((source == 2).sum(), 1)
		np.testing.assert_allclose(paint, places[:, :, [0, 2]] * 0.1, atol=1e-12)
		area = np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0])[:, 1] / 2
		self.assertTrue((area > 0).all())
		np.testing.assert_allclose(np.bincount(source, area), [15, 15, 4], atol=1e-9)
		self.assertEqual(sorted({round(float(x), 6) for x in places[source < 2][:, :, 0].reshape(-1)}), [-11, -10, 0, 10, 19])
		data = glb([{"name": "hull", "parts": [(strip.astype(np.float32), "grey")]}])
		out, _ = sew.sewn(data, JOINTS)
		places, _, _, index = parts(out)["hull", 0]
		self.assertLessEqual(np.ptp(places[index], axis=1).max(), sew.LENGTH + 2 * sew.BESIDE)
		self.assertEqual(sew.opened(out, JOINTS), {})

	def test_what_moves_apart_is_not_sewn_together(self):
		data = ship("lift")
		self.assertEqual(sew.opened(data, JOINTS), {})
		self.assertEqual(sew.sewn(data, JOINTS)[1], 0)


if __name__ == "__main__":
	unittest.main()
