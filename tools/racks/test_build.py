# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the racks with Blender and tests what check.py does not: solids turned
# outward, its openings open, every piece held by another, one ejector unit
# the other turned round, the paint where the model's own UVs show it, what
# the materials hold, the same bytes from the same inputs, and what the bakes'
# cache hangs on (at a smaller atlas).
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
KIND, SMART = "bru33", "bru55"
FACTS = json.loads((HERE / "facts.json").read_text())


def layout(kind):
	return {k: check.value(v) for k, v in paint.kind(FACTS["layout"], kind).items()}


LAYOUT = layout(KIND)   # and the smart rack's, but for what it adds
UNIT = {k: check.value(v) for k, v in LAYOUT["unit"].items()}
CANT = math.radians(check.value(FACTS[KIND]["cant"]))
FEET = [UNIT["hook"] - UNIT["feet"], UNIT["hook"] + UNIT["feet"]]
CENTRE = np.array([-0.5, 0.0, (UNIT["corner"][1] - max(d for _, d in UNIT["plate"])) / 2])   # half way down from the crown to the plates' feet
BUILT = {}


def build(name, *options, change=None, edit=None, kind=KIND):
	# One build, from its own copy of the tools: `change` alters its facts,
	# `edit` (old, new) its build.py. Its model, points file and log
	root = Path(BUILT["folder"].name) / name
	shutil.copytree(HERE, root / "tools" / "racks", ignore=shutil.ignore_patterns("references", "__pycache__", "*.glb"))
	for shared in ("cache.py", "hidden.py", "islands.py", "shading.py"):
		shutil.copy(HERE.parent / shared, root / "tools")
	tools = root / "tools" / "racks"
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


def setUpModule():
	# each rack as it ships, painted, the first again to compare; and with every
	# part a closed solid (a draft that keeps the faces no view can see)
	BUILT["folder"] = tempfile.TemporaryDirectory()
	BUILT["bakes"] = {kind: Path(BUILT["folder"].name) / f"bakes-{kind}.npz" for kind in (KIND, SMART)}
	with ThreadPoolExecutor(2) as pool:
		jobs = {(kind, how): pool.submit(build, f"{how}-{kind}", *options, kind=kind) for kind in (KIND, SMART) for how, options in {"painted": ("--bakes", str(BUILT["bakes"][kind])), "again": (), "whole": ("--draft", "--whole")}.items() if (kind, how) != (SMART, "again")}
		BUILT.update({how: job.result() for how, job in jobs.items()})


def tearDownModule():
	BUILT["folder"].cleanup()


def at(x, y, z):
	# the model's axes of a place in the build's inches (x forward and y to
	# port from midway between the lugs, z up from the crown)
	x, y, z = np.array([x, y, z], float) - CENTRE
	return np.array([x, z, -y]) * INCH


def on(side, v, d, p=0.0):
	# and of a place on an ejector unit (side 1 port, -1 starboard)
	out, up = UNIT["corner"]
	return at(-side * v, side * (out + p * math.cos(CANT) + d * math.sin(CANT)), up + p * math.sin(CANT) - d * math.cos(CANT))


def angles(triangles, point):
	# each triangle's solid angle from a point, as a share of the whole round:
	# a closed solid's sum to 1 inside it and 0 outside
	a, b, c = (triangles[:, k] - point for k in range(3))
	la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
	top = np.einsum("ij,ij->i", a, np.cross(b, c))
	bottom = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
	return 2 * np.arctan2(top, bottom) / (4 * math.pi)


def solids(triangles):
	# which closed piece each triangle lies in: those that share an edge
	_, corner = np.unique(np.round(triangles.reshape(-1, 3), 6), axis=0, return_inverse=True)
	corner = corner.reshape(-1, 3)
	edges = np.sort(np.concatenate([corner[:, [0, 1]], corner[:, [1, 2]], corner[:, [2, 0]]]), axis=1)
	face = np.tile(np.arange(len(corner)), 3)
	order = np.lexsort(edges.T)
	same = (edges[order][1:] == edges[order][:-1]).all(1)
	owner = np.arange(len(corner))

	def root(i):
		while owner[i] != i:
			owner[i] = owner[owner[i]]
			i = owner[i]
		return i

	for i, j in zip(face[order][1:][same], face[order][:-1][same]):
		owner[root(i)] = root(j)
	return np.unique([root(i) for i in range(len(corner))], return_inverse=True)[1]


