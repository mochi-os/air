# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burkes' Standard Missile 2 (facts.json), built as the Ford's missiles are (../../ford/missiles/round.py, whose steps
# read these facts here), with what is this round's own: ridges that change along the body (its wings' feet and the strakes
# behind them), the fairing of its infrared seeker, what its folding fins carry, and marks given by how far round the body they lie.
#
# usage: python3 round.py make FOLDER [--draft] [--cache DIR]      built, checked and merged, as FOLDER/sm2.glb with its .json
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- sm2 OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check sm2 MODEL.glb POINTS.json       as built, before what never moves is merged
#        python3 -I round.py whole sm2 MODEL.glb POINTS.json       as it ships
#        python3 -I round.py ledger                                the guesses in facts.json against GUESSES
import importlib.util, json, math, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
NAME = "sm2"

# What facts.json guesses, by entry
GUESSES = {
	"whole": {NAME: "its canister's walls"},
	"wear": {"": "as the J-15T's missiles"},
	NAME: {"gravity": "from where its motor lies", "wings": "the blades' thickness", "fins": "which way they fold and how far, and their thickness", "nozzle": "how deep it runs and narrows", "mount": "nothing hangs it",
		"finishes": "by eye", "surface": "by eye", "fittings": "how wide the seeker's fairing is and how its sides curve, and that the channel runs along its top only",
		"markings": "that the sides no photo shows carry the same, and what the smaller lettering says"},
}


def load(path, name):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


ford = load(HERE.parents[1] / "ford/missiles/round.py", "ford_missiles")
plain, measured, loaded = ford.shaped, ford.check, ford.load


def reading(path, name=None):
	# The Ford's loader, but the type 45's check of the bands' edges is told where one of them is broken
	module = loaded(path, name) if name else loaded(path)
	if Path(path) == HERE.parents[1] / "type45/missiles/round.py":
		edges = module.banded
		module.banded = lambda *given: edges(*given, breaks=FACTS["whole"]["breaks"]["value"])
	return module


def rounded(half, foot, top, square, steps=9):
	# Half of a fairing's section, from its foot to the middle of its top: an ellipse at a `square` of 2, nearer a box as it grows
	turn = lambda k: math.pi / 2 * k / (steps - 1)
	return [[half, foot - 12]] + [[half * math.cos(turn(k)) ** (2 / square), foot + (top - foot) * math.sin(turn(k)) ** (2 / square)] for k in range(steps)]


def shaped(spec):
	# The Ford's shapes, and three more: a ridge, given by half its section at stations along the body (how far to its side and how far
	# off the axis each corner is), the other half its mirror image; a fairing, by its half width, foot, top and squareness; and a sheet
	# on a fin's face, from how far off the axis to how far at each station
	spec = dict(spec)
	if "fairing" in spec:
		spec["ridge"] = [[s, rounded(*given)] for s, *given in spec.pop("fairing")]
	if "ridge" in spec:
		spec["loft"] = [[s, [[round(-a, 4), round(r, 4)] for a, r in half] + [[round(a, 4), round(r, 4)] for a, r in reversed(half)]] for s, half in spec.pop("ridge")]
	if "sheet" in spec:
		near, far = spec.pop("across")
		spec["loft"] = [[s, [[near, low], [near, high], [far, high], [far, low]]] for s, low, high in spec.pop("sheet")]
	return plain(spec)


def studded(fittings):
	# A row of screw heads on both sides of a ridge, each a small sheet on its face
	for one in [f for f in fittings if "studs" in f]:
		fittings.remove(one)
		(first, pitch, count), height, r, (near, far) = one.pop("studs"), one.pop("height"), one.pop("radius"), one.pop("sides")
		for k in range(count):
			for side in (1, -1):
				s = first + pitch * k
				fittings.append({**one, "sheet": [[s - r, height - 0.4 * r, height + 0.4 * r], [s - 0.4 * r, height - r, height + r], [s + 0.4 * r, height - r, height + r], [s + r, height - 0.4 * r, height + 0.4 * r]], "across": [side * near, side * far]})


