# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's outlines keep to one side of themselves: the glareshield's rim round its corners, the rings inside it, and the backs of
# the panels' boxes. A few seconds.
#
# usage: python3 -I test_cockpit.py
import os, sys, unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "verify")]
import numpy as np  # noqa: E402

import cockpit  # noqa: E402
import cockpit_check  # noqa: E402
import exterior  # noqa: E402


def crossings(line, closed=False):
	"""How often a flat line crosses itself."""
	p = np.vstack([line, line[:1]]) if closed else np.asarray(line)
	a, b = p[:-1], p[1:]
	side = lambda o, d, q: d[..., 0] * (q - o)[..., 1] - d[..., 1] * (q - o)[..., 0]
	A, B, C, D = a[:, None], b[:, None], a[None], b[None]
	hit = (side(A, B - A, C) * side(A, B - A, D) < -1e-12) & (side(C, D - C, A) * side(C, D - C, B) < -1e-12)
	return int(np.triu(hit, 2).sum())


class Outlines(unittest.TestCase):
	def test_crossings_are_seen(self):
		self.assertEqual(crossings(np.array([(0, 0), (2, 2), (2, 0), (0, 2)], float)), 1)
		self.assertEqual(crossings(np.array([(0, 0), (2, 0), (2, 2), (0, 2)], float), True), 0)

	def test_the_rim_does_not_run_back(self):
		edge = exterior.glareshield()[1]
		for way, back in ((cockpit.eased, True), (cockpit.turning, False)):   # the plain curve does, at the left corner: the flap that stood there
			step = np.diff(way(edge, 4)[:, 1:], axis=0)
			self.assertEqual(bool(((step[:-1] * step[1:]).sum(1) < 0).any()), back)

	def test_rings_inside_a_corner_gather_at_it(self):
		line = cockpit.turning(exterior.glareshield()[1], 4)[:, 1:]
		step = np.gradient(line, axis=0)
		out = np.stack([step[:, 1], -step[:, 0]], 1) / np.linalg.norm(step, axis=1)[:, None]
		out *= np.sign(out[len(out) // 2, 0])
		self.assertGreater(crossings(line - out * 0.6), 0)
		for by in (0.1, 0.3, 0.45, 0.6):
			ring = cockpit.beside(line, -out, np.full(len(line), by))
			self.assertEqual(crossings(ring), 0, by)
			away = np.linalg.norm(ring[:, None] - line[None], axis=2).min(1)
			self.assertGreater(away.min(), by * 0.9)

	def test_every_legend_faces_a_seat(self):
		m, eye = cockpit.Pit(), np.array(cockpit.F["eye"]["at"], float)
		for m.region, part in cockpit.PARTS.items():
			part(m)
		seats = [eye + [a, b, c] for a, b, c in cockpit_check.HEADS] + [eye * [1, 1, -1]]
		self.assertGreater(len(m.legends), 200)
		hidden = []
		for row in m.legends:
			f = cockpit.Face(row["at"], row["right"], row["up"])
			if row["joint"] != "compass" and not any((s - f.middle) @ f.normal > 0 for s in seats):
				hidden.append((row["text"], *np.round(row["at"], 1).tolist(), row["joint"]))
		self.assertEqual(hidden, [])

	def test_every_flat_ring_is_simple(self):
		seen, loft = [], cockpit.loft

		def spy(m, node, rings, *rest, **more):
			seen.extend((node, np.asarray(r, float)) for r in rings)
			return loft(m, node, rings, *rest, **more)
		cockpit.loft = spy
		try:
			for part in (cockpit.controllers, cockpit.autopilot, cockpit.pedestal):
				part(cockpit.Pit())
		finally:
			cockpit.loft = loft
		self.assertGreater(len(seen), 10)
		for node, ring in seen:
			middle = ring - ring.mean(0)
			across = np.linalg.svd(middle, full_matrices=False)[2][:2]
			self.assertEqual(crossings(middle @ across.T, True), 0, f"{node} at {ring.mean(0).round(1)}")


if __name__ == "__main__":
	unittest.main()