class Shape(unittest.TestCase):
	kind = KIND

	@classmethod
	def setUpClass(cls):
		glb, points, _ = BUILT[cls.kind, "whole"]
		cls.document = json.loads(points.read_text())
		cls.model = verify.Model(glb)
		cls.body = cls.model.parts(verify.pose(cls.document["joints"], {}))["body"]

	def solid(self, place):
		return round(float(angles(self.body, place).sum()))

	def test_the_checker_passes_it(self):
		for how in ("whole", "painted"):
			rows = check.measure(self.kind, *BUILT[self.kind, how][:2])
			if how == "whole":   # the faces it alone keeps, which nobody sees, lie on others
				rows = [r for r in rows if r["fact"] != "layers"]
			self.assertEqual([r for r in rows if check.failed(r)], [], how)
			self.assertEqual(check.unaccounted(self.kind, rows), [])
			self.assertEqual(sum(r["fact"].endswith(".atlas") for r in rows), 2 if how == "painted" else 0)

	def test_its_parts_are_solid_and_turned_outward(self):
		ear = LAYOUT["handling"]
		held = {"the strongback": at(4, 2, -2), "the nose": at(26, 0, -2), "the nose's tip": at(34, 0.6, -0.8), "the tail": at(-24, 1, -2), "a lug": at(15, 0.9, 1.0), "the lug's collar": at(15, 1.4, 0.1), "the hanger's foot": at(LAYOUT["hanger"]["at"], 0, LAYOUT["hanger"]["foot"] + 0.12)}
		for side, name in ((1, "port"), (-1, "starboard")):
			held.update({f"the {name} wall": at(3, side * LAYOUT["wall"]["at"], LAYOUT["wall"]["foot"] + 0.2), f"the {name} cheek of the beam": at(3, side * (LAYOUT["beam"]["half"] - 0.03), LAYOUT["beam"]["foot"] + 0.03), f"the {name} inner plate": on(side, 1, 5.7, -UNIT["wide"] + 0.15),
				f"the {name} unit": on(side, 3, 2, -2), f"the {name} unit's plate": on(side, 1, 5.7, -0.16), f"the {name} end cap": on(side, -side * 0 + (16 if side > 0 else -16), 2.5, -2),
				f"the {name} shoulder": on(side, -14.6 if side > 0 else 14.6, 2.5, -1.5), f"the {name} ear": at(ear["at"][0], side * ear["at"][1], np.interp(ear["at"][1], *zip(*LAYOUT["crown"])) + 0.3)})
		for name, place in held.items():
			self.assertGreaterEqual(self.solid(place), 1, name)

	def test_its_openings_are_open(self):
		clear = {"over the crown": at(5, 2, 0.4), "under the belly": at(-6, 2, LAYOUT["belly"] - 0.3), "beside the beam": at(6, -1, LAYOUT["beam"]["foot"] + 0.3), "ahead of the nose": at(35.3, 0, -1.8), "behind the tail": at(-35.8, 0, -2)}
		for x in (15, -15):
			clear[f"the eye of the lug at {x}"] = at(x, 0, 0.95)
		ear = LAYOUT["handling"]
		crown = np.interp(ear["at"][1], *zip(*LAYOUT["crown"]))
		hanger = LAYOUT["hanger"]
		clear["the hanger's hole"] = at(hanger["at"], 0, hanger["hole"][0])
		tubes, wall = UNIT["tubes"], LAYOUT["wall"]
		mouth = (wall["at"] - UNIT["corner"][0] - tubes["d"] * math.sin(CANT)) / math.cos(CANT)
		for side, name in ((1, "port"), (-1, "starboard")):
			clear[f"the {name} ear's hole"] = at(ear["at"][0], side * ear["at"][1], crown + ear["tall"] - ear["crown"])
			clear[f"where the {name} store hangs"] = on(side, UNIT["hook"], UNIT["top"] + 2, -UNIT["middle"])
			clear[f"out from the {name} plate"] = on(side, 0, 2, 1.5)
			for v in tubes["at"]:
				clear[f"the {name} cross tube at {v}, at its mouth"] = on(side, v, tubes["d"], mouth)
				clear[f"the {name} cross tube at {v}, far in"] = on(side, v, tubes["d"], mouth + 1.2)
			clear[f"between the {name} wall and unit"] = on(side, 0, 5.4, mouth + 1.0)
		for name, place in clear.items():
			self.assertEqual(self.solid(place), 0, name)

	def test_every_piece_is_held_by_another(self):
		# each closed piece runs into its neighbours, and by them all are one
		pieces = solids(self.body)
		count = pieces.max() + 1
		self.assertGreater(count, 200)
		order = np.argsort(pieces, kind="stable")
		groups = np.split(order, np.flatnonzero(np.diff(pieces[order])) + 1)
		size = [len(g) for g in groups]
		owner = list(range(count))

		def root(i):
			while owner[i] != i:
				i = owner[i]
			return i

		low, high = (np.array([edge(self.body[g].reshape(-1, 3), 0) for g in groups]) for edge in (np.min, np.max))
		for i in range(count):
			corners = np.unique(np.round(self.body[groups[i]].reshape(-1, 3), 6), axis=0)
			spots = np.concatenate([[corners.mean(0)], corners])
			# only a piece whose box one of its corners lies in can hold it
			for j in np.flatnonzero(((low <= high[i]) & (high >= low[i])).all(1)):
				if root(j) == root(i):
					continue
				inside = spots[((low[j] <= spots) & (spots <= high[j])).all(1)]
				if any(angles(self.body[groups[j]], spot).sum() > 0.6 for spot in inside):
					owner[root(j)] = root(i)
		whole = root(max(range(count), key=size.__getitem__))
		self.assertEqual([np.round(self.body[groups[i]].mean((0, 1)) / INCH, 1).tolist() for i in range(count) if root(i) != whole], [])

	def test_one_unit_is_the_other_turned_round(self):
		# all that stands on their outer plates, between the fairings
		held = []
		for side in (1, -1):
			corners = np.unique(np.round(self.body.reshape(-1, 3), 6), axis=0) / INCH
			x, y, z = corners[:, 0] + CENTRE[0], -corners[:, 2], corners[:, 1] + CENTRE[2]
			v, d, p = paint.plated({"unit": UNIT}, CANT, x, y, z)
			mine = (y * side > 8) & (np.abs(v) < 12) & (p > -0.4) & (p < 0.9)
			held.append(np.round(np.stack([v, d, p], -1)[mine], 2))
		self.assertGreater(len(held[0]), 1000)
		self.assertEqual(len(held[0]), len(held[1]))
		near = [np.abs(held[1] - q).max(1).min() for q in held[0][::7]]
		self.assertLess(max(near), 0.07)   # the splined knobs' teeth start elsewhere on each

	def test_the_pads_and_pistons_ride_their_own_sides_drive(self):
		rest, one = (self.model.parts(verify.pose(self.document["joints"], drives)) for drives in ({}, {"braces.left": 0.3}))
		slid = {name: float(np.abs(one[name] - rest[name]).max()) / INCH for name in rest}
		self.assertGreater(slid["brace_left"], 0.3)
		self.assertAlmostEqual(slid["piston_left"], (UNIT["piston"]["end"] - UNIT["top"]) * math.cos(CANT), 2)   # the most along one axis: up
		self.assertEqual({n: s for n, s in slid.items() if not n.endswith("_left")}, {"body": 0.0, "brace_right": 0.0, "piston_right": 0.0})

	def test_the_pistons_stand_down_empty_and_never_leave_their_hubs(self):
		piston, foot = UNIT["piston"], UNIT["arm"]["foot"][0][1]
		for drive, end in ((0.0, piston["end"]), (0.254, UNIT["top"]), (0.4064, UNIT["top"])):
			parts = self.model.parts(verify.pose(self.document["joints"], {"braces.left": drive, "braces.right": drive}))
			for side, name in ((1, "piston_left"), (-1, "piston_right")):
				for v in FEET:
					solid = lambda d: round(float(angles(parts[name], on(side, v, d, -UNIT["middle"])).sum()))   # noqa: E731
					rise = piston["end"] - end
					self.assertGreaterEqual(solid(end - 0.2), 1, (name, v, drive))
					self.assertEqual(solid(end + 0.05), 0, (name, v, drive))
					# its upper end is up inside the hub, whichever way it stands
					self.assertGreaterEqual(solid(foot - rise - 0.02), 1, (name, v, drive))
					self.assertGreaterEqual(self.solid(on(side, v, foot - rise - 0.02, -UNIT["middle"])), 1, (name, v, drive))