def laid(layout):
	# Marks given by the rolls they lie between, at each turn `at` round the body, as the shared build's stencils on whichever side each
	# lies nearer, their arcs measured from its middle. Lettering that `reads` round the body runs back toward the smaller roll, its
	# tops aft; `dots` are screws, each a station and a roll
	marks, profile, finishes = layout["markings"]["value"], layout["profile"]["value"], {**layout["finishes"]["value"], "paint": layout["paint"]["value"]}
	given = []
	for mark in marks.pop("round"):
		if "dots" in mark:
			r = mark.pop("radius")
			for s, roll in mark.pop("dots"):
				half = math.degrees(r / ford.radius_at(profile, s))
				given.append({**mark, "station": [s - r, s + r], "rolls": [roll - half, roll + half], "kind": "disc", "opacity": 0.8})
		else:
			given.append(mark)
	for mark in given:
		(first, last), (low, high) = mark["station"], mark.pop("rolls")
		reads, radius = mark.pop("reads", None), ford.radius_at(profile, (first + last) / 2)
		for side in ("fill", "colour"):
			if side in mark:
				mark[side] = finishes[mark[side]]
		for turn in mark.pop("at", [0]):
			left = ((low + high) / 2 + turn) % 360 > 180
			middle = ((low + high) / 2 + turn) % 360 - (270 if left else 90)
			half = (high - low) / 2
			arc = [math.radians(a) * radius for a in ((middle - half, middle + half) if left else (-middle - half, -middle + half))]
			marks["stencils"].append({**mark, **({"upward": True, "downward": left} if reads else {}), "sides": ["left" if left else "right"], "arc": arc})


def turned(triangles, roll):
	# Triangles as the build gives them (mm, x forward, y up, z right) laid with a roll upward: forward, toward the larger roll, out
	a = math.radians(roll)
	x, y, z = triangles[..., 0], triangles[..., 1], triangles[..., 2]
	return x, z * math.cos(a) - y * math.sin(a), y * math.cos(a) + z * math.sin(a)


def met(u, v, w, point):
	# What a line square to u and v meets there of some triangles: w at each, the triangles met, and where on each
	import numpy as np
	a, b, c, d = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0], v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
	size = a * d - b * c
	good = np.flatnonzero(np.abs(size) > 1e-6)
	s, t = point[0] - u[good, 0], point[1] - v[good, 0]
	one, two = (s * d[good] - b[good] * t) / size[good], (a[good] * t - s * c[good]) / size[good]
	inside = (one >= -1e-6) & (two >= -1e-6) & (one + two <= 1 + 1e-6)
	good, one, two = good[inside], one[inside], two[inside]
	return w[good, 0] + (w[good, 1] - w[good, 0]) * one + (w[good, 2] - w[good, 0]) * two, good, np.stack([1 - one - two, one, two], 1)


def fitted(still, whole, nose):
	# How far out what stands on the body reaches, and where the two faces of a tail fin or a strake lie
	rows, skin = [], FACTS[NAME]["diameter"]["value"] / 2
	for label, rolls, s, beside, wanted in FACTS["whole"]["fittings"]["value"]:
		for roll in rolls:
			u, v, w = turned(still, roll)
			rows.append((f"{label}, at {roll}: how far out", math.sqrt(skin ** 2 - beside ** 2) if wanted == skin else wanted, met(u, v, w, (nose - s, beside))[0].max(initial=-math.inf), 1.5))
	for label, s, out, low, high in FACTS["whole"]["faces"]["value"]:
		for roll in (45, 135, 225, 315):
			u, v, w = turned(whole, roll)
			near = (v.max(1) < 60) & (v.min(1) > -60) & (w.min(1) > 0)
			faces = met(u[near], w[near], v[near], (nose - s, out))[0]
			rows += [(f"{label}, at {roll}: its face toward the {side} roll", wanted, face, 0.8) for side, wanted, face in (("smaller", low, faces.min(initial=math.inf)), ("larger", high, faces.max(initial=-math.inf)))]
	return rows


