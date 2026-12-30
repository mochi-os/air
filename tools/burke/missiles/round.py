# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Arleigh Burkes' Standard Missiles 2 and 6 (facts.json), built as the Ford's missiles are (../../ford/missiles/round.py, whose steps
# read these facts here), with what is these rounds' own: ridges that change along the body (their wings' feet and the strakes
# behind them), the fairing of the 2's infrared seeker, what their folding fins carry, the ridges and nozzles of the 6's booster,
# and marks given by how far round the body they lie. The 6 is built as its missile and its booster, then joined as Aster 30 is
# (../../type45/missiles/round.py).
#
# usage: python3 round.py make FOLDER [sm2|sm6] [--draft] [--cache DIR]      built, checked and merged, as FOLDER/sm2.glb and sm6.glb with their .json
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- sm2|sm6|booster OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check sm2|sm6|booster MODEL.glb POINTS.json       as built, before what never moves is merged
#        python3 -I round.py whole sm2|sm6 MODEL.glb POINTS.json       as it ships
#        python3 -I round.py ledger                                the guesses in facts.json against GUESSES
import importlib.util, json, math, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
FACTS = json.loads((HERE / "facts.json").read_text())
ROUNDS = ("sm2", "sm6", "booster")      # the Standard Missile 6 is built as two, joined
WIDE = 3.0      # mm: the thinnest line drawn on a sheet whose texel is 1.65 mm

# What facts.json guesses, by entry
GUESSES = {
	"whole": {"sm2": "its canister's walls", "sm6": "its canister's walls", "booster": "its canister's walls", "gravity": "from its stages' masses at their own guessed centres"},
	"wear": {"": "as the J-15T's missiles"},
	"sm2": {"gravity": "from where its motor lies", "wings": "the blades' thickness", "fins": "which way they fold and how far, and their thickness", "nozzle": "how deep it runs and narrows", "mount": "nothing hangs it",
		"finishes": "by eye", "surface": "by eye", "fittings": "how wide the seeker's fairing is and how its sides curve, and that the channel runs along its top only",
		"markings": "that the sides no photo shows carry the same, and what the smaller lettering says"},
	"sm6": {"gravity": "as the Standard Missile 2's", "wings": "the blades' thickness", "fins": "which way they fold and how far, their thickness, and how far the lock's tube stands out", "nozzle": "as the Standard Missile 2's", "mount": "nothing hangs it", "finishes": "by eye",
		"surface": "as the Standard Missile 2's", "fittings": "that the quarter no photo shows carries the same, and how thick the covers and lugs are", "markings": "the far side's windows, the motor's lettering and what the small labels say"},
	"booster": {"gravity": "the middle of its motor", "nozzle": "how deep the bay is", "mount": "nothing hangs it", "finishes": "by eye", "surface": "by eye",
		"fittings": "the clamp's pads on the far side, the nozzles' bores and the gear between them", "markings": "how many holes go round the skirt, and the lettering"},
}


def load(path, name):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


ford = load(HERE.parents[1] / "ford/missiles/round.py", "ford_missiles")
plain, measured, loaded = ford.shaped, ford.check, ford.load


def reading(path, name=None):
	# The Ford's loader, but the type 45's check of the bands' edges is told where one of them is broken, and how far a coarser sheet
	# lets one stray as it is read
	module = loaded(path, name) if name else loaded(path)
	if Path(path) == HERE.parents[1] / "type45/missiles/round.py":
		edges = module.banded
		own = lambda name, key, usual: FACTS["checks"][name].get(key, {"value": usual})["value"]
		module.banded = lambda name, *given: [(what, wanted, found, own(name, "edge", allowed) if "strays" in what else allowed)
			for what, wanted, found, allowed in edges(name, *given, breaks=own(name, "breaks", []))]
	return module


def rounded(half, foot, top, square, steps=9):
	# Half of a fairing's section, from its foot to the middle of its top: an ellipse at a `square` of 2, nearer a box as it grows
	turn = lambda k: math.pi / 2 * k / (steps - 1)
	return [[half, foot - 12]] + [[half * math.cos(turn(k)) ** (2 / square), foot + (top - foot) * math.sin(turn(k)) ** (2 / square)] for k in range(steps)]


