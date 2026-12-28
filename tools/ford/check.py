# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The facts check (verify/README.md step 2): measures the built model and its
# ship file back against every entry in facts.json and fails any measurement
# outside its tolerance. The build reads these facts and placements, but its
# lofts and outlines can still land somewhere else; this is what catches it.
# Every facts.json entry is either measured here or listed in EXEMPT with the
# reason (not geometry, relative to another ship, or not built yet), so a new
# fact cannot go unchecked. The shape.* checks hold what no fact states.
#
# usage: python3 -I check.py MODEL.glb SHIP.json [--json]
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify")]   # run with -I, which leaves the script's own folder off the path
import model as verify  # noqa: E402
import mast  # noqa: E402
import sew  # noqa: E402
import stern  # noqa: E402
import tower  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
FT = 0.3048

# Entries the check does not measure, and why
EXEMPT = {
	"overall.beam.deck": "the published width is not the deck's extreme: measured the same way, CVN 77 spans 80.5 m against her published 252 ft (layout.notes.deck), so 256 ft names some other width",
	"overall.draught.navigational": "a limit the deployed draught stays under (hull.draught.deployed)",
	"overall.draught.limit": "a limit the deployed draught stays under (hull.draught.deployed)",
	"overall.displacement": "a weight, not a shape",
	"hull.form": "the stations' shape follows it; no public lines to measure against",
	"island.levels": "decks inside the island, not its outside",
	"island.placement": "relative to an unnamed earlier carrier",
	"island.taller": "relative to an unnamed earlier carrier",
	"arresting.engines": "below the deck",
	"arresting.runout": "the flight core's arresting gear (carrier.go), tested in carrier_test.go",
	"catapults.force": "the flight core's catapult (carrier.go), tested in carrier_test.go",
	"catapults.speed": "the flight core's cap on a shot, written into the ship file",
	"catapults.profile": "the flight core's catapult (carrier.go), tested in carrier_test.go",
	"markings.colours": "the paint's colours, measured from the photos (layout.paint)",
	"markings.lens": "the shore layout's lens, a check on the Ford's when the lens is placed",
	"radio.tacan": "the flight core's, not the model's",
	"layout.catapults": "tracks, batteries and strokes the build writes as given; the shuttles' and deflectors' joints are tested in test_build.py",
	"layout.fittings": "fittings' sizes the build writes as given",
	"layout.landing": "the landing line and wires the build writes as given",
	"layout.consoles": "the consoles the build writes as given; their motion is tested in test_build.py",
	"layout.antennas": "the antennas the build writes as given; their motion is tested in test_build.py",
	"layout.parking": "a placed spot the build writes as given",
	"layout.sponsons": "built as given (references/research/sides, stern); the photo match checks their corners",
	"layout.weapons": "built as given; test_arms checks each mount's joints, muzzles and clearance",
	"layout.vehicles": "the deck's vehicles built as given (references/research/vehicles); test_build checks where each kind's parts stand and the footprints the ship file carries",
	"layout.domes_edge": "built as given",
	"layout.gallery": "the catwalks, rafts, nets and the rest round the deck's edge, built as given (references/research/gallery); test_gallery checks their parts",
	"layout.finish": "how rough and how metallic each of the flight deck's surfaces is (paint.py surface()); test_paint checks what each wears",
	"layout.weathering": "the paint's wear by rule (weather.py); test_weather checks the rules, test_build the atlas",
	"layout.wear": "the deck's wear by rule from measured numbers (paint.py); test_paint holds the tyres to the band measured in dvids7694421 and the soot to its panels",
	"layout.coaming": "built as given (dvids9478807); test_build checks its wall, scuppers and pillars",
	"layout.antenna_house": "built as given (references/research/rebuild-2026-12/house); test_edge checks its parts",
	"layout.regions": "her damage regions' bounds; defences.py checks the regions cut to them on the built ship",
	"layout.tubs": "built as given (references/research/stern); test_build checks a tub's floor, railing and knee",
	"layout.transom": "built as given (references/research/transom, stern); test_build checks the face, its folds and its bay, test_stern the parts about it",
	"layout.lettering": "plates built as given; test_build checks each reads from outside its face",
	"layout.lens": "the lens the build writes as given, for the engine to draw its lights; test_build checks its housing's boards, lamps, cells and chain",
	"layout.lights": "the lights the build writes as given, for the engine to draw",
	"layout.paint": "colours paint.py draws, not a shape",
	"layout.markings": "the markings paint.py draws; their widths and spacings are checked against markings.*",
	"layout.stains": "the darkening paint.py draws over the markings, not a shape",
}

