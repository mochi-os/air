# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for the distant stages' tools (stages.py, farcheck.py): which store joint owns a part, which parts a
# "show" joint hides, and that farcheck fails a set of stages that loses a wing, a store part or a round, or
# lays a part where another belongs, and passes one that does not.
#
# usage: python3 -m unittest discover -s . -p test_stages.py
import io, json, struct, sys, tempfile, unittest, unittest.mock
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import farcheck  # noqa: E402
import stages  # noqa: E402


def box(lo, hi):
	# a closed box's twelve triangles (12, 3, 3), wound outward
	x0, y0, z0 = lo
	x1, y1, z1 = hi
	v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
	faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6), (1, 2, 6), (1, 6, 5), (0, 4, 7), (0, 7, 3)]
	return v[np.array(faces)]


def glb(path, parts, colour=True, paint=None, shades={}):
	# an indexed glTF binary, one node and mesh per part ({name: (n, 3, 3) triangles}), grey vertex colours but for
	# the parts shades names ({name: a colour, with the share of the sky seen after it}), or a material of that grey
	data, views, accessors, meshes, nodes = bytearray(), [], [], [], []

	def add(array, kind, component, target):
		raw = np.ascontiguousarray(array, np.float32 if component == 5126 else np.uint32).tobytes()
		views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target})
		data.extend(raw)
		accessors.append({"bufferView": len(views) - 1, "componentType": component, "count": len(array), "type": kind})
		return len(accessors) - 1

	for name, tris in parts.items():
		points = tris.reshape(-1, 3)
		attributes = {"POSITION": add(points, "VEC3", 5126, 34962)}
		if colour:
			shade = shades.get(name, [0.3, 0.3, 0.3])
			attributes["COLOR_0"] = add(np.tile(shade, (len(points), 1)), f"VEC{len(shade)}", 5126, 34962)
		index = add(np.arange(len(points)), "SCALAR", 5125, 34963)
		meshes.append({"name": name, "primitives": [{"attributes": attributes, "indices": index, **({"material": 0} if paint else {})}]})
		nodes.append({"name": name, "mesh": len(meshes) - 1})
	document = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes,
		"meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}
	if paint: document["materials"] = [{"name": "paint", "pbrMetallicRoughness": {"baseColorFactor": [paint, paint, paint, 1]}}]
	text = json.dumps(document).encode()
	text += b" " * ((4 - len(text) % 4) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(data)) + struct.pack("<II", len(text), 0x4E4F534A)
		+ text + struct.pack("<II", len(data), 0x004E4942) + bytes(data))


# A small jet in the model frame (x forward, y up, z to starboard): a body, a wing each side, a stowed
# wheel and its lowered one, a nozzle, and two store parts under the port wing and the body
JET = {
	"body": box((-4, -0.5, -0.5), (4, 0.5, 0.5)),
	"wing_port": box((-1, -0.05, -5), (1, 0.05, -0.5)),
	"wing_starboard": box((-1, -0.05, 0.5), (1, 0.05, 5)),
}
GEAR = {"up": box((0, -0.5, -0.2), (0.4, -0.3, 0.2)), "down": box((0, -1.5, -0.2), (0.4, -0.5, 0.2))}
BURNER = box((-4.2, -0.2, -0.2), (-4, 0.2, 0.2))
STORES = {"pylon_2": box((-0.5, -0.6, -3.2), (0.5, -0.05, -2.8)), "tank_5": box((-2, -1.2, -0.3), (2, -0.5, 0.3))}


def pose():
	# pose.json as stages.py writes it: every part, gear up and gear down, the store parts named
	def entry(name, tris, store=None):
		return {"name": name, "material": "paint", "store": store, "positions": tris.reshape(-1).tolist(), "indices": None}
	common = [entry(n, t) for n, t in JET.items()] + [entry("nozzle", BURNER)] + [entry(n, t, n) for n, t in STORES.items()]
	return {"up": common + [entry("gear", GEAR["up"])], "down": common + [entry("gear", GEAR["down"])]}


def staged(**changes):
	# the stages a good build writes, with any part replaced (None drops it)
	airframe = np.concatenate(list(JET.values()))
	parts = {"airframe": airframe, "up": GEAR["up"], "down": GEAR["down"], "burner": BURNER,
		"far": np.concatenate([airframe, GEAR["up"]]), **STORES}
	parts.update(changes)
	return {k: v for k, v in parts.items() if v is not None}


