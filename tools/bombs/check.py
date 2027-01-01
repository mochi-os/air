# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built bomb back against its facts (facts.json): the case's
# diameter, the lugs' spacing and size, the centre of gravity and the
# charging receptacle between them, the proximity sensor's collar, skirt and
# tip, the fin's span, and where its points file puts the nose, the tail, the
# mount and the lugs; and its paint: every finish's shade and shine in one
# map, and none of the shade in its colour as well. Every
# cited size of the bomb is measured or listed in EXEMPT with the reason, so a
# new fact cannot go unchecked. Exits non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py BOMB MODEL.glb POINTS.json [--draft]   (--draft: a build without its paint)
import io, json, math, struct, sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "verify"), str(HERE), str(HERE.parent)]
import model as verify  # noqa: E402
from layers import layers  # noqa: E402
import paint as painting  # noqa: E402
from islands import doubled  # noqa: E402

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
	"layout.blu111.hung.where": (1, "the arming wire's, coaxial cable's and lanyard's paths while carried: no photo found sees a hung round's top between the lugs close enough; the routes follow navedtra14313 ch1 fig 1-10 and ch13 p13-6/7"),
	"layout.blu111.stencils.where": (1, "line 3's drawing number: '...3-9?2AS331' read as 'DWG 923AS331', the only legible copy (dvids1474626) worn and half hidden"),
	"layout.blu111.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.blu111.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.blu110.profile.where": (1, "the nose face's rim, under the DSU-33's collar in every fitted round, and the one level photo's face behind the loader's fingers: the photo's line run on over its last 2 in"),
	"layout.blu110.lugsink.where": (1, "how far the lugs' legs run under the case's top line: hidden inside the case, so no photo can show it"),
	"layout.blu110.sensor.tabs.where": (1, "the DSU-33's, as the BLU-111's: the tabs' width round the skirt, seen only at an angle"),
	"layout.blu110.sensor.lobes.where": (1, "the DSU-33's, as the BLU-111's: the depth of the step in the collar's rim, seen only at an angle"),
	"layout.blu110.sensor.bosses.where": (1, "the DSU-33's, as the BLU-111's: the screw bosses' and pockets' sizes, no view square to one"),
	"layout.blu110.sensor.ribs.where": (1, "the DSU-33's, as the BLU-111's: the ribs' width, depth and taper, under what the side-on picture resolves"),
	"layout.blu110.sensor.disc.where": (1, "the DSU-33's, as the BLU-111's: the tip disc's and button's radii, seen only in quarter views"),
	"layout.blu110.sensor.well.where": (1, "the nose face's inner edge: covered by the sensor's collar in every view"),
	"layout.blu110.fin.blades.thickness.where": (2, "the blades' sheet, no photo of a 1,000 lb fin seeing a blade edge-on: the BSU-33's 0.12 in"),
	"layout.blu110.fin.bore.where": (1, "the open collar's wall and depth, from the BLU-117's and the BLU-111's fins: no photo looks into this one"),
	"layout.blu110.fin.clips.where": (1, "the wire clips' size and places, read by eye off the one photo that shows them, at an angle"),
	"layout.blu110.hung.where": (1, "the arming wire's, coaxial cable's and lanyard's paths while carried: no photo found sees a hung 1,000 lb round's top, the BLU-111's routes carried over"),
	"layout.blu110.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.blu110.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.blu110.tail.where": (1, "the lettering past the cone's lap, but for the fin's name: no photo of a 1,000 lb fin sees that side"),
	"layout.blu117.profile.where": (1, "the nose face's rim, under the DSU-33's collar in every fitted round: the drawing's last inch run on to it"),
	"layout.blu117.lugsink.where": (1, "how far the lugs' legs run under the case's top line: hidden inside the case, so no photo can show it"),
	"layout.blu117.sensor.tabs.where": (1, "the DSU-33's, as the BLU-111's: the tabs' width round the skirt, seen only at an angle"),
	"layout.blu117.sensor.lobes.where": (1, "the DSU-33's, as the BLU-111's: the depth of the step in the collar's rim, seen only at an angle"),
	"layout.blu117.sensor.bosses.where": (1, "the DSU-33's, as the BLU-111's: the screw bosses' and pockets' sizes, no view square to one"),
	"layout.blu117.sensor.ribs.where": (1, "the DSU-33's, as the BLU-111's: the ribs' width, depth and taper, under what the side-on picture resolves"),
	"layout.blu117.sensor.disc.where": (1, "the DSU-33's, as the BLU-111's: the tip disc's and button's radii, seen only in quarter views"),
	"layout.blu117.sensor.well.where": (1, "the nose face's inner edge: covered by the sensor's collar in every view"),
	"layout.blu117.fin.blades.thickness.where": (2, "the blades' sheet, no photo of a 2,000 lb fin seeing a blade edge-on: the BSU-33's 0.12 in"),
	"layout.blu117.fin.blades.welds.where": (1, "how far the plug welds stand out, read by eye"),
	"layout.blu117.hung.where": (1, "the arming wire's, coaxial cable's and lanyard's paths while carried: no photo found sees a hung 2,000 lb round's top, the BLU-111's routes carried over"),
	"layout.blu117.bands.where": (1, "the gaps between a BLU-117's three bands, as wide as the bands: no photo of its nose was found, the one 2,000 lb round measured wearing two"),
	"layout.blu117.stencils.where": (2, "the nomenclature's words and place, and its letters' height: no BLU-117's stencil legible in any photo found, so the BLU-110's form with this bomb's name and cited charge, its letters between the family's two sizes"),
	"layout.blu117.bumps.where": (1, "how deep the 2,000 lb case's bumps stand, no outline of one being sharp enough to read: the 500 lb cases' grown with their spacing"),
	"layout.blu117.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.blu117.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.blu117.tail.where": (1, "the words of the three dull lines near the top, which the one photo that sees them is too soft to read"),
	"layout.bsu86.fin.where": (2, "the struts' length and all the shut blades hide (the springs' curve, the support tube, the dish, the absorber's length), no photo seeing them shut; the release latch's and the clamp's plates, read by eye"),
	"layout.bsu86.hung.where": (1, "the tail's two arming wires' runs from the rack to the box and the release latch: no photo found sees a hung BSU-86's wires"),
	"layout.bsu86.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.bsu86.plates.where": (1, "the stencil on the bottom blade as well as the top one: two rounds each show it on one blade, a different one by the arming wire's box"),
	"layout.bsu86.handled.where": (1, "how strongly the fin's flat paint shows handling: one photo shows its smudges, none measures how much"),
	"layout.gbu38.fin.where": (2, "the cone's run under the fins from the joint to the tube, which the fins hide in every side view, as a straight line; the fins' 0.3 in thickness, their edges' and the depth of the cap's dish, the tail-on views too far to read them"),
	"layout.gbu38.strakes.where": (1, "the tongues' curl and the T-bolt's height and thread: no view square across either, sized against the strap in the closest photo"),
	"layout.gbu38.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths, the BLU-111's carried over; the umbilical cable's route from the connector to the rack: no photo found sees it on a hung round"),
	"layout.gbu32.fin.where": (1, "the second cover's width and the fins' thickness and bevels, scaled from the GBU-38's: the one square view sees neither"),
	"layout.gbu32.strakes.where": (2, "the belly's straps, which no photo sees, from the catches they join; the sheet's cut-out round the switch, from the switch's place"),
	"layout.gbu32.finishes.where": (1, "the tail cap's dark bronze, as the GBU-38's"),
	"layout.gbu32.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths, the BLU-110's carried over; the umbilical cable's route from the connector to the rack, as the GBU-38's"),
	"layout.gbu32.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu32.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.gbu32.tail.where": (1, "the white label's rows, the GBU-54's of 2022 with this kit's name: the photos show its lines, too small to read"),
	"layout.gbu32.stencils.where": (1, "the filler and lot number on the right side too, and the lot's last figures: the one photo sees the left side, a strap over the end of the line"),
	"layout.gbu31.fin.where": (1, "the fins' thickness and bevels, scaled from the GBU-38's"),
	"layout.gbu31.strakes.where": (1, "the belly's straps from the catches they join, the latches' strips and catches as the GBU-32's, and the depth of the sheet's cut-outs and its holes round the lugs and the switch from what they clear"),
	"layout.gbu31.finishes.where": (1, "the tail cap's dark bronze, as the GBU-38's"),
	"layout.gbu31.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths, the BLU-117's carried over; the umbilical cable's route from the connector to the rack, as the GBU-38's"),
	"layout.gbu31.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu31.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.gbu31.tail.where": (1, "its white label's rows, the GBU-54's of 2022 with this kit's name: no photo is sharp enough to read them"),
	"layout.gbu38.finishes.where": (1, "the tail cap's dark bronze, read by eye against the kit's grey beside it: the photos that show it are lit by a sky the kit's other faces don't share"),
	"layout.gbu38.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu38.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.gbu38.tail.where": (1, "the words of the right side's small label but the kit's own name: the photos show its lines, too small to read"),
	"layout.gbu12.seeker.where": (1, "the ring's and its gussets' thickness and the cover discs' height, no photo seeing one edge on"),
	"layout.gbu12.fin.where": (1, "the blend between the tube and the arms, the slot's depth and the wings' ends inside it: no photo looks into the slot"),
	"layout.gbu12.finishes.where": (3, "the kit's grey as FED-STD-595 36375, the jets' own, where the catalogue says only grey; the nose cone's bare metal, its base and its window's red, read by eye off one photo"),
	"layout.gbu12.hung.where": (2, "the arming wire's path round the case's left side to the pop-out pin, which no photo of a hung round follows; the umbilical's plug and cable from the saddle's port to the rack, as the GBU-38's"),
	"layout.gbu12.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu12.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.gbu12.groups.where": (1, "the guidance group's words past the first of each line and the small label's print: what runs over the group's top and what is too small to read"),
	"layout.gbu12.plates.where": (1, "the lettering of the GBU-16's wing assembly, which its note shares"),
	"layout.gbu12.raceway.where": (2, "the channel's and the box's height off the case and the port under its cap: no photo sees either square"),
	"layout.gbu16.seeker.where": (1, "the glass dome's length, seen only at an angle"),
	"layout.gbu16.fin.where": (2, "its arms' thickness, slot, ribs and tube, the GBU-12's scaled; the places of the arms' points, joint, covers, latch, bracket and door along the wing group, and the arms' thickness, between the MXU-650's and the MXU-651's: the photos see its tail end only"),
	"layout.gbu16.hung.where": (1, "the arming wire's path round the case's left side to the pop-out pin, as the GBU-12's"),
	"layout.gbu16.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu16.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.gbu16.groups.where": (1, "the guidance group's words past the first of each line and the small label's print: what runs over the group's top and what is too small to read; the whole block, carried over from the GBU-12's group"),
	"layout.gbu16.plates.where": (2, "the canard assembly's number, the wing assembly's serial number and dates, and all but the bomb's name on its arm"),
	"layout.gbu16.tail.where": (1, "the warranty label's place, the GBU-12's carried over: no photo sees this wing group's upper left close enough"),
	"layout.gbu16.finishes.where": (3, "the dome's amber and the brown's brightness, read by eye off one photo of 2022; the coat, at the paler quarter of 36 rounds"),
	"layout.gbu54.laser.where": (1, "the dome's half axis between its measured tip and radius and the depth of the pockets in the seeker's sides: no bare seeker square side on was found"),
	"layout.gbu54.finishes.where": (1, "the seeker's black, its window's dark glass and its ring's heat-tinted brown, read by eye: no photo shows them beside a known paint in one light"),
	"layout.gbu54.hung.where": (2, "the arming wire's, coaxial cable's and lanyard's paths and the umbilical cable's route, all as the GBU-38's"),
	"layout.gbu54.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu54.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"gbu16.gravity.where": (1, "the centre of gravity, the BLU-110's midway less the 1.7 in forward the GBU-12's and GBU-10's kits put theirs: no source found gives the GBU-16's"),
	"layout.gbu10.seeker.where": (1, "the canards' shape and size, the GBU-16's within their cited shipping box: no photo of a GBU-10's canard was found"),
	"layout.gbu10.fin.where": (2, "the slot's depth and width and the ribs' height, from the MXU-650's, and the tube between its collar and its aft end, a straight cone: neither photo sees them"),
	"layout.gbu10.hung.where": (1, "the arming wire's path round the case's left side to the pop-out pin, as the GBU-12's"),
	"layout.gbu10.wear.where": (1, "which specks, stains, rubbed patches and scrapes this round carries and where, as every round's differ: their kinds, sizes and share of the skin are measured from the photos"),
	"layout.gbu10.handled.where": (1, "how strongly the flat paint shows handling: the photos show smudges and handprints and no rust, but none measures how much"),
	"layout.gbu10.groups.where": (1, "the guidance group's words past the first of each line and the small label's print: what runs over the group's top and what is too small to read; the whole block, carried over from the GBU-12's group"),
	"layout.gbu10.plates.where": (2, "the canards' three lines, the GBU-12's with this bomb's name; the lettering of the GBU-16's wing assembly, which its note shares"),
	"layout.gbu10.tail.where": (1, "the warranty label's place, the GBU-12's carried over: no photo sees this wing group's upper left close enough"),
	"layout.gbu10.finishes.where": (1, "the coat: no photo of a live GBU-10 measures it, so between the BLU-117s' median and their paler quarter"),
	"surfaces.where": (1, "every finish's roughness and metalness: no source gives a number, and a photo shows only how sharp a highlight is"),
	"layout.mk82.surfaces.where": (1, "the olive paint's roughness: flat by the standard, its level between the fin's and the coating's"),
	"layout.mk84.surfaces.where": (1, "the olive case's and fin's roughness, the Mk 82's"),
	"layout.mk82.charging.parts.where": (1, "the closure's height over the case: seen from the side alone (dvids8210800), its foot behind the case's own top line"),
	"layout.mk82.fin.blades.thickness.where": (2, "the BSU-33's, as the BLU-111's: no photo sees a blade's edge sharp enough"),
	"layout.mk82.hung.where": (1, "the arming wire's and lanyard's paths while carried: no photo found sees a hung round's top between the lugs close enough"),
	"layout.mk82.stencils.where": (1, "the lettering's words: worn past reading in the one close view (dvids8275994), so the filling's name and the BLU-111's form"),
	"layout.mk82.wear.where": (1, "the olive's mottle and the stencils' fading: the photos' light varies more across one round than the mottle does"),
	"layout.mk84.charging.parts.where": (1, "the closure's height, the Mk 82's: no photo found sees a Mk 84's between its lugs"),
	"layout.mk84.fin.blades.thickness.where": (2, "the blades' sheet, as the BLU-117's: no photo of a 2,000 lb fin sees a blade edge-on"),
	"layout.mk84.fin.blades.welds.where": (1, "how far the plug welds stand out, the BLU-117's"),
	"layout.mk84.hung.where": (1, "the arming wire's and lanyard's paths while carried, the Mk 82's: no photo found sees a hung 2,000 lb round's top"),
	"layout.mk84.bands.where": (1, "the band's width: no live olive Mk 84 found, so the Mk 82's grown with the case"),
	"layout.mk84.stencils.where": (1, "the nomenclature's words and place: no live olive Mk 84 found, so the Mk 82's form with this bomb's name"),
	"layout.mk84.wear.where": (1, "the olive's mottle and the stencils' fading, the Mk 82's"),
	"layout.gbu12_plain.hung.where": (1, "the arming wire's and lanyard's paths while carried, the kit's and the Mk 82's: no photo found sees a hung round's top between the lugs close enough"),
	"layout.gbu38_plain.hung.where": (1, "the arming wire's and lanyard's paths while carried and the umbilical's route, the kit's and the Mk 82's: no photo found sees a hung round's top between the lugs close enough"),
	"layout.gbu54_plain.hung.where": (1, "the arming wire's and lanyard's paths while carried and the umbilical's route, the kit's and the Mk 82's: no photo found sees a hung round's top between the lugs close enough"),
	"layout.gbu10_plain.hung.where": (1, "the arming wire's and lanyard's paths while carried, the kit's and the Mk 84's: no photo found sees a hung round's top between the lugs close enough"),
	"layout.gbu31_plain.hung.where": (1, "the arming wire's and lanyard's paths while carried and the umbilical's route, the kit's and the Mk 84's: no photo found sees a hung round's top between the lugs close enough"),
	"layout.gbu12_plain.finishes.where": (1, "the seeker dome's amber, read by eye off two photos in the shade of a wing"),
	"layout.gbu10_plain.seeker.where": (1, "its guidance group's look, the GBU-12's of the 2020s: no photo of a live GBU-10 of those years was found"),
	"layout.paveway4.enhanced.where": (2, "the height of the harness's cover and of the release switch's post, bar and block off the group: no photo sees either square side on; the left side's screws, the right side's in mirror"),
	"layout.paveway4.groups.where": (1, "the words and numbers of the black labels on the guidance group: too small to read in the closest photo"),
	"layout.paveway4.yellow.where": (1, "the yellow band's shade: no photo shows it beside a known colour in one light"),
	"layout.paveway4.finishes.where": (1, "the dome's glass: a few pixels across in the one photo that looks into it by day"),
	"layout.paveway4.stencils.where": (1, "the words of the yellow blocks on the case: worn past reading in every photo"),
	"layout.paveway4.hung.where": (1, "where the switch's lanyard, the wing group's lanyard and the connector's cable leave the rack: the rack hides their upper ends"),
	"layout.bsu49.fin.drum.where": (1, "the lid's face, which neither photo of the packed tail sees, and which quarter of the drum hangs uppermost: no photo found shows a hung BSU-49/B close enough"),
	"layout.bsu49.fin.ballute.where": (1, "the scoops' mouths and how thick the cloth stands: the four open ballutes photographed are some 200 pixels across"),
	"layout.bsu49.tail.where": (2, "the figures of the stock number under rust and of the smeared lot number; the stencil on the right quarter: the photos of the packed tail show none on two of the other three"),
	"layout.bsu49.hung.where": (1, "the arming wire's and the closure's lanyard's paths while carried: no photo found sees a hung round's top close enough"),
	"layout.bsu49.finishes.where": (1, "the ballute's white, read by eye: over-exposed in one photo and warmed by the film in the other"),
	"layout.bsu49.surfaces.where": (1, "how the pad's plastic and the ballute's nylon shine: no photo close enough to measure"),
	"layout.bsu49.cloth.where": (1, "the ballute's hems' width, shade and stitching: the photos show its seams only as thin lines"),
	"layout.blu111.fin.bore.where": (1, "how deep the open tube is built: its inside is dark in both close photos"),
	"layout.blu111.tail.where": (2, "the letter after BSU-33 in the stencil's first line and three of the four setscrews, one being seen"),
	"layout.blu111.fin.blades.rivets.where": (1, "how far the rivets' heads and ends stand out: read by eye, no view along a blade's face being close enough to measure"),
}