class SmartShape(Shape):
	# The BRU-55, by all of the same and what it adds
	kind = SMART

	def test_its_plugs_stand_open_over_a_hung_bombs_connector(self):
		# the GBU-38's own facts: its lugs' line at the seat, its connector aft of
		# its middle, how wide it is and how high its top stands
		facts = json.loads((HERE.parent / "bombs" / "facts.json").read_text())
		tail, case = facts["layout"]["gbu38"]["fin"]["value"]["tail"]["connector"], facts["gbu38"]
		reach = check.value(FACTS[SMART]["connector"]) + check.value(FACTS[KIND]["hooks"]["spacing"]) / 2
		self.assertAlmostEqual(reach, check.value(case["connector"]) + 7, 2)
		top = UNIT["top"] + 5.375 - tail["top"]   # its connector's top, down from the plate's
		for side, name in ((1, "port"), (-1, "starboard")):
			v = UNIT["hook"] + side * reach
			spot = lambda out, d, turn: on(side, v + out * math.cos(turn), d, -UNIT["middle"] + out * math.sin(turn))   # noqa: E731
			for turn in np.linspace(0, 2 * math.pi, 9)[:-1]:
				self.assertEqual(self.solid(spot(tail["radius"], top + 0.01, turn)), 0, f"the {name} plug lies in the connector's edge")
				self.assertGreaterEqual(self.solid(spot(tail["radius"] + 0.1, top + 0.05, turn)), 1, f"the {name} plug's nut is not round it")
			self.assertGreaterEqual(self.solid(spot(0, top - 0.6, 0)), 1, f"the {name} plug's body is not over it")

	def test_a_cable_that_turns_too_tightly_is_refused(self):
		def tight(layout):
			run = check.value(layout["tail"]["cable"])["run"]
			run[-4:-1] = [[-24.15, 10.55, -3.2, 0.48], [-24.0, 10.92, -3.45, 0.52], [-24.0, 11.02, -3.95, 0.54]]

		with self.assertRaisesRegex(RuntimeError, "a cable folds on itself"):
			build("tight", "--draft", change=tight, kind=SMART)

	def test_it_carries_a_conduit_each_side_and_the_plain_rack_one(self):
		plain = verify.Model(BUILT[KIND, "whole"][0]).parts(verify.pose(self.document["joints"], {}))["body"]
		conduit = layout(SMART)["conduit"]
		self.assertEqual(sorted(conduit["at"]), [-conduit["at"][0], conduit["at"][0]])
		for y in conduit["at"]:
			under = at(1.0, y, LAYOUT["belly"] - conduit["tall"] / 2)
			self.assertEqual(self.solid(under), 1, y)
			self.assertEqual(round(float(angles(plain, under).sum())), 1 if y > 0 else 0, y)

	def test_what_it_adds_is_the_same_on_both_sides(self):
		# aft of the units, mirrored
		corners = np.unique(np.round(self.body.reshape(-1, 3), 6), axis=0) / INCH
		port, starboard = (corners[(corners[:, 0] < -19.5) & (corners[:, 2] * way > 7)] * (1, 1, way) for way in (-1, 1))
		self.assertGreater(len(port), 800)
		self.assertEqual(len(port), len(starboard))
		self.assertLess(max(np.abs(starboard - q).max(1).min() for q in port[::5]), 0.12)   # a round part's corners start elsewhere on each


