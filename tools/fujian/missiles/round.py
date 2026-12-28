# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The HQ-10 (facts.json), built by the shared missile build (../../missiles/build.py) as the Ford's missiles are
# (../../ford/missiles/round.py, whose helpers read these facts here), but for what is its own: one pair of canards, opposite each
# other and turned together, tail fins on rolls of their own, and black panes laid on its skin. The drives are `control`, which
# turns the canards, and `open`, 0 folded in its tube to 1 open, where the model rests.
#
# usage: python3 round.py make FOLDER [--draft] [--cache DIR]      built, checked and merged, as FOLDER/hq10.glb with its .json
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- hq10 OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check MODEL.glb POINTS.json           as built, before what never moves is merged
#        python3 -I round.py whole MODEL.glb POINTS.json           as it ships
#        python3 -I round.py ledger                                the guesses in facts.json against GUESSES
import importlib.util, json, math, subprocess, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
FACTS = json.loads((HERE / "facts.json").read_text())
NAME = "hq10"
KINDS = (("canards", "canard_"), ("fins", "fin_"))
LAYOUT = FACTS["layout"][NAME]
ROLLS = {which: roll for kind, _ in KINDS for which, roll in LAYOUT[kind]["value"]["rolls"].items()}

# What facts.json guesses, by entry
GUESSES = {
	"whole": {NAME: "its tube's wall"},
	"wear": {"": "as the J-15T's missiles"},
	NAME: {"gravity": "from where its motor lies", "profile": "how its end draws in", "canards": "which way they fold, their thickness and shaft", "fins": "which way they fold, how far, and their thickness", "nozzle": "all of it",
		"mount": "nothing hangs it", "finishes": "by eye", "surface": "by eye", "fittings": "how deep the rods' feet are, and that the side out of sight matches", "markings": "that the side out of sight carries the same"},
}


def load(path, name):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def paned(spec):
	# A pane laid on the skin, by its stations and half its width in degrees: an outline with a corner every few degrees, to follow the curve
	spec = dict(spec)
	if "pane" in spec:
		(s0, s1), half = spec.pop("pane")
		steps = max(2, math.ceil(half / 2))
		turns = [half * (2 * k / steps - 1) for k in range(steps + 1)]
		spec["outline"] = [[s0, t] for t in turns] + [[s1, t] for t in reversed(turns)]
	return spec


ford = load(TOOLS / "ford/missiles/round.py", "ford_missiles")
drawn = ford.shaped
ford.FACTS, ford.ROUNDS, ford.GUESSES, ford.shaped = FACTS, (NAME,), GUESSES, lambda spec: drawn(paned(spec))


def build():
	# The shared build run whole, its fins given their own rolls and their folds on the way and its bands' edges shared out
	import numpy as np
	source = (TOOLS / "missiles/build.py").read_text()
	assert source.endswith("\nmain()\n"), "the shared build no longer ends by calling main()"
	shared = {"__name__": "shared", "__file__": str(TOOLS / "missiles/build.py")}
	for old in ('"JPEG", quality=90', '"JPEG", quality=92'):      # saved as coarsely as that, a band's edge rings
		assert source.count(old) == 1, f"the shared build no longer saves a sheet by {old}"
		source = source.replace(old, '"JPEG", quality=98')
	exec(compile(source[: -len("main()\n")], shared["__file__"], "exec"), shared)
	point, node, plain, painting = shared["point"], shared["node"], shared["fin"], shared["painting"]
	forward = point(0) - point(1)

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
		if which not in given["rolls"]:
			return None      # the shared build asks for each kind at every roll
		fold, roll = given["fold"], ROLLS[which]
		axis = point(0, fold["radius"], roll) - point(0)

		def with_knuckles(name, parent=None, hinge=None, mesh=None, paint="paint"):
			return node(name, parent=parent, hinge=hinge, mesh=joined(mesh, *[tube(span, axis, fold["barrel"]) for span in fold["root"]]), paint=paint)

		shared["node"] = with_knuckles
		name = plain(kind, which, {**given, "outline": ford.cut(given["outline"], fold["radius"], False)}, parent)
		shared["node"] = node
		if which == "left":      # the pair turns as one, on one shaft
			shared["JOINTS"][name]["keys"] = [[a, -b] for a, b in shared["JOINTS"][name]["keys"]]
		outline = ford.cut(given["outline"], fold["radius"], True)
		blade = shared["chamfer"](*shared["slab"](outline, roll, fold["thickness"]), given["bevel"])
		middle = sum(s for s, _ in outline) / len(outline)
		tip = f"{name}_tip"
		node(tip, parent=name if "hinge" in given else None, hinge=point(middle, fold["radius"], roll), mesh=joined(blade, *[tube(span, axis, fold["barrel"]) for span in fold["tip"]]), paint=given["paint"])
		shared["joint"](tip, forward, "open", [[0, round(math.radians(fold["turn"]), 6)], [1, 0]])
		return name

	coloured, surfaced, texel = painting.colour, painting.surface, []

	def shared_out(values, looks, where, part, size):
		# Each texel a band's edge crosses, given what the paints either side look like by the share of it each covers
		station, _, _ = painting.places(where, shared["CG"])
		out = values.copy()
		for edge, before, after in ford.changes(shared["LAYOUT"]):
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
	shared["fin"], shared["ROLLS"] = fin, ROLLS
	shared["main"]()


