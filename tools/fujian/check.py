# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The checks on the Fujian's built model and ship file: the ones any ship takes (../shipcheck.py), and her own: facts.json's sizes measured
# back off the exported triangles, and the catapults, wires, lifts, landing aid and lamps where the ship file has them. test_check.py breaks
# each in turn.
#
# usage: python3 -B check.py MODEL.glb POINTS.json [CHECK ...]
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "verify"), str(HERE.parent)]
import model as verify  # noqa: E402
import seams  # noqa: E402
import sheets  # noqa: E402
import shipcheck  # noqa: E402
from shipcheck import distance, held, struck, within  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
L = FACTS["layout"]
D = L["deck"]["height"]
SHEETS = ("deck", "hull", "sides", "island", "fittings", "gear")
PLAIN = ("glass", "lights", "net", "rail")
BLED = {"hull": 0.0002, "sides": 0.0002, "island": 0.002, "fittings": 0.002, "gear": 0.002}   # the most of each sheet that may take on another paint's colour at an eighth of its size
STRIPED = [f"catapult_{i}_deflector" for i in (1, 2, 3)]   # red and white along their edges, 0.36 m each: pink from far off
WORDS = ("bridge", "machinery", "hangar", "steering", "operations", "communications", "catapults_bow", "catapults_waist", "aids", "arresting", "magazine", "fuel")
BEARINGS = {"gun_30": 0.01, "hq10": 0.21, "decoy": 0.08}   # m from its axis: as far as each weapon's trunnions reach
SEAMS = 36   # sides another plate's corner may lie along with nothing closing the two: nine on each cannon's turntable, 16 cm long at most, the corner 0.3 mm from the side's own
LOOKS, HOLE, DEEP, WORKERS = 232, 0.15, 0.05, 4   # from how many ways holes are looked for, how much may show of a wall's back within 2 m over all of them (square metres), how far behind her nearest face, and the processes sharing them
RAMS = (0.3, 0.96, 0.09, 0.575, 0.07)   # the decoy launcher's slots: how near its axis and how far off they run, their height either side of it, how far from its middle, half their breadth (layout.decoys of the Type 055)
CANNONS = [m["name"] for m in L["mounts"] if m["kind"] == "cannon"]
# Every moving part and the node it rides on, None for the ship herself
JOINTS = {**{j["node"]: j.get("parent") for j in L["joints"]}, **{f"{m['name']}_train": None for m in L["mounts"]}, **{f"{m['name']}_elevation": f"{m['name']}_train" for m in L["mounts"]},
	**{f"{m}_{part}_elevation": f"{m}_train" for m in CANNONS for part in ("dish", "sight")}}

# What was guessed, by its text in facts.json: (how many times it says so, what and why)
GUESSES = {
	"layout.notes.deck": (1, "the deck plating's thickness, the Ford's: no view shows its edge"),
	"layout.notes.landing": (1, "the wire aimed for, the third of four: nothing published says"),
	"layout.notes.hull": (1, "her form under the water, from the bulb's crown down: round-bilged sections under her breadth at the paint edge, to her tonnage: no photo of her in dock is known"),
	"layout.notes.solids": (1, "corners hidden inside the hull or under the after sponsons, one overhang's end taken as its mirror's, and the after end of starboard's leaning wall over the gun, from port's"),
	"hull.shafts.note": (1, "how many screws: stated without a source, and never seen"),
	"arresting.target.note": (1, "which wire the hook aims for: no source names hers"),
	"layout.notes.island": (1, "the after wedge's foot, the bridge's starboard after corner, the radars' bars, what lies inside the mast's fittings: no photo reaches them"),
	"layout.notes.port": (1, "small gear between places seen and its unseen sides, the starboard quarter's stairs and nets, what lies inside the openings: no photo is near enough or from that side"),
	"layout.notes.bow": (2, "what stands inside the galleries, the anchors' shanks and crowns' far sides: seen in part or in shadow"),
	"layout.notes.starboard": (1, "the girders under the elevators' number, the machinery on the platforms, what the forward gallery holds, the after set-in wall's depth, the webs under the soffit"),
	"layout.cannon.note": (1, "the cabinet's back and doors, the aerial's back, the cover's catches, the lid's height: hidden, or seen from ahead only"),
	"layout.launcher.note": (1, "the trunnion's height, the machinery between the arms and the beam at their feet: hidden behind the arms in every view; what a tube shows once its missile has gone: no photo is near enough"),
	"layout.notes.stern": (2, "what stands inside the long opening, the drop lights on the panel: dark in every picture"),
	"layout.notes.edge": (1, "the kerb where no photo looks along it, the form of lamps only seen from above, and the far sides of what hangs on the bow gallery's wall"),
	"layout.notes.gear": (3, "the deflectors' pit and feet, the control station under the deck, the supports' height and the barricade's posts: never seen from there"),
	"layout.notes.paint": (1, "the stern's draught figures, the parking marks' numbers, fine wear and seams: too small or too far off to read"),
	"layout.notes.below": (1, "shafts, screws, rudders and bilge keels, how fast they turn and how far, and that she has no stabiliser fins: no photo shows any of them"),
	"layout.notes.aids": (1, "the lights' colours and times, the two that light her deck at night, the deck's rows, the radars' rate, the bulkheads between damage regions and what each holds: nothing published"),
	"layout.paint.colours.note": (2, "the finishes no photo shows beside a known one"),
}


