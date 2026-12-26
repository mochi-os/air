# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the rocket and the pod with Blender and tests what check.py does not:
# solids turned outward, the contact arms over their tubes, the paint where
# the model's own UVs show it, what the materials hold, the same bytes from
# the same inputs, and what the bakes' cache hangs on (on rockets at a
# smaller atlas).
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 1800 python3 -I test_build.py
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
LAYOUT = {kind: {k: check.value(v) for k, v in table.items()} for kind, table in FACTS["layout"].items()}
BUILT = {}


def build(name, kind, *options, change=None, edit=None):
	# One build, from its own copy of the tools: `change` alters its facts,
	# `edit` (old, new) its build.py. Its model, points file and log
	root = Path(BUILT["folder"].name) / name
	shutil.copytree(HERE, root / "tools" / "rockets", ignore=shutil.ignore_patterns("references", "__pycache__", "*.glb"))
	for shared in ("cache.py", "hidden.py", "islands.py", "shading.py"):
		shutil.copy(HERE.parent / shared, root / "tools")
	tools = root / "tools" / "rockets"
	if change:
		facts = copy.deepcopy(FACTS)
		change(facts["layout"][kind])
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


def bakes(kind):
	# Where a painted build's bakes are kept
	return Path(BUILT["folder"].name) / f"{kind}.npz"


def setUpModule():
	# both as they ship, painted, and again to compare; and both with every
	# part a closed solid (drafts that keep the faces no view can see)
	BUILT["folder"] = tempfile.TemporaryDirectory()
	ways = lambda kind: {"whole": ("--draft", "--whole"), "painted": ("--bakes", str(bakes(kind))), "again": ()}
	with ThreadPoolExecutor(2) as pool:   # one of each kind at a time: a pod's bakes take over 2 GB
		for built in pool.map(lambda kind: {(kind, how): build(f"{kind}-{how}", kind, *options) for how, options in ways(kind).items()}, LAYOUT):
			BUILT.update(built)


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