def shaped(spec):
	# The Ford's shapes, and six more: a ridge, given by half its section at stations along the body (how far to its side and how far
	# off the axis each corner is), the other half its mirror image; a fairing, by its half width, foot, top and squareness; a sheet
	# on a fin's face, from how far off the axis to how far at each station; an oval tube through a fin, by its middle's place off the
	# axis, how far it stands out to either side and half its height; a peg standing square on a flat, at a place across it; and a
	# nozzle off the axis: its outside from the front to its mouth, then its bore back in, each a station and a radius
	spec = dict(spec)
	if "fairing" in spec:
		spec["ridge"] = [[s, rounded(*given)] for s, *given in spec.pop("fairing")]
	if "ridge" in spec:
		spec["loft"] = [[s, [[round(-a, 4), round(r, 4)] for a, r in half] + [[round(a, 4), round(r, 4)] for a, r in reversed(half)]] for s, half in spec.pop("ridge")]
	if "sheet" in spec:
		near, far = spec.pop("across")
		up, into = spec.pop("tuck", (0, 0))      # what carries on inside the part above it: so much further, and so much thinner a side
		tucked = lambda high: [[near + into, high + up], [far - into, high + up]] if up else []
		spec["loft"] = [[s, [[near, low], [near, high], *tucked(high), [far, high], [far, low]]] for s, low, high in spec.pop("sheet")]
	if "peg" in spec:
		peg = spec.pop("peg")
		turns = [(peg["centre"] - peg["radius"] * math.cos(math.pi * k / 10), max(0.05, peg["radius"] * math.sin(math.pi * k / 10))) for k in range(11)]
		spec["loft"] = [[round(s, 3), [[round(peg["across"] + a * wide, 3), h] for a, h in ((-1, peg["bottom"]), (-1, peg["top"]), (1, peg["top"]), (1, peg["bottom"]))]] for s, wide in turns]
	if "oval" in spec:
		spec["loft"] = [[s, [[round(thick * math.cos(math.tau * k / 20), 3), round(r + high * math.sin(math.tau * k / 20), 3)] for k in range(20)]] for s, r, thick, high in spec.pop("oval")]
	if "bell" in spec:
		bell = spec.pop("bell")
		spec["loft"] = [[s, ford.circle(r, bell["height"], sides=28)] for s, r in bell["outer"] + bell["inner"]]
	return plain(spec)


def ribbed(layout):
	# A flat-topped ridge laid along the body, over its shoulder too: `half` as wide at its top, `foot` at the skin, its sides hollow
	# between, and `proud` of the skin square to it: as high as a ball that size rolled along the skin reaches. Its front may be
	# rounded down over `lip` of its length
	profile = layout["profile"]["value"]
	for one in [f for f in layout["fittings"]["value"] if "rib" in f]:
		given = one.pop("rib")
		first, last, half, foot, proud = (given[k] for k in ("from", "to", "half", "foot", "proud"))
		one["ridge"], lip = [], given.get("lip", 0)
		rounding = {first + lip * k for k in (0.1, 0.25, 0.45, 0.7, 1, 1.4)} if lip else set()
		for s in sorted({first, last, *rounding, *(s for s, _ in profile if first < s < last)}):
			skin = ford.radius_at(profile, s)
			near = [s + proud * k / 40 for k in range(-39, 40)]
			high = max(ford.radius_at(profile, t) + math.sqrt(proud ** 2 - (t - s) ** 2) for t in near if profile[0][0] <= t <= profile[-1][0]) - skin
			if s < first + lip:
				high *= 0.3 + 0.7 * math.sqrt(1 - (1 - (s - first) / lip) ** 2)
			at = lambda a: math.sqrt(skin ** 2 - a ** 2)
			side = foot - half
			one["ridge"].append([s, [[foot, at(foot) - 10], [foot, at(foot) - 0.5], *([half + side * k, at(half + side * k) + high * up] for k, up in ((0.55, 0.1), (0.3, 0.32), (0.12, 0.62))), [half, at(half) + high * 0.9], [half - 1.5, at(half) + high]]])