def painted(name, glb):
	# The colours and the lettering, read off the model's own sheet where a line in toward the axis meets the body
	import ast, io, re
	import numpy as np
	from PIL import Image
	merging = load(HERE.parents[1] / "j15t/missiles/merge.py", "merging")
	document, data = merging.read(glb)
	if not document.get("images"):
		print("      a draft has no sheet: its colours are not read")
		return []
	places, sheet, source = [], [], None
	for _, material, corners in merging.pieces({**document, "nodes": [n for n in document["nodes"] if n["name"] == "body"]}, data, set()):
		given = document["materials"][material].get("pbrMetallicRoughness", {}).get("baseColorTexture")
		if given is not None:
			source = document["textures"][given["index"]]["source"]
			places.append(corners[0].astype(float) * 1000)
			sheet.append(corners[2].astype(float))
	places, sheet = np.concatenate(places), np.concatenate(sheet)
	view = document["bufferViews"][document["images"][source]["bufferView"]]
	start = view.get("byteOffset", 0)
	image = np.asarray(Image.open(io.BytesIO(data[start : start + view["byteLength"]])).convert("RGB"), float)
	tall, wide, _ = image.shape
	nose = places[..., 0].max()

	def colour(s, roll):
		u, v, w = turned(places, roll)
		near = (u.min(1) <= nose - s) & (u.max(1) >= nose - s) & (w.min(1) > 0)
		out, which, share = met(u[near], v[near], w[near], (nose - s, 0))
		if not len(out):
			return np.full(3, math.nan)
		k = out.argmax()
		x, y = (sheet[near][which[k]] * share[k][:, None]).sum(0)
		return image[min(int(y * tall), tall - 1), min(int(x * wide), wide - 1)]

	layout, rows = FACTS["layout"][name], []
	shared = ast.literal_eval(re.search(r"^COLOURS = (\{.*?\})", (HERE.parents[1] / "missiles/build.py").read_text(), re.M | re.S)[1])      # in linear light
	bands = {k: [255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055) for c in shared[k][:3]] for k in ("explosive", "propellant")}
	paints = {**layout["finishes"]["value"], **bands, "paint": layout["paint"]["value"], "radome": layout["radome"]["value"]["colour"]}
	for finish, s, rolls in FACTS["whole"]["colours"]["value"]:
		for roll in rolls:
			patch = np.median([colour(s + a, roll + b / 3) for a in (-3, 0, 3) for b in (-3, 0, 3)], 0)
			rows.append((f"{finish} at {s}, {roll}: how far its colour is off, of 255", 0, float(np.abs(patch - paints[finish]).max()), 14))
	for label, stations, rolls, least, most in FACTS["whole"]["lettering"]["value"]:
		read = np.array([[colour(s, roll).mean() for roll in np.linspace(*rolls, 90)] for s in np.linspace(*stations, 24)])
		share = float((read < 0.75 * np.nanpercentile(read, 90)).mean())
		rows.append((f"{label}: {share:.3f} of it dark, {least} to {most}", 1, float(least <= share <= most), 0))
	return rows


def check(name, glb, points):
	# As the Ford's; what stands on the body and on the fins, and the paint; and the seeker's fairing: where a cut across the round at
	# each station the photo reads puts its ridge, and that the other side there is the body alone
	import numpy as np
	failures = measured(name, glb, points)
	document, model = json.loads(Path(points).read_text()), ford.reader().Model(glb)
	parts = {n: p.reshape(-1, 3, 3) * 1000 for n, p in model.parts(ford.reader().pose(document["joints"], {"open": 1.0})).items()}
	fixed = {n: p for n, p in parts.items() if n not in document["joints"]}
	still, nose = np.concatenate([p for n, p in fixed.items() if "wing" not in n]), document["points"]["nose"][0] * 1000
	rows = fitted(np.concatenate(list(fixed.values())), np.concatenate(list(parts.values())), nose) + painted(name, glb)
	for s, wanted in FACTS["whole"]["fairing"]["value"]:
		station = nose - still[..., 0]
		found = []
		for a, b in ((0, 1), (1, 2), (2, 0)):
			over = (station[:, a] - s) * (station[:, b] - s) < 0
			share = ((s - station[over, a]) / (station[over, b] - station[over, a]))[:, None]
			found.append(still[over, a] + (still[over, b] - still[over, a]) * share)
		across = np.concatenate(found)[:, 2]
		rows += [(f"the seeker's fairing at {s}: how far off the axis", wanted, across.max(initial=math.nan if not len(across) else -math.inf), 3), (f"the other side at {s}: the body alone", ford.radius_at(FACTS["layout"][name]["profile"]["value"], s), -across.min(initial=math.inf), 1.5)]
	return failures + ford.told(rows)


studded(FACTS["layout"][NAME]["fittings"]["value"])
laid(FACTS["layout"][NAME])
ford.FACTS, ford.ROUNDS, ford.GUESSES, ford.shaped, ford.check, ford.load = FACTS, (NAME,), GUESSES, shaped, check, reading

if __name__ == "__main__":
	if "--" in sys.argv:
		ford.build()
	else:
		mode, *rest = sys.argv[1:]
		ford.__file__ = __file__      # the file its make() hands Blender
		sys.exit(1 if {"make": lambda: ford.make(Path(rest[0]).resolve(), rest[1:]), "check": lambda: check(*rest), "whole": lambda: ford.whole(*rest), "ledger": ford.ledger}[mode]() else 0)
