# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for pack.py and seen.py on a small weapon written here (with ../ford/test_pack.py's writer): which of its faces are
# found unseen, and which backs seen; that those alone are left out, and each part drawn in one call; and that a packed
# model which differs from its build is found out.
#
# usage: python3 -B test_pack.py     (the first tests need Blender, the last gltfpack and node: skipped where they are not)
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ford"))   # the ship's tests import their own pack


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


writer = load("ford_test_pack", HERE.parent / "ford" / "test_pack.py")
pack = load("weapon_pack", HERE / "pack.py")
ford = pack.ford
SIDES = ("left", "right", "below", "above", "aft", "fore")


def box(low, high, without=()):
	"""A box's triangles, turned outward, some of its sides left off."""
	(x0, y0, z0), (x1, y1, z1) = low, high
	sides = {
		"left": ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)), "right": ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
		"below": ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)), "above": ((x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)),
		"aft": ((x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)), "fore": ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))}
	corners = [sides[s] for s in SIDES if s not in without]
	return np.array([t for a, b, c, d in corners for t in ((a, b, c), (a, c, d))], np.float32)


def well(x):
	"""A well sunk in a block, open above: the block's outside and rim, and the well's floor and walls."""
	outer = box((x, 0, 0), (x + 0.1, 0.05, 0.1), ["above"])
	low, high = (x + 0.02, 0.01, 0.02), (x + 0.08, 0.05, 0.08)
	inner = box(low, high, ["above"])[:, ::-1]     # its walls face in
	rim = [box((x, 0.049, z0), (x + 0.1, 0.05, z1), SIDES[:3] + SIDES[4:]) for z0, z1 in ((0, 0.02), (0.08, 0.1))]
	rim += [box((x0, 0.049, 0.02), (x1, 0.05, 0.08), SIDES[:3] + SIDES[4:]) for x0, x1 in ((x, x + 0.02), (x + 0.08, x + 0.1))]
	return np.concatenate([outer, *rim]), inner


JOINTS = {
	"door": {"motion": "rotate", "axis": [0, 0, 1], "drive": "open", "keys": [[0, 0], [0.4, 1.2], [1, 0]]},     # shut at both ends of its travel
	"hung": {"motion": "show", "drive": "hung", "keys": [[0, 0], [1, 1]]}}


def weapon():
	"""A block with two wells, each with a sheet across its floor whose back faces out: one well under a door that turns, the other
	under a cap that stays with the jet, open against the block; a lone sheet, its back to be seen; a chip of one too small to count; and two
	panes, each of its own glass."""
	first, floor = well(0.2)
	second, bottom = well(0.4)
	facing = lambda x: writer.square(x + 0.03, 0.02, 0.03, 0.04)[:, ::-1]
	parts = [
		{"name": "body", "parts": [(np.concatenate([first, second]), "paint"), (floor, "red"), (bottom, "brass")], "children": ["door"]},
		{"name": "door", "parts": [(box((0, 0, 0), (0.1, 0.005, 0.1)), "paint")], "translation": [0.2, 0.0501, 0]},
		{"name": "pit", "parts": [(facing(0.2), "red")]},
		{"name": "socket", "parts": [(facing(0.4), "brass")]},
		{"name": "hung", "parts": [(box((0.4, 0.05, 0), (0.5, 0.055, 0.1), ["below"]), "cable")]},
		{"name": "fin", "parts": [(writer.square(0.6, 0.02, 0.0, 0.1), "fin")]},
		{"name": "chip", "parts": [(writer.square(0.8, 0.02, 0.0, 0.002), "fin")]},
		{"name": "pane", "parts": [(box((1.0, 0, 0), (1.05, 0.05, 0.05)), "glass")]},
		{"name": "sight", "parts": [(box((1.2, 0, 0), (1.25, 0.05, 0.05)), "infrared")]},
	]
	paints = dict.fromkeys(["glass", "paint", "red", "brass", "cable", "fin", "infrared"], True)
	gltf, binary = ford.read(writer.glb(parts, paints))
	# its pictures: a colour, a surface and a relief, noisy, as big as texswap.py takes
	noise, views = np.random.default_rng(5), []
	for level in ((90, 40), (120, 60), (127, 10)):
		out = io.BytesIO()
		Image.fromarray(np.clip(noise.normal(level[0], level[1] / 8, (256, 256, 3)), 0, 255).astype(np.uint8)).resize((512, 512)).save(out, "PNG")
		blob = out.getvalue()
		binary += b"\0" * (-len(binary) % 4)
		views.append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(blob)})
		binary += blob
	at = len(gltf["bufferViews"])
	gltf["bufferViews"] += views
	gltf["images"] = [{"name": n, "mimeType": "image/png", "bufferView": at + k} for k, n in enumerate(("paint", "surface", "bumps"))]
	gltf["textures"] = [{"source": k % 3} for k in range(3 * len(paints))]
	for k, m in enumerate(gltf["materials"]):
		if m["name"] in ("glass", "infrared"):     # a tint, and no picture
			m.update(doubleSided=False, pbrMetallicRoughness={"baseColorFactor": [0.1, 0.2, 0.6, 1] if m["name"] == "glass" else [0.2, 0.4, 0.4, 1], "metallicFactor": 0, "roughnessFactor": 0.1})
			continue
		m.update(doubleSided=True, normalTexture={"index": 3 * k + 2}, occlusionTexture={"index": 3 * k + 1},
			pbrMetallicRoughness={"baseColorTexture": {"index": 3 * k}, "metallicRoughnessTexture": {"index": 3 * k + 1}})
	gltf["buffers"] = [{"byteLength": len(binary)}]
	return ford.write(gltf, binary)