class Shape(unittest.TestCase):
	def model(self, kind, how="whole", **drives):
		glb, points, _ = BUILT[kind, how]
		document = json.loads(points.read_text())
		self.centre = document["frame"]["origin"]["station"]
		return verify.Model(glb).parts(verify.pose(document["joints"], drives)), document["points"]

	def at(self, station, across, up):
		return np.array([self.centre - station, up, across]) * INCH

	def test_the_checker_passes_both(self):
		for kind in LAYOUT:
			for how in ("whole", "painted"):
				rows = check.measure(kind, *BUILT[kind, how][:2])
				self.assertEqual([r for r in rows if check.failed(r)], [], f"{kind} {how}")
				self.assertEqual(check.unaccounted(kind, rows), [])
				self.assertEqual(sum(r["fact"].endswith(".atlas") for r in rows), 2 if how == "painted" else 0)

	def test_the_rocket_is_solid_and_turned_outward(self):
		parts, _ = self.model("hydra70", open=1.0)
		for station in (1.0, 5.0, 14.0, 40.0, 50.2):
			self.assertEqual(winding(parts["body"], self.at(station, 0.3, 0.2)), 1, station)
			self.assertEqual(winding(parts["body"], self.at(station, 1.5, 0.2)), 0, station)
		# its nozzle is open behind, down to its throat
		self.assertEqual(winding(parts["body"], self.at(54.5, 0, 0)), 0)
		self.assertEqual(winding(parts["body"], self.at(51.0, 0.1, 0)), 1)
		for name in ("fin_1", "fin_2", "fin_3"):
			fin = parts[name]
			middle = fin.reshape(-1, 3)
			middle = middle[np.argmax(np.hypot(middle[:, 1], middle[:, 2]))]   # the open fin's tip
			self.assertGreater(np.hypot(*middle[1:]), 3.0 * INCH, name)
			self.assertEqual(max(winding(fin, middle * [1, k, k] + [dx, 0, 0]) for k in (0.995, 0.99, 0.985) for dx in (-0.005, 0.005)), 1, name)

	def test_the_nozzles_mouth_is_lobed_and_its_foil_pressed_into_it(self):
		parts, points = self.model("hydra70", hung=1.0)
		mouth, exit = LAYOUT["hydra70"]["mouth"], LAYOUT["hydra70"]["exit"]
		tail = self.centre - points["tail"][0] / INCH
		aft, face, floor, deep = (self.at(tail + d, 0, 0)[0] for d in (0.05, -0.03, 0.03 - exit["dent"], -0.03 - exit["dent"]))
		between = (mouth["land"] + mouth["crest"]) / 2
		past = mouth["land"] - (mouth["land"] - exit["throat"]) * (exit["run"] + 0.1) / exit["depth"] + 0.08   # just outside the bore ahead of its flutes
		for k in range(mouth["lobes"]):
			land = math.radians(mouth["roll"] + 360 * k / mouth["lobes"])
			lobe = land + math.pi / mouth["lobes"]
			for bearing, solid in ((land, 1), (lobe, 0)):
				line = np.array([math.cos(bearing), math.sin(bearing)])   # up, right
				up, across = line * between
				self.assertEqual(winding(parts["body"], self.at(tail - 0.02, across, up)), solid, f"lobe {k}")
				up, across = line * past
				self.assertEqual(winding(parts["body"], self.at(tail - exit["run"] - 0.1, across, up)), 1, f"past flute {k}")
				# the foil's two faces: lying on the nozzle's end over a land,
				# pressed off it in a lobe, and level at their floor further in
				self.assertEqual(check.crossings(parts["seal"], line * between * INCH, aft, face), 2 * solid, f"foil over {k}")
				self.assertEqual([check.crossings(parts["seal"], line * mouth["land"] * 0.7 * INCH, a, b) for a, b in ((aft, face), (floor, deep))], [0, 2], f"foil in {k}")

	def test_the_pod_is_solid_round_its_open_tubes(self):
		parts, points = self.model("lau61")
		body = parts["body"]
		tubes = np.array([t["place"][1:] for t in points["tubes"]])   # up, right
		for up, across in tubes / INCH:
			for station in (0.2, 5.0, 30.0, 56.5):
				self.assertEqual(winding(body, self.at(station, across, up)), 0)
		pitch = LAYOUT["lau61"]["tubes"]["pitch"]
		self.assertEqual(winding(body, self.at(30.0, pitch / 2, pitch / 2 / math.sqrt(3))), 1)   # between three tubes
		self.assertEqual(winding(body, self.at(30.0, 0.0, 7.9)), 1)
		self.assertEqual(winding(body, self.at(30.0, 0.0, 8.2)), 0)

	def test_every_tube_has_its_contact_arm_over_it(self):
		parts, points = self.model("lau61")
		numbers = [n for row in LAYOUT["lau61"]["tubes"]["numbers"] for n in row]
		bearings = [b for row in LAYOUT["lau61"]["arms"]["pivots"] for b in reversed(row)]   # rows from the pod's left, the numbers' from its right
		places = {t["number"]: np.array(t["place"][1:]) for t in points["tubes"]}
		self.assertEqual(len(bearings), 19)
		for number, bearing in zip(numbers, bearings):
			# across the round's middle, from its pivot and no further
			seen = [check.crossings(parts["body"], places[number] + np.array([math.sin(a), math.cos(a)]) * 0.7 * INCH, self.at(61, 0, 0)[0], self.at(58.7, 0, 0)[0]) for a in np.radians([bearing, bearing + 90, bearing + 180, bearing + 270])]
			self.assertEqual([s > 0 for s in seen], [True, False, False, False], f"tube {number}")


