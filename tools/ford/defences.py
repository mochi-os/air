# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Checks what the simulation reads of her defences and her damage against the built model: python3 -I defences.py ford.glb ford.json [check...]
# The checks every ship takes (tools/shipcheck.py): her mounts' hinges, muzzles and lines of fire, her radar faces and the regions that fill
# her; and her own, how high her hull keeps water out and what she displaces.
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "verify")]
import model as verify  # noqa: E402
import regions  # noqa: E402
import shipcheck  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
L = FACTS["layout"]
WORDS = ("aids", "arresting", "bridge", "catapults_bow", "catapults_waist", "communications", "flying", "fuel", "hangar", "machinery", "magazine", "operations", "steering")
LANE, WRECKED = 1.2, 0.4   # world/games/air/damage/damage.go's: how far to each side of its path a body wrecks what it goes through, in metres, and the share of a region wrecked that puts out what it holds
SHELL = ("hull", "hull_blisters", "boxes", "deck", "deck_underside", "deck_skirt")   # what the regions fill
TONNES = 1.016047 * FACTS["overall"]["displacement"]["value"]   # her published full load, of long tons


def ship(model, points):
	# Her mounts' joints alone: the elevators, shuttles, deflectors and antennas have the engine's own tests
	mounts = [m["name"] for m in L["weapons"]["mounts"]]
	joints = {**{f"{m}_train": None for m in mounts}, **{f"{m}_elevation": f"{m}_train" for m in mounts}}
	below = {n: j for n, j in points["joints"].items() if n.startswith(("propeller_", "rudder_"))}
	points = {"radars": [], "cells": [], "launchers": [], "directors": [], **points, "joints": {n: j for n, j in points["joints"].items() if n.endswith(("_train", "_elevation"))}}
	s = shipcheck.Ship(model, points, joints, (), (), WORDS, L["weapons"]["floor"], SHELL)
	s.below = below   # what turns under water, check_below()'s alone
	s.held = {m["name"]: m["cutouts"] for m in L["weapons"]["mounts"] if "cutouts" in m}
	return s


def check_tight(s):
	# How high her hull keeps water out: along the whole of her, and at each elevator's opening its built sill, met by a level line from outside
	# just under it and by none just over it
	line, hull, rows = np.array(s.points["hull"]["tight"], float), s.parts["hull"], []
	(low, high), top = (hull[..., 0].min(), hull[..., 0].max()), L["deck"]["height"]
	rows.append(("watertight along her whole length", bool((np.diff(line[:, 0]) > 0).all() and line[0, 0] <= low + 0.1 and line[-1, 0] >= high - 0.1 and 5 < line[:, 1].min() and line[:, 1].max() < top),
		f"{len(line)} points, {line[0, 0]:.1f} to {line[-1, 0]:.1f}, {line[:, 1].min():.2f} to {line[:, 1].max():.2f} m up"))
	walls = np.concatenate([s.parts[n] for n in ("hull", "wells", "hull_blisters")])
	for e in L["elevators"]:
		x0, x1 = e["well"]["opening"]["x"]
		side = 1 if e["side"] == "starboard" else -1
		xs = np.linspace(x0 + 3.5, x1 - 3.5, 7)
		sill = np.interp(xs, line[:, 0], line[:, 1])
		face = max(abs(z) for _, z in e["outline"][:2])
		near = walls[(np.abs(walls[..., 2]).min(1) > face - 1.2) & (walls[..., 2].mean(1) * side > 0)]
		under, over = (shipcheck.struck(near, np.c_[xs, sill + d, np.full(7, side * (face + 6))], np.repeat([[0, 0, -side]], 7, 0)) for d in (-0.3, 1.5))
		rows.append((f"elevator {e['number']}: watertight to its sill", bool(under.all() and not over.any()), f"{sill.min():.2f} m up, met under it {under.sum()} of 7, over it {over.sum()}"))
	return rows


def check_afloat(s):
	# What her regions displace below the waterline against her published full load; and her halves down the middle alike, or she floats with a list
	def below(r):
		out = 0.0
		for p in r["prisms"]:
			o = np.array(p["outline"])
			out += abs(np.cross(o, np.roll(o, -1, 0)).sum()) / 2 * max(0.0, min(p["top"], 0.0) - p["bottom"])
		return out
	size = {r["name"]: below(r) for r in s.points["regions"]}
	weight, rows = 1.025 * sum(size.values()), []
	rows.append(("she displaces what is published", bool(abs(weight / TONNES - 1) < 0.04), f"{weight:.0f} t against {TONNES:.0f}"))
	uneven = {n: round(size[f"{n}_port"] / size[f"{n}_starboard"], 3) for n in L["regions"]["halved"]}
	rows.append(("her halves alike below the water", all(abs(v - 1) < 0.02 for v in uneven.values()), f"{uneven}"))
	return rows


def check_bow(s):
	# Her bow and bulb one closed skin that turns smoothly, the stem run out onto the bulb's crown; the bulb round; and her built hull's own
	# weight of water
	b, stem = L["hull"]["bulb"], next(x for x, y in L["hull"]["stem"] if y == 0)
	return shipcheck.check_bow(s, b["taper"][0] - 10, -0.05, stem + b["toe"]["length"] + 0.5, (0.96 * TONNES, 1.04 * TONNES))