def studded(fittings):
	# A row of screw heads on both sides of a ridge, each a small sheet on its face: the first, their pitch and how many, or each one's
	# station
	for one in [f for f in fittings if "studs" in f]:
		fittings.remove(one)
		given, height, r, (near, far) = one.pop("studs"), one.pop("height"), one.pop("radius"), one.pop("sides")
		for s in given if len(given) > 3 else [given[0] + given[1] * k for k in range(given[2])]:
			for side in (1, -1):
				fittings.append({**one, "sheet": [[s - r, height - 0.4 * r, height + 0.4 * r], [s - 0.4 * r, height - r, height + r], [s + 0.4 * r, height - r, height + r], [s + r, height - 0.4 * r, height + 0.4 * r]], "across": [side * near, side * far]})


def mixed(ground, ink, share):
	# The colour (sRGB, 0 to 255) of a ground a share of which is covered by ink, as the eye mixes the two from afar: in linear light
	there = lambda c: c / 255 / 12.92 if c <= 10.31 else ((c / 255 + 0.055) / 1.055) ** 2.4
	back = lambda c: 255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)
	return [round(back(there(g) * (1 - share) + there(i) * share)) for g, i in zip(ground, ink)]


def laid(layout):
	# Marks given by the rolls they lie between, at each turn `at` round the body, as the shared build's stencils on whichever side each
	# lies nearer, their arcs measured from its middle. Lettering that `reads` round the body runs back toward the smaller roll, its
	# tops aft; `dots` are screws, each a station and a roll. A line under WIDE across would be drawn as beads by texels as wide as it
	# is: one that names its `ground`, and any along a fin's `path`, is drawn that wide in as much paler a colour
	marks, profile, finishes = layout["markings"]["value"], layout["profile"]["value"], {**layout["finishes"]["value"], "paint": layout["paint"]["value"]}
	for plate in [p for p in marks.get("plates", []) if "places" in p]:      # a row of heads, each at its own station
		marks["plates"].remove(plate)
		half, across = plate.pop("width") / 2, plate.pop("across")
		marks["plates"] += [{**plate, "station": [s - half, s + half], "across": [across - half, across + half]} for s in plate.pop("places")]
	for plate in [p for p in marks.get("plates", []) if "path" in p]:      # a line drawn through places on a fin's faces
		marks["plates"].remove(plate)
		path, width = plate.pop("path"), plate.pop("width")
		if width < WIDE:
			plate["fill"], width = mixed(finishes["paint"], plate["fill"], width / WIDE), WIDE
		half = width / 2
		for a, b in (sorted(pair) for pair in zip(path, path[1:])):
			long, (s, r) = math.dist(a, b) / 2 + half, ((a[k] + b[k]) / 2 for k in (0, 1))
			marks["plates"].append({**plate, "station": [s - long, s + long], "across": [r - half, r + half], "turn": math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))})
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
		ground, wide = mark.pop("ground", None), math.radians(high - low) * radius
		if ground and wide < WIDE:
			mark["fill"], middle, half = mixed(finishes[ground], mark["fill"], wide / WIDE), (low + high) / 2, math.degrees(WIDE / 2 / radius)
			low, high = middle - half, middle + half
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


