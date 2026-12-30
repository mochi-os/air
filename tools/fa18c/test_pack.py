# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Tests for pack.py on small models written here (with ../ford/test_pack.py's writer): where each part is drawn, which
# paints become one, which are drawn on both sides, what a flexing part keeps, and that the check finds a packed model
# that differs from its build; and, where the encoders are installed, a model packed and decoded as the game reads it.
#
# usage: python3 -I test_pack.py
import importlib.util, io, json, os, re, shutil, sys, tempfile, unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


sys.path.insert(0, str(HERE.parent / "ford"))   # the ship's tests import their own pack
writer = load("ford_test_pack", HERE.parent / "ford" / "test_pack.py")
pack = load("jet_pack", HERE / "pack.py")
ford, square = pack.ford, writer.square

PAINTS = {"white": True, "red": True, "burner": True, "bare": False, "glass": False}   # which draw the atlas
JOINTS = {"flap", "tab", "wing"}
LINING = [0.4, 0.4, 0.38]


def edited(data, change):
	# A model with its JSON changed by change(gltf)
	gltf, binary = ford.read(data)
	change(gltf)
	return ford.write(gltf, binary)


def jet(**change):
	# A small jet: a skin in white and red and a fin in white that never move, a nozzle in the burners' paint, a flap (a
	# joint) carrying a plain hinge and a tab (a joint) of its own, a main gear's well, a window, and the pilot, kept
	# whole by name. The skin's paint is lined, and every paint drawn on both sides, as build.py writes them
	parts = {
		"skin": {"name": "skin", "parts": [(square(0), "white"), (square(0, 1), "red")], "children": ["flap"]},
		"fin": {"name": "fin", "parts": [(square(2), "white")], "translation": [0, 0, 3]},
		"nozzle": {"name": "nozzle", "parts": [(square(3), "burner"), (square(3, 1), "bare")]},
		"flap": {"name": "flap", "parts": [(square(4), "white")], "translation": [1, 0, 0], "children": ["hinge", "tab"]},
		"hinge": {"name": "hinge", "parts": [(square(5), "red"), (square(5, 1), "bare")], "translation": [0, 0.5, 0]},
		"tab": {"name": "tab", "parts": [(square(6), "white")], "translation": [0, 1, 0]},
		"well_main_left": {"name": "well_main_left", "parts": [(square(7), "white")]},
		"window": {"name": "window", "parts": [(square(8), "glass")]},
		"pilot": {"name": "pilot", "parts": [(square(9), "bare")]},
	}
	parts.update(change)

	def paints(gltf):
		for m in gltf["materials"]:
			m["doubleSided"] = True
			if m["name"] == "white":
				m["extras"] = {"lining": LINING}
			if m["name"] == "glass":
				m["alphaMode"] = "BLEND"
				m["pbrMetallicRoughness"]["baseColorFactor"][3] = 0.3
		gltf["images"][0]["name"] = "paint"
	return edited(writer.glb([p for p in parts.values() if p is not None], PAINTS), paints)


def flexing(sparse=False):
	# The jet with a wing whose tip rises by its shape key, the key's values listed sparsely where asked
	data = jet(wing={"name": "wing", "parts": [(square(12), "white")]})
	gltf, binary = ford.read(data)
	m = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == "wing")]
	rise = np.zeros((6, 3), np.float32)
	rise[[1, 5]] = [0, 0.4, 0]   # the corner both triangles share: gltfpack makes such corners one, whatever each key does with them
	bent = np.zeros((6, 3), np.float32)
	bent[[1, 5]] = [0, 0, 0.006]   # less than gltfpack keeps

	def add(values, **more):
		nonlocal binary
		blob = np.ascontiguousarray(values).tobytes()
		gltf["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": len(blob)})
		binary += blob + b"\0" * (-len(blob) % 4)
		return len(gltf["bufferViews"]) - 1
	whole = {"componentType": 5126, "count": 6, "type": "VEC3", "min": rise.min(axis=0).tolist(), "max": rise.max(axis=0).tolist()}
	if sparse:
		gltf["accessors"].append({**whole, "sparse": {"count": 2, "indices": {"bufferView": add(np.array([1, 5], np.uint16)), "componentType": 5123}, "values": {"bufferView": add(rise[[1, 5]])}}})
	else:
		gltf["accessors"].append({**whole, "bufferView": add(rise)})
	gltf["accessors"].append({"componentType": 5126, "count": 6, "type": "VEC3", "bufferView": add(bent)})
	m["primitives"][0]["targets"] = [{"POSITION": len(gltf["accessors"]) - 2, "NORMAL": len(gltf["accessors"]) - 1}]
	m["extras"], m["weights"] = {"targetNames": ["load"]}, [0]
	gltf["buffers"] = [{"byteLength": len(binary)}]
	return ford.write(gltf, binary)


