# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Reads the F-16C's outlines off NASA TP-3355 figure 2, the three-view of a
# 1/15-scale F-16C wind tunnel model, and writes them at full size in inches:
# FS (fuselage station, growing aft), WL (waterline, up) and BL (buttline).
# The scan is 300 dots an inch, about 0.54 in of the real jet a dot, so a
# line is good to about half an inch. The views are not lined up with each
# other on the page: each is placed by its own printed figures.
#
# usage: python3 -I drawing.py [OUT.json]   (needs pdfimages)
import json, subprocess, sys, tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPORT = HERE / "references" / "documents" / "nasa-tp-3355.pdf"
SCALE = 15.0  # the model's
PROBE, LENGTH, REFERENCE, LINE = -1.783, 39.47, 21.377, 6.607  # model inches, printed on the figure
CHORD, SPAN = 9.056, 24.0

# where the figure's own marks stand on the scan, in dots
SIDE = {"tick": (877.0, 1970.0), "line": 2121.5}  # the length's end ticks; the reference waterline
PLAN = {"trailing": 1693.5, "chord": (1442.0, 1693.5), "middle": 1364.5}  # the chord line drawn at the mean chord


# corners read off the scan, in dots, at the middle of the drawn line
SIDE_CORNERS = {
	"fin": [(1712, 2040), (1876, 1899), (1969, 1899), (1893, 2040)],  # leading edge foot, its tip, trailing edge tip, foot
	"rudder": [(1836, 2040), (1936, 1912), (1964, 1912), (1893, 2040)],
	"ventral": [(1640, 2166), (1667, 2213), (1741, 2198), (1741, 2163)],
	"fin_base": [(1567, 2074), (1712, 2040)],
	"nozzle": [(1876, 2080), (1936, 2080), (1936, 2158), (1876, 2158)],
	"intake": [(1214, 2183), (1212, 2084)],
}
PLAN_CORNERS = {
	"tailplane_port": [(1774, 1293), (1881, 1175), (1931, 1175), (1948, 1194), (1948, 1293)],
	"tailplane_starboard": [(1773, 1441), (1879, 1559), (1926, 1559), (1946, 1543), (1946, 1441)],
	"nozzle": [(1892, 1325), (1942, 1325), (1942, 1410), (1892, 1410)],
	"shelf": [(1857, 1293), (1930, 1293), (1930, 1323), (1857, 1323)],
	"trailing_flap_port": [(1629, 1291), (1693, 1291)],
}


def scan():
	with tempfile.TemporaryDirectory() as folder:
		subprocess.run(["pdfimages", "-f", "21", "-l", "21", "-png", str(REPORT), folder + "/figure"], check=True)
		return np.array(Image.open(sorted(Path(folder).glob("figure*.png"))[0]).convert("L")) < 128


def frames():
	"""Inches of the real jet a dot, and each view's place."""
	inch = LENGTH * SCALE / (SIDE["tick"][1] - SIDE["tick"][0])
	trailing = (REFERENCE + 0.65 * CHORD) * SCALE  # the unswept trailing edge, from the mean chord
	return {
		"inch": inch,
		"side": lambda x, y: (PROBE * SCALE + (x - SIDE["tick"][0]) * inch, LINE * SCALE + (SIDE["line"] - y) * inch),
		"plan": lambda x, y: (trailing + (x - PLAN["trailing"]) * inch, (PLAN["middle"] - y) * inch),
	}


def edge(ink, x, start, stop):
	"""The first inked dot down (or up) a column, or None."""
	step = 1 if stop > start else -1
	column = ink[start:stop:step, x]
	hits = np.flatnonzero(column)
	return None if len(hits) == 0 else start + step * int(hits[0])


def trace(ink):
	f = frames()
	out = {"side_top": [], "side_bottom": [], "plan_port": [], "plan_starboard": []}
	for x in range(905, 1940):
		y = edge(ink, x, 1972 if x < 1870 else 1890, 2121)
		if y is not None:
			out["side_top"].append(f["side"](x, y))
		y = edge(ink, x, 2240, 2121)
		if y is not None:
			out["side_bottom"].append(f["side"](x, y))
	for x in range(915, 1950):
		y = edge(ink, x, 1180 if x < 1414 else 1000, 1362)
		if y is not None:
			out["plan_port"].append(f["plan"](x, y))
		y = edge(ink, x, 1500 if x < 1414 else 1720, 1367)
		if y is not None:
			out["plan_starboard"].append(f["plan"](x, y))
	return {k: [[round(a, 2), round(b, 2)] for a, b in v] for k, v in out.items()}


def main():
	ink = scan()
	f = frames()
	outlines = trace(ink)
	chord = (PLAN["chord"][1] - PLAN["chord"][0]) * f["inch"]
	print(f"{f['inch']:.4f} in a dot; the mean chord as drawn {chord:.1f} in, printed {CHORD * SCALE:.1f}")
	corners = {"side_" + n: [f["side"](*c) for c in v] for n, v in SIDE_CORNERS.items()}
	corners |= {"plan_" + n: [f["plan"](*c) for c in v] for n, v in PLAN_CORNERS.items()}
	for name, points in corners.items():
		area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1], strict=True))) / 2 / 144
		print(f"  {name:26}{area:7.1f} ft2  " + "  ".join(f"({a:.1f}, {b:.1f})" for a, b in points))
	if len(sys.argv) > 1:
		Path(sys.argv[1]).write_text(json.dumps({"inch": round(f["inch"], 5), "corners": {n: [[round(a, 1), round(b, 1)] for a, b in v] for n, v in corners.items()}, "outlines": outlines}, indent=1))
	return outlines


if __name__ == "__main__":
	main()