class Painted(unittest.TestCase):
	kind = KIND

	@classmethod
	def setUpClass(cls):
		glb = BUILT[cls.kind, "painted"][0]
		raw = glb.read_bytes()
		length = struct.unpack("<I", raw[12:16])[0]
		cls.document, binary = json.loads(raw[20 : 20 + length]), raw[28 + length :]
		cls.images = {}
		for image in cls.document["images"]:
			view = cls.document["bufferViews"][image["bufferView"]]
			start = view.get("byteOffset", 0)
			cls.images[image["name"]] = Image.open(io.BytesIO(binary[start : start + view["byteLength"]])).convert("RGB")
		model = verify.Model(glb)
		node = next(n for n in model.nodes if n["name"] == "body")
		cls.corners = np.concatenate([t for t, _ in model.meshes[node["mesh"]]]) + node["local"][:3, 3]
		cls.uvs = np.concatenate(model.uvs[node["mesh"]])
		cls.low, cls.high = cls.corners.min(1), cls.corners.max(1)

	def seen(self, start, line):
		# the paint a look from `start` along `line` (the model's axes) meets,
		# of the faces whose boxes it passes through
		faces, near, far = np.arange(len(self.low)), -np.inf, np.inf
		for axis in np.argsort(line != 0, kind="stable"):   # first the axes it does not move along
			low, high = self.low[faces, axis] - start[axis], self.high[faces, axis] - start[axis]
			if line[axis]:
				ends = low / line[axis], high / line[axis]
				near, far = np.maximum(near, np.minimum(*ends)), np.minimum(far, np.maximum(*ends))
				held = near <= far + 1e-9
				near, far = near[held], far[held]
			else:
				held = (low <= 0) & (high >= 0)
			faces = faces[held]
		corners, uvs = self.corners[faces], self.uvs[faces]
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
		picture = self.images["paint"]
		return np.array(picture.getpixel(tuple(int(c * s) % s for c, s in zip(uv, picture.size))))

	def plate(self, side, v, d):
		return self.seen(on(side, v, d, 3.0), on(side, 0, 0, 0) - on(side, 0, 0, INCH))

	def down(self, x, y, way=1):
		return self.seen(at(x, y, 8.0 * way), np.array([0, -way, 0]) * 0.1)

	def close(self, got, want, message):
		# the same colour, as near as its grain and wear leave it, however deep
		# in the shade it lies: that is the surface map's
		got, want = paint.linear(got), paint.linear(want)
		np.testing.assert_allclose(got / got.sum(), want / want.sum(), atol=0.04, err_msg=f"{message}: {got} for {want}")
		self.assertLess(abs(got.sum() / want.sum() - 1), 0.15, f"{message}: {got} for {want}")

	def test_the_paint_lies_where_the_photos_show_it(self):
		finishes = LAYOUT["finishes"]
		for side in (1, -1):
			for v, d in ((-6.8, 1.6), (3.45, 2.3), (6.4, 3.6)):
				self.close(self.plate(side, v, d), finishes["paint"], f"side {side}'s plate at {v}, {d}")
		for x, y in ((6, 2.4), (-6, -2.4), (24, 3), (-31, 1.5)):
			self.close(self.down(x, y), finishes["paint"], f"the top at {x}, {y}")
		for x in (15, -15):
			self.close(self.down(x, 0), finishes["lug"], f"the lug at {x}")

	def test_the_placards_read_the_same_on_both_units(self):
		fan = LAYOUT["fan"]
		(v, d), radius = fan["centre"], 0.85
		for side in (1, -1):
			for angle, light in ((122, False), (150, True), (180, False)):
				turn = math.radians(angle)
				got = paint.linear(self.plate(side, v + radius * math.cos(turn), d - radius * math.sin(turn))).mean()
				self.assertEqual(got > 0.35, light, f"side {side}, {angle} degrees: {got}")
			# LOCKED's own black, and the plate beside it
			self.assertLess(paint.linear(self.plate(side, 3.56, 4.5)).mean(), 0.08, side)
			self.assertGreater(paint.linear(self.plate(side, 3.4, 4.1)).mean(), 0.2, side)

	def test_the_lettering_is_on_the_noses_top_alone(self):
		(x0, x1), (y0, y1) = LAYOUT["lettering"]["x"], LAYOUT["lettering"]["y"]
		coat = paint.linear(LAYOUT["finishes"]["paint"]).mean()
		dark = {way: float(np.mean([paint.linear(self.down(x, y, way)).mean() < 0.45 * coat for x in np.linspace(x0, x1, 24) for y in np.linspace(y0, y1, 24)])) for way in (1, -1)}
		self.assertTrue(0.08 < dark[1] < 0.5, dark)
		self.assertLess(dark[-1], 0.02)

	def test_it_wears_one_material_with_a_surface_of_its_own(self):
		document, images = self.document, self.images
		materials = {m["name"]: m for m in document["materials"]}
		self.assertEqual(set(materials), {"paint"})
		self.assertEqual(set(images), {"paint", "surface"})
		for image in images.values():
			self.assertEqual(image.size, (LAYOUT["atlas"],) * 2)
		# its colour from one image; its shade, roughness and metalness from
		# another alone, none of them scaled
		surface, painted = materials["paint"], materials["paint"]["pbrMetallicRoughness"]
		source = lambda slot: document["images"][document["textures"][slot["index"]]["source"]]["name"]
		self.assertEqual([source(painted["baseColorTexture"]), source(painted["metallicRoughnessTexture"]), source(surface["occlusionTexture"])], ["paint", "surface", "surface"])
		self.assertEqual([painted.get("metallicFactor", 1), painted.get("roughnessFactor", 1), surface["occlusionTexture"].get("strength", 1)], [1, 1, 1])
		self.assertNotIn("normalTexture", surface)
		self.assertEqual([len(mesh["primitives"]) for mesh in document["meshes"]], [1] * len(document["meshes"]))   # a call to each node

	def test_the_surface_holds_the_shade_and_each_finishes_shine(self):
		# texel by texel, by the bakes the painter worked from; and the colour is
		# as light where the shade is deep as in the open
		judged, images = set(), self.images
		kept, lay = np.load(BUILT["bakes"][self.kind]), layout(self.kind)
		finish, shade = np.rint(kept["finish"][::-1]).astype(int), kept["shade"][::-1]   # rows from the top, as the images' are
		surface, colour = np.asarray(images["surface"], float) / 255, paint.linear(np.asarray(images["paint"], float)).sum(-1)
		for number, name in enumerate(paint.finishes(lay), 1):
			here = finish == number
			self.assertGreater(here.sum(), 50, name)
			np.testing.assert_allclose(np.median(surface[here], 0)[1:], lay["surfaces"][name], atol=0.05, err_msg=name)
			np.testing.assert_allclose(np.median(np.abs(surface[here][:, 0] - shade[here])), 0, atol=0.03, err_msg=name)
			deep, open_ = here & (shade < 0.5), here & (shade > 0.85)
			if min(deep.sum(), open_.sum()) > 3000:
				self.assertAlmostEqual(np.median(colour[deep]) / np.median(colour[open_]), 1, delta=0.12, msg=name)
				judged.add(name)
		self.assertIn("paint", judged)

	def test_every_texel_is_its_own_parts(self):
		# where a part's faces lie in the atlas, and in the margin round them,
		# the bakes are of that part and no other
		part = np.load(BUILT["bakes"][self.kind])["part"][::-1]   # rows from the top, as the model's UVs count them
		model = verify.Model(BUILT[self.kind, "painted"][0])
		nodes = [(n["name"], np.concatenate(model.uvs[n["mesh"]])) for n in model.nodes if n["mesh"] is not None]
		owners = np.repeat([paint.PARTS[name] for name, _ in nodes], [len(uvs) for _, uvs in nodes])
		held, _ = check.reached(np.concatenate([uvs for _, uvs in nodes]) * len(part), owners, len(part))
		self.assertEqual(set(np.unique(held[held > 0])), set(paint.PARTS.values()))
		self.assertLess(float((part != held)[held > 0].mean()), 0.0005)


