# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# HMS Defender's missiles (facts.json): Aster 30 and Sea Ceptor, built by the shared missile build (../../missiles/build.py),
# with what a round fired from a tube has beside: fins whose outer halves fold (the drive `open`, 0 folded to 1 open, the model
# resting open), and for Aster a booster, built as a round of its own and joined on behind as the node `booster`, which the drive
# `part` draws away aft.
#
# usage: python3 round.py make FOLDER [--draft] [--cache DIR]      both rounds, checked, as FOLDER/aster30.glb and ceptor.glb with their .json
#        python3 round.py facts NAME OUT.json                      one part's facts in the shared build's inches
#        blender -b --factory-startup --python-exit-code 1 -P round.py -- NAME OUT.glb OUT.json --facts FACTS.json [--draft] [--cache DIR]
#        python3 -I round.py check NAME MODEL.glb POINTS.json      one part as built, before it is merged
#        python3 -I round.py whole NAME MODEL.glb POINTS.json      a round as it ships
#        python3 -I round.py ledger                                the guesses in facts.json against GUESSES
import importlib.util, json, math, struct, subprocess, sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TOOLS = HERE.parents[1]
FACTS = json.loads((HERE / "facts.json").read_text())
PARTS = ("aster30", "booster", "ceptor")
SLIDE = 6.0      # metres the drive `part` draws the booster aft, clear of the terminal stage

# What facts.json guesses, by part and entry
GUESSES = {
	"whole": {"gravity": "from the stages' cited masses at their guessed centres", "cell": "the launch tube's walls", "tube": "how closely the packing fills it"},
	"wear": {"": "as the J-15T's missiles"},
	"aster30": {"gravity": "near the side nozzles in the strakes", "profile": "its end's rounding", "radome": "its white", "wings": "their thickness", "fins": "their thickness, their shaft and where it stands",
		"nozzle": "all of it", "mount": "nothing hangs it", "finishes": "by eye", "surface": "by eye", "fittings": "the covers' section", "markings": "how many screws go round"},
	"booster": {"gravity": "the middle of its motor", "fins": "which way they fold, how far, their hinges and thickness", "nozzle": "the bay's depth", "mount": "nothing hangs it", "finishes": "by eye",
		"surface": "by eye", "fittings": "the gear between the nozzles", "markings": "how many holes, slots and screws go round"},
	"ceptor": {"gravity": "the small crossed ring", "fins": "which way they fold, how far, and their thickness", "nozzle": "all of it", "mount": "nothing hangs it", "finishes": "by eye", "surface": "by eye",
		"fittings": "the thrusters' covers' height", "markings": "that the unseen side wears the same"},
}