class FarcheckTest(unittest.TestCase):
	def check(self, parts):
		with tempfile.TemporaryDirectory() as folder:
			glb(Path(folder) / "far.glb", parts)
			(Path(folder) / "pose.json").write_text(json.dumps(pose()))
			return farcheck.check(Path(folder) / "far.glb", Path(folder) / "pose.json")

	def test_a_whole_set_passes(self):
		self.assertEqual(self.check(staged()), [])

	def test_a_silhouette_that_lost_a_wing_fails(self):
		# the far silhouette keeps the port wing's tip, so its span still reaches, but not the wing
		tip = box((-1, -0.05, -5), (-0.6, 0.05, -4.6))
		far = np.concatenate([JET["body"], tip, JET["wing_starboard"], GEAR["up"]])
		failures = self.check(staged(far=far))
		self.assertTrue(any("far:" in f and "to port against" in f for f in failures), failures)

	def test_a_silhouette_whose_triangles_cross_the_middle_unevenly_passes(self):
		# the same shape both sides, its body cut into triangles along a line off the centre: most of each that crosses
		# the centreline lies to port, and not all of any
		halves = np.concatenate([box((-4, -0.5, -0.5), (4, 0.5, 0.2)), box((-4, -0.5, 0.2), (4, 0.5, 0.5))])
		body = halves[(halves[:, :, 2] != 0.2).any(1)]
		self.assertEqual(self.check(staged(far=np.concatenate([body, JET["wing_port"], JET["wing_starboard"], GEAR["up"]]))), [])

	def test_a_store_part_laid_on_another_station_fails(self):
		# the pylon's stage laid where the tank hangs: on the posed jet, but not on its own part
		failures = self.check(staged(pylon_2=STORES["tank_5"]))
		self.assertTrue(any(f.startswith("pylon_2: only") and "posed part" in f for f in failures), failures)

	def test_a_missing_store_part_fails(self):
		self.assertIn("tank_5 missing", self.check(staged(tank_5=None)))

	def test_a_part_the_pose_does_not_name_fails(self):
		failures = self.check(staged(pylon_9=STORES["pylon_2"]))
		self.assertTrue(any("does not name" in f and "pylon_9" in f for f in failures), failures)

	def test_a_stage_that_wears_another_paint_than_the_jet_fails(self):
		# every part here is a grey of 0.3: a jet of about that passes, and one repainted since its stages were built does
		# not, nor one part of it whose colour went astray as it was cut
		def failures(**colours):
			with tempfile.TemporaryDirectory() as folder:
				glb(Path(folder) / "far.glb", staged())
				(Path(folder) / "pose.json").write_text(json.dumps({**pose(), "colours": {**{name: [0.25, 0.3, 0.35] for name in ("airframe", "up", "down", "burner", *STORES)}, **colours}}))
				return farcheck.check(Path(folder) / "far.glb", Path(folder) / "pose.json")
		self.assertEqual(failures(), [])
		for name in ("airframe", "up", "pylon_2"):
			self.assertEqual([f.partition(" strays")[0] for f in failures(**{name: [0.3, 0.3, 0.42]})], [f"{name} colour [0.3, 0.3, 0.3]"])

	def test_a_part_that_sees_another_share_of_the_sky_than_its_skin_fails(self):
		# the parts here carry three values, so the game draws them open to the whole sky
		def failures(share):
			with tempfile.TemporaryDirectory() as folder:
				glb(Path(folder) / "far.glb", staged())
				(Path(folder) / "pose.json").write_text(json.dumps({**pose(), "colours": {"airframe": [0.3, 0.3, 0.3, share]}}))
				return farcheck.check(Path(folder) / "far.glb", Path(folder) / "pose.json")
		self.assertEqual(failures(0.95), [])
		self.assertEqual(failures(0.7), ["airframe colour [0.3, 0.3, 0.3, 1.0] strays from its skin [0.3, 0.3, 0.3, 0.7]"])

	def test_the_sky_seen_is_told_only_to_who_asks(self):
		# the stores' and the ships' missiles' own tools (../far.py) lay the colours beside a model's three
		with tempfile.TemporaryDirectory() as folder:
			glb(Path(folder) / "far.glb", {"airframe": JET["body"]}, shades={"airframe": [0.1, 0.2, 0.3, 0.7]})
			self.assertEqual([farcheck.load(Path(folder) / "far.glb", *asked)["airframe"][1].shape for asked in ((), (True,))], [(12, 3, 3), (12, 3, 4)])

	def test_the_outline_may_see_more_of_the_sky_than_the_airframe_but_not_wear_another_paint(self):
		def failures(shade):
			with tempfile.TemporaryDirectory() as folder:
				glb(Path(folder) / "far.glb", staged(), shades={"airframe": [0.3, 0.3, 0.3, 0.7], "far": shade})
				(Path(folder) / "pose.json").write_text(json.dumps({**pose(), "colours": {"airframe": [0.3, 0.3, 0.3, 0.7]}}))
				return farcheck.check(Path(folder) / "far.glb", Path(folder) / "pose.json")
		self.assertEqual(failures([0.3, 0.3, 0.3, 0.95]), [])
		self.assertEqual(failures([0.3, 0.3, 0.45, 0.7]), ["far colour [0.3, 0.3, 0.45, 0.7] strays from the airframe [0.3, 0.3, 0.3, 0.7]"])

	def test_a_store_part_over_its_budget_fails(self):
		many = np.concatenate([STORES["pylon_2"]] * 6)   # 72 triangles, against a pylon's 70
		self.assertTrue(any(f.startswith("pylon_2: 72 triangles, over") for f in self.check(staged(pylon_2=many))))


