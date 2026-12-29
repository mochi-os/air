# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The same inputs build the same bytes, whatever order Python keeps its sets in, and the points file names every joint the contract
# does. Through heavy.py: 2 GB, a few minutes.
#
# usage: python3 -I test_build.py
import hashlib, json, math, os, struct, subprocess, sys, tempfile, types, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


def draft(folder, variant, seed):
	model, data = Path(folder) / f"{variant}-{seed}.glb", Path(folder) / f"{variant}-{seed}.json"
	# without -I, which has Python ignore the seed: nothing but this folder is on the path either way
	subprocess.run([sys.executable, "-P", "-s", "-B", str(HERE / "build.py"), variant, str(model), str(data), "--draft", "--size", "1024", "--scratch", str(folder)],
		check=True, stdout=subprocess.DEVNULL, env={**os.environ, "PYTHONHASHSEED": str(seed), "OMP_NUM_THREADS": "1"})
	return hashlib.sha256(model.read_bytes()).hexdigest(), data.read_text(), lettered(model.read_bytes()), panels(model.read_bytes()), turning(model.read_bytes())


def panels(raw):
	"""How far out each wing's outer panel reaches, from and to, metres."""
	size = struct.unpack_from("<I", raw, 12)[0]
	document, out = json.loads(raw[20:20 + size]), {}
	for node in document["nodes"]:
		if not node["name"].startswith("wing_outer_"):
			continue
		assert "aileron_" + node["name"][11:] in [document["nodes"][i]["name"] for i in node["children"]]
		ends = []

		def under(i):
			one = document["nodes"][i]
			if "mesh" in one and not one["name"].startswith("aileron_"):
				ends.extend(abs(document["accessors"][p["attributes"]["POSITION"]][k][2]) for p in document["meshes"][one["mesh"]]["primitives"] for k in ("min", "max"))
			for j in one.get("children", []):
				under(j)
		under(document["nodes"].index(node))
		out[node["name"]] = min(ends), max(ends)
	return out


def turning(raw):
	"""The turning propeller's disc: its material, and by side (ahead, behind) the most it covers, what it covers at its rim, its palest colour and its reach."""
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20:20 + size]), raw[28 + size:]
	node = next(n for n in document["nodes"] if n["name"] == "propeller_disc")
	assert document["nodes"].index(node) in document["scenes"][0]["nodes"]   # it does not turn with the propeller
	part = document["meshes"][node["mesh"]]["primitives"][0]

	def read(name, wide):
		a = document["accessors"][part["attributes"][name]]
		start = document["bufferViews"][a["bufferView"]]["byteOffset"]
		return [struct.unpack_from(f"<{wide}f", data, start + i * wide * 4) for i in range(a["count"])]
	rows, out = list(zip(read("POSITION", 3), read("NORMAL", 3), read("COLOR_0", 4), strict=True)), {}
	for side in (1, -1):
		mine = [(math.dist(p, (0, 0, 0)), c) for p, n, c in rows if n[0] * side > 0]
		out[side] = max(c[3] for _, c in mine), max(c[3] for r, c in mine if r > 0.99), max(c[0] for _, c in mine), max(r for r, _ in mine)
	return document["materials"][part["material"]], out


def lettered(raw):
	"""The faces the registration is drawn on: their material, and by side of the aircraft where the line starts and ends, metres forward."""
	size = struct.unpack_from("<I", raw, 12)[0]
	document, data = json.loads(raw[20:20 + size]), raw[28 + size:]
	nodes = {n["name"]: n for n in document["nodes"]}
	assert document["nodes"].index(nodes["registration"]) in nodes["airframe"]["children"]
	part = document["meshes"][nodes["registration"]["mesh"]]["primitives"][0]

	def read(name):
		a = document["accessors"][part["attributes"][name]]
		view = document["bufferViews"][a["bufferView"]]
		wide = view["byteLength"] // a["count"] // 4
		return [struct.unpack_from(f"<{wide}f", data, view["byteOffset"] + i * wide * 4) for i in range(a["count"])]
	rows = list(zip(read("POSITION"), read("NORMAL"), read("TEXCOORD_0"), strict=True))
	ends = {}
	for side in (1, -1):
		mine = [(p, n, q) for p, n, q in rows if p[2] * side > 0]
		start, end = min(mine, key=lambda r: r[2][0])[0][0], max(mine, key=lambda r: r[2][0])[0][0]
		ends[side] = start, end, all(n[2] * side > 0 for _, n, _ in mine), max(q[1] for *_, q in mine)
	return document["materials"][part["material"]], ends