class Painted(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.models = {}
		for kind in LAYOUT:
			glb, points, _ = BUILT[kind, "painted"]
			raw = glb.read_bytes()
			length = struct.unpack("<I", raw[12:16])[0]
			document, binary = json.loads(raw[20 : 20 + length]), raw[28 + length :]
			images = {}
			for image in document["images"]:
				view = document["bufferViews"][image["bufferView"]]
				start = view.get("byteOffset", 0)
				images[image["name"]] = Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB")
			model = verify.Model(glb)
			node = next(n for n in model.nodes if n["name"] == "body")
			moved = node["local"][:3, 3]
			corners = np.concatenate([t for t, _ in model.meshes[node["mesh"]]]) + moved
			cls.models[kind] = document, images, corners, np.concatenate(model.uvs[node["mesh"]]), json.loads(points.read_text())["frame"]["origin"]["station"]

	def seen(self, kind, station, roll, off, way=None):
		# the paint a look from `off` inches off the axis meets first: straight
		# in at the body, or, `way`, along it (1: aft, from ahead; -1: forward)
		_, images, corners, uvs, centre = self.models[kind]
		out = np.array([0.0, math.cos(math.radians(roll)), math.sin(math.radians(roll))])
		start = (np.array([centre - station, 0, 0]) + out * off) * INCH
		line = -out if way is None else np.array([-float(way), 0, 0])
		a, e, f = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
		p = np.cross(line, f)
		det = np.einsum("ij,ij->i", e, p)
		with np.errstate(divide="ignore", invalid="ignore"):
			u = np.einsum("ij,ij->i", start - a, p) / det
			q = np.cross(start - a, e)
			v = q @ line / det
			t = np.einsum("ij,ij->i", f, q) / det
		hit = np.flatnonzero((np.abs(det) > 1e-14) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0))
		k = hit[np.argmin(t[hit])]
		uv = uvs[k, 0] * (1 - u[k] - v[k]) + uvs[k, 1] * u[k] + uvs[k, 2] * v[k]
		picture = images["paint"]
		return np.array(picture.getpixel(tuple(int(c * s) % s for c, s in zip(uv, picture.size))))

	def close(self, got, want, message):
		# the same colour, as near as its grain and wear leave it, however deep
		# in the shade it lies: that is the surface map's
		got, want = paint.linear(got), paint.linear(want)
		np.testing.assert_allclose(got / got.sum(), want / want.sum(), atol=0.04, err_msg=f"{message}: {got} for {want}")
		self.assertLess(abs(got.sum() / want.sum() - 1), 0.15, f"{message}: {got} for {want}")

	def test_the_rockets_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["hydra70"]
		finishes = lay["finishes"]
		for roll in (45, 180, 315):   # clear of the lettering
			for station, want, name in ((2.0, finishes["fuze"], "the fuze"), (4.0, lay["yellowed"], "the yellow band"), (7.5, finishes["paint"], "the warhead"), (15.6, finishes["white"], "the motor's neck"),
				(16.8, lay["brown"], "the brown band"), (21.0, finishes["white"], "the motor"), (54.5, finishes["metal"], "the nozzle's rim"), (54.9, finishes["gold"], "the nozzle's lip")):
				self.close(self.seen("hydra70", station, roll, 3.0), want, f"{name} at roll {roll}")

	def test_the_pods_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["lau61"]
		finishes = lay["finishes"]
		for roll in (30, 90, 180, 262):
			self.close(self.seen("lau61", 22.0, roll, 12.0), finishes["paint"], f"the skin at roll {roll}")
		for station in (0.9, 58.9):   # between two bayonet slots
			self.close(self.seen("lau61", station, 305.5, 12.0), finishes["metal"], f"the ring at {station}")
		self.close(self.seen("lau61", -5.0, 75, 7.2, way=1), finishes["dark"], "the front bulkhead")
		self.close(self.seen("lau61", 65.0, 55, 6.9, way=-1), finishes["pale"], "the aft bulkhead")

	def test_the_lettering_is_on_the_left_alone(self):
		stencil = LAYOUT["lau61"]["stencils"][0]
		(s0, s1), (a0, a1) = stencil["station"], stencil["arc"]
		coat = paint.linear(LAYOUT["lau61"]["finishes"]["paint"]).sum()
		dark = {}
		for side in ("left", "right"):
			looks = [self.seen("lau61", s, 270 + math.degrees(a / 8) if side == "left" else 90 - math.degrees(a / 8), 12.0) for s in np.linspace(s0, s1, 40) for a in np.linspace(a0, a1, 24)]
			dark[side] = float(np.mean([paint.linear(c).sum() < 0.6 * coat for c in looks]))
		self.assertGreater(dark["left"], 0.05)
		self.assertLess(dark["right"], 0.005)

	def test_each_wears_one_material_with_a_surface_of_its_own(self):
		for kind, normal in (("hydra70", False), ("lau61", True)):
			document, images, *_ = self.models[kind]
			materials = {m["name"]: m for m in document["materials"]}
			self.assertEqual(set(materials), {"paint"})
			self.assertEqual(set(images), {"paint", "surface", "bumps"} if normal else {"paint", "surface"})
			for image in images.values():
				self.assertEqual(image.size, (LAYOUT[kind]["atlas"],) * 2)
			# its colour from one image; its shade, roughness and metalness from
			# another alone, none of them scaled
			surface, painted = materials["paint"], materials["paint"]["pbrMetallicRoughness"]
			source = lambda slot: document["images"][document["textures"][slot["index"]]["source"]]["name"]
			self.assertEqual([source(painted["baseColorTexture"]), source(painted["metallicRoughnessTexture"]), source(surface["occlusionTexture"])], ["paint", "surface", "surface"])
			self.assertEqual([painted.get("metallicFactor", 1), painted.get("roughnessFactor", 1), surface["occlusionTexture"].get("strength", 1)], [1, 1, 1])
			self.assertEqual("normalTexture" in surface, normal)
			self.assertEqual([len(mesh["primitives"]) for mesh in document["meshes"]], [1] * len(document["meshes"]))   # a call to each node

	def test_the_surface_holds_the_shade_and_each_finishes_shine(self):
		# texel by texel, by the bakes the painter worked from; and the colour is
		# as light where the shade is deep as in the open
		judged = set()
		for kind in LAYOUT:
			images = self.models[kind][1]
			kept, lay = np.load(bakes(kind)), LAYOUT[kind]
			finish, shade = np.rint(kept["finish"][::-1]).astype(int), kept["shade"][::-1]   # rows from the top, as the images' are
			surface, colour = np.asarray(images["surface"], float) / 255, paint.linear(np.asarray(images["paint"], float)).sum(-1)
			for number, name in enumerate(paint.finishes(lay), 1):
				here = finish == number
				self.assertGreater(here.sum(), 50, name)
				np.testing.assert_allclose(np.median(surface[here], 0)[1:], lay["surfaces"][name], atol=0.05, err_msg=name)
				np.testing.assert_allclose(np.median(np.abs(surface[here][:, 0] - (1 if name == "bore" else shade[here]))), 0, atol=0.03, err_msg=name)
				deep, open_ = here & (shade < 0.5), here & (shade > 0.85)
				if name != "bore" and min(deep.sum(), open_.sum()) > 3000:
					self.assertAlmostEqual(np.median(colour[deep]) / np.median(colour[open_]), 1, delta=0.12, msg=name)
					judged.add((kind, name))
		self.assertIn(("lau61", "paint"), judged)
		self.assertGreater(len(judged), 3)

	def test_every_texel_is_its_own_parts(self):
		# where a part's faces lie in the atlas, and in the margin round them,
		# the bakes are of that part and no other
		for kind in LAYOUT:
			part = np.load(bakes(kind))["part"][::-1]   # rows from the top, as the model's UVs count them
			model = verify.Model(BUILT[kind, "painted"][0])
			nodes = [(n["name"], np.concatenate(model.uvs[n["mesh"]])) for n in model.nodes if n["mesh"] is not None]
			owners = np.repeat([paint.PARTS[name] for name, _ in nodes], [len(uvs) for _, uvs in nodes])
			held, _ = check.reached(np.concatenate([uvs for _, uvs in nodes]) * len(part), owners, len(part))
			self.assertEqual(set(np.unique(held[held > 0])), set(owners))
			self.assertLess(float((part != held)[held > 0].mean()), 0.0005, kind)

	def test_the_same_inputs_build_the_same_bytes(self):
		for kind in LAYOUT:
			for a, b in zip(BUILT[kind, "painted"][:2], BUILT[kind, "again"][:2]):
				self.assertEqual(a.read_bytes(), b.read_bytes(), f"{kind} {a.name}")


