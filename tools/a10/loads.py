# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Hangs every store on every station that takes it, as the game does, and finds what it passes through: the jet with its
# gear, doors, flaps and speed brakes through their travel, the stores that can hang beside it, and the ground, standing
# and with the nose raised. Reads the built files the game draws: the jet and its points file, each store and its own,
# and the stations from the server's sheet. A store's own pylon and rack hold it, so they are measured apart: how deep
# its skin goes into their pads. Inches.
#
# usage: python3 -B loads.py [--check] [STATION ...]      --check exits 1 on a contact, or less room than ROOM to the ground
#        python3 -B loads.py --braces      works out how the pylons' braces close on every store that hangs right under one, and
#                                           puts it in facts.json (pylons.rack.stores), from where build.py writes it out
import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numpy as np  # noqa: E402

import pylons  # noqa: E402
import sweep  # noqa: E402  its crossings
from verify import model  # noqa: E402

GAME = HERE.parents[1] / "web/src"
BUILDS = HERE / "references/research/whole"      # the builds the game's own packed files were made from, which alone can be read here
INCH = 0.0254
ROOM = 5.0        # inches: the least room under a store with the jet standing on its static oleos
RAISED = 10.0     # degrees: the nose's rise at lift-off, about the main tyres' contacts
OWN = {"gbu12": "gbu12_plain", "gbu38": "gbu38_plain", "gbu54": "gbu54_plain", "gbu10": "gbu10_plain", "gbu31": "gbu31_plain", "tank": "tank600", "twin": "lau105", "9m": "aim9m", "litening": "litening-right"}      # web/src/game/a10c.ts MODELS
SIDES = {"a": "centre", "b": "left", "c": "right", "d": "centre", "e": "centre", "f": "left", "g": "right"}
STATIC = {"gear.nose": 1, "gear.main": 1, "gear.doors": 1, "oleo.nose": "static", "oleo.right": "static", "oleo.left": "static"}
STORES = "How far down its screws each pair of a pylon's braces runs, inches, and how its pads tilt from square to them, degrees, the fore pair and the after, under the smaller rack and the larger: solved on the stores' built files by loads.py --braces"
SHY = 0.06        # inches: how far short of a store the brace pads stop for the check: they are solved to 0.02 in, on a skin of flat faces
HOOK = 0.5        # inches: how high over a store its lugs and the rack's hooks begin to share their room
LUG = 1.5         # inches: half as wide as what stands on a store's lugs reaches, up inside its pylon
MEANT = {      # (a store, a part of the jet): why it may touch it
	("alq184", f"aileron_{side}_lower"): "the brake wide open stands 0.8 in (20 mm) into the duct on the pod's tail: each is where its own photos have it, to within more than that"
	for side in ("left", "right")
} | {("twin", f"pylon_{n}"): "the ejector's feet, drawn as far down as a bomb lets them, stand 0.6 in (15 mm) into its adapter's roof, unseen between the two" for n in (1, 11)} | {
	("gbu31", f"pylon_{n}"): "the same feet stand 0.4 in (10 mm) into the strakes' saddle, which rises that far over the lugs' own skin" for n in (3, 4, 5, 7, 8, 9)} | {
	(launcher, f"pylon_{n}"): "the same feet rest on the plates round its lugs, 0.02 in (0.5 mm) into them" for launcher in ("lau131", "lau131-apkws") for n in (3, 4, 8, 9)}


def files(name):
	for stem in (name + "-new", name):
		if (GAME / f"assets/{stem}.glb").exists():
			build = BUILDS / f"{name}.glb"
			return model.Model(build if build.exists() else GAME / f"assets/{stem}.glb"), json.loads((GAME / f"assets/{stem}.json").read_text())
	raise FileNotFoundError(name)


def unit(v):
	return np.array(v, float) / np.linalg.norm(v)


def frame(top, forward, up):
	"""The matrix from a store's own frame (mount at the origin, x forward, y up) to a place that holds it."""
	x = unit(forward)
	y = unit(np.array(up, float) - np.dot(up, x) * x)
	return np.column_stack([x, y, np.cross(x, y)]), np.array(top, float)


def soup(triangles):
	points = triangles.reshape(-1, 3) / INCH
	index = np.arange(len(points)).reshape(-1, 3)
	return SimpleNamespace(points=points, triangles=index, edges=np.concatenate([index[:, [a, (a + 1) % 3]] for a in range(3)]))


def near(triangles, low, high):
	return triangles[np.all((triangles.max(1) >= low) & (triangles.min(1) <= high), 1)]


class Stores:
	"""The stores' own triangles and points, read once."""

	def __init__(self):
		self.held = {}

	def __call__(self, code):
		name = OWN.get(code, code)
		if name not in self.held:
			m, document = files(name)
			self.held[name] = m.triangles(), document["points"]
		return self.held[name]