def drawn(data):
	# {node: [(paint, whether it is drawn on both sides)]} of a model's drawn nodes
	gltf, _ = ford.read(data)
	return {n["name"]: sorted((gltf["materials"][p["material"]]["name"], bool(gltf["materials"][p["material"]].get("doubleSided"))) for p in gltf["meshes"][n["mesh"]]["primitives"]) for n in gltf["nodes"] if "mesh" in n}


class HomesTest(unittest.TestCase):
	def test_what_never_moves_draws_together_and_what_a_joint_carries_with_it(self):
		out = drawn(pack.merge(jet(), JOINTS, {}))
		self.assertEqual(set(out), {pack.MERGED, pack.WELLS, "flap", "tab", "window", "pilot"})
		self.assertEqual([n for n, _ in out[pack.MERGED]], ["bare", "burner", "white"])   # white and red one, the burners' glow its own
		self.assertEqual([n for n, _ in out["flap"]], ["bare", "white"])   # the flap and its red hinge in the one atlas, the hinge's pin bare

	def test_the_nose_well_draws_with_the_airframe(self):
		# its doors leave a gap, so it must not go with the main wells when the engine leaves those out
		def triangles(data):
			gltf, _ = ford.read(data)
			return {n["name"]: sum(gltf["accessors"][p["indices"]]["count"] // 3 for p in gltf["meshes"][n["mesh"]]["primitives"]) for n in gltf["nodes"] if "mesh" in n}
		without, out = triangles(pack.merge(jet(), JOINTS, {})), triangles(pack.merge(jet(well_nose={"name": "well_nose", "parts": [(square(20), "white")]}), JOINTS, {}))
		self.assertEqual([out[n] - without[n] for n in (pack.MERGED, pack.WELLS)], [2, 0])

	def test_a_part_the_engine_finds_by_name_keeps_it_and_hangs_from_its_joint(self):
		flap = {"name": "flap", "parts": [(square(4), "white")], "translation": [1, 0, 0], "children": ["hinge", "tab", "rail_9"]}
		gltf, _ = ford.read(pack.merge(jet(flap=flap, rail_9={"name": "rail_9", "parts": [(square(10), "white")]}), JOINTS, {}))
		at = {n["name"]: i for i, n in enumerate(gltf["nodes"])}
		self.assertIn("rail_9", at)
		self.assertIn("mesh", gltf["nodes"][at["rail_9"]])
		self.assertIn(at["rail_9"], gltf["nodes"][at["flap"]]["children"])

	def test_the_joints_hang_as_they_did(self):
		gltf, _ = ford.read(pack.merge(jet(), JOINTS, {}))
		at = {n["name"]: i for i, n in enumerate(gltf["nodes"])}
		self.assertEqual(gltf["nodes"][at["flap"]]["children"], [at["tab"]])
		self.assertEqual(gltf["nodes"][at["skin"]]["children"], [at["flap"]])   # an empty frame, holding the flap
		self.assertNotIn("mesh", gltf["nodes"][at["skin"]])
		self.assertEqual(gltf["nodes"][at["tab"]]["translation"], [0, 1, 0])

	def test_the_store_and_wing_that_flex_are_whole(self):
		for joints in (JOINTS, JOINTS - {"wing"}):   # named by the points file or not
			gltf, _ = ford.read(pack.merge(flexing(), joints, {}))
			m = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == "wing")]
			self.assertEqual((m["extras"], m["weights"], len(m["primitives"][0]["targets"])), ({"targetNames": ["load"]}, [0], 1))

	def test_the_paints_the_engine_knows_by_name_stay_their_own(self):
		engine = (HERE.parents[1] / "web/src/game/model.ts").read_text()
		sheen = re.findall(r"'(\w+)'", re.search(r"export const SHEEN = new Set\(\[([^\]]*)\]", engine).group(1))
		pattern = re.search(r"\|\|\s*/([^/]+)/i\.test\(m\.name", engine).group(1).split("|")
		lenses = re.findall(r"(\w+):\{ hue", re.search(r"\nconst LENSES=\{([^\n]*)\};", (HERE.parents[1] / "web/src/game/engine.ts").read_text()).group(1))
		self.assertTrue(sheen and pattern and lenses)
		for name in [*sheen, *pattern, *(f"nose_{p}" for p in pattern), *lenses, "burner", "lights"]:
			self.assertTrue(pack.NAMED.fullmatch(name), name)
		self.assertIsNone(pack.NAMED.fullmatch("paint"))


