# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# solve.py on photos made up from a known shape: it must find that shape again, not its own starting one.
import copy, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import numpy as np  # noqa: E402

import solve  # noqa: E402

camera = solve.camera


def truth():
	"""The starting places moved by inches, the cited corners left where they are."""
	rng = np.random.default_rng(7)
	out = {}
	for name, p in solve.points_for(set(solve.starts()) | set(solve.priors())).items():
		if name.endswith("_left"):
			continue
		if p["value"] is None:
			at, _ = solve.priors()[name]
			out[name] = solve.metres([at[0] if at[0] is not None else 564, *at[1:]])
			continue
		move = rng.normal(0, 3, 3) * solve.INCH
		if solve.middle(name):
			move[2] = 0
		out[name] = p["value"] + move
		if name in solve.priors():  # the shape has what the solver holds, where it holds it
			at, now = solve.priors()[name][0], solve.inches(p["value"])
			out[name] = solve.metres([now[i] if at[i] is None else at[i] for i in range(3)])
	for name in [n for n in out if n.endswith("_right")]:
		out[name[:-6] + "_left"] = out[name] * [1, 1, -1]
	return out


def shoot(points, eye, noise, seed):
	rng = np.random.default_rng(seed)
	c = camera.looking(np.array(eye, float), np.zeros(3), 9000.0)
	pixels, depth = camera.project(c, np.array(list(points.values())), (2000.0, 1500.0))
	assert (depth > 0).all()
	return {"marks": {n: [float(u + rng.normal(0, noise)), float(v + rng.normal(0, noise))] for n, (u, v) in zip(points, pixels, strict=True)}, "size": (4000, 3000), "file": ""}


EYES = {"port": (2, 1, -45), "starboard": (-3, 2, 45), "above": (5, 45, 6), "below": (3, -45, -5), "quarter": (30, 12, -25), "rear": (-32, 8, 22), "ahead": (45, 3, 4)}


class Solve(unittest.TestCase):
	def test_the_grouped_descent_lands_where_the_shared_one_does(self):
		bundle = self.result[2]
		error = bundle.residuals(bundle.x, 10.0)
		for i in range(len(bundle.x)):  # no single number can be moved to a better fit
			for way in (-1e-5, 1e-5):
				trial = bundle.x.copy()
				trial[i] += way * max(1.0, abs(trial[i]))
				after = bundle.residuals(trial, 10.0)
				self.assertGreater(after @ after, error @ error - 1e-6)

	@classmethod
	def setUpClass(cls):
		cls.points = truth()
		cls.entries = {n: shoot(cls.points, EYES[n], 1.0, k) for k, n in enumerate(("port", "above", "rear", "ahead"))}
		cls.result = solve.solve(cls.entries)

	def test_finds_the_shape_the_photos_show(self):
		points, (ids, photos, bundle, missing) = self.points, self.result
		self.assertEqual(missing, [])
		for name, p in points.items():
			if name in bundle.solved:
				miss = float(np.linalg.norm(bundle.solved[name] - p)) / solve.INCH
				self.assertLess(miss, 0.6, name)

	def test_a_wrong_mark_shows_as_the_worst(self):
		entries = copy.deepcopy(self.entries)
		entries["port"]["marks"]["glass_aft"][0] += 60
		ids, _, bundle, _ = solve.solve(entries, {n: {"camera": self.result[2].cameras[k]} for k, n in enumerate(self.result[0])})
		miss = bundle.misses()[ids.index("port")]
		self.assertEqual(max(miss, key=lambda n: np.hypot(*miss[n][:2])), "glass_aft")

	def test_the_frame_goes_both_ways(self):
		self.assertTrue(np.allclose(solve.inches(solve.metres([400, 120, -33])), [400, 120, -33]))


if __name__ == "__main__":
	unittest.main()
