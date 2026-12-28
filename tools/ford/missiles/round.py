# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Ford's missiles (facts.json): the Evolved Sea Sparrow, rim162, and the Rolling Airframe Missile, rim116, built by the shared
# missile build (../../missiles/build.py), with what a round fired from a cell has beside: fins whose outer halves fold (the drive
# `open`, 0 folded to 1 open, the model resting open), parts turned round the body, covers laid along it and bars drawn along it.
#
# usage: python3 round.py make FOLDER [--draft] [--cache DIR]      both rounds, checked, as FOLDER/rim162.glb and rim116.glb with their .json
#        python3 round.py make FOLDER NAME [...]                  one of them
#        python3 round.py facts NAME OUT.json                      a round's facts in the shared build's inches
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- NAME OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check NAME MODEL.glb POINTS.json      a round as built, before what never moves is merged
#        python3 -I round.py whole NAME MODEL.glb POINTS.json      a round as it ships
#        python3 -I round.py ledger                                the guesses in facts.json against GUESSES
import importlib.util, json, math, struct, subprocess, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
FACTS = json.loads((HERE / "facts.json").read_text())
ROUNDS = ("rim162", "rim116")
KINDS = (("canards", "canard_"), ("wings", "wing_"), ("fins", "fin_"))
ROLLS = {"upper_right": 45, "lower_right": 135, "lower_left": 225, "upper_left": 315}

# What facts.json guesses, by round and entry
GUESSES = {
	"whole": {"rim162": "its cell's walls", "rim116": "its canister's room round it"},
	"wear": {"": "as the J-15T's missiles"},
	"rim162": {"gravity": "from where its motor lies", "wings": "the blades' thickness", "fins": "the shaft's station and their thickness", "nozzle": "how deep it runs", "mount": "nothing hangs it",
		"finishes": "by eye", "surface": "by eye", "fittings": "where the cover underneath ends, how the strakes' ridge curves, which way round the tail's clips stand", "markings": "that the quarters no photo shows carry the same screws"},
	"rim116": {"gravity": "from where its motor lies", "profile": "the nose's curve", "bands": "that its dome is dark", "canards": "which way they fold and how far, their shaft and thickness", "fins": "how they fold", "nozzle": "its inside",
		"mount": "nothing hangs it", "finishes": "by eye", "surface": "by eye", "fittings": "the rods', clamps' and rails' sections", "markings": "how many windows and screws go round"},
}