def hung(stores, hardpoints, stations):
	"""{station: [(label, code, triangles in the jet's frame, the rack's label or None)]}: each store and rack by itself."""
	out = {}
	for number, station in enumerate(stations, 1):
		here = out[number] = []
		store = hardpoints[str(number)]["store"]
		R, at = frame(store["top"], store["forward"], store["up"])

		def put(label, code, R, at, rack=None):
			triangles, points = stores(code)
			here.append((label, code, (triangles - np.array(points.get("mount", (0, 0, 0)), float)) @ R.T + at, rack))
			return points

		for fixture in station["fixtures"]:
			points = None
			if fixture.get("hardware"):
				points = put(fixture["name"], fixture["name"], R, at)
			for place_number, place in enumerate(fixture.get("places") or []):
				for code, (entry,) in place.items():
					if not points or "seats" not in points:
						put(code, code, R, at)
						continue
					side = SIDES[entry[-1]] if fixture["name"] != "twin" else ("left" if (place_number == 0) == (number == 1) else "right")
					seat = points["seats"][side]
					mount = np.array(points.get("mount", (0, 0, 0)), float)
					Q, there = frame(R @ (np.array(seat["top"]) - mount) + at, R @ np.array(seat["forward"]), R @ np.array(seat["up"]))
					put(f"{code} on {fixture['name']} {side}", code, Q, there, fixture["name"])
	return out


def poses():
	"""What moves near a store, through its travel: (name, drives, the nodes' prefixes)."""
	for t in np.linspace(0, 1, 13):
		yield f"gear {t:.2f} down", {"gear.nose": t, "gear.main": t, "gear.doors": 1}
	for t in (0.0, 0.25, 0.5, 0.75):
		yield f"gear doors {t:.2f} open", {"gear.doors": t}
	yield "gear pressed up", {"gear.nose": 1, "gear.main": 1, "gear.doors": 1, "oleo.nose": 0.3, "oleo.right": 0.45, "oleo.left": 0.45}
	for t in (0.5, 1.0):
		yield f"flaps, slats and speed brakes {t:.1f}", {"flap": t, "slat": t, "speedbrake": t}
	for t in (-0.4, 0.4):
		yield f"ailerons {np.degrees(t):.0f} degrees", {"aileron.right": t, "aileron.left": t}


def touches(a, b):
	"""Where two soups pass through one another: the places, inches."""
	return np.concatenate([sweep.crossings(a, b)[2], sweep.crossings(b, a)[2]])


def outline(triangles, x):
	"""Where a store is cut across at a place along it: the cut's segments, out and up, inches."""
	d = triangles[..., 0] - x
	cut = triangles[(d.min(1) < 0) & (d.max(1) > 0)]
	d = cut[..., 0] - x
	ends = [[], []]
	alone = np.where((d > 0).sum(1) == 1, (d > 0).argmax(1), (d <= 0).argmax(1))      # the corner on a side of its own
	k = np.arange(len(cut))
	for side, other in ((0, (alone + 1) % 3), (1, (alone + 2) % 3)):
		share = d[k, alone] / (d[k, alone] - d[k, other])
		ends[side] = (cut[k, alone] + share[:, None] * (cut[k, other] - cut[k, alone]))[:, [2, 1]]
	return np.stack(ends, 1)


def pressed(triangles, x):
	"""How far a brace's screw runs down till its pad bears on a store, inches, and how the pad tilts from square to the screw,
	degrees, more on a steeper side: as far as any tilt lets it go. triangles: the store's, inches from its mount, forward, up and to
	starboard; x: the brace's place along it."""
	eye, pad, lean = pylons.RACK["eye"], pylons.RACK["pad"], np.radians(pylons.RACK["lean"])
	way = np.array([-np.sin(lean), -np.cos(lean)])
	ball = np.array([eye["out"], eye["up"] + pylons.RACK["gap"]]) + way * (pad["face"] - pad["ball"])
	best = {}
	for side in (1, -1):
		cuts = [(outline(triangles, x + off) * [side, 1], np.sqrt((pad["radius"] + 0.05) ** 2 - off ** 2)) for off in np.linspace(-0.75, 0.75, 5)]
		reach = []
		tilts = np.arange(-pylons.TILT, pylons.TILT + 0.1, 0.5)      # as far as the built pads swivel
		for tilt in np.radians(tilts):
			down = np.array([-np.sin(lean + tilt), -np.cos(lean + tilt)])
			along = np.array([down[1], -down[0]])
			least = np.inf
			for lines, wide in cuts:
				rims = np.array([-wide, wide])[:, None] * along
				p = ball + np.concatenate([down * pad["ball"] + np.linspace(-wide, wide, 17)[:, None] * along, down * (pad["ball"] - pad["thick"]) + rims])
				a, e = lines[:, 0], lines[:, 1] - lines[:, 0]
				turn = way[0] * e[:, 1] - way[1] * e[:, 0]
				with np.errstate(divide="ignore", invalid="ignore"):
					off = a[None] - p[:, None]
					far = (off[..., 0] * e[:, 1] - off[..., 1] * e[:, 0]) / turn
					share = (off[..., 0] * way[1] - off[..., 1] * way[0]) / turn
				met = far[(share >= 0) & (share <= 1) & (far > -1.5)]
				least = min(least, met.min(initial=np.inf))
			reach.append(least)
		reach = np.array(reach)
		best[side] = reach.max(), float(tilts[reach > reach.max() - 0.004].mean())
	return tuple(np.mean([best[1], best[-1]], 0)), abs(best[1][0] - best[-1][0])