def ship(model, points, pictures=None):
	out = shipcheck.Ship(model, points, JOINTS, SHEETS, PLAIN, WORDS, 9, ("hull", "island"))
	out.pictures = pictures
	return out


def top(triangles, x, z, above=-100.0):
	# The highest surface over a place in her plan, none higher than `above` if it is given
	a, b, c = (triangles[:, i][:, (0, 2)] for i in range(3))
	p = np.array([x, z], float)
	turn = lambda q, r: (r[:, 0] - q[:, 0]) * (p[1] - q[:, 1]) - (r[:, 1] - q[:, 1]) * (p[0] - q[:, 0])
	u, v, w = turn(b, c), turn(c, a), turn(a, b)
	size = u + v + w
	on = (np.abs(size) > 1e-9) & (((u >= 0) & (v >= 0) & (w >= 0)) | ((u <= 0) & (v <= 0) & (w <= 0)))
	if not on.any():
		return math.nan
	size = np.where(on, size, 1)
	return float((((u * triangles[:, 0, 1] + v * triangles[:, 1, 1] + w * triangles[:, 2, 1]) / size)[on]).max())


def check_sizes(s):
	rows, hull = [], s.parts["hull"]

	def size(what, measured, fact, slack):
		rows.append((what, abs(measured - fact) <= slack, f"{measured:.3f} m, {fact:.3f} in the facts, within {slack}"))
	outline = np.array(L["deck"]["outline"])
	level = hull[(np.abs(hull[..., 1] - D).max(1) < 0.02)]
	level = level[np.abs(np.cross(level[:, 1] - level[:, 0], level[:, 2] - level[:, 0])[:, 1]) > 0.1]   # her deck's own faces, not a lamp's that happen to lie as high
	middle = level[np.abs(level[..., 2]).min(1) < 9]
	reach = lambda v: float(np.ptp(v)) if v.size else math.nan   # nothing at the deck's height fails
	size("deck, bow to round-down", reach(middle[..., 0]), float(np.ptp(outline[:, 0])), 1.0)   # its after 0.85 m rounds down
	size("deck, port edge to starboard", reach(level[..., 2]), float(np.ptp(outline[:, 1])), 0.6)
	ends = np.unique(level.reshape(-1, 3), axis=0) if len(level) else np.full((1, 3), np.inf)
	off = np.array([np.hypot(ends[:, 0] - x, ends[:, 2] - z).min() for x, z in outline])   # to its own corners: a longer deck still lies under the old ones
	rows.append(("the deck's corners", off.max() < 0.15, f"worst {off.max() * 1000:.0f} mm at {outline[off.argmax()].tolist()}"))
	spots = [(x, z) for x, z in ((-140, 0), (-100, -10), (-60, 0), (-20, -20), (0, 10), (30, -30), (60, 20), (80, 0), (110, 5), (150, -5))]
	heights = [top(hull, x, z) for x, z in spots]
	rows.append(("the deck lies level", max(abs(h - D) for h in heights) < 0.03, f"{min(heights):.3f} to {max(heights):.3f}, {D} in the facts"))
	size("keel", float(hull[..., 1].min()), min(L["hull"]["keel"], min(p[1] for e in L["groups"]["below"]["solids"] for r in e["rings"] for p in r)), 0.03)
	half = np.array(s.points["hull"]["waterline"]["half"])
	rows.append(("waterline read off the hull", distance([[x, 0, z] for x, z in half], hull).max() < 0.06, f"{s.points['hull']['waterline']['stern']} to {s.points['hull']['waterline']['stem']}, half-breadth {half[:, 1].max():.2f}"))
	tower = [p for e in L["island"]["solids"] for r in (e["rings"][0], e["rings"][-1]) for p in r]
	off = distance(tower, s.parts["island"])
	rows.append(("the island's corners", np.quantile(off, 0.95) < 0.05, f"19 in 20 within {np.quantile(off, 0.95) * 1000:.0f} mm, worst {off.max() * 1000:.0f} of {len(off)}"))
	size("mast's head", float(s.parts["island"][..., 1].max()), max(max(p[1] for r in e["rings"] for p in r) for e in L["island"]["solids"]), 12)
	return rows