def load(path, name=None):
	spec = importlib.util.spec_from_file_location(name or path.stem + "_" + path.parent.name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def circle(radius, height=0, across=0, sides=48):
	return [[round(across + radius * math.sin(2 * math.pi * k / sides), 4), round(height + radius * math.cos(2 * math.pi * k / sides), 4)] for k in range(sides)]


def arched(half, inside, outside):
	# A cover's section: an arc over `half` degrees to either side, its shoulders rounded down to its foot under the skin
	at = lambda r, t: [round(r * math.sin(math.radians(half * t)), 4), round(r * math.cos(math.radians(half * t)), 4)]
	deep = outside - inside
	shoulder = [(1, 1), (0.98, 0.55), (0.94, 0.22), (0.88, 0.06), (0.8, 0)]
	top = [at(outside - deep * down, -t) for t, down in shoulder] + [at(outside, k / 10) for k in range(-6, 7, 2)] + [at(outside - deep * down, t) for t, down in reversed(shoulder)]
	return top + [at(inside - 2, 1 - k / 3) for k in range(7)]


def shaped(spec):
	# A part's shape as a loft the shared build takes: a round bar, a ring turned about the axis (its first section given again at
	# its end, which build() closes on itself), a cover laid along the body, or one section drawn along it, widened and raised
	spec = dict(spec)
	if "roll" in spec:
		spec["rolls"] = [spec.pop("roll")]
	if "pipe" in spec:
		spec["loft"] = [[s, circle(r, h, a, 14)] for s, a, h, r in spec.pop("pipe")]
	elif "ring" in spec:
		ring = spec.pop("ring")
		spec["loft"] = [[s, circle(r)] for s, r in ring + ring[:1]]
	elif "cover" in spec:
		spec["loft"] = [[s, arched(half, inside, outside)] for s, half, inside, outside in spec.pop("cover")]
	elif "drawn" in spec:
		drawn = spec.pop("drawn")
		spec["loft"] = [[s, [[round(a * wide, 4), round(drawn["foot"] + (h - drawn["foot"]) * high, 4)] for a, h in drawn["section"]]] for s, wide, high in drawn["along"]]
	return spec


def radius_at(profile, s):
	return next(r0 + (r1 - r0) * (s - s0) / (s1 - s0) for (s0, r0), (s1, r1) in zip(profile, profile[1:]) if s0 <= s <= s1)


def panel(spec, profile):
	# A panel's outline and its screws, as the stencils of the side its middle is on, their arcs measured from that side's middle
	(s0, s1), (a, b), (along, across), size = spec["station"], spec["roll"], spec["screws"], spec["radius"]
	r = radius_at(profile, (s0 + s1) / 2)
	left = (a + b) / 2 % 360 > 180
	arc = lambda roll: math.radians((roll - 270) if left else (90 - roll)) * r
	sides, inset = ["left" if left else "right"], 2.6 * size
	low, high = sorted((arc(a), arc(b)))
	step = lambda first, last, n: [first + (last - first) * k / (n - 1) for k in range(n)]
	places = [(s, t) for j, t in enumerate(step(low + inset, high - inset, across)) for i, s in enumerate(step(s0 + inset, s1 - inset, along)) if i in (0, along - 1) or j in (0, across - 1)]
	return [{"sides": sides, "station": [s0, s1], "arc": [low, high], "kind": "box", "line": 0.8, "opacity": 0.6}] + [
		{"sides": sides, "station": [s - size, s + size], "arc": [t - size, t + size], "kind": "disc", "opacity": 0.7} for s, t in places]


def expanded(name):
	# A round's layout with the shapes this file knows written out as the shared build's own
	layout = json.loads(json.dumps(FACTS["layout"][name]))
	layout["fittings"]["value"] = [shaped(f) for f in layout["fittings"]["value"]]
	for kind, _ in KINDS:
		given = layout.get(kind, {}).get("value", {})
		for some in (given, given.get("fold", {})):
			if "parts" in some:
				some["parts"] = [shaped(p) for p in some["parts"]]
	marks = layout["markings"]["value"]
	for given in marks.pop("panels", []):
		marks["stencils"] += panel(given, layout["profile"]["value"])
	plates = []
	for plate in marks.get("plates", []):
		if "row" in plate:      # a row of heads along the body
			first, pitch, count = plate.pop("row")
			half, across = plate.pop("width") / 2, plate.pop("across")
			plates += [{**plate, "station": [first + pitch * k - half, first + pitch * k + half], "across": [across - half, across + half]} for k in range(count)]
		else:
			plates.append(plate)
	if plates:
		marks["plates"] = plates
	return layout


def converted(name):
	# One round's facts as the shared build reads them, by the J-15T's missiles' own conversion
	metric = load(TOOLS / "j15t/missiles/convert.py")
	metric.PLAIN |= {"turn", "head"}
	return metric.converted({"about": FACTS["about"], name: FACTS[name], "layout": {"wear": FACTS["layout"]["wear"], name: expanded(name)}})


def cut(outline, radius, outside):
	# The part of a fin's outline beyond a distance off the axis, or within it
	out = []
	for (s0, r0), (s1, r1) in zip(outline, outline[1:] + outline[:1]):
		if (r0 >= radius) if outside else (r0 <= radius):
			out.append([s0, r0])
		if (r0 - radius) * (r1 - radius) < 0:
			out.append([s0 + (s1 - s0) * (radius - r0) / (r1 - r0), radius])
	return out


def changes(layout):
	# Where the body's paint changes along it: (station, the paint ahead, the paint behind), as the shared build gives each ring its paint
	end = layout["radome"]["end"] if "radome" in layout else -math.inf
	at = lambda s: "radome" if s <= end else next((p for a, b, p in layout.get("bands", []) if a <= s <= b), "paint")
	edges = sorted({s for band in layout.get("bands", []) for s in band[:2]} | ({end} if "radome" in layout else set()))
	first, last = layout["profile"][0][0], layout["profile"][-1][0]
	return [(s, at(s - 1e-3), at(s + 1e-3)) for s in edges if first < s < last and at(s - 1e-3) != at(s + 1e-3)]


def build():
	# The shared build run whole, its fins given their folds on the way, its rings closed on themselves and its bands' edges shared out
	import numpy as np
	source = (TOOLS / "missiles/build.py").read_text()
	assert source.endswith("\nmain()\n"), "the shared build no longer ends by calling main()"
	shared = {"__name__": "shared", "__file__": str(TOOLS / "missiles/build.py")}
	for old in ('"JPEG", quality=90', '"JPEG", quality=92'):      # saved as coarsely as that, a band's edge rings
		assert source.count(old) == 1, f"the shared build no longer saves a sheet by {old}"
		source = source.replace(old, '"JPEG", quality=98')
	exec(compile(source[: -len("main()\n")], shared["__file__"], "exec"), shared)
	point, node, plain, loft, painting = shared["point"], shared["node"], shared["fin"], shared["loft"], shared["painting"]
	forward = point(0) - point(1)

	def closed(rings):
		vertices, faces = loft(rings)
		return vertices, faces[:-2] if rings[0] == rings[-1] else faces      # a ring has no ends

	def joined(*meshes):
		vertices, faces = [], []
		for v, f in meshes:
			faces += [tuple(len(vertices) + i for i in face) for face in f]
			vertices += v
		return vertices, faces

	def tube(span, centre, radius, sides=14):
		# A knuckle along the fold's axis
		vertices = [point(s, radius, 360 * k / sides) + centre for s in span for k in range(sides)]
		return vertices, [tuple(range(sides)), tuple(range(2 * sides - 1, sides - 1, -1))] + [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]

	def fin(kind, which, given, parent=None):
		if "fold" not in given:
			return plain(kind, which, given, parent)
		fold, roll = given["fold"], shared["ROLLS"][which]
		axis = point(0, fold["radius"], roll) - point(0)

		def with_knuckles(name, parent=None, hinge=None, mesh=None, paint="paint"):
			return node(name, parent=parent, hinge=hinge, mesh=joined(mesh, *[tube(span, axis, fold["barrel"]) for span in fold["root"]]), paint=paint)

		shared["node"] = with_knuckles
		name = plain(kind, which, {**given, "outline": cut(given["outline"], fold["radius"], False)}, parent)
		shared["node"] = node
		outline = cut(given["outline"], fold["radius"], True)
		blade = shared["chamfer"](*shared["slab"](outline, roll, fold["thickness"]), given["bevel"])
		for part in fold.get("parts", []):      # what the folded half carries, given for a fin standing up
			v, f = loft(part["loft"]) if "loft" in part else shared["post"](**part["post"])
			blade = joined(blade, ([shared["turned"](p, roll) for p in v], f))
		middle = sum(s for s, _ in outline) / len(outline)
		tip = f"{name}_tip"
		node(tip, parent=name if "hinge" in given else None, hinge=point(middle, fold["radius"], roll), mesh=joined(blade, *[tube(span, axis, fold["barrel"]) for span in fold["tip"]]), paint=given.get("paint", "paint"))
		shared["joint"](tip, forward, "open", [[0, round(math.radians(fold["turn"]), 6)], [1, 0]])
		return name

	coloured, surfaced, texel = painting.colour, painting.surface, []

	def shared_out(values, looks, where, part, size):
		# Each texel a band's edge crosses, given what the paints either side look like by the share of it each covers. Baked, it
		# wears the one its middle lies on, so an edge stood up to a texel off itself from one of the atlas's pieces to the next
		station, _, _ = painting.places(where, shared["CG"])
		out = values.copy()
		for edge, before, after in changes(shared["LAYOUT"]):
			here = (part == painting.PARTS["body"]) & (np.abs(station - edge) < size / 2)
			share = ((station[here] - edge) / size + 0.5)[:, None]
			out[here] = np.asarray(looks[before], float) * (1 - share) + np.asarray(looks[after], float) * share
		return out

	def colour(layout, centre, albedo, occlusion, where, normal, part, size):
		texel.append(float(size.flat[0]))
		looks = {n: c[:3] for n, c in shared["COLOURS"].items()}
		return coloured(layout, centre, shared_out(albedo, looks, where, part, texel[-1]), occlusion, where, normal, part, size)

	def surface(layout, centre, finish, occlusion, where, part):
		return surfaced(layout, centre, shared_out(finish, layout["surface"]["finishes"], where, part, texel[-1]), occlusion, where, part)

	painting.colour, painting.surface = colour, surface
	shared["fin"], shared["loft"] = fin, closed
	shared["main"]()


def write(path, document, data):
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)