def stowed(posed, document):
	# The round as it lies in its tube, its fins folded: whether it fits, and whether the folding brings every tip in
	import numpy as np
	tips = sorted(n for n in document["joints"] if n.endswith("_tip"))
	shut, still = posed({"open": 0.0}), posed({"open": 1.0})
	everything = np.concatenate([p.reshape(-1, 3) for p in shut.values()]) * 1000
	room, wide = FACTS["whole"][NAME]["value"], 2 * np.hypot(everything[:, 1], everything[:, 2]).max()
	reach = lambda pose: np.array([np.hypot(*(pose[n].reshape(-1, 3)[:, 1:] * 1000).T).max() for n in tips])
	return [("fins that fold", len(ROLLS), len(tips), 0), (f"folded, it is {wide:.0f} mm across in a tube of {room:.0f}", 1, float(wide < room), 0),
		("folding brings each tip in", len(tips), int((reach(shut) < reach(still) - 25).sum()), 0)]


def sampled(triangles, steps=6):
	# Triangles (mm) as points spread over them
	import numpy as np
	spread = np.array([[a / steps, b / steps, 1 - (a + b) / steps] for a in range(steps + 1) for b in range(steps + 1 - a)])
	return np.einsum("sc,tcx->tsx", spread, triangles.reshape(-1, 3, 3)).reshape(-1, 3)


def joints(glb):
	# The paints that change under a joint's line, whose edge the type 45's check leaves out: the body's colour 7 mm to either side,
	# the middle one round it, is that side's paint and not the other's
	import io
	import numpy as np
	from PIL import Image
	merging = load(TOOLS / "j15t/missiles/merge.py", "merging")
	document, data = merging.read(glb)
	if not document.get("images"):
		return []      # a draft has no sheet
	pieces = []
	for _, material, corners in merging.pieces({**document, "nodes": [n for n in document["nodes"] if n["name"] == "body"]}, data, set()):
		given = document["materials"][material].get("pbrMetallicRoughness", {}).get("baseColorTexture")
		if given is not None:
			source = document["textures"][given["index"]]["source"]
			pieces.append(np.concatenate([corners[0].astype(float) * 1000, corners[2].astype(float)], axis=2))
	view = document["bufferViews"][document["images"][source]["bufferView"]]
	start = view.get("byteOffset", 0)
	image = np.asarray(Image.open(io.BytesIO(data[start : start + view["byteLength"]])).convert("RGB"), float)
	corners = np.concatenate(pieces)
	nose, tall, wide = corners[..., 0].max(), *image.shape[:2]

	def tone(station):
		# where the plane at a station crosses each face of the skin, the bore's wall inside it left out
		sides = nose - corners[..., 0] - station
		crossed = corners[(sides.min(1) < 0) & (sides.max(1) > 0)]
		found = []
		for face, side in zip(crossed, nose - crossed[..., 0] - station):
			ends = [face[i] + (face[j] - face[i]) * side[i] / (side[i] - side[j]) for i, j in ((0, 1), (1, 2), (2, 0)) if side[i] * side[j] < 0]
			if len(ends) == 2 and np.hypot(*np.mean(ends, axis=0)[1:3]) > 55:
				u, v = np.mean(ends, axis=0)[3:5] % 1
				found.append(image[min(int(v * tall), tall - 1), min(int(u * wide), wide - 1)])
		return np.median(found, axis=0) if found else np.full(3, math.nan)

	marks, looks = LAYOUT["markings"]["value"], {"paint": LAYOUT["paint"]["value"], **LAYOUT["finishes"]["value"]}
	rows = []
	for edge, before, after in ford.changes({"profile": LAYOUT["profile"]["value"], "bands": LAYOUT["bands"]["value"]}):
		if min(abs(s - edge) for s in marks["seams"]) >= 6:
			continue
		for name, other, station in ((before, after, edge - 7), (after, before, edge + 7)):
			seen = tone(station)
			rows.append((f"{name} at {station}, beside {other}", 1, float(np.abs(seen - looks[name]).sum() < np.abs(seen - looks[other]).sum() / 3), 0))
	return rows or [("the paints that meet at a joint", 1, math.nan, 0)]


