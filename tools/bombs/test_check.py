# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# usage: python3 -I test_check.py
import io, json, math, struct, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "verify"))

import check  # noqa: E402
from test_verify import guess_counts  # noqa: E402

INCH = 0.0254


def prism(x0, x1, radius, sides=16, top=0.0):
	# A closed prism along x (inches) with a vertex straight up, its corners
	# `radius` off the axis, raised `top` inches: (vertices in metres, faces)
	ring = [(radius * math.cos(2 * math.pi * k / sides), radius * math.sin(2 * math.pi * k / sides)) for k in range(sides)]
	v = [(x * INCH, (y + top) * INCH, z * INCH) for x in (x0, x1) for y, z in ring]
	f = [tuple(range(sides)), tuple(range(2 * sides - 1, sides - 1, -1))]
	f += [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
	tris = [(a[0], a[i], a[i + 1]) for a in f for i in range(1, len(a) - 1)]
	return np.array(v, float), np.array(tris, int)


def block(x0, x1, y0, y1, z0, z1):
	# A closed box, inches: (vertices in metres, faces)
	v = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float) * INCH
	f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
	return v, np.array(f, int)


def write(path, nodes):
	# A minimal glTF binary whose nodes each hold pieces of several finishes:
	# nodes {name: [(vertices, faces, finish)]}, one primitive a piece
	blob = bytearray()
	views, accessors, meshes, out = [], [], [], []
	finishes = sorted({finish for pieces in nodes.values() for _, _, finish in pieces})

	def view(data):
		while len(blob) % 4:
			blob.append(0)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes})
		blob.extend(data.tobytes())
		return len(views) - 1

	for name, pieces in nodes.items():
		primitives = []
		for v, f, finish in pieces:
			for data, kind, count, width in ((np.asarray(v, np.float32), 5126, len(v), "VEC3"), (np.asarray(f, np.uint32).ravel(), 5125, f.size, "SCALAR")):
				accessors.append({"bufferView": view(data), "componentType": kind, "count": int(count), "type": width})
			primitives.append({"attributes": {"POSITION": len(accessors) - 2}, "indices": len(accessors) - 1, "material": finishes.index(finish)})
		meshes.append({"primitives": primitives})
		out.append({"name": name, "mesh": len(meshes) - 1})
	gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(out)))}], "nodes": out, "meshes": meshes,
		"accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}], "materials": [{"name": f} for f in finishes]}
	text = json.dumps(gltf).encode()
	text += b" " * (-len(text) % 4)
	while len(blob) % 4:
		blob.append(0)
	total = 12 + 8 + len(text) + 8 + len(blob)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(text), 0x4E4F534A) + text +
		struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))


def bomb(path, radius=5.48, closure=False, aft=-7.0, forward=7.0, height=1.596, width=1.74, switch=3.5, collar=2.76, skirt=2.38, head=None, reach=7.55,
		fin=True, nose=None, tail=-50.72, mount=None, gravity=0.0, marks=0.0, bulge=0.0, bore=None):
	# A prism "BLU-111" about its centre of gravity, inches: the case, two
	# lugs `height` over its top and `width` across, `forward` and `aft` of
	# the origin, the switch `switch` aft of the forward lug, the proximity
	# sensor (its collar `collar` round on the nose face, its radome `skirt`
	# round with its tip `head` ahead of the face, where the facts draw it),
	# and a fin whose blades reach `reach`; and its points file, its nose (on the
	# sensor's tip), tail, mount and gravity where given and its lugs `marks`
	# aft of the lugs; the case `bulge` wider from 10 to 20 in ahead of the
	# origin, its widest there and not between the lugs; the fin's tube open
	# aft round a `bore` that wide, 4 in deep (the facts' own unless given, shut where 0); an Air Force bomb's `closure` in
	# the charging well in place of the switch
	layout = check.FACTS["layout"]["blu111"]["sensor"]
	bore = check.value(check.FACTS["layout"]["blu111"]["fin"]["bore"])["radius"] if bore is None else bore
	tip = layout["dome"]["value"][1]
	head = tip if head is None else head
	nose = 33.78 + head if nose is None else nose
	thick = layout["collar"]["value"]
	body = [prism(-24.7, 33.78, radius) + ("paint",), prism(33.78, 33.78 + thick, collar) + ("collar",), prism(33.78 + thick, 33.78 + head, skirt, sides=64) + ("sensor",),   # round enough that its facets' sag stays inside the skirt's tolerance
		block(33.78 + thick, 33.78 + 1.63, skirt - 0.1, collar - 0.06, -0.4, 0.4) + ("sensor",)]   # a tab standing on the skirt and sunk into it, which the skirt's row must not read
	if bulge:
		body.append(prism(10.0, 20.0, radius + bulge) + ("paint",))
	for at in (forward, aft):
		body.append(block(at - 0.6, at + 0.6, radius - 0.25, radius + height, -width / 2, width / 2) + ("metal",))
	if closure:
		body.append(prism(forward - switch - 1.35, forward - switch + 1.35, 0.1, top=radius) + ("closure",))
	else:
		body.append(prism(forward - switch - 0.95, forward - switch + 0.95, 0.4, top=radius) + ("red",))
		body.append(prism(forward - switch - 0.72, forward - switch + 0.72, 0.3, top=radius + 0.8) + ("brass",))
	nodes = {"body": body}
	if fin:
		nodes["fin"] = [prism(-50.72, -24.7, 4.4) + ("fin",), block(-50.4, -43.0, -reach, reach, -0.05, 0.05) + ("fin",)]
		if bore:
			nodes["fin"].append(prism(-50.72, -46.72, bore) + ("fin",))
	write(path / "b.glb", nodes)
	points = {"joints": {}, "points": {"nose": [nose * INCH, 0, 0], "tail": [tail * INCH, 0, 0], "gravity": [gravity * INCH, 0, 0],
		"mount": [0, (mount if mount is not None else radius) * INCH, 0], "lugs": [[(forward - marks) * INCH, radius * INCH, 0], [(aft - marks) * INCH, radius * INCH, 0]]}}
	(path / "b.json").write_text(json.dumps(points))
	return path / "b.glb", path / "b.json"


