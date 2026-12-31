# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the AIM-120C with Blender and probes it: its hooks, by points the
# layout's shapes make solid and points they leave empty (the slot of a
# C-hanger, the holes of the aft shoe's flange, the overhang of a T-hanger's
# flange), each tested against the built mesh by its winding number; and its
# paint, by the atlas the body's own UVs show at points the markings cover.
#
# usage: systemd-run --user --scope --slice=probe.slice -p MemoryMax=6G -p MemorySwapMax=0 python3 -I test_build.py
import io, json, math, os, re, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402

INCH = 0.0254


def winding(triangles, point):
	# How many times the closed surfaces wind round the point: 1 inside one
	# solid, 0 outside them all (the solid angle of every triangle, summed)
	a, b, c = (triangles[:, k] - point for k in range(3))
	la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
	top = np.einsum("ij,ij->i", a, np.cross(b, c))
	bottom = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
	return float(np.sum(2 * np.arctan2(top, bottom)) / (4 * math.pi))


BUILT = {}


def build(name, *options, missile="aim120c"):
	glb, points = Path(BUILT["dir"].name) / f"{name}.glb", Path(BUILT["dir"].name) / f"{name}.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "build.py"), "--", missile, str(glb), str(points), *options],
		capture_output=True, text=True)
	if run.returncode:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points


def setUpModule():
	# two builds for every test here: the AIM-120C as it ships, painted, its
	# bakes kept, and its shape alone with every part a closed solid (a draft
	# that keeps the faces no view can see, where the parts meet), for the probes
	BUILT["dir"] = tempfile.TemporaryDirectory()
	BUILT["glb"], BUILT["points"] = build("m", "--bakes", str(Path(BUILT["dir"].name) / "m.npz"))
	BUILT["document"] = json.loads(BUILT["points"].read_text())
	BUILT["whole"], _ = build("whole", "--draft", "--whole")


def tearDownModule():
	BUILT["dir"].cleanup()


class WingTest(unittest.TestCase):
	# The AIM-9M's wing: its section the wedge layout gives (its tip face in
	# dvids6457087 and dvids1038285), probed at its tip edge, just behind its
	# leading edge and where it reaches full thickness, each side of its plane
	@classmethod
	def setUpClass(cls):
		glb, points = build("aim9m", "--draft", "--whole", missile="aim9m")
		document = json.loads(points.read_text())
		cls.parts = verify.Model(str(glb)).parts(verify.pose(document["joints"], {}))
		cls.centre = document["points"]["nose"][0] / INCH
		cls.spec = json.loads((HERE / "facts.json").read_text())["layout"]["aim9m"]["wings"]["value"]

	def solid(self, station, off, across):
		# whether the point (inches aft of the nose, off the axis along the
		# upper right wing, across its plane) lies inside that wing
		a = math.radians(45)
		span, normal = np.array([0, math.cos(a), math.sin(a)]), np.array([0, -math.sin(a), math.cos(a)])
		point = np.array([(self.centre - station) * INCH, 0, 0]) + span * off * INCH + normal * across * INCH
		return winding(self.parts["wing_upper_right"], point) > 0.5

	def test_the_wing_thickens_aft_of_its_leading_edge_to_its_full_thickness(self):
		section = self.spec["section"]
		(_, _), (tip_lead, tip) = self.spec["outline"][:2]
		off = tip - 0.3
		for behind in (1.0, section["run"], section["run"] + 0.5):
			thick = section["leading"] + (section["full"] - section["leading"]) * min(1.0, behind / section["run"])
			station = tip_lead + (off - tip) * (self.spec["outline"][0][0] - tip_lead) / (self.spec["outline"][0][1] - tip) + behind
			for side in (1, -1):
				self.assertTrue(self.solid(station, off, side * (thick / 2 - 0.03)), f"{behind} in behind the leading edge: {thick / 2 - 0.03:.2f} in off the plane should be solid")
				self.assertFalse(self.solid(station, off, side * (thick / 2 + 0.03)), f"{behind} in behind the leading edge: {thick / 2 + 0.03:.2f} in off the plane should be empty")

	def test_the_rollerons_housing_stands_its_measured_thickness(self):
		# the flap (rollerons.flap), probed inside its outline, each side of
		# the wing's plane
		layout = json.loads((HERE / "facts.json").read_text())["layout"]["aim9m"]["rollerons"]["value"]["flap"]
		a = math.radians(45)
		span, normal = np.array([0, math.cos(a), math.sin(a)]), np.array([0, -math.sin(a), math.cos(a)])
		for side in (1, -1):
			for across, solid in ((layout["thickness"] / 2 - 0.03, True), (layout["thickness"] / 2 + 0.03, False)):
				point = np.array([(self.centre - 109.5) * INCH, 0, 0]) + span * 10.0 * INCH + normal * side * across * INCH
				self.assertEqual(winding(self.parts["rolleron_flap_upper_right"], point) > 0.5, solid, f"{side * across:.2f} in off the wing's plane")


class HooksTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		document = BUILT["document"]
		cls.parts = verify.Model(str(BUILT["whole"])).parts(verify.pose(document["joints"], {}))
		cls.centre = document["points"]["nose"][0] / INCH   # the gravity's station: the nose's x is its distance aft of the nose
		layout = json.loads((HERE / "facts.json").read_text())["layout"]["aim120c"]
		cls.specs = {s["name"]: s for s in layout["fittings"]["value"]}

	def solid(self, station, across, height):
		# whether the point (inches aft of the nose, to the right, above the axis) lies inside a fitting
		point = np.array([(self.centre - station) * INCH, height * INCH, across * INCH])
		return winding(self.parts["fittings"], point) > 0.5

	def assertSolid(self, *point):
		self.assertTrue(self.solid(*point), f"{point} should be solid")

	def assertEmpty(self, *point):
		self.assertFalse(self.solid(*point), f"{point} should be empty")

	def test_the_winding_number_tells_inside_from_outside(self):
		cube = np.array([[[0, 0, 0], [1, 1, 0], [1, 0, 0]], [[0, 0, 0], [0, 1, 0], [1, 1, 0]], [[0, 0, 1], [1, 0, 1], [1, 1, 1]], [[0, 0, 1], [1, 1, 1], [0, 1, 1]],
			[[0, 0, 0], [1, 0, 0], [1, 0, 1]], [[0, 0, 0], [1, 0, 1], [0, 0, 1]], [[0, 1, 0], [1, 1, 1], [1, 1, 0]], [[0, 1, 0], [0, 1, 1], [1, 1, 1]],
			[[0, 0, 0], [0, 0, 1], [0, 1, 1]], [[0, 0, 0], [0, 1, 1], [0, 1, 0]], [[1, 0, 0], [1, 1, 0], [1, 1, 1]], [[1, 0, 0], [1, 1, 1], [1, 0, 1]]], float)
		self.assertAlmostEqual(abs(winding(cube, np.array([0.5, 0.3, 0.6]))), 1.0, 6)
		self.assertAlmostEqual(winding(cube, np.array([1.5, 0.3, 0.6])), 0.0, 6)

	def test_the_forward_hook_is_a_t(self):
		# a stem narrower than the flange over it, so the launcher's rail can grip the flange
		stem = self.specs["hook_forward_stem"]["width"] / 2
		flange = max(a for a, h in self.specs["hook_forward_flange"]["section"])
		self.assertLess(stem + 0.1, flange)
		self.assertSolid(68.3, stem - 0.1, 3.62)
		self.assertEmpty(68.3, (stem + flange) / 2, 3.62)
		self.assertSolid(68.3, (stem + flange) / 2, 3.79)

	def test_the_forward_flange_carries_rails_either_side_of_the_buttons_pad(self):
		for side in (1, -1):
			self.assertSolid(68.0, side * 0.86, 3.91)   # a rail
			self.assertEmpty(68.0, side * 0.51, 3.91)   # the notch inside it
			self.assertSolid(68.5, side * 0.3, 3.91)    # the pad
		self.assertEmpty(67.8, 0.0, 3.91)               # the recess forward of the pad
		self.assertSolid(68.65, 0.0, 4.2)                # the button's post
		self.assertSolid(68.67, 0.35, 4.47)              # and its cap

	def test_the_centre_hooks_are_c_channels_facing_inward(self):
		for side in (1, -1):
			self.assertSolid(93.8, side * 2.2, 4.0)    # the web
			self.assertSolid(93.8, side * 1.8, 4.37)   # its lip
			self.assertEmpty(93.8, side * 1.8, 4.0)    # the slot under the lip
			self.assertSolid(93.8, side * 1.8, 3.65)   # the lower jaw
			self.assertEmpty(94.58, side * 2.2, 4.53)  # its top aft corner, rounded
		self.assertEmpty(93.8, 0.0, 4.0)

	def test_the_aft_flange_is_pierced_by_its_holes(self):
		plate = self.specs["hook_aft_flange"]["plate"]
		self.assertGreaterEqual(len(plate["holes"]), 5)
		for station, across, radius in plate["holes"]:
			self.assertEmpty(station, across, 3.99)
			self.assertSolid(station, across + math.copysign(radius + 0.05, across or 1), 3.99)   # beside it
		self.assertSolid(127.0, 0.0, 3.99)

	def test_the_aft_hook_is_a_t_with_rounded_corners(self):
		self.assertEmpty(127.0, 0.95, 3.7)     # beside the stem, under the flange
		self.assertSolid(127.0, 0.95, 3.99)    # the flange
		self.assertEmpty(125.70, 1.01, 3.99)   # its forward corner, rounded

	def test_the_hooks_edges_are_bevelled(self):
		self.assertEmpty(127.0, 1.03, 4.08)    # the flange's top edge
		self.assertEmpty(68.3, 1.065, 3.96)    # the forward flange's rail's top edge



def hidden(glb):
	# the triangles no view can see that a model keeps (../hidden.py), per
	# part: [triangles, square inches]
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE.parent / "hidden.py"), "--", str(glb), str(BUILT["points"])],
		capture_output=True, text=True)
	line = next((l for l in run.stdout.splitlines() if l.startswith("hidden ")), None)
	if run.returncode or line is None:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return json.loads(line[len("hidden ") :])


class LoftTest(unittest.TestCase):
	def test_a_loft_is_solid_whichever_way_its_points_run(self):
		# a scoop deeper at its fore end, clear of the body, its rings' points one way round and then the other
		def ring(station, half, low):
			return [station, [[half, -6.0], [half, low], [-half, low], [-half, -6.0]]]

		for turn in (1, -1):
			facts = json.loads((HERE / "facts.json").read_text())
			loft = [[s, r[::turn]] for s, r in (ring(40.0, 2.0, -9.0), ring(60.0, 1.0, -7.0))]
			facts["layout"]["aim120c"]["fittings"]["value"] = [{"name": "scoop", "loft": loft, "paint": "paint"}]
			path = Path(BUILT["dir"].name) / "loft.json"
			path.write_text(json.dumps(facts))
			glb, points = build("loft", "--draft", "--whole", "--facts", str(path))
			document = json.loads(points.read_text())
			part = verify.Model(str(glb)).parts(verify.pose(document["joints"], {}))["fittings"]
			nose = document["points"]["nose"][0] / INCH
			at = lambda station, across, height: winding(part, np.array([(nose - station) * INCH, height * INCH, across * INCH]))
			self.assertAlmostEqual(at(41.0, 1.8, -8.7), 1.0, 3)      # near its fore end's lower corner
			self.assertAlmostEqual(at(59.0, 1.8, -8.7), 0.0, 3)      # the same place at its aft end, clear of it
			self.assertAlmostEqual(at(59.0, 0.5, -6.5), 1.0, 3)


