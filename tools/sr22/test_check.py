# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds the hole sweep to its work: faults planted in the gathered shape, each of which it must name, and the shape as it is, in
# which the same views must find none. Through heavy.py: 1.5 GB, a few minutes. SR22_CACHE keeps the gathered shape between runs.
#
# usage: python3 -I test_check.py
import os, sys, unittest

sys.dont_write_bytecode = True
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import check  # noqa: E402  first: it holds numpy to one thread
import same  # noqa: E402
import numpy as np  # noqa: E402

BODY, NOSE, WING = check.PLACES[2], check.PLACES[1], check.PLACES[3]
VIEWS = [(BODY, (105, 12)), (BODY, (60, 45)), (NOSE, (60, -15)), (WING, (150, 45))]


class Sweep(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		_, cls.soup = check.look.gathered(check.build, "sr22t", os.environ.get("SR22_CACHE"))
		cls.patch = np.array(cls.soup.patch)

	def seen(self, places):
		return set(check.seen(self.soup, places, VIEWS))

	def part(self, name):
		found = self.patch == name
		self.assertTrue(found.any(), f"the model has no {name}")
		return found

	def without(self, *names):
		"""The shape with parts' faces shrunk to nothing."""
		places = self.soup.places.copy()
		for name in names:
			places[self.part(name)] = 0
		return places

	def test_sound(self):
		self.assertEqual(self.seen(self.soup.places), set())

	def test_part_turned_inside_out(self):
		places = self.soup.places.copy()
		found = self.part("door.right")
		places[found] = places[found][:, ::-1]
		self.assertIn("door.right", self.seen(places))

	def test_hole_in_the_skin(self):
		places, inch = self.soup.places.copy(), 0.0254
		middle = places.mean(1)
		station, high = 145 - middle[:, 0] / inch, 90 + middle[:, 1] / inch
		hole = np.isin(self.patch, ("body.right", "lining.body.right")) & (np.hypot(station - 205, high - 100) < 3)
		self.assertTrue(hole.any())
		places[hole] = 0
		self.assertTrue(self.seen(places))

	def test_open_end_of_a_part(self):
		self.assertTrue(self.seen(self.without("spinner")))

	def test_strap_torn_out(self):
		torn = "strap.right", "strap.left", "cover.right", "cover.left"
		self.assertEqual(self.seen(self.without(*torn)), set())
		self.assertTrue(self.seen(self.without(*torn, "strap.right.well", "strap.right.sides", "strap.left.well", "strap.left.sides")))

	def test_all_held(self):
		self.assertEqual(check.loose(self.soup, self.soup.places), [])

	def test_middle_left_open(self):   # as the door handles stood
		self.assertEqual(check.pricked(self.soup, self.soup.places), [])
		places, found = self.soup.places.copy(), self.part("handle.right")
		corner = places[found].reshape(-1, 3)
		middle = (corner.min(0) + corner.max(0)) / 2
		centre = corner[np.argmin(np.linalg.norm(corner - middle, axis=1))]
		cap = found & (np.linalg.norm(places - centre, axis=2).min(1) < 1e-6)
		self.assertTrue(cap.any())
		places[cap] = 0
		self.assertEqual(check.pricked(self.soup, places), ["handle.right"])

	def test_foot_missing_from_an_antenna(self):   # as the first build stood
		self.assertEqual(set(check.loose(self.soup, self.without("foot.wire"))) - {"foot.wire"}, {"wire.belly"})

	def test_part_lifted_off(self):
		places = self.soup.places.copy()
		found = np.char.startswith(self.patch.astype(str), "twin.")
		places[found] += [0, 0.0254, 0]
		self.assertEqual({v.split(".")[0] for v in check.loose(self.soup, places)}, {"twin"})

	def test_wall_missing_from_a_bay(self):
		self.assertTrue(check.seen(self.soup, self.without("wing.right.inner.bay", "flap.right"), [(WING, (150, 12))]))   # level with it: from higher up the skin hangs over



class Under(unittest.TestCase):
	"""A black strip 3.6 mm wide standing 0.1 mm over a white plate: what thinning may do to it, and what it may not."""
	def shape(self, aside=0.0, high=0.0001):
		quad = lambda x0, x1, z: [[[x0, 0, z], [x1, 0, z], [x1, 0.2, z]], [[x0, 0, z], [x1, 0.2, z], [x0, 0.2, z]]]
		return SimpleNamespace(places=np.array(quad(-0.1, 0.1, 0) + quad(aside, aside + 0.0036, high)), node=["airframe"] * 4, patch=["wing"] * 2 + ["rim"] * 2, paint=["paint"] * 2 + ["seal"] * 2)

	def test_an_edge_that_moved(self):
		self.assertEqual(same.under(self.shape(), self.shape(aside=0.0002)), 0)

	def test_a_strip_that_sank(self):
		self.assertEqual(same.under(self.shape(), self.shape(high=-0.0001)), 1)

	def test_a_strip_that_wandered(self):
		self.assertEqual(same.under(self.shape(), self.shape(aside=0.0008)), 1)


if __name__ == "__main__":
	unittest.main()
