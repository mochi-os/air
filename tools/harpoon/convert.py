# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Harpoon's facts (facts.json, in the Navy's missile stations, whose zero lies ahead of the nose) as the shared
# missile build reads them (../missiles/build.py --facts, inches aft of the nose), and the shapes that build has no name
# for written out as lofts: skins laid on the body, the belly's fairing, the wings' roots and the lugs.
#
# usage: python3 convert.py OUT.json
import importlib.util, json, math, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KINDS = ("agm84d",)


def module(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	made = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(made)
	return made


# the Maverick's own shapes: a line faired through its knots, a skin laid on the body, a band bent along a path
maverick = module("maverick_convert", HERE.parent / "maverick/convert.py")
value, faired, decal, strip, screws = maverick.value, maverick.faired, maverick.decal, maverick.strip, maverick.screws


def bracket(spec):
	# the four corners of a sprayed box, broken at the middle of each side, as filled strips
	(s0, s1), (a0, a1) = spec["station"], spec["arc"]
	line, gap = spec["bracket"], spec["gap"]
	middle, height = (s0 + s1) / 2, (a0 + a1) / 2
	out = []
	for arc in ([a0, a0 + line], [a1 - line, a1]):
		out += [[[s0, middle - gap / 2], arc], [[middle + gap / 2, s1], arc]]
	for station in ([s0, s0 + line], [s1 - line, s1]):
		out += [[station, [a0 + line, height - gap / 2]], [station, [height + gap / 2, a1 - line]]]
	return [{"kind": "label", "station": s, "arc": a, "line": 0, "fill": spec["fill"], "sides": spec["sides"]} for s, a in out]


def around(spec, radius):
	# a marking whose place round the body is given in degrees down from its side's middle, as the build's inches up from it
	spec = dict(spec)
	if "down" in spec:
		low, high = spec.pop("down")
		spec["arc"] = [-math.radians(high) * radius, -math.radians(low) * radius]
	return bracket(spec) if "bracket" in spec else [spec]


def bulge(spec, radius):
	# a fairing on the belly: a level flange either side, and between them a rounded swell, each row its station, how far
	# it stands off the skin and how many degrees either side of the middle the swell reaches
	flange, edge, rings = spec["flange"], spec["edge"], []
	for station, height, reach in spec["bulge"]:
		turns = [edge * k / 16 for k in range(-16, 17)]
		out = [radius + flange + max(height - flange, 0.0) * max(0.0, 1 - (abs(t) / reach) ** 2.4) ** 1.6 for t in turns]
		ring = [[r * math.sin(math.radians(180 + t)), r * math.cos(math.radians(180 + t))] for r, t in zip(out, turns)]
		rings.append([station, ring + [[(radius - 0.05) * math.sin(math.radians(180 + t)), (radius - 0.05) * math.cos(math.radians(180 + t))] for t in reversed(turns)]])
	return rings


def housing(spec, radius):
	# a plate wrapped round the belly with a well let into its middle, and the window at the bottom of it. `flank` is how far
	# off the axis the plate lies at each station and `middle` the well, whose first fall is rounded; the plate's foot
	# reaches `edge` degrees either side of the middle, its sides lean in by `bevel` inches a degree, the well is `reach`
	# degrees either side, and `window` is where its glass begins and ends
	flank, middle, edge, reach, foot = spec["flank"], spec["middle"], spec["edge"], spec["reach"], spec["flank"][0][1]
	plate = lambda s: between(flank, s)[1]

	def well(s):
		if not middle[0][0] < s < middle[-1][0]:
			return plate(s)
		low, high = middle[0], middle[1]
		return high[1] + (low[1] - high[1]) * (1 + math.cos(math.pi * (s - low[0]) / (high[0] - low[0]))) / 2 if s < high[0] else between(middle, s)[1]
	at = lambda r, t: [r * math.sin(math.radians(180 + t)), r * math.cos(math.radians(180 + t))]
	fall = [middle[0][0] + (middle[1][0] - middle[0][0]) * k / 8 for k in range(9)]
	across = [reach * k / 7 for k in range(-7, 8)]
	rings = []
	for s in sorted({row[0] for row in flank + middle} | set(fall)):
		high, crest = plate(s), edge - (plate(s) - foot) / spec["bevel"]
		side = [[edge, foot]] + [[crest + (reach + 0.4 - crest) * k / 3, high] for k in range(4)]
		out = [[-t, r] for t, r in side] + [[t, well(s)] for t in across] + [[t, r] for t, r in reversed(side)]
		rings.append([s, [at(r, t) for t, r in out] + [at(radius - 0.15, t) for t, _ in reversed(out)]])
	fore, aft = spec["window"]
	glass = [[s, [at(well(s) + 0.02, t * 0.985) for t in across] + [at(well(s) - 0.1, t * 0.985) for t in reversed(across)]] for s in [fore, *(s for s in fall if s > fore), aft]]
	return rings, glass


def fitting(spec, profile, radius):
	# one entry of the facts as one or more of the build's
	spec = {k: v for k, v in spec.items() if k != "name"}
	if "decal" in spec:
		rows = spec.pop("decal")
		both = [rows, [[s, -b, -a] for s, a, b in rows]] if spec.pop("mirror", False) else [rows]
		proud = spec.pop("proud", 0.02)
		return [dict(spec, loft=decal(r, profile, proud)) for r in both]
	if "bulge" in spec:
		loft = bulge(spec, radius)
		return [{**{k: v for k, v in spec.items() if k not in ("bulge", "flange", "edge")}, "loft": loft}]
	if "housing" in spec:
		plate, glass = housing(spec.pop("housing"), radius)
		return [dict(spec, loft=plate), dict(spec, loft=glass, paint="window")]
	if "bail" in spec:
		spec["section"] = strip(spec.pop("bail"), spec.pop("wide"))
	if "ridge" in spec:
		# a box lying along the top or the belly: at each station how wide its foot and its top are and how high its top
		# stands off the axis, its corners taken off, or rounded over `shoulder` across and down
		rings, shoulder = [], spec.pop("shoulder", None)
		for station, foot, top, height in spec.pop("ridge"):
			skin = maverick.radius_at(profile, station)
			across, down = shoulder or (0.12, 0.12)
			turns = [math.radians(a) for a in ((0, 30, 60, 90) if shoulder else (0, 90))]
			half = [[top - across * (1 - math.sin(a)), height - down * (1 - math.cos(a))] for a in turns] + [[foot, math.sqrt(skin ** 2 - foot ** 2) - 0.2]]
			rings.append([station, half + [[-x, y] for x, y in reversed(half)]])
		spec["loft"] = rings
	return [spec]


def between(rows, station):
	# a table's row at a station, read straight between its own
	for low, high in zip(rows, rows[1:]):
		if low[0] <= station <= high[0]:
			share = (station - low[0]) / ((high[0] - low[0]) or 1)
			return [a + (b - a) * share for a, b in zip(low, high)]
	raise ValueError(f"no row at station {station}")


def root(row, radius):
	# half a wing root's section, the wing standing up: its top, the crease where its side turns out, and its foot on the skin
	_, foot, side, crease, top, height = row
	bevel, skin = min(0.06, top * 0.4), math.sqrt(radius ** 2 - foot ** 2)
	return [[top - bevel, height], [top, height - bevel], [side, crease], [foot, skin + 0.05], [foot, skin - 0.2]]


def wings(spec, radius):
	# a wing with what it is latched into, lofts standing round its root (`roots`): the glove that carries its leading edge on
	# to the skin, and the clamp behind. A row is a station, half the width of its foot, of the crease its side rises from
	# and how far off the axis that lies, and half the width of its top and how far off the axis that lies
	spec = dict(spec)
	lofts = [[[row[0], half + [[-x, y] for x, y in reversed(half)]] for row in rows for half in [root(row, radius)]] for rows in spec.pop("roots")]
	spec["parts"] = spec.get("parts", []) + [{"loft": loft} for loft in lofts]
	return spec


def fasteners(spec, face):
	# screw heads on a face that leans, both sides of the middle: at each station a disc `radius` wide standing `proud` of
	# it, `share` of the way from the face's top to its foot, as a loft along the missile. face(station): that top and foot
	out = []
	for station in spec["heads"]:
		(x0, y0), (x1, y1) = face(station)
		long = math.hypot(x1 - x0, y1 - y0)
		along, off = ((x1 - x0) / long, (y1 - y0) / long), ((y0 - y1) / long, (x1 - x0) / long)
		middle = (x0 + (x1 - x0) * spec["share"], y0 + (y1 - y0) * spec["share"])
		rings = []
		for turn in (-83, -60, -30, 0, 30, 60, 83):
			wide = spec["radius"] * math.cos(math.radians(turn))
			ring = [[middle[0] + a * wide * along[0] + n * off[0], middle[1] + a * wide * along[1] + n * off[1]] for a, n in ((-1, spec["proud"]), (1, spec["proud"]), (1, -0.08), (-1, -0.08))]
			rings.append([station + spec["radius"] * math.sin(math.radians(turn)), ring])
		rest = {k: v for k, v in spec.items() if k not in ("name", "heads", "share", "radius", "proud", "face")}
		out += [dict(rest, loft=rings), dict(rest, loft=[[s, [[-x, y] for x, y in reversed(ring)]] for s, ring in rings])]
	return out


def shifted(entry, zero):
	# everything given a station, from the Navy's to inches aft of the nose
	plain = lambda pairs: [[p[0] - zero, *p[1:]] for p in pairs]
	out = dict(entry)
	for key in ("outline", "loft", "profile", "decal", "bulge", "ridge", "rows"):
		if key in out:
			out[key] = plain(out[key])
	for key in ("station", "stations", "heads"):
		if key in out:
			out[key] = [s - zero for s in out[key]] if isinstance(out[key], list) else out[key] - zero
	for key in ("hinge", "end"):
		if key in out:
			out[key] -= zero
	if "housing" in out:
		out["housing"] = {k: plain(v) if k in ("flank", "middle") else [s - zero for s in v] if k == "window" else v for k, v in out["housing"].items()}
	if "roots" in out:
		out["roots"] = [plain(rows) for rows in out["roots"]]
	if "post" in out:
		out["post"] = {**out["post"], "centre": out["post"]["centre"] - zero}
	if "parts" in out:
		out["parts"] = [shifted(p, zero) for p in out["parts"]]
	return out


def merged(facts, kind):
	layout = {k: value(v) for k, v in facts["layout"][kind].items() if k != "about"}
	zero, radius = layout.pop("zero"), value(facts[kind]["diameter"]) / 2
	step = layout.pop("fair")
	out = {k: shifted(v, zero) if isinstance(v, dict) else v for k, v in layout.items() if k not in ("markings", "fittings")}
	joints = [k for k in layout["profile"] if k[0] >= step[0]]
	nose = faired([k for k in layout["profile"] if k[0] <= step[0]], step[1])
	out["profile"] = [[max(0.0, s - zero), r] for s, r in nose[:-1] + joints]
	out["gravity"], out["mount"] = layout["gravity"] - zero, layout["mount"] - zero
	out["lugs"] = [s - zero for s in layout["lugs"]]
	out["bands"] = [[a - zero, b - zero, paint] for a, b, paint in layout["bands"]]
	roots, named = out["wings"]["roots"], {p["name"]: shifted(p, zero) for p in layout["fittings"]}
	out["wings"] = wings(out["wings"], radius)
	out["fittings"] = []
	for part in named.values():
		if "heads" not in part:
			out["fittings"] += fitting(part, out["profile"], radius)
		elif part["face"] == "roots":
			out["fittings"] += fasteners(part, lambda s: root(between(next(rows for rows in roots if rows[0][0] <= s <= rows[-1][0]), s), radius)[2:4])
		else:
			spine = named[part["face"]]
			out["fittings"] += fasteners(part, lambda s: fitting({**spine, "ridge": [between(spine["ridge"], s)]}, out["profile"], radius)[0]["loft"][0][1][3:5])
	marks = layout["markings"]
	rows = [row for group in marks["screws"] for row in screws([{**group, "stations": [s - zero for s in group["stations"]]}])]
	heads = {(tuple(s - zero for s in g["stations"]), g["radius"]): g.get("head") for g in marks["screws"]}
	for row in rows:
		head = next((h for (stations, r), h in heads.items() if row["station"] in stations and r == row["radius"]), None)
		if head:
			row["head"] = head
	out["markings"] = {**marks, "seams": [s - zero for s in marks["seams"]], "screws": rows,
		"stencils": [m for spec in marks["stencils"] for m in around(shifted(spec, zero), radius)],
		"plates": [shifted(p, zero) for p in marks["plates"]]}
	return out


def converted(facts):
	out = {"about": facts["about"], "layout": {"wear": facts["layout"]["wear"]}}
	for kind in KINDS:
		out[kind] = facts[kind]
		out["layout"][kind] = {**merged(facts, kind), "wear": value(facts["layout"]["wear"])}
	return out


if __name__ == "__main__":
	Path(sys.argv[1]).write_text(json.dumps(converted(json.loads((HERE / "facts.json").read_text()))) + "\n")
