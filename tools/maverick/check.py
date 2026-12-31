# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built Maverick or its launcher back against its cited sizes: a missile by the shared missiles' check
# (../missiles/check.py), and its fins' reach, launch shoes and bands against facts.json's; the LAU-117 by its shape alone,
# its lugs, its rail and where its points file puts everything it names (launcher.json). On a painted build, every face
# finds its own paint in the atlas (../racks/check.py). Every cited size is measured or exempt with the reason. Exits
# non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py KIND MODEL.glb POINTS.json   (KIND: agm65d, agm65e, agm65g, agm65h, agm65l, lau117)
import importlib.util, json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]
from convert import KINDS, converted, value  # noqa: E402
import model as verify  # noqa: E402


def module(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	made = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(made)
	return made


missiles, racks = module("missiles_check", HERE.parent / "missiles/check.py"), module("racks_check", HERE.parent / "racks/check.py")
FACTS, LAUNCHER = (json.loads((HERE / name).read_text()) for name in ("facts.json", "launcher.json"))
missiles.FACTS = converted(FACTS)
INCH = 0.0254
# What no source or photo shows is guessed without asking (user, 2026-12-21): every text of the facts saying so (verify's
# GUESS words) is listed here with how many guesses it holds and what was guessed, or test_check fails
GUESSES = {
	"facts.json": {
		"agm65l.gravity.where": (1, "the L's centre of gravity: the A's and B's, whose rounds it is made from"),
		"agm65l.weight.where": (1, "the L's weight, the same way"),
		"agm65e.gravity.where": (1, "the E's centre of gravity: the G's, which carries the same warhead"),
		"layout.body.wings.measured": (2, "the wings' thickness and bevel, from thin edges in two photos, and how hollow their roots' fillets are"),
		"layout.body.fins.measured": (1, "the fins' and their bosses' thickness, from the edges in one photo"),
		"layout.body.nozzle.measured": (1, "how deep the open tail runs before the gear in it closes it"),
		"layout.body.fittings.measured": (1, "where the gear in the open tail stands: placed by eye from three photos"),
		"layout.body.surface.measured": (1, "how rough and how metallic each finish is, which no photo gives without its lighting"),
		"layout.body.markings.measured": (2, "the fasteners of the side no photo sees near, as the seen one's mirror"),
		"layout.agm65d.finishes.measured": (1, "the sheen of the bare metals and the dome"),
		"layout.agm65d.fittings.measured": (2, "how proud the clamp ring stands, and where the olive under the grey ends on the right"),
		"layout.agm65h.finishes.measured": (1, "the camera's lens: the photo sees only the sky in the window"),
		"layout.agm65h.bands.measured": (1, "the warhead's band, as the D's"),
		"layout.agm65h.fittings.measured": (1, "the camera behind the window: a lens in a dark housing"),
		"layout.agm65h.markings.measured": (1, "all behind the nose, as the D's"),
		"layout.agm65l.finishes.measured": (1, "the lens's copper violet"),
		"layout.agm65l.fittings.measured": (1, "the lens's size and depth behind the glass"),
		"layout.agm65l.markings.measured": (1, "the small lettering's words"),
		"layout.agm65e.finishes.measured": (1, "the bare metals' sheen"),
		"layout.agm65e.fittings.measured": (1, "how deep the ring, dish and detector sit behind the dome"),
		"layout.agm65e.markings.measured": (1, "the small lettering's words"),
		"layout.agm65g.finishes.measured": (1, "that the bands' colours are the E's"),
		"layout.agm65g.fittings.measured": (1, "how proud the clamp ring stands"),
		"layout.agm65g.markings.measured": (1, "the small lettering's words"),
	},
	"launcher.json": {
		"layout.lau117.finishes.guessed": (1, "how rough and how metallic each finish is"),
		"layout.lau117.gravity.guessed": (1, "the balance point: ahead of its middle, as its two shelves and lugs stand"),
		"layout.lau117.web.measured": (1, "how deep the panels the shelves' bolts stand in are let in"),
		"layout.lau117.rail.measured": (1, "the slot between the rail's two sides"),
		"layout.lau117.plates.guessed": (1, "the restraint's and the pylon connector's plates: scaled off the Navy's drawing, their heights guessed"),
		"layout.lau117.sockets.guessed": (1, "the wells for lugs 14 in apart and the connector's plugs, scaled off the same drawing"),
		"layout.lau117.umbilical.measured": (1, "its housing's starboard side, as the port"),
		"layout.lau117.markings.measured": (1, "the starboard lettering, as the port"),
		"layout.lau117.label.guessed": (1, "the small print's panel, whose words no photo resolves"),
		"layout.lau117.finishes.measured": (1, "the housing's, bare parts' and lugs' shades"),
		"layout.lau117.wear.measured": (1, "how much dirt and wear"),
	},
}
LAUNCHER_EXEMPT = {
	"lau117.weight": "a weight, not a shape: the jet's store catalogue takes it",
	"lau117.lug.corner": "part of the outline ../bombs/test_build.py holds to the same drawing",
	"lau117.lug.draft": "part of the outline ../bombs/test_build.py holds to the same drawing",
	"lau117.lug.flare": "part of the outline ../bombs/test_build.py holds to the same drawing",
	"lau117.lug.shoulder": "part of the outline ../bombs/test_build.py holds to the same drawing",
}


def row(kind, fact, what, expected, measured, tolerance, unit="in"):
	return {"fact": f"{kind}.{fact}", "what": what, "expected": round(float(expected), 3), "measured": round(float(measured), 3), "tolerance": tolerance, "unit": unit}


def missile(kind, glb, points):
	rows = [row(kind, r["fact"], r["what"], r["expected"], r["measured"], r["tolerance"]) for r in missiles.measure(kind, glb, points)]
	document = json.loads(Path(points).read_text())
	parts = verify.Model(glb).parts(verify.pose(document["joints"], {}))
	layout, nose = missiles.FACTS["layout"][kind], document["points"]["nose"][0]
	fins = [parts[n].reshape(-1, 3) for n in sorted(parts) if n.startswith("fin_")]
	reach = [np.hypot(p[:, 1], p[:, 2]).max() / INCH for p in fins] or [math.nan]
	tip = max(r for _, r in layout["fins"]["outline"])
	rows += [row(kind, "layout.fins", f"the {way} of the fins' tips off the axis", tip, pick(reach), 0.05) for way, pick in (("nearest", min), ("furthest", max))]
	rows.append(row(kind, "layout.fins", "how many fins it has", 4, len(fins), 0, "fins"))
	# the launch shoes: what stands highest off the body is their crowns, on both sides, along each pair
	metal = parts["fittings"].reshape(-1, 3) / INCH
	station = nose / INCH - metal[:, 0]
	for lug, reach in zip(layout["lugs"], (4.5, 15.0)):
		for side, name in ((1, "right"), (-1, "left")):
			near = metal[(np.abs(station - lug) < reach) & (metal[:, 2] * side > 1)]
			rows.append(row(kind, "layout.shoes", f"the {name} shoe about {lug:.0f} in, its crown over the axis", 7.47, near[:, 1].max() if len(near) else math.nan, 0.03))
			high = near[near[:, 1] > 6.2]
			rows.append(row(kind, "layout.shoes", f"the {name} shoe about {lug:.0f} in, its hook in from the middle", 2.12, np.abs(high[:, 2]).min() if len(high) else math.nan, 0.03))
	return rows


def launcher(kind, glb, points):
	facts, layout = racks.leaves(LAUNCHER[kind], kind), {k: value(v) for k, v in LAUNCHER["layout"][kind].items()}
	document = json.loads(Path(points).read_text())
	body = verify.Model(glb).parts(verify.pose(document["joints"], {}))["body"]
	p, whole = document["points"], body.reshape(-1, 3)
	centre = layout["gravity"]
	at = lambda station, up: np.array([(centre[0] - station) * INCH, (up - centre[1]) * INCH, 0.0])
	rows = []
	cited = lambda fact, what, measured, tolerance: rows.append(row(kind, fact, what, facts[f"{kind}.{fact}"], measured, tolerance))
	placed = lambda name, what, place: rows.append(row(kind, "points", f"the points file's {name} off {what}", 0.0, np.linalg.norm(np.subtract(p[name], place)) / INCH, 0.03))
	front, back = whole[:, 0].max(), whole[:, 0].min()
	# the umbilical's knob reaches past the tail cap's end, which the maker's length runs to
	skin = whole[whole[:, 1] > at(0, layout["umbilical"]["up"][1] + 0.3)[1]]
	cited("length", "the nose's tip to the tail cap's end", np.ptp(skin[:, 0]) / INCH, 0.05)
	cited("width", "across the shelves", np.ptp(whole[:, 2]) / INCH, 0.02)
	# the crown the lugs stand on, midway between them on the forward shelf's level top
	level = verify.cut(body, (0, 0, 0.02 * INCH), (0, 0, 1)).reshape(-1, 3)
	stations = centre[0] - level[:, 0] / INCH
	flat = level[(stations > 39) & (stations < 41)]
	crown = flat[:, 1].max() if len(flat) else math.nan
	cited("height", "the shelves' crowns to the umbilical's foot", (crown - whole[:, 1].min()) / INCH, 0.35)
	standing = whole[whole[:, 1] > crown + 1.2 * INCH]
	order = np.sort(standing[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	pair = [standing[standing[:, 0] > split], standing[standing[:, 0] <= split]]   # forward first
	centres = [(q[:, 0].min() + q[:, 0].max()) / 2 if len(q) else math.nan for q in pair]
	cited("spacing", "the lugs' centres apart", (centres[0] - centres[1]) / INCH, 0.05)
	for i, name in enumerate(("forward", "aft")):
		cited("lug.height", f"the {name} lug's top over the crown", (pair[i][:, 1].max() - crown) / INCH if len(pair[i]) else math.nan, 0.03)
		near = body[(np.abs(body[:, :, 0] - centres[i]) < 1.8 * INCH).all(1) & (np.abs(body[:, :, 2]) < 1.8 * INCH).all(1) & (body[:, :, 1] > crown + 0.65 * INCH).any(1)]
		head = verify.cut(near, (0, crown + 1.1 * INCH, 0), (0, 1, 0)).reshape(-1, 3)
		cited("lug.width", f"the {name} lug across", np.ptp(head[:, 2]) / INCH if len(head) else math.nan, 0.05)
		cited("lug.eye", f"the {name} lug's eye across", 2 * np.abs(head[:, 2]).min() / INCH if len(head) else math.nan, 0.03)
		bar = verify.cut(near, (0, 0, 0.0001), (0, 0, 1)).reshape(-1, 3)
		cited("lug.crossbar", f"the {name} lug's crossbar over the crown", (bar[:, 1].min() - crown) / INCH if len(bar) else math.nan, 0.03)
		top = bar[bar[:, 1] > bar[:, 1].max() - 0.34 * INCH] if len(bar) else bar
		cited("lug.blade", f"the {name} lug's bail across its crown", np.ptp(top[:, 0]) / INCH if len(top) else math.nan, 0.05)
		rows.append(row(kind, "points", f"the points file's {name} lug off its lug", 0.0, np.linalg.norm(np.subtract(p["lugs"][i], (centres[i], crown, 0))) / INCH, 0.03))
	placed("gravity", "the origin", (0, 0, 0))
	placed("mount", "the crown between the lugs", ((centres[0] + centres[1]) / 2, crown, 0))
	rows.append(row(kind, "points", "the points file's nose off its end", 0.0, abs(p["nose"][0] - front) / INCH, 0.03))
	rows.append(row(kind, "points", "the points file's tail off the tail cap's end", 0.0, abs(p["tail"][0] - skin[:, 0].min()) / INCH, 0.03))
	# where a pylon's sway braces bear: the arch the points file gives is the built shelves'
	for name, (ahead, behind) in p["shelves"].items():
		cut = verify.cut(body, ((ahead + behind) / 2, 0, 0), (1, 0, 0)).reshape(-1, 3)
		for out, drop in p["arch"][4:-1:2]:
			near = cut[np.abs(cut[:, 2] - out) < 0.35 * INCH]
			rows.append(row(kind, "points", f"the {name} shelf's face {out / INCH:.1f} in out, under the crown", -drop / INCH, (crown - np.interp(out, *tops(near))) / INCH if len(near) else math.nan, 0.06))
	# the missile's mount hangs where the shoes run on the rail: under the flange's top by the shoe's own inside
	seat = p["seats"]["centre"]["top"]
	flange = verify.cut(body, at(60.0, 0), (1, 0, 0)).reshape(-1, 3)
	flange = flange[(np.abs(flange[:, 2]) > 2.2 * INCH) & (flange[:, 1] < at(0, 6.8)[1])]
	rows.append(row(kind, "points", "the rail's flange, its top over a hung missile's skin", layout["rail"]["bars"][0]["up"][1] - layout["seat"][1], (flange[:, 1].max() - seat[1]) / INCH if len(flange) else math.nan, 0.03))
	rows.append(row(kind, "layout.rail", "across the rail's flanges", 2 * layout["rail"]["bars"][0]["right"][1], np.ptp(flange[:, 2]) / INCH if len(flange) else math.nan, 0.03))
	return rows


def tops(cut):
	# the highest places across a cut, in order across, for a height between two
	order = np.argsort(cut[:, 2])
	across, up = cut[order, 2], cut[order, 1]
	keep = [i for i in range(len(across)) if up[i] >= up[np.abs(across - across[i]) < 1e-5].max() - 1e-9]
	return across[keep], up[keep]


def measure(kind, glb, points):
	rows = (launcher if kind == "lau117" else missile)(kind, glb, points)
	size = racks.picture(glb)
	if size and kind == "lau117":
		sheet = racks.Sheet.__new__(racks.Sheet)
		sheet.kind, sheet.rows, sheet.model = kind, rows, verify.Model(glb)
		racks.atlas(sheet, size)
	return rows


def failed(r):
	return racks.failed(r)


def unaccounted(kind, rows):
	seen = {r["fact"] for r in rows}
	if kind == "lau117":
		return [k for k in racks.leaves(LAUNCHER[kind], kind) if k not in seen and k not in LAUNCHER_EXEMPT]
	return [f"{kind}.{k}" for k in missiles.FACTS[kind] if f"{kind}.{k}" not in seen and k not in missiles.EXEMPT]


def main():
	kind, glb, points = sys.argv[1:4]
	rows = measure(kind, glb, points)
	failures = [r for r in rows if failed(r)]
	for r in rows:
		miss = r["measured"] - r["expected"]
		off = f"{miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})" if r["unit"] == "in" else f"{miss:+.0f}"
		print(f"{'FAIL' if r in failures else 'ok':5s} {r['fact']:20s} {r['what']:62s} {r['expected']:9.3f} {r['measured']:9.3f} {r['unit']}, off {off}")
	missing = unaccounted(kind, rows)
	for name in missing:
		print(f"FAIL  {name}: neither measured nor exempt")
	print(f"{len(rows)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