def dressed(path, carried=False, shade=True, apart=False, rough=0.0, metal=0.0, thin=0.0, over=False):
	# A sheet of the fin's paint and one of bare metal, each half in deep shade:
	# their colour (which may have `carried` the shade too) and their surface map
	# (its `shade` unread by the material, or read from a map `apart`, or a finish
	# `rough` or `metal` off its facts, or one off by `thin` along an edge of many
	# narrow faces); or one laid `over` the other on the image
	layout, surfaces, size, names = check.FACTS["layout"]["blu111"], check.FACTS["surfaces"]["value"], 64, ["fin", "metal"]
	colour, surface = np.zeros((size, size, 3)), np.zeros((size, size, 3))
	surface[..., 0] = 1.0
	surface[:, : size // 2, 0] = 0.4
	for i, name in enumerate(names):   # each a half of the image, top and bottom
		rows = slice(i * size // 2, (i + 1) * size // 2)
		light = (np.array(layout["finishes"]["value"][name]) / 255) ** 2.2 * (0.45 + 0.55 * surface[rows, :, :1] if carried else 1.0)
		colour[rows] = light ** (1 / 2.2)
		surface[rows, :, 1], surface[rows, :, 2] = surfaces[name][0] + rough * i, surfaces[name][1] - metal * i
		surface[rows, :5, 1] += thin
	pictures = []
	for image in (colour, surface) + ((surface,) if apart else ()):
		pictures.append(io.BytesIO())
		Image.fromarray((image * 255 + 0.5).astype(np.uint8)).save(pictures[-1], "PNG")
	blob, views, accessors, primitives = bytearray(), [], [], []

	def view(raw):
		while len(blob) % 4:
			blob.append(0)
		views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw)})
		blob.extend(raw)
		return len(views) - 1

	across = [0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.35, 0.65, 0.98] if thin else np.linspace(0.02, 0.98, 9)
	x, y = np.meshgrid(across, np.linspace(0.02, 0.98, 9))
	corner = np.arange(81).reshape(9, 9)
	quads = np.stack([corner[:-1, :-1], corner[:-1, 1:], corner[1:, 1:], corner[:-1, :-1], corner[1:, 1:], corner[1:, :-1]], -1).ravel()
	for i in range(2):
		for raw, form, count, width in ((np.stack([x, (y + (0 if over else i)) / 2], -1).astype("<f4"), 5126, 81, "VEC2"), (quads.astype("<u4"), 5125, len(quads), "SCALAR"), (np.stack([x, y, 0 * x + i], -1).astype("<f4"), 5126, 81, "VEC3")):
			accessors.append({"bufferView": view(raw.tobytes()), "componentType": form, "count": count, "type": width})
		primitives.append({"attributes": {"TEXCOORD_0": 3 * i, "POSITION": 3 * i + 2}, "indices": 3 * i + 1, "material": i})
	material = lambda name: {"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1}}} | ({"occlusionTexture": {"index": 2 if apart else 1}} if shade else {})
	images = [{"bufferView": view(p.getvalue()), "mimeType": "image/png"} for p in pictures]
	text = json.dumps({"asset": {"version": "2.0"}, "meshes": [{"primitives": primitives}], "materials": [material(n) for n in names], "accessors": accessors,
		"images": images, "textures": [{"source": i} for i in range(len(images))], "bufferViews": views}).encode()
	text += b" " * (-len(text) % 4)
	path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(blob)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob))
	return path


def turned(piece, roll):
	# a piece standing up from the axis, turned to a roll from the top (the bomb's right positive)
	v, f = piece
	a = math.radians(roll)
	return np.stack([v[:, 0], v[:, 1] * math.cos(a) - v[:, 2] * math.sin(a), v[:, 1] * math.sin(a) + v[:, 2] * math.cos(a)], -1), f