class Sheets(unittest.TestCase):
	def test_seam(self):
		"""Faces of one paint that meet where the body's sheet hands over to the wings' lie each on its own sheet, and nothing lies over anything else."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		sys.dont_write_bytecode = True
		import numpy as np
		import build
		soup, places, wears = build.sheets.Soup(), [], []
		for k, sheet in enumerate(("paint", "wings", "wings")):
			for t in ([(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 1), (0, 1)]):
				places.append([(k + x, 0.0, -y) for x, y in t])
				wears.append(sheet)
		soup.places, soup.wears, soup.node, soup.paint, soup.smooth = np.array(places), wears, ["airframe"] * 6, ["white"] * 6, [0.7] * 6
		soup.patch = ["skin"] * 6
		soup.nodes = {"airframe": (None, (0.0, 0.0, 0.0))}
		soup.normals = build.sheets.normals(soup)
		build.lay(soup, 256)
		self.assertGreaterEqual(soup.uv.min(), 0)
		self.assertLessEqual(soup.uv.max(), 1)
		for sheet in build.SHEETS:
			shown, _, twice = build.sheets.raster(soup, sheet, (256, 256))
			self.assertEqual(set(shown[shown >= 0].tolist()), set(np.flatnonzero(np.array(wears) == sheet).tolist()))
			self.assertEqual(twice, 0)

	def test_both_sides(self):
		"""A thin sheet seen from both sides is painted as two whole pieces: a patch of paint to each triangle shows every edge."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		sys.dont_write_bytecode = True
		import numpy as np
		import build
		soup = build.sheets.Soup()
		front = np.array([[(x + a, b, 0.0) for a, b in t] for x in range(3) for t in ([(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 1), (0, 1)])], float)
		soup.places = np.concatenate([front, front[:, ::-1]])
		soup.patch, soup.wears, soup.node, soup.paint, soup.smooth = ["sheet"] * 6 + ["sheet.back"] * 6, ["wings"] * 12, ["airframe"] * 12, ["white"] * 12, [0.7] * 12
		soup.nodes = {"airframe": (None, (0.0, 0.0, 0.0))}
		soup.normals = build.sheets.normals(soup)
		build.lay(soup, 256)
		self.assertEqual([len(set(soup.island[k:k + 6].tolist())) for k in (0, 6)], [1, 1])
		self.assertNotEqual(soup.island[0], soup.island[6])


