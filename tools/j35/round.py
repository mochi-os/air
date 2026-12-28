# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The PL-15 with folding tail fins that the weapons bay carries (round.json): built by the shared missile build
# (../missiles/build.py), with each tail fin's outer half added as a part of its own, hinged on the inner half. The
# model rests folded; the drive `spread` swings the halves out, 0 folded to 1 spread.
#
# usage: python3 round.py facts OUT.json
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- pl15e OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check MODEL.glb POINTS.json
#        python3 -I round.py merge MODEL.glb POINTS.json OUT.glb      last, once checked
import importlib.util, json, math, struct, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
NAME = "pl15e"
OURS = json.loads((HERE / "round.json").read_text())
GUESSES = {"gravity", "profile", "wings", "fins", "tips", "nozzle", "finishes", "surface", "fittings"}      # what is guessed, each saying so in its own entry
TURN = 3 * math.pi / 4                                                                          # from level over the body out to the fin's own plane


def load(path):
	spec = importlib.util.spec_from_file_location(path.stem + "_" + path.parent.name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def merged():
	# The fixed fins' round with ours laid over it, millimetres
	facts = json.loads((TOOLS / "j15t/missiles/facts.json").read_text())
	layout, ours = facts["layout"]["pl15"], OURS["layout"]
	for name in ("wings", "fins", "tips"):
		layout[name] = ours[name]
	marks = ours["markings"]
	layout["markings"]["value"]["seams"] = marks["seams"]
	layout["markings"]["value"]["screws"] = marks["screws"] + [s for s in layout["markings"]["value"]["screws"] if s["count"] == 1]      # the cover's own screws stay
	kept = [f for f in layout["fittings"]["value"] if not f["name"].startswith(tuple(ours["fittings"]["drop"]))]
	layout["fittings"] = {**ours["fittings"], "value": kept + ours["fittings"]["add"]}
	del layout["fittings"]["drop"], layout["fittings"]["add"]
	return {"about": OURS["about"], NAME: facts["pl15"], "layout": {"wear": facts["layout"]["wear"], NAME: layout}}


def build():
	# The shared build run whole, its fins given their tips on the way
	source = (TOOLS / "missiles/build.py").read_text()
	assert source.endswith("\nmain()\n"), "the shared build no longer ends by calling main()"
	shared = {"__name__": "shared", "__file__": str(TOOLS / "missiles/build.py")}
	exec(compile(source[: -len("main()\n")], shared["__file__"], "exec"), shared)
	point, node, plain, spec = shared["point"], shared["node"], shared["fin"], shared["LAYOUT"]["tips"]
	forward = point(0) - point(1)

	def tube(span, centre, radius, sides=16):
		# A knuckle along the fold's axis
		rings = [[point(s, radius, 360 * k / sides) + centre for k in range(sides)] for s in span]
		faces = [tuple(range(sides)), tuple(range(2 * sides - 1, sides - 1, -1))] + [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]
		return rings[0] + rings[1], faces

	def joined(*meshes):
		vertices, faces = [], []
		for v, f in meshes:
			faces += [tuple(len(vertices) + i for i in face) for face in f]
			vertices += v
		return vertices, faces

	def fin(kind, which, given, parent=None):
		if kind != "fin":
			return plain(kind, which, given, parent)
		roll = shared["ROLLS"][which]
		sense = -1 if roll % 180 == 45 else 1                               # the way round the body from the fin to the top or the bottom, whichever is nearer
		out = lambda distance, bearing: point(0, distance, bearing) - point(0)
		fold = max(r for _, r in given["outline"])
		axis = out(fold, roll) + out(spec["offset"], roll + 90 * sense)       # the fold's axis, on the face it folds toward
		half, barrel = spec["thickness"] / 2, spec["barrel"]
		corners = [(s, r) for s, r in spec["outline"]]
		n = len(corners)
		plate = [point(s) + axis + out(r, roll + 135 * sense) + out(spec["offset"] + side * half, roll + 45 * sense) for side in (1, -1) for s, r in corners]
		faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]

		def with_knuckles(name, parent=None, hinge=None, mesh=None, paint="paint"):
			whole = joined(mesh, *[tube(span, axis, barrel) for span in spec["root"]])
			return node(name, parent=parent, hinge=hinge, mesh=whole, paint=paint)

		shared["node"] = with_knuckles
		name = plain(kind, which, given, parent)
		shared["node"] = node
		middle = sum(s for s, _ in corners) / n
		node(f"tip_{which}", parent=name, hinge=point(middle) + axis, mesh=joined((plate, faces), *[tube(span, axis, barrel) for span in spec["tip"]]))
		shared["joint"](f"tip_{which}", forward, "spread", [[0, 0], [1, round(-sense * TURN, 6)]])
		return name

	shared["fin"] = fin
	shared["main"]()