def check_gear(s):
	# What the engine and the flight core take from the ship file, where the model has it
	rows, points, still = [], s.points, s.parts["hull"]
	for c in points["catapults"]:
		n, out = f"catapult_{c['number']}", shipcheck.compass(c["heading"])
		own = s.parts[n + "_shuttle"]
		p = np.array(c["shuttle"])
		rows.append((f"{n}: the bar's seat is at the shuttle's nose", distance([p], own)[0] < 0.3 and abs(p[1] - D - 0.1) < 0.02, f"{distance([p], own)[0] * 1000:.0f} mm from it, {p[1] - D:.3f} m up"))
		way = np.array(points["joints"][n + "_shuttle"]["axis"])
		(a, b) = np.array(L["catapults"][c["number"] - 1]["track"])
		end = np.array([c["x"], c["z"]]) + (out * c["stroke"])[[0, 2]]
		along = (b - a) / np.linalg.norm(b - a)
		aside = max(abs(along[0] * (q - a)[1] - along[1] * (q - a)[0]) for q in (np.array([c["x"], c["z"]]), end))
		rows.append((f"{n}: runs down its track to its end", way @ out > 0.99999 and aside < 0.05 and (end - a) @ along <= np.linalg.norm(b - a) + 0.02, f"{aside * 1000:.0f} mm aside, {np.linalg.norm(b - end):.2f} m short of the track's end"))
		stray = abs(way[0] * along[1] - way[2] * along[0]) * points["joints"][n + "_shuttle"]["keys"][-1][1]
		rows.append((f"{n}: its shuttle keeps to its slot", stray < 0.005, f"{stray * 1000:.1f} mm beside it at the end of its stroke"))
		d = c["deflector"]
		off = np.linalg.norm(s.place[n + "_deflector"][[0, 2]] - (d["x"], d["z"]))
		wide = float(np.ptp(s.parts[n + "_deflector"][..., 2]))
		rows.append((f"{n}: its deflector's hinge and width", off < 0.05 and abs(wide - d["width"]) < 0.12, f"hinge {off * 1000:.0f} mm off, {wide:.2f} m wide"))
		flush = float(s.parts[n + "_deflector"][..., 1].max())
		rows.append((f"{n}: its deflector lies flush", -0.05 < flush - D < 0.005, f"{(flush - D) * 1000:.0f} mm"))
		rows.append((f"{n}: its shuttle's slot, holdback and pit are not decked over", top(s.parts["hull"], d["x"] - d["depth"] / 2, d["z"]) < D - 0.3, f"{top(s.parts['hull'], d['x'] - d['depth'] / 2, d['z']) - D:.2f} m"))
	for w in points["landing"]["wires"]:
		for side, end in zip(("port", "starboard"), w["ends"]):
			name = f"wire_{w['number']}_sheave_{side}"
			off = np.linalg.norm(s.place[name][[0, 2]] - np.array(end)[[0, 2]])
			rows.append((f"{name}: the wire leaves its sheave", off < 0.1, f"{off * 1000:.0f} mm"))
	outline = [tuple(p) for p in points["deck"]["outline"]]
	for e in points["elevators"]:
		name, plan = f"elevator_{e['number']}", np.array(e["outline"])
		shared = [tuple(p) in outline for p in e["outline"]]
		own = s.parts[name]
		off = max(abs(top(own, *(plan.mean(0) + (q - plan.mean(0)) * 0.96)) - D) for q in plan)
		rows.append((f"{name}: closes its notch at the deck's height", sum(shared) == 2 and off < 0.03, f"{sum(shared)} corners shared, {off * 1000:.0f} mm off the deck"))
		down = points["joints"][name]["keys"][-1][1]
		sill = min(y for c in L["cuts"] if c["name"] == "hangar_" + {1: "forward", 2: "after"}[e["number"]] for _, y, _ in c["outline"])
		rows.append((f"{name}: goes down to the hangar", abs(D - down - sill) < 0.05, f"{D - down:.2f} m up when down, the hangar's sill {sill:.2f}"))
		still = np.concatenate([t for n, t in s.parts.items() if n != name])
		about = still[((still.min(1) <= own.max((0, 1)) + 0.2) & (still.max(1) >= own.min((0, 1)) - (0.2, down + 0.2, 0.2))).all(1)]
		meets = [round(float(down * share), 2) for share in np.linspace(0.02, 1, 25) if shipcheck.touching(own - (0, down * share, 0), about)]
		rows.append((f"{name}: passes through nothing of hers on its way down", not meets, f"{len(about)} faces about it; met {meets} m down"))
	for kind, m in {m["weapon"]: m for m in points["mounts"][::-1]}.items():   # the first of each kind: the others are the same parts elsewhere
		joint, hinge, turns = points["joints"][m["elevation"]], s.place[m["elevation"]], s.parts[m["train"]]
		(x, y, z), lifts, met = joint["axis"], s.parts[m["elevation"]] - hinge, []
		for angle in np.linspace(joint["keys"][0][1], joint["keys"][-1][1], 21):
			k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]], float)
			laid = lifts @ (np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k).T + hinge
			at = np.concatenate([np.zeros((0, 3)), *shipcheck.crossings(laid, turns)]) - hinge
			off = np.linalg.norm(at @ k, axis=1)
			if kind == "decoy":   # her rams go down through two slots in the saddle's top and along them as the box rises
				near, far, high, aside, thick = RAMS
				off = off[~((off > near) & (off < far) & (np.abs(at[:, 1]) < high) & (np.abs(np.abs(at @ (x, y, z)) - aside) < thick))]
			if len(off) and off.max() > BEARINGS[kind]:
				met.append((round(math.degrees(angle)), round(float(off.max()), 2)))
		rows.append((f"{kind}: what lifts meets what turns with it only at its bearings", not met, f"degrees up and metres from the axis: {met}"))
	lens = points["lens"]
	column = [np.array(lens["position"]) + (0, lens["pitch"] * (i - (lens["cells"] - 1) / 2), 0) for i in range(lens["cells"])]
	glass = np.concatenate([lens["lights"]["datum"], column])
	off = distance(glass, still)
	rows.append(("the landing aid's lamps on the model", off.max() < 0.12, f"worst {off.max() * 1000:.0f} mm"))
	blind = struck(s.whole, np.array(glass) + np.array(lens["facing"]) * 0.05, np.repeat([[-math.cos(math.radians(3.5)), math.sin(math.radians(3.5)), 0]], len(glass), 0))
	rows.append(("the landing aid is seen from the approach", not blind.any(), f"{int(blind.sum())} of {len(glass)} lamps blind"))
	wide = [(p, float(distance([[x, (p["bottom"] + p["top"]) / 2, z] for x, z in p["outline"]], s.parts["island"]).max())) for p in points["island"]["prisms"]]
	p, off = max(wide, key=lambda w: w[1])
	rows.append(("the island's solids on the island", off < 0.6 and abs(points["island"]["mast"]["top"] - s.parts["island"][..., 1].max()) < 0.05, f"{len(wide)}, worst {off:.2f} m at {p['bottom']} to {p['top']} m up"))
	x, z = points["parking"]["x"], points["parking"]["z"]
	clear = s.whole[(np.abs(s.whole[..., 0] - x).min(1) < 9) & (np.abs(s.whole[..., 2] - z).min(1) < 7.2) & (s.whole[..., 1].max(1) > D + 0.3)]
	rows.append(("the parking place is on the deck and clear", within(points["deck"]["outline"], [(x + a, z + b) for a in (-8, 8) for b in (-6.9, 6.9)]).all() and not len(clear), f"{len(clear)} faces in the way"))
	for name, slack in (("outline", 0.08), ("drop", 0.05), ("flood", 0.05), ("status", 0.05)):   # the outline's lie before their small boxes
		off = distance(points["lights"][name]["positions"], s.whole)
		rows.append((f"{name} lights on their fittings", len(off) and off.max() < slack, f"{len(off)}, worst {max(off, default=0) * 1000:.0f} mm"))
	wash = points["lights"]["flood"].get("wash", [])
	lamps, aims = np.array([w["from"] for w in wash]).reshape(-1, 3), np.array([w["aim"] for w in wash]).reshape(-1, 3)
	ways = (aims - lamps) / np.linalg.norm(aims - lamps, axis=1, keepdims=True)
	shut = struck(s.whole[s.whole[..., 1].min(1) > D + 0.1], lamps + 0.3 * ways, ways)   # what stands over the deck
	rise, on = (lamps[:, 1] - D).round(1).tolist(), within(points["deck"]["outline"], aims[:, (0, 2)]) if len(wash) else np.zeros(0, bool)
	rows.append(("her deck's own light falls on it from high up, with nothing in between", len(wash) == 2 and min(rise) > 5 and on.all() and not shut.any(), f"{rise} m over it, aimed on it {on.tolist()}, shut off {shut.tolist()}"))
	x, z = (g.ravel() for g in np.meshgrid(np.arange(-160, 160, 4.0), np.arange(-40, 40, 4.0)))
	open_ = within(points["deck"]["outline"], np.stack([x, z], 1)) & ~((x > -50) & (x < 0) & (z > 14))   # the deck but for her island
	to = np.stack([x, np.full_like(x, D), z], 1)[open_][:, None] - lamps
	wide = np.arccos(np.clip((to * ways).sum(2) / np.linalg.norm(to, axis=2), -1, 1)) / np.array([w.get("spread", 0.62) for w in wash])   # the engine's own where not told
	reached = (wide.min(1, initial=9) < 0.9).mean()
	rows.append(("and reaches all but a corner of it", reached > 0.9, f"{reached * 100:.0f}%"))
	p = np.array(points["lights"]["outline"]["positions"])
	under = within(points["deck"]["outline"], p[:, (0, 2)])
	rows.append(("outline lights clear of the deck, not in it", not under.any(), f"{int(under.sum())} of {len(p)} in it: {p[under].round(1).tolist()[:4]}"))
	for name in ("centreline", "edge", "ramp", "forward"):
		p = np.array(points["lights"][name]["positions"])
		inside = within(points["deck"]["outline"], p[:, (0, 2)])
		rows.append((f"{name} lights on the deck", inside.all() and np.abs(p[:, 1] - D).max() < 0.01, f"{int((~inside).sum())} of {len(p)} off it"))
	return rows


