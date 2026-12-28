# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Thinning a model's triangles keeps its shape to the distance asked, its patches, finishes and nodes, the edges between them, and what
# is left alone; and a sheet seen from both sides stays one. held() moves no piece further than it may. Half a minute.
#
# usage: python3 -I test_fewer.py
import math, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import numpy as np  # noqa: E402

import fewer  # noqa: E402

HIGH, ROUND, ACROSS = 40, 240, 0.5


def tube(node, along):
	"""A finely divided tube of 0.5 m radius about the x axis, its two halves two patches."""
	a, h = np.meshgrid(np.arange(ROUND), np.arange(HIGH), indexing="ij")
	corner = lambda i, j: np.stack([along + j / HIGH, ACROSS * np.cos(i * 2 * math.pi / ROUND), ACROSS * np.sin(i * 2 * math.pi / ROUND)], -1).reshape(-1, 3)
	p, q, r, s = corner(a, h), corner(a, h + 1), corner(a + 1, h + 1), corner(a + 1, h)
	places = np.concatenate([np.stack([p, r, q], 1), np.stack([p, s, r], 1)])
	normals = places * (0, 1, 1) / ACROSS
	half = np.tile((a.ravel() >= ROUND // 2), 2)
	return places, normals, [node] * len(places), [f"{node}.{'high' if v else 'low'}" for v in half]


def ball(node, along):
	"""A finely divided ball of 0.5 m radius, which has no open edge."""
	a, h = (v.ravel() for v in np.meshgrid(np.arange(ROUND), np.arange(ROUND // 2), indexing="ij"))
	corner = lambda i, j: np.stack([np.cos(j * 2 * math.pi / ROUND), np.sin(j * 2 * math.pi / ROUND) * np.cos(i % ROUND * 2 * math.pi / ROUND), np.sin(j * 2 * math.pi / ROUND) * np.sin(i % ROUND * 2 * math.pi / ROUND)], -1)
	p, q, r, s = corner(a, h), corner(a, h + 1), corner(a + 1, h + 1), corner(a + 1, h)
	normals = np.concatenate([np.stack([p, q, r], 1)[h > -1], np.stack([p, r, s], 1)[h > 0]])
	normals = normals[np.linalg.norm(np.cross(normals[:, 1] - normals[:, 0], normals[:, 2] - normals[:, 0]), axis=1) > 1e-9]
	return normals * ACROSS + (along, 0, 0), normals, [node] * len(normals), [f"{node}.whole"] * len(normals)


def model():
	parts = [tube("one", 0.0), tube("two", 5.0), ball("three", 9.0)]
	soup = SimpleNamespace(places=np.concatenate([p[0] for p in parts]), normals=np.concatenate([p[1] for p in parts]), node=sum((p[2] for p in parts), []), patch=sum((p[3] for p in parts), []))
	soup.paint = ["red" if p.endswith("high") else "white" for p in soup.patch]
	return soup


def wires(bend, step):
	"""Twelve five-sided wires of 11 mm radius, each a little less bent than the last: their faces, and the shading of their corners."""
	places, normals = [], []
	for n in range(12):
		ways = np.array([(0, math.cos(a), math.sin(a)) for a in (2 * math.pi * j / 5 + 0.3 + 0.1 * n for j in range(5))])
		rings = [np.array((x, 3.0 * n, x * x / (2 * (bend + n)))) + 0.011 * ways for x in step * np.arange(7)]
		for p, q in zip(rings, rings[1:]):
			for j in range(5):
				i = (j + 1) % 5
				places += [(p[j], q[j], q[i]), (p[j], q[i], p[i])]
				normals += [(ways[j], ways[j], ways[i]), (ways[j], ways[i], ways[i])]
	return np.array(places), np.array(normals)


def edges(places):
	"""The open edges of some triangles."""
	corner = [tuple(p) for p in np.round(places.reshape(-1, 3), 5).tolist()]
	count = {}
	for i in range(0, len(corner), 3):
		for a, b in ((0, 1), (1, 2), (2, 0)):
			e = tuple(sorted((corner[i + a], corner[i + b])))
			count[e] = count.get(e, 0) + 1
	return {e for e, n in count.items() if n == 1}


def moved(before, after):
	return fewer.strayed(before, after, np.zeros(len(before), int), np.zeros(len(after), int))[0]


class Fewer(unittest.TestCase):
	def test_keeps(self):
		was, soup = model(), model()
		# and a face whose corners stand in a line, which no simplifier would touch
		soup.places, soup.normals = np.concatenate([soup.places, [[[5, 0.5, 0], [5.5, 0.5, 0], [6, 0.5, 0]]]]), np.concatenate([soup.normals, [[[0, 1, 0]] * 3]])
		for n, v in (("node", "two"), ("patch", "two.high"), ("paint", "red")):
			getattr(soup, n).append(v)
		fewer.simpler(soup, np.where(np.array(soup.node) == "two", 0.0, 0.002))
		one, two, three = (np.array(soup.node) == n for n in ("one", "two", "three"))
		self.assertEqual(two.sum(), 2 * HIGH * ROUND)   # left alone
		self.assertLess(one.sum(), two.sum() // 8)
		self.assertLess(three.sum(), ROUND * ROUND // 8)
		for soup_ in (was, soup):
			self.assertEqual({(n, k, p) for n, k, p in zip(soup_.node, soup_.patch, soup_.paint)}, {("one", "one.high", "red"), ("one", "one.low", "white"), ("two", "two.high", "red"), ("two", "two.low", "white"), ("three", "three.whole", "white")})
		# the surface stays where it was, at its corners and between them
		self.assertGreater(np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1).min(), fewer.LEAST)
		some, whole = soup.places[one], soup.places[three] - (9.0, 0, 0)
		for mix in ((1, 0, 0), (0, 1, 0), (1 / 3, 1 / 3, 1 / 3), (0.5, 0.5, 0), (0, 0.5, 0.5), (0.5, 0, 0.5)):
			off = np.abs(np.linalg.norm((some * np.array(mix)[:, None]).sum(1)[:, 1:], axis=1) - ACROSS)
			self.assertLess(off.max(), 0.004)
			self.assertLess(np.abs(np.linalg.norm((whole * np.array(mix)[:, None]).sum(1), axis=1) - ACROSS).max(), 0.004)
		self.assertFalse(edges(whole))
		# its open ends keep every edge they had, so that no crack opens to what stands beside it
		self.assertEqual(edges(some), edges(was.places[np.array(was.node) == "one"]))
		# and each patch its own half: no face reaches over the line between them
		high = np.array([p.endswith("high") for p in soup.patch])[one]
		self.assertLess(some[high][:, :, 2].max(), 1e-5)
		self.assertGreater(some[~high][:, :, 2].min(), -1e-5)
		self.assertGreater((soup.normals[one] * some * (0, 1, 1)).sum(2).min(), 0.45)

	def test_folds(self):
		# a face stood on edge out of a flat sheet, between two that meet along its long side: swapped, the sheet lies flat, its corners where they were
		a, b, c, d, e = (0, 0, 0), (1, 0, 0), (0.5, 0.0004, 0.0006), (0.5, -1, 0), (0.5, 1, 0)
		places = np.array([[a, d, b], [a, b, c], [c, b, e], [a, c, e]], float)
		normals = np.zeros_like(places) + (0, 0, 1)
		self.assertGreater(fewer.turn(places, normals).max(), 50)
		out, shade, kind = fewer.fair(places, normals, np.zeros(4, int))
		self.assertLess(fewer.turn(out, shade).max(), 1)
		self.assertEqual(len(out), 4)
		self.assertEqual({tuple(p) for p in out.reshape(-1, 3).tolist()}, {tuple(p) for p in places.reshape(-1, 3).tolist()})
		self.assertEqual(edges(out), edges(places))
		area = lambda t: np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2
		self.assertAlmostEqual(area(out), 1, 5)
		# but not across the line between two patches, nor where the surface would move further than it may
		for some, kinds in ((places, [0, 1, 1, 1]), (places * (1, 1, 4) + (0, 0, 0), [0, 0, 0, 0])):
			self.assertTrue((fewer.fair(some, normals, np.array(kinds))[0] == some).all())

	def test_turned_folds(self):
		# a sliver folded right over the face beside it, its far corner a little way inside that face: the two diagonals do not cross, and the swap lays it flat
		for past, flat in ((0.001, True), (0.005, False)):
			a, b, c, d, e = (0, 0, 0), (1, 0, 0), (0.5, -past, 0), (0.5, -1, 0), (0.5, 1, 0)
			places = np.array([[a, d, b], [a, b, c], [c, b, e], [a, c, e]], float)
			normals = np.zeros_like(places) + (0, 0, 1)
			self.assertGreater(fewer.turn(places, normals).max(), 179)
			out, shade, _ = fewer.fair(places, normals, np.zeros(4, int))
			self.assertEqual(fewer.turn(out, shade).max() < 1, flat)

	def test_swapped(self):
		a, b, d = (np.array([p], float) for p in ((0, 0, 0), (1, 0, 0), (0.5, -1, 0)))
		for p, far in (((0.5, 1, 0), 0), ((0.5, 0, 0), 0), ((0.5, -0.003, 0), 0.003), ((0.5, 1, 0.004), 0.002), ((0.5, 1, -0.004), 0.002)):
			self.assertAlmostEqual(fewer.swapped(a, b, np.array([p], float), d)[0], far, 5)

	def test_long_folds(self):
		# the sides of a wire: the lines two diagonals lie on may meet far past the end of either, and the wire be drawn across its bend
		places, normals = wires(10, 1.0)
		out = fewer.fair(places, normals, np.zeros(len(places), int))[0]
		self.assertLess(moved(places, out), 2 * fewer.STEP)

	def test_small_folds(self):
		# the sheet of test_folds eight times over: the swap that lays it flat moves it by some 0.4 mm, too far for one held to 0.2
		one = np.array([[(0, 0, 0), (0.5, -1, 0), (1, 0, 0)], [(0, 0, 0), (1, 0, 0), (0.5, 0.0004, 0.0006)], [(0.5, 0.0004, 0.0006), (1, 0, 0), (0.5, 1, 0)], [(0, 0, 0), (0.5, 0.0004, 0.0006), (0.5, 1, 0)]], float)
		places = np.concatenate([one + (3 * i, 0, 0) for i in range(8)])
		for off, flat in ((0.002, True), (0.0002, False)):
			soup = SimpleNamespace(places=places, normals=np.zeros_like(places) + (0, 0, 1), node=["sheet"] * len(places), patch=["one"] * len(places))
			with mock.patch.object(fewer, "run", lambda tool, name, places, normals, kind, by: (places, normals, kind)):
				fewer.simpler(soup, np.full(len(places), off))
			self.assertEqual(fewer.turn(soup.places, soup.normals).max() < 1, flat)

	def test_joined(self):
		soup = model()
		soup.node = ["one"] * len(soup.node)   # three pieces of one node, and two that touch of two nodes
		self.assertEqual([len(set(fewer.joined(soup)[np.array(model().node) == n])) for n in ("one", "two", "three")], [1, 1, 1])
		self.assertEqual(fewer.joined(soup).max(), 2)
		soup.node = np.where(soup.places[:, :, 1].mean(1) > 0, "high", "low").tolist()
		self.assertEqual(fewer.joined(soup).max(), 5)

	def test_strayed(self):
		places, _, node, _ = tube("one", 0.0)
		other = tube("one", 9.0)[0]
		before, one = np.concatenate([places, other]), np.repeat([0, 1], len(places))
		pushed = other.copy()
		pushed[(np.abs(pushed - pushed[700, 0]) < 1e-9).all(2)] += (0, 0.02, 0)
		far = fewer.strayed(before, np.concatenate([places, pushed]), one, one)
		self.assertEqual(far[0], 0)
		self.assertAlmostEqual(far[1], np.linalg.norm(0.02 * pushed[700, 0, 1] / ACROSS), 2)
		self.assertGreater(far[1], 0.002)
		# a piece half gone has moved, unless only what is left is asked about
		self.assertGreater(fewer.strayed(places, places[: len(places) // 4], one[: len(places)], one[: len(places) // 4])[0], 0.1)
		self.assertEqual(fewer.strayed(places, places[: len(places) // 4], one[: len(places)], one[: len(places) // 4], both=False)[0], 0)

	def test_held(self):
		# wires the simplifier alone moves over twice as far as asked
		places, normals = wires(300, 0.45)
		soup = lambda: SimpleNamespace(places=places, normals=normals, node=["wire"] * len(places), paint=["white"] * len(places), patch=["one"] * len(places))
		off = np.full(len(places), 0.0005)
		self.assertGreater(moved(places, fewer.simpler(soup(), off).places), 0.0011)
		told = []
		out = fewer.held(soup(), off, tell=lambda text, **_: told.append(text))
		self.assertLessEqual(moved(places, out.places), 0.001 + 1e-6)
		self.assertGreater(len(told), 1)
		self.assertFalse(hasattr(out, "piece"))
		self.assertEqual({len(out.places)}, {len(v) for v in (out.normals, out.node, out.paint, out.patch)})
		# and what it can thin it does
		whole, out = model(), model()
		fewer.held(out, np.full(len(out.node), 0.002))
		self.assertLess(len(out.node), len(whole.node) // 8)
		self.assertLess(moved(whole.places, out.places), 0.004 + 1e-6)

	def test_step(self):
		"""A sliver is swapped away within the distance asked of the thinning, or within the step given."""
		places, normals, node, patch = tube("tube", 0)
		for given, want in (({}, 0.0002), ({"step": 0.002}, 0.002)):
			with mock.patch.object(fewer, "fair", side_effect=fewer.fair) as fair:
				fewer.simpler(SimpleNamespace(places=places, normals=normals, node=list(node), patch=list(patch)), np.full(len(places), 0.0002), **given)
			self.assertEqual({call.kwargs["step"] for call in fair.call_args_list}, {want})

	def test_sheet(self):
		places, normals, node, patch = tube("four", 0.0)
		back = SimpleNamespace(places=places[:, ::-1], normals=-normals[:, ::-1])
		soup = SimpleNamespace(places=np.concatenate([places, back.places]), normals=np.concatenate([normals, back.normals]), node=node * 2, patch=patch + [p + ".back" for p in patch], paint=["white"] * len(node) + ["dark"] * len(node))
		self.assertTrue((fewer.paired(soup.places) == np.roll(np.arange(2 * len(node)), len(node))).all())
		# the two sides asked for at two distances, as their finishes are
		fewer.simpler(soup, np.repeat([0.002, 0.008], len(node)))
		twin, back = fewer.paired(soup.places), np.array([p.endswith(".back") for p in soup.patch])
		self.assertLess(len(twin), len(node) // 4)
		self.assertTrue((twin >= 0).all())
		self.assertTrue((back[twin] != back).all())
		self.assertEqual([soup.patch[k] for k in twin[~back]], [soup.patch[k] + ".back" for k in np.flatnonzero(~back)])
		self.assertEqual({(p, b) for p, b in zip(soup.paint, back.tolist())}, {("white", False), ("dark", True)})
		off = np.linalg.norm(soup.places.reshape(-1, 3)[:, 1:], axis=1) - ACROSS
		self.assertLess(np.abs(off).max(), 0.004)
		way = np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0])
		self.assertGreater((way[:, None] * soup.normals).sum(2)[np.linalg.norm(way, axis=1) > 1e-6].min(), 0)   # each side faces the way it is wound
		# held apart, each side stands off the other the way it faces, and what has no other side stays
		held = fewer.apart(soup.places)
		self.assertGreater(((held - held[twin][:, ::-1]).mean(1) * way / np.linalg.norm(way, axis=1, keepdims=True)).sum(1).min(), 1e-4)
		self.assertTrue((fewer.apart(places) == places).all())


if __name__ == "__main__":
	unittest.main()