class SurfaceTest(unittest.TestCase):
	# What our own jet's stages take from its surface maps (surfaces(), posed()): a picture whose left half is bare
	# metal in a hollow that sees 0.4 of the sky, its right half open paint
	uvs = np.array([[[4, 8], [28, 8], [28, 56]], [[36, 8], [60, 8], [60, 56]]]) / 64

	def told(self, material="paint", **look):
		tris = np.zeros((2, 3, 3))
		model = unittest.mock.Mock(nodes=[{"name": "nozzle", "mesh": 0, "parent": None}], meshes=[[(tris, material)]], uvs=[[self.uvs.reshape(-1, 2)]])
		model.worlds.return_value = {0: np.eye(4)}
		(_, _, colours, _, _), = stages.posed(model, {}, {}, {"paint": (np.full((64, 64, 3), 0.5), np.ones(3)), "bare": (None, np.full(3, 0.5))}, **look)
		return colours

	def surface(self):
		picture = np.zeros((64, 64, 3), np.uint8)
		picture[:, :32], picture[:, 32:] = (102, 90, 255), (255, 150, 0)
		return picture

	def test_metal_is_dimmed_to_its_glint_and_each_corner_tells_the_sky_it_sees(self):
		found = self.told(surface={"paint": self.surface()})
		np.testing.assert_allclose(found[0], np.broadcast_to([0.5 * stages.GLINT] * 3 + [0.4], (3, 4)), atol=1e-6)
		np.testing.assert_allclose(found[1], np.broadcast_to([0.5, 0.5, 0.5, 1.0], (3, 4)), atol=1e-6)

	def test_a_material_without_a_surface_map_sees_the_whole_sky(self):
		for material, colour in (("bare", [0.5] * 3), ("glass", stages.CANOPY), ("cockpit", stages.CANOPY)):
			with self.subTest(material):
				found = self.told(material, surface={"paint": self.surface(), "cockpit": self.surface()}, glass=stages.CANOPY)
				np.testing.assert_allclose(found, np.broadcast_to([*colour, 1.0], (2, 3, 4)))

	def test_another_aircrafts_stages_are_as_they_were(self):
		np.testing.assert_allclose(self.told(), np.full((2, 3, 3), 0.5))
		np.testing.assert_allclose(self.told("glass"), np.broadcast_to(stages.TINT, (2, 3, 3)))

	def test_the_picture_is_read_by_material(self):
		buffer = io.BytesIO()
		Image.fromarray(self.surface()).save(buffer, "PNG")
		picture = buffer.getvalue() + b"\0" * (-len(buffer.getvalue()) % 4)
		text = json.dumps({"asset": {"version": "2.0"}, "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(picture)}], "buffers": [{"byteLength": len(picture)}], "images": [{"bufferView": 0, "mimeType": "image/png"}],
			"textures": [{"source": 0}], "materials": [{"name": "paint", "pbrMetallicRoughness": {"metallicRoughnessTexture": {"index": 0}}}, {"name": "glass"}]}).encode()
		text += b" " * (-len(text) % 4)
		with tempfile.TemporaryDirectory() as folder:
			path = Path(folder) / "m.glb"
			path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(picture)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(picture), 0x004E4942) + picture)
			found = stages.surfaces(path)
		self.assertEqual(list(found), ["paint"])
		np.testing.assert_array_equal(found["paint"], self.surface())

	def test_the_share_of_the_sky_is_written_after_the_colour(self):
		with tempfile.TemporaryDirectory() as folder:
			path = Path(folder) / "parts.glb"
			told = np.broadcast_to([0.1, 0.2, 0.3, 0.4], (12, 3, 4))
			stages.write(path, {"nozzle": (box((0, 0, 0), (1, 1, 1)), told), "hull": (box((0, 0, 0), (1, 1, 1)), np.full((12, 3, 3), 0.5))})
			# index them as decimate.py's own are, for farcheck.py to read
			data = path.read_bytes(); length = struct.unpack_from("<I", data, 12)[0]; document = json.loads(data[20:20 + length])
		kinds = [document["accessors"][m["primitives"][0]["attributes"]["COLOR_0"]]["type"] for m in document["meshes"]]
		self.assertEqual(kinds, ["VEC4", "VEC3"])
		view = document["bufferViews"][document["accessors"][document["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"]]["bufferView"]]
		self.assertEqual(view["byteLength"], 12 * 3 * 4 * 4)
		np.testing.assert_allclose(np.frombuffer(data[28 + length:], np.float32, 144, view["byteOffset"]).reshape(-1, 4), told.reshape(-1, 4))