# What was guessed, by its text in facts.json: (how many times it says so, what and why)
GUESSES = {
	"layout.about": (1, "says what the notes mean by a guess; none of its own"),
	"layout.notes.deck": (1, "how deep the edge plate is: no photo looks along it"),
	"layout.notes.fittings": (7, "how high the shuttle stands, how deep the deflector's back and its pit are, how far down the console's well goes, the whips' thickness and the arms of the sheaves no close-up shows, from their twins"),
	"layout.notes.elevators": (6, "what lies inside a platform and under its edge, taken from what must carry it on its rails; the plating's thickness; the room before each hangar door, seen only from inside through no solved camera; and the small sizes of the doors' seam and fitting, the depth of the rails' slots and how far the walls' panels stand out"),
	"layout.notes.catapults": (1, "where each shuttle stands at battery and how far it runs, inside the lengths the sources give"),
	"layout.notes.takeoff": (1, "where the F-35B's run lies: the ship has no marks for one"),
	"layout.notes.landing": (2, "the crown of the wires' supports, inside the Mk 7 manual's range, and how high the barricade's stanchions stand when raised"),
	"layout.notes.hull": (1, "how the plating over the water aft, as measured, runs on down to the dry dock's sections under it"),
	"layout.notes.exhausts": (1, "the small sizes of the port quarter's exhausts, their bracket, and how far in the box under the rafts runs, hidden behind its own face"),
	"layout.notes.lights": (4, "how far the island's flood lights stand out; and the deck's status, elevator and other lights no photo shows lit, placed by the rules the CV NATOPS gives"),
	"layout.notes.antennas": (2, "the parts of the whips' housings; on the forward mast its head plate's outline from above, its lights' aim and its cables' run behind it"),
	"layout.notes.bow": (1, "the flare aft of x 105, where neither head-on photo sees it square, and the waterplane forward of it, inside the bounds the photos set"),
	"layout.notes.transom": (3, "what lies deep in the stern's bay, where the photos end in shade, the transom's run to the keel under water, the sizes of its small fastenings, and how deep its two outlets go"),
	"layout.notes.deck2": (1, "which markings are left out because no photo reads them"),
	"layout.notes.island2": (2, "the port whips' hinge housings; and which of the island's fittings were still to be measured, most of them since (layout.notes.mast)"),
	"layout.notes.tubs": (2, "the railing's height, and the gun's size, from the crewman beside it"),
	"layout.notes.front": (3, "the forefoot under water and the hollow it runs out through onto the bulb: the dry-dock photo shows them from ahead only"),
	"layout.notes.vehicles": (1, "what the crane's photos leave out of sight between its girders, and its plates' thicknesses"),
	"layout.notes.weathering": (1, "the wear and roughness of the smallest paints, from those beside them"),
	"layout.notes.overhead": (1, "the hatch covers' handles: the photo that shows them has no solved camera"),
	"layout.notes.iccs": (2, "the waist console's outboard side and foot: one photo shows it, from inboard"),
	"layout.notes.roofs": (1, "how far the dome deck's lip runs, from the radome's pedestal on it"),
	"layout.notes.anchors": (3, "how the shank turns into its pipe, the bore's depth and the flukes behind it, and the hood's rim between its measured corners, drawn over four views"),
	"layout.notes.chocks": (3, "how deep the chocks and vents go, dark in every photo, and the rope's marks on their lips"),
	"layout.notes.straps": (2, "how far the straps up her flare stand off the plating, and that they start at its foot"),
	"layout.notes.profiles": (1, "the boat cradle's saddles, the bay's hoist and hose station, and what lies behind its opening"),
	"layout.notes.openings": (4, "how deep every opening in her side goes, dark in every photo, the small sections of their frames and sills, how steep the plates under four bays' sills stand, and how far in the boat in the starboard bay stands, what lies under her covers, and the lean of the plates under the boat deck's opening"),
	"layout.notes.sides2": (2, "how far in the port balcony's back wall stands, and the midships mount's ribs, the thickness of its shell and its yoke's height"),
	"layout.notes.lens": (1, "how many braces cross between the brackets under the lens's platform"),
	"layout.notes.sides4": (2, "how far in the port Phalanx's shields, the gallery behind it and the console's sponson reach, how far the overhang's wall stands proud, the door's small fittings and where the hanging pipes enter the side"),
	"layout.notes.gallery": (3, "the hose stations' valves and pipes, the drums' bands, what the catwalks hide under the deck, and the clips, straps and axles that hold what the photos show off its catwalk; to port at the bow, the leaning boxes' sections, the boom's slope and the posts aft of x 95"),
	"layout.notes.tower": (1, "the island's rooms behind their glass, the beams under its walkways where no photo looks up, and its smallest fastenings"),
	"layout.notes.mast": (1, "the mast's smallest fittings: the photos that show it are from the pier"),
	"layout.notes.weapons": (2, "how the mounts' far sides look, their small fastenings, and how near the water a mount may fire"),
	"layout.notes.antenna_house": (1, "three small joints of the radome and its whip"),
	"layout.notes.underwater": (1, "where the shafts, struts, rudders and bilge keels stand and how thick they are, from what must clear and hold what: one photo shows her screws"),
	"layout.notes.quarter": (1, "the port aft sponson's deck: the net's lower half, how far the signal officers' platform runs in, and what stands in shade or behind"),
	"layout.notes.quarter2": (1, "the starboard quarter: the pipes and conduits on the wall under the catwalk, small fittings' sizes, and what the pole stowed along the rail is"),
	"layout.notes.sides3": (5, "how far in the waist's bay and notch go and the forward bay's pipe frame stands, and the small forms of the balconies"),
	"layout.notes.finish": (1, "how rough and how metallic each surface of the flight deck is: no photo measures it"),
	"layout.weapons.travel.note": (1, "how far the Mk 29 and the Mk 49 turn and elevate: no official source found gives it"),
	"layout.weapons.travel.source": (1, "the same"),
	"layout.regions.source": (1, "her arrangement below decks: no source gives it"),
	"layout.regions.note": (1, "where the bulkheads between her regions stand, by the other carriers' share of her length, and which antenna jets find her by"),
}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def entries(facts):
	# Every entry a check must account for: dicts that cite a source or carry
	# several sources' values, and layout's placements
	out = []

	def walk(o, path):
		if path.startswith("layout.") and path.count(".") == 1:
			out.append(path)
			return
		if isinstance(o, dict):
			if "source" in o or "values" in o:
				out.append(path)
				return
			for k, v in o.items():
				if k not in ("about", "note", "notes", "where", "also", "unit", "use"):
					walk(v, f"{path}.{k}" if path else k)

	walk(facts, "")
	return out


def area(outline):
	# Unsigned area of a plan polygon [[x, z], ...]
	return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1]))) / 2


def level(ring, x, z):
	# The height of a flat plate (corners [x, y, z]) over a plan point
	ring = np.array(ring, float)
	middle = ring.mean(axis=0)
	normal = np.linalg.svd(ring - middle)[2][2]
	return middle[1] - ((x - middle[0]) * normal[0] + (z - middle[2]) * normal[2]) / normal[1]


def folds(deck):
	# The round-down's plates, each a list of corners
	r = deck.get("round")
	return [[r["points"][n] for n in names] for names in r["plates"]] if r else []


def folded(deck, points):
	# Which plan points (N, [x, z]) lie over the round-down's plates
	plans = [[[x, z] for x, _, z in ring] for ring in folds(deck)]
	return np.array([any(inside(plan, x, z) for plan in plans) for x, z in points], bool)


