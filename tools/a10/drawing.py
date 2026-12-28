# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Reads the A-10's outlines off two official three-views and writes them at full size in inches: FS (fuselage
# station, growing aft), WL (waterline, up) and BL (buttline, out): AFFDL-TR-79-3014 figure 1, the structural test
# article, and AEDC-TSR-78-P9 figure 2, the 1/20-scale wind tunnel model. Both scans are 300 dots an inch, about 0.6 in
# of the real jet a dot. The second is stretched: 2.5% longer across the page than up it, so each way has a scale of its own.
#
# usage: python3 -I drawing.py [OUT.json]   (needs pdfimages)
import json, subprocess, sys, tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
DOCUMENTS = HERE / "references" / "documents"

# where each figure's own marks stand on its scan, in dots
ARTICLE = {"file": "dticada071782.pdf", "page": 55, "ink": 110,
	"nose": (593.5, 130.0), "tail": (1602.5, 761.0),          # the 52 ft 7 in dimension's extension lines
	"line": ((600, 2398.5), (1660, 2401.0), 100.0)}            # the horizontal reference line, WL 100, a little askew
MODEL = {"file": "dticada073442.pdf", "page": 12, "ink": 128,
	"muzzle": (1737.5, 124.0), "tail": (2861.0, 761.0),        # model stations 6.20 and 38.05, side view
	"plan": (1728.5, 124.0), "plan_tail": (2858.0, 761.0),     # the same in the plan: the tail cone's end
	"tips": (254.0, 1503.0), "span": 690.0}                    # the plan's wing tips, 34.50 in on the model


def scan(sheet):
	with tempfile.TemporaryDirectory() as folder:
		subprocess.run(["pdfimages", "-f", str(sheet["page"]), "-l", str(sheet["page"]), "-png", str(DOCUMENTS / sheet["file"]), folder + "/figure"], check=True)
		return np.array(Image.open(sorted(Path(folder).glob("figure*.png"))[0]).convert("L")) < sheet["ink"]


def edge(ink, x, start, stop):
	"""The middle of the first inked run down (or up) a column, or None."""
	step = 1 if stop > start else -1
	hits = np.flatnonzero(ink[start:stop:step, x])
	if len(hits) == 0:
		return None
	last = hits[0]
	while last + 1 in hits[:12]:
		last += 1
	return start + step * (hits[0] + min(last, hits[0] + 4)) / 2


def run(ink, xs, start, stop, place):
	out = []
	for x in xs:
		y = edge(ink, x, start, stop)
		if y is not None:
			out.append(place(x, y))
	return [[round(a, 2), round(b, 2)] for a, b in out]


def article():
	ink = scan(ARTICLE)
	(a, fa), (b, fb) = ARTICLE["nose"], ARTICLE["tail"]
	inch = (fb - fa) / (b - a)
	(x0, y0), (x1, y1), level = ARTICLE["line"]
	place = lambda x, y: (fa + (x - a) * inch, level + (y0 + (x - x0) * (y1 - y0) / (x1 - x0) - y) * inch)
	return ink, inch, place


def model(water=0.0):
	ink = scan(MODEL)
	(a, fa), (b, fb) = MODEL["muzzle"], MODEL["tail"]
	across, up = (fb - fa) / (b - a), MODEL["span"] / (MODEL["tips"][1] - MODEL["tips"][0])
	side = lambda x, y: (fa + (x - a) * across, water - y * up)
	(c, fc), (d, fd) = MODEL["plan"], MODEL["plan_tail"]
	middle = (MODEL["tips"][0] + MODEL["tips"][1]) / 2
	plan = lambda x, y: (fc + (x - c) * (fd - fc) / (d - c), (y - middle) * up)
	return ink, (across, up), side, plan


def main():
	ink, inch, place = article()
	out = {"article": {"inch": round(inch, 4), "top": run(ink, range(596, 1190), 2300, 2470, place), "bottom": run(ink, range(596, 1420), 2475, 2400, place)}}
	ink, (across, up), side, plan = model()
	top = run(ink, range(1752, 2408), 1750, 1925, side)
	bottom = run(ink, range(1752, 2700), 1932, 1850, side)
	# its heights are its own: laid on the other drawing's spine and belly, FS 330 to 480
	spine = lambda line, lo, hi: np.median([w for s, w in line if lo < s < hi])
	water = np.mean([spine(out["article"][k], lo, hi) - spine(l, lo, hi) for k, l, lo, hi in (("top", top, 400, 470), ("bottom", bottom, 300, 330))])
	out["model"] = {"across": round(across, 4), "up": round(up, 4), "water": round(float(water), 1),
		"top": [[s, round(w + water, 2)] for s, w in top], "bottom": [[s, round(w + water, 2)] for s, w in bottom],
		"port": run(ink, range(1736, 2862), 790, 880, plan), "starboard": run(ink, range(1736, 2862), 970, 882, plan)}
	for name, line in ((f"{k} {n}", v) for k, d in out.items() for n, v in d.items() if isinstance(v, list)):
		print(name, len(line))
		at = np.array(line)
		print("   ", "  ".join(f"{s:.0f}:{np.median(at[np.abs(at[:, 0] - s) < 1.5, 1]):.1f}" for s in range(130, 761, 15) if (np.abs(at[:, 0] - s) < 1.5).any()))
	if len(sys.argv) > 1:
		Path(sys.argv[1]).write_text(json.dumps(out))


if __name__ == "__main__":
	main()