def merge(source, points, target):
	# What never moves made one node (../j15t/missiles/merge.py, which proves every triangle is as it was). It takes no part that
	# carries another, so each fin puts its tip down for it and takes it up again after
	shared = load(TOOLS / "j15t/missiles/merge.py")
	joints = set(json.loads(Path(points).read_text())["joints"])

	def write(path, document, data):
		head = json.dumps(document, separators=(",", ":")).encode()
		head += b" " * (-len(head) % 4)
		Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)

	def carried(document):
		names = [n["name"] for n in document["nodes"]]
		return {n["name"]: sorted(names[k] for k in n["children"]) for n in document["nodes"] if n.get("children")}

	document, data = shared.read(source)
	tips = carried(document)
	if set(tips) | {t for some in tips.values() for t in some} != joints:
		raise ValueError(f"what carries another is not the fins alone: {tips}")
	for n in document["nodes"]:
		n.pop("children", None)
	with tempfile.TemporaryDirectory() as folder:
		write(Path(folder) / "apart.glb", document, data)
		shared.merged(Path(folder) / "apart.glb", points, target)
	document, data = shared.read(target)
	at = {n["name"]: k for k, n in enumerate(document["nodes"])}
	for name, some in tips.items():
		document["nodes"][at[name]]["children"] = [at[t] for t in some]
	document["scenes"][0]["nodes"] = [k for n, k in at.items() if n not in {t for some in tips.values() for t in some}]
	write(target, document, data)
	if carried(shared.read(target)[0]) != tips:
		raise RuntimeError("the fins no longer carry their tips")


def worn(glb, facts):
	# What the painted sheets hold where each finish's faces lie: its roughness and metalness, and its colour in the hollows, which
	# the light shades by the sheet's own occlusion and the paint must not
	import io
	import numpy as np
	from PIL import Image
	shared = load(TOOLS / "j15t/missiles/merge.py")
	document, data = shared.read(glb)
	if not document.get("images"):
		print("      a draft: its sheets are not looked at")
		return []
	sheets = []
	for image in document["images"]:
		v = document["bufferViews"][image["bufferView"]]
		sheets.append(np.asarray(Image.open(io.BytesIO(data[v.get("byteOffset", 0) :][: v["byteLength"]])).convert("RGB"), float) / 255)
	rows, spread = [], np.array([[a, b, 1 - a - b] for a, b in ((1 / 3, 1 / 3), (0.6, 0.2), (0.2, 0.6), (0.2, 0.2))])
	for k, m in enumerate(document["materials"]):
		look, name = m["pbrMetallicRoughness"], m["name"]
		image = lambda t: document["textures"][t["index"]]["source"] if t else None
		base, surface, shade = image(look.get("baseColorTexture")), image(look.get("metallicRoughnessTexture")), image(m.get("occlusionTexture"))
		rows.append((f"{name}: sheets it lacks", 0, (base is None) + (surface is None) + (shade is None or shade != surface), 0))
		if None in (base, surface) or shade != surface:
			continue
		at = [shared.values(document, data, p["attributes"]["TEXCOORD_0"])[shared.values(document, data, p["indices"]).reshape(-1, 3)]
			for mesh in document["meshes"] for p in mesh["primitives"] if p["material"] == k]
		u, v = np.einsum("tcx,sc->tsx", np.concatenate(at), spread).reshape(-1, 2).T
		read = lambda sheet: sheet[(v % 1 * len(sheet)).astype(int) % len(sheet), (u % 1 * sheet.shape[1]).astype(int) % sheet.shape[1]]
		occlusion, rough, metal = read(sheets[surface]).T
		for what, given, found in zip(("roughness", "metalness"), facts["layout"][NAME]["surface"]["value"]["finishes"][name], (rough, metal)):
			rows.append((f"{name}: 100 x its {what}", 100 * given, 100 * float(np.median(found)), 3))
		if name == "paint":
			bright = ((read(sheets[base]) + 0.055) / 1.055) ** 2.4
			rows.append(("paint: the hollows' brightness, % of the open's", 100, 100 * float(np.median(bright[occlusion < 0.6]) / np.median(bright[occlusion > 0.95])), 8))
	return rows


