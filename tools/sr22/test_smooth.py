# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Holds the look along the skin (smooth.py) to its work: the faults the first shape had, each planted alone, and the shape as it is.
# Through heavy.py: 2 GB, two minutes.
#
# usage: python3 -I test_smooth.py
import sys, unittest

sys.dont_write_bytecode = True
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import smooth  # noqa: E402  first: it holds numpy to one thread
import numpy as np  # noqa: E402

INCH = smooth.INCH


class Smooth(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.shape, cls.soup = smooth.skin()

	def drawn_in(self, how_far):
		"""The skin with every point drawn in toward the middle by so many inches at its station, and shaded afresh."""
		soup = SimpleNamespace(**vars(self.soup))
		soup.places = self.soup.places.copy()
		station, high, out = 145 - soup.places[..., 0] / INCH, soup.places[..., 1] / INCH - 10, soup.places[..., 2] / INCH
		size = np.maximum(np.hypot(high, out), 1e-6)
		share = (1 - how_far(station) / size.clip(2)) * INCH
		soup.places[..., 1], soup.places[..., 2] = high * share + 10 * INCH, out * share
		soup.normals = smooth.build.sheets.normals(soup)
		return soup

	def test_sound(self):
		for view, (most, at) in smooth.folds(self.soup).items():
			self.assertLess(most, smooth.FOLD, (view, at))
		self.assertEqual(smooth.doubled(self.soup), {})

	def test_a_step_in_the_body(self):
		"""A third of an inch in, over four, where the first shape had it."""
		found = smooth.folds(self.drawn_in(lambda s: 0.33 * np.clip((s - 246) / 4, 0, 1)))
		self.assertEqual([v for v, (most, _) in found.items() if most > smooth.FOLD], list(smooth.VIEWS))
		for view, (_, at) in found.items():
			self.assertAlmostEqual(at[0], 248, delta=4, msg=view)

	def test_a_wave_in_the_roof(self):
		"""A twentieth of an inch up and down, every eight."""
		found = smooth.folds(self.drawn_in(lambda s: 0.05 * np.sin((s - 200) * np.pi / 4) * ((s > 200) & (s < 224))))
		self.assertGreater(found["above"][0], smooth.FOLD)

	def test_one_skin_over_another(self):
		"""The fin's own skin again, a thirtieth of an inch under itself, as the fairing's once ran on beneath it."""
		soup, fin = SimpleNamespace(**vars(self.soup)), smooth.skins(self.soup)["fin"]
		under = self.soup.places[fin] - self.soup.normals[fin] * 0.03 * INCH
		soup.places, soup.normals = np.concatenate([self.soup.places, under]), np.concatenate([self.soup.normals, self.soup.normals[fin]])
		for name in ("node", "paint"):
			setattr(soup, name, list(getattr(self.soup, name)) + [getattr(self.soup, name)[i] for i in fin])
		soup.patch = list(self.soup.patch) + ["dorsal.again"] * len(fin)
		self.assertIn(("dorsal", "fin"), smooth.doubled(soup))

	def test_the_wall_ahead_of_the_rudder_stands_within_the_skin(self):
		"""At every level: past the skin's cut edge it shows as a dark line beside the gap."""
		airframe = smooth.exterior.A
		station, level, out = 145 - self.soup.places[..., 0] / INCH, 90 + self.soup.places[..., 1] / INCH, self.soup.places[..., 2] / INCH
		patch, hinge = np.array(self.soup.patch), airframe.curved(airframe.FIN["hinge"])
		skin = np.isin(patch, ["body.right", "dorsal.right", "fin.right"])
		edge = skin[:, None] & (np.abs(station - hinge(level) + 0.12) < 0.02)
		order = np.argsort(level[edge])
		wall = (np.char.startswith(patch, "stern")[:, None]) & (level > 94.6) & (level < 110.9) & (out > 0)
		self.assertGreater(edge.sum(), 50)
		self.assertGreater(wall.sum(), 50)
		proud = out[wall] - np.interp(level[wall], level[edge][order], out[edge][order])
		self.assertLess(proud.max(), 0, level[wall][proud.argmax()])
		self.assertGreater(proud[out[wall] > 1.5].max(), -0.1)   # and reaches it

	def test_the_rudders_gap_is_as_narrow_as_the_photos(self):
		"""Seen from a quarter behind, 28 degrees off dead astern, where a photo (l-g6-right-rear) shows 0.17 to 0.35 in of dark: how far along the skin the eye sees past the nose to the wall."""
		airframe, slope = smooth.exterior.A, np.tan(np.radians(28.3))
		hinge = airframe.curved(airframe.FIN["hinge"])
		for row in airframe.rudder():
			level = row[0, 1]
			if 97 < level < 158:
				aft = np.abs(row[:, 2]) - slope * row[:, 0]   # the sight line that just clears it
				wide = np.interp(level, *np.array(airframe.rump(), float).T) if level < 111 else float(airframe.finned(np.array([hinge(level)]), np.array([level]))[0])
				self.assertLess((wide - aft.max()) / slope - (float(hinge(level)) - 0.12), 0.45, level)

	def test_the_letters_stand_clear_of_the_thinned_skin(self):
		soup = SimpleNamespace(**{k: v.copy() if hasattr(v, "copy") else v for k, v in vars(self.soup).items()})
		smooth.fewer.simpler(soup, smooth.build.room(soup), step=smooth.build.STEP)
		self.assertLess(len(soup.node), len(self.soup.node) / 2)
		for side, (least, at) in smooth.clearance(self.shape, soup).items():
			self.assertGreater(least, smooth.CLEAR, (side, at))
		registration = smooth.exterior.FACTS["livery"]["registration"]
		proud = registration["proud"]
		registration["proud"] = 0.04   # as the first letters stood
		try:
			self.assertLess(min(least for least, _ in smooth.clearance(self.shape, soup).values()), smooth.CLEAR / 2)
		finally:
			registration["proud"] = proud


if __name__ == "__main__":
	unittest.main()
