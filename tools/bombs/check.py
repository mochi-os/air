# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built bomb back against its facts (facts.json): the case's
# diameter, the lugs' spacing and size, the centre of gravity and the
# charging receptacle between them, the proximity sensor's collar, skirt and
# tip, the fin's span, and where its points file puts the nose, the tail, the
# mount and the lugs. Every
# cited size of the bomb is measured or listed in EXEMPT with the reason, so a
# new fact cannot go unchecked. Exits non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py BOMB MODEL.glb POINTS.json
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "verify"))
import model as verify  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
INCH = 0.0254
# Where every source and photo has been tried and none shows a value, it is
# guessed (user, 2026-12-07): every facts.json text saying so (verify's GUESS
# words: "guessed", "by eye", "not measured", "unseen" and the like) is listed
# here with how many guesses it holds, what was guessed and why no source
# served, or test_check fails; a text that gains a guess fails again until its
# entry says what the new one is
GUESSES = {
	"layout.blu111.lugsink.where": (1, "how far the lugs' legs run under the case's top line: hidden inside the case, so no photo can show it"),
	"layout.blu111.sensor.tabs.where": (1, "the tabs' width round the skirt: the one side-on view sees their length and height, the close-up their width only at an angle"),
	"layout.blu111.sensor.lobes.where": (1, "the depth of the step in the collar's rim: about a tenth of an inch, seen only at an angle in the maker's close-up"),
	"layout.blu111.sensor.bosses.where": (1, "the screw bosses' and their pockets' sizes: no view square to one; read against the tab beside them in the maker's close-up"),
	"layout.blu111.sensor.ribs.where": (1, "the ribs' width, depth and taper: a few hundredths of an inch, under what the side-on picture resolves"),
	"layout.blu111.sensor.disc.where": (1, "the tip disc's and its button's radii: seen only in quarter views, none square to the tip"),
	"layout.blu111.sensor.well.where": (1, "the nose face's inner edge: covered by the sensor's collar in every view"),
	"layout.blu111.fin.blades.thickness.where": (2, "the blades' 0.09 in sheet, no photo seeing an edge sharp enough: the tail-on and edge-on views found (dvids392451, 2900903) are too soft or too far to read a sheet under a tenth of an inch"),
	"layout.blu111.hung.where": (1, "the arming wire's, coaxial cable's and lanyard's paths while carried: no photo found sees a hung round's top between the lugs close enough; the routes follow navedtra14313 ch1 fig 1-10 and ch13 p13-6/7"),
	"layout.blu111.stencils.where": (1, "line 3's drawing number: '...3-9?2AS331' read as 'DWG 923AS331', the only legible copy (dvids1474626) worn and half hidden"),
	"layout.blu111.bumps.where": (1, "the bumps' depth, fitted to the photo's stipple under a light 45 deg off the normal: a height can't be read off one photo's shading without knowing its light"),
	"layout.blu111.wear.where": (1, "the coating's mottle and grain and the stencils' fading, as the missiles' paint: the photos' light varies more across one round than the mottle does"),
	"layout.blu110.profile.where": (1, "the nose face's rim, under the DSU-33's collar in every fitted round, and the one level photo's face behind the loader's fingers: the photo's line run on over its last 2 in"),
	"layout.blu110.lugsink.where": (1, "how far the lugs' legs run under the case's top line: hidden inside the case, so no photo can show it"),
	"layout.blu110.sensor.tabs.where": (1, "the DSU-33's, as the BLU-111's: the tabs' width round the skirt, seen only at an angle"),
	"layout.blu110.sensor.lobes.where": (1, "the DSU-33's, as the BLU-111's: the depth of the step in the collar's rim, seen only at an angle"),
	"layout.blu110.sensor.bosses.where": (1, "the DSU-33's, as the BLU-111's: the screw bosses' and pockets' sizes, no view square to one"),
	"layout.blu110.sensor.ribs.where": (1, "the DSU-33's, as the BLU-111's: the ribs' width, depth and taper, under what the side-on picture resolves"),
	"layout.blu110.sensor.disc.where": (1, "the DSU-33's, as the BLU-111's: the tip disc's and button's radii, seen only in quarter views"),
	"layout.blu110.sensor.well.where": (1, "the nose face's inner edge: covered by the sensor's collar in every view"),
	"layout.blu110.fin.cone.where": (1, "the cone's run from the blades' roots down to the aft tube: the blades hide it in the drawing, and the one photo of the current fin sees it obliquely"),
	"layout.blu110.fin.blades.thickness.where": (2, "the blades' sheet, no photo of a 1,000 lb fin seeing a blade edge-on: a little over the BSU-33's 0.09 in"),
	"layout.blu110.hung.where": (1, "the arming wire's, coaxial cable's and lanyard's paths while carried: no photo found sees a hung 1,000 lb round's top, the BLU-111's routes carried over"),
	"layout.blu110.bumps.where": (1, "the bumps' depth, as the BLU-111's: a height can't be read off one photo's shading without knowing its light"),
	"layout.blu110.wear.where": (1, "the coating's mottle and grain and the stencils' fading, as the BLU-111's"),
	"layout.blu117.profile.where": (1, "the nose face's rim, under the DSU-33's collar in every fitted round: the drawing's last inch run on to it"),
	"layout.blu117.lugsink.where": (1, "how far the lugs' legs run under the case's top line: hidden inside the case, so no photo can show it"),
	"layout.blu117.sensor.tabs.where": (1, "the DSU-33's, as the BLU-111's: the tabs' width round the skirt, seen only at an angle"),
	"layout.blu117.sensor.lobes.where": (1, "the DSU-33's, as the BLU-111's: the depth of the step in the collar's rim, seen only at an angle"),
	"layout.blu117.sensor.bosses.where": (1, "the DSU-33's, as the BLU-111's: the screw bosses' and pockets' sizes, no view square to one"),
	"layout.blu117.sensor.ribs.where": (1, "the DSU-33's, as the BLU-111's: the ribs' width, depth and taper, under what the side-on picture resolves"),
	"layout.blu117.sensor.disc.where": (1, "the DSU-33's, as the BLU-111's: the tip disc's and button's radii, seen only in quarter views"),
	"layout.blu117.sensor.well.where": (1, "the nose face's inner edge: covered by the sensor's collar in every view"),
	"layout.blu117.fin.cone.where": (1, "the open tube's radius and end: between the drawing's tube, which held a 1960 tail fuze, and the one rear-quarter photo of the current fin"),
	"layout.blu117.fin.bore.where": (1, "the open tube's wall and depth: no view square into it"),
	"layout.blu117.fin.blades.thickness.where": (2, "the blades' sheet, no photo of a 2,000 lb fin seeing a blade edge-on: a little over the Mk 83 fin's 0.1 in"),
	"layout.blu117.hung.where": (1, "the arming wire's, coaxial cable's and lanyard's paths while carried: no photo found sees a hung 2,000 lb round's top, the BLU-111's routes carried over"),
	"layout.blu117.bands.where": (1, "the bands' width: no photo of a 2,000 lb round square enough to read them, so the family's width grown with the case"),
	"layout.blu117.stencils.where": (1, "the nomenclature's words and place: no BLU-117's stencil legible in any photo found, so the BLU-110's form with this bomb's name and cited charge"),
	"layout.blu117.bumps.where": (1, "the bumps' depth, as the BLU-111's: a height can't be read off one photo's shading without knowing its light"),
	"layout.blu117.wear.where": (1, "the coating's mottle and grain and the stencils' fading, as the BLU-111's"),
	"layout.bsu86.fin.where": (2, "the struts' length and their point on the blade, no photo found seeing a BSU-86's struts square on: sized to lie inside the channel shut and to bring the collar against the absorber open; and the walls' run down to the band over their first 3.4 in, every view of the band's end seeing it at an angle"),
	"layout.bsu86.hung.where": (1, "the fin release wire's route from the rack's tail arming solenoid to the band's latch: no photo found sees a hung BSU-86's wire"),
	"layout.gbu38.fin.where": (3, "the cone's run under the fins from the joint to the tube, which the fins hide in every side view, as a straight line; the fins' 0.3 in thickness and bevels, the tail-on views too far to read an edge; the plate's block under it and its width, which no view sees square"),
	"layout.gbu38.strakes.where": (2, "the strakes' 1 in height, no view square across one; the windows' sizes and corners, read against the straps and the saddles' length in photos at an angle"),
	"layout.gbu38.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths, the BLU-111's carried over; the umbilical cable's route from the connector to the rack: no photo found sees it on a hung round"),
	"layout.gbu32.fin.where": (3, "the kit's proportions, the GBU-38's carried over with no square side view of a GBU-32's kit found; the fins' thickness, bevels and clamp plates scaled from the GBU-38's; the connector plate's and holder's places"),
	"layout.gbu32.strakes.where": (1, "the strakes' 1.2 in height, no view square across one"),
	"layout.gbu32.finishes.where": (1, "the tail cap's dark bronze, as the GBU-38's"),
	"layout.gbu32.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths, the BLU-110's carried over; the umbilical cable's route from the connector to the rack, as the GBU-38's"),
	"layout.gbu31.fin.where": (2, "the fins' thickness, bevels and clamp plates scaled from the GBU-38's; the cone under the fins, hidden in every side view, as a straight line"),
	"layout.gbu31.strakes.where": (1, "the strakes' 1.4 in height, against a plan view's width, no view square across one"),
	"layout.gbu31.finishes.where": (1, "the tail cap's dark bronze, as the GBU-38's"),
	"layout.gbu31.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths, the BLU-117's carried over; the umbilical cable's route from the connector to the rack, as the GBU-38's"),
	"layout.gbu38.finishes.where": (1, "the tail cap's dark bronze, read by eye against the kit's grey beside it: the photos that show it are lit by a sky the kit's other faces don't share"),
	"layout.gbu12.seeker.where": (1, "the seeker's dome's and housing's shapes between the display round's measures, the ring's struts' size, the grooves at the guidance group's joints, and the red decal on the three canards no photo shows: no square close-up of an uncovered head or of a joint was found, and the one live round side on shows one canard's face"),
	"layout.gbu12.fin.where": (1, "the wing group's tube taper between its collar and its aft section, the slot's depth and width, the wings' pivot radius and their tip corner: the arms hide the tube in every side view, and no photo looks into an empty slot or at a pivot square on"),
	"layout.gbu12.finishes.where": (2, "the kit's grey as FED-STD-595 36375, the jets' own, where the catalogue says only gray and the photos' light fails the yellow-band control; the dome's amber read by eye off sunlit photos of its gold-tinted glass"),
	"layout.gbu12.hung.where": (1, "the arming wire's path round the case's left side to the pop-out pin, which no photo of a hung round follows"),
	"layout.gbu16.seeker.where": (1, "the canards' decals' place and size, as the GBU-12's: the GBU-16's photos show them only at an angle"),
	"layout.gbu16.fin.where": (2, "the MXU-667 at the MXU-650's measured proportions scaled by the folded spans' ratio, the one astern photo agreeing within 0.01; and the wings' overhang and the arms' thickness: no photo sees either square"),
	"layout.gbu16.hung.where": (1, "the arming wire's path round the case's left side to the pop-out pin, as the GBU-12's"),
	"layout.gbu54.laser.where": (1, "the dome's half axis between its measured tip and radius, the depth of the pockets in the seeker's sides and the length and the screws' places of the cable cover's foot on the tail kit: no bare seeker square side on, and no close view of the foot, was found"),
	"layout.gbu54.finishes.where": (1, "the seeker's black, its window's dark glass and its ring's heat-tinted brown, read by eye: no photo shows them beside a known paint in one light"),
	"layout.gbu54.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths and the umbilical cable's route, all as the GBU-38's"),
	"gbu16.gravity.where": (1, "the centre of gravity, the BLU-110's midway less the 1.7 in forward the GBU-12's and GBU-10's kits put theirs: no source found gives the GBU-16's"),
	"layout.gbu10.seeker.where": (2, "the canards' size, within their cited shipping box, and their decals, as the GBU-16's: no photo of a GBU-10's canard square on was found"),
	"layout.gbu10.fin.where": (2, "the MXU-651 at the MXU-650's measured proportions scaled by the folded spans' ratio; and the wings' overhang and the arms' thickness: no photo sees either square"),
	"layout.gbu10.hung.where": (1, "the arming wire's path round the case's left side to the pop-out pin, as the GBU-12's"),
}