def check_below(s):
	# What turns under water: her screws drive her ahead, outward over the top, each on the line of its shaft and where the points file has the
	# pair; her rudders' tails go to port as their drive says, and hang close under the hull
	rows, screws, places = [], s.points["hull"]["screws"], L["hull"]["underwater"]["screws"]["places"]
	names = {f"propeller_{side}_{at}_turn" for side in ("port", "starboard") for at in ("inner", "outer")} | {"rudder_port", "rudder_starboard"}
	rows.append(("under water: every part that turns has its joint", names == set(s.below) and names <= set(s.parts), f"{sorted(names ^ set(s.below) | names - set(s.parts))}"))
	for name in sorted(names & set(s.below) & set(s.parts)):
		j, hinge, t, port = s.below[name], s.place[name], s.parts[name], "_port" in name
		axis, end = np.array(j["axis"], float), j["keys"][-1][1]
		if name.startswith("rudder_"):
			p = t.reshape(-1, 3)
			tail = p[p[:, 0] < p[:, 0].min() + 0.5] - hinge
			went = (np.cross(axis, tail) * np.sin(end) + (tail - np.outer(tail @ axis, axis)) * (np.cos(end) - 1))[:, 2].mean()
			rows.append((f"{name}: its tail goes to port, at a pace", bool(went < -1) and j.get("pace", 0) > 0, f"{-went:.2f} m at {j.get('pace')} degrees a second"))
			hull = s.parts["hull"]
			hull = hull[(np.abs(hull[..., 0] - hinge[0]) < 12).any(1)]
			over = shipcheck.struck(hull, [hinge + (0, 0.6, 0), hinge], [[0, -1.0, 0]] * 2)   # down from just over it, and from it
			rows.append((f"{name}: hangs close under the hull", bool(over[0] and not over[1]), f"hinged {hinge.round(2).tolist()}"))
			continue
		going = axis * np.sign(end)
		middle, face = t.mean(1) - hinge, np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / 2
		off = np.linalg.norm(middle - np.outer(middle @ axis, axis), axis=1)
		blades = off > L["hull"]["underwater"]["screws"]["hub"] * 1.2
		# each face pushes the water it moves into along itself, and draws after it what it leaves
		push = (face * np.cross(going, middle)).sum(1) * -face[:, 0] / np.maximum(np.linalg.norm(face, axis=1), 1e-12)
		share = push[blades].sum() / max(np.abs(push[blades]).sum(), 1e-9)
		rows.append((f"{name}: going ahead, its blades drive the water aft", bool(blades.sum() > 100 and share > 0.8), f"{share:.2f} of it, over {int(blades.sum())} faces"))
		rows.append((f"{name}: its blades go outward over the top, at a rate", bool(going[0] * (-1 if port else 1) > 0.99) and j.get("rate", 0) > 0, f"{going.round(3).tolist()}, {j.get('rate')} turns a minute"))
		corner = t.reshape(-1, 3) - hinge
		wide = 2 * np.linalg.norm(corner - np.outer(corner @ axis, axis), axis=1).max()
		gap = max(abs(wide - screws["diameter"]), abs(abs(hinge[2]) - screws["lateral"]["outer" in name]), abs(hinge[0] - places["outer" in name]["x"]))
		rows.append((f"{name}: as wide and as far out as the points file's screws", bool(gap < 0.02), f"{gap * 1000:.0f} mm off"))
	return rows


def check_apart(s):
	# Each mount alone in a region small enough that what goes through its body puts it out (damage.go: Lane, Wrecked)
	alone = {r["name"]: r for r in s.points["regions"]}
	rows = []
	for m in s.points["mounts"]:
		r = alone.get(m["name"], {"holds": [], "prisms": []})
		size = sum(abs(regions.area(p["outline"])) * (p["top"] - p["bottom"]) for p in r["prisms"])
		wide = min((np.ptp(np.array(p["outline"]), 0).min() for p in r["prisms"]), default=0)
		wrecked = np.pi * LANE ** 2 * wide / size if size else 0
		rows.append((f"{m['name']}: put out by what goes through it, and alone", r["holds"] == [m["name"]] and wrecked > WRECKED, f"holds {r['holds']}, {size:.1f} m3, {wrecked * 100:.0f}% wrecked by a body through its middle"))
	return rows


CHECKS = {**{n: shipcheck.CHECKS[n] for n in ("nodes", "muzzles", "clear", "arrays", "regions")}, "tight": check_tight, "afloat": check_afloat, "bow": check_bow, "below": check_below, "apart": check_apart}

if __name__ == "__main__":
	points = json.loads(Path(sys.argv[2]).read_text())
	names = sys.argv[3:]
	if not names and not all("clear" in m for m in points["mounts"]):
		names = [n for n in CHECKS if n not in ("clear", "arrays")]   # a draft built without --lines
	sys.exit(shipcheck.run(ship(verify.Model(sys.argv[1]), points), CHECKS, names))