class AtlasesTest(unittest.TestCase):
	# Each paint's picture as stages.py reads it (atlases()): one packed for the
	# graphics card (texswap.py) is refused, not taken for a paint without one
	def read(self, texture):
		buffer = io.BytesIO()
		Image.new("RGB", (4, 4), (255, 0, 0)).save(buffer, "PNG")
		picture = buffer.getvalue() + b"\0" * (-len(buffer.getvalue()) % 4)
		text = json.dumps({"asset": {"version": "2.0"}, "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(picture)}], "buffers": [{"byteLength": len(picture)}],
			"images": [{"bufferView": 0, "mimeType": "image/png"}], "textures": [texture],
			"materials": [{"name": "paint", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}, {"name": "plain"}]}).encode()
		text += b" " * (-len(text) % 4)
		with tempfile.TemporaryDirectory() as folder:
			path = Path(folder) / "m.glb"
			path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(picture)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(picture), 0x004E4942) + picture)
			return stages.atlases(path)

	def test_a_plain_picture_is_read(self):
		found = self.read({"source": 0})
		self.assertEqual([round(float(v), 3) for v in found["paint"][0][0, 0]], [1, 0, 0])
		self.assertIsNone(found["plain"][0])

	def test_a_packed_picture_is_refused(self):
		with self.assertRaisesRegex(ValueError, "paint's picture is packed"):
			self.read({"extensions": {"KHR_texture_basisu": {"source": 0}}})