EXEMPT = {
	"case": "the case's cited length to its aft end lies under the fin's skirt; the skirt's edge is measured instead (layout.joint)",
	"weight": "a kit's or a tail's weight, not a shape: the jet's store catalogue takes it into the round's mass (world aircraft/fa18c)",
	"wire": "the arming wire's diameter: a tube on the hung node, shown only while carried",
}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def kind(table, name):
	# A kind's entry: its own keys over its base's, each replacing the base's
	# whole (a store built on another's case: the BLU-111 on its retarding tail)
	entry = table[name]
	if "base" not in entry:
		return entry
	return {k: v for k, v in {**kind(table, entry["base"]), **entry}.items() if k != "base" and v is not None}


def measure(bomb, glb, points):
	facts = kind(FACTS, bomb)
	gravity = kind(FACTS["layout"], bomb)["lug"]["value"] + value(facts["gravity"])
	point_at = lambda station: (gravity - station) * INCH   # a station's place on the model's axis (its origin the centre of gravity)
	model = verify.Model(glb)
	document = json.loads(Path(points).read_text())
	posed = verify.pose(document["joints"], {})
	parts = model.parts(posed)
	materials = lambda names: model.parts(posed, set(names))
	radial = lambda p: np.hypot(p[:, 1], p[:, 2])
	skin = materials(["paint"]).get("body", np.zeros((0, 3, 3)))
	case = skin.reshape(-1, 3)
	out = []

	def result(name, what, expected, measured, tolerance, unit="in"):
		out.append({"fact": name, "what": what, "expected": round(float(expected), 3), "measured": round(float(measured), 3), "tolerance": tolerance, "unit": unit})

	# the coated case's widest: the cited diameter is the bare steel's, the
	# coating adds a little, inside the agreed quarter inch
	result("diameter", "the case's widest, coating and all", value(facts["diameter"]), 2 * radial(case).max() / INCH if len(case) else math.nan, 0.25)
	# the lugs: the metal standing clear of the case's top, in two clusters
	metal = materials(["metal"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
	top = radial(case).max() if len(case) else math.inf
	standing = metal[metal[:, 1] > top + 0.8 * INCH] if len(metal) else metal
	lugs = []
	if len(standing):
		order = np.sort(standing[:, 0])
		gap = np.argmax(np.diff(order)) if len(order) > 1 else 0
		split = (order[gap] + order[gap + 1]) / 2 if len(order) > 1 else order[0]
		lugs = [standing[standing[:, 0] > split], standing[standing[:, 0] <= split]]   # forward first
	centres = [(l[:, 0].min() + l[:, 0].max()) / 2 for l in lugs if len(l)]
	spacing = (centres[0] - centres[1]) / INCH if len(centres) == 2 else math.nan
	result("lugs", "the lugs' centres apart", value(facts["lugs"]["spacing"]), spacing, 0.05)
	forward = centres[0] if len(centres) == 2 else math.nan
	result("gravity", "the origin aft of the forward lug", value(facts["gravity"]), forward / INCH, 0.05)
	p = document["points"]
	result("gravity", "the points file's gravity on the origin", 0.0, np.linalg.norm(p["gravity"]) / INCH, 0.01)
	# the lug's size: its head across and its top over the case's top line,
	# read on sections 2 in either side of it (the skin under its foot is
	# cut away), MS3314 fig 1
	if len(centres) == 2:
		lug = lugs[0]
		tops = [verify.cut(skin, (forward + side * 2 * INCH, 0, 0), (1, 0, 0)) for side in (-1, 1)]
		line = float(np.mean([s[..., 1].max() for s in tops])) if all(len(s) for s in tops) else math.nan
		result("lug", "the forward lug's top over the case beside it", value(facts["lug"]["height"]), (lug[:, 1].max() - line) / INCH, 0.06)
		result("lug", "the forward lug's head across", value(facts["lug"]["width"]), np.ptp(lug[:, 2]) / INCH, 0.03)
	else:
		result("lug", "the forward lug's top over the case beside it", value(facts["lug"]["height"]), math.nan, 0.06)
	# the charging receptacle: the switch's centre (its brass and the well's red ring)
	switch = np.concatenate([t.reshape(-1, 3) for n, t in materials(["brass", "red"]).items() if n == "body"] or [np.zeros((0, 3))])   # the body's: a tail's pins are brass too
	at = (switch[:, 0].min() + switch[:, 0].max()) / 2 if len(switch) else math.nan
	result("charging", "the switch's centre aft of the forward lug", value(facts["charging"]), (forward - at) / INCH, 0.05)
	# the proximity sensor: its collar the cited diameter across its lobes; its
	# radome's skirt, cut between the bosses' fronts and the ribs' rear ends,
	# where but for the four tabs the section is the skirt's own, so its
	# points' median distance off the axis is the skirt's (its facets sag
	# half a hundredth of an inch); and its tip over the case's nose
	# face (the case's foremost) where the layout puts it. Its cited length
	# ends in the nose well, where a shipped build keeps no face:
	# test_build.py probes its body's end on a whole build
	if "sensor" in facts:
		layout = kind(FACTS["layout"], bomb)["sensor"]
		collar = materials(["collar"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		result("sensor", "the sensor's collar across", value(facts["sensor"]["diameter"]), 2 * radial(collar).max() / INCH if len(collar) else math.nan, 0.03)
		radome = materials(["sensor"]).get("body", np.zeros((0, 3, 3)))
		face = case[:, 0].max() if len(case) else math.nan
		ahead = (value(layout["collar"]) + value(layout["bosses"])["length"] + value(layout["ribs"])["span"][0]) / 2
		section = verify.cut(radome, (face + ahead * INCH, 0, 0), (1, 0, 0)).reshape(-1, 3) if len(radome) and math.isfinite(face) else np.zeros((0, 3))
		result("sensor", "the radome's skirt across", 2 * value(layout["skirt"]), 2 * float(np.median(radial(section))) / INCH if len(section) else math.nan, 0.03)
		fitted = np.concatenate([radome.reshape(-1, 3), collar])
		result("sensor", "the sensor's tip ahead of the case's nose face", value(layout["dome"])[1], (fitted[:, 0].max() - face) / INCH if len(fitted) else math.nan, 0.05)
	if "guidance" in facts:
		# a laser kit's guidance group: its body across, cut midway along its
		# computer section, and its length from the dome's tip (the points
		# file's nose) to its aft end, the last of the shallow grooves round
		# its body at its sections' joints, their floors 0.04 in under its
		# radius; the fairing after it is the same grey
		guidance = facts["guidance"]
		wide = value(guidance["diameter"]) / 2
		body = materials(["kit"]).get("body", np.zeros((0, 3, 3)))
		seams = kind(FACTS["layout"], bomb)["seeker"]["value"]["seams"]
		section = verify.cut(body, (point_at(sum(seams) / 2), 0, 0), (1, 0, 0)).reshape(-1, 3) if len(body) else np.zeros((0, 3))
		result("guidance", "the guidance group's body across", value(guidance["diameter"]), 2 * float(np.median(radial(section))) / INCH if len(section) else math.nan, 0.03)
		points = body.reshape(-1, 3)
		dips = points[np.abs(radial(points) - (wide - 0.04) * INCH) < 0.005 * INCH] if len(points) else points
		aft = dips[:, 0].min() if len(dips) else math.nan
		result("guidance", "the dome's tip to the guidance group's aft end", value(guidance["length"]), (document["points"]["nose"][0] - aft) / INCH, 0.05)
	guided = kind(FACTS["layout"], bomb).get("laser")
	if guided:
		# a laser JDAM's guidance set: the seeker's dome and body across, each
		# cut where nothing else crosses it; its tip ahead of the case's nose
		# face; the straps' centres from the forward lug, each the steel at the
		# bomb's left side, where no latch stands; and the cable cover under
		# the bomb, opposite the lugs, from the seeker to the tail kit
		spec = value(guided)
		seeker = materials(["seeker"]).get("body", np.zeros((0, 3, 3)))
		for what, station, wide in (("the seeker's dome across", spec["dome"]["centre"] + 0.3, spec["dome"]["radius"]), ("the seeker's body across", (spec["body"]["front"] + spec["body"]["back"]) / 2, spec["body"]["radius"])):
			section = verify.cut(seeker, (point_at(station), 0, 0), (1, 0, 0)).reshape(-1, 3) if len(seeker) else np.zeros((0, 3))
			result("laser", what, 2 * wide, 2 * radial(section).max() / INCH if len(section) else math.nan, 0.03)
		result("laser", "the seeker's tip ahead of the case's nose face", -spec["tip"], (document["points"]["nose"][0] - case[:, 0].max()) / INCH if len(case) else math.nan, 0.05)
		steel = materials(["strap"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		side = steel[np.abs(steel[:, 1]) < 1.0 * INCH] if len(steel) else steel
		for i, s in enumerate(spec["straps"]["stations"]):
			ring = side[np.abs(side[:, 0] - point_at(s)) < 2.0 * INCH] if len(side) else side
			centre = (ring[:, 0].min() + ring[:, 0].max()) / 2 if len(ring) else math.nan
			result("laser", f"the {('forward', 'middle', 'aft')[i]} body strap aft of the forward lug", s - (point_at(0.0) - forward) / INCH, (forward - centre) / INCH, 0.05)
		sheet = materials(["fin"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		under = sheet[(sheet[:, 1] < 0) & (np.abs(sheet[:, 2]) < 0.2 * INCH)] if len(sheet) else sheet
		for what, station, place in (("the cable cover's front under the seeker", spec["cover"]["width"][0][0], max), ("the cable cover's foot on the tail kit", spec["cover"]["width"][-1][0], min)):
			result("laser", what, station, (point_at(0.0) - place(under[:, 0])) / INCH if len(under) else math.nan, 0.1)
		# each strap, the strake kit's too, runs over the cover: a cut through
		# its middle, its steel's lowest under the cover's by its own thickness
		clear = []
		kit = kind(FACTS["layout"], bomb)["strakes"]["value"]["straps"]
		for s in kit["stations"] + spec["straps"]["stations"]:
			low = []
			for name in ("fin", "strap"):
				section = verify.cut(materials([name]).get("body", np.zeros((0, 3, 3))), (point_at(s), 0, 0), (1, 0, 0)).reshape(-1, 3)
				section = section[(section[:, 1] < 0) & (np.abs(section[:, 2]) < 0.8 * INCH)] if len(section) else section
				low.append(section[:, 1].min() if len(section) else math.nan)
			clear.append((low[0] - low[1]) / INCH)
		result("laser", "the straps under the cable cover, the least of the five", spec["straps"]["thickness"], min(clear) if all(map(math.isfinite, clear)) else math.nan, 0.03)
	# the blades' tips tip to tip, over every node the fin's paint is on (a
	# retarding tail's blades are their own nodes), shut
	fins = [t.reshape(-1, 3) for t in materials(["fin"]).values()]
	fin = np.concatenate(fins) if fins else np.zeros((0, 3))
	result("span", "the blades' tips, tip to tip", value(facts["span"]), 2 * radial(fin).max() / INCH if len(fin) else math.nan, 0.1)
	if "open" in facts:
		# a retarding tail: its length from the band's front edge to the hub's
		# aft end, and how far each blade turns open, read off the model posed
		# open as the angle its forward end swings through about its pin
		layout = kind(FACTS["layout"], bomb)["fin"]
		band = value(layout)["ring"]["front"]
		tail = document["points"]["tail"][0]
		result("length", "the fin's band to its hub's aft end", value(facts["length"]), (point_at(band) - tail) / INCH, 0.1)
		shut = model.parts(verify.pose(document["joints"], {}))
		wide = model.parts(verify.pose(document["joints"], {"open": 1.0}))
		pin = value(layout)["pin"]
		turns = []
		for name in sorted(n for n in shut if n.startswith("blade_")):
			a, b = shut[name].reshape(-1, 3), wide[name].reshape(-1, 3)
			front = int(np.argmax(a[:, 0]))   # its forward-most point
			# its hinge on its radial, which its shut points' mean sets, and
			# its turn about the joint's axis
			outward = a[:, 1:].mean(0)
			outward = outward / np.linalg.norm(outward)
			hinge = np.array([point_at(pin["station"]), *(outward * pin["radius"] * INCH)])
			axis = np.array(document["joints"][name]["axis"], float)
			u, v = a[front] - hinge, b[front] - hinge
			u, v = u - axis * u.dot(axis), v - axis * v.dot(axis)
			turns.append(math.degrees(math.atan2(axis.dot(np.cross(u, v)), u.dot(v))))
		result("open", "the blades' turn open, the least of the four", value(facts["open"]), min(turns) if turns else math.nan, 0.5, "deg")
		result("open", "the blades' turn open, the most of the four", value(facts["open"]), max(turns) if turns else math.nan, 0.5, "deg")
	if "connector" in facts:
		# a guided kit: its length from the nose's tip to the cap's end, and
		# its umbilical connector's centre (the brass on the kit's top, the
		# taller of its two posts) aft of the aft lug
		result("length", "the nose's tip to the kit's tail", value(facts["length"]), (document["points"]["nose"][0] - document["points"]["tail"][0]) / INCH, 0.5)
		brass = materials(["brass"]).get("fin", np.zeros((0, 3, 3))).reshape(-1, 3)
		tallest = brass[brass[:, 1] > brass[:, 1].max() - 0.02 * INCH] if len(brass) else brass
		posts = brass[np.abs(brass[:, 0] - tallest[:, 0].mean()) < 1.0 * INCH] if len(tallest) else brass
		centre = (posts[:, 0].min() + posts[:, 0].max()) / 2 if len(posts) else math.nan
		aft = centres[1] if len(centres) == 2 else math.nan
		result("connector", "the connector's centre aft of the aft lug", value(facts["connector"]), (aft - centre) / INCH, 0.25)
	if "unfolded" in facts:
		# a wing group: its wings' tips tip to tip turned open, and its length
		# from its arms' foremost (the fin node's) to the folded wings' tips
		# (the points file's tail)
		wide = model.parts(verify.pose(document["joints"], {"open": 1.0}))
		tips = [radial(wide[n].reshape(-1, 3)).max() for n in wide if n.startswith("wing_")]
		result("unfolded", "the wings' tips tip to tip, open", value(facts["unfolded"]), 2 * max(tips) / INCH if tips else math.nan, 0.1)
		group = parts.get("fin", np.zeros((0, 3, 3))).reshape(-1, 3)
		result("wings", "the wing group's foremost to its folded wings' tips", value(facts["wings"]), (group[:, 0].max() - document["points"]["tail"][0]) / INCH if len(group) else math.nan, 0.25)
		result("length", "the nose's tip to the folded wings' tips", value(facts["length"]), (document["points"]["nose"][0] - document["points"]["tail"][0]) / INCH, 0.5)
	if "kit" in facts:
		# the tail kit's cited length, from its shroud's forward edge (where the
		# layout ends the coated case) to its cap's end
		edge = kind(FACTS["layout"], bomb)["end"]["value"]
		result("kit", "the tail kit's forward edge to its end", value(facts["kit"]), (point_at(edge) - document["points"]["tail"][0]) / INCH, 0.1)
	# an open aft end (the fin's bore): a cut half its depth inside the end
	# meets the bore's wall, the ring of its points nearest the axis (a
	# closed end leaves only the tube's outer wall there)
	bore = value(kind(FACTS["layout"], bomb)["fin"].get("bore"))
	if bore:
		tube = materials(["fin"]).get("fin", np.zeros((0, 3, 3)))
		end = p["tail"][0]
		section = verify.cut(tube, (end + bore["depth"] / 2 * INCH, 0, 0), (1, 0, 0)).reshape(-1, 3) if len(tube) else np.zeros((0, 3))
		reach = radial(section) if len(section) else np.zeros(0)
		inside = reach[reach < reach.min() + 0.05 * INCH] if len(reach) else reach
		result("bore", "the fin's open end, its wall off the axis", bore["radius"], float(np.median(inside)) / INCH if len(inside) else math.nan, 0.05)
	whole = np.concatenate([t.reshape(-1, 3) for t in parts.values()])
	result("nose", "the points file's nose on the sensor's tip", whole[:, 0].max() / INCH, p["nose"][0] / INCH, 0.05)
	result("tail", "the points file's tail on the fin's end", whole[:, 0].min() / INCH, p["tail"][0] / INCH, 0.05)
	# the mount on the case's top midway between the lugs, read on a cut there:
	# the case is widest elsewhere on a body whose profile peaks ahead of them
	middle = verify.cut(skin, ((centres[0] + centres[1]) / 2, 0, 0), (1, 0, 0)) if len(centres) == 2 else np.zeros((0, 3))
	result("mount", "the mount on the case's top between the lugs", middle[..., 1].max() / INCH if len(middle) else math.nan, p["mount"][1] / INCH, 0.05)
	for i, c in enumerate(centres):
		result("lugs", f"the points file's {('forward', 'aft')[i]} lug over its lug", c / INCH, p["lugs"][i][0] / INCH, 0.05)
	return out


def failed(r):
	# past its tolerance, or nothing measured (NaN compares false against any tolerance, and would pass)
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def unaccounted(bomb, results):
	measured = {r["fact"] for r in results}
	return [k for k in kind(FACTS, bomb) if k not in measured and k not in EXEMPT]


def main():
	bomb, glb, points = sys.argv[1:4]
	results = measure(bomb, glb, points)
	failures = [r for r in results if failed(r)]
	for r in results:
		state = "FAIL" if r in failures else "ok"
		miss = r["measured"] - r["expected"]
		if r["unit"] == "in":
			print(f"{state:5s} {bomb}.{r['fact']:9s} {r['what']:48s} {r['expected']:9.3f} {r['measured']:9.3f} in, off {miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})")
		else:
			print(f"{state:5s} {bomb}.{r['fact']:9s} {r['what']:48s} {r['expected']:9.3f} {r['measured']:9.3f} {r['unit']}, off {miss:+.3f} {r['unit']} (+-{r['tolerance']})")
	missing = unaccounted(bomb, results)
	for name in missing:
		print(f"FAIL  {bomb}.{name}: neither measured nor exempt")
	print(f"{len(results)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