class SidesTest(unittest.TestCase):
	def test_a_layout_sets_how_many_flat_sides_the_body_has(self):
		# a place on the middle of one of 24 flat sides, just clear of it, lies inside a body of 48
		facts = json.loads((HERE / "facts.json").read_text())
		radius = facts["aim120c"]["diameter"]["value"] / 2
		for sides, held in ((None, 0.0), (48, 1.0)):
			if sides:
				facts["layout"]["aim120c"]["sides"] = {"value": sides, "measured": "a test"}
			path = Path(BUILT["dir"].name) / "sides.json"
			path.write_text(json.dumps(facts))
			glb, points = build("sides", "--draft", "--whole", "--facts", str(path))
			document = json.loads(points.read_text())
			part = verify.Model(str(glb)).parts(verify.pose(document["joints"], {}))["body"]
			nose, out, roll = document["points"]["nose"][0] / INCH, 0.995 * radius, math.radians(7.5)
			spot = np.array([(nose - 80.0) * INCH, out * math.cos(roll) * INCH, out * math.sin(roll) * INCH])
			self.assertAlmostEqual(winding(part, spot), held, 3)


class RampTest(unittest.TestCase):
	# A flush intake's ramp let into the belly, level with the skin where it begins, widening and deepening aft to a step
	# up again; the AIM-120C is given one, for the tests
	RAMP = {"roll": 180, "reach": 50, "rows": [[60.0, 5.0, 0.0], [70.0, 15.0, 0.5], [76.0, 25.0, 0.9], [76.1, 25.0, 0.0]]}

	@classmethod
	def setUpClass(cls):
		facts = json.loads((HERE / "facts.json").read_text())
		cls.radius = facts["aim120c"]["diameter"]["value"] / 2
		facts["layout"]["aim120c"]["ramp"] = {"value": cls.RAMP, "measured": "a test"}
		path = Path(BUILT["dir"].name) / "ramp.json"
		path.write_text(json.dumps(facts))
		glb, points = build("ramp", "--draft", "--whole", "--facts", str(path))
		document = json.loads(points.read_text())
		cls.body = verify.Model(str(glb)).parts(verify.pose(document["joints"], {}))["body"]
		cls.nose = document["points"]["nose"][0] / INCH

	def solid(self, station, roll, deep):
		r, a = self.radius - deep, math.radians(roll)
		return winding(self.body, np.array([self.nose - station, r * math.cos(a), r * math.sin(a)]) * INCH) > 0.5

	def test_its_floor_lies_as_deep_as_its_rows_say(self):
		for station, half, floor in ((65.0, 10.0, 0.25), (70.0, 15.0, 0.5), (73.0, 20.0, 0.7), (75.9, 24.8, 0.893)):
			for roll in (180.0, 180 - half * 0.75, 180 + half * 0.75):
				self.assertFalse(self.solid(station, roll, floor - 0.06), f"{station} at {roll}: open down to its floor")
				self.assertTrue(self.solid(station, roll, floor + 0.08), f"{station} at {roll}: solid under its floor")

	def test_it_is_let_in_between_its_sides_and_its_ends_alone(self):
		for station, half in ((65.0, 10.0), (73.0, 20.0)):
			for side in (1, -1):
				self.assertFalse(self.solid(station, 180 + side * (half - 1), 0.12))
				self.assertTrue(self.solid(station, 180 + side * (half + 1), 0.12))
		for station, roll in ((59.0, 180), (76.6, 180), (70.0, 0), (70.0, 90)):
			self.assertTrue(self.solid(station, roll, 0.12), f"{station} at {roll}")

	def test_the_skin_stays_one_closed_surface(self):
		_, corner = np.unique(np.round(self.body.reshape(-1, 3), 6), axis=0, return_inverse=True)
		edges = {}
		for a, b, c in corner.reshape(-1, 3).tolist():
			self.assertEqual(len({a, b, c}), 3)
			for edge in ((a, b), (b, c), (c, a)):
				edges[edge] = edges.get(edge, 0) + 1
		self.assertEqual([e for e, n in edges.items() if n != 1 or edges.get(e[::-1]) != 1], [])


class TipTest(unittest.TestCase):
	def test_a_wing_thins_along_its_span_to_the_thickness_given_its_tip(self):
		facts = json.loads((HERE / "facts.json").read_text())
		wings = facts["layout"]["aim9m"]["wings"]["value"]
		wings["section"]["tip"] = {"leading": 0.1, "full": 0.25}
		root, tip = wings["outline"][3][1], wings["outline"][2][1]
		path = Path(BUILT["dir"].name) / "tip.json"
		path.write_text(json.dumps(facts))
		glb, points = build("tip", "--draft", "--whole", "--facts", str(path), missile="aim9m")
		document = json.loads(points.read_text())
		part, nose = verify.Model(str(glb)).parts(verify.pose(document["joints"], {}))["wing_upper_right"], document["points"]["nose"][0] / INCH
		span, normal = np.array([0, 1, 1]) / math.sqrt(2), np.array([0, -1, 1]) / math.sqrt(2)
		for off in (5.0, 8.0, tip - 0.3):   # aft of the run, where it has its full thickness
			half = (0.65 + (0.25 - 0.65) * (off - root) / (tip - root)) / 2
			for side in (1, -1):
				for across, held in ((half - 0.03, True), (half + 0.03, False)):
					spot = (np.array([nose - 106.0, 0, 0]) + span * off + normal * side * across) * INCH
					self.assertEqual(winding(part, spot) > 0.5, held, f"{off} in out, {side * across:.2f} in off the wing's plane")