class KitTest(unittest.TestCase):
	# the rows a guided kit's parts have, on plain stand-ins: a case with only
	# those parts on it, each moved in turn
	def rows(self, bomb, facts, pieces, nose):
		with tempfile.TemporaryDirectory() as folder:
			write(Path(folder) / "b.glb", {"body": pieces})
			points = {"nose": [nose, 0, 0], "tail": [-2.0, 0, 0], "gravity": [0, 0, 0], "mount": [0, 0.14, 0], "lugs": [[0.18, 0.14, 0], [-0.18, 0.14, 0]]}
			(Path(folder) / "b.json").write_text(json.dumps({"joints": {}, "points": points}))
			return {r["what"] for r in check.measure(bomb, Path(folder) / "b.glb", Path(folder) / "b.json") if r["fact"] in facts and check.failed(r)}

	def at(self, bomb):
		gravity = check.kind(check.FACTS["layout"], bomb)["lug"]["value"] + check.value(check.kind(check.FACTS, bomb)["gravity"])
		return lambda station: gravity - station

	def paveway(self, aft=0.0, front=0.0, back=0.0, adapter=0.0, wide=0.0, strap=0.0, height=0.0):
		# a GBU-12's guidance group and raceway, each part off its place by its key
		at, layout = self.at("gbu12"), check.kind(check.FACTS["layout"], "gbu12")
		seeker, race = layout["seeker"]["value"], layout["raceway"]["value"]
		r = check.value(check.FACTS["gbu12"]["guidance"]["diameter"]) / 2
		joint, edge = seeker["seams"][-1] + aft, seeker["fairing"]["skirt"] if "skirt" in seeker["fairing"] else seeker["fairing"]["back"]
		tube = lambda s0, s1, radius, finish: prism(at(s1), at(s0), radius, sides=64) + (finish,)
		pieces = [tube(0, 60, 5.48, "paint"), tube(seeker["cone"][-1][0], joint - 0.05, r + wide, seeker["group"]), tube(joint - 0.05, joint + 0.05, r - 0.04, "kit"), tube(joint + 0.05, edge + adapter, r, "kit"),
			tube(seeker["ring"]["front"] + front, seeker["ring"]["back"] + back, seeker["ring"]["outer"], seeker["group"]),
			turned(block(at(race["joints"][3]), at(race["joints"][1]), 5.0, 5.48 + race["height"] + height, -0.1, 0.1), race["roll"]) + ("kit",)]
		pieces += [tube(s - 0.3 + (strap if i == 1 else 0), s + 0.3 + (strap if i == 1 else 0), 5.6, "strap") for i, s in enumerate(race["straps"]["stations"])]
		return self.rows("gbu12", {"guidance", "raceway"}, pieces, at(seeker["tip"]) * INCH)

	def test_a_laser_kits_parts_fail_apart(self):
		self.assertEqual(self.paveway(), set())
		for name, amount, what in (("aft", 0.2, "the tip to the guidance group's aft end"), ("front", 0.1, "the ring fin's front from the tip"), ("back", -0.1, "the ring fin's back from the tip"), ("adapter", 0.1, "the adapter's aft edge from the case's nose face"),
				("wide", 0.05, "the guidance group's body across"), ("strap", 0.1, "the raceway's strap 2 from the case's nose face"), ("height", -0.15, "the raceway's height over the case")):
			with self.subTest(moved=name):
				self.assertEqual(self.paveway(**{name: amount}), {what})

	def paveway4(self, **off):
		# a Paveway IV's own parts, each off its place by its key
		at, layout, by = self.at("paveway4"), check.kind(check.FACTS["layout"], "paveway4"), lambda name: off.get(name, 0.0)
		seeker, more, cover = (check.value(layout[k]) for k in ("seeker", "enhanced", "hardback"))
		level, edge, crown = check.monotone(seeker["profile"]), check.monotone(cover["edge"]), check.monotone(cover["crown"])
		bar = lambda s0, s1, low, high, half, finish, roll=0.0: turned(block(at(s1), at(s0), low, high, -half, half), roll) + (finish,)
		joint, end = seeker["seams"][-1] + by("aft"), seeker["fairing"]["back"] + by("adapter")
		pieces = [prism(at(60), at(6), 5.0, sides=64) + ("paint",), prism(at(-15.5), at(-22), 4.0 + by("wide"), sides=64) + ("kit",), prism(at(joint + 0.05), at(joint - 0.05), float(level(joint)) - 0.04, sides=64) + ("kit",),
			prism(at(end), at(joint + 0.1), float(level(end)), sides=64) + ("kit",), prism(at(seeker["ring"]["back"]), at(seeker["ring"]["front"]), seeker["ring"]["outer"], sides=64) + ("kit",)]
		for s in seeker["ports"]["stations"]:
			pieces.append(bar(s - 0.35, s + 0.35, 3.9, float(level(s)) + 0.01, 0.35, "collar", seeker["ports"]["roll"] + by("port")))
		lid = more["antennas"]
		for name, roll in (("upper", 0), ("lower", 180)):
			s, r = lid["station"] + by(name), lid["lid"]["radius"] + by(name + "_across") / 2
			pieces.append(bar(s - r, s + r, 3.5, lid["lid"]["reach"][1] + by(name + "_top"), r, "kit", roll))
		for i, (s, roll) in enumerate(more["panel"]["fasteners"]):
			r = float(level(s)) + more["panel"]["height"]
			pieces.append(bar(s - 0.2, s + 0.2, r - 0.1, r + 0.1, 0.2, "brass", roll + by(f"fastener_{i + 1}")))
		run = more["conduit"]
		front, back = run["width"][0][0], run["width"][-1][0]
		middle = (front + back) / 2
		high = float(level(middle) + check.monotone(run["height"])(middle)) + by("height")
		pieces += [bar(front + by("front"), middle, 3.9, high, 0.3, "kit", run["roll"]), bar(middle, back, 3.9, high, 0.3, "kit", run["roll"])]
		hold = more["release"]["block"]
		pieces.append(bar(hold["front"] + by("block"), hold["back"] + by("block"), 4.3, hold["top"] + by("block_top"), 0.5, "collar"))
		for name, s in (("tongue", 6.5), ("amidships", 34.0), ("tail", 61.0)):
			pieces.append(bar(s - 1, s + 1, 4.0, float(crown(s)) + by(name + "_crown"), 0.05, "kit"))
			for which, side in (("right", 1), ("left", -1)):
				pieces.append(bar(s - 1, s + 1, 4.0, 4.5, 0.01, "kit", side * (float(edge(s)) + by(f"{name}_{which}"))))
		for i, s in enumerate(cover["seats"]["stations"]):
			for which, side in (("right", 1), ("left", -1)):
				pieces.append(bar(s - 1, s + 1, 5.0, math.hypot(float(crown(s)) + cover["seats"]["height"], cover["seats"]["width"]) + by(f"seat_{i}_{which}"), 0.01, "kit", side * 38))
		plug = cover["connector"]
		pieces.append(bar(plug["station"] - 0.7 + by("connector"), plug["station"] + 0.7 + by("connector"), 6.3, plug["top"] + by("connector_top"), 0.7, "brass"))
		return self.rows("paveway4", {"guidance", "enhanced", "hardback", "charging"}, pieces, at(seeker["tip"]) * INCH)

	def test_a_paveway_4s_parts_fail_apart(self):
		self.assertEqual(self.paveway4(), set())
		for name, amount, what in (("aft", 0.2, "the tip to the guidance group's aft end"), ("adapter", 0.1, "the adapter's aft edge from the case's nose face"), ("wide", 0.05, "the guidance group's body across"),
				("upper", 0.1, "the upper antenna cover's middle"), ("lower", 0.1, "the lower antenna cover's middle"), ("upper_across", 0.1, "the upper antenna cover across"), ("lower_across", 0.1, "the lower antenna cover across"),
				("upper_top", 0.1, "the upper antenna cover's top off the axis"), ("lower_top", -0.1, "the lower antenna cover's top off the axis"), *((f"fastener_{i}", 2.5, f"the panel's fastener {i} off its place") for i in (1, 2, 3, 4)),
				("front", 0.5, "the harness cover's front"), ("height", 0.15, "the harness cover's height off the group"), ("block", 0.1, "the release switch's block, its middle"), ("block_top", 0.1, "the release switch's block, its top off the axis"),
				*((f"{part}_{side}", 1.5, f"the hardback's {side} edge {where}") for part, where in (("tongue", "on its tongue"), ("amidships", "amidships"), ("tail", "at its tail")) for side in ("right", "left")),
				*((f"{part}_crown", 0.1, f"the hardback's crown {where}") for part, where in (("tongue", "on its tongue"), ("amidships", "amidships"), ("tail", "at its tail"))),
				*((f"seat_{i}_{side}", -0.1, f"the {side} sway brace's flat at {s} in, its outer edge") for i, s in enumerate(check.value(check.FACTS["layout"]["paveway4"]["hardback"])["seats"]["stations"]) for side in ("right", "left")),
				("connector", 0.1, "the hardback's connector, its middle"), ("connector_top", -0.1, "the hardback's connector, its top off the axis")):
			with self.subTest(moved=name):
				self.assertEqual(self.paveway4(**{name: amount}), {what})
		self.assertEqual(len(self.paveway4(port=3)), 3)   # each port off its place

	def strakes(self, bomb, roll=0.0, height=0.0, only=None):
		# a JDAM kit's strakes, the one `only` (its number, its side) turned or cut down
		at, layout = self.at(bomb), check.kind(check.FACTS["layout"], bomb)
		kit = check.value(layout["strakes"])
		lift = check.value(kit.get("lift", kit.get("panel", {}).get("lift", 0)))
		wide = max(r for _, r in layout["profile"]["value"]) if "value" in layout["profile"] else 5.48
		pieces = [prism(at(100), at(0), wide, sides=64) + ("paint",)]
		for i, strake in enumerate(kit["strakes"] if isinstance(kit["strakes"], list) else [kit["strakes"]]):
			stations, tall = [s for s, _ in strake["outline"]], max(r for _, r in strake["outline"])
			for side in (1, -1):
				moved = (i, side) == only
				pieces.append(turned(block(at(stations[-1]), at(stations[0]), wide - 0.2, wide + lift + tall + height * moved, -0.03, 0.03), side * (strake["roll"] + roll * moved)) + ("fin",))
		return self.rows(bomb, {"strakes"}, pieces, 1.0)

	def test_each_strake_fails_alone(self):
		for bomb, names in (("gbu38", [""]), ("gbu32", [" upper", " lower"]), ("gbu31", [" upper", " lower"])):
			self.assertEqual(self.strakes(bomb), set(), bomb)
			for i, name in enumerate(names):
				for side, which in ((1, "right"), (-1, "left")):
					with self.subTest(bomb=bomb, strake=name, side=which):
						self.assertEqual(self.strakes(bomb, roll=3.0, only=(i, side)), {f"the {which}{name} strake's roll from the top"})
						self.assertEqual(self.strakes(bomb, height=-0.25, only=(i, side)), {f"the {which}{name} strake's edge over the case"})


