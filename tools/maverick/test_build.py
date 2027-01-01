# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the launcher and each Maverick as drafts with every part a closed solid, and tests what check.py does not: the
# launcher's openings open and its solids solid, every piece of it held by another, a hung missile clear of it with its
# shoes' hooks caught over the rail, and the same bytes from the same inputs; and a painted round's sheet, read where it is looked at.
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 3 -- timeout 900 python3 -I test_build.py
import importlib.util, json, math, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
import check  # noqa: E402
import convert  # noqa: E402
import model as verify  # noqa: E402

found = importlib.util.spec_from_file_location("rounds", HERE.parent / "missiles/test_build.py")
rounds = importlib.util.module_from_spec(found)
found.loader.exec_module(rounds)

INCH = 0.0254
LAYOUT = {k: check.value(v) for k, v in check.LAUNCHER["layout"]["lau117"].items()}
BUILT = {}


def build(kind, name, *options):
	folder = Path(BUILT["folder"].name)
	glb, points = folder / f"{name}.glb", folder / f"{name}.json"
	script = HERE / "launcher.py" if kind == "lau117" else HERE.parent / "missiles/build.py"
	facts = [] if kind == "lau117" else ["--facts", str(folder / "facts.json")]
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-t", "2", "-P", str(script), "--", kind, str(glb), str(points), *options, *facts], capture_output=True, text=True)
	if run.returncode:
		raise RuntimeError(f"{name}: exit {run.returncode}\n" + run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points


def setUpModule():
	BUILT["folder"] = tempfile.TemporaryDirectory()
	(Path(BUILT["folder"].name) / "facts.json").write_text(json.dumps(convert.converted(check.FACTS)))
	jobs = {"whole": ("lau117", "--draft", "--whole"), "draft": ("lau117", "--draft"), "again": ("lau117", "--draft"), **{k: (k, "--draft", "--whole") for k in convert.KINDS}}
	with ThreadPoolExecutor(3) as pool:
		made = {name: pool.submit(build, kind, name, *options) for name, (kind, *options) in jobs.items()}
		BUILT.update({name: job.result() for name, job in made.items()})


def tearDownModule():
	BUILT["folder"].cleanup()


def winding(triangles, points, chunk=400):
	# how many times the closed surfaces wind round each point
	out = np.zeros(len(points))
	for i in range(0, len(points), chunk):
		p = points[i : i + chunk, None, None]
		a, b, c = (triangles[None, :, k] - p[:, :, 0] for k in range(3))
		la, lb, lc = (np.linalg.norm(v, axis=-1) for v in (a, b, c))
		top = np.einsum("...j,...j->...", a, np.cross(b, c))
		bottom = la * lb * lc + np.einsum("...j,...j->...", a, b) * lc + np.einsum("...j,...j->...", b, c) * la + np.einsum("...j,...j->...", c, a) * lb
		out[i : i + chunk] = np.sum(2 * np.arctan2(top, bottom), axis=1) / (4 * math.pi)
	return out


def pieces(triangles):
	# which closed piece each triangle lies in: those sharing an edge
	_, corner = np.unique(np.round(triangles.reshape(-1, 3), 6), axis=0, return_inverse=True)
	corner, owner, edges = corner.reshape(-1, 3), np.arange(len(triangles)), {}

	def root(i):
		while owner[i] != i:
			owner[i] = owner[owner[i]]
			i = owner[i]
		return i
	for t, (a, b, c) in enumerate(corner.tolist()):
		for e in ((a, b), (b, c), (c, a)):
			other = edges.setdefault((min(e), max(e)), t)
			owner[root(t)] = root(other)
	return np.unique([root(i) for i in range(len(triangles))], return_inverse=True)[1]


def parts(name):
	glb, points = BUILT[name]
	document = json.loads(points.read_text())
	return verify.Model(str(glb)).parts(verify.pose(document["joints"], {})), document["points"]


def at(*places):
	# the model's axes of places in the launcher's facts: station, right, up
	s, y, z = np.array(places, float).T
	return np.stack([LAYOUT["gravity"][0] - s, z - LAYOUT["gravity"][1], y], -1) * INCH


class Launcher(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.body, cls.points = parts("whole")[0]["body"], parts("whole")[1]

	def held(self, places):
		return dict(zip(places, winding(self.body, at(*places.values())) > 0.5))

	def test_the_checker_passes_it(self):
		for how in ("whole", "draft"):
			rows = check.measure("lau117", *BUILT[how])
			self.assertEqual([r for r in rows if check.failed(r)], [], how)
			self.assertEqual(check.unaccounted("lau117", rows), [])

	def test_its_parts_are_solid(self):
		solid = {"the beam": (48, 0.5, 9), "the nose": (15, 0.5, 8), "a shelf's edge": (38, 5.2, 10.3), "the hood": (28.5, 2, 10.2), "the after box": (85, 2.8, 9), "the tail cap": (104, 1, 9),
			"the rail's flange": (55, 2.3, 6.45), "a bolt": (36.56, 2.2, 8.85), "the bracket": (49.2, -2.9, 9.4), "the umbilical's housing": (103, 1.5, 4), "its plug": (98.5, 0.5, 4.35), "a lug's bar": (35.4, 0, 13.9)}
		self.assertEqual({k for k, v in self.held(solid).items() if not v}, set())

	def test_its_openings_are_open(self):
		empty = {"under a shelf": (38, 3.8, 9.7), "a bolts' panel": (38, 1.8, 8.9), "over the rail, where a shoe hooks": (55, 2.3, 6.85), "the slot between the rail's sides": (55, 0, 6.2),
			"a lug's eye": (35.4, 0, 12.8), "behind the bracket's plate": (48.2, 2.5, 8.0), "beside the after box's foot": (85, 2.7, 7.0), "a connector's bore": (72.9, 0, 12.1)}
		self.assertEqual({k for k, v in self.held(empty).items() if v}, set())

	def test_every_piece_is_held_by_another(self):
		number = pieces(self.body)
		loose = []
		for n in range(number.max() + 1):
			own, rest = self.body[number == n], self.body[number != n]
			reach = own.reshape(-1, 3)
			spots = np.concatenate([reach, own.mean(1), (own + np.roll(own, 1, axis=1)).reshape(-1, 3) / 2])
			if (winding(rest, spots) > 0.5).any():
				continue
			near = rest.reshape(-1, 3)
			near = near[((near > reach.min(0)) & (near < reach.max(0))).all(1)]
			if not len(near) or not (winding(own, near) > 0.5).any():
				loose.append([round(float(v), 3) for v in reach.mean(0)])
		self.assertEqual(loose, [])
		self.assertGreater(number.max(), 40)

	def test_the_same_inputs_build_the_same_bytes(self):
		self.assertEqual(BUILT["draft"][0].read_bytes(), BUILT["again"][0].read_bytes())
		self.assertEqual(BUILT["draft"][1].read_bytes(), BUILT["again"][1].read_bytes())


class Hung(unittest.TestCase):
	# each round on the launcher, its own mount at the launcher's seat
	def test_the_checker_passes_each_round(self):
		for kind in convert.KINDS:
			rows = check.measure(kind, *BUILT[kind])
			self.assertEqual([r for r in rows if check.failed(r)], [], kind)
			self.assertEqual(check.unaccounted(kind, rows), [])

	def hung(self, kind):
		held, points = parts(kind)
		rail, frame = parts("whole")
		move = np.subtract(frame["seats"]["centre"]["top"], points["mount"])
		return {k: v + move for k, v in held.items()}, rail["body"]

	def test_no_round_shares_space_with_the_launcher(self):
		# but for the umbilical's plug, which goes into the round's own connector
		aft = at((96.5, 0, 0))[0, 0]
		for kind in convert.KINDS:
			held, rail = self.hung(kind)
			for name, triangles in held.items():
				spots = np.concatenate([triangles.reshape(-1, 3), triangles.mean(1), (triangles + np.roll(triangles, 1, axis=1)).reshape(-1, 3) / 2])
				spots = np.unique(np.round(spots[(spots[:, 1] > rail[..., 1].min()) & (spots[:, 0] > aft)], 5), axis=0)
				inside = spots[winding(rail, spots) > 0.5] if len(spots) else spots
				self.assertEqual(len(inside), 0, f"{kind} {name}: {np.round(inside[:3], 3).tolist()}")

	def test_the_shoes_hooks_are_caught_over_the_rail(self):
		# let down half an inch, a round's hooks stand in the rail's flanges, on both sides and at both pairs
		held, rail = self.hung("agm65d")
		spots = held["fittings"].reshape(-1, 3) - (0, 0.5 * INCH, 0)
		for station, reach in ((31.0, 4.5), (68.4, 15.0)):
			for side in (-1, 1):
				near = spots[(np.abs(spots[:, 0] - at((station, 0, 0))[0, 0]) < reach * INCH) & (spots[:, 2] * side > 2.0 * INCH) & (spots[:, 1] > at((0, 0, 6.0))[0, 1])]
				self.assertGreater(int((winding(rail, near) > 0.5).sum()), 0, f"{station} {side}")


class Painted(unittest.TestCase):
	def test_the_lips_of_a_hooked_rail_read_their_own_shading(self):
		# the projection looks at a shoe's two lips down one line, and lays one on the other: the upper wore the lower's
		# shade in dark dashes over 983 texels. What is left is a texel or so beside a fold
		kept = Path(BUILT["folder"].name) / "bakes.npz"
		glb, _ = build("agm65h", "painted", "--bakes", str(kept))
		empty, astray = rounds.Sheet(glb, kept).strays()
		self.assertEqual(empty, {})
		self.assertLess(sum(astray.values()), 10, astray)


if __name__ == "__main__":
	unittest.main()