def load(path, name=None):
	spec = importlib.util.spec_from_file_location(name or path.stem + "_" + path.parent.name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def circle(radius, height, sides=32, across=0):
	return [[round(across + radius * math.sin(2 * math.pi * k / sides), 4), round(height + radius * math.cos(2 * math.pi * k / sides), 4)] for k in range(sides)]


def pipe(spec):
	# A round bar, hose or cylinder, by its middle and its radius at each station
	return {**{k: v for k, v in spec.items() if k != "pipe"}, "loft": [[s, circle(r, h, 14, a)] for s, a, h, r in spec["pipe"]]}


def bell(spec):
	# A nozzle standing off the axis: its outside from the front to its mouth, then back down its bore, a cup with a floor
	given = dict(spec.pop("bell"))
	outer, wall, height = given["outer"], given["wall"], given["height"]
	inner = [[s, r - wall] for s, r in reversed(outer)]
	inner[-1][0] += wall
	return {**spec, "loft": [[s, circle(r, height)] for s, r in outer + inner]}


def converted(name):
	# One part's facts as the shared build reads them, by the J-15T's missiles' own conversion
	metric = load(TOOLS / "j15t/missiles/convert.py")
	metric.PLAIN |= {"caps", "turn", "head"}
	layout = json.loads(json.dumps(FACTS["layout"][name]))
	layout["fittings"]["value"] = [bell(f) if "bell" in f else pipe(f) if "pipe" in f else f for f in layout["fittings"]["value"]]
	return metric.converted({"about": FACTS["about"], name: FACTS[name], "layout": {"wear": FACTS["layout"]["wear"], name: layout}})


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
	# The shared build run whole, its fins given their folds on the way, its bands' edges shared out, and two marks it does not know
	import numpy as np
	source = (TOOLS / "missiles/build.py").read_text()
	assert source.endswith("\nmain()\n"), "the shared build no longer ends by calling main()"
	shared = {"__name__": "shared", "__file__": str(TOOLS / "missiles/build.py")}
	for old in ('"JPEG", quality=90', '"JPEG", quality=92'):      # saved as coarsely as that, a band's edge rings
		assert source.count(old) == 1, f"the shared build no longer saves a sheet by {old}"
		source = source.replace(old, '"JPEG", quality=98')
	exec(compile(source[: -len("main()\n")], shared["__file__"], "exec"), shared)
	point, node, plain, painting, wedge = shared["point"], shared["node"], shared["fin"], shared["painting"], shared["wedge"]
	forward = point(0) - point(1)
	shared["wedge"] = lambda spec: (spec["outline"], spec["thickness"], spec["caps"]) if "caps" in spec else wedge(spec)

	def joined(*meshes):
		vertices, faces = [], []
		for v, f in meshes:
			faces += [tuple(len(vertices) + i for i in face) for face in f]
			vertices += v
		return vertices, faces

	def tube(span, centre, radius, sides=12):
		# A knuckle along the fold's axis
		vertices = [point(s, radius, 360 * k / sides) + centre for s in span for k in range(sides)]
		return vertices, [tuple(range(sides)), tuple(range(2 * sides - 1, sides - 1, -1))] + [(k, (k + 1) % sides, sides + (k + 1) % sides, sides + k) for k in range(sides)]

	def fin(kind, which, given, parent=None):
		if "caps" in given:
			given = {**given, "section": given["caps"]}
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
		middle = sum(s for s, _ in outline) / len(outline)
		tip = f"{name}_tip"
		node(tip, parent=name if "hinge" in given else None, hinge=point(middle, fold["radius"], roll), mesh=joined(blade, *[tube(span, axis, fold["barrel"]) for span in fold["tip"]]), paint=given.get("paint", "paint"))
		shared["joint"](tip, forward, "open", [[0, round(math.radians(fold["turn"]), 6)], [1, 0]])
		return name

	drawn = painting.draw

	def draw(marking):
		# The shared marks, and a triangle standing on its base and a ring broken in four
		kind = marking.get("kind")
		if kind not in ("triangle", "ring"):
			return drawn(marking)
		from PIL import Image, ImageDraw
		size = 256
		ink = Image.new("L", (size, size), 0)
		pen = ImageDraw.Draw(ink)
		if kind == "triangle":
			pen.polygon([(size / 2, size * 0.06), (size, size * 0.92), (0, size * 0.92)], fill=255)
		else:
			for k in range(4):
				pen.arc((4, 4, size - 5, size - 5), 90 * k + 10, 90 * k + 80, fill=255, width=size // 12)
		return np.asarray(ink, float) / 255, np.zeros((size, size))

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

	painting.draw, painting.colour, painting.surface = draw, colour, surface
	shared["fin"] = fin
	shared["main"]()


def write(path, document, data):
	head = json.dumps(document, separators=(",", ":")).encode()
	head += b" " * (-len(head) % 4)
	data += b"\0" * (-len(data) % 4)
	Path(path).write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(head) + len(data)) + struct.pack("<II", len(head), 0x4E4F534A) + head + struct.pack("<II", len(data), 0x4E4942) + data)


def merge(name, source, points, target):
	# What never moves made one node, by the J-15T's missiles' merge.py, which proves every triangle is as it was; where a fin
	# carries another part, by the J-35's, which sets that part down for it and takes it up again
	carries = name == "ceptor"
	load(TOOLS / ("j35/round.py" if carries else "j15t/missiles/merge.py")).__dict__["merge" if carries else "merged"](source, points, target)


def moved(p, by):
	return [round(p[0] + by, 5), *p[1:]]