class Cache(unittest.TestCase):
	# Rockets at a 512-texel atlas, one build at a time on the cache the first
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
		def small(layout):
			layout["atlas"] = {"value": 512} if isinstance(layout["atlas"], dict) else 512
			if change:
				change(layout)

		if folder == "":
			folder = Path(cls.folder.name) / name
			shutil.copytree(cls.kept, folder)
		glb, _, log = build(name, "hydra70", *(("--cache", str(folder)) if folder else ()), change=small, edit=edit)
		return glb.read_bytes(), re.findall(r"^bakes hydra70: (baked|from the cache)", log, re.M)

	def test_the_cache_changes_nothing(self):
		self.assertEqual(self.first[1], ["baked"])
		self.assertEqual(self.plain[1], ["baked"])
		self.assertEqual(self.first[0], self.plain[0])
		again, said = self.make("cache-again")
		self.assertEqual(said, ["from the cache"])
		self.assertEqual(again, self.first[0])

	def test_the_paint_alone_bakes_nothing_again(self):
		model, said = self.make("cache-painted", lambda f: check.value(f["brown"]).__setitem__(0, 90))
		self.assertEqual(said, ["from the cache"])
		self.assertNotEqual(model, self.first[0])

	def test_whatever_the_bakes_come_from_bakes_again(self):
		cases = {
			"shape": {"change": lambda f: check.value(f["ogive"])[2].__setitem__(1, 1.11)},
			"pieces": {"edit": ("PIECE = 30.0\n", "PIECE = 25.0\n")},
			"gap": {"edit": ("GAP = 5\n", "GAP = 6\n")},
			"least": {"edit": ("LEAST = 2.3\n", "LEAST = 2.4\n")},
			"margin": {"edit": ("MARGIN = 16\n", "MARGIN = 12\n")},
			"density": {"edit": ('"tape": 0.7}', '"tape": 0.8}')},
			"unwrap": {"edit": ("angle_limit=math.radians(60)", "angle_limit=math.radians( 60)")},
			"packed": {"edit": ("for _ in range(6):", "for _ in range(7):")},
			"stretched": {"edit": ("least * 1.1 / thin", "least * 1.11 / thin")},
			"baked": {"edit": ("use_clear=True, margin=0", "use_clear= True, margin=0")},
			"spread": {"edit": ("constant_values=-1)", "constant_values= -1)")},
			"bakes": {"edit": ("scene.cycles.samples = 1", "scene.cycles.samples = 2")},
			"samples": {"edit": ("SAMPLES = 32", "SAMPLES = 31")},
		}
		with ThreadPoolExecutor(3) as pool:
			jobs = {name: pool.submit(self.make, f"cache-{name}", **case) for name, case in cases.items()}
			self.assertEqual({name: job.result()[1] for name, job in jobs.items()}, {name: ["baked"] for name in cases})


if __name__ == "__main__":
	unittest.main()