def check(glb, points):
	# The round as built, before merging: the cited sizes by the shared missiles' check, each fin where the facts place it, its folded
	# half clear of the body and of what stands on it, the canards turning as one, each fitting where the facts lay it, and its
	# bands' edges by the type 45's missiles' check
	import numpy as np
	verify = ford.reader()
	shared = load(TOOLS / "missiles/check.py", "shared_check")
	shared.FACTS = ford.converted(NAME)
	pose = shared.verify.pose
	shared.verify.pose = lambda joints, drives: pose(joints, {"open": 1.0, **drives})      # its sizes are of a round with its fins open
	results = shared.measure(NAME, glb, points)
	rows = [(r["fact"] + ": " + r["what"], r["expected"] * 25.4, r["measured"] * 25.4, r["tolerance"] * 25.4) for r in results]
	document, model = json.loads(Path(points).read_text()), verify.Model(glb)
	posed = lambda drives: model.parts(verify.pose(document["joints"], drives))
	parts, shut, nose = posed({"open": 1.0}), posed({"open": 0.0}), document["points"]["nose"][0] * 1000
	skin = np.array(LAYOUT["profile"]["value"], float)
	fittings = sampled(parts["fittings"] * 1000, 10)
	for kind, word in KINDS:
		given = LAYOUT[kind]["value"]
		outline, fold = given["outline"], given["fold"]
		for which, roll in given["rolls"].items():
			found = [parts[n].reshape(-1, 3) for n in parts if n in (word + which, f"{word}{which}_tip")]
			p = np.concatenate(found) * 1000 if found else np.full((1, 3), math.nan)
			reach = np.hypot(p[:, 1], p[:, 2])
			tip = p[reach > reach.max() - 6]
			ends = [s for s, _ in outline] + [ring[0] for part in given["parts"] for ring in part.get("loft", [])]
			rows += [(f"{word}{which}: how far its tip reaches", max(r for _, r in outline), reach.max(), 2), (f"{word}{which}: its foremost", min(ends), nose - p[:, 0].max(), 3), (f"{word}{which}: its aftmost", max(ends), nose - p[:, 0].min(), 3),
				(f"{word}{which}: its tip's front corner", min(s for s, r in outline if r == max(q for _, q in outline)), nose - tip[:, 0].max(), 8),
				(f"{word}{which}: its roll, degrees", roll, math.degrees(math.atan2(tip[:, 2].mean(), tip[:, 1].mean())) % 360, 1)]
			# its folded half, but for its knuckles, against the skin at the same stations and against the fittings
			t = sampled(shut[f"{word}{which}_tip"] * 1000)
			a = math.radians(roll)
			t = t[np.hypot(t[:, 1] - fold["radius"] * math.cos(a), t[:, 2] - fold["radius"] * math.sin(a)) > fold["barrel"] + 3]
			clear = np.hypot(t[:, 1], t[:, 2]) - np.interp(nose - t[:, 0], skin[:, 0], skin[:, 1])
			rows.append((f"{word}{which}: folded, 1.5 mm or more off the skin ({clear.min():.1f})", 1, float(clear.min() >= 1.5), 0))
			near = fittings[(fittings[:, 0] > t[:, 0].min() - 10) & (fittings[:, 0] < t[:, 0].max() + 10)]
			gap = min((np.linalg.norm(near - q, axis=1).min() for q in t[::3]), default=math.inf) if len(near) else math.inf
			rows.append((f"{word}{which}: folded, 4 mm or more off the fittings ({gap:.0f})", 1, float(gap >= 4), 0))
	# steered, the pair leans one way: both front edges to the same side of the plane they lie in
	turned = posed({"open": 1.0, "control": 0.3})
	lean = [np.sign(p[p[:, 0] > np.quantile(p[:, 0], 0.9)][:, 1].mean()) for p in (turned[f"canard_{w}_tip"].reshape(-1, 3) for w in LAYOUT["canards"]["value"]["rolls"])]
	rows.append(("the canards steered lean the same way", 1, float(abs(sum(lean)) == 2), 0))
	# each fitting: at each of its rolls its outermost reach, and how far along it runs. What stands between two others is read over
	# its middle half, and a rod's foot, whose top is in the rod, by where it runs between the skin and the rod
	along, off, turn = nose - fittings[:, 0], np.hypot(fittings[:, 1], fittings[:, 2]), np.degrees(np.arctan2(fittings[:, 2], fittings[:, 1]))
	for spec in map(ford.shaped, LAYOUT["fittings"]["value"]):
		if "outline" in spec:
			half, ends, top = max(t for _, t in spec["outline"]), [s for s, _ in spec["outline"]], FACTS[NAME]["diameter"]["value"] / 2 + spec["height"]
		else:
			half, ends, top = 1.5, [s for s, _ in spec["loft"]], max(h for s, ring in spec["loft"] for _, h in ring)
		inset = -0.5 if "outline" in spec else (max(ends) - min(ends)) / 4
		for roll in spec["rolls"]:
			beside = np.abs((turn - roll + 180) % 360 - 180)
			if spec["name"] == "rod_foot":
				at = (beside < 6) & (off > 61.5) & (off < 67) & (along > 50) & (along < 220)
				rows += [(f"rod_foot at {roll}: its {word}", end, pick(along[at]) if at.any() else math.nan, 2) for word, end, pick in (("front", min(ends), np.min), ("back", max(ends), np.max))]
				continue
			here = (beside < half) & (along > min(ends) + inset) & (along < max(ends) - inset) & (off > top - 12)
			rows.append((f"{spec['name']} at {roll}: how far off the axis", top, off[here].max() if here.any() else math.nan, 1.5 if "outline" not in spec else 0.3))
			if "outline" in spec:
				at = here & (off > top - 0.3)
				rows.append((f"{spec['name']} at {roll}: its length", max(ends) - min(ends), np.ptp(along[at]) if at.any() else math.nan, 0.5))
	rows += stowed(posed, document)
	edges = load(TOOLS / "type45/missiles/round.py", "edges")
	edges.converted = ford.converted
	rows += edges.banded(NAME, glb) + joints(glb)
	missing = shared.unaccounted(NAME, results)
	for fact in missing:
		print(f"FAIL  {fact}: neither measured nor exempt")
	return ford.told(rows) + len(missing)


