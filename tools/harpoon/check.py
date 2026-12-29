# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built Harpoon back against its cited sizes by the shared missiles' check (../missiles/check.py), and its
# lugs, wings, fins, intake and what stands off its skin against facts.json's. Every cited size is measured or exempt with
# the reason. Exits non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py KIND MODEL.glb POINTS.json   (KIND: agm84d)
import importlib.util, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
from convert import KINDS, converted, strip, value  # noqa: E402
import model as verify  # noqa: E402

spec = importlib.util.spec_from_file_location("missiles_check", HERE.parent / "missiles/check.py")
missiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(missiles)
FACTS = json.loads((HERE / "facts.json").read_text())
missiles.FACTS = converted(FACTS)
INCH = 0.0254
# What no source or photo shows is guessed without asking (user, 2026-12-21): every text of the facts saying so (verify's
# GUESS words, or a "guessed" key) is listed here with how many guesses it holds and what was guessed, or test_check fails
GUESSES = {
	"layout.agm84d.gravity.guessed": (1, "its centre of gravity, midway between its lugs"),
	"layout.agm84d.ramp.guessed": (1, "how deep the intake's ramp is let in"),
	"layout.agm84d.wings.guessed": (1, "how far back a wing reaches its full thickness"),
	"layout.agm84d.fins.guessed": (1, "the fins' thickness, in the wings' proportion"),
	"layout.agm84d.nozzle.guessed": (1, "how far the tail's opening runs in and narrows"),
	"layout.agm84d.finishes.guessed": (1, "the lugs' and screws' sheen"),
	"layout.agm84d.surface.guessed": (1, "how rough and how metallic each finish is"),
	"layout.agm84d.fittings.guessed": (1, "how proud the thin plates and screws stand and the spine's section"),
	"layout.agm84d.markings.guessed": (1, "the starboard panels a tripod hides, as the port's, and what the smallest lettering says"),
}


def measure(kind, glb, points):
	rows = missiles.measure(kind, glb, points)
	document = json.loads(Path(points).read_text())
	made, pose = verify.Model(glb), verify.pose(document["joints"], {})
	parts = made.parts(pose)
	layout, nose = missiles.FACTS["layout"][kind], document["points"]["nose"][0] / INCH
	pieces = {f["name"]: f for f in value(FACTS["layout"][kind]["fittings"])}
	zero = value(FACTS["layout"][kind]["zero"])
	fittings, body = parts["fittings"].reshape(-1, 3) / INCH, parts["body"]
	station, off = nose - fittings[:, 0], np.hypot(fittings[:, 1], fittings[:, 2])

	def result(name, what, expected, measured, tolerance):
		rows.append({"fact": name, "what": what, "expected": round(float(expected), 3), "measured": round(float(measured), 3), "tolerance": tolerance})

	for part in ("wing", "fin"):
		tips = [np.hypot(p[:, 1], p[:, 2]).max() / INCH for p in (parts[n].reshape(-1, 3) for n in sorted(parts) if n.startswith(part + "_"))]
		tip = max(r for _, r in layout[part + "s"]["outline"])
		result(f"layout.{part}s", f"how many {part}s it has", 4, len(tips), 0)
		for way, pick in (("nearest", min), ("furthest", max)):
			result(f"layout.{part}s", f"the {way} of the {part}s' tips off the axis", tip, pick(tips, default=math.nan), 0.05)
	# each lug is all that stands higher off the top than the wings' roots do near its station
	middles, crowns = [], {name: strip(pieces[f"lug_{name}"]["bail"], pieces[f"lug_{name}"]["wide"]) for name in ("fore", "aft")}
	for name, lug in zip(("fore", "aft"), layout["lugs"]):
		bail = fittings[(np.abs(station - lug) < 1.5) & (fittings[:, 1] > 8.0) & (np.abs(fittings[:, 2]) < 1.5)]
		middles.append(nose - (bail[:, 0].min() + bail[:, 0].max()) / 2 if len(bail) else math.nan)
		result("layout.lugs", f"the {name} lug's station, aft of the nose", lug, middles[-1], 0.03)
		result("layout.fittings", f"the {name} lug's top off the axis", max(h for _, h in crowns[name]), bail[:, 1].max() if len(bail) else math.nan, 0.03)
	result("layout.lugs", "the lugs apart", 30.0, middles[1] - middles[0], 0.03)
	# the intake's ramp: how far its floor lies in from the skin where it is deepest, and that it starts level with it
	radius = value(FACTS[kind]["diameter"]) / 2
	rows_of = layout["ramp"]["rows"]
	for at, deep in ((rows_of[2][0], rows_of[2][2]), (rows_of[0][0] - 1.0, 0.0)):
		ring = verify.cut(body, ((nose - at) * INCH, 0, 0), (1, 0, 0)).reshape(-1, 3) / INCH
		floor = ring[(np.abs(ring[:, 2]) < 1.5) & (ring[:, 1] < 0)]
		result("layout.ramp", f"the belly let in {at:.1f} in aft of the nose", deep, radius - np.hypot(floor[:, 1], floor[:, 2]).min() if len(floor) else math.nan, 0.03)
	highest = lambda rows, k: (lambda row: (row[0], row[k]))(max(rows, key=lambda r: r[k]))
	swell = highest(pieces["intake"]["bulge"], 1)
	for what, (at, high), side in (("the intake's fairing", (swell[0], radius + swell[1]), -1), ("the altimeter's housing", highest(pieces["altimeter"]["housing"]["flank"], 1), -1), ("the spine", highest(pieces["spine"]["ridge"], 3), 1)):
		near = fittings[(np.abs(station - (at - zero)) < 0.6) & (fittings[:, 1] * side > 0) & (np.abs(fittings[:, 2]) < 3.3)]
		result("layout.fittings", f"{what} off the axis at its highest", high, np.abs(near[:, 1]).max() if len(near) else math.nan, 0.05)
	# the altimeter's window at the bottom of its well, midway along it
	well = pieces["altimeter"]["housing"]
	glass = verify.cut(made.parts(pose, materials=["window"])["fittings"], ((nose - (sum(well["window"]) / 2 - zero)) * INCH, 0, 0), (1, 0, 0)).reshape(-1, 3) / INCH
	result("layout.fittings", "the altimeter's window off the axis", well["middle"][1][1] + 0.02, np.hypot(glass[:, 1], glass[:, 2]).max() if len(glass) else math.nan, 0.03)
	tallest = max(math.hypot(*p) for crown in crowns.values() for p in crown)
	result("layout.fittings", "how far anything on the body reaches off the axis", tallest, off.max(), 0.08)
	return rows


failed = missiles.failed


def unaccounted(kind, rows):
	return missiles.unaccounted(kind, rows)


def main():
	kind, glb, points = sys.argv[1:4]
	rows = measure(kind, glb, points)
	failures = [r for r in rows if failed(r)]
	for r in rows:
		miss = r["measured"] - r["expected"]
		print(f"{'FAIL' if r in failures else 'ok':5s} {r['fact']:16s} {r['what']:56s} {r['expected']:9.3f} {r['measured']:9.3f} in, off {miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})")
	missing = unaccounted(kind, rows)
	for name in missing:
		print(f"FAIL  {name}: neither measured nor exempt")
	print(f"{len(rows)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