def join(front, back, target, points, name="aster30"):
	# A round whole: its terminal stage, and the booster as one node behind it, in metres about the whole round's centre of gravity.
	# The booster's front stands at the terminal stage's end, or at `joint`, where it closes over that end
	reader = load(TOOLS / "j15t/missiles/merge.py")
	(document, data), (other, more) = (reader.read(f[0]) for f in (front, back))
	first, second = (json.loads(Path(f[1]).read_text()) for f in (front, back))
	layout, centre = FACTS["layout"], FACTS["whole"]["gravity"]["value"]
	start = FACTS["whole"].get("joint", FACTS[name]["length"])["value"]
	ahead = (centre - layout[name]["gravity"]["value"]) / 1000
	behind = (centre - start - layout["booster"]["gravity"]["value"]) / 1000
	data += b"\0" * (-len(data) % 4)
	base = {k: len(document.get(k, [])) for k in ("bufferViews", "accessors", "images", "samplers", "textures", "materials", "meshes", "nodes")}

	def shifted(value, key=None):
		# A piece of the booster's file with every number that points at another piece moved past the terminal stage's
		if isinstance(value, dict):
			if key == "attributes":
				return {k: v + base["accessors"] for k, v in value.items()}
			return {k: shifted(v, k) for k, v in value.items()}
		if isinstance(value, list):
			return [v + base["nodes"] for v in value] if key == "children" else [shifted(v) for v in value]
		way = {"bufferView": "bufferViews", "indices": "accessors", "source": "images", "sampler": "samplers", "index": "textures", "material": "materials", "mesh": "meshes"}.get(key)
		return value + base[way] if way else value

	for view in other["bufferViews"]:
		view["byteOffset"] = view.get("byteOffset", 0) + len(data)
	roots = [document["nodes"][k] for k in document["scenes"][0]["nodes"]]      # a fin takes the tip it carries with it
	for node in roots:
		node["translation"] = moved(node.get("translation", [0, 0, 0]), ahead)
	for kind in base:
		pieces = shifted(other.get(kind, []))
		for piece in pieces:
			if kind == "materials":
				piece["name"] = "booster" if piece["name"] == "paint" else f"booster_{piece['name']}"
			elif kind in ("nodes", "meshes", "images"):
				piece["name"] = "booster" if piece.get("name") == "body" else f"booster_{piece.get('name', kind)}"
		if pieces:
			document[kind] = document.get(kind, []) + pieces
	at = {n["name"]: k for k, n in enumerate(document["nodes"])}
	booster = document["nodes"][at["booster"]]
	booster["children"] = [k for n, k in at.items() if n.startswith("booster_")]
	booster["translation"] = moved(booster.get("translation", [0, 0, 0]), behind)
	document["scenes"][0]["nodes"] = [at[n["name"]] for n in roots] + [at["booster"]]
	document["buffers"] = [{"byteLength": len(data) + len(more)}]
	document["extensionsUsed"] = sorted(set(document.get("extensionsUsed", [])) | set(other.get("extensionsUsed", [])))
	if not document["extensionsUsed"]:
		del document["extensionsUsed"]
	write(target, document, data + more)
	joints = {**first["joints"], **{f"booster_{n}": j for n, j in second["joints"].items()},
		"booster": {"motion": "slide", "axis": [-1.0, 0.0, 0.0], "drive": "part", "keys": [[0, 0], [1, SLIDE]]}}
	one, two = first["points"], second["points"]
	bells = next(f for f in layout["booster"]["fittings"]["value"] if f["name"] == "bell")
	across = lambda roll, way: round(bells["bell"]["height"] / 1000 * way(math.radians(roll)), 5) + 0.0
	mouth = moved(two["exit"], behind)
	Path(points).write_text(json.dumps({
		"frame": {"origin": {"station": centre / 25.4, "about": "on the axis at the whole round's centre of gravity; stations are inches aft of the nose's tip"}},
		"joints": dict(sorted(joints.items())),
		"points": {"length": round(start / 1000 + two["length"], 5), "diameter": two["diameter"], "nose": moved(one["nose"], ahead), "exit": mouth, "gravity": [0.0, 0.0, 0.0], "mount": [0.0, 0.0, 0.0], "lugs": []},
		"terminal": {"length": one["length"], "diameter": one["diameter"], "gravity": [round(ahead, 5), 0.0, 0.0], "exit": moved(one["exit"], ahead)},
		"booster": {"length": two["length"], "diameter": two["diameter"], "gravity": [round(behind, 5), 0.0, 0.0], "nose": moved(two["nose"], behind),
			"exits": [[mouth[0], across(roll, math.cos), across(roll, math.sin)] for roll in bells["rolls"]]},
	}, indent="\t") + "\n")


def ledger():
	missed = 0
	for name, given in (("whole", FACTS["whole"]), ("wear", {"": FACTS["layout"]["wear"]}), *((n, FACTS["layout"][n]) for n in PARTS)):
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