def slits(turns):
	"""Blocks standing 0.3 mm apart in pairs, the back of a sheet 10 mm down between each pair, every pair turned its own way."""
	parts = []
	for k, turn in enumerate(turns):
		c, s = np.cos(turn), np.sin(turn)
		spun = lambda t: (t @ np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]]) + [0.1 * k, 0, 0]).astype(np.float32)
		walls = np.concatenate([box((-0.03, 0, -0.02), (-0.00015, 0.01, 0.02)), box((0.00015, 0, -0.02), (0.03, 0.01, 0.02))])
		strip = np.float32([[(-0.00015, 0, -0.02), (0.00015, 0, -0.02), (0.00015, 0, 0.02)], [(-0.00015, 0, -0.02), (0.00015, 0, 0.02), (-0.00015, 0, 0.02)]])
		parts += [{"name": f"pair_{k}", "parts": [(spun(walls), "paint")]}, {"name": f"strip_{k}", "parts": [(spun(strip), "red")]}]
	return writer.glb(parts, {"paint": False, "red": False})


def cased():
	"""A sheet in a shut case, 2 mm under a hole 8 mm across in its roof."""
	roof = [box((x0, 0.029, z0), (x1, 0.03, z1), [s for s in SIDES if s != "above"]) for x0, x1, z0, z1 in ((0, 0.108, 0, 0.2), (0.116, 0.2, 0, 0.2), (0.108, 0.116, 0, 0.102), (0.108, 0.116, 0.11, 0.2))]
	return writer.glb([{"name": "case", "parts": [(np.concatenate([box((0, 0, 0), (0.2, 0.03, 0.2), ["above"]), *roof]), "paint")]},
		{"name": "sheet", "parts": [(writer.square(0.001, 0.028, 0.001, 0.198)[:, ::-1], "red")]}], {"paint": False, "red": False})


@unittest.skipUnless(shutil.which("blender"), "Blender is not installed here")
class SeenTest(unittest.TestCase):
	def seen(self, model, joints):
		with tempfile.TemporaryDirectory() as folder:
			root = Path(folder)
			(root / "w.glb").write_bytes(model)
			(root / "w.json").write_text(json.dumps({"joints": joints}))
			return pack.asked(root / "w.glb", root / "w.json")

	def test_a_back_is_seen_under_a_door_part_way_open_and_where_what_stays_with_the_jet_hung(self):
		# the cap's own inside is hidden by the weapon it hangs over, and the chip is too small to count
		self.assertEqual(self.seen(weapon(), JOINTS), ["fin", "pit", "socket"])

	def test_a_back_down_a_narrow_slit_is_seen_whichever_way_the_slit_runs(self):
		self.assertEqual(self.seen(slits(np.arange(24) * 0.37), {}), sorted(f"strip_{k}" for k in range(24)))

	def test_a_small_place_on_a_large_face_is_found(self):
		self.assertIn("sheet", self.seen(cased(), {}))


@unittest.skipUnless(ford.GLTFPACK.exists() and shutil.which("node"), "gltfpack or node is not installed here")
class InstalledTest(unittest.TestCase):
	def test_the_points_go_beside_the_model_as_built_and_keep_the_stages_measured_there(self):
		with tempfile.TemporaryDirectory() as folder:
			points, out = Path(folder) / "BUILD.json", Path(folder) / "bomb-new.glb"
			built = json.dumps({"joints": {}, "points": {"length": 2.2}}, indent="\t") + "\n"
			points.write_text(built)
			pack.install(points, out)
			self.assertEqual(out.with_suffix(".json").read_text(), built)
			out.with_suffix(".json").write_text(json.dumps({"points": {"length": 2.1}, "stages": {"far": 31.5}}))
			pack.install(points, out)
			self.assertEqual(json.loads(out.with_suffix(".json").read_text()), {**json.loads(built), "stages": {"far": 31.5}})

	def test_a_pod_of_two_loads_gets_a_file_for_the_second_with_stages_of_its_own(self):
		with tempfile.TemporaryDirectory() as folder:
			points, out, other = Path(folder) / "build.json", Path(folder) / "pod-new.glb", Path(folder) / "pod-long-new.json"
			document = {"points": {"length": 2, "tubes": ["short"], "loads": {"long": {"tubes": ["long"]}}}}
			points.write_text(json.dumps(document))
			other.write_text(json.dumps({"stages": {"far": 12.5}}))
			pack.install(points, out)
			self.assertEqual(json.loads(out.with_suffix(".json").read_text()), document)
			self.assertEqual(json.loads(other.read_text()), {"points": {"length": 2, "tubes": ["long"]}, "stages": {"far": 12.5}})
			pack.install(points, Path(folder) / "pod.glb")     # finished: both files under finished names
			self.assertEqual(json.loads((Path(folder) / "pod-long.json").read_text()), {"points": {"length": 2, "tubes": ["long"]}})


