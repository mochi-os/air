# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures the built HARM launcher back against launcher.json: its lugs against the standard and the
# outline the photos gave, its box, skirt and tracks against the outlines the photos gave, and every place its points file names against the part
# standing there. On a painted build, every face finds its own paint in the atlas. Every cited size is measured or exempt
# with the reason. Exits non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py lau118 MODEL.glb POINTS.json
import importlib.util, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402


def module(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	made = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(made)
	return made


racks = module("racks_check", HERE.parent / "racks/check.py")
FACTS = json.loads((HERE / "launcher.json").read_text())
INCH, value = racks.INCH, racks.value
# What no source or photo shows is guessed without asking (user, 2026-12-21): every text of the facts saying so (verify's
# GUESS words) is listed here with how many guesses it holds and what was guessed, or test_check fails
GUESSES = {
	"layout.lau118.gravity.guessed": (1, "the balance point: near the middle of its length and at mid height of the box"),
	"layout.lau118.tracks.measured": (1, "the forward track's slot and groove, and how narrow the aft one's web is, both to fit the missile's hangers"),
	"layout.lau118.umbilical.measured": (1, "how far across the plug, conduit and block reach"),
	"layout.lau118.connectors.measured": (1, "what stands in the two aircraft connectors"),
	"layout.lau118.heads.measured": (1, "how far across the forward fairing's top its three screws stand"),
	"layout.lau118.finishes.guessed": (1, "how rough and how metallic each finish is"),
	"layout.lau118.wear.measured": (1, "how much dirt, chipping and mottle"),
}
EXEMPT = {
	"weight": "a weight, not a shape: the jet's store catalogue takes it",
}


class Sheet(racks.Sheet):
	# the rack checker's sheet, over this launcher's facts
	def __init__(self, kind, glb, points):
		self.kind, self.rows = kind, []
		self.model, self.document = verify.Model(glb), json.loads(Path(points).read_text())
		self.points, self.facts, self.layout = self.document["points"], racks.leaves(FACTS[kind], kind), {k: value(v) for k, v in FACTS["layout"][kind].items()}
		self.body = self.parts()["body"]

	def at(self, station, up, right=0.0):
		# the model's axes of a place in the facts' frame
		centre = self.layout["gravity"]
		return np.array([(centre[0] - station) * INCH, (up - centre[1]) * INCH, right * INCH])

	def section(self, station):
		# the cut across it there, as (right, up) in the facts' frame, inches
		cut = verify.cut(self.body, self.at(station, 0), (1, 0, 0)).reshape(-1, 3)
		return np.stack([cut[:, 2] / INCH, cut[:, 1] / INCH + self.layout["gravity"][1]], -1)

	def heights(self, station, right):
		# every height its skin crosses there, that far to the right, inches in the facts' frame
		ends = self.section(station).reshape(-1, 2, 2)
		return np.array([a[1] + (b[1] - a[1]) * (right - a[0]) / (b[0] - a[0]) for a, b in ends if min(a[0], b[0]) <= right <= max(a[0], b[0]) and abs(a[0] - b[0]) > 1e-9])


def straight(knots, station):
	return float(np.interp(station, *np.transpose(knots)))


def reach(values, pick):
	return pick(values) if len(values) else math.nan


def lugs(sheet, crown):
	# The pair of suspension lugs, all that stands clear of the skirt's crown near the middle; and their middles, the
	# forward one's first
	form, whole = sheet.layout["lug"], sheet.body.reshape(-1, 3)
	standing = whole[(whole[:, 1] > crown + 0.9 * INCH) & (np.abs(whole[:, 2]) < 2 * INCH)]
	order = np.sort(standing[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	pair = [standing[standing[:, 0] > split], standing[standing[:, 0] <= split]]
	centres = [(p[:, 0].min() + p[:, 0].max()) / 2 if len(p) else math.nan for p in pair]
	sheet.cited("spacing", "the lugs' centres apart", (centres[0] - centres[1]) / INCH, 0.05)
	for i, name in enumerate(("forward", "aft")):
		sheet.cited("lug.height", f"the {name} lug's top over the crown", (reach(pair[i][:, 1], np.max) - crown) / INCH, 0.03)
		near = sheet.body[(np.abs(sheet.body[:, :, 0] - centres[i]) < 1.8 * INCH).all(1) & (np.abs(sheet.body[:, :, 2]) < 1.8 * INCH).all(1) & (sheet.body[:, :, 1] > crown + 0.03 * INCH).any(1)]
		bar = verify.cut(near, (0, 0, 0.0001), (0, 0, 1)).reshape(-1, 3)
		bar = bar[bar[:, 1] > crown + 0.6 * INCH]
		sheet.cited("lug.crossbar", f"the {name} lug's crossbar over the crown", (reach(bar[:, 1], np.min) - crown) / INCH, 0.04)
		for high in (0.3, 0.9, 1.65):
			cut = verify.cut(near, (0, crown + high * INCH, 0), (0, 1, 0)).reshape(-1, 3)
			sheet.result("layout.lug", f"the {name} lug across, {high} in up", straight(form["wide"], high), reach(cut[:, 2], np.ptp) / INCH, 0.05)
			sheet.result("layout.lug", f"the {name} lug fore and aft, {high} in up", straight(form["deep"], high), reach(cut[:, 0], np.ptp) / INCH, 0.06)
			if high < form["eye"][-1][0]:
				sheet.result("layout.lug", f"across the {name} lug's eye, {high} in up", straight(form["eye"], high), 2 * reach(np.abs(cut[:, 2]), np.min) / INCH, 0.03)
	return centres


def launcher(sheet):
	layout, box, skirt = sheet.layout, sheet.layout["box"], sheet.layout["skirt"]
	whole = sheet.body.reshape(-1, 3)
	crown = sheet.at(0, layout["mount"][1])[1]
	centres = lugs(sheet, crown)
	# the box and its fairings: a cut in each stretch between the photos' knots, clear of what stands on it
	for name, station in (("the forward fairing", 74.5), ("the box between the tracks", 111.3), ("the after fairing", 130.0)):
		cut = sheet.section(station)
		side = cut[(cut[:, 1] < 10.9) & (cut[:, 1] > straight(box["foot"], station) + 0.3)]
		sheet.result("layout.box", f"across {name}", 2 * straight(box["wide"], station), 2 * reach(np.abs(side[:, 0]), np.median), 0.06)
		sheet.result("layout.box", f"the foot of {name}, over the missile's axis", straight(box["foot"], station), reach(sheet.heights(station, 0.01), np.min), 0.05)
		if not skirt["stations"][0] < station < skirt["stations"][1]:
			sheet.result("layout.box", f"the top of {name}, over the missile's axis", straight(box["top"], station), reach(cut[:, 1], np.max), 0.05)
	# the skirt: its crown, its edges and the arch a pylon's sway braces bear on
	cut, across = sheet.section(94.0), 2 * max(p[0] for p in skirt["half"])
	sheet.result("layout.skirt", "across the skirt", across, np.ptp(cut[:, 0]), 0.03)
	sheet.result("layout.skirt", "the skirt's crown, over the missile's axis", layout["mount"][1], cut[:, 1].max(), 0.03)
	edge = whole[np.abs(whole[:, 2]) > 5.3 * INCH]
	for way, pick, k in (("forward", np.max, 0), ("after", np.min, 1)):
		sheet.result("layout.skirt", f"the skirt's {way} edge, aft of the missile's nose", skirt["stations"][k], layout["gravity"][0] - reach(edge[:, 0], pick) / INCH, 0.03)
	# the tracks the missile hangs from: how wide, how low and where each begins and ends
	for name, track in layout["tracks"].items():
		wide, low = max(y for y, _ in track["section"]), min(z for _, z in track["section"])
		ends = [s for s, _ in track["wide"]]
		cut = sheet.section(ends[-1] - 3)
		foot = cut[cut[:, 1] < low + 0.7]
		sheet.result("layout.tracks", f"across the {name} track", 2 * wide, reach(foot[:, 0], np.ptp), 0.03)
		sheet.result("layout.tracks", f"the {name} track's foot, over the missile's axis", low, reach(foot[:, 1], np.min), 0.03)
		near = whole[(np.abs(whole[:, 1] - sheet.at(0, low)[1]) < 0.02 * INCH) & (np.abs(whole[:, 2]) < 2 * INCH)]
		stations = layout["gravity"][0] - near[:, 0] / INCH
		stations = stations[(stations > ends[0] - 2) & (stations < ends[-1] + 2)]
		sheet.result("layout.tracks", f"the {name} track's front at its foot, aft of the missile's nose", ends[0], reach(stations, np.min), 0.05)
		high = max(z for _, z in track["section"])
		sheet.result("layout.tracks", f"the {name} track's end at its foot, aft of the missile's nose", ends[-1] + track["lean"] * (high - low), reach(stations, np.max), 0.05)
	# the points file: every place it names, on the part that stands there
	p, front, back = sheet.points, whole[:, 0].max(), whole[:, 0].min()
	sheet.placed("gravity", "on the origin", (0, 0, 0))
	sheet.placed("mount", "on the skirt's crown between the lugs", ((centres[0] + centres[1]) / 2, crown, 0))
	for i, name in enumerate(("forward", "aft")):
		sheet.result("points", f"the points file's {name} lug off its lug", 0.0, float(np.linalg.norm(np.subtract(p["lugs"][i], (centres[i], crown, 0)))) / INCH, 0.03)
	for name, end in (("nose", front), ("tail", back)):
		sheet.result("points", f"the points file's {name} off its end", 0.0, abs(p[name][0] - end) / INCH, 0.03)
	sheet.result("points", "its length, nose to tail", (front - back) / INCH, p["length"] / INCH, 0.03)
	sheet.result("points", "its width, across the skirt", np.ptp(whole[:, 2]) / INCH, p["width"] / INCH, 0.03)
	for ahead, behind in p["shelves"].values():
		sheet.result("points", "the skirt's two ends, along x", sum(abs(a - reach(edge[:, 0], pick)) for a, pick in ((ahead, np.max), (behind, np.min))) / INCH, 0.0, 0.05)
		for out, drop in p["arch"][1:-1]:
			high = reach(sheet.heights(layout["gravity"][0] - (ahead + behind) / 2 / INCH, out / INCH), np.max)
			sheet.result("points", f"the skirt's face {out / INCH:.1f} in out, under its crown", -drop / INCH, layout["mount"][1] - high, 0.03)
	seat = p["seats"]["centre"]
	low = min(z for _, z in layout["tracks"]["aft"]["section"])
	sheet.result("points", "a hung missile's skin under the after track's foot", low - layout["seat"][1], reach(sheet.section(122.0)[:, 1], np.min) - layout["gravity"][1] - seat["top"][1] / INCH, 0.03)
	sheet.result("points", "the seat's forward and up, off the model's own", 0.0, float(np.linalg.norm(np.subtract(seat["forward"], (1, 0, 0))) + np.linalg.norm(np.subtract(seat["up"], (0, 1, 0)))), 0.0)


def measure(kind, glb, points):
	sheet = Sheet(kind, glb, points)
	launcher(sheet)
	size = racks.picture(glb)
	if size:
		racks.atlas(sheet, size)
	return sheet.rows


failed = racks.failed


def unaccounted(kind, rows):
	seen = {r["fact"] for r in rows}
	return [k for k in racks.leaves(FACTS[kind], kind) if k not in seen and k.split(".", 1)[1] not in EXEMPT]


def main():
	kind, glb, points = sys.argv[1:4]
	rows = measure(kind, glb, points)
	failures = [r for r in rows if failed(r)]
	for r in rows:
		miss = r["measured"] - r["expected"]
		off = f"{miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})" if r["unit"] == "in" else f"{miss:+.0f}"
		print(f"{'FAIL' if r in failures else 'ok':5s} {r['fact']:22s} {r['what']:66s} {r['expected']:9.3f} {r['measured']:9.3f} {r['unit']}, off {off}")
	missing = unaccounted(kind, rows)
	for name in missing:
		print(f"FAIL  {name}: neither measured nor exempt")
	print(f"{len(rows)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
