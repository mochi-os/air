# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The J-15T's missiles' facts (facts.json, millimetres) as the shared missile
# build reads them (../../missiles/build.py --facts, inches).
#
# usage: python3 convert.py OUT.json
import json, math, sys
from pathlib import Path

INCH = 25.4
# What holds no length: angles, counts, shares, colours, words
PLAIN = {"roll", "rolls", "glazed", "phase", "count", "opacity", "weight", "height_share", "colour", "fill", "ink", "liner", "sheen", "text", "kind", "name", "paint", "atlas",
	"finishes", "surface", "sides", "stretch", "upward", "align", "cut", "mirror", "teeth", "about", "note", "measured", "guessed", "source", "unit", "where"}
FACETS = 24


def inches(v):
	if isinstance(v, bool) or isinstance(v, str) or v is None:
		return v
	if isinstance(v, (int, float)):
		return round(v / INCH, 9)      # fine enough that half the diameter still equals a fitting's foot on the body, which the build tests to a millionth
	if isinstance(v, list):
		return [inches(x) for x in v]
	return {k: x if k in PLAIN else inches(x) for k, x in v.items()}


def circle(radius):
	return [[radius * math.sin(a), radius * math.cos(a)] for a in (2 * math.pi * k / FACETS for k in range(FACETS))]


def fitting(spec):
	# A disc given by its radius is a many-sided section, a part turned on a
	# lathe (its outline's stations and radii) a loft of them, and an arc
	# (inner and outer radius, half its angle in degrees) a section
	spec = dict(spec)
	if spec.get("section") == "ring":
		spec["section"] = circle(spec.pop("radius"))
	if "lathe" in spec:
		spec["loft"] = [[s, circle(r)] for s, r in spec.pop("lathe")]
	if "arc" in spec:
		inner, outer, half = spec.pop("arc")
		turns = [math.radians(half * (k / 4 - 1)) for k in range(9)]
		spec["section"] = [[outer * math.sin(a), outer * math.cos(a)] for a in turns] + [[inner * math.sin(a), inner * math.cos(a)] for a in reversed(turns)]
	out = inches(spec)
	if "outline" in spec:      # a skin laid on the body: its points a station and an angle round it
		out["outline"] = [[inches(s), roll] for s, roll in spec["outline"]]
	return out


def converted(facts):
	out = {"about": facts["about"], "layout": {"wear": facts["layout"]["wear"]}}
	for name, layout in facts["layout"].items():
		if name == "wear":
			continue
		out[name] = {k: {**v, "value": inches(v["value"]), "unit": "in"} if v["unit"] == "mm" else v for k, v in facts[name].items()}
		out["layout"][name] = {k: {**v, "value": [fitting(f) for f in v["value"]] if k == "fittings" else v["value"] if k in PLAIN else inches(v["value"])} if isinstance(v, dict) else v
			for k, v in layout.items()}
	return out


if __name__ == "__main__":
	Path(sys.argv[1]).write_text(json.dumps(converted(json.loads((Path(__file__).parent / "facts.json").read_text())), indent="\t") + "\n")
