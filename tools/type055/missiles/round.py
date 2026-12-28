# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Type 055's HHQ-9 (facts.json), built as the Ford's missiles are (../../ford/missiles/round.py, whose steps read these facts
# here), with two things of its own: marks repeated in each quarter of a body that widens along its length, and vanes in the motor's
# jet, a second set of fins that the shared build knows as wings and the finished round calls vanes. The drive `control` turns both.
#
# usage: python3 round.py make FOLDER [--draft] [--cache DIR]      built, checked and merged, as FOLDER/hhq9.glb with its .json
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- hhq9 OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check hhq9 MODEL.glb POINTS.json      as built, before what never moves is merged
#        python3 -I round.py whole hhq9 MODEL.glb POINTS.json      as it ships
#        python3 -I round.py ledger                                the guesses in facts.json against GUESSES
import importlib.util, json, math, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
NAME = "hhq9"
STRAY = 0.28      # mm a band's painted edge may stray: the share of its sheet's texel, 2.1 mm, that the Evolved Sea Sparrow's 0.2 mm is of its 1.5

# What facts.json guesses, by entry
GUESSES = {
	"whole": {NAME: "her canister's walls"},
	"wear": {"": "as the J-15T's missiles"},
	NAME: {"gravity": "from where its motor lies", "wings": "that the jet's vanes turn with the fins", "fins": "how sharp their front edge is", "nozzle": "how deep it runs and narrows", "mount": "nothing hangs it",
		"paint": "how much more sky her walls see than it does", "finishes": "by eye", "surface": "by eye", "fittings": "what works the vanes, and the shape of the box on the body", "markings": "that each quarter carries the same, and the screws"},
}


def load(path, name):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


ford = load(HERE.parents[1] / "ford/missiles/round.py", "ford_missiles")


def quartered(layout):
	# Marks given once for a quarter, by their stations, how wide they are and how far round they stand from the middle between two
	# fins, as the shared build's stencils: arcs from the middle of the side each lies nearest
	marks, profile, finishes = layout["markings"]["value"], layout["profile"]["value"], layout["finishes"]["value"]
	for mark in marks.pop("quarters"):
		(first, last), half = mark["station"], mark["wide"] / 2
		radius = ford.radius_at(profile, (first + last) / 2)
		for quarter in range(4):
			roll = (90 * quarter + mark.get("turn", 0)) % 360
			left = roll > 180
			arc = math.radians(roll - 270 if left else 90 - roll) * radius
			marks["stencils"].append({"sides": ["left" if left else "right"], "station": [first, last], "arc": [arc - half, arc + half], "kind": "label", "line": 0.0, "fill": finishes[mark["fill"]]})


quartered(FACTS["layout"][NAME])
ford.FACTS, ford.ROUNDS, ford.GUESSES = FACTS, (NAME,), GUESSES
measured, merged, loaded = ford.whole, ford.merge, ford.load


def tools(path, name=None):
	# The Ford's loader, but the shared missiles' check reads this round's ends off the whole of it, its vanes reaching past the
	# body, and the type 45's check of the bands' edges holds them to STRAY
	module = loaded(path, name)
	if Path(path) == ford.TOOLS / "missiles/check.py":
		sizes = module.measure

		def measure(missile, glb, points):
			import numpy as np
			joints = json.loads(Path(points).read_text())["joints"]
			along = np.concatenate([p.reshape(-1, 3) for p in module.verify.Model(glb).parts(module.verify.pose(joints, {})).values()])[:, 0] / module.INCH
			return [{**row, **({"measured": round(float(np.ptp(along)), 3)} if row["fact"] == "length" else {"expected": round(float(along.min()), 3)} if row["fact"] == "exit" else {})}
				for row in sizes(missile, glb, points)]

		module.measure = measure
	if Path(path) == ford.TOOLS / "type45/missiles/round.py":
		edges = module.banded
		module.banded = lambda *given: [(what, wanted, found, STRAY if "strays" in what else slack) for what, wanted, found, slack in edges(*given)]
	return module


def merge(source, points, target):
	# The round merged, its vanes given their own name in the model and in the points file
	merged(source, points, target)
	document, data = load(ford.TOOLS / "j15t/missiles/merge.py", "merging").read(target)
	for kind in ("nodes", "meshes"):
		for one in document[kind]:
			one["name"] = one.get("name", "").replace("wing_", "vane_")
	ford.write(target, document, data)