class SpreadTest(unittest.TestCase):
	# What colour a triangle takes from the paint (stages.spread()): pale paint 0.4 with a dark seam 0.1 round a door's
	# edge, on a 64-texel picture, and paint shading evenly across
	uvs = np.array([[[8, 8], [56, 8], [56, 56]], [[8, 8], [56, 56], [8, 56]]]) / 64

	def picture(self, value):
		return np.broadcast_to(np.asarray(value, float)[..., None], (64, 64, 3))

	def test_a_door_of_two_triangles_with_every_corner_on_its_seam_takes_its_paint(self):
		paint = np.full((64, 64), 0.4)
		paint[7:10, 7:58] = paint[54:58, 7:58] = paint[7:58, 7:10] = paint[7:58, 54:58] = 0.1
		self.assertAlmostEqual(stages.sample(self.picture(paint), self.uvs.reshape(-1, 2)).mean(), 0.1)
		true = paint[8:56, 8:56].mean()
		self.assertAlmostEqual(stages.spread(self.picture(paint), self.uvs).mean(), true, delta=0.02)
		self.assertGreater(true, 0.35)

	def test_shading_across_a_triangle_is_kept_at_its_corners(self):
		even = stages.spread(self.picture(np.tile((np.arange(64) + 0.5) / 64, (64, 1))), self.uvs)
		np.testing.assert_allclose(even[..., 0], self.uvs[..., 0], atol=0.08)   # a corner's colour held to the paint's a twelfth of the way in

	def test_no_corner_is_paler_or_darker_than_the_paint_under_its_triangle(self):
		split = np.where(np.arange(64) < 20, 0.05, 0.9) * np.ones((64, 1))
		found = stages.spread(self.picture(split), self.uvs)
		self.assertGreaterEqual(found.min(), 0.05)
		self.assertLessEqual(found.max(), 0.9)

	def test_each_triangle_takes_its_own_paint_however_many_there_are(self):
		halves = np.where(np.arange(64) < 32, 0.2, 0.7) * np.ones((64, 1))
		left = np.array([[4, 4], [20, 4], [20, 20]]) / 64
		many = np.where(np.arange(45000)[:, None, None] < 22500, left, left + [0.5, 0])
		found = stages.spread(self.picture(halves), many)
		np.testing.assert_allclose(found[:22500], 0.2)
		np.testing.assert_allclose(found[22500:], 0.7)

	def test_the_posed_jet_takes_its_colours_so(self):
		# the fan of a part of two triangles, its corners on the seam, through posed() itself
		paint = np.full((64, 64), 0.4)
		paint[7:10, 7:58] = paint[54:58, 7:58] = paint[7:58, 7:10] = paint[7:58, 54:58] = 0.1
		tris = np.array([[[0, 0, 0], [1, 0, 0], [1, 1, 0]], [[0, 0, 0], [1, 1, 0], [0, 1, 0]]], float)
		model = unittest.mock.Mock(nodes=[{"name": "door", "mesh": 0, "parent": None}], meshes=[[(tris, "paint")]], uvs=[[self.uvs.reshape(-1, 2)]])
		model.worlds.return_value = {0: np.eye(4)}
		(_, _, colours, _, _), = stages.posed(model, {}, {}, {"paint": (self.picture(paint), np.array([1.0, 0.5, 1.0]))})
		true = paint[8:56, 8:56].mean()
		self.assertAlmostEqual(colours[..., 0].mean(), true, delta=0.02)
		self.assertAlmostEqual(colours[..., 1].mean(), true / 2, delta=0.01)


class RoundsTest(unittest.TestCase):
	def check(self, stage, paint=0.3):
		with tempfile.TemporaryDirectory() as folder:
			model = box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06))
			glb(Path(folder) / "aim9m.glb", {"body": model}, colour=False, paint=paint)
			glb(Path(folder) / "rounds.glb", stage)
			return farcheck.rounds(Path(folder) / "rounds.glb", [Path(folder) / "aim9m.glb"])

	def test_a_round_on_its_model_passes(self):
		self.assertEqual(self.check({"aim9m": box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06))}), [])

	def test_a_round_off_its_model_fails(self):
		failures = self.check({"aim9m": box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06)) + np.array([0, 0.1, 0])})
		self.assertTrue(any("on its model" in f for f in failures), failures)

	def test_a_round_repainted_since_its_stage_was_cut_fails(self):
		failures = self.check({"aim9m": box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06))}, paint=0.5)
		self.assertEqual(failures, ["aim9m colour [0.3, 0.3, 0.3] strays from its skin [0.5, 0.5, 0.5]"])

	def test_a_missing_round_and_a_stray_one_fail(self):
		failures = self.check({"aim120c": box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06))})
		self.assertIn("aim9m missing", failures)
		self.assertTrue(any("do not name" in f for f in failures), failures)


class Model:
	# a points file's nodes as verify/model.py lays them: name and parent
	def __init__(self, tree):
		self.nodes = [{"name": name, "parent": parent} for name, parent in tree]