def rounding_miss(tris, plates):
	# The worst gap between a deck's top (triangles, ship frame) and its
	# round-down's plates, sampled every 0.4 m across each, 5 cm and more
	# inside its edges; infinite where the deck has nothing over a point
	worst, count = 0.0, 0
	for ring in plates:
		plan = [[x, z] for x, _, z in ring]
		(x0, z0), (x1, z1) = np.min(plan, axis=0), np.max(plan, axis=0)
		for x in np.arange(x0 + 0.05, x1, 0.4):
			for z in np.arange(z0 + 0.05, z1, 0.4):
				if not all(inside(plan, x + dx, z + dz) for dx in (-0.05, 0.05) for dz in (-0.05, 0.05)):
					continue
				count += 1
				found = []
				a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
				den = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
				ok = np.abs(den) > 1e-12
				l1 = np.where(ok, ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / np.where(ok, den, 1), -1)
				l2 = np.where(ok, ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / np.where(ok, den, 1), -1)
				over = np.minimum(np.minimum(l1, l2), 1 - l1 - l2) >= -1e-9
				found = l1[over] * a[over, 1] + l2[over] * b[over, 1] + (1 - l1[over] - l2[over]) * c[over, 1]
				worst = max(worst, float(np.abs(found - level(ring, x, z)).max()) if len(found) else math.inf)
	return worst if count else math.inf


def hits(tris, origin, direction, reach):
	# Whether a ray from origin meets one of the triangles (N, 3, 3) within
	# reach, either side of it
	origin, direction = np.asarray(origin, float), np.asarray(direction, float)
	end = origin + direction * reach
	low, high = np.minimum(origin, end) - 1e-6, np.maximum(origin, end) + 1e-6
	tris = tris[np.all((tris.max(axis=1) >= low) & (tris.min(axis=1) <= high), axis=1)]
	a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
	p = np.cross(direction, e2)
	det = np.einsum("ij,ij->i", e1, p)
	ok = np.abs(det) > 1e-12
	inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
	s = origin - a
	u = np.einsum("ij,ij->i", s, p) * inv
	q = np.cross(s, e1)
	v = (q @ direction) * inv
	t = np.einsum("ij,ij->i", e2, q) * inv
	return bool((ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6) & (t < reach)).any())


def inside(outline, x, z):
	# Whether plan point (x, z) lies inside the polygon [[x, z], ...]
	crossings = 0
	for (ax, az), (bx, bz) in zip(outline, outline[1:] + outline[:1]):
		if (az > z) != (bz > z) and x < ax + (z - az) * (bx - ax) / (bz - az):
			crossings += 1
	return crossings % 2 == 1


def result(fact, what, expected, measured, tolerance, unit="m"):
	return {"fact": fact, "what": what, "expected": float(expected), "measured": float(measured), "tolerance": tolerance, "unit": unit}


class Ship:
	def __init__(self, glb, ship):
		self.path = glb
		self.model = verify.Model(glb)
		self.ship = json.loads(Path(ship).read_text())
		self.parts = self.model.parts()
		self.layout = FACTS["layout"]

	def points(self, names, materials=None):
		parts = self.model.parts(materials=materials) if materials else self.parts
		found = [parts[n].reshape(-1, 3) for n in names if n in parts]
		if not found:
			raise KeyError(", ".join(names))
		return np.concatenate(found)


def breadth(tris, x, y, side):
	# The hull's outermost half-breadth at (x, y) on a side (1 starboard, -1
	# port), from its section at x; None where nothing crosses that height
	segments = verify.cut(tris, [x, 0, 0], [1, 0, 0])
	a, b = segments[:, 0], segments[:, 1]
	across = ((a[:, 1] - y) * (b[:, 1] - y) <= 0) & (np.abs(b[:, 1] - a[:, 1]) > 1e-9)
	t = (y - a[across, 1]) / (b[across, 1] - a[across, 1])
	reach = side * (a[across, 2] + (b[across, 2] - a[across, 2]) * t)
	return float(reach.max()) if len(reach) else None


def flare(ship):
	# The bow's flare as built (hull.flare): through its stations'
	# half-breadths at every height from where it has eased out of the
	# waterline up to the gallery's foot, each side, and folding at its fold
	# where the photos see it crisp; the worst miss of the hull's outermost
	# half-breadth
	f = ship.layout["hull"].get("flare")
	if not f:
		return
	deck = ship.layout["deck"]
	under = deck["height"] - deck["thickness"]
	tris = ship.parts["hull"]
	for s in f["stations"]:
		for name, side in (("starboard", 1), ("port", -1)):
			gallery = sorted(ship.layout["hull"]["gallery"][name])
			foot = under - np.interp(s["x"], [p[0] for p in gallery], [p[1] for p in gallery])
			misses = []
			for y, z in zip(f["heights"], s["breadths"]):
				if f["fade"] <= y < foot - 1e-6:
					reach = breadth(tris, s["x"], y, side)
					misses.append(math.inf if reach is None else abs(reach - z))
			yield result("layout.hull", f"the bow's flare through station {s['x']:g}'s half-breadths, {name}", 0, max(misses), 0.03)


# What the photos measure of the hawse hoods (layout.notes.anchors), each point
# triangulated on both sides of the bow (dvids9688116 with dvids3299641) and
# the two averaged: the rim's sharp corner by the crown, its upper outboard end
# and its lower inboard corner, and the notch between the two corners. And the
# port hood as dvids9688116 sees it past the stem, from that camera's eye
HOOD = {"rim": {"corner by the crown": (153.11, 9.70, 7.53), "upper outboard end": (152.55, 10.86, 8.16), "lower inboard corner": (151.53, 9.10, 6.28),
		"notch near the crown": (153.00, 9.93, 7.20), "notch at its deepest": (152.66, 9.93, 6.37)},
	"eye": (289.9, 6.0, 67.4)}