class SmartPainted(Painted):
	kind = SMART

	def test_its_connectors_wear_their_own_finishes(self):
		lay = layout(SMART)
		finishes, unit = lay["finishes"], {k: check.value(v) for k, v in lay["unit"].items()}
		(v, d), half = unit["socket"]["at"], unit["socket"]["flange"] / 2
		for side in (1, -1):
			self.close(self.plate(side, -side * (v + 0.4), d + 0.3), finishes["olive"], f"side {side}'s round cap")
			self.close(self.plate(side, -side * (v - 0.4), d - 0.3), finishes["olive"], f"side {side}'s round cap")
			self.close(self.plate(side, -side * (v + 1.35), d), finishes["paint"], f"side {side}'s plate beside its flange")


class Repeated(unittest.TestCase):
	def test_the_same_inputs_build_the_same_bytes(self):
		for a, b in zip(BUILT[KIND, "painted"][:2], BUILT[KIND, "again"][:2]):
			self.assertEqual(a.read_bytes(), b.read_bytes(), a.name)


class Cache(unittest.TestCase):
	# At a 1024-texel atlas (the parts do not pack into 512 or 768), on the
	# cache the first build filled, each with a copy of its own. How the bakes
	# are made is ../rockets' text, whose own tests change each piece of it
	# (test_check.py holds the two alike)

	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		cls.kept = Path(cls.folder.name) / "kept"
		cls.first = cls.make("cache-first", folder=cls.kept)

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	@classmethod
	def make(cls, name, change=None, edit=None, folder=""):
		def small(layout):
			layout["atlas"] = {"value": 1024} if isinstance(layout["atlas"], dict) else 1024
			if change:
				change(layout)

		if folder == "":
			folder = Path(cls.folder.name) / name
			shutil.copytree(cls.kept, folder)
		glb, _, log = build(name, *(("--cache", str(folder)) if folder else ()), change=small, edit=edit)
		return glb.read_bytes(), re.findall(rf"^bakes {KIND}: (baked|from the cache)", log, re.M)

	def test_what_the_bakes_come_from_bakes_again_and_nothing_else(self):
		cases = {
			"plain": ({"folder": None}, "baked", True),
			"again": ({}, "from the cache", True),
			"painted": ({"change": lambda f: check.value(f["lettering"])["colour"].__setitem__(0, 200)}, "from the cache", False),
			"shape": ({"change": lambda f: check.value(f["handling"]).__setitem__("tall", 1.6)}, "baked", False),
			"least": ({"edit": ("GAP, LEAST = 4, 3\n", "GAP, LEAST = 4, 3.2\n")}, "baked", False),
			"margin": ({"edit": ("MARGIN = 16\n", "MARGIN = 12\n")}, "baked", False),
			"density": ({"edit": ('"dark": 0.5,', '"dark": 0.6,')}, "baked", False),
			"samples": ({"edit": ("SAMPLES = 32", "SAMPLES = 31")}, "baked", False),
		}
		self.assertEqual(self.first[1], ["baked"])
		with ThreadPoolExecutor(3) as pool:
			jobs = {name: pool.submit(self.make, f"cache-{name}", **case) for name, (case, _, _) in cases.items()}
			made = {name: job.result() for name, job in jobs.items()}
		self.assertEqual({name: said for name, (_, said) in made.items()}, {name: [said] for name, (_, said, _) in cases.items()})
		self.assertEqual({name: model == self.first[0] for name, (model, _) in made.items()}, {name: same for name, (_, _, same) in cases.items()})


if __name__ == "__main__":
	unittest.main()