class Joined(unittest.TestCase):
	def test_a_joint_has_no_cracks(self):
		"""Two skins of the wing that meet along a curve, each with corners of its own there, share every one of them after; what is not wing is left alone."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import numpy as np
		import build
		ring = lambda turns, x, out=0.0: np.array([[x, (0.2 + out) * np.sin(t), (0.2 + out) * np.cos(t)] for t in turns])

		def strip(a, b):
			return [t for i in range(len(a) - 1) for t in ((a[i], b[i + 1], a[i + 1]), (a[i], b[i], b[i + 1]))]
		one, two = np.linspace(0.2, 1.4, 25), np.linspace(0.2, 1.4, 37)
		left, right = strip(ring(one, -0.1), ring(one, 0)), strip(ring(two, 0, 0.0002), ring(two, 0.1))
		soup, apart = build.sheets.Soup(), strip(ring(one, 0.0001, 0.0001), ring(one, 0.05, 0.0001))
		soup.places = np.array(left + right + apart, float)
		soup.normals = soup.places * [0, 5, 5]
		many = len(left), len(right), len(apart)
		soup.node = ["airframe"] * many[0] + ["wing_outer_right"] * many[1] + ["flap_right"] * many[2]
		soup.patch = ["wing.right.inner"] * many[0] + ["wing.right.outer"] * many[1] + ["flap.right"] * many[2]
		soup.paint, soup.wears, soup.smooth = ["paint"] * sum(many), ["wings"] * sum(many), [0.7] * sum(many)

		def open_():
			mine = soup.places[np.char.startswith(np.array(soup.patch), "wing.")]
			at = np.unique(np.round(mine.reshape(-1, 3) / 1e-7).astype(int), axis=0, return_inverse=True)[1].reshape(-1, 3)
			edges = np.sort(np.concatenate([at[:, [0, 1]], at[:, [1, 2]], at[:, [2, 0]]]), 1)
			points = np.zeros((at.max() + 1, 3))
			points[at] = mine
			rim, count = np.unique(edges, axis=0, return_counts=True)
			return int((np.abs(points[rim[count == 1]][:, :, 0]).max(1) < 0.001).sum())
		self.assertEqual(open_(), 24 + 36)
		area = np.linalg.norm(np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0]), axis=1).sum()
		build.joined(soup)
		self.assertEqual(open_(), 0)
		after = np.cross(soup.places[:, 1] - soup.places[:, 0], soup.places[:, 2] - soup.places[:, 0])
		self.assertAlmostEqual(np.linalg.norm(after, axis=1).sum() / area, 1, delta=0.005)
		self.assertGreater((after * soup.normals.mean(1)).sum(1).min(), 0)   # none turned over
		self.assertEqual(len({len(getattr(soup, n)) for n in ("node", "paint", "wears", "smooth", "patch")} | {len(soup.places), len(soup.normals)}), 1)
		flap = np.array(soup.node) == "flap_right"
		self.assertEqual(np.abs(soup.places[flap] - np.array(apart)).max(), 0)
		soup.places = soup.places[:, ::-1]
		with self.assertRaisesRegex(ValueError, "wound against"):
			build.joined(soup)


class Shade(unittest.TestCase):
	def test_grain_goes_and_a_shadow_stays(self):
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import build
		import numpy as np
		uv = np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], float) * 0.9 + 0.05
		soup = types.SimpleNamespace(uv=uv, wears=["paint"] * 2, island=np.zeros(2, int))
		true = np.where(np.arange(128) < 64, 230.0, 90.0)[None].repeat(128, 0)
		random = np.random.default_rng(5)
		shade = np.clip(random.binomial(64, true / 255) / 64 * 255, 0, 255).astype(np.uint8)
		out = build.evened(soup, "paint", shade).astype(float)
		inside = np.s_[16:112, 12:116]
		before, after = (np.abs(v[inside] - true[inside]) for v in (shade.astype(float), out))
		away = np.abs(np.arange(12, 116) - 63.5) > 4
		self.assertLess(after[:, away].std(), before[:, away].std() / 3)
		self.assertLess(after[:, ~away].mean(), 6)   # neither side of the edge drawn into the other
		self.assertTrue((out[:4] == shade[:4]).all())   # nothing off the island is touched

	def test_a_texel_the_bake_missed_is_filled_and_a_dark_place_stays(self):
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import build
		import numpy as np
		uv = np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], float) * 0.9 + 0.05
		soup = types.SimpleNamespace(uv=uv, wears=["paint"] * 2, island=np.zeros(2, int))
		shade = np.full((128, 128), 250, np.uint8)
		shade[[30, 60, 60, 61], [40, 80, 81, 82]] = 0   # alone, and three along an edge
		shade[90:104, 30:44] = 0
		out = build.evened(soup, "paint", shade).astype(float)
		self.assertGreater(out[24:70, 34:90].min(), 245)
		self.assertEqual(out[92:102, 32:42].max(), 0)


	def test_a_deep_shade_holds_no_black_specks(self):
		"""Where a texel sees a little sky, some of its samples find none: that one is evened with the rest and not left black among them."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import build
		import numpy as np
		uv = np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], float) * 0.9 + 0.05
		soup = types.SimpleNamespace(uv=uv, wears=["paint"] * 2, island=np.zeros(2, int))
		random = np.random.default_rng(7)
		for share in (0.015, 0.03, 0.06):
			shade = (random.binomial(64, share, (128, 128)) / 64 * 255 + 0.5).astype(np.uint8)
			self.assertGreater((shade[16:112, 16:112] == 0).mean(), 0.01)   # the bake's own specks
			out = build.evened(soup, "paint", shade).astype(float)[16:112, 16:112]
			self.assertGreater(out.min(), share * 255 * 0.3)
			self.assertLess(abs(out.mean() / (share * 255) - 1), 0.2)