def anchors(ship):
	# The anchors housed at the bow (layout.anchors): each hawse pipe's hood
	# through the points the photos measure of its rim (HOOD); and the bow
	# leaving the port hood's corner and crown in view where dvids9688116 sees
	# them, no plating between them and its eye (a fuller bow hid them)
	a = ship.layout.get("anchors")
	if not a:
		return
	ship.points(["anchors"])
	hood = ship.model.parts(materials=["grey", "hawse"])["anchors"].reshape(-1, 3)   # the hood's grey, weathered (layout.weathering)
	for name, side in (("starboard", 1), ("port", -1)):
		for what, p in HOOD["rim"].items():
			yield result("layout.anchors", f"the {name} hawse hood's rim off its {what}", 0, float(np.linalg.norm(hood - np.array(p) * [1, 1, side], axis=1).min()), 0.2)
	eye = np.array(HOOD["eye"])
	hidden = 0
	for p in (HOOD["rim"]["corner by the crown"], a["crown"]):
		ray = np.array(p, float) * [1, 1, -1] - eye
		hidden += hits(ship.parts["hull"], eye, ray / np.linalg.norm(ray), float(np.linalg.norm(ray)) - 0.5)
	yield result("layout.anchors", "the port hawse hood's corner and crown hidden by the bow in dvids9688116", 0, hidden, 0.5, unit="points")


def unworn(groups, wearing):
	# The nodes still wearing a plain paint that a weathered group (each
	# {material, from}) takes on other nodes: a part added since, which its
	# group does not name, drawn flat and bright. `wearing` gives each paint's
	# nodes. The hatches' and vehicles' panels are flat by choice (layout.notes.weathering)
	chosen = {("panel", "hatches"), ("panel", "vehicles")}
	taken = {g["from"] for g in groups if "from" in g} - {g["material"] for g in groups}
	return sorted((paint, node) for paint in taken for node in wearing.get(paint, ()) if (paint, node) not in chosen)


def guard(fact, what, make):
	# A check whose part is not built yet reports it as missing, not a crash
	try:
		yield from make()
	except KeyError as missing:
		yield {"fact": fact, "what": what, "missing": f"{missing} not built"}