def check(glb, points):
	import numpy as np
	facts = merged()
	other = load(TOOLS / "j15t/missiles/check.py")
	other.FACTS = facts
	other.shared.FACTS = other.converted(facts)
	results = other.shared.measure(NAME, glb, points)
	inch = other.INCH
	rows = [(r["fact"] + ": " + r["what"], r["expected"] * inch, r["measured"] * inch, r["tolerance"] * inch) for r in results] + other.placed(NAME, glb, points)
	document, layout = json.loads(Path(points).read_text()), facts["layout"][NAME]
	tips = layout["tips"]["value"]
	fold, reach = max(r for _, r in layout["fins"]["value"]["outline"]), max(r for _, r in layout["tips"]["value"]["outline"])
	stands = math.hypot(fold, tips["offset"]) + tips["barrel"]      # the fin's own reach is its knuckles', on the fold's axis
	rows = [(what, stands if what.startswith("fins:") else expected, measured, slack) for what, expected, measured, slack in rows]
	tail = lambda parts: {n: 1000 * parts[n].reshape(-1, 3) for n in parts if n.startswith(("fin_", "tip_"))}
	folded, out = (tail(other.verify.Model(glb).parts(other.verify.pose(document["joints"], {"spread": s}))) for s in (0, 1))
	all_ = np.concatenate(list(folded.values()))
	rows += [("tail folded: height", 279, float(np.ptp(all_[:, 1])), 10), ("tail folded: width", 276, float(np.ptp(all_[:, 2])), 30), ("tips found", 4, sum(n.startswith("tip_") for n in folded), 0)]
	nose = 1000 * document["points"]["nose"][0]
	for name, p in sorted(folded.items()):
		own, spans = layout["tips" if name.startswith("tip_") else "fins"]["value"], tips["tip" if name.startswith("tip_") else "root"]
		stations = [s for s, _ in own["outline"]] + [s for span in spans for s in span]      # its plate's and its knuckles'
		rows += [(f"{name}: its front, aft of the nose", min(stations), float(nose - p[:, 0].max()), 3), (f"{name}: its back, aft of the nose", max(stations), float(nose - p[:, 0].min()), 3)]
	for name in sorted(n for n in out if n.startswith("tip_")):
		p, q = out[name], folded[name]
		rows.append((f"{name} spread: reach from the axis", fold + reach, float(np.hypot(p[:, 1], p[:, 2]).max()), 3))
		side = np.sign(q[:, 2].mean())
		rows.append((f"{name} folded: its end short of the body's middle", 7, float((q[:, 2] * side).min()), 4))
		root = out["fin_" + name[4:]]
		way = np.array([1.0 if "upper" in name else -1.0, 1.0 if p[:, 2].mean() > 0 else -1.0]) / math.sqrt(2)
		across = lambda v: v[:, 1] * way[1] - v[:, 2] * way[0]
		rows.append((f"{name} spread: its middle off the fin's plane", 0, float(np.median(across(p[np.hypot(p[:, 1], p[:, 2]) > fold + 30]))), 1))
	rows += worn(glb, facts)
	found = {k for k, v in layout.items() if isinstance(v, dict) and "guess" in json.dumps(v).lower()}
	rows.append(("guesses and ledger apart", 0, len(found ^ GUESSES), 0))
	missed = 0
	for what, expected, measured, slack in rows:
		good = abs(measured - expected) <= slack + 1e-6      # nothing measured is NaN, which fails
		missed += not good
		print(f"{'ok' if good else 'FAIL':5s} {what:60s} {expected:9.1f} {measured:9.1f} (+-{slack:.1f})")
	loose = other.shared.unaccounted(NAME, results)
	for name in loose:
		print(f"FAIL  {name}: neither measured nor exempt")
	print(f"{len(rows)} measurements, {missed} outside tolerance, {len(loose)} unaccounted; guesses {sorted(found ^ GUESSES)}")
	sys.exit(1 if missed or loose else 0)


if __name__ == "__main__":
	if "--" in sys.argv:
		build()
	elif sys.argv[1] == "facts":
		facts = load(TOOLS / "j15t/missiles/convert.py").converted(merged())
		Path(sys.argv[2]).write_text(json.dumps(facts, indent="\t") + "\n")
	elif sys.argv[1] == "merge":
		merge(*sys.argv[2:5])
	else:
		check(*sys.argv[2:4])