def named(points):
	# The points file with the vanes' own name, and its exit at the motor's mouth, where the shared build gives the round's end
	document, end = json.loads(Path(points).read_text()), FACTS["layout"][NAME]["profile"]["value"][-1][0]
	document["points"]["exit"][0] = round(document["points"]["nose"][0] - end / 1000, 5)
	document["joints"] = dict(sorted((name.replace("wing_", "vane_"), joint) for name, joint in document["joints"].items()))
	Path(points).write_text(json.dumps(document, indent="\t") + "\n")


def whole(name, glb, points):
	# As the Ford's, and that each vane, from inside the mouth to its arm's end, stays clear however far it turns: of the motor's wall
	# and the ring round the mouth, and behind them of the works in its arm
	import numpy as np
	named(points)
	document = json.loads(Path(points).read_text())
	with tempfile.TemporaryDirectory() as folder:      # the Ford's reads the exit as the round's end
		(ends := Path(folder) / "ends.json").write_text(json.dumps({**document, "points": {**document["points"], "exit": [document["points"]["nose"][0] - document["points"]["length"], 0, 0]}}))
		failures = measured(name, glb, ends)
	verify = ford.reader()
	model = verify.Model(glb)
	nose = document["points"]["nose"][0] * 1000
	layout = FACTS["layout"][name]
	still = np.concatenate([p.reshape(-1, 3) for n, p in model.parts(verify.pose(document["joints"], {})).items() if n not in document["joints"]]) * 1000
	lip = nose - still[np.abs(np.hypot(still[:, 1], still[:, 2]) - layout["nozzle"]["value"]["exit"]) < 0.1, 0]
	rows = [("fins and vanes that turn", 8, len(document["joints"]), 0), ("the points file's exit at the motor's mouth", lip.max(initial=0), nose - document["points"]["exit"][0] * 1000, 1)]
	outline, mouth, boxes = layout["wings"]["value"]["outline"], layout["nozzle"]["value"], [f for f in layout["fittings"]["value"] if "box" in f and 45 in f.get("rolls", [])]
	end = layout["profile"]["value"][-1][0]
	ring = max(s for f in layout["fittings"]["value"] if f["name"] == "rim" for s, _ in f["ring"])
	spread = np.array([[a / 8, b / 8, 1 - (a + b) / 8] for a in range(9) for b in range(9 - a)])
	for angle in (0.0, 0.35, -0.35):
		parts = model.parts(verify.pose(document["joints"], {"control": angle}))
		for which in sorted(n for n in parts if n.startswith("vane_")):
			p = np.einsum("sc,tcx->tsx", spread, parts[which].reshape(-1, 3, 3) * 1000).reshape(-1, 3)
			roll = math.radians(ford.ROLLS[which.removeprefix("vane_")])
			station, off = nose - p[:, 0], np.hypot(p[:, 1], p[:, 2])
			out, across = p[:, 1] * math.cos(roll) + p[:, 2] * math.sin(roll), p[:, 2] * math.cos(roll) - p[:, 1] * math.sin(roll)
			inside = station < ring
			wall = np.interp(station[inside], [end - mouth["depth"], end], [mouth["throat"], mouth["exit"]])
			hits = sum(int(((station > s0) & (station < s1) & (across > a0) & (across < a1) & (out > r0) & (out < r1)).sum()) for (s0, s1), (a0, a1), (r0, r1) in (f["box"] for f in boxes))
			rows += [(f"{which} turned {angle}: clear of the mouth's wall by 2 mm or more ({(wall - off[inside]).min():.1f})", 1, float((wall - off[inside]).min() >= 2), 0),
				(f"{which} turned {angle}: points of it inside its arm's parts", 0, hits, 0), (f"{which} turned {angle}: how near the axis it comes", min(r for _, r in outline), off.min(), 3)]
	return failures + ford.told(rows)


ford.whole, ford.merge, ford.load = whole, merge, tools

if __name__ == "__main__":
	if "--" in sys.argv:
		ford.build()
	else:
		mode, *rest = sys.argv[1:]
		ford.__file__ = __file__      # the file its make() hands Blender
		sys.exit(1 if {"make": lambda: ford.make(Path(rest[0]).resolve(), rest[1:]), "check": lambda: ford.check(*rest), "whole": lambda: whole(*rest), "ledger": ford.ledger}[mode]() else 0)