def checks(ship):
	deck = ship.layout["deck"]
	height = deck["height"]

	def overall():
		top = ship.points(["deck"])
		yield result("overall.length", "the flight deck's length overall", FACTS["overall"]["length"]["values"][0]["value"] * FT,
			top[:, 0].max() - top[:, 0].min(), 1.0)
		plan = area(deck["outline"]) + sum(area(e["outline"]) for e in ship.layout["elevators"])
		square = next(v for v in FACTS["overall"]["area"]["values"] if v["unit"] == "ft2")
		yield result("overall.area", "the flight deck's plan with its elevators", square["value"] * FT * FT, plan, round(0.03 * square["value"] * FT * FT), "m2")
	yield from overall()

	def hull():
		h = ship.ship["hull"]
		water = h["waterline"]
		yield result("overall.waterline", "the hull's waterline, transom to stem", value(FACTS["overall"]["waterline"]) * FT, water["stem"] - water["stern"], 2.0)
		yield result("overall.beam.waterline", "the hull's beam on the waterline", value(FACTS["overall"]["beam"]["waterline"]) * FT,
			2 * max(q[1] for q in water["half"]), 0.3)
		yield result("hull.draught.deployed", "the keel below the waterline", value(FACTS["hull"]["draught"]["deployed"]) * FT, h["draught"], 0.05)
		boot = ship.points(["hull"], materials=["boot"])
		yield result("hull.boot", "the boot top above the waterline", (value(FACTS["hull"]["boot"]) - value(FACTS["hull"]["draught"]["deployed"])) * FT,
			boot[:, 1].max(), 0.05)
		stem = sorted(ship.layout["hull"]["stem"], key=lambda q: q[1])
		on = np.interp(0.0, [q[1] for q in stem], [q[0] for q in stem])
		yield result("layout.hull", "the stem on the waterline, where its layout puts it", on, water["stem"], 0.01)
		keel = ship.points(["hull"])[:, 1].min()
		yield result("layout.hull", "the keel, as deep as its layout's deepest station", min(q["points"][0][0] for q in ship.layout["hull"]["stations"]), keel, 0.01)
		yield from flare(ship)
	yield from guard("hull", "the hull", hull)
	yield from guard("anchors", "the anchors", lambda: anchors(ship))

	def island():
		base = [p for p in ship.ship["island"]["prisms"] if abs(p["bottom"] - height) < 1e-6]
		if not base:
			raise KeyError("island base")
		plan = np.array([q for p in base for q in p["outline"]])
		yield result("island.length", "the island's base, fore and aft", value(FACTS["island"]["length"]) * FT, plan[:, 0].max() - plan[:, 0].min(), 1.0)
		yield result("island.width", "the island's base, athwartships", value(FACTS["island"]["width"]) * FT, plan[:, 1].max() - plan[:, 1].min(), 1.0)
		i = ship.layout["island"]
		block = max(p["top"] for p in i["prisms"] if not p["name"].startswith(("mast", "gaff")))   # the mast's parts left out
		tops = [max(q[0] for q in d["profile"]) if "profile" in d else d["centre"][1] + d["radius"] for d in i.get("domes", [])]   # a turned radome's profile, or a sphere
		# the parts drawn as they are given; the mast's and the blocks' stand-ins
		# are only the ship file's (layout.notes.island), the mast a detail
		drawn = [p["top"] for p in i["prisms"] + i.get("poles", []) if p.get("drawn", True)]
		yield result("layout.island", "the island's highest point, where its layout puts it", max(drawn + tops), ship.points(["island"])[:, 1].max(), 0.01)
		pole = max(p["top"] for p in i["poles"])
		yield result("layout.island.mast", "how far the mast falls short of the ship file's pole (its whip stands over it)", 0, max(0.0, pole - ship.points(["island_details"])[:, 1].max()), 0.01)
		yield result("island.height", "the island's block above the deck (the mast left out)", value(FACTS["island"]["height"]) * FT, block - height, 1.5)
	yield from guard("island", "the island", island)

	def elevators():
		built = sorted(n for n in ship.parts if n.startswith("elevator_") and n[len("elevator_"):].isdigit())   # the platforms, not their edges and nets
		yield result("elevators.count", "elevators built", value(FACTS["elevators"]["count"]), len(built), 0, "")
		for name in built:
			points = ship.points([name])
			top = points[np.abs(points[:, 1] - height) < 1e-4][:, [0, 2]]
			outline = np.array(next(e["outline"] for e in ship.layout["elevators"] if f"elevator_{e['number']}" == name))
			# the platform's top meets its layout's corners
			gap = max(np.linalg.norm(top - corner, axis=1).min() for corner in outline)
			yield result("layout.elevators", f"{name}'s top at its layout's corners", 0, gap, 0.01)
			# a trapezoid, wider at the deck's edge: its long side, and its depth
			# from the inboard edge out
			top_z = np.abs(top[:, 1])
			sides = [np.linalg.norm(outline[i] - outline[(i + 1) % 4]) for i in range(4)]
			# the published size is one starboard elevator's (facts.json says which)
			if name == f"elevator_{FACTS['elevators']['length']['elevator']}":
				yield result("elevators.length", f"{name}'s long side", value(FACTS["elevators"]["length"]) * FT, max(sides), 1.0)
				# where the photos and the published figure disagree, the entry says which the model uses
				width = FACTS["elevators"]["width"]
				want = width["measured"]["value"] if width.get("use", "").startswith("measured") else value(width) * FT
				yield result("elevators.width", f"{name}'s depth inboard", want, top_z.max() - top_z.min(), 0.5)
	yield from elevators()

	def fittings():
		yield result("arresting.wires", "wires in the ship file", value(FACTS["arresting"]["wires"]), len(ship.ship["landing"]["wires"]), 0, "")
		yield result("arresting.target", "the wire the landing aims at", value(FACTS["arresting"]["target"]), ship.ship["landing"]["target"], 0, "")
		yield result("catapults.count", "catapults in the ship file", value(FACTS["catapults"]["count"]), len(ship.ship["catapults"]), 0, "")
	yield from fittings()

	def takeoff():
		# the run without a catapult: the level deck's end, each start's run to it, and nothing standing
		# in it. A deflector turns about a line across the ship, so its width at rest is its width raised
		run, tall = ship.ship["takeoff"], 0.15
		(aft, z), (end, _) = run["line"]
		flat = ship.parts["deck"][ship.parts["deck"][..., 1].min(1) > height - 0.02]
		under = flat[(flat[..., 2].min(1) < z) & (flat[..., 2].max(1) > z)]
		yield result("layout.takeoff", "where the level deck ends along the takeoff run", end, under[..., 0].max(), 0.05)
		yield result("layout.takeoff", "the starts' runs to it", 0, max(abs(s["x"] + s["lip"] - end) for s in run["starts"]), 0.001)
		clear = [math.inf]
		for name, tris in ship.parts.items():
			x, y, across = tris[..., 0], tris[..., 1], tris[..., 2]
			near = (x.max(1) > aft) & (x.min(1) < end) & (("_deflector" in name) | ((y.max(1) > height + tall) & (y.min(1) < height + 8)))
			clear += [np.maximum(np.maximum(across.min(1) - z, z - across.max(1)), 0)[near].min()] if near.any() else []
		yield result("layout.takeoff", "how far the run is clear to the nearer side, the deflectors raised", run["width"] / 2, min(clear), 0.05)
	yield from takeoff()

	def markings():
		marks = {m["name"]: m for m in ship.layout["markings"]}
		M = FACTS["markings"]
		yield result("markings.centreline", "the centreline's width", value(M["centreline"]) * FT, marks["centreline"]["width"], 0.01)
		# its yellow runs on over the round-down's white to end part of the way
		# down its lowest plate, short of the lip (DVIDS 7694418, 7107228,
		# 7107229)
		x, z = marks["centreline"]["points"][0]
		names, points = deck["round"]["plates"], deck["round"]["points"]
		foot = next((level([points[n] for n in plate], x, z) for plate in names if inside([[points[n][0], points[n][2]] for n in plate], x, z)), height)
		yield result("markings.centreline", "how far down the round-down the centreline's yellow ends", 0.93, height - foot, 0.1)
		order = [m["name"] for m in ship.layout["markings"]]
		yield result("markings.centreline", "the centreline's yellow drawn over the ramp", 1, order.index("centreline_yellow_1") > order.index("ramp"), 0, "")
		# the bow control station's band right outside its lid's rim on every
		# side (DVIDS 9405623, 9405624): each side's middle half its width out
		# from the lid's outline
		lid = next(c for c in ship.layout["consoles"] if c["name"] == "bow")["outline"]
		edges = list(zip(lid, lid[1:] + lid[:1]))
		def off(p):
			return min(abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.dist(a, b) for a, b in edges)
		for name in ("console_bow_surround", "console_bow_surround_stripes"):
			band = marks[name]
			middles = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(band["points"], band["points"][1:])]
			worst = max(abs(off(p) - band["width"] / 2) for p in middles)
			yield result("shape.console_band", f"{name}'s inner edge off the bow station's lid", 0, worst, 0.02)
		yellow = sorted((m for n, m in marks.items() if n.startswith("centreline_yellow_")), key=lambda m: m["points"][0][0])
		inner = [math.dist(*m["points"]) for m in yellow[1:-1]]
		yield result("markings.sections", "the centreline's whole yellow sections", value(M["sections"]) * FT, np.mean(inner), 0.05)
		for side in ("port", "starboard"):
			yield result("markings.edges.outer", f"the {side} outer edge stripe's width", value(M["edges"]["outer"]) * FT, marks[f"edge_{side}_outer"]["width"], 0.01)
			yield result("markings.edges.inner", f"the {side} inner edge stripe's width", value(M["edges"]["inner"]) * FT, marks[f"edge_{side}_inner"]["width"], 0.01)
			bars = sorted((np.mean(m["outline"], axis=0) for n, m in marks.items() if n.startswith(f"bar_{side}_")), key=lambda q: q[0])
			gaps = [math.dist(a, b) for a, b in zip(bars, bars[1:])]
			step = value(M["edges"]["bars"])[1] * FT
			# a gap of two intervals is a bar the wires' supports replace
			yield result("markings.edges.bars", f"the {side} bars' interval", step, np.mean([g / round(g / step) for g in gaps]), 0.1)
		yield result("markings.ramp", "the ramp stripe's width", value(M["ramp"]) * FT, marks["ramp"]["width"], 0.01)
	yield from markings()

	def plan():
		# the deck's top at its height but for its round-down, and its outline
		# covered in plan but for the blast deflectors' openings, cut from it
		top = ship.points(["deck"])
		top = top[~folded(deck, top[:, [0, 2]]) & (top[:, 0] > min(x for ring in folds(deck) or [[[0, 0, 0]]] for x, _, _ in ring) + 8)]
		yield result("layout.deck", "the deck's top at its layout height", height, top[:, 1].mean(), 0.001)
		tris = ship.parts["deck"]
		cross = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
		openings = sum(math.dist(*c["deflector"]["hinge"]) * c["deflector"]["depth"] for c in ship.layout.get("catapults", []) if c.get("deflector"))
		yield result("layout.deck", "the deck's top covers its layout outline but the deflectors' openings", area(deck["outline"]) - openings, 0.5 * np.abs(cross[:, 1]).sum(), 1.0, "m2")
	yield from plan()

	def shapes():
		hull = ship.points(["hull"])
		yield result("shape.deck", "hull standing above the deck's underside", 0, max(0.0, hull[:, 1].max() - (height - deck["thickness"])), 0.01)
		# under the water her two sides are one: over it the wells' blisters,
		# the quarters and the openings differ
		tris = np.concatenate([p for n, p in ship.parts.items() if n in ("hull", "hull_underwater")])
		under = hull[hull[:, 1] < 0]
		aft, forward, low = under[:, 0].min() + 5, under[:, 0].max() - 5, under[:, 1].min()
		worst, met = 0.0, 0
		for x in np.linspace(aft, forward, 60):
			for y in np.linspace(low * 0.9, low * 0.05, 6):
				port, starboard = (breadth(tris, x, y, side) for side in (-1, 1))
				if port is not None or starboard is not None:
					worst, met = max(worst, abs((port or 0.0) - (starboard or 0.0))), met + 1
		assert met, "no section of the hull under water"
		yield result("shape.mirror", "the hull under water, port against starboard", 0, worst, 0.05)   # their triangles run across differently
	yield from guard("shape", "the hull's shapes", shapes)

	def worn():
		groups = ship.layout["weathering"]["groups"]
		names = {m for part in ship.model.meshes for _, m in part}
		flat = unworn(groups, {m: list(ship.model.parts(materials=[m])) for m in names})
		where = " (" + "; ".join(f"{paint} on {node}" for paint, node in flat[:6]) + ")" if flat else ""
		yield result("shape.worn", f"nodes left in a plain paint that a weathered group takes elsewhere{where}", 0, len(flat), 0, "")
	yield from guard("shape.worn", "the weathered paints", worn)

	def standing():
		island = ship.points(["island"])
		yield result("shape.island", "island reaching below the deck", 0, max(0.0, height - island[:, 1].min()), 0.01)
	yield from guard("shape.island", "the island's shape", standing)

	def rounding():
		# the round-down: the deck's surface on the layout's plates, all over
		# each, and its folds at the heights the photos give
		if not deck.get("round"):
			return
		yield result("shape.round_down", "the deck's top off its round-down's plates", 0, rounding_miss(ship.parts["deck"], folds(deck)), 0.02)
	yield from guard("shape.round_down", "the round-down", rounding)

	def pole():
		# the drop-light pole (references/research/drop): its yellow from its
		# foot to its top with nothing in its gap, nothing of the walkway aft
		# of it, so it shows unbroken past the walkway from astern, and the
		# recess's raised deck out past it at the gap's foot
		d, floor = ship.layout["transom"]["drop"], ship.layout["transom"]["floor"]
		parts = ship.model.parts(materials=["yellow", "trim"])   # its yellow, weathered (layout.weathering's trim)
		if "transom_fittings" not in parts:
			raise KeyError("transom_fittings")
		tris = parts["transom_fittings"]
		tris = tris[np.all((np.abs(tris[:, :, 0] - d["x"]) < d["depth"]) & (np.abs(tris[:, :, 2] - d["z"]) < d["width"]), axis=1)]
		yield result("shape.drop", "the drop-light pole's top", d["top"], tris[:, :, 1].max(), 0.01)
		yield result("shape.drop", "the drop-light pole's foot", d["bottom"], tris[:, :, 1].min(), 0.01)
		# a yellow face reaching into the gap, whatever its corners
		low, high = d.get("gap", [d["top"], d["top"]])
		across = (tris[:, :, 1].min(axis=1) < high - 1e-3) & (tris[:, :, 1].max(axis=1) > low + 1e-3)
		yield result("shape.drop", "the drop-light pole's yellow faces reaching into its gap", 0, int(across.sum()), 0, "")
		# every face of the transom's fittings (the walkway is weathered, so
		# in no one material); the rays below start clear of the pole's own
		walk = ship.parts["transom_fittings"]
		across = (d["z"] - d["width"] / 3, d["z"], d["z"] + d["width"] / 3)
		aft = d["x"] - d["depth"] / 2 - d["width"] / 2 * abs(math.sin(math.radians(d.get("turn", 0.0))))
		blocked = sum(hits(walk, [aft - 0.01, level, z], [-1.0, 0, 0], 4) for level in np.arange(floor - 1.75, floor, 0.1) for z in across)
		yield result("shape.drop", "lines of sight aft from the pole that the walkway blocks", 0, blocked, 0, "")
		# the recess's raised deck runs out past the pole at its gap's foot,
		# interrupting it (7694418): something under each point just aft of
		# the pole there, within 0.6 m of the foot
		if "gap" in d:
			under = sum(hits(walk, [aft - 0.05, d["gap"][0] + 0.6, z], [0, -1.0, 0], 0.61) for z in across)
			yield result("shape.drop", "points just aft of the pole at its gap's foot with a deck under them", len(across), under, 0, "")
	yield from guard("shape.drop", "the drop-light pole", pole)

	def platforms():
		# every open edge of the transom's decks railed (the photos rail every
		# one: references/research/drop): sampled every 0.25 m clear of the
		# corners, an edge is open where nothing stands within 1 m below just
		# beyond it (a deck it steps down to) and no wall rises just beyond it,
		# and railed where something stands 0.3-1.6 m over the deck within
		# 0.5 m inside it. The walkway's cut round the drop-light pole, where
		# the pole's ladder comes down, is open in every photo.
		t = ship.layout["transom"]
		tris = np.concatenate([p[p[:, :, 0].min(axis=1) < t["face"] + 6] for p in ship.parts.values()])
		details = {e["name"]: e for e in t["details"]}
		(xa, za), (xb, zb) = t["platform"]["aft"]
		edge = t["rake"]["edge"]
		inner = lambda z: float(np.interp(z, [q[1] for q in edge], [q[0] for q in edge]))
		landing, gun = t["landing"], t["gun_deck"]
		gap = landing["step"]["z"]
		plane = lambda q: [q[0], q[1], stern.quarter(gun["plane"], q[0], q[1]) if q[2] is None else q[2]]   # a corner without a z lies on the hull's quarter's plane
		rings = [[plane(q) for q in r] for r in gun["body"]]
		decks = [
			("mezzanine", details["mezzanine"]["outline"], details["mezzanine"]["top"]),
			("walk", details["bay_walk"]["outline"], details["bay_walk"]["top"]),
			("platform", [[inner(za), za], [xa, za], [xb, zb], [inner(zb), zb]], t["floor"]),
			("walkway", [[t["face"] + 0.3, 1.4]] + [[inner(z), z] for z in (1.4, 4, 7, 10, 12.3)] + [[t["face"] + 0.3, 12.3]], t["floor"]),
			("gun deck", [[q[0][0], q[0][2]] for q in rings[:1]] + [[q[1][0], q[1][2]] for q in rings] + [[rings[-1][0][0], rings[-1][0][2]]], gun["floor"]),
			("landing", [[ship.layout["hull"]["transom"]["x"], landing["z"][0]], [landing["x"], landing["z"][0]], [landing["x"], landing["z"][1]], [ship.layout["hull"]["transom"]["x"], landing["z"][1]]], landing["y"] + 0.05),
		]
		d = t["drop"]
		# the bars that close the mezzanine's aft edge in place of a railing
		guard = [q[2] for q in details["mezzanine_guard"]["path"]] if "mezzanine_guard" in details else None
		down = np.array([0, -1.0, 0])
		bare, opened = [], set()
		for name, outline, top in decks:
			for a, b in zip(outline, outline[1:] + outline[:1]):
				a, b = np.array(a, float), np.array(b, float)
				span = np.linalg.norm(b - a)
				if span < 0.4:
					continue
				along = (b - a) / span
				out = np.array([along[1], -along[0]])
				middle = (a + b) / 2
				if inside(outline, *(middle + out * 0.05)):
					out = -out
				for s in np.arange(0.15, span - 0.15 + 1e-9, 0.25):
					x, z = a + along * s
					if name == "walkway" and abs(z - d["z"]) < 1.6:
						continue
					if name == "mezzanine" and guard and out[0] < -0.9 and guard[0] - 0.4 < z < guard[-1] + 0.1:
						continue
					if name == "landing" and x < landing["x"] + 0.05 and gap[0] - 0.1 < z < gap[1] + 0.1:
						continue   # where the boats lie
					beyond = [x + out[0] * 0.2, top + 0.3, z + out[1] * 0.2]
					if hits(tris, beyond, down, 1.3):
						continue
					# (from far enough in that a wall the deck runs into is ahead of it)
					if hits(tris, [x - out[0] * 0.25, top + 0.25, z - out[1] * 0.25], [out[0], 0, out[1]], 0.75):
						continue
					opened.add(name)
					if not any(hits(tris, [x - out[0] * k, top + 1.6, z - out[1] * k], down, 1.3) for k in np.arange(0.0, 0.51, 0.05)):
						bare.append((name, round(float(x), 2), round(float(z), 2)))
		yield result("shape.platforms", "transom decks with an open edge found", len(decks), len(opened), 0, "")
		where = ""
		if bare:
			names = sorted({b[0] for b in bare})
			where = " (" + "; ".join(f"{n} {[b[1:] for b in bare if b[0] == n][:3]}" for n in names) + ")"
		yield result("shape.platforms", f"points along the transom decks' open edges with no railing{where}", 0, len(bare), 0, "")
	yield from guard("shape.platforms", "the transom decks' railings", platforms)

	def railings():
		# every island railing and chain (references/research/roofs) clear of
		# every radome: across the railing's height, its bars no nearer a
		# radome's axis than the radome's profile there
		island = ship.layout["island"]
		fitted = island["details"] + (tower.parts(island["tower"])[1] if "tower" in island else []) + (mast.parts(island["mast"]) if "mast" in island else [])
		lines = [(d.get("name", d["kind"]), d["path"], d["height"]) for d in fitted if d["kind"] == "railing"]
		lines += [(d["name"], d["path"], 0.0) for d in island["details"] if d["name"].startswith("aft_platform_chain_") and d["kind"] == "path"]
		worst, where = 0.0, ""
		for dome in island["domes"]:
			profile = dome.get("profile")
			if not profile:
				continue
			heights, radii = [q[0] for q in profile], [q[1] for q in profile]
			cx, cz = dome["centre"]
			for name, path, rise in lines:
				for a, b in zip(path, path[1:]):
					ax, az, bx, bz = a[0] - cx, a[2] - cz, b[0] - cx, b[2] - cz
					t = max(0.0, min(1.0, -(ax * (bx - ax) + az * (bz - az)) / max((bx - ax) ** 2 + (bz - az) ** 2, 1e-12)))
					distance = math.hypot(ax + (bx - ax) * t, az + (bz - az) * t)
					y = a[1] + (b[1] - a[1]) * t
					for level in np.linspace(min(y, y + rise), max(y, y + rise), 11):
						if heights[0] <= level <= heights[-1]:
							into = np.interp(level, heights, radii) + 0.025 - distance
							if into > worst:
								worst, where = into, f" ({name} into {dome['name']})"
		yield result("shape.railings", f"the island's railings reaching into a radome{where}", 0, worst, 0.0)
	yield from guard("shape.railings", "the island's railings", railings)

	# what is behind shows through such an edge as a row of dark points. Let through: sides with the
	# corner within 0.3 mm of them, four at the bow's rolled corner, four along the starboard side's plating (x -54 to -70), two on a rail, three elsewhere
	left = sew.opened(Path(ship.path).read_bytes(), ship.ship["joints"])
	yield result("shape.seams", "plates' edges left open by another's corner", 0, len(left), 13, "")
	# a needle tens of metres long lets hairs of sky through beside its neighbours where the camera stands close
	yield result("shape.seams", "how far a triangle reaches past the length plates are cut to", 0, max(0.0, sew.longest(Path(ship.path).read_bytes()) - sew.LENGTH), 2 * sew.BESIDE)

	def foot(p):
		# where a railing starts, or a circle's middle
		return p["path"][0] if p["kind"] == "railing" else p["centre"] if p["kind"] == "ring" else None

	def sponsons():
		# every railing and deck circle (a ring facing up) standing on a
		# sponson, the transom's and the sponson's own (its details), keeps to
		# its top: the railing's line, and the circle's
		# underside all round, within 0.02 m of the top's plane (a flat circle
		# on a sloping top sinks into it on one side) and inside its edges
		# (one past them hangs in the air). A railing standing on another
		# deck's top over a sponson (the recess's raised deck runs out over
		# the fantail) is that deck's. A sponson of several levels has its
		# decks as flat prisms among its details, each held to what stands at
		# its own height, and a railing may run on over one level with where it
		# stands. A railing down a sloping step (`on` its name) keeps
		# each end within 0.1 m of one of the step's corners.
		details = ship.layout["transom"]["details"]
		flat = lambda parts: [d for d in parts if d["kind"] == "prism" and "outline" in d and not isinstance(d["top"], list)]
		on = lambda e, q: abs(q[1] - e["top"]) < 0.02 and inside(e["outline"], q[0], q[2])
		surfaces = []
		for s in ship.layout["sponsons"]:
			own = s.get("details", [])
			levels = [d for d in flat(own) if any(on(d, foot(p)) for p in own if foot(p))]
			surfaces.append((s, details + own, flat(details) + flat(own)))
			surfaces += [(d, own, [e for e in flat(own) if e is not d]) for d in levels]
		worst, where = 0.0, ""
		for s, standing, others in surfaces:
			elsewhere = lambda q: any(on(e, q) for e in others)
			outline = s["outline"]
			tops = s["top"] if isinstance(s["top"], list) else [s["top"]] * len(outline)
			plane, *_ = np.linalg.lstsq(np.c_[np.array(outline), np.ones(len(outline))], np.array(tops), rcond=None)
			top = lambda x, z: plane[0] * x + plane[1] * z + plane[2]

			def outside(x, z):
				# how far a plan point lies outside the outline (0 inside)
				if inside(outline, x, z):
					return 0.0
				best = math.inf
				for (ax, az), (bx, bz) in zip(outline, outline[1:] + outline[:1]):
					t = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (z - az) * (bz - az)) / max((bx - ax) ** 2 + (bz - az) ** 2, 1e-12)))
					best = min(best, math.hypot(x - ax - (bx - ax) * t, z - az - (bz - az) * t))
				return best

			points = []
			for d in standing:
				if "on" in d:
					corners = [q for step in standing if step.get("name") == d["on"] for ring in step["rings"] for q in ring]
					slip = max(min((math.dist(p, q) for q in corners), default=math.inf) for p in d["path"]) - 0.1
					if slip > worst:
						worst, where = slip, f" ({d['name']} off {d['on']})"
				elif d["kind"] == "railing" and inside(outline, d["path"][0][0], d["path"][0][2]) and not elsewhere(d["path"][0]):
					for a, b in zip(d["path"], d["path"][1:]):
						points += [(d["name"], *(np.array(a) + (np.array(b) - np.array(a)) * k / 10)) for k in range(11)]
				elif d["kind"] == "ring" and inside(outline, d["centre"][0], d["centre"][2]) and not elsewhere(d["centre"]):
					n = np.array(d["facing"], float) / np.linalg.norm(d["facing"])
					if abs(n[1]) < 0.9:
						continue
					c = np.array(d["centre"], float)
					a0, a1 = d.get("sweep", [0, 360])
					for angle in np.radians(np.linspace(a0, a1, 181)):
						u = np.array([math.cos(angle), 0.0, math.sin(angle)])
						u = (u - n * (u @ n)) / np.linalg.norm(u - n * (u @ n))
						points += [(d["name"], *(c + u * radius)) for radius in (d["inner"], d["outer"])]
			for name, x, y, z in points:
				if elsewhere([x, y, z]):
					continue   # it has run on over a deck level with this one
				miss = max(abs(y - top(x, z)) - 0.02, outside(x, z), 0.0)
				if miss > worst:
					worst, where = miss, f" ({name} on {s['name']})"
		yield result("shape.sponsons", f"the sponsons' railings and deck circles off their tops{where}", 0, worst, 0.0)
	yield from guard("shape.sponsons", "the sponsons' railings and deck circles", sponsons)