def whole(glb, points):
	# The round as it ships: its overall size, one node for what never moves, its joints all there, and how it stows
	import numpy as np
	verify = ford.reader()
	document, model = json.loads(Path(points).read_text()), verify.Model(glb)
	posed = lambda drives: model.parts(verify.pose(document["joints"], drives))
	parts, given, length = posed({"open": 1.0}), document["points"], FACTS[NAME]["length"]["value"]
	every = np.concatenate([p.reshape(-1, 3) for p in parts.values()]) * 1000
	return ford.told([("nose to tail", length, np.ptp(every[:, 0]), 2), ("the points file's nose on it", every[:, 0].max(), given["nose"][0] * 1000, 1), ("the points file's exit on it", every[:, 0].min(), given["exit"][0] * 1000, 1),
		("its length in the points file", length, given["length"] * 1000, 0.1), ("parts that no joint moves", 1, len([n for n in parts if n not in document["joints"]]), 0), ("joints with no part", 0, len(set(document["joints"]) - set(parts)), 0),
		*stowed(posed, document)])


def make(folder, options):
	folder.mkdir(parents=True, exist_ok=True)
	facts, glb, points, out = folder / f"{NAME}-part-facts.json", folder / f"{NAME}-part.glb", folder / f"{NAME}-part.json", folder / f"{NAME}.glb"
	for old in (glb, points, out, out.with_suffix(".json")):
		old.unlink(missing_ok=True)
	failures = ford.ledger()
	facts.write_text(json.dumps(ford.converted(NAME), indent="\t") + "\n")
	with open(folder / f"{NAME}-build.txt", "w") as log:
		run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", __file__, "--", NAME, glb, points, "--facts", facts, *options], stdout=log, stderr=log)
	if run.returncode:
		print((folder / f"{NAME}-build.txt").read_text()[-3000:])
		raise SystemExit("not built")
	print("== as built")
	failures += check(glb, points)
	ford.merge(glb, points, out)
	out.with_suffix(".json").write_text(points.read_text())
	print("== as it ships")
	failures += whole(out, out.with_suffix(".json"))
	print(f"{failures} failed")
	return failures


if __name__ == "__main__":
	if "--" in sys.argv:
		build()
	else:
		mode, *rest = sys.argv[1:]
		sys.exit(1 if {"make": lambda: make(Path(rest[0]).resolve(), rest[1:]), "check": lambda: check(*rest), "whole": lambda: whole(*rest), "ledger": ford.ledger}[mode]() else 0)