class ImagesTest(unittest.TestCase):
	def test_every_image_the_build_makes_has_its_encoding(self):
		made = set(re.findall(r'(?:packed|filed|lossless)\([^"\n]*, "(\w+)"\)', (HERE / "build.py").read_text()))
		self.assertTrue({"paint", "stores", "burner_glow"} <= made)
		self.assertEqual(made, set(pack.IMAGES))


class PaintTest(unittest.TestCase):
	def test_a_paint_is_drawn_on_both_sides_only_where_its_back_is_seen(self):
		out = drawn(pack.merge(jet(), JOINTS, {"fin": {"white": [2, 0.5]}}))
		self.assertEqual(out[pack.MERGED], [("bare", False), ("burner", False), ("white", False), ("white", True)])
		self.assertEqual(out["flap"], [("bare", False), ("white", False)])
		self.assertEqual(out["window"], [("glass", True)])   # what is seen through keeps both

	def test_only_a_back_that_is_drawn_keeps_its_lining(self):
		gltf, _ = ford.read(pack.merge(jet(), JOINTS, {"fin": {"white": [2, 0.5]}}))
		linings = {(m["name"], bool(m.get("doubleSided"))): m.get("extras", {}).get("lining") for m in gltf["materials"]}
		self.assertEqual((linings[("white", True)], linings[("white", False)]), (LINING, None))


class DenseTest(unittest.TestCase):
	def test_a_sparse_shape_key_reads_as_a_whole_one(self):
		values = []
		for sparse in (False, True):
			gltf, binary = ford.read(flexing(sparse))
			m = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == "wing")]
			values.append(pack.dense(gltf, binary, m["primitives"][0]["targets"][0]["POSITION"]))
		self.assertEqual(values[0].tolist(), values[1].tolist())
		self.assertAlmostEqual(float(values[1][1][1]), 0.4, 6)


class CompareTest(unittest.TestCase):
	def setUp(self):
		self.build, self.backs = flexing(True), {"fin": {"white": [2, 0.5]}}
		self.game = pack.merge(self.build, JOINTS, self.backs)

	def found(self, game, backs=None):
		return pack.compare(self.build, game, JOINTS, self.backs if backs is None else backs)

	def values(self, node, attribute, change):
		# The game model with one node's first primitive's values changed
		gltf, binary = ford.read(self.game)
		p = gltf["meshes"][next(n["mesh"] for n in gltf["nodes"] if n["name"] == node)]["primitives"][0]
		i = p["indices"] if attribute == "indices" else p["targets"][0]["POSITION"] if attribute == "flex" else p["attributes"][attribute]
		a = gltf["accessors"][i]
		v = gltf["bufferViews"][a["bufferView"]]
		values = change(ford.accessor(gltf, binary, i).copy())
		at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
		blob = values.astype(ford.KIND[a["componentType"]]).tobytes()
		return ford.write(gltf, binary[:at] + blob + binary[at + len(blob):])

	def test_alike_finds_nothing(self):
		self.assertEqual(self.found(self.game), [])

	def test_a_part_moved_a_millimetre(self):
		found = self.found(self.values("flap", "POSITION", lambda v: v + [0.001, 0, 0]))
		self.assertTrue(found and all(f.startswith("flap in the atlas, front") for f in found), found)

	def test_a_triangle_lost_and_one_turned_inside_out(self):
		self.assertIn("1 triangles of the build not in the packed model, 0 in it", self.found(self.values("tab", "indices", lambda v: np.concatenate([v[:3], v[:1], v[:1], v[:1]])))[0])
		self.assertIn("1 triangles of the build not in the packed model, 1 in it", self.found(self.values("tab", "indices", lambda v: np.concatenate([v[:3], v[[3, 5, 4]]])))[0])

	def test_triangles_closer_than_the_tolerance_each_find_their_own(self):
		def row(places):
			corners = np.zeros((len(places), 3, 8))
			corners[:, :, :3] = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]]) + np.array(places)[:, None, None] * [1e-3, 0, 0]
			corners[:, :, 5] = 1
			return corners
		built, packed = row([0.084, 0.004, 0.164]), row([0.166, 0.086, 0.006])     # mm: each fits its neighbours, not the third
		self.assertEqual(pack.differing(built, packed), (0, 0))
		self.assertEqual(pack.differing(built, packed[:2]), (1, 0))
		self.assertEqual(pack.differing(built[1:], packed), (0, 1))

	def test_a_flex_lost(self):
		found = self.found(self.values("wing", "flex", lambda v: v * 0))
		self.assertTrue(found and all("wing" in f and "flex 1" in f for f in found), found)   # at rest it reads alike

	def test_a_back_seen_that_is_not_drawn(self):
		self.assertTrue(any("both sides" in f for f in self.found(self.game, {"fin": {"white": [2, 0.5]}, "flap": {"white": [2, 0.5]}})))

	def test_a_joint_lost_moved_or_hung_elsewhere(self):
		def rename(gltf):
			next(n for n in gltf["nodes"] if n["name"] == "tab")["name"] = "other"

		def move(gltf):
			next(n for n in gltf["nodes"] if n["name"] == "tab")["translation"] = [0, 1.01, 0]

		def hang(gltf):
			at = {n["name"]: i for i, n in enumerate(gltf["nodes"])}
			gltf["nodes"][at["flap"]].pop("children")
			gltf["nodes"][at["skin"]]["children"].append(at["tab"])
		for change, says in ((rename, "joint tab: missing"), (move, "joint tab: moved"), (hang, "joint tab: hangs from another node")):
			self.assertIn(says, self.found(edited(self.game, change)))

	def test_a_shape_keys_name_lost(self):
		def change(gltf):
			next(m for m in gltf["meshes"] if m["name"] == "wing").pop("extras")
		self.assertIn("joint wing: its shape keys' names ['load'] became None", self.found(edited(self.game, change)))

	def test_a_part_the_engine_finds_by_name_merged(self):
		def change(gltf):
			next(n for n in gltf["nodes"] if n["name"] == "pilot")["name"] = "crew"
		self.assertIn("pilot: not kept whole", self.found(edited(self.game, change)))