def main():
	ship = Ship(sys.argv[1], sys.argv[2])
	results = list(checks(ship))
	covered = {r["fact"] for r in results}
	unaccounted = [e for e in entries(FACTS) if e not in covered and e not in EXEMPT]
	stale = [e for e in EXEMPT if e not in entries(FACTS)]
	failures = [r for r in results if "missing" in r or abs(r["measured"] - r["expected"]) > r["tolerance"]]
	if "--json" in sys.argv:
		print(json.dumps({"results": results, "unaccounted": unaccounted, "stale": stale, "exempt": EXEMPT}, indent="\t"))
	else:
		for r in results:
			if "missing" in r:
				print(f"MISSING  {r['fact']:24s} {r['what']}: {r['missing']}")
				continue
			miss = r["measured"] - r["expected"]
			flag = "FAIL" if abs(miss) > r["tolerance"] else "ok"
			print(f"{flag:8s} {r['fact']:24s} {r['what']:58s} {r['expected']:10.2f} {r['measured']:10.2f} {miss:+8.2f} (±{r['tolerance']}) {r['unit']}")
		for e in unaccounted:
			print(f"UNCHECKED {e}: facts.json entry with no check and no exemption")
		for e in stale:
			print(f"STALE    {e}: exempted but no longer in facts.json")
		print(f"{len(results)} measurements, {len(failures)} outside tolerance; {len(EXEMPT)} entries exempt; {len(unaccounted)} unaccounted")
	sys.exit(1 if failures or unaccounted or stale else 0)


if __name__ == "__main__":
	main()
