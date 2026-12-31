# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# How a pod is stood on its station and what hides its view is put together, and that the table the client reads
# (web/src/game/litening.json) still agrees with the models' points files.
#
# usage: python3 -I test_sights.py
import json, sys, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sights  # noqa: E402

TABLE = json.loads((HERE.parent.parent / "web/src/game/litening.json").read_text())


class SightsTest(unittest.TestCase):
	def test_a_store_hangs_by_its_mount_turned_as_its_place_is(self):
		# a place that points a store to the right and hangs it level: its nose goes right, its right side aft
		place = {"top": [1.0, 2.0, 3.0], "forward": [0, 0, 1], "up": [0, 1, 0]}
		tris = np.array([[[0.0, 0.5, 0.0], [1.0, 0.5, 0.0], [0.0, 0.5, 1.0]]])
		np.testing.assert_allclose(sights.seated(tris, [0, 0.5, 0], place), [[[1, 2, 3], [1, 2, 4], [0, 2, 3]]])

	def test_what_any_load_hides_is_hidden_and_near_stretches_join(self):
		gap = sights.hides.GAP
		self.assertEqual(sights.union([[[[0, 10]], []], [[[10 + gap / 2, 20]], [[5, 6]]]]), [[[0, 20]], [[5, 6]]])
		self.assertEqual(sights.union([[[[0, 10]]], [[[11 + gap, 20]]]]), [[[0, 10], [11 + gap, 20]]])

	def test_the_client_s_table_stands_where_the_points_files_have_it(self):
		self.assertEqual({jet: tuple(one) for jet, one in TABLE.items()}, sights.STATIONS)
		for jet, stations in TABLE.items():
			pod = sights.read(sights.POD[jet])["points"]
			for station, one in stations.items():
				with self.subTest(jet=jet, station=station):
					at = sights.place(jet, station)
					np.testing.assert_allclose(np.asarray(one["middle"]) + np.asarray(pod["mount"]) @ sights.frame(at), at["top"], atol=2e-5)
					self.assertEqual([one["forward"], one["up"], one["pivot"]], [at["forward"], at["up"], pod["turret"]["centre"]])
					self.assertEqual([one["fields"], tuple(one["pitch"])], [sights.FIELDS, sights.PITCH])

	def test_a_load_hides_all_the_clean_jet_does(self):
		for jet, stations in TABLE.items():
			for station, one in stations.items():
				hidden = one["hidden"]
				self.assertEqual(len(hidden["clean"]), len(hidden["laden"]))
				for bearing, (clean, laden) in enumerate(zip(hidden["clean"], hidden["laden"], strict=True)):
					for a, b in clean:
						middle = (a + b) / 2
						self.assertTrue(any(c - 1 <= middle <= d + 1 for c, d in laden), (jet, station, bearing, a, b))


if __name__ == "__main__":
	unittest.main()