def folded(name, posed, document, about):
	# A round's fins folded as they lie in its tube: how much of the tube they fill, and how near they come to what stays still
	import numpy as np
	tube = FACTS["whole"]["tube" if name == "ceptor" else "cell"]["value"]
	tips = [n for n in document["joints"] if n.endswith("_tip")]
	shut, still = posed({"open": 0.0}), posed({"open": 1.0})
	turned = np.concatenate([shut[n].reshape(-1, 3) for n in tips]) * 1000
	rest = np.concatenate([p.reshape(-1, 3, 3) for n, p in still.items() if "fin_" not in n]) * 1000
	near = rest[(rest[..., 0].max(1) > turned[:, 0].min()) & (rest[..., 0].min(1) < turned[:, 0].max())].reshape(-1, 3)      # every face that lies beside them
	reach = np.abs(turned[:, 1:]).max()
	room = np.hypot(turned[:, 1], turned[:, 2]).min() - np.hypot(near[:, 1], near[:, 2]).max()
	opened = np.concatenate([still[n].reshape(-1, 3) for n in tips]) * 1000
	return [(f"{about}: four fins fold", 4, len(tips), 0), (f"{about}: folded, they fit a tube {tube:.0f} across", 1, float(2 * reach < tube), 0), (f"{about}: folded, 3 mm or more off the body", 1, float(room >= 3), 0),
		(f"{about}: folding brings them in", 1, float(np.hypot(opened[:, 1], opened[:, 2]).max() > np.hypot(turned[:, 1], turned[:, 2]).max() + 50), 0)]


def banded(name, glb, breaks=()):
	# How far each band's painted edge strays from its station round the body, read off the model's own sheet as the eye meets it, but
	# where the band is broken: from and to which station (mm), and between which rolls
	import io
	import numpy as np
	from PIL import Image
	merging = load(TOOLS / "j15t/missiles/merge.py")
	document, data = merging.read(glb)
	if not document.get("images"):
		print("      a draft has no sheet: its bands' edges are not read")
		return []
	layout = {k: v["value"] if isinstance(v, dict) and "value" in v else v for k, v in converted(name)["layout"][name].items()}
	places, sheet, source = [], [], None
	alone = {**document, "nodes": [n for n in document["nodes"] if n["name"] == "body"]}
	for _, material, corners in merging.pieces(alone, data, set()):
		given = document["materials"][material].get("pbrMetallicRoughness", {}).get("baseColorTexture")
		if given is None:
			continue
		source = document["textures"][given["index"]]["source"]
		places.append(corners[0].astype(float) * 1000)
		sheet.append(corners[2].astype(float))
	places, sheet = np.concatenate(places), np.concatenate(sheet)
	view = document["bufferViews"][document["images"][source]["bufferView"]]
	start = view.get("byteOffset", 0)
	image = np.asarray(Image.open(io.BytesIO(data[start : start + view["byteLength"]])).convert("RGB"), float) / 255
	image = np.where(image <= 0.04045, image / 12.92, ((image + 0.055) / 1.055) ** 2.4)
	tall, wide, _ = image.shape
	nose, along, rows, turns = places[..., 0].max(), np.linspace(-4, 4, 161), [], np.radians(np.arange(0.7, 360, 1.5))
	seams = [s * 25.4 for s in layout.get("markings", {}).get("seams", [])]
	for edge, before, after in changes(layout):
		edge *= 25.4
		if any(abs(s - edge) < 6 for s in seams):
			continue      # a seam's dark line lies over it, drawn by its station
		station = nose - places[..., 0]
		near = (station.min(1) < edge + 4) & (station.max(1) > edge - 4)
		across, up, uv, station = places[near, :, 2], places[near, :, 1], sheet[near], station[near]
		strays = []
		for roll in turns:
			if any(first <= edge <= last and (math.degrees(roll) - low) % 360 <= high - low for first, last, low, high in breaks):
				continue
			side, off = across * math.cos(roll) - up * math.sin(roll), across * math.sin(roll) + up * math.cos(roll)
			a, b, c, d = station[:, 1] - station[:, 0], station[:, 2] - station[:, 0], side[:, 1] - side[:, 0], side[:, 2] - side[:, 0]
			size = a * d - b * c
			good = (np.abs(size) > 1e-6) & (off.mean(1) > 0)
			s, t = edge + along[:, None] - station[good, 0], -side[good, 0]
			u, v = (s * d[good] - b[good] * t) / size[good], (a[good] * t - s * c[good]) / size[good]
			inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
			if not inside.any(1).all():
				continue      # under a fitting, where the skin is cut away
			reach = off[good, 0] + (off[good, 1] - off[good, 0]) * u + (off[good, 2] - off[good, 0]) * v
			k, n = np.where(inside, reach, -1).argmax(1), np.arange(len(along))      # the skin, not the bore's wall inside it
			w = uv[good][k]
			spot = w[:, 0] + (w[:, 1] - w[:, 0]) * u[n, k][:, None] + (w[:, 2] - w[:, 0]) * v[n, k][:, None]
			x, y = np.clip(spot[:, 0] * wide - 0.5, 0, wide - 1.001), np.clip(spot[:, 1] * tall - 0.5, 0, tall - 1.001)
			i, j = x.astype(int), y.astype(int)
			f, g = (x - i)[:, None], (y - j)[:, None]
			seen = (image[j, i] * (1 - f) + image[j, i + 1] * f) * (1 - g) + (image[j + 1, i] * (1 - f) + image[j + 1, i + 1] * f) * g
			ahead, behind = seen[:40].mean(0), seen[-40:].mean(0)
			way = behind - ahead
			share = (seen - ahead) @ way / max(way @ way, 1e-12)
			over = np.flatnonzero((share[:-1] < 0.5) & (share[1:] >= 0.5))
			if len(over):
				m = over[np.abs(along[over]).argmin()]
				strays.append(along[m] + (0.5 - share[m]) / (share[m + 1] - share[m]) * (along[m + 1] - along[m]))
		about = f"{name}: {before} to {after} at {edge:.0f}"
		rows += [(f"{about}: seen over half the way round", 1, float(len(strays) > len(turns) / 2), 0),
			(f"{about}: how far its painted edge strays", 0, float(np.percentile(np.abs(strays), 97)) if strays else math.nan, 0.2)]
	return rows