def merge(source, points, target):
	# What never moves made one node, by the J-15T's missiles' merge.py, which proves every triangle is as it was. It takes no part
	# that carries another, so each steering fin puts its tip down for it and takes it up again after
	shared = load(TOOLS / "j15t/missiles/merge.py")

	def carried(document):
		names = [n["name"] for n in document["nodes"]]
		return {n["name"]: sorted(names[k] for k in n["children"]) for n in document["nodes"] if n.get("children")}

	document, data = shared.read(source)
	tips, joints = carried(document), set(json.loads(Path(points).read_text())["joints"])
	if not set(tips) | {t for some in tips.values() for t in some} <= joints:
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


def ledger():
	missed = 0
	for name, given in (("whole", FACTS["whole"]), ("wear", {"": FACTS["layout"]["wear"]}), *((n, FACTS["layout"][n]) for n in ROUNDS)):
		found = {k for k, v in given.items() if isinstance(v, dict) and "guess" in json.dumps(v).lower()}
		for k in sorted(found ^ set(GUESSES[name])):
			missed += 1
			print(f"FAIL  {name}.{k}: {'a guess not in the ledger' if k in found else 'in the ledger, no guess in the facts'}")
	return missed


def told(rows):
	# Rows of (what, expected, measured, tolerance) in millimetres; nothing measured is NaN, which fails
	failures = 0
	for what, expected, measured, tolerance in rows:
		good = abs(measured - expected) <= tolerance + 1e-6
		failures += not good
		print(f"{'ok' if good else 'FAIL':5s} {what:78s} {expected:9.1f} {measured:9.1f} (+-{tolerance:.1f})")
	print(f"{len(rows)} measurements, {failures} outside tolerance")
	return failures


