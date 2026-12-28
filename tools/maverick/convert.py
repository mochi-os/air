# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The Mavericks' facts (facts.json) as the shared missile build reads them (../missiles/build.py --facts): each
# kind the body they share (layout.body) with its own nose, paint and markings laid over it, and the shapes the
# build has no name for written out as lofts and sections.
#
# usage: python3 convert.py OUT.json
import json, math, sys
from pathlib import Path

KINDS = ("agm65d", "agm65h", "agm65l", "agm65e", "agm65g")
RADIUS = 6.0
FACETS = 48      # the body's own, so that a ring round it meets its corners
# The right launch shoe across the body, each face as (inches above the axis, inches to the right of it) from its foot
# up: its outer face, and its inner one with the hook that goes over the launcher's rail
OUTER = [[5.2, 2.7], [5.5, 2.85], [5.8, 3.05], [6.0, 3.1], [6.4, 3.14], [6.7, 3.14], [7.05, 3.03], [7.27, 2.84], [7.42, 2.6]]
INNER = [[5.2, 1.6], [5.6, 1.8], [5.76, 2.09], [5.94, 2.34], [6.16, 2.49], [6.27, 2.58], [6.67, 2.51], [6.69, 2.12], [6.99, 2.12], [7.15, 2.2], [7.35, 2.36]]
CROWN = [7.47, 2.47]   # where the two meet
HOOK = (6.67, 6.69)    # the hook's underside, over the rail


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def circle(radius, centre=(0.0, 0.0), sides=FACETS):
	return [[centre[0] + radius * math.sin(a), centre[1] + radius * math.cos(a)] for a in (2 * math.pi * k / sides for k in range(sides))]


def radius_at(profile, station):
	for (s0, r0), (s1, r1) in zip(profile, profile[1:]):
		if s0 <= station <= s1:
			return r0 + (r1 - r0) * (station - s0) / ((s1 - s0) or 1)
	return profile[-1][1]


def faired(knots, step):
	# a line through (station, value) knots on a monotone cubic (Fritsch-Carlson), its knots kept and the stretches where
	# it changes filled in every `step`
	xs, ys = [k[0] for k in knots], [k[1] for k in knots]
	slopes = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]
	tangents = [slopes[0]] + [0.0 if a * b <= 0 else (a + b) / 2 for a, b in zip(slopes, slopes[1:])] + [slopes[-1]]
	for i, d in enumerate(slopes):
		h = math.hypot(tangents[i], tangents[i + 1])
		if d == 0 or h > 3 * abs(d):
			tangents[i], tangents[i + 1] = (0.0, 0.0) if d == 0 else (3 * abs(d) * tangents[i] / h, 3 * abs(d) * tangents[i + 1] / h)
	out = []
	for i, d in enumerate(slopes):
		run = xs[i + 1] - xs[i]
		count = max(1, math.ceil(run / step - 1e-9)) if d else 1
		for k in range(count):
			f = k / count
			out.append([round(xs[i] + run * f, 5), round((2 * f ** 3 - 3 * f ** 2 + 1) * ys[i] + (f ** 3 - 2 * f ** 2 + f) * run * tangents[i]
				+ (3 * f ** 2 - 2 * f ** 3) * ys[i + 1] + (f ** 3 - f ** 2) * run * tangents[i + 1], 5)])
	return out + [list(knots[-1])]


def stepped(line, levels):
	# the line with a point wherever it passes one of the levels: a ring cut off under the shoe's hook drawn straight to
	# one cut off over it would run through the rail
	out = [line[0]]
	for (a, y), (b, z) in zip(line, line[1:]):
		crossed = [v for v in levels if min(y, z) < v < max(y, z)]
		out += [[round(a + (b - a) * (v - y) / (z - y), 5), v] for v in sorted(crossed, reverse=z < y)] + [[b, z]]
	return out


def nosed(profile, dome):
	# the body's outline with its window a true cap of a ball, up to its rim at `dome`, and the shell behind it faired
	rim = radius_at(profile, dome)
	ball = (rim ** 2 + dome ** 2) / (2 * dome)
	reach = math.asin(rim / ball)
	cap = [[round(ball * (1 - math.cos(reach * k / 12)), 5), round(ball * math.sin(reach * k / 12), 5)] for k in range(12)]
	return cap + faired([[s, r] for s, r in profile if s >= dome], 0.7)


def decal(rows, profile, proud=0.02, sink=0.04):
	# a thin skin laid on the body, the nose included: rows of (station, the rolls it runs between), split round the
	# body finely enough that it never cuts below the skin's own flat sides
	rings, steps = [], max(6, math.ceil(max(b - a for _, a, b in rows) / (180 / FACETS)))
	for station, a, b in rows:
		r = radius_at(profile, station)
		turns = [math.radians(a + (b - a) * k / steps) for k in range(steps + 1)]
		rings.append([station, [[(r + proud) * math.sin(t), (r + proud) * math.cos(t)] for t in turns] + [[(r - sink) * math.sin(t), (r - sink) * math.cos(t)] for t in reversed(turns)]])
	return rings


