# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the BLU-111 with Blender and probes it: its lugs, switch, sensor and
# blades by points their shapes make solid and points they leave empty, each
# tested against the built mesh by its winding number; every closed island
# turned outward; no face left that no view can see; its paint, by the atlas
# the case's own UVs show where the bands and stencils lie; and the atlas's
# cache, on builds at a smaller atlas.
#
# usage: python3 /home/alistair/mochi/claude/scripts/heavy.py 4 -- timeout 3600 python3 -I test_build.py
import io, json, math, os, re, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402

INCH = 0.0254
FACTS = json.loads((HERE / "facts.json").read_text())


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def plain(entry):
	# a layout entry as build.py reads it: each {"value": ...} its value, each
	# other table its keys' plain values (texts dropped)
	if isinstance(entry, dict):
		if "value" in entry:
			return entry["value"]
		return {k: plain(v) for k, v in entry.items() if not isinstance(v, str)}
	return entry


LAYOUT = plain(FACTS["layout"]["blu111"])
SPEC = FACTS["blu111"]
LUGS = [value(LAYOUT["lug"]), value(LAYOUT["lug"]) + value(SPEC["lugs"]["spacing"])]
CHARGING = LUGS[0] + value(SPEC["charging"])


def monotone(knots):
	# the build's monotone cubic (Fritsch-Carlson) through (station, radius)
	# knots, held level past its ends: the case's and the cone's radii
	x, y = np.array(knots, float).T
	h, d = np.diff(x), np.diff(y) / np.diff(x)
	m = np.zeros(len(x))
	m[0], m[-1] = d[0], d[-1]
	for i in range(1, len(x) - 1):
		if d[i - 1] * d[i] > 0:
			w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
			m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

	def radius(s):
		if s <= x[0]:
			return float(y[0])
		if s >= x[-1]:
			return float(y[-1])
		i = int(np.searchsorted(x, s) - 1)
		t = (s - x[i]) / h[i]
		return float((2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * h[i] * m[i] + (-2 * t ** 3 + 3 * t ** 2) * y[i + 1] + (t ** 3 - t ** 2) * h[i] * m[i + 1])

	return radius


CASE = monotone(LAYOUT["profile"])
CONE = monotone(LAYOUT["fin"]["cone"])


def winding(triangles, point):
	# How many times the closed surfaces wind round the point: 1 inside one
	# solid, 0 outside them all (the solid angle of every triangle, summed)
	a, b, c = (triangles[:, k] - point for k in range(3))
	la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
	top = np.einsum("ij,ij->i", a, np.cross(b, c))
	bottom = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
	return float(np.sum(2 * np.arctan2(top, bottom)) / (4 * math.pi))


BUILT = {}


def build(name, *options, script=None):
	glb, points = Path(BUILT["dir"].name) / f"{name}.glb", Path(BUILT["dir"].name) / f"{name}.json"
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code", "1", "-P", str(script or HERE / "build.py"), "--",
		"blu111", str(glb), str(points), *options], capture_output=True, text=True)
	if run.returncode or "Traceback" in run.stdout + run.stderr:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return glb, points, run.stdout


def setUpModule():
	# the BLU-111 as it ships, painted, and its shape alone with every part a
	# closed solid (a draft that keeps the faces no view can see), for the probes
	BUILT["dir"] = tempfile.TemporaryDirectory()
	BUILT["glb"], BUILT["points"], BUILT["log"] = build("m")
	BUILT["document"] = json.loads(BUILT["points"].read_text())
	BUILT["whole"], _, _ = build("whole", "--draft", "--whole")


def tearDownModule():
	BUILT["dir"].cleanup()


class ShapeTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		document = BUILT["document"]
		cls.parts = verify.Model(str(BUILT["whole"])).parts(verify.pose(document["joints"], {"hung": 1}))
		cls.centre = document["frame"]["origin"]["station"]
		model = verify.Model(str(BUILT["whole"]))
		cls.finishes = {name: model.parts(verify.pose(document["joints"], {"hung": 1}), {name}) for name in ("paint", "sensor", "collar", "metal", "red", "brass", "fin")}

	def at(self, station, across, up):
		# a point inches aft of the nose face, to the right and above the axis, in the model's metres
		return np.array([(self.centre - station) * INCH, up * INCH, across * INCH])

	def solid(self, finish, node, station, across, up):
		return winding(self.finishes[finish][node], self.at(station, across, up)) > 0.5

	def test_the_winding_number_tells_inside_from_outside(self):
		cube = np.array([[[0, 0, 0], [1, 1, 0], [1, 0, 0]], [[0, 0, 0], [0, 1, 0], [1, 1, 0]], [[0, 0, 1], [1, 0, 1], [1, 1, 1]], [[0, 0, 1], [1, 1, 1], [0, 1, 1]],
			[[0, 0, 0], [1, 0, 0], [1, 0, 1]], [[0, 0, 0], [1, 0, 1], [0, 0, 1]], [[0, 1, 0], [1, 1, 1], [1, 1, 0]], [[0, 1, 0], [0, 1, 1], [1, 1, 1]],
			[[0, 0, 0], [0, 0, 1], [0, 1, 1]], [[0, 0, 0], [0, 1, 1], [0, 1, 0]], [[1, 0, 0], [1, 1, 0], [1, 1, 1]], [[1, 0, 0], [1, 1, 1], [1, 0, 1]]], float)
		self.assertAlmostEqual(abs(winding(cube, np.array([0.5, 0.3, 0.6]))), 1.0, 6)
		self.assertAlmostEqual(winding(cube, np.array([1.5, 0.3, 0.6])), 0.0, 6)

	def test_each_lug_is_pierced_by_its_eye_under_its_crossbar(self):
		lug = SPEC["lug"]
		eye, base, under, height = value(lug["eye"]) / 2, value(lug["width"]) / 2, value(lug["crossbar"]), value(lug["height"])
		for station in LUGS:
			top = CASE(station)
			self.assertFalse(self.solid("metal", "body", station, 0.0, top + under / 2), f"{station}: the eye")
			self.assertTrue(self.solid("metal", "body", station, 0.0, top + (under + height) / 2), f"{station}: the crossbar")
			for side in (1, -1):
				self.assertTrue(self.solid("metal", "body", station, side * (eye + base) / 2, top + under / 2), f"{station}: a leg")
				self.assertFalse(self.solid("metal", "body", station, side * (base + 0.05), top + under / 2), f"{station}: beside the head")
			self.assertFalse(self.solid("metal", "body", station, 0.0, top + height + 0.03), f"{station}: over the crown")

	def test_each_lug_is_its_side_outline_thick(self):
		# seen from the side, the bail drafted from its crown's round down to
		# where the flare widens it to the base: the flare at half the kink's
		# height, the draft where a bail without it would meet the flare (the
		# height a lug drawn without draft parts from the drawing most), and
		# the crown's round
		lug = SPEC["lug"]
		base, height, bail = value(lug["width"]) / 2, value(lug["height"]), value(lug["blade"]) / 2
		draft, flare = math.tan(math.radians(value(lug["draft"]))), 1 / math.tan(math.radians(value(lug["flare"])))
		crown = height - bail
		kink = (base - bail - draft * crown) / (flare - draft)
		leg = (value(lug["eye"]) / 2 + base) / 2   # across, the middle of a leg: under the crossbar the eye is open
		for station in LUGS:
			top = CASE(station)
			straight = (base - bail) / flare
			for z, across, half in ((kink / 2, leg, base - flare * kink / 2), (straight, 0.0, bail + draft * (crown - straight)), (crown + bail / 2, 0.0, bail * math.sqrt(0.75))):
				for side in (1, -1):
					self.assertTrue(self.solid("metal", "body", station + side * (half - 0.02), across, top + z), f"{station}: inside at {z:.2f}")
					self.assertFalse(self.solid("metal", "body", station + side * (half + 0.02), across, top + z), f"{station}: outside at {z:.2f}")

	def test_the_lugs_and_switch_stand_in_the_case(self):
		# the lugs' legs and the switch's red ring run under the case's top
		# line, so no light shows under them
		sink = LAYOUT["lugsink"]
		for station in LUGS:
			point = (station, 0.6, CASE(station) - sink / 2)
			self.assertTrue(self.solid("metal", "body", *point), f"{station}: the leg's foot")
			self.assertTrue(self.solid("paint", "body", *point), f"{station}: the case round it")
		# the red ring's foot at its rim, beside the switch, where the case's
		# skin has fallen furthest below its top line
		ring, unit = LAYOUT["charging"]["parts"][0], LAYOUT["charging"]["parts"][-1]
		foot = (CHARGING, ring["radius"] - 0.02, CASE(CHARGING) + ring["bottom"] + 0.005)
		self.assertTrue(self.solid("red", "body", *foot), "the red ring's foot")
		self.assertTrue(self.solid("paint", "body", *foot), "the case round the red ring's foot")
		self.assertTrue(self.solid("brass", "body", CHARGING, 0.0, CASE(CHARGING) + unit["top"] - 0.05))
		self.assertFalse(self.solid("brass", "body", CHARGING, 0.0, CASE(CHARGING) + unit["top"] + 0.05))

	def test_the_sensor_stands_ahead_of_the_nose_face_and_into_its_well(self):
		sensor = LAYOUT["sensor"]
		(spring, tip), skirt, thick = sensor["dome"], sensor["skirt"], sensor["collar"]
		wide = value(SPEC["sensor"]["diameter"]) / 2
		self.assertTrue(self.solid("sensor", "body", -tip + 0.05, 0.0, 0.0), "just behind the dome's tip")
		self.assertFalse(self.solid("sensor", "body", -tip - 0.05, 0.0, 0.0), "ahead of its tip")
		self.assertTrue(self.solid("sensor", "body", -spring + 0.1, 0.0, skirt - 0.05), "its skirt behind the dome's spring")
		self.assertFalse(self.solid("sensor", "body", -spring + 0.1, 0.0, skirt + 0.05), "outside its skirt")
		self.assertFalse(self.solid("sensor", "body", -(spring + tip) / 2, 0.0, skirt - 0.05), "outside its dome, where the skirt would run on")
		self.assertTrue(self.solid("collar", "body", -thick / 2, wide - 0.05, 0.0), "its collar's rim")
		self.assertFalse(self.solid("collar", "body", -thick / 2, wide + 0.05, 0.0), "outside its collar")
		self.assertFalse(self.solid("collar", "body", -thick - 0.05, wide - 0.1, 0.0), "ahead of its collar")
		# its rim steps in round each boss, an eighth of a turn from a tab
		eighth = math.sqrt(0.5)
		step = sensor["lobes"]["step"]
		self.assertFalse(self.solid("collar", "body", -thick / 2, (wide - 0.05) * eighth, (wide - 0.05) * eighth), "in the rim's recess round a boss")
		self.assertTrue(self.solid("collar", "body", -thick / 2, (wide - step - 0.05) * eighth, (wide - step - 0.05) * eighth), "the collar under that recess")
		self.assertTrue(self.solid("paint", "body", 0.05, 0.0, 2.4), "the case's face behind it")
		# a tab at the top, to the collar's rim and sloping to the skirt, and a
		# screw boss an eighth of a turn round
		tabs, bosses = sensor["tabs"], sensor["bosses"]
		self.assertTrue(self.solid("sensor", "body", -thick - tabs["length"] / 2, 0.0, wide - 0.15), "the top tab")
		self.assertFalse(self.solid("sensor", "body", -thick - tabs["length"] / 2, tabs["width"] / 2 + 0.1, wide - 0.15), "beside the top tab")
		self.assertFalse(self.solid("sensor", "body", -thick - tabs["length"] - tabs["ramp"] + 0.05, 0.0, wide - 0.15), "over the tab's slope")
		crown = skirt + bosses["height"] - 0.05
		gap, deep = bosses["pocket"]
		self.assertTrue(self.solid("sensor", "body", -thick - (bosses["length"] - deep) / 2, crown * eighth, crown * eighth), "a screw boss")
		self.assertFalse(self.solid("sensor", "body", -thick - bosses["length"] - 0.2, crown * eighth, crown * eighth), "ahead of the boss")
		# its pocket open at the front between two cheeks
		within = -thick - bosses["length"] + deep / 2
		cheek = (gap + bosses["width"]) / 4
		self.assertFalse(self.solid("sensor", "body", within, crown * eighth, crown * eighth), "in the boss's pocket")
		self.assertTrue(self.solid("sensor", "body", within, (crown + cheek) * eighth, (crown - cheek) * eighth), "the pocket's cheek")
		# a rib along the skirt's top ahead of the tab, and none half a pitch round
		ribs = sensor["ribs"]
		along, crest = -(ribs["span"][0] + ribs["span"][1]) / 2, skirt + ribs["depth"] / 2
		half = math.radians(180 / ribs["count"])
		self.assertTrue(self.solid("sensor", "body", along, 0.0, crest), "the top rib")
		self.assertFalse(self.solid("sensor", "body", along, crest * math.sin(half), crest * math.cos(half)), "between two ribs")
		self.assertFalse(self.solid("sensor", "body", -ribs["span"][1] - 0.1, 0.0, crest), "ahead of the rib")
		self.assertFalse(self.solid("sensor", "body", -ribs["span"][1] + 0.05, 0.0, skirt + ribs["depth"] - 0.01), "over the rib's sloping end")
		# in the well: its neck, and its body to the cited length behind its tip
		depth, neck = sensor["neck"]
		end = value(SPEC["sensor"]["length"]) - tip
		self.assertTrue(self.solid("collar", "body", depth / 2, 0.0, neck - 0.1), "its neck in the well")
		self.assertTrue(self.solid("sensor", "body", end - 0.1, 0.0, sensor["body"] - 0.1), "its body's end")
		self.assertFalse(self.solid("sensor", "body", end + 0.1, 0.0, sensor["body"] - 0.1), "behind its body's end")
		self.assertTrue(self.solid("paint", "body", end - 0.1, 0.0, sensor["body"] - 0.1), "the case round its body")

	def test_each_blade_is_its_sheet_thick_and_rooted_in_the_cone(self):
		half = LAYOUT["fin"]["blades"]["thickness"] / 2
		for roll in (45, 135, 225, 315):
			a = math.radians(roll)
			span, normal = np.array([math.sin(a), math.cos(a)]), np.array([math.cos(a), -math.sin(a)])

			def point(station, off, across):
				p = span * off + normal * across   # (to the right, up)
				return station, float(p[0]), float(p[1])

			for across, solid in ((half - 0.02, True), (half + 0.02, False), (-half + 0.02, True), (-half - 0.02, False)):
				self.assertEqual(self.solid("fin", "fin", *point(80.0, 5.0, across)), solid, f"{roll}: {across:+.2f} in off the blade's plane")
			root = point(80.0, CONE(80.0) - 0.05, 0.0)
			self.assertTrue(self.solid("fin", "fin", *root), f"{roll}: the root inside the blade")
			self.assertFalse(self.solid("fin", "fin", *point(80.0, 7.7, 0.0)), f"{roll}: past the tip")

	def test_every_closed_island_faces_outward(self):
		# each island's signed volume, its corners welded where the export
		# splits them at sharp edges and seams
		for name, tris in self.parts.items():
			corners = tris.reshape(-1, 3)
			_, welded = np.unique(np.round(corners / 1e-6).astype(np.int64), axis=0, return_inverse=True)
			welded = welded.ravel().reshape(-1, 3)
			parent = list(range(welded.max() + 1))

			def find(i):
				while parent[i] != i:
					parent[i] = parent[parent[i]]
					i = parent[i]
				return i

			for a, b, c in welded:
				for x, y in ((a, b), (b, c)):
					rx, ry = find(x), find(y)
					if rx != ry:
						parent[rx] = ry
			island = np.array([find(a) for a in welded[:, 0]])
			for key in np.unique(island):
				t = tris[island == key]
				middle = t.reshape(-1, 3).mean(0)
				volume = float(np.einsum("ij,ij->i", t[:, 0] - middle, np.cross(t[:, 1] - middle, t[:, 2] - middle)).sum() / 6)
				self.assertGreater(volume, 0, f"{name}: an island of {len(t)} triangles faces inward")