def reader():
	sys.path.insert(0, str(TOOLS / "verify"))
	return load(TOOLS / "verify/model.py", "verified")


def stowed(name, posed, document):
	# A round as it lies in its cell, its fins folded: whether it fits, and whether the folding brings every tip in
	import numpy as np
	tips = sorted(n for n in document["joints"] if n.endswith("_tip"))
	shut, still = posed({"open": 0.0}), posed({"open": 1.0})
	everything = np.concatenate([p.reshape(-1, 3) for p in shut.values()]) * 1000
	room = FACTS["whole"][name]["value"]
	wide = 2 * (np.hypot(everything[:, 1], everything[:, 2]).max() if name == "rim116" else np.abs(everything[:, 1:]).max())
	reach = lambda pose: np.array([np.hypot(*(pose[n].reshape(-1, 3)[:, 1:] * 1000).T).max() for n in tips])
	return [(f"{name}: fins that fold", 4 * sum("fold" in FACTS["layout"][name].get(k, {}).get("value", {}) for k, _ in KINDS), len(tips), 0),
		(f"{name}: folded, it is {wide:.0f} mm across in a cell of {room:.0f}", 1, float(wide < room), 0),
		(f"{name}: folding brings each tip in", len(tips), int((reach(shut) < reach(still) - 25).sum()), 0)]


def check(name, glb, points):
	# A round as built, before merging: the cited sizes by the shared missiles' check, each fin where the facts place it, its folded
	# halves clear of the body, and its bands' edges by the type 45's missiles' check
	import numpy as np
	verify = reader()
	shared = load(TOOLS / "missiles/check.py")
	shared.FACTS = converted(name)
	pose = shared.verify.pose
	shared.verify.pose = lambda joints, drives: pose(joints, {"open": 1.0, **drives})      # its sizes are of a round with its fins open
	results = shared.measure(name, glb, points)
	rows = [(r["fact"] + ": " + r["what"], r["expected"] * 25.4, r["measured"] * 25.4, r["tolerance"] * 25.4) for r in results]
	document, model = json.loads(Path(points).read_text()), verify.Model(glb)
	posed = lambda drives: model.parts(verify.pose(document["joints"], drives))
	parts, shut, nose, layout = posed({"open": 1.0}), posed({"open": 0.0}), document["points"]["nose"][0] * 1000, FACTS["layout"][name]
	skin = [(s, r) for s, r in layout["profile"]["value"]]
	for kind, word in KINDS:
		if kind not in layout:
			continue
		given = layout[kind]["value"]
		outline, fold = given["outline"], given.get("fold")
		for which, roll in ROLLS.items():
			found = [parts[n].reshape(-1, 3) for n in parts if n in (word + which, f"{word}{which}_tip")]
			p = np.concatenate(found) * 1000 if found else np.full((1, 3), math.nan)
			reach = np.hypot(p[:, 1], p[:, 2])
			tip = p[reach > reach.max() - 6]
			rows += [(f"{word}{which}: how far its tip reaches", max(r for _, r in outline), reach.max(), 2), (f"{word}{which}: its foremost", min(s for s, _ in outline), nose - p[:, 0].max(), 3),
				(f"{word}{which}: its aftmost", max(s for s, _ in outline), nose - p[:, 0].min(), 3),
				(f"{word}{which}: its tip's front corner", min(s for s, r in outline if r == max(q for _, q in outline)), nose - tip[:, 0].max(), 8)]
			rows.append((f"{word}{which}: its roll, degrees", roll, math.degrees(math.atan2(tip[:, 2].mean(), tip[:, 1].mean())) % 360, 1))
			if not fold:
				continue
			# its folded half, but for its knuckles, against the skin at the same stations, faces sampled across
			t = shut[f"{word}{which}_tip"].reshape(-1, 3, 3) * 1000
			spread = np.array([[a / 6, b / 6, 1 - (a + b) / 6] for a in range(7) for b in range(7 - a)])
			t = np.einsum("sc,tcx->tsx", spread, t).reshape(-1, 3)
			a = math.radians(roll)
			off = np.hypot(t[:, 1] - fold["radius"] * math.cos(a), t[:, 2] - fold["radius"] * math.sin(a))
			t = t[off > fold["barrel"] + 3]
			clear = np.hypot(t[:, 1], t[:, 2]) - np.interp(nose - t[:, 0], [s for s, _ in skin], [r for _, r in skin])
			rows.append((f"{word}{which}: folded, 1.5 mm or more off the skin ({clear.min():.1f})", 1, float(clear.min() >= 1.5), 0))
	rows += stowed(name, posed, document)
	edges = load(TOOLS / "type45/missiles/round.py", "edges")
	edges.converted = converted
	rows += edges.banded(name, glb)
	missing = shared.unaccounted(name, results)
	for fact in missing:
		print(f"FAIL  {name}.{fact}: neither measured nor exempt")
	return told(rows) + len(missing)