def strip(path, width):
	# a band along a path in the plane across the body, its corners mitred
	sides = ([], [])
	for i, (x, y) in enumerate(path):
		(x0, y0), (x1, y1) = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
		d = math.hypot(x1 - x0, y1 - y0)
		n = (-(y1 - y0) / d, (x1 - x0) / d)
		for side, sign in zip(sides, (1, -1)):
			side.append([x + sign * n[0] * width / 2, y + sign * n[1] * width / 2])
	return sides[0] + sides[1][::-1]


def shoe(top):
	# the shoe's section cut off level at a height, as its ends are: what stands above lies on the cut, a hair apart
	def along(face, y):
		for (y0, x0), (y1, x1) in zip(face, face[1:]):
			if y <= y1:
				return x0 + (x1 - x0) * (y - y0) / (y1 - y0)
		return face[-1][1]
	ring = [(OUTER, y, k) for k, (y, _) in enumerate(OUTER)] + [(None, CROWN[0], 0)] + [(INNER, y, k) for k, (y, _) in reversed(list(enumerate(INNER)))]
	out = []
	for face, y, k in ring:
		if face is None:
			out.append([CROWN[1], CROWN[0]] if top >= CROWN[0] else [(along(OUTER, top) + along(INNER, top)) / 2, top])
			continue
		at = y if y <= top - 0.002 * len(face) else top - 0.002 * (len(face) - k)
		out.append([along(face, at), at])
	return out


def fittings(spec, profile):
	# one entry of the facts as one or more of the build's
	spec = {k: v for k, v in spec.items() if k != "name"}
	if "lathe" in spec:
		spec["loft"] = [[s, circle(r)] for s, r in spec.pop("lathe")]
	if spec.get("section") == "ring":
		spec["section"] = circle(spec.pop("radius"), spec.pop("centre"), 16)
	if "strip" in spec:
		spec["section"] = strip(spec.pop("strip"), spec.pop("wide"))
	if "decal" in spec:
		rows = spec.pop("decal")
		both = [rows, [[s, -b, -a] for s, a, b in rows]] if spec.pop("mirror", False) else [rows]
		proud = spec.pop("proud", 0.02)
		return [dict(spec, loft=decal(r, profile, proud)) for r in both]
	if "shoe" in spec:
		rings = [[s, shoe(top)] for s, top in stepped(faired(spec.pop("shoe"), 0.45), HOOK)]
		return [dict(spec, loft=rings), dict(spec, loft=[[s, [[-x, y] for x, y in ring]] for s, ring in rings])]
	return [spec]


def wings(spec):
	# the wing with its root's fillet as a loft: how far out from the wing's plane and how high over the skin, drawn
	# down toward the apex by each station's share
	spec = dict(spec)
	fillet = spec.pop("fillet")
	rings = []
	for station, share in fillet["stations"]:
		half = [[x * share, math.sqrt(RADIUS ** 2 - (x * share) ** 2) + (h * share if h > 0 else h)] for x, h in fillet["profile"]]
		rings.append([station, half + [[-x, y] for x, y in reversed(half)]])
	spec["parts"] = spec.get("parts", []) + [{"loft": rings}]
	return spec


def screws(rows):
	# each fastener's station and rolls as the painter's rows, those alike a quarter or half turn apart as one
	out = []
	for row in rows:
		for station in row["stations"]:
			left = set(row["rolls"])
			for count in (8, 4, 2, 1):
				for roll in sorted(left):
					turns = {(roll + 360 * k / count) % 360 for k in range(count)}
					if turns <= left:
						left -= turns
						out.append({"station": station, "count": count, "phase": roll, "radius": row["radius"]})
	return out


def merged(facts, kind):
	body, own = facts["layout"]["body"], facts["layout"][kind]
	out = {k: value(v) for k, v in {**body, **own}.items() if k != "about"}
	out["profile"] = nosed(out["profile"], out.pop("rim"))
	out["fittings"] = [f for part in value(body["fittings"]) + value(own["fittings"]) for f in fittings(part, out["profile"])]
	out["wings"] = wings(out["wings"])
	marks, more = value(body["markings"]), value(own["markings"])
	out["markings"] = {"seams": sorted(marks["seams"] + more["seams"]), "screws": screws(marks["screws"] + more.get("screws", [])), "ink": more["ink"],
		"stencils": marks["stencils"] + more["stencils"], "plates": marks["plates"] + more["plates"]}
	return out


def converted(facts):
	out = {"about": facts["about"], "layout": {"wear": facts["layout"]["wear"]}}
	for kind in KINDS:
		out[kind] = {**facts["maverick"], **facts[kind]}
		out["layout"][kind] = merged(facts, kind)
	return out


if __name__ == "__main__":
	Path(sys.argv[1]).write_text(json.dumps(converted(json.loads((Path(__file__).resolve().parent / "facts.json").read_text()))) + "\n")