def check_photos(s):
	# Every point the photos fix on her, against the nearest of her surfaces: within 0.3 m, or three times what the photos leave open. the middle of
	# a dome or an opening keeps its own distance from them
	rows, marked = [], json.loads((HERE / "photos.json").read_text())["points"]
	names = list(marked)
	off = np.abs(distance([marked[n]["at"] for n in names], s.whole) - [marked[n].get("stand", 0) for n in names])
	over = off > [max(0.3, 3 * marked[n]["spread"]) for n in names]
	known = np.array(["known" in marked[n] for n in names])
	worst = sorted(((round(float(d), 2), n) for n, d, o, k in zip(names, off, over, known) if o and not k), reverse=True)
	rows.append(("the points the photos fix lie on her", not worst, f"{len(names)}, {len(worst)} off: {worst[:8]}"))
	rows.append(("half of them closely", np.median(off) < 0.06 and np.quantile(off, 0.9) < 0.28, f"median {np.median(off) * 1000:.0f} mm, nine in ten within {np.quantile(off, 0.9) * 1000:.0f}"))
	mended = [n for n, o, k in zip(names, over, known) if k and not o]
	rows.append(("the known misses still miss", not mended, f"{int(known.sum())}, {mended} now fit: take their reasons out"))
	return rows


def check_bow(s):
	# "over 80,000 t" full load, the navy at her launch (facts.md)
	rows = shipcheck.check_bow(s, 116, -0.5, 146, (80000, 90000))
	# nothing under the water is a crease: a bilge or a bulb whose steps turn further than the shading carries over shows a hard line
	at, long, turn, seen = shipcheck.broken(s.model, "hull", 0)
	return [*rows, ("her hull shaded as one curve under the water", seen > 10000 and long.sum() < 1, f"{long.sum():.1f} m of {seen} edges break the shading" + (f", the longest at {at[long.argmax()].round(1).tolist()}, where the faces turn {turn[long.argmax()]:.0f} degrees" if len(long) else ""))]