EXEMPT = {
	"case": "the case's cited length to its aft end lies under the fin's skirt; the skirt's edge is measured instead (layout.joint)",
	"weight": "a kit's or a tail's weight, not a shape: the jet's store catalogue takes it into the round's mass (world aircraft/fa18c)",
	"wire": "the arming wire's diameter: a tube on the hung node, shown only while carried",
}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def kind(table, name, bodies=None):
	# A kind's entry: its own keys over its base's, each replacing the base's
	# whole (a store built on another's case: the BLU-111 on its retarding
	# tail), and its "body" the case it stands on in place of its base's
	entry = table[name]
	if "base" not in entry:
		return entry
	bodies = {**entry.get("body", {}), **(bodies or {})}
	under = kind(table, bodies[entry["base"]]) if entry["base"] in bodies else kind(table, entry["base"], bodies)
	return {k: v for k, v in {**under, **entry}.items() if k not in ("base", "body") and v is not None}


def monotone(knots):
	# A line through (station, value) knots on a monotone cubic
	# (Fritsch-Carlson), held level past its ends: the build's own, kept apart
	# from it so that a fault in one shows in the other
	x, y = (np.array(a, float) for a in zip(*knots))
	step = np.diff(x)
	slope = np.diff(y) / step
	lean = np.concatenate([slope[:1], np.where(slope[:-1] * slope[1:] <= 0, 0, (slope[:-1] + slope[1:]) / 2), slope[-1:]])
	for i, d in enumerate(slope):
		reach = np.hypot(lean[i], lean[i + 1])
		if d == 0:
			lean[i : i + 2] = 0
		elif reach > 3 * abs(d):
			lean[i : i + 2] *= 3 * abs(d) / reach

	def at(s):
		s = np.clip(s, x[0], x[-1])
		i = np.clip(np.searchsorted(x, s, "right") - 1, 0, len(step) - 1)
		t, h = (s - x[i]) / step[i], step[i]
		return (2 * t ** 3 - 3 * t ** 2 + 1) * y[i] + (t ** 3 - 2 * t ** 2 + t) * h * lean[i] + (3 * t ** 2 - 2 * t ** 3) * y[i + 1] + (t ** 3 - t ** 2) * h * lean[i + 1]
	return at