class Bled(unittest.TestCase):
	def test_no_seam_rings(self):
		"""A glossy island on a sheet of another finish keeps its own gloss right up to its edge."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import build
		import numpy as np
		from PIL import Image
		uv = np.array([[[0.1, 0.13], [0.83, 0.21], [0.77, 0.9]], [[0.1, 0.13], [0.77, 0.9], [0.17, 0.8]]])
		soup = types.SimpleNamespace(uv=uv, wears=["paint"] * 2, island=np.zeros(2, int))
		index = build.sheets.grown(build.sheets.raster(soup, "paint", (256, 256))[1]) >= 0
		small = index.reshape(128, 2, 128, 2).any((1, 3))
		with tempfile.TemporaryDirectory() as folder:
			made = {"paint": (Path(folder) / "a.jpg", Path(folder) / "b.jpg", None)}
			for file, on in zip(made["paint"], (index, small)):
				Image.fromarray(np.where(on[..., None], (237, 41, 140), (255, 160, 0)).astype(np.uint8)).save(file, "JPEG", quality=100, subsampling=0)
			build.bled(soup, made, 256)
			for file, on in zip(made["paint"], (index, index.reshape(128, 2, 128, 2).all((1, 3)))):
				self.assertLessEqual(np.abs(np.asarray(Image.open(file)).astype(int)[on] - (237, 41, 140)).max(), 4)


class Plate(unittest.TestCase):
	def test_rim_has_no_steps(self):
		"""The maker's plate fades in over its texel's width, whatever the texel's place, and covers what it should."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import numpy as np
		import paint
		_, _, long, half = paint.LINES["blade"]["oval"]
		texel = 0.03
		for turn in np.radians([0, 35, 90, 200]):
			along = 1 + np.arange(-20, 21) * 0.1 * texel / half
			out, back = long * np.cos(turn) * along, half * np.sin(turn) * along
			_, share = paint.plated(out, back, np.full(len(out), texel))
			self.assertLess(np.abs(np.diff(share)).max(), 0.4)
			self.assertGreater(share[0], 0.95)
			self.assertLess(share[-1], 0.05)
		x, y = (v.ravel() for v in np.meshgrid(np.arange(-1.7, 1.7, texel), np.arange(-1.1, 1.1, texel)))
		self.assertAlmostEqual(paint.plated(x, y, np.full(len(x), texel))[1].sum() * texel**2, np.pi * long * half, delta=0.05)

	def test_forward_face_lies_finer(self):
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import numpy as np
		import build
		soup, front = build.sheets.Soup(), np.array([[(0, 0, 0), (0, 0, -1), (0, 1, -1)], [(0, 0, 0), (0, 1, -1), (0, 1, 0)]], float)
		if np.cross(front[0, 1] - front[0, 0], front[0, 2] - front[0, 0])[0] < 0:
			front = front[:, ::-1]
		soup.places = np.concatenate([front, front[:, ::-1] - (0.5, 0, 0), front + (3, 0, 0)])
		soup.patch, soup.wears, soup.node, soup.paint, soup.smooth = ["blade.2"] * 4 + ["blade.lead"] * 2, ["wings"] * 6, ["airframe"] * 6, ["white"] * 6, [0.7] * 6
		soup.nodes = {"airframe": (None, (0.0, 0.0, 0.0))}
		soup.normals = build.sheets.normals(soup)
		texel = build.lay(soup, 256)
		self.assertAlmostEqual(texel[2] / texel[0], build.MARKED, places=4)
		self.assertAlmostEqual(texel[4], texel[2], places=6)