def hidden(glb):
	# the triangles no view can see that a model keeps (../hidden.py), per
	# part: [triangles, square inches]
	run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE.parent / "hidden.py"), "--", str(glb), str(BUILT["points"])],
		capture_output=True, text=True)
	line = next((l for l in run.stdout.splitlines() if l.startswith("hidden ")), None)
	if run.returncode or line is None:
		raise RuntimeError(run.stdout[-3000:] + run.stderr[-3000:])
	return json.loads(line[len("hidden ") :])


class HiddenTest(unittest.TestCase):
	def test_no_face_lies_inside_or_against_another_part(self):
		self.assertEqual(hidden(BUILT["glb"]), {})

	def test_the_parts_whole_hide_what_the_build_leaves_out(self):
		# the lugs' feet and the switch's ring under the case's skin, the
		# sensor's neck and body in its well, the blades' roots in the cone
		found = hidden(BUILT["whole"])
		for part in ("body", "fin"):
			self.assertIn(part, found)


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
		k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
		start = base + v.get("byteOffset", 0) + a.get("byteOffset", 0)
		return np.frombuffer(b[start : start + a["count"] * k * width], dtype="<" + kind).reshape(a["count"], k)

	return j, b, base, accessor


def image(j, b, base, index):
	view = j["bufferViews"][j["images"][index]["bufferView"]]
	start = base + view.get("byteOffset", 0)
	return np.asarray(Image.open(io.BytesIO(b[start : start + view["byteLength"]])).convert("RGB"), float) / 255


class PaintTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		j, b, base, accessor = glb_parts(BUILT["glb"])
		cls.json = j
		colour = j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
		cls.atlas = image(j, b, base, j["textures"][colour]["source"])   # the base colour's, whichever image the exporter writes first
		body = next(n for n in j["nodes"] if n.get("name") == "body")
		triangles, uvs = [], []
		for p in j["meshes"][body["mesh"]]["primitives"]:
			index = accessor(p["indices"]).ravel()
			triangles.append(accessor(p["attributes"]["POSITION"])[index].reshape(-1, 3, 3))
			uvs.append(accessor(p["attributes"]["TEXCOORD_0"])[index].reshape(-1, 3, 2))
		cls.triangles, cls.uvs = np.concatenate(triangles), np.concatenate(uvs)
		cls.centre = BUILT["document"]["frame"]["origin"]["station"]
		cls.paint = np.array(LAYOUT["finishes"]["paint"]) / 255

	def hit(self, origin, direction, last=True):
		# the atlas's colour where a ray (inches: station, right, up) meets the
		# body, its outermost crossing (last) or its first
		o = np.array([(self.centre - origin[0]) * INCH, origin[2] * INCH, origin[1] * INCH])
		d = np.array([-direction[0], direction[2], direction[1]], float)
		a, b, c = self.triangles[:, 0], self.triangles[:, 1], self.triangles[:, 2]
		e1, e2 = b - a, c - a
		p = np.cross(d, e2)
		det = np.einsum("ij,ij->i", e1, p)
		ok = np.abs(det) > 1e-12
		inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
		s = o - a
		u = np.einsum("ij,ij->i", s, p) * inv
		q = np.cross(s, e1)
		v = (q @ d) * inv
		t = np.einsum("ij,ij->i", e2, q) * inv
		hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
		if not hit.any():
			raise AssertionError(f"no face along {direction} from {origin}")
		i = int(np.nonzero(hit)[0][np.argmax(t[hit]) if last else np.argmin(t[hit])])
		uv = (1 - u[i] - v[i]) * self.uvs[i, 0] + u[i] * self.uvs[i, 1] + v[i] * self.uvs[i, 2]
		size = self.atlas.shape[0]
		return self.atlas[min(size - 1, int(uv[1] * size)), min(size - 1, int(uv[0] * size))]

	def skin(self, station, roll):
		# the case's skin at (station, roll), by a ray out from the axis
		a = math.radians(roll)
		return self.hit((station, 0.0, 0.0), (0.0, math.sin(a), math.cos(a)))

	@staticmethod
	def yellow(colour):
		return (colour[0] + colour[1]) / 2 - colour[2] > 0.3

	def dark(self, colour):
		weights = [0.2126, 0.7152, 0.0722]
		return float(np.dot(colour, weights)) < 0.5 * float(np.dot(self.paint, weights))

	def test_one_atlas_and_one_normal_map_for_every_material(self):
		self.assertEqual(len(self.json["images"]), 2)
		self.assertEqual({i["mimeType"] for i in self.json["images"]}, {"image/jpeg"})
		self.assertEqual(self.atlas.shape[:2], (LAYOUT["atlas"], LAYOUT["atlas"]))
		colours = {self.json["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"] for m in self.json["materials"]}
		normals = {self.json["textures"][m["normalTexture"]["index"]]["source"] for m in self.json["materials"]}
		self.assertEqual(len(colours), 1)
		self.assertEqual(len(normals), 1)
		self.assertNotEqual(colours, normals)

	def test_the_bands_ring_the_nose(self):
		for band in LAYOUT["bands"]:
			s0, s1 = band["station"]
			for roll in (0, 90, 180, 270):
				self.assertTrue(self.yellow(self.skin((s0 + s1) / 2, roll + 20)), f"band {s0}-{s1} at {roll + 20} deg")
		for station in (2.9, 6.8, 11.5, 20.0):
			for roll in (20, 110, 200, 290):
				self.assertFalse(self.yellow(self.skin(station, roll)), f"{station} at {roll} deg, between the bands")

	def test_the_sensors_collar_covers_the_nose_face(self):
		# looking aft from ahead of the nose, outside the radome's skirt, its
		# ribs, tabs and bosses: the collar's black front, no yellow face
		wide = value(SPEC["sensor"]["diameter"]) / 2
		recess = wide - LAYOUT["sensor"]["lobes"]["step"]
		# over a lobe beside each of three tabs, and in the rim's recess beside a boss
		for roll, off in ((14, wide - 0.08), (104, wide - 0.08), (256, wide - 0.08), (30, recess - 0.08)):
			a = math.radians(roll)
			colour = self.hit((-3.0, off * math.sin(a), off * math.cos(a)), (1.0, 0.0, 0.0), last=False)
			self.assertLess(float(np.max(colour)), 0.2, f"at {roll} deg: {colour}")

	def test_each_boss_wears_its_screws_head(self):
		# looking aft at a screw boss's front, midway up it: bare metal, darker than the radome round it
		sensor = LAYOUT["sensor"]
		middle = sensor["skirt"] + sensor["bosses"]["height"] / 2
		metal, cream = (np.array(LAYOUT["finishes"][name]) / 255 for name in ("metal", "sensor"))
		for roll in (45, 135, 225, 315):
			a = math.radians(roll)
			colour = np.asarray(self.hit((-3.0, middle * math.sin(a), middle * math.cos(a)), (1.0, 0.0, 0.0), last=False), float)
			self.assertLess(float(np.abs(colour - metal).max()), float(np.abs(colour - cream).max()), f"at {roll} deg: {colour}")

	def test_the_stencils_are_on_the_left_alone(self):
		marking = next(m for m in LAYOUT["stencils"] if m["text"][0].startswith("BLU-111"))
		(s0, s1), (a0, a1) = marking["station"], marking["arc"]
		grid = [(s, a) for s in np.linspace(s0 + 0.1, s1 - 0.1, 30) for a in np.linspace(a0 + 0.2, a1 - 0.2, 12)]
		# the arc runs up from each side's middle: the left's at roll 270, the right's at 90
		share = lambda middle, up: np.mean([self.dark(self.skin(s, (middle + up * math.degrees(a / CASE(s))) % 360)) for s, a in grid])
		self.assertGreater(share(270, 1), 0.06)    # the left: lettered
		self.assertLess(share(90, -1), 0.005)      # its mirror on the right: plain

	def test_every_texel_a_fitting_reads_wears_its_own_finish(self):
		# the lugs, the switch's rings and its unit, their creases included:
		# each texel a lookup on one of their faces reads (the four round each
		# point, as bilinear filtering takes them) is the face's own finish,
		# never the coat's that fills the atlas between the islands. The atlas
		# holds each finish under its shading, so no such texel is brighter
		# than the finish, JPEG's slack aside
		j, b, base, accessor = glb_parts(BUILT["glb"])
		names = [m["name"] for m in j["materials"]]
		body = next(n for n in j["nodes"] if n.get("name") == "body")
		size = self.atlas.shape[0]
		seen = {}
		for p in j["meshes"][body["mesh"]]["primitives"]:
			name = names[p["material"]]
			if name not in ("metal", "red", "brass"):
				continue
			uv = accessor(p["attributes"]["TEXCOORD_0"])[accessor(p["indices"]).ravel()].reshape(-1, 3, 2) * size
			read = set()
			for a, b2, c in uv:
				n = int(np.ceil(max(np.linalg.norm(b2 - a), np.linalg.norm(c - a), np.linalg.norm(c - b2)) / 0.5)) + 1
				i, k = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
				keep = i + k <= n
				points = a + np.outer(i[keep] / n, b2 - a) + np.outer(k[keep] / n, c - a)
				corner = np.floor(points - 0.5).astype(int)
				for dx in (0, 1):
					for dy in (0, 1):
						read.update(zip(np.clip(corner[:, 1] + dy, 0, size - 1).tolist(), np.clip(corner[:, 0] + dx, 0, size - 1).tolist()))
			rows, columns = np.array(sorted(read)).T
			seen[name] = float((self.atlas[rows, columns] - np.array(LAYOUT["finishes"][name]) / 255).max())
		self.assertEqual(set(seen), {"metal", "red", "brass"})
		for name, worst in seen.items():
			self.assertLess(worst, 0.08, name)

	def test_the_plain_coat_is_the_measured_coat(self):
		# along the top between the bands and the lugs, the atlas is the
		# measured coating under its shading and light mottle
		top = np.array([self.skin(s, r) for s in np.linspace(14, 24, 20) for r in (-30, 30)])
		np.testing.assert_allclose(top.mean(0), self.paint, atol=0.12)
		self.assertLess(float(np.abs(top - top.mean(0)).max()), 0.1)