def whole(name, glb, points):
	# A round as it ships: its overall size, one node for what never moves, its joints all there, and how it stows
	import numpy as np
	verify = reader()
	document, model = json.loads(Path(points).read_text()), verify.Model(glb)
	posed = lambda drives: model.parts(verify.pose(document["joints"], drives))
	parts, given = posed({"open": 1.0}), document["points"]
	every = np.concatenate([p.reshape(-1, 3) for p in parts.values()]) * 1000
	length = FACTS[name]["length"]["value"]
	return told([("nose to tail", length, np.ptp(every[:, 0]), 2), ("the points file's nose on it", every[:, 0].max(), given["nose"][0] * 1000, 1), ("the points file's exit on it", every[:, 0].min(), given["exit"][0] * 1000, 1),
		("its length in the points file", length, given["length"] * 1000, 0.1), ("parts that no joint moves", 1, len([n for n in parts if n not in document["joints"]]), 0), ("joints with no part", 0, len(set(document["joints"]) - set(parts)), 0),
		*stowed(name, posed, document)])


def make(folder, options):
	# Both rounds, or the one named, one at a time: built, checked, merged, and checked as they ship
	rounds = [n for n in ROUNDS if n in options] or ROUNDS
	options = [o for o in options if o not in ROUNDS]
	folder.mkdir(parents=True, exist_ok=True)
	failures = ledger()
	for name in rounds:
		facts, glb, points = (folder / f"{name}-part{end}" for end in ("-facts.json", ".glb", ".json"))
		for old in (glb, points, folder / f"{name}.glb", folder / f"{name}.json"):
			old.unlink(missing_ok=True)
		facts.write_text(json.dumps(converted(name), indent="\t") + "\n")
		with open(folder / f"{name}-build.txt", "w") as log:
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", __file__, "--", name, glb, points, "--facts", facts, *options], stdout=log, stderr=log)
		if run.returncode:
			print((folder / f"{name}-build.txt").read_text()[-3000:])
			raise SystemExit(f"{name}: not built")
	for name in rounds:
		glb, points = folder / f"{name}-part.glb", folder / f"{name}-part.json"
		print(f"== {name}")
		failures += check(name, glb, points)
		merge(glb, points, folder / f"{name}.glb")
		(folder / f"{name}.json").write_text(points.read_text())
		print(f"== {name}, whole")
		failures += whole(name, folder / f"{name}.glb", folder / f"{name}.json")
	print(f"{failures} failed")
	return failures


if __name__ == "__main__":
	if "--" in sys.argv:
		build()
	else:
		mode, *rest = sys.argv[1:]
		if mode == "facts":
			Path(rest[1]).write_text(json.dumps(converted(rest[0]), indent="\t") + "\n")
		else:
			sys.exit(1 if {"make": lambda: make(Path(rest[0]).resolve(), rest[1:]), "check": lambda: check(*rest), "whole": lambda: whole(*rest), "ledger": ledger}[mode]() else 0)