class CheckTest(unittest.TestCase):
	def setUp(self):
		self.dir = tempfile.TemporaryDirectory()
		self.root = Path(self.dir.name)

	def tearDown(self):
		self.dir.cleanup()

	def failures(self, **mutation):
		results = check.measure("blu111", *bomb(self.root, **mutation))
		return {r["fact"] for r in results if check.failed(r)}

	def failing(self, **mutation):
		results = check.measure("blu111", *bomb(self.root, **mutation))
		return {r["what"] for r in results if check.failed(r)}

	def test_a_true_build_passes(self):
		self.assertEqual(self.failures(), set())

	def test_the_sensors_rows_fail_apart(self):
		# a radome drawn short fails its tip alone (the points file's nose
		# moved with it); a collar or a skirt drawn wide, its own row
		tip = check.FACTS["layout"]["blu111"]["sensor"]["dome"]["value"][1]
		self.assertEqual(self.failing(head=tip - 0.2), {"the sensor's tip ahead of the case's nose face"})
		self.assertEqual(self.failing(collar=2.9), {"the sensor's collar across"})
		self.assertEqual(self.failing(skirt=2.5), {"the radome's skirt across"})

	MISSES = {"radius": (5.8, "diameter"), "aft": (-7.2, "lugs"), "height": (1.75, "lug"), "width": (1.85, "lug"), "switch": (3.7, "charging"),
		"collar": (2.9, "sensor"), "skirt": (2.5, "sensor"), "head": (4.8, "sensor"), "reach": (7.4, "span"), "nose": (34.5, "nose"), "tail": (-50.5, "tail"), "mount": (5.6, "mount"),
		"gravity": (0.2, "gravity"), "marks": (0.2, "lugs")}

	def test_each_miss_fails_its_own_fact(self):
		for name, (amount, fact) in self.MISSES.items():
			with self.subTest(miss=name):
				self.assertEqual(self.failures(**{name: amount}), {fact})

	def test_a_closure_stands_where_the_switch_would(self):
		# an Air Force bomb's charging well holds a closure: read as the
		# switch is, and failed as it is when drawn off the receptacle
		self.assertEqual(self.failures(closure=True), set())
		self.assertEqual(self.failures(closure=True, switch=3.7), {"charging"})

	def test_the_mount_is_read_between_the_lugs(self):
		# a case widest ahead of its lugs (the BLU-110's) still has its mount
		# on its top midway between them, not at its widest
		self.assertEqual(self.failures(radius=5.4, bulge=0.1), set())

	def test_an_open_fin_reads_its_bore(self):
		# the fin's open aft end has its bore's wall measured: drawn closed,
		# or the bore drawn wide, it fails
		wall = check.value(check.FACTS["layout"]["blu111"]["fin"]["bore"])["radius"]
		self.assertEqual(self.failures(bore=wall), set())
		self.assertEqual(self.failures(bore=0), {"bore"})
		self.assertEqual(self.failures(bore=wall + 0.2), {"bore"})

	def test_the_lugs_off_the_origin_fail_the_centre_of_gravity(self):
		# both lugs moved together keep their spacing: the origin is no longer midway
		self.assertIn("gravity", self.failures(forward=7.2, aft=-6.8))

	def test_no_fin_fails_the_span(self):
		# a bomb built without its blades measures no span: a failure, not a pass
		self.assertIn("span", self.failures(fin=False))

	def test_no_face_lies_on_another(self):
		def lying(*pieces):
			write(self.root / "l.glb", {"body": [p + ("fin",) for p in pieces]})
			return check.layers(self.root / "l.glb")[0]
		self.assertFalse(check.failed(lying(prism(0, 10, 3), prism(5, 10.03, 2))))   # its end 0.03 in proud of the other's
		found = lying(prism(0, 10, 3), prism(5, 10, 2))   # both ends in one plane
		self.assertTrue(check.failed(found))
		self.assertAlmostEqual(found["measured"], 12.246 * 6.4516, 1)   # the smaller end's 12.2 sq in
		crossed = lying(block(0, 5, 1, 1.5, -4, 1.5), block(0, 5, -4, 1.5, 1, 1.5))   # two bars across each other's ends
		self.assertAlmostEqual(crossed["measured"], (2 * 0.25 + 2 * 2.5) * 6.4516, 1)
		self.assertTrue(check.failed(lying(block(0, 5, 1, 1.5, 1.35, 4), block(0, 5, 1.35, 4, 1, 1.5))))   # by a corner alone, 0.15 in square
		# a sheet that leans away from a flat one: they lie on each other only where they cross
		sheet = lambda rise: (np.array([[0, 0, -rise], [10, 0, rise], [10, 5, rise], [0, 5, -rise]]) * check.INCH, np.array([[0, 1, 2], [0, 2, 3]]))
		self.assertAlmostEqual(lying(sheet(0), sheet(0.1))["measured"], 5 * 2 * 0.0002 / check.INCH / 0.02 * 6.4516, 1)
		self.assertAlmostEqual(lying(sheet(0), sheet(0))["measured"], 50 * 6.4516, 0)
		self.assertFalse(check.failed(lying(prism(0, 10, 3), prism(10, 20, 3))))   # end to end, face to face
		self.assertFalse(check.failed(lying(block(0, 5, 0, 1, 0, 1), block(5, 10, 0, 1, 0, 1))))   # side by side in one plane

	def test_a_face_laid_edge_on_is_found(self):
		def laid(squash):   # a plate of 40 squares, one of them squashed on the atlas
			places, corners = [], []
			for i in range(40):
				across = squash if i == 7 else 1.0
				for three in (((0, 0), (1, 0), (1, 1)), ((0, 0), (1, 1), (0, 1))):
					places.append([[i + a, b, 0.0] for a, b in three])
					corners.append([[(i + a) / 100, b * across / 100] for a, b in three])
			return np.array(places), np.array(corners), np.zeros(80, int), 100
		self.assertEqual(check.smeared(*laid(1.0)), 0)
		self.assertEqual(check.smeared(*laid(0.5)), 0)
		self.assertAlmostEqual(check.smeared(*laid(0.3)), 1)
		self.assertAlmostEqual(check.smeared(*laid(0.0)), 1)

	def test_lettering_laid_out_coarse_is_found(self):
		# a flat plate at the right, lettered on its under side, and a tube of
		# radius 5 lettered at the left: each a square laid out at its own texel
		def read(plate=0.03, tube=0.03, over=None, wide=4.0, label=None, row=0, sheet=None, mark={"text": ["A"]}):
			def square(spots, texel, shape=((0, 0), (wide, 0), (wide, 4), (0, 4))):
				grid = np.array(shape) / texel / 100
				return np.array([[spots[i] for i in three] for three in ((0, 1, 2), (0, 2, 3))]) * check.INCH, np.array([[grid[i] for i in three] for three in ((0, 1, 2), (0, 2, 3))])
			flat = lambda out, texel, wide=wide: square([(-s, -out, r) for s, r in ((0, 0), (0, 4), (wide, 4), (wide, 0))], texel, ((0, 0), (0, 4), (wide, 4), (wide, 0)))
			turns = [math.radians(270 + 57.3 * a / 5) for a in (-2, 2)]
			round_ = square([(-s, 5 * math.cos(turns[k]), 5 * math.sin(turns[k])) for s, k in ((0, 0), (wide, 0), (wide, 1), (0, 1))], tube)
			far = [math.radians(270 + 57.3 * a / 5) for a in (-15, 15)]   # its far side, laid coarse, whose turn wraps round there
			back = square([(-s, 5.01 * math.cos(far[k]), 5.01 * math.sin(far[k])) for s, k in ((0, 1), (wide, 1), (wide, 0), (0, 0))], 0.09)
			parts = {"wing": [flat(0.1, plate)] + ([flat(0.2, over)] if over else []) + ([flat(0.2, 0.03, label)] if label else []), "fin": [round_, back]}
			model = SimpleNamespace(nodes=[{"name": n, "mesh": i} for i, n in enumerate(parts)], worlds=lambda: {i: np.eye(4) for i in range(len(parts))},
				meshes=[[(p, "label" if label and i else "fin") for i, (p, _) in enumerate(some)] for some in parts.values()], uvs=[[u for _, u in some] for some in parts.values()])
			mark = {"station": [1, 3], "sides": [1], "colour": [255, 255, 255], "opacity": 1, **mark}
			facts = {"layout": {"x": {"lug": {"value": 0}, "atlas": 100, "fin": {"value": {"tube": [[0, 5], [4, 5]]}},
				"plates": {"value": [{**mark, "rolls": [90], "reach": [1, 3]}]}, "tail": {"value": {"stencils": [{**mark, "sides": ["left"], "arc": [-1, 1]}] if sheet is None else []}}}}, "x": {"gravity": {"value": 0}}}
			with mock.patch.object(check, "FACTS", facts), mock.patch.object(check.verify, "Model", lambda path: model), mock.patch.object(check, "painted", lambda path: np.zeros((100, 100, 3)) if sheet is None else sheet):
				return check.lettering("x", "x.glb")[row]
		self.assertFalse(check.failed(read()))
		self.assertAlmostEqual(read(plate=0.05)["measured"], 0.05, 3)
		self.assertTrue(check.failed(read(plate=0.05)))
		self.assertTrue(check.failed(read(tube=0.05)))
		self.assertFalse(check.failed(read(plate=0.05, over=0.03)))   # the face on top wears the words
		self.assertTrue(check.failed(read(over=0.05)))
		self.assertTrue(check.failed(read(wide=2.0)))   # half the words off the plate
		self.assertFalse(check.failed(read(label=4.0, row=1)))
		self.assertTrue(check.failed(read(label=2.5, row=1)))   # past the label's edge, over the plate
		# its paint: 20 texels an inch, station across and reach down
		mark = {"text": ["A"], "height": 1.0, "weight": 0.1}
		drawn = check.painting.draw({"station": [1, 3], "arc": [1, 3], **mark})
		at = (np.arange(40) + 0.5) / 40
		laid = check.painting.sample(drawn, *np.meshgrid(at, at))[::-1, ::-1]   # read from its aft end forward, its top the plate's tip
		sheet = np.zeros((100, 100, 3))
		sheet[20:60, 20:60] = laid[..., None]
		painted = lambda sheet, **mark: read(0.05, row=2, sheet=sheet, **mark)
		self.assertGreater(painted(sheet, mark=mark)["measured"], 0.9)
		self.assertTrue(check.failed(painted(sheet * 0, mark=mark)))   # no words there
		self.assertTrue(check.failed(painted(np.roll(sheet, 25, 1), mark=mark)))   # laid by the wrong places
		self.assertGreater(painted(np.ones((100, 100, 3)), mark={"filled": True})["measured"], 0.9)
		self.assertTrue(check.failed(painted(sheet * 0 + 0.3, mark={"filled": True})))

	def test_a_strip_with_no_texel_of_its_own_is_found(self):
		quad = lambda x, y, w, h: [[[x, y], [x + w, y], [x + w, y + h]], [[x, y], [x + w, y + h], [x, y + h]]]
		laid = lambda *quads: (np.array([t for q in quads for t in quad(*q)], float) / 100, np.repeat([1.0 + i for i in range(len(quads))], 2), 100)
		self.assertEqual(check.strips(*laid((0, 0, 20, 10), (30, 0, 2.5, 40))), 0)
		self.assertEqual(check.strips(*laid((0, 0, 20, 10), (30, 0, 1.9, 40))), 4)
		self.assertEqual(check.strips(*laid((0, 0, 20, 1.5), (0, 1.5, 20, 1.5))), 0)   # two that share an edge are one island
		corners, area, size = laid((0, 0, 60, 1.5))
		turned = corners @ np.array([[math.cos(0.7), math.sin(0.7)], [-math.sin(0.7), math.cos(0.7)]])
		self.assertEqual(check.strips(turned, area, size), 2)   # one lying aslant

	def test_the_paint_keeps_its_shade_and_shine_in_one_map(self):
		failing = lambda **how: {r["what"] for r in check.paint("blu111", dressed(self.root / "p.glb", **how)) if check.failed(r)}
		self.assertEqual(failing(), set())
		self.assertEqual(failing(carried=True), {"the colour in deep shade over the open colour"})
		self.assertEqual(failing(rough=0.1), {"a finish's roughness off the facts', the worst"})
		self.assertEqual(failing(metal=0.1), {"a finish's metalness off the facts', the worst"})
		# a finish is judged by its area: an edge of many hair-thin faces, whose texels its neighbours share, is not it
		self.assertEqual(failing(thin=0.3), set())
		self.assertIn("the area wearing paint another place wears too, cm2", failing(over=True))
		# a material that reads no shade, or reads it from a map of its own
		for how in ({"shade": False}, {"apart": True}):
			self.assertIn("materials without one map of shade and shine", failing(**how))

	def test_a_model_without_paint_fails_every_row_of_it(self):
		rows = check.paint("blu111", bomb(self.root)[0])
		self.assertEqual([r["what"] for r in rows if not check.failed(r)], [])

	def test_every_fact_is_measured_or_exempt(self):
		results = check.measure("blu111", *bomb(self.root))
		self.assertEqual(check.unaccounted("blu111", results), [])
		# a new fact neither measures nor exempts fails
		check.FACTS["blu111"]["fineness"] = {"value": 7.8}
		try:
			self.assertEqual(check.unaccounted("blu111", results), ["fineness"])
		finally:
			del check.FACTS["blu111"]["fineness"]

	def test_a_kind_takes_its_base(self):
		# a kind built on another takes the base's entries, its own replacing
		# each whole, and never carries the base's name as an entry
		table = {"blu111": {"diameter": {"value": 10.75}, "fin": {"span": 15.1, "blades": 4}},
			"bsu86": {"base": "blu111", "fin": {"span": 15.4}}, "tail": {"base": "bsu86", "drag": 1.1}}
		self.assertIs(check.kind(table, "blu111"), table["blu111"])
		self.assertEqual(check.kind(table, "bsu86"), {"diameter": {"value": 10.75}, "fin": {"span": 15.4}})
		self.assertEqual(check.kind(table, "tail"), {"diameter": {"value": 10.75}, "fin": {"span": 15.4}, "drag": 1.1})

	def test_a_kinds_body_puts_its_kit_on_another_case(self):
		# an Air Force kit stands on the bare case, its base's own case left
		# out whole, however many kits lie between; a key set to null is left
		# out too, and neither word is ever an entry
		table = {"blu111": {"coat": 1, "nose": "sensor"}, "mk82": {"base": "blu111", "coat": None, "band": 2},
			"gbu38": {"base": "blu111", "tail": 3, "nose": None}, "gbu54": {"base": "gbu38", "seeker": 4},
			"plain": {"base": "gbu38", "body": {"blu111": "mk82"}, "plug": 5}, "far": {"base": "gbu54", "body": {"blu111": "mk82"}}}
		self.assertEqual(check.kind(table, "plain"), {"band": 2, "tail": 3, "plug": 5})
		self.assertEqual(check.kind(table, "far"), {"band": 2, "tail": 3, "seeker": 4})
		self.assertEqual(check.kind(table, "gbu54"), {"coat": 1, "tail": 3, "seeker": 4})

	def rows(self, name, pieces, word):
		# {row: failed} of a bomb drawn as its case, its lugs and these pieces, for the rows whose names hold a word
		body = [prism(-24.7, 33.78, 5.4) + ("paint",)] + [block(at - 0.6, at + 0.6, 5.2, 7.0, -0.87, 0.87) + ("metal",) for at in (7.0, -7.0)]
		write(self.root / "p.glb", {"body": body + pieces})
		points = bomb(self.root)[1]   # the prism bomb's own
		return {r["what"]: check.failed(r) for r in check.measure(name, self.root / "p.glb", points) if word in r["what"]}

	def test_a_big_lugs_shoulder_is_read_where_it_flares(self):
		facts = check.FACTS["blu117"]
		height, down = check.value(facts["lug"]["height"]), check.value(facts["lug"]["shoulder"])
		def drawn(top=height, down=down, flare=0.625):
			# a round case and its two lugs, each a bail on a foot that flares from `down` under its top
			top, turn = 9.0 + top, 9.0 + top - down
			pieces = [prism(-40, 40, 9.0) + ("paint",)]
			for at in (15.0, -15.0):
				pieces.append(block(at - 0.37, at + 0.37, turn, top, -1.24, 1.24) + ("metal",))
				v, f = block(at - 0.37, at + 0.37, 8.8, turn, -1.24, 1.24)
				v[:, 0] = at * INCH + (v[:, 0] - at * INCH) * np.where(v[:, 1] < turn * INCH - 1e-9, 1 + flare * (turn - 8.8) / 0.37, 1.0)
				pieces.append((v, f, "metal"))
			write(self.root / "s.glb", {"body": pieces})
			return {r["what"]: check.failed(r) for r in check.measure("blu117", self.root / "s.glb", bomb(self.root)[1]) if "lug's" in r["what"] and "aft of" not in r["what"]}
		self.assertEqual({k for k, bad in drawn().items() if bad}, set())
		self.assertIn("the forward lug's shoulder under its top", drawn())
		self.assertEqual({k for k, bad in drawn(down=down + 0.08).items() if bad}, {"the forward lug's shoulder under its top"})
		self.assertEqual({k for k, bad in drawn(top=height + 0.275, down=down + 0.06).items() if bad}, {"the forward lug's top over the case beside it", "the forward lug's shoulder under its top"})
		self.assertEqual({k for k, bad in drawn(flare=0.75).items() if bad}, {"the forward lug's flare from level"})
		self.assertEqual({k for k, bad in drawn(flare=0.0).items() if bad}, {"the forward lug's shoulder under its top", "the forward lug's flare from level"})   # straight sides turn nowhere

	def test_the_nose_plug_is_read_by_its_base_its_tip_and_its_flats(self):
		layout = check.kind(check.FACTS["layout"], "gbu38_plain")
		spec, lug = check.value(layout["plug"]), check.value(layout["lug"])
		base, tip, off, roll = spec["profile"][0][1], 7.0 + lug - spec["profile"][-1][0], spec["flats"]["off"], math.radians(spec["flats"]["roll"])

		def plug(base=base, tip=tip, off=off):
			v, f = block(tip - 1.0, tip, -off, off, -0.2, 0.2)
			c, s = math.cos(roll), math.sin(roll)
			return [prism(33.7, tip - 0.9, base, sides=64) + ("plug",), (v @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]]), f, "plug")]
		names = ["the nose plug's base across", "the nose plug's tip ahead of the forward lug", "the nose plug's flats apart"]
		self.assertEqual(self.rows("gbu38_plain", plug(), "plug's"), dict.fromkeys(names, False))
		for wrong, name in (({"base": base + 0.1}, names[0]), ({"tip": tip + 0.2}, names[1]), ({"off": off - 0.1}, names[2])):
			with self.subTest(wrong=wrong):
				self.assertEqual([k for k, bad in self.rows("gbu38_plain", plug(**wrong), "plug's").items() if bad], [name])
		self.assertEqual(self.rows("gbu38_plain", [], "plug's"), dict.fromkeys(names, True))

	def test_each_port_is_read_where_it_lies(self):
		layout = check.kind(check.FACTS["layout"], "gbu12_plain")
		facts = check.kind(check.FACTS, "gbu12_plain")
		ports, wide = check.value(layout["seeker"])["ports"], check.value(facts["guidance"]["diameter"]) / 2
		gravity, turn = check.value(layout["lug"]) + check.value(facts["gravity"]), math.radians(ports["roll"])

		def discs(aft=0.0, radius=ports["radius"], left=0):
			out = []
			for s in ports["stations"][left:]:
				ring = [2 * math.pi * k / 16 for k in range(16)]
				side = np.array([0, -math.sin(turn), math.cos(turn)])
				v = np.array([[(gravity - s - aft + radius * math.cos(a)), wide * math.cos(turn), wide * math.sin(turn)] + radius * math.sin(a) * side * [0, 1, 1] for a in ring]) * INCH
				out.append((v, np.array([(0, k, k + 1) for k in range(1, 15)]), "collar"))
			return out
		good = self.rows("gbu12_plain", discs(), "the port")
		self.assertEqual((len(good), set(good.values())), (6, {False}))
		self.assertEqual({k.split()[-1] for k, bad in self.rows("gbu12_plain", discs(aft=0.15), "the port").items() if bad}, {"place"})
		self.assertEqual({k.split()[-1] for k, bad in self.rows("gbu12_plain", discs(radius=0.25), "the port").items() if bad}, {"across"})
		self.assertEqual(sum(self.rows("gbu12_plain", discs(left=1), "the port").values()), 2)

	def test_every_guess_is_in_the_ledger(self):
		# Where no source shows a value it is guessed and recorded: any
		# facts.json text saying so (verify's GUESS words) is in check.GUESSES
		# with what was guessed and why, and every entry there names a text
		# that still says it, with as many guesses as it holds
		counts = guess_counts(check.FACTS)
		unlisted = [f"{p}: says it is guessed (verify's GUESS words) but check.GUESSES has no entry for it" for p in sorted(set(counts) - set(check.GUESSES))]
		stale = [f"{p}: in check.GUESSES but no longer says it is guessed" for p in sorted(set(check.GUESSES) - set(counts))]
		grown = [f"{p}: holds {counts[p]} guesses where its entry covers {check.GUESSES[p][0]}: say what the new one is" for p in sorted(set(counts) & set(check.GUESSES)) if counts[p] != check.GUESSES[p][0]]
		self.assertFalse(unlisted + stale + grown, "\n" + "\n".join(unlisted + stale + grown))


if __name__ == "__main__":
	unittest.main()