class EvenTest(unittest.TestCase):
	def test_an_even_atlas_lays_every_part_at_the_bodys_scale(self):
		# millimetres a texel, the middle of each part's surface; and no face of the skin runs past the longest piece it is unrolled in
		facts = json.loads((HERE / "facts.json").read_text())
		facts["layout"]["aim120c"]["even"] = True
		path = Path(BUILT["dir"].name) / "even.json"
		path.write_text(json.dumps(facts))
		glb, _ = build("even", "--facts", str(path))
		j, _, _, accessor = glb_parts(glb)
		scales = {}
		for node in j["nodes"]:
			if "mesh" not in node:
				continue
			sizes, areas = [], []
			for primitive in j["meshes"][node["mesh"]]["primitives"]:
				faces = accessor(primitive["indices"]).reshape(-1, 3)
				place, flat = accessor(primitive["attributes"]["POSITION"])[faces], accessor(primitive["attributes"]["TEXCOORD_0"])[faces] * facts["layout"]["aim120c"]["atlas"]["value"]
				area = np.linalg.norm(np.cross(place[:, 1] - place[:, 0], place[:, 2] - place[:, 0]), axis=1) / 2
				a, b = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
				sizes.append(1000 * np.sqrt(area / np.maximum(np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / 2, 1e-9)))
				areas.append(area)
				if node["name"] == "body":
					self.assertLessEqual(np.ptp(place[..., 0], axis=1).max(), 36.0 * INCH + 1e-4)
			sizes, areas = np.concatenate(sizes), np.concatenate(areas)
			order = np.argsort(sizes)
			scales[node["name"]] = sizes[order][np.searchsorted(np.cumsum(areas[order]), areas.sum() / 2)]
		self.assertGreater(len(scales), 8)
		for name, scale in scales.items():
			self.assertAlmostEqual(scale / scales["body"], 1.0, delta=0.1, msg=name)


class GlazedTest(unittest.TestCase):
	def test_what_stands_behind_the_glass_is_kept(self):
		# a block inside the AIM-9X's dome: marked glazed it stays a whole solid; unmarked, it goes as hidden
		for glazed in (True, False):
			facts = json.loads((HERE / "facts.json").read_text())
			facts["layout"]["aim9x"]["fittings"]["value"] = [{"name": "eye", "box": [[0.8, 1.2], [-0.4, 0.4], [-0.4, 0.4]], "paint": "metal", "glazed": glazed}]
			path = Path(BUILT["dir"].name) / "glazed.json"
			path.write_text(json.dumps(facts))
			glb, points = build("glazed", "--draft", "--facts", str(path), missile="aim9x")
			document = json.loads(points.read_text())
			parts = verify.Model(str(glb)).parts(verify.pose(document["joints"], {}))
			self.assertEqual("seeker" in parts, glazed)
			if glazed:
				middle = np.array([document["points"]["nose"][0] - 1.0 * INCH, 0.0, 0.0])
				self.assertAlmostEqual(winding(parts["seeker"], middle), 1.0, 3)
			elif "fittings" in parts:
				self.assertEqual(len(parts["fittings"]), 0)


class HiddenTest(unittest.TestCase):
	def test_no_face_lies_inside_or_against_another_part(self):
		# the hooks' feet sunk in the body, the wings' roots against it, the
		# skin under the harness cover: none is built, so none takes triangles
		# or atlas texels
		self.assertEqual(hidden(BUILT["glb"]), {})

	def test_the_parts_whole_hide_what_the_build_leaves_out(self):
		# the same model with every face kept shows what the check finds, so
		# that an empty finding above is the build's doing: the fittings' feet,
		# the wings' roots, and the body's skin under the harness cover, which
		# the body's cuts at the cover's sides and ends leave as whole faces
		found = hidden(BUILT["whole"])
		for part in ("fittings", "body", "wing_upper_left"):
			self.assertIn(part, found)
		self.assertGreater(found["body"][1], 100)   # square inches: the harness cover's 1.3 by 87 in, inside its cuts


def glb_parts(path):
	# the glTF's JSON, its binary chunk and a reader for an accessor
	b = Path(path).read_bytes()
	n = struct.unpack("<I", b[12:16])[0]
	j = json.loads(b[20 : 20 + n])
	base = 20 + n + 8

	def accessor(i):
		a = j["accessors"][i]
		v = j["bufferViews"][a["bufferView"]]
		kind, width = {5126: ("f", 4), 5123: ("H", 2), 5125: ("I", 4)}[a["componentType"]]
		k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
		start = base + v.get("byteOffset", 0) + a.get("byteOffset", 0)
		return np.frombuffer(b[start : start + a["count"] * k * width], dtype="<" + kind).reshape(a["count"], k)

	return j, b, base, accessor


class PaintTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		j, b, base, accessor = glb_parts(BUILT["glb"])
		cls.json = j
		paint = next(m for m in j["materials"] if m["name"] == "paint")["pbrMetallicRoughness"]

		def image(texture):
			view = j["bufferViews"][j["images"][j["textures"][texture["index"]]["source"]]["bufferView"]]
			start = base + view.get("byteOffset", 0)
			return np.asarray(Image.open(io.BytesIO(b[start : start + view["byteLength"]])).convert("RGB"), float) / 255

		def faces(name):
			triangles, uvs = [], []
			for p in j["meshes"][next(n for n in j["nodes"] if n.get("name") == name)["mesh"]]["primitives"]:
				index = accessor(p["indices"]).ravel()
				triangles.append(accessor(p["attributes"]["POSITION"])[index].reshape(-1, 3, 3))
				uvs.append(accessor(p["attributes"]["TEXCOORD_0"])[index].reshape(-1, 3, 2))
			return np.concatenate(triangles), np.concatenate(uvs)

		cls.atlas, cls.surface, cls.faces = image(paint["baseColorTexture"]), image(paint["metallicRoughnessTexture"]), staticmethod(faces)
		cls.triangles, cls.uvs = faces("body")
		cls.centre = BUILT["document"]["points"]["nose"][0] / INCH
		layout = json.loads((HERE / "facts.json").read_text())["layout"]
		cls.layout = {k: v["value"] if isinstance(v, dict) and "value" in v else v for k, v in layout["aim120c"].items()}
		cls.paint = np.array(cls.layout["paint"]) / 255

	def across(self, name, image):
		# an image over the middles of a part's faces, the larger half of them
		triangles, uvs = self.faces(name)
		area = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]), axis=1)
		at = np.clip((uvs[area >= np.median(area)].mean(1) * image.shape[0]).astype(int), 0, image.shape[0] - 1)
		return image[at[:, 1], at[:, 0]]

	def texel(self, station, roll, image=None):
		# the atlas's colour, or another image's, where the body's skin is at (station, roll): the
		# point on the cylinder put on the facet under it, its UV by its
		# barycentric place there (glTF: x forward, y up, z right)
		r = 3.5
		p = np.array([(self.centre - station) * INCH, r * math.cos(math.radians(roll)) * INCH, r * math.sin(math.radians(roll)) * INCH])
		a, b, c = self.triangles[:, 0], self.triangles[:, 1], self.triangles[:, 2]
		n = np.cross(b - a, c - a)
		n /= np.linalg.norm(n, axis=1, keepdims=True)
		q = p - np.einsum("ij,ij->i", p - a, n)[:, None] * n
		v0, v1, v2 = b - a, c - a, q - a
		d00, d01, d11 = np.einsum("ij,ij->i", v0, v0), np.einsum("ij,ij->i", v0, v1), np.einsum("ij,ij->i", v1, v1)
		d20, d21 = np.einsum("ij,ij->i", v2, v0), np.einsum("ij,ij->i", v2, v1)
		den = d00 * d11 - d01 * d01
		v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
		u = 1 - v - w
		ok = (u >= -1e-6) & (v >= -1e-6) & (w >= -1e-6) & (n @ p > 0) & (np.linalg.norm(q - p, axis=1) < 0.01)
		i = int(np.nonzero(ok)[0][0])
		uv = u[i] * self.uvs[i, 0] + v[i] * self.uvs[i, 1] + w[i] * self.uvs[i, 2]
		image = self.atlas if image is None else image
		size = image.shape[0]
		return image[min(size - 1, int(uv[1] * size)), min(size - 1, int(uv[0] * size))]

	def dark(self, station, roll):
		return float(np.dot(self.texel(station, roll), [0.2126, 0.7152, 0.0722])) < 0.5 * float(np.dot(self.paint, [0.2126, 0.7152, 0.0722]))

	def share(self, points):
		return np.mean([self.dark(s, r) for s, r in points])

	def test_every_material_but_the_glass_wears_the_one_atlas_and_its_surface_map(self):
		self.assertEqual([i["mimeType"] for i in self.json["images"]], ["image/jpeg"] * 2)
		self.assertEqual(self.atlas.shape[:2], (self.layout["atlas"], self.layout["atlas"]))
		self.assertEqual(self.surface.shape, self.atlas.shape)
		worn = set()
		for m in self.json["materials"]:
			if m["name"] == "glass":
				continue
			paint, source = m["pbrMetallicRoughness"], lambda texture: self.json["textures"][texture["index"]]["source"]
			worn.add((source(paint["baseColorTexture"]), source(paint["metallicRoughnessTexture"]), source(m["occlusionTexture"])))
			self.assertEqual((paint.get("metallicFactor", 1), paint.get("roughnessFactor", 1)), (1, 1), m["name"])
		self.assertEqual(len(worn), 1)
		colour, surface, occlusion = worn.pop()
		self.assertNotEqual(colour, surface)
		self.assertEqual(surface, occlusion)

	def test_each_finish_has_its_roughness_and_metalness(self):
		finishes = self.layout["surface"]["finishes"]
		top = np.array([self.texel(s, 0.0, self.surface) for s in np.linspace(40, 55, 30)])
		np.testing.assert_allclose(top.mean(0)[1:], finishes["paint"], atol=0.04)
		# over all eight: the roughness wanders by `mottle`, which one small fin alone samples unevenly
		blades = np.concatenate([self.across(f"{kind}_{side}", self.surface) for kind in ("fin", "wing") for side in ("upper_right", "upper_left", "lower_right", "lower_left")])
		np.testing.assert_allclose(np.median(blades, 0)[1:], finishes["fin"], atol=0.03)

	def test_the_occlusion_is_in_the_surface_map_and_not_in_the_colour(self):
		shade, tone = self.across("fittings", self.surface)[:, 0], self.across("fittings", self.atlas) @ [0.2126, 0.7152, 0.0722]
		grey = np.abs(tone / float(self.paint @ [0.2126, 0.7152, 0.0722]) - 1) < 0.35   # those painted, not the metal
		dim, lit = grey & (shade < 0.6), grey & (shade > 0.9)
		self.assertGreater(min(dim.sum(), lit.sum()), 5)
		self.assertGreater(np.median(tone[dim]), 0.93 * np.median(tone[lit]))

	def test_the_wings_and_control_fins_are_bare_metal(self):
		for name in ("fin_upper_right", "wing_lower_left"):
			np.testing.assert_allclose(np.median(self.across(name, self.atlas), 0), np.array(self.layout["finishes"]["fin"]) / 255, atol=0.06, err_msg=name)

	def test_the_designation_is_lettered_on_both_sides_and_not_on_top(self):
		box = next(s for s in self.layout["markings"]["stencils"] if s.get("text") == ["AIM-120C-7"])
		(s0, s1), (a0, a1) = box["station"], box["arc"]
		grid = [(s, math.degrees(a / 3.5)) for s in np.linspace(s0 + 0.1, s1 - 0.1, 40) for a in np.linspace(a0 + 0.1, a1 - 0.1, 6)]
		self.assertGreater(self.share([(s, 270 + d) for s, d in grid]), 0.15)   # the left side
		self.assertGreater(self.share([(s, 90 - d) for s, d in grid]), 0.15)    # the right
		self.assertLess(self.share([(s, d - 30) for s, d in grid]), 0.02)       # the top, clear of it

	def test_a_joint_rings_the_body(self):
		# a line about a texel wide: darker all round than the paint beside it,
		# but under the harness cover, where no skin is built
		layout = json.loads((HERE / "facts.json").read_text())["layout"]["aim120c"]
		harness = next(s for s in layout["fittings"]["value"] if s["name"] == "harness")
		under = math.degrees(math.asin(harness["width"] / 2 / (json.loads((HERE / "facts.json").read_text())["aim120c"]["diameter"]["value"] / 2))) + 1
		rolls = [r for r in np.arange(1, 360, 7) if abs((r - harness["roll"] + 180) % 360 - 180) > under]
		lum = lambda station: np.array([np.dot(self.texel(station, roll), [0.2126, 0.7152, 0.0722]) for roll in rolls])
		ring, beside = lum(134.0), lum(132.5)
		self.assertLess(ring.mean(), 0.85 * beside.mean())
		self.assertGreater(np.mean(ring < 0.95 * beside), 0.8)

	def test_the_plain_paint_is_the_paint_in_good_condition(self):
		# along the top, clear of the markings and the lugs, the atlas is the
		# measured paint under light wear
		top = np.array([self.texel(s, 0.0) for s in np.linspace(40, 55, 30)])
		np.testing.assert_allclose(top.mean(0), self.paint, atol=0.12)
		self.assertLess(np.abs(top - top.mean(0)).max(), 0.08)