class Build(unittest.TestCase):
	def test_repeats(self):
		with tempfile.TemporaryDirectory(dir=os.environ.get("SR22_SCRATCH")) as folder, ThreadPoolExecutor(2) as pool:
			one, two = pool.map(lambda seed: draft(folder, "sr22t", seed), (1, 2))
		self.assertEqual(one[0], two[0])
		self.assertEqual(one[1], two[1])
		joints = json.loads(one[1])["joints"]
		for name in ("aileron_left", "aileron_right", "flap_left", "flap_right", "elevator", "rudder", "propeller", "propeller_blades", "propeller_disc", "door_left", "door_right", "door_baggage", "parachute_cover", "strap_cover_left", "strap_cover_right"):
			self.assertIn(name, joints)
		for name, reach in one[3].items():   # what the game takes away when a wing breaks (shed_panels)
			self.assertGreater(reach[0], 3.6)   # metres out: all of it outboard of the flap,
			self.assertGreater(reach[1], 5.8)   # out to the tip
		self.assertEqual(sorted(one[3]), ["wing_outer_left", "wing_outer_right"])
		lights = json.loads(one[1])["points"]["lights"]
		self.assertEqual({k for k, v in lights.items() if "node" in v}, {k for k in lights if "_tip_" in k or "_aft_" in k})
		material, sides = one[4]
		self.assertEqual((material["name"], material["alphaMode"]), ("propeller_disc", "BLEND"))
		for most, rim, _, reach in sides.values():
			self.assertTrue(0.15 < most < 0.35, most)   # four blades cover about a quarter of the circle near their roots,
			self.assertLess(rim, 0.05)   # and little of it at their tips
			self.assertAlmostEqual(reach, 0.99, 1)
		self.assertGreater(sides[1][2], 0.5)   # the pale bands show from ahead,
		self.assertLess(sides[-1][2], 0.05)   # and not to the pilot
		material, ends = one[2]
		self.assertEqual((material["name"], material["alphaMode"], material["pbrMetallicRoughness"]["baseColorFactor"][3]), ("registration", "BLEND", 0))
		self.assertLess(ends[1][0], ends[1][1])   # it reads forward to starboard,
		self.assertGreater(ends[-1][0], ends[-1][1])   # aft to port,
		for start, end, out, top in ends.values():
			self.assertAlmostEqual(abs(end - start), 57 * 0.0254, 2)
			self.assertTrue(out)   # faces outward,
			self.assertAlmostEqual(top, 0.6, 2)   # and stands the right way up



class Ends(unittest.TestCase):
	"""The walls that close the wing's, tailplane's and horn's ends stand in from the skin's edge and stop short of the skin, and the skin's
	inner face past them stands inside it: flush or touching, a wall draws through as dots, and two faces in one place shade each other black in the bake."""
	def test_nothing_lies_on_the_skin(self):
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import exterior
		import numpy as np
		m = exterior.assemble("sr22")
		found = {name: np.asarray(p, float)[f] for node in m.parts.values() for name, (p, f, _) in node.patches.items()}
		share = np.array([(i, j, 12 - i - j) for i in range(13) for j in range(13 - i)]) / 12
		last = {"wing.right.root": 1, "wing.right.middle": 1, "wing.right.outer": -1, "wing.right.end": -1, "tailplane.right": 1, "horn.right": -1}
		for skin, way in last.items():
			near = found[skin][(way * found[skin][:, :, 2] > (way * found[skin][:, :, 2]).max() - 5).any(1)]
			on = np.einsum("sk,tkd->tsd", share, near).reshape(-1, 3)
			walls = [w for w in (f"{skin}.cap", f"{skin}.torn") if w in found]
			self.assertTrue(walls, skin)
			for name in (*walls, f"{skin}.back"):
				points = np.unique(found[name].reshape(-1, 3), axis=0)
				off = np.array([np.sqrt(((on - p) ** 2).sum(1).min()) for p in points])
				self.assertGreater(off.min(), 0.012, name)
				if name in walls:
					self.assertGreater((way * found[skin][:, :, 2]).max() - (way * found[name][:, :, 2]).max(), 0.8 * exterior.RIB, name)
				else:
					self.assertGreater(np.median(off), 0.02, name)