def braced(stores, stations):
	"""{rack: {store: [[reach, tilt] of the fore pair, and of the after]}}: how the pylons' braces close on all that hangs right
	under a pylon, by the two racks' spreads."""
	out = {"small": {}, "large": {}}
	for number, station in enumerate(stations[:6], 1):
		f = pylons.FACTS[pylons.KIND[number]]
		here, half = out["small" if len(f["hooks"]) == 1 else "large"], float(np.ptp(f["braces"])) / 2
		for fixture in station["fixtures"]:
			names = [fixture["name"]] if fixture.get("hardware") else sorted({code for place in fixture.get("places") or [] for code in place})
			for code in names:
				if code in here:
					continue
				triangles, points = stores(code)
				t = (triangles - np.array(points.get("mount", (0, 0, 0)), float)) / INCH
				t = t[(t[..., 1].max(1) > -6) & (np.abs(np.abs(t[..., 0].mean(1)) - half) < 40)]
				ends = [pressed(t, x) for x in (half, -half)]
				here[code] = [[round(float(a), 2), round(float(b), 1)] for (a, b), _ in ends]
				print(f"  {'small' if len(f['hooks']) == 1 else 'large'} rack, {code}: fore {here[code][0]}, after {here[code][1]}, its two sides {max(e for _, e in ends):.2f} in apart")
	return out