@unittest.skipUnless(ford.GLTFPACK.exists() and shutil.which("node"), "gltfpack or node is not installed here")
class PackedTest(unittest.TestCase):
	def painted(self, picture, turns=True):
		# The flexing jet with this picture for its paint, its key turning no corner where not `turns`
		from PIL import Image

		png = io.BytesIO()
		Image.fromarray(picture).save(png, "PNG")
		gltf, binary = ford.read(flexing(True))
		v = gltf["bufferViews"][gltf["images"][0]["bufferView"]]
		v["byteOffset"], v["byteLength"] = len(binary), len(png.getvalue())
		binary += png.getvalue() + b"\0" * (-len(png.getvalue()) % 4)
		gltf["buffers"] = [{"byteLength": len(binary)}]
		if not turns:
			del next(p for m in gltf["meshes"] for p in m["primitives"] if "targets" in p)["targets"][0]["NORMAL"]
		return ford.write(gltf, binary)

	grain = np.random.default_rng(1).integers(120, 180, (256, 256, 3)).astype(np.uint8)

	def test_a_model_packed_and_decoded_reads_as_built(self):
		build, backs = self.painted(self.grain), {"fin": {"white": [2, 0.5]}}
		with tempfile.TemporaryDirectory(prefix="fa18cpack") as folder:
			with self.assertRaisesRegex(AssertionError, r"left as they were.*\['paint'\]"):   # an image texswap passes over is not shipped as it was
				pack.packed(pack.merge(self.painted(np.full((64, 64, 3), (150, 155, 160), np.uint8)), JOINTS, backs), Path(folder) / "small.glb")
			out = Path(folder) / "game.glb"
			pack.packed(pack.merge(build, JOINTS, backs), out)
			game, _ = ford.read(out.read_bytes())
			self.assertEqual([i["mimeType"] for i in game["images"]], ["image/ktx2"])
			self.assertIn("EXT_meshopt_compression", game["extensionsUsed"])
			self.assertEqual(pack.compare(build, ford.plain(out), JOINTS, backs), [])

	def test_a_key_that_only_slides_its_part_packs_without_normals(self):
		with tempfile.TemporaryDirectory(prefix="fa18cpack") as folder:
			for turns in (True, False):
				out = Path(folder) / "game.glb"
				pack.packed(self.painted(self.grain, turns), out)
				(target,) = [t for m in ford.read(out.read_bytes())[0]["meshes"] for p in m["primitives"] for t in p.get("targets", [])]
				self.assertEqual(sorted(target), ["NORMAL", "POSITION"] if turns else ["POSITION"])


if __name__ == "__main__":
	unittest.main()