def check_tight(s):
	# How high her hull keeps water out: the whole of her length, and at each hangar door the built sill, met by a level line from outside just
	# under it and by none just over it
	line, hull, afloat, rows = np.array(s.points["hull"]["tight"], float), s.parts["hull"], s.points["hull"]["waterline"], []
	rows.append(("watertight along her whole length", (np.diff(line[:, 0]) > 0).all() and line[0, 0] <= afloat["stern"] + 0.1 and line[-1, 0] >= afloat["stem"] - 0.1 and 5 < line[:, 1].min() and line[:, 1].max() < D, f"{len(line)} points, {line[0, 0]:.1f} to {line[-1, 0]:.1f}, {line[:, 1].min():.2f} to {line[:, 1].max():.2f} m up"))
	skin = hull[(hull[..., 2].min(1) > 20) & (hull[..., 2].max(1) < 23)]
	for cut in L["cuts"]:
		if cut["name"].startswith("hangar_"):
			xs = np.linspace(min(c[0] for c in cut["outline"]) + 2, max(c[0] for c in cut["outline"]) - 2, 7)
			sill = np.interp(xs, line[:, 0], line[:, 1])
			under, over = (shipcheck.struck(skin, np.c_[xs, sill + d, np.full(7, 24.0)], np.repeat([[0, 0, -1.0]], 7, 0)) for d in (-0.15, 0.4))
			rows.append((f"{cut['name']}: watertight to its sill", under.all() and not over.any(), f"{sill.min():.2f} m up, met under it {under.sum()} of 7, over it {over.sum()}"))
	return rows


def breadth(ring, x):
	# How wide an outline is at a station, its hollows left out
	a, b = np.array(ring), np.roll(np.array(ring), -1, axis=0)
	on = (a[:, 0] - x) * (b[:, 0] - x) < 0
	z = np.sort(a[on, 1] + (b[on, 1] - a[on, 1]) * (x - a[on, 0]) / (b[on, 0] - a[on, 0]))
	return float((z[1::2] - z[::2]).sum())