def reader():
	sys.path.insert(0, str(TOOLS / "verify"))
	return load(TOOLS / "verify/model.py", "verified")


def check(name, glb, points):
	# One part as built, before merging: the cited sizes by the shared missiles' check, and each fin where the facts place it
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
	parts, nose, layout = posed({"open": 1.0}), document["points"]["nose"][0], FACTS["layout"][name]
	for kind, word in (("wings", "wing_"), ("fins", "fin_")):
		if kind not in layout:
			continue
		outline = layout[kind]["value"]["outline"]
		for which in ("upper_right", "lower_right", "lower_left", "upper_left"):
			found = [parts[n].reshape(-1, 3) for n in parts if n in (word + which, f"{word}{which}_tip")]
			p = np.concatenate(found) * 1000 if found else np.full((1, 3), math.nan)
			reach = np.hypot(p[:, 1], p[:, 2])
			tip = p[reach > reach.max() - 6]
			rows += [(f"{word}{which}: how far its tip reaches", max(r for _, r in outline), reach.max(), 2), (f"{word}{which}: its foremost", min(s for s, _ in outline), nose * 1000 - p[:, 0].max(), 3),
				(f"{word}{which}: its aftmost", max(s for s, _ in outline), nose * 1000 - p[:, 0].min(), 3),
				(f"{word}{which}: its tip's front corner", min(s for s, r in outline if r == max(q for _, q in outline)), nose * 1000 - tip[:, 0].max(), 8)]
			turn = math.degrees(math.atan2(tip[:, 2].mean(), tip[:, 1].mean())) % 360
			rows.append((f"{word}{which}: its roll, degrees", {"upper_right": 45, "lower_right": 135, "lower_left": 225, "upper_left": 315}[which], turn, 1))
	if any(n.endswith("_tip") for n in document["joints"]):
		rows += folded(name, posed, document, name)
	rows += banded(name, glb)
	missing = shared.unaccounted(name, results)
	for fact in missing:
		print(f"FAIL  {name}.{fact}: neither measured nor exempt")
	return told(rows) + len(missing)