class Doors(unittest.TestCase):
	def test_baggage_door_swings_clear(self):
		"""No part of it passes through the side ahead of its opening as it swings."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import exterior
		import numpy as np
		m = exterior.assemble("sr22")
		door = exterior.metres(np.vstack([np.asarray(p, float) for p, _, _ in m.parts["door_baggage"].patches.values()]))
		front = min(q[0] for q in exterior.FACTS["openings"]["door baggage"]) - exterior.GAP
		worst = 0
		for angle in np.radians((2, 10, 30, 60, 100)):
			turned = exterior.posed(m, {"door.baggage": float(angle)})["door_baggage"]
			p = (door @ turned[:3, :3].T + turned[:3, 3]) / 0.0254
			fs, wl, bl = 145 - p[:, 0], 90 + p[:, 1], p[:, 2]
			near = (fs < front) & (fs > front - 4) & (bl < 0)
			for s, w, b in zip(fs[near], wl[near], bl[near]):
				worst = max(worst, min(front - s, float(exterior.A.skin(round(float(s), 1), float(w))) + b))
		self.assertGreater(p[:, 2].min(), -60)
		self.assertLess(p[:, 2].min(), -40)   # and it did open, outward
		self.assertLess(worst, 0.06)

	def test_nothing_shows_the_sky_through_the_baggage_opening(self):
		"""Looked into from outside with its door open, no face is met from its back, which is not drawn, ahead of the one that shows."""
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import exterior
		import numpy as np
		m = exterior.assemble("sr22")
		parts = [(np.asarray(p, float)[f], finish) for node, part in m.parts.items() if not node.startswith("door_") for p, f, finish in part.patches.values()]
		faces, pane = np.concatenate([f for f, _ in parts]), np.concatenate([np.full(len(f), finish in ("glass", "lens")) for f, finish in parts])
		near = (faces[..., 0].max(1) > 150) & (faces[..., 0].min(1) < 250) & (faces[..., 1].min(1) < 118)
		faces, pane = faces[near], pane[near]
		faces = exterior.metres(faces)
		every = [faces[:, 0], faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]]
		every.append(np.cross(every[1], every[2]))
		line = exterior.outline("door baggage")
		at = [(s, t) for s in np.arange(195.5, 219.2, 1.5) for t in np.arange(line[:, 1].min() + 0.4, line[:, 1].max(), 1.2) if exterior.within(np.array([s]), np.array([t]), line)[0] > 0.1]
		aim = exterior.metres(np.array([exterior.A.place(s, t / exterior.GIRTH) for s, t in at]) * [1, 1, -1])
		into = np.array([exterior.A.way(s, t / exterior.GIRTH) for s, t in at]) * [1, -1, 1]   # the skin's way in there, in the engine's axes
		self.assertGreater(len(aim), 200)
		lost = []
		for eye in ([240, 125, -70], [205, 128, -60], [175, 120, -70], [225, 105, -60], [205, 150, -50]):
			eye = exterior.metres(np.array(eye, float))
			# only the faces that reach into the cone the opening fills from there
			middle = aim.mean(0) - eye
			far, wide = np.linalg.norm(middle), np.linalg.norm(aim - aim.mean(0), axis=1).max() + 0.02
			centre, reach = faces.mean(1) - eye, np.linalg.norm(faces - faces.mean(1, keepdims=True), axis=2).max(1)
			along = centre @ (middle / far)
			keep = np.linalg.norm(centre - along[:, None] * (middle / far), axis=1) < wide * np.maximum(along, 0) / (far - wide) + reach
			a, e, g, out, clear = every[0][keep], every[1][keep], every[2][keep], every[3][keep], pane[keep]
			for to, inward in zip(aim, into):
				way = to - eye
				h = np.cross(way, g); d = (e * h).sum(1); ok = np.abs(d) > 1e-9
				k = np.where(ok, 1 / np.where(ok, d, 1), 0); s = eye - a; u = k * (s * h).sum(1); q = np.cross(s, e); v = k * (way * q).sum(1); t = k * (g * q).sum(1)
				hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0.9)
				drawn = hit & (clear | (out @ way < 0))   # a window shows from both its sides
				if inward @ way > 0.3 * np.linalg.norm(way) and (not drawn.any() or t[drawn].min() * np.linalg.norm(way) > t[hit].min() * np.linalg.norm(way) + 0.0005):
					lost.append((np.round(eye, 1).tolist(), np.round(to, 2).tolist()))
		self.assertEqual(lost[:5], [], len(lost))

	def test_an_open_doors_inside_is_lit(self):
		sys.path[:0] = [str(HERE), str(HERE.parent)]
		import build
		import numpy as np
		square = lambda x: [[(x, 0), (x + 0.5, 0), (x + 0.5, 1)], [(x, 0), (x + 0.5, 1), (x, 1)]]
		solid = types.SimpleNamespace(uv=np.array(square(0) + square(0.5), float), wears=["paint"] * 4, island=np.array([0, 0, 1, 1]))
		shut, wide = {"paint": np.full((8, 8), 10, np.uint8)}, {"paint": np.full((8, 8), 210, np.uint8)}
		out = build.lit(solid, np.array([0, 0, 0.5, 0.5], np.float32), shut, wide)["paint"]
		self.assertEqual((out[:, 1:3].min(), out[:, 1:3].max(), out[:, 5:7].min(), out[:, 5:7].max()), (10, 10, 110, 110))


if __name__ == "__main__":
	unittest.main()