def check_filled(s):
	# The damage regions under water hold as much as her plating does there, by a cut across her every 2 m: they are her weight and what floods
	rows, step, heights = [], 2.0, np.arange(-11.95, 0, 0.1)
	hull = s.parts["hull"][s.parts["hull"][..., 1].min(1) < 0]
	for r in s.points["regions"]:
		under = [p for p in r["prisms"] if p["top"] <= 0]
		if not under:
			continue
		ends = [q[0] for p in under for q in p["outline"]]
		mine = hers = 0.0
		for x in np.arange(min(ends) + step / 2 + 0.013, max(ends), step):   # clear of the outlines' own corners, which stand on whole half metres
			mine += sum(breadth(p["outline"], x) * (p["top"] - max(p["bottom"], -12)) for p in under) * step
			t = hull[(hull[..., 0].min(1) < x) & (hull[..., 0].max(1) > x)]
			a, b = t[:, [0, 1, 2]].reshape(-1, 3), t[:, [1, 2, 0]].reshape(-1, 3)
			on = ((a[:, 0] - x) * (b[:, 0] - x) < 0).reshape(-1, 3)
			keep = on.sum(1) == 2
			with np.errstate(divide="ignore", invalid="ignore"):
				cut = (a + (b - a) * ((x - a[:, 0]) / (b[:, 0] - a[:, 0]))[:, None]).reshape(-1, 3, 3)[keep][on[keep]].reshape(-1, 2, 3)
			for y in heights:
				p, q = cut[(cut[:, 0, 1] - y) * (cut[:, 1, 1] - y) < 0].transpose(1, 0, 2)
				z = np.sort(p[:, 2] + (q[:, 2] - p[:, 2]) * (y - p[:, 1]) / (q[:, 1] - p[:, 1]))
				hers += (float((z[1::2] - z[::2]).sum()) if len(z) % 2 == 0 else float(np.ptp(z))) * 0.1 * step
		rows.append((f"{r['name']}: holds as much under water as her plating there", abs(mine / max(hers, 1e-9) - 1) < 0.03, f"{mine:.0f} m3 against {hers:.0f}, {100 * (mine / max(hers, 1e-9) - 1):+.1f}%"))
	return rows


def check_weapons(s):
	# Each weapon has a damage region of its own that takes in its turning body and little else: held in the bow or the stern, a hit on it would leave it firing
	shared, bare = [], {}
	for m in s.points["mounts"]:
		home = [r for r in s.points["regions"] if m["name"] in r["holds"]]
		if len(home) != 1 or home[0]["holds"] != [m["name"]]:
			shared.append(m["name"])
			continue
		t = np.concatenate([s.parts[m["train"]], s.parts[m["elevation"]]])
		size, within_ = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1), shipcheck.held(home, t.mean(1), 0.02)[home[0]["name"]]
		share, room = float(size[within_].sum() / size.sum()), sum((p["top"] - p["bottom"]) * abs(sum(a * d - c * b for (a, b), (c, d) in zip(p["outline"], p["outline"][1:] + p["outline"][:1]))) / 2 for p in home[0]["prisms"])
		if share < 0.8 or room > 35:
			bare[m["name"]] = (round(share, 2), round(room, 1))
	return [("each weapon alone in its region", not shared and len(s.points["mounts"]) == 14, f"{len(s.points['mounts'])}, sharing {shared}"),
		("its region takes in its turning body and little else", not bare, f"share of its body, m3: {bare}")]


def check_covers(s):
	# Each launcher's covers: on what lifts, one over each tube's mouth and none reaching another's, so that the game can take one off by itself; and behind
	# each the tube, open. Those of the others lie in the elevation part, where a missile would leave through them
	rows, g = [], L["launcher"]
	up = {n["name"]: s.model.nodes[n["parent"]]["name"] if n["parent"] is not None else None for n in s.model.nodes}
	named = {m["name"]: m.get("covers") for m in s.points["mounts"] if m["weapon"] == "hq10"}
	rows.append(("each launcher's covers ride what lifts", len(named) == 4 and all(up.get(c) == f"{n}_elevation" for n, c in named.items()), f"{ {n: up.get(c) for n, c in named.items()} }"))
	for m in s.points["mounts"]:
		if m["weapon"] != "hq10" or m.get("covers") not in s.parts:
			continue
		way, mouths, covers, box = shipcheck.compass(m["heading"]), np.array(m["muzzles"], float), s.parts[m["covers"]], s.parts[m["elevation"]]
		off = covers[:, :, None] - mouths[None, None]
		off = np.linalg.norm(off - (off @ way)[..., None] * way, axis=3).max(1)   # how far each face reaches from each tube's axis
		nearest = off.argmin(1)
		count = np.bincount(nearest, minlength=len(mouths))
		rows.append((f"{m['name']}: a cover to each tube, clear of the next", bool((count > 0).all()) and off.min(1).max() < g["tube"] + 0.005, f"{len(mouths)} tubes, {count.min()} to {count.max()} faces each, {off.min(1).max() * 1000:.0f} mm from the axis at most"))
		side = np.cross(way, (0.0, 1.0, 0.0))
		spots = [np.zeros(3)] + [(g["tube"] - 0.02) * (side * math.cos(t) + np.array([0.0, 1.0, 0.0]) * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)]
		starts = np.concatenate([mouths + way * 0.1 + spot for spot in spots])
		back = np.repeat(-way[None], len(starts), 0)
		hidden = shipcheck.struck(covers, starts, back)
		# nothing of the box from the mouth to nine tenths of the way down the tube, and its end past that
		reach = 0.1 + 0.065 + 0.9 * g["bore"]
		blocked = shipcheck.struck(box, starts - way * reach, -back, 0.0) & ~shipcheck.struck(box, starts, -back, 0.0)
		ended = shipcheck.struck(box, starts - way * (reach + 0.2 * g["bore"]), -back, 0.0)
		rows.append((f"{m['name']}: every tube shut by its cover, and open behind it", bool(hidden.all() and ended.all() and not blocked.any()), f"{int((~hidden).sum())} of {len(starts)} lines miss a cover, {int(blocked.sum())} are stopped short, {int((~ended).sum())} find no end"))
	return rows