def fitted(name, still, whole, nose):
	# How far out what stands on the body reaches, and where the two faces of a tail fin or a strake lie
	rows, skin, given = [], FACTS[name]["diameter"]["value"] / 2, FACTS["checks"][name]
	for label, rolls, s, beside, wanted, *slack in given["fittings"]["value"]:      # `slack` where what lies beneath stands nearly as high
		for roll in rolls:
			u, v, w = turned(still, roll)
			rows.append((f"{label}, at {roll}: how far out", math.sqrt(skin ** 2 - beside ** 2) if wanted == skin else wanted, met(u, v, w, (nose - s, beside))[0].max(initial=-math.inf), *(slack or [1.5])))
	for label, s, out, low, high in given["faces"]["value"]:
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
	paints = {**layout["finishes"]["value"], **bands, "paint": layout["paint"]["value"], **({"radome": layout["radome"]["value"]["colour"]} if "radome" in layout else {})}
	for finish, s, rolls in FACTS["checks"][name]["colours"]["value"]:
		for roll in rolls:
			patch = np.median([colour(s + a, roll + b / 3) for a in (-3, 0, 3) for b in (-3, 0, 3)], 0)
			rows.append((f"{finish} at {s}, {roll}: how far its colour is off, of 255", 0, float(np.abs(patch - paints[finish]).max()), 14))
	for label, stations, rolls, least, most in FACTS["checks"][name]["lettering"]["value"]:
		read = np.array([[colour(s, roll).mean() for roll in np.linspace(*rolls, 90)] for s in np.linspace(*stations, 24)])
		share = float((read < 0.75 * np.nanpercentile(read, 90)).mean())
		rows.append((f"{label}: {share:.3f} of it dark, {least} to {most}", 1, float(least <= share <= most), 0))
	return rows


def check(name, glb, points):
	# As the Ford's; what stands on the body and on the fins, and the paint; and the Standard Missile 2's seeker's fairing: where a cut
	# across the round at each station the photo reads puts its ridge, and that the other side there is the body alone
	import numpy as np
	failures = measured(name, glb, points)
	document, model = json.loads(Path(points).read_text()), ford.reader().Model(glb)
	parts = {n: p.reshape(-1, 3, 3) * 1000 for n, p in model.parts(ford.reader().pose(document["joints"], {"open": 1.0})).items()}
	fixed = {n: p for n, p in parts.items() if n not in document["joints"]}
	still, nose = np.concatenate([p for n, p in fixed.items() if "wing" not in n]), document["points"]["nose"][0] * 1000
	rows = fitted(name, np.concatenate(list(fixed.values())), np.concatenate(list(parts.values())), nose) + painted(name, glb)
	for s, wanted in FACTS["checks"][name].get("fairing", {"value": []})["value"]:
		station = nose - still[..., 0]
		found = []
		for a, b in ((0, 1), (1, 2), (2, 0)):
			over = (station[:, a] - s) * (station[:, b] - s) < 0
			share = ((s - station[over, a]) / (station[over, b] - station[over, a]))[:, None]
			found.append(still[over, a] + (still[over, b] - still[over, a]) * share)
		across = np.concatenate(found)[:, 2]
		rows += [(f"the seeker's fairing at {s}: how far off the axis", wanted, across.max(initial=math.nan if not len(across) else -math.inf), 3), (f"the other side at {s}: the body alone", ford.radius_at(FACTS["layout"][name]["profile"]["value"], s), -across.min(initial=math.inf), 1.5)]
	return failures + ford.told(rows)


