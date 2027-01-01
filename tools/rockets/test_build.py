# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Builds the rockets and their pods with Blender and tests what check.py does
# not: solids turned outward, the arms over or beside the tubes, the paint
# where the model's own UVs show it, what the materials hold, the same bytes
# from the same inputs, and what the bakes' cache hangs on (on rockets at a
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
import layout as plan  # noqa: E402
import model as verify  # noqa: E402
import paint  # noqa: E402

INCH = 0.0254
FACTS = json.loads((HERE / "facts.json").read_text())
LAYOUT = {kind: plan.of(FACTS, kind) for kind in FACTS["layout"]}
PODS = [kind for kind in LAYOUT if "tubes" in LAYOUT[kind]]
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
	# each as it ships, painted, and again to compare; and with every part a
	# closed solid (a draft that keeps the faces no view can see)
	BUILT["folder"] = tempfile.TemporaryDirectory()
	ways = lambda kind: {"whole": ("--draft", "--whole"), "painted": ("--bakes", str(bakes(kind))), "again": ()}
	with ThreadPoolExecutor(2) as pool:   # one pod at a time, beside a rocket: a pod's bakes take over 2 GB
		for built in pool.map(lambda kinds: {(kind, how): build(f"{kind}-{how}", kind, *options) for kind in kinds for how, options in ways(kind).items()}, (PODS, [kind for kind in LAYOUT if kind not in PODS])):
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

	def test_the_checker_passes_each(self):
		for kind in LAYOUT:
			for how in ("whole", "painted"):
				rows = check.measure(kind, *BUILT[kind, how][:2])
				self.assertEqual([r for r in rows if check.failed(r)], [], f"{kind} {how}")
				self.assertEqual(check.unaccounted(kind, rows), [])
				self.assertEqual(sum(r["fact"].endswith(".atlas") for r in rows), 2 if how == "painted" else 0)

	def test_a_rocket_is_solid_and_turned_outward(self):
		# stations inside its body, a point off the axis outside it, how far off
		# the axis an open fin's tip reaches at the least, and how many it has
		for kind, stations, clear, reach, fins in (("hydra70", (1.0, 5.0, 14.0, 40.0, 50.2), 1.5, 3.0, 3), ("apkws", (1.0, 5.0, 13.9, 31.0, 32.5, 58.5, 68.7), 1.5, 3.0, 3), ("zuni", (1.0, 4.0, 15.0, 24.0, 60.0, 86.5), 2.7, 5.0, 4)):
			parts, points = self.model(kind, open=1.0)
			tail, deep = self.centre - points["tail"][0] / INCH, LAYOUT[kind]["exit"]["depth"]
			for station in stations:
				self.assertEqual(winding(parts["body"], self.at(station, 0.3, 0.2)), 1, f"{kind} {station}")
				self.assertEqual(winding(parts["body"], self.at(station, clear, 0.2)), 0, f"{kind} {station}")
			# its nozzle is open behind, down to its throat
			for station, solid in ((tail - 0.6, 0), (tail - deep + 0.2, 0), (tail - deep - 0.8, 1)):
				self.assertEqual(winding(parts["body"], self.at(station, 0.1, 0)), solid, f"{kind} {station}")
			self.assertEqual([name for name in parts if name.startswith("fin")], [f"fin_{k + 1}" for k in range(fins)])
			for name in (f"fin_{k + 1}" for k in range(fins)):
				fin = parts[name]
				middle = fin.reshape(-1, 3)
				middle = middle[np.argmax(np.hypot(middle[:, 1], middle[:, 2]))]   # the open fin's tip
				self.assertGreater(np.hypot(*middle[1:]), reach * INCH, f"{kind} {name}")
				self.assertEqual(max(winding(fin, middle * [1, k, k] + [dx, 0, 0]) for k in (0.995, 0.99, 0.985) for dx in (-0.005, 0.005)), 1, f"{kind} {name}")

	def test_the_apkwss_wings_fold_inside_it_and_open_out_and_back(self):
		folded, points = self.model("apkws")
		opened, _ = self.model("apkws", open=1.0)
		spec, count = LAYOUT["apkws"]["wings"], check.value(FACTS["apkws"]["wings"]["count"])
		names = [f"wing_{k + 1}" for k in range(count)]
		self.assertEqual([n for n in folded if n.startswith("wing")], names)
		shoulder = sum(plan.joints(FACTS, "apkws")[:1])
		span = check.value(FACTS["apkws"]["wings"]["span"]) / 2
		for k, name in enumerate(names):
			at_rest, out = folded[name].reshape(-1, 3), opened[name].reshape(-1, 3)
			self.assertLess(np.hypot(at_rest[:, 1], at_rest[:, 2]).max() / INCH, points["diameter"] / 2 / INCH - 0.05, name)
			stations = self.centre - at_rest[:, 0] / INCH - shoulder
			np.testing.assert_allclose([stations.min(), stations.max()], spec["station"], atol=0.05)
			tip = out[np.argmax(np.hypot(out[:, 1], out[:, 2]))]
			self.assertAlmostEqual(np.hypot(*tip[1:]) / INCH, span, delta=0.05)
			# on its own bearing, behind its pin, which stays inside the body
			bearing = math.degrees(math.atan2(tip[2], tip[1])) % 360
			self.assertAlmostEqual(bearing, (spec["roll"] + 90 * k) % 360, delta=2.5, msg=name)
			self.assertGreater(self.centre - tip[0] / INCH - shoulder, spec["station"][0] + 6, name)
			fore = out[np.argmax(out[:, 0])]
			self.assertLess(np.hypot(*fore[1:]) / INCH, 1.4, name)
			middle = (tip * [1, 0.9, 0.9]) + [0.35 * INCH, 0, 0]
			self.assertEqual(max(winding(opened[name], middle + [dx * INCH, 0, 0]) for dx in (-0.4, 0, 0.4, 0.8)), 1, name)
			for other in names[:k]:
				self.assertEqual(sum(winding(folded[other], p) != 0 for p in np.unique(at_rest.round(6), axis=0)), 0, f"{name} in {other}")

	def test_the_zunis_folded_fins_lie_between_its_rings_and_clear_of_each_other(self):
		parts, points = self.model("zuni")
		tail, lay = self.centre - points["tail"][0] / INCH, LAYOUT["zuni"]
		for station in (tail - 0.12, tail - lay["tail"]["joint"] + 0.12):   # the rings before and behind them
			self.assertEqual(winding(parts["body"], self.at(station, 2.4, 0.0)), 1, station)
		self.assertEqual(winding(parts["body"], self.at(tail - 3.5, 2.0, 0.0)), 0)
		fins = [parts[f"fin_{k}"] for k in range(1, 5)]
		for k, fin in enumerate(fins):
			corners = np.unique(fin.reshape(-1, 3).round(6), axis=0)
			self.assertLessEqual(np.hypot(corners[:, 1], corners[:, 2]).max(), points["diameter"] / 2 + 1e-5)
			for other in [f for j, f in enumerate(fins) if j != k] + [parts["body"]]:
				# its own hinge pin runs into the rings, and nothing else of it into anything
				self.assertLess(np.mean([winding(other, p) != 0 for p in corners[:: max(1, len(corners) // 120)]]), 0.02 if other is not parts["body"] else 0.25, f"fin_{k + 1}")

	def test_a_nozzles_mouth_is_lobed(self):
		for kind in ("hydra70", "apkws", "zuni"):
			parts, points = self.model(kind)
			mouth, exit = LAYOUT[kind]["mouth"], LAYOUT[kind]["exit"]
			tail = self.centre - points["tail"][0] / INCH
			between = (mouth["land"] + mouth["crest"]) / 2
			past = mouth["land"] - (mouth["land"] - exit["throat"]) * (exit["run"] + 0.1) / exit["depth"] + 0.08   # just outside the bore ahead of its flutes
			for k in range(mouth["lobes"]):
				land = math.radians(mouth["roll"] + 360 * k / mouth["lobes"])
				for bearing, solid in ((land, 1), (land + math.pi / mouth["lobes"], 0)):
					line = np.array([math.cos(bearing), math.sin(bearing)])   # up, right
					up, across = line * between
					self.assertEqual(winding(parts["body"], self.at(tail - 0.02, across, up)), solid, f"{kind} lobe {k}")
					up, across = line * past
					self.assertEqual(winding(parts["body"], self.at(tail - exit["run"] - 0.1, across, up)), 1, f"{kind} past flute {k}")

	def test_the_hydras_foil_is_pressed_into_its_lobes(self):
		# the foil's two faces: lying on the nozzle's end over a land, pressed off
		# it in a lobe, and level at their floor further in
		parts, points = self.model("hydra70", hung=1.0)
		mouth, exit = LAYOUT["hydra70"]["mouth"], LAYOUT["hydra70"]["exit"]
		tail = self.centre - points["tail"][0] / INCH
		aft, face, floor, deep = (self.at(tail + d, 0, 0)[0] for d in (0.05, -0.03, 0.03 - exit["dent"], -0.03 - exit["dent"]))
		for k in range(mouth["lobes"]):
			land = math.radians(mouth["roll"] + 360 * k / mouth["lobes"])
			for bearing, solid in ((land, 1), (land + math.pi / mouth["lobes"], 0)):
				line = np.array([math.cos(bearing), math.sin(bearing)])
				self.assertEqual(check.crossings(parts["seal"], line * (mouth["land"] + mouth["crest"]) / 2 * INCH, aft, face), 2 * solid, f"foil over {k}")
				self.assertEqual([check.crossings(parts["seal"], line * mouth["land"] * 0.7 * INCH, a, b) for a, b in ((aft, face), (floor, deep))], [0, 2], f"foil in {k}")

	def test_the_zunis_plug_fills_its_mouth_and_stands_clear_of_it(self):
		parts, points = self.model("zuni", hung=1.0)
		mouth, plug = LAYOUT["zuni"]["mouth"], LAYOUT["zuni"]["plug"]
		tail = self.centre - points["tail"][0] / INCH
		middle = tail - plug["depth"] - plug["thick"] / 2
		lean = math.tan(math.radians(LAYOUT["zuni"]["exit"]["cant"])) * (tail - middle) / mouth["land"]
		for k in range(mouth["lobes"]):
			land = math.radians(mouth["roll"] + 360 * k / mouth["lobes"]) + lean
			for bearing, reach in ((land, mouth["land"] - 0.08), (land + math.pi / mouth["lobes"], mouth["crest"] - 0.1)):
				up, across = reach * math.cos(bearing), reach * math.sin(bearing)
				self.assertEqual([winding(parts["seal"], self.at(station, across * share, up * share)) for station, share in ((middle, 1), (middle, 0.3), (tail - plug["depth"] / 2, 1), (tail - plug["depth"] - plug["thick"] - 0.05, 0.3))], [1, 1, 0, 0], f"plug at {k}")
		corners = np.unique(parts["seal"].reshape(-1, 3).round(6), axis=0)
		self.assertEqual(sum(winding(parts["body"], p) for p in corners), 0)

	def test_a_pod_is_solid_round_its_open_tubes(self):
		# stations down a tube, from its mouth to its end; then, half way down,
		# points (right, up) in the solid between its tubes and in its skin, and
		# one outside it
		pitch = LAYOUT["lau61"]["tubes"]["pitch"]
		for kind, stations, within, outside in (("lau61", (0.2, 5.0, 30.0, 56.5), ((pitch / 2, pitch / 2 / math.sqrt(3)), (0.0, 7.9)), (0.0, 8.2)), *((launcher, (0.2, 5.0, 35.0, 67.5), ((pitch / 2, pitch / 2 / math.sqrt(3)), (0.0, 4.95)), (0.0, 5.2)) for launcher in ("lau131", "lau68")), ("lau10", (0.9, 5.0, 45.0, 93.7), ((0.0, 0.0), (0.0, 6.85)), (0.0, 7.2))):
			parts, points = self.model(kind)
			body = parts["body"]
			tubes = np.array([t["place"][1:] for t in points["tubes"]])   # up, right
			for up, across in tubes / INCH:
				for station in stations:
					self.assertEqual(winding(body, self.at(station, across, up)), 0, f"{kind} {station}")
			for across, up in within:
				self.assertEqual(winding(body, self.at(30.0, across, up)), 1, f"{kind} {across} {up}")
			self.assertEqual(winding(body, self.at(30.0, *outside)), 0, kind)
		# the LAU-10's bulkheads stand back from the ends of its rings
		front, aft = LAYOUT["lau10"]["faces"]["front"], LAYOUT["lau10"]["faces"]["aft"]
		self.assertEqual([winding(body, self.at(station, 0.0, -4.5)) for station in (front - 0.1, front + 0.1, aft - 0.1, aft + 0.1)], [0, 1, 1, 0])

	def test_the_seven_tube_launchers_slots_run_on_behind_a_strip_of_their_rings(self):
		# just under each ring's face, round every slot: its mouth open from the
		# ring's edge, the rest behind the strip alone, a floor under it all
		for kind in ("lau131", "lau68"):
			parts, points = self.model(kind)
			body, lay, length = parts["body"], LAYOUT[kind], check.value(FACTS[kind]["length"])
			solid = lambda station, roll, off: winding(body, self.at(station, off * math.sin(math.radians(roll)), off * math.cos(math.radians(roll))))
			radius, seen = lay["ring"]["radius"], 0
			for face, end, way in (("front", 0.0, 1), ("aft", length, -1)):
				slot = {**lay["slots"], **lay["slots"][face]}
				start, half, (low, high), depth = slot["roll"] - slot["span"] / 2, slot["span"] / 2, slot["open"], slot["depth"]
				for k in range(slot["count"]):
					turn = start + 360 * k / slot["count"]
					mouth, shut, past = turn + (low + high) / 2, turn + (high + slot["span"] if low == 0 else low) / 2, turn - 4
					for roll, edge, behind in ((mouth, 0, 0), (shut, 1, 0), (past, 1, 1)):
						got = [solid(end + way * s, roll, radius - off) for s, off in ((slot["strip"] / 2, depth / 2), ((slot["strip"] + slot["length"]) / 2, depth / 2), (slot["length"] + 0.1, depth / 2), (slot["strip"] / 2, depth + 0.05), ((slot["strip"] + slot["length"]) / 2, depth + 0.05))]
						self.assertEqual(got, [edge, behind, 1, 1, 1], f"{kind} {face} slot {k + 1} at roll {roll:.1f}")
						seen += 1
			self.assertEqual(seen, 24)

	def test_the_lau68s_panel_stands_on_its_right_alone(self):
		parts, points = self.model("lau68")
		self.assertNotIn("loads", points)   # the APKWS alone, by its own tubes
		(s0, s1), (r0, r1) = LAYOUT["lau68"]["panel"]["station"], LAYOUT["lau68"]["panel"]["roll"]
		proud = check.value(FACTS["lau68"]["diameter"]) / 2 + LAYOUT["lau68"]["panel"]["rise"] / 2
		at = lambda station, roll: winding(parts["body"], self.at(station, proud * math.sin(math.radians(roll)), proud * math.cos(math.radians(roll))))
		middle, turn = (s0 + s1) / 2 + 0.4, (r0 + r1) / 2 + 3   # clear of the rivets
		self.assertEqual([at(middle, turn), at(s0 + 0.2, turn), at(s1 - 0.2, turn), at(middle, r0 + 2), at(middle, r1 - 2)], [1] * 5)
		self.assertEqual([at(middle, 360 - turn), at(s0 - 0.2, turn), at(s1 + 0.2, turn), at(middle, r0 - 3), at(middle, r1 + 3)], [0] * 5)

	def test_every_lau10_tube_has_its_arm_beside_it(self):
		# from its pin to the tube's edge, one to each tube, and none past the pin
		parts, points = self.model("lau10")
		lay = LAYOUT["lau10"]
		reach, bore = lay["latches"]["arm"][0], lay["tubes"]["bore"]
		ahead, face = self.at(-1, 0, 0)[0], self.at(lay["faces"]["front"] - 0.03, 0, 0)[0]
		tubes = {t["number"]: np.array(t["place"][1:]) / INCH for t in points["tubes"]}
		held = []
		for across, up, bearing in lay["latches"]["pins"]:
			pin, way = np.array([up, across]), np.array([math.sin(math.radians(bearing)), math.cos(math.radians(bearing))])
			self.assertEqual([check.crossings(parts["body"], (pin + way * d) * INCH, face, ahead) > 0 for d in (reach - 0.05, 0.0, -0.5)], [True, True, False], f"arm at {across}, {up}")
			number = min(tubes, key=lambda n: np.hypot(*(pin + way * reach - tubes[n])))
			self.assertLess(abs(np.hypot(*(pin + way * reach - tubes[number])) - bore), 0.2)
			held.append(number)
		self.assertEqual(sorted(held), [1, 2, 3, 4])

	def test_every_tube_has_its_contact_arm_over_it(self):
		for kind, count in (("lau61", 19), ("lau131", 7), ("lau68", 7)):
			parts, points = self.model(kind)
			lay = LAYOUT[kind]
			numbers = [n for row in lay["tubes"]["numbers"] for n in row]
			bearings = [b for row in lay["arms"]["pivots"] for b in reversed(row)]   # rows from the pod's left, the numbers' from its right
			places = {t["number"]: np.array(t["place"][1:]) for t in points["tubes"]}
			self.assertEqual(len(bearings), count)
			behind, face = (self.at(lay["faces"]["aft"] + s, 0, 0)[0] for s in (2.36, 0.06))
			for number, bearing in zip(numbers, bearings):
				# across the round's middle, from its pivot and no further
				seen = [check.crossings(parts["body"], places[number] + np.array([math.sin(a), math.cos(a)]) * 0.7 * INCH, behind, face) for a in np.radians([bearing, bearing + 90, bearing + 180, bearing + 270])]
				self.assertEqual([n > 0 for n in seen], [True, False, False, False], f"{kind} tube {number}")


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

	def test_the_hydras_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["hydra70"]
		finishes = lay["finishes"]
		for roll in (45, 180, 315):   # clear of the lettering
			for station, want, name in ((2.0, finishes["fuze"], "the fuze"), (4.0, lay["yellowed"], "the yellow band"), (7.5, finishes["paint"], "the warhead"), (15.6, finishes["white"], "the motor's neck"),
				(16.8, lay["brown"], "the brown band"), (21.0, finishes["white"], "the motor"), (54.5, finishes["metal"], "the nozzle's rim"), (54.9, finishes["gold"], "the nozzle's lip")):
				self.close(self.seen("hydra70", station, roll, 3.0), want, f"{name} at roll {roll}")

	def test_the_apkwss_paint_lies_where_the_photos_show_it(self):
		lay, shoulder = LAYOUT["apkws"], plan.joints(FACTS, "apkws")[0]
		finishes = lay["finishes"]
		for roll in (12, 100, 192):   # clear of the lettering and of the covers' lines
			for station, want, name in ((4.0, lay["yellowed"], "the yellow band"), (7.5, finishes["paint"], "the warhead"), (shoulder + 0.7, finishes["chrome"], "the bright ring"), (shoulder + 7.0, finishes["section"], "a wing cover"),
				(shoulder + 12.3, finishes["section"], "the seeker's stretch"), (shoulder + 16.7, finishes["worn"], "the worn band"), (shoulder + 18.0, finishes["collar"], "the collar"), (shoulder + 19.5, finishes["white"], "the motor's neck"), (39.5, finishes["white"], "the motor")):
				self.close(self.seen("apkws", station, roll, 3.0), want, f"{name} at roll {roll}")
		dark = [paint.linear(self.seen("apkws", shoulder + 7.0, roll, 3.0)).sum() for roll in (0, 90, 180, 270)]
		self.assertLess(max(dark), 0.75 * paint.linear(finishes["section"]).sum())   # where two covers meet

	def test_the_zunis_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["zuni"]
		finishes = lay["finishes"]
		for roll in (45, 180, 315):
			for station, want, name in ((0.4, finishes["tip"], "the fuze's tip"), (1.95, finishes["fuze"], "the fuze"), (3.5, lay["yellowed"], "the yellow band"), (9.0, finishes["paint"], "the warhead"), (19.75, finishes["gold"], "the contact band"),
				(22.0, lay["brown"], "the brown band"), (30.0, finishes["white"], "the motor"), (87.2, finishes["metal"], "the ring ahead of its fins"), (94.35, finishes["metal"], "the ring behind them")):
				self.close(self.seen("zuni", station, roll, 4.0), want, f"{name} at roll {roll}")

	def test_the_lau10s_paint_lies_where_the_photos_show_it(self):
		finishes = LAYOUT["lau10"]["finishes"]
		for roll in (30, 90, 180, 262):
			self.close(self.seen("lau10", 60.0, roll, 12.0), finishes["paint"], f"the skin at roll {roll}")
		for station in (1.0, 93.7):   # between two bayonet slots
			self.close(self.seen("lau10", station, 320, 12.0), finishes["metal"], f"the ring at {station}")
		self.close(self.seen("lau10", -5.0, 180, 4.5, way=1), finishes["dark"], "the front bulkhead")
		self.close(self.seen("lau10", 100.0, 180, 4.5, way=-1), finishes["pale"], "the aft bulkhead")
		for across in (-1.7, 1.8):   # the two fields either side of its switch
			self.close(self.seen("lau10", 100.0, math.degrees(math.atan2(across, 5.75)), math.hypot(across, 5.75), way=-1), finishes["red"], f"the red field at {across}")

	def test_the_lau61s_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["lau61"]
		finishes = lay["finishes"]
		for roll in (30, 90, 180, 262):
			self.close(self.seen("lau61", 22.0, roll, 12.0), finishes["paint"], f"the skin at roll {roll}")
		for station in (0.9, 58.9):   # between two bayonet slots
			self.close(self.seen("lau61", station, 305.5, 12.0), finishes["metal"], f"the ring at {station}")
		self.close(self.seen("lau61", -5.0, 75, 7.2, way=1), finishes["dark"], "the front bulkhead")
		self.close(self.seen("lau61", 65.0, 55, 6.9, way=-1), finishes["pale"], "the aft bulkhead")

	def test_the_lau131s_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["lau131"]
		finishes = lay["finishes"]
		for roll in (30, 90, 180, 330):
			self.close(self.seen("lau131", 45.0, roll, 12.0), finishes["paint"], f"the skin at roll {roll}")
		for station in (1.3, 69.8):   # behind the bayonet slots
			self.close(self.seen("lau131", station, 60, 12.0), finishes["metal"], f"the ring at {station}")
		for roll in (60, 180, 300):   # between two tubes and the ring
			self.close(self.seen("lau131", -5.0, roll, 4.35, way=1), finishes["dark"], f"the front bulkhead at roll {roll}")
		for roll in (60, 180):   # clear of the fittings
			self.close(self.seen("lau131", 80.0, roll, 4.45, way=-1), finishes["pale"], f"the aft bulkhead at roll {roll}")

	def test_the_lau68s_paint_lies_where_the_photos_show_it(self):
		lay = LAYOUT["lau68"]
		finishes = lay["finishes"]
		for station, roll in ((45.0, 30), (45.0, 90), (45.0, 180), (45.0, 330), (62.0, 118), (57.0, 122)):   # its panel wears the coat too
			self.close(self.seen("lau68", station, roll, 12.0), finishes["paint"], f"the skin at {station}, roll {roll}")
		for station, roll in ((31.0, 110), (31.0, 250), (32.6, 0)):   # its labels, clear of their lettering
			self.close(self.seen("lau68", station, roll, 12.0), finishes["decal"], f"the label at {station}, roll {roll}")
		(s0, _), (r0, _) = lay["plates"][0]["station"], lay["plates"][0]["roll"]
		self.close(self.seen("lau68", s0 + 0.1, r0 + math.degrees(0.1 / 5.06), 12.0), finishes["paint"], "outside a label's rounded corner")
		for station in (1.3, 69.8):
			self.close(self.seen("lau68", station, 60, 12.0), finishes["metal"], f"the ring at {station}")

	def test_the_lettering_is_on_its_own_side_alone(self):
		for kind, index, radius in (("lau61", 0, 8.0), ("lau131", 2, 5.06), ("lau131", 4, 5.06), ("lau68", 0, 5.06), ("lau10", 0, 6.95), ("lau10", 1, 6.95)):
			stencil = LAYOUT[kind]["stencils"][index]
			(s0, s1), (a0, a1), (side,) = stencil["station"], stencil["arc"], stencil["sides"]
			coat = paint.linear(LAYOUT[kind]["finishes"]["paint"]).sum()
			dark = {}
			for way in ("left", "right"):
				looks = [self.seen(kind, s, 270 + math.degrees(a / radius) if way == "left" else 90 - math.degrees(a / radius), 12.0) for s in np.linspace(s0, s1, 40) for a in np.linspace(a0, a1, 24)]
				dark[way == side] = float(np.mean([paint.linear(c).sum() < 0.6 * coat for c in looks]))
			self.assertGreater(dark[True], 0.05, f"{kind} {index}")
			self.assertLess(dark[False], 0.005, f"{kind} {index}")

	def test_each_wears_one_material_with_a_surface_of_its_own(self):
		for kind, normal in ((kind, "bumps" in LAYOUT[kind]) for kind in LAYOUT):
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
			"packed": {"edit": ("for _ in range(20):", "for _ in range(21):")},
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