def shoulder(widths):
	# how high a lug's drafted bail turns out to its flare, and the flare's
	# lean, degrees from level, from its width fore and aft at four heights, two
	# on the flare and two on the bail over it: where the lines through each
	# pair meet
	(a, wide), (b, less), (c, thick), (d, thin) = widths
	flare, draft = (less - wide) / (b - a), (thin - thick) / (d - c)
	return (wide - flare * a - thick + draft * c) / (draft - flare) if abs(draft - flare) > 0.1 else math.nan, math.degrees(math.atan2(2, -flare))   # one straight side turns nowhere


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
	back = kind(FACTS["layout"], bomb).get("hardback")
	bearing = np.concatenate([skin, materials(["kit"]).get("body", np.zeros((0, 3, 3)))]) if back else skin   # what the lugs stand on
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
		tops = [verify.cut(bearing, (forward + side * 2 * INCH, 0, 0), (1, 0, 0)) for side in (-1, 1)]
		line = float(np.mean([s[..., 1].max() for s in tops])) if all(len(s) for s in tops) else math.nan
		result("lug", "the forward lug's top over the case beside it", value(facts["lug"]["height"]), (lug[:, 1].max() - line) / INCH, 0.06)
		result("lug", "the forward lug's head across", value(facts["lug"]["width"]), np.ptp(lug[:, 2]) / INCH, 0.03)
		if "shoulder" in facts["lug"]:
			steel = materials(["metal"])["body"]
			steel = steel[(np.abs(steel[..., 0] - forward) < 2 * INCH).all(1)]
			cuts = [(up, verify.cut(steel, (0, line + up * INCH, 0), (0, 1, 0)).reshape(-1, 3)) for up in (0.75, 0.95, 1.2, 1.35)]
			turn, lean = shoulder([(up, np.ptp(c[:, 0]) / INCH) for up, c in cuts]) if all(len(c) for _, c in cuts) else (math.nan, math.nan)
			result("lug", "the forward lug's shoulder under its top", value(facts["lug"]["shoulder"]), (lug[:, 1].max() - line) / INCH - turn, 0.05)
			result("lug", "the forward lug's flare from level", value(facts["lug"]["flare"]), lean, 2, "deg")
	else:
		result("lug", "the forward lug's top over the case beside it", value(facts["lug"]["height"]), math.nan, 0.06)
	# the charging receptacle, where the bomb has one: the switch's centre (its
	# brass and the well's red ring), or the closure's an Air Force bomb wears
	# there. A kit's connector is brass too, so the brass counted is what
	# stands at the ring
	well = np.concatenate([t.reshape(-1, 3) for n, t in materials(["red", "closure"]).items() if n == "body"] or [np.zeros((0, 3))])   # the body's: a tail's pins are brass too
	brass = np.concatenate([t.reshape(-1, 3) for n, t in materials(["brass"]).items() if n == "body"] or [np.zeros((0, 3))])
	switch = np.concatenate([well, brass[np.abs(brass[:, 0] - (well[:, 0].min() + well[:, 0].max()) / 2) < 3 * INCH]]) if len(well) else well
	at = (switch[:, 0].min() + switch[:, 0].max()) / 2 if len(switch) else math.nan
	if "charging" in facts:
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
	solid = kind(FACTS["layout"], bomb).get("plug")
	if solid:
		# the nose plug: its base across, its tip ahead of the forward lug
		# (its ring can cover the case's nose face, whose hidden faces are
		# then gone), and its two flats' walls apart, read midway up them, where
		# their faces look straight out from the axis
		spec = value(solid)
		cone = materials(["plug"]).get("body", np.zeros((0, 3, 3)))
		result("plug", "the nose plug's base across", 2 * spec["profile"][0][1], 2 * radial(cone.reshape(-1, 3)).max() / INCH if len(cone) else math.nan, 0.03)
		result("plug", "the nose plug's tip ahead of the forward lug", value(kind(FACTS["layout"], bomb)["lug"]) - spec["profile"][-1][0], (cone[..., 0].max() - forward) / INCH if len(cone) else math.nan, 0.05)
		middle = np.array([0.0, math.cos(math.radians(spec["flats"]["roll"])), math.sin(math.radians(spec["flats"]["roll"]))])
		faces = np.cross(cone[:, 1] - cone[:, 0], cone[:, 2] - cone[:, 0]) if len(cone) else np.zeros((0, 3))
		square = np.abs(faces @ middle) > 0.999 * np.linalg.norm(faces, axis=1) if len(faces) else np.zeros(0, bool)
		walls = cone[square].reshape(-1, 3) @ middle
		result("plug", "the nose plug's flats apart", 2 * spec["flats"]["off"], np.ptp(walls) / INCH if len(walls) else math.nan, 0.03)
	if "guidance" in facts:
		# a laser kit's guidance group: its body across, cut midway along its
		# computer section, and its length from its tip (the points file's
		# nose) to its aft end, the last of the shallow grooves round its body
		# at its sections' joints, their floors 0.04 in under its radius, or
		# the end of its coloured section where that is further aft
		guidance = facts["guidance"]
		wide = value(guidance["diameter"]) / 2
		seeker = kind(FACTS["layout"], bomb)["seeker"]["value"]
		level = monotone(seeker["profile"]) if "profile" in seeker else lambda s: np.full(np.shape(s), wide)   # its body off the axis
		aft_of = lambda p: gravity - p[:, 0] / INCH   # each point's station
		seams, fairing = seeker["seams"], seeker["fairing"]
		body = np.concatenate([materials([name]).get("body", np.zeros((0, 3, 3))) for name in sorted({seeker["group"], "kit"})])
		section = verify.cut(body, (point_at(sum(seams[:2]) / 2), 0, 0), (1, 0, 0)).reshape(-1, 3) if len(body) else np.zeros((0, 3))
		result("guidance", "the guidance group's body across", value(guidance["diameter"]), 2 * float(np.median(radial(section))) / INCH if len(section) else math.nan, 0.03)
		points = body.reshape(-1, 3)
		dips = points[np.abs(radial(points) - (level(aft_of(points)) - 0.04) * INCH) < 0.005 * INCH] if len(points) else points
		# its dark ports, where it has any: each disc's middle from its place,
		# and its width, read off the faces round there
		ports, dark = seeker.get("ports"), materials(["collar"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		for s in ports["stations"] if ports else []:
			turn = math.radians(ports["roll"])
			place = np.array([point_at(s), *(float(level(s)) * INCH * np.array([math.cos(turn), math.sin(turn)]))])
			disc = dark[np.linalg.norm(dark - place, axis=1) < 1.6 * ports["radius"] * INCH] if len(dark) else dark
			result("guidance", f"the port at {s} in off its place", 0, np.linalg.norm((disc.min(0) + disc.max(0)) / 2 - place) / INCH if len(disc) else math.nan, 0.1)
			result("guidance", f"the port at {s} in across", 2 * ports["radius"], np.ptp(disc[:, 0]) / INCH if len(disc) else math.nan, 0.03)
		band = materials(["band"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		band = band[np.abs(radial(band) - level(aft_of(band)) * INCH) < 0.005 * INCH] if len(band) else band
		aft = min((p[:, 0].min() for p in (dips, band) if len(p)), default=math.nan)
		result("guidance", "the tip to the guidance group's aft end", value(guidance["length"]), (document["points"]["nose"][0] - aft) / INCH, 0.06)
		# the ring fin round the seeker, front and back; and the adapter's aft
		# edge on top, square and standing off the case there
		hoop = body.reshape(-1, 3)[np.abs(radial(body.reshape(-1, 3)) - seeker["ring"]["outer"] * INCH) < 0.005 * INCH] if len(body) else points
		hoop = hoop[hoop[:, 0] > point_at(seeker["cone"][0][0])] if len(hoop) else hoop
		for what, station, place in (("the ring fin's front from the tip", seeker["ring"]["front"], max), ("the ring fin's back from the tip", seeker["ring"]["back"], min)):
			result("guidance", what, station - seeker["tip"], (document["points"]["nose"][0] - place(hoop[:, 0])) / INCH if len(hoop) else math.nan, 0.05)
		adapter = materials(["kit"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		rim = float(level(fairing.get("skirt", fairing["back"]))) * INCH
		out_ = adapter[:, 1] * (-1 if back else 1)   # underneath, where a cover over the top would hide it
		adapter = adapter[(np.abs(adapter[:, 2]) < 0.3 * rim) & (out_ > 0.9 * rim) & (out_ < 1.02 * rim)] if len(adapter) else adapter
		result("guidance", "the adapter's aft edge from the case's nose face", fairing.get("skirt", fairing["back"]), (point_at(0.0) - adapter[:, 0].min()) / INCH if len(adapter) else math.nan, 0.05)
	more = kind(FACTS["layout"], bomb).get("enhanced")
	if more:
		# what the Paveway IV's group carries: the two antennas' covers, each
		# cut through its lid; the access panel's four fasteners; the harness's
		# cover on the right, its front and its height off the group; and the
		# release switch's block on top
		more, kitted = value(more), materials(["kit"]).get("body", np.zeros((0, 3, 3)))
		cover = more["antennas"]
		for roll, which in zip(cover["rolls"], ("upper", "lower")):
			up = 1 if roll == 0 else -1
			lid = verify.cut(kitted, (0, up * (sum(cover["lid"]["reach"]) / 2 - 0.1) * INCH, 0), (0, 1, 0)).reshape(-1, 3)
			lid = lid[np.abs(lid[:, 0] - point_at(cover["station"])) < 2.5 * INCH] if len(lid) else lid
			result("enhanced", f"the {which} antenna cover's middle", cover["station"], gravity - (lid[:, 0].min() + lid[:, 0].max()) / 2 / INCH if len(lid) else math.nan, 0.05)
			result("enhanced", f"the {which} antenna cover across", 2 * cover["lid"]["radius"], np.ptp(lid[:, 2]) / INCH if len(lid) else math.nan, 0.03)
			near = kitted.reshape(-1, 3)
			near = near[np.hypot(near[:, 0] - point_at(cover["station"]), near[:, 2]) < 1.0 * INCH + cover["lid"]["radius"] * INCH] if len(near) else near
			result("enhanced", f"the {which} antenna cover's top off the axis", cover["lid"]["reach"][1], (up * near[:, 1]).max() / INCH if len(near) else math.nan, 0.03)
		studs = materials(["brass"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		for i, (s, roll) in enumerate(more["panel"]["fasteners"]):
			off = float(level(s)) + more["panel"]["height"]
			place = np.array([point_at(s), off * math.cos(math.radians(roll)) * INCH, off * math.sin(math.radians(roll)) * INCH])
			head = studs[np.linalg.norm(studs - place, axis=1) < 2 * more["panel"]["head"] * INCH] if len(studs) else studs
			result("enhanced", f"the panel's fastener {i + 1} off its place", 0, np.linalg.norm((head.min(0) + head.max(0)) / 2 - place) / INCH if len(head) else math.nan, 0.1)
		run = more["conduit"]
		turned = np.degrees(np.arctan2(kitted[..., 2], kitted[..., 1]))
		ridge = kitted[(np.abs(turned - run["roll"]) < 15).all(1) & (kitted[..., 0] < point_at(run["width"][0][0] - 3)).all(1)].reshape(-1, 3) if len(kitted) else np.zeros((0, 3))   # clear of the seeker's ring
		proud = radial(ridge) / INCH - level(aft_of(ridge)) if len(ridge) else np.zeros(0)
		ahead, height = ridge[proud > 0.15], monotone(run["height"])
		result("enhanced", "the harness cover's front", run["width"][0][0], aft_of(ahead).min() if len(ahead) else math.nan, 0.3)
		middle = (run["width"][0][0] + run["width"][-1][0]) / 2
		there = proud[np.abs(aft_of(ridge) - middle) < 1.5] if len(ridge) else proud
		result("enhanced", "the harness cover's height off the group", float(height(middle)), there.max() if len(there) else math.nan, 0.08)
		hold = more["release"]["block"]
		black = materials(["collar"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		block = black[(np.abs(aft_of(black) - (hold["front"] + hold["back"]) / 2) < 1.2) & (black[:, 1] > (float(level(hold["front"])) + 0.5) * INCH)] if len(black) else black
		result("enhanced", "the release switch's block, its middle", (hold["front"] + hold["back"]) / 2, gravity - (block[:, 0].min() + block[:, 0].max()) / 2 / INCH if len(block) else math.nan, 0.05)
		result("enhanced", "the release switch's block, its top off the axis", hold["top"], block[:, 1].max() / INCH if len(block) else math.nan, 0.03)
	if back:
		# the cover over the case's top: how far round its edges lie, on its
		# tongue, amidships and at its tail, and its crown off the axis; each
		# flat its rack's sway braces bear on, at its outer edge; and its
		# connector
		cover, kitted = value(back), materials(["kit"]).get("body", np.zeros((0, 3, 3)))
		edge, crown, lip = monotone(cover["edge"]), monotone(cover["crown"]), monotone(cover["lip"])
		for what, s in (("on its tongue", 6.5), ("amidships", 34.0), ("at its tail", 61.0)):
			around = verify.cut(kitted, (point_at(s), 0, 0), (1, 0, 0)).reshape(-1, 3) if len(kitted) else np.zeros((0, 3))
			around = around[around[:, 1] > 0] if len(around) else around
			turns = np.degrees(np.arctan2(around[:, 2], around[:, 1])) if len(around) else np.zeros(0)
			for side, which in ((1, "right"), (-1, "left")):
				result("hardback", f"the hardback's {which} edge {what}", float(edge(s)), (side * turns).max() if len(turns) else math.nan, 0.8, "deg")
			result("hardback", f"the hardback's crown {what}", float(crown(s)), around[:, 1].max() / INCH if len(around) else math.nan, 0.05)
		seats = cover["seats"]
		for s in seats["stations"]:
			around = verify.cut(kitted, (point_at(s), 0, 0), (1, 0, 0)).reshape(-1, 3) if len(kitted) else np.zeros((0, 3))
			for side, which in ((1, "right"), (-1, "left")):
				half = around[side * around[:, 2] > 0] if len(around) else around
				result("hardback", f"the {which} sway brace's flat at {s} in, its outer edge", math.hypot(float(crown(s)) + seats["height"], seats["width"]), radial(half).max() / INCH if len(half) else math.nan, 0.04)
		brass = materials(["brass"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		brass = brass[brass[:, 1] > float(crown(cover["connector"]["station"])) * INCH] if len(brass) else brass
		result("hardback", "the hardback's connector, its middle", cover["connector"]["station"], gravity - (brass[:, 0].min() + brass[:, 0].max()) / 2 / INCH if len(brass) else math.nan, 0.05)
		result("hardback", "the hardback's connector, its top off the axis", cover["connector"]["top"], brass[:, 1].max() / INCH if len(brass) else math.nan, 0.03)
	race = kind(FACTS["layout"], bomb).get("raceway")
	if race:
		# a laser kit's cable raceway along the case's side: each steel strap
		# that holds it, on the far side of the bomb from it, and the channel's
		# outer face off the axis midway between its middle joints
		race = value(race)
		steel = materials(["strap"]).get("body", np.zeros((0, 3, 3))).reshape(-1, 3)
		far = steel[np.abs(steel[:, 1]) < 1.0 * INCH] if len(steel) else steel
		far = far[far[:, 2] * math.sin(math.radians(race["roll"])) < 0] if len(far) else far
		for i, s in enumerate(race["straps"]["stations"]):
			ring = far[np.abs(far[:, 0] - point_at(s)) < 2.0 * INCH] if len(far) else far
			result("raceway", f"the raceway's strap {i + 1} from the case's nose face", s, (point_at(0.0) - (ring[:, 0].min() + ring[:, 0].max()) / 2) / INCH if len(ring) else math.nan, 0.05)
		joint = (race["joints"][1] + race["joints"][2]) / 2
		channel = verify.cut(materials(["kit"]).get("body", np.zeros((0, 3, 3))), (point_at(joint), 0, 0), (1, 0, 0)).reshape(-1, 3)
		beside = verify.cut(skin, (point_at(joint), 0, 0), (1, 0, 0)).reshape(-1, 3)
		result("raceway", "the raceway's height over the case", race["height"], (radial(channel).max() - np.median(radial(beside))) / INCH if len(channel) and len(beside) else math.nan, 0.08)
	kit = value(kind(FACTS["layout"], bomb).get("strakes") or {})
	for i, strake in enumerate(kit["strakes"] if isinstance(kit.get("strakes"), list) else [kit["strakes"]] if kit else []):
		# a guided kit's strakes: on each side, the roll and the reach off the
		# axis of the sheet's edge that stands furthest out within a few
		# degrees of its place, cut where its outline is tallest
		tall = max(r for _, r in strake["outline"])
		flat = [s for s, r in strake["outline"] if r > tall - 0.01]
		station = flat[0] + 0.3 * (flat[1] - flat[0])
		sheet = verify.cut(materials(["fin"]).get("body", np.zeros((0, 3, 3))), (point_at(station), 0, 0), (1, 0, 0)).reshape(-1, 3)
		case_there = verify.cut(skin, (point_at(station), 0, 0), (1, 0, 0)).reshape(-1, 3)
		turn = np.degrees(np.arctan2(sheet[:, 2], sheet[:, 1])) if len(sheet) else np.zeros(0)
		for side, sign in (("right", 1), ("left", -1)):
			near = sheet[np.abs(turn - sign * strake["roll"]) < 8] if len(sheet) else sheet
			edge = near[radial(near) > radial(near).max() - 0.02 * INCH] if len(near) else near
			middle = edge.mean(0) if len(edge) else np.full(3, math.nan)
			which = f"the {side} {('upper', 'lower')[i]} strake's" if isinstance(kit["strakes"], list) else f"the {side} strake's"
			result("strakes", f"{which} roll from the top", strake["roll"], sign * math.degrees(math.atan2(middle[2], middle[1])), 1.5, "deg")
			result("strakes", f"{which} edge over the case", tall + value(kit.get("lift", kit.get("panel", {}).get("lift", 0))), (radial(edge).max() - np.median(radial(case_there))) / INCH if len(edge) and len(case_there) else math.nan, 0.15)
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
		# and up the kit's left side, the box it ends in over the door: how far
		# it stands off the kit's skin at its highest
		box = max(spec["cover"]["box"]["rise"], key=lambda r: r[3])   # its roll, front, back and height
		aft, turns = (point_at(0.0) - sheet[:, 0]) / INCH, np.degrees(np.arctan2(sheet[:, 2], sheet[:, 1])) % 360
		over = sheet[(np.abs(turns - box[0]) < 8) & (aft > box[1]) & (aft < box[2])]
		shroud = np.interp((box[1] + box[2]) / 2, *zip(*value(kind(FACTS["layout"], bomb)["fin"])["tail"]["profile"]))
		result("laser", "the cable cover's box over the tail kit's skin", box[3], radial(over).max() / INCH - shroud if len(over) else math.nan, 0.1)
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
	if "depth" in facts:
		# an inflatable tail: the bomb's length from the case's nose face to the
		# straps' hooks, and the ballute posed full: how far it reaches aft of
		# the drum's mouth, and its width between its flat sides
		result("length", "the case's nose face to the tail's end", value(facts["length"]), (point_at(0) - document["points"]["tail"][0]) / INCH, 0.1)
		full = model.parts(verify.pose(document["joints"], {"open": 1.0})).get("ballute", np.zeros((0, 3, 3))).reshape(-1, 3)
		mouth = point_at(value(kind(FACTS["layout"], bomb)["fin"])["ballute"]["value"]["mouth"])
		result("depth", "the full ballute, the drum's mouth to its back", value(facts["depth"]), (mouth - full[:, 0].min()) / INCH if len(full) else math.nan, 0.5)
		level = full[np.abs(full[:, 1]) < 3 * INCH] if len(full) else full
		result("across", "the full ballute, flat side to flat side", value(facts["across"]), np.ptp(level[:, 2]) / INCH if len(level) else math.nan, 0.5)
	if "connector" in facts:
		# a guided kit: its length from the nose's tip to the cap's end, and
		# its umbilical connector's centre (the brass on the kit's top, the
		# taller of its two posts) aft of the aft lug
		result("length", "the nose's tip to the kit's tail", value(facts["length"]), (document["points"]["nose"][0] - document["points"]["tail"][0]) / INCH, facts["length"].get("uncertainty", 0.5))
		brass = materials(["brass"]).get("fin", np.zeros((0, 3, 3))).reshape(-1, 3)
		tallest = brass[brass[:, 1] > brass[:, 1].max() - 0.02 * INCH] if len(brass) else brass
		posts = brass[np.abs(brass[:, 0] - tallest[:, 0].mean()) < 1.0 * INCH] if len(tallest) else brass
		centre = (posts[:, 0].min() + posts[:, 0].max()) / 2 if len(posts) else math.nan
		aft = centres[1] if len(centres) == 2 else math.nan
		result("connector", "the connector's centre aft of the aft lug", value(facts["connector"]), (aft - centre) / INCH, facts["connector"].get("uncertainty", 0.25))
	if "unfolded" in facts:
		# a wing group: its wings' tips tip to tip turned open, and its length
		# from its arms' foremost (the fin node's) to their aft ends (the
		# points file's tail), which the folded wings stop short of
		wide = model.parts(verify.pose(document["joints"], {"open": 1.0}))
		tips = [radial(wide[n].reshape(-1, 3)).max() for n in wide if n.startswith("wing_")]
		result("unfolded", "the wings' tips tip to tip, open", value(facts["unfolded"]), 2 * max(tips) / INCH if tips else math.nan, 0.1)
		group = parts.get("fin", np.zeros((0, 3, 3))).reshape(-1, 3)
		result("wings", "the wing group's foremost to its aft end", value(facts["wings"]), (group[:, 0].max() - document["points"]["tail"][0]) / INCH if len(group) else math.nan, facts["wings"].get("uncertainty", 0.25))
		result("length", "the nose's tip to the wing group's aft end", value(facts["length"]), (document["points"]["nose"][0] - document["points"]["tail"][0]) / INCH, facts["length"].get("uncertainty", 0.5))
	if "kit" in facts:
		# the tail kit's cited length, from its shroud's forward edge (where the
		# layout ends the coated case) to its cap's end
		edge = kind(FACTS["layout"], bomb)["end"]["value"]
		result("kit", "the tail kit's forward edge to its end", value(facts["kit"]), (point_at(edge) - document["points"]["tail"][0]) / INCH, 0.1)
	# an open aft end (the fin's bore): a cut half its depth inside the end
	# meets the bore's wall, the ring of its points nearest the axis (a
	# closed end leaves only the tube's outer wall there)
	tail = kind(FACTS["layout"], bomb)["fin"]
	bore = value(tail.get("bore")) or (value(tail).get("bore") if "tube" in value(tail) else None)
	if bore:
		tube = materials(["fin", "collar"]).get("fin", np.zeros((0, 3, 3)))   # a wing group's bore is lined dark
		end = point_at(value(tail)["tube"][-1][0]) if "tube" in value(tail) else p["tail"][0]   # a wing group's tube ends ahead of its arms or its plate
		section = verify.cut(tube, (end + bore["depth"] / 2 * INCH, 0, 0), (1, 0, 0)).reshape(-1, 3) if len(tube) else np.zeros((0, 3))
		reach = radial(section) if len(section) else np.zeros(0)
		inside = reach[reach < reach.min() + 0.05 * INCH] if len(reach) else reach
		result("bore", "the fin's open end, its wall off the axis", bore["radius"], float(np.median(inside)) / INCH if len(inside) else math.nan, 0.05)
	whole = np.concatenate([t.reshape(-1, 3) for t in parts.values()])
	result("nose", "the points file's nose on the sensor's tip", whole[:, 0].max() / INCH, p["nose"][0] / INCH, 0.05)
	result("tail", "the points file's tail on the fin's end", whole[:, 0].min() / INCH, p["tail"][0] / INCH, 0.05)
	# the mount on the case's top midway between the lugs, read on a cut there:
	# the case is widest elsewhere on a body whose profile peaks ahead of them
	middle = verify.cut(bearing, ((centres[0] + centres[1]) / 2, 0, 0), (1, 0, 0)) if len(centres) == 2 else np.zeros((0, 3))
	result("mount", "the mount on the case's top between the lugs", middle[..., 1].max() / INCH if len(middle) else math.nan, p["mount"][1] / INCH, 0.05)
	for i, c in enumerate(centres):
		result("lugs", f"the points file's {('forward', 'aft')[i]} lug over its lug", c / INCH, p["lugs"][i][0] / INCH, 0.05)
	return out


def strips(corners, area, size):
	# The area of the faces on islands of the atlas less than two texels
	# across: one may hold no texel's middle, and then wears whatever paint
	# lies beside it. corners: each face's three places on the atlas
	spots, at = np.unique(np.rint(corners.reshape(-1, 2) * 2 ** 20).astype(np.int64), axis=0, return_inverse=True)
	at = at.reshape(-1, 3)
	island = np.arange(len(at))
	while True:   # each face takes the least number among those it shares a corner with, till none changes
		least = np.full(len(spots), len(at))
		np.minimum.at(least, at.ravel(), np.repeat(island, 3))
		joined = least[at].min(1)
		if (joined == island).all():
			break
		island = joined
	across = np.full(len(at), np.inf)
	for turn in np.radians(np.arange(0, 180, 2)):
		along = corners @ np.array([math.cos(turn), math.sin(turn)]) * size
		low, high = np.full(len(at), np.inf), np.full(len(at), -np.inf)
		np.minimum.at(low, island, along.min(1))
		np.maximum.at(high, island, along.max(1))
		across = np.minimum(across, high - low)
	return float(area[across[island] < 2].sum())


def texels(places, corners, size):
	# Each face's texel, the way it is longest, and its area. places, corners:
	# its three corners on the model and on the atlas
	along, over = places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]
	area = np.linalg.norm(np.cross(along, over), axis=1) / 2
	long = np.maximum(np.linalg.norm(along, axis=1), 1e-12)
	share = (over * along).sum(1) / long
	tall = np.maximum(2 * area / long, 1e-12)
	u, v = (corners[:, 1] - corners[:, 0]) * size, (corners[:, 2] - corners[:, 0]) * size
	grid = np.stack([u / long[:, None], (v - u * (share / long)[:, None]) / tall[:, None]], 2)
	return 1 / np.maximum(np.linalg.svd(grid, compute_uv=False)[:, 1], 1e-9), area


def smeared(places, corners, finish, size):
	# The area of the faces laid on the atlas nearer edge-on than flat: across
	# one, a texel covers over 2.7 times what it does on the faces of its
	# finish, and its paint smears
	texel, area = texels(places, corners, size)
	usual = np.zeros(len(texel))
	for name in set(finish.tolist()):
		some = np.nonzero(finish == name)[0]
		some = some[np.argsort(texel[some])]
		usual[some] = texel[some][np.searchsorted(np.cumsum(area[some]), area[some].sum() / 2)]
	return float(area[texel > 2.7 * usual].sum())


def painted(glb):
	# the paint's picture, linear: the base colour every material shares
	data = Path(glb).read_bytes()
	length = struct.unpack("<I", data[12:16])[0]
	document = json.loads(data[20 : 20 + length])
	texture = next(m["pbrMetallicRoughness"]["baseColorTexture"]["index"] for m in document["materials"] if "baseColorTexture" in m.get("pbrMetallicRoughness", {}))
	view = document["bufferViews"][document["images"][document["textures"][texture]["source"]]["bufferView"]]
	start = 28 + length + view.get("byteOffset", 0)
	return painting.linear(np.asarray(Image.open(io.BytesIO(data[start : start + view["byteLength"]])).convert("RGB")))


def lettering(bomb, glb):
	# The coarsest texel under the lettering of a bomb's kits, read at nine
	# places in each marking's box on the outermost face looking out there:
	# their plain paint is laid out too coarse to read words from. The
	# markings that run over a label's edge. And the faintest marking in the
	# finished paint, as a share of its own colour over what lies round it:
	# one laid by the wrong places is not there at all
	facts = kind(FACTS["layout"], bomb)
	gravity = facts["lug"]["value"] + value(kind(FACTS, bomb)["gravity"])
	model = verify.Model(str(glb))
	place, drawn = model.worlds(), [(i, n["mesh"]) for i, n in enumerate(model.nodes) if n["mesh"] is not None and n["name"] != "hung"]
	tris = np.concatenate([part @ place[i][:3, :3].T + place[i][:3, 3] for i, mesh in drawn for part, _ in model.meshes[mesh]]) / INCH
	corners = np.concatenate([part for _, mesh in drawn for part in model.uvs[mesh]])
	finish = np.concatenate([np.full(len(part), name) for _, mesh in drawn for part, name in model.meshes[mesh]])
	normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
	texel = texels(tris, corners, value(facts["atlas"]))[0]
	station, middle, worst, astray, shown = gravity - tris[:, :, 0], tris.mean(1), [], [], []
	colours = painted(glb)

	def inked(marking, some, flat, whole, full, out, aft):
		# How far the paint in a marking's box goes over to its colour where
		# its drawing (paint.py's) covers it, 1 the whole way
		s0, s1, a0, a1 = *marking["station"], *marking["arc"]
		wide, high = (max(8, min(160, round(x / 0.03))) for x in (s1 - s0, a1 - a0))
		u, v = (a.ravel() for a in np.meshgrid((np.arange(wide) + 0.5) / wide, (np.arange(high) + 0.5) / high))   # across it as read, and down it
		at = np.stack([s1 - (s1 - s0) * u if aft else s0 + (s1 - s0) * u, a1 - (a1 - a0) * v], 1)
		best, spots = np.full(len(at), -np.inf), np.zeros((len(at), 2))
		for i, face in enumerate(some):
			shares = np.stack([whole(flat[i, k], flat[i, (k + 1) % 3], at) / full[i] for k in (1, 2, 0)], 1) if full[i] else np.full((len(at), 3), -1.0)
			on = (shares > -1e-6).all(1) & (out[face] > best)
			best[on], spots[on] = out[face], shares[on] @ corners[face]
		found = np.isfinite(best)
		if found.mean() < 0.9:
			return 0.0
		rows, columns = (np.clip((spots[found][:, k] * colours.shape[1 - k]).astype(int), 0, colours.shape[1 - k] - 1) for k in (1, 0))
		here, ink = colours[rows, columns], painting.linear(marking["colour"])
		cover = painting.sample(painting.rotated(marking), u, v)[found]
		if marking.get("filled") or np.ptp(cover) < 0.5:   # a whole box: its usual colour is the marking's, whatever is lettered on it
			return max(0.0, 1 - 6 * float(np.abs(np.median(here[cover > 0.9], axis=0) - ink).max()))
		plain = np.median(here[cover < 0.1], axis=0)
		way = ink - plain
		share = (here - plain) @ way / max(way @ way, 1e-9)
		return float(np.cov(share, cover)[0, 1] / np.var(cover))

	def read(across, out, facing, marking, aft):
		# across: each corner's reach over the run; out: how far each face
		# stands out; aft: whether it reads from its aft end forward
		s0, s1, a0, a1 = *marking["station"], *marking["arc"]
		under = set()
		some = np.nonzero(facing & (station.max(1) > s0) & (station.min(1) < s1) & (across.max(1) > a0) & (across.min(1) < a1))[0]
		flat = np.stack([station[some], across[some]], 2)
		whole = lambda a, b, c: (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])
		full = whole(flat[:, 0], flat[:, 1], flat[:, 2])
		for u in (0.1, 0.5, 0.9):
			for v in (0.1, 0.5, 0.9):
				at = np.array([s0 + (s1 - s0) * u, a0 + (a1 - a0) * v])
				shares = np.stack([whole(flat[:, i], flat[:, (i + 1) % 3], at) / np.where(full == 0, np.nan, full) for i in range(3)], 1)
				inside = some[(shares > -1e-6).all(1)]
				face = inside[np.argmax(out[inside])] if len(inside) else None
				worst.append(math.nan if face is None else texel[face])
				under.add("" if face is None else finish[face])
		astray.append("label" in under and len(under) > 1)
		shown.append(inked(marking, some, flat, whole, full, out, aft))

	fin = value(facts["fin"])
	cone = next((value(c) for c in (fin.get("cone"), fin.get("tail", {}).get("profile"), fin.get("tube")) if c), None)
	radii = np.hypot(tris[:, :, 1], tris[:, :, 2])
	radial = middle * [0, 1, 1] / np.maximum(np.hypot(middle[:, 1], middle[:, 2]), 1e-9)[:, None]
	for spec, profile in [(value(facts.get("tail")), cone)] + [(g, value(g["profile"])) for g in value(facts.get("groups")) or []]:
		if not spec:
			continue
		on = ((normal * radial).sum(1) > 0.5) & (np.abs(radii - np.interp(station, *zip(*profile))) < 0.1).all(1)
		for turn, way, side in ((270, 1, "left"), (90, -1, "right")):
			arc = np.radians((np.degrees(np.arctan2(tris[:, :, 2], tris[:, :, 1])) - turn + 180) % 360 - 180) * way * radii
			for marking in spec.get("stencils", []):
				if side in marking.get("sides", ("left", "right")):
					read(arc, radii.mean(1), on & (np.ptp(arc, axis=1) < 2 * radii.max(1)), marking, side == "right")
	for marking in value(facts.get("plates")) or []:
		for roll in marking["rolls"]:
			a = math.radians(roll)
			for side in marking.get("sides", (1, -1)):
				face = np.array([0, -math.sin(a), math.cos(a)]) * side
				off = tris @ face
				read(tris @ np.array([0, math.cos(a), math.sin(a)]), off.mean(1), (normal @ face > 0.8) & (off.min(1) > 0) & (off.max(1) < 1.5), {**marking, "arc": marking["reach"]}, side > 0)
	if not worst:
		return []
	return [{"fact": "letters", "what": "the coarsest texel under its kits' lettering", "expected": 0, "measured": round(float(np.max(worst)), 4), "tolerance": 0.04, "unit": "in"},
		{"fact": "letters", "what": "the markings that run over their label's edge", "expected": 0, "measured": int(sum(astray)), "tolerance": 0, "unit": ""},
		{"fact": "letters", "what": "the faintest marking in the paint, of its own colour", "expected": 1, "measured": round(min(shown), 3), "tolerance": 0.8, "unit": ""}]


def paint(bomb, glb):
	# The paint's rows: every material reads its shade (ambient occlusion), its
	# roughness and its metalness from one map, each finish's as the facts give
	# them, and its colour is as light where the shade is deep as in the open:
	# the engine dims the sky's light by the map, and a colour that carried the
	# shade too would darken twice. The case's own paint is left out of the
	# last, its bands and lettering being other colours
	data = Path(glb).read_bytes()
	length = struct.unpack("<I", data[12:16])[0]
	document, base = json.loads(data[20 : 20 + length]), 28 + length
	stretch = lambda view: slice(base + view.get("byteOffset", 0), base + view.get("byteOffset", 0) + view["byteLength"])

	def numbers(index):
		a = document["accessors"][index]
		width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
		raw = data[stretch(document["bufferViews"][a["bufferView"]])][a.get("byteOffset", 0) :]
		return np.frombuffer(raw, {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]], a["count"] * width).reshape(-1, width)

	def picture(texture):
		image = document["images"][document["textures"][texture["index"]]["source"]]
		return np.asarray(Image.open(io.BytesIO(data[stretch(document["bufferViews"][image["bufferView"]])])).convert("RGB"), np.float32) / 255

	bare, pictures, seen, laid, sizes, stood, finishes = 0, {}, {}, [], [], [], []
	for i, m in enumerate(document["materials"]):
		pbr = m.get("pbrMetallicRoughness", {})
		slots = [pbr.get("baseColorTexture"), pbr.get("metallicRoughnessTexture"), m.get("occlusionTexture")]
		if None in slots or slots[1]["index"] != slots[2]["index"] or slots[0]["index"] == slots[1]["index"]:
			bare += 1
			continue
		for slot in slots[:2]:
			if slot["index"] not in pictures:
				pictures[slot["index"]] = picture(slot)
		seen[i] = [], pictures[slots[0]["index"]], pictures[slots[1]["index"]]
	for primitive in (p for m in document["meshes"] for p in m["primitives"] if p.get("material") in seen):
		index = numbers(primitive["indices"]).ravel()
		corners, places = numbers(primitive["attributes"]["TEXCOORD_0"])[index].reshape(-1, 3, 2), numbers(primitive["attributes"]["POSITION"])[index].reshape(-1, 3, 3)
		area = np.linalg.norm(np.cross(places[:, 1] - places[:, 0], places[:, 2] - places[:, 0]), axis=1)
		laid.append(corners)
		sizes.append(area / 2)
		stood.append(places)
		finishes.append(np.full(len(places), primitive["material"]))
		for share in ((1 / 3, 1 / 3, 1 / 3), (0.7, 0.15, 0.15), (0.15, 0.7, 0.15), (0.15, 0.15, 0.7)):
			seen[primitive["material"]][0].append(np.column_stack([np.einsum("ijk,j->ik", corners, share), area]))
	facts = kind(FACTS["layout"], bomb)
	surfaces = {**value(FACTS["surfaces"]), **(value(facts.get("surfaces")) or {})}
	rough, metal, deep = [], [], []
	for i, (at, colour, surface) in seen.items():
		name, at = document["materials"][i]["name"], np.concatenate(at)
		read = lambda image: image[np.clip((at[:, 1] * image.shape[0]).astype(int), 0, image.shape[0] - 1), np.clip((at[:, 0] * image.shape[1]).astype(int), 0, image.shape[1] - 1)]
		worn = read(surface)
		# by area: half a thin plate's faces are its edges
		middle = lambda values: float(values[order := np.argsort(values)][np.searchsorted(np.cumsum(at[order, 2]), at[:, 2].sum() / 2)])
		rough.append(abs(middle(worn[:, 1]) - surfaces[name][0]))
		metal.append(abs(middle(worn[:, 2]) - surfaces[name][1]))
		light = read(colour)
		light = np.where(light <= 0.04045, light / 12.92, ((light + 0.055) / 1.055) ** 2.4) @ np.array([0.2126, 0.7152, 0.0722])
		if name != "paint" and (worn[:, 0] > 0.9).sum() >= 20:
			deep.append(light[worn[:, 0] < 0.6] / np.median(light[worn[:, 0] > 0.9]))
	deep = np.concatenate(deep) if deep else np.zeros(0)
	narrow = strips(np.concatenate(laid), np.concatenate(sizes), next(iter(pictures.values())).shape[1]) if laid else math.nan
	smear = smeared(np.concatenate(stood), np.concatenate(laid), np.concatenate(finishes), next(iter(pictures.values())).shape[1]) if laid else math.nan
	twice = doubled(np.concatenate(stood), np.concatenate(laid), next(iter(pictures.values())).shape[1]) if laid else math.nan
	row = lambda name, what, expected, measured, tolerance: {"fact": name, "what": what, "expected": expected, "measured": round(float(measured), 3), "tolerance": tolerance, "unit": ""}
	return [row("maps", "materials without one map of shade and shine", 0, bare, 0),
		row("strips", "the area on islands of the atlas under two texels across, cm2", 0, narrow * 1e4, 0.01),
		row("smears", "the area laid on the atlas nearer edge-on than flat, cm2", 0, smear * 1e4, 0.5),
		row("doubles", "the area wearing paint another place wears too, cm2", 0, twice * 1e4, 0.5),
		row("shine", "a finish's roughness off the facts', the worst", 0, max(rough, default=math.nan), 0.05),
		row("shine", "a finish's metalness off the facts', the worst", 0, max(metal, default=math.nan), 0.05),
		row("shade", "the colour in deep shade over the open colour", 1, np.median(deep) if len(deep) >= 20 else math.nan, 0.1)]


def failed(r):
	# past its tolerance, or nothing measured (NaN compares false against any tolerance, and would pass)
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def unaccounted(bomb, results):
	measured = {r["fact"] for r in results}
	return [k for k in kind(FACTS, bomb) if k not in measured and k not in EXEMPT]


def main():
	bomb, glb, points = sys.argv[1:4]
	results = measure(bomb, glb, points) + layers(glb) + ([] if "--draft" in sys.argv else paint(bomb, glb) + lettering(bomb, glb))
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
