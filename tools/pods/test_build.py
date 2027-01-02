# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the targeting pod and its pylon with Blender and tests what check.py
# does not: that each of their sizes put wrong fails its own rows of the
# checker, solids turned outward, the turret in its room at every turn, the
# right-handed pod against the left, the paint where the model's own UVs show
# it, what the materials hold, the same bytes from the same inputs, and what the
# bakes' cache hangs on (on the pylon, at a smaller atlas).
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 3600 python3 -I test_build.py
import copy, io, json, math, re, shutil, struct, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))
import check  # noqa: E402
import model as verify  # noqa: E402
import paint  # noqa: E402

INCH = 0.0254
FACTS = json.loads((HERE / "facts.json").read_text())
LAYOUT = {k: check.value(v) for k, v in FACTS["layout"].items()}
KINDS = ("litening-left", "litening-right", "litening-british", "litening-pylon")
PAINTED = ("litening-left", "litening-british", "litening-pylon")
CG = LAYOUT["gravity"]
BUILT = {}


def build(name, kind, *options, change=None, edit=None):
	# One build, from its own copy of the tools: `change` alters its facts,
	# `edit` (old, new) its build.py. Its model, points file and log
	root = Path(BUILT["folder"].name) / name
	shutil.copytree(HERE, root / "tools" / "pods", ignore=shutil.ignore_patterns("references", "__pycache__", "*.glb"))
	for shared in ("cache.py", "hidden.py", "islands.py", "shading.py"):
		shutil.copy(HERE.parent / shared, root / "tools")
	tools = root / "tools" / "pods"
	if change:
		facts = copy.deepcopy(FACTS)
		change(facts)
		(tools / "facts.json").write_text(json.dumps(facts))
	if edit:
		source = (tools / "build.py").read_text()
		if source.count(edit[0]) != 1:
			raise RuntimeError(f"{name}: the line to change is not in build.py once")
		(tools / "build.py").write_text(source.replace(*edit))
	glb, points = root / "m.glb", root / "m.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-t", "3", "-P", str(tools / "build.py"), "--",
		kind, str(glb), str(points), *options], capture_output=True, text=True)
	if run.returncode or "Traceback" in run.stdout + run.stderr:
		raise RuntimeError(f"{name}: exit {run.returncode}\n" + run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points, run.stdout


def sized(side):
	# A change of the pod's atlas and the pylon's to that many texels a side
	return lambda facts: [facts["layout"][name].__setitem__("value", side) for name in ("atlas", "sheet")]


def bakes(kind):
	# Where a painted build's bakes are kept
	return Path(BUILT["folder"].name) / f"{kind}.npz"


def setUpModule():
	# each with every part a closed solid (a draft that keeps the faces no view
	# can see); the left-handed pods and the pylon as they ship, painted; and
	# both twice at a smaller atlas, to compare
	BUILT["folder"] = tempfile.TemporaryDirectory()
	jobs = [((kind, "painted"), ("--bakes", str(bakes(kind))), None) for kind in PAINTED]
	jobs += [((kind, "whole"), ("--draft", "--whole"), None) for kind in KINDS] + [((kind, "drawn"), ("--draft",), None) for kind in KINDS]
	jobs += [((kind, how), (), sized(1024)) for kind in PAINTED for how in ("small", "again")]
	with ThreadPoolExecutor(2) as pool:
		for (key, *_), built in zip(jobs, pool.map(lambda job: build("-".join(job[0]), job[0][0], *job[1], change=job[2]), jobs)):
			BUILT[key] = built


def tearDownModule():
	BUILT["folder"].cleanup()


def winding(triangles, point):
	# How many times the closed surfaces wind round the point: 1 inside one
	# solid, 0 outside them all (the solid angle of every triangle, summed)
	a, b, c = (triangles[:, k] - point for k in range(3))
	la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
	top = np.einsum("ij,ij->i", a, np.cross(b, c))
	bottom = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
	return round(float(np.sum(2 * np.arctan2(top, bottom)) / (4 * math.pi)))


def parts(kind, how="whole", **drives):
	glb, points, _ = BUILT[kind, how]
	return verify.Model(glb).parts(verify.pose(json.loads(points.read_text()).get("joints", {}), drives))


def at(station, up, right):
	return np.array([CG - station, up, right]) * INCH


class Shape(unittest.TestCase):
	def test_the_checker_passes_each(self):
		for kind, how in [(kind, how) for kind in KINDS for how in ("whole", "drawn")] + [(kind, "painted") for kind in PAINTED]:
			rows = check.measure(kind, *map(str, BUILT[kind, how][:2]))
			self.assertEqual([r for r in rows if check.failed(r)], [], f"{kind} {how}")
			self.assertEqual(kind == "litening-pylon" or check.unaccounted(rows) == [], True)
			self.assertEqual(sum(r["fact"].endswith(".atlas") for r in rows), 3 if how == "painted" else 0)

	def test_each_part_is_solid_and_turned_outward(self):
		for kind in ("litening-left", "litening-right"):
			here, hand = parts(kind), check.HANDS[kind]
			for part, station, up, right, solid in (("body", 30, 2, 1, 1), ("body", 60, -5, 3, 1), ("body", 85, -4, -3 * hand, 1), ("body", 50, 8.3, 0, 0), ("body", 88, 0, 0, 0), ("body", 76, 0, 9.2 * hand, 0), ("body", 82, 0, 9.2 * hand, 1),   # the duct's passage, and what closes it
				("nose", 15, 0, 7, 1), ("nose", 15, 0, -6.5, 1), ("nose", 21, 3, 0, 1), ("nose", 8, 0, 0, 0), ("ball", 8, 0, 0, 1), ("ball", 8, 6, 2, 1), ("ball", 8, 0, 6.9, 0)):
				self.assertEqual(winding(here[part], at(station, up, right)), solid, f"{kind} {part} {station} {up} {right}")
		pylon = parts("litening-pylon")["pylon"]
		middle = json.loads(BUILT["litening-pylon", "whole"][1].read_text())["points"]["middle"]
		self.assertEqual(winding(pylon, np.array(middle)), 1)
		self.assertEqual(winding(pylon, at(CG, 0, 0)), 0)   # the pod's own place, under it

	def test_the_turret_turns_in_its_room(self):
		# none of its corners inside the nose section, at pitches all through
		# its travel, nor any of the nose section's inside the body at any roll
		pick = lambda tris, most: (lambda c: c[:: max(1, len(c) // most)])(np.unique(tris.reshape(-1, 3).round(6), axis=0))
		for pitch in (0, 45, 100, 160, LAYOUT["ball"]["stow"], LAYOUT["ball"]["high"]):
			here = parts("litening-left", pitch=pitch)
			self.assertEqual([p.tolist() for p in pick(here["ball"], 150) if winding(here["nose"], p)], [], f"pitch {pitch}")
		for roll in (-180, -84.5, 37, 120):
			here = parts("litening-left", roll=roll)
			self.assertEqual([p.tolist() for p in pick(here["nose"], 150) if winding(here["body"], p)], [], f"roll {roll}")

	def test_the_right_handed_pod_has_the_same_turret_and_its_duct_across(self):
		left, right = parts("litening-left"), parts("litening-right")
		for part in ("nose", "ball", "pane_laser", "pane_infrared"):
			np.testing.assert_array_equal(left[part], right[part], part)
		aft = lambda tris: (lambda v: v[v[:, 0] < (CG - 75) * INCH])(tris.reshape(-1, 3))
		np.testing.assert_allclose([aft(left["body"])[:, 2].min(), aft(left["body"])[:, 2].max()], [-aft(right["body"])[:, 2].max(), -aft(right["body"])[:, 2].min()], atol=1e-5)
		# and the door's latches with it: how far the body stands off its skin at each, on the duct's side and across
		for kind, here in (("litening-left", left), ("litening-right", right)):
			x, up, across = (here["body"].reshape(-1, 3) / INCH).T
			for side, least, most in ((check.HANDS[kind], 0.1, 0.3), (-check.HANDS[kind], 0, 0.02)):
				rolls = np.degrees(np.arctan2(up, across * side))
				for station in LAYOUT["latches"]["stations"]:
					stands = np.hypot(up, across)[(np.abs(CG - x - station) < 1) & (rolls > 28) & (rolls < 46)]
					reach = stands.max() - check.value(FACTS["litening"]["diameter"]) / 2 if len(stands) else 0
					self.assertTrue(least <= reach <= most, f"{kind} {station} {side}: {reach}")

	def test_the_turret_is_carried_by_the_nose_section(self):
		# rolled over, its laser looks out of the other side
		pane = lambda **drives: parts("litening-left", pitch=LAYOUT["ball"]["stow"], **drives)["pane_laser"].reshape(-1, 3).mean(0)
		over, upright = pane(roll=180), pane()
		np.testing.assert_allclose(over, upright * [1, -1, -1], atol=1e-6)


# Each size put wrong, on a draft built so, and the rows of the checker (which
# reads the true facts) that must fail for it, those alone
WRONG = {
	"litening-left": [
		({"litening.length": 87.3}, {"the nose's tip to the flat end"}),
		({"litening.diameter": 16.1}, {"the forward lug's top over the skin", "the forward lug's crossbar over the skin", "the aft lug's top over the skin", "the aft lug's crossbar over the skin", "the points file's mount on the skin between the lugs", "the points file's forward lug off its lug", "the points file's aft lug off its lug", "the points file's diameter"}),
		({"layout.tail.above": [[70.0, 8.04], [78.0, 8.04], [81.0, 7.92], [84.0, 7.72], [86.0, 7.42], [87.0, 7.02]], "layout.tail.below": [[70.0, 8.04], [72.0, 8.04], [74.0, 7.89], [78.0, 7.74], [81.0, 7.53], [84.0, 7.22], [86.0, 6.85], [87.0, 6.6]]}, {"the pod across its bare skin", "the forward lug's top over the skin", "the forward lug's crossbar over the skin", "the aft lug's top over the skin", "the aft lug's crossbar over the skin", "the points file's mount on the skin between the lugs", "the points file's forward lug off its lug", "the points file's aft lug off its lug", "the points file's diameter"}),
		({"litening.lugs.spacing": 14.1}, {"the lugs' centres apart"}),
		({"litening.lug.height": 1.65}, {"the forward lug's top over the skin", "the aft lug's top over the skin"}),
		({"litening.lug.width": 1.8}, {"the forward lug across", "the aft lug across"}),
		({"litening.lug.eye": 0.8}, {"the forward lug's eye across", "the aft lug's eye across"}),
		({"litening.lug.crossbar": 1.05}, {"the forward lug's crossbar over the skin", "the aft lug's crossbar over the skin"}),
		({"litening.lug.blade": 0.5}, {"the forward lug's bail across its crown", "the aft lug's bail across its crown"}),
		({"layout.lug": 33.4}, {"the forward lug aft of the nose's tip"}),
		({"layout.gravity": 40.4}, {"the origin aft of the nose's tip"}),
		({"layout.duct.outer": 9.9}, {"the duct's reach on its own side"}),
		({"layout.laser.across": -24.7}, {"the laser pane's flat at -15 degrees from its middle", "the laser pane's flat at -173.5 degrees from its middle", "the laser pane's way off its own, looking ahead", "the laser pane's reach from its middle"}),
		({"layout.infrared.up": -9.2}, {"the infrared pane's way off its own, looking ahead", "the infrared pane's reach from its middle"}),
		({"layout.laser.radius": 3.0}, {"the laser pane's reach from its middle", "the laser pane under the ball's own round there"}),
		({"layout.laser.flats": [[-15, 2.65], [-173.5, 2.61]]}, {"the laser pane's flat at -15 degrees from its middle"}),
		({"layout.infrared.radius": 3.58}, {"the infrared pane's reach from its middle", "the infrared pane under the ball's own round there"}),
		({"layout.ball.radius": 7.93}, {"the forward lug aft of the nose's tip", "the laser pane under the ball's own round there", "the infrared pane under the ball's own round there", "the ball across, over two", "the hollow's room round the ball, the least", "the points file's nose on the nose's tip"}),
		({"layout.ball.right": 6.3}, {"the right cheek clear of the ball"}),
		({"layout.ball.left": 5.3}, {"the left cheek clear of the ball"}),
		({"layout.cheeks.clear": 8.2}, {"the hollow's room round the ball, the least", "the nose section's fore edge over the top, its station"}),
		({"layout.cheeks.front": 1.0}, {"the nose section's fore edge over the top, its station"}),
		({"layout.joint.nose": 23.6}, {"the ring joint's fore side, its station"}),
		({"layout.joint.body": 24.0}, {"the ring joint's aft side, its station"}),
		({"layout.ball.stow": 40}, {"the laser pane's middle, stowed, seen from ahead", "the infrared pane's middle, stowed, seen from ahead"}),
		({"layout.ball.centre": 8.12}, {"the nose's tip to the flat end", "the forward lug aft of the nose's tip", "the points file's length", "the nose section's fore edge over the top, its station", "the ring joint's fore side, its station", "the ring joint's aft side, its station", "the points file's nose on the nose's tip", "the origin aft of the nose's tip", "the points file's origin aft of the nose's tip"}),
		({"layout.tail.below": [[70.0, 8.0], [72.0, 8.0], [74.0, 7.7], [78.0, 7.6], [81.0, 7.53], [84.0, 7.22], [86.0, 6.85], [87.0, 6.6]]}, {"the bare side's reach there"}),
		({"layout.tail.above": [[70.0, 8.0], [74.0, 7.7], [81.0, 7.6], [84.0, 7.5], [86.0, 7.42], [87.0, 7.02]], "layout.tail.below": [[70.0, 8.0], [72.0, 8.0], [74.0, 7.7], [78.0, 7.6], [81.0, 7.53], [84.0, 7.22], [86.0, 6.85], [87.0, 6.6]]}, {"the bare side's reach there"}),
	],
	"litening-pylon": [
		({"layout.pylon.ends": [426.9, 507.0]}, {"the pylon's fore end's station", "the points file's length"}),
		({"layout.pylon.ends": [426.7, 506.8]}, {"the pylon's aft end's station", "the points file's length"}),
		({"layout.pylon.face": [[48.0, 88.5], [53.2, 90.4], [52.6, 91.6]]}, {"its face over the pod's axis, -1.8 in to the right", "its face over the pod's axis, +0.0 in to the right", "its face over the pod's axis, +1.8 in to the right", "the least room beside the forward lug", "the least room beside the aft lug"}),
		({"layout.rack.pocket": [2.7, 2.2, 1.2, 3.0]}, {"the room over the forward lug", "the room over the aft lug"}),
		({"layout.rack.pocket": [2.7, 2.0, 1.2, 2.9]}, {"the least room beside the forward lug", "the least room beside the aft lug"}),
		({"layout.lug": 33.3}, {"the points file's mount on the pod's skin between its lugs"}),
		({"layout.top.pad": [1.1, 0.82, 0.35]}, {"the forward foot on the pod's pad", "the aft foot on the pod's pad"}),
		({"layout.top.pads": [25.0, 56.0]}, {"the forward foot on the pod's pad", "all but its feet clear of the pod's skin, the least"}),
		({"layout.top.pads": [27.0, 58.0]}, {"the aft foot on the pod's pad", "all but its feet clear of the pod's skin, the least"}),
		({"layout.rack.brace": [7.9, 13, 0.62, 0.26]}, {"the forward left brace on the pod's skin", "the forward right brace on the pod's skin", "the aft left brace on the pod's skin", "the aft right brace on the pod's skin"}),
		({"layout.top.connectors": [[62.5, 92.0], [66.5, 92.0]]}, {"the forward plug in the pod's connector"}),
		({"layout.top.connectors": [[63.8, 92.0], [68.0, 92.0]]}, {"the aft plug in the pod's connector"}),
		({"layout.pylon.sunk": 0.0}, {"how far its foot's lower edge is under the nacelle's skin, the least", "and its upper edge"}),
		({"layout.pylon.sunk": 0.3}, {"how far its foot's lower edge is under the nacelle's skin, the least", "and its upper edge", "and any of it, the most"}),
		({"layout.stations.4.roll": 21}, {"its face over the pod's axis, -1.8 in to the right", "its face over the pod's axis, +1.8 in to the right", "how far its foot's lower edge is under the nacelle's skin, the least", "and its upper edge", "and any of it, the most", "the points file's top of the pod on station 4", "the way its lugs point on station 4"}),
		({"layout.stations.4.station": 470.2}, {"the pylon's fore end's station", "the pylon's aft end's station", "the points file's top of the pod on station 4"}),
		({"layout.stations.5.waterline": 69.4}, {"the points file's top of the pod on station 5"}),
		({"layout.stations.5.roll": 1}, {"the points file's top of the pod on station 5", "the way its lugs point on station 5"}),
		({"layout.gravity": 40.4}, {"the points file's mount on the pod's skin between its lugs", "the points file's origin aft of the nose's tip"}),
	],
}

# The same of the points file, each place in it put wrong on the model as it ships
TURNED = {"the laser pane's way off its own, looking ahead", "the laser pane's reach from its middle", "the infrared pane's way off its own, looking ahead", "the infrared pane's reach from its middle", "the laser pane's flat at -15 degrees from its middle"}
MOVED = {
	"litening-left": [
		(lambda d: d["frame"]["origin"].update(station=40.4), {"the points file's origin aft of the nose's tip"}),
		(lambda d: d["points"].update(length=2.215), {"the points file's length"}),
		(lambda d: d["points"].update(diameter=0.408), {"the points file's diameter"}),
		(lambda d: d["points"].update(hand="right"), {"the points file's hand"}),
		(lambda d: d["points"].update(nose=[1.0221, 0, 0]), {"the points file's nose on the nose's tip"}),
		(lambda d: d["points"].update(tail=[-1.1887, 0.001, 0]), {"the points file's tail on the flat end"}),
		(lambda d: d["points"].update(gravity=[0, 0, 0.001]), {"the points file's gravity on the origin"}),
		(lambda d: d["points"].update(mount=[0, 0.2042, 0]), {"the points file's mount on the skin between the lugs"}),
		(lambda d: d["points"]["lugs"].__setitem__(0, [0.1788, 0.2032, 0]), {"the points file's forward lug off its lug"}),
		(lambda d: d["points"]["lugs"].__setitem__(1, [-0.1778, 0.2032, 0.001]), {"the points file's aft lug off its lug"}),
		(lambda d: d["joints"]["nose"].update(axis=[1, 0.01, 0]), {"the nose's axis off its own"}),
		(lambda d: d["joints"]["nose"].update(keys=[[-180, -math.pi], [0, 0], [90, 1.5], [180, math.pi]]), {"the nose's keys off their drive's degrees, the most"}),
		(lambda d: d["joints"]["ball"].update(axis=[0, 0.002, 1]), {"the ball's axis off its own"}),
		(lambda d: d["joints"]["ball"].update(keys=[[0, 0], [90, 1.5], [180, math.pi], [245, math.radians(245)]]), {"the ball's keys off their drive's degrees, the most"}),
		(lambda d: d["points"]["turret"].update(ahead=202), TURNED),
		(lambda d: d["points"]["turret"].update(ahead=60), TURNED | {"the laser pane's flat at -173.5 degrees from its middle", "the lines out of the laser pane something fixed blocks", "the lines out of the infrared pane something fixed blocks", "the laser pane under the ball's own round there", "the infrared pane under the ball's own round there"}),
	],
	"litening-pylon": [
		(lambda d: d["frame"]["origin"].update(station=40.4), {"the points file's origin aft of the nose's tip"}),
		(lambda d: d["points"].update(length=2.041), {"the points file's length"}),
		(lambda d: d["points"].update(middle=[0.08101, 0.22785, 0.13389]), {"the points file's middle midway between its ends, sides, top and foot"}),
		(lambda d: d["points"].update(mount=[0, 0.2042, 0]), {"the points file's mount on the pod's skin between its lugs"}),
		*((lambda d, n=n: d["points"]["stations"][n]["top"].__setitem__(0, 1), {f"the points file's top of the pod on station {n}"}) for n in ("4", "5")),
		*((lambda d, n=n: d["points"]["stations"][n].update(up=[0.01, 1, 0] if n == "5" else [0.01, 0.93969, 0.34202]), {f"the way its lugs point on station {n}"}) for n in ("4", "5")),
		*((lambda d, n=n: d["points"]["stations"][n].update(forward=[1, 0.01, 0]), {f"the way its nose points on station {n}"}) for n in ("4", "5")),
	],
}


def put(changes):
	# A change of facts by their paths: a cited entry's value, or a table's
	def change(facts):
		for path, wrong in changes.items():
			*way, last = path.split(".")
			table = facts
			for key in way:
				table = table[key]
			if isinstance(table[last], dict) and "value" in table[last]:
				table[last]["value"] = wrong
			else:
				table[last] = wrong
	return change


class Wrong(unittest.TestCase):
	def test_each_wrong_size_fails_its_own_rows(self):
		jobs = [(kind, changes, rows) for kind, cases in WRONG.items() for changes, rows in cases]
		with ThreadPoolExecutor(3) as pool:
			made = list(pool.map(lambda job: build(f"wrong-{job[0]}", jobs[job[0]][0], "--draft", change=put(jobs[job[0]][1])), enumerate(jobs)))
		reached = {kind: set() for kind in WRONG}
		for (kind, changes, rows), (glb, points, _) in zip(jobs, made):
			with self.subTest(kind=kind, **{k.replace(".", "_"): v for k, v in changes.items()}):
				self.assertEqual({r["what"] for r in check.measure(kind, str(glb), str(points)) if check.failed(r)}, rows)
			reached[kind] |= rows
		# and the points files put wrong, each place by itself
		for kind in WRONG:
			glb, points, _ = BUILT[kind, "drawn"]
			for spoil, rows in MOVED[kind]:
				document = json.loads(points.read_text())
				spoil(document)
				moved = points.with_name("moved.json")
				moved.write_text(json.dumps(document))
				with self.subTest(kind=kind, rows=sorted(rows)):
					self.assertEqual({r["what"] for r in check.measure(kind, str(glb), str(moved)) if check.failed(r)}, rows)
				reached[kind] |= rows
			# and no row is left that none of them fails
			self.assertEqual({r["what"] for r in check.measure(kind, str(glb), str(points))} - reached[kind], set(), kind)


class Painted(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.models = {}
		for kind in PAINTED:
			glb = BUILT[kind, "painted"][0]
			raw = glb.read_bytes()
			length = struct.unpack("<I", raw[12:16])[0]
			document, binary = json.loads(raw[20 : 20 + length]), raw[28 + length :]
			images = {}
			for image in document["images"]:
				view = document["bufferViews"][image["bufferView"]]
				start = view.get("byteOffset", 0)
				images[image["name"]] = Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB")
			model = verify.Model(glb)
			worlds = model.worlds()
			corners, uvs = [], []
			for i, world in worlds.items():
				node = model.nodes[i]
				for (tris, material), uv in zip(*((model.meshes[node["mesh"]], model.uvs[node["mesh"]]) if node["mesh"] is not None else ((), ()))):
					if material == "paint":
						corners.append(tris @ world[:3, :3].T + world[:3, 3])
						uvs.append(uv)
			cls.models[kind] = document, images, np.concatenate(corners), np.concatenate(uvs)

	def seen(self, kind, start, line):
		# the paint a look from `start` (metres) along `line` meets first
		_, images, corners, uvs = self.models[kind]
		line = np.array(line, float)
		a, e, f = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
		p = np.cross(line, f)
		det = np.einsum("ij,ij->i", e, p)
		with np.errstate(all="ignore"):
			u = np.einsum("ij,ij->i", start - a, p) / det
			q = np.cross(start - a, e)
			v = q @ line / det
			t = np.einsum("ij,ij->i", f, q) / det
			hit = np.flatnonzero((np.abs(det) > 1e-14) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0))
		k = hit[np.argmin(t[hit])]
		uv = uvs[k, 0] * (1 - u[k] - v[k]) + uvs[k, 1] * u[k] + uvs[k, 2] * v[k]
		return np.array(images["paint"].getpixel(tuple(int(c * s) % s for c, s in zip(uv, images["paint"].size))))

	def round(self, station, roll, kind="litening-left"):
		# straight in at the pod's body, `roll` up from the duct's side
		out = np.array([0.0, math.sin(math.radians(roll)), check.HANDS[kind] * math.cos(math.radians(roll))])
		return self.seen(kind, at(station, 0, 0) + out * 14 * INCH, -out)

	def close(self, got, want, message):
		# the same colour, as near as its grain and wear leave it, or as the
		# JPEG does: a few of its 255 steps, a large share of a dark one
		if np.abs(np.subtract(got, want)).max() <= 6:
			return
		got, want = paint.linear(got), paint.linear(np.array(want))
		np.testing.assert_allclose(got / got.sum(), want / want.sum(), atol=0.04, err_msg=f"{message}: {got} for {want}")
		self.assertLess(abs(got.sum() / want.sum() - 1), 0.15, f"{message}: {got} for {want}")

	def test_the_pods_paint_lies_where_the_photos_show_it(self):
		finishes = LAYOUT["finishes"]
		for station, roll, want, name in ((50, 200, "paint", "the bare side"), (50, 120, "paint", "the shoulder"), (29, 160, "paint", "ahead of the door"), (82, 200, "paint", "the tail"), (80, 0, "paint", "the duct"), (8, 90, "paint", "the ball"), (12.6, 95, "paint", "the nose section"),
			(35.1, 36, "cream", "a latch's plate"), (34.3, 34, "cream", "a latch's handle"), (44.55, 48, "metal", "a latch's strap"), (24.4, 1.4, "cream", "a bolt's pocket"), (27, 90, "cream", "the forward pad"), (56, 90, "cream", "the aft pad"), (33.2, 90, "lug", "the forward lug"), (47.2, 90, "lug", "the aft lug"),
			(61, 80, "pale", "the connectors' plate"), (60, -88, "paint", "the plate under it")):
			with self.subTest(name):
				self.close(self.round(station, roll), finishes[want], name)
		hand = check.HANDS["litening-left"]
		for up, across, want, name in ((-5, -2, "paint", "the end's face"), (0.4, 5.5, "black", "behind the slats"), (2, -2, "mesh", "the mesh")):
			with self.subTest(name):
				self.close(self.seen("litening-left", at(95, up, hand * across), (1, 0, 0)), finishes[want], name)
		# in through each pane, past its lenses, at what lies behind
		ball = LAYOUT["ball"]
		stow = math.radians(ball["stow"])
		optics = LAYOUT["optics"]
		looks = [("infrared", (3.0, 0.0), "dark"), ("infrared", (0.0, -3.0), "dark"), ("laser", (0.4, -2.3), "bench"), ("laser", (-1.2, -2.1), "bench")]
		# and at each thing on the laser's floor, where the photos have it
		looks += [("laser", (front, x, y), "lens") for x, y, _, front in optics["lenses"]] + [("laser", (optics["plate"][3], *optics["plate"][:2]), "lens")]
		looks += [("laser", (optics["bar"][4], optics["bar"][0], 0.0), "metal")] + [("laser", (front, x, y), "pale") for x, y, _, _, front in optics["cards"][:3]]
		for name, off, want in looks:
			window = LAYOUT[name]
			a, u = math.radians(window["across"]), math.radians(window["up"])
			way = np.array([math.cos(u) * math.cos(a), math.cos(u) * math.sin(a), math.sin(u)])
			right, high = np.array([-math.sin(a), math.cos(a), 0]), np.cross(way, [-math.sin(a), math.cos(a), 0])
			if len(off) == 3:   # a thing's place in the turret's frame, looked at along the pane's own way
				off = right @ off, high @ off
			self.assertLess(math.hypot(*off), window["radius"] - 0.1)
			ahead, across, up = way * math.sqrt(ball["radius"] ** 2 - window["radius"] ** 2) + right * off[0] + high * off[1]
			line = -np.array([way[0] * math.cos(stow) + way[2] * math.sin(stow), way[2] * math.cos(stow) - way[0] * math.sin(stow), way[1]])
			place = at(ball["centre"] - ahead * math.cos(stow) - up * math.sin(stow), up * math.cos(stow) - ahead * math.sin(stow), across)
			with self.subTest(name, off=off):
				self.close(self.seen("litening-left", place, line), finishes[want], f"behind the {name}'s pane at {off}")

	def test_the_latches_and_the_lettering_are_on_their_own_side_alone(self):
		coat = paint.linear(np.array(LAYOUT["finishes"]["paint"])).sum()
		(s0, s1, u0, u1) = LAYOUT["stencils"]["body"][0]["box"]
		looks = {side: [paint.linear(self.round(s, roll(u))).sum() / coat for s in np.linspace(s0, s1, 40) for u in np.linspace(u0, u1, 14)] for side, roll in (("own", lambda u: u), ("other", lambda u: 180 - u))}
		self.assertGreater(np.mean(np.abs(np.array(looks["own"]) - 1) > 0.3), 0.05)
		self.assertLess(np.mean(np.abs(np.array(looks["other"]) - 1) > 0.3), 0.02)
		for station in LAYOUT["latches"]["stations"]:
			self.close(self.round(station, 34), LAYOUT["finishes"]["cream"], f"the latch at {station}")
			self.close(self.round(station, 146), LAYOUT["finishes"]["paint"], f"across from the latch at {station}")

	def test_the_british_pod_is_the_left_handed_one_in_its_own_coat(self):
		one, other = (parts(kind, "painted") for kind in ("litening-left", "litening-british"))
		self.assertEqual(set(one), set(other))
		for name in one:
			np.testing.assert_array_equal(one[name], other[name], err_msg=name)
		kind, british = "litening-british", paint.worn(paint.plain(FACTS["layout"]), "litening-british")
		for station, roll, want, name in ((50, 200, "paint", "the bare side"), (82, 200, "paint", "the tail"), (8, 90, "paint", "the ball"), (35.1, 36, "cream", "a latch's plate"), (44.55, 48, "metal", "a latch's strap"), (33.2, 90, "lug", "the forward lug")):
			with self.subTest(name):
				self.close(self.round(station, roll, kind), british["finishes"][want], name)
		# the grounds of its labels, and its arrows, each on the side the photos have it
		labels = british["labels"]
		grounds = [marking for marking in labels["nose"] if "ground" in marking]
		self.assertEqual(len(grounds), 4)
		for marking in grounds:
			s0, s1, u0, u1 = marking["box"]
			for s in (s0 + 0.03, s1 - 0.03):   # clear of the line round the port label
				with self.subTest(marking["box"], station=s):
					self.close(self.round(s, 180 - (u0 + u1) / 2, kind), marking["ground"], f"a label at {s}")   # the nose section's rolls are counted from the pod's right, these from its left
		for arrow in labels["body"][:2]:   # painted thin: a tenth of the coat shows through
			want = 255 * paint.encoded(0.9 * paint.linear(arrow["tint"]) + 0.1 * paint.linear(british["finishes"]["paint"]))
			with self.subTest("arrow"):
				self.close(self.round(28.9, (arrow["polygon"][0][1] + arrow["polygon"][2][1]) / 2, kind), want, "an arrow's tail")

	def test_the_pylon_wears_the_jets_grey(self):
		middle = json.loads(BUILT["litening-pylon", "painted"][1].read_text())["points"]["middle"]
		self.close(self.seen("litening-pylon", np.array(middle) + [0, 0, 0.5], (0, 0, -1)), LAYOUT["finishes"]["jet"], "its outer side")

	def test_each_wears_one_paint_and_the_pod_its_two_panes(self):
		for kind, glass in (*((pod, {"pane_laser": "glass", "pane_infrared": "infrared"}) for pod in ("litening-left", "litening-british")), ("litening-pylon", {})):
			document, images, *_ = self.models[kind]
			materials = {m["name"]: m for m in document["materials"]}
			self.assertEqual(set(materials), {"paint", *glass.values()})
			worn = {n["name"]: [document["materials"][p["material"]]["name"] for p in document["meshes"][n["mesh"]]["primitives"]] for n in document["nodes"] if "mesh" in n}
			self.assertEqual(worn, {**{name: ["paint"] for name in (("pylon",) if kind == "litening-pylon" else ("body", "nose", "ball"))}, **{name: [m] for name, m in glass.items()}})
			for mesh in document["meshes"]:   # the packer looks for a place on the atlas in every part
				self.assertEqual([sorted(p["attributes"]) for p in mesh["primitives"]], [["NORMAL", "POSITION", "TEXCOORD_0"]], mesh["name"])
			for name, image in images.items():
				self.assertEqual(image.size, (LAYOUT["sheet" if kind == "litening-pylon" else "atlas"],) * 2, name)
			surface, painted = materials["paint"], materials["paint"]["pbrMetallicRoughness"]
			source = lambda slot: document["images"][document["textures"][slot["index"]]["source"]]["name"]
			self.assertEqual([source(painted["baseColorTexture"]), source(painted["metallicRoughnessTexture"]), source(surface["occlusionTexture"])], ["paint", "surface", "surface"])
			self.assertEqual([painted.get("metallicFactor", 1), painted.get("roughnessFactor", 1), surface["occlusionTexture"].get("strength", 1)], [1, 1, 1])
			# each pane's tint is what it lets through and its coat what it throws back, more than plain glass does
			for spec, name in (("laser", "glass"), ("infrared", "infrared")) if glass else ():
				pane, given = materials[name], LAYOUT["glass"][spec]
				np.testing.assert_allclose(pane["pbrMetallicRoughness"]["baseColorFactor"], [*given["tint"], 1], atol=1e-6)
				np.testing.assert_allclose(pane["extensions"]["KHR_materials_specular"]["specularColorFactor"], given["coat"], atol=1e-5)
				self.assertAlmostEqual(pane["extensions"]["KHR_materials_ior"]["ior"], LAYOUT["glass"]["index"], places=5)
				self.assertNotIn("alphaMode", pane)   # the game draws it as a tint over what lies behind

	def test_the_surface_holds_the_shade_and_each_finishes_shine(self):
		# texel by texel, by the bakes the painter worked from
		judged = 0
		for kind in PAINTED:
			images, kept = self.models[kind][1], np.load(bakes(kind))
			finish, shade = np.rint(kept["finish"][::-1]).astype(int), kept["shade"][::-1]   # rows from the top, as the images' are
			surface = np.asarray(images["surface"], float) / 255
			for number, name in enumerate(paint.finishes(paint.plain(FACTS["layout"])), 1):
				here = finish == number
				if here.sum() < 50:
					continue
				judged += 1
				np.testing.assert_allclose(np.median(surface[here], 0)[1:], paint.worn(paint.plain(FACTS["layout"]), kind)["surfaces"][name], atol=0.05, err_msg=name)
				np.testing.assert_allclose(np.median(np.abs(surface[here][:, 0] - shade[here])), 0, atol=0.03, err_msg=name)
		self.assertGreater(judged, 10)

	def test_every_texel_is_its_own_parts(self):
		# where a part's faces lie in the atlas, and in the margin round them,
		# the bakes are of that part and no other
		for kind in PAINTED:
			part = np.load(bakes(kind))["part"][::-1]   # rows from the top, as the model's UVs count them
			model = verify.Model(BUILT[kind, "painted"][0])
			nodes = [(n["name"], np.concatenate(model.uvs[n["mesh"]])) for n in model.nodes if n["mesh"] is not None and n["name"] in paint.PARTS]
			owners = np.repeat([paint.PARTS[name] for name, _ in nodes], [len(uvs) for _, uvs in nodes])
			held, _ = check.reached(np.concatenate([uvs for _, uvs in nodes]) * len(part), owners, len(part))
			self.assertEqual(set(np.unique(held[held > 0])), set(owners))
			self.assertLess(float((part != held)[held > 0].mean()), 0.0005, kind)

	def test_the_same_inputs_build_the_same_bytes(self):
		for kind in PAINTED:
			for a, b in zip(BUILT[kind, "small"][:2], BUILT[kind, "again"][:2]):
				self.assertEqual(a.read_bytes(), b.read_bytes(), f"{kind} {a.name}")


class Cache(unittest.TestCase):
	# The pylon at a 512-texel atlas, one build at a time on the cache the first
	# filled, each with a copy of its own

	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.kept = Path(cls.folder.name) / "kept"
		cls.first = cls.make("cache-first", folder=cls.kept)
		cls.plain = cls.make("cache-plain", folder=None)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	@classmethod
	def make(cls, name, change=None, edit=None, folder=""):
		def small(facts):
			sized(512)(facts)
			if change:
				change(facts["layout"])

		if folder == "":
			folder = Path(cls.folder.name) / name
			shutil.copytree(cls.kept, folder)
		glb, _, log = build(name, "litening-pylon", *(("--cache", str(folder)) if folder else ()), change=small, edit=edit)
		return glb.read_bytes(), re.findall(r"^bakes litening-pylon: (baked|from the cache)", log, re.M)

	def test_the_cache_changes_nothing(self):
		self.assertEqual(self.first[1], ["baked"])
		self.assertEqual(self.plain[1], ["baked"])
		self.assertEqual(self.first[0], self.plain[0])
		again, said = self.make("cache-again")
		self.assertEqual(said, ["from the cache"])
		self.assertEqual(again, self.first[0])

	def test_the_paint_alone_bakes_nothing_again(self):
		model, said = self.make("cache-painted", lambda f: f["finishes"]["jet"].__setitem__(0, 120))
		self.assertEqual(said, ["from the cache"])
		self.assertNotEqual(model, self.first[0])

	def test_whatever_the_bakes_come_from_bakes_again(self):
		cases = {
			"shape": {"change": lambda f: f["pylon"].__setitem__("round", 0.45)},
			"pieces": {"edit": ("PIECE = 16.0\n", "PIECE = 15.0\n")},
			"gap": {"edit": ("GAP = 5\n", "GAP = 6\n")},
			"least": {"edit": ("LEAST = 2.3\n", "LEAST = 2.4\n")},
			"tip": {"edit": ("TIP = 8\n", "TIP = 9\n")},
			"margin": {"edit": ("MARGIN = 16\n", "MARGIN = 12\n")},
			"density": {"edit": ('"lug": 0.8,', '"lug": 0.9,')},
			"samples": {"edit": ("SAMPLES = 32 ", "SAMPLES = 31 ")},
			"away": {"edit": ("AWAY = 3.0 ", "AWAY = 3.5 ")},
			"unwrap": {"edit": ("angle_limit=math.radians(60)", "angle_limit=math.radians( 60)")},
			"baked": {"edit": ("use_clear=True, margin=0", "use_clear= True, margin=0")},
			"spread": {"edit": ("constant_values=-1)", "constant_values= -1)")},
		}
		with ThreadPoolExecutor(3) as pool:
			jobs = {name: pool.submit(self.make, f"cache-{name}", **case) for name, case in cases.items()}
			self.assertEqual({name: job.result()[1] for name, job in jobs.items()}, {name: ["baked"] for name in cases})


if __name__ == "__main__":
	unittest.main()