def check_below(s):
	# What moves under water: each propeller drives her ahead, its blades going outward over the top, where the points file has her screws; each
	# rudder's tail goes to port as its drive rises, clear under her plating however far it turns
	rows, joints, screws = [], s.points["joints"], s.points["hull"]["screws"]
	hull = s.parts["hull"]
	near = hull[(hull[..., 0] < -100).any(1) & (hull[..., 1] < 6).any(1)]
	for name in sorted(n for n in joints if n.startswith("propeller_")):
		j, hinge, t = joints[name], s.place[name], s.parts[name]
		hand = -1 if "_port_" in name else 1
		axis = np.array(j["axis"], float)
		going, middle = axis * np.sign(j["keys"][-1][1]), t.mean(1) - hinge
		face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
		blades = np.linalg.norm(middle - np.outer(middle @ axis, axis), axis=1) > 0.7
		# each face pushes the water it moves into along itself, and draws after it what it leaves
		push = (face * np.cross(going, middle)).sum(1) * -face[:, 0] / np.maximum(np.linalg.norm(face, axis=1), 1e-12)
		share = push[blades].sum() / max(np.abs(push[blades]).sum(), 1e-9)
		rows.append((f"{name}: going ahead, its blades drive the water aft", blades.sum() > 100 and share > 0.8, f"{share:.2f} of it, over {int(blades.sum())} faces"))
		rows.append((f"{name}: its blades go outward over the top", going[0] * hand > 0.99, f"{going.round(3).tolist()}"))
		rows.append((f"{name}: a rate, whose sign says nothing", j.get("rate", 0) > 0, f"{j.get('rate')} turns a minute"))
		corner = t.reshape(-1, 3) - hinge
		along = corner @ axis
		fore = np.unique(corner[along > along.max() - 0.05].round(4), axis=0)
		wide = float(np.linalg.norm((fore.min(0) + fore.max(0)) / 2 - axis * (along.max())))
		rows.append((f"{name}: its shaft runs true to its forward end", wide < 0.002, f"{wide * 1000:.1f} mm off its axis, {along.max():.1f} m along"))
		out = np.linalg.norm(corner - np.outer(along, axis), axis=1)
		off = max(abs(2 * out.max() - screws["diameter"]), min(abs(abs(hinge[2]) - q) for q in screws["lateral"]))
		rows.append((f"{name}: as wide and as far out as the points file's screws", off < 0.06, f"{off * 1000:.0f} mm off"))
		tips = [out[(np.degrees(np.arctan2(corner[:, 2], corner[:, 1])) % 360) // 72 == k].max() for k in range(5)]   # five blades: any fifth of the circle holds one tip
		rows.append((f"{name}: turns about its own middle", max(tips) - min(tips) < 0.02, f"its blades' tips {(max(tips) - min(tips)) * 1000:.0f} mm apart in reach"))
	for name in sorted(n for n in joints if n.startswith("rudder_")):
		j, hinge, t = joints[name], s.place[name], s.parts[name]
		pose = lambda corners, share: hinge + (corners - hinge) @ verify.rotation(j["axis"], j["keys"][-1][1] * share).T
		p = t.reshape(-1, 3)
		tail = p[p[:, 0] < p[:, 0].min() + 0.5]
		went = float((tail - pose(tail, 1))[:, 2].mean())
		rows.append((f"{name}: its tail goes to port as its drive rises", went > 1, f"{went:.2f} m"))
		rows.append((f"{name}: a pace", j.get("pace", 0) > 0, f"{j.get('pace')} degrees a second"))
		off = p[np.hypot(p[:, 0] - hinge[0], p[:, 2] - hinge[2]) > 0.7]   # but for its stock
		crown, gaps = np.unique(off[off[:, 1] > off[:, 1].max() - 0.05].round(4), axis=0), []
		for v in np.linspace(-1, 1, 9):   # its top's way to her plating, less than none where it is through it: a little lower is then nearer
			at = pose(crown, v)
			gap = distance(at, near)
			gaps.append(float((gap * np.sign(distance(at - (0, 0.002, 0), near) - gap)).min()))
		rows.append((f"{name}: turns close under her and clear of her", len(crown) > 4 and 0.03 < min(gaps) < 0.35, f"{min(gaps) * 1000:.0f} mm at the least"))
	return rows


def backs(s, folder):
	# The engine draws one side of a face, so where a wall's back is the nearest thing to the eye there is a hole in her. Each such spot (a
	# picture's PIXEL square) from ways evenly all round her: where it is, how far behind the nearest face, and which way it was seen from
	t = np.concatenate([q for mesh in s.model.meshes for q, _ in mesh]).astype(float)
	wall = np.concatenate([np.full(len(q), material not in ("glass", "net")) for mesh in s.model.meshes for q, material in mesh])   # a pane's or a net's own back is no wall's
	n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
	size = np.linalg.norm(n, axis=1)
	n, large = n / np.maximum(size, 1e-14)[:, None], wall & (size > 2 * sheets.SMALL)
	low, high = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
	box = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
	y = -1 + 2 * (np.arange(LOOKS) + 0.5) / LOOKS
	turn, reach = np.arange(LOOKS) * math.pi * (3 - math.sqrt(5)), np.sqrt(1 - y * y)
	ways = np.stack([reach * np.cos(turn), y, reach * np.sin(turn)], 1)

	def look(k):
		out = ways[k]
		right = np.cross((0, 1, 0), out)
		right /= np.linalg.norm(right)
		up = np.cross(out, right)
		faces = n @ out
		same = np.stack([box, box + right * 1e-6, box + up * 1e-6], 1)   # both pictures span her whole box
		(front, at), (back, _) = (sheets.depths(np.concatenate([t[some], same]), right, up, out) for some in (faces > 0, large & (faces < -0.02)))
		y, x = np.nonzero(back > front + DEEP)
		place = (right * (x + at[0] + 0.5)[:, None] + up * (y + at[1] + 0.5)[:, None]) * sheets.PIXEL + out * back[y, x][:, None]
		return np.column_stack([place, back[y, x] - front[y, x], np.full(len(x), k)])

	kids = []
	for k in range(WORKERS):
		kid = os.fork()
		if kid == 0:
			try:
				np.save(f"{folder}/{k}.npy", np.concatenate([np.zeros((0, 5)), *(look(way) for way in range(k, LOOKS, WORKERS))]))
				os._exit(0)
			finally:
				os._exit(1)
		kids.append(kid)
	if any([os.waitpid(kid, 0)[1] for kid in kids]):
		raise RuntimeError("a look failed")
	return np.concatenate([np.load(f"{folder}/{k}.npy") for k in range(WORKERS)]), ways, len(t)


def check_backs(s):
	with tempfile.TemporaryDirectory() as folder:
		spots, _, faces = backs(s, folder)
	at, which = np.unique((spots[:, :3] / 2).round().astype(int), axis=0, return_inverse=True)
	area = np.bincount(which.reshape(-1), minlength=len(at)) * sheets.PIXEL**2
	bad = [(float(area[k]), (at[k] * 2).tolist()) for k in np.argsort(-area) if area[k] > HOLE]
	return [("no wall seen from its back", faces > 1000 and not bad, f"{len(bad)} places: " + ", ".join(f"{a:.2f} m2 about {p}" for a, p in bad[:12]))]


def check_seams(s):
	# No plate's corner lies part way along another's edge, where what is behind would show as a row of single dark points: among all that never
	# moves, and within each moving part
	names = sorted(s.parts, key=lambda n: n in s.joints)
	fixed = sum(n not in s.joints for n in names)
	places = np.concatenate([s.parts[n] for n in names]).astype(float)
	group = np.repeat([max(k - fixed + 1, 0) for k in range(len(names))], [len(s.parts[n]) for n in names])
	left = seams.gaps(places, group)
	most = [places[t, k].round(2).tolist() for t, k in left]
	return [("plates meet corner to corner", fixed > 1 and len(places) > 1000 and len(left) <= SEAMS, f"{len(left)} sides of {len(places)} triangles left open by another's corner, {SEAMS} let through: {most[:6]}")]


def check_bleed(s):
	return shipcheck.check_bleed(s, s.pictures, BLED, STRIPED)


CHECKS = {**shipcheck.CHECKS, "sizes": check_sizes, "bow": check_bow, "tight": check_tight, "gear": check_gear, "below": check_below, "filled": check_filled, "weapons": check_weapons, "covers": check_covers, "backs": check_backs, "seams": check_seams, "photos": check_photos, "bleed": check_bleed}

if __name__ == "__main__":
	sys.exit(shipcheck.run(ship(verify.Model(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), shipcheck.pictures(sys.argv[1])), CHECKS, sys.argv[3:]))