class StagesTest(unittest.TestCase):
	TREE = [("root", None), ("flex_pylon_2", 0), ("pylon_2", 1), ("pylon_2_skin", 2), ("rack_2", 2), ("wing", 0)]

	def test_each_part_belongs_to_the_store_joint_above_it(self):
		model = Model(self.TREE)
		joints = {"pylon_2": {"motion": "show", "drive": "stores"}, "rack_2": {"motion": "show", "drive": "stores"},
			"flex_pylon_2": {"motion": "bend", "drive": "load"}, "canopy": {"motion": "show", "drive": "canopy"}}
		owner = stages.owners(model, joints)
		self.assertEqual([owner(i) for i in range(len(self.TREE))], [None, None, "pylon_2", "pylon_2", "rack_2", None])

	def test_the_hull_is_the_solid_closed_and_wound_outward(self):
		# a body with a duct bored through it: the hull holds the body's volume less the duct's, every edge met
		# once each way
		def quad(x, y0, y1, z0, z1):
			v = np.array([[x, y0, z0], [x, y1, z0], [x, y1, z1], [x, y0, z1]])
			return np.stack([v[[0, 1, 2]], v[[0, 2, 3]]])
		sides = lambda t: t[~(t[:, :, 0] == t[:, :1, 0]).all(axis=1)]   # a box without its ends, the faces at one x
		ring = [quad(x, *q) for x in (-1, 1) for q in ((-0.5, 0.5, 0.2, 0.5), (-0.5, 0.5, -0.5, -0.2), (0.2, 0.5, -0.2, 0.2), (-0.5, -0.2, -0.2, 0.2))]
		body = np.concatenate([sides(box((-1, -0.5, -0.5), (1, 0.5, 0.5))), sides(box((-1, -0.2, -0.2), (1, 0.2, 0.2)))] + ring)
		shape = stages.hull(body, 0.05)
		edges = {}
		for a, b, c in np.round(shape / 0.05).astype(int):
			for p, q in ((a, b), (b, c), (c, a)):
				edges[(tuple(p), tuple(q))] = edges.get((tuple(p), tuple(q)), 0) + 1
		self.assertTrue(all(edges.get((q, p), 0) == n for (p, q), n in edges.items()), "open, or wound both ways")
		self.assertGreater(stages.volume(shape), 2 * 1 * 1 - 2 * 0.4 * 0.4)
		self.assertLess(stages.volume(shape), 2.1 * 1.1 * 1.1 - 2.1 * 0.3 * 0.3)
		# the duct's walls are the hull's, facing into the duct
		normals = np.cross(shape[:, 1] - shape[:, 0], shape[:, 2] - shape[:, 0])
		centre = shape.mean(axis=1)
		wall = (np.abs(centre[:, 0]) < 0.9) & (np.abs(centre[:, 1:]) < 0.25).all(axis=1)
		self.assertGreater(wall.sum(), 100)
		self.assertTrue((np.einsum("ij,ij->i", normals[wall][:, 1:], centre[wall][:, 1:]) < 0).all())

	def build(self, up, down, *more):
		# the parts and the pose stages.py writes of these pieces (name, triangles, material, colour), gear up and gear down
		def soup(pieces):
			return [(name, tris, np.full((len(tris), 3, 3), colour), material, None) for name, tris, material, colour in pieces]
		written = {}
		with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.multiple(stages, atlases=lambda path: {}, posed=lambda model, joints, drives, *a: soup(down if drives.get("gear") else up), owners=lambda *a: None,
				hull=lambda tris, size: tris, write=lambda path, parts: written.update(parts), create=True), unittest.mock.patch.object(stages.mod, "Model", lambda path: None), unittest.mock.patch.object(stages.mod, "joints", lambda points: {}):
			points = Path(folder) / "points.json"
			points.write_text("{}")
			stages.build("model.glb", points, Path(folder) / "parts.glb", Path(folder) / "pose.json", *more)
			return written, json.loads((Path(folder) / "pose.json").read_text())

	def test_what_stands_inside_the_engines_is_left_out(self):
		# the turbine's triangles in no part, the pipe's round it in the burner's
		turbine = box((-3, -0.1, -0.1), (-2.9, 0.1, 0.1))
		parts = [("fuselage", JET["body"], "paint", 0), ("burner_left", BURNER, "burner", 0), ("turbine_left", turbine, "burner", 0), ("fan_left", turbine, "paint", 0)]
		written, _ = self.build(parts, parts)
		self.assertEqual(len(written["burner"][0]), len(BURNER))
		self.assertLessEqual(len(written["airframe"][0]), len(JET["body"]))

	def test_of_the_stowed_gear_only_the_doors_skins_are_kept(self):
		# a wheel folded a hand's breadth behind its door, whose skin is painted as the jet is and whose lining is white
		body = ("fuselage", JET["body"], "paint", 0.2)
		def gear(down):
			return [("door", box((0, -0.64, -0.2), (0.4, -0.62, 0.2)) - [0, down, 0], "paint", 0.2), ("door_lining", box((0, -0.62, -0.2), (0.4, -0.61, 0.2)) - [0, down, 0], "white", 0.8),
				("wheel", box((0.1, -0.58, -0.1), (0.3, -0.52, 0.1)) - [0, down, 0], "rubber", 0.1)]
		written, _ = self.build([body, *gear(0)], [body, *gear(1)], stages.STOWED)
		self.assertGreater(len(written["up"][0]), 0)
		self.assertEqual(set(np.unique(written["up"][1]).tolist()), {0.2})
		self.assertEqual(set(np.unique(written["down"][1]).tolist()), {0.1, 0.2, 0.8})
		# a jet whose stowed wheels show keeps them, asked for nothing
		self.assertEqual(set(np.unique(self.build([body, *gear(0)], [body, *gear(1)])[0]["up"][1]).tolist()), {0.1, 0.2, 0.8})

	def test_the_pose_tells_the_colour_of_each_parts_skin(self):
		# a white box shut inside the body is not seen, nor the wing's end against it, and counts for nothing; a face counts by its area
		inside = ("tub", box((-1, -0.1, -0.1), (1, 0.1, 0.1)), "paint", 1.0)
		parts = [("fuselage", JET["body"], "paint", 0.2), ("wing", JET["wing_port"], "paint", 0.4), inside, ("burner_left", BURNER, "burner", 0)]
		_, told = self.build([*parts, ("door", GEAR["down"], "paint", 0.6)], [*parts, ("door", GEAR["down"] - [0, 1, 0], "paint", 0.6)])
		body, wing = 2 * (8 * 1 + 8 * 1 + 1 * 1), 2 * (2 * 4.5 + 0.1 * 4.5) + 2 * 0.1
		self.assertEqual(set(told["colours"]), {"airframe", "up", "down", "burner"})
		self.assertTrue(np.allclose(told["colours"]["airframe"], (0.2 * body + 0.4 * wing) / (body + wing), atol=2e-3), told["colours"])
		self.assertTrue(np.allclose(told["colours"]["up"], 0.6) and np.allclose(told["colours"]["burner"], 0), told["colours"])

	def test_what_our_own_jet_is_told_beside_the_pose_reaches_both_poses(self):
		seen = []
		def posed(model, joints, drives, images, owner, **look):
			seen.append(look)
			return [("fuselage", JET["body"], np.full((12, 3, 4), 0.2), "paint", None), ("burner_left", BURNER, np.zeros((len(BURNER), 3, 4)), "burner", None)]
		with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.multiple(stages, atlases=lambda path: {}, posed=posed, owners=lambda *a: None, write=lambda path, parts: None), \
				unittest.mock.patch.object(stages.mod, "Model", lambda path: None), unittest.mock.patch.object(stages.mod, "joints", lambda points: {}):
			(Path(folder) / "points.json").write_text("{}")
			stages.build("model.glb", Path(folder) / "points.json", Path(folder) / "parts.glb", Path(folder) / "pose.json", stages.STOWED, surface={}, glass=stages.CANOPY)
			told = json.loads((Path(folder) / "pose.json").read_text())
		self.assertEqual([set(look) for look in seen], [{"surface", "glass"}] * 2)
		np.testing.assert_allclose(told["colours"]["airframe"], [0.2] * 4)

	def test_a_hidden_show_joint_hides_what_hangs_under_it(self):
		model = Model(self.TREE)
		posing = {"pylon_2": ("show", None, 0.0), "rack_2": ("show", None, 1.0)}
		self.assertEqual([stages.hidden(model, posing, i) for i in range(len(self.TREE))], [False, False, True, True, True, False])


if __name__ == "__main__":
	unittest.main()
