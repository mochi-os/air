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


def glb(path, parts, colour=True):
	# an indexed glTF binary, one node and mesh per part ({name: (n, 3, 3) triangles}), grey vertex colours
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
			attributes["COLOR_0"] = add(np.full((len(points), 3), 0.3), "VEC3", 5126, 34962)
		index = add(np.arange(len(points)), "SCALAR", 5125, 34963)
		meshes.append({"name": name, "primitives": [{"attributes": attributes, "indices": index}]})
		nodes.append({"name": name, "mesh": len(meshes) - 1})
	document = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes,
		"meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(data)}]}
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

	def test_a_store_part_over_its_budget_fails(self):
		many = np.concatenate([STORES["pylon_2"]] * 6)   # 72 triangles, against a pylon's 70
		self.assertTrue(any(f.startswith("pylon_2: 72 triangles, over") for f in self.check(staged(pylon_2=many))))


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


class RoundsTest(unittest.TestCase):
	def check(self, stage):
		with tempfile.TemporaryDirectory() as folder:
			model = box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06))
			glb(Path(folder) / "aim9m.glb", {"body": model}, colour=False)
			glb(Path(folder) / "rounds.glb", stage)
			return farcheck.rounds(Path(folder) / "rounds.glb", [Path(folder) / "aim9m.glb"])

	def test_a_round_on_its_model_passes(self):
		self.assertEqual(self.check({"aim9m": box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06))}), [])

	def test_a_round_off_its_model_fails(self):
		failures = self.check({"aim9m": box((-1.4, -0.06, -0.06), (1.4, 0.06, 0.06)) + np.array([0, 0.1, 0])})
		self.assertTrue(any("on its model" in f for f in failures), failures)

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

	def test_what_stands_inside_the_engines_is_left_out(self):
		# the turbine's triangles in no part, the pipe's round it in the burner's
		def soup(name, tris, material):
			return (name, tris, np.zeros((len(tris), 3, 3)), material, None)
		turbine = box((-3, -0.1, -0.1), (-2.9, 0.1, 0.1))
		parts = [soup("fuselage", JET["body"], "paint"), soup("burner_left", BURNER, "burner"), soup("turbine_left", turbine, "burner"), soup("fan_left", turbine, "paint")]
		written = {}
		with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.multiple(stages, atlases=lambda path: {}, posed=lambda *a: parts, owners=lambda *a: None, hull=lambda tris, size: tris,
				write=lambda path, parts: written.update(parts), create=True), unittest.mock.patch.object(stages.mod, "Model", lambda path: None), unittest.mock.patch.object(stages.mod, "joints", lambda points: {}):
			points = Path(folder) / "points.json"
			points.write_text("{}")
			stages.build("model.glb", points, Path(folder) / "parts.glb", Path(folder) / "pose.json")
		self.assertEqual(len(written["burner"][0]), len(BURNER))
		self.assertLessEqual(len(written["airframe"][0]), len(JET["body"]))

	def test_a_hidden_show_joint_hides_what_hangs_under_it(self):
		model = Model(self.TREE)
		posing = {"pylon_2": ("show", None, 0.0), "rack_2": ("show", None, 1.0)}
		self.assertEqual([stages.hidden(model, posing, i) for i in range(len(self.TREE))], [False, False, True, True, True, False])


if __name__ == "__main__":
	unittest.main()