def boosted(glb, points):
	# The Standard Missile 6 as it ships: its size, its two stages meeting, the booster drawn away clear, and its nozzles' mouths
	import numpy as np
	document, model = json.loads(Path(points).read_text()), ford.reader().Model(glb)
	posed = lambda drives: model.parts(ford.reader().pose(document["joints"], {"open": 1.0, **drives}))
	parts, away, given, booster = posed({}), posed({"part": 1.0}), document["points"], document["booster"]
	flat = lambda some: np.concatenate([p.reshape(-1, 3) for p in some]) * 1000
	every, boost, front = flat(parts.values()), flat([parts["booster"]]), flat(p for n, p in parts.items() if n != "booster")
	length, joint = (FACTS["whole"][k]["value"] for k in ("length", "joint"))
	rows = [("nose to nozzles", length, np.ptp(every[:, 0]), 2), ("its length in the points file", length, given["length"] * 1000, 0.1), ("the points file's nose on it", every[:, 0].max(), given["nose"][0] * 1000, 1),
		("the points file's exit on it", every[:, 0].min(), given["exit"][0] * 1000, 1), ("where the booster begins, aft of the nose", joint, every[:, 0].max() - boost[:, 0].max(), 1), ("where the points file parts them", boost[:, 0].max(), booster["nose"][0] * 1000, 1),
		("the missile's own end, aft of the nose", FACTS["sm6"]["length"]["value"], every[:, 0].max() - front[:, 0].min(), 2), ("the missile's own exit in the points file", front[:, 0].min(), document["terminal"]["exit"][0] * 1000, 1),
		("drawn away, the booster is clear of the missile", 1, float(flat([away["booster"]])[:, 0].max() < front[:, 0].min() - 1000), 0),
		("parts that no joint moves", 1, len([n for n in parts if n not in document["joints"]]), 0), ("joints with no part", 0, len(set(document["joints"]) - set(parts)), 0),
		("the stages' centres balance about the origin, kg m", 0, sum(FACTS[p]["weight"]["value"] * document[k]["gravity"][0] for p, k in (("sm6", "terminal"), ("booster", "booster"))), 5), ("nozzles", 4, len(booster["exits"]), 0)]
	for k, (x, y, z) in enumerate(booster["exits"]):
		at = boost[np.abs(boost[:, 0] - x * 1000) < 1]
		off = np.hypot(at[:, 1] - y * 1000, at[:, 2] - z * 1000)
		off = off[off < 90]
		rows += [(f"nozzle {k}'s mouth, mm across", 146.6, 2 * off.max(initial=math.nan if not len(off) else 0), 2), (f"nozzle {k} in line with a ridge", 0, min(abs(math.degrees(math.atan2(z, y)) % 360 - r) for r in ford.ROLLS.values()), 0.5)]
	return ford.told(rows + ford.stowed("sm6", posed, document))


def make(folder, options):
	# The rounds named, or both. The Standard Missile 6's missile and booster are built and checked apart, as sm6-missile and booster,
	# then joined as HMS Defender's Aster 30 is, keeping the sizes its distant stage was measured to stand in below (stages)
	chosen = [n for n in ("sm2", "sm6") if n in options] or ["sm2", "sm6"]
	failures = ford.make(folder, [n for n in ROUNDS if n in chosen or n == "booster" and "sm6" in chosen] + [o for o in options if o not in ROUNDS])
	if "sm6" in chosen:
		for end in (".glb", ".json"):
			(folder / f"sm6{end}").replace(folder / f"sm6-missile{end}")
		type45 = loaded(HERE.parents[1] / "type45/missiles/round.py", "type45_missiles")
		type45.FACTS = FACTS
		type45.join(*((folder / f"{n}.glb", folder / f"{n}.json") for n in ("sm6-missile", "booster")), folder / "sm6.glb", folder / "sm6.json", "sm6")
		shipped = HERE.parents[2] / "web/src/assets/sm6.json"
		stages = json.loads(shipped.read_text()).get("stages") if shipped.exists() else None
		if stages:
			(folder / "sm6.json").write_text(json.dumps({**json.loads((folder / "sm6.json").read_text()), "stages": stages}, indent="\t") + "\n")
		print("== sm6, joined")
		failures += boosted(folder / "sm6.glb", folder / "sm6.json")
		print(f"{failures} failed")
	return failures


for name in ROUNDS:
	ribbed(FACTS["layout"][name])
	studded(FACTS["layout"][name]["fittings"]["value"])
	laid(FACTS["layout"][name])
ford.FACTS, ford.ROUNDS, ford.GUESSES, ford.shaped, ford.check, ford.load = FACTS, ROUNDS, GUESSES, shaped, check, reading

if __name__ == "__main__":
	if "--" in sys.argv:
		ford.build()
	else:
		mode, *rest = sys.argv[1:]
		ford.__file__ = __file__      # the file its make() hands Blender
		sys.exit(1 if {"make": lambda: make(Path(rest[0]).resolve(), rest[1:]), "check": lambda: check(*rest), "whole": lambda: boosted(*rest[1:]) if rest[0] == "sm6" else ford.whole(*rest), "ledger": ford.ledger}[mode]() else 0)