def changed(change):
	# A copy of the facts at a small atlas, changed in place by `change`
	facts = json.loads((HERE / "facts.json").read_text())
	facts["layout"]["blu111"]["atlas"]["value"] = 512
	if change:
		change(facts)
	return facts


class CacheTest(unittest.TestCase):
	# The atlas kept between builds (build.py --cache), at a 512 atlas: the
	# cache changes nothing about the model; a build whose parts, unwrap and
	# colours are unchanged takes its UVs and bakes from the cache and makes
	# the same model, byte for byte; a change to the paint alone bakes nothing
	# again; a change to anything the bakes come from bakes again. Each case
	# builds against its own copy of the cache the first build left
	@classmethod
	def setUpClass(cls):
		cls.plain = cls.make("plain", cache=False)
		cls.first = cls.make("first", cache=False, into=Path(BUILT["dir"].name) / "cache")

	@classmethod
	def make(cls, name, change=None, cache=True, edit=None, into=None):
		folder = Path(BUILT["dir"].name)
		if cache:
			into = folder / f"{name}-cache"
			shutil.copytree(folder / "cache", into)
		facts = folder / f"{name}-facts.json"
		facts.write_text(json.dumps(changed(change)))
		options = ["--facts", str(facts)] + (["--cache", str(into)] if into else [])
		script = None
		if edit:
			source = (HERE / "build.py").read_text()
			if source.count(edit[0]) != 1:
				raise RuntimeError(f"{name}: the line to change is not in build.py once")
			script = HERE / f".cache-{os.getpid()}-{name}.py"
			script.write_text(source.replace(*edit))
		try:
			glb, _, log = build(name, *options, script=script)
		finally:
			if script:
				script.unlink()
		return glb.read_bytes(), re.findall(r"^bakes blu111: (baked|from the cache)", log, re.M)

	def bakes(self, name, change=None, edit=None):
		_, said = self.make(name, change, edit=edit)
		self.assertEqual(said, ["baked"])

	def test_the_cache_changes_nothing(self):
		self.assertEqual(self.plain[1], ["baked"])
		self.assertEqual(self.first[1], ["baked"])
		self.assertEqual(self.first[0], self.plain[0])

	def test_an_unchanged_build_takes_the_bakes_from_the_cache(self):
		again, said = self.make("again")
		self.assertEqual(said, ["from the cache"])
		self.assertEqual(again, self.first[0])

	def test_the_paint_alone_bakes_nothing_again(self):
		# the nomenclature a tenth of an inch further aft (a band's ends are
		# the case's rings, so they are its shape)
		model, said = self.make("painted", lambda f: f["layout"]["blu111"]["stencils"]["value"][0]["station"].__setitem__(1, 41.0))
		self.assertEqual(said, ["from the cache"])
		self.assertNotEqual(model, self.first[0])

	def test_the_shape_bakes_again(self):
		# the case's widest knot out a twentieth of an inch
		self.bakes("shaped", lambda f: f["layout"]["blu111"]["profile"]["value"][27].__setitem__(1, 5.53))

	def test_a_colour_the_bakes_lay_bakes_again(self):
		self.bakes("coloured", lambda f: f["layout"]["blu111"]["finishes"]["value"].update(sensor=[190, 190, 170]))

	def test_the_atlas_size_bakes_again(self):
		self.bakes("sized", lambda f: f["layout"]["blu111"]["atlas"].update(value=256))

	def test_the_unwraps_pieces_bake_again(self):
		self.bakes("pieced", edit=("PIECE = 36.0\n", "PIECE = 30.0\n"))

	def test_the_code_bakes_again(self):
		self.bakes("unwrapped", edit=('	bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin=0.006)\n',
			'	bpy.ops.uv.pack_islands(rotate=True, rotate_method="AXIS_ALIGNED", margin=0.006)   # changed\n'))


if __name__ == "__main__":
	unittest.main()