def main():
	words = [w for w in sys.argv[1:] if not w.startswith("--")]
	jet, document = files("a10c")
	joints = model.joints(document)
	stations = json.loads((GAME / "game/airframes.json").read_text())["aircraft"]["a10c"]["stores"]["stations"]
	stores = Stores()
	if "--braces" in sys.argv:
		facts = json.loads((HERE / "facts.json").read_text())
		facts["pylons"]["rack"]["stores"] = {"about": STORES} | braced(stores, stations)
		(HERE / "facts.json").write_text(json.dumps(facts, indent=1, ensure_ascii=False) + "\n")
		return
	carried = hung(stores, document["points"]["hardpoints"], stations)
	wanted = [int(w) for w in words] or list(carried)
	low = np.min([t.reshape(-1, 3).min(0) for n in wanted for _, _, t, _ in carried[n]], 0) - 0.02
	high = np.max([t.reshape(-1, 3).max(0) for n in wanted for _, _, t, _ in carried[n]], 0) + 0.02
	bad = 0

	rest = {k: near(v, low, high) for k, v in jet.parts(model.pose(joints, {})).items()}
	moving, seen = {}, set()
	seats = {n: document["points"]["hardpoints"][str(n)]["store"] for n in wanted}
	turned, at = ({n: frame(h["top"], h["forward"], h["up"])[k] for n, h in seats.items()} for k in (0, 1))
	for name, drives in poses():
		for node, triangles in jet.parts(model.pose(joints, drives)).items():
			cut = near(triangles, low, high)
			if len(cut) and (len(cut) != len(rest[node]) or not np.allclose(cut, rest[node], atol=1e-6)):
				moving.setdefault(node, []).append((name, cut))
	print("moving parts near:", ", ".join(sorted(moving)) or "none")
	for number in wanted:
		for label, code, triangles, rack in carried[number]:
			own = document["points"]["hardpoints"][str(number)]["parts"]
			# the pylon's braces as they close on what hangs right under it, a shade short of touching
			on = next((c for _, c, _, r in carried[number] if r is None and c == rack), code)
			held = document["points"]["hardpoints"][str(number)].get("braces", {}).get(on)
			closed = {}
			for pair, (reach, tilt) in (held or {}).items():
				closed |= {f"braces.{number}.{pair}": reach - SHY * INCH, f"braces.{number}.{pair}.tilt": tilt}
			if held:
				rest = rest | {k: near(v, low, high) for k, v in jet.parts(model.pose(joints, closed)).items() if k in own}
			a, b = triangles.reshape(-1, 3).min(0) - 1e-3, triangles.reshape(-1, 3).max(0) + 1e-3
			mine = soup(triangles)
			for node in rest:
				for name, cut in [("at rest", rest[node]), *moving.get(node, [])]:
					cut = near(cut, a, b)
					if not len(cut):
						continue
					places = touches(mine, soup(cut))
					if node in own and rack is None:      # a lug and the hook through its eye, out of sight between the two
						_, up, out = ((places * INCH - at[number]) @ turned[number]).T / INCH
						places = places[(up < HOOK) | (np.abs(out) > LUG)]
					if not len(places) or (code, node) in MEANT:
						continue
					spread = f"{len(places)} crossings, x {places[:, 0].min() * INCH:.3f} to {places[:, 0].max() * INCH:.3f}, y {places[:, 1].min() * INCH:.3f} to {places[:, 1].max() * INCH:.3f}, z {places[:, 2].min() * INCH:.3f} to {places[:, 2].max() * INCH:.3f} m"
					if node in own:
						print(f"BAD {number} {label} through its pylon: {spread}")
						bad += 1
						continue
					if (number, label, node) in seen:
						continue
					seen.add((number, label, node))
					print(f"BAD {number} {label} through {node} {name}: {spread}")
					bad += 1

	# stores beside one another: on one rack, and on stations that hang together
	pairs = [(n, n) for n in wanted] + [(n, n + 1) for n in wanted if n + 1 in carried]
	alike = {fixture["name"] for station in stations for fixture in station["fixtures"] if fixture.get("alike")}      # racks that carry one type at a time
	for one, two in pairs:
		least = (np.inf, "")
		for i, (label, code, triangles, rack) in enumerate(carried[one]):
			for other, its, theirs, held in carried[two][i + 1:] if one == two else carried[two]:
				if one == two and (not rack or rack != held or label.split()[-1] == other.split()[-1] or rack in alike and code != its):
					continue
				if two in (stations[one - 1].get("blocks") or []) or one in (stations[two - 1].get("blocks") or []):
					continue
				a, b = triangles.reshape(-1, 3), theirs.reshape(-1, 3)
				gap = np.maximum(b.min(0) - a.max(0), a.min(0) - b.max(0))
				if gap.max() > 0:
					least = min(least, (gap.max() / INCH, f"{label} and {other}"))
					continue
				places = touches(soup(near(triangles, b.min(0), b.max(0))), soup(near(theirs, a.min(0), a.max(0))))
				if len(places):
					print(f"BAD {one} {label} through {two} {other}: {len(places)} crossings, x {places[:, 0].min() * INCH:.3f} to {places[:, 0].max() * INCH:.3f}, y {places[:, 1].min() * INCH:.3f} to {places[:, 1].max() * INCH:.3f}")
					bad += 1
				else:
					least = min(least, (0.0, f"{label} and {other}, their boxes overlapping"))
		if least[1]:
			print(f"  {one} beside {two}: least {least[0]:.1f} in between {least[1]}")

	# the ground, under the static tyres, and with the nose raised about the mains' contacts
	standing = jet.parts(model.pose(joints, STATIC))
	lowest = {leg: np.concatenate([t.reshape(-1, 3) for n, t in standing.items() if n.startswith(f"wheel_{leg}") or n.startswith(f"gear_{leg}")]) for leg in ("nose", "right", "left")}
	foot = {leg: p[p[:, 1].argmin()] for leg, p in lowest.items()}
	print("tyres' lowest:", {k: [round(float(x), 3) for x in v] for k, v in foot.items()})
	main_foot = (foot["right"] + foot["left"]) / 2
	slope = np.arctan2(foot["nose"][1] - main_foot[1], foot["nose"][0] - main_foot[0])
	for name, angle in (("standing", slope), (f"nose raised {RAISED:.0f} degrees", slope - np.radians(RAISED))):
		normal = np.array([-np.sin(angle), np.cos(angle), 0.0])
		for number in wanted:
			rooms = sorted(((float(((t.reshape(-1, 3) - main_foot) @ normal).min()) / INCH, label) for label, _, t, _ in carried[number]))
			print(f"  {name}, station {number}: " + ", ".join(f"{label} {room:.1f}" for room, label in rooms[:4]) + " in")
			for room, label in rooms:
				if room < (ROOM if name == "standing" else 0):
					print(f"BAD {name}, {number} {label}: {room:.1f} in over the ground")
					bad += 1
	print(f"{bad} contacts")
	return bad


if __name__ == "__main__":
	sys.exit(1 if main() and "--check" in sys.argv else 0)