class Sheet:
	# A painted build's sheet, linear, beside the bakes it was painted from,
	# rows from the bottom as the bakes have them, and each finish's faces: (the
	# node, the finish, its triangles' corners on the sheet in texels, their
	# corners on the missile in Blender's axes, metres)
	def __init__(self, glb, kept):
		j, b, base, _ = glb_parts(glb)
		self.bakes = dict(np.load(kept))
		self.texel, self.size = float(self.bakes["texel"]), len(self.bakes["part"])
		paint = next(m for m in j["materials"] if m["name"] == "paint")["pbrMetallicRoughness"]["baseColorTexture"]["index"]
		view = j["bufferViews"][j["images"][j["textures"][paint]["source"]]["bufferView"]]
		start = base + view.get("byteOffset", 0)
		self.encoded = np.asarray(Image.open(io.BytesIO(b[start : start + view["byteLength"]])).convert("RGB"), float)[::-1] / 255
		model = verify.Model(glb)
		places = {n["name"]: k for k, n in enumerate(j["nodes"])}
		above = {child: k for k, n in enumerate(j["nodes"]) for child in n.get("children", [])}
		self.faces = []
		for name, k in places.items():
			if "mesh" not in j["nodes"][k]:
				continue
			at, up = np.zeros(3), k
			while up is not None:   # at rest every node only stands off its parent
				at, up = at + j["nodes"][up].get("translation", [0, 0, 0]), above.get(up)
			for (triangles, finish), uvs in zip(model.meshes[j["nodes"][k]["mesh"]], model.uvs[j["nodes"][k]["mesh"]]):
				if finish == "glass":
					continue
				p = triangles + at
				self.faces.append((name, finish, np.stack([uvs[..., 0], 1 - uvs[..., 1]], -1) * self.size, np.stack([p[..., 0], -p[..., 2], p[..., 1]], -1)))

	def reads(self):
		# Every texel the lookups on the faces read, the four round each point as
		# bilinear filtering takes them: (node, finish, rows, columns, how far
		# the texel's place on the missile lies from the point read, in texels
		# of that face's own size), points no more than half a texel apart along
		# each face's shortest side and out to its far corner
		for name, finish, corners, places in self.faces:
			short = np.linalg.norm(corners - np.roll(corners, -1, 1), axis=2).argmin(1)
			corners, places = (some[np.arange(len(some))[:, None], (short[:, None] + np.arange(3)) % 3] for some in (corners, places))
			sides = lambda some: np.stack([some[:, 1] - some[:, 0], some[:, 2] - some[:, 0]], -1)
			flat, solid = sides(corners), sides(places)
			with np.errstate(divide="ignore", invalid="ignore"):
				across = np.stack([np.stack([flat[:, 1, 1], -flat[:, 0, 1]], -1), np.stack([-flat[:, 1, 0], flat[:, 0, 0]], -1)], 1) / np.linalg.det(flat)[:, None, None]
				step = np.nan_to_num(np.linalg.norm(solid @ across, axis=(1, 2)), nan=np.inf)   # metres a texel
			most = 2 ** np.ceil(np.log2(np.maximum(np.linalg.norm(flat, axis=1) / 0.5, 1))).astype(int)
			for n in np.unique(most, axis=0):
				i, k = np.meshgrid(np.arange(n[0] + 1) / n[0], np.arange(n[1] + 1) / n[1])
				share = np.stack([i, k], -1)[i + k <= 1]
				some = np.flatnonzero((most == n).all(1))
				for some in np.array_split(some, max(1, len(some) * len(share) // 200000)):
					at = corners[some, None, 0] + np.einsum("pk,fck->fpc", share, flat[some]) - 0.5
					point = places[some, None, 0] + np.einsum("pk,fck->fpc", share, solid[some])
					first = np.floor(at).astype(int)
					for corner in ((0, 0), (0, 1), (1, 0), (1, 1)):
						x, y = (first + corner).clip(0, self.size - 1).transpose(2, 0, 1)
						used = np.abs(1 - np.abs(at - first - corner)).prod(-1) > 0.05
						off = np.linalg.norm(self.bakes["where"][y, x] - point, axis=-1) / step[some, None]
						yield name, finish, y[used], x[used], off[used]

	def strays(self):
		# How many texels the lookups read, to the edges of every face and in its
		# thinnest corner, that they should not, by node and finish: those of the
		# sheet between the islands, which is filled with the plain paint, so that
		# a painted face may, and those of another place on the missile
		part, empty, astray = np.rint(self.bakes["part"]), {}, {}
		for node, finish, y, x, off in self.reads():
			for some, bad in ((empty, (part[y, x] == 0) & (finish != "paint")), (astray, (part[y, x] > 0) & (off > 4))):
				if bad.any():
					some.setdefault((node, finish), set()).update((y[bad] * self.size + x[bad]).tolist())
		return tuple({key: len(texels) for key, texels in some.items()} for some in (empty, astray))

	def seen(self, stations, roll):
		# The body's skin at each station along a roll as a lookup reads the
		# sheet there, linear red, green and blue; NaN where no skin is built
		corners, places = (np.concatenate(some) for some in list(zip(*(face for face in self.faces if face[0] == "body")))[2:])
		centre, reach = float(self.bakes["centre"]), np.hypot(*places[..., 1:].T).max()
		at = centre - places[..., 0] / INCH
		near = (at.max(1) >= stations[0]) & (at.min(1) <= stations[-1])
		corners, places, a = corners[near], places[near], math.radians(roll)
		way, u, v = np.array([0, -math.sin(a), math.cos(a)]), places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]
		p, out = np.cross(way, v), np.full((len(stations), 3), np.nan)
		across = np.einsum("ij,ij->i", u, p)
		across[np.abs(across) < 1e-15] = np.nan   # a face along the line of sight
		for n, station in enumerate(stations):
			t = np.array([(centre - station) * INCH, 0, 0]) - places[:, 0]
			q = np.cross(t, u)
			s, r, far = np.einsum("ij,ij->i", t, p) / across, q @ way / across, np.einsum("ij,ij->i", v, q) / across
			on = np.flatnonzero((s >= -1e-9) & (r >= -1e-9) & (s + r <= 1 + 1e-9) & (far > 0.4 * reach))   # a line down an edge meets its faces
			if len(on):
				k = on[far[on].argmax()]
				x, y = corners[k, 0] + s[k] * (corners[k, 1] - corners[k, 0]) + r[k] * (corners[k, 2] - corners[k, 0]) - 0.5
				i, j = int(np.floor(x)), int(np.floor(y))
				four = self.encoded[j : j + 2, i : i + 2]
				four = np.where(four <= 0.04045, four / 12.92, ((four + 0.055) / 1.055) ** 2.4)
				out[n] = np.einsum("a,b,abc->c", [1 - (y - j), y - j], [1 - (x - i), x - i], four)
		return out


class AtlasTest(unittest.TestCase):
	# The sheet itself, on both missiles, and on the AIM-120C with a ramp let
	# into its belly whose columns reach over the sheet's cuts, as no real
	# round's do: the Harpoon's own ramp is tested with it
	RAMP = {"roll": 180, "reach": 50, "rows": [[60.0, 11.0, 0.0], [61.4, 12.2, 0.22], [74.0, 27.0, 0.9], [76.0, 27.5, 0.9], [76.1, 27.5, 0.0]]}

	@classmethod
	def setUpClass(cls):
		folder = Path(BUILT["dir"].name)
		facts = json.loads((HERE / "facts.json").read_text())
		nine, _ = build("nine", "--bakes", str(folder / "nine.npz"), missile="aim9m")
		cls.sheets = {"aim9m": Sheet(nine, folder / "nine.npz"), "aim120c": Sheet(BUILT["glb"], folder / "m.npz")}
		cls.layouts = {name: {k: v["value"] if isinstance(v, dict) and "value" in v else v for k, v in facts["layout"][name].items()} for name in cls.sheets}
		facts["layout"]["aim120c"]["ramp"] = {"value": cls.RAMP, "measured": "a test"}
		(folder / "sunk.json").write_text(json.dumps(facts))
		sunk, _ = build("sunk", "--bakes", str(folder / "sunk.npz"), "--facts", str(folder / "sunk.json"))
		cls.sheets["sunk"] = Sheet(sunk, folder / "sunk.npz")

	def test_every_lookup_reads_the_place_it_looks_at(self):
		for name, sheet in self.sheets.items():
			empty, astray = sheet.strays()
			self.assertEqual(empty, {}, f"{name}: between the islands")
			self.assertEqual(astray, {}, f"{name}: of another place")

	def test_every_texel_a_fitting_reads_wears_its_own_finish(self):
		# creases included: no texel a lookup on a fitting's face reads is the
		# plain paint's that fills the sheet between the islands, brighter than
		# the finish by more than JPEG itself makes it, saving the same sheet
		# with those texels the finish's own colour
		for name, finishes in (("aim9m", ("metal", "bare", "bracket", "wheel")), ("aim120c", ("metal",))):
			sheet, own = self.sheets[name], self.sheets[name].encoded.copy()
			looks = {finish: np.array(self.layouts[name]["finishes"][finish]) / 255 for finish in finishes}
			reads = {finish: np.zeros((sheet.size, sheet.size), bool) for finish in finishes}
			for _, finish, y, x, _ in sheet.reads():
				if finish in reads:
					reads[finish][y, x] = True
			for finish, at in reads.items():
				self.assertGreater(at.sum(), 100, f"{name} {finish}")
				own[at] = looks[finish]
			saved = io.BytesIO()
			Image.fromarray((own * 255 + 0.5).astype(np.uint8)).save(saved, "JPEG", quality=90, subsampling=0)   # as build.py saves it
			saved = np.asarray(Image.open(saved).convert("RGB"), float) / 255
			for finish, at in reads.items():
				self.assertLess(float((sheet.encoded[at] - looks[finish]).max()), float((saved[at] - looks[finish]).max()) + 0.05, f"{name} {finish}")

	def test_a_bands_edge_lies_at_its_station_all_round_the_body(self):
		# by how much of the skin near it wears the paint behind it, at each
		# roll, wherever its texels lie on each piece of the sheet; but for the
		# edges a joint's line runs beside, and between paints as light
		sheet, layout, off = self.sheets["aim9m"], self.layouts["aim9m"], []
		steps = np.linspace(-3.5, 3.5, 57) * sheet.texel
		for edge in sorted({edge for start, end, _ in layout["bands"] for edge in (start, end)}):
			if min(abs(edge - seam) for seam in layout["markings"]["seams"]) < 5 * sheet.texel:
				continue
			at = []
			for roll in np.arange(1.0, 360, 4):
				colour = sheet.seen(edge + steps, roll)
				ahead, behind = np.median(colour[:8], 0), np.median(colour[-8:], 0)
				if (behind - ahead) @ (behind - ahead) > 0.02:
					at.append(steps[-1] - float(((colour - ahead) @ (behind - ahead) / ((behind - ahead) @ (behind - ahead))).sum()) * (steps[1] - steps[0]))
			if len(at) > 40:
				off.append(float(np.sqrt(np.mean(np.square(at)))) / sheet.texel)
		self.assertGreater(len(off), 6)
		self.assertLess(np.mean(off), 0.15, np.round(off, 3))

	def test_a_joint_is_drawn_whole_where_the_sheet_is_cut(self):
		# the sheet cuts the skin at the joints, so half of each one's line lies
		# on either piece: all round the body it takes as much light as anywhere
		sheet, seams = self.sheets["aim9m"], self.layouts["aim9m"]["markings"]["seams"]
		steps, line = np.linspace(-4, 4, 33) * sheet.texel, []
		for seam in seams:
			for roll in np.arange(2.5, 360, 7.5):
				light = sheet.seen(seam + steps, roll) @ [0.2126, 0.7152, 0.0722]
				if np.isnan(light).any():
					continue
				beside = np.interp(steps, [-3 * sheet.texel, 3 * sheet.texel], [np.median(light[:6]), np.median(light[-6:])])
				line.append(float((1 - light / beside).sum() * (steps[1] - steps[0])))
		line = np.array(line)
		self.assertGreater(len(line), 100)
		self.assertGreater(float(np.percentile(line, 2)), 0.4 * float(np.median(line)), np.sort(line).round(4)[:12])


def changed(change):
	# A copy of the facts, changed in place by `change`
	facts = json.loads((HERE / "facts.json").read_text())
	change(facts)
	return facts


class CacheTest(unittest.TestCase):
	# The atlas kept between builds (build.py --cache), on the AIM-9M, the
	# quicker build: the cache changes nothing about the model; a build whose
	# parts, unwrap and colours are unchanged takes its UVs and bakes from the
	# cache and makes the same model, byte for byte; a change to the paint
	# alone bakes nothing again; a change to anything the bakes come from (the
	# shape, a colour they lay, the unwrap's seams, length and pieces, the
	# atlas's size, the parts' indices, the code) bakes again. Each case
	# builds against its own copy of the cache the first build left, so none
	# hangs on what another kept or let go
	@classmethod
	def setUpClass(cls):
		cls.plain = cls.build("plain", cache=False)
		cls.first = cls.build("first", cache=False, into=Path(BUILT["dir"].name) / "cache")

	@classmethod
	def build(cls, name, facts=None, cache=True, edit=None, into=None):
		# cache: whether to build against a copy of the first build's cache;
		# into: a cache folder of its own. edit: (old, new), built from a copy
		# of build.py beside it with the line changed, so it finds the facts and
		# the shared modules as it does
		folder = Path(BUILT["dir"].name)
		glb, points = folder / f"{name}.glb", folder / f"{name}.json"
		if cache:
			into = folder / f"{name}-cache"
			shutil.copytree(folder / "cache", into)
		options = ["--cache", str(into)] if into else []
		if facts is not None:
			(folder / f"{name}-facts.json").write_text(json.dumps(facts))
			options += ["--facts", str(folder / f"{name}-facts.json")]
		script = HERE / "build.py"
		if edit:
			source = script.read_text()
			if source.count(edit[0]) != 1:
				raise RuntimeError(f"{name}: the line to change is not in build.py once")
			script = HERE / f".cache-{os.getpid()}-{name}.py"
			script.write_text(source.replace(*edit))
		try:
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script), "--",
				"aim9m", str(glb), str(points), *options], capture_output=True, text=True)
		finally:
			if edit:
				script.unlink()
		if run.returncode or "Traceback" in run.stdout + run.stderr:
			raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
		return glb.read_bytes(), re.findall(r"^bakes aim9m: (baked|from the cache)", run.stdout, re.M)

	def bakes(self, name, change=None, edit=None):
		_, said = self.build(name, changed(change) if change else None, edit=edit)
		self.assertEqual(said, ["baked"])

	def test_the_cache_changes_nothing(self):
		self.assertEqual(self.plain[1], ["baked"])
		self.assertEqual(self.first[1], ["baked"])
		self.assertEqual(self.first[0], self.plain[0])

	def test_an_unchanged_build_takes_the_bakes_from_the_cache(self):
		again, said = self.build("again")
		self.assertEqual(said, ["from the cache"])
		self.assertEqual(again, self.first[0])

	def test_the_paint_alone_bakes_nothing_again(self):
		# a window of the markings wider
		model, said = self.build("painted", changed(lambda f: f["layout"]["aim9m"]["markings"]["value"]["windows"][0].update(radius=1.0)))
		self.assertEqual(said, ["from the cache"])
		self.assertNotEqual(model, self.first[0])

	def test_a_material_without_a_finish_is_refused(self):
		with self.assertRaisesRegex(RuntimeError, "no finish for clamp"):
			self.build("unfinished", changed(lambda f: f["layout"]["aim9m"]["surface"]["value"]["finishes"].pop("clamp")))

	def test_the_shape_bakes_again(self):
		# the wings' tip chord moved aft an inch
		self.bakes("shaped", lambda f: f["layout"]["aim9m"]["wings"]["value"]["outline"][1].__setitem__(0, 96.7))

	def test_a_colour_the_bakes_lay_bakes_again(self):
		# the body's grey lighter: the albedo bake lays it
		self.bakes("coloured", lambda f: f["layout"]["aim9m"]["paint"].update(value=[110, 114, 127]))

	def test_the_unwraps_seams_bake_again(self):
		self.bakes("seamed", lambda f: f["layout"]["aim9m"]["markings"]["value"]["seams"].__setitem__(0, 28.0))

	def test_the_unwraps_length_bakes_again(self):
		# the length the body's last piece ends at, which the profile does not reach
		self.bakes("lengthened", lambda f: f["aim9m"]["length"].update(value=f["aim9m"]["length"]["value"] + 0.5))

	def test_the_atlas_size_bakes_again(self):
		self.bakes("sized", lambda f: f["layout"]["aim9m"]["atlas"].update(value=512))

	def test_the_unwraps_pieces_bake_again(self):
		self.bakes("pieced", edit=("PIECE = 36.0\n", "PIECE = 30.0\n"))

	def test_the_parts_indices_bake_again(self):
		# the fittings baked as the fins' part
		self.bakes("indexed", edit=('else painting.PARTS["fittings"] if o.name == "fittings"', 'else painting.PARTS["fin"] if o.name == "fittings"'))

	def test_the_code_bakes_again(self):
		self.bakes("unwrapped", edit=('shape_method="AABB")   # by their boxes', 'shape_method="AABB")   # by their own boxes'))


if __name__ == "__main__":
	unittest.main()
