# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built PL-10, PL-15 or YJ-83K back against its cited sizes, by the
# shared missiles' check (../../missiles/check.py), and its fins' tips and lugs'
# places against facts.json's; looks for places that wear each other's paint;
# and holds the facts' guesses to the ledger below.
#
# usage: python3 -I check.py MISSILE MODEL.glb POINTS.json
#        python3 -I check.py ledger
import importlib.util, json, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "verify"), str(HERE.parents[1])]
from convert import INCH, converted  # noqa: E402
from islands import doubled  # noqa: E402
from merge import pieces, read  # noqa: E402
import model as verify  # noqa: E402

_spec = importlib.util.spec_from_file_location("shared", HERE.parents[1] / "missiles" / "check.py")
shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shared)
FACTS = json.loads((HERE / "facts.json").read_text())
shared.FACTS = converted(FACTS)

# What the facts guess, by missile and entry
GUESSES = {
	"pl10": {"gravity": "that the crossed ring on its side marks its centre of gravity", "profile": "its base, which the launcher hides", "wings": "their thickness", "fins": "their thickness",
		"nozzle": "all of it", "finishes": "the sheen of the shoes and bearings, and the seeker's colours", "surface": "how smooth and how metallic each finish is", "fittings": "the shoes' section, and the depths of the seeker behind the window"},
	"pl15": {"gravity": "that the crossed ring on its side marks its centre of gravity", "profile": "its end's rounding", "wings": "their thickness", "fins": "their thickness",
		"nozzle": "its depth and throat", "finishes": "the sheen of the shoes and bearings", "surface": "how smooth and how metallic each finish is", "fittings": "the shoes' section and the ends of the cover under it"},
	"yj83k": {"gravity": "midway between its lugs", "profile": "its last 125 mm", "wings": "their thickness, and that they do not fold", "fins": "their thickness", "surface": "how smooth and how metallic each finish is", "nozzle": "a turbojet's pipe in the flat base", "finishes": "the lugs' metal", "fittings": "the lugs' form", "markings": "three of its seams"},
}


def ledger():
	missed = 0
	for name, layout in FACTS["layout"].items():
		if name == "wear":
			continue
		found = {k for k, v in layout.items() if isinstance(v, dict) and "guess" in json.dumps(v).lower()}
		for k in sorted(found ^ set(GUESSES[name])):
			missed += 1
			print(f"FAIL  {name}.{k}: {'a guess not in the ledger' if k in found else 'in the ledger, no guess in the facts'}")
	print(f"{missed} guesses and ledger apart")
	return missed


def placed(missile, glb, points):
	# The fins' tips, and each lug: metal standing off the top of the body where the facts place it, millimetres
	document = json.loads(Path(points).read_text())
	parts = verify.Model(glb).parts(verify.pose(document["joints"], {}))
	layout, nose = FACTS["layout"][missile], document["points"]["nose"][0]
	out = []
	for kind, names in (("wings", "wing_"), ("fins", "fin_")):
		found = [parts[n].reshape(-1, 3) for n in sorted(parts) if n.startswith(names)]
		tip = max(r for _, r in layout[kind]["value"]["outline"])
		reach = [1000 * np.hypot(p[:, 1], p[:, 2]).max() for p in found] or [float("nan")]
		out.append((f"{kind}: how far the {len(found)} tips reach", tip, min(reach), 2.0))
		out.append((f"{kind}: the furthest of them", tip, max(reach), 2.0))
	metal = parts["fittings"].reshape(-1, 3) * 1000
	station, top = 1000 * nose - metal[:, 0], metal[:, 1]
	radius = FACTS[missile]["diameter"]["value"] / 2
	for lug in layout["lugs"]["value"]:
		near = top[np.abs(station - lug) < 60]
		out.append((f"lug at {lug:.0f}: at least 5 mm of it stands off the body", 1, float(len(near) > 0 and near.max() > radius + 5), 0))
	return out


def worn(missile, glb):
	# The area wearing paint another place wears too, square centimetres: nothing may lie on another's texels
	document, data = read(glb)
	painted = [corners for _, k, corners in pieces(document, data, set()) if "baseColorTexture" in document["materials"][k].get("pbrMetallicRoughness", {})]
	places, sheet = (np.concatenate([corners[field] for corners in painted]) for field in (0, 2)) if painted else ([], [])
	area = doubled(places, sheet, FACTS["layout"][missile]["atlas"]["value"]) * 1e4 if painted else float("nan")
	return [(f"atlas: the area of {len(places)} faces wearing another place's paint, cm2", 0, area, 0.5)]


def main():
	if sys.argv[1] == "ledger":
		sys.exit(1 if ledger() else 0)
	missile, glb, points = sys.argv[1:4]
	results = shared.measure(missile, glb, points)
	rows = [(r["fact"] + ": " + r["what"], r["expected"] * INCH, r["measured"] * INCH, r["tolerance"] * INCH) for r in results] + placed(missile, glb, points) + worn(missile, glb)
	failures = 0
	for what, expected, measured, tolerance in rows:
		good = abs(measured - expected) <= tolerance + 1e-6      # nothing measured is NaN, which fails
		failures += not good
		print(f"{'ok' if good else 'FAIL':5s} {missile} {what:60s} {expected:9.1f} {measured:9.1f} (+-{tolerance:.1f})")
	missing = shared.unaccounted(missile, results)
	for name in missing:
		print(f"FAIL  {missile}.{name}: neither measured nor exempt")
	print(f"{len(rows)} measurements, {failures} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