class PackedTest(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.TemporaryDirectory()
		root = cls.root = Path(cls.folder.name)
		(root / "w.glb").write_bytes(weapon())
		(root / "w.json").write_text(json.dumps({"joints": JOINTS}))
		cls.problems = pack.pack(root / "w.glb", root / "w.json", root / "g.glb", 3, ["fin"])
		cls.game, _ = ford.read((root / "g.glb").read_bytes())
		cls.build = (root / "w.glb").read_bytes()

	@classmethod
	def tearDownClass(cls):
		cls.folder.cleanup()

	def test_a_packed_weapon_is_its_build(self):
		self.assertEqual(self.problems, [])

	def test_each_part_is_drawn_in_one_call_and_on_both_sides_only_where_its_back_shows(self):
		drawn = {n["name"]: [self.game["materials"][p["material"]] for p in self.game["meshes"][n["mesh"]]["primitives"]] for n in self.game["nodes"] if "mesh" in n}
		self.assertEqual({k: [(m["name"], bool(m.get("doubleSided"))) for m in v] for k, v in drawn.items()},
			{**{part: [("sheet", True) if part == "fin" else ("paint", False)] for part in ("body", "door", "pit", "socket", "hung", "fin", "chip")}, "pane": [("glass", False)], "sight": [("infrared", False)]})

	def test_the_pictures_and_shape_are_compressed(self):
		self.assertEqual([i["mimeType"] for i in self.game["images"]], ["image/ktx2"] * 3)
		self.assertIn("EXT_meshopt_compression", self.game["extensionsUsed"])

	def differs(self, change):
		# what the comparison says of the packed model decoded and changed
		gltf, binary = ford.read(ford.plain(self.root / "g.glb"))
		binary = bytearray(binary)
		change(gltf, binary)
		return pack.hornet.compare(self.build, ford.write(gltf, bytes(binary)), set(JOINTS), {"fin"}) + pack.placed(ford.read(self.build)[0], gltf) + pack.glazed(ford.read(self.build)[0], gltf)

	def test_a_face_that_moved_a_part_that_moved_and_a_back_left_out_are_found(self):
		self.assertEqual(self.differs(lambda gltf, binary: None), [])

		def nudge(gltf, binary):
			mesh = next(gltf["meshes"][n["mesh"]] for n in gltf["nodes"] if n["name"] == "hung")
			a = gltf["accessors"][mesh["primitives"][0]["attributes"]["POSITION"]]
			v = gltf["bufferViews"][a["bufferView"]]
			at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
			binary[at:at + 4] = (np.frombuffer(binary[at:at + 4], np.float32) + 0.001).astype(np.float32).tobytes()

		def slide(gltf, binary):
			next(n for n in gltf["nodes"] if n["name"] == "fin")["translation"] = [0, 0.01, 0]

		def rehang(gltf, binary):
			fin = next(i for i, n in enumerate(gltf["nodes"]) if n["name"] == "fin")
			gltf["scenes"][0]["nodes"].remove(fin)
			next(n for n in gltf["nodes"] if n["name"] == "body")["children"].append(fin)

		def single(gltf, binary):
			for m in gltf["materials"]:
				m.pop("doubleSided", None)

		def dulled(gltf, binary):
			next(m for m in gltf["materials"] if m["name"] == "infrared")["name"] = "paint"
		for change, word in ((nudge, "hung in"), (slide, "fin: moved"), (rehang, "fin: moved, or hangs from another part"), (single, "fin in"), (dulled, "sight: its glass infrared became none")):
			with self.subTest(change.__name__):
				self.assertIn(word, " ".join(self.differs(change)))

	def test_a_picture_that_changed_is_found(self):
		gltf, binary = ford.read((self.root / "w.glb").read_bytes())
		v = gltf["bufferViews"][gltf["images"][1]["bufferView"]]
		image = np.asarray(Image.open(io.BytesIO(binary[v["byteOffset"]:v["byteOffset"] + v["byteLength"]]))).copy()
		image[100:200, 100:200] += 12
		out = io.BytesIO()
		Image.fromarray(image).save(out, "PNG")
		v.update(byteOffset=len(binary), byteLength=len(out.getvalue()))
		binary += out.getvalue()
		gltf["buffers"] = [{"byteLength": len(binary)}]
		(self.root / "x.glb").write_bytes(ford.write(gltf, binary))
		self.assertEqual(pack.pictures(self.root / "w.glb", self.root / "g.glb"), [])
		found = pack.pictures(self.root / "x.glb", self.root / "g.glb")
		self.assertTrue(found and all("occlusion" in p for p in found), found)     # the slot the surface is read from first


if __name__ == "__main__":
	unittest.main()