def whole(name, glb, points):
	# A round as it ships: its overall size, one node for what never moves, its joints all there, and Aster's stages meeting
	import numpy as np
	verify = reader()
	document, model = json.loads(Path(points).read_text()), verify.Model(glb)
	posed = lambda drives: {n: p * 1000 for n, p in model.parts(verify.pose(document["joints"], drives)).items()}
	parts, given = posed({"open": 1.0}), document["points"]
	points_ = np.concatenate([p.reshape(-1, 3) for p in parts.values()])
	length = sum(FACTS[n]["length"]["value"] for n in (("aster30", "booster") if name == "aster30" else (name,)))
	rows = [("nose to tail", length, np.ptp(points_[:, 0]), 2), ("the points file's nose on it", points_[:, 0].max(), given["nose"][0] * 1000, 1), ("the points file's exit on it", points_[:, 0].min(), given["exit"][0] * 1000, 1),
		("its length in the points file", length, given["length"] * 1000, 0.1), ("parts that no joint moves", 1, len([n for n in parts if n not in document["joints"]]), 0), ("joints with no part", 0, len(set(document["joints"]) - set(parts)), 0)]
	if name == "aster30":
		boost = {n: p.reshape(-1, 3) for n, p in parts.items() if n.startswith("booster")}
		front = np.concatenate([p.reshape(-1, 3) for n, p in parts.items() if n not in boost])
		body = parts["body"].reshape(-1, 3)
		away = posed({"open": 1.0, "part": 1.0})
		drawn = np.concatenate([p.reshape(-1, 3) for n, p in away.items() if n.startswith("booster")])
		rows += [("the booster's front on the terminal stage's end", body[:, 0].min(), boost["booster"][:, 0].max(), 1), ("where the points file parts them", body[:, 0].min(), document["booster"]["nose"][0] * 1000, 1),
			("the terminal stage's exit", body[:, 0].min(), document["terminal"]["exit"][0] * 1000, 1), ("drawn away, the booster is clear of the terminal stage", 1, float(drawn[:, 0].max() < front[:, 0].min() - 1000), 0),
			("how far it is drawn", SLIDE * 1000, boost["booster"][:, 0].max() - away["booster"].reshape(-1, 3)[:, 0].max(), 1),
			("the stages' centres balance about the origin, kg m", 0, sum(FACTS[p]["weight"]["value"] * document[k]["gravity"][0] for p, k in (("aster30", "terminal"), ("booster", "booster"))), 5)]
		for k, mouth in enumerate(document["booster"]["exits"]):
			near = boost["booster"][np.abs(boost["booster"][:, 0] - mouth[0] * 1000) < 1]
			rows.append((f"nozzle {k}'s mouth ringed by metal, mm across", 153, 2 * np.median(np.hypot(near[:, 1] - mouth[1] * 1000, near[:, 2])[np.sign(near[:, 1]) == np.sign(mouth[1])]), 6))
	if any(n.endswith("_tip") for n in document["joints"]):
		# the booster's fixed halves are one node with its body here, so its room is the part's own check's to measure
		rows += [r for r in folded(name, lambda drives: {n: p / 1000 for n, p in posed(drives).items()}, document, name) if name == "ceptor" or "off the body" not in r[0]]
	return told(rows)


def make(folder, options):
	# Both rounds: each part built, one at a time (three painting at once pass 6 GB), then checked and merged, and Aster's two joined
	folder.mkdir(parents=True, exist_ok=True)
	failures = ledger()
	for name in PARTS:
		facts, glb, points = (folder / f"{name}-part{end}" for end in ("-facts.json", ".glb", ".json"))
		for old in (glb, points):
			old.unlink(missing_ok=True)
		facts.write_text(json.dumps(converted(name), indent="\t") + "\n")
		with open(folder / f"{name}-build.txt", "w") as log:
			run = subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1", "-P", __file__, "--", name, glb, points, "--facts", facts, *options], stdout=log, stderr=log)
		if run.returncode:
			print((folder / f"{name}-build.txt").read_text()[-3000:])
			raise SystemExit(f"{name}: not built")
	for name in PARTS:
		glb, points = folder / f"{name}-part.glb", folder / f"{name}-part.json"
		print(f"== {name}")
		failures += check(name, glb, points)
		merge(name, glb, points, folder / (f"{name}.glb" if name == "ceptor" else f"{name}-merged.glb"))
	(folder / "ceptor.json").write_text((folder / "ceptor-part.json").read_text())
	join((folder / "aster30-merged.glb", folder / "aster30-part.json"), (folder / "booster-merged.glb", folder / "booster-part.json"), folder / "aster30.glb", folder / "aster30.json")
	for name in ("aster30", "ceptor"):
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
